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
        encoding="utf-8",
        errors="replace",
        creationflags=STARTUP_FLAGS,
    )
    if result.returncode != 0:
        raise NotAVideo(path, result.stderr.strip() or "ffprobe falhou")

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise NotAVideo(path, f"saída inválida do ffprobe: {exc}") from exc

    fmt = data.get("format", {})
    format_name = fmt.get("format_name", "")
    # Still-image containers/demuxers: ffprobe happily reports a JPEG or a
    # PNG as a single "video" stream with a tiny nonzero duration, which
    # would otherwise sail through as a (very small, already "fine") video.
    if format_name == "image2" or format_name.endswith("_pipe"):
        raise NotAVideo(path, "é uma imagem, não um vídeo")

    streams = data.get("streams", [])

    def _is_real_video_stream(s: dict) -> bool:
        if s.get("codec_type") != "video":
            return False
        # An embedded cover-art frame (e.g. an MP3's album art) is a
        # "video" stream too, but it isn't the content to compress.
        return not s.get("disposition", {}).get("attached_pic")

    video_stream = next((s for s in streams if _is_real_video_stream(s)), None)
    if video_stream is None:
        raise NotAVideo(path, "nenhuma faixa de vídeo encontrada")

    has_audio = any(s.get("codec_type") == "audio" for s in streams)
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

    try:
        width = int(video_stream["width"])
        height = int(video_stream["height"])
    except (KeyError, TypeError, ValueError) as exc:
        raise NotAVideo(path, f"dimensões do vídeo ausentes ou inválidas: {exc}") from exc

    return MediaInfo(
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        has_audio=has_audio,
        size_bytes=path.stat().st_size,
    )
