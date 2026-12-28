import json
import shutil
import subprocess
import unicodedata
import uuid
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Annotated

import pdfplumber
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from PIL import Image
from playwright.sync_api import sync_playwright
from pydantic import BaseModel, ConfigDict, Field
from pypdf import PdfReader

from ..actions.common import REPO_ROOT, RUNS_DIR
from ..resume_sources import ResumePreferences, conditional_experience_issues
from .concurrency import RENDER_BROWSERS
from .rendering import merge_resume_content
from .filenames import browser_file_uri, filesystem_path


MIN_FILL_PERCENT = 95
MAX_FILL_PERCENT = 100


class Education(BaseModel):
    model_config = ConfigDict(extra="forbid")
    school: str
    dates: str
    degree: str
    gpa: str


class Project(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    role: str
    link: str = ""
    tech_stack: list[str] = Field(default_factory=list,
        description="用于该项目且能在自身事实档案中逐字核对的核心技术名称，按岗位相关性排序")
    bullets: list[Annotated[str, Field(min_length=1)]] = Field(min_length=2, max_length=4,
                              description="按JD组织的技术贡献要点，每条用简短标题与具体工程动作展开实现机制、设计取舍及可验证成果")


class ResumePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    intention: str
    phone: str
    email: str
    github: str
    availability: str
    education: list[Education] = Field(min_length=1)
    projects: list[Project] = Field(min_length=2, max_length=3)
    awards: list[str] = Field(max_length=12)
    skills: list[str] = Field(min_length=2,
                              description="每项使用分类名称、中文冒号与具体技能，类别遵循个人偏好并按JD补充")
    greeting: str = Field(min_length=1, max_length=500)

def normalize(value: str) -> str:
    # PDF 字体可能将居中点映射为数学居中点，按等价字形核对正文。
    return "".join(unicodedata.normalize("NFKC", value).replace("∙", "·").split())


def resume_preference_issues(plan: ResumePlan, preferences: ResumePreferences, job: str = "") -> list[str]:
    issues = conditional_experience_issues(plan.model_dump_json(), job, preferences)
    if preferences.fixed_awards and plan.awards != preferences.fixed_awards:
        issues.append("获奖与语言必须逐字采用固定条目及顺序：" + json.dumps(preferences.fixed_awards, ensure_ascii=False))
    skills = normalize(" ".join(plan.skills)).casefold()
    for required in preferences.required_skills:
        if normalize(required).casefold() not in skills:
            issues.append(f"专业技能必须包含已确认表述：{required}")
    categories = {skill.partition("：")[0].strip() for skill in plan.skills if "：" in skill}
    for category in preferences.skill_categories:
        if category not in categories:
            issues.append(f"专业技能需要单独列出分类：{category}")
    if preferences.skill_categories and any("：" not in skill for skill in plan.skills):
        issues.append("专业技能每项需要采用分类名称、中文冒号与具体技能的格式")
    return issues


def write_resume_html(plan: ResumePlan, output: Path, body_font_pt: float = 10.5,
                      render_source: tuple[str, dict] | None = None) -> Path:
    output = filesystem_path(output)
    output.mkdir(parents=True, exist_ok=False)
    template_dir = REPO_ROOT / "jobsearch_agents" / "delivery" / "templates"
    environment = Environment(loader=FileSystemLoader(template_dir), undefined=StrictUndefined,
                              autoescape=True, trim_blocks=True, lstrip_blocks=True)
    template = environment.get_template("resume.html.j2")
    source = template.render(**plan.model_dump(), body_font_pt=body_font_pt, existing_main="", existing_styles="")
    if render_source:
        current, previous = render_source
        main, styles = merge_resume_content(current, source, previous, plan.model_dump())
        source = template.render(**plan.model_dump(), body_font_pt=body_font_pt, existing_main=main, existing_styles=styles)
    source_path = output / "简历.content.html"
    source_path.write_text(source, encoding="utf-8")
    (output / "resume.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    (output / "打招呼语.md").write_text(plan.greeting, encoding="utf-8")
    node = shutil.which("node")
    if node is None:
        raise FileNotFoundError("生成 ASu 可编辑简历需要 Node.js")
    builder = REPO_ROOT / "third_party" / "asu-skills" / "scripts" / "build-asu-resume.mjs"
    html = output / "简历.html"
    subprocess.run([node, str(builder), str(source_path), str(html)],
                   check=True, capture_output=True, text=True, encoding="utf-8")
    return html


def fit_resume_layout(plan: ResumePlan, root: Path, browser_channel: str,
                      render_source: tuple[str, dict] | None = None) -> dict:
    layouts = []
    html = write_resume_html(plan, root / "measurement", body_font_pt=10.5, render_source=render_source)
    with RENDER_BROWSERS, sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=browser_channel, headless=True)
        try:
            page = browser.new_page(viewport={"width": 718, "height": 1066}, locale="zh-CN")
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(browser_file_uri(html), wait_until="load")
            page.evaluate("document.fonts.ready")
            page.emulate_media(media="print")
            style = page.add_style_tag(content="body {font-size:10.5pt;}")
            primary_fonts = (10.5, 10.75, 11, 10.25, 10, 9.75, 9.5, 9.25, 9)
            fonts = (*primary_fonts, *(9 + index / 8 for index in range(17) if 9 + index / 8 not in primary_fonts))
            for font_pt in fonts:
                style.evaluate("(element, font) => element.textContent = `body {font-size:${font}pt;}`", font_pt)
                layout = measure_resume_page(page)
                layout["body_font_pt"] = font_pt
                layouts.append(layout)
            if errors:
                raise ValueError(f"简历编辑脚本执行失败：{errors}")
        finally:
            browser.close()
    (root / "measurements.json").write_text(json.dumps(layouts, ensure_ascii=False, indent=2), encoding="utf-8")
    valid = [item for item in layouts if MIN_FILL_PERCENT <= item["fill_percent"] <= MAX_FILL_PERCENT
             and not item["horizontal_overflow"] and item["min_font_pt"] >= 9]
    return min(valid or layouts, key=lambda item: abs(item["fill_percent"] - 98))


def render_preview(pdf: Path, tools: dict) -> Path:
    """生成首张预览图。保留已配置的 Poppler，新安装也能直接导出。"""
    preview = pdf.with_suffix(".png")
    pdftoppm = tools.get("pdftoppm") or shutil.which("pdftoppm")
    if pdftoppm:
        subprocess.run([pdftoppm, "-png", "-scale-to", "2200", "-singlefile",
                        str(pdf), str(pdf.with_suffix(""))], check=True, capture_output=True)
    else:
        import pymupdf
        with pymupdf.open(pdf) as document:
            page = document[0]
            scale = 2200 / max(page.rect.width, page.rect.height)
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            preview.write_bytes(pixmap.tobytes("png"))
    with Image.open(preview) as image:
        image.verify()
    return preview


def render_resume(plan: ResumePlan, output: Path, tools: dict,
                  progress: Callable[[str], None] | None = None, body_font_pt: float | None = None,
                  render_source: tuple[str, dict] | None = None) -> dict:
    if progress:
        progress("正在排版与导出简历…")
    if body_font_pt is None:
        trial = RUNS_DIR / "resume-layout" / uuid.uuid4().hex
        selected = fit_resume_layout(plan, trial, tools.get("browser_channel", "msedge"), render_source=render_source)
        body_font_pt = selected["body_font_pt"]
    html = write_resume_html(plan, output, body_font_pt=body_font_pt, render_source=render_source)
    pdf = output / "简历.pdf"
    layout = export_resume_pdf(html, pdf, tools.get("browser_channel", "msedge"))
    layout["body_font_pt"] = body_font_pt
    if progress:
        progress("正在检查导出文件与生成预览…")
    checks = verify_resume_pdf(plan, pdf)
    render_preview(pdf, tools)
    checks.update(layout=layout, template="ASu", editable_html=True)
    (output / "checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"pdf": str(pdf), "image": str(output / "简历.png"), "html": str(html),
            "source": str(output / "简历.content.html"), "greeting": plan.greeting, "checks": checks}


def export_resume_pdf(html: Path, pdf: Path | None, browser_channel: str = "msedge", *, enforce_layout: bool = True) -> dict:
    errors = []
    with RENDER_BROWSERS, sync_playwright() as playwright, closing(playwright.chromium.launch(channel=browser_channel, headless=True)) as browser:
        page = browser.new_page(viewport={"width": 718, "height": 1066}, locale="zh-CN")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(browser_file_uri(html), wait_until="load")
        page.evaluate("document.fonts.ready")
        page.emulate_media(media="print")
        layout = measure_resume_page(page)
        if errors:
            raise ValueError(f"简历编辑脚本执行失败：{errors}")
        if pdf is None:
            return layout
        if enforce_layout and (layout["horizontal_overflow"] or layout["fill_percent"] > MAX_FILL_PERCENT or layout["min_font_pt"] < 9):
            raise ValueError("简历文字超出页面或字号小于9pt，请调整正文后重新导出")
        if enforce_layout and layout["fill_percent"] < MIN_FILL_PERCENT:
            raise ValueError(f"简历底部留白过大（正文占用{layout['fill_percent']}%），请补充相关内容后重新导出")
        page.pdf(path=str(pdf), prefer_css_page_size=True, print_background=True,
                 display_header_footer=False)
    return layout


def measure_resume_page(page) -> dict:
    return page.evaluate("""() => {
            const sheet = document.querySelector('main.sheet');
            const elements = [...sheet.querySelectorAll('*')].filter(element => {
                const rect = element.getBoundingClientRect();
                const style = getComputedStyle(element);
                return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden'
                    && [...element.childNodes].some(node => node.nodeType === Node.TEXT_NODE && node.textContent.trim());
            });
            const bounds = sheet.getBoundingClientRect();
            const bottom = Math.max(...elements.map(element => element.getBoundingClientRect().bottom));
            const available = 282 * 96 / 25.4;
            return {
                fill_percent: Math.round((bottom - bounds.top) / available * 1000) / 10,
                available_height_px: available,
                project_blocks: [...sheet.querySelectorAll('article.project')].flatMap((article, index) =>
                    [...article.querySelectorAll('ul li')].map((item, bullet) => ({
                        path: `/plan/projects/${index}/bullets/${bullet}`,
                        height_px: item.getBoundingClientRect().height,
                        characters: item.textContent.trim().length
                    }))),
                min_font_pt: Math.min(...elements.map(element => parseFloat(getComputedStyle(element).fontSize))) * 0.75,
                horizontal_overflow: elements.some(element => {
                    const rect = element.getBoundingClientRect();
                    return rect.left < bounds.left - 1 || rect.right > bounds.right + 1;
                })
            };
        }""")


def verify_resume_pdf(plan: ResumePlan, pdf: Path) -> dict:
    expected = [plan.name, plan.intention, plan.phone, plan.email, plan.availability]
    expected += [item.school for item in plan.education] + [item.degree for item in plan.education]
    expected += [project.name for project in plan.projects]
    expected += [f"GPA：{item.gpa}" for item in plan.education if item.gpa]
    expected += [bullet for project in plan.projects for bullet in project.bullets] + plan.awards + plan.skills
    expected += [term for project in plan.projects for term in project.tech_stack]
    required_links = {link for link in [plan.github, *(item.link for item in plan.projects)] if link}
    return verify_pdf_content(pdf, expected, required_links)


def verify_pdf_content(pdf: Path, expected: list[str], required_links: set[str], *, enforce_layout: bool = True) -> dict:
    reader = PdfReader(pdf)
    if enforce_layout and len(reader.pages) != 1:
        raise ValueError(f"简历生成了 {len(reader.pages)} 页，需要调整正文长度")
    page = reader.pages[0]
    if abs(float(page.mediabox.width) - 595.28) > 1 or abs(float(page.mediabox.height) - 841.89) > 1:
        raise ValueError("简历页面必须为 A4")
    text = normalize("".join(item.extract_text() for item in reader.pages))
    if any(normalize(item) not in text for item in expected):
        raise ValueError("PDF 正文存在缺失内容")
    if enforce_layout:
        with pdfplumber.open(pdf) as document:
            for char in document.pages[0].chars:
                if not (0 <= char["x0"] <= char["x1"] <= 595.29 and 0 <= char["top"] <= char["bottom"] <= 841.90):
                    raise ValueError("简历文字超出页面边界")
    links = {str(item.get_object().get("/A", {}).get("/URI", ""))
             for current in reader.pages for item in current.get("/Annots", [])}
    if not required_links <= links:
        raise ValueError("PDF 缺少简历链接")
    return {"pages": len(reader.pages), "a4": True, "all_text": True, "links": True, "bounds": True if enforce_layout else None}
