"""Repositórios: todo acesso ao SQLite passa por aqui (consultas parametrizadas)."""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.core.db import Database, now_iso
from app.models.entities import Business, Entry, Goal


class BaseRepo:
    def __init__(self, db: Database):
        self.db = db


class BusinessRepo(BaseRepo):
    def create(self, b: Business) -> int:
        cur = self.db.execute(
            """INSERT INTO businesses(name, business_what, time_in_business, team, how_records,
               main_concern, main_goal, onboarding_mode, is_demo, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (b.name.strip(), b.business_what, b.time_in_business, b.team, b.how_records,
             b.main_concern, b.main_goal, b.onboarding_mode, 1 if b.is_demo else 0, now_iso()),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def update(self, b: Business) -> None:
        self.db.execute(
            """UPDATE businesses SET name=?, business_what=?, time_in_business=?, team=?,
               how_records=?, main_concern=?, main_goal=?, onboarding_mode=? WHERE id=?""",
            (b.name.strip(), b.business_what, b.time_in_business, b.team, b.how_records,
             b.main_concern, b.main_goal, b.onboarding_mode, b.id),
        )
        self.db.commit()

    def get(self, business_id: int) -> Business | None:
        row = self.db.query_one("SELECT * FROM businesses WHERE id=?", (business_id,))
        return Business.from_row(row) if row else None

    def list(self) -> list[Business]:
        return [Business.from_row(r) for r in self.db.query("SELECT * FROM businesses ORDER BY id")]

    def delete(self, business_id: int) -> None:
        self.db.execute("DELETE FROM businesses WHERE id=?", (business_id,))
        self.db.commit()


class EntryRepo(BaseRepo):
    def create(self, e: Entry) -> int:
        ts = now_iso()
        cur = self.db.execute(
            """INSERT INTO financial_entries(business_id, entry_date, description, amount_cents, entry_type,
               category, status, due_date, settled_date, origin, reference_id, document_id,
               source_row, source_page, source_field, original_value, confidence, notes,
               created_at, updated_at, deleted_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (e.business_id, e.entry_date, e.description, e.amount_cents, e.entry_type,
             e.category, e.status, e.due_date, e.settled_date, e.origin, e.reference_id,
             e.document_id, e.source_row, e.source_page, e.source_field, e.original_value,
             e.confidence, e.notes, ts, ts, None),
        )
        return int(cur.lastrowid)

    def bulk_create(self, entries: list[Entry]) -> list[int]:
        ids = []
        with self.db.transaction():
            for e in entries:
                ids.append(self.create(e))
        return ids

    def update(self, e: Entry) -> None:
        self.db.execute(
            """UPDATE financial_entries SET entry_date=?, description=?, amount_cents=?, entry_type=?,
               category=?, status=?, due_date=?, settled_date=?, reference_id=?, notes=?,
               confidence=?, updated_at=? WHERE id=? AND business_id=?""",
            (e.entry_date, e.description, e.amount_cents, e.entry_type, e.category, e.status,
             e.due_date, e.settled_date, e.reference_id, e.notes, e.confidence, now_iso(),
             e.id, e.business_id),
        )
        self.db.commit()

    def soft_delete(self, business_id: int, entry_id: int) -> None:
        self.db.execute(
            "UPDATE financial_entries SET deleted_at=?, updated_at=? WHERE id=? AND business_id=?",
            (now_iso(), now_iso(), entry_id, business_id),
        )
        self.db.commit()

    def get(self, business_id: int, entry_id: int) -> Entry | None:
        row = self.db.query_one(
            "SELECT * FROM financial_entries WHERE id=? AND business_id=? AND deleted_at IS NULL",
            (entry_id, business_id),
        )
        return Entry.from_row(row) if row else None

    def list(
        self,
        business_id: int,
        start: str | None = None,
        end: str | None = None,
        entry_type: str | None = None,
        origin: str | None = None,
        status: str | None = None,
        category: str | None = None,
    ) -> list[Entry]:
        sql = "SELECT * FROM financial_entries WHERE business_id=? AND deleted_at IS NULL"
        params: list[Any] = [business_id]
        if start:
            sql += " AND entry_date >= ?"
            params.append(start)
        if end:
            sql += " AND entry_date <= ?"
            params.append(end)
        if entry_type:
            sql += " AND entry_type = ?"
            params.append(entry_type)
        if origin:
            sql += " AND origin = ?"
            params.append(origin)
        if status:
            sql += " AND status = ?"
            params.append(status)
        if category:
            sql += " AND category = ?"
            params.append(category)
        sql += " ORDER BY entry_date, id"
        return [Entry.from_row(r) for r in self.db.query(sql, params)]

    def exists_duplicate(self, e: Entry) -> bool:
        if e.reference_id:
            row = self.db.query_one(
                """SELECT id FROM financial_entries WHERE business_id=? AND reference_id=?
                   AND entry_type=? AND deleted_at IS NULL""",
                (e.business_id, e.reference_id, e.entry_type),
            )
            if row:
                return True
        row = self.db.query_one(
            """SELECT id FROM financial_entries WHERE business_id=? AND entry_date=?
               AND amount_cents=? AND entry_type=? AND lower(description)=lower(?)
               AND lower(category)=lower(?) AND deleted_at IS NULL""",
            (e.business_id, e.entry_date, e.amount_cents, e.entry_type, e.description, e.category),
        )
        return row is not None

    def find_similar(self, e: Entry) -> list[Entry]:
        rows = self.db.query(
            """SELECT * FROM financial_entries WHERE business_id=? AND entry_date=?
               AND amount_cents=? AND deleted_at IS NULL""",
            (e.business_id, e.entry_date, e.amount_cents),
        )
        return [Entry.from_row(r) for r in rows]


class DocumentRepo(BaseRepo):
    def create(self, business_id: int, filename: str, sha256: str, size: int, kind: str,
               role: str, path: str, status: str = "analisado", meta: dict | None = None) -> int:
        cur = self.db.execute(
            """INSERT INTO documents(business_id, filename, sha256, size_bytes, doc_kind, role,
               path, imported_at, status, meta_json) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (business_id, filename, sha256, size, kind, role, path, now_iso(), status,
             json.dumps(meta or {}, ensure_ascii=False)),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def find_by_hash(self, business_id: int, sha256: str) -> list[sqlite3.Row]:
        return self.db.query(
            "SELECT * FROM documents WHERE business_id=? AND sha256=? ORDER BY id", (business_id, sha256)
        )

    def get(self, business_id: int, doc_id: int):
        return self.db.query_one("SELECT * FROM documents WHERE id=? AND business_id=?", (doc_id, business_id))

    def list(self, business_id: int) -> list[sqlite3.Row]:
        return self.db.query("SELECT * FROM documents WHERE business_id=? ORDER BY id DESC", (business_id,))

    def update_status(self, doc_id: int, status: str) -> None:
        self.db.execute("UPDATE documents SET status=? WHERE id=?", (status, doc_id))
        self.db.commit()


class ReviewRepo(BaseRepo):
    def create(self, business_id: int, category: str, title: str, **kw) -> int:
        ts = now_iso()
        cur = self.db.execute(
            """INSERT INTO review_items(business_id, document_id, entry_id, category, title, found,
               location, why, possible_causes, impact, what_to_check, impact_level, status,
               created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (business_id, kw.get("document_id"), kw.get("entry_id"), category, title,
             kw.get("found", ""), kw.get("location", ""), kw.get("why", ""),
             kw.get("possible_causes", ""), kw.get("impact", ""), kw.get("what_to_check", ""),
             kw.get("impact_level", "baixo"), "aberto", ts, ts),
        )
        return int(cur.lastrowid)

    def create_if_new(self, business_id: int, category: str, title: str, location: str, **kw) -> int | None:
        existing = self.db.query_one(
            "SELECT id FROM review_items WHERE business_id=? AND category=? AND title=? AND location=?",
            (business_id, category, title, location),
        )
        if existing:
            return None
        return self.create(business_id, category, title, location=location, **kw)

    def list(self, business_id: int, status: str | None = None, category: str | None = None):
        sql = "SELECT * FROM review_items WHERE business_id=?"
        params: list[Any] = [business_id]
        if status:
            sql += " AND status=?"
            params.append(status)
        if category:
            sql += " AND category=?"
            params.append(category)
        sql += " ORDER BY CASE impact_level WHEN 'alto' THEN 0 WHEN 'medio' THEN 1 ELSE 2 END, id"
        return self.db.query(sql, params)

    def get(self, business_id: int, item_id: int):
        return self.db.query_one("SELECT * FROM review_items WHERE id=? AND business_id=?", (item_id, business_id))

    def set_status(self, business_id: int, item_id: int, status: str, note: str = "") -> None:
        self.db.execute(
            "UPDATE review_items SET status=?, resolution_note=?, updated_at=? WHERE id=? AND business_id=?",
            (status, note, now_iso(), item_id, business_id),
        )
        self.db.commit()

    def count_open(self, business_id: int) -> int:
        r = self.db.query_one(
            "SELECT COUNT(*) AS n FROM review_items WHERE business_id=? AND status IN ('aberto','adiado','info_solicitada')",
            (business_id,),
        )
        return int(r["n"]) if r else 0

    def high_impact_open_categories(self, business_id: int, doc_id: int | None = None) -> set[str]:
        sql = ("SELECT DISTINCT category FROM review_items WHERE business_id=? AND impact_level='alto' "
               "AND status IN ('aberto','adiado','info_solicitada')")
        params: list[Any] = [business_id]
        if doc_id:
            sql += " AND document_id=?"
            params.append(doc_id)
        return {r["category"] for r in self.db.query(sql, params)}


class ImportRepo(BaseRepo):
    def create_import(self, business_id: int, document_id: int | None, mapping_id: int | None,
                      row_count: int, inserted: int, skipped: int, status: str, summary: dict) -> int:
        cur = self.db.execute(
            """INSERT INTO imports(business_id, document_id, mapping_id, imported_at, row_count,
               inserted_count, skipped_count, status, summary_json) VALUES (?,?,?,?,?,?,?,?,?)""",
            (business_id, document_id, mapping_id, now_iso(), row_count, inserted, skipped,
             status, json.dumps(summary, ensure_ascii=False)),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def save_mapping(self, business_id: int, name: str, kind: str, doc_kind: str, columns: dict) -> int:
        cur = self.db.execute(
            "INSERT INTO import_mappings(business_id, name, kind, doc_kind, columns_json, created_at) VALUES (?,?,?,?,?,?)",
            (business_id, name, kind, doc_kind, json.dumps(columns, ensure_ascii=False), now_iso()),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def find_mapping(self, business_id: int, kind: str, doc_kind: str):
        return self.db.query_one(
            """SELECT * FROM import_mappings WHERE business_id=? AND kind=? AND doc_kind=?
               ORDER BY id DESC LIMIT 1""",
            (business_id, kind, doc_kind),
        )

    def list_mappings(self, business_id: int):
        return self.db.query("SELECT * FROM import_mappings WHERE business_id=? ORDER BY id DESC", (business_id,))


class StagingRepo(BaseRepo):
    """Registros em quarentena (pending) de importações não confirmadas."""

    def add(self, business_id: int, document_id: int | None, row: int | None, page: int | None,
            raw: dict, reason: str = "", state: str = "pendente") -> int:
        cur = self.db.execute(
            """INSERT INTO source_records(business_id, document_id, row_number, page_number, raw_json,
               state, review_reason, created_at) VALUES (?,?,?,?,?,?,?,?)""",
            (business_id, document_id, row, page, json.dumps(raw, ensure_ascii=False, default=str),
             state, reason, now_iso()),
        )
        return int(cur.lastrowid)

    def list(self, business_id: int, state: str | None = None):
        sql = "SELECT * FROM source_records WHERE business_id=?"
        params: list[Any] = [business_id]
        if state:
            sql += " AND state=?"
            params.append(state)
        return self.db.query(sql + " ORDER BY id", params)


class GoalRepo(BaseRepo):
    def create(self, g: Goal) -> int:
        cur = self.db.execute(
            """INSERT INTO goals(business_id, goal_type, title, target_value_cents, start_date, end_date,
               note, status, created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
            (g.business_id, g.goal_type, g.title, g.target_value_cents, g.start_date, g.end_date,
             g.note, g.status, now_iso()),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def list(self, business_id: int) -> list[Goal]:
        return [Goal.from_row(r) for r in self.db.query(
            "SELECT * FROM goals WHERE business_id=? ORDER BY id", (business_id,))]

    def get(self, business_id: int, goal_id: int) -> Goal | None:
        r = self.db.query_one("SELECT * FROM goals WHERE id=? AND business_id=?", (goal_id, business_id))
        return Goal.from_row(r) if r else None

    def delete(self, business_id: int, goal_id: int) -> None:
        self.db.execute("DELETE FROM goals WHERE id=? AND business_id=?", (goal_id, business_id))
        self.db.commit()


class RestrictionRepo(BaseRepo):
    def set(self, business_id: int, code: str, label: str, active: bool, note: str = "") -> None:
        self.db.execute(
            """INSERT INTO restrictions(business_id, code, label, active, note, created_at)
               VALUES (?,?,?,?,?,?)
               ON CONFLICT(business_id, code) DO UPDATE SET active=excluded.active, note=excluded.note, label=excluded.label""",
            (business_id, code, label, 1 if active else 0, note, now_iso()),
        )
        self.db.commit()

    def list_active(self, business_id: int) -> list[dict]:
        rows = self.db.query("SELECT * FROM restrictions WHERE business_id=? AND active=1", (business_id,))
        return [dict(r) for r in rows]

    def list_all(self, business_id: int) -> list[dict]:
        return [dict(r) for r in self.db.query("SELECT * FROM restrictions WHERE business_id=?", (business_id,))]


class ActionRepo(BaseRepo):
    def ensure_plan(self, business_id: int, title: str = "Meu plano de ação") -> int:
        r = self.db.query_one("SELECT id FROM action_plans WHERE business_id=? ORDER BY id LIMIT 1", (business_id,))
        if r:
            return int(r["id"])
        cur = self.db.execute(
            "INSERT INTO action_plans(business_id, title, created_at) VALUES (?,?,?)",
            (business_id, title, now_iso()),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def create(self, business_id: int, plan_id: int, **kw) -> int:
        ts = now_iso()
        cur = self.db.execute(
            """INSERT INTO actions(business_id, plan_id, strategy_id, title, explanation, reason, due_date,
               cost_cents, success_indicator, status, note, observed_result, observed_cost_cents,
               created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (business_id, plan_id, kw.get("strategy_id"), kw["title"], kw.get("explanation", ""),
             kw.get("reason", ""), kw.get("due_date"), kw.get("cost_cents"),
             kw.get("success_indicator", ""), kw.get("status", "nao_iniciada"),
             kw.get("note", ""), kw.get("observed_result", ""), kw.get("observed_cost_cents"),
             ts, ts),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def list(self, business_id: int):
        return self.db.query("SELECT * FROM actions WHERE business_id=? ORDER BY id", (business_id,))

    def get(self, business_id: int, action_id: int):
        return self.db.query_one("SELECT * FROM actions WHERE id=? AND business_id=?", (action_id, business_id))

    def update(self, business_id: int, action_id: int, **kw) -> None:
        if not kw:
            return
        cols = ", ".join(f"{k}=?" for k in kw)
        params = list(kw.values()) + [now_iso(), action_id, business_id]
        self.db.execute(f"UPDATE actions SET {cols}, updated_at=? WHERE id=? AND business_id=?", params)
        self.db.commit()

    def delete(self, business_id: int, action_id: int) -> None:
        self.db.execute("DELETE FROM actions WHERE id=? AND business_id=?", (action_id, business_id))
        self.db.commit()


class MiscRepo(BaseRepo):
    def save_scenario(self, business_id: int, name: str, params: dict, result: dict) -> int:
        cur = self.db.execute(
            "INSERT INTO scenarios(business_id, name, params_json, result_json, created_at) VALUES (?,?,?,?,?)",
            (business_id, name, json.dumps(params, ensure_ascii=False, default=str),
             json.dumps(result, ensure_ascii=False, default=str), now_iso()),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def list_scenarios(self, business_id: int):
        return self.db.query("SELECT * FROM scenarios WHERE business_id=? ORDER BY id DESC", (business_id,))

    def save_analysis(self, business_id: int, kind: str, start: str | None, end: str | None, result: dict) -> int:
        cur = self.db.execute(
            "INSERT INTO analysis_runs(business_id, kind, period_start, period_end, result_json, created_at) VALUES (?,?,?,?,?,?)",
            (business_id, kind, start, end, json.dumps(result, ensure_ascii=False, default=str), now_iso()),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def audit(self, business_id: int | None, entity: str, entity_id: int | None, action: str, detail: str = "") -> None:
        self.db.execute(
            "INSERT INTO audit_log(business_id, entity, entity_id, action, detail, created_at) VALUES (?,?,?,?,?,?)",
            (business_id, entity, entity_id, action, detail, now_iso()),
        )
        self.db.commit()

    def list_audit(self, business_id: int, limit: int = 100):
        return self.db.query(
            "SELECT * FROM audit_log WHERE business_id=? ORDER BY id DESC LIMIT ?", (business_id, limit)
        )

    def get_setting(self, business_id: int, key: str, default: str | None = None) -> str | None:
        r = self.db.query_one("SELECT value FROM settings WHERE business_id=? AND key=?", (business_id, key))
        return r["value"] if r else default

    def set_setting(self, business_id: int, key: str, value: str) -> None:
        self.db.execute(
            """INSERT INTO settings(business_id, key, value) VALUES (?,?,?)
               ON CONFLICT(business_id, key) DO UPDATE SET value=excluded.value""",
            (business_id, key, value),
        )
        self.db.commit()

    def add_category(self, business_id: int, name: str, kind: str = "geral", commit: bool = True) -> None:
        self.db.execute(
            "INSERT OR IGNORE INTO categories(business_id, name, kind) VALUES (?,?,?)",
            (business_id, name, kind),
        )
        if commit:
            self.db.commit()

    def list_categories(self, business_id: int, kind: str | None = None) -> list[str]:
        if kind:
            rows = self.db.query("SELECT name FROM categories WHERE business_id=? AND kind=? ORDER BY name COLLATE NOCASE",
                                 (business_id, kind))
        else:
            rows = self.db.query("SELECT DISTINCT name FROM categories WHERE business_id=? ORDER BY name COLLATE NOCASE",
                                 (business_id,))
        return [r["name"] for r in rows]
