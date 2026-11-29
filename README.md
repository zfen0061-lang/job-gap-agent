# Job Gap Agent V2.1

[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-397664)](LICENSE)

[English README](README.en.md) · [系统架构与 LangGraph 流程图](docs/architecture-v1.0.md) · [V2.1 发布说明](docs/release-v2.1.0.md)

![Job Gap Agent 虚构资料演示](docs/assets/v1-walkthrough.gif)

Job Gap Agent 是一个基于大语言模型的 AI 求职辅助工具，帮助用户整理职业经历、发现岗位、分析能力缺口、定制简历和追踪求职进度。项目采用源码可见的非商业授权。

技术栈采用 Python、Flask、原生 JavaScript、LangGraph、Pydantic、SQLite 和可选 DeepSeek 与 Playwright。

已经选好岗位时，可以用一条官网详情链接和自己的简历生成单岗位投递前体检。探索岗位方向时，也可输入关键词，从招聘官网筛选最多 10 个单岗详情页。两种模式均生成 Markdown 和 JSON 报告。可以先查看[离线样例报告](examples/离线样例报告.md)。

报告还可以逐句给出简历修改建议、核对岗位硬条件，并用同一批 JD 对比修改前后的简历。

## 快速运行

建议安装 64 位 Python 3.12 或 3.13。Windows 上使用 [Python 官方安装程序](https://www.python.org/downloads/windows/)，启用添加到 PATH 的选项，安装后重新打开 PowerShell。下面的克隆命令需要 Git，也可以在 GitHub 选择 **Code → Download ZIP**，解压后直接进入解压目录。先运行离线样例，确认环境可用。

```powershell
git clone https://github.com/zfen0061-lang/job-gap-agent.git
cd job-gap-agent
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe agent.py --offline
```

在 macOS 或 Linux 上，进入项目目录后运行：

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python agent.py --offline
```

离线演示用一条模拟 JD、两版模拟简历和一份模拟候选人资料，展示逐句建议、硬条件、前后对比及一次格式纠错。正常输出为 **33.3%**，包含 RAG、Agent Workflow 两项缺口。结果保存在 `reports/report.md` 和 `reports/report.json`，并追加到 `reports/career_analysis.sqlite3`。

## 本地网页

安装依赖后，在同一个项目目录启动：

```powershell
.\.venv\Scripts\python.exe web_app.py
```

在浏览器打开 `http://127.0.0.1:8767`。点击「试用离线样例」可以体验报告、逐句采纳和下载，无需 Key。使用实际岗位时，上传 PDF/TXT 或粘贴简历，读取支持的官网链接或粘贴岗位正文。核对预览文本后，点击「生成体检报告」。

首次使用可打开 `http://127.0.0.1:8767/career`，按四步引导导入资料、审核事实、找岗位并定制简历。「一键体验虚构档案」使用本机演示数据，支持查看原文、匹配、收藏、投递记录、版本和导出。退出演示后返回实际档案。演示模式无需账户或 Key。投递进度、状态历史和本地反馈可在「投递记录与反馈」查看。

让启动窗口保持打开，使用结束后在该窗口按 `Ctrl+C`。如果 `python` 找不到，先重开 PowerShell 并运行 `Get-Command python` 检查安装。如果网页无响应，查看启动窗口是否报错。如果提示 8767 已被占用，先结束自己之前启动的服务。首次使用推荐保留默认的本机访问地址。

生成体检报告后，点击「生成逐句优化建议」。每条可采纳建议附岗位原文，左侧红色删除线显示删除内容，右侧绿色显示新增内容。可逐条采纳、拒绝或撤销，只有采纳项进入定制稿。手动编辑建议时，先核对事实，再决定是否采纳。可以直接下载带文字层的单栏 PDF 或 UTF-8 TXT。

Windows 默认从系统选用可嵌入的中文字体。其他系统若需指定字体，可将 `RESUME_PDF_FONT` 设为本地的中文 TrueType 字体路径（.ttf 或 TrueType .ttc）。

网页默认监听本机。投递体检和推荐的分析请求会把预览中的简历文字和岗位正文发送给 DeepSeek，候选人资料用于本地核对。体检页不把上传文件和简历报告写入项目或 SQLite，关闭或刷新体检页后需要重新输入材料。命令行模式仍可保存报告和对比两版简历的技术覆盖率。

### 个人职业档案

从首页打开「个人职业档案」，导入一份带文字层的 PDF 或 UTF-8 TXT 简历。系统在本机按类别提取简历条目。在「查看来源原文」里核对提取文本及行号，可以逐条确认、修改和删除。修改后的事实会保留导入时的原文。关闭页面后可再次打开继续整理。

同一来源里的同名项目合为一张卡片。卡片会提示现有资料中哪些项目细节还没有明确说明。可以搜索事实、项目名和来源文件，按类别或确认状态筛选，再选择当前结果批量处理。右上角可以下载包含原文和已有修订记录的 JSON 或 TXT 档案，请在分享前检查待确认资料。清空档案、批量删除和移除来源需要输入对应的确认词。

档案独立保存在本机的 `private/master-resume.sqlite3`，文件由 Git 忽略。导入和编辑无需网络或 API Key，档案保留相关原文片段，建议使用移除了账号凭据和无关个人资料的文件副本。可以移除一个来源及关联事实，或清空档案。请在自己的本机使用此入口。当前档案用于保存与核对经历，后续步骤见 [P0-4 实施计划](docs/p0-4-resume-intelligence-plan.md)。

岗位、收藏、投递和反馈保存在 `private/career-opportunities.sqlite3`，定制简历版本及成长进度保存在 `private/career-resumes.sqlite3`。虚构演示在 `private/.v1-demo-master-resume/`，CLI 默认输出到 `reports/`。备份前先用 `Ctrl+C` 停止应用，再复制整个 `private/` 和需要保留的 `reports/`。恢复前先保留现有副本，在临时目录核对备份完整性。上述文件和备份可能含有个人资料，请保存在受控的本地目录。 [备份和恢复步骤](docs/release-v1.0.md#数据与兼容)

### 从档案找岗位

从首页点击「从档案找岗位」，选择 PDF、TXT、DOCX 或 Markdown 简历及项目资料。核对候选事实后可点击「保存并找岗位」。也可导入公开 GitHub 仓库或用自己的话补充经历。仓库证据指向固定的提交版本，只说明仓库实现，个人贡献需要本人另行陈述和确认。跨文档的项目关联在审核中选择，已建项目可管理关联历史及补充问题。

搜索从已确认事实识别多个求职方向，可选城市、行业、岗位类型、毕业届次、出勤和薪资等偏好。自动查找最多显示 10 个已验证、有匹配证据的结果。职位链接、匹配依据、硬性条件、缺口和来源核验时间可展开查看。网站无法核验或已失效的职位单独显示。找到目标后也可用链接、JD 原文或岗位说明文档进行核对。岗位查找会访问公开招聘来源，只发送固定方向和公开技术词，匹配在本机执行。收藏与岗位快照本机保存。 [BC 实现与使用边界](docs/p0-4-bc-development.md)

企业资源库按行业、企业类别及招聘地区选择有限批次。入口来源分为 S、A、B，职位卡片另外显示职位核验状态。学历、院校、届次、专业和工作年限以具体 JD 为依据。资料缺失会显示待确认，JD 未披露会显示未说明。 [V2.1 核验报告](docs/company-registry-v21-verification.md) · [数据来源说明](docs/DATA-SOURCES.md)

从首页或「从档案找岗位」打开「企业目录」，可分页浏览 201 家企业，按中英文名搜索，并组合筛选行业、企业类型、企业分组、来源等级和核验状态。来源等级筛选使用企业的最高已核验等级。待验证企业仍可查看，招聘入口仅在核验后提供链接。V2.1 启用 151 家，37 家入口待确认，13 家暂未找到官方入口。S/A/B 为 1/142/8，共 174 个去重主机名。

MiniMax、小鹏等依赖浏览器渲染的公开招聘页需要可选浏览器环境。在项目目录执行下列命令。电脑已有 Chrome 时，安装依赖后可直接使用；无 Chrome 时安装 Playwright 自带的 Chromium。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-browser.txt
.\.venv\Scripts\python.exe -m playwright install chromium --only-shell
```

读取器只打开已核验企业的公开职位页面。遇到登录、验证码、加载超时或无法核对正文时，页面会保留原始链接和失败原因。海柔等可以直接读取 HTML 的来源无需浏览器依赖。

### 岗位专属简历与求职提升

从「从档案找岗位」的任意有正文的岗位卡片选择「定制这个岗位的简历」。使用已确认的档案生成整份简历，核对岗位依据和事实原文，逐条采纳、拒绝或编辑后保存。可以比较、恢复并导出独立版本。需要保留照片和原版式时上传 Word 或 PDF 原稿，选择「保留原版式」。保真导出使用 LibreOffice 和 Poppler。格式不兼容时会给出原因，也可以明确选择标准排版。

同页可分析技能和项目证据、检索有出处的学习资料、追踪实践步骤。完成实际项目后，可以提交本人证据到档案审核。 [DE 运行与保真验收](docs/p0-4-de-development.md)

### 按简历找岗位与改写

网页可仅上传简历，填写可选候选人资料，点击「按简历找岗位」。搜索请求只发送预定义岗位方向和技术关键词，分析阶段才使用简历正文。程序保留腾讯招聘公开列表和详情 JSON、百度招聘官方页面的内嵌岗位数据，公开搜索从已核验的企业资源库分组选择域名。实际只纳入有正文的单岗详情，默认最多 10 条。

先按公开硬条件排序，再比较技术证据覆盖率。有明确冲突的职位归入单独的折叠区，条件待确认最多 3 星。打开一条推荐可以查看证据、缺口和改写建议。

报告区分技能自述、实际实践、相关经历和未找到证据。技能、自述和实际操作需要与引用原文相符，纯关键词提及不计作技术经历。岗位明确要求实践时，仅有技能自述最多作部分覆盖。基础能力的旧评分规则、返回字段和权重继续使用。单岗报告展示学历、届次、城市、出勤和实习时长的状态，资料缺失或原文条件不明确时标为待确认。

岗位来源由程序记录。网页用服务端签名确认抓取的链接和正文是否与分析输入一致。修改岗位标题或正文会显示「抓取后由用户编辑」，直接粘贴则显示「用户提供的岗位正文」。官网搜索返回的职位仍需在投递前复查在招状态。

已直连并实测的来源包括腾讯公开招聘 JSON，以及百度官网页面随正文返回的结构化数据。京东、蚂蚁、哔哩哔哩等仍通过公开搜索访问职位详情，避免把需要会话或正文不可读的接口算成已接通。公开搜索覆盖的配置表见 `job_discovery.py`。

粘贴单个第三方招聘链接时，只读取该条公开详情。遇到登录限制或正文不可读，可使用手工粘贴 JD。

每轮逐句核对最多查看 16 句。程序将岗位依据绑定到当前分析和原简历，保留岗位证据不足的原句，并拒绝未通过事实保护的改写。修改上传的原简历后，需要重新生成报告。内置离线样例可直接体验逐句建议、采纳和导出。

## 搜索真实岗位

将 `.env.example` 复制为项目根目录的 `.env`，填入自己的 `DEEPSEEK_API_KEY`。当前终端显式设置的同名环境变量优先于 `.env`。本地 `.env` 已被 Git 忽略。

配置后重新启动网页。请勿把 Key 粘贴到 GitHub Issues、截图、简历或反馈正文。演示、档案编辑和使用已有岗位正文生成专属简历无需配置 Key。

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# 在本地编辑 .env 并填入自己的 Key 后运行。
.\.venv\Scripts\python.exe agent.py --target 'AI Agent 应用研发实习'
```

上面的命令会检索真实岗位，并用内置模拟简历生成报告。分析自己的简历时，把文件放在 `private/`，再指定路径：

```powershell
.\.venv\Scripts\python.exe agent.py --target 'AI Agent 应用研发实习' --resume 'private/resume.txt'
```

需要临时使用另一把 Key 时，可以在 PowerShell 7.2 及以上运行 `$env:DEEPSEEK_API_KEY = Read-Host -Prompt 'DeepSeek API Key' -MaskInput`，仅影响当前终端及其启动的脚本。

`--resume` 接受 UTF-8 TXT 或带文字层的 PDF。想只发送技能与项目描述时，可以使用删去联系方式的 TXT。分析请求会把简历文字和 JD 发送给 DeepSeek，搜索请求只包含岗位关键词。省略 `--resume` 时使用脚本内的模拟简历。

在线模式默认从百度、字节跳动和腾讯的招聘官网筛选最多 10 个单岗详情页。程序利用搜索返回的正文，无有效正文时尝试 Fetch，再按链接和正文去重。搜索、网页读取和模型分析使用同一个 DeepSeek Key。检索数不足时按实际样本生成报告，并标明数量。筛选后的岗位保存为 `reports/jd_snapshot.json`，可用 `--jobs-file` 重新分析。职位是否继续招聘以官网为准。模型默认为 `deepseek-flash`，可以用 `DEEPSEEK_MODEL` 调整。 [DeepSeek Search & Fetch 文档](https://api-docs.deepseek.com/guides/search/) · [DeepSeek JSON Output 文档](https://api-docs.deepseek.com/guides/json_mode/)

## 体检一个具体岗位

在终端设置官方职位网址，然后运行。候选人资料可选，用于核对毕业届次、学历、到岗城市、每周出勤和实习时长。

```powershell
$jobUrl = Read-Host '粘贴岗位详情链接'
.\.venv\Scripts\python.exe agent.py --job-url $jobUrl --resume private/resume.pdf --profile private/profile.json --out-dir reports/healthcheck
```

链接模式接受可公开访问的单岗详情。部分已接入的官网可在直接读取失败后查找同一链接的搜索结果。遇到登录限制或正文不可读时，将 JD 正文复制到 UTF-8 TXT：

```powershell
.\.venv\Scripts\python.exe agent.py --jd-file 'private/目标岗位.txt' --resume private/resume.pdf --out-dir reports/healthcheck
```

打开 `report.md`，先检查公开硬条件，再看 ATS 关键词文字检查、逐句修改建议和证据。关键词检查只使用有 JD 原文依据的技能词和内置别名。某个词出现在简历里时，技术经历的覆盖状态仍按证据判断。单岗位模式同样支持 `--compare-resume`，沿用同一组技能评价新版简历。

## 核对硬条件与对比两版简历

将 [候选人资料模板](candidate_profile.example.json) 复制到 `private/profile.json` 并按自己情况填写。字段均可省略。学历值使用 `associate`、`bachelor`、`master` 或 `doctor`，毕业届次使用四位年份，地点使用城市名称数组，到岗天数和实习月数使用整数。如果填写的是至少能实习的月数，设置 `"months_at_least": true`。资料只在本地用于和 JD 硬条件比对。

```powershell
.\.venv\Scripts\python.exe agent.py --jobs-file reports/jd_snapshot.json `
    --profile private/profile.json --resume private/before.txt `
    --compare-resume private/after.txt --out-dir reports/compare
```

也可以把 `--jobs-file` 换成 `--target`，首次搜索取得的同一批 JD 会同时用于两版简历。报告按岗位展示已核对、待确认和不符合的硬条件，以及对应原文。技术覆盖率不计入这些条件。对比沿用初次提取的技能、权重和评分规则，展示覆盖率差和发生变化的证据。省略 `--compare-resume` 时生成普通报告。

修改建议引用已有简历句子及其对应 JD。程序会用原有事实改写措辞，例如把一串工具写成有明确分类的技能描述，并保留「熟悉」「了解」等原有程度。只有实际发生措辞变化时才显示建议写法。采纳建议后，可以用新版简历重跑对比。

## 用本地岗位样本分析

```powershell
.\.venv\Scripts\python.exe agent.py --jobs-file sample_jobs.json --resume private/resume.txt
```

`sample_jobs.json` 内含 10 条原创合成岗位。样本标题带 `SYNTHETIC`，网址使用不可投递的保留域名，用于练习批量分析。实际投递请使用自己的本地 JD 文件，其中每条有 `title`、`text`、`url` 三个字段。默认模型分析须配置 DeepSeek。无需 Key 的体验可运行 `agent.py --offline`。

如需只用模拟 JD 与真实模型测试，设置 Key 后运行 `agent.py` 即可。

### 本地岗位文件

真实岗位可用 `--target` 或 `--job-url` 获取。已下载且允许在本地使用的 JD 可交给 `--jobs-file`。 [数据来源与公开范围](docs/DATA-SOURCES.md)

## 匹配度口径

- 必需技能权重为 2，加分技能权重为 1。简历证据完整、部分覆盖、未体现时分别计 100%、50%、0%。先计算各岗位的技术要求覆盖率，再对岗位等权平均。
- 每项技能的 JD 依据来自按序编号的原文片段。模型选择编号，程序取回原文。完整或部分覆盖也必须提供可在简历中找到的短句。匹配深度由模型判断。
- 薪资只记岗位实际披露的金额。学历、实习时长和地点条件以岗位来源为准。覆盖率反映所选样本与简历表述的贴合程度。
- JSON 结构或证据校验失败时，将错误摘要追加到提示词，最多请求三次。认证、网络或账户错误直接显示。

## LangGraph 工作流与恢复

`--target`、`--job-url` 和 `--jobs-file` 共用一张 LangGraph 工作流。目标模式沿用原来的搜索，指定链接只读取一条岗位，本地文件模式读取已有 JD。证据校验通过后才生成报告。格式或引用校验失败会走纠错节点，整个任务最多发出三次模型请求，包含同一任务中的 `--compare-resume` 请求。认证、网络及输入错误直接返回。

已有参数和输出格式继续使用。默认检查点在内存中，命令结束后不保留。需要跨进程恢复时，运行前加上唯一的 `--thread-id`，恢复时使用同一命令与 `--resume-workflow`。例如：

```powershell
python -B agent.py --jobs-file sample_jobs.json --resume private/resume.txt `
    --out-dir reports/agent-check --thread-id agent-check-01

python -B agent.py --jobs-file sample_jobs.json --resume private/resume.txt `
    --out-dir reports/agent-check --thread-id agent-check-01 --resume-workflow
```

检查点默认写在输出目录的 `job_gap_checkpoints.sqlite3`，可通过 `--checkpoint-db` 指定其他本地路径。它与 `career_analysis.sqlite3` 独立。相同任务恢复时会校验输入指纹，复用有完成记录的模型响应，并跳过已完成的历史写入和报告发布。若进程在请求发出后、完成记录写入前退出，恢复会明确提示结果未知，避免自动重发可能已经计费的请求。终态失败需用新的任务 ID 重新运行。

检查点包含任务进度、岗位快照和恢复所需的结构化模型结果。模型客户端、Key、完整简历、候选人资料、原始提示和模型原始响应不作为检查点状态写入。可定位的简历引用使用原文位置引用，旧格式的短引用可能保留。检查点未加密，应存放在受控的本地目录。启用 LangGraph 不会将简历发送给 LangSmith。实际模型分析仍按原有流程调用 DeepSeek。

```powershell
python -B -m unittest -v tests.test_graph_workflow tests.test_graph_recovery
```

这组测试在本地运行真正的 LangGraph 和 SQLite Checkpointer，岗位数据源和模型使用替身，无需 API Key。

## 本地验证

```powershell
.\.venv\Scripts\python.exe evals.py
.\.venv\Scripts\python.exe -B -m unittest discover -v
```

Evals 使用固定响应走同一套分析、证据校验和 SQLite 入库流程，无需 DeepSeek Key。

GitHub Actions 的 `Project quality` 工作流在 PR 和提交到 `main` 时运行单元测试与离线 Evals，测试数据库写入 Runner 的临时目录。

| 用例 | 匹配度 | 判断 | 重试次数 |
| --- | ---: | --- | ---: |
| 完美匹配 | 100.0% | 无技能缺口 | 0 |
| 技能缺口 | 33.3% | 缺少 Agent Workflow、RAG 的简历证据 | 0 |
| 乱码后纠错 | 75.0% | pytest 仅部分覆盖 | 1 |

预期汇总为 `一共处理 3 条，成功入库 3 条，触发重试 1 次。` 重试次数从第二次请求开始计。用例失败会在终端列出原因并以非零退出，其他用例继续执行。这些用例验证流程和预期行为，实际模型的判断质量需要用真实响应另行评估。

此外，事实校验 Evals 会故意注入简历原文里没有的数字、技术栈和项目经历，验证三类虚构证据都会触发纠错。

### 使用真实 DeepSeek 响应评估

在已配置 `DEEPSEEK_API_KEY` 的终端运行：

```powershell
.\.venv\Scripts\python.exe evals.py --live
```

三个用例都使用 DeepSeek 返回的 JSON 做评估。第三个用例会先在本地注入一条无效响应，验证错误原因确实进入下一次请求，再由 DeepSeek 返回纠错结果。仅通过评估的报告才写入 `reports/career_evals_live.sqlite3`。

### 真实岗位批量评估

```powershell
.\.venv\Scripts\python.exe -B live_job_evals.py
```

逐条调用 Fetch 读取 `examples/live_jobs.json` 中的官网岗位，再用模拟候选人和真实模型生成报告。检查岗位指定术语是否出现在原文、分析引用是否保留该术语，以及有明确标注的届次冲突能否识别。输出每条岗位的通过、未通过与抓取失败原因，默认写入 `reports/live-job-evals.json`。官网变动可能导致样本失败，此评估覆盖预先列明的检查项。

## SQLite 历史记录

`career_analysis` 表保存岗位、来源、JD 条数、匹配度、模型请求次数和完整的 `report_json`。完整 JSON 包含技能依据、差距分析和来源链接。每次成功执行追加一条记录，校验失败的响应不会写入。

普通分析和 Evals 默认分别保存到 `reports/career_analysis.sqlite3` 和 `reports/career_evals.sqlite3`。两个脚本均支持 `--db` 指定保存位置。重复运行会保留每次的历史，Evals 汇总只统计当次运行。

数据库与 Git 忽略规则已经配置。用于真实分析的简历可以放在被忽略的 `private/` 目录。API Key 可从本地 `.env` 或本机环境变量读取。

## 已知限制

企业入口核验和每条 JD 的核验独立进行。岗位是否在招以招聘网站为准。页面访问受限或未返回可靠正文时，应用保留原始链接并允许粘贴 JD。项目不代用户提交申请。复杂排版或没有文字层的扫描 PDF 可能需要可编辑 Word 原稿。

完整测试需要 Node.js 运行前端测试，以及 LibreOffice 和 Poppler 的 `pdftoppm` 运行保真验证。Windows 可用 `Get-Command node,pdftoppm` 检查路径，并用 `RESUME_SOFFICE` 指定 LibreOffice 可执行文件。 [导出和验证](docs/p0-4-de-development.md)

## 许可证与商业授权

本项目是 Source Available，源码按 PolyForm Noncommercial License 1.0.0 提供。该许可证属于非商业源码许可。超出其许可范围的商业 SaaS、商业部署、集成及二次开发需要另行授权。第三方依赖继续适用各自的许可。 [完整许可证](LICENSE) · [商业授权](docs/COMMERCIAL-LICENSING.md) · [第三方依赖](docs/THIRD-PARTY-LICENSES.md) · [项目标识](docs/TRADEMARKS.md)
