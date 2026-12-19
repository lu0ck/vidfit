"""Tests for tools/fetch_ffmpeg.py's checksum verification.

It's a standalone script (not part of the vidfit package, since it only
runs at packaging/CI time), so it's loaded here by path.
"""

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "fetch_ffmpeg.py"
_spec = importlib.util.spec_from_file_location("fetch_ffmpeg", _SCRIPT)
fetch_ffmpeg = importlib.util.module_from_spec(_spec)
sys.modules["fetch_ffmpeg"] = fetch_ffmpeg
_spec.loader.exec_module(fetch_ffmpeg)


def test_verify_sha256_accepts_matching_data():
    data = b"some ffmpeg build bytes"
    digest = hashlib.sha256(data).hexdigest()
    fetch_ffmpeg._verify_sha256(data, digest)  # must not raise


def test_verify_sha256_rejects_tampered_data():
    data = b"some ffmpeg build bytes"
    wrong_digest = hashlib.sha256(b"different bytes").hexdigest()
    with pytest.raises(fetch_ffmpeg.ChecksumMismatch):
        fetch_ffmpeg._verify_sha256(data, wrong_digest)


def test_verify_sha256_is_case_insensitive():
    data = b"some ffmpeg build bytes"
    digest = hashlib.sha256(data).hexdigest().upper()
    fetch_ffmpeg._verify_sha256(data, digest)  # must not raise


def test_assets_are_pinned_to_an_immutable_dated_tag_not_a_rolling_one():
    # "latest" on BtbN/FFmpeg-Builds is a rolling tag whose assets get
    # replaced in place; a dated "autobuild-YYYY-MM-DD-HH-MM" tag's
    # assets, once published, don't change under the same name.
    assert "latest" not in fetch_ffmpeg.RELEASE_TAG
    assert fetch_ffmpeg.RELEASE_TAG.startswith("autobuild-")


def test_every_asset_has_a_pinned_sha256():
    for platform_key, (_name, digest) in fetch_ffmpeg.ASSETS.items():
        assert len(digest) == 64
        int(digest, 16)  # must be valid hex
