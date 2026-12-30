"""Leitura local de uma foto. A imagem tratada só existe em memória."""
from __future__ import annotations

import asyncio
import hashlib
import io
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

from app.importers.detectors import (
    MAX_FILE_BYTES, PHOTO_TYPES, ImportErrorSafe, check_file_size, text_candidates,
)

MAX_PIXELS = 50_000_000
MAX_EDGE = 3000
MAX_TEXT = 50_000


@dataclass(frozen=True)
class PhotoScan:
    path: Path
    sha256: str
    size_bytes: int
    rotation: int
    enhance: bool
    png: bytes
    text: str
    language: str
    warning: str = ""


def _prepare(data: bytes, fmt: str, rotation: int, enhance: bool) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data), formats=[fmt]) as src:
            if src.width * src.height > MAX_PIXELS:
                raise ImportErrorSafe("A foto passa de 50 megapixels. Envie uma cópia menor.")
            if getattr(src, "is_animated", False):
                raise ImportErrorSafe("Selecione uma única foto estática.")
            src.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
            img = ImageOps.exif_transpose(src)
            if "A" in img.getbands() or "transparency" in img.info:
                rgba = img.convert("RGBA")
                img = Image.new("RGB", rgba.size, "white")
                img.paste(rgba, mask=rgba.getchannel("A"))
            if rotation % 360:
                img = img.rotate(-(rotation % 360), expand=True)
            if not enhance:
                return img.convert("RGB")
            gray = img.convert("L")
            # Estima a iluminação do papel em baixa resolução e atenua sombras.
            small = gray.copy()
            small.thumbnail((180, 180))
            light = small.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(3))
            light = light.resize(gray.size, Image.Resampling.BILINEAR)
            even = ImageChops.add(gray, ImageOps.invert(light))
            return ImageOps.autocontrast(even, cutoff=(0, 1)).filter(
                ImageFilter.UnsharpMask(radius=1.2, percent=85, threshold=5))
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ImportErrorSafe("Foto inválida ou danificada. Exporte outra cópia em JPG ou PNG.") from exc


def _ordered_text(lines) -> str:
    """Reúne colunas da mesma linha, como descrição e preço de um recibo."""
    fragments = []
    for line in lines:
        boxes = [word.bounding_rect for word in line.words]
        if not boxes or not line.text.strip():
            continue
        top = min(b.y for b in boxes)
        bottom = max(b.y + b.height for b in boxes)
        fragments.append(((top + bottom) / 2, min(b.x for b in boxes), bottom - top, line.text.strip()))
    rows = []
    for y, x, height, text in sorted(fragments):
        if not rows or abs(y - rows[-1][0]) > .55 * min(height, rows[-1][1]):
            rows.append((y, height, []))
        rows[-1][2].append((x, text))
    return "\n".join("    ".join(t for _, t in sorted(parts)) for _, _, parts in rows)


async def _recognize(gray: Image.Image) -> tuple[str, str]:
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import Buffer

    languages = list(OcrEngine.available_recognizer_languages)
    if not languages:
        raise ImportErrorSafe("Instale o reconhecimento de texto de Português (Brasil) nas opções de idioma do Windows.")
    language = min(languages, key=lambda lang: (
        lang.language_tag.lower() != "pt-br", not lang.language_tag.lower().startswith("pt")))
    engine = OcrEngine.try_create_from_language(language)
    if engine is None:
        raise ImportErrorSafe("O Windows não conseguiu iniciar a leitura. Confira os idiomas instalados.")
    limit = OcrEngine.max_image_dimension
    gray.thumbnail((limit, limit))
    raw = gray.tobytes()
    buf = Buffer(len(raw))
    buf.length = len(raw)
    memoryview(buf)[:] = raw
    bitmap = SoftwareBitmap.create_copy_from_buffer(buf, BitmapPixelFormat.GRAY8, gray.width, gray.height)
    try:
        result = await asyncio.wait_for(engine.recognize_async(bitmap), timeout=25)
        return _ordered_text(result.lines), language.language_tag
    finally:
        bitmap.close()


def recognize(gray: Image.Image) -> tuple[str, str]:
    if sys.platform != "win32":
        raise ImportErrorSafe("A leitura automática requer o reconhecimento de texto do Windows.")
    try:
        return asyncio.run(_recognize(gray))
    except ImportError as exc:
        raise ImportErrorSafe("Os componentes de leitura do Windows estão ausentes. Reinstale o Bridge.") from exc
    except TimeoutError as exc:
        raise ImportErrorSafe("A leitura demorou demais. Tente uma foto menor.") from exc
    except (OSError, RuntimeError) as exc:
        raise ImportErrorSafe("Confira o reconhecimento de texto nas opções de idioma do Windows.") from exc


def scan_photo(path: str | Path, rotation: int = 0, enhance: bool = True, *, preview=None) -> PhotoScan:
    path = Path(path)
    fmt = PHOTO_TYPES.get(path.suffix.lower())
    if not fmt or rotation % 90:
        raise ImportErrorSafe("Escolha uma imagem JPG, PNG, WebP ou BMP e gire em passos de 90°.")
    try:
        check_file_size(path)
        with path.open("rb") as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise ImportErrorSafe("Não foi possível abrir esta foto. Confira o acesso ao arquivo.") from exc
    if len(raw) > MAX_FILE_BYTES:
        raise ImportErrorSafe("A foto passa de 50 MB. Envie uma cópia menor.")
    img = _prepare(raw, fmt, rotation, enhance)
    img.info.clear()
    png = io.BytesIO()
    img.save(png, "PNG", compress_level=2)
    digest = hashlib.sha256(raw).hexdigest()
    if preview:
        preview(png.getvalue(), digest)
    warning = ""
    try:
        text, language = recognize(img.convert("L"))
        if not text.strip():
            warning = "Nenhum texto reconhecido. Gire a foto, ajuste o contraste ou tente outra com mais luz."
        elif len(text) > MAX_TEXT:
            text = ""
            warning = "Texto muito extenso. Separe o documento em fotos menores."
    except ImportErrorSafe as exc:
        text, language, warning = "", "", str(exc)
    return PhotoScan(path, digest, len(raw), rotation % 360, enhance,
                     png.getvalue(), text, language, warning)


def amounts(text: str) -> list[str]:
    # Não sugerir códigos, CPFs ou datas como valores monetários.
    candidates = text_candidates([{"page": 1, "text": text}])
    return [c["text"] for c in candidates if c["kind"] == "valor"][:30]
