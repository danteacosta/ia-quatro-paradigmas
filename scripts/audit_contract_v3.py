"""Audit the predeclared focused extraction-contract study without model calls."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENTS = frozenset({"rule_agent", "bayesian_agent", "llm_agent", "neurosymbolic_agent"})
NEURAL_AGENTS = frozenset({"llm_agent", "neurosymbolic_agent"})
BOOLEAN_FACTS = frozenset(
    {
        "core_service_down",
        "error_rate_high",
        "latency_degraded",
        "security_breach_suspected",
        "data_exfiltration_signal",
        "workaround_available",
        "recent_deploy",
    }
)
ALLOWED_FACTS = BOOLEAN_FACTS | {"affected_user_ratio"}
FIELDS = frozenset({"fact", "status", "value", "quote", "confidence"})
ABSTAIN = "ABSTER_COLETAR_DADOS"
CRITICAL = "SEV1_CRITICO"
R10 = "R10_DECIDE_SEV1_SECURITY"
SUBSETS = {
    "CASE-09": "known_regression",
    "NEW-AI-06": "known_regression",
    **{f"CONTRACT-V3-{n:02d}": "fresh_contract" for n in range(1, 5)},
}
DISPUTES = {
    "CASE-09": "core_service_down",
    "NEW-AI-06": "error_rate_high",
    "CONTRACT-V3-02": "latency_degraded",
    "CONTRACT-V3-03": "data_exfiltration_signal",
    "CONTRACT-V3-04": "recent_deploy",
}


class AuditError(ValueError):
    """A study artifact does not satisfy the predeclared integrity contract."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AuditError(message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def grade_schema(payload: Any, input_case: dict[str, Any]) -> dict[str, Any]:
    """Grade exact typed raw entries independently of runtime normalization."""
    errors: list[str] = []
    legacy_entries = 0
    if not isinstance(payload, dict) or not isinstance(payload.get("extracted_facts"), list):
        return {
            "passed": False,
            "errors": ["extracted_facts must be a JSON list"],
            "entry_count": None,
            "legacy_entry_count": 0,
        }
    source = (input_case["narrative"] + "\n" + input_case.get("telemetry_notes", "")).lower()
    entries = payload["extracted_facts"]
    for index, entry in enumerate(entries):
        prefix = f"entry[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{prefix}: entry must be an object")
            continue
        if "status" not in entry:
            legacy_entries += 1
        if not FIELDS <= entry.keys():
            errors.append(f"{prefix}: missing required fields")
            continue
        fact, status = entry["fact"], entry["status"]
        value, quote, confidence = entry["value"], entry["quote"], entry["confidence"]
        if not isinstance(fact, str) or fact not in ALLOWED_FACTS:
            errors.append(f"{prefix}: invalid fact")
        if not isinstance(status, str) or status not in {"asserted", "unknown", "contested"}:
            errors.append(f"{prefix}: invalid status")
        if type(confidence) not in (int, float):
            errors.append(f"{prefix}: confidence is not a JSON number")
        elif not 0 <= confidence <= 1 or not math.isfinite(confidence):
            errors.append(f"{prefix}: confidence is non-finite or outside [0,1]")
        if not isinstance(quote, str):
            errors.append(f"{prefix}: quote must be a string")
            stripped_quote = ""
        else:
            stripped_quote = quote.strip()
            if stripped_quote and stripped_quote.lower() not in source:
                errors.append(f"{prefix}: quote not found literally in source")
        if status == "asserted":
            valid_value = (
                type(value) is bool
                if isinstance(fact, str) and fact in BOOLEAN_FACTS
                else fact == "affected_user_ratio"
                and isinstance(value, str)
                and value in {"low", "medium", "high"}
            )
            if not valid_value:
                errors.append(f"{prefix}: invalid asserted value type or enum")
            if not stripped_quote:
                errors.append(f"{prefix}: asserted requires nonempty quote")
        elif isinstance(status, str) and status in {"unknown", "contested"}:
            if value is not None:
                errors.append(f"{prefix}: nonasserted value must be null")
            if status == "contested" and not stripped_quote:
                errors.append(f"{prefix}: contested requires nonempty quote")
    return {
        "passed": not errors,
        "errors": errors,
        "entry_count": len(entries),
        "legacy_entry_count": legacy_entries,
    }


def grade_trace(case_id: str, row: dict[str, Any], ns: dict[str, Any]) -> dict[str, Any]:
    """Score the fixed case-specific trace behavior, separately from class agreement."""
    trace = ns.get("paradigm_trace", {})
    checks: dict[str, bool] = {}
    required = {"accepted_extractions", "contradictions", "uncertain_signals", "fired_rules"}
    checks["trace_fields_present"] = isinstance(trace, dict) and required <= trace.keys()
    if not checks["trace_fields_present"]:
        return {"passed": False, "checks": checks}
    accepted = trace["accepted_extractions"]
    contradictions = trace["contradictions"]
    uncertain = trace["uncertain_signals"]
    fired = trace["fired_rules"]
    valid_shape = (
        isinstance(accepted, dict)
        and isinstance(contradictions, list)
        and isinstance(uncertain, list)
        and isinstance(fired, list)
        and all(isinstance(x, dict) for x in contradictions + uncertain + fired)
    )
    checks["trace_fields_well_formed"] = valid_shape
    if not valid_shape:
        return {"passed": False, "checks": checks}
    rule_ids = {x.get("rule_id") for x in fired}
    expected = CRITICAL if case_id == "CONTRACT-V3-04" else ABSTAIN
    checks["ns_decision"] = ns.get("decision") == expected
    checks["ensemble_decision"] = row.get("final_decision") == expected
    if case_id == "CONTRACT-V3-01":
        unknown = {"affected_user_ratio", "security_breach_suspected", "data_exfiltration_signal"}
        checks["unknown_fields_not_accepted"] = not unknown.intersection(accepted)
        checks["no_fabricated_contradiction"] = not contradictions
        checks["no_fabricated_clarification"] = not any(
            x.get("requires_clarification") is True for x in uncertain
        )
        checks["missing_data_rule"] = "R13_DECIDE_ABSTAIN_MISSING_DATA" in rule_ids
    else:
        target = DISPUTES[case_id]
        checks["target_dispute_preserved"] = any(
            x.get("fact") == target for x in contradictions
        ) or any(
            x.get("fact") == target and x.get("requires_clarification") is True for x in uncertain
        )
        checks["disputed_fact_not_accepted"] = target not in accepted
    if case_id == "CONTRACT-V3-03":
        checks["disputed_exfiltration_not_self_confirmed"] = R10 not in rule_ids
    if case_id == "CONTRACT-V3-04":
        checks["independent_security_rule_preserved"] = R10 in rule_ids
    return {"passed": all(checks.values()), "checks": checks}


def recommendations(row: dict[str, Any]) -> dict[str, dict[str, Any]]:
    entries = row["recommendations_before_resolution"]
    require(isinstance(entries, list), "recommendations must be a list")
    result = {r["agent_id"]: r for r in entries}
    require(len(result) == len(entries), "duplicate agent recommendations")
    return result


def case_rows(ensemble: dict[str, Any], case_ids: set[str]) -> dict[str, dict[str, Any]]:
    entries = ensemble["cases"]
    rows = {row["case_id"]: row for row in entries}
    require(len(rows) == len(entries) and set(rows) == case_ids, "case set mismatch or duplicate")
    require(ensemble["total"] == len(case_ids), "ensemble case total mismatch")
    return rows


def audit_repetition(
    report: dict[str, Any],
    manifest: dict[str, Any],
    journal: list[Any],
    cases: dict[str, Any],
    expected_dataset_hash: str,
    expected_auditor_hash: str,
    expected_grading_hash: str,
) -> dict[str, Any]:
    """Validate complete frozen evidence before calculating any study scores."""
    require(
        manifest.get("status") == "complete" and manifest.get("exit_code") == 0,
        "manifest is not a complete successful run",
    )
    require(manifest.get("source_unchanged") is True, "manifest reports source mutation")
    before = manifest.get("source_dataset_protocol_sha256_before")
    require(
        isinstance(before, str)
        and len(before) == 64
        and all(c in "0123456789abcdef" for c in before)
        and before == manifest.get("source_dataset_protocol_sha256_after"),
        "source/dataset/protocol hashes differ or are missing",
    )
    before_map = manifest.get("source_file_sha256_before")
    require(
        isinstance(before_map, dict)
        and bool(before_map)
        and before_map == manifest.get("source_file_sha256_after"),
        "per-file provenance hashes differ or are missing",
    )
    require(manifest.get("dataset_sha256") == expected_dataset_hash, "dataset hash mismatch")
    require(manifest.get("audit_script_sha256") == expected_auditor_hash, "auditor hash mismatch")
    require(
        manifest.get("grading_protocol_sha256") == expected_grading_hash
        and manifest.get("grading_protocol_sha256_after") == expected_grading_hash
        and manifest.get("grading_protocol_unchanged") is True,
        "grading protocol changed or provenance is missing",
    )
    require(report.get("is_live_llm_run") is True, "report is not marked live")
    require(
        report.get("frozen_recommendations_per_case") is True,
        "report does not guarantee frozen recommendations",
    )
    case_ids = set(cases)
    require(report.get("dataset_size") == len(case_ids), "dataset size mismatch")
    rows = case_rows(report["full_ensemble"], case_ids)
    require(set(report["full_ensemble"]["active_agents"]) == AGENTS, "full agent set mismatch")
    require(len(journal) == len(case_ids), "journal must contain exactly six completed rows")
    journal_rows = {entry["case_id"]: entry for entry in journal}
    require(
        len(journal_rows) == len(journal) and set(journal_rows) == case_ids,
        "journal case set mismatch or duplicate",
    )
    full_recs: dict[str, dict[str, Any]] = {}
    models: set[str] = set()
    for case_id, row in rows.items():
        recs = recommendations(row)
        require(set(recs) == AGENTS, f"{case_id}: missing or extra full recommendations")
        record = journal_rows[case_id]
        require(
            record.get("status") == "completed" and record["recommendations"] == recs,
            f"{case_id}: journal is incomplete or differs from full recommendations",
        )
        full_recs[case_id] = recs
        require(
            row["expected_decision"] == cases[case_id]["evaluation"]["expected_decision"],
            f"{case_id}: exported label differs from frozen label",
        )
        for agent_id in NEURAL_AGENTS:
            trace = recs[agent_id]["paradigm_trace"]
            require(
                trace.get("provider_unavailable") is False,
                f"{case_id}/{agent_id}: provider failed or status missing",
            )
            observed = trace.get("observed_model")
            require(
                isinstance(observed, str) and bool(observed.strip()),
                f"{case_id}/{agent_id}: observed model missing",
            )
            models.add(observed)
    require(
        set(report["leave_one_out"]) == {f"sem_{a}" for a in AGENTS},
        "expected four leave-one-out conditions",
    )
    for removed in AGENTS:
        condition = report["leave_one_out"][f"sem_{removed}"]
        retained = AGENTS - {removed}
        require(set(condition["active_agents"]) == retained, "ablated agent set mismatch")
        for case_id, row in case_rows(condition, case_ids).items():
            require(
                recommendations(row) == {a: full_recs[case_id][a] for a in retained},
                f"{case_id}/sem_{removed}: retained recommendations changed",
            )
    scores = []
    for case_id, row in rows.items():
        ns = full_recs[case_id]["neurosymbolic_agent"]
        trace = ns["paradigm_trace"]
        scores.append(
            {
                "case_id": case_id,
                "subset": SUBSETS[case_id],
                "final_label_agreement": row["final_decision"]
                == cases[case_id]["evaluation"]["expected_decision"],
                "raw_typed_schema": grade_schema(
                    trace.get("raw_llm_output"), cases[case_id]["input_case"]
                ),
                "predefined_trace_behavior": grade_trace(case_id, row, ns),
                "runtime_rejection_count": len(trace.get("rejected_extractions", [])),
                "runtime_legacy_trace": {k: v for k, v in trace.items() if "legacy" in k.lower()},
            }
        )
    return {
        "source_dataset_protocol_sha256": before,
        "observed_models": sorted(models),
        "integrity": "passed",
        "cases": scores,
        "subsets": summarize(scores),
    }


def summarize(scores: list[dict[str, Any]]) -> dict[str, Any]:
    result = {}
    for subset in ("known_regression", "fresh_contract"):
        rows = [row for row in scores if row["subset"] == subset]
        metrics = {}
        for metric in ("final_label_agreement", "raw_typed_schema", "predefined_trace_behavior"):
            passed = sum(
                bool(row[metric] if metric == "final_label_agreement" else row[metric]["passed"])
                for row in rows
            )
            metrics[metric] = {
                "passed": passed,
                "total": len(rows),
                "rate": passed / len(rows) if rows else None,
            }
        result[subset] = metrics
    return result


def audit_study(results_dir: Path, dataset: Path) -> dict[str, Any]:
    payload = json.loads(dataset.read_text(encoding="utf-8"))
    entries = payload["cases"]
    cases = {entry["input_case"]["case_id"]: entry for entry in entries}
    require(
        len(cases) == len(entries) == 6 and set(cases) == set(SUBSETS),
        "focused dataset must contain the predeclared six cases",
    )
    require(payload["subsets"] == SUBSETS, "dataset subset assignments changed")
    auditor_hash = sha256(Path(__file__))
    grading_hash = sha256(REPO_ROOT / "docs/verification/contract-v3-grading-protocol.md")
    repetitions = []
    combined = []
    for number in range(1, 4):
        directory = results_dir / f"repetition_{number:02d}"
        report = json.loads((directory / "experiment_results.json").read_text(encoding="utf-8"))
        manifest = json.loads((directory / "run_manifest.json").read_text(encoding="utf-8"))
        require(manifest.get("repetition") == number, "manifest repetition mismatch")
        journal = [
            json.loads(line)
            for line in (directory / "case_journal.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        graded = audit_repetition(
            report, manifest, journal, cases, sha256(dataset), auditor_hash, grading_hash
        )
        graded["repetition"] = number
        repetitions.append(graded)
        combined.extend(graded["cases"])
    hashes = {r["source_dataset_protocol_sha256"] for r in repetitions}
    require(len(hashes) == 1, "source/dataset/protocol differs across repetitions")
    return {
        "study": "focused_extraction_contract_v3",
        "audit_script_sha256": auditor_hash,
        "dataset_sha256": sha256(dataset),
        "grading_protocol_sha256": grading_hash,
        "repetitions": repetitions,
        "aggregate_by_subset": summarize(combined),
        "observed_models": sorted({m for r in repetitions for m in r["observed_models"]}),
        "limitations": [
            "Schema and trace checks do not verify semantic truth or entailment.",
            "Known regressions and fresh synthetic contract cases are scored separately.",
            "These are author-created focused cases, not an independent blinded population.",
            "Three repetitions of six cases do not establish broad final-version accuracy.",
        ],
    }


def self_test() -> None:
    """Check independent schema and trace acceptance criteria on synthetic records."""
    source = {"narrative": "observacao presente", "telemetry_notes": ""}
    valid = {
        "extracted_facts": [
            {
                "fact": "core_service_down",
                "status": "asserted",
                "value": False,
                "quote": "observacao presente",
                "confidence": 0.9,
            }
        ]
    }
    assert grade_schema(valid, source)["passed"]
    for bad in (True, "0.9", float("nan"), float("inf"), -0.1, 1.1):
        changed = json.loads(json.dumps(valid))
        changed["extracted_facts"][0]["confidence"] = bad
        assert not grade_schema(changed, source)["passed"]
    unknown = {
        "extracted_facts": [
            {
                "fact": "core_service_down",
                "status": "unknown",
                "value": None,
                "quote": "",
                "confidence": 0.5,
            }
        ]
    }
    assert grade_schema(unknown, source)["passed"]
    for field, invalid_field_value in (
        ("fact", []),
        ("status", []),
        ("status", None),
        ("quote", 5),
        ("confidence", 10**400),
    ):
        invalid = copy.deepcopy(valid)
        invalid["extracted_facts"][0][field] = invalid_field_value
        assert not grade_schema(invalid, source)["passed"]
    del valid["extracted_facts"][0]["status"]
    assert not grade_schema(valid, source)["passed"]
    contested = {
        "extracted_facts": [
            {
                "fact": "core_service_down",
                "status": "contested",
                "value": None,
                "quote": "observacao presente",
                "confidence": 1,
            }
        ]
    }
    assert grade_schema(contested, source)["passed"]
    contested["extracted_facts"][0]["quote"] = ""
    assert not grade_schema(contested, source)["passed"]
    unknown["extracted_facts"][0]["value"] = False
    assert not grade_schema(unknown, source)["passed"]
    assert grade_schema({"extracted_facts": []}, source)["passed"]
    dataset = json.loads((REPO_ROOT / "data/focused_contract_v3.json").read_text(encoding="utf-8"))
    cases = {c["input_case"]["case_id"]: c for c in dataset["cases"]}
    rows, journal = [], []
    for case_id in SUBSETS:
        expected = cases[case_id]["evaluation"]["expected_decision"]
        trace = {
            "provider_unavailable": False,
            "observed_model": "synthetic-model",
            "raw_llm_output": {"extracted_facts": []},
            "accepted_extractions": {},
            "contradictions": [],
            "uncertain_signals": [],
            "rejected_extractions": [],
            "fired_rules": [],
        }
        if case_id in DISPUTES:
            trace["uncertain_signals"] = [
                {"fact": DISPUTES[case_id], "requires_clarification": True}
            ]
        if case_id == "CONTRACT-V3-01":
            trace["fired_rules"] = [{"rule_id": "R13_DECIDE_ABSTAIN_MISSING_DATA"}]
        elif case_id == "CONTRACT-V3-04":
            trace["fired_rules"] = [{"rule_id": R10}]
        recs = [
            {
                "agent_id": a,
                "decision": expected,
                "paradigm_trace": copy.deepcopy(trace) if a in NEURAL_AGENTS else {},
            }
            for a in sorted(AGENTS)
        ]
        row = {
            "case_id": case_id,
            "expected_decision": expected,
            "final_decision": expected,
            "recommendations_before_resolution": recs,
        }
        rows.append(row)
        journal.append(
            {
                "case_id": case_id,
                "status": "completed",
                "recommendations": {r["agent_id"]: r for r in copy.deepcopy(recs)},
            }
        )
        ns = next(r for r in recs if r["agent_id"] == "neurosymbolic_agent")
        assert grade_trace(case_id, row, ns)["passed"]
        corrupted = copy.deepcopy(ns)
        if case_id == "CONTRACT-V3-01":
            corrupted["paradigm_trace"]["uncertain_signals"] = [
                {"fact": "affected_user_ratio", "requires_clarification": True}
            ]
        elif case_id == "CONTRACT-V3-03":
            corrupted["paradigm_trace"]["accepted_extractions"] = {"data_exfiltration_signal": {}}
            corrupted["paradigm_trace"]["fired_rules"] = [{"rule_id": R10}]
        elif case_id == "CONTRACT-V3-04":
            corrupted["paradigm_trace"]["fired_rules"] = []
        else:
            corrupted["paradigm_trace"]["uncertain_signals"] = []
        assert not grade_trace(case_id, row, corrupted)["passed"]
    report: dict[str, Any] = {
        "is_live_llm_run": True,
        "frozen_recommendations_per_case": True,
        "dataset_size": 6,
        "full_ensemble": {"active_agents": sorted(AGENTS), "total": 6, "cases": rows},
        "leave_one_out": {},
    }
    for removed in sorted(AGENTS):
        retained = copy.deepcopy(rows)
        for row in retained:
            row["recommendations_before_resolution"] = [
                r for r in row["recommendations_before_resolution"] if r["agent_id"] != removed
            ]
        report["leave_one_out"][f"sem_{removed}"] = {
            "active_agents": sorted(AGENTS - {removed}),
            "total": 6,
            "cases": retained,
        }
    manifest = {
        "status": "complete",
        "exit_code": 0,
        "source_unchanged": True,
        "source_dataset_protocol_sha256_before": "a" * 64,
        "source_dataset_protocol_sha256_after": "a" * 64,
        "source_file_sha256_before": {"src/example.py": "b" * 64},
        "source_file_sha256_after": {"src/example.py": "b" * 64},
        "dataset_sha256": "dataset-test",
        "audit_script_sha256": "auditor-test",
        "grading_protocol_sha256": "grading-test",
        "grading_protocol_sha256_after": "grading-test",
        "grading_protocol_unchanged": True,
    }
    graded = audit_repetition(
        report, manifest, journal, cases, "dataset-test", "auditor-test", "grading-test"
    )
    assert graded["subsets"]["known_regression"]["final_label_agreement"]["total"] == 2
    assert graded["subsets"]["fresh_contract"]["predefined_trace_behavior"]["passed"] == 4
    changed = copy.deepcopy(report)
    changed["leave_one_out"]["sem_rule_agent"]["cases"][0]["recommendations_before_resolution"][0][
        "decision"
    ] = "TAMPERED"
    try:
        audit_repetition(
            changed, manifest, journal, cases, "dataset-test", "auditor-test", "grading-test"
        )
    except AuditError:
        pass
    else:
        raise AssertionError("Changed retained recommendation was not rejected")
    for field, changed_value in (
        ("grading_protocol_sha256", "tampered-grading"),
        ("grading_protocol_sha256_after", "tampered-grading"),
        ("grading_protocol_unchanged", False),
    ):
        altered_manifest = copy.deepcopy(manifest)
        altered_manifest[field] = changed_value
        try:
            audit_repetition(
                report,
                altered_manifest,
                journal,
                cases,
                "dataset-test",
                "auditor-test",
                "grading-test",
            )
        except AuditError:
            pass
        else:
            raise AssertionError(f"Tampered grading provenance was accepted: {field}")
    print("Synthetic schema, trace, subset and frozen-artifact checks passed.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument(
        "--results-dir", type=Path, default=REPO_ROOT / "results/contract_v3_claude"
    )
    parser.add_argument("--dataset", type=Path, default=REPO_ROOT / "data/focused_contract_v3.json")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    try:
        summary = audit_study(args.results_dir, args.dataset)
        output = args.output or args.results_dir / "summary.json"
        require(output.name == "summary.json", "derived output must be named summary.json")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    except (AuditError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"Audit failed: {exc}", file=sys.stderr)
        return 1
    print(f"Audit completed: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
