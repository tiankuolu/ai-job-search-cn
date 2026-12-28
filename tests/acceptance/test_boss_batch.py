# 通过本机回环地址验证任务队列、SQLite、文件和 HTTP 回执，不联系招聘平台。
import hashlib
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pymupdf
import pytest

from jobsearch_agents.actions.common import ActionContext
from jobsearch_agents.delivery.service import DeliveryService
from jobsearch_agents.delivery.routes import SendRequest


def test_batch_receipts_and_approvals(tmp_path):
    sent = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, payload):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def do_GET(self):
            self.reply({"logged_in": True, "pdf_first": True})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            sent.append(body)
            key = body["greeting"]
            self.reply({"operation_id": body["operationId"], "pdf_sent": key != "image",
                        "pdf_attempted": key != "image", "image_sent": key == "image",
                        "resume_sha256": "wrong" if key == "wrong" else body["pdfSha256"],
                        "greeting_sent": key != "partial"})

    ctx = ActionContext(tmp_path, tmp_path)
    ctx.evaluated_dir.mkdir(parents=True)
    service = DeliveryService(ctx, tmp_path)
    pdf = tmp_path / "test.pdf"
    image = tmp_path / "test.png"
    with pymupdf.open() as doc:
        doc.new_page().get_pixmap().save(image)
        doc.save(pdf)
    approvals = {}
    for key in ("pdf", "wrong", "partial", "image"):
        job = dict(id=key, company=key, title=key, platform="boss", jd_path=key+".md",
                   url=f"https://www.zhipin.com/job_detail/{key}.html")
        service.save("jobs", key, job)
        p = dict(job, job_id=key, greeting=key, created_at="2026", status="ready",
                 operation_id=hashlib.sha256(key.encode()).hexdigest()[:32], checks={"human_edited": True})
        for kind, path in (("pdf", pdf), ("image", image)):
            p[kind] = str(path)
            p[kind+"_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        service.save("packages", key, p)
        approvals[key] = dict(pdf=p["pdf_sha256"], image=p["image_sha256"], greeting=key, url=p["url"])
    with pytest.raises(ValueError):
        service.check_batch_item("pdf", dict(approvals["pdf"], greeting="changed"))
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        (tmp_path / "settings.json").write_text(json.dumps({
            "bridge_url": f"http://127.0.0.1:{server.server_port}", "bridge_token": "test"}))
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            body = SendRequest(package_ids=list(approvals), boss_batch=approvals)
            task = service.submit("deliver", body.model_dump())
            service.executor.shutdown()
        finally:
            server.shutdown()
    result = service.get("tasks", task["id"])
    assert result["status"] == "completed", result
    assert [x["greeting"] for x in sent] == list(approvals)
    assert [x["status"] for x in result["result"]["items"]] == [
        "sent", "needs_verification", "needs_verification", "sent"]
    assert len(service.application_rows()) == 2


def test_short_project_name_requires_unique_heading():
    from jobsearch_agents.delivery.keyword_placement import project_facts
    facts = {"A-01": "# 星图｜文献助手", "B-01": "# 星图谱｜检索工具"}
    assert list(project_facts("星图", facts)) == ["A-01"]
    assert not project_facts("星图", {**facts, "C-01": "# 星图|其他工具"})
