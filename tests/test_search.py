def ac(client, key, q, **params):
    r = client.get("/api/autocomplete", params={"q": q, **params}, headers=key)
    assert r.status_code == 200, r.text
    return r.json()["results"]


def test_prefix_matches_rank_first_and_abbreviations_match(client, key):
    results = ac(client, key, "12 kauri st")
    assert results[0]["full_address"] == "12 Kauri Street, Te Aro, Wellington"
    assert "112 Kauri Street, Ellerslie, Auckland" in [r["full_address"] for r in results][1:]
    names = [r["full_address"] for r in ac(client, key, "12 kauri")]
    assert names.index("112 Kauri Street, Ellerslie, Auckland") > max(
        names.index("12 Kauri Street, Te Aro, Wellington"), names.index("12 Kauri Road, Whenuapai, Auckland"))
    # Words in any order, and "St Heliers" isn't read as a street.
    assert ac(client, key, "kauri whenuapai")[0]["id"] == "NZ:1005"
    assert ac(client, key, "st heliers bay rd")[0]["id"] == "NZ:1008"
    assert ac(client, key, "8a oconnell")[0]["id"] == "NZ:1009"
    assert ac(client, key, "8a o'connell st")[0]["id"] == "NZ:1009"


def test_limit_is_enforced(client, key):
    assert len(ac(client, key, "kauri", limit=1)) == 1
    assert len(ac(client, key, "kauri")) == 3  # 14 Kauri Street is retired
    r = client.get("/api/autocomplete", params={"q": "kauri", "limit": 21}, headers=key)
    assert r.status_code == 400


def test_wildcards_in_what_is_typed_never_widen_a_search(client, key):
    assert ac(client, key, "%%") == []
    assert ac(client, key, "__") == []
    assert ac(client, key, "1%") == [] and ac(client, key, "1_") == []
    # In a word they're dropped, not wildcards: "kau%" is "kau", the start of a word being typed.
    assert {r["id"] for r in ac(client, key, "kau%")} == {r["id"] for r in ac(client, key, "kau")}
    assert all("Kau" in r["full_address"] for r in ac(client, key, "kau%"))
    assert client.get("/api/autocomplete", params={"q": "%"}, headers=key).status_code == 400


def test_results_are_structured(client, key):
    unit = ac(client, key, "45 queen street")[0]
    assert unit["id"] == "NZ:1002" and unit["country"] == "NZ" and (unit["unit"], unit["unit_type"]) == ("3", "Unit")
    # The street number only: LINZ's full_address_number ("3/45") also carries the unit.
    assert unit["number"] == "45" and unit["number_first"] == 45 and unit["road"] == "Queen Street"
    assert unit["full_address"] == "Unit 3, 45 Queen Street, Auckland Central, Auckland"
    assert unit["suburb_locality"] == "Auckland Central" and unit["town_city"] == "Auckland" and unit["postcode"] == "1010"
    assert unit["territorial_authority"] == "Auckland" and unit["state"] is None
    assert abs(unit["latitude"] + 36.8485) < 1e-6 and abs(unit["longitude"] - 174.765) < 1e-6
    level = ac(client, key, "100 willis")[0]
    assert (level["level"], level["level_type"], level["unit"], level["number"]) == ("2", "Level", None, "100")
    rural = ac(client, key, "1520 kaipara coast")[0]
    assert rural["number_first"] == 1520 and rural["road_type"] == "Highway" and rural["postcode"] == "0871"
    suffix = ac(client, key, "8a oconnell")
    assert suffix and suffix[0]["number_suffix"] == "A" and suffix[0]["number"] == "8A"
    assert ac(client, key, "2-4 victoria")[0]["number"] == "2-4"


def test_retired_addresses_are_not_loaded(client, key):
    assert all(r["id"] != "NZ:1007" for r in ac(client, key, "14 kauri street"))


def test_australian_addresses(client, key):
    sydney = ac(client, key, "1 martin pl sydney", country="AU")[0]
    assert sydney["id"] == "AU:GANSW700000001" and sydney["country"] == "AU"
    assert sydney["full_address"] == "Unit 12, Level 5, 1 Martin Place, Sydney NSW 2000"
    assert (sydney["unit"], sydney["unit_type"], sydney["level"], sydney["level_type"]) == ("12", "Unit", "5", "Level")
    assert (sydney["number"], sydney["state"], sydney["postcode"]) == ("1", "NSW", "2000")
    assert sydney["building_name"] == "Martin Place Tower" and sydney["territorial_authority"] is None
    melbourne = ac(client, key, "101 collins", country="au")
    assert [r["id"] for r in melbourne] == ["AU:GAVIC400000001"]  # the alias isn't loaded
    assert melbourne[0]["road"] == "Collins Street" and melbourne[0]["suburb_locality"] == "Melbourne"
    rural = ac(client, key, "2345 bruce highway", country="AU")[0]
    assert rural["state"] == "QLD" and rural["number_first"] == 2345
    king = ac(client, key, "12a king st newtown", country="AU")[0]
    assert (king["number"], king["number_first"], king["number_suffix"]) == ("12A", 12, "A")
    hay = ac(client, key, "hay street perth", country="AU")[0]
    assert (hay["number"], hay["number_first"], hay["number_last"]) == ("7-9", 7, 9)
    assert ac(client, key, "mcdonald st mortlake", country="AU")[0]["road"] == "McDonald Street"
    # Each country searches its own addresses.
    assert ac(client, key, "kauri", country="AU") == []
    assert client.get("/api/autocomplete", params={"q": "kauri", "country": "UK"}, headers=key).status_code == 400


def test_lookup_by_id(client, key):
    assert client.get("/api/address/NZ:1001", headers=key).json()["full_address"] == "12 Kauri Street, Te Aro, Wellington"
    assert client.get("/api/address/AU:GAQLD150000001", headers=key).json()["state"] == "QLD"
    assert client.get("/api/address/NZ:424242", headers=key).status_code == 404
    assert client.get("/api/address/1001", headers=key).status_code == 400


def test_verify(client, key):
    ok = client.get("/api/verify", params={"address": "12 KAURI ST, TE ARO, WELLINGTON"}, headers=key).json()
    assert ok["valid"] is True and ok["address"]["id"] == "NZ:1001"
    with_postcode = client.get("/api/verify", params={"address": "12 Kauri Street, Te Aro, Wellington 6011"}, headers=key).json()
    assert with_postcode["valid"] is True
    wrong_postcode = client.get("/api/verify", params={"address": "12 Kauri Street, Te Aro, Wellington 9999"}, headers=key).json()
    assert wrong_postcode["valid"] is False
    nope = client.get("/api/verify", params={"address": "12 Kauri Street, Wellington"}, headers=key).json()
    assert nope["valid"] is False and 0 < len(nope["suggestions"]) <= 3 and nope["suggestions"][0]["id"] == "NZ:1001"
    assert client.get("/api/verify", params={"address": "%"}, headers=key).status_code == 400
    au = client.get("/api/verify", params={"address": "101 collins street melbourne vic 3000", "country": "AU"}, headers=key).json()
    assert au["valid"] is True and au["address"]["id"] == "AU:GAVIC400000001"


def test_status_shows_each_country(client):
    body = client.get("/api/status").json()
    assert body["countries"]["NZ"]["release"] == "test-nz" and body["countries"]["AU"]["release"] == "test-au"
    assert body["countries"]["NZ"]["refreshed_at"]
