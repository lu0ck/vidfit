import os
import subprocess

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from vidfit.ffmpeg_path import ffmpeg  # noqa: E402  (after QT_QPA_PLATFORM is set)


def _make_video(
    out_path,
    *,
    duration: float = 2.0,
    width: int = 320,
    height: int = 240,
    fps: float = 30.0,
    audio: bool = True,
) -> None:
    """Encode a small test video with ffmpeg's test-pattern source."""
    video_src = f"testsrc2=duration={duration}:size={width}x{height}:rate={fps}"
    args = [str(ffmpeg()), "-v", "quiet", "-y", "-f", "lavfi", "-i", video_src]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}"]
    args += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    if audio:
        args += ["-c:a", "aac"]
    args += [str(out_path)]
    subprocess.run(args, check=True)


def _make_video_without_duration(out_path) -> None:
    """A raw H.264 elementary stream: ffprobe reports no format.duration."""
    args = [
        str(ffmpeg()),
        "-v",
        "quiet",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=duration=1:size=64x64:rate=5",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-f",
        "h264",
        str(out_path),
    ]
    subprocess.run(args, check=True)


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory):
    path = tmp_path_factory.mktemp("media") / "sample.mp4"
    _make_video(path, duration=2.0, width=320, height=240, fps=30.0, audio=True)
    return path


@pytest.fixture(scope="session")
def silent_video(tmp_path_factory):
    path = tmp_path_factory.mktemp("media") / "silent.mp4"
    _make_video(path, duration=2.0, width=320, height=240, fps=30.0, audio=False)
    return path


@pytest.fixture(scope="session")
def jpeg_image(tmp_path_factory):
    path = tmp_path_factory.mktemp("media") / "photo.jpg"
    args = [
        str(ffmpeg()),
        "-v",
        "quiet",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=64x64",
        "-frames:v",
        "1",
        str(path),
    ]
    subprocess.run(args, check=True)
    return path


@pytest.fixture(scope="session")
def png_image(tmp_path_factory):
    path = tmp_path_factory.mktemp("media") / "photo.png"
    args = [
        str(ffmpeg()),
        "-v",
        "quiet",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=64x64",
        "-frames:v",
        "1",
        str(path),
    ]
    subprocess.run(args, check=True)
    return path


@pytest.fixture(scope="session")
def not_a_video(tmp_path_factory):
    path = tmp_path_factory.mktemp("media") / "not_a_video.txt"
    path.write_text("isto não é um vídeo\n")
    return path


@pytest.fixture(scope="session")
def _webm_video_source(tmp_path_factory):
    """A VP9/WebM source — like the real-world Instagram downloads this
    app targets — to prove output is always .mp4 regardless of input
    extension/container."""
    path = tmp_path_factory.mktemp("media") / "big.webm"
    args = [
        str(ffmpeg()),
        "-v",
        "quiet",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=duration=5:size=640x480:rate=30",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=5",
        "-c:v",
        "libvpx-vp9",
        "-b:v",
        "2M",
        "-c:a",
        "libopus",
        str(path),
    ]
    subprocess.run(args, check=True)
    return path


@pytest.fixture
def webm_video(_webm_video_source, tmp_path):
    dst = tmp_path / "big.webm"
    dst.write_bytes(_webm_video_source.read_bytes())
    return dst


@pytest.fixture(scope="session")
def _big_video_source(tmp_path_factory):
    path = tmp_path_factory.mktemp("media") / "big.mp4"
    args = [
        str(ffmpeg()),
        "-v",
        "quiet",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=duration=5:size=640x480:rate=30",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=5",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(path),
    ]
    subprocess.run(args, check=True)
    return path


@pytest.fixture
def big_video(_big_video_source, tmp_path):
    """A video large enough that compressing it to a small limit is
    meaningful. Copied per-test since tests rename/write next to it."""
    dst = tmp_path / "big.mp4"
    dst.write_bytes(_big_video_source.read_bytes())
    return dst


@pytest.fixture
def make_video():
    """Factory fixture: make_video(tmp_path, duration=0) -> Path.

    duration=0 produces a container-less raw stream (no format.duration),
    which is the "zero duration" case probe() must reject.
    """

    def _factory(base_dir, *, duration: float = 2.0, **kwargs):
        if duration == 0:
            path = base_dir / "zero_duration.h264"
            _make_video_without_duration(path)
            return path
        path = base_dir / "video.mp4"
        _make_video(path, duration=duration, **kwargs)
        return path

    return _factory
