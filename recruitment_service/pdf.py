"""BOSS attachment manager and direct PDF confirmation. Never delete a user's files."""
from __future__ import annotations

import hashlib
import re
from collections.abc import Callable

from playwright.sync_api import Locator, Page, TimeoutError as BrowserTimeout

from .browser import check_page, navigate, temporary_tab
from .listings import BOSS
from .receipts import Materials, Receipt


RESUME = "/web/geek/resume"
DIALOG = ".boss-dialog.choose-resume-dialog:visible"
SENT = re.compile(r"您的附件简历.*已发送给|已向对方发送.*简历|已发送附件简历")
ROWS = ".resume-attachment .annex-item"
CONFIRM_TIMEOUT_MS = 15_000


def exact(scope: Page | Locator, name: str) -> Locator:
    return scope.get_by_text(name, exact=True).filter(visible=True)


def inventory(page: Page) -> tuple[dict[str, str], int]:
    navigate(page, BOSS + RESUME)
    section = page.locator(".resume-attachment")
    section.locator(".resume-type-title").first.wait_for()
    section.get_by_text(re.compile(r"\d+\s*/\s*\d+")).first.wait_for(state="attached")
    check_page(page, expected_path=RESUME)
    count = re.search(r"(\d+)\s*/\s*(\d+)", section.inner_text())
    if not count:
        raise ValueError("无法核实 BOSS 附件栏容量")
    present, capacity = map(int, count.groups())
    items = {}
    for entry in page.locator(ROWS).all():
        name = entry.locator(".annex-content [title]").first.get_attribute("title")
        if not name or name in items:
            raise ValueError("附件栏有重名文件或未显示完整文件名")
        items[name] = entry.inner_text()
    if len(items) != present or not 0 <= present <= capacity or not capacity:
        raise ValueError("附件栏数量不一致，请手动核对")
    return items, capacity


def upload(page: Page, filename: str, data: bytes) -> str:
    check_page(page, expected_path=RESUME)
    page.locator(".resume-attachment .sider-title-operate").hover()
    exact(page, "上传简历").click()
    with page.expect_file_chooser() as chooser:
        page.locator("a:visible").filter(has_text="上传附件简历").last.click()
    check_page(page, expected_path=RESUME)
    chooser.value.set_files({"name": filename, "mimeType": "application/pdf", "buffer": data})
    exact(page, "附件名称：" + filename).wait_for()
    check_page(page, expected_path=RESUME)
    exact(page, "确定添加").click()
    page.locator(ROWS).filter(has=exact(page, filename)).wait_for(timeout=30_000)
    items, _ = inventory(page)
    if filename not in items:
        raise ValueError("无法核实新上传的 PDF，请检查 BOSS 附件栏")
    return items[filename]


def blocked(trigger: Locator) -> bool:
    return trigger.evaluate(r"""el => {
      const denied = /双方回复后可用|双方沟通后可用|对方回复后可用|对方回复后才可|双方互相回复后/;
      for (let p=el, i=0; p && i<4; i++,p=p.parentElement) {
        if (p.matches('.disabled,[aria-disabled=true],[disabled]') ||
            getComputedStyle(p).cursor === 'not-allowed' ||
            [...p.attributes].some(a=>denied.test(a.value)) ||
            ['::before','::after'].some(s=>denied.test(getComputedStyle(p,s).content))) return true;
      }
      return [...document.querySelectorAll('[role=tooltip],.tooltip,.tooltip-inner,.tip,span,div')]
          .some(n=>n.childElementCount < 3 && n.getClientRects().length && denied.test(n.innerText || ''));
    }""")


def send_button(page: Page) -> Locator | None:
    candidates = exact(page, "发简历")
    if not candidates.count():
        return None
    if candidates.count() != 1 or candidates.evaluate("el=>!!el.closest('.chat-record,.message-item')"):
        raise ValueError("无法唯一确认发简历入口")
    if not candidates.is_enabled() or blocked(candidates):
        return None
    candidates.hover(timeout=3_000)
    page.wait_for_timeout(900)
    return None if blocked(candidates) else candidates


def choose(page: Page, button: Locator, filename: str) -> Locator:
    button.click()
    dialog = page.locator(DIALOG)
    dialog.wait_for(timeout=6_000)
    entry = dialog.locator("li.list-item").filter(has=exact(page, filename))
    if entry.count() != 1:
        raise ValueError("未唯一找到该岗位的 PDF，已停止发送")
    entry.locator(".resume-name").click()
    return dialog


def confirm(page: Page, dialog: Locator, filename: str, check: Callable, before_click: Callable) -> None:
    selected = dialog.locator("li.list-item.selected")
    if selected.count() != 1 or selected.filter(has=exact(page, filename)).count() != 1:
        raise ValueError("所选附件与该岗位的 PDF 不一致")
    button = dialog.locator("button.btn-confirm:not(.disabled)")
    button.wait_for()
    receipts = page.locator(".chat-record li.item-system").filter(has_text=SENT)
    before = receipts.count()
    check()
    before_click()
    button.click(timeout=4_000)
    receipts.nth(before).wait_for(timeout=CONFIRM_TIMEOUT_MS)
    check()


def try_direct(page: Page, materials: Materials, receipt: Receipt, check: Callable) -> bool:
    """False means confirmed unavailability before any PDF send attempt."""
    if materials.pdf is None or send_button(page) is None:
        return False
    filename = materials.attachment_name
    with temporary_tab(page.context) as admin:
        items, capacity = inventory(admin)
        if len(items) >= capacity:
            return False
        if filename in items:
            raise ValueError("附件栏中已有同名 PDF，请手动核对")
        check()
        receipt.mark(upload_attempted=True)
        upload(admin, filename, materials.pdf)
        receipt.mark(uploaded=True)
    check()
    button = send_button(page)
    if button is None:
        return False
    try:
        dialog = choose(page, button, filename)
    except BrowserTimeout:
        if not page.locator(DIALOG).count() and button.count() == 1 and blocked(button):
            return False
        raise
    digest = hashlib.sha256(materials.pdf).hexdigest()
    confirm(page, dialog, filename, check,
            lambda: receipt.mark(pdf_attempted=True, resume_sha256=digest))
    receipt.mark(pdf_sent=True)
    return True
