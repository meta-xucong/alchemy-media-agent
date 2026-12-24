"""Build V2 discovery data offline from a published case index, local ZIP and verified gallery."""
import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings
from app.providers.evolinkai import EVOLINKAI_PROVIDER_ID
from app.schemas import PromptCase
from app.services.case_assets import _find_archive_member
from app.services.case_discovery import INDEX, build_index
from app.services.case_preview_urls import case_preview_asset_path
from app.services.structured_case_gallery import ORIGINALS_DATA, gallery_version, media_file
from app.services.structured_templates import get_structured_case, structured_template_catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=settings.case_index_path)
    parser.add_argument("--snapshots", type=Path, default=settings.remote_snapshot_dir)
    parser.add_argument("--storage", type=Path, default=settings.storage_dir)
    parser.add_argument("--gallery-version", default=gallery_version())
    parser.add_argument("--output", type=Path, default=settings.data_dir / INDEX)
    args = parser.parse_args()
    contents = args.catalog.read_text(encoding="utf-8")
    catalog = json.loads(contents)
    def check_catalog():
        if args.catalog.read_text(encoding="utf-8") != contents:
            raise RuntimeError("The published case catalog changed during indexing")

    case_list = [PromptCase.model_validate(item) for item in catalog["cases"]
                 if item["provider_id"] == EVOLINKAI_PROVIDER_ID and item.get("is_active", True)]
    revision = catalog["index_version"].split(":")[-1]
    if not case_list or not re.fullmatch("github-[0-9a-f]{12,40}", revision):
        parser.error("Use a published EvoLinkAI case index")
    snapshot = args.snapshots / (revision + ".zip")
    structured = {row["case_id"]: row["source_id"] for group in structured_template_catalog()["groups"]
                  for row in group["cases"]}
    originals = json.loads(ORIGINALS_DATA.read_text(encoding="utf-8"))
    case_list.extend(get_structured_case(key) for key in structured)
    with zipfile.ZipFile(snapshot) as archive:
        def read(case):
            if case.case_id in structured:
                source = structured[case.case_id]
                path = media_file(args.storage, args.gallery_version, source, "original")
                if not path:
                    raise FileNotFoundError(f"Missing original for {case.case_id}")
                data = path.read_bytes()
                blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
                if originals[str(source)]["git_blob"] != blob:
                    raise ValueError(f"Wrong sample for {case.case_id}")
                return data
            asset = case_preview_asset_path(case.preview_url)
            member = _find_archive_member(archive, asset, snapshot) if asset else None
            if not member:
                raise FileNotFoundError(f"Missing preview for {case.case_id}")
            return archive.read(member)

        count, changed = build_index(case_list, read, args.output, progress=lambda n: print(n, flush=True),
                                     before_publish=check_catalog)
        print(f"Indexed {count} active cases. Encoded {changed}, reused {count - changed}.")


if __name__ == "__main__":
    main()
