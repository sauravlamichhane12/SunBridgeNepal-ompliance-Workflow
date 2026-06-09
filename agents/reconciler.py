from __future__ import annotations

import json

from schemas.product_schema import ProductFacts
from schemas.reconciliation_schema import ReconciliationRow
from sunbridge.groq_client import GroqClient


FIELDS = [
    "manufacturer",
    "brand",
    "document_type",
    "model_number",
    "phase",
    "output_voltage",
    "output_frequency",
    "ip_rating",
    "efficiency",
    "power_factor",
    "warranty_years",
    "certificate_number",
    "test_lab",
]


def reconcile_products(
    left: ProductFacts,
    right: ProductFacts,
    client: GroqClient | None = None,
) -> list[ReconciliationRow]:
    if client is not None and client.available:
        try:
            rows = _llm_reconcile_products(left, right, client)
            if rows:
                return rows
        except Exception:
            pass

    return _rule_based_reconcile_products(left, right)


def _rule_based_reconcile_products(left: ProductFacts, right: ProductFacts) -> list[ReconciliationRow]:
    rows: list[ReconciliationRow] = []
    for field_name in FIELDS:
        left_value = _display_value(getattr(left, field_name, None))
        right_value = _display_value(getattr(right, field_name, None))
        verdict, reason = _compare(left_value, right_value)
        rows.append(
            ReconciliationRow(
                field_name=field_name,
                left_value=left_value,
                right_value=right_value,
                verdict=verdict,
                reason=reason,
            )
        )

    rows.append(
        ReconciliationRow(
            field_name="model_family",
            left_value=", ".join(left.model_family) if left.model_family else None,
            right_value=", ".join(right.model_family) if right.model_family else None,
            verdict="match" if _model_overlap(left.model_family, right.model_family) else "mismatch",
            reason="Model family overlap detected." if _model_overlap(left.model_family, right.model_family) else "The model families do not overlap.",
        )
    )
    return rows


def _llm_reconcile_products(left: ProductFacts, right: ProductFacts, client: GroqClient) -> list[ReconciliationRow]:
    prompt = {
        "fields": FIELDS + ["model_family"],
        "left_product": left.model_dump(),
        "right_product": right.model_dump(),
        "instructions": [
            "Compare only the provided values.",
            "Use match when both values clearly agree.",
            "Use mismatch when values differ, are only present on one side, or the model families do not overlap.",
            "Use missing only when both sides omit the field.",
            "Keep the reason short and explicit.",
        ],
        "output_format": {
            "rows": [
                {
                    "field_name": "string",
                    "left_value": "string|null",
                    "right_value": "string|null",
                    "verdict": "match|mismatch|missing",
                    "reason": "string",
                }
            ]
        },
    }
    response = client.chat(
        [
            {
                "role": "system",
                "content": (
                    "You are a reconciliation agent for technical documents. "
                    "Return strict JSON with a single key named rows. "
                    "Do not invent values and keep the row order aligned with the input fields."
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
    rows_payload = payload.get("rows", [])
    rows: list[ReconciliationRow] = []
    for item in rows_payload:
        rows.append(ReconciliationRow.model_validate(item))
    return rows


def same_product(rows: list[ReconciliationRow]) -> tuple[bool, list[str]]:
    reasons = [row.reason for row in rows if row.verdict == "mismatch"]
    return len(reasons) == 0, reasons


def _display_value(value) -> str | None:
    if value in (None, "", [], {}):
        return None
    if isinstance(value, int):
        return str(value)
    return str(value)


def _compare(left: str | None, right: str | None) -> tuple[str, str]:
    if left is None and right is None:
        return "missing", "Neither document states this field."
    if left is None or right is None:
        return "mismatch", "Only one document states this field."
    if _normalize(left) == _normalize(right):
        return "match", "Both documents agree."
    return "mismatch", f"Different values: {left} vs {right}."


def _normalize(value: str) -> str:
    return (
        value.strip()
        .lower()
        .replace(" ", "")
        .replace("~", "")
        .replace("±", "")
        .replace(">", "")
        .replace("＞", "")
    )


def _model_overlap(left: list[str], right: list[str]) -> bool:
    if not left or not right:
        return False
    normalized_left = {_normalize(item) for item in left}
    normalized_right = {_normalize(item) for item in right}
    return bool(normalized_left & normalized_right)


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
