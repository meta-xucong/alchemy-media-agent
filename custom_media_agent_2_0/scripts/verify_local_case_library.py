"""Read-only release check for the live V2 case library and its local snapshot."""
from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from app.providers.evolinkai import EVOLINKAI_PROVIDER_ID
from app.services.case_assets import verify_local_case_media


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--snapshot-dir", required=True, type=Path)
    parser.add_argument("--source-version", default="")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            """SELECT index_version, json_extract(payload, '$.preview_url')
               FROM v2_records WHERE namespace='prompt_cases' AND provider_id=? AND active=1""",
            (EVOLINKAI_PROVIDER_ID,),
        ).fetchall()
    versions = {row[0] for row in rows}
    if len(versions) != 1 or not isinstance(rows[0][0], str):
        raise SystemExit("The active V2 case library does not have one snapshot version")
    if args.source_version and rows[0][0] != f"{EVOLINKAI_PROVIDER_ID}:{args.source_version}":
        raise SystemExit(f"The active V2 case library did not switch to {args.source_version}")
    result = verify_local_case_media((url for _, url in rows), rows[0][0], args.snapshot_dir, verify_bytes=True)
    print(f"V2_LOCAL_CASE_MEDIA_VERSION={rows[0][0]}")
    print(f"V2_LOCAL_CASE_MEDIA cases={result['cases']} unique_images={result['unique_images']}")


if __name__ == "__main__":
    main()
