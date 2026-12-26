"""CopyCheck desktop application."""

import sys
from pathlib import Path
from threading import Event

from PySide6.QtCore import QLocale, QSettings, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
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
from .widgets import (
    Picker,
    ResultsModel,
    RowDelegate,
    Toggle,
    box,
    button,
    human,
    inspector,
    label,
    summary_ring,
)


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
        self.resize(1080, 750)
        self.setMinimumSize(920, 590)
        self.mode = "compare"
        self.result = self.worker = self.example = None
        self.closing = False
        self.status = "all"
        layout = box(self, gap=0)
        self.build_header(layout)
        body = box(gap=18)
        body.setContentsMargins(32, 23, 32, 16)
        layout.addLayout(body, 1)
        self.build_controls(body)
        self.panel = QFrame()
        self.panel.setObjectName("panel")
        body.addWidget(self.panel, 1)
        self.pages = QStackedWidget()
        box(self.panel, pad=1).addWidget(self.pages)
        self.pages.addWidget(QWidget())
        self.build_running()
        self.build_results()
        rule = QFrame()
        rule.setObjectName("line")
        rule.setFixedHeight(1)
        body.addWidget(rule)
        self.footer = box(horizontal=True, gap=7)
        shield = label()
        shield.setPixmap(graphic("shield", 17, GREEN))
        self.footer.addWidget(shield)
        self.read_only = label("", "hint")
        self.footer.addWidget(self.read_only)
        self.footer.addStretch()
        self.footer_note = label("", "hint")
        self.footer_note.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.footer_note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.footer_note.setAlignment(Qt.AlignVCenter | Qt.AlignCenter)
        self.footer.addWidget(self.footer_note, 12)
        self.offline = label("", "badge")
        self.footer.addWidget(self.offline, alignment=Qt.AlignVCenter)
        body.addLayout(self.footer)
        self.pages.currentChanged.connect(self.sync_layout)
        self.sync_layout(0)
        self.refresh()
        self.invalidate()
        self.tabs["compare"].setFocus()
        QShortcut(QKeySequence.Find, self, self.focus_search)
        QShortcut(QKeySequence("Escape"), self, self.escape)
        QShortcut(QKeySequence("Ctrl+Return"), self, self.run_shortcut)
        self.table.doubleClicked.connect(
            lambda index: self.open_row(index.row()) if index.column() != 4 else None
        )
        for key in ("Return", "Enter"):
            shortcut = QShortcut(QKeySequence(key), self.table, self.open_selected)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)

    def build_header(self, layout):
        header = QFrame()
        header.setObjectName("top")
        header.setFixedHeight(76)
        bar = box(header, horizontal=True, gap=10)
        bar.setContentsMargins(32, 0, 24, 0)
        logo = label()
        logo.setPixmap(QIcon(LOGO).pixmap(QSize(37, 37)))
        bar.addWidget(logo)
        bar.addWidget(label("CopyCheck", "brand"))
        bar.addStretch()
        track = QFrame()
        track.setObjectName("switcher")
        modes = box(track, horizontal=True, gap=2, pad=4)
        self.tabs = {}
        for key in ("compare", "snapshot", "verify"):
            tab = button("", "tab", lambda _, k=key: self.change_mode(k))
            tab.setCheckable(True)
            tab.setIconSize(QSize(18, 18))
            self.tabs[key] = tab
            modes.addWidget(tab)
        bar.addWidget(track, alignment=Qt.AlignVCenter)
        bar.addStretch()
        self.language = button("", "flat", self.toggle_language, "globe")
        bar.addWidget(self.language)
        rule = QFrame()
        rule.setObjectName("line")
        rule.setFixedSize(1, 18)
        bar.addWidget(rule)
        self.help = button("", "flat", self.help_dialog, "help")
        bar.addWidget(self.help)
        layout.addWidget(header)

    def build_controls(self, body):
        self.intro = QWidget()
        heading = box(self.intro, horizontal=True)
        headings = box(gap=7)
        self.empty_title = label("", "heading")
        self.guide = label("", "sub")
        headings.addWidget(self.empty_title)
        headings.addWidget(self.guide)
        heading.addLayout(headings)
        heading.addStretch()
        self.demo = button("", "text", self.try_example)
        self.demo.setIcon(icon("play", 18, GREEN))
        self.demo.setIconSize(QSize(18, 18))
        heading.addWidget(self.demo)
        body.addWidget(self.intro)
        self.file_row = QWidget()
        self.files = box(self.file_row, horizontal=True, gap=12)
        self.left = Picker("source")
        self.right = Picker("backup")
        self.reference = Picker("reference")
        self.pickers = (self.left, self.reference, self.right)
        for picker in self.pickers:
            picker.changed.connect(lambda p=picker: self.picked(p))
        self.swap = button("", "swap", self.swap_paths)
        self.swap.setIcon(icon("swap", 20, GREEN))
        self.swap.setIconSize(QSize(20, 20))
        self.swap.setFixedSize(42, 42)
        self.files.addWidget(self.left, 1)
        self.files.addWidget(self.reference, 1)
        self.files.addWidget(self.swap)
        self.files.addWidget(self.right, 1)
        body.addWidget(self.file_row, 1)
        self.actions = QWidget()
        self.action_row = box(self.actions, horizontal=True, gap=12)
        self.action_row.addStretch()
        self.ignore = Toggle()
        self.ignore.setCursor(Qt.PointingHandCursor)
        self.ignore.toggled.connect(self.invalidate)
        self.clear = button("", "flat", self.clear_all, "close")
        self.start = button("", "primary", self.start_or_stop)
        self.start.setIconSize(QSize(18, 18))
        body.addWidget(self.actions)

    def sync_layout(self, page):
        compact = page != 0
        self.intro.setVisible(not compact)
        self.actions.setVisible(not compact)
        self.panel.setVisible(compact)
        self.file_row.setMaximumHeight(70 if compact else 16777215)
        for picker in self.pickers:
            picker.set_compact(compact)
        self.start.setFixedSize(154 if compact else 175, 48)
        if compact:
            self.files.addWidget(self.start)
            self.footer.addWidget(self.ignore)
            self.footer.addWidget(self.clear)
        else:
            self.action_row.insertWidget(0, self.ignore)
            self.action_row.addWidget(self.clear)
            self.action_row.addWidget(self.start)
        self.ignore.setVisible(self.mode != "verify")
        self.clear.setVisible(any(p.path for p in self.pickers))
        self.offline.setVisible(not compact or bool(self.in_demo()))

    def run_shortcut(self):
        if not self.worker:
            self.start.click()

    def focus_search(self):
        if self.pages.currentIndex() == 2:
            self.search.setFocus()
            self.search.selectAll()

    def escape(self):
        if self.worker:
            self.stop()
        elif self.result and (self.search.text() or self.status != "all"):
            self.reset_filters()

    def reset_filters(self):
        self.search.clear()
        self.debounce.stop()
        self.set_status("all")

    def build_running(self):
        page = QWidget()
        layout = box(page, pad=42, gap=14)
        layout.addStretch()
        self.steps = QWidget()
        steps = box(self.steps, horizontal=True, gap=10)
        self.phases = []
        for i in range(3):
            if i:
                rule = QFrame()
                rule.setObjectName("line")
                rule.setFixedHeight(1)
                steps.addWidget(rule, 1)
            phase = label("", "hint")
            self.phases.append(phase)
            steps.addWidget(phase)
        layout.addWidget(self.steps)
        layout.addSpacing(14)
        self.progress_title = label("", "title")
        self.percent = label("", "title")
        self.percent.setStyleSheet("color: #00796D")
        self.progress_bytes = label("", "sub")
        line = box(horizontal=True)
        line.addWidget(self.progress_title)
        line.addStretch()
        line.addWidget(self.percent)
        layout.addLayout(line)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(10)
        self.bar.setTextVisible(False)
        layout.addWidget(self.bar)
        self.current = label("", "sub")
        self.current.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        layout.addWidget(self.current)
        layout.addWidget(self.progress_bytes)
        layout.addStretch()
        self.pages.addWidget(page)

    def build_results(self):
        page = QWidget()
        layout = box(page, pad=16, gap=14)
        heading = box(horizontal=True, gap=10)
        self.mark = label()
        self.verdict = label("", "title")
        self.stats = label("", "sub")
        self.save = button("", "", lambda: self.export(True), "reference")
        self.csv = button("", "export", lambda: self.export(False))
        self.csv.setIcon(icon("csv", 17, "#FFFFFF"))
        heading.addWidget(self.mark)
        summary = box(gap=3)
        summary.addWidget(self.verdict)
        summary.addWidget(self.stats)
        heading.addLayout(summary)
        heading.addStretch()
        heading.addWidget(self.save)
        heading.addWidget(self.csv)
        layout.addLayout(heading)

        filters = box(horizontal=True, gap=6)
        self.filters = {}
        for key in (
            "all",
            "review",
            "missing",
            "changed",
            "extra",
            "unverified",
            "same",
            "recorded",
        ):
            item = button(on_click=lambda _, k=key: self.set_status(k))
            item.setCheckable(True)
            item.setStyleSheet(f"""
                QPushButton {{ padding: 7px 10px; font-size: 13px; color: {COLORS[key]};
                                background: {TINTS[key]}; border: 1px solid transparent; border-radius: 8px; }}
                QPushButton[compact="true"] {{ padding: 7px 5px; font-size: 12px; }}
                QPushButton:hover, QPushButton:focus {{ border-color: {COLORS[key]}; }}
                QPushButton:checked {{ background: {COLORS[key]}; color: white; }}
            """)
            self.filters[key] = item
            filters.addWidget(item)
        filters.addStretch()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(118)
        self.search.setMaximumWidth(223)
        self.search.addAction(icon("search", 15), QLineEdit.LeadingPosition)
        self.debounce = QTimer(self, singleShot=True, interval=120)
        self.debounce.timeout.connect(self.apply_filter)
        self.search.textChanged.connect(lambda: self.debounce.start())
        filters.addWidget(self.search, 1)
        layout.addLayout(filters)
        self.table = QTableView()
        self.model = ResultsModel()
        self.table.setModel(self.model)
        self.table.setItemDelegate(RowDelegate(self.table))
        self.table.setMouseTracking(True)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(46)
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
        self.table.clicked.connect(
            lambda index: self.open_row(index.row()) if index.column() == 4 else None
        )
        layout.addWidget(self.table, 1)
        self.no_results = QWidget()
        empty = box(self.no_results, gap=8)
        empty.addStretch()
        self.none = label("", "title")
        self.no_match_hint = label("", "sub")
        self.reset = button("", "text", self.reset_filters)
        for widget in (self.none, self.no_match_hint, self.reset):
            empty.addWidget(widget, alignment=Qt.AlignCenter)
        empty.addStretch()
        layout.addWidget(self.no_results, 1)
        self.pages.addWidget(page)

    def refresh(self):
        self.help.setText(t("help"))
        self.language.setText("English" if i18n.chinese else "简体中文")
        for key, tab in self.tabs.items():
            tab.setText(t(key))
            tab.setChecked(key == self.mode)
            tab.setIcon(icon(key, 18, GREEN if key == self.mode else "#657B8B"))
        self.ignore.setText(t("ignore"))
        self.ignore.setFixedWidth(self.ignore.sizeHint().width())
        self.ignore.setToolTip(t("ignore_tip"))
        self.swap.setToolTip(t("swap"))
        self.swap.setAccessibleName(t("swap"))
        self.demo.setText(t("demo"))
        self.read_only.setText(t("no_writes"))
        self.left.setVisible(self.mode != "verify")
        self.reference.setVisible(self.mode == "verify")
        self.swap.setVisible(self.mode == "compare")
        self.right.setVisible(self.mode != "snapshot")
        self.ignore.setVisible(self.mode != "verify")
        for picker in (self.left, self.right, self.reference):
            picker.refresh()
        self.csv.setText(t("csv"))
        self.save.setText(t("save"))
        self.search.setPlaceholderText(t("search"))
        self.no_match_hint.setText(t("filter_empty"))
        self.reset.setText(t("clear_filter"))
        self.csv.setToolTip(t("all_csv"))
        self.search.setAccessibleName(t("search_hint"))
        self.table.setColumnWidth(1, 218 if i18n.chinese else 278)
        self.table.setColumnWidth(2, 124)
        self.table.setColumnWidth(3, 124)
        self.update_button()

    def update_button(self):
        source = self.reference if self.mode == "verify" else self.left
        ready = bool(source.path and (self.mode == "snapshot" or self.right.path))
        demo = bool(self.in_demo())
        self.demo.setVisible(self.mode == "compare" and not (self.left.path or self.right.path))
        self.offline.setText(t("demo_live" if demo else "local"))
        self.clear.setText(t("exit_demo" if demo else "clear"))
        self.clear.setVisible(any(p.path for p in self.pickers))
        self.swap.setEnabled(not self.worker and bool(self.left.path or self.right.path))
        if ready:
            self.empty_title.setText(t("ready_" + self.mode))
        elif source.path or (self.mode != "snapshot" and self.right.path):
            name = t("backup" if source.path else source.kind)
            self.empty_title.setText(t("next_pick", item=name.lower()))
        else:
            self.empty_title.setText(t("initial_" + self.mode))
        self.guide.setText(t("ready_hint" if ready else "guide_" + self.mode))
        self.start.setEnabled(ready or bool(self.worker))
        self.start.setProperty("running", bool(self.worker))
        self.start.style().unpolish(self.start)
        self.start.style().polish(self.start)
        if self.worker:
            self.start.setText(t("cancel"))
            self.start.setIcon(icon("close", 17, "#AC3441"))
        else:
            self.start.setText(t("repeat" if self.result else "start_" + self.mode))
            self.start.setIcon(
                icon("repeat" if self.result else "go", 18, "white" if ready else "#587479")
            )

    def change_mode(self, mode):
        if self.mode != mode:
            if self.in_demo():
                self.clear_all()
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

    def picked(self, picker):
        # Keep temporary examples separate from a user's real comparison.
        if self.example and picker.path and picker.path.parent != self.example.root:
            root = self.example.root
            self.clear_demo()
            for other in self.pickers:
                if other.path and other.path.parent == root:
                    other.set_path(None)
        self.invalidate()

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
        self.footer_note.setToolTip("")
        self.debounce.stop()
        self.search.clear()
        self.status = "all"
        self.model.beginResetModel()
        self.model.rows = []
        self.model.endResetModel()
        self.table.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
        self.model.sort_column = -1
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
        self.steps.show()
        self.active_step = None
        self.show_step("scan")
        self.progress_title.setText(t("scan"))
        self.current.setText(t("scan_hint"))
        self.percent.clear()
        self.progress_bytes.clear()
        self.bar.setRange(0, 0)
        self.worker.start()

    def show_step(self, phase):
        step = {"hash": 1, "recheck": 2, "finish": 2}.get(phase, 0)
        if step == self.active_step:
            return
        self.active_step = step
        for i, name in enumerate(("list_step", "hash_step", "finish_step")):
            item = self.phases[i]
            prefix = "✓" if i < step else f"0{i + 1}"
            item.setText(f"{prefix}   {t(name)}")
            item.setStyleSheet(f"color: {GREEN}; font-weight: 600;" if i <= step else "")

    def progress(self, info):
        if not self.worker or self.worker.stop.is_set():
            return
        self.show_step(info.phase)
        self.progress_title.setText(t(info.phase))
        if info.phase == "hash":
            total = info.total or info.total_files or 1
            self.bar.setRange(0, 1000)
            self.bar.setValue(int((info.done if info.total else info.files) * 1000 / total))
            self.percent.setText(f"{self.bar.value() / 10:.1f}%")
            self.progress_bytes.setText(
                f"{info.files:,} / {info.total_files:,}    ·    {human(info.done)} / {human(info.total)}"
            )
        else:
            self.bar.setRange(0, 0)
            self.percent.clear()
            self.progress_bytes.clear()
        current = t("backup" if info.side else "source") + "   /   " + info.path
        self.current.setText(
            self.current.fontMetrics().elidedText(current, Qt.ElideMiddle, self.width() - 200)
            if info.path
            else t("scan_hint")
            if info.phase == "scan"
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
            self.table.setFocus()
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
            self.verdict.setText(t("one_issue") if issues == 1 else t("issues", n=f"{issues:,}"))
        else:
            self.verdict.setText(t("saved_ready" if self.mode == "snapshot" else "match"))
        self.mark.setPixmap(summary_ring(counts))
        self.mark.setToolTip(" • ".join(f"{t(key)} {count:,}" for key, count in counts.items()))
        self.save.setVisible(self.mode != "verify")
        self.save.setEnabled(self.result.can_save)
        self.save.setToolTip("" if self.result.can_save else t("incomplete"))
        self.table.setColumnHidden(3, self.mode == "snapshot")
        for key, item in self.filters.items():
            count = total if key == "all" else counts[key]
            if key == "review":
                count = issues if issues < total else 0
            item.setToolTip(f"{t(key)}  {count:,}")
            item.setVisible(key == "all" or count > 0)
        self.fit_filters()
        skipped = self.result.source.skipped + (
            self.result.backup.skipped if self.result.backup else 0
        )
        notes = [t("detail_hint")]
        if self.result.source.ignore_system:
            notes.insert(0, t("skipped", n=skipped))
        self.footer_note.setText("   ·   ".join(notes))
        self.footer_note.setToolTip(self.footer_note.text())
        self.set_status(self.status)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.result:
            self.fit_filters()

    def fit_filters(self):
        items = [item for item in self.filters.values() if not item.isHidden()]
        # Leave space for the minimum search width, gaps and outer margins.
        available = self.width() - 240 - 6 * len(items)
        width = sum(item.fontMetrics().horizontalAdvance(item.toolTip()) + 27 for item in items)
        compact = width > available
        labels_only = compact and width - len(items) * 11 > available
        for key, item in self.filters.items():
            if item.property("compact") != compact:
                item.setProperty("compact", compact)
                item.style().unpolish(item)
                item.style().polish(item)
            item.setText(t(key) if labels_only else item.toolTip())
            item.setAccessibleName(item.toolTip())

    def set_status(self, status):
        self.status = status
        for key, item in self.filters.items():
            item.setChecked(key == status)
        self.apply_filter()

    def apply_filter(self):
        if not self.result:
            return
        self.model.show_rows(self.result, self.status, self.search.text())
        total = len(self.result.rows)
        count = len(self.model.rows)
        paths = f"{count:,} / {total:,}" if count != total else f"{total:,}"
        self.stats.setText(t("time", n=paths, s=f"{self.result.elapsed:.2f}"))
        self.table.setVisible(bool(self.model.rows))
        self.no_results.setVisible(not self.model.rows)
        self.none.setText(t("none" if self.result.rows else "no_rows"))
        self.no_match_hint.setVisible(bool(self.result.rows))
        self.reset.setVisible(bool(self.result.rows))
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
        self.steps.hide()
        self.progress_title.setText(t("saving"))
        self.percent.clear()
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
                + self.footer_note.fontMetrics().elidedText(
                    str(job.path), Qt.ElideMiddle, max(90, self.footer_note.width() - 94)
                )
            )
            self.footer_note.setToolTip(str(job.path))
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
        info = QDialog(self)
        info.setWindowTitle(t("help"))
        info.resize(620, min(520 if i18n.chinese else 610, self.height() - 30))
        layout = box(info, pad=24, gap=16)
        heading = box(horizontal=True)
        logo = label()
        logo.setPixmap(QIcon(LOGO).pixmap(QSize(34, 34)))
        heading.addWidget(logo)
        heading.addWidget(label("CopyCheck", "brand"))
        heading.addWidget(label("v" + __version__, "badge"))
        heading.addStretch()
        layout.addLayout(heading)
        scroll = QScrollArea()
        scroll.setObjectName("inspector")
        scroll.setWidgetResizable(True)
        area = QWidget()
        content = box(area, gap=11)
        for paragraph in t("help_body").split("\n\n"):
            title, sep, body = paragraph.partition("\n")
            if sep:
                content.addWidget(label(title, "path"))
            content.addWidget(label(body or title, "sub", True))
            content.addSpacing(4)
        content.addStretch()
        scroll.setWidget(area)
        layout.addWidget(scroll)
        layout.addWidget(button(t("close"), "primary", info.accept), alignment=Qt.AlignRight)
        info.exec()
        info.deleteLater()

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
