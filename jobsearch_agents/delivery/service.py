from __future__ import annotations

from .supplements import generate_english_resume, generate_self_description

import hashlib
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from ..job_analysis import analysis_input_hash, analyze_job
from ..actions.common import ActionContext, RUNS_DIR
from ..config import LLMConfig
from ..model_settings import ModelSettings
from ..runtime import OpenAICompatClient
from ..runtime.trace import Trace
from .bridge import GetJobsBridge, RecruitmentBridge
from .boss_favorites import boss_job_id, favorite_job_links, same_boss_job
from .concurrency import TaskExecutor
from .storage import WorkspaceStore, delivery_root
from ..actions.analyze import render_evaluation
from .resume import MIN_FILL_PERCENT, ResumePlan, write_resume_html
from .platforms import PLATFORM_NAMES, submission_confirmed
from .editing import current_resume_draft, editor_document, edited_document, export_edited_resume, resume_document, sheet_content
from .keyword_placement import apply_keyword_placements, keyword_placements
from .ats import score_resume
from .generation import generate_resume
from .greeting import application_greeting
from ..resume_sources import source_facts
from .url_imports import URLJobImporter, boss_job_heading
from .imports import structure_job
from .filenames import filesystem_path, name_resume_assets, resume_filename
from .website_projects import generate_website_projects

BROWSER_ACTIONS = {"search", "deliver", "login", "verify", "boss-favorites", "boss-apply", "boss-attachments"}
ACTIVE_STATUSES = {"queued", "running"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def task_worker_alive(pid: int | None) -> bool:
    if not pid:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        from ctypes import WinDLL, get_last_error, wintypes

        kernel = WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if handle:
            kernel.CloseHandle(handle)
            return True
        return get_last_error() == 5
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class DeliveryService(WorkspaceStore):
    def __init__(self, ctx: ActionContext, root: Path | None = None, *, recover_tasks: bool = True,
                 recruitment_channel: str | None = None):
        super().__init__(root or delivery_root(ctx), ctx)
        self.lock = threading.RLock()
        self.other_busy = lambda: False
        self.recruitment = None
        if recruitment_channel:
            from recruitment_service import RecruitmentService
            self.recruitment = RecruitmentService(self.root, recruitment_channel)
        # An opt-in for an external browser must not follow a user into a new browser profile.
        self.attachment_monitor_flag = self.root / ("bundled-attachments.enabled" if recruitment_channel else "attachments.enabled")
        self.url_importer = URLJobImporter(self.root, self.bridge, recruitment_channel or "msedge")
        self.executor = TaskExecutor("delivery")
        if recover_tasks:
            with self.connect() as db:
                for row in db.execute("SELECT id, data FROM tasks WHERE status IN ('queued', 'running')").fetchall():
                    record = json.loads(row[1])
                    if task_worker_alive(record.get("worker_pid")):
                        continue
                    message = ("服务重新启动，字段拆解已中断，可以重新拆解"
                               if record["action"] == "structure-jd" else "服务重新启动，任务已中断；发送状态需要核实")
                    record.update(status="interrupted", error=message, ended_at=now())
                    db.execute("UPDATE tasks SET status=?, data=? WHERE id=?",
                               (record["status"], json.dumps(record, ensure_ascii=False), row[0]))

    def delete_job(self, identifier: str):
        with self.lock:
            job = self.get("jobs", identifier)
            self.require_job_available(identifier)
            if self.other_busy():
                raise ValueError("正在执行岗位任务，请等待完成")
            job["deleted_at"] = now()
            self.save("jobs", identifier, job)
            return {"id": identifier, "deleted_at": job["deleted_at"]}

    def set_manual_delivery(self, identifier: str, sent: bool):
        with self.lock:
            job = self.get("jobs", identifier)
            self.require_job_available(identifier)
            if sent:
                job.setdefault("manual_sent_at", now())
            else:
                job.pop("manual_sent_at", None)
            self.save("jobs", identifier, job)
            return {"manual_sent_at": job.get("manual_sent_at")}

    @property
    def recruitment_configured(self) -> bool:
        return self.recruitment is not None or (self.root / "settings.json").is_file()

    def bridge(self) -> RecruitmentBridge:
        if self.recruitment is not None:
            return self.recruitment
        if not self.recruitment_configured:
            raise ValueError("请使用 start-integrated.ps1 启动内置招聘服务")
        return GetJobsBridge(self.root / "settings.json")

    def render_tools(self):
        if self.recruitment is not None:
            return {"browser_channel": self.recruitment.channel}
        settings = self.root / "settings.json"
        if settings.is_file():
            return json.loads(settings.read_text(encoding="utf-8"))["tools"]
        return {}

    def snapshot(self):
        jobs = [{key: value for key, value in job.items() if key not in {"jd_text", "evaluation_report"}}
                for job in self.list("jobs")]
        return {"configured": self.recruitment_configured,
                **({"recruitment_service": "bundled"} if self.recruitment is not None else {}),
                **({"attachment_monitor": True} if self.attachment_monitor_flag.exists() else {}),
                "jobs": jobs, "packages": self.list("packages"), "tasks": self.list("tasks")}

    def task_jobs(self, record: dict) -> set[str]:
        jobs = set(record.get("job_ids", []))
        if record.get("current_job_id"):
            jobs.add(record["current_job_id"])
        for identifier in record.get("package_ids", []):
            jobs.add(self.get("packages", identifier)["job_id"])
        return jobs

    def require_job_available(self, identifier: str, owner: str | None = None):
        for task in self.list("tasks"):
            if task["status"] in ACTIVE_STATUSES and task["id"] != owner and identifier in self.task_jobs(task):
                raise ValueError("该岗位正在执行任务，请等待完成")

    def claim_search_job(self, record: dict, identifier: str) -> bool:
        with self.lock:
            if any(task["status"] in ACTIVE_STATUSES and task["id"] != record["id"]
                   and identifier in self.task_jobs(task) for task in self.list("tasks")):
                return False
            self.update_task(record, job_ids=[*record["job_ids"], identifier], current_job_id=identifier)
            return True

    def import_url(self, url: str):
        result = self.url_importer.read(url)
        if result["status"] != "ready" or result["fields"]["platform"] != "boss":
            return result
        fields = result["fields"]
        with self.lock:
            job = self.add_job({**fields, "description": result["description"],
                                "import_id": result["import_id"]}, structure_pending=True)
            if job.get("structure_pending"):
                try:
                    self.submit("structure-jd", {"job_ids": [job["id"]]})
                except (ValueError, RuntimeError):
                    # 已有任务或服务关闭时保留原文，之后可以重试拆解。
                    pass
        return {**result, "job_id": job["id"]}

    def apply_boss_url(self, record: dict, url: str, bridge: RecruitmentBridge, *, all_open: bool = False) -> dict:
        bridge.require_login("boss")
        self.update_task(record, progress="正在读取 BOSS 岗位原文…")
        detail = bridge.call("POST", "detail", {"url": url})
        if boss_job_id(detail["url"]) != boss_job_id(url):
            raise ValueError("BOSS 返回的页面与目标岗位链接不一致")
        if any("登录/注册" in line for line in detail["text"].splitlines()[:20]):
            raise ValueError("BOSS 岗位页要求重新登录，请在工作台招聘浏览器登录")
        title, status, _, actions = boss_job_heading(detail)
        if status != "招聘中":
            return {"skipped": status, "title": title}
        if "继续沟通" in actions:
            return {"skipped": "BOSS 显示已有会话，避免重复发送", "title": title}
        if "立即沟通" not in actions:
            return {"skipped": "BOSS 尚未显示可用的沟通入口", "title": title}
        jobs = self.list("jobs")
        job = next((item for item in jobs if same_boss_job(item, url)), None)
        imported = self.url_importer.read(url) if job is None else None
        if imported and imported["status"] != "ready":
            raise ValueError(imported["message"])
        with self.lock:
            jobs = self.list("jobs")
            job = next((item for item in jobs if same_boss_job(item, url)), None)
            if job is None:
                if imported is None:
                    raise ValueError("岗位已被移除，请重新导入")
                fields = imported["fields"]
                job = self.add_job({**fields, "description": imported["description"],
                                    "import_id": imported["import_id"]}, structure_pending=True)
            identifier = job["id"]
            self.require_job_available(identifier, owner=record["id"])
            self.update_task(record, job_ids=[identifier], current_job_id=identifier)
            if job["title"] != title:
                job = self.correct_boss_title(job, title)
            self.require_unsent_job(job)
        package = next((item for item in self.list("packages") if item["job_id"] == identifier), None)
        reusable = (package and package["status"] == "ready" and package.get("html")
                    and package["title"] == title and same_boss_job(package, url))
        client = OpenAICompatClient(LLMConfig(self.root)) if not all_open or not reusable else None
        if not all_open:
            self.analyze(record, [identifier], client=client)
            job = self.get("jobs", identifier)
            if not job["match"].get("eligible"):
                raise ValueError("岗位分析未确认符合投递条件，请在 JD 面板核对：" + job["match"]["reason"])
        if not reusable:
            package_id, = self.prepare(record, [identifier], client=client)
            package = self.get("packages", package_id)
        package_id = package["id"]
        self.update_task(record, package_ids=[package_id])
        revision = package.get("editor_revision", 0)
        if package.get("preview_only") or package.get("resume_dirty") or revision != package.get("exported_revision", 0):
            self.export_resume(record, [package_id], revision)
        bridge.require_login("boss")
        return {"job_id": identifier, "delivered": self.deliver(record, [package_id], boss_url=url)}

    def correct_boss_title(self, job: dict, title: str) -> dict:
        record = dict(job)
        old = job["title"]
        if old == title:
            return record
        record["title"] = title
        path = Path(job["jd_path"])
        old_heading = f"# {old} @ {job['company']}"
        new_heading = f"# {title} @ {job['company']}"
        text = self.job_text(job)
        if text.split("\n", 1)[0] == old_heading:
            record["jd_text"] = new_heading + text[len(old_heading):]
        current = path.read_text(encoding="utf-8-sig")
        if current.split("\n", 1)[0] == old_heading:
            pending = path.with_suffix(".title.pending")
            pending.write_text(new_heading + current[len(old_heading):], encoding="utf-8")
            pending.replace(path)
        if record.get("fields"):
            record["fields"] = {**record["fields"], "title": title}
        record["match"] = {key: value for key, value in record["match"].items() if key != "input_sha256"}
        self.save("jobs", record["id"], record)
        return record

    def import_boss_favorites(self, record: dict, pages: int, bridge: RecruitmentBridge) -> dict:
        imported, failures = [], []
        seen = set()
        scanned, skipped = 0, 0
        for number in range(1, pages + 1):
            self.update_task(record, progress=f"正在读取 BOSS 收藏第 {number}/{pages} 页")
            try:
                page = bridge.call("GET", f"favorites?pageNumber={number}")
                links = favorite_job_links(page, number)
            except (httpx.HTTPError, ValueError) as error:
                if isinstance(error, ValueError):
                    detail = str(error)
                elif isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 409:
                    detail = "招聘浏览器中的 BOSS 登录已失效，或招聘浏览器正在执行其他任务，请检查后重试"
                else:
                    detail = "招聘浏览器未返回收藏列表，请在工作台打开的浏览器中检查 BOSS 登录状态"
                if not scanned:
                    raise ValueError(detail) from error
                failures.append({"page": number, "message": detail})
                break
            scanned += 1
            if not links:
                break
            for index, (identifier, url) in enumerate(links.items(), start=1):
                jobs = self.list("jobs")
                if identifier in seen or any(same_boss_job(job, url) for job in jobs):
                    seen.add(identifier)
                    skipped += 1
                    continue
                seen.add(identifier)
                self.update_task(record, progress=f"正在读取第 {number}/{pages} 页岗位详情（{index}/{len(links)}）")
                try:
                    result = self.url_importer.read(url)
                    if result["status"] != "ready":
                        failures.append({"page": number, "message": result["message"]})
                        return {"imported": imported, "skipped": skipped, "pages_scanned": scanned, "failures": failures}
                    fields = result["fields"]
                    with self.lock:
                        if any(same_boss_job(job, url, fields) for job in self.list("jobs")):
                            skipped += 1
                            continue
                        job = self.add_job({**fields, "description": result["description"],
                                            "import_id": result["import_id"]}, structure_pending=True)
                    imported.append(job["id"])
                except (httpx.HTTPError, ValueError):
                    failures.append({"page": number, "url": urlsplit(url).path,
                                     "message": "岗位详情无法读取或保存，可重试导入"})
        return {"imported": imported, "skipped": skipped, "pages_scanned": scanned, "failures": failures}

    def add_job(self, data: dict, *, structure_pending: bool = False):
        source = None
        if data.get("import_id"):
            identifier = uuid.UUID(data["import_id"]).hex
            metadata = self.root / "imports" / identifier / "extracted.json"
            if not metadata.is_file():
                raise ValueError("导入文件不存在，请重新上传")
            extracted = json.loads(metadata.read_text(encoding="utf-8"))
            source = {key: extracted[key] for key in ("import_id", "filename", "pages", "method")}
        identity = [data["company"], data["title"], data["description"]]
        if structure_pending:
            identity = ["boss", urlsplit(data["url"]).path, data["description"]]
        elif data.get("fields"):
            identity.append(data["fields"])
        identifier = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]
        with self.lock:
            existing = next((job for job in self.list("jobs") if job["id"] == identifier), None)
            if existing:
                return existing
            with self.connect() as db:
                row = db.execute("SELECT data FROM jobs WHERE id=?", (identifier,)).fetchone()
            if row is not None:
                restored = json.loads(row[0])
                restored.pop("deleted_at", None)
                self.save("jobs", identifier, restored)
                return restored
            self.ctx.inbox_dir.mkdir(parents=True, exist_ok=True)
            path = self.ctx.inbox_dir / f"MANUAL-{identifier}.md"
            url = data.get("url") or ""
            body = (f"# {data['title']} @ {data['company']}\n\n"
                    f"来源：{url or '手动添加'}\n\n保存时间：{now()}\n\n"
                    f"地点：{data['city'] or '未填写'}\n\n## 岗位原文\n\n{data['description']}\n")
            fields = data.get("fields")
            if fields:
                for key, label in (("responsibilities", "岗位职责"), ("requirements", "岗位要求"),
                                   ("bonus", "加分项"), ("details", "其他详情")):
                    if fields[key]:
                        body += f"\n## {label}\n\n{fields[key]}\n"
            if path.exists():
                raise ValueError("岗位原文文件已经存在，请核对已保存的岗位")
            path.write_text(body, encoding="utf-8")
            job = {"id": identifier, "origin": "manual", "platform": data.get("platform") or "manual",
                   "company": data["company"], "title": data["title"], "description": data["description"],
                   "city": data["city"], "url": url, "jd_path": str(path), "jd_text": body, "fetched_at": now(),
                   "source_import": source, "fields": fields, "match": {"eligible": False, "status": "pending",
                   "reason": "岗位已保存，点击分析 JD 查看与现有经历的匹配情况。", "evidence": "岗位分析完成后显示相关项目依据。"}}
            if structure_pending:
                job["structure_pending"] = True
            self.save("jobs", identifier, job)
            return job

    def structure_jd(self, record: dict, identifier: str):
        job = self.get("jobs", identifier)
        self.update_task(record, current_job_id=identifier, progress="JD 原文已保存，正在使用本地模型拆解字段")
        model = os.environ.get("JOBSEARCH_JD_MODEL", "qwen2.5:7b").strip()
        preference = ModelSettings(provider="ollama", model=model, context_window=8192)
        fields = structure_job(self.job_text(job), self.root, config=LLMConfig(self.root, preference, api_key=""))
        if not any(fields[key].strip() for key in ("responsibilities", "requirements", "bonus", "details")):
            raise ValueError("本地模型未返回可用的 JD 字段，可以重试拆解")
        with self.lock:
            current = self.get("jobs", identifier)
            metadata = {key: current[key] or fields[key] for key in ("title", "company", "city")}
            fields.update(**metadata, url=current["url"], platform=current["platform"])
            current.update(**metadata, fields=fields, structure_pending=False)
            self.save("jobs", identifier, current)
        return {"structured": [identifier]}

    def analyze(self, record: dict, identifiers: list[str], *, client=None):
        client = client or OpenAICompatClient(LLMConfig(self.root))
        trace = Trace(RUNS_DIR, "analyze")
        try:
            for identifier in identifiers:
                job = self.get("jobs", identifier)
                fingerprint = self.analysis_fingerprint(job, client.config)
                if job["match"].get("input_sha256") == fingerprint:
                    trace.emit("analysis.reused", job_id=identifier, input_sha256=fingerprint)
                    continue
                self.update_task(record, current_job_id=identifier, progress=f"正在分析 JD：{job['company']} · {job['title']}")
                decision = analyze_job(client, trace, self.ctx.read_resume_profile(),
                                       (self.ctx.repo_root / "AGENTS.md").read_text(encoding="utf-8"),
                                       self.job_text(job), identifier)
                job.update(jd_text=self.job_text(job),
                           match={**decision, "status": "completed", "input_sha256": fingerprint},
                           evaluation_report=render_evaluation(job, decision))
                self.save("jobs", identifier, job)
        finally:
            trace.save()
        return {"analyzed": identifiers}

    @staticmethod
    def job_text(job: dict) -> str:
        if "jd_text" in job:
            return job["jd_text"]
        return Path(job["jd_path"]).read_text(encoding="utf-8-sig")

    def analysis_fingerprint(self, job: dict, config=None) -> str:
        return analysis_input_hash(config or LLMConfig(self.root).require(), self.ctx.read_resume_profile(),
                                   (self.ctx.repo_root / "AGENTS.md").read_text(encoding="utf-8"),
                                   self.job_text(job))

    def greeting_template(self, identifier: str) -> str:
        package = self.get("packages", identifier)
        job = self.get("jobs", package["job_id"])
        preferences = (self.ctx.profile_dir / "preferences.md").read_text(encoding="utf-8")
        return application_greeting(job["title"], preferences)[0]

    def update_greeting(self, identifier: str, greeting: str):
        with self.lock, self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            package = self.get("packages", identifier)
            self.require_job_available(package["job_id"])
            if package["status"] != "ready":
                raise ValueError("仅可修改尚未投递的材料")
            if not greeting.strip():
                raise ValueError("打招呼语不能为空")
            package["greeting"] = greeting.strip()
            package["updated_at"] = now()
            source = self.resume_source(package).parent / "打招呼语.md" if package.get("html") else Path(package["pdf"]).parent / "打招呼语.md"
            source.write_text(package["greeting"], encoding="utf-8")
            self.write_record(db, "packages", identifier, package)
            return {"id": identifier, "greeting": package["greeting"]}

    def resume_source(self, package: dict) -> Path:
        if not package.get("html"):
            raise ValueError("该材料没有 HTML 简历，请重新生成材料")
        source = filesystem_path(Path(package["html"])).resolve(strict=True)
        if not source.is_relative_to((self.root / "packages").resolve()):
            raise ValueError("简历文件路径无效")
        return source

    def resume_content(self, package: dict) -> str:
        stored = self.resume_html(package)
        return stored if stored is not None else self.resume_source(package).read_text(encoding="utf-8")

    def resume_score(self, identifier: str, *, recalculate: bool = False):
        with self.lock:
            package = self.get("packages", identifier)
            revision = package.get("editor_revision", 0)
            score = self.score(identifier, revision)
            if score is not None and not recalculate:
                return score
            job = self.get("jobs", package["job_id"])
            inputs = self.generation_inputs(identifier)
            facts = inputs["facts"] if inputs else source_facts(self.ctx.read_resume_profile())
            jd_text = inputs["job"] if inputs else self.job_text(job)
            job_title = inputs["job_title"] if inputs else job["title"]
            analysis = inputs["analysis"] if inputs else job.get("match", {})
            score = score_resume(self.resume_content(package), jd_text, job_title, analysis, facts)
            self.save_score(identifier, revision, score)
            return score

    def resume_diff(self, identifier: str):
        from difflib import SequenceMatcher

        package = self.get("packages", identifier)
        parent = package.get("base_package_id")
        if not parent:
            return []
        previous = self.get("packages", parent)
        if not previous.get("html"):
            return []
        def lines(source):
            _, sheet = resume_document(source)
            return [" ".join(element.text_content().split()) for element in sheet.xpath(".//li | .//h1 | .//h2 | .//strong[parent::div]")]
        snapshot = self.generation_inputs(identifier)
        old_html = snapshot.get("base_html") if snapshot else None
        before = lines(old_html or self.resume_content(previous))
        after = lines(self.resume_content(package))
        matcher = SequenceMatcher(a=before, b=after, autojunk=False)
        return [{"removed": before[i:j], "added": after[k:l]}
                for tag, i, j, k, l in matcher.get_opcodes() if tag != "equal"]

    def review_keyword(self, identifier: str, *, keyword: str, experience: bool, evidence: str, revision: int):
        with self.lock:
            package = self.get("packages", identifier)
            self.require_job_available(package["job_id"])
            if package["status"] != "ready" or package.get("editor_revision", 0) != revision:
                raise ValueError("请在当前可编辑简历版本中确认关键词")
            score = self.resume_score(identifier)
            if keyword not in [*score["injectable_keywords"], *score["missing_keywords"]]:
                raise ValueError("该关键词已经命中或不在当前岗位缺失项中")
            decision = {"experience": experience, "evidence": evidence.strip() if experience else ""}
            package.setdefault("keyword_reviews", {})[keyword] = decision
            self.save("packages", identifier, package)
            return decision

    def _keyword_placement_plan(self, identifier: str, package: dict, sheet):
        score = self.resume_score(identifier)
        inputs = self.generation_inputs(identifier)
        facts = inputs["facts"] if inputs else source_facts(self.ctx.read_resume_profile())
        return keyword_placements(sheet, facts, score["injectable_keywords"] + score["missing_keywords"],
                                  package.get("keyword_reviews", {}))

    def keyword_placement_options(self, identifier: str):
        with self.lock:
            package = self.get("packages", identifier)
            _, sheet = resume_document(self.resume_content(package))
            return {"revision": package.get("editor_revision", 0),
                    "items": self._keyword_placement_plan(identifier, package, sheet)}

    def apply_keyword_selection(self, identifier: str, revision: int, placements: dict[str, str]):
        with self.lock:
            package = self.get("packages", identifier)
            self.require_job_available(package["job_id"])
            if package["status"] != "ready" or package.get("editor_revision", 0) != revision:
                raise ValueError("简历已发生修改，请核对最新预览后再应用关键词")
            _, sheet = resume_document(self.resume_content(package))
            allowed = {item["keyword"]: {option["target"] for option in item["options"]}
                       for item in self._keyword_placement_plan(identifier, package, sheet)}
            if any(target not in allowed.get(keyword, ()) for keyword, target in placements.items()):
                raise ValueError("所选关键词或项目归属缺少对应依据，请重新核对")
            apply_keyword_placements(sheet, placements)
            return self.save_resume(identifier, sheet_content(sheet), revision)

    @staticmethod
    def preserve_delivery(package):
        package.pop("pdf_approval", None)
        if package["status"] in {"sent", "needs_verification"}:
            package.setdefault("delivery_original", {k: package[k] for k in (
                "html", "pdf", "image", "html_sha256", "pdf_sha256", "image_sha256", "editor_revision"
            ) if k in package})

    def resume_editor(self, identifier: str):
        with self.lock:
            package = self.get("packages", identifier)
            if not package.get("html") and package["status"] in {"ready", "sent", "needs_verification"}:
                legacy = self.root / "packages" / identifier / "resume.json"
                if legacy.is_file():
                    return {"requires_conversion": True}
            revision = package.get("editor_revision", 0)
            return {"document": editor_document(self.resume_content(package),
                        identifier, revision, package["status"] not in {"ready", "sent", "needs_verification"}),
                    "revision": revision, "dirty": package.get("resume_dirty", False)}

    def convert_resume(self, identifier: str):
        with self.lock, self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            package = self.get("packages", identifier)
            if package.get("html"):
                return self.resume_editor(identifier)
            if package["status"] not in {"ready", "sent", "needs_verification"}:
                raise ValueError("该申请已经发送或需要核实，材料仅供查看")
            self.require_job_available(package["job_id"])
            directory = self.root / "packages" / identifier
            plan = ResumePlan.model_validate_json((directory / "resume.json").read_text(encoding="utf-8"))
            target = directory / "html-conversion" / uuid.uuid4().hex
            source = write_resume_html(plan, target)
            source = Path(name_resume_assets({"html": str(source)}, package.get("company"), package["title"])["html"])
            (target / "previous-package.json").write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")
            self.preserve_delivery(package)
            package.update(html=str(source), editor_revision=package.get("editor_revision", 0) + 1,
                           resume_dirty=True, updated_at=now())
            self.write_record(db, "packages", identifier, package)
        return self.resume_editor(identifier)

    def save_resume(self, identifier: str, content: str, base_revision: int):
        with self.lock, self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            package = self.get("packages", identifier)
            self.require_job_available(package["job_id"])
            if package["status"] not in {"ready", "sent", "needs_verification"}:
                raise ValueError("该申请已经发送或需要核实，简历仅供查看")
            revision = package.get("editor_revision", 0)
            if revision != base_revision:
                raise ValueError("简历保存版本已变化，请刷新页面后核对最新内容")
            document = edited_document(self.resume_content(package), content)
            directory = self.root / "packages" / identifier / "edits" / uuid.uuid4().hex
            directory.mkdir(parents=True)
            (directory / "previous-package.json").write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")
            target = directory / resume_filename(package.get("company"), package["title"], ".html")
            target.write_text(document, encoding="utf-8")
            self.preserve_delivery(package)
            package.update(html=str(target), editor_revision=revision + 1, resume_dirty=True, updated_at=now())
            self.write_record(db, "packages", identifier, package)
            return {"revision": revision + 1, "dirty": True}

    def export_resume(self, record: dict, identifiers: list[str], expected_revision: int):
        output = []
        for identifier in identifiers:
            package = self.get("packages", identifier)
            if package["status"] not in {"ready", "sent", "needs_verification"}:
                raise ValueError("该申请已经发送或需要核实，简历仅供查看")
            if package.get("editor_revision", 0) != expected_revision:
                raise ValueError("简历已发生修改，请重新确认最新内容")
            self.update_task(record, current_job_id=package["job_id"], progress="正在导出已确认的简历…")
            source = Path(package["html"])
            directory = self.root / "packages" / identifier / "exports" / uuid.uuid4().hex
            assets = export_edited_resume(source, directory, self.render_tools(),
                                          enforce_layout=bool(package.get("preview_only") and expected_revision == 0),
                                          content=self.resume_content(package))
            assets = name_resume_assets(assets, package.get("company"), package["title"])
            (directory / "previous-package.json").write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")
            self.preserve_delivery(package)
            package.update(**assets, exported_revision=expected_revision, resume_dirty=False, preview_only=False, confirmed_at=now(), updated_at=now())
            for kind in ("image", "pdf", "html"):
                package[f"{kind}_sha256"] = hashlib.sha256(Path(package[kind]).read_bytes()).hexdigest()
            self.save("packages", identifier, package)
            output.append(identifier)
        return {"packages": output}

    def submit(self, action: str, data: dict) -> dict:
        if action not in BROWSER_ACTIONS | {"prepare", "analyze", "export", "website_projects", "english_resume", "self_description", "structure-jd"}:
            raise ValueError("无效的投递操作")
        with self.lock, self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if self.other_busy():
                raise ValueError("原有工作台正在执行任务，请等待完成")
            active = [json.loads(row[0]) for row in db.execute(
                "SELECT data FROM tasks WHERE status IN ('queued','running')")]
            if action in BROWSER_ACTIONS and any(task["action"] in BROWSER_ACTIONS for task in active):
                raise ValueError("招聘浏览器正在执行任务，请等待完成")
            jobs = self.task_jobs(data)
            if action == "structure-jd" and not self.get("jobs", data["job_ids"][0]).get("structure_pending"):
                raise ValueError("该岗位没有待拆解的 JD 字段")
            if len(set(data.get("job_ids", []))) != len(data.get("job_ids", [])):
                raise ValueError("岗位存在重复")
            for task in active:
                if jobs & self.task_jobs(task):
                    raise ValueError("该岗位正在执行任务，请等待完成")
            if action == "deliver" and data.get("boss_batch") is not None:
                if set(data["package_ids"]) != set(data["boss_batch"]) or len(jobs) != len(data["package_ids"]):
                    raise ValueError("请为每个岗位选择一份已确认材料")
                for key in data["package_ids"]:
                    self.check_batch_item(key, data["boss_batch"][key])
            if action == "deliver" and any(self.get("jobs", identifier).get("manual_sent_at") for identifier in jobs):
                raise ValueError("该岗位已手动标记为已投递，请核对投递状态")
            if action == "search":
                self.bridge().require_login(data.get("platform", "boss"))
            if action == "boss-apply":
                url = self.url_importer.validate_url(data["url"])
                if urlsplit(url).scheme != "https" or urlsplit(url).port not in (None, 443) or not boss_job_id(url):
                    raise ValueError("请填写 BOSS 直聘具体岗位的 HTTPS 详情链接")
                self.bridge().require_login("boss")
            if (action in {"prepare", "analyze", "website_projects", "english_resume", "self_description"}
                    or (action == "search" and not data.get("import_only"))
                    or (action == "boss-apply" and not data.get("all_open"))):
                config = LLMConfig(self.root).require()
                if action in {"search", "prepare"} and config.content_language == "en":
                    data = {**data, "include_english_resume": True}
            if action in {"website_projects", "english_resume", "self_description"}:
                package = self.get("packages", data["package_ids"][0])
                if package.get("editor_revision", 0) != data["expected_revision"]:
                    raise ValueError("简历保存版本已变化，请核对最新内容后重新生成材料")
                self.resume_source(package)
            requests = [{**data, "job_ids": [identifier]} for identifier in data["job_ids"]] if action in {"prepare", "analyze"} else [data]
            scheduled = []
            for request in requests:
                record = {"id": uuid.uuid4().hex, "action": action, "status": "queued",
                      "created_at": now(), "ended_at": None, "error": None, "progress": "等待执行", "result": None,
                      "worker_pid": os.getpid(),
                      "job_ids": sorted(self.task_jobs(request)), "package_ids": request.get("package_ids", []),
                      "platform": data.get("platform"), "current_job_id": None}
                db.execute("INSERT INTO tasks VALUES (?,?,?)",
                       (record["id"], record["status"], json.dumps(record, ensure_ascii=False)))
                scheduled.append((record, request))
        for record, request in scheduled:
            future = self.executor.submit(self.execute, record, request)
            future.add_done_callback(lambda value, task=record: self.finish(task, value))
        return {**scheduled[0][0], "task_ids": [record["id"] for record, _ in scheduled]}

    def update_task(self, record: dict, **changes):
        with self.lock:
            record.update(changes)
            with self.connect() as db:
                db.execute("UPDATE tasks SET status=?,data=? WHERE id=?",
                           (record["status"], json.dumps(record, ensure_ascii=False), record["id"]))

    def execute(self, record: dict, data: dict):
        self.update_task(record, status="running", started_at=now(), progress="正在执行")
        if record["action"] == "analyze":
            return self.analyze(record, data["job_ids"])
        if record["action"] == "structure-jd":
            return self.structure_jd(record, data["job_ids"][0])
        if record["action"] == "export":
            return self.export_resume(record, data["package_ids"], data["expected_revision"])
        if record["action"] == "website_projects":
            return self.website_projects(record, data["package_ids"][0], data["expected_revision"])
        if record["action"] in {"english_resume", "self_description"}:
            return self.supplement(record, data["package_ids"][0], data["expected_revision"], record["action"])
        if record["action"] == "prepare":
            return {"packages": self.prepare(record, data["job_ids"], data.get("revision", ""), data.get("fresh", False), data.get("base_package_id"), data.get("include_website_projects", False), data.get("include_english_resume", False), data.get("include_self_description", False))}
        if record["action"] == "deliver":
            if data.get("boss_batch") is not None:
                return self.deliver_batch(record, data["package_ids"], data["boss_batch"])
            return {"delivered": self.deliver(record, data["package_ids"])}
        bridge = self.bridge() if record["action"] != "verify" else None
        platform = data.get("platform", "boss")
        if record["action"] == "login":
            endpoint = "login" if platform == "boss" else f"platforms/{platform}/open"
            return bridge.call("POST", endpoint)
        if record["action"] == "boss-favorites":
            return self.import_boss_favorites(record, data["pages"], bridge)
        if record["action"] == "boss-attachments":
            from .attachments import check_requests
            return check_requests(self, record, bridge, data["send"])
        if record["action"] == "boss-apply":
            return self.apply_boss_url(record, data["url"], bridge, all_open=data.get("all_open", False))
        if record["action"] == "search":
            bridge.require_login(platform)
            self.update_task(record, progress="正在浏览招聘网站并读取完整 JD")
            endpoint = "search" if platform == "boss" else f"platforms/{platform}/search"
            jobs = bridge.call("POST", endpoint, {"keywords": data["keywords"], "city": "101010100", "limit": data["limit"]})
            import_only = data.get("import_only", False)
            if not import_only:
                client = OpenAICompatClient(LLMConfig(self.root))
                profile = self.ctx.read_resume_profile()
                workspace_rules = (self.ctx.repo_root / "AGENTS.md").read_text(encoding="utf-8")
                trace = Trace(RUNS_DIR, "analyze")
            imported = []
            known = self.list("jobs") if import_only else []
            for source in jobs:
                identifier = hashlib.sha256((platform + ":" + source["platform_id"]).encode()).hexdigest()[:24]
                if import_only and any(item["id"] == identifier or
                                       (platform == "boss" and same_boss_job(item, source["url"], source))
                                       for item in known):
                    continue
                if not self.claim_search_job(record, identifier):
                    continue
                action = "导入" if import_only else "分析"
                self.update_task(record, current_job_id=identifier, progress=f"正在{action} JD：{source['company']} · {source['title']}")
                self.ctx.inbox_dir.mkdir(parents=True, exist_ok=True)
                path = self.ctx.inbox_dir / f"{platform.upper()}-{identifier}.md"
                body = (f"# {source['title']} @ {source['company']}\n\n"
                        f"来源：{source['url']}\n\n核查时间：{now()}\n\n"
                        f"地点：{source['city']}\n\n薪资：{source['salary']}\n\n"
                        f"## 岗位原文\n\n{source['description']}\n")
                if import_only:
                    match = {"status": "pending", "eligible": False, "reason": "岗位已导入，可按需分析 JD。",
                             "evidence": "岗位分析完成后显示相关项目依据。"}
                else:
                    decision = analyze_job(client, trace, profile, workspace_rules, body, identifier)
                    match = {**decision, "status": "completed",
                             "input_sha256": analysis_input_hash(client.config, profile, workspace_rules, body)}
                if not path.exists():
                    path.write_text(body, encoding="utf-8")
                job = {**source, "id": identifier, "platform": platform, "jd_path": str(path),
                       "match": match, "jd_text": body, "fetched_at": now()}
                try:
                    saved_at = self.get("jobs", identifier).get("manual_sent_at")
                except KeyError:
                    saved_at = None
                if saved_at:
                    job["manual_sent_at"] = saved_at
                if import_only:
                    known.append(job)
                else:
                    job["evaluation_report"] = render_evaluation(job, decision)
                self.save("jobs", identifier, job)
                imported.append(identifier)
                if not import_only:
                    trace.save()
            if not import_only and data.get("prepare", False):
                self.update_task(record, job_ids=[], current_job_id=None)
                preparation = self.submit("prepare", {"job_ids": imported,
                    "include_website_projects": data.get("include_website_projects", False),
                    "include_english_resume": data.get("include_english_resume", False),
                    "include_self_description": data.get("include_self_description", False)}) if imported else None
                return {"imported": imported, "preparation_tasks": preparation["task_ids"] if preparation else []}
            return {"imported": imported}
        if record["action"] == "verify":
            results = []
            for identifier in data["package_ids"]:
                package = self.get("packages", identifier)
                from .shixiseng import handle
                receipt = handle(self, record, package, verify=True)
                if receipt:
                    results.append({"id": identifier, "receipt": receipt})
                    continue
                receipt = self.bridge().call("GET", f"receipts/{package['operation_id']}")
                package["receipt"] = receipt
                if submission_confirmed(package, receipt):
                    package.update(status="sent", sent_at=package.get("sent_at", now()))
                    self.record_delivery(package)
                self.save("packages", identifier, package)
                results.append({"id": identifier, "receipt": receipt})
            return {"receipts": results}
        raise ValueError("无效的投递操作")

    def finish(self, record, future):
        error = future.exception()
        if error is not None:
            self.update_task(record, status="failed", error=f"{type(error).__name__}: {error}",
                             progress="执行失败，请查看错误", ended_at=now())
            return
        self.update_task(record, status="completed", result=future.result(), progress="执行完成", ended_at=now())

    def website_projects(self, record, identifier, expected_revision):
        package = self.get("packages", identifier)
        if package.get("editor_revision", 0) != expected_revision:
            raise ValueError("简历版本已变化，请重新生成官网项目介绍")
        source = self.resume_content(package)
        job = self.get("jobs", package["job_id"])
        jd = self.job_text(job)
        self.update_task(record, current_job_id=job["id"], progress="正在根据当前 JD 和简历生成官网项目介绍…")
        trace = Trace(RUNS_DIR, "website-projects")
        try:
            assets = generate_website_projects(OpenAICompatClient(LLMConfig(self.root)), source, jd,
                self.root / "packages" / identifier / "website-projects" / uuid.uuid4().hex, trace)
            with self.lock:
                current = self.get("packages", identifier)
                if (current.get("editor_revision", 0) != expected_revision
                        or self.resume_content(current) != source
                        or self.job_text(job) != jd):
                    raise ValueError("生成期间简历或 JD 已变化，请根据最新内容重新生成官网项目介绍")
                current.update(**assets, website_projects_revision=expected_revision, updated_at=now())
                self.save("packages", identifier, current)
        finally:
            trace.save()
        return {"packages": [identifier]}

    def supplement(self, record, identifier, expected_revision, kind):
        package = self.get("packages", identifier)
        if package.get("editor_revision", 0) != expected_revision:
            raise ValueError("简历版本已变化，请根据最新内容重新生成材料")
        source = self.resume_content(package)
        job = self.get("jobs", package["job_id"])
        jd = self.job_text(job)
        self.update_task(record, current_job_id=job["id"], progress="正在生成英文简历…" if kind == "english_resume" else "正在生成自我描述…")
        trace = Trace(RUNS_DIR, kind)
        try:
            generator = generate_english_resume if kind == "english_resume" else generate_self_description
            assets = generator(OpenAICompatClient(LLMConfig(self.root)), source, jd,
                self.root / "packages" / identifier / kind / uuid.uuid4().hex, trace,
                browser_channel=self.render_tools().get("browser_channel", "msedge"))
            with self.lock:
                current = self.get("packages", identifier)
                if (current.get("editor_revision", 0) != expected_revision
                        or self.resume_content(current) != source
                        or self.job_text(job) != jd):
                    raise ValueError("生成期间简历或JD已变化，请重新生成材料")
                current.update(**assets, **{f"{kind}_revision": expected_revision}, updated_at=now())
                self.save("packages", identifier, current)
        finally:
            trace.save()
        return {"packages": [identifier]}

    def prepare(self, record, identifiers, revision="", fresh=False, base_package_id=None, include_website_projects=False, include_english_resume=False, include_self_description=False, *, client=None, trace=None):
        client = client or OpenAICompatClient(LLMConfig(self.root))
        output = []
        for identifier in identifiers:
            job = self.get("jobs", identifier)
            if job["match"].get("input_sha256") != self.analysis_fingerprint(job, client.config):
                self.analyze(record, [identifier], client=client)
                job = self.get("jobs", identifier)
            self.update_task(record, current_job_id=identifier,
                             progress=f"正在针对 JD 编写与检查简历：{job['company']}")
            trace = trace or Trace(RUNS_DIR, "apply")
            jd = self.job_text(job)
            package_id = uuid.uuid4().hex
            try:
                previous = None
                source_html = ""
                current = next((item for item in self.list("packages") if item["job_id"] == identifier
                                and item["status"] == "ready"), None)
                if base_package_id:
                    current = self.get("packages", base_package_id)
                    if current["job_id"] != identifier or current["status"] != "ready":
                        raise ValueError("修改所依据的简历版本与当前岗位不一致")
                if revision and current and not fresh:
                    source_html = self.resume_content(current)
                    snapshot = self.generation_inputs(current["id"])
                    previous = current_resume_draft(current, self.ctx.read_resume_profile(), source_html,
                                                    structured_draft=snapshot["draft"] if snapshot else None)
                assets = generate_resume(client, self.ctx, jd,
                                         self.root / "packages" / package_id, self.render_tools(), trace,
                                         progress=lambda message: self.update_task(record, progress=message),
                                         revision=revision, analysis=job["match"], previous=previous,
                                         cache_dir=self.root / "generation-cache", job_title=job["title"], source_html=source_html,
                                         generation_id=package_id if fresh else "", preview_only=True,
                                         job_city=job.get("city") or "")
                if include_website_projects:
                    self.update_task(record, progress="正在根据生成的简历编写官网项目介绍…")
                    assets.update(generate_website_projects(client,
                        Path(assets["html"]).read_text(encoding="utf-8"), jd,
                        self.root / "packages" / package_id / "website-projects", trace))
                    assets["website_projects_revision"] = 0
                for kind, enabled, generator in (("english_resume", include_english_resume, generate_english_resume),
                                                 ("self_description", include_self_description, generate_self_description)):
                    if enabled:
                        self.update_task(record, progress="正在生成英文简历…" if kind == "english_resume" else "正在生成自我描述…")
                        assets.update(generator(client, Path(assets["html"]).read_text(encoding="utf-8"),
                            jd, self.root / "packages" / package_id / kind, trace,
                            browser_channel=self.render_tools().get("browser_channel", "msedge")))
                        assets[f"{kind}_revision"] = 0
                if current and self.get("packages", current["id"]).get("editor_revision", 0) != current.get("editor_revision", 0):
                    raise ValueError("生成期间用户修改了稿件，当前生成结果不能覆盖新版本")
                if source_html and self.resume_content(current) != source_html:
                    raise ValueError("生成期间 HTML 内容发生变化，当前生成结果不能覆盖新稿")
            finally:
                trace.save()
            inputs = assets.pop("generation_inputs")
            inputs["base_html"] = self.resume_content(current) if current and current.get("html") else None
            assets = name_resume_assets(assets, job.get("company"), job["title"])
            package = {"id": package_id, "job_id": identifier, "platform": job.get("platform", "boss"), "company": job["company"], "title": job["title"],
                       "status": "ready", "created_at": now(), "operation_id": uuid.uuid4().hex,
                       "url": job["url"], "fresh": fresh, "revision": revision,
                       "base_package_id": current["id"] if current else None, "preview_only": True,
                       "resume_dirty": True, **assets}
            score = score_resume(Path(assets["html"]).read_text(encoding="utf-8"),
                                 jd, job["title"], job["match"], inputs["facts"])
            self.store_generation(package, inputs, score)
            output.append(package_id)
        return output

    def require_unsent_job(self, job: dict):
        def related(item):
            if item["id"] == job["id"] or (job.get("url") and same_boss_job(item, job["url"])):
                return True
            if not job["company"].strip() or item["company"].strip() != job["company"].strip():
                return False
            return ("".join(item["title"].split()) == "".join(job["title"].split())
                    or bool(job.get("description") and "".join(item.get("description", "").split())
                            == "".join(job["description"].split())))

        related_jobs = [item for item in self.list("jobs") if related(item)]
        related_ids = {item["id"] for item in related_jobs} | {job["id"]}
        if any(item.get("manual_sent_at") for item in related_jobs):
            raise ValueError("该岗位已手动标记为已投递，请核对投递状态")
        if any((item["job_id"] in related_ids or related(item))
               and item["status"] in {"sending", "sent", "needs_verification"} for item in self.list("packages")):
            raise ValueError("该岗位已有发送记录，请核对后续状态")

    def check_batch_item(self, key, approval):
        from .attachments import latest_package
        p = self.get("packages", key)
        job = self.get("jobs", p["job_id"])
        if (p.get("platform") != "boss" or not boss_job_id(p.get("url", ""))
                or job.get("url") != p["url"] or job.get("deleted_at")
                or any(job.get(field) != p.get(field) for field in ("title", "company"))
                or latest_package(self, job)["id"] != key or p["status"] != "ready"
                or not p.get("greeting", "").strip() or p.get("resume_dirty") or p.get("preview_only")
                or approval != {"pdf": (p.get("pdf_approval") or {}).get("sha") or p.get("pdf_sha256"),
                                "image": p.get("image_sha256"), "greeting": p["greeting"], "url": p["url"]}):
            raise ValueError("批量投递仅接受已确认的最新 BOSS 材料，请刷新后重新选择")

    def deliver_batch(self, record, keys, approvals):
        items = []
        for index, key in enumerate(keys, 1):
            self.update_task(record, progress=f"批量投递 {index}/{len(keys)}", result={"items": items})
            try:
                self.check_batch_item(key, approvals[key])
                self.deliver(record, [key], batch=True)
                items.append({"id": key, "status": "sent"})
            except (ValueError, OSError, httpx.HTTPError) as exc:
                p = self.get("packages", key)
                items.append({"id": key, "status": p["status"], "error": str(exc)})
                if (isinstance(exc, httpx.HTTPError) or any(word in str(exc) for word in ("登录", "扫码", "人工验证", "限制了访问"))
                        or str(exc).startswith("请更新并重启 get_jobs")):
                    break
        return {"items": items, "remaining": len(keys) - len(items)}

    def deliver(self, record, identifiers, *, boss_url: str | None = None, batch=False):
        output = []
        for identifier in identifiers:
            package = self.get("packages", identifier)
            if package["status"] != "ready":
                raise ValueError("该材料已经投递或发送结果需要核实")
            if package.get("preview_only") or package.get("resume_dirty") or package.get("editor_revision", 0) != package.get("exported_revision", 0):
                raise ValueError("简历已修改，请重新导出并确认材料后投递")
            from .shixiseng import handle
            if handle(self, record, package):
                output.append(identifier)
                continue
            if package.get("platform") not in PLATFORM_NAMES or not package.get("url"):
                raise ValueError("该岗位没有可自动投递的平台链接，请下载材料后完成申请")
            if self.recruitment is not None and package["platform"] != "boss":
                raise ValueError("当前平台仅支持搜索，请检查材料后前往招聘网站申请")
            if not package.get("checks", {}).get("human_edited") and package.get("checks", {}).get("layout", {}).get("fill_percent", 0) < MIN_FILL_PERCENT:
                raise ValueError("简历正文尚未达到单页占用要求，请重新生成材料")
            self.require_unsent_job(self.get("jobs", package["job_id"]))
            if package.get("html") and not package.get("html_sha256"):
                raise ValueError("请重新导出并确认当前 HTML 简历后投递")
            kinds = ("image", "pdf", "html") if package.get("html") else ("image", "pdf")
            for kind in kinds:
                actual = hashlib.sha256(Path(package[kind]).read_bytes()).hexdigest()
                if actual != package[f"{kind}_sha256"]:
                    raise ValueError("投递文件已改变，请重新导出并检查")
            self.update_task(record, current_job_id=package["job_id"], progress=f"正在投递简历：{package['company']} · {package['title']}")
            if package.get("platform") == "boss":
                status = self.bridge().call("GET", "status")
                if not status.get("logged_in"):
                    raise ValueError("BOSS 登录已失效，请在招聘浏览器扫码登录，简历尚未发送")
                if batch and not status.get("pdf_first"):
                    raise ValueError("请更新并重启 get_jobs 服务以支持 PDF 优先投递")
            attachment = None
            if package.get("platform") == "boss" and batch:
                attachment = Path(package["pdf"])
                if package.get("pdf_approval"):
                    from .attachments import prepare_pdf, require_approved, digest
                    job = self.get("jobs", package["job_id"])
                    attachment, _ = prepare_pdf(self, job, package)
                    require_approved(self, job, package, digest(attachment))
                package["delivery_pdf_sha256"] = (package.get("pdf_approval") or {}).get("sha") or package["pdf_sha256"]
            package.update(status="needs_verification", attempted_at=now())
            self.save("packages", identifier, package)
            platform = package.get("platform", "boss")
            endpoint = "deliver" if platform == "boss" else f"platforms/{platform}/deliver"
            bridge = self.bridge()
            payload = {"operationId": package["operation_id"], "url": boss_url or package["url"],
                       "greeting": package["greeting"], "imagePath": package["image"], "pdfPath": package["pdf"]}
            if platform == "boss":
                payload.update(company=package["company"], jobTitle=package["title"])
                if self.recruitment is not None:
                    payload["imageSha256"] = package["image_sha256"]
                if attachment:
                    payload.update(pdfPath=str(attachment), pdfSha256=package["delivery_pdf_sha256"])
            try:
                result = bridge.call("POST", endpoint, payload)
            except httpx.HTTPError:
                if platform != "boss":
                    raise
                try:
                    result = bridge.call("GET", f"receipts/{package['operation_id']}")
                except httpx.HTTPError:
                    raise ValueError("BOSS 投递服务未返回回执，请核实会话后再操作")
            if (batch and result.get("operation_id") != package["operation_id"]) or not submission_confirmed(package, result):
                package["receipt"] = result
                if (platform == "boss" and result.get("before_send") is True
                        and result.get("operation_id") == package["operation_id"]
                        and result.get("image_sent") is False and result.get("greeting_sent") is False
                        and not result.get("pdf_attempted") and not result.get("pdf_sent")
                        and not result.get("image_attempted") and not result.get("greeting_attempted")):
                    package.update(status="ready", operation_id=uuid.uuid4().hex)
                    package.pop("attempted_at", None)
                self.save("packages", identifier, package)
                raise ValueError(result.get("error") or "未确认平台完成投递，需要核实提交记录")
            package.update(status="sent", receipt=result, sent_at=now())
            self.save("packages", identifier, package)
            self.record_delivery(package)
            output.append(identifier)
        return output

    def record_delivery(self, package):
        from ..actions.status import _load, _save

        path = self.ctx.evaluated_dir / "delivery-status.csv"
        self.import_application_status()
        rows = _load(path)
        job_file = self.ctx.job_key(Path(self.get("jobs", package["job_id"])["jd_path"])) + ".md"
        matching = [row for row in rows if row["job_file"] == job_file]
        row = next((item for item in self.application_rows() if item["job_file"] == job_file),
                   matching[0] if matching else {"job_file": job_file})
        from zoneinfo import ZoneInfo

        date = datetime.fromisoformat(package["sent_at"]).astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat()
        platform = PLATFORM_NAMES[package.get("platform", "boss")]
        row.update(company=package["company"], role=package["title"], stage="已投递", applied_date=date,
                   last_update=date, note=f"{platform} 已确认投递完成；操作编号 {package['operation_id']}")
        self.save_application(row)
        _save(path, [item for item in rows if item["job_file"] != job_file] + [row])
