"""Constantes e vocabulário do domínio (português brasileiro)."""
from __future__ import annotations

# Tipos de lançamento
ENTRY_TYPES: dict[str, str] = {
    "venda": "Venda",
    "receita": "Outra receita operacional",
    "custo_variavel": "Custo variável",
    "despesa_fixa": "Despesa fixa",
    "outra_despesa": "Outra despesa",
    "imposto": "Imposto",
    "conta_receber": "Conta a receber",
    "conta_pagar": "Conta a pagar",
    "entrada_caixa": "Entrada de caixa",
    "saida_caixa": "Saída de caixa",
    "aporte": "Aporte do proprietário",
    "emprestimo": "Empréstimo recebido",
    "retirada": "Retirada pessoal",
    "saldo_inicial": "Saldo inicial",
}

# Explicações curtas por tipo (para a interface)
ENTRY_TYPE_HELP: dict[str, str] = {
    "venda": "Valor vendido no período. Conta no faturamento mesmo quando ainda não foi recebido.",
    "receita": "Outra receita do negócio, como serviços ou aluguéis recebidos.",
    "custo_variavel": "Gasto que muda conforme as vendas (mercadorias, insumos, embalagens).",
    "despesa_fixa": "Gasto que existe todo mês, mesmo vendendo pouco (aluguel, internet).",
    "outra_despesa": "Despesa que não é fixa nem está ligada direto a uma venda.",
    "imposto": "Imposto informado pelo usuário (MEI, DAS, taxas).",
    "conta_receber": "Dinheiro que ainda vai entrar. Não entra no caixa até ser recebido.",
    "conta_pagar": "Dinheiro que ainda vai sair. Não entra no caixa até ser pago.",
    "entrada_caixa": "Dinheiro que entrou (ex.: resgate, devolução). Não é faturamento.",
    "saida_caixa": "Dinheiro que saiu e não é despesa do negócio. Não reduz o resultado.",
    "aporte": "Dinheiro do dono colocado no negócio. Aumenta o caixa, não é faturamento.",
    "emprestimo": "Dinheiro emprestado. Aumenta o caixa, não é faturamento.",
    "retirada": "Dinheiro que o dono retirou. Reduz o caixa, não é despesa do negócio.",
    "saldo_inicial": "Quanto havia em caixa antes do primeiro lançamento.",
}

STATUS_LABELS: dict[str, str] = {
    "recebido": "Recebido",
    "pago": "Pago",
    "a_receber": "A receber",
    "a_pagar": "A pagar",
    "realizado": "Realizado",
    "previsto": "Previsto",
    "cancelado": "Cancelado",
}

# Status possíveis por tipo
STATUS_OPTIONS: dict[str, list[str]] = {
    "venda": ["recebido", "a_receber", "previsto", "cancelado"],
    "receita": ["recebido", "a_receber", "previsto", "cancelado"],
    "custo_variavel": ["pago", "a_pagar", "previsto", "cancelado"],
    "despesa_fixa": ["pago", "a_pagar", "previsto", "cancelado"],
    "outra_despesa": ["pago", "a_pagar", "previsto", "cancelado"],
    "imposto": ["pago", "a_pagar", "previsto", "cancelado"],
    "conta_receber": ["a_receber", "previsto", "recebido", "cancelado"],
    "conta_pagar": ["a_pagar", "previsto", "pago", "cancelado"],
    "entrada_caixa": ["realizado", "previsto", "cancelado"],
    "saida_caixa": ["realizado", "previsto", "cancelado"],
    "aporte": ["realizado", "previsto", "cancelado"],
    "emprestimo": ["realizado", "previsto", "cancelado"],
    "retirada": ["realizado", "previsto", "cancelado"],
    "saldo_inicial": ["realizado", "cancelado"],
}

DEFAULT_STATUS: dict[str, str] = {
    "venda": "recebido",
    "receita": "recebido",
    "custo_variavel": "pago",
    "despesa_fixa": "pago",
    "outra_despesa": "pago",
    "imposto": "pago",
    "conta_receber": "a_receber",
    "conta_pagar": "a_pagar",
    "entrada_caixa": "realizado",
    "saida_caixa": "realizado",
    "aporte": "realizado",
    "emprestimo": "realizado",
    "retirada": "realizado",
    "saldo_inicial": "realizado",
}

# Classificação para cálculos
INFLOW_CASH_TYPES = {"venda", "receita", "entrada_caixa", "aporte", "emprestimo"}
OUTFLOW_CASH_TYPES = {"custo_variavel", "despesa_fixa", "outra_despesa", "imposto", "saida_caixa", "retirada"}
REVENUE_TYPES = {"venda", "receita"}
VARIABLE_COST_TYPES = {"custo_variavel", "outra_despesa", "imposto"}
FIXED_COST_TYPES = {"despesa_fixa"}
OPERATIONAL_EXPENSE_TYPES = VARIABLE_COST_TYPES | FIXED_COST_TYPES

CASH_IN_STATUSES = {"recebido", "realizado", "pago"}
CASH_OUT_STATUSES = {"pago", "realizado", "recebido"}
RECOGNIZED_REVENUE_STATUSES = {"recebido", "a_receber", "realizado"}
RECOGNIZED_EXPENSE_STATUSES = {"pago", "a_pagar", "realizado"}
IGNORED_STATUS = {"cancelado", "previsto"}

DOCUMENT_KINDS = {"csv": "CSV", "xlsx": "Planilha Excel", "pdf": "PDF textual",
                  "foto": "Foto", "json": "JSON", "txt": "Texto"}

REVIEW_CATEGORIES: dict[str, str] = {
    "arquivo_duplicado": "Arquivo duplicado",
    "registro_duplicado": "Registro duplicado",
    "valor_divergente": "Valor divergente",
    "campo_ausente": "Campo ausente",
    "data_invalida": "Data inválida",
    "periodo_incompativel": "Período incompatível",
    "total_incorreto": "Total matematicamente incorreto",
    "documento_ausente": "Documento referenciado não localizado",
    "erro_textual": "Possível erro de escrita",
    "correspondencia_ambigua": "Correspondência ambígua",
    "nao_classificado": "Informação não classificada",
    "pdf_sem_texto": "Documento sem conteúdo extraível",
}

REVIEW_STATUS_LABELS: dict[str, str] = {
    "aberto": "Aberto",
    "confirmado": "Confirmado",
    "ignorado": "Ignorado com justificativa",
    "nao_aplicavel": "Não aplicável",
    "adiado": "Adiado",
    "info_solicitada": "Informação solicitada",
}

GOAL_TYPES: dict[str, str] = {
    "aumentar_faturamento": "Aumentar faturamento",
    "aumentar_resultado": "Aumentar resultado",
    "reduzir_despesas": "Reduzir despesas",
    "aumentar_vendas": "Aumentar quantidade de vendas",
    "melhorar_ticket": "Melhorar ticket médio",
    "reserva": "Construir reserva financeira",
    "reduzir_dividas": "Reduzir dívidas",
    "organizar": "Organizar finanças",
    "personalizado": "Objetivo personalizado",
}

GOAL_STATUS_LABELS: dict[str, str] = {
    "atingida": "Meta atingida",
    "em_andamento": "Em andamento",
    "nao_atingida": "Não atingida ao final do prazo",
    "dados_insuficientes": "Dados insuficientes",
    "nao_iniciada": "Ainda não iniciada",
}

ACTION_STATUS_LABELS: dict[str, str] = {
    "nao_iniciada": "Não iniciada",
    "em_andamento": "Em andamento",
    "realizada": "Realizada",
    "adiada": "Adiada",
    "nao_viavel": "Não viável",
    "abandonada": "Abandonada",
}

RESTRICTION_CODES: dict[str, str] = {
    "nao_aumentar_precos": "Não posso aumentar preços",
    "sem_dinheiro_investir": "Não tenho dinheiro para investir",
    "sem_contratar": "Não consigo contratar funcionários",
    "sem_ampliar_horario": "Não posso ampliar o horário",
    "sem_apps_entrega": "Não quero vender por aplicativos",
    "sem_espaco_estoque": "Não tenho espaço para aumentar o estoque",
    "sem_tempo": "Não tenho tempo disponível",
    "ja_tentei": "Já tentei essa estratégia",
    "sem_dividas": "Não quero assumir dívidas",
}

# Códigos de restrição que bloqueiam estratégias
RESTRICTION_BLOCKS: dict[str, list[str]] = {
    "nao_aumentar_precos": ["preco", "margem"],
    "sem_dinheiro_investir": ["investimento"],
    "sem_contratar": ["equipe"],
    "sem_ampliar_horario": ["horario"],
    "sem_apps_entrega": ["delivery", "entrega"],
    "sem_espaco_estoque": ["estoque"],
    "sem_tempo": ["tempo"],
    "sem_dividas": ["emprestimo"],
}

# Palavras-chave nas estratégias que indicam cada tipo de restrição
STRATEGY_RESTRICTION_FLAGS: dict[str, list[str]] = {
    "nao_aumentar_precos": ["ajuste_preco"],
    "sem_dinheiro_investir": ["requer_investimento"],
    "sem_contratar": ["requer_contratacao"],
    "sem_ampliar_horario": ["requer_horario_extra"],
    "sem_apps_entrega": ["usa_delivery"],
    "sem_espaco_estoque": ["requer_estoque"],
    "sem_tempo": ["requer_tempo"],
    "sem_dividas": ["requer_divida"],
}

ORIENTATION_STATES: dict[str, str] = {
    "oportunidade": "Oportunidade identificada",
    "investigar": "Investigar antes de decidir",
    "teste": "Realizar um pequeno teste",
    "manter": "Manter estratégia atual",
    "risco": "Risco identificado",
    "dados_insuficientes": "Dados insuficientes",
    "incompativel": "Estratégia incompatível com as restrições",
}
