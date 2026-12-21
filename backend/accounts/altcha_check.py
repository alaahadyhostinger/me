"""Self-hosted ALTCHA proof-of-work check (no third-party service).

The browser widget fetches a signed challenge, solves it in a web worker and sends the answer with
the form as `altcha`. The server checks the signature and expiry, and that the answer is unused.
"""
import base64
import datetime as dt
import json

import altcha
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import AltchaUse

LIFETIME = dt.timedelta(minutes=10)


def new_challenge() -> dict:
    ch = altcha.create_challenge_v1(altcha.ChallengeOptionsV1(
        hmac_key=settings.ALTCHA_HMAC_KEY,
        max_number=settings.ALTCHA_MAX_NUMBER,
        expires=dt.datetime.now() + LIFETIME,
    ))
    data = ch.to_dict()
    data["maxnumber"] = data.get("maxNumber", settings.ALTCHA_MAX_NUMBER)   # older widget spelling
    return data


def verify(payload: str | None) -> bool:
    """True once per solved challenge."""
    if not payload or len(payload) > 4096:
        return False
    try:
        ok, _err = altcha.verify_solution_v1(payload, settings.ALTCHA_HMAC_KEY, check_expires=True)
        if not ok:
            return False
        signature = json.loads(base64.b64decode(payload))["signature"]
    except Exception:
        return False
    now = timezone.now()
    AltchaUse.objects.filter(expires_at__lt=now).delete()
    try:
        with transaction.atomic():
            AltchaUse.objects.create(signature=signature[:128], expires_at=now + LIFETIME)
    except IntegrityError:
        return False      # already used
    return True
