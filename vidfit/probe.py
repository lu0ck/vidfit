"""Reads a video file's metadata via ffprobe."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from vidfit.ffmpeg_path import STARTUP_FLAGS, ffprobe


class NotAVideo(Exception):
    """Raised when `path` is not a video ffprobe can make sense of."""

    def __init__(self, path: Path, detail: str) -> None:
        super().__init__(f"{path} não é um vídeo utilizável: {detail}")
        self.path = path
        self.detail = detail


@dataclass(frozen=True)
class MediaInfo:
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool
    size_bytes: int


def _parse_fps(rate: str) -> float:
    return float(Fraction(rate))


def probe(path: Path) -> MediaInfo:
    result = subprocess.run(
        [
            str(ffprobe()),
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        creationflags=STARTUP_FLAGS,
    )
    if result.returncode != 0:
        raise NotAVideo(path, result.stderr.strip() or "ffprobe falhou")

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise NotAVideo(path, f"saída inválida do ffprobe: {exc}") from exc

    streams = data.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video_stream is None:
        raise NotAVideo(path, "nenhuma faixa de vídeo encontrada")

    has_audio = any(s.get("codec_type") == "audio" for s in streams)

    fmt = data.get("format", {})
    try:
        duration = float(fmt.get("duration", 0))
    except (TypeError, ValueError):
        duration = 0.0
    if duration <= 0:
        raise NotAVideo(path, "duração do vídeo ausente ou inválida")

    try:
        fps = _parse_fps(video_stream.get("r_frame_rate", "0/1"))
    except (ValueError, ZeroDivisionError) as exc:
        raise NotAVideo(path, f"taxa de quadros inválida: {exc}") from exc

    return MediaInfo(
        duration=duration,
        width=int(video_stream["width"]),
        height=int(video_stream["height"]),
        fps=fps,
        has_audio=has_audio,
        size_bytes=path.stat().st_size,
    )
