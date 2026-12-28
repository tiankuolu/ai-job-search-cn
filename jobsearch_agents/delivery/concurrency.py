import threading
from concurrent.futures import Future
from typing import Callable


class TaskExecutor:
    # 每提交一个任务就启动一个线程，同时执行的任务数量不设上限

    def __init__(self, thread_name_prefix: str) -> None:
        self.thread_name_prefix = thread_name_prefix
        self.lock = threading.Lock()
        self.threads: list[threading.Thread] = []
        self.stopped = False

    def submit(self, function: Callable, *args) -> Future:
        with self.lock:
            if self.stopped:
                raise RuntimeError("cannot schedule new futures after shutdown")
            self.threads = [thread for thread in self.threads if thread.is_alive()]
            future = Future()
            thread = threading.Thread(target=self.run, args=(future, function, args),
                                      name=f"{self.thread_name_prefix}-{len(self.threads) + 1}")
            self.threads.append(thread)
            thread.start()
        return future

    @staticmethod
    def run(future: Future, function: Callable, args: tuple) -> None:
        # 异常写入 Future，由提交方的完成回调处理
        try:
            future.set_result(function(*args))
        except BaseException as error:
            future.set_exception(error)

    def shutdown(self, wait: bool = True) -> None:
        with self.lock:
            self.stopped = True
            threads = list(self.threads)
            self.threads = []
        if wait:
            for thread in threads:
                thread.join()


class RenderBrowsers:
    # 无头渲染浏览器每个会话占用约 460MB 内存，同时打开的数量保留上限
    limit = 4

    def __init__(self) -> None:
        self.slots = threading.BoundedSemaphore(self.limit)
        self.lock = threading.Lock()
        self.active = 0
        self.peak = 0

    def __enter__(self) -> None:
        self.slots.acquire()
        with self.lock:
            self.active += 1
            self.peak = max(self.peak, self.active)

    def __exit__(self, *_exception) -> None:
        with self.lock:
            self.active -= 1
        self.slots.release()


RENDER_BROWSERS = RenderBrowsers()
