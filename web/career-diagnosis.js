"use strict";

(() => {
  const id = (key) => document.getElementById("diagnosis-" + key);
  const el = (tag, value = "", cls = "") => Object.assign(document.createElement(tag), {textContent: value, className: cls});
  const form = id("form");
  const states = { demonstrated: "有项目或工作实践", declared: "已确认的自述", related: "有相关经历，仍待补证", absent: "档案尚未体现" };
  const degrees = {vocational: "中职", associate: "专科或高职", bachelor: "本科", master: "硕士", doctor: "博士"};
  const date = new Intl.DateTimeFormat("zh-CN", {dateStyle:"medium", timeStyle:"short"});
  const number = new Intl.NumberFormat("zh-CN");
  const query = new URLSearchParams(location.search);
  let target = query.get("job_id") && query.get("jd_version_id") ?
    {job_id:query.get("job_id"),jd_version_id:query.get("jd_version_id")} : {};
  let labels = {};
  let aiConfigured = false;

  function link(text, path) {
    const a = el("a", text);
    a.href = window.CareerV1.url(path);
    return a;
  }
  function panel(title, ...nodes) {
    const section = el("section", "", "panel");
    section.append(el("h2", title), ...nodes);
    return section;
  }
  function list(values) {
    const result = el("ul", "", "diagnosis-list");
    for (const value of values) result.append(el("li", value));
    return result;
  }
  function details(title, ...nodes) {
    const result = el("details");
    result.append(el("summary", title), ...nodes);
    return result;
  }
  function factLines(rows) {
    return rows.map((fact) => [`事实 #${fact.fact_id}`, "本人已确认", states[fact.status],
      fact.source_quote ? "可查看来源原文" : "", fact.source_filename,
      fact.source_line ? "第 " + fact.source_line + " 行" : "", fact.evidence,
      fact.source_quote && fact.source_quote !== fact.evidence ? "来源原文 · " + fact.source_quote : ""].filter(Boolean).join(" · "));
  }
  function localDate(value) {
    const parsed = new Date(value);
    return Number.isNaN(+parsed) ? "" : date.format(parsed);
  }
  async function api(method, payload) {
    const headers = window.CareerV1.headers();
    if (payload) headers["Content-Type"] = "application/json";
    const response = await fetch("/api/career/diagnosis", {method, headers, body: payload ? JSON.stringify(payload) : undefined, cache: "no-store"});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "诊断暂时不可用，刷新后重试。");
    return data;
  }
  function updateHistory(rows) {
    id("history").replaceChildren(rows.length ? list(rows.map((row) => [
      localDate(row.created_at), row.target || row.directions.map((key) => labels[key]).filter(Boolean).join("、") || "档案总览",
      row.score === null ? "尚无可评分维度" : "证据覆盖 " + row.score, row.days + " 天"
    ].join(" · "))) : el("p", "暂无本机诊断摘要。", "muted"));
  }
  async function initialize() {
    if (!window.CareerV1.demo) {
      try {
        const config = await fetch("/api/settings/model", {headers:window.CareerV1.headers(),cache:"no-store"});
        if (config.ok) aiConfigured = (await config.json()).configured;
      } catch {}
    }
    const result = await api("GET");
    labels = result.directions;
    for (const [key, name] of Object.entries(labels)) id("direction").add(new Option(name, key));
    if (query.has("direction") && labels[query.get("direction")]) id("direction").value = query.get("direction");
    updateHistory(result.history);
    if (target.job_id) {
      id("jd-group").open = true;
      id("target-link").hidden = false;
      id("target-link").textContent = "正在核对从岗位卡片带入的本机 JD。填写新正文可更换目标。";
      form.requestSubmit();
    }
  }

  function render(report) {
    const portrait = report.portrait;
    const academic = [degrees[portrait.degree], ...portrait.majors.map((row) => row.name),
      portrait.education_profile.school_name, portrait.education_profile.school_country,
      portrait.graduation_year ? portrait.graduation_year + " 届" : ""].filter(Boolean);
    const overview = panel("当前竞争力", el("p", report.target || "档案综合诊断"),
      el("p", academic.join(" · ") || "学历和专业待核对"),
      el("p", `${number.format(portrait.confirmed_count)} 条已确认事实`, "muted"),
      el("p", report.score === null ? "阶段性评估 · 本次只展示已有依据的分项，暂不汇总总分。" :
        `已知维度证据覆盖 ${report.score}/100 · ${report.evaluable_dimensions}/6 项可评分`),
      el("p", `本次范围 · ${report.evaluable_dimensions} 项可对照岗位，${report.preparation_dimensions} 项显示档案完整度。`, "muted"),
      el("p", report.score_note || "", "muted"),
      link("核对或补充职业档案", "/career#career-import-title"));
    if (report.archive_counts?.source_pending) {
      overview.append(el("p", report.archive_counts.source_pending + " 条资料已有来源，等你确认后才会用于诊断。"));
    }
    const rerun = el("button", "重新诊断", "secondary");
    rerun.type = "button";
    rerun.addEventListener("click", () => form.requestSubmit());
    overview.append(rerun);
    if (report.application) overview.append(el("p", report.application.label + " · " + report.application.reason));
    if (report.job_context) {
      const resume = link("基于这份 JD 定制简历", "/career/resumes?" + new URLSearchParams(report.job_context));
      const row = el("p");
      row.append(resume);
      overview.append(row);
    }
    const grid = el("div", "", "diagnosis-grid");
    for (const axis of report.dimensions) {
      const tile = el("article", "", "diagnosis-axis");
      tile.append(el("h3", axis.label), el("p", axis.performance));
      if (axis.coverage !== null) {
        const bar = el("progress");
        bar.value = axis.coverage;
        bar.max = 100;
        bar.setAttribute("aria-label", axis.label + "证据覆盖");
        tile.append(bar, el("p", "岗位证据 " + axis.coverage + "/100", "muted"));
      } else if (axis.preparation != null) {
        tile.append(el("p", "档案完整度 " + axis.preparation + "/100", "muted"));
      } else tile.append(el("p", "待补充", "muted"));
      tile.append(el("p", axis.next_action));
      if (axis.missing_details?.length) tile.append(el("p", "可补充 · " + axis.missing_details.join("、"), "muted"));
      if (axis.facts.length) tile.append(details("查看档案依据", list(factLines(axis.facts))));
      if (axis.satisfied?.length) tile.append(details("查看已满足的要求", list(axis.satisfied.map((item) => item.jd_evidence))));
      if (axis.pending.length) tile.append(details("查看证据不足或冲突", list(axis.pending.map((item) =>
        [item.status || states[item.state], item.jd_evidence].filter(Boolean).join(" · ")))));
      grid.append(tile);
    }
    const skills = panel("岗位证据与能力缺口");
    for (const item of report.requirements) {
      const row = el("div", "", "diagnosis-entry");
      row.append(el("h3", item.skill + " · " + states[item.state]),
        el("p", item.priority === "required" ? "必要条件或主要职责" : "JD 明示加分项", "muted"),
        el("blockquote", item.jd_evidence));
      if (item.facts.length) row.append(details("查看对应事实", list(factLines(item.facts))));
      skills.append(row);
    }
    if (!report.requirements.length) skills.append(el("p", "当前没有可对照的 JD 技能要求。"));
    if (report.transferable.length) {
      skills.append(details("可迁移实践", list(report.transferable.flatMap((item) => [item.skill, ...factLines(item.facts)]))));
    }
    if (report.complexity_evidence.length) skills.append(details("项目难点原文", list(factLines(report.complexity_evidence))));
    const directions = panel("优先考虑的职业方向", el("p", report.experience_guidance));
    const guidance = report.direction_guidance || {};
    if (guidance.strength) directions.append(el("p", "优先发挥已有优势 · " + guidance.strength));
    if (guidance.explore) directions.append(el("p", "值得补证后冲刺 · " + guidance.explore));
    if (guidance.parallel?.length) directions.append(el("p", "可同步准备 · " + guidance.parallel.join("、")));
    if (guidance.long_term) directions.append(el("p", guidance.long_term, "muted"));
    for (const role of report.directions) {
      directions.append(el("h3", role.label), el("p", role.reason),
        details("查看方向依据", list(factLines(role.evidence))),
        link("为这个方向找岗位", "/career?direction=" + encodeURIComponent(role.id) + "#job-search"));
    }
    if (!report.directions.length) directions.append(el("p", "先确认课程、技能、作品或经历，或手动选择一个方向。"));
    const companies = panel("值得核对的企业与大厂机会");
    for (const company of report.companies) {
      const row = el("div", "", "diagnosis-entry");
      row.append(el("h3", company.company + " · " + company.title),
        el("p", company.strategy.label + " · " + company.strategy.reason),
        el("p", "本机已核验快照 · " + localDate(company.checked_at), "muted"));
      const anchor = link("核对当前在招状态", company.url);
      anchor.rel = "noopener noreferrer";
      anchor.target = "_blank";
      row.append(anchor);
      const checks = (company.strategy.conditions || []).map((field) =>
        [field.label, field.status, field.jd_evidence].filter(Boolean).join(" · "));
      if (checks.length) row.append(details("查看岗位硬条件和风险", list(checks)));
      if (company.facts.length) row.append(details("查看已匹配依据", list(company.facts.flatMap((item) =>
        [item.skill, ...factLines(item.facts)]))));
      if (company.gaps.length) row.append(details("查看仍需补强的要求", list(company.gaps.map((item) =>
        [item.skill, item.jd_evidence].filter(Boolean).join(" · ")))));
      companies.append(row);
    }
    if (!report.companies.length) companies.append(el("p", "本机暂无可用于比较的官方岗位快照。先搜索，再回到这里对照。"));
    if (report.company_pool.length) companies.append(details("当前方向选中的官方招聘入口", list(report.company_pool.map((row) => row.company))));
    const plan = panel(report.days + " 天提升计划");
    for (const item of report.plan) {
      plan.append(el("h3", item.stage + " · 第 " + item.days.join("–") + " 天"), el("p", item.goal),
        list([item.action, "项目 · " + item.project, "成果 · " + item.deliverable,
          "验收 · " + item.acceptance, "对应岗位 · " + item.target]));
    }
    plan.append(link("提交已完成经历供审核", "/career#career-import-title"));
    const output = [overview, panel("六维竞争力", grid), directions, companies, skills, plan];
    if (aiConfigured) {
      const suggestions = el("div");
      const runAI = el("button", "获取 AI 补充建议", "secondary");
      runAI.type = "button";
      runAI.addEventListener("click", async () => {
        runAI.disabled = true;
        suggestions.textContent = "正在分析你选择的材料…";
        try {
          const jd = id("jd").value.trim(), headers = window.CareerV1.headers();
          headers["Content-Type"] = "application/json";
          const response = await fetch("/api/career/diagnosis/ai", {method:"POST", headers, body:JSON.stringify({
            jd, direction:id("direction").value || null, ...(jd ? {} : target)
          })});
          const data = await response.json();
          if (!response.ok) throw new Error(data.error || "AI 建议暂不可用。");
          suggestions.replaceChildren(...data.suggestions.map((item) => el("p",
            item.title + " · 参考事实 #" + item.fact_id + " · " + item.text)));
        } catch (error) { suggestions.textContent = error.message; }
        finally { runAI.disabled = false; }
      });
      output.push(panel("可选的 AI 建议",
        el("p", "点击后将发送少量已确认经历与目标 JD 节选，会使用你的 DeepSeek 账户额度。"), runAI, suggestions));
    }
    id("result").replaceChildren(...output);
    id("result").hidden = false;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    id("submit").disabled = true;
    id("status").textContent = "正在使用本机档案生成诊断…";
    try {
      const jd = id("jd").value.trim();
      const data = await api("POST", {direction:id("direction").value || null, days:Number(id("days").value),
        title:id("title").value.trim(), jd, save:id("save").checked, ...(jd ? {} : target)});
      render(data);
      if (id("save").checked) updateHistory((await api("GET")).history);
      id("status").textContent = "已生成诊断。";
    } catch (error) {
      id("status").textContent = error.message;
    } finally {
      id("submit").disabled = false;
    }
  });
  initialize().catch((error) => { id("status").textContent = error.message; });
})();
