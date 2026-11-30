"""Sync manual JSONL imports to Titan's authenticated D1-backed knowledge index."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Mapping

import requests

BATCH_SIZE = 20
MAX_ATTEMPTS = 5


def build_manual_import_chunk(row: object) -> dict[str, str] | None:
    """Build a payload whose digest matches the Worker import-kind contract."""
    if not isinstance(row, dict):
        return None
    source = str(row.get("source_url") or row.get("url") or "")
    content = str(row.get("content") or row.get("chunk") or row.get("text") or "").strip()[:5000]
    if not source.startswith(("http://", "https://")) or not content:
        return None

    kind = "import"
    content_hash = hashlib.sha256(
        (source + "\n" + kind + "\n" + content).encode("utf-8")
    ).hexdigest()
    return {
        "source_url": source,
        "title": str(row.get("title") or "")[:300],
        "content": content,
        "kind": kind,
        "content_hash": content_hash,
    }


def flush_batch(
    items: list[dict[str, str]],
    session: requests.Session,
    endpoint: str,
    totals: dict[str, int],
) -> bool:
    """Send one batch and count only records the Worker actually validated."""
    if not items:
        return True

    for attempt in range(MAX_ATTEMPTS):
        response = None
        try:
            response = session.post(endpoint, json={"chunks": items}, timeout=45)
            if response.status_code in (200, 201):
                try:
                    data = response.json()
                    accepted = data.get("accepted")
                    valid = data.get("valid")
                    inserted = data.get("inserted")
                    counts_are_valid = all(
                        isinstance(value, int) and not isinstance(value, bool)
                        for value in (accepted, valid, inserted)
                    )
                except (TypeError, ValueError):
                    counts_are_valid = False
                    accepted = valid = inserted = -1

                if (
                    not counts_are_valid
                    or accepted != len(items)
                    or valid < 0
                    or valid > accepted
                    or inserted < 0
                    or inserted > valid
                ):
                    totals["failed"] += len(items)
                    print("Knowledge sync rejected batch: Worker returned invalid acceptance counts.")
                    return False

                totals["sent"] += valid
                totals["inserted"] += inserted
                rejected = len(items) - valid
                totals["failed"] += rejected
                if rejected:
                    print(f"Knowledge sync rejected {rejected} of {len(items)} records in a successful HTTP response.")
                return rejected == 0

            if response.status_code < 500 and response.status_code != 429:
                print(f"Knowledge sync rejected batch (HTTP {response.status_code}).")
                totals["failed"] += len(items)
                return False
        except requests.RequestException as exc:
            print(f"Knowledge sync attempt {attempt + 1} failed: {type(exc).__name__}.")
        finally:
            if response is not None:
                response.close()

        if attempt + 1 < MAX_ATTEMPTS:
            time.sleep(min(2 ** attempt, 16))

    totals["failed"] += len(items)
    return False


def sync_file(
    path: Path,
    endpoint: str,
    admin_token: str,
    session: requests.Session | None = None,
) -> int:
    if not endpoint or not admin_token:
        print("Knowledge sync skipped: set TITAN_KNOWLEDGE_URL and TITAN_ADMIN_TOKEN secrets.")
        return 0
    if not path.exists():
        print(f"Knowledge sync skipped: {path} not found.")
        return 0

    owns_session = session is None
    client = session or requests.Session()
    client.headers.update({
        "Authorization": f"Bearer {admin_token}",
        "Content-Type": "application/json",
    })
    totals = {"sent": 0, "inserted": 0, "failed": 0}
    batch: list[dict[str, str]] = []
    try:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    row: Any = json.loads(line)
                except json.JSONDecodeError:
                    continue
                chunk = build_manual_import_chunk(row)
                if chunk is None:
                    continue
                batch.append(chunk)
                if len(batch) >= BATCH_SIZE:
                    flush_batch(batch, client, endpoint, totals)
                    batch = []
        if batch:
            flush_batch(batch, client, endpoint, totals)
    finally:
        if owns_session:
            client.close()

    print(
        "Knowledge sync summary: "
        f"accepted chunks={totals['sent']}, newly inserted={totals['inserted']}, "
        f"failed chunks={totals['failed']}."
    )
    return 1 if totals["failed"] else 0


def main(argv: list[str] | None = None, environ: Mapping[str, str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    values = os.environ if environ is None else environ
    path = Path(arguments[0] if arguments else "training/knowledge_chunks_cycle.jsonl")
    endpoint = values.get("TITAN_KNOWLEDGE_URL", "").rstrip("/")
    admin_token = values.get("TITAN_ADMIN_TOKEN", "")
    return sync_file(path, endpoint, admin_token)


if __name__ == "__main__":
    raise SystemExit(main())
