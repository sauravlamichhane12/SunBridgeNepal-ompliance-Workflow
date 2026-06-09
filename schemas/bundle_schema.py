from __future__ import annotations

from dataclasses import field
from typing import Any

from .base import BaseSchema
from .compliance_schema import ComplianceFinding
from .nepqa_schema import NepqaThresholds
from .product_schema import ProductFacts
from .reconciliation_schema import ReconciliationRow


from dataclasses import dataclass


@dataclass
class WorkflowBundle(BaseSchema):
    documents: list[ProductFacts] = field(default_factory=list)  # type: ignore[assignment]
    thresholds: NepqaThresholds | None = None
    reconciliation: list[ReconciliationRow] = field(default_factory=list)  # type: ignore[assignment]
    compliance: list[ComplianceFinding] = field(default_factory=list)  # type: ignore[assignment]
    same_product: bool = False
    same_product_reasons: list[str] = field(default_factory=list)  # type: ignore[assignment]
    bundle_gaps: list[str] = field(default_factory=list)  # type: ignore[assignment]
    executive_summary: str = ""
    report_markdown: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)  # type: ignore[assignment]
