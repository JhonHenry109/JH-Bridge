"""Sugestão de mapeamento de colunas e normalização de linhas.

A similaridade de nomes serve apenas para SUGERIR. O usuário confirma ou altera.
"""
from __future__ import annotations

import re

from rapidfuzz import fuzz, process

from app.core.constants import DEFAULT_STATUS, ENTRY_TYPES
from app.core.money import parse_date, parse_money
from app.importers.detectors import strip_accents

# Campos de destino do mapeamento
TARGET_FIELDS: list[tuple[str, str, bool]] = [
    # (chave, rótulo, obrigatório)
    ("date", "Data", True),
    ("amount", "Valor", True),
    ("description", "Descrição", False),
    ("category", "Categoria", False),
    ("reference_id", "Identificador da transação", False),
    ("status", "Situação do pagamento", False),
    ("due_date", "Data de vencimento", False),
    ("settled_date", "Data de recebimento/pagamento", False),
]

SYNONYMS: dict[str, list[str]] = {
    "date": ["data", "data venda", "dt", "dt mov", "data movimento", "data lancamento", "date",
             "data compra", "data da venda", "data da despesa", "data pagamento", "emissao"],
    "amount": ["valor", "vlr", "valor total", "vlr total", "total", "montante", "preco",
               "valor venda", "valor da venda", "valor pago", "valor despesa", "amount", "value", "valor r"],
    "description": ["descricao", "desc", "historico", "produto", "item", "nome", "lancamento",
                    "detalhe", "detalhes", "descricao do produto", "servico", "fornecedor", "description"],
    "category": ["categoria", "cat", "classificacao", "grupo", "tipo gasto", "tipo de despesa",
                 "plano de contas", "category", "segmento"],
    "reference_id": ["id", "codigo", "cod", "cod trans", "codigo transacao", "numero", "nf",
                     "nota", "documento", "referencia", "ref", "identificador", "id transacao", "codigo da venda"],
    "status": ["situacao", "status", "situacao pagamento", "pago", "recebido", "situacao do pagamento"],
    "due_date": ["vencimento", "data vencimento", "dt venc", "data de vencimento", "due date"],
    "settled_date": ["data pagamento", "data recebimento", "dt pagamento", "pagamento", "recebimento",
                     "data baixa", "baixa", "data de pagamento", "data de recebimento"],
}

_KIND_WORDS = {
    "venda": ("venda", "vendas", "faturamento", "receita"),
    "despesa": ("despesa", "despesas", "gasto", "gastos", "custo", "custos", "pagar"),
}


def _norm(text: str) -> str:
    s = strip_accents(str(text or "")).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def suggest_mapping(headers: list[str]) -> tuple[dict, dict]:
    """Sugere mapeamento {campo: coluna} e pontuação de confiança {campo: 0..100}."""
    norm_headers = {h: _norm(h) for h in headers}
    mapping: dict[str, str] = {}
    scores: dict[str, int] = {}
    used: set[str] = set()
    for field_key, _label, _req in TARGET_FIELDS:
        best_h, best_score = None, 0
        for h in headers:
            if h in used:
                continue
            nh = norm_headers[h]
            score = 0
            for syn in SYNONYMS[field_key]:
                ns = _norm(syn)
                if not ns:
                    continue
                if nh == ns:
                    score = max(score, 100)
                elif nh.startswith(ns) or ns.startswith(nh):
                    score = max(score, 88)
                else:
                    score = max(score, int(fuzz.ratio(nh, ns)))
            if score > best_score:
                best_h, best_score = h, score
        if best_h and best_score >= 72:
            mapping[field_key] = best_h
            scores[field_key] = best_score
            used.add(best_h)
    return mapping, scores


def guess_document_kind(filename: str) -> str:
    """Sugere se o arquivo é de vendas ou de despesas, apenas pelo nome."""
    n = _norm(filename)
    for kind, words in _KIND_WORDS.items():
        if any(w in n for w in words):
            return kind
    return ""


def normalize_status_for_type(raw_status: str, entry_type: str, default: str | None = None) -> str:
    s = _norm(raw_status)
    from app.core.constants import STATUS_OPTIONS
    allowed = STATUS_OPTIONS.get(entry_type, [])
    mapping_words = {
        "recebido": ["recebido", "recebida", "pago", "paga", "realizado", "ok", "sim", "concluido", "liquidado"],
        "pago": ["pago", "paga", "recebido", "realizado", "ok", "sim", "concluido", "liquidado"],
        "a_receber": ["a receber", "receber", "pendente", "em aberto", "nao recebido", "nao pago"],
        "a_pagar": ["a pagar", "pagar", "pendente", "em aberto", "nao pago", "nao recebido"],
        "previsto": ["previsto", "futuro"],
        "cancelado": ["cancelado", "cancelada", "estornado"],
        "realizado": ["realizado", "realizada", "ok", "sim", "concluido"],
    }
    if not s:
        return default or DEFAULT_STATUS.get(entry_type, "realizado")
    for canon, words in mapping_words.items():
        if canon in allowed and any(w == s or w in s for w in words):
            if s in {"nao pago", "nao recebido"} and canon in {"recebido", "pago", "realizado"}:
                continue
            if s in {"recebido", "pago"} and canon not in allowed:
                # venda marcada como "pago" -> recebido
                for alt in ("recebido", "realizado"):
                    if alt in allowed:
                        return alt
            return canon
    return default or DEFAULT_STATUS.get(entry_type, "realizado")


def map_row(row: dict, mapping: dict, options: dict) -> dict:
    """Transforma uma linha bruta (dict coluna->texto) em dados normalizados.

    options:
      entry_type: tipo fixo (ex.: 'venda', 'despesa_fixa') quando não há coluna de tipo
      type_terms: {termo: entry_type} para reconhecer o tipo pela descrição/categoria
      default_category: categoria quando não há coluna
      date_prefer: 'dmy' (padrão) ou 'mdy'
    Retorna {'ok': bool, 'data': {...}, 'errors': [...], 'warnings': [...]}
    """
    errors: list[str] = []
    warnings: list[str] = []
    date_prefer = options.get("date_prefer", "dmy")

    raw_date = row.get(mapping.get("date", ""), "") if mapping.get("date") else ""
    d, ambiguous = parse_date(raw_date, prefer=date_prefer)
    if d is None:
        errors.append(f"Data inválida ou ausente: “{raw_date}”.")
    elif ambiguous:
        warnings.append(f"Data ambígua interpretada como DD/MM/AAAA: “{raw_date}”.")

    raw_amount = row.get(mapping.get("amount", ""), "") if mapping.get("amount") else ""
    amount_cents = None
    try:
        amount_cents = parse_money(raw_amount)
    except ValueError:
        errors.append(f"Valor inválido: “{raw_amount}”.")
    if amount_cents is None and not any("Valor" in e for e in errors):
        errors.append("Valor ausente.")
    if amount_cents is not None and amount_cents == 0:
        errors.append("Valor igual a zero.")

    description = str(row.get(mapping.get("description", ""), "") or "").strip() if mapping.get("description") else ""
    category = str(row.get(mapping.get("category", ""), "") or "").strip() if mapping.get("category") else ""
    if not category:
        category = options.get("default_category", "") or ""
    reference_id = str(row.get(mapping.get("reference_id", ""), "") or "").strip() if mapping.get("reference_id") else ""
    if not reference_id:
        reference_id = None

    entry_type = options.get("entry_type", "venda")
    # se o usuário mapeou uma coluna de tipo
    if mapping.get("type_column"):
        raw_type = str(row.get(mapping["type_column"], "") or "").strip()
        if raw_type:
            terms = options.get("type_terms", {})
            resolved = resolve_type_term(raw_type, terms)
            if (not resolved or resolved == "outra_despesa") and category:
                # planilhas como "Tipo=Despesa + Categoria=Fixa/Variável"
                combined = resolve_type_term(f"{raw_type} {category}", terms)
                if combined:
                    resolved = combined
            if resolved:
                entry_type = resolved
            else:
                warnings.append(f"Tipo não reconhecido: “{raw_type}”. Usado o tipo padrão.")
    elif options.get("type_terms"):
        hay = f"{category} {description}".lower()
        resolved = resolve_type_term(hay, options["type_terms"])
        if resolved:
            entry_type = resolved

    if entry_type not in ENTRY_TYPES:
        errors.append(f"Tipo de lançamento inválido: {entry_type}.")

    raw_status = ""
    if mapping.get("status"):
        raw_status = str(row.get(mapping["status"], "") or "")
    status = normalize_status_for_type(raw_status, entry_type)

    due_raw = str(row.get(mapping.get("due_date", ""), "") or "") if mapping.get("due_date") else ""
    due_date, _ = parse_date(due_raw, prefer=date_prefer) if due_raw else (None, False)
    settled_raw = str(row.get(mapping.get("settled_date", ""), "") or "") if mapping.get("settled_date") else ""
    settled_date, _ = parse_date(settled_raw, prefer=date_prefer) if settled_raw else (None, False)

    # venda/despesa marcada como a_receber/a_pagar sem data de baixa: mantém
    if status == "recebido" and entry_type in {"venda", "receita"} and settled_date is None:
        settled_date = d
    if status == "pago" and entry_type in {"custo_variavel", "despesa_fixa", "outra_despesa", "imposto"} and settled_date is None:
        settled_date = d

    if entry_type in {"aporte", "emprestimo", "retirada", "saldo_inicial", "entrada_caixa", "saida_caixa"} \
            and not category:
        category = ENTRY_TYPES.get(entry_type, "")

    return {
        "ok": len(errors) == 0,
        "data": {
            "entry_date": d.isoformat() if d else None,
            "description": description,
            "amount_cents": amount_cents,
            "entry_type": entry_type,
            "category": category,
            "status": status,
            "due_date": due_date.isoformat() if due_date else None,
            "settled_date": settled_date.isoformat() if settled_date else None,
            "reference_id": reference_id,
            "original_value": str(raw_amount),
        },
        "errors": errors,
        "warnings": warnings,
    }


def resolve_type_term(text: str, type_terms: dict[str, str]) -> str | None:
    if not type_terms:
        return None
    t = _norm(text)
    best = None
    best_len = 0
    for term, etype in type_terms.items():
        nt = _norm(term)
        if nt and nt in t and len(nt) > best_len:
            best, best_len = etype, len(nt)
    return best


DEFAULT_TYPE_TERMS = {
    "venda": "venda", "vendas": "venda", "faturamento": "venda",
    "receita": "receita", "servico": "receita", "serviços": "receita",
    "custo variavel": "custo_variavel", "custo variável": "custo_variavel", "mercadoria": "custo_variavel",
    "mercadorias": "custo_variavel", "insumo": "custo_variavel", "insumos": "custo_variavel",
    "cmv": "custo_variavel", "fornecedor": "custo_variavel", "compra": "custo_variavel",
    "despesa fixa": "despesa_fixa", "fixa": "despesa_fixa", "fixo": "despesa_fixa",
    "despesa variavel": "custo_variavel", "despesa variável": "custo_variavel",
    "variavel": "custo_variavel", "variável": "custo_variavel",
    "despesa": "outra_despesa",
    "aluguel": "despesa_fixa", "energia": "despesa_fixa", "internet": "despesa_fixa", "salario": "despesa_fixa",
    "outra despesa": "outra_despesa", "outras": "outra_despesa",
    "imposto": "imposto", "impostos": "imposto", "das": "imposto", "taxa": "outra_despesa",
    "retirada": "retirada", "retirada pessoal": "retirada", "pessoal": "retirada",
    "aporte": "aporte", "emprestimo": "emprestimo", "empréstimo": "emprestimo",
    "conta a receber": "conta_receber", "conta a pagar": "conta_pagar",
    "entrada de caixa": "entrada_caixa", "saida de caixa": "saida_caixa", "saída de caixa": "saida_caixa",
    "saldo inicial": "saldo_inicial",
}
