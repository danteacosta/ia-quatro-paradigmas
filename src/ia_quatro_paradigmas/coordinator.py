from __future__ import annotations

from collections import defaultdict
from typing import Protocol

from ia_quatro_paradigmas.domain import (
    AgentRecommendation,
    CoordinationResult,
    Decision,
    IncidentCase,
    ProtocolDocument,
)

BASE_PARADIGM_WEIGHTS: dict[str, float] = {
    "neuro_simbolico": 1.25,
    "regras_simbolicas": 1.10,
    "rede_bayesiana": 1.00,
    "llm_protocolo": 0.95,
}
SECURITY_SEV1_PREMISES = frozenset({"security_breach_suspected", "data_exfiltration_signal"})


class TriageAgent(Protocol):
    agent_id: str
    paradigm: str

    def evaluate(self, case: IncidentCase, protocol: ProtocolDocument) -> AgentRecommendation: ...


class ConflictCoordinator:
    policy_name = "SafetyFirstEvidenceWeightedPolicy-v3"

    def __init__(self, agents: list[TriageAgent]) -> None:
        if not agents:
            raise ValueError("ConflictCoordinator requer ao menos um agente ativo.")
        self._agents = list(agents)

    def triage(self, case: IncidentCase, protocol: ProtocolDocument) -> CoordinationResult:
        recommendations = tuple(agent.evaluate(case, protocol) for agent in self._agents)
        return self.coordinate(case.case_id, recommendations)

    def coordinate(
        self,
        case_id: str,
        recommendations: tuple[AgentRecommendation, ...],
    ) -> CoordinationResult:
        if not recommendations:
            raise ValueError("ConflictCoordinator requer ao menos uma recomendacao.")

        active_ids = tuple(rec.agent_id for rec in recommendations)
        all_decisions = {rec.decision for rec in recommendations}
        non_abstain_decisions = {
            rec.decision for rec in recommendations if rec.decision != Decision.ABSTER_COLETAR_DADOS
        }
        has_any_disagreement = len(all_decisions) > 1
        has_action_conflict = len(non_abstain_decisions) > 1 or (
            len(non_abstain_decisions) >= 1
            and Decision.ABSTER_COLETAR_DADOS in all_decisions
            and len(recommendations) > 1
        )

        weighted_scores = self._compute_weighted_scores(recommendations)

        if len(all_decisions) == 1:
            only_decision = next(iter(all_decisions))
            return CoordinationResult(
                case_id=case_id,
                final_decision=only_decision,
                has_action_conflict=False,
                has_any_disagreement=False,
                resolution_policy=self.policy_name,
                resolution_reason="unanimous_consensus",
                weighted_scores=weighted_scores,
                recommendations=recommendations,
                active_agents=active_ids,
            )

        ns_contradiction = any(
            bool(rec.paradigm_trace.get("contradictions"))
            for rec in recommendations
            if rec.paradigm == "neuro_simbolico"
        )
        ns_clarification_signal = any(
            any(
                bool(sig.get("requires_clarification"))
                for sig in rec.paradigm_trace.get("uncertain_signals", [])
            )
            for rec in recommendations
            if rec.paradigm == "neuro_simbolico"
        )
        disputed_security_premise = any(
            item.get("fact") in SECURITY_SEV1_PREMISES
            for rec in recommendations
            if rec.paradigm == "neuro_simbolico"
            for item in (
                *rec.paradigm_trace.get("contradictions", []),
                *(
                    sig
                    for sig in rec.paradigm_trace.get("uncertain_signals", [])
                    if sig.get("requires_clarification")
                ),
            )
        )
        confirmed_security_sev1 = not disputed_security_premise and any(
            rec.decision == Decision.SEV1_CRITICO
            and any(
                fr.get("rule_id") == "R10_DECIDE_SEV1_SECURITY"
                for fr in rec.paradigm_trace.get("fired_rules", [])
            )
            for rec in recommendations
        )
        confirmed_outage_sev1_by_ns = any(
            rec.paradigm == "neuro_simbolico"
            and rec.decision == Decision.SEV1_CRITICO
            and any(
                fr.get("rule_id") == "R12_DECIDE_SEV1_OUTAGE"
                for fr in rec.paradigm_trace.get("fired_rules", [])
            )
            for rec in recommendations
        )

        if ns_contradiction and not confirmed_security_sev1:
            return CoordinationResult(
                case_id=case_id,
                final_decision=Decision.ABSTER_COLETAR_DADOS,
                has_action_conflict=has_action_conflict,
                has_any_disagreement=has_any_disagreement,
                resolution_policy=self.policy_name,
                resolution_reason="neurosymbolic_factual_contradiction_veto",
                weighted_scores=weighted_scores,
                recommendations=recommendations,
                active_agents=active_ids,
            )

        if (
            ns_clarification_signal
            and not confirmed_security_sev1
            and not confirmed_outage_sev1_by_ns
        ):
            return CoordinationResult(
                case_id=case_id,
                final_decision=Decision.ABSTER_COLETAR_DADOS,
                has_action_conflict=has_action_conflict,
                has_any_disagreement=has_any_disagreement,
                resolution_policy=self.policy_name,
                resolution_reason="neurosymbolic_uncertain_conflict_clarification",
                weighted_scores=weighted_scores,
                recommendations=recommendations,
                active_agents=active_ids,
            )

        sev1_supporters = [r for r in recommendations if r.decision == Decision.SEV1_CRITICO]
        bayes_sev1_prob = 0.0
        for rec in recommendations:
            if rec.paradigm == "rede_bayesiana":
                bayes_sev1_prob = float(rec.paradigm_trace.get("posterior", {}).get("SEV1", 0.0))

        if len(sev1_supporters) >= 2 or (confirmed_security_sev1 and len(sev1_supporters) >= 1):
            return CoordinationResult(
                case_id=case_id,
                final_decision=Decision.SEV1_CRITICO,
                has_action_conflict=has_action_conflict,
                has_any_disagreement=has_any_disagreement,
                resolution_policy=self.policy_name,
                resolution_reason="safety_first_critical_escalation",
                weighted_scores=weighted_scores,
                recommendations=recommendations,
                active_agents=active_ids,
            )

        if (
            len(sev1_supporters) == 1
            and sev1_supporters[0].paradigm != "rede_bayesiana"
            and bayes_sev1_prob >= 0.35
        ):
            return CoordinationResult(
                case_id=case_id,
                final_decision=Decision.SEV1_CRITICO,
                has_action_conflict=has_action_conflict,
                has_any_disagreement=has_any_disagreement,
                resolution_policy=self.policy_name,
                resolution_reason="safety_first_bayes_corroborated_sev1",
                weighted_scores=weighted_scores,
                recommendations=recommendations,
                active_agents=active_ids,
            )

        ranked = sorted(weighted_scores.items(), key=lambda kv: kv[1], reverse=True)
        top_decision_name, top_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0.0
        total_weight = sum(weighted_scores.values()) or 1.0
        margin = (top_score - second_score) / total_weight

        if margin < 0.08:
            return CoordinationResult(
                case_id=case_id,
                final_decision=Decision.ABSTER_COLETAR_DADOS,
                has_action_conflict=has_action_conflict,
                has_any_disagreement=has_any_disagreement,
                resolution_policy=self.policy_name,
                resolution_reason="unresolved_conflict_tie_abstain",
                weighted_scores=weighted_scores,
                recommendations=recommendations,
                active_agents=active_ids,
            )

        return CoordinationResult(
            case_id=case_id,
            final_decision=Decision(top_decision_name),
            has_action_conflict=has_action_conflict,
            has_any_disagreement=has_any_disagreement,
            resolution_policy=self.policy_name,
            resolution_reason="evidence_weighted_majority",
            weighted_scores=weighted_scores,
            recommendations=recommendations,
            active_agents=active_ids,
        )

    def _compute_weighted_scores(
        self,
        recommendations: tuple[AgentRecommendation, ...],
    ) -> dict[str, float]:
        scores: dict[str, float] = defaultdict(float)
        for rec in recommendations:
            base = BASE_PARADIGM_WEIGHTS.get(rec.paradigm, 1.0)
            grounding_bonus = 1.05 if any(ev.section_ref for ev in rec.evidences) else 0.95
            if rec.paradigm_trace.get("invalid_sections_removed"):
                grounding_bonus *= 0.85
            scores[rec.decision.value] += base * rec.confidence * grounding_bonus
        return dict(scores)
