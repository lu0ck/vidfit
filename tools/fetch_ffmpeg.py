#!/usr/bin/env python3
"""Downloads static ffmpeg/ffprobe binaries into vendor/<platform>/.

Used both for local packaging and in CI (one run per OS). Source: the
BtbN/FFmpeg-Builds GPL static builds on GitHub Releases — pinned to a
dated, immutable "autobuild-YYYY-MM-DD-HH-MM" tag (not the rolling
"latest" tag, whose assets are replaced in place), with each asset's
SHA-256 checked after download. Bumping the pinned build means updating
RELEASE_TAG and ASSETS together, from a fresh release's own asset
digests (available from the GitHub API without downloading the asset
itself, e.g. `gh api repos/FFmpeg-Builds/FFmpeg-Builds/releases/tags/<tag>`).

ffmpeg/ffprobe are distributed here under the GPL; see README.md.
"""

from __future__ import annotations

import hashlib
import io
import lzma
import shutil
import stat
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

RELEASE_TAG = "autobuild-2026-12-19-13-21"
RELEASE_BASE = f"https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/{RELEASE_TAG}/"

# platform key -> (asset filename, sha256 of that exact file)
ASSETS = {
    "linux": (
        "ffmpeg-n9.1-55-g7b14643730-linux64-gpl-9.1.tar.xz",
        "16b95ee193c1a43a0750e39d2794db2552574462d3cf4e20c70ca54225d411f0",
    ),
    "win32": (
        "ffmpeg-n9.1-55-g7b14643730-win64-gpl-9.1.zip",
        "69cc8e5bddcb11e142445927ba02067bf01768126ee9234854793588fda70b73",
    ),
}

VENDOR_DIR = Path(__file__).resolve().parent.parent / "vendor"


class ChecksumMismatch(Exception):
    """Raised when a downloaded asset's SHA-256 doesn't match the pin."""


def _platform_key() -> str:
    if sys.platform.startswith("linux"):
        return "linux"
    if sys.platform == "win32":
        return "win32"
    raise SystemExit(f"Plataforma sem build de ffmpeg configurada: {sys.platform}")


def _verify_sha256(data: bytes, expected_hex: str) -> None:
    actual = hashlib.sha256(data).hexdigest()
    if actual.lower() != expected_hex.lower():
        raise ChecksumMismatch(
            f"SHA-256 não bate: esperado {expected_hex}, obtido {actual}. "
            "O asset pode ter sido alterado, corrompido, ou o pin está desatualizado."
        )


def _download(url: str) -> bytes:
    print(f"baixando {url}")
    with urllib.request.urlopen(url) as resp:  # noqa: S310 - fixed, known host
        return resp.read()


def _extract_linux(data: bytes, out_dir: Path) -> None:
    with lzma.LZMAFile(io.BytesIO(data)) as xz:
        with tarfile.open(fileobj=xz) as tar:
            for member in tar.getmembers():
                name = Path(member.name).name
                if name in ("ffmpeg", "ffprobe"):
                    extracted = tar.extractfile(member)
                    if extracted is None:
                        continue
                    dest = out_dir / name
                    dest.write_bytes(extracted.read())
                    dest.chmod(dest.stat().st_mode | stat.S_IEXEC)


def _extract_win32(data: bytes, out_dir: Path) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            name = Path(info.filename).name
            if name in ("ffmpeg.exe", "ffprobe.exe"):
                with zf.open(info) as src, open(out_dir / name, "wb") as dst:
                    shutil.copyfileobj(src, dst)


def main() -> int:
    platform_key = _platform_key()
    out_dir = VENDOR_DIR / platform_key
    out_dir.mkdir(parents=True, exist_ok=True)

    expected = {"ffmpeg", "ffprobe"} if platform_key == "linux" else {"ffmpeg.exe", "ffprobe.exe"}
    if expected <= {p.name for p in out_dir.iterdir()}:
        print(f"já presente em {out_dir}, nada a baixar")
        return 0

    asset_name, expected_sha256 = ASSETS[platform_key]
    data = _download(RELEASE_BASE + asset_name)
    _verify_sha256(data, expected_sha256)

    if platform_key == "linux":
        _extract_linux(data, out_dir)
    else:
        _extract_win32(data, out_dir)

    found = {p.name for p in out_dir.iterdir()}
    missing = expected - found
    if missing:
        raise SystemExit(f"não encontrei no pacote baixado: {sorted(missing)}")

    print(f"ffmpeg/ffprobe prontos e verificados em {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
