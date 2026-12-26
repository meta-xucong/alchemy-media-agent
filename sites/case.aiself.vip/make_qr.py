"""Generate the gallery and exhibit QR codes offline with Pillow and ReportLab."""
from pathlib import Path
from urllib.parse import quote

from PIL import Image
from reportlab.graphics.barcode import qrencoder

PUBLIC = Path(__file__).resolve().parent / "public"


def write_qr(directory):
    path = directory.relative_to(PUBLIC)
    target = "https://case.aiself.vip/" + (quote(path.as_posix()) + "/" if path.parts else "")
    code = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.Q)
    code.addData(target)
    code.make()

    size = code.getModuleCount() + 10
    image = Image.new("1", (size, size), 1)
    for y, row in enumerate(code.modules):
        for x, on in enumerate(row):
            if on:
                image.putpixel((x + 5, y + 5), 0)
    image.resize((size * 24, size * 24), Image.Resampling.NEAREST).save(directory / "qr.png")
    print(target)


if __name__ == "__main__":
    for entry in sorted(PUBLIC.glob("**/index.html")):
        write_qr(entry.parent)
