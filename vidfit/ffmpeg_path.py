"""Locates the ffmpeg/ffprobe binaries this app uses, bundled or on PATH."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Sequence


class FfmpegMissing(Exception):
    """Raised when a required tool (ffmpeg or ffprobe) cannot be found."""

    def __init__(self, name: str) -> None:
        super().__init__(
            f"{name} não foi encontrado. Instale o ffmpeg ou reinstale o VidFit."
        )
        self.name = name


# On Windows, hide the console window ffmpeg/ffprobe would otherwise flash.
STARTUP_FLAGS: int = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def _bundled_dir() -> Path | None:
    # PyInstaller one-file builds extract bundled data to sys._MEIPASS.
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    # Running from source: a `vendor/` directory next to the package, for
    # local testing of the packaging step before a real build exists.
    vendor = Path(__file__).resolve().parent.parent / "vendor"
    if vendor.is_dir():
        return vendor
    return None


def find_tool(name: str, *, search_path: Sequence[Path] | None = None) -> Path:
    """Find `name` (e.g. "ffmpeg"), bundled first, then on PATH.

    Raises FfmpegMissing if it cannot be found anywhere.
    """
    exe_name = f"{name}.exe" if sys.platform == "win32" else name

    candidates: list[Path] = []
    bundled = _bundled_dir()
    if bundled is not None:
        candidates.append(bundled / exe_name)
    if search_path:
        candidates.extend(Path(p) / exe_name for p in search_path)

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    on_path = shutil.which(name)
    if on_path:
        return Path(on_path)

    raise FfmpegMissing(name)


def ffmpeg() -> Path:
    return find_tool("ffmpeg")


def ffprobe() -> Path:
    return find_tool("ffprobe")
