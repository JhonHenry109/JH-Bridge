"""Caminhos do aplicativo e armazenamento local.

Dados persistentes ficam em %LOCALAPPDATA%\\JHBridge (Windows) ou
~/.local/share/JHBridge (outros sistemas). A variável de ambiente
JHBRIDGE_DATA_DIR permite redirecionar (usada em testes).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "JHBridge"


def data_dir() -> Path:
    override = os.environ.get("JHBRIDGE_DATA_DIR")
    if override:
        p = Path(override)
    elif sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        p = Path(base) / APP_DIR_NAME
    else:
        p = Path.home() / ".local" / "share" / APP_DIR_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def db_path() -> Path:
    return data_dir() / "jhbridge.db"


def backups_dir() -> Path:
    p = data_dir() / "backups"
    p.mkdir(parents=True, exist_ok=True)
    return p


def logs_dir() -> Path:
    p = data_dir() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def exports_dir() -> Path:
    p = data_dir() / "exports"
    p.mkdir(parents=True, exist_ok=True)
    return p


def resource_dir() -> Path:
    """Pasta de recursos empacotados (funciona em one-folder do PyInstaller)."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "app" / "resources"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent / "resources"


def knowledge_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "knowledge"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent.parent / "knowledge"


def demo_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "demo"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent.parent / "demo"


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent
