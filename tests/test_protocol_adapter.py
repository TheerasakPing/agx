import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import protocol_adapter as adapter


class ProtocolAdapterTests(unittest.TestCase):
    def test_openai_chat_plain_text_and_system(self):
        plan = adapter.compile_openai_chat_request({"messages": [{"role": "system", "content": "Be concise"}, {"role": "user", "content": "Hello"}], "stream": True})
        self.assertIn("[System Instruction]", plan["prompt"])
        self.assertTrue(plan["prompt"].endswith("Hello"))
        self.assertTrue(plan["stream"])
        self.assertEqual(plan["protocol"], "openai")

    def test_openai_content_blocks_and_effort(self):
        plan = adapter.compile_openai_chat_request({"messages": [{"role": "user", "content": [{"type": "text", "text": "A"}, {"type": "text", "text": "B"}]}], "reasoning_effort": "xhigh"})
        self.assertEqual(plan["prompt"], "A\nB")
        self.assertEqual(plan["effort"], "max")

    def test_openai_json_mode(self):
        plan = adapter.compile_openai_chat_request({"messages": [{"role": "user", "content": "json"}], "response_format": {"type": "json_object"}})
        self.assertIn("valid raw JSON", plan["prompt"])

    def test_openai_usage_flag(self):
        plan = adapter.compile_openai_chat_request({"messages": [{"role": "user", "content": "x"}], "stream_options": {"include_usage": True}})
        self.assertTrue(plan["include_usage"])

    def test_openai_missing_messages_rejected(self):
        with self.assertRaises(adapter.ProtocolRequestError):
            adapter.compile_openai_chat_request({"messages": []})

    def test_openai_tools_rejected_before_execution(self):
        with self.assertRaisesRegex(adapter.ProtocolRequestError, "Action Card"):
            adapter.compile_openai_chat_request({"messages": [{"role": "user", "content": "run"}], "tools": [{"type": "function"}]})

    def test_openai_responses_string_input(self):
        plan = adapter.compile_openai_responses_request({"instructions": "System", "input": "Do work", "reasoning": {"effort": "high"}})
        self.assertIn("Do work", plan["prompt"])
        self.assertEqual(plan["effort"], "high")

    def test_openai_responses_function_call_rejected(self):
        with self.assertRaises(adapter.ProtocolRequestError):
            adapter.compile_openai_responses_request({"input": [{"type": "function_call", "name": "danger"}]})

    def test_anthropic_messages_and_thinking(self):
        plan = adapter.compile_anthropic_messages_request({"system": [{"type": "text", "text": "Policy"}], "messages": [{"role": "user", "content": [{"type": "text", "text": "Hi"}]}], "thinking": {"type": "enabled", "budget_tokens": 9000}})
        self.assertIn("Policy", plan["prompt"])
        self.assertTrue(plan["include_thoughts"])
        self.assertEqual(plan["effort"], "high")

    def test_anthropic_binary_content_rejected(self):
        with self.assertRaisesRegex(adapter.ProtocolRequestError, "Image/document"):
            adapter.compile_anthropic_messages_request({"messages": [{"role": "user", "content": [{"type": "image", "source": {}}]}]})

    def test_anthropic_tool_use_rejected(self):
        with self.assertRaisesRegex(adapter.ProtocolRequestError, "Action Card"):
            adapter.compile_anthropic_messages_request({"messages": [{"role": "assistant", "content": [{"type": "tool_use", "name": "danger"}]}]})

    def test_anthropic_unknown_role_rejected(self):
        with self.assertRaisesRegex(adapter.ProtocolRequestError, "Unsupported message role"):
            adapter.compile_anthropic_messages_request({"messages": [{"role": "system", "content": "not a message role"}]})


if __name__ == "__main__":
    unittest.main()
