# V3.3.2 Git 发布审查

- 分支为 feature/v3-career-expansion，当前 HEAD 与基线均为 794fefc232e8561b0f87487be835bbc0f08e3a43。暂存区为空，没有创建新提交。
- 远端 main 和 V2.1.0 标签经只读 Git 核验，均指向基线；查询未返回远端 feature/v3-career-expansion 分支。未执行推送、合并或 Release。
- 保留先前已修改或未跟踪的 74 个路径。本轮改动 14 个已有路径和 6 个新增路径。473 家目录、原始 JSON、许可证及启动脚本保持。通过 git diff --check。
- 对拟纳入范围的 83 个路径（27 个已跟踪，56 个未跟踪）扫描，未发现常见凭据格式、运行数据库、用户简历、日志或环境密钥文件。真实招聘原始响应留在验收目录，发布候选范围没有这些数据。
- 中英文 README、CHANGELOG 和环境配置已核对。现有合成素材、GIF 和 Social Preview 文件沿用 V3.3。未更改 GitHub 仓库外观。 [展示与元数据草稿](github-release-metadata-v33.md)
- GitHub API 核对当前 Description 为 基于 Python 和 DeepSeek 的求职技能差距分析工具。检索真实招聘 JD，对照简历生成带原文证据的匹配度报告和项目补强建议，支持 SQLite 历史记录与 Evals 评估。内置无需 API Key 的离线演示。，Topics 为 空。公开页实际使用 GitHub 托管的分享图。V3.3 的自定义封面保留在本地待发布素材。
- PolyForm Noncommercial 1.0.0 文件保持原样。未新增第三方依赖，沿用各上游许可。 [第三方许可](THIRD-PARTY-LICENSES.md)
- 完成真实招聘及公开搜索授权验收后，才满足创建最终修复提交和推送开发分支的条件。

## 本轮文件

- .env.example
- CHANGELOG.md
- README.en.md
- README.md
- agent.py
- app/career/conditions.py
- app/career/discovery.py
- app/career/matching.py
- app/career_routes.py
- jd_sources.py
- job_discovery.py
- public_recruiting.py
- web/career.html
- web/career.js
- app/career/public_search.py
- docs/v332-git-release.md
- docs/v332-live-recruiting.md
- docs/v332-testing.md
- docs/v332-verification.md
- tests/test_v332_recruiting.py

完整候选范围位于交付包的 git-file-manifest.json。已跟踪文件的 diff 统计及本地敏感路径排除检查在 logs/。
