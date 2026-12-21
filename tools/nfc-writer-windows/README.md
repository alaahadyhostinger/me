# AMS NFC Card Writer (Windows)

Writes a link (default `https://me.alaahady.com`) or plain text to **NTAG213 / NTAG215 / NTAG216** NFC cards
with a USB PC/SC reader such as the **ACS ACR122U** or **ACR1252U**.

## Use it

1. Plug in the reader. Windows starts its Smart Card service and the reader appears in the dropdown
   (on an ACR1252U pick the one ending in `PICC`; the app does this for you).
2. Tap a card. The app shows its UID, type, memory used, whether it is locked, and what is on it now.
3. Check the link, press **Write to card**. The app writes it, reads it back and shows
   green (verified) or red (failed, with the reason).

- **Too long?** The size line under the link says how many bytes it needs and which cards it fits.
  The app refuses to write anything that does not fit.
- **Batch mode** locks the link; every card you tap is written and verified, one after another.
  Each attempt is logged.
- **Lock card** makes a card read-only forever. It asks twice (Yes, then type `LOCK`).
  A locked card can never be changed, not even by this app.

Log file: `Documents\AMS NFC Writer\nfc-write-log.csv` with `timestamp,uid,url,status`
(button **Open log** in the app).

## How it writes

- The link becomes one NDEF URI record (`ndeflib`, `https://` shortened to prefix code `04`);
  anything that is not a link becomes an NDEF Text record.
- It is wrapped in the Type 2 Tag TLV: `03 <len> <message> FE` (3-byte length above 254 bytes).
- Written in 4-byte pages from page 4 with `FF D6 00 <page> 04 <4 bytes>`. The first page is written
  last, so a card pulled away mid-write reads as empty rather than as a broken link.
- Tag type comes from the capability container (page 3): `12` NTAG213 (144 bytes), `3E` NTAG215 (496),
  `6D` NTAG216 (872).

## Build the .exe

```
build.bat
```

Creates `.venv`, installs `requirements.txt` + `requirements-dev.txt`, runs the tests, and builds
`dist\AMS-NFC-Writer.exe` (one file, about 12 MB, no Python needed on the target PC).

## Develop

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt -r requirements-dev.txt
.venv\Scripts\python app.py
.venv\Scripts\python -m pytest -q
```

`nfc_core.py` has all the card logic and no GUI code. `test_nfc_core.py` tests it against a simulated
NTAG card that answers the same APDUs a reader does, so the tests run without hardware.
