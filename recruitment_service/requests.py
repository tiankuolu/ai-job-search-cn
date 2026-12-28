"""Explicit, reviewed BOSS attachment requests for existing conversations."""
from __future__ import annotations

import base64
import re
from pathlib import Path

from playwright.sync_api import BrowserContext, Error, Locator, Page

from .browser import check_page, navigate, temporary_tab
from .listings import BOSS
from .pdf import RESUME, ROWS, SENT, choose, confirm, exact, inventory, send_button, upload
from .receipts import read_asset


CHAT = "/web/geek/chat"
CONTACT = ".user-list .friend-content"
REQUEST = re.compile(
    r"我想要一份您的附件简历|(?:发|提供|给|传|投递|补充|提交|方便).{0,20}"
    r"(?:附件简历|简历附件|PDF.{0,3}简历|简历.{0,3}PDF)|附件简历.{0,10}(?:发我|发一下|发一份)", re.I)
CLOSED = re.compile("已拒绝|已失效|已撤回|已过期|职位已关闭")


def who(contact: Locator) -> str:
    return " ".join(contact.locator(".title-box").inner_text().split())


def open_inbox(page: Page):
    navigate(page, BOSS + CHAT)
    page.locator(CONTACT).first.wait_for()


def inspect(page: Page, identity: str) -> dict:
    matches = [row for row in page.locator(CONTACT).all() if who(row) == identity]
    if len(matches) != 1 or not identity:
        raise ValueError("联系人不唯一或已变化")
    name = matches[0].locator(".name-text").first.inner_text().strip()
    matches[0].click()
    panel = page.locator(".chat-conversation:visible")
    panel.locator(".base-info").filter(has_text=name).wait_for()
    panel.locator(".position-name").wait_for()
    history = panel.locator(".chat-record")
    history.locator("li.message-item").first.wait_for()
    page.wait_for_timeout(450)
    check_page(page, expected_path=CHAT)
    if who(page.locator(CONTACT + ".selected")) != identity:
        raise ValueError("当前会话已变化")
    state = "none"
    if history.locator("li.item-system,li.item-myself").filter(has_text=SENT).count():
        state = "sent"
    elif history.locator("li.item-friend").filter(has_text=REQUEST).count() and not CLOSED.search(history.inner_text()):
        state = "pending"
    return dict(contact=identity, name=name, title=panel.locator(".position-name").inner_text().strip(),
                header=" ".join(panel.locator(".base-info").inner_text().split()), state=state)


def scan(page: Page) -> dict:
    open_inbox(page)
    contacts = page.locator(CONTACT).all()
    candidates = set()
    for contact in contacts:
        last = contact.locator(".last-msg").first
        if (not contact.locator(".message-status").count() or
                (last.count() and (REQUEST.search(last.inner_text()) or SENT.search(last.inner_text())))):
            candidates.add(who(contact))
    found, errors = [], []
    for identity in sorted(candidates):
        check_page(page, expected_path=CHAT)
        try:
            item = inspect(page, identity)
            if item["state"] != "none":
                found.append(item)
        except (Error, ValueError):
            errors.append(identity)
    return {"requests": found, "errors": errors, "scanned": len(contacts)}


def validate_request(page: Page, request: dict) -> None:
    open_inbox(page)
    actual = inspect(page, request["contact"])
    if actual["state"] != "pending" or any(request.get(k) != v for k, v in actual.items()):
        raise ValueError("附件请求、联系人或岗位已变化")
    check_contact(page, request)


def check_contact(page: Page, request: dict) -> None:
    check_page(page, expected_path=CHAT)
    account = page.locator(".user-nav .nav-figure").first.inner_text().strip()
    title = page.locator(".chat-conversation:visible .position-name").inner_text().strip()
    if (not account or account != request["account"] or title != request["title"]
            or who(page.locator(CONTACT + ".selected")) != request["contact"]):
        raise ValueError("登录账号、岗位或当前会话不一致")


def attachment(context: BrowserContext, root: Path, request: dict) -> dict:
    action = request.get("action")
    with temporary_tab(context) as page:
        if action == "scan":
            return scan(page)
        files, capacity = inventory(page)
        if action == "files":
            return {"files": files, "capacity": capacity}
        filename = request.get("filename", "")
        if not filename.lower().endswith(".pdf") or Path(filename).name != filename or "/" in filename or "\\" in filename:
            raise ValueError("附件名称无效")
        if action == "upload":
            if request.get("remove") or len(files) >= capacity or filename in files:
                raise ValueError("请手动整理 BOSS 附件栏，内置服务不会替换或删除已有文件")
            payload = read_asset(root, request["path"], request["sha"], "pdf")
            with temporary_tab(context) as inbox:
                validate_request(inbox, request)
            return {"stamp": upload(page, filename, payload)}
        if filename not in files or files[filename] != request.get("stamp"):
            raise ValueError("附件记录已经变化")
        if action == "backup":
            row = page.locator(ROWS).filter(has=exact(page, filename))
            row.hover()
            row.locator(".annex-item-operate").hover()
            check_page(page, expected_path=RESUME)
            with page.expect_download() as info:
                row.locator("a.load-btn").click()
            download = info.value
            try:
                target = download.path()
                if not target or target.stat().st_size > 20 * 1024 * 1024:
                    raise ValueError("无法核验下载的附件")
                return {"pdf": base64.b64encode(target.read_bytes()).decode("ascii")}
            finally:
                download.delete()
        if action == "send":
            try:
                validate_request(page, request)
                button = send_button(page)
                if button is None:
                    return {"skipped": "当前会话不允许发送附件"}
                dialog = choose(page, button, filename)
                if page.locator(".chat-record li.item-system").filter(has_text=SENT).count():
                    return {"skipped": "已发送附件"}
            except (ValueError, Error):
                return {"skipped": "会话、账号或附件选择待核对，尚未发送"}
            confirm(page, dialog, filename, lambda: check_contact(page, request), lambda: None)
            return {"sent": True}
        raise ValueError("不支持该附件操作")
