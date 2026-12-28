"""Translate single-stage workbench requests for native model providers."""

import asyncio
import json

import httpx


def json_instructions(messages: list, response_format: dict | None) -> list:
    if not response_format:
        return messages
    schema = response_format.get("json_schema", {}).get("schema")
    instruction = "Return only one JSON object. Do not use Markdown fences."
    if schema:
        instruction += "\nFollow this JSON Schema: " + json.dumps(schema, ensure_ascii=False)
    return [{"role": "system", "content": instruction}, *messages]


def shaped(text: str, finish: str, prompt: int = 0, completion: int = 0) -> dict:
    return {"choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": finish}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion}}


def complete(config, messages: list, tools: list, response_format: dict | None, timeout: float) -> dict:
    if tools:
        raise ValueError("该模型入口仅处理工作台的正文和结构化输出")
    provider = config.provider
    if provider == "chatgpt":
        from .siwc.inference import chatgpt_acompletion
        from .siwc.paths import settings

        with settings.use(config.root):
            result = asyncio.run(chatgpt_acompletion(config.model,
                messages=json_instructions(messages, response_format), timeout=timeout,
                reasoning_effort=config.reasoning_effort if config.thinking_mode != "disabled" else "none"))
        return shaped(result.choices[0].message.content, "stop")

    if provider == "ollama":
        body = {"model": config.model, "messages": messages, "stream": True, "truncate": False, "shift": False,
                "options": {"num_ctx": config.preference.context_window}}
        if response_format:
            body["format"] = response_format.get("json_schema", {}).get("schema", "json")
        if "gpt-oss" in config.model.lower():
            if config.reasoning_effort or config.thinking_mode:
                body["think"] = "low" if config.thinking_mode == "disabled" else (
                    "high" if config.reasoning_effort == "max" else config.reasoning_effort or "medium")
        elif config.thinking_mode:
            body["think"] = config.thinking_mode == "enabled"
        content = []
        try:
            with httpx.Client(timeout=timeout, trust_env=False) as client:
                with client.stream("POST", config.base_url + "/api/chat", json=body) as response:
                    if response.is_error:
                        response.read()
                        if response.status_code == 413 or "context" in response.text.lower():
                            raise RuntimeError("岗位和候选人档案超出 Ollama 上下文，请在设置里增大上下文长度或换用支持更长上下文的模型")
                        response.raise_for_status()
                    for line in response.iter_lines():
                        if not line:
                            continue
                        result = json.loads(line)
                        if result.get("error"):
                            if "context" in str(result["error"]).lower():
                                raise RuntimeError("岗位和候选人档案超出 Ollama 上下文，请在设置里增大上下文长度或换用支持更长上下文的模型")
                            raise RuntimeError("Ollama 生成失败，请检查本地模型和 Ollama 服务日志")
                        content.append(result.get("message", {}).get("content", ""))
                        if result.get("done"):
                            return shaped("".join(content), result.get("done_reason") or "stop",
                                          result.get("prompt_eval_count", 0), result.get("eval_count", 0))
        except httpx.TimeoutException as error:
            raise RuntimeError("Ollama 响应超时，请检查本地服务或选择推理速度更快的模型") from error
        raise RuntimeError("Ollama 在生成完成前断开了连接")

    system = []
    dialogue = []
    for message in json_instructions(messages, response_format):
        if message["role"] in {"system", "developer"}:
            system.append(message["content"])
        else:
            dialogue.append({"role": message["role"], "content": message["content"]})
    body = {"model": config.model, "system": "\n\n".join(system),
            "messages": dialogue, "max_tokens": 8192}
    if config.reasoning_effort or config.thinking_mode:
        body["thinking"] = {"type": "disabled" if config.thinking_mode == "disabled" else "adaptive"}
    if config.reasoning_effort:
        body["output_config"] = {"effort": config.reasoning_effort}
    headers = {"x-api-key": config.api_key, "anthropic-version": "2023-06-01"}
    with httpx.Client(timeout=timeout) as client:
        response = client.post(config.base_url + "/messages", json=body, headers=headers)
        response.raise_for_status()
        result = response.json()
    text = "".join(block["text"] for block in result["content"] if block["type"] == "text")
    usage = result.get("usage", {})
    return shaped(text, "length" if result.get("stop_reason") == "max_tokens" else "stop",
                  usage.get("input_tokens", 0), usage.get("output_tokens", 0))
