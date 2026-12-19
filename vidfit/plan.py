"""Turns a video's metadata and a size limit into an encoding plan.

Pure, no I/O: the whole sizing policy lives here so it can be tested
without running ffmpeg.
"""

from __future__ import annotations

from dataclasses import dataclass

from vidfit.probe import MediaInfo

AUDIO_KBPS = 96

# Short-side (min of width/height) ladder: the video bitrate needed to make
# that resolution worth using instead of a smaller one.
MIN_KBPS: dict[int, int] = {1440: 3000, 1080: 1500, 720: 700, 540: 350, 360: 150, 270: 0}


class BudgetTooSmall(Exception):
    """Raised when `limit_bytes` can't even cover the audio track."""

    def __init__(self, limit_bytes: int, duration: float) -> None:
        super().__init__(
            f"Limite de {limit_bytes} bytes é pequeno demais para "
            f"{duration:.1f}s de vídeo."
        )
        self.limit_bytes = limit_bytes
        self.duration = duration


@dataclass(frozen=True)
class EncodePlan:
    width: int
    height: int
    fps: float
    video_kbps: int
    audio_kbps: int


def _threshold(short_side: int) -> int:
    """The MIN_KBPS threshold a short side must clear.

    For a rung in the ladder, that's its own entry. For a source size that
    falls between rungs, it's the threshold of the nearest rung at or
    above it (the smallest rung >= short_side).
    """
    if short_side in MIN_KBPS:
        return MIN_KBPS[short_side]
    above = [rung for rung in MIN_KBPS if rung >= short_side]
    return MIN_KBPS[min(above)] if above else 0


def choose_short_side(source_short_side: int, video_kbps: int) -> int:
    rungs = [rung for rung in MIN_KBPS if rung <= source_short_side]
    candidates = rungs if source_short_side in MIN_KBPS else [source_short_side] + rungs
    candidates = sorted(set(candidates), reverse=True)

    for side in candidates:
        if video_kbps >= _threshold(side):
            return side
    return candidates[-1]


def _round_down_to_even(value: float) -> int:
    return max(2, int(value) // 2 * 2)


def build_plan(
    info: MediaInfo,
    limit_bytes: int,
    *,
    fill: float = 0.95,
    max_fps: float = 30.0,
) -> EncodePlan:
    audio_kbps = AUDIO_KBPS if info.has_audio else 0
    video_kbps = int(limit_bytes * fill * 8 / info.duration / 1000) - audio_kbps
    if video_kbps <= 0:
        raise BudgetTooSmall(limit_bytes, info.duration)

    fps = min(info.fps, max_fps)

    if info.width <= info.height:
        short_side, long_side = info.width, info.height
        new_short = choose_short_side(short_side, video_kbps)
        width = new_short
        height = new_short * long_side / short_side
    else:
        short_side, long_side = info.height, info.width
        new_short = choose_short_side(short_side, video_kbps)
        height = new_short
        width = new_short * long_side / short_side

    return EncodePlan(
        width=_round_down_to_even(width),
        height=_round_down_to_even(height),
        fps=fps,
        video_kbps=video_kbps,
        audio_kbps=audio_kbps,
    )
