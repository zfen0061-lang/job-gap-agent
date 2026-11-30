# Job Gap Agent V3.2 本地验收

验收日期为 2026 年 11 月 30 日。开发分支为 `feature/v3-career-expansion`，基线为 `794fefc232e8561b0f87487be835bbc0f08e3a43`。

## 企业资源库

V3.1 的 **256** 是全量单元测试通过数，**353** 是已核验招聘入口的企业数，**463** 是目录候选数。复核覆盖了实际注册 JSON、企业目录 API、Chromium 页面和本地 SQLite。正式目录注册数据来自 JSON，SQLite 存储个人档案、岗位快照、简历、投递和诊断摘要。未指定目录版本的 API 继续返回 V2.1，页面采用 V3.2。

| 统计 | V3.1 | V3.2 |
| --- | ---: | ---: |
| 目录候选 | 463 | 473 |
| 已核验招聘入口 | 353 | 363 |
| 入口待核验 | 86 | 86 |
| 尚无确认的官方入口 | 24 | 24 |
| S / A / B | 1 / 343 / 9 | 1 / 353 / 9 |
| 去重后的已核验招聘主机名 | 376 | 387 |

保留原 463 家的 ID 以及先前数据文件。逐条复查原 110 家待核验候选，本轮 79 家访问到了可供确认的主体网站，8 条入口线索进入进一步复核，仍无一家满足晋级要求。无法确认主体的条目标记为待核验。既有 110 条都停留在候选层，正式搜索只使用已核验入口。本轮未获得足够证据将其中任何一家标记为虚假或已经失效。

另外复查 55 家备选企业，45 家因重复或招聘入口证据不足未入正式目录，10 家新企业达到 A 级标准。目录中有 231 家国内企业和 242 家国际企业，记录了 90 家实习入口和 103 家校招入口。入口已核验、复查时可访问和当前职位在招分别记录。新纳入的声网和 SOM 在复查时未成功重读，保留已核验依据和本轮可用性记录。其余 8 家本轮读取了入口，未据此声明岗位当前在招。完整行业分布在交付包的 `registry-statistics.json`，逐条依据和失败原因在 CSV。

| 新增企业 | 企业官方招聘入口 |
| --- | --- |
| 国药集团 | [招聘](https://www.sinopharm.com/recruitment.html) |
| 亿纬锂能 | [招聘](https://www.evebattery.com/join-us) |
| 固德威 | [招聘](https://www.goodwe.com/about-goodwe/career) |
| 其余七家 | 贝泰妮、绝味食品、声网、第一太平戴维斯、Tetra Tech、SOM 和 Sweco。完整官方链接见 `alternative-verified.csv`。 |

## 学历、专业与诊断

目录覆盖 22 大类、55 个二级方向和 37 个职位方向，可手填未收录的专业。档案分别保留学历、院校层次、学位名称、学校国家、毕业时间、工作年限和求职阶段。国内中职、高职、大专、专升本及各层级本科与研究生，以及境外和中外合作教育背景均可表达。只有 JD 明示条件才用于判断，未披露项显示「未说明」。教育和课程可作为探索方向的依据，实践能力需由确认过的实际经历证明。

六维诊断引用已确认事实和具体 JD。覆盖分按可评分维度平均，缺少依据的维度保留定性描述。核心技能自述可获得部分覆盖，但会与项目实践分别显示。可按目标岗位查看缺口，生成 30、60、90 天三段计划，并从本地岗位快照进入简历定制。只有通过档案审核的学习成果会进入正式经历库。企业机会来自本机已经核验的 JD 快照，页面提示核对当前在招。新版使用现有 Flask、LangGraph 和 SQLite，有无 DeepSeek 配置均可运行本地诊断。

```mermaid
flowchart LR
  A[确认职业档案] --> B[职业方向]
  A --> D[六维竞争力诊断]
  B --> C[已核验企业与岗位发现]
  C --> E[JD 核验与岗位证据]
  E --> D
  D --> F[30／60／90 天计划]
  D --> G[岗位专属简历]
  G --> H[投递管理]
  F --> A
```

## 真实招聘与浏览器验收

真实搜索使用公开官方来源和已登记的官方授权招聘渠道。新增 SmartRecruiters 的公开检索，在职位详情中核对企业、链接、公开状态以及正文，搜索使用预设岗位词。缓存、公网、限流、正文未获取等状态保留在搜索记录。有配置时可补充可信公开搜索。仅凭域名、搜索标题或词语相同的职位不能进入正式推荐。使用合成职业事实测试真实来源，未向招聘网站发送完整档案，未调用付费模型。 [SmartRecruiters 公开检索 API](https://developers.smartrecruiters.com/reference/v1listpostings)

浏览器验收用八个标记 `SYNTHETIC` 的用户和本地 JD，涵盖专科计算机、二本市场营销、双非新闻传播、985 本科、211 金融硕士、海外数字媒体本科、海外统计学硕士、历史跨专业且无实习。流程包括上传、事实确认、按方向搜索、手动带入标记 JD、看证据和诊断、调整计划、简历审核和 DOCX/PDF 下载、收藏和投递跟踪。公司目录另测中英文搜索、六类组合筛选、分页、链接、刷新和移动屏幕。真实搜索日志单独交付。

## 实现范围

- `company_registry.py` 和 `data/company_registry_v32.json` 加载增量核验证据。旧版数据投影继续可用。
- `career_catalog.py` 和 `data/career_catalog_v32.json` 扩展学科及职业目录。`report_features.py` 和 `app/career/conditions.py` 处理独立学历字段和明确 JD 条件。
- `public_recruiting.py`、`job_discovery.py`、`app/career/discovery.py`、`app/career/matching.py` 实现公开搜索证据、耗时标记、归一化和申请策略。
- `app/career/diagnosis.py`、`app/career/diagnosis_history.py`、`app/career_routes.py`、`app/career_state.py` 集成诊断、计划和本地诊断历史。
- `web/career-diagnosis.*`、`web/diagnosis.css`、职业工作台和企业目录展示新版结果。
- `tests/test_v32_diagnosis.py` 与 `tests/fixtures/v32/` 验证数据增量、八类画像、实际证据、学历条件、历史摘要和搜索适配。

复现全量测试时，在仓库根目录执行 `python -B -m unittest discover -v`。离线评估用 `python -B evals.py --db <新建的验收数据库路径>`。在浏览器打开本地应用的 `/career`，从工作台进入企业目录和「我的求职竞争力」。

## 本轮实际结果

| 合成画像，真实招聘源 | 合并前候选 | 合并后候选 | 正式推荐 | 条件冲突 | 待核验 | 方向参考 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 专科计算机 | 0 | 0 | 0 | 0 | 0 | 0 |
| 二本市场营销 | 1 | 1 | 0 | 0 | 0 | 0 |
| 211 金融硕士 | 0 | 0 | 0 | 0 | 0 | 0 |
| 985 计算机 | 6 | 6 | 1 | 1 | 0 | 3 |
| 海外统计学硕士 | 0 | 0 | 0 | 0 | 0 | 0 |

抓取记录时间为 2026-11-30T02:35:38.829163+08:00。自动搜索覆盖 32 个入口主机名，按已登记企业和实际 Trace 交叉核对为 33 家企业。五次搜索合并前共 7 条候选，合并后 7 条。最终可核对并公开展示的已核验 JD 有 5 条，结果中确认失效 0 条。中间候选含后续过滤记录，列表端点返回行可跨查询重复。

正式推荐中的 LLM Agent Research Intern 108250 属于「冲刺申请」，仍须核对地点、语言及实际招聘要求。[官方职位](https://tencent.wd1.myworkdayjobs.com/Tencent_Careers/job/United-Kingdom-London/LLM-Agent-Research-Intern_R108250-1)

将 LLM & Agent Research Intern 108285 分到硬条件冲突。采集时的 JD 对博士在读或特定研究生路径有明确要求。[官方职位](https://tencent.wd1.myworkdayjobs.com/Tencent_Careers/job/United-Kingdom-London/LLM---Agent-Research-Intern_R108285)

另外通过单岗入口读取了 Associate Advisory Account Manager (Enterprise)，正文 3411 字符。它未计入自动推荐。[官方授权职位](https://jobs.smartrecruiters.com/Freshworks/744000164002890-associate-advisory-account-manager-enterprise-)

失败和缺省状态为 http_301 8 次、http_302 2 次、network_or_size_limit 3 次、no_matching_links 30 次、no_verified_rows 17 次、not_configured 5 次。未配置可信公开搜索服务，未将接口读取受限算作企业没有招聘。国内旧适配器的空响应使用「未读到可核验结果」，在本轮无法区分所有上游原因。四类测试画像仍没有正式推荐，真实搜索覆盖和召回仍需改善。单条官网链接和手动 JD 流程可继续使用。方向参考只提供可回查的 JD，须逐项核对资历与岗位要求。

### 质量与 Git

- 全量 unittest 265 通过、0 失败、0 跳过。基线 256 个测试名均保留。离线 Evals 3/3，简历事实保护 3/3。
- Chromium 使用独立合成档案通过 8/8，目录测试、桌面和移动端检查通过。使用本地 LibreOffice 完成 DOCX/PDF 导出。
- 32 个测试 SQLite 以只读模式通过完整性和外键检查。企业 JSON 对照、CSV 数据导出和 API 核对证据随包提供。
- Git 暂存区为空，启动脚本、旧版企业数据和权限文件保持原样。扫描变更和未跟踪文件未发现常见凭据格式、用户简历、数据库或日志。该检查涵盖本轮工作区，不能代替秘密管理流程。
- 本轮保留所有开发改动供审核，无 Git 提交、推送或 Release。
