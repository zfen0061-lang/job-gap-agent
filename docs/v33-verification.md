# Job Gap Agent V3.3 发布验收

## 结论

**V3.3 已通过本地回归、浏览器和文档验收。真实搜索的覆盖缺口仍是 P1，建议暂缓正式发布。**

基线和本轮验收都从正式仓库的本地 feature/v3-career-expansion 执行。远端 main 和 V2.1.0 标签均直接核实为 794fefc232e8561b0f87487be835bbc0f08e3a43。本轮没有新提交、推送或 Release。已确认绑定的 GitHub 账户与已有提交的 noreply 所有者相符，本机 Git Credential Manager 当前无可用的已验证推送凭据。

## V3.2 与 V3.3 对比

| 项目 | V3.2 | V3.3 |
| --- | --- | --- |
| 企业资源 | 473 家，363 家入口已核验 | 原有目录、数据、等级与 ID 保留 |
| 自动找岗 | 5 类画像实测，1 类有正式推荐 | 8 类实测，1 类共 2 条正式推荐 |
| 岗位状态 | 本次核验及历史快照 | 首次发现、最近核验、最近成功读取、状态和 JD 变化 |
| 六维诊断 | 部分暂无证据项显示为 0 | 未提供材料显示待核对；硬条件冲突和有证据项分开 |
| 简历 | 文本对比和保真导出 | 新增可视最终预览，沿用事实审核、历史版本和导出门槛 |
| 偏好与反馈 | 方向、行业、城市、薪资等 | 企业类型、跨专业、出差、远程、异地以及可清除的岗位反馈 |

## 真实招聘

采样时间 2026-11-30T03:06:03.202039+08:00。使用合成画像触发现有推荐流程，外部访问均为真实公开来源，无付费搜索或合成 JD。公开接口、招聘网站及单岗核验使用有限请求。Trace 中实际访问过 48 个入口主机名，按登记企业和来源主机统计覆盖 49 家企业。多家企业可以共用同一招聘系统。

| 画像 | 方向 | 入口主机 | 合并前候选 | 正式推荐 | 方向参考 | 待核验 | 硬条件冲突 | 已失效 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 专科计算机 | tech_support | 9 | 0 | 0 | 0 | 0 | 0 | 0 |
| 二本市场营销 | brand | 10 | 2 | 0 | 1 | 0 | 1 | 0 |
| 211 金融硕士 | risk | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| 985 计算机 | agent | 10 | 6 | 2 | 2 | 0 | 1 | 0 |
| 双非新闻传播 | content | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| 海外数字媒体本科 | visual | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| 历史跨专业 | research_support | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| 海外统计学硕士 | data | 10 | 0 | 0 | 0 | 0 | 0 | 0 |

- 985 计算机 · 腾讯 · 冲刺申请。 [LLM Agent Research Intern 108250](https://tencent.wd1.myworkdayjobs.com/Tencent_Careers/job/United-Kingdom-London/LLM-Agent-Research-Intern_R108250-1)
- 985 计算机 · Egis · 冲刺申请。 [Internship / AI & Automation Engineer – Innovation](https://jobs.smartrecruiters.com/EgisGroup/744000164075150-internship-ai-automation-engineer-innovation)

失败与缺省状态统计为 no_matching_links 48、no_verified_rows 24、network_or_size_limit 10、not_configured 8、http_302 1、http_301 1、http_403 1。原始链接、Trace、证据状态、时间和耗时随公开来源验收记录提供。没有推荐的 7 类画像仍缺少可验证的自动推荐，结果不能代表市场上没有岗位。

另用单岗读取器核对了 Pasantías Unilever Ecuador: Marketing 2027-1，获取 2806 字符的公开职位页。该岗位在厄瓜多尔，只用于核对来源能力，未计入自动推荐。 [企业职位原文](https://careers.unilever.com/en/job/ecuador/pasantias-unilever-ecuador-marketing-2027-1/34155/102526840208)


## 本地验收

| 项目 | 实际结果 |
| --- | --- |
| 全量 unittest | 273 通过，0 失败，0 跳过；265 项原测试均保留 |
| 离线 Evals、事实保护 | 3/3、3/3 |
| Chromium | 8 类合成画像通过桌面或移动端流程；企业目录搜索、六项筛选、大屏与手机均通过 |
| 简历预览和导出 | 浏览器预览与 PDF/DOCX 下载通过。真实排版夹具验证照片、页眉、分栏和表格，复杂 PDF 失真时拦截并提示 Word 源文件 |
| SQLite | 32 个浏览器测试数据库通过只读完整性与外键检查。岗位时间和反馈使用既有快照元数据 |
| 干净安装 | Windows Python 3.13 新虚拟环境安装 requirements，pip check 通过，离线 CLI 从零运行 |
| Git 与隐私 | 无暂存项。变更与未跟踪文件中未发现常见凭据格式、私人简历、日志或数据库；历史文本模式扫描未见匹配 |
| 授权 | PolyForm Noncommercial 1.0.0 保持原样。三方依赖独立许可，无新增 Python 依赖，无第三方程序二进制随发行包分发 |

## 主要文件

- 岗位发现及来源校验改动在 app/career/discovery.py、public_recruiting.py、job_discovery.py、company_registry.py 和 app/career/conditions.py。
- 新鲜度与反馈改动在 app/career/freshness.py、app/career_state.py、app/career_routes.py，沿用已有 SQLite。
- 诊断及推荐改动在 app/career/diagnosis.py、app/career/matching.py 和对应 Flask 原生前端。
- 最终预览改动在 app/resume_intelligence/routes.py、app/resume_intelligence/fidelity.py 和 web/tailored-resume.*，复用原导出保护。
- 新增 tests/test_v33_release.py。旧版率限制测试只补上新 Lever 入口的离线桩，既有断言保持。
- 中英文 README、CHANGELOG.md、发布说明、截图、演示 GIF、Social Preview，另有未发布的个人 GitHub Profile 草稿。
- 完整 Git 差异范围、测试日志和公开来源抽检明细在交付包。

## 发布前待完成

- P1 改善跨专业、非技术及部分初级方向的真实召回。需要继续复核这些方向的来源入口与专业词，并用同一批 8 类画像复测。
- P2 不同招聘系统提供的发布时间和截止时间不一致。当前产品可靠区分系统核验、成功读取与岗位状态，未获得的来源时间不做推断。
- GitHub 仓库 Description、Topics、Social Preview 和 Release 列表等线上元数据将在通过发布门槛后更新。个人主页保持原样。

[现有公开版本](https://github.com/zfen0061-lang/job-gap-agent/releases/tag/V2.1.0) · [Lever 官方 Posting API](https://github.com/lever/postings-api) · [项目许可原文](https://polyformproject.org/licenses/noncommercial/1.0.0)
