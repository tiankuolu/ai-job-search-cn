"""BOSS first contact. Check job identity again before every irreversible UI action."""
from __future__ import annotations

from contextlib import suppress
import hashlib
from time import monotonic
from urllib.parse import urlsplit

from playwright.sync_api import BrowserContext, Error, Locator, Page

from .browser import check_page, navigate, normalized, temporary_tab, trusted
from .listings import COMPANY, TITLE, text
from .pdf import exact, try_direct
from .receipts import Materials, Receipt


BUTTON = "a.btn-startchat:visible, a.op-btn-chat:visible"
EDITOR = (":is(#chat-input[contenteditable]:not([contenteditable=false]),textarea#chat-input,textarea.input-area,"
          "textarea[placeholder='请简短描述您的问题'],.chat-input [contenteditable=true],.chat-conversation textarea):visible")
IMAGE = ("[aria-label='发送图片'] input[type=file], .btn-sendimg input[type=file], "
         "input[type=file][accept*='image/gif'][accept*='image/jpeg']")
OWN = "li.message-item.item-myself"
PREVIEW = ":is(.image-preview,.img-preview,.upload-preview):visible"
STABLE_IMAGE_MS = 3000
SEND_TIMEOUT_MS = 22_000
HISTORY_WAIT_MS = 2_500


def validate_detail(page: Page, job: Materials) -> Locator:
    check_page(page, expected_path=urlsplit(job.url).path)
    heading = page.locator(TITLE).first
    heading.wait_for()
    if normalized(heading.inner_text()) != normalized(job.title):
        raise ValueError("当前岗位名称与确认的简历不同，未开始沟通")
    company = text(page, COMPANY)
    if company and job.company and normalized(company) != normalized(job.company):
        raise ValueError("页面公司名称与所选岗位不一致，请在工作台核对")
    button = page.locator(BUTTON)
    button.first.wait_for()
    if button.count() != 1:
        raise ValueError("无法唯一确认该岗位的沟通入口")
    action = button.inner_text().strip()
    if action == "继续沟通":
        raise ValueError("已有会话，跳过重复投递")
    if action != "立即沟通":
        raise ValueError("岗位未开放或未显示可用的沟通入口")
    return button


def open_chat(origin: Page, button: Locator, popups: list[Page], job: Materials) -> Page:
    # Only a popup triggered by this job or its original tab can become the target.
    origin.on("popup", popups.append)
    button.click(timeout=6_000)
    deadline = monotonic() + 25
    follow_after = monotonic() + 4
    followed = confirmed = False
    while monotonic() < deadline:
        candidates = [p for p in [*popups, origin] if not p.is_closed()]
        if not candidates:
            break
        for page in candidates:
            if page.url == "about:blank":
                continue
            check_page(page)
            if urlsplit(page.url).path not in {urlsplit(job.url).path, "/web/geek/chat"}:
                raise ValueError("沟通入口跳转到其他页面，请人工检查")
            confirmation = page.locator(".greet-boss-dialog:visible .greet-boss-footer a.sure-btn:visible")
            if not confirmation.count():
                stay = exact(page, "留在此页")
                if stay.count() == 1:
                    box = stay.locator("xpath=ancestor::*[not(self::body or self::html) and .//*[normalize-space(.)='继续沟通']][1]")
                    confirmation = exact(box, "继续沟通")
            if not confirmed and confirmation.count() == 1 and confirmation.inner_text().strip() == "继续沟通":
                confirmed = True
                confirmation.click(timeout=3_000)
                continue
            editor = page.locator(EDITOR)
            if editor.count() == 1 and editor.is_editable(timeout=1_000):
                if page.locator(IMAGE).count() or exact(page, "发简历").count():
                    return page
                if page is not origin or urlsplit(page.url).path == "/web/geek/chat":
                    return page
        if (not followed and monotonic() > follow_after and candidates == [origin]
                and urlsplit(origin.url).path == urlsplit(job.url).path and button.count() == 1
                and button.inner_text().strip() == "继续沟通"):
            followed = True
            close = origin.locator(".dialog-container:visible i.icon-close:visible, .greet-boss-dialog:visible i.icon-close:visible")
            if close.count() == 1:
                close.click()
            button.click(timeout=3_000)
        candidates[0].wait_for_timeout(160)
    raise ValueError("未能确认聊天编辑器，未继续发送，请核实会话")


def check_conversation(page: Page, job: Materials) -> None:
    check_page(page)
    path = urlsplit(page.url).path
    wanted = urlsplit(job.url).path
    if path not in {wanted, "/web/geek/chat"}:
        raise ValueError("当前页面不是选中的岗位或 BOSS 聊天页")
    if page.locator(EDITOR).count() != 1:
        raise ValueError("聊天窗口已关闭或出现了多个编辑器")
    # Exclude chat messages: a pasted company, job title, or link is not proof of identity.
    matches = page.evaluate(r"""([path,company,title,inDetail]) => {
      const visible = e => e.getClientRects().length && !e.closest('.chat-record,.im-list,.message-item,.chat-input');
      const norm = x => x.normalize('NFKC').replace(/\s/g,'');
      const panels = [...document.querySelectorAll('.chat-conversation,.chat-main')]
        .filter(p=>p.getClientRects().length && p.querySelector('#chat-input, textarea, [contenteditable=true]'));
      const inner = panels.filter(p=>!panels.some(q=>p!==q && p.contains(q)));
      if(inner.length!==1) return inDetail && !inner.length;
      const panel=inner[0];
      const jobs=[...panel.querySelectorAll("a[href*='/job_detail/']")].filter(visible);
      if (jobs.length) return jobs.every(a=>a.origin===location.origin && a.pathname===path);
      const displayed=[...panel.querySelectorAll('.position-name')].filter(visible);
      if (displayed.some(e=>norm(e.innerText)!==norm(title))) return false;
      if (inDetail) return true;
      const words = new Set([...panel.querySelectorAll('div,span,a,h1,h2,h3,p,b,strong')]
        .filter(visible).flatMap(e=>[...e.childNodes].filter(n=>n.nodeType===Node.TEXT_NODE)
        .map(n=>norm(n.textContent))));
      return Boolean(company && title && words.has(norm(company)) && words.has(norm(title)));
    }""", [wanted, job.company, job.title, path == wanted])
    if not matches:
        raise ValueError("无法核实聊天窗口对应的公司和岗位，已停止发送")


def image_input(page: Page) -> Locator:
    for frame in page.frames:
        if frame != page.main_frame and not trusted(frame.url, "boss"):
            continue
        field = frame.locator(IMAGE)
        if field.count() > 1:
            raise ValueError("出现多个图片控件，请核对会话")
        if field.count() == 1:
            return field
    raise ValueError("当前聊天窗口没有可核实的图片上传控件")


def own_messages(page: Page, greeting: str = "") -> dict:
    return page.evaluate(r"""([selector, greeting]) => {
      const root = document.querySelector('.chat-message .im-list,.chat-record .im-list')
                   || document.querySelector('.chat-record,.chat-conversation');
      if (!root) return {missing:true};
      const mine = [...root.querySelectorAll(selector)];
      const images = mine.filter(e=>e.querySelector('.message-content :is(img,[class*=image-content],'
          +'[class*=message-image],[class*=message-img],[class*=picture],[style*=background-image])'));
      const texts = mine.filter(e=>e.querySelector('.text-content')?.textContent.trim()===greeting);
      const item = (greeting ? texts : images).at(-1);
      const classes = item ? [item, ...item.querySelectorAll('*')].map(e=>e.className).join(' ') : '';
      const status = item?.querySelector('.message-status')?.textContent || '';
      return {count:mine.length, images:images.length, texts:texts.length,
        failed:/upload-fail|upload-error|send-fail|send-error|message-fail|\bfail(ed)?\b|\berror\b/i.test(classes)
            || /上传失败|发送失败|重新发送|点击重试/.test(status),
        pending:/uploading|sending|upload-progress|send-progress/i.test(classes) || /上传中|发送中/.test(status)};
    }""", [OWN, greeting])


def wait_for_message(page: Page, job: Materials, *, greeting: bool):
    deadline = monotonic() + SEND_TIMEOUT_MS / 1000
    preview_clicked = False
    stable_since = None
    while monotonic() < deadline:
        check_conversation(page, job)
        state = own_messages(page, job.greeting if greeting else "")
        if state.get("missing") or state["failed"]:
            raise ValueError("聊天记录不可用或显示发送失败，请人工核实")
        count = state["texts" if greeting else "images"]
        if count > 1:
            raise ValueError("发现多条同类消息，无法唯一核实此次发送")
        if count == 1 and not state["pending"]:
            stable_since = stable_since or monotonic()
            if (monotonic() - stable_since) * 1000 >= (600 if greeting else STABLE_IMAGE_MS):
                return
        else:
            stable_since = None
        if not greeting and not count and not preview_clicked:
            preview = page.locator(PREVIEW)
            send = preview.get_by_role("button", name="发送", exact=True)
            if preview.count() == 1 and preview.locator("img:visible").count() == 1 and send.count() == 1:
                check_conversation(page, job)
                preview_clicked = True
                send.click(timeout=2_500)
        page.wait_for_timeout(200)
    raise ValueError("发送后没有收到明确回执，请人工核实聊天记录")


def send_materials(page: Page, job: Materials, receipt: Receipt) -> None:
    def check():
        check_conversation(page, job)

    page.locator(".chat-record, .chat-conversation").first.wait_for(state="attached")
    # Give the platform time to restore message history and an optional automatic greeting.
    page.wait_for_timeout(HISTORY_WAIT_MS)
    check()
    if own_messages(page)["count"]:
        raise ValueError("会话已有本人消息，请核对历史记录及平台自动打招呼设置")
    if not try_direct(page, job, receipt, check):
        field = image_input(page)
        check()
        if own_messages(page)["count"] or page.locator(PREVIEW).count():
            raise ValueError("聊天内容或图片预览已变化，已暂停")
        receipt.mark(image_attempted=True, image_sha256=hashlib.sha256(job.image).hexdigest())
        field.set_input_files({"name": "简历.png", "mimeType": "image/png", "buffer": job.image})
        wait_for_message(page, job, greeting=False)
        receipt.mark(image_sent=True)
    check()
    if page.locator(OWN + " .text-content").count():
        raise ValueError("窗口已出现本人文字消息，暂停发送打招呼语")
    editor = page.locator(EDITOR)
    if editor.evaluate("el=>(el.value || el.innerText || '').trim()"):
        raise ValueError("消息框内已有草稿，请人工核对")
    editor.fill(job.greeting)
    button = page.locator("div.send-message:visible, button.btn-send:visible, button[type=send]:visible")
    if not button.count():
        button = page.locator(".chat-conversation, .chat-record").get_by_role("button", name="发送", exact=True)
    if button.count() != 1:
        raise ValueError("没有唯一匹配的发送按钮")
    check()
    if editor.evaluate("el=>(el.value || el.innerText || '').trim()") != job.greeting:
        raise ValueError("打招呼语已经变化，未点击发送")
    receipt.mark(greeting_attempted=True)
    button.click(timeout=4_000)
    wait_for_message(page, job, greeting=True)
    receipt.mark(greeting_sent=True)


def deliver(context: BrowserContext, job: Materials, receipt: Receipt):
    with temporary_tab(context) as detail:
        navigate(detail, job.url)
        button = validate_detail(detail, job)
        popups: list[Page] = []
        try:
            # Some accounts send a platform greeting on first contact. From here on, never blindly retry.
            receipt.mark(before_send=False, contact_attempted=True)
            chat = open_chat(detail, button, popups, job)
            send_materials(chat, job, receipt)
        finally:
            for popup in popups:
                with suppress(Error):
                    popup.close()
