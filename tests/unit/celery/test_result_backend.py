import pytest
from celery import Celery
from celery.backends.base import DisabledBackend
from celery.backends.redis import RedisBackend
from celery.beat import Scheduler

from tr_shared.celery.factory import create_celery_app
from tr_shared.celery.result_backend import ReadByIdRedisBackend

RESULTS = "redis://127.0.0.1:1/2"


@pytest.fixture(autouse=True)
def _the_deployed_variable_is_set(monkeypatch):
    monkeypatch.setenv("CELERY_RESULT_BACKEND", RESULTS)


def make(**overrides):
    kwargs = {
        "service_name": "svc",
        "broker_url": "memory://",
        "default_queue": "svc_tasks",
        "log_level": "INFO",
        "log_format": "text",
    }
    kwargs.update(overrides)
    return create_celery_app(**kwargs)


def test_results_are_off_when_no_backend_is_passed():
    assert isinstance(make().backend, DisabledBackend)


def test_results_off_adds_no_cleanup_task_to_beat():
    scheduler = Scheduler(make(), schedule={}, lazy=True)

    scheduler.install_default_entries(scheduler.schedule)

    assert scheduler.schedule == {}


@pytest.mark.parametrize("url", [RESULTS, "rediss://127.0.0.1:1/2?ssl_cert_reqs=required"])
def test_a_redis_backend_becomes_the_read_by_id_backend(monkeypatch, url):
    monkeypatch.setenv("CELERY_RESULT_BACKEND", url)

    app = make(result_backend=url)

    assert isinstance(app.backend, ReadByIdRedisBackend)
    assert app.conf.result_expires == 3600


def test_waiting_for_a_result_is_refused():
    app = make(result_backend=RESULTS)

    with pytest.raises(NotImplementedError, match="by id"):
        app.AsyncResult("some-id").get(timeout=1)


def test_one_app_does_not_change_the_backend_of_another():
    make(result_backend=RESULTS)

    assert type(Celery("other", backend=RESULTS).backend) is RedisBackend
