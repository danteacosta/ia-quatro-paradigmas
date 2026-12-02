from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from ia_quatro_paradigmas.agents.bayesian_agent import BayesianNetworkAgent
from ia_quatro_paradigmas.agents.neurosymbolic_agent import (
    SYSTEM_PROMPT_EXTRACTION,
    NeuroSymbolicAgent,
)
from ia_quatro_paradigmas.agents.rule_agent import RuleBasedAgent
from ia_quatro_paradigmas.coordinator import ConflictCoordinator
from ia_quatro_paradigmas.dataset import load_protocol, load_runtime_cases
from ia_quatro_paradigmas.domain import Decision, IncidentCase
from ia_quatro_paradigmas.llm.provider import FixtureLLMProvider, LLMResponse

REPO_ROOT = Path(__file__).resolve().parents[1]


class StaticV3Provider:
    execution_mode = "fixture_replay_offline"
    model_name = "static-v3-contract-test"

    def __init__(
        self,
        extracted_facts: list[dict[str, Any]],
        uncertainty_notes: list[str] | None = None,
    ) -> None:
        self._extracted_facts = extracted_facts
        self._uncertainty_notes = uncertainty_notes or []

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        case_id: str,
        task: str,
    ) -> LLMResponse:
        return LLMResponse(
            raw_json={
                "extracted_facts": list(self._extracted_facts),
                "uncertainty_notes": list(self._uncertainty_notes),
            },
            model=self.model_name,
            execution_mode=self.execution_mode,
            latency_ms=1.0,
            prompt_version=f"{task}-v3.0",
        )


class TestExtractionContractV3(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.protocol_v2 = load_protocol(
            REPO_ROOT / "protocols" / "incident_triage_protocol_v2.json"
        )

    def test_typed_asserted_unknown_and_contested_behavior_with_critical_precedence(self) -> None:
        base_case = IncidentCase(
            case_id="V3-BASIC",
            title="Incidente leve com narrativa mista",
            narrative=(
                "Exportacao lenta com contorno documentado disponivel. "
                "Equipe A diz que houve deploy recente; Equipe B nega deploy."
            ),
            known_facts={
                "core_service_down": False,
                "affected_user_ratio": "low",
                "error_rate_high": False,
                "latency_degraded": True,
                "security_breach_suspected": False,
                "data_exfiltration_signal": False,
                "workaround_available": True,
            },
            unknown_facts=("recent_deploy",),
        )

        unknown_entries = [
            {
                "fact": "workaround_available",
                "status": "unknown",
                "value": None,
                "quote": "",
                "confidence": 0.4,
            },
            {
                "fact": "recent_deploy",
                "status": "unknown",
                "value": None,
                "quote": "Exportacao lenta",
                "confidence": 0.5,
            },
        ]
        rec_unk = NeuroSymbolicAgent(StaticV3Provider(unknown_entries)).evaluate(
            base_case, self.protocol_v2
        )
        self.assertEqual(rec_unk.decision, Decision.SEV3_MODERADO)
        self.assertFalse(rec_unk.abstained)
        self.assertEqual(rec_unk.paradigm_trace["extraction_contract_version"], "v3")
        self.assertFalse(rec_unk.paradigm_trace["used_legacy_contract"])
        self.assertEqual(len(rec_unk.paradigm_trace["unknown_extractions"]), 2)
        self.assertEqual(rec_unk.paradigm_trace["uncertain_signals"], [])

        contested_noncritical = [
            {
                "fact": "recent_deploy",
                "status": "contested",
                "value": None,
                "quote": "Equipe A diz que houve deploy recente; Equipe B nega deploy",
                "confidence": 0.6,
            }
        ]
        ns_contested = NeuroSymbolicAgent(StaticV3Provider(contested_noncritical))
        rec_cont = ns_contested.evaluate(base_case, self.protocol_v2)
        self.assertEqual(rec_cont.decision, Decision.ABSTER_COLETAR_DADOS)
        self.assertTrue(rec_cont.abstained)
        self.assertEqual(len(rec_cont.paradigm_trace["uncertain_signals"]), 1)
        self.assertTrue(rec_cont.paradigm_trace["uncertain_signals"][0]["requires_clarification"])

        coord = ConflictCoordinator(
            [RuleBasedAgent(), BayesianNetworkAgent(), ns_contested]
        )
        res_coord = coord.triage(base_case, self.protocol_v2)
        self.assertEqual(res_coord.final_decision, Decision.ABSTER_COLETAR_DADOS)

        critical_case = IncidentCase(
            case_id="V3-CRIT-PREC",
            title="Exfiltracao confirmada com deploy contestado",
            narrative="Equipe A diz que houve deploy recente; Equipe B nega deploy.",
            known_facts={
                "core_service_down": False,
                "affected_user_ratio": "low",
                "error_rate_high": False,
                "latency_degraded": False,
                "security_breach_suspected": True,
                "data_exfiltration_signal": True,
                "workaround_available": True,
            },
            unknown_facts=("recent_deploy",),
        )
        rec_crit = ns_contested.evaluate(critical_case, self.protocol_v2)
        self.assertEqual(rec_crit.decision, Decision.SEV1_CRITICO)

    def test_asserted_vs_contested_same_fact_both_orders_and_unknown_does_not_suppress_asserted(
        self,
    ) -> None:
        case = IncidentCase(
            case_id="V3-EXFIL",
            title="Exfiltracao em narrativa",
            narrative="Log A: exfiltracao ativa confirmada. Log B: exfiltracao contestada.",
            known_facts={
                "core_service_down": False,
                "affected_user_ratio": "low",
                "error_rate_high": False,
                "latency_degraded": False,
                "security_breach_suspected": True,
                "workaround_available": True,
                "recent_deploy": False,
            },
            unknown_facts=("data_exfiltration_signal",),
        )
        asserted_entry = {
            "fact": "data_exfiltration_signal",
            "status": "asserted",
            "value": True,
            "quote": "exfiltracao ativa confirmada",
            "confidence": 0.95,
        }
        contested_entry = {
            "fact": "data_exfiltration_signal",
            "status": "contested",
            "value": None,
            "quote": "exfiltracao contestada",
            "confidence": 0.70,
        }
        unknown_entry = {
            "fact": "data_exfiltration_signal",
            "status": "unknown",
            "value": None,
            "quote": "",
            "confidence": 0.50,
        }

        for order_name, entries in (
            ("asserted_then_contested", [asserted_entry, contested_entry]),
            ("contested_then_asserted", [contested_entry, asserted_entry]),
        ):
            with self.subTest(order=order_name):
                rec = NeuroSymbolicAgent(StaticV3Provider(entries)).evaluate(
                    case, self.protocol_v2
                )
                self.assertEqual(rec.decision, Decision.ABSTER_COLETAR_DADOS)
                self.assertNotIn(
                    "data_exfiltration_signal", rec.paradigm_trace["accepted_extractions"]
                )

        for order_name, entries in (
            ("unknown_then_asserted", [unknown_entry, asserted_entry]),
            ("asserted_then_unknown", [asserted_entry, unknown_entry]),
        ):
            with self.subTest(order=order_name):
                rec = NeuroSymbolicAgent(StaticV3Provider(entries)).evaluate(
                    case, self.protocol_v2
                )
                self.assertEqual(rec.decision, Decision.SEV1_CRITICO)
                self.assertIn(
                    "data_exfiltration_signal", rec.paradigm_trace["accepted_extractions"]
                )
                self.assertEqual(rec.paradigm_trace["uncertain_signals"], [])

    def test_invalid_typed_missing_fields_nonfinite_and_free_text_notes_never_fabricate_conflict(
        self,
    ) -> None:
        case = IncidentCase(
            case_id="V3-REJECT",
            title="Incidente leve",
            narrative="Relatorio lento com contorno documentado disponivel.",
            known_facts={
                "core_service_down": False,
                "affected_user_ratio": "low",
                "error_rate_high": False,
                "latency_degraded": True,
                "security_breach_suspected": False,
                "data_exfiltration_signal": False,
                "workaround_available": True,
                "recent_deploy": False,
            },
            unknown_facts=(),
        )
        invalid_entries: list[dict[str, Any]] = [
            {
                "fact": "core_service_down",
                "status": None,
                "value": True,
                "quote": "contorno documentado disponivel",
                "confidence": 0.9,
            },
            {
                "fact": "core_service_down",
                "status": "maybe",
                "value": None,
                "quote": "contorno documentado disponivel",
                "confidence": 0.9,
            },
            {
                "fact": "core_service_down",
                "status": "contested",
                "quote": "contorno documentado disponivel",
                "confidence": 0.8,
            },
            {
                "fact": "core_service_down",
                "status": "unknown",
                "quote": "",
                "confidence": 0.8,
            },
            {
                "fact": "core_service_down",
                "status": "unknown",
                "value": None,
                "confidence": 0.8,
            },
            {
                "fact": "core_service_down",
                "status": "contested",
                "value": None,
                "quote": "contorno documentado disponivel",
            },
            {
                "status": "contested",
                "value": None,
                "quote": "contorno documentado disponivel",
                "confidence": 0.8,
            },
            {
                "fact": 123,
                "status": "contested",
                "value": None,
                "quote": "contorno documentado disponivel",
                "confidence": 0.8,
            },
            {
                "fact": "core_service_down",
                "status": "contested",
                "value": True,
                "quote": "contorno documentado disponivel",
                "confidence": 0.8,
            },
            {
                "fact": "core_service_down",
                "status": "contested",
                "value": None,
                "quote": "",
                "confidence": 0.8,
            },
            {
                "fact": "core_service_down",
                "status": "contested",
                "value": None,
                "quote": 123,
                "confidence": 0.8,
            },
            {
                "fact": "core_service_down",
                "status": "unknown",
                "value": False,
                "quote": "",
                "confidence": 0.8,
            },
            {
                "fact": "core_service_down",
                "status": "unknown",
                "value": None,
                "quote": "citacao inventada",
                "confidence": 0.8,
            },
            {
                "fact": "core_service_down",
                "status": "contested",
                "value": None,
                "quote": "contorno documentado disponivel",
                "confidence": "0.85",
            },
            {
                "fact": "core_service_down",
                "status": "contested",
                "value": None,
                "quote": "contorno documentado disponivel",
                "confidence": True,
            },
            {
                "fact": "core_service_down",
                "status": "contested",
                "value": None,
                "quote": "contorno documentado disponivel",
                "confidence": float("nan"),
            },
            {
                "fact": "core_service_down",
                "status": "contested",
                "value": None,
                "quote": "contorno documentado disponivel",
                "confidence": float("inf"),
            },
            {
                "fact": "core_service_down",
                "status": "asserted",
                "value": True,
                "quote": "contorno documentado disponivel",
                "confidence": 10**400,
            },
            {
                "fact": "core_service_down",
                "value": True,
                "quote": "contorno documentado disponivel",
                "confidence": 10**400,
            },
            {
                "fact": "core_service_down",
                "value": "desconhecido",
                "quote": "contorno documentado disponivel",
                "confidence": 0.7,
            },
        ]
        rec = NeuroSymbolicAgent(
            StaticV3Provider(
                invalid_entries,
                uncertainty_notes=["Ha contradicao grave sobre core_service_down na narrativa."],
            )
        ).evaluate(case, self.protocol_v2)
        self.assertEqual(rec.decision, Decision.SEV3_MODERADO)
        self.assertEqual(rec.paradigm_trace["uncertain_signals"], [])
        self.assertEqual(rec.paradigm_trace["contradictions"], [])
        self.assertEqual(rec.paradigm_trace["unknown_extractions"], [])
        self.assertEqual(len(rec.paradigm_trace["rejected_extractions"]), len(invalid_entries))

    def test_legacy_fixtures_remain_compatible_and_prompt_documents_v3_contract(self) -> None:
        cases = {
            c.case_id: c for c in load_runtime_cases(REPO_ROOT / "data" / "cases_v2.json")
        }
        fixture_provider = FixtureLLMProvider(REPO_ROOT / "data" / "llm_fixtures.json")
        rec = NeuroSymbolicAgent(fixture_provider).evaluate(cases["CASE-06"], self.protocol_v2)
        self.assertEqual(rec.decision, Decision.SEV1_CRITICO)
        self.assertEqual(rec.paradigm_trace["extraction_contract_version"], "v3")
        self.assertTrue(rec.paradigm_trace["used_legacy_contract"])

        for required_token in ("status", "asserted", "unknown", "contested", "null"):
            self.assertIn(required_token, SYSTEM_PROMPT_EXTRACTION)

    def test_cli_subprocess_with_temporary_typed_fixture_exercises_four_agents(self) -> None:
        typed_fixture = {
            "fixture_id": "TEMP-TYPED-V3-TEST",
            "simulated_model_label": "temp-typed-v3-fixture",
            "triage_responses": {
                "CASE-09": {
                    "decision": "ABSTER_COLETAR_DADOS",
                    "confidence": 0.81,
                    "cited_sections": ["SEC-4.2"],
                    "rationale": "Contradicao entre telemetria e relato de queda.",
                    "uncertainty_notes": [],
                }
            },
            "extraction_responses": {
                "CASE-09": {
                    "extracted_facts": [
                        {
                            "fact": "core_service_down",
                            "status": "contested",
                            "value": None,
                            "quote": "o servico principal de checkout esta completamente fora do ar ha 12 minutos",
                            "confidence": 0.72,
                        },
                        {
                            "fact": "recent_deploy",
                            "status": "unknown",
                            "value": None,
                            "quote": "",
                            "confidence": 0.40,
                        },
                    ],
                    "uncertainty_notes": [],
                }
            },
        }
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT / "src")
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture_path = Path(tmpdir) / "typed_fixture.json"
            fixture_path.write_text(json.dumps(typed_fixture), encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "ia_quatro_paradigmas",
                    "triage",
                    "--spec-version",
                    "v2",
                    "--case",
                    "CASE-09",
                    "--mode",
                    "fixture",
                    "--fixtures",
                    str(fixture_path),
                ],
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("PROTO-IT-TRIAGE v2.0.0", proc.stdout)
        self.assertIn("neurosymbolic_uncertain_conflict_clarification", proc.stdout)
        self.assertIn("DECISAO FINAL: ABSTER_COLETAR_DADOS", proc.stdout)


if __name__ == "__main__":
    unittest.main()
