import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, "src")
import auto_mode
import interactive_support as isup


class ActionCardMetadataTests(unittest.TestCase):
    def _payload(self, metadata=None, detail_rows=None):
        payload = [None, "Run operation", "Confirm this action", None, None, None,
                   [["Allow", ["allow"], None, None, None, None, None, None, None, "Allowed"]],
                   None,
                   [["Deny", ["deny"], None, None, None, None, None, None, None, "Denied"]],
                   None, "", detail_rows or []]
        if metadata is not None:
            payload.append(metadata)
        return payload

    def test_explicit_upstream_metadata_is_preserved(self):
        card = isup._parse_card_154(self._payload({
            "operation": "read", "risk_level": "low", "read_only": True,
            "workspace_scoped": True, "destructive": False,
        }))
        self.assertEqual(card["operation"], "read")
        self.assertEqual(card["risk_level"], "low")
        self.assertIs(card["read_only"], True)
        self.assertIs(card["workspace_scoped"], True)
        self.assertIs(card["destructive"], False)

    def test_explicit_labelled_metadata_rows_are_preserved(self):
        card = isup._parse_card_154(self._payload(detail_rows=[
            ["", "Risk level", "low"], ["", "Read only", "true"],
            ["", "Workspace scoped", "true"], ["", "Destructive", "false"],
            ["", "Operation", "inspect"],
        ]))
        self.assertEqual(card["operation"], "inspect")
        self.assertEqual(card["risk_level"], "low")
        self.assertIs(card["read_only"], True)
        self.assertIs(card["workspace_scoped"], True)
        self.assertIs(card["destructive"], False)

    def test_parsed_explicit_metadata_is_eligible_for_smart_auto_approval(self):
        card = isup._parse_card_154(self._payload({
            "operation": "inspect", "risk_level": "low", "read_only": True,
            "workspace_scoped": True, "destructive": False,
        }))
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / "auto-mode.json"
            config.write_text(json.dumps({"smart_auto_approval": {"enabled": True}}), encoding="utf-8")
            decision = auto_mode.evaluate_auto_approval(card, Path(temp))
        self.assertTrue(decision["allow"], decision)

    def test_unlabelled_command_text_does_not_create_safety_metadata(self):
        card = isup._parse_card_154(self._payload(detail_rows=[
            ["", "Command", "echo hello"], ["", "Reason", "safe read"],
        ]))
        for key in ("operation", "risk_level", "read_only", "workspace_scoped", "destructive"):
            self.assertNotIn(key, card)


if __name__ == "__main__":
    unittest.main()
