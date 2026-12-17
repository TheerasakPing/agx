import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import agx_cli as agx
import ego_browser


class EgoBrowserBridgeTests(unittest.TestCase):
    def test_rejects_non_gemini_origin_before_launch(self):
        with patch("ego_browser._find_executable") as find:
            with self.assertRaises(ValueError):
                ego_browser.request("https://attacker.example/session")
            find.assert_not_called()

    def test_allows_only_trusted_gemini_pa_origin(self):
        self.assertIn("https://geminiweb-pa.clients6.google.com", ego_browser.ALLOWED_REQUEST_ORIGINS)
        self.assertIn("https://push.clients6.google.com", ego_browser.ALLOWED_REQUEST_ORIGINS)
        self.assertIn("https://contribution-qw.usercontent.google.com", ego_browser.ALLOWED_REQUEST_ORIGINS)
        self.assertIn("https://contribution-rt.usercontent.google.com", ego_browser.ALLOWED_REQUEST_ORIGINS)
        with patch("ego_browser._find_executable") as find:
            with self.assertRaises(ValueError):
                ego_browser.request("https://evil-geminiweb-pa.clients6.google.com/execute")
            find.assert_not_called()

    def test_request_payload_never_contains_cookie_header(self):
        with tempfile.TemporaryDirectory(prefix="agx-ego-unit-") as temp:
            def fake_run(args, **kwargs):
                self.assertEqual(args[0], "ego-browser.exe")
                eval_script = args[-1]
                script_url = re.search(r'await import\((".*")\)', eval_script).group(1)
                runner_path = Path(json.loads(script_url.replace("file:///", "", 1)))
                source = runner_path.read_text(encoding="utf-8")
                input_path = json.loads(re.search(r'const inputPath = (".*");', source).group(1))
                output_path = json.loads(re.search(r'const outputPath = (".*");', source).group(1))
                payload = json.loads(Path(input_path).read_text(encoding="utf-8"))
                self.assertNotIn("Cookie", payload["headers"])
                self.assertNotIn("cookie", {key.lower() for key in payload["headers"]})
                self.assertEqual(payload["headers"]["Accept"], "text/plain")

                Path(output_path).write_text(json.dumps({
                    "status": 200, "statusText": "OK",
                    "url": payload["url"], "headers": {"content-type": "text/plain"},
                    "body": "browser-session-ok",
                }), encoding="utf-8")
                return subprocess.CompletedProcess(args, 0, "", "")

            with patch.dict(os.environ, {"AGX_HOME": temp}):
                with patch("ego_browser._find_executable", return_value="ego-browser.exe"):
                    with patch("ego_browser._windows_path", side_effect=lambda value: str(value)):
                        with patch("ego_browser.subprocess.run", side_effect=fake_run):
                            result = ego_browser.request(
                                "https://gemini.google.com/app",
                                headers=["Cookie: must-not-leak", "Accept: text/plain"],
                            )
            self.assertEqual(result["status"], 200)
            self.assertEqual(result["body"], "browser-session-ok")

    def test_runner_uses_browser_credentials_and_restricts_origin(self):
        source = ego_browser._runner_source("D:/tmp/request.json", "D:/tmp/response.json")
        self.assertIn('credentials: "include"', source)
        self.assertIn('key === "cookie"', source)
        self.assertIn('"https://geminiweb-pa.clients6.google.com"', source)
        self.assertIn("trusted Gemini allowlist", source)
        self.assertIn("req.authProbe", source)
        self.assertIn("crypto.subtle.digest", source)
        self.assertIn("req.backchannelUrl", source)
        self.assertIn("window.__agxBackchannelState", source)
        self.assertIn("window.__agxBackchannelState.chunks.push(text)", source)
        self.assertIn("req.eventPath", source)
        self.assertIn("req.cancelPath", source)
        self.assertIn("__agxBackchannelController?.abort()", source)
        self.assertIn("req.bodyIsBinary", source)
        self.assertIn("new Uint8Array(binary.length)", source)
        self.assertIn("credentials: \"include\"", source)

    def test_sapisidhash_is_computed_in_page_and_only_signature_returns(self):
        expected = "SAPISIDHASH 123456_deadbeef"
        with patch("ego_browser.request", return_value={"authHeader": expected}) as request:
            result = ego_browser.compute_sapisidhash()
        self.assertEqual(result, expected)
        request.assert_called_once_with(
            "https://gemini.google.com/app",
            method="GET",
            timeout=15,
            auth_probe=True,
        )

    def test_webchannel_exchange_uses_one_browser_task_for_both_directions(self):
        expected = {"status": 200, "body": "ok", "backchannel": {"status": 200, "body": "frame"}}
        with patch("ego_browser.request", return_value=expected) as request:
            result = ego_browser.webchannel_exchange(
                "https://geminiweb-pa.clients6.google.com/v1/executeGraphqlStream?RID=rpc",
                "https://geminiweb-pa.clients6.google.com/v1/executeGraphqlStream?RID=1",
                headers=["Content-Type: application/x-www-form-urlencoded"],
                body="count=1",
                timeout=20,
            )
        self.assertEqual(result, expected)
        request.assert_called_once()

    def test_attachment_upload_uses_ego_session_without_exported_cookie(self):
        media = {"data": b"\\x89PNG\\r\\n\\x1a\\n", "mime_type": "image/png", "filename": "smoke.png"}
        with patch.dict(os.environ, {"AGX_AUTH_PROVIDER": "ego-browser"}):
            with patch.object(agx, "upload_scotty_blob", return_value="synthetic-blob") as upload:
                result = agx.upload_media_attachments([media], {"email": "test@example.invalid"}, "")
        self.assertEqual(result[0]["blob"]["blobId"], "synthetic-blob")
        upload.assert_called_once()
        self.assertEqual(upload.call_args.args[3], "")

    def test_run_curl_request_uses_ego_browser_transport(self):
        expected = {
            "status": 200, "statusText": "OK",
            "url": "https://gemini.google.com/app",
            "headers": {"content-type": "text/html"}, "body": "ok",
        }
        with patch.dict(os.environ, {"AGX_AUTH_PROVIDER": "ego-browser"}):
            with patch("ego_browser.request", return_value=expected) as request:
                status, url, body = agx.run_curl_request(
                    "https://gemini.google.com/app",
                    headers=["Cookie: ignored", "Accept: text/html"],
                    with_meta=True,
                )
        self.assertEqual(status, "200")
        self.assertEqual(url, expected["url"])
        self.assertEqual(body, "ok")
        request.assert_called_once()

    def test_load_cookie_does_not_read_cookie_file_in_browser_mode(self):
        with tempfile.TemporaryDirectory(prefix="agx-cookie-") as temp:
            cookie_file = Path(temp) / "cookie.txt"
            cookie_file.write_text("sensitive=should-not-be-read", encoding="utf-8")
            with patch.dict(os.environ, {"AGX_AUTH_PROVIDER": "ego-browser"}):
                with patch.object(agx, "COOKIE_FILE", cookie_file):
                    self.assertEqual(agx.load_cookie(), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
