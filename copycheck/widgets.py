"""Shared desktop controls, file inspector and result list."""

import html
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QRect, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from .i18n import t
from .visuals import COLORS, GREEN, INK, MUTED, graphic, icon


def label(text="", style="", wrap=False):
    widget = QLabel()
    widget.setTextFormat(Qt.PlainText)
    widget.setText(text)
    widget.setObjectName(style)
    widget.setWordWrap(wrap)
    return widget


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


def human(size):
    if size is None:
        return "—"
    number = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if number < 1000 or unit == "PB":
            return f"{number:.0f} {unit}" if unit == "B" else f"{number:.1f} {unit}"
        number /= 1000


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
        self.setFixedHeight(88)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.clicked.connect(self.pick)
        self.refresh()

    def refresh(self):
        message = (
            str(self.path)
            if self.path
            else t("pick_manifest" if self.kind == "reference" else "pick_folder")
        )
        self.setToolTip(html.escape(message))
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
        super().paintEvent(event)
        painter = QPainter(self)
        painter.drawPixmap(17, 24, graphic(self.kind, 39, GREEN))
        painter.drawPixmap(self.width() - 29, 36, graphic("arrow", 16))
        text_box = QRect(70, 17, self.width() - 105, 22)
        font = self.font()
        font.setPixelSize(13)
        font.setWeight(font.Weight.Medium)
        painter.setFont(font)
        painter.setPen(QColor(MUTED))
        painter.drawText(text_box, Qt.AlignVCenter, t(self.kind))
        font.setPixelSize(15)
        font.setWeight(font.Weight.DemiBold if self.path else font.Weight.Medium)
        painter.setFont(font)
        painter.setPen(QColor(INK if self.path else "#465D6B"))
        message = (
            str(self.path)
            if self.path
            else t("pick_manifest" if self.kind == "reference" else "pick_folder")
        )
        message = painter.fontMetrics().elidedText(
            self.display_path or message, Qt.ElideMiddle, text_box.width()
        )
        painter.drawText(text_box.translated(0, 25), Qt.AlignVCenter, message)
        painter.end()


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
    dialog.resize(600, 380)
    layout = box(dialog, pad=24, gap=14)
    header = box(horizontal=True)
    mark = label()
    mark.setPixmap(graphic(row.status, 22))
    header.addWidget(mark)
    header.addWidget(label(t(row.status), "title"))
    header.addStretch()
    layout.addLayout(header)
    layout.addWidget(label(t(row.status + "_tip"), "sub", True))
    name = label(row.path, "", True)
    name.setTextInteractionFlags(Qt.TextSelectableByMouse)
    layout.addWidget(name)
    lines = [row.path, t(row.status)]
    for index, entry in enumerate((row.left, row.right)):
        if entry is None:
            continue
        title = "backup" if index else ("reference" if result.mode == "verify" else "source")
        frame = QFrame()
        frame.setObjectName("tile")
        content = box(frame, pad=14, gap=8)
        top = box(horizontal=True)
        top.addWidget(label(t(title) + (f"    {entry.size:,} B" if entry.size is not None else "")))
        top.addStretch()
        root = result.target if index else result.origin
        if title != "reference" and not entry.error:
            path = root / row.path
            top.addWidget(button(t("locate"), "flat", lambda _, file=path: locate(file)))
        content.addLayout(top)
        description = error_text(entry.error) if entry.error else entry.digest
        if entry.digest and not entry.error:
            content.addWidget(label("SHA-256", "hint"))
        text = label(description, "sub", True)
        text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        content.addWidget(text)
        lines.extend([t(title), description])
        if entry.error and entry.digest:
            content.addWidget(label("SHA-256", "hint"))
            digest = label(entry.digest, "sub", True)
            digest.setTextInteractionFlags(Qt.TextSelectableByMouse)
            content.addWidget(digest)
            lines.append(entry.digest)
        layout.addWidget(frame)
    if row.candidate:
        layout.addWidget(label(t("moved"), "title"))
        if row.candidate_count > 1:
            layout.addWidget(label(t("multiple", n=row.candidate_count), "sub", True))
            choices = QComboBox()
            choices.setAccessibleName(t("moved"))
            choices.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            choices.addItems(row.candidates)
            layout.addWidget(choices)
        hint = label(row.candidate, "", True)
        if row.candidate_count > 1:
            choices.currentTextChanged.connect(hint.setText)
        hint.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(hint)
        lines.extend([t("moved"), *row.candidates])
        if row.status == "missing" or result.mode != "verify":
            root = result.target if row.status == "missing" else result.origin
            layout.addWidget(button(t("locate"), "", lambda: locate(root / hint.text())))
    layout.addStretch()
    actions = box(horizontal=True)

    def copy():
        QApplication.clipboard().setText("\n".join(lines))
        copy_btn.setText(t("copied"))

    copy_btn = button(t("copy"), "", copy)
    actions.addWidget(copy_btn)
    actions.addStretch()
    actions.addWidget(button(t("close"), "primary", dialog.accept))
    layout.addLayout(actions)
    dialog.exec()


class ResultsModel(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.mode = "compare"
        self.sort_column = -1
        self.descending = False

    def show_rows(self, result, status, search):
        self.beginResetModel()
        self.mode = result.mode
        query = search.casefold().strip()
        self.rows = [
            row
            for row in result.rows
            if (status == "all" or row.status == status)
            and (not query or query in row.path.casefold())
        ]
        if self.sort_column >= 0:
            self.sort_rows()
        else:
            self.rows.sort(key=lambda row: row.status in ("same", "recorded"))
        self.endResetModel()

    def sort_rows(self):
        key = (
            lambda r: r.path.casefold(),
            lambda r: r.status,
            lambda r: r.left.size if r.left and r.left.size is not None else -1,
            lambda r: r.right.size if r.right and r.right.size is not None else -1,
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
                return t(row.status) + ("  ·  " + t("moved") if row.candidate else "")
            if col in (2, 3):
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
