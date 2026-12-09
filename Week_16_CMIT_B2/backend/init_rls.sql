-- PostgreSQL Row-Level Security (RLS) setup for ShopPulse AI.
-- Applied automatically on fresh Postgres initialization in Docker Compose.
-- Note: Tables are created by SQLAlchemy on startup; this helper function
-- can be invoked after schema creation or via migration to enable RLS.

CREATE OR REPLACE FUNCTION enable_tenant_rls(target_table text) RETURNS void AS $$
BEGIN
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', target_table);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', target_table);
    EXECUTE format(
        'DROP POLICY IF EXISTS tenant_isolation_policy ON %I',
        target_table
    );
    EXECUTE format(
        'CREATE POLICY tenant_isolation_policy ON %I USING (org_id = current_setting(''app.current_org_id'', true)) WITH CHECK (org_id = current_setting(''app.current_org_id'', true))',
        target_table
    );
END;
$$ LANGUAGE plpgsql;
