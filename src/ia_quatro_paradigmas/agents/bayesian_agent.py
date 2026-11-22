from __future__ import annotations

import time

from ia_quatro_paradigmas.bayes.network import (
    BayesianNetwork,
    build_incident_bayesian_network,
    normalized_entropy,
)
from ia_quatro_paradigmas.domain import (
    AgentRecommendation,
    Decision,
    EvidenceItem,
    IncidentCase,
    ProtocolDocument,
)


STATE_TO_DECISION: dict[str, Decision] = {
    "SEV1": Decision.SEV1_CRITICO,
    "SEV2": Decision.SEV2_ALTO,
    "SEV3": Decision.SEV3_MODERADO,
}


def _to_bayes_evidence(case: IncidentCase, bn: BayesianNetwork) -> dict[str, str]:
    evidence: dict[str, str] = {}
    for key, val in case.known_facts.items():
        if key not in bn.nodes or key == "IncidentSeverity":
            continue
        if isinstance(val, bool):
            evidence[key] = "true" if val else "false"
        else:
            evidence[key] = str(val)
    return evidence


class BayesianNetworkAgent:
    agent_id = "bayesian_agent"
    paradigm = "rede_bayesiana"

    def __init__(
        self,
        network: BayesianNetwork | None = None,
        min_posterior_confidence: float = 0.55,
        max_normalized_entropy: float = 0.85,
        min_observed_variables: int = 2,
    ) -> None:
        self._bn = network or build_incident_bayesian_network()
        self._min_posterior_confidence = min_posterior_confidence
        self._max_normalized_entropy = max_normalized_entropy
        self._min_observed_variables = min_observed_variables

    def evaluate(self, case: IncidentCase, protocol: ProtocolDocument) -> AgentRecommendation:
        start = time.perf_counter()
        evidence = _to_bayes_evidence(case, self._bn)
        posterior = self._bn.exact_posterior(evidence, query_var="IncidentSeverity")
        entropy = normalized_entropy(posterior)
        marginalized = sorted(
            var
            for var in self._bn.node_order
            if var != "IncidentSeverity" and var not in evidence
        )

        best_state, best_prob = max(posterior.items(), key=lambda kv: kv[1])
        abstain_reasons: list[str] = []
        if len(evidence) < self._min_observed_variables:
            abstain_reasons.append(
                f"Apenas {len(evidence)} variavel(is) observada(s) na rede (minimo={self._min_observed_variables})."
            )
        if best_prob < self._min_posterior_confidence:
            abstain_reasons.append(
                f"Posterior maximo {best_prob:.3f} abaixo do limiar {self._min_posterior_confidence:.2f}."
            )
        if entropy > self._max_normalized_entropy:
            abstain_reasons.append(
                f"Entropia normalizada {entropy:.3f} acima do limiar {self._max_normalized_entropy:.2f}."
            )

        if abstain_reasons:
            decision = Decision.ABSTER_COLETAR_DADOS
            abstained = True
            confidence = max(0.35, min(0.85, 1.0 - best_prob * 0.5))
        else:
            decision = STATE_TO_DECISION[best_state]
            abstained = False
            confidence = best_prob

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        evidences = (
            EvidenceItem(
                source="bayesian_network",
                claim=(
                    f"Posterior exato P(IncidentSeverity|E): "
                    f"SEV1={posterior['SEV1']:.3f}, SEV2={posterior['SEV2']:.3f}, SEV3={posterior['SEV3']:.3f}; "
                    f"entropia_norm={entropy:.3f}."
                ),
                section_ref="SEC-4.1" if abstained and protocol.get_section("SEC-4.1") else None,
            ),
            EvidenceItem(
                source="bayesian_marginalization",
                claim=(
                    f"Observadas ({len(evidence)}): {sorted(evidence.keys())}; "
                    f"Marginalizadas sem imputar falso/zero ({len(marginalized)}): {marginalized}."
                ),
            ),
        )

        uncertainty_notes = list(abstain_reasons)
        if marginalized:
            uncertainty_notes.append(
                f"Variaveis marginalizadas na inferencia exata: {', '.join(marginalized)}"
            )

        return AgentRecommendation(
            agent_id=self.agent_id,
            paradigm=self.paradigm,
            decision=decision,
            confidence=confidence,
            abstained=abstained,
            evidences=evidences,
            uncertainty_notes=tuple(uncertainty_notes),
            paradigm_trace={
                "posterior": {k: round(v, 4) for k, v in posterior.items()},
                "normalized_entropy": round(entropy, 4),
                "observed_evidence": evidence,
                "marginalized_variables": marginalized,
                "dag_nodes": list(self._bn.node_order),
                "probability_origin": self._bn.probability_origin_note,
            },
            latency_ms=elapsed_ms,
            execution_mode="deterministic",
        )
