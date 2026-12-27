"""Create (or update) Alaa's showcase card at /alaa, owned by the super admin account.

    python manage.py seed_alaa [--media DIR]     DIR (default media/alaa) holds idle.mp4, greeting.mp4, answer1-4.mp4, photo.jpg
Run it again after changing the details below; it updates in place and never deletes uploads.
"""
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from accounts.models import User
from cards.models import Card, SocialLink, Video

PROFILE = {
    "full_name": "Alaa Abdulhady",
    "title": "Author | Founder & Business/Strategy Consultant | Operation Analyst (Emerging Analytical Solutions)",
    "company": "Advanced Management Solutions (AMS)",
    "phone": "+15192005565",
    "email": "alaa@amsol.ca",
    "website": "https://alaahady.com",
    "bio": "Author, founder of Advanced Management Solutions, business and strategy consultant. Academy: https://academy.amsol.ca",
    "brand_color": "#5cffc8",
    "backdrop_color": "#d9d9d9",
    "key_threshold": 70,
    "feet_at": 0.985,
}
SOCIALS = [
    ("linkedin", "https://www.linkedin.com/in/alaa-hady", "LinkedIn"),
    ("website", "https://alaahady.com", "Website"),
    ("website", "https://academy.amsol.ca", "Academy"),
    ("instagram", "https://www.instagram.com/alaa.hady/", "Instagram"),
    ("youtube", "https://youtube.com/@amsollutions", "YouTube"),
]


class Command(BaseCommand):
    help = "Create or update the /alaa showcase card."

    def add_arguments(self, parser):
        here = Path(settings.BASE_DIR)
        seeds = [here / "seed" / "alaa", here.parent / "media" / "alaa"]     # Docker image, then repo checkout
        default = next((p for p in seeds if (p / "idle.mp4").exists()), seeds[0])
        parser.add_argument("--media", default=str(default))

    def handle(self, *args, media, **opts):
        owner, created = User.objects.get_or_create(email=settings.SUPER_ADMIN_EMAIL,
                                                    defaults={"username": settings.SUPER_ADMIN_EMAIL})
        if created:
            owner.set_unusable_password()   # this account signs in with Google only
        if owner.plan == "free":            # the showcase gets every feature (no badge, brand colour, analytics)
            owner.plan, owner.plan_source = "pro", User.PlanSource.ADMIN
        owner.save()
        card, new = Card.objects.update_or_create(slug="alaa", defaults={"owner": owner, **PROFILE})
        if new or not card.socials.exists():
            card.socials.all().delete()
            for i, (kind, url, label) in enumerate(SOCIALS):
                SocialLink.objects.create(card=card, kind=kind, url=url, label=label, position=i)
        folder = Path(media)
        if folder.is_dir():
            photo = folder / "photo.jpg"
            if photo.exists() and not card.photo:
                with photo.open("rb") as f:
                    card.photo.save("photo.jpg", File(f))
            for kind in Video.Kind.values:
                src = folder / f"{kind}.mp4"
                if src.exists() and not card.videos.filter(kind=kind).exists():
                    v = Video(card=card, kind=kind, status=Video.Status.READY)
                    with src.open("rb") as f:
                        v.file.save("video.mp4", File(f), save=False)
                    v.save()
        self.stdout.write(self.style.SUCCESS(f"{'Created' if new else 'Updated'} {card.public_url}"))
