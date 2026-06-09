from __future__ import annotations

import json
import re
from typing import Any

from schemas.nepqa_schema import NepqaThresholds
from schemas.raw_schema import RawDocument
from sunbridge.groq_client import GroqClient


def parse_nepqa_thresholds(document: RawDocument, client: GroqClient | None = None) -> NepqaThresholds:
    heuristics = _heuristic_parse(document)
    if client is None or not client.available:
        return heuristics

    try:
        payload = _llm_parse(document, client)
        merged = _merge_thresholds(heuristics, payload)
        merged.metadata["llm_used"] = True
        return merged
    except Exception as exc:
        heuristics.metadata["llm_error"] = str(exc)
        return heuristics


def _llm_parse(document: RawDocument, client: GroqClient) -> dict[str, Any]:
    system = (
        "You extract compliance thresholds from policy documents. "
        "Return only a JSON object. Do not invent values. "
        "If a threshold is not explicit, use null and mention it in notes."
    )
    user = {
        "source_path": document.source_path,
        "excerpts": document.excerpts,
        "full_text": document.text[:26000],
        "required_keys": [
            "title",
            "rated_ac_output_voltage_single_phase",
            "rated_ac_output_voltage_three_phase",
            "output_frequency_hz",
            "efficiency_min_up_to_5kva",
            "efficiency_min_above_5kva",
            "euro_efficiency_min_up_to_5kva",
            "euro_efficiency_min_above_5kva",
            "thd_max_percent",
            "power_factor_min",
            "ip_min",
            "warranty_years_min",
            "required_docs",
            "clause_snippets",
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


def _heuristic_parse(document: RawDocument) -> NepqaThresholds:
    text = document.text
    snippets = {
        "voltage": _windows(text, ["rated AC output voltage", "Single Phase 230", "Three Phase 400"]),
        "frequency": _windows(text, ["output frequency", "50Hz"]),
        "efficiency": _windows(text, ["efficiency of inverter", "euro efficiency"]),
        "thd": _windows(text, ["total harmonic distortion", "THD"]),
        "power_factor": _windows(text, ["power factor greater than 0.99", "0.8 Leading"]),
        "ip_rating": _windows(text, ["IP65 protection"]),
        "warranty": _windows(text, ["warranty of the PV inverter"]),
        "datasheet": _windows(text, ["Catalogue and technical datasheet"]),
        "test_certificate": _windows(text, ["PV Inverter test certificates", "IEC 62116", "IEC 62109"]),
    }
    return NepqaThresholds(
        source_path=document.source_path,
        clause_snippets=snippets,
        metadata={"text_source": document.text_source},
    )


def _merge_thresholds(base: NepqaThresholds, payload: dict[str, Any]) -> NepqaThresholds:
    merged = NepqaThresholds.model_validate(base.model_dump())
    for key, value in payload.items():
        if value in (None, "", [], {}):
            continue
        if hasattr(merged, key):
            setattr(merged, key, value)
    return merged


def _windows(text: str, keywords: list[str], before: int = 1, after: int = 2, limit: int = 4) -> list[str]:
    lines = [line.rstrip() for line in text.splitlines()]
    lowered = [line.lower() for line in lines]
    collected: list[str] = []
    seen: set[tuple[int, int]] = set()
    for index, line in enumerate(lowered):
        if not any(keyword.lower() in line for keyword in keywords):
            continue
        start = max(0, index - before)
        end = min(len(lines), index + after + 1)
        key = (start, end)
        if key in seen:
            continue
        seen.add(key)
        snippet = "\n".join(lines[start:end]).strip()
        if snippet:
            collected.append(snippet)
        if len(collected) >= limit:
            break
    return collected


def _load_json(content: str) -> dict[str, Any]:
    stripped = content.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?", "", stripped, flags=re.I).strip()
        stripped = re.sub(r"```$", "", stripped).strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("Model response did not contain JSON.")
    return json.loads(stripped[start : end + 1])

