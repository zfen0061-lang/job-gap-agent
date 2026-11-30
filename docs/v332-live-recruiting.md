# V3.3.2 八类画像真实招聘验收

采样时间 2026-11-30T17:00:56.216413+08:00。使用与 V3.3、V3.3.1 相同的合成画像、主方向和正式推荐标准。本轮对八类均执行主方向与相关方向。访问 56 家去重企业和 55 个入口主机。
画像是合成资料，岗位均来自真实公开来源。未把采样时点的变化全归因于代码。旧版可见 JD 与新版用相同展示桶计算，全候选已核验正文只单列本轮。
公开索引状态为 未通过在线验证。供应商调用按实际 Trace 计算。

| 画像 | 主方向与补充方向 | 企业数 | 官网传输事件 | 索引请求 | 合并前 V3.3 / V3.3.1 / V3.3.2 | 合并后 | 已核验 JD | 可见已核验 JD |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 专科计算机 | tech_support,test | 11 | 18 | 0 | 0 / 1 / 0 | 0 | 0 | 0 |
| 二本市场营销 | brand,retail | 13 | 20 | 0 | 2 / 6 / 6 | 6 | 6 | 4 |
| 211 金融硕士 | risk,data | 12 | 14 | 0 | 0 / 0 / 0 | 0 | 0 | 0 |
| 985 计算机 | agent,software | 14 | 18 | 0 | 6 / 7 / 10 | 10 | 10 | 8 |
| 双非新闻传播 | content,brand | 12 | 10 | 0 | 0 / 3 / 3 | 3 | 3 | 3 |
| 海外数字媒体本科 | visual,ux | 12 | 14 | 0 | 0 / 2 / 2 | 2 | 0 | 0 |
| 历史专业跨专业 | research_support,content | 10 | 5 | 0 | 0 / 0 / 0 | 0 | 0 | 0 |
| 海外统计学硕士 | data,risk | 12 | 11 | 0 | 0 / 0 / 1 | 1 | 0 | 0 |

| 画像 | 正式推荐 V3.3 / V3.3.1 / V3.3.2 | 冲刺 | 拓展 | 明确冲突 | 待核验来源 | 待核对年限 | 方向参考 | 失效 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 专科计算机 | 0 / 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 二本市场营销 | 0 / 0 / 0 | 0 | 0 | 1 | 0 | 0 | 3 | 0 |
| 211 金融硕士 | 0 / 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 985 计算机 | 2 / 2 / 4 | 4 | 0 | 1 | 0 | 1 | 3 | 0 |
| 双非新闻传播 | 0 / 0 / 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 |
| 海外数字媒体本科 | 0 / 0 / 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 |
| 历史专业跨专业 | 0 / 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 海外统计学硕士 | 0 / 0 / 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |

## 每类画像的采样限制

- 专科计算机。no_detail_links 11、not_configured 2、no_verified_rows 2、page_unavailable 1、no_confirmed_details 1、no_relevant_titles 1。
- 二本市场营销。no_detail_links 8、not_configured 2、page_unavailable 2、not_read 1、no_verified_rows 1。
- 211 金融硕士。no_detail_links 7、page_unavailable 3、not_configured 2、no_relevant_titles 1、no_verified_rows 1。
- 985 计算机。no_detail_links 8、not_configured 2、page_unavailable 2。
- 双非新闻传播。no_detail_links 10、not_configured 2。
- 海外数字媒体本科。no_detail_links 7、no_relevant_titles 3、not_configured 2、no_verified_rows 2、network_or_size_limit 1、unreadable 1。
- 历史专业跨专业。no_detail_links 9、not_configured 2、page_unavailable 2。
- 海外统计学硕士。no_detail_links 8、not_configured 2、no_verified_rows 2、not_read 1、page_unavailable 1、no_relevant_titles 1。

## 本轮请求与解析失败

- listing_parse / no_detail_links · 68 个事件。
- listing / no_matching_links · 60 个事件。
- listing_transport / transport_error / SSLEOFError · 27 个事件。
- public_search / not_configured · 16 个事件。
- official_api / no_relevant_titles · 15 个事件。
- official_api / no_verified_rows · 13 个事件。
- api_transport / transport_error / SSLEOFError · 11 个事件。
- listing_parse / page_unavailable · 11 个事件。
- listing / page_unavailable · 10 个事件。
- official_site / network_or_size_limit · 9 个事件。
- jd_read / no_verified_rows · 8 个事件。
- ranking / no_recommendations · 7 个事件。
- listing_transport / redirect · 6 个事件。
- api_parse / no_relevant_titles · 5 个事件。
- detail_transport / transport_error / SSLEOFError · 3 个事件。
- api_parse / not_read · 2 个事件。
- official_api / network_or_size_limit · 2 个事件。
- jd_read / unreadable · 2 个事件。
- api_parse / no_confirmed_details · 1 个事件。
- official_site / http_302 · 1 个事件。
- official_site / http_301 · 1 个事件。
- api_transport / transport_error / TimeoutError · 1 个事件。
- listing_parse / no_relevant_titles · 1 个事件。
- jd_read / network_or_size_limit · 1 个事件。

官网传输事件不含缓存命中，同一请求可以产生重定向或解析事件。完整入口和逐条决策见交付包内 live-search.json。
## 本轮正式推荐

- LLM Agent Research Intern 108250 · 腾讯 · 冲刺机会。 [官方岗位](https://tencent.wd1.myworkdayjobs.com/Tencent_Careers/job/United-Kingdom-London/LLM-Agent-Research-Intern_R108250-1)
- Internship / AI & Automation Engineer – Innovation · Egis · 冲刺机会。 [官方岗位](https://jobs.smartrecruiters.com/EgisGroup/744000164075150-internship-ai-automation-engineer-innovation)
- Senior Infrastructure Engineer, Storage Platform · Cloudflare · 冲刺机会。 [官方岗位](https://boards.greenhouse.io/cloudflare/jobs/7629805?gh_jid=7629805)
- Senior Machine Learning Engineer · Cloudflare · 冲刺机会。 [官方岗位](https://boards.greenhouse.io/cloudflare/jobs/8042034?gh_jid=8042034)

## 工作年限与验证状态

- 985 计算机 · Lead Software Engineer - Site Reliability。官网明确披露年限，档案没有可核对的年限，原文及链接保留于搜索明细。 [官方岗位](https://jobs.smartrecruiters.com/Freshworks/744000162362973-lead-software-engineer-site-reliability)

覆盖仍偏向计算机方向。冲刺岗位需再核对地点、语言、年限和可投条件。不同网络采样产生的波动保留在各轮 Trace。

抽查取得 CircleCI 企业自有招聘页及 SmartRecruiters 的真实单岗正文。Cloudflare 的旧链接 HTTP 301，经登记的同企业同职位跳到 Greenhouse 新域名，HTTP 200 并读取完整正文。Lever 的公开列表返回 JSON，未计为完整 JD。Workday 有成功推荐和独立探针 HTTP 429 的记录；限流时保留失败原因。
