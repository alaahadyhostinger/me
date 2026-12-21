from django.conf import settings


def site(request):
    return {
        "SITE_URL": settings.SITE_URL,
        "STRIPE_PUBLISHABLE_KEY": settings.STRIPE_PUBLISHABLE_KEY,
        "ALTCHA_ENABLED": settings.ALTCHA_ENABLED,
        "SOCIAL_PROVIDERS": [p for p, key in [("google", "GOOGLE"), ("microsoft", "MICROSOFT"),
                                               ("linkedin", "LINKEDIN"), ("facebook", "FACEBOOK")]
                             if settings.SOCIALACCOUNT_PROVIDERS[
                                 {"linkedin": "openid_connect"}.get(p, p)]["APPS"]],
    }
