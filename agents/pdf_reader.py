from __future__ import annotations

import importlib.util
import subprocess
import shutil
from pathlib import Path

from schemas.raw_schema import RawDocument
from sunbridge.pdf_utils import collect_line_windows, normalize_lines


def read_pdf_document(path: str, category: str = "manufacturer_pdf") -> RawDocument:
    pdf_path = Path(path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    text, text_source = _extract_text(pdf_path)
    page_count = _pdf_page_count(pdf_path)
    lines = normalize_lines(text)
    text_density = round(len(text.strip()) / max(1, page_count or 1), 2)
    scanned_hint = len(text.strip()) < 500
    notes = []
    if scanned_hint:
        notes.append("Low text density. This PDF may contain scanned pages.")

    excerpts = {
        "identity": collect_line_windows(text, ["manufacturer", "applicant", "certificate holder", "model"], before=1, after=2, limit=8),
        "specs": collect_line_windows(text, ["230v", "230/400v", "50hz", "power factor", "ip65", "ip67", "efficiency"], before=1, after=2, limit=10),
        "standards": collect_line_windows(text, ["iec 62109", "iec 62116", "iec 61727", "iec 62891"], before=1, after=2, limit=8),
    }
    title = next((line.strip() for line in lines[:20] if line.strip()), pdf_path.name)

    return RawDocument(
        source_path=str(pdf_path),
        category=category,
        title=title,
        text=text,
        text_source=text_source,
        page_count=page_count,
        text_density=text_density,
        scanned_hint=scanned_hint,
        excerpts=excerpts,
        notes=notes,
        metadata={"line_count": len(lines)},
    )


def read_standard_document(path: str) -> RawDocument:
    return read_pdf_document(path, category="standard")


def _extract_text(path: Path) -> tuple[str, str]:
    for extractor in (_extract_with_pdfplumber, _extract_with_pypdf, _extract_with_pdftotext):
        text = extractor(path)
        if text and text.strip():
            return text, extractor.__name__.removeprefix("_extract_with_")
    return "", "empty"


def _extract_with_pdfplumber(path: Path) -> str:
    if importlib.util.find_spec("pdfplumber") is None:
        return ""
    import pdfplumber  # type: ignore

    chunks: list[str] = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            chunks.append(page.extract_text() or "")
    return "\n".join(chunks)


def _extract_with_pypdf(path: Path) -> str:
    if importlib.util.find_spec("pypdf") is None:
        return ""
    from pypdf import PdfReader  # type: ignore

    reader = PdfReader(str(path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _extract_with_pdftotext(path: Path) -> str:
    if shutil.which("pdftotext") is None:
        return ""
    result = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=False)
    return result.stdout if result.returncode == 0 else ""


def _pdf_page_count(path: Path) -> int | None:
    if shutil.which("pdfinfo") is None:
        return None
    result = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return None
    for line in result.stdout.splitlines():
        if line.startswith("Pages:"):
            try:
                return int(line.split(":", 1)[1].strip())
            except ValueError:
                return None
    return None
