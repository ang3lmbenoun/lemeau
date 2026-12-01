from __future__ import annotations

from celery import Celery

from app.config import settings

celery_app = Celery("lemeau", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    include=["app.tasks"],
    beat_schedule={
        "work-runs": {"task": "lemeau.work_runs", "schedule": 5.0},
        "poll-triggers": {"task": "lemeau.poll_triggers", "schedule": 30.0},
        "notify-failures": {"task": "lemeau.notify_failures", "schedule": 30.0},
    },
)


@celery_app.task(name="lemeau.ping")
def ping() -> str:
    return "pong"
