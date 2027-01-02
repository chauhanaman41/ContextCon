"""Workspace-scoped metering and bounded retention of transient assistant data."""
import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import logging

from psycopg.types.json import Jsonb
from src.domain.canonical import sha256_canonical

LOG = logging.getLogger("quiet.operations")
CHAT_DAYS = 30
# Standard text list rates per million. Never substitute a zero price for unknown models.
RATES = {"gemini-3.5-flash-lite": (Decimal("0.30"), Decimal("2.50"))}


def meter_scope(workspace):
    return sha256_canonical(["workspace-inference",workspace])


def live_turns(turns, now=None):
    now = now or datetime.now(timezone.utc)
    kept = []
    for turn in turns[-40:]:
        try:
            at = datetime.fromisoformat(turn["at"])
            if now - timedelta(days=CHAT_DAYS) < at <= now:
                kept.append(turn)
        except (KeyError, TypeError, ValueError):
            continue
    return kept


def sweep(db):
    with db.connection("app_rw",statement_timeout_ms=10000) as c:
        if not c.execute("SELECT pg_try_advisory_xact_lock(741209) AS ok").fetchone()["ok"]:
            return
        # Only ephemeral conversation rows. Never expire CRM profiles, evidence or tombstones.
        rows=c.execute("""SELECT tenant,state FROM qh_control.crm_workspace
            WHERE tenant ~ '^quiet:[a-f0-9]{64}$'
            AND jsonb_array_length(state->'turns')>0
            AND (state->'turns'->0->>'at')::timestamptz <= now()-interval '30 days'
            LIMIT 200 FOR UPDATE SKIP LOCKED""").fetchall()
        for row in rows:
            state=row["state"]
            state["turns"]=live_turns(state["turns"])
            c.execute("UPDATE qh_control.crm_workspace SET state=%s, revision=revision+1 WHERE tenant=%s",
                      (Jsonb(state),row["tenant"]))
        # Keep counts and idempotency markers. Do not touch unresolved operations.
        c.execute("""UPDATE qh_control.write_journal
          SET receipt=(receipt-'parsed') || '{"expired":true}'::jsonb
          WHERE tool='inference' AND run_ref ~ '^quiet-[a-f0-9]{32}$'
          AND acknowledged_at<=now()-interval '30 days' AND receipt ? 'parsed'""")
        c.execute("DELETE FROM qh_control.workspace_rate_events WHERE at<now()-interval '24 hours'")
        c.execute("""UPDATE qh_control.workspace_invites SET email='expired@example.invalid'
            WHERE expires_at<now()-interval '30 days' AND email<>'expired@example.invalid'""")


        c.execute("""INSERT INTO qh_control.crm_workspace AS marker(tenant,revision,state)
          VALUES ('ops:chat-retention-v1',1,jsonb_build_object('last_success',clock_timestamp()))
          ON CONFLICT(tenant) DO UPDATE SET state=excluded.state,revision=marker.revision+1""")


async def maintain(db):
    while True:
        try:
            await asyncio.to_thread(sweep,db)
            LOG.info("Transient workspace retention sweep complete")
        except Exception as exc:
            LOG.warning("Workspace retention failed (%s)",type(exc).__name__)
        await asyncio.sleep(3600)


def costs(rows):
    calls=missing=unpriced=tokens=0
    estimate=Decimal(0)
    for row in rows:
        calls+=row["calls"]
        missing+=row["missing"]
        inputs,outputs=int(row["inputs"]),int(row["outputs"])
        tokens+=inputs+outputs
        price=RATES.get(row["model"])
        if price:
            estimate+=(price[0]*inputs+price[1]*outputs)/1_000_000
        else:
            unpriced+=row["calls"]-row["missing"]
    return dict(calls=calls,missing=missing,unpriced=unpriced,tokens=tokens,
                estimate_usd=str(round(estimate,6)) if calls>missing+unpriced else None)


def monitor(c,workspace,cfg):
    records=c.execute("""SELECT receipt->>'model_id' AS model,count(*) AS calls,
        count(*) FILTER (WHERE NOT (receipt ? 'input_tokens' AND receipt ? 'output_tokens')) AS missing,
        coalesce(sum((receipt->>'input_tokens')::bigint),0) AS inputs,
        coalesce(sum((receipt->>'output_tokens')::bigint),0) AS outputs
        FROM qh_control.write_journal WHERE tool='inference'
        AND started_at>now()-interval '24 hours' AND receipt->>'meter'=%s GROUP BY 1""",
        (meter_scope(workspace),)).fetchall()
    jobs=c.execute("""SELECT count(*) AS jobs, count(*) FILTER (WHERE status='failed') AS failures,
        count(*) FILTER (WHERE status IN ('queued','running') AND updated_at<now()-interval '15 minutes') AS stalled,
        percentile_cont(0.95) WITHIN GROUP (ORDER BY extract(epoch FROM updated_at-created_at)::float)
            FILTER (WHERE status='completed') AS p95_seconds
        FROM qh_control.workspace_jobs WHERE workspace_id=%s AND created_at>now()-interval '24 hours'""",
        (workspace,)).fetchone()
    used=c.execute("""SELECT count(*) AS plans FROM qh_control.workspace_rate_events
        WHERE workspace_id=%s AND action='plan' AND at>now()-interval '1 hour'""",(workspace,)).fetchone()
    retention=c.execute("""SELECT state->>'last_success' AS checked
        FROM qh_control.crm_workspace WHERE tenant='ops:chat-retention-v1'""").fetchone()
    return {**costs(records),**jobs,**used,"hourly_limit":cfg.plan_rate_limit_per_hour,
            "last_sweep":retention["checked"] if retention else None}


def chat_scope(pack,workspace,user,role):
    return "quiet:"+sha256_canonical([pack,workspace,user,role])


def forget_turns(c,pack,workspace,tenant,account,seal):
    """Include former teammates via the historical access ledger. Lock in stable order."""
    readers=c.execute("""SELECT DISTINCT actor,role_name FROM qh_control.crm_audit
                         WHERE tenant=%s""",(tenant,)).fetchall()
    scopes=[chat_scope(pack,workspace,row["actor"],row["role_name"]) for row in readers]
    if not scopes:
        return
    conversations=c.execute("""SELECT tenant,state FROM qh_control.crm_workspace
        WHERE tenant=ANY(%s) ORDER BY tenant FOR UPDATE""",(scopes,)).fetchall()
    refs=[]
    for conversation in conversations:
        key=conversation["tenant"]
        state=conversation["state"]
        turns=state.get("turns",[])
        ref=seal(key+":"+account)
        keep=[t for t in turns if t.get("ref")!=ref]
        if len(keep)==len(turns):
            continue
        refs.extend("quiet-"+t["op"][:32] for t in turns if t.get("ref")==ref and t.get("op"))
        state["turns"]=keep
        c.execute("UPDATE qh_control.crm_workspace SET state=%s, revision=revision+1 WHERE tenant=%s",
                  (Jsonb(state),key))
    if refs:
        c.execute("""UPDATE qh_control.write_journal
            SET receipt=(receipt-'parsed') || '{"expired":true}'::jsonb
            WHERE tool='inference' AND run_ref=ANY(%s) AND receipt ? 'parsed'""",(refs,))
