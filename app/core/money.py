"""Dinheiro, datas e formatação brasileira.

Internamente todo valor monetário é guardado em centavos (int).
Cálculos de margem, percentual e divisão usam Decimal.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")


def to_decimal(cents: int | None) -> Decimal | None:
    if cents is None:
        return None
    return (Decimal(int(cents)) / Decimal(100)).quantize(CENT)


def to_cents(value: Decimal | int | float | str) -> int:
    """Converte um valor em reais para centavos, arredondando meio para cima."""
    if isinstance(value, int):
        return value * 100
    try:
        d = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"Valor inválido: {value!r}")
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def money_to_decimal(cents: int) -> Decimal:
    return (Decimal(int(cents)) / Decimal(100)).quantize(CENT)


def format_brl(cents: int | None, show_sign: bool = False) -> str:
    """Formata centavos como R$ 1.234,56 (ou '-' quando ausente)."""
    if cents is None:
        return "—"
    cents = int(cents)
    neg = cents < 0
    n = abs(cents)
    reais, cent = divmod(n, 100)
    s = f"{reais:,}".replace(",", ".")
    out = f"R$ {s},{cent:02d}"
    if neg:
        return f"-{out}"
    if show_sign and cents > 0:
        return f"+{out}"
    return out


def format_percent(value: Decimal | float | None, decimals: int = 1) -> str:
    if value is None:
        return "—"
    q = Decimal(10) ** -decimals
    d = Decimal(str(value)).quantize(q, rounding=ROUND_HALF_UP)
    s = f"{d:.{decimals}f}".replace(".", ",")
    return f"{s}%"


def format_decimal(value: Decimal | float | None, decimals: int = 2) -> str:
    if value is None:
        return "—"
    q = Decimal(10) ** -decimals
    d = Decimal(str(value)).quantize(q, rounding=ROUND_HALF_UP)
    return f"{d:.{decimals}f}".replace(".", ",")


_MONEY_RE = re.compile(r"^\s*(R\$)?\s*([+-]?)\s*([0-9.\s]+)(?:,([0-9]{1,2}))?\s*$")


def parse_money(text: str | int | float | Decimal | None) -> int | None:
    """Interpreta texto monetário brasileiro ou internacional e retorna centavos.

    Aceita: "R$ 1.234,56", "1234,56", "-50,00", "1.234", "1234.56", "(50,00)".
    Retorna None se vazio; levanta ValueError se inválido.
    """
    if text is None:
        return None
    if isinstance(text, bool):
        raise ValueError("Valor inválido")
    if isinstance(text, int):
        return text * 100
    if isinstance(text, float):
        if text != text:  # NaN
            raise ValueError("Valor inválido")
        return to_cents(Decimal(str(text)))
    if isinstance(text, Decimal):
        return to_cents(text)
    raw = str(text).strip()
    if raw == "" or raw in {"-", "—", "N/D", "n/d"}:
        return None
    s = raw.replace("\u00a0", " ").strip()
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg = True
        s = s[1:-1].strip()
    s = re.sub(r"^R\$\s*", "", s, flags=re.IGNORECASE).strip()
    if s.startswith("-"):
        neg = not neg
        s = s[1:].strip()
    elif s.startswith("+"):
        s = s[1:].strip()
    s = s.replace(" ", "")
    if s == "":
        raise ValueError(f"Valor inválido: {text!r}")
    # Decide separador decimal
    if "," in s and "." in s:
        # o último separador é o decimal
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts) == 2 and len(parts[1]) <= 2:
            s = parts[0].replace(".", "") + "." + parts[1]
        else:
            # vírgula como milhar (formato en)
            s = s.replace(",", "")
    elif "." in s:
        parts = s.split(".")
        if len(parts) > 2:
            # 1.234.567 -> milhar
            s = "".join(parts)
        elif len(parts) == 2 and len(parts[1]) == 3 and len(parts[0]) <= 3 and parts[0] != "0":
            # "1.234" ambíguo: tratado como milhar brasileiro (documentado)
            s = "".join(parts)
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"Valor inválido: {text!r}")
    if neg:
        d = -d
    return to_cents(d)


_DATE_FORMATS = [
    ("%d/%m/%Y", "dmy"),
    ("%d/%m/%y", "dmy"),
    ("%d-%m-%Y", "dmy"),
    ("%Y-%m-%d", "ymd"),
    ("%d.%m.%Y", "dmy"),
]


def parse_date(value: str | date | datetime | None, prefer: str = "dmy") -> tuple[date | None, bool]:
    """Retorna (data, ambigua).

    Datas no formato DD/MM/AAAA com dia e mês <= 12 são consideradas ambíguas
    (poderiam ser MM/DD/AAAA). O chamador deve confirmar o formato.
    """
    if value is None:
        return None, False
    if isinstance(value, datetime):
        return value.date(), False
    if isinstance(value, date):
        return value, False
    raw = str(value).strip()
    if raw == "":
        return None, False
    # remove hora
    raw = re.split(r"[ T]", raw)[0]
    for fmt, kind in _DATE_FORMATS:
        try:
            d = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        if kind == "dmy" and fmt != "%Y-%m-%d":
            parts = re.split(r"[/.-]", raw)
            if len(parts) == 3 and len(parts[2]) == 4:
                a, b = int(parts[0]), int(parts[1])
                ambiguous = a <= 12 and b <= 12 and a != b
            else:
                ambiguous = False
            if prefer == "mdy" and a <= 12:
                # swap when mdy requested and valid
                if b <= 12 and a <= 12:
                    try:
                        d2 = datetime(d.year, a, b)
                        return d2.date(), ambiguous
                    except ValueError:
                        pass
            return d.date(), ambiguous
        return d.date(), False
    return None, False


def iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def format_date_br(iso_str: str | None) -> str:
    if not iso_str:
        return "—"
    try:
        d = date.fromisoformat(iso_str[:10])
    except ValueError:
        return iso_str
    return d.strftime("%d/%m/%Y")


def month_range(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    if month == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month + 1, 1)
    return start, end


def add_months(d: date, months: int) -> date:
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    return date(y, m, 1)
