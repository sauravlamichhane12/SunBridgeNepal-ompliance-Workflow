from __future__ import annotations

import subprocess
from pathlib import Path


def extract_pdf_text(path: str | Path) -> str:
    pdf_path = Path(path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    command = ["pdftotext", "-layout", str(pdf_path), "-"]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        error = result.stderr.strip() or "unknown pdftotext failure"
        raise RuntimeError(f"Failed to extract text from {pdf_path}: {error}")
    return result.stdout


def normalize_lines(text: str) -> list[str]:
    return [line.rstrip() for line in text.splitlines()]


def collect_line_windows(
    text: str,
    keywords: list[str],
    before: int = 2,
    after: int = 3,
    limit: int = 12,
) -> list[str]:
    lines = normalize_lines(text)
    lowered = [line.lower() for line in lines]
    windows: list[str] = []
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
            windows.append(snippet)
        if len(windows) >= limit:
            break

    if not windows:
        head = "\n".join(lines[: min(len(lines), 40)]).strip()
        if head:
            windows.append(head)

    return windows

