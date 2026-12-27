"""Testes de importação: CSV, XLSX, PDF, mapeamento, duplicidades e quarentena."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.importers import detectors
from app.importers.detectors import ImportErrorSafe, read_csv, read_pdf, read_xlsx
from app.importers.mapping import DEFAULT_TYPE_TERMS, map_row, suggest_mapping


def _write(path: Path, text: str, encoding="utf-8") -> Path:
    path.write_bytes(text.encode(encoding))
    return path


SALES_HEADERS = "Data;Descricao;Valor;Categoria;Situacao;Codigo\n"
SALES_MAP = {"date": "Data", "amount": "Valor", "description": "Descricao",
             "category": "Categoria", "status": "Situacao", "reference_id": "Codigo"}
SALES_OPTS = {"entry_type": "venda", "default_category": "Vendas", "date_prefer": "dmy"}


# ------------------------------------------------------------------ CSV
def test_csv_brasileiro(tmp_path):
    p = _write(tmp_path / "vendas.csv",
               SALES_HEADERS + "05/11/2026;Venda balcão;1.234,56;Vendas;Recebido;000123\n"
                                "06/11/2026;Venda);100,00;Vendas;Recebido;000124\n".replace("Venda)", "Venda"))
    t = read_csv(p)
    assert t.delimiter == ";"
    assert t.encoding == "utf-8"
    assert t.headers == ["Data", "Descricao", "Valor", "Categoria", "Situacao", "Codigo"]
    assert t.row_count == 2


def test_csv_utf8_bom_e_cp1252(tmp_path):
    p1 = _write(tmp_path / "bom.csv", "Data;Descricao;Valor\n05/11/2026;Ação;10,00\n", encoding="utf-8-sig")
    t1 = read_csv(p1)
    assert t1.encoding == "utf-8-sig"
    assert t1.headers[0] == "Data"
    p2 = tmp_path / "cp.csv"
    p2.write_bytes("Data;Descricao;Valor\n05/11/2026;Energia elétrica;180,00\n".encode("cp1252"))
    t2 = read_csv(p2)
    assert t2.encoding == "cp1252"
    assert t2.rows[0][1] == "Energia elétrica"


def test_csv_virgula_como_separador(tmp_path):
    p = _write(tmp_path / "c.csv", "Data,Descricao,Valor\n05/11/2026,Venda,100.50\n")
    t = read_csv(p)
    assert t.delimiter == ","
    assert len(t.headers) == 3


def test_csv_vazio_e_invalido(tmp_path):
    p = _write(tmp_path / "vazio.csv", "")
    with pytest.raises(ImportErrorSafe):
        read_csv(p)
    p2 = _write(tmp_path / "so_espacos.csv", "   \n  \n")
    with pytest.raises(ImportErrorSafe):
        read_csv(p2)
    p3 = tmp_path / "binario.csv"
    p3.write_bytes(b"\x00\x01\x02\x03" * 100)
    with pytest.raises(ImportErrorSafe):
        read_csv(p3)


def test_csv_arquivo_inexistente_e_limite(tmp_path, monkeypatch):
    with pytest.raises(ImportErrorSafe):
        read_csv(tmp_path / "nao_existe.csv")
    p = _write(tmp_path / "grande.csv", SALES_HEADERS + "05/11/2026;A;1,00;V;Recebido;1\n")
    monkeypatch.setattr(detectors, "MAX_FILE_BYTES", 10)
    with pytest.raises(ImportErrorSafe):
        read_csv(p)


# ------------------------------------------------------------------ mapeamento
def test_sugestao_de_mapeamento_por_similaridade():
    mapping, scores = suggest_mapping(["DT_MOV", "VLR_TOTAL", "COD_TRANS", "DESC", "CATEGORIA"])
    assert mapping["date"] == "DT_MOV"
    assert mapping["amount"] == "VLR_TOTAL"
    assert mapping["reference_id"] == "COD_TRANS"
    assert mapping["description"] == "DESC"
    assert mapping["category"] == "CATEGORIA"
    assert scores["amount"] >= 72


def test_mapeamento_identificador_com_zeros_a_esquerda():
    row = dict(zip(["Data", "Descricao", "Valor", "Categoria", "Situacao", "Codigo"],
                   ["05/11/2026", "Venda", "1.234,56", "Vendas", "Recebido", "000123"]))
    out = map_row(row, SALES_MAP, SALES_OPTS)
    assert out["ok"] is True
    assert out["data"]["amount_cents"] == 123456
    assert out["data"]["reference_id"] == "000123"
    assert isinstance(out["data"]["reference_id"], str)
    assert out["data"]["entry_date"] == "2026-11-05"


def test_mapeamento_valor_invalido_e_data_ambigua():
    row = {"Data": "03/04/2026", "Valor": "abc", "Descricao": "X", "Categoria": "", "Situacao": "", "Codigo": ""}
    out = map_row(row, SALES_MAP, SALES_OPTS)
    assert out["ok"] is False
    assert any("Valor" in e for e in out["errors"])
    assert any("ambígua" in w for w in out["warnings"])


def test_mapeamento_tipo_pela_coluna():
    headers = ["Data", "Descricao", "Valor", "Categoria", "Tipo", "Situacao", "Codigo"]
    row = dict(zip(headers, ["05/11/2026", "Compra", "120,00", "Mercadorias", "Custo variável", "Pago", "C1"]))
    mapping = {**SALES_MAP, "type_column": "Tipo"}
    out = map_row(row, mapping, {"entry_type": "custo_variavel", "type_terms": DEFAULT_TYPE_TERMS,
                                  "default_category": "", "date_prefer": "dmy"})
    assert out["ok"] is True
    assert out["data"]["entry_type"] == "custo_variavel"
    assert out["data"]["status"] == "pago"


# ------------------------------------------------------------------ XLSX
def _make_xlsx(path: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Novembro"
    ws.append(["Data", "Valor", "Descricao", "Codigo"])
    ws.append([datetime(2026, 11, 5), 1234.56, "Venda planilha", "00042"])
    ws.append(["06/11/2026", "=1+1", "Fórmula sem valor", "00043"])
    ws2 = wb.create_sheet("Outubro")
    ws2.append(["Data", "Valor", "Descricao", "Codigo"])
    ws2.append(["05/10/2026", 100.0, "Venda outubro", "00050"])
    wb.save(str(path))
    return path


def test_xlsx_leitura_e_abas(tmp_path):
    p = _make_xlsx(tmp_path / "planilha.xlsx")
    t = read_xlsx(p)
    assert t.sheet == "Novembro"
    assert t.sheet_names == ["Novembro", "Outubro"]
    assert t.headers == ["Data", "Valor", "Descricao", "Codigo"]
    assert t.row_count == 2
    t2 = read_xlsx(p, sheet_name="Outubro")
    assert t2.sheet == "Outubro"
    assert t2.rows[0][2] == "Venda outubro"


def test_xlsx_formula_sem_valor_calculado_gera_aviso(tmp_path):
    p = _make_xlsx(tmp_path / "formula.xlsx")
    t = read_xlsx(p)
    assert any("fórmulas sem valor calculado" in w for w in t.warnings)
    # a fórmula não é executada: o valor fica vazio
    assert t.rows[1][1] == ""


def test_xlsx_invalido(tmp_path):
    p = _write(tmp_path / "falso.xlsx", "isto não é excel")
    with pytest.raises(ImportErrorSafe):
        read_xlsx(p)


# ------------------------------------------------------------------ serviço de importação
def test_importacao_completa_e_duplicidades(service, business, tmp_path):
    p = _write(tmp_path / "vendas.csv",
               SALES_HEADERS + "05/11/2026;Venda A;100,00;Vendas;Recebido;0001\n"
                                "06/11/2026;Venda B;200,00;Vendas;Recebido;0002\n")
    res = service.import_service.import_table(business.id, p, SALES_MAP, SALES_OPTS)
    assert res["status"] == "ok"
    assert res["summary"]["inserted"] == 2
    entries = service.list_entries(business.id)
    assert len(entries) == 2
    assert entries[0].origin == "import"
    assert entries[0].document_id == res["document_id"]
    assert entries[0].source_row == 2
    assert entries[0].original_value == "100,00"
    assert entries[0].reference_id == "0001"

    # mesmo arquivo de novo -> não duplica
    res2 = service.import_service.import_table(business.id, p, SALES_MAP, SALES_OPTS)
    assert res2["status"] == "duplicado"
    assert res2["inserted"] == 0
    assert len(service.list_entries(business.id)) == 2

    # cópia com outro nome, mesmo conteúdo (hash) -> não duplica
    p_copy = _write(tmp_path / "vendas_copia.csv", p.read_text(encoding="utf-8"))
    res3 = service.import_service.import_table(business.id, p_copy, SALES_MAP, SALES_OPTS)
    assert res3["status"] == "duplicado"
    assert len(service.list_entries(business.id)) == 2
    cats = [r["category"] for r in service.list_reviews(business.id)]
    assert "arquivo_duplicado" in cats

    # outro arquivo com os mesmos registros (mesmo identificador) -> ignora repetidos
    p_other = _write(tmp_path / "vendas_outro.csv",
                     SALES_HEADERS + "05/11/2026;Venda A;100,00;Vendas;Recebido;0001\n"
                                     "07/11/2026;Venda C;50,00;Vendas;Recebido;0003\n")
    res4 = service.import_service.import_table(business.id, p_other, SALES_MAP, SALES_OPTS)
    assert res4["summary"]["inserted"] == 1
    assert res4["summary"]["skipped_duplicates"] == 1
    assert len(service.list_entries(business.id)) == 3


def test_importacao_linha_invalida_vai_para_quarentena(service, business, tmp_path):
    p = _write(tmp_path / "mista.csv",
               SALES_HEADERS + "05/11/2026;Venda OK;100,00;Vendas;Recebido;A1\n"
                                ";Sem data;50,00;Vendas;Recebido;A2\n"
                                "05/11/2026;Valor ruim;abc;Vendas;Recebido;A3\n"
                                "30/11/2026;TOTAL;999,99;;;\n")
    res = service.import_service.import_table(business.id, p, SALES_MAP, SALES_OPTS)
    assert res["summary"]["inserted"] == 1
    assert res["summary"]["invalid_rows"] == 2
    staged = service.list_staged(business.id)
    assert len(staged) == 2
    cats = {r["category"] for r in service.list_reviews(business.id)}
    assert "data_invalida" in cats
    assert "valor_divergente" in cats
    assert "total_incorreto" in cats
    # total divergente não vira lançamento
    assert len(service.list_entries(business.id)) == 1


def test_mapeamento_salvo_e_reutilizado(service, business, tmp_path):
    p = _write(tmp_path / "v.csv", SALES_HEADERS + "05/11/2026;V;10,00;Vendas;Recebido;1\n")
    service.import_service.import_table(business.id, p, SALES_MAP, SALES_OPTS, save_mapping_name="Vendas padrão")
    m = service.imports.find_mapping(business.id, "venda", "csv")
    assert m is not None
    import json
    assert json.loads(m["columns_json"])["amount"] == "Valor"


def test_previa_de_integracao_mostra_correspondencias_e_totais(service, business, tmp_path):
    p = _write(tmp_path / "base.csv", SALES_HEADERS + "05/11/2026;A;100,00;Vendas;Recebido;A1\n")
    service.import_service.import_table(business.id, p, SALES_MAP, SALES_OPTS)
    p2 = _write(tmp_path / "novo.csv", SALES_HEADERS + "05/11/2026;A;100,00;Vendas;Recebido;A1\n"
                                              "06/11/2026;B;200,00;Vendas;Recebido;A2\n")
    table = read_csv(p2)
    ip = service.import_service.integration_preview(business.id, table, SALES_MAP, SALES_OPTS)
    assert ip["incoming_valid"] == 2
    assert ip["identical_or_duplicate"] == 1
    assert ip["total_incoming_cents"] == 30000
    assert ip["existing_entries"] == 1


def test_integracao_nao_duplica_por_engano(service, business, tmp_path):
    # arquivos diferentes, registros legítimos iguais em data/valor mas com identificadores distintos
    p = _write(tmp_path / "a.csv", SALES_HEADERS + "05/11/2026;Venda do dia;100,00;Vendas;Recebido;A1\n"
                                             "05/11/2026;Venda do dia;100,00;Vendas;Recebido;A2\n")
    res = service.import_service.import_table(business.id, p, SALES_MAP, SALES_OPTS)
    assert res["summary"]["inserted"] == 2
    assert res["summary"]["skipped_duplicates"] == 0


# ------------------------------------------------------------------ PDF
def _make_pdf(path: Path, text_lines: list[str]) -> Path:
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path))
    y = 760
    for line in text_lines:
        c.drawString(60, y, line)
        y -= 20
    c.showPage()
    c.save()
    return path


def test_pdf_textual_candidatos_e_referencia_ausente(service, business, tmp_path):
    p = _make_pdf(tmp_path / "relatorio.pdf", [
        "Relatorio de outubro com vendas de R$ 3.600,00 em 31/10/2026.",
        "Conferir com extrato_bancario_ausente.pdf antes de fechar.",
    ])
    pdf = read_pdf(p)
    assert pdf.has_text is True
    assert any(c["kind"] == "valor" for c in pdf.candidate_values)
    assert any(r["reference"].lower() == "extrato_bancario_ausente.pdf" for r in pdf.references)

    res = service.import_service.import_pdf(business.id, p)
    assert res["status"] == "ok"
    assert res["summary"]["has_text"] is True
    # PDF não cria lançamentos financeiros automaticamente
    assert service.list_entries(business.id) == []
    reviews = service.list_reviews(business.id)
    missing = [r for r in reviews if r["category"] == "documento_ausente"]
    assert missing and "não localizado entre os documentos analisados" in missing[0]["found"]
    # candidatos ficam em quarentena para revisão
    staged = service.list_staged(business.id)
    assert len(staged) >= 1
    assert all(s["state"] == "pendente" for s in staged)


def test_pdf_referencia_existente_nao_e_acusada(service, business, tmp_path):
    (tmp_path / "vendas_outubro.csv").write_text("Data;Valor\n", encoding="utf-8")
    p = _make_pdf(tmp_path / "relatorio.pdf", ["Ver arquivo vendas_outubro.csv para detalhes."])
    service.import_service.import_pdf(business.id, p)
    cats = [r["category"] for r in service.list_reviews(business.id)]
    assert "documento_ausente" not in cats


def test_pdf_sem_texto_e_identificado(service, business, tmp_path):
    p = _make_pdf(tmp_path / "digitalizado.pdf", [])
    pdf = read_pdf(p)
    assert pdf.has_text is False
    res = service.import_service.import_pdf(business.id, p)
    assert res["summary"]["has_text"] is False
    reviews = service.list_reviews(business.id)
    assert any(r["category"] == "pdf_sem_texto" for r in reviews)


def test_pdf_duplicado_nao_duplica_documento(service, business, tmp_path):
    p = _make_pdf(tmp_path / "rel.pdf", ["Texto R$ 10,00"])
    service.import_service.import_pdf(business.id, p)
    res2 = service.import_service.import_pdf(business.id, p)
    assert res2["status"] == "duplicado"
    assert len(service.list_documents(business.id)) == 1


def test_quarentena_confirmada_vira_lancamento(service, business, tmp_path):
    p = _write(tmp_path / "amostra.csv",
               "Data;Descricao;Valor;Categoria;Tipo;Situacao;Codigo\n"
               "16/11/2026;Alugel;100,00;Alugel;Despesa fixa;Pago;X-1\n")
    mapping = {**SALES_MAP, "type_column": "Tipo"}
    opts = {"entry_type": "custo_variavel", "type_terms": DEFAULT_TYPE_TERMS, "date_prefer": "dmy"}
    res = service.import_service.stage_sample(business.id, p, mapping, opts, vocabulary=["Aluguel"])
    assert res["staged"] == 1
    assert service.list_entries(business.id) == []  # quarentena não entra nos indicadores
    cats = [r["category"] for r in service.list_reviews(business.id)]
    assert "erro_textual" in cats
    staged = service.list_staged(business.id)
    data = staged[0]["raw"]["data"]
    add = service.add_entry(business.id, {**data, "origin": "manual"})
    assert add["ok"] is True
    service.set_staged_state(business.id, staged[0]["id"], "confirmado")
    assert len(service.list_entries(business.id)) == 1
