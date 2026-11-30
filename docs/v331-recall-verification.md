# V3.3.1 真实招聘召回验收

本轮复用 V3.3 的八份合成档案、原主方向、473 家目录和正式推荐标准。网络请求均指向真实公开招聘来源。保留可比的原方向阶段，主方向无正式推荐时，按已确认的档案证据最多补查一个相关方向。采样时间为 2026-11-30T15:43:00.889930+08:00。网页和 API 随时可能变化，因此比较观察到的结果，不把变化全归因于代码。
已完成的真实抽检来自本轮开发中的一次实跑。最终代码增加的校招优先排序与缓存细节通过回归测试。最后一次网络重跑被操作系统拒绝，因而没有取得可比较的新招聘数据。中断记录与有效批次分别归档。

## 前后对照

- 合并前候选由 8 变为 19 条。已展示且核验的 JD 由 7 变为 9 条。正式推荐由 2 变为 2 条，7 类画像本轮没有正式推荐。
- 本轮 Trace 覆盖 56 个入口主机和 57 家去重企业。相同托管平台的不同雇主按租户区分。主方向最多 2 个供给 API 和 6 个网站入口，补查最多 1 个 API、3 个网站入口，原有国内公开入口单列。
- 新 Trace 记录真实入口、解析行、链接数量、详情读取、目标题、耗时、明确冲突和资料缺失。需要补查的候选可追溯到公开 JD 或个人事实。

| 画像 | 本轮方向 | 查询企业 | 合并前 V3.3 → V3.3.1 | 合并后 V3.3 → V3.3.1 | 本轮已核验 JD | 可见已核验 JD |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 专科计算机 | tech_support / test | 11 | 0 → 1 | 0 → 1 | 1 | 1 |
| 二本市场营销 | brand / retail | 13 | 2 → 6 | 2 → 6 | 6 | 3 |
| 211 金融硕士 | risk / data | 12 | 0 → 0 | 0 → 0 | 0 | 0 |
| 985 计算机 | agent | 10 | 6 → 7 | 6 → 7 | 7 | 5 |
| 双非新闻传播 | content / brand | 12 | 0 → 3 | 0 → 3 | 3 | 0 |
| 海外数字媒体本科 | visual / ux | 12 | 0 → 2 | 0 → 2 | 0 | 0 |
| 历史跨专业 | research_support / content | 11 | 0 → 0 | 0 → 0 | 0 | 0 |
| 海外统计学硕士 | data / risk | 13 | 0 → 0 | 0 → 0 | 0 | 0 |

旧合并后是候选阶段输出，新合并后按候选 URL 统计去重后的分析对象。旧版没有逐条未展示 JD 的统计，所以正文的前后对照仅比较两版可见且核验的 JD。

| 画像 | 正式推荐前 → 后 | 冲刺 | 拓展 | 明确冲突 | 待核验 | 方向参考 | 已失效 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 专科计算机 | 0 → 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| 二本市场营销 | 0 → 0 | 0 | 0 | 2 | 0 | 1 | 0 |
| 211 金融硕士 | 0 → 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 985 计算机 | 2 → 2 | 2 | 0 | 1 | 0 | 2 | 0 |
| 双非新闻传播 | 0 → 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 海外数字媒体本科 | 0 → 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| 历史跨专业 | 0 → 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 海外统计学硕士 | 0 → 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## 失败和过滤

- listing / no_matching_links · 59 个事件。
- listing_parse / no_detail_links · 57 个事件。
- public_search / not_configured · 15 个事件。
- official_api / no_relevant_titles · 15 个事件。
- official_api / no_verified_rows · 12 个事件。
- listing_transport / transport_error / SSLEOFError · 10 个事件。
- listing_parse / page_unavailable · 9 个事件。
- listing / page_unavailable · 9 个事件。
- jd_read / no_verified_rows · 7 个事件。
- ranking / no_recommendations · 7 个事件。
- official_site / network_or_size_limit · 6 个事件。
- api_transport / transport_error / SSLEOFError · 6 个事件。
- api_parse / no_relevant_titles · 6 个事件。
- listing_transport / redirect · 6 个事件。
- listing_parse / no_relevant_titles · 5 个事件。
- listing_transport / transport_error / TimeoutError · 4 个事件。
- jd_read / unreadable · 2 个事件。
- official_site / http_302 · 1 个事件。
- api_parse / not_read · 1 个事件。
- official_api / network_or_size_limit · 1 个事件。
- official_site / http_301 · 1 个事件。
- listing_transport / http_403 · 1 个事件。
- official_site / http_403 · 1 个事件。

同一次请求可以在请求层和解析层分别产生诊断事件。以下是候选分流次数。

- evidence_gap · 8 条。
- direction_reference · 4 条。
- hard_conflict · 3 条。
- recommended · 2 条。
- no_jd · 2 条。

## 招聘系统抽检

- Workday 列表抽检遇到 TLS EOF；单岗读到 HTTP 429。保留现有公开单岗读取，不启用未证实的列表接口。
- Lever 的晨北科技公开列表实测返回 20 条 JSON，其中 19 条有 descriptionPlain，列表没有重复 ID。本轮正式运行还逐请求记录候选链接及核验后的正文。 [Lever 官方接口](https://github.com/lever/postings-api)
- SmartRecruiters 的 Freshworks marketing 抽检返回 20 条，初始列表多条并非营销标题，列表与详情分开核验。 [公开 Posting API](https://developers.smartrecruiters.com/reference/v1listpostings)
- 企业自有页面实测包括 200、重定向、403 和 TLS EOF。Oracle 和东方财富分别看到规范化重定向，东方财富仍反复重定向；PwC 限制访问。页面解析、职位链接和 JD 状态各自记录。
- 完整逐次请求、企业入口、重定向目标、候选和公开原始链接在交付包。中断授权产生的 PermissionError 轮次排除在真实结果之外。

## 回归和发布决定

- unittest 283 通过，0 失败，0 跳过。V3.3 的 273 个原始测试方法全部保留。新增 10 个覆盖适配、重复请求、正式候选分流与相关方向切换的测试。
- 离线 Evals 3/3，简历事实保护 3/3。Chromium 8 类合成档案全流程通过。由于本机端口连接被拒，真实 Chromium 接入本地 Flask 的 WSGI 测试客户端，完成桌面和手机的零推荐解释、手动 JD、企业目录及 DOCX/PDF 预览和导出。32 个隔离 SQLite 数据库完整性与外键检查通过。
- 本轮共修改 7 个已有路径并新增 4 个路径。企业数据、许可证、既有测试文件和启动脚本无本轮修改。暂存区为空，保留原有未提交成果。
- 仍建议暂缓发布。非技术方向、跨专业和部分初级方向的正式推荐覆盖未解决。需要后续用同一批画像继续测量独立可访问来源。已验证的手动 JD 流程可以作为替代入口。
- Git 保留在 feature/v3-career-expansion，没有提交、推送或创建 Release。

## 修改范围

- app/career/discovery.py
- app/career/matching.py
- app/career_routes.py
- company_registry.py
- public_recruiting.py
- web/career.html
- web/career.js
- app/career/recall.py
- docs/v331-recall-diagnosis.md
- docs/v331-recall-verification.md
- tests/test_v331_recall.py
