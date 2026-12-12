"""Print MCP server names/config presence only, never configuration values."""

import json
from pathlib import Path
import tomllib

home = Path(r"C:\Users\zeyad")
for relative in (
    ".codex/config.toml",
    ".claude.json",
    ".gemini/config/mcp_config.json",
    ".gemini/antigravity-cli/mcp_config.json",
):
    path = home / relative
    result = {"path": str(path), "exists": path.exists()}
    if path.exists():
        try:
            value = (
                tomllib.loads(path.read_text(encoding="utf-8-sig"))
                if path.suffix == ".toml"
                else json.loads(path.read_text(encoding="utf-8-sig"))
            )
            result["mcp_server_names"] = sorted(
                value.get("mcp_servers" if path.suffix == ".toml" else "mcpServers", {})
            )
        except Exception as exc:
            result["error"] = type(exc).__name__
            result["bytes"] = path.stat().st_size
            result["error_line"] = getattr(exc, "lineno", None)
            result["error_column"] = getattr(exc, "colno", None)
    print(json.dumps(result))
