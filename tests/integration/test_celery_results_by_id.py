import gc
import logging
import time
from uuid import uuid4

import pytest
import structlog
from celery.contrib.testing.worker import start_worker

from tr_shared.celery import create_celery_app, log_context

pytestmark = pytest.mark.integration

QUEUE = "svc_tasks"
WAIT_SECONDS = 10


class ReportRejectedError(Exception):
    pass


@pytest.fixture
def app(monkeypatch, redis_url, clean_logging):
    monkeypatch.setenv("CELERY_RESULT_BACKEND", redis_url)
    app = create_celery_app(
        service_name="svc",
        broker_url="memory://",
        default_queue=QUEUE,
        log_level="INFO",
        log_format="json",
        result_backend=redis_url,
        extra_config={"broker_transport_options": {"polling_interval": 0.05}},
    )

    @app.task(name="svc.succeed", shared=False)
    def succeed():
        return {"rows": 3}

    @app.task(name="svc.fail", shared=False)
    def fail():
        raise ReportRejectedError("bad report")

    return app


@pytest.fixture
def clean_logging():
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    root.handlers.clear()
    structlog.reset_defaults()
    log_context._logging_config.clear()
    log_context._baseline.clear()
    try:
        yield
    finally:
        root.handlers.clear()
        root.handlers.extend(saved_handlers)
        root.setLevel(saved_level)
        structlog.reset_defaults()
        structlog.contextvars.clear_contextvars()


@pytest.fixture
def worker(app):
    with start_worker(
        app, perform_ping_check=False, pool="solo", loglevel="CRITICAL", queues=[QUEUE]
    ):
        yield


def _finished(app, task_id):
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        result = app.AsyncResult(task_id)
        if result.ready():
            return result
        time.sleep(0.05)
    raise AssertionError(f"task {task_id} did not finish in {WAIT_SECONDS}s")


def test_success_and_failure_are_readable_by_id(app, worker):
    succeeded = _finished(app, app.send_task("svc.succeed").id)
    failed = _finished(app, app.send_task("svc.fail").id)

    assert (succeeded.state, succeeded.result) == ("SUCCESS", {"rows": 3})
    assert failed.state == "FAILURE"
    assert type(failed.result) is ReportRejectedError
    assert str(failed.result) == "bad report"


def test_progress_is_readable_by_id(app):
    task_id = str(uuid4())

    app.tasks["svc.succeed"].update_state(task_id=task_id, state="PROGRESS", meta={"progress": 50})

    assert app.AsyncResult(task_id).state == "PROGRESS"
    assert app.AsyncResult(task_id).info == {"progress": 50}


def test_an_unknown_id_is_pending(app):
    assert app.AsyncResult(str(uuid4())).state == "PENDING"


def test_sending_tasks_opens_no_pubsub_connection(app):
    for _ in range(50):
        app.send_task("svc.succeed")
    gc.collect()

    assert app.backend.result_consumer._pubsub is None
