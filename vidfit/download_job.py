"""Download a link, then compress it if it's over the limit — one pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from vidfit.download import DownloadFailed, download
from vidfit.job import JobStatus, run_job


@dataclass(frozen=True)
class DownloadJobResult:
    status: JobStatus
    url: str
    output: Path | None
    size_bytes: int | None
    message: str


def run_download_job(
    url: str,
    dest_dir: Path,
    limit_bytes: int,
    *,
    use_cookies: bool,
    on_progress: Callable[[str, float], None] | None = None,
    on_process: Callable[[object], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> DownloadJobResult:
    try:
        downloaded_path = download(
            url,
            dest_dir,
            use_cookies=use_cookies,
            on_progress=(lambda f: on_progress("baixando", f)) if on_progress else None,
            cancel_check=cancel_check,
        )
    except DownloadFailed as exc:
        return DownloadJobResult(JobStatus.FAILED, url, None, None, str(exc))

    result = run_job(
        downloaded_path,
        limit_bytes,
        on_progress=(lambda f: on_progress("comprimindo", f)) if on_progress else None,
        on_process=on_process,
    )

    if result.status is JobStatus.SKIPPED_ALREADY_SMALL:
        output = downloaded_path
        size_bytes = downloaded_path.stat().st_size
    else:
        output = result.output
        size_bytes = result.size_bytes

    return DownloadJobResult(result.status, url, output, size_bytes, result.message)
