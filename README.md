# ia-quatro-paradigmas

Sistema multiagente didatico em Python puro (biblioteca padrao, zero dependencias externas em runtime) que compara quatro paradigmas de Inteligencia Artificial na triagem de incidentes de TI: **Motor de Regras Simbolico**, **Rede Bayesiana exata**, **LLM fundamentado em protocolo** e **Agente Neuro-Simbolico**.

- **Status:** Entrega academica completa em modo offline deterministico (`fixture_replay_offline`); execucao ao vivo com API externa pronta via `.env` e registrada como pendente ate insercao de chave.
- **Disciplina:** Inteligencia Artificial (Dante Costa).
- **Dominio:** Triagem sintetica de incidentes de TI sem dados pessoais, baseada no protocolo didatico versionado `PROTO-IT-TRIAGE v1.0.0` (inspirado em NIST SP 800-61 Rev. 3 e Google SRE Cap. 14).

## O problema e um exemplo completo

Quando um alerta de TI chega ao plantao, o operador raramente tem o quadro perfeito: parte da telemetria pode estar faltando, um relato textual pode conter pistas criticas que nao entraram nos campos estruturados, ou o painel automatico pode contradizer o relato humano. Um unico paradigma de IA lida bem com parte desses desafios e falha em outros.

Execute um caso completo com conflito real entre os quatro paradigmas (`CASE-06`, onde a exfiltracao de tokens aparece apenas na narrativa e nao nos campos estruturados):

```bash
PYTHONPATH=src python3 -m ia_quatro_paradigmas triage --case CASE-06 --mode fixture
```

Saida resumida esperada:

```text
[rule_agent | regras_simbolicas]     decisao=ABSTER_COLETAR_DADOS conf=0.600 (regras bloqueadas por fatos ausentes)
[bayesian_agent | rede_bayesiana]    decisao=SEV3_MODERADO        conf=0.988 (P(SEV3)=0.988 marginalizando seguranca)
[llm_agent | llm_protocolo]          decisao=SEV1_CRITICO         conf=0.910 (cita SEC-1.2 verificada)
[neurosymbolic_agent | neuro_simbolico] decisao=SEV1_CRITICO      conf=0.960 (extrai citacao literal -> dispara R02/R10)
Politica: SafetyFirstEvidenceWeightedPolicy-v1 | Motivo: safety_first_critical_escalation
DECISAO FINAL: SEV1_CRITICO
```

Este projeto demonstra, de forma executavel e auditavel, **o que cada paradigma traz de unico**, como eles cooperam e divergem sobre a mesma base sintetica de 12 casos, e o que muda quando cada agente e removido em uma ablacao leave-one-out.

## Termos essenciais usados neste repositorio

- **Severidade (`SEV1_CRITICO`, `SEV2_ALTO`, `SEV3_MODERADO`, `ABSTER_COLETAR_DADOS`):** classe de triagem definida em `PROTO-IT-TRIAGE v1.0.0`.
- **DAG e CPT:** grafo aciclico dirigido e tabelas de probabilidade condicional da Rede Bayesiana exata (`src/ia_quatro_paradigmas/bayes/network.py`).
- **Marginalizacao:** soma exata sobre todos os estados possiveis de variaveis nao observadas, sem trata-las como `False` ou `0`.
- **Modo `fixture` vs `live`:** `fixture` usa replay deterministico local (`data/llm_fixtures.json`, sempre rotulado `fixture_replay_offline`, nunca chamado de execucao ao vivo); `live` chama um endpoint HTTP OpenAI-compativel real configurado via `.env`.

## Arquitetura e fluxo de dados

```mermaid
flowchart LR
    C[IncidentCase sem gabarito] --> A1[Agente 1: Regras Simbolicas]
    C --> A2[Agente 2: Rede Bayesiana DAG]
    C --> A3[Agente 3: LLM + Verificador]
    C --> A4[Agente 4: Neuro-Simbolico 3 estagios]
    P[PROTO-IT-TRIAGE v1.0.0] --> A1
    P --> A3
    P --> A4
    A1 --> CO[ConflictCoordinator]
    A2 --> CO
    A3 --> CO
    A4 --> CO
    CO --> R[CoordinationResult + Votos individuais + Motivo]
```

Passo a passo do caminho dos dados:
1. `load_runtime_cases()` le `data/cases.json` e descarta completamente o bloco `evaluation` (gabarito), entregando apenas `IncidentCase` aos agentes.
2. Cada agente avalia o caso de forma independente e produz um `AgentRecommendation` com decisao, confianca, flag de abstencao, evidencias, incertezas e rastro do paradigma.
3. O `ConflictCoordinator` registra todas as recomendacoes individuais antes da resolucao, identifica conflitos e aplica a politica `SafetyFirstEvidenceWeightedPolicy-v1` sem acessar gabarito.
4. Somente na camada offline de experimentos (`experiments.py`) as decisoes finais sao comparadas contra `load_evaluation_truth()` para gerar metricas individuais, completas e de ablacao leave-one-out.

## Requisitos e instalacao do zero

- **Python:** 3.11 ou superior (testado em Python 3.14.4 no macOS).
- **Dependencias de runtime:** nenhuma alem da biblioteca padrao Python.
- **Para regenerar o PDF do relatorio (opcional):** `pandoc` + Google Chrome (ja usados para gerar `docs/report/relatorio.pdf`).

Clonagem e verificacao inicial:

```bash
cd /Users/dantecosta/Documents/GitHub/ia-quatro-paradigmas
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Configuracao para execucao ao vivo (`.env.example`)

Para rodar os agentes LLM e Neuro-Simbolico contra uma API real (OpenAI, OpenRouter, Gemini OpenAI-compat ou Ollama local), copie `.env.example` para `.env` e exporte as variaveis no seu shell (nunca versione `.env` nem coloque chaves no codigo):

```bash
cp .env.example .env
# Edite .env com LLM_API_KEY, LLM_BASE_URL e LLM_MODEL
set -a && source .env && set +a
PYTHONPATH=src python3 -m ia_quatro_paradigmas experiment --mode live --output-dir results/live_llm
```

## Comandos principais

| Objetivo | Comando |
|---|---|
| Rodar todos os testes (unitarios, integracao, E2E e smoke) | `PYTHONPATH=src python3 -m unittest discover -s tests -v` |
| Triar um caso especifico com conflito (`CASE-06` ou `CASE-09`) | `PYTHONPATH=src python3 -m ia_quatro_paradigmas triage --case CASE-06 --mode fixture` |
| Rodar comparacao completa + 4 ablacoes leave-one-out (offline) | `PYTHONPATH=src python3 -m ia_quatro_paradigmas experiment --mode fixture --output-dir results/offline_fixture` |
| Rodar comparacao completa + ablacao com LLM real (requer `.env`) | `PYTHONPATH=src python3 -m ia_quatro_paradigmas experiment --mode live --output-dir results/live_llm` |
| Reconstruir o PDF do relatorio a partir do Markdown | `python3 scripts/build_report_pdf.py` |

## Snapshot dos resultados medidos (`fixture_replay_offline`)

Resultados gerados por execucao real de `experiment --mode fixture` sobre os 12 casos sinteticos (`results/offline_fixture/experiment_summary.md`). Regras e Rede Bayesiana executam seus motores reais; LLM e extrator Neuro-Simbolico usam replay offline deterministico.

| Configuracao | Acertos | Acuracia | Conflitos reais | Mudancas vs Completo |
|---|---:|---:|---:|---:|
| Completo (4 agentes) | 11/12 | 91.7% | 4 (`CASE-05`, `06`, `08`, `09`) | 0 |
| `sem_rule_agent` | 12/12 | 100.0% (+8.3 pp) | 4 | 1 (`CASE-05`) |
| `sem_bayesian_agent` | 11/12 | 91.7% (0.0 pp) | 3 | 0 |
| `sem_llm_agent` | 11/12 | 91.7% (0.0 pp) | 4 | 0 |
| `sem_neurosymbolic_agent` | 11/12 | 91.7% (0.0 pp) | 4 | 2 (`CASE-05`, `CASE-06` perde SEV1) |

## Solucao de problemas

- **`ModuleNotFoundError: No module named 'ia_quatro_paradigmas'`:** execute a partir da raiz do repositorio com `PYTHONPATH=src` (ou instale em modo editavel com `pip install -e .`).
- **`Erro de provedor LLM: LLM_API_KEY ausente`:** ocorreu ao usar `--mode live` sem exportar `LLM_API_KEY` (ou `OPENAI_API_KEY`). Use `--mode fixture` para teste offline ou configure `.env`.
- **`LLM_BASE_URL deve usar https://`:** por seguranca, URLs remotas sem TLS sao rejeitadas; apenas `https://` ou `http://localhost` / `http://127.0.0.1` sao aceitos.

## Mapa dos arquivos

```text
ia-quatro-paradigmas/
├── protocols/
│   └── incident_triage_protocol_v1.json     # Protocolo sintetico PROTO-IT-TRIAGE v1.0.0
├── data/
│   ├── cases.json                           # 12 casos sinteticos com gabarito isolado
│   └── llm_fixtures.json                    # Fixtures explicitas de replay offline
├── src/ia_quatro_paradigmas/
│   ├── domain.py                            # Contratos imutaveis e enums
│   ├── dataset.py                           # Loaders com isolamento de gabarito
│   ├── rules/engine.py                      # Motor de regras forward-chaining (2 estratos)
│   ├── bayes/network.py                     # Rede Bayesiana (DAG 8 nos, inferencia exata)
│   ├── llm/provider.py                      # Cliente HTTP OpenAI-compat + FixtureLLMProvider
│   ├── llm/verifier.py                      # Defesa prompt injection + verificador de citacoes
│   ├── agents/                              # rule_agent, bayesian_agent, llm_agent, neurosymbolic_agent
│   ├── coordinator.py                       # Politica explicita de cooperacao e conflitos
│   ├── experiments.py                       # Executor individual, completo e leave-one-out
│   └── cli.py                               # Interface de linha de comando
├── tests/                                   # 15 testes (unitarios, integracao, E2E e smoke)
├── results/offline_fixture/                 # Evidencias medidas em JSON e Markdown
├── scripts/build_report_pdf.py              # Gerador reproduzivel do relatorio PDF
└── docs/
    ├── plan/atdd-plan.md                    # Plano ATDD e criterios Given/When/Then
    ├── research/                            # Catalogo de fontes primarias (NIST, Google SRE)
    ├── decisions/                           # ADRs (ADR-001, ADR-002)
    ├── demo/roteiro-demo-10min.md           # Roteiro cronometrado de 10 min + defesa
    └── report/                              # relatorio.md (editavel) e relatorio.pdf (<=10 pag.)
```
