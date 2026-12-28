from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, HttpUrl, field_validator
import httpx
import openai
import pymupdf
from PIL import UnidentifiedImageError

from .service import BROWSER_ACTIONS, DeliveryService
from .platforms import Platform
from .imports import JobFields, MAX_UPLOAD_BYTES, save_import
from .filenames import filesystem_path, formal_pdf_filename, resume_filename


def model_service_error(error: openai.APIError) -> HTTPException:
    # 把模型服务返回的原因交给页面；网关要求人工确认时附上确认地址
    detail = error.body.get("error") if isinstance(error.body, dict) else None
    message = detail.get("message") if isinstance(detail, dict) else None
    review = detail.get("review_url") if isinstance(detail, dict) else None
    text = "模型服务请求失败：" + (message or str(error))
    return HTTPException(502, f"{text}（确认地址：{review}）" if review else text)


class SearchRequest(BaseModel):
    platform: Platform = "boss"
    keywords: list[str] = Field(min_length=1, max_length=10)
    limit: int = Field(default=10, ge=1, le=100)
    prepare: bool = True
    import_only: bool = False
    include_website_projects: bool = False
    include_english_resume: bool = False
    include_self_description: bool = False


class BossFavoritesRequest(BaseModel):
    pages: int = Field(ge=1, strict=True)


class PrepareRequest(BaseModel):
    job_ids: list[str] = Field(min_length=1, max_length=100)
    revision: str = Field(default="", max_length=4000)
    fresh: bool = False
    include_website_projects: bool = False
    include_english_resume: bool = False
    include_self_description: bool = False
    base_package_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


class GreetingRequest(BaseModel):
    greeting: str = Field(min_length=1, max_length=500)


class BatchApproval(BaseModel):
    pdf: str
    image: str
    greeting: str
    url: str


class SendRequest(BaseModel):
    boss_batch: dict[str, BatchApproval] | None = None
    package_ids: list[str] = Field(min_length=1, max_length=100)


class ManualDeliveryRequest(BaseModel):
    sent: bool


class WebsiteProjectsRequest(BaseModel):
    package_ids: list[str] = Field(min_length=1, max_length=1)
    expected_revision: int = Field(ge=0)


class ResumeEditRequest(BaseModel):
    content: str = Field(min_length=1, max_length=200_000)
    base_revision: int = Field(ge=0)


class ResumeExportRequest(BaseModel):
    package_ids: list[str] = Field(min_length=1, max_length=1)
    expected_revision: int = Field(ge=0)


class KeywordReviewRequest(BaseModel):
    keyword: str = Field(min_length=1, max_length=300)
    experience: bool
    evidence: str = Field(default="", max_length=500)
    revision: int = Field(ge=0)


class KeywordPlacementRequest(BaseModel):
    revision: int = Field(ge=0)
    placements: dict[str, str] = Field(min_length=1, max_length=100)


class ManualJobRequest(BaseModel):
    fields: JobFields | None = None
    company: str = Field(default="", max_length=200)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=100_000)
    city: str = Field(default="", max_length=100)
    url: HttpUrl | None = None
    platform: Platform | None = None
    import_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")

    @field_validator("company")
    @classmethod
    def trim_company(cls, value: str) -> str:
        return value.strip()

    @field_validator("title", "description")
    @classmethod
    def require_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("岗位名称和 JD 正文不能为空")
        return "\n".join(value.strip().splitlines())


class URLJobRequest(BaseModel):
    url: HttpUrl


class BossApplyRequest(URLJobRequest):
    all_open: bool = False


def router(service: DeliveryService):
    routes = APIRouter(prefix="/api/delivery")

    def require_record(table: str, identifier: str):
        try:
            return service.get(table, identifier)
        except KeyError as error:
            raise HTTPException(404, str(error)) from error

    def submit(action: str, data: dict):
        if action in BROWSER_ACTIONS and not service.recruitment_configured:
            raise HTTPException(503, "本地投递服务尚未配置，请运行 start-integrated.ps1")
        try:
            return service.submit(action, data)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(503, str(error)) from error
        except httpx.HTTPError as error:
            raise HTTPException(502, f"招聘浏览器连接失败：{error}") from error

    @routes.get("")
    def snapshot():
        return service.snapshot()

    @routes.get("/connection")
    def connection(platform: Platform = "boss"):
        if not service.recruitment_configured:
            raise HTTPException(503, "本地投递服务尚未配置")
        try:
            endpoint = "status" if platform == "boss" else f"platforms/{platform}/status"
            return service.bridge().call("GET", endpoint)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        except httpx.HTTPError as error:
            raise HTTPException(502, f"本地投递服务连接失败：{error}") from error

    @routes.post("/attachments", status_code=202)
    def attachments(send: bool = False):
        return submit("boss-attachments", {"send": send})

    @routes.post("/attachments/monitor")
    def attachment_monitor(enabled: bool):
        flag = service.attachment_monitor_flag
        if enabled:
            flag.touch()
        else:
            flag.unlink(missing_ok=True)
        return {"enabled": flag.exists()}

    @routes.post("/login", status_code=202)
    def login(platform: Platform = "boss"):
        return submit("login", {"platform": platform})

    @routes.post("/search", status_code=202)
    def search(body: SearchRequest):
        if any(not keyword.strip() for keyword in body.keywords):
            raise HTTPException(422, "搜索关键词不能为空")
        return submit("search", body.model_dump())

    @routes.post("/imports/boss-favorites", status_code=202)
    def import_boss_favorites(body: BossFavoritesRequest):
        return submit("boss-favorites", {"pages": body.pages, "platform": "boss"})

    @routes.post("/boss-apply", status_code=202)
    def apply_boss(body: BossApplyRequest):
        return submit("boss-apply", {"url": str(body.url), "platform": "boss", "all_open": body.all_open})

    @routes.post("/imports/extract")
    def extract_job(file: UploadFile = File(...)):
        if Path(file.filename or "").suffix.lower() not in {".md", ".png", ".jpg", ".jpeg", ".webp", ".pdf"}:
            raise HTTPException(415, "支持导入 PDF、Markdown（.md）、PNG、JPEG 和 WebP 文件")
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "文件大小不能超过 20 MB")
        try:
            return save_import(service.root, file.filename or "", data)
        except (ValueError, pymupdf.FileDataError, UnidentifiedImageError) as error:
            raise HTTPException(422, str(error))
        except openai.APIError as error:
            raise model_service_error(error) from error

    @routes.post("/jobs", status_code=201)
    def add_job(body: ManualJobRequest):
        try:
            return service.add_job(body.model_dump(mode="json"))
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @routes.post("/imports/url")
    def extract_url(body: URLJobRequest):
        try:
            return service.import_url(str(body.url))
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except httpx.HTTPError as error:
            raise HTTPException(502, f"招聘网页读取失败：{error}") from error
        except openai.APIError as error:
            raise model_service_error(error) from error

    @routes.post("/imports/url/open")
    def open_url(body: URLJobRequest):
        try:
            return service.url_importer.open(str(body.url))
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except httpx.HTTPError as error:
            raise HTTPException(502, f"招聘网页登录入口无法连接：{error}") from error

    @routes.delete("/jobs/{identifier}")
    def delete_job(identifier: str):
        try:
            return service.delete_job(identifier)
        except KeyError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @routes.put("/jobs/{identifier}/manual-delivery")
    def manual_delivery(identifier: str, body: ManualDeliveryRequest):
        try:
            return service.set_manual_delivery(identifier, body.sent)
        except KeyError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @routes.post("/analyze", status_code=202)
    def analyze_job(body: PrepareRequest):
        for identifier in body.job_ids:
            require_record("jobs", identifier)
        return submit("analyze", body.model_dump())

    @routes.post("/jobs/{identifier}/structure", status_code=202)
    def structure_job(identifier: str):
        require_record("jobs", identifier)
        return submit("structure-jd", {"job_ids": [identifier]})

    @routes.post("/prepare", status_code=202)
    def prepare(body: PrepareRequest):
        for identifier in body.job_ids:
            require_record("jobs", identifier)
        if body.base_package_id:
            package = require_record("packages", body.base_package_id)
            if body.job_ids != [package["job_id"]] or package["status"] != "ready":
                raise HTTPException(409, "请选择该岗位尚未投递的简历版本进行修改")
        return submit("prepare", body.model_dump())

    @routes.post("/boss-batch", status_code=202)
    def boss_batch(body: SendRequest):
        if not body.boss_batch:
            raise HTTPException(422, "请确认批量投递材料")
        return send(body)

    @routes.post("/send", status_code=202)
    def send(body: SendRequest):
        if body.boss_batch is None and len(body.package_ids) > 1:
            raise HTTPException(422, "批量投递请逐份确认 BOSS 岗位和材料")
        if len(set(body.package_ids)) != len(body.package_ids):
            raise HTTPException(422, "投递材料存在重复")
        for identifier in body.package_ids:
            require_record("packages", identifier)
        return submit("deliver", body.model_dump())

    @routes.post("/website-projects", status_code=202)
    def website_projects(body: WebsiteProjectsRequest):
        for identifier in body.package_ids:
            require_record("packages", identifier)
        return submit("website_projects", body.model_dump())

    @routes.post("/supplements/{kind}", status_code=202)
    def supplement(kind: Literal["english_resume", "self_description"], body: WebsiteProjectsRequest):
        for identifier in body.package_ids:
            require_record("packages", identifier)
        return submit(kind, body.model_dump())

    @routes.post("/verify", status_code=202)
    def verify(body: SendRequest):
        for identifier in body.package_ids:
            require_record("packages", identifier)
        return submit("verify", body.model_dump())

    @routes.get("/packages/{identifier}/greeting/template")
    def greeting_template(identifier: str):
        require_record("packages", identifier)
        return {"greeting": service.greeting_template(identifier)}

    @routes.patch("/packages/{identifier}/greeting")
    def update_greeting(identifier: str, body: GreetingRequest):
        require_record("packages", identifier)
        try:
            return service.update_greeting(identifier, body.greeting)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @routes.post("/packages/{identifier}/formal-pdf")
    def formal_pdf(identifier: str, revision: int, approve: str = ""):
        import base64
        from .attachments import prepare_pdf, digest, latest_package
        with service.lock:
            pack = require_record("packages", identifier)
            job = require_record("jobs", pack["job_id"])
            try:
                service.require_job_available(job["id"])
                if latest_package(service, job)["id"] != identifier or revision != pack.get("editor_revision", 0):
                    raise ValueError("请打开最新版本后再审核")
                pdf, _ = prepare_pdf(service, job, pack)
                sha = digest(pdf)
                if approve:
                    if approve != sha:
                        raise ValueError("附件有变化，请重新审核")
                    pack["pdf_approval"] = {"revision": revision, "sha": sha}
                    service.save("packages", identifier, pack)
                    return {"approved": True}
                with pymupdf.open(pdf) as doc:
                    image = doc[0].get_pixmap(dpi=150).tobytes("png")
                return {"image": base64.b64encode(image).decode(), "sha": sha, "name": pdf.name}
            except (ValueError, OSError) as error:
                raise HTTPException(409, str(error)) from error

    @routes.get("/packages/{identifier}/resume")
    def resume_editor(identifier: str):
        require_record("packages", identifier)
        try:
            return service.resume_editor(identifier)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @routes.patch("/packages/{identifier}/resume")
    def save_resume(identifier: str, body: ResumeEditRequest):
        require_record("packages", identifier)
        try:
            return service.save_resume(identifier, body.content, body.base_revision)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @routes.post("/packages/{identifier}/resume/convert")
    def convert_resume(identifier: str):
        require_record("packages", identifier)
        try:
            return service.convert_resume(identifier)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @routes.post("/export", status_code=202)
    def export_resume(body: ResumeExportRequest):
        identifier = body.package_ids[0]
        with service.lock:
            package = require_record("packages", identifier)
            if package["status"] not in {"ready","sent","needs_verification"} or package.get("editor_revision", 0) != body.expected_revision:
                raise HTTPException(409, "请在当前可编辑简历版本中确认导出")
            return submit("export", body.model_dump())

    @routes.get("/packages/{identifier}/ats")
    @routes.post("/packages/{identifier}/ats")
    def ats(identifier: str, request: Request):
        require_record("packages", identifier)
        try:
            return service.resume_score(identifier, recalculate=request.method == "POST")
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(409, str(error)) from error

    @routes.get("/packages/{identifier}/diff")
    def resume_diff(identifier: str):
        require_record("packages", identifier)
        return service.resume_diff(identifier)

    @routes.put("/packages/{identifier}/keyword-review")
    def review_keyword(identifier: str, body: KeywordReviewRequest):
        require_record("packages", identifier)
        try:
            return service.review_keyword(identifier, **body.model_dump())
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(409, str(error)) from error

    @routes.get("/packages/{identifier}/keyword-placements")
    def keyword_placement_options(identifier: str):
        require_record("packages", identifier)
        try:
            return service.keyword_placement_options(identifier)
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(409, str(error)) from error

    @routes.post("/packages/{identifier}/keyword-placements")
    def apply_keyword_selection(identifier: str, body: KeywordPlacementRequest):
        require_record("packages", identifier)
        try:
            return service.apply_keyword_selection(identifier, **body.model_dump())
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(409, str(error)) from error

    @routes.get("/packages/{identifier}/pdf-check")
    def pdf_check(identifier: str):
        import re
        import unicodedata
        from .editing import resume_document

        package = require_record("packages", identifier)
        if package.get("resume_dirty") or package.get("preview_only") or not package.get("pdf"):
            raise HTTPException(409, "请先确认并导出当前简历")
        try:
            path = filesystem_path(Path(package["pdf"])).resolve(strict=True)
            if not path.is_relative_to((service.root / "packages").resolve()):
                raise HTTPException(403, "文件路径无效")
            with pymupdf.open(path) as document:
                text = "\n".join(page.get_text() for page in document)
                pages = len(document)
            _, sheet = resume_document(service.resume_content(package))
        except (FileNotFoundError, ValueError, pymupdf.FileDataError) as error:
            raise HTTPException(409, "无法检查这份 PDF，请重新导出") from error

        def compact(value):
            return "".join(unicodedata.normalize("NFKC", value).casefold().split())

        flat = compact(text)
        labels = [item.text_content().strip() for item in sheet.xpath(".//h2") if item.text_content().strip()]
        positions = [flat.find(compact(item)) for item in labels]
        return {
            "pages": pages, "characters": len(flat), "text": text,
            "has_email": bool(re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", flat, re.I)),
            "has_phone": bool(re.search(r"(?<!\d)1\d{10}(?!\d)", re.sub(r"[ \t-]", "", text))),
            "headings": [{"label": label, "found": position >= 0} for label, position in zip(labels, positions)],
            "section_order": bool(positions) and min(positions) >= 0 and positions == sorted(positions),
        }

    @routes.get("/packages/{identifier}/{kind}")
    def artifact(identifier: str, kind: str):
        media_types = {"original_image": "image/png", "pdf": "application/pdf", "image": "image/png", "html": "text/html",
                      "website_projects_file": "text/markdown; charset=utf-8", "self_description_file": "text/markdown; charset=utf-8",
                      "english_html": "text/html", "english_pdf": "application/pdf", "english_image": "image/png"}
        if kind not in media_types:
            raise HTTPException(404, "文件不存在")
        package = require_record("packages", identifier)
        if kind in {"html", "pdf", "image"} and package.get("preview_only"):
            raise HTTPException(409, "请先确认简历预览并导出")
        if kind in {"pdf", "image"} and package.get("resume_dirty"):
            raise HTTPException(409, "简历已修改，请重新导出简历后下载")
        if kind == "website_projects_file" and package.get("website_projects_revision") != package.get("editor_revision", 0):
            raise HTTPException(409, "简历已修改，请重新生成官网项目介绍")
        supplement_kind = "english_resume" if kind.startswith("english_") else "self_description" if kind == "self_description_file" else None
        if supplement_kind and package.get(f"{supplement_kind}_revision") != package.get("editor_revision", 0):
            raise HTTPException(409, "简历已修改，请根据当前简历重新生成该材料")
        if kind == "original_image":
            original = package.get("delivery_original", {})
            if not original.get("image"):
                raise HTTPException(404, "没有原投递图片")
            package = {**package, kind: original["image"]}
        if kind not in package:
            raise HTTPException(404, "该材料没有此文件")
        path = filesystem_path(Path(package[kind])).resolve(strict=True)
        if not path.is_relative_to((service.root / "packages").resolve()):
            raise HTTPException(403, "文件路径无效")
        if kind in {"pdf", "english_pdf"}:
            try:
                profile = (service.ctx.profile_dir / "candidate.md").read_text(encoding="utf-8")
                filename = formal_pdf_filename(package["title"] + ("-EN" if kind == "english_pdf" else ""), profile)
            except (OSError, ValueError) as error:
                raise HTTPException(409, "请核对职位名称和个人资料中的姓名，无法命名 PDF") from error
        else:
            filename = ("官网投递项目介绍.md" if kind == "website_projects_file" else "自我描述.md" if kind == "self_description_file"
                        else resume_filename(package.get("company"), package["title"] + ("-EN" if kind.startswith("english_") else ""), path.suffix))
        return FileResponse(path, media_type=media_types[kind], headers={"Cache-Control": "no-store"}, filename=filename,
                            content_disposition_type="attachment" if kind.endswith("_file") or kind in {"pdf", "english_pdf", "english_html", "original_image"} else "inline")

    return routes
