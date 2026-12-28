# 交给智能体安装

将下面整段提示词复制给你使用的编码智能体。它覆盖环境检查、依赖安装、资料配置、启动和真实验证。

```text
请帮我安装、配置并运行 https://github.com/tiankuolu/ai-job-search-cn 。
我授权你在本机创建项目工作目录、安装所需依赖并启动本地服务。

1. 读取 README.md、AGENTS.md、SETUP.md、docs/profile-format.md、
   docs/automatic-delivery.md 及启动脚本。检查已有目录、软件与配置，
   保留已有个人资料和手动修改。
2. 检查 Git、Windows PowerShell、Python 3.11、Node.js 22、npm、
   Edge 或 Chrome。安装缺少的软件并检查版本。在仓库根目录运行
   .\start-integrated.ps1 -InstallDependencies -Check
   安装到 .venv、构建前端并执行隔离浏览器自检。使用 Chrome 时给自检和启动
   命令都加 -BrowserChannel chrome。未安装 Poppler 时由 PyMuPDF 生成图片。
3. 在代码目录外创建个人工作区，用 JOBSEARCH_WORKSPACE_ROOT 和
   JOBSEARCH_MATERIALS_ROOT 指定实际位置。用 tools/init_workspace.py 补齐缺少的资料与规则，
   依据我提供的简历、偏好和项目证据填写资料。姓名、联系方式、教育、到岗安排
   与贡献归属需要有我的真实资料支持。已有文件保持当前内容。
4. 配置项目事实档案/index.json 和引用的 Markdown，使用稳定事实编号，
   记录真实来源、本人动作、验证条件与结果。缺少的个人信息、项目证据和偏好
   集中向我询问，保持未确认内容为空，并按 ResumePlan 与 ResumePreferences
   的当前字段核对简历生成所需资料。
5. 复用我已经配置的 OpenAI 兼容模型服务；缺少时集中询问接口地址、模型名称
   与密钥的安全输入方式。配置 JOBSEARCH_LLM_BASE_URL、JOBSEARCH_LLM_MODEL、
   JOBSEARCH_LLM_API_KEY，检查工具调用和 JSON 输出。密钥只保存在本地受保护
   的配置中，聊天回复与日志不得输出密钥值。
6. 运行 .\start-integrated.ps1 -SkipWebBuild 启动工作台和内置招聘服务。
   核实「招聘平台」显示「内置服务」。内置服务仅限非商业用途，无需另外安装
   Java 服务或复制数据库。只有我明确选择原有 Java 适配版时才使用 -UseExternal。
7. 实际检查页面、接口、模型响应和公开示例
   JD 导入。运行技能检查、隐私检查、相关测试和前端构建，修复安装与启动错误。
   招聘平台需要登录时，由我完成登录，再读取实际登录状态。
8. 提供本地打开地址、实际安装版本、个人资料目录、已验证功能与待补充配置。
   个人资料、密钥、Cookie、数据库和运行记录保留在本地。
   公开发布、发送招聘消息与提交申请需要我另外明确授权。
```

## 安装时需要你提供

- 模型接口地址、模型名称和安全输入的 API Key。
- 真实简历、求职偏好、项目贡献与验证依据。
- 已有工作区和资料目录的位置，以及需要保留的现有文件。
- 需要搜索或投递时，使用自己的招聘账号在独立浏览器内完成登录与平台验证。无需给智能体提供账号密码或 Cookie。

详见 [手动安装与运行](../SETUP.md)、[个人资料格式](profile-format.md) 和 [招聘服务配置](automatic-delivery.md)。
