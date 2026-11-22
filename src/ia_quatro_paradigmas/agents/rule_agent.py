from __future__ import annotations

import time

from ia_quatro_paradigmas.domain import (
    AgentRecommendation,
    EvidenceItem,
    IncidentCase,
    ProtocolDocument,
)
from ia_quatro_paradigmas.rules.engine import ForwardChainingRuleEngine


class RuleBasedAgent:
    agent_id = "rule_agent"
    paradigm = "regras_simbolicas"

    def __init__(self, engine: ForwardChainingRuleEngine | None = None) -> None:
        self._engine = engine or ForwardChainingRuleEngine()

    def evaluate(self, case: IncidentCase, protocol: ProtocolDocument) -> AgentRecommendation:
        start = time.perf_counter()
        result = self._engine.run(case.known_facts)
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        evidences = tuple(
            EvidenceItem(
                source="rule_engine",
                claim=f"{fr.rule_id}: {fr.description} -> {fr.effect}",
                section_ref=fr.section_ref if protocol.get_section(fr.section_ref) else None,
            )
            for fr in result.fired_rules
        )

        uncertainty_notes: list[str] = []
        if result.missing_critical_facts:
            uncertainty_notes.append(
                "Fatos criticos desconhecidos na telemetria estruturada: "
                + ", ".join(result.missing_critical_facts)
            )
        if result.blocked_rules:
            blocked_ids = ", ".join(item["rule_id"] for item in result.blocked_rules)
            uncertainty_notes.append(f"Regras bloqueadas por fatos ausentes: {blocked_ids}")

        return AgentRecommendation(
            agent_id=self.agent_id,
            paradigm=self.paradigm,
            decision=result.decision,
            confidence=result.confidence,
            abstained=result.abstained,
            evidences=evidences,
            uncertainty_notes=tuple(uncertainty_notes),
            paradigm_trace={
                "derived_facts": result.derived_facts,
                "fired_rules": [
                    {
                        "rule_id": fr.rule_id,
                        "stratum": fr.stratum,
                        "section_ref": fr.section_ref,
                        "effect": fr.effect,
                    }
                    for fr in result.fired_rules
                ],
                "blocked_rules": list(result.blocked_rules),
                "missing_critical_facts": list(result.missing_critical_facts),
            },
            latency_ms=elapsed_ms,
            execution_mode="deterministic",
        )
