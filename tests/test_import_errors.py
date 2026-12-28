import socket

import httpx
import openai
from fastapi import FastAPI
from fastapi.testclient import TestClient

from jobsearch_agents.actions.common import default_context
from jobsearch_agents.delivery.routes import model_service_error, router
from jobsearch_agents.delivery.service import DeliveryService


REQUEST = httpx.Request("POST", "https://gateway.example.invalid/v1/chat/completions")
RISK_ID = "00000000-0000-4000-8000-000000000001"
REVIEW_URL = f"https://gateway.example.invalid/ui?section=risk&request_id={RISK_ID}"


def test_gateway_risk_confirmation_is_reported_with_review_url():
    message = "请在测试平台确认此次请求。"
    error = openai.ConflictError(
        "Error code: 409",
        response=httpx.Response(409, request=REQUEST),
        body={
            "error": {
                "code": "risk_confirmation_required",
                "message": message,
                "risk_id": RISK_ID,
                "review_url": REVIEW_URL,
            }
        },
    )
    failure = model_service_error(error)
    assert failure.status_code == 502
    assert failure.detail == f"模型服务请求失败：{message}（确认地址：{REVIEW_URL}）"


def test_gateway_error_without_review_url_keeps_its_message():
    error = openai.BadRequestError("Error code: 400", response=httpx.Response(400, request=REQUEST),
                                   body={"error": {"message": "Invalid request", "type": "invalid_request_error"}})
    failure = model_service_error(error)
    assert failure.status_code == 502
    assert failure.detail == "模型服务请求失败：Invalid request"


def test_connection_failure_is_reported_with_client_message():
    failure = model_service_error(openai.APITimeoutError(request=REQUEST))
    assert failure.status_code == 502
    assert failure.detail == "模型服务请求失败：Request timed out."


def test_file_import_reports_model_service_failure_to_the_page(tmp_path, monkeypatch):
    # 模型地址指向本机一个没有服务监听的端口，连接被拒绝后页面得到具体原因
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    monkeypatch.setenv("JOBSEARCH_DELIVERY_ROOT", str(tmp_path / "settings"))
    monkeypatch.setenv("JOBSEARCH_LLM_BASE_URL", f"http://127.0.0.1:{port}/v1")
    monkeypatch.setenv("JOBSEARCH_LLM_MODEL", "unreachable")
    monkeypatch.setenv("JOBSEARCH_LLM_API_KEY", "unreachable")
    monkeypatch.delenv("JOBSEARCH_DEEPSEEK_ENV_FILE", raising=False)
    service = DeliveryService(default_context(), tmp_path / "delivery")
    app = FastAPI()
    app.include_router(router(service))
    try:
        with TestClient(app) as client:
            response = client.post("/api/delivery/imports/extract", files={"file": (
                "岗位.md", "# 岗位\n\n职责：开发 AI 应用\n\n要求：熟悉 Python".encode("utf-8"), "text/markdown")})
            assert response.status_code == 502, response.text
            assert response.json()["detail"] == "模型服务请求失败：Connection error."
    finally:
        service.executor.shutdown(wait=True)
