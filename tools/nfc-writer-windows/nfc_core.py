"""NTAG213/215/216 (NFC Forum Type 2) reading and writing over a PC/SC reader.

Kept free of any GUI code so it can be tested with a simulated card (see test_nfc_core.py).
A "connection" is anything with transmit(apdu: list[int]) -> (data: list[int], sw1: int, sw2: int),
which is what pyscard's card connections provide.

Memory layout of a Type 2 tag (4-byte pages):
  page 0-1  UID + check bytes          page 2  internal, static lock bytes (bytes 2-3)
  page 3    Capability Container (CC)  page 4+ user data, where the NDEF TLV goes
"""
from __future__ import annotations

from dataclasses import dataclass

import ndef

PAGE = 4
FIRST_DATA_PAGE = 4

# CC byte 2 = data area size / 8. Dynamic lock bytes sit on the page after the user area.
TAG_TYPES = {
    0x12: ("NTAG213", 144, 0x28),
    0x3E: ("NTAG215", 496, 0x82),
    0x6D: ("NTAG216", 872, 0xE2),
}


class NfcError(Exception):
    """A card operation failed; the message is meant for the user."""


@dataclass
class TagInfo:
    uid: str                 # hex, e.g. "04A1B2C3D4E5F6"
    tag_type: str            # "NTAG213", or "Type 2 tag" when the size is unusual
    capacity: int            # usable NDEF bytes (data area)
    writable: bool           # False once the CC says read-only
    ndef_message: bytes      # raw NDEF message, b"" when there is none
    records: list            # decoded ndef records

    @property
    def summary(self) -> str:
        return describe_records(self.records) if self.records else "(no NDEF message)"


# ---------- APDUs (PC/SC pseudo-APDUs understood by ACS ACR122U / ACR1252U and most readers) ----------

def _check(sw1: int, sw2: int, what: str) -> None:
    if (sw1, sw2) != (0x90, 0x00):
        raise NfcError(f"{what} failed (reader answered {sw1:02X} {sw2:02X}). Hold the card still and try again.")


def get_uid(conn) -> str:
    data, sw1, sw2 = conn.transmit([0xFF, 0xCA, 0x00, 0x00, 0x00])
    _check(sw1, sw2, "Reading the card ID")
    return bytes(data).hex().upper()


def read_pages(conn, page: int) -> bytes:
    """READ BINARY returns 16 bytes = 4 pages starting at `page`."""
    data, sw1, sw2 = conn.transmit([0xFF, 0xB0, 0x00, page, 0x10])
    _check(sw1, sw2, f"Reading page {page}")
    return bytes(data)


def write_page(conn, page: int, four: bytes) -> None:
    """UPDATE BINARY writes exactly one 4-byte page: FF D6 00 <page> 04 <4 bytes>."""
    if len(four) != PAGE:
        raise ValueError("a page is 4 bytes")
    _, sw1, sw2 = conn.transmit([0xFF, 0xD6, 0x00, page, 0x04, *four])
    _check(sw1, sw2, f"Writing page {page}")


def read_range(conn, first_page: int, n_bytes: int) -> bytes:
    out = bytearray()
    page = first_page
    while len(out) < n_bytes:
        out += read_pages(conn, page)
        page += 4
    return bytes(out[:n_bytes])


# ---------- NDEF encoding ----------

def looks_like_url(text: str) -> bool:
    t = text.strip().lower()
    return t.startswith(("http://", "https://", "mailto:", "tel:", "sms:", "geo:", "www."))


def make_record(text: str):
    """A URI record for links (ndeflib abbreviates https://www. etc.), otherwise a plain-text record."""
    text = text.strip()
    if not text:
        raise NfcError("Type a link or some text to write.")
    if looks_like_url(text):
        if text.lower().startswith("www."):
            text = "https://" + text
        return ndef.UriRecord(text)
    return ndef.TextRecord(text, "en")


def encode_message(text: str) -> bytes:
    return b"".join(ndef.message_encoder([make_record(text)]))


def wrap_tlv(message: bytes) -> bytes:
    """Type 2 tag envelope: 03 <len> <message> FE, with the 3-byte length form above 254 bytes."""
    n = len(message)
    if n < 0xFF:
        head = bytes([0x03, n])
    elif n <= 0xFFFE:
        head = bytes([0x03, 0xFF, n >> 8, n & 0xFF])
    else:
        raise NfcError("That is far too long for an NFC tag.")
    return head + message + b"\xFE"


def pad_to_pages(data: bytes) -> bytes:
    return data + b"\x00" * (-len(data) % PAGE)


def describe_records(records) -> str:
    parts = []
    for r in records:
        if isinstance(r, ndef.UriRecord):
            parts.append(r.iri)
        elif isinstance(r, ndef.TextRecord):
            parts.append(r.text)
        else:
            parts.append(f"{r.type} record ({len(r.data)} bytes)")
    return "\n".join(parts)


def record_text(records) -> str | None:
    """The single URL or text the app wrote, for comparing after a write."""
    if len(records) != 1:
        return None
    r = records[0]
    if isinstance(r, ndef.UriRecord):
        return r.iri
    if isinstance(r, ndef.TextRecord):
        return r.text
    return None


# ---------- Parsing what is on the card ----------

def parse_tlvs(area: bytes) -> bytes:
    """Return the NDEF message from the data area, skipping NULL, lock and memory-control TLVs."""
    i = 0
    while i < len(area):
        t = area[i]
        if t == 0x00:            # NULL TLV
            i += 1
            continue
        if t == 0xFE:            # terminator
            return b""
        if i + 1 >= len(area):
            return b""
        length = area[i + 1]
        hdr = 2
        if length == 0xFF:
            if i + 3 >= len(area):
                return b""
            length = (area[i + 2] << 8) | area[i + 3]
            hdr = 4
        value = area[i + hdr:i + hdr + length]
        if t == 0x03:
            return bytes(value)
        i += hdr + length          # lock control (01), memory control (02), proprietary (FD)
    return b""


def tag_type_from_cc(cc: bytes) -> tuple[str, int, int | None]:
    if cc[0] != 0xE1:
        raise NfcError("This card is not formatted for NFC links (no NDEF capability container). "
                       "Use a blank NTAG213, NTAG215 or NTAG216 card.")
    size_code = cc[2]
    if size_code in TAG_TYPES:
        return TAG_TYPES[size_code]
    return ("Type 2 tag", size_code * 8, None)


def read_tag(conn) -> TagInfo:
    uid = get_uid(conn)
    cc = read_pages(conn, 3)[:4]
    tag_type, capacity, _ = tag_type_from_cc(cc)
    area = read_range(conn, FIRST_DATA_PAGE, capacity)
    message = parse_tlvs(area)
    records = []
    if message:
        try:
            records = list(ndef.message_decoder(message))
        except Exception:
            records = []
    return TagInfo(uid=uid, tag_type=tag_type, capacity=capacity,
                   writable=(cc[3] & 0x0F) == 0x00, ndef_message=message, records=records)


# ---------- Writing ----------

@dataclass
class WriteResult:
    uid: str
    tag_type: str
    written: str
    read_back: str | None
    bytes_used: int
    capacity: int

    @property
    def verified(self) -> bool:
        return self.read_back == self.written


def plan_write(text: str, capacity: int) -> bytes:
    """Encoded bytes for the data area; refuses when they do not fit."""
    tlv = wrap_tlv(encode_message(text))
    if len(tlv) > capacity:
        raise NfcError(f"Too long for this card: needs {len(tlv)} bytes, the card holds {capacity}. "
                       "Use a shorter link or a bigger card (NTAG215 / NTAG216).")
    return pad_to_pages(tlv)


def write_text(conn, text: str) -> WriteResult:
    """Write a link or text, then read it back and decode it to confirm."""
    uid = get_uid(conn)
    cc = read_pages(conn, 3)[:4]
    tag_type, capacity, _ = tag_type_from_cc(cc)
    if (cc[3] & 0x0F) != 0x00:
        raise NfcError("This card is locked (read-only) and can't be rewritten.")
    data = plan_write(text, capacity)

    # If the card is pulled away mid-write it should read as empty, not as a broken link: first mark the
    # NDEF message empty, then write everything after the first page, and the first page (real length) last.
    pages = [data[i:i + PAGE] for i in range(0, len(data), PAGE)]
    write_page(conn, FIRST_DATA_PAGE, bytes([0x03, 0x00, 0xFE, 0x00]))
    for n, chunk in enumerate(pages[1:], start=1):
        write_page(conn, FIRST_DATA_PAGE + n, chunk)
    write_page(conn, FIRST_DATA_PAGE, pages[0])

    after = read_tag(conn)
    expected = make_record(text)
    wanted = record_text([expected])
    return WriteResult(uid=uid, tag_type=tag_type, written=wanted, read_back=record_text(after.records),
                       bytes_used=len(wrap_tlv(encode_message(text))), capacity=capacity)


def lock_permanently(conn) -> None:
    """Make the tag read-only forever: CC access byte, static lock bytes, dynamic lock bytes.

    Irreversible. Lock bits can only be set, never cleared, so the card can never be rewritten.
    """
    cc = read_pages(conn, 3)[:4]
    _, _, dyn_page = tag_type_from_cc(cc)
    if dyn_page is None:
        raise NfcError("Locking is only supported on NTAG213, NTAG215 and NTAG216.")
    # Dynamic lock bytes (bytes 0-2 of that page; byte 3 is reserved and must stay 00)
    write_page(conn, dyn_page, bytes([0xFF, 0xFF, 0xFF, 0x00]))
    # Capability container: read-only access
    write_page(conn, 3, bytes([cc[0], cc[1], cc[2], 0x0F]))
    # Static lock bytes last (page 2 bytes 2-3); bytes 0-1 are ignored by the tag on write
    p2 = read_pages(conn, 2)[:4]
    write_page(conn, 2, bytes([p2[0], p2[1], 0xFF, 0xFF]))
