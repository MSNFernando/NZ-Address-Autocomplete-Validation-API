"""openapi/address-api.yaml is the one description of the public API: these tests keep it and the code in step."""
from pathlib import Path

import jsonschema
import yaml
from fastapi.routing import APIRoute

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = yaml.safe_load((ROOT / "openapi" / "address-api.yaml").read_text())
ADMIN = yaml.safe_load((ROOT / "openapi" / "address-api-admin.yaml").read_text())
SERVING = {"/api/openapi.json", "/api/openapi.yaml", "/api/docs"}


def operations(spec):
    return {(path, method.upper()) for path, item in spec["paths"].items() for method in item if method in ("get", "post", "put", "delete", "patch")}


def routes(app):
    return {(r.path, m) for r in app.routes if isinstance(r, APIRoute) and r.path not in SERVING for m in r.methods if m != "HEAD"}


def test_every_route_is_described_and_every_description_is_a_route(client):
    in_code = routes(client.app)
    described = operations(PUBLIC) | operations(ADMIN)
    assert in_code - described == set(), "routes missing from openapi/"
    # Billing's routes exist only with BILLING_PROVIDER=limestation (checked in test_billing); this app runs without it.
    billing = {(p, m) for p, m in described if p.startswith("/api/billing") or p == "/webhook/limestation"}
    assert described - in_code == billing, "described but not in the code"
    assert not (operations(PUBLIC) & operations(ADMIN)), "an operation is in both the public and the internal file"


def test_public_parameters_match_the_code(client):
    by_path = {r.path: r for r in client.app.routes if isinstance(r, APIRoute)}
    for path, item in PUBLIC["paths"].items():
        if path not in by_path:
            continue  # billing, not mounted here
        op = next(v for k, v in item.items() if k in ("get", "post"))
        params = [p if "$ref" not in p else PUBLIC["components"]["parameters"][p["$ref"].split("/")[-1]] for p in op.get("parameters", [])]
        spec_query = {p["name"] for p in params if p["in"] == "query"}
        code_query = {p.alias for p in by_path[path].dependant.query_params}
        assert spec_query == code_query, path
        spec_path = {p["name"] for p in params if p["in"] == "path"}
        assert spec_path == {p.alias for p in by_path[path].dependant.path_params}, path


def test_the_served_description_is_the_file(client):
    served = client.get("/api/openapi.json").json()
    assert {k: v for k, v in served.items() if k != "servers"} == {k: v for k, v in PUBLIC.items() if k != "servers"}
    assert served["servers"][0]["url"].startswith("http")
    assert client.get("/api/openapi.yaml").text == (ROOT / "openapi" / "address-api.yaml").read_text()
    assert "swagger" in client.get("/api/docs").text.lower()


def _inline(node, spec):
    if isinstance(node, dict):
        if "$ref" in node:
            target = spec
            for part in node["$ref"].lstrip("#/").split("/"):
                target = target[part]
            return _inline(target, spec)
        return {k: _inline(v, spec) for k, v in node.items()}
    if isinstance(node, list):
        return [_inline(v, spec) for v in node]
    return node


def schema_for(path, status, method="get"):
    op = PUBLIC["paths"][path][method]
    response = _inline(op["responses"][str(status)], PUBLIC)
    return response["content"]["application/json"]["schema"]


def check(response, path, method="get"):
    jsonschema.validate(response.json(), schema_for(path, response.status_code, method), cls=jsonschema.Draft202012Validator)


def test_real_answers_match_the_schemas(client, key):
    for q, country in (("2/14 smith st otahuhu", "NZ"), ("unit 2 14 smith st", "AU")):
        check(client.get("/api/autocomplete", params={"q": q, "country": country}, headers=key), "/api/autocomplete")
    check(client.get("/api/verify", params={"address": "2/14 Smith St, Otahuhu, Auckland"}, headers=key), "/api/verify")
    check(client.get("/api/verify", params={"address": "12 Kauri Street, Wellington"}, headers=key), "/api/verify")
    check(client.get("/api/address/AU:GAVIC400000010", headers=key), "/api/address/{address_id}")
    check(client.get("/api/address/NZ:424242", headers=key), "/api/address/{address_id}")
    check(client.get("/api/autocomplete", params={"q": "x"}, headers=key), "/api/autocomplete")
    check(client.get("/api/autocomplete", params={"q": "kauri"}), "/api/autocomplete")
    check(client.get("/api/status"), "/api/status")


def test_the_examples_match_the_schemas():
    for path, item in PUBLIC["paths"].items():
        for status, response in (r for k, op in item.items() if k in ("get", "post") for r in op["responses"].items()):
            response = _inline(response, PUBLIC)
            content = response.get("content", {}).get("application/json")
            if not content:
                continue
            examples = [e["value"] for e in content.get("examples", {}).values()] + ([content["example"]] if "example" in content else [])
            for example in examples:
                jsonschema.validate(example, content["schema"], cls=jsonschema.Draft202012Validator)


def test_rate_limit_headers_are_sent(client, key):
    r = client.get("/api/autocomplete", params={"q": "kauri"}, headers=key)
    assert int(r.headers["X-RateLimit-Limit"]) == 100
    assert 0 <= int(r.headers["X-RateLimit-Remaining"]) < 100
    assert int(r.headers["X-RateLimit-Reset"]) > 0
