"""Real local browser, real files, local FastAPI. No account, model or live recruitment traffic."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import time
from urllib.parse import urlsplit
import uuid

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from playwright.sync_api import BrowserType, Error as BrowserError

from jobsearch_agents.actions.common import ActionContext
from jobsearch_agents.delivery.boss_favorites import favorite_job_links
from jobsearch_agents.delivery.filenames import native_path
from jobsearch_agents.delivery.resume import render_preview
from jobsearch_agents.web import create_app
from recruitment_service import chat, pdf, RecruitmentService
from recruitment_service.browser import SITES, job_id
from recruitment_service.listings import BOSS
from recruitment_service.receipts import read_asset


PAGE = Path(__file__).with_name("fixtures") / "recruiting.html"
CHANNEL = os.environ.get("JOBSEARCH_CHECK_BROWSER", "msedge")


def wait_for_task(service, identifier):
    deadline = time.monotonic() + 65
    while time.monotonic() < deadline:
        result = service.get("tasks", identifier)
        if result["status"] not in {"running", "queued"}:
            assert result["status"] == "completed", result.get("error")
            return result["result"]
        time.sleep(.05)
    pytest.fail("本地任务没有完成")


def seed(service, key):
    folder = service.root / "packages" / key
    folder.mkdir(parents=True)
    path = folder / "sample.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((40, 60), "Fictional applicant - " + key)
        path.write_bytes(document.tobytes())
    image = render_preview(path, {})
    job = dict(id=key, platform="boss", url=f"{BOSS}/job_detail/{key}.html", title="开发岗 " + key,
               company="示例企业 " + key, jd_path=key + ".md", match={"status": "pending"})
    service.save("jobs", key, job)
    item = dict(job, job_id=key, status="ready", greeting="您好，申请示例岗位 " + key, created_at="2026-01-01",
                operation_id=uuid.uuid4().hex, checks={"human_edited": True})
    for field, source in (("pdf", path), ("image", image)):
        item[field] = str(source)
        item[field + "_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    service.save("packages", key, item)
    return dict(pdf=item["pdf_sha256"], image=item["image_sha256"], greeting=item["greeting"], url=item["url"])


def task(client, service, endpoint, data):
    response = client.post("/api/delivery/" + endpoint, json=data)
    assert response.status_code == 202, response.text
    return wait_for_task(service, response.json()["id"])


@pytest.fixture
def offline_browser(tmp_path, monkeypatch):
    events, unexpected = [], []
    page_html = PAGE.read_text(encoding="utf-8")

    launch_browser = BrowserType.launch_persistent_context
    profile = tmp_path / "runs" / "delivery" / "recruitment" / "browser-profile"

    def launch(browser_type, user_data_dir, **options):
        # Keep the production driver, profile path and channel. Never use an existing login.
        assert Path(user_data_dir) == native_path(profile)
        assert options["channel"] == CHANNEL and options["headless"] is False
        options.update(headless=True, offline=True, service_workers="block")
        try:
            context = launch_browser(browser_type, user_data_dir, **options)
        except BrowserError as error:
            if "JOBSEARCH_CHECK_BROWSER" not in os.environ and ("not found" in str(error) or "doesn't exist" in str(error)):
                pytest.skip("未安装 Edge，本地自检可指定浏览器")
            raise

        def local(route):
            request = route.request
            url = urlsplit(request.url)
            if url.netloc in SITES.values() and request.method == "GET" and request.resource_type == "document":
                route.fulfill(content_type="text/html; charset=utf-8", body=page_html)
            elif url.path == "/favicon.ico":
                route.abort()
            else:
                unexpected.append((request.method, url.netloc, url.path))
                route.abort()

        def message(log):
            if log.text.startswith("fixture:"):
                events.append(json.loads(log.text.removeprefix("fixture:")))

        context.route("**/*", local)
        context.on("console", message)
        return context

    monkeypatch.setattr(BrowserType, "launch_persistent_context", launch)
    # Exercise the fallback used on a Windows installation without Poppler.
    find = shutil.which
    monkeypatch.setattr(shutil, "which", lambda cmd, *a, **kw: None if cmd == "pdftoppm" else find(cmd, *a, **kw))
    monkeypatch.setenv("JOBSEARCH_DELIVERY_ROOT", str(tmp_path / "runs" / "delivery"))
    ctx = ActionContext(tmp_path, tmp_path)
    ctx.evaluated_dir.mkdir(parents=True)
    app = create_app(ctx, tmp_path / "runs", recruitment_channel=CHANNEL)
    service = app.state.delivery
    external_monitor = service.root / "attachments.enabled"
    external_monitor.touch()
    with TestClient(app) as client:
        snapshot = client.get("/api/delivery").json()
        assert snapshot["configured"] and snapshot["recruitment_service"] == "bundled"
        assert not (service.root / "settings.json").exists()
        assert not snapshot.get("attachment_monitor")
        for enabled in (True, False):
            response = client.post("/api/delivery/attachments/monitor", params={"enabled": enabled})
            assert response.json() == {"enabled": enabled}
            assert external_monitor.exists()
            assert bool(client.get("/api/delivery").json().get("attachment_monitor")) == enabled
        status = client.get("/api/delivery/connection").json()
        assert not status["initialized"] and not status["logged_in"] and status["pdf_first"]
        assert not profile.exists()
        logged_out = client.post("/api/delivery/search", json={"keywords": ["示例"], "import_only": True})
        assert logged_out.status_code == 409 and "登录" in logged_out.json()["detail"]
        assert not service.list("tasks") and not profile.exists()
        # Check launch directly so a missing system browser is reported by pytest on the calling thread.
        assert service.bridge().call("POST", "login")["logged_in"]
        assert profile.is_dir()
        assert task(client, service, "login?platform=boss", {})["logged_in"]
        yield client, service, events
    assert service.recruitment.browser.context is None
    assert unexpected == []


def test_search_and_favorites_without_model_or_personal_files(offline_browser):
    client, service, events = offline_browser
    request = {"keywords": ["Python"], "limit": 1, "import_only": True}
    result = task(client, service, "search", request)
    assert len(result["imported"]) == 1
    first = service.get("jobs", result["imported"][0])
    assert first["match"]["status"] == "pending"
    assert "编写单元测试" in Path(first["jd_path"]).read_text(encoding="utf-8")
    assert not task(client, service, "search", request)["imported"]
    favorites = task(client, service, "imports/boss-favorites", {"pages": 1})
    assert len(favorites["imported"]) == favorites["skipped"] == 1 and not favorites["failures"]
    assert {item["title"] for item in service.list("jobs")} == {"开发岗 alpha", "开发岗 bravo"}
    for platform in ("liepin", "nowcoder", "shixiseng"):
        assert task(client, service, "login?platform=" + platform, {})["logged_in"]
        result = task(client, service, "search", {**request, "platform": platform})
        item = service.get("jobs", result["imported"][0])
        assert item["platform"] == platform and item["company"] == "示例企业"
        assert item["title"] == "示例开发实习" and "维护示例程序" in item["description"]
    assert not service.list("packages") and events == []


def test_challenge_stops_whole_batch_before_contact(offline_browser):
    client, service, events = offline_browser
    keys = ["challenge", "bravo"]
    approvals = {key: seed(service, key) for key in keys}
    result = task(client, service, "boss-batch", dict(package_ids=keys, boss_batch=approvals))
    assert result["remaining"] == 1 and "人工验证" in result["items"][0]["error"]
    assert all(service.get("packages", key)["status"] == "ready" for key in keys)
    assert events == []


def test_offline_batch(offline_browser):
    client, service, events = offline_browser
    bridge = service.bridge()
    result = bridge.call("POST", "search", {"keywords": ["Python"], "limit": 2, "city": "101010100"})
    assert [job["platform_id"] for job in result] == ["alpha", "bravo"]
    assert result[1]["description"] == "编写单元测试，参加技术评审。"
    saved = favorite_job_links(bridge.call("GET", "favorites?pageNumber=1"), 1)
    assert list(saved) == ["alpha", "bravo"]
    assert events == []
    approvals = {key: seed(service, key) for key in saved}
    payload = dict(package_ids=list(saved), boss_batch=approvals)
    with Image.open(service.get("packages", "bravo")["image"]) as png:
        assert png.format == "PNG" and 2199 <= max(png.size) <= 2201
    assert client.post("/api/delivery/boss-batch", json={"package_ids": list(saved)}).status_code == 422
    assert client.post("/api/delivery/send", json={"package_ids": list(saved)}).status_code == 422
    stale = {**approvals, "alpha": {**approvals["alpha"], "greeting": "未经确认的修改"}}
    assert client.post("/api/delivery/boss-batch", json={**payload, "boss_batch": stale}).status_code == 409
    assert events == []
    result = task(client, service, "boss-batch", payload)
    assert [i["status"] for i in result["items"]] == ["sent", "sent"], result
    assert [row[0] for row in events] == ["contact", "upload", "pdf", "greeting", "contact", "image", "greeting"]
    assert events[1][1] == events[2][2] and events[1][2] == approvals["alpha"]["pdf"]
    assert events[3] == ["greeting", "alpha", approvals["alpha"]["greeting"]]
    assert events[5] == ["image", "bravo", approvals["bravo"]["image"]]
    assert events[6] == ["greeting", "bravo", approvals["bravo"]["greeting"]]
    assert len(service.application_rows()) == 2
    for key in saved:
        package = service.get("packages", key)
        receipt = bridge.call("GET", "receipts/" + package["operation_id"])
        assert receipt == package["receipt"] and receipt["greeting_sent"] is True
        assert receipt["pdf_sent"] != receipt["image_sent"]
        assert all(k not in receipt for k in ("url", "greeting", "company", "image_path"))
    assert client.post("/api/delivery/boss-batch", json=payload).status_code == 409
    assert len(events) == 7


def test_unconfirmed_or_wrong_recipient_never_resends(offline_browser, monkeypatch):
    client, service, events = offline_browser
    monkeypatch.setattr(pdf, "CONFIRM_TIMEOUT_MS", 600)
    monkeypatch.setattr(chat, "HISTORY_WAIT_MS", 180)
    monkeypatch.setattr(chat, "SEND_TIMEOUT_MS", 2_000)
    keys = ["lost", "prior", "mismatch", "badimage", "switched", "auto"]
    approvals = {key: seed(service, key) for key in keys}
    result = task(client, service, "boss-batch", dict(package_ids=keys, boss_batch=approvals))
    states = {row["id"]: row["status"] for row in result["items"]}
    assert states == {key: "ready" if key == "prior" else "needs_verification" for key in keys}, result
    assert not [e for e in events if e[0] == "greeting"]
    assert [e[1] for e in events if e[0] == "image"] == ["badimage", "switched"]
    assert [e[1] for e in events if e[0] == "pdf"] == ["lost"]
    assert ["contact", "prior"] not in events
    assert service.get("packages", "lost")["receipt"]["pdf_attempted"] is True
    before = list(events)
    task(client, service, "verify", {"package_ids": ["lost", "badimage"]})
    assert service.get("packages", "lost")["status"] == "needs_verification"
    assert events == before
    assert not service.application_rows()


def test_blocked_button_and_full_inventory_use_images(offline_browser, monkeypatch):
    client, service, events = offline_browser
    monkeypatch.setattr(chat, "HISTORY_WAIT_MS", 120)
    monkeypatch.setattr(chat, "STABLE_IMAGE_MS", 300)
    keys = ["tooltip", "full"]
    approvals = {key: seed(service, key) for key in keys}
    result = task(client, service, "boss-batch", dict(package_ids=keys, boss_batch=approvals))
    assert [row["status"] for row in result["items"]] == ["sent", "sent"], result
    assert [e[0] for e in events] == ["contact", "image", "greeting"] * 2


def test_origin_and_material_checks(tmp_path):
    for url in ("http://www.zhipin.com/job_detail/x.html", "https://www.zhipin.com.example.org/job_detail/x.html",
                "https://www.zhipin.com:4000/job_detail/x.html", "https://www.zhipin.com/user/x.html"):
        with pytest.raises(ValueError):
            job_id(url)
    outside = tmp_path / "personal.pdf"
    outside.write_bytes(b"%PDF-private")
    sha = hashlib.sha256(outside.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="当前工作台"):
        read_asset(tmp_path, str(outside), sha, "pdf")
    pdf_dir = tmp_path / "packages"
    pdf_dir.mkdir()
    inside = pdf_dir / "saved.pdf"
    inside.write_bytes(outside.read_bytes())
    with pytest.raises(ValueError, match="已确认版本"):
        read_asset(tmp_path, str(inside), "changed", "pdf")
    service = RecruitmentService(tmp_path, CHANNEL)
    try:
        with pytest.raises(ValueError, match="投递编号"):
            service.call("GET", "receipts/../example")
        with pytest.raises(ValueError, match="登录"):
            service.call("POST", "deliver", {})
        assert not (tmp_path / "recruitment").exists()
    finally:
        service.close()
