"""Build the production bundle in dist/ for https://me.alaahady.com.

Usage: python build.py

The page has no build step of its own: dist/ is the files the site needs, with relative paths, plus
host settings. GitHub Pages deploys it (.github/workflows/deploy.yml); the same folder also works on
Cloudflare Pages (reads _headers) or any static web server.
"""
import shutil
import struct
from pathlib import Path

HERE = Path(__file__).parent
DIST = HERE / "dist"
DOMAIN = "me.alaahady.com"
SITE_FILES = [
    "index.html",
    "idle_web.mp4",
    "alaa-abdulhady.vcf",
    "contact_photo.jpg",
    "og-image.jpg",
]
OPTIONAL_FILES = ["greeting.mp4", "answer1.mp4", "answer2.mp4", "answer3.mp4", "answer4.mp4"]

HEADERS = """/*
  Strict-Transport-Security: max-age=31536000; includeSubDomains
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(self), microphone=()

/*.vcf
  Content-Type: text/vcard; charset=utf-8
  Content-Disposition: inline; filename="alaa-abdulhady.vcf"
"""


def top_atoms(path: Path) -> list[str]:
    """Top-level MP4 boxes in file order, e.g. ['ftyp', 'moov', 'mdat']."""
    names = []
    with path.open("rb") as f:
        while True:
            head = f.read(8)
            if len(head) < 8:
                break
            size, kind = struct.unpack(">I4s", head)
            names.append(kind.decode("latin-1"))
            if size == 1:
                size = struct.unpack(">Q", f.read(8))[0]
                f.seek(size - 16, 1)
            elif size == 0:
                break
            else:
                f.seek(size - 8, 1)
    return names


def check_faststart(path: Path) -> None:
    """Phones only start playing once they have the moov index, so it must come before the media data."""
    atoms = top_atoms(path)
    if "moov" not in atoms or "mdat" not in atoms or atoms.index("moov") > atoms.index("mdat"):
        raise SystemExit(
            f"{path.name} is not faststart (moov after mdat). Fix it with:\n"
            f"  ffmpeg -i {path.name} -c copy -movflags +faststart fixed.mp4  (then replace {path.name})")


def main() -> None:
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    for name in SITE_FILES:
        shutil.copy2(HERE / name, DIST / name)
    for name in OPTIONAL_FILES:
        if (HERE / name).exists():
            shutil.copy2(HERE / name, DIST / name)
    (DIST / "CNAME").write_text(DOMAIN + "\n")
    (DIST / ".nojekyll").write_text("")
    (DIST / "_headers").write_text(HEADERS)

    for video in DIST.glob("*.mp4"):
        check_faststart(video)

    html = (DIST / "index.html").read_text(encoding="utf-8")
    missing = [n for n in SITE_FILES if n != "index.html" and n not in html and n != "og-image.jpg"]
    if missing:
        raise SystemExit(f"index.html does not reference: {missing}")
    total = sum(f.stat().st_size for f in DIST.iterdir())
    print(f"dist/ ready: {len(list(DIST.iterdir()))} files, {total / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
