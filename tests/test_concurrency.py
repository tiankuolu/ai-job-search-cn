import threading
import time
from pathlib import Path

import pytest

from jobsearch_agents.delivery.concurrency import TaskExecutor


def test_task_executor_starts_every_submitted_task_at_once():
    # 任务在屏障处会合：出现任何排队时屏障等待超时
    parties = 64
    barrier = threading.Barrier(parties, timeout=10)
    executor = TaskExecutor("test")
    futures = [executor.submit(barrier.wait) for _ in range(parties)]
    assert sorted(future.result() for future in futures) == list(range(parties))
    executor.shutdown(wait=True)


def test_task_executor_reports_failure_and_refuses_tasks_after_shutdown():
    def fail():
        raise KeyError("missing")

    executor = TaskExecutor("test")
    with pytest.raises(KeyError, match="missing"):
        executor.submit(fail).result()
    executor.shutdown(wait=True)
    with pytest.raises(RuntimeError, match="shutdown"):
        executor.submit(print)


def test_task_executor_shutdown_waits_for_running_tasks(tmp_path: Path):
    marker = tmp_path / "finished"

    def work():
        time.sleep(0.2)
        marker.write_text("done", encoding="utf-8")

    executor = TaskExecutor("test")
    executor.submit(work)
    executor.shutdown(wait=True)
    assert marker.read_text(encoding="utf-8") == "done"
