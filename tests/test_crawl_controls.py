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
            patch.object(crawler, "sitemap_urls", return_value=[]) as sitemap_urls,
            patch.object(crawler, "build_frontier", return_value=deque([url])),
            patch.object(crawler, "allowed", return_value=True),
            patch.object(crawler, "request_once", return_value=fetch_result) as request_once,
            patch.object(crawler, "control_reason", side_effect=control_results),
            patch.object(crawler.time, "time", return_value=200000.0),
            patch.object(crawler, "BUDGET_EXHAUSTED", False),
        ):
            crawler.main()

        return json.loads(state_path.read_text(encoding="utf-8")), request_once, sitemap_urls, state_path

    def test_pause_before_fetch_preserves_the_unprocessed_frontier_atomically(self):
        with tempfile.TemporaryDirectory() as directory:
            saved, request_once, sitemap_urls, state_path = self._run_main(
                directory,
                initial_state={"remaining_queue": ["https://example.org/page"]},
                control_results=["pause-file"],
                fetch_result=(None, None, "timeout"),
            )

            request_once.assert_not_called()
            sitemap_urls.assert_not_called()
            self.assertEqual(saved["remaining_queue"], ["https://example.org/page"])
            self.assertEqual(saved["stop_reason"], "pause-file")
            self.assertTrue(saved["paused"])
            self.assertFalse(saved["stopped"])
            self.assertFalse(state_path.with_name("state.json.tmp").exists())

    def test_stop_during_a_failed_fetch_requeues_the_inflight_url(self):
        with tempfile.TemporaryDirectory() as directory:
            saved, request_once, _, _ = self._run_main(
                directory,
                initial_state={"remaining_queue": ["https://example.org/page"]},
                control_results=[None, None, None, None, "signal"],
                fetch_result=(None, None, "timeout"),
            )

            request_once.assert_called_once()
            self.assertEqual(saved["remaining_queue"], ["https://example.org/page"])
            self.assertEqual(saved["stop_reason"], "signal")
            self.assertTrue(saved["stopped"])

    def test_empty_successful_response_clears_old_validators(self):
        url = "https://example.org/page"
        with tempfile.TemporaryDirectory() as directory:
            saved, request_once, _, _ = self._run_main(
                directory,
                initial_state={
                    "remaining_queue": [url],
                    "http_validators": {url: {"etag": '"old-representation"'}},
                },
                control_results=[None, None, None, None, None],
                fetch_result=(b"", url, 200),
            )

            request_once.assert_called_once()
            self.assertNotIn(url, saved.get("http_validators", {}))
            self.assertEqual(saved["fetched_pages"], 1)
            self.assertEqual(saved["remaining_queue"], [])


    def test_sitemap_discovery_honors_pause_before_any_network_request(self):
        with patch.object(crawler, "request_once") as request_once:
            discovered = crawler.sitemap_urls(
                "https://example.org",
                10,
                should_stop=lambda: "pause-file",
            )

        self.assertEqual(discovered, [])
        request_once.assert_not_called()

    def test_sitemap_discovery_stops_after_robots_before_fetching_sitemaps(self):
        checks = iter([None, None, "stop-file"])

        def should_stop():
            return next(checks)

        robots_url = "https://example.org/robots.txt"
        with patch.object(
            crawler,
            "request_once",
            return_value=(b"", robots_url, 404),
        ) as request_once:
            discovered = crawler.sitemap_urls(
                "https://example.org",
                10,
                should_stop=should_stop,
            )

        self.assertEqual(discovered, [])
        request_once.assert_called_once_with(robots_url)

    def test_large_sitemap_parser_checks_stop_during_xml_iteration(self):
        entries = b"".join(
            f"<url><loc>https://example.org/{index}</loc></url>".encode()
            for index in range(300)
        )
        body = b"<urlset>" + entries + b"</urlset>"
        stop_checks = []

        def should_stop():
            stop_checks.append(True)
            return True

        pages, nested = crawler._sitemap_locations(
            body,
            "https://example.org/sitemap.xml",
            "https://example.org/sitemap.xml",
            300,
            should_stop=should_stop,
        )

        self.assertEqual(nested, [])
        self.assertGreater(len(pages), 0)
        self.assertLess(len(pages), 300)
        self.assertEqual(len(stop_checks), 1)


    def test_pause_during_robots_lookup_requeues_before_page_fetch(self):
        url = "https://example.org/page"
        with tempfile.TemporaryDirectory() as directory:
            saved, request_once, _, _ = self._run_main(
                directory,
                initial_state={"remaining_queue": [url]},
                # Startup, post-discovery and loop-entry checks are clear. The
                # request arrives while allowed() is resolving robots.txt.
                control_results=[None, None, None, "pause-file"],
                fetch_result=(b"unused", url, 200),
            )

            request_once.assert_not_called()
            self.assertEqual(saved["remaining_queue"], [url])
            self.assertEqual(saved["stop_reason"], "pause-file")
            self.assertTrue(saved["paused"])
            self.assertFalse(saved["stopped"])


    def test_checkpoint_loader_recovers_valid_atomic_temp_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "state.json"
            temporary_path = state_path.with_name(state_path.name + ".tmp")
            state_path.write_text("{truncated", encoding="utf-8")
            expected = {
                "seen_urls": ["https://example.org/seen"],
                "seen_hashes": ["known-hash"],
                "last_crawled_at": {"https://example.org/seen": 1234.0},
                "remaining_queue": ["https://example.org/pending"],
                "http_validators": {},
            }
            temporary_path.write_text(json.dumps(expected), encoding="utf-8")

            self.assertEqual(crawler._load_checkpoint(state_path), expected)

    def test_checkpoint_loader_prefers_valid_primary_over_stale_temp_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "state.json"
            temporary_path = state_path.with_name(state_path.name + ".tmp")
            primary = {"remaining_queue": ["https://example.org/current"]}
            stale = {"remaining_queue": ["https://example.org/stale"]}
            state_path.write_text(json.dumps(primary), encoding="utf-8")
            temporary_path.write_text(json.dumps(stale), encoding="utf-8")

            self.assertEqual(crawler._load_checkpoint(state_path), primary)

    def test_checkpoint_loader_rejects_malformed_temporary_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "state.json"
            temporary_path = state_path.with_name(state_path.name + ".tmp")
            state_path.write_text("{truncated", encoding="utf-8")
            temporary_path.write_text(
                json.dumps({"remaining_queue": [123]}),
                encoding="utf-8",
            )

            self.assertEqual(crawler._load_checkpoint(state_path), {})


    def test_atomic_checkpoint_recovery_restores_frontier_and_deduplication_state(self):
        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "state.json"
            temporary_path = state_path.with_name(state_path.name + ".tmp")
            now = 200_000.0
            pending = "https://example.org/pending"
            seen = "https://example.org/already-fetched"
            recovered_snapshot = {
                "seen_urls": [seen],
                "seen_hashes": ["a" * 64],
                "last_crawled_at": {seen: now},
                "remaining_queue": [pending],
                "http_validators": {},
            }
            state_path.write_text("{interrupted-before-rename", encoding="utf-8")
            temporary_path.write_text(json.dumps(recovered_snapshot), encoding="utf-8")

            recovered = crawler._load_checkpoint(state_path)
            frontier = crawler.build_frontier(
                [seen, "https://example.org/new"],
                recovered,
                now=now,
                refresh_interval_seconds=86_400,
                max_queue_size=10,
            )

            self.assertEqual(recovered["seen_hashes"], ["a" * 64])
            self.assertEqual(list(frontier), [pending, "https://example.org/new"])


if __name__ == "__main__":
    unittest.main()
