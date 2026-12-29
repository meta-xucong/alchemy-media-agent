"""Rebuild the public Node kit and its Nginx cache allowlist. Requires Node 18+."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import zipfile


ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = ROOT / "src_skeleton/app/static/downloads"
OUTPUT = DOWNLOADS / "alchemy-developer-kit.zip"
NGINX = ROOT / "alchemy-media-agent.nginx.conf"
V2_DATA = ROOT / "custom_media_agent_2_0/provider_data"
EXTRACT = """
import { guideSource, apiGenerationExample } from "./scripts/developer_api_examples.mjs";
console.log(JSON.stringify({
  "v2.mjs": guideSource("v2-api-submit-example"),
  "v1-lab.mjs": guideSource("v1-lab-api-submit-example"),
  "v3.mjs": apiGenerationExample("https://alchemy.aiself.vip"),
}));
"""


def chinese_card_module():
    """Bundle the same copy for sites with cached rows or an older API server."""
    copy = json.loads((V2_DATA / "case_cards_zh.json").read_text(encoding="utf-8"))
    catalog = json.loads((V2_DATA / "structured_templates.json").read_text(encoding="utf-8"))
    copy["groups"] = [
        [group["category"], group["style_tags"] + group["use_case_tags"],
         [card["upstream_id"] for card in group["cases"] if card["rights"] == "alchemy_original_layout"]]
        for group in catalog["groups"]
    ]
    source = (ROOT / "scripts/developer-kit/v2-cards.zh-CN.mjs.in").read_text(encoding="utf-8")
    return source.replace("__V2_ZH_COPY__", json.dumps(copy, separators=(",", ":"), ensure_ascii=False))


def build():
    examples = json.loads(subprocess.check_output(
        ["node", "--input-type=module", "-e", EXTRACT], cwd=ROOT, encoding="utf-8",
    ))
    files = {
        "ALCHEMY_OPENAPI.json": (DOWNLOADS / "ALCHEMY_OPENAPI.json").read_text(encoding="utf-8"),
        "README.md": (DOWNLOADS / "ALCHEMY_DEVELOPER_API.md").read_text(encoding="utf-8"),
        "README.en.md": (DOWNLOADS / "ALCHEMY_DEVELOPER_API.en.md").read_text(encoding="utf-8"),
        "v2-cards.zh-CN.mjs": chinese_card_module(),
        **{name: (ROOT / "scripts/developer-kit" / name).read_text(encoding="utf-8")
           for name in ("check.mjs", "run.mjs", "demo.mjs", "ownership.mjs",
                        "customer-orders.mjs", "sqlite-orders.mjs")},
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


def cache_config(source, kit):
    # Match the full request, including exactly one version. Short anchored
    # regexes avoid changing map_hash_bucket_size for the longer guide URLs.
    start = "map $request_uri $alchemy_developer_cache {"
    if source.count(start) != 1:
        raise ValueError("Expected one developer download cache map")
    before, block = source.split(start)
    _, after = block.split("\n}", 1)
    rules = ['    default "no-store";']
    files = ("ALCHEMY_DEVELOPER_API.md", "ALCHEMY_DEVELOPER_API.en.md", "ALCHEMY_OPENAPI.json", OUTPUT.name)
    for name in files:
        data = kit if name == OUTPUT.name else (DOWNLOADS / name).read_bytes()
        digest = sha256(data).hexdigest()[:16]
        path = name.replace(".", "[.]")
        rules.append(f'    "~^/static/downloads/{path}[?]v={digest}$" "public, max-age=2592000, immutable";')
    return before + start + "\n" + "\n".join(rules) + "\n}" + after


if __name__ == "__main__":
    kit = build()
    current = NGINX.read_text(encoding="utf-8")
    updated = cache_config(current, kit)
    OUTPUT.write_bytes(kit)
    if current != updated:
        NGINX.write_bytes(updated.encode("utf-8"))
