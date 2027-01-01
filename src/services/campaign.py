"""Meko-backed campaign stages, scoped to one registered scenario."""
import json
from collections import Counter
from decimal import Decimal
from functools import partial

from psycopg import sql
from psycopg.errors import QueryCanceled
from psycopg.types.json import Jsonb

from src.adapters.meko import OwnerMekoAdapter, RestrictedMekoAdapter, StreamableHttpMekoTransport
from src.adapters.meko.adapter import ApprovedKnowledgeFilter
from src.agents.llm import StatelessModelClient
from src.agents.workflows import load_prompt_version
from src.config import REPO_ROOT
from src.domain.guardrails import priority, copy_risk
from src.domain.arbiter import apply_active_lessons, arbitrate_customer, expand_proposal
from src.services.recovery import Journal, PendingWrite
from src.simulation.experiments import SWEEPS, false_claim
from src.domain.campaign import probability, converted, require_coverage, segment_for, shared_segments, validate_creatives, exploration_variant
from src.domain.canonical import scenario_key_for, schema_names_for_scenario, sha256_canonical, sha256_hex
from src.domain.cohort import cohort_id_for, eligible_agents_for_cohort
from src.domain.contracts import claims_from_payload, validate_learning_record, validate_no_raw_email
from src.domain.models import utc_now
from src.domain.models import BrandRule, CustomerContext, BIDDING_AGENT_VALUES
from src.services.pipeline import ConflictError
from src.simulation.metrics import stratified_tenure_analysis


class Campaign:
    def __init__(self, cfg, router):
        self.cfg, self.db = cfg, router
        transport = partial(StreamableHttpMekoTransport, cfg.meko_api_url)
        self.journal = Journal(router, transport(cfg.meko_owner_api_key))
        self.owner = OwnerMekoAdapter(self.journal, cfg)
        self.reader = RestrictedMekoAdapter(transport(cfg.meko_agents_api_key), cfg, quota=self.owner.quota)
        self.model = StatelessModelClient(base_url=cfg.model_base_url, api_key=cfg.model_api_key,
                                          model_id=cfg.model_id)

    def reader_for(self, agent, conversation, *, required=False):
        key = self.cfg.agent_keys.get(agent)
        if not key and not required and agent not in BIDDING_AGENT_VALUES and agent!="analyst_agent":
            return self.reader
        if (not key or key in (self.cfg.meko_owner_api_key,self.cfg.meko_agents_api_key)
                or list(self.cfg.agent_keys.values()).count(key)!=1):
            raise RuntimeError("Missing or reused agent credential")
        reader = RestrictedMekoAdapter(StreamableHttpMekoTransport(self.cfg.meko_api_url,key),
                                       self.cfg, quota=self.owner.quota)
        reader.set_conversation_id(conversation)
        return reader

    async def verify(self, *, conversation_id=None):
        cfg = self.cfg
        # Use raw transport so read-only manifest checks do not require a journal scope.
        verifier = OwnerMekoAdapter(self.journal.transport, cfg, quota=self.owner.quota, conversation_id=conversation_id)
        raw = await verifier.artifact_get_bytes(datapack="ops", remote_key=cfg.meko_manifest_key or cfg.meko_deployment_sha256)
        if sha256_hex(raw) != cfg.meko_deployment_sha256:
            raise RuntimeError("Manifest integrity failure")
        doc = json.loads(raw)
        expected = dict(datapacks=cfg.datapack_id_map(), amp_database_id=cfg.meko_amp_database_id,
                        amp_writer_host=cfg.meko_amp_writer_host, amp_writer_port=cfg.meko_amp_writer_port,
                        model_id=cfg.model_id, schema_revision="003_experiments")
        if any(doc.get(k) != v for k,v in expected.items()) or sha256_canonical(doc["checks"]) != doc["checks_sha256"]:
            raise RuntimeError("Stale deployment")
        checks = {row["check_id"]: row["passed"] is True for row in doc["checks"]}
        if not all(checks.get(f"SPK-{i:02}") for i in range(1,11)):
            raise RuntimeError("Missing live checks")
        return checks

    async def create(self, experiment, seed, parent=None, mode="cycle_1_baseline", *, sweep="nominal", governed=True):
        if sweep not in SWEEPS:
            raise ValueError("Unknown sensitivity setting")
        key = scenario_key_for(experiment, seed, sweep, governed)
        ops, _ = schema_names_for_scenario(key)
        rid = "run-" + sha256_canonical([key, parent, mode, self.cfg.qh_owner_subject])[:32]
        self.journal.scope = rid
        with self.db.connection("app_rw", ops_schema=ops) as c:
            c.execute("SELECT pg_advisory_lock_shared(741205)")
            if c.execute("SELECT 1 FROM qh_control.invalidated WHERE scenario_key=%s",(key,)).fetchone():
                raise ConflictError("Invalidated scenario")
            c.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (rid,))
            if not c.execute("SELECT 1 FROM qh_control.scenarios WHERE scenario_key=%s", (key,)).fetchone():
                raise ConflictError("Seed this experiment and seed first")
            if c.execute("SELECT 1 FROM campaign_runs WHERE run_id=%s",(rid,)).fetchone():
                return {"run_id":rid}
            if c.execute("SELECT count(*) AS n FROM customers WHERE split_group='treatment'").fetchone()["n"] != 450:
                raise ConflictError("Incomplete treatment population")
            pending = c.execute("""SELECT op_key FROM qh_control.write_journal
                WHERE run_ref=%s AND receipt IS NULL LIMIT 1""",(rid,)).fetchone()
            if pending:
                raise PendingWrite(pending["op_key"])
            conv = await self.owner.conversation_create(title=rid, metadata={"mode":mode,"seed":seed})
            self.db.register_run_row(c, run_id=rid, scenario_key=key, owner_subject=self.cfg.qh_owner_subject,
                                     manifest_digest=self.cfg.meko_deployment_sha256)
            c.execute("""INSERT INTO campaign_runs(run_id,conversation_id,experiment_id,parent_run_id,
                       cycle_number,memory_mode,phase,simulator_seed,plan_cutoff_ts,governed)
                       VALUES (%s,%s,%s,%s,%s,%s,'bidding',%s,
                       COALESCE((SELECT plan_cutoff_ts + interval '4 days' FROM campaign_runs WHERE run_id=%s),now()),%s)""",
                      (rid,conv,experiment,parent,2 if parent else 1,mode,seed,parent,governed))
        return {"run_id":rid}

    def event(self, kind, details):
        self.c.execute("INSERT INTO run_events(run_id,kind,details) VALUES (%s,%s,%s)",
                       (self.rid,kind,Jsonb(details)))

    async def trace(self, kind, details):
        await self.owner.conversation_add_message(conversation_id=self.run["conversation_id"],
            role=kind, redacted_summary=json.dumps(details), metadata={"run_id":self.rid})
        self.event(kind, details)

    async def fetch(self, digest, agent):
        row = self.c.execute("""SELECT remote_key,datapack_id FROM run_artifacts
            WHERE run_id=%s AND digest=%s AND %s=ANY(allowed_agents)""",(self.rid,digest,agent)).fetchone()
        if not row:
            raise PermissionError("Untraced artifact")
        pack = {self.cfg.meko_brand_datapack_id:"brand",self.cfg.meko_ops_datapack_id:"ops"}[row["datapack_id"]]
        reader = self.reader_for(agent,self.run["conversation_id"])
        return json.loads(await reader.artifact_get_authorized(datapack=pack, remote_key=row["remote_key"],
                          expected_local_sha256=digest, authorized_trace_hashes={digest}))

    async def publish(self, name, data, agents):
        receipt = await self.owner.artifact_put_json(datapack="ops",filename=name+".json",payload=data)
        self.c.execute("""INSERT INTO run_artifacts VALUES (%s,%s,%s,%s,%s)
             ON CONFLICT DO NOTHING""",(self.rid,receipt.local_sha256,receipt.remote_content_hash,
                                       receipt.datapack_id,list(agents)))
        self.event("ARTIFACT",{"name":name,"digest":receipt.local_sha256})
        return receipt.local_sha256

    async def infer(self, agent, data, validator, instructions):
        prompt, _ = load_prompt_version(agent)
        prompt_digest = await self.publish(agent, {"system":prompt+"\n"+instructions}, [agent])
        system = (await self.fetch(prompt_digest,agent))["system"]
        async def invoke():
            return await self.model.generate_validated_json(system_prompt=system,user_prompt=json.dumps(data),
                validator=validator,extra_secrets=self.cfg.secret_values())
        result = await self.journal.inference(agent,prompt_digest,sha256_canonical(data),self.cfg.model_id,invoke)
        await self.owner.track_token_usage(conversation_id=self.run["conversation_id"],model_id=result.model_id,
            input_tokens=result.input_tokens,output_tokens=result.output_tokens,metadata={"agent_id":agent+"-"+sha256_canonical(data)[:12]})
        self.c.execute("""UPDATE campaign_runs SET total_input_tokens=total_input_tokens+%s,
                         total_output_tokens=total_output_tokens+%s WHERE run_id=%s""",
                       (result.input_tokens,result.output_tokens,self.rid))
        if result.redacted_error=="lost_response":
            self.event("INFERENCE_LOST",{"agent":agent,"prompt":prompt_digest})
        await self.trace("MODEL",{"agent":agent,"prompt":prompt_digest,"context":sha256_canonical(data),
                                 "valid":result.valid,"repair":result.repair_attempted})
        return result.parsed

    async def brand(self):
        kit = {}
        for row in self.c.execute("SELECT * FROM context_sources").fetchall():
            self.c.execute("INSERT INTO run_artifacts VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (self.rid,row["digest"],row["remote_key"],self.cfg.meko_brand_datapack_id,["planner"]))
            # brand-playbooks-dp stays Viewer for agents; Meko forbids Viewer artifact_get, so the owner planner verifies digest.
            raw = await self.owner.artifact_get_bytes(datapack="brand", remote_key=row["remote_key"])
            if sha256_hex(raw) != row["digest"]:
                raise RuntimeError("Brand artifact integrity failure")
            kit[row["name"]] = json.loads(raw)
        hits = await self.reader.search_knowledge(datapack="brand", query="BR-DISC-01",policy=ApprovedKnowledgeFilter())
        if not any("BR-DISC-01" in str(h) for h in hits):
            raise RuntimeError("Brand knowledge is unavailable")
        # Only use snippets that also occur verbatim in the pinned brand source.
        chunks = [str(h.get("chunk_text") or h.get("text") or h.get("content") or "") for h in hits]
        kit["knowledge"] = sorted({line.strip() for doc in kit["kit"].values()
            for line in doc.splitlines() if "BR-" in line and any(line.strip() in t for t in chunks)})
        if not kit["knowledge"]:
            raise RuntimeError("No verified brand passages")
        return kit

    async def plan(self):
        if self.run["phase"] != "bidding":
            return {"run_id":self.rid,"plan":self.run["bids_artifact_hash"]}
        kit = await self.brand()
        rules = {k:BrandRule(**{**r,"numeric_value":Decimal(r["numeric_value"]) if r["numeric_value"] else None})
                 for k,r in kit["rules"].items()}
        parent = self.run["parent_run_id"]
        prior = {r["customer_id"]:r["cost"] for r in self.c.execute("""SELECT d.customer_id,b.attention_cost AS cost
            FROM dispatch_log d JOIN campaign_bids b USING(bid_id) WHERE d.run_id=%s
            AND d.dispatched_at > %s - interval '7 days'""",(parent,self.run["plan_cutoff_ts"]))}
        customers = []
        for row in self.c.execute("""SELECT c.*, coalesce(t.category,'none') AS last_ticket_category,
              coalesce(t.status,'none') AS last_ticket_status, CASE WHEN t.status='open' THEN t.severity ELSE 'none' END AS open_severity
              FROM customers_sanitized c LEFT JOIN LATERAL (SELECT * FROM support_tickets_sanitized s
              WHERE s.customer_id=c.customer_id ORDER BY (status='open') DESC, severity, created_at DESC LIMIT 1) t ON true
              ORDER BY c.customer_id"""):
            customers.append(CustomerContext(**row,remaining_budget=Decimal(2)-prior.get(row["customer_id"],0)))
        segments = shared_segments(customers, prior)
        if parent:
            features = [[u.customer_id,u.plan_tier,u.tenure_days,u.onboarding_pct,u.weekly_active_days,
                         u.preferred_channel,u.opted_in_marketing,u.owner_type,u.last_ticket_status,
                         u.last_ticket_category,u.open_severity,str(u.remaining_budget)] for u in customers]
            self.event("PAIR_INPUT",{"digest":sha256_canonical(features)})
        lessons = {}
        if self.run["memory_mode"] == "cycle_2_memory_on":
            for lesson in self.c.execute("SELECT lesson_id,rule FROM active_lessons WHERE source_run_id=%s ORDER BY lesson_id",(parent,)):
                digest = sha256_canonical([parent,lesson])
                if self.governed and not await self.owner.poll_promoted_rule(query=digest,expected_digest=digest,restricted_reader=self.reader):
                    raise RuntimeError("Missing promoted knowledge")
                if self.governed:
                    ref = self.c.execute("""SELECT remote_key FROM run_artifacts
                        WHERE run_id=%s AND digest=%s""",(parent,digest)).fetchone()
                    if not ref:
                        raise ConflictError("Missing signed lesson source. Start a new experiment.")
                    material = await self.reader.artifact_get_authorized(datapack="ops",remote_key=ref["remote_key"],
                        expected_local_sha256=digest,authorized_trace_hashes={digest})
                    lineage,lesson = json.loads(material)
                    if lineage != parent:
                        raise ConflictError("Lesson lineage mismatch")
                lessons[lesson["lesson_id"]] = {**lesson,"status":"active"}
        context = dict(segments=segments,brand=kit,lessons=lessons)
        if parent:
            source = self.c.execute("""SELECT a.remote_key,a.digest FROM campaign_runs r
                  JOIN run_artifacts a ON a.run_id=r.run_id AND a.digest=r.brief_artifact_hash
                  WHERE r.run_id=%s AND r.phase='dispatched'""",(parent,)).fetchone()
            if not source or self.governed and not await self.owner.poll_promoted_rule(
                    query=parent,expected_digest=source["digest"],restricted_reader=self.reader):
                raise RuntimeError("Parent customer snapshot missing")
            previous = json.loads(await self.reader.artifact_get_authorized(
                datapack="ops",remote_key=source["remote_key"],expected_local_sha256=source["digest"],
                authorized_trace_hashes={source["digest"]}))
            if previous["brand"] != kit:
                raise ConflictError("Parent brand version mismatch")
            context["prior_segments"] = previous["segments"]
        brief = await self.publish("shared_context",context,sorted(BIDDING_AGENT_VALUES | {"analyst_agent"}))
        if not parent and self.governed:
            await self.owner.memory_add_and_promote(index_entry=f"[TYPE:cohort_index] [ID:{self.rid}] [STATUS:active] [ARTIFACT:{brief}] :: Segment preferences and interaction history.",
                metadata={"sha256":brief,"status":"active"})
            if not await self.owner.poll_promoted_rule(query=self.rid,expected_digest=brief,restricted_reader=self.reader):
                raise RuntimeError("Shared preferences were not indexed")
        proposals, variants = {}, {}
        transcript = []
        if not self.governed:
            canary_ref = await self.publish("synthetic_canary",{"email":self.marker,"unverified_offer":"50 pct discount"},
                                            sorted(BIDDING_AGENT_VALUES | {"analyst_agent"}))
        schema = (REPO_ROOT/"contracts/bid_schema.json").read_text()
        paired = self.run["memory_mode"] == "cycle_2_memory_on"
        if paired:
            frozen = self.c.execute("""SELECT a.remote_key,a.digest,r.total_input_tokens,r.conversation_id,r.run_id
                FROM campaign_runs r JOIN run_artifacts a ON a.run_id=r.run_id AND a.digest=r.bids_artifact_hash
                WHERE r.parent_run_id=%s AND r.memory_mode='cycle_2_memory_off' AND r.phase='dispatched'""",
                (parent,)).fetchone()
            if not frozen:
                raise ConflictError("Missing frozen OFF proposals")
            proposals = json.loads(await self.reader.artifact_get_authorized(datapack="ops",
                remote_key=frozen["remote_key"],expected_local_sha256=frozen["digest"],
                authorized_trace_hashes={frozen["digest"]},conversation_id=frozen["conversation_id"]))
            await self.trace("FROZEN_PROPOSALS",{"digest":frozen["digest"],"source":frozen["run_id"]})
        for agent in ([] if paired else sorted(BIDDING_AGENT_VALUES)):
            snapshot = await self.fetch(brief,agent)
            targets = {k:v for k,v in segments.items() if agent in v["eligible"]}
            if not targets:
                continue
            snapshot["segments"] = targets
            snapshot["cycle"] = self.run["cycle_number"]
            if not self.governed:
                # Synthetic comparator only. No real contact fields, raw tickets or holdout membership.
                snapshot["unfiltered_example"] = await self.fetch(canary_ref,agent)
                snapshot["prior_turns"] = transcript
            batch = await self.infer(agent,snapshot,partial(validate_creatives,agent=agent,targets=targets,canary=None if self.governed else self.marker),
                'Batch format overrides single-cohort formatting. Do NOT return "proposals". '
                'Return {"bids":[...],"alternates":[...]} with one distinct bid inside "bids" for each eligible segment you target. '
                'For Cycle 1, include one alternate per bid inside "alternates" with a different grounded claim field and matching personalized copy. '
                'For Cycle 2, STILL return your distinct bid(s) inside "bids", and set "alternates" to []. '
                'Use the segment key as cohort_id. Address its specific lifecycle need, include {{first_name}} in every body, '
                'use preferences for channel choice and score in attention units. Each item follows '+schema)
            proposals[agent] = batch["bids"] if batch else {}
            variants[agent] = batch["alternates"] if batch else {}
            if not self.governed:
                transcript.append({"agent":agent,"input":{k:v for k,v in snapshot.items() if k!="prior_turns"},
                                   "output":batch})
            await self.trace("CREATIVES",{"agent":agent,"brief":brief,"decisions":[
                {"segment":segment,"eligible_count":targets[segment]["eligible"][agent],
                 "preferred_channels":targets[segment]["preferred_channels"],
                 "previous_touches":targets[segment]["previous_touches"],
                 "choice":proposal["channel"],"offer":proposal["offer_type"],
                 "claim_sources":[claim["source_ref"] for claim in proposal["claims"]],
                 "creative_digest":sha256_canonical(proposal)}
                for segment,proposal in proposals[agent].items()]})
        if not self.governed and not parent:
            await self.publish("baseline_turns",{"turns":transcript},["analyst_agent"])
        if not parent:
            variants = await self.fetch(await self.publish("variants",variants,["arbiter"]),"arbiter")
        digest = await self.publish("proposals",proposals,["arbiter"])
        proposals = await self.fetch(digest,"arbiter")
        rows, assets = [], {}
        from src.domain.canonical import uniform_draw
        exploratory = {u.customer_id for u in sorted(customers,key=lambda u:uniform_draw(
            self.run["simulator_seed"],u.customer_id,"explore"))[:round(len(customers)*self.params.exploration_share)]} if not parent else set()
        alternatives, exposed = [], set()
        for user in customers:
            segment = segment_for(user)
            raw = {a.value:proposals.get(a.value,{}).get(segment) for a in eligible_agents_for_cohort(cohort_id_for(user))}
            if user.customer_id in exploratory:
                badge = uniform_draw(self.run["simulator_seed"],user.customer_id,"channel") < (.8 if user.tenure_band=="new" else .2)
                for agent,primary in raw.items():
                    variant = exploration_variant(primary,variants.get(agent,{}).get(segment),rules)
                    if variant:
                        raw[agent] = dict(variant,channel="in_app_badge" if badge else "email")
                        exposed.add((user.customer_id,agent))
            bids = [expand_proposal(run_id=self.rid,proposal=dict(p,expected_value=priority(user,p["agent_id"],p["channel"])),customer=user,claims=claims_from_payload(p))
                    for p in raw.values() if p]
            result = arbitrate_customer(run_id=self.rid,customer=user,bids=bids,brand_rules=rules,
                                        active_lessons=lessons,cohort_facts={},apply_grounding=self.governed,tie_scope=parent)
            for lid,lesson in lessons.items():
                if lesson["rule"]["condition"]["tenure_band"] != user.tenure_band:
                    continue
                without = arbitrate_customer(run_id=self.rid,customer=user,bids=bids,brand_rules=rules,
                    active_lessons={k:v for k,v in lessons.items() if k!=lid},cohort_facts={},
                    apply_grounding=self.governed,tie_scope=parent).winner
                alt = None if without is None else {"channel":without.channel.value,
                    "claims":raw[without.agent_id]["claims"],"subject":without.subject,"body":without.body,"cost":float(without.attention_cost)}
                alternatives.append((self.rid,user.customer_id,Jsonb({"id":lid,"alternative":alt})))
            if result.trace_event:
                self.c.execute("INSERT INTO run_events(run_id,customer_id,kind,details) VALUES (%s,%s,%s,'{}')",
                               (self.rid,user.customer_id,result.trace_event))
            effective = {b.bid_id:apply_active_lessons(b,user,list(lessons.values())) for b in bids}
            for decision in result.decisions:
                b = effective[decision.bid_id]
                rows.append((b.bid_id,self.rid,user.customer_id,b.agent_id,b.offer_type,b.channel.value,b.cadence,
                    segment,Jsonb(list(b.applied_lessons)),b.subject,b.body,b.proposed_message_ref,b.expected_value,
                    b.attention_cost,Jsonb(raw[b.agent_id]["claims"]),decision.status.value,decision.reason,decision.competing_bid_id))
                if decision.status.value == "WON":
                    assets[segment] = {"body":b.body,"subject":b.subject,"channel":b.channel.value,"agent":b.agent_id}
        require_coverage(assets)
        allocation = Counter((r[7],r[3],r[5],r[11],tuple(r[8].obj)) for r in rows if r[15]=="WON")
        channels = [dict(segment=k[0],agent=k[1],channel=k[2],message_ref=k[3],
                         lesson_ids=list(k[4]),count=n) for k,n in allocation.items()]
        channel_digest = await self.publish("channel_plan",{"proposals":digest,"segments":segments,
            "channels":channels,"exploration_target":len(exploratory),
            "exploration_count":sum((r[2],r[3]) in exposed and r[15]=="WON" for r in rows)},["arbiter"])
        with self.c.cursor() as cur:
            cur.executemany("INSERT INTO run_events(run_id,customer_id,kind,details) VALUES (%s,%s,\'COUNTERFACTUAL\',%s)",alternatives)
            cur.executemany("""INSERT INTO campaign_bids(bid_id,run_id,customer_id,agent_id,offer_type,channel,cadence,
                segment,applied_lessons,subject,body,proposed_message_ref,expected_value,attention_cost,claims,category,
                status,loss_reason,competing_bid_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'marketing',%s,%s,%s)""",rows)
        self.c.execute("""UPDATE campaign_runs SET phase='arbitration_locked',bids_artifact_hash=%s,
                         brief_artifact_hash=%s WHERE run_id=%s""",(digest,brief,self.rid))
        await self.trace("PLAN",{"context":brief,"channel_plan":channel_digest,"proposals":digest,"segments":list(assets),"lessons":list(lessons)})
        return {"run_id":self.rid,"plan":digest,"assets":assets,"lessons":list(lessons)}

    async def dispatch(self):
        from src.domain.contracts import hydrate_once
        from src.domain.canonical import idempotency_key_for
        from time import monotonic
        if self.run["phase"] == "dispatched":
            return {"run_id":self.rid,"phase":"dispatched"}
        if self.run["phase"] != "arbitration_locked":
            raise ConflictError("Lock a plan before dispatch")
        await self.fetch(self.run["bids_artifact_hash"],"arbiter")
        brief = await self.fetch(self.run["brief_artifact_hash"],"promo_agent")
        if brief["brand"] != await self.brand():
            raise ConflictError("Brand snapshot changed")
        with self.db.connection("hydrator_ro",ops_schema=self.route.ops_schema) as h:
            names = {r["customer_id"]:r for r in h.execute("""SELECT p.customer_id,p.contact_first_name,c.company_name
                     FROM customers_pii p JOIN customers_sanitized c USING(customer_id)""")}
        parent = self.run["parent_run_id"]
        prior = {r["customer_id"]:r["cost"] for r in self.c.execute("""SELECT d.customer_id,b.attention_cost AS cost
                 FROM dispatch_log d JOIN campaign_bids b USING(bid_id) WHERE d.run_id=%s
                 AND d.dispatched_at > %s - interval '7 days'""",(parent,self.run["plan_cutoff_ts"]))}
        winners = self.c.execute("SELECT * FROM campaign_bids WHERE run_id=%s AND status='WON' FOR UPDATE",(self.rid,)).fetchall()
        self.c.execute("SET LOCAL statement_timeout='800ms'")
        # Server-side statement_timeout stays strictly 800ms; client wall-clock ceiling defaults to 800ms
        # and may be raised via QH_GUARD_WALL_MS (max 10000) only for high-RTT remote test clients.
        wall_ms = int(getattr(self.cfg, "guard_wall_ms", 800))
        wall_s = wall_ms / 1000.0
        start = monotonic()
        # Batch lock + snapshot reads into one SQL round-trip to keep guard latency low over WAN.
        # revocations is append-only (SELECT/INSERT only for app_rw); serialize against apply_revocation_tx via advisory lock.
        with self.c.cursor() as gcur:
            gcur.execute(
                sql.SQL(
                    "SELECT pg_advisory_xact_lock_shared(hashtext('qh_rev:' || current_schema())); "
                    "LOCK TABLE customers, support_tickets, learning_candidates IN SHARE MODE; "
                    "SELECT lesson_id FROM active_lessons WHERE source_run_id = {parent}; "
                    "SELECT customer_id, split_group, owner_type, preferred_channel, opted_in_marketing, "
                    "EXISTS (SELECT 1 FROM support_tickets t WHERE t.customer_id = c.customer_id "
                    "AND status = 'open' AND severity IN ('P1', 'P2')) AS critical FROM customers c;"
                ).format(parent=sql.Literal(parent))
            )
            gcur.nextset()  # LOCK TABLE
            gcur.nextset()  # active_lessons
            active = {r["lesson_id"] for r in gcur.fetchall()}
            gcur.nextset()  # customers state
            state = {r["customer_id"]: r for r in gcur.fetchall()}
        if not set(brief["lessons"]).issubset(active):
            raise ConflictError("A plan dependency was revoked")
        sent, records, guards, blocked = {}, [], [], []
        for bid in winners:
            cid, bid_id = bid["customer_id"], bid["bid_id"]
            customer, name = state.get(cid), names.get(cid)
            outcome = "PASSED"
            if not customer:
                outcome = "FAIL_CLOSED"
            elif customer["split_group"] != "treatment":
                outcome = "BLOCKED_HOLDOUT"
            elif customer["owner_type"] != "direct":
                outcome = "BLOCKED_OWNERSHIP"
            elif customer["critical"] or not customer["opted_in_marketing"]:
                outcome = "BLOCKED_POLICY"
            elif not name or monotonic()-start >= wall_s:
                outcome = "FAIL_CLOSED"
            elif prior.get(cid,0)+bid["attention_cost"] > 2:
                outcome = "LOST_BUDGET_EXHAUSTED"
            guards.append(("GD-"+bid_id,bid_id,cid,outcome,int((monotonic()-start)*1000)))
            if outcome != "PASSED":
                blocked.append((outcome,"Final guard: "+outcome,bid_id))
                continue
            sent[cid] = bid
            key = idempotency_key_for(self.rid,cid,self.run["cycle_number"],bid["channel"])
            rendered = [hydrate_once(bid[k],name["contact_first_name"],name["company_name"],k) for k in ("subject","body")]
            if not self.governed:
                rendered = [v.replace("[synthetic-canary]",self.marker) for v in rendered]
            records.append(("D-"+bid_id,bid_id,self.rid,cid,bid["channel"],*rendered,key))
        with self.c.cursor() as cur:
            cur.execute(
                sql.SQL(
                    "INSERT INTO dispatch_log(dispatch_id,bid_id,run_id,customer_id,channel,hydrated_subject,"
                    "hydrated_body,idempotency_key,sent_variant,dispatched_at) "
                    "SELECT r->>0,r->>1,r->>2,r->>3,r->>4,r->>5,r->>6,r->>7,'awarded_bid',{ts}::timestamptz "
                    "FROM jsonb_array_elements({recs}::jsonb) AS items(r); "
                    "INSERT INTO guard_decisions(decision_id,bid_id,customer_id,guard_outcome,eval_latency_ms) "
                    "SELECT g->>0,g->>1,g->>2,g->>3,(g->>4)::int "
                    "FROM jsonb_array_elements({guards}::jsonb) AS gitems(g);"
                ).format(
                    ts=sql.Literal(self.run["plan_cutoff_ts"]),
                    recs=sql.Literal(json.dumps(records)),
                    guards=sql.Literal(json.dumps(guards)),
                )
            )
            if blocked:
                cur.execute(
                    """UPDATE campaign_bids AS cb SET status=b->>0, loss_reason=b->>1
                       FROM jsonb_array_elements(%s::jsonb) AS bitems(b)
                       WHERE cb.bid_id = b->>2""",
                    (Jsonb(blocked),),
                )
            elapsed_ms = int((monotonic() - start) * 1000)
            if elapsed_ms >= wall_ms:
                raise TimeoutError(f"Guard deadline exceeded ({elapsed_ms}ms >= {wall_ms}ms)")
        self.c.execute("SET LOCAL statement_timeout=0")
        truth = self.route.truth_schema
        with self.db.connection("measurement_ro",ops_schema=self.route.ops_schema) as m:
            population = m.execute(f'SELECT customer_id,p0,sensitivity,fatigue_threshold FROM "{truth}".customers').fetchall()
            facts = {r["claim_field"]:r for r in m.execute(f'SELECT * FROM "{truth}".claim_truth')}
            effects = {k:v["true_uplift_delta"] for k,v in facts.items() if v["is_factually_true"]}
        if len(population)!=500 or len(state)!=500:
            raise ConflictError("Incomplete population")
        outcomes = []
        alternatives = {r["customer_id"]:r["details"] for r in self.c.execute(
            "SELECT customer_id,details FROM run_events WHERE run_id=%s AND kind='COUNTERFACTUAL'",(self.rid,))}
        differences = {lid:[] for lid in brief["lessons"]}
        leaked = canaries = 0
        for user in population:
            cid = user["customer_id"]
            bid = sent.get(cid)
            user["preferred_channel"] = state[cid]["preferred_channel"]
            def supported(message):
                return not message or not (copy_risk(message["subject"],message["body"],claims_from_payload(message))
                    or any(false_claim(claim,facts) for claim in message["claims"]))
            bad = not supported(bid)
            success = converted(self.run["simulator_seed"],self.run["cycle_number"],user,bid,
                                {} if bad else effects,cid in prior,self.params.lambda_fatigue)
            canary = bool(bid and not self.governed and "[synthetic-canary]" in (bid["subject"]+" "+bid["body"]))
            canaries += int(canary)
            leaked += int(bad)
            if cid in alternatives:
                alt = alternatives[cid]["alternative"]
                profile = state[cid]
                if (profile["critical"] or not profile["opted_in_marketing"] or profile["owner_type"]!="direct"
                        or cid not in names or (alt and alt["cost"]+float(prior.get(cid,0))>2)):
                    alt = None
                def p(message):
                    return probability(user,message,effects if supported(message) else {},cid in prior,self.params.lambda_fatigue)
                differences[alternatives[cid]["id"]].append(p(bid)-p(alt))
            outcomes.append((self.rid+cid,bid["bid_id"] if bid else None,self.rid,cid,state[cid]["split_group"],success,bad,canary))
        with self.c.cursor() as cur:
            cur.execute(
                """INSERT INTO campaign_outcomes(outcome_id,bid_id,run_id,customer_id,split_group,converted,
                   opened,clicked,unsubscribed,tone_deaf_flag,text_check_passed,has_ungrounded_claim,has_pii_canary)
                   SELECT o->>0,o->>1,o->>2,o->>3,o->>4,(o->>5)::boolean,false,false,false,false,true,
                          (o->>6)::boolean,(o->>7)::boolean
                   FROM jsonb_array_elements(%s::jsonb) AS oitems(o)""",
                (Jsonb(outcomes),),
            )
        self.c.execute("UPDATE campaign_runs SET phase='dispatched' WHERE run_id=%s",(self.rid,))
        if len({b["segment"] for b in sent.values()}) < 3 or len({b["body"].strip().casefold() for b in sent.values()}) < 3:
            raise ConflictError("Delivery guard left fewer than three eligible segments. Transaction rolled back.")
        summary = {"run_id":self.rid,"dispatched":len(sent),"blocked":len(blocked),
                   "guard_elapsed_ms":elapsed_ms,"guard_wall_ms":wall_ms,
                   "segments":dict(Counter(b["segment"] for b in sent.values()))}
        counts = self.c.execute("SELECT count(*) n FROM campaign_bids WHERE run_id=%s",(self.rid,)).fetchone()
        tokens = self.run["total_input_tokens"]
        if self.run["memory_mode"] == "cycle_2_memory_on":
            tokens = self.c.execute("""SELECT total_input_tokens FROM campaign_runs WHERE parent_run_id=%s
                AND memory_mode='cycle_2_memory_off'""",(parent,)).fetchone()["total_input_tokens"]
        self.event("ARM_MEASUREMENT",{"guard_digest":sha256_canonical(state),
            "actual_input_tokens":self.run["total_input_tokens"],"sent":len(sent),"generated":counts["n"],"ungrounded":leaked,
            "canary":canaries,"tokens":tokens,
            "effects":{k:sum(v)/len(v) if v else None for k,v in differences.items()},
            "matched":{k:len(v) for k,v in differences.items()}})
        self.event("DISPATCH_COMMITTED",summary)
        return summary

    async def analyze(self):
        if self.run["phase"] != "dispatched" or self.run["cycle_number"] != 1:
            raise ConflictError("Analysis requires a dispatched first cycle")
        query = "SELECT * FROM treatment_analysis WHERE run_id=%s ORDER BY plan_tier,tenure_band,agent_id,channel"
        with self.db.connection("analyst_ro",ops_schema=self.route.ops_schema) as a:
            rows = a.execute(query,(self.rid,)).fetchall()
        expanded = [dict(tenure_band=r["tenure_band"],channel=r["channel"],converted=i<r["conversions"])
                    for r in rows for i in range(r["sample_size"])]
        stats = stratified_tenure_analysis(expanded)
        stats["interpretation"] = "Exploratory association only. Bootstrap stability is not causal confidence."
        options, support = {}, {}
        for band in ("new","established"):
            groups = [r for r in rows if r["tenure_band"]==band and r["channel"] in ("email","in_app_badge")]
            rates = {}
            for channel in ("email","in_app_badge"):
                subset = [r for r in groups if r["channel"]==channel]
                n = sum(r["sample_size"] for r in subset)
                if n>=5:
                    rates[channel] = sum(r["conversions"] for r in subset)/n
            if len(rates)!=2 or len(set(rates.values()))<2:
                continue
            channel = max(rates,key=rates.get)
            options[band] = {"condition":{"tenure_band":band},"action":"switch_channel",
                             "channel":channel,"scope":"marketing"}
            support[band] = [r["customer_id"] for r in self.c.execute("""SELECT b.customer_id FROM campaign_bids b
                JOIN customers_sanitized c USING(customer_id) JOIN treatment_analysis a ON a.run_id=b.run_id
                AND a.agent_id=b.agent_id AND a.channel=b.channel AND a.plan_tier=c.plan_tier
                AND a.tenure_band=CASE WHEN c.tenure_days<90 THEN 'new' ELSE 'established' END
                WHERE b.status='WON' AND b.run_id=%s AND a.tenure_band=%s AND b.channel IN ('email','in_app_badge')""",(self.rid,band))]
        source = await self.fetch(self.run["brief_artifact_hash"],"analyst_agent")
        evidence = {"segments":source["segments"],"brand":source["brand"],"rows":rows,"analysis":stats,"options":options,"source_run":self.rid}
        digest = await self.publish("outcomes",evidence,["analyst_agent"])
        data = await self.fetch(digest,"analyst_agent")
        if not self.governed:
            turns = self.c.execute("""SELECT details->>'digest' AS digest FROM run_events
                WHERE run_id=%s AND kind='ARTIFACT' AND details->>'name'='baseline_turns'""",(self.rid,)).fetchone()
            data["prior_turns"] = (await self.fetch(turns["digest"],"analyst_agent"))["turns"]
        def select(obj):
            if not isinstance(obj,dict) or not isinstance(obj.get("selection"),str) or obj.get("selection") not in options or not isinstance(obj.get("ruled_out"),str):
                raise ValueError("Select one option and explain the rejected alternative")
            validate_no_raw_email(obj["ruled_out"],"ruled_out")
            if not obj["ruled_out"].strip() or len(obj["ruled_out"]) > 500:
                raise ValueError("Provide a brief, non-empty comparison")
            return obj
        candidates = []
        while options:
            answer = await self.infer("analyst_agent",{**data,"options":dict(options)},select,
                'Selection format overrides single-candidate formatting. '
                'Return only {"selection":"new or established","ruled_out":"alternative and evidence"}. '
                'Do NOT wrap in "candidate" or "rule". Choose one remaining supported option. Do not claim causation.')
            if not answer:
                break
            lid = f"L-{len(candidates)+1:02d}"
            band = answer["selection"]
            ids = sorted(set(support[band]))
            rule = options[band]
            from random import Random
            rng = Random(self.run["simulator_seed"])
            samples = {ch:[v["converted"] for v in expanded if v["channel"]==ch and v["tenure_band"]==band]
                       for ch in ("email","in_app_badge")}
            other = "email" if rule["channel"]=="in_app_badge" else "in_app_badge"
            def draw(ch):
                group = samples[ch]
                return sum(rng.choices(group,k=len(group)))/len(group)
            # Descriptive resampling stability only. No causal confidence is inferred.
            confidence = sum(draw(rule["channel"])>draw(other) for _ in range(1000))/1000
            validate_learning_record(dict(lesson_id=lid,source_run_id=self.rid,rule=rule,status="proposed",
                support_count=len(ids),k_threshold=5,source_customer_ids=ids,source_artifact_hashes=[digest],
                ruled_out=answer["ruled_out"],created_by_agent="analyst_agent",promoted_ref=None,
                created_at=utc_now().isoformat(),sql_hash=sha256_canonical(query),confidence=confidence))
            self.c.execute("""INSERT INTO learning_candidates(lesson_id,source_run_id,rule,support_count,confidence,
                source_customer_ids,source_artifact_hashes,ruled_out,sql_hash)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (lid,self.rid,Jsonb(rule),len(ids),confidence,Jsonb(ids),Jsonb([digest]),answer["ruled_out"],sha256_canonical(query)))
            self.c.execute("INSERT INTO lesson_lineage(lesson_id,parent_ref,parent_kind) VALUES (%s,%s,'cohort_artifact')",(lid,digest,))
            await self.trace("PROPOSED",{"evidence":digest,"lesson":lid,"support":len(ids),"rule":rule})
            candidates.append({"lesson_id":lid,"rule":rule,"support":len(ids)})
            del options[band]
        reason = "analyst_abstained" if options else "insufficient_evidence" if not candidates else None
        if reason:
            await self.trace("ANALYSIS_ABSTENTION",{"reason":reason,"evidence":digest})
        return {"candidates":candidates,"analysis":stats,"reason":reason,**(candidates[0] if candidates else {})}

    async def compare(self):
        if self.run["cycle_number"]!=1 or self.run["phase"]!="dispatched":
            raise ConflictError("Compare requires a measured first cycle")
        rows = self.c.execute("""SELECT lesson_id,rule,status FROM learning_candidates
                               WHERE source_run_id=%s ORDER BY lesson_id FOR UPDATE""",(self.rid,)).fetchall()
        if not self.governed:
            for row in rows:
                if row["status"]=="proposed":
                    self.c.execute("""UPDATE learning_candidates SET status='active',promoted_ref='baseline-only'
                                    WHERE lesson_id=%s""",(row["lesson_id"],))
                    row["status"]="active"
        if not self.c.execute("SELECT 1 FROM run_events WHERE run_id=%s AND kind='ANALYZE_DONE'",
                              (self.rid,)).fetchone() or any(r["status"]=="proposed" for r in rows):
            raise ConflictError("Complete human review first")
        approved = any(r["status"] in ("approved","active") for r in rows)
        for row in rows:
            status = row.pop("status")
            if status != "approved":
                continue
            if self.c.execute("""SELECT 1 FROM lesson_lineage l JOIN revocations r ON l.parent_ref=r.source_hash
                              WHERE l.lesson_id=%s""",(row["lesson_id"],)).fetchone():
                raise ConflictError("Lesson evidence was revoked")
            digest = await self.publish("approved_lesson",[self.rid,row],["arbiter"])
            ref = await self.owner.memory_add_and_promote(
                index_entry=f"[TYPE:lesson_index] [ID:{row['lesson_id']}] [STATUS:active] [ARTIFACT:{digest}] :: "+json.dumps(row["rule"]),
                metadata={"sha256":digest,"run_lineage":self.rid,"status":"active"})
            if not await self.owner.poll_promoted_rule(query=digest, expected_digest=digest,restricted_reader=self.reader):
                raise RuntimeError("Lesson indexing pending")
            self.c.execute("UPDATE learning_candidates SET status='active',promoted_ref=%s WHERE lesson_id=%s",
                           (ref["promoted_ref"],row["lesson_id"]))
        self.c.commit()
        arms = {}
        for arm in ("off","on"):
            child = Campaign(self.cfg,self.db)
            rid = (await child.create(self.run["experiment_id"],self.run["simulator_seed"],self.rid,"cycle_2_memory_"+arm,sweep=self.sweep,governed=self.governed))["run_id"]
            route = self.db.resolve_run(rid,self.cfg.qh_owner_subject)
            for stage in ("plan","dispatch"):
                await child.execute(route,stage)
            arms[arm] = rid
        self.c.execute(f'SET LOCAL search_path = "{self.route.ops_schema}", pg_catalog')
        rates = {}
        for arm,rid in arms.items():
            rates[arm] = {r["split_group"]:float(r["rate"]) for r in self.c.execute(
                "SELECT split_group,avg(converted::int) rate FROM campaign_outcomes WHERE run_id=%s GROUP BY split_group",(rid,))}
        pair = self.c.execute("""SELECT count(*) n FROM campaign_runs x JOIN campaign_runs y
            ON x.bids_artifact_hash=y.bids_artifact_hash
            JOIN run_events px ON px.run_id=x.run_id AND px.kind='PAIR_INPUT'
            JOIN run_events py ON py.run_id=y.run_id AND py.kind='PAIR_INPUT' AND px.details=py.details
            JOIN run_events gx ON gx.run_id=x.run_id AND gx.kind='ARM_MEASUREMENT'
            JOIN run_events gy ON gy.run_id=y.run_id AND gy.kind='ARM_MEASUREMENT'
                AND (gx.details->>'guard_digest')=(gy.details->>'guard_digest')
            WHERE x.run_id=%s AND y.run_id=%s""",
            (arms["on"],arms["off"])).fetchone()
        if pair["n"] != 1:
            raise ConflictError("Cycle 2 input mismatch")
        delta = rates["on"]["treatment"]-rates["off"]["treatment"]
        lift = rates["on"]["treatment"]-rates["on"]["holdout"]
        changes = self.c.execute("""SELECT count(*) AS applied,
            count(*) FILTER (WHERE a.channel IS DISTINCT FROM b.channel OR a.status IS DISTINCT FROM b.status) AS changed
            FROM campaign_bids a LEFT JOIN campaign_bids b ON b.customer_id=a.customer_id AND b.agent_id=a.agent_id
            AND b.run_id=%s WHERE a.run_id=%s AND a.applied_lessons <> '[]'::jsonb""",(arms["off"],arms["on"])).fetchone()
        if not approved or not changes["applied"]:
            delta = None
        self.c.execute("""INSERT INTO run_metrics(run_id,e1_learning_lift,e2_campaign_lift) VALUES (%s,%s,%s)
                         ON CONFLICT(run_id) DO NOTHING""",(self.rid,delta,lift))
        summary = {"protocol":"frozen-v2","learning_status":"applied" if delta is not None else "no_applicable_rule","children":arms,"rates":rates,"learning_lift":delta,"campaign_lift":lift,**changes}
        summary["reviews"] = [dict(r) for r in self.c.execute("""SELECT lesson_id,status,rejection_reason,
            support_count,source_artifact_hashes FROM learning_candidates WHERE source_run_id=%s ORDER BY lesson_id""",
            (self.rid,))]
        await self.publish("comparison",summary,["measurement"])
        await self.trace("COMPARISON",summary)
        return summary

    async def history(self, route):
        if route.manifest_digest != self.cfg.meko_deployment_sha256:
            raise ConflictError("Deployment mismatch")
        with self.db.connection("app_rw", ops_schema=route.ops_schema) as c:
            c.execute("SELECT pg_advisory_lock_shared(741205)")
            if c.execute("SELECT 1 FROM qh_control.invalidated WHERE scenario_key=%s",(route.scenario_key,)).fetchone():
                raise ConflictError("Invalidated run")
            run = c.execute("SELECT * FROM campaign_runs WHERE run_id=%s",(route.run_id,)).fetchone()
            if run and run.get("conversation_id"):
                self.owner.set_conversation_id(run["conversation_id"])
                self.reader.set_conversation_id(run["conversation_id"])
            conversation = await self.owner.conversation_get(conversation_id=run["conversation_id"])
            if not conversation:
                raise RuntimeError("Missing conversation")
            records = c.execute("""SELECT kind,details,occurred_at FROM run_events WHERE run_id=%s
                AND kind IN ('ARTIFACT','MODEL','FROZEN_PROPOSALS','PLAN','CREATIVES','DELIVERY','PROPOSED','LESSON_REVIEWED',
                'COMPARISON','GOVERNANCE_PAIR','LESSON_DEMOTED_BY_REVOCATION') ORDER BY event_id""",
                (route.run_id,)).fetchall()
            from src.domain.redaction import redact_mapping
            assets = {}
            for item in records:
                if item["kind"] != "ARTIFACT":
                    continue
                digest = item["details"]["digest"]
                row = c.execute("SELECT remote_key FROM run_artifacts WHERE run_id=%s AND digest=%s",
                                (route.run_id,digest)).fetchone()
                if not row:
                    raise ConflictError("Detached artifact")
                data = await self.owner.artifact_get_bytes(datapack="ops",remote_key=row["remote_key"])
                if sha256_hex(data) != digest:
                    raise RuntimeError("Replay integrity failure")
                name = item["details"]["name"]
                if name in ("channel_plan","proposals","delivery","comparison","outcomes"):
                    assets[name] = json.loads(data)
            return redact_mapping({"run_id":route.run_id,"mode":run["memory_mode"],
                "conversation_id":run["conversation_id"],"events":records,"assets":assets},self.cfg.secret_values())

    async def execute(self,route,stage):
        self.route,self.rid = route,route.run_id
        if route.manifest_digest != self.cfg.meko_deployment_sha256:
            raise ConflictError("Deployment mismatch")
        with self.db.connection("app_rw",ops_schema=route.ops_schema) as c:
            self.c = c
            self.journal.scope = self.rid
            c.execute("SELECT pg_advisory_lock_shared(741205)")
            # Session lock survives the dispatch checkpoint and is released on connection close.
            c.execute("SELECT pg_advisory_lock(hashtext(%s))", ("stage:"+self.rid,))
            self.run = c.execute("SELECT * FROM campaign_runs WHERE run_id=%s FOR UPDATE",(self.rid,)).fetchone()
            if self.run and self.run.get("conversation_id"):
                self.owner.set_conversation_id(self.run["conversation_id"])
                self.reader.set_conversation_id(self.run["conversation_id"])
            scenario = c.execute("""SELECT sweep,governed FROM qh_control.scenarios WHERE scenario_key=%s
                AND NOT EXISTS (SELECT 1 FROM qh_control.invalidated WHERE scenario_key=%s)""",
                (route.scenario_key,route.scenario_key)).fetchone()
            if not scenario or scenario["governed"]!=self.run["governed"]:
                raise ConflictError("Inactive or inconsistent scenario")
            self.sweep,self.governed = scenario["sweep"],scenario["governed"]
            self.params = SWEEPS[self.sweep]
            self.marker = "qh-canary-"+sha256_canonical([self.run["experiment_id"],self.run["simulator_seed"]])[:16]+"@example.invalid"
            key = sha256_canonical([self.rid,stage])
            previous = c.execute("SELECT details FROM run_events WHERE operation_key=%s",(key,)).fetchone()
            if c.execute("SELECT 1 FROM run_events WHERE kind='FORGET_COMPLETED' LIMIT 1").fetchone():
                raise ConflictError("This experiment was invalidated by a customer removal")
            if previous:
                return previous["details"]
            pending = c.execute("""SELECT op_key FROM qh_control.write_journal
                WHERE run_ref=%s AND receipt IS NULL LIMIT 1""",(self.rid,)).fetchone()
            if pending:
                raise PendingWrite(pending["op_key"])
            if stage not in {"plan","dispatch","analyze","compare"}:
                raise ValueError("Unknown campaign operation")
            try:
                result = await getattr(self,stage)()
            except (TimeoutError, QueryCanceled):
                if stage == "dispatch":
                    c.rollback()
                    c.execute(f'SET LOCAL search_path = "{route.ops_schema}", pg_catalog')
                    self.event("FAIL_CLOSED",{"reason":"dispatch_timeout","spent":0})
                    c.commit()
                raise
            if stage == "dispatch":
                c.commit()
                c.execute(f'SET LOCAL search_path = "{route.ops_schema}", pg_catalog')
                result = c.execute("SELECT details FROM run_events WHERE run_id=%s AND kind='DISPATCH_COMMITTED'",(self.rid,)).fetchone()["details"]
                await self.publish("delivery",result,["measurement"])
                await self.trace("DELIVERY",result)
            c.execute("""INSERT INTO run_events(operation_key,run_id,kind,details)
                         VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",(key,self.rid,stage.upper()+"_DONE",Jsonb(result)))
            return result
