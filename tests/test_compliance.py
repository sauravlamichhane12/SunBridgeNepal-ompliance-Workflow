from __future__ import annotations

import unittest

from agents.compliance import evaluate_compliance
from schemas.nepqa_schema import NepqaThresholds
from schemas.product_schema import ProductFacts


class ComplianceChecksTest(unittest.TestCase):
    def test_single_phase_document_passes_basic_checks(self) -> None:
        thresholds = NepqaThresholds(source_path="standard.pdf")
        product = ProductFacts(
            source_path="sample.pdf",
            phase="single phase",
            output_voltage="230V",
            output_frequency="50Hz",
            ip_rating="IP67",
            power_factor="＞0.99",
            warranty_years=5,
        )
        findings = {finding.requirement_id: finding for finding in evaluate_compliance(product, thresholds)}
        self.assertEqual(findings["voltage_frequency"].status, "Pass")
        self.assertEqual(findings["power_factor"].status, "Pass")
        self.assertEqual(findings["ip_rating"].status, "Pass")
        self.assertEqual(findings["warranty"].status, "Pass")

    def test_three_phase_document_fails_power_factor_target(self) -> None:
        thresholds = NepqaThresholds(source_path="standard.pdf")
        product = ProductFacts(
            source_path="sample.pdf",
            phase="three phase",
            output_voltage="230/400V",
            output_frequency="50/60Hz",
            ip_rating="IP65",
            power_factor="0.8 leading~0.8 lagging",
        )
        findings = {finding.requirement_id: finding for finding in evaluate_compliance(product, thresholds)}
        self.assertEqual(findings["voltage_frequency"].status, "Pass")
        self.assertEqual(findings["power_factor"].status, "Fail")


if __name__ == "__main__":
    unittest.main()

