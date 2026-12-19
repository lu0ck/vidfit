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


def _rotated_dimensions(video_stream: dict, width: int, height: int) -> tuple[int, int]:
    """Swaps width/height for a ±90°-rotated stream.

    ffprobe reports a video's *coded* width/height — the pixels as
    stored. A phone clip filmed in portrait is commonly stored as
    landscape with a 90° "please rotate me" tag, and ffmpeg's default
    -autorotate behavior displays (and, when filtering, decodes) it
    already rotated. plan.py must size against what's actually shown,
    or the output gets scaled to the wrong aspect ratio and looks
    squashed.
    """
    rotation: float | None = None

    tag_rotate = video_stream.get("tags", {}).get("rotate")
    if tag_rotate is not None:
        try:
            rotation = float(tag_rotate)
        except (TypeError, ValueError):
            rotation = None

    if rotation is None:
        for side_data in video_stream.get("side_data_list") or []:
            if side_data.get("side_data_type") == "Display Matrix" and "rotation" in side_data:
                rotation = side_data["rotation"]
                break

    if rotation is not None and round(abs(rotation)) % 180 == 90:
        return height, width
    return width, height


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

    width, height = _rotated_dimensions(video_stream, width, height)

    return MediaInfo(
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        has_audio=has_audio,
        size_bytes=path.stat().st_size,
    )
