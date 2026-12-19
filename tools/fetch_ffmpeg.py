#!/usr/bin/env python3
"""Downloads static ffmpeg/ffprobe binaries into vendor/<platform>/.

Used both for local packaging and in CI (one run per OS). Source: the
BtbN/FFmpeg-Builds GPL static builds on GitHub Releases — pinned to the
n9.1 release line (not the rolling "master-latest" tag) so repeated runs
fetch the same build.

ffmpeg/ffprobe are distributed here under the GPL; see README.md.
"""

from __future__ import annotations

import io
import lzma
import shutil
import stat
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

RELEASE_BASE = "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/latest/"

ASSETS = {
    "linux": "ffmpeg-n9.1-latest-linux64-gpl-9.1.tar.xz",
    "win32": "ffmpeg-n9.1-latest-win64-gpl-9.1.zip",
}

VENDOR_DIR = Path(__file__).resolve().parent.parent / "vendor"


def _platform_key() -> str:
    if sys.platform.startswith("linux"):
        return "linux"
    if sys.platform == "win32":
        return "win32"
    raise SystemExit(f"Plataforma sem build de ffmpeg configurada: {sys.platform}")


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

    data = _download(RELEASE_BASE + ASSETS[platform_key])
    if platform_key == "linux":
        _extract_linux(data, out_dir)
    else:
        _extract_win32(data, out_dir)

    found = {p.name for p in out_dir.iterdir()}
    missing = expected - found
    if missing:
        raise SystemExit(f"não encontrei no pacote baixado: {sorted(missing)}")

    print(f"ffmpeg/ffprobe prontos em {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
