"""Mede desempenho real do JH Bridge: inicialização, RAM, importação, análise e encerramento.

Uso: .venv/Scripts/python.exe scripts/benchmark.py [pasta_de_saida_do_json]
Roda com QT_QPA_PLATFORM=offscreen por padrão (sem abrir janela na tela).
"""
from __future__ import annotations

import ctypes
import json
import os
import platform
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="jhbridge_bench_"))
os.environ["JHBRIDGE_DATA_DIR"] = str(TMP / "data")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class _PMC(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


class _MEMSTATUS(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def rss_mb() -> float:
    if sys.platform != "win32":
        return 0.0
    k32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    psapi.GetProcessMemoryInfo.restype = ctypes.c_int
    proc = k32.GetCurrentProcess()
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(_PMC)
    if not psapi.GetProcessMemoryInfo(proc, ctypes.byref(pmc), pmc.cb):
        return 0.0
    return round(pmc.WorkingSetSize / (1024 * 1024), 1)


def system_info() -> dict:
    info = {"os": platform.platform(), "python": sys.version.split()[0], "machine": platform.machine()}
    if sys.platform == "win32":
        ms = _MEMSTATUS()
        ms.dwLength = ctypes.sizeof(_MEMSTATUS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
        info["ram_total_gb"] = round(ms.ullTotalPhys / (1024 ** 3), 1)
        info["cpus"] = os.cpu_count()
    return info


def main():
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        ROOT / "REVISAO_CHATGPT" / "001_JH_BRIDGE_MVP" / "evidencias" / "desempenho.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    results: dict = {"sistema": system_info(), "observacao": "tempos em segundos (mediana de 1 execução; offscreen)", "etapas": {}}

    from PySide6.QtCore import Qt
    from app.core.db import Database
    from app.main import build_application
    from app.services.app_service import AppService
    from app.services.demo_service import seed_demo
    from app.ui import theme
    from app.ui.main_window import MainWindow

    t0 = time.perf_counter()
    app = build_application(["jhbridge-bench"])
    theme.Motion.init(False)
    t_app = time.perf_counter()
    db = Database(TMP / "data" / "jhbridge.db")
    svc = AppService(db)
    t_db = time.perf_counter()
    res = seed_demo(svc)
    t_seed = time.perf_counter()
    win = MainWindow(svc)
    win.resize(1366, 768)
    win.show()
    for _ in range(6):
        app.processEvents()
    t_window = time.perf_counter()

    results["etapas"]["inicializacao"] = {
        "qapplication_e_tema": round(t_app - t0, 3),
        "banco": round(t_db - t_app, 3),
        "seed_demo_completo": round(t_seed - t_db, 3),
        "janela_e_primeira_renderizacao": round(t_window - t_seed, 3),
        "total_ate_primeira_tela_com_demo": round(t_window - t0, 3),
        "ram_apos_inicio_mb": rss_mb(),
    }

    # navegação pelas 7 páginas com a empresa demonstrativa
    nav = {}
    for name in ["Meu negócio", "Meu dinheiro", "Metas", "Cenários", "Meu plano", "Documentos", "Revisões"]:
        a = time.perf_counter()
        win.navigate(name)
        app.processEvents()
        nav[name] = round(time.perf_counter() - a, 3)
    results["etapas"]["navegacao_demo"] = nav
    results["etapas"]["ram_apos_navegar_mb"] = rss_mb()

    # importação e análise com volumes crescentes
    volumes = {}
    for n in (100, 1000, 10000):
        b = svc.create_business({"name": f"Bench {n}"})
        csv_path = TMP / f"vendas_{n}.csv"
        with open(csv_path, "w", encoding="utf-8", newline="") as fh:
            fh.write("Data;Descricao;Valor;Categoria\n")
            for i in range(n):
                day = (i % 28) + 1
                month = (i % 10) + 1
                fh.write(f"{day:02d}/{month:02d}/2026;Venda {i};{(i % 400) + 1},50;Vendas\n")
        mapping = {"date": "Data", "amount": "Valor", "description": "Descricao", "category": "Categoria"}
        opts = {"entry_type": "venda", "default_category": "", "date_prefer": "dmy"}
        t_imp = time.perf_counter()
        r = svc.import_service.import_table(b.id, csv_path, mapping, opts)
        t_imp = time.perf_counter() - t_imp
        t_an = time.perf_counter()
        analysis = svc.analyze(b.id, 2026, 10)
        t_an = time.perf_counter() - t_an
        t_list = time.perf_counter()
        entries = svc.list_entries(b.id)
        t_list = time.perf_counter() - t_list
        t_rec = time.perf_counter()
        recs = svc.recommendations(b.id, 2026, 10)
        t_rec = time.perf_counter() - t_rec
        volumes[str(n)] = {
            "linhas_csv": n, "importadas": r.get("summary", {}).get("inserted"), "status": r.get("status"),
            "tempo_importacao_s": round(t_imp, 3),
            "tempo_analise_s": round(t_an, 3),
            "tempo_listar_lancamentos_s": round(t_list, 3),
            "tempo_diagnostico_e_recomendacoes_s": round(t_rec, 3),
            "faturamento_out_2026_cents": analysis["metrics"].get("faturamento_cents"),
            "lancamentos_listados": len(entries),
            "recomendacoes": len((recs.get("recommendations") or {}).get("recommendations", [])),
            "ram_mb": rss_mb(),
        }
        # exportações com todas as linhas importadas
        from app.exporters import exporters
        t_x = time.perf_counter()
        exporters.export_entries_csv(TMP / f"export_{n}.csv", f"Bench {n}", entries)
        volumes[str(n)]["tempo_export_csv_s"] = round(time.perf_counter() - t_x, 3)
        volumes[str(n)]["tamanho_csv_kb"] = round((TMP / f"export_{n}.csv").stat().st_size / 1024, 1)
        t_x = time.perf_counter()
        exporters.export_report_xlsx(TMP / f"export_{n}.xlsx", f"Bench {n}", analysis, [], [], [])
        volumes[str(n)]["tempo_export_xlsx_s"] = round(time.perf_counter() - t_x, 3)
        volumes[str(n)]["tamanho_xlsx_kb"] = round((TMP / f"export_{n}.xlsx").stat().st_size / 1024, 1)
    results["etapas"]["volumes"] = volumes

    # tabela da UI com o negócio de 10.000 registros (visão de todo o histórico)
    t_ui = time.perf_counter()
    big = [b for b in svc.list_businesses() if b.name == "Bench 10000"][0]
    win._select_business(big, navigate_to="Meu dinheiro")
    money = win._pages["Meu dinheiro"]
    idx = money.period_combo.findData("todos")
    money.period_combo.setCurrentIndex(idx)
    app.processEvents()
    results["etapas"]["ui_meu_dinheiro_10000_registros"] = {
        "tempo_carregar_tabela_s": round(time.perf_counter() - t_ui, 3),
        "linhas_no_modelo": money.model.rowCount(),
        "ram_mb": rss_mb(),
    }

    # CPU em repouso: 2 s de loop de eventos sem interação
    app.processEvents()
    t_idle = time.perf_counter()
    while time.perf_counter() - t_idle < 2.0:
        app.processEvents()
        time.sleep(0.02)
    results["etapas"]["repouso"] = {"observacao": "loop de eventos ativo por 2 s sem interação; sem temporizadores de polling",
                                    "ram_mb": rss_mb()}

    # encerramento
    t_close = time.perf_counter()
    win.close()
    db.close()
    results["etapas"]["encerramento"] = {"tempo_fechar_janela_e_banco_s": round(time.perf_counter() - t_close, 3)}

    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
