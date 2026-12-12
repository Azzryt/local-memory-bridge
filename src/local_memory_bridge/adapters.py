"""Read-only transcript adapters. Text only: never tool dumps or model thinking."""

from contextlib import contextmanager, ExitStack
from datetime import datetime, timezone
import io
import json
import hashlib
from pathlib import Path
import sqlite3
import time

from .wire import decode_fields

MAX_LINE = 16 * 1024 * 1024
MAX_INPUT = 512 * 1024 * 1024
ADAPTER_VERSION = "2"


class AdapterError(ValueError):
    pass


def _single(fields, number, default=None):
    values = fields.get(number, [])
    if len(values) > 1:
        raise AdapterError("duplicate_singular_field")
    return values[0] if values else default


def _text(fields, number):
    value = _single(fields, number, b"")
    if not isinstance(value, bytes):
        raise AdapterError("invalid_text_wire_type")
    return value.decode("utf-8")


@contextmanager
def sqlite_snapshot(path: Path):
    """Backup API includes committed WAL content; source is never opened writable."""
    path = path.resolve()
    wal, shm = Path(str(path) + "-wal"), Path(str(path) + "-shm")
    has_wal = wal.exists()
    if has_wal and not shm.exists():
        raise AdapterError("wal_requires_existing_shared_memory")
    with ExitStack() as handles:
        # On the Windows target these read handles also prevent sidecar deletion/replacement
        # between the presence check and SQLite opening them. Never make absent sidecars.
        for file in [path, wal, shm] if has_wal else [path]:
            handles.enter_context(file.open("rb"))
        before = path.stat()
        uri = path.as_uri() + "?mode=ro" + ("" if has_wal else "&immutable=1")
        source = sqlite3.connect(uri, uri=True, timeout=2)
        target = sqlite3.connect(":memory:")
        deadline = time.monotonic() + 15
        try:
            page_size = source.execute("PRAGMA page_size").fetchone()[0]

            def progress(status, remaining, total):
                if time.monotonic() > deadline or total * page_size > MAX_INPUT:
                    raise AdapterError("snapshot_limit")

            source.backup(target, pages=256, progress=progress, sleep=0.05)
            after = path.stat()
            if not has_wal and (
                wal.exists() or (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns)
            ):
                raise AdapterError("source_changed_during_snapshot")
            target.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
            yield target
        finally:
            target.close()
            source.close()


def _agy(path):
    try:
        with sqlite_snapshot(path) as db:
            if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
                raise AdapterError("unsupported_antigravity_schema")
            cols = {x[1] for x in db.execute("PRAGMA table_info(steps)")}
            if not {"idx", "step_type", "status", "step_payload", "step_format"} <= cols:
                raise AdapterError("unsupported_antigravity_schema")
            meta = db.execute("SELECT cascade_id FROM trajectory_meta").fetchall()
            if len(meta) != 1 or not isinstance(meta[0][0], str) or not meta[0][0].strip():
                raise AdapterError("unsupported_antigravity_identity")
            conversation = meta[0][0]
            project_hint, parent = None, None
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='trajectory_metadata_blob'"
            ).fetchone():
                row = db.execute("SELECT data FROM trajectory_metadata_blob WHERE id='main'").fetchone()
                if row:
                    tm = decode_fields(row[0])
                    project_hint = _text(tm, 7) if len(tm.get(7, [])) < 2 else None
                    parent = _text(tm, 5) or None
            for idx, kind, status, payload, fmt in db.execute(
                "SELECT idx,step_type,status,step_payload,step_format FROM steps ORDER BY idx"
            ):
                if kind not in (14, 15):
                    continue
                if type(idx) is not int or idx < 0:
                    raise AdapterError("invalid_antigravity_step_identity")
                if fmt != 0:
                    raise AdapterError("unsupported_antigravity_payload_format")
                fields = decode_fields(payload)
                if _single(fields, 1) != kind:
                    raise AdapterError("antigravity_type_mismatch")
                nested = _single(fields, 19 if kind == 14 else 20)
                if not isinstance(nested, bytes):
                    raise AdapterError("missing_antigravity_payload")
                body = decode_fields(nested)
                known = (
                    {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18}
                    if kind == 14
                    else {1, 2, 3, 4, 5, 6, 7, 8, 11, 12, 13, 14, 15, 16, 17, 18}
                )
                if body and not known.intersection(body):
                    raise AdapterError("unsupported_antigravity_conversation_payload")
                # Descriptor-verified in installed agy 1.1.15: never field 3/6/7 (thinking/ID/tools).
                text = (
                    (_text(body, 2) or _text(body, 1)) if kind == 14 else (_text(body, 8) or _text(body, 1))
                )
                if not text.strip():
                    continue
                timestamp = None
                metadata = _single(fields, 5)
                if metadata:
                    created = _single(decode_fields(metadata), 1)
                    if created:
                        seconds = _single(decode_fields(created), 1, 0)
                        timestamp = datetime.fromtimestamp(seconds, timezone.utc).isoformat()
                yield {
                    "source": "antigravity",
                    "conversation": conversation,
                    "message": str(idx),
                    "role": "user" if kind == 14 else "assistant",
                    "content": text,
                    "timestamp": timestamp,
                    "project_hint": project_hint,
                    "parent": parent,
                }
    except AdapterError:
        raise
    except (sqlite3.Error, ValueError, UnicodeError, TypeError, OverflowError, OSError) as exc:
        raise AdapterError("invalid_antigravity_database") from exc


def _validate_zstd(source, zstandard):
    """The streaming reader can accept truncated EOF; explicitly require frame completion."""
    decoder = None
    complete = False
    total = 0
    while chunk := source.read(256):
        while chunk:
            if decoder is None:
                decoder = zstandard.ZstdDecompressor(max_window_size=128 * 1024).decompressobj()
                complete = False
            total += len(decoder.decompress(chunk))
            if total > MAX_INPUT:
                raise AdapterError("input_limit")
            if decoder.eof:
                chunk = decoder.unused_data
                complete = True
                decoder = None
            else:
                chunk = b""
                complete = False
    if not complete:
        raise AdapterError("incomplete_zstd_frame")
    source.seek(0)


def _json_lines(path):
    try:
        with path.open("rb") as source:
            if path.suffix == ".zst":
                import zstandard

                _validate_zstd(source, zstandard)
                raw = zstandard.ZstdDecompressor(max_window_size=128 * 1024).stream_reader(
                    source, read_across_frames=True
                )
            else:
                raw = source
            with io.BufferedReader(raw) as stream:
                total = 0
                index = 0
                while True:
                    line = stream.readline(MAX_LINE + 1)
                    if not line:
                        break
                    index += 1
                    total += len(line)
                    if len(line) > MAX_LINE or total > MAX_INPUT:
                        raise AdapterError("input_limit")
                    if not line.strip():
                        continue
                    if not line.endswith(b"\n"):
                        raise AdapterError("incomplete_last_record")
                    value = json.loads(line)
                    if not isinstance(value, dict):
                        raise AdapterError("invalid_record")
                    yield index, value
    except AdapterError:
        raise
    except Exception as exc:
        raise AdapterError("invalid_transcript") from exc


def _blocks(content, allowed):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "\n".join(
        x["text"]
        for x in content
        if isinstance(x, dict) and x.get("type") in allowed and isinstance(x.get("text"), str)
    )


def _json_messages(path, adapter):
    session = None
    cwd, parent = None, None
    fallback_ids = {}
    for idx, row in _json_lines(path):
        if adapter == "codex":
            payload = row.get("payload", {})
            if not isinstance(payload, dict):
                raise AdapterError("invalid_codex_payload")
            if row.get("type") == "session_meta":
                session = payload.get("id", session)
                cwd = payload.get("cwd")
                parent = payload.get("forked_from_id") or payload.get("parent_thread_id")
                continue
            if row.get("type") != "response_item" or payload.get("type") != "message":
                continue
            role = payload.get("role")
            text = _blocks(payload.get("content"), {"input_text", "output_text", "text"})
            message = payload.get("id")
        elif adapter == "claude":
            payload = row.get("message", {})
            if not isinstance(payload, dict) or row.get("type") not in ("user", "assistant"):
                continue
            if row.get("isMeta"):
                continue
            session = row.get("sessionId", session)
            cwd = row.get("cwd", cwd)
            role = payload.get("role")
            text = _blocks(payload.get("content"), {"text"})
            message = row.get("uuid")
            parent = row.get("parentUuid")
        else:
            role, text = row.get("role"), row.get("content")
            if (
                not isinstance(text, str)
                or role not in ("user", "assistant")
                or not row.get("conversation")
                or not row.get("message")
            ):
                raise AdapterError("invalid_common_record")
            session, message = row["conversation"], str(row["message"])
            cwd, parent = row.get("project_hint"), row.get("parent")
        if role not in ("user", "assistant") or not text.strip():
            continue
        if not isinstance(session, str) or not session.strip():
            raise AdapterError("missing_session_identity")
        if not message:
            timestamp = row.get("timestamp")
            if not isinstance(timestamp, str) or not timestamp.strip():
                raise AdapterError("ambiguous_message_identity")
            message = "timestamp:" + hashlib.sha256(json.dumps([role, timestamp]).encode()).hexdigest()
            if message in fallback_ids and fallback_ids[message] != text:
                raise AdapterError("ambiguous_message_identity")
            fallback_ids[message] = text
        if not isinstance(message, str) or not message.strip():
            raise AdapterError("invalid_message_identity")
        yield {
            "source": adapter,
            "conversation": str(session),
            "message": str(message),
            "role": role,
            "content": text,
            "timestamp": row.get("timestamp"),
            "project_hint": cwd,
            "parent": parent,
        }


def read_messages(path: Path, adapter: str):
    path = Path(path)
    if adapter not in {"antigravity", "codex", "claude", "common"}:
        raise AdapterError("unknown_adapter")
    if not path.is_file() or path.stat().st_size > MAX_INPUT:
        raise AdapterError("input_unavailable_or_too_large")
    yield from (_agy(path) if adapter == "antigravity" else _json_messages(path, adapter))
