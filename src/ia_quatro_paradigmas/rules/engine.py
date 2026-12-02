from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ia_quatro_paradigmas.domain import Decision

CRITICAL_FACTS: tuple[str, ...] = (
    "core_service_down",
    "affected_user_ratio",
    "error_rate_high",
    "security_breach_suspected",
    "data_exfiltration_signal",
    "workaround_available",
)


@dataclass(frozen=True)
class FiredRule:
    rule_id: str
    stratum: str
    section_ref: str
    description: str
    effect: str


@dataclass(frozen=True)
class RuleEngineResult:
    decision: Decision
    confidence: float
    abstained: bool
    derived_facts: dict[str, Any]
    fired_rules: tuple[FiredRule, ...]
    blocked_rules: tuple[dict[str, Any], ...]
    missing_critical_facts: tuple[str, ...]


@dataclass(frozen=True)
class DerivationRule:
    rule_id: str
    section_ref: str
    description: str
    required_facts: tuple[str, ...]
    condition: Callable[[dict[str, Any]], bool]
    derived_key: str
    derived_value: Any


@dataclass(frozen=True)
class DecisionRule:
    rule_id: str
    priority: int
    section_ref: str
    description: str
    required_facts: tuple[str, ...]
    condition: Callable[[dict[str, Any]], bool]
    decision: Decision
    confidence: float


def _has_known(wm: dict[str, Any], key: str) -> bool:
    return key in wm and wm[key] is not None


def _build_derivation_rules() -> tuple[DerivationRule, ...]:
    return (
        DerivationRule(
            rule_id="R01_DERIVE_MAJOR_OUTAGE",
            section_ref="SEC-1.1",
            description="Servico critico fora do ar com alcance alto ou sem contorno deriva queda critica.",
            required_facts=("core_service_down",),
            condition=lambda wm: wm.get("core_service_down") is True
            and (
                wm.get("affected_user_ratio") == "high"
                or wm.get("workaround_available") is False
            ),
            derived_key="derived_major_outage",
            derived_value=True,
        ),
        DerivationRule(
            rule_id="R02_DERIVE_CRITICAL_SECURITY",
            section_ref="SEC-1.2",
            description="Suspeita de violacao combinada com exfiltracao deriva incidente critico de seguranca.",
            required_facts=("security_breach_suspected", "data_exfiltration_signal"),
            condition=lambda wm: wm.get("security_breach_suspected") is True
            and wm.get("data_exfiltration_signal") is True,
            derived_key="derived_critical_security",
            derived_value=True,
        ),
        DerivationRule(
            rule_id="R03_DERIVE_SECURITY_INVESTIGATION",
            section_ref="SEC-2.3",
            description="Suspeita de seguranca sem exfiltracao confirmada deriva investigacao prioritaria.",
            required_facts=("security_breach_suspected",),
            condition=lambda wm: wm.get("security_breach_suspected") is True
            and wm.get("data_exfiltration_signal") is not True,
            derived_key="derived_security_investigation",
            derived_value=True,
        ),
        DerivationRule(
            rule_id="R04_DERIVE_DEGRADATION_NO_WORKAROUND",
            section_ref="SEC-2.1",
            description="Servico core ativo com erro alto ou latencia degradada e sem contorno deriva degradacao severa.",
            required_facts=("core_service_down", "workaround_available"),
            condition=lambda wm: wm.get("core_service_down") is False
            and wm.get("workaround_available") is False
            and (wm.get("error_rate_high") is True or wm.get("latency_degraded") is True),
            derived_key="derived_degradation_no_workaround",
            derived_value=True,
        ),
        DerivationRule(
            rule_id="R05_DERIVE_HIGH_SCOPE_ERRORS",
            section_ref="SEC-2.2",
            description="Servico core ativo com alcance alto e erro alto deriva impacto amplo mesmo com contorno.",
            required_facts=("core_service_down", "affected_user_ratio", "error_rate_high"),
            condition=lambda wm: wm.get("core_service_down") is False
            and wm.get("affected_user_ratio") == "high"
            and wm.get("error_rate_high") is True,
            derived_key="derived_high_scope_errors",
            derived_value=True,
        ),
        DerivationRule(
            rule_id="R06_DERIVE_MITIGATED_LOW_IMPACT",
            section_ref="SEC-3.1",
            description="Servico core estavel, sem seguranca, alcance baixo/medio e contorno disponivel deriva impacto mitigado.",
            required_facts=(
                "core_service_down",
                "security_breach_suspected",
                "workaround_available",
                "affected_user_ratio",
            ),
            condition=lambda wm: wm.get("core_service_down") is False
            and wm.get("security_breach_suspected") is False
            and wm.get("workaround_available") is True
            and wm.get("affected_user_ratio") in {"low", "medium"},
            derived_key="derived_mitigated_low_impact",
            derived_value=True,
        ),
        DerivationRule(
            rule_id="R07_DERIVE_INSUFFICIENT_TELEMETRY",
            section_ref="SEC-4.1",
            description="Tres ou mais fatos essenciais ausentes derivam insuficiencia de evidencias.",
            required_facts=(),
            condition=lambda wm: int(wm.get("_missing_critical_count", 0)) >= 3,
            derived_key="derived_insufficient_telemetry",
            derived_value=True,
        ),
    )


def _build_decision_rules() -> tuple[DecisionRule, ...]:
    return (
        DecisionRule(
            rule_id="R10_DECIDE_SEV1_SECURITY",
            priority=10,
            section_ref="SEC-1.2",
            description="Exfiltracao ativa com violacao de seguranca dispara SEV1_CRITICO imediatamente.",
            required_facts=("derived_critical_security",),
            condition=lambda wm: wm.get("derived_critical_security") is True,
            decision=Decision.SEV1_CRITICO,
            confidence=0.96,
        ),
        DecisionRule(
            rule_id="R11_DECIDE_ABSTAIN_CONTRADICTION",
            priority=15,
            section_ref="SEC-4.2",
            description="Contradicao factual verificada entre telemetria e relato veta classificacao prematura.",
            required_facts=("has_factual_contradiction",),
            condition=lambda wm: wm.get("has_factual_contradiction") is True
            and wm.get("derived_critical_security") is not True,
            decision=Decision.ABSTER_COLETAR_DADOS,
            confidence=0.88,
        ),
        DecisionRule(
            rule_id="R12_DECIDE_SEV1_OUTAGE",
            priority=20,
            section_ref="SEC-1.1",
            description="Queda critica confirmada do servico core dispara SEV1_CRITICO.",
            required_facts=("derived_major_outage",),
            condition=lambda wm: wm.get("derived_major_outage") is True,
            decision=Decision.SEV1_CRITICO,
            confidence=0.95,
        ),
        DecisionRule(
            rule_id="R11B_DECIDE_ABSTAIN_UNCERTAIN_CONFLICT",
            priority=25,
            section_ref="SEC-4.2",
            description=(
                "Sinal incerto ou explicitamente contestado com citacao literal contra telemetria "
                "solicita esclarecimento antes de classificar."
            ),
            required_facts=("has_clarification_signal",),
            condition=lambda wm: wm.get("has_clarification_signal") is True
            and wm.get("derived_critical_security") is not True
            and wm.get("derived_major_outage") is not True,
            decision=Decision.ABSTER_COLETAR_DADOS,
            confidence=0.80,
        ),
        DecisionRule(
            rule_id="R13_DECIDE_ABSTAIN_MISSING_DATA",
            priority=30,
            section_ref="SEC-4.1",
            description="Ausencia de 3 ou mais fatos criticos sem gatilho SEV1 exige abstencao.",
            required_facts=("derived_insufficient_telemetry",),
            condition=lambda wm: wm.get("derived_insufficient_telemetry") is True,
            decision=Decision.ABSTER_COLETAR_DADOS,
            confidence=0.82,
        ),
        DecisionRule(
            rule_id="R14_DECIDE_SEV2_SECURITY",
            priority=40,
            section_ref="SEC-2.3",
            description="Suspeita de seguranca sem exfiltracao dispara SEV2_ALTO para investigacao prioritaria.",
            required_facts=("derived_security_investigation",),
            condition=lambda wm: wm.get("derived_security_investigation") is True,
            decision=Decision.SEV2_ALTO,
            confidence=0.86,
        ),
        DecisionRule(
            rule_id="R15_DECIDE_SEV2_HIGH_SCOPE",
            priority=50,
            section_ref="SEC-2.2",
            description="Taxa de erro alta em alcance alto dispara SEV2_ALTO mesmo com contorno parcial.",
            required_facts=("derived_high_scope_errors",),
            condition=lambda wm: wm.get("derived_high_scope_errors") is True,
            decision=Decision.SEV2_ALTO,
            confidence=0.85,
        ),
        DecisionRule(
            rule_id="R16_DECIDE_SEV2_DEGRADATION",
            priority=60,
            section_ref="SEC-2.1",
            description="Degradacao relevante sem contorno disponivel dispara SEV2_ALTO.",
            required_facts=("derived_degradation_no_workaround",),
            condition=lambda wm: wm.get("derived_degradation_no_workaround") is True,
            decision=Decision.SEV2_ALTO,
            confidence=0.84,
        ),
        DecisionRule(
            rule_id="R17_DECIDE_SEV3_MITIGATED",
            priority=70,
            section_ref="SEC-3.1",
            description="Impacto localizado ou mitigado por contorno dispara SEV3_MODERADO.",
            required_facts=("derived_mitigated_low_impact",),
            condition=lambda wm: wm.get("derived_mitigated_low_impact") is True,
            decision=Decision.SEV3_MODERADO,
            confidence=0.84,
        ),
    )


class ForwardChainingRuleEngine:
    def __init__(self) -> None:
        self._derivation_rules = _build_derivation_rules()
        self._decision_rules = tuple(sorted(_build_decision_rules(), key=lambda r: r.priority))

    def run(
        self,
        facts: dict[str, Any],
        *,
        has_factual_contradiction: bool = False,
        has_clarification_signal: bool = False,
    ) -> RuleEngineResult:
        working_memory: dict[str, Any] = dict(facts)
        if has_factual_contradiction:
            working_memory["has_factual_contradiction"] = True
        if has_clarification_signal:
            working_memory["has_clarification_signal"] = True

        missing_critical = tuple(k for k in CRITICAL_FACTS if not _has_known(working_memory, k))
        working_memory["_missing_critical_count"] = len(missing_critical)

        fired: list[FiredRule] = []
        blocked: list[dict[str, Any]] = []
        derived: dict[str, Any] = {}

        changed = True
        fired_ids: set[str] = set()
        while changed:
            changed = False
            for rule in self._derivation_rules:
                if rule.rule_id in fired_ids:
                    continue
                missing = [k for k in rule.required_facts if not _has_known(working_memory, k)]
                if missing:
                    continue
                if rule.condition(working_memory):
                    working_memory[rule.derived_key] = rule.derived_value
                    derived[rule.derived_key] = rule.derived_value
                    fired_ids.add(rule.rule_id)
                    fired.append(
                        FiredRule(
                            rule_id=rule.rule_id,
                            stratum="derivation",
                            section_ref=rule.section_ref,
                            description=rule.description,
                            effect=f"{rule.derived_key}={rule.derived_value}",
                        )
                    )
                    changed = True

        for rule in self._derivation_rules:
            if rule.rule_id not in fired_ids:
                missing = [k for k in rule.required_facts if not _has_known(working_memory, k)]
                if missing:
                    blocked.append({"rule_id": rule.rule_id, "missing_facts": missing})

        for decision_rule in self._decision_rules:
            if decision_rule.condition(working_memory):
                fired.append(
                    FiredRule(
                        rule_id=decision_rule.rule_id,
                        stratum="decision",
                        section_ref=decision_rule.section_ref,
                        description=decision_rule.description,
                        effect=f"decision={decision_rule.decision.value}",
                    )
                )
                return RuleEngineResult(
                    decision=decision_rule.decision,
                    confidence=decision_rule.confidence,
                    abstained=decision_rule.decision == Decision.ABSTER_COLETAR_DADOS,
                    derived_facts=derived,
                    fired_rules=tuple(fired),
                    blocked_rules=tuple(blocked),
                    missing_critical_facts=missing_critical,
                )

        fired.append(
            FiredRule(
                rule_id="R99_FALLBACK_ABSTAIN",
                stratum="decision",
                section_ref="SEC-4.1",
                description="Nenhuma regra conclusiva satisfeita com os fatos estruturados disponiveis.",
                effect=f"decision={Decision.ABSTER_COLETAR_DADOS.value}",
            )
        )
        return RuleEngineResult(
            decision=Decision.ABSTER_COLETAR_DADOS,
            confidence=0.60,
            abstained=True,
            derived_facts=derived,
            fired_rules=tuple(fired),
            blocked_rules=tuple(blocked),
            missing_critical_facts=missing_critical,
        )
