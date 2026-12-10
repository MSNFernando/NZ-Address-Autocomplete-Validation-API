-- Addresses for more than one country, one table each behind one interface (the API picks the table from the
-- country): addresses_nz from LINZ, addresses_au from G-NAF. Same columns, so results have one shape. A table per
-- country keeps each refresh a swap of its own table (NZ weekly, AU quarterly) and each index the size of its country.
-- IDs are unique across countries: NZ:<LINZ address_id>, AU:<G-NAF ADDRESS_DETAIL_PID>.

-- Search uses a normalised form, the same for the stored address and for what's typed:
--   - lower case, macrons and other accents folded (Ōtāhuhu is otahuhu), apostrophes dropped (O'Connell is oconnell),
--     commas and full stops gone, spaces collapsed;
--   - road and place types abbreviated the same way on both sides (Street and St are both "st", Mount and Mt are "mt"),
--     so either spelling finds either; abbreviating rather than expanding keeps "St Heliers" as it is;
--   - a unit written any common way becomes "<unit>/<number>": "Flat 2, 14", "Unit 2 14", "Apt 2 14" and "2/14" all
--     become "2/14" (in NZ and AU "2/14" is unit 2 of number 14; a hyphen stays a range, "2-14").
-- translate() is immutable, so the stored column can use it (unaccent() isn't).
CREATE OR REPLACE FUNCTION addr_norm(t text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT AS $fn$
  SELECT regexp_replace(s, '^(?:flat|unit|apt|apartment|shop|suite|villa|townhouse) ([a-z0-9]+) (\d)', '\1/\2')
  FROM (SELECT btrim(regexp_replace(
    regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(
    regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(
    regexp_replace(
      regexp_replace(regexp_replace(
        translate(lower(t), 'āēīōūàáâäãåèéêëìíîïòóôöõùúûüýÿñç', 'aeiouaaaaaaeeeeiiiiooooouuuuyync'),
        '[''’`]', '', 'g'), '[,.;]', ' ', 'g'),
      '\mstreet\M', 'st', 'g'), '\mroad\M', 'rd', 'g'), '\mavenue\M', 'ave', 'g'), '\mplace\M', 'pl', 'g'),
      '\mcrescent\M', 'cres', 'g'), '\mdrive\M', 'dr', 'g'), '\mterrace\M', 'tce', 'g'), '\mhighway\M', 'hwy', 'g'),
      '\mlane\M', 'ln', 'g'), '\mcourt\M', 'ct', 'g'), '\mparade\M', 'pde', 'g'), '\msquare\M', 'sq', 'g'),
      '\mboulevard\M', 'blvd', 'g'), '\mgrove\M', 'gr', 'g'), '\mmount\M', 'mt', 'g'),
    '\s+', ' ', 'g')) AS s) n
$fn$;

CREATE TABLE addresses_nz (
  id                    TEXT PRIMARY KEY,           -- NZ:<address_id>
  source_id             TEXT NOT NULL,
  full_address          TEXT NOT NULL,
  building_name         TEXT,
  unit                  TEXT,                       -- the unit's own number or letter: "2", "2B"
  unit_type             TEXT,                       -- "Flat", "Unit", "Apartment", "Shop"
  level                 TEXT,                       -- "5"
  level_type            TEXT,                       -- "Level", "Floor"
  number                TEXT,                       -- the street number only: "14", "14A", "14-16" (never "2/14")
  number_first          INTEGER,
  number_last           INTEGER,
  number_prefix         TEXT,
  number_suffix         TEXT,
  road                  TEXT,                       -- "Kauri Street"
  road_name             TEXT,
  road_type             TEXT,
  road_suffix           TEXT,
  suburb_locality       TEXT,
  town_city             TEXT,
  territorial_authority TEXT,                       -- NZ
  state                 TEXT,                       -- AU
  postcode              TEXT,
  latitude              NUMERIC(10, 8),
  longitude             NUMERIC(11, 8),
  search_norm           TEXT GENERATED ALWAYS AS (addr_norm(full_address)) STORED,
  -- The unit lower-cased, to rank an exact unit first.
  unit_key              TEXT GENERATED ALWAYS AS (lower(unit)) STORED
);
CREATE TABLE addresses_au (LIKE addresses_nz INCLUDING ALL);

-- An existing install's LINZ data moves across (current addresses only); the importer refreshes it from then on.
INSERT INTO addresses_nz (id, source_id, full_address, unit, unit_type, level, level_type, number, number_first,
                          number_last, number_prefix, number_suffix, road, road_name, road_type, road_suffix,
                          suburb_locality, town_city, territorial_authority, postcode, latitude, longitude)
SELECT 'NZ:' || address_id, address_id::text, full_address,
       nullif(unit_value, ''), nullif(unit_type, ''), nullif(level_value, ''), nullif(level_type, ''),
       nullif(concat(address_number_prefix, address_number, address_number_suffix,
                     CASE WHEN address_number_high IS NOT NULL THEN '-' || address_number_high END), ''),
       address_number, address_number_high, address_number_prefix, address_number_suffix,
       full_road_name, road_name, road_type_name, road_suffix, suburb_locality, town_city, territorial_authority,
       nullif(postcode, ''), gd2000_ycoord, gd2000_xcoord
FROM addresses
WHERE address_lifecycle IS NULL OR lower(address_lifecycle) = 'current';
DROP TABLE addresses;

-- Words anywhere (three letters or more use the trigram index); a prefix of the whole address uses the B-tree.
CREATE INDEX idx_addresses_nz_trgm ON addresses_nz USING GIN (search_norm gin_trgm_ops);
CREATE INDEX idx_addresses_nz_prefix ON addresses_nz (search_norm text_pattern_ops);
CREATE INDEX idx_addresses_au_trgm ON addresses_au USING GIN (search_norm gin_trgm_ops);
CREATE INDEX idx_addresses_au_prefix ON addresses_au (search_norm text_pattern_ops);
ANALYZE addresses_nz;

ALTER TABLE data_refreshes ADD COLUMN country TEXT NOT NULL DEFAULT 'NZ' CHECK (country IN ('NZ', 'AU'));
ALTER TABLE data_refreshes ADD COLUMN release TEXT; -- the source's own release, e.g. G-NAF "NOV26"
