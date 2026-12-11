"""Write admission-page excerpts and add missed family-ticket sentences."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "data" / "crawl" / "tariff_pages.jsonl"
OUT = ROOT / "data" / "admission_tariffs.csv"
QUOTES = ROOT / "data" / "family_quotes.jsonl"
QUOTES_CSV = ROOT / "data" / "family_quotes.csv"

FAMILY_WORD = re.compile(
    r"family tickets?|family pass|family admission|family \(up to|"
    r"familienkarte|familienticket|familientageskarte|familienjahreskarte|"
    r"pass famille|tarif famille|entrada familiar|"
    r"familiekaart|gezinskaart|家庭票|亲子票|家族券",
    re.I,
)


def main() -> None:
    rows = [json.loads(line) for line in SRC.read_text(encoding="utf-8").splitlines() if line.strip()]
    best: dict[str, dict] = {}
    for row in rows:
        quote = re.sub(r"\s+", " ", row["quote"]).strip()
        row["quote"] = quote
        if FAMILY_WORD.search(quote):
            row["record_type"] = "family_present"
        key = row["institution"] + "|" + row["page_url"]
        best[key] = row
    final = sorted(best.values(), key=lambda item: (item["country"], item["institution"]))
    fields = ["institution", "country", "website", "page_url", "kind", "record_type", "quote"]
    with OUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in final:
            writer.writerow({key: row.get(key, "") for key in fields})

    existing = []
    if QUOTES.exists():
        existing = [json.loads(line) for line in QUOTES.read_text(encoding="utf-8").splitlines() if line.strip()]
    seen = {(row["institution"], row["quote"][:120]) for row in existing}
    added = 0
    for row in final:
        if row["record_type"] != "family_present":
            continue
        if not FAMILY_WORD.search(row["quote"]):
            continue
        key = (row["institution"], row["quote"][:120])
        if key in seen:
            continue
        seen.add(key)
        existing.append(
            {
                "institution": row["institution"],
                "country": row["country"],
                "page_url": row["page_url"],
                "pattern": "family_term",
                "adults": "",
                "children": "",
                "price_text": "",
                "quote": row["quote"],
            }
        )
        added += 1
    QUOTES.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in existing), encoding="utf-8")
    quote_fields = ["institution", "country", "page_url", "pattern", "adults", "children", "price_text", "quote"]
    with QUOTES_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=quote_fields)
        writer.writeheader()
        writer.writerows(existing)

    from collections import Counter

    print(
        "tariffs",
        len(final),
        "institutions",
        len({r["institution"] for r in final}),
        "countries",
        len({r["country"] for r in final}),
        dict(Counter(r["record_type"] for r in final)),
    )
    print(
        "quotes",
        len(existing),
        "institutions",
        len({r["institution"] for r in existing}),
        "countries",
        len({r["country"] for r in existing}),
        "added",
        added,
    )


if __name__ == "__main__":
    main()
