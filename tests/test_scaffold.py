import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ScaffoldTests(unittest.TestCase):
    def test_local_links(self):
        for path in [*ROOT.glob("*.md"), *ROOT.glob("docs/*.md")]:
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf8")):
                if not link.startswith(("https://", "http://", "#")):
                    self.assertTrue((path.parent / link.split("#")[0]).is_file(), (path, link))

    def test_agent_boundary(self):
        bid = json.loads((ROOT / "contracts/bid_schema.json").read_text())
        self.assertFalse(bid["additionalProperties"])
        self.assertFalse({"category", "customer_id", "attention_cost", "status"} & bid["properties"].keys())
        self.assertEqual(len(bid["properties"]["agent_id"]["enum"]), 4)
        lesson = json.loads((ROOT / "contracts/learning_schema.json").read_text())
        self.assertEqual(lesson["properties"]["k_threshold"]["const"], 5)
        self.assertEqual(lesson["properties"]["created_by_agent"]["const"], "analyst_agent")

    def test_outcomes(self):
        prd = (ROOT / "docs/PRD.md").read_text(encoding="utf8")
        codes = set(re.findall(r"^  \d+\. `([A-Z_]+)`", prd.split("### FR-06")[1].split("### FR-07")[0], re.M))
        sql = (ROOT / "db/migrations/001_core.sql").read_text(encoding="utf8")
        allowed = sql.split("CREATE TABLE IF NOT EXISTS campaign_bids (")[1].split("status IN (")[1].split("))")[0]
        self.assertEqual(len(codes), 10)
        self.assertEqual(codes, set(re.findall(r"'([A-Z_]+)'", allowed)))
