from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ia_quatro_paradigmas.agents.bayesian_agent import BayesianNetworkAgent
from ia_quatro_paradigmas.agents.llm_agent import LLMAgent
from ia_quatro_paradigmas.agents.neurosymbolic_agent import NeuroSymbolicAgent
from ia_quatro_paradigmas.agents.rule_agent import RuleBasedAgent
from ia_quatro_paradigmas.coordinator import ConflictCoordinator, TriageAgent
from ia_quatro_paradigmas.domain import (
    AgentRecommendation,
    CoordinationResult,
    Decision,
    EvaluationTruth,
    IncidentCase,
    ProtocolDocument,
)
from ia_quatro_paradigmas.llm.provider import LLMProvider

STATUS_COMPLETE = "complete"
STATUS_PARTIAL = "partial_due_provider_failure"


def build_all_agents(provider: LLMProvider) -> list[TriageAgent]:
    return [
        RuleBasedAgent(),
        BayesianNetworkAgent(),
        LLMAgent(provider),
        NeuroSymbolicAgent(provider),
    ]


def _evaluate_ensemble_from_frozen(
    agents: list[TriageAgent],
    cases: list[IncidentCase],
    truth: dict[str, EvaluationTruth],
    frozen_by_case: dict[str, dict[str, AgentRecommendation]],
    baseline_decisions: dict[str, str] | None = None,
) -> dict[str, Any]:
    coordinator = ConflictCoordinator(agents)
    per_case: list[dict[str, Any]] = []
    correct = 0
    abstentions = 0
    action_conflicts = 0
    any_disagreements = 0
    decision_changes = 0
    changed_case_ids: list[str] = []
    total_latency_ms = 0.0

    for case in cases:
        recs = tuple(frozen_by_case[case.case_id][agent.agent_id] for agent in agents)
        result: CoordinationResult = coordinator.coordinate(case.case_id, recs)
        expected = truth[case.case_id].expected_decision
        is_correct = result.final_decision == expected
        if is_correct:
            correct += 1
        if result.final_decision == Decision.ABSTER_COLETAR_DADOS:
            abstentions += 1
        if result.has_action_conflict:
            action_conflicts += 1
        if result.has_any_disagreement:
            any_disagreements += 1
        if (
            baseline_decisions is not None
            and baseline_decisions[case.case_id] != result.final_decision.value
        ):
            decision_changes += 1
            changed_case_ids.append(case.case_id)

        case_latency = sum(rec.latency_ms for rec in result.recommendations)
        total_latency_ms += case_latency

        row = result.to_dict()
        row["expected_decision"] = expected.value
        row["difficulty"] = truth[case.case_id].difficulty
        row["correct"] = is_correct
        per_case.append(row)

    n = len(cases)
    return {
        "active_agents": [a.agent_id for a in agents],
        "correct": correct,
        "total": n,
        "accuracy": round(correct / n, 4) if n else 0.0,
        "abstentions": abstentions,
        "abstention_rate": round(abstentions / n, 4) if n else 0.0,
        "action_conflicts": action_conflicts,
        "any_disagreements": any_disagreements,
        "decision_changes_vs_full": decision_changes,
        "changed_case_ids": changed_case_ids,
        "reused_sum_latency_ms": round(total_latency_ms / n, 3) if n else 0.0,
        "latency_measurement_note": (
            "Soma estimada/reaproveitada das latencias individuais congeladas dos agentes retidos "
            "(nao representa medicao de uma nova execucao independente)."
        ),
        "cases": per_case,
    }


def _evaluate_individual_from_frozen(
    agents: list[TriageAgent],
    cases: list[IncidentCase],
    truth: dict[str, EvaluationTruth],
    frozen_by_case: dict[str, dict[str, AgentRecommendation]],
) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for agent in agents:
        correct = 0
        abstentions = 0
        total_latency = 0.0
        per_case: dict[str, dict[str, Any]] = {}
        for case in cases:
            rec = frozen_by_case[case.case_id][agent.agent_id]
            expected = truth[case.case_id].expected_decision
            is_correct = rec.decision == expected
            if is_correct:
                correct += 1
            if rec.abstained:
                abstentions += 1
            total_latency += rec.latency_ms
            per_case[case.case_id] = {
                "decision": rec.decision.value,
                "expected": expected.value,
                "correct": is_correct,
                "confidence": round(rec.confidence, 4),
                "abstained": rec.abstained,
            }
        n = len(cases)
        summary[agent.agent_id] = {
            "paradigm": agent.paradigm,
            "correct": correct,
            "total": n,
            "accuracy": round(correct / n, 4) if n else 0.0,
            "abstentions": abstentions,
            "abstention_rate": round(abstentions / n, 4) if n else 0.0,
            "avg_latency_ms": round(total_latency / n, 3) if n else 0.0,
            "per_case": per_case,
        }
    return summary


def run_full_experiment(
    *,
    cases: list[IncidentCase],
    truth: dict[str, EvaluationTruth],
    protocol: ProtocolDocument,
    provider: LLMProvider,
    journal_path: Path | None = None,
) -> dict[str, Any]:
    agents = build_all_agents(provider)
    frozen_by_case: dict[str, dict[str, AgentRecommendation]] = {}
    provider_failures: list[dict[str, str]] = []
    if journal_path is not None:
        journal_path.parent.mkdir(parents=True, exist_ok=True)
    for case in cases:
        case_recs = {agent.agent_id: agent.evaluate(case, protocol) for agent in agents}
        frozen_by_case[case.case_id] = case_recs
        provider_failures.extend(
            {"case_id": case.case_id, "agent_id": agent_id}
            for agent_id, rec in case_recs.items()
            if rec.paradigm_trace.get("provider_unavailable")
        )
        if journal_path is not None:
            record = {
                "recorded_at_utc": datetime.now(UTC).isoformat(),
                "case_id": case.case_id,
                "status": "completed",
                "execution_mode": provider.execution_mode,
                "recommendations": {
                    aid: rec.to_dict() for aid, rec in case_recs.items()
                },
            }
            with journal_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                fh.flush()

    individual = _evaluate_individual_from_frozen(agents, cases, truth, frozen_by_case)
    full_ensemble = _evaluate_ensemble_from_frozen(agents, cases, truth, frozen_by_case)
    baseline_decisions = {
        item["case_id"]: item["final_decision"] for item in full_ensemble["cases"]
    }

    leave_one_out: dict[str, Any] = {}
    for removed in agents:
        subset = [a for a in agents if a.agent_id != removed.agent_id]
        key = f"sem_{removed.agent_id}"
        res = _evaluate_ensemble_from_frozen(
            subset,
            cases,
            truth,
            frozen_by_case,
            baseline_decisions=baseline_decisions,
        )
        res["removed_agent"] = removed.agent_id
        res["removed_paradigm"] = removed.paradigm
        res["accuracy_delta_vs_full"] = round(res["accuracy"] - full_ensemble["accuracy"], 4)
        leave_one_out[key] = res

    return {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "protocol_id": f"{protocol.protocol_id}@{protocol.version}",
        "execution_mode": provider.execution_mode,
        "llm_model_label": provider.model_name,
        "is_live_llm_run": provider.execution_mode.startswith("live_llm"),
        "status": STATUS_PARTIAL if provider_failures else STATUS_COMPLETE,
        "provider_failures": provider_failures,
        "frozen_recommendations_per_case": True,
        "dataset_size": len(cases),
        "individual_agents": individual,
        "full_ensemble": full_ensemble,
        "leave_one_out": leave_one_out,
    }


def render_experiment_markdown(results: dict[str, Any]) -> str:
    mode_banner = (
        f"EXECUCAO AO VIVO COM LLM REAL (`{results['execution_mode']}`)"
        if results["is_live_llm_run"]
        else "EXECUCAO OFFLINE COM FIXTURE DETERMINISTICA (`fixture_replay_offline`, NAO E CHAMADA AO VIVO)"
    )
    status = results.get("status")
    status_lines: list[str] = []
    if status == STATUS_PARTIAL:
        failures = results.get("provider_failures") or []
        failed_ids = ", ".join(f"{item['case_id']}/{item['agent_id']}" for item in failures)
        status_lines = [
            (
                f"> **ATENCAO: EXECUCAO PARCIAL (`{STATUS_PARTIAL}`).** O provedor LLM falhou em "
                f"{len(failures)} recomendacao(oes): {failed_ids}. As metricas abaixo descrevem o "
                "comportamento de fallback seguro do sistema, nao uma avaliacao completa e valida "
                "do LLM."
            ),
            "",
        ]
    if status is not None:
        status_lines.append(f"- **Status da execucao:** `{status}`")
    lines = [
        "# Resultados Experimentais e Ablacao Leave-One-Out",
        "",
        *status_lines,
        f"- **Modo de execucao:** {mode_banner}",
        f"- **Modelo / rotulo LLM:** `{results['llm_model_label']}`",
        f"- **Protocolo:** `{results['protocol_id']}`",
        f"- **Total de casos sinteticos:** {results['dataset_size']}",
        (
            f"- **Recomendacoes congeladas na ablacao:** `{results.get('frozen_recommendations_per_case', True)}` "
            "(latencias agregadas nas ablacoes sao somas reaproveitadas dos tempos individuais congelados, nao novas medicoes)"
        ),
        f"- **Gerado em (UTC):** `{results['generated_at_utc']}`",
        "",
        "## 1. Desempenho Individual por Paradigma",
        "",
        "| Agente | Paradigma | Acertos | Acuracia | Abstencoes | Latencia media (ms) |",
        "|---|---|---:|---:|---:|---:|",
    ]

    for agent_id, metrics in results["individual_agents"].items():
        lines.append(
            f"| `{agent_id}` | {metrics['paradigm']} | {metrics['correct']}/{metrics['total']} | "
            f"{metrics['accuracy'] * 100:.1f}% | {metrics['abstentions']} | {metrics['avg_latency_ms']:.3f} |"
        )

    full = results["full_ensemble"]
    lines.extend(
        [
            "",
            "## 2. Sistema Completo vs Ablacao Leave-One-Out",
            "",
            "| Configuracao | Acertos | Acuracia | Delta vs Completo | Abstencoes | Conflitos reais | Mudancas de decisao | Casos alterados |",
            "|---|---:|---:|---:|---:|---:|---:|---|",
            (
                f"| **Completo (4 agentes)** | {full['correct']}/{full['total']} | "
                f"{full['accuracy'] * 100:.1f}% | 0.0 pp | {full['abstentions']} | "
                f"{full['action_conflicts']} | 0 | nenhum |"
            ),
        ]
    )

    for key, abl in results["leave_one_out"].items():
        delta_pp = abl["accuracy_delta_vs_full"] * 100
        changed = ", ".join(abl["changed_case_ids"]) if abl["changed_case_ids"] else "nenhum"
        lines.append(
            f"| `{key}` | {abl['correct']}/{abl['total']} | {abl['accuracy'] * 100:.1f}% | "
            f"{delta_pp:+.1f} pp | {abl['abstentions']} | {abl['action_conflicts']} | "
            f"{abl['decision_changes_vs_full']} | {changed} |"
        )

    lines.extend(
        [
            "",
            "## 3. Matriz de Decisoes por Caso (Sistema Completo)",
            "",
            "| Caso | Categoria | Gabarito | Regras | Bayes | LLM | Neuro-Simb | Final | Conflito | Politica |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
    )

    for item in full["cases"]:
        votes = {
            rec["agent_id"]: rec["decision"] for rec in item["recommendations_before_resolution"]
        }
        conflict_flag = "SIM" if item["has_action_conflict"] else "nao"
        lines.append(
            f"| {item['case_id']} | {item['difficulty']} | `{item['expected_decision']}` | "
            f"`{votes.get('rule_agent', '-')}` | `{votes.get('bayesian_agent', '-')}` | "
            f"`{votes.get('llm_agent', '-')}` | `{votes.get('neurosymbolic_agent', '-')}` | "
            f"**`{item['final_decision']}`** | {conflict_flag} | `{item['resolution_reason']}` |"
        )

    return "\n".join(lines) + "\n"


def save_experiment_artifacts(results: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "experiment_results.json"
    md_path = output_dir / "experiment_summary.md"
    json_path.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(render_experiment_markdown(results), encoding="utf-8")
    return json_path, md_path
