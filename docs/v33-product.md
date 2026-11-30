# Job Gap Agent V3.3 产品展示

导入和确认个人职业事实后，可以按证据推断求职方向，也可以自己指定。展示中的档案和岗位均使用 SYNTHETIC 虚构资料。真实招聘测试见独立验收记录。

| 页面 | 操作 |
| --- | --- |
| 职业工作台和画像 | 导入经历，核对来源，编辑求职意向 |
| 企业目录和岗位卡片 | 搜索筛选，核对官方来源、资格条件和 JD |
| 六维竞争力 | 查看岗位证据、能力缺口及 30／60／90 天行动计划 |
| 简历审核和最终版式 | 比较、采纳或恢复版本，预览成品，再下载 |
| 求职管理 | 收藏、重新核验和记录投递状态 |

## 数据如何流动

```mermaid
flowchart LR
  A[本机资料与事实确认] --> B[职业画像与求职偏好]
  B --> C[已核验企业与公开搜索]
  C --> D[原文、硬条件及匹配证据]
  D --> E[六维竞争力与行动计划]
  D --> F[岗位专属简历]
  A --> F
  F --> G[审核、保真验证与本机导出]
  D --> H[收藏与投递跟踪]
```

Flask 处理网页与岗位快照。CLI 通过现有 LangGraph 工作流分析岗位并恢复执行。代码核对候选项得分、硬条件和事实引用。学习资源来自项目资料库。外部来源没有返回可核对数据时，界面保留失败原因与手动输入入口。

## 产品截图

<!-- GENERATED SCREENSHOTS -->

[交互过程演示 GIF](assets/v33/walkthrough.gif) · [手机简历预览](assets/v33/preview-mobile.jpg) · [Social Preview 素材](assets/v33/social-preview.jpg)

| 页面 | 图片 |
| --- | --- |
| 职业工作台 | [查看截图](assets/v33/workbench.jpg) |
| 职业画像 | [查看截图](assets/v33/portrait.jpg) |
| 企业目录 | [查看截图](assets/v33/directory.jpg) |
| 岗位核对 | [查看截图](assets/v33/jobs.jpg) |
| 六维诊断 | [查看截图](assets/v33/diagnosis.jpg) |
| 简历修改对比 | [查看截图](assets/v33/resume-diff.jpg) |
| 最终简历版式预览 | [查看截图](assets/v33/resume-preview.jpg) |
| 投递追踪 | [查看截图](assets/v33/tracking.jpg) |
