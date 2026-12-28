"""Per-installation configuration used by both the Web app and CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path
from threading import Lock
from typing import Literal
from urllib.parse import urlsplit
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator


PROVIDERS = {
    "openai": ("OpenAI API", "https://api.openai.com/v1"),
    "deepseek": ("DeepSeek", "https://api.deepseek.com/v1"),
    "anthropic": ("Anthropic", "https://api.anthropic.com/v1"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
    "qwen": ("通义千问 / Qwen", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"),
    "compatible": ("OpenAI-compatible", ""),
    "ollama": ("Ollama", "http://127.0.0.1:11434"),
    "chatgpt": ("ChatGPT", "https://api.openai.com/v1"),
}


class ModelSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["environment", "ollama", "openai", "deepseek", "anthropic", "gemini",
                      "qwen", "openrouter", "compatible", "chatgpt"] = "environment"
    model: str = Field(default="", max_length=200)
    base_url: str = Field(default="", max_length=500)
    reasoning_effort: Literal["auto", "low", "medium", "high", "max"] = "auto"
    thinking_mode: Literal["auto", "enabled", "disabled"] = "auto"
    context_window: int = Field(default=32768, ge=4096, le=131072)
    ui_language: Literal["zh", "en"] = "zh"
    content_language: Literal["zh", "en"] = "zh"
    custom_api_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")

    @model_validator(mode="after")
    def check_custom_api_provider(self):
        if self.custom_api_id and self.provider != "compatible":
            raise ValueError("自定义 API 配置只适用于 OpenAI 兼容接口")
        return self


class ModelSettingsInput(ModelSettings):
    api_key: str | None = Field(default=None, max_length=4096)
    custom_api_name: str | None = Field(default=None, max_length=80)

    def preference(self) -> ModelSettings:
        return ModelSettings.model_validate(self.model_dump(exclude={"api_key", "custom_api_name"}))

    def connection_key(self) -> str | None:
        if self.api_key is None and self.custom_api_name is not None and not self.custom_api_id:
            return ""
        return self.api_key


def model_settings_root() -> Path:
    override = os.environ.get("JOBSEARCH_DELIVERY_ROOT")
    return Path(override).resolve() if override else Path(__file__).resolve().parents[1] / "runs" / "delivery"


def endpoint(preference: ModelSettings) -> str:
    if preference.provider == "environment":
        return ""
    if preference.provider not in {"ollama", "compatible"}:
        return PROVIDERS[preference.provider][1]
    value = preference.base_url.strip().rstrip("/") or PROVIDERS[preference.provider][1]
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment):
        raise ValueError("请输入有效的 HTTP(S) 服务地址")
    if preference.provider == "ollama" and parsed.path.rstrip("/") in {"/v1", "/api"}:
        value = value.rsplit("/", 1)[0]
    return value


def _path(root: Path) -> Path:
    return root / "models" / "preferences.json"


def _load(root: Path) -> dict:
    path = _path(root)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def read_model_settings(root: Path) -> ModelSettings:
    return ModelSettings.model_validate(_load(root).get("settings", {}))


def _credential_slot(preference: ModelSettings) -> str | None:
    if preference.custom_api_id:
        return f"compatible:{preference.custom_api_id}:{endpoint(preference)}"
    return None if preference.provider in {"environment", "ollama", "chatgpt"} else (
        preference.provider + ":" + endpoint(preference)
    )


def read_api_key(root: Path, preference: ModelSettings) -> str:
    from .runtime.siwc.crypto import decrypt
    from .runtime.siwc.paths import settings

    slot = _credential_slot(preference)
    cipher = _load(root).get("keys", {}).get(slot, "")
    with settings.use(root):
        return decrypt(cipher)


_write_lock = Lock()


def list_custom_apis(root: Path) -> list[dict]:
    data = _load(root)
    keys = data.get("keys", {})
    return [{"id": identifier, **profile,
             "has_api_key": bool(keys.get(f"compatible:{identifier}:{profile['base_url']}"))}
            for identifier, profile in data.get("custom_apis", {}).items()]


def save_model_settings(root: Path, request: ModelSettingsInput) -> ModelSettings:
    from .runtime.siwc.crypto import encrypt
    from .runtime.siwc.paths import settings

    preference = request.preference()
    preference.model = preference.model.strip()
    preference.base_url = endpoint(preference)
    if preference.provider != "environment" and not preference.model:
        raise ValueError("请选择或填写模型")
    name = request.custom_api_name.strip() if request.custom_api_name is not None else None
    if name is not None and (not name or preference.provider != "compatible"):
        raise ValueError("请给自定义 API 填写名称")
    with _write_lock, settings.use(root):
        data = _load(root)
        keys = data.get("keys", {})
        profiles = data.setdefault("custom_apis", {})
        identifier = preference.custom_api_id
        if identifier is not None and identifier not in profiles:
            raise ValueError("自定义 API 配置不存在")
        if identifier is None and name is not None:
            identifier = uuid.uuid4().hex
            preference.custom_api_id = identifier
        if identifier is not None:
            previous = profiles.get(identifier, {})
            if previous and previous["base_url"] != preference.base_url:
                keys.pop(f"compatible:{identifier}:{previous['base_url']}", None)
            profiles[identifier] = {
                "name": name if name is not None else previous["name"],
                "base_url": preference.base_url,
                "model": preference.model,
                "reasoning_effort": preference.reasoning_effort,
            }
        slot = _credential_slot(preference)
        if slot and request.api_key is not None:
            if request.api_key.strip():
                keys[slot] = encrypt(request.api_key.strip())
            else:
                keys.pop(slot, None)
        target = _path(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".preferences-{uuid.uuid4().hex}.tmp")
        try:
            data.update(settings=preference.model_dump(), keys=keys)
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
    return preference
