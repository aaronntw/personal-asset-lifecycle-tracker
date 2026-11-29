"""Private S3-compatible picture references and retryable deletion."""
from alembic import op
import sqlalchemy as sa

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('pictures',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('asset_id',sa.Integer(),sa.ForeignKey('assets.id'),nullable=True),
        sa.Column('component_id',sa.Integer(),sa.ForeignKey('components.id'),nullable=True),
        sa.Column('filename',sa.String(200),nullable=False),
        sa.Column('object_key',sa.String(500),nullable=False,unique=True),
        sa.Column('bucket',sa.String(255),nullable=False),
        sa.Column('size',sa.Integer(),nullable=False),
        sa.Column('created_at',sa.String(40),nullable=False),
        sa.Column('deleted',sa.Boolean(),nullable=False),
        sa.Column('cleanup_error',sa.String(200),nullable=False),
        sa.CheckConstraint('deleted OR ((asset_id IS NOT NULL AND component_id IS NULL) OR (asset_id IS NULL AND component_id IS NOT NULL))',name='picture_owner'))


def downgrade():
    op.drop_table('pictures')
