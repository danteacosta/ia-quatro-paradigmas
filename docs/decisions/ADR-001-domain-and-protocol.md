# ADR-001: Escolha do dominio de triagem de incidentes de TI e protocolo sintetico

- **Status:** Aceito
- **Data:** 2026-11-22
- **Pesquisa relacionada:** [Public incident triage protocols](../research/2026-11-22-incident-triage-protocols.md)

## Contexto

A especificacao do projeto nao impoe um dominio obrigatorio, mas exige um cenario em que quatro paradigmas de IA (motor de regras, Rede Bayesiana, LLM e neuro-simbolico) exibam forças e fraquezas distintas sobre casos faceis, ambiguos e com dados faltantes, com ao menos dois conflitos reais entre agentes. O dominio tambem deve evitar dados pessoais e decisoes reais sobre pessoas.

## Alternativas consideradas

1. **Triagem clinica (saude):** rica em incerteza, mas envolve sensibilidade etica e risco de confundir regras didaticas com protocolo medico real.
2. **Aprovacao de credito:** envolve decisoes diretas sobre pessoas e vieses socioeconomicos sensiveis.
3. **Triagem de incidentes de TI (escolhida):** sem dados pessoais, combina regras objetivas de contencao de seguranca, telemetria parcial com variaveis ausentes, relatos textuais livres e contradicoes entre monitoramento e operadores.

## Decisao

Adotar **triagem de incidentes de TI** com um protocolo local versionado e explicitamente sintetico (`PROTO-IT-TRIAGE v1.0.0`, em `protocols/incident_triage_protocol_v1.json`). O protocolo classifica incidentes em `SEV1_CRITICO`, `SEV2_ALTO`, `SEV3_MODERADO` ou `ABSTER_COLETAR_DADOS`.

Ele se inspira em duas fontes primarias publicas verificaveis:

- **NIST SP 800-61 Rev. 3 (2025):** separacao entre contencao prioritaria de risco cibernetico ativo e investigacao de suspeitas sem exfiltracao confirmada.
- **Google SRE Book, Cap. 14 (2016):** severidade guiada por impacto ao usuario e principio de declarar cedo diante de incerteza critica ("when in doubt, declare").

## Consequencias e limites

- **Registro como decisao de implementacao:** a escolha do dominio e do protocolo e uma decisao deste projeto, nao uma exigencia do professor.
- **Nao atribuicao a norma real:** os limiares numericos e secoes `SEC-1.1` a `SEC-4.2` sao convencoes didaticas sinteticas. O campo `is_synthetic: true` e o texto `disclosure` deixam isso explicito no proprio arquivo JSON.
- **Sem alegacao de validade em producao:** os 12 casos sinteticos (`data/cases.json`) servem para contrastar paradigmas em ambiente controlado, nao para estimar desempenho operacional no mundo real.
