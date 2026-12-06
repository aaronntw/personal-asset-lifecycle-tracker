"""Editable care event titles."""
from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade():
    for table in ('maintenance', 'asset_maintenance'):
        op.add_column(table, sa.Column('title', sa.String(200), nullable=False, server_default=''))


def downgrade():
    for table in ('maintenance', 'asset_maintenance'):
        op.drop_column(table, 'title')
