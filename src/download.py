"""Download the pinned public source without overwriting existing raw files."""
import argparse
import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verified_archive(raw_dir=ROOT / "data/raw", manifest_path=ROOT / "data/manifest.json", *, download=False):
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    raw_dir = Path(raw_dir)
    path = raw_dir / manifest["filename"]
    if not path.exists():
        if not download:
            raise FileNotFoundError(f"Missing {path}; run python -m src.download")
        raw_dir.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(manifest["url"], headers={"User-Agent": "polymer-weathering-research/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = response.read()
        if hashlib.sha256(payload).hexdigest() != manifest["sha256"]:
            raise ValueError("Downloaded archive checksum mismatch; no raw file written")
        with path.open("xb") as handle:
            handle.write(payload)
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["sha256"]:
        raise ValueError(f"Raw archive checksum mismatch: {path}; refusing to overwrite")
    return path, manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    args = parser.parse_args()
    path, manifest = verified_archive(args.raw_dir, download=True)
    print(f"Verified {path.name}: {manifest['sha256']}")
