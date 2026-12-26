"""Scalable, locally drawn interface icons."""

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

LOGO = str(Path(__file__).with_name("logo.png"))
GREEN = "#087B6B"
INK = "#172D3B"
MUTED = "#5E7280"
COLORS = {
    "all": INK,
    "same": GREEN,
    "recorded": GREEN,
    "missing": "#C03E36",
    "changed": "#AE5B08",
    "extra": "#3766B1",
    "unverified": "#8053AC",
}
TINTS = {
    "all": "#E7EFF1",
    "same": "#E2F6EF",
    "recorded": "#E2F6EF",
    "missing": "#FDE9E7",
    "changed": "#FFF0D9",
    "extra": "#E8F0FE",
    "unverified": "#F3EAFC",
}


def stroke(p, color, width=1.8):
    p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)


def line(p, *points):
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    p.drawPath(path)


def tile(p, rect, radius, color):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(*rect), radius, radius)


def folder(p, blue):
    dark, bright = ("#6495DD", "#8BB9FC") if blue else ("#EDA731", "#FFCE67")
    tile(p, (1, 3, 10, 7), 2, dark)
    tile(p, (1, 5.6, 22, 15), 2.2, dark)
    tile(p, (3.1, 7.3, 17.8, 9), 1, "#FFFFFF")
    tile(p, (0.5, 9, 23, 12.5), 2, bright)


@lru_cache(maxsize=96)
def graphic(name, size=18, color=MUTED):
    canvas = QPixmap(size * 3, size * 3)
    canvas.fill(Qt.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 8, size / 8)
    stroke(p, color)
    if name in ("source", "backup"):
        folder(p, name == "backup")
    elif name in ("file", "reference"):
        line(p, (5, 2), (14, 2), (19, 7), (19, 22), (5, 22), (5, 2))
        line(p, (14, 2), (14, 7), (19, 7))
        line(p, (9, 12), (15, 12))
        line(p, (9, 16), (13, 16))
    elif name == "swap":
        line(p, (3, 8), (20, 8), (16, 4))
        line(p, (21, 16), (4, 16), (8, 20))
    elif name in ("down", "csv"):
        line(p, (12, 3), (12, 15))
        line(p, (7, 10), (12, 15), (17, 10))
        line(p, (4, 15), (4, 20), (20, 20), (20, 15))
    elif name == "go":
        line(p, (4, 12), (20, 12))
        line(p, (13, 5), (20, 12), (13, 19))
    elif name == "search":
        p.drawEllipse(QPointF(10, 10), 6.8, 6.8)
        line(p, (15, 15), (21, 21))
    elif name == "close":
        line(p, (6, 6), (18, 18))
        line(p, (6, 18), (18, 6))
    elif name == "help":
        p.drawEllipse(QPointF(12, 12), 9.4, 9.4)
        path = QPainterPath(QPointF(9, 9))
        path.cubicTo(9.2, 5, 16.2, 5.5, 15, 10)
        path.cubicTo(14.6, 11.6, 12, 11.7, 12, 14)
        p.drawPath(path)
        p.drawPoint(QPointF(12, 17.2))
    elif name == "globe":
        p.drawEllipse(QPointF(12, 12), 9.4, 9.4)
        p.drawEllipse(QPointF(12, 12), 4, 9.4)
        line(p, (3, 12), (21, 12))
    elif name == "shield":
        line(
            p,
            (12, 2),
            (20, 5),
            (20, 11),
            (18, 16),
            (15, 19),
            (12, 21),
            (9, 19),
            (6, 16),
            (4, 11),
            (4, 5),
            (12, 2),
        )
        line(p, (8, 11), (11, 14), (16, 9))
    elif name == "arrow":
        line(p, (9, 6), (15, 12), (9, 18))
    elif name == "repeat":
        p.drawArc(QRectF(3, 3, 18, 18), 95 * 16, 285 * 16)
        line(p, (15, 3), (21, 7), (21, 1))
    elif name == "empty":
        tile(p, (0.5, 0.5, 23, 23), 11.5, "#ECF8F4")
        p.translate(2.3, 3)
        p.scale(0.76, 0.76)
        folder(p, True)
        tile(p, (12, 11, 13, 13), 6.5, "#FFFFFF")
        tile(p, (13, 12, 11, 11), 5.5, GREEN)
        stroke(p, "#FFFFFF", 1.4)
        line(p, (16, 17.4), (18, 19.4), (21, 16))
    elif name in COLORS:
        p.setBrush(QColor(COLORS[name]))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(12, 12), 10, 10)
        stroke(p, "#FFFFFF", 2.2)
        if name in ("same", "recorded"):
            line(p, (7, 12), (11, 15.5), (17, 9))
        elif name == "extra":
            line(p, (7.5, 12), (16.5, 12))
            line(p, (12, 7.5), (12, 16.5))
        elif name == "missing":
            line(p, (7.5, 12), (16.5, 12))
        else:
            line(p, (12, 7), (12, 12.8))
            p.drawPoint(QPointF(12, 16.7))
    p.end()
    canvas.setDevicePixelRatio(3)
    return canvas


def icon(*args):
    return QIcon(graphic(*args))


STYLE = """
QWidget { color: #172D3B; font-size: 14px; }
QWidget#window { background: #F4F7F8; }
QFrame#top { background: white; border-bottom: 1px solid #DFE6E9; }
QFrame#panel { background: white; border: 1px solid #DCE5E8; border-radius: 16px; }
QFrame#tile { background: #F4F7F8; border-radius: 10px; }
QLabel { background: transparent; }
QLabel#brand { font-size: 22px; font-weight: 750; letter-spacing: -0.6px; }
QLabel#heading { font-size: 21px; font-weight: 650; }
QLabel#title { font-size: 18px; font-weight: 650; }
QLabel#sub { color: #627683; font-size: 13px; }
QLabel#hint { color: #627683; font-size: 12px; }
QLabel#badge { color: #067160; font-size: 12px; font-weight: 600; background: #E5F6F0; border-radius: 6px; padding: 4px 9px; }
QPushButton { background: white; border: 1px solid #D5DFE3; padding: 8px 13px; border-radius: 8px; font-size: 13px; font-weight: 550; }
QPushButton:hover { background: #EDF6F4; color: #006F61; border-color: #98C8BD; }
QPushButton:pressed { background: #D7EDE7; }
QPushButton:disabled { background: #F1F4F6; color: #8999A2; border-color: #E1E7EA; }
QPushButton:focus, QLineEdit:focus { border: 1px solid #15947F; }
QPushButton#flat { background: transparent; color: #4D6371; border: 1px solid transparent; padding: 7px 9px; }
QPushButton#flat:hover, QPushButton#flat:focus { background: #EEF4F5; color: #087B6B; }
QPushButton#tab { background: transparent; border: 0; border-radius: 0; padding: 11px 3px; border-bottom: 3px solid transparent; color: #617580; font-size: 15px; font-weight: 550; }
QPushButton#tab:checked { border-bottom-color: #078371; color: #006E60; font-weight: 700; }
QPushButton#tab:hover, QPushButton#tab:focus { color: #008A75; }
QPushButton#primary { padding: 10px 18px; background: #007C6A; border: 1px solid #007161; color: white; font-size: 15px; font-weight: 650; border-radius: 10px; }
QPushButton#primary:hover, QPushButton#primary:focus { background: #006758; }
QPushButton#primary:disabled { background: #CFDEDC; border: 1px solid #CFDEDC; color: #597572; }
QPushButton#text { background: #E9F7F2; color: #037565; border: 1px solid #D5EEE6; padding: 9px 18px; }
QPushButton#text:hover { background: #D7F1E7; }
QPushButton#pick { background: white; border: 1px solid #D4E1E4; border-radius: 13px; padding: 0px; }
QPushButton#pick:hover, QPushButton#pick:focus, QPushButton#pick[drag="true"] { background: #F2FBF8; border: 1px solid #15947F; }
QCheckBox { spacing: 7px; color: #4E6572; font-size: 13px; }
QLineEdit { border: 1px solid #DAE3E7; border-radius: 8px; padding: 6px; background: white; color: #263F4D; font-size: 13px; selection-background-color: #007C6A; }
QProgressBar { background: #E7EFF0; border: 0; border-radius: 5px; }
QProgressBar::chunk { background: #0DA68D; border-radius: 5px; }
QTableView { border: none; background: white; outline: none; selection-background-color: #E6F6F1; selection-color: #172D3B; padding: 0; }
QTableView::item { padding: 0 7px; border-bottom: 1px solid #EEF2F4; }
QTableView::item:hover { background: #F5FAFA; }
QHeaderView { background: #F4F7F8; border: none; }
QHeaderView::section { background: #F4F7F8; border: none; color: #60727F; font-size: 12px; font-weight: 550; padding: 0px 10px; }
QToolTip { color: #FFFFFF; background: #203C49; border: 0; padding: 5px; }
"""
