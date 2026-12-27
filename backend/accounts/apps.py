from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "accounts"

    def ready(self):
        from accounts import adapter  # noqa: F401  (connects the sign-in signal)
