"""vCard 3.0 (the version iOS and Android both import best), photo embedded."""
import base64


def esc(s: str) -> str:
    return (s or "").replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\r", "").replace("\n", "\\n")


def fold(line: str) -> str:
    """Lines over 75 octets continue after CRLF + space; never split a UTF-8 character."""
    data = line.encode("utf-8")
    parts, start, width = [], 0, 75
    while len(data) - start > width:
        end = start + width
        while end > start and (data[end] & 0xC0) == 0x80:   # step back off a continuation byte
            end -= 1
        parts.append(data[start:end])
        start, width = end, 74
    parts.append(data[start:])
    return "\r\n ".join(p.decode("utf-8") for p in parts)


def split_name(full: str):
    bits = full.strip().split()
    if len(bits) < 2:
        return full.strip(), ""
    return " ".join(bits[:-1]), bits[-1]


def build_vcard(card) -> bytes:
    first, last = split_name(card.full_name)
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"N:{esc(last)};{esc(first)};;;", f"FN:{esc(card.full_name)}"]
    if card.company:
        lines.append(f"ORG:{esc(card.company)}")
    if card.title:
        lines.append(f"TITLE:{esc(card.title)}")
    if card.phone:
        lines.append(f"TEL;TYPE=CELL,VOICE:{esc(card.phone)}")
    if card.email:
        lines.append(f"EMAIL;TYPE=INTERNET,WORK:{esc(card.email)}")
    items = [(card.public_url, "Hologram card")]
    if card.website:
        items.append((card.website, "Website"))
    for s in card.socials.all():
        if s.kind != "website" or s.url != card.website:
            items.append((s.url, s.label or s.get_kind_display()))
    for i, (url, label) in enumerate(items, start=1):
        lines += [f"item{i}.URL:{esc(url)}", f"item{i}.X-ABLabel:{esc(label)}"]
    for s in card.socials.all():
        if s.kind in {"linkedin", "instagram", "x", "facebook", "youtube", "tiktok", "github"}:
            lines.append(f"X-SOCIALPROFILE;TYPE={s.kind}:{esc(s.url)}")
    if card.bio:
        lines.append(f"NOTE:{esc(card.bio)}")
    if card.photo:
        try:
            with card.photo.open("rb") as f:
                lines.append("PHOTO;ENCODING=b;TYPE=JPEG:" + base64.b64encode(f.read()).decode("ascii"))
        except OSError:
            pass
    lines.append("END:VCARD")
    return ("\r\n".join(fold(l) for l in lines) + "\r\n").encode("utf-8")
