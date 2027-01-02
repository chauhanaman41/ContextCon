"""Archive the reviewed synthetic trial records in the operations datapack."""
import asyncio
import json
import sys
import subprocess

from src.simulation.metrics import percentile_bootstrap_ci

from src.adapters.meko.adapter import OwnerMekoAdapter
from src.config import Settings, REPO_ROOT
from src.db import AmpDatabaseRouter
from src.services.workspace import Team, sha256_canonical


def summarize(records):
    if [r["seed"] for r in records]!=list(range(101,121)):
        raise ValueError("Exactly one record per predeclared seed 101 through 120 required.")
    first,second=zip(*(r["cycles"] for r in records))
    if any(a["activation"]!=b["activation"] or not a["activation"] for a,b in zip(first,second)):
        raise ValueError("Activation denominator changed")
    def delta(c):
        return (c["activationConversions"]-c["repeatBaseline"])/c["activation"]
    return {
        "synthetic":True,"seed_range":[101,120],
        "bootstrap_rate_difference":percentile_bootstrap_ci([delta(c) for c in second]),
        "leave_one_seed_out_range":[fn(sum(delta(c) for c in second if c is not omitted)/19
            for omitted in second) for fn in (min,max)],
        "cohort":sum(r["cohort"] for r in records),
        "eligible":sum(r["eligible"] for r in records),
        "cycles":[{**{key:sum(c[key] for c in group) for key in
                   ("activation","activationConversions","repeatBaseline","changed","holdout","holdoutConversions","planned")},
                   "activation_deferred":sum(c["assignment"].count("x") for c in group)} for group in (first,second)],
        "with_approved_activation_lesson":sum("activation" in c["approved"] for c in first),
        "ties":sum(delta(c)==0 for c in second),
        "negative_seeds":[r["seed"] for r,c in zip(records,second) if delta(c)<0],
    }


async def publish(full=False):
    records = []
    directory=REPO_ROOT/"docs"/"evidence"
    if full:
        directory=directory/"full"
    paths=[]
    for seed in (range(101,121) if full else (101,202,303)):
        paths.append(directory/f"paired-{seed}.json")
        record = json.loads(paths[-1].read_text(encoding="utf8"))
        if record["seed"] != seed or record["cohort"] != 360 or len(record["cycles"]) != 2:
            raise ValueError("Expected a completed synthetic trial.")
        records.append(record)
    replay=subprocess.run(["node",str(REPO_ROOT/"ui/scripts/verify-paired.mjs"),"--secondary",*map(str,paths)],
                          stdout=subprocess.PIPE,check=True)
    rotated=json.loads(replay.stdout)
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
    if full:
        summary=summarize(checked["records"])
        if [r["seed"] for r in rotated]!=[r["seed"] for r in checked["records"]]:
            raise ValueError("Secondary comparison order mismatch")
        summary["exploratory_rotate_nonconverters"]={
            "conversions":sum(row["rotated"] for row in rotated),
            "by_seed":rotated,
            "bootstrap_rate_difference":percentile_bootstrap_ci([
                (r["cycles"][1]["activationConversions"]-row["rotated"])/r["cycles"][1]["activation"]
                for r,row in zip(checked["records"],rotated)])}
        summary["records_sha256"]=receipt.local_sha256
        verified,aggregate=await team.exchange("analytics","paired-summary",summary)
        if verified!=summary:
            raise ValueError("Aggregate verification failed")
        print("Summary verified",aggregate.local_sha256)
        (directory/"summary.json").write_text(json.dumps(verified,indent=2)+"\n",encoding="utf8")


if __name__=="__main__" and sys.argv[1:] in (["--confirm-live"],["--confirm-live","--full"]):
    asyncio.run(publish("--full" in sys.argv))
