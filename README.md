# 中国求职工作台

面向中文岗位的本地求职工作台。导入岗位描述（JD），用自己的项目事实生成定制简历，在线核对和编辑，再导出可编辑 HTML、A4 PDF 和 PNG。

## 能做什么

| 环节 | 功能 |
| --- | --- |
| 整理岗位 | 手动录入 JD，导入 Markdown、PDF 或图片，或解析受支持的招聘链接 |
| 分析匹配 | 提取任职条件和关键词，依据候选人资料生成匹配分析 |
| 定制简历 | 从项目事实档案选材，记录证据关联，检查 ATS 关键词和版面 |
| 编辑与导出 | 保存修改、比较版本，导出 HTML、PDF、PNG |
| 准备申请材料 | 生成打招呼语、项目介绍、自我描述和英文简历副本 |
| 招聘平台集成 | 连接兼容的本地招聘服务后，可读取 BOSS 收藏并执行已确认的投递 |

## 快速开始

当前启动脚本面向 Windows。准备 Python 3.11、Node.js 22、npm，以及 Microsoft Edge。手动录入、分析和导出无需招聘平台账号。

在仓库根目录运行：

```powershell
$env:JOBSEARCH_MATERIALS_ROOT = Join-Path (Split-Path (Get-Location).Path -Parent) 'jobsearch-materials'
$profile = Join-Path $env:JOBSEARCH_MATERIALS_ROOT '个人资料'
if (-not (Test-Path -LiteralPath $profile)) {
    New-Item -ItemType Directory -Path $profile -Force | Out-Null
    Copy-Item .\markets\china\profile\* -Destination $profile -Recurse
}
.\start-web.ps1 -InstallDependencies
```

1. 在浏览器打开 [本地工作台](http://127.0.0.1:8765/)。
2. 填写仓库外的候选人档案、求职偏好、证据和项目事实。简历生成所需字段和样例见[资料格式](docs/profile.md)。
3. 在工作台「设置」中选模型并测试连接。也可通过 `JOBSEARCH_LLM_BASE_URL`、`JOBSEARCH_LLM_MODEL` 和 `JOBSEARCH_LLM_API_KEY` 配置兼容接口。
4. 选择「添加 JD」，保存岗位后分析、生成、核对和导出。各阶段产生的材料可以在工作台查看。

前端已构建时，可用 `.\start-web.ps1 -SkipBuild` 启动。命令行入口可用 `py -3.11 -m jobsearch_agents --help` 查看。

## 招聘平台集成

BOSS 收藏导入、登录和真实投递依赖另外部署的本地招聘服务。该服务需要实现项目使用的 `/api/jobsearch` 接口。仓库包含 Python 客户端和本地启动脚本，招聘服务源码、浏览器登录状态、账号和会话数据需另行配置。详情见[本地部署](SETUP.md)。

## 项目结构

- `frontend/` 包含 React 和 TypeScript 工作台。
- `jobsearch_agents/` 包含 FastAPI 服务、CLI、简历生成、证据校验和版本管理。
- `markets/china/` 包含中文工作流、资料模板和招聘来源配置。
- `tests/` 包含可在开发环境运行的检查与回归测试。
- `third_party/` 保留所引用组件的来源和许可。

## 数据与隐私

工作台默认只监听 `127.0.0.1`。请把真实简历、项目事实、招聘会话、申请记录、数据库、模型密钥和运行日志存放在仓库外或 Git 忽略目录中。模型生成会把所用候选人资料与 JD 发送给选择的模型服务。需要设备内处理时，可选择本地模型。

## 来源与许可

本项目基于 [ai-job-search](https://github.com/MadsLorentzen/ai-job-search) 开发，使用 [MIT 许可证](LICENSE)。简历模板与写作参考来自 [ASu-skills](third_party/asu-skills/SOURCE.md)，ATS 评分参考 [Resume Matcher](third_party/resume-matcher/SOURCE.md)。
