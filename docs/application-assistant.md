# 投递助手与企业拓展

## 第一次使用

1. 启动 Job Gap Agent，打开 [投递助手](http://127.0.0.1:8767/career/apply)。先用「试用示例」查看推荐、需核对和已排除三类结果。
2. 在职业档案确认简历经历，在发现岗位保存求职偏好。投递助手会据此填写关键词、城市、最低月薪和招呼语。没有依据的字段留空。可编辑本批方案，刷新后会重新从档案生成。
3. 如果只用原版 AutoCast，可以导出 JSON，先备份再在原插件导入。配置会替换筛选规则和消息模板，请检查原插件的附件、定时投递和数量设置。原版不会回传扫描结果。
4. 其他平台可粘贴职位说明来分析、保存和跟进，仍需在原平台提交。

## 连接 AutoCast

本地联动版适配 [AutoCast-Boss 1.7.45](https://github.com/gstranded/autocast-boss-assistant)，使用上游 MIT 许可。附带成品文件夹时可以跳过构建步骤。自行构建需要一份可信的该版本扩展目录，输出路径必须是新目录。

```powershell
python tools/build_autocast.py "原扩展目录" "Job-Gap-AutoCast"
```

1. Chrome 打开 `chrome://extensions`。先停止旧任务，备份原配置，暂时停用原版，打开开发者模式，选择「加载已解压的扩展程序」，选择含 manifest.json 的 Job-Gap-AutoCast 文件夹。保留该文件夹。新旧扩展的历史和设置互相独立，请先核对曾沟通过的岗位。联动版需自行更新。
2. 同一个 Chrome 中只打开一个 [投递助手](http://127.0.0.1:8767/career/apply)，不要添加查询参数。刷新该页和 BOSS 页面。登录状态由原网站管理。
3. 点击「去 BOSS 找岗位」会用第一项关键词打开搜索。可自行切换列表。在插件任务页依次点「读取方案」「扫描预览」「交给 Agent」。筛选应用于当前扫描范围，请核对平台自身的搜索地区与限制。城市和月薪以你已保存的偏好为依据。
4. 回投递助手查看匹配证据。没有正文、插件已排除、已处理或硬条件冲突的岗位不会提交。手工勾选或使用「勾选推荐」。需要跟踪的岗位可以点「加入待投递」。该操作只在本机保存。
5. 回插件点「核对并投递」，核对清单和话术，点「确认并开始沟通」才交给 AutoCast。空选、过期批次和选择变化会中止。可用原插件的暂停和停止。联动版关闭目标补量、自动发送图片简历和定时启动。平台已有招呼时插件可能跳过重复消息。请遵守招聘平台使用规则。
6. 在插件查看实际结果，确认提交后再在「投递进度」更新状态。发起沟通和正式提交简历是不同的操作。

联动通过本机页面与 Chrome 扩展消息完成。扩展保留上游访问招聘网站的权限，新增本机投递助手页面访问。回传岗位编号、标题、公司、地点、薪资、正文和筛选状态。完整简历和登录凭据不通过联动传递。确认前检查招呼语，避免自行填写不必要的个人信息。示例与手动录入不能交给插件执行。

## 企业目录与年报

- 招聘目录含 380 家已核验入口、110 家待验证和 1,439 家 [YC 招聘线索](https://github.com/yc-oss/api)。开通招聘入口不代表每个职位仍在招。YC 的团队人数、地区和远程标签来自快照，具体工作地以岗位为准。本机保存的 BOSS 岗位会按企业名称补充到目录。
- 「国内企业拓展」使用 [巨潮资讯证券简称](https://www.cninfo.com.cn/new/data/szse_stock.json)筛出 1,943 条创业板和科创板企业线索，按简称排除与原始企业库同名的公司。证券简称可能与招聘主体不同，请自行核对。该名单不计入已核验官网。
- 数据整理日期为 2026-12-18。下载 [YC hiring.json](https://yc-oss.github.io/api/companies/hiring.json) 和巨潮资讯 JSON 后，分别运行 `python tools/refresh_startups.py hiring.json` 和 `python tools/refresh_issuers.py szse_stock.json`，复核变更后重启服务。两组线索均不用于自动确认官网或在招状态。
- 89 家目录企业和国内拓展名单支持按证券代码查询[同花顺合并利润表](https://github.com/Hithink-Tech-Org/Financial-API/blob/main/docs/api/a-share/financials.md)。在[管理页](https://fuyao.aicubes.cn/admin/)取得自己的 API Key。Windows 搜索「编辑帐户的环境变量」，新建用户变量 `HITHINK_FINANCE_API_KEY` 并填入密钥，关闭并重新启动求职助手。请勿将密钥放入仓库或发到聊天。
- 仅点击「查年报」时通过 HTTPS 发送证券代码、报告期、条数和鉴权头，读取最近两期年度营业收入、研发费用和净利润。未披露的数据保留为空，额度和可查范围取决于账号。用于面试准备，不影响岗位匹配和投递顺序。

## 离线验证

安装 Playwright 与 Chromium 后，在没有其他进程占用本机 8767 端口时执行。插件测试会使用临时浏览器配置、虚构扫描数据与模拟启动接口，不会向招聘方发送消息。

```powershell
python -B -m unittest discover
python -B -m tests.browser_workspace
$env:JG_TEST_OUTPUT = $env:TEMP
python -B -m tests.browser_apply "Job-Gap-AutoCast"
node tests/autocast.mjs "Job-Gap-AutoCast" "$env:TEMP/plan.json"
```
