"""Gera capturas reais das páginas do JH Bridge em 1366x768 e 1920x1080.

Usa o Qt em modo offscreen (renderização real dos widgets) e um banco temporário.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.gettempdir()) / "jhbridge_screens_data"
if TMP.exists():
    shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
os.environ["JHBRIDGE_DATA_DIR"] = str(TMP)
# Usa o plugin nativo do Windows (fontes reais). Para rodar sem tela: QT_QPA_PLATFORM=offscreen

from PySide6.QtCore import QTimer  # noqa: E402

from app.core.db import Database  # noqa: E402
from app.main import build_application  # noqa: E402
from app.services.app_service import AppService  # noqa: E402
from app.services.demo_service import seed_demo  # noqa: E402
from app.ui import theme  # noqa: E402
from app.ui.dialogs import HelpDialog  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402


def settle(app, rounds: int = 6):
    for _ in range(rounds):
        app.processEvents()


def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "REVISAO_CHATGPT" / "001_JH_BRIDGE_MVP" / "capturas"
    out_dir.mkdir(parents=True, exist_ok=True)
    app = build_application(["jhbridge-capture"])
    theme.Motion.init(False)

    # 1) primeiro acesso (banco vazio)
    db0 = Database(TMP / "onboarding.db")
    svc0 = AppService(db0)
    win0 = MainWindow(svc0)
    for w, h in [(1366, 768), (1920, 1080)]:
        win0.resize(w, h)
        win0.show()
        settle(app)
        win0.grab().save(str(out_dir / f"00_primeiro_acesso_{w}x{h}.png"))
    win0.close()
    db0.close()

    # 2) empresa demonstrativa
    db = Database(TMP / "demo.db")
    svc = AppService(db)
    seed_demo(svc)
    win = MainWindow(svc)
    win.show()
    settle(app)
    pages = ["Meu negócio", "Meu dinheiro", "Metas", "Cenários", "Meu plano", "Documentos", "Revisões"]
    names = {"Meu negócio": "01_meu_negocio", "Meu dinheiro": "02_meu_dinheiro", "Metas": "03_metas",
             "Cenários": "04_cenarios", "Meu plano": "05_meu_plano", "Documentos": "06_documentos",
             "Revisões": "07_revisoes"}
    scen = win._pages["Cenários"]
    for w, h in [(1366, 768), (1920, 1080)]:
        win.resize(w, h)
        settle(app)
        for p in pages:
            if p == "Cenários":
                scen.select_subtab(0)
            win.navigate(p)
            settle(app)
            win.grab().save(str(out_dir / f"{names[p]}_{w}x{h}.png"))
        # subtab de projeção de caixa
        win.navigate("Cenários")
        scen.select_subtab(5)
        scen._run_projection()
        settle(app)
        win.grab().save(str(out_dir / f"04b_cenarios_projecao_{w}x{h}.png"))
        scen.select_subtab(0)
        settle(app)
    win.close()

    # 3) ajuda / educação contextual
    dlg = HelpDialog(win)
    dlg.show()
    settle(app)
    dlg.grab().save(str(out_dir / "08_ajuda_conceitos.png"))
    dlg.close()
    db.close()
    print("Capturas salvas em:", out_dir)
    for f in sorted(out_dir.glob("*.png")):
        print(" ", f.name, f.stat().st_size)


if __name__ == "__main__":
    main()
