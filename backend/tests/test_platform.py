import base64
import hashlib
import hmac
import json
import shutil
import subprocess
import time

import altcha
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from accounts.models import ActivityLog, User
from billing.models import Payment
from cards.models import Card, DailyStat, SocialLink, Video
from cards.vcard import build_vcard, fold

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _settings(settings, tmp_path):
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.STORAGES = {**settings.STORAGES, "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}
    settings.ALTCHA_MAX_NUMBER = 2000


def solved_altcha(client):
    ch = client.get("/api/altcha/challenge").json()
    sol = altcha.solve_challenge_v1(ch["challenge"], ch["salt"], ch["algorithm"], ch["maxnumber"])
    return base64.b64encode(json.dumps({"algorithm": ch["algorithm"], "challenge": ch["challenge"],
                                        "number": sol.number, "salt": ch["salt"],
                                        "signature": ch["signature"]}).encode()).decode()


def make_user(email="owner@example.com", plan="free"):
    u = User.objects.create_user(email=email, username=email, password="Correct-Horse-9", plan=plan)
    return u


def make_card(owner, slug="jane-doe", **kw):
    return Card.objects.create(owner=owner, slug=slug, full_name=kw.pop("full_name", "Jane Doe"), **kw)


def api_client():
    c = Client(enforce_csrf_checks=True)
    c.get("/")                       # landing page sets the csrftoken cookie (login window)
    return c, c.cookies["csrftoken"].value


# ---------- Sign-up / sign-in with the ALTCHA check ----------

def test_signup_without_check_is_refused():
    c, token = api_client()
    r = c.post("/_allauth/browser/v1/auth/signup", json.dumps({"email": "a@example.com", "password": "Correct-Horse-9"}),
               content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert r.status_code == 400 and r.json()["errors"][0]["code"] == "altcha"
    assert not User.objects.filter(email="a@example.com").exists()


def test_signup_and_login_with_check_and_single_use():
    c, token = api_client()
    payload = solved_altcha(c)
    r = c.post("/_allauth/browser/v1/auth/signup",
               json.dumps({"email": "New@Example.com", "password": "Correct-Horse-9", "altcha": payload}),
               content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert r.status_code == 200, r.content
    assert User.objects.get(email="new@example.com").plan == "free"
    # the same solved check can't be used twice
    c2, token2 = api_client()
    r = c2.post("/_allauth/browser/v1/auth/login",
                json.dumps({"email": "new@example.com", "password": "Correct-Horse-9", "altcha": payload}),
                content_type="application/json", HTTP_X_CSRFTOKEN=token2)
    assert r.status_code == 400
    r = c2.post("/_allauth/browser/v1/auth/login",
                json.dumps({"email": "new@example.com", "password": "Correct-Horse-9", "altcha": solved_altcha(c2)}),
                content_type="application/json", HTTP_X_CSRFTOKEN=token2)
    assert r.status_code == 200
    assert c2.get("/dashboard/").status_code == 200


def test_super_admin_address_cannot_sign_up_with_password(settings):
    c, token = api_client()
    r = c.post("/_allauth/browser/v1/auth/signup",
               json.dumps({"email": settings.SUPER_ADMIN_EMAIL, "password": "Correct-Horse-9",
                           "altcha": solved_altcha(c)}),
               content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert r.status_code == 400
    assert not User.objects.filter(email=settings.SUPER_ADMIN_EMAIL).exists()


def test_super_admin_granted_only_on_verified_google(settings, rf):
    from types import SimpleNamespace

    from accounts.adapter import grant_super_admin
    user = make_user(settings.SUPER_ADMIN_EMAIL)
    unverified = SimpleNamespace(account=SimpleNamespace(provider="google",
                                                         extra_data={"email": user.email, "email_verified": False}))
    grant_super_admin(None, rf.get("/"), user, sociallogin=unverified)
    user.refresh_from_db()
    assert not user.is_platform_admin
    verified = SimpleNamespace(account=SimpleNamespace(provider="google",
                                                       extra_data={"email": user.email, "email_verified": True}))
    grant_super_admin(None, rf.get("/"), user, sociallogin=verified)
    user.refresh_from_db()
    assert user.is_platform_admin and user.is_staff and user.admin_from_env
    settings.SUPER_ADMIN_EMAIL = "someone.else@example.com"     # variable changed in Coolify
    grant_super_admin(None, rf.get("/"), user, sociallogin=None)
    user.refresh_from_db()
    assert not user.is_platform_admin and not user.is_staff
    assert ActivityLog.objects.filter(action="admin.removed").exists()


# ---------- Public card ----------

def test_card_page_vcard_qr_and_privacy_counters():
    owner = make_user()
    card = make_card(owner, title="Analyst", company="AMS", phone="+15195550100", email="jane@example.com",
                     website="https://example.com", bio="Line one\nLine two; with, commas")
    SocialLink.objects.create(card=card, kind="linkedin", url="https://www.linkedin.com/in/jane")
    c = Client()
    r = c.get("/jane-doe", HTTP_USER_AGENT="Mozilla/5.0 (iPhone)")
    assert r.status_code == 200 and b"card-config" in r.content
    assert "frame-ancestors 'self'" in r["Content-Security-Policy"]
    assert "csrftoken" not in r.cookies and "sessionid" not in r.cookies       # no cookies for visitors
    c.get("/jane-doe", HTTP_USER_AGENT="facebookexternalhit/1.1")              # link previews aren't views
    assert DailyStat.objects.get(card=card, kind="view").count == 1

    v = c.get("/jane-doe/contact.vcf")
    assert v["Content-Type"].startswith("text/vcard") and v["Content-Disposition"].startswith("inline")
    text = v.content.decode()
    assert "FN:Jane Doe" in text and "N:Doe;Jane;;;" in text and "TEL;TYPE=CELL,VOICE:+15195550100" in text
    assert "item1.URL:https://me.alaahady.com/jane-doe" in text and "X-SOCIALPROFILE;TYPE=linkedin" in text
    assert "NOTE:Line one\\nLine two\\; with\\, commas" in text
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))

    png = c.get("/jane-doe/qr.png")
    assert png["Content-Type"] == "image/png" and png.content[:4] == b"\x89PNG"
    assert c.get("/jane-doe/qr.svg")["Content-Type"] == "image/svg+xml"

    r = c.post("/api/e/jane-doe", json.dumps({"k": "vcf"}), content_type="application/json")
    assert r.status_code == 200
    assert c.post("/api/e/jane-doe", json.dumps({"k": "evil"}), content_type="application/json").status_code == 400
    assert DailyStat.objects.get(card=card, kind="vcf").count == 1


def test_hidden_and_suspended_cards_are_404():
    owner = make_user()
    make_card(owner, published=False)
    assert Client().get("/jane-doe").status_code == 404
    other = make_user("b@example.com")
    make_card(other, slug="bob-b")
    other.suspended = True
    other.save()
    assert Client().get("/bob-b").status_code == 404


def test_vcard_fold_never_splits_utf8():
    line = "NOTE:" + "علاء عبد الهادي " * 20
    for part in fold(line).split("\r\n "):
        assert len(part.encode()) <= 75
        part.encode().decode()


def test_platform_paths_win_over_card_addresses():
    c = Client()
    for path in ["/", "/privacy/", "/terms/", "/about/", "/healthz", "/robots.txt", "/sitemap.xml"]:
        assert c.get(path).status_code == 200, path


# ---------- Dashboard ----------

def test_free_plan_card_limit_and_reserved_slugs():
    owner = make_user()
    c = Client()
    c.force_login(owner)
    assert c.post("/dashboard/", {"slug": "admin", "full_name": "X"}).status_code == 200      # form error
    assert not Card.objects.exists()
    r = c.post("/dashboard/", {"slug": "Jane-Doe", "full_name": "Jane"})
    assert r.status_code == 302 and Card.objects.get().slug == "jane-doe"
    c.post("/dashboard/", {"slug": "second-card", "full_name": "Jane"})
    assert Card.objects.count() == 1


def test_other_users_cannot_edit_my_card():
    card = make_card(make_user())
    intruder = make_user("intruder@example.com")
    c = Client()
    c.force_login(intruder)
    assert c.get(f"/dashboard/cards/{card.pk}/").status_code == 404
    assert c.post(f"/dashboard/cards/{card.pk}/delete/", {"confirm": card.slug}).status_code == 404
    assert Card.objects.filter(pk=card.pk).exists()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_video_upload_is_converted_faststart_and_served_with_ranges(tmp_path):
    src = tmp_path / "clip.mov"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=720x1280:rate=30:duration=2",
                    "-f", "lavfi", "-i", "sine=duration=2", "-shortest", "-c:v", "libx264", "-c:a", "aac",
                    str(src)], check=True)
    owner = make_user()
    card = make_card(owner)
    c = Client()
    c.force_login(owner)
    with src.open("rb") as f:
        c.post(f"/dashboard/cards/{card.pk}/upload/greeting/", {"file": f})
    v = Video.objects.get(card=card, kind="greeting")
    assert v.status == "ready" and 1.5 < v.duration < 2.5
    data = open(v.file.path, "rb").read()
    assert data.index(b"moov") < data.index(b"mdat")                       # faststart
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height",
                                       "-of", "json", v.file.path], capture_output=True, text=True).stdout)
    codecs = {s["codec_name"] for s in probe["streams"]}
    assert codecs == {"h264", "aac"}
    assert {s.get("height") for s in probe["streams"]} >= {640}
    r = Client().get(v.file.url, HTTP_RANGE="bytes=0-99")
    assert r.status_code == 206 and r["Content-Range"].startswith("bytes 0-99/") and len(b"".join(r)) == 100


def test_non_video_upload_is_rejected(tmp_path):
    owner = make_user()
    card = make_card(owner)
    c = Client()
    c.force_login(owner)
    r = c.post(f"/dashboard/cards/{card.pk}/upload/idle/",
               {"file": SimpleUploadedFile("x.mp4", b"not a video")}, follow=True)
    assert not Video.objects.exists()
    assert b"isn" in r.content or b"couldn" in r.content


def test_media_path_traversal_blocked():
    assert Client().get("/media/../config/settings.py").status_code == 404


# ---------- Billing ----------

def sign(payload: bytes, secret: str) -> str:
    ts = str(int(time.time()))
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def test_stripe_webhook_sets_plan_and_records_payment(settings):
    user = make_user()
    user.stripe_customer_id = "cus_123"
    user.save()
    sub = json.dumps({"id": "evt_1", "object": "event", "type": "customer.subscription.updated",
                      "data": {"object": {"id": "sub_1", "customer": "cus_123", "status": "active",
                                          "items": {"data": [{"price": {"id": "price_pro_test"}}]}}}}).encode()
    c = Client()
    assert c.post("/billing/webhook", sub, content_type="application/json",
                  HTTP_STRIPE_SIGNATURE="t=1,v1=bad").status_code == 400
    r = c.post("/billing/webhook", sub, content_type="application/json",
               HTTP_STRIPE_SIGNATURE=sign(sub, settings.STRIPE_WEBHOOK_SECRET))
    assert r.status_code == 200
    user.refresh_from_db()
    assert user.plan == "pro" and user.plan_source == "stripe"
    inv = json.dumps({"id": "evt_2", "object": "event", "type": "invoice.paid",
                      "data": {"object": {"id": "in_1", "customer": "cus_123", "amount_paid": 900, "currency": "cad",
                                          "lines": {"data": [{"price": {"id": "price_pro_test"}}]}}}}).encode()
    c.post("/billing/webhook", inv, content_type="application/json",
           HTTP_STRIPE_SIGNATURE=sign(inv, settings.STRIPE_WEBHOOK_SECRET))
    p = Payment.objects.get()
    assert p.amount == 900 and p.plan == "pro"
    gone = json.dumps({"id": "evt_3", "object": "event", "type": "customer.subscription.deleted",
                       "data": {"object": {"id": "sub_1", "customer": "cus_123", "status": "canceled"}}}).encode()
    c.post("/billing/webhook", gone, content_type="application/json",
           HTTP_STRIPE_SIGNATURE=sign(gone, settings.STRIPE_WEBHOOK_SECRET))
    user.refresh_from_db()
    assert user.plan == "free"


# ---------- Mobile app API ----------

def test_mobile_app_login_and_card_list():
    owner = make_user()
    make_card(owner)
    c = Client()
    r = c.post("/_allauth/app/v1/auth/login", json.dumps({"email": owner.email, "password": "Correct-Horse-9"}),
               content_type="application/json")
    assert r.status_code == 200, r.content
    token = r.json()["meta"]["session_token"]
    assert Client().get("/api/me/cards").status_code == 401
    data = Client().get("/api/me/cards", HTTP_X_SESSION_TOKEN=token).json()
    assert data["cards"][0]["url"] == "https://me.alaahady.com/jane-doe"


# ---------- Admin ----------

def test_admin_overview_and_plan_action():
    admin_user = User.objects.create_superuser(email="root@example.com", username="root", password="Correct-Horse-9")
    target = make_user()
    c = Client()
    c.force_login(admin_user)
    r = c.get("/admin/")
    assert r.status_code == 200 and b"Overview" in r.content
    c.post("/admin/accounts/user/", {"action": "set_plan_team", "_selected_action": [target.pk]})
    target.refresh_from_db()
    assert target.plan == "team" and target.plan_source == "admin"
    assert ActivityLog.objects.filter(target=target, action="plan.set").exists()


def test_logs_redact_emails_and_phones():
    import logging

    from core.logging import RedactPII
    rec = logging.LogRecord("x", logging.INFO, __file__, 1, "user %s phone %s", ("a.b@example.com", "+1 519 200 5565"),
                            None)
    RedactPII().filter(rec)
    assert rec.getMessage() == "user [email] phone [phone]"


def test_password_reset_email_links_back_to_login_window():
    from django.core import mail
    make_user("forgetful@example.com")
    c, token = api_client()
    r = c.post("/_allauth/browser/v1/auth/password/request",
               json.dumps({"email": "forgetful@example.com", "altcha": solved_altcha(c)}),
               content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert r.status_code in (200, 401), r.content
    assert len(mail.outbox) == 1
    assert "/?reset=" in mail.outbox[0].body
