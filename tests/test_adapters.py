import json
from pathlib import Path
import sqlite3
import shutil
import tempfile
import unittest

from local_memory_bridge.adapters import read_messages, AdapterError
from local_memory_bridge.wire import decode_fields
from unittest.mock import patch


def vint(n):
    out = bytearray()
    while n > 127:
        out.append((n & 127) | 128)
        n >>= 7
    return bytes(out + bytes([n]))


def uint(n, value):
    return vint(n << 3) + vint(value)


def blob(n, value):
    if isinstance(value, str):
        value = value.encode()
    return vint((n << 3) | 2) + vint(len(value)) + value


def make_agy(path, rows=None):
    db = sqlite3.connect(path)
    db.executescript("""PRAGMA user_version=1;
      CREATE TABLE trajectory_meta(trajectory_id TEXT,cascade_id TEXT,trajectory_type INTEGER,source INTEGER);
      INSERT INTO trajectory_meta VALUES('trajectory','synthetic-session',0,0);
      CREATE TABLE steps(idx INTEGER PRIMARY KEY,step_type INTEGER,status INTEGER,step_payload BLOB,step_format INTEGER);
      CREATE TABLE trajectory_metadata_blob(id TEXT,data BLOB);
    """)
    rows = (
        rows
        if rows is not None
        else [
            (0, 14, 3, uint(1, 14) + blob(19, blob(2, "مرحبا بالمشروع")), 0),
            (
                1,
                15,
                3,
                uint(1, 15)
                + blob(
                    20,
                    blob(1, "old reply")
                    + blob(8, "Visible reply")
                    + blob(3, "PRIVATE_THINKING")
                    + blob(6, "MESSAGE_ID"),
                ),
                0,
            ),
            (2, 15, 3, uint(1, 15) + blob(20, blob(3, "PRIVATE_THINKING_ONLY") + blob(6, "ID_ONLY")), 0),
            (3, 21, 3, b"private tool dump", 0),
        ]
    )
    db.executemany("INSERT INTO steps VALUES(?,?,?,?,?)", rows)
    db.commit()
    db.close()


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_antigravity_visible_text_only(self):
        p = self.root / "chat.db"
        make_agy(p)
        before = p.read_bytes()
        result = list(read_messages(p, "antigravity"))
        self.assertEqual([x["role"] for x in result], ["user", "assistant"])
        self.assertEqual([x["content"] for x in result], ["مرحبا بالمشروع", "Visible reply"])
        self.assertEqual(result[0]["conversation"], "synthetic-session")
        self.assertEqual(before, p.read_bytes())

    def test_antigravity_reads_uncheckpointed_wal(self):
        p = self.root / "chat.db"
        make_agy(p)
        db = sqlite3.connect(p)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                "INSERT INTO steps VALUES(4,14,3,?,0)", (uint(1, 14) + blob(19, blob(2, "New WAL message")),)
            )
            db.commit()
            self.assertEqual(list(read_messages(p, "antigravity"))[-1]["content"], "New WAL message")
        finally:
            db.close()

    def test_closed_wal_database_scan_does_not_create_sidecars(self):
        p = self.root / "closed.db"
        make_agy(p)
        db = sqlite3.connect(p)
        db.execute("PRAGMA journal_mode=WAL")
        db.close()
        self.assertFalse(Path(str(p) + "-wal").exists())
        before = {x.name for x in self.root.iterdir()}
        self.assertEqual(len(list(read_messages(p, "antigravity"))), 2)
        self.assertEqual({x.name for x in self.root.iterdir()}, before)

    def test_wal_without_existing_shared_memory_fails_explicitly(self):
        p = self.root / "live.db"
        make_agy(p)
        db = sqlite3.connect(p)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("INSERT INTO steps VALUES(8,14,3,?,0)", (uint(1, 14) + blob(19, blob(2, "new")),))
            db.commit()
            copy = self.root / "copy.db"
            shutil.copyfile(p, copy)
            shutil.copyfile(str(p) + "-wal", str(copy) + "-wal")
            with self.assertRaisesRegex(AdapterError, "wal_requires_existing_shared_memory"):
                list(read_messages(copy, "antigravity"))
            self.assertFalse(Path(str(copy) + "-shm").exists())
        finally:
            db.close()

    def test_unknown_schema_format_and_mismatched_type_fail(self):
        for index, row in enumerate(
            [
                (0, 14, 3, uint(1, 14) + blob(19, blob(2, "x")), 99),
                (0, 14, 3, uint(1, 15) + blob(19, blob(2, "x")), 0),
                (0, 14, 3, b"\x9a\x01\xff", 0),
            ]
        ):
            p = self.root / f"bad{index}.db"
            make_agy(p, [row])
            with self.subTest(index=index), self.assertRaises(AdapterError):
                list(read_messages(p, "antigravity"))
        empty = self.root / "empty.db"
        sqlite3.connect(empty).close()
        with self.assertRaises(AdapterError):
            list(read_messages(empty, "antigravity"))

    def test_wire_rejects_incomplete_and_overlong_payloads(self):
        for data in (b"\x00", b"\x80" * 11, b"\x0a\x05x", b"\x0f", b"\x09x"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                decode_fields(data)
        self.assertEqual(decode_fields(uint(1, 14) + blob(19, b"x")), {1: [14], 19: [b"x"]})

    def test_fixed_width_field_is_not_accepted_as_visible_text(self):
        p = self.root / "fixed.db"
        make_agy(p, [(0, 15, 3, uint(1, 15) + blob(20, b"\x0dTEST"), 0)])
        with self.assertRaises(AdapterError):
            list(read_messages(p, "antigravity"))

    def test_snapshot_limit_uses_actual_sqlite_page_size(self):
        from local_memory_bridge.adapters import sqlite_snapshot

        p = self.root / "pages.db"
        db = sqlite3.connect(p)
        db.execute("PRAGMA page_size=32768")
        db.execute("CREATE TABLE payload(x)")
        db.commit()
        db.close()
        with patch("local_memory_bridge.adapters.MAX_INPUT", 12000):
            with self.assertRaises(AdapterError):
                with sqlite_snapshot(p):
                    pass

    def test_codex_and_compressed_duplicate_identity(self):
        import zstandard

        data = [
            {
                "type": "session_meta",
                "payload": {"id": "s1", "cwd": "C:/project", "forked_from_id": "parent"},
            },
            {"type": "event_msg", "payload": {"type": "user_message", "message": "duplicate event"}},
            {
                "type": "response_item",
                "timestamp": "2026-12-12T12:00:00Z",
                "payload": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": "Hello"}],
                },
            },
            {
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "assistant",
                    "id": "stable-assistant-fixture",
                    "content": [{"type": "output_text", "text": "World"}],
                },
            },
            {"type": "response_item", "payload": {"type": "reasoning", "summary": [{"text": "HIDDEN"}]}},
        ]
        raw = ("\n".join(json.dumps(x) for x in data) + "\n").encode()
        plain = self.root / "a.jsonl"
        plain.write_bytes(raw)
        packed = self.root / "a.jsonl.zst"
        packed.write_bytes(zstandard.ZstdCompressor().compress(raw))
        a = list(read_messages(plain, "codex"))
        b = list(read_messages(packed, "codex"))
        self.assertEqual(a, b)
        self.assertEqual([x["content"] for x in a], ["Hello", "World"])
        self.assertEqual(a[0]["parent"], "parent")

    def test_claude_preserves_roles_and_omits_tools(self):
        p = self.root / "claude.jsonl"
        rows = [
            {
                "type": "user",
                "sessionId": "c1",
                "uuid": "u1",
                "cwd": "C:/project",
                "message": {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Question"},
                        {"type": "tool_result", "content": "SECRET_TOOL"},
                    ],
                },
            },
            {
                "type": "assistant",
                "sessionId": "c1",
                "uuid": "a1",
                "parentUuid": "u1",
                "message": {
                    "role": "assistant",
                    "content": [
                        {"type": "thinking", "thinking": "HIDDEN"},
                        {"type": "text", "text": "Answer"},
                        {"type": "tool_use", "input": {"secret": "NO"}},
                    ],
                },
            },
        ]
        p.write_text("\n".join(map(json.dumps, rows)) + "\n", encoding="utf8")
        result = list(read_messages(p, "claude"))
        self.assertEqual([x["content"] for x in result], ["Question", "Answer"])
        self.assertEqual(result[1]["parent"], "u1")

    def test_partial_and_corrupt_inputs_are_not_silent_successes(self):
        for name, raw in [("bad.jsonl", b'{"type":'), ("bad.jsonl.zst", b"not zstd")]:
            p = self.root / name
            p.write_bytes(raw)
            with self.subTest(name=name), self.assertRaises(AdapterError):
                list(read_messages(p, "codex"))

    def test_truncated_zstd_frame_is_not_a_successful_empty_import(self):
        import zstandard

        p = self.root / "truncated.jsonl.zst"
        raw = (
            json.dumps({"conversation": "s", "message": "1", "role": "user", "content": "fixture" * 1000})
            + "\n"
        ).encode()
        packed = zstandard.ZstdCompressor(write_content_size=False).compress(raw)
        p.write_bytes(packed[:-1])
        with self.assertRaises(AdapterError):
            list(read_messages(p, "common"))

    def test_common_format_and_unknown_adapter(self):
        p = self.root / "common.jsonl"
        p.write_text(
            json.dumps({"conversation": "s", "message": "1", "role": "user", "content": "test"}) + "\n"
        )
        self.assertEqual(list(read_messages(p, "common"))[0]["content"], "test")
        with self.assertRaises(AdapterError):
            list(read_messages(p, "invented"))


if __name__ == "__main__":
    unittest.main()
