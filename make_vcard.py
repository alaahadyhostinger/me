"""Build alaa-abdulhady.vcf (vCard 3.0, the version iOS and Android both import best) with the photo embedded.

Usage: python make_vcard.py   (edit CONTACT below, then rerun)
"""
import base64
from pathlib import Path

HERE = Path(__file__).parent
CONTACT = {
    "first": "Alaa",
    "last": "Abdulhady",
    "org": "Advanced Management Solutions (AMS)",
    "title": "Author | Founder & Business/Strategy Consultant | Operation Analyst (Emerging Analytical Solutions)",
    "phone": "+15192005565",
    "email": "alaa@amsol.ca",
    "website": "https://me.alaahady.com",      # this hologram card
    "homepage": "https://alaahady.com",
    "linkedin": "https://www.linkedin.com/in/alaa-hady",
    "photo": HERE / "contact_photo.jpg",   # 400x400 JPEG cropped from "Alaa hady.png"
}
OUT = HERE / "alaa-abdulhady.vcf"


def esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")


def fold(line: str) -> str:
    """vCard lines over 75 octets continue on the next line after a single space."""
    out, rest, width = [], line, 75
    while len(rest) > width:
        out.append(rest[:width])
        rest = rest[width:]
        width = 74   # continuation lines also carry the leading space
    out.append(rest)
    return "\r\n ".join(out)


def main() -> None:
    c = CONTACT
    photo = base64.b64encode(Path(c["photo"]).read_bytes()).decode("ascii")
    lines = [
        "BEGIN:VCARD",
        "VERSION:3.0",
        f"N:{esc(c['last'])};{esc(c['first'])};;;",
        f"FN:{esc(c['first'])} {esc(c['last'])}",
        f"ORG:{esc(c['org'])}",
        f"TITLE:{esc(c['title'])}",
        f"TEL;TYPE=CELL,VOICE:{c['phone']}",
        f"EMAIL;TYPE=INTERNET,WORK:{c['email']}",
        f"item1.URL:{c['website']}",
        "item1.X-ABLabel:Website",
        f"item2.URL:{c['linkedin']}",
        "item2.X-ABLabel:LinkedIn",
        f"item3.URL:{c['homepage']}",
        "item3.X-ABLabel:Homepage",
        f"X-SOCIALPROFILE;TYPE=linkedin:{c['linkedin']}",
        f"PHOTO;ENCODING=b;TYPE=JPEG:{photo}",
        "END:VCARD",
    ]
    OUT.write_bytes(("\r\n".join(fold(l) for l in lines) + "\r\n").encode("utf-8"))
    print(f"wrote {OUT.name} ({OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
