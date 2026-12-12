"""Operational setup under the real profile owner; no model/API calls or history import."""

import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from local_memory_bridge.connections import prepare_connections, apply_connections
from local_memory_bridge.errors import VaultError
from local_memory_bridge.keys import load_key
from local_memory_bridge.store import Vault

parser = argparse.ArgumentParser()
parser.add_argument("--home", required=True, type=Path)
parser.add_argument("--vault", required=True, type=Path)
parser.add_argument("--handoff", required=True, type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
try:
    if os.name != "nt":
        raise VaultError("windows_required")
    import win32api

    if win32api.GetUserName().casefold() != args.home.name.casefold():
        raise VaultError("run_from_your_windows_account")
    plans = prepare_connections(root / "private/client-config", args.home)
    key = load_key(args.vault, create=True)
    with Vault(args.vault, key) as vault:
        existing = vault.list_kind("shared", "handoff", 1)
        if existing:
            handoff = existing[0]
        else:
            handoff = vault.save(
                "shared",
                args.handoff.read_text(encoding="utf8"),
                kind="handoff",
                client="codex",
                fingerprint="initial-setup-handoff",
                origin="initial-setup-handoff",
            )
    backups = apply_connections(plans, root / "private/config-backups")
    result = {
        "registered_clients": [p["client"] for p in plans],
        "encrypted_backups": backups,
        "handoff_id": handoff["id"],
        "handoff_revision": handoff["revision"],
        "existing_handoff_preserved": bool(existing),
        "real_clients_reload_required": True,
        "historical_conversations_imported": False,
    }
    (root / "private/activation-status.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result, indent=2))
except (VaultError, OSError) as exc:
    print(json.dumps({"error": str(exc) if isinstance(exc, VaultError) else "filesystem_operation_failed"}))
    raise SystemExit(2)
