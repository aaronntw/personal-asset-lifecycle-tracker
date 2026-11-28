"""Initial portable schema. Keep this revision immutable after release."""
from alembic import op
import sqlalchemy as sa

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('assets', sa.Column('id', sa.Integer, primary_key=True), sa.Column('name', sa.String(200), nullable=False), sa.Column('category', sa.String(80), nullable=False), sa.Column('offsets', sa.JSON, nullable=False), sa.Column('created_at', sa.String(40), nullable=False), sa.Column('notes', sa.String(4000), nullable=False))
    op.create_table('components', sa.Column('id', sa.Integer, primary_key=True), sa.Column('name', sa.String(200), nullable=False), sa.Column('parent_id', sa.Integer, sa.ForeignKey('components.id')), sa.Column('profiles', sa.JSON, nullable=False), sa.Column('offsets', sa.JSON, nullable=False), sa.Column('created_at', sa.String(40), nullable=False), sa.Column('retired', sa.Boolean, nullable=False))
    op.create_table('installations', sa.Column('id', sa.Integer, primary_key=True), sa.Column('component_id', sa.Integer, sa.ForeignKey('components.id'), nullable=False), sa.Column('asset_id', sa.Integer, sa.ForeignKey('assets.id'), nullable=False), sa.Column('started_at', sa.String(40), nullable=False), sa.Column('ended_at', sa.String(40)))
    op.create_table('rules', sa.Column('id', sa.Integer, primary_key=True), sa.Column('component_id', sa.Integer, sa.ForeignKey('components.id'), nullable=False), sa.Column('name', sa.String(200), nullable=False), sa.Column('action', sa.String(20), nullable=False), sa.Column('metric', sa.String(20), nullable=False), sa.Column('threshold', sa.Float, nullable=False), sa.Column('warning_percent', sa.Float, nullable=False), sa.Column('direction', sa.String(5), nullable=False), sa.Column('enabled', sa.Boolean, nullable=False))
    op.create_table('inventory', sa.Column('id', sa.Integer, primary_key=True), sa.Column('name', sa.String(200), nullable=False), sa.Column('sku', sa.String(100), nullable=False), sa.Column('quantity', sa.Float, nullable=False), sa.Column('minimum', sa.Float, nullable=False), sa.Column('unit', sa.String(30), nullable=False))
    op.create_table('stock_moves', sa.Column('id', sa.Integer, primary_key=True), sa.Column('inventory_id', sa.Integer, sa.ForeignKey('inventory.id'), nullable=False), sa.Column('delta', sa.Float, nullable=False), sa.Column('cost', sa.Float, nullable=False), sa.Column('note', sa.String(2000), nullable=False), sa.Column('created_at', sa.String(40), nullable=False))
    op.create_table('maintenance', sa.Column('id', sa.Integer, primary_key=True), sa.Column('component_id', sa.Integer, sa.ForeignKey('components.id'), nullable=False), sa.Column('rule_id', sa.Integer, sa.ForeignKey('rules.id')), sa.Column('action', sa.String(20), nullable=False), sa.Column('note', sa.String(4000), nullable=False), sa.Column('cost', sa.Float, nullable=False), sa.Column('created_at', sa.String(40), nullable=False))
    op.create_table('readings', sa.Column('id', sa.Integer, primary_key=True), sa.Column('asset_id', sa.Integer, sa.ForeignKey('assets.id'), nullable=False), sa.Column('source', sa.String(200), nullable=False), sa.Column('external_id', sa.String(200), nullable=False), sa.Column('metric', sa.String(20), nullable=False), sa.Column('value', sa.Float, nullable=False), sa.Column('mode', sa.String(20), nullable=False), sa.Column('profile', sa.String(20), nullable=False), sa.Column('occurred_at', sa.String(40), nullable=False), sa.UniqueConstraint('asset_id', 'source', 'external_id'))
    op.create_table('activities', sa.Column('id', sa.Integer, primary_key=True), sa.Column('external_id', sa.String(100), unique=True, nullable=False), sa.Column('name', sa.String(200), nullable=False), sa.Column('activity_type', sa.String(100), nullable=False), sa.Column('asset_id', sa.Integer, sa.ForeignKey('assets.id')), sa.Column('assigned', sa.Boolean, nullable=False), sa.Column('profile', sa.String(20), nullable=False), sa.Column('distance', sa.Float, nullable=False), sa.Column('hours', sa.Float, nullable=False), sa.Column('occurred_at', sa.String(40), nullable=False), sa.Column('ignored', sa.Boolean, nullable=False), sa.Column('missing', sa.Boolean, nullable=False), sa.Column('local_date', sa.String(10)))
    op.create_table('mappings', sa.Column('id', sa.Integer, primary_key=True), sa.Column('activity_type', sa.String(100), nullable=False), sa.Column('profile', sa.String(20), nullable=False), sa.Column('asset_id', sa.Integer, sa.ForeignKey('assets.id'), nullable=False), sa.UniqueConstraint('activity_type', 'profile'))
    op.create_table('notifications', sa.Column('id', sa.Integer, primary_key=True), sa.Column('key', sa.String(200), unique=True, nullable=False), sa.Column('payload', sa.JSON, nullable=False), sa.Column('attempts', sa.Integer, nullable=False), sa.Column('status', sa.String(20), nullable=False), sa.Column('next_at', sa.String(40), nullable=False), sa.Column('last_error', sa.String(200), nullable=False))
    op.create_table('job_state', sa.Column('name', sa.String(100), primary_key=True), sa.Column('last_success', sa.String(40)), sa.Column('last_error', sa.String(200), nullable=False))


def downgrade():
    for name in ['job_state', 'notifications', 'mappings', 'activities', 'readings', 'maintenance', 'stock_moves', 'inventory', 'rules', 'installations', 'components', 'assets']:
        op.drop_table(name)
