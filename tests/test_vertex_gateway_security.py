import http.client
import json
import os
import threading
import unittest
from unittest.mock import patch

import vertex_gateway as vg


class FakeRuntimeStore:
    def __init__(self, port=0):
        self.config = {
            "host": "127.0.0.1", "port": port, "project": "test-project",
            "location": "global", "api_version": "v1beta1",
            "keys": [{"key": "unit-test-key", "enabled": True}],
        }

    def get_config(self):
        return dict(self.config)

    def get_auth_and_state(self):
        return "", {"logged_in": False}


class GatewaySecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = vg.VertexThreadingHTTPServer(
            ("127.0.0.1", 0), FakeRuntimeStore(),
        )
        cls.port = cls.server.server_port
        cls.server.runtime_store.config["port"] = cls.port
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def request(self, method="GET", host=None, headers=None, path="/health", body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        request_headers = dict(headers or {})
        request_headers["Host"] = host or f"127.0.0.1:{self.port}"
        if body is not None:
            request_headers["Content-Type"] = "application/json"
            body = json.dumps(body)
        conn.request(method, path, body=body, headers=request_headers)
        response = conn.getresponse()
        body = response.read()
        result = response.status, dict(response.getheaders()), body
        conn.close()
        return result
    def test_loopback_host_is_accepted(self):
        status, headers, _ = self.request()
        self.assertEqual(status, 200)
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_untrusted_host_is_rejected_even_without_browser_origin(self):
        status, _, _ = self.request(host=f"attacker.example:{self.port}")
        self.assertEqual(status, 403)

    def test_untrusted_origin_is_rejected(self):
        status, headers, _ = self.request(headers={"Origin": "https://untrusted.example"})
        self.assertEqual(status, 403)
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_wrong_host_port_is_rejected(self):
        status, _, _ = self.request(host="127.0.0.1:1")
        self.assertEqual(status, 403)

    def test_explicit_tailscale_serve_host_and_port_are_accepted(self):
        self.server.runtime_store.config["allowed_hosts"] = ["win-bouqriftm1e.tail2cd213.ts.net"]
        self.server.runtime_store.config["allowed_host_ports"] = [9443]
        try:
            status, _, _ = self.request(host="win-bouqriftm1e.tail2cd213.ts.net:9443")
            self.assertEqual(status, 200)
        finally:
            self.server.runtime_store.config.pop("allowed_hosts", None)
            self.server.runtime_store.config.pop("allowed_host_ports", None)

    def test_tailscale_allowlisted_host_still_rejects_unapproved_port(self):
        self.server.runtime_store.config["allowed_hosts"] = ["win-bouqriftm1e.tail2cd213.ts.net"]
        self.server.runtime_store.config["allowed_host_ports"] = [9443]
        try:
            status, _, _ = self.request(host="win-bouqriftm1e.tail2cd213.ts.net:9444")
            self.assertEqual(status, 403)
        finally:
            self.server.runtime_store.config.pop("allowed_hosts", None)
            self.server.runtime_store.config.pop("allowed_host_ports", None)

    def test_allowlisted_origin_is_reflected_on_normal_responses(self):
        origin = "https://trusted.example"
        with patch.dict(os.environ, {"AGX_VERTEX_GATEWAY_ALLOWED_ORIGINS": origin}):
            status, headers, _ = self.request(headers={"Origin": origin})
            self.assertEqual(status, 200)
            self.assertEqual(headers.get("Access-Control-Allow-Origin"), origin)
            self.assertNotEqual(headers.get("Access-Control-Allow-Origin"), "*")

    def test_preflight_requires_explicit_origin_allowlist(self):
        status, headers, _ = self.request(
            method="OPTIONS", headers={"Origin": "https://untrusted.example"}
        )
        self.assertEqual(status, 403)
        self.assertNotIn("Access-Control-Allow-Origin", headers)
    def test_allowlisted_origin_is_reflected_not_wildcarded(self):
        origin = "https://trusted.example"
        with patch.dict(os.environ, {"AGX_VERTEX_GATEWAY_ALLOWED_ORIGINS": origin}):
            status, headers, _ = self.request(
                method="OPTIONS", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
            )
            self.assertEqual(status, 204)
            self.assertEqual(headers.get("Access-Control-Allow-Origin"), origin)
            self.assertNotEqual(headers.get("Access-Control-Allow-Origin"), "*")

    def test_anthropic_x_api_key_header_is_supported(self):
        class RequestStub:
            headers = {"x-api-key": "anthropic-test-key"}
        self.assertEqual(vg.VertexGatewayRequestHandler._extract_client_api_key(RequestStub(), {}), "anthropic-test-key")

    def test_query_api_key_is_disabled_by_default(self):
        class RequestStub:
            headers = {}
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                vg.VertexGatewayRequestHandler._extract_client_api_key(RequestStub(), {"key": ["secret"]}),
                "",
            )

    def test_header_api_key_remains_supported(self):
        class RequestStub:
            headers = {"x-goog-api-key": "header-secret"}
        self.assertEqual(
            vg.VertexGatewayRequestHandler._extract_client_api_key(RequestStub(), {}),
            "header-secret",
        )

    def test_query_api_key_requires_explicit_opt_in(self):
        class RequestStub:
            headers = {}
        with patch.dict(os.environ, {"AGX_VERTEX_GATEWAY_ALLOW_QUERY_API_KEY": "1"}):
            self.assertEqual(
                vg.VertexGatewayRequestHandler._extract_client_api_key(RequestStub(), {"key": ["query-secret"]}),
                "query-secret",
            )

    def test_protected_model_catalog_accepts_api_key_header(self):
        status, _, body = self.request(
            path="/v1beta1/publishers/google/models",
            headers={"x-goog-api-key": "unit-test-key"},
        )
        self.assertEqual(status, 200, body.decode(errors="replace"))

    def test_protected_model_catalog_rejects_query_api_key_by_default(self):
        status, _, _ = self.request(path="/v1beta1/publishers/google/models?key=unit-test-key")
        self.assertEqual(status, 401)


    def test_count_tokens_http_endpoint_returns_vertex_shape(self):
        status, _, body = self.request(
            method="POST",
            path="/v1beta1/models/gemini-2.5-pro:countTokens",
            headers={"x-goog-api-key": "unit-test-key"},
            body={"contents": [{"parts": [{"text": "hello world"}]}]},
        )
        self.assertEqual(status, 200, body.decode(errors="replace"))
        payload = json.loads(body)
        self.assertGreaterEqual(payload["totalTokens"], 1)
        self.assertEqual(payload["totalBillableCharacters"], len("hello world"))

    def test_generate_content_requires_authenticated_gemini_session(self):
        status, _, body = self.request(
            method="POST",
            path="/v1beta1/models/gemini-2.5-pro:generateContent",
            headers={"x-goog-api-key": "unit-test-key"},
            body={"contents": [{"parts": [{"text": "synthetic test prompt"}]}]},
        )
        self.assertEqual(status, 401, body.decode(errors="replace"))
        payload = json.loads(body)
        self.assertEqual(payload["error"]["status"], "UNAUTHENTICATED")

    def test_generate_content_success_with_synthetic_upstream(self):
        synthetic_result = {
            "ok": True,
            "summary": {
                "text": "synthetic upstream response",
                "thoughts": [],
                "phases": ["COMPLETED"],
                "responseId": "synthetic-response-1",
            },
        }
        with patch.object(
            self.server.runtime_store,
            "get_auth_and_state",
            return_value=("SID=synthetic-session", {"logged_in": True, "available_models": []}),
        ), patch.object(vg.ga, "stream_gemini_turn", return_value=synthetic_result) as upstream:
            status, _, body = self.request(
                method="POST",
                path="/v1beta1/models/gemini-2.5-pro:generateContent",
                headers={"x-goog-api-key": "unit-test-key"},
                body={"contents": [{"parts": [{"text": "synthetic prompt"}]}]},
            )
        self.assertEqual(status, 200, body.decode(errors="replace"))
        payload = json.loads(body)
        self.assertEqual(payload["candidates"][0]["content"]["parts"][-1]["text"], "synthetic upstream response")
        self.assertEqual(payload["responseId"], "synthetic-response-1")
        upstream.assert_called_once()

    def test_stream_generate_content_returns_vertex_stream_chunks(self):
        synthetic_result = {
            "ok": True,
            "summary": {
                "text": "synthetic streamed response",
                "thoughts": [],
                "phases": ["COMPLETED"],
                "responseId": "synthetic-stream-response",
            },
        }
        with patch.object(
            self.server.runtime_store,
            "get_auth_and_state",
            return_value=("SID=synthetic-session", {"logged_in": True, "available_models": []}),
        ), patch.object(vg.ga, "stream_gemini_turn", return_value=synthetic_result):
            status, headers, body = self.request(
                method="POST",
                path="/v1beta1/models/gemini-2.5-pro:streamGenerateContent",
                headers={"x-goog-api-key": "unit-test-key"},
                body={"contents": [{"parts": [{"text": "synthetic stream prompt"}]}]},
            )
        self.assertEqual(status, 200, body.decode(errors="replace"))
        self.assertIn("Transfer-Encoding", headers)
        chunks = json.loads(body)
        self.assertGreaterEqual(len(chunks), 1)
        self.assertEqual(chunks[-1]["candidates"][0]["content"]["parts"][-1]["text"], "synthetic streamed response")


    def test_openai_chat_completions_uses_authenticated_gateway_and_existing_engine(self):
        synthetic = {"ok": True, "summary": {"text": "synthetic OpenAI response", "thoughts": [], "phases": ["COMPLETED"], "responseId": "openai-test"}}
        with patch.object(self.server.runtime_store, "get_auth_and_state", return_value=("SID=test", {"logged_in": True, "available_models": []})), patch.object(vg.ga, "stream_gemini_turn", return_value=synthetic) as upstream:
            status, _, raw = self.request("POST", path="/v1/chat/completions", headers={"x-goog-api-key": "unit-test-key"}, body={"model": "gemini-2.5-pro", "messages": [{"role": "user", "content": "hello"}]})
        self.assertEqual(status, 200, raw.decode(errors="replace"))
        payload = json.loads(raw)
        self.assertEqual(payload["object"], "chat.completion")
        self.assertEqual(payload["choices"][0]["message"]["content"], "synthetic OpenAI response")
        upstream.assert_called_once()

    def test_openai_chat_stream_forwards_upstream_frame_deltas(self):
        synthetic = {"ok": True, "summary": {"text": "live delta response", "thoughts": [], "phases": ["COMPLETED"], "responseId": "live-stream-test"}}

        def upstream_stream(*args, **kwargs):
            callback = kwargs.get("on_frame")
            self.assertIsNotNone(callback)
            callback({"text": "live delta response", "thoughts": []}, {})
            return synthetic

        with patch.object(self.server.runtime_store, "get_auth_and_state", return_value=("SID=test", {"logged_in": True, "available_models": []})), patch.object(vg.ga, "stream_gemini_turn", side_effect=upstream_stream):
            status, headers, raw = self.request("POST", path="/v1/chat/completions", headers={"x-goog-api-key": "unit-test-key"}, body={"model": "gemini-2.5-pro", "messages": [{"role": "user", "content": "hello"}], "stream": True})
        self.assertEqual(status, 200, raw.decode(errors="replace"))
        self.assertIn("text/event-stream", headers.get("Content-Type", ""))
        self.assertIn(b'"content":"live delta response"', raw)
        self.assertIn(b"data: [DONE]", raw)

    def test_anthropic_messages_endpoint_returns_anthropic_shape(self):
        synthetic = {"ok": True, "summary": {"text": "synthetic Anthropic response", "thoughts": [], "phases": ["COMPLETED"], "responseId": "anthropic-test"}}
        with patch.object(self.server.runtime_store, "get_auth_and_state", return_value=("SID=test", {"logged_in": True, "available_models": []})), patch.object(vg.ga, "stream_gemini_turn", return_value=synthetic):
            status, _, raw = self.request("POST", path="/v1/messages", headers={"x-api-key": "unit-test-key"}, body={"model": "gemini-2.5-pro", "max_tokens": 100, "messages": [{"role": "user", "content": "hello"}]})
        self.assertEqual(status, 200, raw.decode(errors="replace"))
        payload = json.loads(raw)
        self.assertEqual(payload["type"], "message")
        self.assertEqual(payload["content"][0]["text"], "synthetic Anthropic response")

    def test_openai_responses_stream_uses_sse(self):
        synthetic = {"ok": True, "summary": {"text": "synthetic response stream", "thoughts": [], "phases": ["COMPLETED"], "responseId": "responses-test"}}
        with patch.object(self.server.runtime_store, "get_auth_and_state", return_value=("SID=test", {"logged_in": True, "available_models": []})), patch.object(vg.ga, "stream_gemini_turn", return_value=synthetic):
            status, headers, raw = self.request("POST", path="/v1/responses", headers={"x-goog-api-key": "unit-test-key"}, body={"model": "gemini-2.5-pro", "input": "hello", "stream": True})
        self.assertEqual(status, 200, raw.decode(errors="replace"))
        self.assertIn("text/event-stream", headers.get("Content-Type", ""))
        self.assertIn(b"response.completed", raw)
        self.assertIn(b"\n\n", raw)
        self.assertNotIn(b"\\n\\n", raw)

    def test_protocol_endpoint_still_requires_gateway_api_key(self):
        status, _, raw = self.request("POST", path="/v1/chat/completions", body={"model": "gemini-2.5-pro", "messages": [{"role": "user", "content": "hello"}]})
        self.assertEqual(status, 401, raw.decode(errors="replace"))


    def test_openai_tool_request_is_accepted_and_returns_openai_shape(self):
        synthetic = {
            "ok": True,
            "summary": {
                "text": "synthetic tool-enabled response",
                "thoughts": [],
                "phases": ["COMPLETED"],
                "responseId": "tool-test",
            },
        }
        with (
            patch.object(self.server.runtime_store, "get_auth_and_state", return_value=("SID=test", {"logged_in": True, "available_models": []})),
            patch.object(vg.ga, "stream_gemini_turn", return_value=synthetic),
        ):
            status, _, raw = self.request(
                "POST",
                path="/v1/chat/completions",
                headers={"x-goog-api-key": "unit-test-key"},
                body={
                    "model": "gemini-2.5-pro",
                    "messages": [{"role": "user", "content": "run"}],
                    "tools": [{"type": "function", "function": {
                        "name": "run",
                        "parameters": {"type": "object", "properties": {}},
                    }}],
                },
            )
        self.assertEqual(status, 200, raw.decode(errors="replace"))
        payload = json.loads(raw)
        self.assertEqual(payload["object"], "chat.completion")
        self.assertEqual(payload["choices"][0]["message"]["content"], "synthetic tool-enabled response")

    def test_openai_bearer_authorization_header_is_supported(self):
        class RequestStub:
            headers = {"Authorization": "Bearer openai-test-key"}
        self.assertEqual(vg.VertexGatewayRequestHandler._extract_client_api_key(RequestStub(), {}), "openai-test-key")

    def test_openai_models_endpoint_returns_openai_catalog_shape(self):
        with patch.object(self.server.runtime_store, "get_auth_and_state", return_value=("SID=test", {"logged_in": True, "available_models": []})):
            status, _, raw = self.request("GET", path="/v1/models", headers={"x-goog-api-key": "unit-test-key"})
        self.assertEqual(status, 200, raw.decode(errors="replace"))
        payload = json.loads(raw)
        self.assertEqual(payload["object"], "list")
        self.assertIsInstance(payload["data"], list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
