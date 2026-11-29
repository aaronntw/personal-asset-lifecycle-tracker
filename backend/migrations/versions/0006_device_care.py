"""Standalone asset care, locations and optional device state references."""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade():
    for name, length, default in [('template',20,'custom'),('location',120,''),('model',200,''),
                                  ('battery_type',100,''),('ha_battery_entity',200,''),('ha_availability_entity',200,'')]:
        op.add_column('assets', sa.Column(name,sa.String(length),nullable=False,server_default=default))
    op.create_table('asset_rules',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('asset_id',sa.Integer(),sa.ForeignKey('assets.id'),nullable=False),
        sa.Column('name',sa.String(200),nullable=False),sa.Column('action',sa.String(20),nullable=False),
        sa.Column('metric',sa.String(20),nullable=False),sa.Column('threshold',sa.Float(),nullable=False),
        sa.Column('warning_percent',sa.Float(),nullable=False),sa.Column('direction',sa.String(5),nullable=False),
        sa.Column('enabled',sa.Boolean(),nullable=False))
    op.create_table('asset_maintenance',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('asset_id',sa.Integer(),sa.ForeignKey('assets.id'),nullable=False),
        sa.Column('rule_id',sa.Integer(),sa.ForeignKey('asset_rules.id'),nullable=True),
        sa.Column('action',sa.String(20),nullable=False),sa.Column('note',sa.String(4000),nullable=False),
        sa.Column('cost',sa.Float(),nullable=False),sa.Column('created_at',sa.String(40),nullable=False))
    op.create_table('device_states',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('asset_id',sa.Integer(),sa.ForeignKey('assets.id'),nullable=False),
        sa.Column('kind',sa.String(20),nullable=False),sa.Column('entity_id',sa.String(200),nullable=False),
        sa.Column('state',sa.String(100),nullable=False),sa.Column('occurred_at',sa.String(40),nullable=False),
        sa.Column('last_seen',sa.String(40),nullable=True),
        sa.UniqueConstraint('asset_id','kind'))


def downgrade():
    for table in ('device_states','asset_maintenance','asset_rules'):
        op.drop_table(table)
    for name in ('ha_availability_entity','ha_battery_entity','battery_type','model','location','template'):
        op.drop_column('assets',name)
