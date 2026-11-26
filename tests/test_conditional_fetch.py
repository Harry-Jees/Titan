import json
import tempfile
import unittest
from pathlib import Path

import requests
from unittest.mock import patch

from training import crawl_web as crawler


class FakeResponse:
    def __init__(self, status_code, headers=None, body=b"", url="https://example.org/page"):
        self.status_code = status_code
        self.headers = headers or {}
        self.body = body
        self.url = url
        self.closed = False

    def iter_content(self, chunk_size):
        if self.body:
            yield self.body

    def close(self):
        self.closed = True


class ConditionalFetchTests(unittest.TestCase):
    def request_once(self, response, **kwargs):
        metadata = kwargs.pop("response_metadata", {})
        with (
            patch.object(crawler, "safe_get", return_value=response) as safe_get,
            patch.object(crawler.time, "monotonic", return_value=100.0),
            patch.object(crawler, "STARTED_AT", 0.0),
            patch.object(crawler, "MAX_RUN_SECONDS", 300),
            patch.object(crawler, "TOTAL_BYTES", 0),
            patch.object(crawler, "MAX_TOTAL_BYTES", 1000),
            patch.object(crawler, "MAX_BYTES", 100),
            patch.object(crawler, "PER_HOST_DELAY", 0),
            patch.object(crawler, "LAST_HIT", {}),
            patch.object(crawler, "REQUESTED_HOSTS", set()),
            patch.object(crawler, "MAX_HOSTS", 5),
            patch.object(crawler, "BUDGET_EXHAUSTED", False),
        ):
            result = crawler.request_once(
                "https://example.org/page",
                response_metadata=metadata,
                **kwargs,
            )
        return result, metadata, safe_get

    def test_conditional_headers_are_bounded_and_reject_control_characters(self):
        self.assertEqual(
            crawler.conditional_headers({
                "etag": '"rev-2"',
                "last_modified": "Wed, 21 Oct 2015 07:28:00 GMT",
            }),
            {
                "If-None-Match": '"rev-2"',
                "If-Modified-Since": "Wed, 21 Oct 2015 07:28:00 GMT",
            },
        )
        self.assertEqual(
            crawler.conditional_headers({
                "etag": "bad\r\nInjected: yes",
                "last_modified": "x" * 129,
            }),
            {},
        )

    def test_request_once_sends_validators_and_accepts_304(self):
        response = FakeResponse(304, {"ETag": '"rev-2"'})
        result, metadata, safe_get = self.request_once(
            response,
            headers={"If-None-Match": '"rev-1"'},
        )
        self.assertEqual(result, (None, response.url, 304))
        self.assertEqual(metadata, {"ETag": '"rev-2"'})
        self.assertEqual(safe_get.call_args.kwargs["headers"], {"If-None-Match": '"rev-1"'})
        self.assertTrue(response.closed)

    def test_request_once_captures_validators_for_a_changed_page(self):
        response = FakeResponse(
            200,
            {"content-type": "text/html", "content-length": "5",
             "ETag": '"rev-3"', "Last-Modified": "Thu, 22 Oct 2015 07:28:00 GMT"},
            b"hello",
        )
        result, metadata, safe_get = self.request_once(response)
        self.assertEqual(result, (b"hello", response.url, 200))
        self.assertEqual(metadata["ETag"], '"rev-3"')
        self.assertEqual(metadata["Last-Modified"], "Thu, 22 Oct 2015 07:28:00 GMT")
        self.assertTrue(response.closed)

    def test_request_once_retries_retryable_status_with_bounded_retry_after(self):
        responses = [
            FakeResponse(503, {"Retry-After": "2"}),
            FakeResponse(200, {"content-type": "text/html", "content-length": "5"}, b"hello"),
        ]
        with (
            patch.object(crawler, "safe_get", side_effect=responses) as safe_get,
            patch.object(crawler.time, "monotonic", return_value=100.0),
            patch.object(crawler.time, "sleep") as sleep,
            patch.object(crawler, "STARTED_AT", 0.0),
            patch.object(crawler, "MAX_RUN_SECONDS", 300),
            patch.object(crawler, "TOTAL_BYTES", 0),
            patch.object(crawler, "MAX_TOTAL_BYTES", 1000),
            patch.object(crawler, "MAX_BYTES", 100),
            patch.object(crawler, "PER_HOST_DELAY", 0),
            patch.object(crawler, "LAST_HIT", {}),
            patch.object(crawler, "REQUESTED_HOSTS", set()),
            patch.object(crawler, "MAX_HOSTS", 5),
            patch.object(crawler, "BUDGET_EXHAUSTED", False),
        ):
            result = crawler.request_once("https://example.org/page")

        self.assertEqual(result, (b"hello", "https://example.org/page", 200))
        self.assertEqual(safe_get.call_count, 2)
        sleep.assert_called_once_with(2)
        self.assertTrue(responses[0].closed)
        self.assertTrue(responses[1].closed)

    def test_retry_backoff_stops_at_the_run_deadline(self):
        response = FakeResponse(503, {"Retry-After": "30"})
        with (
            patch.object(crawler, "safe_get", return_value=response) as safe_get,
            patch.object(crawler.time, "monotonic", return_value=299.0),
            patch.object(crawler.time, "sleep") as sleep,
            patch.object(crawler, "STARTED_AT", 0.0),
            patch.object(crawler, "MAX_RUN_SECONDS", 300),
            patch.object(crawler, "TOTAL_BYTES", 0),
            patch.object(crawler, "MAX_TOTAL_BYTES", 1000),
            patch.object(crawler, "PER_HOST_DELAY", 0),
            patch.object(crawler, "LAST_HIT", {}),
            patch.object(crawler, "REQUESTED_HOSTS", set()),
            patch.object(crawler, "MAX_HOSTS", 5),
            patch.object(crawler, "BUDGET_EXHAUSTED", False),
        ):
            result = crawler.request_once("https://example.org/page")

        self.assertEqual(result, (None, None, "budget-exhausted"))
        safe_get.assert_called_once()
        sleep.assert_not_called()

    def test_main_persists_304_refresh_without_reingesting_page(self):
        url = "https://example.org/page"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            seeds = root / "seeds.txt"
            state_path = root / "state.json"
            corpus = root / "corpus.jsonl"
            cycle = root / "cycle.jsonl"
            seeds.write_text("https://example.org\n", encoding="utf-8")
            state_path.write_text(json.dumps({
                "seen_urls": [url],
                "seen_hashes": ["existing-hash"],
                "last_crawled_at": {url: 1000.0},
                "remaining_queue": [url],
                "http_validators": {url: {"etag": '"rev-1"'}},
            }), encoding="utf-8")

            def not_modified(request_url, *, headers=None, response_metadata=None):
                self.assertEqual(request_url, url)
                self.assertEqual(headers, {"If-None-Match": '"rev-1"'})
                response_metadata["ETag"] = '"rev-1"'
                return None, url, 304

            with (
                patch.object(crawler, "SEEDS", seeds),
                patch.object(crawler, "STATE", state_path),
                patch.object(crawler, "OUT", corpus),
                patch.object(crawler, "CYCLE_OUT", cycle),
                patch.object(crawler, "TARGET", 1),
                patch.object(crawler, "sitemap_urls", return_value=[]),
                patch.object(crawler, "allowed", return_value=True),
                patch.object(crawler, "request_once", side_effect=not_modified),
                patch.object(crawler.time, "time", return_value=200000.0),
                patch.object(crawler, "BUDGET_EXHAUSTED", False),
            ):
                crawler.main()

            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["fetched_pages"], 1)
            self.assertEqual(saved["not_modified_pages"], 1)
            self.assertEqual(saved["last_crawled_at"][url], 200000.0)
            self.assertEqual(saved["http_validators"][url]["etag"], '"rev-1"')
            self.assertEqual(saved["remaining_queue"], [])
            self.assertEqual(corpus.read_text(encoding="utf-8"), "")
            self.assertEqual(cycle.read_text(encoding="utf-8"), "")


    def test_request_once_retries_truncated_chunked_response(self):
        class TruncatedResponse(FakeResponse):
            def iter_content(self, chunk_size):
                yield b"partial"
                raise requests.exceptions.ChunkedEncodingError("connection closed mid-chunk")

        first = TruncatedResponse(
            200,
            {"content-type": "text/html", "content-length": "20", "ETag": '"partial-rev"'},
        )
        second = FakeResponse(
            200,
            {"content-type": "text/html", "content-length": "8"},
            b"complete",
        )
        metadata = {"ETag": '"previous-rev"', "Last-Modified": "Wed, 21 Oct 2015 07:28:00 GMT"}
        with (
            patch.object(crawler, "safe_get", side_effect=[first, second]) as safe_get,
            patch.object(crawler.time, "monotonic", return_value=100.0),
            patch.object(crawler.time, "sleep") as sleep,
            patch.object(crawler, "STARTED_AT", 0.0),
            patch.object(crawler, "MAX_RUN_SECONDS", 300),
            patch.object(crawler, "TOTAL_BYTES", 0),
            patch.object(crawler, "MAX_TOTAL_BYTES", 1000),
            patch.object(crawler, "MAX_BYTES", 100),
            patch.object(crawler, "PER_HOST_DELAY", 0),
            patch.object(crawler, "LAST_HIT", {}),
            patch.object(crawler, "REQUESTED_HOSTS", set()),
            patch.object(crawler, "MAX_HOSTS", 5),
            patch.object(crawler, "BUDGET_EXHAUSTED", False),
        ):
            result = crawler.request_once("https://example.org/page", response_metadata=metadata)

        self.assertEqual(result, (b"complete", "https://example.org/page", 200))
        self.assertEqual(metadata, {})
        self.assertEqual(safe_get.call_count, 2)
        sleep.assert_called_once_with(1)
        self.assertTrue(first.closed)
        self.assertTrue(second.closed)



if __name__ == "__main__":
    unittest.main()
