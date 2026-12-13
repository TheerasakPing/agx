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
