"""initialize users, study_plans, and progress tables

Revision ID: 20260403_01
Revises:
Create Date: 2026-04-03 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260403_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False, unique=True),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "study_plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("generated_plan", sa.JSON(), nullable=False),
        sa.Column("difficulty_level", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("adaptation_state", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_study_plans_id", "study_plans", ["id"])
    op.create_index("ix_study_plans_user_id", "study_plans", ["user_id"])

    op.create_table(
        "progress",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("study_plan_id", sa.Integer(), sa.ForeignKey("study_plans.id"), nullable=False),
        sa.Column("day", sa.Integer(), nullable=False),
        sa.Column("completed_tasks", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("study_plan_id", "day", name="uq_study_plan_day"),
    )
    op.create_index("ix_progress_id", "progress", ["id"])
    op.create_index("ix_progress_user_id", "progress", ["user_id"])
    op.create_index("ix_progress_study_plan_id", "progress", ["study_plan_id"])
    op.create_index("ix_progress_day", "progress", ["day"])


def downgrade() -> None:
    op.drop_index("ix_progress_day", table_name="progress")
    op.drop_index("ix_progress_study_plan_id", table_name="progress")
    op.drop_index("ix_progress_user_id", table_name="progress")
    op.drop_index("ix_progress_id", table_name="progress")
    op.drop_table("progress")

    op.drop_index("ix_study_plans_user_id", table_name="study_plans")
    op.drop_index("ix_study_plans_id", table_name="study_plans")
    op.drop_table("study_plans")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_id", table_name="users")
    op.drop_table("users")
