"""Ensaios locais da interface e do cofre. Não compila código de teste no APK."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "mobile/tests"
sys.path.insert(0, str(ROOT))


def verify(path, expected):
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Verifique a dependência de ensaio " + path.name)


def sample(output, folder):
    from app.services.app_service import AppService
    from app.services.demo_service import seed_demo
    from app.core.db import Database
    from app.connect.server import Connect
    from app.connect.snapshot import encode, project, sync
    svc = AppService(Database(folder / "demo.db"))
    try:
        hub = Connect(svc, seed_demo(svc)["business_id"])
        state = project(svc, hub.bid, hub.scope, 3, True)
        state["receipts"] = {}
        state["selection"] = dict(scope=hub.scope, period="", periods=["2026-11", "2026-10"],
                                  choices=[dict(id=hub.scope, name=state["company"]["name"]),
                                           dict(id="b"*32, name="Loja de ensaio")],
                                  files=True, vpn="")
        if not state["company"]["demo"] or state["finance"]["resultado_cents"] != 40000:
            raise ValueError("A demonstração não corresponde à referência")
        (output / "snapshot.json").write_bytes(encode(sync(state, "", None)[0]))
    finally:
        svc.db.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lab", required=True, type=Path, help="Pasta de ensaios com lib/ e os dois JARs Android")
    parser.add_argument("--android", required=True, type=Path, help="android.jar da plataforma 36")
    parser.add_argument("--zxing", required=True, type=Path)
    args = parser.parse_args()
    base = args.lab.resolve()
    sdk = base / "android-all-11-robolectric-6757853.jar"
    instrumented = base / "android-all-instrumented-11-robolectric-6757853-i7.jar"
    verify(sdk, "62f577ca49f62f0da5d6a2a839d80ef377054b9ccd14811035593bf351295b31")
    verify(instrumented, "7f4accae465a47e75e7591877b98e71fb982a908cffc4ba4b3ca0319cb6a0a10")
    verify(args.zxing, "71de5d89341b5fcf5dd89da7f44e84d825d0e084cdf3ec77c9abe26b0f0ceb13")
    locks = json.loads((LAB / "lab-lock.json").read_text(encoding="utf8"))
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        os.environ["JHBRIDGE_DATA_DIR"] = d
        classes = folder / "classes"
        classes.mkdir()
        libraries = []
        for n, h in locks.items():
            if n.endswith(".aar"):
                archive = base / "lib" / n
                verify(archive, h)
                with zipfile.ZipFile(archive) as z:
                    (folder / (archive.stem + ".jar")).write_bytes(z.read("classes.jar"))
        for n, h in locks.items():
            if n.endswith(".jar"):
                item = folder / n if (folder / n).exists() else base / "lib" / n
                verify(item, h)
                libraries.append(str(item))
        sample(base, folder)
        cp = os.pathsep.join([str(args.zxing.resolve()), *libraries])
        src = ROOT / "mobile/src/br/com/jh/bridge"
        subprocess.run(["javac", "-encoding", "UTF-8", "-cp", str(args.android.resolve())+os.pathsep+cp,
                        "-d", classes, *sorted(src.glob("*.java")), LAB/"AndroidUiTest.java"], check=True)
        subprocess.run(["java", "-Xmx1700m", f"-Duser.home={base}", f"-Dlab={base}",
                        f"-Drobolectric.dependency.dir={base}", "-Drobolectric.offline=true",
                        "-cp", os.pathsep.join([str(classes), cp, str(sdk)]),
                        "org.junit.runner.JUnitCore", "br.com.jh.bridge.AndroidUiTest"], check=True, cwd=base)


if __name__ == "__main__":
    main()
