# SunBridge Nepal Compliance Workflow

This repository is a document-compliance workflow for the Cantordust Analytics assessment.

It focuses on **Task 1 (China → Nepal)** and turns three PDFs into a structured compliance bundle:

- `docs/Manufacturer PDF 1 - DSS_GZES230100125901_combined-1.pdf`
- `docs/Manufacturer PDF 2 - 188_1115.pdf`
- `docs/nepal-photovoltaic-quality-assurance-2025-nepqa-2025.pdf`

The goal is not to guess. The goal is to read the PDFs carefully, surface mismatches, and mark missing evidence as pending or unclear.

## What it does

1. Extracts text from each PDF.
2. Structures each manufacturer document into a machine-readable product record.
3. Parses NEPQA-2025 into threshold data.
4. Reconciles the two product records field by field.
5. Checks each record against NEPQA thresholds.
6. Writes a Markdown report plus a JSON bundle for review.

## Layered Design

The code is organized around five layers:

| Layer | Purpose | Main module |
| --- | --- | --- |
| 1 | Read PDFs in parallel | `agents/pdf_reader.py` |
| 2 | Structure product facts and NEPQA thresholds | `agents/field_extractor.py`, `agents/rules_loader.py` |
| 3 | Reconcile the two manufacturer PDFs | `agents/reconciler.py` |
| 4 | Check compliance against NEPQA | `agents/compliance.py` |
| 5 | Write the human-readable report | `agents/report_writer.py` |

The workflow is orchestrated from `graph.py`, with shared state in `state.py` and the CLI in `main.py`.

## Tech Stack

The intended stack is:

- Groq for LLM reasoning
- `openai/gpt-oss-20b` as the default agent-capable free-tier model
- `pdfplumber` and `pypdf` when available
- `pdftotext` / `pdfinfo` as the fallback extraction path in this workspace
- Dataclass-based schemas with Pydantic-compatible methods

The repository also includes `requirements.txt` so the full stack can be installed in a normal environment.

## Groq Setup

Create environment variables only. Do not hard-code secrets in the repo. The app will load a local `.env` file automatically if present.

```bash
export GROQ_API_KEY="your_key_here"
export GROQ_MODEL="openai/gpt-oss-20b"
export GROQ_SERVICE_TIER="auto"
```

You can also place the same values in a local `.env` file at the repository root.
This repo is configured to use `openai/gpt-oss-20b` by default.

The model choice is the Groq free-tier agent-capable option used in this submission.

## Install

The code can run in this assessment environment with the built-in fallback path, but for a normal local setup install the listed dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

You also need `pdftotext` and `pdfinfo` available on the system path. On Debian/Ubuntu this usually comes from `poppler-utils`.

## Run

Offline mode, no Groq calls:

```bash
python3 main.py --no-llm
```

Compatibility entrypoint:

```bash
python3 -m sunbridge --no-llm
```

Live Groq mode:

```bash
python3 main.py
```

Optional overrides:

```bash
python3 main.py \
  --doc-a "docs/Manufacturer PDF 1 - DSS_GZES230100125901_combined-1.pdf" \
  --doc-b "docs/Manufacturer PDF 2 - 188_1115.pdf" \
  --standard docs/nepal-photovoltaic-quality-assurance-2025-nepqa-2025.pdf \
  --output-json outputs/sunbridge-nepal-compliance.json \
  --output-md outputs/sunbridge-nepal-compliance.md \
  --model openai/gpt-oss-20b
```

## Output

The workflow writes:

- `outputs/sunbridge-nepal-compliance.json`
- `outputs/sunbridge-nepal-compliance.md`

The JSON bundle contains:

- extracted product facts for both PDFs
- parsed NEPQA thresholds
- reconciliation rows
- compliance findings
- overall product-consistency verdict
- bundle-level gaps and summary text

The Markdown report is the human-facing version for the Nepal import agent.

## Status Categories

The workflow uses explicit status labels:

- `match` / `mismatch` / `missing` for reconciliation
- `Pass` / `Fail` / `Unclear` / `Pending` for compliance

That keeps uncertainty visible instead of hiding it inside a single yes/no answer.

## Repository Layout

```text
.
├── agents/
├── schemas/
├── graph.py
├── state.py
├── main.py
├── requirements.txt
├── sunbridge/
└── tests/
```

- `agents/` holds the five layer-specific workers.
- `schemas/` holds the structured output models.
- `graph.py` wires the workflow together.
- `state.py` defines the shared workflow state.
- `main.py` is the CLI entrypoint.
- `sunbridge/` remains as a compatibility wrapper for `python3 -m sunbridge`.

## Tests

Run the test suite with:

```bash
python3 -m unittest discover -s tests -v
```

The tests cover:

- compliance threshold behavior
- the end-to-end offline workflow
- mismatch detection between the two PDFs

## Version Control Rules

- Conventional commits are used for the assessment history.
- Raw PDFs are kept out of git.
- Generated outputs are ignored.
- Secrets stay in environment variables only.

## Notes

- The two manufacturer PDFs are not the same product dossier. The workflow flags that explicitly.
- If a field is present in only one PDF, the reconciler marks it as a mismatch rather than silently filling the gap.
- If a requirement is not evidenced in the documents, the compliance layer marks it as pending or unclear instead of inventing a pass.
