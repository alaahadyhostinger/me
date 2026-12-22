import datetime as dt

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db.models import Count, Sum
from django.utils import timezone

from accounts.models import ActivityLog, AltchaUse, FeatureFlag, User


def _log(request, users, action, detail=""):
    ActivityLog.objects.bulk_create([ActivityLog(actor=request.user, target=u, action=action, detail=detail)
                                     for u in users])


def set_plan_action(plan):
    def act(modeladmin, request, queryset):
        queryset.update(plan=plan, plan_source=User.PlanSource.ADMIN if plan != "free" else User.PlanSource.DEFAULT)
        _log(request, queryset, "plan.set", plan)
        messages.success(request, f"{queryset.count()} user(s) moved to {plan}.")
    act.__name__ = f"set_plan_{plan}"
    act.short_description = f"Set plan: {plan.title()}"
    return act


@admin.action(description="Suspend (sign out, hide cards)")
def suspend(modeladmin, request, queryset):
    queryset.exclude(pk=request.user.pk).update(suspended=True, is_active=False)
    _log(request, queryset, "user.suspended")


@admin.action(description="Unsuspend")
def unsuspend(modeladmin, request, queryset):
    queryset.update(suspended=False, is_active=True)
    _log(request, queryset, "user.unsuspended")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("email", "plan", "plan_source", "role", "card_count", "suspended", "date_joined", "last_login")
    list_filter = ("plan", "plan_source", "role", "suspended", "is_staff")
    search_fields = ("email", "first_name", "last_name")
    ordering = ("-date_joined",)
    actions = [set_plan_action("free"), set_plan_action("pro"), set_plan_action("team"), suspend, unsuspend]
    readonly_fields = ("stripe_customer_id", "stripe_subscription_id", "admin_from_env", "last_login", "date_joined")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Plan and limits", {"fields": ("plan", "plan_source", "max_cards_override", "max_questions_override")}),
        ("Status", {"fields": ("suspended", "is_active", "role", "is_staff", "is_superuser", "admin_from_env")}),
        ("Billing", {"fields": ("stripe_customer_id", "stripe_subscription_id")}),
        ("Notes", {"fields": ("admin_note",)}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_cards=Count("cards"))

    @admin.display(description="Cards", ordering="_cards")
    def card_count(self, obj):
        return obj._cards

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change and form.changed_data:
            safe = [f for f in form.changed_data if f not in {"password", "admin_note"}]
            ActivityLog.objects.create(actor=request.user, target=obj, action="user.edited", detail=", ".join(safe))


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("created", "action", "target", "actor", "detail")
    list_filter = ("action",)
    search_fields = ("target__email", "action", "detail")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(FeatureFlag)
class FeatureFlagAdmin(admin.ModelAdmin):
    list_display = ("key", "enabled", "description")
    list_editable = ("enabled",)


admin.site.register(AltchaUse)


def overview():
    from billing.models import Payment
    from cards.models import Card, DailyStat
    now = timezone.now()
    month = now - dt.timedelta(days=30)
    income = Payment.objects.filter(created__gte=month).aggregate(s=Sum("amount"))["s"] or 0
    stats = dict(DailyStat.objects.filter(day__gte=month.date()).values_list("kind").annotate(n=Sum("count")))
    plans = dict(User.objects.values_list("plan").annotate(n=Count("id")))
    return {"overview": {
        "users": User.objects.count(), "new_users": User.objects.filter(date_joined__gte=month).count(),
        "suspended": User.objects.filter(suspended=True).count(),
        "cards": Card.objects.count(), "published": Card.objects.filter(published=True).count(),
        "plans": [(p, plans.get(p, 0)) for p in ("free", "pro", "team")],
        "income_30d": f"{income / 100:,.2f}", "payments_30d": Payment.objects.filter(created__gte=month).count(),
        "views_30d": stats.get("view", 0), "saves_30d": stats.get("vcf", 0), "plays_30d": stats.get("hear", 0),
        "activity": ActivityLog.objects.select_related("target", "actor")[:8],
        "flags": FeatureFlag.objects.all(),
    }}


_index = admin.site.index


def index(request, extra_context=None):
    return _index(request, {**overview(), **(extra_context or {})})


admin.site.index = index
admin.site.index_template = "admin/overview_index.html"
