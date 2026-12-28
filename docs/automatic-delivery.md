# BOSS 直聘批量投递

**克隆仓库后就有[招聘服务](../recruitment_service/)。** 它和工作台在同一台电脑、同一个 Python 进程里运行，用 Playwright 操作单独的浏览器窗口。首次使用无需安装 JDK、Gradle、启动第二个服务或下载数据库。账号、模型和简历由每位用户自己配置。

[离线预演](demo.md) · [安装与个人资料](../SETUP.md) · [浏览器测试](../tests/acceptance/test_bundled_recruitment.py) · [工作台回执测试](../tests/acceptance/test_boss_batch.py)

## 第一次使用

在 Windows 上准备 Git、Python 3.11、Node.js 22、npm 和 Edge。克隆后进入仓库根目录，用 PowerShell 启动。

```powershell
.\start-integrated.ps1 -InstallDependencies
```

1. 打开 [本地工作台](http://127.0.0.1:8765)。确认「招聘平台」旁边显示「内置服务」。如果只是检查环境，给启动命令加上 `-Check` 即可。自检完成后退出，下次用 `.\start-integrated.ps1` 启动。
2. 在「招聘平台」中选 BOSS 直聘，点「打开登录浏览器」，在弹出的窗口本人扫码登录。完成平台要求的验证，保留登录页，回到工作台点「检查登录状态」。**请先检查平台的自动打招呼设置。** 平台自动发送的默认消息可能先于简历发出。
3. 在「搜索岗位」输入关键词，或用「导入 BOSS 收藏」。默认只导入岗位，跳过已有记录，无需模型密钥和个人档案。勾选「用 AI 分析 JD」或「搜索后自动准备已导入岗位的材料」前，请先配置模型和个人资料。这些操作都不会触发批量投递。
4. 用自己的资料核对第一份申请，点「BOSS 批量投递」逐项确认。建议第一次先选一个岗位，发送后在 BOSS 中检查该会话。

内置服务支持 BOSS、实习僧、猎聘和牛客的岗位搜索，当前面向北京实习岗。本文的批量发送仅适用于 BOSS。实习僧另有单岗申请流程，猎聘和牛客请下载材料后在平台申请。使用前请核对平台规则，仅操作本人有权使用的账号。遇到安全验证、登录失效或页面变更，请在浏览器内核对后再继续。

![两个岗位的确认窗口，展示各自的 PDF 和招呼语，招聘服务未配置时仅供预览](media/batch.png)

## 一次批量投递如何执行

1. **选择岗位**。检查招聘状态、原始链接和已有沟通记录。导入收藏本身不会联系招聘者。不同岗位可以并行分析、生成和导出。同一岗位的任务互斥，招聘浏览器按顺序处理请求。
2. **确认材料**。选中每个岗位的最新简历，查看 PDF，核对打招呼语并保存。编辑后要重新导出。确认窗口会核对岗位链接、文案、PDF 和图片摘要，发生变化时需要重新选择。
3. **确认并投递**。每批最多 100 个岗位。服务逐个检查登录状态、PDF 优先能力、材料版本及重复投递记录。登录失效或不支持 PDF 优先时会停止该批次。
4. **核对每一项结果**。任务整体完成只表示队列处理结束。逐岗查看「已投递」「待核实」和未处理的剩余数量。

### 简历先发，招呼语后发

| 条件 | 招聘浏览器操作 | 工作台确认依据 |
| --- | --- | --- |
| 当前会话允许直接发送附件 | 优先发送对应岗位的 PDF，确认后再发招呼语 | 操作编号、PDF 摘要和两项发送结果一致，且未同时发送图片 |
| 附件不可用或已满，尚未尝试发 PDF | 先发送 PNG 图片简历，确认后再发招呼语 | 操作编号匹配，图片与招呼语均已发送，未尝试发送 PDF |
| 已尝试发 PDF 但结果不明，或只确认了其中一项 | 停止该岗位的后续发送，检查聊天记录 | 保持待核实，避免重复发简历 |

上传的 PDF 会保留在 BOSS 附件栏。内置服务不会自动删除或覆盖已有附件。成功上传附件只说明它已进入附件列表，聊天窗口出现发送记录后才会继续。工作台的「已投递」表示页面回执符合条件，不能证明招聘者已读。上述 PDF 优先规则适用于「BOSS 批量投递」入口，单链接流程及其他平台有各自的处理逻辑。

后续招聘者索要附件时，可在「BOSS 附件简历」先选「仅检查」。定时检查并发送已审核附件需要单独勾选，默认关闭。内置浏览器与旧版外部浏览器分别保存该选项，切换模式不会继承另一边的授权。

### 验证范围

- **内置服务**用真实浏览器操作隔离的模拟页面。自检覆盖岗位读取、收藏、PDF 和图片的发送顺序、材料摘要、会话错位、回执丢失和重复提交。它不访问真实账号，无法证明平台当前的页面结构或某个账号的权限与测试一致。两条发送路径均待真实会话验证。
- **旧版外部服务**在已授权的本机联调中，有三个岗位最终核实了图片与招呼语。一项自动完成，两项中断后恢复核对。三个会话当时都无法直接发送附件。实机验证过向附件栏上传 PDF，直接发给招聘者只完成了本地 HTTP 回执测试。
- **公开演示**。使用虚构资料和隔离工作区，停在批量确认窗口。视频中的发送分支为规则说明。

## 运行方式与本地数据

| 需要做的事 | 已安装依赖后的命令 |
| --- | --- |
| 启动内置招聘服务和工作台 | `.\start-integrated.ps1` |
| 离线检查浏览器和发送流程 | `.\start-integrated.ps1 -Check -SkipWebBuild` |
| 使用已安装的 Chrome | `.\start-integrated.ps1 -BrowserChannel chrome` |
| 单独启动工作台 | `.\start-web.ps1`，未配置外部服务时仅支持手动模式 |

默认只监听 `127.0.0.1:8765`。招聘浏览器只在点击登录入口后打开，使用 `runs/delivery/recruitment/browser-profile/`。关闭工作台后再次启动，需要重新打开登录浏览器，并检查平台是否保留了登录状态。不要将这个目录、Cookie、个人档案或 `runs/` 打包分享。

## 接入独立招聘服务

**仅供已有 Java 适配版的用户选择。** 普通上游 `get_jobs` 发行版未必提供工作台所需的接口。`-UseExternal` 切换至外部模式，旧参数 `-Build`、`-ExternalRoot` 和 `-BridgeOnly` 也会选择该模式。默认内置模式不依赖这些文件。

- 在 [start-integrated.ps1](../start-integrated.ps1) 中，服务源码路径相对本仓库根目录为 `../../get_jobs`。脚本需要服务发行版的 `db/getjobs.db`，默认构建产物为 `build/libs/get_jobs-2.0.1.jar`。
- 除[工作台依赖](../SETUP.md)外，准备 JDK 21、Gradle 和适配服务支持的 Edge 或 Chrome。下列路径按实际安装位置填写。
- `tools/setup_delivery.py` 写入本地 `runs/delivery/settings.json`。该文件包含服务凭据，请勿分享。集成启动前请先结束占用 8765 端口的独立工作台。

```powershell
py -3.11 tools/setup_delivery.py --java-home '<JDK 21 根目录>' --gradle '<gradle.bat 路径>' --browser-channel msedge --pdftoppm '<pdftoppm.exe 路径>'
.\start-integrated.ps1 -UseExternal -ExternalRoot '<适配版源码根目录>' -Build
```

本地工作台默认监听 `127.0.0.1:8765`，招聘服务默认监听 `127.0.0.1:9527`。由本人在平台登录浏览器完成扫码或验证，再检查登录状态。配置文件存在仅表示已配置，不能代替服务连通性和登录检查。

### 批量接口约定

工作台通过 `POST /api/delivery/boss-batch` 接受所选材料的 `package_ids` 与逐项确认的 `boss_batch`。后者以材料 ID 为键，保存 `pdf`、`image`、`greeting` 和 `url`。请求通过后返回后台任务，实际发送由招聘服务执行。

内置模式在进程内调用[招聘服务](../recruitment_service/service.py)，不开放额外端口。外部模式的[本地 HTTP 客户端](../jobsearch_agents/delivery/bridge.py) 使用 `X-Jobsearch-Token`。下表为外部服务的相关接口，统一以 `/api/jobsearch/` 开头。

| 接口 | 用途 |
| --- | --- |
| `GET status` | 批量发送前读取 `logged_in` 和 `pdf_first`，两者均需为真。 |
| `GET favorites?pageNumber=1` | 读取当前登录账户的收藏页。 |
| `POST deliver` | 提交 `operationId`、`url`、`company`、`jobTitle`、`pdfPath`、`pdfSha256`、`imagePath` 和 `greeting`。服务需要能够读取本机文件。 |
| `GET receipts/{operation_id}` | 发送请求未得到正常响应时，用原操作编号查询回执。 |

回执使用 `operation_id`、`pdf_attempted`、`pdf_sent`、`image_sent`、`greeting_sent` 等字段。PDF 路径还需要 `resume_sha256` 匹配。具体实现见[任务与恢复逻辑](../jobsearch_agents/delivery/service.py)和[回执判定](../jobsearch_agents/delivery/platforms.py)。

## 记录与中断恢复

- 工作台向服务提交前先记录「待核实」。只有回执满足完整条件才会标成「已投递」，并更新材料目录的 `岗位记录/evaluated/delivery-status.csv`。
- 请求超时后先查相同操作编号的回执。如果回执不完整，核对平台会话、实际附件和招呼语。已经发出简历时，避免整批重发。
- 只有明确确认所有发送动作均未尝试、操作编号匹配且服务报告 `before_send` 时，工作台才会将该项恢复为可再次提交的状态。
- `runs/delivery/state.sqlite` 保存岗位、任务和申请状态。`runs/delivery/packages/` 保存材料。内置服务按操作编号把结果写入 `runs/delivery/recruitment/receipts/`。本地浏览器资料可能含敏感会话信息，排查时请仅分享脱敏信息。

内置招聘服务的来源和分发条件见 [NOTICE](../recruitment_service/NOTICE.md) 与 [PolyForm Noncommercial 1.0.0 许可](../recruitment_service/LICENSE)，仅限非商业用途。外部适配版 `get_jobs` 仍独立分发。
