"""Add component notes without rebuilding referenced tables."""
from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('components', sa.Column('notes', sa.String(4000), nullable=False, server_default=''))


def downgrade():
    op.drop_column('components','notes')
