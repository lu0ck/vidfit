"""The app's single window: drag files in, pick a limit, compress."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from PySide6.QtCore import QSettings, QThread, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFontMetrics, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from vidfit.download import is_valid_url
from vidfit.download_job import DownloadJobResult
from vidfit.ffmpeg_path import FfmpegMissing, find_tool
from vidfit.gui.download_worker import DownloadWorker
from vidfit.gui.settings_dialog import SettingsDialog
from vidfit.gui.style import (
    ACCENT,
    DONE_COLOR,
    FAIL_COLOR,
    SKIP_COLOR,
    STYLESHEET,
)
from vidfit.gui.worker import CompressWorker
from vidfit.job import JobStatus
from vidfit.settings import AppSettings

DEFAULT_LIMIT_MB = 20


def _build_icon() -> QIcon:
    """Draws VidFit's icon in code: two red-on-transparent downward
    chevrons on a rounded square, no bundled image asset needed."""
    size = 128
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    bg = QPainterPath()
    bg.addRoundedRect(4, 4, size - 8, size - 8, 24, 24)
    painter.fillPath(bg, QColor(ACCENT))

    cx = size / 2
    for offset in (-30, 10):
        chevron = QPainterPath()
        chevron.moveTo(cx - 25, 30 + offset)
        chevron.lineTo(cx + 25, 30 + offset)
        chevron.lineTo(cx, 65 + offset)
        chevron.closeSubpath()
        painter.fillPath(chevron, QColor("white"))
    painter.end()
    return QIcon(pixmap)


class _ElidingLabel(QLabel):
    """A QLabel that shortens its text with "…" to fit its current width,
    instead of forcing its container to grow — plain QLabel has no such
    behavior, which is what let a long file name widen a list row past
    the viewport and force a horizontal scrollbar to reach its button."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self._full_text = text
        self.setToolTip(text)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_elided_width(self, width: int) -> None:
        # Set directly from the width the caller already computed for this
        # row, instead of overriding resizeEvent: an embedded QListWidget
        # row widget's resize is delivered through the Qt event queue, so a
        # resizeEvent-driven elide wouldn't apply until the next time the
        # event loop happens to run.
        metrics = QFontMetrics(self.font())
        self.setText(metrics.elidedText(self._full_text, Qt.TextElideMode.ElideRight, width))


class _FileList(QListWidget):
    """A QListWidget that announces its own resizes.

    A row widget attached with setItemWidget() is sized once, when it's
    attached — Qt never resizes it again on its own when the viewport
    later changes width (the window being resized, or a vertical
    scrollbar appearing once the window is actually shown). Re-fitting
    every reveal-folder row's width needs to know when that happens.
    """

    resized = Signal()

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().resizeEvent(event)
        self.resized.emit()


class MainWindow(QMainWindow):
    finished = Signal()

    def __init__(self, settings: AppSettings | None = None) -> None:
        super().__init__()
        self.settings = settings if settings is not None else AppSettings(QSettings("VidFit", "VidFit"))
        self._thread: QThread | None = None
        self._worker: CompressWorker | None = None
        self._download_thread: QThread | None = None
        self._download_worker: DownloadWorker | None = None
        self._download_row_index: int | None = None
        self._download_url: str = ""
        self._last_download_failed = False
        self._busy = False
        self._done_indices: set[int] = set()
        self._pending_map: list[int] = []
        self._reveal_rows: list[tuple[object, QWidget, _ElidingLabel, QPushButton]] = []
        self._run_counts: dict[JobStatus, int] = {}
        self.setWindowTitle("VidFit")
        self.setWindowIcon(_build_icon())
        self.setAcceptDrops(True)
        self.resize(640, 480)
        self.setMinimumSize(480, 360)
        self.setStyleSheet(STYLESHEET)
        self.queue: list[Path] = []

        heading = QLabel("VidFit")
        heading.setObjectName("heading")

        self.clear_button = QPushButton("Limpar histórico")
        self.clear_button.setObjectName("clearButton")
        self.clear_button.setCursor(Qt.CursorShape.PointingHandCursor)

        self.settings_button = QPushButton("⚙")
        self.settings_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_button.setFixedWidth(36)

        heading_row = QHBoxLayout()
        heading_row.addWidget(heading)
        heading_row.addStretch()
        heading_row.addWidget(self.clear_button)
        heading_row.addWidget(self.settings_button)

        self.file_list = _FileList()
        self.file_list.setSpacing(2)
        self.file_list.resized.connect(self._relayout_reveal_rows)

        self.status_label = QLabel("Arraste os vídeos para a lista abaixo.")
        self.status_label.setObjectName("dropHint")
        self.status_label.setWordWrap(True)

        self.link_input = QLineEdit()
        self.link_input.setPlaceholderText("Cole o link aqui")

        self.download_button = QPushButton("Baixar")
        self.download_button.setCursor(Qt.CursorShape.PointingHandCursor)

        link_row = QHBoxLayout()
        link_row.setSpacing(10)
        link_row.addWidget(self.link_input, stretch=1)
        link_row.addWidget(self.download_button)

        self.limit_spin = QSpinBox()
        self.limit_spin.setRange(1, 500)
        self.limit_spin.setSuffix(" MB")
        self.limit_spin.setValue(DEFAULT_LIMIT_MB)

        self.compress_button = QPushButton("Comprimir")
        self.compress_button.setCursor(Qt.CursorShape.PointingHandCursor)

        limit_row = QHBoxLayout()
        limit_row.setSpacing(10)
        limit_label = QLabel("Limite de tamanho:")
        limit_row.addWidget(limit_label)
        limit_row.addWidget(self.limit_spin)
        limit_row.addStretch()
        limit_row.addWidget(self.compress_button)

        layout = QVBoxLayout()
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        layout.addLayout(heading_row)
        layout.addWidget(self.status_label)
        layout.addWidget(self.file_list, stretch=1)
        layout.addLayout(link_row)
        layout.addLayout(limit_row)

        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

        self.compress_button.clicked.connect(self._start_compress)
        self.download_button.clicked.connect(self._start_download)
        self.clear_button.clicked.connect(self._clear_history)
        self.settings_button.clicked.connect(self._open_settings)
        self._check_ffmpeg()

    def _check_ffmpeg(self) -> None:
        try:
            find_tool("ffmpeg")
            find_tool("ffprobe")
        except FfmpegMissing as exc:
            self.compress_button.setEnabled(False)
            self.download_button.setEnabled(False)
            self.status_label.setText(str(exc))

    def _open_settings(self) -> None:
        SettingsDialog(self.settings, self).exec()

    def _clear_history(self) -> None:
        self.file_list.clear()  # also drops every setItemWidget row Qt owns
        self._reveal_rows = []
        self.queue.clear()
        self._done_indices.clear()
        self._pending_map = []
        self._run_counts = {}
        self.status_label.setText("Arraste os vídeos para a lista abaixo.")

    def limit_bytes(self) -> int:
        return self.limit_spin.value() * 1_000_000

    def add_files(self, paths: Iterable[Path]) -> None:
        for path in paths:
            path = Path(path)
            if path.is_dir() or path in self.queue:
                continue
            self.queue.append(path)
            self.file_list.addItem(path.name)

    def dragEnterEvent(self, event) -> None:  # noqa: N802 (Qt override)
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802 (Qt override)
        urls = event.mimeData().urls()
        self.add_files(Path(url.toLocalFile()) for url in urls)
        event.acceptProposedAction()

    def _start_compress(self) -> None:
        if self._busy:
            return  # a run is already in progress; ignore a stray click

        self._pending_map = [i for i in range(len(self.queue)) if i not in self._done_indices]
        if not self._pending_map:
            # Nothing new to do: still report "finished" so the UI state
            # (and anything waiting on this signal) resolves normally.
            self.finished.emit()
            return

        self._busy = True
        self._run_counts = {}
        self.compress_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.limit_spin.setEnabled(False)
        self.clear_button.setEnabled(False)

        pending_files = [self.queue[i] for i in self._pending_map]
        self._thread = QThread()
        self._worker = CompressWorker(pending_files, self.limit_bytes())
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.job_done.connect(self._on_job_done)
        self._worker.all_done.connect(self._on_all_done)
        self._thread.start()

    def _on_progress(self, local_index: int, fraction: float) -> None:
        index = self._pending_map[local_index]
        item = self.file_list.item(index)
        name = self.queue[index].name
        item.setText(f"{name} — {fraction * 100:.0f}%")

    def _on_job_done(self, local_index: int, result) -> None:
        index = self._pending_map[local_index]
        self._done_indices.add(index)
        self._run_counts[result.status] = self._run_counts.get(result.status, 0) + 1
        item = self.file_list.item(index)
        name = self.queue[index].name
        size_bytes = result.size_bytes
        if size_bytes is None:
            size_bytes = self.queue[index].stat().st_size
        reveal_path = result.output if result.output is not None else self.queue[index]
        self._apply_outcome_style(item, name, result.status, size_bytes, result.message, reveal_path=reveal_path)

    def _apply_outcome_style(
        self,
        item,
        name: str,
        status: JobStatus,
        size_bytes: int,
        message: str,
        reveal_path: Path | None = None,
    ) -> None:
        if status is JobStatus.DONE:
            item.setText(f"✓ {name} — OK, {size_bytes / 1_000_000:.2f} MB")
            item.setForeground(DONE_COLOR)
        elif status is JobStatus.SKIPPED_ALREADY_SMALL:
            item.setText(f"– {name} — já estava abaixo do limite ({size_bytes / 1_000_000:.2f} MB)")
            item.setForeground(SKIP_COLOR)
        else:
            item.setText(f"✗ {name} — falhou: {message}")
            item.setForeground(FAIL_COLOR)

        if status in (JobStatus.DONE, JobStatus.SKIPPED_ALREADY_SMALL) and reveal_path is not None:
            self._attach_reveal_button(item, reveal_path)

    def _attach_reveal_button(self, item, path: Path) -> None:
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(8, 4, 8, 4)
        label = _ElidingLabel(item.text())
        label.setStyleSheet(f"color: {item.foreground().color().name()};")
        reveal_button = QPushButton("Abrir pasta")
        reveal_button.setCursor(Qt.CursorShape.PointingHandCursor)
        reveal_button.setToolTip("Abrir a pasta onde este arquivo está")
        reveal_button.clicked.connect(lambda: self._open_containing_folder(path))
        row_layout.addWidget(label, stretch=1)
        row_layout.addWidget(reveal_button)
        self._reveal_rows.append((item, row, label, reveal_button))
        self._size_reveal_row(row, label, reveal_button, item=item)
        self.file_list.setItemWidget(item, row)

    def _size_reveal_row(self, row: QWidget, label: _ElidingLabel, button: QPushButton, *, item=None) -> None:
        # The row is pinned to the list's own current viewport width (not
        # its natural, full-text width) so a long file name elides inside
        # the label instead of widening the row past the viewport and
        # forcing a horizontal scrollbar just to reach the button. The
        # viewport's width when a row is first built doesn't match its
        # real, settled width once the window is actually shown (a
        # vertical scrollbar reserves space only then) — and it changes
        # again whenever the window itself is resized — so this is also
        # re-run from _relayout_reveal_rows whenever the list resizes, not
        # only once at row-creation time.
        row_width = self.file_list.viewport().width() or row.sizeHint().width()
        row_height = row.sizeHint().height()
        row_layout = row.layout()
        margins = row_layout.contentsMargins()
        label_width = row_width - margins.left() - margins.right() - row_layout.spacing() - button.sizeHint().width()
        label.set_elided_width(max(label_width, 0))
        row.setFixedSize(row_width, row_height)
        if item is not None:
            # The item's sizeHint controls the row rect the view reserves,
            # but QListWidget squashes the *widget itself* back down to its
            # own (text-sized) default size when it's embedded, regardless
            # of that rect — a fixed size on the widget is what actually
            # keeps the row (and the button inside it) from being squeezed
            # down.
            item.setSizeHint(row.size())

    def _relayout_reveal_rows(self) -> None:
        for item, row, label, button in self._reveal_rows:
            self._size_reveal_row(row, label, button, item=item)

    def _open_containing_folder(self, path: Path) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    def _start_download(self) -> None:
        if self._busy:
            return  # a run is already in progress; ignore a stray click

        url = self.link_input.text().strip()
        if not url:
            return  # nothing to download; nothing was ever "running"

        if not is_valid_url(url):
            self.file_list.addItem(url)
            item = self.file_list.item(self.file_list.count() - 1)
            self._apply_outcome_style(
                item, url, JobStatus.FAILED, 0, "link inválido — cole uma URL http(s) completa"
            )
            return  # fails immediately, visibly, with no network round-trip

        self._busy = True
        self.compress_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.limit_spin.setEnabled(False)
        self.clear_button.setEnabled(False)

        self._download_url = url
        self.queue.append(Path(url))
        self._download_row_index = len(self.queue) - 1
        self.file_list.addItem(f"{url} — baixando 0%")

        self._download_thread = QThread()
        self._download_worker = DownloadWorker(
            url,
            self.settings.download_dir,
            self.limit_bytes(),
            use_cookies=self.settings.use_firefox_cookies,
        )
        self._download_worker.moveToThread(self._download_thread)
        self._download_thread.started.connect(self._download_worker.run)
        self._download_worker.progress.connect(self._on_download_progress)
        self._download_worker.done.connect(self._on_download_done)
        self._download_worker.all_done.connect(self._on_download_all_done)
        self._download_thread.start()

    def _on_download_progress(self, phase: str, fraction: float) -> None:
        item = self.file_list.item(self._download_row_index)
        item.setText(f"{self._download_url} — {phase} {fraction * 100:.0f}%")

    def _on_download_done(self, result: DownloadJobResult) -> None:
        index = self._download_row_index
        self._done_indices.add(index)
        item = self.file_list.item(index)
        if result.output is not None:
            self.queue[index] = result.output
            name = result.output.name
        else:
            name = self._download_url
        size_bytes = result.size_bytes if result.size_bytes is not None else 0
        self._apply_outcome_style(item, name, result.status, size_bytes, result.message, reveal_path=result.output)
        self._last_download_failed = result.status is JobStatus.FAILED

    def _on_download_all_done(self) -> None:
        if self._download_thread is not None:
            self._download_thread.quit()
            self._download_thread.wait()
            self._download_thread = None
        self._download_worker = None
        self._busy = False
        self.compress_button.setEnabled(True)
        self.download_button.setEnabled(True)
        self.limit_spin.setEnabled(True)
        self.clear_button.setEnabled(True)
        if not self._last_download_failed:
            self.link_input.clear()  # a failed link stays so the user can fix and retry
        self.finished.emit()

    def _on_all_done(self) -> None:
        # The worker's run() has already returned (that's what all_done
        # means), so its thread's event loop has nothing left to do —
        # quit()+wait() here is a prompt, synchronous join, not a wait on
        # more work. Doing this here, in the same call that reports
        # "finished", guarantees the thread is fully stopped by the time
        # anyone reacts to that signal — including this window itself
        # being closed or destroyed right after. A separate
        # all_done -> thread.quit connection would only queue the quit
        # for later, racing whoever's waiting on "finished".
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
            self._thread = None
        self._worker = None
        self._busy = False
        self.compress_button.setEnabled(True)
        self.download_button.setEnabled(True)
        self.limit_spin.setEnabled(True)
        self.clear_button.setEnabled(True)
        self.status_label.setText(self._summarize_run())
        self.finished.emit()

    def _summarize_run(self) -> str:
        done = self._run_counts.get(JobStatus.DONE, 0)
        skipped = self._run_counts.get(JobStatus.SKIPPED_ALREADY_SMALL, 0)
        failed = self._run_counts.get(JobStatus.FAILED, 0)
        if not (done or skipped or failed):
            return "Arraste os vídeos para a lista abaixo."
        parts = []
        if done:
            parts.append(f"{done} comprimido(s)")
        if skipped:
            parts.append(f"{skipped} já estava(m) abaixo do limite")
        if failed:
            parts.append(f"{failed} falhou/falharam")
        return "Pronto — " + ", ".join(parts) + "."

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        if self._busy:
            if self._worker is not None:
                self._worker.cancel()
            if self._thread is not None:
                self._thread.quit()
                self._thread.wait(15_000)
            if self._download_worker is not None:
                self._download_worker.cancel()
            if self._download_thread is not None:
                self._download_thread.quit()
                self._download_thread.wait(15_000)
        event.accept()
