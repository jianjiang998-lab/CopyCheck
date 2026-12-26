"""CopyCheck desktop application."""

import sys
from pathlib import Path
from threading import Event

from PySide6.QtCore import QLocale, QSettings, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QStackedWidget,
    QTableView,
    QWidget,
)

from . import __version__, i18n
from .engine import Cancelled, CheckError, run
from .example import Example
from .i18n import t
from .reports import save_csv, save_manifest
from .visuals import COLORS, GREEN, LOGO, STYLE, TINTS, graphic, icon
from .widgets import Picker, ResultsModel, box, button, human, inspector, label


class Worker(QThread):
    progress = Signal(object)

    def __init__(self, mode, origin, target, ignore, parent):
        super().__init__(parent)
        self.args = mode, origin, target
        self.ignore = ignore
        self.stop = Event()
        self.result = self.error = None

    def run(self):
        try:
            self.result = run(
                *self.args, ignore_system=self.ignore, notify=self.progress.emit, cancel=self.stop
            )
        except Cancelled:
            pass
        except (ValueError, OSError, RuntimeError, MemoryError) as exc:
            self.error = exc


class ExportWorker(QThread):
    def __init__(self, path, result, writer, replace, parent):
        super().__init__(parent)
        self.path = path
        self.result = result
        self.writer = writer
        self.replace = replace
        self.stop = Event()
        self.error = None
        self.saved = False

    def run(self):
        try:
            self.writer(self.path, self.result, replace=self.replace, cancel=self.stop)
            self.saved = True
        except Cancelled:
            pass
        except (ValueError, OSError, RuntimeError, MemoryError) as exc:
            self.error = exc


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CopyCheck")
        self.setObjectName("window")
        self.resize(1060, 720)
        self.setMinimumSize(920, 590)
        self.mode = "compare"
        self.result = self.worker = self.example = None
        self.closing = False
        self.status = "all"
        layout = box(self, gap=0)
        self.build_header(layout)
        body = box(gap=19)
        body.setContentsMargins(30, 12, 30, 14)
        layout.addLayout(body, 1)
        self.build_controls(body)
        self.panel = QFrame()
        self.panel.setObjectName("panel")
        body.addWidget(self.panel, 1)
        self.pages = QStackedWidget()
        box(self.panel, pad=1).addWidget(self.pages)
        self.build_empty()
        self.build_running()
        self.build_results()
        footer = box(horizontal=True, gap=6)
        shield = label()
        shield.setPixmap(graphic("shield", 16, GREEN))
        footer.addWidget(shield)
        self.read_only = label("", "hint")
        footer.addWidget(self.read_only)
        footer.addStretch()
        self.footer_note = label("", "hint")
        footer.addWidget(self.footer_note)
        body.addLayout(footer)
        self.refresh()
        self.invalidate()
        self.tabs["compare"].setFocus()
        QShortcut(QKeySequence.Find, self, self.search.setFocus)
        QShortcut(QKeySequence("Escape"), self, self.stop)
        QShortcut(QKeySequence("Return"), self.table, self.open_selected)

    def build_header(self, layout):
        header = QFrame()
        header.setObjectName("top")
        header.setFixedHeight(72)
        bar = box(header, horizontal=True, gap=10)
        bar.setContentsMargins(30, 0, 24, 0)
        logo = label()
        logo.setPixmap(QIcon(LOGO).pixmap(QSize(37, 37)))
        bar.addWidget(logo)
        bar.addWidget(label("CopyCheck", "brand"))
        self.offline = label("", "badge")
        bar.addWidget(self.offline, alignment=Qt.AlignVCenter)
        bar.addStretch()
        self.language = button("", "flat", self.toggle_language, "globe")
        bar.addWidget(self.language)
        self.help = button("", "flat", self.help_dialog, "help")
        bar.addWidget(self.help)
        layout.addWidget(header)

    def build_controls(self, body):
        modes = box(horizontal=True, gap=26)
        self.tabs = {}
        for key in ("compare", "snapshot", "verify"):
            tab = button("", "tab", lambda _, k=key: self.change_mode(k))
            tab.setCheckable(True)
            self.tabs[key] = tab
            modes.addWidget(tab)
        modes.addStretch()
        self.ignore = QCheckBox()
        self.ignore.setCursor(Qt.PointingHandCursor)
        self.ignore.toggled.connect(self.invalidate)
        modes.addWidget(self.ignore)
        self.clear = button("", "flat", self.clear_all, "close")
        modes.addWidget(self.clear)
        body.addLayout(modes)
        files = box(horizontal=True, gap=12)
        self.left = Picker("source")
        self.right = Picker("backup")
        self.reference = Picker("reference")
        for picker in (self.left, self.right, self.reference):
            picker.changed.connect(self.invalidate)
        self.swap = button("", "", self.swap_paths, "swap")
        self.swap.setFixedSize(36, 36)
        self.swap.setStyleSheet("padding:0; border-radius:18px;")
        files.addWidget(self.left, 1)
        files.addWidget(self.reference, 1)
        files.addWidget(self.swap)
        files.addWidget(self.right, 1)
        self.start = button("", "primary", self.start_or_stop)
        self.start.setFixedSize(154, 52)
        files.addSpacing(4)
        files.addWidget(self.start)
        body.addLayout(files)

    def build_empty(self):
        page = QWidget()
        layout = box(page, pad=20, gap=12)
        layout.addStretch()
        art = label()
        art.setPixmap(graphic("empty", 86))
        layout.addWidget(art, alignment=Qt.AlignCenter)
        self.empty_title = label("", "heading")
        self.guide = label("", "sub")
        layout.addWidget(self.empty_title, alignment=Qt.AlignCenter)
        layout.addWidget(self.guide, alignment=Qt.AlignCenter)
        layout.addSpacing(6)
        self.demo = button("", "text", self.try_example)
        layout.addWidget(self.demo, alignment=Qt.AlignCenter)
        layout.addStretch()
        self.pages.addWidget(page)

    def build_running(self):
        from PySide6.QtWidgets import QProgressBar

        page = QWidget()
        layout = box(page, pad=55, gap=16)
        layout.addStretch()
        self.progress_title = label("", "heading")
        self.progress_bytes = label("", "sub")
        line = box(horizontal=True)
        line.addWidget(self.progress_title)
        line.addStretch()
        line.addWidget(self.progress_bytes)
        layout.addLayout(line)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(10)
        self.bar.setTextVisible(False)
        layout.addWidget(self.bar)
        self.current = label("", "sub")
        layout.addWidget(self.current)
        layout.addStretch()
        self.pages.addWidget(page)

    def build_results(self):
        page = QWidget()
        layout = box(page, pad=20, gap=15)
        heading = box(horizontal=True, gap=10)
        self.mark = label()
        self.verdict = label("", "title")
        self.stats = label("", "sub")
        self.save = button("", "", lambda: self.export(True), "reference")
        self.csv = button("", "", lambda: self.export(False), "csv")
        for widget in (self.mark, self.verdict, self.stats):
            heading.addWidget(widget)
        heading.addStretch()
        heading.addWidget(self.save)
        heading.addWidget(self.csv)
        layout.addLayout(heading)

        filters = box(horizontal=True, gap=6)
        self.filters = {}
        for key in ("all", "missing", "changed", "extra", "unverified", "same", "recorded"):
            item = button(on_click=lambda _, k=key: self.set_status(k))
            item.setCheckable(True)
            item.setStyleSheet(f"""
                QPushButton {{ padding: 7px 10px; font-size: 13px; color: {COLORS[key]};
                                border: 1px solid transparent; border-radius: 7px; }}
                QPushButton[compact="true"] {{ padding: 7px 5px; font-size: 12px; }}
                QPushButton:hover {{ background: {TINTS[key]}; }}
                QPushButton:checked {{ background: {TINTS[key]}; border-color: {COLORS[key]}; }}
            """)
            self.filters[key] = item
            filters.addWidget(item)
        filters.addStretch(1)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(118)
        self.search.setMaximumWidth(185)
        self.search.addAction(icon("search", 15), QLineEdit.LeadingPosition)
        self.debounce = QTimer(self, singleShot=True, interval=120)
        self.debounce.timeout.connect(self.apply_filter)
        self.search.textChanged.connect(lambda: self.debounce.start())
        filters.addWidget(self.search, 1)
        layout.addLayout(filters)
        self.table = QTableView()
        self.model = ResultsModel()
        self.table.setModel(self.model)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        header.setMinimumSectionSize(34)
        header.setFixedHeight(36)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideMiddle)
        header.setSortIndicator(-1, Qt.AscendingOrder)
        self.table.setSortingEnabled(True)
        self.table.setColumnWidth(4, 38)
        self.table.doubleClicked.connect(
            lambda index: self.open_row(index.row()) if index.column() != 4 else None
        )
        self.table.clicked.connect(
            lambda index: self.open_row(index.row()) if index.column() == 4 else None
        )
        layout.addWidget(self.table, 1)
        self.none = label("", "sub")
        self.none.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.none, 1)
        self.pages.addWidget(page)

    def refresh(self):
        self.offline.setText(t("demo_live") if self.in_demo() else t("offline"))
        self.help.setText(t("help"))
        self.language.setText("English" if i18n.chinese else "简体中文")
        for key, tab in self.tabs.items():
            tab.setText(t(key))
            tab.setChecked(key == self.mode)
        self.ignore.setText(t("ignore"))
        self.ignore.setToolTip(t("ignore_tip"))
        self.clear.setText(t("clear"))
        self.swap.setToolTip(t("swap"))
        self.swap.setAccessibleName(t("swap"))
        self.demo.setText(t("demo"))
        self.read_only.setText(t("no_writes"))
        self.empty_title.setText(t("initial_" + self.mode))
        self.guide.setText(t("guide_" + self.mode))
        self.left.setVisible(self.mode != "verify")
        self.reference.setVisible(self.mode == "verify")
        self.swap.setVisible(self.mode == "compare")
        self.right.setVisible(self.mode != "snapshot")
        self.ignore.setVisible(self.mode != "verify")
        self.demo.setVisible(self.mode == "compare")
        for picker in (self.left, self.right, self.reference):
            picker.refresh()
        self.csv.setText(t("csv"))
        self.save.setText(t("save"))
        self.search.setPlaceholderText(t("search"))
        self.none.setText(t("none"))
        self.table.setColumnWidth(1, 236 if i18n.chinese else 280)
        self.table.setColumnWidth(2, 124)
        self.table.setColumnWidth(3, 124)
        self.update_button()

    def update_button(self):
        source = self.reference if self.mode == "verify" else self.left
        ready = bool(source.path and (self.mode == "snapshot" or self.right.path))
        self.start.setEnabled(ready or bool(self.worker))
        if self.worker:
            self.start.setText(t("cancel"))
            self.start.setIcon(icon("close", 17, "white"))
        else:
            self.start.setText(t("repeat" if self.result else "start_" + self.mode))
            self.start.setIcon(icon("go", 17, "white") if ready else QIcon())

    def change_mode(self, mode):
        if self.mode != mode:
            self.mode = mode
            self.invalidate()
        self.refresh()

    def toggle_language(self):
        i18n.chinese = not i18n.chinese
        self.refresh()
        if self.result:
            self.present()

    def swap_paths(self):
        self.left.path, self.right.path = self.right.path, self.left.path
        self.left.display_path, self.right.display_path = (
            self.right.display_path,
            self.left.display_path,
        )
        self.refresh()
        self.invalidate()
        self.tabs["compare"].setFocus()

    def clear_all(self):
        for picker in (self.left, self.right, self.reference):
            picker.set_path(None)
        self.clear_demo()

    def clear_demo(self):
        if self.example:
            self.example.cleanup()
            self.example = None

    def invalidate(self):
        self.result = None
        self.pages.setCurrentIndex(0)
        self.footer_note.clear()
        self.debounce.stop()
        self.search.clear()
        self.status = "all"
        self.model.beginResetModel()
        self.model.rows = []
        self.model.endResetModel()
        self.table.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
        self.model.sort_column = -1
        self.empty_title.setText(t("initial_" + self.mode))
        self.offline.setText(t("demo_live") if self.in_demo() else t("offline"))
        self.update_button()

    def in_demo(self):
        return self.example and any(
            picker.path and picker.path.parent == self.example.root
            for picker in (self.left, self.right)
        )

    def try_example(self):
        self.clear_all()
        try:
            self.example = Example()
        except OSError as exc:
            self.show_error("unknown", exc)
            return
        self.left.set_path(self.example.source)
        self.right.set_path(self.example.backup)
        self.left.display_path = "CopyCheck / Original"
        self.right.display_path = "CopyCheck / Backup"
        self.start_or_stop()

    def lock_inputs(self, locked):
        for widget in (
            *self.tabs.values(),
            self.left,
            self.right,
            self.reference,
            self.swap,
            self.ignore,
            self.clear,
            self.language,
        ):
            widget.setEnabled(not locked)
        self.update_button()

    def start_or_stop(self):
        if self.worker:
            self.stop()
            return
        origin = self.reference.path if self.mode == "verify" else self.left.path
        target = self.right.path if self.mode != "snapshot" else None
        self.invalidate()
        self.worker = Worker(self.mode, origin, target, self.ignore.isChecked(), self)
        self.worker.progress.connect(self.progress)
        self.worker.finished.connect(self.finish)
        self.lock_inputs(True)
        self.pages.setCurrentIndex(1)
        self.progress_title.setText(t("scan"))
        self.current.clear()
        self.progress_bytes.clear()
        self.bar.setRange(0, 0)
        self.worker.start()

    def progress(self, info):
        if not self.worker or self.worker.stop.is_set():
            return
        self.progress_title.setText(t(info.phase))
        if info.phase == "hash":
            total = info.total or info.total_files or 1
            self.bar.setRange(0, 1000)
            self.bar.setValue(int((info.done if info.total else info.files) * 1000 / total))
            self.progress_bytes.setText(
                f"{info.files:,} / {info.total_files:,}    ·    {human(info.done)} / {human(info.total)}"
            )
        else:
            self.bar.setRange(0, 0)
            self.progress_bytes.clear()
        current = t("backup" if info.side else "source") + "   /   " + info.path
        self.current.setText(
            self.current.fontMetrics().elidedText(current, Qt.ElideMiddle, self.width() - 200)
            if info.path
            else ""
        )

    def stop(self):
        if self.worker:
            self.worker.stop.set()
            self.start.setEnabled(False)
            self.progress_title.setText(t("cancelling"))

    def finish(self):
        job = self.worker
        self.worker = None
        job.deleteLater()
        if self.closing:
            self.close()
            return
        self.lock_inputs(False)
        self.pages.setCurrentIndex(0)
        if job.stop.is_set():
            self.empty_title.setText(t("cancelled"))
        elif job.error:
            self.show_error("unknown", job.error)
        elif job.result:
            self.result = job.result
            self.present()
            if self.mode == "snapshot" and self.result.can_save:
                self.export(True)

    def present(self):
        self.pages.setCurrentIndex(2)
        self.update_button()
        counts = self.result.counts
        total = len(self.result.rows)
        issues = total - counts["same"] - counts["recorded"]
        if not self.result.source.files:
            self.verdict.setText(t("empty"))
        elif issues:
            self.verdict.setText(t("issues", n=f"{issues:,}"))
        else:
            self.verdict.setText(t("saved_ready" if self.mode == "snapshot" else "match"))
        self.mark.setPixmap(graphic("changed" if self.result.exit_code else "same", 23))
        self.stats.setText(t("time", n=f"{total:,}", s=f"{self.result.elapsed:.2f}"))
        self.save.setVisible(self.mode != "verify")
        self.save.setEnabled(self.result.can_save)
        self.save.setToolTip("" if self.result.can_save else t("incomplete"))
        self.table.setColumnHidden(3, self.mode == "snapshot")
        compact = total >= 10000
        for item in self.filters.values():
            item.setProperty("compact", compact)
            item.style().unpolish(item)
            item.style().polish(item)
        for key, item in self.filters.items():
            count = total if key == "all" else counts[key]
            item.setText(f"{t(key)}  {count:,}")
            item.setVisible(key == "all" or count > 0)
        skipped = self.result.source.skipped + (
            self.result.backup.skipped if self.result.backup else 0
        )
        notes = [t("detail_hint")]
        if self.result.source.ignore_system:
            notes.insert(0, t("skipped", n=skipped))
        self.footer_note.setText("   ·   ".join(notes))
        self.set_status(self.status)

    def set_status(self, status):
        self.status = status
        for key, item in self.filters.items():
            item.setChecked(key == status)
        self.apply_filter()

    def apply_filter(self):
        if not self.result:
            return
        self.model.show_rows(self.result, self.status, self.search.text())
        self.table.setVisible(bool(self.model.rows))
        self.none.setVisible(not self.model.rows)
        self.table.scrollToTop()

    def open_selected(self):
        self.open_row(self.table.currentIndex().row())

    def open_row(self, position):
        if 0 <= position < len(self.model.rows):
            inspector(self, self.model.rows[position], self.result)

    def export(self, manifest):
        if manifest:
            name, ext, writer = "copycheck-manifest", "json", save_manifest
        else:
            name, ext, writer = "copycheck-report", "csv", save_csv
        title = t("save" if manifest else "csv")
        filename, _ = QFileDialog.getSaveFileName(
            self, title, f"{name}.{ext}", f"{ext.upper()} (*.{ext})"
        )
        if not filename:
            return
        path = Path(filename)
        try:
            replace = path.exists()
            if not path.suffix:
                path = path.with_suffix("." + ext)
                replace = False
            if self.example and path.resolve().is_relative_to(self.example.root):
                raise CheckError("outside")
        except (ValueError, OSError, RuntimeError) as exc:
            self.show_error("bad_save", exc)
            return
        self.worker = ExportWorker(path, self.result, writer, replace, self)
        self.worker.finished.connect(self.finish_export)
        self.lock_inputs(True)
        self.pages.setCurrentIndex(1)
        self.progress_title.setText(t("saving"))
        self.current.setText(
            self.fontMetrics().elidedText(str(path), Qt.ElideMiddle, self.width() - 200)
        )
        self.progress_bytes.clear()
        self.bar.setRange(0, 0)
        self.worker.start()

    def finish_export(self):
        job = self.worker
        self.worker = None
        job.deleteLater()
        if self.closing:
            self.close()
            return
        self.lock_inputs(False)
        self.pages.setCurrentIndex(2)
        if job.error:
            self.show_error("bad_save", job.error)
        elif job.saved:
            self.footer_note.setText(
                t("saved")
                + "  "
                + self.fontMetrics().elidedText(str(job.path), Qt.ElideMiddle, 460)
            )
        else:
            self.footer_note.setText(t("save_stopped"))

    def show_error(self, title, error):
        message = str(error)
        if isinstance(error, CheckError):
            message = t(error.key) + ("\n\n" + error.detail if error.detail else "")
        alert = QMessageBox(self)
        alert.setIcon(QMessageBox.Warning)
        alert.setWindowTitle("CopyCheck")
        alert.setTextFormat(Qt.PlainText)
        alert.setText(t(title))
        alert.setInformativeText(message)
        alert.exec()

    def help_dialog(self):
        info = QMessageBox(self)
        info.setWindowTitle(t("help"))
        info.setText("CopyCheck  " + __version__)
        info.setInformativeText(t("help_body"))
        info.exec()

    def closeEvent(self, event):
        if self.worker:
            self.closing = True
            self.stop()
            event.ignore()
        else:
            self.clear_demo()
            event.accept()


def configure(app):
    app.setApplicationName("CopyCheck")
    app.setWindowIcon(QIcon(LOGO))
    app.setStyle("Fusion")
    palette = app.style().standardPalette()
    palette.setColor(QPalette.Window, QColor("#FFFFFF"))
    palette.setColor(QPalette.Base, QColor("#FFFFFF"))
    palette.setColor(QPalette.Text, QColor("#172D3B"))
    palette.setColor(QPalette.Highlight, QColor(GREEN))
    app.setPalette(palette)
    if sys.platform == "darwin":
        app.setFont(QFont("Helvetica Neue"))
    app.setStyleSheet(STYLE)


def main():
    app = QApplication(sys.argv)
    configure(app)
    settings = QSettings("CopyCheck", "CopyCheck")
    languages = QLocale.system().uiLanguages()
    default = "zh" if languages and languages[0].lower().startswith("zh") else "en"
    i18n.chinese = settings.value("language", default) == "zh"
    window = Window()
    window.language.clicked.connect(
        lambda: settings.setValue("language", "zh" if i18n.chinese else "en")
    )
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
