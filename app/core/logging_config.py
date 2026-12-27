"""Configuração de log: grava eventos técnicos em arquivo local, sem dados financeiros sensíveis."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from app.core import paths


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger("jhbridge")
    if logger.handlers:
        return logger
    logger.setLevel(level)
    try:
        handler = RotatingFileHandler(
            paths.logs_dir() / "jhbridge.log", maxBytes=512_000, backupCount=2, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
    except Exception:
        logger.addHandler(logging.NullHandler())
    return logger
