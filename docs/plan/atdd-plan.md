# Plano ATDD: Sistema Multiagente com Quatro Paradigmas de IA

## Scope

Construir o sistema executavel `ia-quatro-paradigmas` para triagem didatica de incidentes de TI usando quatro agentes de paradigmas distintos (Motor de Regras Simbolico, Rede Bayesiana exata, LLM fundamentado em protocolo versionado e agente Neuro-Simbolico), um coordenador de cooperacao e resolucao de conflitos, uma base sintetica de 12 casos com isolamento estrito de gabarito, executor de comparacao completa e ablacao leave-one-out, relatorio tecnico em PDF (ate 10 paginas) e roteiro cronometrado de demonstracao de 10 minutos.

## Codebase Findings

- Diretorio escolhido: `/Users/dantecosta/Documents/GitHub/ia-quatro-paradigmas` (repositorio git independente, sem interferencia com outros projetos em `/Users/dantecosta/Documents/GitHub`).
- Ambiente local verificado: Python 3.14.4, `git`, `pandoc`, `pdfinfo` e Google Chrome disponiveis; chaves de API de LLM (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `OPENROUTER_API_KEY`) estao ausentes no ambiente atual.
- Consequencia arquitetural: o núcleo executa apenas com biblioteca padrao Python (zero dependencias externas obrigatorias em runtime), oferece provedor HTTP OpenAI-compativel real para execucao ao vivo via `.env` e modo explicito `fixture` (`fixture_replay_offline`) para reproducao deterministica offline, sempre rotulado como fixture e nunca como chamada real.

## Acceptance Tests

1. **AT-01 (Isolamento de gabarito e contratos dos 4 agentes)**
   - **Given** a base sintetica de 12 casos e o protocolo versionado `PROTO-IT-TRIAGE v1.0.0`
   - **When** o sistema carrega os casos em runtime e executa os quatro agentes sobre qualquer caso
   - **Then** nenhum objeto recebido pelos agentes contem o gabarito esperado, e cada agente retorna um contrato estruturado com decisao valida, nivel de confianca em `[0, 1]`, flag de abstencao, evidencias rastreaveis, notas de incerteza e rastro especifico do paradigma.

2. **AT-02 (Inferencia real por paradigma: marginalizacao Bayesiana, encadeamento simbolico e veto neuro-simbolico)**
   - **Given** um caso com variaveis faltantes (`CASE-04` ou `CASE-05`), um caso com pista critica apenas no texto livre (`CASE-06`) e um caso com contradicao entre telemetria e narrativa (`CASE-09`)
   - **When** os agentes sao executados individualmente
   - **Then** a Rede Bayesiana marginaliza variaveis ausentes sem imputa-las como `False` ou `0` e soma de probabilidades igual a 1.0; o Motor de Regras registra o encadeamento de fatos derivados e regras disparadas; e o Neuro-Simbolico demonstra pelo menos um acrescimo relevante via extracao validada (`CASE-06`) e um veto simbolico por contradicao (`CASE-09`).

3. **AT-03 (Verificacao de protocolo, defesa contra prompt injection e falha graciosa do LLM)**
   - **Given** um caso com tentativa de prompt injection na narrativa (`CASE-11`), uma resposta bruta de LLM contendo secao inexistente (`CASE-12`) e uma simulacao de timeout/indisponibilidade do provedor
   - **When** o agente LLM processa cada cenario
   - **Then** a tentativa de injecao e detectada e sinalizada sem sequestrar a decisao critica, referencias inexistentes sao removidas e penalizadas pelo verificador pos-chamada, e timeout/indisponibilidade resultam em `ABSTER_COLETAR_DADOS` sem fabricar consenso.

4. **AT-04 (Resolucao explicita de conflitos com ao menos 2 conflitos reais observados)**
   - **Given** o conjunto completo de 12 casos executados pelos 4 agentes
   - **When** o coordenador consolida as recomendacoes individuais
   - **Then** as recomendacoes individuais sao preservadas antes da resolucao, a politica de resolucao explica o motivo da decisao final sem consultar gabarito, e ocorrem pelo menos 2 conflitos reais entre agentes comprovados em execucao.

5. **AT-05 (Comparacao completa, ablacao leave-one-out e CLI ponta a ponta)**
   - **Given** o comando de CLI para executar um caso unico, a bateria completa e as 4 configuracoes leave-one-out
   - **When** o usuario invoca a CLI como subprocesso real (E2E)
   - **Then** o comando encerra com codigo 0, gera artefatos JSON e Markdown reproduziveis com metricas individuais, completas e de ablacao, identificando explicitamente o modo de execucao (`fixture_replay_offline` ou `live_llm`).

## Implementation Plan

1. **Dominio, contratos e protocolo (`src/ia_quatro_paradigmas/domain.py`, `protocols/incident_triage_protocol_v1.json`)**: tipos imutaveis (`Decision`, `TriState`, `IncidentCase`, `EvaluationTruth`, `AgentRecommendation`, `CoordinationResult`), loader com isolamento de gabarito e validador de protocolo.
2. **Base de 12 casos e fixtures explicitas (`data/cases.json`, `data/llm_fixtures.json`)**: 12 casos sinteticos cobrindo facil, dados faltantes, ambiguo e verificacao/adversarial, mais fixtures versionadas e claramente rotuladas para replay offline.
3. **Motor de Regras (`src/ia_quatro_paradigmas/rules/engine.py`, `src/ia_quatro_paradigmas/agents/rule_agent.py`)**: encadeamento para frente em dois estratos com memoria de trabalho trivalorada e rastro completo.
4. **Rede Bayesiana exata (`src/ia_quatro_paradigmas/bayes/network.py`, `src/ia_quatro_paradigmas/agents/bayesian_agent.py`)**: DAG validado (8 nos), CPTs normalizadas e documentadas, inferencia exata por marginalizacao e entropia de Shannon para abstencao.
5. **Cliente LLM e Agente LLM (`src/ia_quatro_paradigmas/llm/provider.py`, `src/ia_quatro_paradigmas/llm/verifier.py`, `src/ia_quatro_paradigmas/agents/llm_agent.py`)**: cliente HTTP OpenAI-compativel real, provedor fixture offline, detector de prompt injection e verificador de esquema e citacoes.
6. **Agente Neuro-Simbolico (`src/ia_quatro_paradigmas/agents/neurosymbolic_agent.py`)**: pipeline em 3 estagios (extracao estruturada com citacao textual, validacao de esquema/substrings e deteccao de contradicoes, inferencia/veto no `RuleEngine`).
7. **Coordenador e executor de ablacao (`src/ia_quatro_paradigmas/coordinator.py`, `src/ia_quatro_paradigmas/experiments.py`, `src/ia_quatro_paradigmas/cli.py`)**: politica de resolucao explicita, avaliacao individual, completa e leave-one-out, e CLI executavel.
8. **Testes, relatorio PDF e documentacao (`tests/`, `docs/report/`, `docs/demo/`, `docs/decisions/`, `README.md`)**: testes unitarios, de integracao e E2E de CLI, geracao do relatorio PDF (<= 10 paginas) e verificacao completa Flagrare.

## Structural Decisions

- **Strategy (`LLMProvider` protocol)**: isola a fronteira externa de rede entre chamadas HTTP reais (`OpenAICompatibleProvider`) e replay deterministico offline (`FixtureLLMProvider`), permitindo testar contratos e falhas sem mockar logica interna.
- **Pipeline em 3 estagios no Neuro-Simbolico**: separa extracao neural, validacao/fusao simbolica de contradicoes e inferencia por regras, garantindo que o motor simbolico acrescente ou vete conclusoes sobre fatos validados.
- **Sem padroes adicionais**: coordenador, motor de regras e rede bayesiana sao funcoes e classes diretas sem fabricas abstratas ou camadas desnecessarias.

## Risks / Open Questions

- **Ausencia de chave de API no ambiente local**: a execucao ao vivo com LLM real fica pronta e testada no contrato HTTP, mas o experimento ao vivo permanece registrado como pendente ate Dante fornecer uma chave em `.env`. Os resultados executados nesta sessao serao rotulados explicitamente como `fixture_replay_offline` (com Regras e Rede Bayesiana 100% reais e deterministicas).
- **Medicao de impacto de produto (Flagrare)**: inaplicavel a coursework academico sem usuarios em producao; pulada com justificativa registrada.
