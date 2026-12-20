"""Runs a download+compress job off the GUI thread."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from vidfit.download_job import DownloadJobResult, run_download_job
from vidfit.job import JobStatus


class DownloadWorker(QObject):
    progress = Signal(str, float)
    done = Signal(object)
    all_done = Signal()

    def __init__(self, url: str, dest_dir: Path, limit_bytes: int, *, use_cookies: bool) -> None:
        super().__init__()
        self.url = url
        self.dest_dir = dest_dir
        self.limit_bytes = limit_bytes
        self.use_cookies = use_cookies
        self._cancel_requested = False
        self._current_process: subprocess.Popen | None = None

    def cancel(self) -> None:
        """Stops the download phase (via cancel_check) or, if the
        compression phase has already started, terminates its ffmpeg
        process — same reasoning as CompressWorker.cancel()."""
        self._cancel_requested = True
        if self._current_process is not None:
            self._current_process.terminate()

    def _track_process(self, process: subprocess.Popen) -> None:
        self._current_process = process

    def run(self) -> None:
        try:
            result = run_download_job(
                self.url,
                self.dest_dir,
                self.limit_bytes,
                use_cookies=self.use_cookies,
                on_progress=self.progress.emit,
                on_process=self._track_process,
                cancel_check=lambda: self._cancel_requested,
            )
        except Exception as exc:  # noqa: BLE001 - any failure becomes a FAILED result
            result = DownloadJobResult(JobStatus.FAILED, self.url, None, None, str(exc))
        self._current_process = None
        self.done.emit(result)
        self.all_done.emit()
