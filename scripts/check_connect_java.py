"""Interoperação em loopback, sem imprimir o QR nem o código de confirmação."""
from io import BytesIO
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

with tempfile.TemporaryDirectory() as tmp:
    os.environ["JHBRIDGE_DATA_DIR"] = tmp
    lib = os.pathsep.join([tmp, *sys.argv[1:]])
    src = root / "mobile/src/br/com/jh/bridge"
    subprocess.run(["javac", "-cp", lib, "-d", tmp, src/"Channel.java", src/"Snapshot.java",
                    root/"mobile/tests/Interop.java"], check=True)
    svc = AppService(Database(Path(tmp)/"test.db"))
    hub = Connect(svc, seed_demo(svc)["business_id"])
    hub.start("127.0.0.1", port=0, testing=True)
    try:
        qr = json.loads(hub.qr(3, True))
        qr.update(lan="10.0.2.2", port=47653)
        img = BytesIO()
        qrcode.make(json.dumps(qr, separators=(",", ":")), box_size=4).save(img, format="PNG")
        proc = subprocess.Popen(["java","-cp",lib,"br.com.jh.bridge.Interop",str(hub.port)],
                                stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        try:
            print(base64.b64encode(img.getvalue()).decode(),file=proc.stdin,flush=True)
            assert hub.decide(proc.stdout.readline().strip(), True)
            for n in range(3):
                reply = proc.stdout.readline().strip()
                assert reply.startswith("ok ")
                print("Blocos recebidos", reply[3:])
                if n == 0:
                    with svc.db.transaction():
                        svc.db.execute("UPDATE financial_entries SET amount_cents=amount_cents+1 WHERE id="
                                       "(SELECT min(id) FROM financial_entries WHERE entry_type='venda' "
                                       "AND entry_date LIKE '2026-11-%')")
                if n == 2:
                    hub.revoke(next(iter(hub.devices)))
                print("next",file=proc.stdin,flush=True)
            assert proc.stdout.readline().strip() == "OK" and proc.wait(timeout=10) == 0
            print("QR / TLS / assinatura / delta / integridade / revogação OK")
        finally:
            if proc.poll() is None:
                proc.terminate()
    finally:
        hub.stop()
        svc.db.close()
