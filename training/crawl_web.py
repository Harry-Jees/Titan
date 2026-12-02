#!/usr/bin/env python3
"""Resumable, robots-aware sitemap crawler with per-host pacing and bounded downloads."""
from __future__ import annotations
import gzip, hashlib, ipaddress, io, json, os, re, signal, sys, time, zlib
from contextlib import contextmanager
from collections import deque
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag
import urllib.robotparser
import xml.etree.ElementTree as ET
import requests
from bs4 import BeautifulSoup
try:
    from .crawler_policy import CrawlerConfig
    from .pinned_http import UnsafeCrawlerURL, mount_pinned_transport, safe_get
except ImportError:  # Direct script execution from the training directory.
    from crawler_policy import CrawlerConfig
    from pinned_http import UnsafeCrawlerURL, mount_pinned_transport, safe_get

ROOT=Path(__file__).resolve().parent
SEEDS=Path(os.getenv("TITAN_CRAWL_SEEDS",ROOT/"crawl_sources.txt"))
OUT=Path(os.getenv("TITAN_CRAWL_OUT",ROOT/"crawled_pages.jsonl"))
CYCLE_OUT=Path(os.getenv("TITAN_CYCLE_OUT",ROOT/"crawled_pages_cycle.jsonl"))
STATE=Path(os.getenv("TITAN_CRAWL_STATE",ROOT/"crawl_state.json"))
CONFIG=CrawlerConfig.from_env()
TARGET=CONFIG.page_target
TIMEOUT=CONFIG.fetch_timeout
PER_HOST_DELAY=CONFIG.per_host_delay
MAX_BYTES=CONFIG.max_page_bytes
CONTACT=os.getenv("TITAN_CRAWLER_CONTACT","").strip()
UA=os.getenv("TITAN_CRAWLER_UA",f"TitanKnowledgeBot/0.1 (+contact: {CONTACT})" if CONTACT else "TitanKnowledgeBot/0.1 (configure contact before large-scale crawling)")
SESSION=requests.Session()
mount_pinned_transport(SESSION, config=CONFIG)
SESSION.headers.update({"User-Agent":UA,"Accept":"text/html,application/xhtml+xml,application/xml,text/plain;q=0.8"})
ROBOTS:dict[str,urllib.robotparser.RobotFileParser]={}
LAST_HIT:dict[str,float]={}
MAX_TOTAL_BYTES=CONFIG.max_total_bytes
MAX_RUN_SECONDS=CONFIG.max_run_seconds
MAX_HOSTS=CONFIG.max_hosts_per_run
RECRAWL_INTERVAL=CONFIG.recrawl_interval_seconds
MAX_QUEUE_SIZE=CONFIG.max_queue_size
MAX_VALIDATOR_ENTRIES=MAX_QUEUE_SIZE
MAX_CHECKPOINT_BYTES = 16_000_000
MAX_CHECKPOINT_LIST_ITEMS = 100_000
MAX_FETCH_ATTEMPTS=3
RETRYABLE_STATUS_CODES={408,425,429,500,502,503,504}
MAX_RETRY_DELAY_SECONDS=30
TOTAL_BYTES=0
STARTED_AT=time.monotonic()
REQUESTED_HOSTS:set[str]=set()
BUDGET_EXHAUSTED=False
STOP_REQUESTED = False


def _handle_stop_signal(_signum, _frame):
    global STOP_REQUESTED
    STOP_REQUESTED = True


@contextmanager
def graceful_stop_signals():
    """Convert SIGINT/SIGTERM into a bounded stop at the next checkpoint boundary."""
    global STOP_REQUESTED
    STOP_REQUESTED = False
    previous = {}
    for signum in (signal.SIGINT, signal.SIGTERM):
        try:
            previous[signum] = signal.signal(signum, _handle_stop_signal)
        except (ValueError, OSError):
            # Signal handlers can only be installed from the main interpreter thread.
            continue
    try:
        yield
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)


def control_reason():
    """Return a local pause/stop request without introducing a remote control surface."""
    if STOP_REQUESTED:
        return "signal"
    for variable, reason in (
        ("TITAN_CRAWL_STOP_FILE", "stop-file"),
        ("TITAN_CRAWL_PAUSE_FILE", "pause-file"),
    ):
        configured = os.getenv(variable, "").strip()
        if not configured:
            continue
        try:
            if Path(configured).is_file():
                return reason
        except OSError:
            return "control-file-error"
    return None

# Sitemap documents are untrusted input. Bound both compressed and expanded
# data, parser work and discovered locations before adding URLs to the queue.
MAX_SITEMAP_EXPANDED_BYTES = 8_000_000
MAX_SITEMAP_COMPRESSION_RATIO = 20
MAX_SITEMAP_ELEMENTS = 100_000
MAX_SITEMAP_DEPTH = 32
MAX_SITEMAP_INDEX_DEPTH = 4
MAX_SITEMAP_LOCATIONS = 5_000


class SitemapLimitError(ValueError):
    """Raised when an untrusted sitemap exceeds a parser resource limit."""


def _read_sitemap_payload(body: bytes, sitemap_url: str) -> bytes:
    """Read plain or gzip sitemap bytes without allowing unbounded expansion."""
    if sitemap_url.lower().split("?", 1)[0].endswith(".gz"):
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
                expanded = stream.read(MAX_SITEMAP_EXPANDED_BYTES + 1)
        except (OSError, EOFError, ValueError, zlib.error) as exc:
            raise SitemapLimitError("Invalid or unreadable compressed sitemap.") from exc
        if len(expanded) > MAX_SITEMAP_EXPANDED_BYTES:
            raise SitemapLimitError("Expanded sitemap exceeds the byte limit.")
        if len(expanded) > max(1, len(body)) * MAX_SITEMAP_COMPRESSION_RATIO:
            raise SitemapLimitError("Sitemap compression ratio exceeds the safety limit.")
        return expanded

    if len(body) > MAX_SITEMAP_EXPANDED_BYTES:
        raise SitemapLimitError("Sitemap exceeds the byte limit.")
    return body


def _sitemap_locations(
    body: bytes,
    sitemap_url: str,
    final_url: str,
    budget: int,
    *,
    should_stop=None,
) -> tuple[list[str], list[str]]:
    """Extract same-origin page and nested-sitemap URLs with bounded XML work."""
    if budget <= 0:
        return [], []
    payload = _read_sitemap_payload(body, final_url or sitemap_url)
    origin = urlparse(sitemap_url).netloc
    pages: list[str] = []
    nested: list[str] = []
    depth = 0
    elements = 0
    location_limit = min(max(0, budget), MAX_SITEMAP_LOCATIONS)

    for event, element in ET.iterparse(io.BytesIO(payload), events=("start", "end")):
        if event == "start":
            depth += 1
            elements += 1
            if depth > MAX_SITEMAP_DEPTH:
                raise SitemapLimitError("Sitemap XML nesting exceeds the safety limit.")
            if elements > MAX_SITEMAP_ELEMENTS:
                raise SitemapLimitError("Sitemap XML element count exceeds the safety limit.")
            # Check on start events so a stop is observed even in deeply nested XML.
            if should_stop is not None and elements % 256 == 0 and should_stop():
                break
            continue

        if element.tag.rsplit("}", 1)[-1].lower() == "loc" and element.text:
            link = clean_url(urljoin(final_url or sitemap_url, element.text.strip()))
            if link and urlparse(link).netloc == origin:
                filename = urlparse(link).path.rsplit("/", 1)[-1].lower()
                if filename.endswith(".xml") or "sitemap" in filename:
                    nested.append(link)
                else:
                    pages.append(link)
                if len(pages) + len(nested) >= location_limit:
                    break
        element.clear()
        depth -= 1

    return pages, nested

def public_url(value:str)->bool:
    try:
        p=urlparse(value); host=(p.hostname or "").lower().rstrip(".")
        if p.scheme not in {"http","https"} or not host or p.username or p.password: return False
        if p.port is not None and p.port != (443 if p.scheme == "https" else 80): return False
        if host=="localhost" or host.endswith((".localhost",".local",".internal",".lan",".home",".test",".invalid")): return False
        if not CONFIG.host_allowed(host): return False
        try: return ipaddress.ip_address(host).is_global
        except ValueError: return "." in host and not host.startswith(".") and not host.endswith(".")
    except ValueError: return False

def clean_url(value:str)->str:
    value,_=urldefrag(value.strip())
    if not public_url(value): return ""
    p=urlparse(value)
    return p._replace(fragment="",query="").geturl().rstrip("/")


def build_frontier(
    discovered_urls,
    state: dict,
    *,
    now: float | None = None,
    refresh_interval_seconds: int | None = None,
    max_queue_size: int | None = None,
):
    """Resume pending URLs, prioritize new discoveries, then refresh stale pages."""
    current_time = time.time() if now is None else now
    refresh_after = RECRAWL_INTERVAL if refresh_interval_seconds is None else refresh_interval_seconds
    queue_limit = MAX_QUEUE_SIZE if max_queue_size is None else max_queue_size
    seen = {clean_url(url) for url in state.get("seen_urls", []) if isinstance(url, str)}
    last_crawled = state.get("last_crawled_at", {})
    if not isinstance(last_crawled, dict):
        last_crawled = {}

    queue = deque()
    queued: set[str] = set()

    def add(value: str) -> None:
        normalized = clean_url(value)
        if normalized and normalized not in queued and len(queue) < queue_limit:
            queue.append(normalized)
            queued.add(normalized)

    pending = state.get("remaining_queue", [])
    if isinstance(pending, list):
        for value in pending:
            if isinstance(value, str):
                add(value)

    for value in discovered_urls:
        normalized = clean_url(value) if isinstance(value, str) else ""
        if normalized and normalized not in seen:
            add(normalized)

    stale = []
    for url in seen:
        if not url or url in queued:
            continue
        try:
            last_seen = float(last_crawled.get(url, 0))
        except (TypeError, ValueError):
            last_seen = 0
        if current_time - last_seen >= refresh_after:
            stale.append((last_seen, url))
    for _, url in sorted(stale):
        add(url)

    return queue


def _safe_validator(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    candidate = value.strip()
    if not candidate or len(candidate) > limit:
        return ""
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in candidate):
        return ""
    return candidate


def conditional_headers(validators: object) -> dict[str, str]:
    """Build bounded conditional GET headers from a trusted local checkpoint."""
    if not isinstance(validators, dict):
        return {}
    headers = {}
    etag = _safe_validator(validators.get("etag"), 1024)
    modified = _safe_validator(validators.get("last_modified"), 128)
    if etag:
        headers["If-None-Match"] = etag
    if modified:
        headers["If-Modified-Since"] = modified
    return headers


def merge_http_validators(
    previous: object,
    response_headers: object,
    *,
    preserve_missing: bool = False,
) -> dict[str, str]:
    """Keep only bounded ETag/Last-Modified values from an HTTP response."""
    previous_values = previous if isinstance(previous, dict) else {}
    headers = response_headers if hasattr(response_headers, "get") else {}
    result = {}
    for header, key, limit in (
        ("ETag", "etag", 1024),
        ("Last-Modified", "last_modified", 128),
    ):
        value = headers.get(header)
        if value is None and preserve_missing:
            value = previous_values.get(key)
        candidate = _safe_validator(value, limit)
        if candidate:
            result[key] = candidate
    return result


def _retry_delay(response, attempt: int) -> int:
    raw = response.headers.get("Retry-After", "")
    try:
        requested = int(raw) if str(raw).strip().isdigit() else 2 ** attempt
    except (TypeError, ValueError):
        requested = 2 ** attempt
    return min(MAX_RETRY_DELAY_SECONDS, max(1, requested))


def _wait_for_retry(delay: int) -> bool:
    global BUDGET_EXHAUSTED
    if time.monotonic() - STARTED_AT + delay >= MAX_RUN_SECONDS:
        BUDGET_EXHAUSTED = True
        return False
    time.sleep(delay)
    return True


def request_once(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    response_metadata: dict[str, str] | None = None,
):
    global TOTAL_BYTES, BUDGET_EXHAUSTED

    if BUDGET_EXHAUSTED or time.monotonic() - STARTED_AT >= MAX_RUN_SECONDS:
        BUDGET_EXHAUSTED = True
        return None, None, "budget-exhausted"
    if TOTAL_BYTES >= MAX_TOTAL_BYTES:
        BUDGET_EXHAUSTED = True
        return None, None, "budget-exhausted"

    host=(urlparse(url).hostname or "").lower()
    if host and host not in REQUESTED_HOSTS:
        if len(REQUESTED_HOSTS) >= MAX_HOSTS:
            BUDGET_EXHAUSTED = True
            return None, None, "budget-exhausted"
        REQUESTED_HOSTS.add(host)

    request_options = {
        "timeout": TIMEOUT,
        "stream": True,
        "max_redirects": 5,
        "same_host_redirects": True,
    }
    if headers:
        request_options["headers"] = headers

    for attempt in range(MAX_FETCH_ATTEMPTS):
        if BUDGET_EXHAUSTED or time.monotonic() - STARTED_AT >= MAX_RUN_SECONDS:
            BUDGET_EXHAUSTED = True
            return None, None, "budget-exhausted"
        if TOTAL_BYTES >= MAX_TOTAL_BYTES:
            BUDGET_EXHAUSTED = True
            return None, None, "budget-exhausted"

        wait=PER_HOST_DELAY-(time.monotonic()-LAST_HIT.get(host,0))
        if wait>0:
            if time.monotonic() - STARTED_AT + wait >= MAX_RUN_SECONDS:
                BUDGET_EXHAUSTED = True
                return None,None,"budget-exhausted"
            time.sleep(wait)
        LAST_HIT[host]=time.monotonic()
        response=None
        try:
            response = safe_get(SESSION, url, **request_options)
            if response.status_code == 304:
                if response_metadata is not None:
                    for header in ("ETag", "Last-Modified"):
                        value = response.headers.get(header)
                        if value is not None:
                            response_metadata[header] = value
                final = response.url
                response.close()
                return None, final, 304
            if response.status_code in RETRYABLE_STATUS_CODES:
                status = response.status_code
                delay = _retry_delay(response, attempt)
                response.close()
                if attempt + 1 < MAX_FETCH_ATTEMPTS:
                    if _wait_for_retry(delay):
                        continue
                    return None, None, "budget-exhausted"
                return None, None, status
            if response.status_code!=200:
                code=response.status_code
                response.close()
                return None,None,code

            staged_metadata = {
                header: value
                for header in ("ETag", "Last-Modified")
                if (value := response.headers.get(header)) is not None
            }
            ctype=response.headers.get("content-type","").lower()
            if not any(x in ctype for x in ("text/html","application/xhtml+xml","application/xml","text/plain")):
                response.close()
                return None,None,"non-text"
            length=response.headers.get("content-length")
            if length:
                try:
                    if int(length)>MAX_BYTES:
                        response.close()
                        return None,None,"too-large"
                except ValueError:
                    response.close()
                    return None,None,"invalid-content-length"
            chunks=[]
            total=0
            read_size=min(65536,max(1,MAX_TOTAL_BYTES-TOTAL_BYTES))
            for chunk in response.iter_content(read_size):
                if time.monotonic() - STARTED_AT >= MAX_RUN_SECONDS:
                    response.close()
                    BUDGET_EXHAUSTED=True
                    return None,None,"budget-exhausted"
                total+=len(chunk)
                if total>MAX_BYTES:
                    response.close()
                    return None,None,"too-large"
                TOTAL_BYTES+=len(chunk)
                if TOTAL_BYTES>MAX_TOTAL_BYTES:
                    response.close()
                    BUDGET_EXHAUSTED=True
                    return None,None,"budget-exhausted"
                chunks.append(chunk)
            final=response.url
            response.close()
            if response_metadata is not None:
                response_metadata.clear()
                response_metadata.update(staged_metadata)
            return b"".join(chunks),final,200
        except (requests.exceptions.SSLError, requests.exceptions.ProxyError) as exc:
            if response is not None:
                response.close()
            return None,None,type(exc).__name__
        except (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError) as exc:
            if response is not None:
                response.close()
            if attempt + 1 < MAX_FETCH_ATTEMPTS:
                if _wait_for_retry(min(MAX_RETRY_DELAY_SECONDS, 2 ** attempt)):
                    continue
                return None,None,"budget-exhausted"
            return None,None,type(exc).__name__
        except (requests.RequestException,UnsafeCrawlerURL,ValueError,OSError) as exc:
            if response is not None:
                response.close()
            return None,None,type(exc).__name__

    return None,None,"retry-exhausted"

def allowed(url:str)->bool:
    if BUDGET_EXHAUSTED: return False
    p=urlparse(url); origin=f"{p.scheme}://{p.netloc}"
    if origin not in ROBOTS:
        parser=urllib.robotparser.RobotFileParser(); robots_url=origin+"/robots.txt"; parser.set_url(robots_url)
        body,_,status=request_once(robots_url)
        if body and status==200: parser.parse(body.decode("utf-8","ignore").splitlines())
        elif status==404: parser.parse([])
        else: parser.parse(["User-agent: *","Disallow: /"])
        ROBOTS[origin]=parser
    return ROBOTS[origin].can_fetch(UA,url)

def sitemap_urls(seed: str, budget: int, *, should_stop=None) -> list[str]:
    """Discover bounded same-origin sitemap URLs while honoring pause/stop requests."""
    stop_requested = should_stop or control_reason
    found: list[str] = []
    if stop_requested():
        return found

    parsed_seed = urlparse(seed)
    candidates = [
        seed.rstrip("/") + "/robots.txt",
        seed.rstrip("/") + "/sitemap.xml",
        f"{parsed_seed.scheme}://{parsed_seed.netloc}/sitemap.xml",
    ]
    queue = deque()
    seen_maps = set()
    queued_maps = set()

    def enqueue_sitemap(link: str, depth: int) -> None:
        if (
            depth > MAX_SITEMAP_INDEX_DEPTH
            or link in seen_maps
            or link in queued_maps
            or len(queue) >= MAX_SITEMAP_LOCATIONS
        ):
            return
        queue.append((link, depth))
        queued_maps.add(link)

    for candidate in candidates:
        if stop_requested():
            break
        if candidate.endswith("robots.txt"):
            body, _, status = request_once(candidate)
            if stop_requested():
                break
            if body and status == 200:
                for line in body.decode("utf-8", "ignore").splitlines():
                    if stop_requested():
                        return found
                    if line.lower().startswith("sitemap:"):
                        link = clean_url(line.split(":", 1)[1].strip())
                        if link and urlparse(link).netloc == parsed_seed.netloc:
                            enqueue_sitemap(link, 0)
        else:
            enqueue_sitemap(candidate, 0)

    while queue and len(found) < budget and len(seen_maps) < 500 and not BUDGET_EXHAUSTED:
        if stop_requested():
            break
        sitemap, sitemap_depth = queue.popleft()
        queued_maps.discard(sitemap)
        if (
            sitemap in seen_maps
            or not public_url(sitemap)
            or urlparse(sitemap).netloc != parsed_seed.netloc
        ):
            continue
        if not allowed(sitemap):
            continue
        if stop_requested():
            break

        seen_maps.add(sitemap)
        body, final, status = request_once(sitemap)
        if stop_requested():
            break
        if not body or status != 200:
            continue
        try:
            pages, nested = _sitemap_locations(
                body,
                sitemap,
                final or sitemap,
                budget - len(found),
                should_stop=stop_requested,
            )
        except (ET.ParseError, SitemapLimitError, OSError, EOFError):
            continue

        found.extend(pages[:max(0, budget - len(found))])
        if stop_requested():
            break
        for link in nested:
            if stop_requested():
                break
            enqueue_sitemap(link, sitemap_depth + 1)

    return found

def extract(url:str,html:bytes,final_url:str):
    if not public_url(final_url): return None
    soup=BeautifulSoup(html,"html.parser")
    for tag in soup(["script","style","noscript","svg","nav","footer","header","form"]): tag.decompose()
    title=soup.title.get_text(" ",strip=True) if soup.title else ""
    canonical=soup.find("link",rel="canonical")
    canonical_url=clean_url(urljoin(final_url,canonical.get("href",""))) if canonical and canonical.get("href") else clean_url(final_url)
    main=soup.find("main") or soup.find("article") or soup.body or soup
    text=re.sub(r"\n{3,}","\n\n",main.get_text("\n",strip=True))
    text=re.sub(r"[ \t]+"," ",text).strip()
    if len(text)<300: return None
    return {"url":canonical_url or url,"source_url":url,"title":title[:500],"text":text[:250000],
            "content_sha256":hashlib.sha256(text.encode()).hexdigest(),
            "crawled_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
            "license_note":"Check source terms before reuse for training."}



def _read_checkpoint_candidate(path: Path) -> dict | None:
    """Read a bounded, structurally valid checkpoint without mutating it."""
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_CHECKPOINT_BYTES + 1)
        if len(raw) > MAX_CHECKPOINT_BYTES:
            return None
        value = json.loads(raw)
    except (OSError, UnicodeError, ValueError):
        return None

    if not isinstance(value, dict):
        return None
    for field in ("seen_urls", "seen_hashes", "remaining_queue", "hosts_touched"):
        entries = value.get(field)
        if entries is None:
            continue
        if (
            not isinstance(entries, list)
            or len(entries) > MAX_CHECKPOINT_LIST_ITEMS
            or any(not isinstance(item, str) for item in entries)
        ):
            return None
    for field in ("last_crawled_at", "http_validators"):
        entries = value.get(field)
        if entries is not None and not isinstance(entries, dict):
            return None
    return value


def _load_checkpoint(path: Path) -> dict:
    """Prefer the committed checkpoint; recover a complete atomic temp snapshot if needed."""
    primary = _read_checkpoint_candidate(path)
    if primary is not None:
        return primary

    temporary_path = path.with_name(path.name + ".tmp")
    temporary = _read_checkpoint_candidate(temporary_path)
    if temporary is not None:
        print("Recovered crawler checkpoint from valid temporary snapshot.", file=sys.stderr)
        return temporary

    if path.exists() or temporary_path.exists():
        print(
            "Ignoring invalid crawler checkpoint and temporary snapshot; starting with a bounded fresh frontier.",
            file=sys.stderr,
        )
    return {}


def _run_crawl():
    if not SEEDS.exists(): raise SystemExit(f"Seed list missing: {SEEDS}")
    seeds=[line.strip() for line in SEEDS.read_text(encoding="utf-8").splitlines() if line.strip() and not line.lstrip().startswith("#")]
    state={"seen_urls":[],"seen_hashes":[],"last_crawled_at":{},"remaining_queue":[]}
    state.update(_load_checkpoint(STATE))

    seen_urls=set(state.get("seen_urls",[]))
    seen_hashes=set(state.get("seen_hashes",[]))
    last_crawled_at=dict(state.get("last_crawled_at",{})) if isinstance(state.get("last_crawled_at",{}),dict) else {}
    raw_validators = state.get("http_validators", {})
    http_validators = {}
    if isinstance(raw_validators, dict):
        for validator_url, values in list(raw_validators.items())[-MAX_VALIDATOR_ENTRIES:]:
            normalized_url = clean_url(validator_url) if isinstance(validator_url, str) else ""
            normalized_values = merge_http_validators(values, {}, preserve_missing=True)
            if normalized_url and normalized_values:
                http_validators[normalized_url] = normalized_values
    discovered=[]
    per_seed=max(100,min(5000,TARGET//max(1,len(seeds))*3))
    stop_reason = None

    def check_discovery_control():
        nonlocal stop_reason
        reason = control_reason()
        if reason:
            stop_reason = reason
        return reason

    stop_reason = check_discovery_control()
    for seed in seeds:
        if stop_reason or BUDGET_EXHAUSTED:
            break
        if not public_url(seed):
            continue
        discovered.extend(sitemap_urls(seed, per_seed, should_stop=check_discovery_control))
        check_discovery_control()

    queue=build_frontier(discovered,state,now=time.time())
    OUT.parent.mkdir(parents=True,exist_ok=True); CYCLE_OUT.parent.mkdir(parents=True,exist_ok=True)
    fetched_count=0
    new_count=0
    not_modified_count=0
    with OUT.open("a",encoding="utf-8") as corpus,CYCLE_OUT.open("w",encoding="utf-8") as cycle:
        while queue and fetched_count<TARGET and not BUDGET_EXHAUSTED:
            stop_reason = stop_reason or control_reason()
            if stop_reason:
                break
            url=queue.popleft()
            allowed_url = allowed(url)
            # A robots.txt lookup can take a network round-trip. Honor a pause/stop
            # requested during that lookup before issuing the page request, and keep
            # the URL at the front of the checkpointed frontier for the next run.
            pending_stop = control_reason()
            if pending_stop:
                queue.appendleft(url)
                stop_reason = pending_stop
                break
            if not allowed_url:
                continue
            previous_validators = http_validators.get(url, {})
            response_metadata = {}
            body,final,status=request_once(
                url,
                headers=conditional_headers(previous_validators),
                response_metadata=response_metadata,
            )
            pending_stop = control_reason()
            if status=="budget-exhausted":
                queue.appendleft(url)
                stop_reason = "budget-exhausted"
                break
            if pending_stop:
                if status not in (200, 304):
                    queue.appendleft(url)
                    stop_reason = pending_stop
                    break
                stop_reason = pending_stop
            if status == 304:
                unchanged_validators = merge_http_validators(
                    previous_validators, response_metadata, preserve_missing=True
                )
                if unchanged_validators:
                    http_validators[url] = unchanged_validators
                else:
                    http_validators.pop(url, None)
                while len(http_validators) > MAX_VALIDATOR_ENTRIES:
                    del http_validators[next(iter(http_validators))]
                seen_urls.add(url)
                last_crawled_at[url]=time.time()
                fetched_count+=1
                not_modified_count+=1
                if stop_reason:
                    break
                continue
            if status == 200 and not body:
                # An empty representation was not indexed. Do not retain a validator
                # for an older body, or a later 304 could falsely refresh stale content.
                http_validators.pop(url, None)
                seen_urls.add(url)
                last_crawled_at[url]=time.time()
                fetched_count+=1
                if stop_reason:
                    break
                continue
            if not body or status!=200 or not final: continue

            updated_validators = merge_http_validators({}, response_metadata)
            if updated_validators:
                http_validators[url] = updated_validators
                while len(http_validators) > MAX_VALIDATOR_ENTRIES:
                    del http_validators[next(iter(http_validators))]
            else:
                http_validators.pop(url, None)

            seen_urls.add(url)
            last_crawled_at[url]=time.time()
            fetched_count+=1
            item=extract(url,body,final)
            if not item or item["content_sha256"] in seen_hashes:
                continue
            seen_hashes.add(item["content_sha256"])
            line=json.dumps(item,ensure_ascii=False)+"\n"
            corpus.write(line); corpus.flush(); cycle.write(line); cycle.flush(); new_count+=1
            if stop_reason:
                break
            if fetched_count%100==0:
                print(f"Fetched {fetched_count}/{TARGET}; new={new_count}; queue={len(queue)}")

    remaining=list(queue)
    summary={
        "fetched_pages":fetched_count,
        "new_pages":new_count,
        "not_modified_pages":not_modified_count,
        "target_pages":TARGET,
        "target_met":fetched_count>=TARGET,
        "unique_urls_seen":len(seen_urls),
        "unique_content_hashes":len(seen_hashes),
        "queue_remaining":len(remaining),
        "total_bytes":TOTAL_BYTES,
        "hosts_touched":len(REQUESTED_HOSTS),
        "budget_exhausted":BUDGET_EXHAUSTED,
        "stop_reason":stop_reason,
        "paused":stop_reason == "pause-file",
        "stopped":stop_reason in {"signal", "stop-file", "control-file-error"},
    }
    checkpoint = {
        "seen_urls":sorted(seen_urls),
        "seen_hashes":sorted(seen_hashes),
        "last_crawled_at":last_crawled_at,
        "last_run":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
        "fetched_pages":fetched_count,
        "new_pages":new_count,
        "not_modified_pages":not_modified_count,
        "target_pages":TARGET,
        "target_met":fetched_count>=TARGET,
        "remaining_queue":remaining,
        "http_validators":http_validators,
        "total_bytes":TOTAL_BYTES,
        "hosts_touched":sorted(REQUESTED_HOSTS),
        "budget_exhausted":BUDGET_EXHAUSTED,
        "stop_reason":stop_reason,
        "paused":stop_reason == "pause-file",
        "stopped":stop_reason in {"signal", "stop-file", "control-file-error"},
    }
    temporary = STATE.with_name(STATE.name + ".tmp")
    try:
        temporary.write_text(json.dumps(checkpoint), encoding="utf-8")
        temporary.replace(STATE)
    except OSError:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    print(json.dumps(summary,sort_keys=True))
    if fetched_count<TARGET and stop_reason not in {"pause-file", "stop-file", "signal"}:
        print("Fetch target not met: source availability, robots rules, queue depth or an aggregate budget may constrain this cycle.",file=sys.stderr)


def main():
    with graceful_stop_signals():
        _run_crawl()


if __name__=="__main__":
    main()
