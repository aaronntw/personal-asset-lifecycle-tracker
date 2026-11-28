"""Add optional component type without rebuilding referenced SQLite tables."""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('components', sa.Column('component_type', sa.String(80), nullable=False, server_default=''))


def downgrade():
    op.drop_column('components', 'component_type')
