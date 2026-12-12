"""User-side recovery/export. None of these operations is an MCP tool."""

import json
import os
from pathlib import Path
import sqlite3

from .crypto import Cipher, password_pack, password_unpack
from .errors import VaultError
from .keys import install_key, restrict_directory
from .store import SCHEMA, Vault, validate_layout


def _write_new(target, data):
    try:
        fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise VaultError("target_exists") from exc
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def backup_portable(vault, target, password):
    payload = b"LMD1" + vault.secret + vault.serialized()
    if len(payload) > 384 * 1024 * 1024:
        raise VaultError("portable_backup_limit")
    _write_new(target, password_pack(payload, password))


def restore_portable(source, destination, password):
    source, destination = Path(source), Path(destination)
    if destination.exists():
        raise VaultError("restore_destination_exists")
    if source.stat().st_size > 512 * 1024 * 1024:
        raise VaultError("portable_backup_limit")
    payload = password_unpack(source.read_bytes(), password)
    if not payload.startswith(b"LMD1") or len(payload) < 136:
        raise VaultError("invalid_backup_payload")
    secret, db_bytes = payload[4:36], payload[36:]
    check = sqlite3.connect(":memory:")
    try:
        if not db_bytes.startswith(b"SQLite format 3\0") or len(db_bytes) < 100:
            raise VaultError("invalid_backup_database")
        # SQLite deserialize requires rollback-mode header bytes for an in-memory image.
        # The backup API already folded committed WAL pages into this complete image.
        check.deserialize(db_bytes[:18] + b"\x01\x01" + db_bytes[20:])
        check.execute("PRAGMA query_only=ON")
        version = check.execute("PRAGMA user_version").fetchone()[0]
        if version not in (1, SCHEMA):
            raise VaultError("unsupported_schema")
        validate_layout(check)
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise VaultError("invalid_backup_database")
        row = check.execute("SELECT v FROM meta WHERE k='check'").fetchone()
        if not row or Cipher(secret).open(row[0], b"lmb-check-v1") != {"schema": version}:
            raise VaultError("backup_authentication_failed")
    except sqlite3.Error as exc:
        raise VaultError("invalid_backup_database") from exc
    finally:
        check.close()
    try:
        destination.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise VaultError("restore_destination_exists") from exc
    try:
        restrict_directory(destination)
        install_key(destination, secret)
        _write_new(destination / "memory.db", db_bytes)
        return Vault(destination, secret)
    except BaseException:
        # Only known files in the directory created exclusively by this call.
        for name in ("memory.db-wal", "memory.db-shm", "memory.db", "vault.key", ".startup.lock"):
            (destination / name).unlink(missing_ok=True)
        destination.rmdir()
        raise


def export_plaintext(vault, project, target, include_quarantine=False):
    records = list(vault.iter_records(project, include_quarantine=include_quarantine))
    rows = [x for x in records if x["kind"] != "import_plan"]
    encoded = "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows).encode()
    _write_new(target, encoded)
    return len(rows)
