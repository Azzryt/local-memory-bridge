import json
import os
from pathlib import Path
import tempfile
import tomllib
import unittest

from local_memory_bridge.config import generate_configs
from local_memory_bridge.connections import prepare_connections, apply_connections, rollback_connection
from local_memory_bridge.errors import VaultError


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.snippets = self.root / "snippets"
        generate_configs(self.snippets, self.root / "vault", "shared")
        self.targets = {
            "codex": self.home / ".codex/config.toml",
            "claude": self.home / ".claude.json",
            "antigravity": self.home / ".gemini/config/mcp_config.json",
        }
        for path in self.targets.values():
            path.parent.mkdir(parents=True, exist_ok=True)
        self.targets["codex"].write_text('model="fixture"\n[mcp_servers.existing]\ncommand="fixture"\n')
        self.targets["claude"].write_text(
            json.dumps(
                {
                    "otherSetting": 42,
                    "mcpServers": {
                        "existing": {"command": "fixture", "env": {"API_KEY": "SYNTHETIC_CONFIG_MARKER"}}
                    },
                }
            )
        )
        self.targets["antigravity"].write_bytes(b"")
        self.before = {name: p.read_bytes() for name, p in self.targets.items()}

    def tearDown(self):
        self.tmp.cleanup()

    def test_prepare_is_read_only_and_preserves_existing_settings(self):
        plans = prepare_connections(self.snippets, self.home)
        self.assertEqual(len(plans), 3)
        self.assertEqual({name: p.read_bytes() for name, p in self.targets.items()}, self.before)
        for plan in plans:
            if plan["client"] == "codex":
                self.assertTrue(plan["new"].startswith(self.before["codex"]))
                value = tomllib.loads(plan["new"].decode())
                self.assertEqual(value["mcp_servers"]["existing"]["command"], "fixture")
            else:
                value = json.loads(plan["new"])
                self.assertIn("local_memory_bridge", value["mcpServers"])
                if plan["client"] == "claude":
                    self.assertEqual(value["otherSetting"], 42)

    @unittest.skipUnless(os.name == "nt", "DPAPI config backups")
    def test_apply_and_rollback_have_encrypted_backups(self):
        backups = apply_connections(prepare_connections(self.snippets, self.home), self.root / "backups")
        for path in backups:
            self.assertNotIn(b"SYNTHETIC_CONFIG_MARKER", Path(path).read_bytes())
            rollback_connection(Path(path))
        self.assertEqual({name: p.read_bytes() for name, p in self.targets.items()}, self.before)

    @unittest.skipUnless(os.name == "nt", "DPAPI config backups")
    def test_source_changed_after_prepare_does_not_overwrite_it(self):
        plans = prepare_connections(self.snippets, self.home)
        self.targets["claude"].write_text('{"concurrent":true}')
        with self.assertRaisesRegex(VaultError, "configuration_changed"):
            apply_connections(plans, self.root / "backups")
        self.assertEqual(self.targets["claude"].read_text(), '{"concurrent":true}')
        self.assertEqual(self.targets["codex"].read_bytes(), self.before["codex"])

    def test_invalid_nonempty_configuration_is_preserved(self):
        self.targets["antigravity"].write_text("invalid config")
        with self.assertRaises(VaultError):
            prepare_connections(self.snippets, self.home)
        self.assertEqual(self.targets["antigravity"].read_text(), "invalid config")
