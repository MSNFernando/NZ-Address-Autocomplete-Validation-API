"""Address search, lookup and verification, the same for every country. The country picks the table from a fixed
list (never from user input); everything the user types goes in as a bound parameter, escaped for LIKE."""
import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from .errors import ApiError

TABLES = {"NZ": "addresses_nz", "AU": "addresses_au"}
MAX_LIMIT = 20
_COLUMNS = ("id, full_address, building_name, unit, unit_type, level, level_type, number, number_first, number_last, "
            "number_prefix, number_suffix, "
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
# Pass 1 needs every typed word as it's typed (a substring, through the trigram index: selective and fast). Only when
# that finds nothing does pass 2 forgive: with several words, any one of them may be wrong or missing (the others must
# still be there, so the index still narrows it), and with a single word, a word alike to it will do (pg_trgm
# word_similarity at least FORGIVING): "kauir" finds "kauri", "smtih st otahuhu" finds Smith Street.
FORGIVING = 0.45
# Ranking looks at no more than this many matches (those starting with what's typed first): a very general query
# ("wood") can match a hundred thousand addresses, and the person will type more.
CANDIDATES = 2000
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
        order.append("(lower(level) = :level) DESC NULLS LAST")
    if p["number"] is not None:
        order.append("(number_first = :number) DESC NULLS LAST")
    order.append("(search_norm LIKE :prefix ESCAPE '\\') DESC")
    if score:
        order.append(f"({' + '.join(score)}) DESC")
    order += ["similarity(search_norm, :qn) DESC", "full_address"]

    def query(where: str):
        # The candidates first, then ranked: those starting with what's typed (the B-tree index finds them), and up to
        # CANDIDATES of the rest. Neither part sorts every match, so a very general query stays quick.
        return text(f"""
            SELECT {_COLUMNS} FROM (
                (SELECT * FROM {t} WHERE ({where}) AND search_norm LIKE :prefix ESCAPE '\\' LIMIT {CANDIDATES})
                UNION
                (SELECT * FROM {t} WHERE {where} LIMIT {CANDIDATES})) candidates
            ORDER BY {', '.join(order)}
            LIMIT :limit""")

    await conn.execute(text("SELECT set_config('statement_timeout', '2s', true)"))
    if not long_words:
        # Nothing long enough for trigrams ("12 k", "2/14"): what's typed as the start of the address (the B-tree index).
        return [shown(r) for r in (await conn.execute(query("search_norm LIKE :prefix ESCAPE '\\'"), params)).all()]
    for i, w in enumerate(long_words):
        params[f"l{i}"] = "%" + escape_like(w) + "%"
    has = [f"search_norm LIKE :l{i} ESCAPE '\\'" for i in range(len(long_words))]
    # Pass 1: every word as typed, in any order.
    rows = (await conn.execute(query(" AND ".join(has + short_where)), params)).all()
    if rows:
        return [shown(r) for r in rows]
    # Pass 2: forgiving (see FORGIVING).
    await conn.execute(text("SELECT set_config('pg_trgm.word_similarity_threshold', :t, true)"), {"t": str(FORGIVING)})
    if len(long_words) == 1:
        forgiving = ":w0 <% search_norm"
    else:
        forgiving = " OR ".join("(" + " AND ".join(h for j, h in enumerate(has) if j != i) + ")" for i in range(len(long_words)))
    where = " AND ".join([f"({forgiving})"] + short_where)
    return [shown(r) for r in (await conn.execute(query(where), params)).all()]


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
