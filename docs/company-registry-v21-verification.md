# Job Gap Agent V2.1 企业资源库核验报告

2026 年 11 月 29 日，正式仓库 `main`，HEAD `7ddc30d`。本轮延续 V2 的 201 条候选记录，四批逐家核验原有 100 条待验证记录。原有 101 条已启用记录经逐对象比对完全一致。 [V2 收尾记录](company-registry-v2-closure.md) · [当前资源库](../data/company_registry.json)

## 结果

| 指标 | V2 | V2.1 |
| --- | ---: | ---: |
| 候选企业记录 | 201 | 201 |
| 已核验并启用 | 101 | 151 |
| 未启用合计 | 100 | 50 |
| S 级 | 1 | 1 |
| A 级 | 98 | 142 |
| B 级 | 2 | 8 |
| 已核验招聘主机名（去重） | 118 | 174 |

本轮新增 50 个可启用企业来源，其中 A 级 44 家、B 级 6 家。剩余 50 家均保留目录记录，其中 37 家为 `needs_review`，13 家为 `no_career_page`，0 家标记 `inactive`，0 家标记 `rejected`。`no_career_page` 仅表示截至本轮未找到入口。

原 100 家的企业身份均有可回查依据，未确认 0 家。另有 13 家取得独立职位或近期官方公告，作为公开活动证据。其他企业的当前经营状态保留待确认。校招与实习分别核对，找到实习分类表示招聘渠道覆盖此类型，具体是否在招以当时的职位详情为准。

| 批次 | 逐家核验 | 新启用 | 仍待验证 | 暂未找到入口 | 定向测试 |
| --- | ---: | ---: | ---: | ---: | --- |
| 1 | 25 | 13 | 10 | 2 | 24/24 |
| 2 | 25 | 9 | 10 | 6 | 24/24 |
| 3 | 25 | 12 | 11 | 2 | 24/24 |
| 4 | 25 | 16 | 6 | 3 | 24/24 |

## 核验口径

- 实际访问企业网站或其公开披露，核对招聘入口、招聘主体、跳转后的页面和职位正文。公开搜索用于发现线索。对返回正常状态码但仅显示导航、占位页或登录提示的页面保留实际响应。
- S 级仍要求官方公开招聘 API，本轮新增来源均为 A 级或 B 级。A 级来自企业官方招聘页，B 级来自企业官网明确指向的第三方招聘渠道。共享招聘域名的记录限定到可核验的企业租户路径。
- 核对了全部 201 条记录的 ID、中英文名称、现有官网以及已启用招聘主机名。原有集团与品牌关系保留。腾讯音乐和网易有道使用各自的招聘入口。三六零数字安全和用友汽车的招聘主体仍待核对。吉比特和雷霆游戏继续使用同一条现有企业记录。文思海辉保留原企业记录，官网提供品牌升级依据。 [吉比特与雷霆游戏](https://www.leiting.com/) · [中电金信品牌沿革](https://www.gientech.com/history.html)
- 目录保持原接口的 `verified/pending` 字段，同时提供 `verification_status` 和待核验说明。所有未启用企业均可搜索，且卡片无可投递的官方入口。CSV 保留公开线索，用于人工复查。原有 SQLite 结构保持兼容，核验历史随原 JSON 条目存储。
- 登录、验证码、访问受限和超时均按实际情况记录。AutoX 官网历史与监管记录可以核对企业身份，本地浏览招聘链接转到显示 404 的页面，当前运营及入口保留待确认。逐际动力官网列出招聘入口，正常读取受到 HTTP 403 限制，维持待验证。 [AutoX 官网历史](https://www.autox.ai/zh/journey.html) · [加州机动车管理局记录](https://www.dmv.ca.gov/portal/file/autox_020525_redacted-pdf/) · [逐际动力官网](https://www.limxdynamics.com/zh)

## 未启用入口的主要原因

每家按最主要原因统计一次。原始访问记录、企业核验依据和候选链接保存在各企业核验历史中。

| 原因 | 企业数 |
| --- | ---: |
| 招聘入口证据不足 | 18 |
| 暂未找到官方招聘入口 | 13 |
| 第三方租户与雇主的授权关系待确认 | 8 |
| 未取得可用招聘正文或导航 | 4 |
| 访问受限或挑战页 | 3 |
| 仅找到历史招聘公告 | 2 |
| 公司、品牌或招聘主体对应关系待确认 | 2 |

## 真实 JD 抽检

末轮以应用的招聘链接读取器实测，6 家取得可单独核对的真实职位正文。两轮合计 7 家至少成功读到一次。爱立信首轮取得可核对的职位 JSON 正文，末轮复测未稳定返回。该样本保留两次结果。此统计范围仅含原 100 家。

| 企业 | 公开版留存的抽检结果 |
| --- | --- |
| 小马智行、拓竹科技、德赛西威、致欧科技、蔚来、莉莉丝游戏 | 末轮应用成功读取独立职位 |
| 爱立信 | 首轮读取成功，末轮结果不稳定 |
| 腾讯音乐 | 末轮返回 HTTP 301，暂未读到详情 |

公开报告记录结论及处理结果。原核验文件保存在本地。 [数据边界](DATA-SOURCES.md)

懂车帝与星动纪元的第三方页面可见公开职位，但该租户的企业官方授权尚待确认。两者的线索保留在核验历史中，未计入应用成功读取数量。只在确认来源与独立详情后才纳入推荐候选。

## 回归验收

| 检查 | 实测结果 |
| --- | --- |
| 完整 `python -B -m unittest discover -v` | 233/233 通过，0 失败，0 跳过，102.967 秒 |
| 离线 Evals | 3/3，成功入库 3 条，格式纠错重试 1 次 |
| 简历事实保护 | 3/3，覆盖虚构数字、技术栈及项目经历 |
| 依赖一致性 | `pip check` 通过 |
| Chromium 企业目录 | 实际 Flask，201 家分布在 9 页，中文与英文模糊搜索、组合筛选、分状态隔离、官方链接弹窗和移动视口通过 |
| Chromium 既有产品流程 | 实际 Flask 与演示数据，岗位匹配、简历编辑与导出、投递记录、反馈、重启持久化通过，无 JS 错误 |
| 兼容性 | 保留 V2 状态接口与 101 家快照，既有职业档案迁移、简历版本、DOCX/PDF 和 LangGraph 测试通过 |

真实招聘入口和 JD 使用公开网络复查。产品流程使用独立临时数据库及虚构档案。完整执行日志、201 家 CSV 和 100 家核验 CSV 随报告交付。

## 修改范围

- [企业资源库](../data/company_registry.json) 记录原 100 家核验历史、官方证据和启用入口。
- [企业资源库数据读取](../company_registry.py)、[目录页面](../web/companies.html)、[目录交互](../web/companies.js) 兼容旧状态并显示细分核验状态。
- [公开招聘动态读取器](../recruitment_browser.py) 支持已核验的新增飞书公开详情路径。
- [目录回归测试](../tests/test_company_directory.py)、[核验历史和来源隔离测试](../tests/test_company_verification.py) 验证数据完整性、旧记录快照以及未核验来源隔离。
- 本报告记录批次、依据、测试及目前限制。正式仓库原有未提交成果保留，暂存区为空。V2 原始文件 SHA‑256 为 `776580f57957c79f61e14037240f29971430e548cd92f7d252303856cc64d1c3`。

## 原 100 家逐家结果

每行列出该企业的入口结论、可回查链接和备注。完整 CSV 含行业、类型、全部已核验入口、实习与校招证据状态、检查时间及访问线索。

### 第 1 批

| 企业 | 入口核验 | 招聘入口 | 企业或官网依据 | JD | 说明 |
| --- | --- | --- | --- | --- | --- |
| 快手 | 已核验 · A | [招聘入口](<https://ai.kuaishou.com/join>) | [官方依据](<https://ai.kuaishou.com/join>) · [证据2](<https://kid.kuaishou.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 蚂蚁集团 | 待验证 | — | [官方依据](<https://www.antgroup.com/>) | 未取得独立详情 | 招聘域名使用企业域名且门户标题可识别，本机与网页核验没有取得可复查的公开职位或导航。 |
| 腾讯音乐 | 已核验 · A | [招聘入口](<https://join.tencentmusic.com/social/>) | [官方依据](<https://join.tencentmusic.com/social/>) · [证据2](<https://www.tencentmusic.com/>) | 本次未读到正文 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 东方财富 | 已核验 · A | [招聘入口](<https://zhaopin.eastmoney.com/social-recruitment/eastmoney/57970/>) | [官方依据](<https://zhaopin.eastmoney.com/social-recruitment/eastmoney/57970/>) · [证据2](<https://www.eastmoney.com/>) | 未取得独立详情 | 过滤了投资资讯站内转发及历史招聘公告，公开招聘入口以企业域名核对。 |
| 微博 | 未找到官方入口 | — | [官方依据](<https://zh.ir.weibo.com/static/ESG/ESG2024.pdf>) | 未取得独立详情 | 核对了微博企业披露与现有线索。新浪招聘或微博平台上的其他雇主岗位未视为微博自身入口。 |
| 汽车之家 | 已核验 · A | [招聘入口](<https://talent.autohome.com.cn/campus_index.html>) | [官方依据](<https://talent.autohome.com.cn/campus_index.html>) · [证据2](<https://www.autohome.com.cn/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 懂车帝 | 待验证 | — | [官方依据](<https://www.dongchedi.com/>) | 入口待验证，未启用 | 第三方租户有公开职位。尚未将其与可复查的企业官网授权链接关联，入口仍待确认。 |
| 贝壳 | 已核验 · A | [招聘入口](<https://join.ke.com/>) | [官方依据](<https://join.ke.com/>) · [证据2](<https://hui.ke.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 得物 | 已核验 · A | [招聘入口](<https://careers.dewu.com/index>) · [证据2](<https://campus.dewu.com/578078>) | [官方依据](<https://careers.dewu.com/index>) · [证据2](<https://www.dewu.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 虾皮 | 已核验 · A | [招聘入口](<https://careers.shopee.sg/>) | [官方依据](<https://careers.shopee.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 金山软件 | 待验证 | — | [官方依据](<https://www.kingsoft.com/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 金山云 | 待验证 | — | [官方依据](<https://ir.ksyun.com/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 网易有道 | 已核验 · A | [招聘入口](<https://f.youdao.com/joinus/m/job/search>) | [官方依据](<https://f.youdao.com/joinus/m/job/search>) · [证据2](<https://www.youdao.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 同程旅行 | 已核验 · A | [招聘入口](<https://mhr.ly.com/recruit/schoolPortal/#/navigation>) | [官方依据](<https://www.ly.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 哈啰 | 待验证 | — | [官方依据](<https://hellobike.com/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 货拉拉 | 已核验 · A | [招聘入口](<https://www.lalamove.com/careers>) | [官方依据](<https://www.lalamove.com/careers>) · [证据2](<https://www.lalamove.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 荣耀 | 已核验 · A | [招聘入口](<https://www.honor.com/cn/career/>) | [官方依据](<https://www.honor.com/cn/career/>) · [证据2](<https://www.honor.com/cn/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 文思海辉 | 待验证 | — | [官方依据](<https://www.gientech.com/history.html>) | 未取得独立详情 | 官网历史确认文思海辉品牌升级为中电金信。目录保留原 ID 与名称，尚未核对可用的现行招聘入口。 |
| 博彦科技 | 待验证 | — | [官方依据](<https://www.beyondsoft.com/>) | 未取得独立详情 | 企业官网可见职业文化介绍，未能确认可访问的当前职位入口。 |
| 神州数码 | 待验证 | — | [官方依据](<https://www.digitalchina.com/>) | 未取得独立详情 | 官网有历史校招公告，暂未确认本轮可访问且可归属的招聘入口。 |
| 用友网络 | 已核验 · A | [招聘入口](<https://career.yonyou.com/SU67ac41886202cc7916ae3029/pb/index.html>) | [官方依据](<https://career.yonyou.com/SU67ac41886202cc7916ae3029/pb/index.html>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 泛微网络 | 未找到官方入口 | — | [官方依据](<https://www.weaver.com.cn/>) | 未取得独立详情 | 已查看企业官网及现有线索，暂未找到可确认的官方招聘入口。 |
| 唯品会 | 待验证 | — | [官方依据](<https://www.vip.com/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 转转 | 待验证 | — | [官方依据](<https://www.zhuanzhuan.com/>) | 未取得独立详情 | 找到企业历史校招 FAQ，正文明确为 2022 年项目，当前入口和在招情况尚未确认。 |
| 每日互动 | 已核验 · A | [招聘入口](<https://job.getui.com/society/position>) | [官方依据](<https://job.getui.com/society/position>) · [证据2](<https://www.getui.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |

### 第 2 批

| 企业 | 入口核验 | 招聘入口 | 企业或官网依据 | JD | 说明 |
| --- | --- | --- | --- | --- | --- |
| 光云科技 | 已核验 · A | [招聘入口](<https://www.raycloud.com/jrwm>) | [官方依据](<https://www.raycloud.com/jrwm>) · [证据2](<https://www.raycloud.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 微盟 | 已核验 · A | [招聘入口](<https://job.weimob.com/talent/society/>) | [官方依据](<https://job.weimob.com/talent/society/>) · [证据2](<https://www.weimob.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 三六零数字安全 | 未找到官方入口 | — | [官方依据](<https://360.net/>) | 未取得独立详情 | 官网确认数字安全业务。现有 360 集团招聘入口没有单独确认该业务主体，仍保留集团关系。 |
| 亚信科技 | 待验证 | — | [官方依据](<https://www.asiainfo.com/zh_cn/index.html>) | 未取得独立详情 | 候选搜索出现亚信安全的飞书招聘页。亚信安全与亚信科技须分开核对，未将此线索用于该企业。 |
| 明源云 | 待验证 | — | [官方依据](<https://www.mingyuanyun.com/>) | 未取得独立详情 | 第三方校招页面线索未取得可复查的官网授权，直接读取也未稳定返回可核对内容。 |
| 安恒信息 | 待验证 | — | [官方依据](<https://www.dbappsecurity.com.cn/>) | 未取得独立详情 | 官网链接指向安恒招聘入口，公开浏览返回 HTTP 403，未启用。 |
| 绿盟科技 | 已核验 · A | [招聘入口](<https://www.nsfocus.com.cn/campus/3_1.html>) | [官方依据](<https://www.nsfocus.com.cn/campus/3_1.html>) · [证据2](<https://www.nsfocus.com.cn/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 浪潮 | 待验证 | — | [官方依据](<https://www.inspur.com/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 紫光股份 | 未找到官方入口 | — | [官方依据](<https://www.unis.cn/>) | 未取得独立详情 | 已查看企业官网及现有线索，暂未找到可确认的官方招聘入口。 |
| 恒生电子 | 已核验 · A | [招聘入口](<https://campus.hundsun.com/campus/jobs>) | [官方依据](<https://campus.hundsun.com/campus/jobs>) · [证据2](<https://www.hundsun.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 信雅达 | 未找到官方入口 | — | [官方依据](<https://www.sunyard.com/>) | 未取得独立详情 | 发现名称相近的招聘页面，尚未确认其招聘主体与资源库中的信雅达集团一致。 |
| 富途 | 待验证 | — | [官方依据](<https://www.futuholdings.com/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 老虎证券 | 已核验 · A | [招聘入口](<https://www.itiger.com/job?lang=en_US>) | [官方依据](<https://www.itiger.com/job?lang=en_US>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 金山办公 | 待验证 | — | [官方依据](<https://www.wps.cn/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 禅道软件 | 未找到官方入口 | — | [官方依据](<https://www.zentao.net/>) | 未取得独立详情 | 已查看企业官网及现有线索，暂未找到可确认的官方招聘入口。 |
| 石基信息 | 已核验 · A | [招聘入口](<https://www.shijigroup.com/careers>) | [官方依据](<https://www.shijigroup.com/careers>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 用友汽车 | 未找到官方入口 | — | [官方依据](<https://www.yonyouauto.com/>) | 未取得独立详情 | 用友汽车有独立企业网站。现有集团级招聘线索无法确认对应汽车业务的独立入口。 |
| 阶跃星辰 | 待验证 | — | [官方依据](<https://www.stepfun.com/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 零一万物 | 待验证 | — | [官方依据](<https://www.01.ai/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 面壁智能 | 待验证 | — | [官方依据](<https://www.modelbest.cn/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 百川智能 | 已核验 · A | [招聘入口](<https://careers.baichuan-inc.com/>) | [官方依据](<https://careers.baichuan-inc.com/>) · [证据2](<https://www.baichuan-ai.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 旷视科技 | 未找到官方入口 | — | [官方依据](<https://www.megvii.com/>) | 未取得独立详情 | 企业品牌可回查。第三方站点冒用名称，已排除该入口。 |
| 思必驰 | 已核验 · A | [招聘入口](<https://www.aispeech.com/about/joinus>) | [官方依据](<https://www.aispeech.com/about/joinus>) · [证据2](<https://www.aispeech.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 智元机器人 | 待验证 | — | [官方依据](<https://www.agibot.com/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 银河通用 | 已核验 · B | [招聘入口](<https://app.mokahr.com/social-recruitment/yinhetongyong/165929>) | [官方依据](<https://www.galbot.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |

### 第 3 批

| 企业 | 入口核验 | 招聘入口 | 企业或官网依据 | JD | 说明 |
| --- | --- | --- | --- | --- | --- |
| 地平线 | 已核验 · B | [招聘入口](<https://wecruit.hotjob.cn/SU64819a4f2f9d2433ba8b043a/pb/social.html>) · [证据2](<https://wecruit.hotjob.cn/SU6409ef49bef57c635fd390a6/pb/school.html>) | [官方依据](<https://www.horizon.auto/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 云鲸智能 | 已核验 · A | [招聘入口](<https://narwal.com/join-us>) | [官方依据](<https://narwal.com/join-us>) · [证据2](<https://www.narwal.com/>) | 未取得独立详情 | 官网人才栏目经公开浏览器核验。当前公开单个职位仍需逐条确认。 |
| 寒武纪 | 待验证 | — | [官方依据](<https://www.cambricon.com/>) | 未取得独立详情 | 第三方平台页面可访问，企业官网招聘声明尚未连接到本次目标租户。 |
| 天数智芯 | 待验证 | — | [官方依据](<https://www.iluvatar.com/>) | 未取得独立详情 | 第三方平台页面可访问。官网观察到的旧链接格式不完整，尚未取得有效的企业端授权链接。 |
| 黑芝麻智能 | 已核验 · A | [招聘入口](<https://www.blacksesame.com/zh/join-us/>) | [官方依据](<https://www.blacksesame.com/zh/join-us/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 小马智行 | 已核验 · A | [招聘入口](<https://campus.pony.ai/>) · [证据2](<https://ponyai.jobs.feishu.cn/ponycampus>) | [官方依据](<https://pony.ai/about?lang=zh>) · [证据2](<https://pony.ai/>) | 应用读到正文 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 元戎启行 | 待验证 | — | [官方依据](<https://deeproute.ai/>) | 未取得独立详情 | 第三方平台页面可访问，暂未在企业官网找到对该租户的明确链接或确认。 |
| AutoX | 待验证 | — | [官方依据](<https://www.autox.ai/zh/journey.html>) | 未取得独立详情 | 官网历史和加州机动车管理局记录能确认企业身份。旧招工页在真实浏览器重定向到 404 页面，现时运营与招聘入口仍待确认。 |
| 卓益得 | 已核验 · A | [招聘入口](<https://www.droidup.com/jiaruwomen>) | [官方依据](<https://www.droidup.com/jiaruwomen>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 逐际动力 | 待验证 | — | [官方依据](<https://www.limxdynamics.com/zh>) | 入口待验证，未启用 | 发现企业名下的招聘与职位线索，本机正常浏览返回 HTTP 403，未提升为正式来源。 |
| 星动纪元 | 待验证 | — | [官方依据](<https://www.robotera.com/>) | 入口待验证，未启用 | 第三方租户公开页面可访问，尚未取得企业官网对该租户的明确授权证据。 |
| 擎朗智能 | 待验证 | — | [官方依据](<https://www.keenon.com/en>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 普渡科技 | 待验证 | — | [官方依据](<https://www.pudurobotics.com/en>) | 未取得独立详情 | 第三方品牌招聘页面可访问，暂未确认公司官网对准确租户的授权关系。 |
| 速腾聚创 | 待验证 | — | [官方依据](<https://www.robosense.ai/en>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 追觅科技 | 待验证 | — | [官方依据](<https://www.dreame.tech/mobileAbout>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 拓竹科技 | 已核验 · A | [招聘入口](<https://bambulab.cn/zh-cn/join-us>) · [证据2](<https://bambulab.jobs.feishu.cn/experienced>) | [官方依据](<https://bambulab.cn/zh-cn/join-us>) · [证据2](<https://bambulab.com/zh>) | 应用读到正文 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 九号公司 | 已核验 · A | [招聘入口](<https://join.ninebot.com/campus-recruitment/ninebot/45627>) | [官方依据](<https://ninebot.com/explore/about-us.html>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 传音控股 | 待验证 | — | [官方依据](<https://www.transsion.com/zh-CN>) | 未取得独立详情 | 企业近期仍有官网公告。第三方招聘页可公开访问，其授权关系待确认。 |
| 绿联科技 | 已核验 · A | [招聘入口](<https://careers.lulian.cn/>) | [官方依据](<https://careers.lulian.cn/>) · [证据2](<https://www.ugreen.com/>) | 未取得独立详情 | 绿联品牌招聘官网展示分类及招聘入口。职位正文按公开详情独立核对。 |
| 倍思 | 未找到官方入口 | — | [官方依据](<https://www.baseus.com/>) | 未取得独立详情 | 已查看企业官网及现有线索，暂未找到可确认的官方招聘入口。 |
| 石头科技 | 未找到官方入口 | — | [官方依据](<https://www.roborock.com/>) | 未取得独立详情 | 已查看企业官网及现有线索，暂未找到可确认的官方招聘入口。 |
| 德赛西威 | 已核验 · B | [招聘入口](<https://yesv-desaysv.jobs.feishu.cn/index/>) | [官方依据](<https://www.desaysv.com/>) | 应用读到正文 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 汇川技术 | 已核验 · A | [招聘入口](<https://recruit.inovance.com/>) | [官方依据](<https://recruit.inovance.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 移远通信 | 已核验 · A | [招聘入口](<https://www.quectel.com/recruitment>) | [官方依据](<https://www.quectel.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 舜宇集团 | 已核验 · A | [招聘入口](<https://www.sunnyoptical.com/jobs.html>) | [官方依据](<https://www.sunnyoptical.com/jobs.html>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |

### 第 4 批

| 企业 | 入口核验 | 招聘入口 | 企业或官网依据 | JD | 说明 |
| --- | --- | --- | --- | --- | --- |
| 晨北科技 | 已核验 · B | [招聘入口](<https://jobs.lever.co/vesync>) | [官方依据](<https://www.vesync.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 乐歌股份 | 未找到官方入口 | — | [官方依据](<https://www.loctek.com/>) | 未取得独立详情 | 已查看企业官网及现有线索，暂未找到可确认的官方招聘入口。 |
| 致欧科技 | 已核验 · B | [招聘入口](<https://songmicshome.jobs.feishu.cn/852372/position/list>) · [证据2](<https://songmicshome.jobs.feishu.cn/index/position/list>) | [官方依据](<https://www.songmicshomegroup.com/>) | 应用读到正文 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 海康威视 | 已核验 · A | [招聘入口](<https://talent.hikvision.com/>) | [官方依据](<https://talent.hikvision.com/>) · [证据2](<https://www.hikvision.com/cn/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 宇视科技 | 已核验 · A | [招聘入口](<https://talent.uniview.com/>) | [官方依据](<https://cn.uniview.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 亿联网络 | 待验证 | — | [官方依据](<https://www.yealink.com/en>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 锐捷网络 | 待验证 | — | [官方依据](<https://www.ruijie.com.cn/>) | 未取得独立详情 | 核对了原站的招聘防骗声明。人才教育与认证入口单独识别，未作招聘来源。 |
| 普联技术 | 已核验 · A | [招聘入口](<https://hr.tp-link.com.cn/m/about.html>) | [官方依据](<https://hr.tp-link.com.cn/m/about.html>) · [证据2](<https://www.tp-link.com/sg/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 腾达科技 | 未找到官方入口 | — | [官方依据](<https://www.tenda.com.cn/>) | 未取得独立详情 | 在可访问企业页面中未发现面向个人求职者的官方招聘入口。 |
| 蔚来 | 已核验 · A | [招聘入口](<https://intern.nio.com/#/>) · [证据2](<https://nio.jobs.feishu.cn/campus/>) | [官方依据](<https://intern.nio.com/>) | 应用读到正文 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 理想汽车 | 已核验 · A | [招聘入口](<https://www.lixiang.com/employ.html?fromJob=1>) | [官方依据](<https://www.lixiang.com/employ.html>) · [证据2](<https://www.lixiang.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 奇瑞汽车 | 未找到官方入口 | — | [官方依据](<https://www.chery.cn/>) | 未取得独立详情 | 企业网站所见招募页为经销商招募，未将其计为雇主招聘。 |
| 长城汽车 | 待验证 | — | [官方依据](<https://www.gwm.com.cn/>) | 未取得独立详情 | 官网链接指向长城招聘入口，Chromium 实测只显示提示页。保留官网关系与访问异常记录。 |
| 极智嘉 | 已核验 · A | [招聘入口](<https://www.geekplus.com/company/career>) | [官方依据](<https://www.geekplus.com/en>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 快仓智能 | 待验证 | — | [官方依据](<https://quicktron.com/>) | 未取得独立详情 | 企业身份已有证据。现有招聘线索缺少可回查的官网关系或公开入口正文。 |
| 科沃斯 | 已核验 · B | [招聘入口](<https://app.mokahr.com/apply/ecovacs/102402>) | [官方依据](<https://www.ecovacsgroup.com/about-us/talent-development>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 深度科技 | 待验证 | — | [官方依据](<https://www.deepin.org/zh/aboutus/>) | 未取得独立详情 | 企业身份有官网和集团协议佐证。深度社区由统信软件及其关联公司共同发起，社区招聘线索无法确认独立招聘主体。 |
| 心动公司 | 已核验 · A | [招聘入口](<https://www.xd.com/hr/>) | [官方依据](<https://www.xd.com/hr/>) · [证据2](<https://www.xd.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 莉莉丝游戏 | 已核验 · A | [招聘入口](<https://jobs.lilith.com/index.html>) · [证据2](<https://lilithgames.jobs.feishu.cn/intern/>) | [官方依据](<https://jobs.lilith.com/index.html>) · [证据2](<https://www.lilith.com/>) | 应用读到正文 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 悠星 | 已核验 · A | [招聘入口](<https://www.yostar.co.jp/recruit>) | [官方依据](<https://www.yostar.co.jp/recruit>) · [证据2](<https://www.yostar.co.jp/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 鹰角网络 | 已核验 · A | [招聘入口](<https://career.hypergryph.com/>) | [官方依据](<https://career.hypergryph.com/>) · [证据2](<https://www.hypergryph.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 吉比特 | 已核验 · A | [招聘入口](<https://join.g-bits.com/>) · [证据2](<https://hr.g-bits.com/web/index.html#/post-web/post-list/>) | [官方依据](<https://www.leiting.com/>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 英特尔 | 待验证 | — | [官方依据](<https://www.intel.cn/content/www/cn/zh/support/articles/000089205/programs/jobs-at-intel.html>) | 未取得独立详情 | 英特尔中国官方应聘说明与企业招聘域名关系可查。公开职位列表或详情尚未稳定核对。 |
| 戴尔 | 已核验 · A | [招聘入口](<https://enterpriseplatform.dell.com/hcmUI/CandidateExperience/zh-CN/sites/careers/>) | [官方依据](<https://jobs.dell.com/>) · [证据2](<https://www.dell.com/en-sg>) | 未取得独立详情 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
| 爱立信 | 已核验 · A | [招聘入口](<https://jobs.ericsson.com/careers?location=China>) · [证据2](<https://www.ericsson.com/en/careers>) | [官方依据](<https://www.ericsson.com/en/careers>) | 首轮成功，末轮未读到 | 已核对企业公开招聘入口与招聘主体。单个岗位、类型及在招状态按详情另行核对。 |
