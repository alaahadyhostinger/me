from django.contrib import admin

from billing.models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("created", "user", "plan", "amount_display", "status", "stripe_invoice_id")
    list_filter = ("plan", "status")
    search_fields = ("user__email", "stripe_invoice_id")

    def has_add_permission(self, request):
        return False
