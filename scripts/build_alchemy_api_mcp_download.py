"""Build the user-downloadable, source-aligned Alchemy HTTP MCP bundle."""
from __future__ import annotations

from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "services" / "alchemy_codex_local_adapter"
OUTPUT = ROOT / "src_skeleton" / "app" / "static" / "downloads" / "alchemy-api-mcp-v1.zip"
PUBLIC_GUIDE = OUTPUT.parent / "ALCHEMY_MCP_INSTALL.md"
PUBLIC_GUIDE_EN = OUTPUT.parent / "ALCHEMY_MCP_INSTALL.en.md"
PACKAGE = "alchemy_api_mcp"


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    files = {
        f"{PACKAGE}/__init__.py": b'"""Alchemy API MCP download package."""\n',
        f"{PACKAGE}/server.py": (ADAPTER / "standalone_api_mcp.py").read_bytes(),
        f"{PACKAGE}/product_tools.py": (ADAPTER / "product_tools.py").read_bytes(),
        f"{PACKAGE}/mcp_http.py": (ADAPTER / "mcp_http.py").read_bytes(),
        f"{PACKAGE}/ingress.py": (ADAPTER / "ingress.py").read_bytes(),
        f"{PACKAGE}/versioned_tools.py": (ADAPTER / "versioned_tools.py").read_bytes(),
        f"{PACKAGE}/alchemy_settlement.py": (ROOT / "alchemy_settlement.py").read_bytes(),
        f"{PACKAGE}/alchemy_v3_wire.py": (ROOT / "alchemy_v3_wire.py").read_bytes(),
        f"{PACKAGE}/workbench_panel.py": (ADAPTER / "workbench_panel.py").read_bytes(),
        f"{PACKAGE}/workbench_panel_host.js": (ADAPTER / "workbench_panel_host.js").read_bytes(),
        "README.md": (ROOT / "docs" / "ALCHEMY_MCP_INSTALL.md").read_bytes(),
        "README.en.md": (ROOT / "docs" / "ALCHEMY_MCP_INSTALL.en.md").read_bytes(),
    }
    static = ROOT / "src_skeleton" / "app" / "static"
    for filename in (
        "codex-workbench.html", "codex-workbench.css", "codex-workbench.mjs", "codex-workbench-state.mjs", "lab-quantity.js",
        "v2-structured-library.js", "v2-structured-library.css",
        "alchemy-logo.js",
        "alchemy-locale.css", "alchemy-locale-en.js", "alchemy-locale.js",
        "codex-lab-chrome-v1.jpg", "codex-lab-copper-v1.jpg", "codex-lab-lacquer-v1.jpg",
    ):
        files[f"{PACKAGE}/workbench_assets/{filename}"] = (static / filename).read_bytes()
    for logo in sorted((static / "alchemy-logo").glob("*.webp")):
        files[f"{PACKAGE}/workbench_assets/alchemy-logo/{logo.name}"] = logo.read_bytes()
    guide = files["README.md"]
    PUBLIC_GUIDE.write_bytes(guide)
    PUBLIC_GUIDE_EN.write_bytes(files["README.en.md"])
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    print(f"Built {OUTPUT} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
