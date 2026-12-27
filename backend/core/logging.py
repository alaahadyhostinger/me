import logging
import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<!\d)\+?\d[\d\s().-]{7,}\d(?!\d)")


class RedactPII(logging.Filter):
    """Masks email addresses and phone numbers in every log line."""

    def filter(self, record):
        try:
            msg = record.getMessage()
        except Exception:
            return True
        clean = PHONE.sub("[phone]", EMAIL.sub("[email]", msg))
        if clean != msg:
            record.msg, record.args = clean, ()
        return True
