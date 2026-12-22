"use strict";

// Keep the selected result stable across filters, rechecks and mobile list navigation.
window.JobBrowser = (() => {
  const mobile = matchMedia("(max-width:730px)");
  const state = new WeakMap();

  function advice(job) {
    if (job.verification === "expired" || job.freshness?.state === "expired")
      return ["暂不建议", "该岗位已经关闭。", "skip"];
    if (job.eligibility?.status === "不符合已披露条件") {
      const conflict = job.eligibility.conditions.filter(row => row.status === "不符合").map(row => row.label);
      return ["暂不建议", "不符合已披露条件 · " + conflict.join("、"), "skip"];
    }
    if (job.cached && job.verification !== "demo" && job.freshness?.state !== "fresh")
      return ["历史记录", "请先核对当前招聘状态，再决定是否投递。", "review"];
    if (job.source_type === "user_provided" || job.source_type === "user_edited")
      return ["自行提供的 JD", "仅核对你提供的内容，招聘状态需自行确认。", "review"];
    if (job.verification === "demo") {
      if (job.cached) return ["示例收藏", "可查看保留的岗位原文，或继续定制简历。", "demo"];
      const gaps = job.gaps || [];
      return gaps.length
        ? ["需要补充依据", "可以先核对缺少证明的要求，再决定如何修改简历。", "review"]
        : ["查看匹配依据", "先核对你的经历和岗位要求，再定制简历。", "demo"];
    }
    const decision = job.application_advice;
    if (decision) return [decision.label, decision.reason, decision.key];
    if (job.verification === "verified")
      return ["已核验岗位", "查看岗位要求和已确认的经历。", "verified"];
    return ["待核验", "请先打开招聘原文，确认岗位信息。", "review"];
  }

  function render(host, jobs, build, reset = false) {
    const last = reset ? null : state.get(host);
    host.replaceChildren();
    host.classList.toggle("jobs-split", Boolean(jobs.length));
    if (!jobs.length) {
      state.delete(host);
      return;
    }
    const list = el("div", undefined, "jobs-list");
    const detail = el("div", undefined, "job-detail");
    const back = button("← 返回岗位列表", () => {
      host.classList.remove("has-selection");
      state.get(host).expanded = false;
      list.querySelector("[aria-current]").focus();
    });
    back.classList.add("back-list");
    host.append(list, detail);
    function select(job, index, expanded) {
      state.set(host, {key:job.job_id, expanded});
      host.classList.toggle("has-selection", expanded);
      for (const row of list.children) row.removeAttribute("aria-current");
      list.children[index].setAttribute("aria-current", "true");
      detail.replaceChildren(back, build(job));
    }
    jobs.forEach((job,index) => {
      const row = button("", () => {
        select(job, index, true);
        if (mobile.matches) {
          back.focus({preventScroll:true});
          back.scrollIntoView({block:"start"});
        }
      });
      row.className = "";
      const meta = [job.company, job.location, job.salary].filter(Boolean);
      row.append(el("span",job.title));
      if (meta.length) row.append(el("small", meta.join(" · ")));
      row.append(el("span", advice(job)[0], "verdict"));
      list.append(row);
    });
    const index = last?.key ? jobs.findIndex(job => job.job_id === last.key) : -1;
    const chosen = Math.max(0,index);
    select(jobs[chosen], chosen, jobs.length === 1 || (index >= 0 && last.expanded));
  }
  return {render, advice};
})();
