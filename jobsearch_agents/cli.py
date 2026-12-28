# 命令行入口：python -m jobsearch_agents <action> [args]。

import argparse
import json
import sys
from pathlib import Path

from .actions import run_analyze, run_interview, run_rank, run_setup
from .actions.interview import grade_practice, make_practice_sheet, run_storybank
from .actions.common import WORKSPACE_ROOT, default_context
from .actions.research import run_research
from .actions.nowcoder import run_nowcoder_sweep
from .actions.status import STAGES, init_from_evaluated, render_table
from .runtime import OpenAICompatClient
from .config import LLMConfig


def _client() -> OpenAICompatClient:
    return OpenAICompatClient(LLMConfig())


def _delivery_task(service, action: str, data: dict) -> dict:
    try:
        queued = service.submit(action, data)
    finally:
        service.executor.shutdown(wait=True)
    task = service.get("tasks", queued["id"])
    if task["status"] != "completed":
        raise SystemExit(task.get("error") or "任务未完成")
    return task["result"]



def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="jobsearch_agents",
        description="中国大陆求职工作台",
    )
    parser.add_argument(
        "--profile-dir",
        type=Path,
        default=None,
        help="候选人资料目录（默认简历目录下的个人资料）",
    )
    sub = parser.add_subparsers(dest="action", required=True)

    sub.add_parser("analyze", help="并行分析公司岗位目录和 inbox 中的岗位")
    sub.add_parser("rank", help="汇总排序全部评估报告")

    p_apply = sub.add_parser("apply", help="生成并保存一个可编辑的简历预览")
    p_apply.add_argument("job_file", type=Path)
    p_confirm = sub.add_parser("confirm", help="确认当前预览并导出正式简历")
    p_confirm.add_argument("package_id")
    sub.add_parser("migrate", help="将已有 JD、简历版本和投递状态导入 SQLite")

    p_iv = sub.add_parser("interview", help="为一个岗位生成面试准备材料")
    p_iv.add_argument("job_file", type=Path)

    p_setup = sub.add_parser("setup", help="从简历文本初始化资料文件")
    p_setup.add_argument("resume_file", type=Path)

    sub.add_parser("status", help="查看/初始化投递状态表")
    p_set = sub.add_parser("status-set", help="更新某岗位的投递阶段")
    p_set.add_argument("job_file", type=str, help="岗位文件名或其前缀")
    p_set.add_argument("stage", type=str, choices=STAGES)
    p_set.add_argument("--note", type=str, default="")
    p_set.add_argument("--applied", action="store_true", help="同时记录今天为投递日期")

    p_research = sub.add_parser("research", help="公司调研（公开网页低频检索）")
    p_research.add_argument("job_file", type=Path)

    p_scrape = sub.add_parser("scrape", help="抓取牛客网实习 JD（公开 API，低频量）")
    p_scrape.add_argument("--keywords", type=str, default=None, help="逗号分隔标题关键词，默认按档案目标方向")
    p_scrape.add_argument("--max-companies", type=int, default=None, help="限制扫描公司数（测试用）")
    p_scrape.add_argument("--dry-run", action="store_true", help="只报告命中，不写 inbox")

    sub.add_parser("storybank", help="从档案生成面试故事库（已存在则拒绝）")
    p_practice = sub.add_parser("practice", help="生成面试练习卷")
    p_practice.add_argument("--job", type=Path, default=None, help="可选：目标岗位文件")
    p_grade = sub.add_parser("grade", help="给练习卷答案评分并记录")
    p_grade.add_argument("sheet", type=Path)
    p_grade.add_argument("answers", type=Path)

    args = parser.parse_args(argv)
    ctx = default_context(args.profile_dir)

    if args.action in {"migrate", "status", "status-set"}:
        from .delivery.storage import WorkspaceStore, delivery_root

        store = WorkspaceStore(delivery_root(ctx), ctx)
        if args.action == "migrate":
            print(json.dumps(store.migrate_saved_records(), ensure_ascii=False, indent=2))
            return 0
        store.import_application_status()
        if args.action == "status":
            csv_path = ctx.evaluated_dir / "delivery-status.csv"
            for row in init_from_evaluated(ctx.evaluated_dir, csv_path):
                store.import_application_row(row)
            print(render_table(store.application_rows()))
            print(f"\n状态表保存在 SQLite：{store.db}")
            return 0
        row = store.update_application(args.job_file, args.stage, note=args.note, applied=args.applied)
        print(json.dumps(row, ensure_ascii=False, indent=2))
        return 0

    if args.action == "confirm":
        from .delivery import DeliveryService

        service = DeliveryService(ctx, recover_tasks=False)
        package = service.get("packages", args.package_id)
        _delivery_task(service, "export", {"package_ids": [args.package_id],
                                          "expected_revision": package.get("editor_revision", 0)})
        confirmed = service.get("packages", args.package_id)
        print(json.dumps({kind: confirmed[kind] for kind in ("html", "pdf", "image")}, ensure_ascii=False, indent=2))
        return 0

    if args.action == "research":
        job_file = Path(args.job_file)
        if not job_file.is_absolute():
            job_file = WORKSPACE_ROOT / job_file
        result = run_research(_client(), ctx, job_file)
        result.pop("trace_obj", None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.action == "scrape":
        keywords = [k.strip() for k in args.keywords.split(",")] if args.keywords else None
        result = run_nowcoder_sweep(
            ctx.inbox_dir,
            WORKSPACE_ROOT,
            keywords=keywords,
            max_companies=args.max_companies,
            dry_run=args.dry_run,
        )
        print(f"扫描公司 {result['companies_scanned']} 家；"
              f"保存 {result['saved_count']}、方向不符跳过 {result['skipped_direction_mismatch']}、"
              f"重复跳过 {result['skipped_duplicate']}、错误 {len(result['errors'])}")
        for item in result["saved"][:30]:
            marker = "[dry]" if item.get("dry_run") else "写入"
            print(f"  {marker} [{item['company']}] {item['title']}（关键词：{item['keyword']}）")
        if result["errors"]:
            print("错误样例：", result["errors"][:3])
        return 0

    if args.action == "storybank":
        result = run_storybank(_client())
        result.pop("trace_obj", None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.action == "practice":
        job = Path(args.job) if args.job else None
        if job is not None and not job.is_absolute():
            job = WORKSPACE_ROOT / job
        result = make_practice_sheet(_client(), job)
        result.pop("trace_obj", None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.action == "grade":
        sheet = Path(args.sheet)
        answers = Path(args.answers)
        if not sheet.is_absolute():
            sheet = WORKSPACE_ROOT / sheet
        if not answers.is_absolute():
            answers = WORKSPACE_ROOT / answers
        result = grade_practice(_client(), sheet, answers)
        result.pop("trace_obj", None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.action == "setup":
        client = OpenAICompatClient(LLMConfig())
        if not args.resume_file.is_file():
            raise SystemExit(f"简历文件不存在：{args.resume_file}")
        result = run_setup(
            client, ctx, args.resume_file.read_text(encoding="utf-8")
        )
        result.pop("trace_obj", None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.action == "analyze":
        client = OpenAICompatClient(LLMConfig())
        result = run_analyze(client, ctx)
        result.pop("trace_obj", None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.action == "rank":
        client = OpenAICompatClient(LLMConfig())
        result = run_rank(client, ctx)
        result.pop("trace_obj", None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    job_file = Path(args.job_file)
    if not job_file.is_absolute():
        job_file = WORKSPACE_ROOT / job_file
    if args.action == "apply":
        from .delivery import DeliveryService

        service = DeliveryService(ctx, recover_tasks=False)
        job = service.import_job(job_file)
        result = _delivery_task(service, "prepare", {"job_ids": [job["id"]]})
        identifier = result["packages"][0]
        result = {"package_id": identifier, "phase": "preview",
                  "html_preview": service.get("packages", identifier)["html"],
                  "ats": service.resume_score(identifier)}
    else:
        client = OpenAICompatClient(LLMConfig())
        result = run_interview(client, ctx, job_file)
    result.pop("trace_obj", None)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
