"""New Zealand: LINZ's NZ Addresses (LINZ Data Service layer 123113, updated weekly; CC BY 4.0, attribution
"Sourced from the LINZ Data Service and licensed for reuse under CC BY 4.0"). Layer 123113 replaced layer 105689 in
2025, with fewer columns: `unit` for unit_type/unit_value, `road_name_type`/`road_name_suffix`, `shape_X`/`shape_Y` for
the coordinates, and no levels, number prefixes or postcodes. Both layers' CSVs can be loaded.

Fetched with the LDS export API (Koordinates): an export of the layer as CSV is requested, polled until it's ready,
and downloaded as a zip. Needs LINZ_API_KEY (an LDS API key with export access). Or give a CSV/zip with --file."""
import csv
import io
import os
import time
import zipfile
from pathlib import Path

import httpx

LDS = "https://data.linz.govt.nz/services/api/v1.x"
LAYER = os.getenv("LINZ_LAYER", "123113")


def fetch(workdir: Path, log=print) -> Path:
    key = os.getenv("LINZ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("LINZ_API_KEY isn't set: make one at data.linz.govt.nz (My account, API keys), with export access")
    headers = {"Authorization": f"key {key}"}
    with httpx.Client(timeout=120, headers=headers, follow_redirects=True) as http:
        r = http.post(f"{LDS}/exports/", json={
            "crs": "EPSG:4167", "formats": {"vector": "text/csv"},
            "items": [{"item": f"{LDS}/layers/{LAYER}/"}]})
        r.raise_for_status()
        export = r.json()
        log(f"LINZ export {export.get('id')} requested")
        for _ in range(240):  # up to 2 hours
            state = http.get(export["url"]).json()
            if state.get("state") == "complete" and state.get("download_url"):
                break
            if state.get("state") in ("error", "cancelled", "gone"):
                raise RuntimeError(f"LINZ export {export.get('id')} ended {state.get('state')}")
            time.sleep(30)
        else:
            raise RuntimeError("LINZ export didn't finish in 2 hours")
        target = workdir / "linz-nz-addresses.zip"
        with http.stream("GET", state["download_url"]) as dl, target.open("wb") as out:
            dl.raise_for_status()
            for chunk in dl.iter_bytes(1 << 20):
                out.write(chunk)
    return target


def _open_text(path: Path):
    if path.suffix.lower() == ".zip":
        z = zipfile.ZipFile(path)
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        return io.TextIOWrapper(z.open(name), encoding="utf-8-sig", newline="")
    return path.open(encoding="utf-8-sig", newline="")


def _int(v):
    try:
        return int(v) if v not in (None, "") else None
    except ValueError:
        return None


def _num(v):
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def _join(*parts):
    s = " ".join(p.strip() for p in parts if p and p.strip())
    return s or None


def _first(r, *names):
    """The first of these columns that's present and not empty (columns differ between layers 105689 and 123113)."""
    for n in names:
        v = (r.get(n) or "").strip()
        if v:
            return v
    return None


def rows(path: Path):
    """Current addresses only, in the shape of the address tables (swap.COLUMNS)."""
    with _open_text(path) as f:
        for r in csv.DictReader(f):
            lifecycle = (r.get("address_lifecycle") or "").strip().lower()
            if lifecycle and lifecycle != "current":
                continue
            if not r.get("address_id") or not r.get("full_address"):
                continue
            first, high = _int(r.get("address_number")), _int(r.get("address_number_high"))
            # The street number only ("14", "14A", "14-16"): LINZ's full_address_number also carries the unit ("2/14").
            number = "".join(x for x in (r.get("address_number_prefix"), str(first) if first is not None else None,
                                         r.get("address_number_suffix")) if x) + (f"-{high}" if high is not None else "")
            yield (
                f"NZ:{r['address_id']}", r["address_id"], r["full_address"].strip(), None,
                _first(r, "unit_value", "unit"), _join(r.get("unit_type")), _join(r.get("level_value")), _join(r.get("level_type")),
                number or None, first, high,
                r.get("address_number_prefix") or None, r.get("address_number_suffix") or None,
                r.get("full_road_name") or None, r.get("road_name") or None, _first(r, "road_type_name", "road_name_type"), _first(r, "road_suffix", "road_name_suffix"),
                r.get("suburb_locality") or None, r.get("town_city") or None, r.get("territorial_authority") or None, None,
                r.get("postcode") or None, _num(_first(r, "gd2000_ycoord", "shape_Y")), _num(_first(r, "gd2000_xcoord", "shape_X")),
            )
