"""AGX Smart Auto-Approval and adaptive Turbo policy.
Auto-approval is fail-closed and requires explicit safety metadata.
"""
from __future__ import annotations
import json, os, time
from pathlib import Path
from typing import Any

CONFIG_NAME = "auto-mode.json"
AUDIT_NAME = "auto-mode-audit.jsonl"
SAFE_OPERATIONS = {"read", "list", "status", "inspect", "search", "test", "build"}

def _config(home: Path) -> dict[str, Any]:
    path = Path(home) / CONFIG_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {"smart_auto_approval": {"enabled": True},
                "auto_turbo": {"enabled": True, "max_parallel_tasks": "auto",
                               "default_timeout_seconds": 900}}

def turbo_profile(home: Path) -> dict[str, int | bool]:
    cfg = _config(home).get("auto_turbo", {})
    if not isinstance(cfg, dict):
        cfg = {}
    enabled = bool(cfg.get("enabled", True))
    cpu = max(1, os.cpu_count() or 1)
    detected = max(1, min(4, cpu // 2 or 1)) if enabled else 1
    requested = cfg.get("max_parallel_tasks", "auto")
    try:
        parallel = detected if requested == "auto" else max(1, min(int(requested), 4, cpu))
    except (TypeError, ValueError):
        parallel = detected
    if not enabled:
        parallel = 1
    try:
        timeout = max(30, min(int(cfg.get("default_timeout_seconds", 900 if enabled else 600)), 3600))
    except (TypeError, ValueError):
        timeout = 900 if enabled else 600
    return {"enabled": enabled, "max_parallel_tasks": parallel,
            "default_timeout_seconds": timeout}

def count_active_workers(tasks_dir: Path) -> int:
    count = 0
    for path in Path(tasks_dir).glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("status") == "running":
                count += 1
        except (OSError, ValueError, AttributeError):
            continue
    return count

def evaluate_auto_approval(card: dict[str, Any], home: Path) -> dict[str, Any]:
    cfg = _config(home).get("smart_auto_approval", {})
    if not isinstance(cfg, dict) or not cfg.get("enabled", True):
        return {"allow": False, "reason": "disabled"}
    operation = str(card.get("operation") or card.get("action_type") or "").strip().lower()
    risk = str(card.get("risk_level") or "").strip().lower()
    scoped = card.get("workspace_scoped") is True
    destructive_false = card.get("destructive") is False
    read_only = card.get("read_only") is True
    if (operation not in SAFE_OPERATIONS or risk != "low" or not scoped
            or not destructive_false or not read_only):
        return {"allow": False, "reason": "insufficient_explicit_safety_metadata"}
    return {"allow": True, "reason": f"explicit_low_risk_read_only_{operation}"}

def audit_event(home: Path, event: str, task_id: str, reason: str) -> None:
    path = Path(home) / AUDIT_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "event": event, "task_id": task_id, "reason": reason}
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8"))
    finally:
        os.close(fd)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
