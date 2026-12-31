-- Apply to the dedicated AMP writer after registry.sql and workspace.sql as the bootstrap owner.
-- Additive migration for Clerk-backed per-user workspaces, team invitations, async jobs, and rate limits.

CREATE TABLE IF NOT EXISTS qh_control.user_workspaces (
    user_id text PRIMARY KEY,
    workspace_id text NOT NULL,
    email text,
    display_name text,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Older installations allowed only one active user per workspace.
ALTER TABLE qh_control.user_workspaces
    DROP CONSTRAINT IF EXISTS user_workspaces_workspace_id_key;

CREATE INDEX IF NOT EXISTS user_workspaces_ws_idx
    ON qh_control.user_workspaces (workspace_id);

CREATE TABLE IF NOT EXISTS qh_control.workspace_members (
    workspace_id text NOT NULL,
    user_id text NOT NULL,
    email text,
    display_name text,
    is_owner boolean NOT NULL DEFAULT false,
    roles text[] NOT NULL,
    invited_by text,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (workspace_id, user_id)
);

CREATE INDEX IF NOT EXISTS workspace_members_user_idx
    ON qh_control.workspace_members (user_id);

CREATE TABLE IF NOT EXISTS qh_control.workspace_invites (
    invite_id text PRIMARY KEY,
    workspace_id text NOT NULL,
    email text NOT NULL,
    roles text[] NOT NULL,
    token_hash text NOT NULL UNIQUE,
    invited_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    accepted_at timestamptz,
    accepted_by text,
    revoked_at timestamptz
);

CREATE INDEX IF NOT EXISTS workspace_invites_ws_idx
    ON qh_control.workspace_invites (workspace_id, created_at DESC);

CREATE TABLE IF NOT EXISTS qh_control.workspace_jobs (
    job_id text PRIMARY KEY,
    workspace_id text NOT NULL,
    action text NOT NULL,
    role_name text NOT NULL,
    actor text NOT NULL,
    status text NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    progress text,
    result jsonb,
    error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS workspace_jobs_ws_idx
    ON qh_control.workspace_jobs (workspace_id, created_at DESC);

CREATE TABLE IF NOT EXISTS qh_control.workspace_rate_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace_id text NOT NULL,
    user_id text NOT NULL,
    action text NOT NULL,
    at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS workspace_rate_events_lookup_idx
    ON qh_control.workspace_rate_events (workspace_id, user_id, action, at DESC);

GRANT SELECT, INSERT, UPDATE, DELETE ON qh_control.user_workspaces TO app_rw;
GRANT SELECT, INSERT, UPDATE, DELETE ON qh_control.workspace_members TO app_rw;
GRANT SELECT, INSERT, UPDATE ON qh_control.workspace_invites TO app_rw;
GRANT SELECT, INSERT, UPDATE ON qh_control.workspace_jobs TO app_rw;
GRANT SELECT, INSERT, DELETE ON qh_control.workspace_rate_events TO app_rw;
GRANT USAGE ON SEQUENCE qh_control.workspace_rate_events_id_seq TO app_rw;
