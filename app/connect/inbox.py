"""Quarentena separada do livro financeiro. Validar em processo filho."""
import base64
import csv
import io
import re
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path, PurePosixPath

from .identity import digest, dpapi

LIMIT = 4 * 1024**2
EXT = {".csv", ".xlsx", ".pdf", ".jpg", ".jpeg", ".png"}


def check_name(name):
    if (not isinstance(name, str) or not re.fullmatch(r"[\w][\w .()-]{0,93}\.[a-zA-Z]{3,4}", name)
            or ".." in name or Path(name).suffix.lower() not in EXT
            or re.match(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)\s*\.", name)):
        raise ValueError("nome")


def validate(raw, suffix):
    if not 0 < len(raw) <= LIMIT:
        raise ValueError()
    buf = io.BytesIO(raw)
    if suffix in (".jpg", ".jpeg", ".png"):
        from PIL import Image
        with Image.open(buf, formats=["PNG" if suffix == ".png" else "JPEG"]) as img:
            if img.width * img.height > 16_000_000 or getattr(img, "n_frames", 1) != 1:
                raise ValueError()
            img.verify()
        with Image.open(io.BytesIO(raw)) as img:
            img.load()
    elif suffix == ".csv":
        text = raw.decode("utf-8-sig")
        if any(ord(c) < 32 and c not in "\n\r\t" for c in text):
            raise ValueError()
        dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
        width = 0
        count = 0
        for row in csv.reader(io.StringIO(text), dialect, strict=True):
            if not row:
                continue
            width = width or len(row)
            count += 1
            if (not 2 <= width <= 100 or width != len(row) or count > 25000 or
                    any(re.match(r"^[=+@]|^-(?!\d+([.,]\d+)?$)", field.strip()) for field in row)):
                raise ValueError()
        if count < 2:
            raise ValueError()
    elif suffix == ".xlsx":
        from defusedxml import ElementTree
        with zipfile.ZipFile(buf) as z:
            infos = z.infolist()
            if len(infos) > 180 or len(set(z.namelist())) != len(infos) or sum(
                    i.file_size for i in infos) > LIMIT * 4:
                raise ValueError()
            for item in infos:
                name = item.filename
                if (name.startswith("/") or "\\" in name or ":" in name or ".." in PurePosixPath(name).parts
                        or item.flag_bits & 1 or not name.endswith((".xml", ".rels"))
                        or re.search("vba|externalLinks|embeddings|activeX|macrosheet|connections", name, re.I)):
                    raise ValueError()
                for el in ElementTree.fromstring(z.read(name)).iter():
                    if (el.tag.split("}")[-1] in {"f", "oleObject", "hyperlink"}
                            or el.get("TargetMode", "").lower() == "external"
                            or "macroenabled" in el.get("ContentType", "").lower()):
                        raise ValueError()
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(raw), read_only=True, keep_links=False)
        try:
            if not wb.worksheets or any((ws.max_row or 0) > 25000 or (ws.max_column or 0) > 100
                                        for ws in wb.worksheets):
                raise ValueError()
        finally:
            wb.close()
    elif suffix == ".pdf":
        from pypdf import PdfReader
        from pypdf.generic import DictionaryObject, ArrayObject, IndirectObject
        if not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF"):
            raise ValueError()
        doc = PdfReader(buf, strict=True)
        if doc.is_encrypted or not 1 <= len(doc.pages) <= 80:
            raise ValueError()
        pending, seen = [doc.trailer], set()
        denied = set("/JS /JavaScript /OpenAction /AA /Launch /XFA /EmbeddedFiles /RichMedia "
                     "/EF /URI /SubmitForm /GoToR /ImportData /Sound /Movie /AcroForm".split())
        for _ in range(50000):
            if not pending:
                return
            obj = pending.pop()
            if isinstance(obj, IndirectObject):
                if obj.idnum not in seen:
                    seen.add(obj.idnum)
                    pending.append(obj.get_object())
            elif isinstance(obj, DictionaryObject):
                if denied.intersection(obj.keys()) or str(obj.get("/S", "")) in denied:
                    raise ValueError()
                pending.extend(obj.values())
            elif isinstance(obj, ArrayObject):
                pending.extend(obj)
        raise ValueError()
    else:
        raise ValueError()


def child(path, extension):
    try:
        validate(dpapi(Path(path).read_bytes(), True), extension)
        return 0
    except Exception:
        return 1


def isolated(data, extension, folder):
    args = [sys.executable]
    if not getattr(sys, "frozen", False):
        args.append(str(Path(__file__).resolve().parents[2] / "run.py"))
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        target = Path(tmp) / "quarantine.dpapi"
        target.write_bytes(data)
        proc = subprocess.run(args + ["--validate-bridge", str(target), extension],
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
                              timeout=45)
        if proc.returncode:
            raise ValueError("arquivo")


class Inbox:
    def __init__(self, folder):
        self.folder = folder
        self.path = folder / "inbox.sqlite3"
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS inbox (
                scope TEXT, device TEXT, uid TEXT, sha TEXT, name BLOB, body BLOB,
                status TEXT, PRIMARY KEY(scope,device,uid), UNIQUE(scope,device,sha))""")

    def receive(self, scope, device, req):
        name, uid = req["name"], req["id"]
        check_name(name)
        if not re.fullmatch("[0-9a-f]{32}", uid):
            raise ValueError()
        raw = base64.b64decode(req["content"], validate=True)
        sha = digest(raw)
        if not 0 < len(raw) <= LIMIT or sha != req["sha"]:
            raise ValueError()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT uid,sha,status FROM inbox WHERE scope=? AND device=? "
                             "AND (uid=? OR sha=?)", (scope, device, uid, sha)).fetchall()
            if old:
                if len(old) != 1 or old[0][1] != sha:
                    raise ValueError()
                return {"id": old[0][0], "status": old[0][2], "sha": sha}
            count, size = db.execute("SELECT count(*),sum(length(body)) FROM inbox").fetchone()
            if count >= 2000 or (size or 0) + len(raw) > LIMIT * 25:
                raise ValueError("limite")
            protected = dpapi(raw)
            isolated(protected, Path(name).suffix.lower(), self.folder)
            db.execute("INSERT INTO inbox VALUES(?,?,?,?,?,?,?)", (scope, device, uid, sha,
                       dpapi(name.encode()), protected, "received"))
            db.commit()
        return {"id": uid, "sha": sha, "status": "received"}

    def statuses(self, scope, device):
        with closing(sqlite3.connect(self.path)) as db:
            return dict(db.execute("SELECT uid,status FROM inbox WHERE scope=? AND device=? "
                                   "ORDER BY rowid DESC LIMIT 100", (scope, device)))

    def pending(self, scope):
        with closing(sqlite3.connect(self.path)) as db:
            return [(i, dpapi(n, True).decode(), size) for i, n, size in db.execute(
                "SELECT rowid,name,length(body) FROM inbox WHERE scope=? AND status='received'", (scope,))]

    def finish(self, scope, row, folder=None):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN IMMEDIATE")
            name, body, sha = db.execute("SELECT name,body,sha FROM inbox WHERE scope=? AND rowid=? "
                                         "AND status='received'", (scope, row)).fetchone()
            if folder:
                name = dpapi(name, True).decode()
                check_name(name)
                raw = dpapi(body, True)
                if digest(raw) != sha:
                    raise ValueError()
                with (Path(folder) / name).open("xb") as f:
                    f.write(raw)
            db.execute("UPDATE inbox SET body=NULL,status=? WHERE scope=? AND rowid=?",
                       ("saved" if folder else "rejected", scope, row))
            db.commit()
