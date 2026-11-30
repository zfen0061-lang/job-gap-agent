# V3.4 八类画像真实招聘回归

采样时间 2026-11-30T19:11:22.083172+08:00。复用 V3.3.2 原有八类合成画像及主方向，执行主方向和相关方向，使用真实官方来源。共访问 56 家去重企业、55 个不同主机。
Brave 和 DeepSeek 均未配置。下表的岗位为本次公开来源的真实结果。网络、职位库存和来源响应会随样本时点变化，同一职位可能在不同画像中出现。

| 画像 | 本轮访问企业 | 合并前候选 | 本轮全部核验 JD | 可见核验 JD | 正式推荐 | 明确冲突 | 待核验 | 方向参考 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 专科计算机 | 11 | 0 → 1 | 1 | 0 → 0 | 0 → 0 | 0 | 0 | 0 |
| 二本市场营销 | 13 | 6 → 6 | 6 | 4 → 4 | 0 → 0 | 1 | 0 | 3 |
| 211 金融硕士 | 12 | 0 → 1 | 0 | 0 → 0 | 0 → 0 | 0 | 1 | 0 |
| 985 计算机 | 14 | 10 → 7 | 7 | 8 → 7 | 4 → 3 | 1 | 0 | 3 |
| 双非新闻传播 | 12 | 3 → 3 | 3 | 3 → 3 | 0 → 0 | 0 | 0 | 3 |
| 海外数字媒体本科 | 12 | 2 → 0 | 0 | 0 → 0 | 0 → 0 | 0 | 0 | 0 |
| 历史跨专业 | 10 | 0 → 0 | 0 | 0 → 0 | 0 → 0 | 0 | 0 | 0 |
| 海外统计学硕士 | 12 | 1 → 1 | 0 | 0 → 0 | 0 → 0 | 0 | 1 | 0 |

合并前候选 22 → 19，可见已核验 JD 15 → 14，正式推荐 4 → 3。本轮 3 条标记为冲刺机会。可见已核验 JD 包含推荐、冲突和方向参考三个结果桶。

## 真实来源抽检

- Workday 在最终应用抽检未读到正文。招聘网站限制了本次读取（HTTP 429）。请通过原始链接查看。 [抽检来源](https://tencent.wd1.myworkdayjobs.com/Tencent_Careers/job/United-Kingdom-London/LLM-Agent-Research-Intern_R108250-1)
- Greenhouse 读取 1 条 JD，6000 字符。 [抽检来源](https://boards.greenhouse.io/cloudflare/jobs/7629805?gh_jid=7629805)
- CircleCI 读取 1 条 JD，5999 字符。 [抽检来源](https://circleci.com/careers/jobs/8420901002/?gh_jid=8420901002)
- SmartRecruiters 读取 1 条 JD，3411 字符。 [抽检来源](https://jobs.smartrecruiters.com/Freshworks/744000164002890-associate-advisory-account-manager-enterprise-)
- Lever 读取 3 条 JD，6000 字符、4443 字符、6000 字符。 [抽检来源](https://jobs.lever.co/vesync)
- 初次直接检查 Workday 公开 JSON 时收到 HTTP 200、同一职位和官方申请标记。最终应用抽检及一次独立复查均遇到 HTTP 429。该单岗详情路径的实时结果仍不稳定，限流计为失败。

## 按画像记录的主要未读原因

- 专科计算机。no_detail_links 12、no_relevant_titles 1、no_verified_rows 1。
- 二本市场营销。no_detail_links 9、no_relevant_titles 3、no_verified_rows 1。
- 211 金融硕士。no_detail_links 7、page_unavailable 2、matched 1。
- 985 计算机。no_detail_links 7、page_unavailable 3、no_confirmed_details 1。
- 双非新闻传播。no_detail_links 10。
- 海外数字媒体本科。no_detail_links 7、page_unavailable 2、no_relevant_titles 2。
- 历史跨专业。no_detail_links 10、page_unavailable 1。
- 海外统计学硕士。no_detail_links 10、no_relevant_titles 2、no_verified_rows 2。

## 常见失败事件

- listing_parse / no_detail_links · 72 次。
- listing_transport / transport_error / SSLEOFError · 20 次。
- listing_parse / page_unavailable · 8 次。
- api_parse / no_relevant_titles · 7 次。
- listing_parse / no_relevant_titles · 2 次。
- listing_parse / matched · 2 次。
- detail_transport / transport_error / SSLEOFError · 2 次。
- api_parse / no_confirmed_details · 1 次。
- api_transport / transport_error / SSLEOFError · 1 次。

其他画像没有正式推荐只代表本轮覆盖结果。完整来源、失败类型和每条分流记录见验收包的 live-search.json。
