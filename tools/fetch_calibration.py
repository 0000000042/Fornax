"""Download the two original calibration archives to a user-selected directory."""
import argparse
import hashlib
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ARCHIVES = {
    "coco128": (
        "https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip",
        "61e5e3028863d8ffc3b81d6a514603954889f0edd5e4b44c4ce60b2da99aeb8e",
    ),
    "PennFudanPed": (
        "https://www.cis.upenn.edu/~jshi/ped_html/PennFudanPed.zip",
        "9095a9613c95586f1c7f2a327d454833d16e0f5e17e5f83d35027ffd315b48e2",
    ),
}


def fetch(directory, name, url, checksum):
    dest = directory / name
    if dest.exists():
        print(f"Using existing {dest}")
        return
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        archive = Path(tmp) / "download.zip"
        with urllib.request.urlopen(url, timeout=90) as response, archive.open("wb") as stream:
            shutil.copyfileobj(response, stream)
        with archive.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != checksum:
                raise ValueError(f"{name} download checksum mismatch")
        with zipfile.ZipFile(archive) as source:
            source.extractall(tmp)
        (Path(tmp) / name).rename(dest)
        print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    for name, (url, checksum) in ARCHIVES.items():
        fetch(args.directory, name, url, checksum)
