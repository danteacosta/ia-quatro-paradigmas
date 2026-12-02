from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from ia_quatro_paradigmas.coordinator import ConflictCoordinator
from ia_quatro_paradigmas.dataset import load_protocol
from ia_quatro_paradigmas.domain import CoordinationResult, Decision, IncidentCase
from ia_quatro_paradigmas.experiments import build_all_agents
from ia_quatro_paradigmas.llm.provider import FixtureLLMProvider

REPO_ROOT = Path(__file__).resolve().parents[1]
SECURITY_PREMISES = ("security_breach_suspected", "data_exfiltration_signal")


class TestCoordinatorSecurityDispute(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.protocol = load_protocol(REPO_ROOT / "protocols/incident_triage_protocol_v2.json")

    def triage_security(
        self,
        extraction: dict[str, Any],
        *,
        include_neurosymbolic: bool = True,
    ) -> CoordinationResult:
        quote = "Equipe A confirma o sinal; Equipe B contesta o sinal."
        case = IncidentCase(
            case_id="SECURITY-DISPUTE",
            title="Seguranca estruturada e relato conflitante",
            narrative=quote,
            known_facts={
                "core_service_down": False,
                "affected_user_ratio": "low",
                "error_rate_high": False,
                "latency_degraded": False,
                "security_breach_suspected": True,
                "data_exfiltration_signal": True,
                "workaround_available": True,
                "recent_deploy": False,
            },
            unknown_facts=(),
        )
        entry = {"quote": quote, "confidence": 0.9, **extraction}
        fixture = {
            "fixture_id": "coordinator-security-dispute",
            "simulated_model_label": "fixture-security-dispute",
            "triage_responses": {
                case.case_id: {
                    "decision": Decision.ABSTER_COLETAR_DADOS.value,
                    "confidence": 0.9,
                    "cited_sections": ["SEC-4.2"],
                    "rationale": "O relato requer esclarecimento.",
                    "uncertainty_notes": [],
                }
            },
            "extraction_responses": {
                case.case_id: {"extracted_facts": [entry], "uncertainty_notes": []}
            },
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.json"
            path.write_text(json.dumps(fixture), encoding="utf-8")
            agents = build_all_agents(FixtureLLMProvider(path))
            if not include_neurosymbolic:
                agents = [a for a in agents if a.agent_id != "neurosymbolic_agent"]
            return ConflictCoordinator(agents).triage(case, self.protocol)

    def test_given_contested_security_premise_when_coordinating_then_requests_clarification(
        self,
    ) -> None:
        for fact in SECURITY_PREMISES:
            with self.subTest(fact=fact):
                result = self.triage_security(
                    {"fact": fact, "status": "contested", "value": None}
                )
                self.assertEqual(result.final_decision, Decision.ABSTER_COLETAR_DADOS)
                self.assertTrue(result.has_action_conflict)

    def test_given_opposing_security_assertion_when_coordinating_then_preserves_contradiction(
        self,
    ) -> None:
        for fact in SECURITY_PREMISES:
            with self.subTest(fact=fact):
                result = self.triage_security(
                    {"fact": fact, "status": "asserted", "value": False}
                )
                self.assertEqual(result.final_decision, Decision.ABSTER_COLETAR_DADOS)

    def test_given_unrelated_dispute_when_security_is_confirmed_then_escalates(self) -> None:
        for status, value in (("contested", None), ("asserted", True)):
            with self.subTest(status=status):
                result = self.triage_security(
                    {"fact": "recent_deploy", "status": status, "value": value}
                )
                self.assertEqual(result.final_decision, Decision.SEV1_CRITICO)
                if status == "asserted":
                    ns_trace = next(
                        rec.paradigm_trace
                        for rec in result.recommendations
                        if rec.paradigm == "neuro_simbolico"
                    )
                    self.assertIn(
                        ("telemetry_vs_narrative_conflict", "recent_deploy"),
                        [(c["type"], c["fact"]) for c in ns_trace["contradictions"]],
                    )

    def test_given_unknown_extraction_when_security_is_known_then_escalates(self) -> None:
        for fact in SECURITY_PREMISES:
            with self.subTest(fact=fact):
                result = self.triage_security(
                    {"fact": fact, "status": "unknown", "value": None, "quote": ""}
                )
                self.assertEqual(result.final_decision, Decision.SEV1_CRITICO)

    def test_given_no_neurosymbolic_agent_when_security_is_known_then_escalates(self) -> None:
        result = self.triage_security(
            {"fact": "data_exfiltration_signal", "status": "contested", "value": None},
            include_neurosymbolic=False,
        )
        self.assertEqual(result.final_decision, Decision.SEV1_CRITICO)


if __name__ == "__main__":
    unittest.main()
