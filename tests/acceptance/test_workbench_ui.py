"""用构建后的工作台和临时 SQLite 检查布局，全程不访问招聘平台。"""

import hashlib
from pathlib import Path
from urllib.parse import urlsplit

import pymupdf
import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Error, expect, sync_playwright

from jobsearch_agents.actions.common import ActionContext
from jobsearch_agents.web import create_app


ROOT = Path(__file__).resolve().parents[2]


def _seed(service, root):
    html = root / "sample.html"
    html.write_text('<html><head></head><body><main class="sheet"><h1>示例简历</h1></main></body></html>',
                    encoding="utf-8")
    pdf, image = root / "sample.pdf", root / "sample.png"
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((64, 64), "Example")
        page.get_pixmap().save(image)
        document.save(pdf)
    for index in range(6):
        key = f"demo{index}"
        job = dict(id=key, company=f"示例企业 {index}", title=f"开发岗 {index}", platform="boss",
                   description="用 Python 开发工具", city="北京", match={"status": "pending"},
                   url=f"https://www.zhipin.com/job_detail/{key}.html")
        if index < 2:
            job["match"] = dict(eligible=True, reason="具备相关项目经历", evidence="示例项目")
            package = dict(job, job_id=key, status="ready", greeting=f"示例问候 {index}",
                           created_at="2026-01-01T12:00:00", html=str(html))
            for field, path in (("image", image), ("pdf", pdf)):
                package[field] = str(path)
                package[field + "_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            service.save("packages", key, package)
        service.save("jobs", key, job)


@pytest.mark.skipif(not (ROOT / "frontend/dist/index.html").is_file(), reason="先构建工作台前端")
def test_workspace_navigation_and_submission_guard(tmp_path):
    app = create_app(ActionContext(tmp_path, tmp_path), tmp_path / "runs")
    _seed(app.state.delivery, tmp_path)
    assert not app.state.delivery.snapshot()["configured"]
    failures = []

    with TestClient(app) as client, sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel="msedge")
        except Error as exc:
            if "not found" in str(exc) or "doesn't exist" in str(exc):
                pytest.skip("未安装 Edge")
            raise

        # 所有页面资源和 API 都交给本地 FastAPI 处理，阻断外部请求与写入。
        def local_read(route):
            request = route.request
            url = urlsplit(request.url)
            if url.netloc != "testserver" or request.method != "GET":
                failures.append((request.method, url.path))
                route.abort()
                return
            response = client.get(url.path + ("?" + url.query if url.query else ""))
            if response.status_code >= 400:
                failures.append((response.status_code, url.path))
            route.fulfill(body=response.content, content_type=response.headers["content-type"],
                          status=response.status_code)

        page = browser.new_page(viewport={"width": 1366, "height": 768}, reduced_motion="reduce")
        page.route("**/*", local_read)
        page.on("pageerror", lambda error: failures.append(str(error)))
        page.goto("http://testserver/")
        sidebar = page.locator("#job-list")
        expect(sidebar.locator(".job-list-item")).to_have_count(6)
        page.keyboard.press("Control+k")
        search = page.get_by_role("searchbox")
        expect(search).to_be_focused()
        search.fill("开发岗 1")
        expect(sidebar.locator(".job-list-item")).to_have_count(1)
        sidebar.locator(".job-list-item").click()
        expect(page.locator("h1")).to_have_text("开发岗 1")
        search.fill("")
        page.get_by_role("button", name="放大编辑").click()
        sheet = page.frame_locator("iframe").locator(".sheet")
        sheet.focus()
        page.keyboard.press("Escape")
        expect(page.get_by_role("button", name="放大编辑")).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 844})
        expect(sidebar).not_to_be_visible()
        page.get_by_role("button", name="岗位与材料").click()
        page.get_by_role("button", name="申请材料").click()
        expect(page.get_by_label("打招呼语", exact=True)).to_have_value("示例问候 1")
        page.get_by_role("button", name="切换岗位列表").click()
        sidebar.get_by_role("button", name="BOSS 批量投递").click()
        dialog = page.get_by_role("dialog")
        expect(dialog.get_by_role("checkbox")).to_have_count(2)
        dialog.get_by_role("button", name="全选").click()
        expect(dialog.get_by_role("button", name="确认并投递 2 个岗位")).to_be_disabled()
        assert dialog.evaluate("node => node.scrollWidth <= node.clientWidth")
        page.keyboard.press("Escape")
        expect(dialog).not_to_be_visible()
        assert not failures
        assert not app.state.delivery.snapshot()["tasks"]
        browser.close()
