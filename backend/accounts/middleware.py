import json

from django.conf import settings
from django.contrib.auth import logout
from django.http import JsonResponse

from accounts.altcha_check import verify

# Forms that need the security check: sign in, create account, forgot password, set new password.
# The mobile app uses /_allauth/app/... (no widget there); allauth's own rate limits cover it.
PROTECTED = {
    "/_allauth/browser/v1/auth/login",
    "/_allauth/browser/v1/auth/signup",
    "/_allauth/browser/v1/auth/password/request",
    "/_allauth/browser/v1/auth/password/reset",
    "/accounts/login/",
    "/accounts/signup/",
    "/accounts/password/reset/",
}
MESSAGE = "Please complete the security check and try again."


class AltchaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (settings.ALTCHA_ENABLED and request.method == "POST"
                and (request.path in PROTECTED or request.path.startswith("/accounts/password/reset/key/"))):
            payload = None
            if request.content_type == "application/json":
                try:
                    payload = json.loads(request.body or b"{}").get("altcha")
                except (ValueError, AttributeError):
                    payload = None
            else:
                payload = request.POST.get("altcha")
            if not verify(payload):
                return JsonResponse({"status": 400, "errors": [
                    {"code": "altcha", "param": "altcha", "message": MESSAGE}]}, status=400)
        return self.get_response(request)


class SuspendedUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and user.suspended:
            logout(request)
        return self.get_response(request)
