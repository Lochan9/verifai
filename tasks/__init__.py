# tasks/__init__.py
# This file ensures tasks are discoverable by Celery
# Tasks are registered via the @celery_app.task decorator in their respective modules

# Import the task to ensure it's registered when the package is imported
# This helps with autodiscovery
try:
    from tasks.process_invoice import process_invoice_task
    __all__ = ['process_invoice_task']
except ImportError:
    __all__ = []
