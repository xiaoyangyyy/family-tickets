"""Fetch public tariff pages once and keep a text extract for quote checks.

Reads seeds.csv. Saves data/raw/<id>.html and data/raw/<id>.txt.
Family rules are transcribed by hand from those extracts, then checked
by validate.py. This script does not guess ticket structure.
"""

from __future__ import annotations

import csv
import re
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEEDS = ROOT / "seeds.csv"
RAW = ROOT / "data" / "raw"
LOG = ROOT / "data" / "fetch_log.csv"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
PAUSE_S = 1.2
TIMEOUT_S = 25
MAX_BYTES = 2_000_000


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip += 1
        if tag in {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "br", "table"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self._skip:
            self._skip -= 1
        if tag in {"p", "li", "tr", "h1", "h2", "h3", "table"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        text = data.strip()
        if text:
            self.parts.append(text + " ")


def decode(body: bytes, charset: str | None) -> str:
    candidates: list[str] = []
    if charset:
        candidates.append(charset)
    candidates.extend(["utf-8", "utf-8-sig", "gb18030", "big5", "cp1250", "latin-1"])
    seen: set[str] = set()
    for enc in candidates:
        enc = enc.lower().strip()
        if enc in seen:
            continue
        seen.add(enc)
        try:
            return body.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", errors="replace")


def to_text(html: str) -> str:
    parser = TextExtractor()
    try:
        parser.feed(html)
        parser.close()
        text = "".join(parser.parts)
    except Exception:
        html = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
        text = re.sub(r"(?s)<[^>]+>", " ", html)
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip() + "\n"


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(SEEDS.open(encoding="utf-8")))
    log_rows = []
    for i, row in enumerate(rows):
        sid = row["id"]
        url = row["url"]
        status = ""
        final = ""
        nbytes = 0
        err = ""
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": UA,
                    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en,zh-CN;q=0.8,de;q=0.7,cs;q=0.6",
                },
            )
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
                status = str(getattr(resp, "status", 200))
                final = resp.geturl()
                charset = resp.headers.get_content_charset()
                body = resp.read(MAX_BYTES)
            html = decode(body, charset)
            text = to_text(html)
            (RAW / f"{sid}.html").write_text(html, encoding="utf-8", errors="replace")
            (RAW / f"{sid}.txt").write_text(text, encoding="utf-8")
            nbytes = len(body)
            print(f"ok  {sid} {status} {nbytes} chars={len(text)}", flush=True)
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            print(f"ERR {sid} {err}", flush=True)
        log_rows.append(
            {
                "id": sid,
                "url": url,
                "status": status,
                "bytes": nbytes,
                "final_url": final,
                "error": err,
            }
        )
        if i != len(rows) - 1:
            time.sleep(PAUSE_S)

    with LOG.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["id", "url", "status", "bytes", "final_url", "error"]
        )
        writer.writeheader()
        writer.writerows(log_rows)


if __name__ == "__main__":
    main()
