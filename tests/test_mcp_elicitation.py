import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import mcp_server


class McpApprovalElicitationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="agx-elicitation-test-")
        self.addCleanup(self.temp.cleanup)
        self.base_patch = patch.object(mcp_server.ga, "BASE_DIR", Path(self.temp.name))
        self.base_patch.start()
        self.addCleanup(self.base_patch.stop)
        self.task_id = "approvaltask123"
        self.card = {
            "kind": "action_card",
            "title": "Run a test command",
            "warning": "This will execute a command in the task environment.",
            "details": [{"label": "Command", "content": "echo SAFE_APPROVAL_TEST"}],
            "options": [
                {"label": "Allow", "value": "allow"},
                {"label": "Deny", "value": "deny"},
            ],
        }
        mcp_server._write_task_unlocked(self.task_id, {
            "task_id": self.task_id,
            "status": "needs_approval",
            "pending_request": {"feature_mode": "remy", "timeout": 120},
            "interactive_prompts": [self.card],
            "rounds": [],
        })

    def _call(self, *, decision="allow", action="accept", transport="stdio", capabilities=True, forged=False):
        response = {
            "jsonrpc": "2.0",
            "id": "agx-approval-fixed-id",
            "result": {"action": action, "content": {"decision": decision}},
        }
        stdin = io.StringIO(json.dumps(response) + "\n")
        stdout = io.StringIO()
        captured = {}

        def reply_handler(args):
            token = args.pop("_mcp_approval_grant", "")
            captured["choice"] = args.get("action_choice")
            captured["trusted"] = mcp_server._consume_approval_grant(self.task_id, self.card, token)
            return dict(captured)

        handlers = dict(mcp_server._TOOL_HANDLERS)
        handlers["agx_task_reply"] = reply_handler
        init_caps = {"elicitation": {"form": {}}} if capabilities else {}
        with (
            patch.object(mcp_server, "_TOOL_HANDLERS", handlers),
            patch.object(mcp_server.uuid, "uuid4", return_value=SimpleNamespace(hex="fixed-id")),
            patch("sys.stdin", stdin),
            patch("sys.stdout", stdout),
        ):
            initialized = mcp_server._handle_jsonrpc_message({
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": init_caps,
                    "clientInfo": {"name": "test-host", "version": "1"},
                },
            }, transport=transport)
            args = {
                "task_id": self.task_id,
                "action_choice": "allow",
                "user_confirmed": True,
            }
            if forged:
                args["_mcp_approval_grant"] = "attacker-controlled-token"
            result = mcp_server._handle_jsonrpc_message({
                "jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {"name": "agx_task_reply", "arguments": args},
            }, transport=transport)
        return initialized, result, stdout.getvalue(), captured

    def test_initialize_requires_supported_protocol_version_for_form_capability(self):
        with patch.object(mcp_server, "_CLIENT_ELICITATION_FORM", False):
            mcp_server._handle_jsonrpc_message({
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {"elicitation": {"form": {}}}},
            }, transport="stdio")
            self.assertFalse(mcp_server._CLIENT_ELICITATION_FORM)

    def test_antigravity_protocol_2025_11_25_supports_form_elicitation(self):
        with patch.object(mcp_server, "_CLIENT_ELICITATION_FORM", False):
            response = mcp_server._handle_jsonrpc_message({
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {"elicitation": {"form": {}}},
                },
            }, transport="stdio")
            self.assertEqual(response["result"]["protocolVersion"], "2025-11-25")
            self.assertTrue(mcp_server._CLIENT_ELICITATION_FORM)

    def test_real_stdio_loop_routes_host_elicitation_response(self):
        response = {
            "jsonrpc": "2.0",
            "id": "agx-approval-fixed-id",
            "result": {"action": "accept", "content": {"decision": "allow"}},
        }
        incoming = [
            {
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {"elicitation": {"form": {}}},
                    "clientInfo": {"name": "stdio-host-test", "version": "1"},
                },
            },
            {
                "jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {
                    "name": "agx_task_reply",
                    "arguments": {
                        "task_id": self.task_id,
                        "action_choice": "allow",
                        "user_confirmed": True,
                    },
                },
            },
            response,
        ]
        captured = {}

        def reply_handler(args):
            token = args.pop("_mcp_approval_grant", "")
            captured["trusted"] = mcp_server._consume_approval_grant(self.task_id, self.card, token)
            return captured

        handlers = dict(mcp_server._TOOL_HANDLERS)
        handlers["agx_task_reply"] = reply_handler
        stdin = io.StringIO("".join(json.dumps(item) + "\n" for item in incoming))
        stdout = io.StringIO()
        with (
            patch.object(mcp_server, "_TOOL_HANDLERS", handlers),
            patch.object(mcp_server.uuid, "uuid4", return_value=SimpleNamespace(hex="fixed-id")),
            patch("sys.stdin", stdin),
            patch("sys.stdout", stdout),
        ):
            self.assertEqual(mcp_server.serve_stdio(), 0)
        messages = [json.loads(line) for line in stdout.getvalue().splitlines()]
        self.assertEqual(messages[1]["method"], "elicitation/create")
        self.assertTrue(messages[2]["result"]["structuredContent"]["trusted"])

    def test_host_allow_elicitation_grants_one_time_task_bound_approval(self):
        _, result, wire, captured = self._call(forged=True)
        self.assertFalse(result["result"]["isError"])
        self.assertTrue(captured["trusted"])
        self.assertEqual(captured["choice"], "allow")
        request = json.loads(wire.splitlines()[0])
        self.assertEqual(request["method"], "elicitation/create")
        self.assertIn("echo SAFE_APPROVAL_TEST", request["params"]["message"])
        self.assertEqual(request["params"]["requestedSchema"]["properties"]["decision"]["enum"], ["allow", "deny"])
        host_status = json.loads((Path(self.temp.name) / "mcp_host_capabilities.json").read_text(encoding="utf-8"))
        self.assertTrue(host_status["form_elicitation"])
        self.assertEqual(host_status["client_name"], "test-host")

    def test_host_deny_maps_to_real_action_card_deny(self):
        _, result, wire, captured = self._call(decision="deny")
        self.assertFalse(result["result"]["isError"])
        self.assertFalse(captured["trusted"])
        self.assertEqual(captured["choice"], "deny")
        self.assertIn("elicitation/create", wire)

    def test_host_decline_maps_to_deny(self):
        _, result, _, captured = self._call(action="decline")
        self.assertFalse(result["result"]["isError"])
        self.assertEqual(captured["choice"], "deny")
    def test_host_cancel_keeps_action_blocked(self):
        _, result, _, captured = self._call(action="cancel")
        self.assertTrue(result["result"]["isError"])
        self.assertIn("cancelled", result["result"]["content"][0]["text"])
        self.assertEqual(captured, {})

    def test_missing_host_capability_fails_closed_without_prompt(self):
        _, result, wire, captured = self._call(capabilities=False)
        self.assertTrue(result["result"]["isError"])
        self.assertIn("did not advertise form elicitation", result["result"]["content"][0]["text"])
        self.assertEqual(wire, "")
        self.assertEqual(captured, {})

    def test_http_transport_cannot_use_stdio_approval_grant(self):
        _, result, wire, captured = self._call(transport="http")
        self.assertTrue(result["result"]["isError"])
        self.assertIn("only through an interactive stdio MCP Host", result["result"]["content"][0]["text"])
        self.assertEqual(wire, "")
        self.assertEqual(captured, {})

    def test_choice_classification_uses_visible_label_for_opaque_button_value(self):
        card = {"kind": "action_card", "options": [
            {"label": "Allow", "value": "ACTION_7f3a"},
            {"label": "Deny", "value": "ACTION_9b1c"},
        ]}
        self.assertEqual(mcp_server._approval_choice_kind(card, "ACTION_7f3a"), "allow")
        self.assertEqual(mcp_server._approval_choice_kind(card, "ACTION_9b1c"), "deny")

    def test_approval_message_redacts_common_secrets(self):
        card = dict(self.card, warning="password=supersecret api_key=abc123 Bearer tokenvalue")
        message = mcp_server._approval_message(self.task_id, card)
        self.assertNotIn("supersecret", message)
        self.assertNotIn("abc123", message)
        self.assertNotIn("tokenvalue", message)

    def test_host_cancel_notification_cancels_pending_approval(self):
        notification = {
            "jsonrpc": "2.0",
            "method": "notifications/cancelled",
            "params": {"requestId": "agx-approval-fixed-id"},
        }
        with (
            patch.object(mcp_server, "_CLIENT_ELICITATION_FORM", True),
            patch.object(mcp_server.uuid, "uuid4", return_value=SimpleNamespace(hex="fixed-id")),
            patch("sys.stdin", io.StringIO(json.dumps(notification) + "\n")),
            patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(mcp_server._request_client_approval(self.task_id, self.card), "cancel")

    def test_approval_grant_is_one_time_and_bound_to_exact_card(self):
        token = mcp_server._issue_approval_grant(self.task_id, self.card)
        self.assertTrue(mcp_server._consume_approval_grant(self.task_id, self.card, token))
        self.assertFalse(mcp_server._consume_approval_grant(self.task_id, self.card, token))
        token = mcp_server._issue_approval_grant(self.task_id, self.card)
        changed = dict(self.card, warning="Changed after approval")
        self.assertFalse(mcp_server._consume_approval_grant(self.task_id, changed, token))


if __name__ == "__main__":
    unittest.main(verbosity=2)
