"""Turn hand-coded tariff rows into JSONL and CSV.

Every quote must occur in the fetched text extract. Prices and kinship
flags are copied from those pages, not inferred from resellers.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
OUT_JSONL = ROOT / "data" / "family_tickets.jsonl"
OUT_CSV = ROOT / "data" / "family_tickets.csv"
RETRIEVED = "2026-12-11"

FIELDS = [
    "record_id",
    "source_id",
    "institution",
    "institution_type",
    "city",
    "country",
    "country_code",
    "continent",
    "record_type",
    "product_name",
    "product_term",
    "price_amount",
    "price_currency",
    "price_channel",
    "price_text",
    "min_adults",
    "max_adults",
    "min_children",
    "max_children",
    "child_age_min",
    "child_age_max",
    "age_bound_note",
    "extra_child_rule",
    "must_be_related",
    "accompanied_by",
    "must_enter_together",
    "names_on_ticket",
    "source_url",
    "source_language",
    "retrieved_on",
    "quote",
    "kinship_quote",
    "age_quote",
    "notes",
]


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def load_seeds() -> dict[str, dict[str, str]]:
    with (ROOT / "seeds.csv").open(encoding="utf-8", newline="") as handle:
        return {row["id"]: row for row in csv.DictReader(handle)}


def row(source_id: str, seeds: dict[str, dict[str, str]], **fields):
    seed = seeds[source_id]
    base = {key: None for key in FIELDS}
    base.update(
        {
            "source_id": source_id,
            "institution": seed["institution"],
            "institution_type": seed["institution_type"],
            "city": seed["city"],
            "country": seed["country"],
            "country_code": seed["country_code"],
            "continent": seed["continent"],
            "source_url": seed["url"],
            "retrieved_on": RETRIEVED,
            "must_be_related": "unstated",
            "accompanied_by": "unstated",
            "must_enter_together": "unstated",
            "names_on_ticket": "unstated",
        }
    )
    base.update(fields)
    return base


def build(seeds: dict[str, dict[str, str]]) -> list[dict]:
    records: list[dict] = []

    def add(**fields):
        records.append(row(seeds=seeds, **fields))

    for adults_children, gate, online, flexi in (
        ("2 adults + 2 children", "75.00", "62.50", "66.50"),
        ("2 adults + 3 children", "80.00", "64.00", "68.50"),
        ("2 adults + 4 children", "84.00", "67.00", "72.00"),
    ):
        n_children = int(adults_children.split("+")[1].split()[0])
        add(
            record_id=f"dublin-zoo-{n_children}c",
            source_id="dublin-zoo",
            record_type="family_bundle",
            product_name=adults_children,
            product_term="day",
            price_amount=gate,
            price_currency="EUR",
            price_channel="gate",
            price_text=f"gate €{gate}; online day €{online}; online flexi €{flexi}",
            min_adults=2,
            max_adults=2,
            min_children=n_children,
            max_children=n_children,
            child_age_min="3",
            child_age_max="15",
            age_bound_note="between, inclusivity not defined",
            accompanied_by="any_adult",
            source_language="en",
            quote=adults_children,
            age_quote="Child between 3-15 years",
            kinship_quote="All children must be accompanied by an adult.",
            notes="No one-adult family product on this tariff. Age band is the child ticket on the same page.",
        )

    for source_id, place in (
        ("taronga-sydney", "sydney"),
        ("taronga-dubbo", "dubbo"),
    ):
        for name, adults, children, gate, online in (
            ("2 Adults and 2 Children", 2, 2, "162.00", "144.00"),
            ("2 Adults and 1 Child", 2, 1, "132.30", "117.60"),
            ("1 Adult and 2 Children", 1, 2, "110.70", "98.40"),
        ):
            label = name.replace(" and ", "-").replace(" ", "-").lower()
            quote = name
            if source_id == "taronga-dubbo":
                quote = {
                    "2 Adults and 2 Children": "2 Adults + 2 Children",
                    "2 Adults and 1 Child": "2 Adults + 1 Child",
                    "1 Adult and 2 Children": "1 Adult + 2 Children",
                }[name]
            add(
                record_id=f"{place}-{label}",
                source_id=source_id,
                record_type="family_bundle",
                product_name=quote,
                product_term="day",
                price_amount=gate,
                price_currency="AUD",
                price_channel="gate",
                price_text=f"gate ${gate}; online from ${online}",
                min_adults=adults,
                max_adults=adults,
                min_children=children,
                max_children=children,
                child_age_min="4",
                child_age_max="15",
                extra_child_rule="Extra Child with Family" if source_id == "taronga-sydney" else None,
                source_language="en",
                quote=quote,
                age_quote="Child (4-15 years)",
                notes="Infant under 4 is free and is not one of the counted children. Sydney also lists an extra adult at $51.30 and an extra child at $29.70.",
            )

    add(
        record_id="leipzig-day",
        source_id="zoo-leipzig",
        record_type="family_bundle",
        product_name="Familie Tageskarte",
        product_term="day",
        price_amount="70",
        price_currency="EUR",
        price_channel="gate",
        price_text="70 EUR summer gate (21 Mar–31 Oct); 60 EUR winter gate",
        min_adults=2,
        max_adults=2,
        min_children=None,
        max_children=4,
        child_age_min="6",
        child_age_max="16",
        extra_child_rule="jedes weitere Kind: 50% der Kinderkarte",
        source_language="de",
        quote="2 Erwachsene und max. 4 Kinder im Alter von 6-16 Jahren; jedes weitere Kind: 50% der Kinderkarte (Normalpreis)",
        age_quote="Kinder unter 6 Jahren",
        notes="Under 6 free. Extra children beyond 4 need proof at the day desk: gegen Vorlage eines Nachweises.",
        kinship_quote="Familien mit mehr als 4 Kindern erhalten zusätzliche Kinder-, Tages- oder Jahreskarten zu 50 % des Normalpreises an der Tageskasse gegen Vorlage eines Nachweises.",
    )
    add(
        record_id="leipzig-annual",
        source_id="zoo-leipzig",
        record_type="family_bundle",
        product_name="Familienjahreskarte",
        product_term="annual",
        price_amount="251",
        price_currency="EUR",
        price_channel="online",
        price_text="251 EUR online",
        min_adults=2,
        max_adults=2,
        max_children=4,
        child_age_min="6",
        child_age_max="16",
        source_language="de",
        quote="2 Erwachsene und max. 4 Kinder im Alter von 6-16 Jahren; jedes weitere Kind: 50% der Kinderkarte (Normalpreis) 251,- € Onlineticket",
        kinship_quote="Für alle im Antrag enthaltenen Kinder muss die Unterschrift des/der Sorgeberechtigten vorliegen.",
        notes="Annual card requires the signature of the person with parental responsibility for every child named on the application. The card cannot be sold on to a third person.",
    )

    add(
        record_id="dresden-two-adult",
        source_id="zoo-dresden",
        record_type="family_bundle",
        product_name="Familie (2 Erwachsene mit bis zu 3 Kindern)",
        product_term="day",
        price_currency="EUR",
        price_channel="unstated",
        price_text="table lists several euro amounts; column alignment was lost in text extraction, so no single price is stored",
        min_adults=2,
        max_adults=2,
        max_children=3,
        child_age_min="3",
        child_age_max="16",
        source_language="de",
        quote="(2 Erwachsene mit bis zu 3 Kindern)",
        age_quote="Kinder (3-16 Jahre)",
        notes="Under 3 free. A separate one-adult product exists. Children under 10 may enter only with an adult; ages 10–12 need a guardian's consent; from 12 they may enter alone.",
        kinship_quote="Kinder unter 10 Jahre dürfen nur in Begleitung eines Erwachsenen in den Zoo.",
        accompanied_by="any_adult",
    )
    add(
        record_id="dresden-one-adult",
        source_id="zoo-dresden",
        record_type="family_bundle",
        product_name="kleine Familie (1 Erwachsener mit bis zu 3 Kindern)",
        product_term="day",
        price_currency="EUR",
        price_channel="unstated",
        price_text="table lists several euro amounts; column alignment was lost in text extraction, so no single price is stored",
        min_adults=1,
        max_adults=1,
        max_children=3,
        child_age_min="3",
        child_age_max="16",
        source_language="de",
        quote="(1 Erwachsener mit bis zu 3 Kindern)",
        age_quote="Kinder (3-16 Jahre)",
        notes="Explicit one-adult family product, priced apart from the two-adult family ticket.",
    )

    for term, price, channel in (("day", "49.00", "gate"), ("annual", "140.00", "gate")):
        add(
            record_id=f"krefeld-{term}",
            source_id="zoo-krefeld",
            record_type="family_bundle",
            product_name="Familienkarte",
            product_term=term,
            price_amount=price,
            price_currency="EUR",
            price_channel=channel,
            price_text=f"{price} EUR" + (" including ArtenschutzEuro" if term == "day" else ""),
            min_adults=2,
            max_adults=2,
            max_children=4,
            child_age_min="3",
            child_age_max="17",
            must_be_related="yes",
            accompanied_by="parent",
            source_language="de",
            quote="2 Erwachsene + bis zu 4 eigene Kinder von 3 - 17 Jahre",
            kinship_quote="2 Erwachsene + bis zu 4 eigene Kinder von 3 - 17 Jahre",
            notes="eigene Kinder: the children must be the adults' own. Under 3 free.",
        )

    add(
        record_id="eberswalde-day",
        source_id="zoo-eberswalde",
        record_type="family_bundle",
        product_name="Familienticket",
        product_term="day",
        price_amount="35.00",
        price_currency="EUR",
        price_channel="gate",
        price_text="EUR 35,00",
        min_adults=2,
        max_adults=2,
        max_children=4,
        child_age_min="4",
        child_age_max="17",
        source_language="de",
        quote="(2 Erwachsene mit bis zu 4 Kindern) EUR 35,00",
        age_quote="Kind/Schüler (4\u201317 Jahre) EUR 7,00",
        notes="Children 0–3 free. The naming rule applies to the annual ticket, not this day ticket.",
    )
    add(
        record_id="eberswalde-annual",
        source_id="zoo-eberswalde",
        record_type="family_bundle",
        product_name="Familienjahresticket",
        product_term="annual",
        price_amount="98.00",
        price_currency="EUR",
        price_channel="gate",
        price_text="EUR 98,00",
        min_adults=2,
        max_adults=2,
        max_children=4,
        child_age_min="4",
        child_age_max="17",
        names_on_ticket="yes",
        source_language="de",
        quote="(2 Erwachsene mit bis zu 4 Kindern)*** EUR 98,00",
        kinship_quote="Die Erwachsenen sind namentlich zu benennen.",
        age_quote="Kind/Schüler (4\u201317 Jahre) EUR 25,00",
        notes="The two adults must be named. The page does not say they must be the children's parents.",
    )

    add(
        record_id="hagenbeck-2a2c",
        source_id="hagenbeck",
        record_type="family_bundle",
        product_name="Family 1 (2 adults + 2 children)",
        product_term="day",
        price_currency="EUR",
        price_channel="unstated",
        price_text="composition is on the product page; the 25 EUR figure on the same page is the adult single in the selector, not stored as the family price",
        min_adults=2,
        max_adults=2,
        min_children=2,
        max_children=2,
        child_age_min="4",
        child_age_max="16",
        source_language="en",
        quote="2 adults and 2 children (aged 4\u201316)",
        age_quote="Children under 4 get free entry.",
        notes="Only this one family composition was on the fetched product page.",
    )

    add(
        record_id="duisburg-day",
        source_id="zoo-duisburg",
        record_type="family_bundle",
        product_name="Familien-Tageskarte",
        product_term="day",
        price_amount="49.50",
        price_currency="EUR",
        price_channel="online",
        price_text="49.50 EUR for the first adult; second adult and the included child are 0.00 on the same product; each additional sibling child 10.50 EUR, maximum 2",
        min_adults=2,
        max_adults=2,
        min_children=1,
        max_children=1,
        child_age_min="3",
        child_age_max="17",
        extra_child_rule="zusätzlichem Geschwisterkind (max. 2 Kinder) at 10.50 EUR",
        source_language="de",
        quote="In der Familientageskarte sind zwei Erwachsene und ein Kind enthalten.",
        kinship_quote="Familien-Tageskarte je zusätzlichem Geschwisterkind (max. 2 Kinder)",
        age_quote="Kinder-Tageskarte (im Alter von 3 bis 17 Jahren)",
        notes="The included child is not described as one's own. Additional children must be siblings (Geschwisterkind). Under 3 is a free child ticket.",
    )

    budapest_day = [
        ("1+1", "9100", 1, 1, 1, 1, "1 adult with 1 child (2-18 years)"),
        ("1+2", "12400", 1, 1, 2, 2, "1 adult with 2 children (2-18 years)"),
        ("1+3", "15400", 1, 1, 3, 3, "1 adult with 3 children (2-18 years)"),
        ("1+4", "18200", 1, 1, 4, 4, "1 adult with 4 children (2-18 years)"),
        ("2+1", "14400", 2, 2, 1, 1, "2 adults with 1 child (2-18 years)"),
        ("2+2", "17500", 2, 2, 2, 2, "2 adults with 2 children (2-18 years)"),
        ("2+3", "20300", 2, 2, 3, 3, "2 adults with 3 children (2-18 years)"),
        ("2+4", "22900", 2, 2, 4, 4, "2 adults with 4 children (2-18 years)"),
    ]
    for code, price, min_a, max_a, min_c, max_c, quote in budapest_day:
        add(
            record_id=f"budapest-day-{code}",
            source_id="budapest-zoo",
            record_type="family_bundle",
            product_name=f"Family ticket {code}",
            product_term="day",
            price_amount=price,
            price_currency="HUF",
            price_channel="online",
            price_text=quote,
            min_adults=min_a,
            max_adults=max_a,
            min_children=min_c,
            max_children=max_c,
            child_age_min="2",
            child_age_max="18",
            source_language="en",
            quote=quote,
            notes="Day tickets state headcount only. Children under 14 need adult supervision. Under 2 is a separate baby rule for pass holders.",
            kinship_quote="Children under 14 years can not enter the Zoo without adult supervision.",
            accompanied_by="any_adult",
        )

    budapest_year = [
        ("1+1", "27800", 1, 1, "for 1 adult and 1 child (2-18 years)", None, "unstated", "unstated"),
        ("1+2", "37800", 1, 2, "for 1 adult and 2 children (2-18 years)", "It can be used in the presence of the adult and at least one of his children.", "yes", "parent"),
        ("1+3", "47000", 1, 3, "for 1 adult and 3 children (2-18 years)", "It can be used in the presence of the adult and at least one of his children.", "yes", "parent"),
        ("1+4", "55500", 1, 4, "for 1 adult and 4 children (2-18 years)", "It can be used in the presence of the adult and at least one of his children.", "yes", "parent"),
        ("2+1", "43900", 2, 1, "for 2 adults and 1 child (2-18 years)", "It can be used in the presence at least of one of the adults and of his child.", "yes", "parent"),
        ("2+2", "53400", 2, 2, "for 2 adults and 2 children (2-18 years)", "It can be used in the presence at least of one of the adults and one of their children.", "yes", "parent"),
        ("2+3", "61900", 2, 3, "for 2 adults and 3 children (2-18 years)", "It can be used in the presence at least of one of the adults and one of their children.", "yes", "parent"),
        ("2+4", "69800", 2, 4, "for 2 adults and 4 children (2-18 years)", "It can be used in the presence at least of one of the adults and one of their children.", "yes", "parent"),
    ]
    for code, price, adults, children, quote, kinship, related, accompanied in budapest_year:
        add(
            record_id=f"budapest-annual-{code}",
            source_id="budapest-zoo",
            record_type="family_bundle",
            product_name=f"Family pass {code}",
            product_term="annual",
            price_amount=price,
            price_currency="HUF",
            price_channel="gate",
            price_text=f"{price} HUF",
            min_adults=adults,
            max_adults=adults,
            min_children=children,
            max_children=children,
            child_age_min="2",
            child_age_max="18",
            must_be_related=related,
            accompanied_by=accompanied,
            names_on_ticket="yes",
            source_language="en",
            quote=quote,
            kinship_quote=kinship,
            notes="Passes are not transferable. The English page uses 'his children' for one-adult passes and 'their children' for two-adult passes. The 1+1 pass does not repeat that sentence.",
        )
    add(
        record_id="budapest-child-attendant",
        source_id="budapest-zoo",
        record_type="accompanied_child",
        product_name="Child + attendant pass",
        product_term="annual",
        price_amount="32300",
        price_currency="HUF",
        price_channel="gate",
        price_text="32 300 HUF",
        min_adults=1,
        max_adults=1,
        min_children=1,
        max_children=1,
        must_be_related="yes",
        accompanied_by="family_member",
        names_on_ticket="yes",
        source_language="en",
        quote="This pass contains only the photo of the child and hence the child can be accompanied by any adult family member, even by different family members each time.",
        kinship_quote="any adult family member, even by different family members each time",
        notes="The child owns the pass. The accompanying adult must be a family member but need not be the same person each visit.",
    )

    add(
        record_id="praha-day",
        source_id="zoo-praha",
        record_type="family_bundle",
        product_name="Rodiny",
        product_term="day",
        price_amount="1000",
        price_currency="CZK",
        price_channel="gate",
        price_text="1 000 Kč at the till / 850 Kč e-ticket",
        min_adults=2,
        max_adults=2,
        max_children=4,
        child_age_min="3",
        child_age_max="15",
        age_bound_note="from the birthday stated, until the day before the upper birthday",
        extra_child_rule="každé další dítě za plnohodnotné vstupné",
        accompanied_by="any_adult",
        source_language="cs",
        quote="Rodiny (2 dospělí + až 4 děti od 3 do 15 let**, každé další dítě za plnohodnotné vstupné)",
        age_quote="Ode dne dosažení uvedeného věku / do dne předcházejícího dni dosažení uvedeného věku.",
        kinship_quote="Děti do 15 let do zoo nemohou bez doprovodu dospělé osoby.",
        notes="Under 3 (stated as 2.99 years) free. Further children pay the full child fare. The page does not require the adults to be the parents.",
    )
    add(
        record_id="praha-annual",
        source_id="zoo-praha",
        record_type="family_bundle",
        product_name="Roční vstupenka rodinná",
        product_term="annual",
        price_amount="4000",
        price_currency="CZK",
        price_channel="gate",
        price_text="4 000 Kč for 48 entries a year, at most 6 people a day",
        min_adults=2,
        max_adults=2,
        max_children=4,
        child_age_min="3",
        child_age_max="15",
        age_bound_note="from the birthday stated, until the day before the upper birthday",
        names_on_ticket="yes",
        source_language="cs",
        quote="4 000 Kč (48 vstupů za rok – max. 6 osob denně, tj. 2 dospělí + až 4 děti od 3 do 15 let**, každé další dítě za plnohodnotné vstupné)",
        kinship_quote="Roční vstupenka (permanentka) do Zoo Praha je vystavena na jméno a je nepřenosná.",
        age_quote="Ode dne dosažení uvedeného věku / do dne předcházejícího dni dosažení uvedeného věku.",
        notes="Named and non-transferable. That is an identity rule, not a statement that the adults are the parents.",
    )

    for code, price, children, max_children in (
        ("plus1", "718", 1, 1),
        ("plus2", "780", 2, 2),
        ("plus3", "842", 3, None),
    ):
        add(
            record_id=f"jerusalem-couple-{code}",
            source_id="jerusalem-zoo",
            record_type="family_bundle",
            product_name=f"Couple + {code[-1] if code != 'plus3' else '3 or more'}",
            product_term="annual",
            price_amount=price,
            price_currency="ILS",
            price_channel="gate",
            price_text=f"₪{price}",
            min_adults=2,
            max_adults=2,
            min_children=children,
            max_children=max_children,
            child_age_min="3",
            child_age_max="18",
            must_be_related="yes",
            accompanied_by="parent",
            names_on_ticket="yes",
            source_language="en",
            quote={"plus1": "Couple + 1", "plus2": "Couple + 2", "plus3": "Couple + 3 or more"}[code],
            kinship_quote="A family membership covers two parents and their children ages 3 – 18.",
            age_quote="A family membership covers two parents and their children ages 3 – 18.",
            notes="Purchase requires the ID-card addendum listing address and family members. A grandparent can replace one or two parents on a three-generation membership. Not sold on Shabbat or holidays.",
        )
    for code, price, children, max_children, quote in (
        ("1", "515", 1, 1, "Parent and one child"),
        ("2", "665", 2, 2, "Parent and two children"),
        ("3", "735", 3, None, "Parent and three or more children (Summer special!)"),
    ):
        add(
            record_id=f"jerusalem-single-{code}",
            source_id="jerusalem-zoo",
            record_type="family_bundle",
            product_name=quote,
            product_term="annual",
            price_amount=price,
            price_currency="ILS",
            price_channel="gate",
            price_text=f"₪{price}",
            min_adults=1,
            max_adults=1,
            min_children=children,
            max_children=max_children,
            child_age_min="3",
            child_age_max="18",
            must_be_related="yes",
            accompanied_by="parent",
            names_on_ticket="yes",
            source_language="en",
            quote=quote,
            kinship_quote="Annual membership prices for single-parent families (upon presentation of ID attachment)",
            age_quote="A family membership covers two parents and their children ages 3 – 18.",
            notes="Single-parent price is a separate list and requires the ID attachment. The 3–18 age sentence is the general family-membership rule on the same page.",
        )
    add(
        record_id="jerusalem-single-under3",
        source_id="jerusalem-zoo",
        record_type="family_bundle",
        product_name="Parent + child (under age 3)",
        product_term="annual",
        price_amount="275",
        price_currency="ILS",
        price_channel="gate",
        price_text="₪275",
        min_adults=1,
        max_adults=1,
        min_children=1,
        max_children=1,
        child_age_max="3",
        age_bound_note="under 3",
        must_be_related="yes",
        accompanied_by="parent",
        names_on_ticket="yes",
        source_language="en",
        quote="Parent + child (under age 3)",
        kinship_quote="Annual membership prices for single-parent families (upon presentation of ID attachment)",
        notes="Separate from the 3–18 family membership.",
    )

    add(
        record_id="lner-family-single",
        source_id="lner",
        record_type="family_bundle",
        product_name="Family Single",
        product_term="single_journey",
        price_currency="GBP",
        price_channel="from",
        price_text="from £30 each way; the fare depends on the route",
        min_adults=1,
        max_adults=2,
        min_children=1,
        max_children=4,
        child_age_min="5",
        child_age_max="15",
        age_bound_note="inclusive",
        must_be_related="no",
        accompanied_by="any_adult",
        must_enter_together="yes",
        source_language="en",
        quote="A family is defined as being between a minimum of 1 adult and 1 child (aged 5-15 years old inclusive) up to a maximum of 2 adults and 4 children (aged 5-15 years old inclusive).",
        kinship_quote="By the way, you don\u2019t all need to be related!",
        age_quote="aged 5-15 years old inclusive",
        notes="Under-5s can travel free with a fare-paying passenger but are not guaranteed a seat unless counted in the family group. The whole group must travel together on the reserved trains.",
    )
    add(
        record_id="irish-rail-family",
        source_id="irish-rail",
        record_type="family_bundle",
        product_name="Family Rail Ticket",
        product_term="return",
        price_currency="EUR",
        price_channel="variable",
        price_text="fare product; no flat price on the page",
        min_adults=1,
        max_adults=2,
        min_children=1,
        max_children=4,
        child_age_min="5",
        child_age_max="18",
        source_language="en",
        quote="Family tickets are valid for a return journey for 1-2 adults and up to 4 children from 5-18 years old.",
        kinship_quote="At least 1 adult and 1 child must travel on Family Rail Tickets. A max of 2 adults and 4 children can travel on this ticket type.",
        notes="Intercity only, not the Dublin commuter zone. Children under 5 travel free. The page does not say the group must be related.",
    )
    add(
        record_id="tfw-family-single",
        source_id="national-rail-fya",
        record_type="family_bundle",
        product_name="Transport for Wales Family Ticket (Single)",
        product_term="single_journey",
        price_currency="GBP",
        price_channel="variable",
        price_text="one adult single fare, up to 4 children added at no extra cost",
        max_adults=2,
        max_children=4,
        must_enter_together="yes",
        source_language="en",
        quote="Transport for Wales Family Tickets allow up to 2 adults and 4 children to travel together, the adult will be charged the equivalent cost of the available single fare with up to 4 children then added at no extra cost.",
        kinship_quote="All members of the family group must travel together at all times to validate the product.",
        notes="National Rail ticket code FYA and related codes. No age band and no kinship test on this page. Minimum group size is not stated.",
    )

    add(
        record_id="cite-du-train-pass",
        source_id="cite-du-train",
        record_type="family_bundle",
        product_name="Pass Famille",
        product_term="day",
        price_amount="48",
        price_currency="EUR",
        price_channel="gate",
        price_text="48€ for 4 people",
        max_adults=2,
        child_age_min="4",
        child_age_max="17",
        source_language="fr",
        quote="(2 adultes maximum, enfants de 4 à 17 ans)",
        age_quote="de 4 à 17 ans inclus",
        notes="Valid for 4 people with at most 2 adults. The inclusivity phrase sits on the child tariff line of the same page. Full adult fare is from age 18.",
    )

    add(
        record_id="motat-day",
        source_id="motat",
        record_type="family_bundle",
        product_name="General Admission Family Ticket",
        product_term="day",
        price_currency="NZD",
        price_channel="unstated",
        price_text="price is not on this terms page",
        max_adults=2,
        max_children=4,
        child_age_min="5",
        child_age_max="15",
        source_language="en",
        quote="One General Admission Family Ticket purchased entitles up to two adults and four children entry to MOTAT on a single occasion.",
        age_quote="a person aged 5-15 years of age is classed as a child",
        notes="On this ticket an adult is 16 or older. Age 4 and under has free entry. No price and no kinship test on the terms page.",
    )
    add(
        record_id="motat-annual",
        source_id="motat",
        record_type="family_bundle",
        product_name="MOTAT Mates Family Pass",
        product_term="annual",
        price_currency="NZD",
        price_channel="unstated",
        price_text="price is not on this terms page",
        min_adults=2,
        max_adults=2,
        max_children=4,
        child_age_min="5",
        child_age_max="16",
        source_language="en",
        quote="MOTAT Mates Family Pass, which is valid for two adults and up to four children aged 5-16 years old",
        notes="The annual family pass counts children as 5–16, one year older than the day-ticket child band of 5–15.",
    )
    add(
        record_id="motat-child-flexi",
        source_id="motat",
        record_type="accompanied_child",
        product_name="MOTAT Mates Child Flexi Pass",
        product_term="annual",
        price_currency="NZD",
        price_channel="unstated",
        price_text="price is not on this terms page",
        min_adults=1,
        max_adults=1,
        min_children=1,
        max_children=1,
        child_age_max="17",
        age_bound_note="under 17",
        must_be_related="no",
        accompanied_by="supervising_adult",
        source_language="en",
        quote="MOTAT Mates Child Flexi Pass, which is valid for one child under 17 years of age and any accompanying parent, guardian or supervising adult.",
        kinship_quote="any accompanying parent, guardian or supervising adult",
        notes="The adult does not have to be a parent. A supervising adult qualifies.",
    )

    add(
        record_id="art-zoo-2a2c",
        source_id="art-zoo",
        record_type="family_bundle",
        product_name="Family Ticket (2 adults + 2 children)",
        product_term="day",
        price_amount="50",
        price_currency="EUR",
        price_channel="gate",
        price_text="€ 50",
        min_adults=2,
        max_adults=2,
        min_children=2,
        max_children=2,
        child_age_min="6",
        child_age_max="17",
        source_language="en",
        quote="Family Ticket (2 adults + 2 children)",
        age_quote="Children (6 to 17 y/o)",
        notes="Children up to 6 enter free. The family line does not repeat the age band; it is the child price on the same list. Adult is 18+.",
    )

    for code, price, adults, children in (("2a1c", "1488", 2, 1), ("2a2c", "1688", 2, 2)):
        add(
            record_id=f"shanghai-wild-{code}",
            source_id="shanghai-wild",
            record_type="family_bundle",
            product_name=f"家庭年卡（{adults}大{children}小）",
            product_term="annual",
            price_amount=price,
            price_currency="CNY",
            price_channel="gate",
            price_text=f"{price} 元，2026年3月1日起",
            min_adults=adults,
            max_adults=adults,
            min_children=children,
            max_children=children,
            source_language="zh",
            quote=f"家庭年卡（ {adults}大{children}小）",
            notes="The notice defines day-ticket concessions (free at 6周岁含 or 1.3 metres) but does not say that this is who counts as 小 on the annual card. Age is left empty. Effective 1 March 2026.",
        )

    # Pages whose published tariff has no family bundle.
    add(
        record_id="auckland-no-bundle",
        source_id="auckland-zoo",
        record_type="no_bundle",
        product_name="general admission",
        product_term="day",
        price_currency="NZD",
        price_channel="online",
        price_text="group discount instead of a family price: 10% for 3 paid tickets, 15% for 4, 20% for 5+",
        source_language="en",
        must_be_related="no",
        quote="we don\u2019t provide bundles or families, but give a discount if you\u2019re visiting in a group. For 3 paid tickets, you get a 10% discount, four tickets, a 15% discount and 5+ is a 20% discount.",
        kinship_quote="All children 14 and under must be accompanied by an adult.",
        accompanied_by="any_adult",
        age_quote="A flexible peak ticket is $29/adult and $16.50/child (4-14 years)",
        child_age_min="4",
        child_age_max="14",
        notes="Explicit refusal of a family category. The discount depends on how many tickets you buy, not on who is related to whom.",
    )
    add(
        record_id="ueno-no-bundle",
        source_id="ueno",
        record_type="no_bundle",
        product_name="個人入園料",
        product_term="day",
        price_amount="600",
        price_currency="JPY",
        price_channel="gate",
        price_text="一般 600円; 中学生 200円; 小学6年生まで 無料; 65歳以上 300円",
        source_language="ja",
        quote="小学6年生まで",
        age_quote="中学生",
        notes="Full individual tariff for April 2026–March 2027. No family product. Tokyo resident or Tokyo-enrolled junior-high students are free. Elementary age and below is free without a kinship test on this page.",
    )
    add(
        record_id="bronx-no-bundle",
        source_id="bronx-zoo",
        record_type="no_bundle",
        product_name="Bronx Zoo Admission",
        product_term="day",
        price_amount="28.95",
        price_currency="USD",
        price_channel="gate",
        price_text="winter season through 25 March 2027: adult $28.95, child 3–12 $20.95, age 2 and under free",
        child_age_min="3",
        child_age_max="12",
        source_language="en",
        quote="Adult (13 & over) $28.95",
        age_quote="Child (3 - 12) $20.95",
        notes="This rates table has no family bundle. Adult begins at 13.",
    )
    add(
        record_id="chester-no-bundle",
        source_id="chester-zoo",
        record_type="no_bundle",
        product_name="online ticket",
        product_term="day",
        price_currency="GBP",
        price_channel="online",
        price_text="online with 10% donation: adult value £25 / standard £38; child 3–15 value £25 / standard £28",
        child_age_min="3",
        child_age_max="15",
        source_language="en",
        quote="Adult (16+) £25.00 £38.00",
        age_quote="Child (3-15) £25.00 £28.00",
        notes="The published online and gate tables list person categories only. No family bundle on this page.",
    )
    add(
        record_id="melbourne-no-bundle",
        source_id="melbourne-zoo",
        record_type="no_bundle",
        product_name="single day entry",
        product_term="day",
        price_currency="AUD",
        price_channel="from",
        price_text="adult from $58; weekdays child 4–15 from $29; children free on weekends, holidays, and under 4 on weekdays",
        child_age_min="4",
        child_age_max="15",
        source_language="en",
        quote="Weekdays: 0-3 years FREE. 4-15 years from $29.00.",
        kinship_quote="FREE weekends & holidays",
        notes="Booking page shows per-person prices. It does not list a family bundle. Children are free on Victorian school holidays and public holidays.",
    )
    add(
        record_id="beijing-no-bundle",
        source_id="beijing-zoo",
        record_type="no_bundle",
        product_name="成人票 / 半价票",
        product_term="day",
        price_amount="15",
        price_currency="CNY",
        price_channel="gate",
        price_text="旺季成人 15 元、半价 7.5 元；淡季成人 10 元、半价 5 元",
        source_language="zh",
        quote="成人票：15元/张 半价票：7.5元/张",
        notes="Homepage tariff is per person. It does not define who qualifies for half price, and it does not list a family ticket. A linked concessions page was not fetched.",
    )
    add(
        record_id="sao-paulo-no-bundle",
        source_id="sao-paulo-zoo",
        record_type="no_bundle",
        product_name="half-price and exemption rules",
        product_term="day",
        price_currency="BRL",
        price_channel="unstated",
        price_text="half-price and free entry are defined by age; no family bundle is listed",
        child_age_min="4",
        child_age_max="13",
        age_bound_note="from 4 years to 13 years 11 months and 30 days",
        source_language="en",
        quote="For children aged 4 (four) to 13 years 11 months and 30 days (thirteen years eleven months and thirty days)",
        age_quote="Children aged 0 (zero) to 3 years, 11 months and 30 days",
        notes="The tickets page states a legal-style half-price rule and an exemption for young children. It does not sell a family headcount.",
    )
    add(
        record_id="ocean-park-no-bundle",
        source_id="ocean-park",
        record_type="no_bundle",
        product_name="标准入场门票",
        product_term="day",
        price_amount="538",
        price_currency="HKD",
        price_channel="gate",
        price_text="成人（12岁或以上）HK$538；小童（3-11岁）HK$269；3岁以下免费",
        child_age_min="3",
        child_age_max="11",
        accompanied_by="any_adult",
        source_language="zh",
        quote="任何小童（11岁或以下）须由年满15岁或以上的人士陪同方可进入香港海洋公园。",
        age_quote="3岁以下小童可免费入场。",
        notes="Standard admission is per person. The accompanying person must be at least 15, not necessarily a parent. A separate means-tested price exists for CSSA household members at HK$20. A seasonal two-person promo is on another page and is not coded here.",
    )

    return records


def check(records: list[dict]) -> None:
    missing = []
    texts: dict[str, str] = {}
    for record in records:
        source_id = record["source_id"]
        if source_id not in texts:
            path = RAW / f"{source_id}.txt"
            if not path.exists():
                missing.append(f"{record['record_id']}: no extract {path.name}")
                continue
            texts[source_id] = squash(path.read_text(encoding="utf-8"))
        haystack = texts.get(source_id)
        if haystack is None:
            continue
        for field in ("quote", "kinship_quote", "age_quote"):
            value = record.get(field)
            if not value:
                continue
            if squash(value) not in haystack:
                missing.append(f"{record['record_id']}.{field}: {value[:80]!r}")
        if record["must_be_related"] in {"yes", "no"} and not record.get("kinship_quote"):
            missing.append(f"{record['record_id']}: related flag without kinship_quote")
        if record["record_type"] not in {"family_bundle", "accompanied_child", "no_bundle"}:
            missing.append(f"{record['record_id']}: bad record_type")
    if missing:
        raise SystemExit("quote check failed:\n" + "\n".join(missing))


def main() -> None:
    seeds = load_seeds()
    records = build(seeds)
    check(records)
    OUT_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with OUT_JSONL.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    with OUT_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for record in records:
            writer.writerow({key: "" if record[key] is None else record[key] for key in FIELDS})
    bundles = [r for r in records if r["record_type"] == "family_bundle"]
    print(f"records={len(records)} bundles={len(bundles)} institutions={len({r['source_id'] for r in records})}")


if __name__ == "__main__":
    main()
