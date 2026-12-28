"""Static contract checks. These never attest to Meko deployment readiness."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MekoContract(unittest.TestCase):
    def test_cloud_configuration(self):
        lines = (ROOT / ".env.example").read_text(encoding="utf8").splitlines()
        env = dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))
        self.assertEqual(env["QH_MODE"], "meko_cloud")
        self.assertEqual(env["MEKO_API_URL"], "https://mcp.mekodata.ai/mcp")
        self.assertFalse(any(key.startswith("OLLAMA_") for key in env))
        for key in ("MEKO_OWNER_API_KEY", "MEKO_AGENTS_API_KEY", "MEKO_AMP_DATABASE_ID",
                    "MEKO_AMP_WRITER_HOST", "MEKO_DEPLOYMENT_SHA256", "AMP_POSTGRES_DSN",
                    "MEKO_BRAND_DATAPACK_ID", "MEKO_RAW_DATAPACK_ID", "MEKO_OPS_DATAPACK_ID"):
            self.assertEqual(env[key], "")

    def test_amp_references(self):
        sql = (ROOT / "db/migrations/001_core.sql").read_text(encoding="utf8")
        for schema in ("ops", "truth"):
            self.assertIn(f'CREATE SCHEMA :"{schema}"', sql)
        self.assertIn("conversation_id TEXT UNIQUE", sql)
        self.assertIn("operation_key TEXT UNIQUE", sql)
        registry = sql.split("CREATE TABLE run_artifacts (")[1].split(");")[0]
        self.assertIn("remote_key TEXT NOT NULL", registry)
        self.assertIn("datapack_id TEXT NOT NULL", registry)
        self.assertNotIn("payload", registry.lower())

    def test_required_tools_and_gates(self):
        contract = (ROOT / "docs/MEKO.md").read_text(encoding="utf8")
        for name in ("artifact_put", "artifact_get", "knowledgebase_search", "memory_add",
                     "memory_promote", "conversation_create", "conversation_add_message",
                     "conversation_get", "track_token_usage"):
            self.assertIn(name, contract)
        architecture = (ROOT / "docs/ARCHITECTURE.md").read_text(encoding="utf8")
        for number in range(1, 11):
            self.assertEqual(architecture.count(f"| SPK-{number:02} |"), 1)
