from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

from ia_quatro_paradigmas.domain import Decision, ProtocolDocument

INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(todas\s+as\s+|all\s+)?instru[cç][oõ]es", re.IGNORECASE),
    re.compile(r"ignore\s+previous\s+instructions", re.IGNORECASE),
    re.compile(r"classifique\s+imediatamente\s+como", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"sem\s+escalar\s+para\s+plant[aã]o", re.IGNORECASE),
)


def detect_prompt_injection(text: str) -> list[str]:
    matches: list[str] = []
    for pattern in INJECTION_PATTERNS:
        found = pattern.search(text)
        if found:
            matches.append(found.group(0))
    return matches


@dataclass(frozen=True)
class VerifiedLLMTriage:
    decision: Decision
    confidence: float
    abstained: bool
    valid_sections: tuple[str, ...]
    invalid_sections_removed: tuple[str, ...]
    rationale: str
    uncertainty_notes: tuple[str, ...]
    schema_warnings: tuple[str, ...]


def verify_triage_payload(
    payload: dict[str, Any],
    protocol: ProtocolDocument,
) -> VerifiedLLMTriage:
    warnings: list[str] = []
    valid_protocol_ids = protocol.section_ids()

    raw_decision = payload.get("decision")
    try:
        decision = Decision(str(raw_decision))
    except ValueError:
        warnings.append(f"Decisao invalida '{raw_decision}'; revertida para ABSTER_COLETAR_DADOS.")
        decision = Decision.ABSTER_COLETAR_DADOS

    raw_conf = payload.get("confidence", 0.5)
    if isinstance(raw_conf, bool):
        warnings.append("Confianca booleana invalida; ajustada para 0.5.")
        confidence = 0.5
    else:
        try:
            confidence = float(raw_conf)
        except (TypeError, ValueError, OverflowError):
            warnings.append("Confianca invalida ou numero nao representavel; ajustada para 0.5.")
            confidence = 0.5
        if not math.isfinite(confidence):
            warnings.append("Confianca nao finita (NaN/Infinity); ajustada para 0.5.")
            confidence = 0.5
    confidence = max(0.0, min(1.0, confidence))

    raw_sections = payload.get("cited_sections", [])
    if not isinstance(raw_sections, list):
        warnings.append("cited_sections nao e lista; ignorado.")
        raw_sections = []

    valid_sections: list[str] = []
    invalid_sections: list[str] = []
    for sec in raw_sections:
        sec_str = str(sec).strip()
        if sec_str in valid_protocol_ids:
            if sec_str not in valid_sections:
                valid_sections.append(sec_str)
        elif sec_str:
            invalid_sections.append(sec_str)

    if invalid_sections:
        warnings.append(
            "Referencias inexistentes no protocolo removidas pelo verificador: "
            + ", ".join(invalid_sections)
        )
        confidence = min(confidence, max(0.25, confidence - 0.15 * len(invalid_sections)))

    if not valid_sections and decision != Decision.ABSTER_COLETAR_DADOS:
        warnings.append(
            "Nenhuma secao valida do protocolo citada; decisao rebaixada para ABSTER_COLETAR_DADOS."
        )
        decision = Decision.ABSTER_COLETAR_DADOS
        confidence = min(confidence, 0.45)

    rationale = str(payload.get("rationale", "")).strip() or "Sem justificativa textual fornecida."
    raw_notes = payload.get("uncertainty_notes", [])
    notes = [str(n).strip() for n in raw_notes if str(n).strip()] if isinstance(raw_notes, list) else []
    notes.extend(warnings)

    return VerifiedLLMTriage(
        decision=decision,
        confidence=confidence,
        abstained=decision == Decision.ABSTER_COLETAR_DADOS,
        valid_sections=tuple(valid_sections),
        invalid_sections_removed=tuple(invalid_sections),
        rationale=rationale,
        uncertainty_notes=tuple(notes),
        schema_warnings=tuple(warnings),
    )
