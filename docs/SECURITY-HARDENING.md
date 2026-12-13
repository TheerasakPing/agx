# AGX Vertex Gateway Security Hardening

This evaluation patch hardens the local Vertex Gateway without changing the
upstream Google/Gemini request protocol or MCP server implementation.

## Default behavior

- CORS is disabled unless an exact browser Origin is explicitly allowlisted.
- Requests carrying an untrusted Origin are rejected with HTTP 403.
- Host validation requires an approved hostname and the exact bound port.
- Loopback hostnames are accepted for local clients; wildcard binds do not
  automatically trust arbitrary network hostnames.
- API keys in URL query strings are disabled by default.
- The x-goog-api-key header and Authorization: Bearer remain supported.
## Explicit opt-ins

Set these variables only when the deployment requires them:

- AGX_VERTEX_GATEWAY_ALLOWED_ORIGINS: comma-separated exact Origins, for
  example https://app.example.test. Do not use *.
- AGX_VERTEX_GATEWAY_ALLOWED_HOSTS: comma-separated exact hostnames for
  deliberate reverse-proxy or non-loopback access. Hostnames only; the request
  must still use the gateway's exact listening port.
- AGX_VERTEX_GATEWAY_ALLOW_QUERY_API_KEY=1: compatibility escape hatch for
  clients that cannot send an API-key header. This is discouraged because URL
  keys can leak into logs, histories, and intermediary telemetry.

The environment variables are process-local and are not written into the
user's existing gateway configuration.
## Verification

The isolated evaluation suite is run with Python 3.12 in the dedicated
AGX-Eval-Ubuntu WSL1 distribution. It uses an in-process loopback HTTP server
and synthetic credentials/state. The unit suite does not import browser cookies
or create Gemini tasks; a separate unauthenticated live Gemini Web probe is
recorded in the evaluation report.

Covered cases:

- Valid loopback Host and exact port accepted; incorrect ports rejected.
- Untrusted Host rejected even when no Origin is supplied.
- Untrusted browser Origin rejected.
- CORS preflight rejected without an explicit allowlist.
- Allowlisted Origin is reflected exactly; wildcard CORS is never emitted.
- API-key header authentication remains available.
- Query-string API keys fail by default and require explicit opt-in.
- Protected model catalog endpoint accepts header key and rejects query key.
- MCP stdio process integration: initialize, tools/list, auth-status and task-status.
- Vertex countTokens HTTP endpoint returns the expected Vertex response shape.
- generateContent and streamGenerateContent success paths verified with synthetic upstream frames.
- generateContent without a Google session is rejected with HTTP 401.

Run: PYTHONPATH=src python -m unittest discover -s tests -v.

## Scope and limitations

This is a security hardening patch in the isolated D: evaluation clone only.
It does not enable public exposure, Tailscale Funnel, remote browser access,
production integration, or real Google account testing. Keep the gateway bound
to loopback unless a separately reviewed deployment explicitly needs otherwise.


## Ego Lite browser-session boundary

The optional Ego Lite provider uses a user-authenticated Gemini-origin Page and
page.fetch() with browser-managed credentials. It does not inspect or decrypt
browser cookie databases, does not export cookies, and rejects non-Gemini request
origins and cross-origin redirects. Temporary bridge payloads are private files
under AGX_HOME and are removed after each request. The provider uses the HTTP
transport only; WebChannel/SAPISID signing is intentionally not emulated.

## MCP Agent-mode and interaction safeguards

Janus is disabled at the MCP boundary until AGX can mediate every built-in
Agent tool invocation. The guard resolves the effective mode from the request
and saved AGX defaults, rejects Janus before task creation, and repeats the
check before every continuation. A safe effective mode is pinned into each
task round so a saved default cannot silently re-enable Janus. The MCP tool
schemas expose only remy and vesper. This restriction is scoped to MCP; it
does not claim to sandbox or intercept Gemini's internal tools in other
clients or direct CLI use.

MCP task results classify a final assistant question as a clarification
request and expose it as an interactive prompt that can be answered with
agx_task_reply(prompt=...). An empty successful transport payload with no
interactive prompt is not reported as completed; it is classified as failed
rather than inventing a question or falsely claiming success. Native Gemini
151 questionnaires and 154 approval cards retain their structured handling.

Regression coverage includes explicit and saved-default Janus rejection,
safe-mode overrides, invalid modes, natural-language clarification handling,
empty-response handling, and ordinary completed responses. These unit tests
verify AGX's MCP boundary; they do not prove interception of Gemini's internal
Janus tools, which remains disabled pending a separately verified design.

### Trusted 154 approval via MCP Elicitation

For stdio clients that explicitly advertise MCP form elicitation using
protocol 2025-11-25 or 2025-06-18, AGX sends an \`elicitation/create\` request to the Host.
The prompt contains the action-card title, warning, command/details, and
footnote; common credential fields are redacted before display. The Host
returns an explicit accept/decline/cancel response.

Allow is accepted only when the Host returns \`action=accept\` with
\`decision=allow\`. AGX then creates an in-memory, one-use grant bound to the
task ID and SHA-256 fingerprint of the exact action card. The task-reply
handler consumes that grant before continuing. A caller-supplied
`user_confirmed=true` or injected grant token is ignored. Deny and decline
map to the card's actual Deny option. Cancel, disconnect, malformed response,
missing capability, or changed card fail closed without executing the action.

The feature is restricted to interactive stdio MCP. HTTP MCP remains fail
closed for Allow because this implementation does not yet have a server-
initiated elicitation response channel for that transport. Janus remains
disabled at the MCP boundary; native approval does not by itself intercept
Janus internal tool invocations.
