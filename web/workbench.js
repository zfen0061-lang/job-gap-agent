"use strict";

(() => {
  const byId = (id) => document.getElementById("workspace-" + id);
  const node = (tag, text) => Object.assign(document.createElement(tag), {textContent: text});
  const count = new Intl.NumberFormat("zh-CN");
  const names = {match: "匹配机会", stretch: "冲刺机会", expand: "拓展机会"};
  const degree = {vocational: "中职", associate: "专科", bachelor: "本科", master: "硕士", doctor: "博士"};
  const format = new Intl.DateTimeFormat("zh-CN", {month: "numeric", day: "numeric"});

  function recentJob(job) {
    const row = node("li", "");
    row.append(node("strong", job.title));
    const checked = new Date(job.checked_at);
    row.append(node("span", [job.company, names[job.strategy], Number.isNaN(+checked) ? "" : format.format(checked)].filter(Boolean).join(" · ")));
    return row;
  }

  async function update() {
    const response = await fetch("/api/career/workbench", {headers: window.CareerV1.headers(), cache: "no-store"});
    if (!response.ok) throw new Error("工作台暂时不可用。刷新页面后重试。");
    const data = await response.json();
    const {facts, confirmed} = data.stats;
    const next = byId("next");
    if (confirmed) {
      byId("summary").textContent = "从已确认经历出发，核对下一次申请。";
      next.textContent = "寻找匹配岗位";
      next.href = "/career#job-search";
    } else if (facts) {
      byId("summary").textContent = "已有待核对资料。先确认一条想用于求职的经历。";
      next.textContent = "核对职业档案";
      next.href = "/profile";
    } else {
      byId("summary").textContent = "导入简历或项目资料，审核经历后即可开始找岗位。";
    }
    const label = [degree[data.degree], data.graduation_year ? data.graduation_year + " 届" : "", ...data.majors].filter(Boolean);
    if (label.length) byId("profile").textContent = label.join(" · ");
    byId("completeness").max = Math.max(facts, 1);
    byId("completeness").value = confirmed;
    byId("facts").textContent = `${count.format(confirmed)} 条已确认 · ${count.format(facts - confirmed)} 条待核对`;
    byId("directions").replaceChildren(...(data.directions.length ? data.directions : ["待识别"]).map((name) => node("li", name)));
    for (const key of Object.keys(names)) byId(key).textContent = count.format(data.recent.filter((job) => job.strategy === key).length);
    if (data.recent.length) {
      const list = node("ul", "");
      list.className = "workspace-recent";
      list.append(...data.recent.slice(0, 3).map(recentJob));
      const footer = node("a", "重新搜索并核对在招状态");
      footer.href = window.CareerV1.url("/career#job-search");
      byId("jobs").replaceChildren(list, footer);
    }
    byId("companies").textContent = `${count.format(data.companies.verified)} 家已核验入口 · 共 ${count.format(data.companies.total)} 家企业`;
    byId("progress").textContent = `${count.format(data.saved)} 个收藏 · ${count.format(Object.values(data.stages).reduce((sum, value) => sum + value, 0))} 条投递记录 · ${count.format(data.stages.interview || 0)} 条面试中`;
  }
  update().catch((error) => { byId("summary").textContent = error.message; });
})();
