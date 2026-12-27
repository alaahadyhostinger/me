import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.urls import reverse

# Paths the platform uses itself, so nobody can claim them as a card address.
RESERVED_SLUGS = {
    "admin", "api", "accounts", "_allauth", "dashboard", "static", "media", "healthz", "pricing", "about",
    "privacy", "cookies", "terms", "refunds", "membership", "accessibility", "disclaimer", "sitemap.xml",
    "robots.txt", "billing", "login", "logout", "signup", "help", "support", "app", "www", "me", "qr",
    "favicon.ico", "settings", "security", "new", "create",
}
slug_validator = RegexValidator(r"^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$",
                                "3 to 40 lowercase letters, digits or hyphens; no hyphen at the start or end.")


def validate_slug(value):
    if value in RESERVED_SLUGS:
        raise ValidationError("That address is reserved. Please pick another one.")


def media_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower()[:5]
    card_id = instance.card_id if hasattr(instance, "card_id") else instance.id
    return f"cards/{card_id}/{uuid.uuid4().hex[:12]}.{ext}"


class Card(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cards")
    slug = models.CharField("card address", max_length=40, unique=True, validators=[slug_validator, validate_slug])
    published = models.BooleanField(default=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    # Profile and vCard
    full_name = models.CharField(max_length=120)
    title = models.CharField(max_length=200, blank=True)
    company = models.CharField(max_length=120, blank=True)
    bio = models.TextField(max_length=600, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    website = models.URLField(blank=True)
    photo = models.ImageField(upload_to=media_path, blank=True)

    # Hologram look
    brand_color = models.CharField(max_length=7, default="#5cffc8",
                                   validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", "Use a colour like #00ffaa.")])
    backdrop_color = models.CharField(max_length=7, default="#d9d9d9", help_text="The plain background to remove.",
                                      validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", "Use a colour like #d9d9d9.")])
    key_threshold = models.PositiveSmallIntegerField(default=70, help_text="Higher removes more of the background.")
    feet_at = models.FloatField(default=0.94, help_text="Where the feet are in the video (0 top, 1 bottom).")
    save_contact_cue = models.FloatField(null=True, blank=True,
                                         help_text="Seconds into the greeting when you point at Save Contact.")

    class Meta:
        ordering = ["slug"]

    def __str__(self):
        return f"{self.full_name} ({self.slug})"

    def get_absolute_url(self):
        return reverse("card", args=[self.slug])

    @property
    def public_url(self):
        return f"{settings.SITE_URL}/{self.slug}"

    def video(self, kind):
        return self.videos.filter(kind=kind, status=Video.Status.READY).first()

    @property
    def is_visible(self):
        return self.published and not self.owner.suspended


class Video(models.Model):
    class Kind(models.TextChoices):
        IDLE = "idle", "Idle loop"
        GREETING = "greeting", "Greeting"
        ANSWER1 = "answer1", "Answer 1"
        ANSWER2 = "answer2", "Answer 2"
        ANSWER3 = "answer3", "Answer 3"
        ANSWER4 = "answer4", "Answer 4"

    class Status(models.TextChoices):
        PROCESSING = "processing", "Processing"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="videos")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    file = models.FileField(upload_to=media_path, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PROCESSING)
    error = models.CharField(max_length=300, blank=True)
    duration = models.FloatField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["card", "kind"], name="one_video_per_kind")]


class Question(models.Model):
    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="questions")
    position = models.PositiveSmallIntegerField(choices=[(i, str(i)) for i in range(1, 5)])
    label = models.CharField(max_length=60)

    class Meta:
        ordering = ["position"]
        constraints = [models.UniqueConstraint(fields=["card", "position"], name="one_question_per_slot")]


class SocialLink(models.Model):
    class Kind(models.TextChoices):
        LINKEDIN = "linkedin", "LinkedIn"
        WEBSITE = "website", "Website"
        INSTAGRAM = "instagram", "Instagram"
        YOUTUBE = "youtube", "YouTube"
        X = "x", "X"
        FACEBOOK = "facebook", "Facebook"
        TIKTOK = "tiktok", "TikTok"
        GITHUB = "github", "GitHub"

    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="socials")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    url = models.URLField()
    label = models.CharField(max_length=40, blank=True, help_text="Shown in the vCard; defaults to the network name.")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]


class DailyStat(models.Model):
    """Privacy-friendly analytics: one counter per card, day and action. No IPs, cookies or IDs."""

    class Kind(models.TextChoices):
        VIEW = "view", "Card views"
        HEAR = "hear", "Tap to hear me"
        VCF = "vcf", "Contact saves"
        SOCIAL = "social", "Social link clicks"
        QUESTION = "question", "Q&A plays"
        AR = "ar", "AR mode opened"
        QR = "qr", "QR downloads"

    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="stats")
    day = models.DateField(db_index=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    detail = models.CharField(max_length=20, blank=True)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["card", "day", "kind", "detail"], name="one_counter")]
