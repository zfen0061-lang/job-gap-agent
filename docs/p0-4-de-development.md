# DE 岗位简历与求职提升

从 `/career` 的岗位卡片进入 `/career/resumes`。岗位由本机保存的 JD 版本定位，同一档案可为不同岗位生成独立简历。现有 BC、CLI、旧简历逐句审核和 LangGraph 流程继续使用原接口。

## 生成、审核和版本

LangGraph 在本机完成岗位解析、事实检索、经历排序、文字整理和证据审查。岗位不是可信的用户事实来源。项目、技能和简介来自已确认的档案，按岗位相关性排序。实际有依据时采用 STAR、PAR、XYZ 或行动优先的表达。生成默认使用确定性逻辑，简历、档案和原稿不经过外部模型。

用户可以展开 JD、事实 ID、原文出处和双栏差异。逐条采纳、拒绝或编辑后保存为新版本。手动编辑如果改动了技术、数字、时间或贡献范围，需要先在档案中核实。恢复旧版会新建一个版本。档案引用被改动、删除或撤销确认时，相关旧简历可比较，导出需用最新事实重新生成。版本库默认位于 `private/career-resumes.sqlite3`。

## 保真导出

标准排版和保留原版式是两个明确的选项。原版式模式需要能唯一定位审核后的改动文字。Word 路线只修改副本内部的文字节点，保留原文档的样式、字体、字号、颜色、页眉、图像、表格和分栏。PDF 路线先确认文字层，再尝试转换为 Word，检查转换前后的文字、图片和布局，之后才施加修改和再次验证。新增段落超出原模板能确认的文字槽，或版式、内容校验失败时，提示上传 Word 源文件或选择标准排版。原文件不会被写回。

LibreOffice 使用隔离配置及工作目录，以无界面模式运行。Poppler 用于将输出样式渲染为图片。格式校验还检查页数、页面尺寸、文字层、字体与颜色、图像、文字边界和渲染差异。此模式需要系统已安装的 LibreOffice、Poppler，或显式指定可信本机路径。 [LibreOffice 转换参数](https://help.libreoffice.org/latest/en-US/text/shared/guide/start_parameters.html)

在本机这个工作区可复现验收。以下命令在正式仓库目录运行。

```powershell
$env:RESUME_SOFFICE = (Resolve-Path '../de-lo-extract/program-image/LibreOffice/program/soffice.com').Path
$env:RESUME_CONVERTER_TMP = (Resolve-Path '../de-lo-extract/qa-temp').Path
..\p0-1-langgraph-env\Scripts\python.exe -B -m unittest -v tests.test_de_fidelity tests.test_de_routes
..\p0-1-langgraph-env\Scripts\python.exe -B web_app.py
```

LibreOffice 26.8.3.1 来自 The Document Foundation，官方下载包校验 SHA-256 后从 MSI 解到工作区，系统安装不参与验收。Poppler 通过 PATH 中的 `pdftoppm` 调用。 `tests/fixtures/de_fidelity/` 中包含非个人资料的可重复测试样本及生成脚本。

| 真实文档样本 | 验收结果 |
| --- | --- |
| 含头像、页眉、分栏、表格和有色字体的 DOCX | LibreOffice 转换实际通过。保真 DOCX 与 PDF 保留一页、一张图像，最大可视差异约 0.0682%，改写处正常显示，原件哈希一致。 |
| 含头像、分栏、表格和文字层的 PDF | 转换成 Word 后，复转校验识别出文字不完整或阅读顺序变化，拦截下载并提示提供 Word 源文件。 |
| 单栏、有文字层的 PDF | 初次转 Word 成功，复转时正文的位置或样式改变，拦截下载并提示提供 Word 源文件。 |
| 只有图像的扫描 PDF | 缺少文字层，明确拒绝保真转换。 |

## 求职成长

成长分析区分有实践证据、有相关经历但缺实践证明、本人确认的技能缺口，以及证据不足。项目证据缺口独立显示。内置 24 条可追溯学习资料和 10 套实践项目模板，用本机技能索引检索，并以人工标注查询覆盖相关性。资料进度、项目阶段和实施步骤按 JD 版本保存。准备写回档案时，由用户确认实际完成并填写证据，系统创建 BC 的待审核草稿。

## 回归和改动范围

- 完整 unittest 204/204，较 BC 新增 32 项，0 失败、0 跳过。使用实际 LibreOffice 与 Poppler 跑过保真用例。
- 原离线 Evals 3/3，事实保护 3/3。原有测试文件和本地体验启动脚本通过哈希核对。
- Chromium 从 BC 上传路由验证生成、证据、审核、版本比较、恢复、两种标准排版下载，以及成长进度转 BC 待审核草稿。
- 主要变更为 `app/resume_intelligence/`、`app/career_state.py` 的岗位版本读取、Flask 路由注册、BC 岗位卡片入口、`web/tailored-resume.*`、`web/career-growth.js`、`knowledge/career_learning.json` 和 `tests/test_de_*.py`。原依赖文件沿用既有版本。
