# 安装与运行

[体验离线演示](docs/demo.md) · [交给编码智能体安装](docs/agent-install.md) · [返回首页](README.md)

以下命令在 Windows PowerShell 中执行。只看示例可直接打开 `docs/demo.html`。内置招聘服务随仓库提供，按 [PolyForm Noncommercial 1.0.0](recruitment_service/LICENSE) 许可使用。安装与离线自检不需要模型密钥或招聘账号。

## 安装工作台

准备 Git、Python 3.11（带 `py` 启动器）、Node.js 22、npm 和 Edge。已有 Chrome 的用户也可选择 Chrome。导出图片优先用本机的 `pdftoppm`，找不到时自动用 Python 依赖中的 PyMuPDF。

```powershell
git --version
py -3.11 --version
node --version
npm.cmd --version
```

```powershell
git clone https://github.com/tiankuolu/ai-job-search-cn.git
Set-Location ai-job-search-cn
.\start-integrated.ps1 -InstallDependencies -Check
```

安装阶段需要联网。脚本创建 `.venv`、安装 Python 和前端依赖、构建工作台。`-Check` 随后用隔离浏览器和虚构岗位测试搜索、PDF、图片、打招呼语及中断处理。完成后自动退出，不创建个人档案，不连接真实招聘平台。使用 Chrome 时给自检和启动命令都加上 `-BrowserChannel chrome`。

想直接启动并手动填资料，可将上面的最后一行改为 `.\start-integrated.ps1 -InstallDependencies`。已有工作区或想从基版简历导入时，请先按下文准备资料，再启动工作台。后续命令都从仓库根目录运行。

## 准备自己的工作区

默认工作区为仓库同级的 `jobsearch-workspace/`，资料放在其下的 `求职材料/个人资料/`。已有工作区时，先在当前窗口设置 `JOBSEARCH_WORKSPACE_ROOT` 和 `JOBSEARCH_MATERIALS_ROOT` 指向已有目录。每次启动新终端需要重新设置未持久化的环境变量。

**手动填表**可以直接[启动工作台](#启动工作台)。首次启动只创建缺失的规则、三份 Markdown 模板和一个空的项目索引，重复执行会保留已有内容。按[资料格式](docs/profile-format.md)填写姓名、教育经历、联系方式、求职偏好，以及至少两个项目的事实档案。空索引中的日期和项目列表需要本人核实后填写。

## 从已有简历开始

先运行上面的安装自检，再按[配置模型](#配置模型)设置当前 PowerShell 窗口的环境变量。将简历正文另存为 UTF-8 纯文本，放在代码仓库外。以下命令只适用于尚无 `candidate.md`、`preferences.md`、`evidence.md` 的资料目录。

```powershell
$resume = Read-Host '简历文本文件的完整路径'
.\.venv\Scripts\python.exe -m jobsearch_agents setup $resume
.\.venv\Scripts\python.exe tools/init_workspace.py
```

第一条 Python 命令会将简历文本交给当前模型，整理成三份资料。第二条补齐规则和项目索引。请对照原文检查输出，自己补充项目编号、技术栈、验证范围和证据来源。已存在的资料应直接编辑，避免丢失人工修订。

## 配置模型

启动后可以在「设置 → 模型与连接」选择服务商和模型，保存配置。远程模型会收到运行任务需要的简历、项目档案和 JD。请使用信任的服务，并检查所选模型对 JSON 结构化输出和工具调用的支持。

也可以在当前 PowerShell 窗口设置环境变量，工作台的供应商保持为环境变量模式。以下命令隐藏输入的 API Key。

```powershell
$env:JOBSEARCH_LLM_BASE_URL = Read-Host 'OpenAI 兼容接口地址'
$env:JOBSEARCH_LLM_MODEL = Read-Host '模型名称'
$env:JOBSEARCH_LLM_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host '模型 API Key' -AsSecureString)).Password
```

如果指定了 `JOBSEARCH_DEEPSEEK_ENV_FILE`，环境变量模式也会从该文件读取 `DEEPSEEK_BASE_URL` 和 `DEEPSEEK_API_KEY`。不要把密钥、完整模型日志或个人档案提交到仓库。

## 启动工作台

```powershell
.\start-integrated.ps1 -SkipWebBuild
```

打开 [http://127.0.0.1:8765](http://127.0.0.1:8765)。前端代码变化后去掉 `-SkipWebBuild` 重新构建。按 Ctrl+C 停止工作台和内置招聘浏览器。

- **只想做简历**，按[第一次生成简历](docs/first-application.md)添加 JD 并导出，无需登录。也可以用 `.\start-web.ps1 -SkipBuild` 单独启动工作台，未配置外部服务时为手动模式。
- **想搜岗位或投递**，点「招聘平台」，确认显示「内置服务」。选择 BOSS 直聘，点「打开登录浏览器」，在弹出的独立窗口本人扫码或验证。返回工作台点「检查登录状态」，显示「账号已登录」后即可搜索或导入收藏。默认只保存岗位，勾选 AI 分析或自动准备材料才需要配置模型和资料。首次投递建议只选一个岗位，核对材料、自动招呼设置与[实测范围](docs/automatic-delivery.md)后再决定是否投递。

## 用示例资料生成简历

这一步可选，要求已经安装依赖并配置模型，可能产生模型费用。打开新的 PowerShell 窗口，进入仓库根目录。下面的命令将虚构资料复制到一个新建的临时工作区，只调用简历制作程序，不会接入招聘浏览器。命令结束后关闭此窗口，避免之后的工作误用示例资料。

```powershell
$ErrorActionPreference = 'Stop'
$demo = Join-Path $PWD ('.artifacts/example-' + [guid]::NewGuid().ToString('N'))
$env:JOBSEARCH_WORKSPACE_ROOT = $demo
$env:JOBSEARCH_MATERIALS_ROOT = Join-Path $demo 'materials'
New-Item -ItemType Directory -Path $env:JOBSEARCH_MATERIALS_ROOT | Out-Null
Copy-Item -LiteralPath 'docs/examples/profile' -Destination (Join-Path $env:JOBSEARCH_MATERIALS_ROOT '个人资料') -Recurse
.\.venv\Scripts\python.exe tools/init_workspace.py
.\.venv\Scripts\python.exe -m tools.make_resume --job docs/examples/retrieval.md --output (Join-Path $demo 'retrieval')
.\.venv\Scripts\python.exe -m tools.make_resume --job docs/examples/backend.md --output (Join-Path $demo 'backend')
Invoke-Item $demo
```

使用自己配置的模型时，生成内容可能与[示例 PDF](docs/examples/retrieval.pdf)不同。命令行需要尚不存在的输出目录，使用 Chrome 时可追加 `--browser-channel chrome`。生成稿要求 A4 单页，正文占用可用高度的 95% 至 100%，最小字号为 9pt。人工编辑稿按当前保存的正文导出，不会按生成稿占用率自动改写。

## 常见情况

| 现象 | 处理 |
| --- | --- |
| 提示缺少项目档案或技术栈 | 检查 `index.json` 的日期、文件名、项目编号和每个档案开头的 `## 简历技术栈`，参照[完整示例](docs/examples/profile/)。 |
| 浏览器无法启动 | 确认 Edge 已安装，或改用 `.\start-integrated.ps1 -BrowserChannel chrome -Check`。同一个工作区只开一个招聘浏览器。 |
| 工作台显示「手动模式」 | 用 Ctrl+C 停掉原工作台，再运行 `.\start-integrated.ps1`。端口被其他程序占用时可加 `-Port 8766` 并访问新地址。 |
| 自检通过，平台未登录或要求验证 | 自检只用模拟页面。本人在招聘浏览器完成登录和验证，保留登录页并重新检查状态。 |
| 上传了附件，投递显示「待核实」 | 先查看平台对应会话。仅上传成功不代表对方已收到，请勿整批重发。 |

命令行完整参数见 `.\.venv\Scripts\python.exe -m jobsearch_agents --help`。还可以查看 [Codex](docs/codex.md)、[ZCode](docs/zcode.md)、[项目技能](.agents/skills/china-job-search/SKILL.md)与[开发检查](README.md#开发与实现)。
