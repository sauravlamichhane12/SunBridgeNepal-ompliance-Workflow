from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ExtractedDocument:
    source_path: str
    title: str = ""
    document_type: str = ""
    manufacturer: str | None = None
    applicant: str | None = None
    factory: str | None = None
    brand: str | None = None
    model: str | None = None
    model_family: list[str] = field(default_factory=list)
    certificate_number: str | None = None
    test_lab: str | None = None
    standards: list[str] = field(default_factory=list)
    phase: str | None = None
    output_voltage: str | None = None
    output_frequency: str | None = None
    ip_rating: str | None = None
    efficiency: str | None = None
    power_factor: str | None = None
    warranty_years: str | None = None
    rated_power_summary: str | None = None
    power_classes: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    evidence: dict[str, list[str]] = field(default_factory=dict)
    raw_heuristics: dict[str, Any] = field(default_factory=dict)
    llm_summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RequirementCheck:
    requirement_id: str
    requirement: str
    status: str
    evidence: list[str] = field(default_factory=list)
    notes: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BundleAssessment:
    same_product: bool
    same_product_reasons: list[str] = field(default_factory=list)
    document_checks: dict[str, list[RequirementCheck]] = field(default_factory=dict)
    bundle_gaps: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "same_product": self.same_product,
            "same_product_reasons": list(self.same_product_reasons),
            "document_checks": {
                key: [check.to_dict() for check in checks]
                for key, checks in self.document_checks.items()
            },
            "bundle_gaps": list(self.bundle_gaps),
        }


@dataclass
class StandardProfile:
    name: str
    source_path: str
    clause_snippets: dict[str, list[str]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ComplianceBundle:
    standard: StandardProfile
    documents: list[ExtractedDocument]
    assessment: BundleAssessment
    executive_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "standard": self.standard.to_dict(),
            "documents": [document.to_dict() for document in self.documents],
            "assessment": self.assessment.to_dict(),
            "executive_summary": self.executive_summary,
        }

