from __future__ import annotations

import json

from schemas.bundle_schema import WorkflowBundle
from sunbridge.groq_client import GroqClient


def build_report(bundle: WorkflowBundle, client: GroqClient | None = None) -> str:
    summary = bundle.executive_summary.strip() or _fallback_summary(bundle)
    if client is not None and client.available:
        try:
            summary = _llm_summary(bundle, client)
        except Exception:
            summary = _fallback_summary(bundle)

    lines: list[str] = []
    lines.append("# SunBridge Trading - Nepal Compliance Draft")
    lines.append("")
    lines.append("## Executive Summary")
    lines.append(summary)
    lines.append("")
    lines.append("## Source Documents")
    lines.append("| Document | Manufacturer | Model | Phase | Voltage | Frequency | IP | Efficiency | Power factor |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for document in bundle.documents:
        lines.append(
            "| {path} | {manufacturer} | {model} | {phase} | {voltage} | {freq} | {ip} | {eff} | {pf} |".format(
                path=document.source_path,
                manufacturer=_safe(document.manufacturer),
                model=_safe(document.model_number or (document.model_family[0] if document.model_family else None)),
                phase=_safe(document.phase),
                voltage=_safe(document.output_voltage),
                freq=_safe(document.output_frequency),
                ip=_safe(document.ip_rating),
                eff=_safe(document.efficiency),
                pf=_safe(document.power_factor),
            )
        )
    lines.append("")
    lines.append("## Reconciliation")
    lines.append("| Field | Left | Right | Verdict | Reason |")
    lines.append("| --- | --- | --- | --- | --- |")
    if len(bundle.documents) >= 2:
        left, right = bundle.documents[0], bundle.documents[1]
        rows = {row.field_name: row for row in bundle.reconciliation}
        for field_name, row in rows.items():
            lines.append(
                f"| {field_name} | {_safe(row.left_value)} | {_safe(row.right_value)} | {row.verdict} | {row.reason} |"
            )
    lines.append("")
    lines.append("## Compliance Findings")
    lines.append("| Scope | Subject | Requirement | Status | Evidence | Notes |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for finding in bundle.compliance:
        lines.append(
            f"| {finding.scope} | {_safe(finding.subject)} | {finding.requirement} | {finding.status} | {_safe('; '.join(finding.evidence) if finding.evidence else None)} | {finding.notes} |"
        )
    lines.append("")
    lines.append("## Bundle Gaps")
    for gap in bundle.bundle_gaps:
        lines.append(f"- {gap}")
    lines.append("")
    lines.append("## Structured Output")
    lines.append("```json")
    lines.append(json.dumps(bundle.model_dump(), indent=2, ensure_ascii=False))
    lines.append("```")
    return "\n".join(lines)


def _llm_summary(bundle: WorkflowBundle, client: GroqClient) -> str:
    prompt = {
        "same_product": bundle.same_product,
        "same_product_reasons": bundle.same_product_reasons,
        "bundle_gaps": bundle.bundle_gaps,
        "documents": [doc.model_dump() for doc in bundle.documents],
        "reconciliation": [row.model_dump() for row in bundle.reconciliation],
        "compliance": [finding.model_dump() for finding in bundle.compliance],
    }
    response = client.chat(
        [
            {
                "role": "system",
                "content": (
                    "Write a concise but honest compliance summary for a Nepal import agent. "
                    "Return strict JSON with keys: summary, recommendation, key_risks. "
                    "Do not invent facts and do not soften conflicts."
                ),
            },
            {"role": "user", "content": json.dumps(prompt, indent=2, ensure_ascii=False)},
        ],
        temperature=0.2,
        max_tokens=900,
        response_format={"type": "json_object"},
        service_tier="auto",
    )
    data = _load_json(response)
    summary = data.get("summary") or ""
    recommendation = data.get("recommendation") or ""
    key_risks = data.get("key_risks") or []
    chunks = [piece.strip() for piece in [summary, recommendation] if piece and piece.strip()]
    if key_risks:
        chunks.append("Key risks: " + "; ".join(str(item) for item in key_risks))
    return " ".join(chunks) if chunks else _fallback_summary(bundle)


def _fallback_summary(bundle: WorkflowBundle) -> str:
    if bundle.same_product:
        return "The packet appears internally consistent, but the compliance evidence still needs to be checked against NEPQA thresholds."
    return (
        f"The packet is not a single coherent dossier. {len(bundle.same_product_reasons)} conflicts were detected, so the shipment should remain pending until the factory clarifies the product family and provides the missing compliance documents."
    )


def _safe(value: str | None) -> str:
    return value if value else "—"


def _load_json(content: str) -> dict:
    stripped = content.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[1]
        if stripped.endswith("```"):
            stripped = stripped[:-3]
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("LLM response did not contain JSON.")
    return json.loads(stripped[start : end + 1])

