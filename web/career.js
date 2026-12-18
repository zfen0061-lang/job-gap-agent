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
    id("career-next-steps").hidden = false;
    return "已保存审核结果。现在可以去看阶段诊断、找岗位或定制简历。";
  }));
  const searchAfterSave = button("保存并找岗位", () => run(searchAfterSave, "正在保存审核结果…", async () => {
    const form = id("bc-search-form");
    if (!form.reportValidity()) return "请先核对求职偏好。";
    await saveSelections();
    if (!overview.stats.confirmed) return "资料已保存。请至少确认一条经历后再搜索。";
    history.pushState(null, "", "#job-search");
    showPane();
    window.scrollTo(0,0);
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
  id("bc-drafts").scrollIntoView({block:"start"});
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
  overview = await api("/api/career/overview?coverage=v32");
  describePane();
  id("intake-hint").hidden = !!overview.stats.confirmed;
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
  renderCareerPortrait(initial ? overview.portrait : await api("/api/career/portrait", "POST", searchOptions()));
}

const excludedDirections = new Set();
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
  const preference = (key) => id(key).value ? id(key).value === "yes" : null;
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
      school_name: id("bc-school").value.trim() || null,
      school_country: id("bc-country").value.trim() || null,
      degree_name: id("bc-degree-name").value.trim() || null,
      graduation_month: numberOrNull("bc-graduation-month"),
      academic_track: id("bc-track").value || null,
      career_stage: id("bc-stage").value || null,
    },
    preferences: {
      directions: Array.from(id("bc-directions").querySelectorAll("input:checked"), (item) => item.value),
      excluded_directions: [...excludedDirections],
      scoring_version: id("bc-scoring").value,
      industries: [...new Set([...fieldList("industries"),
        ...id("bc-extra-industry").value.split(/[，,、]/).map((value) => value.trim()).filter(Boolean)])].slice(0,10),
      skills: fieldList("skills"),
      company_id: id("bc-company").value || null,
      expand_regions: id("bc-expand-regions").checked,
      include_related: id("bc-include-related").checked,
      company_types: id("bc-company-type").value ? [id("bc-company-type").value] : [],
      cross_discipline: preference("bc-cross"), travel: preference("bc-travel"),
      remote: preference("bc-remote"), relocation: preference("bc-relocation"),
      employment_type: id("bc-type").value || null,
      salary_min: salary, salary_unit: salary ? id("bc-salary-unit").value : null,
    },
  };
}

function restoreOptions() {
  const { preferences = {}, profile = {} } = overview.job_options || {};
  const company = id("bc-company");
  if (preferences.company_id && !Array.from(company.options).some((entry) => entry.value === preferences.company_id)) {
    company.append(option(preferences.company_id, "上次指定的企业"));
  }
  company.value = preferences.company_id || "";
  id("bc-expand-regions").checked = Boolean(preferences.expand_regions);
  id("bc-include-related").checked = Boolean(preferences.include_related);
  id("bc-extra-industry").value = "";
  const directions = id("bc-directions");
  excludedDirections.clear();
  for (const value of preferences.excluded_directions || []) excludedDirections.add(value);
  directions.querySelectorAll("details").forEach((group) => group.remove());
  const unused = new Set(Object.keys(overview.directions));
  function pick(value) {
    const choice = el("input");
    choice.type = "checkbox";
    choice.value = value;
    choice.checked = (preferences.directions || []).includes(value);
    choice.addEventListener("change", () => {
      if (directions.querySelectorAll("input:checked").length > 6) {
        choice.checked = false;
        id("career-progress").textContent = "最多同时搜索 6 个求职方向。";
      }
      if (choice.checked) excludedDirections.delete(value);
      syncDirectionButtons();
    });
    return label(overview.directions[value] + " ", choice);
  }
  for (const group of overview.career_groups || []) {
    const choices = [...new Set(group.fields.flatMap((field) => field.directions))].filter((role) => unused.delete(role));
    if (choices.length) directions.append(details(group.label, ...choices.map(pick)));
  }
  if (unused.size) directions.append(details("其他方向", ...[...unused].map(pick)));
  for (const [field, name] of Object.entries(inputLists)) {
    id(name).value = (profile[field] || preferences[field] || []).join("、");
  }
  const values = {
    "bc-type": preferences.employment_type, "bc-degree": profile.degree, "bc-year": profile.graduation_year,
    "bc-institution": profile.institution_type, "bc-degree-origin": profile.degree_origin,
    "bc-major": profile.major, "bc-experience": profile.experience_years,
    "bc-days": profile.days_per_week, "bc-months": profile.months, "bc-salary": preferences.salary_min,
    "bc-salary-unit": preferences.salary_unit || "day",
    "bc-scoring": preferences.scoring_version || "v3.0",
  };
  for (const [name, value] of Object.entries(values)) id(name).value = value ?? "";
  for (const [name, value] of Object.entries({
    "bc-school": profile.school_name, "bc-country": profile.school_country,
    "bc-degree-name": profile.degree_name, "bc-graduation-month": profile.graduation_month,
    "bc-track": profile.academic_track, "bc-stage": profile.career_stage
  })) id(name).value = value ?? "";
  id("bc-company-type").value = preferences.company_types?.[0] || "";
  for (const [element, key] of Object.entries({
    "bc-cross":"cross_discipline", "bc-travel":"travel", "bc-remote":"remote", "bc-relocation":"relocation",
  })) {
    id(element).value = preferences[key] == null ? "" : preferences[key] ? "yes" : "no";
  }
  const chosen = new URLSearchParams(location.search).get("direction");
  if (chosen && Array.from(directions.querySelectorAll("input")).some((input) => input.value === chosen)) {
    for (const input of directions.querySelectorAll("input")) input.checked = input.value === chosen;
    excludedDirections.delete(chosen);
  }
}

const verificationLabels = { verified: "已验证", pending: "待验证", expired: "失效", demo: "虚构示例" };
const employmentLabels = { internship: "实习", full_time: "全职" };
const sourceLabels = {
  official: "企业官网", public_page: "公开页面", user_provided: "用户提供",
  user_edited: "用户编辑", snapshot: "历史快照", none: "用户提供",
};
const evidenceLabels = { demonstrated: "有实践依据", declared: "档案自述", related: "相关证据" };
const degreeLabels = { vocational: "中职", associate: "专科", bachelor: "本科", master: "硕士", doctor: "博士" };

function portraitSources(title, facts) {
  const list = el("ul");
  for (const fact of facts) list.append(el("li", `事实 #${fact.fact_id} · ${fact.evidence}`));
  return details(title, list);
}

function syncDirectionButtons() {
  for (const row of id("career-portrait-directions").querySelectorAll("[data-direction]")) {
    const choice = Array.from(id("bc-directions").querySelectorAll("input")).find((item) => item.value === row.dataset.direction);
    row.querySelector("[data-choice]").textContent = choice?.checked ? "已选中" : "加入搜索";
    row.querySelector("[data-choice]").disabled = Boolean(choice?.checked);
  }
}

function renderCareerPortrait(portrait) {
  if (!portrait) return;
  const summary = [
    `${portrait.confirmed_count} 条已确认事实`, degreeLabels[portrait.degree],
    portrait.graduation_year ? portrait.graduation_year + " 届" : "",
    portrait.education_profile?.school_name, portrait.education_profile?.school_country,
    ...(portrait.majors || []).map((major) => major.name + (major.source === "manual" ? "（手动修正）" : "")),
  ].filter(Boolean);
  id("career-portrait-summary").textContent = summary.join(" · ");
  const sections = [
    ["学历、学校与专业", portrait.sections.education], ["项目经历", portrait.sections.project],
    ["实习经历", portrait.sections.internship], ["工作经历", portrait.sections.work],
    ["技能和工具原文", portrait.sections.skill], ["语言相关原文", portrait.capabilities.languages],
    ["证书相关原文", portrait.capabilities.credentials], ["作品相关原文", portrait.capabilities.portfolio],
  ];
  id("career-portrait-facts").replaceChildren(...sections.filter(([, facts]) => facts.length)
    .map(([title, facts]) => portraitSources(title, facts)));
  const cards = id("career-portrait-directions");
  cards.replaceChildren();
  for (const direction of portrait.directions) {
    if (excludedDirections.has(direction.id)) continue;
    const card = el("article", undefined, "career-direction");
    card.dataset.direction = direction.id;
    card.append(el("h4", direction.label), el("p", direction.reason, "muted"));
    if (direction.evidence.length) card.append(portraitSources("查看方向依据", direction.evidence));
    const actions = el("div", undefined, "actions");
    const choice = () => Array.from(id("bc-directions").querySelectorAll("input")).find((item) => item.value === direction.id);
    const select = button("加入搜索", () => {
      const input = choice();
      if (!input) return;
      input.checked = true;
      input.dispatchEvent(new Event("change"));
    });
    select.dataset.choice = "";
    const hide = button("移除方向", () => {
      excludedDirections.add(direction.id);
      if (choice()) choice().checked = false;
      card.remove();
      id("career-reset-directions").disabled = false;
      if (!cards.childElementCount) cards.append(el("p", "可在搜索设置里手动选择职业方向。", "muted"));
    });
    hide.setAttribute("aria-label", "移除方向 " + direction.label);
    actions.append(select, hide);
    card.append(actions);
    cards.append(card);
  }
  if (!cards.childElementCount) cards.append(el("p", "可以先核对一项经历，或在搜索设置里手动选择职业方向。", "muted"));
  id("career-reset-directions").disabled = !excludedDirections.size;
  syncDirectionButtons();
}

async function refreshDirections() {
  const options = searchOptions();
  options.preferences.directions = [];
  renderCareerPortrait(await api("/api/career/portrait", "POST", options));
  return "已用当前专业和已确认档案重新识别方向。";
}

const refreshDirectionsButton = id("career-refresh-directions");
refreshDirectionsButton.addEventListener("click", () => run(refreshDirectionsButton, "正在读取本机档案…", refreshDirections));
const resetDirectionsButton = id("career-reset-directions");
resetDirectionsButton.addEventListener("click", () => run(resetDirectionsButton, "正在恢复方向…", async () => {
  excludedDirections.clear();
  return refreshDirections();
}));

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
  const [verdict, reason, kind] = JobBrowser.advice(job);
  const decision = el("div", undefined, "decision " + kind);
  decision.append(el("strong", verdict), el("p", reason));
  const supported = job.application_strategy?.supported || (job.matched || [])
    .filter(item => item.facts?.some(fact => fact.status === "demonstrated")).map(item => item.skill);
  if (supported.length) decision.append(el("p", "有实践依据 · " + supported.slice(0,5).join("、")));
  const risks = (job.eligibility?.conditions || []).filter(row => row.status === "待确认" && row.jd_evidence);
  if (risks.length) decision.append(el("p", "需要核实 · " + risks.map(row => row.label).join("、")));
  if (job.gaps?.length) decision.append(el("p", "档案暂未体现 · " + job.gaps.slice(0,4).map(row => row.skill).join("、")));
  card.append(decision);
  if (job.cached && job.jd && !job.matched) {
    const check = el("button", "用当前档案核对收藏的 JD", "secondary");
    check.onclick = async () => {
      check.disabled = true;
      try {
        const latest = await api("/api/career/opportunities/" + job.job_id + "/evidence", "POST",
          {jd_version_id:job.jd_version_id});
        card.replaceWith(renderJob({...job,...latest}));
      } catch (error) { check.disabled = false; notice(error.message, true); }
    };
    card.append(check);
  }
  const example = job.matched?.find(item => item.jd_evidence &&
    item.facts?.some(fact => fact.status === "demonstrated" && fact.evidence));
  if (example) {
    const proof = example.facts.find(fact => fact.status === "demonstrated" && fact.evidence);
    const pair = el("div", undefined, "evidence-pair");
    for (const [title, quote] of [["岗位要求 · " + example.skill, example.jd_evidence],
        ["我的经历 · #" + proof.fact_id, proof.evidence]]) {
      const side = el("div");
      side.append(el("strong", title), el("p", quote));
      pair.append(side);
    }
    card.append(pair);
  }
  const sourceInfo = details("招聘来源与核验记录");
  let verification = verificationLabels[job.verification] || "待验证";
  if (job.cached) verification = "上次记录：" + verification;
  const grade = job.source_grade ? job.source_grade + " 级来源" : "";
  const market = { china: "中国地区入口", global: "全球或海外入口" }[job.source_scope];
  card.append(el("p", [verification, sourceLabels[job.source_type], grade, market, displayTime(job.checked_at)].filter(Boolean).join(" · "),
    job.verification === "verified" ? "opportunity-verified" : "opportunity-pending"));
  if (job.verification_note) sourceInfo.append(el("p", job.verification_note, "muted"));
  const fresh = job.freshness;
  if (fresh && job.url && job.verification !== "demo") {
    const labels = {fresh:"近 3 天已核验", recheck:"建议重新核验", stale:"近期未核验 · 请重新核验",
      archived:"历史快照 · 投递前请重新核验",
      expired:"官网确认关闭", missing:"职位链接未找到", unknown:"当前状态无法确认"};
    sourceInfo.append(details(labels[fresh.state] || "核验记录",
      el("p", "首次发现 · " + (displayTime(fresh.first_seen_at) || "未记录")),
      el("p", "最近核验 · " + (displayTime(fresh.last_checked_at) || "未记录")),
      el("p", "最近成功读取 · " + (displayTime(fresh.last_read_at) || "未记录")),
      el("p", fresh.jd_changed ? "官方 JD 与上次读取不同。历史版本已保留。" : "系统核验时间与招聘发布时间分别记录。")));
  }
  if (job.previous_jd) sourceInfo.append(details("对比两个 JD 版本", el("h4", "此前查看的版本"),
    el("blockquote", job.previous_jd), el("h4", "本次官网读取的版本"), el("blockquote", job.jd)));
  if (job.source_status) {
    const source = job.source_status;
    const state = [
      source.company_entry === "verified" ? "企业入口已核验" : "企业入口待核验",
      {public_job_confirmed: "已确认公开岗位", expired: "岗位已失效", unconfirmed: "岗位待验证"}[source.opening],
      {official_read: "官方 JD 已读取", unconfirmed_excerpt: "正文待复核", unavailable: "未读到正文"}[source.jd],
    ];
    sourceInfo.append(el("p", state.join(" · "), "muted"));
    const proof = externalLink(job.source_evidence_url, "核对招聘来源依据");
    if (proof) sourceInfo.append(proof);
  }
  card.append(sourceInfo);
  const conditionsPanel = details("资格条件与评分依据");
  if (job.eligibility) {
    conditionsPanel.append(el("p", job.eligibility.status, job.eligibility.status.includes("不符合") ? "danger" : ""));
    const conditions = job.eligibility.conditions || [];
    const checked = conditions.filter((row) => row.status === "符合" && row.jd_evidence);
    if (checked.length) conditionsPanel.append(el("p", "已满足 · " + checked.map((row) => row.label).join("、")));
    const missing = conditions.filter((row) => row.status === "未说明");
    if (missing.length) conditionsPanel.append(el("p", "JD 未披露 · " + missing.map((row) => row.label).join("、"), "muted"));
    const visible = conditions.filter((row) => ["学历", "毕业届次", "实习时长"].includes(row.label));
    if (visible.length) {
      const brief = el("ul", undefined, "muted");
      for (const row of visible) {
        brief.append(el("li", row.label + " · " + (row.required || row.status) + " · " + row.status));
      }
      conditionsPanel.append(brief);
    }
    const check = details("查看招聘硬性条件", ...conditions.map((condition) => {
      const row = el("div", undefined, "opportunity-row");
      row.append(el("p", condition.label + " · " + condition.status));
      if (condition.jd_evidence) row.append(el("blockquote", condition.jd_evidence));
      return row;
    }));
    conditionsPanel.append(check);
  }
  const score = job.career_match || job;
  if (score.dimensions) {
    const caption = score.known_weight ? `有依据的匹配分 ${score.score}/100 · 可评分权重 ${score.known_weight}%`
      : "现有资料不足，匹配度待核对";
    conditionsPanel.append(el("p", caption));
    const scores = el("dl", undefined, "opportunity-scores");
    for (const dimension of Object.values(score.dimensions)) {
      const item = el("div");
      item.append(el("dt", dimension.label), el("dd", dimension.points === null
        ? "待核对" : dimension.points + " / " + dimension.weight));
      scores.append(item);
    }
    if (job.why?.length) conditionsPanel.append(el("p", job.why.join(" "), "muted"));
    conditionsPanel.append(details("各维度评分", scores));
  }
  if (conditionsPanel.childElementCount > 1) card.append(conditionsPanel);
  if (job.jd) card.append(details("查看完整 JD", el("blockquote", job.jd)));
  if (job.matched?.length) card.append(matchDetail("查看技能匹配证据", job.matched));
  if (job.project_matches?.length) card.append(matchDetail("查看项目匹配证据", job.project_matches));
  if (job.experience_matches?.length) card.append(matchDetail("查看工作与实习证据", job.experience_matches));
  if (job.gaps?.length) {
    card.append(matchDetail("查看档案证据缺口", job.gaps));
  }
  const growth = job.growth_plan;
  if (growth?.transferable?.length) card.append(matchDetail("查看可迁移能力和证据", growth.transferable));
  if (growth?.project) {
    const project = growth.project;
    const steps = el("ol");
    for (const step of project.steps) steps.append(el("li", step));
    const section = details("查看岗位补强项目", el("h4", project.title),
      el("p", "建议工具 · " + project.tools.join("、")), steps, el("p", project.proof, "muted"));
    if (growth.needs_evidence?.length) section.firstElementChild.after(matchDetail("需要补充哪些证据", growth.needs_evidence));
    card.append(section);
  }
  const actions = el("div", undefined, "actions");
  const origin = externalLink(job.url, "打开原始招聘链接");
  if (origin) actions.append(origin);
  if (job.job_id && job.jd_version_id && job.jd && job.verification !== "expired" && job.freshness?.state !== "expired") {
    const target = new URLSearchParams({ job_id: job.job_id, jd_version_id: job.jd_version_id });
    const handoff = el("a", "定制这个岗位的简历");
    handoff.href = window.CareerV1.url("/career/resumes?" + target);
    handoff.className = kind === "skip" ? "" : "workspace-primary";
    actions.prepend(handoff);
    const diagnosis = el("a", "诊断这个岗位");
    diagnosis.href = window.CareerV1.url("/career/diagnosis?" + target);
    actions.append(diagnosis);
    const track = button("加入投递记录", () => run(track, "正在保存投递记录…", async () => {
      await api("/api/career/applications", "POST", { job_id: job.job_id, jd_version_id: job.jd_version_id });
      const link = el("a", "查看投递进度 →");
      link.href = window.CareerV1.url("/career/activity");
      track.replaceWith(link);
      return "已加入投递记录。";
    }));
    actions.append(track);
  }
  if (job.job_id && job.jd_version_id && job.verification !== "expired") {
    const save = button(job.favorite ? "取消收藏" : "收藏岗位", () => run(save, "正在更新收藏…", async () => {
      const { favorite } = await api("/api/career/opportunities/" + job.job_id + "/favorite", "POST",
        { favorite: save.dataset.saved !== "true", jd_version_id: job.jd_version_id });
      job.favorite = favorite;
      save.textContent = favorite ? "取消收藏" : "收藏岗位";
      await refreshFavorites();
      return favorite ? "已收藏岗位。" : "已取消收藏。";
    }));
    save.dataset.favorite = job.job_id;
    save.dataset.saved = String(Boolean(job.favorite));
    actions.append(save);
  }
  if (job.job_id && job.jd_version_id && job.verification !== "demo") {
    const base = "/api/career/opportunities/" + job.job_id;
    if (job.url && (job.source_type === "official" || job.source_grade)) {
      const recheck = button("重新核验", () => run(recheck, "正在核对官方招聘来源…", async () => {
        const { job: updated } = await api(base + "/recheck", "POST", {jd_version_id:job.jd_version_id});
        if (updated.verification === "verified" && job.jd && job.jd !== updated.jd) updated.previous_jd = job.jd;
        const destination = updated.verification === "expired" ? "expired" : updated.verification !== "verified"
          ? "pending" : updated.eligibility?.status === "不符合已披露条件" ? "excluded" : null;
        const previous = recommendedRows.findIndex((item) => item.job_id === job.job_id);
        if (previous >= 0) {
          if (destination) {
            recommendedRows.splice(previous, 1);
            jobGroups[destination] = [updated, ...(jobGroups[destination] || []).filter((item) => item.job_id !== job.job_id)];
            renderJobGroups(true);
          } else recommendedRows[previous] = updated;
          renderStrategy();
        } else if (!card.closest("#bc-saved-jobs")) card.replaceWith(renderJob(updated));
        await refreshFavorites();
        return updated.verification === "verified" ? "重新核验完成。" : updated.verification_note;
      }));
      actions.append(recheck);
    }
    const options = {interested:"有兴趣", not_interested:"不适合", not_aligned:"不符合个人规划", education:"学历不符合",
      location:"地点不合适", direction:"不考虑这个方向", applied:"已经申请", reported_closed:"发现已失效"};
    const select = el("select");
    select.setAttribute("aria-label", "岗位反馈");
    select.append(option("", "清除岗位反馈"));
    for (const [value, name] of Object.entries(options)) select.append(option(value, name));
    select.value = job.feedback || "";
    const feedback = button("保存反馈", () => run(feedback, "正在保存反馈…", async () => {
      const result = await api(base + "/feedback", "POST", {reason:select.value || null});
      job.feedback = result.reason;
      return result.hidden_from_search ? "已保存，下次搜索将隐藏此岗位。" : "已保存岗位反馈。";
    }));
    card.append(details("给这条岗位反馈", select, feedback));
  }
  card.insertBefore(actions, sourceInfo);
  return card;
}

let recommendedRows = [];
let jobGroups = {};
let selectedStrategy = "all";
const strategyFilters = id("bc-strategy-filters");
const strategyButtons = [...strategyFilters.querySelectorAll("button")];

function renderStrategy(reset = false) {
  for (const button of strategyButtons) button.setAttribute("aria-pressed", String(button.dataset.strategy === selectedStrategy));
  const visible = recommendedRows.filter((job) => selectedStrategy === "all" || job.application_strategy?.key === selectedStrategy);
  JobBrowser.render(id("bc-recommendations"), visible, renderJob, reset);
  id("bc-strategy-count").textContent = strategyFilters.hidden ? "" : `显示 ${visible.length} 条 · 分数表示资料证据覆盖`;
  if (!visible.length) id("bc-recommendations").append(el("p",
    selectedStrategy === "all" ? "当前没有符合条件且可验证的推荐。" : "该策略暂无岗位，可切换到其他分类。", "panel muted"));
}

for (const button of strategyButtons) button.addEventListener("click", () => {
  selectedStrategy = button.dataset.strategy;
  const url = new URL(location.href);
  if (selectedStrategy === "all") url.searchParams.delete("strategy");
  else url.searchParams.set("strategy", selectedStrategy);
  history.replaceState(null, "", url);
  renderStrategy();
});

const searchReasonLabels = {
  recommended:"有正式推荐依据", direction_reference:"只有方向参考，证据不足",
  evidence_gap:"未找到足够的岗位实践依据", hard_conflict:"明确硬条件冲突",
  experience_unconfirmed:"岗位已写明工作年限，仍需核对",
  source_unconfirmed:"来源或招聘状态待核验", no_jd:"没有可核对的 JD", expired:"官网已确认失效",
  title_unrelated:"标题与本次搜索方向不一致", user_preference:"按你的跨专业偏好排除",
  duplicate:"重复岗位", display_limit:"超过当前展示上限", hidden_feedback:"按你的反馈隐藏",
};
const sourceCheckLabels = {
  not_configured:"未启用可选网页索引", transport_error:"网络连接失败", body_limit:"正文超过读取上限",
  page_unavailable:"招聘页面未取得", http_403:"来源限制访问", http_429:"来源限流",
  http_301:"入口重定向未读取", http_302:"入口重定向未读取", limited:"来源限流",
  quota_insufficient:"公开搜索额度不足",
  tls_error:"TLS 连接失败", timeout:"招聘网站连接超时",
};

const scopeOptions = id("bc-expand");
let companyChoicesLoaded = false;
scopeOptions.addEventListener("toggle", async () => {
  if (!scopeOptions.open || companyChoicesLoaded) return;
  companyChoicesLoaded = true;
  try {
    const {companies} = await api("/api/career/companies?coverage=v32");
    const field = id("bc-company"), selected = field.value;
    field.replaceChildren(option("", "不限企业"), ...companies.filter((row) => row.status === "verified")
      .map((row) => option(row.id, row.name)));
    field.value = selected;
  } catch {
    companyChoicesLoaded = false;
    notice("企业列表暂未加载。可关闭后重新展开。", true);
  }
});

function renderSearchContext(result) {
  const section = id("bc-zero-context"), content = id("bc-zero-details");
  const summary = result.search_summary;
  section.hidden = !summary;
  section.open = !result.results.length;
  content.replaceChildren();
  if (section.hidden) return;
  id("bc-zero-title").textContent = result.results.length ? "本次搜索详情" : "这次没有正式推荐";
  content.append(el("p", "取得 " + summary.jd_read + " 条已核验 JD。"));
  if (summary.scope) {
    const scope = summary.scope, counts = el("ul", undefined, "opportunity-scope");
    for (const [title, value] of [
      ["企业资源库", scope.total], ["本轮纳入", scope.selected], ["实际请求", scope.requested],
      ["成功读取入口", scope.entry_read], ["取得职位候选", scope.postings], ["取得完整 JD", scope.jd],
      ["因读取问题未取得 JD", scope.failed], ["本轮未纳入", scope.not_selected],
    ]) counts.append(el("li", title + " · " + value + " 家"));
    content.append(counts, el("p", "复用的入口可计入成功读取。只有实际发出官网请求才计入实际请求。", "muted"));
  }
  content.append(button("扩大搜索范围", () => {
    scopeOptions.open = true;
    scopeOptions.scrollIntoView({block:"start"});
    scopeOptions.querySelector("summary").focus({preventScroll:true});
  }));
  if (summary.raw_candidates != null) content.append(el("p", "合并前 " + summary.raw_candidates + " 条候选。"));
  const active = (result.directions || []).map((item) => item.label);
  if (active.length) content.append(el("p", "本次方向 · " + active.join("、")));
  if (summary.entries.length) {
    const entries = el("ul");
    for (const entry of summary.entries) entries.append(el("li", entry.company + " · " + entry.location));
    content.append(details("查看本次选用的招聘入口", entries));
  }
  const reasons = el("ul");
  for (const [key, amount] of Object.entries(summary.reasons || {})) {
    if (!searchReasonLabels[key]) continue;
    reasons.append(el("li", searchReasonLabels[key] + " · " + amount + " 条"));
  }
  if (reasons.children.length) content.append(details("查看候选分流原因", reasons));
  else content.append(el("p", "这次没有读到可进入匹配的岗位，无法据此判断市场机会。"));
  const candidates = el("ul");
  for (const item of summary.candidates || []) {
    if (["recommended", "duplicate"].includes(item.state)) continue;
    const link = externalLink(item.url, item.title);
    const row = el("li");
    row.append(link || el("span", item.title), " · " + (searchReasonLabels[item.state] || item.state));
    if (item.verification_note && ["source_unconfirmed", "no_jd"].includes(item.state)) {
      row.append(el("p", item.verification_note, "muted"));
    }
    if (item.state === "experience_unconfirmed" && item.condition_evidence) {
      row.append(details("查看工作年限原文", el("blockquote", item.condition_evidence)));
    }
    if (item.state === "evidence_gap" && item.gaps?.length) {
      const gap = item.gaps[0];
      if (gap.jd_evidence) row.append(details("查看需要补证的岗位要求", el("blockquote", gap.jd_evidence)));
    }
    candidates.append(row);
  }
  if (candidates.children.length) content.append(details("查看候选岗位、原始链接和原因", candidates));
  if (summary.sources_to_check.length) {
    const issues = el("ul");
    for (const row of summary.sources_to_check) issues.append(el("li",
      row.name + " · " + (sourceCheckLabels[row.status] || row.status) + " · " + row.count + " 次"));
    content.append(details("查看未能读取的来源", issues));
  }
  if (summary.related?.evidence?.length) {
    const related = el("p", "相近方向 · " + summary.related.label + "。");
    const evidence = summary.related.evidence.map((ref) => ref.evidence).filter(Boolean);
    related.append("档案依据 · " + evidence.join("；"));
    content.append(related);
  }
  const gap = summary.candidates?.find((item) => item.verified_jd && item.gaps?.some((g) => g.jd_evidence));
  if (gap && !["hard_conflict", "expired"].includes(gap.state)) {
    const detail = gap.gaps.find((g) => g.jd_evidence);
    content.append(el("p", "建议核对是否已有 " + detail.skill + " 的实践证明。"));
    content.append(details("查看这项要求的 JD 原文", el("blockquote", detail.jd_evidence)));
  }
  if (summary.manual_jd) {
    const action = el("a", "带入目标岗位链接或 JD");
    action.href = "#job-target-title";
    content.append(action);
  }
}

// Keep both tasks in page memory only. No resume excerpts or JD text go into browser storage.
const taskResults = new Map();
function renderResults(result, source = "search-pane", focus = true) {
  taskResults.set(source, result);
  if (currentPane() !== source) return;
  selectedStrategy = source === "target-pane" ? "all" : new URLSearchParams(location.search).get("strategy") || "all";
  if (!strategyButtons.some(button => button.dataset.strategy === selectedStrategy)) selectedStrategy = "all";
  resultPane = source;
  id("bc-results").hidden = false;
  const info = id("bc-search-explanation");
  const lines = (result.directions || []).map((direction) => direction.label);
  const notices = result.notices || [];
  info.textContent = [...(lines.length ? ["本次方向：" + lines.join("、")] : []), ...notices].join(" ");
  recommendedRows = result.results;
  strategyFilters.hidden = !recommendedRows.some((job) => job.application_strategy);
  if (strategyFilters.hidden) selectedStrategy = "all";
  renderStrategy(true);
  renderSearchContext(result);
  id("bc-explore").hidden = !(result.explore || []).length;
  id("bc-explore-cards").replaceChildren(...(result.explore || []).map(renderJob));
  const stages = result.search_trace || [];
  id("bc-search-trace").hidden = !stages.length;
  const names = {profile:"职业画像", registry:"企业筛选", listing:"岗位发现", official_site:"企业招聘站", jd_read:"读取 JD",
    public_search:"公开搜索", official_api:"公开招聘 API", candidate_merge:"候选去重", ranking:"推荐排序",
    keywords:"岗位搜索词", source_entry:"招聘入口", listing_transport:"页面请求", listing_parse:"详情链接识别",
    api_transport:"接口请求", api_parse:"接口解析", detail_transport:"详情请求", detail_request:"岗位详情核验"};
  const statuses = {selected:"已选出", cache_hit:"复用近期入口", read:"读取成功", empty:"无索引结果",
    not_configured:"未配置", redirect_read:"已读取同一雇主的官方页面", no_matching_links:"没有找到该方向的可识别岗位链接", no_verified_rows:"本次未核验到职位",
    failed_request:"请求失败", quota_insufficient:"搜索额度不足", limited:"访问限流",
    network_or_size_limit:"未取得响应", unreadable:"JD 无法读取", no_recommendations:"无正式推荐",
    no_relevant_titles:"职位标题与查询方向不符", no_detail_links:"页面无可确认的详情链接",
    no_confirmed_details:"列表有候选，尚无通过核验的正文", page_unavailable:"页面未取得",
    invalid_payload:"响应格式不符", matched:"找到与方向相关的链接",
    attempted:"已尝试", ok:"取得响应", redirect:"收到重定向", ...sourceCheckLabels};
  const log = el("ul");
  for (const stage of stages) log.append(el("li", [names[stage.stage] || stage.stage, stage.host,
    statuses[stage.status] || stage.status, `${stage.input} → ${stage.output}`,
    stage.ms != null ? `${stage.ms} ms` : null].filter(Boolean).join(" · ")));
  id("bc-search-stages").replaceChildren(log);
  jobGroups = result;
  renderJobGroups(!result.results.length);
  if (focus) {
    id("bc-results-title").focus({preventScroll:true});
    id("bc-results-title").scrollIntoView({block:"start"});
  }
}

function renderJobGroups(open) {
  const grouped = [
    ["条件冲突", jobGroups.excluded || []], ["待核验岗位", jobGroups.pending || []], ["已失效记录", jobGroups.expired || []],
  ];
  const visible = grouped.filter(([, rows]) => rows.length);
  const panel = id("bc-other-results");
  panel.hidden = !visible.length;
  panel.open = Boolean(open && visible.length);
  id("bc-excluded").replaceChildren(...visible.map(([title, rows]) => {
    const section = el("section");
    section.append(el("h3", title), ...rows.map(renderJob));
    return section;
  }));
}

async function refreshFavorites() {
  const { results } = await api("/api/career/opportunities/favorites");
  JobBrowser.render(id("bc-saved-jobs"), results, renderJob);
  const saved = new Set(results.map(job => job.job_id));
  for (const result of taskResults.values()) {
    for (const key of ["results","explore","excluded","pending","expired"]) {
      for (const job of result[key] || []) job.favorite = saved.has(job.job_id);
    }
  }
  for (const control of document.querySelectorAll("[data-favorite]")) {
    control.dataset.saved = String(saved.has(control.dataset.favorite));
    control.textContent = saved.has(control.dataset.favorite) ? "取消收藏" : "收藏岗位";
  }
  if (!results.length) id("bc-saved-jobs").append(el("p", "暂无收藏。", "muted"));
}

async function searchJobs() {
  if (!overview.stats?.confirmed) throw new Error("请先在「整理资料」中确认至少一条经历。");
  const result = await api("/api/career/opportunities/search", "POST", searchOptions());
  renderResults(result);
}

onSubmit(id("bc-search-form"), "正在按多个方向查找招聘来源，请稍候…", searchJobs);

onSubmit(id("bc-target-form"), "正在核对岗位原文和已确认档案…", async () => {
  const file = id("bc-jd-file").files[0];
  let jd = id("bc-jd").value.trim();
  if (file) {
    ({ jd } = await api("/api/career/opportunities/document", "POST", fileForm(file)));
    id("bc-jd-file").value = "";
    id("bc-jd").value = jd;
  }
  const result = await api("/api/career/opportunities/analyze", "POST", {
    ...searchOptions(), jd, title: id("bc-job-title").value.trim(), url: id("bc-job-url").value.trim(),
  });
  renderResults(result, "target-pane");
});

let resultPane = null;
const paneIds = ["search-pane", "target-pane", "bc-favorites", "job-intake"];
const tabs = [...document.querySelectorAll(".job-tabs a")];
function currentPane() {
  if (["#career-projects","#bc-drafts"].includes(location.hash)) return "job-intake";
  return paneIds[tabs.findIndex(tab => tab.hash === location.hash)] || "search-pane";
}
function describePane() {
  const confirmed = overview.stats?.confirmed;
  const [title, description] = {
    "search-pane": ["发现岗位", confirmed ? "根据 " + confirmed + " 条已确认经历核对岗位要求。" : "确认一条经历后，就能按档案搜索。"],
    "target-pane": ["核对目标岗位", "输入招聘链接、粘贴原文或上传文件，任选一种。"],
    "bc-favorites": ["收藏的岗位", "收藏保留了当时的岗位说明，投递前请核对最新招聘状态。"],
    "job-intake": ["整理求职资料", "先核对原文，再选择要写进职业档案的内容。"]
  }[currentPane()];
  document.querySelector(".opportunity-header h1").textContent = title;
  document.title = title + " · Job Gap Agent";
  id("search-summary").textContent = description;
}
function showPane() {
  const pane = currentPane();
  describePane();
  paneIds.forEach((name,index) => {
    id(name).hidden = name !== pane;
    if (name === pane) tabs[index].setAttribute("aria-current","page");
    else tabs[index].removeAttribute("aria-current");
  });
  id("bc-results").hidden = resultPane !== pane;
  if (pane !== resultPane && taskResults.has(pane)) renderResults(taskResults.get(pane), pane, false);
  if (location.hash === "#career-projects") id("career-projects").open = true;
}
function navigatePane() {
  showPane();
  if (!working) notice("");
  if (location.hash === "#bc-drafts" && id("bc-drafts").childElementCount)
    id("bc-drafts").scrollIntoView({block:"start"});
  else if (location.hash !== "#career-projects") window.scrollTo(0,0);
}
window.addEventListener("hashchange", navigatePane);
showPane();
Promise.all([refreshOverview(true), refreshFavorites()]).then(async () => {
  if (window.CareerV1.demo && new URLSearchParams(location.search).get("sample") === "1") {
    const url = new URL(location.href);
    url.searchParams.delete("sample");
    history.replaceState(null,"",url);
    await run(null, "正在载入虚构示例…", searchJobs);
  } else navigatePane();
}).catch((error) => notice(error.message, true));
