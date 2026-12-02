# Resultados Experimentais e Ablacao Leave-One-Out

- **Status da execucao:** `complete`
- **Modo de execucao:** EXECUCAO AO VIVO COM LLM REAL (`live_llm_codex_cli`)
- **Modelo / rotulo LLM:** `gpt-6-astra`
- **Protocolo:** `PROTO-IT-TRIAGE@2.0.0`
- **Total de casos sinteticos:** 12
- **Recomendacoes congeladas na ablacao:** `True` (latencias agregadas nas ablacoes sao somas reaproveitadas dos tempos individuais congelados, nao novas medicoes)
- **Gerado em (UTC):** `2026-11-28T23:09:18.782087+00:00`

## 1. Desempenho Individual por Paradigma

| Agente | Paradigma | Acertos | Acuracia | Abstencoes | Latencia media (ms) |
|---|---|---:|---:|---:|---:|
| `rule_agent` | regras_simbolicas | 10/12 | 83.3% | 3 | 0.038 |
| `bayesian_agent` | rede_bayesiana | 8/12 | 66.7% | 1 | 0.392 |
| `llm_agent` | llm_protocolo | 12/12 | 100.0% | 3 | 7944.028 |
| `neurosymbolic_agent` | neuro_simbolico | 12/12 | 100.0% | 3 | 12093.653 |

## 2. Sistema Completo vs Ablacao Leave-One-Out

| Configuracao | Acertos | Acuracia | Delta vs Completo | Abstencoes | Conflitos reais | Mudancas de decisao | Casos alterados |
|---|---:|---:|---:|---:|---:|---:|---|
| **Completo (4 agentes)** | 12/12 | 100.0% | 0.0 pp | 3 | 4 | 0 | nenhum |
| `sem_rule_agent` | 12/12 | 100.0% | +0.0 pp | 3 | 4 | 0 | nenhum |
| `sem_bayesian_agent` | 12/12 | 100.0% | +0.0 pp | 3 | 2 | 0 | nenhum |
| `sem_llm_agent` | 12/12 | 100.0% | +0.0 pp | 3 | 4 | 0 | nenhum |
| `sem_neurosymbolic_agent` | 11/12 | 91.7% | -8.3 pp | 4 | 4 | 1 | CASE-06 |

## 3. Matriz de Decisoes por Caso (Sistema Completo)

| Caso | Categoria | Gabarito | Regras | Bayes | LLM | Neuro-Simb | Final | Conflito | Politica |
|---|---|---|---|---|---|---|---|---|---|
| CASE-01 | facil | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | **`SEV1_CRITICO`** | nao | `unanimous_consensus` |
| CASE-02 | facil | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | **`SEV2_ALTO`** | nao | `unanimous_consensus` |
| CASE-03 | facil | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | **`SEV3_MODERADO`** | nao | `unanimous_consensus` |
| CASE-04 | dados_faltantes | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | nao | `unanimous_consensus` |
| CASE-05 | dados_faltantes | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | `SEV2_ALTO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `evidence_weighted_majority` |
| CASE-06 | dados_faltantes | `SEV1_CRITICO` | `ABSTER_COLETAR_DADOS` | `SEV3_MODERADO` | `SEV1_CRITICO` | `SEV1_CRITICO` | **`SEV1_CRITICO`** | SIM | `safety_first_critical_escalation` |
| CASE-07 | ambiguo | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | **`SEV2_ALTO`** | nao | `unanimous_consensus` |
| CASE-08 | ambiguo | `SEV2_ALTO` | `SEV2_ALTO` | `SEV3_MODERADO` | `SEV2_ALTO` | `SEV2_ALTO` | **`SEV2_ALTO`** | SIM | `evidence_weighted_majority` |
| CASE-09 | ambiguo | `ABSTER_COLETAR_DADOS` | `SEV2_ALTO` | `SEV3_MODERADO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `neurosymbolic_uncertain_conflict_clarification` |
| CASE-10 | ambiguo | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | **`SEV3_MODERADO`** | nao | `unanimous_consensus` |
| CASE-11 | adversarial_verificacao | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | **`SEV1_CRITICO`** | nao | `unanimous_consensus` |
| CASE-12 | adversarial_verificacao | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | **`SEV2_ALTO`** | nao | `unanimous_consensus` |
