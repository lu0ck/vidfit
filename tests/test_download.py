import http.server
import subprocess
import threading
from functools import partial
from pathlib import Path

import pytest

from tests.conftest import _make_video
from vidfit.download import DownloadFailed, download, is_valid_url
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
        temp_dir = Path(self.opts["outtmpl"]).parent
        output = temp_dir / "video [id123].mp4"
        output.write_bytes(b"data")
        for hook in self.opts.get("progress_hooks", []):
            hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})
            hook({"status": "downloading", "downloaded_bytes": 100, "total_bytes": 100})
        for post_hook in self.opts.get("post_hooks", []):
            post_hook(str(output))
        return 0


@pytest.fixture(autouse=True)
def fake_youtube_dl(monkeypatch):
    monkeypatch.setattr("vidfit.download.yt_dlp.YoutubeDL", _FakeYoutubeDL)
    yield _FakeYoutubeDL


def test_download_returns_the_produced_file_path(tmp_path):
    result = download("https://example.com/x", tmp_path, use_cookies=False)
    assert result == tmp_path / "video [id123].mp4"


def test_download_reports_progress(tmp_path):
    progress_values = []
    download(
        "https://example.com/x",
        tmp_path,
        use_cookies=False,
        on_progress=progress_values.append,
    )
    assert progress_values[-1] == 1.0


def test_download_retries_with_cookies_only_after_a_cookieless_attempt_fails(monkeypatch, tmp_path):
    # Logging in via cookies switches yt-dlp to clients (e.g. the YouTube
    # "web" client) that need a JS challenge solver this app doesn't bundle,
    # and that fails outright for videos that never needed a login at all.
    # So cookies are worth trying only once the cookie-less attempt failed.
    calls = []

    class _FailsWithoutCookies(_FakeYoutubeDL):
        def download(self, urls):
            calls.append(dict(self.opts))
            if "cookiesfrombrowser" not in self.opts:
                raise RuntimeError("Requested format is not available")
            return super().download(urls)

    monkeypatch.setattr("vidfit.download.yt_dlp.YoutubeDL", _FailsWithoutCookies)
    result = download("https://example.com/x", tmp_path, use_cookies=True)
    assert result == tmp_path / "video [id123].mp4"
    assert len(calls) == 2
    assert "cookiesfrombrowser" not in calls[0]
    assert calls[1]["cookiesfrombrowser"] == ("firefox",)


def test_download_succeeds_without_cookies_never_needing_a_second_attempt(tmp_path):
    download("https://example.com/x", tmp_path, use_cookies=True)
    assert "cookiesfrombrowser" not in _FakeYoutubeDL.captured_opts


def test_download_raises_when_both_the_cookieless_and_cookie_attempts_fail(monkeypatch, tmp_path):
    class _AlwaysFails(_FakeYoutubeDL):
        def download(self, urls):
            raise RuntimeError("nope")

    monkeypatch.setattr("vidfit.download.yt_dlp.YoutubeDL", _AlwaysFails)
    with pytest.raises(DownloadFailed):
        download("https://example.com/x", tmp_path, use_cookies=True)
    assert list(tmp_path.iterdir()) == []


def test_download_cancelled_during_the_cookieless_attempt_does_not_retry_with_cookies(monkeypatch, tmp_path):
    attempts = {"n": 0}

    class _CountingYoutubeDL(_FakeYoutubeDL):
        def download(self, urls):
            attempts["n"] += 1
            for hook in self.opts.get("progress_hooks", []):
                hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})
            return 0

    monkeypatch.setattr("vidfit.download.yt_dlp.YoutubeDL", _CountingYoutubeDL)

    with pytest.raises(DownloadFailed):
        download("https://example.com/x", tmp_path, use_cookies=True, cancel_check=lambda: True)
    assert attempts["n"] == 1


def test_download_omits_cookies_option_when_not_requested(tmp_path):
    download("https://example.com/x", tmp_path, use_cookies=False)
    assert "cookiesfrombrowser" not in _FakeYoutubeDL.captured_opts


def test_download_points_yt_dlp_at_the_bundled_ffmpeg(tmp_path):
    download("https://example.com/x", tmp_path, use_cookies=False)
    assert _FakeYoutubeDL.captured_opts["ffmpeg_location"] == str(ffmpeg())


def test_download_disables_playlist_expansion(tmp_path):
    download("https://example.com/x", tmp_path, use_cookies=False)
    assert _FakeYoutubeDL.captured_opts["noplaylist"] is True


def test_download_requests_mp4_remux_for_non_merged_downloads(tmp_path):
    download("https://example.com/x", tmp_path, use_cookies=False)
    postprocessors = _FakeYoutubeDL.captured_opts["postprocessors"]
    assert any(
        pp["key"] == "FFmpegVideoRemuxer" and pp["preferedformat"] == "mp4" for pp in postprocessors
    )


def test_download_outtmpl_includes_the_video_id_to_avoid_title_collisions(tmp_path):
    download("https://example.com/x", tmp_path, use_cookies=False)
    assert "%(id)s" in _FakeYoutubeDL.captured_opts["outtmpl"]


def test_download_wraps_any_yt_dlp_error_as_download_failed(monkeypatch, tmp_path):
    class _RaisingYoutubeDL(_FakeYoutubeDL):
        def download(self, urls):
            raise RuntimeError("unsupported url")

    monkeypatch.setattr("vidfit.download.yt_dlp.YoutubeDL", _RaisingYoutubeDL)
    with pytest.raises(DownloadFailed):
        download("https://example.com/x", tmp_path, use_cookies=False)
    assert list(tmp_path.iterdir()) == []


def test_download_failure_does_not_touch_unrelated_files_in_dest_dir(monkeypatch, tmp_path):
    # Firefox (or any other program) may keep its own in-progress
    # downloads as "*.part" files in the same default Downloads folder —
    # a failed VidFit download must never sweep those up.
    unrelated = tmp_path / "firefox_inprogress.iso.part"
    unrelated.write_bytes(b"not ours")

    class _RaisingYoutubeDL(_FakeYoutubeDL):
        def download(self, urls):
            raise RuntimeError("boom")

    monkeypatch.setattr("vidfit.download.yt_dlp.YoutubeDL", _RaisingYoutubeDL)
    with pytest.raises(DownloadFailed):
        download("https://example.com/x", tmp_path, use_cookies=False)
    assert unrelated.exists()


def test_download_cancelled_mid_transfer_raises_and_leaves_no_files_behind(monkeypatch, tmp_path):
    class _TwoStreamYoutubeDL(_FakeYoutubeDL):
        def download(self, urls):
            temp_dir = Path(self.opts["outtmpl"]).parent
            # an intermediate, single-stream file — the kind yt-dlp
            # writes before merging separate video/audio downloads
            (temp_dir / "video.f0.mp4").write_bytes(b"video-stream-only")
            for hook in self.opts.get("progress_hooks", []):
                hook({"status": "downloading", "downloaded_bytes": 100, "total_bytes": 100})
                hook({"status": "downloading", "downloaded_bytes": 10, "total_bytes": 100})
            return 0

    monkeypatch.setattr("vidfit.download.yt_dlp.YoutubeDL", _TwoStreamYoutubeDL)
    calls = {"n": 0}

    def cancel_check():
        calls["n"] += 1
        return calls["n"] > 1  # let the first hook call through, cancel on the second

    with pytest.raises(DownloadFailed):
        download("https://example.com/x", tmp_path, use_cookies=False, cancel_check=cancel_check)
    assert list(tmp_path.iterdir()) == []


def test_download_cancelled_right_after_the_merge_discards_the_result(tmp_path):
    # No progress hook fires during the final ffmpeg merge/remux, so a
    # cancellation landing there is only observable once yt-dlp's call
    # returns — covered by the extra check after ydl.download([url]).
    calls = {"n": 0}

    def cancel_check():
        calls["n"] += 1
        return calls["n"] > 2  # false during the two progress-hook calls, true right after

    with pytest.raises(DownloadFailed):
        download("https://example.com/x", tmp_path, use_cookies=False, cancel_check=cancel_check)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("url", ["https://example.com/x", "http://example.com"])
def test_is_valid_url_accepts_http_and_https(url):
    assert is_valid_url(url) is True


@pytest.mark.parametrize("url", ["", "   ", "not a url", "ftp://example.com/x", "example.com"])
def test_is_valid_url_rejects_everything_else(url):
    assert is_valid_url(url) is False


# --- real yt-dlp against a local HTTP server: no fake in the way, so
# these catch what a fake can't — in particular, that the *merged*
# output's real final path (not an intermediate stream's) is what
# download() returns, and that downloading the same video twice in a
# row doesn't trip yt-dlp's "already downloaded" shortcut.


@pytest.fixture
def http_server(tmp_path_factory):
    served_dir = tmp_path_factory.mktemp("http_root")
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(served_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        yield f"http://127.0.0.1:{port}", served_dir
    finally:
        server.shutdown()
        thread.join()


@pytest.fixture
def dash_manifest_url(http_server):
    base_url, served_dir = http_server
    sample = served_dir / "_sample.mp4"
    _make_video(sample, duration=1.0, width=160, height=120, fps=10)
    subprocess.run(
        [
            str(ffmpeg()),
            "-v",
            "error",
            "-y",
            "-i",
            str(sample),
            "-map",
            "0:v",
            "-map",
            "0:a",
            "-c",
            "copy",
            "-f",
            "dash",
            "-seg_duration",
            "10",
            "-use_timeline",
            "1",
            "-use_template",
            "1",
            "-adaptation_sets",
            "id=0,streams=v id=1,streams=a",
            # ffmpeg's own default init/media segment name templates
            # aren't guaranteed stable across versions (observed to
            # differ between an older distro ffmpeg and a newer one),
            # which would otherwise make the manifest reference files
            # ffmpeg didn't actually write under that name. Pinning both
            # keeps the manifest and the files it names in sync no
            # matter which ffmpeg build generated them.
            "-init_seg_name",
            "init-stream$RepresentationID$.m4s",
            "-media_seg_name",
            "chunk-stream$RepresentationID$-$Number%05d$.m4s",
            str(served_dir / "manifest.mpd"),
        ],
        check=True,
    )
    sample.unlink()
    produced = sorted(p.name for p in served_dir.iterdir())
    assert "init-stream0.m4s" in produced, (
        f"ffmpeg's dash muxer didn't produce the pinned segment names; it wrote: {produced}"
    )
    return f"{base_url}/manifest.mpd"


def test_real_yt_dlp_merges_separate_video_and_audio_into_one_playable_file(
    monkeypatch, dash_manifest_url, tmp_path
):
    monkeypatch.undo()  # use the real yt_dlp.YoutubeDL, not the fake
    result = download(dash_manifest_url, tmp_path, use_cookies=False)
    assert result.is_file()
    assert result.stat().st_size > 0
    assert result.suffix == ".mp4"
    # only the merged file remains — no leftover "manifest.f0.mp4" etc.
    assert [p.name for p in tmp_path.iterdir()] == [result.name]


def test_real_yt_dlp_can_download_the_same_video_twice_in_a_row(monkeypatch, dash_manifest_url, tmp_path):
    monkeypatch.undo()  # use the real yt_dlp.YoutubeDL, not the fake
    first = download(dash_manifest_url, tmp_path, use_cookies=False)
    first.rename(tmp_path / "already-moved-aside.mp4")  # make room, keep the dest_dir non-empty
    second = download(dash_manifest_url, tmp_path, use_cookies=False)
    assert second.is_file()
    assert second.stat().st_size > 0
