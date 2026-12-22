"""Optional AI video generation, behind a small adapter so providers can be swapped.

Nothing is generated unless AI_VIDEO_PROVIDER is set and the user's plan allows it. A provider
receives the card's photo (and a voice memo for talking clips) and returns an MP4, which then goes
through the same ffmpeg step as an upload.
"""
from dataclasses import dataclass

from django.conf import settings


@dataclass
class GenerationRequest:
    kind: str            # "idle" | "greeting" | "answer1".."answer4"
    prompt: str
    photo_path: str
    audio_path: str | None = None


class NotConfigured(Exception):
    pass


class Provider:
    name = "base"

    def submit(self, req: GenerationRequest) -> str:      # returns a job id
        raise NotImplementedError

    def fetch(self, job_id: str) -> bytes | None:          # MP4 bytes once ready, else None
        raise NotImplementedError


class HiggsfieldProvider(Provider):
    """Placeholder: wire to Higgsfield's API (Seedance image-to-video + lip-sync) once a key exists."""
    name = "higgsfield"

    def __init__(self):
        if not settings.HIGGSFIELD_API_KEY:
            raise NotConfigured("HIGGSFIELD_API_KEY is not set.")

    def submit(self, req):
        raise NotConfigured("The Higgsfield integration isn't implemented yet.")

    def fetch(self, job_id):
        raise NotConfigured("The Higgsfield integration isn't implemented yet.")


PROVIDERS = {"higgsfield": HiggsfieldProvider}

IDLE_PROMPT = ("10-second vertical 9:16 full-body video, head to toe, plain solid light gray background, fixed "
               "head-on camera, mouth closed, smart-casual outfit; natural idle motion: slight look around, small "
               "wave, briefly crossing arms; the last frame matches the first exactly so it loops seamlessly.")


def provider() -> Provider | None:
    cls = PROVIDERS.get(settings.AI_VIDEO_PROVIDER)
    if not cls:
        return None
    try:
        return cls()
    except NotConfigured:
        return None
