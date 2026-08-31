"""Base protocol every agent implementation satisfies, regardless of which
ExecutionProvider backs it. app/orchestration only ever calls agent.run(input)
and gets back a typed output — it has no idea whether that was rule-based or
model-based."""
from __future__ import annotations

from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.models.enums import ExecutionProvider

InputT = TypeVar("InputT", bound=BaseModel, contravariant=True)
OutputT = TypeVar("OutputT", bound=BaseModel, covariant=True)


class Agent(Protocol[InputT, OutputT]):
    name: str
    provider: ExecutionProvider

    def run(self, input: InputT) -> OutputT: ...
