from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from schemas.bundle_schema import WorkflowBundle
from schemas.compliance_schema import ComplianceFinding
from schemas.nepqa_schema import NepqaThresholds
from schemas.product_schema import ProductFacts
from schemas.raw_schema import RawDocument
from schemas.reconciliation_schema import ReconciliationRow


@dataclass
class WorkflowState:
    document_paths: list[str]
    standard_path: str
    raw_documents: dict[str, RawDocument] = field(default_factory=dict)
    raw_standard: RawDocument | None = None
    product_facts: dict[str, ProductFacts] = field(default_factory=dict)
    thresholds: NepqaThresholds | None = None
    reconciliation: list[ReconciliationRow] = field(default_factory=list)
    compliance: list[ComplianceFinding] = field(default_factory=list)
    same_product: bool = False
    same_product_reasons: list[str] = field(default_factory=list)
    bundle_gaps: list[str] = field(default_factory=list)
    executive_summary: str = ""
    report_markdown: str = ""
    report_json: dict[str, Any] = field(default_factory=dict)

    def to_bundle(self) -> WorkflowBundle:
        return WorkflowBundle(
            documents=list(self.product_facts.values()),
            thresholds=self.thresholds,
            reconciliation=self.reconciliation,
            compliance=self.compliance,
            same_product=self.same_product,
            same_product_reasons=self.same_product_reasons,
            bundle_gaps=self.bundle_gaps,
            executive_summary=self.executive_summary,
            report_markdown=self.report_markdown,
            metadata={"document_paths": self.document_paths, "standard_path": self.standard_path},
        )

