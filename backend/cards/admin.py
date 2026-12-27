from django.contrib import admin

from cards.models import Card, DailyStat, Question, SocialLink, Video


class VideoInline(admin.TabularInline):
    model = Video
    extra = 0
    readonly_fields = ("status", "duration", "created")


class SocialInline(admin.TabularInline):
    model = SocialLink
    extra = 0


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 0


@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = ("slug", "full_name", "owner", "published", "updated")
    list_filter = ("published",)
    search_fields = ("slug", "full_name", "owner__email")
    inlines = [VideoInline, SocialInline, QuestionInline]
    raw_id_fields = ("owner",)


@admin.register(DailyStat)
class DailyStatAdmin(admin.ModelAdmin):
    list_display = ("day", "card", "kind", "detail", "count")
    list_filter = ("kind", "day")
