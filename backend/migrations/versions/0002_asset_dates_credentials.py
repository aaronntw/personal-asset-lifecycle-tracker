"""Asset in-use dates and encrypted integration credentials."""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    # Add directly: recreating the SQLite asset table would break existing FKs.
    op.add_column('assets', sa.Column('in_use_since', sa.String(40), nullable=False, server_default=''))
    op.execute('UPDATE assets SET in_use_since = created_at')
    op.create_table('integration_credentials',
                    sa.Column('name', sa.String(80), primary_key=True),
                    sa.Column('encrypted_value', sa.String(12000)),
                    sa.Column('fingerprint', sa.String(64)),
                    sa.Column('verified_at', sa.String(40)),
                    sa.Column('last_error', sa.String(200), nullable=False))


def downgrade():
    op.drop_table('integration_credentials')
    op.drop_column('assets', 'in_use_since')
