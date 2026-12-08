"""Local settings, provider discovery and ChatGPT OAuth callbacks."""

from pathlib import Path
from urllib.parse import urlencode, urlsplit
import ipaddress

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from ..config import LLMConfig
from ..model_settings import (PROVIDERS, ModelSettingsInput, endpoint, list_custom_apis,
                              read_api_key, read_model_settings, save_model_settings)
from ..runtime import OpenAICompatClient
from ..runtime.siwc.paths import settings as credential_paths


def _require_loopback(request: Request):
    try:
        address = ipaddress.ip_address(request.client.host if request.client else "")
        if (getattr(address, "ipv4_mapped", None) or address).is_loopback:
            return
    except ValueError:
        pass
    raise HTTPException(403, "ChatGPT 登录需要在运行工作台的同一台电脑上完成")


def _loopback_port(request: Request) -> int:
    origin = urlsplit(request.headers.get("origin") or str(request.base_url))
    if origin.scheme != "http" or origin.hostname not in {"localhost", "127.0.0.1"}:
        raise HTTPException(400, "请从本机 HTTP 地址打开工作台")
    return origin.port or 80


def _provider_failure(error: Exception) -> HTTPException:
    status = (getattr(error, "status_code", None)
              or getattr(getattr(error, "response", None), "status_code", None))
    if isinstance(error, httpx.TimeoutException) or "timeout" in type(error).__name__.lower():
        return HTTPException(504, "模型连接超时，请检查服务与网络")
    if status in {401, 403}:
        return HTTPException(409, "模型服务拒绝授权，请检查 API Key、订阅授权或模型权限")
    if status == 429:
        return HTTPException(429, "模型服务额度不足或调用过于频繁")
    if status == 404:
        return HTTPException(409, "服务找不到模型或接口，请检查模型名称和地址")
    if isinstance(error, RuntimeError) and not status and type(error) is RuntimeError:
        return HTTPException(409, str(error))
    code = f"（HTTP {status}）" if status else ""
    return HTTPException(502, f"模型请求失败{code}，请检查服务地址和模型配置")


def router(root: Path):
    routes = APIRouter(tags=["Model settings"])

    @routes.get("/api/model-settings")
    def get_settings():
        preference = read_model_settings(root)
        config = LLMConfig(root, preference)
        public = preference.model_dump()
        if preference.provider == "environment":
            public.update(model=config.model or "", base_url=config.base_url or "",
                          reasoning_effort=config.reasoning_effort or "auto",
                          thinking_mode=config.thinking_mode or "auto")
        return {**public, "has_api_key": bool(config.api_key), "custom_apis": list_custom_apis(root),
                "providers": [{"id": identifier, "label": label, "base_url": base}
                              for identifier, (label, base) in PROVIDERS.items()]}

    @routes.put("/api/model-settings")
    def put_settings(body: ModelSettingsInput):
        preference = body.preference()
        try:
            if not (body.api_key == "" and preference.provider != "chatgpt"):
                LLMConfig(root, preference, api_key=body.connection_key()).require()
            save_model_settings(root, body)
        except (ValueError, RuntimeError) as error:
            if preference.provider != "environment" or isinstance(error, ValueError):
                raise HTTPException(409, str(error)) from error
            save_model_settings(root, body)
        return get_settings()

    @routes.post("/api/model-settings/test")
    def test_settings(body: ModelSettingsInput):
        try:
            client = OpenAICompatClient(LLMConfig(root, body.preference(), api_key=body.connection_key()))
            result = client.chat([{"role": "user", "content": "hi"}], [])
            choices = result.get("choices") or []
            reply = choices[0]["message"].get("content") if choices else None
        except Exception as error:
            raise _provider_failure(error) from error
        if not isinstance(reply, str) or not reply.strip():
            raise HTTPException(409, "模型已连接，但没有返回文字回复")
        return {"ok": True, "model": client.model, "reply": reply}

    @routes.post("/api/model-settings/models")
    def models(body: ModelSettingsInput):
        import asyncio

        preference = body.preference()
        if preference.provider == "environment":
            model = LLMConfig(root, preference).model
            return {"models": [{"id": model, "label": model}] if model else []}
        try:
            if preference.provider == "chatgpt":
                from ..runtime.siwc.inference import list_models
                with credential_paths.use(root):
                    available = asyncio.run(list_models())
                return {"models": [{"id": item["slug"], "label": item["display_name"]}
                                   for item in available]}
            base = endpoint(preference)
            if preference.provider == "ollama":
                with httpx.Client(timeout=8, trust_env=False) as client:
                    response = client.get(base + "/api/tags")
                    response.raise_for_status()
                return {"models": [{"id": item["name"], "label": item["name"]}
                                   for item in response.json()["models"]]}
            key = body.connection_key()
            if key is None:
                key = read_api_key(root, preference)
            headers = {"Authorization": f"Bearer {key}"} if key else {}
            if preference.provider == "anthropic" and key:
                headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
            with httpx.Client(timeout=10, trust_env=urlsplit(base).hostname not in {"127.0.0.1", "localhost", "::1"}) as client:
                response = client.get(base + "/models", headers=headers)
                response.raise_for_status()
            return {"models": [{"id": item["id"], "label": item.get("display_name") or item["id"]}
                               for item in response.json()["data"] if isinstance(item.get("id"), str)]}
        except Exception as error:
            if type(error).__name__ == "ChatGPTNotConnectedError":
                raise HTTPException(409, "请先连接 ChatGPT 订阅") from error
            raise _provider_failure(error) from error

    @routes.get("/api/model-settings/chatgpt")
    def chatgpt_status():
        from ..runtime.siwc.auth import status

        with credential_paths.use(root):
            return status()

    @routes.post("/api/model-settings/chatgpt/login")
    def login(request: Request):
        from ..runtime.siwc.auth import start_login

        _require_loopback(request)
        with credential_paths.use(root):
            return {"authorization_url": start_login(_loopback_port(request))}

    @routes.get("/auth/callback", include_in_schema=False)
    async def callback(request: Request):
        from ..runtime.siwc.auth import ChatGPTLoginError, complete_login

        _require_loopback(request)
        with credential_paths.use(root):
            try:
                outcome = await complete_login(dict(request.query_params))
            except ChatGPTLoginError as error:
                outcome = error.outcome
            except (RuntimeError, ValueError, httpx.HTTPError):
                outcome = 'error'
        return RedirectResponse("/?" + urlencode({"chatgpt": outcome}) + "#settings", status_code=303,
            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    @routes.post("/api/model-settings/chatgpt/logout")
    async def logout(request: Request):
        from ..runtime.siwc.auth import disconnect

        _require_loopback(request)
        with credential_paths.use(root):
            return {"revoked": await disconnect()}

    return routes
