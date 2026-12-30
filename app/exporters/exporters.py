"""Exportação de dados: CSV, XLSX, HTML e PDF. Apenas local, sem envio externo."""
from __future__ import annotations

import csv
from datetime import datetime
from html import escape
from pathlib import Path

from app import __version__
from app.core.constants import (
    ACTION_STATUS_LABELS, ENTRY_TYPES, GOAL_STATUS_LABELS, REVIEW_CATEGORIES, REVIEW_STATUS_LABELS,
    STATUS_LABELS,
)
from app.core.money import format_brl, format_date_br, format_percent

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value) -> str:
    """Protege campos textuais contra injeção de fórmulas em planilhas (CSV/Excel)."""
    if value is None:
        return ""
    s = str(value)
    stripped = s.lstrip(" ")
    if stripped[:1] in FORMULA_PREFIXES and not _looks_like_number(s):
        return "'" + s
    return s


def _looks_like_number(s: str) -> bool:
    try:
        float(s.replace(",", "."))
        return True
    except Exception:
        return False


def _write_csv(path: str | Path, headers: list[str], rows: list[list]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(headers)
        for r in rows:
            w.writerow([safe_cell(c) if not isinstance(c, (int, float)) else c for c in r])
    return path


def export_entries_csv(dest: str | Path, business_name: str, entries: list) -> Path:
    headers = ["Empresa", "Data", "Descrição", "Valor (R$)", "Tipo", "Categoria", "Situação",
               "Vencimento", "Baixa/Recebimento", "Origem", "Referência", "Documento"]
    rows = []
    for e in entries:
        rows.append([
            business_name, format_date_br(e.entry_date), e.description, f"{e.amount_cents/100:.2f}".replace(".", ","),
            ENTRY_TYPES.get(e.entry_type, e.entry_type), e.category, STATUS_LABELS.get(e.status, e.status),
            format_date_br(e.due_date) if e.due_date else "", format_date_br(e.settled_date) if e.settled_date else "",
            e.origin, e.reference_id or "", e.document_id or "",
        ])
    return _write_csv(dest, headers, rows)


def export_report_xlsx(dest: str | Path, business_name: str, analysis: dict, goals: list[dict],
                       review_items: list[dict], actions: list[dict]) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="25483B")

    def style_header(ws, ncols):
        for c in range(1, ncols + 1):
            cell = ws.cell(row=1, column=c)
            cell.font = head_font
            cell.fill = head_fill
        ws.freeze_panes = "A2"

    # Resumo
    ws = wb.active
    ws.title = "Resumo"
    m = analysis["metrics"]
    ws.append(["JH Bridge — Resumo empresarial"])
    ws.append(["Empresa", safe_cell(business_name)])
    ws.append(["Período", analysis["period_label"]])
    ws.append(["Data da geração", datetime.now().strftime("%d/%m/%Y %H:%M")])
    ws.append(["Confiabilidade dos indicadores", analysis["confidence"]["label"]])
    ws.append([])
    ws.append(["Indicador", "Valor", "Observação"])
    ws["A7"].font = head_font
    ws["B7"].font = head_font
    ws["C7"].font = head_font
    ws["A7"].fill = head_fill
    ws["B7"].fill = head_fill
    ws["C7"].fill = head_fill
    rows = [
        ("Faturamento (vendas)", format_brl(m.get("faturamento_cents")), "Vendas reconhecidas no período"),
        ("Receitas totais", format_brl(m.get("receitas_total_cents")), "Inclui outras receitas operacionais"),
        ("Custos variáveis", format_brl(m.get("custos_variaveis_cents")), "Inclui outras despesas variáveis e impostos"),
        ("Despesas fixas", format_brl(m.get("despesas_fixas_cents")), ""),
        ("Margem de contribuição", format_brl(m.get("margem_contribuicao_cents")), format_percent(m.get("margem_contribuicao_pct"))),
        ("Resultado operacional estimado", format_brl(m.get("resultado_cents")), format_percent(m.get("margem_resultado_pct"))),
        ("Ponto de equilíbrio", format_brl(m.get("ponto_equilibrio_cents")), "Estimado pelas premissas do período"),
        ("Ticket médio", format_brl(m.get("ticket_medio_cents")), f"{m.get('vendas_quantidade') or 0} venda(s)"),
        ("Caixa — saldo final", format_brl(analysis["cash"].get("closing_balance_cents")),
         "Desconhecido sem saldo inicial" if not analysis["cash"].get("opening_known") else "Saldo inicial + entradas - saídas"),
    ]
    for r in rows:
        ws.append(list(r))
    ws.append([])
    ws.append(["Limitações"])
    ws["A18"].font = Font(bold=True)
    for lim in m.get("limitations", []):
        ws.append([safe_cell(lim)])
    ws.append([])
    ws.append(["Resumo automático"])
    ws.append(["Seção", "Texto"])
    for section, lines in analysis["summary"].items():
        for line in lines:
            ws.append([section, safe_cell(line)])
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 70

    # Indicadores x período anterior
    if analysis.get("comparisons"):
        ws2 = wb.create_sheet("Comparação")
        ws2.append(["Indicador", "Período atual", "Período anterior", "Variação", "Variação %"])
        style_header(ws2, 5)
        for key, item in analysis["comparisons"].items():
            if "absolute_cents" in item:
                if key == "vendas_quantidade":
                    cur_s = str(item.get("current")) if item.get("current") is not None else "—"
                    prev_s = str(item.get("previous")) if item.get("previous") is not None else "—"
                    dif_s = (f"{item['absolute_cents']:+d}" if item.get("absolute_cents") is not None else "")
                else:
                    cur_s, prev_s = format_brl(item.get("current")), format_brl(item.get("previous"))
                    dif_s = format_brl(item.get("absolute_cents"), show_sign=True) if item.get("absolute_cents") is not None else ""
                ws2.append([item["label"], cur_s, prev_s, dif_s,
                            format_percent(item.get("pct")) if item.get("pct") is not None else "não se aplica"])
            else:
                ws2.append([item["label"], format_percent(item.get("current")), format_percent(item.get("previous")),
                            f"{item['difference_pp']} p.p." if item.get("difference_pp") is not None else "", ""])
        ws2.column_dimensions["A"].width = 32
        ws2.column_dimensions["B"].width = 18
        ws2.column_dimensions["C"].width = 18
        ws2.column_dimensions["D"].width = 18
        ws2.column_dimensions["E"].width = 16

    # Lançamentos
    ws3 = wb.create_sheet("Lançamentos")
    ws3.append(["Data", "Descrição", "Valor (R$)", "Tipo", "Categoria", "Situação", "Origem", "Referência"])
    style_header(ws3, 8)
    for e in analysis["entries_in_period"]:
        ws3.append([format_date_br(e.entry_date), safe_cell(e.description), e.amount_cents / 100,
                    ENTRY_TYPES.get(e.entry_type, e.entry_type), safe_cell(e.category),
                    STATUS_LABELS.get(e.status, e.status), e.origin, safe_cell(e.reference_id or "")])
        ws3.cell(row=ws3.max_row, column=3).number_format = 'R$ #,##0.00'
    for col, w in zip("ABCDEFGH", [12, 34, 14, 20, 20, 14, 10, 18]):
        ws3.column_dimensions[col].width = w

    # Diagnóstico
    ws4 = wb.create_sheet("Diagnóstico")
    ws4.append(["Regra", "Estado", "Título", "Explicação", "Evidências", "Estratégias", "Limitações"])
    style_header(ws4, 7)
    for f in analysis["findings"]:
        ws4.append([f["id"], f["orientation_label"], safe_cell(f["title"]), safe_cell(f["explanation"]),
                    safe_cell(" | ".join(f["evidence"])), ", ".join(f["strategies"]), safe_cell(f["limitations"])])
    for col, w in zip("ABCDEFG", [26, 26, 34, 70, 50, 40, 40]):
        ws4.column_dimensions[col].width = w

    # Metas
    ws5 = wb.create_sheet("Metas")
    ws5.append(["Meta", "Tipo", "Objetivo (R$)", "Atual (R$)", "Situação", "Progresso (%)", "Início", "Fim"])
    style_header(ws5, 8)
    for g in goals:
        ev = g["evaluation"]
        ws5.append([safe_cell(g["goal"].title), g["goal"].goal_type,
                    (ev.get("target_cents") or 0) / 100 if ev.get("target_cents") is not None else "—",
                    (ev.get("current_cents") or 0) / 100 if ev.get("current_cents") is not None else "—",
                    ev["situation_label"],
                    float(ev["progress_pct"]) if ev.get("progress_pct") is not None else "—",
                    format_date_br(g["goal"].start_date), format_date_br(g["goal"].end_date)])
    for col, w in zip("ABCDEFGH", [30, 24, 16, 16, 30, 14, 12, 12]):
        ws5.column_dimensions[col].width = w

    # Revisões
    ws6 = wb.create_sheet("Revisões")
    ws6.append(["Categoria", "Título", "Encontrado", "Onde", "Estado", "Impacto"])
    style_header(ws6, 6)
    for r in review_items:
        ws6.append([REVIEW_CATEGORIES.get(r["category"], r["category"]), safe_cell(r["title"]),
                    safe_cell(r["found"]), safe_cell(r["location"]), REVIEW_STATUS_LABELS.get(r["status"], r["status"]),
                    r["impact_level"]])
    for col, w in zip("ABCDEF", [28, 44, 60, 30, 24, 10]):
        ws6.column_dimensions[col].width = w

    # Plano
    ws7 = wb.create_sheet("Plano de ação")
    ws7.append(["Ação", "Estratégia", "Estado", "Prazo", "Custo previsto (R$)", "Indicador de sucesso", "Observação"])
    style_header(ws7, 7)
    for a in actions:
        ws7.append([safe_cell(a["title"]), a.get("strategy_id") or "", ACTION_STATUS_LABELS.get(a["status"], a["status"]),
                    format_date_br(a["due_date"]) if a.get("due_date") else "",
                    (a["cost_cents"] / 100) if a.get("cost_cents") is not None else "",
                    safe_cell(a.get("success_indicator") or ""), safe_cell(a.get("note") or "")])
    for col, w in zip("ABCDEFG", [40, 30, 18, 12, 18, 36, 40]):
        ws7.column_dimensions[col].width = w

    wb.save(str(dest))
    return dest


def export_summary_html(dest: str | Path, business_name: str, analysis: dict) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    m = analysis["metrics"]
    conf = analysis["confidence"]
    esc = escape
    rows = [
        ("Faturamento (vendas)", format_brl(m.get("faturamento_cents"))),
        ("Receitas totais", format_brl(m.get("receitas_total_cents"))),
        ("Custos variáveis", format_brl(m.get("custos_variaveis_cents"))),
        ("Despesas fixas", format_brl(m.get("despesas_fixas_cents"))),
        ("Margem de contribuição", f"{format_brl(m.get('margem_contribuicao_cents'))} ({format_percent(m.get('margem_contribuicao_pct'))})"),
        ("Resultado operacional estimado", f"{format_brl(m.get('resultado_cents'))} ({format_percent(m.get('margem_resultado_pct'))})"),
        ("Ponto de equilíbrio", format_brl(m.get("ponto_equilibrio_cents"))),
        ("Ticket médio", format_brl(m.get("ticket_medio_cents"))),
        ("Caixa — saldo final", format_brl(analysis["cash"].get("closing_balance_cents"))),
    ]
    ind_html = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in rows)
    sec_titles = {
        "situacao_geral": "Situação geral", "mudancas_relevantes": "Mudanças relevantes",
        "pontos_positivos": "Pontos positivos", "pontos_de_atencao": "Pontos de atenção",
        "metas": "Situação das metas", "proximas_acoes": "Próximas ações", "limitacoes": "Limitações dos dados",
    }
    summary_html = ""
    for key, lines in analysis["summary"].items():
        summary_html += f"<h2>{esc(sec_titles.get(key, key))}</h2>"
        for line in lines:
            summary_html += f"<p>{esc(line)}</p>"
    findings_html = ""
    for f in analysis["findings"]:
        ev = "".join(f"<li>{esc(x)}</li>" for x in f["evidence"])
        findings_html += (
            f"<div class='finding'><h3>{esc(f['title'])} <span class='badge'>{esc(f['orientation_label'])}</span></h3>"
            f"<p>{esc(f['explanation'])}</p><ul>{ev}</ul>"
            f"<p class='small'>Limitação: {esc(f['limitations'])}</p></div>"
        )
    html = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>JH Bridge — {esc(business_name)} — {esc(analysis['period_label'])}</title>
<style>
body{{font-family: Georgia, 'Segoe UI', serif; background:#F7F6F0; color:#252B28; margin:0;}}
.wrap{{max-width:860px; margin:0 auto; padding:48px 32px;}}
header{{border-bottom:2px solid #25483B; padding-bottom:18px; margin-bottom:28px;}}
.brand{{letter-spacing:.08em; color:#25483B; font-weight:700; text-transform:lowercase;}}
h1{{font-size:30px; margin:12px 0 4px; font-weight:500;}}
h2{{font-size:19px; color:#25483B; margin-top:32px; border-bottom:1px solid #d9d6c8; padding-bottom:6px;}}
.meta{{color:#73796F; font-size:13px;}}
table{{border-collapse:collapse; width:100%; margin-top:12px;}}
th{{text-align:left; font-weight:500; color:#73796F; padding:8px 0; border-bottom:1px solid #e3e0d2; width:45%;}}
td{{padding:8px 0; border-bottom:1px solid #e3e0d2; font-variant-numeric:tabular-nums;}}
.badge{{background:#e6ece6; color:#25483B; font-size:12px; padding:2px 8px; border-radius:10px; font-family:'Segoe UI',sans-serif;}}
.finding{{border-left:3px solid #25483B; padding:8px 16px; margin:16px 0;}}
.small{{color:#73796F; font-size:12px;}}
footer{{margin-top:40px; font-size:12px; color:#73796F; border-top:1px solid #d9d6c8; padding-top:14px;}}
</style></head>
<body><div class="wrap">
<header><div class="brand">bridge.</div>
<h1>Resumo empresarial</h1>
<div class="meta">{esc(business_name)} · Período: {esc(analysis['period_label'])} · Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')} ·
Confiabilidade dos indicadores: {esc(conf['label'])}</div></header>
<h2>Indicadores</h2><table>{ind_html}</table>
{summary_html}
<h2>Diagnóstico</h2>{findings_html}
<h2>Origem dos dados</h2>
<p>Calculado a partir dos lançamentos registrados e importados no JH Bridge. Ferramenta local de apoio à gestão.
Não substitui acompanhamento contábil. Resultados são estimativas baseadas nos dados disponíveis.</p>
<footer>JH Bridge {__version__} · Documento gerado localmente, sem envio para serviços externos.</footer>
</div></body></html>"""
    dest.write_text(html, encoding="utf-8")
    return dest


def export_summary_pdf(dest: str | Path, business_name: str, analysis: dict) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("t", parent=styles["Title"], fontName="Helvetica", fontSize=20,
                           textColor=colors.HexColor("#25483B"), alignment=0)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName="Helvetica", fontSize=12,
                        textColor=colors.HexColor("#25483B"), spaceBefore=12)
    body = ParagraphStyle("b", parent=styles["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13)
    small = ParagraphStyle("s", parent=body, fontSize=8, textColor=colors.HexColor("#73796F"))

    def esc(t):
        return escape(str(t)).encode("latin-1", "replace").decode("latin-1")

    doc = SimpleDocTemplate(str(dest), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=1.8 * cm, bottomMargin=1.8 * cm)
    story = [
        Paragraph("bridge.", title),
        Paragraph(esc(f"Resumo empresarial — {business_name} — {analysis['period_label']}"), body),
        Paragraph(esc(f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')} · Confiabilidade: {analysis['confidence']['label']}"), small),
        Spacer(1, 8),
    ]
    m = analysis["metrics"]
    data = [
        ["Indicador", "Valor"],
        ["Faturamento (vendas)", format_brl(m.get("faturamento_cents"))],
        ["Receitas totais", format_brl(m.get("receitas_total_cents"))],
        ["Custos variáveis", format_brl(m.get("custos_variaveis_cents"))],
        ["Despesas fixas", format_brl(m.get("despesas_fixas_cents"))],
        ["Margem de contribuição", f"{format_brl(m.get('margem_contribuicao_cents'))} ({format_percent(m.get('margem_contribuicao_pct'))})"],
        ["Resultado operacional estimado", f"{format_brl(m.get('resultado_cents'))} ({format_percent(m.get('margem_resultado_pct'))})"],
        ["Ponto de equilíbrio", format_brl(m.get("ponto_equilibrio_cents"))],
        ["Ticket médio", format_brl(m.get("ticket_medio_cents"))],
        ["Caixa — saldo final", format_brl(analysis["cash"].get("closing_balance_cents"))],
    ]
    tbl = Table(data, colWidths=[7 * cm, 9 * cm])
    tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#25483B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#F7F6F0"), colors.white]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#d9d6c8")),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(tbl)
    titles = {
        "situacao_geral": "Situação geral", "mudancas_relevantes": "Mudanças relevantes",
        "pontos_positivos": "Pontos positivos", "pontos_de_atencao": "Pontos de atenção",
        "metas": "Situação das metas", "proximas_acoes": "Próximas ações", "limitacoes": "Limitações dos dados",
    }
    for key, lines in analysis["summary"].items():
        story.append(Paragraph(esc(titles.get(key, key)), h2))
        for line in lines:
            story.append(Paragraph(esc(line), body))
    story.append(Spacer(1, 10))
    story.append(Paragraph(esc("Ferramenta local de apoio à gestão. Não substitui acompanhamento contábil. "
                               "Resultados estimados a partir dos dados disponíveis."), small))
    doc.build(story)
    return dest


def export_plan_csv(dest: str | Path, actions: list[dict]) -> Path:
    headers = ["Ação", "Estratégia", "Estado", "Prazo", "Custo previsto (R$)", "Indicador de sucesso",
               "Motivo", "Observação", "Resultado observado"]
    rows = []
    for a in actions:
        rows.append([
            a["title"], a.get("strategy_id") or "", ACTION_STATUS_LABELS.get(a["status"], a["status"]),
            format_date_br(a["due_date"]) if a.get("due_date") else "",
            f"{a['cost_cents']/100:.2f}".replace(".", ",") if a.get("cost_cents") is not None else "",
            a.get("success_indicator") or "", a.get("reason") or "", a.get("note") or "",
            a.get("observed_result") or "",
        ])
    return _write_csv(dest, headers, rows)


def export_reviews_csv(dest: str | Path, reviews: list[dict]) -> Path:
    headers = ["Categoria", "Título", "O que foi encontrado", "Onde", "Por que importa", "Causas possíveis",
               "Impacto", "O que verificar", "Impacto (nível)", "Estado", "Observação da revisão"]
    rows = []
    for r in reviews:
        rows.append([
            REVIEW_CATEGORIES.get(r["category"], r["category"]), r["title"], r["found"], r["location"],
            r["why"], r["possible_causes"], r["impact"], r["what_to_check"], r["impact_level"],
            REVIEW_STATUS_LABELS.get(r["status"], r["status"]), r.get("resolution_note") or "",
        ])
    return _write_csv(dest, headers, rows)


def export_scenarios_csv(dest: str | Path, result: dict) -> Path:
    headers = ["Cenário", "Crescimento hipotético (%)", "Faturamento (R$)", "Custos variáveis (R$)",
               "Despesas fixas (R$)", "Novos gastos (R$)", "Custos e despesas totais (R$)",
               "Resultado estimado (R$)", "Diferença vs atual (R$)", "Ponto de equilíbrio (R$)",
               "Progresso da meta (%)"]
    rows = []
    for key in result["order"]:
        s = result["scenarios"][key]
        rows.append([
            s["label"], f"{s['growth_pct']}", f"{s['revenue_cents']/100:.2f}".replace(".", ","),
            f"{s['variable_costs_cents']/100:.2f}".replace(".", ","),
            f"{s['fixed_costs_cents']/100:.2f}".replace(".", ","),
            f"{s['new_costs_cents']/100:.2f}".replace(".", ","),
            f"{s['total_costs_cents']/100:.2f}".replace(".", ","),
            f"{s['result_cents']/100:.2f}".replace(".", ","),
            f"{s['result_vs_current_cents']/100:.2f}".replace(".", ","),
            f"{s['breakeven_cents']/100:.2f}".replace(".", ",") if s.get("breakeven_cents") is not None else "",
            f"{s['goal_progress_pct']}" if s.get("goal_progress_pct") is not None else "",
        ])
    return _write_csv(dest, headers, rows)
