from __future__ import annotations

from dataclasses import field
from typing import Any

from .base import BaseSchema


from dataclasses import dataclass


@dataclass
class RawDocument(BaseSchema):
    source_path: str
    category: str = "document"
    title: str = ""
    text: str = ""
    text_source: str = "pdftotext"
    page_count: int | None = None
    text_density: float | None = None
    scanned_hint: bool = False
    excerpts: dict[str, list[str]] = field(default_factory=dict)  # type: ignore[assignment]
    notes: list[str] = field(default_factory=list)  # type: ignore[assignment]
    metadata: dict[str, Any] = field(default_factory=dict)  # type: ignore[assignment]
