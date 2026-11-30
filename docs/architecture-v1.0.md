# Job Gap Agent V1.0 系统架构

Job Gap Agent 帮求职者决定优先投哪些岗位、哪些结论有原文支持，以及如何用已经确认的经历写一份针对岗位的简历。当前应用使用本机 Flask 和原生 JavaScript，提供个人职业档案、自动找岗、单岗定制和投递追踪。CLI 保留 DeepSeek 分析、批量报告和工作流恢复。

## 数据与信任边界

```mermaid
flowchart LR
    Browser["浏览器 · 本机 Flask"] --> Intake["导入文档、公开仓库或补充经历"]
    Intake --> Master[("SQLite · 职业事实、来源、修订")]
    Master -->|"已确认且有依据的事实"| Match["本机岗位匹配与硬条件核对"]
    JobSources["官方招聘入口或用户提供的 JD · 无需 Key"] --> Match
    Index["可选网页索引 · 只接收公开岗位词"] -->|候选链接| JobSources
    Match --> Jobs[("SQLite · JD 版本、收藏、投递、反馈")]
    Master --> Writer["LangGraph · 岗位简历生成与事实复核"]
    Jobs --> Writer
    Writer --> Versions[("SQLite · 简历版本、成长进度")]
    Versions --> Export["DOCX / PDF · 标准或保真导出"]
    Match --> Growth["成长建议 · 本地技能标签检索"]
    Growth --> Versions
    Browser --> Legacy["Legacy 单岗体检"]
    Legacy -->|"配置 Key 并提交分析后"| DeepSeek["DeepSeek · 已提交的简历正文与 JD"]
```

自动推荐使用有可追溯来源的职位正文，按已验证、待验证、失效与条件冲突呈现。岗位技术证据与学历、届次、地点、出勤或实习时长分别核对。实践、技能自述和不足以证明的相关经历使用不同权重。候选人缺少证据时，页面显示待确认或未体现。公开仓库的链接固定到 Git 提交，仓库资料可证明技术实现。个人贡献须由用户补述并确认。

企业招聘入口的核验、职位状态和最近成功读取的 JD 分别记录。重新核验失败时，当前状态变为待核验，历史已验证 JD 仍可按版本查看。官方页面或接口确认关闭时，状态为失效。用户粘贴的 JD 可用于本机分析和简历定制，保留其手动提供的来源标记。

职业档案中的 `profile_sources` 保存资料来源，`profile_facts` 和 `profile_fact_revisions` 保存事实与修订，`profile_evidence` 关联证据，`profile_project_facts` 关联项目和事实。岗位库的 `career_job_versions` 记录版本化 JD，`career_saved_jobs`、`career_applications` 和 `career_feedback` 保存用户操作。简历库的 `de_resume_series` 按岗位及 JD 版本区分简历，`de_resume_versions` 保存带事实及来源引用的草稿、审核版本和恢复版本，`de_growth_progress` 保存学习与实践进度。跨库引用在业务层检查，演示模式使用另一组三个 SQLite 文件。

## CLI LangGraph 与断点恢复

```mermaid
flowchart TD
    S([开始]) --> P["候选人资料与模式路由"]
    P -->|"--target"| J["搜集公开岗位"]
    P -->|"--job-url 或 --jobs-file"| L["载入指定岗位"]
    J --> A["JD 分析和模型请求"]
    L --> A
    A --> V{"JSON 与原文证据校验"}
    V -->|通过| G["技能差距与建议"]
    V -->|可纠错| C["携带校验错误再次请求"]
    C --> V
    V -->|达到请求上限| F([失败])
    A -->|输入或外部请求错误| F
    C -->|外部请求错误| F
    G --> R["报告生成与 SQLite 入库"]
    R --> E([结束])
```

LangGraph 把搜岗、分析、证据检查、纠错和持久化拆为可恢复步骤。CLI 任务最多发起三次分析和纠错模型请求，含两版简历对比使用的请求。指定 `--thread-id` 后，独立 SQLite Checkpointer 保存进度；恢复时用相同输入和 `--resume-workflow`。输入指纹和操作日志用于隔离任务、重用完成结果并保护入库幂等性。如果进程在外部请求开始后、结果记账前中断，恢复会明确失败，避免自动重复请求。完整简历和 API Key 由运行时上下文传递。已持久化的 JD 及结构化结果也须保存在受控目录。

## 定制简历、知识检索与质量验证

网页的简历生成运行另一张 LangGraph 图，依次载入已确认事实、提取岗位要求、排序相关经历、排版和核验事实。生成和逐条编辑检查关联的事实 ID、来源与原文，并限制数字、能力程度、技术和个人贡献的改动。旧版本引用的事实如果修订或来源删除，会显示失效情况，导出时再次检查。版本恢复在原岗位系列下生成版本。

保真模式替换 Word 副本中已确认、可唯一定位的原文。使用 LibreOffice 和 Poppler 检查可提取文字、页面、照片及版式，校验失败时提供上传 Word 原稿或显式改用标准版式的选项。标准 DOCX、带文字层 PDF 适合新建排版。扫描件缺少文字层时需要可编辑源文档。

成长模块基于技能关键词、标签和本地 JSON 资料表检索官方学习链接，输出项目步骤并追踪进度。项目仓库导入与这套资料索引均属于可追溯的资料检索。

质量检查覆盖原文引用、技能等级、硬条件、岗位分类、不同岗位简历版本、恢复幂等、独立演示库与文档导出。离线 Evals 分别运行全匹配、技能缺口和格式纠错案例。真实招聘评估脚本单独运行，会访问外部服务。 [V1.0 发布说明](release-v1.0.md)
