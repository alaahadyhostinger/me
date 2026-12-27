"""Stripe: embedded Checkout inside the payment window, the customer portal, and the webhook."""
import json
import logging

import stripe
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from accounts.models import ActivityLog, User
from billing.models import Payment

log = logging.getLogger(__name__)


def prices():
    return {"pro": settings.STRIPE_PRICE_PRO, "team": settings.STRIPE_PRICE_TEAM}


def plan_for_price(price_id):
    return next((plan for plan, pid in prices().items() if pid and pid == price_id), None)


def configured():
    return bool(settings.STRIPE_SECRET_KEY and settings.STRIPE_PUBLISHABLE_KEY)


def client():
    return stripe.StripeClient(settings.STRIPE_SECRET_KEY)


@login_required
@require_POST
def checkout(request):
    if not configured():
        return JsonResponse({"error": "Payments aren't switched on yet."}, status=503)
    try:
        plan = json.loads(request.body or b"{}").get("plan")
    except ValueError:
        plan = None
    price = prices().get(plan)
    if not price:
        return JsonResponse({"error": "Unknown plan."}, status=400)
    user = request.user
    sc = client()
    if not user.stripe_customer_id:
        customer = sc.v1.customers.create({"email": user.email, "metadata": {"user_id": str(user.pk)}})
        user.stripe_customer_id = customer.id
        user.save(update_fields=["stripe_customer_id"])
    session = sc.v1.checkout.sessions.create({
        "mode": "subscription",
        "ui_mode": "embedded",
        "customer": user.stripe_customer_id,
        "line_items": [{"price": price, "quantity": 1}],
        "client_reference_id": str(user.pk),
        "metadata": {"plan": plan, "user_id": str(user.pk)},
        "subscription_data": {"metadata": {"plan": plan, "user_id": str(user.pk)}},
        "return_url": f"{settings.SITE_URL}/dashboard/?checkout={{CHECKOUT_SESSION_ID}}",
    })
    return JsonResponse({"clientSecret": session.client_secret})


@login_required
def portal(request):
    if not configured() or not request.user.stripe_customer_id:
        return redirect("dashboard")
    s = client().v1.billing_portal.sessions.create({
        "customer": request.user.stripe_customer_id, "return_url": f"{settings.SITE_URL}/dashboard/"})
    return redirect(s.url)


def set_plan(user, plan, subscription_id, why):
    user.plan = plan
    user.plan_source = User.PlanSource.STRIPE if plan != "free" else User.PlanSource.DEFAULT
    user.stripe_subscription_id = subscription_id or ""
    user.save(update_fields=["plan", "plan_source", "stripe_subscription_id"])
    ActivityLog.objects.create(target=user, action="plan.changed", detail=f"{plan} ({why})")


@csrf_exempt
@require_POST
def webhook(request):
    if not settings.STRIPE_WEBHOOK_SECRET:
        return HttpResponse(status=503)
    try:
        event = stripe.Webhook.construct_event(request.body, request.headers.get("Stripe-Signature", ""),
                                               settings.STRIPE_WEBHOOK_SECRET)
    except (ValueError, stripe.SignatureVerificationError):
        return HttpResponse(status=400)
    event = event.to_dict()
    obj = event["data"]["object"]
    kind = event["type"]
    user = User.objects.filter(stripe_customer_id=obj.get("customer") or "").first()
    if user is None:
        return HttpResponse(status=200)
    if kind in {"customer.subscription.created", "customer.subscription.updated"}:
        items = obj.get("items", {}).get("data", [])
        plan = plan_for_price(items[0]["price"]["id"]) if items else None
        if obj.get("status") in {"active", "trialing", "past_due"} and plan:
            if user.plan_source != User.PlanSource.ADMIN:
                set_plan(user, plan, obj.get("id"), kind)
        elif obj.get("status") in {"canceled", "unpaid", "incomplete_expired"}:
            if user.plan_source == User.PlanSource.STRIPE:
                set_plan(user, "free", "", kind)
    elif kind == "customer.subscription.deleted":
        if user.plan_source == User.PlanSource.STRIPE:
            set_plan(user, "free", "", kind)
    elif kind == "invoice.paid":
        lines = obj.get("lines", {}).get("data", [])
        price_id = (((lines[0].get("pricing") or {}).get("price_details") or {}).get("price")
                    or (lines[0].get("price") or {}).get("id")) if lines else None
        Payment.objects.get_or_create(stripe_invoice_id=obj["id"], defaults={
            "user": user, "amount": obj.get("amount_paid") or 0, "currency": obj.get("currency") or "cad",
            "plan": plan_for_price(price_id) or user.plan})
    return HttpResponse(status=200)
