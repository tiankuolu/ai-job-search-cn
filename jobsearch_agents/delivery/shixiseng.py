"""Single-slot Shixiseng delivery. All browser work runs on URLJobImporter's thread."""
from contextlib import suppress

import pymupdf
import json
import re
from urllib.parse import urlsplit

from playwright.sync_api import Error as BrowserError
from playwright.sync_api import TimeoutError as BrowserTimeout

from .filenames import native_path

from .attachments import digest, latest_package, normalized, prepare_pdf


def listing(url):
    p = urlsplit(url or "")
    if p.scheme == "https" and p.netloc.lower() in {"www.shixiseng.com", "shixiseng.com"}:
        m = re.fullmatch(r"/intern/(inn_[\w-]+)/?", p.path)
        return m[1] if m else None


def target(page, job):
    key = listing(job["url"])
    if not key or listing(page.url) != key:
        raise ValueError("实习僧岗位链接已跳转，请核实登录状态及岗位编号")
    title = normalized(job["title"])
    if not title or title not in normalized(page.title() + page.locator("body").inner_text()[:350]):
        raise ValueError("实习僧页面与岗位名称不符，请核对岗位")


def label(page, value):
    return page.get_by_text(value, exact=True).filter(visible=True).first


def applied(page):
    return page.get_by_text("已投递", exact=True).first.is_visible()


def open_listing(page, job):
    page.goto(job["url"], wait_until="commit", timeout=45000)
    try:
        page.get_by_text(re.compile(r"^\s*(投个简历|已投递|已截止|已下线|当前职位已下线)\s*$")).first.wait_for()
    except BrowserError as exc:
        raise ValueError(f"实习僧未显示投递入口：{page.title()[:65]}，{page.locator('body').inner_text()[:90]}") from exc
    target(page, job)
    if applied(page):
        return True
    if not label(page, "投个简历").is_visible():
        raise ValueError("实习僧岗位未开放")
    return False


def dialog(page):
    label(page, "投个简历").click()
    try:
        label(page, "确认投递").wait_for()
    except BrowserError as exc:
        notices = page.locator("[role=dialog]:visible, .el-message-box:visible, .el-dialog:visible, .modal:visible, .popup:visible, .dialog:visible")
        text = " ".join(notices.all_inner_texts())
        if not text:
            text = " ".join(line for line in page.locator("body").inner_text().splitlines()
                            if re.search(r"请先|未完善|英文简历|投递次数|暂无法|暂不能|暂不支持|已达上限|扫码投递", line))
        if text:
            raise ValueError("实习僧未进入确认步骤，页面提示：" + " ".join(text.split())[:160]) from exc
        raise
    label(page, "附件简历").wait_for()


def editor(page, attachment):
    # Scope the link to its own row, never select by the ordinal of a resume.
    row = label(page, "附件简历" if attachment else "在线简历")
    change = row.locator("xpath=ancestor::*[.//*[normalize-space(.)='修改']][1]").get_by_text("修改", exact=True).first
    with page.expect_popup() as popup:
        change.click()
    tab = popup.value
    tab.set_default_timeout(15000)
    tab.wait_for_url("https://resume.shixiseng.com/resume/**")
    return tab


def upload(tab, pdf, name, email):
    label(tab, "基础信息").click()
    label(tab, name).wait_for()
    label(tab, email).wait_for()
    label(tab, "上传").click()
    label(tab, "请选择中英文附件").wait_for()
    label(tab, "中文").click()
    with tab.expect_file_chooser() as chooser:
        tab.get_by_role("button", name="确 定", exact=True).click()
        if label(tab, "附件简历（中）").count():
            tab.get_by_text("中文简历已存在", exact=False).first.wait_for()
            tab.get_by_role("button", name="确定", exact=True).click()
    chooser.value.set_files(str(native_path(pdf)))
    label(tab, "上传成功").wait_for(timeout=45000)


def check_attachment(tab, sha):
    # 浏览器取消下载时，可能没有产生下载事件，也可能收到失败回执。
    label(tab, "删除").wait_for()
    try:
        with tab.expect_download(timeout=30000) as event:
            label(tab, "下载").click()
    except BrowserTimeout as exc:
        raise ValueError("实习僧附件下载未完成，无法核对文件，已停止投递") from exc
    download = event.value
    try:
        if download.failure():
            raise ValueError("实习僧附件下载未完成，无法核对文件，已停止投递")
        if digest(download.path()) != sha:
            raise ValueError("实习僧回下载的附件与最新版 PDF 不一致，已停止投递")
    finally:
        with suppress(BrowserError):
            download.delete()


def select_attachment(page):
    choice = label(page, "附件简历").locator(
        "xpath=ancestor::*[.//*[contains(normalize-space(.),'中文：100%')]][1]")
    choice.get_by_text("中文：100%", exact=True).click()
    # The site uses a blue tick image instead of a native radio. Fail closed
    # if both rows have identical indicators or the attachment tick is grey.
    tick = choice.locator("img:visible").last
    pix = pymupdf.Pixmap(tick.screenshot(timeout=4000))
    data = pix.samples
    if pix.width > 64 or pix.height > 64 or pix.n < 3 or sum(
        data[i+2] > data[i] + 40 and data[i+2] > 155
        for i in range(0, len(data), pix.n)
    ) < 10:
        raise ValueError("无法确认附件简历已勾选，停止投递")


def unique(service, job, package):
    service.require_unsent_job(job)
    key = listing(job["url"])
    with service.connect() as db:
        related = [j for (data,) in db.execute("SELECT data FROM jobs")
                   if listing((j := json.loads(data)).get("url")) == key]
    ids = {j["id"] for j in related}
    if any(j.get("manual_sent_at") for j in related) or any(
        (p["job_id"] in ids or listing(p.get("url")) == key)
        and p["status"] in {"sending", "sent", "needs_verification"} for p in service.list("packages")
    ):
        raise ValueError("该实习僧岗位已有投递或待核实记录")
    current = latest_package(service, job)
    if (current["id"] != package["id"] or current.get("editor_revision") != package.get("editor_revision")
            or current.get("pdf_sha256") != package.get("pdf_sha256") or current.get("resume_dirty")
            or current["status"] != "ready" or current.get("preview_only")):
        raise ValueError("请先导出并选择该岗位最新版 PDF")


def run(service, record, package, verify=False):
    from .service import now
    job = service.get("jobs", package["job_id"])
    key = listing(job.get("url"))
    if not key or listing(package.get("url")) != key:
        raise ValueError("实习僧岗位和简历链接不匹配")
    if verify and package["status"] != "needs_verification":
        raise ValueError("仅可核实待确认的申请")
    if not verify:
        unique(service, job, package)
    importer = service.url_importer

    def progress(text):
        service.update_task(record, current_job_id=job["id"], progress=f"实习僧 · {job['company']} · {text}")

    def confirmed(existing):
        receipt = {"submitted": True, "listing": key, "already_applied": existing}
        if not existing:
            receipt["resume_sha256"] = sha
        package.update(platform="shixiseng", status="sent", receipt=receipt, sent_at=now())
        service.save("packages", package["id"], package)
        service.record_delivery(package)
        return receipt

    progress("检查岗位及投递记录")
    page = importer.browser_page().context.new_page()
    page.set_default_timeout(15000)
    try:
        name_match = re.search(r"(?m)^- 姓名[：:]\s*(\S+)", (service.ctx.profile_dir / "candidate.md").read_text(encoding="utf-8"))
        if not name_match:
            raise ValueError("请核对个人档案姓名")
        existing = open_listing(page, job)
        progress("核对登录账号")
        try:
            label(page, name_match[1]).wait_for()
        except BrowserError as exc:
            if label(page, "登录/注册").is_visible():
                login_page = importer.browser_page()
                login_page.goto(job["url"], wait_until="domcontentloaded", timeout=45000)
                login_page.bring_to_front()
                label(login_page, "登录/注册").click()
                raise ValueError("实习僧专用浏览器尚未登录，请在打开的窗口扫码") from exc
            raise ValueError(f"请核对实习僧登录账号：{page.locator('body').inner_text()[:90]}") from exc
        if existing:
            return confirmed(True)
        if verify:
            raise ValueError("尚未看到已投递记录，保留待核实状态，不会重发")
        pdf, name = prepare_pdf(service, job, package)
        sha = digest(pdf)
        profile = (service.ctx.profile_dir / "candidate.md").read_text(encoding="utf-8")
        email = re.search(r"(?m)^- 邮箱[：:]\s*(\S+)", profile)[1]
        progress("打开简历选择框")
        dialog(page)
        progress("上传最新版中文 PDF")
        tab = editor(page, False)
        try:
            upload(tab, pdf, name, email)
        finally:
            tab.close()
        existing = open_listing(page, job)
        label(page, name).wait_for()
        if existing:
            return confirmed(True)
        dialog(page)
        progress("回下载并逐字节核对平台附件")
        tab = editor(page, True)
        try:
            check_attachment(tab, sha)
        finally:
            tab.close()
        select_attachment(page)
        target(page, job)
        if applied(page):
            return confirmed(True)
        progress("核实版本并提交")
        with service.lock:
            current_job = service.get("jobs", job["id"])
            unique(service, current_job, package)
            if listing(current_job["url"]) != key or digest(prepare_pdf(service, current_job, package)[0]) != sha:
                raise ValueError("最新版或岗位已变化，取消提交")
            package.update(status="needs_verification", attempted_at=now(), uploaded_sha256=sha)
            service.save("packages", package["id"], package)
        label(page, "确认投递").click()
        page.get_by_text(re.compile(r"^\s*(已投递|投递成功)\s*$")).first.wait_for(timeout=25000)
        target(page, job)
        return confirmed(False)
    except BrowserError as exc:
        if package.get("status") == "needs_verification":
            raise ValueError("实习僧提交结果待核实，请点击核实发送结果，勿重复投递") from exc
        import traceback
        frame = next((f for f in reversed(traceback.extract_tb(exc.__traceback__)) if f.filename == __file__), None)
        step = frame.line if frame else "页面检查"
        reason = str(exc).splitlines()[0].split(" at https://")[0][:100]
        raise ValueError(f"{record.get('progress')}未完成：{step} ({reason})") from exc
    finally:
        if not page.is_closed():
            page.close()


def handle(service, record, package, verify=False):
    if (package.get("platform") == "shixiseng" or listing(package.get("url"))
            or listing(service.get("jobs", package["job_id"]).get("url"))):
        return service.url_importer.executor.submit(run, service, record, package, verify).result()
