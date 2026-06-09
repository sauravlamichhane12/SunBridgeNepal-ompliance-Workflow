from __future__ import annotations

from dataclasses import field
from typing import Any

from .base import BaseSchema


from dataclasses import dataclass


@dataclass
class ProductFacts(BaseSchema):
    source_path: str
    title: str = ""
    document_type: str = "unknown"
    manufacturer: str | None = None
    applicant: str | None = None
    factory: str | None = None
    brand: str | None = None
    model_number: str | None = None
    model_family: list[str] = field(default_factory=list)  # type: ignore[assignment]
    certificate_number: str | None = None
    test_lab: str | None = None
    standards: list[str] = field(default_factory=list)  # type: ignore[assignment]
    phase: str | None = None
    output_voltage: str | None = None
    output_frequency: str | None = None
    ip_rating: str | None = None
    efficiency: str | None = None
    power_factor: str | None = None
    warranty_years: int | None = None
    rated_power_summary: str | None = None
    power_classes: list[str] = field(default_factory=list)  # type: ignore[assignment]
    notes: list[str] = field(default_factory=list)  # type: ignore[assignment]
    evidence: dict[str, list[str]] = field(default_factory=dict)  # type: ignore[assignment]
    metadata: dict[str, Any] = field(default_factory=dict)  # type: ignore[assignment]
