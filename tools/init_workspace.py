import argparse
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def initialize(workspace: Path, materials: Path) -> list[Path]:
    # 只补齐模板，示例档案不会成为用户的个人资料。
    templates = ROOT / "markets" / "china"
    profile = materials / "个人资料"
    index = {"version": 1, "verified_on": "", "projects": []}
    files = {workspace / "AGENTS.md": (templates / "workspace-rules.md").read_bytes()}
    for name in ("candidate.md", "preferences.md", "evidence.md"):
        files[profile / name] = (templates / "profile" / name).read_bytes()
    files[profile / "项目事实档案" / "index.json"] = (
        json.dumps(index, indent=2) + "\n"
    ).encode("utf-8")
    created = []
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as output:
                output.write(content)
        except FileExistsError:
            if not path.is_file():
                raise
        else:
            created.append(path)
    return created


def main() -> None:
    parser = argparse.ArgumentParser(description="在本地创建缺少的空白资料和规则，保留已有文件。")
    parser.parse_args()
    workspace = Path(os.environ.get("JOBSEARCH_WORKSPACE_ROOT", ROOT.parent / "jobsearch-workspace")).resolve()
    materials = Path(os.environ.get("JOBSEARCH_MATERIALS_ROOT", workspace / "求职材料")).resolve()
    created = initialize(workspace, materials)
    print(f"工作区 {workspace}\n个人资料 {materials / '个人资料'}")
    print(f"新增 {len(created)} 个文件，已有文件保持不变。")
    print("请按 docs/profile-format.md 填写本人资料、核查日期和项目事实。")


if __name__ == "__main__":
    main()
