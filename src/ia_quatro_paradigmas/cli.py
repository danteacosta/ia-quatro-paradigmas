from __future__ import annotations

import argparse
from pathlib import Path
import sys

from ia_quatro_paradigmas.coordinator import ConflictCoordinator
from ia_quatro_paradigmas.dataset import load_evaluation_truth, load_protocol, load_runtime_cases
from ia_quatro_paradigmas.experiments import (
    build_all_agents,
    render_experiment_markdown,
    run_full_experiment,
    save_experiment_artifacts,
)
from ia_quatro_paradigmas.llm.provider import (
    FixtureLLMProvider,
    LLMProvider,
    LLMProviderError,
    OpenAICompatibleProvider,
)


DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]


def _build_provider(mode: str, fixture_path: Path) -> LLMProvider:
    if mode == "fixture":
        return FixtureLLMProvider(fixture_path)
    if mode == "live":
        return OpenAICompatibleProvider.from_env()
    raise ValueError(f"Modo desconhecido: {mode}")


def _cmd_triage(args: argparse.Namespace) -> int:
    protocol = load_protocol(Path(args.protocol))
    cases = {c.case_id: c for c in load_runtime_cases(Path(args.cases))}
    if args.case not in cases:
        print(f"Erro: caso '{args.case}' nao encontrado. Disponiveis: {sorted(cases)}", file=sys.stderr)
        return 2

    provider = _build_provider(args.mode, Path(args.fixtures))
    agents = build_all_agents(provider)
    coordinator = ConflictCoordinator(agents)
    case = cases[args.case]
    result = coordinator.triage(case, protocol)

    print(f"=== TRIAGEM MULTIAGENTE: {case.case_id} ({case.title}) ===")
    print(f"Modo LLM: {provider.execution_mode} | Modelo/Rotulo: {provider.model_name}")
    print(f"Protocolo: {protocol.protocol_id} v{protocol.version} (sintetico={protocol.is_synthetic})")
    print(f"Narrativa: {case.narrative}")
    print(f"Fatos conhecidos: {case.known_facts}")
    print(f"Fatos desconhecidos: {list(case.unknown_facts)}")
    print("\n--- Recomendacoes individuais ANTES da resolucao ---")
    for rec in result.recommendations:
        print(
            f"[{rec.agent_id} | {rec.paradigm}] decisao={rec.decision.value} "
            f"conf={rec.confidence:.3f} abstained={rec.abstained} mode={rec.execution_mode}"
        )
        for ev in rec.evidences[:2]:
            ref = f" ({ev.section_ref})" if ev.section_ref else ""
            print(f"   evidencia{ref}: {ev.claim}")
        if rec.uncertainty_notes:
            print(f"   incertezas: {'; '.join(rec.uncertainty_notes)}")

    print("\n--- Resolucao de conflito ---")
    print(f"Conflito de acao: {result.has_action_conflict} | Qualquer divergencia: {result.has_any_disagreement}")
    print(f"Politica: {result.resolution_policy} | Motivo: {result.resolution_reason}")
    print(f"Pontuacoes ponderadas: { {k: round(v, 4) for k, v in result.weighted_scores.items()} }")
    print(f"DECISAO FINAL: {result.final_decision.value}")
    return 0


def _cmd_experiment(args: argparse.Namespace) -> int:
    protocol = load_protocol(Path(args.protocol))
    cases = load_runtime_cases(Path(args.cases))
    truth = load_evaluation_truth(Path(args.cases))
    provider = _build_provider(args.mode, Path(args.fixtures))

    results = run_full_experiment(
        cases=cases,
        truth=truth,
        protocol=protocol,
        provider=provider,
    )
    json_path, md_path = save_experiment_artifacts(results, Path(args.output_dir))
    print(render_experiment_markdown(results))
    print(f"Artefatos salvos em:\n- {json_path}\n- {md_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ia-triage",
        description="CLI do sistema multiagente com quatro paradigmas de IA (Regras, Bayes, LLM, Neuro-Simbolico).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    for name, help_text in (
        ("triage", "Executa os 4 agentes e a resolucao de conflitos em um caso especifico."),
        ("experiment", "Executa avaliacao individual, conjunto completo e 4 ablacoes leave-one-out."),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--mode", choices=["fixture", "live"], default="fixture")
        p.add_argument("--cases", default=str(DEFAULT_REPO_ROOT / "data" / "cases.json"))
        p.add_argument(
            "--protocol",
            default=str(DEFAULT_REPO_ROOT / "protocols" / "incident_triage_protocol_v1.json"),
        )
        p.add_argument("--fixtures", default=str(DEFAULT_REPO_ROOT / "data" / "llm_fixtures.json"))
        if name == "triage":
            p.add_argument("--case", required=True, help="ID do caso (ex.: CASE-06)")
        else:
            p.add_argument(
                "--output-dir",
                default=str(DEFAULT_REPO_ROOT / "results" / "offline_fixture"),
                help="Diretorio para salvar JSON e Markdown dos experimentos.",
            )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "triage":
            return _cmd_triage(args)
        if args.command == "experiment":
            return _cmd_experiment(args)
    except LLMProviderError as exc:
        print(f"Erro de provedor LLM: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
