"""Fast checks for an exported gallery, before uploading the public directory."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

from PIL import Image
import zxingcpp

root = Path(__file__).resolve().parent / "public"
base = "https://case.aiself.vip/"


class Page(HTMLParser):
    def __init__(self, file):
        super().__init__()
        self.elements = []
        self.feed(file.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def with_class(self, name):
        return [attrs for _, attrs in self.elements if name in attrs.get("class", "").split()]


gallery = Page(root / "index.html")
links = [tag["href"] for tag in gallery.with_class("open")]
assert links and len(links) == len(set(links)) == len(gallery.with_class("case"))
assert len(gallery.with_class("share-case")) == len(links)
for link in ["./", *links]:
    assert link.endswith("/") and urljoin(base, link).startswith(base)
    directory = root / link
    assert (directory / "index.html").is_file()
    code = zxingcpp.read_barcode(Image.open(directory / "qr.png").convert("L"))
    assert code and code.text == urljoin(base, link)
    print("QR OK", code.text)

lecture = Page(root / "ai-business" / "index.html")
ids = [attrs.get("id") for _, attrs in lecture.elements]
# The original reader uses #root:not(:empty) + #reader to hide the static text.
assert ids[ids.index("root") + 1] == "reader", "Keep the fallback adjacent to the interactive root"
assert len(lecture.with_class("lesson")) == 12
assert len(lecture.with_class("point-copy")) == 48
print("Lecture reader OK")
