from __future__ import annotations

import argparse

from graph import run_workflow


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SunBridge Nepal compliance workflow")
    parser.add_argument(
        "--doc-a",
        default="docs/Manufacturer PDF 1 - DSS_GZES230100125901_combined-1.pdf",
        help="Path to Manufacturer PDF 1",
    )
    parser.add_argument(
        "--doc-b",
        default="docs/Manufacturer PDF 2 - 188_1115.pdf",
        help="Path to Manufacturer PDF 2",
    )
    parser.add_argument("--standard", default="docs/nepal-photovoltaic-quality-assurance-2025-nepqa-2025.pdf", help="Path to the NEPQA 2025 PDF")
    parser.add_argument("--output-json", default="outputs/sunbridge-nepal-compliance.json", help="JSON output path")
    parser.add_argument("--output-md", default="outputs/sunbridge-nepal-compliance.md", help="Markdown output path")
    parser.add_argument("--model", default=None, help="Groq model override")
    parser.add_argument("--no-llm", action="store_true", help="Skip Groq calls and use deterministic extraction only")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    bundle = run_workflow(
        doc_a_path=args.doc_a,
        doc_b_path=args.doc_b,
        standard_path=args.standard,
        output_json=args.output_json,
        output_md=args.output_md,
        use_llm=not args.no_llm,
        model=args.model,
    )

    print(f"Wrote {args.output_json}")
    print(f"Wrote {args.output_md}")
    print("Same product:", bundle.same_product)
    for reason in bundle.same_product_reasons:
        print("-", reason)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
