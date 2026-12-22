from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path, re_path
from django.views.generic import RedirectView

from billing import views as billing
from cards import api, dashboard, views as cards
from core import views as core

admin.site.site_header = "me.alaahady.com admin"
admin.site.site_title = "Hologram cards admin"
admin.site.index_title = "Control panel"

POLICY_RE = r"^(?P<name>about|privacy|cookies|terms|refunds|membership|accessibility|disclaimer)/$"

urlpatterns = [
    path("", core.landing, name="landing"),
    re_path(POLICY_RE, core.page, name="page"),
    path("healthz", core.healthz, name="healthz"),
    path("favicon.ico", RedirectView.as_view(url="/static/brand/favicon.svg", permanent=True)),
    path("robots.txt", core.robots),
    path("sitemap.xml", sitemap, {"sitemaps": core.SITEMAPS}, name="sitemap"),
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("_allauth/", include("allauth.headless.urls")),
    path("api/altcha/challenge", core.altcha_challenge, name="altcha_challenge"),
    path("api/slug-check", dashboard.slug_check, name="slug_check"),
    path("api/me/cards", api.my_cards, name="api_my_cards"),
    path("api/e/<str:slug>", cards.card_event, name="card_event"),
    path("billing/checkout", billing.checkout, name="checkout"),
    path("billing/portal", billing.portal, name="billing_portal"),
    path("billing/webhook", billing.webhook, name="stripe_webhook"),
    path("dashboard/", dashboard.home, name="dashboard"),
    path("dashboard/security/", dashboard.security, name="dash_security"),
    path("dashboard/cards/<int:pk>/", dashboard.card_edit, name="dash_card"),
    path("dashboard/cards/<int:pk>/stats/", dashboard.stats, name="dash_stats"),
    path("dashboard/cards/<int:pk>/upload/<str:kind>/", dashboard.upload, name="dash_upload"),
    path("dashboard/cards/<int:pk>/remove/<str:kind>/", dashboard.remove_media, name="dash_remove"),
    path("dashboard/cards/<int:pk>/delete/", dashboard.delete_card, name="dash_delete"),
    re_path(r"^media/(?P<path>.+)$", cards.serve_media, name="media"),
    # Card addresses last, so they never shadow the platform's own pages.
    path("<str:slug>.vcf", cards.card_vcf, name="card_vcf_short"),
    path("<str:slug>/contact.vcf", cards.card_vcf, name="card_vcf"),
    re_path(r"^(?P<slug>[a-z0-9-]{3,40})/qr\.(?P<fmt>png|svg)$", cards.card_qr, name="card_qr"),
    re_path(r"^(?P<slug>[A-Za-z0-9-]{3,40})/?$", cards.card_page, name="card"),
]
