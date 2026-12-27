"""Fachada de aplicação usada pela interface. A UI não calcula indicadores: só chama aqui."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from app.core import paths
from app.core.constants import (
    ACTION_STATUS_LABELS, ENTRY_TYPES, GOAL_STATUS_LABELS, GOAL_TYPES, RESTRICTION_CODES,
    STATUS_OPTIONS, DEFAULT_STATUS,
)
from app.core.db import Database, now_iso
from app.core.money import add_months, format_brl, iso, month_range, parse_date
from app.engines import analysis as analysis_engine
from app.engines import cashflow as cash_engine
from app.engines import finance as finance_engine
from app.engines import recommendations as rec_engine
from app.engines import scenarios as scen_engine
from app.engines.validation import validate_entry_fields
from app.models.entities import Business, Entry, Goal
from app.repositories.repo import (
    ActionRepo, BusinessRepo, DocumentRepo, EntryRepo, GoalRepo, ImportRepo, MiscRepo,
    RestrictionRepo, ReviewRepo, StagingRepo,
)
from app.services.import_service import ImportService
from app.services.validation_service import ValidationService


class AppService:
    def __init__(self, db: Database):
        self.db = db
        self.businesses = BusinessRepo(db)
        self.entries = EntryRepo(db)
        self.docs = DocumentRepo(db)
        self.reviews = ReviewRepo(db)
        self.imports = ImportRepo(db)
        self.staging = StagingRepo(db)
        self.goals = GoalRepo(db)
        self.restrictions = RestrictionRepo(db)
        self.actions = ActionRepo(db)
        self.misc = MiscRepo(db)
        self.import_service = ImportService(db)
        self.validation = ValidationService(db)

    # ------------------------------------------------------------------ negócio
    def create_business(self, data: dict) -> Business:
        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("Informe o nome do negócio.")
        if len(name) > 120:
            raise ValueError("O nome do negócio é muito longo (máximo 120 caracteres).")
        b = Business(
            name=name,
            business_what=(data.get("business_what") or "").strip(),
            time_in_business=(data.get("time_in_business") or "").strip(),
            team=(data.get("team") or "").strip(),
            how_records=(data.get("how_records") or "").strip(),
            main_concern=(data.get("main_concern") or "").strip(),
            main_goal=(data.get("main_goal") or "").strip(),
            onboarding_mode=(data.get("onboarding_mode") or "").strip(),
            is_demo=bool(data.get("is_demo", False)),
        )
        b.id = self.businesses.create(b)
        self.misc.audit(b.id, "business", b.id, "criado", name)
        return self.businesses.get(b.id)  # type: ignore[return-value]

    def update_business(self, b: Business) -> None:
        if not (b.name or "").strip():
            raise ValueError("Informe o nome do negócio.")
        self.businesses.update(b)
        self.misc.audit(b.id, "business", b.id, "atualizado", b.name)

    def delete_business(self, business_id: int) -> None:
        self.businesses.delete(business_id)

    def list_businesses(self) -> list[Business]:
        return self.businesses.list()

    # ------------------------------------------------------------------ lançamentos
    def add_entry(self, business_id: int, data: dict) -> dict:
        etype = data.get("entry_type", "")
        payload = {**data, "status": data.get("status") or DEFAULT_STATUS.get(etype, "realizado")}
        errors = validate_entry_fields(payload)
        if errors:
            return {"ok": False, "errors": errors}
        d = data.get("entry_date")
        if isinstance(d, date):
            d = d.isoformat()
        else:
            parsed, _ = parse_date(d)
            d = parsed.isoformat() if parsed else None
        status = payload["status"]
        due = data.get("due_date") or None
        settled = data.get("settled_date") or None
        for key in ("due_date", "settled_date"):
            val = data.get(key)
            if val:
                pd, _ = parse_date(val if isinstance(val, str) else val.isoformat())
                if pd is None:
                    return {"ok": False, "errors": ["Data de vencimento ou de baixa inválida."]}
                if key == "due_date":
                    due = pd.isoformat()
                else:
                    settled = pd.isoformat()
        if status in {"recebido", "pago"} and not settled:
            settled = d
        e = Entry(
            business_id=business_id, entry_date=d, description=(data.get("description") or "").strip(),
            amount_cents=int(data["amount_cents"]), entry_type=etype,
            category=(data.get("category") or "").strip(), status=status, due_date=due,
            settled_date=settled, origin="manual", reference_id=(data.get("reference_id") or "").strip() or None,
            confidence=data.get("confidence", "confirmado"), notes=(data.get("notes") or "").strip(),
        )
        e.id = self.entries.create(e)
        if e.category:
            self.misc.add_category(business_id, e.category, etype)
        self.misc.audit(business_id, "entry", e.id, "criado", f"{etype} {format_brl(e.amount_cents)} {e.entry_date}")
        self.db.commit()
        return {"ok": True, "id": e.id, "errors": []}

    def update_entry(self, business_id: int, entry_id: int, data: dict) -> dict:
        current = self.entries.get(business_id, entry_id)
        if not current:
            return {"ok": False, "errors": ["Lançamento não encontrado."]}
        merged = {
            "entry_date": data.get("entry_date", current.entry_date),
            "amount_cents": data.get("amount_cents", current.amount_cents),
            "entry_type": data.get("entry_type", current.entry_type),
            "status": data.get("status") or current.status,
            "description": data.get("description", current.description),
        }
        merged["status"] = merged["status"] or DEFAULT_STATUS.get(merged["entry_type"], "realizado")
        errors = validate_entry_fields(merged)
        if errors:
            return {"ok": False, "errors": errors}
        parsed, _ = parse_date(str(merged["entry_date"]))
        if parsed is None:
            return {"ok": False, "errors": ["Data inválida."]}
        current.entry_date = parsed.isoformat()
        current.amount_cents = int(merged["amount_cents"])
        current.entry_type = merged["entry_type"]
        current.status = merged["status"]
        current.description = (merged["description"] or "").strip()
        if "category" in data:
            current.category = (data["category"] or "").strip()
        if "notes" in data:
            current.notes = (data["notes"] or "").strip()
        if "reference_id" in data:
            current.reference_id = (data["reference_id"] or "").strip() or None
        for key in ("due_date", "settled_date"):
            if key in data:
                val = data.get(key)
                if val:
                    pd, _ = parse_date(str(val))
                    if pd is None:
                        return {"ok": False, "errors": ["Data inválida."]}
                    setattr(current, key, pd.isoformat())
                else:
                    setattr(current, key, None)
        if current.status in {"recebido", "pago"} and not current.settled_date:
            current.settled_date = current.entry_date
        self.entries.update(current)
        if current.category:
            self.misc.add_category(business_id, current.category, current.entry_type)
        self.misc.audit(business_id, "entry", current.id, "editado",
                        f"{current.entry_type} {format_brl(current.amount_cents)} {current.entry_date}")
        return {"ok": True, "errors": []}

    def delete_entry(self, business_id: int, entry_id: int) -> None:
        e = self.entries.get(business_id, entry_id)
        self.entries.soft_delete(business_id, entry_id)
        if e:
            self.misc.audit(business_id, "entry", entry_id, "excluido",
                            f"{e.entry_type} {format_brl(e.amount_cents)} {e.entry_date}")
        self.db.commit()

    def list_entries(self, business_id: int, **filters) -> list[Entry]:
        return self.entries.list(business_id, **filters)

    def entry_summary(self, entries: list[Entry]) -> dict:
        """Totais para o rodapé da lista (não substituem os indicadores)."""
        result = {"count": len(entries), "inflow_cents": 0, "outflow_cents": 0, "by_type": {}}
        for e in entries:
            result["by_type"][e.entry_type] = result["by_type"].get(e.entry_type, 0) + int(e.amount_cents)
            if e.entry_type in {"venda", "receita", "entrada_caixa", "aporte", "emprestimo"}:
                result["inflow_cents"] += int(e.amount_cents)
            else:
                result["outflow_cents"] += int(e.amount_cents)
        return result

    def list_categories(self, business_id: int, kind: str | None = None) -> list[str]:
        cats = self.misc.list_categories(business_id, kind)
        # inclui categorias já usadas em lançamentos
        used = {e.category for e in self.entries.list(business_id) if e.category}
        return sorted(set(cats) | used, key=str.lower)

    # ------------------------------------------------------------------ períodos
    def available_months(self, business_id: int) -> list[tuple[int, int]]:
        rows = self.db.query(
            "SELECT DISTINCT substr(entry_date,1,7) AS ym FROM financial_entries "
            "WHERE business_id=? AND deleted_at IS NULL AND entry_date IS NOT NULL ORDER BY ym DESC",
            (business_id,),
        )
        out = []
        for r in rows:
            try:
                y, m = r["ym"].split("-")
                out.append((int(y), int(m)))
            except Exception:
                continue
        today = date.today()
        if (today.year, today.month) not in out:
            out.insert(0, (today.year, today.month))
        return out

    def latest_data_month(self, business_id: int) -> tuple[int, int]:
        months = self.available_months(business_id)
        for y, m in months:
            entries = self.entries.list(business_id, start=month_range(y, m)[0].isoformat(),
                                        end=(month_range(y, m)[1] - timedelta(days=1)).isoformat())
            if entries:
                return y, m
        return months[0]

    def previous_month(self, year: int, month: int) -> tuple[int, int]:
        d = add_months(date(year, month, 1), -1)
        return d.year, d.month

    # ------------------------------------------------------------------ análise
    def evaluate_goals(self, business_id: int, entries: list[Entry] | None = None,
                       today: date | None = None) -> list[dict]:
        entries = entries if entries is not None else self.entries.list(business_id)
        today = today or date.today()
        out = []
        for g in self.goals.list(business_id):
            try:
                start = date.fromisoformat(g.start_date)
                end = date.fromisoformat(g.end_date)
            except ValueError:
                continue
            period = finance_engine.compute_metrics(entries, start, end)
            # período de referência: mês anterior para metas mensais; senão mesma duração
            last_day = (add_months(date(end.year, end.month, 1), 1) - timedelta(days=1))
            if start.day == 1 and end == last_day:
                py, pm = self.previous_month(start.year, start.month)
                rs, re_ = month_range(py, pm)
                ref_end = re_ - timedelta(days=1)
                ref = finance_engine.compute_metrics(entries, rs, ref_end)
                ref_label = rs.strftime("%m/%Y")
            else:
                length = (end - start).days + 1
                ref_end = start - timedelta(days=1)
                ref_start = ref_end - timedelta(days=length - 1)
                ref = finance_engine.compute_metrics(entries, ref_start, ref_end)
                ref_label = f"{ref_start.strftime('%d/%m/%Y')} a {ref_end.strftime('%d/%m/%Y')}"
            manual_current = None
            if g.goal_type == "reserva":
                cf = cash_engine.cash_flow(entries, None, end)
                period["saldo_caixa_cents"] = cf["closing_balance_cents"]
            elif g.goal_type in {"organizar", "personalizado"}:
                cf = cash_engine.cash_flow(entries, None, end)
                period["saldo_caixa_cents"] = cf["closing_balance_cents"]
                manual_current = cf["closing_balance_cents"] if g.goal_type == "reserva" else None
            ev = finance_engine.evaluate_goal(g, period, ref, today=today, manual_current_cents=manual_current)
            ev["reference_label"] = ref_label
            ev["period_has_data"] = bool(period.get("has_data"))
            out.append({
                "goal": g,
                "evaluation": ev,
                "text": finance_engine.describe_goal(g, ev),
                "situation_label": GOAL_STATUS_LABELS.get(ev["situation"], ev["situation"]),
            })
        return out

    def analyze(self, business_id: int, year: int, month: int,
                prev_year: int | None = None, prev_month: int | None = None,
                today: date | None = None) -> dict:
        business = self.businesses.get(business_id)
        entries = self.entries.list(business_id)
        start, next_m = month_range(year, month)
        end = next_m - timedelta(days=1)
        if prev_year is None or prev_month is None:
            prev_year, prev_month = self.previous_month(year, month)
        p_start, p_next = month_range(prev_year, prev_month)
        p_end = p_next - timedelta(days=1)

        metrics = finance_engine.compute_metrics(entries, start, end)
        prev_metrics = finance_engine.compute_metrics(entries, p_start, p_end)
        cash = cash_engine.cash_flow(entries, start, end)
        cash["saldo_caixa_cents"] = cash["closing_balance_cents"]
        comparisons = finance_engine.compare_metrics(metrics, prev_metrics) if prev_metrics.get("has_data") else None
        goal_evals = self.evaluate_goals(business_id, entries, today=today)
        review_items = [dict(r) for r in self.reviews.list(business_id)]
        high_open = sum(1 for r in review_items if r["impact_level"] == "alto"
                        and r["status"] in {"aberto", "adiado", "info_solicitada"})
        findings = analysis_engine.diagnose(
            metrics, prev_metrics, cash, goal_evals, high_open, entries,
            period_start=start.isoformat(), period_end=end.isoformat(),
            prev_start=p_start.isoformat(), prev_end=p_end.isoformat(),
        )
        confidence = analysis_engine.assess_confidence(metrics, review_items, bool(cash.get("opening_known")))
        pt_months = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
                     "agosto", "setembro", "outubro", "novembro", "dezembro"]
        period_label = f"{pt_months[month - 1]} de {year}"
        prev_label = f"{pt_months[prev_month - 1]} de {prev_year}"
        summary = analysis_engine.generate_summary(
            business.name if business else "Seu negócio", metrics, prev_metrics, cash,
            goal_evals, findings, period_label, prev_label,
        )
        in_period = [e for e in entries if start.isoformat() <= e.entry_date <= end.isoformat()]
        months_with_data = [m for m in self.available_months(business_id)
                            if self.entries.list(business_id, start=month_range(*m)[0].isoformat(),
                                                 end=(month_range(*m)[1] - timedelta(days=1)).isoformat())]
        return {
            "business": business, "year": year, "month": month,
            "period_start": start.isoformat(), "period_end": end.isoformat(),
            "period_label": period_label, "prev_period_label": prev_label,
            "metrics": metrics, "prev_metrics": prev_metrics, "cash": cash,
            "comparisons": comparisons, "findings": findings, "summary": summary,
            "confidence": confidence, "goal_evals": goal_evals,
            "review_items": review_items, "open_high_impact": high_open,
            "entries_in_period": in_period, "months_with_data": len(months_with_data),
            "prev_has_data": bool(prev_metrics.get("has_data")),
            "period_partial": end >= (today or date.today()) and (today or date.today()).month == month
                              and (today or date.today()).year == year,
            "today": (today or date.today()).isoformat(),
        }

    def category_distribution(self, business_id: int, year: int, month: int) -> list[dict]:
        start, next_m = month_range(year, month)
        end = next_m - timedelta(days=1)
        entries = self.entries.list(business_id, start=start.isoformat(), end=end.isoformat())
        totals: dict[str, int] = {}
        for e in entries:
            if e.deleted_at is not None or e.status in {"cancelado", "previsto"}:
                continue
            if e.entry_type in {"custo_variavel", "despesa_fixa", "outra_despesa", "imposto"}:
                key = e.category or "Sem categoria"
                totals[key] = totals.get(key, 0) + int(e.amount_cents)
        total = sum(totals.values())
        out = []
        for name, val in sorted(totals.items(), key=lambda kv: -kv[1]):
            out.append({"name": name, "value_cents": val,
                        "share_pct": (val * 100 / total) if total else 0})
        return out

    def monthly_evolution(self, business_id: int, months: int = 6, end_year: int | None = None,
                          end_month: int | None = None) -> list[dict]:
        entries = self.entries.list(business_id)
        today = date.today()
        y = end_year or today.year
        m = end_month or today.month
        out = []
        for i in range(months - 1, -1, -1):
            d = add_months(date(y, m, 1), -i)
            s, nm = month_range(d.year, d.month)
            e_ = nm - timedelta(days=1)
            met = finance_engine.compute_metrics(entries, s, e_)
            out.append({"year": d.year, "month": d.month, "label": d.strftime("%m/%y"),
                        "has_data": met["has_data"], "revenue_cents": met["faturamento_cents"],
                        "result_cents": met["resultado_cents"],
                        "expenses_cents": met["despesas_total_cents"]})
        return out

    # ------------------------------------------------------------------ metas
    def create_goal(self, business_id: int, data: dict) -> dict:
        title = (data.get("title") or "").strip()
        if not title:
            return {"ok": False, "errors": ["Dê um nome para a meta."]}
        gtype = data.get("goal_type", "aumentar_faturamento")
        if gtype not in GOAL_TYPES:
            return {"ok": False, "errors": ["Tipo de meta inválido."]}
        start_raw, end_raw = data.get("start_date"), data.get("end_date")
        s, _ = parse_date(start_raw if isinstance(start_raw, str) else start_raw)
        e_, _ = parse_date(end_raw if isinstance(end_raw, str) else end_raw)
        if not s or not e_:
            return {"ok": False, "errors": ["Informe a data de início e a data final da meta."]}
        if e_ < s:
            return {"ok": False, "errors": ["A data final precisa ser igual ou posterior ao início."]}
        target = data.get("target_value_cents")
        if gtype != "organizar" and (target is None or int(target) <= 0):
            return {"ok": False, "errors": ["Informe um valor desejado maior que zero."]}
        g = Goal(
            business_id=business_id, goal_type=gtype, title=title,
            target_value_cents=int(target) if target is not None else None,
            start_date=s.isoformat(), end_date=e_.isoformat(),
            note=(data.get("note") or "").strip(),
        )
        g.id = self.goals.create(g)
        self.misc.audit(business_id, "goal", g.id, "criada", title)
        return {"ok": True, "id": g.id, "errors": []}

    def delete_goal(self, business_id: int, goal_id: int) -> None:
        self.goals.delete(business_id, goal_id)
        self.misc.audit(business_id, "goal", goal_id, "excluida")

    # ------------------------------------------------------------------ restrições e recomendações
    def set_restriction(self, business_id: int, code: str, active: bool, note: str = "") -> None:
        if code in RESTRICTION_CODES:
            label = RESTRICTION_CODES[code]
        elif code.startswith("ja_tentei:"):
            sid = code.split(":", 1)[1]
            s = rec_engine.get_strategy(sid)
            label = f"Já tentei: {s['name'] if s else sid}"
        else:
            label = code
        self.restrictions.set(business_id, code, label, active, note)

    def active_restriction_codes(self, business_id: int) -> list[str]:
        return [r["code"] for r in self.restrictions.list_active(business_id)]

    def tried_strategy_ids(self, business_id: int) -> list[str]:
        return [r["code"].split(":", 1)[1] for r in self.restrictions.list_active(business_id)
                if r["code"].startswith("ja_tentei:")]

    def recommendations(self, business_id: int, year: int, month: int,
                        prev_year: int | None = None, prev_month: int | None = None) -> dict:
        analysis = self.analyze(business_id, year, month, prev_year, prev_month)
        active = self.active_restriction_codes(business_id)
        tried = self.tried_strategy_ids(business_id)
        rec = rec_engine.recommend(analysis["findings"], active, tried)
        return {"analysis": analysis, "recommendations": rec}

    def strategy_catalog(self, business_id: int, category: str | None = None, search: str = "") -> list[dict]:
        return rec_engine.filter_catalog(
            self.active_restriction_codes(business_id), category=category, search=search,
            tried_ids=self.tried_strategy_ids(business_id),
        )

    def simulate_scenarios(self, business_id: int, params: dict, save_name: str | None = None) -> dict:
        result = scen_engine.simulate_scenarios(params)
        if save_name:
            self.misc.save_scenario(business_id, save_name, params, result)
            self.misc.audit(business_id, "scenario", None, "salvo", save_name)
        return result

    # ------------------------------------------------------------------ plano
    def add_action(self, business_id: int, data: dict) -> dict:
        title = (data.get("title") or "").strip()
        if not title:
            return {"ok": False, "errors": ["Informe o título da ação."]}
        if data.get("strategy_id"):
            existing = [dict(r) for r in self.actions.list(business_id)]
            if any(a.get("strategy_id") == data["strategy_id"] and a["status"] in {"nao_iniciada", "em_andamento"}
                   for a in existing):
                return {"ok": False, "errors": ["Esta estratégia já está no seu plano como ação em aberto."]}
        plan_id = self.actions.ensure_plan(business_id)
        status = data.get("status", "nao_iniciada")
        if status not in ACTION_STATUS_LABELS:
            return {"ok": False, "errors": ["Estado inválido."]}
        due = None
        if data.get("due_date"):
            pd, _ = parse_date(str(data["due_date"]))
            if pd is None:
                return {"ok": False, "errors": ["Prazo inválido."]}
            due = pd.isoformat()
        aid = self.actions.create(
            business_id, plan_id, strategy_id=data.get("strategy_id"), title=title,
            explanation=(data.get("explanation") or "").strip(), reason=(data.get("reason") or "").strip(),
            due_date=due, cost_cents=data.get("cost_cents"), success_indicator=(data.get("success_indicator") or "").strip(),
            status=status, note=(data.get("note") or "").strip(),
        )
        self.misc.audit(business_id, "action", aid, "criada", title)
        return {"ok": True, "id": aid, "errors": []}

    def update_action(self, business_id: int, action_id: int, data: dict) -> dict:
        allowed = {"title", "explanation", "reason", "due_date", "cost_cents", "success_indicator",
                   "status", "note", "observed_result", "observed_cost_cents"}
        kw = {k: v for k, v in data.items() if k in allowed}
        if "status" in kw and kw["status"] not in ACTION_STATUS_LABELS:
            return {"ok": False, "errors": ["Estado inválido."]}
        if "due_date" in kw and kw["due_date"]:
            pd, _ = parse_date(str(kw["due_date"]))
            if pd is None:
                return {"ok": False, "errors": ["Prazo inválido."]}
            kw["due_date"] = pd.isoformat()
        if "title" in kw and not (kw["title"] or "").strip():
            return {"ok": False, "errors": ["Informe o título da ação."]}
        self.actions.update(business_id, action_id, **kw)
        self.misc.audit(business_id, "action", action_id, "atualizada", json.dumps(kw, ensure_ascii=False, default=str)[:300])
        return {"ok": True, "errors": []}

    def delete_action(self, business_id: int, action_id: int) -> None:
        self.actions.delete(business_id, action_id)
        self.misc.audit(business_id, "action", action_id, "excluida")

    def list_actions(self, business_id: int) -> list[dict]:
        return [dict(r) for r in self.actions.list(business_id)]

    # ------------------------------------------------------------------ revisões
    def set_review_status(self, business_id: int, item_id: int, status: str, note: str = "") -> None:
        self.reviews.set_status(business_id, item_id, status, note)
        self.misc.audit(business_id, "review", item_id, "status", f"{status}: {note[:200]}")

    def run_validation(self, business_id: int) -> dict:
        return self.validation.scan(business_id)

    def list_reviews(self, business_id: int, status: str | None = None, category: str | None = None):
        return [dict(r) for r in self.reviews.list(business_id, status, category)]

    # ------------------------------------------------------------------ documentos
    def list_documents(self, business_id: int) -> list[dict]:
        out = []
        for r in self.docs.list(business_id):
            d = dict(r)
            try:
                d["meta"] = json.loads(d.get("meta_json") or "{}")
            except Exception:
                d["meta"] = {}
            out.append(d)
        return out

    def confirm_staged_record(self, business_id: int, record_id: int, data: dict | None = None) -> dict:
        """Converte um registro em quarentena em lançamento interno (após revisão do usuário)."""
        row = self.db.query_one("SELECT * FROM source_records WHERE id=? AND business_id=?", (record_id, business_id))
        if not row:
            return {"ok": False, "errors": ["Registro em quarentena não encontrado."]}
        raw = json.loads(row["raw_json"])
        payload = data or raw.get("data") or {}
        if not payload.get("entry_date") or payload.get("amount_cents") is None:
            return {"ok": False, "errors": ["Complete os dados antes de confirmar."]}
        doc = self.db.query_one("SELECT id FROM documents WHERE id=?", (row["document_id"],)) if row["document_id"] else None
        res = self.add_entry(business_id, {**payload, "origin": "manual"})
        if not res["ok"]:
            return res
        self.db.execute("UPDATE source_records SET state='confirmado' WHERE id=?", (record_id,))
        self.db.commit()
        return res

    def ignore_staged_record(self, business_id: int, record_id: int) -> None:
        self.set_staged_state(business_id, record_id, "ignorado")

    def set_staged_state(self, business_id: int, record_id: int, state: str) -> None:
        self.db.execute("UPDATE source_records SET state=? WHERE id=? AND business_id=?", (state, record_id, business_id))
        self.db.commit()

    def list_staged(self, business_id: int, state: str | None = "pendente") -> list[dict]:
        out = []
        for r in self.staging.list(business_id, state):
            d = dict(r)
            try:
                d["raw"] = json.loads(d["raw_json"])
            except Exception:
                d["raw"] = {}
            out.append(d)
        return out

    # ------------------------------------------------------------------ backup, configurações, auditoria
    def backup_database(self) -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = paths.backups_dir() / f"jhbridge_backup_{stamp}.db"
        self.db.backup_to(dest)
        return dest

    def restore_database(self, backup_path: str | Path) -> None:
        self.db.close()
        Database.restore_from(backup_path, self.db.path)
        # reconecta
        new_db = Database(self.db.path)
        self.__init__(new_db)

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        return self.misc.get_setting(0, key, default)

    def set_setting(self, key: str, value: str) -> None:
        self.misc.set_setting(0, key, value)

    def audit_log(self, business_id: int, limit: int = 80) -> list[dict]:
        return [dict(r) for r in self.misc.list_audit(business_id, limit)]
