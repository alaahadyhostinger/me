from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

from accounts.altcha_check import new_challenge
from accounts.plans import PRICING
from cards.models import Card
from core.ratelimit import ratelimit

SHOWCASE_SLUG = "alaa"


def landing(request):
    showcase = Card.objects.filter(slug=SHOWCASE_SLUG, published=True).first()
    return render(request, "core/landing.html", {"pricing": PRICING, "showcase": showcase})


POLICIES = {
    "privacy": "Privacy Policy", "cookies": "Cookie Policy", "terms": "Terms of Use",
    "refunds": "Refund & Cancellation Policy", "membership": "Account & Membership Terms",
    "accessibility": "Accessibility Statement", "disclaimer": "Disclaimer",
}


def page(request, name):
    if name == "about":
        return render(request, "core/about.html", {"title": "About"})
    return render(request, f"policies/{name}.html", {"title": POLICIES[name], "updated": "December 20, 2026"})


@require_GET
def healthz(request):
    return HttpResponse("ok", content_type="text/plain")


@require_GET
@ratelimit("altcha", limit=60, window=600)
def altcha_challenge(request):
    resp = JsonResponse(new_challenge())
    resp["Cache-Control"] = "no-store"
    return resp


@require_GET
@cache_control(max_age=3600)
def robots(request):
    lines = ["User-agent: *", "Disallow: /dashboard/", "Disallow: /admin/", "Disallow: /accounts/",
             "Disallow: /api/", "Disallow: /_allauth/", f"Sitemap: {settings.SITE_URL}/sitemap.xml"]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")


class StaticSitemap(Sitemap):
    protocol = "https"

    def items(self):
        return ["landing", "about", "privacy", "terms", "cookies", "refunds", "membership", "accessibility",
                "disclaimer"]

    def location(self, item):
        return reverse("landing") if item == "landing" else reverse("page", args=[item])


class CardSitemap(Sitemap):
    protocol = "https"
    changefreq = "weekly"

    def items(self):
        return Card.objects.filter(published=True, owner__suspended=False)

    def lastmod(self, obj):
        return obj.updated


SITEMAPS = {"static": StaticSitemap, "cards": CardSitemap}
