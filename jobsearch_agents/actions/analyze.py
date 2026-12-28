from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

from ..runtime import LLMClient
from ..runtime.trace import Trace
from ..job_analysis import analysis_input_hash, analyze_job
from .common import ActionContext, RUNS_DIR


def _job_files(ctx: ActionContext) -> list[Path]:
    if not ctx.data_root.is_dir():
        raise FileNotFoundError(f"目录不存在：{ctx.data_root}")
    candidates = sorted(ctx.data_root.glob("*/岗位JD.md"))
    candidates += sorted(ctx.inbox_dir.glob("*.md"))
    seen = set()
    files = []
    keys = set()
    for path in candidates:
        digest = sha256(path.read_text(encoding="utf-8-sig").strip().encode("utf-8")).hexdigest()
        if digest in seen:
            continue
        key = ctx.job_key(path)
        if key in keys:
            raise ValueError(f"岗位标识重复：{key}，请检查 {path}")
        seen.add(digest)
        keys.add(key)
        files.append(path)
    return files


def render_evaluation(job: dict, decision: dict) -> str:
    today = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    groups = [
        f"# Job Evaluation: {job['title']} @ {job['company']}",
        f"**Date:** {today}",
        f"## Job Facts\n\n{decision['job_facts'] or job['title']}",
        f"## Scorecard\n\n{'建议关注' if decision['eligible'] else '需核对'}。{decision['reason']}",
        f"## Strengths\n\n{decision['evidence']}",
        "## Requirements Coverage",
    ]
    for requirement in decision["requirements"]:
        ids = "、".join(requirement["fact_ids"]) or "暂无明确证据"
        groups.append(f"- {requirement['kind']} · {requirement['requirement']}（{ids}）")
    groups.extend([f"## Gaps\n\n{decision['gaps'] or '暂无明确缺口'}",
                   f"## Assumptions / Missing Info\n\n{decision['unknowns'] or '暂无其他待核实信息'}"])
    return "\n\n".join(groups) + "\n"



def run_analyze(
    client: LLMClient, ctx: ActionContext, job_files: list[Path] | None = None,
    trace: Trace | None = None, *, store=None,
) -> dict:
    """Analyze the requested JDs concurrently with explicit Python scheduling."""
    from ..delivery.concurrency import TaskExecutor
    from ..delivery.storage import WorkspaceStore, delivery_root

    files = _job_files(ctx) if job_files is None else job_files
    if not files:
        raise FileNotFoundError(f"{ctx.data_root} 下没有岗位文件")
    trace = trace or Trace(RUNS_DIR, "analyze")
    store = store if store is not None else WorkspaceStore(delivery_root(ctx), ctx)
    profile = ctx.read_resume_profile()
    rules_path = ctx.repo_root / "AGENTS.md"
    rules = rules_path.read_text(encoding="utf-8") if rules_path.is_file() else ""
    ctx.evaluated_dir.mkdir(parents=True, exist_ok=True)

    def analyze_one(job_file: Path) -> dict:
        job = store.import_job(job_file)
        text = job["jd_text"]
        config = getattr(client, "config", None)
        fingerprint = analysis_input_hash(config, profile, rules, text) if config else None
        match = job["match"]
        if fingerprint is not None and match.get("input_sha256") == fingerprint and job.get("evaluation_report"):
            output = job["evaluation_report"]
            trace.emit("analysis.reused", job_id=job["id"], input_sha256=fingerprint)
        else:
            decision = analyze_job(client, trace, profile, rules, text, job["id"])
            output = render_evaluation(job, decision)
            store.save("jobs", job["id"], {**job, "match": {**decision, "status": "completed",
                                                           "input_sha256": fingerprint},
                                          "evaluation_report": output})
        ctx.evaluation_path(job_file).write_text(output, encoding="utf-8")
        return {"file": job_file.relative_to(ctx.repo_root).as_posix(), "status": "done", "output": output}

    executor = TaskExecutor("analyze")
    try:
        futures = [executor.submit(analyze_one, job_file) for job_file in files]
        results = [future.result() for future in futures]
    finally:
        executor.shutdown(wait=True)
        trace.save()
    return {"jobs": results, "trace": str(trace.save()), "trace_obj": trace}
