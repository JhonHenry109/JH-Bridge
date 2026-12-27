"""Empresa demonstrativa Mercado Oliveira (fictícia). Criada pelo fluxo real de importação."""
from __future__ import annotations

from app.core import paths
from app.importers.mapping import DEFAULT_TYPE_TERMS
from app.services.app_service import AppService
from app.services.demo_files import build_demo_files


def demo_files_dir() -> str:
    return str(paths.demo_dir() / "Mercado_Oliveira")


def _ensure_files() -> str:
    d = demo_files_dir()
    from pathlib import Path
    p = Path(d)
    if not (p / "vendas_outubro.csv").exists():
        build_demo_files(p)
    return d


def find_demo_business(app: AppService):
    for b in app.list_businesses():
        if b.is_demo and b.name == "Mercado Oliveira":
            return b
    return None


def seed_demo(app: AppService, files_dir: str | None = None) -> dict:
    """Cria a empresa fictícia com outubro/novembro de 2026, meta e revisões controladas."""
    existing = find_demo_business(app)
    if existing:
        return {"existing": True, "business_id": existing.id, "name": existing.name}

    d = files_dir or _ensure_files()
    b = app.create_business({
        "name": "Mercado Oliveira",
        "business_what": "Mercado de bairro (mercearia)",
        "time_in_business": "3 anos",
        "team": "2 pessoas (o dono e um ajudante)",
        "how_records": "Caderno e planilhas",
        "main_concern": "Caixa apertado no fim do mês",
        "main_goal": "Aumentar o faturamento sem perder o controle dos gastos",
        "onboarding_mode": "poucos",
        "is_demo": True,
    })
    bid = b.id

    sales_mapping = {"date": "Data", "amount": "Valor", "description": "Descricao",
                     "category": "Categoria", "reference_id": "Codigo", "status": "Situacao"}
    expense_mapping = {**sales_mapping, "type_column": "Tipo"}

    results = {}
    results["vendas_out"] = app.import_service.import_table(
        bid, f"{d}/vendas_outubro.csv", sales_mapping,
        {"entry_type": "venda", "default_category": "Vendas", "date_prefer": "dmy"},
        save_mapping_name="Vendas (planilha padrão)",
    )
    results["vendas_nov"] = app.import_service.import_table(
        bid, f"{d}/vendas_novembro.csv", sales_mapping,
        {"entry_type": "venda", "default_category": "Vendas", "date_prefer": "dmy"},
    )
    results["despesas_out"] = app.import_service.import_table(
        bid, f"{d}/despesas_outubro.csv", expense_mapping,
        {"entry_type": "custo_variavel", "type_terms": DEFAULT_TYPE_TERMS, "date_prefer": "dmy"},
        save_mapping_name="Despesas (planilha padrão)",
    )
    results["despesas_nov"] = app.import_service.import_table(
        bid, f"{d}/despesas_novembro.csv", expense_mapping,
        {"entry_type": "custo_variavel", "type_terms": DEFAULT_TYPE_TERMS, "date_prefer": "dmy"},
    )
    results["copia"] = app.import_service.import_table(
        bid, f"{d}/vendas_outubro_copia.csv", sales_mapping,
        {"entry_type": "venda", "default_category": "Vendas", "date_prefer": "dmy"},
    )
    results["amostra"] = app.import_service.stage_sample(
        bid, f"{d}/amostra_inconsistente.csv", expense_mapping,
        {"entry_type": "custo_variavel", "type_terms": DEFAULT_TYPE_TERMS, "date_prefer": "dmy"},
        vocabulary=["Aluguel", "Energia elétrica", "Internet", "Ajudante", "Mercadorias", "Vendas"],
    )
    results["pdf"] = app.import_service.import_pdf(bid, f"{d}/relatorio_outubro_2026.pdf")
    results["goal"] = app.create_goal(bid, {
        "goal_type": "aumentar_faturamento",
        "title": "Faturar R$ 5.000 em dezembro",
        "target_value_cents": 500000,
        "start_date": "2026-12-01",
        "end_date": "2026-12-31",
        "note": "Meta de demonstração. O faturamento de novembro é referência, não progresso.",
    })
    app.run_validation(bid)
    return {"existing": False, "business_id": bid, "name": b.name, "results": results}
