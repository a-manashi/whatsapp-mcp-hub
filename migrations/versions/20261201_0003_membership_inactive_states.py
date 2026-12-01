"""Allow suspended and inactive organization memberships.

Revision ID: 20261201_0003
Revises: 20261201_0002
Create Date: 2026-12-01
"""

from alembic import op
from sqlalchemy import text

revision = "20261201_0003"
down_revision = "20261201_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_membership_status", "organization_memberships", type_="check")
    op.create_check_constraint(
        "ck_membership_status",
        "organization_memberships",
        "status IN ('active','suspended','revoked','invited','inactive')",
    )


def downgrade() -> None:
    connection = op.get_bind()
    unsupported = connection.execute(
        text(
            "SELECT COUNT(*) FROM organization_memberships WHERE status IN ('suspended','inactive')"
        )
    ).scalar_one()
    if unsupported:
        raise RuntimeError("Cannot downgrade while suspended or inactive memberships exist")
    op.drop_constraint("ck_membership_status", "organization_memberships", type_="check")
    op.create_check_constraint(
        "ck_membership_status",
        "organization_memberships",
        "status IN ('active','revoked','invited')",
    )
