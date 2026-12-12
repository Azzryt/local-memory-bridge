from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_memory_bridge.adapters import AdapterError, read_messages
from local_memory_bridge.imports import preview, commit
from local_memory_bridge.keys import load_key
from local_memory_bridge.store import Vault, VaultError


def initialize_worker(path):
    key = load_key(Path(path), create=True)
    with Vault(Path(path), key):
        pass
    return hashlib.sha256(key).hexdigest()


class HardeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.key = os.urandom(32)
        self.v = Vault(self.root / "vault", self.key)

    def tearDown(self):
        self.v.close()
        self.tmp.cleanup()

    def test_missing_integrity_marker_does_not_accept_a_replacement_key(self):
        self.v.save("p", "retained fixture")
        self.v.db.execute("DELETE FROM meta WHERE k='check'")
        with self.assertRaises(VaultError):
            with Vault(self.v.path, os.urandom(32)):
                pass

    def test_quarantine_bit_is_authenticated(self):
        saved = self.v.save("p", "private fixture", quarantine=True)
        self.v.db.execute("UPDATE records SET quarantine=0 WHERE id=?", (saved["id"],))
        with self.assertRaises(VaultError):
            self.v.get("p", saved["id"])

    def test_v1_migration_preserves_data_and_creates_encrypted_backup(self):
        item = self.v.save("p", "MIGRATION_FIXTURE", quarantine=True)
        payload = {k: v for k, v in item.items() if k not in {"id", "revision", "quarantined"}}
        scope = self.v.scope("p")
        self.v.db.execute(
            "UPDATE records SET payload=? WHERE id=?",
            (self.v.cipher.seal(payload, self.v._aad(item["id"], 1, scope)), item["id"]),
        )
        self.v.db.execute(
            "UPDATE meta SET v=? WHERE k='check'", (self.v.cipher.seal({"schema": 1}, b"lmb-check-v1"),)
        )
        self.v.db.execute("PRAGMA user_version=1")
        self.v.close()
        self.v = Vault(self.root / "vault", self.key)
        self.assertEqual(self.v.db.execute("PRAGMA user_version").fetchone()[0], 2)
        self.assertEqual(self.v.get("p", item["id"], include_quarantine=True)["content"], "MIGRATION_FIXTURE")
        backups = list(self.v.path.glob("pre-v2-*.backup"))
        self.assertTrue(backups)
        self.assertNotIn(b"MIGRATION_FIXTURE", backups[0].read_bytes())

    def test_interrupted_file_rolls_back_all_its_messages(self):
        p = self.root / "input.jsonl"
        p.write_text(
            json.dumps({"conversation": "s", "message": "1", "role": "user", "content": "ATOMIC_FIXTURE"})
            + "\n"
        )
        plan = preview(self.v, [p], "common", "p")
        original = list(read_messages(p, "common"))

        def interrupted(*args):
            yield original[0]
            raise AdapterError("synthetic_interruption")

        with patch("local_memory_bridge.imports.read_messages", interrupted):
            with self.assertRaises(AdapterError):
                commit(self.v, plan["preview_id"], "p")
        self.assertEqual(self.v.search("p", "ATOMIC_FIXTURE"), [])
        self.assertEqual(commit(self.v, plan["preview_id"], "p")["imported"], 1)

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI initialization")
    def test_concurrent_first_initialization_uses_one_key(self):
        path = str(self.root / "new")
        with ProcessPoolExecutor(max_workers=3) as pool:
            keys = list(pool.map(initialize_worker, [path] * 6))
        self.assertEqual(len(set(keys)), 1)
