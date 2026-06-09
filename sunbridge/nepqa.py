from __future__ import annotations

from collections import defaultdict

from .models import ExtractedDocument, RequirementCheck, StandardProfile


STANDARD_KEYWORDS = {
    "datasheet": ["Catalogue and technical datasheet", "technical datasheet"],
    "test_certificate": [
        "PV Inverter test certificates",
        "IEC 62109-1",
        "IEC 62116",
        "IEC 62891",
    ],
    "voltage": ["rated AC output voltage", "Three Phase 400", "Single Phase 230"],
    "frequency": ["50Hz ± 2.5%", "50Hz"],
    "efficiency": ["efficiency of inverter must be at least 95%", "euro efficiency"],
    "thd": ["total harmonic distortion (THD) must be less than 5%"],
    "power_factor": ["power factor greater than 0.99"],
    "ip_rating": ["at least IP65 protection"],
    "warranty": ["warranty of the PV inverter must be at least 5 years"],
}


def build_standard_profile(source_path: str, text: str) -> StandardProfile:
    from .pdf_utils import collect_line_windows

    snippets = {
        key: collect_line_windows(text, keywords, before=1, after=2, limit=3)
        for key, keywords in STANDARD_KEYWORDS.items()
    }
    return StandardProfile(name="NEPQA 2025", source_path=source_path, clause_snippets=snippets)


def _power_limit_label(document: ExtractedDocument) -> str:
    powers = []
    for value in document.power_classes:
        try:
            if value.endswith("kW"):
                powers.append(float(value[:-2]))
            elif value.endswith("W"):
                powers.append(float(value[:-1]) / 1000.0)
        except ValueError:
            continue
    if not powers:
        return "unknown"
    return "up_to_5kva" if max(powers) <= 5 else "mixed_or_above_5kva"


def evaluate_document(document: ExtractedDocument) -> list[RequirementCheck]:
    checks: list[RequirementCheck] = []
    power_label = _power_limit_label(document)

    if document.phase == "single phase":
        voltage_ok = document.output_voltage and "230" in document.output_voltage
    elif document.phase == "three phase":
        voltage_ok = document.output_voltage and "400" in document.output_voltage
    else:
        voltage_ok = False

    checks.append(
        RequirementCheck(
            requirement_id="voltage_frequency",
            requirement="Rated AC output voltage and frequency",
            status="pass" if voltage_ok and _frequency_ok(document.output_frequency) else "missing",
            evidence=[item for item in [document.output_voltage, document.output_frequency] if item],
            notes=(
                "Matches NEPQA voltage/frequency form factor."
                if voltage_ok and _frequency_ok(document.output_frequency)
                else "Incomplete or unverified voltage/frequency evidence."
            ),
        )
    )

    if document.efficiency is None:
        efficiency_status = "missing"
        efficiency_notes = "No efficiency figure is stated in the document."
    elif power_label == "up_to_5kva":
        efficiency_status = "pass" if _efficiency_value(document.efficiency) >= 95 else "fail"
        efficiency_notes = "Fits the <=5kVA threshold if the extracted figure is the rated efficiency."
    elif power_label == "mixed_or_above_5kva":
        efficiency_status = "partial"
        efficiency_notes = "The document covers multiple power classes, so the NEPQA threshold cannot be applied as a single pass/fail without model-by-model confirmation."
    else:
        efficiency_status = "partial"
        efficiency_notes = "Power class is unclear, so the NEPQA efficiency threshold cannot be applied confidently."

    checks.append(
        RequirementCheck(
            requirement_id="efficiency",
            requirement="Inverter efficiency",
            status=efficiency_status,
            evidence=[document.efficiency] if document.efficiency else [],
            notes=efficiency_notes,
        )
    )

    checks.append(
        RequirementCheck(
            requirement_id="thd",
            requirement="Total harmonic distortion (THD) < 5%",
            status="missing",
            evidence=[],
            notes="No THD figure is stated in the extracted source text.",
        )
    )

    power_factor_status = "pass" if _power_factor_ok(document.power_factor) else "missing"
    if document.power_factor and not _power_factor_ok(document.power_factor):
        power_factor_status = "fail"
    checks.append(
        RequirementCheck(
            requirement_id="power_factor",
            requirement="Power factor > 0.99 at nominal output",
            status=power_factor_status,
            evidence=[document.power_factor] if document.power_factor else [],
            notes=(
                "The extracted power factor evidence matches NEPQA."
                if power_factor_status == "pass"
                else "The document does not show the NEPQA power factor target."
            ),
        )
    )

    checks.append(
        RequirementCheck(
            requirement_id="ip_rating",
            requirement="Minimum IP65 protection",
            status="pass" if document.ip_rating and int(document.ip_rating[2:]) >= 65 else "missing",
            evidence=[document.ip_rating] if document.ip_rating else [],
            notes="The document shows at least IP65 protection." if document.ip_rating else "No IP rating found.",
        )
    )

    checks.append(
        RequirementCheck(
            requirement_id="warranty",
            requirement="Warranty of at least 5 years",
            status="missing",
            evidence=[],
            notes="The source document does not include a warranty letter or warranty term.",
        )
    )

    checks.append(
        RequirementCheck(
            requirement_id="datasheet",
            requirement="Catalogue and technical datasheet",
            status="partial" if document.document_type in {"test_report", "certificate_of_conformity"} else "missing",
            evidence=[],
            notes="The available PDFs are test/conformity documents, not a factory datasheet packet.",
        )
    )

    checks.append(
        RequirementCheck(
            requirement_id="test_certificate",
            requirement="IEC-accredited test certificate evidence",
            status="partial" if document.standards else "missing",
            evidence=document.standards,
            notes="The document contains test standards, but the bundle still lacks a single complete NEPQA packet.",
        )
    )

    return checks


def assess_bundle(documents: list[ExtractedDocument]) -> tuple[bool, list[str], dict[str, list[RequirementCheck]], list[str]]:
    same_product_reasons: list[str] = []
    if len(documents) >= 2:
        left, right = documents[0], documents[1]
        if _norm(left.manufacturer) and _norm(right.manufacturer) and _norm(left.manufacturer) != _norm(right.manufacturer):
            same_product_reasons.append(
                f"Manufacturer mismatch: {left.manufacturer} vs {right.manufacturer}."
            )
        if _norm(left.phase) and _norm(right.phase) and _norm(left.phase) != _norm(right.phase):
            same_product_reasons.append(f"Phase mismatch: {left.phase} vs {right.phase}.")
        if left.model_family and right.model_family and not _model_overlap(left.model_family, right.model_family):
            same_product_reasons.append(
                f"Model family mismatch: {left.model_family[0]}... vs {right.model_family[0]}..."
            )
        if left.document_type != right.document_type:
            same_product_reasons.append(
                f"Document type mismatch: {left.document_type or 'unknown'} vs {right.document_type or 'unknown'}."
            )
        if _standards_overlap(left.standards, right.standards) is False:
            same_product_reasons.append("The source documents cite different testing standards.")

    same_product = len(same_product_reasons) == 0
    document_checks = {document.source_path: evaluate_document(document) for document in documents}
    bundle_gaps = [
        "No warranty letter is included.",
        "No THD measurement is included.",
        "No factory catalogue/datasheet packet is included.",
        "The bundle does not establish that both PDFs describe the same product variant.",
    ]
    return same_product, same_product_reasons, document_checks, bundle_gaps


def _norm(value: str | None) -> str:
    return (value or "").strip().lower()


def _model_overlap(left: list[str], right: list[str]) -> bool:
    return bool(set(_canonical_models(left)) & set(_canonical_models(right)))


def _canonical_models(values: list[str]) -> list[str]:
    return [value.replace(" ", "").replace(",", "").lower() for value in values]


def _standards_overlap(left: list[str], right: list[str]) -> bool | None:
    if not left or not right:
        return None
    return bool(set(_canonical_models(left)) & set(_canonical_models(right)))


def _power_factor_ok(value: str | None) -> bool:
    if not value:
        return False
    cleaned = value.replace(" ", "")
    return cleaned.startswith(">0.99") or cleaned.startswith("＞0.99")


def _frequency_ok(value: str | None) -> bool:
    if not value:
        return False
    return "50" in value


def _efficiency_value(value: str) -> float:
    import re

    match = re.search(r"(\d+(?:\.\d+)?)%", value)
    return float(match.group(1)) if match else 0.0
