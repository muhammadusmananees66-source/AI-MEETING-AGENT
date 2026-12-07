"""add oauth fields to users

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-02
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    oauth_provider = postgresql.ENUM("google", "microsoft", name="oauth_provider")
    oauth_provider.create(op.get_bind(), checkfirst=True)

    op.alter_column("users", "hashed_password", existing_type=sa.String(255), nullable=True)
    op.add_column("users", sa.Column("oauth_provider", oauth_provider, nullable=True))
    op.add_column("users", sa.Column("oauth_subject", sa.String(255), nullable=True))
    op.create_unique_constraint(
        "uq_users_oauth_identity", "users", ["oauth_provider", "oauth_subject"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_users_oauth_identity", "users", type_="unique")
    op.drop_column("users", "oauth_subject")
    op.drop_column("users", "oauth_provider")
    op.alter_column("users", "hashed_password", existing_type=sa.String(255), nullable=False)
    postgresql.ENUM(name="oauth_provider").drop(op.get_bind(), checkfirst=True)
