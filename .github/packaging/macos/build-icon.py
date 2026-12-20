"""Render the app SVG into a macOS iconset; build-icon.sh turns it into .icns.

Usage: python build-icon.py SOURCE.svg OUTPUT.iconset
"""
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication, QImage, QPainter
from PyQt6.QtSvg import QSvgRenderer

# iconutil requires exactly these names: 1x and 2x for each logical size.
SIZES = (16, 32, 128, 256, 512)


def iconset_entries():
    for size in SIZES:
        yield f"icon_{size}x{size}.png", size
        yield f"icon_{size}x{size}@2x.png", size * 2


def render(source, destination):
    renderer = QSvgRenderer(str(source))
    if not renderer.isValid():
        raise SystemExit(f"Invalid SVG: {source}")
    destination.mkdir(parents=True, exist_ok=True)
    for name, pixels in iconset_entries():
        image = QImage(pixels, pixels, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        renderer.render(painter)
        painter.end()
        if not image.save(str(destination / name), "PNG"):
            raise SystemExit(f"Could not write {destination / name}")


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__.strip())
    app = QGuiApplication.instance() or QGuiApplication(argv[:1])
    render(Path(argv[1]), Path(argv[2]))
    del app


if __name__ == "__main__":
    main(sys.argv)
