# 本地部署

按 [README](README.md) 启动核心工作台，再按[资料格式](docs/profile.md)准备本地候选人档案。

## 独立资料目录

工作区默认是项目根目录。个人资料默认放在同级的 `jobsearch-materials/`。通过 `JOBSEARCH_WORKSPACE_ROOT` 和 `JOBSEARCH_MATERIALS_ROOT` 可指定其他目录。运行数据库和日志默认在 `runs/`。

## 招聘服务

BOSS 功能需要一个兼容本项目的本地招聘服务。客户端契约可以从 [bridge.py](jobsearch_agents/delivery/bridge.py) 和 [service.py](jobsearch_agents/delivery/service.py) 查看。须由使用者另行提供服务，服务与工作台应在同一设备运行。

有兼容的 `get_jobs` 服务时，可通过 `tools/setup_delivery.py --help` 查看配置参数。使用集成启动脚本还需要 JDK、Gradle、Poppler 和兼容的 Java 构建产物。默认桥接端口为 9527，工作台端口为 8765。本地生成的连接令牌位于 `runs/delivery/settings.json`。

## 开发检查

```powershell
py -3.11 -m pip install -r requirements-web.txt
py -3.11 tools/lint_skills.py
py -3.11 tools/security_guards.py
py -3.11 -m pytest tests/test_workspace_layout.py tests/test_boss_title.py -q
```

前端检查请在 `frontend/` 执行 `npm ci`、`npm test` 和 `npm run build`。
