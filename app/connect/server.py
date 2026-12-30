"""TLS 1.3, um desafio e uma operação por conexão."""
import base64
import hmac
import ipaddress
import json
import logging
import secrets
import re
import socket
import struct
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from .identity import dpapi, identity
from .inbox import Inbox
from .snapshot import encode, project, sync

PORT = 47653
NETWORKS = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")))
log = logging.getLogger("connect")


def private(ip):
    return any(ipaddress.ip_address(ip) in net for net in NETWORKS)


def send(sock, data):
    payload = encode(data)
    if len(payload) > 2_000_000:
        raise ValueError()
    sock.sendall(struct.pack(">I", len(payload)) + payload)


def receive(sock, limit=4096):
    deadline = time.monotonic() + 20

    def read(n):
        data = bytearray()
        while len(data) < n:
            if time.monotonic() > deadline:
                raise TimeoutError()
            block = sock.recv(min(65536, n - len(data)))
            if not block:
                raise ConnectionError()
            data.extend(block)
        return data
    n, = struct.unpack(">I", read(4))
    if not 0 < n <= limit:
        raise ValueError()
    obj = json.loads(read(n))
    if not isinstance(obj, dict):
        raise ValueError()
    return obj


class Connect:
    def __init__(self, service, bid):
        self.service, self.bid = service, bid
        key = f"connect.{bid}"
        self.scope = service.get_setting(key)
        if not self.scope:
            self.scope = secrets.token_hex(16)
            service.set_setting(key, self.scope)
        if not re.fullmatch("[a-f0-9]{32}", self.scope):
            raise ValueError("Escopo inválido")
        self.folder = Path(service.db.path).parent / "connect"
        self.folder.mkdir(exist_ok=True)
        self.registry = self.folder / (self.scope + ".dpapi")
        self.devices = json.loads(dpapi(self.registry.read_bytes(), True)) if self.registry.exists() else {}
        self.inbox = Inbox(self.folder)
        self.lock = threading.RLock()
        self.slots = threading.BoundedSemaphore(4)
        self.busy = threading.Lock()
        self.attempts = deque()
        self.history = {}
        self.listeners, self.active = [], set()
        self.invite = self.pending = None
        self.running = False
        self.generation = 0

    def _save(self):
        tmp = self.registry.with_suffix(".tmp")
        tmp.write_bytes(dpapi(encode(self.devices)))
        tmp.replace(self.registry)

    def start(self, lan, vpn="", port=PORT, *, testing=False):
        if self.running:
            raise ValueError()
        self.testing = testing
        self.ctx, self.pin = identity(self.folder)
        self.lan, self.vpn = lan, vpn
        try:
            for ip in filter(None, [lan, vpn]):
                if not private(ip) and not (testing and ip == "127.0.0.1"):
                    raise ValueError()
                listener = socket.socket()
                self.listeners.append(listener)
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                listener.bind((ip, port))
                self.port = listener.getsockname()[1]
                listener.listen(5)
                listener.settimeout(.5)
            if not lan:
                raise ValueError()
            self.pool = ThreadPoolExecutor(max_workers=4)
            self.running = True
            for listener in self.listeners:
                threading.Thread(target=self._accept, args=(listener, self.generation), daemon=True).start()
            log.info("Connect iniciado")
        except Exception:
            self.stop()
            raise

    def stop(self):
        with self.lock:
            self.running = False
            self.generation += 1
            self.cancel()
            for sock in self.listeners + list(self.active):
                with suppress(OSError):
                    sock.shutdown(socket.SHUT_RDWR)
                sock.close()
            self.listeners.clear()
        if hasattr(self, "pool"):
            self.pool.shutdown(wait=True)
        log.info("Connect encerrado")

    def cancel(self):
        with self.lock:
            self.invite = self.pairing = None
            if self.pending:
                self.pending["event"].set()
                self.pending = None

    def qr(self, months=3, details=False, files=False):
        with self.lock:
            if not self.running or months not in (1, 3, 6):
                raise ValueError()
            self.cancel()
            token = secrets.token_hex(32)
            self.invite = dict(token=token, until=time.monotonic() + 120,
                               rights=dict(months=months, details=details, files=files))
            return encode(dict(v=1, lan=self.lan, vpn=self.vpn, pin=self.pin,
                               token=token, port=self.port)).decode()

    def decide(self, code, accept):
        with self.lock:
            req = self.pending
            if not req or req["code"] != code or time.monotonic() >= req["until"]:
                return False
            req["approved"] = accept
            req["event"].set()
            self.pending = None
            return True

    def revoke(self, did):
        with self.lock:
            self.devices.pop(did, None)
            self.history.pop(did, None)
            self._save()
            log.info("Dispositivo revogado")

    def _accept(self, listener, generation):
        while self.running and generation == self.generation:
            try:
                sock, (addr, _) = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with self.lock:
                now = time.monotonic()
                while self.attempts and self.attempts[0] < now - 60:
                    self.attempts.popleft()
                if (generation != self.generation or len(self.attempts) >= 80 or
                        not (private(addr) or self.testing and addr == "127.0.0.1")
                        or not self.slots.acquire(False)):
                    sock.close()
                    continue
                self.attempts.append(now)
                self.pool.submit(self._handle, sock, generation)

    def _handle(self, sock, generation):
        try:
            sock.settimeout(8)
            with self.ctx.wrap_socket(sock, server_side=True, do_handshake_on_connect=False) as tls:
                with self.lock:
                    if generation != self.generation:
                        return
                    self.active.add(tls)
                try:
                    tls.do_handshake()
                    self._session(tls, generation)
                except (ValueError, KeyError, TypeError, InvalidSignature, PermissionError, RecursionError):
                    log.warning("Connect recusou uma solicitação")
                    send(tls, {"error": "denied"})
                finally:
                    with self.lock:
                        self.active.discard(tls)
        except OSError:
            pass
        except Exception:
            log.warning("Connect interrompeu uma operação")
        finally:
            sock.close()
            self.service.db.close()
            self.slots.release()

    def _session(self, tls, generation):
        hello = receive(tls)
        if hello.get("v") != 1 or self.service.get_setting(f"connect.{self.bid}") != self.scope:
            raise PermissionError()
        op = hello["op"]
        if op == "pair":
            with self.lock:
                invitation = self.invite
                if (not invitation or time.monotonic() >= invitation["until"] or
                        not hmac.compare_digest(hello["token"], invitation["token"])):
                    raise PermissionError()
                self.invite = None
                self.pairing = invitation
            public = hello["public"]
        elif op in ("sync", "upload"):
            did = hello["device"]
            with self.lock:
                device = self.devices.get(did)
                if not device:
                    return send(tls, {"error": "revoked"})
                if device["expires"] < time.time():
                    return send(tls, {"error": "expired"})
                if op == "upload" and not device["files"]:
                    raise PermissionError()
                public = device["public"]
        else:
            raise PermissionError()
        key = serialization.load_der_public_key(base64.b64decode(public, validate=True))
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            raise PermissionError()
        challenge = secrets.token_hex(32)
        send(tls, {"challenge": challenge})
        proof = receive(tls)
        key.verify(base64.b64decode(proof["signature"], validate=True),
                   challenge.encode(), ec.ECDSA(hashes.SHA256()))
        if op == "pair":
            return self._pair(tls, invitation, public, generation)
        if not self.busy.acquire(timeout=1):
            return send(tls, {"error": "busy"})
        try:
            send(tls, {"ok": True})
            req = receive(tls, 5_650_000 if op == "upload" else 256)
            with self.lock:
                if self.devices.get(did) is not device:
                    raise PermissionError()
            if op == "upload":
                result = self.inbox.receive(self.scope, did, req)
            else:
                blocks = project(self.service, self.bid, self.scope, device["months"], device["details"])
                blocks["receipts"] = self.inbox.statuses(self.scope, did)
                result, revision = sync(blocks, req["cursor"], self.history.get(did))
            with self.lock:
                if self.devices.get(did) is not device or generation != self.generation:
                    raise PermissionError()
            send(tls, result)
            if op == "sync" and receive(tls, 128).get("ack") == revision[0]:
                self.history[did] = revision
                send(tls, {"ok": True})
        finally:
            self.busy.release()

    def _pair(self, tls, invitation, public, generation):
        code = f"{secrets.randbelow(1000000):06d}"
        req = dict(code=code, event=threading.Event(), approved=False, until=invitation["until"])
        with self.lock:
            if getattr(self, "pairing", None) is not invitation or self.pending or generation != self.generation or len(self.devices) >= 12:
                raise PermissionError()
            self.pending = req
        try:
            send(tls, {"code": code})
            req["event"].wait(max(0, req["until"] - time.monotonic()))
            with self.lock:
                if not req["approved"] or generation != self.generation or time.monotonic() >= req["until"]:
                    raise PermissionError()
                did = secrets.token_hex(16)
                rights = invitation["rights"]
                self.devices[did] = dict(public=public, expires=int(time.time()) + 180 * 86400, **rights)
                self._save()
                log.info("Vínculo autorizado")
                send(tls, dict(device=did, **rights))
        finally:
            with self.lock:
                if self.pending is req:
                    self.pending = None
