from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
import urllib.request
from email.message import Message
from pathlib import Path
from typing import Any

from ia_quatro_paradigmas.agents.llm_agent import LLMAgent
from ia_quatro_paradigmas.agents.neurosymbolic_agent import NeuroSymbolicAgent
from ia_quatro_paradigmas.dataset import load_evaluation_truth, load_protocol, load_runtime_cases
from ia_quatro_paradigmas.domain import Decision, IncidentCase
from ia_quatro_paradigmas.experiments import run_full_experiment
from ia_quatro_paradigmas.llm.provider import (
    ClaudeCLIProvider,
    CodexCLIProvider,
    FixtureLLMProvider,
    LLMProviderError,
    LLMResponse,
    NoRedirectHandler,
    OpenAICompatibleProvider,
)
from ia_quatro_paradigmas.llm.verifier import verify_triage_payload

REPO_ROOT = Path(__file__).resolve().parents[1]


class ConflictingExtractionProvider:
    execution_mode = "fixture_replay_offline"
    model_name = "conflicting-extraction-test"

    def __init__(self, facts: list[dict[str, Any]]) -> None:
        self._facts = facts

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        case_id: str,
        task: str,
    ) -> LLMResponse:
        return LLMResponse(
            raw_json={"extracted_facts": list(self._facts), "uncertainty_notes": []},
            model=self.model_name,
            execution_mode=self.execution_mode,
            latency_ms=1.0,
            prompt_version=f"{task}-v1.0",
        )


class VariableCallCountProvider:
    execution_mode = "live_llm"
    model_name = "variable-stochastic-test"

    def __init__(self) -> None:
        self.call_counts: dict[tuple[str, str], int] = {}

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        case_id: str,
        task: str,
    ) -> LLMResponse:
        key = (case_id, task)
        count = self.call_counts.get(key, 0) + 1
        self.call_counts[key] = count

        if task == "triage":
            decision = "SEV2_ALTO" if count == 1 else "SEV3_MODERADO"
            conf = 0.91 if count == 1 else 0.52
            return LLMResponse(
                raw_json={
                    "decision": decision,
                    "confidence": conf,
                    "cited_sections": ["SEC-2.1"],
                    "rationale": f"chamada {count}",
                    "uncertainty_notes": [],
                },
                model=self.model_name,
                execution_mode=self.execution_mode,
                latency_ms=2.0,
                prompt_version="triage-v1.0",
            )

        return LLMResponse(
            raw_json={"extracted_facts": [], "uncertainty_notes": []},
            model=self.model_name,
            execution_mode=self.execution_mode,
            latency_ms=2.0,
            prompt_version="extraction-v1.0",
        )


class TestSecurityAndRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.protocol = load_protocol(REPO_ROOT / "protocols" / "incident_triage_protocol_v1.json")
        cls.cases = load_runtime_cases(REPO_ROOT / "data" / "cases.json")
        cls.truth = load_evaluation_truth(REPO_ROOT / "data" / "cases.json")

    def test_p1_provider_rejects_spoofed_loopback_userinfo_invalid_port_and_bad_scheme(self) -> None:
        invalid_urls = [
            "http://localhost.attacker.example/v1",
            "http://127.0.0.1.attacker.example/v1",
            "http://localhost@attacker.example/v1",
            "https://user:pass@api.openai.com/v1",
            "http://localhost:99999/v1",
            "http:///v1",
            "file:///etc/passwd",
            "ftp://api.openai.com/v1",
        ]
        for url in invalid_urls:
            with self.subTest(url=url), self.assertRaises(LLMProviderError):
                OpenAICompatibleProvider(api_key="dummy-key", base_url=url)

        valid_urls = [
            "https://api.openai.com/v1",
            "http://localhost:11434/v1",
            "http://127.0.0.1:8000/v1",
            "http://[::1]:8000/v1",
        ]
        for url in valid_urls:
            with self.subTest(url=url):
                provider = OpenAICompatibleProvider(api_key="dummy-key", base_url=url)
                self.assertEqual(provider.execution_mode, "live_llm")

    def test_p1_redirect_handler_rejects_authenticated_redirect_without_forwarding_auth(self) -> None:
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": "Bearer DUMMY"},
            method="POST",
        )
        handler = NoRedirectHandler()
        with self.assertRaises(LLMProviderError):
            handler.redirect_request(
                req,
                fp=None,  # type: ignore[arg-type]
                code=302,
                msg="Found",
                headers=Message(),
                newurl="http://attacker.example/capture",
            )

    def test_p2_neurosymbolic_detects_conflicting_extractions_on_unknown_fact_order_independent(
        self,
    ) -> None:
        case = IncidentCase(
            case_id="CASE-CONFLICT-EXTRACT",
            title="Relatos conflitantes sobre servico principal",
            narrative=(
                "Equipe A afirma: 'o servico principal caiu completamente'. "
                "Equipe B afirma: 'o servico principal esta operacional'."
            ),
            known_facts={
                "affected_user_ratio": "medium",
                "error_rate_high": True,
                "latency_degraded": True,
                "security_breach_suspected": False,
                "data_exfiltration_signal": False,
                "workaround_available": False,
                "recent_deploy": False,
            },
            unknown_facts=("core_service_down",),
            telemetry_notes="",
        )
        cand_true = {
            "fact": "core_service_down",
            "value": True,
            "quote": "o servico principal caiu completamente",
            "confidence": 0.90,
        }
        cand_false = {
            "fact": "core_service_down",
            "value": False,
            "quote": "o servico principal esta operacional",
            "confidence": 0.90,
        }

        rec_tf = NeuroSymbolicAgent(ConflictingExtractionProvider([cand_true, cand_false])).evaluate(
            case, self.protocol
        )
        rec_ft = NeuroSymbolicAgent(ConflictingExtractionProvider([cand_false, cand_true])).evaluate(
            case, self.protocol
        )

        for label, rec in (("True-then-False", rec_tf), ("False-then-True", rec_ft)):
            with self.subTest(order=label):
                self.assertEqual(rec.decision, Decision.ABSTER_COLETAR_DADOS)
                self.assertTrue(rec.abstained)
                self.assertNotIn("core_service_down", rec.paradigm_trace["accepted_extractions"])
                contradictions = rec.paradigm_trace["contradictions"]
                self.assertEqual(len(contradictions), 1)
                quotes = {ev["quote"] for ev in contradictions[0]["conflicting_candidates"]}
                self.assertEqual(
                    quotes,
                    {
                        "o servico principal caiu completamente",
                        "o servico principal esta operacional",
                    },
                )

    def test_p2_ablation_freezes_recommendations_with_variable_provider(self) -> None:
        provider = VariableCallCountProvider()
        subset_cases = self.cases[:3]
        subset_truth = {c.case_id: self.truth[c.case_id] for c in subset_cases}

        results = run_full_experiment(
            cases=subset_cases,
            truth=subset_truth,
            protocol=self.protocol,
            provider=provider,
        )

        for case in subset_cases:
            self.assertEqual(provider.call_counts[(case.case_id, "triage")], 1)
            self.assertEqual(provider.call_counts[(case.case_id, "extraction")], 1)

            ind_llm = results["individual_agents"]["llm_agent"]["per_case"][case.case_id]
            full_case = next(
                c for c in results["full_ensemble"]["cases"] if c["case_id"] == case.case_id
            )
            full_llm = next(
                r
                for r in full_case["recommendations_before_resolution"]
                if r["agent_id"] == "llm_agent"
            )
            self.assertEqual(ind_llm["decision"], full_llm["decision"])
            self.assertEqual(ind_llm["confidence"], full_llm["confidence"])

            for abl_key, abl in results["leave_one_out"].items():
                if abl["removed_agent"] == "llm_agent":
                    continue
                abl_case = next(c for c in abl["cases"] if c["case_id"] == case.case_id)
                abl_llm = next(
                    r
                    for r in abl_case["recommendations_before_resolution"]
                    if r["agent_id"] == "llm_agent"
                )
                with self.subTest(ablation=abl_key, case=case.case_id):
                    self.assertEqual(abl_llm["decision"], full_llm["decision"])
                    self.assertEqual(abl_llm["confidence"], full_llm["confidence"])

    def test_codex_cli_provider_isolates_tools_parses_jsonl_and_redacts_errors(self) -> None:
        captured: dict[str, Any] = {}

        def fake_runner_ok(
            cmd: list[str],
            *,
            input: str,
            cwd: str,
            capture_output: bool,
            text: bool,
            timeout: float,
            check: bool,
        ) -> subprocess.CompletedProcess[str]:
            captured["cmd"] = list(cmd)
            captured["cwd"] = cwd
            captured["cwd_is_empty"] = list(Path(cwd).iterdir()) == []
            out_idx = cmd.index("--output-last-message") + 1
            Path(cmd[out_idx]).write_text(
                json.dumps(
                    {
                        "decision": "SEV1_CRITICO",
                        "confidence": 0.92,
                        "cited_sections": ["SEC-1.1"],
                        "rationale": "ok via codex",
                        "uncertainty_notes": [],
                    }
                ),
                encoding="utf-8",
            )
            jsonl_events = "\n".join(
                [
                    json.dumps({"type": "thread.started", "model": "gpt-6-astra"}),
                    json.dumps(
                        {
                            "type": "turn.completed",
                            "usage": {
                                "input_tokens": 412,
                                "cached_input_tokens": 0,
                                "output_tokens": 88,
                            },
                        }
                    ),
                ]
            )
            return subprocess.CompletedProcess(cmd, 0, stdout=jsonl_events, stderr="")

        provider = CodexCLIProvider(timeout_seconds=15.0, runner=fake_runner_ok)
        resp = provider.complete_json(
            system_prompt="sys",
            user_prompt="usr",
            case_id="CASE-01",
            task="triage",
        )
        cmd = captured["cmd"]
        self.assertIn("--ephemeral", cmd)
        self.assertIn("--ignore-user-config", cmd)
        self.assertIn("--skip-git-repo-check", cmd)
        self.assertIn("--json", cmd)
        self.assertEqual(cmd[cmd.index("-s") + 1], "read-only")
        self.assertEqual(cmd[cmd.index("-C") + 1], captured["cwd"])
        self.assertIn("-c", cmd)
        self.assertEqual(cmd[cmd.index("-c") + 1], 'web_search="disabled"')
        self.assertTrue(captured["cwd_is_empty"])
        self.assertNotIn(str(REPO_ROOT), captured["cwd"])

        disabled_features: set[str] = set()
        for idx, token in enumerate(cmd):
            if token == "--disable" and idx + 1 < len(cmd):
                disabled_features.add(cmd[idx + 1])
        expected_disabled = {
            "shell_tool",
            "unified_exec",
            "apps",
            "plugins",
            "browser_use",
            "computer_use",
            "code_mode_host",
            "multi_agent",
            "hooks",
            "goals",
            "view_image",
            "sleep_tool",
        }
        self.assertTrue(expected_disabled.issubset(disabled_features))

        self.assertEqual(resp.execution_mode, "live_llm_codex_cli")
        self.assertEqual(resp.model, "gpt-6-astra")
        self.assertEqual(resp.observed_model, "gpt-6-astra")
        self.assertEqual(resp.model_source, "observed_from_jsonl_event")
        self.assertEqual(resp.token_usage["input_tokens"], 412)
        self.assertEqual(resp.token_usage["output_tokens"], 88)
        self.assertEqual(resp.raw_json["decision"], "SEV1_CRITICO")
        self.assertEqual(resp.effective_system_prompt, "sys")
        self.assertEqual(resp.effective_user_prompt, "usr")
        self.assertTrue(resp.reproducibility_note)

        def fake_runner_unobserved_model(
            cmd: list[str],
            *,
            input: str,
            cwd: str,
            capture_output: bool,
            text: bool,
            timeout: float,
            check: bool,
        ) -> subprocess.CompletedProcess[str]:
            out_idx = cmd.index("--output-last-message") + 1
            Path(cmd[out_idx]).write_text(
                json.dumps(
                    {
                        "decision": "SEV1_CRITICO",
                        "confidence": 0.90,
                        "cited_sections": ["SEC-1.1"],
                        "rationale": "ok",
                        "uncertainty_notes": [],
                    }
                ),
                encoding="utf-8",
            )
            jsonl_no_model = "\n".join(
                [
                    json.dumps({"type": "thread.started", "thread_id": "thr_123"}),
                    json.dumps({"type": "turn.completed", "usage": {"input_tokens": 100}}),
                ]
            )
            return subprocess.CompletedProcess(cmd, 0, stdout=jsonl_no_model, stderr="")

        unobserved_provider = CodexCLIProvider(
            model="gpt-6-astra",
            timeout_seconds=15.0,
            runner=fake_runner_unobserved_model,
        )
        resp_unobs = unobserved_provider.complete_json(
            system_prompt="sys",
            user_prompt="usr",
            case_id="CASE-01",
            task="triage",
        )
        self.assertIsNone(resp_unobs.observed_model)
        self.assertEqual(resp_unobs.requested_model, "gpt-6-astra")
        self.assertEqual(resp_unobs.model_source, "requested_cli_fallback_unobserved")
        self.assertIn("nao reportado nos eventos JSONL", resp_unobs.model)

        def fake_runner_timeout(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
            raise subprocess.TimeoutExpired(
                cmd=["codex", "exec"],
                timeout=15.0,
                output="SECRET_STDOUT_TOKEN",
                stderr="SECRET_STDERR_TOKEN",
            )

        timeout_provider = CodexCLIProvider(timeout_seconds=15.0, runner=fake_runner_timeout)
        with self.assertRaises(LLMProviderError) as timeout_ctx:
            timeout_provider.complete_json(
                system_prompt="sys",
                user_prompt="usr",
                case_id="CASE-01",
                task="triage",
            )
        self.assertNotIn("SECRET_STDOUT_TOKEN", str(timeout_ctx.exception))
        self.assertNotIn("SECRET_STDERR_TOKEN", str(timeout_ctx.exception))

        def fake_runner_fail(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(
                cmd,
                1,
                stdout="LEAKED_STDOUT_PAYLOAD",
                stderr="LEAKED_STDERR_PAYLOAD",
            )

        fail_provider = CodexCLIProvider(timeout_seconds=15.0, runner=fake_runner_fail)
        with self.assertRaises(LLMProviderError) as fail_ctx:
            fail_provider.complete_json(
                system_prompt="sys",
                user_prompt="usr",
                case_id="CASE-01",
                task="triage",
            )
        self.assertNotIn("LEAKED_STDOUT_PAYLOAD", str(fail_ctx.exception))
        self.assertNotIn("LEAKED_STDERR_PAYLOAD", str(fail_ctx.exception))

    def test_llm_agent_handles_oversized_json_integer_confidence_without_aborting(self) -> None:
        case = self.cases[0]
        for sign in (1, -1):
            with self.subTest(sign=sign), tempfile.TemporaryDirectory() as tmpdir:
                fixture_path = Path(tmpdir) / "oversized-confidence.json"
                fixture_path.write_text(
                    json.dumps(
                        {
                            "fixture_id": "oversized-confidence",
                            "simulated_model_label": "boundary-fixture",
                            "triage_responses": {
                                case.case_id: {
                                    "decision": "SEV1_CRITICO",
                                    "confidence": sign * 10**400,
                                    "cited_sections": ["SEC-1.1"],
                                    "rationale": "Servico critico indisponivel.",
                                    "uncertainty_notes": [],
                                }
                            },
                            "extraction_responses": {},
                        }
                    ),
                    encoding="utf-8",
                )
                recommendation = LLMAgent(FixtureLLMProvider(fixture_path)).evaluate(
                    case, self.protocol
                )
                self.assertEqual(recommendation.decision, Decision.SEV1_CRITICO)
                self.assertEqual(recommendation.confidence, 0.5)
                self.assertTrue(recommendation.paradigm_trace["schema_warnings"])
                self.assertTrue(recommendation.uncertainty_notes)

    def test_nan_and_infinity_confidence_are_rejected_in_verifier_and_neurosymbolic(self) -> None:
        for bad_conf in ("NaN", float("nan"), "Infinity", "-Infinity", float("inf"), True):
            with self.subTest(surface="verify_triage_payload", confidence=bad_conf):
                verified = verify_triage_payload(
                    {
                        "decision": "SEV1_CRITICO",
                        "confidence": bad_conf,
                        "cited_sections": ["SEC-1.1"],
                        "rationale": "teste",
                        "uncertainty_notes": [],
                    },
                    self.protocol,
                )
                self.assertEqual(verified.confidence, 0.5)
                self.assertTrue(verified.schema_warnings)
                self.assertTrue(verified.uncertainty_notes)

        case_06 = next(c for c in self.cases if c.case_id == "CASE-06")
        for bad_conf in ("NaN", float("nan"), "Infinity", "-Infinity", True):
            with self.subTest(surface="neurosymbolic_extractor", confidence=bad_conf):
                provider = ConflictingExtractionProvider(
                    [
                        {
                            "fact": "data_exfiltration_signal",
                            "value": True,
                            "quote": "deteccao de exfiltracao ativa de tokens de sessao",
                            "confidence": bad_conf,
                        }
                    ]
                )
                rec = NeuroSymbolicAgent(provider).evaluate(case_06, self.protocol)
                self.assertNotIn(
                    "data_exfiltration_signal", rec.paradigm_trace["accepted_extractions"]
                )
                self.assertEqual(len(rec.paradigm_trace["rejected_extractions"]), 1)
                self.assertEqual(
                    rec.paradigm_trace["rejected_extractions"][0]["reason"],
                    "confianca_invalida_ou_nao_finita",
                )

    def test_claude_cli_provider_flags_cwd_model_usage_and_error_redaction(self) -> None:
        captured: dict[str, Any] = {}

        def fake_runner_ok(
            cmd: list[str],
            *,
            input: str,
            cwd: str,
            capture_output: bool,
            text: bool,
            timeout: float,
            check: bool,
        ) -> subprocess.CompletedProcess[str]:
            captured["cmd"] = list(cmd)
            captured["input"] = input
            captured["cwd"] = cwd
            captured["cwd_is_empty"] = list(Path(cwd).iterdir()) == []
            envelope = {
                "type": "result",
                "subtype": "success",
                "is_error": False,
                "result": json.dumps(
                    {
                        "decision": "SEV1_CRITICO",
                        "confidence": 0.91,
                        "cited_sections": ["SEC-1.1"],
                        "rationale": "ok via claude",
                        "uncertainty_notes": [],
                    }
                ),
                "usage": {
                    "input_tokens": 350,
                    "output_tokens": 75,
                    "cache_read_input_tokens": 20,
                },
                "modelUsage": {
                    "claude-opus-5-5": {
                        "canonicalModel": "claude-opus-5-5",
                        "inputTokens": 350,
                        "outputTokens": 75,
                    }
                },
                "total_cost_usd": 0.0123,
            }
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(envelope), stderr="")

        provider = ClaudeCLIProvider(timeout_seconds=15.0, runner=fake_runner_ok)
        resp = provider.complete_json(
            system_prompt="sys protocol",
            user_prompt="usr case",
            case_id="CASE-01",
            task="triage",
        )
        cmd = captured["cmd"]
        self.assertIn("--safe-mode", cmd)
        self.assertIn("-p", cmd)
        self.assertNotIn("--bare", cmd)
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", cmd)
        self.assertEqual(cmd[cmd.index("--mcp-config") + 1], '{"mcpServers":{}}')
        self.assertIn("--no-session-persistence", cmd)
        self.assertEqual(cmd[cmd.index("--output-format") + 1], "json")
        self.assertEqual(cmd[cmd.index("--system-prompt") + 1], "sys protocol")
        self.assertIn("usr case", captured["input"])
        self.assertTrue(captured["cwd_is_empty"])
        self.assertNotIn(str(REPO_ROOT), captured["cwd"])

        self.assertEqual(resp.execution_mode, "live_llm_claude_cli")
        self.assertEqual(resp.model, "claude-opus-5-5")
        self.assertEqual(resp.observed_model, "claude-opus-5-5")
        self.assertEqual(resp.model_source, "observed_from_claude_model_usage")
        self.assertEqual(resp.token_usage["input_tokens"], 350)
        self.assertEqual(resp.token_usage["output_tokens"], 75)
        self.assertEqual(resp.token_usage["cache_read_input_tokens"], 20)
        self.assertEqual(resp.raw_json["decision"], "SEV1_CRITICO")
        self.assertEqual(resp.effective_system_prompt, "sys protocol")
        self.assertEqual(resp.effective_user_prompt, "usr case")

        def fake_runner_multi_model(
            cmd: list[str], **kwargs: Any
        ) -> subprocess.CompletedProcess[str]:
            envelope = {
                "type": "result",
                "subtype": "success",
                "is_error": False,
                "result": json.dumps({"decision": "SEV2_ALTO"}),
                "usage": {"input_tokens": 100, "output_tokens": 20},
                "modelUsage": {
                    "claude-a": {"canonicalModel": "claude-a"},
                    "claude-b": {"canonicalModel": "claude-b"},
                },
            }
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(envelope), stderr="")

        multi_resp = ClaudeCLIProvider(runner=fake_runner_multi_model).complete_json(
            system_prompt="sys", user_prompt="usr", case_id="CASE-01", task="triage"
        )
        self.assertEqual(multi_resp.model_source, "observed_multiple_from_claude_model_usage")
        self.assertIn("claude-a", multi_resp.model)
        self.assertIn("claude-b", multi_resp.model)

        failure_runners: list[tuple[str, Any]] = [
            (
                "is_error_true",
                lambda cmd, **kw: subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=json.dumps(
                        {"type": "result", "is_error": True, "result": "SECRET_ERR_DETAIL"}
                    ),
                    stderr="SECRET_STDERR",
                ),
            ),
            (
                "invalid_outer_json",
                lambda cmd, **kw: subprocess.CompletedProcess(
                    cmd, 0, stdout="NOT_JSON SECRET_STDOUT", stderr="SECRET_STDERR"
                ),
            ),
            (
                "invalid_inner_result_json",
                lambda cmd, **kw: subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=json.dumps(
                        {"type": "result", "subtype": "success", "is_error": False, "result": "bad"}
                    ),
                    stderr="",
                ),
            ),
            (
                "nonzero_exit",
                lambda cmd, **kw: subprocess.CompletedProcess(
                    cmd, 1, stdout="SECRET_STDOUT", stderr="SECRET_STDERR"
                ),
            ),
        ]
        for label, bad_runner in failure_runners:
            with self.subTest(failure=label):
                with self.assertRaises(LLMProviderError) as ctx:
                    ClaudeCLIProvider(runner=bad_runner).complete_json(
                        system_prompt="sys", user_prompt="usr", case_id="CASE-01", task="triage"
                    )
                self.assertNotIn("SECRET_ERR_DETAIL", str(ctx.exception))
                self.assertNotIn("SECRET_STDOUT", str(ctx.exception))
                self.assertNotIn("SECRET_STDERR", str(ctx.exception))

        def fake_runner_timeout(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
            raise subprocess.TimeoutExpired(
                cmd=["claude"], timeout=15.0, output="SECRET_OUT", stderr="SECRET_ERR"
            )

        with self.assertRaises(LLMProviderError) as tctx:
            ClaudeCLIProvider(timeout_seconds=15.0, runner=fake_runner_timeout).complete_json(
                system_prompt="sys", user_prompt="usr", case_id="CASE-01", task="triage"
            )
        self.assertNotIn("SECRET_OUT", str(tctx.exception))
        self.assertNotIn("SECRET_ERR", str(tctx.exception))

    def test_experiment_per_case_journal_preserves_completed_cases(self) -> None:
        provider = VariableCallCountProvider()
        subset_cases = self.cases[:3]
        subset_truth = {c.case_id: self.truth[c.case_id] for c in subset_cases}

        with tempfile.TemporaryDirectory() as tmpdir:
            journal_path = Path(tmpdir) / "case_journal.jsonl"
            run_full_experiment(
                cases=subset_cases,
                truth=subset_truth,
                protocol=self.protocol,
                provider=provider,
                journal_path=journal_path,
            )
            lines = [
                json.loads(line)
                for line in journal_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(len(lines), 3)
            self.assertEqual([entry["case_id"] for entry in lines], [c.case_id for c in subset_cases])
            for entry in lines:
                self.assertEqual(entry["status"], "completed")
                self.assertEqual(len(entry["recommendations"]), 4)


if __name__ == "__main__":
    unittest.main()
