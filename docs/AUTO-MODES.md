# AGX Smart Auto-Approval and Auto Turbo

## Smart Auto-Approval

The policy is enabled but intentionally fail-closed. A 154 action card is auto-approved only when the card itself supplies every required structured field:

- `operation` or `action_type` is one of read, list, status, inspect, search, test, or build.
- `risk_level` is exactly `low`.
- `read_only` and `workspace_scoped` are exactly `true`.
- `destructive` is not `true`.

Natural-language titles, command strings, or caller-provided booleans are never used to infer safety. Incomplete/unknown cards continue through the native Antigravity Host approval flow. Successful auto-approvals receive the same one-time task/card-bound grant and are written to `auto-mode-audit.jsonl` with restrictive permissions.

## Auto Turbo

Auto Turbo detects CPU count and sets a bounded parallel task ceiling (minimum 1, maximum 4; automatic mode uses at most half the logical CPUs). It rejects new task starts when the active-worker ceiling is reached rather than spawning unbounded workers. Default task timeout is 900 seconds and remains clamped to 30–3600 seconds. Explicit caller timeout values remain honored within that clamp.

## Configuration

`AGX_HOME/auto-mode.json` controls both features. Defaults enable both controllers. Set `smart_auto_approval.enabled=false` or `auto_turbo.enabled=false` to disable either controller. `auto_turbo.max_parallel_tasks` accepts `auto` or an integer; values are clamped to the CPU count and hard ceiling of four.

## Limitations

This is bounded autonomous task orchestration, not unrestricted OS automation. It does not enable Janus, arbitrary shell access, credential access, destructive operations, or silent approval of unclassified cards. The current scheduler rejects at capacity; it does not persist a waiting queue. Auto-approval requires upstream action-card metadata that explicitly satisfies the policy; cards without those fields still require a human Host decision.

## Metadata handoff fix (2026-12-13)

The 154-card parser now preserves explicit safety fields supplied in upstream payload extensions and explicitly labelled detail rows (`operation`, `action_type`, `risk_level`, `read_only`, `workspace_scoped`, `destructive`). It deliberately does not infer these fields from free-form titles, warnings, or command text. Missing or malformed fields remain ineligible for Smart Auto-Approval and continue to the native Host approval path. Each fallback is now recorded as `approval_fallback` in `auto-mode-audit.jsonl` with the policy rejection reason.

Validation: parser metadata propagation tests cover structured metadata, labelled metadata rows, and fail-closed handling of ordinary command prose. Full suite: 59/59 passed. Packaged MCP smoke: initialize, tools/list (7 tools), and authenticated status passed. A live 154 approval card was not present in the current task store, so real-card auto-approval behavior remains to be confirmed on the next matching task.
