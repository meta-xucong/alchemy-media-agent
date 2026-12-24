"""Explicit search weight staging. Not imported by the API and never run during a query."""
import argparse
from pathlib import Path
import sys
import tempfile

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.case_vectors import REVISIONS, WEIGHTS, digest, model_root


def prepare(root: Path, kind: str, verify_only: bool):
    model, name, checksum = WEIGHTS[kind]
    path = root / model / name
    if path.is_file() and digest(path) == checksum:
        return path
    if verify_only:
        raise ValueError(f"Missing or mismatched {path}")
    location = name if name.endswith(".json") else "onnx/" + name
    url = f"https://huggingface.co/Xenova/{model}/resolve/{REVISIONS[model]}/{location}"
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        part = Path(tmp) / "download"
        with httpx.stream("GET", url, follow_redirects=True, timeout=180) as response, part.open("wb") as target:
            response.raise_for_status()
            for chunk in response.iter_bytes():
                target.write(chunk)
        if digest(part) != checksum:
            raise ValueError(f"Invalid checksum for {name}")
        part.replace(path)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify locally, never download")
    parser.add_argument("--builder", action="store_true", help="Also include the offline CLIP label encoder")
    args = parser.parse_args()
    for name in WEIGHTS if args.builder else ("language", "tokenizer", "vision"):
        print(prepare(model_root(), name, args.check))
