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
  if (target.origin !== {json.dumps(ORIGIN)} || target.protocol !== "https:") {{
    throw new Error("Only HTTPS requests to gemini.google.com are allowed.");
  }}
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
  const response = await page.fetch(target.href, options);
  const finalUrl = new URL(response.url || target.href);
  if (finalUrl.origin !== {json.dumps(ORIGIN)}) {{
    throw new Error("Gemini session redirected outside the allowed origin; sign in again in Ego Lite.");
  }}
  const responseHeaders = response.headers && typeof response.headers.entries === "function"
    ? Object.fromEntries(response.headers.entries())
    : (response.headers || {{}});
  result = {{
    status: Number(response.status),
    statusText: String(response.statusText || ""),
    url: finalUrl.href,
    headers: responseHeaders,
    body: String(response.body ?? "")
  }};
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
) -> dict[str, Any]:
    """Run one allowlisted Gemini request in the logged-in Ego Lite Page."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "gemini.google.com":
        raise ValueError("Ego Browser Provider only supports https://gemini.google.com.")
    clean_headers: dict[str, str] = {}
    for line in headers or []:
        if ":" not in line:
            continue
        name, value = line.split(":", 1)
        if name.strip().lower() == "cookie":
            continue
        clean_headers[name.strip()] = value.strip()
    raw_body = body.encode("utf-8") if isinstance(body, str) else body
    req = {
        "url": url,
        "method": method.upper(),
        "headers": clean_headers,
        "bodyBase64": base64.b64encode(raw_body).decode("ascii") if raw_body is not None else "",
        "timeoutMs": max(1000, int(timeout) * 1000),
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
                runner_path = tmp_path / "runner.mjs"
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
                proc = subprocess.run(
                    [_find_executable(), "nodejs", "--session", "agx-browser-provider", "--timeout-ms", str(cli_timeout_ms), "-e", eval_script],
                    capture_output=True, text=True, timeout=int(timeout) + 30, check=False,
                )
                if not output_path.is_file():
                    detail = (proc.stderr or proc.stdout or "").strip()[:500]
                    raise RuntimeError(f"Ego Lite browser request failed: {detail or proc.returncode}")
                result = json.loads(output_path.read_text(encoding="utf-8"))
                if proc.returncode != 0 or not isinstance(result, dict) or result.get("error"):
                    detail = str(result.get("error") if isinstance(result, dict) else "Invalid bridge response")
                    raise RuntimeError(f"Ego Lite browser request failed: {detail[:500]}")
                if not isinstance(result.get("status"), int) or not isinstance(result.get("body"), str):
                    raise RuntimeError("Ego Lite returned an invalid HTTP response.")
                return result
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
