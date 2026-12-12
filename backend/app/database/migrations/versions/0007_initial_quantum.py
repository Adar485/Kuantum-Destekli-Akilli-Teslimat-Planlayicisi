"""Allow direct QAOA initial plans while retaining every existing run."""

from alembic import op
import sqlalchemy as sa

revision = "0007_initial_quantum"
down_revision = "0006_operations_updates"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint(op.f("ck_optimization_runs_kind_solver"), "optimization_runs", type_="check")
    op.create_check_constraint(
        op.f("ck_optimization_runs_kind_solver"),
        "optimization_runs",
        "(kind = 'INITIAL_PLAN' AND solver_mode IN ('PYVRP','QAOA')) OR (kind = 'REPLAN' AND solver_mode <> 'PYVRP')",
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT count(*) FROM optimization_runs WHERE kind='INITIAL_PLAN' AND solver_mode='QAOA'")
    ):
        raise RuntimeError("Cannot downgrade with QAOA initial runs; no history was removed or relabelled.")
    op.drop_constraint(op.f("ck_optimization_runs_kind_solver"), "optimization_runs", type_="check")
    op.create_check_constraint(
        op.f("ck_optimization_runs_kind_solver"),
        "optimization_runs",
        "(kind = 'INITIAL_PLAN') = (solver_mode = 'PYVRP')",
    )
