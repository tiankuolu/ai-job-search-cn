"""Local snapshots and write-ahead receipts. Never store chat history or login data here."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from .browser import job_id


def receipt_folder(root: Path, identifier: str) -> Path:
    if not isinstance(identifier, str) or not re.fullmatch("[0-9a-f]{32}", identifier):
        raise ValueError("无效的投递编号")
    return root / "recruitment" / "receipts" / identifier


def read_receipt(root: Path, identifier: str) -> dict:
    path = receipt_folder(root, identifier) / "result.json"
    if not path.is_file():
        raise ValueError("尚无可以确认的回执，请查看招聘平台的会话，不要重复发送")
    result = json.loads(path.read_text(encoding="utf-8"))
    if result.get("operation_id") != identifier:
        raise ValueError("本地回执与操作编号不一致")
    return result


class Receipt:
    def __init__(self, root: Path, identifier: str, platform: str):
        self.path = receipt_folder(root, identifier)
        try:
            self.path.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            raise ValueError("此操作已有记录，请先核实，不能重复提交") from None
        self.data = dict(operation_id=identifier, platform=platform, before_send=True,
                         pdf_attempted=False, pdf_sent=False, image_attempted=False, image_sent=False,
                         greeting_attempted=False, greeting_sent=False)
        self.mark()

    def mark(self, **changes) -> None:
        self.data.update(changes)
        pending = self.path / "result.pending"
        pending.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        pending.replace(self.path / "result.json")


def read_asset(root: Path, path: str, digest: str, kind: str) -> bytes:
    # Resolve both Windows long names and ordinary absolute paths before comparing.
    target = Path(path).resolve(strict=True)
    allowed = [root / "packages"]
    if kind == "pdf":
        allowed.append(root / "attachments")
    if not any(target.is_relative_to(folder.resolve()) and folder.resolve().is_relative_to(root.resolve())
               for folder in allowed):
        raise ValueError("只能发送当前工作台导出的简历")
    if (not target.is_file() or target.suffix.lower() != "." + kind
            or not 0 < target.stat().st_size <= 20 * 1024 * 1024):
        raise ValueError("简历文件无效或超过 20 MB")
    data = target.read_bytes()
    signature = {"pdf": b"%PDF-", "png": b"\x89PNG\r\n\x1a\n"}[kind]
    if not data.startswith(signature) or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("简历内容与已确认版本不一致，请重新检查导出文件")
    return data


@dataclass(frozen=True)
class Materials:
    operation: str
    url: str
    title: str
    company: str
    greeting: str
    image: bytes
    pdf: bytes | None

    @classmethod
    def load(cls, root: Path, request: dict, platform: str) -> "Materials":
        identifier = request.get("operationId", "")
        receipt_folder(root, identifier)
        url = request.get("url", "")
        job_id(url, platform)
        title, company = (request.get(k, "").strip() for k in ("jobTitle", "company"))
        greeting = request.get("greeting", "").strip()
        if not title or not greeting or len(greeting) > 500:
            raise ValueError("请核对岗位名称及打招呼语")
        image = read_asset(root, request["imagePath"], request["imageSha256"], "png")
        pdf = None
        if "pdfSha256" in request:
            pdf = read_asset(root, request["pdfPath"], request["pdfSha256"], "pdf")
        return cls(identifier, url, title, company, greeting, image, pdf)

    @property
    def attachment_name(self):
        role = re.sub(r"[^一-鿿a-zA-Z0-9_-]", "", self.title)[:16]
        return f"{role}简历-{self.operation[:10]}.pdf"
