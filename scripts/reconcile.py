"""List pending writes or record operator-verified disposition. Never calls MCP."""
import argparse
import json

from psycopg.types.json import Jsonb
from src.config import Settings
from src.db import AmpDatabaseRouter
from src.services.recovery import safe_receipt, lost_inference_receipt


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--confirm-live",action="store_true")
    p.add_argument("--key")
    decision = p.add_mutually_exclusive_group()
    decision.add_argument("--confirmed-absent",action="store_true")
    decision.add_argument("--lost-inference",help="Verified usage JSON for a completed model call with lost output")
    decision.add_argument("--receipt",help="Verified receipt JSON with remote identifiers only")
    args = p.parse_args()
    if not args.confirm_live:
        return
    cfg = Settings.from_env()
    with AmpDatabaseRouter(cfg).connection("app_rw") as c:
        c.execute("SELECT pg_advisory_xact_lock_shared(741205)")
        if not args.key:
            for row in c.execute("""SELECT op_key,run_ref,tool,started_at FROM qh_control.write_journal
                                     WHERE receipt IS NULL ORDER BY started_at"""):
                print(json.dumps(row,default=str))
            return
        c.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",(args.key,))
        row = c.execute("SELECT tool,request_digest FROM qh_control.write_journal WHERE op_key=%s AND receipt IS NULL FOR UPDATE",
                        (args.key,)).fetchone()
        if not row:
            raise ValueError("Unknown or already reconciled operation")
        if args.confirmed_absent:
            c.execute("DELETE FROM qh_control.write_journal WHERE op_key=%s AND receipt IS NULL",(args.key,))
        elif args.receipt or args.lost_inference:
            if row["tool"]=="inference" and args.lost_inference:
                receipt = lost_inference_receipt(json.loads(args.lost_inference),cfg.model_id,row["request_digest"])
            elif row["tool"]!="inference" and args.receipt:
                receipt = safe_receipt(row["tool"],json.loads(args.receipt))
            else:
                raise ValueError("Receipt type does not match pending operation")
            if not receipt:
                raise ValueError("A verified remote identifier is required")
            c.execute("UPDATE qh_control.write_journal SET receipt=%s,acknowledged_at=now() WHERE op_key=%s",
                      (Jsonb(receipt),args.key))
        else:
            raise ValueError("Verify remote state before resolving this operation")


if __name__ == "__main__":
    main()
