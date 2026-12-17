# Upstream Integration Audit — 2026-12-14

## Baseline

- Local branch: `agx/ego-lite-mcp-integration` at `6178e159` before integration.
- Upstream baseline at initial audit: `55a4a36`; refreshed `origin/main` during Phase 3 to `24bfd40` (2026-12-14).
- Upstream-only commits: `06f124f`, `6c1ead5`, `5f71124`, `55a4a36`.
- Local-only commits: `b5c05c5`, `624e323`, `6178e15`.
- Initial working tree was clean. A local rollback branch `backup/pre-upstream-integration-20261214` was created.

## Critical compatibility/security findings

| Area | Upstream change | Integration decision |
|---|---|---|
| `mcp_server.py` | Removes Host elicitation and task/card-bound one-time grants; accepts caller `user_confirmed=true`; removes Janus fail-closed guard while adding relay tools. | Block wholesale import. Rebuild relay behind the existing approval middleware; keep Janus disabled. |
| `interactive_support.py` | Drops explicit Action Card safety metadata parsing; treats missing Ego Lite cookies as a Chrome-recovery condition. Adds useful sensitive-path protections. | Preserve our metadata parser and Ego Lite behavior; selectively port safe path protections and locale-aware questionnaire formatting. |
| `vertex_gateway.py` | Replaces Origin reflection with `Access-Control-Allow-Origin: *`; removes Host/Origin validation and unguarded OPTIONS handling; enables query-string API keys by default. | Block wholesale import. Port protocol handlers only after restoring strict loopback/Host/Origin checks and header-only auth defaults. |
| `agx_cli.py` | Removes Ego Browser request routing and cookie-less browser session handling; adds configurable browser/network/model defaults. | Block wholesale import. Port Config Center behind compatibility adapters that preserve Ego Lite and existing state. |

## First isolated feature imported

- Imported upstream telemetry from `06f124f` into `src/agx_cli.py`, `src/tui_app.py`, and the two telemetry persistence/view fields in `src/mcp_server.py`.
- Added `tests/test_telemetry.py` covering empty and multilingual text, monotonic estimates, latency tracking, and empty badges.
- Token counts and rates are estimates, not provider-billed token counts. Hidden-thought token estimates are heuristic and must not be presented as exact usage.
- Generated `bin/agx` rebuilt. `bin/agx.sh` intentionally left unchanged to avoid unrelated line-ending churn.

## Verification

- Baseline before telemetry: 59/59 unittest tests passed.
- After telemetry: 64/64 unittest tests passed.
- `py_compile` for `agx_cli.py`, `mcp_server.py`, and `tui_app.py`: passed.
- `./build.sh`: passed.
- Packaged `bin/agx --help`: passed.
- Packaged MCP initialize + `tools/list`: passed; 7 tools returned.
- `git diff --check`: passed.

## Config Center compatibility slice

- Added upstream `src/user_config.py` as an additive configuration manager and registered `agx config` (`show/get/set/unset/init/reset/path`).
- Config is stored separately as `config.json` under the existing `AGX_HOME`; it does not rewrite `session_state.json`, `cookie.txt`, Ego Lite state, or Auto Mode settings.
- Existing runtime defaults are intentionally not redirected to the new file yet. Runtime consumers will be wired one setting group at a time after compatibility tests; this keeps current commands and sessions unchanged.
- Added loopback-only validation for gateway/MCP HTTP bind hosts, rejected Janus in the Config Center, and redacted proxy credentials in normal CLI/JSON output.
- Added `tests/test_user_config.py` and `docs/CONFIG-CENTER-COMPATIBILITY.md`.
- Full suite after packaging: 69/69 passed. `py_compile`, `./build.sh`, packaged `agx config` smoke, packaged `agx status`, and `git diff --check` passed.
- Installed `bin/agx` into `artifacts/agx-ego-browser-tested` after backing up the previous 202133-byte artifact to `artifacts/backups/agx-ego-browser-tested-20261214-pre-config-center`; installed SHA-256 matched the build artifact.
- Wrapper smoke confirmed the existing Ego Lite session remains logged in. No live `user-data/config.json` was created.

## Phase 3 audit ? OpenAI / Anthropic model bridge

- Upstream `6c1ead5` adds OpenAI Chat Completions/Responses, Anthropic Messages, tool-call synthesis, `agx connect`, and `agx launch` through `model_bridge.py` and substantial `vertex_gateway.py` changes.
- The upstream gateway implementation also introduces wildcard CORS and query-string API-key support. Those changes conflict with our current strict Host/Origin validation and header-only API-key default; do not cherry-pick or replace the gateway handler wholesale.
- `model_bridge.py` mixes pure protocol conversion with filesystem-mutating client configuration (`connect`) and subprocess launch (`launch`). These concerns must be separated and tested before exposing commands.
- Refreshed upstream `origin/main` to `24bfd40`; it adds localization, SVG rendering, and Windows compatibility hardening beyond the earlier audit baseline. No wholesale merge was performed.
- Added `src/protocol_adapter.py` as a pure, side-effect-free compatibility slice for OpenAI Chat Completions, OpenAI Responses, and Anthropic Messages text requests. It returns the common AGX execution-plan shape without touching the gateway or persistent state.
- Deliberately reject image/document blocks and all tool declarations/calls/results in this first slice. This prevents a protocol client from bypassing Action Card approval; tool execution remains unavailable until the gateway can route it through the existing approval middleware.
- Added `tests/test_protocol_adapter.py` (11 cases) and included `protocol_adapter.py` in the deterministic package manifest.
- Adapter scope is text-only: no live HTTP endpoints are registered yet, and `agx connect` / `agx launch` remain excluded. Next step is to add endpoints behind existing Host/Origin/CORS/header-key checks and prove approval behavior before enabling tools.

## Phase 3 verification and release boundary

- Full WSL runtime suite: 81/81 unittest tests passed (including 12 protocol-adapter cases).
- `py_compile` for the affected runtime modules passed; `./build.sh` passed and rebuilt the deterministic `bin/agx` archive at 216,224 bytes.
- Packaged `bin/agx --help` smoke passed; archive listing confirms `protocol_adapter.py` is included.
- `git diff --check` and `git diff --cached --check` passed after normalizing new text files to LF.
- The Phase 2 artifact was installed and Antigravity/MCP restarted and verified earlier. This Phase 3 adapter is currently source-built and staged only; it has not been copied into the live artifact because no HTTP endpoints are connected yet.
- No upstream merge/rebase, commit, or push has been performed. The untracked `target/` directory was left untouched.
- Auto Turbo, Smart Auto-Approval, Ego Lite, and the hardened gateway/MCP boundaries remain preserved. Live Action Card auto-approval with a real upstream safety card is still not verified.


## Phase 3 Gateway endpoint integration

- Registered authenticated loopback endpoints for OpenAI Chat Completions (`POST /v1/chat/completions`), OpenAI Responses (`POST /v1/responses`), OpenAI model listing (`GET /v1/models`), and Anthropic Messages (`POST /v1/messages`).
- All routes pass through the existing strict Host/Origin validation and Gateway API-key verifier before reading provider request bodies or invoking the upstream engine. OpenAI authorization-header credentials, Anthropic `x-api-key`, and existing `x-goog-api-key` are accepted; query-string keys remain disabled by default.
- Requests use the existing logged-in AGX/Ego Lite state and `ga.stream_gemini_turn`; no provider credential or alternate upstream transport was introduced.
- Protocol-shaped error envelopes are returned for OpenAI/Anthropic clients. Anthropic `x-api-key` was added to explicit CORS allowed headers; no wildcard CORS was added.
- Text-only scope. Image/document blocks and all tool/function calls are rejected. This is deliberate until Action Card approval can mediate provider tool execution.
- `stream: true` currently emits correctly framed SSE protocol events after the upstream turn completes (buffered response, not token-by-token live streaming). Usage counts remain estimates and provider sampling/output-limit controls are not mapped.
- Added live HTTP integration tests with synthetic upstream results for OpenAI Chat, OpenAI Responses SSE, Anthropic Messages, model catalog, auth/error shape, and key-header handling.
