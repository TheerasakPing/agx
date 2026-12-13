import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mcp_server


class McpFeatureModeSecurityTests(unittest.TestCase):
    def test_explicit_janus_is_denied(self):
        with self.assertRaisesRegex(PermissionError, "Janus is disabled"):
            mcp_server._guard_mcp_feature_mode("janus", {"defaults": {"feature_mode": "remy"}})

    def test_saved_janus_default_is_denied_when_no_override(self):
        with patch.object(mcp_server.ga, "load_state", return_value={"defaults": {"feature_mode": "janus"}}):
            with self.assertRaisesRegex(PermissionError, "Janus is disabled"):
                mcp_server._guard_mcp_feature_mode(None)

    def test_explicit_safe_mode_overrides_saved_janus_default(self):
        state = {"defaults": {"feature_mode": "janus"}}
        self.assertEqual(mcp_server._guard_mcp_feature_mode("remy", state), "remy")
        self.assertEqual(mcp_server._guard_mcp_feature_mode("vesper", state), "vesper")

    def test_missing_mode_uses_safe_builtin_default(self):
        self.assertEqual(mcp_server._guard_mcp_feature_mode(None, {}), "remy")

    def test_unknown_mode_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported feature_mode"):
            mcp_server._guard_mcp_feature_mode("unknown", {})

    def test_clarification_question_becomes_needs_input(self):
        prompt = mcp_server._extract_clarification_prompt("Which format should I use, CSV or JSON?")
        self.assertIsNotNone(prompt)
        self.assertEqual(prompt["kind"], "clarification")
        self.assertEqual(
            mcp_server._derive_terminal_status(True, [prompt], False, prompt["question"]),
            "needs_input",
        )

    def test_empty_success_payload_is_not_reported_as_completed(self):
        self.assertEqual(mcp_server._derive_terminal_status(True, [], False, ""), "failed")

    def test_non_question_text_is_not_misclassified_as_needs_input(self):
        self.assertIsNone(mcp_server._extract_clarification_prompt("The task is complete."))
        self.assertEqual(mcp_server._derive_terminal_status(True, [], False, "The task is complete."), "completed")

    def test_approval_allow_is_blocked_even_if_caller_claims_confirmation(self):
        card = {"kind": "action_card", "options": [{"label": "Allow", "value": "allow"}]}
        with self.assertRaisesRegex(PermissionError, "one-time approval returned by the connected MCP Host UI"):
            mcp_server._validate_mcp_approval_reply(card, "allow")

    def test_approval_deny_is_allowed(self):
        card = {"kind": "action_card", "options": [{"label": "Deny", "value": "deny"}]}
        self.assertEqual(mcp_server._validate_mcp_approval_reply(card, "deny"), "deny")

    def test_thai_approval_deny_is_allowed(self):
        card = {"kind": "action_card", "options": [{"label": "ไม่อนุญาต", "value": "ไม่อนุญาต"}]}
        self.assertEqual(mcp_server._validate_mcp_approval_reply(card, "ไม่อนุญาต"), "ไม่อนุญาต")

    def test_approval_without_card_is_blocked(self):
        with self.assertRaisesRegex(PermissionError, "Approval card is missing"):
            mcp_server._validate_mcp_approval_reply(None, "allow")

    def test_approval_choice_must_match_card(self):
        card = {"kind": "action_card", "options": [{"label": "Deny", "value": "deny"}]}
        with self.assertRaisesRegex(ValueError, "does not match"):
            mcp_server._validate_mcp_approval_reply(card, "anything")

    def test_task_reply_cannot_approve_action_card_via_boolean_flag(self):
        task_id = "testapproval123"
        task = {
            "task_id": task_id,
            "status": "needs_approval",
            "pending_request": {"feature_mode": "remy", "timeout": 120},
            "interactive_prompts": [{
                "kind": "action_card",
                "options": [{"label": "Allow", "value": "allow"}, {"label": "Deny", "value": "deny"}],
            }],
            "rounds": [],
        }
        with tempfile.TemporaryDirectory(prefix="agx-mcp-approval-") as temp:
            with patch.object(mcp_server.ga, "BASE_DIR", Path(temp)):
                mcp_server._write_task_unlocked(task_id, task)
                with self.assertRaisesRegex(PermissionError, "one-time approval returned by the connected MCP Host UI"):
                    mcp_server._tool_task_reply({
                        "task_id": task_id,
                        "action_choice": "allow",
                        "user_confirmed": True,
                    })


if __name__ == "__main__":
    unittest.main(verbosity=2)
