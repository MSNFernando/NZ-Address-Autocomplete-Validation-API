"""Australia: G-NAF Core, Geoscape's simplified one-table form of the Geocoded National Address File, released
quarterly on data.gov.au under the Open G-NAF Core End User Licence Agreement (based on CC BY 4.0, with a restriction
on using it to send mail: see the README). Attribution: "G-NAF Core © Geoscape Australia, licensed by the
Commonwealth of Australia under the Open G-NAF Core End User Licence Agreement" (adapted material: "Incorporates or
developed using G-NAF Core © Geoscape Australia licensed by the Commonwealth of Australia under the Open G-NAF Core
End User Licence Agreement").

The newest G-NAF Core zip is found through data.gov.au's catalogue (CKAN) unless GNAF_CORE_URL names one. Only
principal addresses are loaded (aliases are other names for the same address); retired ones are in a separate file
and aren't loaded."""
import csv
import io
import os
import re
import zipfile
from pathlib import Path

import httpx

CKAN = "https://data.gov.au/data/api/3/action/package_show"
PACKAGE = os.getenv("GNAF_PACKAGE", "geocoded-national-address-file-g-naf")


def find_release(log=print) -> tuple[str, str]:
    """(download URL, release name) of the newest G-NAF Core zip."""
    if os.getenv("GNAF_CORE_URL"):
        url = os.environ["GNAF_CORE_URL"]
        return url, os.getenv("GNAF_RELEASE") or Path(url).stem
    with httpx.Client(timeout=60, follow_redirects=True) as http:
        package = http.get(CKAN, params={"id": PACKAGE}).json()["result"]
    core = [r for r in package["resources"] if "core" in (r.get("name") or "").lower() and (r.get("url") or "").lower().endswith(".zip")]
    if not core:
        raise RuntimeError(f"No G-NAF Core zip in data.gov.au package {PACKAGE}: set GNAF_CORE_URL")
    newest = max(core, key=lambda r: r.get("last_modified") or r.get("created") or "")
    log(f"G-NAF Core release: {newest.get('name')}")
    return newest["url"], newest.get("name") or Path(newest["url"]).stem


def fetch(workdir: Path, url: str) -> Path:
    target = workdir / "gnaf-core.zip"
    with httpx.Client(timeout=None, follow_redirects=True) as http, http.stream("GET", url) as dl, target.open("wb") as out:
        dl.raise_for_status()
        for chunk in dl.iter_bytes(1 << 20):
            out.write(chunk)
    return target


def _open_text(path: Path):
    if path.suffix.lower() == ".zip":
        z = zipfile.ZipFile(path)
        names = [n for n in z.namelist() if n.lower().endswith(".psv") and "retired" not in n.lower()]
        if not names:
            raise RuntimeError("No G-NAF Core .psv in the zip")
        return io.TextIOWrapper(z.open(max(names, key=lambda n: z.getinfo(n).file_size)), encoding="utf-8-sig", newline="")
    return path.open(encoding="utf-8-sig", newline="")


_NUMBER = re.compile(r"^([A-Z]*)(\d+)([A-Z]*)$")
_UPPER_KEEP = {"NSW", "VIC", "QLD", "SA", "WA", "TAS", "NT", "ACT", "OT"}


def _title(v: str | None) -> str | None:
    if not v or not v.strip():
        return None
    words = []
    for w in v.strip().split():
        if w.upper() in _UPPER_KEEP:
            words.append(w.upper())
        elif w.upper().startswith("MC") and len(w) > 2:
            words.append("Mc" + w[2:].capitalize())
        else:
            words.append("-".join("'".join(p.capitalize() for p in part.split("'")) for part in w.split("-")))
    return " ".join(words)


def _num(v):
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def _split_number(v: str | None):
    """'12A' -> ('', 12, 'A'); 'RMB12' -> ('RMB', 12, '')."""
    if not v:
        return None, None, None
    m = _NUMBER.match(v.strip().upper())
    if not m:
        return None, None, None
    return m.group(1) or None, int(m.group(2)), m.group(3) or None


def _join(*parts, sep=" "):
    s = sep.join(p for p in parts if p)
    return s or None


def rows(path: Path):
    """Principal addresses, in the shape of the address tables (swap.COLUMNS), with a full address written out in
    title case: "Unit 3, Level 2, 10 Smith Street, Sydney NSW 2000"."""
    with _open_text(path) as f:
        for r in csv.DictReader(f, delimiter="|"):
            if (r.get("ALIAS_PRINCIPAL") or "P").strip().upper() not in ("P", "PRINCIPAL"):
                continue
            pid = (r.get("ADDRESS_DETAIL_PID") or "").strip()
            if not pid:
                continue
            unit_type, unit = _title(r.get("FLAT_TYPE")), (r.get("FLAT_NUMBER") or "").strip() or None
            level_type, level = _title(r.get("LEVEL_TYPE")), (r.get("LEVEL_NUMBER") or "").strip() or None
            first, last = (r.get("NUMBER_FIRST") or "").strip(), (r.get("NUMBER_LAST") or "").strip()
            prefix, number_first, suffix = _split_number(first)
            _, number_last, _ = _split_number(last)
            number = _join(first or None, last or None, sep="-")
            if not number and (r.get("LOT_NUMBER") or "").strip():
                number = "Lot " + r["LOT_NUMBER"].strip()
            road_name, road_type, road_suffix = _title(r.get("STREET_NAME")), _title(r.get("STREET_TYPE")), _title(r.get("STREET_SUFFIX"))
            road = _join(road_name, road_type, road_suffix)
            locality, state, postcode = _title(r.get("LOCALITY_NAME")), (r.get("STATE") or "").strip() or None, (r.get("POSTCODE") or "").strip() or None
            building = _title(r.get("BUILDING_NAME"))
            street_part = _join(number, road)
            full = ", ".join(p for p in (_join(unit_type, unit), _join(level_type, level), street_part, _join(locality, state, postcode)) if p)
            if not full:
                continue
            yield (
                f"AU:{pid}", pid, full, building, unit, unit_type if unit else None, level, level_type if level else None,
                number, number_first, number_last, prefix, suffix,
                road, road_name, road_type, road_suffix, locality, None, None, state, postcode,
                _num(r.get("LATITUDE")), _num(r.get("LONGITUDE")),
            )
