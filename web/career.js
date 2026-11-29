"use strict";

const id = (name) => document.getElementById(name);
const categoryNames = {
  basic: "基本信息", education: "教育经历", work: "工作经历", internship: "实习经历",
  project: "项目经历", skill: "技能", other: "其他资料",
};
let overview = { facts: [], projects: [], drafts: [], histories: [] };
let working = false;

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(text, handler) {
  const item = el("button", text, "secondary");
  item.type = "button";
  item.addEventListener("click", handler);
  return item;
}

function label(text, input) {
  const item = el("label", text);
  item.append(input);
  return item;
}

function option(value, text) {
  const item = el("option", text);
  item.value = value;
  return item;
}

function externalLink(url, text) {
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== "https:" || parsed.username || parsed.password) return null;
    const link = el("a", text);
    link.href = parsed.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
  } catch {
    return null;
  }
}

function notice(message, error = false) {
  const status = id("career-progress");
  status.textContent = message;
  status.classList.toggle("danger", error);
}

async function api(path, method = "GET", body) {
  const headers = window.CareerV1.headers();
  if (body && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const result = await fetch(path, { method, headers, body, cache: "no-store" });
  if (result.status === 204) return;
  const payload = await result.json().catch(() => ({}));
  if (!result.ok) throw new Error(payload.error || "请求未完成，请重试。");
  return payload;
}

async function run(control, activity, work) {
  if (working) return;
  working = true;
  if (control) control.disabled = true;
  notice(activity);
  try {
    notice((await work()) || "");
  } catch (error) {
    notice(error.message, true);
  } finally {
    working = false;
    if (control) control.disabled = false;
  }
}

function onSubmit(form, activity, handler) {
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    run(event.submitter || form.querySelector("button[type=submit]"), activity, handler);
  });
}

function draftPath(draftId) {
  return "/api/profile/import-drafts/" + draftId;
}

async function startDraft(payload = {}) {
  return api("/api/profile/import-drafts", "POST", payload);
}

function details(title, ...children) {
  const block = el("details");
  block.append(el("summary", title), ...children);
  return block;
}

function projectSelect(placeholder, exclude = 0) {
  const control = el("select");
  control.append(option("", placeholder));
  for (const project of overview.projects) {
    if (project.project_id !== exclude) control.append(option(project.project_id, project.title));
  }
  return control;
}

function reviewRow(candidate, source, targetProject) {
  const row = el("div", undefined, "opportunity-row");
  const repo = candidate.status === "repository_backed" || source.format === "github";
  const core = !repo && ["education", "work", "internship", "project", "skill"].includes(candidate.category);
  const checked = el("input");
  checked.type = "checkbox";
  checked.checked = core || (!repo && source.format === "note");
  const box = el("textarea");
  box.rows = 2;
  box.maxLength = 2000;
  box.value = candidate.text;
  const confirm = el("input");
  confirm.type = "checkbox";
  confirm.checked = !repo;
  const project = projectSelect("保留为独立事实");
  project.append(option("new", "建立新项目"));
  const windowName = el("input");
  windowName.maxLength = 160;
  windowName.value = candidate.experience || "";
  const newName = label("新项目名称", windowName);
  project.value = targetProject ? String(targetProject) : candidate.experience ? "new" : "";
  const changed = () => { newName.hidden = project.value !== "new"; };
  changed();
  project.addEventListener("change", changed);
  const meta = el("p", [categoryNames[candidate.category], candidate.locator || "提取行 " + candidate.source_line]
    .filter(Boolean).join(" · "), "muted");
  const proof = details("查看提取原文", meta, el("blockquote", candidate.source_quote));
  const sourceLink = externalLink(candidate.locator, "查看固定版本原文");
  if (sourceLink) proof.append(sourceLink);
  const suggested = (candidate.suggested_project_ids || [])
    .map((projectId) => overview.projects.find((item) => item.project_id === projectId)?.title).filter(Boolean);
  const attach = el("input");
  attach.type = "number";
  attach.min = 1;
  const association = details("项目归属与证据关联",
    label("所属项目", project), newName, label("为已有事实补充证据（填写事实编号）", attach));
  if (suggested.length) association.append(el("p", "可能关联：" + suggested.join("、"), "muted"));
  row.append(label(repo ? "保存为仓库技术证据" : "保存这条候选事实", checked),
    label("候选事实", box), proof, association);
  if (!repo) row.append(label("我已核实这条事实", confirm));
  else box.readOnly = true;
  return {
    row,
    chooseCore() { checked.checked = core || (!repo && source.format === "note"); },
    clear() { checked.checked = false; },
    selection() {
      if (!checked.checked) return null;
      const selected = { candidate_id: candidate.candidate_id, confirm: !repo && confirm.checked };
      if (!repo && !box.value.trim()) throw new Error("勾选保存的事实需要填写内容。");
      if (!repo && box.value.trim() !== candidate.text) selected.text = box.value.trim();
      if (attach.value) selected.attach_fact_id = Number(attach.value);
      if (project.value === "new") {
        if (!windowName.value.trim()) throw new Error("请选择项目或补充新项目名称。");
        selected.project_name = windowName.value.trim();
      } else if (project.value) selected.project_id = Number(project.value);
      return selected;
    },
  };
}

function reviewDraft(draft) {
  const card = el("section", undefined, "panel opportunity-draft");
  card.append(el("h3", "审核资料"));
  const controls = [];
  for (const source of draft.sources) {
    const group = details(source.filename + " · " + source.facts.length + " 条候选");
    group.open = draft.sources.length === 1;
    for (const message of source.metadata?.notices || []) group.append(el("p", message, "muted"));
    for (const candidate of source.facts) {
      const control = reviewRow(candidate, source, draft.project_id);
      controls.push(control);
      group.append(control.row);
    }
    card.append(group);
  }
  const actions = el("div", undefined, "actions");
  if (controls.length) {
    const quick = el("div", undefined, "actions");
    quick.append(button("勾选核心资料", () => controls.forEach((control) => control.chooseCore())),
      button("取消全部勾选", () => controls.forEach((control) => control.clear())));
    card.insertBefore(quick, card.children[1]);
  }
  async function saveSelections() {
    const selections = controls.map((control) => control.selection()).filter(Boolean);
    if (!selections.length) throw new Error("请至少勾选一条需要保留的事实。");
    await api(draftPath(draft.draft_id) + "/apply", "POST", { selections });
    await refreshOverview();
  }
  const save = button("保存勾选事实", () => run(save, "正在保存审核结果…", async () => {
    await saveSelections();
    return "已保存审核结果。可以使用已确认的事实找岗位。";
  }));
  const searchAfterSave = button("保存并找岗位", () => run(searchAfterSave, "正在保存审核结果…", async () => {
    const form = id("bc-search-form");
    if (!form.reportValidity()) return "请先核对求职偏好。";
    await saveSelections();
    if (!overview.stats.confirmed) return "资料已保存。请至少确认一条经历后再搜索。";
    notice("审核结果已保存，正在查找招聘来源…");
    try {
      await searchJobs();
    } catch (error) {
      throw new Error("审核结果已保存。 " + error.message);
    }
  }));
  save.disabled = !controls.length;
  searchAfterSave.disabled = !controls.length;
  const discard = button("丢弃草稿", () => {
    if (!window.confirm("丢弃这一批待审核资料？")) return;
    run(discard, "正在丢弃草稿…", async () => {
      await api(draftPath(draft.draft_id), "DELETE");
      await refreshOverview();
      return "草稿已丢弃。";
    });
  });
  actions.append(save, searchAfterSave, discard);
  card.append(actions);
  return card;
}

function fileForm(file) {
  const body = new FormData();
  body.append("file", file);
  return body;
}

onSubmit(id("bc-upload-form"), "正在提取资料，稍后可在页面上核对。", async () => {
  const files = Array.from(id("bc-files").files);
  const mb = 1024 * 1024;
  if (files.length > 8 || files.some((file) => file.size > 10 * mb)
    || files.reduce((size, file) => size + file.size, 0) > 30 * mb) {
    throw new Error("请选择不超过 8 份、单份不超过 10 MB、合计不超过 30 MB 的资料。");
  }
  const { draft_id: draftId } = await startDraft();
  const errors = [];
  for (const file of files) {
    try {
      await api(draftPath(draftId) + "/sources", "POST", fileForm(file));
    } catch (error) {
      errors.push(file.name + "：" + error.message);
    }
  }
  if (errors.length === files.length) await api(draftPath(draftId), "DELETE");
  else id("bc-upload-form").reset();
  await refreshOverview();
  if (errors.length) throw new Error("部分资料读取失败。 " + errors.join(" "));
  return "资料已提取，请勾选需要保存的事实。";
});

async function addStandaloneSource(payload, draftOptions = {}) {
  const { draft_id: draftId } = await startDraft(draftOptions);
  try {
    await api(draftPath(draftId) + "/sources", "POST", payload);
  } catch (error) {
    await api(draftPath(draftId), "DELETE").catch(() => {});
    throw error;
  }
  await refreshOverview();
  id("bc-drafts").scrollIntoView({ block: "nearest" });
  return "已提取候选事实，请审核并保存。";
}

onSubmit(id("bc-github-form"), "正在读取公开仓库的固定版本…", async () => {
  const outcome = await addStandaloneSource({ kind: "github", text: id("bc-github").value });
  id("bc-github-form").reset();
  return outcome;
});

onSubmit(id("bc-text-form"), "正在整理你的补充…", async () => {
  const outcome = await addStandaloneSource({ kind: "note", text: id("bc-note").value });
  id("bc-text-form").reset();
  return outcome;
});

function projectFact(fact) {
  const text = "#" + fact.fact_id + " " + fact.text;
  const item = details(text);
  item.addEventListener("toggle", async () => {
    if (!item.open || item.dataset.loaded) return;
    item.dataset.loaded = "true";
    try {
      const response = await api("/api/profile/facts/" + fact.fact_id + "/evidence");
      for (const evidence of response.evidence) {
        item.append(el("p", evidence.filename || evidence.source_filename || "", "muted"),
          el("blockquote", evidence.source_quote || evidence.quote || fact.source_quote));
        const link = externalLink(evidence.locator, "查看原始来源");
        if (link) item.append(link);
        else if (evidence.locator) item.append(el("p", evidence.locator, "muted"));
      }
    } catch (error) {
      notice(error.message, true);
      delete item.dataset.loaded;
    }
  });
  return item;
}

function renderQuestion(project, question) {
  const slot = id("bc-next-question");
  slot.hidden = !question;
  slot.replaceChildren();
  if (!question) return;
  const answer = el("textarea");
  answer.rows = 2;
  answer.maxLength = 3000;
  const save = button("审核我的回答", () => run(save, "正在整理你的回答…", async () => {
    if (!answer.value.trim()) throw new Error("请先输入回答。");
    return addStandaloneSource({ kind: "note", text: answer.value, project: project.title },
      { project_id: project.project_id, question: question.key });
  }));
  const skip = button("跳过", () => run(skip, "正在保存选择…", async () => {
    await api("/api/profile/projects/" + project.project_id + "/question-response", "POST", { key: question.key });
    renderQuestion(null, null);
    return "已跳过这条问题。";
  }));
  const actions = el("div", undefined, "actions");
  actions.append(save, skip);
  slot.append(el("h2", "可补充的项目细节"), el("p", project.title, "muted"), label(question.prompt, answer), actions);
}

function projectQuestion(project) {
  const open = button("查看下一条补充问题", () => run(open, "正在检查项目资料…", async () => {
    const { question } = await api("/api/profile/projects/" + project.project_id + "/next-question");
    if (!question) return "目前没有需要继续追问的事项。";
    renderQuestion(project, question);
    id("bc-next-question").scrollIntoView({ block: "nearest" });
  }));
  return open;
}

function projectCard(project) {
  const item = el("section", undefined, "opportunity-project");
  item.append(el("h3", project.title), el("p", `${project.fact_ids.length} 条事实 · ${project.source_ids.length} 份资料`, "muted"));
  const facts = overview.facts.filter((fact) => project.fact_ids.includes(fact.fact_id));
  for (const fact of facts) item.append(projectFact(fact));
  const tools = details("重命名、合并、拆分或迁移事实");
  const name = el("input");
  name.maxLength = 160;
  const target = projectSelect("选择目标项目", project.project_id);
  const rows = facts.map((fact) => {
    const check = el("input");
    check.type = "checkbox";
    tools.append(label("#" + fact.fact_id + " " + fact.text, check));
    return [fact.fact_id, check];
  });
  tools.append(label("新名称", name), label("目标项目", target));
  const toolActions = el("div", undefined, "actions");
  for (const [operation, caption] of [["rename", "重命名"], ["merge", "合并进目标项目"], ["split", "拆分到新项目"], ["move", "迁移所选事实"]]) {
    const action = button(caption, () => {
      if (!window.confirm(caption + "？可以在关联历史中查看并撤销。")) return;
      run(action, "正在更新项目…", async () => {
        const data = { operation, revision: project.revision };
        if (operation === "rename" || operation === "split") data.title = name.value.trim();
        if (operation === "merge" || operation === "move") data.target_project_id = Number(target.value);
        if (operation === "split" || operation === "move") data.fact_ids = rows.filter(([, check]) => check.checked).map(([fact]) => fact);
        await api("/api/profile/projects/" + project.project_id, "PATCH", data);
        await refreshOverview();
        return "项目已更新。";
      });
    });
    toolActions.append(action);
  }
  tools.append(toolActions);
  item.append(tools, projectQuestion(project));
  return item;
}

function renderProjects() {
  const list = id("bc-project-list");
  list.replaceChildren();
  for (const project of overview.projects) list.append(projectCard(project));
  const assigned = new Set(overview.projects.flatMap((item) => item.fact_ids));
  const unassigned = overview.facts.filter((fact) => fact.category === "project" && !assigned.has(fact.fact_id));
  if (unassigned.length) {
    const selectFacts = details("把档案中的既有事实整理成项目");
    const controls = unassigned.map((fact) => {
      const check = el("input");
      check.type = "checkbox";
      selectFacts.append(label("#" + fact.fact_id + " " + fact.text, check));
      return [fact.fact_id, check];
    });
    const name = el("input");
    name.maxLength = 160;
    const create = button("用所选事实建立项目", () => run(create, "正在建立项目…", async () => {
      const factIds = controls.filter(([, input]) => input.checked).map(([factId]) => factId);
      await api("/api/profile/projects", "POST", { operation: "create", title: name.value.trim(), fact_ids: factIds });
      await refreshOverview();
      return "项目已建立，原事实和出处继续保留。";
    }));
    selectFacts.append(label("项目名称", name), create);
    list.append(selectFacts);
  }
  if (!overview.projects.length && !unassigned.length) list.append(el("p", "导入并审核带项目的资料后，可在此管理项目。"));
  if (overview.histories?.length) {
    const labels = { create: "新建项目", rename: "重命名", merge: "合并项目", split: "拆分项目", move: "迁移事实" };
    const log = details("项目关联历史");
    for (const event of overview.histories) {
      const line = el("div", undefined, "opportunity-row");
      line.append(el("p", (labels[event.operation] || event.operation) + " · #" + event.event_id));
      for (const project of event.projects || []) {
        const transition = [project.before_title, project.after_title].filter(Boolean).join(" → ");
        line.append(el("p", transition + " · " + project.before_count + " → " + project.after_count + " 条事实", "muted"));
      }
      const undo = button("撤销此操作", () => {
        if (!window.confirm("撤销这次项目归属变更？")) return;
        run(undo, "正在恢复项目归属…", async () => {
          await api("/api/profile/projects/1", "PATCH", { operation: "undo", event_id: event.event_id });
          await refreshOverview();
          return "已恢复项目归属。";
        });
      });
      if (event.undone) line.append(el("p", "已撤销", "muted"));
      else line.append(undo);
      log.append(line);
    }
    list.append(log);
  }
}

async function refreshOverview(initial = false) {
  overview = await api("/api/career/overview");
  window.CareerV1.guide(overview.stats.facts);
  const { facts, confirmed } = overview.stats;
  id("career-profile-count").textContent = facts
    ? `${confirmed} 条已确认 · ${facts - confirmed} 条待核对。岗位匹配仅使用已确认事实。`
    : "可以先上传一份简历。系统会自动整理材料供你核对。";
  const drafts = await Promise.all(overview.drafts.map((draft) => draft.sources ? draft : api(draftPath(draft.draft_id))));
  id("bc-drafts").replaceChildren(...drafts.map(reviewDraft));
  renderProjects();
  const suggested = overview.suggested_question;
  renderQuestion(suggested?.project, suggested?.question);
  if (initial) restoreOptions();
}

const inputLists = {
  cities: "bc-cities",
  industries: "bc-industry",
  skills: "bc-technology",
};

function fieldList(key) {
  return id(inputLists[key]).value.split(/[，,、]/).map((value) => value.trim()).filter(Boolean);
}

function numberOrNull(name) {
  const value = id(name).value;
  return value ? Number(value) : null;
}

function searchOptions() {
  const salary = numberOrNull("bc-salary");
  return {
    profile: {
      degree: id("bc-degree").value || null,
      institution_type: id("bc-institution").value || null,
      degree_origin: id("bc-degree-origin").value || null,
      major: id("bc-major").value.trim() || null,
      experience_years: numberOrNull("bc-experience"),
      graduation_year: numberOrNull("bc-year"),
      days_per_week: numberOrNull("bc-days"),
      months: numberOrNull("bc-months"),
      cities: fieldList("cities"),
    },
    preferences: {
      directions: Array.from(id("bc-directions").querySelectorAll("input:checked"), (item) => item.value),
      industries: fieldList("industries"), skills: fieldList("skills"),
      employment_type: id("bc-type").value || null,
      salary_min: salary, salary_unit: salary ? id("bc-salary-unit").value : null,
    },
  };
}

function restoreOptions() {
  const { preferences = {}, profile = {} } = overview.job_options || {};
  const directions = id("bc-directions");
  for (const [value, text] of Object.entries(overview.directions)) {
    const choice = el("input");
    choice.type = "checkbox";
    choice.value = value;
    choice.checked = (preferences.directions || []).includes(value);
    directions.append(label(text + " ", choice));
  }
  for (const [field, name] of Object.entries(inputLists)) {
    id(name).value = (profile[field] || preferences[field] || []).join("、");
  }
  const values = {
    "bc-type": preferences.employment_type, "bc-degree": profile.degree, "bc-year": profile.graduation_year,
    "bc-institution": profile.institution_type, "bc-degree-origin": profile.degree_origin,
    "bc-major": profile.major, "bc-experience": profile.experience_years,
    "bc-days": profile.days_per_week, "bc-months": profile.months, "bc-salary": preferences.salary_min,
    "bc-salary-unit": preferences.salary_unit || "day",
  };
  for (const [name, value] of Object.entries(values)) id(name).value = value ?? "";
}

const verificationLabels = { verified: "已验证", pending: "待验证", expired: "失效", demo: "虚构示例" };
const employmentLabels = { internship: "实习", full_time: "全职" };
const sourceLabels = {
  official: "企业官网", public_page: "公开页面", user_provided: "用户提供",
  user_edited: "用户编辑", snapshot: "历史快照", none: "用户提供",
};
const evidenceLabels = { demonstrated: "有实践依据", declared: "档案自述", related: "相关证据" };

function displayTime(value) {
  const date = new Date(value);
  return value && !Number.isNaN(date.getTime()) ? date.toLocaleString("zh-CN") : "";
}

function matchDetail(title, items) {
  const content = details(title);
  for (const item of items) {
    const row = el("div", undefined, "opportunity-row");
    row.append(el("h4", item.skill));
    if (item.jd_evidence) row.append(el("blockquote", item.jd_evidence));
    if (item.status) row.append(el("p", item.status, "muted"));
    for (const fact of item.facts || []) {
      const heading = ["事实 #" + fact.fact_id, fact.project, evidenceLabels[fact.status],
        fact.source_filename, fact.source_line ? "提取行 " + fact.source_line : ""].filter(Boolean).join(" · ");
      row.append(el("p", heading, "muted"), el("blockquote", fact.evidence));
      if (fact.source_quote && fact.source_quote !== fact.evidence) {
        row.append(details("查看档案原文", el("blockquote", fact.source_quote)));
      }
    }
    content.append(row);
  }
  return content;
}

function renderJob(job) {
  const card = el("article", undefined, "panel opportunity-card");
  card.append(el("h3", job.title), el("p", [job.company, job.location || "工作地点未说明", employmentLabels[job.employment_type] || "类型待确认",
    job.direction_label].filter(Boolean).join(" · "), "muted"));
  if (job.salary) card.append(el("p", "JD 薪资 · " + job.salary));
  if (job.recommendation_tier && job.verification === "verified") card.append(el("p", job.recommendation_tier));
  let verification = verificationLabels[job.verification] || "待验证";
  if (job.cached) verification = "上次记录：" + verification;
  const grade = job.source_grade ? job.source_grade + " 级来源" : "";
  const market = { china: "中国地区入口", global: "全球或海外入口" }[job.source_scope];
  card.append(el("p", [verification, sourceLabels[job.source_type], grade, market, displayTime(job.checked_at)].filter(Boolean).join(" · "),
    job.verification === "verified" ? "opportunity-verified" : "opportunity-pending"));
  if (job.verification_note) card.append(el("p", job.verification_note, "muted"));
  if (job.eligibility) {
    card.append(el("p", job.eligibility.status, job.eligibility.status.includes("不符合") ? "danger" : ""));
    const conditions = job.eligibility.conditions || [];
    const visible = conditions.filter((row) => ["学历", "毕业届次", "实习时长"].includes(row.label));
    if (visible.length) {
      const brief = el("ul", undefined, "muted");
      for (const row of visible) {
        brief.append(el("li", row.label + " · " + (row.required || row.status) + " · " + row.status));
      }
      card.append(brief);
    }
    const check = details("查看招聘硬性条件", ...conditions.map((condition) => {
      const row = el("div", undefined, "opportunity-row");
      row.append(el("p", condition.label + " · " + condition.status));
      if (condition.jd_evidence) row.append(el("blockquote", condition.jd_evidence));
      return row;
    }));
    card.append(check);
  }
  if (job.dimensions) {
    const caption = job.known_weight ? `有依据的匹配分 ${job.score}/100 · 可评分权重 ${job.known_weight}%`
      : "现有资料不足，匹配度待核对";
    card.append(el("p", caption));
    const scores = el("dl", undefined, "opportunity-scores");
    for (const dimension of Object.values(job.dimensions)) {
      const item = el("div");
      item.append(el("dt", dimension.label), el("dd", dimension.points === null
        ? "待核对" : dimension.points + " / " + dimension.weight));
      scores.append(item);
    }
    if (job.why?.length) card.append(el("p", job.why.join(" "), "muted"));
    card.append(details("各维度评分", scores));
  }
  if (job.jd) card.append(details("查看完整 JD", el("blockquote", job.jd)));
  if (job.matched?.length) card.append(matchDetail("查看技能匹配证据", job.matched));
  if (job.project_matches?.length) card.append(matchDetail("查看项目匹配证据", job.project_matches));
  if (job.experience_matches?.length) card.append(matchDetail("查看工作与实习证据", job.experience_matches));
  if (job.gaps?.length) card.append(matchDetail("查看档案证据缺口", job.gaps));
  const actions = el("div", undefined, "actions");
  const origin = externalLink(job.url, "打开原始招聘链接");
  if (origin) actions.append(origin);
  if (job.job_id && job.jd_version_id && job.jd && job.verification !== "expired") {
    const target = new URLSearchParams({ job_id: job.job_id, jd_version_id: job.jd_version_id });
    const handoff = el("a", "定制这个岗位的简历");
    handoff.href = window.CareerV1.url("/career/resumes?" + target);
    actions.append(handoff);
    const track = button("加入投递记录", () => run(track, "正在保存投递记录…", async () => {
      await api("/api/career/applications", "POST", { job_id: job.job_id, jd_version_id: job.jd_version_id });
      track.textContent = "已加入投递记录";
      return "已加入投递记录。";
    }));
    actions.append(track);
  }
  if (job.job_id && job.jd_version_id && job.verification !== "expired") {
    const save = button(job.favorite ? "取消收藏" : "收藏岗位", () => run(save, "正在更新收藏…", async () => {
      const { favorite } = await api("/api/career/opportunities/" + job.job_id + "/favorite", "POST",
        { favorite: !job.favorite, jd_version_id: job.jd_version_id });
      job.favorite = favorite;
      save.textContent = favorite ? "取消收藏" : "收藏岗位";
      await refreshFavorites();
      return favorite ? "已收藏岗位。" : "已取消收藏。";
    }));
    actions.append(save);
  }
  card.append(actions);
  return card;
}

function renderResults(result) {
  id("bc-results").hidden = false;
  const info = id("bc-search-explanation");
  const lines = (result.directions || []).map((direction) => direction.label);
  const notices = result.notices || [];
  info.textContent = [...(lines.length ? ["本次方向：" + lines.join("、")] : []), ...notices].join(" ");
  id("bc-recommendations").replaceChildren(...result.results.map(renderJob));
  if (!result.results.length) id("bc-recommendations").append(el("p", "当前没有符合条件且可验证的推荐。", "panel muted"));
  const others = [...(result.excluded || []), ...(result.pending || []), ...(result.expired || [])];
  id("bc-other-results").hidden = !others.length;
  id("bc-other-results").open = !result.results.length && others.length > 0;
  id("bc-excluded").replaceChildren(...others.map(renderJob));
  id("bc-results-title").focus();
}

async function refreshFavorites() {
  const { results } = await api("/api/career/opportunities/favorites");
  id("bc-saved-jobs").replaceChildren(...results.map(renderJob));
  if (!results.length) id("bc-saved-jobs").append(el("p", "暂无收藏。", "muted"));
}

async function searchJobs() {
  if (!overview.stats?.confirmed) throw new Error("请先在上方审核并确认至少一条经历。");
  const result = await api("/api/career/opportunities/search", "POST", searchOptions());
  renderResults(result);
}

onSubmit(id("bc-search-form"), "正在按多个方向查找招聘来源，请稍候…", searchJobs);

onSubmit(id("bc-target-form"), "正在核对岗位原文和已确认档案…", async () => {
  const file = id("bc-jd-file").files[0];
  let jd = id("bc-jd").value.trim();
  if (file) {
    ({ jd } = await api("/api/career/opportunities/document", "POST", fileForm(file)));
    id("bc-jd").value = jd;
  }
  const result = await api("/api/career/opportunities/analyze", "POST", {
    ...searchOptions(), jd, title: id("bc-job-title").value.trim(), url: id("bc-job-url").value.trim(),
  });
  renderResults(result);
});

Promise.all([refreshOverview(true), refreshFavorites()]).catch((error) => notice(error.message, true));
