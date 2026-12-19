"""Runs the compression queue off the GUI thread."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from vidfit.job import JobResult, JobStatus, run_job


class CompressWorker(QObject):
    progress = Signal(int, float)
    job_done = Signal(int, object)
    all_done = Signal()

    def __init__(self, files: list[Path], limit_bytes: int) -> None:
        super().__init__()
        self.files = list(files)
        self.limit_bytes = limit_bytes
        self._cancel_requested = False
        self._current_process: subprocess.Popen | None = None

    def cancel(self) -> None:
        """Stops the queue after the file currently encoding (terminating
        its ffmpeg process), so a window close doesn't leave the app
        stuck mid-encode or a truncated output file on disk."""
        self._cancel_requested = True
        if self._current_process is not None:
            self._current_process.terminate()

    def _track_process(self, process: subprocess.Popen) -> None:
        self._current_process = process

    def run(self) -> None:
        for index, path in enumerate(self.files):
            if self._cancel_requested:
                break
            try:
                result = run_job(
                    path,
                    self.limit_bytes,
                    on_progress=lambda fraction, i=index: self.progress.emit(i, fraction),
                    on_process=self._track_process,
                )
            except Exception as exc:  # noqa: BLE001 - any failure becomes a FAILED result
                result = JobResult(JobStatus.FAILED, path, None, None, str(exc))
            self._current_process = None
            if self._cancel_requested:
                break
            self.job_done.emit(index, result)
        self.all_done.emit()
