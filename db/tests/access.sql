BEGIN;
SET LOCAL search_path = :"ops", pg_catalog;
SELECT set_config('qh.truth_schema', :'truth', true);
SET LOCAL ROLE analyst_ro;
SELECT count(*) FROM treatment_analysis;
DO $$
BEGIN
 IF has_table_privilege(current_user,'customers_pii','SELECT')
 OR has_table_privilege(current_user,'campaign_outcomes','SELECT')
 OR has_table_privilege(current_user,'run_metrics','SELECT')
 OR has_schema_privilege(current_user,current_setting('qh.truth_schema'),'USAGE')
 THEN RAISE EXCEPTION 'analyst boundary failed'; END IF;
END $$;
RESET ROLE;
SET LOCAL ROLE guard_ro;
SELECT count(*) FROM support_tickets_sanitized;
SELECT count(*) FROM customers_sanitized;
RESET ROLE;
SET LOCAL ROLE app_rw;
SELECT count(*) FROM active_lessons;
DO $$
BEGIN
 IF has_column_privilege(current_user,'dispatch_log','hydrated_body','SELECT')
 THEN RAISE EXCEPTION 'dispatch boundary failed'; END IF;
END $$;
ROLLBACK;
SELECT 'access checks passed';
