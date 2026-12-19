"""Two-pass H.264/AAC encoder, driven by an EncodePlan."""

from __future__ import annotations

import os
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Callable

from vidfit.ffmpeg_path import STARTUP_FLAGS, ffmpeg
from vidfit.plan import EncodePlan
from vidfit.probe import NotAVideo, probe

_STDERR_TAIL_CHARS = 4000


class EncodeFailed(Exception):
    """Raised when an ffmpeg pass exits non-zero."""

    def __init__(self, returncode: int, stderr_tail: str) -> None:
        super().__init__(f"ffmpeg falhou (código {returncode}): {stderr_tail}")
        self.returncode = returncode
        self.stderr_tail = stderr_tail


def _base_args(src: Path, plan: EncodePlan, passlogfile: Path, pass_num: int) -> list[str]:
    args = [str(ffmpeg()), "-y", "-v", "error", "-i", str(src), "-map", "0:v:0"]
    if plan.audio_kbps > 0:
        args += ["-map", "0:a:0"]
    args += [
        "-vf",
        f"scale={plan.width}:{plan.height}:flags=lanczos,fps={plan.fps}",
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-b:v",
        f"{plan.video_kbps}k",
        "-maxrate",
        f"{plan.video_kbps}k",
        "-bufsize",
        f"{plan.video_kbps * 2}k",
        "-pix_fmt",
        "yuv420p",
        "-pass",
        str(pass_num),
        "-passlogfile",
        str(passlogfile),
    ]
    return args


def _drain_stderr(stream, sink: list[str]) -> None:
    """Reads stderr to completion in its own thread.

    ffmpeg's -progress output goes to stdout; its errors go to stderr. If
    we only read stderr after stdout hits EOF, a pass that writes more
    than the OS pipe buffer (~64KB) to stderr blocks writing it while we
    block reading stdout — a deadlock. Draining it concurrently avoids
    that regardless of which stream fills up first.
    """
    sink.append(stream.read())


def _run_pass(args: list[str], duration: float, progress_range: tuple[float, float],
              on_progress: Callable[[float], None] | None,
              on_process: Callable[[subprocess.Popen], None] | None = None) -> None:
    args = args + ["-progress", "pipe:1", "-nostats"]
    process = subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,  # never read the inherited terminal/stdin
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=STARTUP_FLAGS,
    )
    if on_process is not None:
        on_process(process)
    low, high = progress_range

    stderr_sink: list[str] = []
    stderr_thread = threading.Thread(
        target=_drain_stderr, args=(process.stderr, stderr_sink), daemon=True
    )
    stderr_thread.start()

    assert process.stdout is not None
    for line in process.stdout:
        if on_progress is None:
            continue
        line = line.strip()
        if line.startswith("out_time_ms="):
            try:
                out_time_ms = int(line.split("=", 1)[1])
            except ValueError:
                continue
            fraction = (out_time_ms / 1_000_000) / duration if duration > 0 else 0.0
            fraction = min(max(fraction, 0.0), 1.0)
            on_progress(low + fraction * (high - low))

    returncode = process.wait()
    stderr_thread.join()
    stderr = stderr_sink[0] if stderr_sink else ""
    if returncode != 0:
        raise EncodeFailed(returncode, stderr[-_STDERR_TAIL_CHARS:])


def encode(
    src: Path,
    dst: Path,
    plan: EncodePlan,
    *,
    on_progress: Callable[[float], None] | None = None,
    on_process: Callable[[subprocess.Popen], None] | None = None,
) -> None:
    # encode()'s only documented failure is EncodeFailed: a source probe()
    # can't make sense of is, from this function's point of view, a failed
    # encode, same as ffmpeg itself rejecting it.
    try:
        duration = probe(src).duration
    except NotAVideo as exc:
        raise EncodeFailed(-1, str(exc)) from exc

    with tempfile.TemporaryDirectory() as tmp:
        passlogfile = Path(tmp) / "pass"

        pass1 = _base_args(src, plan, passlogfile, 1) + ["-an", "-f", "null", os.devnull]
        _run_pass(pass1, duration, (0.0, 0.5), on_progress, on_process)

        pass2 = _base_args(src, plan, passlogfile, 2)
        if plan.audio_kbps > 0:
            pass2 += ["-c:a", "aac", "-b:a", f"{plan.audio_kbps}k"]
        # -f mp4 regardless of dst's extension: run_job always names the
        # destination .mp4, but a caller-supplied dst with another suffix
        # (or no suffix) must still come out as MP4, not whatever ffmpeg
        # would guess from the filename.
        pass2 += ["-f", "mp4", "-movflags", "+faststart", str(dst)]
        _run_pass(pass2, duration, (0.5, 1.0), on_progress, on_process)

    if on_progress is not None:
        on_progress(1.0)
