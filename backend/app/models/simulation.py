"""Local requests. The run graph and evidence payloads are defined by engine and gemini."""
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict


class Upload(BaseModel):
    image: str = Field(max_length=23_000_000)


class Retest(BaseModel):
    goals: list[Literal["mobility", "visibility", "accessibility", "daily_routine"]] = Field(min_length=1, max_length=4)
    idempotency_key: str = Field(min_length=1, max_length=128)


class RunRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    mode: Literal["live", "mock"]
    profile: str = Field(min_length=1, max_length=3000)
    image: str | None = Field(default=None, max_length=23_000_000)
    environment_id: str | None = Field(default=None, pattern="^[a-f0-9]{32}$")
    idempotency_key: str = Field(min_length=1, max_length=128)

