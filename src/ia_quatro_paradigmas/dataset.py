from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ia_quatro_paradigmas.domain import (
    ALLOWED_AFFECTED_RATIOS,
    ALLOWED_FACT_KEYS,
    BOOLEAN_FACT_KEYS,
    Decision,
    EvaluationTruth,
    IncidentCase,
    ProtocolDocument,
    ProtocolSection,
)


def _validate_known_facts(case_id: str, known_facts: dict[str, Any]) -> dict[str, bool | str]:
    validated: dict[str, bool | str] = {}
    for key, value in known_facts.items():
        if key not in ALLOWED_FACT_KEYS:
            raise ValueError(f"{case_id}: fato desconhecido '{key}'")
        if key in BOOLEAN_FACT_KEYS:
            if not isinstance(value, bool):
                raise ValueError(f"{case_id}: fato '{key}' deve ser bool, recebido {type(value)}")
            validated[key] = value
        elif key == "affected_user_ratio":
            if value not in ALLOWED_AFFECTED_RATIOS:
                raise ValueError(f"{case_id}: affected_user_ratio invalido '{value}'")
            validated[key] = str(value)
    return validated


def load_protocol(path: Path) -> ProtocolDocument:
    raw = json.loads(path.read_text(encoding="utf-8"))
    sections = tuple(
        ProtocolSection(
            section_id=item["section_id"],
            title=item["title"],
            summary=item["summary"],
            criteria=tuple(item["criteria"]),
            source_inspiration=item["source_inspiration"],
        )
        for item in raw["sections"]
    )
    return ProtocolDocument(
        protocol_id=raw["protocol_id"],
        version=raw["version"],
        title=raw["title"],
        is_synthetic=bool(raw["is_synthetic"]),
        disclosure=raw["disclosure"],
        primary_sources=tuple(raw["primary_sources"]),
        sections=sections,
        precedence=tuple(raw.get("precedence", ())),
    )


def load_runtime_cases(path: Path) -> list[IncidentCase]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    cases: list[IncidentCase] = []
    for entry in raw["cases"]:
        payload = entry["input_case"]
        case_id = payload["case_id"]
        known_facts = _validate_known_facts(case_id, payload["known_facts"])
        unknown_facts = tuple(payload["unknown_facts"])
        for unknown_key in unknown_facts:
            if unknown_key not in ALLOWED_FACT_KEYS:
                raise ValueError(f"{case_id}: unknown_fact invalido '{unknown_key}'")
            if unknown_key in known_facts:
                raise ValueError(f"{case_id}: fato '{unknown_key}' esta em known e unknown")
        cases.append(
            IncidentCase(
                case_id=case_id,
                title=payload["title"],
                narrative=payload["narrative"],
                known_facts=known_facts,
                unknown_facts=unknown_facts,
                telemetry_notes=payload.get("telemetry_notes", ""),
            )
        )
    return cases


def load_evaluation_truth(path: Path) -> dict[str, EvaluationTruth]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    truth: dict[str, EvaluationTruth] = {}
    for entry in raw["cases"]:
        case_id = entry["input_case"]["case_id"]
        ev = entry["evaluation"]
        truth[case_id] = EvaluationTruth(
            case_id=case_id,
            expected_decision=Decision(ev["expected_decision"]),
            difficulty=ev["difficulty"],
            expected_conflict_hypothesis=bool(ev["expected_conflict_hypothesis"]),
            protocol_sections=tuple(ev["protocol_sections"]),
            rationale=ev["rationale"],
        )
    return truth
