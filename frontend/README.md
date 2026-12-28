# 工作台布局与交互

用户需要同时回答两个问题。岗位要求什么？简历里的哪段经历能证明自己做过？工作台把简历放在中央，岗位和核对工具分列两侧，这样改写一句话时依然能看到原文。

## 视图如何切换

| 浏览器可用宽度 | 岗位列表 | 简历与详情 |
| --- | --- | --- |
| 1141 px 及以上 | 固定在左侧，超过五个岗位时采用两行摘要 | 可以分别收起两侧面板，留出更多编辑空间 |
| 841–1140 px | 从左侧打开，选定后收起 | 简历与当前详情并排 |
| 840 px 及以下 | 同样使用抽屉 | 「简历」和「岗位与材料」一次显示一个，尚未生成材料时先看岗位 |

按 **Ctrl/⌘ + K** 定位已保存的岗位。**Esc** 关闭浮层或退出放大编辑。打开「更多岗位操作」后，可以用方向键移动焦点。正文运行在沙箱内，快捷键由 [editor.js](../jobsearch_agents/delivery/editor.js) 转给父页面，父页面核对消息来源和申请包标识。

## 修改界面时看哪里

- [DeliveryPage](src/components/DeliveryPage.tsx) 管理岗位、材料版本、筛选和批量确认。选中记录、材料已就绪、收到平台回执分别对应不同状态。
- [WorkbenchControls](src/components/WorkbenchControls.tsx) 负责媒体查询、更多操作、公司标记和空白页插画。
- [ResumeEditor](src/components/ResumeEditor.tsx) 处理正文、分段编辑和草稿保存。[ResumeScore](src/components/ResumeScore.tsx) 处理 ATS 关键词、PDF 可读性与版本变化。
- [样式入口](src/main.tsx) 依次载入基础样式和工作台样式。[delivery.css](src/styles/delivery.css) 统一文字、颜色、焦点、导航与断点。[document.css](src/styles/document.css)、[inspector.css](src/styles/inspector.css)、[dialogs.css](src/styles/dialogs.css) 和 [settings.css](src/styles/settings.css) 分别控制文稿、详情、弹窗及设置。

布局参考了社区维护的 [apple-design](https://skills.sh/emilkowalski/skills/apple-design) 和 [hig-components-layout](https://skills.sh/raintree-technology/hig-doctor/hig-components-layout)。工作台使用系统字体、Lucide 线性图标和本地 SVG。颜色之外还有文字和图标标明状态。减少动态效果时关闭过渡，减少透明度时使用实色背景。

## 本地验证

在仓库根目录运行下面的命令。浏览器用例依赖 Edge、Python Web 依赖和前端构建产物，使用临时 SQLite 与示例文件，拦截对外请求和非读取操作。

```powershell
npm --prefix frontend ci
npm --prefix frontend test
npm --prefix frontend run build
py -3.11 -m pytest tests/acceptance/test_workbench_ui.py -q -rs --basetemp=.artifacts/pytest-ui
py -3.11 tools/check_ui_contract.py --check
```

开发时用 `npm --prefix frontend run dev` 启动 Vite。它把 `/api` 转发到本机 `8765` 端口，操作会作用于当前连接的工作区。录制或分享界面时请使用独立示例资料。
