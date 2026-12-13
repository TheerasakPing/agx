<div align="center">
  <img src="assets/logo.svg" width="84" height="84" alt="agx logo" />
  <br/>
  <strong>agx</strong> · <strong>2× Your Antigravity &amp; Gemini Quota</strong>
  <p>Bridge your independent Gemini Web Agent pool (<code>4 Carbon · Deep Think</code>) into Antigravity Subagents, Tailscale HTTPS MCP, Vertex AI SDK &amp; Terminal TUI.</p>
  <p>
    <a href="README.md"><strong>English</strong></a> ·
    <a href="docs/README.zh-CN.md">简体中文</a> ·
    <a href="docs/README.zh-TW.md">繁體中文</a> ·
    <a href="docs/README.ja.md">日本語</a> ·
    <a href="docs/README.ko.md">한국어</a> ·
    <a href="docs/README.es.md">Español</a> ·
    <a href="docs/README.fr.md">Français</a> ·
    <a href="docs/README.de.md">Deutsch</a>
  </p>
</div>

---

> [!TIP]
> **1-Click AI Setup** — Copy and paste this prompt into **Antigravity, Claude Code, Cursor, or Codex** to install, login, mount the MCP server, and set up Tailscale HTTPS automatically:

```text
Install and configure agx on my machine so I can 2x my Antigravity / Gemini quota. Pause only if macOS Keychain prompts for permission, if I need to paste a fallback browser cURL, or click a Tailscale link:

1. Run `./install.sh` in the agx repo and verify `agx --help`.
2. Run `agx login` — on macOS/Linux it automatically scans my local Chrome `.google.com` session and enables seamless auto-renewal on cookie rotation (falls back to clipboard "Copy as cURL" only if needed). Lock defaults via `agx use -m carbon -e max --feature-mode remy`.
3. Register `"agx": {"command": "agx", "args": ["mcp-serve"]}` into `~/.gemini/config/mcp_config.json` (merge safely without overwriting my existing MCP servers).
4. If I also need remote HTTPS MCP access via Tailscale: run `agx mcp-http start --daemon --idle-timeout 60`, run `agx mcp-http funnel on` (show me any Tailscale auth URL if prompted), mint a test token with `agx mcp-http token --ttl 30m`, and print the URL + `tailscale funnel off` teardown command.
```

---

<img src="assets/gemini.svg" width="16" height="16" align="absmiddle" /> **How It Doubles (2×) Your Quota**

Your Google account has **two separate quota pools**: your IDE/CLI quota (Antigravity / API) and your **Gemini Web Agent sandbox (`gemini.google.com/agent`)**. `agx` turns the Web Agent pool into a local & remote MCP server (`4 Carbon`, `effort=max`) so Antigravity can offload heavy architecture, deep research, and code audits to lightweight subagents without burning your primary quota.

<img src="assets/mcp.svg" width="16" height="16" align="absmiddle" /> **Use in Antigravity (MCP + Subagent in 2 Steps)**

1. **Mount MCP** in `~/.gemini/config/mcp_config.json`:

```json
{
  "mcpServers": {
    "agx": { "command": "agx", "args": ["mcp-serve"] }
  }
}
```

2. **Delegate via Subagent** — Paste into Antigravity chat (or save to `.agents/rules/agx-offload.md`):

```markdown
For deep architecture analysis, second-opinion code reviews, or long research tasks:
1. Define a subagent with `define_subagent(Name="carbon-web", EnableMCPTools=True, ...)`.
2. Invoke it with `invoke_subagent(TypeName="carbon-web", Model="flash", ...)` to dispatch the task asynchronously via `agx_task_start` and poll `agx_task_status` (if status is `needs_approval`, call `agx_task_reply` with the Allow option to trigger Antigravity native form approval; AGX accepts only the Host one-time response, never caller-supplied flags).
```

<img src="assets/tailscale.svg" width="16" height="16" align="absmiddle" /> **Public HTTPS MCP via Tailscale Funnel (4 Commands)**

```bash
./install.sh && agx login && agx use -m carbon -e max --feature-mode remy  # Auto-connects local Chrome + auto-renews!
agx mcp-http start --daemon --idle-timeout 60   # Local 127.0.0.1:18088 (no conflict with :8080 Caddy)
agx mcp-http funnel on                          # Mounts /<192-bit-secret> over HTTPS 443 h2
agx mcp-http token --ttl 30m                    # Issues 30m self-expiring Bearer token (off: tailscale funnel off)
```

> Remote Antigravity / Streamable HTTP config (enable `--allow-query-token` first):
> `{"mcpServers": {"agx-remote": {"url": "https://<device.tailnet.ts.net>/<secret>/mcp?token=<agt1_ttl_token>"}}}`

<img src="assets/vertex.svg" width="16" height="16" align="absmiddle" /> **Terminal TUI, CLI & Vertex AI SDK Gateway**

```bash
agx                                              # Full-screen TUI (trackpad history scroll + direct mouse drag-to-copy + pygments)
agx resume [keyword]                             # Search & resume 40-200 turns of web history (auto-heals expired Chrome session)
agx -r https://share.gemini.google/ExAmPlEShArE  # Continue from share short link / URL / c_xxx (add --classic for native scrollback)
agx chat "Audit @src/mcp_http.py"                # One-shot CLI (@file inlines local text; --output-format json)
agx gateway start --daemon                       # Local 127.0.0.1:18080 Vertex AI gateway for google-genai SDK
```

## Windows: Authenticate through Ego Lite

On Windows/WSL, AGX can use the Gemini session already signed in inside Ego Lite.
This avoids browser-cookie extraction and does not create a cookie.txt file:

~~~bash
agx login --browser ego-lite
agx status --verify
agx gateway start --host 127.0.0.1 --mode http --daemon
~~~

The provider keeps session credentials inside the browser and uses the HTTP
transport. Browser responses are buffered, so live token streaming and the
Cookie/SAPISID-based WebChannel transport are not available. See
[docs/EGO-LITE-BROWSER-PROVIDER.md](docs/EGO-LITE-BROWSER-PROVIDER.md).

For the Windows Antigravity MCP registration and the isolated WSL1 launcher,
see [docs/ANTIGRAVITY-INTEGRATION.md](docs/ANTIGRAVITY-INTEGRATION.md).

| TUI Key / Command | Function |
|---|---|
| `Trackpad / ↑↓` / `Option+↑↓` | Smooth history scroll via `DECSET 1007` (keeps left-click drag-to-copy intact) / Cycle input history |
| `Shift+Tab` / `Ctrl+O` / `Ctrl+Q` | Cycle effort (`auto..max`) / Toggle `∴ Thinking` tree (`expanded/compact/off`) / Instant quit |
| `Ctrl+P` / `/resume` / `/more [N]` | Answer `151`/`154` cards / Switch web chats / Load up to `200` earlier turns (`/top`, `/bottom`) |
| `/copy [code\|N]` / `/export` | Copy cleaned reply or N-th code block / Export `0600` Markdown |

**Zero-Trust Public Security**

| Protection | Guarantee |
|---|---|
| **192-bit Stealth Path** | Unmatched paths return zero-body `404` with scrubbed `Server` headers (invisible to CT scanners) |
| **HMAC Scoped TTL Tokens** | `agt1` tokens auto-expire, bind to `readonly` or client `CIDR`, support `revoke <jti>`, and ban master keys in URLs |
| **Fail2Ban & Origin Guard** | 5 failures ban IP for 15m; cross-origin browser `Origin` headers blocked (`403`) against CSRF / DNS rebinding |
| **No Arbitrary Shell & `0600`** | Zero local shell execution tools, no `@file` expansion in MCP, native Antigravity MCP form approval for `154` cards with one-time Host-bound grants, caller flags ignored, 60m idle auto-stop, and `0600` storage in `~/.config/agx/` |
