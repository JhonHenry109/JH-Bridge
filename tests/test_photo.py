"""Digitalização com fotos sintéticas, sem usar documentos do perfil do Windows."""
from io import BytesIO
import sys

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
import pytest

from app.exporters.scan_pdf import export_scan_pdf
from app.importers import photo
from app.importers.detectors import ImportErrorSafe, detect_kind


@pytest.fixture
def receipt(tmp_path):
    path = tmp_path / "Cupom Café.JPG"
    image = Image.new("RGB", (900, 500), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=38)
    draw.text((50, 70), "RECIBO", fill="black", font=font)
    draw.text((50, 160), "Data 18/11/2026", fill="black", font=font)
    draw.text((50, 260), "Total", fill="black", font=font)
    draw.text((550, 260), "R$ 124,90", fill="black", font=font)
    image.save(path, quality=95)
    return path


@pytest.fixture
def fake_ocr(monkeypatch):
    monkeypatch.setattr(photo, "recognize", lambda gray: ("Total R$ 12,00", "pt-BR"))


@pytest.mark.skipif(sys.platform != "win32", reason="OCR local nativo do Windows")
def test_ocr_windows(receipt):
    from winrt.windows.media.ocr import OcrEngine
    if not any(lang.language_tag.startswith("pt") for lang in OcrEngine.available_recognizer_languages):
        pytest.skip("Reconhecimento de português não instalado")
    result = photo.scan_photo(receipt)
    assert not result.warning and result.language.startswith("pt")
    assert "18/11/2026" in result.text
    assert any("Total" in line and "124,90" in line for line in result.text.splitlines())


def test_previa_e_registro_por_empresa(receipt, service, business, fake_ocr):
    original = receipt.read_bytes()
    assert detect_kind(receipt) == "foto"
    scan = photo.scan_photo(receipt)
    assert not service.list_documents(business.id)
    reviewed = "Café 18/11/2026\nTotal R$ 124,90\n123.456"
    save = service.import_service.save_photo
    result = save(business.id, scan, reviewed, stage=True)
    assert result["status"] == "ok"
    doc, = service.list_documents(business.id)
    assert doc["meta"]["text"] == reviewed and doc["meta"]["edited"]
    pending, = service.list_staged(business.id)
    assert pending["raw"]["text"] == "R$ 124,90"
    assert pending["document_id"] == doc["id"]
    assert save(business.id, scan, reviewed, stage=True)["status"] == "duplicado"
    assert len(service.list_documents(business.id)) == len(service.list_staged(business.id)) == 1
    assert not service.list_entries(business.id)
    other = service.create_business({"name": "Outro negócio"})
    assert not service.list_documents(other.id)
    assert save(other.id, scan, reviewed)["status"] == "ok"
    assert not service.list_staged(other.id)
    assert receipt.read_bytes() == original


def test_sem_leitura_e_mudanca_do_original(receipt, monkeypatch, service, business):
    monkeypatch.setattr(photo, "recognize", lambda gray: ("", "pt-BR"))
    scan = photo.scan_photo(receipt, 90, enhance=False)
    assert scan.warning and Image.open(BytesIO(scan.png)).size == (500, 900)
    save = service.import_service.save_photo
    with pytest.raises(ImportErrorSafe):
        save(business.id, scan, " ")
    receipt.write_bytes(b"modificada")
    with pytest.raises(ImportErrorSafe, match="mudou"):
        save(business.id, scan, "transcrição corrigida")
    with pytest.raises(ImportErrorSafe, match="inválida"):
        photo.scan_photo(receipt)
    assert not service.list_documents(business.id)


def test_gravacao_atomica(receipt, monkeypatch, service, business, fake_ocr):
    scan = photo.scan_photo(receipt)
    def fail(*args, **kwargs):
        raise RuntimeError("Falha simulada")
    monkeypatch.setattr(service.import_service.staging, "add", fail)
    with pytest.raises(RuntimeError):
        service.import_service.save_photo(business.id, scan, scan.text, stage=True)
    assert not service.list_documents(business.id)


def test_limites_exif_e_metadados(receipt, monkeypatch, fake_ocr):
    with Image.open(receipt) as src:
        exif = src.getexif()
        exif[274] = 6
        exif[270] = "metadado privado"
        src.save(receipt.with_suffix(".jpeg"), exif=exif)
    scan = photo.scan_photo(receipt.with_suffix(".jpeg"))
    with Image.open(BytesIO(scan.png)) as page:
        assert page.size == (500, 900) and not page.getexif()
    monkeypatch.setattr(photo, "MAX_PIXELS", 100)
    with pytest.raises(ImportErrorSafe, match="megapixels"):
        photo.scan_photo(receipt)


def test_pdf_pesquisavel_preserva_arquivos(receipt, fake_ocr):
    original = receipt.read_bytes()
    scan = photo.scan_photo(receipt)
    target = receipt.with_suffix(".pdf")
    export_scan_pdf(target, scan.png, "Café\nTotal R$ 124,90\n<texto literal>")
    reader = PdfReader(target)
    assert len(reader.pages) == 2 and reader.pages[0].images
    assert "R$ 124,90" in reader.pages[1].extract_text()
    assert "Café" in reader.pages[1].extract_text() and "<texto literal>" in reader.pages[1].extract_text()
    with pytest.raises(FileExistsError):
        export_scan_pdf(target, scan.png, scan.text)
    assert receipt.read_bytes() == original


def test_conferencia_e_cancelamento(qapp, receipt, fake_ocr, service, business, tmp_path, monkeypatch):
    import time
    from PySide6.QtCore import QCoreApplication, QEvent, Qt
    from app.ui.main_window import MainWindow
    from app.ui.scan_dialog import ScanDialog

    monkeypatch.setenv("JHBRIDGE_DATA_DIR", str(tmp_path))
    win = MainWindow(service)
    win.setAttribute(Qt.WA_DontShowOnScreen)
    win.show()
    win.navigate("Documentos")
    page = win._pages["Documentos"]

    def wait_for(job):
        end = time.monotonic() + 10
        while job.job and time.monotonic() < end:
            qapp.processEvents()
            time.sleep(.01)
        assert not job.job, "O leitor não concluiu"
        assert job.scan and job.preview.scene().items()

    try:
        canceled = ScanDialog(service, business.id, receipt, page)
        canceled.reject()
        canceled.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        dialog = ScanDialog(service, business.id, receipt, page)
        dialog.setAttribute(Qt.WA_DontShowOnScreen)
        dialog.show()
        wait_for(dialog)
        assert not service.list_documents(business.id)
        assert dialog.editor.toPlainText() == "Total R$ 12,00"
        dialog.rotate.click()
        wait_for(dialog)
        assert dialog.scan.rotation == 90
        dialog.enhance.click()
        wait_for(dialog)
        assert not dialog.scan.enhance
        dialog.editor.setPlainText("Texto corrigido R$ 13,50")
        assert not dialog.stage.isChecked()
        dialog.save.click()
        win.on_data_changed()
        assert service.list_documents(business.id)[0]["meta"]["text"] == "Texto corrigido R$ 13,50"
        assert not service.list_staged(business.id)
        assert page.table.cellWidget(0, 5).text() == "Ver texto"
        assert page.table.item(0, 5).text() == ""
    finally:
        win.close()


def test_movimento_e_proporcoes(qapp, demo_service):
    from PySide6.QtCore import QAbstractAnimation, Qt
    from PySide6.QtTest import QTest
    from app.ui import theme
    from app.ui.intro import BridgeIntro
    from app.ui.main_window import MainWindow, PAGE_NAMES

    prev = theme.Motion.enabled
    theme.Motion.enabled = True
    service, _ = demo_service
    win = MainWindow(service)
    try:
        win.setAttribute(Qt.WA_DontShowOnScreen)
        win.resize(960, 630)
        win.show()
        intro = BridgeIntro(win)
        intro.frame(.55)
        intro.grab()
        intro.finish()
        for page in PAGE_NAMES:
            win.navigate(page)
            qapp.processEvents()
            current = win._pages[page]
            assert current.horizontalScrollBar().maximum() == 0, page
        win.navigate("Meu negócio")
        QTest.qWait(260)
        assert not win.toast.isVisible()
        assert win.nav_holder.line.width() > 0
        assert win.nav_holder.target is win._nav_buttons["Meu negócio"]
        theme.Motion.enabled = False
        win.navigate("Documentos")
        assert win.nav_holder.anim.state() == QAbstractAnimation.State.Stopped
        assert win.stack.currentWidget().viewport().graphicsEffect() is None
    finally:
        theme.Motion.enabled = prev
        win.close()
