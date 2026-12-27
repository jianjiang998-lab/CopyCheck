"""Scalable, locally drawn interface icons."""

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

LOGO = str(Path(__file__).with_name("logo.png"))
GREEN = "#00796D"
INK = "#182B3C"
MUTED = "#607387"
COLORS = {
    "all": INK,
    "duplicate": "#275DB3",
    "review": "#975108",
    "same": GREEN,
    "recorded": GREEN,
    "missing": "#C23447",
    "changed": "#A95706",
    "extra": "#2F63B9",
    "unverified": "#7648A1",
}
TINTS = {
    "all": "#E7EFF1",
    "duplicate": "#E8F1FF",
    "review": "#FFF1DC",
    "same": "#E1F6EF",
    "recorded": "#E1F6EF",
    "missing": "#FFEAED",
    "changed": "#FFF0DA",
    "extra": "#E8F1FF",
    "unverified": "#F2EAFC",
}
ACCENTS = {
    "duplicate": "#568BEE",
    "same": "#10A88B",
    "recorded": "#10A88B",
    "missing": "#EF6773",
    "changed": "#F6AA3D",
    "extra": "#568BEE",
    "unverified": "#9466CF",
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


def gradient(x, y, x2, y2, *colors):
    brush = QLinearGradient(x, y, x2, y2)
    for i, color in enumerate(colors):
        brush.setColorAt(i / (len(colors) - 1), QColor(color))
    return brush


def soft_shadow(p, x, y, w, h, color):
    p.save()
    p.translate(x, y)
    p.scale(w, h)
    shade = QRadialGradient(0, 0, 1)
    shade.setColorAt(0, QColor(color))
    shade.setColorAt(1, QColor("transparent"))
    p.setBrush(shade)
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(0, 0), 1, 1)
    p.restore()


def artwork(p, kind):
    """Stack of papers, back tab and folded lip. Coordinates use a 144 x 120 canvas."""
    blue = kind == "backup"
    back, face, edge = (
        (("#6EAEFF", "#2463D3"), ("#B2E0FF", "#75B9FF", "#4888F1"), "#2A64CE")
        if blue
        else (("#FFC457", "#E48013"), ("#FFE6A1", "#FFD068", "#FFAF3C"), "#E58F19")
    )
    soft_shadow(p, 72, 104, 68, 12, "#380F3E59")
    p.setPen(Qt.NoPen)
    if kind != "reference":
        flap = QPainterPath(QPointF(18, 33))
        flap.quadTo(18, 23, 28, 23)
        flap.lineTo(54, 23)
        flap.cubicTo(63, 23, 63, 33, 72, 33)
        flap.lineTo(116, 33)
        flap.quadTo(126, 33, 126, 43)
        flap.lineTo(126, 94)
        flap.quadTo(126, 104, 116, 104)
        flap.lineTo(28, 104)
        flap.quadTo(18, 104, 18, 94)
        flap.closeSubpath()
        p.setBrush(gradient(41, 23, 70, 97, *back))
        p.drawPath(flap)
    else:
        p.save()
        p.translate(72, 61)
        p.rotate(-10)
        tile(p, (-38, -43, 73, 90), 8, "#59C6AE")
        p.restore()
    p.save()
    p.translate(72, 61)
    if kind == "reference":
        p.rotate(6)
        p.setPen(QPen(QColor("#B6DCD9"), 1.2))
        p.setBrush(gradient(10, -50, 10, 46, "#FFFFFF", "#E6F9F4"))
        p.drawRoundedRect(QRectF(-34, -49, 73, 90), 8, 8)
        for i, w in enumerate([28, 21, 27]):
            y = i * 20 - 24
            stroke(p, GREEN, 3)
            line(p, (-21, y), (-18, y + 3), (-12, y - 4))
            stroke(p, "#77B7B0", 3)
            line(p, (-4, y), (w, y))
        p.restore()
        return
    p.rotate(-8)
    tile(p, (-40, -29, 81, 58), 5, "#FFFFFF" if blue else "#FFFAEB")
    p.rotate(12)
    tile(p, (-44, -23, 86, 61), 5, "#D6EBFF" if blue else "#FFEDC0")
    p.rotate(-6)
    tile(p, (-40, -17, 83, 56), 4, "#FFFFFF")
    tile(p, (-32, -10, 36, 3), 1.5, "#DDE7F1")
    p.restore()
    lip = QPainterPath(QPointF(12, 65))
    lip.quadTo(11, 56, 21, 56)
    lip.lineTo(76, 56)
    lip.cubicTo(86, 56, 86, 48, 96, 48)
    lip.lineTo(123, 48)
    lip.quadTo(134, 48, 132, 59)
    lip.lineTo(126, 96)
    lip.quadTo(125, 104, 116, 104)
    lip.lineTo(28, 104)
    lip.quadTo(19, 104, 18, 96)
    lip.closeSubpath()
    p.setBrush(gradient(56, 49, 63, 105, *face))
    p.setPen(QPen(QColor("#66" + edge[1:]), 0.8))
    p.drawPath(lip)
    highlight = QPainterPath(QPointF(15, 60))
    highlight.quadTo(17, 57, 22, 57)
    highlight.lineTo(76, 57)
    highlight.cubicTo(86, 57, 86, 49, 96, 49)
    highlight.lineTo(123, 49)
    stroke(p, "#ABFFFFFF", 1.5)
    p.drawPath(highlight)


@lru_cache(maxsize=16)
def illustration(kind, size):
    canvas = QPixmap(size * 3, round(size * 2.5))
    canvas.fill(Qt.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 48, size / 48)
    if kind == "folder":
        for dx, dy, name in ((1, -2, "backup"), (31, 25, "source")):
            p.save()
            p.translate(dx, dy)
            p.scale(0.80, 0.80)
            artwork(p, name)
            p.restore()
    else:
        artwork(p, kind)
    p.end()
    canvas.setDevicePixelRatio(3)
    return canvas


@lru_cache(maxsize=96)
def graphic(name, size=18, color=MUTED):
    canvas = QPixmap(size * 3, size * 3)
    canvas.fill(Qt.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 8, size / 8)
    stroke(p, color)
    if name in ("source", "backup"):
        p.scale(1 / 6, 1 / 6)
        p.translate(0, 12)
        artwork(p, name)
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
        p.drawArc(QRectF(3, 3, 18, 18), 36 * 16, 320 * 16)
        line(p, (13, 7), (20, 7), (20, 1))
    elif name == "play":
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.setBrush(QColor(color))
        line(p, (10, 8.5), (15.5, 12), (10, 15.5), (10, 8.5))
    elif name == "plus":
        line(p, (5, 12), (19, 12))
        line(p, (12, 5), (12, 19))
    elif name == "compare":
        p.drawRoundedRect(QRectF(3, 3, 13, 14), 2, 2)
        line(p, (8, 20.5), (20.5, 20.5), (20.5, 8))
        line(p, (6.5, 10), (8.7, 12.2), (13, 7.7))
    elif name == "snapshot":
        p.drawRoundedRect(QRectF(4, 4, 16, 17), 2, 2)
        line(p, (9, 3), (15, 3), (15, 6), (9, 6), (9, 3))
        line(p, (8, 11), (16, 11))
        line(p, (8, 15), (13, 15))
    elif name == "verify":
        p.drawEllipse(QPointF(10.5, 10.5), 7.8, 7.8)
        line(p, (16, 16), (21, 21))
        line(p, (7, 10.5), (9.5, 13), (14, 8.5))
    elif name in ("copy", "duplicates"):
        p.drawRoundedRect(QRectF(8, 8, 13, 13), 2, 2)
        line(p, (4, 16), (3, 16), (3, 3), (16, 3), (16, 4))
    elif name == "locate":
        line(p, (15, 3), (21, 3), (21, 9))
        line(p, (21, 3), (11, 13))
        line(p, (10, 5), (4, 5), (4, 20), (19, 20), (19, 14))
    elif name == "check":
        line(p, (5, 12), (10, 17), (19, 7))
    elif name == "pause":
        stroke(p, color, 3)
        line(p, (8, 5), (8, 19))
        line(p, (16, 5), (16, 19))
    elif name == "clock":
        p.drawEllipse(QPointF(12, 12), 9, 9)
        line(p, (12, 7), (12, 12), (16, 14))
    elif name in COLORS:
        p.setBrush(QColor(COLORS[name]))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(12, 12), 10, 10)
        stroke(p, "#FFFFFF", 2.2)
        if name in ("same", "recorded"):
            line(p, (7, 12), (11, 15.5), (17, 9))
        elif name == "duplicate":
            p.drawRoundedRect(QRectF(10, 10, 7, 7), 1, 1)
            line(p, (7, 13), (7, 7), (13, 7))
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
QWidget { color: #182B3C; font-size: 14px; }
QWidget#window { background: #F5F8FA; }
QFrame#top { background: white; border-bottom: 1px solid #DFE7EB; }
QFrame#panel { background: white; border: 1px solid #DBE4EA; border-radius: 16px; }
QFrame#tile { background: #F5F8FA; border: 1px solid #E7EDF1; border-radius: 12px; }
QFrame#switcher { background: #F0F4F6; border: 1px solid #E8EEF1; border-radius: 12px; }
QFrame#line { background: #DFE7EC; }
QLabel { background: transparent; }
QLabel#brand { font-size: 22px; font-weight: 750; letter-spacing: -0.7px; }
QLabel#heading { font-size: 27px; font-weight: 700; letter-spacing: -0.5px; }
QLabel#title { font-size: 19px; font-weight: 650; }
QLabel#sub { color: #607387; font-size: 14px; }
QLabel#hint { color: #63778A; font-size: 13px; }
QLabel#badge { color: #007268; font-size: 12px; font-weight: 600; background: #E2F5EF; border-radius: 6px; padding: 4px 9px; }
QLabel#path { color: #213D4D; font-weight: 600; font-size: 15px; }
QLabel#hash { color: #385569; font-family: Menlo, Consolas, monospace; font-size: 13px; }
QScrollArea#inspector { background: transparent; border: none; }
QPushButton { background: white; border: 1px solid #D5E0E6; padding: 9px 14px; border-radius: 9px; font-size: 13px; font-weight: 550; }
QPushButton:hover { background: #F0FAF7; color: #006F61; border-color: #83BFB5; }
QPushButton:pressed { background: #D7EDE7; }
QPushButton:disabled { background: #F1F4F6; color: #8999A2; border-color: #E1E7EA; }
QPushButton:focus, QLineEdit:focus { border: 1px solid #15947F; }
QPushButton#flat { background: transparent; color: #486073; border: 1px solid transparent; padding: 7px 8px; }
QPushButton#flat:hover, QPushButton#flat:focus { background: #E9F1F3; color: #087B6B; }
QPushButton#flat:disabled { color: #8F9EAB; }
QPushButton#tab { background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 8px 10px; color: #586C7E; font-size: 14px; font-weight: 550; }
QPushButton#tab:hover { color: #007568; background: #E8EFF1; }
QPushButton#tab:checked { background: white; border-color: #DCE6E9; color: #00796D; font-weight: 650; }
QPushButton#tab:focus { border-color: #87C4BA; }
QPushButton#primary, QPushButton#export { padding: 9px 16px; background: #007E70; border: 1px solid #007569; color: white; font-size: 15px; font-weight: 600; border-radius: 10px; }
QPushButton#export { font-size: 13px; border-radius: 9px; }
QPushButton#primary:hover, QPushButton#export:hover { background: #006D62; }
QPushButton#primary:focus, QPushButton#export:focus { border-color: #064D47; }
QPushButton#primary[running="true"] { background: #FFF2F2; color: #AC3441; border: 1px solid #FCCFD4; }
QPushButton#primary[running="true"]:hover { background: #FFE7E8; }
QPushButton#primary:pressed, QPushButton#export:pressed { background: #00564D; }
QPushButton#primary:disabled { background: #D8E6E7; color: #587479; border: 1px solid #D2E1E3; }
QPushButton#text { background: #FFFFFF; color: #00786B; border: 1px solid #BBDCD6; padding: 10px 16px; font-size: 14px; border-radius: 10px; }
QPushButton#text:hover, QPushButton#text:focus { background: #E9F8F3; border-color: #5BAFA1; }
QPushButton#swap { padding: 0; border-radius: 21px; border-color: #DCE5EA; }
QPushButton#swap:hover, QPushButton#swap:focus { border-color: #7DBFB2; }
QPushButton#pick { border: none; padding: 0; background: transparent; }
QCheckBox { spacing: 8px; color: #4B6474; font-size: 13px; }
QLineEdit { border: 1px solid #D9E3E9; border-radius: 9px; padding: 7px 6px; background: #FAFCFD; color: #263F4D; font-size: 13px; selection-background-color: #007C6A; }
QProgressBar { background: #E6EEF0; border: 0; border-radius: 5px; }
QProgressBar::chunk { background: #0AA88B; border-radius: 5px; }
QTableView { border: none; background: white; outline: none; selection-background-color: #E5F6F2; selection-color: #182B3C; padding: 0; }
QHeaderView { background: #F4F7FA; border: none; }
QHeaderView::section { background: #F4F7FA; border: none; color: #556D80; font-size: 12px; font-weight: 600; padding: 0px 12px; }
QScrollBar:vertical { background: transparent; margin: 0; width: 10px; }
QScrollBar::handle:vertical { background: #C7D4DC; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #8DA8B6; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QPushButton[menuButton="true"] { padding: 8px 18px 8px 9px; text-align: center; }
QPushButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: center right; right: 7px; }
QMenu { background: white; color: #182B3C; border: 1px solid #DBE4EA; border-radius: 8px; padding: 5px; }
QMenu::item { padding: 8px 20px 8px 26px; border-radius: 5px; }
QMenu::item:selected { background: #E5F6F2; color: #00796D; }
QMenu::item:disabled { color: #8FA3B2; }
QMenu::separator { background: #DCE5E9; height: 1px; margin: 4px; }
QToolTip { color: #FFFFFF; background: #203C49; border: 0; padding: 5px; }
"""
