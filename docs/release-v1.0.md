# Job Gap Agent V1.0 发布候选（历史记录）

[当前 V2.1 发布说明](release-v2.1.0.md) · [现行源码许可](../LICENSE)

## 新功能

| 功能 | 变化 |
| --- | --- |
| 首次使用 | 四步引导从导入、核对到搜岗、生成简历。跳过和完成状态按浏览器保存。已有事实的真实档案不显示首次引导。 |
| 虚构演示 | 在本机独立目录体验档案、离线岗位样本、收藏、投递记录、简历版本和成长。退出后回到真实工作区。演示岗位正文明示虚构，原始链接为空。 |
| 匹配解释 | 复用技能、项目、硬条件、JD 和缺口证据，增加同源的工作与实习证据区。相关、声明和已展示实践使用原证据等级。 |
| 投递进度 | 可从有岗位版本的卡片加入记录，也可手动新增。支持公司、岗位、时间、备注、状态筛选和状态历史。 |
| 简历历史 | 复用 DE 版本、比较与恢复，历史列表标明已有变化的档案引用。生成、审核和恢复仍保存相互独立的岗位版本。 |
| 反馈 | Bug、建议和体验可保存到本机、查看并删除。错误详情为手动填写。GitHub 入口需主动确认，打开时不会带上反馈正文或任何附件。 |

## 数据与兼容

原业务库、个人档案结构和简历版本表继续使用。岗位库增量增加 `career_applications` 和 `career_feedback`。投递状态历史保存在投递记录的 JSON 列，岗位关联使用已有快照键。浏览器的位置、引导状态和演示切换与真实档案的内容是独立的。演示使用单独的档案、岗位和简历库，测试可分别重启和检查三者。

备份时先停止本机 Flask，再将 `private/` 和需要保留的 CLI 报告、检查点文件复制到本机备份目录。真实工作区与演示目录可以分别备份。恢复前应保存现有副本，在临时目录用 SQLite 的 `PRAGMA integrity_check` 核对备份，停止应用后恢复所需数据库。正式验收使用独立测试库演练 SQLite 备份、完整性检查和重启读取。

## 运行和现有边界

Windows、macOS 和 Linux 启动步骤见 [中文 README](../README.md) 与 [English README](../README.en.md)。保真模式需要本机 LibreOffice 和 Poppler，复杂或扫描 PDF 会按实际校验结果处理。 [DOCX/PDF 保真实测](p0-4-de-development.md)

Legacy 体检中用户主动提交简历文字时沿用 DeepSeek 配置。演示、成长、独立简历生成和本地反馈无需外部模型。保真测试文档和产品演示使用合成资料。V2.1 发行快照使用原创合成招聘样本。 [现行数据边界](DATA-SOURCES.md) [系统架构](architecture-v1.0.md)

## 质量门槛与结果

- 完整 unittest 209 项通过，新增 5 项，0 失败、0 跳过。既有离线 Evals 和事实保护各 3/3。CLI 离线流程成功生成报告并写入隔离 SQLite。
- Chromium 连接由 Windows 子进程启动的本机 Flask。以空白浏览器和空库验证引导、虚构档案、来源、找岗、收藏、投递状态、缺口、简历编辑和恢复、DOCX/PDF、反馈、退出和真正重启。既有 BC、DE 浏览器流程分别回归通过。
- 实网抽检重新读取一条百度招聘详情。腾讯官方接口返回两条有匹配依据的岗位，另有两条待验证。该抽检使用模拟档案。
- 保真导出使用真实 LibreOffice 和 Poppler。Word 与保真 PDF 的样本用例通过，样式变化或没有文字层的 PDF 保真校验会拦截。
- Python 环境的 `pip check` 通过。对 56 个已安装的 PyPI 包及版本发起 OSV 查询，本次响应没有匹配到公告。依赖许可证按安装元数据记录，发布不包含 LibreOffice、Poppler 或整个虚拟环境。 [OSV 查询说明](https://google.github.io/osv.dev/post-v1-querybatch/)
- 候选文件扫描只出现三份自建 DOCX/PDF 测试样本。当前文件和历史文本扫描未匹配到常见密钥特征，未发现拟提交的私有数据库路径。启动脚本及原测试文件按哈希抽查与基线一致。
- V1.0 审核发生在正式授权前。V2.1 的正式授权见现行许可证。 [GitHub 仓库许可证说明](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)

[虚构档案演示 GIF](assets/v1-walkthrough.gif)
