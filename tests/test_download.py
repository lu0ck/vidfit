from pathlib import Path

import pytest

from vidfit.download import DownloadFailed, download
from vidfit.ffmpeg_path import ffmpeg


class _FakeYoutubeDL:
    captured_opts = None

    def __init__(self, opts):
        _FakeYoutubeDL.captured_opts = opts
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def download(self, urls):
        dest_dir = Path(self.opts["outtmpl"]).parent
        output = dest_dir / "video.mp4"
        output.write_bytes(b"data")
        for hook in self.opts.get("progress_hooks", []):
            hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})
            hook({"status": "downloading", "downloaded_bytes": 100, "total_bytes": 100})
            hook({"status": "finished", "filename": str(output)})
        return 0


@pytest.fixture(autouse=True)
def fake_youtube_dl(monkeypatch):
    monkeypatch.setattr("vidfit.download.yt_dlp.YoutubeDL", _FakeYoutubeDL)
    yield _FakeYoutubeDL


def test_download_returns_the_produced_file_path(tmp_path):
    result = download("https://example.com/x", tmp_path, use_cookies=False)
    assert result == tmp_path / "video.mp4"


def test_download_reports_progress(tmp_path):
    progress_values = []
    download(
        "https://example.com/x",
        tmp_path,
        use_cookies=False,
        on_progress=progress_values.append,
    )
    assert progress_values[-1] == 1.0


def test_download_passes_firefox_cookies_option_when_requested(tmp_path):
    download("https://example.com/x", tmp_path, use_cookies=True)
    assert _FakeYoutubeDL.captured_opts["cookiesfrombrowser"] == ("firefox",)


def test_download_omits_cookies_option_when_not_requested(tmp_path):
    download("https://example.com/x", tmp_path, use_cookies=False)
    assert "cookiesfrombrowser" not in _FakeYoutubeDL.captured_opts


def test_download_points_yt_dlp_at_the_bundled_ffmpeg(tmp_path):
    download("https://example.com/x", tmp_path, use_cookies=False)
    assert _FakeYoutubeDL.captured_opts["ffmpeg_location"] == str(ffmpeg())


def test_download_wraps_any_yt_dlp_error_as_download_failed(monkeypatch, tmp_path):
    class _RaisingYoutubeDL(_FakeYoutubeDL):
        def download(self, urls):
            raise RuntimeError("unsupported url")

    monkeypatch.setattr("vidfit.download.yt_dlp.YoutubeDL", _RaisingYoutubeDL)
    with pytest.raises(DownloadFailed):
        download("https://example.com/x", tmp_path, use_cookies=False)


def test_download_cancelled_mid_transfer_raises_and_leaves_no_partial_file(monkeypatch, tmp_path):
    class _CancelledMidwayYoutubeDL(_FakeYoutubeDL):
        def download(self, urls):
            dest_dir = Path(self.opts["outtmpl"]).parent
            (dest_dir / "video.mp4.part").write_bytes(b"partial")
            for hook in self.opts.get("progress_hooks", []):
                hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})
            return 0

    monkeypatch.setattr("vidfit.download.yt_dlp.YoutubeDL", _CancelledMidwayYoutubeDL)
    with pytest.raises(DownloadFailed):
        download(
            "https://example.com/x",
            tmp_path,
            use_cookies=False,
            cancel_check=lambda: True,
        )
    assert list(tmp_path.glob("*.part")) == []
