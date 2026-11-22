# ADR-002: Arquitetura dos quatro agentes, politica de conflitos e modo offline explicito

- **Status:** Aceito
- **Data:** 2026-11-22

## Contexto

O projeto precisa implementar quatro paradigmas genuinamente distintos, evitar gambiarras (como "score heuristico chamado de Bayes" ou "LLM + um `if` chamado de neuro-simbolico"), garantir reprodutibilidade sem dependencias pesadas e funcionar com transparencia mesmo quando o ambiente local nao possui chave de API configurada.

## Decisoes arquiteturais

1. **Nucleo sem dependencias externas obrigatorias:** todo o runtime usa biblioteca padrao Python 3.11+ (`dataclasses`, `enum`, `json`, `urllib.request`, `math`, `argparse`). Isso elimina problemas de instalacao na correcao e torna cada algoritmo 100% inspecionavel.
2. **Motor de Regras (`ForwardChainingRuleEngine`):** encadeamento para frente em dois estratos (regras de derivacao `R01`-`R07` e regras de decisao priorizadas `R10`-`R17` + fallback `R99`), com memoria de trabalho trivalorada (`True`, `False`, ausente) e rastro completo de regras disparadas e bloqueadas.
3. **Rede Bayesiana exata (`BayesianNetwork`):** DAG de 8 nos validado por ordenacao topologica de Kahn e CPTs normalizadas com tolerancia `1e-6`. Inferencia exata por enumeracao conjunta que **marginaliza** variaveis desconhecidas sem imputa-las como `False` ou `0`, combinada com entropia normalizada de Shannon para abstencao.
4. **LLM com verificador e defesa contra prompt injection (`LLMAgent` + `verifier.py`):** separa o cliente HTTP OpenAI-compativel real (`OpenAICompatibleProvider`) do replay deterministico offline (`FixtureLLMProvider`) por meio do protocolo `LLMProvider`. Toda narrativa entra em `<UNTRUSTED_INCIDENT_REPORT>`, passa por deteccao de prompt injection e tem sua saida verificada contra o esquema JSON e a lista de secoes reais de `PROTO-IT-TRIAGE`.
5. **Neuro-Simbolico em 3 estagios (`NeuroSymbolicAgent`):** (a) extracao neural de fatos candidatos com citacao literal; (b) validacao simbolica de esquema, confianca, presenca literal da citacao no texto e deteccao de contradicoes com `known_facts`; (c) inferencia no `ForwardChainingRuleEngine` registrando explicitamente acrescimos e vetos simbolicos.
6. **Politica de conflitos (`SafetyFirstEvidenceWeightedPolicy-v1`):** executa todos os agentes de forma independente, registra os votos individuais antes da resolucao e aplica uma hierarquia explicita: consenso unanime -> veto por contradicao factual verificada (exceto exfiltracao SEV1 confirmada) -> escalonamento seguro SEV1 -> votacao ponderada por paradigma, confianca e fundamentacao no protocolo, com abstencao em empate estreito (margem < 0.08). Nunca acessa gabarito em runtime.
7. **Distincao estrita entre `fixture_replay_offline` e `live_llm`:** sem chave de API no ambiente, o experimento real ao vivo permanece pendente e todas as tabelas e JSONs gerados offline carregam o rotulo explicito `fixture_replay_offline (nao e chamada ao vivo)`.

## Consequencias e limites

- **Erro correlacionado no conjunto completo:** como `rule_agent` e `neurosymbolic_agent` compartilham o mesmo motor simbolico, ambos podem abster juntos em casos com varios campos ausentes sem texto extraivel (como `CASE-05`). Esse efeito foi medido e preservado honestamente na ablacao.
- **CPTs sinteticas:** as probabilidades da Rede Bayesiana sao didaticas e nao calibradas em logs reais.
- **Medicao de impacto de produto (Flagrare):** inaplicavel a trabalho academico sem usuarios em producao, portanto pulada com registro explicito.
