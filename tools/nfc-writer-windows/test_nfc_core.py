"""Tests for nfc_core against a simulated NTAG card that answers the same APDUs a PC/SC reader does.

Run: .venv\\Scripts\\python.exe -m pytest -q
"""
import ndef
import pytest

import nfc_core as nc


class FakeNtag:
    """In-memory NTAG213/215/216 behind an ACR122U-style reader."""

    SIZES = {"NTAG213": (0x12, 45), "NTAG215": (0x3E, 135), "NTAG216": (0x6D, 231)}

    def __init__(self, kind="NTAG213", content: bytes = b"\x03\x00\xFE"):
        code, pages = self.SIZES[kind]
        self.mem = bytearray(pages * 4)
        self.mem[0:9] = bytes.fromhex("04A1B2C3D4E5F680")[:8] + b"\x00"
        self.mem[12:16] = bytes([0xE1, 0x10, code, 0x00])
        self.mem[16:16 + len(content)] = content
        self.uid = bytes.fromhex("04A1B2C3D4E5F6")
        self.writes = []
        self.fail_on_page = None

    def transmit(self, apdu):
        if apdu[:2] == [0xFF, 0xCA]:
            return list(self.uid), 0x90, 0x00
        if apdu[:2] == [0xFF, 0xB0]:
            page = apdu[3]
            if page * 4 >= len(self.mem):
                return [], 0x63, 0x00
            chunk = bytes(self.mem[page * 4:page * 4 + 16])
            chunk += bytes(self.mem[:16 - len(chunk)])      # real tags roll over to page 0
            return list(chunk), 0x90, 0x00
        if apdu[:2] == [0xFF, 0xD6]:
            page, data = apdu[3], bytes(apdu[5:9])
            if page == self.fail_on_page:
                return [], 0x63, 0x00
            if page in (0, 1):
                return [], 0x63, 0x00
            if page == 2:     # only lock bytes are writable, and they OR in
                self.mem[10] |= data[2]
                self.mem[11] |= data[3]
            else:
                self.mem[page * 4:page * 4 + 4] = data
            self.writes.append(page)
            return [], 0x90, 0x00
        return [], 0x6A, 0x81


def test_blank_card_reads_empty():
    info = nc.read_tag(FakeNtag())
    assert info.uid == "04A1B2C3D4E5F6"
    assert info.tag_type == "NTAG213" and info.capacity == 144
    assert info.ndef_message == b"" and info.writable


@pytest.mark.parametrize("kind,cap", [("NTAG213", 144), ("NTAG215", 496), ("NTAG216", 872)])
def test_detects_type(kind, cap):
    info = nc.read_tag(FakeNtag(kind))
    assert (info.tag_type, info.capacity) == (kind, cap)


def test_write_url_and_verify():
    card = FakeNtag()
    result = nc.write_text(card, "https://me.alaahady.com")
    assert result.verified and result.read_back == "https://me.alaahady.com"
    # Standard bytes: TLV 03 len, record header D1 01 <len> 'U', prefix 04 = "https://"
    assert bytes(card.mem[16:22]) == bytes([0x03, 0x14, 0xD1, 0x01, 0x10, 0x55])
    assert card.mem[22] == 0x04
    assert card.mem[16 + 2 + 0x14] == 0xFE
    assert card.writes[0] == 4 and card.writes[-1] == 4    # first page written last


def test_write_plain_text():
    card = FakeNtag()
    result = nc.write_text(card, "Hello from Alaa")
    assert result.verified
    assert isinstance(nc.read_tag(card).records[0], ndef.TextRecord)


def test_overwrites_longer_old_content():
    card = FakeNtag()
    nc.write_text(card, "https://example.com/" + "x" * 100)
    nc.write_text(card, "https://me.alaahady.com")
    assert nc.read_tag(card).summary == "https://me.alaahady.com"


def test_refuses_when_too_long():
    with pytest.raises(nc.NfcError, match="Too long"):
        nc.write_text(FakeNtag("NTAG213"), "https://me.alaahady.com/" + "a" * 200)
    # ...but the same fits on an NTAG215
    assert nc.write_text(FakeNtag("NTAG215"), "https://me.alaahady.com/" + "a" * 200).verified


def test_long_tlv_uses_three_byte_length():
    card = FakeNtag("NTAG216")
    url = "https://me.alaahady.com/" + "b" * 400
    assert nc.write_text(card, url).verified
    assert card.mem[17] == 0xFF


def test_reads_card_with_lock_control_tlv_first():
    msg = b"".join(ndef.message_encoder([ndef.UriRecord("https://amsol.ca")]))
    content = bytes([0x01, 0x03, 0xA0, 0x0C, 0x34]) + nc.wrap_tlv(msg)
    assert nc.read_tag(FakeNtag(content=content)).summary == "https://amsol.ca"


def test_failed_write_mid_way_leaves_card_empty_not_broken():
    card = FakeNtag()
    card.fail_on_page = 6
    with pytest.raises(nc.NfcError):
        nc.write_text(card, "https://me.alaahady.com/a-much-longer-link-for-testing")
    assert nc.read_tag(card).ndef_message == b""


def test_lock_makes_card_read_only():
    card = FakeNtag()
    nc.write_text(card, "https://me.alaahady.com")
    nc.lock_permanently(card)
    info = nc.read_tag(card)
    assert not info.writable and info.summary == "https://me.alaahady.com"
    assert card.mem[10:12] == b"\xFF\xFF"
    assert bytes(card.mem[0x28 * 4:0x28 * 4 + 4]) == bytes([0xFF, 0xFF, 0xFF, 0x00])
    with pytest.raises(nc.NfcError, match="locked"):
        nc.write_text(card, "https://example.com")


def test_unformatted_card_is_rejected():
    card = FakeNtag()
    card.mem[12] = 0x00
    with pytest.raises(nc.NfcError, match="not formatted"):
        nc.read_tag(card)


def test_www_gets_https():
    assert nc.make_record("www.alaahady.com").iri == "https://www.alaahady.com"
