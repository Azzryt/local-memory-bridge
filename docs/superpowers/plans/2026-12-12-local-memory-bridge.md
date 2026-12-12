# Local Memory Bridge Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the approved independent Windows-local shared memory bridge, verifying Antigravity imports first.

**Architecture:** Independent stdio MCP processes share one encrypted SQLite store. Versioned read-only adapters feed a preview/commit pipeline; client-specific configurations grant fixed project scopes. No remote model, embedding API, network listener, or automatic background installation.

**Tech Stack:** Python 3.12+, official MCP SDK, cryptography, zstandard, SQLite, unittest.

**Spec:** `docs/superpowers/specs/2026-12-12-local-memory-bridge-design.md` (approved in chat).

## Global Constraints

- Initial target: one Windows user account; preserve original applications and conversation stores.
- Independent project; do not replace claude-mem or modify med-research-assistant.
- AES-256-GCM payloads, separate HKDF keys, DPAPI-wrapped key, keyed project/token indexes; disclose index equality leakage.
- Historical imports never become confirmed decisions or instructions; exclude tools, thinking, attachments, and config/auth files.
- Exact whole-word Arabic/English retrieval only; bounded output and fixed scope.
- No plaintext imported data in persistent DB indexes, checkpoints, backups, diagnostics, or committed fixtures.
- Schema/format mismatch fails explicitly; do not claim all clients or all history are verified without evidence.
- User explicitly approved the design and requested execution now. Execute natively in this chat; no second plan-approval pause.

## Review Focus

1. Empty/new/inaccessible Antigravity DBs and future payloads must report unsupported without inferring text from arbitrary fields.
2. Concurrent first initialization and stale task revisions must never replace a key or silently overwrite updates.
3. Source append/rotation/partial compressed records must not advance a checkpoint past uncommitted input.
4. Secret-bearing sources and guessed quarantined record IDs must not leak through search, exports, or logs.
5. Restore and forgetting must preserve scopes/tombstones and must not claim physical deletion from old backups.

## File structure and interfaces

- `src/local_memory_bridge/wire.py`: strict bounded protobuf reader, `decode_fields(data: bytes) -> dict[int,list[int|bytes]]`.
- `adapters.py`: `read_messages(path: Path, adapter: str) -> Iterator[dict]`; normalized message keys `source`, `conversation`, `message`, `role`, `content`, `timestamp`, `project_hint`, `parent`.
- `crypto.py`: `Cipher(secret: bytes)`, `seal(payload, aad)`, `open(blob, aad)`, `digest(domain, value)`; DPAPI and portable encryption.
- `keys.py`: restricted directory, race-safe key creation, `load_key(vault: Path, create=False) -> bytes`.
- `store.py`: `Vault(path, secret)`, `save(project,content,kind,client,...)`, `get(project,id)`, `search(project,query,limit)`, `update(... expected_revision)`, `forget`, `confirm`, `backup/restore`.
- `imports.py`: `preview(vault,roots,adapter,project) -> dict`, `commit(vault,preview_id) -> dict`; encrypted plan with exact file fingerprints; repeat import idempotent, changed input refuses commit.
- `server.py`: `build_server(vault,project,client)`, fixed-scope tools and bounded outputs.
- `cli.py`: admin commands init, scan, import-preview, import-commit, search, status, backup, restore, forget, confirm, watch, config, serve.
- `scripts/run.py`: dispatch commands through project venv, no shell interpolation; `scripts/bootstrap.py`: select supported local Python and install pinned dependencies.
- `tests/test_adapters.py`, `test_vault.py`, `test_imports.py`, `test_server.py`, `test_cli.py`: synthetic fixtures only.
- `.github/workflows/ci.yml`, `README.md`, `SECURITY.md`, `CHANGELOG.md`: tests/installation/limits and evidence.

## Task 1: Antigravity and transcript adapters

- [ ] Write tests for user field 19.2, assistant visible response 20.8/20.1, tool/thinking omission, type mismatch, malformed protobuf, unsupported format, unknown schema, WAL snapshot, Codex/Claude roles and compressed sources.
- [ ] Run `python scripts/run.py test tests.test_adapters`; expect failures for missing parser.
- [ ] Implement strict protobuf parsing and versioned adapters with source IDs, timestamp/parent preservation, bounded streaming.
- [ ] Repeat tests; expect all pass. Run local compatibility scan returning counts only; compare against probe results and hash source main/WAL files when idle.
- [ ] Commit adapter feature and evidence without any private source content.

## Task 2: Encrypted vault and key lifecycle

- [ ] Write tests for marker absence in DB/WAL/backup, tampering/wrong key failure, DPAPI restart, missing-key refusal, race-safe initialization, Arabic/English matching, scopes, CAS conflicts, and concurrent processes.
- [ ] Run `python scripts/run.py test tests.test_vault`; expect failures for missing vault.
- [ ] Implement keys, HKDF/AESGCM, keyed index, transactional save/get/search/update/status; no persistent plaintext metadata.
- [ ] Run adapter and vault suites; expect all pass.
- [ ] Commit vault implementation.

## Task 3: Safe historical import

- [ ] Write tests for selected preview/commit, changed inputs, duplicate compressed/uncompressed input, source append, malformed/partial records, interruption rollback, quarantine and redaction before index, unknown project scope.
- [ ] Run `python scripts/run.py test tests.test_imports`; expect failures for absent import pipeline.
- [ ] Implement encrypted preview and fingerprint validation, per-file transactions, keyed deduplication and source-level replay protection. Initial resumption replays a file idempotently rather than trusting byte offsets (simpler correctness for compressed input).
- [ ] Run all implemented suites; expect all pass. Test real Antigravity parse in memory, counts only; live vault import requires user-side preview selection.
- [ ] Commit import pipeline.

## Task 4: Recovery and administration

- [ ] Write tests for encrypted backup and portable restore, bad password, unsupported schema, confirmation, forget of derivatives and no automatic reimport, explicit plaintext export destination and watch cancellation.
- [ ] Run the new tests; expect failures for absent commands/features.
- [ ] Implement admin CLI, password input, protected backups, schema validation, deletion/tombstones, incremental opt-in polling. Never automatically delete sources/backups.
- [ ] Run complete suite; expect all pass, then commit.

## Task 5: MCP sharing and client configuration

- [ ] Write tests for official MCP stdio handshake/save/search across three independently labelled processes, scope denial, quarantined guessed IDs, token/size limits, stale handoff/task conflicts and non-agent admin actions.
- [ ] Run `python scripts/run.py test tests.test_server`; expect absent-server failures.
- [ ] Implement official SDK server and tools; generate config snippets and instruction snippets without changing global client settings.
- [ ] Run complete suite; expect all pass. Verify actual installed-client MCP discovery when possible without model generation or modifying existing entries; report required restarts/grants honestly.
- [ ] Commit MCP feature.

## Task 6: Packaging, CI and release evidence

- [ ] Build/install a wheel into an isolated environment and invoke CLI help/status; test entry point failure before packaging then success after.
- [ ] Add synthetic-only CI for Python 3.12–3.14 on Windows/Linux; Windows DPAPI tests run on Windows, elsewhere explicit injected keys for tests only.
- [ ] Document install/use, import status, privacy/search limits, backup recovery, scopes, and exact connection status. Add local synthetic performance measurement with recorded corpus count/hardware/timings.
- [ ] Run full suite, build, and lint; inspect git diff and ignored files for private artifacts.
- [ ] Commit and dispatch one independent whole-branch review. Address material findings with failing regression tests first and a full passing suite.

## Execution ledger

Current status: Tasks 1–4 implemented and tested. Task 5 tools/config registration and exact-command protocol verification completed; actual native-client reload/tool calls are pending. Task 6 local build/install smoke, lint, benchmark and 70-test suite passed; remote CI is configured, not claimed run. Independent review material findings were reproduced and fixed. Historical rollout remains pending explicit project mapping/client reload. See the ledger for chronological evidence rather than replaying completed tasks.

See `docs/implementation-progress.md` for RED/GREEN evidence, runtime decisions, compatibility results, completed tasks and blockers. No publish or remote push is included.
