"""Follow up explicit BOSS attachment requests separately from PNG delivery."""
import base64
import hashlib
import re
import unicodedata
from pathlib import Path
from threading import Event

import httpx
import pymupdf
from pathvalidate import sanitize_filename

from .boss_favorites import boss_job_id
from .filenames import formal_pdf_filename
from .resume import export_resume_pdf

EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", re.ASCII)


def normalized(value):
    return "".join(unicodedata.normalize("NFKC", value).split()).casefold()


def match_job(jobs, request):
    matches = []
    for job in jobs:
        if not boss_job_id(job.get("url") or "") or normalized(job["title"]) != normalized(request["title"]):
            continue
        company = job.get("company", "").strip()
        header = request["header"].removeprefix(request["name"]).strip()
        if company and (header == company or header.startswith(company + " ")):
            matches.append(job)
    if len(matches) != 1:
        raise ValueError("公司和岗位未唯一匹配")
    return matches[0]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare_pdf(service, job, package):
    if (package["status"] not in {"sent", "ready"} or package.get("resume_dirty") or package.get("preview_only")
            or package.get("editor_revision", 0) != package.get("exported_revision", 0)):
        raise ValueError("最新版尚未确认导出，请先检查简历")
    for key in ("company", "title"):
        if normalized(package[key]) != normalized(job[key]):
            raise ValueError("简历与当前岗位不一致")
    source = service.resume_source(package)
    original = Path(package["pdf"])
    if digest(source) != package.get("html_sha256") or digest(original) != package.get("pdf_sha256"):
        raise ValueError("简历文件校验失败，请重新导出")
    profile = (service.ctx.profile_dir / "candidate.md").read_text(encoding="utf-8")
    name = re.search(r"(?m)^- 姓名[：:]\s*(\S+)", profile)
    email = re.search(r"(?m)^- 邮箱[：:]\s*(\S+)", profile)
    filename = formal_pdf_filename(job["title"], profile)
    if not name or not email or not EMAIL.fullmatch(email[1]):
        raise ValueError("请核对个人档案中的姓名和邮箱")
    with pymupdf.open(original) as doc:
        text = doc[0].get_text()
        if len(doc) != 1 or name[1] not in text or normalized(job["title"]) not in normalized(text):
            raise ValueError("简历页数、姓名或求职意向不匹配")
    addresses = set(EMAIL.findall(text))
    if len(addresses) != 1:
        raise ValueError("无法唯一确认简历邮箱")
    old = addresses.pop()
    html = source.read_text(encoding="utf-8").replace(old, email[1])
    folder = service.root / "attachments" / hashlib.sha256(html.encode()).hexdigest()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / filename
    if old == email[1]:
        # Keep the exact exported bytes when no contact correction is needed.
        folder = service.root / "attachments" / digest(original)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / filename
        if not target.exists() or digest(target) != digest(original):
            target.write_bytes(original.read_bytes())
    elif not target.exists():
        updated = folder / "resume.html"
        updated.write_text(html, encoding="utf-8")
        temp = folder / "render.pdf"
        export_resume_pdf(updated, temp, service.render_tools().get("browser_channel", "msedge"))
        temp.replace(target)
    with pymupdf.open(target) as doc:
        if (len(doc) != 1 or normalized(doc[0].get_text()) != normalized(text.replace(old, email[1]))
                or old != email[1] and old in str(doc[0].get_links())):
            raise ValueError("附件与确认版正文不一致，请检查导出")
    return target, name[1]


def backup_pdf(call, folder, filename, stamp):
    payload = call("backup", filename=filename, stamp=stamp)
    data = base64.b64decode(payload["pdf"], validate=True)
    if not data.startswith(b"%PDF-"):
        raise ValueError("旧附件下载失败，未清理附件栏")
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass or len(doc) == 0 or doc.is_repaired:
            raise ValueError("旧附件备份无法验证，未清理附件栏")
    sha = hashlib.sha256(data).hexdigest()
    directory = folder / "backups" / sha
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / sanitize_filename(filename, platform="Windows")
    path.write_bytes(data)
    if digest(path) != sha:
        raise ValueError("旧附件备份校验失败")
    return path


def latest_package(service, job):
    versions = [p for p in service.list("packages") if p["job_id"] == job["id"]]
    if not versions:
        raise ValueError("工作台暂无该岗位简历")
    return max(versions, key=lambda p: p["created_at"])


def require_approved(service, job, package, sha):
    current = latest_package(service, job)
    if (current["id"] != package["id"] or current.get("resume_dirty") or
            current.get("pdf_approval") != {"revision": current.get("editor_revision", 0), "sha": sha}):
        raise ValueError("待人工审核正式 PDF，请在岗位页点击「审核正式 PDF」")


def check_requests(service, record, bridge, send):
    bridge.require_login("boss")

    def call(action, **fields):
        return bridge.call("POST", "attachments", {"action": action, **fields})

    service.update_task(record, progress="正在检查 BOSS 近期会话和附件回执")
    scan = call("scan")
    results = [{"contact": who, "title": "", "message": "会话读取失败"} for who in scan["errors"]]
    jobs = service.list("jobs")
    pending = {normalized(r["title"]) for r in scan["requests"] if r["state"] == "pending"}
    folder = service.root / "attachments"
    folder.mkdir(exist_ok=True)
    # Reconcile older/manual deliveries before processing any other contact for that job.
    for item in scan["requests"]:
        if item["state"] != "sent":
            continue
        try:
            sent_job = match_job(jobs, item)
        except ValueError:
            continue
        with service.connect() as db:
            db.execute("INSERT INTO attachment_receipts VALUES (?, 'sent', '') "
                       "ON CONFLICT(key) DO UPDATE SET state='sent'", (boss_job_id(sent_job["url"]),))
    for item in scan["requests"]:
        result = {"contact": item["header"], "title": item["title"], "message": "聊天中已发过附件"}
        results.append(result)
        if item["state"] == "sent":
            continue
        if item["state"] != "pending":
            result["message"] = "请求不明确，需人工核对"
            continue
        try:
            job = match_job(jobs, item)
            if not service.claim_search_job(record, job["id"]):
                raise ValueError("岗位正在编辑，稍后再检查")
            key = boss_job_id(job["url"])
            with service.connect() as db:
                saved = db.execute("SELECT state FROM attachment_receipts WHERE key=?", (key,)).fetchone()
            if saved:
                result["message"] = "已有发送记录" if saved[0] == "sent" else "上次发送结果待核实"
                continue
            package = latest_package(service, job)
            if any(p["job_id"] == job["id"] and (p.get("receipt") or {}).get("pdf_attempted")
                   for p in service.list("packages")):
                result["message"] = "首次投递已尝试发送附件，请查看回执"
                continue
            if not package.get("pdf_approval"):
                raise ValueError("待人工审核正式 PDF，请在岗位页点击「审核正式 PDF」")
            pdf, account = prepare_pdf(service, job, package)
            sha = digest(pdf)
            require_approved(service, job, package, sha)
            item = {**item, "account": account, "filename": pdf.name}
            result["filename"] = pdf.name
            if not send:
                result["message"] = "已匹配，待发送"
                continue
            service.update_task(record, progress=f"正在复核附件 · {job['company']} · {job['title']}")
            inventory = call("files")
            files = inventory["files"]
            with service.connect() as db:
                managed = {r[0]: r[1:] for r in db.execute("SELECT name,stamp,path,sha FROM attachment_files ORDER BY rowid")}
            verified = {n: h for n, (stamp, path, h) in managed.items() if files.get(n) == stamp
                        and Path(path).is_file() and digest(Path(path)) == h}
            if pdf.name in files:
                # The displayed name and rounded size alone cannot prove which company's PDF this is.
                existing = backup_pdf(call, folder, pdf.name, files[pdf.name])
                if digest(existing) == sha:
                    verified[pdf.name] = sha
                elif digest(existing) != verified.get(pdf.name):
                    raise ValueError("同名附件与本地内容不同，请先核对")
            if verified.get(pdf.name) != sha:
                remove = ""
                if service.recruitment is not None and (pdf.name in files or len(files) >= inventory["capacity"]):
                    raise ValueError("请手动整理 BOSS 附件栏，内置服务不会替换或删除已有文件")
                if pdf.name in files:
                    remove = pdf.name
                elif service.recruitment is None and len(files) >= 3:
                    candidates = [n for n in reversed(files) if n.endswith(".pdf")
                                  and not any(title in normalized(n) for title in pending)]
                    remove = next((n for n in candidates if n in verified), "")
                    if not remove and candidates:
                        remove = candidates[0]
                    if not remove:
                        raise ValueError("附件栏已满，没有可安全轮换的已备份附件")
                    backup_pdf(call, folder, remove, files[remove])
                require_approved(service, job, package, sha)
                uploaded = call("upload", **item, path=str(pdf.resolve()), sha=sha,
                                remove=remove, stamp=files.get(remove, ""))
                if not uploaded.get("stamp"):
                    raise ValueError("上传结果待核实")
                files[pdf.name] = uploaded["stamp"]
                if digest(backup_pdf(call, folder, pdf.name, files[pdf.name])) != sha:
                    raise ValueError("上传后内容校验失败，已暂停发送")
                with service.connect() as db:
                    db.execute("DELETE FROM attachment_files WHERE name=?", (remove,))
                    db.execute("INSERT OR REPLACE INTO attachment_files VALUES (?,?,?,?)",
                               (pdf.name, files[pdf.name], str(pdf), sha))
            with service.lock:
                require_approved(service, job, package, sha)
                with service.connect() as db:
                    db.execute("INSERT INTO attachment_receipts VALUES (?, 'checking', ?)", (key, pdf.name))
                result["message"] = "发送回执待核实，已阻止自动重发"
                reply = call("send", **item, stamp=files[pdf.name])
            if reply.get("sent"):
                with service.connect() as db:
                    db.execute("UPDATE attachment_receipts SET state='sent' WHERE key=?", (key,))
                result["message"] = "附件已发送"
            elif reply.get("skipped"):
                with service.connect() as db:
                    db.execute("DELETE FROM attachment_receipts WHERE key=? AND state='checking'", (key,))
                result["message"] = reply["skipped"]
        except ValueError as error:
            result["message"] = str(error)
        except (OSError, KeyError, httpx.HTTPError, RuntimeError):
            if "回执待核实" not in result["message"]:
                result["message"] = "文件或网页操作失败，请核对附件栏与会话"
    return {"scanned": scan["scanned"], "items": results}


def monitor(service, stop: Event):
    while not stop.wait(60):
        if not service.attachment_monitor_flag.exists():
            continue
        try:
            if service.bridge().call("GET", "status").get("logged_in"):
                service.submit("boss-attachments", {"send": True})
        except (OSError, ValueError, RuntimeError, httpx.HTTPError):
            continue
        stop.wait(14 * 60)
