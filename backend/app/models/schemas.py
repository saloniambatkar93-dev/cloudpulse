from datetime import datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator

Metric = Literal["cpu", "memory", "error_rate", "response_time", "health"]
Operator = Literal[">", ">=", "<", "<="]
Severity = Literal["info", "warning", "critical"]


class ApplicationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    service_name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,62}$", description="OTel service.name / Prometheus `service` label")
    base_url: AnyHttpUrl
    description: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("name too short")
        return v


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    service_name: str
    base_url: str
    description: str | None
    created_at: datetime


class AlertRuleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    metric: Metric
    operator: Operator
    threshold: float = Field(ge=0)
    severity: Severity
    enabled: bool = True
    application_id: int | None = None


class AlertRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    operator: Operator | None = None
    threshold: float | None = Field(default=None, ge=0)
    severity: Severity | None = None
    enabled: bool | None = None


class AlertRuleOut(AlertRuleCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int


class AlertOut(BaseModel):
    id: int
    rule_id: int
    application_id: int
    application_name: str
    severity: str
    message: str
    value: float
    status: str
    acknowledged: bool
    acknowledged_at: datetime | None
    created_at: datetime
    resolved_at: datetime | None
