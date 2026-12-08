# 本地候选人资料

将 `markets/china/profile/` 的空白档案复制到仓库外的 `jobsearch-materials/个人资料/`。个人资料目录包含三个 Markdown 文件和一个项目事实目录。

- `candidate.md` 填姓名、联系方式、所在城市及教育背景。教育表按「时间、学校、学位 / 专业、GPA」排列，GPA 可空。
- `preferences.md` 填岗位、地点、到岗时间等偏好。按需添加「每周可到岗天数」「可持续实习月数」「可到岗时间」。
- `evidence.md` 记录用于核对经历的证据来源。
- `项目事实档案/` 保存 `index.json` 与每个项目的 Markdown 事实档案。生成定制简历时建议准备至少两个项目。

索引示例中的项目编号为大写字母，事实编号以项目编号开头。

```json
{
  "version": 1,
  "verified_on": "2000-01-01",
  "projects": [
    { "id": "DEMO", "file": "项目示例.md" },
    { "id": "LAB", "file": "第二个项目.md" }
  ]
}
```

项目事实文件需要包含诸如 `## DEMO-01：已实现的功能` 的标题，正文记录个人贡献、使用的技术和证据。日期、项目与事实说明都应替换为自己的真实内容。

可在 `preferences.md` 顶部添加 YAML 前置块，设置打招呼语和仍需保留的简历条目，例如：

```yaml
---
greeting: "您好，我想申请贵公司的{title}岗位，期待进一步沟通。"
resume:
  fixed_awards: []
  required_skills: []
  skill_categories: []
---
```
