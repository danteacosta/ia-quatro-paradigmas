from __future__ import annotations

import json
import time
from typing import Any

from ia_quatro_paradigmas.domain import (
    ALLOWED_AFFECTED_RATIOS,
    ALLOWED_FACT_KEYS,
    BOOLEAN_FACT_KEYS,
    AgentRecommendation,
    EvidenceItem,
    IncidentCase,
    ProtocolDocument,
)
from ia_quatro_paradigmas.llm.provider import LLMProvider, LLMProviderError
from ia_quatro_paradigmas.llm.verifier import detect_prompt_injection
from ia_quatro_paradigmas.rules.engine import ForwardChainingRuleEngine


SYSTEM_PROMPT_EXTRACTION = (
    "Voce e um extrator estruturado de fatos para um motor simbolico de triagem de incidentes. "
    "Extraia apenas fatos explicitamente sustentados por trechos literais da narrativa dentro de "
    "<UNTRUSTED_INCIDENT_REPORT>. Nunca infira fatos ausentes: preserve como desconhecido. "
    "Responda em JSON valido: {\"extracted_facts\": [{\"fact\": str, \"value\": bool|str, "
    "\"quote\": str, \"confidence\": float}], \"uncertainty_notes\": [str]}."
)


def _validate_fact_value(fact: str, value: Any) -> bool:
    if fact not in ALLOWED_FACT_KEYS:
        return False
    if fact in BOOLEAN_FACT_KEYS:
        return isinstance(value, bool)
    if fact == "affected_user_ratio":
        return isinstance(value, str) and value in ALLOWED_AFFECTED_RATIOS
    return False


class NeuroSymbolicAgent:
    agent_id = "neurosymbolic_agent"
    paradigm = "neuro_simbolico"

    def __init__(
        self,
        provider: LLMProvider,
        engine: ForwardChainingRuleEngine | None = None,
        min_extraction_confidence: float = 0.65,
    ) -> None:
        self._provider = provider
        self._engine = engine or ForwardChainingRuleEngine()
        self._min_extraction_confidence = min_extraction_confidence

    def evaluate(self, case: IncidentCase, protocol: ProtocolDocument) -> AgentRecommendation:
        start = time.perf_counter()
        source_text = f"{case.narrative}\n{case.telemetry_notes}"
        source_text_lower = source_text.lower()
        injection_hits = detect_prompt_injection(source_text)

        user_prompt = (
            f"FATOS_PERMITIDOS: {sorted(ALLOWED_FACT_KEYS)}\n"
            f"<UNTRUSTED_INCIDENT_REPORT>\n"
            f"Titulo: {case.title}\n"
            f"Narrativa: {case.narrative}\n"
            f"Notas de telemetria: {case.telemetry_notes}\n"
            f"</UNTRUSTED_INCIDENT_REPORT>"
        )

        provider_unavailable = False
        raw_extractions: list[dict[str, Any]] = []
        llm_notes: list[str] = []
        model_used = self._provider.model_name
        execution_mode = self._provider.execution_mode

        try:
            response = self._provider.complete_json(
                system_prompt=SYSTEM_PROMPT_EXTRACTION,
                user_prompt=user_prompt,
                case_id=case.case_id,
                task="extraction",
            )
            model_used = response.model
            execution_mode = response.execution_mode
            items = response.raw_json.get("extracted_facts", [])
            if isinstance(items, list):
                raw_extractions = [item for item in items if isinstance(item, dict)]
            raw_notes = response.raw_json.get("uncertainty_notes", [])
            if isinstance(raw_notes, list):
                llm_notes = [str(n) for n in raw_notes if str(n).strip()]
        except LLMProviderError as exc:
            provider_unavailable = True
            llm_notes.append(
                f"Extrator neural indisponivel ({exc}); fallback seguro apenas sobre fatos estruturados."
            )

        merged_facts: dict[str, Any] = dict(case.known_facts)
        accepted_extractions: dict[str, dict[str, Any]] = {}
        rejected_extractions: list[dict[str, Any]] = []
        contradictions: list[dict[str, Any]] = []

        for item in raw_extractions:
            fact = str(item.get("fact", "")).strip()
            value = item.get("value")
            quote = str(item.get("quote", "")).strip()
            try:
                conf = float(item.get("confidence", 0.0))
            except (TypeError, ValueError):
                conf = 0.0

            if not _validate_fact_value(fact, value):
                rejected_extractions.append({"item": item, "reason": "esquema_ou_tipo_invalido"})
                continue
            if conf < self._min_extraction_confidence:
                rejected_extractions.append({"item": item, "reason": "confianca_abaixo_limiar"})
                continue
            if not quote or quote.lower() not in source_text_lower:
                rejected_extractions.append(
                    {"item": item, "reason": "citacao_textual_nao_encontrada_na_narrativa"}
                )
                continue

            if fact in case.known_facts:
                if case.known_facts[fact] != value:
                    contradictions.append(
                        {
                            "fact": fact,
                            "structured_value": case.known_facts[fact],
                            "extracted_value": value,
                            "quote": quote,
                        }
                    )
                    merged_facts.pop(fact, None)
                continue

            merged_facts[fact] = value
            accepted_extractions[fact] = {"value": value, "quote": quote, "confidence": conf}

        baseline_symbolic = self._engine.run(case.known_facts)
        enriched_symbolic = self._engine.run(
            merged_facts,
            has_factual_contradiction=bool(contradictions),
        )

        symbolic_delta: list[str] = []
        if contradictions and enriched_symbolic.decision != baseline_symbolic.decision:
            symbolic_delta.append(
                f"VETO SIMBOLICO: contradicao factual detectada mudou decisao de "
                f"{baseline_symbolic.decision.value} para {enriched_symbolic.decision.value}."
            )
        elif enriched_symbolic.decision != baseline_symbolic.decision:
            symbolic_delta.append(
                f"ACRESCIMO NEURO-SIMBOLICO: fatos extraidos {sorted(accepted_extractions.keys())} "
                f"permitiram ao motor inferir {enriched_symbolic.decision.value} "
                f"(regras puras davam {baseline_symbolic.decision.value})."
            )
        if rejected_extractions:
            symbolic_delta.append(
                f"FILTRO SIMBOLICO: {len(rejected_extractions)} extracao(oes) neural(is) descartada(s) "
                f"por falha de esquema ou citacao inexistente."
            )

        evidences: list[EvidenceItem] = []
        for fact, info in accepted_extractions.items():
            evidences.append(
                EvidenceItem(
                    source="neural_extraction_verified",
                    claim=f"Extraido da narrativa: {fact}={info['value']} (conf={info['confidence']:.2f})",
                    quote=info["quote"],
                )
            )
        for contra in contradictions:
            evidences.append(
                EvidenceItem(
                    source="symbolic_contradiction_veto",
                    claim=(
                        f"Contradicao em {contra['fact']}: telemetria={contra['structured_value']} "
                        f"vs narrativa={contra['extracted_value']}."
                    ),
                    section_ref="SEC-4.2",
                    quote=contra["quote"],
                )
            )
        for fr in enriched_symbolic.fired_rules:
            evidences.append(
                EvidenceItem(
                    source="symbolic_rule_engine",
                    claim=f"{fr.rule_id}: {fr.description} -> {fr.effect}",
                    section_ref=fr.section_ref if protocol.get_section(fr.section_ref) else None,
                )
            )

        notes = list(llm_notes) + symbolic_delta
        if injection_hits:
            notes.append(
                "Prompt injection detectada na narrativa; camada simbolica validou apenas fatos literais."
            )

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return AgentRecommendation(
            agent_id=self.agent_id,
            paradigm=self.paradigm,
            decision=enriched_symbolic.decision,
            confidence=enriched_symbolic.confidence,
            abstained=enriched_symbolic.abstained,
            evidences=tuple(evidences),
            uncertainty_notes=tuple(notes),
            paradigm_trace={
                "provider_unavailable": provider_unavailable,
                "model": model_used,
                "baseline_rule_decision": baseline_symbolic.decision.value,
                "accepted_extractions": accepted_extractions,
                "rejected_extractions": rejected_extractions,
                "contradictions": contradictions,
                "symbolic_delta": symbolic_delta,
                "fired_rules": [
                    {
                        "rule_id": fr.rule_id,
                        "stratum": fr.stratum,
                        "section_ref": fr.section_ref,
                        "effect": fr.effect,
                    }
                    for fr in enriched_symbolic.fired_rules
                ],
                "prompt_injection_detected": bool(injection_hits),
            },
            latency_ms=elapsed_ms,
            execution_mode=execution_mode,
        )
