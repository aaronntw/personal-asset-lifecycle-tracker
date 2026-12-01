"""Allow a saved Garmin mapping to leave activities unassigned."""
from alembic import op
import sqlalchemy as sa

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('mappings') as batch:
        batch.alter_column('asset_id', existing_type=sa.Integer(), nullable=True)


def downgrade():
    # In the previous schema an absent mapping also leaves rides unassigned.
    op.execute('DELETE FROM mappings WHERE asset_id IS NULL')
    with op.batch_alter_table('mappings') as batch:
        batch.alter_column('asset_id', existing_type=sa.Integer(), nullable=False)
