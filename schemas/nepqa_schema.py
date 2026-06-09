from __future__ import annotations

from dataclasses import field
from typing import Any

from .base import BaseSchema


from dataclasses import dataclass


@dataclass
class NepqaThresholds(BaseSchema):
    source_path: str
    title: str = "NEPQA 2025"
    rated_ac_output_voltage_single_phase: str = "230±10% VAC (L-N)"
    rated_ac_output_voltage_three_phase: str = "400±10% VAC (L-L)"
    output_frequency_hz: str = "50Hz ± 2.5%"
    efficiency_min_up_to_5kva: float = 95.0
    efficiency_min_above_5kva: float = 97.0
    euro_efficiency_min_up_to_5kva: float = 94.0
    euro_efficiency_min_above_5kva: float = 96.0
    thd_max_percent: float = 5.0
    power_factor_min: float = 0.99
    ip_min: int = 65
    warranty_years_min: int = 5
    required_docs: list[str] = field(default_factory=lambda: [  # type: ignore[assignment]
        "catalogue and technical datasheet",
        "test certificate",
        "warranty letter",
    ])
    clause_snippets: dict[str, list[str]] = field(default_factory=dict)  # type: ignore[assignment]
    metadata: dict[str, Any] = field(default_factory=dict)  # type: ignore[assignment]
