from __future__ import annotations

import json
import re
from dataclasses import asdict
from typing import Any

from schemas.product_schema import ProductFacts
from schemas.raw_schema import RawDocument
from sunbridge.groq_client import GroqClient, GroqError


def extract_product_facts(document: RawDocument, client: GroqClient | None = None) -> ProductFacts:
    heuristics = _heuristic_extract(document)
    if client is None or not client.available:
        return heuristics

    try:
        llm_payload = _llm_extract_product_facts(document, client)
        merged = _merge_product_facts(heuristics, llm_payload)
        merged.metadata["llm_used"] = True
        return merged
    except Exception as exc:
        heuristics.metadata["llm_error"] = str(exc)
        return heuristics


def _llm_extract_product_facts(document: RawDocument, client: GroqClient) -> dict[str, Any]:
    system = (
        "You extract strict JSON from inverter compliance documents. "
        "Return only a JSON object. Do not invent values. "
        "If a value is missing or ambiguous, use null and explain in notes."
    )
    user = {
        "source_path": document.source_path,
        "title": document.title,
        "category": document.category,
        "excerpts": document.excerpts,
        "full_text": document.text[:22000],
        "required_keys": [
            "title",
            "document_type",
            "manufacturer",
            "applicant",
            "factory",
            "brand",
            "model_number",
            "model_family",
            "certificate_number",
            "test_lab",
            "standards",
            "phase",
            "output_voltage",
            "output_frequency",
            "ip_rating",
            "efficiency",
            "power_factor",
            "warranty_years",
            "rated_power_summary",
            "power_classes",
            "notes",
        ],
    }
    content = client.chat(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(user, indent=2, ensure_ascii=False)},
        ],
        temperature=0.0,
        max_tokens=1800,
        response_format={"type": "json_object"},
        service_tier="auto",
    )
    return _load_json(content)


def _heuristic_extract(document: RawDocument) -> ProductFacts:
    text = document.text
    lines = [line.rstrip() for line in text.splitlines()]
    lowered = text.lower()
    document_type = "certificate_of_conformity" if "certificate of conformity" in lowered else "test_report" if "test report" in lowered else "technical_document"
    manufacturer = _line_value(lines, [r"Applicant.?s name", r"Certificate Holder", r"Manufacturer"])
    applicant = _line_value(lines, [r"Applicant.?s name"])
    factory = _extract_factory(text)
    brand = _extract_brand(lines)
    certificate_number = _line_value(lines, [r"Report Number", r"Certificate Number"])
    test_lab = _extract_test_lab(text, lines)
    model_family = _extract_models(text)
    model_number = model_family[0] if model_family else None
    phase = _extract_phase(lowered)
    output_voltage = _extract_output_voltage(lowered)
    output_frequency = _extract_frequency(lowered)
    ip_rating = _extract_ip_rating(text)
    efficiency = _extract_efficiency(text)
    power_factor = _extract_power_factor(text)
    warranty_years = _extract_warranty_years(lowered)
    standards = _extract_standards(text)
    rated_power_summary, power_classes = _extract_power_classes(text)
    notes = []
    if document.scanned_hint:
        notes.append("Text density suggests a scanned or image-heavy PDF.")
    if len(model_family) > 1:
        notes.append("Multi-model family document.")
    if document_type == "certificate_of_conformity":
        notes.append("Certificate of conformity.")
    if document_type == "test_report":
        notes.append("Test report.")

    return ProductFacts(
        source_path=document.source_path,
        title=document.title,
        document_type=document_type,
        manufacturer=manufacturer,
        applicant=applicant,
        factory=factory,
        brand=brand,
        model_number=model_number,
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
        warranty_years=warranty_years,
        rated_power_summary=rated_power_summary,
        power_classes=power_classes,
        notes=notes,
        evidence={
            "identity": document.excerpts.get("identity", []),
            "specs": document.excerpts.get("specs", []),
            "standards": document.excerpts.get("standards", []),
        },
        metadata={
            "text_source": document.text_source,
            "text_density": document.text_density,
            "line_count": document.metadata.get("line_count"),
        },
    )


def _merge_product_facts(base: ProductFacts, payload: dict[str, Any]) -> ProductFacts:
    merged = ProductFacts.model_validate(base.model_dump())
    for key, value in payload.items():
        if value in (None, "", [], {}):
            continue
        if hasattr(merged, key):
            setattr(merged, key, value)
    return merged


def _line_value(lines: list[str], label_patterns: list[str]) -> str | None:
    compiled = [re.compile(pattern, re.I) for pattern in label_patterns]
    for index, line in enumerate(lines):
        if not any(pattern.search(line) for pattern in compiled):
            continue
        if ":" in line:
            tail = line.split(":", 1)[1].strip()
            if tail and not _looks_like_label(tail):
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
    if re.match(r"^[A-Z][A-Za-z0-9 /().-]{0,60}\s*:.*$", stripped):
        return True
    return stripped.lower().startswith(("model", "brand", "manufacturer", "certificate", "report", "test", "applicant", "address", "nominal"))


def _extract_models(text: str) -> list[str]:
    patterns = [
        r"CE-1P\d+G(?:-230-EU)?",
        r"SUN-\d+K-G06P3-EU-AM2(?:-P1)?",
    ]
    matches: list[str] = []
    for pattern in patterns:
        matches.extend(re.findall(pattern, text, flags=re.I))
    deduped: list[str] = []
    seen: set[str] = set()
    for match in matches:
        normalized = match.replace(" ", "").replace(",", "").strip()
        key = normalized.upper()
        if key not in seen:
            seen.add(key)
            deduped.append(normalized)
    return deduped


def _extract_phase(text: str) -> str | None:
    if "single phase" in text:
        return "single phase"
    if "3l/n/pe" in text or "three phase" in text:
        return "three phase"
    return None


def _extract_output_voltage(text: str) -> str | None:
    if "230/400v" in text:
        return "230/400V"
    if "230v" in text:
        return "230V"
    return None


def _extract_frequency(text: str) -> str | None:
    if "50hz" in text:
        return "50Hz"
    if "50/60" in text:
        return "50/60Hz"
    return None


def _extract_test_lab(text: str, lines: list[str]) -> str | None:
    match = re.search(r"SGS-CSTC Standards Technical Services Co\., Ltd\.\s*Guangzhou Branch", text, flags=re.I)
    if match:
        return _clean_value(match.group(0))
    return _line_value(lines, [r"Name of Testing Laboratory preparing the Report", r"Test Laboratory", r"Laboratory"])


def _extract_factory(text: str) -> str | None:
    match = re.search(r"NingBo Deye Inverter Technology Co\., Ltd\.", text, flags=re.I)
    if match:
        return _clean_value(match.group(0))
    return None


def _extract_brand(lines: list[str]) -> str | None:
    for index, line in enumerate(lines):
        if "brand/trademark" in line.lower():
            if ":" in line:
                value = line.split(":", 1)[1].strip()
                if value:
                    return _clean_value(value)
            for offset in range(1, 3):
                if index + offset < len(lines):
                    value = lines[index + offset].strip()
                    if value:
                        return _clean_value(value)
    return None


def _extract_ip_rating(text: str) -> str | None:
    matches = re.findall(r"\bIP\d{2}\b", text, flags=re.I)
    if not matches:
        return None
    # prefer the most specific rating that appears in the document
    ordered = sorted(set(match.upper() for match in matches), key=lambda item: int(item[2:]))
    return ordered[-1]


def _extract_efficiency(text: str) -> str | None:
    if "efficiency" not in text.lower():
        return None
    patterns = [
        r"peak efficiency[^%]{0,40}(\d+(?:\.\d+)?%)",
        r"efficiency[^%]{0,40}(\d+(?:\.\d+)?%)",
        r"(\d+(?:\.\d+)?%)\s*.*?efficiency",
    ]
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


def _extract_warranty_years(text: str) -> int | None:
    match = re.search(r"warranty[^0-9]{0,20}(\d+)\s*years?", text, flags=re.I)
    if match:
        return int(match.group(1))
    if "5 years" in text and "warranty" in text:
        return 5
    return None


def _extract_standards(text: str) -> list[str]:
    patterns = re.findall(r"\b(?:IEC|EN)(?:/EN)?\s*\d{4,5}(?:-\d+)?(?::\d{4})?\b", text, flags=re.I)
    deduped: list[str] = []
    seen: set[str] = set()
    for pattern in patterns:
        normalized = re.sub(r"\s+", " ", pattern.upper()).replace("IEC/", "IEC /")
        if normalized not in seen:
            seen.add(normalized)
            deduped.append(normalized)
    return deduped


def _extract_power_classes(text: str) -> tuple[str | None, list[str]]:
    values: list[str] = []
    kw_values = [float(item) for item in re.findall(r"\b(\d+(?:\.\d+)?)\s*kW\b", text, flags=re.I)]
    w_values = [int(item) for item in re.findall(r"\b(\d{3,5})W\b", text, flags=re.I)]
    for value in kw_values:
        values.append(f"{value:g}kW")
    for value in w_values:
        values.append(f"{value}W")
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value not in seen:
            seen.add(value)
            deduped.append(value)
    summary = ", ".join(deduped[:12]) if deduped else None
    return summary, deduped


def _load_json(content: str) -> dict[str, Any]:
    stripped = content.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?", "", stripped, flags=re.I).strip()
        stripped = re.sub(r"```$", "", stripped).strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1:
        raise GroqError("Model response did not contain JSON.")
    return json.loads(stripped[start : end + 1])

