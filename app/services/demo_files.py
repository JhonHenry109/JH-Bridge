"""Gera os arquivos fictícios da empresa demonstrativa Mercado Oliveira.

Todos os dados são fictícios e existem apenas para demonstração e testes.
"""
from __future__ import annotations

from pathlib import Path


def _fmt(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


def build_demo_files(target_dir: str | Path) -> Path:
    target = Path(target_dir)
    target.mkdir(parents=True, exist_ok=True)

    # ---------------- vendas outubro (36 x 100 = 3600) ----------------
    lines = ["Data;Descricao;Valor;Categoria;Situacao;Codigo"]
    for i in range(36):
        day = 1 + int(i * 30 / 36)
        lines.append(f"{day:02d}/10/2026;Vendas do dia;100,00;Vendas;Recebido;V-2026-10-{i+1:03d}")
    out_oct = target / "vendas_outubro.csv"
    out_oct.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # cópia idêntica (mesmo hash) para testar duplicidade de arquivo
    (target / "vendas_outubro_copia.csv").write_bytes(out_oct.read_bytes())

    # ---------------- vendas novembro (40 x 100 = 4000, UTF-8 BOM) ----------------
    lines = ["Data;Descricao;Valor;Categoria;Situacao;Codigo"]
    for i in range(40):
        day = 1 + int(i * 29 / 40)
        lines.append(f"{day:02d}/11/2026;Vendas do dia;100,00;Vendas;Recebido;V-2026-11-{i+1:03d}")
    (target / "vendas_novembro.csv").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")

    # ---------------- despesas outubro (CP1252): 2160 variáveis + 1140 fixas = 3300 ----------------
    lines = ["Data;Descricao;Valor;Categoria;Tipo;Situacao;Codigo"]
    for i in range(18):
        day = 2 + i
        lines.append(f"{day:02d}/10/2026;Compra de mercadorias;120,00;Mercadorias;Custo variável;Pago;C-2026-10-{i+1:03d}")
    lines += [
        "05/10/2026;Aluguel do ponto;700,00;Aluguel;Despesa fixa;Pago;F-2026-10-001",
        "10/10/2026;Energia elétrica;180,00;Energia elétrica;Despesa fixa;Pago;F-2026-10-002",
        "15/10/2026;Internet;110,00;Internet;Despesa fixa;Pago;F-2026-10-003",
        "20/10/2026;Ajudante;150,00;Ajudante;Despesa fixa;Pago;F-2026-10-004",
    ]
    (target / "despesas_outubro.csv").write_bytes(("\n".join(lines) + "\n").encode("cp1252"))

    # ---------------- despesas novembro (UTF-8 BOM): 2400 variáveis + 1200 fixas = 3600 ----------------
    lines = ["Data;Descricao;Valor;Categoria;Tipo;Situacao;Codigo"]
    for i in range(24):
        day = 1 + i
        lines.append(f"{day:02d}/11/2026;Compra de mercadorias;100,00;Mercadorias;Custo variável;Pago;C-2026-11-{i+1:03d}")
    lines += [
        "05/11/2026;Aluguel do ponto;700,00;Aluguel;Despesa fixa;Pago;F-2026-11-001",
        "10/11/2026;Energia elétrica;200,00;Energia elétrica;Despesa fixa;Pago;F-2026-11-002",
        "15/11/2026;Internet;110,00;Internet;Despesa fixa;Pago;F-2026-11-003",
        "20/11/2026;Ajudante;190,00;Ajudante;Despesa fixa;Pago;F-2026-11-004",
    ]
    (target / "despesas_novembro.csv").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")

    # ---------------- amostra com inconsistências controladas (fica em quarentena) ----------------
    sample = [
        "Data;Descricao;Valor;Categoria;Tipo;Situacao;Codigo",
        ";Compra sem data;50,00;Mercadorias;Custo variável;Pago;X-001",
        "32/13/2026;Data impossível;40,00;Mercadorias;Custo variável;Pago;X-002",
        "15/11/2026;Valor inválido;abc;Mercadorias;Custo variável;Pago;X-003",
        "16/11/2026;Alugel;100,00;Alugel;Despesa fixa;Pago;X-004",
        "18/11/2026;Mercadoria repetida;100,00;Mercadorias;Custo variável;Pago;X-005",
        "18/11/2026;Mercadoria repetida;100,00;Mercadorias;Custo variável;Pago;X-005",
        "30/11/2026;TOTAL;999,99;;;Pago;X-999",
    ]
    (target / "amostra_inconsistente.csv").write_text("\n".join(sample) + "\n", encoding="utf-8")

    # ---------------- relatório textual em PDF ----------------
    _build_pdf_report(target / "relatorio_outubro_2026.pdf")

    (target / "LEIA-ME_DADOS_FICTICIOS.txt").write_text(
        "ARQUIVOS DE DEMONSTRAÇÃO — MERCADO OLIVEIRA (EMPRESA FICTÍCIA)\n\n"
        "Nenhum dado real foi usado. Os arquivos existem para testar o JH Bridge:\n\n"
        "- vendas_outubro.csv: 36 vendas de R$ 100,00 = R$ 3.600,00 de faturamento.\n"
        "- vendas_novembro.csv: 40 vendas de R$ 100,00 = R$ 4.000,00 de faturamento.\n"
        "- despesas_outubro.csv: R$ 2.160,00 de custos variáveis + R$ 1.140,00 de despesas fixas.\n"
        "- despesas_novembro.csv: R$ 2.400,00 de custos variáveis + R$ 1.200,00 de despesas fixas.\n"
        "- vendas_outubro_copia.csv: cópia idêntica de vendas_outubro.csv (teste de arquivo duplicado).\n"
        "- amostra_inconsistente.csv: linhas com data ausente, data impossível, valor inválido,\n"
        "  grafia 'Alugel', identificador repetido e total divergente. Fica em quarentena e não\n"
        "  entra nos indicadores.\n"
        "- relatorio_outubro_2026.pdf: relatório textual que cita 'extrato_bancario_outubro_2026.pdf',\n"
        "  um documento que NÃO existe na pasta (teste de documento ausente).\n",
        encoding="utf-8",
    )
    return target


def _build_pdf_report(path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    styles = getSampleStyleSheet()
    story = [
        Paragraph("Relatório gerencial - Outubro de 2026", styles["Title"]),
        Paragraph("Mercado Oliveira - empresa fictícia de demonstração", styles["Normal"]),
        Spacer(1, 12),
        Paragraph(
            "Resumo do mês: as vendas somaram R$ 3.600,00; os custos variáveis somaram R$ 2.160,00; "
            "as despesas fixas somaram R$ 1.140,00; o resultado operacional estimado foi de R$ 300,00. "
            "Este texto é apenas uma evidência documental e não cria lançamentos automaticamente.",
            styles["Normal"],
        ),
        Spacer(1, 12),
        Paragraph(
            "Documento de apoio: extrato_bancario_outubro_2026.pdf (conferência dos recebimentos).",
            styles["Normal"],
        ),
        Paragraph("Arquivo de controle: vendas_outubro.csv.", styles["Normal"]),
        Spacer(1, 12),
        Paragraph("Emitido em 31/10/2026. Dados fictícios.", styles["Normal"]),
    ]
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm)
    doc.build(story)
