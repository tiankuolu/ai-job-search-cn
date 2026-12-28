# 个人资料与项目档案

工作台把姓名、教育和求职偏好放在通用资料里，把可以写进简历的项目成果放在编号档案里。先运行 `py -3.11 tools/init_workspace.py` 创建空白文件，或按[从已有简历开始](../SETUP.md#从已有简历开始)导入文本。

默认资料目录为仓库同级的 `jobsearch-workspace/求职材料/个人资料/`，通用规则保存在工作区根目录的 `AGENTS.md`。可参照[空白模板](../markets/china/profile/)和[完整示例](examples/profile/)填写自己的资料。「问页」与「轻舟」均为虚构项目，初始化不会将它们写进你的档案。

## 先填三份通用资料

| 文件 | 需要填写的内容 |
| --- | --- |
| [candidate.md](examples/profile/candidate.md) | 真实姓名和至少一条教育经历。保留「教育背景」与表格列顺序，依次为时间、学校、学位 / 专业、GPA。手机、邮箱、GitHub 和 GPA 可留空，申请前请确认有可用的联系方式。 |
| [preferences.md](examples/profile/preferences.md) | 目标岗位、城市、工作方式等求职条件。实习安排可写在「每周可到岗天数」「可持续实习月数」「可到岗时间」字段中。 |
| [evidence.md](examples/profile/evidence.md) | 成果、来源、贡献归属和不可声称的内容，供分析与其他求职工作流参考。制作简历时，项目细节以索引引用的事实档案为准。 |

## 为每个项目保留证据

把 [index.json](examples/profile/项目事实档案/index.json) 中的 `verified_on` 换成实际核查日期。`version` 固定为 1。每个项目使用唯一的大写英文字母编号和同目录下的 Markdown 文件名。

```json
{
  "version": 1,
  "verified_on": "2026-12-28",
  "projects": [
    { "id": "PAGE", "file": "问页.md" },
    { "id": "QUEUE", "file": "轻舟.md" }
  ]
}
```

当前生成模板需要 2 到 3 个项目，每个项目会展开 2 到 4 条要点，整份简历需要至少两条有依据的技能。项目不足时，请先补充真实材料。下面截取了[问页档案](examples/profile/项目事实档案/问页.md)的写法。

```markdown
# 问页｜文档问答助手

课程项目。本人负责检索与离线评测，未上线。

## 简历技术栈

Python、BM25、FAISS、RAG、FastAPI、pytest、SQLite

## PAGE-03：检索评测

在同一批 80 道题上对比两种方案。前五条结果包含任一标注段落算命中。
BM25 命中 56 题，融合检索命中 68 题。该结果只衡量这批题的检索命中。
```

- 把 `## 简历技术栈` 写在第一条编号事实之前。技术名称放在同一行，用中文顿号隔开。程序从本项目档案选择 3 到 6 个不同的名称。
- 标题采用 `## 项目编号-序号：主题`，例如 `## PAGE-03：检索评测`。保留编号，更新正文时不要将原编号分配给另一项成果。
- 写清本人负责的部分、采用的方法、测试条件和结果。可注明实验记录、源码或文档位置。希望简历附上项目链接时，在对应档案中写出真实完整的网址。
- 只有本地样本数据时，记录样本规模和指标定义。上面的命中数不能说明生成回答的正确率。

## 可选的写作偏好

在 `preferences.md` 顶部加入 YAML 配置。只保留本人已确认的条目。以下字段均可省略。

```yaml
---
resume:
  fixed_awards:
    - 校级软件设计赛二等奖
    - 大学英语六级
  required_skills: [Python]
  skill_categories: [编程语言, 工程实践]
  jd_required_experiences:
    - keyword: RAG
      aliases: [检索增强生成]
---
```

`fixed_awards` 按原文和顺序显示荣誉、竞赛或语言条目，留空时省略这一栏。`required_skills` 和 `skill_categories` 指定必须体现的技能和分类。`jd_required_experiences` 限制特定经历出现的条件，本例要求 JD 明确提到 RAG。

默认由模型根据岗位和已核对的经历起草打招呼语。需要固定文案时，在同一段 YAML 的顶层增加 `greeting`，用 `{title}` 引用岗位名称。

```yaml
greeting: "您好，我想了解贵公司的{title}岗位，期待进一步交流。"
```

工作台允许逐岗修改和保存招呼语。提交前请确认附件、称呼、数字与到岗安排。
