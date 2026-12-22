from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Signs in with an email address; `username` is kept only because Django's admin expects it."""

    class Role(models.TextChoices):
        USER = "user", "User"
        ADMIN = "admin", "Admin"

    class Plan(models.TextChoices):
        FREE = "free", "Free"
        PRO = "pro", "Pro"
        TEAM = "team", "Team"

    class PlanSource(models.TextChoices):
        DEFAULT = "default", "Default (free)"
        STRIPE = "stripe", "Stripe subscription"
        ADMIN = "admin", "Set by an admin"

    email = models.EmailField("email address", unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.USER)
    plan = models.CharField(max_length=10, choices=Plan.choices, default=Plan.FREE)
    plan_source = models.CharField(max_length=10, choices=PlanSource.choices, default=PlanSource.DEFAULT)
    # Admin overrides on top of the plan; empty means "use the plan's value".
    max_cards_override = models.PositiveSmallIntegerField(null=True, blank=True)
    max_questions_override = models.PositiveSmallIntegerField(null=True, blank=True)
    suspended = models.BooleanField(default=False, help_text="Suspended users can't sign in and their cards are hidden.")
    stripe_customer_id = models.CharField(max_length=64, blank=True, db_index=True)
    stripe_subscription_id = models.CharField(max_length=64, blank=True)
    admin_note = models.TextField(blank=True)
    admin_from_env = models.BooleanField(default=False, editable=False,
                                         help_text="Admin because of SUPER_ADMIN_EMAIL (removed if that changes).")

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        if not self.username:
            self.username = self.email[:150]
        super().save(*args, **kwargs)

    @property
    def is_platform_admin(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    def entitlements(self):
        from accounts.plans import entitlements
        return entitlements(self)


class AltchaUse(models.Model):
    """Each solved security check can be used once."""
    signature = models.CharField(max_length=128, primary_key=True)
    expires_at = models.DateTimeField(db_index=True)


class ActivityLog(models.Model):
    """What admins (and the billing webhook) changed. No personal data in `detail`."""
    created = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    target = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="activity")
    action = models.CharField(max_length=60)
    detail = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created"]


class FeatureFlag(models.Model):
    key = models.SlugField(max_length=60, unique=True)
    enabled = models.BooleanField(default=False)
    description = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return self.key

    @classmethod
    def on(cls, key, default=False):
        flag = cls.objects.filter(key=key).only("enabled").first()
        return flag.enabled if flag else default
