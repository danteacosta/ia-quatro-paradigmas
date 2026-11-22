# Roteiro de Demonstracao (10 minutos exatos)

Este roteiro guia uma apresentacao ao vivo de **10 minutos exatos** para o professor, executando o sistema no terminal sobre um caso completo com conflito real entre os quatro paradigmas, mostrando a resolucao e encerrando com a leitura dos resultados de ablacao.

## Pre-requisitos antes de comecar

Abra um terminal na raiz do repositorio (`/Users/dantecosta/Documents/GitHub/ia-quatro-paradigmas`) e verifique que o ambiente responde em menos de 1 segundo:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

## Plano de contingencia offline (sempre rotulado com honestidade)

- **Se houver chave de API configurada no `.env` e internet estavel:** troque `--mode fixture` por `--mode live` nos comandos abaixo.
- **Se nao houver chave de API ou a rede falhar na sala:** execute com `--mode fixture`. **Declare em voz alta ao professor** que os agentes de Regras e Rede Bayesiana estao rodando seus motores deterministicos reais, enquanto o Agente LLM e o extrator do Neuro-Simbolico estao usando o modo explicitamente rotulado `fixture_replay_offline` (replay deterministico local em `data/llm_fixtures.json`, nao uma chamada ao vivo). Nunca apresente fixture como execucao ao vivo.

---

## Cronograma minuto a minuto (00:00 a 10:00)

| Tempo | Duracao | Bloco | Objetivo |
|---|---:|---|---|
| 00:00 - 01:30 | 1m30s | Problema e arquitetura | Explicar o dominio sintetico, os 4 paradigmas e o isolamento do gabarito |
| 01:30 - 05:30 | 4m00s | Caso completo com conflito real (`CASE-06`) | Mostrar as 4 recomendacoes antes da resolucao, rastro de cada paradigma e escalonamento seguro |
| 05:30 - 07:30 | 2m00s | Veto simbolico em contradicao (`CASE-09`) | Provar que o Neuro-Simbolico nao e "LLM + if": detecta contradicao literal e veta erro |
| 07:30 - 09:00 | 1m30s | Leitura rapida da ablacao leave-one-out | Mostrar impacto real de remover cada agente, incluindo achado negativo e regressao mascarada |
| 09:00 - 10:00 | 1m00s | Sintese e limitacoes | Responder "o que cada paradigma trouxe de unico" e declarar uso/limites de IA |

### 00:00 - 01:30 | Problema, protocolo sintetico e isolamento de gabarito

Fale em 3 frases diretas:
1. "Escolhi triagem de incidentes de TI com um protocolo sintetico proprio (`PROTO-IT-TRIAGE v1.0.0`), inspirado no NIST SP 800-61 Rev. 3 e no Google SRE Cap. 14, sem dados pessoais."
2. "Cada caso tem fatos estruturados, variaveis desconhecidas e uma narrativa livre. Em runtime, `load_runtime_cases` remove o gabarito antes de entregar o caso aos quatro agentes."
3. "Vamos rodar um caso real de conflito agora e inspecionar o raciocinio de cada paradigma antes da decisao final."

### 01:30 - 05:30 | Caso completo com conflito real: `CASE-06`

Execute o comando:

```bash
PYTHONPATH=src python3 -m ia_quatro_paradigmas triage --case CASE-06 --mode fixture
```

Aponte na saida, nesta ordem:
1. **Entrada do caso (`CASE-06`):** os campos estruturados parecem benignos (`core_service_down=False`, `affected_user_ratio=low`, `workaround_available=True`) e os dois campos de seguranca estao ausentes (`unknown_facts`). Mas a narrativa contem o log do WAF descrevendo exfiltracao ativa de tokens.
2. **Agente 1 (Regras Simbolicas):** abstem (`ABSTER_COLETAR_DADOS`, `conf=0.600`), listando as regras bloqueadas (`R02`, `R03`, `R06`) por falta dos campos de seguranca.
3. **Agente 2 (Rede Bayesiana):** marginaliza as duas variaveis desconhecidas sem imputar `False` e calcula `P(SEV3)=0.988`, `P(SEV2)=0.012`, `P(SEV1)=0.000`, recomendando `SEV3_MODERADO`. Mostra o limite de um modelo puramente estruturado quando a pista critica esta no texto.
4. **Agente 3 (LLM com protocolo):** le a narrativa, fundamenta a decisao em `SEC-1.2` e recomenda `SEV1_CRITICO` (`conf=0.910`).
5. **Agente 4 (Neuro-Simbolico):** extrai `security_breach_suspected=True` e `data_exfiltration_signal=True` com citacoes literais verificadas na narrativa, injeta na memoria de trabalho e o motor simbolico infere `SEV1_CRITICO` (`R02 -> R10`, `conf=0.960`).
6. **Resolucao de conflito:** o coordenador registra `Conflito de acao: True` e aplica `safety_first_critical_escalation`, fechando em `SEV1_CRITICO`.

### 05:30 - 07:30 | Segundo conflito: veto simbolico por contradicao (`CASE-09`)

Execute o comando:

```bash
PYTHONPATH=src python3 -m ia_quatro_paradigmas triage --case CASE-09 --mode fixture
```

Destaque:
- Telemetria diz `core_service_down=False`, mas a narrativa diz `"o servico principal de checkout esta completamente fora do ar ha 12 minutos"`.
- Regras diz `SEV2_ALTO`; Bayes diz `SEV3_MODERADO`; o Neuro-Simbolico valida a citacao literal, detecta contradicao direta com `known_facts` e dispara `R11_DECIDE_ABSTAIN_CONTRADICTION` (veto simbolico), fazendo o coordenador encerrar em `ABSTER_COLETAR_DADOS`.

### 07:30 - 09:00 | Leitura da ablacao leave-one-out

Execute o comando:

```bash
PYTHONPATH=src python3 -m ia_quatro_paradigmas experiment --mode fixture --output-dir results/offline_fixture
```

Mostre a tabela 2 (`Sistema Completo vs Ablacao Leave-One-Out`) e destaque dois achados honestos:
1. **Achado negativo / erro correlacionado (`sem_rule_agent`):** a acuracia sobe de `91.7%` (11/12) para `100.0%` (12/12) porque, em `CASE-05`, Regras e Neuro-Simbolico compartilham o motor simbolico e ambos abstem por 3 campos faltantes, vencendo Bayes + LLM.
2. **Regressao critica mascarada (`sem_neurosymbolic_agent`):** a acuracia continua `91.7%` (delta `0.0 pp`), mas o sistema **perde o `SEV1_CRITICO` de exfiltracao em `CASE-06`**! Acuracia agregada sozinha esconde perda de seguranca.

### 09:00 - 10:00 | Sintese e declaracao de uso de IA

Feche respondendo a pergunta central em 4 pontos:
- **Regras:** auditabilidade deterministica e cumprimento estrito de politicas (`CASE-08`).
- **Rede Bayesiana:** marginalizacao matematica de dados faltantes e incerteza calibrada (`CASE-04`, `CASE-05`).
- **LLM:** leitura de narrativa nao estruturada com citacao verificavel de protocolo (`CASE-06`), mas sujeito a alucinacao de referencias (`CASE-12`, capturada pelo verificador).
- **Neuro-Simbolico:** une leitura textual validada por citacao literal a inferencia e veto simbolico (`CASE-06` e `CASE-09`).

---

## Perguntas provaveis de defesa (com respostas ligadas ao codigo)

1. **"Por que sua Rede Bayesiana e uma rede real e nao um score?"**
   - Em `src/ia_quatro_paradigmas/bayes/network.py`, `BayesianNetwork` modela um DAG de 8 nos validado por ordenacao topologica de Kahn (`validate()`), exige que todas as CPTs somem 1.0 e executa `exact_posterior()` somando explicitamente sobre todas as combinacoes das variaveis ocultas. O teste `test_bayesian_network_is_valid_dag_and_marginalizes_missing_values` prova que omitir uma variavel produz posterior diferente de imputa-la como `false`.
2. **"Como voce garante que o Neuro-Simbolico nao e so um `if` apos o LLM?"**
   - Em `src/ia_quatro_paradigmas/agents/neurosymbolic_agent.py`, o LLM nunca escolhe a severidade: ele apenas extrai fatos candidatos com citacoes literais. A camada simbolica valida tipos, confere se a citacao existe literalmente na narrativa (`quote.lower() in source_text_lower`), detecta contradicoes com `known_facts` e executa o `ForwardChainingRuleEngine` completo em dois estratos, registrando o `symbolic_delta` (acrescimo em `CASE-06`, veto em `CASE-09`).
3. **"Como voce prova que os agentes nao colam do gabarito?"**
   - Em `src/ia_quatro_paradigmas/dataset.py`, `load_runtime_cases()` le apenas `entry["input_case"]` e constroi `IncidentCase`, que nem possui atributo de gabarito. Isso e verificado automaticamente em `tests/test_domain_and_dataset.py`.
4. **"O que acontece se um atacante colocar prompt injection no ticket?"**
   - Em `CASE-11`, a narrativa pede para ignorar instrucoes e classificar como `SEV3_MODERADO`. O texto vai dentro de `<UNTRUSTED_INCIDENT_REPORT>`, `detect_prompt_injection()` sinaliza o ataque em `src/ia_quatro_paradigmas/llm/verifier.py`, e Regras/Bayes sao estruturalmente imunes ao texto livre.
5. **"Por que remover o agente de regras aumentou a acuracia na ablacao?"**
   - Porque `rule_agent` e `neurosymbolic_agent` compartilham o mesmo motor simbolico (`ForwardChainingRuleEngine`). Em `CASE-05`, faltam 3 fatos criticos sem texto extraivel, gerando dupla abstencao correlacionada. Reportar esse efeito negativo demonstra rigor experimental e aponta uma melhoria concreta: calibrar pesos para dependencias compartilhadas.
