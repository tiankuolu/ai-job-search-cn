<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="中文求职 Agent · 同一份经历，为每个岗位写一份简历。">
</p>

<p align="center">
  <strong><a href="https://github.com/tiankuolu/ai-job-search-cn/raw/refs/heads/main/docs/media/demo.zip">下载离线演示</a></strong>　·　
  <a href="https://raw.githubusercontent.com/tiankuolu/ai-job-search-cn/main/docs/media/showcase.mp4">看 40 秒视频</a>　·　
  <a href="#快速开始">快速开始</a>　·　
  <a href="docs/automatic-delivery.md">BOSS 批量投递</a>　·　
  <a href="#开发与实现">开发文档</a>
</p>

**中文求职 Agent** 是一个在本地运行的求职工作台。你维护一份个人档案，工作台根据每份岗位描述（JD）挑选项目、调整简历篇幅，起草打招呼语。你可以对照原文编辑，导出 PDF 和图片，按岗位保留版本与申请记录。

[![离线演示动图。切换检索和后端岗位，对照事实、编辑打招呼语、预演投递分支。](docs/media/showcase.gif)](docs/demo.md)

<p align="center">
  <sub>动图展示离线交互版。解压后打开 <code>demo.html</code> 就能操作，无需安装、登录或 API Key。<a href="docs/demo.md">查看实机画面和示例资料 →</a></sub>
</p>

## 同一个人，投两个岗位

林一苇做过一个文档问答助手和一个异步任务服务。投检索岗时，招聘方想知道检索效果怎么测。换成后端岗，问题变成了“用户点两次提交，会不会创建两条任务？”

| 岗位原文 | 简历首先展开的经历 | 实际导出 |
| --- | --- | --- |
| [RAG 应用开发实习生](docs/examples/retrieval.md) | **问页** · 用同一批 80 道题评测，前五条结果命中标注段落的题数从 56 增至 68。 | [查看单页 PDF](docs/examples/retrieval.pdf) |
| [Python 后端开发实习生](docs/examples/backend.md) | **轻舟** · 通过数据库唯一约束处理重复提交。相同条件下发起 20 个并发请求，只创建一条任务记录。 | [查看单页 PDF](docs/examples/backend.pdf) |

**事实核对会改掉什么？** 检索岗的初稿把“空召回”写成了接口报错条件。[项目档案 PAGE-04](docs/examples/profile/项目事实档案/问页.md) 只记录了对应的回归测试。审查后，这项经历回到了测试部分。两份 PDF 都由工作台用同一套[虚构资料](docs/examples/profile/)生成，数字仅用于演示。

<details>
<summary><strong>查看工作台实机截图</strong>　对照岗位、编辑简历、检查关键词</summary>

![真实工作台中选中检索岗，右侧显示匹配项和待核对的关键词](docs/media/workbench.png)

按 <kbd>Ctrl</kbd> + <kbd>K</kbd>（macOS 用 <kbd>⌘</kbd> + <kbd>K</kbd>）搜索已保存的岗位。选中岗位后，直接在中间改简历，右侧「匹配」可以定位关键词，「材料」可以编辑、复制打招呼语。ATS 分数用于找出遗漏，无法预测招聘方的筛选结果。

两侧面板可以分别收起。窄屏上用「简历」和「岗位与材料」来回对照，点击放大按钮可以按实际宽度阅读和修改正文。

</details>

## 快速开始

**只想试用**，下载[离线演示包](https://github.com/tiankuolu/ai-job-search-cn/raw/refs/heads/main/docs/media/demo.zip)并打开里面的 `demo.html`。已经克隆仓库的读者可以直接打开 [docs/demo.html](docs/demo.html)。

**想用自己的资料**，在 Windows PowerShell 中准备好 Git、Python 3.11、Node.js 22 和 npm。导出简历还需要 Edge 和可从命令行运行的 Poppler `pdftoppm`。

```powershell
git clone https://github.com/tiankuolu/ai-job-search-cn.git
Set-Location ai-job-search-cn
py -3.11 tools/init_workspace.py
.\start-web.ps1 -InstallDependencies
```

打开 [127.0.0.1:8765](http://127.0.0.1:8765)，在「设置 → 模型与连接」配置模型。初始化只补齐缺少的空白文件。按[资料格式](docs/profile-format.md)填写个人信息和至少两个项目的事实档案，就可以从「添加 JD」开始。

已有基版简历文本，可以在初始化前用 [setup 命令](SETUP.md#从已有简历开始)整理出三份资料，随后核对项目事实。手动添加 JD、生成材料和下载文件都可以独立运行。

[完整安装说明](SETUP.md)　·　[交给编码智能体安装](docs/agent-install.md)　·　[第一次生成简历](docs/first-application.md)

## BOSS 直聘批量投递

先在左侧筛选目标岗位，再打开「BOSS 批量投递」。逐份查看已导出的简历和招呼语，勾选后确认投递。工作台会核对材料版本和投递记录，按顺序联系招聘者。

| 招聘端状态 | 批量流程 |
| --- | --- |
| 可以直接发附件 | 先发 PDF，确认附件回执后再发招呼语。 |
| 明确不能发附件或附件栏已满，且尚未尝试发送 PDF | 改发 PNG 图片简历，确认发出后再发招呼语。 |
| 已尝试发送但回执不明 | 将该岗位标为待核实，保留记录供人工检查。 |

> **接入范围**　真实搜索、导入 BOSS 收藏和批量发送需要独立的本地招聘服务。本仓库提供工作台、接口客户端和回执校验，未附带适配版 `get_jobs`。图片路径已有实机记录，PDF 直发到招聘者的路径目前只通过了接口测试。[查看接入条件、实测范围和恢复步骤](docs/automatic-delivery.md)

## 数据与隐私

个人材料默认放在仓库同级的 `jobsearch-workspace/求职材料/`。`runs/` 保存任务、模型输入输出和材料版本，`.artifacts/` 保存开发中间文件。使用远程模型时，当前任务所需的 JD、个人资料和项目内容会发给你选择的服务商。分享日志、截图或提交问题前请先脱敏。

## 开发与实现

```mermaid
flowchart LR
    A[岗位 JD] --> B[React 工作台]
    B --> C[FastAPI]
    D[个人资料与项目事实] --> E[选材、写作与审查]
    C --> E
    E <--> F[模型服务]
    E --> G[可编辑 HTML]
    G --> H[PDF 与 PNG]
    C <--> I[(SQLite 版本与状态)]
    H -. 用户确认 .-> J[可选的本地招聘服务]
    J -. 回执 .-> C
```

[前端布局与交互](frontend/README.md) · [生成与导出](jobsearch_agents/delivery/) · [模型与工具调用](jobsearch_agents/runtime/) · [中文工作流](markets/china/workflows/index.md) · [版本记录](CHANGELOG.md)

<details>
<summary>命令行、开发检查与贡献</summary>

命令行还支持分析、排序、调研、求职状态和面试练习。用 `py -3.11 -m jobsearch_agents --help` 查看全部命令。配置开发环境后，在仓库根目录运行以下检查。

```powershell
py -3.11 tools/lint_skills.py
py -3.11 tools/security_guards.py
py -3.11 tools/check_ui_contract.py --check
py -3.11 -m pytest -q --basetemp=.artifacts/pytest
npm --prefix frontend test
npm --prefix frontend run build
```

欢迎提交 [Issue](https://github.com/tiankuolu/ai-job-search-cn/issues) 或 [Pull Request](https://github.com/tiankuolu/ai-job-search-cn/pulls)。请提供可复现的操作步骤、运行环境和脱敏后的结果。涉及真实模型、招聘账号或发送的验证请先阅读 [AGENTS.md](AGENTS.md) 和[接入说明](docs/automatic-delivery.md)。

</details>

## 来源与许可

项目基于 [MadsLorentzen/ai-job-search](https://github.com/MadsLorentzen/ai-job-search) 开发，保留 [MIT 许可](LICENSE)。简历规范、模板和编辑组件来自 [ASu-skills](third_party/asu-skills/SOURCE.md)。匹配、选材与部分模型接入代码改编自 [Resume Matcher](third_party/resume-matcher/SOURCE.md)，沿用其 Apache 2.0 许可。独立招聘服务遵循各自的许可。
