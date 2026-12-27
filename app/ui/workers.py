"""Workers em QThread para operações prolongadas (importação, leitura de arquivos).

Cada worker cria a própria conexão SQLite dentro de run(), na thread que
realmente executa a operação, e a encerra no bloco finally. A interface
compartilha apenas o caminho do banco de dados, nunca Connection ou Cursor.
"""
from __future__ import annotations

import logging
import sqlite3

from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)


def friendly_error(exc: Exception) -> str:
    """Converte exceções técnicas em mensagens compreensíveis para a interface."""
    if isinstance(exc, sqlite3.OperationalError):
        msg = str(exc).lower()
        if "locked" in msg or "busy" in msg:
            return ("O banco de dados local está ocupado por outra operação no momento. "
                    "Aguarde alguns instantes e tente importar novamente.")
        if "readonly" in msg or "read-only" in msg:
            return ("O banco de dados local está somente para leitura. "
                    "Verifique as permissões da pasta de dados.")
        return f"Não foi possível concluir a operação no banco de dados local ({exc})."
    if isinstance(exc, sqlite3.DatabaseError):
        return ("O banco de dados local apresentou um erro. "
                "Faça um backup em Configurações antes de continuar.")
    return str(exc) or type(exc).__name__


class FunctionWorker(QThread):
    """Executa uma função fora da thread da interface e devolve o resultado por sinal.

    A função recebe como primeiro argumento um AppService criado nesta thread,
    com um Database (conexão SQLite) próprio, fechado ao final mesmo em erro.
    Com pass_progress=True, a função também recebe `progress` (callable(str)).
    """

    finished_ok = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, db_path, fn, *args, pass_progress: bool = False, parent=None, **kwargs):
        super().__init__(parent)
        self._db_path = str(db_path)
        self._fn = fn
        self._args = args
        self._kwargs = kwargs
        self._pass_progress = pass_progress

    def run(self):
        from app.core.db import Database
        from app.services.app_service import AppService

        db = None
        try:
            db = Database(self._db_path)
            service = AppService(db)
            kwargs = dict(self._kwargs)
            if self._pass_progress:
                kwargs["progress"] = self.progress.emit
            result = self._fn(service, *self._args, **kwargs)
            self.finished_ok.emit(result)
        except Exception as exc:  # mensagem compreensível para a interface
            logger.exception("Falha em operação em segundo plano: %s", exc)
            self.failed.emit(friendly_error(exc))
        finally:
            if db is not None:
                try:
                    db.close()
                except Exception:
                    logger.exception("Falha ao fechar a conexão SQLite do worker")
