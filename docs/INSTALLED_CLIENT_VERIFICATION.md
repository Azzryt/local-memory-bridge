# Installed-client verification attempt: Claude Code

This is a **failure report**, not evidence of successful integration. No
`memory_save`/`memory_search` model tool call round trip was completed inside
an installed client. This note is reproducible and records exactly what was
verified and what remains unverified.

## Environment

| Item | Version / value |
|---|---|
| Client | Claude Code CLI 2.1.353 (`claude --version`, npm global install of `@anthropic-ai/claude-code`) |
| Operating system | Debian GNU/Linux 12 (bookworm) x86-64 — **not Windows** |
| Python | 3.12.16 (cpython, installed via `uv python install 3.12`) |
| Package | `local-memory-bridge` 0.1.2, installed editable from a source checkout with `uv pip install -e .` |
| Model credentials | None (no Anthropic API key or OAuth login in the test environment) |

The project documents Windows with current-user DPAPI as the supported
production platform. This attempt ran on Linux, so the vault key was supplied
explicitly with `LMB_VAULT_KEY` as described in the README's non-Windows
opt-in section. DPAPI behavior is **not** exercised or verified here.

## Procedure

1. Created a fresh virtual environment and installed the package:
   `uv venv --python 3.12` then `uv pip install -e .`. The `lmb` entry point
   was present and `lmb --help` printed the command list.
2. Initialized an explicit separate trial vault outside any client data:
   `lmb --vault <trial-vault-path> --project shared init`
   Output: `{"network_listener": false, "quarantined": 0, "records": 0, "schema": 2, "search": "whole-word"}` (exit 0).
3. Registered the server with the installed client using the CLI's own
   registration command (equivalent in spirit to the README's generated
   Claude Code registration):
   `claude mcp add --scope user local-memory-bridge -e LMB_VAULT_KEY=<key> -- <venv>/lmb --vault <trial-vault-path> --project shared serve --client claude`
   Output: `Added stdio MCP server local-memory-bridge ... to user config`.
4. In a new empty working folder, accepted workspace trust, then ran
   `claude mcp list`.

## Observed results

- `claude mcp list` output:

  ```text
  Checking MCP server health…

  local-memory-bridge: <venv>/lmb --vault <trial-vault-path> --project shared serve --client claude - ✔ Connected
  ```

- `claude mcp get local-memory-bridge` reported `Status: ✔ Connected`,
  `Type: stdio`, with the exact registered command and arguments.

So the installed client successfully launched the server process and
completed its MCP health check against the trial vault. Before trust was
accepted for the folder, the same command reported `Not checked (folder not
trusted)`, which is a client-side trust gate, not a server failure.

## What failed / was not verified

The actual model-driven tool round trip could not be performed. Prompt:

> Use the memory_save tool to save a synthetic decision: "trial decision
> 4242: use SQLite for the demo cache layer." Then use memory_search for
> "demo cache layer" and report what was found.

Headless invocation output:

```text
Not logged in · Please run /login
```

The test environment has no Anthropic API key or OAuth session, so no model
turn — and therefore no `memory_save` or `memory_search` tool call — ever
ran. Whether Claude Code surfaces and invokes these tools in an interactive
session remains **unverified**. Per the acceptance criteria, this note must
not be read as successful integration.

Additional platform deviations, both material:

- OS was Linux, not Windows; `LMB_VAULT_KEY` was set explicitly instead of
  using DPAPI-wrapped keys.
- Registration used `claude mcp add` directly rather than the repository's
  `scripts.connect_clients` preview/apply flow, because that flow targets
  the Windows profile layout (`~/.codex/config.toml`, `~/.claude.json`,
  `~/.gemini/config/mcp_config.json`) and the README documents `claude mcp
  add` as the canonical Claude Code one-liner.

## Reload/restart

The server was registered while no Claude Code session was running, so the
health check picked it up on first invocation without any restart. Whether
an already-running interactive session picks up a newly registered server
without restart was not tested.

## Cleanup / no private data

After the attempt, the registration was removed (`claude mcp remove
local-memory-bridge -s user`), and the trial vault, virtual environment and
scratch working folder were deleted. No client configuration backups, API
keys, conversation histories or real user data were used or published. All
data involved was synthetic; all paths above are rewritten to
`<venv>`/`<trial-vault-path>` placeholders and contain no account names.

## Reproduction checklist for a Windows tester with credentials

1. Windows 10/11, Python 3.12+, `pip install local-memory-bridge` (0.1.2 or newer).
2. `lmb --vault <separate-trial-vault> --project shared init` (DPAPI default).
3. `claude mcp add --scope user local-memory-bridge -- lmb --vault <separate-trial-vault> --project shared serve --client claude`
4. Start `claude` in a new empty folder, accept trust, confirm
   `/mcp` shows `local-memory-bridge` connected.
5. Run the synthetic prompt above and record the observed tool names,
   inputs/outputs and whether a restart was needed.
6. Sanitize account names and paths before reporting.
