"""Rebuild the public Node kit from the exact website examples. Requires Node 18+."""
from io import BytesIO
import json
from pathlib import Path
import subprocess
import zipfile


ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = ROOT / "src_skeleton/app/static/downloads"
OUTPUT = DOWNLOADS / "alchemy-developer-kit.zip"
EXTRACT = """
import { guideSource, apiGenerationExample } from "./scripts/developer_api_examples.mjs";
console.log(JSON.stringify({
  "v2.mjs": guideSource("v2-api-submit-example"),
  "v1-lab.mjs": guideSource("v1-lab-api-submit-example"),
  "v3.mjs": apiGenerationExample("https://alchemy.aiself.vip"),
}));
"""


def build():
    examples = json.loads(subprocess.check_output(
        ["node", "--input-type=module", "-e", EXTRACT], cwd=ROOT, encoding="utf-8",
    ))
    files = {
        "ALCHEMY_OPENAPI.json": (DOWNLOADS / "ALCHEMY_OPENAPI.json").read_text(encoding="utf-8"),
        "README.md": (DOWNLOADS / "ALCHEMY_DEVELOPER_API.md").read_text(encoding="utf-8"),
        "README.en.md": (DOWNLOADS / "ALCHEMY_DEVELOPER_API.en.md").read_text(encoding="utf-8"),
        **{name: (ROOT / "scripts/developer-kit" / name).read_text(encoding="utf-8")
           for name in ("check.mjs", "run.mjs", "demo.mjs")},
        **examples,
    }
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, content in files.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content.replace("\r\n", "\n").rstrip() + "\n")
    return buf.getvalue()


if __name__ == "__main__":
    OUTPUT.write_bytes(build())
