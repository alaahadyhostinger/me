import io

import qrcode
import qrcode.image.svg
from qrcode.constants import ERROR_CORRECT_Q


def qr_png(url: str, box: int = 40) -> bytes:
    """High-resolution PNG (about 1,500 px for a short link), extra error correction for print."""
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_Q, box_size=box, border=4)
    qr.add_data(url)
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
    return buf.getvalue()


def qr_svg(url: str) -> bytes:
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_Q, border=4, image_factory=qrcode.image.svg.SvgPathImage)
    qr.add_data(url)
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image().save(buf)
    return buf.getvalue()
