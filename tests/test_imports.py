import json
import os
from pathlib import Path
import tempfile
import unittest

from local_memory_bridge.store import Vault, VaultError
from local_memory_bridge.imports import preview, commit
from tests.test_adapters import make_agy


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sources = self.root / "sources"
        self.sources.mkdir()
        self.v = Vault(self.root / "vault", os.urandom(32))

    def tearDown(self):
        self.v.close()
        self.tmp.cleanup()

    def common(self, text="ordinary fixture", message="1"):
        p = self.sources / "chat.jsonl"
        p.write_text(
            json.dumps({"conversation": "s", "message": message, "role": "user", "content": text}) + "\n",
            encoding="utf8",
        )
        return p

    def test_preview_contains_counts_only_and_commit_is_idempotent(self):
        p = self.sources / "chat.db"
        make_agy(p)
        plan = preview(self.v, [self.sources], "antigravity", "p")
        self.assertEqual(plan["messages"], 2)
        self.assertNotIn("Visible reply", json.dumps(plan))
        self.assertEqual(self.v.search("p", "Visible"), [])
        result = commit(self.v, plan["preview_id"], "p")
        self.assertEqual(result["imported"], 2)
        self.assertEqual(self.v.search("p", "Visible")[0]["status"], "historical")
        second = preview(self.v, [p], "antigravity", "p")
        self.assertEqual(commit(self.v, second["preview_id"], "p")["imported"], 0)

    def test_changed_source_requires_fresh_preview(self):
        p = self.common()
        plan = preview(self.v, [p], "common", "p")
        self.common("changed fixture")
        with self.assertRaisesRegex(VaultError, "source_changed"):
            commit(self.v, plan["preview_id"], "p")
        self.assertEqual(self.v.search("p", "changed"), [])

    def test_partial_file_never_imports_valid_prefix(self):
        p = self.common()
        with p.open("ab") as stream:
            stream.write(b'{"unfinished":')
        plan = preview(self.v, [p], "common", "p")
        self.assertEqual(plan["failed_files"], 1)
        self.assertEqual(plan["messages"], 0)
        self.assertEqual(commit(self.v, plan["preview_id"], "p")["imported"], 0)

    def test_secrets_are_redacted_before_storage_and_quarantined(self):
        marker = "sk-" + "x" * 40
        p = self.common("api_key=" + marker)
        plan = preview(self.v, [p], "common", "p")
        self.assertEqual(plan["quarantined"], 1)
        result = commit(self.v, plan["preview_id"], "p")
        self.assertEqual(result["quarantined"], 1)
        self.assertEqual(self.v.search("p", "REDACTED"), [])
        for path in self.v.path.iterdir():
            if path.is_file():
                self.assertNotIn(marker.encode(), path.read_bytes())
        ids = self.v.db.execute("SELECT id FROM records WHERE quarantine=1").fetchall()
        for (rid,) in ids:
            item = self.v.get("p", rid, include_quarantine=True)
            self.assertNotIn(marker, json.dumps(item))
            with self.assertRaises(VaultError):
                self.v.get("p", rid)

    def test_medical_text_is_quarantined(self):
        p = self.common("Patient MRN: SYNTHETIC-ONLY")
        plan = preview(self.v, [p], "common", "p")
        self.assertEqual(plan["quarantined"], 1)
        self.assertEqual(commit(self.v, plan["preview_id"], "p")["quarantined"], 1)

    def test_forget_prevents_reimport_of_source_identity(self):
        p = self.common()
        plan = preview(self.v, [p], "common", "p")
        commit(self.v, plan["preview_id"], "p")
        item = self.v.search("p", "ordinary")[0]
        self.v.forget("p", item["id"])
        self.common("edited content with same source identity")
        plan = preview(self.v, [p], "common", "p")
        self.assertEqual(commit(self.v, plan["preview_id"], "p")["forgotten"], 1)
        self.assertEqual(self.v.search("p", "edited"), [])

    def test_append_new_messages_and_moved_source_deduplicate(self):
        p = self.common()
        plan = preview(self.v, [p], "common", "p")
        commit(self.v, plan["preview_id"], "p")
        with p.open("a", encoding="utf8") as stream:
            stream.write(
                json.dumps(
                    {"conversation": "s", "message": "2", "role": "assistant", "content": "second fixture"}
                )
                + "\n"
            )
        moved = self.sources / "moved.jsonl"
        p.rename(moved)
        plan = preview(self.v, [moved], "common", "p")
        self.assertEqual(commit(self.v, plan["preview_id"], "p")["imported"], 1)

    def test_preview_cannot_be_used_in_another_scope(self):
        p = self.common()
        plan = preview(self.v, [p], "common", "p")
        with self.assertRaises(VaultError):
            commit(self.v, plan["preview_id"], "other")

    def test_selection_does_not_include_auth_json_or_binary_files(self):
        self.common()
        (self.sources / "oauth_creds.json").write_text('{"token":"DO_NOT_READ"}')
        (self.sources / "photo.png").write_bytes(b"image")
        plan = preview(self.v, [self.sources], "common", "p")
        self.assertEqual(plan["selected_files"], 1)


if __name__ == "__main__":
    unittest.main()
