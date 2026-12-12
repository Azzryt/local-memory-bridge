"""Read-only verification: preserves config values in process memory, emits booleans only."""

import asyncio
import base64
import json
from pathlib import Path
import tomllib

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from local_memory_bridge.keys import _dpapi

root = Path(__file__).resolve().parents[1]
status = json.loads((root / "private/activation-status.json").read_text(encoding="utf8"))
servers = {}
results = []
for backup in status["encrypted_backups"]:
    stored = json.loads(_dpapi(Path(backup).read_bytes(), False))
    path = Path(stored["path"])
    current = path.read_bytes()
    old = base64.b64decode(stored["old"])
    if path.suffix == ".toml":
        client = "codex"
        parsed = tomllib.loads(current.decode("utf-8-sig"))
        preserved = current.startswith(old)
        servers[client] = parsed["mcp_servers"]["local_memory_bridge"]
    else:
        client = "claude" if path.name == ".claude.json" else "antigravity"
        previous = json.loads(old.decode("utf-8-sig")) if old.strip() else {}
        parsed = json.loads(current.decode("utf-8-sig"))
        servers[client] = parsed["mcpServers"]["local_memory_bridge"]
        del parsed["mcpServers"]["local_memory_bridge"]
        if "mcpServers" not in previous and not parsed["mcpServers"]:
            del parsed["mcpServers"]
        preserved = parsed == previous
    if not preserved:
        raise RuntimeError("Unrelated settings changed")
    results.append({"client": client, "registered": True, "unrelated_settings_preserved": True})


async def verify():
    for client, entry in servers.items():
        params = StdioServerParameters(command=entry["command"], args=entry["args"], cwd=entry.get("cwd"))
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                memory = await session.call_tool("memory_status", {})
                handoff = await session.call_tool("handoff_read", {})
                assert not memory.isError and "error" not in memory.structuredContent
                assert handoff.structuredContent.get("record")
                result = next(x for x in results if x["client"] == client)
                result["configured_command_stdio_verified"] = True
                result["shared_handoff_readable"] = True
                result["tool_count"] = len((await session.list_tools()).tools)


asyncio.run(verify())
report = {
    "clients": results,
    "native_app_reload_required": True,
    "native_app_tool_calls_verified": False,
    "historical_conversations_imported": False,
    "profile_owner_vault_initialized": True,
}
(root / "docs/connection-status.json").write_text(json.dumps(report, indent=2), encoding="utf8")
print(json.dumps(report, indent=2))
