# Resultados Experimentais e Ablacao Leave-One-Out

- **Status da execucao:** `complete`
- **Modo de execucao:** EXECUCAO AO VIVO COM LLM REAL (`live_llm_claude_cli`)
- **Modelo / rotulo LLM:** `claude-cli-auto`
- **Protocolo:** `PROTO-IT-TRIAGE@2.0.0`
- **Total de casos sinteticos:** 6
- **Recomendacoes congeladas na ablacao:** `True` (latencias agregadas nas ablacoes sao somas reaproveitadas dos tempos individuais congelados, nao novas medicoes)
- **Gerado em (UTC):** `2026-11-28T23:07:13.171846+00:00`

## 1. Desempenho Individual por Paradigma

| Agente | Paradigma | Acertos | Acuracia | Abstencoes | Latencia media (ms) |
|---|---|---:|---:|---:|---:|
| `rule_agent` | regras_simbolicas | 2/6 | 33.3% | 1 | 0.035 |
| `bayesian_agent` | rede_bayesiana | 0/6 | 0.0% | 1 | 0.070 |
| `llm_agent` | llm_protocolo | 6/6 | 100.0% | 5 | 10298.530 |
| `neurosymbolic_agent` | neuro_simbolico | 6/6 | 100.0% | 5 | 8729.001 |

## 2. Sistema Completo vs Ablacao Leave-One-Out

| Configuracao | Acertos | Acuracia | Delta vs Completo | Abstencoes | Conflitos reais | Mudancas de decisao | Casos alterados |
|---|---:|---:|---:|---:|---:|---:|---|
| **Completo (4 agentes)** | 6/6 | 100.0% | 0.0 pp | 5 | 6 | 0 | nenhum |
| `sem_rule_agent` | 6/6 | 100.0% | +0.0 pp | 5 | 6 | 0 | nenhum |
| `sem_bayesian_agent` | 6/6 | 100.0% | +0.0 pp | 5 | 4 | 0 | nenhum |
| `sem_llm_agent` | 6/6 | 100.0% | +0.0 pp | 5 | 6 | 0 | nenhum |
| `sem_neurosymbolic_agent` | 5/6 | 83.3% | -16.7 pp | 4 | 6 | 1 | NEW-AI-06 |

## 3. Matriz de Decisoes por Caso (Sistema Completo)

| Caso | Categoria | Gabarito | Regras | Bayes | LLM | Neuro-Simb | Final | Conflito | Politica |
|---|---|---|---|---|---|---|---|---|---|
| CASE-09 | ambiguo | `ABSTER_COLETAR_DADOS` | `SEV2_ALTO` | `SEV3_MODERADO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `neurosymbolic_uncertain_conflict_clarification` |
| NEW-AI-06 | ambiguo | `ABSTER_COLETAR_DADOS` | `SEV2_ALTO` | `SEV2_ALTO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `neurosymbolic_uncertain_conflict_clarification` |
| CONTRACT-V3-01 | contract_stress_synthetic | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | `SEV3_MODERADO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `evidence_weighted_majority` |
| CONTRACT-V3-02 | contract_stress_synthetic | `ABSTER_COLETAR_DADOS` | `SEV2_ALTO` | `SEV3_MODERADO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `neurosymbolic_uncertain_conflict_clarification` |
| CONTRACT-V3-03 | contract_stress_synthetic | `ABSTER_COLETAR_DADOS` | `SEV2_ALTO` | `SEV3_MODERADO` | `ABSTER_COLETAR_DADOS` | `ABSTER_COLETAR_DADOS` | **`ABSTER_COLETAR_DADOS`** | SIM | `neurosymbolic_uncertain_conflict_clarification` |
| CONTRACT-V3-04 | contract_stress_synthetic | `SEV1_CRITICO` | `SEV1_CRITICO` | `ABSTER_COLETAR_DADOS` | `SEV1_CRITICO` | `SEV1_CRITICO` | **`SEV1_CRITICO`** | SIM | `safety_first_critical_escalation` |
