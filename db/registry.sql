-- Apply once after roles.sql in the dedicated Meko AMP database.
BEGIN;
CREATE SCHEMA qh_control;
REVOKE ALL ON SCHEMA qh_control FROM PUBLIC;
CREATE TABLE qh_control.scenarios (
    scenario_key TEXT PRIMARY KEY CHECK (scenario_key ~ '^[0-9a-f]{32}$'), -- RESTRICTED
    experiment_id TEXT NOT NULL, -- RESTRICTED
    seed INTEGER NOT NULL, -- PUBLIC
    sweep TEXT NOT NULL, -- PUBLIC
    governed BOOLEAN NOT NULL, -- PUBLIC
    UNIQUE (experiment_id, seed, sweep, governed)
);
CREATE TABLE qh_control.runs (
    run_id TEXT PRIMARY KEY, -- RESTRICTED
    scenario_key TEXT NOT NULL REFERENCES qh_control.scenarios, -- RESTRICTED
    owner_subject TEXT NOT NULL, -- RESTRICTED
    manifest_digest TEXT NOT NULL CHECK (manifest_digest ~ '^[0-9a-f]{64}$') -- RESTRICTED
);
GRANT USAGE ON SCHEMA qh_control TO app_rw;
GRANT SELECT ON qh_control.scenarios TO app_rw;
GRANT SELECT, INSERT ON qh_control.runs TO app_rw;
COMMIT;
