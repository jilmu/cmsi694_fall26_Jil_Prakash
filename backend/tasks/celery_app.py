"""Celery application configuration with Redis broker."""
from celery import Celery
from celery.schedules import crontab

from config import settings

celery_app = Celery(
    "visapath",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["tasks.scheduled"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_track_started=True,
    result_expires=3600,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=100,

    beat_schedule={
        "full-scrape-nightly": {
            "task": "tasks.scheduled.full_scrape",
            "schedule": crontab(hour=2, minute=0),
        },
        "staleness-check-hourly": {
            "task": "tasks.scheduled.staleness_check",
            "schedule": crontab(minute=0),
        },
        "re-embedding-weekly": {
            "task": "tasks.scheduled.re_embedding",
            "schedule": crontab(hour=3, minute=0, day_of_week=0),
        },
        "fx-rate-refresh-daily": {
            "task": "tasks.scheduled.fx_rate_refresh",
            "schedule": crontab(hour=1, minute=0),
        },
        "health-monitor": {
            "task": "tasks.scheduled.health_monitor",
            "schedule": crontab(minute="*/15"),
        },
    },

    task_routes={
        "tasks.scheduled.full_scrape": {"queue": "scraping"},
        "tasks.scheduled.re_embedding": {"queue": "embeddings"},
        "tasks.scheduled.change_detection": {"queue": "scraping"},
        "tasks.scheduled.staleness_check": {"queue": "maintenance"},
        "tasks.scheduled.fx_rate_refresh": {"queue": "maintenance"},
        "tasks.scheduled.health_monitor": {"queue": "maintenance"},
    },
)
