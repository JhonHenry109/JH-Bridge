# Motor financeiro

Implementação: `app/engines/finance.py` e `app/engines/cashflow.py`. Valores em centavos (`int`); percentuais em `Decimal` com arredondamento `ROUND_HALF_UP`. Toda função é pura e testável sem interface.

## Tipos de lançamento e o que entra em cada visão

| Tipo (`entry_type`) | Resultado (faturamento/receita?) | Custo variável | Despesa fixa | Caixa |
|---|---|---|---|---|
| `venda` | **Faturamento** (se reconhecida) | | | Entrada só quando recebida |
| `receita` | Outras receitas | | | Entrada só quando recebida |
| `custo_variavel` | | Sim | | Saída quando paga |
| `despesa_fixa` | | | Sim | Saída quando paga |
| `outra_despesa` | | Sim | | Saída quando paga |
| `imposto` | | Sim | | Saída quando pago |
| `conta_pagar` | | | | Saída só quando paga |
| `conta_receber` | | | | Entrada só quando recebida |
| `entrada_caixa` / `saida_caixa` | | | | Sim |
| `aporte` / `emprestimo` | **Não é faturamento** | | | Aumenta o caixa |
| `retirada` | **Não é despesa do negócio** | | | Reduz o caixa |
| `saldo_inicial` | | | | Define a abertura |

Status reconhecidos:

- **Vendas/receitas:** `recebido`, `a_receber`, `realizado`. `previsto` e `cancelado` ficam fora do resultado.
- **Custos/despesas:** `pago`, `a_pagar`, `realizado`. `previsto` e `cancelado` ficam fora.
- **Caixa:** entradas com `recebido`/`realizado`; saídas com `pago`/`realizado`, usando a data de baixa (`settled_date`) quando existir.
- Itens excluídos (`deleted_at`) nunca entram.

## Fórmulas

- **Faturamento** = soma das `venda` reconhecidas no período.
- **Receitas totais** = faturamento + outras `receita` reconhecidas.
- **Custos variáveis** = `custo_variavel` + `outra_despesa` + `imposto` reconhecidos.
- **Despesas fixas** = `despesa_fixa` reconhecidas.
- **Margem de contribuição (R$)** = receitas totais − custos variáveis.
- **Margem de contribuição (%)** = MC ÷ receitas totais × 100 (somente se receitas > 0).
- **Resultado operacional simplificado** = receitas totais − custos variáveis − despesas fixas.
- **Margem de resultado (%)** = resultado ÷ receitas totais × 100.
- **Ponto de equilíbrio (R$)** = despesas fixas ÷ (margem de contribuição % em decimal). Só é calculado quando a margem de contribuição é positiva. Ex.: 1.200 ÷ 0,40 = 3.000.
- **Ticket médio** = faturamento ÷ quantidade de vendas reconhecidas (cada lançamento `venda` é uma transação; nunca se usa quantidade de produtos).
- **Variação entre períodos** = atual − anterior (em R$). A variação percentual só aparece quando o valor anterior é positivo; com anterior zero ou negativo, a mudança é explicada em valor absoluto.
- **Fluxo de caixa** = saldo de abertura + entradas efetivas − saídas efetivas.
  - O saldo de abertura é a soma dos `saldo_inicial` até o fim do período, ajustado por entradas e saídas efetivas anteriores ao início do período.
  - Sem `saldo_inicial`, `closing_balance_cents` = `None` e há limitação explícita (“o saldo final não pode ser calculado”); o movimento líquido continua visível.

## Dados ausentes x zero

Se o período não tem nenhum lançamento reconhecido, todos os indicadores ficam `None` (`has_data=False`) — nunca zero automático. Já um mês com vendas de R$ 0,00 registradas tem zero de verdade. Isso é o que permite distinguir “não vendeu” de “não registrou”.

## Metas (`evaluate_goal`)

Para cada meta: valor atual (automático conforme o tipo, ou manual), valor desejado, diferença, crescimento/redução necessária em %, progresso e situação.

- Situações: **Atingida**, **Em andamento**, **Não atingida ao final do prazo**, **Dados insuficientes**, **Ainda não iniciada**.
- Meta de faturamento de um mês futuro não usa o faturamento do mês anterior como progresso: ele é mostrado como **referência** e serve para calcular o crescimento necessário (ex.: 4.000 → 5.000 = +25%).
- Metas de reduzir despesas são tratadas como redução, não como crescimento.
- Metas sem valor monetário (`organizar`, `personalizado`) ficam “em andamento” sem progresso numérico.

## Valores de referência (testados)

| Indicador | Outubro/2026 | Novembro/2026 |
|---|---|---|
| Faturamento | R$ 3.600,00 | R$ 4.000,00 |
| Custos variáveis | R$ 2.160,00 | R$ 2.400,00 |
| Despesas fixas | R$ 1.140,00 | R$ 1.200,00 |
| Resultado operacional | R$ 300,00 | R$ 400,00 |
| Margem de contribuição | 40,0% | 40,0% |
| Margem de resultado | 8,3% | 10,0% |
| Ponto de equilíbrio | R$ 2.850,00 | R$ 3.000,00 |

Comparação nov × out: faturamento +11,11%; resultado +33,33%; despesas totais +9,09%; ticket médio R$ 100,00 (40 vendas de R$ 100,00); quantidade de vendas +4 (+11,11%).

## Limitações do resultado

O “resultado operacional simplificado” não é lucro líquido contábil: não calcula depreciação, provisões, impostos sobre o lucro, estoque por competência nem CMV contábil. Compras de estoque lançadas como custo variável seguem a data do lançamento. O app diz isso nas telas e relatórios.

## Testes

`tests/test_finance.py` (22 testes): indicadores do caso Mercado Oliveira, margens, ponto de equilíbrio, ticket médio e arredondamento, divisão por zero, valores negativos legítimos, dados ausentes, comparações, metas e situação.
