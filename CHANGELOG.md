# Changelog

## 0.1.0 — local prerelease, not published

- Encrypted shared vault, DPAPI key lifecycle, Arabic/English keyed search and transactional v1→v2 migration with backup.
- Preview/commit history import with redaction/quarantine, fingerprints, deduplication and interrupted-file rollback.
- Eight scoped MCP tools, revision-safe handoffs/tasks, paginated reads and bounded output.
- Portable encrypted recovery, user review/release/confirmation/deletion, plaintext export and optional foreground watch.
- Client configuration preview/install/guarded rollback with encrypted backups and preservation of existing settings.
- 70 synthetic tests passing locally after the independent review fix pass; Windows/Linux CI configured, wheel built and package stdio smoke passed, 10,000-record local benchmark recorded.
- Registered all three client commands with encrypted backups, verified unchanged unrelated settings, and read the shared setup handoff through each registered command. Native app reload/tool calls and historical import rollout remain pending.

## Unreleased — implementation checkpoint

- Added descriptor-verified, read-only Antigravity SQLite/Protobuf text reader and counts-only scan command.
- Added strict protobuf validation, committed-WAL snapshot tests, source non-modification checks, synthetic fixtures, and Codex/Claude/common JSONL readers.
- Drafted DPAPI key lifecycle, encrypted store, keyed search, revision/conflict and deletion tests. Crypto/store tests are blocked by dependency downloads and have not passed.
- No persistent import, MCP connection, background service, live client configuration change, or package release yet.
