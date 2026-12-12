"""Synthetic fixture server; explicit test key never enters production configuration."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from local_memory_bridge.store import Vault
from local_memory_bridge.server import build_server

with Vault(Path(sys.argv[1]), b"x" * 32) as vault:
    build_server(vault, "synthetic-project", sys.argv[2]).run(transport="stdio")
