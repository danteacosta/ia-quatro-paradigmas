# Roteiro de apresentação em 10 minutos (sobre os 14 slides)

Este roteiro guia a gravação humana de 10 minutos diretamente sobre a apresentação [apresentacao.pptx](apresentacao.pptx), sem alternar para o terminal durante a fala. Ele percorre um caso completo com conflito (`CASE-06`), explica os quatro mecanismos, mostra a incerteza tipada (`CASE-09`), passa pela evidência real preservada de 28/11/2026, resume as quatro ablações e encerra com contribuições, limites e declaração de uso de IA.

## Antes de gravar

- **Estado atual:** a gravação do vídeo e o ensaio humano cronometrado ainda não foram realizados. Os tempos abaixo são **alvos de ensaio** (total de 600 segundos, cerca de 1.140 palavras de fala sugerida, ritmo médio próximo de 115 palavras por minuto), não durações já medidas em vídeo.
- **Fluxo em tela cheia:** apresente [apresentacao.pptx](apresentacao.pptx) do slide 1 ao 14 sem trocar de janela. O slide 10 já traz os trechos reais gravados em 28/11/2026 para o `CASE-06`; declare em voz alta que se trata de evidência preservada daquela execução, e não de uma sessão ao vivo nem de respostas sintéticas de fixture.
- **Regra de corte se o tempo apertar:** nunca pule o slide 14 (limitações e declaração de uso de IA). Se precisar ganhar 15 a 30 segundos durante a fala, encurte transições nos slides 4, 5 ou 12 sem omitir as quatro ablações nem a transparência final.
- **Abreviações para traduzir na fala:** na primeira vez que aparecerem, diga o significado em português simples (`SEV1/SEV2/SEV3` = severidade crítica, alta e moderada; `WAF` = filtro de segurança web; `exfiltração` = vazamento indevido de dados; `token de sessão` = credencial de acesso; `LLM` = modelo de linguagem; `CPT` = tabela de probabilidades condicionais).

## Mapa de tempo (600 s contínuos)

| Slide | Intervalo | Alvo | Título do slide | Papel na demonstração |
|---:|---|---:|---|---|
| 1 | 00:00-00:18 | 18 s | Avaliar um incidente com sinais divididos | Abertura concreta pelo `CASE-06` |
| 2 | 00:18-01:00 | 42 s | Caso 6: quem recebe cada informação e por que divergem | Classes, fontes do protocolo e entradas divididas |
| 3 | 01:00-01:44 | 44 s | Regras simbólicas: derivação e abstenção | Encadeamento para frente e bloqueio de `R02`/`R06` |
| 4 | 01:44-02:32 | 48 s | Rede Bayesiana: 8 nós, 8 arestas e CPT real | Grafo real, 8a aresta e conta na CPT sintética |
| 5 | 02:32-03:18 | 46 s | Priori, marginalização e posterior no caso 6 | Soma das 4 combinações ausentes e salto para `SEV3` |
| 6 | 03:18-04:00 | 42 s | Modelo de linguagem (LLM): leitura e normalização | Leitura da nota do analista e limites do verificador |
| 7 | 04:00-04:48 | 48 s | Ponte neuro-simbólica: extrair e decidir | Separação entre proposta neural e decisão simbólica |
| 8 | 04:48-05:36 | 48 s | Caso 9: asserted, unknown e contested | Contrato tipado v3 no estudo focado separado |
| 9 | 05:36-06:24 | 48 s | Coordenação do conflito no caso 6 | Vetos, escalada prioritária e margem sem o híbrido |
| 10 | 06:24-06:58 | 34 s | Evidência gravada do caso 6 (28/11) | Conferência do registro real gravado (sem terminal) |
| 11 | 06:58-07:46 | 48 s | Resultados da bateria ampla e ablação (60) | 4 agentes individuais e 4 ablações `leave-one-out` |
| 12 | 07:46-08:30 | 44 s | Limites da ablação e estudo focado (18/18) | Três cautelas metodológicas e coorte separada |
| 13 | 08:30-09:14 | 44 s | Benefício, custo e transferência de protocolo | Contribuição única e exercício hipotético |
| 14 | 09:14-10:00 | 46 s | Limitações e uso de IA | Defeitos preservados, modelos e declaração de IA |

## Guia slide a slide

### Slide 1 (00:00-00:18, 18 s): Avaliar um incidente com sinais divididos

- **O que apontar:** percorra os três blocos da esquerda para a direita: entrada do caso 6 (painel normal contra nota humana), motivo do conflito e saída preservada (`SEV1 Crítico`).
- **Fala sugerida:**
  > Antes dos quatro paradigmas, veja o caso 6, um incidente sintético com sinais divididos. O painel parece normal, mas uma nota humana relata vazamento de credenciais. A saída preservada é severidade crítica, mantendo os quatro pareceres e o motivo.

### Slide 2 (00:18-01:00, 42 s): Caso 6: quem recebe cada informação e por que divergem

- **O que apontar:** destaque no topo as quatro classes de decisão; no meio, os seis campos preenchidos, os dois campos de segurança ausentes e a nota do analista no filtro web; embaixo, os quatro cartões de entrada por agente (sem ler cada célula literalmente).
- **Fala sugerida:**
  > Classificamos incidentes sintéticos em crítico (SEV1), alto (SEV2), moderado (SEV3) ou abstenção, sob um protocolo didático inspirado no NIST SP 800-61 Rev. 3 e no livro de SRE do Google, com limiares inventados e gabarito isolado. No caso 6, seis métricas do painel estão normais e faltam dois campos de segurança, mas o analista anotou no filtro web (WAF) vazamento, isto é, exfiltração, de credenciais de acesso. Os agentes divergem pelo que recebem: regras e Bayes leem só o painel; o modelo de linguagem (LLM) lê relato e protocolo; o neuro-simbólico extrai fatos da nota para as regras.

### Slide 3 (01:00-01:44, 44 s): Regras simbólicas: derivação e abstenção

- **O que apontar:** mostre em cima a cadeia ideal (`R02` deriva segurança crítica e `R10` decide `SEV1`) e contraste embaixo com a execução real no caso 6, apontando o bloqueio de `R02/R03` e de `R06` antes da queda em `R99`.
- **Fala sugerida:**
  > O agente de regras usa encadeamento para frente: deriva fatos intermediários e aplica prioridades explícitas. Em cima, suspeita de invasão e vazamento disparariam a regra de derivação R02 e a decisão crítica R10. Só que esta implementação lê apenas o painel estruturado, onde esses dois campos estão ausentes. Como ausente não vira falso, o motor bloqueia tanto as regras de segurança quanto a regra R06 de impacto mitigado, que exige invasão igual a não. Sem caminho válido, dispara a regra de reserva R99 e abstém.

### Slide 4 (01:44-02:32, 48 s): Rede Bayesiana: 8 nós, 8 arestas e CPT real

- **O que apontar:** aponte a raiz (`Severidade`), os sete nós ligados a ela (destacando que latência fica de fora) e a oitava aresta em destaque ligando suspeita de invasão a sinal de exfiltração; depois aponte o quadro da fórmula ilustrativa à direita.
- **Fala sugerida:**
  > A Rede Bayesiana relaciona variáveis por probabilidades condicionais, sem ser rede neural nem provar causalidade. O grafo real tem oito nós e oito arestas, deixando latência de fora. Em vez de supor todos os sinais independentes dada a severidade, a oitava aresta liga invasão diretamente a vazamento. Na tabela de probabilidades condicionais (CPT), que aqui é sintética, sob SEV1 a chance de vazamento salta de 2 por cento sem invasão para 75 por cento com invasão. À direita, a soma dos dois caminhos dá 27,55 por cento.

### Slide 5 (02:32-03:18, 46 s): Priori, marginalização e posterior no caso 6

- **O que apontar:** aponte a linha final da tabela à esquerda (soma igual a `1,0000` das quatro combinações ausentes sob `SEV1`, sem ler cada linha) e em seguida o salto da barra de `SEV3` no gráfico à direita (`45%` para `98,82%`).
- **Fala sugerida:**
  > Priori é a chance antes de ver os sinais; posterior, depois deles. No caso 6, os dois campos de segurança faltam. Sem assumir falso, a rede marginaliza: a tabela soma as quatro combinações possíveis desses dois campos ausentes sob SEV1, formando o fator neutro 1. Como os cinco sinais observados no painel estão normais, o posterior de SEV3 sobe de 45 por cento para 98,82 por cento. O limite está nesta implementação: ela lê só o painel estruturado, sem ler texto nem aplicar precedência normativa.

### Slide 6 (03:18-04:00, 42 s): Modelo de linguagem (LLM): leitura e normalização

- **O que apontar:** acompanhe o fluxo da esquerda para a direita: entradas delimitadas, recomendação do modelo (`SEV1`, confiança `0,95`, seção `SEC-1.2`), ações do verificador e o aviso de limite na base.
- **Fala sugerida:**
  > O agente LLM envia ao modelo o protocolo sintético, os fatos do painel e o relato dentro de um marcador delimitado, uma mitigação contra injeção de instrução, sem garantia absoluta. No registro real do caso 6, o modelo lê a nota humana do analista no filtro web e recomenda SEV1, citando a seção SEC-1.2. Depois, o verificador normaliza e rebaixa desvios: classe inválida vira abstenção, confiança fora de faixa é ajustada e seções inexistentes são removidas com penalidade. Mesmo assim, citar seção válida não prova raciocínio correto.

### Slide 7 (04:00-04:48, 48 s): Ponte neuro-simbólica: extrair e decidir

- **O que apontar:** passe pelos quatro degraus (nota do analista, extrator neural sem escolher severidade, normalizador com limiar `0,65`, motor simbólico disparando `R02` e `R10`) e sublinhe a linha de contraste e limite na base.
- **Fala sugerida:**
  > A ponte neuro-simbólica não é um LLM seguido de um if sobre a severidade: ela separa leitura textual de decisão. O modelo propõe fatos com tipo, confiança e citação literal, sem escolher a classe. No caso 6, extrai invasão e vazamento da nota do analista. O normalizador checa tipos e presença literal do trecho; propostas abaixo de 0,65 viram sinais incertos rastreados. Só então o motor simbólico deriva R02 e decide SEV1 pela regra R10. Passar no contrato confirma formato e citação literal, não verdade externa.

### Slide 8 (04:48-05:36, 48 s): Caso 9: asserted, unknown e contested

- **O que apontar:** resuma o papel das três linhas da tabela (`asserted`, `unknown`, `contested`) sem lê-la inteira, depois aponte no bloco inferior do caso 9 a decisão por `R11B` e a observação de fronteira sobre `error_rate_high`.
- **Fala sugerida:**
  > Uma falha histórica na versão 2 motivou o contrato tipado de três estados. Afirmado (asserted) traz valor tipado; desconhecido (unknown) preserva o painel sem criar conflito; contestado (contested) retira o valor do painel da inferência, mantendo-o no rastro, e pede esclarecimento se nenhuma regra de maior prioridade decidir antes. No caso 9 do estudo focado separado com Claude Opus 5.5, a queda contestada acionou R11B e absteve. Já uma citação genérica em taxa de erro expôs o limite: retirou o fato da inferência sem mencionar erros.

### Slide 9 (05:36-06:24, 48 s): Coordenação do conflito no caso 6

- **O que apontar:** aponte os quatro votos à esquerda, a regra em duas etapas (vetos antes da escalada prioritária) e o gráfico de barras à direita mostrando as pontuações muito próximas sem o neuro-simbólico (`0,9476` e `0,9388`).
- **Fala sugerida:**
  > O coordenador central preserva os quatro pareceres sem debate nem gabarito. No caso 6, regras abstêm, Bayes aponta SEV3, e LLM e neuro-simbólico apontam SEV1. Primeiro checam-se vetos de premissas contestadas, sem bloqueio aqui. Depois vale a escalada prioritária: ao menos dois apoiadores de SEV1 ou R10 confirmada com um apoiador; o caso 6 satisfaz as duas condições. Sem o híbrido, os placares heurísticos não calibrados ficam muito próximos, margem de cerca de 0,34 por cento abaixo do limiar de 8 por cento, gerando abstenção.

### Slide 10 (06:24-06:58, 34 s): Evidência gravada do caso 6 (28/11)

- **O que apontar:** destaque os blocos do registro real gravado: as quatro primeiras linhas (pareceres individuais), a linha `DECISÃO COMPLETA` (`SEV1_CRITICO`) e as duas linhas finais (`SEM NEURO-SIMBÓLICO` com margem `0.0034`).
- **Fala sugerida:**
  > Este slide mostra a evidência real gravada em 28 de novembro, não uma sessão ao vivo nem respostas sintéticas de fixture. Podemos conferir sem sair dos slides os quatro pareceres preservados do caso 6, a escalada prioritária para SEV1 na política completa e, nas duas últimas linhas, a ablação sem o neuro-simbólico, em que a margem cai para 0,0034 e o conjunto passa a abster.

### Slide 11 (06:58-07:46, 48 s): Resultados da bateria ampla e ablação (60)

- **O que apontar:** primeiro o gráfico da esquerda (agentes isolados: `45`, `33`, `60`, `60`), depois o gráfico da direita (completo `60` e as quatro remoções `60`, `60`, `60`, `48`) e a anotação dos quatro casos afetados (`CASE-06` e `NEW-AI-05` a `07`).
- **Fala sugerida:**
  > Na bateria ampla atual, avaliamos 20 casos sintéticos já inspecionados em três repetições, totalizando 60 avaliações. À esquerda, individualmente, regras concordam com o gabarito em 45 de 60, Bayes em 33, e tanto o LLM quanto o neuro-simbólico em 60. À direita está a ablação: removemos um agente por vez mantendo os demais pareceres fixos. Retirar regras, Bayes ou LLM mantém 60 de 60; retirar o neuro-simbólico derruba o conjunto para 48 de 60. Como o LLM isolado empatou em 60, não afirmamos ganho de acurácia sobre ele.

### Slide 12 (07:46-08:30, 44 s): Limites da ablação e estudo focado (18/18)

- **O que apontar:** percorra os três cartões numerados de cautela metodológica e feche no quadro inferior do estudo focado separado (`18/18`, Claude Opus 5.5 observado, coorte não somada aos 60).
- **Fala sugerida:**
  > Três cautelas evitam exagerar esses números. Primeiro, remover um agente não elimina o paradigma do sistema: regras seguem dentro do híbrido e a extração neural segue sem o agente LLM. Segundo, os agentes recebem entradas diferentes, então não há comparação causal sob informação igual. Terceiro, os 24 casos distintos são sintéticos e já inspecionados, não um teste cego. Isso inclui os quatro casos adicionais do estudo focado do contrato v3, mantido em coorte separada com 18 de 18 acertos, sem nunca somá-lo aos 60.

### Slide 13 (08:30-09:14, 44 s): Benefício, custo e transferência de protocolo

- **O que apontar:** sintetize a tabela de quatro linhas em cima sem lê-la palavra por palavra e depois aponte a caixa inferior, reforçando que o campo de dados pessoais expostos é um exercício hipotético não implementado.
- **Fala sugerida:**
  > Cada implementação cobre um ponto cego distinto: regras trazem determinismo no painel; Bayes marginaliza ausentes com tabelas sintéticas sem precedência normativa; o LLM lê relatos sem garantias formais; o híbrido liga extração a regras auditáveis. Embaixo, num exercício hipotético ainda não implementado, criar prioridade máxima para um campo de dados pessoais expostos exigiria atualizar protocolo, regras, coordenação, testes e, se entrasse na rede, nó e CPT, testando ausência, conflito e a decisão final sob desacordo.

### Slide 14 (09:14-10:00, 46 s): Limitações e uso de IA

- **O que apontar:** coluna esquerda (5 extrações do título barradas, falha v2 que motivou o contrato v3, contenção de risco sem eliminar alucinações) e coluna direita (modelos experimentais concretos, regras e Bayes locais, desenvolvimento assistido por IA e revisão final do autor).
- **Fala sugerida:**
  > Fechamos com limites e declaração de IA. Na bateria ampla, o filtro barrou cinco extrações que citaram literalmente o título do caso, fora das fontes permitidas; são violações de fronteira preservadas no rastro, não alucinações inventadas, embora o protótipo não elimine alucinações e apenas contenha riscos com rastros e abstenção. No sistema, solicitamos gpt-6-astra via Codex CLI na bateria ampla (sem modelo observado no retorno) e observamos Claude Opus 5.5 no estudo focado; regras e Bayes rodam localmente. No desenvolvimento, Antigravity (Gemini 4 Neon), Claude Opus 5.5 e Codex auxiliaram código, casos, slides, guia e testes automatizados, com revisão final minha.

## Apêndice A: comandos opcionais de terminal (fora dos 10 minutos)

Não abra o terminal durante os 10 minutos de gravação sobre os slides. Se o avaliador ou você quiserem reproduzir localmente após a apresentação, estes comandos funcionam na raiz do repositório:

```bash
# 1. Demonstração offline imediata sem chave (respostas sintéticas de fixture no formato legado)
PYTHONPATH=src python3 -m ia_quatro_paradigmas triage --case CASE-06 --mode fixture --spec-version v2

# 2. Conferir o resumo compacto de 1 repetição da bateria ampla preservada de 28/11/2026
cat results/recording_readiness_codex_2026-11-28/development/repetition_01/experiment_summary.md

# 3. Opcional com assinatura ativa (Codex CLI ou Claude CLI; novas chamadas podem variar)
PYTHONPATH=src python3 -m ia_quatro_paradigmas triage --case CASE-06 --mode codex --codex-model gpt-6-astra --spec-version v2
```

## Apêndice B: perguntas curtas para a defesa

- **A ablação prova quanto vale cada paradigma isoladamente?** Não. Ela remove um agente, não um paradigma do sistema inteiro (regras continuam no híbrido e a extração neural continua sem o agente LLM), e cada agente recebe entradas distintas. Mede configurações arquiteturais, não isolamento causal sob informação idêntica.
- **Por que Bayes é uma rede, e não um score?** Há grafo acíclico de 8 nós e 8 arestas, tabelas condicionais (CPTs) e inferência exata por enumeração sobre 576 configurações, marginalizando dados ausentes em vez de imputá-los.
- **Por que o híbrido não é um LLM seguido de `if`?** O modelo propõe candidatos tipados (`asserted`/`unknown`/`contested`) com citação literal; o normalizador valida tipos, confiança e disputas impedindo autoconfirmação; e o motor de regras deriva fatos intermediários (`R02`) e aplica prioridades (`R10`, `R11B`).
- **O gabarito vazou para os agentes?** Não. `src/ia_quatro_paradigmas/dataset.py` separa `input_case` de `evaluation`; os agentes recebem apenas `input_case` e o protocolo.
- **O que os números não provam?** Generalização para produção, calibração probabilística, verdade externa das citações ou superioridade universal de acurácia do conjunto sobre o LLM isolado.
