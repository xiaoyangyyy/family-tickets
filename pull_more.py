"""Append aquarium and wildlife-park websites without touching zoo rows."""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "directory.jsonl"
UA = "FamilyTicketResearch/0.2 (public tariff corpus)"

QUERY = """
SELECT ?item ?itemLabel ?website ?countryLabel WHERE {{
  ?item wdt:P31 wd:{class_id} ;
        wdt:P856 ?website .
  OPTIONAL {{ ?item wdt:P17 ?country . }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,zh,de,fr,es". }}
}}
"""


def fetch(class_id: str) -> list[dict]:
    url = "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(
        QUERY.format(class_id=class_id)
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": UA, "Accept": "application/sparql-results+json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    rows = []
    for b in data["results"]["bindings"]:
        rows.append(
            {
                "source": "wikidata",
                "qid": b["item"]["value"].rsplit("/", 1)[-1],
                "name": b.get("itemLabel", {}).get("value", ""),
                "website": b["website"]["value"],
                "country": b.get("countryLabel", {}).get("value", ""),
                "kind": class_id,
            }
        )
    return rows


def main() -> None:
    existing = {
        json.loads(line)["website"]
        for line in OUT.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    added = 0
    with OUT.open("a", encoding="utf-8") as handle:
        for index, class_id in enumerate(("Q2281788", "Q1711697", "Q642682")):
            if index:
                time.sleep(65)
            rows = fetch(class_id)
            print(class_id, len(rows), flush=True)
            for row in rows:
                if row["website"] in existing:
                    continue
                existing.add(row["website"])
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                added += 1
    print("added", added)


if __name__ == "__main__":
    main()
