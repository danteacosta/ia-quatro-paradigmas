from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ia_quatro_paradigmas.coordinator import ConflictCoordinator
from ia_quatro_paradigmas.dataset import load_evaluation_truth, load_protocol, load_runtime_cases
from ia_quatro_paradigmas.experiments import (
    STATUS_PARTIAL,
    build_all_agents,
    render_experiment_markdown,
    run_full_experiment,
    save_experiment_artifacts,
)
from ia_quatro_paradigmas.llm.provider import (
    ClaudeCLIProvider,
    CodexCLIProvider,
    FixtureLLMProvider,
    LLMProvider,
    LLMProviderError,
    OpenAICompatibleProvider,
)

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]


def _build_provider(
    mode: str,
    fixture_path: Path,
    codex_model: str | None = None,
    codex_timeout: float = 60.0,
    claude_timeout: float = 60.0,
) -> LLMProvider:
    if mode == "fixture":
        return FixtureLLMProvider(fixture_path)
    if mode == "live":
        return OpenAICompatibleProvider.from_env()
    if mode == "codex":
        return CodexCLIProvider(model=codex_model, timeout_seconds=codex_timeout)
    if mode == "claude":
        return ClaudeCLIProvider(timeout_seconds=claude_timeout)
    raise ValueError(f"Modo desconhecido: {mode}")


SPEC_DEFAULTS: dict[str, tuple[Path, Path]] = {
    "v1": (
        DEFAULT_REPO_ROOT / "data" / "cases.json",
        DEFAULT_REPO_ROOT / "protocols" / "incident_triage_protocol_v1.json",
    ),
    "v2": (
        DEFAULT_REPO_ROOT / "data" / "cases_v2.json",
        DEFAULT_REPO_ROOT / "protocols" / "incident_triage_protocol_v2.json",
    ),
}


SPEC_OUTPUT_DEFAULTS: dict[str, Path] = {
    "v1": DEFAULT_REPO_ROOT / "results" / "offline_fixture",
    "v2": DEFAULT_REPO_ROOT / "results" / "offline_fixture_v2",
}


def resolve_output_dir(args: argparse.Namespace) -> Path:
    if args.output_dir:
        return Path(args.output_dir)
    return SPEC_OUTPUT_DEFAULTS[args.spec_version]


def _resolve_cases_and_protocol(args: argparse.Namespace) -> tuple[Path, Path]:
    default_cases, default_protocol = SPEC_DEFAULTS[args.spec_version]
    cases_path = Path(args.cases) if args.cases else default_cases
    protocol_path = Path(args.protocol) if args.protocol else default_protocol
    return cases_path, protocol_path


def _cmd_triage(args: argparse.Namespace) -> int:
    cases_path, protocol_path = _resolve_cases_and_protocol(args)
    protocol = load_protocol(protocol_path)
    cases = {c.case_id: c for c in load_runtime_cases(cases_path)}
    if args.case not in cases:
        print(f"Erro: caso '{args.case}' nao encontrado. Disponiveis: {sorted(cases)}", file=sys.stderr)
        return 2

    provider = _build_provider(
        args.mode,
        Path(args.fixtures),
        codex_model=args.codex_model,
        codex_timeout=args.codex_timeout,
        claude_timeout=args.claude_timeout,
    )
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
    output_dir = resolve_output_dir(args)
    if (
        args.spec_version == "v1"
        and not args.output_dir
        and not args.overwrite
        and (output_dir / "experiment_results.json").exists()
    ):
        print(
            f"Erro: artefatos v1 preservados ja existem em '{output_dir}'. "
            "Informe --output-dir explicito ou --overwrite para sobrescrever.",
            file=sys.stderr,
        )
        return 2

    cases_path, protocol_path = _resolve_cases_and_protocol(args)
    protocol = load_protocol(protocol_path)
    cases = load_runtime_cases(cases_path)
    truth = load_evaluation_truth(cases_path)
    provider = _build_provider(
        args.mode,
        Path(args.fixtures),
        codex_model=args.codex_model,
        codex_timeout=args.codex_timeout,
        claude_timeout=args.claude_timeout,
    )

    journal_path = Path(args.journal_path) if args.journal_path else None
    results = run_full_experiment(
        cases=cases,
        truth=truth,
        protocol=protocol,
        provider=provider,
        journal_path=journal_path,
    )
    json_path, md_path = save_experiment_artifacts(results, output_dir)
    print(render_experiment_markdown(results))
    print(f"Artefatos salvos em:\n- {json_path}\n- {md_path}")
    if results["status"] == STATUS_PARTIAL:
        print(
            f"Aviso: execucao parcial ({STATUS_PARTIAL}); "
            f"{len(results['provider_failures'])} recomendacao(oes) usaram fallback por falha do "
            "provedor. Artefatos preservados; as metricas nao representam avaliacao completa do LLM.",
            file=sys.stderr,
        )
        return 3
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
        p.add_argument("--mode", choices=["fixture", "live", "codex", "claude"], default="fixture")
        p.add_argument("--codex-model", default=None, help="Modelo opcional para --mode codex.")
        p.add_argument(
            "--codex-timeout",
            type=float,
            default=60.0,
            help="Timeout em segundos por chamada no --mode codex.",
        )
        p.add_argument(
            "--claude-timeout",
            type=float,
            default=60.0,
            help="Timeout em segundos por chamada no --mode claude.",
        )
        p.add_argument(
            "--spec-version",
            choices=["v1", "v2"],
            default="v2",
            help="Versao padrao de protocolo e base (v1 original ou v2 revisada; sobrescrita por --cases/--protocol).",
        )
        p.add_argument("--cases", default=None)
        p.add_argument("--protocol", default=None)
        p.add_argument("--fixtures", default=str(DEFAULT_REPO_ROOT / "data" / "llm_fixtures.json"))
        if name == "triage":
            p.add_argument("--case", required=True, help="ID do caso (ex.: CASE-06)")
        else:
            p.add_argument(
                "--output-dir",
                default=None,
                help=(
                    "Diretorio para salvar JSON e Markdown dos experimentos "
                    "(padrao versionado: results/offline_fixture_v2 para v2, "
                    "results/offline_fixture para v1)."
                ),
            )
            p.add_argument(
                "--overwrite",
                action="store_true",
                help="Permite sobrescrever artefatos v1 existentes no diretorio padrao.",
            )
            p.add_argument(
                "--journal-path",
                default=None,
                help="Caminho opcional de arquivo JSONL para registrar cada caso concluido.",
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
