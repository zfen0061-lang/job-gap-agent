# Job Gap Agent V2.1 - Career Intelligence & Resume Assistant

## 本次发布

- 英文或中文企业名搜索、分页和组合筛选。资源库有 201 家候选，151 家已启用，37 家招聘入口待确认，13 家暂未找到官方入口。S/A/B 为 1/142/8，共 174 个招聘主机名。
- LangGraph 支持按求职方向搜索、指定岗位链接及本地批量 JD。保持 JSON 和原文证据校验、重试预算、SQLite 检查点和恢复。
- 从 PDF、TXT、DOCX、Markdown 及公开 GitHub 资料整理职业档案。个人贡献需要本人确认。
- 最多展示 10 个有来源的匹配岗位。技术证据和学历、届次、地点、出勤等硬条件分别判断，缺失信息标明待确认。
- 生成岗位专属简历、逐条编辑、核对事实来源、比较与恢复版本，并导出 DOCX 或 PDF。保真导出使用 LibreOffice 与 Poppler 检查原版式、图片和文字层。
- 管理岗位收藏、投递进度与本地反馈。投递由用户在招聘渠道完成。

## 安装和体验

使用 Python 3.12 或 3.13，安装 `requirements.txt` 后运行 `python agent.py --offline` 或 `python web_app.py`。浏览器打开 `http://127.0.0.1:8767/career`，可通过虚构档案体验。实时分析需要按 README 配置 DeepSeek。部分动态公开岗位详情需要可选 Playwright 浏览器环境。 [安装步骤](../README.md) · [English setup](../README.en.md)

## 使用边界

企业入口等级描述来源，具体岗位可用状态以招聘官网为准。无法读取时可通过原始链接检查，或用手工粘贴的 JD 继续。已知限制包括外部招聘页面变化、扫描 PDF 缺少文字层和复杂版式转换。完整原始核验记录及真实 JD 保留在本地，发布样本均标注为 `SYNTHETIC` 或虚构演示。

本版本为 Source Available，采用 PolyForm Noncommercial License 1.0.0。 [许可证](../LICENSE) · [商业授权](COMMERCIAL-LICENSING.md) · [第三方依赖](THIRD-PARTY-LICENSES.md) · [数据来源](DATA-SOURCES.md)
