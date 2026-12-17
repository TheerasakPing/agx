# Tailscale-only Gateway access

- Backend listener: `127.0.0.1:18080` (unchanged; not bound to LAN interfaces).
- Tailscale Serve frontend: `https://win-bouqriftm1e.tail2cd213.ts.net:9443`.
- Serve is configured as tailnet-only HTTPS. Do not enable Funnel.
- Only the exact MagicDNS hostname and frontend port `9443` are allowlisted by AGX Host validation.
- OpenAI-compatible base URL: `https://win-bouqriftm1e.tail2cd213.ts.net:9443/v1`.
- Authentication: `Authorization: Bearer <AGX Gateway key>`.
- A dedicated key named `tailscale-client` was created; the existing default key was retained.
- `GET /v1/models` was verified over the Tailscale HTTPS frontend: no key returns 401; the dedicated key returns 200.
- To retrieve the key on the AGX host, run `D:\\DWB-Studio\\AGX-Evaluation\\agx.cmd gateway key list --show-secrets` and copy only the `tailscale-client` entry.
- The backend remains loopback-only. Tailscale Serve provides the only remote path; no public listener or Funnel is configured.
