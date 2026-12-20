"""Wraps yt-dlp: downloads a video, reports progress, supports cancellation."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import yt_dlp

from vidfit.ffmpeg_path import ffmpeg


class DownloadFailed(Exception):
    pass


class _Cancelled(Exception):
    pass


def download(
    url: str,
    dest_dir: Path,
    *,
    use_cookies: bool,
    on_progress: Callable[[float], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> Path:
    result: dict[str, Path] = {}

    def hook(info: dict) -> None:
        if cancel_check is not None and cancel_check():
            raise _Cancelled("download cancelled")
        status = info.get("status")
        if status == "downloading" and on_progress is not None:
            total = info.get("total_bytes") or info.get("total_bytes_estimate")
            downloaded = info.get("downloaded_bytes")
            if total and downloaded is not None:
                on_progress(min(downloaded / total, 1.0))
        elif status == "finished":
            if "filename" in info:
                result["path"] = Path(info["filename"])
            if on_progress is not None:
                on_progress(1.0)

    options = {
        "format": "bv*+ba/b",
        "merge_output_format": "mp4",
        "outtmpl": str(dest_dir / "%(title)s.%(ext)s"),
        "ffmpeg_location": str(ffmpeg()),
        "quiet": True,
        "noprogress": True,
        "progress_hooks": [hook],
    }
    if use_cookies:
        options["cookiesfrombrowser"] = ("firefox",)

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])
    except Exception as exc:
        for pattern in ("*.part", "*.ytdl"):
            for leftover in dest_dir.glob(pattern):
                leftover.unlink(missing_ok=True)
        raise DownloadFailed(str(exc)) from exc

    return result["path"]
