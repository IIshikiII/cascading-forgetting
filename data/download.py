"""Fetch selected archives or verify and unpack local copies, using only Python."""

import argparse
import hashlib
import json
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "manifest.json").read_text())
FILES = MANIFEST["files"]


def check(path, name):
    expected = FILES[name]
    if path.stat().st_size == expected["bytes"]:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == expected["sha256"]:
                return
    raise ValueError(f"{name} does not match the release manifest")


def fetch(name, base, dest):
    path = dest / name
    if not path.exists():
        if not base:
            raise SystemExit(
                "Supply --from-dir for local files or --record for a public Zenodo record."
            )
        with NamedTemporaryFile(dir=dest, delete=False) as tmp:
            partial = Path(tmp.name)
        try:
            size_mb = FILES[name]["bytes"] / 1_000_000
            print(f"Downloading {name} ({size_mb:.1f} MB)", flush=True)
            url = f"{base}/{name}?download=1"
            agent = "CascadingForgetting/1.0 (+https://github.com/IIshikiII/cascading-forgetting)"
            req = Request(url, headers={"User-Agent": agent})
            with urlopen(req, timeout=120) as response, partial.open("wb") as out:
                copyfileobj(response, out, 1024 * 1024)
            check(partial, name)
            partial.replace(path)
        except HTTPError as exc:
            raise SystemExit(
                f"Cannot download {name} (HTTP {exc.code}). "
                "Retry later or use --from-dir with local archives. "
                "For offline exposure estimates, run python experiments/r1/analyze.py."
            ) from None
        except (URLError, TimeoutError, ConnectionError) as exc:
            raise SystemExit(
                f"Download interrupted for {name}. Run the command again."
            ) from exc
        finally:
            partial.unlink(missing_ok=True)
    check(path, name)
    return path


def unpack(path, dest):
    # Only archives matching the pinned digest reach this function.
    with ZipFile(path) as z:
        for member in z.infolist():
            target = dest / member.filename
            if not target.resolve().is_relative_to(dest.resolve()):
                raise ValueError("Path outside destination")
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                with z.open(member) as f, target.open("rb") as g:
                    if (
                        hashlib.file_digest(f, "sha256").digest()
                        != hashlib.file_digest(g, "sha256").digest()
                    ):
                        raise FileExistsError(f"Different content at {target}")
                continue
            # An interrupted extraction must not leave a truncated result in place.
            with NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
                partial = Path(tmp.name)
            try:
                with z.open(member) as f, partial.open("wb") as g:
                    copyfileobj(f, g, 1024 * 1024)
                partial.replace(target)
            finally:
                partial.unlink(missing_ok=True)


def main():
    groups = {
        "core": ["r1-main.zip", "r1-repeat.zip"],
        "cloud": ["cloud.zip"],
        "r1-main-windows": [k for k in FILES if k.startswith("r1-main-windows-")],
        "all": list(FILES),
        **{k.removesuffix(".zip"): [k] for k in FILES},
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", choices=sorted(groups), nargs="+")
    parser.add_argument("--dest", type=Path, default=HERE / "downloads")
    src = parser.add_mutually_exclusive_group()
    src.add_argument("--record", type=int, default=MANIFEST.get("zenodo_record"))
    src.add_argument(
        "--from-dir", type=Path, help="Use local ZIPs without any network requests"
    )
    args = parser.parse_args()
    args.dest.mkdir(parents=True, exist_ok=True)
    base = (
        f"https://zenodo.org/records/{args.record}/files"
        if args.record
        else MANIFEST.get("mirror")
    )
    for name in dict.fromkeys(f for g in args.packages for f in groups[g]):
        if args.from_dir:
            path = args.from_dir / name
            if not path.is_file():
                raise SystemExit(
                    f"Missing {name}. Put the original ZIP in {args.from_dir}."
                )
            check(path, name)
        else:
            path = fetch(name, base, args.dest)
        print(f"Verified {name}", flush=True)
        unpack(path, args.dest)


if __name__ == "__main__":
    main()
