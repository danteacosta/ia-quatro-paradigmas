from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from ia_quatro_paradigmas.coordinator import ConflictCoordinator
from ia_quatro_paradigmas.dataset import (
    load_evaluation_truth,
    load_protocol,
    load_runtime_cases,
)
from ia_quatro_paradigmas.domain import (
    AgentRecommendation,
    Decision,
    EvidenceItem,
    IncidentCase,
    ProtocolDocument,
)
from ia_quatro_paradigmas.experiments import render_experiment_markdown, run_full_experiment
from ia_quatro_paradigmas.llm.provider import FixtureLLMProvider, LLMProviderError, LLMResponse
from ia_quatro_paradigmas.llm.verifier import verify_triage_payload

REPO_ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_V2 = REPO_ROOT / "protocols" / "incident_triage_protocol_v2.json"
CASES_V2 = REPO_ROOT / "data" / "cases_v2.json"
FIXTURES = REPO_ROOT / "data" / "llm_fixtures.json"
PARTIAL = "partial_due_provider_failure"
NEURAL_AGENTS = ("llm_agent", "neurosymbolic_agent")


class _UnusedAgent:
    agent_id = "unused"
    paradigm = "unused"

    def evaluate(self, case: IncidentCase, protocol: ProtocolDocument) -> AgentRecommendation:
        raise AssertionError("coordinate() must not call agents")


class _UnavailableProvider:
    execution_mode = "live_llm"
    model_name = "unavailable-test-provider"

    def complete_json(
        self, *, system_prompt: str, user_prompt: str, case_id: str, task: str
    ) -> LLMResponse:
        raise LLMProviderError("provider unavailable in test")


def _recommendation(
    agent_id: str,
    paradigm: str,
    decision: Decision,
    confidence: float,
    trace: dict[str, Any],
) -> AgentRecommendation:
    return AgentRecommendation(
        agent_id=agent_id,
        paradigm=paradigm,
        decision=decision,
        confidence=confidence,
        abstained=decision == Decision.ABSTER_COLETAR_DADOS,
        evidences=(EvidenceItem(source="test", claim="test", section_ref="SEC-2.1"),),
        uncertainty_notes=(),
        paradigm_trace=trace,
        latency_ms=0.0,
        execution_mode="test",
    )


def _votes(
    *,
    bayes_decision: Decision,
    bayes_confidence: float,
    bayes_posterior: dict[str, float],
    llm_decision: Decision,
) -> tuple[AgentRecommendation, ...]:
    sev2_rule = [{"rule_id": "R16_DECIDE_SEV2_DEGRADATION"}]
    return (
        _recommendation(
            "rule_agent",
            "regras_simbolicas",
            Decision.SEV2_ALTO,
            0.85,
            {"fired_rules": sev2_rule},
        ),
        _recommendation(
            "bayesian_agent",
            "rede_bayesiana",
            bayes_decision,
            bayes_confidence,
            {"posterior": bayes_posterior},
        ),
        _recommendation(
            "llm_agent",
            "llm_protocolo",
            llm_decision,
            0.85,
            {"invalid_sections_removed": []},
        ),
        _recommendation(
            "neurosymbolic_agent",
            "neuro_simbolico",
            Decision.SEV2_ALTO,
            0.85,
            {"contradictions": [], "uncertain_signals": [], "fired_rules": sev2_rule},
        ),
    )


class TestBayesCannotCorroborateItself(unittest.TestCase):
    def setUp(self) -> None:
        self.coordinator = ConflictCoordinator([_UnusedAgent()])

    def test_sole_bayesian_sev1_vote_does_not_escalate_over_three_sev2_votes(self) -> None:
        votes = _votes(
            bayes_decision=Decision.SEV1_CRITICO,
            bayes_confidence=0.6,
            bayes_posterior={"SEV1": 0.6, "SEV2": 0.3, "SEV3": 0.1},
            llm_decision=Decision.SEV2_ALTO,
        )

        result = self.coordinator.coordinate("BAYES-ALONE", votes)

        self.assertNotEqual(result.final_decision, Decision.SEV1_CRITICO)
        self.assertEqual(result.final_decision, Decision.SEV2_ALTO)

    def test_independent_sev1_vote_with_bayesian_support_still_escalates(self) -> None:
        votes = _votes(
            bayes_decision=Decision.SEV2_ALTO,
            bayes_confidence=0.58,
            bayes_posterior={"SEV1": 0.40, "SEV2": 0.58, "SEV3": 0.02},
            llm_decision=Decision.SEV1_CRITICO,
        )

        result = self.coordinator.coordinate("INDEPENDENT-SEV1", votes)

        self.assertEqual(result.final_decision, Decision.SEV1_CRITICO)


class TestInvalidSectionPenaltyNeverRaisesConfidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.protocol = load_protocol(PROTOCOL_V2)

    def _verify(self, decision: str, confidence: float, sections: list[str]) -> Any:
        payload = {
            "decision": decision,
            "confidence": confidence,
            "cited_sections": sections,
            "rationale": "test",
            "uncertainty_notes": [],
        }
        return verify_triage_payload(payload, self.protocol)

    def test_invalid_section_never_increases_confidence(self) -> None:
        for initial in (0.0, 0.1, 0.25, 0.9):
            with self.subTest(initial=initial):
                verified = self._verify("SEV2_ALTO", initial, ["SEC-2.1", "SEC-9.9"])
                self.assertLessEqual(verified.confidence, initial)
                self.assertEqual(verified.decision, Decision.SEV2_ALTO)
                self.assertIn("SEC-9.9", verified.invalid_sections_removed)

    def test_invalid_section_still_penalizes_high_confidence(self) -> None:
        verified = self._verify("SEV2_ALTO", 0.9, ["SEC-2.1", "SEC-9.9"])
        self.assertLess(verified.confidence, 0.9)

    def test_valid_sections_alone_keep_low_confidence_unchanged(self) -> None:
        verified = self._verify("SEV2_ALTO", 0.1, ["SEC-2.1"])
        self.assertAlmostEqual(verified.confidence, 0.1)

    def test_invalid_decision_fallback_does_not_raise_low_confidence(self) -> None:
        verified = self._verify("SEV9_INEXISTENTE", 0.1, ["SEC-2.1", "SEC-9.9"])
        self.assertEqual(verified.decision, Decision.ABSTER_COLETAR_DADOS)
        self.assertLessEqual(verified.confidence, 0.1)


class TestExperimentReportsProviderFailures(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.protocol = load_protocol(PROTOCOL_V2)
        cls.cases = load_runtime_cases(CASES_V2)[:2]
        cls.truth = load_evaluation_truth(CASES_V2)

    def test_api_marks_partial_status_and_lists_failed_agents(self) -> None:
        results = run_full_experiment(
            cases=self.cases,
            truth=self.truth,
            protocol=self.protocol,
            provider=_UnavailableProvider(),
        )

        self.assertEqual(results.get("status"), PARTIAL)
        failures = {
            (item["case_id"], item["agent_id"]) for item in results.get("provider_failures", [])
        }
        expected = {(case.case_id, agent) for case in self.cases for agent in NEURAL_AGENTS}
        self.assertEqual(failures, expected)

    def test_api_marks_complete_fixture_run_without_failures(self) -> None:
        results = run_full_experiment(
            cases=self.cases,
            truth=self.truth,
            protocol=self.protocol,
            provider=FixtureLLMProvider(FIXTURES),
        )

        self.assertEqual(results.get("status"), "complete")
        self.assertEqual(results.get("provider_failures"), [])

    def test_stored_report_without_status_still_renders_without_partial_banner(self) -> None:
        stored = (
            REPO_ROOT
            / "results/recording_readiness_codex_2026-11-28/development/repetition_01"
            / "experiment_results.json"
        )
        report = json.loads(stored.read_text(encoding="utf-8"))
        report.pop("status", None)

        markdown = render_experiment_markdown(report)

        self.assertIn("CASE-06", markdown)
        self.assertNotIn(PARTIAL, markdown)


class TestExperimentCLIWithUnavailableExternalProvider(unittest.TestCase):
    def _run_experiment(
        self, mode: str, output_dir: Path, extra_path: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT / "src")
        if extra_path is not None:
            env["PATH"] = str(extra_path) + os.pathsep + env.get("PATH", "")
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "ia_quatro_paradigmas",
                "experiment",
                "--mode",
                mode,
                "--spec-version",
                "v2",
                "--output-dir",
                str(output_dir),
            ],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_failing_claude_executable_yields_partial_report_and_nonzero_exit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temporary = Path(directory)
            executable_dir = temporary / "bin"
            executable_dir.mkdir()
            call_log = temporary / "calls.txt"
            fake_cli = executable_dir / "claude"
            fake_cli.write_text(
                "#!/usr/bin/env python3\n"
                "import sys\n"
                f"with open({str(call_log)!r}, 'a') as log:\n"
                "    log.write('invoked\\n')\n"
                "sys.exit(1)\n"
            )
            fake_cli.chmod(0o755)
            output = temporary / "partial_run"

            proc = self._run_experiment("claude", output, extra_path=executable_dir)

            self.assertTrue(call_log.exists(), "fake external CLI was never invoked")
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn(PARTIAL, proc.stdout + proc.stderr)
            report = json.loads((output / "experiment_results.json").read_text())
            self.assertEqual(report.get("status"), PARTIAL)
            case_ids = [case.case_id for case in load_runtime_cases(CASES_V2)]
            failures = {
                (item["case_id"], item["agent_id"]) for item in report.get("provider_failures", [])
            }
            self.assertEqual(
                failures, {(case_id, agent) for case_id in case_ids for agent in NEURAL_AGENTS}
            )
            markdown = (output / "experiment_summary.md").read_text()
            self.assertIn(PARTIAL, markdown)

    def test_complete_fixture_experiment_still_succeeds(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "fixture_run"

            proc = self._run_experiment("fixture", output)

            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads((output / "experiment_results.json").read_text())
            self.assertEqual(report.get("status"), "complete")
            self.assertEqual(report.get("provider_failures"), [])
            self.assertNotIn(PARTIAL, (output / "experiment_summary.md").read_text())


if __name__ == "__main__":
    unittest.main()
