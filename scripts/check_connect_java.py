"""Interoperação em loopback, sem imprimir o QR nem o código de confirmação."""
import argparse
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import qrcode

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from app.connect.server import Connect
from app.services.demo_service import seed_demo
from app.services.app_service import AppService
from app.core.db import Database

parser = argparse.ArgumentParser()
parser.add_argument("zxing", type=Path)
parser.add_argument("jsonjar", type=Path)
parser.add_argument("--art", help="Serial de emulador Android descartável")
parser.add_argument("--android", type=Path)
parser.add_argument("--d8", type=Path)
parser.add_argument("--virtual-lan", action="store_true", help="Use a rede do AVD e o endereço de loopback do host")
args = parser.parse_args()
if args.virtual_lan and not args.art:
    parser.error("A rede virtual é exclusiva de --art")
if args.art:
    if not args.art.startswith("emulator-") or not args.android or not args.d8:
        parser.error("Selecione um emulador, android.jar e d8.jar")
    adb = ["adb", "-s", args.art]
    if subprocess.check_output(adb + ["shell", "getprop", "ro.kernel.qemu"]).strip() != b"1":
        raise RuntimeError("Exige emulador")
with tempfile.TemporaryDirectory() as tmp:
    os.environ["JHBRIDGE_DATA_DIR"] = tmp
    lib = os.pathsep.join([tmp, str(args.zxing), str(args.android if args.art else args.jsonjar)])
    src = root / "mobile/src/br/com/jh/bridge"
    subprocess.run(["javac", "-source", "11", "-target", "11", "-cp", lib, "-d", tmp, src/"Channel.java", src/"Snapshot.java",
                    root/"mobile/tests/Interop.java"], check=True)
    if args.art:
        classes, dex = Path(tmp)/"classes.jar", Path(tmp)/"test.jar"
        subprocess.run(["jar","cf",classes,"-C",tmp,"br"], check=True)
        subprocess.run(["java","-cp",args.d8,"com.android.tools.r8.D8","--min-api","30",
                        "--lib",args.android,"--output",dex,classes,args.zxing],check=True)
        remote = "/data/local/tmp/bridge-" + os.urandom(8).hex() + ".jar"
        subprocess.run(adb + ["push",str(dex),remote],check=True)
    svc = AppService(Database(Path(tmp)/"test.db"))
    hub = Connect(svc, seed_demo(svc)["business_id"])
    hub.start("127.0.0.1", port=47653 if args.virtual_lan else 0, testing=True)
    reverse = None
    try:
        cmd = ["java","-cp",lib,"br.com.jh.bridge.Interop",str(hub.port)]
        if args.art:
            if args.virtual_lan:
                port = "virtual"
            else:
                port = subprocess.check_output(adb + ["reverse","tcp:0","tcp:"+str(hub.port)]).strip().decode()
                assert port.isdecimal()
                reverse = "tcp:" + port
            cmd = adb + ["shell","-T","dalvikvm","-cp",remote,"br.com.jh.bridge.Interop",port]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        try:
            assert proc.stdout.readline().strip()=="ready"
            qr = json.loads(hub.qr(3, True, True))
            qr.update(lan="10.0.2.2", port=47653)
            img = qrcode.make(json.dumps(qr, separators=(",", ":")), box_size=4).convert("L")
            print(base64.b64encode(img.tobytes()).decode(),file=proc.stdin,flush=True)
            assert hub.decide(proc.stdout.readline().strip(), True)
            for n in range(3):
                reply = proc.stdout.readline().strip()
                assert reply.startswith("ok ")
                assert int(reply[3:]) == (79, 5, 0)[n]
                print("Blocos recebidos", reply[3:])
                if n == 0:
                    with svc.db.transaction():
                        svc.db.execute("UPDATE financial_entries SET amount_cents=amount_cents+1 WHERE id="
                                       "(SELECT min(id) FROM financial_entries WHERE entry_type='venda' "
                                       "AND entry_date LIKE '2026-11-%')")
                if n == 2:
                    home = hub.scope
                    hub.switch_business(svc.create_business({"name": "Loja de ensaio"}).id)
                    hub.permissions(next(iter(hub.devices)), [hub.scope], True, True)
                print("next",file=proc.stdin,flush=True)
            assert proc.stdout.readline().strip() == "selection"
            print("Outubro, outra empresa e retorno a novembro no mesmo vínculo OK")
            assert proc.stdout.readline().strip()=="receipt"
            assert len(hub.inbox.pending(home)) == 1 and not hub.inbox.pending(hub.scope)
            print("Dois envios, um recibo na caixa")
            hub.revoke(next(iter(hub.devices)))
            print("next",file=proc.stdin,flush=True)
            assert proc.stdout.readline().strip() == "OK" and proc.wait(timeout=45) == 0
            if args.virtual_lan:
                print("Rede virtual AVD / segunda rota simulada / retorno à primeira rota OK")
            print("QR / TLS / assinatura / delta / integridade / revogação OK")
        finally:
            if proc.poll() is None:
                proc.terminate()
    finally:
        hub.stop()
        svc.db.close()
        if args.art:
            if reverse:
                subprocess.run(adb + ["reverse","--remove",reverse], check=False)
            # The emulator is disposable. Leave its test JAR until the AVD is retired.
