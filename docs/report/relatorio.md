# Comparacao de Quatro Paradigmas de Inteligencia Artificial na Triagem Multiagente de Incidentes de TI

**Autor:** Dante Costa  
**Disciplina:** Inteligencia Artificial (Avaliacao Unica / Projetão)  
**Repositorio:** `ia-quatro-paradigmas` (versao `1.0.0`)  
**Data:** 22 de novembro de 2026  

> **Aviso de transparencia experimental:** Os resultados numericos apresentados neste relatorio provem de execucao real do codigo sobre 12 casos sinteticos (`results/offline_fixture/experiment_results.json`). Os agentes de **Regras Simbolicas** e **Rede Bayesiana** executam seus motores deterministicos reais; por ausencia de chave de API no ambiente local no momento da geracao, o **Agente LLM** e o extrator do **Agente Neuro-Simbolico** executam em modo explicitamente rotulado `fixture_replay_offline` (replay deterministico local em `data/llm_fixtures.json`, nao uma chamada ao vivo). O cliente HTTP real (`OpenAICompatibleProvider`) esta implementado e testado em contrato; a bateria ao vivo (`--mode live`) permanece registrada como pendente ate configuracao da chave em `.env`.

---

## 1. Problema, dominio escolhido e protocolo sintetico

A especificacao do projeto exige comparar quatro paradigmas de IA (motor de regras, Rede Bayesiana, LLM e neuro-simbolico) em um sistema multiagente cooperativo com resolucao explicita de conflitos e estudo de ablacao, sem impor um dominio obrigatorio. Como decisao de implementacao (registrada em `docs/decisions/ADR-001-domain-and-protocol.md`), escolheu-se a **triagem de incidentes de TI**, um dominio sem dados pessoais e sem decisoes reais sobre individuos, no qual convivem regras deterministicas de seguranca, telemetria incompleta, relatos textuais livres e contradicoes entre monitoramento automatico e operadores.

Para fundamentar os agentes sem inventar clausulas atribuindo-as a normas oficiais, definiu-se o protocolo local, versionado e explicitamente sintetico **`PROTO-IT-TRIAGE v1.0.0`** (`protocols/incident_triage_protocol_v1.json`, `is_synthetic: true`). Suas oito secoes (`SEC-1.1` a `SEC-4.2`) classificam cada incidente em uma de quatro decisoes: `SEV1_CRITICO`, `SEV2_ALTO`, `SEV3_MODERADO` ou `ABSTER_COLETAR_DADOS`. O protocolo inspira-se em duas fontes primarias verificaveis: o **NIST SP 800-61 Rev. 3 (2025)**, para priorizacao de contencao diante de exfiltracao ou suspeita cibernetica, e o **Google SRE Book, Cap. 14 (2016)**, para severidade baseada em impacto ao usuario e postura conservadora ("when in doubt, declare"). Os limiares numericos e o mapeamento exato de secoes sao convencoes didaticas deste projeto.

---

## 2. Arquitetura e papel de cada agente

Todos os agentes compartilham o mesmo contrato de entrada e saida (`src/ia_quatro_paradigmas/domain.py`): recebem um `IncidentCase` (titulo, narrativa, `known_facts`, `unknown_facts` e `telemetry_notes`, sem qualquer acesso ao gabarito) mais o `ProtocolDocument`, e retornam um `AgentRecommendation` imutavel contendo decisao, confianca em `[0, 1]`, flag `abstained`, evidencias rastreaveis, notas de incerteza, latencia, modo de execucao e o `paradigm_trace` especifico de cada paradigma.

| Agente | Paradigma | Mecanismo central | Tipo de explicacao | Principal limite |
|---|---|---|---|---|
| `rule_agent` | Regras Simbolicas | Encadeamento para frente em 2 estratos (`R01`-`R17`, `R99`) | Rastro de fatos derivados, regras disparadas e bloqueadas | Cego ao texto livre; rigido quando faltam 3+ campos |
| `bayesian_agent` | Rede Bayesiana | DAG de 8 nos com CPTs normalizadas e inferencia exata | Posterior `P(Severity|E)`, entropia e variaveis marginalizadas | Cego ao texto livre; sintomas normais diluem regra de politica |
| `llm_agent` | LLM com Protocolo | Prompt delimitado + verificador de esquema e secoes | Justificativa textual com IDs de secoes verificadas | Sujeito a alucinacao de citacoes, injecao e estocasticidade |
| `neurosymbolic_agent` | Neuro-Simbolico | 3 estagios: extracao -> validacao/contradicao -> regras | Citacoes literais verificadas + delta simbolico (acrescimo/veto) | Depende do extrator neural; herda rigidez simbolica sem texto |

### 2.1 Agente 1: Motor de Regras Simbolico (`rules/engine.py`, `agents/rule_agent.py`)

Implementa um motor real de encadeamento para frente (`ForwardChainingRuleEngine`) sobre memoria de trabalho trivalorada (`True`, `False`, desconhecido). No **Estrato 1 (Derivacao)**, sete regras (`R01` a `R07`) inferem fatos intermediarios como `derived_major_outage`, `derived_critical_security`, `derived_degradation_no_workaround` e `derived_insufficient_telemetry` (quando 3 ou mais fatos criticos estao ausentes). No **Estrato 2 (Decisao)**, oito regras priorizadas (`R10` a `R17`, mais fallback `R99`) determinam a classificacao final. Cada execucao registra a ordem exata de disparo e quais regras foram bloqueadas por fatos ausentes.

### 2.2 Agente 2: Rede Bayesiana Exata (`bayes/network.py`, `agents/bayesian_agent.py`)

Implementa uma Rede Bayesiana discreta real em um **DAG de 8 nos**: `IncidentSeverity` (raiz com priori didatica `SEV1=0.20, SEV2=0.35, SEV3=0.45`), `security_breach_suspected`, `data_exfiltration_signal` (filho de `IncidentSeverity` e `security_breach_suspected`), `core_service_down`, `affected_user_ratio`, `error_rate_high`, `workaround_available` e `recent_deploy`. A validacao automatica (`validate()`) verifica aciclicidade por ordenacao topologica de Kahn e normalizacao de todas as CPTs (`soma = 1.0`, tolerancia `1e-6`).

A inferencia `exact_posterior()` calcula $P(\text{IncidentSeverity} \mid E)$ por enumeracao exata da distribuicao conjunta, **marginalizando todas as variaveis ausentes** sem jamais imputa-las como `false` ou `0`. O teste automatizado `test_bayesian_network_is_valid_dag_and_marginalizes_missing_values` comprova que omitir variaveis gera posterior distinto de imputa-las como `false`. A politica de abstencao combina tres criterios: menos de 2 variaveis observadas, posterior maximo abaixo de `0.55` ou entropia normalizada de Shannon acima de `0.85`. As CPTs sao didaticas sinteticas (piramide operacional `SEV3 > SEV2 > SEV1`) e nao representam frequencias empiricas de producao.

### 2.3 Agente 3: LLM Fundamentado em Protocolo (`llm/provider.py`, `llm/verifier.py`, `agents/llm_agent.py`)

Injeta o texto integral versionado de `PROTO-IT-TRIAGE v1.0.0` no prompt e isola a narrativa do incidente dentro das tags `<UNTRUSTED_INCIDENT_REPORT>...</UNTRUSTED_INCIDENT_REPORT>`. Antes da chamada, `detect_prompt_injection()` inspeciona padroes de sequestro de instrucoes (testado em `CASE-11`). Apos a resposta JSON, `verify_triage_payload()` valida esquema, faixa de confianca e verifica cada secao citada contra `protocol.section_ids()`. Referencias inexistentes (como `SEC-9.9` em `CASE-12`) sao removidas, registradas em `invalid_sections_removed` e penalizam a confianca em `-0.15` por citacao invalida; se nenhuma secao valida restar, a decisao e rebaixada para `ABSTER_COLETAR_DADOS`. Em caso de timeout ou indisponibilidade do provedor (`LLMProviderError`), o agente abstem com seguranca (`provider_unavailable=True`) sem fabricar consenso.

### 2.4 Agente 4: Agente Neuro-Simbolico (`agents/neurosymbolic_agent.py`)

Combina genuinamente o mundo neural e o simbolico em **tres estagios auditaveis** (nao e uma chamada de LLM seguida de um `if`):

1. **Extracao neural estruturada:** o LLM atua exclusivamente como extrator de fatos candidatos a partir da narrativa livre, obrigado a devolver um trecho literal (`quote`) e nivel de confianca, preservando ausencias como desconhecido.
2. **Validacao simbolica e deteccao de contradicoes:** a camada simbolica descarta fatos fora do esquema, abaixo da confianca minima (`0.65`) ou cuja `quote` nao apareca literalmente na narrativa (bloqueando alucinacoes de extracao). Se um fato extraido contradisser `known_facts`, o agente registra uma `contradiction` explicita e remove o fato contestado em vez de sobrescreve-lo silenciosamente.
3. **Inferencia e veto no motor simbolico:** a memoria de trabalho enriquecida (com flag `has_factual_contradiction`) alimenta o `ForwardChainingRuleEngine`. O rastro registra o `symbolic_delta`: em **`CASE-06`**, a extracao validada dos logs do WAF acrescenta `security_breach_suspected=True` e `data_exfiltration_signal=True`, permitindo ao motor inferir `SEV1_CRITICO` (onde regras puras abstinham); em **`CASE-09`**, a contradicao literal entre `core_service_down=False` e a narrativa aciona `R11_DECIDE_ABSTAIN_CONTRADICTION`, **vetando** o rebaixamento prematuro para `SEV2_ALTO`/`SEV3_MODERADO`.

---

## 3. Cooperacao e politica de resolucao de conflitos

O `ConflictCoordinator` (`src/ia_quatro_paradigmas/coordinator.py`) executa todos os agentes ativos de forma independente, armazena integralmente `recommendations_before_resolution` e aplica a politica deterministica **`SafetyFirstEvidenceWeightedPolicy-v1`**, sem nunca consultar gabarito:

1. **Consenso unanime (`unanimous_consensus`):** se todos os agentes convergem, adota-se a decisao comum.
2. **Veto por contradicao factual verificada (`neurosymbolic_factual_contradiction_veto`):** se o Neuro-Simbolico detectou contradicao literal entre telemetria e narrativa e nao ha exfiltracao `SEV1` confirmada, resolve-se para `ABSTER_COLETAR_DADOS` (`SEC-4.2`).
3. **Assimetria de seguranca critica (`safety_first_critical_escalation`):** inspirada no principio "when in doubt, declare" do Google SRE, se ao menos dois agentes recomendam `SEV1_CRITICO` (ou se a regra deterministica de exfiltracao `R10` disparou, ou se 1 agente recomenda `SEV1` com $P_{\text{Bayes}}(\text{SEV1}) \ge 0.35$), escala-se para `SEV1_CRITICO`.
4. **Maioria ponderada por evidencia (`evidence_weighted_majority`):** soma-se o peso de cada paradigma (`neuro_simbolico=1.25`, `regras_simbolicas=1.10`, `rede_bayesiana=1.00`, `llm_protocolo=0.95`) multiplicado pela confianca e por um fator de fundamentacao no protocolo (`1.05` com citacao valida, penalizado por `0.85` se houve citacao invalida removida). Se a margem normalizada entre o 1o e o 2o colocados for menor que `0.08`, o coordenador abstem (`unresolved_conflict_tie_abstain`).

---

## 4. Base de casos sinteticos e metodologia de avaliacao

A base `data/cases.json` (`IT-TRIAGE-SYNTH-12`) contem **12 casos sinteticos** divididos em quatro categorias: **3 faceis** (`CASE-01` a `CASE-03`), **3 com dados faltantes** (`CASE-04` a `CASE-06`), **4 ambiguos** (`CASE-07` a `CASE-10`) e **2 de estresse de verificacao/adversarial** (`CASE-11` com prompt injection; `CASE-12` com citacao inexistente `SEC-9.9` na fixture). Cada caso traz narrativa, fatos conhecidos/desconhecidos, gabarito esperado, secoes de `PROTO-IT-TRIAGE` e justificativa. Em runtime, `load_runtime_cases()` remove integralmente o bloco `evaluation` (comprovado em `tests/test_domain_and_dataset.py`).

Os criterios de avaliacao definidos antes da execucao foram: (a) acuracia exata frente ao gabarito (`correct/12`); (b) taxa de abstencao; (c) numero de conflitos reais comprovados em execucao; (d) mudancas de decisao e impacto de seguranca na ablacao leave-one-out; e (e) latencia media por caso.

---

## 5. Resultados experimentais e ablacao leave-one-out

Os dados abaixo foram coletados diretamente de `results/offline_fixture/experiment_results.json` (modo `fixture_replay_offline`, 12 casos sinteticos).

### 5.1 Desempenho individual por paradigma

| Agente | Paradigma | Acertos | Acuracia | Abstencoes | Latencia media (ms) | Erros observados |
|---|---|---:|---:|---:|---:|---|
| `rule_agent` | Regras Simbolicas | 9/12 | 75.0% | 3 | 0.007 | `CASE-05`, `CASE-06`, `CASE-09` |
| `bayesian_agent` | Rede Bayesiana | 9/12 | 75.0% | 1 | 0.063 | `CASE-06`, `CASE-08`, `CASE-09` |
| `llm_agent` | LLM + Verificador | 12/12 | 100.0% | 2 | 0.021 | Nenhum na fixture (`SEC-9.9` removida em `CASE-12`) |
| `neurosymbolic_agent` | Neuro-Simbolico | 11/12 | 91.7% | 3 | 0.028 | `CASE-05` (herdou abstencao simbolica) |

*Nota critica sobre o 100% do `llm_agent`:* esse resultado ocorre no replay deterministico de fixture, nao em chamadas estocasticas ao vivo. Em execucao real com LLM, espera-se variabilidade entre rodadas, latencia de centenas de milissegundos e potencial taxa de erro nao nula; por isso o relatorio nao conclui superioridade absoluta do LLM a partir da fixture.

### 5.2 Comparacao completa e quatro configuracoes leave-one-out

| Configuracao | Acertos | Acuracia | Delta vs Completo | Abstencoes | Conflitos reais | Mudancas de decisao | Casos alterados |
|---|---:|---:|---:|---:|---:|---:|---|
| **Completo (4 agentes)** | 11/12 | 91.7% | 0.0 pp | 3 | 4 | 0 | nenhum |
| `sem_rule_agent` | 12/12 | 100.0% | +8.3 pp | 2 | 4 | 1 | `CASE-05` |
| `sem_bayesian_agent` | 11/12 | 91.7% | 0.0 pp | 3 | 3 | 0 | nenhum |
| `sem_llm_agent` | 11/12 | 91.7% | 0.0 pp | 3 | 4 | 0 | nenhum |
| `sem_neurosymbolic_agent` | 11/12 | 91.7% | 0.0 pp | 3 | 4 | 2 | `CASE-05`, `CASE-06` |

### 5.3 Analise dos 4 conflitos reais e dos achados da ablacao

Quatro conflitos reais emergiram naturalmente da execucao dos agentes (superando o minimo de 2 exigido):

1. **`CASE-05` (Telemetria parcial pos-deploy):** `rule_agent` e `neurosymbolic_agent` abstem por faltarem 3 fatos criticos (`R07`), enquanto `bayesian_agent` (marginalizando variaveis ausentes) e `llm_agent` recomendam `SEV2_ALTO`. No conjunto completo, a soma dos dois pesos simbolicos vence e o sistema abstem (erro frente ao gabarito `SEV2_ALTO`). **Achado negativo relevante:** na ablacao `sem_rule_agent`, a acuracia **sobe** de 91.7% para 100.0% (+8.3 pp) porque remove a dupla contagem de erros correlacionados entre dois agentes que compartilham o mesmo motor simbolico.
2. **`CASE-06` (Exfiltracao apenas na narrativa):** `rule_agent` abstem (`0.600`), `bayesian_agent` calcula `P(SEV3)=0.988` (cego ao texto), enquanto `llm_agent` (`0.910`) e `neurosymbolic_agent` (`0.960`, apos extrair citacoes literais e disparar `R02/R10`) recomendam `SEV1_CRITICO`. O coordenador resolve para `SEV1_CRITICO` por `safety_first_critical_escalation`. **Achado critico mascarado na ablacao:** em `sem_neurosymbolic_agent`, a acuracia agregada permanece em `91.7%` (delta nulo de `0.0 pp`), mas duas decisoes mudam: ganha `CASE-05` e **perde o `SEV1_CRITICO` de exfiltracao em `CASE-06`**, demonstrando que acuracia agregada sem analise por severidade mascara regressoes graves de seguranca.
3. **`CASE-08` (Suspeita de seguranca com metricas normais):** `bayesian_agent` recomenda `SEV3_MODERADO` puxado pelos sintomas operacionais baixos, enquanto `rule_agent`, `llm_agent` e `neurosymbolic_agent` impoem a regra de politica `SEC-2.3` (`SEV2_ALTO`). Na ablacao `sem_bayesian_agent`, os conflitos caem de 4 para 3 e nenhuma decisao final muda (resultado nulo no ensemble, embora Bayes siga unico na capacidade de marginalizacao em `CASE-05`).
4. **`CASE-09` (Contradicao telemetria vs relato):** `rule_agent` recomenda `SEV2_ALTO` e `bayesian_agent` recomenda `SEV3_MODERADO`, mas `neurosymbolic_agent` detecta a contradicao literal em `core_service_down` e dispara o veto `R11`, levando o coordenador a `ABSTER_COLETAR_DADOS`.

---

## 6. Resposta a pergunta central: o que cada paradigma trouxe de unico?

- **Motor de Regras Simbolico:** trouxe **auditabilidade deterministica e imposicao estrita de politicas** (`CASE-08`), com rastro exato de derivacoes e bloqueios, alem de imunidade estrutural a prompt injection (`CASE-11`). Nao le narrativa livre e sofre rigidez quando faltam campos (`CASE-05`, `CASE-06`).
- **Rede Bayesiana Exata:** trouxe **tratamento matematicamente principiado de dados faltantes via marginalizacao** e quantificacao continua de incerteza via entropia de Shannon (`CASE-04`, `CASE-05`), permitindo decidir com telemetria parcial sem imputacoes arbitrarias. Seu limite e ser cega ao texto livre e deixar sintomas operacionais normais diluírem uma politica dura de seguranca (`CASE-08`).
- **LLM Fundamentado em Protocolo:** trouxe **compreensao de narrativas nao estruturadas** e vinculacao textual as secoes do protocolo (`CASE-06`, `CASE-09`), mas exige verificacao externa rigorosa para conter alucinacao de citacoes (`SEC-9.9` capturada em `CASE-12`), tentativas de prompt injection (`CASE-11`) e risco de indisponibilidade/estocasticidade.
- **Agente Neuro-Simbolico:** trouxe a **ponte verificavel entre texto livre e garantia simbolica**. Ele nao delega a decisao ao LLM: usa a extracao neural apenas para propor fatos com citacao literal conferida no texto e entrega a inferencia final ao motor de regras. Com isso, superou as regras puras em `CASE-06` (acrescimo simbolico) e vetou a falha da telemetria em `CASE-09` (veto por contradicao), provando valor concreto na ablacao ao impedir a perda de um incidente `SEV1_CRITICO`.

---

## 7. Declaracao obrigatoria de uso de LLM, limitacoes e revisao

### 7.1 Uso de LLM no sistema
- **Arquitetura de chamada:** `OpenAICompatibleProvider` (`src/ia_quatro_paradigmas/llm/provider.py`), configurado via `.env` (`LLM_MODEL=gpt-4o-mini`, `LLM_TEMPERATURE=0.2`, `LLM_SEED=42`, `LLM_TIMEOUT_SECONDS=20`, exigindo HTTPS para endpoints remotos).
- **Onde e usado:** no `LLMAgent` (triagem fundamentada em `PROTO-IT-TRIAGE v1.0.0`) e no Estagio 1 do `NeuroSymbolicAgent` (extracao de fatos com citacao literal).
- **Verificacao das saidas:** validacao de esquema JSON, checagem de existencia das secoes citadas contra `protocol.section_ids()`, verificacao de substring literal das `quotes` na narrativa, deteccao de prompt injection e abstencao automatica em timeout/erro.
- **Estado atual da execucao:** os numeros deste relatorio foram obtidos com `FixtureLLMProvider` (`fixture_replay_offline`) por ausencia de chave de API no ambiente local. Execucoes ao vivo (`--mode live`) devem registrar multiplas repeticoes para avaliar estabilidade estocastica.

### 7.2 Uso de IA no desenvolvimento
Este repositorio (codigo Python, base sintetica de 12 casos, protocolo didatico, fixtures offline, testes automatizados e rascunhos da documentacao e deste relatorio) foi desenvolvido com assistencia do agente de engenharia Antigravity seguindo o fluxo Flagrare (plano ATDD, implementacao test-first, testes unitarios/integracao/E2E/smoke, auditoria de seguranca e verificacao de consistencia).

### 7.3 Limitacoes observadas e alucinacoes tratadas
- **Alucinacao de referencia simulada e capturada (`CASE-12`):** a fixture inclui deliberadamente `SEC-9.9`, que o verificador removeu e penalizou automaticamente.
- **Erro correlacionado no ensemble (`CASE-05`):** compartilhar o mesmo motor simbolico entre dois agentes amplificou a abstencao em telemetria parcial.
- **Validade externa:** casos sinteticos e CPTs didaticas nao permitem extrapolar acuracia para incidentes reais de producao.
- **Revisao humana ainda nao concluida:** nao houve revisao humana final por Dante Costa ate a geracao deste PDF.

### 7.4 Checklist de revisao humana para Dante Costa antes da entrega
- [ ] Conferir se o dominio de triagem de incidentes de TI e o protocolo `PROTO-IT-TRIAGE v1.0.0` atendem as expectativas do professor.
- [ ] (Opcional recomendado) Configurar uma chave em `.env`, executar `experiment --mode live` com 3 repeticoes e comparar com os resultados `fixture_replay_offline`.
- [ ] Revisar a redacao deste relatorio PDF (paginas, legibilidade e declaracao de uso de IA) e assinar/ajustar o texto em primeira pessoa onde desejar.
- [ ] Ensaiar o roteiro de 10 minutos (`docs/demo/roteiro-demo-10min.md`) cronometrando a execucao no terminal.

---

## 8. Matriz de rastreabilidade e referencias

| Requisito da especificacao | Codigo / Artefato | Teste automatizado | Evidencia |
|---|---|---|---|
| 4 agentes distintos com contratos claros | `src/ia_quatro_paradigmas/agents/*.py`, `domain.py` | `tests/test_agents_and_coordinator.py` | 15/15 testes passando |
| Rede Bayesiana real (DAG, CPTs, marginalizacao) | `src/ia_quatro_paradigmas/bayes/network.py` | `test_bayesian_network_is_valid_dag_and_marginalizes_missing_values` | Posterior exato em `CASE-04`, `05`, `06` |
| Motor de regras + Neuro-Simbolico real (acrescimo/veto) | `rules/engine.py`, `agents/neurosymbolic_agent.py` | `test_neurosymbolic_agent_adds_grounded_inference_vetoes_contradiction_and_rejects_hallucinated_quote` | Acrescimo em `CASE-06`; veto em `CASE-09` |
| LLM com protocolo, verificacao e defesa contra injecao | `llm/provider.py`, `llm/verifier.py`, `agents/llm_agent.py` | `test_llm_agent_detects_prompt_injection_strips_fake_sections_and_handles_timeout` | `CASE-11` isolado; `SEC-9.9` removida em `CASE-12` |
| Base >=10 casos + isolamento de gabarito + >=2 conflitos | `data/cases.json`, `dataset.py`, `coordinator.py` | `tests/test_domain_and_dataset.py`, `test_coordinator_preserves_individual_votes_and_proves_at_least_two_real_conflicts` | 12 casos; 4 conflitos reais provados |
| Ablacao leave-one-out e CLI ponta a ponta | `experiments.py`, `cli.py` | `tests/test_experiments_and_cli.py`, `tests/test_smoke_cli.py` | `results/offline_fixture/experiment_summary.md` |
| Relatorio <=10 paginas + Demo 10 min + README | `docs/report/relatorio.pdf`, `docs/demo/roteiro-demo-10min.md`, `README.md` | Verificacao de paginas via `pdfinfo` | PDF verificado <=10 paginas |

### Referencias primarias
1. Nelson, A., Rekhi, S., Scarfone, K., & Souppaya, M. (2025). *Incident Response Recommendations and Considerations for Cybersecurity Risk Management: A CSF 2.0 Community Profile* (NIST Special Publication 800-61 Rev. 3). National Institute of Standards and Technology. DOI: `10.6028/NIST.SP.800-61r3`. URL: `https://csrc.nist.gov/pubs/sp/800/61/r3/final`.
2. Stribblehill, A. (2016). Chapter 14: Managing Incidents. In B. Beyer, C. Jones, J. Petoff, & N. R. Murphy (Eds.), *Site Reliability Engineering: How Google Runs Production Systems*. O'Reilly Media / Google. URL: `https://sre.google/sre-book/managing-incidents/`.
