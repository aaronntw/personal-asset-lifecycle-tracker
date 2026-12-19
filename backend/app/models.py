from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, Boolean, ForeignKey, JSON, UniqueConstraint, CheckConstraint
from .database import Base


def now():
    return datetime.now(timezone.utc).isoformat()


class Asset(Base):
    __tablename__ = 'assets'
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    category = Column(String(80), default='Equipment', nullable=False)
    offsets = Column(JSON, default=dict, nullable=False)
    created_at = Column(String(40), default=now, nullable=False)
    notes = Column(String(4000), default='', nullable=False)
    in_use_since = Column(String(40), nullable=False, server_default='')
    time_basis = Column(String(20), default='timer', nullable=False, server_default='timer')
    garmin_enabled = Column(Boolean, default=False, nullable=False, server_default='false')
    tracked_metrics = Column(JSON, default=lambda: ['hours', 'cycles'], nullable=False, server_default='["km", "hours", "cycles"]')
    template = Column(String(20), default='custom', nullable=False, server_default='custom')
    location = Column(String(120), default='', nullable=False, server_default='')
    model = Column(String(200), default='', nullable=False, server_default='')
    battery_type = Column(String(100), default='', nullable=False, server_default='')
    archive_periods = Column(JSON, nullable=False, default=list, server_default='[]')
    purchase_date = Column(String(10))
    warranty_expiry = Column(String(10))
    purchase_price = Column(Float)
    disposal_date = Column(String(10))
    disposal_method = Column(String(100))
    disposal_proceeds = Column(Float)

    def archived_at(self, at):
        return any(period['start'] <= at and (period['end'] is None or at < period['end'])
                   for period in self.archive_periods)

    @property
    def archived(self):
        return bool(self.archive_periods and self.archive_periods[-1]['end'] is None)

    ha_battery_entity = Column(String(200), default='', nullable=False, server_default='')
    ha_availability_entity = Column(String(200), default='', nullable=False, server_default='')


class IntegrationCredential(Base):
    __tablename__ = 'integration_credentials'
    name = Column(String(80), primary_key=True)
    encrypted_value = Column(String(12000), nullable=True)
    fingerprint = Column(String(64), nullable=True)
    verified_at = Column(String(40), nullable=True)
    last_error = Column(String(200), default='', nullable=False)


class Component(Base):
    __tablename__ = 'components'
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    component_type = Column(String(80), default='', nullable=False, server_default='')
    notes = Column(String(4000), default='', nullable=False, server_default='')
    parent_id = Column(Integer, ForeignKey('components.id'), nullable=True)
    profiles = Column(JSON, default=lambda: ['outdoor', 'indoor', 'manual'], nullable=False)
    offsets = Column(JSON, default=dict, nullable=False)
    created_at = Column(String(40), default=now, nullable=False)
    retired = Column(Boolean, default=False, nullable=False)


class Installation(Base):
    __tablename__ = 'installations'
    id = Column(Integer, primary_key=True)
    component_id = Column(Integer, ForeignKey('components.id'), nullable=False)
    asset_id = Column(Integer, ForeignKey('assets.id'), nullable=False)
    started_at = Column(String(40), nullable=False)
    ended_at = Column(String(40), nullable=True)


class Rule(Base):
    __tablename__ = 'rules'
    id = Column(Integer, primary_key=True)
    component_id = Column(Integer, ForeignKey('components.id'), nullable=False)
    name = Column(String(200), nullable=False)
    action = Column(String(20), nullable=False)
    metric = Column(String(20), nullable=False)
    threshold = Column(Float, nullable=False)
    warning_percent = Column(Float, default=80, nullable=False)
    direction = Column(String(5), default='gte', nullable=False)
    enabled = Column(Boolean, default=True, nullable=False)


class Inventory(Base):
    __tablename__ = 'inventory'
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    sku = Column(String(100), default='', nullable=False)
    quantity = Column(Float, default=0, nullable=False)
    minimum = Column(Float, default=1, nullable=False)
    unit = Column(String(30), default='pcs', nullable=False)


class AssetRule(Base):
    __tablename__ = 'asset_rules'
    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey('assets.id'), nullable=False)
    name = Column(String(200), nullable=False)
    action = Column(String(20), nullable=False)
    metric = Column(String(20), nullable=False)
    threshold = Column(Float, nullable=False)
    warning_percent = Column(Float, default=80, nullable=False)
    direction = Column(String(5), default='gte', nullable=False)
    enabled = Column(Boolean, default=True, nullable=False)


class AssetMaintenance(Base):
    __tablename__ = 'asset_maintenance'
    title = Column(String(200), nullable=False, default='', server_default='')
    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey('assets.id'), nullable=False)
    rule_id = Column(Integer, ForeignKey('asset_rules.id'), nullable=True)
    action = Column(String(20), nullable=False)
    note = Column(String(4000), default='', nullable=False)
    cost = Column(Float, default=0, nullable=False)
    created_at = Column(String(40), default=now, nullable=False)


class DeviceState(Base):
    __tablename__ = 'device_states'
    __table_args__ = (UniqueConstraint('asset_id', 'kind'),)
    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey('assets.id'), nullable=False)
    kind = Column(String(20), nullable=False)
    entity_id = Column(String(200), nullable=False)
    state = Column(String(100), nullable=False)
    occurred_at = Column(String(40), nullable=False)
    last_seen = Column(String(40), nullable=True)


class StockMove(Base):
    __tablename__ = 'stock_moves'
    id = Column(Integer, primary_key=True)
    inventory_id = Column(Integer, ForeignKey('inventory.id'), nullable=False)
    delta = Column(Float, nullable=False)
    cost = Column(Float, default=0, nullable=False)
    note = Column(String(2000), default='', nullable=False)
    created_at = Column(String(40), default=now, nullable=False)


class Maintenance(Base):
    __tablename__ = 'maintenance'
    title = Column(String(200), nullable=False, default='', server_default='')
    id = Column(Integer, primary_key=True)
    component_id = Column(Integer, ForeignKey('components.id'), nullable=False)
    rule_id = Column(Integer, ForeignKey('rules.id'), nullable=True)
    action = Column(String(20), nullable=False)
    note = Column(String(4000), default='', nullable=False)
    cost = Column(Float, default=0, nullable=False)
    created_at = Column(String(40), default=now, nullable=False)


class Reading(Base):
    __tablename__ = 'readings'
    __table_args__ = (UniqueConstraint('asset_id', 'source', 'external_id'),)
    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey('assets.id'), nullable=False)
    source = Column(String(200), nullable=False)
    external_id = Column(String(200), nullable=False)
    metric = Column(String(20), nullable=False)
    value = Column(Float, nullable=False)
    mode = Column(String(20), nullable=False)
    profile = Column(String(20), default='manual', nullable=False)
    occurred_at = Column(String(40), nullable=False)


class Activity(Base):
    __tablename__ = 'activities'
    id = Column(Integer, primary_key=True)
    external_id = Column(String(100), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    activity_type = Column(String(100), nullable=False)
    asset_id = Column(Integer, ForeignKey('assets.id'), nullable=True)
    assigned = Column(Boolean, default=False, nullable=False)
    profile = Column(String(20), nullable=False)
    distance = Column(Float, nullable=False)
    hours = Column(Float, nullable=False)
    occurred_at = Column(String(40), nullable=False)
    ignored = Column(Boolean, default=False, nullable=False)
    missing = Column(Boolean, default=False, nullable=False)
    local_date = Column(String(10), nullable=True)
    duration_seconds = Column(Float, nullable=True)
    moving_seconds = Column(Float, nullable=True)
    elapsed_seconds = Column(Float, nullable=True)


class Mapping(Base):
    __tablename__ = 'mappings'
    id = Column(Integer, primary_key=True)
    activity_type = Column(String(100), nullable=False)
    profile = Column(String(20), nullable=False)
    asset_id = Column(Integer, ForeignKey('assets.id'), nullable=True)
    __table_args__ = (UniqueConstraint('activity_type', 'profile'),)


class Notification(Base):
    __tablename__ = 'notifications'
    id = Column(Integer, primary_key=True)
    key = Column(String(200), unique=True, nullable=False)
    payload = Column(JSON, nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    status = Column(String(20), default='pending', nullable=False)
    next_at = Column(String(40), default=now, nullable=False)
    last_error = Column(String(200), default='', nullable=False)


class JobState(Base):
    __tablename__ = 'job_state'
    name = Column(String(100), primary_key=True)
    last_success = Column(String(40), nullable=True)
    last_error = Column(String(200), default='', nullable=False)


class Picture(Base):
    __tablename__ = 'pictures'
    __table_args__ = (CheckConstraint('deleted OR ((asset_id IS NOT NULL AND component_id IS NULL) OR (asset_id IS NULL AND component_id IS NOT NULL))',name='picture_owner'),)
    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey('assets.id'), nullable=True)
    component_id = Column(Integer, ForeignKey('components.id'), nullable=True)
    filename = Column(String(200), nullable=False)
    object_key = Column(String(500), unique=True, nullable=False)
    bucket = Column(String(255), nullable=False)
    size = Column(Integer, nullable=False)
    created_at = Column(String(40), default=now, nullable=False)
    deleted = Column(Boolean, default=False, nullable=False)
    cleanup_error = Column(String(200), default='', nullable=False)


TABLES = [Asset, Component, Installation, Rule, Inventory, StockMove, Maintenance,
          Reading, Activity, Mapping, Notification, JobState, AssetRule, AssetMaintenance, DeviceState, Picture]
