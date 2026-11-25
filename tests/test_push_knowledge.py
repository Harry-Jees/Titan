import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from training.push_knowledge import MAX_BATCH_BYTES, build_batches, post_batch, read_chunks, split_text


class KnowledgePushTests(unittest.TestCase):
    def test_split_text_respects_chunk_boundaries(self):
        text = ("A" * 3000) + "\n\n" + ("B" * 3000)
        chunks = list(split_text(text, limit=4200))
        self.assertTrue(chunks)
        self.assertTrue(all(0 < len(chunk) <= 4200 for chunk in chunks))
        self.assertEqual("".join(chunks).replace("\n\n", ""), "A" * 3000 + "B" * 3000)

    def test_read_chunks_accepts_only_https_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cycle.jsonl"
            page = {"url": "https://docs.example.org/guide", "title": "Guide",
                    "text": "Useful paragraph. " * 40}
            path.write_text("\n".join(json.dumps(item) for item in (
                page, page, {**page, "url": "http://docs.example.org/insecure"}
            )), encoding="utf-8")
            chunks = read_chunks(path)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0]["source_url"], page["url"])
        self.assertLessEqual(len(chunks[0]["content"]), 5000)


    def test_read_chunks_preserves_source_hash_fetch_time_and_chunk_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cycle.jsonl"
            page = {
                "url": "https://docs.example.org/guide",
                "title": "Guide",
                "text": "Alpha evidence paragraph. " * 80,
                "content_sha256": "a" * 64,
                "crawled_at": "2026-11-25T17:00:00Z",
            }
            osint = {
                "url": "https://feeds.example.org/advisory/1",
                "title": "Advisory",
                "text": "Public advisory evidence. " * 40,
                "source_id": "cisa-alerts",
                "content_sha256": "b" * 64,
                "fetched_at": "2026-11-25T17:01:00Z",
            }
            path.write_text("\\n".join(json.dumps(item) for item in (page, osint)), encoding="utf-8")
            chunks = read_chunks(path)

        web_chunks = [chunk for chunk in chunks if chunk["kind"] == "web-crawl"]
        osint_chunks = [chunk for chunk in chunks if chunk["kind"] == "osint"]
        self.assertGreater(len(web_chunks), 1)
        self.assertTrue(all(chunk["source_hash"] == "a" * 64 for chunk in web_chunks))
        self.assertTrue(all(chunk["fetched_at"] == "2026-11-25T17:00:00Z" for chunk in web_chunks))
        self.assertEqual([int(chunk["chunk_index"]) for chunk in web_chunks], list(range(len(web_chunks))))
        self.assertTrue(all(int(chunk["chunk_count"]) == len(web_chunks) for chunk in web_chunks))
        expected_hash = hashlib.sha256(
            (page["url"] + "\\nweb-crawl\\n" + web_chunks[0]["content"]).encode("utf-8")
        ).hexdigest()
        self.assertEqual(web_chunks[0]["content_hash"], expected_hash)

        self.assertTrue(osint_chunks)
        self.assertTrue(all(chunk["source_id"] == "cisa-alerts" for chunk in osint_chunks))
        self.assertTrue(all(chunk["kind"] == "osint" for chunk in osint_chunks))
        self.assertTrue(all(chunk["source_hash"] == "b" * 64 for chunk in osint_chunks))
        self.assertTrue(all(chunk["fetched_at"] == "2026-11-25T17:01:00Z" for chunk in osint_chunks))

    def test_batches_stay_below_worker_json_body_limit(self):
        chunks = [{"source_url": "https://docs.example.org/" + ("x" * 100),
                   "title": "Reference title", "content": "knowledge " * 80}
                  for _ in range(50)]
        batches = build_batches(chunks)
        self.assertGreater(len(batches), 1)
        for batch in batches:
            self.assertLessEqual(len(batch), 25)
            encoded = json.dumps({"chunks": batch}, ensure_ascii=False).encode("utf-8")
            self.assertLessEqual(len(encoded), MAX_BATCH_BYTES)

    def test_post_batch_retries_rate_limit_then_succeeds(self):
        session = Mock()
        first = Mock(status_code=429, headers={"Retry-After": "1"})
        second = Mock(status_code=201, headers={})
        second.ok = True
        second.json.return_value = {"accepted": 1, "valid": 1, "inserted": 1}
        session.post.side_effect = [first, second]
        with patch("training.push_knowledge.time.sleep"):
            result = post_batch(session, "https://titan.example/knowledge", [{"content": "x"}])
        self.assertEqual(result["inserted"], 1)
        self.assertEqual(session.post.call_count, 2)
        first.close.assert_called_once()
        second.close.assert_called_once()


    def test_read_chunks_reserves_capacity_for_osint_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cycle.jsonl"
            pages = []
            for index in range(8):
                pages.append({
                    "url": f"https://general.example.org/{index}",
                    "title": f"General {index}",
                    "text": (f"General knowledge item {index}. " * 20),
                })
            for index in range(4):
                pages.append({
                    "url": f"https://osint.example.org/{index}",
                    "title": f"OSINT {index}",
                    "source_id": "test-osint",
                    "category": "threat-intelligence",
                    "text": (f"Threat intelligence item {index}. " * 20),
                })
            path.write_text("\n".join(json.dumps(page) for page in pages), encoding="utf-8")
            with patch("training.push_knowledge.CHUNK_LIMIT", 4):
                chunks = read_chunks(path)
        self.assertEqual(len(chunks), 4)
        self.assertTrue(all(chunk["source_url"].startswith("https://osint.example.org/") for chunk in chunks[:2]))
        self.assertTrue(all(chunk["source_url"].startswith("https://general.example.org/") for chunk in chunks[2:]))


if __name__ == "__main__":
    unittest.main()
