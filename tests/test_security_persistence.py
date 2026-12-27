"""Testes de persistência, isolamento empresarial, segurança e exportação."""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import pytest

from app.core.db import Database
from app.exporters import exporters
from app.importers.detectors import ImportErrorSafe, file_sha256
from app.services.app_service import AppService


def test_isolamento_entre_empresas(service):
    b1 = service.create_business({"name": "Empresa Um"})
    b2 = service.create_business({"name": "Empresa Dois"})
    r = service.add_entry(b1.id, {"entry_date": "10/11/2026", "amount_cents": 100000, "entry_type": "venda"})
    assert r["ok"]
    eid = r["id"]
    assert len(service.list_entries(b1.id)) == 1
    assert service.list_entries(b2.id) == []
    assert service.analyze(b1.id, 2026, 11)["metrics"]["faturamento_cents"] == 100000
    assert service.analyze(b2.id, 2026, 11)["metrics"]["has_data"] is False
    # não é possível editar/excluir lançamento de outra empresa
    upd = service.update_entry(b2.id, eid, {"amount_cents": 1})
    assert upd["ok"] is False
    service.delete_entry(b2.id, eid)
    assert len(service.list_entries(b1.id)) == 1
    # regras e metas também são isoladas
    service.set_restriction(b1.id, "sem_dinheiro_investir", True)
    assert service.active_restriction_codes(b2.id) == []
    service.create_goal(b1.id, {"title": "M", "goal_type": "organizar", "start_date": "01/11/2026", "end_date": "30/11/2026"})
    assert service.evaluate_goals(b2.id) == []


def test_consultas_parametrizadas_nao_sofrem_injecao(service, business):
    evil = "Robert'); DROP TABLE financial_entries;--"
    r = service.add_entry(business.id, {"entry_date": "10/11/2026", "amount_cents": 5000,
                                        "entry_type": "venda", "description": evil, "category": "x' OR '1'='1"})
    assert r["ok"]
    entries = service.list_entries(business.id, category="x' OR '1'='1")
    assert entries and entries[0].description == evil
    assert len(service.list_entries(business.id, category="nada' OR '1'='1")) == 0
    # tabela continua intacta
    count = service.db.query_one("SELECT COUNT(*) AS n FROM financial_entries")["n"]
    assert count == 1


def test_arquivo_original_preservado(service, business, tmp_path):
    p = tmp_path / "vendas.csv"
    p.write_text("Data;Descricao;Valor;Categoria;Situacao;Codigo\n05/11/2026;A;100,00;Vendas;Recebido;1\n", encoding="utf-8")
    before = file_sha256(p)
    mapping = {"date": "Data", "amount": "Valor", "description": "Descricao", "category": "Categoria",
               "status": "Situacao", "reference_id": "Codigo"}
    res = service.import_service.import_table(business.id, p, mapping, {"entry_type": "venda", "default_category": "Vendas"})
    assert res["status"] == "ok"
    assert file_sha256(p) == before
    assert p.exists() and before == hashlib.sha256(p.read_bytes()).hexdigest()
    # excluir lançamento interno não apaga o arquivo externo
    e = service.list_entries(business.id)[0]
    service.delete_entry(business.id, e.id)
    assert p.exists()
    assert file_sha256(p) == before
    assert len(service.list_entries(business.id)) == 0
    # exclusão é lógica e fica no histórico
    assert service.audit_log(business.id)[0]["action"] == "excluido"


def test_validacao_de_caminhos_e_tamanho(service, business, tmp_path, monkeypatch):
    with pytest.raises(ImportErrorSafe):
        service.import_service.preview(business.id, tmp_path / "nao_existe.csv")
    exe = tmp_path / "programa.exe"
    exe.write_bytes(b"MZ")
    with pytest.raises(ImportErrorSafe):
        service.import_service.preview(business.id, exe)
    p = tmp_path / "v.csv"
    p.write_text("Data;Valor\n05/11/2026;10,00\n", encoding="utf-8")
    import app.importers.detectors as det
    monkeypatch.setattr(det, "MAX_FILE_BYTES", 5)
    with pytest.raises(ImportErrorSafe):
        service.import_service.preview(business.id, p)


def test_persistencia_apos_fechar_e_reabrir(tmp_path):
    path = tmp_path / "dados.db"
    d1 = Database(path)
    s1 = AppService(d1)
    b = s1.create_business({"name": "Persistente"})
    s1.add_entry(b.id, {"entry_date": "10/11/2026", "amount_cents": 12345, "entry_type": "venda"})
    d1.close()
    d2 = Database(path)
    s2 = AppService(d2)
    entries = s2.list_entries(b.id)
    assert len(entries) == 1
    assert entries[0].amount_cents == 12345
    assert s2.businesses.get(b.id).name == "Persistente"
    d2.close()


def test_backup_e_restauracao(tmp_path):
    path = tmp_path / "original.db"
    d = Database(path)
    s = AppService(d)
    b = s.create_business({"name": "Backup"})
    s.add_entry(b.id, {"entry_date": "10/11/2026", "amount_cents": 10000, "entry_type": "venda"})
    backup = tmp_path / "backup.db"
    d.backup_to(backup)
    s.add_entry(b.id, {"entry_date": "11/11/2026", "amount_cents": 20000, "entry_type": "venda"})
    assert len(s.list_entries(b.id)) == 2

    restored_path = tmp_path / "restaurado.db"
    Database.restore_from(backup, restored_path)
    d2 = Database(restored_path)
    s2 = AppService(d2)
    assert len(s2.list_entries(b.id)) == 1
    assert s2.list_entries(b.id)[0].amount_cents == 10000
    d2.close()
    d.close()

    with pytest.raises(Exception):
        bad = tmp_path / "nao_banco.db"
        bad.write_text("isto não é um banco", encoding="utf-8")
        Database.restore_from(bad, tmp_path / "x.db")


def test_backup_pela_fachada_e_restauracao_em_execucao(tmp_path, monkeypatch):
    monkeypatch.setenv("JHBRIDGE_DATA_DIR", str(tmp_path / "data"))
    d = Database(tmp_path / "data" / "app.db")
    s = AppService(d)
    b = s.create_business({"name": "Loja"})
    s.add_entry(b.id, {"entry_date": "10/11/2026", "amount_cents": 1000, "entry_type": "venda"})
    bk = s.backup_database()
    assert bk.exists() and bk.parent.name == "backups"
    s.add_entry(b.id, {"entry_date": "11/11/2026", "amount_cents": 2000, "entry_type": "venda"})
    assert len(s.list_entries(b.id)) == 2
    s.restore_database(bk)
    assert len(s.list_entries(b.id)) == 1
    assert s.list_entries(b.id)[0].amount_cents == 1000
    s.db.close()


def test_exportacao_protegida_contra_injecao_de_formulas(service, business, tmp_path):
    assert exporters.safe_cell("=1+1") == "'=1+1"
    assert exporters.safe_cell("@SUM(A1)") == "'@SUM(A1)"
    assert exporters.safe_cell("+cmd|calc") == "'+cmd|calc"
    assert exporters.safe_cell("R$ 10,00") == "R$ 10,00"
    assert exporters.safe_cell("100,00") == "100,00"
    service.add_entry(business.id, {
        "entry_date": "10/11/2026", "amount_cents": 10000, "entry_type": "venda",
        "description": "=HYPERLINK(\"http://mal\")", "category": "+SOMA(A1:A2)", "reference_id": "-2+3",
    })
    entries = service.list_entries(business.id)
    csv_path = exporters.export_entries_csv(tmp_path / "entradas.csv", business.name, entries)
    text = csv_path.read_text(encoding="utf-8-sig")
    assert "'=HYPERLINK" in text
    assert "'+SOMA" in text
    assert "'-2+3" in text
    assert "100,00" in text  # valor monetário continua numérico

    a = service.analyze(business.id, 2026, 11)
    xlsx_path = exporters.export_report_xlsx(tmp_path / "rel.xlsx", business.name, a, a["goal_evals"],
                                             a["review_items"], [])
    from openpyxl import load_workbook
    wb = load_workbook(xlsx_path)
    ws = wb["Lançamentos"]
    desc_cell = ws.cell(row=2, column=2).value
    val_cell = ws.cell(row=2, column=3).value
    assert desc_cell.startswith("'=")
    assert isinstance(val_cell, (int, float)) and abs(val_cell - 100.0) < 0.01


def test_html_escapa_conteudo(service, business, tmp_path):
    service.add_entry(business.id, {
        "entry_date": "10/11/2026", "amount_cents": 10000, "entry_type": "venda",
        "description": "Venda", "category": "Vendas",
    })
    a = service.analyze(business.id, 2026, 11)
    evil_name = "<script>alert(1)</script>"
    p = exporters.export_summary_html(tmp_path / "resumo.html", evil_name, a)
    html = p.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;b&gt;Loja&lt;/b&gt;" not in html  # nome malicioso foi escapado, não interpretado


def test_sqlite_sem_execucao_de_codigo_externo():
    # não há uso de eval/exec na interpretação de regras ou arquivos
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "app"
    for py in root.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        assert "eval(" not in text.replace("evaluate_", "").replace("# ", "")
        assert "exec(" not in text.replace("executar", "").replace("executescript", "").replace(" .exec(", "").replace(".exec()", "")
