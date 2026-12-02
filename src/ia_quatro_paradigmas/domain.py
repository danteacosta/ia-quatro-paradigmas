from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Decision(str, Enum):
    SEV1_CRITICO = "SEV1_CRITICO"
    SEV2_ALTO = "SEV2_ALTO"
    SEV3_MODERADO = "SEV3_MODERADO"
    ABSTER_COLETAR_DADOS = "ABSTER_COLETAR_DADOS"


ALLOWED_FACT_KEYS: frozenset[str] = frozenset(
    {
        "core_service_down",
        "affected_user_ratio",
        "error_rate_high",
        "latency_degraded",
        "security_breach_suspected",
        "data_exfiltration_signal",
        "workaround_available",
        "recent_deploy",
    }
)

BOOLEAN_FACT_KEYS: frozenset[str] = frozenset(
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

ALLOWED_AFFECTED_RATIOS: frozenset[str] = frozenset({"low", "medium", "high"})


@dataclass(frozen=True)
class ProtocolSection:
    section_id: str
    title: str
    summary: str
    criteria: tuple[str, ...]
    source_inspiration: str


@dataclass(frozen=True)
class ProtocolDocument:
    protocol_id: str
    version: str
    title: str
    is_synthetic: bool
    disclosure: str
    primary_sources: tuple[dict[str, str], ...]
    sections: tuple[ProtocolSection, ...]
    precedence: tuple[str, ...] = ()

    def section_ids(self) -> set[str]:
        return {section.section_id for section in self.sections}

    def get_section(self, section_id: str) -> ProtocolSection | None:
        for section in self.sections:
            if section.section_id == section_id:
                return section
        return None

    def render_for_prompt(self) -> str:
        lines = [
            f"PROTOCOLO: {self.protocol_id} v{self.version} ({self.title})",
            f"AVISO: {self.disclosure}",
        ]
        if self.precedence:
            lines.append("PRECEDENCIA NORMATIVA:")
            lines.extend(self.precedence)
        for section in self.sections:
            criteria_txt = "; ".join(section.criteria)
            lines.append(
                f"[{section.section_id}] {section.title}: {section.summary} Criterios: {criteria_txt}"
            )
        return "\n".join(lines)


@dataclass(frozen=True)
class IncidentCase:
    case_id: str
    title: str
    narrative: str
    known_facts: dict[str, bool | str]
    unknown_facts: tuple[str, ...]
    telemetry_notes: str = ""

    def fact_value(self, key: str) -> bool | str | None:
        if key in self.known_facts:
            return self.known_facts[key]
        return None


@dataclass(frozen=True)
class EvaluationTruth:
    case_id: str
    expected_decision: Decision
    difficulty: str
    expected_conflict_hypothesis: bool
    protocol_sections: tuple[str, ...]
    rationale: str


@dataclass(frozen=True)
class EvidenceItem:
    source: str
    claim: str
    section_ref: str | None = None
    quote: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "claim": self.claim,
            "section_ref": self.section_ref,
            "quote": self.quote,
        }


@dataclass(frozen=True)
class AgentRecommendation:
    agent_id: str
    paradigm: str
    decision: Decision
    confidence: float
    abstained: bool
    evidences: tuple[EvidenceItem, ...]
    uncertainty_notes: tuple[str, ...]
    paradigm_trace: dict[str, Any]
    latency_ms: float
    execution_mode: str

    def __post_init__(self) -> None:
        if not math.isfinite(self.confidence) or not (0.0 <= self.confidence <= 1.0):
            raise ValueError(f"confidence fora de [0, 1] ou nao finita: {self.confidence}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "paradigm": self.paradigm,
            "decision": self.decision.value,
            "confidence": round(self.confidence, 4),
            "abstained": self.abstained,
            "evidences": [item.to_dict() for item in self.evidences],
            "uncertainty_notes": list(self.uncertainty_notes),
            "paradigm_trace": self.paradigm_trace,
            "latency_ms": round(self.latency_ms, 3),
            "execution_mode": self.execution_mode,
        }


@dataclass(frozen=True)
class CoordinationResult:
    case_id: str
    final_decision: Decision
    has_action_conflict: bool
    has_any_disagreement: bool
    resolution_policy: str
    resolution_reason: str
    weighted_scores: dict[str, float]
    recommendations: tuple[AgentRecommendation, ...]
    active_agents: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "final_decision": self.final_decision.value,
            "has_action_conflict": self.has_action_conflict,
            "has_any_disagreement": self.has_any_disagreement,
            "resolution_policy": self.resolution_policy,
            "resolution_reason": self.resolution_reason,
            "weighted_scores": {k: round(v, 4) for k, v in self.weighted_scores.items()},
            "active_agents": list(self.active_agents),
            "recommendations_before_resolution": [rec.to_dict() for rec in self.recommendations],
        }
