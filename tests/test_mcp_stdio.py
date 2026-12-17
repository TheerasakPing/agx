import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = ROOT / "bin" / "agx"


class McpStdioIntegrationTests(unittest.TestCase):
    def test_initialize_tools_list_and_readonly_calls_over_real_stdio(self):
        with tempfile.TemporaryDirectory(prefix="agx-mcp-test-") as temp:
            env = os.environ.copy()
            env["AGX_HOME"] = str(Path(temp) / "agx-home")
            env["XDG_CONFIG_HOME"] = str(Path(temp) / "xdg")
            env.pop("GEMINI_COOKIE", None)
            messages = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                    "protocolVersion": "2024-11-05", "capabilities": {},
                    "clientInfo": {"name": "agx-integration-test", "version": "1"},
                }},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
                    "name": "agx_auth_status", "arguments": {},
                }},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {
                    "name": "agx_task_status", "arguments": {},
                }},
            ]
            wire = "".join(json.dumps(m, separators=(",", ":")) + "\n" for m in messages)
            proc = subprocess.run(
                [str(ENTRYPOINT), "mcp-serve"], input=wire, text=True,
                capture_output=True, cwd=ROOT, env=env, timeout=20,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            responses = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
            by_id = {item.get("id"): item for item in responses}
            self.assertEqual(set(by_id), {1, 2, 3, 4})
            self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "agx-mcp")
            tools = by_id[2]["result"]["tools"]
            tool_names = {tool["name"] for tool in tools}
            self.assertGreaterEqual(len(tool_names), 7)
            self.assertIn("agx_task_start", tool_names)
            self.assertTrue(by_id[3]["result"]["structuredContent"]["logged_in"] is False)
            self.assertEqual(by_id[4]["result"]["structuredContent"]["count"], 0)
            self.assertEqual(proc.stderr.strip(), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
