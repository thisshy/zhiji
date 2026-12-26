"""Render the application's original hill-and-sun mark for Windows and Android."""

from pathlib import Path

from PIL import Image
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

assets = Path(__file__).resolve().parents[1] / "web" / "public"
svg = QSvgRenderer(QByteArray((assets / "mark.svg").read_bytes()))
image = QImage(1024, 1024, QImage.Format.Format_ARGB32)
image.fill(QColor(0, 0, 0, 0))
brush = QPainter(image)
svg.render(brush)
brush.end()
rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
icon = Image.frombytes("RGBA", (1024, 1024), bytes(rgba.constBits()))
for size in (192, 512):
    icon.resize((size, size), Image.Resampling.LANCZOS).save(assets / f"icon-{size}.png")
icon.save(assets / "icon.ico", sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)])
