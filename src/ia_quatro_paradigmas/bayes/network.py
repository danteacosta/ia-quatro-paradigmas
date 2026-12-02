from __future__ import annotations

import itertools
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class DiscreteNode:
    name: str
    states: tuple[str, ...]
    parents: tuple[str, ...]
    cpt: dict[tuple[str, ...], dict[str, float]]


class BayesianNetwork:
    def __init__(self, nodes: tuple[DiscreteNode, ...], probability_origin_note: str) -> None:
        self.nodes = {node.name: node for node in nodes}
        self.node_order = tuple(node.name for node in nodes)
        self.probability_origin_note = probability_origin_note
        self.validate()

    def validate(self) -> None:
        in_degree: dict[str, int] = {name: 0 for name in self.nodes}
        children: dict[str, list[str]] = {name: [] for name in self.nodes}

        for node in self.nodes.values():
            for parent in node.parents:
                if parent not in self.nodes:
                    raise ValueError(f"Pai inexistente '{parent}' no no '{node.name}'")
                children[parent].append(node.name)
                in_degree[node.name] += 1

            parent_domains = [self.nodes[p].states for p in node.parents]
            expected_keys = list(itertools.product(*parent_domains)) if parent_domains else [()]
            if set(node.cpt.keys()) != set(expected_keys):
                raise ValueError(f"CPT incompleta no no '{node.name}'")

            for parent_combo, dist in node.cpt.items():
                if set(dist.keys()) != set(node.states):
                    raise ValueError(f"Estados invalidos na CPT de '{node.name}' para {parent_combo}")
                total = sum(dist.values())
                if not math.isclose(total, 1.0, rel_tol=1e-6, abs_tol=1e-6):
                    raise ValueError(
                        f"CPT de '{node.name}' para {parent_combo} soma {total}, esperado 1.0"
                    )
                if any(prob < 0.0 for prob in dist.values()):
                    raise ValueError(f"Probabilidade negativa em '{node.name}'")

        queue = [name for name, deg in in_degree.items() if deg == 0]
        visited = 0
        while queue:
            current = queue.pop(0)
            visited += 1
            for child in children[current]:
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    queue.append(child)

        if visited != len(self.nodes):
            raise ValueError("Grafo da Rede Bayesiana contem ciclo; nao e um DAG")

    def joint_probability(self, assignment: dict[str, str]) -> float:
        prob = 1.0
        for name in self.node_order:
            node = self.nodes[name]
            parent_key = tuple(assignment[p] for p in node.parents)
            prob *= node.cpt[parent_key][assignment[name]]
        return prob

    def exact_posterior(
        self,
        evidence: dict[str, str],
        query_var: str = "IncidentSeverity",
    ) -> dict[str, float]:
        if query_var not in self.nodes:
            raise ValueError(f"Variavel de consulta desconhecida: '{query_var}'")
        for var, val in evidence.items():
            if var not in self.nodes:
                raise ValueError(f"Variavel de evidencia desconhecida: '{var}'")
            if val not in self.nodes[var].states:
                raise ValueError(f"Valor '{val}' invalido para '{var}'")

        hidden_vars = [v for v in self.node_order if v != query_var and v not in evidence]
        hidden_domains = [self.nodes[v].states for v in hidden_vars]

        unnormalized: dict[str, float] = {}
        for query_state in self.nodes[query_var].states:
            if query_var in evidence and evidence[query_var] != query_state:
                unnormalized[query_state] = 0.0
                continue
            total = 0.0
            for hidden_vals in itertools.product(*hidden_domains):
                assignment = dict(evidence)
                assignment[query_var] = query_state
                for var_name, var_val in zip(hidden_vars, hidden_vals):
                    assignment[var_name] = var_val
                total += self.joint_probability(assignment)
            unnormalized[query_state] = total

        norm = sum(unnormalized.values())
        if norm <= 0.0:
            uniform = 1.0 / len(unnormalized)
            return {k: uniform for k in unnormalized}
        return {k: v / norm for k, v in unnormalized.items()}


def normalized_entropy(distribution: dict[str, float]) -> float:
    k = len(distribution)
    if k <= 1:
        return 0.0
    entropy = -sum(p * math.log2(p) for p in distribution.values() if p > 0.0)
    return entropy / math.log2(k)


def build_incident_bayesian_network() -> BayesianNetwork:
    nodes = (
        DiscreteNode(
            name="IncidentSeverity",
            states=("SEV1", "SEV2", "SEV3"),
            parents=(),
            cpt={(): {"SEV1": 0.20, "SEV2": 0.35, "SEV3": 0.45}},
        ),
        DiscreteNode(
            name="security_breach_suspected",
            states=("true", "false"),
            parents=("IncidentSeverity",),
            cpt={
                ("SEV1",): {"true": 0.35, "false": 0.65},
                ("SEV2",): {"true": 0.20, "false": 0.80},
                ("SEV3",): {"true": 0.04, "false": 0.96},
            },
        ),
        DiscreteNode(
            name="data_exfiltration_signal",
            states=("true", "false"),
            parents=("IncidentSeverity", "security_breach_suspected"),
            cpt={
                ("SEV1", "true"): {"true": 0.75, "false": 0.25},
                ("SEV1", "false"): {"true": 0.02, "false": 0.98},
                ("SEV2", "true"): {"true": 0.12, "false": 0.88},
                ("SEV2", "false"): {"true": 0.01, "false": 0.99},
                ("SEV3", "true"): {"true": 0.01, "false": 0.99},
                ("SEV3", "false"): {"true": 0.005, "false": 0.995},
            },
        ),
        DiscreteNode(
            name="core_service_down",
            states=("true", "false"),
            parents=("IncidentSeverity",),
            cpt={
                ("SEV1",): {"true": 0.78, "false": 0.22},
                ("SEV2",): {"true": 0.08, "false": 0.92},
                ("SEV3",): {"true": 0.01, "false": 0.99},
            },
        ),
        DiscreteNode(
            name="affected_user_ratio",
            states=("low", "medium", "high"),
            parents=("IncidentSeverity",),
            cpt={
                ("SEV1",): {"low": 0.10, "medium": 0.20, "high": 0.70},
                ("SEV2",): {"low": 0.15, "medium": 0.50, "high": 0.35},
                ("SEV3",): {"low": 0.65, "medium": 0.30, "high": 0.05},
            },
        ),
        DiscreteNode(
            name="error_rate_high",
            states=("true", "false"),
            parents=("IncidentSeverity",),
            cpt={
                ("SEV1",): {"true": 0.85, "false": 0.15},
                ("SEV2",): {"true": 0.72, "false": 0.28},
                ("SEV3",): {"true": 0.12, "false": 0.88},
            },
        ),
        DiscreteNode(
            name="workaround_available",
            states=("true", "false"),
            parents=("IncidentSeverity",),
            cpt={
                ("SEV1",): {"true": 0.10, "false": 0.90},
                ("SEV2",): {"true": 0.30, "false": 0.70},
                ("SEV3",): {"true": 0.82, "false": 0.18},
            },
        ),
        DiscreteNode(
            name="recent_deploy",
            states=("true", "false"),
            parents=("IncidentSeverity",),
            cpt={
                ("SEV1",): {"true": 0.40, "false": 0.60},
                ("SEV2",): {"true": 0.55, "false": 0.45},
                ("SEV3",): {"true": 0.25, "false": 0.75},
            },
        ),
    )

    note = (
        "CPTs didaticas sinteticas elicitadas para demonstrar inferencia Bayesiana exata "
        "no dominio de triagem de incidentes (piramide operacional SEV3 > SEV2 > SEV1). "
        "Nao representam frequencias empiricas de um ambiente real de producao."
    )
    return BayesianNetwork(nodes=nodes, probability_origin_note=note)
