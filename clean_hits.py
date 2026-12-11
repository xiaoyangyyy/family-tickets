"""Deduplicate crawled quotes into one row per distinct passage.

Keeps a passage when it states a headcount or a family price.
The quote is the fetched sentence, not a rewritten rule.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HITS = ROOT / "data" / "crawl" / "hits.jsonl"
OUT_JSONL = ROOT / "data" / "family_quotes.jsonl"
OUT_CSV = ROOT / "data" / "family_quotes.csv"

HEAD = re.compile(
    r"(\d+)\s*adults?.{0,40}?(?:up to\s*)?(\d+)\s*child|"
    r"(\d+)\s*erwachsen\w*.{0,40}?(?:bis zu\s*)?(\d+)\s*kind|"
    r"(\d+)\s*adultes?.{0,40}?(\d+)\s*enfant|"
    r"(\d+)\s*adultos?.{0,40}?(\d+)\s*(?:niñ|crian)|"
    r"(\d+)大\s*(\d+)小|"
    r"(\d+)\s*Erw\..{0,20}?(\d+)\s*eigenes Kind",
    re.I,
)
PRICE = re.compile(
    r"(?:€|EUR|£|\$|CHF|Kč|PLN|AUD|NZD|USD)\s?\d[\d\s.,]*|\d[\d\s.]*,\d{2}\s?€|\d+\s?(?:€|£)",
    re.I,
)


def keep(quote: str) -> bool:
    if HEAD.search(quote):
        return True
    if re.search(
        r"\d+\s*(?:adulti|volwassen|vuxna|voksne|aikuist|dorosł)\w*.{0,40}\d+\s*(?:bambin|kind|barn|b[øo]rn|last|dzie)",
        quote,
        re.I,
    ):
        return True
    explicit = re.search(
        r"family tickets?|family pass|family admission|family membership|mini[- ]group|"
        r"familienkarte|familienticket|familientageskarte|familienjahreskarte|"
        r"pass famille|tarif famille|billet famille|forfait famille|"
        r"entrada familiar|tarifa familiar|ingreso familiar|"
        r"biglietto famiglia|biglietto familiare|"
        r"familiekaart|gezinskaart|gezinsticket|familjebiljett|perhelippu|"
        r"eigenes kind|eigenen kindern|eltern mit kindern|geschwister|"
        r"家庭票|亲子票|家庭年卡|親子票|"
        r"ファミリー券|家族券|家族チケット|家族料金|"
        r"familieticket|familiebillet|bilet rodzinny|rodinn\w+ vstup|"
        r"bilhete fam[ií]lia|entrada fam[ií]lia|가족권",
        quote,
        re.I,
    )
    if not explicit or not re.search(r"\d", quote):
        return False
    priced = re.search(
        r"€|£|\$|CHF|SEK|NOK|DKK|PLN|CZK|Kč|円|元|₩|R\\$|kr\\.?|zł",
        quote,
        re.I,
    )
    return bool(priced or HEAD.search(quote))


def pairs(match: re.Match | None) -> tuple[str, str] | None:
    if match is None:
        return None
    groups = [g for g in match.groups() if g]
    if len(groups) >= 2:
        return groups[0], groups[1]
    return None


def main() -> None:
    rows = [json.loads(line) for line in HITS.read_text(encoding="utf-8").splitlines() if line.strip()]
    best: dict[tuple[str, str], dict] = {}
    for row in rows:
        quote = re.sub(r"\s+", " ", row["quote"]).strip()
        if not keep(quote):
            continue
        key = (row["institution"], quote[:140])
        current = best.get(key)
        if current is None or len(quote) > len(current["quote"]):
            parsed = pairs(HEAD.search(quote)) if HEAD.search(quote) else None
            price = PRICE.search(quote)
            best[key] = {
                "institution": row["institution"],
                "country": row["country"],
                "page_url": row["page_url"],
                "pattern": row["pattern"],
                "adults": parsed[0] if parsed else "",
                "children": parsed[1] if parsed else "",
                "price_text": price.group(0).strip() if price else "",
                "quote": quote,
            }
    # Drop a quote when a longer quote from the same institution contains it.
    kept = list(best.values())
    kept.sort(key=lambda item: (item["country"], item["institution"], item["page_url"]))
    dropped: set[int] = set()
    by_inst: dict[str, list[int]] = {}
    for index, row in enumerate(kept):
        by_inst.setdefault(row["institution"], []).append(index)
    for indexes in by_inst.values():
        for i in indexes:
            for j in indexes:
                if i == j or i in dropped:
                    continue
                if kept[i]["quote"] in kept[j]["quote"] and len(kept[j]["quote"]) > len(kept[i]["quote"]) + 40:
                    dropped.add(i)
    final = [row for index, row in enumerate(kept) if index not in dropped]
    OUT_JSONL.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in final),
        encoding="utf-8",
    )
    fields = ["institution", "country", "page_url", "pattern", "adults", "children", "price_text", "quote"]
    with OUT_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(final)
    print(
        f"rows {len(final)} institutions {len({r['institution'] for r in final})} "
        f"countries {len({r['country'] for r in final})} "
        f"parsed {sum(1 for r in final if r['adults'])}"
    )


if __name__ == "__main__":
    main()
