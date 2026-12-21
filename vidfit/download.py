"""Wraps yt-dlp: downloads a video, reports progress, supports cancellation."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

import yt_dlp

from vidfit.ffmpeg_path import ffmpeg


class DownloadFailed(Exception):
    pass


class _Cancelled(Exception):
    pass


def is_valid_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def download(
    url: str,
    dest_dir: Path,
    *,
    use_cookies: bool,
    on_progress: Callable[[float], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> Path:
    try:
        return _attempt_download(
            url, dest_dir, use_cookies=False, on_progress=on_progress, cancel_check=cancel_check
        )
    except _Cancelled:
        raise DownloadFailed("download cancelado") from None
    except DownloadFailed:
        if not use_cookies:
            raise
        # Logging in via cookies makes yt-dlp pick clients (e.g. YouTube's
        # "web" client) that need a JS challenge solver this app doesn't
        # bundle, which fails outright even for videos that never needed a
        # login — so cookies are worth trying only once the cookie-less
        # attempt has already failed.
        try:
            return _attempt_download(
                url, dest_dir, use_cookies=True, on_progress=on_progress, cancel_check=cancel_check
            )
        except _Cancelled:
            raise DownloadFailed("download cancelado") from None


def _attempt_download(
    url: str,
    dest_dir: Path,
    *,
    use_cookies: bool,
    on_progress: Callable[[float], None] | None,
    cancel_check: Callable[[], bool] | None,
) -> Path:
    # A fresh, private temp dir per call, instead of downloading straight
    # into dest_dir: yt-dlp writes one file per stream (video-only,
    # audio-only) before merging them, and on a repeat download of the
    # same video it treats a pre-existing final file as "already
    # downloaded" and skips the merge step entirely (no post_hooks call).
    # A per-call temp dir makes both of those impossible, and lets
    # cleanup remove exactly — and only — what this call produced,
    # whatever stage it reached, with one shutil.rmtree.
    temp_dir = dest_dir / f".vidfit-tmp-{uuid.uuid4().hex}"
    temp_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Path] = {}

    def hook(info: dict) -> None:
        if cancel_check is not None and cancel_check():
            raise _Cancelled("download cancelled")
        if info.get("status") == "downloading" and on_progress is not None:
            total = info.get("total_bytes") or info.get("total_bytes_estimate")
            downloaded = info.get("downloaded_bytes")
            if total and downloaded is not None:
                on_progress(min(downloaded / total, 1.0))

    def post_hook(final_path: str) -> None:
        # Fires once, after every postprocessing step (merge, remux) is
        # done, with the real final filename — unlike progress_hooks'
        # "finished" status, which fires per source stream and would
        # report an intermediate (and soon deleted) video- or audio-only
        # file for a merged download.
        result["path"] = Path(final_path)

    options = {
        "format": "bv*+ba/b",
        "merge_output_format": "mp4",
        "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
        "outtmpl": str(temp_dir / "%(title).150B [%(id)s].%(ext)s"),
        "ffmpeg_location": str(ffmpeg()),
        "quiet": True,
        "noprogress": True,
        "noplaylist": True,
        "progress_hooks": [hook],
        "post_hooks": [post_hook],
    }
    if use_cookies:
        options["cookiesfrombrowser"] = ("firefox",)

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])
    except _Cancelled:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise DownloadFailed(str(exc)) from exc

    try:
        if cancel_check is not None and cancel_check():
            # No hook fires during the final merge/remux (it isn't
            # interruptible from outside), so a cancellation that lands
            # there is only observable once yt-dlp's call returns. The
            # merge is left to finish; its result is discarded below
            # instead of being moved into dest_dir.
            raise _Cancelled("download cancelado")
        if "path" not in result:
            raise DownloadFailed("o download não produziu um arquivo final")

        final_path = dest_dir / result["path"].name
        shutil.move(str(result["path"]), str(final_path))
        if on_progress is not None:
            on_progress(1.0)
        return final_path
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
