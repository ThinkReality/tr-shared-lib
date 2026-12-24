from typing import Any, NoReturn

from celery.backends.redis import RedisBackend


class ReadByIdRedisBackend(RedisBackend):
    def on_task_call(self, producer: Any, task_id: str) -> None:
        return None

    def add_pending_result(
        self, result: Any, weak: bool = False, start_drainer: bool = True
    ) -> NoReturn:
        raise NotImplementedError(
            "Task results are read by id with AsyncResult(id).state and .result. "
            "Waiting with .get(), .then() or group() is not supported: it opens a "
            "Redis subscription whose replies pile up until Redis drops the connection."
        )
