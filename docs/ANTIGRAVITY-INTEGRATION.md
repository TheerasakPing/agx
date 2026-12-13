# Antigravity MCP Integration (Windows + Ego Lite)

## Installed configuration

AGX is registered as an additional MCP server in:

`%USERPROFILE%\.gemini\antigravity\mcp_config.json`

The installer preserves existing MCP entries and adds only `mcpServers.agx`.
A timestamped `.agx-backup-*` copy is created before every managed edit.

## Launch contract

- Command: `wsl.exe`
- Distro: `AGX-Eval-Ubuntu` (isolated WSL1 runtime)
- Runtime: `/opt/agx-eval-runtime/venv/bin/python`
- Artifact: `D:\DWB-Studio\AGX-Evaluation\artifacts\agx-ego-browser-tested`
- Data: `D:\DWB-Studio\AGX-Evaluation\user-data` (mounted as `/mnt/d/.../user-data`)
- Browser bridge: `AGX_EGO_BROWSER_PATH` points to Ego Lite's Windows CLI via `/mnt/c/...`.
- Transport: MCP stdio; no HTTP listener or public network exposure is needed.

## Verification

The exact WSL command from the Antigravity config was spawned from Windows and
passed MCP `initialize`, `tools/list` (7 tools), and `agx_auth_status`.
The auth status reports a browser-managed signed-in session. Cookie export is
not used; WebChannel signing is unavailable by design, so AGX uses HTTP.

After configuration changes, restart/reload the AGX MCP server in Antigravity.
If it does not appear, inspect Antigravity MCP logs and verify the WSL distro
and Ego Lite are running. Do not replace or delete other MCP server entries.

## Vertex AI SDK

The local Vertex-compatible Gateway is bound to `127.0.0.1:18080`.
A live `google-genai` SDK streaming request using `vertexai=True`, the local
Gateway API key, and `gemini-4-hydrogen` returned `AGX_VERTEX_SDK_LIVE_OK`.
Keep the gateway on loopback; do not expose it with Funnel or a public proxy.

## Rollback

Stop the gateway with `agx gateway stop`. To remove the MCP registration,
restore the timestamped `mcp_config.json.agx-backup-*` backup or remove only
the `mcpServers.agx` property. Preserve all unrelated MCP entries.
