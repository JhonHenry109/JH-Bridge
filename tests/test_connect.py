"""Somente loopback temporário e empresas sintéticas."""
import base64
import io
import json
import socket
import ssl
import sys
import time
from contextlib import closing

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.connect.inbox import check_name, validate, LIMIT
from app.connect.identity import digest, dpapi
from app.connect.server import Connect, send, receive, private
from app.connect.snapshot import project, sync, encode

windows = pytest.mark.skipif(sys.platform != "win32", reason="DPAPI")


@pytest.fixture
def live(demo_service):
    svc, demo = demo_service
    hub = Connect(svc, demo["business_id"])
    assert not hub.running
    hub.start("127.0.0.1", port=0, testing=True)
    yield hub
    hub.stop()


def tls(hub):
    import cryptography.x509 as x
    raw = dpapi((hub.folder / "identity.dpapi").read_bytes(), True)
    cert = x.load_pem_x509_certificate(raw[raw.index(b"-----BEGIN CERTIFICATE"):])
    ctx = ssl.create_default_context(cadata=cert.public_bytes(serialization.Encoding.PEM).decode())
    return ctx.wrap_socket(socket.create_connection(("127.0.0.1", hub.port), 6),
                           server_hostname="JH Bridge Connect")


def hello(hub, invite, key):
    pub = key.public_key().public_bytes(serialization.Encoding.DER,
                                        serialization.PublicFormat.SubjectPublicKeyInfo)
    return dict(v=1, op="pair", token=invite["token"], public=base64.b64encode(pub).decode())


def proof(conn, key):
    r = receive(conn)
    sig = key.sign(r["challenge"].encode(), ec.ECDSA(hashes.SHA256()))
    send(conn, {"signature": base64.b64encode(sig).decode()})
    return receive(conn)


def paired(hub, files=True, accept=True):
    invite = json.loads(hub.qr(3, True, files))
    key = ec.generate_private_key(ec.SECP256R1())
    with tls(hub) as con:
        send(con, hello(hub, invite, key))
        code = proof(con, key)["code"]
        assert not hub.decide("invalid", True)
        assert hub.decide(code, accept)
        r = receive(con)
        if not accept:
            assert r["error"] == "denied"
            return
    with tls(hub) as con:
        send(con, hello(hub, invite, key))
        assert receive(con)["error"] == "denied"
    return key, r["device"]


def query(hub, pair, payload, upload=False, ack=True):
    key, device = pair
    with tls(hub) as con:
        send(con, dict(v=1, op="upload" if upload else "sync", device=device))
        assert proof(con, key)["ok"]
        send(con, payload)
        r = receive(con, 2000000)
        if ack and not upload:
            send(con, {"ack": r["cursor"]})
            assert receive(con)["ok"]
        return r


@windows
def test_pair_reject_interrupt_expire_replay(live):
    paired(live, accept=False)
    assert not live.devices
    key = ec.generate_private_key(ec.SECP256R1())
    invite = json.loads(live.qr())
    live.invite["until"] = time.monotonic() - 1
    with tls(live) as con:
        send(con, hello(live, invite, key))
        assert receive(con)["error"] == "denied"
    invite = json.loads(live.qr())
    with tls(live) as con:
        send(con, hello(live, invite, key))
        proof(con, key)
    live.cancel()
    assert not live.devices
    assert paired(live)[1] in live.devices


@windows
def test_credentials_and_revocation(live):
    key, did = paired(live, False)
    with tls(live) as con:
        send(con, dict(v=1, op="sync", device=did))
        assert proof(con, ec.generate_private_key(ec.SECP256R1()))["error"] == "denied"
    for op, v in [("upload", 1), ("admin", 1), ("sync", 2)]:
        with tls(live) as con:
            send(con, dict(v=v, op=op, device=did))
            assert receive(con)["error"] == "denied"
    live.devices[did]["expires"] = 1
    with tls(live) as con:
        send(con, dict(v=1, op="sync", device=did))
        assert receive(con)["error"] == "expired"
    live.revoke(did)
    assert not Connect(live.service, live.bid).devices
    with tls(live) as con:
        send(con, dict(v=1, op="sync", device=did))
        assert receive(con)["error"] == "revoked"


@windows
def test_finance_incremental_recovery(live):
    pair = paired(live)
    first = query(live, pair, {"cursor": ""}, ack=False)
    replay = query(live, pair, {"cursor": first["cursor"]})
    assert replay["base"] == "" and replay["put"] == first["put"]
    blocks = {k: json.loads(v) for k, v in replay["put"].items()}
    assert blocks["finance"]["resultado_cents"] == 40000
    assert blocks["finance"]["faturamento_cents"] == 400000
    assert blocks["history"][-2]["result_cents"] == 30000
    assert blocks["cash"]["closing_balance_cents"] is None
    assert blocks["goals"][0]["target_cents"] == 500000
    assert blocks["alerts"] and blocks["tips"] and blocks["categories"]
    assert not query(live, pair, {"cursor": first["cursor"]})["put"]
    svc = live.service
    entry = blocks["order"][0]
    with svc.db.transaction():
        svc.db.execute("UPDATE financial_entries SET amount_cents=12345 WHERE id=?", (entry,))
    changed = query(live, pair, {"cursor": first["cursor"]})
    assert "e" + entry in changed["put"] and "company" not in changed["put"]
    svc.delete_entry(live.bid, int(entry))
    deleted = query(live, pair, {"cursor": changed["cursor"]})
    assert "e" + entry in deleted["delete"]
    assert query(live, pair, {"cursor": "lost"})["base"] == ""


@windows
def test_document_receipt_integrity_and_scope(live, tmp_path):
    pair = paired(live)
    raw = b"data;valor\n2026-10-10;20\n"
    msg = dict(name="Ensaio.csv", content=base64.b64encode(raw).decode(),
               sha=digest(raw), id="a"*32)
    assert query(live, pair, dict(msg, sha="0"*64), True)["error"] == "denied"
    r = query(live, pair, msg, True)
    assert r["status"] == "received" and query(live, pair, msg, True) == r
    assert query(live, pair, dict(msg, id="b"*32), True) == r
    box = live.inbox
    assert not box.pending("other") and not box.statuses(live.scope, "other")
    rows = box.pending(live.scope)
    assert len(rows) == 1
    dest = tmp_path / "Ensaio.csv"
    dest.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        box.finish(live.scope, rows[0][0], tmp_path)
    assert dest.read_bytes() == b"existing"
    (tmp_path / "safe").mkdir()
    box.finish(live.scope, rows[0][0], tmp_path / "safe")
    assert (tmp_path / "safe" / dest.name).read_bytes() == raw
    assert box.statuses(live.scope, pair[1])[msg["id"]] == "saved"


@windows
def test_scope_and_restart(live):
    p = paired(live, False)
    service = live.service
    alternate = service.create_business({"name": "Somente local"})
    other = Connect(service, alternate.id)
    assert not other.devices
    with pytest.raises(PermissionError):
        project(service, alternate.id, live.scope, 3, True)
    old_port = live.port
    pin = live.pin
    live.stop()
    with pytest.raises(OSError):
        with closing(socket.create_connection(("127.0.0.1", old_port), .4)):
            pass
    live.start("127.0.0.1", port=0, testing=True)
    assert live.pin == pin
    assert "Somente local" not in str(query(live, p, {"cursor": ""}))


@pytest.mark.parametrize("name", ["../a.pdf", "a.exe", "a/b.png", "CON.csv", "a..jpg", "a.csv:doc", "\\z.pdf"])
def test_name(name):
    with pytest.raises(ValueError):
        check_name(name)


@pytest.mark.parametrize("ext,body", [(".xlsx", b"bad"), (".pdf", b"%PDF-not-valid"),
                                    (".jpg", b"none"), (".csv", b"a;b\n1;=bad"),
                                    (".png", b"x"*(LIMIT+1))], ids=["book","pdf","photo","formula","large"])
def test_invalid_file(ext, body):
    with pytest.raises(Exception):
        validate(body, ext)


def test_formats():
    from PIL import Image
    from openpyxl import Workbook
    from pypdf import PdfWriter
    for fmt in ["PNG", "JPEG"]:
        stream = io.BytesIO()
        Image.new("RGB", (80, 100)).save(stream, fmt)
        validate(stream.getvalue(), "." + fmt.lower())
    stream = io.BytesIO()
    doc = PdfWriter()
    doc.add_blank_page(width=100, height=100)
    doc.write(stream)
    validate(stream.getvalue(), ".pdf")
    stream = io.BytesIO()
    wb = Workbook()
    wb.active.append(["Data", "Valor"])
    wb.save(stream)
    validate(stream.getvalue(), ".xlsx")


def test_revisions():
    full, prev = sync({"x": None, "a": 1}, "", None)
    delta, rev = sync({"y": 2, "a": 1}, full["cursor"], prev)
    assert delta["put"] == {"y": "2"} and delta["delete"] == ["x"]
    assert sync({"a": 1, "y": 2}, rev[0], rev)[0]["cursor"] == rev[0]
    assert b"null" in encode(full)


def test_private():
    assert not private("0.0.0.0") and not private("127.0.0.1")
    assert private("100.64.0.1") and private("10.0.0.1")


@pytest.fixture
def panel(qapp, live, monkeypatch):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QDialog, QPushButton
    from app.ui import connect_dialog

    # Nenhum adaptador da máquina deve participar do ensaio.
    monkeypatch.setattr(connect_dialog, "QNetworkInterface", SimpleNamespace(allInterfaces=lambda: []))
    owner = QDialog()
    owner.business = SimpleNamespace(name="Empresa de ensaio")
    owner.connect_service = live
    owner.connect_button = QPushButton(owner)
    view = connect_dialog.ConnectDialog(owner)
    view.show()
    qapp.processEvents()
    try:
        yield view
    finally:
        view.reject()
        owner.close()


@windows
def test_panel_approve_and_revoke(panel, live, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    panel.files.setChecked(True)
    panel.details.setChecked(False)
    panel.months.setCurrentIndex(0)
    panel.pair.click()
    assert not panel.files.isEnabled()
    assert not panel.visual.pixmap().isNull()
    key = ec.generate_private_key(ec.SECP256R1())
    with tls(live) as con:
        send(con, hello(live, live.invite, key))
        code = proof(con, key)["code"]
        panel.refresh()
        assert panel.yes.isVisible() and code in panel.visual.text()
        panel.yes.click()
        linked = receive(con)
    panel.refresh()
    assert panel.devices.count() == 1 and panel.files.isEnabled()
    device = live.devices[linked["device"]]
    assert device["files"] and not device["details"] and device["months"] == 1
    assert code not in panel.visual.text()
    panel.devices.setCurrentRow(0)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.No)
    panel.revoke()
    assert panel.devices.count() == 1
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    panel.revoke()
    assert not live.devices and not panel.devices.count()


@windows
def test_panel_close_cancels_pending_code(panel, live):
    panel.pair.click()
    key = ec.generate_private_key(ec.SECP256R1())
    with tls(live) as con:
        send(con, hello(live, live.invite, key))
        assert "code" in proof(con, key)
        panel.reject()
        assert receive(con)["error"] == "denied"
    assert not live.devices and not live.invite and not live.pending
    assert live.running


@windows
def test_panel_inbox_copy(panel, live, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    pair = paired(live)
    data = b"data;valor\n2026-11-10;12\n"
    msg = dict(name="Exemplo.csv", content=base64.b64encode(data).decode(),
               sha=digest(data), id="e"*32)
    query(live, pair, msg, True)
    panel.refresh()
    assert panel.inbox.count() == 1
    assert panel.inbox.item(0).text().startswith(msg["name"])
    panel.inbox.setCurrentRow(0)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: "")
    panel.finish(True)
    assert panel.inbox.count() == 1
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: str(tmp_path))
    panel.finish(True)
    assert (tmp_path / msg["name"]).read_bytes() == data
    assert panel.inbox.count() == 0
    assert live.inbox.statuses(live.scope, pair[1])[msg["id"]] == "saved"


@windows
def test_workspace_phone_scope_month_and_queue(live):
    svc = live.service
    home = live.scope
    pair = paired(live, False)
    did = pair[1]
    other = svc.create_business({"name": "Loja de ensaio"})
    live.switch_business(other.id)
    alt = live.scope
    assert live.running and home != alt
    req = {"cursor": "", "catalog": True}
    def fetch(**args):
        data = query(live, pair, {**req, **args})["put"]
        return {k: json.loads(v) for k, v in data.items()}

    initial = fetch()
    assert initial["selection"]["scope"] == home
    assert not initial["selection"]["files"] and not initial["selection"]["periods"]
    assert "Loja de ensaio" not in str(initial)
    assert query(live, pair, dict(req, scope=alt), ack=False)["error"] == "scope"
    assert query(live, pair, dict(req, period="2026-10"), ack=False)["error"] == "period"
    live.permissions(did, [alt], True, True)
    changed = fetch(period="2026-10")
    assert changed["finance"]["resultado_cents"] == 30000
    assert changed["selection"]["files"] and len(changed["selection"]["choices"]) == 2
    assert query(live, pair, dict(req, period="2026-13"), ack=False)["error"] == "period"
    assert fetch(scope=alt)["company"]["name"] == "Loja de ensaio"
    assert fetch()["finance"]["resultado_cents"] == 40000
    raw = b"data;valor\n2026-10-10;20\n"
    msg = dict(name="Ensaio.csv", content=base64.b64encode(raw).decode(), scope=home,
               sha=digest(raw), id="e"*32)
    assert query(live, pair, msg, True)["status"] == "received"
    assert not live.inbox.pending(alt) and len(live.inbox.pending(home)) == 1
    assert query(live, pair, dict(msg, scope="c"*32), True)["error"] == "scope"
    assert query(live, pair, dict(msg, name="CON.csv"), True)["error"] == "filename"
    live.permissions(did, [], False, True)
    assert query(live, pair, dict(msg, scope=alt), True)["error"] == "scope"
    assert "Loja de ensaio" not in str(fetch())


@windows
def test_legacy_registry_remember_and_disable(live):
    svc = live.service
    pair = paired(live, False)
    did = pair[1]
    path = live.folder / (live.scope + ".dpapi")
    old = json.loads(dpapi(path.read_bytes(), True))
    for k in ("home", "allowed", "browse"):
        old[did].pop(k)
    path.write_bytes(dpapi(encode(old)))
    other = svc.create_business({"name": "Outra loja"})
    live.stop()
    hub = Connect(svc, other.id, workspace=True)
    assert not hub.saved_network()
    assert hub.devices[did]["allowed"] == [live.scope] and not hub.devices[did]["browse"]
    hub.start("127.0.0.1", port=0, testing=True)
    try:
        hub.remember()
        assert b"127.0.0.1" not in (hub.folder / "network.dpapi").read_bytes()
        hub.permissions(did, [hub.scope], True, True)
        restored = Connect(svc, other.id, workspace=True)
        assert restored.saved_network()["lan"] == "127.0.0.1"
        assert restored.devices[did]["files"] and restored.devices[did]["browse"]
        assert query(hub, pair, {"cursor": ""})["put"]["finance"]
        hub.remember(False)
        assert not restored.saved_network()
    finally:
        hub.stop()


@windows
def test_quick_connect(panel, live):
    panel.quick_connect()
    assert live.invite["rights"]["files"] and live.invite["rights"]["browse"]
    assert not panel.visual.pixmap().isNull()
    assert panel.extra.isHidden()
    panel.reject()
    assert live.running and not live.invite
