"""The Postman collection is built from openapi/address-api.yaml (postman/build.mjs). It records the spec's SHA-256:
if the spec changes and the collection isn't rebuilt, this fails (CI also rebuilds it and diffs)."""
import hashlib
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
COLLECTION = json.loads((ROOT / "postman" / "address-api.postman_collection.json").read_text())


def test_the_collection_was_built_from_the_current_spec():
    sha = hashlib.sha256((ROOT / "openapi" / "address-api.yaml").read_bytes()).hexdigest()
    assert f"sha256: {sha}" in COLLECTION["info"]["description"], "spec changed: run `npm ci && npm run build` in postman/"


def test_every_public_operation_is_in_the_collection_for_both_countries():
    spec = yaml.safe_load((ROOT / "openapi" / "address-api.yaml").read_text())
    names = [i["name"] for f in COLLECTION["item"] for i in f.get("item", [])]
    for path, item in spec["paths"].items():
        for method, op in item.items():
            if method not in ("get", "post"):
                continue
            if path.startswith(("/api/autocomplete", "/api/verify", "/api/address")):
                assert f"{op['summary']} (NZ)" in names and f"{op['summary']} (AU)" in names, op["summary"]
            else:
                assert op["summary"] in names, op["summary"]  # status and billing: not per country
    assert COLLECTION["auth"]["bearer"][0]["value"] == "{{apiKey}}"
    env = json.loads((ROOT / "postman" / "address-api.postman_environment.json").read_text())
    assert {v["key"] for v in env["values"]} == {"baseUrl", "apiKey"}
    assert next(v for v in env["values"] if v["key"] == "apiKey")["value"] == ""  # never a real key in the repo
