import json
import os
import tempfile
import unittest
from collections import deque
from pathlib import Path
from unittest.mock import patch

from training import crawl_web as crawler


class CrawlerControlTests(unittest.TestCase):
    def test_control_files_and_signal_state_request_pause_or_stop(self):
        with tempfile.TemporaryDirectory() as directory:
            pause_file = Path(directory) / "pause"
            stop_file = Path(directory) / "stop"
            pause_file.touch()
            with patch.dict(os.environ, {
                "TITAN_CRAWL_PAUSE_FILE": str(pause_file),
                "TITAN_CRAWL_STOP_FILE": "",
            }):
                self.assertEqual(crawler.control_reason(), "pause-file")

            stop_file.touch()
            with patch.dict(os.environ, {
                "TITAN_CRAWL_PAUSE_FILE": str(pause_file),
                "TITAN_CRAWL_STOP_FILE": str(stop_file),
            }):
                self.assertEqual(crawler.control_reason(), "stop-file")

        with patch.object(crawler, "STOP_REQUESTED", True):
            self.assertEqual(crawler.control_reason(), "signal")

    def _run_main(self, directory, *, initial_state, control_results, fetch_result):
        root = Path(directory)
        seeds = root / "seeds.txt"
        state_path = root / "state.json"
        corpus = root / "corpus.jsonl"
        cycle = root / "cycle.jsonl"
        url = "https://example.org/page"
        seeds.write_text("https://example.org\n", encoding="utf-8")
        state_path.write_text(json.dumps(initial_state), encoding="utf-8")

        with (
            patch.object(crawler, "SEEDS", seeds),
            patch.object(crawler, "STATE", state_path),
            patch.object(crawler, "OUT", corpus),
            patch.object(crawler, "CYCLE_OUT", cycle),
            patch.object(crawler, "TARGET", 1),
            patch.object(crawler, "sitemap_urls", return_value=[]),
            patch.object(crawler, "build_frontier", return_value=deque([url])),
            patch.object(crawler, "allowed", return_value=True),
            patch.object(crawler, "request_once", return_value=fetch_result) as request_once,
            patch.object(crawler, "control_reason", side_effect=control_results),
            patch.object(crawler.time, "time", return_value=200000.0),
            patch.object(crawler, "BUDGET_EXHAUSTED", False),
        ):
            crawler.main()

        return json.loads(state_path.read_text(encoding="utf-8")), request_once, state_path

    def test_pause_before_fetch_preserves_the_unprocessed_frontier_atomically(self):
        with tempfile.TemporaryDirectory() as directory:
            saved, request_once, state_path = self._run_main(
                directory,
                initial_state={"remaining_queue": ["https://example.org/page"]},
                control_results=["pause-file"],
                fetch_result=(None, None, "timeout"),
            )

            request_once.assert_not_called()
            self.assertEqual(saved["remaining_queue"], ["https://example.org/page"])
            self.assertEqual(saved["stop_reason"], "pause-file")
            self.assertTrue(saved["paused"])
            self.assertFalse(saved["stopped"])
            self.assertFalse(state_path.with_name("state.json.tmp").exists())

    def test_stop_during_a_failed_fetch_requeues_the_inflight_url(self):
        with tempfile.TemporaryDirectory() as directory:
            saved, request_once, _ = self._run_main(
                directory,
                initial_state={"remaining_queue": ["https://example.org/page"]},
                control_results=[None, "signal"],
                fetch_result=(None, None, "timeout"),
            )

            request_once.assert_called_once()
            self.assertEqual(saved["remaining_queue"], ["https://example.org/page"])
            self.assertEqual(saved["stop_reason"], "signal")
            self.assertTrue(saved["stopped"])

    def test_empty_successful_response_clears_old_validators(self):
        url = "https://example.org/page"
        with tempfile.TemporaryDirectory() as directory:
            saved, request_once, _ = self._run_main(
                directory,
                initial_state={
                    "remaining_queue": [url],
                    "http_validators": {url: {"etag": '"old-representation"'}},
                },
                control_results=[None, None],
                fetch_result=(b"", url, 200),
            )

            request_once.assert_called_once()
            self.assertNotIn(url, saved.get("http_validators", {}))
            self.assertEqual(saved["fetched_pages"], 1)
            self.assertEqual(saved["remaining_queue"], [])


if __name__ == "__main__":
    unittest.main()
