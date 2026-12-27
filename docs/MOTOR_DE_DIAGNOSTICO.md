# Motor de diagnóstico e orientação

Implementação: `app/engines/analysis.py` (`RULES_VERSION = "1.0"`), `app/engines/recommendations.py`, biblioteca em `knowledge/strategies.json`. O diagnóstico é **determinístico**: regras explícitas sobre indicadores calculados, sem IA generativa, sem “pontuação de saúde” e sem classificar a empresa como boa ou ruim por um único indicador.

## Estrutura de um achado

Cada regra devolve:

- `id` e `version`: identificador estável e versão das regras;
- `name` e `title`: nome da regra e frase para o usuário;
- `orientation`: uma das 7 orientações do motor de orientação;
- `severity`: `info`, `atencao`, `alto`;
- `explanation`: o que os números mostram, em linguagem simples;
- `evidence`: indicadores e ids de lançamentos que sustentam a conclusão;
- `possible_causes`: causas possíveis (não afirmações de causalidade);
- `strategies`: ids de estratégias relacionadas;
- `limitations`: o que os dados não permitem concluir.

Orientações possíveis: **Oportunidade identificada**, **Investigar antes de decidir**, **Realizar um pequeno teste**, **Manter estratégia atual**, **Risco identificado**, **Dados insuficientes**, **Estratégia incompatível com as restrições**.

## Regras implementadas (11)

| ID | Quando dispara | Orientação | Severidade |
|---|---|---|---|
| `DADOS_INSUFICIENTES` | Período sem lançamentos reconhecidos | Dados insuficientes | atenção |
| `RESULTADO_NEGATIVO` | Resultado operacional < 0 | Risco identificado | alto |
| `FATURAMENTO_CRESCE_RESULTADO_CAI` | Faturamento cresce e resultado diminui em relação ao período anterior | Investigar antes de decidir | alto |
| `GASTO_CATEGORIA_CRESCEU` | Uma categoria de gasto cresce acima do faturamento (ou surge nova), com valor relevante | Investigar antes de decidir | médio |
| `GASTOS_FIXOS_ACIMA_MARGEM` | Margem de contribuição não cobre as despesas fixas (ou MC ≤ 0) | Risco identificado | alto |
| `RESULTADO_POSITIVO_CAIXA_REDUZIDO` | Resultado positivo, mas caixa efetivo do período negativo/insuficiente | Investigar antes de decidir | médio |
| `CAIXA_NEGATIVO` | Saldo final de caixa negativo (com saldo inicial informado) | Risco identificado | alto |
| `META_ACIMA_HISTORICO` | Meta exige crescimento muito acima do histórico observado | Investigar antes de decidir | médio |
| `GASTOS_PESSOAIS_MISTURADOS` | Há retiradas ou despesas sem classificação que misturam pessoal e empresarial | Investigar antes de decidir | médio |
| `REVISOES_ABERTAS` | Revisões de impacto alto abertas comprometem os números | Dados insuficientes (confiabilidade reduzida) | atenção |
| `SEM_PROBLEMAS_RELEVANTES` | Nenhuma regra anterior disparou | Manter estratégia atual | info |

“Nenhuma mudança é necessária” é uma conclusão válida: nesse caso `recommendations.recommend` devolve **zero estratégias** e a conclusão é manter o acompanhamento. O sistema não recomenda mudar só para ter o que recomendar.

## Resumo automático (`generate_summary`)

Texto determinístico em 7 partes: situação geral, mudanças relevantes, pontos positivos, pontos de atenção, situação das metas, próximas ações e limitações dos dados. Exemplo real do Mercado Oliveira (novembro/2026):

> Seu negócio registrou R$ 4.000,00 em vendas em novembro de 2026, um aumento de 11,1% em relação a outubro de 2026. Os gastos informados totalizaram R$ 3.600,00, deixando um resultado operacional estimado de R$ 400,00. Para alcançar a próxima meta de R$ 5.000,00, será necessário aumentar o faturamento em 25,0%.

Cada frase quantitativa vem dos indicadores calculados; não há texto pré-programado fingindo ser IA nem linguagem alarmista.

## Confiabilidade (`assess_confidence`)

Indicador qualitativo com justificativa: dados presentes no período, saldo inicial conhecido, revisões abertas de impacto alto, número de meses com dados, presença de datas ambíguas. Aparece no cabeçalho do Meu negócio e nos relatórios.

## Recomendações adaptativas

1. Achados são ordenados por severidade; cada um traz estratégias relacionadas.
2. Estratégias passam por filtro de **restrições ativas** da empresa (tabela `restrictions`): `nao_aumentar_precos` (bloqueia estratégias com a flag `ajuste_preco`), `sem_dinheiro_investir` (bloqueia `requer_investimento`), `sem_funcionarios`, `nao_ampliar_horario`, `nao_vender_apps`, `sem_espaco_estoque`, `sem_tempo`, `nao_assumir_dividas`, `ja_tentei:<id>` e texto livre.
3. Estratégias bloqueadas não são escondidas: aparecem com o motivo e o que a empresa pode fazer. Quando preço/investimento é bloqueado, o sistema sugere **alternativas de baixo custo** (ex.: aumentar transações, fidelização, divulgação orgânica, redução de custos).
4. Se nada for viável, o sistema diz isso (`no_viable`) em vez de forçar uma recomendação.
5. Restrições podem ter justificativa e são temporárias/revisáveis pelo usuário em Configurações/Meu plano.

## Biblioteca de estratégias

`knowledge/strategies.json` — **27 estratégias** em 4 categorias: organização financeira (6), redução de gastos (6), crescimento comercial (10), organização operacional (5). Cada uma: `id`, `name`, `category`, `objective`, `compatible_segments`, `data_needed`, `conditions`, `possible_costs`, `possible_benefits`, `risks`, `restrictions` (flags), `result_indicator`, `test_guidance`, `conceptual_source`, `limitations`.

Nenhuma estratégia promete resultado: todas descrevem possíveis gastos, benefícios e riscos e sugerem um teste pequeno com indicador de sucesso.

## Simuladores de estratégia (`scenarios.evaluate_*`)

- **Campanha:** investimento, duração, margem por venda, vendas adicionais hipotéticas → receita incremental, contribuição incremental, custo, resultado incremental, vendas necessárias para cobrir o gasto e impacto no caixa. Não inventa custo de aquisição nem supõe que toda pessoa alcançada compra.
- **Preço e demanda:** variação de preço + variação de demanda + custo variável → avisa que aumentar preço pode reduzir vendas; não assume demanda constante.
- **Automação:** horas atuais, horas após, custo de implantação, custo mensal e manutenção → economia financeira x valor do tempo liberado; pode concluir que **não compensa**.

## Testes

`tests/test_diagnostics.py` (14 testes): empresa sem problemas, resultado negativo, dados insuficientes, gasto por categoria crescendo, caixa reduzido com resultado positivo, caixa negativo, meta acima do histórico, restrições e recomendações incompatíveis, alternativas e conclusão de manutenção.
