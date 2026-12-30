-- Apply to the dedicated AMP writer after registry.sql as the bootstrap owner.
CREATE TABLE IF NOT EXISTS qh_control.crm_workspace (
    tenant text PRIMARY KEY, revision bigint NOT NULL DEFAULT 0, state jsonb NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS qh_control.crm_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, tenant text NOT NULL,
    actor text NOT NULL, role_name text NOT NULL, action text NOT NULL, scope text NOT NULL,
    at timestamptz NOT NULL DEFAULT now(), key_hash text, request_hash text,
    revision bigint NOT NULL, UNIQUE(tenant,key_hash)
);
GRANT SELECT,INSERT,UPDATE ON qh_control.crm_workspace TO app_rw;
GRANT SELECT,INSERT ON qh_control.crm_audit TO app_rw;
GRANT USAGE ON SEQUENCE qh_control.crm_audit_id_seq TO app_rw;
