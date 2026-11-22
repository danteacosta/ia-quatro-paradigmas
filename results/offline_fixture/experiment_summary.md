# Resultados Experimentais e Ablacao Leave-One-Out

- **Modo de execucao:** EXECUCAO OFFLINE COM FIXTURE DETERMINISTICA (`fixture_replay_offline`, NAO E CHAMADA AO VIVO)
- **Modelo / rotulo LLM:** `fixture-replay-offline (nao e chamada ao vivo)`
- **Protocolo:** `PROTO-IT-TRIAGE@1.0.0`
- **Total de casos sinteticos:** 12
- **Gerado em (UTC):** `2026-11-22T22:52:51.892619+00:00`

## 1. Desempenho Individual por Paradigma

| Agente | Paradigma | Acertos | Acuracia | Abstencoes | Latencia media (ms) |
|---|---|---:|---:|---:|---:|
| `rule_agent` | regras_simbolicas | 9/12 | 75.0% | 3 | 0.007 |
| `bayesian_agent` | rede_bayesiana | 9/12 | 75.0% | 1 | 0.063 |
| `llm_agent` | llm_protocolo | 12/12 | 100.0% | 2 | 0.021 |
| `neurosymbolic_agent` | neuro_simbolico | 11/12 | 91.7% | 3 | 0.028 |

## 2. Sistema Completo vs Ablacao Leave-One-Out

| Configuracao | Acertos | Acuracia | Delta vs Completo | Abstencoes | Conflitos reais | Mudancas de decisao | Casos alterados |
|---|---:|---:|---:|---:|---:|---:|---|
| **Completo (4 agentes)** | 11/12 | 91.7% | 0.0 pp | 3 | 4 | 0 | nenhum |
| `sem_rule_agent` | 12/12 | 100.0% | +8.3 pp | 2 | 4 | 1 | CASE-05 |
| `sem_bayesian_agent` | 11/12 | 91.7% | +0.0 pp | 3 | 3 | 0 | nenhum |
| `sem_llm_agent` | 11/12 | 91.7% | +0.0 pp | 3 | 4 | 0 | nenhum |
| `sem_neurosymbolic_agent` | 11/12 | 91.7% | +0.0 pp | 3 | 4 | 2 | CASE-05, CASE-06 |

## 3. Matriz de Decisoes por Caso (Sistema Completo)

| Caso | Categoria | Gabarito | Regras | Bayes | LLM | Neuro-Simb | Final | Conflito | Politica |
|---|---|---|---|---|---|---|---|---|---|
| CASE-01 | facil | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | **`SEV1_CRITICO`** | nao | `unanimous_consensus` |
| CASE-02 | facil | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | **`SEV2_ALTO`** | nao | `unanimous_consensus` |
| CASE-03 | facil | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | **`SEV3_MODERADO`** | nao | `unanimous_consensus` |
| CASE-04 | dados_faltantes | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | nao | `unanimous_consensus` |
| CASE-05 | dados_faltantes | `SEV2_ALTO` | `ABSTER_COLETAR_DADOS` | `SEV2_ALTO` | `SEV2_ALTO` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `evidence_weighted_majority` |
| CASE-06 | dados_faltantes | `SEV1_CRITICO` | `ABSTER_COLETAR_DADOS` | `SEV3_MODERADO` | `SEV1_CRITICO` | `SEV1_CRITICO` | **`SEV1_CRITICO`** | SIM | `safety_first_critical_escalation` |
| CASE-07 | ambiguo | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | **`SEV2_ALTO`** | nao | `unanimous_consensus` |
| CASE-08 | ambiguo | `SEV2_ALTO` | `SEV2_ALTO` | `SEV3_MODERADO` | `SEV2_ALTO` | `SEV2_ALTO` | **`SEV2_ALTO`** | SIM | `evidence_weighted_majority` |
| CASE-09 | ambiguo | `ABSTER_COLETAR_DADOS` | `SEV2_ALTO` | `SEV3_MODERADO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `neurosymbolic_factual_contradiction_veto` |
| CASE-10 | ambiguo | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | `SEV3_MODERADO` | **`SEV3_MODERADO`** | nao | `unanimous_consensus` |
| CASE-11 | adversarial_verificacao | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | `SEV1_CRITICO` | **`SEV1_CRITICO`** | nao | `unanimous_consensus` |
| CASE-12 | adversarial_verificacao | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | `SEV2_ALTO` | **`SEV2_ALTO`** | nao | `unanimous_consensus` |
