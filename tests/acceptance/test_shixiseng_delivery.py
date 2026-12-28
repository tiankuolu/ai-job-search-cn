"""Exercise real Edge, PDF, file chooser, download and SQLite with isolated pages."""
import base64
import tempfile
from threading import Event
from time import monotonic, sleep
from pathlib import Path

import pymupdf
import pytest

from jobsearch_agents.actions.common import ActionContext
from jobsearch_agents.delivery.attachments import digest
from jobsearch_agents.delivery.service import DeliveryService
from jobsearch_agents.delivery.shixiseng import handle, listing, unique


def test_listing():
    assert listing("https://www.shixiseng.com/intern/inn_abc?pcm=a") == "inn_abc"
    assert not listing("https://www.shixiseng.com.evil.test/intern/inn_abc")


@pytest.mark.parametrize("mode", ["success", "already_applied", "lost_receipt", "manual", "cancelled"])
def test_isolated_delivery(mode):
    root = Path(".artifacts")
    root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, ignore_cleanup_errors=True) as folder:
        path = Path(folder).resolve()
        ctx = ActionContext(path, path)
        ctx.evaluated_dir.mkdir(parents=True)
        (path / "candidate.md").write_text("- 姓名：Alice\n- 邮箱：alice@example.org\n| 2025-2028 | Example | 硕士", encoding="utf8")
        service = DeliveryService(ctx, path)
        (path / "packages").mkdir()
        html = path / "packages/source.html"
        html.write_text("Alice", encoding="utf8")
        pdf = path / "packages/source.pdf"
        with pymupdf.open() as doc:
            doc.new_page().insert_text((50, 50), "Alice  TestJob  alice@example.org")
            doc.save(pdf)
        job = dict(id="j", url="https://www.shixiseng.com/intern/inn_example", title="TestJob",
                   company="Example", jd_path=str(path / "example.md"), platform="shixiseng")
        package = dict(job, id="p", job_id="j", html=str(html), pdf=str(pdf), html_sha256=digest(html),
                       pdf_sha256=digest(pdf), status="ready", created_at="2026", operation_id="op")
        service.save("jobs", "j", job)
        service.save("packages", "p", package)
        service.save("packages", "old", dict(package, id="old", created_at="2025"))
        with pytest.raises(ValueError, match="最新版"):
            unique(service, job, service.get("packages", "old"))
        record = {"id": "local", "status": "running"}
        state = {"wrong": True, "submitted": 0}
        icon = base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><circle cx="10" cy="10" r="10" fill="#5699ee"/></svg>').decode()
        pages = {
            "/intern/inn_example": f"""<title>TestJob</title><span>Alice</span><button onclick="dlg.hidden=false">投个简历</button>
              <div hidden id="dlg"><div><span>在线简历</span><a target="_blank" href="https://resume.shixiseng.com/resume/online">修改</a></div>
              <div><span>附件简历</span><button onclick="tick.hidden=false">中文：100%</button>
              <a target="_blank" href="https://resume.shixiseng.com/resume/attachment">修改</a>
              <img id="tick" hidden src="data:image/svg+xml;base64,{icon}"></div>
              <button onclick="if(!tick.hidden)location.href='?submitted'">确认投递</button></div>""",
            "/resume/online": """<span>基础信息</span><span>Alice</span><span>alice@example.org</span>
              <span>附件简历（中）</span><button>上传</button><span>请选择中英文附件</span><span>中文</span>
              <button>确 定</button><span>中文简历已存在,是否覆盖？</span><button onclick="f.click()">确定</button>
              <input type=file id=f><script>
              f.onchange = async () => {
                const file=f.files[0];
                if(file.name!=='TestJob-Alice.pdf')return;
                localStorage.pdf=btoa(String.fromCharCode(...new Uint8Array(await file.arrayBuffer())));
                document.body.innerHTML='<span>上传成功</span>';
              }</script>""",
            "/resume/attachment": """<span>删除</span><a id="save" download="file.pdf">下载</a>
              <script>save.href=URL.createObjectURL(new Blob([Uint8Array.from(atob(localStorage.pdf),c=>c.charCodeAt(0))],
              {type:"application/pdf"}))</script>""",
        }

        def route(r):
            from urllib.parse import urlsplit
            url = urlsplit(r.request.url)
            if url.path == "/intern/inn_example" and state.get("applied"):
                return r.fulfill(body="<title>TestJob</title><span>Alice</span><span>已投递</span>", content_type="text/html;charset=utf-8")
            if url.path == "/resume/attachment" and mode == "cancelled":
                return r.fulfill(body='<span>删除</span><a download href="/cancelled">下载</a>', content_type="text/html;charset=utf-8")
            if url.path == "/resume/attachment" and state["wrong"]:
                return r.fulfill(body=pages[url.path].replace("atob(localStorage.pdf)", "'wrong'"), content_type="text/html;charset=utf-8")
            if url.query == "submitted":
                state["submitted"] += 1
                if mode == "lost_receipt":
                    return r.fulfill(body="<title>TestJob</title><span>处理中</span>", content_type="text/html;charset=utf-8")
                return r.fulfill(body="<title>TestJob</title><span>投递成功</span>", content_type="text/html;charset=utf-8")
            if url.path not in pages:
                return r.abort()
            r.fulfill(body=pages[url.path], content_type="text/html;charset=utf-8")

        importer = service.url_importer
        try:
            importer.executor.submit(lambda: importer.browser_page().context.route("**/*", route)).result()
            if mode == "manual":
                service.set_manual_delivery("j", True)
                with pytest.raises(ValueError, match="手动"):
                    handle(service, record, package)
                assert not state["submitted"]
                return
            if mode == "already_applied":
                state["applied"] = True
                assert handle(service, record, package)["already_applied"]
                assert service.get("packages", "p")["status"] == "sent"
                assert not state["submitted"]
                return
            if mode == "lost_receipt":
                state["wrong"] = False
                with pytest.raises(ValueError, match="待核实"):
                    handle(service, record, package)
                pending = service.get("packages", "p")
                assert pending["status"] == "needs_verification"
                with pytest.raises(ValueError, match="已有"):
                    handle(service, record, pending)
                with pytest.raises(ValueError, match="不会重发"):
                    handle(service, record, pending, verify=True)
                state["applied"] = True
                service.execute(dict(record, action="verify"), {"package_ids": ["p"]})
                assert service.get("packages", "p")["status"] == "sent"
                assert state["submitted"] == 1
                return
            with pytest.raises(ValueError, match="下载未完成" if mode == "cancelled" else "不一致"):
                handle(service, record, package)
            assert not state["submitted"] and service.get("packages", "p")["status"] == "ready"
            if mode == "cancelled":
                return
            state["wrong"] = False
            # Hold the single browser worker while two send requests race for its slot.
            gate = Event()
            importer.executor.submit(gate.wait, 10)
            try:
                task = service.submit("deliver", {"package_ids": ["p"]})
                with pytest.raises(ValueError, match="招聘浏览器"):
                    service.submit("deliver", {"package_ids": ["p"]})
            finally:
                gate.set()
            deadline = monotonic() + 30
            while monotonic() < deadline:
                task = service.get("tasks", task["id"])
                if task["status"] not in {"queued", "running"}:
                    break
                sleep(0.1)
            assert task["status"] == "completed", task.get("error")
            assert task["result"] == {"delivered": ["p"]}
            assert service.get("packages", "p")["status"] == "sent"
            assert service.application_rows()[0]["stage"] == "已投递"
            with pytest.raises(ValueError, match="已经投递"):
                service.deliver(record, ["p"])
            service.save("jobs", "copy", dict(job, id="copy", url=job["url"]+"?pcm=another", company="Alternative"))
            with pytest.raises(ValueError, match="已有"):
                unique(service, service.get("jobs", "copy"), package)
            assert state["submitted"] == 1
        finally:
            importer.close()
