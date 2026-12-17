# OpenAI and Anthropic compatibility

The AGX Gateway exposes these text-only protocol endpoints. Its backend listener remains on loopback port 18080; an optional Tailscale Serve HTTPS frontend can make it reachable only inside the tailnet:

| Method | Path | Protocol |
|---|---|---|
| POST | `/v1/chat/completions` | OpenAI Chat Completions |
| POST | `/v1/responses` | OpenAI Responses |
| GET | `/v1/models` | OpenAI model catalog |
| POST | `/v1/messages` | Anthropic Messages |

The backend listener remains bound to `127.0.0.1:18080`. For remote access, the configured Tailscale Serve frontend is `https://win-bouqriftm1e.tail2cd213.ts.net:9443/v1` (tailnet only). It terminates HTTPS and proxies to the loopback listener; no public listener, Funnel, or LAN binding is enabled. Supply a model such as `gemini-2.5-pro`, or configure a default model in Gateway settings.

## Authentication and security

OpenAI SDKs use the standard HTTP Authorization header. Anthropic SDKs use their `x-api-key` header. Both are validated against the AGX Gateway key store; the existing `x-goog-api-key` header is also accepted. Query-string keys remain disabled by default. The HTTPS frontend hostname and port are explicitly allowlisted in Gateway configuration; the backend itself remains loopback-only. The Tailscale Serve endpoint is tailnet-only and should not be exposed with Funnel.

The same logged-in AGX/Ego Lite session and existing upstream engine handle these requests. No provider API credentials are needed.

## Supported scope

- Text messages and system instructions.
- OpenAI Chat Completions and Responses JSON shapes.
- Anthropic Messages JSON shape.
- Protocol-native SSE streaming for requests with `stream: true`; the gateway sends an immediate stream prelude, periodic keep-alive comments, and text deltas as upstream frames arrive.
- Protocol-shaped validation and authentication errors.

## Explicit limitations

- Images and document inputs are rejected.
- Client tools/function calling are rejected. They are not executed, and cannot bypass Action Card approval.
- Usage counts are estimates, not provider-billed token counts.
- Provider-specific sampling and output-token limit controls are not yet mapped to the AGX engine.

See `agx gateway status` for the local listener and key status. Keep the generated key private.
