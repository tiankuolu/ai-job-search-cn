<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="中文求职 Agent · 同一份经历，为每个岗位写一份简历。">
</p>

# 你的海投还不够「海」

大环境不好，大家都劝你多投几家。你在 BOSS 上收藏了 50 个岗位，给第一家改简历花了半小时，第二家的聊天框里还停着一句「您好」。剩下 48 个，明天再说。

**你把个人资料维护好，把想找的岗位写清楚，剩下的重复活交给 AI。**

中文求职 Agent 帮你批量找岗位、逐份核对 JD、定制简历、自动写打招呼语。

你确认材料后，工作台在 BOSS 上[批量自动投递](#boss-直聘批量投递)。**发不了附件，就先发图片简历，确认发出后再发打招呼语。** 能发附件时优先发 PDF。

<p align="center">
  <strong><a href="https://github.com/tiankuolu/ai-job-search-cn/raw/refs/heads/main/docs/media/demo.zip">下载离线演示</a></strong> ·
  <a href="https://raw.githubusercontent.com/tiankuolu/ai-job-search-cn/main/docs/media/showcase.mp4">看 40 秒视频</a> ·
  <a href="#快速开始">快速开始</a>
</p>

> **仓库已内置[招聘服务](docs/automatic-delivery.md)。** 克隆后一条命令安装并启动工作台，用自己的 BOSS 账号登录即可搜索岗位、导入收藏。无需另装 Java、Gradle 或下载数据库。内置服务仅限非商业用途。

[![从检索岗切换到后端岗，查看不同的简历和打招呼语，再预演批量投递。](docs/media/showcase.gif)](docs/demo.md)

## 你想找什么工作？

> 我想在北京找 RAG 应用开发或 Python 后端实习。两周内能到岗，每周 4 天，可以连续实习 5 个月。

把这些条件写进[求职偏好](docs/examples/profile/preferences.md)，再把做过的项目、自己负责的部分和能核实的结果整理进[个人资料](docs/profile-format.md)。以后换一家投，就不用从头介绍自己了。

1. **批量找岗位。** 选 BOSS 直聘、实习僧、猎聘或牛客，登录后输入多个关键词，一次最多读取 100 个岗位。当前搜索面向北京实习岗，也可以直接导入 BOSS 收藏。只导入岗位无需 API Key。
2. **逐份核对 JD。** AI 对照你的经历和到岗安排，区分硬性条件和加分项。比如「每周至少到岗 5 天」和你的时间有冲突。遇到「有 FAISS 经验优先」，AI 会从项目档案里找你实际用过它的经历。
3. **按岗准备材料。** 勾选「搜索后自动准备已导入岗位的材料」，AI 会为每个导入的岗位挑选相关经历，调整项目顺序，写好简历和打招呼语。投递前可以逐份修改、确认并导出。

## 换个岗位，第一句话怎么写？

下面两份简历和两段打招呼语来自[同一份虚构档案](docs/examples/profile/)。林一苇做过文档问答助手「问页」和异步任务服务「轻舟」。

### 投 RAG 应用开发实习生

招聘方想知道你怎么做混合检索、怎么评测效果。这份简历先写「问页」，开场就给出同一批题上的对比结果。[看岗位原文](docs/examples/retrieval.md) · [看简历 PDF](docs/examples/retrieval.pdf)

> 您好，我想申请 RAG 应用开发实习生。我用 BM25 和 FAISS 做过讲义检索。在 80 道问题上，前五条结果命中标注段落的题数从 56 题增到 68 题。我每周可到岗 4 天，能实习 5 个月，期待和您聊聊。

### 投 Python 后端开发实习生

这家更关心用户重复提交时会不会创建多条任务。简历把「轻舟」放在前面，打招呼时直接讲一次并发测试。[看岗位原文](docs/examples/backend.md) · [看简历 PDF](docs/examples/backend.pdf)

> 您好，我想申请 Python 后端开发实习生。我做过异步任务服务，用 PostgreSQL 联合唯一约束处理重复提交。在本地同时发出 20 个相同请求，只生成了一条任务记录。我每周可到岗 4 天，能实习 5 个月，期待交流。

### [ASu Skills](https://github.com/Hisn00w/ASu-skills) 怎么帮你写简历？

- [great-resume](third_party/asu-skills/skills/great-resume/SKILL.md) 帮你从 JD 里找出招聘方看重的能力，对照项目记录，把你做过的事和取得的结果写进简历与打招呼语。
- [make-resume](third_party/asu-skills/skills/make-resume/SKILL.md) 提供可编辑的单栏简历模板和排版检查方法。你可以在工作台直接改正文，再导出单页 PDF 和 PNG 图片简历。

举个例子，检索岗的初稿把「检索不到结果」列为接口报错的条件。[项目记录](docs/examples/profile/项目事实档案/问页.md)只提到为这种情况写过回归测试。核对后，最终稿删掉了报错的说法，保留了用 pytest 测试空召回的经历。

<details>
<summary><strong>查看工作台实机截图</strong>　对照岗位、编辑简历、检查关键词</summary>

![真实工作台中选中检索岗，右侧显示匹配项和待核对的关键词](docs/media/workbench.png)

按 <kbd>Ctrl</kbd> + <kbd>K</kbd>（macOS 用 <kbd>⌘</kbd> + <kbd>K</kbd>）搜索已保存的岗位。选中岗位后，直接在中间改简历，右侧「匹配」可以定位关键词，「材料」可以编辑、复制打招呼语。ATS 分数用于找出遗漏，无法预测招聘方的筛选结果。

两侧面板可以分别收起。窄屏上用「简历」和「岗位与材料」来回对照，点击放大按钮可以按实际宽度阅读和修改正文。

</details>

## BOSS 直聘批量投递

在「BOSS 批量投递」里，先看清楚每家公司将收到哪份简历、哪段打招呼语，再勾选并确认。每批最多 100 个岗位，工作台会核对材料版本和已有投递记录，按顺序联系招聘者。

| 遇到的情况 | 工作台怎么做 |
| --- | --- |
| 不能直接发附件，或附件栏已满，尚未尝试发 PDF | **先发 PNG 图片简历，确认发出后再发打招呼语。** |
| 可以直接发附件 | 优先发该岗位的 PDF，确认发出后再发打招呼语。 |
| 已经尝试发送，但结果不明确 | 暂停这个岗位的后续发送，标为「待核实」，避免重复打扰。 |

![BOSS 批量投递确认窗口，逐个核对岗位、简历和打招呼语](docs/media/batch.png)

内置服务已用真实浏览器和本地模拟页面验证两种发送顺序，仍待真实会话验证。旧版外部服务曾在三个真实会话中核实图片简历和打招呼语。[查看验证范围、平台限制和中断恢复方法](docs/automatic-delivery.md)

## 快速开始

**先试用。** 下载[离线演示包](https://github.com/tiankuolu/ai-job-search-cn/raw/refs/heads/main/docs/media/demo.zip)，解压后打开 `demo.html`，无需安装、登录或 API Key。已克隆仓库的读者可以直接打开 [docs/demo.html](docs/demo.html)。

**用自己的资料。** 准备好 Windows PowerShell、Git、Python 3.11、Node.js 22、npm 和 Edge。想让 AI 从基版简历文本生成个人档案，请先看[从已有简历开始](SETUP.md#从已有简历开始)。手动填写资料可直接运行以下命令。

```powershell
git clone https://github.com/tiankuolu/ai-job-search-cn.git
Set-Location ai-job-search-cn
.\start-integrated.ps1 -InstallDependencies
```

1. 打开 [127.0.0.1:8765](http://127.0.0.1:8765)，点「招聘平台 → 打开登录浏览器」，本人扫码登录 BOSS 直聘，返回工作台点「检查登录状态」。现在就能搜索岗位或导入收藏。只做简历可以跳过登录，手动添加 JD。
2. 要让 AI 分析 JD、写简历和打招呼语，在「设置 → 模型与连接」配置模型，按[资料格式](docs/profile-format.md)填写个人信息和至少两个项目的事实档案。
3. 选中岗位生成材料，在「BOSS 批量投递」核对公司、简历和打招呼语。**只有确认投递后才会联系招聘者。**

以后运行 `.\start-integrated.ps1` 即可。想先验证安装，可运行 `.\start-integrated.ps1 -Check`，用虚构资料离线测试，不登录平台、不联系招聘者。

[完整安装说明](SETUP.md)　·　[交给编码智能体安装](docs/agent-install.md)　·　[第一次生成简历](docs/first-application.md)

## 数据与隐私

个人材料默认放在仓库同级的 `jobsearch-workspace/求职材料/`。`runs/` 保存任务、模型输入输出和材料版本，其中 `delivery/recruitment/` 保存独立浏览器的登录资料和投递回执。`.artifacts/` 保存开发中间文件。这些目录不随仓库分发。使用远程模型时，当前任务所需的 JD、个人资料和项目内容会发给你选择的服务商。分享日志、截图或提交问题前请先脱敏。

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
    H -. 用户确认 .-> J[内置招聘服务]
    J -. 回执 .-> C
```

[前端布局与交互](frontend/README.md) · [生成与导出](jobsearch_agents/delivery/) · [招聘服务](recruitment_service/) · [模型与工具调用](jobsearch_agents/runtime/) · [中文工作流](markets/china/workflows/index.md) · [版本记录](CHANGELOG.md)

<details>
<summary>命令行、开发检查与贡献</summary>

命令行还支持分析、排序、调研、求职状态和面试练习。用 `.\.venv\Scripts\python.exe -m jobsearch_agents --help` 查看全部命令。按[安装说明](SETUP.md)配置工作台后，在仓库根目录运行以下检查。首页测试会读取前端构建产物，请先构建再运行 Python 测试。

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python tools/lint_skills.py
& $python tools/security_guards.py
& $python tools/check_ui_contract.py --check
npm --prefix frontend test
npm --prefix frontend run build
& $python -m pytest -q --basetemp=.artifacts/pytest
.\start-integrated.ps1 -SkipWebBuild -Check
```

欢迎提交 [Issue](https://github.com/tiankuolu/ai-job-search-cn/issues) 或 [Pull Request](https://github.com/tiankuolu/ai-job-search-cn/pulls)。请提供可复现的操作步骤、运行环境和脱敏后的结果。涉及真实模型、招聘账号或发送的验证请先阅读 [AGENTS.md](AGENTS.md) 和[接入说明](docs/automatic-delivery.md)。

</details>

## 来源与许可

项目基于 [MadsLorentzen/ai-job-search](https://github.com/MadsLorentzen/ai-job-search) 开发，保留 [MIT 许可](LICENSE)。简历规范、模板和编辑组件来自 [ASu-skills](third_party/asu-skills/SOURCE.md)。匹配、选材与部分模型接入代码改编自 [Resume Matcher](third_party/resume-matcher/SOURCE.md)，沿用其 Apache 2.0 许可。

[内置招聘服务](recruitment_service/NOTICE.md) 参考 [get_jobs](https://github.com/loks666/get_jobs) 及工作台适配版，用 Python 和 Playwright 实现。该目录单独采用 [PolyForm Noncommercial 1.0.0](recruitment_service/LICENSE)，**仅限非商业用途**。
