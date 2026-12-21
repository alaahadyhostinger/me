"""Build the production bundle in dist/ for https://me.alaahady.com.

Usage: python build.py

The page has no build step of its own: dist/ is the files the site needs, with relative paths, plus
host settings. GitHub Pages deploys it (.github/workflows/deploy.yml); the same folder also works on
Cloudflare Pages (reads _headers) or any static web server.
"""
import shutil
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

    html = (DIST / "index.html").read_text(encoding="utf-8")
    missing = [n for n in SITE_FILES if n != "index.html" and n not in html and n != "og-image.jpg"]
    if missing:
        raise SystemExit(f"index.html does not reference: {missing}")
    total = sum(f.stat().st_size for f in DIST.iterdir())
    print(f"dist/ ready: {len(list(DIST.iterdir()))} files, {total / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
