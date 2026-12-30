"""Ponto de entrada do JH Bridge (aplicação desktop independente, sem servidor)."""
from __future__ import annotations

import sys

from PySide6.QtCore import QThread
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication

from app import APP_NAME, __version__
from app.core import paths
from app.core.db import Database
from app.core.logging_config import setup_logging
from app.services.app_service import AppService
from app.ui import theme
from app.ui.main_window import MainWindow


def build_application(argv: list[str] | None = None) -> QApplication:
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JhonHenry.JHBridge.Desktop")
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("JH Bridge")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    app.setFont(theme.app_font())
    # paleta própria: garante contraste mesmo se o Windows estiver no tema escuro
    pal = app.palette()
    for role, color in [
        (QPalette.Window, theme.IVORY), (QPalette.WindowText, theme.INK),
        (QPalette.Base, theme.WHITE), (QPalette.AlternateBase, "#F3F1E8"),
        (QPalette.Text, theme.INK), (QPalette.Button, theme.IVORY), (QPalette.ButtonText, theme.INK),
        (QPalette.Highlight, theme.SAGE), (QPalette.HighlightedText, theme.INK),
        (QPalette.ToolTipBase, theme.INK), (QPalette.ToolTipText, theme.IVORY),
        (QPalette.PlaceholderText, theme.NEUTRAL),
    ]:
        pal.setColor(role, QColor(color))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(theme.NEUTRAL))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(theme.NEUTRAL))
    app.setPalette(pal)
    for name in ("logo.ico", "logo.png"):
        icon = paths.resource_dir() / name
        if icon.exists():
            app.setWindowIcon(QIcon(str(icon)))
            break
    app.setStyleSheet(theme.build_stylesheet())
    return app


def _set_taskbar_icons(window: MainWindow) -> None:
    """Fornece ao Explorer os dois tamanhos nativos usados por WM_GETICON."""
    import ctypes as c
    from ctypes import wintypes as w

    user = c.windll.user32
    user.LoadImageW.argtypes = [w.HINSTANCE, w.LPCWSTR, w.UINT, c.c_int, c.c_int, w.UINT]
    user.LoadImageW.restype = w.HANDLE
    user.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    user.SendMessageW.restype = c.c_ssize_t
    for kind, metric in ((0, 49), (1, 11)):  # SM_CXSMICON, SM_CXICON
        size = user.GetSystemMetrics(metric)
        icon = user.LoadImageW(None, str(paths.resource_dir() / "logo.ico"), 1, size, size, 0x10)
        if icon:
            user.SendMessageW(int(window.winId()), 0x80, kind, icon)
            window.destroyed.connect(lambda obj=None, handle=icon: user.DestroyIcon(w.HICON(handle)))


def main(argv: list[str] | None = None) -> int:
    logger = setup_logging()
    logger.info("JH Bridge %s iniciando", __version__)
    app = build_application(argv)
    db = Database()
    service = AppService(db)
    theme.Motion.init(service.get_setting("reduce_motion", "0") != "1")
    window = MainWindow(service)
    window.setWindowIcon(app.windowIcon())
    window.show()
    if sys.platform == "win32":
        _set_taskbar_icons(window)
    if theme.Motion.enabled:
        from app.ui.intro import BridgeIntro
        window.intro = BridgeIntro(window)
    app.aboutToQuit.connect(window.stop_connect)
    code = app.exec()
    # espera workers em andamento terminarem e fecharem a própria conexão SQLite
    for worker in window.findChildren(QThread):
        if worker.isRunning() and not worker.wait(30000):
            logger.warning("Worker ainda em execução ao encerrar")
    db.close()
    logger.info("JH Bridge encerrado (código %s)", code)
    return code


if __name__ == "__main__":
    sys.exit(main())
