from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, field_validator, SecretStr

Metric = Literal['km', 'hours', 'cycles', 'quantity', 'condition', 'days']
Profile = Literal['outdoor', 'indoor', 'manual']


def timestamp(value):
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError('Timestamp must include a timezone')
    return dt.astimezone(timezone.utc).isoformat()


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class ArchiveInput(Input):
    effective_at: str
    close_installations: bool = False
    _effective = field_validator('effective_at')(timestamp)


class AssetInput(Input):
    purchase_date: str | None = None
    warranty_expiry: str | None = None
    disposal_date: str | None = None
    purchase_price: float | None = Field(default=None, ge=0)
    disposal_proceeds: float | None = Field(default=None, ge=0)
    disposal_method: str | None = Field(default=None, max_length=100)

    @field_validator('purchase_date', 'warranty_expiry', 'disposal_date')
    @classmethod
    def calendar_date(cls, value):
        from datetime import date
        return date.fromisoformat(value).isoformat() if value is not None else None

    name: str = Field(min_length=1, max_length=200)
    category: str = Field(default='Equipment', max_length=80)
    offsets: dict[str, float] = Field(default_factory=dict)
    notes: str = Field(default='', max_length=4000)
    in_use_since: str
    time_basis: Literal['timer', 'moving', 'elapsed'] = 'timer'
    garmin_enabled: bool = False
    template: Literal['custom', 'smart_sensor', 'appliance', 'vehicle'] = 'custom'
    location: str = Field(default='', max_length=120)
    model: str = Field(default='', max_length=200)
    battery_type: str = Field(default='', max_length=100)
    ha_battery_entity: str = Field(default='', max_length=200, pattern=r'^(|[a-z_]+\.[a-z0-9_]+)$')
    ha_availability_entity: str = Field(default='', max_length=200, pattern=r'^(|[a-z_]+\.[a-z0-9_]+)$')
    tracked_metrics: list[Literal['km', 'hours', 'cycles', 'quantity']] = Field(default_factory=lambda: ['hours', 'cycles'], max_length=4)
    _in_use_since = field_validator('in_use_since')(timestamp)

    @field_validator('offsets')
    @classmethod
    def offsets_valid(cls, value):
        import math
        if any(k not in ('km', 'hours', 'cycles', 'quantity') or not math.isfinite(v) or v < 0 for k, v in value.items()):
            raise ValueError('Offsets must be nonnegative cumulative metrics')
        return value


class ComponentInput(Input):
    name: str = Field(min_length=1, max_length=200)
    component_type: str = Field(default='', max_length=80)
    notes: str = Field(default='', max_length=4000)
    parent_id: int | None = None
    profiles: list[Profile] = Field(default_factory=lambda: ['outdoor', 'indoor', 'manual'])
    offsets: dict[str, float] = Field(default_factory=dict)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    asset_id: int | None = None
    installed_at: str | None = None
    in_use_since: str | None = None

    @field_validator('installed_at', 'in_use_since')
    @classmethod
    def installation_timestamp(cls, value):
        return timestamp(value) if value else None
    _created_at = field_validator('created_at')(timestamp)
    _offsets = field_validator('offsets')(AssetInput.offsets_valid.__func__)


class InstallInput(Input):
    asset_id: int
    started_at: str | None = None

    @field_validator('started_at')
    @classmethod
    def validate_start(cls, value):
        return timestamp(value) if value else None


class RuleInput(Input):
    component_id: int
    name: str = Field(min_length=1, max_length=200)
    action: Literal['service', 'replace']
    metric: Metric
    threshold: float = Field(gt=0)
    warning_percent: float = Field(default=80, ge=0, le=100)
    direction: Literal['gte', 'lte'] = 'gte'
    enabled: bool = True


class InventoryInput(Input):
    initial_quantity: float = Field(default=0, ge=0)
    name: str = Field(min_length=1, max_length=200)
    sku: str = Field(default='', max_length=100)
    minimum: float = Field(default=1, ge=0)
    unit: str = Field(default='pcs', max_length=30)


class AssetRuleInput(RuleInput):
    component_id: None = None
    asset_id: int


class DatedMaintenanceInput(Input):
    title: str = Field(default='', max_length=200)

    @field_validator('title')
    @classmethod
    def clean_title(cls, value):
        if not value.strip():
            raise ValueError('Enter a title')
        return value.strip()

    occurred_at: str | None = None

    @field_validator('occurred_at')
    @classmethod
    def performed_timestamp(cls, value):
        return timestamp(value) if value is not None else None


class CareEdit(DatedMaintenanceInput):
    title: str = Field(min_length=1, max_length=200)
    note: str = Field(max_length=4000)
    cost: float = Field(ge=0)


class AssetMaintenanceInput(DatedMaintenanceInput):
    rule_id: int | None = None
    action: Literal['service', 'replace', 'inspect', 'delete'] = 'inspect'
    confirm_name: str | None = Field(default=None, max_length=200)
    note: str = Field(default='', max_length=4000)
    cost: float = Field(default=0, ge=0)
    inventory_id: int | None = None
    quantity: float = Field(default=1, gt=0)


class HAStateInput(Input):
    entity_id: str = Field(max_length=200, pattern=r'^[a-z_]+\.[a-z0-9_]+$')
    state: str = Field(min_length=1, max_length=100)
    occurred_at: str
    _occurred_at = field_validator('occurred_at')(timestamp)


class StockInput(Input):
    delta: float
    cost: float = Field(default=0, ge=0)
    note: str = Field(default='', max_length=2000)


class MaintenanceInput(DatedMaintenanceInput):
    rule_id: int | None = None
    action: Literal['service', 'replace', 'inspect', 'remove', 'delete']
    confirm_name: str | None = Field(default=None, max_length=200)
    note: str = Field(default='', max_length=4000)
    cost: float = Field(default=0, ge=0)
    inventory_id: int | None = None
    quantity: float = Field(default=1, gt=0)
    replacement_name: str | None = Field(default=None, max_length=200)


class ReadingInput(Input):
    asset_id: int
    source: str = Field(min_length=1, max_length=200)
    external_id: str = Field(min_length=1, max_length=200)
    metric: Literal['km', 'hours', 'cycles', 'quantity', 'condition']
    value: float = Field(ge=0)
    mode: Literal['delta', 'counter', 'gauge'] = 'counter'
    profile: Profile = 'manual'
    occurred_at: str
    _timestamp = field_validator('occurred_at')(timestamp)


class MappingInput(Input):
    activity_type: str = Field(min_length=1, max_length=100)
    profile: Profile
    asset_id: int | None = None


class Assignment(Input):
    asset_id: int | None = None
    profile: Profile
    ignored: bool = False


class Login(Input):
    username: str = Field(max_length=200)
    password: str = Field(max_length=1000)


class GarminCredentialsInput(Input):
    api_key: SecretStr | None = Field(default=None, min_length=1, max_length=4096)


class GarminRow(Input):
    activityId: int
    activityName: str = Field(default='Garmin activity', max_length=200)
    startTimeGMT: str
    startTimeLocal: str | None = None
    activityType: dict
    distance: float = Field(default=0, ge=0)
    duration: float | None = Field(default=None, ge=0)
    movingDuration: float | None = Field(default=None, ge=0)
    elapsedDuration: float | None = Field(default=None, ge=0)

    model_config = ConfigDict(extra='ignore', allow_inf_nan=False)
