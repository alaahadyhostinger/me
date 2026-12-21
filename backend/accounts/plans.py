"""Plans and what each one allows. Every gated view asks `entitlements(user)`."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Entitlements:
    plan: str
    max_cards: int
    max_questions: int
    custom_color: bool
    analytics: bool
    remove_badge: bool
    ai_generation: bool


PLANS = {
    "free": dict(max_cards=1, max_questions=2, custom_color=False, analytics=False, remove_badge=False,
                 ai_generation=False),
    "pro": dict(max_cards=1, max_questions=4, custom_color=True, analytics=True, remove_badge=True,
                ai_generation=True),
    "team": dict(max_cards=10, max_questions=4, custom_color=True, analytics=True, remove_badge=True,
                 ai_generation=True),
}

PRICING = [   # shown on the landing page; Stripe holds the real prices
    {"id": "free", "name": "Free", "price": "$0", "period": "", "features": [
        "1 hologram card", "Idle + greeting video", "2 Q&A answers", "vCard, QR code, AR mode"]},
    {"id": "pro", "name": "Pro", "price": "$9", "period": "/month", "features": [
        "Everything in Free", "4 Q&A answers", "Your brand colour", "View & tap analytics",
        "No 'Made with' badge", "AI video generation (when enabled)"]},
    {"id": "team", "name": "Team", "price": "$39", "period": "/month", "features": [
        "Everything in Pro", "Up to 10 cards", "One bill for the team"]},
]


def entitlements(user) -> Entitlements:
    plan = getattr(user, "plan", "free") if user and user.is_authenticated else "free"
    base = dict(PLANS.get(plan, PLANS["free"]))
    if getattr(user, "max_cards_override", None) is not None:
        base["max_cards"] = user.max_cards_override
    if getattr(user, "max_questions_override", None) is not None:
        base["max_questions"] = min(4, user.max_questions_override)
    if getattr(user, "is_platform_admin", False):
        base.update(max_cards=max(base["max_cards"], 50), max_questions=4, custom_color=True,
                    analytics=True, remove_badge=True, ai_generation=True)
    return Entitlements(plan=plan, **base)
