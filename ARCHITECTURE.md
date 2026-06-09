# Architecture

This project uses a five-layer document workflow for the Nepal inverter compliance task.

## Layer 1: Extraction

The workflow reads the two manufacturer PDFs and the NEPQA rulebook in parallel.
Each PDF is converted into raw text and a small set of excerpts that are useful for later reasoning.
The reader prefers `pdfplumber` or `pypdf` when available and falls back to `pdftotext` in this workspace.

## Layer 2: Structuring

Raw text is converted into structured records:

- `ProductFacts` for each manufacturer PDF
- `NepqaThresholds` for the rulebook

The structured objects are validated by dataclass-based schemas with a Pydantic-style interface.
When Groq is available, the extractor can refine the heuristic result with JSON-mode LLM output.

## Layer 3: Reconciliation

The reconciler compares the two product records field by field.
Each field is marked as:

- `match`
- `mismatch`
- `missing`

This is where the workflow exposes differences such as:

- manufacturer mismatch
- single-phase vs three-phase
- IP67 vs IP65
- different certificate numbers

## Layer 4: Compliance

The compliance layer checks each product against the NEPQA thresholds.
Each check returns one of four statuses:

- `Pass`
- `Fail`
- `Unclear`
- `Pending`

This keeps the output honest when a value exists but is not strong enough for a clear pass/fail decision.

## Layer 5: Report Writing

The report writer produces a Markdown summary and a JSON bundle for review.
It uses the reconciled data and compliance findings to write a conservative draft for the Nepal import agent.

## Orchestration

The graph is implemented in `graph.py` and executed from `main.py`.
It behaves like a small LangGraph-style pipeline even in this environment, where the full LangGraph package is not installed.
The workflow remains compatible with Groq so the same structure can run with live LLM support when credentials are provided.

