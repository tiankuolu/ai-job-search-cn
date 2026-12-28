<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="中文求职 Agent · 同一份经历，为每个岗位写一份简历。">
</p>

# 你的海投还不够「海」

大环境不好，大家都劝你多投几家。可在 BOSS 上收藏 50 个岗位容易，给 50 家公司改简历、想开场白，得熬到几点？

**你把个人资料维护好，把想找的岗位写清楚，剩下的重复活交给 AI。**

中文求职 Agent 帮你批量找岗位，一次最多读取 100 份 JD。AI 逐份核对要求，按岗定制简历、自动写打招呼语。你勾选岗位、确认材料后，工作台就能在 BOSS 直聘[批量自动投递](#boss-直聘批量投递)。

能发附件就优先发 PDF。发不了附件，就**先发图片简历，确认发出后再发打招呼语**。

<p align="center">
  <strong><a href="https://raw.githubusercontent.com/tiankuolu/ai-job-search-cn/main/docs/media/showcase.mp4">看 40 秒演示</a></strong> ·
  <a href="https://github.com/tiankuolu/ai-job-search-cn/raw/refs/heads/main/docs/media/demo.zip">下载交互演示</a> ·
  <a href="#快速开始">快速开始</a>
</p>

[![同一份档案切换两个岗位，比较简历重点、核对事实、修改打招呼语并预演投递。](docs/media/showcase.gif)](docs/demo.md)

## 换个岗位，第一句话怎么写？

两份 JD 都写着「熟悉 Python」。[林一苇的虚构档案](docs/examples/profile/)里恰好有两个 Python 项目。用同一份档案准备两份申请，看看 AI 会把哪个项目写在最前面。

### RAG 岗，检索效果怎么测？

纸上实验室在做文档问答。这份简历先讲「问页」的混合检索。打招呼时，林一苇用同一批测试题对比了两种检索方法。

> 您好，我想申请 RAG 应用开发实习生。我用 BM25 和 FAISS 做过讲义检索。在 80 道问题上，前五条结果命中标注段落的题数从 **56 题增到 68 题**。我每周可到岗 4 天，能实习 5 个月，期待和您聊聊。

[岗位 JD](docs/examples/retrieval.md) · [简历 PDF](docs/examples/retrieval.pdf) · [检索评测记录](docs/examples/profile/项目事实档案/问页.md)

### 后端岗，重复提交怎么办？

青屿软件的批量导入接口要处理并发重试。这次排在简历第一位的是异步任务服务「轻舟」，开场白也换成了一次并发测试的结果。

> 您好，我想申请 Python 后端开发实习生。我做过异步任务服务，用 PostgreSQL 联合唯一约束处理重复提交。在本地同时发出 **20 个相同请求，只生成了一条任务记录**。我每周可到岗 4 天，能实习 5 个月，期待交流。

[岗位 JD](docs/examples/backend.md) · [简历 PDF](docs/examples/backend.pdf) · [并发测试记录](docs/examples/profile/项目事实档案/轻舟.md)

## 从 100 份 JD 里挑出想投的岗位

先把方向和时间写进[求职偏好](docs/examples/profile/preferences.md)。上面两份申请共用这组条件。

> 想在北京找 RAG 应用开发或 Python 后端实习。两周内能到岗，每周 4 天，能连续实习 5 个月。

1. **批量找岗位。** 登录 BOSS 直聘、实习僧、猎聘或牛客，用多个关键词搜索北京实习岗，也可以直接导入 BOSS 收藏。只导入岗位无需 API Key。
2. **核对 JD。** 勾选「用 AI 分析 JD」，AI 会区分硬性要求和加分项。遇到「每周至少到岗 5 天」，它会指出时间冲突。看到「用过 FAISS 加分」，它会找出「问页」里对应的检索经历。
3. **按岗位准备材料。** 勾选「搜索后自动准备已导入岗位的材料」，AI 会逐岗选项目、写简历和打招呼语。你可以改正文、检查关键词、对比版本，满意后再确认导出。

### ASu Skills 怎么参与简历定制？

工作台按 [great-resume](third_party/asu-skills/skills/great-resume/SKILL.md) 的方法对照 JD 和项目记录。比如「问页」的简历初稿写了「检索不到结果时接口会报错」，档案里只说为这种情况写过回归测试。审查后，简历保留了测试经历，删掉了对接口行为的推断。可以在[交互演示](docs/demo.md)的「事实核对」里查看修改前后。

[make-resume](third_party/asu-skills/skills/make-resume/SKILL.md) 提供单栏模板和排版检查方法。你可以直接编辑正文，再导出 A4 单页 PDF 和 PNG 图片简历。

<details>
<summary><strong>看工作台实机截图</strong>　对照 JD、编辑简历、检查匹配项</summary>

![左侧选择岗位，中间编辑简历，右侧查看匹配项和待核对的关键词。](docs/media/workbench.png)

按 <kbd>Ctrl</kbd> + <kbd>K</kbd> 搜索已保存的岗位。右侧「匹配」可以定位关键词，「材料」可以改写和复制打招呼语。ATS 评分用于检查遗漏，不代表通过筛选的概率。[查看窄屏操作](docs/demo.md#窄屏上怎么用)

</details>

## BOSS 直聘批量投递

目前只有 BOSS 直聘支持批量自动投递。打开「BOSS 批量投递」，逐项核对**公司、岗位、简历和打招呼语**。勾选并确认后，工作台会检查材料版本和已有投递记录，再按顺序联系招聘者。每批最多 100 个岗位。

| 会话状态 | 发送顺序 |
| --- | --- |
| 可以发附件 | 岗位版 PDF → 确认发出 → 打招呼语 |
| 附件受限或已满 | PNG 图片简历 → 确认发出 → 打招呼语 |
| 发送结果不明 | 标记为「待核实」，暂停该岗位的后续发送 |

如果已经尝试发 PDF，工作台就不会再补发图片。遇到「待核实」，请先去聊天窗口查看实际记录。

![BOSS 批量确认窗口。两家公司各自对应一份简历和一段打招呼语。](docs/media/batch.png)

> [!IMPORTANT]
> 内置服务的两条发送路径已通过本地浏览器模拟测试，仍待真实会话验证。首次投递建议只选一个岗位，并先检查 BOSS 的自动打招呼设置。[查看实测记录与中断恢复方法](docs/automatic-delivery.md)

## 快速开始

**先试试效果。** [下载交互演示](https://github.com/tiankuolu/ai-job-search-cn/raw/refs/heads/main/docs/media/demo.zip)，解压后双击 `demo.html`。已克隆仓库可直接打开 [docs/demo.html](docs/demo.html)。两个岗位和人物资料均为虚构，无需登录或 API Key，演示不会联系招聘者。

**用自己的资料。** 仓库已内置[招聘服务](recruitment_service/NOTICE.md)，无需另装 Java、Gradle 或下载数据库。在 Windows 上准备好 Git、Python 3.11、Node.js 22、npm 和 Edge，用 PowerShell 启动。

如果想让 AI 从基版简历文本整理个人档案，请先看[从已有简历开始](SETUP.md#从已有简历开始)，在创建空白档案前导入。

```powershell
git clone https://github.com/tiankuolu/ai-job-search-cn.git
Set-Location ai-job-search-cn
.\start-integrated.ps1 -InstallDependencies
```

打开 [127.0.0.1:8765](http://127.0.0.1:8765)。以后启动只需运行 `.\start-integrated.ps1`。

- **搜岗位**　点「招聘平台 → 打开登录浏览器」，用自己的账号登录，再回到工作台点「检查登录状态」。
- **做简历**　在「设置 → 模型与连接」配置模型，按[资料格式](docs/profile-format.md)填写个人信息、求职偏好和至少两个项目的事实档案。也可以[手动添加 JD](docs/first-application.md)，跳过平台登录。
- **验证安装**　运行 `.\start-integrated.ps1 -Check`，用虚构资料离线测试两种发送顺序，不会联系招聘者。

[完整安装说明](SETUP.md) · [交给编码智能体安装](docs/agent-install.md) · [第一次生成简历](docs/first-application.md)

## 数据与隐私

个人资料默认保存在仓库同级的 `jobsearch-workspace/求职材料/`。`runs/` 保存任务、模型输入输出和简历版本，`runs/delivery/recruitment/` 保存独立浏览器的登录资料和投递回执。使用远程模型时，任务所需的个人资料、项目内容和 JD 会发给你选择的服务商。分享日志和截图前请[检查隐私信息](SECURITY.md)。

## 开发与实现

| 想了解什么 | 从哪里看 |
| --- | --- |
| 工作台如何编辑简历、对比版本 | [React 前端](frontend/README.md) · [FastAPI 入口](jobsearch_agents/web.py) |
| 如何选取项目经历、生成和审查简历 | [中文工作流](markets/china/workflows/index.md) · [模型与工具调用](jobsearch_agents/runtime/) · [材料生成与导出](jobsearch_agents/delivery/) |
| 如何确认发送顺序、避免重复投递 | [Playwright 招聘服务](recruitment_service/) · [SQLite 状态记录](jobsearch_agents/delivery/storage.py) · [离线浏览器测试](tests/acceptance/test_bundled_recruitment.py) |

<details>
<summary>本地开发与检查命令</summary>

先按[安装说明](SETUP.md)安装依赖。首页测试会读取前端构建产物，请先构建再运行 Python 测试。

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

运行 `.\.venv\Scripts\python.exe -m jobsearch_agents --help` 查看岗位分析、排序、调研和面试练习等命令。[开发约定](AGENTS.md) · [版本记录](CHANGELOG.md) · [反馈问题](https://github.com/tiankuolu/ai-job-search-cn/issues)

</details>

---

项目基于 [ai-job-search](https://github.com/MadsLorentzen/ai-job-search) 开发，保留 [MIT 许可](LICENSE)。简历规范与模板来自 [ASu Skills](third_party/asu-skills/SOURCE.md)，匹配、选材和部分模型接入代码改编自 [Resume Matcher](third_party/resume-matcher/SOURCE.md)，沿用 Apache 2.0 许可。

[内置招聘服务](recruitment_service/NOTICE.md) 参考 [get_jobs](https://github.com/loks666/get_jobs) 及工作台适配版，单独采用 [PolyForm Noncommercial 1.0.0](recruitment_service/LICENSE)，**仅限非商业用途**。
