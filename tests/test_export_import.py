import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_memory_bridge.admin import export_plaintext, import_plaintext
from local_memory_bridge.cli import main
from local_memory_bridge.errors import VaultError
from local_memory_bridge.store import Vault

_BASE = json.loads(
    '{"id":"11111111-1111-4111-8111-111111111111","revision":1,"project":"shared",'
    '"content":"Synthetic note","kind":"note","client":"claude","status":"proposed",'
    '"evidence_ids":[],"supersedes":null,"meta":{},"created_at":"2026-01-15T12:00:00+00:00",'
    '"quarantined":false}'
)


def _counts(imported=0, duplicates=0, quarantined=0, forgotten=0):
    return {
        "imported": imported,
        "skipped_duplicate": duplicates,
        "quarantined": quarantined,
        "forgotten": forgotten,
    }


def json_line(**kw):
    return _dump({**_BASE, **kw})


def _dump(*rows):
    return "".join(json.dumps(r) + "\n" for r in rows)


class ExportImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = Vault(self.root / "va", os.urandom(32))
        self.dest = Vault(self.root / "vb", os.urandom(32))
        for fn in (self.tmp.cleanup, self.dest.close, self.source.close):
            self.addCleanup(fn)

    def write_fixture(self, name, data):
        p = self.root / name
        p.write_bytes(data) if isinstance(data, bytes) else p.write_text(data, encoding="utf-8")
        return p

    def import_shared(self, vault, path):
        return import_plaintext(vault, "shared", path)

    def test_round_trip_provenance_timestamps_evidence_and_meta(self):
        t0, t1 = "2026-01-10T08:00:00+00:00", "2026-01-11T09:00:00+00:00"
        saved = self.source.save(
            "shared", "Drop Redis cache", kind="decision", client="claude", created_at=t0
        )
        self.source.confirm("shared", saved["id"])
        kw = dict(kind="handoff", client="codex", evidence_ids=[saved["id"]], created_at=t1)
        self.source.save("shared", "Handoff Redis", **kw, meta={"timestamp": 1736586000})
        self.source.save("shared", "Chat msg", kind="conversation", client="common", meta={"timestamp": None})
        export_path = self.root / "export.jsonl"
        self.assertEqual(export_plaintext(self.source, "shared", export_path), 3)
        raw = [json.loads(x) for x in export_path.read_text(encoding="utf-8").splitlines()]
        self.assertTrue(all("export_version" not in x for x in raw))
        self.assertEqual(self.import_shared(self.dest, export_path), _counts(imported=3))
        decision = self.dest.search("shared", "Redis cache")[0]
        self.assertEqual(
            (decision["kind"], decision["client"], decision["status"]),
            ("decision", "claude", "user-confirmed"),
        )
        handoff = self.dest.list_kind("shared", "handoff")[0]
        self.assertEqual(
            (decision["created_at"], handoff["client"], handoff["evidence_ids"]),
            (t0, "codex", [decision["id"]]),
        )
        message = self.dest.search("shared", "Chat msg")[0]
        self.assertEqual(
            (handoff["meta"]["timestamp"], message["kind"], message["status"]),
            (1736586000, "conversation", "historical"),
        )
        self.assertIsNone(message["meta"]["timestamp"])
        v1 = self.write_fixture("v1.jsonl", json_line(id="v1", export_version=1, content="Versioned"))
        self.assertEqual(self.import_shared(self.dest, v1), _counts(imported=1))

    def test_dedup_same_vault_within_file_distinct_sources_and_forget(self):
        self.source.save("shared", "Same text", kind="decision", client="claude")
        self.source.save("shared", "Same text", kind="decision", client="codex")
        export_path = self.root / "dups.jsonl"
        export_plaintext(self.source, "shared", export_path)
        lines = export_path.read_text(encoding="utf-8").splitlines()
        duplicates = next(x for x in lines if json.loads(x)["client"] == "claude")
        export_path.write_text("\n".join([*lines, duplicates]) + "\n", encoding="utf-8")
        self.assertEqual(self.import_shared(self.dest, export_path), _counts(imported=2, duplicates=1))
        self.assertEqual(len(self.dest.search("shared", "Same text")), 2)
        self.assertEqual(self.import_shared(self.dest, export_path), _counts(duplicates=3))
        self.assertEqual(self.import_shared(self.source, export_path), _counts(duplicates=3))
        record_id = next(r["id"] for r in self.dest.search("shared", "Same text") if r["client"] == "claude")
        self.dest.forget("shared", record_id)
        self.assertEqual(self.import_shared(self.dest, export_path), _counts(duplicates=1, forgotten=2))
        plain_record = self.source.save("shared", "Plain forgettable note", kind="decision", client="claude")
        plain_export = self.root / "plain_forget.jsonl"
        export_plaintext(self.source, "shared", plain_export)
        self.source.forget("shared", plain_record["id"])
        self.assertEqual(self.import_shared(self.source, plain_export), _counts(duplicates=2, forgotten=1))
        self.assertEqual(self.source.search("shared", "Plain forgettable"), [])
        self.assertEqual(self.source.status("shared")["records"], 2)

    def test_quarantine_preserved_and_never_released(self):
        self.source.save("shared", "Visible note", client="codex")
        self.source.save("shared", "Quarantined plain note", client="claude", quarantine=True)
        export_path = self.root / "q.jsonl"
        export_plaintext(self.source, "shared", export_path, include_quarantine=True)
        self.assertEqual(self.import_shared(self.dest, export_path), _counts(imported=2, quarantined=1))
        self.assertEqual(self.dest.search("shared", "Quarantined"), [])
        quarantine_id = self.dest.quarantine_list("shared")[0]["id"]
        with self.assertRaises(VaultError):
            self.dest.get("shared", quarantine_id)
        self.assertTrue(self.dest.get("shared", quarantine_id, include_quarantine=True)["quarantined"])
        rows = [
            {**json.loads(x), "quarantined": False}
            for x in export_path.read_text(encoding="utf-8").splitlines()
        ]
        flipped_export = self.write_fixture("flip.jsonl", _dump(*rows))
        self.assertEqual(self.import_shared(self.dest, flipped_export), _counts(duplicates=2))
        self.assertEqual(self.dest.status("shared")["quarantined"], 1)
        self.assertEqual(self.import_shared(self.source, flipped_export), _counts(duplicates=2))
        self.assertEqual(self.source.status("shared")["quarantined"], 1)
        exported_rows = [json.loads(line) for line in export_path.read_text(encoding="utf-8").splitlines()]
        visible_row = next(row for row in exported_rows if not row["quarantined"])
        unrelated_row = json_line(id="unrelated-before-conflict", content="Should roll back")
        conflict_export = self.write_fixture(
            "quarantine_conflict.jsonl",
            unrelated_row + _dump({**visible_row, "quarantined": True}),
        )
        for target_vault in (self.dest, self.source):
            before_status = target_vault.status("shared")
            with self.assertRaisesRegex(VaultError, "^invalid_export_record$"):
                self.import_shared(target_vault, conflict_export)
            self.assertEqual(target_vault.status("shared"), before_status)
            self.assertEqual(target_vault.search("shared", "Should roll back"), [])
            self.assertEqual(len(target_vault.search("shared", "Visible note")), 1)
        sensitive = self.write_fixture("sec.jsonl", json_line(id="s1", content="key=sk-" + "a" * 32))
        self.assertEqual(self.import_shared(self.dest, sensitive), _counts(imported=1, quarantined=1))

    def test_malformed_surrogates_nesting_truncated_and_errors(self):
        self.dest.save("shared", "Baseline record")
        marker = "CANARY_NO_ECHO_999"
        file_error, record_error, version_error = (
            "invalid_export_file",
            "invalid_export_record",
            "unsupported_export_version",
        )
        prefix = json_line(id="ok-p", content=f"Prefix {marker}")
        no_q = {k: v for k, v in _BASE.items() if k != "quarantined"}
        deep = json.loads('{"a":' * 40 + "1" + "}" * 40)
        dup_quarantine_row = (
            '{"id":"dup-q","revision":1,"project":"shared","content":"'
            + marker
            + '","kind":"note","client":"claude","status":"proposed","evidence_ids":[],'
            '"supersedes":null,"meta":{},"created_at":"2026-01-15T12:00:00+00:00",'
            '"quarantined":true,"quarantined":false}\n'
        )
        dup_nested_key_row = json_line(id="dup-meta", content=marker, meta={"tag": 1}).replace(
            '{"tag": 1}', '{"tag": 1, "tag": 2}'
        )
        overflow_meta_row = json_line(id="inf-meta", content=marker, meta={"timestamp": 1}).replace(
            '{"timestamp": 1}', '{"timestamp": 1e999}'
        )
        nested_overflow_row = json_line(id="nested-inf", content=marker, meta={"nested": [1]}).replace(
            '{"nested": [1]}', '{"nested": [{"limit": -1e999}]}'
        )
        cases = [
            ("corrupt", prefix + '{"content":"' + marker, file_error),
            ("bad_utf8", prefix.encode() + b"\xff\xfe\n", file_error),
            (
                "surrogate_c",
                prefix + json_line(id="sc", content="__S__").replace("__S__", f"{marker} \\udfff"),
                file_error,
            ),
            (
                "surrogate_m",
                prefix + json_line(id="sm", meta={"k": "__S__"}).replace("__S__", "\\ud800"),
                file_error,
            ),
            ("deep_nest", prefix + json_line(id="dn", meta=deep), file_error),
            ("rec_nest", prefix + ("[" * 1500) + ("]" * 1500) + "\n", file_error),
            ("nan", prefix + '{"kind":"note","content":"ok","revision":NaN}\n', file_error),
            ("dup_quarantine_key", prefix + dup_quarantine_row, file_error),
            ("dup_nested_key", prefix + dup_nested_key_row, file_error),
            ("overflow_float_meta", prefix + overflow_meta_row, file_error),
            ("nested_overflow_float_meta", prefix + nested_overflow_row, file_error),
            ("bad_ver", prefix + json_line(id="v2", export_version=2, content=marker), version_error),
            ("missing_q", prefix + _dump({**no_q, "id": "no-q", "content": marker}), record_error),
            ("kind_only", prefix + _dump({"kind": "note", "content": marker}), record_error),
            ("plan", prefix + json_line(id="ip", kind="import_plan", content=marker), record_error),
            ("bad_ts", prefix + json_line(id="bt", meta={"timestamp": True}), record_error),
            ("contra_q", json_line(id="c1") + json_line(id="c1", quarantined=True), record_error),
            (
                "big_meta",
                prefix + json_line(id="big", meta={"b": "x" * (1024 * 1024)}),
                "record_metadata_limit",
            ),
        ]
        for name, payload, expected in cases:
            with self.subTest(case=name), self.assertRaises(VaultError) as ctx:
                self.import_shared(self.dest, self.write_fixture(f"bad_{name}.jsonl", payload))
            self.assertEqual((str(ctx.exception), self.dest.status("shared")["records"]), (expected, 1))
            self.assertNotIn(marker, str(ctx.exception))
        with self.assertRaisesRegex(VaultError, "source_unavailable"):
            self.import_shared(self.dest, self.root / "missing.jsonl")
        valid, err = self.write_fixture("valid.jsonl", prefix), VaultError("authentication_failed")
        with patch.object(self.dest, "get", side_effect=err), self.assertRaisesRegex(VaultError, str(err)):
            self.import_shared(self.dest, valid)

    def test_cli_counts_only_and_clean_surrogate_refusal(self):
        (home := self.root / "home").mkdir()
        env = {"HOME": str(home), "USERPROFILE": str(home)}
        if os.name != "nt":
            env["LMB_VAULT_KEY"] = base64.b64encode(os.urandom(32)).decode("ascii")

        def run(vdir, *args, stdin=""):
            out, err = io.StringIO(), io.StringIO()
            with patch.dict(os.environ, env), redirect_stdout(out), redirect_stderr(err):
                with patch("sys.stdin", io.StringIO(stdin)):
                    code = main(["--vault", str(vdir), "--project", "shared", *args])
            return code, out.getvalue(), err.getvalue()

        src, dst, export_path = self.root / "c_src", self.root / "c_dst", self.root / "c_exp.jsonl"
        self.assertEqual(run(src, "init")[0] + run(dst, "init")[0], 0)
        self.assertEqual(run(src, "save", "--kind", "decision", stdin="CLI_VIS")[0], 0)
        self.assertEqual(run(src, "save", stdin="Patient CLI_Q")[0], 0)
        self.assertEqual(run(src, "export", "--output", str(export_path), "--include-quarantine")[0], 0)
        code, out, err = run(dst, "import-export", str(export_path))
        self.assertEqual((code, err, json.loads(out)), (0, "", _counts(imported=2, quarantined=1)))
        self.assertFalse(any(handoff in out for handoff in ("CLI_VIS", "CLI_Q", str(export_path))))
        self.assertEqual(json.loads(run(dst, "import-export", str(export_path))[1]), _counts(duplicates=2))
        self.assertEqual(len(json.loads(run(dst, "search", "CLI_VIS")[1])["records"]), 1)
        self.assertEqual(json.loads(run(dst, "search", "CLI_Q")[1])["records"], [])
        malformed = json_line(id="s", content="__S__").replace("__S__", "SECRET_SUR \\udfff")
        code, out, err = run(dst, "import-export", str(self.write_fixture("cli_sur.jsonl", malformed)))
        self.assertEqual((code, err, json.loads(out)), (2, "", {"error": "invalid_export_file"}))
        self.assertNotIn("SECRET_SUR", out)
