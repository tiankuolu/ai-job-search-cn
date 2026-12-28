# 安装与运行

[体验离线演示](docs/demo.md) · [交给编码智能体安装](docs/agent-install.md) · [返回首页](README.md)

以下命令在 Windows PowerShell 中执行。仅查看示例可以直接打开 `docs/demo.html`。用自己的资料生成简历需要本地工作台和可用的模型，自动搜索或投递才需要额外接入招聘服务。

## 安装工作台

准备 Git、Python 3.11、Node.js 22 和 npm。默认使用本机 Edge 渲染 PDF，用 Poppler 的 `pdftoppm` 生成预览图。安装 Poppler 后，将包含 `pdftoppm.exe` 的目录加入 PATH，在新窗口检查。

```powershell
git --version
py -3.11 --version
node --version
npm --version
Get-Command pdftoppm
```

```powershell
git clone https://github.com/tiankuolu/ai-job-search-cn.git
Set-Location ai-job-search-cn
py -3.11 -m pip install -r requirements-web.txt
npm --prefix frontend ci
npm --prefix frontend run build
```

后续命令都从仓库根目录运行。首次使用也可以用 `.\start-web.ps1 -InstallDependencies` 完成依赖安装、构建和启动。该脚本通过 `py -3.11` 选择解释器。若使用独立虚拟环境，请用该环境的 `python -m pip install -r requirements-web.txt` 安装，完成前端构建后用同一解释器运行 `python -m jobsearch_agents.web`。

## 准备自己的工作区

默认工作区为仓库同级的 `jobsearch-workspace/`，资料放在其下的 `求职材料/个人资料/`。已有工作区时，先在当前窗口设置 `JOBSEARCH_WORKSPACE_ROOT` 和 `JOBSEARCH_MATERIALS_ROOT` 指向已有目录。每次启动新终端需要重新设置未持久化的环境变量。

**手动填表**可以直接执行以下命令。如果希望从简历原文自动整理资料，请先看下一节，避免提前创建空白档案。

```powershell
py -3.11 tools/init_workspace.py
```

初始化脚本只创建缺失的规则、三份 Markdown 模板和一个空的项目索引，重复执行会保留已有内容。按[资料格式](docs/profile-format.md)填写姓名、教育经历、联系方式、求职偏好，以及至少两个项目的事实档案。空索引中的日期和项目列表需要本人核实后填写。

## 从已有简历开始

先[配置模型](#配置模型)。将自己的简历正文另存为 UTF-8 纯文本，放在代码仓库外。以下命令只适用于尚无 `candidate.md`、`preferences.md`、`evidence.md` 的资料目录。

```powershell
$resume = Read-Host '简历文本文件的完整路径'
py -3.11 -m jobsearch_agents setup $resume
py -3.11 tools/init_workspace.py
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
.\start-web.ps1 -SkipBuild
```

打开 [http://127.0.0.1:8765](http://127.0.0.1:8765)。前端代码变化后运行 `.\start-web.ps1` 重新构建。按[第一次生成简历](docs/first-application.md)添加 JD 并导出，按 Ctrl+C 停止本次服务。

## 用示例资料生成简历

这一步可选，要求已经安装依赖并配置模型，可能产生模型费用。打开新的 PowerShell 窗口，进入仓库根目录。下面的命令将虚构资料复制到一个新建的临时工作区，只调用简历制作程序，不会接入招聘浏览器。命令结束后关闭此窗口，避免之后的工作误用示例资料。

```powershell
$ErrorActionPreference = 'Stop'
$demo = Join-Path $PWD ('.artifacts/example-' + [guid]::NewGuid().ToString('N'))
$env:JOBSEARCH_WORKSPACE_ROOT = $demo
$env:JOBSEARCH_MATERIALS_ROOT = Join-Path $demo 'materials'
New-Item -ItemType Directory -Path $env:JOBSEARCH_MATERIALS_ROOT | Out-Null
Copy-Item -LiteralPath 'docs/examples/profile' -Destination (Join-Path $env:JOBSEARCH_MATERIALS_ROOT '个人资料') -Recurse
py -3.11 tools/init_workspace.py
py -3.11 -m tools.make_resume --job docs/examples/retrieval.md --output (Join-Path $demo 'retrieval')
py -3.11 -m tools.make_resume --job docs/examples/backend.md --output (Join-Path $demo 'backend')
Invoke-Item $demo
```

使用自己配置的模型时，生成内容可能与[示例 PDF](docs/examples/retrieval.pdf)不同。命令行需要尚不存在的输出目录，使用 Chrome 时可追加 `--browser-channel chrome`。生成稿要求 A4 单页，正文占用可用高度的 95% 至 100%，最小字号为 9pt。人工编辑稿按当前保存的正文导出，不会按生成稿占用率自动改写。

## 常见情况

| 现象 | 处理 |
| --- | --- |
| 提示缺少项目档案或技术栈 | 检查 `index.json` 的日期、文件名、项目编号和每个档案开头的 `## 简历技术栈`，参照[完整示例](docs/examples/profile/)。 |
| 提示找不到浏览器或 `pdftoppm` | 确认使用的浏览器已安装，在启动服务的同一终端运行 `Get-Command pdftoppm`。 |
| 只想导出 PDF，页面提示未连接招聘服务 | 使用「添加 JD」手动输入岗位。独立模式可以生成和下载材料。 |
| 想导入 BOSS 收藏或批量发送 | 先核对[招聘服务接口与适配要求](docs/automatic-delivery.md)。本仓库不包含该服务。 |

命令行完整参数见 `py -3.11 -m jobsearch_agents --help`。还可以查看 [Codex](docs/codex.md)、[ZCode](docs/zcode.md)、[项目技能](.agents/skills/china-job-search/SKILL.md)与[开发检查](README.md#开发与实现)。
