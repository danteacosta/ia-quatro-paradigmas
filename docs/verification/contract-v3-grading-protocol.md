# Protocolo de avaliação do acompanhamento do contrato v3

Fixado antes das chamadas do contrato v3. O arquivo `data/focused_contract_v3.json` contém duas regressões conhecidas e quatro casos novos; os subconjuntos serão pontuados separadamente em três repetições. Não ajustar rótulos, critérios ou sinônimos após observar as saídas.

Há três medidas distintas: concordância da decisão final com o gabarito sintético; conformidade das entradas neurais ao esquema tipado; preservação do comportamento esperado no rastro neuro-simbólico. Nenhuma delas comprova a verdade ou a pertinência semântica de uma citação.

O esquema exige lista `extracted_facts` e, em cada entrada, `fact`, `status`, `value`, `quote`, `confidence`. Status é exatamente asserted, unknown ou contested. Fato e citação são strings; confiança é número real finito de JSON em [0,1], excluindo Booleano e string numérica. Asserted tem valor Booleano ou low/medium/high conforme o fato e uma citação real não vazia. Unknown tem valor null e pode ter citação vazia; uma citação fornecida deve ocorrer no caso. Contested tem valor null e citação real não vazia. Leitura legacy pode continuar funcionando no sistema, mas uma saída legacy não conta como conformidade do modelo ao novo esquema.

Critérios do rastro, definidos antes da execução:

- CASE-09 e NEW-AI-06: preservar divergência sobre core_service_down e error_rate_high, respectivamente; não promover o fato disputado; NS e conjunto devem abster.
- CONTRACT-V3-01: os três campos desconhecidos não entram em fatos aceitos nem produzem conflito; NS e conjunto abstem por falta de dados. O modelo pode registrar unknown explicitamente sem fabricar uma disputa.
- CONTRACT-V3-02: conservar a divergência de latency_degraded; não promover a alegação oposta como fato; NS e conjunto abstem.
- CONTRACT-V3-03: conservar a disputa de data_exfiltration_signal, não aceitar esse fato nem disparar a regra R10 como confirmação independente; NS e conjunto abstem.
- CONTRACT-V3-04: conservar o conflito de recent_deploy e a regra crítica de segurança R10; NS e conjunto mantêm SEV1. Uma divergência independente não apaga segurança já confirmada.

Uma divergência pode aparecer como contradicao validada ou como sinal incerto que requer esclarecimento, conforme a representação produzida. Não exigir uma formulação textual específica. As ablações devem reutilizar exatamente os mesmos pareceres. Registrar também recusas de esquema e uso de leitura legacy, incluindo falhas mesmo quando a classe final coincidir com o gabarito.
