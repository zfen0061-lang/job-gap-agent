# Job Gap Agent V3.3.2 最终验收

## 结论

| 项目 | 判定 |
| --- | --- |
| 技术回归 | 通过 293 项 unittest、离线 Evals、事实保护、Chromium、SQLite 和导出测试。Windows 干净安装通过 |
| 真实招聘完整验收 | 未通过。官方来源已做八类回归，公开索引缺可用密钥，未取得供应商实际响应 |
| 真实用户体验 | 可在已知限制内进行本地小范围体验 |
| 合并 main 与发布 | 暂缓。未创建提交或推送。本轮结果不足以确认广覆盖召回 |

## 修复和效果

- CircleCI 首页的 211 个链接里，3 个疑似职位链接实际指向同一个列表页。列表实测返回 200，公开正文含 15 个职位 ID 路径。单岗页在普通 HTML 中已有 What You'll Do / What You'll Bring，原代码未识别这些标题。现在统一解析相对路径、保留正确的列表尾斜杠、规范 gh_jid 并读取对应正文。现场最终直链读取 5999 字符。用此前 HTTP 200 的原始页面对当前解析器复验，识别预算内 5 个软件岗位链接和 5999 字符正文。列表在线重读结果及 TLS 状态见逐条日志。 [CircleCI 职位列表](https://circleci.com/careers/jobs/)
- 增加官方已登记范围内的 GET 搜索参数与纯 JSON 结构识别。自动搜索和重新核验使用静态 HTTP 读取，403 与 429 保留，原单岗入口保留既有受约束的浏览器兼容流程。
- 修复 Cloudflare 的 Greenhouse 旧域名 301。仅在登记的同一企业、同一职位允许一次跳转，另保留一次临时连接重试。实际抓取跳转后为 HTTP 200，并保留原始链接。 [Cloudflare 官方岗位](https://job-boards.greenhouse.io/cloudflare/jobs/7629805?gh_jid=7629805)
- 识别 Freshworks 原文的 6–8 年软件工程与编码经验范围。已知年限低于最低值的岗位进入硬冲突，早期职业阶段且年限未知的岗位保留原文、标为待核对。 [Freshworks 官方岗位](https://jobs.smartrecruiters.com/Freshworks/744000162362973-lead-software-engineer-site-reliability)
- 去重使用官方职位身份，同正文不同 ID 的职位各自保留，跨方向先选择有资格和证据的版本。详情请求限额用尽后仍保留候选链接和原因。零推荐与有推荐页面均可查看搜索范围及分流。
- 通过 BRAVE_SEARCH_API_KEY 接入可信索引。请求只含预设岗位词和公开来源，返回标题与链接。原始 JD 和招聘状态仍由官方来源确认。集成合同测试通过。 [Brave Search 配置](https://api-dashboard.search.brave.com/app/documentation/web-search/get-started)
- 三轮的合并前候选为 8 / 19 / 22，可见且核验的 JD 为 7 / 9 / 15，正式推荐为 2 / 2 / 4。本轮 1 类画像有正式推荐。详细分支、状态和时间见八类报告。

[八类画像报告](v332-live-recruiting.md) · [完整测试报告](v332-testing.md) · [Git 发布审查](v332-git-release.md)
