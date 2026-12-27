"""Testa a distribuição ZIP extraída em uma pasta fora do projeto.

1. Confere a integridade do ZIP e extrai em pasta temporária.
2. Executa o JH-Bridge.exe empacotado em modo offscreen: verifica processo vivo, banco criado e log.
3. Executa o exe com a janela real do Windows, confirma que a janela "JH Bridge" abriu e envia
   WM_CLOSE (fechamento normal); confirma código 0 e registro de encerramento no log.
4. Reabre os dados do passo 2 (persistência) e grava um relatório JSON.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ZIP_PATH = ROOT / "dist" / "JH-Bridge-v0.1.0-alpha-Windows-x64.zip"
OUT = ROOT / "REVISAO_CHATGPT" / "001_JH_BRIDGE_MVP" / "evidencias" / "distribuicao.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def wait_for(predicate, timeout=20.0, interval=0.25):
    end = time.time() + timeout
    while time.time() < end:
        val = predicate()
        if val:
            return val
        time.sleep(interval)
    return None


def main():
    rep: dict = {}
    tmp = Path(tempfile.mkdtemp(prefix="jhbridge_dist_"))
    try:
        with zipfile.ZipFile(ZIP_PATH) as zf:
            bad = zf.testzip()
            rep["zip_name"] = ZIP_PATH.name
            rep["zip_bytes"] = ZIP_PATH.stat().st_size
            rep["zip_sha256"] = sha256(ZIP_PATH)
            rep["zip_entries"] = len(zf.namelist())
            rep["zip_integrity_ok"] = bad is None
            zf.extractall(tmp)
        exe = tmp / "JH-Bridge" / "JH-Bridge.exe"
        rep["exe_relpath"] = str(exe.relative_to(tmp))
        rep["exe_bytes"] = exe.stat().st_size
        rep["extraido_fora_do_projeto"] = "jhbridge_dist_" in str(tmp)
        rep["docs_incluidos"] = sorted(p.name for p in (tmp / "JH-Bridge" / "docs").glob("*.md"))
        rep["licencas_incluidas"] = sorted(p.name for p in (tmp / "JH-Bridge" / "LICENSES").glob("*"))

        # -------- execução 1: offscreen (sem janela) --------
        data1 = tmp / "data1"
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "JHBRIDGE_DATA_DIR": str(data1)}
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONHOME", None)
        t0 = time.perf_counter()
        p1 = subprocess.Popen([str(exe)], env=env, cwd=str(tmp / "JH-Bridge"))
        db1 = data1 / "jhbridge.db"
        ok_db = wait_for(lambda: db1.exists() and db1.stat().st_size > 0, timeout=25)
        time.sleep(2.0)
        alive1 = p1.poll() is None
        log1 = data1 / "logs" / "jhbridge.log"
        tables = []
        if db1.exists():
            try:
                con = sqlite3.connect(str(db1))
                tables = sorted(r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'"))
                con.close()
            except sqlite3.Error as exc:
                tables = [f"ERRO: {exc}"]
        rep["execucao_offscreen"] = {
            "processo_vivo_apos_abrir": alive1,
            "tempo_ate_banco_criado_s": round(time.perf_counter() - t0, 2),
            "banco_criado": bool(ok_db),
            "tabelas": tables,
            "log_inicio": log1.read_text(encoding="utf-8").strip().splitlines()[-3:] if log1.exists() else [],
            "pasta_recursos_empacotada": sorted(p.name for p in (tmp / "JH-Bridge" / "_internal").iterdir())[:12],
        }
        if alive1:
            p1.kill()
            p1.wait(timeout=10)

        # -------- execução 2: janela real do Windows, fechada com WM_CLOSE --------
        data2 = tmp / "data2"
        env2 = {**os.environ, "JHBRIDGE_DATA_DIR": str(data2)}
        env2.pop("QT_QPA_PLATFORM", None)
        env2.pop("PYTHONPATH", None)
        env2.pop("PYTHONHOME", None)
        t2 = time.perf_counter()
        p2 = subprocess.Popen([str(exe)], env=env2, cwd=str(tmp / "JH-Bridge"))
        user32 = ctypes.windll.user32
        hwnd = wait_for(lambda: user32.FindWindowW(None, "JH Bridge"), timeout=30)
        tempo_janela = round(time.perf_counter() - t2, 2)
        time.sleep(2.0)
        title_found = bool(hwnd)
        closed_ok = False
        rc = None
        if hwnd:
            user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
            try:
                rc = p2.wait(timeout=15)
                closed_ok = rc == 0
            except subprocess.TimeoutExpired:
                p2.kill()
                p2.wait(timeout=10)
        else:
            p2.kill()
            p2.wait(timeout=10)
        log2 = data2 / "logs" / "jhbridge.log"
        rep["execucao_janela_real"] = {
            "tempo_ate_janela_visivel_s": tempo_janela,
            "janela_encontrada": title_found,
            "fechou_com_codigo": rc,
            "fechamento_normal": closed_ok,
            "banco_criado": (data2 / "jhbridge.db").exists(),
            "log": log2.read_text(encoding="utf-8").strip().splitlines()[-3:] if log2.exists() else [],
        }

        # -------- persistência: reabrir o banco da execução 1 --------
        con = sqlite3.connect(str(db1))
        n_biz = con.execute("SELECT count(*) FROM businesses").fetchone()[0]
        n_settings = con.execute("SELECT count(*) FROM settings").fetchone()[0]
        con.close()
        rep["persistencia"] = {"banco_reaberto": True, "businesses": n_biz, "settings": n_settings,
                               "observacao": "a execução 1 não cria empresa; o banco e as tabelas persistem após o encerramento"}

        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
