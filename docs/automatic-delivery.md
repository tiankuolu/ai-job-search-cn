# BOSS 直聘批量投递

**本仓库可以独立生成、编辑和导出材料。** 真实搜索、导入 BOSS 收藏和批量发送依赖额外的本地招聘浏览器服务。仓库包含 React 确认界面、Python 任务队列、HTTP 客户端和回执检查，未附带适配版 `get_jobs`、平台登录状态或发行版数据库。

[离线预演](demo.md) · [独立工作台安装](../SETUP.md) · [查看回执测试](../tests/acceptance/test_boss_batch.py)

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

上传的 PDF 会保留在 BOSS 附件栏。成功上传附件只说明它已进入附件列表，收件人是否收到需要单独确认。上述 PDF 优先规则适用于「BOSS 批量投递」入口，单链接流程及其他平台有各自的处理逻辑。

### 验证范围

- **图片与招呼语**。此前在已授权的本机联调中，三个岗位最终都核实了图片与招呼语。一项自动完成，两项中断后需恢复核对。三个会话当时都无法直接发送附件。
- **直接发 PDF**。实机验证过向附件栏上传 PDF。向招聘者直接发送 PDF 的路径通过了本地 HTTP 回执测试，尚缺一条真实会话的完整成功回执。
- **公开演示**。使用虚构资料和隔离工作区，停在批量确认窗口。视频中的发送分支为规则说明。

## 接入独立招聘服务

现有启动脚本面向适配过的 `get_jobs`。请先核对接口版本，普通上游发行版未必提供这些接口。使用招聘账号前，确认平台规则、本人授权和自动打招呼设置，避免平台先发默认消息。

- 在 [start-integrated.ps1](../start-integrated.ps1) 中，服务源码路径相对本仓库根目录为 `../../get_jobs`。脚本需要服务发行版的 `db/getjobs.db`，默认构建产物为 `build/libs/get_jobs-2.0.1.jar`。
- 除[工作台依赖](../SETUP.md)外，准备 JDK 21、Gradle 和适配服务支持的 Edge 或 Chrome。下列路径按实际安装位置填写。
- `tools/setup_delivery.py` 写入本地 `runs/delivery/settings.json`。该文件包含服务凭据，请勿分享。集成启动前请先结束占用 8765 端口的独立工作台。

```powershell
py -3.11 tools/setup_delivery.py --java-home '<JDK 21 根目录>' --gradle '<gradle.bat 路径>' --browser-channel msedge --pdftoppm '<pdftoppm.exe 路径>'
.\start-integrated.ps1 -Build
```

本地工作台默认监听 `127.0.0.1:8765`，招聘服务默认监听 `127.0.0.1:9527`。由本人在平台登录浏览器完成扫码或验证，再检查登录状态。配置文件存在仅表示已配置，不能代替服务连通性和登录检查。

### 批量接口约定

工作台通过 `POST /api/delivery/boss-batch` 接受所选材料的 `package_ids` 与逐项确认的 `boss_batch`。后者以材料 ID 为键，保存 `pdf`、`image`、`greeting` 和 `url`。请求通过后返回后台任务，实际发送由招聘服务执行。

[本地 HTTP 客户端](../jobsearch_agents/delivery/bridge.py) 使用 `X-Jobsearch-Token`。下表为招聘服务的相关接口，统一以 `/api/jobsearch/` 开头。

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
- `runs/delivery/state.sqlite` 保存岗位、任务和申请状态。`runs/delivery/packages/` 保存材料。招聘服务可能保存聊天截图和回执，排查时请仅分享脱敏信息。

适配版 `get_jobs` 为独立服务，其代码适用原项目的 PolyForm Noncommercial 许可，不在本仓库的 MIT 许可范围内。
