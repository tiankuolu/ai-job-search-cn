# rank 动作：汇总岗位评估并调用模型生成排序报告。

from datetime import date

from ..prompts import load_prompt
from ..runtime import LLMClient
from ..runtime.trace import Trace
from ..runtime.completion import ModelCompletion
from .common import ActionContext, RUNS_DIR
from .analyze import _job_files


def run_rank(client: LLMClient, ctx: ActionContext, trace: Trace | None = None, *, store=None) -> dict:
    """汇总 evaluated 下全部评估报告，产出排序报告文件。"""
    from ..delivery.storage import WorkspaceStore, delivery_root, path_key

    store = store if store is not None else WorkspaceStore(delivery_root(ctx), ctx)
    saved = store.list("jobs")
    reports = {
        path_key(job.get("jd_path") or job["id"]): (job["title"], job["evaluation_report"])
        for job in saved if job.get("evaluation_report")
    }
    for job in _job_files(ctx):
        evaluation = ctx.evaluation_path(job)
        if evaluation.is_file():
            reports.setdefault(path_key(job), (evaluation.name, evaluation.read_text(encoding="utf-8-sig")))
    if not reports:
        raise FileNotFoundError("没有任何评估报告，请先运行 analyze")

    profile = ctx.read_profile()
    eval_texts = "\n\n---\n\n".join(f"# 评估报告：{title}\n{report}" for title, report in reports.values())

    trace = trace or Trace(RUNS_DIR, "rank")
    ranker = ModelCompletion(
        name="ranker",
        system_prompt=load_prompt("ranker") + "\n当前工作台的结构化评估可能没有总分或分支字段。"
        "没有总分时依据明确的岗位要求、事实证据和候选人偏好安排优先级，分数栏写未评分。"
        "未知条件与硬性限制区别处理，加分项缺失不拦截申请。",
        client=client,
        trace=trace,
    )
    report = ranker.run(
        f"# 候选人偏好\n{profile['preferences']}\n\n"
        f"# 全部评估报告\n{eval_texts}"
    )

    ctx.evaluated_dir.mkdir(parents=True, exist_ok=True)
    out_path = ctx.evaluated_dir / f"ranking-{date.today().isoformat()}.md"
    out_path.write_text(report, encoding="utf-8")

    trace.save()
    return {
        "output_file": str(out_path.relative_to(ctx.repo_root)),
        "job_count": len(reports),
        "report": report,
        "trace": str(trace.save()),
        "trace_obj": trace,
    }
