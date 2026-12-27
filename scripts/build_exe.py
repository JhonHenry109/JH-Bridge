"""Empacota o JH Bridge para Windows com PyInstaller (modo one-folder).

Gera:
  dist/JH-Bridge/JH-Bridge.exe  (e pasta _internal)
  dist/JH-Bridge-v0.1.0-alpha-Windows-x64.zip
  dist/JH-Bridge-v0.1.0-alpha-Windows-x64.zip.sha256

Uso: .venv/Scripts/python.exe scripts/build_exe.py
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
APP_DIR = DIST / "JH-Bridge"
ZIP_PATH = DIST / "JH-Bridge-v0.1.0-alpha-Windows-x64.zip"


def run(cmd: list[str]) -> None:
    print(">", " ".join(cmd))
    res = subprocess.run(cmd, cwd=str(ROOT))
    if res.returncode != 0:
        raise SystemExit(f"Comando falhou com código {res.returncode}")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    py = str(ROOT / ".venv" / "Scripts" / "python.exe")
    sep = ";" if sys.platform == "win32" else ":"
    if DIST.exists():
        shutil.rmtree(DIST)
    args = [
        py, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
        "--name", "JH-Bridge",
        "--icon", str(ROOT / "app" / "resources" / "logo.ico"),
        "--add-data", f"app/resources{sep}app/resources",
        "--add-data", f"knowledge{sep}knowledge",
        "--add-data", f"demo{sep}demo",
        "--exclude-module", "tkinter",
        "--exclude-module", "pandas",
        "--exclude-module", "numpy",
        "--exclude-module", "matplotlib",
        "--exclude-module", "pytest",
        "--exclude-module", "PyInstaller",
        "--exclude-module", "PySide6.QtWebEngineCore",
        "--exclude-module", "PySide6.QtWebEngineWidgets",
        "--exclude-module", "PySide6.QtWebEngineQuick",
        "--exclude-module", "PySide6.QtQml",
        "--exclude-module", "PySide6.QtQuick",
        "--exclude-module", "PySide6.QtQuickWidgets",
        "--exclude-module", "PySide6.Qt3DCore",
        "--exclude-module", "PySide6.QtMultimedia",
        "--exclude-module", "PySide6.QtCharts",
        "--exclude-module", "PySide6.QtPdf",
        "--exclude-module", "PySide6.QtPdfWidgets",
        "--exclude-module", "PySide6.QtNetwork",
        str(ROOT / "run.py"),
    ]
    run(args)

    exe = APP_DIR / "JH-Bridge.exe"
    if not exe.exists():
        raise SystemExit("JH-Bridge.exe não foi gerado.")

    # documentação básica e licenças dentro da distribuição
    shutil.copy2(ROOT / "README.md", APP_DIR / "README.md")
    (APP_DIR / "docs").mkdir(exist_ok=True)
    for doc in (ROOT / "docs").glob("*.md"):
        shutil.copy2(doc, APP_DIR / "docs" / doc.name)
    lic_dest = APP_DIR / "LICENSES"
    if lic_dest.exists():
        shutil.rmtree(lic_dest)
    shutil.copytree(ROOT / "LICENSES", lic_dest)
    for name in ("THIRD_PARTY_NOTICES.md", "LICENSE.md"):
        src = ROOT / name
        if src.exists():
            shutil.copy2(src, APP_DIR / name)

    # ZIP
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(APP_DIR.rglob("*")):
            if path.is_file():
                zf.write(path, Path("JH-Bridge") / path.relative_to(APP_DIR))
    digest = sha256_file(ZIP_PATH)
    (DIST / f"{ZIP_PATH.name}.sha256").write_text(f"{digest}  {ZIP_PATH.name}\n", encoding="utf-8")

    exe_size = exe.stat().st_size
    folder_size = sum(p.stat().st_size for p in APP_DIR.rglob("*") if p.is_file())
    print("EXE:", exe, exe_size, "bytes")
    print("PASTA:", round(folder_size / (1024 * 1024), 1), "MB")
    print("ZIP:", ZIP_PATH, round(ZIP_PATH.stat().st_size / (1024 * 1024), 1), "MB")
    print("SHA256:", digest)


if __name__ == "__main__":
    main()
