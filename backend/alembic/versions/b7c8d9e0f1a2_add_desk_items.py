"""Personal one-offs and recurring reminders, independent of habit logs."""

from alembic import op
import sqlalchemy as sa

revision = "b7c8d9e0f1a2"
down_revision = "a6b7c8d9e0f1"
branch_labels = None
depends_on = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("desk_items"):
        return
    op.create_table(
        "desk_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("start_date", sa.Date()),
        sa.Column("time", sa.String(5)),
        sa.Column("weekdays", sa.JSON()),
        sa.Column("goal", sa.Integer(), nullable=False),
        sa.Column("progress_date", sa.Date()),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
    )
    op.create_index("ix_desk_items_user_id", "desk_items", ["user_id"])
    op.create_index("uq_desk_water", "desk_items", ["user_id"], unique=True,
                    postgresql_where=sa.text("kind = 'water'"), sqlite_where=sa.text("kind = 'water'"))


def downgrade():
    op.drop_table("desk_items")
