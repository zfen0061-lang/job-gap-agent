# Job Gap Agent V1.0 发布前审查

本页是 V1.0 历史审核记录。当前发布授权以 [V2.1 发布说明](release-v2.1.0.md) 和 [PolyForm Noncommercial 1.0.0](../LICENSE) 为准。

审查日期为 2026 年 11 月 29 日。范围为正式仓库本地 `main` 上的 V1.0 候选工作区，基线 HEAD 为 `7ddc30dbc47d63cafd7f27d248be4e6273d15949`。远程地址为 [zfen0061-lang/job-gap-agent](https://github.com/zfen0061-lang/job-gap-agent)。

**发布结论为 B，修复后可以发布。** Windows 干净安装、两套环境完整测试、Chromium 用户流程及导出和恢复均通过。公开开源发布前仍需由项目所有者确认许可证及既有招聘摘要的分发范围。

## 1. Git 与发布范围

原始范围为 13 项已跟踪修改和 80 项未跟踪文件，共 93 项。没有暂存项和删除项。已跟踪差异为新增 586 行、删除 155 行。扫描覆盖 109 个当前可提交路径，包含 16 个范围外的既有路径。逐文件清单见本报告附录。

| 类别 | 原始 93 项 | 发行处置 |
| --- | ---: | --- |
| A 源代码与配置 | 58 | 包含 Flask、CLI、LangGraph、职业档案、岗位匹配、简历版本、前端、依赖和忽略规则 |
| B 文档与测试 | 31 | 包含中英文 README、开发记录、发布说明和自动化测试 |
| C 演示素材 | 4 | 虚构档案演示 GIF 与三份自建 DOCX/PDF 格式夹具 |
| D 本地资料与运行数据 | 0 | 保持排除 `.env`、个人档案、报告、数据库和旁路文件、运行日志、缓存及虚拟环境 |
| E 需确认 | 0 | 本次差异内无此类文件。基线已有的三个招聘样本另见第三方授权 |

本轮补全了 `.gitignore` 中的日志、Python 字节码、测试工具缓存及 `venv/` 排除，补充中英文 README、V1.0 发布说明、新增架构文档及本报告。原候选 93 项加两份新文档，最终 13 项已跟踪修改、82 项未跟踪文件，仍无暂存或删除。忽略规则实测继续允许 `.env.example`、合成夹具及演示 GIF。原有测试和本地启动脚本共 15 个文件与已保存 SHA-256 一致。业务代码及既有测试预期保持原状。

## 2. 文件安全及 Git 历史

- 检查当前候选及既有 Git 路径、可读文本和 DOCX 内部 XML。未检出疑似明文 DeepSeek Key、GitHub Token、AWS/Google 访问标识、私钥头或带凭据 URL 的匹配。未检出拟提交的真实简历、用户档案数据库、私有配置或缓存。仅发现三份可由代码生成的合成测试文档。
- 通过本地引用与 reflog 枚举到 2 个提交 `7ddc30d`、`5b09765`，去重扫描 35 条文本版本并检查所有历史路径。未检出上述常见明文凭据特征或敏感文件路径。本轮检查以当前可见历史为限，无法覆盖外部副本或未取得的对象，也无法识别所有未知格式与编码的凭据。
- 当前没有 Git 历史凭据撤销事项。如果随后确认真实凭据，先在签发端撤销并重新生成，检查使用记录，再由所有者决定历史处理和通知范围。通过聊天、截图或其他渠道公开过的有效密钥也应单独轮换。报告只记录类型、位置和核查结果。

## 3. 依赖与安全边界

Windows Python 3.13 的新建虚拟环境从 PyPI 安装了 `requirements.txt` 的全部依赖。开发环境及干净环境 `pip check` 均无冲突。七项直接依赖均有对应调用，未发现重复声明。包的安装清单还包括被代码直接导入但由上游带入的 LangSmith、Werkzeug、itsdangerous 和测试素材使用的 Pillow。下一版可显式声明直接导入包，并通过锁文件或约束文件稳定解析结果。当前安装结果中的部分传递依赖要求 Python 3.11 或更新，启动说明已改为推荐 3.12 或 3.13。Python 3.12 为现有 GitHub Actions 的配置版本，本轮实际安装及测试使用 3.13。

开发和干净环境各向 OSV 提交 56 组 PyPI 包名及版本，两次均返回 56 个结果，无命中与分页待查。未确认已安装版本对应的公告漏洞。此结果覆盖所查版本及 OSV 收录范围，LibreOffice、Poppler、Chromium、Windows 组件和后续解析出的版本需单独检查。依赖审查未发现需要管理员权限的 Python 库。 [OSV 批量查询说明](https://google.github.io/osv.dev/post-v1-querybatch/)

| 边界 | 已核对的实现 | 尚存限制 |
| --- | --- | --- |
| 上传与路径 | Flask 文件上限 10 MiB，给请求外壳另留空间。按文件类型解析。DOCX 检查 ZIP 条目数、展开体积、单项 XML 和路径。保真转换使用独立临时目录并设超时，检查外链、宏和版式 | 解析器与本机 Office 进程仍有复杂输入的资源风险。公共多用户上传需要单独隔离和限流 |
| 本地 Web | 默认监听 `127.0.0.1`，Flask 限制请求主机名。职业档案相关路由还有来源检查、应用请求头及内容安全策略 | 以本机单用户为运行边界，README 已说明本机访问。启用公网、共享设备或反向代理需要独立设计身份、授权和隔离 |
| 外部 URL | 公开岗位链接规范检查限制 HTTPS、主机形式、凭据与敏感查询参数。腾讯与百度直接访问使用固定招聘入口和超时。其他链接按支持能力交给 DeepSeek Fetch。GitHub 导入请求固定 API、限制文件量及体积，证据钉住提交 | 官方接口可变更或暂时不可用。直接请求的重定向与 DNS 行为未做覆盖所有网络条件的独立验收 |
| SQLite | 参数绑定、独立档案与演示存储、CLI 独立检查点，备份实测通过。检查点按线程隔离且不保存 API Key 或完整简历 | 默认无加密，报告、档案、短引用、备份和导出需要受控存储 |
| 数据发送 | 虚构演示、档案编辑、定制与成长可在本机执行。搜索发送岗位方向和公开技术词。配置后执行 Legacy 分析会把提交的简历文本与 JD 发给 DeepSeek。反馈默认留在本机，GitHub 外部入口须先确认 | 手工输入可能含有业务规则识别不了的隐私。分享反馈、导出或外部分析前需确认内容和目的地 |

## 4. README 和架构材料

以空 Python 环境复制候选源码执行 Windows 安装、`pip check`、离线 CLI、默认地址 Web 启动，再走 Chromium 用户路径。已验证的流程覆盖离线演示、上传与确认资料、搜索展示、匹配证据、收藏、投递、定制和导出所需的应用入口。公开仓库的默认分支仍处于发布前版本，完整 V1.0 流程是在本机候选上验证。

两份 README 补充了 Python 安装与 PowerShell 命令、配置 DeepSeek、首次体验、启动与关闭、常见错误、数据位置和备份恢复。当前已有版本说明、合成 GIF、工作流与定制设计。新增的 Mermaid 架构文档涵盖 Flask、三个业务数据库、两张实际 LangGraph 图、CLI Checkpointer 的幂等恢复、证据与硬条件、定制校验及保真导出。成长模块按技能标签查找本地资料索引，技术图按实际实现描述。 [中文 README](../README.md) · [English README](../README.en.md) · [V1.0 系统架构](architecture-v1.0.md) · [演示 GIF](assets/v1-walkthrough.gif)

当前测试能回答证据能否追溯、候选事实变更能否阻止过期简历导出、恢复是否重复调用模型或写库，以及明显失真的文件能否被拦截。离线 3 个 Evals 验证少量样例及纠错，无法估计实网岗位命中率或总体模型质量。本轮没有再调用真实 DeepSeek 或招聘源；Windows 以外的全新安装、真实 API 配额和招聘网站即时状态未复验。

## 5. 第三方授权

从全新环境中的发行包元数据与随附文本复核主要依赖许可证。

| 依赖 | 版本 | 许可证 |
| --- | --- | --- |
| OpenAI Python | 2.54.0 | Apache-2.0 |
| Pydantic | 2.14.4 | MIT |
| pypdf | 6.21.4 | BSD-3-Clause |
| Flask | 3.1.3 | BSD-3-Clause |
| ReportLab | 4.5.1 | BSD 风格，见包内 `LICENSE` |
| LangGraph | 1.2.24 | MIT |
| LangGraph Checkpoint SQLite | 3.1.3 | MIT |

候选文件未包含第三方包源码副本、LibreOffice 或 Poppler 二进制。Web 使用系统字体，未发现候选中的字体文件或外部图标包。测试人像由夹具生成脚本绘制，演示视频画面为虚构档案，资料索引主要保留标题、标签与官方链接。实际导出可能嵌入用户本机字体，字体分发权需要按具体字体的许可处理。

| 基线已有资源 | 核查结果 | 发布建议 |
| --- | --- | --- |
| `sample_jobs.json` | 10 条百度招聘岗位摘要，含约 1,125 字符技术或描述文本 | 由维护者确认摘要来源及分发权，或将包内样本换为原创合成描述并保留批量读取能力 |
| `examples/bytedance-jd-snapshot.json` | 10 条字节招聘摘要，含约 946 字符技术或描述文本 | 同上。原始链接可作为出处，不能单凭公开访问推断文本再分发授权 |
| `examples/live_jobs.json` | 12 条字节、百度链接和评估标注。未检出 `text`、`content` 或 `jd` 正文字段的内容 | 复核标注来源与条款。原创评估标注可保留，外部完整说明留在原始页面 |

本地没有项目 `LICENSE`，GitHub 公开许可证接口返回 HTTP 404。依赖许可证不替代项目自身许可，也不自动授权第三方招聘文本。项目所有者可按分发目标选择以下许可。 [GitHub 许可证说明](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)

V2.1 的授权已确定。 [社区使用与商业授权](COMMERCIAL-LICENSING.md)

## 6. 本轮实际测试

| 检查 | 结果 | 数据或环境 |
| --- | --- | --- |
| 完整 unittest · 开发环境 | 209 通过，0 失败，0 跳过，112.771 秒 | `python -B -m unittest discover -v`，含原有用例、CLI、Graph、BC、DE 和 V1 |
| 完整 unittest · 干净环境 | 209 通过，0 失败，0 跳过，125.430 秒 | 干净 Windows venv，安装 PyPI 依赖，启用本机 LibreOffice 和 Poppler |
| 离线 Evals | 两套环境均为 3/3，3 次入库，1 次纠错 | 全匹配 100%、技能缺口 33.3%、乱码纠错 75%。使用隔离 SQLite |
| 事实保护 | 两套环境均为 3/3 | 新增数字、技术栈、项目经历均触发保护。另有职业事实证据、旧版本引用和手工编辑单测 |
| `pip check` 与干净安装 | 两套环境均无依赖冲突，新环境从 PyPI 安装成功 | Windows Python 3.13 |
| CLI | 通过 | 干净环境 `agent.py --offline` 生成 Markdown/JSON 并入库。完整套件涵盖在线模式的模拟调用、参数兼容、失败和恢复 |
| Flask 默认启动 | 通过 | `web_app.py` 在 `127.0.0.1:8767` 启动，`/`、`/career`、`/api/demo` 均返回 HTTP 200 |
| Chromium | 通过 | 连接实际 Flask 子进程，完成引导、虚构档案、找岗、匹配证据、收藏、投递、事实引用、简历修改、比较、恢复、导出、成长、反馈和应用重启。另实测 TXT/Markdown 上传、草稿刷新、明确确认与手工 JD 待验证状态。未观察到 JS 错误 |
| DOCX/PDF 保真 | 通过 | 测试调用真实 LibreOffice 和 Poppler，覆盖自建照片、表格、分栏、可提取文字，以及文字层缺失或失真拦截 |
| SQLite 备份与恢复 | 通过 | 旧岗位库迁移、收藏和投递重开验证；另对 Chromium 会话的合成档案、岗位和简历三个数据库执行独立备份与恢复，完整性检查均为 `ok`，SQL 导出一致 |

## 7. 分级问题与发布门槛

| 优先级 | 问题 | 处置 |
| --- | --- | --- |
| P0 | 尚无项目许可证 | 所有者确认许可种类及授权范围，再添加项目许可证后发布 |
| P0 | 既有招聘文本的分发权尚未确认 | 确认可以发放原有摘要，或保留读取能力并使用原创合成发行样本。历史中已存在的摘要另由所有者核对，审查保留所有内容及历史 |
| P1 | Windows 安装口径不够明确，日志和部分缓存未排除 | 本轮已补齐中英文 Windows 入门与忽略规则，通过实际干净安装、启动与路径探针验证 |
| P1 | 默认本机单用户，数据库、报告、备份含可读资料 | 文档明确本机部署及备份边界。面向公众托管前增加认证、隔离和上传安全设计 |
| P1 | 全新安装当前只验证 Windows 3.13，现场第三方工具版本可能不同 | 推荐 Python 3.12 或 3.13。首次对外公布跨平台兼容性时补对应新环境、系统字体和转换工具测试 |
| P2 | 依赖范围允许传递版本变化；线上样本和离线 Evals 的覆盖有限 | 后续引入版本约束、公告巡检及带人工标注的扩展评测，报告岗位匹配和事实审核指标 |

等待所有者决定项目许可证与历史招聘摘要的分发范围，并审批最终暂存和发布。当前 HEAD 仍为 `7ddc30d`，没有提交、推送、发布标签、GitHub Release 或新增许可证。

## 附录 · 原始 93 个文件

`M` 为原有已跟踪修改，`A` 在此表指未跟踪的 V1.0 候选文件。

| 文件 | Git | 类别 | 处置 |
| --- | --- | --- | --- |
| `.gitignore` | M | A | 源代码、前端或发行配置 |
| `README.en.md` | A | B | 开发文档或测试 |
| `README.md` | M | B | 开发文档或测试 |
| `agent.py` | M | A | 源代码、前端或发行配置 |
| `app/__init__.py` | A | A | 源代码、前端或发行配置 |
| `app/agent/__init__.py` | A | A | 源代码、前端或发行配置 |
| `app/agent/checkpoint.py` | A | A | 源代码、前端或发行配置 |
| `app/agent/graph.py` | A | A | 源代码、前端或发行配置 |
| `app/agent/nodes.py` | A | A | 源代码、前端或发行配置 |
| `app/agent/state.py` | A | A | 源代码、前端或发行配置 |
| `app/career/__init__.py` | A | A | 源代码、前端或发行配置 |
| `app/career/demo.py` | A | A | 源代码、前端或发行配置 |
| `app/career/discovery.py` | A | A | 源代码、前端或发行配置 |
| `app/career/matching.py` | A | A | 源代码、前端或发行配置 |
| `app/career/v1.py` | A | A | 源代码、前端或发行配置 |
| `app/career_routes.py` | A | A | 源代码、前端或发行配置 |
| `app/career_state.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_intelligence/__init__.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_intelligence/fidelity.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_intelligence/generation.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_intelligence/growth.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_intelligence/routes.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_intelligence/storage.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_profile/__init__.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_profile/extractor.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_profile/importers.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_profile/models.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_profile/multi_source.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_profile/repository.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_profile/routes.py` | A | A | 源代码、前端或发行配置 |
| `app/resume_profile/workspace.py` | A | A | 源代码、前端或发行配置 |
| `docs/assets/v1-walkthrough.gif` | A | C | 自建格式夹具或虚构演示 |
| `docs/p0-1-development.md` | A | B | 开发文档或测试 |
| `docs/p0-2-development.md` | A | B | 开发文档或测试 |
| `docs/p0-3-development.md` | A | B | 开发文档或测试 |
| `docs/p0-4-bc-development.md` | A | B | 开发文档或测试 |
| `docs/p0-4-de-development.md` | A | B | 开发文档或测试 |
| `docs/p0-4-phase-b-design.md` | A | B | 开发文档或测试 |
| `docs/p0-4-resume-intelligence-plan.md` | A | B | 开发文档或测试 |
| `docs/release-v1.0.md` | A | B | 开发文档或测试 |
| `jd_sources.py` | M | A | 源代码、前端或发行配置 |
| `job_discovery.py` | M | A | 源代码、前端或发行配置 |
| `job_recommendations.py` | M | A | 源代码、前端或发行配置 |
| `knowledge/career_learning.json` | A | A | 本机规则、原创案例或资料索引 |
| `knowledge/resume_role_examples.json` | A | A | 本机规则、原创案例或资料索引 |
| `knowledge/resume_writing_rules.md` | A | A | 本机规则、原创案例或资料索引 |
| `report_features.py` | M | A | 源代码、前端或发行配置 |
| `requirements.txt` | M | A | 源代码、前端或发行配置 |
| `resume_diff.py` | A | A | 源代码、前端或发行配置 |
| `resume_review.py` | M | A | 源代码、前端或发行配置 |
| `skill_evidence.py` | A | A | 源代码、前端或发行配置 |
| `tests/__init__.py` | A | B | 开发文档或测试 |
| `tests/fixtures/de_fidelity/build_samples.py` | A | B | 开发文档或测试 |
| `tests/fixtures/de_fidelity/formatted-resume.docx` | A | C | 自建格式夹具或虚构演示 |
| `tests/fixtures/de_fidelity/image-only-resume.pdf` | A | C | 自建格式夹具或虚构演示 |
| `tests/fixtures/de_fidelity/photo-columns-table.pdf` | A | C | 自建格式夹具或虚构演示 |
| `tests/job_match_ui.test.cjs` | A | B | 开发文档或测试 |
| `tests/test_bc_career_routes.py` | A | B | 开发文档或测试 |
| `tests/test_bc_importers.py` | A | B | 开发文档或测试 |
| `tests/test_bc_matching.py` | A | B | 开发文档或测试 |
| `tests/test_bc_profile_repository.py` | A | B | 开发文档或测试 |
| `tests/test_de_fidelity.py` | A | B | 开发文档或测试 |
| `tests/test_de_generation.py` | A | B | 开发文档或测试 |
| `tests/test_de_growth.py` | A | B | 开发文档或测试 |
| `tests/test_de_routes.py` | A | B | 开发文档或测试 |
| `tests/test_graph_recovery.py` | A | B | 开发文档或测试 |
| `tests/test_graph_workflow.py` | A | B | 开发文档或测试 |
| `tests/test_job_conditions_p02.py` | A | B | 开发文档或测试 |
| `tests/test_job_match_ui_p02.py` | A | B | 开发文档或测试 |
| `tests/test_job_sources_p02.py` | A | B | 开发文档或测试 |
| `tests/test_master_resume_p04a.py` | A | B | 开发文档或测试 |
| `tests/test_master_resume_p04aplus.py` | A | B | 开发文档或测试 |
| `tests/test_resume_targeted_p03.py` | A | B | 开发文档或测试 |
| `tests/test_skill_evidence.py` | A | B | 开发文档或测试 |
| `tests/test_v1_release.py` | A | B | 开发文档或测试 |
| `web/app.js` | M | A | 源代码、前端或发行配置 |
| `web/career-activity.html` | A | A | 源代码、前端或发行配置 |
| `web/career-activity.js` | A | A | 源代码、前端或发行配置 |
| `web/career-growth.js` | A | A | 源代码、前端或发行配置 |
| `web/career-v1.js` | A | A | 源代码、前端或发行配置 |
| `web/career.css` | A | A | 源代码、前端或发行配置 |
| `web/career.html` | A | A | 源代码、前端或发行配置 |
| `web/career.js` | A | A | 源代码、前端或发行配置 |
| `web/index.html` | M | A | 源代码、前端或发行配置 |
| `web/profile.css` | A | A | 源代码、前端或发行配置 |
| `web/profile.html` | A | A | 源代码、前端或发行配置 |
| `web/profile.js` | A | A | 源代码、前端或发行配置 |
| `web/resume-review.js` | A | A | 源代码、前端或发行配置 |
| `web/style.css` | M | A | 源代码、前端或发行配置 |
| `web/tailored-resume.css` | A | A | 源代码、前端或发行配置 |
| `web/tailored-resume.html` | A | A | 源代码、前端或发行配置 |
| `web/tailored-resume.js` | A | A | 源代码、前端或发行配置 |
| `web_app.py` | M | A | 源代码、前端或发行配置 |
