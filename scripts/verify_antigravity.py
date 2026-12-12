"""Local diagnostic: compare main/WAL hashes, emit counts only."""

import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from local_memory_bridge.cli import scan

root = Path(r"C:\Users\zeyad\.gemini\antigravity-cli\conversations")


def fingerprints():
    found = {}
    for path in root.iterdir():
        if path.is_file() and (path.suffix == ".db" or path.name.endswith(".db-wal")):
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            found[path.name] = digest.hexdigest()
    return found


before = fingerprints()
report, code = scan(root, "antigravity")
after = fingerprints()
report["main_and_wal_files_unchanged"] = before == after
report["source_file_count_hashed"] = len(before)
report["tested_agy_version"] = "1.1.15"
report["limitations"] = [
    "text only; tools, thinking, attachments and config excluded",
    "experimental versioned adapter; unknown schemas fail explicitly",
    "no persistent user-history import performed",
]
destination = Path(__file__).resolve().parents[1] / "docs" / "antigravity-compatibility.json"
destination.write_text(json.dumps(report, indent=2), encoding="utf8")
print(json.dumps(report, indent=2))
raise SystemExit(0 if report["main_and_wal_files_unchanged"] else 3)
