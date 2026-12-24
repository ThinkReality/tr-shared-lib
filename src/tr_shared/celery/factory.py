"""
Shared Celery app factory — eliminates the 45-111 lines of duplicated
Celery configuration found in every service's celery_app.py.

Usage in any service (~10 lines instead of 45-111)::

    from celery.schedules import crontab
    from tr_shared.celery import create_celery_app
    from app.core.config import get_settings

    settings = get_settings()
    celery_app = create_celery_app(
        service_name=settings.SERVICE_NAME,
        broker_url=settings.CELERY_BROKER_URL,
        default_queue="media_tasks",   # must appear in the worker's -Q list
        task_namespace="media",        # the prefix real task names already use
        task_modules=["app.tasks"],
        log_level=settings.LOG_LEVEL,
        log_format=settings.LOG_FORMAT,
        beat_schedule={
            "daily-cleanup": {
                "task": "app.tasks.cleanup.run",
                "schedule": crontab(hour=2, minute=0),
            },
        },
    )
"""

import re
import socket

from celery import Celery
from celery.signals import worker_process_init

from tr_shared.celery.log_context import connect_log_context
from tr_shared.db.session import dispose_engines_after_fork

# A queue name is a wire value. Two production defects came from treating it as a
# label: `SERVICE_NAME="Media Service"` produced the queue `Media Service_tasks`,
# and tr-realty-data-hub produced `tr-realty-data-hub_tasks` — both named by a
# route that therefore matched nothing and drained nowhere.
#
# The charset is measured, not chosen: of the 26 distinct queue names in live use
# across the fleet on 2026-09-01, 25 match this pattern. The one that does not is
# the phantom queue above. Whitespace alone was too narrow — it catches the first
# defect and passes the second.
_QUEUE_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


def _validate_name(value: str, *, field: str) -> str:
    if not isinstance(value, str) or not _QUEUE_NAME.match(value):
        raise ValueError(
            f"{field}={value!r} is not a valid Celery name. Expected "
            f"{_QUEUE_NAME.pattern} (lowercase, digits, underscores). A name with a "
            f"space or hyphen is silently unroutable: it becomes a queue no worker "
            f"subscribes to, and tasks sent there are accepted and never run. "
            f"Pass an explicit literal — never derive this from SERVICE_NAME, which "
            f"Railway sets to a human-readable display label."
        )
    return value


# Kernel-level dead-peer detection for a connection blocked in BRPOP.
#
# kombu already sets redis-py's `health_check_interval` (default 25s), and it
# does not help here: redis-py pings *before issuing a command* on a pooled
# connection, and a worker spends nearly all its time already blocked inside
# BRPOP, where no command is pending. Nothing in userspace notices the peer
# going away — the read simply never returns and no exception is raised, so
# `broker_connection_retry`, which only fires on a raised error, never runs.
#
# tr-api-gateway lost its broker connection at 2026-08-29 02:52 UTC this way.
# Its control channel (separate pub/sub socket) reconnected normally, so
# `inspect()` kept answering and every probe reported a healthy worker, while
# beat published 2/min into a queue nobody drained for 2.6 days.
#
# Linux defaults TCP_KEEPIDLE to 7200s, so `socket_keepalive` alone is nearly
# inert; these options are what make detection take ~90s instead of ~2h.
# Constant names differ by platform — macOS has no TCP_KEEPIDLE — so each is
# looked up rather than assumed, and an absent one is simply skipped.
_KEEPALIVE_TUNING = (("TCP_KEEPIDLE", 60), ("TCP_KEEPINTVL", 10), ("TCP_KEEPCNT", 3))

TCP_KEEPALIVE_OPTIONS = {
    option: value
    for name, value in _KEEPALIVE_TUNING
    if (option := getattr(socket, name, None)) is not None
}

BROKER_TRANSPORT_OPTIONS = {
    "socket_keepalive": True,
    "socket_keepalive_options": TCP_KEEPALIVE_OPTIONS,
}

READ_BY_ID_BACKEND = "tr_shared.celery.result_backend:ReadByIdRedisBackend"


def _dispose_inherited_engines(**_kwargs: object) -> None:
    dispose_engines_after_fork()


def create_celery_app(
    service_name: str,
    broker_url: str,
    default_queue: str,
    task_namespace: str | None = None,
    task_modules: list[str] | None = None,
    beat_schedule: dict | None = None,
    task_time_limit: int = 600,
    task_soft_time_limit: int = 540,
    worker_prefetch_multiplier: int = 1,
    task_annotations: dict | None = None,
    dead_letter_queue: str | None = None,
    extra_config: dict | None = None,
    *,
    log_level: str,
    log_format: str,
    result_backend: str | None = None,
) -> Celery:
    """
    Create a pre-configured Celery application.

    Args:
        service_name: Unique service identifier. Used as the Celery app name only —
            deliberately NOT used to derive queues or routes. It comes from
            ``SERVICE_NAME``, which Railway sets to a display label.
        broker_url: Redis URL for the Celery broker (DB 1).
        default_queue: Queue for tasks matching no route and declaring no
            ``queue=``. **Required, and it must appear in this service's worker
            ``-Q`` list.** Left to Celery's built-in default it is the literal
            string ``celery``, which is shared by every service on the fleet-wide
            broker DB — another service's worker then consumes the task and
            discards it as unregistered, silently on both ends.
        task_namespace: Prefix real task names already use (``media`` for
            ``media.snapshot_daily_storage``). When given, ``{namespace}.*`` routes
            to ``default_queue``. When omitted, **no default route is emitted at
            all** — a service whose tasks span several prefixes routes them itself.
            An inert route is worse than no route: it looks configured and is not.
        task_modules: List of module paths for auto-discovery.
        beat_schedule: Periodic task schedule dict.
        task_time_limit: Hard time limit per task in seconds.
        task_soft_time_limit: Soft time limit (SoftTimeLimitExceeded raised).
        worker_prefetch_multiplier: How many tasks a worker prefetches.
        task_annotations: Per-task overrides (e.g., disable time limits).
        dead_letter_queue: Optional queue name for tasks that exhaust retries.
        extra_config: Additional Celery config to merge in.
        log_level: Level for the worker and beat logs. Required: without it a worker
            would start with Celery's own unstructured logging.
        log_format: ``json`` or ``text``. Required, for the same reason.
        result_backend: Redis URL for task results (DB 2). Pass it only when the
            service reads results by id with ``AsyncResult(id)``; ``.get()``,
            ``.then()`` and ``group()`` then raise. Omitted, results are off.
    """
    _validate_name(default_queue, field="default_queue")
    if task_namespace is not None:
        _validate_name(task_namespace, field="task_namespace")

    app = Celery(service_name, broker=broker_url, backend=result_backend)
    if result_backend is None:
        app.backend_cls = "disabled://"
    else:
        app.loader.override_backends = {
            "redis": READ_BY_ID_BACKEND,
            "rediss": READ_BY_ID_BACKEND,
        }
    connect_log_context(service_name=service_name, log_level=log_level, log_format=log_format)

    # Every prefork child starts with an empty connection pool — the engines it inherited
    # from the worker parent may hold sockets the parent is still using. The uid makes a
    # second factory call in one process a no-op rather than a second receiver.
    worker_process_init.connect(
        _dispose_inherited_engines, weak=False, dispatch_uid="tr_shared.dispose_engines"
    )

    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        broker_connection_retry_on_startup=True,
        broker_transport_options=dict(BROKER_TRANSPORT_OPTIONS),
        # The result backend is a second connection with its own settings, and
        # its own corpse in the same incident. `redis_*` keys configure it;
        # `broker_transport_options` does not reach it.
        redis_socket_keepalive=True,
        redis_retry_on_timeout=True,
        redis_backend_health_check_interval=30,
        task_time_limit=task_time_limit,
        task_soft_time_limit=task_soft_time_limit,
        worker_prefetch_multiplier=worker_prefetch_multiplier,
        worker_disable_rate_limits=False,
        result_expires=None if result_backend is None else 3600,
        task_default_queue=default_queue,
        # No route at all when no namespace is given. The previous default derived
        # both pattern and queue from `service_name`, so a display-label
        # SERVICE_NAME produced a rule matching no task and naming a queue nobody
        # drained — configured-looking and inert. Guard:
        # `tr_shared.testing.celery_topology.assert_every_route_matches_a_task`.
        task_routes=(
            {f"{task_namespace}.*": {"queue": default_queue}} if task_namespace is not None else {}
        ),
    )

    if task_modules:
        app.conf.include = task_modules

    if beat_schedule:
        app.conf.beat_schedule = beat_schedule

    if task_annotations:
        app.conf.task_annotations = task_annotations

    if dead_letter_queue:
        app.conf.task_default_dead_letter_queue = dead_letter_queue

    if extra_config:
        # `broker_transport_options` is merged, never replaced. `conf.update`
        # would swap the whole dict, so a caller adding one unrelated option
        # (a visibility timeout, say) would silently drop the keepalive
        # settings above and reopen the failure they exist to prevent.
        overrides = dict(extra_config)
        caller_transport = overrides.pop("broker_transport_options", None)
        if caller_transport:
            app.conf.broker_transport_options = {
                **BROKER_TRANSPORT_OPTIONS,
                **caller_transport,
            }
        app.conf.update(overrides)

    return app
