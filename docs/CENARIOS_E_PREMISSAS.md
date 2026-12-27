# Cenários, premissas e projeções

Implementação: `app/engines/scenarios.py` e `app/engines/cashflow.py` (`project_cash`, `growth_simulator`, `sales_needed_for_goal`). Tela: “Cenários — Antes de decidir, explore as possibilidades.” com seis seções (Três cenários, Simulador de vendas, Campanha, Preço e demanda, Automação, Projeção de caixa).

## Regra de ouro

Simulações **não são previsões**. O cenário central se chama “Estimativa central”, não “realista”. Nenhuma probabilidade é inventada. Todo resultado lista as premissas e limitações.

## Três cenários (`simulate_scenarios`)

Entradas: faturamento de referência, custos variáveis como % do faturamento, despesas fixas, **novo gasto mensal**, investimento inicial, meta de faturamento (opcional) e as hipóteses de crescimento (pessimista, central, otimista).

Para cada cenário:

- Faturamento simulado = referência × (1 + crescimento).
- Custos variáveis = faturamento simulado × (% variável).
- Custos e despesas totais = custos variáveis + despesas fixas + novo gasto mensal.
- Resultado operacional estimado = faturamento simulado − custos e despesas totais.
- Diferença em relação à situação atual = resultado simulado − resultado atual.
- Progresso potencial em relação à meta, quando há meta.
- Ponto de equilíbrio após o novo gasto = (despesas fixas + novo gasto) ÷ margem de contribuição decimal.
- Riscos identificáveis (ex.: resultado menor que o atual; meta não atingida; margem apertada).
- O **investimento inicial é gasto único** (entra no caixa do primeiro mês, quando aplicável), não despesa mensal recorrente.

### Caso de referência (Mercado Oliveira, testado)

Faturamento R$ 4.000,00; custos variáveis 60%; despesas fixas R$ 1.200,00; novo gasto mensal R$ 250,00; meta R$ 5.000,00.

| Cenário | Crescimento | Faturamento | Custos e despesas | Resultado | Ponto de equilíbrio |
|---|---|---|---|---|---|
| Pessimista | +10% | R$ 4.400,00 | R$ 4.090,00 | R$ 310,00 | R$ 3.625,00 |
| Estimativa central | +25% | R$ 5.000,00 | R$ 4.450,00 | R$ 550,00 | R$ 3.625,00 |
| Otimista | +40% | R$ 5.600,00 | R$ 4.810,00 | R$ 790,00 | R$ 3.625,00 |

- Faturamento necessário para cobrir o novo gasto de R$ 250,00 (margem de contribuição de 40%): **R$ 625,00**.
- Ponto de equilíbrio após o novo gasto: 1.200 + 250 = 1.450 ÷ 0,40 = **R$ 3.625,00**.

Esses valores são verificados em `tests/test_scenarios.py`.

## Simulador de crescimento comercial

Fórmula: **faturamento = dias de funcionamento × transações por dia × ticket médio**.

Calcula também: vendas adicionais necessárias para uma meta, ticket médio que atingiria a meta, faturamento adicional para cobrir um gasto (gasto ÷ margem de contribuição) e resultado adicional nas premissas. Pergunta se o negócio consegue atender às vendas adicionais — capacidade não é presumida ilimitada.

## Campanha de divulgação

Entradas: investimento, duração em meses, margem por venda, vendas adicionais por mês, gastos adicionais, capacidade. Saídas: receita incremental, contribuição incremental, custo incremental (investimento + gastos adicionais), resultado incremental, vendas necessárias para cobrir o gasto e impacto no caixa. O sistema não estima custo de aquisição nem conversão sem o usuário informar.

## Preço e demanda

Entradas: preço médio atual, novo preço, custo variável por venda, volume atual e variação esperada da demanda (padrão: o usuário informa; o sistema avisa quando assume demanda constante). Mostra novo faturamento, novo resultado, diferença e alerta de risco quando o aumento de preço reduz o resultado.

## Automação administrativa

Entradas: horas atuais por mês, horas após automação, custo de implantação, custo mensal, manutenção e valor atribuído à hora (opcional). Saídas: horas liberadas, custo mensal total, economia financeira (se houver), valor do tempo liberado (separado da economia em dinheiro), prazo simples de recuperação do investimento e conclusão — inclusive “não compensa”.

## Projeção de caixa (`project_cash`)

- Horizonte de **1 a 6 meses**.
- Saldo atual **opcional**: se não for informado, o saldo mês a mês fica “desconhecido” e só o movimento líquido é mostrado (nunca trata ausência como zero).
- Entradas e saídas recorrentes repetem todo mês; eventos pontuais (entrada/saída com mês escolhido) entram só naquele mês.
- Saldo futuro = saldo anterior + entradas previstas − saídas previstas.
- Identifica o **primeiro mês** em que o saldo ficaria negativo e informa: “Nas condições simuladas, o dinheiro disponível poderá ser insuficiente neste período.” Não afirma falência.
- Fluxo de caixa não é substituído por lucro; a tela lembra que “fluxo de caixa não é lucro”.

## Persistência de cenários

O botão “Salvar simulação” grava as premissas e os três cenários na tabela `scenarios` (histórico do negócio); ainda não há uma tela dedicada para listar esse histórico nesta versão. O botão “Exportar CSV” gera o arquivo com as premissas e os três cenários. A tabela `analysis_runs` existe para histórico de análises, mas ainda não é gravada automaticamente.

## Testes

`tests/test_scenarios.py` (12 testes): valores de referência, cobertura do gasto, ponto de equilíbrio pós-gasto, investimento inicial fora do mensal, campanha, preço/demanda, automação que compensa e que não compensa, projeção com saldo desconhecido, primeiro mês negativo e evento pontual. `tests/test_cashflow.py` (14 testes) cobre fluxo de caixa e projeção.
