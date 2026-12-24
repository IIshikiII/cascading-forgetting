"""Fetch selected archives or verify and unpack local copies, using only Python."""

import argparse
import hashlib
import json
import warnings
from getpass import GetPassWarning, getpass
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import (
    HTTPCookieProcessor,
    HTTPRedirectHandler,
    Request,
    build_opener,
    urlopen,
)
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "manifest.json").read_text())
FILES = MANIFEST["files"]
AGENT = "CascadingForgetting/1.0 (+https://github.com/IIshikiII/cascading-forgetting)"


class ZenodoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc != "zenodo.org":
            raise SystemExit("Unexpected redirect from Zenodo.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def preview_session(record):
    """Exchange the reader's preview link for a session held only in memory."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            link = getpass("Zenodo preview link (hidden): ")
        except (GetPassWarning, EOFError):
            raise SystemExit(
                "Open an interactive terminal to enter the preview link privately."
            ) from None
    try:
        url = urlsplit(link.strip())
    except ValueError:
        raise SystemExit("Invalid Zenodo preview link.") from None
    tokens = parse_qs(url.query).get("token", [])
    path = f"/records/{record}"
    if (
        url.scheme != "https"
        or url.netloc != "zenodo.org"
        or url.path.rstrip("/") != path
        or len(tokens) != 1
    ):
        raise SystemExit(f"Expected a Zenodo preview link for record {record}.")
    opener = build_opener(ZenodoRedirect(), HTTPCookieProcessor())
    opener.addheaders = [("User-Agent", AGENT)]
    query = urlencode({"preview": 1, "token": tokens[0]})
    try:
        with opener.open(f"https://zenodo.org{path}?{query}", timeout=90) as page:
            if b"SHA256SUMS" not in page.read():
                raise SystemExit("Zenodo did not grant preview access. Check the link.")
    except (URLError, TimeoutError, ConnectionError):
        raise SystemExit(
            "Could not open the Zenodo preview. Check the link and retry."
        ) from None
    return opener


def check(path, name):
    expected = FILES[name]
    if path.stat().st_size == expected["bytes"]:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == expected["sha256"]:
                return
    raise ValueError(f"{name} does not match the release manifest")


def fetch(name, base, dest, session=None):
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
            if session:
                url += "&preview=1"
            open_url = session.open if session else urlopen
            req = Request(url, headers={"User-Agent": AGENT})
            with open_url(req, timeout=120) as response, partial.open("wb") as out:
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
    src.add_argument(
        "--preview",
        action="store_true",
        help="Prompt for a private Zenodo preview link",
    )
    args = parser.parse_args()
    args.dest.mkdir(parents=True, exist_ok=True)
    base = (
        f"https://zenodo.org/records/{args.record}/files"
        if args.record
        else MANIFEST.get("mirror")
    )
    names = list(dict.fromkeys(f for g in args.packages for f in groups[g]))
    session = None
    if args.preview and any(not (args.dest / name).exists() for name in names):
        session = preview_session(args.record)
    for name in names:
        if args.from_dir:
            path = args.from_dir / name
            if not path.is_file():
                raise SystemExit(
                    f"Missing {name}. Put the original ZIP in {args.from_dir}."
                )
            check(path, name)
        else:
            path = fetch(name, base, args.dest, session)
        print(f"Verified {name}", flush=True)
        unpack(path, args.dest)


if __name__ == "__main__":
    main()
