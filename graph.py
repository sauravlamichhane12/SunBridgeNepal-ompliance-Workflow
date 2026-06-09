from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Iterable

from agents.compliance import bundle_findings, evaluate_compliance
from agents.field_extractor import extract_product_facts
from agents.pdf_reader import read_pdf_document, read_standard_document
from agents.reconciler import reconcile_products, same_product
from agents.report_writer import build_report
from agents.rules_loader import parse_nepqa_thresholds
from schemas.bundle_schema import WorkflowBundle
from sunbridge.groq_client import GroqClient
from state import WorkflowState


class WorkflowGraph:
    def __init__(self, use_llm: bool = True, model: str | None = None):
        self.use_llm = use_llm
        self.client = GroqClient(model=model)

    def invoke(self, state: WorkflowState) -> WorkflowState:
        self._layer1_extract(state)
        self._layer2_structure(state)
        self._layer3_reconcile(state)
        self._layer4_compliance(state)
        self._layer5_report(state)
        return state

    def run(self, document_paths: list[str], standard_path: str) -> WorkflowBundle:
        state = WorkflowState(document_paths=document_paths, standard_path=standard_path)
        state = self.invoke(state)
        return state.to_bundle()

    def _layer1_extract(self, state: WorkflowState) -> None:
        paths = list(state.document_paths) + [state.standard_path]
        with ThreadPoolExecutor(max_workers=len(paths)) as executor:
            futures = {
                executor.submit(read_pdf_document, path): path for path in state.document_paths
            }
            futures[executor.submit(read_standard_document, state.standard_path)] = state.standard_path
            for future, path in futures.items():
                raw = future.result()
                if path == state.standard_path:
                    state.raw_standard = raw
                else:
                    state.raw_documents[path] = raw

    def _layer2_structure(self, state: WorkflowState) -> None:
        if state.raw_standard is None:
            raise RuntimeError("Standard PDF was not loaded.")
        with ThreadPoolExecutor(max_workers=3) as executor:
            doc_futures = {
                executor.submit(extract_product_facts, raw, self.client if self.use_llm else None): path
                for path, raw in state.raw_documents.items()
            }
            thresholds_future = executor.submit(parse_nepqa_thresholds, state.raw_standard, self.client if self.use_llm else None)
            for future, path in doc_futures.items():
                state.product_facts[path] = future.result()
            state.thresholds = thresholds_future.result()

    def _layer3_reconcile(self, state: WorkflowState) -> None:
        if len(state.product_facts) != 2:
            raise RuntimeError("The workflow expects exactly two manufacturer PDFs.")
        ordered = [state.product_facts[path] for path in state.document_paths]
        state.reconciliation = reconcile_products(ordered[0], ordered[1], self.client if self.use_llm else None)
        state.same_product, state.same_product_reasons = same_product(state.reconciliation)

    def _layer4_compliance(self, state: WorkflowState) -> None:
        if state.thresholds is None:
            raise RuntimeError("NEPQA thresholds were not loaded.")
        state.compliance = []
        for document in [state.product_facts[path] for path in state.document_paths]:
            state.compliance.extend(evaluate_compliance(document, state.thresholds, self.client if self.use_llm else None))
        state.compliance.extend(bundle_findings(state.reconciliation, state.thresholds))
        state.bundle_gaps = [
            "No warranty letter is included.",
            "No THD measurement is included.",
            "No factory catalogue/datasheet packet is included.",
        ]
        if not state.same_product:
            state.bundle_gaps.append("The bundle does not establish that both PDFs describe the same product variant.")

    def _layer5_report(self, state: WorkflowState) -> None:
        bundle = state.to_bundle()
        state.executive_summary = bundle.executive_summary or ""
        state.report_markdown = build_report(bundle, self.client if self.use_llm else None)
        state.report_json = bundle.model_dump()
        state.executive_summary = _extract_summary_from_markdown(state.report_markdown)


def build_workflow(use_llm: bool = True, model: str | None = None) -> WorkflowGraph:
    return WorkflowGraph(use_llm=use_llm, model=model)


def run_workflow(
    doc_a_path: str,
    doc_b_path: str,
    standard_path: str,
    output_json: str | None = None,
    output_md: str | None = None,
    use_llm: bool = True,
    model: str | None = None,
) -> WorkflowBundle:
    graph = build_workflow(use_llm=use_llm, model=model)
    bundle = graph.run([doc_a_path, doc_b_path], standard_path)
    if output_json:
        _write_text(output_json, json.dumps(bundle.model_dump(), indent=2, ensure_ascii=False))
    if output_md:
        _write_text(output_md, bundle.report_markdown)
    return bundle


def _extract_summary_from_markdown(markdown: str) -> str:
    lines = markdown.splitlines()
    collecting = False
    chunks: list[str] = []
    for line in lines:
        if line.startswith("## Executive Summary"):
            collecting = True
            continue
        if collecting and line.startswith("## "):
            break
        if collecting and line.strip():
            chunks.append(line.strip())
    return " ".join(chunks).strip()


def _write_text(path: str, content: str) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
