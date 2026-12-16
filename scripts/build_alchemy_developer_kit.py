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
# Unlike copying the generation example, unpacking a starter kit invites running
# every file. Require an explicit opt-in before the first request in this CLI.
V3_GUARD = """if (process.argv[2] !== "--generate") {
  console.log("No request sent. Paid generation requires: node v3.mjs --generate [task.json]");
  process.exit(0);
}
process.argv.splice(2, 1);
"""


def build():
    examples = json.loads(subprocess.check_output(
        ["node", "--input-type=module", "-e", EXTRACT], cwd=ROOT, encoding="utf-8",
    ))
    examples["v3.mjs"] = V3_GUARD + examples["v3.mjs"]
    files = {
        "README.md": (DOWNLOADS / "ALCHEMY_DEVELOPER_API.md").read_text(encoding="utf-8"),
        "README.en.md": (DOWNLOADS / "ALCHEMY_DEVELOPER_API.en.md").read_text(encoding="utf-8"),
        "check.mjs": (ROOT / "scripts/developer-kit/check.mjs").read_text(encoding="utf-8"),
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
