import os
from pathlib import Path
import subprocess
import sys
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]


class TestSmokeCLI(unittest.TestCase):
    def _run_cli(self, *args: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT / "src")
        for key in ("LLM_API_KEY", "OPENAI_API_KEY"):
            env.pop(key, None)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [sys.executable, "-m", "ia_quatro_paradigmas", *args],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_smoke_conflict_case_outputs_all_four_agents_before_resolution(self) -> None:
        proc = self._run_cli("triage", "--case", "CASE-09", "--mode", "fixture")
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        for token in (
            "rule_agent",
            "bayesian_agent",
            "llm_agent",
            "neurosymbolic_agent",
            "neurosymbolic_factual_contradiction_veto",
            "DECISAO FINAL: ABSTER_COLETAR_DADOS",
        ):
            self.assertIn(token, proc.stdout)

    def test_smoke_invalid_case_returns_nonzero_with_helpful_message(self) -> None:
        proc = self._run_cli("triage", "--case", "CASE-999", "--mode", "fixture")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("nao encontrado", proc.stderr)

    def test_smoke_live_mode_without_api_key_fails_cleanly_without_secret_leak(self) -> None:
        proc = self._run_cli("triage", "--case", "CASE-01", "--mode", "live")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("LLM_API_KEY ausente", proc.stderr)

    def test_smoke_live_mode_rejects_insecure_http_remote_base_url(self) -> None:
        proc = self._run_cli(
            "triage",
            "--case",
            "CASE-01",
            "--mode",
            "live",
            extra_env={
                "LLM_API_KEY": "sk-dummy-test-value",
                "LLM_BASE_URL": "http://example.com/v1",
            },
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("https://", proc.stderr)
        self.assertNotIn("sk-dummy-test-value", proc.stderr)
        self.assertNotIn("sk-dummy-test-value", proc.stdout)


if __name__ == "__main__":
    unittest.main()
