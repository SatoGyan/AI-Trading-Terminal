from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SettingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: dict[str, Any] = Field(default_factory=dict)


class SettingRead(BaseModel):
    key: str
    value: dict[str, Any]
