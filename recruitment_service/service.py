"""In-process implementation of the workbench's recruiting bridge protocol."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import threading

from playwright.sync_api import Error as BrowserError, TimeoutError as BrowserTimeout

from . import chat, listings
from .browser import RecruitingBrowser, SITES
from .receipts import Materials, Receipt, read_receipt
from .requests import attachment


class RecruitmentService:
    def __init__(self, root: Path, channel: str):
        self.root = root
        self.channel = channel
        self.browser = RecruitingBrowser(root / "recruitment" / "browser-profile", channel)
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="recruiting-browser")
        self._lock = threading.Lock()
        self._closed = False

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            cleanup = self._worker.submit(self.browser.close)
        try:
            cleanup.result()
        finally:
            self._worker.shutdown()

    def require_login(self, platform: str) -> dict:
        endpoint = "status" if platform == "boss" else f"platforms/{platform}/status"
        status = self.call("GET", endpoint)
        if not status["logged_in"]:
            raise ValueError("请点击「打开登录浏览器」，完成登录和平台验证后再检查登录状态")
        return status

    def call(self, method: str, endpoint: str, data: dict | None = None):
        if method == "GET" and endpoint.startswith("receipts/"):
            return read_receipt(self.root, endpoint.removeprefix("receipts/"))
        with self._lock:
            if self._closed:
                raise ValueError("招聘浏览器已关闭，请重新启动工作台")
            request = self._worker.submit(self._dispatch, method, endpoint, data or {})
        try:
            return request.result()
        except BrowserTimeout as exc:
            raise ValueError("招聘页面加载超时，请确认登录状态、验证提示和页面内容") from exc
        except BrowserError as exc:
            raise ValueError("招聘浏览器已关闭或页面发生变化，请重新打开登录浏览器并检查") from exc

    def _dispatch(self, method: str, endpoint: str, data: dict):
        platform = "boss"
        if endpoint.startswith("platforms/"):
            _, platform, endpoint = endpoint.split("/", 2)
            if platform not in SITES or platform == "boss" or endpoint not in {"status", "open", "search"}:
                raise ValueError("内置招聘服务不支持该平台操作")
        if method == "GET" and endpoint == "status":
            return self.browser.status(platform)
        if method == "POST" and endpoint == ("login" if platform == "boss" else "open"):
            return self.browser.open(platform)
        if not self.browser.status(platform)["logged_in"]:
            raise ValueError("登录已失效，请在招聘浏览器中完成登录和验证")
        context = self.browser.context
        if method == "POST" and endpoint == "search":
            return listings.search(context, platform, data)
        page = re.fullmatch(r"favorites\?pageNumber=([1-9]\d*)", endpoint)
        if method == "GET" and page:
            return listings.favorites(context, int(page[1]))
        if method == "POST" and endpoint == "detail":
            return listings.boss_detail(context, data["url"])
        if method == "POST" and endpoint == "attachments":
            return attachment(context, self.root, data)
        if method == "POST" and endpoint == "deliver":
            return self._deliver(data)
        raise ValueError("不支持该招聘操作")

    def _deliver(self, data: dict) -> dict:
        job = Materials.load(self.root, data, "boss")
        receipt = Receipt(self.root, job.operation, "boss")
        try:
            chat.deliver(self.browser.context, job, receipt)
        except ValueError as exc:
            receipt.mark(error=str(exc))
        except BrowserError:
            # Do not include the browser's raw call log, local paths or the conversation in application logs.
            message = ("岗位或沟通入口没有加载，请检查登录状态和岗位是否仍开放"
                       if receipt.data["before_send"] else "浏览器操作中断，发送结果待核实，请查看会话并避免重发")
            receipt.mark(error=message)
        return receipt.data
