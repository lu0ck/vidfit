"""Per-file orchestration: probe, plan, encode, verify, retry or fail."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Callable

from vidfit.encode import EncodeFailed, encode
from vidfit.plan import BudgetTooSmall, build_plan
from vidfit.probe import NotAVideo, probe

RETRY_FILL = 0.88

# ffmpeg's two-pass libx264 encode uses every CPU core by default, so
# letting several run_job() calls encode at the same time — one per
# concurrent download, say — can pin the whole machine instead of just
# this app. Every call goes through here, so one lock covers every
# caller: encodes queue up and run one at a time, while the rest of
# run_job (probing, planning) still happens in parallel.
_ENCODE_LOCK = threading.Lock()


class JobStatus(StrEnum):
    DONE = "done"
    SKIPPED_ALREADY_SMALL = "skipped_already_small"
    FAILED = "failed"


@dataclass(frozen=True)
class JobResult:
    status: JobStatus
    source: Path
    output: Path | None
    size_bytes: int | None
    message: str


def output_path_for(src: Path, limit_bytes: int) -> Path:
    # Output is always MP4 regardless of the source's container/extension:
    # encode() always muxes MP4 (see encode.py), and many real sources here
    # are .webm (VP9) where reusing the source extension would be wrong.
    suffix = f" ({limit_bytes // 1_000_000}MB)"
    candidate = src.with_name(f"{src.stem}{suffix}.mp4")
    if not candidate.exists():
        return candidate

    n = 2
    while True:
        candidate = src.with_name(f"{src.stem}{suffix} {n}.mp4")
        if not candidate.exists():
            return candidate
        n += 1


def run_job(
    src: Path,
    limit_bytes: int,
    *,
    on_progress: Callable[[float], None] | None = None,
    on_process: Callable[[object], None] | None = None,
) -> JobResult:
    try:
        info = probe(src)
    except NotAVideo as exc:
        return JobResult(JobStatus.FAILED, src, None, None, str(exc))

    if src.stat().st_size <= limit_bytes:
        return JobResult(JobStatus.SKIPPED_ALREADY_SMALL, src, None, None, "já está dentro do limite")

    dst = output_path_for(src, limit_bytes)

    for fill in (0.95, RETRY_FILL):
        try:
            plan = build_plan(info, limit_bytes, fill=fill)
            with _ENCODE_LOCK:
                encode(src, dst, plan, on_progress=on_progress, on_process=on_process)
        except (BudgetTooSmall, EncodeFailed) as exc:
            dst.unlink(missing_ok=True)
            return JobResult(JobStatus.FAILED, src, None, None, str(exc))

        size = dst.stat().st_size
        if size <= limit_bytes:
            return JobResult(JobStatus.DONE, src, dst, size, "comprimido com sucesso")
        dst.unlink(missing_ok=True)

    return JobResult(
        JobStatus.FAILED,
        src,
        None,
        None,
        "mesmo após nova tentativa, a saída ficou acima do limite",
    )
