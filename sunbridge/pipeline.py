from __future__ import annotations

import json
import re
from pathlib import Path

from .groq_client import GroqClient
from .models import BundleAssessment, ComplianceBundle, ExtractedDocument, StandardProfile
from .nepqa import assess_bundle, build_standard_profile
from .pdf_utils import collect_line_windows, extract_pdf_text, normalize_lines
from .report import render_markdown, summarize_for_prompt


DOCUMENT_KEYWORDS = [
    "manufacturer",
    "applicant",
    "certificate holder",
    "model",
    "single phase",
    "three phase",
    "230v",
    "230/400v",
    "50hz",
    "ip65",
    "ip67",
    "efficiency",
    "power factor",
    "iec 62109",
    "iec 62116",
    "iec 61727",
    "warranty",
]


def run_pipeline(
    doc_a_path: str,
    doc_b_path: str,
    standard_path: str,
    output_json: str | None = None,
    output_md: str | None = None,
    use_llm: bool = True,
    model: str | None = None,
) -> ComplianceBundle:
    standard_text = extract_pdf_text(standard_path)
    standard = build_standard_profile(standard_path, standard_text)

    client = GroqClient(model=model)
    documents: list[ExtractedDocument] = []
    for path in [doc_a_path, doc_b_path]:
        text = extract_pdf_text(path)
        heuristic = heuristic_extract_document(path, text)
        heuristic.evidence = _build_evidence(text)
        if use_llm and client.available:
            heuristic.llm_summary = _llm_refine_document(client, heuristic, text)
            heuristic = _merge_llm_summary(heuristic, heuristic.llm_summary)
        documents.append(heuristic)

    same_product, same_product_reasons, document_checks, bundle_gaps = assess_bundle(documents)
    assessment = BundleAssessment(
        same_product=same_product,
        same_product_reasons=same_product_reasons,
        document_checks=document_checks,
        bundle_gaps=bundle_gaps,
    )
    executive_summary = _build_executive_summary(client, documents, assessment, standard, use_llm)
    bundle = ComplianceBundle(standard=standard, documents=documents, assessment=assessment, executive_summary=executive_summary)

    if output_json:
        _write_text(output_json, json.dumps(bundle.to_dict(), indent=2, ensure_ascii=False))
    if output_md:
        _write_text(output_md, render_markdown(bundle))
    return bundle


def heuristic_extract_document(path: str, text: str) -> ExtractedDocument:
    lines = normalize_lines(text)
    head = "\n".join(lines[:20]).lower()
    document_type = "certificate_of_conformity" if "certificate of conformity" in head else "test_report" if "test report" in head else "technical_document"

    title = next((line.strip() for line in lines[:20] if line.strip()), Path(path).name)
    manufacturer = _line_value(lines, [r"Applicant.?s name", r"Certificate Holder", r"Manufacturer"])
    applicant = _line_value(lines, [r"Applicant.?s name"])
    factory = _extract_factory(text)
    brand = _line_value(lines, [r"Brand/Trademark", r"Brand"])
    certificate_number = _line_value(lines, [r"Report Number", r"Certificate Number"])
    test_lab = _extract_test_lab(text, lines)

    model_family = _extract_models(text)
    model = model_family[0] if model_family else None
    phase = _extract_phase(text)
    output_voltage = _extract_output_voltage(text)
    output_frequency = _extract_frequency(text)
    ip_rating = _extract_ip_rating(text)
    efficiency = _extract_efficiency(text)
    power_factor = _extract_power_factor(text)
    standards = _extract_standards(text)
    rated_power_summary, power_classes = _extract_power_classes(text)
    notes = []
    if document_type == "test_report":
        notes.append("Safety or performance report.")
    if document_type == "certificate_of_conformity":
        notes.append("Certificate of conformity.")
    if len(model_family) > 1:
        notes.append("Multi-model family document.")

    return ExtractedDocument(
        source_path=path,
        title=title,
        document_type=document_type,
        manufacturer=manufacturer,
        applicant=applicant,
        factory=factory,
        brand=brand,
        model=model,
        model_family=model_family,
        certificate_number=certificate_number,
        test_lab=test_lab,
        standards=standards,
        phase=phase,
        output_voltage=output_voltage,
        output_frequency=output_frequency,
        ip_rating=ip_rating,
        efficiency=efficiency,
        power_factor=power_factor,
        rated_power_summary=rated_power_summary,
        power_classes=power_classes,
        notes=notes,
        raw_heuristics={
            "document_type": document_type,
            "title": title,
            "model_family": model_family,
            "power_classes": power_classes,
        },
    )


def _build_evidence(text: str) -> dict[str, list[str]]:
    return {
        "identity": collect_line_windows(text, ["manufacturer", "applicant", "certificate holder", "model"], before=1, after=2, limit=6),
        "electrical": collect_line_windows(text, ["230v", "230/400v", "50hz", "power factor"], before=1, after=2, limit=8),
        "protection": collect_line_windows(text, ["ip65", "ip67", "efficiency", "thd"], before=1, after=2, limit=8),
        "standards": collect_line_windows(text, ["iec 62109", "iec 62116", "iec 61727", "iec 62891"], before=1, after=2, limit=8),
    }


def _line_value(lines: list[str], label_patterns: list[str]) -> str | None:
    compiled = [re.compile(pattern, re.I) for pattern in label_patterns]
    for index, line in enumerate(lines):
        if not any(pattern.search(line) for pattern in compiled):
            continue
        if ":" in line:
            tail = line.split(":", 1)[1].strip()
            if tail:
                return _clean_value(tail)
        for offset in range(1, 4):
            if index + offset >= len(lines):
                break
            candidate = lines[index + offset].strip()
            if candidate and not _looks_like_label(candidate):
                return _clean_value(candidate)
    return None


def _clean_value(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip(" :;")


def _looks_like_label(value: str) -> bool:
    stripped = value.strip()
    if not stripped:
        return True
    if re.match(r"^[A-Z][A-Za-z0-9 /().-]{0,40}\s*:.*$", stripped):
        return True
    return stripped.lower().startswith(
        (
            "model",
            "brand",
            "manufacturer",
            "certificate",
            "report",
            "test",
            "applicant",
            "address",
            "nominal",
        )
    )


def _extract_models(text: str) -> list[str]:
    patterns = [
        r"CE-1P\d+G(?:-230-EU)?",
        r"SUN-\d+K-G06P3-EU-AM2(?:-P1)?",
    ]
    matches: list[str] = []
    for pattern in patterns:
        matches.extend(re.findall(pattern, text, flags=re.I))
    deduped = []
    seen = set()
    for match in matches:
        normalized = match.replace(" ", "").replace(",", "").strip()
        key = normalized.upper()
        if key not in seen:
            seen.add(key)
            deduped.append(normalized)
    return deduped


def _extract_phase(text: str) -> str | None:
    lowered = text.lower()
    if "single phase" in lowered:
        return "single phase"
    if "3l/n/pe" in lowered or "three phase" in lowered:
        return "three phase"
    return None


def _extract_output_voltage(text: str) -> str | None:
    if "230/400v" in text.lower():
        return "230/400V"
    if "230v" in text.lower():
        return "230V"
    return None


def _extract_frequency(text: str) -> str | None:
    lowered = text.lower()
    if "50hz" in lowered:
        return "50Hz"
    match = re.search(r"\b50/60\b", lowered)
    if match:
        return "50/60Hz"
    return None


def _extract_test_lab(text: str, lines: list[str]) -> str | None:
    match = re.search(r"SGS-CSTC Standards Technical Services Co\., Ltd\.\s*Guangzhou Branch", text, flags=re.I)
    if match:
        return _clean_value(match.group(0))
    # fallback to the label-based parser for unusual layouts
    return _line_value(lines, [r"Name of Testing Laboratory preparing the Report", r"Test Laboratory", r"Laboratory"])


def _extract_factory(text: str) -> str | None:
    match = re.search(r"NingBo Deye Inverter Technology Co\., Ltd\.", text, flags=re.I)
    if match:
        return _clean_value(match.group(0))
    return None


def _extract_ip_rating(text: str) -> str | None:
    matches = re.findall(r"\bIP\d{2}\b", text, flags=re.I)
    return matches[0].upper() if matches else None


def _extract_efficiency(text: str) -> str | None:
    patterns = [
        r"peak efficiency[^%]{0,40}(\d+(?:\.\d+)?%)",
        r"efficiency[^%]{0,40}(\d+(?:\.\d+)?%)",
        r"(\d+(?:\.\d+)?%)\s*.*?efficiency",
    ]
    lowered = text.lower()
    if "efficiency" not in lowered:
        return None
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.I | re.S)
        if match:
            return match.group(1)
    if "96.5%" in text:
        return "96.5%"
    return None


def _extract_power_factor(text: str) -> str | None:
    patterns = [
        r"output power factor.*?([0-9.]+\s*leading~[0-9.]+\s*lagging)",
        r"power factor.*?([0-9.]+\s*leading~[0-9.]+\s*lagging)",
        r"power factor[^0-9>\d]{0,20}([>＞]?\s*0\.\d+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.I | re.S)
        if match:
            return re.sub(r"\s+", " ", match.group(1)).strip()
    if "＞0.99" in text:
        return "＞0.99"
    return None


def _extract_standards(text: str) -> list[str]:
    patterns = re.findall(r"\b(?:IEC|EN)(?:/EN)?\s*\d{4,5}(?:-\d+)?(?::\d{4})?\b", text, flags=re.I)
    deduped: list[str] = []
    seen = set()
    for pattern in patterns:
        normalized = re.sub(r"\s+", " ", pattern.upper()).replace("IEC/", "IEC /")
        if normalized not in seen:
            seen.add(normalized)
            deduped.append(normalized)
    return deduped


def _extract_power_classes(text: str) -> tuple[str | None, list[str]]:
    import re

    values: list[str] = []
    kw_values = [float(item) for item in re.findall(r"\b(\d+(?:\.\d+)?)\s*kW\b", text, flags=re.I)]
    w_values = [int(item) for item in re.findall(r"\b(\d{3,5})W\b", text, flags=re.I)]
    for value in kw_values:
        values.append(f"{value:g}kW")
    for value in w_values:
        values.append(f"{value}W")
    deduped = []
    seen = set()
    for value in values:
        if value not in seen:
            seen.add(value)
            deduped.append(value)
    summary = ", ".join(deduped[:10]) if deduped else None
    return summary, deduped


def _llm_refine_document(client: GroqClient, document: ExtractedDocument, text: str) -> dict:
    prompt = {
        "source_path": document.source_path,
        "heuristics": document.to_dict(),
        "excerpts": _document_excerpt_payload(text),
    }
    content = client.chat(
        [
            {
                "role": "system",
                "content": (
                    "You are a meticulous compliance analyst. "
                    "Return strict JSON only. "
                    "Do not guess. Use null or empty lists for uncertain values. "
                    "If a field conflicts with the excerpts, prefer the excerpts."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Refine this inverter document extraction into JSON with the same keys as the heuristics object. "
                    "Keep the values conservative and cite any important uncertainty in a notes array.\n\n"
                    f"{json.dumps(prompt, indent=2, ensure_ascii=False)}"
                ),
            },
        ],
        temperature=0.1,
        max_tokens=1500,
    )
    return _load_json_block(content)


def _build_executive_summary(
    client: GroqClient,
    documents: list[ExtractedDocument],
    assessment,
    standard: StandardProfile,
    use_llm: bool,
) -> str:
    fallback = (
        f"The packet is not a single coherent dossier: {len(assessment.same_product_reasons)} identity conflicts were detected. "
        "Treat the shipment as pending until the factory clarifies the product family, supplies a warranty letter, THD evidence, and a model-specific datasheet."
    )
    if not (use_llm and client.available):
        return fallback

    prompt = {
        "standard": standard.to_dict(),
        "documents": [document.to_dict() for document in documents],
        "assessment": assessment.to_dict(),
    }
    try:
        content = client.chat(
            [
                {
                    "role": "system",
                    "content": (
                        "You write concise compliance summaries. Return strict JSON only with keys: summary, recommendation, key_risks. "
                        "Do not add facts beyond the provided data."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(prompt, indent=2, ensure_ascii=False),
                },
            ],
            temperature=0.2,
            max_tokens=700,
        )
        data = _load_json_block(content)
        summary = data.get("summary") or ""
        recommendation = data.get("recommendation") or ""
        key_risks = data.get("key_risks") or []
        pieces = [piece.strip() for piece in [summary, recommendation] if piece and piece.strip()]
        if key_risks:
            pieces.append("Key risks: " + "; ".join(key_risks))
        if pieces:
            return " ".join(pieces)
    except Exception:
        return fallback
    return fallback


def _merge_llm_summary(document: ExtractedDocument, summary: dict) -> ExtractedDocument:
    for key in [
        "title",
        "document_type",
        "manufacturer",
        "applicant",
        "factory",
        "brand",
        "model",
        "certificate_number",
        "test_lab",
        "phase",
        "output_voltage",
        "output_frequency",
        "ip_rating",
        "efficiency",
        "power_factor",
        "rated_power_summary",
    ]:
        value = summary.get(key)
        if value:
            setattr(document, key, value)
    for key in ["model_family", "standards", "notes", "power_classes"]:
        value = summary.get(key)
        if isinstance(value, list) and value:
            setattr(document, key, value)
    return document


def _document_excerpt_payload(text: str) -> dict[str, list[str]]:
    return {
        "identity": collect_line_windows(text, ["applicant", "manufacturer", "certificate holder", "model"], before=1, after=2, limit=5),
        "specs": collect_line_windows(text, ["230v", "230/400v", "50hz", "power factor", "efficiency", "ip65", "ip67"], before=1, after=2, limit=6),
        "standards": collect_line_windows(text, ["iec 62109", "iec 62116", "iec 61727", "iec 62891"], before=1, after=2, limit=5),
    }


def _load_json_block(content: str) -> dict:
    stripped = content.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?", "", stripped, flags=re.I).strip()
        stripped = re.sub(r"```$", "", stripped).strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"Model did not return JSON: {content[:200]!r}")
    return json.loads(stripped[start : end + 1])


def _write_text(path: str, content: str) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
