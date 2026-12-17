import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import user_config


class UserConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"AGX_HOME": self.tmp.name}, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_defaults_and_env_override(self):
        self.assertEqual(user_config.load_effective_config()["defaults"]["model"], "auto-best")
        with patch.dict(os.environ, {"AGX_DEFAULT_MODEL": "carbon"}):
            self.assertEqual(user_config.load_effective_config()["defaults"]["model"], "carbon")

    def test_set_unset_does_not_touch_legacy_state(self):
        state = Path(self.tmp.name) / "session_state.json"
        state.write_text('{"defaults":{"model":"legacy"}}', encoding="utf-8")
        user_config.set_config_value("defaults.model", "carbon")
        self.assertEqual(json.loads(state.read_text(encoding="utf-8"))["defaults"]["model"], "legacy")
        user_config.unset_config_value("defaults.model")
        self.assertEqual(json.loads(state.read_text(encoding="utf-8"))["defaults"]["model"], "legacy")

    def test_loopback_and_janus_guards(self):
        with self.assertRaises(ValueError):
            user_config.set_config_value("gateway.host", "0.0.0.0")
        with self.assertRaises(ValueError):
            user_config.set_config_value("defaults.feature_mode", "janus")

    def test_proxy_redaction(self):
        secret_url = "http://user:secret" + chr(64) + "localhost:8080"
        self.assertEqual(user_config._redact_proxy_value(secret_url), "http://***" + chr(64) + "localhost:8080")

    def test_config_path_is_separate_from_legacy_files(self):
        path, _ = user_config.set_config_value("network.locale", "th-TH")
        self.assertEqual(path.name, "config.json")
        self.assertTrue((Path(self.tmp.name) / "config.json").is_file())


if __name__ == "__main__":
    unittest.main()
