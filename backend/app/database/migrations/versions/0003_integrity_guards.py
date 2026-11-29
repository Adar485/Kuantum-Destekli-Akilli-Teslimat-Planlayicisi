"""Protect published plans, immutable research inputs and driver-role relationships."""

from alembic import op

revision = "0003_integrity_guards"
down_revision = "0002_schema"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE FUNCTION qsdp_component_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE plan_status text; parent_id uuid;
    BEGIN
      IF TG_TABLE_NAME='routes' THEN
        IF TG_OP='UPDATE' AND NEW.plan_version_id<>OLD.plan_version_id THEN
          RAISE EXCEPTION 'Route parent is immutable' USING ERRCODE='23514'; END IF;
        IF TG_OP='DELETE' THEN parent_id=OLD.plan_version_id; ELSE parent_id=NEW.plan_version_id; END IF;
      ELSE
        IF TG_OP='UPDATE' AND NEW.route_id<>OLD.route_id THEN
          RAISE EXCEPTION 'Stop parent is immutable' USING ERRCODE='23514'; END IF;
        IF TG_OP='DELETE' THEN SELECT plan_version_id INTO parent_id FROM routes WHERE id=OLD.route_id;
        ELSE SELECT plan_version_id INTO parent_id FROM routes WHERE id=NEW.route_id; END IF;
      END IF;
      SELECT status INTO plan_status FROM plan_versions WHERE id=parent_id;
      IF plan_status='DRAFT' THEN
        IF TG_OP='DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
      END IF;
      IF TG_TABLE_NAME='route_stops' THEN
        IF TG_OP='UPDATE' AND plan_status='PUBLISHED'
          AND (to_jsonb(NEW)-ARRAY['delivered_at','is_locked'])=(to_jsonb(OLD)-ARRAY['delivered_at','is_locked'])
          AND (OLD.delivered_at IS NULL OR NEW.delivered_at IS NOT DISTINCT FROM OLD.delivered_at)
          AND (NOT OLD.is_locked OR NEW.is_locked) THEN RETURN NEW; END IF;
      END IF;
      RAISE EXCEPTION 'Published plan components are immutable' USING ERRCODE='23514';
    END $$;
    CREATE TRIGGER qsdp_routes_guard BEFORE INSERT OR UPDATE OR DELETE ON routes
      FOR EACH ROW EXECUTE FUNCTION qsdp_component_guard();
    CREATE TRIGGER qsdp_stops_guard BEFORE INSERT OR UPDATE OR DELETE ON route_stops
      FOR EACH ROW EXECUTE FUNCTION qsdp_component_guard();
    CREATE FUNCTION qsdp_plan_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF OLD.status='DRAFT' THEN
        IF TG_OP='DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
      END IF;
      IF TG_OP='UPDATE' AND OLD.status='PUBLISHED' AND NEW.status='SUPERSEDED'
        AND (to_jsonb(OLD)-'status')=(to_jsonb(NEW)-'status') THEN RETURN NEW; END IF;
      IF TG_OP='UPDATE' AND to_jsonb(OLD)=to_jsonb(NEW) THEN RETURN NEW; END IF;
      RAISE EXCEPTION 'Plan history is immutable' USING ERRCODE='23514';
    END $$;
    CREATE TRIGGER qsdp_plan_guard BEFORE UPDATE OR DELETE ON plan_versions
      FOR EACH ROW EXECUTE FUNCTION qsdp_plan_guard();
    CREATE FUNCTION qsdp_immutable_input() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF to_jsonb(OLD)<>to_jsonb(NEW) THEN
        RAISE EXCEPTION 'Research inputs are immutable' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER qsdp_dataset_immutable BEFORE UPDATE ON datasets
      FOR EACH ROW EXECUTE FUNCTION qsdp_immutable_input();
    CREATE TRIGGER qsdp_pool_immutable BEFORE UPDATE ON patch_pools
      FOR EACH ROW EXECUTE FUNCTION qsdp_immutable_input();
    CREATE TRIGGER qsdp_vehicle_history_immutable BEFORE UPDATE ON vehicle_states
      FOR EACH ROW EXECUTE FUNCTION qsdp_immutable_input();
    CREATE TRIGGER qsdp_audit_immutable BEFORE UPDATE ON audit_logs
      FOR EACH ROW EXECUTE FUNCTION qsdp_immutable_input();
    CREATE FUNCTION qsdp_driver_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NEW.driver_user_id IS NOT NULL AND NOT EXISTS(
        SELECT 1 FROM memberships WHERE user_id=NEW.driver_user_id AND org_id=NEW.org_id AND role='DRIVER'
      ) THEN RAISE EXCEPTION 'Vehicle driver must have DRIVER role' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER qsdp_driver_guard BEFORE INSERT OR UPDATE ON vehicles
      FOR EACH ROW EXECUTE FUNCTION qsdp_driver_guard();
    """)


def downgrade():
    for name, table in [
        ("qsdp_driver_guard", "vehicles"),
        ("qsdp_pool_immutable", "patch_pools"),
        ("qsdp_dataset_immutable", "datasets"),
        ("qsdp_vehicle_history_immutable", "vehicle_states"),
        ("qsdp_audit_immutable", "audit_logs"),
        ("qsdp_plan_guard", "plan_versions"),
        ("qsdp_stops_guard", "route_stops"),
        ("qsdp_routes_guard", "routes"),
    ]:
        op.execute("DROP TRIGGER IF EXISTS " + name + " ON " + table)
    for name in ["qsdp_driver_guard", "qsdp_immutable_input", "qsdp_plan_guard", "qsdp_component_guard"]:
        op.execute("DROP FUNCTION " + name + "()")
