# Ego Lite Browser Provider

## Purpose

AGX can use an authenticated Gemini session already held by Ego Lite. The provider
uses Ego Lite's `page.fetch()` API from a Gemini-origin browser page. It does
not read Chromium cookie databases, decrypt browser storage, export cookies, or
write a `cookie.txt` file.

## Requirements

- Ego Lite is installed and running on Windows.
- The user has signed in to `gemini.google.com` inside Ego Lite.
- AGX is running in the supported WSL1 evaluation environment with Windows
  executable interop enabled.
- The AGX user-data directory is on a Windows-mounted drive accessible to both
  WSL and Ego Lite.

## Connect

Run from the AGX WSL environment:

```bash
agx login --browser ego-lite
agx status --verify
```

The login command performs read-only synchronization: Gemini page configuration,
GraphQL XSRF, available models, and account feature flags. It saves the provider
selection in `session_state.json` and `session.env`. It does not submit a prompt.

## Use with the Vertex Gateway

Start the gateway on loopback and select HTTP transport:

```bash
agx gateway start --host 127.0.0.1 --port 18080 --mode http
agx gateway status
```

The gateway automatically selects HTTP when the saved authentication provider is
`ego-browser`. `/health`, `/v1beta/models`, and `:countTokens` can be tested without generating content.

## Runtime behavior

- Requests are restricted to HTTPS `gemini.google.com`.
- Chromium supplies session credentials through `credentials: include`.
- Cookie, Host, Origin, Referer, connection, and browser-controlled `sec-*`
  headers are not forwarded from AGX.
- Request/response bridge files are temporary, mode `0600`, in a mode `0700`
  directory under `AGX_HOME`; they are removed after each call.
- Calls are serialized so separate AGX requests do not race to claim the same
  Ego Lite Task Space.
- The provider reuses only an AGX-managed Gemini page in the Task Space named
  `AGX Browser Provider`. It does not adopt unknown/user-created tabs.
- Browser-based HTTP responses are buffered before AGX parses them. Live token
  streaming and the Cookie/SAPISID-based WebChannel transport are not available
  in this provider; AGX selects the HTTP route instead.

## Reconnect and troubleshooting

If the Google session expires:

1. Open Ego Lite and sign in to Gemini again.
2. Run `agx login --browser ego-lite`.
3. Confirm `agx status --verify` reports an authenticated session and live models.

If the bridge reports that Ego Lite CLI cannot be found, set
`AGX_EGO_BROWSER_PATH` to the Windows `ego-browser.exe` executable path in the
AGX environment. Do not export cookies as a workaround.

## Verification boundary

The evaluation has verified browser-backed page synchronization, XSRF retrieval,
live model catalog retrieval, Gateway health/model-list/countTokens routes, and
provider unit tests. A real `generateContent` prompt has not yet been submitted;
generation remains a separate approval-gated test because it consumes account
quota and may create content in the user's Gemini account.


## Live verification update (2026-12-13)

The isolated Windows/WSL1 evaluation has now completed a real account-backed
one-shot Gemini request through the Ego Lite provider (HTTP 200) and a real
CLI streaming-event request (HTTP 200, `text_delta` events plus final response).
The selected `authuser=0` Google Account was locally compared with the user's
supplied target address; the address is intentionally not copied into logs.
The provider remains HTTP/page-fetch based; this does not imply native
Gemini WebChannel/SAPISID streaming support. See the evaluation report for
request timings and regression results.
