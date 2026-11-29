"""Make Garmin optional and choose asset measurements."""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('assets', sa.Column('garmin_enabled', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('assets', sa.Column('tracked_metrics', sa.JSON(), nullable=False, server_default='["km", "hours", "cycles"]'))
    op.execute('UPDATE assets SET garmin_enabled = TRUE WHERE id IN (SELECT asset_id FROM mappings UNION SELECT asset_id FROM activities WHERE asset_id IS NOT NULL)')


def downgrade():
    op.drop_column('assets', 'tracked_metrics')
    op.drop_column('assets', 'garmin_enabled')
