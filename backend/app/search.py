"""Address search, lookup and verification, the same for every country. The country picks the table from a fixed
list (never from user input); everything the user types goes in as a bound parameter, escaped for LIKE."""
import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from .errors import ApiError

TABLES = {"NZ": "addresses_nz", "AU": "addresses_au"}
MAX_LIMIT = 20
_COLUMNS = ("id, full_address, building_name, unit, level, number, number_first, number_last, number_prefix, number_suffix, "
            "road, road_name, road_type, road_suffix, suburb_locality, town_city, territorial_authority, state, postcode, "
            "latitude, longitude")


def table(country: str) -> str:
    t = TABLES.get((country or "").upper())
    if t is None:
        raise ApiError(400, "invalid", f"country is one of {', '.join(TABLES)}.")
    return t


def escape_like(value: str) -> str:
    """So %, _ and \\ in what's typed are matched as themselves."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def shown(row) -> dict:
    r = row._mapping
    out = {k: r[k] for k in r.keys()}
    out["country"] = out["id"].split(":", 1)[0]
    for k in ("latitude", "longitude"):
        out[k] = float(out[k]) if out[k] is not None else None
    return out


async def normalise(conn: AsyncConnection, value: str) -> str:
    return (await conn.execute(text("SELECT addr_norm(:v)"), {"v": value})).scalar_one() or ""


# What's typed, after addr_norm: an optional unit/number or number (range, suffix) at the start, or a lone number later
# ("kauri st 12 te aro"); everything else is words. Numbers rank results, they never filter them out, so a number
# half-typed still finds the street.
_UNIT_NUMBER = re.compile(r"^([a-z0-9]+)/(\d+)([a-z]?)$")
_RANGE = re.compile(r"^(\d+)([a-z]?)-(\d+)([a-z]?)$")
_NUMBER = re.compile(r"^(\d+)([a-z]?)$")
_LEVEL_WORDS = {"level", "lvl", "floor", "fl"}
_WORD = re.compile(r"^[a-z0-9]+$")
# How alike a typed word and a word in the address must be (pg_trgm word_similarity, 0 to 1). The first pass is
# strict (every word, 0.6: "kauri" doesn't find "Kaukapakapa"); only if it finds nothing does a forgiving pass run
# (0.45, and one word may miss altogether), so "kauir" finds "kauri" and "smtih st otahuhu" finds Smith Street.
STRICT = 0.6
FORGIVING = 0.45
_JUNK = re.compile(r"[^a-z0-9/-]")


def parse(qn: str) -> dict:
    tokens = qn.split(" ")
    out: dict = {"unit": None, "level": None, "number": None, "suffix": None, "number_last": None, "words": []}
    i = 0
    if len(tokens) > 1 and tokens[0] in _LEVEL_WORDS:
        out["level"], i = tokens[1], 2
    rest = tokens[i:]
    for j, tok in enumerate(rest):
        if out["number"] is None and (j == 0 or not any(_NUMBER.match(t) for t in rest[:j])):
            m = _UNIT_NUMBER.match(tok)
            if m:
                out["unit"], out["number"], out["suffix"] = m.group(1), int(m.group(2)), m.group(3) or None
                continue
            m = _RANGE.match(tok)
            if m:
                out["number"], out["suffix"], out["number_last"] = int(m.group(1)), m.group(2) or None, int(m.group(3))
                continue
            m = _NUMBER.match(tok)
            if m and (j == 0 or j < len(rest) - 1 or len(rest) == 1):
                out["number"], out["suffix"] = int(m.group(1)), m.group(2) or None
                continue
        out["words"].append(tok)
    return out


async def autocomplete(conn: AsyncConnection, country: str, q: str, limit: int = 10) -> list[dict]:
    t = table(country)
    if not 1 <= limit <= MAX_LIMIT:
        raise ApiError(400, "invalid", f"limit is between 1 and {MAX_LIMIT}.")
    qn = await normalise(conn, q or "")
    if len(qn) < 2:
        raise ApiError(400, "invalid", "Type at least two characters.")
    p = parse(qn)
    params: dict = {"qn": qn, "prefix": escape_like(qn) + "%", "limit": limit, "number": p["number"], "suffix": p["suffix"],
                    "number_last": p["number_last"], "unit": p["unit"], "level": p["level"]}
    words = [w for w in (_JUNK.sub("", x) for x in p["words"]) if w]
    long_words = [w for w in words if len(w) >= 3]
    short_words = [w for w in words if len(w) < 3 and _WORD.match(w)]
    score = [f"word_similarity(:w{i}, search_norm)" for i in range(len(long_words))]
    for i, w in enumerate(long_words):
        params[f"w{i}"] = w
    for i, w in enumerate(short_words):
        params[f"s{i}"] = "\\m" + w
    # Short words ("te", "nz", "st") must start a word somewhere: checked on the rows the index found.
    short_where = [f"search_norm ~ :s{i}" for i in range(len(short_words))]
    order = []
    if p["number"] is not None:
        # The exact unit, number, suffix and range first; then that unit at that number; then that number.
        order += ["""(number_first = :number AND coalesce(unit_key, '') = coalesce(CAST(:unit AS text), '')
                     AND coalesce(lower(number_suffix), '') = coalesce(CAST(:suffix AS text), '')
                     AND (CAST(:number_last AS integer) IS NULL OR number_last = CAST(:number_last AS integer))) DESC NULLS LAST"""]
        if p["unit"]:
            order.append("(number_first = :number AND unit_key = :unit) DESC NULLS LAST")
    if p["level"]:
        order.append("(lower(substring(level FROM '([^ ]+)$')) = :level) DESC NULLS LAST")
    if p["number"] is not None:
        order.append("(number_first = :number) DESC NULLS LAST")
    order.append("(search_norm LIKE :prefix ESCAPE '\\') DESC")
    if score:
        order.append(f"({' + '.join(score)}) DESC")
    order += ["similarity(search_norm, :qn) DESC", "full_address"]

    def query(where: list[str]):
        return text(f"""
            SELECT {_COLUMNS} FROM {t}
            WHERE {' AND '.join(where)}
            ORDER BY {', '.join(order)}
            LIMIT :limit""")

    if not long_words:
        # Nothing long enough for trigrams ("12 k", "2/14"): what's typed as the start of the address (the B-tree index).
        return [shown(r) for r in (await conn.execute(query(["search_norm LIKE :prefix ESCAPE '\\'"]), params)).all()]
    # Pass 1: every longer word like a word in the address, in any order (the trigram index answers).
    await conn.execute(text("SELECT set_config('pg_trgm.word_similarity_threshold', :t, true)"), {"t": str(STRICT)})
    rows = (await conn.execute(query([f":w{i} <% search_norm" for i in range(len(long_words))] + short_where), params)).all()
    if rows:
        return [shown(r) for r in rows]
    # Pass 2, only when pass 1 found nothing: looser, and one word may miss (a typo too far gone, or a word not in the
    # address at all). Still the index: any word's match finds a row, then the count of matching words filters.
    await conn.execute(text("SELECT set_config('pg_trgm.word_similarity_threshold', :t, true)"), {"t": str(FORGIVING)})
    hits = " + ".join(f"(:w{i} <% search_norm)::int" for i in range(len(long_words)))
    need = max(1, len(long_words) - 1)
    any_word = "(" + " OR ".join(f":w{i} <% search_norm" for i in range(len(long_words))) + ")"
    return [shown(r) for r in (await conn.execute(query([any_word, f"({hits}) >= {need}"] + short_where), params)).all()]


async def by_id(conn: AsyncConnection, address_id: str) -> dict | None:
    country = address_id.split(":", 1)[0].upper() if ":" in address_id else ""
    t = table(country)
    row = (await conn.execute(text(f"SELECT {_COLUMNS} FROM {t} WHERE id = :id"), {"id": address_id})).first()
    return shown(row) if row else None


_TRAILING_POSTCODE = re.compile(r"^(.*\S)\s+\d{4}$")


async def verify(conn: AsyncConnection, country: str, address: str) -> dict:
    """Whether the address is on the register as written (case, punctuation and road-type spelling aside). If not,
    up to three suggestions. A postcode on the end is allowed: NZ's full addresses don't include one."""
    t = table(country)
    an = await normalise(conn, address or "")
    if len(an) < 2:
        raise ApiError(400, "invalid", "Give the address to check.")
    candidates = [an]
    m = _TRAILING_POSTCODE.match(an)
    if m:
        candidates.append(m.group(1))
    for c in candidates:
        row = (await conn.execute(text(f"SELECT {_COLUMNS} FROM {t} WHERE search_norm = :c LIMIT 1"), {"c": c})).first()
        if row is not None and (c == an or (row._mapping["postcode"] or "") == an[-4:]):
            return {"valid": True, "address": shown(row), "suggestions": []}
    try:
        suggestions = await autocomplete(conn, country, address, 3)
    except ApiError:
        suggestions = []
    return {"valid": False, "address": None, "suggestions": suggestions}
