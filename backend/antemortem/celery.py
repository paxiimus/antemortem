import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "antemortem.settings")
app = Celery("antemortem")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "daily-sweep": {"task": "core.tasks.sweep", "schedule": crontab(hour=6, minute=0)},
    "daily-letters": {"task": "core.tasks.deliver_letters", "schedule": crontab(hour=6, minute=15)},
    "daily-disk-check": {"task": "core.tasks.disk_check", "schedule": crontab(hour=6, minute=30)},
}
