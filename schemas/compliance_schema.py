from __future__ import annotations

from dataclasses import field
from typing import Any

from .base import BaseSchema


from dataclasses import dataclass


@dataclass
class ComplianceFinding(BaseSchema):
    scope: str = "document"
    subject: str = ""
    requirement_id: str = ""
    requirement: str = ""
    status: str = "Pending"
    evidence: list[str] = field(default_factory=list)  # type: ignore[assignment]
    notes: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)  # type: ignore[assignment]
