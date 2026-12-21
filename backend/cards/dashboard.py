import datetime as dt
from collections import defaultdict

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Sum
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from cards import ai
from cards.forms import CardForm, NewCardForm, QuestionFormSet, SocialFormSet, UploadForm
from cards.media import MediaError, process_photo, process_video
from cards.models import RESERVED_SLUGS, Card, DailyStat, Video, slug_validator


def own_card(request, pk):
    card = get_object_or_404(Card, pk=pk)
    if card.owner_id != request.user.id and not request.user.is_platform_admin:
        raise Http404
    return card


@login_required
def home(request):
    ent = request.user.entitlements()
    cards = request.user.cards.all()
    form = NewCardForm(request.POST or None)
    if request.method == "POST":
        if cards.count() >= ent.max_cards:
            messages.error(request, "Your plan's card limit is reached. Upgrade to add more cards.")
        elif form.is_valid():
            card = form.save(commit=False)
            card.owner = request.user
            card.email = request.user.email
            card.save()
            messages.success(request, "Card created. Add your videos and details below.")
            return redirect("dash_card", pk=card.pk)
    return render(request, "dashboard/home.html", {"cards": cards, "form": form, "ent": ent,
                                                   "can_add": cards.count() < ent.max_cards})


@login_required
def card_edit(request, pk):
    card = own_card(request, pk)
    ent = card.owner.entitlements()
    form = CardForm(request.POST or None, instance=card, ent=ent, prefix="card")
    socials = SocialFormSet(request.POST or None, instance=card, prefix="social")
    questions = QuestionFormSet(request.POST or None, instance=card, prefix="q")
    if request.method == "POST":
        if form.is_valid() and socials.is_valid() and questions.is_valid():
            with transaction.atomic():
                form.save()
                socials.save()
                questions.save()
            messages.success(request, "Saved.")
            return redirect("dash_card", pk=card.pk)
        messages.error(request, "Please fix the highlighted fields.")
    videos = {v.kind: v for v in card.videos.all()}
    slots = [(k, label, videos.get(k)) for k, label in Video.Kind.choices]
    return render(request, "dashboard/card.html", {
        "card": card, "form": form, "socials": socials, "questions": questions, "slots": slots, "ent": ent,
        "ai_on": ai.provider() is not None and ent.ai_generation, "idle_prompt": ai.IDLE_PROMPT,
    })


@login_required
@require_POST
def upload(request, pk, kind):
    card = own_card(request, pk)
    form = UploadForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, "Choose a file to upload.")
        return redirect("dash_card", pk=card.pk)
    f = form.cleaned_data["file"]
    from django.conf import settings
    try:
        if kind == "photo":
            if f.size > 15 * 1024 * 1024:
                raise MediaError("Please use a photo under 15 MB.")
            if card.photo:
                card.photo.delete(save=False)
            card.photo.save("photo.jpg", process_photo(f))
        elif kind in Video.Kind.values:
            if f.size > settings.MAX_VIDEO_UPLOAD_MB * 1024 * 1024:
                raise MediaError(f"Please use a video under {settings.MAX_VIDEO_UPLOAD_MB} MB.")
            content, duration = process_video(f, keep_audio=kind != Video.Kind.IDLE)
            old = card.videos.filter(kind=kind).first()
            if old:
                old.file.delete(save=False)
                old.delete()
            v = Video(card=card, kind=kind, status=Video.Status.READY, duration=duration)
            v.file.save("video.mp4", content, save=False)
            v.save()
        else:
            raise Http404
    except MediaError as e:
        messages.error(request, str(e))
    else:
        messages.success(request, "Uploaded and optimised for phones.")
    return redirect(f"/dashboard/cards/{card.pk}/#media")


@login_required
@require_POST
def remove_media(request, pk, kind):
    card = own_card(request, pk)
    if kind == "photo":
        card.photo.delete(save=True)
    else:
        for v in card.videos.filter(kind=kind):
            v.file.delete(save=False)
            v.delete()
    messages.success(request, "Removed.")
    return redirect(f"/dashboard/cards/{card.pk}/#media")


@login_required
@require_POST
def delete_card(request, pk):
    card = own_card(request, pk)
    if request.POST.get("confirm") != card.slug:
        messages.error(request, "Type the card address to confirm deleting it.")
        return redirect("dash_card", pk=card.pk)
    for v in card.videos.all():
        v.file.delete(save=False)
    if card.photo:
        card.photo.delete(save=False)
    card.delete()
    messages.success(request, "Card deleted.")
    return redirect("dashboard")


@login_required
def stats(request, pk):
    card = own_card(request, pk)
    ent = card.owner.entitlements()
    days = 30
    start = timezone.localdate() - dt.timedelta(days=days - 1)
    rows = DailyStat.objects.filter(card=card, day__gte=start)
    totals = {k: 0 for k, _ in DailyStat.Kind.choices}
    for r in rows.values("kind").annotate(n=Sum("count")):
        totals[r["kind"]] = r["n"]
    daily = defaultdict(int)
    for r in rows.filter(kind="view").values("day").annotate(n=Sum("count")):
        daily[r["day"]] = r["n"]
    series = [{"day": start + dt.timedelta(days=i), "n": daily[start + dt.timedelta(days=i)]} for i in range(days)]
    peak = max([s["n"] for s in series] + [1])
    socials = rows.filter(kind="social").values("detail").annotate(n=Sum("count")).order_by("-n")
    return render(request, "dashboard/stats.html", {
        "card": card, "ent": ent, "totals": totals, "labels": dict(DailyStat.Kind.choices),
        "series": series, "peak": peak, "socials": socials, "days": days})


@login_required
def security(request):
    return render(request, "dashboard/security.html")


@require_GET
def slug_check(request):
    slug = request.GET.get("slug", "").strip().lower()
    try:
        slug_validator(slug)
        ok = slug not in RESERVED_SLUGS and not Card.objects.filter(slug=slug).exclude(
            pk=request.GET.get("card") or 0).exists()
        msg = "Available" if ok else "Already taken"
    except Exception as e:
        ok, msg = False, " ".join(getattr(e, "messages", [str(e)]))
    return JsonResponse({"ok": ok, "message": msg, "url": f"me.alaahady.com/{slug}"})
