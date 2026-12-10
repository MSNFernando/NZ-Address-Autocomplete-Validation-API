"""Forgiving search (owner, 11 Dec 2026): any order, small typos, macrons, abbreviations both ways, every unit format."""


def first(client, key, q, country="NZ"):
    r = client.get("/api/autocomplete", params={"q": q, "country": country}, headers=key)
    assert r.status_code == 200, r.text
    results = r.json()["results"]
    assert results, f"nothing for {q!r}"
    return results[0]


def test_words_in_any_order(client, key):
    assert first(client, key, "kauri st 12 te aro")["id"] == "NZ:1001"
    assert first(client, key, "te aro kauri 12")["id"] == "NZ:1001"
    assert first(client, key, "smith street fitzroy 14", "AU")["id"] == "AU:GAVIC400000012"


def test_small_typos(client, key):
    assert first(client, key, "12 kauir street")["id"] == "NZ:1001"
    assert first(client, key, "14 smtih st otahuhu")["id"] == "NZ:1013"
    assert first(client, key, "101 colins street melbourne", "AU")["id"] == "AU:GAVIC400000001"


def test_macrons_and_capitals_fold(client, key):
    plain = first(client, key, "23 great south rd otahuhu")
    assert plain["id"] == "NZ:1010" and plain["suburb_locality"] == "Ōtāhuhu"  # shown as LINZ writes it
    assert first(client, key, "23 GREAT SOUTH ROAD ŌTĀHUHU")["id"] == "NZ:1010"


def test_abbreviations_both_ways(client, key):
    for q in ("5 mount eden road", "5 mt eden rd", "5 Mt. Eden Road, Mt Eden"):
        assert first(client, key, q)["id"] == "NZ:1015", q
    for q in ("20 george street sydney", "20 george st sydney"):  # G-NAF has this one as "ST"
        assert first(client, key, q, "AU")["id"] == "AU:GANSW700000010", q
    for q in ("23 great south road", "23 great south rd"):
        assert first(client, key, q)["id"] == "NZ:1010", q


def test_every_unit_format_finds_the_unit_first(client, key):
    for q in ("2/14 smith st", "Flat 2, 14 Smith Street", "Unit 2 14 Smith St", "apt 2 14 smith street otahuhu", "flat 2 14 smith"):
        assert first(client, key, q)["id"] == "NZ:1012", q
    flat1 = first(client, key, "1/14 smith st")
    assert flat1["id"] == "NZ:1011" and (flat1["unit"], flat1["unit_type"], flat1["number"]) == ("1", "Flat", "14")
    # No unit typed: the number itself, not one of its units, then the units and neighbours.
    r = client.get("/api/autocomplete", params={"q": "14 smith st otahuhu"}, headers=key).json()["results"]
    assert r[0]["id"] == "NZ:1013" and {x["id"] for x in r[1:3]} == {"NZ:1011", "NZ:1012"}
    for q in ("2/14 smith st fitzroy", "Unit 2, 14 Smith Street", "unit 2 14 smith st"):
        assert first(client, key, q, "AU")["id"] == "AU:GAVIC400000010", q
    assert first(client, key, "3/14 smith st", "AU")["id"] == "AU:GAVIC400000011"


def test_ranges_and_levels(client, key):
    assert first(client, key, "2-4 victoria st")["id"] == "NZ:1014"
    assert first(client, key, "level 2 100 willis st")["id"] == "NZ:1003"


def test_verify_accepts_any_unit_format_and_spelling(client, key):
    for a in ("Flat 2, 14 Smith Street, Ōtāhuhu, Auckland", "2/14 Smith St, Otahuhu, Auckland", "unit 2 14 smith street otahuhu auckland"):
        r = client.get("/api/verify", params={"address": a}, headers=key).json()
        assert r["valid"] is True and r["address"]["id"] == "NZ:1012", a
