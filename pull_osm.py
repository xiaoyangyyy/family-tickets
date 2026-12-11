"""Add zoo and aquarium websites from OpenStreetMap."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "directory.jsonl"
UA = "FamilyTicketResearch/0.2 (public tariff corpus)"

QUERY = """
[out:json][timeout:180];
(
  nwr["tourism"="zoo"]["website"];
  nwr["tourism"="aquarium"]["website"];
  nwr["zoo"="safari_park"]["website"];
);
out tags;
"""


def main() -> None:
    data = None
    last_error = None
    for endpoint in (
        "https://overpass.kumi.systems/api/interpreter",
        "https://overpass-api.de/api/interpreter",
        "https://overpass.private.coffee/api/interpreter",
    ):
        req = urllib.request.Request(
            endpoint,
            data=urllib.parse.urlencode({"data": QUERY}).encode(),
            headers={"User-Agent": UA, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=200) as resp:
                data = json.load(resp)
            print("endpoint", endpoint, flush=True)
            break
        except Exception as exc:
            last_error = exc
            print("failed", endpoint, type(exc).__name__, exc, flush=True)
    if data is None:
        raise last_error
    existing = set()
    hosts = set()
    for line in OUT.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        existing.add(row["website"])
        hosts.add(row["website"].split("/")[2].lower().removeprefix("www.") if "://" in row["website"] else row["website"])
    added = 0
    with OUT.open("a", encoding="utf-8") as handle:
        for el in data.get("elements", []):
            tags = el.get("tags") or {}
            website = (tags.get("website") or tags.get("contact:website") or "").strip()
            if not website:
                continue
            if website in existing:
                continue
            host = website.split("/")[2].lower().removeprefix("www.") if "://" in website else website.lower()
            if host in hosts:
                continue
            existing.add(website)
            hosts.add(host)
            handle.write(
                json.dumps(
                    {
                        "source": "osm",
                        "qid": f"osm-{el.get('type', 'n')}-{el.get('id')}",
                        "name": tags.get("name:en") or tags.get("name") or "",
                        "website": website,
                        "country": tags.get("addr:country", ""),
                        "kind": tags.get("tourism") or "zoo",
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            added += 1
    print("osm elements", len(data.get("elements", [])), "added", added)


if __name__ == "__main__":
    main()
