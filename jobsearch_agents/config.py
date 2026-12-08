# 模型配置由环境变量或明确指定的 DeepSeek 配置文件提供。

import os
from pathlib import Path

from dotenv import dotenv_values

from .model_settings import ModelSettings, endpoint, model_settings_root, read_api_key, read_model_settings


class LLMConfig:
    """一次运行的模型端点配置。"""

    def __init__(self, root: Path | None = None, preference: ModelSettings | None = None,
                 api_key: str | None = None) -> None:
        self.root = root or model_settings_root()
        self.preference = preference or read_model_settings(self.root)
        self.provider = self.preference.provider
        self.content_language = self.preference.content_language
        self.base_url: str | None = os.environ.get("JOBSEARCH_LLM_BASE_URL")
        self.model: str | None = os.environ.get("JOBSEARCH_LLM_MODEL")
        self.api_key: str | None = os.environ.get("JOBSEARCH_LLM_API_KEY")
        self.reasoning_effort: str | None = os.environ.get("JOBSEARCH_LLM_REASONING_EFFORT")
        if self.reasoning_effort and self.reasoning_effort not in {"low", "medium", "high", "max"}:
            raise ValueError("JOBSEARCH_LLM_REASONING_EFFORT 必须为 low、medium、high 或 max")
        self.resume_reasoning_effort = os.environ.get("JOBSEARCH_RESUME_REASONING_EFFORT", self.reasoning_effort)
        if self.resume_reasoning_effort and self.resume_reasoning_effort not in {"low", "medium", "high", "max"}:
            raise ValueError("JOBSEARCH_RESUME_REASONING_EFFORT 必须为 low、medium、high 或 max")
        self.thinking_mode = os.environ.get("JOBSEARCH_LLM_THINKING")
        self.resume_thinking_mode = os.environ.get("JOBSEARCH_RESUME_THINKING", self.thinking_mode)
        for value in (self.thinking_mode, self.resume_thinking_mode):
            if value is not None and value not in {"enabled", "disabled"}:
                raise ValueError("思考模式配置必须为 enabled 或 disabled")
        source_file = os.environ.get("JOBSEARCH_DEEPSEEK_ENV_FILE")
        if source_file and self.provider == "environment":
            path = Path(source_file).resolve(strict=True)
            settings = dotenv_values(path)
            self.base_url = settings["DEEPSEEK_BASE_URL"]
            self.api_key = settings["DEEPSEEK_API_KEY"]

        if self.provider != "environment":
            self.base_url = endpoint(self.preference)
            self.model = self.preference.model.strip()
            self.api_key = api_key if api_key is not None else read_api_key(self.root, self.preference)
            self.reasoning_effort = None if self.preference.reasoning_effort == "auto" else self.preference.reasoning_effort
            self.thinking_mode = None if self.preference.thinking_mode == "auto" else self.preference.thinking_mode
            self.resume_reasoning_effort = self.reasoning_effort
            self.resume_thinking_mode = self.thinking_mode

    def require(self) -> "LLMConfig":
        if not self.model or not self.base_url:
            raise RuntimeError("模型配置缺失，请在设置中选择供应商和模型")
        if self.provider == "chatgpt":
            from .runtime.siwc.auth import is_connected
            from .runtime.siwc.paths import settings

            with settings.use(self.root):
                if not is_connected():
                    raise RuntimeError("请先在设置中连接 ChatGPT 订阅")
        elif self.provider not in {"ollama", "compatible"} and not self.api_key:
            raise RuntimeError("模型配置缺少 JOBSEARCH_LLM_API_KEY，请在设置中填写 API Key")
        return self


# 评审层达标阈值。
JUDGE_THRESHOLD = float(os.environ.get("JOBSEARCH_JUDGE_THRESHOLD", "0.8"))
# 自改循环预算。
LOOP_MAX_ROUNDS = int(os.environ.get("JOBSEARCH_LOOP_MAX_ROUNDS", "10"))
LOOP_TOKEN_BUDGET = int(os.environ.get("JOBSEARCH_LOOP_TOKEN_BUDGET", "5000000"))
