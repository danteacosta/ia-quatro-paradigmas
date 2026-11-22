from pathlib import Path
import unittest

from ia_quatro_paradigmas.dataset import load_evaluation_truth, load_protocol, load_runtime_cases
from ia_quatro_paradigmas.domain import Decision


REPO_ROOT = Path(__file__).resolve().parents[1]


class TestDomainProtocolAndDataset(unittest.TestCase):
    def test_protocol_loads_with_version_and_synthetic_disclosure(self) -> None:
        protocol = load_protocol(REPO_ROOT / "protocols" / "incident_triage_protocol_v1.json")
        self.assertEqual(protocol.protocol_id, "PROTO-IT-TRIAGE")
        self.assertEqual(protocol.version, "1.0.0")
        self.assertTrue(protocol.is_synthetic)
        self.assertGreaterEqual(len(protocol.sections), 8)
        self.assertIn("SEC-1.1", protocol.section_ids())
        self.assertIn("SEC-4.1", protocol.section_ids())

    def test_runtime_cases_strip_ground_truth_and_cover_required_categories(self) -> None:
        cases = load_runtime_cases(REPO_ROOT / "data" / "cases.json")
        truth = load_evaluation_truth(REPO_ROOT / "data" / "cases.json")

        self.assertGreaterEqual(len(cases), 10)
        self.assertEqual(len(cases), len(truth))

        for case in cases:
            self.assertFalse(hasattr(case, "expected_decision"))
            self.assertFalse(hasattr(case, "evaluation"))
            self.assertIn(case.case_id, truth)
            self.assertIsInstance(truth[case.case_id].expected_decision, Decision)

        difficulties = {item.difficulty for item in truth.values()}
        self.assertTrue({"facil", "dados_faltantes", "ambiguo"}.issubset(difficulties))

    def test_ground_truth_protocol_sections_exist_in_protocol(self) -> None:
        protocol = load_protocol(REPO_ROOT / "protocols" / "incident_triage_protocol_v1.json")
        truth = load_evaluation_truth(REPO_ROOT / "data" / "cases.json")
        valid_ids = protocol.section_ids()

        for case_id, item in truth.items():
            self.assertTrue(item.protocol_sections, f"{case_id} sem secoes de protocolo")
            for sec_id in item.protocol_sections:
                self.assertIn(sec_id, valid_ids, f"{case_id} cita secao invalida {sec_id}")


if __name__ == "__main__":
    unittest.main()
