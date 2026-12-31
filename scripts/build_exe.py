"""Empacota o JH Bridge para Windows com PyInstaller (pasta portátil ou EXE único).

Gera:
  dist/0.3.0-alpha/JH-Bridge-Windows-x64.exe e SHA-256 (com --onefile)
  dist/0.3.0-alpha/JH-Bridge/JH-Bridge.exe  (e pasta _internal)
  dist/0.3.0-alpha/JH-Bridge-v0.3.0-alpha-Windows-x64.zip
  dist/0.3.0-alpha/JH-Bridge-v0.3.0-alpha-Windows-x64.zip.sha256

Uso: .venv/Scripts/python.exe scripts/build_exe.py [--onefile] [--output DIRETÓRIO]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import platform
from importlib.metadata import distribution
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import __version__

DIST = ROOT / "dist" / __version__
APP_DIR = DIST / "JH-Bridge"
ZIP_PATH = DIST / f"JH-Bridge-v{__version__}-Windows-x64.zip"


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


def checksum(path: Path) -> str:
    digest = sha256_file(path)
    path.with_suffix(path.suffix + ".sha256").write_text(
        f"{digest}  {path.name}\n", encoding="utf-8")
    return digest


def extra_licenses() -> list[tuple[Path, str]]:
    files = [(Path(sys.base_prefix) / "LICENSE.txt", "Python")]
    for package in ("cryptography", "qrcode", "cffi", "pycparser", "defusedxml", "openpyxl", "et-xmlfile", "typing_extensions", "winrt-runtime",
                    "winrt-Windows.Foundation", "winrt-Windows.Foundation.Collections",
                    "winrt-Windows.Media.Ocr", "winrt-Windows.Graphics.Imaging",
                    "winrt-Windows.Storage.Streams", "winrt-Windows.Globalization"):
        dist = distribution(package)
        for entry in dist.files or ():
            if entry.name.startswith(("LICENCE.", "LICENSE")):
                files.append((Path(dist.locate_file(entry)), package))
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--onefile", action="store_true", help="Gerar um único EXE independente")
    parser.add_argument("--output", type=Path, default=DIST, help="Pasta de saída")
    opts = parser.parse_args()
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64") or sys.maxsize <= 2**32:
        parser.error("O pacote Windows x64 deve ser gerado com Python x64 em Windows x64.")
    output = opts.output.resolve()
    app_dir = output / APP_DIR.name
    zip_path = output / ZIP_PATH.name
    name = "JH-Bridge-Windows-x64" if opts.onefile else "JH-Bridge"
    sep = os.pathsep
    args = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--noupx",
        "--onefile" if opts.onefile else "--onedir", "--windowed",
        "--distpath", str(output), "--name", name,
        "--icon", str(ROOT / "app" / "resources" / "logo.ico"),
        "--add-data", f"{ROOT / 'app/resources'}{sep}app/resources",
        "--add-data", f"{ROOT / 'knowledge'}{sep}knowledge",
        "--add-data", f"{ROOT / 'demo'}{sep}demo",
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
    ]
    licenses = extra_licenses()
    if opts.onefile:
        for item in ("LICENSE.md", "THIRD_PARTY_NOTICES.md", "LICENSES"):
            target = "LICENSES" if item == "LICENSES" else "."
            args.extend(["--add-data", f"{ROOT / item}{sep}{target}"])
        for src, package in licenses:
            args.extend(["--add-data", f"{src}{sep}LICENSES/{package}"])
    # Evita reutilizar código de uma compilação anterior, inclusive quando os
    # dois formatos são gerados enquanto há alterações no projeto.
    work = ROOT / "build"
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pacote-", dir=work) as staging:
        run([*args, "--specpath", staging, "--workpath", staging, str(ROOT / "run.py")])

    if opts.onefile:
        exe = output / f"{name}.exe"
        print("EXE independente:", exe, exe.stat().st_size, "bytes")
        print("SHA256:", checksum(exe))
        return

    exe = app_dir / "JH-Bridge.exe"
    if not exe.exists():
        raise SystemExit("JH-Bridge.exe não foi gerado.")

    # documentação básica e licenças dentro da distribuição
    for guide in ("README.md", "CHANGELOG.md", "mobile/README.md"):
        (app_dir / guide).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / guide, app_dir / guide)
    (app_dir / "docs").mkdir(exist_ok=True)
    for doc in [*(ROOT / "docs").glob("*.md"), ROOT / "docs/jh-bridge.png", ROOT / "docs/leitura-foto.png"]:
        shutil.copy2(doc, app_dir / "docs" / doc.name)
    shutil.copytree(ROOT / "docs/connect", app_dir / "docs/connect", dirs_exist_ok=True)
    lic_dest = app_dir / "LICENSES"
    shutil.copytree(ROOT / "LICENSES", lic_dest, dirs_exist_ok=True)
    for src, package in licenses:
        (lic_dest / package).mkdir(exist_ok=True)
        shutil.copy2(src, lic_dest / package)
    for name in ("THIRD_PARTY_NOTICES.md", "LICENSE.md"):
        src = ROOT / name
        if src.exists():
            shutil.copy2(src, app_dir / name)

    # ZIP
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(app_dir.rglob("*")):
            if path.is_file():
                zf.write(path, Path("JH-Bridge") / path.relative_to(app_dir))
    digest = checksum(zip_path)

    exe_size = exe.stat().st_size
    folder_size = sum(p.stat().st_size for p in app_dir.rglob("*") if p.is_file())
    print("EXE:", exe, exe_size, "bytes")
    print("PASTA:", round(folder_size / (1024 * 1024), 1), "MB")
    print("ZIP:", zip_path, round(zip_path.stat().st_size / (1024 * 1024), 1), "MB")
    print("SHA256:", digest)


if __name__ == "__main__":
    main()
