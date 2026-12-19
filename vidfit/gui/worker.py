"""Runs the compression queue off the GUI thread."""

from __future__ import annotations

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

    def run(self) -> None:
        for index, path in enumerate(self.files):
            try:
                result = run_job(
                    path,
                    self.limit_bytes,
                    on_progress=lambda fraction, i=index: self.progress.emit(i, fraction),
                )
            except Exception as exc:  # noqa: BLE001 - any failure becomes a FAILED result
                result = JobResult(JobStatus.FAILED, path, None, None, str(exc))
            self.job_done.emit(index, result)
        self.all_done.emit()
