"""Settings for the test suite: python -m pytest"""
import os

os.environ.setdefault("TESTING", "1")
os.environ.setdefault("DJANGO_DEBUG", "1")
os.environ.setdefault("STRIPE_WEBHOOK_SECRET", "whsec_test_dummy")
os.environ.setdefault("STRIPE_PRICE_PRO", "price_pro_test")
os.environ.setdefault("STRIPE_PRICE_TEAM", "price_team_test")
os.environ.pop("DATABASE_URL", None)

from config.settings import *  # noqa: E402,F401,F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]   # fast tests only
