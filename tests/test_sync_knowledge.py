import hashlib
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock

from training.sync_knowledge import build_manual_import_chunk, sync_file


class KnowledgeSyncTests(unittest.TestCase):
    def test_manual_import_digest_matches_worker_kind_contract(self):
        source = "https://example.org/manual"
        content = "A manually imported source record."
        chunk = build_manual_import_chunk({
            "source_url": source,
            "title": "Manual",
            "content": content,
        })

        self.assertIsNotNone(chunk)
        self.assertEqual(chunk["kind"], "import")
        self.assertEqual(
            chunk["content_hash"],
            hashlib.sha256((source + "\nimport\n" + content).encode("utf-8")).hexdigest(),
        )

    def test_http_201_with_rejected_records_fails_the_sync(self):
        response = Mock(status_code=201)
        response.json.return_value = {"accepted": 1, "valid": 0, "inserted": 0}
        session = Mock()
        session.headers = {}
        session.post.return_value = response

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manual.jsonl"
            path.write_text(json.dumps({
                "source_url": "https://example.org/manual",
                "content": "A valid-looking manual record.",
            }) + "\n", encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output):
                result = sync_file(path, "https://titan.example/knowledge", "test-token", session)

        self.assertEqual(result, 1)
        payload = session.post.call_args.kwargs["json"]["chunks"][0]
        self.assertEqual(payload["kind"], "import")
        self.assertEqual(payload["content_hash"], hashlib.sha256(
            (payload["source_url"] + "\nimport\n" + payload["content"]).encode("utf-8")
        ).hexdigest())
        self.assertIn("accepted chunks=0", output.getvalue())
        self.assertIn("failed chunks=1", output.getvalue())
        response.close.assert_called_once()

    def test_valid_duplicate_is_success_even_when_nothing_new_is_inserted(self):
        response = Mock(status_code=201)
        response.json.return_value = {"accepted": 1, "valid": 1, "inserted": 0}
        session = Mock()
        session.headers = {}
        session.post.return_value = response

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manual.jsonl"
            path.write_text(json.dumps({
                "url": "https://example.org/already-indexed",
                "text": "A previously indexed manual record.",
            }) + "\n", encoding="utf-8")
            result = sync_file(path, "https://titan.example/knowledge", "test-token", session)

        self.assertEqual(result, 0)
        response.close.assert_called_once()

    def test_invalid_worker_counts_fail_closed(self):
        response = Mock(status_code=201)
        response.json.return_value = {"accepted": 1, "valid": 2, "inserted": 1}
        session = Mock()
        session.headers = {}
        session.post.return_value = response

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manual.jsonl"
            path.write_text(json.dumps({
                "source_url": "https://example.org/counts",
                "content": "A record with an invalid response count.",
            }) + "\n", encoding="utf-8")
            result = sync_file(path, "https://titan.example/knowledge", "test-token", session)

        self.assertEqual(result, 1)
        response.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
