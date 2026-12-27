"""Testes reais de thread safety do SQLite e da importação assíncrona (QThread)."""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.core.db import Database  # noqa: E402
from app.services.app_service import AppService  # noqa: E402
from app.ui.workers import FunctionWorker, friendly_error  # noqa: E402

MAPPING = {"date": "Data", "amount": "Valor", "description": "Descrição", "category": "Categoria"}
OPTIONS = {"entry_type": "venda"}


def run_worker(qapp, db_path, fn, *args, timeout=40):
    """Executa fn(service, *args, progress=...) na QThread real e devolve resultado/erro/progresso."""
    outcome = {"result": None, "error": None}
    progress: list[str] = []
    worker = FunctionWorker(db_path, fn, *args, pass_progress=True)
    worker.finished_ok.connect(lambda r: outcome.__setitem__("result", r))
    worker.failed.connect(lambda m: outcome.__setitem__("error", m))
    worker.progress.connect(progress.append)
    worker.start()
    deadline = time.time() + timeout
    while worker.isRunning() and time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    finished = worker.wait(5000)
    for _ in range(5):
        qapp.processEvents()
    assert finished, "worker não terminou no prazo"
    return outcome, progress


def make_csv(path: Path, rows: list[tuple[str, str, str]], encoding="utf-8") -> Path:
    lines = ["Data;Descrição;Valor"] + [f"{d};{desc};{val}" for d, desc, val in rows]
    path.write_text("\n".join(lines) + "\n", encoding=encoding)
    return path


def import_task(service, business_id, path, mapping=MAPPING, options=OPTIONS, progress=None):
    return service.import_service.import_table(business_id, str(path), mapping, options,
                                               progress_cb=progress)


# --------------------------------------------------------------------- conexões
def test_conexao_por_thread_e_protecao_do_sqlite_preservada(tmp_path):
    db = Database(tmp_path / "app.db")
    svc = AppService(db)
    b = svc.create_business({"name": "Negócio Teste"})
    main_conn = db.conn
    seen = {}

    def work():
        seen["id"] = id(db.conn)
        seen["entries"] = len(svc.list_entries(b.id))
        db.close()
        seen["open_after_close"] = db.open_connection_count()

    assert db.open_connection_count() == 1
    t = threading.Thread(target=work)
    t.start()
    t.join(10)
    assert not t.is_alive()
    assert seen["id"] != id(main_conn)
    assert seen["entries"] == 0
    assert seen["open_after_close"] == 1  # a conexão do worker foi encerrada

    # check_same_thread continua ativo: a conexão da thread principal não é usada em outra thread
    err = {}

    def misuse():
        try:
            main_conn.execute("SELECT 1")
        except sqlite3.ProgrammingError as exc:
            err["type"] = type(exc).__name__

    t2 = threading.Thread(target=misuse)
    t2.start()
    t2.join(10)
    assert err.get("type") == "ProgrammingError"
    db.close()
    assert db.open_connection_count() == 0


def test_mensagem_compreensivel_para_banco_ocupado():
    msg = friendly_error(sqlite3.OperationalError("database is locked"))
    assert "ocupado" in msg.lower()
    assert "sqlite" not in msg.lower()


# --------------------------------------------------------------------- importação
def test_worker_importa_csv_com_conexao_propria(qapp, tmp_path):
    db_path = tmp_path / "app.db"
    db = Database(db_path)
    svc = AppService(db)
    b = svc.create_business({"name": "Barbearia Teste"})
    csv = make_csv(tmp_path / "vendas.csv", [
        ("10/11/2026", "Corte", "60,00"),
        ("11/11/2026", "Barba", "40,00"),
    ])
    threads: list[int] = []

    def task(service, progress=None):
        threads.append(threading.get_ident())
        return import_task(service, b.id, csv, progress=progress)

    outcome, progress = run_worker(qapp, db_path, task)
    assert outcome["error"] is None
    res = outcome["result"]
    assert res["status"] == "ok" and res["summary"]["inserted"] == 2
    assert threads and threads[0] != threading.get_ident()
    assert progress and any("lançamento" in p for p in progress)
    entries = svc.list_entries(b.id)
    assert len(entries) == 2 and sum(e.amount_cents for e in entries) == 10000
    assert db.open_connection_count() == 1  # só a conexão da thread principal
    db.close()


def test_worker_importa_xlsx(qapp, tmp_path):
    from openpyxl import Workbook

    db_path = tmp_path / "app.db"
    db = Database(db_path)
    svc = AppService(db)
    b = svc.create_business({"name": "Barbearia Teste"})
    wb = Workbook()
    ws = wb.active
    ws.title = "Vendas"
    ws.append(["ID", "Data", "Descrição", "Tipo", "Categoria", "Valor", "Situação"])
    ws.append(["X1", "05/11/2026", "Corte", "Venda", "Serviços", "60,00", "Recebido"])
    ws.append(["X2", "06/11/2026", "Barba", "Venda", "Serviços", "40,00", "Recebido"])
    xlsx = tmp_path / "vendas.xlsx"
    wb.save(xlsx)

    mapping = {**MAPPING, "reference_id": "ID", "status": "Situação", "type_column": "Tipo"}
    options = {"entry_type": "venda", "type_terms": {"venda": "venda", "despesa fixa": "despesa_fixa",
                                                      "despesa variavel": "custo_variavel"}}

    def task(service, progress=None):
        return service.import_service.import_table(b.id, str(xlsx), mapping, options,
                                                   sheet="Vendas", progress_cb=progress)

    outcome, _ = run_worker(qapp, db_path, task)
    assert outcome["error"] is None, outcome["error"]
    assert outcome["result"]["summary"]["inserted"] == 2
    assert len(svc.list_entries(b.id)) == 2
    assert db.open_connection_count() == 1
    db.close()


def test_worker_importa_pdf_textual(qapp, tmp_path):
    from reportlab.pdfgen import canvas

    db_path = tmp_path / "app.db"
    db = Database(db_path)
    svc = AppService(db)
    b = svc.create_business({"name": "Barbearia Teste"})
    pdf = tmp_path / "relatorio.pdf"
    c = canvas.Canvas(str(pdf))
    c.drawString(72, 720, "Relatorio de fechamento de novembro")
    c.drawString(72, 700, "Total de vendas: R$ 6.000,00 em 30/11/2026")
    c.drawString(72, 680, "Conferir com comprovante_ausente.pdf")
    c.save()

    def task(service, progress=None):
        return service.import_service.import_pdf(b.id, str(pdf), progress_cb=progress)

    outcome, progress = run_worker(qapp, db_path, task)
    assert outcome["error"] is None, outcome["error"]
    res = outcome["result"]
    assert res["status"] == "ok" and res["summary"]["has_text"] is True
    assert len(svc.list_entries(b.id)) == 0  # PDF não vira lançamento automaticamente
    docs = svc.list_documents(b.id)
    assert len(docs) == 1 and docs[0]["doc_kind"] == "pdf"
    cats = {r["category"] for r in svc.list_reviews(b.id)}
    assert "documento_ausente" in cats
    assert progress and any("PDF" in p for p in progress)
    assert db.open_connection_count() == 1
    db.close()


def test_duas_importacoes_consecutivas_e_reimportacao_duplicada(qapp, tmp_path):
    db_path = tmp_path / "app.db"
    db = Database(db_path)
    svc = AppService(db)
    b = svc.create_business({"name": "Barbearia Teste"})
    csv1 = make_csv(tmp_path / "out.csv", [("10/10/2026", "Corte", "60,00")])
    csv2 = make_csv(tmp_path / "nov.csv", [("10/11/2026", "Corte", "60,00"), ("11/11/2026", "Barba", "40,00")])

    for csv in (csv1, csv2):
        outcome, _ = run_worker(qapp, db_path, import_task, b.id, csv)
        assert outcome["error"] is None, outcome["error"]
        assert outcome["result"]["status"] == "ok"
    assert len(svc.list_entries(b.id)) == 3
    assert db.open_connection_count() == 1

    # reimportar arquivo idêntico: nada é duplicado
    outcome, _ = run_worker(qapp, db_path, import_task, b.id, csv1)
    assert outcome["error"] is None, outcome["error"]
    res = outcome["result"]
    assert res["status"] == "duplicado" and res["inserted"] == 0
    assert len(svc.list_entries(b.id)) == 3
    assert len(svc.list_documents(b.id)) == 2
    cats = {r["category"] for r in svc.list_reviews(b.id)}
    assert "arquivo_duplicado" in cats
    assert db.open_connection_count() == 1
    db.close()


def test_falha_no_meio_faz_rollback_total_e_permite_reimportar(qapp, tmp_path, monkeypatch):
    from app.repositories.repo import EntryRepo

    db_path = tmp_path / "app.db"
    db = Database(db_path)
    svc = AppService(db)
    b = svc.create_business({"name": "Barbearia Teste"})
    csv = make_csv(tmp_path / "vendas.csv", [
        ("10/11/2026", "Corte", "60,00"),
        ("11/11/2026", "Barba", "40,00"),
        ("12/11/2026", "Pigmentação", "80,00"),
    ])

    original = EntryRepo.create
    counter = {"n": 0}

    def failing_create(self, entry):
        counter["n"] += 1
        if counter["n"] == 2:
            raise RuntimeError("falha simulada no meio da gravação")
        return original(self, entry)

    monkeypatch.setattr(EntryRepo, "create", failing_create)
    outcome, _ = run_worker(qapp, db_path, import_task, b.id, csv)
    assert outcome["error"] == "falha simulada no meio da gravação"
    assert svc.list_entries(b.id) == []
    assert svc.list_documents(b.id) == []
    assert svc.list_staged(b.id, None) == []
    assert svc.list_reviews(b.id) == []
    assert db.query("SELECT COUNT(*) AS c FROM imports WHERE business_id=?", (b.id,))[0]["c"] == 0
    assert db.open_connection_count() == 1

    # depois da falha, o mesmo arquivo pode ser importado sem ser tratado como duplicado
    monkeypatch.setattr(EntryRepo, "create", original)
    outcome, _ = run_worker(qapp, db_path, import_task, b.id, csv)
    assert outcome["error"] is None, outcome["error"]
    assert outcome["result"]["summary"]["inserted"] == 3
    assert len(svc.list_entries(b.id)) == 3
    assert len(svc.list_documents(b.id)) == 1
    db.close()


def test_persistencia_apos_reabrir_banco(qapp, tmp_path):
    db_path = tmp_path / "app.db"
    db = Database(db_path)
    svc = AppService(db)
    b = svc.create_business({"name": "Barbearia Teste"})
    csv = make_csv(tmp_path / "vendas.csv", [("10/11/2026", "Corte", "60,00"),
                                            ("11/11/2026", "Barba", "40,00")])
    outcome, _ = run_worker(qapp, db_path, import_task, b.id, csv)
    assert outcome["error"] is None and outcome["result"]["summary"]["inserted"] == 2
    db.close()

    db2 = Database(db_path)
    svc2 = AppService(db2)
    entries = svc2.list_entries(b.id)
    assert len(entries) == 2 and sum(e.amount_cents for e in entries) == 10000
    assert len(svc2.list_documents(b.id)) == 1
    assert db2.open_connection_count() == 1
    db2.close()


def test_banco_ocupado_aguarda_e_conclui(qapp, tmp_path):
    db_path = tmp_path / "app.db"
    db = Database(db_path)
    svc = AppService(db)
    b = svc.create_business({"name": "Barbearia Teste"})
    csv = make_csv(tmp_path / "vendas.csv", [("10/11/2026", "Corte", "60,00")])
    db.close()

    # outra conexão mantém um bloqueio de escrita por um tempo
    locker = sqlite3.connect(str(db_path), timeout=5, isolation_level=None)
    locker.execute("BEGIN IMMEDIATE")
    outcome = {"result": None, "error": None}
    worker = FunctionWorker(db_path, import_task, b.id, csv, pass_progress=True)
    worker.finished_ok.connect(lambda r: outcome.__setitem__("result", r))
    worker.failed.connect(lambda m: outcome.__setitem__("error", m))
    worker.start()
    time.sleep(0.6)
    assert worker.isRunning()  # esperando o lock, respeitando busy_timeout
    locker.execute("COMMIT")
    locker.close()
    deadline = time.time() + 20
    while worker.isRunning() and time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert worker.wait(5000)
    for _ in range(5):
        qapp.processEvents()
    assert outcome["error"] is None, outcome["error"]
    assert outcome["result"]["summary"]["inserted"] == 1


def test_interface_le_durante_importacao(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("JHBRIDGE_DATA_DIR", str(tmp_path / "data"))
    from app.ui.main_window import MainWindow
    from app.ui import theme
    theme.Motion.init(False)

    db_path = tmp_path / "app.db"
    db = Database(db_path)
    svc = AppService(db)
    b = svc.create_business({"name": "Barbearia Teste", "business_what": "Cortes"})
    rows = [(f"{(i % 28) + 1:02d}/11/2026", f"Serviço {i}", "60,00") for i in range(6000)]
    csv = tmp_path / "grande.csv"
    csv.write_text("\n".join(["ID;Data;Descrição;Valor"] +
                             [f"R{i};{d};{desc};{val}" for i, (d, desc, val) in enumerate(rows)]) + "\n",
                   encoding="utf-8")
    mapping = {"date": "Data", "amount": "Valor", "description": "Descrição", "reference_id": "ID"}

    win = MainWindow(svc)
    win.show()
    qapp.processEvents()
    assert win.business is not None and win.business.id == b.id

    outcome = {"result": None, "error": None}
    worker = FunctionWorker(db_path, import_task, b.id, csv, mapping, OPTIONS, pass_progress=True)
    worker.finished_ok.connect(lambda r: outcome.__setitem__("result", r))
    worker.failed.connect(lambda m: outcome.__setitem__("error", m))
    worker.start()

    reads_during_import = 0
    while worker.isRunning() and outcome["result"] is None and outcome["error"] is None:
        if win._current_name != "Meu dinheiro":
            win.navigate("Meu dinheiro")
        qapp.processEvents()
        money = win._pages["Meu dinheiro"]
        _ = money.model.rowCount()  # leitura real da UI (thread principal) durante a escrita
        reads_during_import += 1
        time.sleep(0.01)
        if time.time() > 1e9:
            break
    assert worker.wait(60000)
    for _ in range(5):
        qapp.processEvents()
    assert outcome["error"] is None, outcome["error"]
    assert outcome["result"]["summary"]["inserted"] == 6000
    assert reads_during_import > 0
    win.year, win.month = 2026, 11
    win.on_data_changed()
    win.navigate("Meu dinheiro")
    qapp.processEvents()
    assert win._pages["Meu dinheiro"].model.rowCount() == 6000
    assert db.open_connection_count() == 1
    win.close()
    db.close()


def test_pagina_documentos_importa_em_worker_e_atualiza_ui(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("JHBRIDGE_DATA_DIR", str(tmp_path / "data"))
    from app.ui.main_window import MainWindow

    db_path = tmp_path / "app.db"
    db = Database(db_path)
    svc = AppService(db)
    b = svc.create_business({"name": "Barbearia Teste"})
    csv = make_csv(tmp_path / "vendas.csv", [("10/11/2026", "Corte", "60,00"),
                                            ("11/11/2026", "Barba", "40,00")])
    win = MainWindow(svc)
    win.show()
    qapp.processEvents()
    win.navigate("Documentos")
    qapp.processEvents()
    page = win._pages["Documentos"]

    def fn(service, business_id, p, progress=None):
        return service.import_service.import_table(business_id, p, MAPPING, OPTIONS, progress_cb=progress)

    page._run_worker(fn, (b.id, str(csv)), page._after_table_import)
    deadline = time.time() + 20
    while page._busy and time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    for _ in range(5):
        qapp.processEvents()
    assert not page._busy
    assert "importado(s)" in page.last_message and page.last_message_kind == "info"
    assert len(svc.list_entries(b.id)) == 2
    assert page.btn_table.isEnabled() and page.btn_pdf.isEnabled()
    assert db.open_connection_count() == 1
    win.close()
    db.close()
