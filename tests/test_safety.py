import unittest
from pathlib import Path

from funding_arb_monitor.safety import scan_for_forbidden_terms


class SafetyTest(unittest.TestCase):
    def test_project_has_no_trade_execution_calls(self):
        root = Path(__file__).resolve().parent.parent
        findings = scan_for_forbidden_terms(root)
        self.assertEqual(findings, [])


if __name__ == "__main__":
    unittest.main()
