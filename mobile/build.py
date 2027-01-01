"""Build Android isolada, JDK 21 e Android SDK 36 em Windows."""
import argparse
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.serialization import pkcs12

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from app import __version__
from app.connect.identity import dpapi


def run(*args, env=None):
    subprocess.run([str(a) for a in args], check=True, env=env, cwd=ROOT)


def sign_material(dev):
    folder = Path(os.environ["LOCALAPPDATA"]) / "JHBridgeSigning"
    if "#!sandbox." in str(folder):
        raise RuntimeError("A assinatura exige um perfil Windows persistente.")
    folder.mkdir(exist_ok=True)
    path = folder / ("development.dpapi" if dev else "distribution.dpapi")
    if not path.exists():
        if not opts.initialize:
            raise RuntimeError("Restaure a chave de assinatura ou inicialize a primeira distribuição.")
        key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,
                                           "Bridge Development" if dev else "JH Bridge Mobile")])
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now-timedelta(days=1)).not_valid_after(now+timedelta(days=10958))
                .sign(key, hashes.SHA256()))
        password = secrets.token_hex(32).encode()
        data = pkcs12.serialize_key_and_certificates(b"bridge", key, cert, None,
                                                    serialization.BestAvailableEncryption(password))
        with path.open("xb") as output:
            output.write(dpapi(password + data))
    blob = dpapi(path.read_bytes(), True)
    return blob[:64].decode(), blob[64:]


def package(tmp):
    bt, android = opts.tools.resolve(), opts.android.resolve()
    zxing = opts.zxing.resolve()
    if hashlib.sha256(zxing.read_bytes()).hexdigest() != "71de5d89341b5fcf5dd89da7f44e84d825d0e084cdf3ec77c9abe26b0f0ceb13":
        raise ValueError("ZXing 3.5.4")
    out = opts.out.resolve()
    out.mkdir(exist_ok=True, parents=True)
    classes = tmp / "classes"
    classes.mkdir()
    sources = sorted((ROOT / "src").rglob("*.java"))
    if opts.lab:
        sources.append(ROOT / "tests" / "ConnectLab.java")
    run("javac", "-source", "11", "-target", "11", "-encoding", "UTF-8", "-g:none",
        "-classpath", os.pathsep.join(map(str, [android, zxing])), "-d", classes,
        *sources)
    run("jar", "cf", tmp / "bridge.jar", "-C", classes, ".")
    run("java", "-cp", bt / "lib/d8.jar", "com.android.tools.r8.D8", "--release",
        "--lib", android, "--min-api", "30", "--output", tmp, tmp / "bridge.jar", zxing)
    run(bt / "aapt2.exe", "compile", "--dir", ROOT / "res", "-o", tmp / "res.zip")
    for dev in ([True] if opts.lab else [True, False]):
        name = f"JH-Bridge-v{__version__}-Android" + ("-dev" if dev else "")
        manifest = (ROOT / "AndroidManifest.xml").read_text(encoding="utf8")
        if dev:
            manifest = manifest.replace('debuggable="false"', 'debuggable="true"').replace(
                'package="br.com.jh.bridge"', 'package="br.com.jh.bridge.dev"').replace(
                'android:name=".', 'android:name="br.com.jh.bridge.').replace("Bridge Mobile", "Bridge Teste")
        if opts.lab:
            if not dev:
                raise RuntimeError("O laboratório nunca usa assinatura de distribuição")
            name = "JH-Bridge-AVD-lab"
            manifest = manifest.replace("br.com.jh.bridge.dev", "br.com.jh.bridge.lab31").replace(
                "Bridge Teste", "Bridge Laboratório").replace(
                "</application>", '<provider android:name="br.com.jh.bridge.ConnectLab$Sample" '
                'android:authorities="br.com.jh.bridge.lab31.sample" android:exported="false"/></application>').replace(
                "</manifest>", '<instrumentation android:name="br.com.jh.bridge.ConnectLab" '
                'android:targetPackage="br.com.jh.bridge.lab31"/></manifest>')
        mf = tmp / "AndroidManifest.xml"
        mf.write_text(manifest, encoding="utf8")
        link = [bt / "aapt2.exe", "link", "-I", android, "-A", ROOT / "assets", "--manifest", mf, tmp / "res.zip"]
        unsigned = tmp / "unsigned.apk"
        run(*link, "-o", unsigned)
        with zipfile.ZipFile(unsigned, "a") as apk:
            apk.write(tmp / "classes.dex", "classes.dex", compress_type=zipfile.ZIP_DEFLATED)
        run(bt / "zipalign.exe", "-f", "4", unsigned, tmp / "aligned.apk")
        pw, data = sign_material(dev)
        ks = tmp / "sign.p12"
        ks.write_bytes(data)
        env = dict(os.environ, BRIDGE_SIGNING=pw)
        signed = out / (name + ".apk")
        signer = ["java", "-jar", bt / "lib/apksigner.jar"]
        run(*signer, "sign", "--ks", ks, "--ks-type", "PKCS12", "--ks-pass", "env:BRIDGE_SIGNING",
            "--v4-signing-enabled", "false", "--out", signed, tmp / "aligned.apk", env=env)
        run(*signer, "verify", "--verbose", "--print-certs", signed)
        run(bt / "zipalign.exe", "-c", "4", signed)
        if not dev and opts.bundle:
            tool = opts.bundle.resolve()
            if hashlib.sha256(tool.read_bytes()).hexdigest() != "a099cfa1543f55593bc2ed16a70a7c67fe54b1747bb7301f37fdfd6d91028e29":
                raise ValueError("bundletool 1.18.3")
            run(*link, "--proto-format", "-o", tmp / "base.apk")
            with zipfile.ZipFile(tmp / "base.apk") as res, zipfile.ZipFile(tmp / "base.zip", "w") as module:
                for fn in res.namelist():
                    module.writestr("manifest/" + fn if fn == "AndroidManifest.xml" else fn, res.read(fn))
                module.write(tmp / "classes.dex", "dex/classes.dex")
            aab = out / (name + ".aab")
            run("java", "-jar", tool, "build-bundle", f"--modules={tmp / 'base.zip'}",
                f"--output={aab}", "--overwrite")
            run("jarsigner", "-keystore", ks, "-storetype", "PKCS12", "-storepass:env",
                "BRIDGE_SIGNING", aab, "bridge", env=env)
            run("jarsigner", "-verify", aab)
            run("java", "-jar", tool, "validate", f"--bundle={aab}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for flag in ("tools", "android", "zxing", "out", "bundle"):
        parser.add_argument("--" + flag, type=Path, required=flag != "bundle")
    parser.add_argument("--initialize", action="store_true")
    parser.add_argument("--lab", action="store_true", help="Gera exclusivamente a instrumentação de emulador")
    opts = parser.parse_args()
    if opts.lab and (opts.bundle or opts.initialize):
        parser.error("Use --lab com uma identidade de desenvolvimento existente, sem --bundle ou --initialize")
    with tempfile.TemporaryDirectory() as temp:
        package(Path(temp))
