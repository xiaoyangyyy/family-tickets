"""Second pass: sites the first crawl missed.

Retries failed hosts, follows ticket shops on the same site, guesses
common tariff paths, and keeps family-ticket wording in more languages.
Appends to data/crawl/hits.jsonl.
"""

from __future__ import annotations

import hashlib
import json
import re
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from crawl_tariffs import (
    DIRECTORY,
    HITS,
    LOCK,
    SKIP_HOSTS,
    decode,
    host_of,
    squash,
    ticket_links,
    to_text,
)

ROOT = Path(__file__).resolve().parent
SEEN2 = ROOT / "data" / "crawl" / "seen_gaps.txt"
LOG2 = ROOT / "data" / "crawl" / "crawl_gaps_log.txt"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
TIMEOUT = 18
MAX_BYTES = 1_500_000
WORKERS = 10

MULTI = {
    "co.uk",
    "org.uk",
    "ac.uk",
    "com.au",
    "org.au",
    "co.jp",
    "or.jp",
    "com.br",
    "co.nz",
    "com.cn",
    "com.hk",
    "co.za",
    "com.mx",
    "co.in",
    "com.sg",
    "co.kr",
    "com.tw",
}

FAMILY_RE = re.compile(
    r"family tickets?|family pass|family admission|family rate|family membership|"
    r"mini[- ]groups?|tribu ticket|"
    r"familien[\s-]?ticket|familien[\s-]?karte|familientageskarte|familienjahreskarte|"
    r"pass famille|tarif famille|billet famille|formule famille|forfait famille|"
    r"entrada familiar|tarifa familiar|boleto familiar|pase familiar|ingreso familiar|"
    r"biglietto famiglia|biglietto familiare|tariffa famiglia|"
    r"familieticket|familiekaart|gezinskaart|gezinsticket|familieticket|"
    r"familiebillet|familjebiljett|perhelippu|perhelippu|"
    r"rodinn\w*.{0,12}vstup|bilet rodzinny|vstupenka rodinn|"
    r"家庭票|亲子票|家庭年卡|親子票|親子|"
    r"ファミリー|家族割|家族券|家族チケット|家族料金|"
    r"семейный билет|семейный|"
    r"eltern mit kindern|eigenes kind|eigenen kindern|geschwisterkind|"
    r"ingresso famiglia|bilhete fam[ií]lia|entrada fam[ií]lia|"
    r"가족권|가족 입장",
    re.I,
)
HEADCOUNT_RE = re.compile(
    r"\d+\s*adults?.{0,60}\d+\s*child|"
    r"\d+\s*adults?.{0,50}children|"
    r"(?:one|two|1|2)\s+adults?.{0,40}(?:child|children)|"
    r"\d+\s*erwachsen\w*.{0,60}\d+\s*kind|"
    r"\d+\s*erw\..{0,30}\d+\s*kind|"
    r"\d+\s*adultes?.{0,60}\d+\s*enfant|"
    r"\d+\s*adultos?.{0,60}\d+\s*(?:niñ|crian|nen)|"
    r"\d+\s*dospěl\w*.{0,50}\d+\s*d[eě]t|"
    r"\d+\s*volwassen\w*.{0,50}\d+\s*kind|"
    r"\d+\s*adulti.{0,50}\d+\s*bambin|"
    r"\d+\s*vuxna.{0,40}\d+\s*barn|"
    r"\d+\s*voksne.{0,40}\d+\s*b[øo]rn|"
    r"\d+\s*aikuist\w*.{0,40}\d+\s*last|"
    r"\d+\s*dorosł\w*.{0,40}\d+\s*dzie|"
    r"\d+大\s*\d+小|"
    r"大人\s*\d+\s*(?:名|人).{0,30}(?:子供|子ども|小人|こども)|"
    r"(?:子供|子ども|こども)\s*\d+\s*(?:名|人)|"
    r"\d+\s*大人.{0,20}\d+\s*(?:小人|子供|子ども)|"
    r"성인\s*\d+.{0,20}어린이\s*\d+",
    re.I,
)

PATHS = (
    "/tickets",
    "/ticket",
    "/prices",
    "/pricing",
    "/admission",
    "/visit",
    "/plan-your-visit",
    "/preise",
    "/eintritt",
    "/eintrittspreise",
    "/besucherinfo",
    "/tarifs",
    "/tarif",
    "/billetterie",
    "/entradas",
    "/precios",
    "/tarifas",
    "/biglietti",
    "/prezzi",
    "/tarieven",
    "/prijzen",
    "/biljetter",
    "/priser",
    "/liput",
    "/vstupne",
    "/cenik",
    "/bilety",
    "/cennik",
    "/ingressos",
    "/bilhetes",
    "/en/tickets",
    "/en/prices",
)


def site_key(host: str) -> str:
    host = host.lower().removeprefix("www.")
    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in MULTI:
        return ".".join(parts[-3:])
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return host


def same_site(a: str, b: str) -> bool:
    return bool(a and b and site_key(a) == site_key(b))


def fetch_page(url: str, insecure: bool = False) -> tuple[str, str, list[tuple[str, str]]]:
    if not url.startswith("http"):
        url = "https://" + url
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.8,*/*;q=0.5",
            "Accept-Language": "en,nl,it,ja,zh,de,fr,es,pt,sv,pl;q=0.8",
        },
    )
    context = ssl._create_unverified_context() if insecure else None
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=context) as resp:
        final = resp.geturl()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        body = resp.read(MAX_BYTES)
        charset = resp.headers.get_content_charset()
    if "pdf" in ctype or final.lower().endswith(".pdf"):
        return final, "", []
    text, links = to_text(decode(body, charset))
    return final, text, links


def fetch_with_fallback(url: str) -> tuple[str, str, list[tuple[str, str]]]:
    try:
        return fetch_page(url)
    except Exception as first:
        message = str(first)
        retry_insecure = any(
            token in message
            for token in ("CERTIFICATE", "certificate", "SSL", "ssl", "证书", "timed out")
        )
        if retry_insecure:
            try:
                return fetch_page(url, insecure=True)
            except Exception:
                pass
        if url.startswith("https://"):
            try:
                return fetch_page("http://" + url[len("https://") :], insecure=True)
            except Exception:
                pass
        raise first


def quotes_from(text: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for match in FAMILY_RE.finditer(text):
        window = text[max(0, match.start() - 240) : match.end() + 280].strip()
        key = window[:160]
        if key not in seen and re.search(r"\d", window):
            seen.add(key)
            found.append(("family_term", window))
    for match in HEADCOUNT_RE.finditer(text):
        window = text[max(0, match.start() - 180) : match.end() + 200].strip()
        key = window[:160]
        if key not in seen:
            seen.add(key)
            found.append(("headcount", window))
    return found[:8]


def more_links(base: str, links: list[tuple[str, str]]) -> list[str]:
    base_host = host_of(base)
    scored: list[tuple[int, str]] = []
    seen: set[str] = set()
    words = (
        "ticket",
        "price",
        "pricing",
        "admission",
        "tarif",
        "preis",
        "eintritt",
        "vstup",
        "entrada",
        "billet",
        "bigliett",
        "prezz",
        "tariev",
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
        "family",
        "familie",
        "famille",
        "gezin",
        "biglietti",
        "biljett",
        "開園",
        "ご利用",
    )
    for href, anchor in links:
        if href.startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        absolute = urllib.parse.urljoin(base, href)
        if not same_site(host_of(absolute), base_host):
            continue
        if absolute.lower().endswith((".jpg", ".png", ".zip", ".css", ".js", ".mp4")):
            continue
        blob = (href + " " + anchor).lower()
        score = sum(3 if word in blob else 0 for word in words)
        if score <= 0 or absolute in seen:
            continue
        seen.add(absolute)
        scored.append((score, absolute))
    scored.sort(key=lambda item: -item[0])
    chosen = [url for _, url in scored[:5]]
    if len(chosen) < 2:
        root = urllib.parse.urljoin(base, "/")
        for path in PATHS[:8]:
            guess = urllib.parse.urljoin(root, path.lstrip("/"))
            if guess not in chosen:
                chosen.append(guess)
            if len(chosen) >= 5:
                break
    return chosen[:6]


def already() -> set[str]:
    if not SEEN2.exists():
        return set()
    return {line.strip() for line in SEEN2.read_text(encoding="utf-8").splitlines() if line.strip()}


def targets() -> list[dict]:
    quoted_names = set()
    quotes_path = ROOT / "data" / "family_quotes.jsonl"
    if quotes_path.exists():
        for line in quotes_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                quoted_names.add(json.loads(line)["institution"])
    best: dict[str, dict] = {}
    for line in DIRECTORY.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        url = row["website"].strip()
        host = host_of(url if "://" in url else "http://" + url)
        if not host or any(part in host for part in SKIP_HOSTS):
            continue
        if row.get("name") in quoted_names and row.get("kind") == "Q43501":
            continue
        best.setdefault(host, row)
    done = already()
    return [row for host, row in best.items() if host not in done]


def crawl_one(row: dict) -> tuple[str, list[dict], str]:
    website = row["website"].strip()
    host = host_of(website if "://" in website else "http://" + website)
    pages: list[tuple[str, str]] = []
    try:
        final, text, links = fetch_with_fallback(website)
        pages.append((final, text))
        for link in more_links(final, links):
            try:
                page_url, page_text, extra = fetch_with_fallback(link)
            except Exception:
                continue
            if page_text:
                pages.append((page_url, page_text))
            for href, anchor in extra:
                blob = (href + " " + anchor).lower()
                if not any(word in blob for word in ("ticket", "price", "tarif", "preis", "料金", "入園")):
                    continue
                absolute = urllib.parse.urljoin(page_url, href)
                if not same_site(host_of(absolute), host):
                    continue
                try:
                    nested_url, nested_text, _ = fetch_with_fallback(absolute)
                except Exception:
                    continue
                if nested_text:
                    pages.append((nested_url, nested_text))
                if len(pages) >= 8:
                    break
            if len(pages) >= 8:
                break
    except Exception as exc:
        return host, [], f"{type(exc).__name__}: {exc}"
    hits = []
    seen_quotes: set[str] = set()
    for page_url, text in pages:
        for kind, quote in quotes_from(text):
            key = quote[:160]
            if key in seen_quotes:
                continue
            seen_quotes.add(key)
            hits.append(
                {
                    "qid": row.get("qid", ""),
                    "institution": row.get("name", ""),
                    "country": row.get("country", ""),
                    "website": website,
                    "page_url": page_url,
                    "pattern": kind,
                    "quote": quote[:700],
                    "pass": "gaps",
                }
            )
    return host, hits, ""


def main() -> None:
    SEEN2.parent.mkdir(parents=True, exist_ok=True)
    sites = targets()
    print(f"gap crawl {len(sites)} hosts", flush=True)
    done = 0
    hit_rows = 0
    errors = 0
    with HITS.open("a", encoding="utf-8") as hits_file, SEEN2.open("a", encoding="utf-8") as seen_file, LOG2.open(
        "a", encoding="utf-8"
    ) as log:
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
                        print(
                            f"done {done}/{len(sites)} hits {hit_rows} errors {errors}",
                            flush=True,
                        )
    print(f"finished hits {hit_rows} errors {errors}", flush=True)


if __name__ == "__main__":
    main()
