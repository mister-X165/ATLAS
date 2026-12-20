from typing import Literal

from pydantic import BaseModel, Field


class ModelProfile(BaseModel):
    mode: Literal["fast", "private", "smart", "deep"] = "fast"


class IncomingEvent(ModelProfile):
    text: str = Field(min_length=1, max_length=16000)
    source: str = "desktop"
    role: str = "atlas"


class OutgoingResponse(BaseModel):
    text: str
    confirmation: str = ""


class ToolCall(BaseModel):
    name: str
    args: str = ""


class ToolResult(BaseModel):
    value: str
    ok: bool = True
