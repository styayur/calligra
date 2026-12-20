"""List and download individual pinned CODH volumes from the matching Calligra release."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
TAG = "v0.12.0-rc.1"
BASE = "https://github.com/styayur/calligra/releases/download/" + TAG + "/"


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def fetch(item, directory):
    name, checksum, size = item["file"], item["sha256"], item["bytes"]
    if not (re.fullmatch(r"CODH-(?:[0-9]{9}-)+[0-9]{2}\.zip", name)
            and re.fullmatch(r"[0-9a-f]{64}", checksum) and 0 < size < 128 * 1024**2):
        raise ValueError("Invalid volume receipt")
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / name
    if destination.is_symlink():
        raise ValueError("Unexpected destination link")
    if destination.exists():
        if destination.stat().st_size == size and digest(destination) == checksum:
            return "already verified"
        raise FileExistsError(f"Refusing to overwrite {destination}")
    partial = directory / f"{name}.{checksum}.part"
    if partial.is_symlink() or (partial.exists() and
            (not partial.is_file() or partial.stat().st_nlink != 1 or partial.stat().st_size > size)):
        raise ValueError("Unsafe partial download")
    if not partial.exists() or partial.stat().st_size < size:
        subprocess.run(["curl", "--disable", "--fail", "--location", "--proto", "=https",
                        "--proto-redir", "=https", "--continue-at", "-", "--retry", "3",
                        "--max-filesize", str(size), "--output", str(partial), BASE + name], check=True)
    if partial.stat().st_size != size:
        raise OSError("Incomplete download. Rerun the command to resume.")
    if digest(partial) != checksum:
        raise ValueError(f"Checksum mismatch. Set aside {partial} before retrying.")
    partial.rename(destination)
    return "downloaded and verified"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("volumes", type=int, nargs="*", help="Volume numbers from the listing")
    parser.add_argument("--directory", type=Path, default=ROOT / "work/volumes")
    args = parser.parse_args()
    entries = json.loads((ROOT / "release" / f"CODH-{TAG}.json").read_bytes())["volumes"]
    selected = set(args.volumes)
    if any(v < 1 or v > len(entries) for v in selected):
        parser.error("Unknown volume number")
    for number, item in enumerate(entries, 1):
        if selected and number not in selected:
            continue
        print(number, item["file"], item["count"], "crops", item["bytes"], "bytes",
              fetch(item, args.directory) if selected else item["sha256"], flush=True)


if __name__ == "__main__":
    main()
