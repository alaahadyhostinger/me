from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.signals import user_logged_in
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django import forms
from django.conf import settings
from django.dispatch import receiver

from accounts.models import ActivityLog, User


class AccountAdapter(DefaultAccountAdapter):
    def clean_email(self, email):
        email = super().clean_email(email).strip().lower()
        if settings.SUPER_ADMIN_EMAIL and email == settings.SUPER_ADMIN_EMAIL:
            raise forms.ValidationError("This address signs in with Google.")
        return email

    def is_open_for_signup(self, request):
        from accounts.models import FeatureFlag
        return not FeatureFlag.on("signups-closed")


class SocialAdapter(DefaultSocialAccountAdapter):
    pass


def _verified_google_email(sociallogin):
    if sociallogin is None or sociallogin.account.provider != "google":
        return None
    data = sociallogin.account.extra_data or {}
    if not data.get("email_verified", data.get("verified_email", False)):
        return None
    return (data.get("email") or "").strip().lower()


@receiver(user_logged_in)
def grant_super_admin(sender, request, user: User, sociallogin=None, **kwargs):
    """SUPER_ADMIN_EMAIL becomes admin only through a verified Google sign-in.
    If the variable changes, the old address loses that admin role at its next sign-in."""
    target = settings.SUPER_ADMIN_EMAIL
    google_email = _verified_google_email(sociallogin)
    if target and google_email == target == user.email:
        if not (user.is_platform_admin and user.is_staff):
            user.role, user.is_staff, user.is_superuser, user.admin_from_env = User.Role.ADMIN, True, True, True
            user.save(update_fields=["role", "is_staff", "is_superuser", "admin_from_env"])
            ActivityLog.objects.create(target=user, action="admin.granted", detail="SUPER_ADMIN_EMAIL, Google")
    elif user.admin_from_env and user.email != target:
        user.role, user.is_staff, user.is_superuser, user.admin_from_env = User.Role.USER, False, False, False
        user.save(update_fields=["role", "is_staff", "is_superuser", "admin_from_env"])
        ActivityLog.objects.create(target=user, action="admin.removed", detail="SUPER_ADMIN_EMAIL changed")
