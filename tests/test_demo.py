import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_memory_bridge.demo import DECISION, PROJECT, main


@unittest.skipUnless(os.name == "nt", "Demo exercises production Windows DPAPI")
class DemoTests(unittest.TestCase):
    def test_real_subprocess_demo_keeps_default_vault_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            default = root / "LocalMemoryBridge"
            default.mkdir()
            sentinel = default / "keep.txt"
            sentinel.write_text("existing user data", encoding="utf-8")
            evidence = root / "demo.json"
            with patch.dict(os.environ, {"LOCALAPPDATA": str(root)}):
                self.assertEqual(main(["--record", str(evidence)]), 0)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "existing user data")
            self.assertEqual(list(default.iterdir()), [sentinel])
            report = json.loads(evidence.read_text(encoding="utf-8"))
            self.assertTrue(report["temporary_vault_removed"])
            self.assertTrue(report["synthetic_only"])
            self.assertEqual(len(report["steps"]), 4)
            self.assertEqual(report["steps"][2]["project"], PROJECT)
            self.assertEqual(report["steps"][2]["result"]["records"][0]["content"], DECISION)
            self.assertEqual(report["steps"][3]["result"]["records"], [])
            self.assertNotIn(str(root), evidence.read_text(encoding="utf-8"))

    def test_existing_evidence_is_preserved_before_running_demo(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory) / "existing.json"
            evidence.write_text("keep this evidence", encoding="utf-8")
            with patch("local_memory_bridge.demo.run_demo") as run, self.assertRaises(SystemExit):
                main(["--record", str(evidence)])
            run.assert_not_called()
            self.assertEqual(evidence.read_text(encoding="utf-8"), "keep this evidence")
