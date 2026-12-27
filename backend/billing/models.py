from django.conf import settings
from django.db import models


class Payment(models.Model):
    """One row per paid invoice, written by the Stripe webhook (income in the admin panel)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="payments")
    stripe_invoice_id = models.CharField(max_length=80, unique=True)
    amount = models.PositiveIntegerField(help_text="In cents")
    currency = models.CharField(max_length=3, default="cad")
    plan = models.CharField(max_length=10, blank=True)
    status = models.CharField(max_length=20, default="paid")
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]

    @property
    def amount_display(self):
        return f"{self.amount / 100:,.2f} {self.currency.upper()}"
