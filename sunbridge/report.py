from __future__ import annotations

from collections.abc import Iterable

from .models import BundleAssessment, ComplianceBundle, ExtractedDocument


def _table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [len(header) for header in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    def fmt(row: list[str]) -> str:
        return "| " + " | ".join(cell.ljust(widths[idx]) for idx, cell in enumerate(row)) + " |"

    separator = "| " + " | ".join("-" * width for width in widths) + " |"
    return "\n".join([fmt(headers), separator, *[fmt(row) for row in rows]])


def _short(value: str | None) -> str:
    return value or "—"


def render_markdown(bundle: ComplianceBundle) -> str:
    lines: list[str] = []
    lines.append("# SunBridge Trading - Nepal Compliance Draft")
    lines.append("")
    lines.append("## Executive Summary")
    lines.append(bundle.executive_summary.strip() or "The source packet is not internally consistent enough to be treated as a single product dossier.")
    lines.append("")

    lines.append("## Evidence Overview")
    headers = ["Document", "Type", "Manufacturer", "Model family", "Phase", "Voltage", "Frequency", "IP", "Efficiency", "Power factor"]
    rows = [
        [
            _short(doc.source_path),
            _short(doc.document_type),
            _short(doc.manufacturer),
            _short(doc.model_family[0] if doc.model_family else doc.model),
            _short(doc.phase),
            _short(doc.output_voltage),
            _short(doc.output_frequency),
            _short(doc.ip_rating),
            _short(doc.efficiency),
            _short(doc.power_factor),
        ]
        for doc in bundle.documents
    ]
    lines.append(_table(headers, rows))
    lines.append("")

    lines.append("## Bundle Assessment")
    lines.append(f"- Same product: {'Yes' if bundle.assessment.same_product else 'No'}")
    for reason in bundle.assessment.same_product_reasons:
        lines.append(f"- {reason}")
    lines.append("")

    lines.append("## NEPQA Checks")
    for doc in bundle.documents:
        lines.append(f"### {doc.source_path}")
        doc_checks = bundle.assessment.document_checks.get(doc.source_path, [])
        rows = [
            [
                check.requirement,
                check.status,
                "; ".join(check.evidence) if check.evidence else "—",
                check.notes or "—",
            ]
            for check in doc_checks
        ]
        lines.append(_table(["Requirement", "Status", "Evidence", "Notes"], rows))
        lines.append("")

    lines.append("## Gaps")
    for gap in bundle.assessment.bundle_gaps:
        lines.append(f"- {gap}")
    lines.append("")

    lines.append("## Recommendation")
    lines.append(
        "Hold the shipment packet as pending until the factory provides a single model-specific datasheet, a warranty letter, THD evidence, and clarification that the two PDFs belong to the same product family."
    )
    lines.append("")

    lines.append("## Structured Output")
    lines.append("```json")
    import json

    lines.append(json.dumps(bundle.to_dict(), indent=2, ensure_ascii=False))
    lines.append("```")
    return "\n".join(lines)


def summarize_for_prompt(documents: list[ExtractedDocument], assessment: BundleAssessment) -> str:
    import json

    payload = {
        "documents": [document.to_dict() for document in documents],
        "assessment": assessment.to_dict(),
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)

