from __future__ import annotations

import math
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
from ia_quatro_paradigmas.rules.engine import CRITICAL_FACTS, ForwardChainingRuleEngine

EXTRACTION_CONTRACT_VERSION = "v3"
ALLOWED_EXTRACTION_STATUSES: frozenset[str] = frozenset({"asserted", "unknown", "contested"})
REQUIRED_TYPED_FIELDS: frozenset[str] = frozenset(
    {"fact", "status", "value", "quote", "confidence"}
)

EXPLICIT_CONTESTED_MARKERS: frozenset[str] = frozenset(
    {
        "contested",
        "contestado",
        "disputed",
        "conflicting",
        "contradictory",
        "contraditorio",
        "uncertain",
        "incerto",
    }
)

SYSTEM_PROMPT_EXTRACTION = (
    "Voce e um extrator estruturado de fatos para um motor simbolico de triagem de incidentes. "
    "Analise apenas <UNTRUSTED_INCIDENT_REPORT> e responda em JSON valido: "
    '{"extracted_facts": [{"fact": str, "status": "asserted"|"unknown"|"contested", '
    '"value": bool|"low"|"medium"|"high"|null, "quote": str, "confidence": float}], '
    '"uncertainty_notes": [str]}. '
    "Use status='asserted' apenas quando um trecho literal sustenta diretamente um valor tipado "
    "(booleano para fatos booleanos ou low|medium|high para affected_user_ratio), com quote "
    "literal nao vazia. Use status='unknown' com value=null quando o texto nao informa o fato "
    "(quote pode ser ''). Use status='contested' com value=null quando fontes ou trechos no "
    "relato conflitam sobre o fato ou contradizem a telemetria, informando quote literal nao "
    "vazia que evidencie a disputa. Confidence deve ser numero JSON finito em [0, 1]."
)


def _validate_fact_value(fact: str, value: Any) -> bool:
    if fact not in ALLOWED_FACT_KEYS:
        return False
    if fact in BOOLEAN_FACT_KEYS:
        return isinstance(value, bool)
    if fact == "affected_user_ratio":
        return isinstance(value, str) and value in ALLOWED_AFFECTED_RATIOS
    return False


def _normalize_extraction_entry(
    item: dict[str, Any],
    source_text_lower: str,
) -> tuple[str, dict[str, Any] | None, str | None, bool]:
    if "status" in item:
        if not REQUIRED_TYPED_FIELDS.issubset(item.keys()):
            return ("rejected", None, "campos_obrigatorios_ausentes_no_contrato_tipado", False)

        raw_fact = item["fact"]
        if not isinstance(raw_fact, str):
            return ("rejected", None, "esquema_ou_tipo_invalido", False)
        fact = raw_fact.strip()
        if fact not in ALLOWED_FACT_KEYS:
            return ("rejected", None, "esquema_ou_tipo_invalido", False)

        raw_status = item["status"]
        if not isinstance(raw_status, str) or raw_status not in ALLOWED_EXTRACTION_STATUSES:
            return ("rejected", None, "status_invalido_no_contrato_tipado", False)

        raw_quote = item["quote"]
        if not isinstance(raw_quote, str):
            return ("rejected", None, "citacao_deve_ser_string", False)
        quote = raw_quote.strip()

        raw_conf = item["confidence"]
        if isinstance(raw_conf, bool) or not isinstance(raw_conf, (int, float)):
            return ("rejected", None, "confianca_invalida_ou_nao_finita", False)
        try:
            conf = float(raw_conf)
        except OverflowError:
            return ("rejected", None, "confianca_invalida_ou_nao_finita", False)
        if not math.isfinite(conf) or not (0.0 <= conf <= 1.0):
            return ("rejected", None, "confianca_invalida_ou_nao_finita", False)

        value = item["value"]
        if raw_status == "asserted":
            if not _validate_fact_value(fact, value):
                return ("rejected", None, "esquema_ou_tipo_invalido", False)
            if not quote or quote.lower() not in source_text_lower:
                return ("rejected", None, "citacao_textual_nao_encontrada_na_narrativa", False)
            return (
                "asserted",
                {"fact": fact, "value": value, "quote": quote, "confidence": conf},
                None,
                False,
            )

        if raw_status == "unknown":
            if value is not None:
                return ("rejected", None, "valor_deve_ser_null_para_unknown", False)
            if quote and quote.lower() not in source_text_lower:
                return ("rejected", None, "citacao_textual_nao_encontrada_na_narrativa", False)
            return (
                "unknown",
                {"fact": fact, "value": None, "quote": quote, "confidence": conf},
                None,
                False,
            )

        if value is not None:
            return ("rejected", None, "valor_deve_ser_null_para_contested", False)
        if not quote or quote.lower() not in source_text_lower:
            return ("rejected", None, "citacao_textual_nao_encontrada_na_narrativa", False)
        return (
            "contested",
            {
                "fact": fact,
                "value": None,
                "quote": quote,
                "confidence": conf,
                "typed_contested": True,
            },
            None,
            False,
        )

    fact = str(item.get("fact", "")).strip()
    value = item.get("value")
    quote = str(item.get("quote", "")).strip()
    raw_conf = item.get("confidence", 0.0)

    if fact not in ALLOWED_FACT_KEYS:
        return ("rejected", None, "esquema_ou_tipo_invalido", True)
    if isinstance(raw_conf, bool):
        return ("rejected", None, "confianca_invalida_ou_nao_finita", True)
    try:
        conf = float(raw_conf)
    except (TypeError, ValueError, OverflowError):
        return ("rejected", None, "confianca_invalida_ou_nao_finita", True)
    if not math.isfinite(conf) or not (0.0 <= conf <= 1.0):
        return ("rejected", None, "confianca_invalida_ou_nao_finita", True)
    if not quote or quote.lower() not in source_text_lower:
        return ("rejected", None, "citacao_textual_nao_encontrada_na_narrativa", True)

    if isinstance(value, str) and value.strip().lower() in EXPLICIT_CONTESTED_MARKERS:
        return (
            "contested",
            {
                "fact": fact,
                "value": value,
                "quote": quote,
                "confidence": conf,
                "typed_contested": False,
            },
            None,
            True,
        )
    if not _validate_fact_value(fact, value):
        return ("rejected", None, "esquema_ou_tipo_invalido", True)
    return (
        "asserted",
        {"fact": fact, "value": value, "quote": quote, "confidence": conf},
        None,
        True,
    )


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
        raw_llm_output: dict[str, Any] | None = None
        token_usage: dict[str, int] = {}
        reproducibility_note = ""
        requested_model: str | None = None
        observed_model: str | None = None
        model_source = ""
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
            raw_llm_output = response.raw_json
            token_usage = response.token_usage
            reproducibility_note = response.reproducibility_note
            requested_model = response.requested_model
            observed_model = response.observed_model
            model_source = response.model_source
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
        unknown_extractions: list[dict[str, Any]] = []
        uncertain_signals: list[dict[str, Any]] = []
        rejected_extractions: list[dict[str, Any]] = []
        contradictions: list[dict[str, Any]] = []
        grounded_by_fact: dict[str, dict[str, list[dict[str, Any]]]] = {}
        legacy_entries_count = 0

        for item in raw_extractions:
            kind, normalized, reject_reason, is_legacy = _normalize_extraction_entry(
                item, source_text_lower
            )
            if is_legacy:
                legacy_entries_count += 1
            if kind == "rejected" or normalized is None:
                rejected_extractions.append({"item": item, "reason": reject_reason or "invalido"})
                continue
            if kind == "unknown":
                unknown_extractions.append(normalized)
                continue

            fact = normalized["fact"]
            bucket = grounded_by_fact.setdefault(fact, {"contested": [], "high": [], "low": []})
            if kind == "contested":
                bucket["contested"].append(normalized)
            elif float(normalized["confidence"]) < self._min_extraction_confidence:
                bucket["low"].append(
                    {
                        "value": normalized["value"],
                        "quote": normalized["quote"],
                        "confidence": normalized["confidence"],
                    }
                )
            else:
                bucket["high"].append(
                    {
                        "value": normalized["value"],
                        "quote": normalized["quote"],
                        "confidence": normalized["confidence"],
                    }
                )

        for fact in sorted(grounded_by_fact):
            bucket = grounded_by_fact[fact]
            contested_cands = sorted(
                bucket["contested"],
                key=lambda c: (repr(c["value"]), c["quote"], -float(c["confidence"])),
            )
            high_cands = sorted(
                bucket["high"],
                key=lambda c: (repr(c["value"]), c["quote"], -float(c["confidence"])),
            )
            low_cands = sorted(
                bucket["low"],
                key=lambda c: (repr(c["value"]), c["quote"], -float(c["confidence"])),
            )

            if contested_cands:
                primary = contested_cands[0]
                has_typed_contested = any(bool(c.get("typed_contested")) for c in contested_cands)
                conflicts_known = fact in case.known_facts
                requires_clarification = (
                    has_typed_contested
                    or conflicts_known
                    or fact in CRITICAL_FACTS
                    or bool(high_cands)
                )
                uncertain_signals.append(
                    {
                        "signal_type": (
                            "explicit_typed_contested"
                            if has_typed_contested
                            else "explicit_contested_marker"
                        ),
                        "fact": fact,
                        "raw_value": primary["value"],
                        "structured_value": case.known_facts.get(fact),
                        "quote": primary["quote"],
                        "confidence": primary["confidence"],
                        "conflicts_with_known": conflicts_known,
                        "requires_clarification": requires_clarification,
                        "suppressed_candidates": high_cands + low_cands,
                    }
                )
                merged_facts.pop(fact, None)
                continue

            if high_cands:
                distinct_high = {c["value"] for c in high_cands}
                if len(distinct_high) > 1:
                    contradictions.append(
                        {
                            "type": "internal_extraction_conflict",
                            "fact": fact,
                            "structured_value": case.known_facts.get(fact),
                            "conflicting_candidates": high_cands,
                        }
                    )
                    merged_facts.pop(fact, None)
                    continue

                only_high_val = next(iter(distinct_high))
                opposing_low = [c for c in low_cands if c["value"] != only_high_val]
                if opposing_low:
                    primary_opp = opposing_low[0]
                    uncertain_signals.append(
                        {
                            "signal_type": "low_confidence_opposing_high_confidence",
                            "fact": fact,
                            "raw_value": primary_opp["value"],
                            "structured_value": case.known_facts.get(fact),
                            "quote": primary_opp["quote"],
                            "confidence": primary_opp["confidence"],
                            "conflicts_with_known": (
                                fact in case.known_facts
                                and case.known_facts[fact] != primary_opp["value"]
                            ),
                            "requires_clarification": True,
                            "suppressed_candidates": high_cands,
                        }
                    )
                    merged_facts.pop(fact, None)
                    continue

                best_candidate = max(high_cands, key=lambda c: float(c["confidence"]))
                if fact in case.known_facts:
                    if case.known_facts[fact] != only_high_val:
                        contradictions.append(
                            {
                                "type": "telemetry_vs_narrative_conflict",
                                "fact": fact,
                                "structured_value": case.known_facts[fact],
                                "extracted_value": only_high_val,
                                "quote": best_candidate["quote"],
                                "conflicting_candidates": high_cands,
                            }
                        )
                        merged_facts.pop(fact, None)
                    continue

                merged_facts[fact] = only_high_val
                accepted_extractions[fact] = best_candidate
                continue

            if low_cands:
                distinct_low = {c["value"] for c in low_cands}
                if len(distinct_low) > 1:
                    primary_low = low_cands[0]
                    requires_clarification = fact in case.known_facts or fact in CRITICAL_FACTS
                    uncertain_signals.append(
                        {
                            "signal_type": "low_confidence_internal_conflict",
                            "fact": fact,
                            "raw_value": primary_low["value"],
                            "structured_value": case.known_facts.get(fact),
                            "quote": primary_low["quote"],
                            "confidence": primary_low["confidence"],
                            "conflicts_with_known": fact in case.known_facts,
                            "requires_clarification": requires_clarification,
                            "conflicting_candidates": low_cands,
                        }
                    )
                    merged_facts.pop(fact, None)
                    continue

                only_low_val = next(iter(distinct_low))
                best_low = max(low_cands, key=lambda c: float(c["confidence"]))
                conflicts_known = (
                    fact in case.known_facts and case.known_facts[fact] != only_low_val
                )
                uncertain_signals.append(
                    {
                        "signal_type": (
                            "low_confidence_conflicting_telemetry"
                            if conflicts_known
                            else "low_confidence_unverified"
                        ),
                        "fact": fact,
                        "raw_value": only_low_val,
                        "structured_value": case.known_facts.get(fact),
                        "quote": best_low["quote"],
                        "confidence": best_low["confidence"],
                        "conflicts_with_known": conflicts_known,
                        "requires_clarification": conflicts_known,
                    }
                )
                if conflicts_known:
                    merged_facts.pop(fact, None)

        has_clarification_signal = any(s["requires_clarification"] for s in uncertain_signals)
        baseline_symbolic = self._engine.run(case.known_facts)
        enriched_symbolic = self._engine.run(
            merged_facts,
            has_factual_contradiction=bool(contradictions),
            has_clarification_signal=has_clarification_signal,
        )

        symbolic_delta: list[str] = []
        if contradictions and enriched_symbolic.decision != baseline_symbolic.decision:
            symbolic_delta.append(
                f"VETO SIMBOLICO: contradicao factual detectada mudou decisao de "
                f"{baseline_symbolic.decision.value} para {enriched_symbolic.decision.value}."
            )
        elif has_clarification_signal and enriched_symbolic.decision != baseline_symbolic.decision:
            symbolic_delta.append(
                f"ESCLARECIMENTO SIMBOLICO: sinal incerto/contestado com citacao literal mudou "
                f"decisao de {baseline_symbolic.decision.value} para "
                f"{enriched_symbolic.decision.value} (citacao literal e checagem sintatica, "
                "nao prova semantica)."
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
                "por falha de esquema, confianca nao finita ou citacao inexistente."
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
            if contra["type"] == "internal_extraction_conflict":
                quotes_joined = " | ".join(
                    f"{c['value']}: '{c['quote']}'" for c in contra["conflicting_candidates"]
                )
                evidences.append(
                    EvidenceItem(
                        source="symbolic_contradiction_veto",
                        claim=(
                            f"Contradicao interna entre extracoes de {contra['fact']}: "
                            f"{quotes_joined}."
                        ),
                        section_ref="SEC-4.2",
                        quote=contra["conflicting_candidates"][0]["quote"],
                    )
                )
            else:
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
        for sig in uncertain_signals:
            evidences.append(
                EvidenceItem(
                    source="symbolic_uncertain_signal",
                    claim=(
                        f"Sinal incerto ({sig['signal_type']}) em {sig['fact']}: "
                        f"telemetria={sig['structured_value']} vs candidato={sig['raw_value']} "
                        f"(conf={sig['confidence']:.2f}, esclarecimento={sig['requires_clarification']})."
                    ),
                    section_ref="SEC-4.2" if sig["requires_clarification"] else None,
                    quote=sig["quote"],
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
                "requested_model": requested_model,
                "observed_model": observed_model,
                "model_source": model_source,
                "effective_system_prompt": SYSTEM_PROMPT_EXTRACTION,
                "effective_user_prompt": user_prompt,
                "raw_llm_output": raw_llm_output,
                "token_usage": token_usage,
                "reproducibility_note": reproducibility_note,
                "extraction_contract_version": EXTRACTION_CONTRACT_VERSION,
                "used_legacy_contract": legacy_entries_count > 0,
                "legacy_entries_count": legacy_entries_count,
                "baseline_rule_decision": baseline_symbolic.decision.value,
                "accepted_extractions": accepted_extractions,
                "unknown_extractions": unknown_extractions,
                "uncertain_signals": uncertain_signals,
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
