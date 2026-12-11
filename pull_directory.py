"""Build a directory of zoo and aquarium websites, then stop.

Family-ticket wording is collected later from those sites.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "directory.jsonl"
UA = "FamilyTicketResearch/0.2 (public tariff corpus)"


def get(url: str, data: bytes | None = None, accept: str = "*/*") -> bytes:
    req = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": UA, "Accept": accept},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        return resp.read()


def wikidata(class_id: str) -> list[dict]:
    query = f"""
    SELECT ?item ?itemLabel ?website ?countryLabel WHERE {{
      ?item wdt:P31 wd:{class_id} ;
            wdt:P856 ?website .
      OPTIONAL {{ ?item wdt:P17 ?country . }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,zh,de,fr,es". }}
    }}
    """
    url = "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(query)
    raw = get(url, accept="application/sparql-results+json")
    data = json.loads(raw)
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


def overpass() -> list[dict]:
    query = """
    [out:json][timeout:120];
    (
      nwr["tourism"="zoo"]["website"];
      nwr["tourism"="aquarium"]["website"];
    );
    out tags;
    """
    raw = get(
        "https://overpass-api.de/api/interpreter",
        data=urllib.parse.urlencode({"data": query}).encode(),
        accept="application/json",
    )
    data = json.loads(raw)
    rows = []
    for el in data.get("elements", []):
        tags = el.get("tags") or {}
        website = tags.get("website") or tags.get("contact:website") or ""
        if not website:
            continue
        rows.append(
            {
                "source": "osm",
                "qid": f"osm-{el.get('type','n')}-{el.get('id')}",
                "name": tags.get("name:en") or tags.get("name") or "",
                "website": website,
                "country": tags.get("addr:country", ""),
                "kind": tags.get("tourism", ""),
            }
        )
    return rows


def main() -> None:
    rows: list[dict] = []
    for class_id, label in (
        ("Q2282006", "aquarium"),
        ("Q2416817", "wildlife park"),
        ("Q43501", "zoo"),
    ):
        try:
            got = wikidata(class_id)
            print(f"wikidata {label}: {len(got)}", flush=True)
            rows.extend(got)
        except Exception as exc:
            print(f"wikidata {label} failed: {type(exc).__name__}: {exc}", flush=True)
    try:
        got = overpass()
        print(f"osm: {len(got)}", flush=True)
        rows.extend(got)
    except Exception as exc:
        print(f"osm failed: {type(exc).__name__}: {exc}", flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("wrote", len(rows))


if __name__ == "__main__":
    main()
