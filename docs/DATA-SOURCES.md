# 招聘数据与演示数据 / Recruiting data and examples

## 公开企业目录

`data/company_registry.json` 是企业目录与招聘搜索使用的企业索引。保留 201 个企业 ID 及其行业、企业类型、公开官网、核验状态和可发布的官方依据。151 家启用，37 家招聘入口待验证，13 家暂未找到官方招聘入口。启用企业等级为 S 级 1 家、A 级 142 家、B 级 8 家，共 174 个招聘主机名。

S 级指官方公开招聘 API，A 级指企业官方招聘网站，B 级指经企业确认的第三方渠道。招聘入口核验与单个职位核验分别进行。岗位开放状态以雇主的招聘页面为准。读取失败时应用保留原始链接和失败原因。

完整核验历史、原始 JD 摘要、候选详情链接、抓取响应、CSV 审查附件、SQLite、导出报告和个人材料留在本机。已发布的早期 Git 提交仍可按原有历史查阅，其中包括以前发布的岗位摘要。V2.1 发布快照及其下载文件采用本页的公开数据边界。

## 演示与实时读取

- `sample_jobs.json` 使用原创合成岗位，带 `SYNTHETIC` 标记和保留域名 `demo.jobs.invalid`。这些地址仅用于识别样本。
- 网站的演示工作区使用虚构职业档案、事实和岗位，数据存储与个人档案隔离。
- `examples/live_jobs.json` 仅保留公开岗位链接和评估标签。可通过脚本读取官方页面进行实时评估。用户自行提供的真实岗位或在本地获取的正文、岗位快照和报告均须按适用条款处理。
- 项目不会代用户投递。公开岗位的匹配结果只用于辅助决策。

## English

The public registry ships company metadata, official recruiting entry points, employer-attributed boards and verification status. An approved entry point describes its source and scope. Individual jobs and availability are checked separately.

Bundled jobs and the web demo use original fictional data. Jobs from live searches, user uploads, SQLite, full verification logs and local CSV exports stay outside release archives. Public links in the live evaluation input are used to fetch pages at run time. Earlier public Git revisions remain in the preserved project history.
