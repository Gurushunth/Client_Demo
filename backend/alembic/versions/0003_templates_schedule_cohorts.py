"""email templates, scheduled campaigns, and pinned smart cohorts"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.add_column("saved_filters", sa.Column("pinned", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("email_campaigns", sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "email_templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "name", name="uq_email_template_name"),
    )


def downgrade() -> None:
    op.drop_table("email_templates")
    op.drop_column("email_campaigns", "scheduled_at")
    op.drop_column("saved_filters", "pinned")
