# Changelog

## Unreleased — implementation checkpoint

- Added descriptor-verified, read-only Antigravity SQLite/Protobuf text reader and counts-only scan command.
- Added strict protobuf validation, committed-WAL snapshot tests, source non-modification checks, synthetic fixtures, and Codex/Claude/common JSONL readers.
- Drafted DPAPI key lifecycle, encrypted store, keyed search, revision/conflict and deletion tests. Crypto/store tests are blocked by dependency downloads and have not passed.
- No persistent import, MCP connection, background service, live client configuration change, or package release yet.
