from __future__ import annotations

import json
import re

from schemas.compliance_schema import ComplianceFinding
from schemas.nepqa_schema import NepqaThresholds
from schemas.product_schema import ProductFacts
from sunbridge.groq_client import GroqClient


def evaluate_compliance(
    product: ProductFacts,
    thresholds: NepqaThresholds,
    client: GroqClient | None = None,
) -> list[ComplianceFinding]:
    if client is not None and client.available:
        try:
            findings = _llm_evaluate_compliance(product, thresholds, client)
            if findings:
                return findings
        except Exception:
            pass

    return _rule_based_evaluate_compliance(product, thresholds)


def _rule_based_evaluate_compliance(product: ProductFacts, thresholds: NepqaThresholds) -> list[ComplianceFinding]:
    findings: list[ComplianceFinding] = []
    subject = product.source_path

    findings.append(
        _voltage_frequency_check(product, thresholds, subject)
    )
    findings.append(_efficiency_check(product, thresholds, subject))
    findings.append(_thd_check(product, thresholds, subject))
    findings.append(_power_factor_check(product, thresholds, subject))
    findings.append(_ip_check(product, thresholds, subject))
    findings.append(_warranty_check(product, thresholds, subject))
    findings.append(_docs_check(product, subject))
    findings.append(_certificate_check(product, subject))
    return findings


def _llm_evaluate_compliance(
    product: ProductFacts,
    thresholds: NepqaThresholds,
    client: GroqClient,
) -> list[ComplianceFinding]:
    prompt = {
        "product": product.model_dump(),
        "thresholds": thresholds.model_dump(),
        "requirements": [
            {
                "requirement_id": "voltage_frequency",
                "requirement": "Rated voltage and frequency",
                "decision_rule": "Decide pass only if the product voltage and frequency clearly fit the NEPQA requirements for the stated phase.",
            },
            {
                "requirement_id": "efficiency",
                "requirement": "Inverter efficiency",
                "decision_rule": "Compare the efficiency value to the applicable threshold using the product's power class if available.",
            },
            {
                "requirement_id": "thd",
                "requirement": "Total harmonic distortion",
                "decision_rule": "Mark pending if no THD value is provided in the source document.",
            },
            {
                "requirement_id": "power_factor",
                "requirement": "Power factor",
                "decision_rule": "Compare against the minimum power factor threshold and explain whether the stated value is sufficient.",
            },
            {
                "requirement_id": "ip_rating",
                "requirement": "Ingress protection",
                "decision_rule": "Check whether the IP rating meets or exceeds the minimum IP requirement.",
            },
            {
                "requirement_id": "warranty",
                "requirement": "Warranty period",
                "decision_rule": "Compare the stated warranty against the minimum warranty requirement.",
            },
            {
                "requirement_id": "catalogue",
                "requirement": "Catalogue and technical datasheet",
                "decision_rule": "Mark pending unless the source packet clearly includes a catalogue or technical datasheet.",
            },
            {
                "requirement_id": "test_certificate",
                "requirement": "IEC-accredited test certificate",
                "decision_rule": "Mark unclear if only standards are listed; mark pass only if a complete certificate packet is explicit.",
            },
        ],
        "output_format": {
            "findings": [
                {
                    "scope": "document",
                    "subject": product.source_path,
                    "requirement_id": "string",
                    "requirement": "string",
                    "status": "Pass|Fail|Unclear|Pending",
                    "evidence": ["string"],
                    "notes": "string",
                }
            ]
        },
    }
    response = client.chat(
        [
            {
                "role": "system",
                "content": (
                    "You are a compliance agent for inverter documentation. "
                    "Return strict JSON with a single key named findings. "
                    "Do not invent facts. Use only the provided product data and thresholds. "
                    "Keep the findings ordered as supplied in the requirements list."
                ),
            },
            {"role": "user", "content": json.dumps(prompt, indent=2, ensure_ascii=False)},
        ],
        temperature=0.0,
        max_tokens=2200,
        response_format={"type": "json_object"},
        service_tier="auto",
    )
    payload = _load_json(response)
    findings_payload = payload.get("findings", [])
    findings: list[ComplianceFinding] = []
    for item in findings_payload:
        finding = ComplianceFinding.model_validate(item)
        finding.scope = finding.scope or "document"
        if not finding.subject:
            finding.subject = product.source_path
        findings.append(finding)
    return findings


def bundle_findings(reconciliation_rows: list, thresholds: NepqaThresholds) -> list[ComplianceFinding]:
    mismatches = [row for row in reconciliation_rows if row.verdict == "mismatch"]
    if not mismatches:
        status = "Pass"
        notes = "The two PDFs appear to describe the same product family."
    else:
        status = "Fail"
        notes = "The PDFs describe different product variants and should not be treated as one dossier."
    return [
        ComplianceFinding(
            scope="bundle",
            subject="two PDFs",
            requirement_id="product_identity",
            requirement="Both PDFs must describe the same product",
            status=status,
            evidence=[row.reason for row in mismatches[:5]],
            notes=notes,
        )
    ]


def _voltage_frequency_check(product: ProductFacts, thresholds: NepqaThresholds, subject: str) -> ComplianceFinding:
    if not product.output_voltage or not product.output_frequency:
        return _finding(subject, "voltage_frequency", "Rated voltage and frequency", "Pending", [], "Voltage/frequency evidence is incomplete.")
    if product.phase == "single phase":
        voltage_ok = "230" in product.output_voltage
    elif product.phase == "three phase":
        voltage_ok = "400" in product.output_voltage or "230/400" in product.output_voltage
    else:
        voltage_ok = False
    frequency_ok = "50" in product.output_frequency
    if voltage_ok and frequency_ok:
        return _finding(subject, "voltage_frequency", "Rated voltage and frequency", "Pass", [product.output_voltage, product.output_frequency], "Matches NEPQA voltage/frequency requirements.")
    return _finding(subject, "voltage_frequency", "Rated voltage and frequency", "Fail", [product.output_voltage, product.output_frequency], "Voltage or frequency does not clearly meet NEPQA expectations.")


def _efficiency_check(product: ProductFacts, thresholds: NepqaThresholds, subject: str) -> ComplianceFinding:
    if not product.efficiency:
        return _finding(subject, "efficiency", "Inverter efficiency", "Pending", [], "No efficiency value is stated.")
    value = _first_number(product.efficiency)
    if value is None:
        return _finding(subject, "efficiency", "Inverter efficiency", "Unclear", [product.efficiency], "Efficiency is stated, but the numeric value could not be normalized.")
    max_kw = _max_power_kw(product.power_classes)
    if max_kw is None:
        if value >= thresholds.efficiency_min_up_to_5kva:
            return _finding(subject, "efficiency", "Inverter efficiency", "Pass", [product.efficiency], "Efficiency meets the 5kVA threshold, but model class is not explicit.")
        return _finding(subject, "efficiency", "Inverter efficiency", "Fail", [product.efficiency], "Efficiency is below the minimum threshold.")
    threshold = thresholds.efficiency_min_up_to_5kva if max_kw <= 5 else thresholds.efficiency_min_above_5kva
    if value >= threshold:
        return _finding(subject, "efficiency", "Inverter efficiency", "Pass", [product.efficiency], f"Efficiency meets the threshold for a {max_kw:g}kW class.")
    return _finding(subject, "efficiency", "Inverter efficiency", "Fail", [product.efficiency], "Efficiency is below the relevant threshold.")


def _thd_check(product: ProductFacts, thresholds: NepqaThresholds, subject: str) -> ComplianceFinding:
    return _finding(subject, "thd", "Total harmonic distortion", "Pending", [], "No THD value is provided in the source PDF.")


def _power_factor_check(product: ProductFacts, thresholds: NepqaThresholds, subject: str) -> ComplianceFinding:
    if not product.power_factor:
        return _finding(subject, "power_factor", "Power factor", "Pending", [], "No power factor value is provided.")
    normalized = product.power_factor.replace(" ", "")
    numeric = _first_number(product.power_factor)
    if numeric is not None and numeric >= thresholds.power_factor_min:
        return _finding(subject, "power_factor", "Power factor", "Pass", [product.power_factor], "Power factor exceeds the NEPQA minimum.")
    if numeric is not None and numeric < thresholds.power_factor_min:
        return _finding(subject, "power_factor", "Power factor", "Fail", [product.power_factor], "Power factor is below the NEPQA minimum.")
    if "0.8" in normalized:
        return _finding(subject, "power_factor", "Power factor", "Fail", [product.power_factor], "Power factor is clearly below the NEPQA minimum.")
    return _finding(subject, "power_factor", "Power factor", "Unclear", [product.power_factor], "Power factor is stated, but cannot be normalized confidently.")


def _ip_check(product: ProductFacts, thresholds: NepqaThresholds, subject: str) -> ComplianceFinding:
    if not product.ip_rating:
        return _finding(subject, "ip_rating", "Ingress protection", "Pending", [], "No IP rating is stated.")
    match = re.search(r"IP(\d{2})", product.ip_rating.upper())
    if not match:
        return _finding(subject, "ip_rating", "Ingress protection", "Unclear", [product.ip_rating], "IP rating is present but malformed.")
    rating = int(match.group(1))
    if rating >= thresholds.ip_min:
        return _finding(subject, "ip_rating", "Ingress protection", "Pass", [product.ip_rating], "IP rating meets NEPQA minimum.")
    return _finding(subject, "ip_rating", "Ingress protection", "Fail", [product.ip_rating], "IP rating is below the NEPQA minimum.")


def _warranty_check(product: ProductFacts, thresholds: NepqaThresholds, subject: str) -> ComplianceFinding:
    if product.warranty_years is None:
        return _finding(subject, "warranty", "Warranty period", "Pending", [], "No warranty period is stated.")
    if product.warranty_years >= thresholds.warranty_years_min:
        return _finding(subject, "warranty", "Warranty period", "Pass", [f"{product.warranty_years} years"], "Warranty meets the minimum requirement.")
    return _finding(subject, "warranty", "Warranty period", "Fail", [f"{product.warranty_years} years"], "Warranty is below the minimum requirement.")


def _docs_check(product: ProductFacts, subject: str) -> ComplianceFinding:
    if product.title and product.document_type in {"test_report", "certificate_of_conformity"}:
        return _finding(subject, "catalogue", "Catalogue and technical datasheet", "Pending", [], "The source PDFs are test/conformity documents, not a datasheet packet.")
    return _finding(subject, "catalogue", "Catalogue and technical datasheet", "Pending", [], "No catalogue or datasheet is included.")


def _certificate_check(product: ProductFacts, subject: str) -> ComplianceFinding:
    if product.standards:
        return _finding(subject, "test_certificate", "IEC-accredited test certificate", "Unclear", product.standards[:4], "Standards are listed, but the bundle does not include a complete approved test packet.")
    return _finding(subject, "test_certificate", "IEC-accredited test certificate", "Pending", [], "No test standard is stated.")


def _finding(subject: str, requirement_id: str, requirement: str, status: str, evidence: list[str], notes: str) -> ComplianceFinding:
    return ComplianceFinding(
        scope="document",
        subject=subject,
        requirement_id=requirement_id,
        requirement=requirement,
        status=status,
        evidence=[item for item in evidence if item],
        notes=notes,
    )


def _first_number(value: str) -> float | None:
    match = re.search(r"(\d+(?:\.\d+)?)", value)
    return float(match.group(1)) if match else None


def _max_power_kw(values: list[str]) -> float | None:
    parsed: list[float] = []
    for value in values:
        match = re.search(r"(\d+(?:\.\d+)?)\s*kW", value, flags=re.I)
        if match:
            parsed.append(float(match.group(1)))
            continue
        match = re.search(r"(\d+)\s*W", value, flags=re.I)
        if match:
            parsed.append(float(match.group(1)) / 1000.0)
    return max(parsed) if parsed else None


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
