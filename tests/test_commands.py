from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_memory_bridge.cli import main


@unittest.skipUnless(os.name == "nt", "Production CLI requires Windows DPAPI")
class CommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.base = ["--vault", str(self.root / "vault"), "--project", "synthetic-cli"]

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, *args, stdin=""):
        output = io.StringIO()
        with redirect_stdout(output), patch("sys.stdin", io.StringIO(stdin)):
            code = main([*self.base, *args])
        return code, json.loads(output.getvalue())

    def test_init_save_search_and_preview_commit(self):
        self.assertEqual(self.call("init")[0], 0)
        self.assertEqual(self.call("save", stdin="CLI fixture")[0], 0)
        self.assertEqual(self.call("search", "fixture")[1]["records"][0]["content"], "CLI fixture")
        source = self.root / "source.jsonl"
        source.write_text(
            json.dumps({"conversation": "s", "message": "m", "role": "user", "content": "historical fixture"})
            + "\n"
        )
        _, plan = self.call("import-preview", "--adapter", "common", "--source", str(source))
        self.assertEqual(self.call("import-commit", plan["preview_id"])[1]["imported"], 1)

    def test_status_does_not_create_missing_vault(self):
        code, result = self.call("status")
        self.assertEqual(code, 2)
        self.assertEqual(result["error"], "missing_key_no_automatic_replacement")
        self.assertFalse((self.root / "vault").exists())

    def test_generated_configs_use_one_vault_and_separate_client_labels(self):
        directory = self.root / "configs"
        code, result = self.call("config", "--output", str(directory))
        self.assertEqual(code, 0)
        self.assertEqual(result["clients"], ["codex", "claude", "antigravity"])
        for name in ("claude", "antigravity"):
            data = json.loads((directory / (name + ".json")).read_text())
            args = data["mcpServers"]["local_memory_bridge"]["args"]
            self.assertIn(str((self.root / "vault").resolve()), args)
            self.assertEqual(args[-1], name)
        self.assertFalse((self.root / "vault").exists())

    def test_watch_reuses_explicit_selection_and_can_stop(self):
        self.call("init")
        source = self.root / "source.jsonl"
        source.write_text(
            json.dumps({"conversation": "s", "message": "m", "role": "user", "content": "watch fixture"})
            + "\n"
        )
        with patch("local_memory_bridge.cli.time.sleep", side_effect=KeyboardInterrupt):
            code, result = self.call("watch", "--adapter", "common", "--source", str(source))
        self.assertEqual(code, 0)
        self.assertEqual(result["stopped"], True)
        self.assertEqual(self.call("search", "watch")[1]["records"][0]["content"], "watch fixture")

    def test_quarantine_can_be_reviewed_and_released_by_user(self):
        self.call("init")
        _, saved = self.call("save", stdin="Patient SYNTHETIC_ONLY")
        _, listing = self.call("quarantine")
        self.assertEqual(listing["records"][0]["id"], saved["id"])
        self.assertNotIn("Patient", json.dumps(listing))
        self.assertIn("Patient", self.call("review", saved["id"])[1]["content"])
        self.assertEqual(self.call("release", saved["id"])[0], 0)
        self.assertEqual(self.call("search", "Patient")[1]["records"][0]["id"], saved["id"])

    def test_watch_retries_an_append_between_preview_and_commit(self):
        from local_memory_bridge.imports import commit
        from local_memory_bridge.errors import VaultError

        self.call("init")
        source = self.root / "source.jsonl"
        source.write_text(
            json.dumps({"conversation": "s", "message": "m", "role": "user", "content": "retry fixture"})
            + "\n"
        )
        calls = 0

        def changed_once(*args):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise VaultError("source_changed_requires_fresh_preview")
            return commit(*args)

        with (
            patch("local_memory_bridge.imports.commit", changed_once),
            patch("local_memory_bridge.cli.time.sleep", side_effect=[None, KeyboardInterrupt]),
        ):
            code, result = self.call("watch", "--adapter", "common", "--source", str(source))
        self.assertEqual(code, 0)
        self.assertTrue(result["stopped"])
        self.assertEqual(result["imported"], 1)

    def test_watch_survives_temporary_rollover(self):
        self.call("init")
        folder = self.root / "selected"
        folder.mkdir()
        source = folder / "source.jsonl"
        hidden = folder / "source.pending"
        source.write_text(
            json.dumps({"conversation": "s", "message": "m", "role": "user", "content": "rollover fixture"})
            + "\n"
        )
        cycles = 0

        def rotate(interval):
            nonlocal cycles
            cycles += 1
            if cycles == 1:
                source.rename(hidden)
            elif cycles == 2:
                hidden.rename(source)
            else:
                raise KeyboardInterrupt

        with patch("local_memory_bridge.cli.time.sleep", rotate):
            code, result = self.call("watch", "--adapter", "common", "--source", str(folder))
        self.assertEqual(code, 0)
        self.assertEqual(result["retry_polls"], 1)
        self.assertEqual(result["imported"], 1)
