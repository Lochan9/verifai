# tasks/celery_app.py
from celery import Celery
from config import settings
import logging

logger = logging.getLogger(__name__)

# Initialize Celery
celery_app = Celery(
    "verifai",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND
)

# Celery configuration
celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=settings.PROCESSING_TIMEOUT_SECONDS,
    task_soft_time_limit=settings.PROCESSING_TIMEOUT_SECONDS - 30,
    worker_prefetch_multiplier=4,
    worker_max_tasks_per_child=1000,
)

# Explicitly import tasks to ensure they're registered
# This must happen after celery_app is created but before autodiscover
try:
    import tasks.process_invoice  # This will register the task via @celery_app.task decorator
    logger.info("Task module imported: process_invoice")
except ImportError as e:
    logger.warning(f"Could not import task module: {e}")

# Auto-discover tasks as backup
celery_app.autodiscover_tasks(['tasks'], force=True)