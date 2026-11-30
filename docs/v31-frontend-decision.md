# V3.1 前端架构选择

V3.1 保留 Flask 与原生 HTML、CSS、JavaScript。现有页面与测试已经覆盖本地档案、岗位核对、简历审核、预览及下载。新版工作台只增加同源只读接口，能沿用现有路由、隐私请求头、启动脚本和安装步骤。职业搜索新增策略过滤与来源状态，企业目录增加来源核验提示，并在 URL 保留筛选条件。

| 维度 | 保留现有前端 | Flask + React/Vite + TypeScript + Tailwind CSS + shadcn/ui |
| --- | --- | --- |
| 与现有功能的兼容性 | 继续使用现有路由、原生表单和导出组件 | 需要适配路由、上传、审核状态、可访问焦点和下载处理 |
| 开发与维护 | 当前新增工作台、策略筛选和目录组织，影响面小 | 需建立严格的 API 类型、构建发布流程和组件组织。交互复杂时可减少手动 DOM 状态 |
| 桌面与移动端 | 用原生 Grid、Flex、媒体查询和语义控件即可完成 | 响应式能力同样依赖 CSS 和交互设计，组件能统一视觉状态 |
| 组件与可访问性 | 链接、按钮、折叠和筛选控件直接具有键盘行为 | 对话框、组合选择、侧栏和大型表格可从成熟组件获得起点，仍需验证新组合 |
| 性能 | 本地静态文件直出，新增页面无需前端打包 | 可拆分和缓存产物，浏览器仍需加载组件运行时。实际差异需要从生产构建实测 |
| 部署 | 沿用 Python 和现有 Windows 脚本 | 确定前端静态产物与 Flask 的构建、部署、缓存和故障回退方式 |
| 多人及商业化 | 后端仍需要账户隔离、数据权限和部署方案 | React 能帮助复杂协作界面，账户隔离、账单和数据权限仍由后端解决 |

当产品需要在多个路由间同步复杂、可撤销的编辑状态，或需要独立前端发布时，可以先把工作台或岗位结果作为单独模块做小范围迁移。迁移时并行验证上传、证据展开、策略筛选、简历出口和键盘路径，之后再决定是否扩至其他页面。

审查使用 Vercel Web Design Guidelines 1.1.0 所列固定版本的规则，涉及标题层级、原生导航与按钮、异步状态播报、键盘焦点、移动点击区域、筛选 URL、长文案和分页。直接阅读上游文件，无需在本机运行 NPM 安装指令。React 相关 Skill 未采用。shadcn/ui 用于评估布局和组件类别，没有引入组件库或复制模板。未配置 21st.dev 或 MCP。

[Vercel Skill 说明](https://github.com/vercel-labs/agent-skills/tree/main/skills/web-design-guidelines) · [固定版本的界面指南](https://github.com/vercel-labs/web-interface-guidelines/blob/434b7f91364665f2f733b310ec54809bf8f37937/command.md) · [Flask 静态资源](https://flask.palletsprojects.com/en/stable/tutorial/static/) · [Vite 构建](https://vite.dev/guide/build.html) · [shadcn/ui 与 Vite](https://ui.shadcn.com/docs/installation/vite)
