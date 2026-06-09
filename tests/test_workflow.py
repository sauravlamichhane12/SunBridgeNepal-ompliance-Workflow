from __future__ import annotations

import unittest

from graph import run_workflow


class WorkflowSmokeTest(unittest.TestCase):
    def test_offline_workflow_extracts_actual_pdfs(self) -> None:
        bundle = run_workflow(
            doc_a_path="docs/Manufacturer PDF 1 - DSS_GZES230100125901_combined-1.pdf",
            doc_b_path="docs/Manufacturer PDF 2 - 188_1115.pdf",
            standard_path="docs/nepal-photovoltaic-quality-assurance-2025-nepqa-2025.pdf",
            use_llm=False,
        )

        self.assertFalse(bundle.same_product)
        self.assertTrue(any("Different values" in reason for reason in bundle.same_product_reasons))
        self.assertEqual(bundle.documents[0].manufacturer, "Zhejiang CHISAGE New Energy Technology Co., Ltd")
        self.assertEqual(bundle.documents[0].ip_rating, "IP67")
        self.assertEqual(bundle.documents[1].manufacturer, "NingBo Deye Inverter Technology Co., Ltd.")
        self.assertEqual(bundle.documents[1].output_frequency, "50/60Hz")
        self.assertTrue(bundle.documents[1].power_factor.startswith("0.8"))
        self.assertIn("pending", bundle.report_markdown.lower())
        self.assertIn("Bundle Gaps", bundle.report_markdown)
        self.assertIn("documents", bundle.model_dump())


if __name__ == "__main__":
    unittest.main()
