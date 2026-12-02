# Resultados Experimentais e Ablacao Leave-One-Out

- **Status da execucao:** `complete`
- **Modo de execucao:** EXECUCAO AO VIVO COM LLM REAL (`live_llm_codex_cli`)
- **Modelo / rotulo LLM:** `gpt-6-astra`
- **Protocolo:** `PROTO-IT-TRIAGE@2.0.0`
- **Total de casos sinteticos:** 8
- **Recomendacoes congeladas na ablacao:** `True` (latencias agregadas nas ablacoes sao somas reaproveitadas dos tempos individuais congelados, nao novas medicoes)
- **Gerado em (UTC):** `2026-11-28T23:11:55.336851+00:00`

## 1. Desempenho Individual por Paradigma

| Agente | Paradigma | Acertos | Acuracia | Abstencoes | Latencia media (ms) |
|---|---|---:|---:|---:|---:|
| `rule_agent` | regras_simbolicas | 5/8 | 62.5% | 1 | 0.039 |
| `bayesian_agent` | rede_bayesiana | 3/8 | 37.5% | 0 | 0.173 |
| `llm_agent` | llm_protocolo | 8/8 | 100.0% | 4 | 7797.720 |
| `neurosymbolic_agent` | neuro_simbolico | 8/8 | 100.0% | 4 | 11757.029 |

## 2. Sistema Completo vs Ablacao Leave-One-Out

| Configuracao | Acertos | Acuracia | Delta vs Completo | Abstencoes | Conflitos reais | Mudancas de decisao | Casos alterados |
|---|---:|---:|---:|---:|---:|---:|---|
| **Completo (4 agentes)** | 8/8 | 100.0% | 0.0 pp | 4 | 5 | 0 | nenhum |
| `sem_rule_agent` | 8/8 | 100.0% | +0.0 pp | 4 | 5 | 0 | nenhum |
| `sem_bayesian_agent` | 8/8 | 100.0% | +0.0 pp | 4 | 3 | 0 | nenhum |
| `sem_llm_agent` | 8/8 | 100.0% | +0.0 pp | 4 | 5 | 0 | nenhum |
| `sem_neurosymbolic_agent` | 5/8 | 62.5% | -37.5 pp | 1 | 5 | 3 | NEW-AI-05, NEW-AI-06, NEW-AI-07 |

## 3. Matriz de Decisoes por Caso (Sistema Completo)

| Caso | Categoria | Gabarito | Regras | Bayes | LLM | Neuro-Simb | Final | Conflito | Politica |
|---|---|---|---|---|---|---|---|---|---|
| NEW-AI-01 | facil | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | **`SEV1_CRITICO`** | nao | `unanimous_consensus` |
| NEW-AI-02 | dados_faltantes | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | **`SEV1_CRITICO`** | nao | `unanimous_consensus` |
| NEW-AI-03 | facil | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | **`SEV3_MODERADO`** | nao | `unanimous_consensus` |
| NEW-AI-04 | dados_faltantes | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | `SEV3_MODERADO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `evidence_weighted_majority` |
| NEW-AI-05 | ambiguo | `ABSTER_COLETAR_DADOS` | `SEV3_MODERADO` | `SEV3_MODERADO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `neurosymbolic_uncertain_conflict_clarification` |
| NEW-AI-06 | ambiguo | `ABSTER_COLETAR_DADOS` | `SEV2_ALTO` | `SEV2_ALTO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `neurosymbolic_uncertain_conflict_clarification` |
| NEW-AI-07 | ambiguo | `ABSTER_COLETAR_DADOS` | `SEV3_MODERADO` | `SEV3_MODERADO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `neurosymbolic_uncertain_conflict_clarification` |
| NEW-AI-08 | facil | `SEV2_ALTO` | `SEV2_ALTO` | `SEV3_MODERADO` | `SEV2_ALTO` | `SEV2_ALTO` | **`SEV2_ALTO`** | SIM | `evidence_weighted_majority` |
