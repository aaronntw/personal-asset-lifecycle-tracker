"""Preserve distinct Garmin time metrics for accurate reconciliation."""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('assets', sa.Column('time_basis', sa.String(20), nullable=False, server_default='timer'))
    for name in ('duration_seconds', 'moving_seconds', 'elapsed_seconds'):
        op.add_column('activities', sa.Column(name, sa.Float, nullable=True))


def downgrade():
    for name in ('elapsed_seconds', 'moving_seconds', 'duration_seconds'):
        op.drop_column('activities', name)
    op.drop_column('assets', 'time_basis')
