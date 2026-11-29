# P0-1 LangGraph 开发记录

基线为正式仓库 `main` 的 `7ddc30d`。开发前工作区干净，原 49 项 unittest 全部通过。开发环境使用仓库外独立的 `work/p0-1-langgraph-env`（Python 3.13.16）。保留五个原直接依赖的约束与本机已验证版本，新增 `langgraph==1.2.24` 与 `langgraph-checkpoint-sqlite==3.1.3`。安装验证和 `pip check` 均通过。依赖支持的最低 Python 版本以包声明为准，本轮未在 Python 3.10 或远端 GitHub Actions 执行新分支测试。

## 实施记录

| 工作 | 涉及文件 | 验证 |
| --- | --- | --- |
| 定义 State、搭建图 | `app/__init__.py`、`app/agent/__init__.py`、`state.py`、`graph.py` | 检查差异，运行实际编译图和模拟岗位 |
| 接入三种岗位入口 | `agent.py`、`nodes.py` | 分别验证目标搜索、指定链接、本地岗位文件，本地文件模式没有调用搜索或抓取 |
| 复用业务逻辑与条件纠错 | `agent.py`、`nodes.py` | 共享单次 JSON 解析、原文证据校验、纠错消息和三次总预算，旧核心测试通过 |
| 恢复与防重复 | `checkpoint.py`、`graph.py`、`test_graph_recovery.py` | 文件型 SQLite 检查点、任务锁、已完成操作回执及真实进程退出后恢复测试 |
| 最终回归与使用说明 | `tests/`、`README.md`、`requirements.txt` | 49 项原测试、22 项新增测试、离线 Evals 和 Web 兼容性检查通过 |

## 验证命令

在仓库根目录运行。使用安装过 `requirements.txt` 的 Python。

```powershell
python -m pip install -r requirements.txt
python -m pip check
python -B -m unittest discover -v
python -B -m unittest -v tests.test_graph_workflow tests.test_graph_recovery
python -B evals.py --db reports/p0-1-evals.sqlite3
python -B agent.py --offline --out-dir reports/p0-1-offline
node --check web/app.js
```

离线 Evals 的三条流程用例成功入库三条，触发一次纠错。另三条事实引用用例通过。原有六项 Flask 测试独立复跑通过。真实 LangGraph、SQLite、CLI 运行过程中，仓库岗位读取器与模型在测试中使用替身。

## 实际运行摘录

```text
normal: status=completed model_calls=1 corrections=0 score=33.3 report=True
corrected: status=completed model_calls=2 corrections=1 score=33.3 report=True
failed: status=failed model_calls=3 corrections=2 score=- report=False
error: 3 次输出都未通过校验。最后错误：(): Invalid JSON: expected value at line 1 column 1
before_close: status=paused model_calls=1 search_calls=1
after_reopen: status=completed new_model_calls=0 total_search_calls=1 score=33.3
```

单独做了两次 Python 进程执行。在第一个进程写完模型回执、JD Analysis 尚未返回给图时强制退出。在第二个进程复用回执完成报告。

```text
process_1 pid=46928 receipt_committed=True model_calls=1
process_2 pid=48904 status=completed new_model_calls=0 new_search_calls=0 score=33.3
```

CLI 的完成后恢复测试使用同一 `thread_id` 二次运行。含简历对照共两次模型调用，`save_analysis()` 和报告写入各一次，业务库仅一行。独立检查点数据库只接收执行进度、岗位和结构化模型回执。相同线程的同时执行会被拒绝，其他线程仍可运行。

## 剩余边界

- 真实网站和 DeepSeek 不在本轮模拟回归范围内。此前体检里的岗位来源、硬条件语义和简历改写问题留给已规划的阶段。
- 外部调用或数据库写入与执行回执之间没有跨系统原子事务。强退且没有完成回执时，恢复明确停止，需核对是否已经执行。普通完成的回执可恢复且防重复。
- 检查点是本机未加密文件，可能含短证据与岗位正文。生产托管、留存与清理策略仍待后续规划。测试未开始 MCP、RAG 或前端功能。
