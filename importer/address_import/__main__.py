"""python -m address_import nz|au [--file PATH] [--force]

Without --file it downloads the latest release (NZ: LINZ_API_KEY; AU: data.gov.au). DATABASE_URL names the database."""
import argparse
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

from . import gnaf, linz, swap


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="address_import")
    p.add_argument("country", choices=["nz", "au"])
    p.add_argument("--file", type=Path, help="a CSV (NZ) or PSV (AU), or a zip holding one, instead of downloading")
    p.add_argument("--release", help="the release's name, to record (default: from the source)")
    p.add_argument("--force", action="store_true", help="swap even if the new data has under half the current rows")
    a = p.parse_args(argv)
    dsn = os.environ.get("DATABASE_URL", "").replace("postgresql+asyncpg://", "postgresql://")
    if not dsn:
        print("DATABASE_URL isn't set", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="address-import-") as tmp:
        work = Path(tmp)
        if a.country == "nz":
            path = a.file or linz.fetch(work)
            source = str(a.file) if a.file else f"LINZ layer {linz.LAYER}"
            release = a.release or date.today().isoformat()
            rows = linz.rows(path)
        else:
            if a.file:
                path, source, release = a.file, str(a.file), a.release or a.file.stem
            else:
                url, release = gnaf.find_release()
                path, source = gnaf.fetch(work, url), url
                release = a.release or release
            rows = gnaf.rows(path)
        swap.load(dsn, a.country.upper(), rows, source, release, force=a.force, connect=swap.connect_args())
    return 0


if __name__ == "__main__":
    sys.exit(main())
