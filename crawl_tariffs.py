"""Crawl zoo websites for family-ticket wording.

Reads data/directory.jsonl. For each official site, fetches the homepage and
up to two ticket links, then keeps a short quote when the page states a
family price or a headcount of adults and children. Quotes are slices of
the fetched text.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIRECTORY = ROOT / "data" / "directory.jsonl"
HITS = ROOT / "data" / "crawl" / "hits.jsonl"
SEEN = ROOT / "data" / "crawl" / "seen.txt"
LOG = ROOT / "data" / "crawl" / "crawl_log.txt"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
TIMEOUT = 12
MAX_BYTES = 1_200_000
WORKERS = 12
LOCK = threading.Lock()

SKIP_HOSTS = (
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "wikipedia.org",
    "wikidata.org",
    "tripadvisor.",
    "google.",
    "goo.gl",
    "maps.app",
)

LINK_WORDS = (
    "ticket",
    "price",
    "pricing",
    "admission",
    "entrance",
    "entry",
    "tarif",
    "preis",
    "eintritt",
    "vstup",
    "entrada",
    "billet",
    "bigliett",
    "prezz",
    "toegang",
    "prijzen",
    "cenik",
    "cennik",
    "bilhete",
    "ingresso",
    "料金",
    "入園",
    "チケット",
    "门票",
    "票价",
    "家庭",
    "familie",
    "family",
    "famille",
)

FAMILY_RE = re.compile(
    r"family tickets?|family pass|family admission|family rate|"
    r"familien[\s-]?ticket|familien[\s-]?karte|familientageskarte|"
    r"pass famille|tarif famille|billet famille|formule famille|"
    r"entrada familiar|tarifa familiar|boleto familiar|pase familiar|"
    r"biglietto famiglia|biglietto familiare|"
    r"familieticket|familiebillet|perhelippu|gezin(?:skaart|ticket)|"
    r"rodinn\w*\s+vstup\w*|bilet rodzinny|"
    r"家庭票|亲子票|家庭年卡|親子|"
    r"ファミリー|家族割|家族券|家族チケット|"
    r"семейный билет|семейный|"
    r"eltern mit kindern|eigenes kind|geschwisterkind",
    re.I,
)
HEADCOUNT_RE = re.compile(
    r"\d+\s*adults?.{0,50}\d+\s*child|"
    r"\d+\s*adults?.{0,40}children|"
    r"\d+\s*erwachsen\w*.{0,50}\d+\s*kind|"
    r"\d+\s*adultes?.{0,50}\d+\s*enfant|"
    r"\d+\s*adultos?.{0,50}\d+\s*(?:niñ|crian)|"
    r"\d+\s*dospěl\w*.{0,40}\d+\s*d[eě]t|"
    r"\d+\s*volwassen\w*.{0,40}\d+\s*kind|"
    r"\d+大\s*\d+小|"
    r"大人\s*\d+\s*人.{0,24}(?:子供|子ども|小人)|"
    r"\d+\s*大人.{0,16}\d+\s*(?:小人|子供|子ども)",
    re.I,
)


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip = 0
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self._href = ""
        self._anchor: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        attr = {k.lower(): v or "" for k, v in attrs}
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip += 1
        if tag == "a" and attr.get("href"):
            self._href = attr["href"]
            self._anchor = []
        if tag in {"p", "div", "li", "tr", "h1", "h2", "h3", "br", "td"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self._skip:
            self._skip -= 1
        if tag == "a" and self._href:
            self.links.append((self._href, " ".join(self._anchor)))
            self._href = ""
            self._anchor = []

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        text = data.strip()
        if not text:
            return
        self.parts.append(text + " ")
        if self._href:
            self._anchor.append(text)


def decode(body: bytes, charset: str | None) -> str:
    for enc in [charset or "", "utf-8", "utf-8-sig", "gb18030", "cp1250", "latin-1"]:
        if not enc:
            continue
        try:
            return body.decode(enc, errors="strict")
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", errors="replace")


def to_text(html: str) -> tuple[str, list[tuple[str, str]]]:
    parser = PageParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        html = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
        text = re.sub(r"(?s)<[^>]+>", " ", html)
        return squash(text), []
    return squash("".join(parser.parts)), parser.links


def squash(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def host_of(url: str) -> str:
    try:
        return urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
    except Exception:
        return ""


def bad_site(url: str) -> bool:
    host = host_of(url if "://" in url else "http://" + url)
    return any(part in host for part in SKIP_HOSTS)


def fetch(url: str) -> tuple[str, str]:
    if not url.startswith("http"):
        url = "http://" + url
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en,de,fr,es,ja,zh;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        final = resp.geturl()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "pdf" in ctype or final.lower().endswith(".pdf"):
            return final, ""
        body = resp.read(MAX_BYTES)
        charset = resp.headers.get_content_charset()
    html = decode(body, charset)
    text, links = to_text(html)
    return final, text + "\n" + "\n".join(f"{href} {anchor}" for href, anchor in links[:400])


def page_text_and_links(url: str) -> tuple[str, str, list[tuple[str, str]]]:
    if not url.startswith("http"):
        url = "http://" + url
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en,de,fr,es,ja,zh;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        final = resp.geturl()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "pdf" in ctype or final.lower().endswith(".pdf"):
            return final, "", []
        body = resp.read(MAX_BYTES)
        charset = resp.headers.get_content_charset()
    text, links = to_text(decode(body, charset))
    return final, text, links


def ticket_links(base: str, links: list[tuple[str, str]]) -> list[str]:
    base_host = host_of(base)
    scored: list[tuple[int, str]] = []
    seen: set[str] = set()
    for href, anchor in links:
        if href.startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        absolute = urllib.parse.urljoin(base, href)
        if host_of(absolute) != base_host:
            continue
        if absolute.lower().endswith((".jpg", ".png", ".zip", ".css", ".js")):
            continue
        blob = (href + " " + anchor).lower()
        score = 0
        for word in LINK_WORDS:
            if word in blob:
                score += 2 if word in href.lower() else 3
        if score <= 0 or absolute in seen:
            continue
        seen.add(absolute)
        scored.append((score, absolute))
    scored.sort(key=lambda item: -item[0])
    return [url for _, url in scored[:3]]


def quotes_from(text: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for match in FAMILY_RE.finditer(text):
        window = text[max(0, match.start() - 220) : match.end() + 260].strip()
        key = window[:160]
        if key not in seen:
            seen.add(key)
            found.append(("family_term", window))
    for match in HEADCOUNT_RE.finditer(text):
        window = text[max(0, match.start() - 160) : match.end() + 180].strip()
        key = window[:160]
        if key not in seen:
            seen.add(key)
            found.append(("headcount", window))
    return found[:6]


def load_sites() -> list[dict]:
    best: dict[str, dict] = {}
    for line in DIRECTORY.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        url = row["website"].strip()
        if bad_site(url):
            continue
        host = host_of(url if "://" in url else "http://" + url)
        if not host or host in best:
            continue
        best[host] = row
    return list(best.values())


def already_seen() -> set[str]:
    if not SEEN.exists():
        return set()
    return {line.strip() for line in SEEN.read_text(encoding="utf-8").splitlines() if line.strip()}


def crawl_one(row: dict) -> tuple[str, list[dict], str]:
    website = row["website"].strip()
    host = host_of(website if "://" in website else "http://" + website)
    pages: list[tuple[str, str]] = []
    try:
        final, text, links = page_text_and_links(website)
        pages.append((final, text))
        for link in ticket_links(final, links):
            try:
                page_url, page_text, _ = page_text_and_links(link)
                pages.append((page_url, page_text))
            except Exception:
                continue
    except Exception as exc:
        return host, [], f"{type(exc).__name__}: {exc}"
    hits = []
    for page_url, text in pages:
        if not text:
            continue
        for kind, quote in quotes_from(text):
            hits.append(
                {
                    "qid": row.get("qid", ""),
                    "institution": row.get("name", ""),
                    "country": row.get("country", ""),
                    "website": website,
                    "page_url": page_url,
                    "pattern": kind,
                    "quote": quote[:700],
                }
            )
    return host, hits, ""


def main() -> None:
    HITS.parent.mkdir(parents=True, exist_ok=True)
    seen = already_seen()
    sites = [row for row in load_sites() if host_of(row["website"] if "://" in row["website"] else "http://" + row["website"]) not in seen]
    print(f"to crawl {len(sites)} hosts, already seen {len(seen)}", flush=True)
    done = 0
    hit_rows = 0
    errors = 0
    with HITS.open("a", encoding="utf-8") as hits_file, SEEN.open("a", encoding="utf-8") as seen_file, LOG.open("a", encoding="utf-8") as log:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futures = [pool.submit(crawl_one, row) for row in sites]
            for future in as_completed(futures):
                host, hits, err = future.result()
                with LOCK:
                    seen_file.write(host + "\n")
                    seen_file.flush()
                    for hit in hits:
                        hit["quote_id"] = hashlib.sha1(
                            (host + hit["quote"][:180]).encode("utf-8", errors="replace")
                        ).hexdigest()[:12]
                        hits_file.write(json.dumps(hit, ensure_ascii=False) + "\n")
                    if hits:
                        hits_file.flush()
                    if err:
                        errors += 1
                        log.write(f"{host}\t{err}\n")
                    done += 1
                    hit_rows += len(hits)
                    if done % 40 == 0 or done == len(sites):
                        print(f"done {done}/{len(sites)} hits {hit_rows} errors {errors}", flush=True)
    print(f"finished hits {hit_rows} errors {errors}", flush=True)


if __name__ == "__main__":
    main()
