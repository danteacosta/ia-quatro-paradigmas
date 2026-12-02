"""Run three Claude CLI repetitions of the frozen focused contract study."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
PARTIAL_STATUS = "partial_due_provider_failure"


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_inventory() -> dict[str, str]:
    return {
        str(path.relative_to(REPO_ROOT)): file_hash(path)
        for folder in ("src", "data", "protocols")
        for path in sorted((REPO_ROOT / folder).rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


def inventory_hash(inventory: dict[str, str]) -> str:
    digest = hashlib.sha256()
    for name, checksum in sorted(inventory.items()):
        digest.update(name.encode())
        digest.update(checksum.encode())
    return digest.hexdigest()


def utc_now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def provider_failures(report: Any) -> list[dict[str, str]]:
    return [
        {"case_id": row["case_id"], "agent_id": rec["agent_id"]}
        for row in report["full_ensemble"]["cases"]
        for rec in row["recommendations_before_resolution"]
        if rec["paradigm_trace"].get("provider_unavailable")
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    if output.exists():
        parser.error("Choose a new --output-dir; existing study artifacts are preserved.")
    executable = shutil.which("claude")
    if executable is None:
        parser.error("Claude CLI is not on PATH. Install it and authenticate first.")
    dataset = REPO_ROOT / "data/focused_contract_v3.json"
    auditor = REPO_ROOT / "scripts/audit_contract_v3.py"
    grading_protocol = REPO_ROOT / "docs/verification/contract-v3-grading-protocol.md"
    frozen = source_inventory()
    auditor_hash = file_hash(auditor)
    grading_hash = file_hash(grading_protocol)
    runner_hash = file_hash(Path(__file__))
    output.mkdir(parents=True)
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(REPO_ROOT / "src")
    for number in range(1, 4):
        before = source_inventory()
        if (
            before != frozen
            or file_hash(auditor) != auditor_hash
            or file_hash(grading_protocol) != grading_hash
        ):
            print(
                "Inputs or grading criteria changed between repetitions; stopping.", file=sys.stderr
            )
            return 1
        folder = output / f"repetition_{number:02d}"
        folder.mkdir()
        command = [
            sys.executable,
            "-m",
            "ia_quatro_paradigmas",
            "experiment",
            "--mode",
            "claude",
            "--spec-version",
            "v2",
            "--cases",
            str(dataset),
            "--protocol",
            str(REPO_ROOT / "protocols/incident_triage_protocol_v2.json"),
            "--output-dir",
            str(folder),
            "--journal-path",
            str(folder / "case_journal.jsonl"),
        ]
        manifest: dict[str, object] = {
            "study": "focused_contract_v3",
            "repetition": number,
            "command": command,
            "transport": "claude_cli",
            "resolved_claude_executable": executable,
            "requested_model": None,
            "temperature": None,
            "seed": None,
            "started_at_utc": utc_now(),
            "status": "running",
            "dataset_sha256": file_hash(dataset),
            "audit_script_sha256": auditor_hash,
            "runner_sha256": runner_hash,
            "grading_protocol_sha256": grading_hash,
            "hash_algorithm": "SHA256 of sorted relative path plus hex SHA256 per file",
            "source_file_sha256_before": before,
            "source_dataset_protocol_sha256_before": inventory_hash(before),
            "provider_failures": [],
        }
        manifest_path = folder / "run_manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
        print(f"Starting focused repetition {number}/3", flush=True)
        with (folder / "command.log").open("w") as log:
            try:
                completed = subprocess.run(
                    command,
                    cwd=REPO_ROOT,
                    env=environment,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=1800,
                    check=False,
                )
                manifest["exit_code"] = completed.returncode
                manifest["status"] = "failed"
                report_path = folder / "experiment_results.json"
                if completed.returncode == 0:
                    report = json.loads(report_path.read_text())
                    failures = provider_failures(report)
                    manifest["provider_failures"] = failures
                    manifest["status"] = PARTIAL_STATUS if failures else "complete"
                elif report_path.exists():
                    report = json.loads(report_path.read_text())
                    failures = provider_failures(report)
                    if report.get("status") == PARTIAL_STATUS and failures:
                        manifest["provider_failures"] = failures
                        manifest["status"] = PARTIAL_STATUS
            except (subprocess.TimeoutExpired, OSError, ValueError, KeyError) as exc:
                manifest.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        after = source_inventory()
        try:
            grading_after = file_hash(grading_protocol)
        except OSError:
            grading_after = None
        manifest.update(
            finished_at_utc=utc_now(),
            source_file_sha256_after=after,
            source_dataset_protocol_sha256_after=inventory_hash(after),
            source_unchanged=(before == after),
            grading_protocol_sha256_after=grading_after,
            grading_protocol_unchanged=(grading_after == grading_hash),
        )
        if before != after:
            manifest["status"] = "source_changed"
        elif grading_after != grading_hash:
            manifest["status"] = "grading_protocol_changed"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
        print(f"Repetition {number}/3: {manifest['status']}", flush=True)
        if manifest["status"] != "complete":
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
