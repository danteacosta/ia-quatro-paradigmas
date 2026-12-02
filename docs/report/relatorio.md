# Quatro paradigmas de IA na triagem de incidentes de TI

**Autor:** Dante Costa · **Disciplina:** Inteligência Artificial · **Data:** 01/12/2026  
**Projeto:** `ia-quatro-paradigmas` · Protocolo sintético `PROTO-IT-TRIAGE@2.0.0`

## 1. Problema e exemplo completo

Um chamado de suporte pode chegar com métricas operacionais incompletas e um relato humano que contradiz o painel. Este projeto compara quatro paradigmas de Inteligência Artificial aplicados à mesma tarefa de triagem de gravidade: **regras simbólicas**, **Rede Bayesiana**, **modelo de linguagem (LLM)** e uma **arquitetura neuro-simbólica**. Cada agente propõe uma ação entre crítico (`SEV1`), alto (`SEV2`), moderado (`SEV3`) ou abstenção para coletar dados (`ABSTER_COLETAR_DADOS`). Todos os incidentes, tabelas probabilísticas e limiares são sintéticos e didáticos; o domínio de TI foi escolhido para tornar conflitos e incertezas facilmente auditáveis.

No **CASE-06**, os seis campos operacionais do painel estão normais, mas faltam os dois campos de segurança. No texto livre, um analista registrou uma nota no filtro web (WAF) relatando exfiltração ativa de tokens de sessão e suspeita de invasão confirmada (anotação humana, sem garantia automática de veracidade). Na repetição 1 da bateria ampla atual (`Codex CLI`, `gpt-6-astra` solicitado), os quatro agentes produzem pareceres divergentes:

| Agente | Parecer antes da coordenação | Explicação produzida |
|---|---|---|
| Regras | Abster; confiança 0,600 | Faltam os campos de segurança exigidos pelas regras (`R99`) |
| Bayes | SEV3; posterior 0,988 | Marginaliza campos ausentes; 5 métricas normais dominam o posterior |
| LLM | SEV1; confiança 0,950 | Lê a nota do analista no relato e cita a seção `SEC-1.2` |
| Neuro-simbólico | SEV1; confiança 0,960 | Extrai 2 fatos de segurança com citações literais; dispara `R02` e `R10` |

O coordenador (`SafetyFirstEvidenceWeightedPolicy-v3`) preserva os quatro pareceres e, após verificar que não há veto de premissa contestada, escala para **SEV1** por `safety_first_critical_escalation` (exige ≥ 2 apoiadores `SEV1` ou `R10` confirmada com ≥ 1 apoiador `SEV1`; o `CASE-06` satisfaz ambos). Removendo o neuro-simbólico, o placar heurístico entre Bayes (`0,9388`) e LLM (`0,9476`) fica dentro de uma margem normalizada de ~0,34% (abaixo do limiar de 8%), levando à abstenção. A confirmação simbólica atesta aderência a tipos, citações literais e condições das regras, não verdade externa da anotação.

## 2. Arquitetura e papel de cada agente

O fluxo de execução segue quatro etapas: **caso sem gabarito → quatro avaliações isoladas → coordenação central → decisão e rastros**. O carregador (`dataset.py`) separa `input_case` de `evaluation` antes de acionar qualquer agente; o gabarito existe apenas na camada de avaliação.

| Agente | Mecanismo de decisão | Explicação produzida e limite principal |
|---|---|---|
| Regras | Encadeamento para frente (*forward chaining*) sobre fatos verdadeiros, falsos ou desconhecidos; deriva fatos intermediários (`R01`–`R06`) e decide por prioridade (`R10`–`R17`, `R99`) | Rastro completo de regras disparadas e bloqueadas. Determinístico, mas lê apenas o painel estruturado |
| Rede Bayesiana | Inferência exata por enumeração em um grafo acíclico dirigido (DAG) com tabelas de probabilidades condicionais (CPTs) sintéticas | Expõe distribuição posterior, entropia normalizada e variáveis marginalizadas. Não lê texto livre nem expressa precedência normativa |
| LLM | Lê fatos estruturados, narrativa delimitada (`<UNTRUSTED_INCIDENT_REPORT>`) e protocolo; propõe classe, confiança e seções | Explicação em linguagem natural. Um verificador normaliza classe, confiança e seções existentes, mas não prova validade lógica da justificativa |
| Neuro-simbólico | O modelo extrai fatos candidatos tipados com citações literais; um normalizador valida e agrupa evidências; o motor simbólico infere ou pede esclarecimento | Combina citações verificáveis com rastro simbólico de regras. Depende da interpretação inicial do extrator |

A **Rede Bayesiana** (`bayes/network.py`) possui **8 nós e 8 arestas** (576 configurações conjuntas; `latency_degraded` fica fora da rede). Em vez de assumir independência condicional entre todos os sinais dada a severidade (modelo *Bayes ingênuo*), a **oitava aresta** liga `security_breach_suspected` diretamente a `data_exfiltration_signal`: na CPT sintética sob `SEV1`, a chance de exfiltração sobe de **2%** sem invasão para **75%** com invasão. Campos ausentes são **marginalizados** (somados sobre todos os estados possíveis), jamais imputados como falsos.

![Grafo acíclico dirigido da Rede Bayesiana com 8 nós, 8 arestas e variáveis marginalizadas no CASE-06](figuras/rede-bayesiana-8-nos.svg)

*Figura 1: Estrutura da Rede Bayesiana implementada (8 nós, 8 arestas, 576 configurações). A oitava aresta (em vermelho) modela a dependência direta entre suspeita de invasão e exfiltração; no `CASE-06`, os dois nós de segurança são marginalizados enquanto os cinco sinais operacionais normais elevam o posterior de `SEV3` para 98,82%.*

O **agente neuro-simbólico** integra de fato os dois paradigmas: no `CASE-06`, os fatos extraídos da narrativa destravam a derivação `R02` e a regra `R10`; diante de conflito textual (`CASE-09`), o motor simbólico veta uma classificação prematura. Não se trata de um `if` aplicado sobre a resposta final do LLM.

### Contrato explícito de extração (v3)

Uma falha real na versão histórica v2 (`NEW-AI-06`, onde o modelo devolveu a string `value="desconhecido"`) mostrou o risco de misturar valor e incerteza. A versão final separa o **estado da informação** (`status`) do seu valor:

| `status` | Significado | Tratamento simbólico |
|---|---|---|
| `asserted` | O texto afirma um Booleano ou uma faixa de alcance | Exige valor tipado, confiança finita em `[0, 1]` e citação literal em `narrative` ou `telemetry_notes`; entra na inferência se `conf >= 0,65` e sem conflito (abaixo vira sinal incerto) |
| `unknown` | O texto não informa o valor | Exige `value=null` (citação opcional); mantém o rastro sem inventar conflito nem apagar telemetria |
| `contested` | Há observações conflitantes sobre o fato | Exige `value=null` e citação real; retira o valor do painel da inferência (preservando-o no rastro), bloqueia autoconfirmação e sinaliza esclarecimento (`R11B`, respeitando regras de prioridade maior) |

Status inválido não ativa fallback legado (entradas antigas sem `status` seguem legíveis apenas por compatibilidade, registradas no rastro), e notas livres nunca são promovidas a fatos.

## 3. Cooperação e resolução de conflitos

O coordenador (`SafetyFirstEvidenceWeightedPolicy-v3` em `coordinator.py`) recebe os quatro pareceres isolados, preserva todos no rastro e decide sem consultar o gabarito, seguindo esta ordem de precedência:

1. **Consenso unânime:** devolve imediatamente a decisão comum.
2. **Veto por contradição validada:** exige abstenção quando o neuro-simbólico registra contradição entre fontes, salvo se `R10` estiver confirmada sem premissa de segurança contestada.
3. **Sinal de esclarecimento:** pede coleta de dados (`ABSTER_COLETAR_DADOS`) sob incerteza ou disputa relevante, exceto quando há `R10` confirmada ou queda crítica independente (`R12`) no neuro-simbólico.
4. **Escalada prioritária de segurança (`SEV1`):** ativa se houver ≥ 2 apoiadores `SEV1`, ou `R10` confirmada (sem premissa de segurança contestada) com ≥ 1 apoiador `SEV1`, ou 1 apoiador `SEV1` não-Bayes corroborado por `P_Bayes(SEV1) ≥ 0,35` (um voto `SEV1` isolado da própria Rede Bayesiana não corrobora a si mesmo).
5. **Maioria ponderada com margem mínima:** cada voto recebe `peso_base * confiança * fator_ancoragem`, com pesos didáticos (neuro-simbólico `1,25`; regras `1,10`; Bayes `1,00`; LLM `0,95`) e `fator_ancoragem = 1,05` com seção do protocolo citada ou `0,95` sem seção. Margem normalizada `(maior - segundo) / soma` abaixo de `0,08` produz abstenção.

Como a Rede Bayesiana anexa seção (`SEC-4.1`) apenas ao abster, suas classificações recebem peso efetivo `1,00 * 0,95 = 0,95`, enquanto o LLM com seção válida recebe `0,95 * 1,05 = 0,9975`. No `CASE-06` sem o neuro-simbólico, Bayes (`0,9388`) e LLM (`0,9476`) ficam separados por apenas ~0,34% (< 8%), disparando abstenção. O fator de citação é uma heurística didática de presença de referência, não verificação semântica nem probabilidade calibrada.

## 4. Casos e desenho experimental

A base contém **24 casos sintéticos distintos**: 12 de desenvolvimento (`cases_v2.json`, preservando as entradas da v1 com correção auditada do rótulo de `CASE-05`), 8 adicionais (`evaluation_holdout_v2.json`) e 4 casos focados de contrato (`focused_contract_v3.json`, avaliados junto das regressões `CASE-09` e `NEW-AI-06`). Como todos os casos foram escritos e inspecionados pelos autores, representam uma suíte de regressão sintética, não um conjunto cego populacional.

| Coorte (nunca somadas) | Casos avaliados | Backend e modelo | Repetições | Chamadas neurais |
|---|---|---|---:|---:|
| **Bateria ampla atual (28/11)** | 12 dev + 8 adicionais | Codex CLI (`gpt-6-astra` solicitado; `observed=null`) | 3 por conjunto | 120 |
| **Estudo focado atual (28/11)** | 2 regressões + 4 `fresh_contract` | Claude Code (`claude-opus-5-5` observado via wrapper) | 3 | 36 |
| **Coortes históricas (≤ 23/11)** | Versões anteriores arquivadas | Codex e Claude (detalhes no Apêndice) | 3 por conjunto | separadas |

As duas coortes de 28/11 avaliaram exatamente os mesmos 27 arquivos congelados de código, dados e protocolo (ver Apêndice), sem falhas de provedor nem deriva de hashes. Nenhum cliente fixa `seed` ou `temperature`, e coortes de provedores distintos nunca são somadas nem comparadas causalmente.

**O que a ablação `leave-one-out` mede (e o que não mede):** cada agente avalia cada caso uma única vez por repetição, e as quatro ablações reutilizam esses pareceres congelados sem novas chamadas de modelo. Remover um **agente** não remove o paradigma inteiro do sistema: sem `rule_agent`, o motor de regras continua ativo dentro do neuro-simbólico; sem `llm_agent`, a extração neural continua no neuro-simbólico. Além disso, os agentes recebem entradas diferentes (regras e Bayes leem apenas o painel). Portanto, a ablação compara **configurações arquiteturais**, não isolamento causal de paradigmas sob informação idêntica.

## 5. Resultados e análise

### 5.1 Bateria ampla atual (Codex CLI, 60 avaliações)

A métrica é **concordância exata com o gabarito sintético** em 3 repetições completas dos 20 casos (`pass^3` indica acerto nas 3 repetições do mesmo caso):

![Concordância de agentes isolados e ablação leave-one-out na bateria ampla de 60 avaliações](figuras/resultados-ablacao-60.svg)

*Figura 2: Resultados da bateria ampla (60 avaliações). À esquerda, concordância individual de cada agente; à direita, impacto de remover um agente por vez mantendo os demais pareceres fixos.*

| Agente isolado | Desenvolvimento (36) | Adicionais (24) | Total (60) |
|---|---:|---:|---:|
| Regras | 30/36 | 15/24 | 45/60 |
| Bayes | 24/36 | 9/24 | 33/60 |
| LLM | 36/36 | 24/24 | 60/60 |
| Neuro-simbólico | 36/36 | 24/24 | 60/60 |

| Configuração (`policy v3`) | Desenvolvimento | Adicionais | `pass^3` | Decisões alteradas ao remover o agente |
|---|---:|---:|---:|---|
| Completo | 36/36 | 24/24 | 12/12 + 8/8 | Referência |
| Sem regras / Sem Bayes / Sem LLM | 36/36 | 24/24 | 12/12 + 8/8 | Nenhuma em qualquer uma das três remoções |
| Sem neuro-simbólico | 33/36 | 15/24 | 11/12 + 5/8 | `CASE-06` (dev); `NEW-AI-05`, `06` e `07` (adicionais) |

Houve 4 conflitos por repetição em desenvolvimento (`CASE-05`, `06`, `08`, `09`) e 5 nos casos adicionais (`NEW-AI-04` a `08`). Os motivos de resolução nas 60 execuções foram: `unanimous_consensus` (33), `evidence_weighted_majority` (12), `neurosymbolic_uncertain_conflict_clarification` (12) e `safety_first_critical_escalation` (3). Como o **LLM isolado empatou com o conjunto completo (60/60)**, esta bateria não demonstra superioridade de acurácia do conjunto sobre o LLM isolado.

**Defeitos de saída sob 60/60 rótulos corretos:** todas as 60 saídas neuro-simbólicas usaram o contrato v3 (`legacy=0`) e o LLM não citou nenhuma seção inexistente (`0`). Ainda assim, o filtro simbólico barrou **5 extrações** (`citacao_textual_nao_encontrada_na_narrativa`): `CASE-08` (reps 1–3) e `NEW-AI-01` (reps 1 e 3). Todas copiavam literalmente o campo `title` da entrada — não eram alucinações inventadas, mas violações da lista permitida pré-registrada (`narrative` + `telemetry_notes`), mantida inalterada. Como o painel já continha esses fatos, nenhum rótulo final mudou, mas o registro prova que zero erros de classe não implica zero defeitos de interface.

### 5.2 Estudo focado do contrato v3 (Claude Opus 5.5, 18 avaliações)

No estudo focado sobre os mesmos 27 arquivos congelados, o sistema passou em **18/18** nas três dimensões auditadas (concordância de rótulo, esquema tipado v3 com `legacy=0` e 0 rejeições, e comportamento de rastro predefinido: 6/6 em `known_regression` e 12/12 no subgrupo `fresh_contract`). A verificação independente confirmou a política `v3` e pareceres idênticos nas 90 linhas (18 completas + 72 de ablação).

**Distinção causal:** no `CONTRACT-V3-03`, `data_exfiltration_signal` é desconhecido no painel, logo o agente de regras não dispara `R10`. Esse caso valida a preservação da disputa e o bloqueio de autoconfirmação, mas o veto cruzado contra `R10` obsoleta para premissa de segurança `known-true` é comprovado pelo teste de regressão de quatro agentes (`tests/test_coordinator_security_dispute.py`).

## 6. O que cada paradigma trouxe de único?

Os resultados evidenciam mecanismos complementares com entradas e pontos cegos distintos:

| Paradigma | Contribuição única | Caso ilustrativo | Ponto cego observado |
|---|---|---|---|
| **Regras** | Determinismo sob critérios explícitos e trilha de regras disparadas e bloqueadas | `CASE-08`: impõe `SEC-2.3` (`SEV2`) mesmo com métricas operacionais normais | Lê só o painel estruturado; abstém no `CASE-06` (`R99`) e falha em contradições narrativas (`CASE-09`, `45/60`) |
| **Rede Bayesiana** | Marginalização exata de ausentes e posterior explícito sobre 576 configurações com 8ª aresta de dependência | `CASE-04`: reflete alta incerteza sem imputar campos ausentes como falsos | CPTs sintéticas modelam severidade probabilística, não precedência normativa nem texto (`33/60`) |
| **LLM** | Leitura direta de narrativas, detecção de contradições e justificativa ancorada em seções | `CASE-06` e `CASE-09`: empatou com o conjunto completo (`60/60`) | Raciocínio opaco sem garantias formais; verificador checa formato e seção existente, não validade lógica |
| **Neuro-simbólico** | Ponte verificável entre extração textual (citações + `status` tipado) e inferência simbólica | `CASE-06` (`R02`+`R10`) e `NEW-AI-05..07`; única remoção que reduziu o conjunto (`60/60` → `48/60`) | Sensível à fronteira de extração (5 citações do `title` barradas) e ao limite semântico da checagem literal |

A complementaridade entre LLM e neuro-simbólico aparece de forma simétrica dentro de uma mesma coorte histórica (`revised_v2_claude`, `policy v2`): na rep 3 de desenvolvimento (`CASE-06`), o LLM isolado absteve (`0,70`) enquanto o neuro-simbólico extraiu a exfiltração e classificou `SEV1` (`0,96`); já na rep 1 dos adicionais (`NEW-AI-06`), o LLM acertou (`24/24`) enquanto o neuro-simbólico falhou na interface pré-v3 (`value="desconhecido"`), levando o conjunto a `23/24`. Na bateria atual em Codex, o empate em `60/60` confirma que o ganho comprovado da arquitetura cooperativa está na **auditabilidade simbólica, preservação de divergências e políticas verificáveis de segurança e esclarecimento**, não em garantia de maior acurácia sobre o LLM isolado.

## 7. Discussão e conclusão

### 7.1 Discussão

Os experimentos evidenciam um ponto central frequentemente subestimado em comparações entre paradigmas de IA: **acurácia isolada em um conjunto sintético pequeno não captura o valor arquitetural de combinar abordagens distintas**. Na bateria ampla (60 avaliações), o agente LLM isolado empatou com o sistema completo (`60/60`). Se o critério fosse apenas maximizar concordância de rótulo nesses 20 casos, a arquitetura multiagente pareceria redundante.

O valor da combinação aparece quando se examinam **confiabilidade, auditabilidade e comportamento sob incerteza ou conflito**:

- **Separação entre percepção e decisão:** o LLM isolado mistura leitura de texto e escolha da severidade em uma única caixa-preta; mesmo com verificador de seções, não há garantia de que o argumento respeita as prioridades do protocolo. O agente neuro-simbólico separa explicitamente o que foi lido (fatos tipados + citações literais) do que foi decidido (regras `R02`/`R10`/`R11B`), permitindo inspecionar e vetar falhas na fronteira.
- **Diferença estrutural entre probabilidade e norma:** a Rede Bayesiana ilustra por que inferência probabilística não substitui regras normativas. No `CASE-06`, marginalizar os dois nós de segurança ausentes e observar cinco métricas normais produz corretamente um posterior de `98,82%` para `SEV3` sob as CPTs sintéticas — exatamente o que a teoria probabilística prescreve — mas a política de segurança exige contenção imediata diante de exfiltração confirmada. Manter os dois mecanismos separados torna essa tensão explícita em vez de escondê-la em pesos arbitrários.
- **Fragilidade real na fronteira neuro-simbólica:** a evolução da v2 para o contrato tipado v3 (`asserted`/`unknown`/`contested`) eliminou a ambiguidade entre valor e incerteza, mas não resolveu o problema semântico completo. As 5 citações literais do `title` barradas na bateria ampla e a citação genérica aceita em `error_rate_high` no `CASE-09` mostram que checagens sintáticas e literais contêm riscos, porém não substituem validação semântica nem verificação factual externa.
- **Interpretação honesta da ablação:** o fato de remover `rule_agent`, `bayesian_agent` ou `llm_agent` manter `60/60` decorre do acoplamento arquitetural (o neuro-simbólico já incorpora tanto extração neural quanto o motor simbólico) e da assimetria de entradas. A queda para `48/60` sem o neuro-simbólico confirma que a ponte verificável entre narrativa e regras é o componente estruturalmente mais decisivo nesta configuração.

### 7.2 Conclusão

Este trabalho implementou e avaliou de forma reproduzível quatro paradigmas de IA — regras simbólicas com encadeamento para frente, Rede Bayesiana com inferência exata e marginalização, LLM orientado por protocolo e agente neuro-simbólico com contrato tipado — coordenados por uma política explícita de resolução de conflitos sem acesso ao gabarito.

Em resposta à pergunta central do projeto, cada paradigma trouxe uma propriedade insubstituível: **regras** garantiram determinismo e rastreabilidade normativa; **Bayes** quantificou incerteza e marginalizou ausências sem imputar falsos; o **LLM** viabilizou a leitura flexível de relatos não estruturados; e o **neuro-simbólico** conectou interpretação textual a inferência auditável, sendo o único agente cuja remoção degradou o conjunto na ablação (`60/60` → `48/60`). Conclui-se que a combinação multiagente é mais útil não como promessa de acurácia superior em todo cenário, mas como arquitetura de **governança, explicabilidade e contenção segura de incertezas**.

Como trabalhos futuros naturais, destacam-se: (i) estimar CPTs e pesos de coordenação a partir de dados reais de incidentes; (ii) complementar a verificação literal de citações com checagem de implicação semântica (*entailment*); e (iii) avaliar o sistema em uma base cega independente, construída por terceiros sem conhecimento prévio das regras e falhas do protótipo.

## 8. Uso de LLM, limitações observadas e reprodução

**No sistema:** a bateria ampla usou Codex CLI (`gpt-6-astra` solicitado, `observed_model=null` em 120 chamadas); o estudo focado usou Claude Code com wrapper fixando `claude-opus-5-5` (observado em 36 chamadas; `--mode claude` genérico usa o modelo padrão da CLI local). Ambos rodaram em pasta temporária vazia, sem ferramentas/MCP e sem acesso ao gabarito. Regras e Bayes executam localmente em Python (biblioteca padrão). Custos em USD não foram coletados.

**No desenvolvimento e autoria:** ferramentas de IA (Antigravity/Gemini 4 Neon, Claude Opus 5.5 e Codex) auxiliaram na implementação de código, casos sintéticos, regras, testes, redação e checagens técnicas. A suíte atual passa em Ruff, mypy (21 arquivos) e **55 testes (71 subtestes)**. O autor revisou os entregáveis, a redação e os resultados finais; a gravação do vídeo de 10 minutos sobre os slides (`docs/demo/apresentacao.pdf` e `roteiro-demo-10min.md`) é a etapa final de apresentação.

**Limitações observadas e como foram tratadas:**
- *Ambiguidade valor vs. incerteza (v2):* a falha real em `NEW-AI-06` (`value="desconhecido"`) originou o contrato tipado v3 (`asserted`/`unknown`/`contested`), aprovado em 18/18 no estudo focado.
- *Citações literais do título barradas:* 5 extrações na bateria ampla atual citaram `title` em vez de `narrative`/`telemetry_notes`; os rastros foram preservados sem adaptar a lista permitida após ver os resultados.
- *Presença literal sem suporte semântico:* no `CASE-09` (foco atual, rep 1), o extrator marcou `error_rate_high` como `contested` citando *"Probe sintetico interno retorna 200 OK; relato externo contradiz."* A frase existe na entrada, mas não menciona taxa de erro; o verificador literal a aceitou, demonstrando que citação literal comprova presença textual, não validade semântica.
- *Defeitos de fronteira corrigidos em revisão:* testes de regressão passaram a cobrir overflow de confiança (`10**400`), preservação da variável observada na Rede Bayesiana, veto cruzado de `R10` sob premissa contestada, proibição de autocorroboração `SEV1` por Bayes, preservação de confiança baixa (`<= 0,25`) ao remover seção inválida, e saída parcial explícita com código de erro `3` sob falha de provedor neural.
- *Limites estruturais mantidos:* os 24 casos são sintéticos e inspecionados; pesos, fator de citação e CPTs são didáticos; `seed`/`temperature` não são fixados; a remoção de seção inexistente no LLM (`0` ocorrências ao vivo) só foi exercitada via fixtures e testes unitários.

## 9. Referências

**Fundamentos dos paradigmas de IA:**
1. Russell, S.; Norvig, P. (2020). *Artificial Intelligence: A Modern Approach* (4th ed.). Pearson. (Cap. 7–9 para sistemas baseados em regras e encadeamento para frente; Cap. 12–13 para Redes Bayesianas e inferência probabilística exata.)
2. Pearl, J. (1988). *Probabilistic Reasoning in Intelligent Systems: Networks of Plausible Inference*. Morgan Kaufmann. (Representação em grafos acíclicos dirigidos, independência condicional e marginalização.)
3. Garcez, A. d’Avila; Lamb, L. C. (2023). *Neurosymbolic AI: The 3rd Wave*. *Artificial Intelligence Review*, 56, 12387–12406. DOI: 10.1007/s10462-023-10448-w.

**Fontes que inspiraram o domínio sintético de triagem de incidentes:**
4. Nelson, A.; Rekhi, S.; Souppaya, M.; Scarfone, K. (2025). *Incident Response Recommendations and Considerations for Cybersecurity Risk Management: A CSF 2.0 Community Profile*. NIST SP 800-61 Rev. 3. [Documento oficial](https://csrc.nist.gov/pubs/sp/800/61/r3/final). DOI: 10.6028/NIST.SP.800-61r3.
5. Stribblehill, A. (2016). *Managing Incidents*. Capítulo 14 de *Site Reliability Engineering*, Google/O’Reilly. [Texto oficial](https://sre.google/sre-book/managing-incidents/).

*Nota:* as fontes 4 e 5 inspiraram o domínio; limiares, prioridades e seções `SEC-1.1` a `SEC-4.2` são convenções sintéticas versionadas localmente.

## Apêndice: Reprodutibilidade e registro histórico

| Artefato / Coorte | Ambiente e evidência preservada |
|---|---|
| **Base avaliada (28/11)** | Código, dados e protocolo congelados no momento das rodadas (hash combinado `4f9413ea...`), Python 3.11.17 |
| **Bateria ampla atual (28/11)** | Codex CLI `0.157.0` (`gpt-6-astra` solicitado, `observed=null`), `results/recording_readiness_codex_2026-11-28/summary.json` (60/60) |
| **Estudo focado atual (28/11)** | Claude Code `2.1.285` (wrapper `claude-opus-5-5`), `results/recording_readiness_contract_claude_2026-11-28/summary.json` (18/18) |
| **Versões históricas anteriores** | Em execuções anteriores (v1, v2 e revisão de 23/11, removidas do repositório final para manter a entrega enxuta), a falha real em `NEW-AI-06` na v2 (`policy v2`, 23/24 nos casos adicionais) motivou o contrato tipado v3; um replay determinístico da revisão de 23/11 no código de 28/11 teve 0 mudanças de decisão |
| **Reprodução offline** | `PYTHONPATH=src python3 -m ia_quatro_paradigmas triage --case CASE-06 --mode fixture --spec-version v2` (detalhes no `README.md`) |
