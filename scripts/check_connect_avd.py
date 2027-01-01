"""Ensaio em AVD de uso exclusivo. O operador desbloqueia o Android pelo próprio sistema."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time

import qrcode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.connect.server import Connect
from app.core.db import Database
from app.services.app_service import AppService
from app.services.demo_service import seed_demo

PKG = "br.com.jh.bridge.lab31"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(serial, output):
    require(re.fullmatch(r"emulator-\d+", serial), "Exige o serial de um emulador descartável")
    adb = ["adb", "-s", serial]

    def call(*args, data=None, check=True):
        result = subprocess.run([*adb, *args], input=data, capture_output=True, timeout=150)
        if check and result.returncode:
            raise RuntimeError("O emulador não concluiu a operação de laboratório")
        return result.stdout

    require(call("shell", "getprop", "ro.kernel.qemu").strip() == b"1", "Exige emulador")
    require(call("shell", "getprop", "sys.boot_completed").strip() == b"1", "Aguarde a inicialização")
    require(call("shell", "pm", "path", PKG).startswith(b"package:"), "Instale o APK de laboratório")
    output.mkdir(parents=True, exist_ok=False)
    run_id = secrets.token_hex(8)
    prefix = "files/" + run_id + "."

    def deliver(name, data=b"ready"):
        # A ponte do Windows pode interromper a escrita binária em 0x1a.
        require(name in {"qr", "update", "disconnect", "reconnect", "revoke"}, "Etapa desconhecida")
        name = prefix + name
        temp = name + ".part"
        call("shell", "-T", f"run-as {PKG} sh -c 'umask 077; base64 -d > {temp}'",
             data=base64.b64encode(data) + b"\n")
        digest = call("shell", "run-as", PKG, "sha256sum", temp).decode().split()[0]
        require(digest == hashlib.sha256(data).hexdigest(), "Arquivo de ensaio truncado")
        call("shell", "run-as", PKG, "mv", temp, name)

    def capture(name):
        encoded = call("exec-out", "run-as", PKG, "base64", prefix + name + ".png")
        image = base64.b64decode(encoded)
        require(image.startswith(b"\x89PNG") and b"IEND" in image[-12:], "Captura incompleta")
        (output / (name + ".png")).write_bytes(image)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        os.environ["JHBRIDGE_DATA_DIR"] = d
        service = AppService(Database(Path(d) / "demo.db"))
        hub = Connect(service, seed_demo(service)["business_id"])
        home = hub.bid
        other = service.create_business({"name": "Loja de ensaio"})
        hub.switch_business(other.id)
        second = hub.scope
        hub.switch_business(home)
        proc = None
        try:
            hub.start("127.0.0.1", testing=True)
            proc = subprocess.Popen([*adb, "shell", "am", "instrument", "-w", "-e", "run", run_id,
                                     PKG + "/br.com.jh.bridge.ConnectLab"], stdout=subprocess.DEVNULL)
            previous, cursor = "", ""
            linked = updated = disconnected = reconnected = revoked = False
            deadline = time.monotonic() + 1200
            while time.monotonic() < deadline:
                state = call("exec-out", "run-as", PKG, "cat", prefix+"state", check=False).decode().strip()
                if not re.fullmatch(r"[a-z]+\d?( [\w]+)?", state) or state == previous:
                    require(proc.poll() is None, "A instrumentação foi encerrada antes da confirmação")
                    time.sleep(1)
                    continue
                previous = state
                step = state.split()[0]
                print("Etapa", step, flush=True)
                if step == "auth":
                    print("Confirme o bloqueio de tela no próprio emulador.", flush=True)
                elif step == "qr":
                    invite = json.loads(hub.qr(1, False, True, allowed=[second], browse=True))
                    invite["lan"] = "10.0.2.2"
                    png = io.BytesIO()
                    qrcode.make(json.dumps(invite, separators=(",", ":")), box_size=6).save(png, format="PNG")
                    deliver("qr", png.getvalue())
                elif step == "confirm":
                    require(not linked and hub.decide(state.split()[1], True), "Código ou prazo inválido")
                    linked = True
                    print("Códigos conferidos automaticamente", flush=True)
                elif step == "update":
                    require(linked and len(hub.history) == 1, "Falta a confirmação da primeira cópia")
                    cursor = next(iter(hub.history.values()))[0]
                    with service.db.transaction():
                        service.db.execute("UPDATE financial_entries SET amount_cents=amount_cents+1 WHERE id="
                                           "(SELECT min(id) FROM financial_entries WHERE entry_type='venda' "
                                           "AND entry_date LIKE '2026-11-%')")
                    hub.switch_business(other.id)
                    updated = True
                    deliver(step)
                elif step == "disconnect":
                    require(updated and cursor != next(iter(hub.history.values()))[0], "Revisão não avançou")
                    print("PC e Android confirmaram a mudança de 40000 para 40001 centavos", flush=True)
                    hub.switch_business(home)
                    hub.stop()
                    disconnected = True
                    deliver(step)
                elif step == "reconnect":
                    require(disconnected and not hub.running and not hub.inbox.pending(hub.scope),
                            "O documento chegou antes da reconexão")
                    hub.start("127.0.0.1", testing=True)
                    reconnected = True
                    deliver(step)
                elif step == "revoke":
                    require(reconnected and len(hub.inbox.pending(hub.scope)) == 1, "Recibo ausente ou duplicado")
                    hub.revoke(next(iter(hub.devices)))
                    revoked = True
                    deliver(step)
                elif step == "done":
                    require(revoked and not hub.devices, "Vínculo ainda ativo")
                    print("Fila offline, recibo único e revogação confirmados", flush=True)
                    for name in ("before", "after", "pending", "receipt", "revoked"):
                        capture(name)
                    print("Cinco capturas da empresa fictícia", flush=True)
                    return
                elif step == "failed":
                    raise RuntimeError("Falha na instrumentação. Confira a última etapa e o estado do emulador")
            raise TimeoutError("Tempo de laboratório excedido")
        finally:
            hub.stop()
            service.db.close()
            if proc is not None and proc.poll() is None:
                proc.terminate()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--art", required=True)
    parser.add_argument("--output", type=Path, required=True, help="Nova pasta exclusiva de capturas")
    args = parser.parse_args()
    run(args.art, args.output)
