"""JSON API for the mobile NFC writer app.

The app signs in through allauth's app API (/_allauth/app/v1/auth/login) and sends the returned
session token as X-Session-Token.
"""
from allauth.headless.internal.sessionkit import authenticate_by_x_session_token
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from core.ratelimit import ratelimit


def token_user(request):
    if request.user.is_authenticated:
        return request.user
    token = request.headers.get("X-Session-Token", "")
    if not token:
        return None
    result = authenticate_by_x_session_token(token)
    user = result.user if result else None
    return user if user and user.is_active and not user.suspended else None


@require_GET
@ratelimit("api", limit=120, window=60)
def my_cards(request):
    user = token_user(request)
    if user is None:
        return JsonResponse({"error": "Sign in first."}, status=401)
    cards = [{"slug": c.slug, "name": c.full_name, "url": c.public_url, "published": c.published,
              "qr_png": f"{c.public_url}/qr.png"} for c in user.cards.all()]
    return JsonResponse({"email": user.email, "plan": user.plan, "cards": cards})
