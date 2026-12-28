"""Run the bundled recruitment checks without an account or a live platform."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="用隔离浏览器和虚构资料自检招聘服务，无需账号或模型")
    parser.add_argument("--channel", choices=["msedge", "chrome", "chromium"], default="msedge")
    args = parser.parse_args()
    artifacts = ROOT / ".artifacts"
    artifacts.mkdir(exist_ok=True)
    print("离线自检：仅访问本地测试页面，不会向真实招聘者发送任何内容。", flush=True)
    with TemporaryDirectory(dir=artifacts, prefix="recruitment-check-") as scratch:
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(("JOBSEARCH_", "OPENAI_", "DEEPSEEK_", "PYTEST_"))}
        env.update(JOBSEARCH_CHECK_BROWSER=args.channel, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                   JOBSEARCH_WORKSPACE_ROOT=str(Path(scratch) / "workspace"),
                   JOBSEARCH_DELIVERY_ROOT=str(Path(scratch) / "delivery"), PYTHONUTF8="1")
        tests = ROOT / "tests" / "acceptance" / "test_bundled_recruitment.py"
        command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short",
                   "--basetemp", str(Path(scratch) / "test"), str(tests)]
        code = subprocess.run(command, cwd=ROOT, env=env).returncode
    if not code:
        print("通过：浏览器、岗位读取、附件和图片发送顺序、异常停止与回执检查。真实平台仍需本人登录。")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
