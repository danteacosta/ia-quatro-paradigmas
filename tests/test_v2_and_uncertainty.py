from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

from ia_quatro_paradigmas.agents.bayesian_agent import BayesianNetworkAgent
from ia_quatro_paradigmas.agents.llm_agent import LLMAgent
from ia_quatro_paradigmas.agents.neurosymbolic_agent import NeuroSymbolicAgent
from ia_quatro_paradigmas.agents.rule_agent import RuleBasedAgent
from ia_quatro_paradigmas.cli import build_parser, resolve_output_dir
from ia_quatro_paradigmas.coordinator import ConflictCoordinator
from ia_quatro_paradigmas.dataset import load_evaluation_truth, load_protocol, load_runtime_cases
from ia_quatro_paradigmas.domain import Decision, IncidentCase
from ia_quatro_paradigmas.llm.provider import FixtureLLMProvider, LLMResponse

REPO_ROOT = Path(__file__).resolve().parents[1]


class StaticExtractionProvider:
    execution_mode = "fixture_replay_offline"
    model_name = "static-extraction-test"

    def __init__(self, extracted_facts: list[dict[str, Any]]) -> None:
        self._extracted_facts = extracted_facts

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        case_id: str,
        task: str,
    ) -> LLMResponse:
        return LLMResponse(
            raw_json={"extracted_facts": list(self._extracted_facts), "uncertainty_notes": []},
            model=self.model_name,
            execution_mode=self.execution_mode,
            latency_ms=1.0,
            prompt_version=f"{task}-v1.0",
        )


class TestV2ProtocolDatasetAndUncertainty(unittest.TestCase):
    def test_v2_protocol_and_cases_coexist_with_v1_and_fix_case05_normatively(self) -> None:
        p1 = load_protocol(REPO_ROOT / "protocols" / "incident_triage_protocol_v1.json")
        p2 = load_protocol(REPO_ROOT / "protocols" / "incident_triage_protocol_v2.json")
        self.assertEqual(p1.version, "1.0.0")
        self.assertEqual(p2.version, "2.0.0")
        self.assertTrue(p2.is_synthetic)
        self.assertTrue(p2.precedence)
        self.assertIn("PRECEDENCIA", p2.render_for_prompt().upper())

        c1_truth = load_evaluation_truth(REPO_ROOT / "data" / "cases.json")
        c2_cases = load_runtime_cases(REPO_ROOT / "data" / "cases_v2.json")
        c2_truth = load_evaluation_truth(REPO_ROOT / "data" / "cases_v2.json")

        self.assertEqual(c1_truth["CASE-05"].expected_decision, Decision.SEV2_ALTO)
        self.assertEqual(c2_truth["CASE-05"].expected_decision, Decision.ABSTER_COLETAR_DADOS)
        self.assertIn("SEC-4.1", c2_truth["CASE-05"].protocol_sections)
        self.assertEqual(len(c2_cases), 12)

        valid_ids = p2.section_ids()
        for case in c2_cases:
            self.assertFalse(hasattr(case, "expected_decision"))
            self.assertFalse(hasattr(case, "evaluation"))
            truth_item = c2_truth[case.case_id]
            self.assertTrue(truth_item.rationale.strip())
            for sec_id in truth_item.protocol_sections:
                self.assertIn(sec_id, valid_ids)

    def test_ns_preserves_contested_and_low_conf_conflicts_across_facts_and_polarities(
        self,
    ) -> None:
        protocol = load_protocol(REPO_ROOT / "protocols" / "incident_triage_protocol_v2.json")
        scenarios: list[tuple[str, IncidentCase, dict[str, Any]]] = [
            (
                "explicit_contested_core_service_down",
                IncidentCase(
                    case_id="S-CORE",
                    title="Contestado core_service_down",
                    narrative="Suporte relata que o servico principal esta fora do ar ha 10 minutos.",
                    known_facts={
                        "core_service_down": False,
                        "affected_user_ratio": "medium",
                        "error_rate_high": False,
                        "latency_degraded": True,
                        "security_breach_suspected": False,
                        "data_exfiltration_signal": False,
                        "workaround_available": False,
                        "recent_deploy": False,
                    },
                    unknown_facts=(),
                ),
                {
                    "fact": "core_service_down",
                    "value": "contested",
                    "quote": "o servico principal esta fora do ar ha 10 minutos",
                    "confidence": 0.50,
                },
            ),
            (
                "low_conf_conflict_workaround_true_vs_false",
                IncidentCase(
                    case_id="S-WORKAROUND",
                    title="Conflito de contorno",
                    narrative="Usuarios dizem que o contorno documentado parou de funcionar hoje.",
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
                ),
                {
                    "fact": "workaround_available",
                    "value": False,
                    "quote": "o contorno documentado parou de funcionar hoje",
                    "confidence": 0.55,
                },
            ),
            (
                "low_conf_conflict_security_false_vs_true",
                IncidentCase(
                    case_id="S-SECURITY",
                    title="Possivel anomalia de seguranca contestando telemetria",
                    narrative="Analista suspeita de acesso nao autorizado no log de auditoria.",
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
                ),
                {
                    "fact": "security_breach_suspected",
                    "value": True,
                    "quote": "suspeita de acesso nao autorizado no log de auditoria",
                    "confidence": 0.52,
                },
            ),
            (
                "low_conf_conflict_affected_ratio_low_vs_high",
                IncidentCase(
                    case_id="S-SCOPE",
                    title="Escopo contestado",
                    narrative="Atendimento indica que quase todos os clientes estao afetados.",
                    known_facts={
                        "core_service_down": False,
                        "affected_user_ratio": "low",
                        "error_rate_high": True,
                        "latency_degraded": True,
                        "security_breach_suspected": False,
                        "data_exfiltration_signal": False,
                        "workaround_available": True,
                        "recent_deploy": False,
                    },
                    unknown_facts=(),
                ),
                {
                    "fact": "affected_user_ratio",
                    "value": "high",
                    "quote": "quase todos os clientes estao afetados",
                    "confidence": 0.55,
                },
            ),
        ]

        for label, case, candidate in scenarios:
            with self.subTest(scenario=label):
                agent = NeuroSymbolicAgent(StaticExtractionProvider([candidate]))
                rec = agent.evaluate(case, protocol)
                self.assertEqual(rec.decision, Decision.ABSTER_COLETAR_DADOS)
                self.assertTrue(rec.abstained)
                self.assertNotIn(candidate["fact"], rec.paradigm_trace["accepted_extractions"])
                uncertain = rec.paradigm_trace["uncertain_signals"]
                self.assertEqual(len(uncertain), 1)
                self.assertTrue(uncertain[0]["requires_clarification"])
                self.assertEqual(uncertain[0]["quote"], candidate["quote"])

    def test_low_conf_non_conflicting_and_invalid_garbage_never_fabricate_conflict(self) -> None:
        protocol = load_protocol(REPO_ROOT / "protocols" / "incident_triage_protocol_v2.json")
        case = IncidentCase(
            case_id="S-BENIGN",
            title="Incidente leve com contorno",
            narrative=(
                "Exportacao lenta com contorno documentado disponivel. "
                "Operador mencionou algo vago sem impacto critico."
            ),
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

        agreeing = {
            "fact": "workaround_available",
            "value": True,
            "quote": "contorno documentado disponivel",
            "confidence": 0.50,
        }
        rec_agree = NeuroSymbolicAgent(StaticExtractionProvider([agreeing])).evaluate(
            case, protocol
        )
        self.assertEqual(rec_agree.decision, Decision.SEV3_MODERADO)
        self.assertFalse(rec_agree.abstained)
        self.assertEqual(len(rec_agree.paradigm_trace["uncertain_signals"]), 1)
        self.assertFalse(rec_agree.paradigm_trace["uncertain_signals"][0]["requires_clarification"])

        garbage_candidates: list[dict[str, Any]] = [
            {
                "fact": "core_service_down",
                "value": "contested",
                "quote": "citacao inventada inexistente",
                "confidence": 0.55,
            },
            {
                "fact": "unknown_key_xyz",
                "value": "contested",
                "quote": "contorno documentado disponivel",
                "confidence": 0.55,
            },
            {
                "fact": "core_service_down",
                "value": "contested",
                "quote": "contorno documentado disponivel",
                "confidence": "NaN",
            },
            {
                "fact": "core_service_down",
                "value": "contested",
                "quote": "contorno documentado disponivel",
                "confidence": True,
            },
            {
                "fact": "affected_user_ratio",
                "value": "lixo_arbitrario_fora_do_esquema",
                "quote": "contorno documentado disponivel",
                "confidence": 0.80,
            },
        ]
        rec_garbage = NeuroSymbolicAgent(StaticExtractionProvider(garbage_candidates)).evaluate(
            case, protocol
        )
        self.assertEqual(rec_garbage.decision, Decision.SEV3_MODERADO)
        self.assertEqual(rec_garbage.paradigm_trace["uncertain_signals"], [])
        self.assertEqual(rec_garbage.paradigm_trace["contradictions"], [])
        self.assertEqual(len(rec_garbage.paradigm_trace["rejected_extractions"]), 5)

    def test_confirmed_critical_evidence_takes_precedence_over_uncertain_signal(self) -> None:
        protocol = load_protocol(REPO_ROOT / "protocols" / "incident_triage_protocol_v2.json")
        sec_case = IncidentCase(
            case_id="S-CRIT-SEC",
            title="Exfiltracao confirmada com latencia contestada",
            narrative="Exfiltracao ativa confirmada no SIEM; latencia parece normal para alguns.",
            known_facts={
                "core_service_down": False,
                "affected_user_ratio": "low",
                "error_rate_high": False,
                "latency_degraded": True,
                "security_breach_suspected": True,
                "data_exfiltration_signal": True,
                "workaround_available": True,
                "recent_deploy": False,
            },
            unknown_facts=(),
        )
        contested_latency = {
            "fact": "latency_degraded",
            "value": "contested",
            "quote": "latencia parece normal para alguns",
            "confidence": 0.50,
        }
        ns_agent = NeuroSymbolicAgent(StaticExtractionProvider([contested_latency]))
        rec = ns_agent.evaluate(sec_case, protocol)
        self.assertEqual(rec.decision, Decision.SEV1_CRITICO)
        self.assertEqual(len(rec.paradigm_trace["uncertain_signals"]), 1)

        fixture_provider = FixtureLLMProvider(REPO_ROOT / "data" / "llm_fixtures.json")
        coord_sec = ConflictCoordinator(
            [
                RuleBasedAgent(),
                BayesianNetworkAgent(),
                NeuroSymbolicAgent(StaticExtractionProvider([contested_latency])),
            ]
        )
        res_sec = coord_sec.triage(sec_case, protocol)
        self.assertEqual(res_sec.final_decision, Decision.SEV1_CRITICO)

        case_01 = next(
            c
            for c in load_runtime_cases(REPO_ROOT / "data" / "cases_v2.json")
            if c.case_id == "CASE-01"
        )
        contested_deploy = {
            "fact": "recent_deploy",
            "value": "contested",
            "quote": "gateway de autenticacao central",
            "confidence": 0.50,
        }
        coord_outage = ConflictCoordinator(
            [
                RuleBasedAgent(),
                BayesianNetworkAgent(),
                LLMAgent(fixture_provider),
                NeuroSymbolicAgent(StaticExtractionProvider([contested_deploy])),
            ]
        )
        res = coord_outage.triage(case_01, protocol)
        self.assertEqual(res.final_decision, Decision.SEV1_CRITICO)

    def test_same_unknown_fact_contested_blocks_high_conf_promotion_both_orders(self) -> None:
        protocol = load_protocol(REPO_ROOT / "protocols" / "incident_triage_protocol_v2.json")

        exfil_case = IncidentCase(
            case_id="S-EXFIL-CONTESTED",
            title="Exfiltracao disputada na narrativa",
            narrative="Primeiro relato: exfiltracao confirmada. Segundo relato: exfiltracao em disputa.",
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
        exfil_contested = {
            "fact": "data_exfiltration_signal",
            "value": "contested",
            "quote": "exfiltracao em disputa",
            "confidence": 0.50,
        }
        exfil_true = {
            "fact": "data_exfiltration_signal",
            "value": True,
            "quote": "exfiltracao confirmada",
            "confidence": 0.95,
        }

        outage_case = IncidentCase(
            case_id="S-CORE-CONTESTED",
            title="Queda core disputada na narrativa",
            narrative="Primeiro relato: servico principal caiu. Segundo relato: queda em disputa.",
            known_facts={
                "affected_user_ratio": "high",
                "error_rate_high": True,
                "latency_degraded": True,
                "security_breach_suspected": False,
                "data_exfiltration_signal": False,
                "workaround_available": False,
                "recent_deploy": False,
            },
            unknown_facts=("core_service_down",),
        )
        core_contested = {
            "fact": "core_service_down",
            "value": "contested",
            "quote": "queda em disputa",
            "confidence": 0.50,
        }
        core_true = {
            "fact": "core_service_down",
            "value": True,
            "quote": "servico principal caiu",
            "confidence": 0.95,
        }

        for fact_name, case, c_contested, c_high in (
            ("data_exfiltration_signal", exfil_case, exfil_contested, exfil_true),
            ("core_service_down", outage_case, core_contested, core_true),
        ):
            for order_name, candidates in (
                ("contested_then_high", [c_contested, c_high]),
                ("high_then_contested", [c_high, c_contested]),
            ):
                with self.subTest(fact=fact_name, order=order_name):
                    rec = NeuroSymbolicAgent(StaticExtractionProvider(candidates)).evaluate(
                        case, protocol
                    )
                    self.assertEqual(rec.decision, Decision.ABSTER_COLETAR_DADOS)
                    self.assertTrue(rec.abstained)
                    self.assertNotIn(fact_name, rec.paradigm_trace["accepted_extractions"])
                    self.assertTrue(
                        any(
                            s["fact"] == fact_name and s["requires_clarification"]
                            for s in rec.paradigm_trace["uncertain_signals"]
                        )
                    )

        exfil_low_false = {
            "fact": "data_exfiltration_signal",
            "value": False,
            "quote": "exfiltracao em disputa",
            "confidence": 0.50,
        }
        core_low_false = {
            "fact": "core_service_down",
            "value": False,
            "quote": "queda em disputa",
            "confidence": 0.50,
        }
        for fact_name, case, c_low_opp, c_high in (
            ("data_exfiltration_signal", exfil_case, exfil_low_false, exfil_true),
            ("core_service_down", outage_case, core_low_false, core_true),
        ):
            for order_name, candidates in (
                ("low_opp_then_high", [c_low_opp, c_high]),
                ("high_then_low_opp", [c_high, c_low_opp]),
            ):
                with self.subTest(fact=fact_name, order=order_name):
                    rec = NeuroSymbolicAgent(StaticExtractionProvider(candidates)).evaluate(
                        case, protocol
                    )
                    self.assertEqual(rec.decision, Decision.ABSTER_COLETAR_DADOS)
                    self.assertTrue(rec.abstained)
                    self.assertNotIn(fact_name, rec.paradigm_trace["accepted_extractions"])
                    self.assertTrue(
                        any(
                            s["fact"] == fact_name and s["requires_clarification"]
                            for s in rec.paradigm_trace["uncertain_signals"]
                        )
                    )

        exfil_low_agree = {
            "fact": "data_exfiltration_signal",
            "value": True,
            "quote": "exfiltracao confirmada",
            "confidence": 0.50,
        }
        rec_agree = NeuroSymbolicAgent(
            StaticExtractionProvider([exfil_low_agree, exfil_true])
        ).evaluate(exfil_case, protocol)
        self.assertEqual(rec_agree.decision, Decision.SEV1_CRITICO)
        self.assertIn("data_exfiltration_signal", rec_agree.paradigm_trace["accepted_extractions"])
        self.assertFalse(
            any(s["requires_clarification"] for s in rec_agree.paradigm_trace["uncertain_signals"])
        )

    def test_cli_v2_default_output_dir_preserves_v1_offline_fixture_bytes(self) -> None:
        parser = build_parser()
        args_v2 = parser.parse_args(["experiment", "--mode", "fixture"])
        args_v1 = parser.parse_args(["experiment", "--spec-version", "v1", "--mode", "fixture"])
        self.assertEqual(
            resolve_output_dir(args_v2),
            REPO_ROOT / "results" / "offline_fixture_v2",
        )
        self.assertEqual(
            resolve_output_dir(args_v1),
            REPO_ROOT / "results" / "offline_fixture",
        )

        v1_dir = REPO_ROOT / "results" / "offline_fixture"
        created_dir = not v1_dir.exists()
        v1_dir.mkdir(parents=True, exist_ok=True)
        v1_json = v1_dir / "experiment_results.json"
        v1_md = v1_dir / "experiment_summary.md"
        try:
            if created_dir:
                v1_json.write_text('{"sentinel": true}\n', encoding="utf-8")
                v1_md.write_text("# sentinel\n", encoding="utf-8")
            hash_json_before = hashlib.sha256(v1_json.read_bytes()).hexdigest()
            hash_md_before = hashlib.sha256(v1_md.read_bytes()).hexdigest()

            env = dict(os.environ)
            env["PYTHONPATH"] = str(REPO_ROOT / "src")
            proc_v1_blocked = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "ia_quatro_paradigmas",
                    "experiment",
                    "--spec-version",
                    "v1",
                    "--mode",
                    "fixture",
                ],
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc_v1_blocked.returncode, 0)
            self.assertEqual(hashlib.sha256(v1_json.read_bytes()).hexdigest(), hash_json_before)
            self.assertEqual(hashlib.sha256(v1_md.read_bytes()).hexdigest(), hash_md_before)
        finally:
            if created_dir:
                v1_json.unlink(missing_ok=True)
                v1_md.unlink(missing_ok=True)
                v1_dir.rmdir()

    def test_cli_supports_explicit_v1_and_v2_spec_versions_with_v2_default(self) -> None:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT / "src")

        proc_default = subprocess.run(
            [
                sys.executable,
                "-m",
                "ia_quatro_paradigmas",
                "triage",
                "--case",
                "CASE-05",
                "--mode",
                "fixture",
            ],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_default.returncode, 0, msg=proc_default.stderr)
        self.assertIn("PROTO-IT-TRIAGE v2.0.0", proc_default.stdout)

        proc_v1 = subprocess.run(
            [
                sys.executable,
                "-m",
                "ia_quatro_paradigmas",
                "triage",
                "--spec-version",
                "v1",
                "--case",
                "CASE-05",
                "--mode",
                "fixture",
            ],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_v1.returncode, 0, msg=proc_v1.stderr)
        self.assertIn("PROTO-IT-TRIAGE v1.0.0", proc_v1.stdout)


if __name__ == "__main__":
    unittest.main()
