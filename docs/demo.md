# 一份档案，两个岗位

**[下载离线演示 ZIP](https://github.com/tiankuolu/ai-job-search-cn/raw/refs/heads/main/docs/media/demo.zip)**　·　[看 40 秒高清演示](https://raw.githubusercontent.com/tiankuolu/ai-job-search-cn/main/docs/media/showcase.mp4)　·　[返回首页](../README.md)

解压后双击 `demo.html`。已经下载仓库的读者也可以直接打开 [docs/demo.html](demo.html)。所有页面和示例数据都在同一个文件里，断网也能操作。页面不会调用模型、读取本机简历或访问招聘平台。

[![离线交互版的四个步骤](media/showcase.gif)](demo.html)

## 试着改一条打招呼语

1. 在「简历重点」切换两个岗位。检索岗先展示问页的离线评测，后端岗先展示轻舟的并发测试。
2. 打开「事实核对」，比较初稿、档案依据和改后的表述。留意“有这个测试”和“接口一定会报错”的区别。
3. 在「打招呼语」改写开头，再切换岗位。两份草稿独立保留，可以复制或恢复原文。刷新页面后重置。
4. 在「投递预演」切换三种情形，看看什么时候可以改发图片，什么时候需要停下来核对聊天记录。

这个交互版使用经过精简的固定样例。投递流程只展示判断规则，不会上传或发送文件。

## 查看真实工作台

[高清 MP4](media/showcase.mp4) 由工作台实机画面、实际导出的 PDF 和过程说明剪辑而成。视频为 1920 × 1080、30 帧/秒，无声。各片段的展示时长不代表模型耗时。

| 时间 | 画面 |
| --- | --- |
| 00:00–00:05 | 选择岗位，查看工作台的 JD 和简历。 |
| 00:05–00:12 | 放大两份 PDF 的首个项目，对比侧重点。 |
| 00:12–00:18 | 回看审查记录，修正一处缺少事实依据的描述。 |
| 00:18–00:28 | 检查 ATS 关键词、PDF 可读性和打招呼语。 |
| 00:28–00:40 | 勾选两个岗位，说明 PDF、图片和回执不明三种情况。 |

![工作台实机截图，左侧为岗位列表，中间为简历，右侧为 ATS 匹配结果](media/workbench.png)

### 窄屏上怎么用

点左上角打开岗位列表。选好岗位后，在「简历」和「岗位与材料」之间切换。右图中的「复制」会复制当前草稿，手动投递时可以直接使用。

<p align="center">
  <img width="31%" src="media/compact-jobs.png" alt="窄屏岗位抽屉和搜索框">
  <img width="31%" src="media/compact-score.png" alt="窄屏下的 ATS 分项检查">
  <img width="31%" src="media/compact-message.png" alt="编辑和复制打招呼语">
</p>

### 提交前能看到什么

![BOSS 批量投递确认窗口，两个示例岗位各有对应的 PDF 和打招呼语，当前只可预览](media/batch.png)

录制在独立示例工作区完成。工作台连接了真实模型生成材料，录制预览时未接入招聘服务。示例岗位使用占位标识以展示批量确认窗口，没有联系招聘者。实际投递条件见[接入说明](automatic-delivery.md)。

## 对照输入和输出

| 共用档案 | 岗位原文 | 工作台导出 |
| --- | --- | --- |
| [问页 · 文档问答助手](examples/profile/项目事实档案/问页.md) | [纸上实验室 · RAG 应用开发](examples/retrieval.md) | [检索岗 PDF](examples/retrieval.pdf) |
| [轻舟 · 异步任务服务](examples/profile/项目事实档案/轻舟.md) | [青屿软件 · Python 后端开发](examples/backend.md) | [后端岗 PDF](examples/backend.pdf) |

两个岗位都读取了[同一份个人信息](examples/profile/candidate.md)、[求职偏好](examples/profile/preferences.md)和[全部项目事实](examples/profile/项目事实档案/index.json)。人物、机构、项目和数据均为虚构。两份简历均由工作台生成、审查并导出。制作示例期间还对检索岗发起了定向修改，移除了缺乏档案依据的链接。

如需用自己的模型复现，可按[独立示例工作区说明](../SETUP.md#用示例资料生成简历)运行。输出措辞和项目排序可能随模型变化，请勿将示例经历用于真实申请。

维护离线页面时，修改 `docs/demo.html` 后可在仓库根目录运行 `py -3.11 -m zipfile -c docs/media/demo.zip docs/demo.html` 更新下载包。仓库测试会核对压缩包中的文件内容。

[查看早期版本的岗位导入录屏与素材来源](demo-legacy.md)
