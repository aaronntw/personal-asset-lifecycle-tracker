"""Asset ownership fields and historical archive windows."""
from alembic import op
import sqlalchemy as sa

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('assets', sa.Column('archive_periods', sa.JSON(), nullable=False, server_default='[]'))
    for name in ('purchase_date', 'warranty_expiry', 'disposal_date'):
        op.add_column('assets', sa.Column(name, sa.String(10)))
    op.add_column('assets', sa.Column('disposal_method', sa.String(100)))
    for name in ('purchase_price', 'disposal_proceeds'):
        op.add_column('assets', sa.Column(name, sa.Float()))

def downgrade():
    for name in ('archive_periods', 'purchase_date', 'warranty_expiry', 'disposal_date',
                 'disposal_method', 'purchase_price', 'disposal_proceeds'):
        op.drop_column('assets', name)
