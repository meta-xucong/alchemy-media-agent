"""Package the approved single-file lecture and extract its own still cover."""
import base64
import re
import sys
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "public" / "ai-business"
HEAD = """<link rel="icon" href="../mark.svg">
    <link rel="canonical" href="https://case.aiself.vip/ai-business/">
    <meta property="og:url" content="https://case.aiself.vip/ai-business/">
    <meta property="og:image" content="https://case.aiself.vip/ai-business/cover.webp">
    <style>
      #to-gallery { display:inline-flex; align-items:center; gap:5px; padding:0 6px;
        color:#e1d9df; min-height:36px; font-size:clamp(13px,1.04cqw,18px) }
      #to-gallery:hover { color:#ffb58c }
      #reader > #to-gallery { margin:6px 14px }
      :fullscreen #to-gallery { display:none }
      @media print { #to-gallery { display:none } }
    </style>"""

# Keep the link available in the plain reader. Once the interactive toolbar
# mounts, move that same link inside it without rewriting the bundled app.
NAV = """<a id="to-gallery" href="../" title="返回案例展厅" aria-label="返回案例展厅">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        stroke-width="1.8" aria-hidden="true"><path d="M20 12H4m7-7-7 7 7 7"/></svg>展厅
    </a>
    <script>
      const root = document.getElementById('root');
      const toolbar = new MutationObserver(() => {
        const controls = root.querySelector('.utilities');
        if (controls) {
          controls.prepend(document.getElementById('to-gallery'));
          toolbar.disconnect();
        }
      });
      toolbar.observe(root, {childList: true});
    </script>"""


def package(source):
    html = source.read_text(encoding="utf-8-sig")
    cover = re.search(r'<img[^>]+src="data:image/webp;base64,([\w+/=]+)"', html)
    icon, reader = '<link rel="icon" href="data:,">', '<article id="reader">'
    if not cover or html.count(icon) != 1 or html.count(reader) != 1:
        raise ValueError("Unexpected lecture format. Review the cover and navigation before importing.")
    if re.search(r'file:///|://(?:127\.0\.0\.1|localhost|192\.168\.)', html):
        raise ValueError("Local URL in lecture")
    image = base64.b64decode(cover[1], validate=True)
    # Leave the CSS sibling selector between the app and fallback intact.
    html = html.replace(icon, HEAD).replace(reader, reader + NAV)
    page = "\n".join(line.rstrip(" \t") for line in html.split("\n"))
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "index.html").write_text(page, encoding="utf-8", newline="\n")
    (OUTPUT / "cover.webp").write_bytes(image)


if __name__ == "__main__":
    package(Path(sys.argv[1]))
