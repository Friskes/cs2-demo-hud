"""Рисует иконку приложения (радар со стрелкой взгляда и врагом) и сохраняет icon.ico со всеми размерами и icon.png.

Запуск: python tools/make_icon.py [папка]; без аргумента файлы пишутся в корень репозитория.
"""

from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QConicalGradient, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient

ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
ACCENT = QColor(84, 150, 222)
VIEW_DEG = -38.0


def render(size: int) -> QImage:
    """Иконка одного размера; на маленьких размерах без колец и сетки, чтобы не превращалась в пятно."""
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    s = float(size)
    m = s * 0.04
    plate = QRectF(m, m, s - 2 * m, s - 2 * m)
    bg = QLinearGradient(0.0, m, 0.0, s - m)
    bg.setColorAt(0.0, QColor(36, 44, 56))
    bg.setColorAt(1.0, QColor(16, 20, 26))
    p.setPen(Qt.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(plate, s * 0.22, s * 0.22)

    c = QPointF(s / 2.0, s / 2.0)
    radius = s * 0.37
    disc = QPainterPath()
    disc.addEllipse(c, radius, radius)
    fill = QRadialGradient(c, radius)
    fill.setColorAt(0.0, QColor(30, 62, 88))
    fill.setColorAt(1.0, QColor(18, 34, 50))
    p.setBrush(fill)
    p.drawPath(disc)

    p.save()
    p.setClipPath(disc)
    sweep = QConicalGradient(c, -VIEW_DEG + 22.0)
    sweep.setColorAt(0.0, QColor(120, 196, 255, 190))
    sweep.setColorAt(0.16, QColor(120, 196, 255, 0))
    sweep.setColorAt(1.0, QColor(120, 196, 255, 0))
    p.setBrush(sweep)
    p.drawEllipse(c, radius, radius)
    if size >= 32:
        p.setPen(QPen(QColor(ACCENT.red(), ACCENT.green(), ACCENT.blue(), 90), max(1.0, s * 0.012)))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, radius * 0.55, radius * 0.55)
        p.drawLine(QPointF(c.x() - radius, c.y()), QPointF(c.x() + radius, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - radius), QPointF(c.x(), c.y() + radius))
    p.restore()

    p.setPen(QPen(ACCENT, max(1.0, s * 0.045)))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(c, radius, radius)

    ang = math.radians(VIEW_DEG)
    enemy = QPointF(c.x() + math.cos(ang) * radius * 0.7, c.y() + math.sin(ang) * radius * 0.7)
    d = s * (0.095 if size >= 32 else 0.12)
    p.setPen(QPen(QColor(12, 14, 18), max(1.0, s * 0.02)))
    p.setBrush(QColor(242, 64, 58))
    p.drawPolygon(QPolygonF([QPointF(enemy.x(), enemy.y() - d), QPointF(enemy.x() + d, enemy.y()),
                             QPointF(enemy.x(), enemy.y() + d), QPointF(enemy.x() - d, enemy.y())]))

    a = s * (0.18 if size >= 32 else 0.23)
    p.save()
    p.translate(c)
    p.rotate(VIEW_DEG + 90.0)
    chevron = QPolygonF([QPointF(0.0, -a), QPointF(a * 0.72, a * 0.78), QPointF(0.0, a * 0.38), QPointF(-a * 0.72, a * 0.78)])
    p.setPen(QPen(QColor(12, 14, 18, 220), max(1.0, s * 0.025)))
    p.setBrush(QColor(246, 248, 250))
    p.drawPolygon(chevron)
    p.restore()
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(data)


def write_ico(path: Path, images: list[QImage]):
    """ICO из PNG-кадров (Windows Vista и новее читает их напрямую): заголовок, каталог размеров, данные."""
    blobs = [png_bytes(img) for img in images]
    offset = 6 + 16 * len(blobs)
    header = struct.pack("<HHH", 0, 1, len(blobs))
    entries = b""
    for img, blob in zip(images, blobs):
        side = img.width() if img.width() < 256 else 0
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
    path.write_bytes(header + entries + b"".join(blobs))


def main(argv: list[str]) -> int:
    out_dir = Path(argv[0]) if argv else Path(__file__).resolve().parent.parent
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    images = [render(size) for size in ICO_SIZES]
    write_ico(out_dir / "icon.ico", images)
    images[-1].save(str(out_dir / "icon.png"), "PNG")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
