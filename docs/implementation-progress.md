# Implementation ledger — plan: docs/superpowers/plans/2026-12-12-local-memory-bridge.md

## Continuation after dependency installation — 2026-12-12

### Review fix pass

### Activation and final evidence

- Production registration applied under the actual Windows profile owner, not the sandbox identity. Codex, Claude Code and Antigravity now have a local_memory_bridge MCP entry; original settings/servers were preserved and DPAPI-encrypted originals remain under ignored private/config-backups.
- Created the owner-bound production vault and saved one curated setup handoff from this chat. An existing handoff would have been preserved. No raw historical conversations or medical data were imported into it.
- Read back and compared the real registered configurations against their encrypted originals: unrelated settings preserved for all three. Launched each exact registered command under the profile owner's account, completed official MCP handshakes, discovered eight tools, and read the same shared handoff. Evidence: docs/connection-status.json.
- This does not establish a model tool call from the native applications. Their MCP reload/restart and subsequent memory_status/handoff_read calls remain the required external gate. No application was closed or restarted automatically.
- Final rebuilt-wheel smoke passed: isolated package import, lmb entry point and production stdio memory save/search. Dependencies were deliberately reused from the tested local environment. Evidence: docs/package-smoke.json.
- Latest full source suite remains 70/70 passing; lint passed. GitHub CI is configured but not executed remotely. The project stays on feat/local-memory-bridge and has not been published.
- All material findings from the independent review were fixed in one regression pass; no second review was claimed. Historical import rollout by explicit project remains pending after client reload.

### Detailed fixes

- Independent whole-branch review of 924cf35 identified seven material issues. All were reproduced before fixes: quoted/JSON password redaction, incomplete table layouts, first-key publication race, unstable fallback history IDs, unknown Antigravity conversational payloads/identities, TOML and staging-time configuration changes, and transient source activity in watch.
- Credential redaction now consumes full quoted/JSON values. MCP/import paths share it; explicit end-to-end tests verify that reviewed/indexed content contains none of the synthetic password.
- Existing stores and restored backups must contain all required tables/columns. Lost tombstones/history/index tables are never silently recreated as a healthy existing store.
- Stable source IDs are required; missing message IDs use a timestamp/role identity and ambiguous cases fail explicitly. Physical row positions or filenames are no longer substituted as durable identities. This can reject older malformed/ambiguous logs rather than lose deduplication/forgetting guarantees.
- Registration validates generated TOML and rechecks source bytes after staging, immediately before replacement. A simultaneous independent final rename still cannot be made into a universal filesystem compare-and-swap; run registration while configuration writers are idle. Changes detected during staging are preserved, and encrypted originals support guarded rollback.
- Foreground watching retries file rotation/append races without committing a failed file.
- Final source suite: 70/70 passed, 0 skips/errors in 35.713 seconds. Ruff check passed and final wheel rebuilt. Fresh read-only Antigravity adapter v2 scan: 13 readable files, 23 visible messages, 25 DB/WAL hashes unchanged.
- Package smoke passed after clearing inherited PYTHONPATH for wheel installation and explicitly reusing the installed Windows dependency paths. It verifies package import from the fresh wheel environment, lmb entry point and real production stdio save/search with eight tools. Runtime dependencies are reused; this is not a claim of a hermetic dependency environment.
- Final review: minor (deferred): configuration preparation can replace specific VaultError conflict codes with invalid_client_configuration. It preserves data/settings but reduces diagnostic specificity.
- Final review: Ruling: real-client reload/tool calls, unseen vendor formats and remote CI remain unverified external gates; they are not inferred from fixture labels, read-only scans or a configured workflow.

- Dependency blocker resolved by the user's installation. Baseline 26 tests passed, including DPAPI, encryption and process concurrency.
- Implemented encrypted preview/commit with stable fingerprints, per-file transactions, source identity/content deduplication, append/replay handling, redaction and quarantine. Nine importer tests pass.
- Implemented portable password-encrypted backup/restore, explicit plaintext export, user quarantine review/release/confirmation/forget, and foreground opt-in watching.
- Implemented eight fixed-scope MCP tools. Official SDK stdio tests use three independent labelled processes sharing one store; they cover save/search/handoffs, task revision conflicts, private scopes, guessed quarantine IDs, pagination and bounded responses. This is not a claim that each installed client has loaded the server.
- Added config preview/apply/guarded rollback. Existing entries/settings and original DACLs are preserved; backups are DPAPI encrypted. Tests cover empty Antigravity config, existing other servers, concurrent edits and rollback. A real dry run showed three additions only; no global settings changed yet.
- Tightened protobuf text types, completed-Zstandard-frame validation, authenticated quarantine flags, and fail-closed integrity-marker handling. Schema v1 migrates transactionally to v2 with an encrypted pre-migration backup. Synthetic migration retains data/quarantine and old revision IDs.
- A full run exposed a first-start WAL race (`database is locked`); a cross-process startup lock was added. The reproducing concurrent-init tests and subsequent full suite pass.
- Latest full verification: `python scripts/run.py test` → 58/58 passed, 0 skips/errors (38.822 seconds on local Windows Python 3.14.5). Ruff check passed. Wheel build succeeded. Synthetic 10,000-record benchmark is recorded in `docs/benchmark.json`.
- Package-isolation smoke initially exposed inherited PYTHONPATH affecting pip's installed-package discovery. The smoke runner now clears it during installation and forces the wheel into the isolated package environment; retest pending.
- Configured synthetic-only Windows/Linux Python 3.12–3.14 CI. Remote CI has not run because no remote repository was created or published.
- Remaining: independent whole-branch review/fixes, final wheel smoke, actual MCP registration/reload and real-client tool calls. Real history has only been parsed in read-only compatibility scans; no live history has been persistently imported.
- Ruling: Completed Zstandard frames are validated with bounded streaming before parsing because the streaming reader alone accepted truncated EOF. This adds local decompression work to avoid false successful imports.
- Ruling: Use DPAPI-backed production keys on Windows only; Linux CI injects keys in synthetic fixtures. No plaintext-key fallback is exposed in production.

## Earlier checkpoint history

- 2026-12-12: User approved the design and explicitly requested execution, Antigravity first. Native execution chosen to conserve context.
- Antigravity baseline: installed agy 1.1.15; 12 readable conversation DBs, 410 steps, 190 conversational steps. Probed descriptor field names from installed binary: user_response=19.2, planner response=20.1, modified_response=20.8. Thinking, raw thinking, signatures, tool arguments and message IDs are not visible response text and must not be imported. 12 user texts and 9 visible assistant texts were found; other assistant steps may be tool-only/thinking-only.
- Ruling: Use the installed Python 3.14 runtime for the venv rather than default 3.15, to improve dependency wheel availability; package floor stays 3.12.
- Ruling: New independent repository on feature branch is already isolated from the existing application; no worktree is needed for a nonexistent upstream repository.
- Ruling: Re-scan sources with idempotent per-file transactions instead of storing offsets in the first release. This avoids lost records after append/rotation and compression changes; costs additional local parsing work.
- Private transcript contents have not been printed, copied into fixtures, or imported into a persistent new vault.
- Antigravity extraction checkpoint verified using the new adapter: 13 candidate conversation DBs, 12 readable, 1 explicit invalid-database failure; 21 visible-text records (12 user, 9 assistant). SHA-256 before/after comparison of 25 main/WAL files was identical. This is a read-only parse, not a persistent import or full-history guarantee.
- Adapter and CLI RED observed as missing modules, followed by 10 passing available-reader/CLI tests. Full suite attempted: 12 discovered entries, 10 passed, 2 errors: compressed Codex test lacks zstandard; vault test module cannot import cryptography. The 10 vault methods were not executed. Syntax compilation passed.
- Blocker: repeated pip downloads timed out in the sandbox, after network permission, and in an approved escalated attempt. A direct HTTPS download attempt verified/downloaded only a wheel helper; cryptography, cffi, pycparser, zstandard and setuptools downloads timed out. No security review rejected these operations. No weak crypto fallback was substituted.
- Task 1 is partially implemented/verified; compressed parsing remains unverified. Task 2 key/crypto/store modules are drafts with tests written, not a usable or verified vault. Tasks 3–6 (safe persistent import, recovery/admin, MCP integration, packaging/CI) remain open.
- Independent checkpoint review found two material reader defects: fixed-width protobuf fields could be treated as text, and opening a closed WAL-mode DB could create sidecars. Both were reproduced with failing tests and fixed. Fixed-width types now retain their wire type; checkpointed/no-WAL sources use immutable reading with a concurrent-change guard, while WAL-bearing sources require existing SHM and use the backup API. Immutable reading is never used to silently skip a WAL. On the Windows target source handles are pinned while opening SQLite.
- Additional RED→GREEN regression: snapshot memory cap now uses the source's actual SQLite page size, not an assumed 4096 bytes.
- Final suite: 17 discovered entries, 15 passed, 2 dependency errors unchanged (`test_codex_and_compressed_duplicate_identity`: missing zstandard; `test_vault`: missing cryptography). No full green-suite, build, encryption, MCP or three-client compatibility claim is made.
- Final real-source scan: 13 readable DBs, 23 visible messages (13 user / 10 assistant), 0 failed files, 25 main/WAL hashes unchanged during the scan. Local source contents changed between earlier and final scans; earlier counts are historical observations. No persistent import was performed.
- Ruling: Refuse WAL sources lacking an existing SHM rather than creating source sidecars or using immutable mode to omit WAL rows. Such a source must be checkpointed by its application or supplied through a supported safe export; this limits compatibility but preserves the source.
- Remaining security boundaries: the live WAL path uses SQLite shared-memory coordination; the before/after verification covers main DB and WAL content, not a guarantee that coordination metadata is never touched. Client integration remains disabled and the draft vault remains unvalidated.
