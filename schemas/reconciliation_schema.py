from __future__ import annotations

from dataclasses import field
from typing import Any

from .base import BaseSchema


from dataclasses import dataclass


@dataclass
class ReconciliationRow(BaseSchema):
    field_name: str
    left_value: str | None = None
    right_value: str | None = None
    verdict: str = "missing"
    reason: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)  # type: ignore[assignment]
