"""Conexão SQLite, migrações versionadas e utilitários de transação."""
from __future__ import annotations

import shutil
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from app.core import paths

SCHEMA_VERSION = 2
DEFAULT_BUSY_TIMEOUT_MS = 8000
_MIGRATION_LOCK = threading.RLock()

MIGRATION_2 = """
-- índices para conferência de duplicidade e busca por identificador durante a importação
CREATE INDEX IF NOT EXISTS idx_entries_dup ON financial_entries(business_id, entry_date, amount_cents);
CREATE INDEX IF NOT EXISTS idx_entries_reference ON financial_entries(business_id, reference_id);
"""

MIGRATION_1 = """
CREATE TABLE businesses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    business_what TEXT DEFAULT '',
    time_in_business TEXT DEFAULT '',
    team TEXT DEFAULT '',
    how_records TEXT DEFAULT '',
    main_concern TEXT DEFAULT '',
    main_goal TEXT DEFAULT '',
    onboarding_mode TEXT DEFAULT '',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size_bytes INTEGER DEFAULT 0,
    doc_kind TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'fonte',
    path TEXT DEFAULT '',
    imported_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'analisado',
    meta_json TEXT DEFAULT '{}'
);
CREATE INDEX idx_documents_hash ON documents(business_id, sha256);

CREATE TABLE import_mappings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER REFERENCES businesses(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    doc_kind TEXT DEFAULT '',
    columns_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE imports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    mapping_id INTEGER,
    imported_at TEXT NOT NULL,
    row_count INTEGER DEFAULT 0,
    inserted_count INTEGER DEFAULT 0,
    skipped_count INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'concluida',
    summary_json TEXT DEFAULT '{}'
);

CREATE TABLE financial_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    entry_date TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    amount_cents INTEGER NOT NULL,
    entry_type TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'realizado',
    due_date TEXT,
    settled_date TEXT,
    origin TEXT NOT NULL DEFAULT 'manual',
    reference_id TEXT,
    document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    source_row INTEGER,
    source_page INTEGER,
    source_field TEXT,
    original_value TEXT,
    confidence TEXT NOT NULL DEFAULT 'confirmado',
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);
CREATE INDEX idx_entries_business_date ON financial_entries(business_id, entry_date);
CREATE INDEX idx_entries_business_type ON financial_entries(business_id, entry_type);

CREATE TABLE categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'geral',
    UNIQUE(business_id, name, kind)
);

CREATE TABLE source_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    document_id INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    row_number INTEGER,
    page_number INTEGER,
    raw_json TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pendente',
    review_reason TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE review_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    entry_id INTEGER REFERENCES financial_entries(id) ON DELETE SET NULL,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    found TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    why TEXT NOT NULL DEFAULT '',
    possible_causes TEXT DEFAULT '',
    impact TEXT DEFAULT '',
    what_to_check TEXT DEFAULT '',
    impact_level TEXT NOT NULL DEFAULT 'baixo',
    status TEXT NOT NULL DEFAULT 'aberto',
    resolution_note TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_review_business_status ON review_items(business_id, status);

CREATE TABLE goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    goal_type TEXT NOT NULL,
    title TEXT NOT NULL,
    target_value_cents INTEGER,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    note TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ativa',
    created_at TEXT NOT NULL
);

CREATE TABLE scenarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    params_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE restrictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    label TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    note TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(business_id, code)
);

CREATE TABLE action_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    plan_id INTEGER REFERENCES action_plans(id) ON DELETE CASCADE,
    strategy_id TEXT,
    title TEXT NOT NULL,
    explanation TEXT DEFAULT '',
    reason TEXT DEFAULT '',
    due_date TEXT,
    cost_cents INTEGER,
    success_indicator TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'nao_iniciada',
    note TEXT DEFAULT '',
    observed_result TEXT DEFAULT '',
    observed_cost_cents INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE analysis_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    period_start TEXT,
    period_end TEXT,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE settings (
    business_id INTEGER NOT NULL DEFAULT 0,
    key TEXT NOT NULL,
    value TEXT,
    PRIMARY KEY (business_id, key)
);

CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER,
    entity TEXT NOT NULL,
    entity_id INTEGER,
    action TEXT NOT NULL,
    detail TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


class Database:
    """Acesso ao SQLite com uma conexão independente por thread.

    - Compartilha-se apenas o caminho do arquivo; nunca Connection ou Cursor.
    - A conexão é criada sob demanda na própria thread que executa o comando.
    - `close()` fecha somente a conexão da thread atual (chamado no fim do worker).
    - `transaction(immediate=True)` serializa escritores com BEGIN IMMEDIATE e
      adia os commits internos dos repositórios até o fim da transação externa.
    """

    def __init__(self, path: str | Path | None = None,
                 busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS):
        self.path = Path(path) if path else paths.db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.busy_timeout_ms = int(busy_timeout_ms)
        self._local = threading.local()
        self._conns_lock = threading.Lock()
        self._conns: set[sqlite3.Connection] = set()
        self._enable_wal(self.conn)
        self._migrate()

    # ------------------------------------------------------------------ conexões
    def _new_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=self.busy_timeout_ms / 1000.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(f"PRAGMA busy_timeout = {self.busy_timeout_ms}")
        with self._conns_lock:
            self._conns.add(conn)
        return conn

    @property
    def conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._new_connection()
            self._local.conn = conn
        return conn

    @property
    def _tx_depth(self) -> int:
        return getattr(self._local, "tx_depth", 0)

    def open_connection_count(self) -> int:
        """Quantidade de conexões abertas nesta instância (para auditoria e testes)."""
        with self._conns_lock:
            return len(self._conns)

    @staticmethod
    def _enable_wal(conn: sqlite3.Connection) -> None:
        try:
            conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.OperationalError:
            # outra conexão pode estar escrevendo neste instante; o modo não muda
            pass

    def _migrate(self) -> None:
        with _MIGRATION_LOCK:
            cur = self.conn.cursor()
            cur.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            applied = {r[0] for r in cur.execute("SELECT version FROM schema_migrations")}
            migrations = [(1, MIGRATION_1), (2, MIGRATION_2)]
            for version, sql in migrations:
                if version in applied:
                    continue
                with self.transaction():
                    self.conn.executescript(sql)
                    self.conn.execute(
                        "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                        (version, now_iso()),
                    )

    def commit(self) -> None:
        """Commit seguro: dentro de transaction() o commit fica para a transação externa."""
        if self._tx_depth > 0:
            return
        self.conn.commit()

    @contextmanager
    def transaction(self, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        conn = self.conn
        top = self._tx_depth == 0
        if top and immediate and not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
        self._local.tx_depth = self._tx_depth + 1
        try:
            yield conn
        except BaseException:
            self._local.tx_depth -= 1
            if top:
                try:
                    conn.rollback()
                except sqlite3.Error:
                    pass
            raise
        else:
            self._local.tx_depth -= 1
            if top:
                conn.commit()

    def execute(self, sql: str, params: tuple | list = ()) -> sqlite3.Cursor:
        return self.conn.execute(sql, params)

    def query(self, sql: str, params: tuple | list = ()) -> list[sqlite3.Row]:
        return list(self.conn.execute(sql, params).fetchall())

    def query_one(self, sql: str, params: tuple | list = ()) -> sqlite3.Row | None:
        return self.conn.execute(sql, params).fetchone()

    def close(self) -> None:
        """Fecha a conexão pertencente à thread atual."""
        conn = getattr(self._local, "conn", None)
        if conn is None:
            return
        self._local.conn = None
        self._local.tx_depth = 0
        try:
            conn.commit()
        except sqlite3.Error:
            pass
        finally:
            try:
                conn.close()
            except sqlite3.Error:
                pass
            with self._conns_lock:
                self._conns.discard(conn)

    def backup_to(self, dest: str | Path) -> Path:
        """Backup consistente usando a API de backup do SQLite."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(str(dest))
        try:
            conn = self.conn
            conn.commit()
            conn.backup(target)
        finally:
            target.close()
        return dest

    @staticmethod
    def restore_from(backup: str | Path, dest: str | Path) -> None:
        backup, dest = Path(backup), Path(dest)
        if not backup.exists():
            raise FileNotFoundError("Arquivo de backup não encontrado")
        # valida que é um banco SQLite antes de substituir
        probe = sqlite3.connect(str(backup))
        try:
            probe.execute("SELECT count(*) FROM sqlite_master")
        finally:
            probe.close()
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.copy2(dest, dest.with_suffix(dest.suffix + ".pre_restore"))
        shutil.copy2(backup, dest)
