# Quatro paradigmas de IA na triagem de incidentes de TI

Este projeto compara quatro paradigmas de Inteligência Artificial aplicados à triagem de gravidade de incidentes sintéticos de TI (`SEV1_CRITICO`, `SEV2_ALTO`, `SEV3_MODERADO` ou `ABSTER_COLETAR_DADOS`):

1. **Regras simbólicas** (`rules/engine.py`): encadeamento para frente (*forward chaining*) com fatos derivados, prioridades explícitas e rastro de regras disparadas e bloqueadas.
2. **Rede Bayesiana** (`bayes/network.py`): grafo acíclico dirigido de 8 nós e 8 arestas (576 configurações) com inferência exata e marginalização de dados ausentes.
3. **LLM orientado por protocolo** (`agents/llm_agent.py` + `llm/verifier.py`): leitura de fatos, narrativa delimitada e protocolo com normalização estrutural de saídas.
4. **Neuro-simbólico** (`agents/neurosymbolic_agent.py`): extração neural tipada (`asserted`, `unknown`, `contested` com citações literais) seguida de normalização e inferência pelo motor simbólico.

Um coordenador central (`SafetyFirstEvidenceWeightedPolicy-v3` em `coordinator.py`) preserva os quatro pareceres, detecta conflitos e decide sem acesso ao gabarito (`dataset.py` isola `evaluation`).

## Entregáveis principais

| Entregável | Localização |
|---|---|
| **Relatório formal (9 páginas, limite ≤ 10)** | [docs/report/relatorio.pdf](docs/report/relatorio.pdf) (fonte: [relatorio.md](docs/report/relatorio.md)) |
| **Código executável e testes** | [src/ia_quatro_paradigmas/](src/ia_quatro_paradigmas/) e [tests/](tests/) (55 testes) |
| **Base de casos sintéticos (24 casos distintos)** | [data/cases_v2.json](data/cases_v2.json) (12), [data/evaluation_holdout_v2.json](data/evaluation_holdout_v2.json) (8), [data/focused_contract_v3.json](data/focused_contract_v3.json) (2 regressões + 4 contrato v3) |
| **Protocolo sintético e fontes** | [protocols/incident_triage_protocol_v2.json](protocols/incident_triage_protocol_v2.json) (inspirado no NIST SP 800-61 Rev. 3 e Google SRE Book Cap. 14) |
| **Resultados experimentais preservados** | [results/recording_readiness_codex_2026-11-28/summary.json](results/recording_readiness_codex_2026-11-28/summary.json) (60 avaliações) e [results/recording_readiness_contract_claude_2026-11-28/summary.json](results/recording_readiness_contract_claude_2026-11-28/summary.json) (18 avaliações) |
| **Apresentação e roteiro (10 min)** | [docs/demo/apresentacao.pdf](docs/demo/apresentacao.pdf) ([versão interativa HTML](docs/demo/apresentacao.html), 14 slides) e [docs/demo/roteiro-demo-10min.md](docs/demo/roteiro-demo-10min.md) |

## Experimente primeiro (offline, sem conta nem chave)

Requer **Python 3.11+**. O runtime usa apenas a biblioteca padrão do Python:

```bash
PYTHONPATH=src python3 -m ia_quatro_paradigmas triage --case CASE-06 --mode fixture --spec-version v2
```

No `CASE-06`, o painel operacional está normal e faltam os dois campos de segurança, mas o relato traz uma anotação do analista no WAF sobre exfiltração ativa de tokens. Regras abstêm (`R99`), Bayes aponta `SEV3` (`0,988`), e LLM + Neuro-simbólico apontam `SEV1`. O coordenador registra o conflito e decide **`SEV1_CRITICO`**.

Para rodar a bateria offline completa:

```bash
PYTHONPATH=src python3 -m ia_quatro_paradigmas experiment \
  --mode fixture --spec-version v2 --output-dir "results/offline_fixture_$(date +%Y%m%d_%H%M%S)"
```

## Instalar e verificar testes

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
ruff check .
mypy src scripts/run_contract_v3.py scripts/audit_contract_v3.py
pytest -q
```

Sem instalar dependências de desenvolvimento, você também pode executar os 55 testes direto com `unittest`:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -q
python3 scripts/audit_contract_v3.py --self-test
```

## Execução com modelos reais (opcional)

O projeto suporta:
- **Codex CLI** (`--mode codex --codex-model gpt-6-astra`):
  ```bash
  PYTHONPATH=src python3 -m ia_quatro_paradigmas triage --case CASE-06 --mode codex --codex-model gpt-6-astra --spec-version v2
  ```
- **Claude Code CLI** (`--mode claude`):
  ```bash
  PYTHONPATH=src python3 -m ia_quatro_paradigmas triage --case CASE-06 --mode claude --spec-version v2
  ```
- **Estudo focado do contrato v3** (3 repetições reais + auditoria):
  ```bash
  out_dir="results/repro_contract_$(date +%Y%m%d_%H%M%S)"
  python3 scripts/run_contract_v3.py --output-dir "$out_dir"
  python3 scripts/audit_contract_v3.py --results-dir "$out_dir"
  ```
- **API HTTP compatível com OpenAI** (`--mode live`): exporte as variáveis descritas em `.env.example` antes de executar (nunca versione chaves).

Se um provedor neural falhar durante `experiment`, a CLI salva artefatos parciais com `status = "partial_due_provider_failure"` e encerra com código de saída `3`.

## Resumo dos resultados preservados

A métrica é concordância exata com o **gabarito sintético versionado** (não desempenho em produção). Coortes de provedores distintos não são somadas:

| Coorte | Provedor / Modelo | Resultado observado |
|---|---|---|
| **Bateria ampla (60 avaliações = 20 casos × 3)** | Codex CLI (`gpt-6-astra` solicitado, `observed_model=null`) | Conjunto completo **60/60** (`pass^3`: 12/12 dev + 8/8 adicionais). Isolados: Regras 45/60, Bayes 33/60, LLM 60/60, Neuro-simbólico 60/60. Ablação `leave-one-out`: remover Regras, Bayes ou LLM manteve **60/60**; remover Neuro-simbólico caiu para **48/60** (`CASE-06`, `NEW-AI-05..07`). |
| **Estudo focado do contrato v3 (18 avaliações = 6 casos × 3)** | Claude Code (`claude-opus-5-5` observado via wrapper) | **18/18** em concordância de classe, esquema tipado v3 (`legacy=0`, 0 rejeições) e comportamento de rastro. |

Mesmo com 60/60 rótulos corretos na bateria ampla, o filtro simbólico barrou **5 extrações** que citaram literalmente o campo `title` (fora de `narrative` + `telemetry_notes`), preservadas nos rastros.

## Declaração de uso de IA

- **No sistema:** Codex CLI (`gpt-6-astra` solicitado) na bateria ampla e Claude Code (`claude-opus-5-5` observado) no estudo focado; Regras e Rede Bayesiana executam localmente em Python. Saídas passam por verificadores de esquema, seções do protocolo e citações literais (que validam formato e presença textual, não verdade externa).
- **No desenvolvimento:** Antigravity (Gemini 4 Neon), Claude Opus 5.5 e Codex auxiliaram na implementação, casos sintéticos, regras, testes, redação e apresentação. O autor revisou os entregáveis, a redação e os resultados finais (detalhes completos na Seção 8 de [docs/report/relatorio.md](docs/report/relatorio.md)).
