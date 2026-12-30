"""Identidade por instalação, protegida pelo perfil Windows."""
import ctypes as c
import hashlib
import secrets
import ssl
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec


class Blob(c.Structure):
    _fields_ = [("size", c.c_uint32), ("data", c.c_void_p)]


def dpapi(raw, decrypt=False):
    buf = c.create_string_buffer(raw)
    src, dest = Blob(len(raw), c.addressof(buf)), Blob()
    api = c.WinDLL("crypt32", use_last_error=True)
    fn = api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not fn(c.byref(src), None, None, None, None, 1, c.byref(dest)):
        raise c.WinError(c.get_last_error())
    try:
        return c.string_at(dest.data, dest.size)
    finally:
        c.memset(dest.data, 0, dest.size)
        c.windll.kernel32.LocalFree(c.c_void_p(dest.data))


def identity(folder: Path):
    path = folder / "identity.dpapi"
    if path.exists():
        raw = dpapi(path.read_bytes(), True)
        key = ser.load_pem_private_key(raw, password=None)
        cert = x509.load_pem_x509_certificate(raw[raw.index(b"-----BEGIN CERTIFICATE"):])
    else:
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "JH Bridge Connect")])
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=730))
                .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), False)
                .sign(key, hashes.SHA256()))
        raw = key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption())
        with path.open("xb") as f:
            f.write(dpapi(raw + cert.public_bytes(ser.Encoding.PEM)))
    if cert.not_valid_after_utc <= datetime.now(timezone.utc):
        raise ValueError("Certificado expirado")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.num_tickets = 0
    password = secrets.token_bytes(32).hex().encode()
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        chain = Path(tmp) / "chain.pem"
        chain.write_bytes(cert.public_bytes(ser.Encoding.PEM) + key.private_bytes(
            ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.BestAvailableEncryption(password)))
        ctx.load_cert_chain(str(chain), password=password)
    return ctx, cert.fingerprint(hashes.SHA256()).hex()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()
