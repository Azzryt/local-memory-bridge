from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from local_memory_bridge.cli import main
from tests.test_adapters import make_agy, uint, blob


class ScanTests(unittest.TestCase):
    def test_wrong_text_wire_type_fails_entire_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "invalid.db"
            make_agy(p, [(0, 15, 3, uint(1, 15) + blob(20, b"\x0dTEST"), 0)])
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(["scan", "--adapter", "antigravity", "--source", str(p)])
            result = json.loads(output.getvalue())
            self.assertEqual((code, result["messages"], result["failed_files"]), (2, 0, 1))

    def test_scan_reports_counts_and_never_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_agy(root / "synthetic.db")
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(["scan", "--adapter", "antigravity", "--source", str(root)])
            report = json.loads(output.getvalue())
            self.assertEqual(code, 0)
            self.assertEqual(report["messages"], 2)
            self.assertEqual(report["roles"], {"user": 1, "assistant": 1})
            for marker in ("مرحبا", "Visible reply", "PRIVATE_THINKING", str(root)):
                self.assertNotIn(marker, output.getvalue())

    def test_scan_exposes_corrupt_files_as_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bad.db").write_bytes(b"not a database")
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(["scan", "--adapter", "antigravity", "--source", str(root)])
            report = json.loads(output.getvalue())
            self.assertEqual(code, 2)
            self.assertEqual(report["readable_files"], 0)
            self.assertEqual(report["failed_files"], 1)

    def test_scan_unavailable_directory_has_explicit_error(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["scan", "--adapter", "antigravity", "--source", "Z:/does-not-exist/lmb-test"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(output.getvalue())["error"], "source_unavailable")
