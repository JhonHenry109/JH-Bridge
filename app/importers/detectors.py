"""Leitura de arquivos: hash, detecção de tipo, CSV, XLSX e PDF textual."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

MAX_FILE_BYTES = 50 * 1024 * 1024  # 50 MB

PHOTO_TYPES = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP", ".bmp": "BMP"}
KIND_BY_EXT = {".csv": "csv", ".xlsx": "xlsx", ".xlsm": "xlsx", ".pdf": "pdf", ".json": "json", ".txt": "txt"}
KIND_BY_EXT.update(dict.fromkeys(PHOTO_TYPES, "foto"))


class ImportErrorSafe(Exception):
    """Erro de importação com mensagem para o usuário."""


@dataclass
class TableData:
    headers: list[str]
    rows: list[list[str]]
    sheet: str = ""
    sheet_names: list[str] = field(default_factory=list)
    encoding: str = ""
    delimiter: str = ""
    warnings: list[str] = field(default_factory=list)

    @property
    def row_count(self) -> int:
        return len(self.rows)


@dataclass
class PdfData:
    pages: list[dict]           # [{"page": 1, "text": "..."}]
    has_text: bool
    candidate_values: list[dict] = field(default_factory=list)
    references: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_kind(path: str | Path) -> str | None:
    return KIND_BY_EXT.get(Path(path).suffix.lower())


def check_file_size(path: Path) -> None:
    if not path.exists():
        raise ImportErrorSafe("Arquivo não encontrado.")
    if not path.is_file():
        raise ImportErrorSafe("O caminho selecionado não é um arquivo.")
    size = path.stat().st_size
    if size == 0:
        raise ImportErrorSafe("O arquivo está vazio.")
    if size > MAX_FILE_BYTES:
        raise ImportErrorSafe("O arquivo passa de 50 MB. Separe em partes menores.")


def _decode_bytes(raw: bytes) -> tuple[str, str]:
    if raw.startswith(b"\xef\xbb\xbf"):
        try:
            return raw.decode("utf-8-sig"), "utf-8-sig"
        except UnicodeDecodeError:
            pass
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("cp1252"), "cp1252"
    except UnicodeDecodeError:
        return raw.decode("latin-1"), "latin-1"


def _sniff_delimiter(text: str) -> str:
    sample_lines = [ln for ln in text.splitlines() if ln.strip()][:10]
    sample = "\n".join(sample_lines)
    best, best_score = ";", -1
    for delim in [";", ",", "\t", "|"]:
        try:
            rows = list(csv.reader(io.StringIO(sample), delimiter=delim))
        except csv.Error:
            continue
        if not rows:
            continue
        counts = [len(r) for r in rows if r]
        if not counts:
            continue
        # prefere delimitador com mais colunas consistentes
        consistent = sum(1 for c in counts if c == counts[0])
        score = (counts[0] if counts[0] > 1 else 0) * 10 + consistent
        if score > best_score:
            best, best_score = delim, score
    return best


def read_csv(path: str | Path) -> TableData:
    path = Path(path)
    check_file_size(path)
    raw = path.read_bytes()
    if b"\x00" in raw[:2048]:
        raise ImportErrorSafe("O arquivo não parece ser um CSV de texto.")
    text, encoding = _decode_bytes(raw)
    if not text.strip():
        raise ImportErrorSafe("O arquivo CSV está vazio ou só tem espaços.")
    delimiter = _sniff_delimiter(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows = [r for r in reader]
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if not rows:
        raise ImportErrorSafe("O arquivo CSV está vazio.")
    headers = [str(h).strip() for h in rows[0]]
    data_rows = [[("" if c is None else str(c)) for c in r] for r in rows[1:]]
    warnings = []
    if len(headers) < 2:
        warnings.append("A primeira linha tem apenas uma coluna. Verifique o separador do arquivo.")
    if len(headers) != len(set(headers)):
        warnings.append("Há nomes de coluna repetidos no cabeçalho.")
    return TableData(headers=headers, rows=data_rows, encoding=encoding, delimiter=delimiter, warnings=warnings)


def read_xlsx(path: str | Path, sheet_name: str | None = None) -> TableData:
    path = Path(path)
    check_file_size(path)
    try:
        import openpyxl
    except ImportError:
        raise ImportErrorSafe("Leitura de XLSX indisponível neste ambiente.")
    try:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    except Exception as exc:  # arquivo corrompido ou não-XLSX
        raise ImportErrorSafe(f"Não foi possível abrir a planilha: {type(exc).__name__}")
    try:
        names = list(wb.sheetnames)
        target = sheet_name if sheet_name in names else (names[0] if names else None)
        if target is None:
            raise ImportErrorSafe("A planilha não tem abas.")
        ws = wb[target]
        raw_rows = []
        for row in ws.iter_rows(values_only=True):
            raw_rows.append(list(row))
    finally:
        wb.close()

    # detecta fórmulas sem valor calculado (lendo sem data_only e comparando com a leitura data_only)
    warnings: list[str] = []
    formula_cells: list[str] = []
    try:
        wb2 = openpyxl.load_workbook(str(path), read_only=True, data_only=False)
        ws2 = wb2[target]
        checked = 0
        for r_idx, row in enumerate(ws2.iter_rows(values_only=True), start=1):
            if checked > 5000:
                break
            for c_idx, val in enumerate(row, start=1):
                checked += 1
                if isinstance(val, str) and val.startswith("="):
                    calc = None
                    if r_idx - 1 < len(raw_rows) and c_idx - 1 < len(raw_rows[r_idx - 1]):
                        calc = raw_rows[r_idx - 1][c_idx - 1]
                    if calc is None:
                        formula_cells.append(f"{openpyxl.utils.get_column_letter(c_idx)}{r_idx}")
        wb2.close()
        if formula_cells:
            warnings.append(
                "A planilha contém fórmulas sem valor calculado (" + ", ".join(formula_cells[:5]) +
                ("..." if len(formula_cells) > 5 else "") +
                "). Recalcule e salve no Excel antes de importar. Fórmulas não são executadas por segurança."
            )
    except Exception:
        pass

    rows_clean = [r for r in raw_rows if any(v is not None and str(v).strip() != "" for v in r)]
    if not rows_clean:
        raise ImportErrorSafe(f"A aba “{target}” está vazia.")
    headers = [str(h).strip() if h is not None else f"Coluna {i+1}" for i, h in enumerate(rows_clean[0])]
    data_rows: list[list[str]] = []
    for r in rows_clean[1:]:
        data_rows.append(["" if v is None else str(v) for v in r])
    if len(headers) == len(set(headers)):
        pass
    else:
        warnings.append("Há nomes de coluna repetidos no cabeçalho.")
    return TableData(headers=headers, rows=data_rows, sheet=target, sheet_names=names, warnings=warnings)


def read_pdf(path: str | Path) -> PdfData:
    path = Path(path)
    check_file_size(path)
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ImportErrorSafe("Leitura de PDF indisponível neste ambiente.")
    try:
        reader = PdfReader(str(path))
    except Exception as exc:
        raise ImportErrorSafe(f"Não foi possível abrir o PDF: {type(exc).__name__}")
    pages: list[dict] = []
    warnings: list[str] = []
    try:
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                raise ImportErrorSafe("O PDF está protegido por senha e não pode ser lido.")
        for i, page in enumerate(reader.pages, start=1):
            try:
                text = page.extract_text() or ""
            except Exception:
                text = ""
            pages.append({"page": i, "text": text})
    except ImportErrorSafe:
        raise
    except Exception as exc:
        raise ImportErrorSafe(f"Falha ao ler o PDF: {type(exc).__name__}")
    full_text = "\n".join(p["text"] for p in pages)
    has_text = any(p["text"].strip() for p in pages)
    if not has_text:
        warnings.append("PDF sem camada de texto (parece digitalizado). Para ler uma imagem, use Digitalizar foto com a página em JPG ou PNG.")
    return PdfData(
        pages=pages, has_text=has_text,
        candidate_values=text_candidates(pages),
        references=_pdf_references(pages),
        warnings=warnings,
    )


_VALUE_RE = re.compile(r"R\$\s*[0-9][0-9.]*,\d{2}\b")
_DATE_RE = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b")
_REF_RE = re.compile(r"([\w\-]+\.(?:pdf|csv|xlsx|xls|txt|json))", re.IGNORECASE)


def text_candidates(pages: list[dict]) -> list[dict]:
    out = []
    for p in pages:
        for m in _VALUE_RE.finditer(p["text"]):
            out.append({"kind": "valor", "text": m.group(0), "page": p["page"]})
        for m in _DATE_RE.finditer(p["text"]):
            out.append({"kind": "data", "text": m.group(0), "page": p["page"]})
    return out


def _pdf_references(pages: list[dict]) -> list[dict]:
    out = []
    seen = set()
    for p in pages:
        for m in _REF_RE.finditer(p["text"]):
            ref = m.group(1).strip()
            key = ref.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append({"reference": ref, "page": p["page"]})
    return out


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
