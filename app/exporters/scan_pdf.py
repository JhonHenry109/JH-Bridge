"""Cópia local da digitalização, com texto conferido em páginas separadas."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from textwrap import wrap

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


def export_scan_pdf(dest: Path, png: bytes, text: str) -> None:
    """Não substitui arquivos. O texto é literal, sem interpretação de HTML."""
    if dest.suffix.lower() != ".pdf":
        raise ValueError("Escolha um nome de arquivo com extensão .pdf.")
    image = ImageReader(BytesIO(png))
    w, h = image.getSize()
    width, height = landscape(A4) if w > h else A4
    out = BytesIO()
    pdf = Canvas(out, pagesize=(width, height), pageCompression=1)
    pdf.setTitle("Documento digitalizado")
    pdf.drawImage(image, 18, 18, width-36, height-36, preserveAspectRatio=True, anchor="c")
    pdf.showPage()
    width, height = A4
    pdf.setPageSize(A4)
    y = 0
    for paragraph in text.strip().splitlines():
        for line in wrap(paragraph, 80, break_on_hyphens=False) or [""]:
            if y < 50:
                if y:
                    pdf.showPage()
                pdf.setFont("Helvetica-Bold", 13)
                pdf.drawString(46, height - 54, "JH Bridge   /   Transcrição do documento")
                pdf.setFont("Courier", 10)
                y = height - 86
            pdf.drawString(46, y, line)
            y -= 15
    pdf.save()
    with dest.open("xb") as stream:
        stream.write(out.getvalue())
