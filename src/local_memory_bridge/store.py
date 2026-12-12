from contextlib import contextmanager
from datetime import datetime, timezone
import json
import ntpath
from pathlib import Path
import re
import sqlite3
import threading
import unicodedata
import uuid

from .crypto import Cipher
from .errors import VaultError

SCHEMA = 1
KINDS = {"note", "decision", "preference", "conversation", "task", "handoff", "import_plan"}


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = "".join(c for c in text if not unicodedata.combining(c) and c != "ـ")
    return text.translate(str.maketrans("أإآى", "اااي"))


def tokens(text):
    return set(re.findall(r"[^\W_]+(?:_[^\W_]+)*", normalize(text), flags=re.UNICODE))


def scope_name(project):
    if not isinstance(project, str) or not project.strip() or len(project) > 2048:
        raise VaultError("invalid_project")
    if ntpath.isabs(project):
        return ntpath.normcase(ntpath.normpath(project))
    return unicodedata.normalize("NFC", project).strip()


class Vault:
    def __init__(self, path: Path, secret: bytes):
        self.path, self.secret, self.cipher = Path(path), secret, Cipher(secret)
        self.path.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path / "memory.db", timeout=15, isolation_level=None, check_same_thread=False)
        try:
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, SCHEMA):
                raise VaultError("unsupported_schema")
            tables = self.db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            if version == 0 and tables:
                raise VaultError("unrecognized_database")
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA temp_store=MEMORY")
            self.db.execute("PRAGMA journal_mode=WAL")
            with self.transaction():
                self.db.execute("CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v BLOB NOT NULL)")
                check = self.db.execute("SELECT v FROM meta WHERE k='check'").fetchone()
                if check:
                    if self.cipher.open(check[0], b"lmb-check-v1") != {"schema": SCHEMA}:
                        raise VaultError("authentication_failed")
                else:
                    self.db.execute("INSERT INTO meta VALUES('check',?)", (self.cipher.seal({"schema": SCHEMA}, b"lmb-check-v1"),))
                self.db.execute("CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,scope BLOB NOT NULL,rev INTEGER NOT NULL,payload BLOB NOT NULL,fp BLOB UNIQUE,origin BLOB NOT NULL,quarantine INTEGER NOT NULL)")
                self.db.execute("CREATE TABLE IF NOT EXISTS terms(scope BLOB,term BLOB,rid TEXT REFERENCES records(id) ON DELETE CASCADE,PRIMARY KEY(scope,term,rid))")
                self.db.execute("CREATE TABLE IF NOT EXISTS history(rid TEXT REFERENCES records(id) ON DELETE CASCADE,rev INTEGER,payload BLOB,PRIMARY KEY(rid,rev))")
                self.db.execute("CREATE TABLE IF NOT EXISTS tombstones(scope BLOB,origin BLOB,PRIMARY KEY(scope,origin))")
                self.db.execute(f"PRAGMA user_version={SCHEMA}")
        except Exception:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        with self.lock:
            nested = self.db.in_transaction
            if not nested:
                self.db.execute("BEGIN IMMEDIATE")
            try:
                yield
                if not nested:
                    self.db.commit()
            except BaseException:
                if not nested:
                    self.db.rollback()
                raise

    def scope(self, project):
        return self.cipher.digest("project", scope_name(project))

    @staticmethod
    def _aad(rid, revision, scope):
        return b"lmb/record/v1\0" + rid.encode() + b"\0" + str(revision).encode() + b"\0" + scope

    def _read(self, row):
        rid, scope, revision, payload = row[:4]
        record = self.cipher.open(payload, self._aad(rid, revision, scope))
        return {**record, "id": rid, "revision": revision}

    def get(self, project, rid, *, include_quarantine=False):
        with self.lock:
            row = self.db.execute("SELECT id,scope,rev,payload,quarantine FROM records WHERE id=? AND scope=?", (rid, self.scope(project))).fetchone()
            if row is None or (row[4] and not include_quarantine):
                raise VaultError("record_unavailable")
            return self._read(row)

    def _terms(self, scope, rid, content, quarantine):
        self.db.execute("DELETE FROM terms WHERE rid=?", (rid,))
        if not quarantine:
            self.db.executemany("INSERT INTO terms VALUES(?,?,?)", [(scope, self.cipher.digest("term", scope.hex()+"\0"+word), rid) for word in tokens(content)])

    def save(self, project, content, *, kind="note", client="cli", fingerprint=None, origin=None,
             quarantine=False, evidence_ids=None, supersedes=None, meta=None):
        if kind not in KINDS or not isinstance(content, str) or not content.strip() or len(content) > 100000:
            raise VaultError("invalid_record")
        scope = self.scope(project)
        rid = str(uuid.uuid4())
        evidence = list(dict.fromkeys([*(evidence_ids or []), *([supersedes] if supersedes else [])]))
        with self.transaction():
            for item in evidence:
                self.get(project, item)
            fp = self.cipher.digest("fingerprint", scope.hex()+"\0"+fingerprint) if fingerprint else None
            origin_hash = self.cipher.digest("origin", scope.hex()+"\0"+(origin or rid))
            if self.db.execute("SELECT 1 FROM tombstones WHERE scope=? AND origin=?", (scope, origin_hash)).fetchone():
                return None
            if fp:
                old = self.db.execute("SELECT id FROM records WHERE fp=?", (fp,)).fetchone()
                if old:
                    return self.get(project, old[0], include_quarantine=True)
            record = {"project": scope_name(project), "content": content, "kind": kind, "client": client,
                      "status": "historical" if kind == "conversation" else "proposed", "evidence_ids": evidence,
                      "supersedes": supersedes, "meta": meta or {}, "created_at": datetime.now(timezone.utc).isoformat()}
            if len(json.dumps(record).encode()) > 1024*1024:
                raise VaultError("record_metadata_limit")
            encrypted = self.cipher.seal(record, self._aad(rid, 1, scope))
            self.db.execute("INSERT INTO records VALUES(?,?,1,?,?,?,?)", (rid, scope, encrypted, fp, origin_hash, int(quarantine)))
            self._terms(scope, rid, content, quarantine or kind == "import_plan")
            return {**record, "id": rid, "revision": 1}

    def search(self, project, query, limit=5, kinds=None):
        words = tokens(query)
        if not words or len(words) > 30 or len(query) > 2048 or not 1 <= limit <= 20:
            raise VaultError("invalid_query_or_limit")
        scope = self.scope(project)
        terms = [self.cipher.digest("term", scope.hex()+"\0"+word) for word in words]
        placeholders = ",".join("?" for _ in terms)
        with self.lock:
            rows = self.db.execute(f"SELECT rid FROM terms WHERE scope=? AND term IN ({placeholders}) GROUP BY rid HAVING COUNT(DISTINCT term)=? ORDER BY rid LIMIT 200", [scope, *terms, len(terms)]).fetchall()
            result = []
            for (rid,) in rows:
                item = self.get(project, rid)
                if kinds and item["kind"] not in kinds:
                    continue
                item["content"] = item["content"][:1200]
                result.append(item)
            result.sort(key=lambda x: (x["kind"] != "decision", x["created_at"]), reverse=False)
            return result[:limit]

    def update(self, project, rid, content, *, expected_revision, status=None):
        if not isinstance(content, str) or not content.strip() or len(content) > 100000:
            raise VaultError("invalid_record")
        with self.transaction():
            record = self.get(project, rid, include_quarantine=True)
            if record["revision"] != expected_revision:
                raise VaultError("revision_conflict")
            row = self.db.execute("SELECT scope,payload,quarantine FROM records WHERE id=?", (rid,)).fetchone()
            scope, old, quarantine = row
            self.db.execute("INSERT INTO history VALUES(?,?,?)", (rid, expected_revision, old))
            payload = {k:v for k,v in record.items() if k not in {"id", "revision"}}
            payload["content"] = content
            if status is not None:
                if status not in {"todo", "doing", "done", "dropped", "user-confirmed"}:
                    raise VaultError("invalid_status")
                payload["status"] = status
            rev = expected_revision + 1
            self.db.execute("UPDATE records SET rev=?,payload=? WHERE id=?", (rev,self.cipher.seal(payload,self._aad(rid,rev,scope)),rid))
            self._terms(scope,rid,content,quarantine or payload["kind"]=="import_plan")
            return {**payload,"id":rid,"revision":rev}

    def list_kind(self, project, kind, limit=50):
        with self.lock:
            ids=self.db.execute("SELECT id FROM records WHERE scope=? AND quarantine=0 ORDER BY rowid DESC", (self.scope(project),)).fetchall()
            result=[]
            for (rid,) in ids:
                item=self.get(project,rid)
                if item["kind"]==kind:
                    result.append(item)
                    if len(result)>=limit:break
            return result

    def release(self, project, rid):
        with self.transaction():
            record=self.get(project,rid,include_quarantine=True)
            self.db.execute("UPDATE records SET quarantine=0 WHERE id=?",(rid,))
            self._terms(self.scope(project),rid,record["content"],record["kind"]=="import_plan")

    def confirm(self, project, rid):
        item=self.get(project,rid)
        return self.update(project,rid,item["content"],expected_revision=item["revision"],status="user-confirmed")

    def forget(self, project, rid):
        with self.transaction():
            self.get(project,rid,include_quarantine=True)
            scope=self.scope(project)
            rows=self.db.execute("SELECT id,origin FROM records WHERE scope=?",(scope,)).fetchall()
            remove={rid}
            changed=True
            while changed:
                changed=False
                for candidate,_ in rows:
                    if candidate not in remove and remove.intersection(self.get(project,candidate,include_quarantine=True)["evidence_ids"]):
                        remove.add(candidate);changed=True
            for candidate,origin in rows:
                if candidate in remove:
                    self.db.execute("INSERT OR IGNORE INTO tombstones VALUES(?,?)",(scope,origin))
                    self.db.execute("DELETE FROM records WHERE id=?",(candidate,))
            return len(remove)

    def status(self, project):
        with self.lock:
            total,quarantined=self.db.execute("SELECT COUNT(*),COALESCE(SUM(quarantine),0) FROM records WHERE scope=?",(self.scope(project),)).fetchone()
            return {"schema":SCHEMA,"records":total,"quarantined":quarantined,"search":"whole-word","network_listener":False}

    def backup(self, target):
        target=Path(target)
        if target.exists():raise VaultError("backup_target_exists")
        with self.lock:
            backup=sqlite3.connect(":memory:")
            try:
                self.db.backup(backup)
                data=backup.serialize()
            finally:backup.close()
        with target.open("xb") as stream:stream.write(data)

    def serialized(self):
        with self.lock:
            copy=sqlite3.connect(":memory:")
            try:
                self.db.backup(copy)
                return copy.serialize()
            finally:copy.close()
