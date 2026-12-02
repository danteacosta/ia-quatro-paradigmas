from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestContractExperimentRunner(unittest.TestCase):
    def test_three_repetitions_write_auditable_artifacts_and_refuse_existing_output(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temporary = Path(directory)
            project = temporary / "project"
            project.mkdir()
            for name in ("src", "data", "protocols", "scripts"):
                shutil.copytree(
                    REPO_ROOT / name,
                    project / name,
                    ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"),
                )
            verification = project / "docs/verification"
            verification.mkdir(parents=True)
            shutil.copyfile(
                REPO_ROOT / "docs/verification/contract-v3-grading-protocol.md",
                verification / "contract-v3-grading-protocol.md",
            )
            executable_dir = temporary / "bin"
            executable_dir.mkdir()
            fake_cli = executable_dir / "claude"
            fake_cli.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "from pathlib import Path\n"
                "system = sys.argv[sys.argv.index('--system-prompt') + 1]\n"
                "payload = {'extracted_facts': [], 'uncertainty_notes': []}\n"
                "if 'extracted_facts' not in system:\n"
                "    payload = {'decision': 'ABSTER_COLETAR_DADOS', 'confidence': 0.5, "
                "'cited_sections': ['SEC-4.1'], 'rationale': 'External CLI fixture', "
                "'uncertainty_notes': []}\n"
                "with Path(os.environ['COURSEWORK_FAKE_CALL_LOG']).open('a') as log:\n"
                "    log.write('invoked\\n')\n"
                "if os.environ.get('COURSEWORK_FORCE_CLI_ERROR'):\n"
                "    sys.exit(1)\n"
                "if os.environ.get('COURSEWORK_TAMPER_GRADING'):\n"
                "    count = len(Path(os.environ['COURSEWORK_FAKE_CALL_LOG']).read_text().splitlines())\n"
                "    if count == int(os.environ['COURSEWORK_TAMPER_AFTER']):\n"
                "        target = Path(os.environ['COURSEWORK_TAMPER_GRADING'])\n"
                "        target.write_text(target.read_text() + '\\nChanged criteria.\\n')\n"
                "print(json.dumps({'type': 'result', 'subtype': 'success', "
                "'is_error': False, 'result': json.dumps(payload), "
                "'modelUsage': {'fake-contract-test-model': {}}, 'usage': {}}))\n"
            )
            fake_cli.chmod(0o755)
            call_log = temporary / "calls.txt"
            environment = dict(os.environ)
            environment.pop("PYTHONPATH", None)
            environment["PATH"] = str(executable_dir) + os.pathsep + environment["PATH"]
            environment["COURSEWORK_FAKE_CALL_LOG"] = str(call_log)
            output = project / "results/test_run"
            command = [
                sys.executable,
                str(project / "scripts/run_contract_v3.py"),
                "--output-dir",
                str(output),
            ]
            result = subprocess.run(
                command, env=environment, capture_output=True, text=True, check=False
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(len(call_log.read_text().splitlines()), 36)
            for number in range(1, 4):
                folder = output / f"repetition_{number:02d}"
                manifest = json.loads((folder / "run_manifest.json").read_text())
                self.assertEqual(manifest["status"], "complete")
                self.assertTrue(manifest["source_unchanged"])
                self.assertEqual(manifest["provider_failures"], [])
                report = json.loads((folder / "experiment_results.json").read_text())
                self.assertEqual(report["dataset_size"], 6)
                for case in report["full_ensemble"]["cases"]:
                    for recommendation in case["recommendations_before_resolution"]:
                        if recommendation["agent_id"] in {"llm_agent", "neurosymbolic_agent"}:
                            self.assertEqual(
                                recommendation["paradigm_trace"]["observed_model"],
                                "fake-contract-test-model",
                            )
            audit = subprocess.run(
                [
                    sys.executable,
                    str(project / "scripts/audit_contract_v3.py"),
                    "--results-dir",
                    str(output),
                ],
                env=environment,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(audit.returncode, 0, audit.stdout + audit.stderr)
            summary = json.loads((output / "summary.json").read_text())
            self.assertEqual(
                summary["aggregate_by_subset"]["fresh_contract"]["raw_typed_schema"]["total"], 12
            )
            repeated = subprocess.run(
                command, env=environment, capture_output=True, text=True, check=False
            )
            self.assertNotEqual(repeated.returncode, 0)
            self.assertEqual(len(call_log.read_text().splitlines()), 36)

            failed_output = project / "results/provider_failed"
            failure_environment = dict(environment)
            failure_environment["COURSEWORK_FORCE_CLI_ERROR"] = "1"
            failed = subprocess.run(
                command[:-1] + [str(failed_output)],
                env=failure_environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(failed.returncode, 0)
            failure_manifest = json.loads(
                (failed_output / "repetition_01/run_manifest.json").read_text()
            )
            self.assertEqual(failure_manifest["status"], "partial_due_provider_failure")
            self.assertNotEqual(failure_manifest["exit_code"], 0)
            self.assertEqual(len(failure_manifest["provider_failures"]), 12)
            focused_ids = [
                entry["input_case"]["case_id"]
                for entry in json.loads(
                    (project / "data/focused_contract_v3.json").read_text()
                )["cases"]
            ]
            self.assertEqual(
                {
                    (item["case_id"], item["agent_id"])
                    for item in failure_manifest["provider_failures"]
                },
                {
                    (case_id, agent)
                    for case_id in focused_ids
                    for agent in ("llm_agent", "neurosymbolic_agent")
                },
            )
            partial_report = json.loads(
                (failed_output / "repetition_01/experiment_results.json").read_text()
            )
            self.assertEqual(partial_report.get("status"), "partial_due_provider_failure")
            self.assertFalse((failed_output / "repetition_02").exists())
            self.assertEqual(len(call_log.read_text().splitlines()), 48)

            tampered_output = project / "results/criteria_changed"
            tamper_environment = dict(environment)
            tamper_environment["COURSEWORK_TAMPER_GRADING"] = str(
                verification / "contract-v3-grading-protocol.md"
            )
            tamper_environment["COURSEWORK_TAMPER_AFTER"] = "60"
            tampered = subprocess.run(
                command[:-1] + [str(tampered_output)],
                env=tamper_environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(tampered.returncode, 0)
            tamper_manifest = json.loads(
                (tampered_output / "repetition_01/run_manifest.json").read_text()
            )
            self.assertEqual(tamper_manifest["status"], "grading_protocol_changed")
            self.assertFalse(tamper_manifest["grading_protocol_unchanged"])
            self.assertFalse((tampered_output / "repetition_02").exists())
            self.assertEqual(len(call_log.read_text().splitlines()), 60)
            changed_audit = subprocess.run(
                [
                    sys.executable,
                    str(project / "scripts/audit_contract_v3.py"),
                    "--results-dir",
                    str(output),
                ],
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(changed_audit.returncode, 0)

    def test_unrelated_cli_failure_without_report_stays_failed_and_stops(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temporary = Path(directory)
            project = temporary / "project"
            project.mkdir()
            for name in ("src", "data", "protocols", "scripts"):
                shutil.copytree(
                    REPO_ROOT / name,
                    project / name,
                    ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"),
                )
            verification = project / "docs/verification"
            verification.mkdir(parents=True)
            shutil.copyfile(
                REPO_ROOT / "docs/verification/contract-v3-grading-protocol.md",
                verification / "contract-v3-grading-protocol.md",
            )
            (project / "protocols/incident_triage_protocol_v2.json").write_text("{not json")
            executable_dir = temporary / "bin"
            executable_dir.mkdir()
            call_log = temporary / "calls.txt"
            fake_cli = executable_dir / "claude"
            fake_cli.write_text(
                "#!/usr/bin/env python3\n"
                f"with open({str(call_log)!r}, 'a') as log:\n"
                "    log.write('invoked\\n')\n"
            )
            fake_cli.chmod(0o755)
            environment = dict(os.environ)
            environment.pop("PYTHONPATH", None)
            environment["PATH"] = str(executable_dir) + os.pathsep + environment["PATH"]
            output = project / "results/unrelated_failure"

            result = subprocess.run(
                [
                    sys.executable,
                    str(project / "scripts/run_contract_v3.py"),
                    "--output-dir",
                    str(output),
                ],
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(call_log.exists())
            manifest = json.loads((output / "repetition_01/run_manifest.json").read_text())
            self.assertEqual(manifest["status"], "failed")
            self.assertNotEqual(manifest["exit_code"], 0)
            self.assertEqual(manifest["provider_failures"], [])
            self.assertFalse((output / "repetition_01/experiment_results.json").exists())
            self.assertFalse((output / "repetition_02").exists())
