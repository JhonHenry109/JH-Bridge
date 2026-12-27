"""Motor de análise, diagnóstico explicável e resumo automático (regras determinísticas).

Cada regra possui: id, versão, nome, condições (descritas), dados necessários,
evidências, explicação, causas possíveis, estratégias relacionadas, limitações e
referência conceitual. Nenhuma pontuação arbitrária de "saúde empresarial".
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.core.constants import ORIENTATION_STATES
from app.core.money import format_brl, format_percent
from app.engines.finance import compare_metrics, variation

RULES_VERSION = "1.0"


def _rule(rule_id: str, name: str, orientation: str, severity: str, title: str, explanation: str,
          evidence: list[str], possible_causes: str, strategies: list[str], limitations: str,
          reference: str, conditions: str, data_needed: str) -> dict:
    return {
        "id": rule_id, "version": RULES_VERSION, "name": name, "orientation": orientation,
        "orientation_label": ORIENTATION_STATES[orientation], "severity": severity,
        "title": title, "explanation": explanation, "evidence": evidence,
        "possible_causes": possible_causes, "strategies": strategies,
        "limitations": limitations, "reference": reference,
        "conditions": conditions, "data_needed": data_needed,
    }


def _category_totals(entries, start: str, end: str) -> dict[str, int]:
    totals: dict[str, int] = {}
    for e in entries:
        if e.deleted_at is not None or e.status in {"cancelado", "previsto"}:
            continue
        if not (start <= e.entry_date <= end):
            continue
        if e.entry_type in {"custo_variavel", "despesa_fixa", "outra_despesa", "imposto"}:
            key = (e.category or "Sem categoria").strip()
            totals[key] = totals.get(key, 0) + int(e.amount_cents)
    return totals


def diagnose(
    metrics: dict,
    prev_metrics: dict | None,
    cash: dict | None,
    goal_evals: list[dict] | None = None,
    open_high_impact_reviews: int = 0,
    entries: list | None = None,
    period_start: str | None = None,
    period_end: str | None = None,
    prev_start: str | None = None,
    prev_end: str | None = None,
) -> list[dict]:
    """Aplica as regras de diagnóstico e retorna a lista de achados explicáveis."""
    findings: list[dict] = []
    goal_evals = [g.get("evaluation", g) for g in (goal_evals or [])]
    entries = entries or []

    if not metrics.get("has_data"):
        findings.append(_rule(
            "DADOS_INSUFICIENTES", "Dados insuficientes para diagnóstico", "dados_insuficientes", "atencao",
            "Ainda não há registros neste período",
            "Sem lançamentos não é possível calcular faturamento, gastos e resultado. "
            "Importe uma planilha ou registre as primeiras vendas e despesas.",
            ["Nenhum lançamento reconhecido no período selecionado."],
            "Importação ainda não feita; período sem movimento; lançamentos apenas previstos.",
            ["registrar_gastos_diariamente", "organizar_vencimentos"],
            "Nenhuma conclusão financeira é tirada de um período vazio.",
            "SEBRAE - Gestão financeira para pequenos negócios (controle de gastos)",
            "nenhum lançamento reconhecido no período", "lançamentos do período",
        ))
        return findings

    rev = metrics["receitas_total_cents"]
    fat = metrics["faturamento_cents"]
    var = metrics["custos_variaveis_cents"]
    fix = metrics["despesas_fixas_cents"]
    mc = metrics["margem_contribuicao_cents"]
    res = metrics["resultado_cents"]
    mc_pct = metrics["margem_contribuicao_pct"]
    breakeven = metrics["ponto_equilibrio_cents"]

    # 1. Resultado negativo
    if res is not None and res < 0:
        findings.append(_rule(
            "RESULTADO_NEGATIVO", "Resultado operacional negativo", "risco", "alto",
            "Os gastos passaram das receitas no período",
            f"No período, as receitas foram {format_brl(rev)} e os custos e despesas somaram "
            f"{format_brl((var or 0) + (fix or 0))}. O resultado operacional estimado ficou negativo em "
            f"{format_brl(abs(res))}. Isso significa que, no critério de competência, o negócio gastou mais "
            "do que ganhou. Não significa automaticamente falta de dinheiro em caixa: veja o caixa separadamente.",
            [f"Receitas: {format_brl(rev)}", f"Custos variáveis: {format_brl(var)}",
             f"Despesas fixas: {format_brl(fix)}", f"Resultado: {format_brl(res)}"],
            "Queda nas vendas; aumento de custos; despesas fixas altas; mistura de gastos pessoais com os do negócio.",
            ["revisar_despesas_recorrentes", "comparar_fornecedores", "identificar_custos_produtos",
             "separar_pessoal_empresarial"],
            "Resultado simplificado, sem depreciação, provisões ou ajustes contábeis.",
            "SEBRAE - Gestão financeira (fluxo de caixa e controle de gastos)",
            "resultado operacional < 0", "receitas, custos variáveis e despesas fixas do período",
        ))

    # 2. Faturamento cresceu e resultado caiu
    if prev_metrics and prev_metrics.get("has_data"):
        v_fat = variation(fat, prev_metrics.get("faturamento_cents"))
        v_res = variation(res, prev_metrics.get("resultado_cents"))
        v_exp = variation((var or 0) + (fix or 0), (prev_metrics.get("custos_variaveis_cents") or 0) + (prev_metrics.get("despesas_fixas_cents") or 0))
        if v_fat["absolute_cents"] and v_fat["absolute_cents"] > 0 and v_res["absolute_cents"] is not None and v_res["absolute_cents"] < 0:
            pct_txt = f" ({format_percent(v_fat['pct'])})" if v_fat["pct"] is not None else ""
            findings.append(_rule(
                "FATURAMENTO_CRESCE_RESULTADO_CAI", "Faturamento crescente e resultado em queda", "investigar", "alto",
                "Você vendeu mais, mas sobrou menos",
                f"O faturamento passou de {format_brl(prev_metrics.get('faturamento_cents'))} para {format_brl(fat)}"
                f"{pct_txt}, mas o resultado caiu de {format_brl(prev_metrics.get('resultado_cents'))} para {format_brl(res)}. "
                "Os gastos cresceram mais que as vendas. Vale investigar quais custos e despesas aumentaram.",
                [f"Faturamento: {format_brl(prev_metrics.get('faturamento_cents'))} → {format_brl(fat)}",
                 f"Gastos: {format_brl((prev_metrics.get('custos_variaveis_cents') or 0) + (prev_metrics.get('despesas_fixas_cents') or 0))} → {format_brl((var or 0) + (fix or 0))}",
                 f"Resultado: {format_brl(prev_metrics.get('resultado_cents'))} → {format_brl(res)}"],
                "Custos variáveis que subiram mais que as vendas; aumento de despesas fixas; descontos; mistura de gastos pessoais.",
                ["identificar_custos_produtos", "comparar_fornecedores", "revisar_despesas_recorrentes",
                 "investigar_desperdicios"],
                "Os dois fatos ocorreram no mesmo período. Isso não prova que um causou o outro.",
                "SEBRAE - Gestão financeira (controle de gastos)",
                "variação do faturamento > 0 e variação do resultado < 0", "indicadores de dois períodos",
            ))

        # 3. Gastos que mais cresceram (categorias)
        if period_start and period_end and prev_start and prev_end:
            cur_cat = _category_totals(entries, period_start, period_end)
            prev_cat = _category_totals(entries, prev_start, prev_end)
            increases = []
            for cat_name, cur_val in cur_cat.items():
                prev_val = prev_cat.get(cat_name, 0)
                inc = cur_val - prev_val
                if inc > 0 and (prev_val == 0 or inc * 100 / prev_val >= 15):
                    increases.append((inc, cat_name, prev_val, cur_val))
                elif prev_val == 0 and cur_val > 0:
                    increases.append((cur_val, cat_name, 0, cur_val))
            increases.sort(reverse=True)
            for inc, cat_name, prev_val, cur_val in increases[:3]:
                if prev_val == 0:
                    detail = f"nova categoria neste período: {format_brl(cur_val)}"
                else:
                    detail = f"de {format_brl(prev_val)} para {format_brl(cur_val)} (+{format_percent(Decimal(inc) * 100 / Decimal(prev_val))})"
                # não repetir o mesmo achado do faturamento x resultado para a mesma causa genérica
                findings.append(_rule(
                    "GASTO_CATEGORIA_CRESCEU", "Gasto em categoria aumentou", "investigar", "medio",
                    f"O gasto com “{cat_name}” aumentou",
                    f"A categoria “{cat_name}” passou {detail}. Confira se esse aumento tem relação com o volume de vendas ou se é um gasto novo. "
                    "Este achado não afirma que o gasto é desnecessário.",
                    [f"Categoria: {cat_name}", detail],
                    "Mais vendas exigindo mais insumos; reajuste de preço; compra pontual; lançamento em categoria diferente.",
                    ["comparar_fornecedores", "identificar_custos_produtos", "revisar_despesas_recorrentes"],
                    "Categorias dependem de como os lançamentos foram classificados.",
                    "SEBRAE - Gestão financeira (controle de gastos)",
                    "aumento da categoria >= 15% ou categoria nova", "lançamentos categorizados dos dois períodos",
                ))

    # 4. Gastos fixos acima da margem de contribuição
    if mc is not None and fix is not None and mc > 0 and fix > mc:
        findings.append(_rule(
            "GASTOS_FIXOS_ACIMA_MARGEM", "Gastos fixos superiores à margem de contribuição", "risco", "alto",
            "As vendas atuais ainda não cobrem os gastos fixos",
            f"Depois dos gastos diretamente ligados às vendas, sobram {format_brl(mc)} "
            f"({format_percent(mc_pct)}) de margem de contribuição. As despesas fixas somam {format_brl(fix)}. "
            f"Faltam {format_brl(fix - mc)} para cobri-las. Para zerar o prejuízo, as vendas precisariam chegar a "
            f"{format_brl(breakeven)} por mês, mantendo as mesmas proporções.",
            [f"Margem de contribuição: {format_brl(mc)}", f"Despesas fixas: {format_brl(fix)}",
             f"Ponto de equilíbrio: {format_brl(breakeven)}", f"Faturamento atual: {format_brl(fat)}"],
            "Despesas fixas altas; margem de contribuição baixa; queda nas vendas.",
            ["revisar_despesas_recorrentes", "comparar_fornecedores", "divulgacao_local",
             "combos_produtos", "horarios_ociosos"],
            "Ponto de equilíbrio válido somente se os custos variáveis mantiverem a mesma proporção das vendas.",
            "SEBRAE - Gestão financeira (ponto de equilíbrio e capital de giro)",
            "margem de contribuição > 0 e despesas fixas > margem de contribuição",
            "receitas, custos variáveis e despesas fixas",
        ))

    # 5. Resultado positivo e caixa reduzido
    if res is not None and res > 0 and cash is not None and cash.get("opening_known"):
        net = cash.get("net_cents", 0)
        closing = cash.get("closing_balance_cents")
        if net < 0 or (closing is not None and closing < 0):
            findings.append(_rule(
                "RESULTADO_POSITIVO_CAIXA_REDUZIDO", "Resultado positivo e caixa reduzido", "investigar", "alto",
                "O resultado foi positivo, mas o dinheiro em caixa diminuiu",
                f"O resultado operacional estimado foi {format_brl(res)}, mas o caixa teve movimento líquido de "
                f"{format_brl(net)} no período. " +
                (f"O saldo final estimado é {format_brl(closing)}." if closing is not None else "") +
                " Vendas a prazo, retiradas, compras de estoque ou pagamentos de dívidas podem explicar a diferença.",
                [f"Resultado: {format_brl(res)}", f"Movimento líquido de caixa: {format_brl(net)}"]
                + ([f"Saldo final estimado: {format_brl(closing)}"] if closing is not None else []),
                "Vendas a receber ainda não recebidas; retiradas pessoais; compra de estoque; pagamento de contas atrasadas.",
                ["planejar_recebimentos", "separar_pessoal_empresarial", "construir_reserva"],
                "Caixa e resultado usam critérios diferentes. Não há informação de estoque nesta análise.",
                "SEBRAE - Gestão financeira (fluxo de caixa x lucro)",
                "resultado > 0 e movimento de caixa < 0", "lançamentos de resultado e saldos/entradas/saídas de caixa",
            ))

    # 6. Caixa final negativo
    if cash is not None and cash.get("closing_balance_cents") is not None and cash["closing_balance_cents"] < 0:
        findings.append(_rule(
            "CAIXA_NEGATIVO", "Caixa estimado negativo", "risco", "alto",
            "O saldo de caixa estimado ficou negativo",
            f"Com o saldo inicial e os movimentos registrados, o caixa estimado terminou em "
            f"{format_brl(cash['closing_balance_cents'])}. Em termos práticos, as saídas superaram o dinheiro disponível.",
            [f"Saldo inicial: {format_brl(cash.get('opening_balance_cents'))}",
             f"Entradas efetivas: {format_brl(cash.get('inflows_cents'))}",
             f"Saídas efetivas: {format_brl(cash.get('outflows_cents'))}"],
            "Pagamentos maiores que as entradas; vendas a prazo; retiradas; saldo inicial desatualizado.",
            ["planejar_recebimentos", "organizar_vencimentos", "revisar_despesas_recorrentes"],
            "Pode haver dinheiro em banco não registrado como saldo inicial.",
            "SEBRAE - Gestão financeira (fluxo de caixa)",
            "saldo final calculado < 0", "saldo inicial e movimentos efetivos de caixa",
        ))

    # 7. Métricas do período: objetivo sem problemas
    has_problem = any(f["severity"] in {"alto", "medio"} for f in findings)
    if not has_problem:
        findings.append(_rule(
            "SEM_PROBLEMAS_RELEVANTES", "Sem problemas relevantes nas regras aplicadas", "manter", "info",
            "Nenhuma mudança é necessária com base nas evidências disponíveis",
            f"Nas regras verificadas, o negócio cobriu custos e despesas no período"
            + (f", com resultado estimado de {format_brl(res)} ({format_percent(metrics.get('margem_resultado_pct'))} das receitas)" if res is not None else "")
            + ". Continuar acompanhando e mantendo os registros em dia é a orientação mais adequada agora.",
            [f"Faturamento: {format_brl(fat)}", f"Resultado: {format_brl(res)}",
             f"Margem de contribuição: {format_percent(mc_pct)}"],
            "—",
            ["registrar_gastos_diariamente", "revisar_despesas_recorrentes"],
            "As regras cobrem apenas as situações verificadas. Não é uma avaliação completa do negócio.",
            "SEBRAE - Gestão financeira; McKenzie & Woodruff (NBER, 2015) - práticas administrativas",
            "nenhuma regra de risco ou atenção foi acionada", "indicadores do período",
        ))

    # 8. Metas acima do histórico
    for ev in goal_evals:
        req = ev.get("required_pct")
        if ev.get("goal_type") in {"aumentar_faturamento", "aumentar_resultado", "aumentar_vendas", "melhorar_ticket"} \
                and req is not None and req > 50:
            findings.append(_rule(
                "META_ACIMA_HISTORICO", "Meta muito superior ao histórico", "investigar", "medio",
                f"A meta “{ev['title']}” exige um salto grande",
                f"Para sair de {format_brl(ev.get('reference_cents'))} e chegar a {format_brl(ev.get('target_cents'))} "
                f"em um único período, seria necessário crescer {format_percent(req)}. Antes de assumir esse compromisso, "
                "avalie demanda, capacidade de atendimento e recursos disponíveis. Considere testar em etapas.",
                [f"Referência (período anterior): {format_brl(ev.get('reference_cents'))}",
                 f"Objetivo: {format_brl(ev.get('target_cents'))}", f"Crescimento necessário: {format_percent(req)}"],
                "Meta definida sem base no histórico; expectativa de evento atípico; erro no valor da meta.",
                ["testes_demanda", "divulgacao_local", "fidelizacao", "diversificacao_controlada"],
                "Crescimento passado não garante crescimento futuro.",
                "McKenzie & Woodruff (NBER, 2015) - planejamento financeiro em pequenas empresas",
                "crescimento necessário > 50% sobre o período anterior", "meta e resultado do período anterior",
            ))

    # 9. Gastos pessoais misturados
    personal_words = ("pessoal", "minha casa", "família", "familia", "supermercado", "escola", "condomínio", "condominio")
    mixed = []
    for e in entries:
        if e.deleted_at is not None or e.status == "cancelado":
            continue
        if e.entry_type in {"despesa_fixa", "outra_despesa", "custo_variavel"}:
            text = f"{e.description} {e.category}".lower()
            if any(w in text for w in personal_words):
                mixed.append(e)
    if mixed:
        total_mixed = sum(int(e.amount_cents) for e in mixed)
        findings.append(_rule(
            "GASTOS_PESSOAIS_MISTURADOS", "Possíveis gastos pessoais misturados aos do negócio", "investigar", "medio",
            "Alguns lançamentos parecem ser pessoais",
            f"Encontramos {len(mixed)} lançamento(s) com palavras ligadas à vida pessoal, somando {format_brl(total_mixed)}, "
            "classificados como gastos do negócio. Se forem pessoais, o resultado do negócio e o caixa ficam distorcidos. "
            "Use o tipo “Retirada pessoal” para dinheiro que você retira, e mantenha contas separadas.",
            [f"{e.entry_date}: {e.description} — {format_brl(e.amount_cents)}" for e in mixed[:5]],
            "Conta única para pessoa física e negócio; lançamento rápido sem classificação.",
            ["separar_pessoal_empresarial", "registrar_gastos_diariamente"],
            "A identificação é por palavras no texto e pode gerar falsos positivos.",
            "SEBRAE - Gestão financeira (separação de finanças pessoais e empresariais)",
            "descrição/categoria de despesa contém termo pessoal", "lançamentos de despesa",
        ))

    # 10. Revisões abertas de alto impacto
    if open_high_impact_reviews > 0:
        findings.append(_rule(
            "REVISOES_ABERTAS", "Revisões abertas que afetam indicadores", "investigar", "medio",
            "Há inconsistências nos dados ainda não revisadas",
            f"Existem {open_high_impact_reviews} item(ns) de revisão de alto impacto em aberto. "
            "Enquanto não forem conferidos, os indicadores afetados têm confiabilidade menor. "
            "Abra a aba Revisões para ver o que foi encontrado e o que conferir.",
            [f"Revisões abertas de alto impacto: {open_high_impact_reviews}"],
            "Importação incompleta; arquivo divergente; campo obrigatório ausente.",
            ["registrar_gastos_diariamente", "organizar_vencimentos"],
            "O item de revisão aponta uma suspeita, não um erro confirmado.",
            "ANPD - Guia de segurança para agentes de tratamento de pequeno porte (qualidade dos dados)",
            "itens de revisão abertos com impacto alto", "central de revisões",
        ))

    return findings


def assess_confidence(metrics: dict, review_items: list, cash_known: bool) -> dict:
    """Confiabilidade dos indicadores (não é nota de saúde da empresa)."""
    reasons: list[str] = []
    level = "alta"
    if not metrics.get("has_data"):
        return {"level": "sem_dados", "label": "Sem dados suficientes",
                "reasons": ["Nenhum lançamento reconhecido no período."]}
    high_open = [r for r in review_items if r["impact_level"] == "alto"
                 and r["status"] in {"aberto", "adiado", "info_solicitada"}]
    med_open = [r for r in review_items if r["impact_level"] in {"alto", "medio"}
                and r["status"] in {"aberto", "adiado", "info_solicitada"}]
    if high_open:
        level = "baixa"
        reasons.append(f"{len(high_open)} inconsistência(s) de alto impacto ainda em aberto na revisão.")
    elif med_open:
        level = "media"
        reasons.append(f"{len(med_open)} ponto(s) de atenção em aberto na revisão.")
    if not cash_known:
        if level == "alta":
            level = "media"
        reasons.append("Saldo inicial de caixa não informado: o saldo em caixa é desconhecido.")
    if metrics.get("custos_variaveis_cents") == 0:
        if level == "alta":
            level = "media"
        reasons.append("Nenhum custo variável registrado: o resultado pode estar superestimado.")
    if not reasons:
        reasons.append("Registros importados e revisados, sem pendências de alto impacto.")
    labels = {"alta": "Alta", "media": "Média", "baixa": "Baixa", "sem_dados": "Sem dados"}
    return {"level": level, "label": labels[level], "reasons": reasons}


# ---------------------------------------------------------------------------
# Resumo automático (regras determinísticas, sem IA generativa)
# ---------------------------------------------------------------------------

def _period_label(start: str, end: str) -> str:
    try:
        d = date.fromisoformat(start)
        return d.strftime("%m/%Y")
    except Exception:
        return f"{start} a {end}"


def generate_summary(business_name: str, metrics: dict, prev_metrics: dict | None,
                     cash: dict | None, goal_evals: list[dict], findings: list[dict],
                     period_label: str = "neste período", prev_label: str = "no período anterior") -> dict:
    sections: dict[str, list[str]] = {
        "situacao_geral": [], "mudancas_relevantes": [], "pontos_positivos": [],
        "pontos_de_atencao": [], "metas": [], "proximas_acoes": [], "limitacoes": [],
    }
    if not metrics.get("has_data"):
        sections["situacao_geral"].append(
            f"{business_name} ainda não tem lançamentos reconhecidos em {period_label}. "
            "Não é possível dizer quanto vendeu, gastou ou sobrou. O próximo passo é importar um arquivo ou registrar os primeiros lançamentos."
        )
        sections["proximas_acoes"].append("Registrar ou importar as vendas e despesas do período.")
        sections["limitacoes"].append("Sem dados financeiros não há indicadores calculados.")
        return sections

    fat = metrics["faturamento_cents"]
    rec = metrics["receitas_total_cents"]
    var = metrics["custos_variaveis_cents"]
    fix = metrics["despesas_fixas_cents"]
    res = metrics["resultado_cents"]
    gastos = (var or 0) + (fix or 0)

    # 1. Situação geral
    sentence = f"Seu negócio registrou {format_brl(fat)} em vendas em {period_label}"
    if rec and rec > (fat or 0):
        sentence += f" e {format_brl(rec)} em receitas totais (incluindo outras receitas)"
    comparisons = compare_metrics(metrics, prev_metrics) if prev_metrics and prev_metrics.get("has_data") else None
    if comparisons:
        v = comparisons["faturamento_cents"]
        if v["pct"] is not None:
            direction = "um aumento" if v["absolute_cents"] >= 0 else "uma redução"
            sentence += f", {direction} de {format_percent(abs(v['pct']))} em relação ao período anterior"
        elif v["absolute_cents"]:
            sentence += f", variação de {format_brl(v['absolute_cents'], show_sign=True)} em relação ao período anterior"
        sentence += "."
    else:
        sentence += "."
    sentence += f" Os gastos informados totalizaram {format_brl(gastos)}"
    sentence += f", deixando um resultado operacional estimado de {format_brl(res)}"
    if metrics.get("margem_resultado_pct") is not None:
        sentence += f" ({format_percent(metrics['margem_resultado_pct'])} das receitas)"
    sentence += "."
    sections["situacao_geral"].append(sentence)

    # 2. Mudanças relevantes
    if comparisons:
        for key in ("resultado_cents", "custos_variaveis_cents", "despesas_fixas_cents", "ticket_medio_cents", "vendas_quantidade"):
            item = comparisons[key]
            if item["absolute_cents"] is None or item["absolute_cents"] == 0:
                continue
            direction = "subiu" if item["absolute_cents"] > 0 else "caiu"
            is_count = key == "vendas_quantidade"
            def _fmt(v):
                return str(int(v)) if is_count else format_brl(v)
            if item["pct"] is not None:
                sections["mudancas_relevantes"].append(
                    f"{item['label']} {direction} de {_fmt(item['previous'])} para {_fmt(item['current'])} "
                    f"({format_percent(abs(item['pct']))})."
                )
            else:
                sections["mudancas_relevantes"].append(
                    f"{item['label']}: de {_fmt(item['previous'])} para {_fmt(item['current'])}. {item['note']}"
                )
    if not sections["mudancas_relevantes"]:
        sections["mudancas_relevantes"].append(
            "Não há período anterior comparável. Este resumo mostra apenas a situação atual." if not comparisons
            else "Nenhuma mudança relevante foi identificada em relação ao período anterior."
        )

    # 3. Pontos positivos
    if res is not None and res > 0:
        sections["pontos_positivos"].append(f"O resultado operacional foi positivo: {format_brl(res)}.")
    if metrics.get("margem_contribuicao_cents") and metrics["margem_contribuicao_cents"] > 0:
        sections["pontos_positivos"].append(
            f"A margem de contribuição foi de {format_brl(metrics['margem_contribuicao_cents'])} "
            f"({format_percent(metrics['margem_contribuicao_pct'])} das receitas): é o que sobra para pagar os gastos fixos."
        )
    if comparisons and comparisons["faturamento_cents"]["absolute_cents"] and comparisons["faturamento_cents"]["absolute_cents"] > 0:
        sections["pontos_positivos"].append("O faturamento cresceu em relação ao período anterior.")
    if cash and cash.get("opening_known") and cash.get("net_cents", 0) > 0:
        sections["pontos_positivos"].append(f"O caixa teve entrada líquida de {format_brl(cash['net_cents'])} no período.")
    if not sections["pontos_positivos"]:
        sections["pontos_positivos"].append("Nenhum ponto positivo relevante foi identificado nas regras aplicadas.")

    # 4. Pontos de atenção
    for f in findings:
        if f["severity"] in {"alto", "medio"}:
            sections["pontos_de_atencao"].append(f"{f['title']}: {f['explanation']}")
    if not sections["pontos_de_atencao"]:
        sections["pontos_de_atencao"].append("Nenhum problema relevante foi identificado nas regras aplicadas.")

    # 5. Metas
    for item in goal_evals:
        ev = item.get("evaluation", item)
        falta = ""
        if ev.get("situation") == "em_andamento" and ev.get("difference_cents") is not None and ev["goal_type"] != "reduzir_despesas":
            falta = f" Faltam {format_brl(ev['difference_cents'])}."
        if ev.get("situation") == "nao_iniciada" and ev.get("required_pct") is not None and ev.get("reference_cents") is not None:
            falta = (f" Considerando o período anterior ({format_brl(ev['reference_cents'])}), seria necessário crescer "
                     f"{format_percent(ev['required_pct'])} para alcançar {format_brl(ev['target_cents'])}.")
            if ev.get("end_date"):
                falta += " O resultado anterior é referência, não progresso desta meta."
        sections["metas"].append(f"{ev['title']} — {ev['situation_label']}.{falta}")
    if not goal_evals:
        sections["metas"].append("Nenhuma meta cadastrada. Você pode definir uma na aba Metas.")

    # 6. Próximas ações
    strat_actions = {
        "revisar_despesas_recorrentes": "Revisar despesas recorrentes e cancelar o que não é usado.",
        "comparar_fornecedores": "Comparar preços com outros fornecedores.",
        "identificar_custos_produtos": "Conferir o custo real dos produtos mais vendidos.",
        "separar_pessoal_empresarial": "Separar as movimentações pessoais das do negócio.",
        "planejar_recebimentos": "Conferir contas a receber e datas de recebimento.",
        "organizar_vencimentos": "Organizar as contas a pagar por data de vencimento.",
        "registrar_gastos_diariamente": "Registrar os gastos diariamente para não perder informação.",
    }
    added = set()
    for f in findings:
        if f["severity"] in {"alto", "medio"}:
            for s in f["strategies"]:
                if s in strat_actions and s not in added:
                    sections["proximas_acoes"].append(strat_actions[s])
                    added.add(s)
                if len(added) >= 3:
                    break
        if len(added) >= 3:
            break
    if not sections["proximas_acoes"]:
        sections["proximas_acoes"].append("Manter os registros em dia e acompanhar os indicadores no próximo período.")

    # 7. Limitações
    sections["limitacoes"].extend(metrics.get("limitations", []))
    if cash and not cash.get("opening_known"):
        sections["limitacoes"].append(cash.get("limitation") or "Saldo inicial de caixa não informado.")
    if prev_metrics and not prev_metrics.get("has_data"):
        sections["limitacoes"].append("O período anterior não tem dados; não foi feita comparação.")
    return sections
