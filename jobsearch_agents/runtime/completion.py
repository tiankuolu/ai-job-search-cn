"""One model request, with the same trace format as historical runs."""

from datetime import datetime, timedelta, timezone
import time
import uuid

from .agent import LLMClient
from .trace import Trace


class ModelCompletion:
    def __init__(self, name: str, system_prompt: str, client: LLMClient,
                 trace: Trace | None = None, task_id: str | None = None):
        self.name = name
        self.system_prompt = system_prompt
        self.client = client
        self.trace = trace
        self.task_id = task_id

    def run(self, user_message: str) -> str:
        today = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
        messages = [
            {"role": "system", "content": f"{self.system_prompt}\n\n当前日期（Asia/Shanghai）：{today}。"
             "产物中的生成日期使用当前日期，岗位原文的保存日期单独保留。"},
            {"role": "user", "content": user_message},
        ]
        execution_id = uuid.uuid4().hex[:12]
        metadata = {"execution_id": execution_id, "agent": self.name, "task_id": self.task_id}
        started = time.time()
        record = None
        if self.trace is not None:
            self.trace.emit("agent.started", **metadata, input=user_message)
            record = self.trace.new_call(model=self.client.model, messages=messages, **metadata)
        try:
            response = self.client.chat(messages, [])
            choice = response["choices"][0]
            message = choice["message"]
            usage = response.get("usage") or {}
            if record is not None:
                record.response = {"content": message.get("content"), "tool_calls": message.get("tool_calls")}
                record.usage = usage
                record.finish_reason = choice.get("finish_reason")
                record.prompt_tokens = usage.get("prompt_tokens", 0)
                record.completion_tokens = usage.get("completion_tokens", 0)
            if choice.get("finish_reason") == "length":
                raise ValueError("模型响应达到长度限制，输出不完整")
            if message.get("tool_calls"):
                raise ValueError("当前阶段只接受模型正文")
            result = message.get("content") or ""
        except Exception as exc:
            if record is not None:
                record.error = repr(exc)
            raise
        finally:
            if record is not None:
                self.trace.finish_call(record, started)
        if self.trace is not None:
            self.trace.emit("agent.finished", **metadata, output=result)
        return result
