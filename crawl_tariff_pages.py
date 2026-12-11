"""Save tariff excerpts from sites that have no family-ticket quote yet.

A page is kept when it lists adult and child admission. If the same page
also names a family ticket, the excerpt is marked family_present.
Otherwise it is marked no_family_bundle.
"""

from __future__ import annotations

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from crawl_gaps import fetch_with_fallback, more_links
from crawl_tariffs import DIRECTORY, SKIP_HOSTS, host_of

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "crawl" / "tariff_pages.jsonl"
SEEN = ROOT / "data" / "crawl" / "seen_tariffs.txt"
LOCK = threading.Lock()

ADULT = re.compile(
    r"\b(adults?|erwachsene|adultes?|adultos?|volwassen\w*|adulti|dospěl\w*|aikuis\w*|vuxna|voksne)\b|大人|おとな|成人",
    re.I,
)
CHILD = re.compile(
    r"\b(child|children|kinder|enfants?|niños|crianças|kinderen|kind|bambin\w*|dzieci|lapset|barn|børn)\b|小人|子供|子ども|こども|児童",
    re.I,
)
FAMILY = re.compile(
    r"family tickets?|family pass|family admission|familienkarte|familienticket|"
    r"pass famille|entrada familiar|familiekaart|gezinskaart|家庭票|亲子票|家族券|ファミリー券",
    re.I,
)
PRICE = re.compile(r"€|£|\$|CHF|SEK|円|元|Kč|PLN|\d+[.,]\d{2}")


def targets() -> list[dict]:
    quoted = set()
    path = ROOT / "data" / "family_quotes.jsonl"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                quoted.add(json.loads(line)["institution"])
    done = set()
    if SEEN.exists():
        done = {line.strip() for line in SEEN.read_text(encoding="utf-8").splitlines() if line.strip()}
    best: dict[str, dict] = {}
    for line in DIRECTORY.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("name") in quoted:
            continue
        url = row["website"].strip()
        host = host_of(url if "://" in url else "http://" + url)
        if not host or host in done or any(part in host for part in SKIP_HOSTS):
            continue
        best.setdefault(host, row)
    return list(best.values())


def excerpt(text: str) -> str:
    match = ADULT.search(text)
    if not match:
        return text[:500]
    start = max(0, match.start() - 80)
    return text[start : start + 700].strip()


def crawl_one(row: dict) -> tuple[str, dict | None, str]:
    website = row["website"].strip()
    host = host_of(website if "://" in website else "http://" + website)
    try:
        final, text, links = fetch_with_fallback(website)
    except Exception as exc:
        return host, None, f"{type(exc).__name__}: {exc}"
    pages = [(final, text)]
    for link in more_links(final, links)[:4]:
        try:
            page_url, page_text, _ = fetch_with_fallback(link)
        except Exception:
            continue
        if page_text:
            pages.append((page_url, page_text))
    chosen = None
    for page_url, page_text in pages:
        if ADULT.search(page_text) and CHILD.search(page_text) and PRICE.search(page_text):
            chosen = (page_url, page_text)
            if FAMILY.search(page_text):
                break
    if not chosen:
        return host, None, ""
    page_url, page_text = chosen
    return host, {
        "institution": row.get("name", ""),
        "country": row.get("country", ""),
        "website": website,
        "page_url": page_url,
        "kind": row.get("kind", ""),
        "record_type": "family_present" if FAMILY.search(page_text) else "no_family_bundle",
        "quote": excerpt(page_text),
    }, ""


def main() -> None:
    sites = targets()
    print(f"tariff pass {len(sites)} hosts", flush=True)
    done = 0
    kept = 0
    with OUT.open("a", encoding="utf-8") as out, SEEN.open("a", encoding="utf-8") as seen:
        with ThreadPoolExecutor(max_workers=10) as pool:
            futures = [pool.submit(crawl_one, row) for row in sites]
            for future in as_completed(futures):
                host, record, err = future.result()
                with LOCK:
                    seen.write(host + "\n")
                    seen.flush()
                    if record:
                        out.write(json.dumps(record, ensure_ascii=False) + "\n")
                        out.flush()
                        kept += 1
                    done += 1
                    if done % 40 == 0 or done == len(sites):
                        print(f"done {done}/{len(sites)} kept {kept}", flush=True)
    print(f"finished kept {kept}", flush=True)


if __name__ == "__main__":
    main()
