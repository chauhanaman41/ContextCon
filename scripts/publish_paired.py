"""Archive the reviewed synthetic trial records in the operations datapack."""
import asyncio
import json
import sys

from src.adapters.meko.adapter import OwnerMekoAdapter
from src.config import Settings, REPO_ROOT
from src.db import AmpDatabaseRouter
from src.services.workspace import Team, sha256_canonical


async def publish():
    records = []
    for seed in (101,202,303):
        record = json.loads((REPO_ROOT / "docs" / "evidence" / f"paired-{seed}.json").read_text(encoding="utf8"))
        if record["seed"] != seed or record["cohort"] != 360 or len(record["cycles"]) != 2:
            raise ValueError("Expected a completed synthetic trial.")
        records.append(record)
    report = {"version":"quiet-trial-v1","synthetic":True,"records":records,
              "comparison":"Activation targeting vs frozen cycle-one repeat under paired cycle-two draws"}
    cfg = Settings.from_env()
    team = Team(cfg,AmpDatabaseRouter(cfg),"paired-"+sha256_canonical(report)[:32])
    # Reuse the manifest verification session for this standalone content-addressed
    # archive. No CRM state, conversation messages or memory promotions are changed.
    verifier = OwnerMekoAdapter(team.service.journal.transport,cfg,quota=team.owner.quota)
    team.conv = await verifier.ensure_conversation_id()
    await team.service.verify(conversation_id=team.conv)
    team.owner.set_conversation_id(team.conv)
    checked,receipt = await team.exchange("analytics","paired-results",report)
    if checked != report:
        raise ValueError("Report retrieval mismatch.")
    print("Meko verified",receipt.local_sha256)


if __name__=="__main__" and sys.argv[1:]==["--confirm-live"]:
    asyncio.run(publish())
