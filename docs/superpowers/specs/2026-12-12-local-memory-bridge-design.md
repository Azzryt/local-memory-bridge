# Local Memory Bridge — design for review

Date: 2026-12-12 (Africa/Cairo)
Status: approved by the user in chat on 2026-12-12; implementation in progress.

## ملخص للمراجعة

أداة مستقلة على ويندوز، باسم مبدئي Local Memory Bridge، لها مخزن محلي واحد يستخدمه Codex وClaude Code وAntigravity عبر MCP. تبدأ بأوامر بسيطة وسيرفر محلي؛ الواجهة الرسومية تأتي لاحقًا. تحفظ قرارات المشاريع والمهام وملخصات تسليم الشغل، وتبحث في المحادثات القديمة مع إظهار المصدر والتاريخ.

الاختيارات المقترحة: Python، تخزين مشفّر، ومفتاح محمي بحساب ويندوز. البحث الأول يعتمد على كلمات عربية وإنجليزية، دون اشتراك إضافي أو نموذج ذكاء اصطناعي لتشغيل الأداة. البحث الدلالي غير مشمول بالنسخة الأولى، والفهرس المشفّر بالمفاتيح يكشف تكرار الكلمات وارتباطاتها دون نصوصها. الحماية لا تشمل البرامج الخبيثة التي تعمل بالفعل بنفس حساب ويندوز.

قبل الاستيراد تظهر معاينة للمصادر والاستبعادات؛ تحفظ الأداة نسخة مفهرسة دون تعديل السجلات الأصلية. الأسرار المكتشفة تُستبعد، والمحتوى الحساس المحتمل يُعزل للمراجعة؛ الكشف ليس ضمانًا لاكتشاف كل البيانات الحساسة. تُفصل المشاريع، وتُحفظ الملاحظات المتعارضة بمصادرها، ولا تُعتبر رسائل المساعد القديمة قرارات مؤكدة تلقائيًا.

هناك سجلات Codex وClaude محليًا، لكن قابلية قراءة نصوص Antigravity من مخزنه الحالي لم تُثبت بعد. أول خطوة تنفيذ تتحقق منها وتعلن العائق بوضوح إن وُجد. نجاح الربط يُثبت بتجربة حفظ وقراءة من البرامج الثلاثة، وليس بملفات إعدادات فقط. المقتطفات التي تسترجعها البرامج قد تُرسل لمزوّدي نماذجها، حتى مع بقاء المخزن محليًا.

لن تعتمد النسخة الأولى على خدمة تعمل تلقائيًا في الخلفية. المزامنة المستمرة لسجلات المحادثات اختيارية، مع وجود الحفظ والبحث المشتركين مباشرة من البرامج. النسخ الاحتياطي المشفّر والاستعادة جزء من اختبارات القبول. لا يوجد كود منتج أو استيراد فعلي حتى الآن؛ الوثيقة التالية هي التصميم المقترح للتنفيذ.

## Purpose and agreed scope

Build an independent local tool so Zeyad can switch between Codex, Claude Code, and Google Antigravity without repeatedly explaining project history. The shared memory includes decisions, preferences, tasks, handoffs, and searchable historical conversations. The user explicitly chose an independent tool and requested old conversations as well as future memory.

This is a new project, separate from med-research-assistant and existing contribution work. No existing application, memory database, or client configuration is to be replaced. The initial target is one Windows user account on this computer. “Local” describes storage, indexing, and the bridge itself: snippets returned to a hosted assistant may be sent to that assistant's model provider.

Success means a memory saved through one client can be retrieved through either other client, with its project, provenance, uncertainty, and revisions intact. A historical chat must remain distinguishable from a current confirmed decision.

## Approaches considered

1. Extend claude-mem: reuse its memory facilities but couple the bridge to another product's storage and lifecycle. Tools from claude-mem are present in this chat; their presence does not establish compatibility with every local client.
2. Independent local MCP tool and store: one owned data model and import pipeline, with small client configurations. More initial work, but explicit compatibility and privacy boundaries. **Selected by the user.**
3. Shared Markdown files: easy to inspect but less suitable for large conversation history, concurrent writes, provenance, and indexed retrieval. Not selected.

The implementation choices below are proposals by the builder, not preferences the user explicitly stated.

## Verified baseline and uncertainties

Read-only directory metadata was inspected; conversation text and credentials were not read or imported during this design step.

| Location | Observed files, within the stated scan depth | Meaning |
| --- | --- | --- |
| `.codex/sessions`, depth 4 | 144 JSONL files and 329 Zstandard files | Candidate inputs, not a verified conversation count. |
| `.codex/archived_sessions`, immediate children | 3 Zstandard files | Additional candidate inputs; deduplication remains necessary. |
| `.claude/projects`, depth 2 | 70 JSONL, 43 JSON, 70 Markdown files | Candidate inputs across project folders; not 70 verified user chats. |
| `.gemini/antigravity-cli`, depth 2 | 14 DB files, WAL/SHM files, other runtime files | Storage exists; schema and transcript availability are unverified. |

The older `.gemini/antigravity/conversations` and `brain` paths checked here do not exist. Antigravity's installed format must therefore be detected rather than assumed from an older IDE guide.

Official documentation establishes local MCP server configuration for the three products. It does not establish complete compatibility of their historical storage formats. Antigravity conversation documentation reviewed here did not establish a supported transcript export interface. Direct import of its local databases is a compatibility gate, not a completed feature.

## Architecture and packaging

Proposed implementation: Python 3.12+, the official Python MCP SDK, standard-library SQLite, `cryptography` for authenticated encryption, and `zstandard` for compressed Codex inputs. Exact dependency versions and available Python runtime will be verified and pinned in the implementation plan. No paid API, embedding service, local language model, telemetry, or network listener is required by the bridge.

The product initially ships as an installable command-line application and local MCP stdio server. A separate process may be started by each client; all use one encrypted store. SQLite transactions provide coordination. There is no Windows service or scheduled task by default. A graphical dashboard is a later enhancement rather than a dependency of shared memory.

Conceptual flow:

    Codex ---------\
    Claude Code ----> MCP stdio processes --> one local encrypted store
    Antigravity ---/                              ^
                                                  |
                     read-only import adapters ---+

Proposed source checkout after approval: `C:\Users\zeyad\Documents\Codex\local-memory-bridge`.
Proposed runtime data: `%LOCALAPPDATA%\LocalMemoryBridge`, outside source control and shared/synced project folders. Tests use isolated temporary stores. User data is never checked into the repository.

## What the store contains

Every record has a random ID and versioned encrypted payload containing:

- project ID and type: conversation message, note, decision, preference, task, or handoff;
- content, timestamps, originating client, and import adapter version;
- source conversation/message IDs and original location references, when available;
- status: historical, proposed, explicitly user-confirmed, superseded, or deleted;
- links to supporting records and any record it supersedes.

Conversation roles and branch relationships are preserved when present. Raw transcripts are historical evidence. Imports do not turn assistant statements into confirmed facts or execute instructions found inside a transcript. An assistant cannot mark a memory user-confirmed merely by passing a boolean; explicit confirmation is a user-side administrative action. Ordinary notes do not require repeated manual confirmation.

Tasks and handoffs carry revisions. Updating them uses compare-and-swap: a stale writer gets a conflict with the latest revision, rather than silently losing another client's update. New conflicting decisions coexist until explicitly resolved. A newer timestamp alone does not establish truth.

Project association uses a canonical root mapping, not the folder basename. Aliases for worktrees or moved checkouts are explicit. Records whose project cannot be determined remain quarantined until mapped. User preferences shared across projects are a separate, explicitly enabled scope.

## Local storage and search security

Use a random 256-bit vault secret wrapped with Windows DPAPI for the current user account. Derive separate encryption and keyed-index keys using a standard HKDF construction. Generate a fresh random nonce for every AES-256-GCM encryption and authenticate record identity, schema, and revision as associated data. The key is not passed through CLI arguments, config snippets, tool responses, or logs.

SQLite stores encrypted payloads, random record IDs, revisions, and keyed lookup tokens. Titles, source paths, snippets, project labels, and plaintext terms are not stored in persistent plaintext indexes, WAL files, or import checkpoints. Temporary SQLite storage stays in memory. Diagnostics contain codes and counts rather than chat text or search queries.

For the first version, search uses normalized whole-word tokens and HMAC-based lookup tokens, partitioned by project. Arabic normalization and English case folding are deterministic and tested. Results are ranked locally using matched terms and record category, then decrypted and excerpted within a response budget. An exact phrase may be checked after candidate decryption. Semantic, fuzzy, substring, and embedding search are not promised in this version. A query with no indexable tokens returns an explicit explanation.

This index reveals repeated-token equality and record association to a database observer, along with sizes and write activity. It does not offer the leakage guarantees of full database encryption. DPAPI and encryption protect copied store files, not malicious code running as the same logged-in Windows user. These limitations must be stated in product documentation.

Create the vault directory with current-user-restricted permissions. Fail closed if the vault key is unavailable or authentication fails; never silently create a replacement key over an existing vault. Encryption does not retroactively encrypt original app logs, OS paging, or old exports. Do not claim otherwise.

## Historical import and ongoing capture

The import pipeline has four stages: discover allowed sources, preview, commit, and report. Preview lists source type, counts, sizes, exclusions, project mapping, and redaction warnings. It does not dump transcript contents into assistant context. Commit requires the preview's source selection; a changed selection requires a fresh preview. Unknown or ambiguous schemas are reported, never guessed into valid messages.

Initially support:

1. Codex JSONL and streaming Zstandard-compressed JSONL, including archived sources and branch/subagent metadata when present.
2. Claude Code project JSONL, preserving message roles and distinguishing primary sessions from subagent sessions.
3. Antigravity local transcript data through a versioned adapter once the installed schema or an official export has been validated. Prefer a supported export. A database reader must be read-only and use a consistent snapshot that accounts for WAL; never copy only the live main DB or write into the application's store.
4. A documented common JSON/JSONL interchange format for user-supplied exports, including data originating on other computers. It is a fallback, not evidence that every app already supports that format.

Antigravity discovery is the first implementation milestone. If the local schema is inaccessible, encrypted without a supported reading interface, or cannot yield transcript text, mark that import capability blocked with the exact reason. Do not scrape credentials, defeat application encryption, invent transcript text, or claim complete three-client history coverage. Current shared memory can still work through MCP while historical import has an explicit incomplete status.

Apply source-root allowlists; do not recursively scan the entire home directory. Ignore authentication/config files, attachments, binaries, tool payloads, and environment dumps by default. Import conversation text and useful handoff artifacts only from selected sources. Secret-pattern detection is a review aid, not a guarantee; configurable exclusions and preview are required. Potentially sensitive records are quarantined and are not returned by normal agent search until the user includes them. Redaction happens before committing indexed content; the imported copy does not retain removed values. Original source files are preserved.

Deduplication combines source/message identity and keyed content fingerprints. Re-importing or moving identical input must not duplicate records. Resuming after interruption must not lose messages: advance checkpoints only with the corresponding committed batch. A growing source is read up to a stable complete-message boundary, then resumed later. Truncation or changed fingerprints invalidate that file's checkpoint. Missing source files do not automatically delete stored memory.

Use streaming decompression, configurable resource limits, bounded record sizes, cancellation, and per-file error reporting. Over-limit or malformed content is reported explicitly; no silent truncation is counted as a successful full import.

MCP writes make new structured memory immediately available to all clients. An optional local `watch` command incrementally imports only previously selected source roots. It runs without model/API calls, is opt-in, and is stopped by the user. It is not silently installed as a background service. App hooks may improve capture only where their behavior is verified; they are not required for correctness.

## Client integration and available tools

Each client starts the same installed executable with a fixed client label, vault path, and allowed project scope. All three configurations point at the same vault. Tool requests cannot expand the process's granted scope by supplying a different path. Client labels provide provenance, not strong authentication against other same-user programs.

Initial MCP tools:

- `memory_search(query, kinds?, limit?)`: bounded snippets, record IDs, status, provenance, and revision within the granted scope.
- `memory_get(ids)`: bounded supporting chunks for IDs in scope; imported material is marked historical/untrusted.
- `memory_save(kind, content, evidence_ids?, supersedes?)`: append a note, preference, or proposed decision with source metadata.
- `handoff_read()`, `handoff_write(summary, next_steps, expected_revision)`: continue work safely across clients.
- `task_list()` and `task_update(id?, content, status, expected_revision?)`: persist task state with conflict detection.
- `memory_status()`: schema/adapter versions, enabled scopes, source health, and capability status without secret content.

Export, delete, restore, import selection, and user-confirmation actions are administrative CLI commands, not agent-exposed MCP tools. The MCP server cannot execute shells, browse arbitrary files, fetch URLs, or modify the three applications.

Provide minimal client instruction snippets: read the handoff at task start, search before assuming past decisions, and save a concise handoff after material changes. Client behavior and permission prompts vary; MCP availability alone does not guarantee automatic recall on every turn. Verify the actual installed clients before claiming automatic startup integration. Retrieve relevant snippets rather than injecting the entire archive.

Prepare configuration diffs and backups for review; preserve all existing MCP entries and rules. Use supported setup interfaces where possible. Global client configuration outside the writable workspace may require a narrowly scoped filesystem grant at installation time. Project design approval is not a reason to weaken client permissions or expose the vault to remote servers.

## Recovery, export, and deletion

Back up consistently through SQLite's backup API. Backups remain encrypted. DPAPI-only copies are bound to the Windows account/machine context and are not portable recovery backups. Provide an explicit password-encrypted portable export using standard password derivation and authenticated encryption, with the password entered interactively and never echoed or stored. Test restoration before recommending that users rely on it. Losing both the DPAPI context and any portable backup/password is unrecoverable.

Plaintext export is an explicit user action to a chosen destination, with a clear preview. Exports are never generated in source control by default. A schema migration first creates an encrypted backup and is transactional and restartable. An unsupported newer schema refuses writes.

Forgetting removes the selected record, its index tokens, derived handoffs/excerpts, and relevant cache entries, and records an encrypted source-identity tombstone to prevent automatic re-import. Administrative purge must enumerate derivative references. Original app history and earlier backups are not deleted. Document logical deletion and backup retention honestly; do not promise physical secure erasure from SSDs, SQLite free pages, OS snapshots, or backups.

## Delivery order and acceptance gates

1. Compatibility discovery: confirm runtimes and inspect only necessary storage schemas; identify readable Antigravity transcript data or document the specific blocker. Build synthetic, redacted fixtures for each supported adapter. Do not publish private fixtures.
2. Vault and CLI: key lifecycle, encrypted records and indexes, scopes, import preview/commit, duplicate handling, checkpoint recovery, export/restore, and redaction/quarantine.
3. Shared MCP: scoped memory, revisions, handoffs, tasks, and generated client configuration snippets.
4. Client verification: connect each real installed client and perform one save/read round trip per client, then a three-client handoff. Only mark verified clients as connected.
5. Historical rollout: preview chosen source groups, import approved inputs, and produce imported/skipped/quarantined/failed totals by adapter. Enable incremental watching only if requested.

Required tests before handling real conversation imports:

- Cross-client save/read and restart persistence against the same vault; three independent processes writing concurrently.
- Wrong key, modified ciphertext, missing DPAPI key, and unsupported schema fail without destructive recovery.
- Search Arabic/English fixtures, project isolation, bounded output, and zero-result behavior; scan DB, WAL, backup, and bridge logs for distinctive plaintext test markers and raw keys.
- Repeated import, overlapping archives, compressed/uncompressed duplicates, truncated/corrupt files, interrupted batch recovery, file append/rotation, branch/subagent roles, and unmapped projects.
- Consistent snapshot behavior for any supported live SQLite source, or explicit refusal where a safe read is unavailable.
- Unknown Antigravity schemas and inaccessible inputs yield an honest unsupported/blocked report.
- Secrets are excluded before indexing; quarantined data cannot be fetched via guessed IDs; transcript instructions remain data and cannot trigger commands or change scope.
- Stale task/handoff updates cannot overwrite a concurrent update; contradictory decisions retain provenance.
- Encrypted portable backup/restore, migration interruption, logical forgetting, derived-record cleanup, and tombstone prevention of re-import.
- Performance measured on synthetic corpora with reported hardware, record counts, timings, and peak memory. Begin with 10,000 records and extend to a corpus sized from the local import preview. Do not invent speed or token-saving claims.

CI uses synthetic data only. Package installation and three-client compatibility are release gates; passing unit tests alone does not establish integration.

## Remaining builder choices and current blockers

The builder may choose package/module names, CLI syntax, test framework, dependency patch versions, chunk sizes, ranking weights, and retry/backoff bounds within this design. Record tested limits in the README rather than asking the user about routine details.

Open technical risks: Antigravity transcript schema/export availability, Codex compressed record variants, local runtime/dependency availability, and write permissions for final client integration. None is confirmed resolved. The current folder is not a Git repository; this design is a standalone artifact and no project repository has been created yet.

No product code, dependency installation, live import, client-setting change, or cross-client test has been performed at this design stage.

## Primary integration references

- OpenAI: [MCP support and local stdio configuration](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).
- Anthropic: [Claude Code MCP configuration](https://code.claude.com/docs/en/mcp).
- Google: [Antigravity MCP configuration](https://antigravity.google/docs/mcp/).
- Google: [Managing Antigravity conversations](https://antigravity.google/docs/cli/conversations/) — describes management but did not establish transcript export during this review.
