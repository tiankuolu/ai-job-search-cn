"""A separate, user-visible recruiting profile. All Playwright calls run on one worker."""
from __future__ import annotations

from contextlib import contextmanager, suppress
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit

from playwright.sync_api import BrowserContext, Error, Page, sync_playwright

from jobsearch_agents.delivery.filenames import native_path


SITES = {
    "boss": "www.zhipin.com",
    "liepin": "www.liepin.com",
    "nowcoder": "www.nowcoder.com",
    "shixiseng": "www.shixiseng.com",
}
SIGNED_IN = {
    "boss": "li.nav-figure:visible, .user-nav .nav-figure:visible",
    "liepin": ".header-quick-menu-username:visible",
    "nowcoder": ".nc-nav-header-avatar:visible",
    "shixiseng": ".login-status .logined .nickname:visible",
}
LISTINGS = {
    "boss": r"/job_detail/([a-zA-Z0-9_~-]+)\.html",
    "liepin": r"/job/([a-zA-Z0-9_-]+)(?:\.shtml|\.html)?/?",
    "nowcoder": r"/jobs/detail/([a-zA-Z0-9_-]+)/?",
    "shixiseng": r"/intern/(inn_[a-zA-Z0-9_-]+)/?",
}
LOGIN = (
    "li.nav-sign:visible a:visible:has-text('登录'), a.btn-login:visible:has-text('登录'), "
    ".login-dialog:visible, :text-is('登录立即与BOSS沟通'):visible, #header :text-is('登录/注册'):visible"
)
CHECK = (
    ".verify-dialog:visible, .verify-wrap:visible, .geetest_panel:visible, "
    ":text-is('请完成安全验证'):visible, :text-is('访问过于频繁'):visible, "
    ":text-is('请完成验证'):visible, :text-is('安全验证'):visible"
)


def normalized(value: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value))


def trusted(url: str, platform: str) -> bool:
    parts = urlsplit(url)
    host = SITES[platform]
    names = {host} if platform == "boss" else {host, host.removeprefix("www.")}
    return parts.scheme == "https" and parts.netloc.lower() in names and "\\" not in url


def job_id(url: str, platform: str = "boss") -> str:
    if not trusted(url, platform):
        raise ValueError("岗位链接必须是所选招聘平台的 HTTPS 详情页")
    match = re.fullmatch(LISTINGS[platform], urlsplit(url).path)
    if not match:
        raise ValueError("未识别到有效的岗位编号，请核对详情链接")
    return match[1]


def login_required(page: Page, platform: str) -> bool:
    if page.is_closed() or not trusted(page.url, platform):
        return True
    if re.search(r"/(?:web/user|login|signin|passport)(?:/|$)", urlsplit(page.url).path, re.I):
        return True
    return platform == "boss" and page.locator(LOGIN).count() > 0


def check_page(page: Page, platform: str = "boss", *, expected_path: str = "") -> None:
    if login_required(page, platform):
        raise ValueError("招聘页面跳转或登录已过期，请在招聘浏览器中检查登录状态")
    path = urlsplit(page.url).path
    if re.search(r"/(?:security-check|verify|captcha)(?:/|$)", path) or page.locator(CHECK).count():
        raise ValueError("招聘平台要求人工验证，请暂停操作，在登录浏览器中完成验证")
    if expected_path and path != expected_path:
        raise ValueError("招聘页面与所选目标不一致，已停止操作")


def navigate(page: Page, url: str, platform: str = "boss", *, same_path: bool = True) -> None:
    if not trusted(url, platform):
        raise ValueError("仅允许打开指定招聘站点的页面")
    response = page.goto(url, wait_until="domcontentloaded", timeout=35_000)
    if response is not None and response.status in {401, 403, 429}:
        raise ValueError("招聘平台限制了访问，请检查登录或人工验证提示，稍后再试")
    check_page(page, platform, expected_path=urlsplit(url).path if same_path else "")


@contextmanager
def temporary_tab(context: BrowserContext):
    page = context.new_page()
    try:
        yield page
    finally:
        with suppress(Error):
            page.close()


class RecruitingBrowser:
    def __init__(self, profile: Path, channel: str):
        if channel not in {"msedge", "chrome", "chromium"}:
            raise ValueError("请选择 Edge、Chrome 或 Chromium")
        self.profile = profile
        self.channel = channel
        self.driver = None
        self.context: BrowserContext | None = None
        self.tabs: dict[str, Page] = {}

    def _launch(self) -> BrowserContext:
        self.profile.mkdir(parents=True, exist_ok=True)
        self.driver = sync_playwright().start()
        try:
            return self.driver.chromium.launch_persistent_context(
                str(native_path(self.profile)), channel=self.channel, headless=False, locale="zh-CN",
                viewport={"width": 1360, "height": 900}, accept_downloads=True,
            )
        except Error as exc:
            self.close()
            raise ValueError("无法启动招聘浏览器。请确认浏览器已安装，且没有其他工作台占用此登录目录。") from exc

    def open(self, platform: str) -> dict:
        if self.context is not None and not self.context.pages:
            self.close()
        if self.context is None:
            self.context = self._launch()
            self.context.set_default_timeout(12_000)
        current = self.tabs.get(platform)
        if current is None or current.is_closed() or not trusted(current.url, platform):
            blank = next((p for p in self.context.pages if p.url == "about:blank" and p not in self.tabs.values()), None)
            current = blank or self.context.new_page()
            self.tabs[platform] = current
            current.goto(f"https://{SITES[platform]}/", wait_until="domcontentloaded", timeout=35_000)
        current.bring_to_front()
        return self.status(platform)

    def status(self, platform: str) -> dict:
        page = self.tabs.get(platform)
        initialized = bool(page and not page.is_closed())
        logged_in = False
        if initialized:
            with suppress(Error):
                logged_in = (not login_required(page, platform) and not page.locator(CHECK).count()
                             and page.locator(SIGNED_IN[platform]).count() > 0)
        return {"platform": platform, "initialized": initialized, "logged_in": logged_in,
                "can_submit": platform == "boss", "pdf_first": platform == "boss",
                "bridge_version": 1, "mode": "bundled"}

    def close(self):
        if self.context is not None:
            with suppress(Error):
                self.context.close()
        if self.driver is not None:
            with suppress(Error):
                self.driver.stop()
        self.context = self.driver = None
        self.tabs.clear()
