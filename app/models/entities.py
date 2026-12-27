"""Modelos simples (dataclasses) usados pelos motores e serviços."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class Business:
    id: int = 0
    name: str = ""
    business_what: str = ""
    time_in_business: str = ""
    team: str = ""
    how_records: str = ""
    main_concern: str = ""
    main_goal: str = ""
    onboarding_mode: str = ""
    is_demo: bool = False
    created_at: str = ""

    @classmethod
    def from_row(cls, row) -> "Business":
        d = dict(row)
        d["is_demo"] = bool(d.get("is_demo"))
        fields = {k: d.get(k) for k in cls.__dataclass_fields__ if k in d}
        return cls(**fields)


@dataclass
class Entry:
    id: int = 0
    business_id: int = 0
    entry_date: str = ""
    description: str = ""
    amount_cents: int = 0
    entry_type: str = "venda"
    category: str = ""
    status: str = "recebido"
    due_date: str | None = None
    settled_date: str | None = None
    origin: str = "manual"
    reference_id: str | None = None
    document_id: int | None = None
    source_row: int | None = None
    source_page: int | None = None
    source_field: str | None = None
    original_value: str | None = None
    confidence: str = "confirmado"
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""
    deleted_at: str | None = None

    @classmethod
    def from_row(cls, row) -> "Entry":
        d = dict(row)
        fields = {k: d.get(k) for k in cls.__dataclass_fields__ if k in d}
        return cls(**fields)


@dataclass
class Goal:
    id: int = 0
    business_id: int = 0
    goal_type: str = "aumentar_faturamento"
    title: str = ""
    target_value_cents: int | None = None
    start_date: str = ""
    end_date: str = ""
    note: str = ""
    status: str = "ativa"
    created_at: str = ""

    @classmethod
    def from_row(cls, row) -> "Goal":
        d = dict(row)
        fields = {k: d.get(k) for k in cls.__dataclass_fields__ if k in d}
        return cls(**fields)


def row_to_dict(row) -> dict[str, Any]:
    return dict(row) if row is not None else {}


def as_jsonable(obj: Any) -> Any:
    if hasattr(obj, "__dataclass_fields__"):
        return asdict(obj)
    return obj
