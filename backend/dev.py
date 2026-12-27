"""Local dev server: python dev.py  (DEBUG on, SQLite, console email, http://127.0.0.1:8766)."""
import os
import sys

os.environ.setdefault("DJANGO_DEBUG", "1")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from django.core.management import execute_from_command_line  # noqa: E402

execute_from_command_line(["manage.py", "runserver", "127.0.0.1:8766", *sys.argv[1:]])
