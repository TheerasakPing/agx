# Config Center Compatibility

The Config Center is introduced as an additive CLI surface (`agx config`). Existing commands, `session_state.json`, `cookie.txt`, Ego Lite provider state, and Auto Mode configuration remain authoritative for their current behavior.

## Commands

- `agx config show` ? display effective defaults and overrides.
- `agx config show --json` ? machine-readable configuration (proxy credentials redacted by default).
- `agx config get <section.key>` ? read one setting.
- `agx config set <section.key> <value>` ? persist one override.
- `agx config unset <section.key>` ? remove one override.
- `agx config path` ? show the configuration path.

The file is stored as `config.json` under the existing AGX home directory and is written atomically with restrictive permissions. It does not migrate or overwrite legacy state. `AGX_*` environment overrides take precedence over file values.

## Safety and rollout

Gateway and MCP HTTP bind hosts are restricted to loopback. Janus cannot be selected through this configuration surface and remains disabled at the MCP boundary. Proxy credentials are redacted in normal output; `--show-secrets` is an explicit opt-in.

This first compatibility slice adds configuration management only. Runtime consumers will be connected one setting group at a time in later integration phases, with regression tests before activation. Existing CLI behavior therefore remains unchanged unless a future phase explicitly wires a setting into a runtime path.
