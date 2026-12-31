"""Explicitly install the additive workspace schema and inspect live dependencies."""
import asyncio
import socket
import struct
import sys
import psycopg
from src.config import Settings, REPO_ROOT
from src.db import AmpDatabaseRouter
from src.services.campaign import Campaign

SPECIALISTS = ("research","segmentation","copy","channel","analytics")


def check_tls_request(cfg):
    """Ask the pinned writer whether it supports TLS. Never send login fields."""
    try:
        with socket.create_connection((cfg.meko_amp_writer_host,cfg.meko_amp_writer_port),8) as sock:
            sock.sendall(struct.pack("!II",8,80877103))
            reply = sock.recv(1)
            print("Postgres SSLRequest:",{b"S":"TLS offered",b"N":"TLS refused",
                  b"":"closed before TLS negotiation"}.get(reply,"unexpected response"))
    except OSError as exc:
        print("Writer unavailable:",type(exc).__name__)


async def main():
    cfg = Settings.from_env()
    if cfg.validate_cloud_mode() or not cfg.amp_admin_dsn:
        raise SystemExit("Check AMP / Meko configuration and bootstrap login")
    db = AmpDatabaseRouter(cfg)
    campaign = Campaign(cfg, db)
    failed = []
    print("Operator roles:", sorted(cfg.workspace_roles))
    try:
        with psycopg.connect(cfg.amp_admin_dsn, connect_timeout=8) as conn:
            conn.execute("SET LOCAL lock_timeout='5s'")
            conn.execute((REPO_ROOT/"db/workspace.sql").read_text(encoding="utf8"))
            conn.execute((REPO_ROOT/"db/auth_and_jobs.sql").read_text(encoding="utf8"))
        with db.connection("app_rw") as conn:
            for table,grants in (
                ("crm_workspace",["SELECT","INSERT","UPDATE"]),("crm_audit",["SELECT","INSERT"]),
                ("user_workspaces",["SELECT","INSERT","UPDATE","DELETE"]),
                ("workspace_members",["SELECT","INSERT","UPDATE","DELETE"]),
                ("workspace_invites",["SELECT","INSERT","UPDATE"]),
                ("workspace_jobs",["SELECT","INSERT","UPDATE"]),
                ("workspace_rate_events",["SELECT","INSERT","DELETE"]),
            ):
                for privilege in ("SELECT","INSERT","UPDATE","DELETE"):
                    allowed = conn.execute("SELECT has_table_privilege(current_user,%s,%s) ok",
                        ("qh_control."+table,privilege)).fetchone()["ok"]
                    if allowed != (privilege in grants):
                        raise RuntimeError("Unexpected grant")
        print("AMP migration and app_rw table privileges passed")
    except Exception as exc:
        print("AMP", type(exc).__name__, "connection closed" if "closed" in str(exc) else "setup failed")
        failed.append("AMP")
        if isinstance(exc,psycopg.OperationalError):
            check_tls_request(cfg)
    try:
        tools = await campaign.owner.list_tools()
        print("MCP tools",len(tools),[t["name"] for t in tools if "amp_" in t["name"]])
        print("Manifest checks",len(await campaign.verify()))
    except Exception as exc:
        print("Meko",type(exc).__name__)
        failed.append("Meko")
    for name in SPECIALISTS:
        try:
            campaign.reader_for(name,"preflight",required=True)
        except RuntimeError:
            failed.append(name)
    print("Blocked:",failed)
    return int(bool(failed))


if __name__=="__main__":
    if sys.argv[1:] != ["--confirm-live"]:
        raise SystemExit("Use --confirm-live to apply the workspace and membership migrations")
    sys.exit(asyncio.run(main()))
