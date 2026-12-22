"use strict";

(() => {
  const byId = key => document.getElementById("workspace-" + key);
  const {headers, url, demo} = window.CareerV1;
  const node = (tag, text) => Object.assign(document.createElement(tag), {textContent: text});
  const date = new Intl.DateTimeFormat("zh-CN", {month:"numeric", day:"numeric"});
  const target = job => url("/career/resumes?" + new URLSearchParams({
    job_id:job.job_id, jd_version_id:job.jd_version_id
  }));

  function recentJob(job) {
    const row = node("a", "");
    row.href = target(job);
    row.className = "recent-job";
    const kind = {demo:"虚构示例",user_provided:"自行提供",user_edited:"自行编辑"}[job.source_type]
      || (job.freshness === "fresh" ? "近期已核验" : "需重新核验");
    const checked = new Date(job.checked_at);
    row.append(node("strong", job.title), node("span", [job.company, kind,
      Number.isNaN(+checked) ? "" : date.format(checked), "打开岗位简历 →"].filter(Boolean).join(" · ")));
    return row;
  }

  async function update() {
    const response = await fetch("/api/career/workbench", {headers:headers(),cache:"no-store"});
    if (!response.ok) throw new Error("读取本机进度失败，请刷新重试。");
    const {stats, continue_jobs:jobs, pending_imports:pending, stages, interview, saved, directions} = await response.json();
    try {
      const last = sessionStorage.getItem("jg-last-job-" + demo);
      const index = jobs.findIndex(job => job.job_id === last);
      if (index > 0) jobs.unshift(jobs.splice(index,1)[0]);
    } catch {}
    const {facts, confirmed} = stats;
    const next = byId("next");
    if (!pending && !facts && !jobs.length && !saved && !Object.keys(stages).length) return;
    document.getElementById("home-return").hidden = false;
    document.getElementById("home-demo").hidden = true;
    byId("step").textContent = "接着上次的进度";
    if (pending) {
      byId("title").textContent = "继续审核导入的资料";
      byId("summary").textContent = "还有 " + pending + " 批资料待处理。核对原文，勾选你希望用于求职的经历。";
      next.textContent = "继续审核";
      next.href = url("/career#bc-drafts");
    } else if (!confirmed) {
      byId("title").textContent = facts ? "确认可以使用的经历" : "补上你的简历";
      byId("summary").textContent = "确认至少一条经历，就可以用它核对岗位要求。";
      if (facts) {
        next.textContent = "核对职业档案";
        next.href = url("/profile");
      }
    } else if (jobs.length) {
      byId("title").textContent = jobs[0].title;
      byId("summary").textContent = "继续查看这份岗位的简历版本，核对引用的经历后再导出。投递前请确认招聘状态。";
      next.textContent = "继续定制简历";
      next.href = target(jobs[0]);
    } else {
      byId("title").textContent = "找到值得投递的岗位";
      byId("summary").textContent = directions.length ? "建议从 " + directions.slice(0,3).join("、") + " 开始。" : "可以按档案搜索，也可以核对已有的岗位说明。";
      next.textContent = "寻找匹配岗位";
      next.href = url("/career#job-search");
    }
    byId("jobs").replaceChildren(...jobs.map(recentJob));
    if (!jobs.length) byId("jobs").append(node("p","核对目标 JD 后，可以从这里继续定制简历。"));
    for (const [label, number, href] of [
      ["收藏",saved,"/career#bc-favorites"], ["已投递",stages.applied,"/career/activity?stage=applied"],
      ["面试中",stages.interview,"/career/activity?stage=interview"]
    ]) {
      const link = node("a",label);
      link.href = url(href);
      link.prepend(node("strong",number || 0));
      byId("progress").append(link);
    }
    byId("facts").textContent = "职业档案 · " + confirmed + " 条已确认，" + (facts-confirmed) + " 条待核对 →";
    if (interview) {
      const link = byId("interview");
      link.hidden = false;
      link.href = url("/career/activity?stage=interview");
      link.textContent = "下次面试 · " + interview.interview_at.replace("T"," ") + " · " + interview.title;
    }
    if (demo) byId("step").textContent = "虚构演示";
  }
  update().catch(error => { byId("summary").textContent = error.message; });
})();
