import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_memory_bridge.adapters import AdapterError, read_messages
from local_memory_bridge.connections import prepare_connections, apply_connections
from local_memory_bridge.errors import VaultError
from local_memory_bridge.imports import preview, commit, sanitize
from local_memory_bridge.keys import load_key
from local_memory_bridge.store import Vault
from tests.test_adapters import make_agy, blob, uint
from tests import test_connections as connection_fixtures


class ReviewRegressions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.key = os.urandom(32)
        self.v = Vault(self.root / "vault", self.key)

    def tearDown(self):
        self.v.close()
        self.tmp.cleanup()

    def test_quoted_and_json_credentials_are_fully_removed(self):
        for text in (
            '{"password":"synthetic multi word passphrase"}',
            'password="synthetic multi word passphrase"',
            "password='synthetic multi word passphrase'",
            '{"api_key":"synthetic multi word passphrase"}',
        ):
            with self.subTest(text=text):
                cleaned, sensitive = sanitize(text)
                self.assertTrue(sensitive)
                self.assertNotIn("synthetic", cleaned)
                self.assertNotIn("passphrase", cleaned)

    def test_incomplete_layout_refuses_startup_instead_of_recreating_tombstones(self):
        self.v.db.execute("DROP TABLE tombstones")
        with self.assertRaises(VaultError):
            with Vault(self.v.path, self.key):
                pass

    @unittest.skipUnless(os.name == "nt", "DPAPI race")
    def test_key_published_between_initial_absence_and_database_check(self):
        directory = self.root / "keys"
        key = load_key(directory, create=True)
        with Vault(directory, key):
            pass
        original = Path.exists
        calls = 0

        def exists(path):
            nonlocal calls
            if path == directory / "vault.key":
                calls += 1
                if calls == 1:
                    return False
            return original(path)

        with patch.object(Path, "exists", exists):
            self.assertEqual(load_key(directory, create=True), key)

    def test_codex_fallback_identity_survives_ignored_line_insertion(self):
        source = self.root / "codex.jsonl"
        rows = [
            {"type": "session_meta", "payload": {"id": "stable-session"}},
            {
                "type": "response_item",
                "timestamp": "2026-12-12T00:00:00Z",
                "payload": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": "TOMBSTONE_FIXTURE"}],
                },
            },
        ]
        source.write_text("\n".join(map(json.dumps, rows)) + "\n")
        plan = preview(self.v, [source], "codex", "p")
        commit(self.v, plan["preview_id"], "p")
        item = self.v.search("p", "TOMBSTONE_FIXTURE")[0]
        self.v.forget("p", item["id"])
        rows.insert(1, {"type": "event_msg", "payload": {"type": "ignored"}})
        source.write_text("\n".join(map(json.dumps, rows)) + "\n")
        plan = preview(self.v, [source], "codex", "p")
        self.assertEqual(commit(self.v, plan["preview_id"], "p")["forgotten"], 1)

    def test_idless_codex_session_is_explicitly_rejected(self):
        p = self.root / "idless.jsonl"
        p.write_text(
            json.dumps(
                {
                    "type": "response_item",
                    "timestamp": "now",
                    "payload": {
                        "type": "message",
                        "role": "user",
                        "content": [{"type": "input_text", "text": "fixture"}],
                    },
                }
            )
            + "\n"
        )
        with self.assertRaises(AdapterError):
            list(read_messages(p, "codex"))

    def test_antigravity_unknown_payload_and_bad_ids_fail(self):
        cases = [
            ("unknown", uint(1, 15) + blob(20, blob(999, "opaque")), 0, "session"),
            ("blank", uint(1, 15) + blob(20, blob(1, "fixture")), 0, " "),
            ("index", uint(1, 15) + blob(20, blob(1, "fixture")), None, "session"),
        ]
        for name, payload, index, identity in cases:
            p = self.root / (name + ".db")
            make_agy(p, [(0, 15, 3, payload, 0)])
            import sqlite3

            db = sqlite3.connect(p)
            db.execute("UPDATE trajectory_meta SET cascade_id=?", (identity,))
            if index is None:
                db.execute("ALTER TABLE steps RENAME TO old_steps")
                db.execute("CREATE TABLE steps AS SELECT * FROM old_steps")
                db.execute("UPDATE steps SET idx=NULL")
            db.commit()
            db.close()
            with self.subTest(name=name), self.assertRaises(AdapterError):
                list(read_messages(p, "antigravity"))


class RegistrationRegressions(unittest.TestCase):
    setUp = connection_fixtures.ConnectionTests.setUp
    tearDown = connection_fixtures.ConnectionTests.tearDown

    def test_inline_toml_is_refused_without_replacing_valid_configuration(self):
        self.targets["codex"].write_text('mcp_servers = { existing = { command = "fixture" } }\n')
        before = self.targets["codex"].read_bytes()
        with self.assertRaises(VaultError):
            prepare_connections(self.snippets, self.home)
        self.assertEqual(self.targets["codex"].read_bytes(), before)

    @unittest.skipUnless(os.name == "nt", "DPAPI config backups")
    def test_edit_during_staging_is_not_overwritten(self):
        plans = prepare_connections(self.snippets, self.home)
        original = os.fsync
        changed = False

        def inject(fd):
            nonlocal changed
            original(fd)
            if not changed:
                self.targets["codex"].write_text('model="concurrent-edit"\n')
                changed = True

        with patch("local_memory_bridge.connections.os.fsync", inject):
            with self.assertRaises(VaultError):
                apply_connections(plans, self.root / "backups")
        self.assertEqual(self.targets["codex"].read_text(), 'model="concurrent-edit"\n')
