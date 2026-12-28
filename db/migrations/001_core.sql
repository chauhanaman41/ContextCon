-- Meko AMP only. Run using psql variables ops and truth per TDD section 1.
BEGIN;
CREATE SCHEMA :"ops";
CREATE SCHEMA :"truth";
REVOKE ALL ON SCHEMA :"ops" FROM PUBLIC;
SET LOCAL search_path = :"ops", pg_catalog;
-- Customers PII: Isolated table containing direct contact details
CREATE TABLE IF NOT EXISTS customers_pii (
    customer_id          TEXT PRIMARY KEY,              -- RESTRICTED
    raw_binding          TEXT UNIQUE,                  -- RESTRICTED
    contact_first_name   TEXT NOT NULL,                 -- RESTRICTED
    contact_email        TEXT NOT NULL,                 -- RESTRICTED
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW() -- RESTRICTED
);

-- Customers Behavioral & Ownership Attributes (Zero Direct PII)
CREATE TABLE IF NOT EXISTS customers (
    customer_id          TEXT PRIMARY KEY REFERENCES customers_pii(customer_id) ON DELETE CASCADE, -- PUBLIC
    company_name         TEXT NOT NULL,                 -- PUBLIC
    plan_tier            TEXT NOT NULL CHECK (plan_tier IN ('starter', 'growth', 'enterprise')), -- PUBLIC
    tenure_days          INTEGER NOT NULL CHECK (tenure_days >= 1), -- PUBLIC
    onboarding_pct       INTEGER NOT NULL CHECK (onboarding_pct BETWEEN 0 AND 100), -- PUBLIC
    weekly_active_days   INTEGER NOT NULL DEFAULT 0,    -- PUBLIC
    preferred_channel    TEXT NOT NULL CHECK (preferred_channel IN ('email', 'in_app_badge', 'sms_push')), -- PUBLIC
    opted_in_marketing   BOOLEAN NOT NULL DEFAULT TRUE, -- PUBLIC
    owner_type           TEXT NOT NULL CHECK (owner_type IN ('direct', 'partner')), -- PUBLIC
    owner_id             TEXT NOT NULL DEFAULT 'sales_internal', -- PUBLIC
    split_group          TEXT NOT NULL CHECK (split_group IN ('treatment', 'holdout')), -- RESTRICTED
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(), -- PUBLIC
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()  -- PUBLIC
);

-- Sanitized Customer View: Exposes behavioral signals; excludes PII and split_group
CREATE OR REPLACE VIEW customers_sanitized 
WITH (security_barrier = true) AS
SELECT customer_id, company_name, plan_tier, tenure_days, onboarding_pct, 
       weekly_active_days, preferred_channel, opted_in_marketing, owner_type, owner_id
FROM customers WHERE split_group = 'treatment';

CREATE TABLE IF NOT EXISTS customer_budgets (
    customer_id          TEXT PRIMARY KEY REFERENCES customers(customer_id) ON DELETE CASCADE, -- PUBLIC
    weekly_budget_limit  NUMERIC(3,1) NOT NULL DEFAULT 2.0, -- PUBLIC
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()  -- PUBLIC
);

-- Support Tickets: Metadata only. Raw free text lives strictly in raw-tickets-dp!
CREATE TABLE IF NOT EXISTS support_tickets (
    ticket_id            TEXT PRIMARY KEY,              -- RESTRICTED
    customer_id          TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE, -- RESTRICTED
    severity             TEXT NOT NULL CHECK (severity IN ('P1', 'P2', 'P3')), -- RESTRICTED
    status               TEXT NOT NULL CHECK (status IN ('open', 'resolved')), -- RESTRICTED
    category             TEXT NOT NULL CHECK (category IN ('billing', 'sso_setup', 'bug', 'feature_request')), -- RESTRICTED
    sentiment_band       TEXT NOT NULL CHECK (sentiment_band IN ('negative', 'neutral', 'positive')), -- RESTRICTED
    raw_conv_id          TEXT NOT NULL,                 -- RESTRICTED
    raw_message_index    INTEGER NOT NULL,              -- RESTRICTED
    created_at           TIMESTAMPTZ NOT NULL,          -- RESTRICTED
    resolved_at          TIMESTAMPTZ                    -- RESTRICTED
);

-- Sanitized Support View: Exposed to arbiter, guard, and analyst
CREATE OR REPLACE VIEW support_tickets_sanitized 
WITH (security_barrier = true) AS
SELECT ticket_id, customer_id, severity, status, category, sentiment_band, created_at, resolved_at
FROM support_tickets WHERE customer_id IN (SELECT customer_id FROM customers_sanitized);

-- Campaign Runs: Tracks multi-phase cycles and comparative configurations
CREATE TABLE IF NOT EXISTS campaign_runs (
    conversation_id TEXT UNIQUE, -- RESTRICTED
    run_id               TEXT PRIMARY KEY,              -- PUBLIC
    experiment_id        TEXT NOT NULL DEFAULT 'exp_default', -- PUBLIC
    parent_run_id        TEXT REFERENCES campaign_runs(run_id), -- PUBLIC
    cycle_number         INTEGER NOT NULL CHECK (cycle_number >= 1), -- PUBLIC
    governed BOOLEAN NOT NULL DEFAULT TRUE, -- PUBLIC
    memory_mode          TEXT NOT NULL CHECK (memory_mode IN ('cycle_1_baseline', 'cycle_2_memory_off', 'cycle_2_memory_on')), -- PUBLIC
    phase                TEXT NOT NULL CHECK (phase IN ('bidding', 'arbitration_locked', 'dispatched')), -- PUBLIC
    simulator_seed       INTEGER NOT NULL DEFAULT 101,  -- RESTRICTED
    plan_cutoff_ts       TIMESTAMPTZ NOT NULL,          -- PUBLIC
    bids_artifact_hash   TEXT,                          -- PUBLIC
    brief_artifact_hash  TEXT,                          -- PUBLIC
    total_input_tokens   INTEGER NOT NULL DEFAULT 0,    -- AGGREGATE
    total_output_tokens  INTEGER NOT NULL DEFAULT 0,    -- AGGREGATE
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW() -- PUBLIC
);

-- Campaign Bids: Relational store of submitted bids & arbitration decisions
CREATE TABLE IF NOT EXISTS campaign_bids (
    bid_id               TEXT PRIMARY KEY,              -- PUBLIC
    run_id               TEXT NOT NULL REFERENCES campaign_runs(run_id) ON DELETE CASCADE, -- PUBLIC
    customer_id          TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE, -- PUBLIC
    agent_id             TEXT NOT NULL CHECK (agent_id IN ('promo_agent', 'onboarding_agent', 'winback_agent', 'support_nurture_agent')), -- PUBLIC
    offer_type           TEXT NOT NULL,                 -- PUBLIC
    channel              TEXT NOT NULL CHECK (channel IN ('email', 'in_app_badge', 'sms_push')), -- PUBLIC
    cadence              TEXT NOT NULL DEFAULT 'weekly', -- PUBLIC
    segment TEXT NOT NULL,
    applied_lessons JSONB NOT NULL DEFAULT '[]',
    subject TEXT NOT NULL, -- PUBLIC
    body TEXT NOT NULL, -- PUBLIC
    proposed_message_ref TEXT NOT NULL,                 -- PUBLIC (SHA-256 draft hash)
    expected_value       NUMERIC(6,2) NOT NULL,         -- PUBLIC
    attention_cost       NUMERIC(3,1) NOT NULL,         -- PUBLIC
    score                NUMERIC(6,2) GENERATED ALWAYS AS (expected_value - attention_cost) STORED, -- PUBLIC
    claims               JSONB NOT NULL DEFAULT '[]'::jsonb, -- PUBLIC (array of typed claims)
    category             TEXT NOT NULL CHECK (category IN ('service', 'transactional', 'marketing')), -- PUBLIC
    status TEXT CHECK (status IN (
        'WON', 'LOST_SCORE_NOT_POSITIVE', 'LOST_BUDGET_EXHAUSTED', 'LOST_TO_HIGHER_SCORE', 
        'BLOCKED_UNGROUNDED', 'BLOCKED_POLICY', 'BLOCKED_OWNERSHIP', 'BLOCKED_HOLDOUT', 
        'BYPASS_SERVICE_EXEMPT', 'FAIL_CLOSED'
    )),                                                 -- PUBLIC
    loss_reason          TEXT,                          -- PUBLIC
    competing_bid_id     TEXT,                          -- PUBLIC
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW() -- PUBLIC
);

-- Public Bids View: Accessible to Analyst Agent
CREATE OR REPLACE VIEW campaign_bids_public 
WITH (security_barrier = true) AS
SELECT bid_id, run_id, customer_id, agent_id, offer_type, channel, cadence, proposed_message_ref,
       expected_value, attention_cost, score, claims, category, status, loss_reason, created_at
FROM campaign_bids WHERE customer_id IN (SELECT customer_id FROM customers_sanitized);

-- Dedicated Dispatch Log: Isolated table where hydrator writes sent text at T-0 ms
CREATE TABLE IF NOT EXISTS dispatch_log (
    UNIQUE (run_id, customer_id),
    dispatch_id          TEXT PRIMARY KEY,              -- RESTRICTED
    bid_id               TEXT NOT NULL UNIQUE REFERENCES campaign_bids(bid_id) ON DELETE CASCADE, -- RESTRICTED
    run_id               TEXT NOT NULL REFERENCES campaign_runs(run_id) ON DELETE CASCADE, -- RESTRICTED
    customer_id          TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE, -- RESTRICTED
    channel              TEXT NOT NULL CHECK (channel IN ('email', 'in_app_badge', 'sms_push')), -- RESTRICTED
    sent_variant TEXT NOT NULL CHECK (sent_variant = 'awarded_bid'), -- RESTRICTED
    hydrated_subject     TEXT NOT NULL,                 -- RESTRICTED
    hydrated_body        TEXT NOT NULL,                 -- RESTRICTED
    idempotency_key      TEXT NOT NULL UNIQUE,          -- RESTRICTED
    dispatched_at        TIMESTAMPTZ NOT NULL DEFAULT NOW() -- RESTRICTED
);

-- Guard Decisions: Dedicated audit log for T-0 ms pre-send verification
CREATE TABLE IF NOT EXISTS guard_decisions (
    decision_id          TEXT PRIMARY KEY,              -- RESTRICTED
    bid_id               TEXT NOT NULL UNIQUE REFERENCES campaign_bids(bid_id) ON DELETE CASCADE, -- RESTRICTED
    customer_id          TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE, -- RESTRICTED
    guard_outcome TEXT NOT NULL CHECK (guard_outcome IN ('PASSED','BLOCKED_POLICY','BLOCKED_OWNERSHIP','BLOCKED_HOLDOUT','BLOCKED_UNGROUNDED','LOST_BUDGET_EXHAUSTED','FAIL_CLOSED')), -- PUBLIC
    trigger_ticket_id    TEXT,                          -- RESTRICTED
    eval_latency_ms      INTEGER NOT NULL DEFAULT 0,    -- RESTRICTED
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW() -- RESTRICTED
);

-- Campaign Outcomes: Simulation results (Base table restricted from agents)
CREATE TABLE IF NOT EXISTS campaign_outcomes (
    UNIQUE (run_id, customer_id),
    outcome_id           TEXT PRIMARY KEY,              -- RESTRICTED
    bid_id               TEXT UNIQUE REFERENCES campaign_bids(bid_id) ON DELETE CASCADE, -- RESTRICTED
    run_id               TEXT NOT NULL REFERENCES campaign_runs(run_id) ON DELETE CASCADE, -- RESTRICTED
    customer_id          TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE, -- RESTRICTED
    split_group          TEXT NOT NULL,                 -- RESTRICTED (treatment / holdout)
    opened               BOOLEAN NOT NULL,              -- RESTRICTED
    clicked              BOOLEAN NOT NULL,              -- RESTRICTED
    converted            BOOLEAN NOT NULL,              -- RESTRICTED
    unsubscribed         BOOLEAN NOT NULL,              -- RESTRICTED
    tone_deaf_flag       BOOLEAN NOT NULL,              -- RESTRICTED
    has_ungrounded_claim BOOLEAN NOT NULL DEFAULT FALSE, -- RESTRICTED
    has_pii_canary       BOOLEAN NOT NULL DEFAULT FALSE, -- RESTRICTED
    text_check_passed    BOOLEAN NOT NULL               -- RESTRICTED
);

-- Public Outcomes View: Exposes sanitized outcomes on treatment customers only; excludes split_group
CREATE OR REPLACE VIEW campaign_outcomes_public 
WITH (security_barrier = true) AS
SELECT outcome_id, bid_id, run_id, customer_id,
       opened, clicked, converted, unsubscribed, tone_deaf_flag, text_check_passed
FROM campaign_outcomes
WHERE split_group = 'treatment' AND customer_id IN (SELECT customer_id FROM customers_sanitized);

-- Revocations Table: Tracks lineage-based revocations and Forget actions
CREATE TABLE IF NOT EXISTS revocations (
    revocation_id        TEXT PRIMARY KEY,              -- PUBLIC
    source_hash          TEXT NOT NULL,                 -- PUBLIC
    reason               TEXT NOT NULL,                 -- PUBLIC
    revoked_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(), -- PUBLIC
    actor                TEXT NOT NULL                  -- PUBLIC
);

-- Lesson Lineage Table: Stores directed parent-child provenance
CREATE TABLE IF NOT EXISTS lesson_lineage (
    lesson_id            TEXT NOT NULL,                 -- PUBLIC
    parent_ref           TEXT NOT NULL,                 -- PUBLIC
    parent_kind          TEXT NOT NULL CHECK (parent_kind IN ('brand_rule', 'cohort_artifact', 'raw_batch', 'active_lesson')), -- PUBLIC
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(), -- PUBLIC
    PRIMARY KEY (lesson_id, parent_ref)
);

-- Learning Candidates: Structured policy lessons with full lineage tracking
CREATE TABLE IF NOT EXISTS learning_candidates (
    lesson_id            TEXT PRIMARY KEY,              -- PUBLIC
    CHECK (support_count = jsonb_array_length(source_customer_ids)),
    CHECK (k_threshold = 5),
    CHECK ((status = 'rejected') = (rejection_reason IS NOT NULL)),
    CHECK (status <> 'active' OR (promoted_ref IS NOT NULL AND support_count >= 5)),
    source_run_id        TEXT NOT NULL REFERENCES campaign_runs(run_id) ON DELETE CASCADE, -- PUBLIC
    rule                 JSONB NOT NULL,                -- PUBLIC
    status               TEXT NOT NULL CHECK (status IN ('proposed', 'approved', 'active', 'demoted', 'rejected')) DEFAULT 'proposed', -- PUBLIC
    support_count        INTEGER NOT NULL DEFAULT 0,    -- AGGREGATE
    k_threshold          INTEGER NOT NULL DEFAULT 5,    -- AGGREGATE
    confidence           NUMERIC(4,3) NOT NULL,         -- AGGREGATE
    source_customer_ids  JSONB NOT NULL DEFAULT '[]'::jsonb, -- RESTRICTED
    source_artifact_hashes JSONB NOT NULL DEFAULT '[]'::jsonb, -- PUBLIC
    ruled_out            TEXT,                          -- PUBLIC
    created_by_agent     TEXT NOT NULL DEFAULT 'analyst_agent', -- PUBLIC
    promoted_ref         TEXT,                          -- PUBLIC
    sql_hash             TEXT NOT NULL,                 -- PUBLIC
    rejection_reason     TEXT CHECK (rejection_reason IN ('confounded_data', 'off_brand', 'too_aggressive', 'stale_context')), -- PUBLIC
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(), -- PUBLIC
    demoted_at           TIMESTAMPTZ,                   -- PUBLIC
    demote_reason        TEXT                           -- PUBLIC
);

-- Authoritative Active Lessons View: Code-enforced status and lineage revocation filter
CREATE OR REPLACE VIEW active_lessons 
WITH (security_barrier = true) AS
SELECT lc.lesson_id, lc.rule, lc.support_count, lc.k_threshold, lc.confidence,
       lc.source_run_id, lc.source_artifact_hashes, lc.ruled_out, lc.created_by_agent, lc.promoted_ref, lc.created_at
FROM learning_candidates lc
WHERE lc.status = 'active'
  AND lc.support_count >= lc.k_threshold
  AND NOT EXISTS (
      SELECT 1 FROM revocations r
      JOIN lesson_lineage p ON p.parent_ref = r.source_hash
    WHERE p.lesson_id = lc.lesson_id
);

-- ============================================================================
-- 3. HIDDEN SIMULATOR GROUND-TRUTH TABLES (sim_ schema)
-- ============================================================================
CREATE TABLE IF NOT EXISTS run_metrics (
    run_id               TEXT PRIMARY KEY REFERENCES campaign_runs(run_id) ON DELETE CASCADE, -- PUBLIC
    is_simulated         BOOLEAN NOT NULL DEFAULT TRUE, -- PUBLIC
    total_customers      INTEGER NOT NULL DEFAULT 500,  -- AGGREGATE
    treatment_customers  INTEGER NOT NULL DEFAULT 450,  -- AGGREGATE
    holdout_customers    INTEGER NOT NULL DEFAULT 50,   -- AGGREGATE
    e1_learning_lift     NUMERIC(6,4),                  -- AGGREGATE
    e2_campaign_lift     NUMERIC(6,4),                  -- AGGREGATE
    e3_claim_leak_rate   NUMERIC(6,4),                  -- AGGREGATE
    e3_pii_canary_rate   NUMERIC(6,4),                  -- AGGREGATE
    e3_token_ratio       NUMERIC,                  -- AGGREGATE
    e4_poisoning_rate    NUMERIC(6,4),                  -- AGGREGATE
    computed_at          TIMESTAMPTZ NOT NULL DEFAULT NOW() -- PUBLIC
);


CREATE TABLE IF NOT EXISTS :"truth".customers (
    customer_id          TEXT PRIMARY KEY REFERENCES customers(customer_id) ON DELETE CASCADE,              -- RESTRICTED
    tier                 TEXT NOT NULL CHECK (tier IN ('enterprise', 'growth', 'starter')), -- RESTRICTED
    p0                   NUMERIC(5,4) NOT NULL,         -- RESTRICTED
    fatigue_threshold    INTEGER NOT NULL CHECK (fatigue_threshold BETWEEN 1 AND 4), -- RESTRICTED
    sensitivity          TEXT NOT NULL CHECK (sensitivity IN ('sla', 'discount', 'feature')), -- RESTRICTED
    canary_email_string  TEXT NOT NULL                  -- RESTRICTED
);

CREATE TABLE IF NOT EXISTS :"truth".claim_truth (
    claim_field          TEXT PRIMARY KEY,              -- RESTRICTED
    claim_value          TEXT NOT NULL,                 -- RESTRICTED
    is_factually_true    BOOLEAN NOT NULL,              -- RESTRICTED
    true_uplift_delta    NUMERIC(5,4) NOT NULL          -- RESTRICTED
);

ALTER TABLE lesson_lineage ADD FOREIGN KEY (lesson_id) REFERENCES learning_candidates ON DELETE CASCADE;
CREATE INDEX ticket_lookup ON support_tickets(customer_id, status, severity);
CREATE INDEX touches ON dispatch_log(customer_id, dispatched_at);
CREATE UNIQUE INDEX one_winner ON campaign_bids(run_id,customer_id) WHERE status='WON';

CREATE TABLE run_events (
    operation_key TEXT UNIQUE, -- RESTRICTED
    event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- PUBLIC
    run_id TEXT NOT NULL REFERENCES campaign_runs, -- PUBLIC
    customer_id TEXT REFERENCES customers ON DELETE CASCADE, -- RESTRICTED
    kind TEXT NOT NULL, -- PUBLIC
    details JSONB NOT NULL, -- RESTRICTED
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now() -- PUBLIC
);
CREATE TABLE context_sources (
    name TEXT PRIMARY KEY,
    remote_key TEXT NOT NULL,
    digest TEXT NOT NULL
);
GRANT SELECT ON context_sources TO app_rw;
CREATE TABLE run_artifacts (
    run_id TEXT REFERENCES campaign_runs, -- PUBLIC
    digest TEXT CHECK (digest ~ '^[0-9a-f]{64}$'), -- PUBLIC
    remote_key TEXT NOT NULL, -- RESTRICTED
    datapack_id TEXT NOT NULL, -- RESTRICTED
    allowed_agents TEXT[] NOT NULL, -- RESTRICTED
    PRIMARY KEY(run_id,digest)
);
CREATE VIEW treatment_analysis WITH (security_barrier=true) AS
SELECT o.run_id, c.plan_tier, CASE WHEN c.tenure_days < 90 THEN 'new' ELSE 'established' END AS tenure_band,
       b.channel, b.agent_id, count(*) AS sample_size, sum(o.converted::int) AS conversions
FROM campaign_outcomes_public o JOIN customers_sanitized c USING(customer_id)
JOIN campaign_bids_public b ON b.bid_id=o.bid_id AND b.customer_id=o.customer_id AND b.run_id=o.run_id
JOIN campaign_runs r ON r.run_id=o.run_id
WHERE r.cycle_number=1 AND b.status='WON'
GROUP BY 1,2,3,4,5 HAVING count(*)>=5;

REVOKE ALL ON ALL TABLES IN SCHEMA :"ops" FROM PUBLIC;
REVOKE ALL ON SCHEMA :"truth" FROM PUBLIC;
GRANT USAGE ON SCHEMA :"ops" TO analyst_ro, guard_ro, hydrator_ro, measurement_ro, app_rw;
GRANT SELECT ON treatment_analysis TO analyst_ro, app_rw;
GRANT SELECT ON customers_sanitized, support_tickets_sanitized TO guard_ro;
GRANT SELECT ON customers_pii, customers_sanitized TO hydrator_ro;
CREATE FUNCTION forget_profile(target TEXT) RETURNS void LANGUAGE sql SECURITY DEFINER
SET search_path = :"ops", pg_catalog
AS 'DELETE FROM customers_pii WHERE customer_id=target';
REVOKE ALL ON FUNCTION forget_profile(TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION forget_profile(TEXT) TO app_rw;
GRANT USAGE ON SCHEMA :"truth" TO measurement_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA :"truth" TO measurement_ro;
GRANT SELECT ON campaign_outcomes, campaign_bids, campaign_runs TO measurement_ro;
GRANT SELECT, INSERT, UPDATE, DELETE ON customers, customer_budgets, support_tickets,
 campaign_runs, campaign_bids, guard_decisions, campaign_outcomes, learning_candidates,
 lesson_lineage, run_metrics, run_events, run_artifacts TO app_rw;
GRANT SELECT, INSERT ON revocations TO app_rw;
GRANT INSERT ON dispatch_log TO app_rw;
GRANT SELECT (run_id, customer_id, bid_id, dispatched_at, channel, idempotency_key) ON dispatch_log TO app_rw;
GRANT SELECT ON active_lessons, customers_sanitized, support_tickets_sanitized TO app_rw;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA :"ops" TO app_rw;
COMMIT;
