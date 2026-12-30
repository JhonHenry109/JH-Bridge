"""Meu negócio: página inicial editorial com narrativa, indicadores e próximos passos."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.core.constants import ORIENTATION_STATES
from app.core.money import format_brl, format_date_br, format_percent
from app.engines.recommendations import get_strategy, strategy_blockers
from app.ui import theme
from app.ui.illustration import BridgeLandscape
from app.ui.dialogs import StrategyDetailDialog
from app.ui.widgets import (
    AnimatedBar, DistributionBar, Expandable, InfoNote, MetricBlock, MonthlyChart, PageHeader,
    Pill, ScrollPage, SectionTitle, btn, hline, label,
)


def _finding_pill_kind(f: dict) -> str:
    return {"risco": "bad", "investigar": "warn", "teste": "info", "oportunidade": "good",
            "manter": "good", "dados_insuficientes": "neutral"}.get(f.get("orientation", ""), "info")


def _conf_pill(conf: dict) -> tuple[str, str]:
    return {"alta": ("good", "Confiabilidade alta"), "media": ("warn", "Confiabilidade média"),
            "baixa": ("bad", "Confiabilidade baixa"), "sem_dados": ("neutral", "Sem dados")}.get(
        conf["level"], ("neutral", "Confiabilidade"))


def _bullets(lines: list[str]) -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(5)
    for line in lines:
        row = QHBoxLayout()
        row.setSpacing(8)
        dot = QLabel("—")
        dot.setStyleSheet(f"color:{theme.GREEN2}; font-size:12px;")
        dot.setFixedWidth(14)
        dot.setAlignment(Qt.AlignTop)
        row.addWidget(dot)
        row.addWidget(label(line, "Body"), 1)
        lay.addLayout(row)
    return w


class BusinessPage(ScrollPage):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window

    def refresh(self):
        self.clear()
        w = self.window
        biz = w.business
        if biz is None:
            return
        a = w.service.analyze(biz.id, w.year, w.month)
        m = a["metrics"]
        cash = a["cash"]
        v = self.v

        hero = QFrame()
        hero.setObjectName("Hero")
        layout = QHBoxLayout(hero)
        layout.setContentsMargins(28, 0, 0, 0)
        layout.setSpacing(0)
        story = QVBoxLayout()
        story.setContentsMargins(0, 22, 0, 22)
        story.setSpacing(9)
        tag = f"RESUMO   /   {w.period_label().upper()}"
        if biz.is_demo:
            tag += "    ·    DEMONSTRAÇÃO"
        story.addWidget(label(tag, "HeroCaption"))
        title, lead = self._statement(biz, a)
        story.addWidget(label(title, "HeroTitle"))
        story.addWidget(label(lead, "HeroLead"))
        layout.addLayout(story, 7)
        layout.addWidget(BridgeLandscape(), 4)
        v.addWidget(hero)

        state_row = QHBoxLayout()
        state_row.setSpacing(10)
        kind, conf_text = _conf_pill(a["confidence"])
        conf_pill = Pill(conf_text, kind)
        conf_pill.setToolTip("\n".join(a["confidence"]["reasons"]))
        state_row.addWidget(conf_pill)
        if a["period_partial"]:
            state_row.addWidget(Pill("Mês em andamento", "info"))
        if biz.is_demo:
            state_row.addWidget(label("Empresa fictícia", "Muted", wrap=False))
        state_row.addStretch(1)
        import_btn = btn("Importar documentos", "Ghost")
        import_btn.clicked.connect(lambda: w.navigate("Documentos"))
        entry_btn = btn("＋ Novo lançamento", "Primary")
        entry_btn.clicked.connect(lambda: w.open_new_entry())
        state_row.addWidget(import_btn)
        state_row.addWidget(entry_btn)
        v.addLayout(state_row)

        strip = QFrame()
        strip.setObjectName("Metrics")
        row = QHBoxLayout(strip)
        row.setContentsMargins(20, 16, 16, 16)
        row.setSpacing(14)
        for i, block in enumerate(self._metric_blocks(a)):
            if i:
                rule = QFrame()
                rule.setStyleSheet(f"background:{theme.BORDER_SOFT}; border:none;")
                rule.setFixedWidth(1)
                row.addWidget(rule)
            block.title_label.setMinimumHeight(17)
            row.addWidget(block, 1)
        v.addWidget(strip)

        if m["has_data"]:
            # ------------------------------------------------------------------ gráficos
            chart_box = QFrame()
            chart_box.setObjectName("Metrics")
            chart_row = QHBoxLayout(chart_box)
            chart_row.setContentsMargins(22, 6, 22, 18)
            chart_row.setSpacing(28)
            # evolução
            left = QVBoxLayout()
            left.setSpacing(6)
            left.addWidget(SectionTitle("Evolução em seis meses", "Faturamento e resultado (R$)"))
            evo = w.service.monthly_evolution(biz.id, 6, w.year, w.month)
            left.addWidget(MonthlyChart(evo, 162))
            left.addWidget(label(
                "A barra clara mostra o faturamento. O resultado estimado aparece em verde ou abaixo da linha em vermelho. "
                "Meses sem registros aparecem como traço. Valores estimados a partir dos lançamentos.", "Small"))
            chart_row.addLayout(left, 3)

            # distribuição do faturamento
            right = QVBoxLayout()
            right.setSpacing(6)
            right.addWidget(SectionTitle("Destino das receitas", "Distribuição estimada"))
            right.addWidget(self._distribution_block(a))
            right.addStretch(1)
            chart_row.addLayout(right, 2)
            v.addWidget(chart_box)

        # O que aconteceu
        v.addWidget(SectionTitle("O que aconteceu", "Leitura do período"))
        v.addWidget(label(a["summary"]["situacao_geral"][0], "BigStatement"))
        if a["summary"]["mudancas_relevantes"]:
            v.addWidget(_bullets(a["summary"]["mudancas_relevantes"]))


        # ------------------------------------------------------------------ O que isso significa
        v.addWidget(SectionTitle("O que isso significa", "Em linguagem simples"))
        meaning = self._meaning_lines(a)
        if meaning:
            v.addWidget(_bullets(meaning))

        # ------------------------------------------------------------------ O que merece sua atenção
        v.addWidget(SectionTitle("O que merece sua atenção", "Diagnóstico explicável"))
        findings = [f for f in a["findings"]]
        if not findings:
            v.addWidget(label("Nada chamou atenção nas regras aplicadas.", "Body"))
        for f in findings:
            v.addWidget(self._finding_block(f))

        # ------------------------------------------------------------------ O que você pode fazer
        v.addWidget(SectionTitle("O que você pode fazer", "Próxima ação recomendada"))
        rec = w.service.recommendations(biz.id, w.year, w.month)
        rdata = rec["recommendations"]
        if rdata["conclusion"]:
            v.addWidget(label(rdata["conclusion"], "Body"))
        if rdata["maintain_only"] or not rdata["recommendations"]:
            if rdata["no_viable"]:
                v.addWidget(InfoNote(
                    "Suas restrições bloquearam as estratégias relacionadas a este diagnóstico. "
                    "Você pode rever as restrições na aba Meu plano ou trazer mais dados.", "warn", "Nenhuma estratégia compatível"))
            elif rdata["maintain_only"]:
                v.addWidget(InfoNote(
                    "Manter o que está funcionando também é uma decisão. Continue registrando para acompanhar mudanças.",
                    "info", "Manter estratégia atual"))
        shown = 0
        for item in rdata["recommendations"][:3]:
            v.addWidget(self._recommendation_row(item))
            shown += 1
        if shown:
            row = QHBoxLayout()
            go = btn("Abrir Meu plano", "Ghost")
            go.clicked.connect(lambda: w.navigate("Meu plano"))
            row.addWidget(go)
            row.addStretch(1)
            v.addLayout(row)

        # Como chegamos
        v.addWidget(hline())
        exp = Expandable("Como chegamos a essa conclusão")
        for txt in self._method_lines(a, biz):
            exp.add_widget(label(txt, "Small"))
        sources = self._source_lines(biz.id, a)
        if sources:
            exp.add_widget(label("Fontes dos dados:", "SubTitle", wrap=False))
            for s in sources:
                exp.add_widget(label(s, "Small"))
        v.addWidget(exp)

        # ------------------------------------------------------------------ o que ainda falta saber
        missing = self._missing_info(a)
        if missing:
            v.addWidget(SectionTitle("O que ainda falta saber", "Para deixar a análise mais completa"))
            v.addWidget(_bullets(missing))
            row = QHBoxLayout()
            if not cash.get("opening_known"):
                b = btn("Informar saldo inicial", "Ghost")
                b.clicked.connect(lambda: w.open_new_entry(preset_type="saldo_inicial"))
                row.addWidget(b)
            if not a["goal_evals"]:
                b2 = btn("Criar uma meta", "Ghost")
                b2.clicked.connect(lambda: w.navigate("Metas"))
                row.addWidget(b2)
            row.addStretch(1)
            if row.count() > 1:
                v.addLayout(row)
        v.addStretch(1)

    # ------------------------------------------------------------------ textos
    def _statement(self, biz, a) -> tuple[str, str]:
        m = a["metrics"]
        comp = a["comparisons"]
        if not m["has_data"]:
            return ("Vamos entender seu mês.",
                    f"Ainda não há registros em {a['period_label']}. Importe um extrato ou registre o primeiro lançamento "
                    "para ver seus números aqui.")
        fat = m["faturamento_cents"] or 0
        res = m["resultado_cents"] or 0
        if comp:
            vf = comp["faturamento_cents"]["absolute_cents"] or 0
            vr = comp["resultado_cents"]["absolute_cents"]
            if vf > 0 and vr is not None and vr < 0:
                return ("Você vendeu mais, mas sobrou menos.",
                        f"Em {a['period_label']}, o faturamento cresceu enquanto o resultado caiu. "
                        "O diagnóstico abaixo mostra onde vale investigar primeiro.")
            if vf > 0 and vr is not None and vr >= 0:
                return ("Seu negócio vendeu mais neste período.",
                        f"O faturamento cresceu e o resultado operacional estimado foi de {format_brl(res)} em {a['period_label']}.")
            if vf < 0 and res >= 0:
                return ("As vendas caíram, mas o negócio fechou no positivo.",
                        f"O resultado operacional estimado foi de {format_brl(res)} em {a['period_label']}. "
                        "Ainda assim, vale entender a queda nas vendas.")
        if res < 0:
            return ("Os gastos passaram das receitas.",
                    f"Em {a['period_label']}, o resultado operacional estimado foi negativo em {format_brl(abs(res))}. "
                    "Veja abaixo o que merece atenção e o que você pode fazer.")
        return (f"Seu negócio fechou {a['period_label']} com resultado positivo.",
                f"Faturamento de {format_brl(fat)} e resultado operacional estimado de {format_brl(res)}. "
                "Veja o que isso significa e o que acompanhar em seguida.")

    def _metric_blocks(self, a: dict) -> list[MetricBlock]:
        m = a["metrics"]
        c = a["cash"]
        blocks = [
            MetricBlock("Faturamento", format_brl(m.get("faturamento_cents")),
                        f"Vendas registradas · {m.get('vendas_quantidade') or 0}" if m["has_data"] else "Sem registros no período"),
            MetricBlock("Gastos totais", format_brl(m.get("despesas_total_cents")),
                        f"Variáveis {format_brl(m.get('custos_variaveis_cents'))} · Fixas {format_brl(m.get('despesas_fixas_cents'))}"
                        if m["has_data"] else "Sem registros no período"),
            MetricBlock("Resultado estimado", format_brl(m.get("resultado_cents")),
                        f"Margem de {format_percent(m.get('margem_resultado_pct'))}" if m.get("margem_resultado_pct") is not None else "Estimativa simplificada",
                        negative=bool(m.get("resultado_cents") is not None and m["resultado_cents"] < 0)),
        ]
        if c.get("opening_known"):
            closing = c.get("closing_balance_cents")
            blocks.append(MetricBlock("Caixa disponível", format_brl(closing),
                                      f"Movimento do mês: {format_brl(c['net_cents'], show_sign=True)}",
                                      negative=bool(closing is not None and closing < 0)))
        else:
            blocks.append(MetricBlock("Caixa disponível", "Não informado",
                                      f"Movimento do mês: {format_brl(c['net_cents'], show_sign=True)} · informe o saldo inicial"))
        evals = a["goal_evals"]
        if evals:
            ev = evals[0]["evaluation"]
            if ev.get("progress_pct") is not None:
                note = f"{format_percent(ev['progress_pct'])} de {format_brl(ev.get('target_cents'))}"
            elif ev.get("required_pct") is not None:
                note = f"Base de {format_brl(ev.get('reference_cents'))} · +{format_percent(ev['required_pct'])}"
            else:
                note = ev["situation_label"]
            blocks.append(MetricBlock("Meta principal", format_brl(ev.get("target_cents")), note))
        else:
            blocks.append(MetricBlock("Meta principal", "—", "Nenhuma meta cadastrada"))
        return blocks

    def _meaning_lines(self, a: dict) -> list[str]:
        m = a["metrics"]
        if not m["has_data"]:
            return []
        lines = list(a["summary"]["pontos_positivos"])
        if m.get("margem_contribuicao_cents") is not None and m.get("custos_variaveis_cents") is not None:
            lines.append(
                f"Depois dos gastos diretamente ligados às vendas, sobraram {format_brl(m['margem_contribuicao_cents'])} "
                f"({format_percent(m.get('margem_contribuicao_pct'))} das receitas) para pagar as despesas fixas de "
                f"{format_brl(m['despesas_fixas_cents'])}.")
        if m.get("ponto_equilibrio_cents") is not None:
            lines.append(
                f"Ponto de equilíbrio estimado: {format_brl(m['ponto_equilibrio_cents'])} em vendas por mês. "
                "Abaixo disso, nas mesmas proporções, o mês fecha no negativo.")
        c = a["cash"]
        if c.get("opening_known"):
            lines.append(
                f"Caixa: saldo inicial {format_brl(c.get('opening_balance_cents'))} + entradas efetivas "
                f"{format_brl(c['inflows_cents'])} − saídas efetivas {format_brl(c['outflows_cents'])} = "
                f"saldo final {format_brl(c.get('closing_balance_cents'))}.")
        else:
            lines.append(
                f"Caixa: o movimento do mês foi {format_brl(c['net_cents'], show_sign=True)}, mas o saldo inicial "
                "não foi informado, então o saldo disponível é desconhecido.")
        if a["period_partial"]:
            lines.append("O mês selecionado ainda está em andamento: compare com cuidado com meses completos.")
        return lines

    def _finding_block(self, f: dict) -> QWidget:
        box = QFrame()
        box.setObjectName("Block")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 12, 16, 10)
        lay.setSpacing(5)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(Pill(f["orientation_label"], _finding_pill_kind(f)))
        head.addWidget(label(f["name"], "Small", wrap=False))
        head.addStretch(1)
        lay.addLayout(head)
        t = label(f["title"], "BigStatement")
        lay.addWidget(t)
        lay.addWidget(label(f["explanation"], "Body"))
        exp = Expandable("Ver evidências, causas possíveis e limitações")
        exp.add_widget(label("Evidências: " + " · ".join(f["evidence"]), "Small"))
        exp.add_widget(label("Causas possíveis: " + f["possible_causes"], "Small"))
        strat_names = []
        for sid in f.get("strategies", []):
            s = get_strategy(sid)
            if s:
                strat_names.append(s["name"])
        if strat_names:
            exp.add_widget(label("Estratégias relacionadas: " + ", ".join(strat_names), "Small"))
        exp.add_widget(label("Limitações: " + f["limitations"], "Small"))
        exp.add_widget(label(f"Referência conceitual: {f['reference']} · Regra {f['id']} v{f['version']}", "Small"))
        exp.add_widget(label(f"Condição da regra: {f['conditions']} · Dados necessários: {f['data_needed']}", "Small"))
        lay.addWidget(exp)
        return box

    def _recommendation_row(self, item: dict) -> QWidget:
        s = item["strategy"]
        w = self.window
        box = QFrame()
        box.setObjectName("Block")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(5)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(Pill(item["orientation_label"], _finding_pill_kind({"orientation": item["orientation"]})))
        head.addStretch(1)
        lay.addLayout(head)
        lay.addWidget(label(s["name"], "SectionTitle"))
        lay.addWidget(label(f"Por quê: {item['reason']}. {s['objective']}", "Body"))
        lay.addWidget(label(f"Possíveis gastos: {s.get('possible_costs', '—')} · Indicador: {s.get('indicator', '—')}", "Small"))
        row = QHBoxLayout()
        add = btn("Adicionar ao plano", "Primary")
        add.clicked.connect(lambda _, strat=s: self._add_to_plan(strat))
        view = btn("Ver estratégia", "Ghost")
        view.clicked.connect(lambda _, strat=s: self._view_strategy(strat))
        row.addWidget(add)
        row.addWidget(view)
        row.addStretch(1)
        lay.addLayout(row)
        return box

    def _add_to_plan(self, strategy: dict):
        w = self.window
        res = w.service.add_action(w.business.id, {
            "strategy_id": strategy["id"], "title": strategy["name"],
            "explanation": strategy.get("objective", "") + (" " + strategy.get("test_guidance", "")).strip(),
            "reason": "Sugerida pelo diagnóstico do período " + w.period_label(),
            "success_indicator": strategy.get("indicator", ""),
            "status": "nao_iniciada",
        })
        if res["ok"]:
            w.show_toast("Ação adicionada ao seu plano. Um passo de cada vez.")
            w.invalidate_pages()
        else:
            w.show_toast(" ".join(res["errors"]))

    def _view_strategy(self, strategy: dict):
        dlg = StrategyDetailDialog(strategy, self)
        dlg.exec()
        if dlg.action_choice == "add":
            self._add_to_plan(strategy)
        elif dlg.action_choice == "simulate":
            self.window.navigate("Cenários", subtab=self._simulator_for(strategy) or 0)

    def _simulator_for(self, strategy: dict) -> int | None:
        sid = strategy["id"]
        if sid == "avaliacao_automacao":
            return 4
        if sid in {"divulgacao_local", "indicacoes", "fidelizacao"}:
            return 2
        if sid in {"combos_produtos", "horarios_ociosos", "avaliar_canais_entrega"}:
            return 3
        return None

    def _distribution_block(self, a: dict) -> QWidget:
        m = a["metrics"]
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        if not m["has_data"] or not m.get("receitas_total_cents"):
            lay.addWidget(InfoNote("Sem receitas registradas no período para mostrar a distribuição.", "info"))
            return box
        total = m["receitas_total_cents"]
        var = m.get("custos_variaveis_cents") or 0
        fix = m.get("despesas_fixas_cents") or 0
        res = m.get("resultado_cents") or 0
        segs = [
            {"label": f"Variáveis {format_percent(100*var/total)}", "share": 100 * var / total, "kind": "variable"},
            {"label": f"Fixas {format_percent(100*fix/total)}", "share": 100 * fix / total, "kind": "fixed"},
        ]
        if res >= 0:
            segs.append({"label": f"Resultado {format_percent(100*res/total)}", "share": 100 * res / total, "kind": "result"})
        else:
            segs = [
                {"label": f"Variáveis {format_percent(100*var/total)}", "share": 100 * var / total, "kind": "variable"},
                {"label": f"Fixas {format_percent(100*fix/total)}", "share": 100 * fix / total, "kind": "fixed"},
            ]
        lay.addWidget(DistributionBar(segs, 30))
        legend = QVBoxLayout()
        legend.setSpacing(4)
        for name, val, color in [("Custos variáveis", var, "#8FA893"), ("Despesas fixas", fix, theme.FOREST),
                                 ("Resultado estimado", res, theme.GOLD_DOT)]:
            row = QHBoxLayout()
            sw = QLabel("■")
            sw.setStyleSheet(f"color:{color}; font-size:12px;")
            row.addWidget(sw)
            row.addWidget(label(name, "Small", wrap=False))
            row.addStretch(1)
            row.addWidget(label(format_brl(val), "Body", wrap=False))
            legend.addLayout(row)
        lay.addLayout(legend)
        if res < 0:
            lay.addWidget(label(
                f"Os gastos passaram das receitas em {format_brl(abs(res))}. O resultado negativo não cabe na barra.", "Small"))
        lay.addWidget(label("Percentuais sobre as receitas totais do período. Estimativa simplificada.", "Small"))
        return box

    def _method_lines(self, a: dict, biz) -> list[str]:
        m = a["metrics"]
        lines = []
        if m["has_data"]:
            ev = m["evidence"]
            lines += [
                f"Faturamento = soma de {len(ev['vendas'])} venda(s) reconhecida(s) = {format_brl(m.get('faturamento_cents'))}. "
                f"Outras receitas: {format_brl(m.get('outras_receitas_cents'))}.",
                f"Custos variáveis = custos variáveis + outras despesas + impostos reconhecidos = {format_brl(m.get('custos_variaveis_cents'))}.",
                f"Despesas fixas = {format_brl(m.get('despesas_fixas_cents'))} em {len(ev['despesas_fixas'])} lançamento(s).",
                f"Margem de contribuição = receitas − custos variáveis = {format_brl(m.get('margem_contribuicao_cents'))} "
                f"({format_percent(m.get('margem_contribuicao_pct'))} das receitas).",
                f"Resultado operacional simplificado = receitas − custos variáveis − despesas fixas = {format_brl(m.get('resultado_cents'))} "
                f"({format_percent(m.get('margem_resultado_pct'))} das receitas).",
            ]
            if m.get("ponto_equilibrio_cents") is not None:
                lines.append(
                    f"Ponto de equilíbrio = despesas fixas ÷ margem de contribuição (decimal) = {format_brl(m.get('ponto_equilibrio_cents'))}.")
            else:
                lines.append("Ponto de equilíbrio não calculado: margem de contribuição não é positiva ou faltam dados.")
            if m.get("ticket_medio_cents") is not None:
                lines.append(
                    f"Ticket médio = faturamento ÷ {m.get('vendas_quantidade')} transação(ões) de venda = {format_brl(m.get('ticket_medio_cents'))}.")
        else:
            lines.append("Nenhum lançamento reconhecido no período: os indicadores não foram calculados (não viram zero).")
        c = a["cash"]
        if c.get("opening_known"):
            lines.append(
                f"Caixa = saldo inicial ({format_brl(c.get('opening_balance_cents'))}) + entradas efetivas ({format_brl(c['inflows_cents'])}) "
                f"− saídas efetivas ({format_brl(c['outflows_cents'])}) = {format_brl(c.get('closing_balance_cents'))}.")
        else:
            lines.append("Caixa: sem saldo inicial informado, o saldo final não é calculado; é mostrado apenas o movimento líquido.")
        lines.append("Confiabilidade: " + a["confidence"]["label"] + " — " + " ".join(a["confidence"]["reasons"]))
        for lim in m.get("limitations", []):
            lines.append("Limitação: " + lim)
        return lines

    def _source_lines(self, business_id: int, a: dict) -> list[str]:
        docs = self.window.service.list_documents(business_id)
        out = []
        cnt: dict[int, int] = {}
        for e in a["entries_in_period"]:
            if e.document_id:
                cnt[e.document_id] = cnt.get(e.document_id, 0) + 1
        by_id = {d["id"]: d for d in docs}
        for doc_id, n in sorted(cnt.items()):
            d = by_id.get(doc_id)
            if d:
                out.append(f"• {d['filename']} — {n} lançamento(s) do período (documento #{d['id']}, SHA-256 {d['sha256'][:10]}…, importado em {d['imported_at'][:10]}).")
        manual = sum(1 for e in a["entries_in_period"] if e.origin == "manual")
        if manual:
            out.append(f"• {manual} lançamento(s) registrado(s) manualmente neste computador.")
        return out

    def _missing_info(self, a: dict) -> list[str]:
        m = a["metrics"]
        c = a["cash"]
        out = []
        if not m["has_data"]:
            out.append("Registros de vendas e despesas do período (importar ou lançar manualmente).")
        if not c.get("opening_known"):
            out.append("Saldo inicial de caixa (tipo “Saldo inicial” em Meu dinheiro).")
        if m["has_data"] and (m.get("custos_variaveis_cents") or 0) == 0:
            out.append("Custos variáveis do período (mercadorias, insumos).")
        if m["has_data"] and (m.get("despesas_fixas_cents") or 0) == 0:
            out.append("Despesas fixas do período (aluguel, internet, equipe).")
        if not a["goal_evals"]:
            out.append("Uma meta principal (aba Metas) para medir o caminho.")
        if not a["prev_has_data"]:
            out.append(f"Registros do período anterior ({a['prev_period_label']}) para comparar.")
        high_open = a["open_high_impact"]
        if high_open:
            out.append(f"Revisar {high_open} inconsistência(s) de alto impacto na central de Revisões.")
        return out[:5]
