"""Shared SQLite storage for delivery and command-line workflows."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3

from .filenames import filesystem_path
from ..actions.common import ActionContext, RUNS_DIR, WORKSPACE_ROOT


def delivery_root(ctx: ActionContext) -> Path:
    override = os.environ.get("JOBSEARCH_DELIVERY_ROOT")
    if override:
        return Path(override)
    return (RUNS_DIR if ctx.repo_root == WORKSPACE_ROOT else ctx.repo_root / "runs") / "delivery"


def path_key(path: str | Path) -> str:
    value = str(path)
    if value.startswith("\\\\?\\UNC\\"):
        value = "\\\\" + value[8:]
    else:
        value = value.removeprefix("\\\\?\\")
    return os.path.normcase(os.path.normpath(value))


def legacy_job_metadata(text: str, fallback_title: str) -> dict[str, str]:
    heading = re.search(r"^# +(.+)$", text, flags=re.M)
    title = heading[1].strip() if heading else fallback_title
    title, separator, company = title.partition(" @ ")
    def field(labels: str) -> str:
        match = re.search(rf"^[ \t]*(?:[-*] +)?(?:\*\*)?(?:{labels})(?:\*\*)?[：:](?:\*\*)?[ \t]*([^\r\n]+)",
                          text, flags=re.M | re.I)
        return match[1].strip() if match else ""

    city = field("工作地点|地点|城市|Location|City")
    company = company if separator else field("公司|公司名称|Company")
    unknown = ("未填写", "未提供", "未注明", "未知")
    if any(word in city for word in unknown):
        city = ""
    if any(word in company for word in unknown):
        company = ""
    source = field("Source URL|来源链接|岗位链接|招聘链接|来源")
    link = re.search(r"https?://[^\s<>）)]+", source)
    return {"title": title, "company": company, "city": city,
            "url": link[0].rstrip("。；，") if link else ""}


class WorkspaceStore:
    def __init__(self, root: Path, ctx: ActionContext):
        self.ctx = ctx
        self.root = filesystem_path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = self.root / "state.sqlite"
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS packages (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS attachment_receipts (
                    key TEXT PRIMARY KEY, state TEXT NOT NULL, filename TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS attachment_files (
                    name TEXT PRIMARY KEY, stamp TEXT NOT NULL, path TEXT NOT NULL, sha TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, status TEXT NOT NULL, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS resume_versions (
                    package_id TEXT NOT NULL REFERENCES packages(id),
                    revision INTEGER NOT NULL,
                    phase TEXT NOT NULL,
                    html TEXT NOT NULL,
                    PRIMARY KEY (package_id, revision, phase)
                );
                CREATE TABLE IF NOT EXISTS generation_inputs (
                    package_id TEXT PRIMARY KEY REFERENCES packages(id), data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ats_scores (
                    package_id TEXT NOT NULL REFERENCES packages(id),
                    revision INTEGER NOT NULL,
                    data TEXT NOT NULL,
                    PRIMARY KEY (package_id, revision)
                );
                CREATE TABLE IF NOT EXISTS application_status (
                    job_file TEXT PRIMARY KEY, data TEXT NOT NULL
                );
            """)

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.db, timeout=30)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection
        finally:
            connection.close()

    def save(self, table: str, identifier: str, data: dict):
        with self.connect() as db:
            self.write_record(db, table, identifier, data)

    def write_record(self, db, table: str, identifier: str, data: dict):
        if table not in {"jobs", "packages"}:
            raise ValueError("无效的数据表")
        db.execute(f"INSERT INTO {table}(id,data) VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                   (identifier, json.dumps(data, ensure_ascii=False)))
        if table == "packages":
            self._store_version(db, data)

    def get(self, table: str, identifier: str) -> dict:
        if table not in {"jobs", "packages", "tasks"}:
            raise ValueError("无效的数据表")
        with self.connect() as db:
            row = db.execute(f"SELECT data FROM {table} WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise KeyError(f"记录不存在：{identifier}")
        record = json.loads(row[0])
        if table == "jobs" and record.get("deleted_at"):
            raise KeyError(f"岗位已删除：{identifier}")
        return record

    def list(self, table: str) -> list[dict]:
        if table not in {"jobs", "packages", "tasks"}:
            raise ValueError("无效的数据表")
        with self.connect() as db:
            records = [json.loads(row[0]) for row in db.execute(f"SELECT data FROM {table} ORDER BY rowid DESC")]
            return [record for record in records if table != "jobs" or not record.get("deleted_at")]


    def import_job(self, path: Path) -> dict:
        path = path.resolve(strict=True)
        text = path.read_text(encoding="utf-8-sig")
        key = path_key(path)
        identifier = sha256(key.encode()).hexdigest()[:24]
        with self.connect() as db:
            for (data,) in db.execute("SELECT data FROM jobs"):
                existing = json.loads(data)
                source = existing.get("jd_path")
                if source and path_key(source) == key:
                    return {**existing, "jd_text": existing.get("jd_text", text)}
            record = {"id": identifier, **legacy_job_metadata(text, self.ctx.job_key(path)),
                      "description": text, "jd_text": text, "jd_path": str(path),
                      "platform": "manual", "origin": "migration",
                      "match": {"status": "pending", "eligible": False, "reason": "", "evidence": ""}}
            db.execute("INSERT INTO jobs VALUES (?,?) ON CONFLICT(id) DO NOTHING",
                       (identifier, json.dumps(record, ensure_ascii=False)))
            return record

    def _store_version(self, db, package: dict):
        path = package.get("html")
        if path and Path(path).is_file():
            db.execute("INSERT OR IGNORE INTO resume_versions VALUES (?,?,?,?)",
                       (package["id"], package.get("editor_revision", 0),
                        "preview" if package.get("resume_dirty") else "confirmed",
                        Path(path).read_text(encoding="utf-8")))

    def resume_html(self, package: dict) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT html FROM resume_versions WHERE package_id=? AND revision=? AND phase=?",
                             (package["id"], package.get("editor_revision", 0),
                              "preview" if package.get("resume_dirty") else "confirmed")).fetchone()
        return row[0] if row else None

    def store_generation(self, package: dict, inputs: dict, score: dict):
        identifier = package["id"]
        with self.connect() as db:
            db.execute("INSERT INTO packages VALUES (?,?)", (identifier, json.dumps(package, ensure_ascii=False)))
            self._store_version(db, package)
            db.execute("INSERT INTO generation_inputs VALUES (?,?)", (identifier, json.dumps(inputs, ensure_ascii=False)))
            self._store_score(db, identifier, 0, score)

    @staticmethod
    def _store_score(db, identifier: str, revision: int, score: dict):
        db.execute("INSERT INTO ats_scores VALUES (?,?,?) ON CONFLICT(package_id,revision) DO UPDATE SET data=excluded.data",
                   (identifier, revision, json.dumps(score, ensure_ascii=False)))

    def save_score(self, identifier: str, revision: int, score: dict):
        with self.connect() as db:
            self._store_score(db, identifier, revision, score)

    def score(self, identifier: str, revision: int) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT data FROM ats_scores WHERE package_id=? AND revision=?", (identifier, revision)).fetchone()
        return json.loads(row[0]) if row else None

    def generation_inputs(self, identifier: str) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT data FROM generation_inputs WHERE package_id=?", (identifier,)).fetchone()
        return json.loads(row[0]) if row else None

    def migrate_saved_records(self, *, artifact_root: Path | None = None):
        """Import existing files without changing source files or overwriting stored edits."""
        from ..actions.analyze import _job_files

        artifacts = artifact_root or self.root / "packages"
        known = {path_key(job["jd_path"]) for job in self.list("jobs") if job.get("jd_path")}
        paths = _job_files(self.ctx) if self.ctx.data_root.is_dir() else []
        for path in paths:
            if path_key(path) not in known:
                self.import_job(path)
        with self.connect() as db:
            for (data,) in db.execute("SELECT data FROM jobs").fetchall():
                job = json.loads(data)
                path = job.get("jd_path")
                before = job.copy()
                if path and Path(path).is_file():
                    jd_path = Path(path)
                    if "jd_text" not in job:
                        job["jd_text"] = jd_path.read_text(encoding="utf-8-sig")
                    if job.get("origin") == "migration":
                        for key, value in legacy_job_metadata(job["jd_text"], self.ctx.job_key(jd_path)).items():
                            if value and not job.get(key):
                                job[key] = value
                    evaluation = self.ctx.evaluation_path(jd_path)
                    if evaluation.is_file() and "evaluation_report" not in job:
                        job["evaluation_report"] = evaluation.read_text(encoding="utf-8-sig")
                if job != before:
                    db.execute("UPDATE jobs SET data=? WHERE id=?", (json.dumps(job, ensure_ascii=False), job["id"]))
            for (data,) in db.execute("SELECT data FROM packages"):
                package = json.loads(data)
                self._store_version(db, package)
                history = artifacts / package["id"]
                for path in [*history.glob("edits/*/previous-package.json"),
                             *history.glob("exports/*/previous-package.json"),
                             *history.glob("html-conversion/*/previous-package.json")]:
                    previous = json.loads(path.read_text(encoding="utf-8"))
                    if previous.get("id") == package["id"]:
                        self._store_version(db, previous)
        self.import_application_status()
        return {"jobs": len(self.list("jobs")), "packages": len(self.list("packages"))}

    def application_rows(self) -> list[dict]:
        with self.connect() as db:
            return [json.loads(row[0]) for row in db.execute("SELECT data FROM application_status")]

    def save_application(self, row: dict):
        with self.connect() as db:
            db.execute("INSERT INTO application_status VALUES (?,?) ON CONFLICT(job_file) DO UPDATE SET data=excluded.data",
                       (row["job_file"], json.dumps(row, ensure_ascii=False)))

    def import_application_status(self):
        from ..actions.status import _load

        for row in _load(self.ctx.evaluated_dir / "delivery-status.csv"):
            self.import_application_row(row)

    def import_application_row(self, row: dict):
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO application_status VALUES (?,?)",
                       (row["job_file"], json.dumps(row, ensure_ascii=False)))

    def update_application(self, key: str, stage: str, *, note: str = "", applied: bool = False) -> dict:
        rows = self.application_rows()
        row = next((row for row in rows if row["job_file"] == key), None)
        if row is None:
            matches = [row for row in rows if row["job_file"].startswith(key)]
            if len(matches) != 1:
                raise ValueError("请提供能唯一匹配的岗位文件名")
            row = matches[0]
        today = date.today().isoformat()
        row.update(stage=stage, last_update=today)
        if note:
            row["note"] = note
        if applied and not row["applied_date"]:
            row["applied_date"] = today
        self.save_application(row)
        return row
