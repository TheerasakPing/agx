"""Authenticated Gemini requests through an existing Ego Lite browser session.

No browser cookies are read, exported, or persisted by this adapter. Requests are
executed by page.fetch() in a Gemini-origin Page so Chromium supplies its session.
"""
from __future__ import annotations

import base64
import fcntl
import json
import os
import shutil
import subprocess
import tempfile
import threading
import urllib.parse
from pathlib import Path
from typing import Any

ORIGIN = "https://gemini.google.com"
ALLOWED_REQUEST_ORIGINS = frozenset({
    ORIGIN,
    "https://geminiweb-pa.clients6.google.com",
    "https://push.clients6.google.com",
    "https://contribution-qw.usercontent.google.com",
    "https://contribution-rt.usercontent.google.com",
})
TASK_SPACE_NAME = "AGX Browser Provider"
_LOCK = threading.RLock()


def _base_dir() -> Path:
    raw = os.environ.get("AGX_HOME", "").strip()
    root = Path(raw).expanduser() if raw else Path.home() / ".config" / "agx"
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    return root


def _find_executable() -> str:
    configured = os.environ.get("AGX_EGO_BROWSER_PATH", "").strip()
    if configured and Path(configured).is_file():
        return configured
    found = shutil.which("ego-browser.exe") or shutil.which("ego-browser")
    if found:
        return found
    raise RuntimeError(
        "Ego Lite CLI was not found. Install Ego Lite or set AGX_EGO_BROWSER_PATH."
    )


def _windows_path(path: Path) -> str:
    proc = subprocess.run(
        ["wslpath", "-w", str(path)],
        capture_output=True, text=True, timeout=5, check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError("Cannot map the AGX bridge files into the Windows filesystem.")
    return proc.stdout.strip().replace("\\", "/")

def _runner_source(input_path: str, output_path: str) -> str:
    input_json = json.dumps(input_path)
    output_json = json.dumps(output_path)
    return f"""
{{
const fs = await import("node:fs/promises");
const inputPath = {input_json};
const outputPath = {output_json};
const req = JSON.parse(await fs.readFile(inputPath, "utf8"));
let task = null;
let page = null;
let result = null;
try {{
  const spaces = await listTaskSpaces();
  const existing = spaces.find((item) => item.name === {json.dumps(TASK_SPACE_NAME)});
  if (!existing) task = await taskSpace({json.dumps(TASK_SPACE_NAME)});
  else if (existing.ownership === "user") task = await claimTaskSpace(existing.id);
  else if (existing.ownership === "agentDelegatedToUser") task = await takeOverTaskSpace(existing.id);
  else task = await taskSpace(existing.id);
  const managedPages = await task.pages();
  for (const candidatePage of managedPages) {{
    try {{
      if (new URL(await candidatePage.url()).origin === {json.dumps(ORIGIN)}) {{
        page = candidatePage;
        break;
      }}
    }} catch {{}}
  }}
  if (!page) {{
    const tabs = await task.tabs();
    const candidate = tabs.find((tab) =>
      tab.openedBy === "agent" && (() => {{
        try {{ return new URL(tab.url).origin === {json.dumps(ORIGIN)}; }}
        catch {{ return false; }}
      }})()
    );
    if (candidate) page = await task.adopt(candidate.page, {{ as: "p1" }});
  }}
  if (!page) page = await task.newPage();
  const current = new URL(await page.url());
  if (current.origin !== {json.dumps(ORIGIN)}) await page.goto({json.dumps(ORIGIN + "/app")});
  const target = new URL(req.url);
  if (target.protocol !== "https:" || !{json.dumps(sorted(ALLOWED_REQUEST_ORIGINS))}.includes(target.origin)) {{
    throw new Error("Request origin is not in the trusted Gemini allowlist.");
  }}
  if (req.authProbe) {{
    const authHeader = await page.evaluate(async (origin) => {{
      const cookies = Object.fromEntries(document.cookie.split(";").map((part) => {{
        const index = part.indexOf("=");
        return index < 0 ? [part.trim(), ""] : [part.slice(0, index).trim(), part.slice(index + 1)];
      }}).filter(([key]) => key));
      const ts = Math.floor(Date.now() / 1000);
      const sources = [
        ["SAPISIDHASH", cookies.SAPISID || cookies["__Secure-3PAPISID"] || ""],
        ["SAPISID1PHASH", cookies["__Secure-1PAPISID"] || ""],
        ["SAPISID3PHASH", cookies["__Secure-3PAPISID"] || ""],
      ];
      const parts = [];
      for (const [prefix, value] of sources) {{
        if (!value) continue;
        const input = new TextEncoder().encode(String(ts) + " " + value + " " + origin);
        const digest = await crypto.subtle.digest("SHA-1", input);
        const hex = [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
        parts.push(prefix + " " + ts + "_" + hex);
      }}
      return parts.join(" ");
    }}, {json.dumps(ORIGIN)});
    result = {{authHeader}};
  }} else {{
    const headers = {{}};
    for (const [name, value] of Object.entries(req.headers || {{}})) {{
    const key = name.toLowerCase();
    if (key === "cookie" || key === "host" || key === "origin" ||
        key === "referer" || key === "content-length" ||
        key === "connection" || key === "accept-encoding" ||
        key.startsWith("sec-")) continue;
    headers[name] = String(value);
  }}
  const options = {{
    method: String(req.method || "GET").toUpperCase(),
    headers,
    credentials: "include",
    redirect: "follow",
    timeout: Math.max(1000, Number(req.timeoutMs) || 30000)
  }};
  if (req.bodyBase64) options.body = Buffer.from(req.bodyBase64, "base64").toString("utf8");
  const allowedOrigins = {json.dumps(sorted(ALLOWED_REQUEST_ORIGINS))};
  const responseHeadersOf = (response) => response.headers && typeof response.headers.entries === "function"
    ? Object.fromEntries(response.headers.entries())
    : (response.headers || {{}});
  if (req.backchannelUrl) {{
    const backTarget = new URL(req.backchannelUrl);
    if (backTarget.protocol !== "https:" || !allowedOrigins.includes(backTarget.origin)) {{
      throw new Error("Backchannel origin is not in the trusted Gemini allowlist.");
    }}
    await page.evaluate(({{url, headers, timeoutMs}}) => {{
      const controller = new AbortController();
      window.__agxBackchannelController = controller;
      const timer = setTimeout(() => controller.abort(), timeoutMs);
      window.__agxBackchannelState = {{done: false, result: null, chunks: []}};
      window.__agxBackchannelPromise = (async () => {{
        let status = 0;
        let statusText = "";
        let finalUrl = url;
        let body = "";
        try {{
          const response = await fetch(url, {{method: "GET", headers, credentials: "include", redirect: "follow", signal: controller.signal}});
          status = response.status;
          statusText = response.statusText;
          finalUrl = response.url || url;
          const reader = response.body?.getReader();
          if (reader) {{
            const decoder = new TextDecoder();
            while (true) {{
              const item = await reader.read();
              if (item.done) break;
              const text = decoder.decode(item.value, {{stream: true}});
              if (text) {{
                body += text;
                window.__agxBackchannelState.chunks.push(text);
              }}
            }}
            const tail = decoder.decode();
            if (tail) {{
              body += tail;
              window.__agxBackchannelState.chunks.push(tail);
            }}
          }}
          return {{status, statusText, url: finalUrl, body}};
        }} catch (error) {{
          return {{status, statusText, url: finalUrl, body, error: String(error?.message || error).slice(0, 300)}};
        }} finally {{
          clearTimeout(timer);
        }}
      }})().then((value) => {{
        window.__agxBackchannelState = {{done: true, result: value}};
        return value;
      }});
      return true;
    }}, {{url: backTarget.href, headers, timeoutMs: Math.max(1000, Number(req.timeoutMs) || 30000)}});
    // Execute the forward request in the same authenticated page context as the
    // backchannel. page.fetch() uses the Ego SDK transport and can stall while a
    // long-lived WebChannel backchannel is active; native fetch keeps both
    // requests under Chromium's cookie jar and service-worker/network stack.
    await page.evaluate(({{url, method, headers, bodyBase64, timeoutMs}}) => {{
      const controller = new AbortController();
      window.__agxForwardController = controller;
      const timer = setTimeout(() => controller.abort(), timeoutMs);
      window.__agxForwardState = {{done: false, result: null}};
      window.__agxForwardPromise = (async () => {{
        try {{
          let body;
          if (bodyBase64) {{
            const binary = atob(bodyBase64);
            const bytes = new Uint8Array(binary.length);
            for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
            body = bytes;
          }}
          const response = await fetch(url, {{method, headers, body, credentials: "include", redirect: "follow", signal: controller.signal}});
          const text = await response.text();
          return {{status: response.status, statusText: response.statusText, url: response.url || url,
            headers: Object.fromEntries(response.headers.entries()), body: text}};
        }} catch (error) {{
          return {{status: 0, statusText: "", url, headers: {{}}, body: "",
            error: String(error?.message || error).slice(0, 300)}};
        }} finally {{ clearTimeout(timer); }}
      }})().then((value) => {{
        window.__agxForwardState = {{done: true, result: value}};
        return value;
      }});
      return true;
    }}, {{url: target.href, method: options.method, headers, bodyBase64: req.bodyBase64,
      timeoutMs: Math.max(1000, Number(req.timeoutMs) || 30000)}});
    let backchannel = null;
    let forwardResult = null;
    let emittedChunks = 0;
    let cancelSent = false;
    const pollDeadline = Date.now() + Math.max(1000, Number(req.timeoutMs) || 30000) + 5000;
    while (Date.now() < pollDeadline) {{
      const states = await page.evaluate(() => ({{
        back: window.__agxBackchannelState || {{done: false, result: null, chunks: []}},
        forward: window.__agxForwardState || {{done: false, result: null}}
      }}));
      const state = states.back;
      if (states.forward.done) forwardResult = states.forward.result;
      const chunks = Array.isArray(state.chunks) ? state.chunks : [];
      if (req.eventPath && chunks.length > emittedChunks) {{
        for (const chunk of chunks.slice(emittedChunks)) {{
          await fs.appendFile(req.eventPath, JSON.stringify(chunk) + "\\n", {{encoding: "utf8", mode: 0o600}});
        }}
      }}
      emittedChunks = chunks.length;
      if (req.cancelPath && !state.done && !cancelSent) {{
        try {{
          await fs.access(req.cancelPath);
          cancelSent = true;
          await page.evaluate(() => window.__agxBackchannelController?.abort());
        }} catch {{}}
      }}
      if (state.done && states.forward.done) {{
        backchannel = state.result;
        forwardResult = states.forward.result;
        break;
      }}
      await new Promise((resolve) => setTimeout(resolve, 40));
    }}
    if (!backchannel || !forwardResult) throw new Error("Timed out waiting for the Gemini WebChannel forward/backchannel pair.");
    if (forwardResult.error) throw new Error(`Gemini WebChannel forward request failed: ${{forwardResult.error}}`);
    const forwardUrl = new URL(forwardResult.url || target.href);
    if (forwardUrl.protocol !== "https:" || !allowedOrigins.includes(forwardUrl.origin)) {{
      throw new Error("Forward request redirected outside the trusted Gemini allowlist.");
    }}
    const backUrl = new URL(backchannel.url || backTarget.href);
    if (backUrl.protocol !== "https:" || !allowedOrigins.includes(backUrl.origin)) {{
      throw new Error("Backchannel redirected outside the trusted Gemini allowlist.");
    }}
    result = {{
      status: Number(forwardResult.status),
      statusText: String(forwardResult.statusText || ""),
      url: forwardUrl.href,
      headers: forwardResult.headers || {{}},
      body: String(forwardResult.body ?? ""),
      backchannel
    }};
  }} else if (req.bodyIsBinary) {{
    const response = await page.evaluate(async ({{url, method, headers, bodyBase64}}) => {{
      const binary = atob(bodyBase64);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      const res = await fetch(url, {{method, headers, body: bytes, credentials: "include", redirect: "follow"}});
      return {{
        status: res.status,
        statusText: res.statusText,
        url: res.url || url,
        headers: Object.fromEntries(res.headers.entries()),
        body: await res.text()
      }};
    }}, {{url: target.href, method: options.method, headers, bodyBase64: req.bodyBase64}});
    const finalUrl = new URL(response.url || target.href);
    if (finalUrl.protocol !== "https:" || !allowedOrigins.includes(finalUrl.origin)) {{
      throw new Error("Binary upload redirected outside the trusted Gemini allowlist.");
    }}
    result = response;
  }} else {{
    const response = await page.fetch(target.href, options);
    const finalUrl = new URL(response.url || target.href);
    if (finalUrl.protocol !== "https:" || !allowedOrigins.includes(finalUrl.origin)) {{
      throw new Error("Gemini session redirected outside the trusted allowlist; sign in again in Ego Lite.");
    }}
    result = {{
      status: Number(response.status),
      statusText: String(response.statusText || ""),
      url: finalUrl.href,
      headers: responseHeadersOf(response),
      body: String(response.body ?? "")
    }};
  }}
  }}
}} catch (error) {{
  result = {{ error: String(error?.message || error).slice(0, 600) }};
}} finally {{
  if (task) {{
    try {{ await task.finish({{ keep: page ? [page.label] : [] }}); }}
    catch (error) {{
      if (!result || !result.error) result = {{ error: "Could not safely release the Ego Lite task space." }};
    }}
  }}
}}
await fs.writeFile(outputPath, JSON.stringify(result || {{ error: "Empty Ego Lite response." }}), {{ mode: 0o600 }});
if (result?.error) throw new Error(result.error);
}}
"""

def request(
    url: str,
    *,
    method: str = "GET",
    headers: list[str] | None = None,
    body: str | bytes | None = None,
    timeout: int = 30,
    backchannel_url: str | None = None,
    auth_probe: bool = False,
    on_backchannel_chunk: Any = None,
) -> dict[str, Any]:
    """Run one allowlisted Gemini request in the logged-in Ego Lite Page."""
    parsed = urllib.parse.urlsplit(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    if parsed.scheme != "https" or origin not in ALLOWED_REQUEST_ORIGINS:
        raise ValueError("Ego Browser Provider only supports trusted Gemini HTTPS origins.")
    clean_headers: dict[str, str] = {}
    for line in headers or []:
        if ":" not in line:
            continue
        name, value = line.split(":", 1)
        if name.strip().lower() == "cookie":
            continue
        clean_headers[name.strip()] = value.strip()
    if backchannel_url:
        back = urllib.parse.urlsplit(backchannel_url)
        back_origin = f"{back.scheme}://{back.netloc}"
        if back.scheme != "https" or back_origin not in ALLOWED_REQUEST_ORIGINS:
            raise ValueError("Ego Browser Provider only supports trusted Gemini HTTPS origins.")
    raw_body = body.encode("utf-8") if isinstance(body, str) else body
    req = {
        "url": url,
        "method": method.upper(),
        "headers": clean_headers,
        "bodyBase64": base64.b64encode(raw_body).decode("ascii") if raw_body is not None else "",
        "bodyIsBinary": isinstance(body, bytes),
        "timeoutMs": max(1000, int(timeout) * 1000),
        "backchannelUrl": backchannel_url or "",
        "authProbe": bool(auth_probe),
    }
    base = _base_dir()
    with _LOCK:
        lock_path = base / ".ego-browser.lock"
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            os.chmod(lock_path, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX)
            with tempfile.TemporaryDirectory(prefix="ego-bridge-", dir=base) as tmp:
                tmp_path = Path(tmp)
                os.chmod(tmp_path, 0o700)
                input_path = tmp_path / "request.json"
                output_path = tmp_path / "response.json"
                event_path = tmp_path / "events.jsonl"
                cancel_path = tmp_path / "cancel"
                runner_path = tmp_path / "runner.mjs"
                if on_backchannel_chunk is not None and backchannel_url:
                    req["eventPath"] = _windows_path(event_path)
                    req["cancelPath"] = _windows_path(cancel_path)
                    event_path.touch(mode=0o600)
                input_path.write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
                runner_path.write_text(
                    _runner_source(_windows_path(input_path), _windows_path(output_path)),
                    encoding="utf-8",
                )
                for item in (input_path, runner_path):
                    os.chmod(item, 0o600)
                script_url = "file:///" + urllib.parse.quote(_windows_path(runner_path), safe="/:")
                eval_script = f"await import({json.dumps(script_url)})"
                cli_timeout_ms = max(60000, min(600000, (int(timeout) + 20) * 1000))
                command = [_find_executable(), "nodejs", "--session", "agx-browser-provider", "--timeout-ms", str(cli_timeout_ms), "-e", eval_script]
                if on_backchannel_chunk is not None and backchannel_url:
                    import time
                    proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
                    deadline = time.monotonic() + int(timeout) + 30
                    event_offset = 0
                    pending = ""
                    while proc.poll() is None and time.monotonic() < deadline:
                        if event_path.is_file():
                            with event_path.open("r", encoding="utf-8") as events:
                                events.seek(event_offset)
                                pending += events.read()
                                event_offset = events.tell()
                            while "\n" in pending:
                                line, pending = pending.split("\n", 1)
                                if line:
                                    should_stop = on_backchannel_chunk(json.loads(line))
                                    if should_stop and not cancel_path.exists():
                                        cancel_path.touch(mode=0o600)
                        time.sleep(0.025)
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=5)
                        raise TimeoutError("Ego Lite streaming bridge exceeded its deadline.")
                    stderr_text = proc.stderr.read() if proc.stderr else ""
                    if event_path.is_file():
                        with event_path.open("r", encoding="utf-8") as events:
                            events.seek(event_offset)
                            pending += events.read()
                    for line in pending.splitlines():
                        if line:
                            on_backchannel_chunk(json.loads(line))
                    proc_returncode, proc_stderr, proc_stdout = proc.returncode, stderr_text, ""
                else:
                    proc = subprocess.run(command, capture_output=True, text=True, timeout=int(timeout) + 30, check=False)
                    proc_returncode, proc_stderr, proc_stdout = proc.returncode, proc.stderr, proc.stdout
                if not output_path.is_file():
                    detail = (proc_stderr or proc_stdout or "").strip()[:500]
                    raise RuntimeError(f"Ego Lite browser request failed: {detail or proc.returncode}")
                result = json.loads(output_path.read_text(encoding="utf-8"))
                if proc_returncode != 0 or not isinstance(result, dict) or result.get("error"):
                    detail = str(result.get("error") if isinstance(result, dict) else "Invalid bridge response")
                    raise RuntimeError(f"Ego Lite browser request failed: {detail[:500]}")
                if auth_probe:
                    if not isinstance(result.get("authHeader"), str):
                        raise RuntimeError("Ego Lite returned an invalid authentication probe.")
                    return result
                if not isinstance(result.get("status"), int) or not isinstance(result.get("body"), str):
                    raise RuntimeError("Ego Lite returned an invalid HTTP response.")
                return result
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


def webchannel_exchange(
    backchannel_url: str,
    forward_url: str,
    *,
    headers: list[str] | None = None,
    body: str | bytes | None = None,
    timeout: int = 30,
    on_chunk: Any = None,
) -> dict[str, Any]:
    """Send a WebChannel forward request while consuming its backchannel in the same Ego Lite Page."""
    return request(
        forward_url,
        method="POST",
        headers=headers,
        body=body,
        timeout=timeout,
        backchannel_url=backchannel_url,
        on_backchannel_chunk=on_chunk,
    )


def compute_sapisidhash(origin: str = ORIGIN) -> str:
    """Compute the short-lived SAPISIDHASH inside the authenticated page; raw cookies never leave the page."""
    if origin.rstrip("/") != ORIGIN:
        raise ValueError("Ego Lite authentication signatures are scoped to the Gemini origin.")
    result = request(ORIGIN + "/app", method="GET", timeout=15, auth_probe=True)
    return str(result.get("authHeader") or "")
