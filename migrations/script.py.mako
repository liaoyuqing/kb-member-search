"""迁移脚本模板。"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "REVISION_ID"
down_revision = "DOWN_REVISION"
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
