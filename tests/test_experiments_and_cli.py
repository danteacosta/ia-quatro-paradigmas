import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]


class TestExperimentsAndCLI(unittest.TestCase):
    def test_cli_triage_single_case_runs_end_to_end(self) -> None:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT / "src")
        proc = subprocess.run(
            [sys.executable, "-m", "ia_quatro_paradigmas", "triage", "--case", "CASE-06", "--mode", "fixture"],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("CASE-06", proc.stdout)
        self.assertIn("SEV1_CRITICO", proc.stdout)
        self.assertIn("fixture_replay_offline", proc.stdout)

    def test_cli_experiment_generates_full_and_four_leave_one_out_ablations(self) -> None:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT / "src")
        with tempfile.TemporaryDirectory() as tmpdir:
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "ia_quatro_paradigmas",
                    "experiment",
                    "--mode",
                    "fixture",
                    "--output-dir",
                    tmpdir,
                ],
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            json_path = Path(tmpdir) / "experiment_results.json"
            md_path = Path(tmpdir) / "experiment_summary.md"
            self.assertTrue(json_path.exists())
            self.assertTrue(md_path.exists())

            data = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(data["execution_mode"], "fixture_replay_offline")
            self.assertEqual(data["dataset_size"], 12)
            self.assertEqual(len(data["individual_agents"]), 4)
            self.assertEqual(len(data["leave_one_out"]), 4)
            self.assertGreaterEqual(data["full_ensemble"]["action_conflicts"], 2)


if __name__ == "__main__":
    unittest.main()
