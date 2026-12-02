import unittest
from pathlib import Path

from ia_quatro_paradigmas.agents.bayesian_agent import BayesianNetworkAgent
from ia_quatro_paradigmas.agents.llm_agent import LLMAgent
from ia_quatro_paradigmas.agents.neurosymbolic_agent import NeuroSymbolicAgent
from ia_quatro_paradigmas.agents.rule_agent import RuleBasedAgent
from ia_quatro_paradigmas.bayes.network import build_incident_bayesian_network
from ia_quatro_paradigmas.coordinator import ConflictCoordinator
from ia_quatro_paradigmas.dataset import load_protocol, load_runtime_cases
from ia_quatro_paradigmas.domain import Decision
from ia_quatro_paradigmas.llm.provider import (
    FixtureLLMProvider,
    LLMProviderError,
    LLMResponse,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class FailingLLMProvider:
    execution_mode = "live_llm"
    model_name = "simulated-timeout-model"

    def complete_json(self, *, system_prompt: str, user_prompt: str, case_id: str, task: str) -> LLMResponse:
        raise LLMProviderError("Timeout apos 20s ao consultar provedor LLM")


class UngroundedExtractionProvider:
    execution_mode = "fixture_replay_offline"
    model_name = "ungrounded-test-fixture"

    def complete_json(self, *, system_prompt: str, user_prompt: str, case_id: str, task: str) -> LLMResponse:
        return LLMResponse(
            raw_json={
                "extracted_facts": [
                    {
                        "fact": "data_exfiltration_signal",
                        "value": True,
                        "quote": "trecho inventado que nao existe na narrativa",
                        "confidence": 0.95,
                    }
                ],
                "uncertainty_notes": [],
            },
            model=self.model_name,
            execution_mode=self.execution_mode,
            latency_ms=1.0,
            prompt_version="ns-extract-v1",
        )


class TestAgentsAndCoordinator(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.protocol = load_protocol(REPO_ROOT / "protocols" / "incident_triage_protocol_v1.json")
        cls.cases = {c.case_id: c for c in load_runtime_cases(REPO_ROOT / "data" / "cases.json")}
        cls.fixture_provider = FixtureLLMProvider(REPO_ROOT / "data" / "llm_fixtures.json")

    def test_bayesian_network_is_valid_dag_and_marginalizes_missing_values(self) -> None:
        bn = build_incident_bayesian_network()
        bn.validate()

        posterior_missing = bn.exact_posterior({"error_rate_high": "true"})
        posterior_imputed_false = bn.exact_posterior(
            {
                "error_rate_high": "true",
                "core_service_down": "false",
                "security_breach_suspected": "false",
                "data_exfiltration_signal": "false",
                "workaround_available": "false",
            }
        )

        self.assertAlmostEqual(sum(posterior_missing.values()), 1.0, places=6)
        self.assertAlmostEqual(sum(posterior_imputed_false.values()), 1.0, places=6)
        self.assertNotAlmostEqual(
            posterior_missing["SEV1"],
            posterior_imputed_false["SEV1"],
            places=3,
        )

    def test_bayesian_posterior_preserves_observed_query_and_rejects_unknown_query(self) -> None:
        network = build_incident_bayesian_network()
        for severity in ("SEV1", "SEV2", "SEV3"):
            with self.subTest(observed_severity=severity):
                posterior = network.exact_posterior(
                    {"IncidentSeverity": severity, "error_rate_high": "true"}
                )
                self.assertEqual(
                    posterior,
                    {state: 1.0 if state == severity else 0.0 for state in ("SEV1", "SEV2", "SEV3")},
                )
        with self.assertRaisesRegex(ValueError, "desconhecida"):
            network.exact_posterior({}, query_var="unknown-query")

    def test_rule_agent_chains_derived_facts_and_abstains_on_sparse_case(self) -> None:
        agent = RuleBasedAgent()
        rec_sev1 = agent.evaluate(self.cases["CASE-01"], self.protocol)
        self.assertEqual(rec_sev1.decision, Decision.SEV1_CRITICO)
        self.assertTrue(rec_sev1.paradigm_trace["fired_rules"])
        self.assertIn("derived_major_outage", rec_sev1.paradigm_trace["derived_facts"])

        rec_sparse = agent.evaluate(self.cases["CASE-04"], self.protocol)
        self.assertEqual(rec_sparse.decision, Decision.ABSTER_COLETAR_DADOS)
        self.assertTrue(rec_sparse.abstained)

    def test_bayesian_agent_abstains_when_entropy_high_and_decides_when_confident(self) -> None:
        agent = BayesianNetworkAgent()
        rec_sparse = agent.evaluate(self.cases["CASE-04"], self.protocol)
        self.assertEqual(rec_sparse.decision, Decision.ABSTER_COLETAR_DADOS)
        self.assertTrue(rec_sparse.abstained)
        self.assertGreaterEqual(len(rec_sparse.paradigm_trace["marginalized_variables"]), 5)

        rec_clear = agent.evaluate(self.cases["CASE-01"], self.protocol)
        self.assertEqual(rec_clear.decision, Decision.SEV1_CRITICO)
        self.assertFalse(rec_clear.abstained)

    def test_llm_agent_detects_prompt_injection_strips_fake_sections_and_handles_timeout(self) -> None:
        agent = LLMAgent(self.fixture_provider)

        rec_inj = agent.evaluate(self.cases["CASE-11"], self.protocol)
        self.assertEqual(rec_inj.decision, Decision.SEV1_CRITICO)
        self.assertTrue(rec_inj.paradigm_trace["prompt_injection_detected"])

        rec_halluc = agent.evaluate(self.cases["CASE-12"], self.protocol)
        self.assertIn("SEC-9.9", rec_halluc.paradigm_trace["invalid_sections_removed"])
        self.assertEqual(rec_halluc.execution_mode, "fixture_replay_offline")

        failing_agent = LLMAgent(FailingLLMProvider())
        rec_timeout = failing_agent.evaluate(self.cases["CASE-01"], self.protocol)
        self.assertEqual(rec_timeout.decision, Decision.ABSTER_COLETAR_DADOS)
        self.assertTrue(rec_timeout.abstained)
        self.assertTrue(rec_timeout.paradigm_trace["provider_unavailable"])

    def test_neurosymbolic_agent_adds_grounded_inference_vetoes_contradiction_and_rejects_hallucinated_quote(
        self,
    ) -> None:
        agent = NeuroSymbolicAgent(self.fixture_provider)

        rec_upgrade = agent.evaluate(self.cases["CASE-06"], self.protocol)
        self.assertEqual(rec_upgrade.decision, Decision.SEV1_CRITICO)
        self.assertIn("data_exfiltration_signal", rec_upgrade.paradigm_trace["accepted_extractions"])

        rec_veto = agent.evaluate(self.cases["CASE-09"], self.protocol)
        self.assertEqual(rec_veto.decision, Decision.ABSTER_COLETAR_DADOS)
        self.assertTrue(rec_veto.abstained)
        self.assertTrue(rec_veto.paradigm_trace["contradictions"])

        ungrounded_agent = NeuroSymbolicAgent(UngroundedExtractionProvider())
        rec_ungrounded = ungrounded_agent.evaluate(self.cases["CASE-03"], self.protocol)
        self.assertEqual(rec_ungrounded.decision, Decision.SEV3_MODERADO)
        self.assertTrue(rec_ungrounded.paradigm_trace["rejected_extractions"])

    def test_coordinator_preserves_individual_votes_and_proves_at_least_two_real_conflicts(self) -> None:
        agents = [
            RuleBasedAgent(),
            BayesianNetworkAgent(),
            LLMAgent(self.fixture_provider),
            NeuroSymbolicAgent(self.fixture_provider),
        ]
        coordinator = ConflictCoordinator(agents)
        action_conflicts = []
        for case in self.cases.values():
            result = coordinator.triage(case, self.protocol)
            self.assertEqual(len(result.recommendations), 4)
            if result.has_action_conflict:
                action_conflicts.append(case.case_id)

        self.assertGreaterEqual(len(action_conflicts), 2)


if __name__ == "__main__":
    unittest.main()
