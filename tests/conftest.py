"""Configuração comum dos testes."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.core.db import Database  # noqa: E402
from app.models.entities import Entry  # noqa: E402
from app.services.app_service import AppService  # noqa: E402


def make_entry(entry_type="venda", amount_cents=10000, entry_date="2026-11-10", status=None,
               description="", category="", **kw) -> Entry:
    from app.core.constants import DEFAULT_STATUS
    return Entry(
        business_id=kw.pop("business_id", 1), entry_date=entry_date, description=description,
        amount_cents=amount_cents, entry_type=entry_type, category=category,
        status=status or DEFAULT_STATUS.get(entry_type, "realizado"), **kw,
    )


@pytest.fixture()
def db(tmp_path):
    d = Database(tmp_path / "test.db")
    yield d
    d.close()


@pytest.fixture()
def service(db):
    return AppService(db)


@pytest.fixture()
def business(service):
    return service.create_business({"name": "Negócio Teste", "business_what": "Serviços"})


@pytest.fixture()
def demo_service(tmp_path, monkeypatch):
    monkeypatch.setenv("JHBRIDGE_DATA_DIR", str(tmp_path / "data"))
    d = Database(tmp_path / "demo.db")
    svc = AppService(d)
    from app.services.demo_service import seed_demo
    res = seed_demo(svc)
    yield svc, res
    d.close()


@pytest.fixture(scope="session")
def qapp():
    """Uma única QApplication para toda a suíte (Qt só permite uma instância)."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        from app.main import build_application
        app = build_application(["jhbridge-test"])
    return app
