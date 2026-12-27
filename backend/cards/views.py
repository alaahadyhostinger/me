import json
import mimetypes
import os
import re
from pathlib import Path

from django.conf import settings
from django.db.models import F
from django.http import FileResponse, Http404, HttpResponse, HttpResponseNotModified, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import http_date
from django.views.decorators.cache import cache_control
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.csp import csp_override
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from cards.models import Card, DailyStat, Video
from cards.qr import qr_png, qr_svg
from cards.vcard import build_vcard
from core.ratelimit import ratelimit

BOT_RE = re.compile(r"bot|crawl|spider|slurp|preview|facebookexternalhit|whatsapp|telegram|discord|curl|wget|python",
                    re.I)


def hex_rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def count(card, kind, detail=""):
    stat, _ = DailyStat.objects.get_or_create(card=card, day=timezone.localdate(), kind=kind, detail=detail[:20])
    DailyStat.objects.filter(pk=stat.pk).update(count=F("count") + 1)


def visible_card(slug):
    card = get_object_or_404(Card.objects.select_related("owner"), slug=slug.lower())
    if not card.is_visible:
        raise Http404
    return card


def card_config(card):
    ent = card.owner.entitlements()
    vids = {v.kind: v for v in card.videos.filter(status=Video.Status.READY)}
    questions = []
    for q in card.questions.all()[:ent.max_questions]:
        v = vids.get(f"answer{q.position}")
        questions.append({"label": q.label, "src": v.file.url if v else ""})
    color = card.brand_color if ent.custom_color else "#5cffc8"
    return {
        "idleSrc": vids["idle"].file.url if "idle" in vids else "",
        "greetingSrc": vids["greeting"].file.url if "greeting" in vids else "",
        "saveContactCue": card.save_contact_cue,
        "socials": [{"name": s.label or s.get_kind_display(), "icon": s.kind, "url": s.url} for s in card.socials.all()],
        "questions": questions,
        "dotColor": hex_rgb(color),
        "backdrop": hex_rgb(card.backdrop_color),
        "keyThreshold": card.key_threshold,
        "feetAt": card.feet_at,
        "eventUrl": reverse("card_event", args=[card.slug]),
    }, ent


# The landing page shows the showcase card inside a phone frame, so cards may be framed by this site only.
CARD_CSP = {**settings.SECURE_CSP, "frame-ancestors": ["'self'"]}


@xframe_options_sameorigin
@csp_override(CARD_CSP)
def card_page(request, slug):
    card = visible_card(slug)
    config, ent = card_config(card)
    if request.method == "GET" and not BOT_RE.search(request.META.get("HTTP_USER_AGENT", "")) \
            and request.user != card.owner:
        count(card, DailyStat.Kind.VIEW)
    resp = render(request, "cards/card.html", {"card": card, "config": config, "ent": ent,
                                                "has_idle": bool(config["idleSrc"])})
    resp["Cache-Control"] = "no-cache"
    return resp


@require_GET
def card_vcf(request, slug):
    card = visible_card(slug)
    resp = HttpResponse(build_vcard(card), content_type="text/vcard; charset=utf-8")
    # inline, no "attachment": iOS then shows "Create New Contact", Android offers to open Contacts
    resp["Content-Disposition"] = f'inline; filename="{card.slug}.vcf"'
    resp["Cache-Control"] = "no-cache"
    return resp


@require_GET
@cache_control(public=True, max_age=86400)
def card_qr(request, slug, fmt):
    card = visible_card(slug)
    if fmt == "svg":
        return HttpResponse(qr_svg(card.public_url), content_type="image/svg+xml")
    resp = HttpResponse(qr_png(card.public_url), content_type="image/png")
    if request.GET.get("download"):
        resp["Content-Disposition"] = f'attachment; filename="qr-code-{card.slug}.png"'
        count(card, DailyStat.Kind.QR)
    return resp


ALLOWED_EVENTS = {"hear", "vcf", "social", "question", "ar"}


@csrf_exempt            # sent with navigator.sendBeacon, no cookies; only increments counters
@require_POST
@ratelimit("event", limit=60, window=60)
def card_event(request, slug):
    card = get_object_or_404(Card, slug=slug.lower(), published=True)
    try:
        data = json.loads(request.body[:500] or b"{}")
    except ValueError:
        return JsonResponse({"ok": False}, status=400)
    kind = str(data.get("k", ""))
    if kind not in ALLOWED_EVENTS:
        return JsonResponse({"ok": False}, status=400)
    detail = re.sub(r"[^a-z0-9]", "", str(data.get("d", "")).lower())[:20]
    count(card, kind, detail)
    return JsonResponse({"ok": True})


RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)$")


@require_GET
def serve_media(request, path):
    """Serves uploads with HTTP Range support; iPhones won't play video without it."""
    root = Path(settings.MEDIA_ROOT).resolve()
    full = (root / path).resolve()
    if root not in full.parents or not full.is_file():
        raise Http404
    stat = full.stat()
    ctype = mimetypes.guess_type(str(full))[0] or "application/octet-stream"
    etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
    if request.headers.get("If-None-Match") == etag:
        return HttpResponseNotModified()
    size = stat.st_size
    m = RANGE_RE.match(request.headers.get("Range", "").strip())
    if m and (m.group(1) or m.group(2)):
        if m.group(1):
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else size - 1
        else:
            start, end = max(0, size - int(m.group(2))), size - 1
        end = min(end, size - 1)
        if start > end or start >= size:
            resp = HttpResponse(status=416)
            resp["Content-Range"] = f"bytes */{size}"
            return resp
        length = end - start + 1

        def chunks():
            with open(full, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    data = f.read(min(65536, left))
                    if not data:
                        break
                    left -= len(data)
                    yield data
        resp = StreamingHttpResponse(chunks(), status=206, content_type=ctype)
        resp["Content-Range"] = f"bytes {start}-{end}/{size}"
        resp["Content-Length"] = str(length)
    else:
        resp = FileResponse(open(full, "rb"), content_type=ctype)
        resp["Content-Length"] = str(size)
    resp["Accept-Ranges"] = "bytes"
    resp["ETag"] = etag
    resp["Last-Modified"] = http_date(stat.st_mtime)
    resp["Cache-Control"] = "public, max-age=31536000, immutable"   # file names are random and never reused
    resp["Cross-Origin-Resource-Policy"] = "same-origin"
    return resp
