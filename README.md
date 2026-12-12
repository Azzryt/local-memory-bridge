# Local Memory Bridge — implementation in progress

Independent local memory for Codex, Claude Code and Google Antigravity. **Not ready for storing real or sensitive data yet.** The approved design and execution plan are under `docs/superpowers/`.

## Verified feature: read-only conversation scan

The Antigravity CLI adapter reads SQLite through a read-only connection and takes an in-memory backup including committed WAL records. Checkpointed sources without WAL use immutable mode to avoid creating sidecars. WAL-bearing sources require an existing SHM file; otherwise the reader refuses them explicitly. SQLite uses existing shared-memory coordination for live WAL reads. It validates protobuf wire format and descriptor-verified fields for agy 1.1.15. It extracts user text and visible assistant replies, excludes thinking, tool arguments/results, signatures and attachments, and reports unsupported/corrupt inputs explicitly. No source history is persistently imported.

Run from this folder with the project environment:

```powershell
python scripts/run.py local_memory_bridge.cli scan --adapter antigravity --source "$env:USERPROFILE/.gemini/antigravity-cli/conversations"
```

Output contains counts/error codes only. Exit 2 means at least one file failed or no matching input was found. A failed file contributes no message counts. `docs/antigravity-compatibility.json` records the actual local compatibility run and whether source DB/WAL hashes remained unchanged. Counts are observations, not a guarantee of complete history coverage.

Codex/Claude Code/common JSONL adapters and Codex Zstandard support are being tested with synthetic fixtures. Compressed parsing requires `zstandard`.

## Development

```powershell
python scripts/bootstrap.py
python scripts/run.py test
```

Bootstrap creates `.venv` here; it does not install global packages. On this computer it prefers the installed Python 3.14 runtime over the default 3.15. Elsewhere it uses the caller's Python (3.12+ required).

Dependency downloads currently time out in this execution environment. The encrypted-vault/key code is a **draft awaiting its crypto dependencies and passing tests**. MCP server, preview/commit imports, portable recovery, client configuration and live three-client integration are not implemented or verified. There is no server listening on a port, no running watcher, and no client settings have been changed.

## Intended privacy boundary

The approved design uses encrypted payloads with a DPAPI-protected current-user key and keyed word indexes. Such indexes reveal repeated-token equality/association, sizes and write activity. Encryption cannot protect against malware running as the same user. Original application logs are not retroactively encrypted. Content retrieved by a hosted assistant may be transmitted to its provider. These are design properties, not verified claims about the current draft.

Only synthetic tests and aggregate compatibility evidence belong in Git. Never add live conversation files, credentials, database copies, keys or private exports. `private/`, local environments and runtime data patterns are ignored.
