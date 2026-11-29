-- Execute on the intended database as PostgreSQL administrator in pgAdmin.
-- This file does not create/drop a database or assign a password.
-- Set passwords separately in Login/Group Roles > Properties > Definition.
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='quantum_owner') THEN
    CREATE ROLE quantum_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
  END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='quantum_app') THEN
    CREATE ROLE quantum_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
  END IF;
END $$;
GRANT USAGE, CREATE ON SCHEMA public TO quantum_owner;
GRANT USAGE ON SCHEMA public TO quantum_app;
DO $$ DECLARE table_name text; sequence_name text;
BEGIN
  FOREACH table_name IN ARRAY ARRAY['organizations','users','memberships','auth_sessions','action_tokens','mail_outbox','login_attempts','depots','vehicles','orders','plan_versions','routes','route_stops','vehicle_states','events','datasets','experiments','optimization_runs','patch_pools','candidate_patches','quantum_executions','travel_matrices','system_settings','audit_logs','idempotency_records','run_events','alembic_version'] LOOP
    IF to_regclass('public.'||table_name) IS NOT NULL THEN
      EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO quantum_app',table_name);
    END IF;
  END LOOP;
  FOR sequence_name IN SELECT schemaname||'.'||sequencename FROM pg_sequences
    WHERE schemaname='public' AND sequenceowner='quantum_owner' LOOP
    EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE %s TO quantum_app',sequence_name);
  END LOOP;
END $$;
ALTER DEFAULT PRIVILEGES FOR ROLE quantum_owner IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO quantum_app;
ALTER DEFAULT PRIVILEGES FOR ROLE quantum_owner IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO quantum_app;
