"""Shared desktop controls, file inspector and result list."""

import html
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QPointF, QRect, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from .i18n import t
from .visuals import (
    ACCENTS,
    COLORS,
    GREEN,
    INK,
    MUTED,
    TINTS,
    graphic,
    icon,
    illustration,
    line,
    soft_shadow,
    stroke,
    tile,
)


def label(text="", style="", wrap=False):
    widget = QLabel()
    widget.setTextFormat(Qt.PlainText)
    widget.setText(text)
    widget.setObjectName(style)
    widget.setWordWrap(wrap)
    return widget


class ElidedHint(QLabel):
    """Keep the status line readable as other controls change width."""

    def __init__(self):
        super().__init__()
        self.setObjectName("hint")
        self.setTextFormat(Qt.PlainText)
        self.full_text = ""

    def setText(self, text):
        self.full_text = text
        super().setText(self.fontMetrics().elidedText(text, Qt.ElideMiddle, self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setText(self.full_text)


def button(text="", style="", on_click=None, symbol=None):
    widget = QPushButton(text)
    widget.setObjectName(style)
    widget.setCursor(Qt.PointingHandCursor)
    widget.setAutoDefault(False)
    if on_click:
        widget.clicked.connect(on_click)
    if symbol:
        widget.setIcon(icon(symbol))
        widget.setIconSize(QSize(17, 17))
    return widget


def box(parent=None, *, horizontal=False, pad=0, gap=10):
    layout = QHBoxLayout(parent) if horizontal else QVBoxLayout(parent)
    layout.setContentsMargins(pad, pad, pad, pad)
    layout.setSpacing(gap)
    return layout


FILE_TYPES = {
    "images": "jpg jpeg png gif bmp tiff tif webp heic heif dng raw cr2 cr3 nef arw avif svg",
    "videos": "mov mp4 mkv avi m4v flv mpg mpeg webm mts m2ts wmv",
    "audio": "mp3 m4a wav flac aac wma ogg aiff opus",
    "documents": "pdf txt md rtf csv doc docx odt xls xlsx ods ppt pptx pages numbers key epub",
    "archives": "zip gz bz2 tgz rar 7z tar xz zst dmg iso",
}
TYPE_BY_SUFFIX = {s: key for key, suffixes in FILE_TYPES.items() for s in suffixes.split()}


def file_type(path):
    name = path.rsplit("/", 1)[-1]
    stem, _, suffix = name.rpartition(".")
    return TYPE_BY_SUFFIX.get(suffix.casefold(), "others") if stem else "others"


def menu_button():
    widget = button()
    widget.setProperty("menuButton", True)
    widget.setMenu(QMenu(widget))
    return widget


def human(size):
    if size is None:
        return "—"
    number = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if number < 1000 or unit == "PB":
            return f"{number:.0f} {unit}" if unit == "B" else f"{number:.1f} {unit}"
        number /= 1000


def draw_text(
    p, rect, text, size=14, color=INK, weight=500, align=Qt.AlignLeft, elide=Qt.ElideMiddle
):
    font = p.font()
    font.setPixelSize(size)
    font.setWeight(QFont.Weight(weight))
    p.setFont(font)
    p.setPen(QColor(color))
    metrics = p.fontMetrics()
    p.drawText(rect, align | Qt.AlignVCenter, metrics.elidedText(text, elide, rect.width()))


class Toggle(QCheckBox):
    """A check box with a wider click target and a two-position switch."""

    def sizeHint(self):
        return QSize(66 + self.fontMetrics().horizontalAdvance(self.text()), 32)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.56)
        y = self.height() / 2
        color = GREEN if self.isChecked() else "#ABBCC8"
        if self.hasFocus() and self.testAttribute(Qt.WA_KeyboardFocusChange):
            stroke(p, GREEN, 1)
            p.drawRoundedRect(QRectF(0.5, y - 12, 38, 24), 12, 12)
        tile(p, (3, y - 9.5, 33, 19), 10, color)
        tile(p, (19.5 if self.isChecked() else 5.5, y - 7, 14, 14), 7, "#FFFFFF")
        draw_text(p, self.rect().adjusted(45, 0, 0, 0), self.text(), 13, "#465E71")
        p.end()


class Picker(QPushButton):
    changed = Signal()

    def __init__(self, kind):
        super().__init__()
        self.kind = kind
        self.path = None
        self.display_path = ""
        self.setObjectName("pick")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.remove = button("", "flat", lambda: self.set_path(None), "close")
        self.remove.setParent(self)
        self.set_compact(False)
        self.remove.setFixedSize(32, 32)
        self.remove.setStyleSheet("QPushButton#flat { padding: 0px; }")
        self.clicked.connect(self.pick)
        self.refresh()

    def set_compact(self, compact):
        self.compact = compact
        self.remove.setVisible(self.path is not None and not compact)
        self.setMinimumHeight(70 if compact else 220)
        self.setMaximumHeight(70 if compact else 16777215)
        self.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Fixed if compact else QSizePolicy.Expanding
        )
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.remove.move(self.width() - 42, 10)

    def refresh(self):
        message = (
            str(self.path)
            if self.path
            else t("pick_manifest" if self.kind == "reference" else "pick_folder")
        )
        self.remove.setVisible(self.path is not None and not self.compact)
        self.remove.setAccessibleName(t("remove_path", name=t(self.kind)))
        self.remove.setToolTip(self.remove.accessibleName())
        self.setToolTip(html.escape(message) if self.path else "")
        self.setAccessibleName(t(self.kind) + " · " + message)
        self.update()

    def set_path(self, path):
        self.path = path
        self.display_path = str(path) if path else ""
        self.refresh()
        self.changed.emit()

    def pick(self):
        initial = str(self.path.parent) if self.path else ""
        if self.kind == "reference":
            path, _ = QFileDialog.getOpenFileName(self, t(self.kind), initial, "CopyCheck (*.json)")
        else:
            path = QFileDialog.getExistingDirectory(self, t(self.kind), initial)
        if path:
            self.set_path(Path(path))

    def accepting(self, event):
        urls = event.mimeData().urls()
        if len(urls) != 1 or not urls[0].isLocalFile():
            return False
        path = Path(urls[0].toLocalFile())
        return path.is_file() if self.kind == "reference" else path.is_dir()

    def hideEvent(self, event):
        if self.property("drag"):
            self.highlight(False)
        super().hideEvent(event)

    def highlight(self, value):
        self.setProperty("drag", value)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def dragEnterEvent(self, event):
        if self.accepting(event):
            event.acceptProposedAction()
            self.highlight(True)

    def dragLeaveEvent(self, event):
        self.highlight(False)

    def dropEvent(self, event):
        self.highlight(False)
        if self.accepting(event):
            self.set_path(Path(event.mimeData().urls()[0].toLocalFile()))
            event.acceptProposedAction()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        drag = self.property("drag")
        focus = self.hasFocus() and self.testAttribute(Qt.WA_KeyboardFocusChange)
        active = self.isEnabled() and (drag or self.underMouse() or focus)
        border = QPen(QColor("#46AC99" if active else "#DAE4EA" if self.path else "#B9CBD6"))
        border.setWidthF(1.6 if active else 1.2)
        if not self.path and not self.compact:
            border.setDashPattern([5, 4])
        p.setPen(border)
        p.setBrush(QColor("#E7F9F3" if drag else "#F6FEFB" if active else "#FFFFFF"))
        radius = 12 if self.compact else 19
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), radius, radius)
        if self.compact:
            p.drawPixmap(12, 13, illustration(self.kind, 52))
            p.drawPixmap(w - 31, 26, graphic("arrow", 17))
            area = QRect(72, 10, w - 112, 20)
            draw_text(p, area, t(self.kind), 12, MUTED)
            draw_text(p, area.translated(0, 24), self.display_path, 14, INK, 600)
        else:
            self.paint_drop_area(p, w, h, active)
        p.end()

    def paint_drop_area(self, p, w, h, active):
        center = w // 2
        size = min(160, max(90, int(h * 0.41)))
        # The area adapts to short laptop windows while retaining a generous drop target.
        top = round((h - size * 5 / 6 - 117) / 2)
        cy = top + size * 0.45
        tint = {
            "folder": "#346EACFF",
            "source": "#37FFCA62",
            "backup": "#3477BCFF",
            "reference": "#323CC5AD",
        }
        soft_shadow(p, center, cy, size * 1.22, size * 0.69, tint[self.kind])
        p.setPen(Qt.NoPen)
        for side in (-1, 1):
            for i in range(5):
                for j in range(-3, 4):
                    delta = i * i + j * j
                    if delta >= 20:
                        continue
                    dot = QColor(tint[self.kind])
                    dot.setAlpha(100 - delta * 5)
                    p.setBrush(dot)
                    x = center + side * (size * 0.46 + i * 13)
                    p.drawEllipse(QPointF(x, cy + j * 13), 1.35, 1.35)
        p.drawPixmap(center - size // 2, top, illustration(self.kind, size))
        base = top + round(size * 5 / 6) + 6
        title = t(self.kind)
        hint = t("drag_json" if self.kind == "reference" else "drag_folder")
        if self.path:
            x = center + size * 0.26
            y = base - 29
            tile(p, (x - 16, y - 16, 32, 32), 16, "white")
            p.drawPixmap(round(x - 16), round(y - 16), graphic("same", 32))
            title += "  ·  " + (self.path.name or str(self.path))
            hint = self.display_path
        area = QRect(18, base, w - 36, 27)
        draw_text(p, area, title, 19, INK, 600, Qt.AlignCenter)
        draw_text(p, area.translated(0, 28), hint, 14, MUTED, 400, Qt.AlignCenter)
        action = t(
            "replace_path"
            if self.path
            else "choose_json"
            if self.kind == "reference"
            else "choose_folder"
        )
        aw = self.fontMetrics().horizontalAdvance(action) + 60
        ax, ay = (w - aw) // 2, base + 70
        p.setPen(QPen(QColor("#99D1C4" if active else "#D5E0E6"), 1))
        p.setBrush(QColor("#E2F6F0" if active else "#FFFFFF"))
        p.drawRoundedRect(QRectF(ax, ay, aw, 38), 9, 9)
        p.drawPixmap(ax + 15, ay + 10, graphic("repeat" if self.path else "plus", 18, GREEN))
        draw_text(p, QRect(ax + 36, ay, aw - 48, 38), action, 14, GREEN, 600, Qt.AlignCenter)


def summary_ring(counts):
    canvas = QPixmap(144, 144)
    canvas.fill(Qt.transparent)
    canvas.setDevicePixelRatio(3)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing)
    total = sum(counts.values())
    if total:
        start = 90 * 16
        for status, color in ACCENTS.items():
            if counts[status]:
                span = round(360 * 16 * counts[status] / total)
                p.setPen(QPen(QColor(color), 4, Qt.SolidLine, Qt.FlatCap))
                p.drawArc(
                    QRectF(3, 3, 42, 42), start, -max(1, span - (50 if len(counts) > 1 else 0))
                )
                start -= span
    else:
        stroke(p, "#D9E3E9", 4)
        p.drawEllipse(QRectF(3, 3, 42, 42))
    if total and counts["same"] + counts["recorded"] == total:
        p.drawPixmap(12, 12, graphic("check", 24, GREEN))
    else:
        stroke(p, "#B5680A", 3)
        line(p, (24, 16), (24, 25))
        p.drawPoint(QPointF(24, 31))
    p.end()
    return canvas


def error_text(error):
    prefix, _, reason = error.partition(": ")
    return t(prefix) + (" · " + reason if reason else "")


def locate(path):
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    elif sys.platform == "win32":
        subprocess.Popen(["explorer.exe", "/select,", str(path)])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))


def inspector(parent, row, result):
    dialog = QDialog(parent)
    dialog.setWindowTitle(t("details"))
    height = 480 if row.candidate_count < 2 else 530
    dialog.resize(640, min(height, parent.height() - 30))
    outer = box(dialog, pad=22, gap=15)
    header = box(horizontal=True, gap=10)
    mark = label()
    mark.setPixmap(graphic(row.status, 25))
    header.addWidget(mark)
    header.addWidget(label(t(row.status), "title"))
    header.addStretch()
    outer.addLayout(header)
    outer.addWidget(label(t(row.status + "_tip"), "sub", True))
    scroll = QScrollArea()
    scroll.setObjectName("inspector")
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    content_area = QWidget()
    layout = box(content_area, gap=13)
    scroll.setWidget(content_area)
    outer.addWidget(scroll, 1)
    name = label(row.path, "path", True)
    name.setTextInteractionFlags(Qt.TextSelectableByMouse)
    name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    layout.addWidget(name)
    lines = [row.path, t(row.status)]
    for index, entry in enumerate((row.left, row.right)):
        if entry is None:
            continue
        title = (
            "backup"
            if index
            else {"verify": "reference", "duplicates": "folder"}.get(result.mode, "source")
        )
        frame = QFrame()
        frame.setObjectName("tile")
        content = box(frame, pad=14, gap=8)
        top = box(horizontal=True)
        folder = label()
        folder.setPixmap(illustration(title, 33))
        top.addWidget(folder)
        top.addWidget(label(t(title), "path"))
        if entry.size is not None:
            top.addWidget(label(f"{entry.size:,} B", "hint"))
        top.addStretch()
        root = result.target if index else result.origin
        if title != "reference" and not entry.error:
            path = root / row.path
            top.addWidget(button(t("locate"), "flat", lambda _, file=path: locate(file), "locate"))
        content.addLayout(top)
        description = error_text(entry.error) if entry.error else entry.digest
        if entry.digest and not entry.error:
            content.addWidget(label("SHA-256", "hint"))
        text = label(description, "sub" if entry.error else "hash", True)
        text.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        content.addWidget(text)
        lines.extend([t(title), description])
        if entry.error and entry.digest:
            content.addWidget(label("SHA-256", "hint"))
            digest = label(entry.digest, "hash", True)
            digest.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            digest.setTextInteractionFlags(Qt.TextSelectableByMouse)
            content.addWidget(digest)
            lines.append(entry.digest)
        layout.addWidget(frame)
    if row.group:
        group = row.group
        title = t("group_title", g=group.number, n=len(group.paths))
        card = QFrame()
        card.setObjectName("tile")
        members = box(card, pad=14, gap=9)
        actions = box(horizontal=True)
        actions.addWidget(label(title, "path"))
        actions.addStretch()
        choices = QComboBox()
        choices.setAccessibleName(title)
        choices.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        choices.addItems(group.paths)
        choices.setCurrentIndex(1 if group.paths[0] == row.path else 0)
        actions.addWidget(
            button(
                t("locate"), "flat", lambda: locate(result.origin / choices.currentText()), "locate"
            )
        )
        members.addLayout(actions)
        members.addWidget(choices)
        choices.currentTextChanged.connect(choices.setToolTip)
        choices.setToolTip(choices.currentText())
        layout.addWidget(card)
        lines.extend([title, *group.paths])
    if row.candidate:
        candidate = QFrame()
        candidate.setObjectName("tile")
        layout.addWidget(candidate)
        moves = box(candidate, pad=14, gap=9)
        actions = box(horizontal=True)
        actions.addWidget(label(t("moved"), "path"))
        actions.addStretch()
        moves.addLayout(actions)
        if row.candidate_count > 1:
            moves.addWidget(label(t("multiple", n=row.candidate_count), "sub", True))
            choices = QComboBox()
            choices.setAccessibleName(t("moved"))
            choices.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            choices.addItems(row.candidates)
            moves.addWidget(choices)
        hint = label(row.candidate, "", True)
        if row.candidate_count > 1:
            choices.currentTextChanged.connect(hint.setText)
        hint.setTextInteractionFlags(Qt.TextSelectableByMouse)
        hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        moves.addWidget(hint)
        lines.extend([t("moved"), *row.candidates])
        if row.status == "missing" or result.mode != "verify":
            root = result.target if row.status == "missing" else result.origin
            actions.addWidget(
                button(t("locate"), "flat", lambda: locate(root / hint.text()), "locate")
            )
    layout.addStretch()
    actions = box(horizontal=True)

    def copy():
        QApplication.clipboard().setText("\n".join(lines))
        copy_btn.setText(t("copied"))

    copy_btn = button(t("copy"), "", copy, "copy")
    actions.addWidget(copy_btn)
    actions.addStretch()
    actions.addWidget(button(t("close"), "primary", dialog.accept))
    outer.addLayout(actions)
    dialog.exec()
    dialog.deleteLater()


class RowDelegate(QStyledItemDelegate):
    """Paint only visible cells. Keep their text in the model for accessibility."""

    def paint(self, p, option, index):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        row = index.model().rows[index.row()]
        cell = option.rect
        p.setClipRect(cell, Qt.IntersectClip)
        selected = option.state & QStyle.State_Selected
        if selected or option.state & QStyle.State_MouseOver:
            p.fillRect(cell, QColor("#E5F6F2" if selected else "#F4F9FA"))
        p.setPen(QColor("#ECF1F4"))
        p.drawLine(cell.bottomLeft(), cell.bottomRight())
        area = cell.adjusted(12, 0, -8, 0)
        cy = cell.center().y() + 1
        if index.column() == 0:
            color = "#109A7C" if row.path.lower().endswith((".csv", ".xls", ".xlsx")) else "#638AB8"
            p.drawPixmap(area.x(), cy - 9, graphic("file", 18, color))
            area.adjust(27, 0, 0, 0)
            directory, sep, filename = row.path.rpartition("/")
            if sep and p.fontMetrics().horizontalAdvance(row.path) + 15 < area.width():
                draw_text(p, area, directory + sep, 14, MUTED, 400)
                area.adjust(p.fontMetrics().horizontalAdvance(directory + sep), 0, 0, 0)
                draw_text(p, area, filename)
            else:
                draw_text(p, area, row.path)
        elif index.column() == 1:
            status = row.status
            text = index.data() if row.group else t(status)
            x = area.x()
            font = p.font()
            font.setPixelSize(12)
            font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            w = p.fontMetrics().horizontalAdvance(text) + 31
            tile(p, (x, cy - 12, w, 24), 7, TINTS[status])
            tile(p, (x + 9, cy - 3, 6, 6), 3, ACCENTS[status])
            draw_text(p, QRect(x + 21, cy - 12, w - 27, 24), text, 12, COLORS[status], 600)
            if row.candidate:
                draw_text(p, area.adjusted(w + 10, 0, 0, 0), t("moved"), 12, MUTED, 400)
        elif index.column() in (2, 3):
            draw_text(p, area, index.data(), 13, "#486073", 400)
        elif index.column() == 4:
            p.drawPixmap(area.x(), cy - 8, graphic("arrow", 16, MUTED))
        p.restore()


class ResultsModel(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.mode = "compare"
        self.sort_column = -1
        self.descending = False

    def show_rows(self, result, status, search, kind="file_type"):
        self.beginResetModel()
        self.mode = result.mode
        query = search.casefold().strip()
        self.rows = [
            row
            for row in result.rows
            if (
                status == "all"
                or row.status == status
                or (status == "review" and row.status not in ("same", "recorded"))
            )
            and (not query or query in row.path.casefold())
            and (kind == "file_type" or file_type(row.path) == kind)
        ]
        if self.sort_column >= 0:
            self.sort_rows()
        else:
            self.rows.sort(key=lambda row: row.status in ("same", "recorded"))
        self.endResetModel()

    def sort_rows(self):
        key = (
            lambda r: r.path.casefold(),
            lambda r: (r.status, r.group.number if r.group else 0),
            lambda r: r.left.size if r.left and r.left.size is not None else -1,
            lambda r: (
                len(r.group.paths)
                if r.group
                else r.right.size
                if r.right and r.right.size is not None
                else -1
            ),
        )[self.sort_column]
        self.rows.sort(key=key, reverse=self.descending)

    def sort(self, column, order):
        if 0 <= column < 4:
            self.beginResetModel()
            self.sort_column = column
            self.descending = order == Qt.DescendingOrder
            self.sort_rows()
            self.endResetModel()

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def columnCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else 5

    def headerData(self, section, orientation, role):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            if self.mode == "duplicates":
                return t(("path", "group", "file_size", "copies")[section]) if section < 4 else ""
            original = "reference_size" if self.mode == "verify" else "original_size"
            return t(("path", "status", original, "backup_size")[section]) if section < 4 else ""
        if role == Qt.TextAlignmentRole:
            return Qt.AlignLeft | Qt.AlignVCenter

    def data(self, index, role):
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        row = self.rows[index.row()]
        col = index.column()
        if role == Qt.DisplayRole:
            if col == 0:
                return row.path
            if col == 1:
                if row.group:
                    return f"{t('duplicate')}  #{row.group.number}"
                return t(row.status) + ("  ·  " + t("moved") if row.candidate else "")
            if col in (2, 3):
                if self.mode == "duplicates" and col == 3:
                    return f"{len(row.group.paths):,}" if row.group else "—"
                entry = row.left if col == 2 else row.right
                return human(entry.size) if entry else "—"
        if role == Qt.DecorationRole:
            if col == 0:
                return graphic("file", 16, "#728A99")
            if col == 1:
                return graphic(row.status, 16)
            if col == 4:
                return graphic("arrow", 15)
        if role == Qt.ForegroundRole:
            return QColor(COLORS[row.status] if col == 1 else INK if col == 0 else MUTED)
        if role == Qt.ToolTipRole:
            return html.escape(row.path + "\n" + t(row.status + "_tip"))
