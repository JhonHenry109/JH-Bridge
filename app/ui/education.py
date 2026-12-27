"""Educação contextual: explicações curtas, com exemplo, aplicação e limitação."""
from __future__ import annotations

CONCEPTS: dict[str, dict] = {
    "faturamento": {
        "term": "Faturamento",
        "plain": "Faturamento é o valor das suas vendas. Isso não significa que todo esse dinheiro ficou com você.",
        "example": "Se você vendeu 40 produtos de R$ 100,00 no mês, o faturamento foi de R$ 4.000,00 — mesmo que parte das vendas ainda não tenha sido recebida.",
        "practice": "Compare o faturamento mês a mês para ver se as vendas estão crescendo, mas não tome decisões só por ele.",
        "limitation": "Venda a prazo conta no faturamento, mas não no caixa. Devoluções e cancelamentos precisam ser descontados.",
        "technical": "Receita bruta de vendas (critério de competência simplificado).",
    },
    "lucro": {
        "term": "Lucro",
        "plain": "Lucro é o que sobra depois de pagar todos os custos e despesas. No JH Bridge chamamos de resultado operacional estimado quando faltam informações contábeis.",
        "example": "Faturamento de R$ 4.000,00 − custos de R$ 2.400,00 − despesas de R$ 1.200,00 = R$ 400,00 de resultado.",
        "practice": "Ter lucro não significa ter dinheiro em caixa: parte pode estar em vendas a receber ou em estoque.",
        "limitation": "O resultado do JH Bridge é simplificado: não inclui depreciação, provisões ou ajustes contábeis. Não substitui a contabilidade.",
        "technical": "Resultado operacional simplificado (receitas operacionais − custos e despesas operacionais classificados).",
    },
    "resultado_operacional": {
        "term": "Resultado operacional",
        "plain": "É o que sobra das receitas do negócio depois de tirar custos variáveis e despesas fixas do período.",
        "example": "R$ 4.000,00 de receitas − R$ 2.400,00 de custos variáveis − R$ 1.200,00 de despesas fixas = R$ 400,00.",
        "practice": "Acompanhe a margem de resultado (resultado dividido pelas receitas): 10% significa que sobram R$ 10 de cada R$ 100 vendidos.",
        "limitation": "Empréstimos, aportes e retiradas não entram aqui. Eles mexem no caixa, não no resultado.",
        "technical": "Resultado operacional (antes de despesas financeiras e impostos sobre o lucro).",
    },
    "custos_fixos": {
        "term": "Custos e despesas fixos",
        "plain": "São gastos que existem todo mês, mesmo que você venda pouco: aluguel, internet, salários.",
        "example": "Se o aluguel é R$ 700,00, a internet R$ 110,00 e o ajudante R$ 190,00, as despesas fixas são R$ 1.000,00 por mês.",
        "practice": "Despesas fixas altas exigem mais vendas para cobrir o mês. Revise as recorrentes com calma.",
        "limitation": "Alguns gastos fixos são essenciais. Cortar sem avaliar pode prejudicar a operação.",
        "technical": "Custos e despesas fixos (não variam com o volume de vendas no curto prazo).",
    },
    "custos_variaveis": {
        "term": "Custos variáveis",
        "plain": "São gastos que mudam conforme você vende: mercadorias, embalagens, insumos.",
        "example": "Se cada venda de R$ 100,00 usa R$ 60,00 de mercadoria, os custos variáveis são 60% do faturamento.",
        "practice": "Custos variáveis mais baixos deixam mais margem para pagar as despesas fixas.",
        "limitation": "Se você não registrar esses custos, o resultado parece maior do que é.",
        "technical": "Custos variáveis diretamente ligados às vendas (inclui outras despesas variáveis e impostos informados).",
    },
    "margem_contribuicao": {
        "term": "Margem de contribuição",
        "plain": "É o que sobra das vendas depois dos gastos diretamente ligados a elas. Esse dinheiro ajuda a pagar as despesas fixas e depois forma o resultado.",
        "example": "Faturamento de R$ 4.000,00 com custos variáveis de R$ 2.400,00 deixa R$ 1.600,00 de margem (40%).",
        "practice": "Se as despesas fixas são R$ 1.200,00 e a margem é R$ 1.600,00, sobram R$ 400,00 de resultado.",
        "limitation": "A margem percentual depende da classificação correta dos custos variáveis.",
        "technical": "Receitas − custos e despesas variáveis; percentual = margem ÷ receitas.",
    },
    "fluxo_caixa": {
        "term": "Fluxo de caixa",
        "plain": "Fluxo de caixa mostra o dinheiro que realmente entrou e saiu do caixa no período.",
        "example": "Saldo inicial de R$ 1.000,00 + entradas de R$ 3.500,00 − saídas de R$ 3.600,00 = saldo final de R$ 900,00.",
        "practice": "Uma venda a prazo só entra no caixa quando o dinheiro é recebido. Empréstimo entra no caixa, mas não é faturamento.",
        "limitation": "Se o saldo inicial não for informado, o saldo final fica desconhecido; o sistema mostra só o movimento do período.",
        "technical": "Regime de caixa: saldo inicial + entradas efetivas − saídas efetivas.",
    },
    "capital_giro": {
        "term": "Capital de giro",
        "plain": "É o dinheiro disponível para manter o negócio funcionando no dia a dia: pagar fornecedores antes de receber as vendas.",
        "example": "Você compra mercadoria à vista e vende a prazo. Precisa de dinheiro para cobrir o tempo entre pagar e receber.",
        "practice": "Acompanhar contas a pagar e a receber ajuda a prever apertos e a construir uma reserva aos poucos.",
        "limitation": "O JH Bridge não calcula necessidades ideais de capital de giro sem dados de prazos e estoque.",
        "technical": "Capital de giro líquido = ativo circulante − passivo circulante (versão simplificada: disponibilidade de caixa).",
    },
    "ponto_equilibrio": {
        "term": "Ponto de equilíbrio",
        "plain": "É quanto o negócio precisa vender para pagar todos os gastos e ficar com resultado zero.",
        "example": "Despesas fixas de R$ 1.200,00 e margem de contribuição de 40%: R$ 1.200,00 ÷ 0,40 = R$ 3.000,00 de faturamento.",
        "practice": "Se o faturamento atual está abaixo do ponto de equilíbrio, o mês fecha no prejuízo nas condições atuais.",
        "limitation": "Só é calculado quando a margem de contribuição é positiva e mantém a mesma proporção das vendas.",
        "technical": "Ponto de equilíbrio = despesas fixas ÷ margem de contribuição (decimal).",
    },
    "ticket_medio": {
        "term": "Ticket médio",
        "plain": "É o valor médio de cada venda. Ajuda a entender se o crescimento vem de mais vendas ou de vendas maiores.",
        "example": "R$ 4.000,00 em 40 vendas = R$ 100,00 por venda.",
        "practice": "Cuidado: duas vendas no mesmo dia contam como duas transações. Quantidade de produtos não é quantidade de vendas.",
        "limitation": "Se as vendas forem lançadas agrupadas por dia, o ticket médio fica distorcido.",
        "technical": "Faturamento ÷ quantidade de transações de venda válidas.",
    },
    "contas_pagar": {
        "term": "Contas a pagar",
        "plain": "São valores que você já sabe que vai pagar, com data de vencimento.",
        "example": "A conta de energia de R$ 200,00 que vence dia 10 e ainda não foi paga.",
        "practice": "Elas não reduzem o caixa até serem pagas, mas entram na projeção de caixa dos próximos meses.",
        "limitation": "Se a conta for paga e continuar como 'a pagar', o caixa fica errado.",
        "technical": "Obrigações a pagar ainda não liquidadas.",
    },
    "contas_receber": {
        "term": "Contas a receber",
        "plain": "São valores que você tem para receber de vendas já feitas.",
        "example": "Uma venda a prazo de R$ 100,00 que o cliente vai pagar na semana que vem.",
        "practice": "Uma venda a prazo conta no resultado, mas só entra no caixa quando é recebida.",
        "limitation": "Pode não ser recebida (inadimplência). O sistema não estima risco de calote.",
        "technical": "Direitos a receber de clientes.",
    },
    "retirada": {
        "term": "Retirada pessoal",
        "plain": "É o dinheiro que o dono tira do negócio para usar na vida pessoal. Não é despesa do negócio.",
        "example": "Você retirou R$ 500,00 do caixa para despesas de casa. O caixa cai R$ 500,00; o resultado do negócio não muda.",
        "practice": "Registre retiradas separadamente. Misturar gastos pessoais com os do negócio distorce o resultado.",
        "limitation": "O tipo 'retirada' não calcula pró-labore nem encargos.",
        "technical": "Distribuição ao proprietário (redução de caixa, não despesa operacional).",
    },
    "aporte": {
        "term": "Aporte",
        "plain": "É dinheiro do próprio dono colocado no negócio. Aumenta o caixa, mas não é venda.",
        "example": "Você colocou R$ 1.000,00 do seu bolso no caixa da empresa. O caixa sobe R$ 1.000,00; o faturamento não muda.",
        "practice": "Registre aportes para não confundir com faturamento e não superestimar o resultado.",
        "limitation": "Aportes futuros podem ser planejados na projeção de caixa.",
        "technical": "Integralização de capital pelo proprietário.",
    },
}


def explanation_for_entry_type(entry_type: str) -> str:
    from app.core.constants import ENTRY_TYPE_HELP
    return ENTRY_TYPE_HELP.get(entry_type, "")
