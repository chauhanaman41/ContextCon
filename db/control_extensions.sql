-- Apply after registry.sql. Receipts include validated synthetic inference results. Never store raw prompts.
CREATE TABLE IF NOT EXISTS qh_control.write_journal (
    op_key TEXT PRIMARY KEY, run_ref TEXT NOT NULL, tool TEXT NOT NULL,
    request_digest TEXT NOT NULL, receipt JSONB,
    started_at TIMESTAMPTZ DEFAULT now(), acknowledged_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS qh_control.forget_receipts (
    tombstone TEXT PRIMARY KEY, actor TEXT NOT NULL, deleted_count INTEGER NOT NULL,
    affected_scenarios INTEGER NOT NULL, removed_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE IF NOT EXISTS qh_control.invalidated (
    scenario_key TEXT PRIMARY KEY REFERENCES qh_control.scenarios, invalidated_at TIMESTAMPTZ DEFAULT now()
);
GRANT SELECT,INSERT,UPDATE,DELETE ON qh_control.write_journal TO app_rw;
GRANT SELECT,INSERT ON qh_control.forget_receipts,qh_control.invalidated TO app_rw;
CREATE TABLE IF NOT EXISTS qh_control.request_keys (
    key_digest TEXT PRIMARY KEY, request_digest TEXT NOT NULL
);
GRANT SELECT, INSERT ON qh_control.request_keys TO app_rw;
CREATE INDEX IF NOT EXISTS pending_writes ON qh_control.write_journal(run_ref) WHERE receipt IS NULL;
