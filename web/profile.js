"use strict";

const categories = {
  basic: "基本信息",
  education: "教育经历",
  project: "项目经历",
  internship: "实习经历",
  work: "工作经历",
  skill: "技能",
  other: "其他资料",
};

const statuses = {
  source_backed: "待确认",
  repository_backed: "仓库来源待确认",
  user_confirmed: "已确认",
  inferred: "推断待确认",
  unknown: "待核实",
};
const detailLabels = {
  contribution: "个人贡献",
  challenge: "工程难点",
  outcome: "项目成果",
};
const maxSelection = 300;

const select = (id) => document.getElementById(id);
const form = select("career-import");
const fileInput = select("career-upload");
const status = select("career-status");
const clearButton = select("career-clear");
const search = select("career-search");
const categoryFilter = select("career-category");
const reviewFilter = select("career-review-filter");
const selectVisible = select("career-select-visible");
const confirmSelected = select("career-confirm-selected");
const deleteSelected = select("career-delete-selected");
const deleteDialog = select("career-delete-dialog");
const deleteInput = select("career-delete-input");
const collection = select("career-facts");
const selected = new Set();
let workspace = { facts: [], projects: [] };
let visibleFacts = [];
let busy = false;

function element(tag, content, className) {
  const result = document.createElement(tag);
  if (content !== undefined) result.textContent = content;
  if (className) result.className = className;
  return result;
}

function action(label, handler, className = "secondary") {
  const button = element("button", label, className);
  button.type = "button";
  button.addEventListener("click", handler);
  return button;
}

function announce(message, error = false) {
  status.textContent = message;
  status.classList.toggle("danger", error);
}

async function profileRequest(path = "", method = "GET", body) {
  const headers = window.CareerV1.headers();
  if (body && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const response = await fetch("/api/profile" + path, { method, headers, body, cache: "no-store" });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const error = new Error(payload.error || "档案操作失败，请重试。");
    error.status = response.status;
    throw error;
  }
  return response;
}

async function profileAPI(path, method, body) {
  const response = await profileRequest(path, method, body);
  if (response.status !== 204) return response.json();
}

async function runAction(button, work) {
  if (busy) return;
  busy = true;
  if (button) button.disabled = true;
  syncSelection();
  announce("正在处理…");
  try {
    const message = await work();
    await refresh();
    announce(message);
  } catch (error) {
    if (error.status === 409 || error.status === 404) {
      try {
        await refresh();
      } catch {
        announce(error.message + " 请刷新页面后重试。", true);
        return;
      }
    }
    announce(error.message, true);
  } finally {
    busy = false;
    if (button && button !== confirmSelected && button !== deleteSelected) button.disabled = false;
    syncSelection();
  }
}

function askDelete(title, description, phrase = "") {
  if (busy || deleteDialog.open) return Promise.resolve(false);
  select("career-delete-title").textContent = title;
  select("career-delete-description").textContent = description;
  select("career-delete-phrase").textContent = phrase;
  select("career-delete-challenge").hidden = !phrase;
  deleteInput.value = "";
  deleteInput.required = Boolean(phrase);
  deleteInput.setCustomValidity("");
  deleteDialog.returnValue = "";
  deleteDialog.showModal();
  return new Promise((resolve) => {
    deleteDialog.addEventListener("close", () => resolve(deleteDialog.returnValue === "confirmed"), { once: true });
  });
}

select("career-delete-cancel").addEventListener("click", () => deleteDialog.close("cancel"));
deleteInput.addEventListener("input", () => deleteInput.setCustomValidity(""));
deleteDialog.querySelector("form").addEventListener("submit", (event) => {
  const phrase = select("career-delete-phrase").textContent;
  if (phrase && deleteInput.value.trim() !== phrase) {
    event.preventDefault();
    deleteInput.setCustomValidity("请输入「" + phrase + "」。");
    deleteInput.reportValidity();
  }
});

function sourceItem(source) {
  const item = element("li");
  const name = element("p", source.filename, "career-source-name");
  const details = element("p", source.format.toUpperCase(), "muted");
  const remove = action("移除来源", async () => {
    const approved = await askDelete("移除资料来源？", source.filename + " 关联的事实、原文和修订将从档案删除。", "移除");
    if (!approved) return;
    runAction(remove, async () => {
      await profileAPI("/sources/" + source.source_id, "DELETE");
      return "已移除资料来源及其关联事实。";
    });
  }, "secondary career-danger career-source-remove");
  item.append(name, details, remove);
  return item;
}

function factEditor(fact, close) {
  const editor = element("form", undefined, "career-editor");
  const text = element("textarea");
  text.required = true;
  text.maxLength = 2000;
  text.rows = 3;
  text.value = fact.text;
  const category = element("select");
  for (const [key, label] of Object.entries(categories)) {
    const option = element("option", label);
    option.value = key;
    category.append(option);
  }
  category.value = fact.category;
  const experience = element("input");
  experience.maxLength = 160;
  experience.value = fact.experience;
  const actions = element("div", undefined, "actions");
  const save = element("button", "保存并确认");
  save.type = "submit";
  actions.append(save, action("取消", close));
  const fields = [["事实内容", text], ["类别", category], ["所属经历", experience]];
  for (const [label, control] of fields) {
    const wrapper = element("label", label);
    wrapper.append(control);
    editor.append(wrapper);
  }
  editor.append(actions);
  editor.addEventListener("submit", (event) => {
    event.preventDefault();
    runAction(save, async () => {
      await profileAPI("/facts/" + fact.fact_id, "PATCH", {
        revision: fact.revision,
        text: text.value,
        category: category.value,
        experience: experience.value,
      });
      return "已保存并确认，仍可查看导入时的原文。";
    });
  });
  return { editor, text };
}

function revisionHistory(fact) {
  const details = element("details", undefined, "career-proof career-history");
  const list = element("div");
  details.append(element("summary", "修订记录 · 当前第 " + fact.revision + " 版"), list);
  let loaded = false;
  details.addEventListener("toggle", async () => {
    if (!details.open || loaded) return;
    loaded = true;
    list.textContent = "正在读取…";
    try {
      const { revisions } = await profileAPI("/facts/" + fact.fact_id + "/history");
      list.replaceChildren();
      if (!revisions.length) list.append(element("p", "此前的档案未记录旧版本正文。", "muted"));
      for (const revision of revisions) {
        const timestamp = new Date(revision.updated_at);
        const summary = [
          "第 " + revision.revision + " 版",
          Number.isNaN(timestamp.getTime()) ? revision.updated_at : timestamp.toLocaleString(),
          categories[revision.category],
          revision.experience,
          statuses[revision.status],
        ].filter(Boolean).join(" · ");
        list.append(element("p", summary, "muted"), element("blockquote", revision.text));
      }
    } catch (error) {
      list.textContent = error.message;
      loaded = false;
    }
  });
  return details;
}

function factCard(fact, grouped = false) {
  const card = element("article", undefined, grouped ? "career-fact" : "panel career-fact");
  card.dataset.factId = fact.fact_id;
  const heading = element("div", undefined, "career-fact-head");
  const factSelect = element("input");
  factSelect.type = "checkbox";
  factSelect.dataset.selectFact = fact.fact_id;
  factSelect.setAttribute("aria-label", "选择事实 " + fact.text.slice(0, 80));
  factSelect.checked = selected.has(fact.fact_id);
  factSelect.addEventListener("change", () => {
    if (factSelect.checked && selected.size >= maxSelection) {
      factSelect.checked = false;
      announce("一次最多选择 " + maxSelection + " 条事实。", true);
      return;
    }
    if (factSelect.checked) selected.add(fact.fact_id);
    else selected.delete(fact.fact_id);
    syncSelection();
  });
  const confirmed = fact.status === "user_confirmed";
  const badge = element("span", statuses[fact.status] || "待核实", "career-fact-status");
  badge.classList.toggle("confirmed", confirmed);
  const content = element("div", undefined, "career-fact-content");
  if (fact.experience && (!grouped || fact.category !== "project")) {
    content.append(element("p", fact.experience, "career-experience"));
  }
  content.append(element("p", fact.text, "career-fact-text"));
  heading.append(factSelect, content, badge);
  const proof = element("details", undefined, "career-proof");
  proof.append(
    element("summary", "查看来源原文"),
    element("p", fact.source_filename + " · 提取文本第 " + fact.source_line + " 行", "muted"),
    element("blockquote", fact.source_quote),
  );
  const actions = element("div", undefined, "actions");
  const path = "/facts/" + fact.fact_id;
  if (!confirmed) {
    const confirm = action("确认", () => {
      runAction(confirm, async () => {
        await profileAPI(path, "PATCH", { revision: fact.revision });
        return "已确认这条事实。";
      });
    });
    actions.append(confirm);
  }
  const edit = action("修改", () => {
    const { editor, text } = factEditor(fact, () => {
      editor.remove();
      actions.hidden = false;
      edit.focus();
    });
    actions.hidden = true;
    card.append(editor);
    text.focus();
  });
  const remove = action("删除", async () => {
    if (!await askDelete("删除这条事实？", "这条事实及其修订记录将从档案删除。")) return;
    runAction(remove, async () => {
      await profileAPI(path, "DELETE");
      return "已删除这条事实。";
    });
  }, "secondary career-danger");
  actions.append(edit, remove);
  card.append(heading, proof);
  if (fact.revision > 1) card.append(revisionHistory(fact));
  card.append(actions);
  return card;
}

function syncSelection() {
  const selectable = visibleFacts.slice(0, maxSelection);
  selectVisible.disabled = !selectable.length || busy;
  selectVisible.checked = selectable.length > 0 && selected.size === selectable.length;
  selectVisible.indeterminate = selected.size > 0 && !selectVisible.checked;
  confirmSelected.disabled = busy || !visibleFacts.some(
    (fact) => selected.has(fact.fact_id) && fact.status !== "user_confirmed"
  );
  deleteSelected.disabled = busy || !selected.size;
  select("career-selection-count").textContent = visibleFacts.length
    ? `显示 ${visibleFacts.length} 条 · 已选 ${selected.size} 条` : "";
}

function projectCard(project, entries, sourceName) {
  const card = element("section", undefined, "panel career-project");
  const heading = element("div", undefined, "career-project-heading");
  const count = entries.length === project.fact_ids.length
    ? entries.length + " 条事实" : "显示 " + entries.length + " / " + project.fact_ids.length + " 条";
  heading.append(element("h4", project.title), element("p", sourceName + " · " + count, "muted"));
  const missing = project.missing_details.map((key) => detailLabels[key]);
  const completion = element("p", missing.length
    ? "当前资料未明确：" + missing.join("、")
    : "当前资料已提到个人贡献、工程难点和项目成果。",
  missing.length ? "career-completeness" : "career-completeness career-complete");
  card.append(heading, completion);
  for (const entry of entries) card.append(factCard(entry, true));
  return card;
}

function renderFacts() {
  const terms = search.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  visibleFacts = workspace.facts.filter((fact) => {
    if (categoryFilter.value && fact.category !== categoryFilter.value) return false;
    const confirmed = fact.status === "user_confirmed";
    if (reviewFilter.value && (reviewFilter.value === "confirmed") !== confirmed) return false;
    const searchable = [
      fact.text, fact.experience, fact.source_quote, fact.source_filename, categories[fact.category],
    ].join(" ").toLocaleLowerCase();
    return terms.every((term) => searchable.includes(term));
  });
  const visibleById = new Map(visibleFacts.map((fact) => [fact.fact_id, fact]));
  collection.replaceChildren();
  if (!visibleFacts.length) {
    const message = workspace.facts.length ? "没有符合当前搜索或筛选条件的事实。" :
      "导入一份简历后，可在这里查看和确认提取结果。";
    collection.append(element("p", message, "panel muted"));
  }
  for (const [key, label] of Object.entries(categories)) {
    const entries = visibleFacts.filter((fact) => fact.category === key);
    if (!entries.length) continue;
    const group = element("section", undefined, "career-group");
    group.append(element("h3", label));
    if (key === "project") {
      const grouped = new Set();
      for (const project of workspace.projects) {
        const matches = project.fact_ids.map((id) => visibleById.get(id)).filter(Boolean);
        if (!matches.length) continue;
        group.append(projectCard(project, matches, matches[0].source_filename));
        for (const fact of matches) grouped.add(fact.fact_id);
      }
      const unassigned = entries.filter((fact) => !grouped.has(fact.fact_id));
      if (unassigned.length) group.append(element("h4", "未归入具体项目", "career-unassigned"));
      for (const fact of unassigned) group.append(factCard(fact));
    } else {
      const bundle = element("div", undefined, "panel career-bundle");
      for (const fact of entries) bundle.append(factCard(fact, true));
      group.append(bundle);
    }
    collection.append(group);
  }
  syncSelection();
}

async function refresh() {
  workspace = await profileAPI("?view=workspace");
  const { stats, sources, facts } = workspace;
  select("career-counts").textContent = stats.facts
    ? `${stats.facts} 条事实 · ${stats.confirmed} 条已确认 · ${stats.facts - stats.confirmed} 条待确认`
    : "";
  const sourceList = select("career-sources");
  sourceList.replaceChildren(...sources.map(sourceItem));
  if (!sources.length) sourceList.append(element("li", "暂无资料。", "muted"));
  clearButton.hidden = !sources.length && !facts.length;
  select("career-export").hidden = clearButton.hidden;
  select("career-filters").hidden = !facts.length;
  selected.clear();
  renderFacts();
}

for (const [key, label] of Object.entries(categories)) {
  const option = element("option", label);
  option.value = key;
  categoryFilter.append(option);
}
function changeFilters() {
  selected.clear();
  renderFacts();
}
search.addEventListener("input", changeFilters);
categoryFilter.addEventListener("change", changeFilters);
reviewFilter.addEventListener("change", changeFilters);
selectVisible.addEventListener("change", () => {
  selected.clear();
  if (selectVisible.checked) {
    for (const fact of visibleFacts.slice(0, maxSelection)) selected.add(fact.fact_id);
    if (visibleFacts.length > maxSelection) announce("已选择前 " + maxSelection + " 条。可缩小筛选范围再处理其余事实。");
  }
  for (const checkbox of collection.querySelectorAll("[data-select-fact]")) {
    checkbox.checked = selected.has(Number(checkbox.dataset.selectFact));
  }
  syncSelection();
});

async function processSelection(operation, button) {
  const facts = visibleFacts.filter((fact) => selected.has(fact.fact_id))
    .map(({ fact_id, revision }) => ({ fact_id, revision }));
  if (!facts.length || busy) return;
  const payload = { action: operation, facts };
  if (operation === "delete") {
    const approved = await askDelete(`删除所选 ${facts.length} 条事实？`,
      "所选事实及其修订记录将从档案删除。", "删除");
    if (!approved) return;
    payload.confirm = "delete-selected-facts";
  }
  runAction(button, async () => {
    const { changed } = await profileAPI("/facts/batch", "POST", payload);
    return `已${operation === "delete" ? "删除" : "确认"} ${changed} 条事实。`;
  });
}
confirmSelected.addEventListener("click", () => processSelection("confirm", confirmSelected));
deleteSelected.addEventListener("click", () => processSelection("delete", deleteSelected));

for (const button of select("career-export").querySelectorAll("[data-export]")) {
  button.addEventListener("click", async () => {
    if (busy) return;
    const format = button.dataset.export;
    button.disabled = true;
    try {
      const response = await profileRequest("/export?format=" + format);
      const link = element("a");
      const url = URL.createObjectURL(await response.blob());
      link.href = url;
      link.download = "career-profile." + format;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
      select("career-export").open = false;
      announce("已生成档案下载。");
    } catch (error) {
      announce(error.message, true);
    } finally {
      button.disabled = false;
    }
  });
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (fileInput.files[0]?.size > 10 * 1024 * 1024) {
    announce("文件超过 10 MB，请缩小后再导入。", true);
    return;
  }
  runAction(form.querySelector("button"), async () => {
    const result = await profileAPI("/import", "POST", new FormData(form));
    form.reset();
    return result.duplicate ? "这份简历已经导入过。" : `已提取 ${result.facts_added} 条事实，请逐条核对。`;
  });
});

clearButton.addEventListener("click", async () => {
  if (!await askDelete("清空职业档案？", "本机档案中的全部来源、事实和修订记录都会被删除。", "清空")) return;
  runAction(clearButton, async () => {
    await profileAPI("", "DELETE", { confirm: "delete-profile" });
    return "职业档案已清空。";
  });
});

refresh()
  .then(() => announce(""))
  .catch((error) => announce(error.message, true))
  .finally(() => { form.querySelector("button").disabled = false; });
