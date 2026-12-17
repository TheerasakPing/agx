import unittest

import agx_cli as ga


class TelemetryTests(unittest.TestCase):
    def test_empty_text_has_zero_tokens(self):
        self.assertEqual(ga.estimate_gemini_tokens(""), 0)

    def test_estimator_counts_multilingual_text(self):
        thai = ga.estimate_gemini_tokens("สวัสดีครับ ทดสอบระบบ")
        english = ga.estimate_gemini_tokens("Hello world, this is a test.")
        self.assertGreater(thai, 0)
        self.assertGreater(english, 0)

    def test_estimator_is_monotonic_for_appended_text(self):
        short = ga.estimate_gemini_tokens("hello world")
        long = ga.estimate_gemini_tokens("hello world with additional words")
        self.assertGreaterEqual(long, short)

    def test_tracker_reports_output_and_latency(self):
        tracker = ga.StreamSpeedTracker(start_ts=10.0)
        tracker.observe_snapshot({"text": "one two three four five"}, now=11.0)
        tracker.observe_snapshot({"text": "one two three four five six seven eight nine"}, now=12.0)
        result = tracker.snapshot(finished=True, end_ts=13.0)
        self.assertGreater(result["output_tokens_est"], 0)
        self.assertEqual(result["ttft_seconds"], 1.0)
        self.assertGreater(result["total_seconds"], 0)

    def test_badges_are_empty_without_output(self):
        self.assertEqual(ga.format_telemetry_badges({"output_tokens_est": 0}), [])


if __name__ == "__main__":
    unittest.main()
