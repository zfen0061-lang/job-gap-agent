# Job Gap Agent 企业资源库 V2 收尾验收

2026 年 11 月 29 日在正式仓库 `main` 上验收。上一轮的三个剩余项目均通过本轮验收。

## 企业目录和搜索

首页和「从档案找岗位」都可进入 `/companies`。目录只使用现有 JSON 资源库的公开字段，按同一资源库的企业归属分组。企业卡片显示行业、企业类型、核验状态、最高来源等级、实习与校招信息。已核验的入口分别显示地区、等级和可点击的官方链接。待验证企业仍可查询，卡片没有已认证标记及未经核验的招聘链接。

Chromium 通过实际 Flask 服务浏览了 9 页共 201 家互不重复的企业。验证了中文部分名称、含标点的英文部分名称、行业与企业类型、国内或国际分组、来源等级、核验状态的组合筛选。只筛选待验证时共有 100 家；继续加 A 级条件时无结果。从小鹏企业卡片点击外部链接打开对应企业官网。桌面及 390 像素宽的移动视口均检查通过，未观察到 JavaScript 错误。

目录的数据文件保持既有 SHA-256 `776580f57957c79f61e14037240f29971430e548cd92f7d252303856cc64d1c3`。仍为 201 家候选、101 家启用、100 家待验证，S/A/B 分别为 1/98/2 家、118 个已核验招聘主机名。 [企业资源库](../data/company_registry.json)

## 真实官网 JD

MiniMax 和小鹏委托同一种飞书招聘模板。公开页面初始 HTML 能读取企业模板配置，职位正文由页面 JavaScript 渲染。招聘系统内部的数据请求使用签名。统一读取器在已核验的公开详情范围内补充匿名 Chromium 渲染，从页面可见的职位标题和正文取值。海柔的正文在官网 HTML 中，本轮补充了已核验的详情路径及英文职位描述、要求标题。

| 企业 | 实测职位 | 来源 | 本轮结果 |
| --- | --- | --- | --- |
| MiniMax | 大模型产品实习生-B端业务 | B | Flask 返回 HTTP 200，已核验，正文 576 字符，原始链接一致。 [职位详情](https://vrfi1sk8a0.jobs.feishu.cn/379481/position/7593287126134491434/detail) |
| 小鹏汽车 | 具身智能 AI 软件开发实习生 | B | Flask 返回 HTTP 200，已核验，正文 1,229 字符，原始链接一致。 [职位详情](https://xiaopeng.jobs.feishu.cn/campus/position/7699030218883172651/detail) |
| 海柔创新 | Robotics Engineering Manager | A | Flask 返回 HTTP 200，已核验，正文 2,423 字符，原始链接一致。 [职位详情](https://www.hairobotics.com/join-us/recruitment/robotics-engineering-manager) |

三个职位均走真实网络和应用读取入口，现场请求没有使用招聘账号或付费模型。飞书读取器按公开租户和职位路径限制导航，使用独立浏览器会话以及只读网络方法。遇到 HTTP 401、403、429 时直接结束该次读取；浏览器加载超时或没有可核对的正文时，保留原链接和可见失败原因。自动推荐里的未核验职位仍归待验证。 [MiniMax 官方招聘授权入口](https://www.minimax.cn/careers) · [小鹏官方招聘授权入口](https://www.xiaopeng.com/join.html) · [海柔官方招聘入口](https://www.hairobotics.com/join-us)

动态页面读取需要可选 Playwright 和 Chromium。本机开发环境里已安装 Playwright 并使用可用 Chrome 复验。部署到新环境可按 README 安装可选依赖及浏览器。静态 HTML 来源仍可直接使用原有环境。站点模板变化、登录或验证码限制仍可能使实时读取暂不可用。 [安装和运行说明](../README.md) · [Playwright 浏览器说明](https://playwright.dev/python/docs/browsers)

## 验收与改动范围

- 完整 unittest 228/228，0 失败，0 跳过，用时 111.734 秒。保留原有 220 项并新增 8 项。离线 Evals 3/3，成功入库 3 条，格式纠错 1 次。事实保护 3/3，`pip check` 通过。
- Chromium 的企业目录、组合筛选、外部招聘链接与移动视口通过。既有首次引导、岗位匹配、简历导出、投递记录、反馈和重启隔离流程复验通过。
- 旧体检页使用的 `/api/job` 已单独实测读取 MiniMax 的真实 JD，返回 HTTP 200 并保留来源签名。
- 新增 `web/companies.html`、`web/companies.js`、`web/companies.css`、`recruitment_browser.py`、`requirements-browser.txt`、`tests/test_company_directory.py` 和 `tests/test_recruitment_reading.py`。
- 修改 `company_registry.py`、`app/career_routes.py`、`web/career.html` 和 `web/index.html` 提供目录、数据投影和入口。修改 `public_recruiting.py`、`jd_sources.py`、`job_discovery.py`、`app/career/discovery.py`、`app/career/matching.py`、`web_app.py`、`web/app.js` 和 `web/career.js` 统一读取、保留失败链接并显示原因。更新中英文安装说明和验收记录。
- 正式分支仍为 `main`，HEAD 为 `7ddc30d`。本地体验副本及启动脚本未改动，暂存区为空，提交和推送待审核。
