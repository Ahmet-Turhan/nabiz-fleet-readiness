"""N-CMAPSS alt kümelerini uzak zip'ten tek tek indirir ve CRC32 ile doğrular.

Kullanım:
    python scripts/download_ncmapss.py --list
    python scripts/download_ncmapss.py N-CMAPSS_DS02-006.h5
"""
from __future__ import annotations

import argparse
import hashlib
import io
import sys
import tomllib
import urllib.request
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHUNK = 16 << 20  # 16 MB


class HttpRangeFile(io.RawIOBase):
    """Uzak dosyayı HTTP Range istekleriyle okunabilir/aranabilir (seekable) yapar."""

    def __init__(self, url: str):
        self.url, self.pos = url, 0
        with urllib.request.urlopen(self._req(0, 0)) as r:
            self.size = int(r.headers["Content-Range"].split("/")[1])

    def _req(self, start: int, end: int) -> urllib.request.Request:
        return urllib.request.Request(self.url, headers={"Range": f"bytes={start}-{end}"})

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = 0) -> int:
        self.pos = {0: offset, 1: self.pos + offset, 2: self.size + offset}[whence]
        return self.pos

    def readinto(self, buf) -> int:
        if self.pos >= self.size or len(buf) == 0:
            return 0
        end = min(self.pos + len(buf), self.size) - 1
        with urllib.request.urlopen(self._req(self.pos, end)) as r:
            data = r.read()
        buf[: len(data)] = data
        self.pos += len(data)
        return len(data)


def open_archive(url: str) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BufferedReader(HttpRangeFile(url), buffer_size=CHUNK))


def download(cfg: dict, name: str) -> None:
    expected = cfg["crc32"].get(name)
    if expected is None:
        sys.exit(f"Bilinmeyen dosya: {name}")
    out_dir = ROOT / cfg["raw_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    out, tmp = out_dir / name, out_dir / (name + ".part")

    archive = open_archive(cfg["url"])
    info = archive.getinfo(cfg["archive_prefix"] + name)
    sha, crc, done = hashlib.sha256(), 0, 0
    with archive.open(info) as src, open(tmp, "wb") as dst:
        while chunk := src.read(CHUNK):
            dst.write(chunk)
            sha.update(chunk)
            crc = zlib.crc32(chunk, crc)
            done += len(chunk)
            print(f"\r{name}: {done / info.file_size:6.1%}", end="", flush=True)
    print()

    # Doğrulama başarısızsa dosya .part olarak kalır, kullanılmaz
    if f"{crc:08x}" != expected:
        sys.exit(f"CRC32 uyuşmadı: {crc:08x} != {expected}")
    tmp.replace(out)
    (out_dir / (name + ".sha256")).write_text(f"{sha.hexdigest()}  {name}\n")
    print(f"OK  crc32={crc:08x}  sha256={sha.hexdigest()}")


def main() -> None:
    cfg = tomllib.loads((ROOT / "config" / "data.toml").read_text(encoding="utf-8"))["ncmapss"]
    p = argparse.ArgumentParser()
    p.add_argument("name", nargs="?")
    p.add_argument("--list", action="store_true")
    args = p.parse_args()
    if args.list:
        for i in open_archive(cfg["url"]).infolist():
            print(f"{i.filename}\t{i.file_size / 1e9:.3f} GB\tcrc32={i.CRC:08x}")
    elif args.name:
        download(cfg, args.name)
    else:
        p.print_help()


if __name__ == "__main__":
    main()
