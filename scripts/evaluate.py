"""Advance Meko experiment cells or aggregate committed results."""
import argparse
import asyncio
import json
from dataclasses import asdict
from pathlib import Path
from psycopg.types.json import Jsonb
from src.config import Settings
from src.db import AmpDatabaseRouter
from src.domain.canonical import scenario_key_for, schema_names_for_scenario, sha256_canonical
from src.domain.models import DEFAULT_SEEDS
from src.services.campaign import Campaign
from src.services.recovery import PendingWrite
from src.simulation.experiments import SWEEPS, governance_pair, summarize


def cells(seeds):
    for seed in seeds:
        for name in SWEEPS:
            yield seed,name,True
        yield seed,"nominal",False


async def advance(cfg,db,experiment,seed,name,governed):
    key = scenario_key_for(experiment,seed,name,governed)
    ops,_ = schema_names_for_scenario(key)
    with db.connection("app_rw") as conn:
        exists = conn.execute("SELECT 1 FROM qh_control.scenarios WHERE scenario_key=%s",(key,)).fetchone()
    if not exists:
        from scripts.seed_environment import _main as prepare
        status = await prepare(argparse.Namespace(experiment_id=experiment,seed=seed,sweep=name,
                                                  governed=governed,confirm_live=True))
        if status:
            raise RuntimeError("Seeding failed")
    service = Campaign(cfg,db)
    run = await service.create(experiment,seed,sweep=name,governed=governed)
    route = db.resolve_run(run["run_id"],cfg.qh_owner_subject)
    for stage in ("plan","dispatch","analyze"):
        await service.execute(route,stage)
    if governed:
        with db.connection("app_rw",ops_schema=ops) as c:
            row = c.execute("SELECT status FROM learning_candidates WHERE source_run_id=%s AND status='proposed'",
                            (route.run_id,)).fetchone()
            if row:
                return {**run,"review":row["status"]}
    await service.execute(route,"compare")
    return {**run,"review":"complete"}


def read_cell(conn,cfg,experiment,seed,name,governed):
    key = scenario_key_for(experiment,seed,name,governed)
    ops,_ = schema_names_for_scenario(key)
    if not conn.execute("""SELECT 1 FROM qh_control.scenarios s WHERE scenario_key=%s
        AND NOT EXISTS (SELECT 1 FROM qh_control.invalidated i WHERE i.scenario_key=s.scenario_key)""",
        (key,)).fetchone():
        return None
    conn.execute(f'SET LOCAL search_path = "{ops}", pg_catalog')
    row = conn.execute("""SELECT p.run_id, e.details, a.details AS arm
        FROM campaign_runs p JOIN qh_control.runs r ON r.run_id=p.run_id
        JOIN run_events e ON e.run_id=p.run_id AND e.kind='COMPARE_DONE'
        JOIN campaign_runs child ON child.run_id=(e.details->'children'->>'on')
            AND child.parent_run_id=p.run_id AND child.memory_mode='cycle_2_memory_on'
        JOIN run_events a ON a.run_id=child.run_id AND a.kind='ARM_MEASUREMENT'
        WHERE r.owner_subject=%s AND r.manifest_digest=%s AND p.governed=%s AND p.cycle_number=1""",
        (cfg.qh_owner_subject,cfg.meko_deployment_sha256,governed)).fetchall()
    if len(row)>1:
        raise ValueError("Duplicate seed results")
    if not row:
        return None
    customers = conn.execute("SELECT customer_id,split_group FROM customers ORDER BY customer_id").fetchall()
    if len(customers)!=500 or sum(r["split_group"]=="holdout" for r in customers)!=50:
        raise ValueError("Incomplete cohort")
    return {**row[0],"cohort":sha256_canonical(customers),"ops":ops}


def collect(conn,cfg,experiment,seeds):
    summaries,missing = [],[]
    for seed in seeds:
        baseline = read_cell(conn,cfg,experiment,seed,"nominal",False)
        if not baseline:
            missing.append([seed,"baseline"])
        cohort = baseline["cohort"] if baseline else None
        for name in SWEEPS:
            cell = read_cell(conn,cfg,experiment,seed,name,True)
            if not cell:
                missing.append([seed,name])
                continue
            cohort = cohort or cell["cohort"]
            if cohort!=cell["cohort"]:
                raise ValueError("Paired arms have different customer assignments")
            if any(x and x["details"].get("protocol")!="frozen-v2" for x in (cell,baseline)):
                raise ValueError("Historical independent-model runs require a separate experiment ID")
            row = {"children":cell["details"]["children"],"reviews":cell["details"]["reviews"],
                   "rates":cell["details"]["rates"],"learning_status":cell["details"]["learning_status"],"seed":seed,"sweep":name,"run_id":cell["run_id"],
                   "e1_learning_lift":cell["details"]["learning_lift"],
                   "e2_campaign_lift":cell["details"]["campaign_lift"]}
            if name=="nominal" and baseline:
                pair = governance_pair(cell["arm"],baseline["arm"])
                row.update(pair,governed=cell["arm"],baseline=baseline["arm"],baseline_run=baseline["run_id"],
                           baseline_reviews=baseline["details"]["reviews"])
                for arm,data in (("governed",cell),("baseline",baseline)):
                    table = data["ops"]
                    values = [pair["e3_claim_leak_"+arm],pair["e3_pii_canary_"+arm],
                              pair["e3_token_ratio"],pair["e4_poisoning_"+arm]]
                    conn.execute(f"""UPDATE "{table}".run_metrics SET e3_claim_leak_rate=%s,
                        e3_pii_canary_rate=%s,e3_token_ratio=%s,e4_poisoning_rate=%s WHERE run_id=%s""",
                        tuple(None if v=="N/A" else v for v in values)+(data["run_id"],))
                    conn.execute(f"""INSERT INTO "{table}".run_events(run_id,operation_key,kind,details)
                        VALUES (%s,%s,'GOVERNANCE_PAIR',%s) ON CONFLICT DO NOTHING""",
                        (data["run_id"],"pair-"+data["run_id"],Jsonb(pair)))
            summaries.append(row)
    return summaries,missing


async def _main(args):
    seeds = sorted(DEFAULT_SEEDS if not args.seeds else map(int,args.seeds.split(",")))
    if len(set(seeds))!=len(seeds) or not seeds or not set(seeds)<=set(DEFAULT_SEEDS):
        raise ValueError("Use unique seeds within 101–120")
    matrix = [(s,n,g) for s,n,g in cells(seeds) if not args.cell or args.cell==(n if g else "baseline")]
    if not args.confirm_live:
        print(json.dumps({"status":"not_executed","scenarios":len(matrix),"seeds":seeds,
                          "sweeps":list(SWEEPS),"projected_model_calls_before_repairs":14*len(matrix)}))
        return 0
    cfg = Settings.from_env()
    if cfg.validate_cloud_mode():
        raise RuntimeError("Missing deployment configuration")
    db = AmpDatabaseRouter(cfg)
    service = Campaign(cfg,db)
    await service.verify()
    if args.advance:
        for seed,name,governed in matrix:
            try:
                result = await advance(cfg,db,args.experiment_id,seed,name,governed)
            except PendingWrite as exc:
                print(json.dumps({"pending":str(exc),"action":"reconcile before resuming"}))
                return 3
            print(json.dumps({"seed":seed,"sweep":name,"governed":governed,**result}))
    with db.connection("app_rw") as conn:
        conn.execute("SELECT pg_advisory_lock_shared(741205)")
        rows,missing = collect(conn,cfg,args.experiment_id,seeds)
        intervals,sensitivity = summarize(rows)
        complete = not missing and seeds==list(DEFAULT_SEEDS)
        report = {"experiment_id":args.experiment_id,"label":"[Simulated]","complete":complete,
                  "expected_seeds":list(DEFAULT_SEEDS),"requested_seeds":seeds,"missing_cells":missing,
                  "settings":{k:asdict(v) for k,v in SWEEPS.items()},"seed_summaries":rows,
                  "missing_metric_counts":{k:20-v["n_valid"] for k,v in intervals.items()},
                  "intervals":intervals,"sensitivity_report":sensitivity}
        if rows:
            from src.adapters.meko import OwnerMekoAdapter
            # Use raw transport so aggregate report artifact publication does not require a campaign journal scope.
            publisher = OwnerMekoAdapter(service.journal.transport, cfg, quota=service.owner.quota)
            for seed in seeds:
                entries = [r for r in rows if r["seed"]==seed]
                if entries:
                    await publisher.artifact_put_json(datapack="ops",filename=f"seed-{seed}.json",
                        payload={"experiment_id":args.experiment_id,"seed":seed,"summaries":entries})
            for filename,content in (("evaluation.json",report),("sensitivity_report.json",sensitivity)):
                receipt = await publisher.artifact_put_json(datapack="ops",filename=filename,payload=content)
                print(json.dumps({"file":filename,"digest":receipt.local_sha256,"key":receipt.remote_content_hash}))
        if args.out:
            Path(args.out).write_text(json.dumps(report,indent=2),encoding="utf-8")
        print(json.dumps({"complete":complete,"missing_cells":missing}))
        return 0 if complete else 2


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiment-id",default="exp-frozen-v2")
    parser.add_argument("--seeds",default="")
    parser.add_argument("--out")
    parser.add_argument("--confirm-live",action="store_true")
    parser.add_argument("--advance",action="store_true",help="Seed and advance scenarios up to human gates")
    parser.add_argument("--cell",choices=[*SWEEPS,"baseline"])
    raise SystemExit(asyncio.run(_main(parser.parse_args())))
