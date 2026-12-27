"""CopyCheck desktop application."""

import sys
from functools import partial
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
from .html_report import save_html
from .i18n import t
from .reports import save_csv, save_manifest
from .visuals import COLORS, GREEN, LOGO, STYLE, TINTS, graphic, icon
from .widgets import (
    FILE_TYPES,
    ElidedHint,
    Picker,
    ResultsModel,
    RowDelegate,
    Toggle,
    box,
    button,
    human,
    inspector,
    label,
    menu_button,
    summary_ring,
)


class Worker(QThread):
    progress = Signal(object)

    def __init__(self, mode, origin, target, ignore, parent, min_bytes=1):
        super().__init__(parent)
        self.args = mode, origin, target
        self.ignore = ignore
        self.pause = Event()
        self.min_bytes = min_bytes
        self.stop = Event()
        self.result = self.error = None

    def run(self):
        try:
            self.result = run(
                *self.args,
                ignore_system=self.ignore,
                notify=self.progress.emit,
                cancel=self.stop,
                pause=self.pause,
                min_bytes=self.min_bytes,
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
        self.kind = "file_type"
        self.min_bytes = 1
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
        self.footer_note = ElidedHint()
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
        self.brand = label("CopyCheck", "brand")
        bar.addWidget(self.brand)
        bar.addStretch()
        track = QFrame()
        track.setObjectName("switcher")
        modes = box(track, horizontal=True, gap=2, pad=4)
        self.tabs = {}
        for key in ("compare", "snapshot", "verify", "duplicates"):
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
        self.folder = Picker("folder")
        self.pickers = (self.left, self.reference, self.right, self.folder)
        for picker in self.pickers:
            picker.changed.connect(lambda p=picker: self.picked(p))
        self.swap = button("", "swap", self.swap_paths)
        self.swap.setIcon(icon("swap", 20, GREEN))
        self.swap.setIconSize(QSize(20, 20))
        self.swap.setFixedSize(42, 42)
        self.files.addWidget(self.folder, 1)
        self.files.addWidget(self.left, 1)
        self.files.addWidget(self.reference, 1)
        self.files.addWidget(self.swap)
        self.files.addWidget(self.right, 1)
        body.addWidget(self.file_row, 1)
        self.actions = QWidget()
        self.action_row = box(self.actions, horizontal=True, gap=12)
        self.minimum = menu_button()
        self.minimum.menu().aboutToShow.connect(self.minimum_menu)
        self.action_row.addWidget(self.minimum)
        self.action_row.addStretch()
        self.ignore = Toggle()
        self.ignore.setCursor(Qt.PointingHandCursor)
        self.ignore.toggled.connect(self.invalidate)
        self.clear = button("", "flat", self.clear_all, "close")
        self.start = button("", "primary", self.start_or_stop)
        self.start.setIconSize(QSize(18, 18))
        body.addWidget(self.actions)

    def minimum_menu(self):
        menu = self.minimum.menu()
        menu.clear()
        for size in (1, 100_000, 1_000_000, 10_000_000, 100_000_000, 1_000_000_000):
            action = menu.addAction(t("min_all") if size == 1 else human(size))
            action.setCheckable(True)
            action.setChecked(size == self.min_bytes)
            action.triggered.connect(lambda _, n=size: self.set_minimum(n))

    def set_minimum(self, size):
        if self.min_bytes != size:
            self.min_bytes = size
            self.invalidate()

    def types_menu(self):
        menu = self.types.menu()
        menu.clear()
        for kind in ("file_type", *FILE_TYPES, "others"):
            action = menu.addAction(t(kind))
            action.setCheckable(True)
            action.setChecked(kind == self.kind)
            action.triggered.connect(lambda _, k=kind: self.set_kind(k))

    def set_kind(self, kind):
        self.kind = kind
        self.types.setText(t(kind))
        self.apply_filter()
        self.fit_filters()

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
            self.footer.addWidget(self.minimum)
            self.footer.addWidget(self.clear)
        else:
            self.action_row.insertWidget(0, self.ignore)
            self.action_row.insertWidget(1, self.minimum)
            self.action_row.addWidget(self.clear)
            self.action_row.addWidget(self.start)
        self.ignore.setVisible(self.mode != "verify")
        self.minimum.setVisible(self.mode == "duplicates")
        self.clear.setVisible(any(p.path for p in self.active_pickers))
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
        elif self.result and (
            self.search.text() or self.status != "all" or self.kind != "file_type"
        ):
            self.reset_filters()

    def reset_filters(self):
        self.search.clear()
        self.debounce.stop()
        self.kind = "file_type"
        self.types.setText(t(self.kind))
        self.set_status("all")
        self.fit_filters()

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
        self.pause = button("", "", self.toggle_pause, "pause")
        layout.addWidget(self.pause, alignment=Qt.AlignHCenter)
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
        self.more = menu_button()
        self.more.menu().aboutToShow.connect(self.report_menu)
        heading.addWidget(self.save)
        heading.addWidget(self.more)
        heading.addWidget(self.csv)
        layout.addLayout(heading)

        filters = box(horizontal=True, gap=6)
        self.filters = {}
        for key in (
            "all",
            "review",
            "duplicate",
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
        self.types = menu_button()
        self.types.menu().aboutToShow.connect(self.types_menu)
        filters.addWidget(self.types)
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
        self.brand.setVisible(self.width() >= 1000)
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
        self.left.setVisible(self.mode in ("snapshot", "compare"))
        self.folder.setVisible(self.mode == "duplicates")
        self.minimum.setVisible(self.mode == "duplicates")
        self.reference.setVisible(self.mode == "verify")
        self.swap.setVisible(self.mode == "compare")
        self.right.setVisible(self.mode in ("compare", "verify"))
        self.ignore.setVisible(self.mode != "verify")
        for picker in self.pickers:
            picker.refresh()
        self.more.setText(t("more_reports"))
        self.types.setText(t(self.kind))
        self.csv.setText(t("csv"))
        self.save.setText(t("save"))
        self.search.setPlaceholderText(t("search"))
        self.no_match_hint.setText(t("filter_empty"))
        self.reset.setText(t("clear_filter"))
        self.csv.setToolTip(t("all_csv"))
        self.search.setAccessibleName(t("search_hint"))
        self.table.setColumnWidth(
            1, 148 if self.mode == "duplicates" else 218 if i18n.chinese else 278
        )
        self.table.setColumnWidth(2, 124)
        self.table.setColumnWidth(3, 124)
        self.update_button()

    @property
    def source_picker(self):
        return {"verify": self.reference, "duplicates": self.folder}.get(self.mode, self.left)

    @property
    def active_pickers(self):
        if self.mode in ("compare", "verify"):
            return self.source_picker, self.right
        return (self.source_picker,)

    def update_button(self):
        source = self.source_picker
        single = self.mode in ("snapshot", "duplicates")
        ready = bool(source.path and (single or self.right.path))
        demo = bool(self.in_demo())
        self.demo.setVisible(
            (self.mode == "compare" and not (self.left.path or self.right.path))
            or (self.mode == "duplicates" and not source.path)
        )
        self.minimum.setText(
            t("min_all") if self.min_bytes == 1 else t("min_size") + " ≥ " + human(self.min_bytes)
        )
        self.offline.setText(t("demo_live" if demo else "local"))
        self.clear.setText(t("exit_demo" if demo else "clear"))
        self.clear.setVisible(any(p.path for p in self.active_pickers))
        self.swap.setEnabled(not self.worker and bool(self.left.path or self.right.path))
        if ready:
            self.empty_title.setText(t("ready_" + self.mode))
        elif source.path or (not single and self.right.path):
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
            again = "repeat_scan" if self.mode == "duplicates" else "repeat"
            self.start.setText(t(again if self.result else "start_" + self.mode))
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
        if (
            self.example
            and picker.path
            and picker.path != self.example.root
            and picker.path.parent != self.example.root
        ):
            root = self.example.root
            self.clear_demo()
            for other in self.pickers:
                if other.path and (other.path == root or other.path.parent == root):
                    other.set_path(None)
        if self.example and not self.in_demo():
            self.clear_demo()
        self.invalidate()

    def clear_all(self):
        self.clear_demo()
        for picker in self.active_pickers:
            picker.set_path(None)

    def clear_demo(self):
        if self.example:
            self.example.cleanup()
            self.example = None
            self.min_bytes = self.before_example

    def invalidate(self):
        self.result = None
        self.pages.setCurrentIndex(0)
        self.footer_note.setText("")
        self.footer_note.setToolTip("")
        self.debounce.stop()
        self.search.clear()
        self.status = "all"
        self.kind = "file_type"
        self.types.setText(t(self.kind))
        self.model.beginResetModel()
        self.model.rows = []
        self.model.endResetModel()
        self.table.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
        self.model.sort_column = -1
        self.update_button()

    def in_demo(self):
        return self.example and any(
            picker.path
            and (picker.path == self.example.root or picker.path.parent == self.example.root)
            for picker in self.pickers
        )

    def try_example(self):
        self.clear_all()
        try:
            self.before_example = self.min_bytes
            self.example = Example()
        except OSError as exc:
            self.show_error("unknown", exc)
            return
        if self.mode == "duplicates":
            self.min_bytes = 1
            self.folder.set_path(self.example.root)
            self.folder.display_path = "CopyCheck / Example"
            self.start_or_stop()
            return
        self.left.set_path(self.example.source)
        self.right.set_path(self.example.backup)
        self.left.display_path = "CopyCheck / Original"
        self.right.display_path = "CopyCheck / Backup"
        self.start_or_stop()

    def lock_inputs(self, locked):
        for widget in (
            *self.tabs.values(),
            *self.pickers,
            self.minimum,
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
        origin = self.source_picker.path
        target = self.right.path if self.mode in ("compare", "verify") else None
        self.invalidate()
        minimum = self.min_bytes if self.mode == "duplicates" else 1
        self.worker = Worker(self.mode, origin, target, self.ignore.isChecked(), self, minimum)
        self.pause.setText(t("pause"))
        self.pause.setIcon(icon("pause"))
        self.pause.setEnabled(True)
        self.pause.show()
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

    def toggle_pause(self):
        job = self.worker
        if not isinstance(job, Worker) or job.stop.is_set():
            return
        if job.pause.is_set():
            job.pause.clear()
            self.progress_title.setText(self.previous_title)
            self.pause.setText(t("pause"))
            self.pause.setIcon(icon("pause"))
        else:
            job.pause.set()
            self.previous_title = self.progress_title.text()
            self.progress_title.setText(t("paused"))
            self.pause.setText(t("resume"))
            self.pause.setIcon(icon("play", 18, GREEN))

    def progress(self, info):
        if (
            not isinstance(self.worker, Worker)
            or self.worker.stop.is_set()
            or self.worker.pause.is_set()
        ):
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
        current = (
            t("backup" if info.side else "folder" if self.mode == "duplicates" else "source")
            + "   /   "
            + info.path
        )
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
            self.pause.setEnabled(False)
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
            self.empty_title.setText(t("stopped" if self.mode == "duplicates" else "cancelled"))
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
        if self.mode == "duplicates":
            groups = len(self.result.groups)
            if groups:
                title = t("one_group") if groups == 1 else t("groups", n=f"{groups:,}")
                self.verdict.setText(
                    title + "  ·  " + t("repeated", size=human(self.result.repeated_bytes))
                )
            else:
                self.verdict.setText(
                    t("not_checked", n=counts["unverified"]) if total else t("no_duplicates")
                )
            self.verdict.setToolTip(t("dup_hint"))
        elif not self.result.source.files:
            self.verdict.setText(t("empty"))
        elif issues:
            self.verdict.setText(t("one_issue") if issues == 1 else t("issues", n=f"{issues:,}"))
        else:
            self.verdict.setText(t("saved_ready" if self.mode == "snapshot" else "match"))
        if self.mode != "duplicates":
            self.verdict.setToolTip("")
        self.mark.setPixmap(
            graphic("duplicates" if self.result.groups else "same", 42, GREEN)
            if self.mode == "duplicates" and not counts["unverified"]
            else summary_ring(counts)
        )
        self.mark.setToolTip(" • ".join(f"{t(key)} {count:,}" for key, count in counts.items()))
        self.save.setVisible(self.mode in ("compare", "snapshot"))
        self.save.setEnabled(self.result.can_save)
        self.save.setToolTip("" if self.result.can_save else t("incomplete"))
        self.table.setColumnHidden(3, self.mode == "snapshot")
        for key, item in self.filters.items():
            count = total if key == "all" else counts[key]
            if key == "review":
                count = issues if issues < total else 0
            item.setToolTip(f"{t(key)}  {count:,}")
            item.setVisible(
                key == "all" or (count > 0 and not (key == "duplicate" and count == total))
            )
        self.fit_filters()
        skipped = self.result.source.skipped + (
            self.result.backup.skipped if self.result.backup else 0
        )
        notes = [t("detail_hint")]
        if self.result.source.ignore_system:
            notes.insert(0, t("skipped", n=skipped))
        self.footer_note.setText("   ·   ".join(notes))
        self.footer_note.setToolTip("   ·   ".join(notes))
        self.set_status(self.status)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.brand.setVisible(self.width() >= 1000)
        if self.result:
            self.fit_filters()

    def fit_filters(self):
        items = [item for item in self.filters.values() if not item.isHidden()]
        # Leave space for the minimum search width, gaps and outer margins.
        available = self.width() - 245 - self.types.sizeHint().width() - 6 * len(items)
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
        self.model.show_rows(self.result, self.status, self.search.text(), self.kind)
        total = len(self.result.rows)
        count = len(self.model.rows)
        paths = f"{count:,} / {total:,}" if count != total else f"{total:,}"
        stats = t("time", n=paths, s=f"{self.result.elapsed:.2f}")
        if self.mode == "duplicates":
            stats = t(
                "dup_scan",
                n=f"{len(self.result.source.files):,}",
                shown=f"{count:,}",
                s=f"{self.result.elapsed:.2f}",
            )
        self.stats.setText(stats)
        self.table.setVisible(bool(self.model.rows))
        self.no_results.setVisible(not self.model.rows)
        no_dupes = self.mode == "duplicates" and not self.result.rows
        self.none.setText(t("dup_none" if no_dupes else "none" if self.result.rows else "no_rows"))
        self.no_match_hint.setText(t("dup_limit" if no_dupes else "filter_empty"))
        self.no_match_hint.setVisible(bool(self.result.rows) or no_dupes)
        self.reset.setVisible(bool(self.result.rows))
        self.table.scrollToTop()

    def open_selected(self):
        self.open_row(self.table.currentIndex().row())

    def open_row(self, position):
        if 0 <= position < len(self.model.rows):
            inspector(self, self.model.rows[position], self.result)

    def report_menu(self):
        self.flush_search()
        menu = self.more.menu()
        menu.clear()
        for key, html, filtered in (
            ("view_csv", False, True),
            ("view_html", True, True),
            ("all_html", True, False),
        ):
            if not filtered:
                menu.addSeparator()
            caption = t(key) + (f"  ({len(self.model.rows):,})" if filtered else "")
            action = menu.addAction(caption)
            action.setEnabled(not filtered or bool(self.model.rows))
            action.triggered.connect(
                lambda _, h=html, f=filtered: self.export(False, html=h, filtered=f)
            )

    def flush_search(self):
        if self.debounce.isActive():
            self.debounce.stop()
            self.apply_filter()

    def export(self, manifest, *, html=False, filtered=False):
        if manifest:
            name, ext, writer = "copycheck-manifest", "json", save_manifest
            title = t("save")
        else:
            self.flush_search()
            if filtered and not self.model.rows:
                return
            name = "copycheck-duplicates" if self.mode == "duplicates" else "copycheck-report"
            if filtered:
                name += "-filtered"
            rows = tuple(self.model.rows) if filtered else None
            if html:
                ext = "html"
                writer = partial(save_html, rows=rows, chinese=i18n.chinese)
                title = t("view_html" if filtered else "all_html")
            else:
                ext = "csv"
                writer = partial(save_csv, rows=rows) if filtered else save_csv
                title = t("view_csv" if filtered else "csv")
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
        self.pause.hide()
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
            self.footer_note.setText(t("saved") + "  " + str(job.path))
            self.footer_note.setToolTip(str(job.path))
        else:
            self.footer_note.setText(t("save_stopped"))
            self.footer_note.setToolTip("")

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
        sections = t("help_body").split("\n\n")
        sections.insert(2, t("dup_help"))
        for paragraph in sections:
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
