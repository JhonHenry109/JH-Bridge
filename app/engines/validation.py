"""Validação de lançamentos e geração de itens de revisão."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from rapidfuzz import fuzz, process

from app.core.constants import ENTRY_TYPES, STATUS_OPTIONS
from app.core.money import format_brl, parse_date
from app.models.entities import Entry

_AMOUNT_LIMIT = 100_000_000_000  # R$ 1 bilhão em centavos: limite de sanidade


def validate_entry_fields(data: dict) -> list[str]:
    """Validação de campos de um lançamento. Retorna lista de erros compreensíveis."""
    errors: list[str] = []
    raw_date = data.get("entry_date") or data.get("date")
    d, ambiguous = parse_date(raw_date)
    if not raw_date:
        errors.append("Informe a data do lançamento.")
    elif d is None:
        errors.append(f"Data inválida: {raw_date!r}. Use o formato DD/MM/AAAA.")
    if d is not None and d > date.today().replace(year=date.today().year + 5):
        errors.append("A data está muito no futuro. Confira o ano.")
    amount = data.get("amount_cents")
    if amount is None:
        errors.append("Informe o valor.")
    elif not isinstance(amount, int):
        errors.append("Valor inválido.")
    elif abs(amount) > _AMOUNT_LIMIT:
        errors.append("Valor acima do limite permitido (R$ 1 bilhão).")
    etype = data.get("entry_type")
    if etype not in ENTRY_TYPES:
        errors.append("Escolha o tipo do lançamento.")
    status = data.get("status")
    if etype in STATUS_OPTIONS and status and status not in STATUS_OPTIONS[etype]:
        errors.append("Situação inválida para este tipo de lançamento.")
    desc = (data.get("description") or "").strip()
    if len(desc) > 300:
        errors.append("A descrição é muito longa (máximo 300 caracteres).")
    return errors


def find_duplicate_groups(entries: list[Entry]) -> list[list[Entry]]:
    """Agrupa lançamentos iguais (mesma data, valor, tipo, descrição, categoria). Nunca remove sozinho."""
    groups: dict[tuple, list[Entry]] = {}
    for e in entries:
        if e.deleted_at is not None:
            continue
        key = (e.entry_date, e.amount_cents, e.entry_type, e.description.strip().lower(), e.category.strip().lower())
        groups.setdefault(key, []).append(e)
    return [g for g in groups.values() if len(g) > 1]


def suggest_category(name: str, vocabulary: list[str], threshold: int = 82) -> str | None:
    """Sugere categoria parecida (RapidFuzz). Apenas sugere; o usuário revisa."""
    if not name or not vocabulary:
        return None
    clean = re.sub(r"\s+", " ", name).strip()
    if clean in vocabulary:
        return None
    match = process.extractOne(clean, vocabulary, scorer=fuzz.WRatio, score_cutoff=threshold)
    if not match:
        return None
    candidate, score, _ = match
    # só sugere se as palavras não forem exatamente iguais (evita acento/maiúscula apenas)
    if candidate.lower() == clean.lower():
        return None
    return candidate


def check_total(declared_cents: int | None, items: list[int]) -> bool | None:
    """Verifica se a soma dos itens bate com o total declarado. None = não há total declarado."""
    if declared_cents is None:
        return None
    return sum(items) == declared_cents


def amount_text_issues(text: str) -> list[str]:
    issues = []
    if not text:
        return issues
    if "  " in text:
        issues.append("Espaços extras")
    if text != text.strip():
        issues.append("Espaços no início ou no fim")
    if text and text[0].islower() and not re.match(r"^[a-z]{2,}\d", text):
        issues.append("Início em minúscula")
    return issues
