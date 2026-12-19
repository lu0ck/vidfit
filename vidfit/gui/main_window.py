"""The app's single window: drag files in, pick a limit, compress."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from vidfit.ffmpeg_path import FfmpegMissing, find_tool
from vidfit.gui.worker import CompressWorker
from vidfit.job import JobStatus

DEFAULT_LIMIT_MB = 20


class MainWindow(QMainWindow):
    finished = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._thread: QThread | None = None
        self._worker: CompressWorker | None = None
        self._busy = False
        self._done_indices: set[int] = set()
        self._pending_map: list[int] = []
        self.setWindowTitle("VidFit")
        self.setAcceptDrops(True)
        self.queue: list[Path] = []

        self.file_list = QListWidget()
        self.limit_spin = QSpinBox()
        self.limit_spin.setRange(1, 500)
        self.limit_spin.setSuffix(" MB")
        self.limit_spin.setValue(DEFAULT_LIMIT_MB)
        self.compress_button = QPushButton("Comprimir")
        self.status_label = QLabel(
            "Arraste os vídeos para a lista abaixo."
        )

        limit_row = QHBoxLayout()
        limit_row.addWidget(QLabel("Limite:"))
        limit_row.addWidget(self.limit_spin)
        limit_row.addStretch()
        limit_row.addWidget(self.compress_button)

        layout = QVBoxLayout()
        layout.addWidget(self.status_label)
        layout.addWidget(self.file_list)
        layout.addLayout(limit_row)

        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

        self.compress_button.clicked.connect(self._start_compress)
        self._check_ffmpeg()

    def _check_ffmpeg(self) -> None:
        try:
            find_tool("ffmpeg")
            find_tool("ffprobe")
        except FfmpegMissing as exc:
            self.compress_button.setEnabled(False)
            self.status_label.setText(str(exc))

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
        self.compress_button.setEnabled(False)
        self.limit_spin.setEnabled(False)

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
        item = self.file_list.item(index)
        name = self.queue[index].name
        if result.status is JobStatus.DONE:
            item.setText(f"{name} — OK, {result.size_bytes / 1_000_000:.2f} MB")
        elif result.status is JobStatus.SKIPPED_ALREADY_SMALL:
            size_mb = self.queue[index].stat().st_size / 1_000_000
            item.setText(f"{name} — já estava abaixo do limite ({size_mb:.2f} MB)")
        else:
            item.setText(f"{name} — falhou: {result.message}")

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
        self.limit_spin.setEnabled(True)
        self.finished.emit()

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        if self._busy:
            if self._worker is not None:
                self._worker.cancel()
            if self._thread is not None:
                self._thread.quit()
                self._thread.wait(15_000)
        event.accept()
