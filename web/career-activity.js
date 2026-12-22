"use strict";

const stages = { saved: "待投递", applied: "已投递", test: "笔试中", interview: "面试中",
  offer: "已录用", rejected: "已拒绝", withdrawn: "已撤回" };
const kinds = { bug: "Bug", feature: "功能建议", experience: "使用体验" };
const activityId = (id) => document.getElementById(id);
const status = activityId("activity-status");
const base = "/api/career/";
let records = [];

function item(tag, text) {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  return result;
}

async function endpoint(path, method = "GET", body) {
  const headers = window.CareerV1.headers();
  if (body) headers["Content-Type"] = "application/json";
  const response = await fetch(base + path, { method, headers, body: body ? JSON.stringify(body) : undefined, cache: "no-store" });
  if (response.status === 204) return;
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "无法完成操作。");
  return data;
}

async function runActivity(control, operation) {
  control.disabled = true;
  status.textContent = "";
  try { status.textContent = (await operation()) || ""; }
  catch (error) { status.textContent = error.message; }
  finally { control.disabled = false; }
}

function stageControl(control, value) {
  for (const [key, label] of Object.entries(stages)) {
    const option = item("option", label);
    option.value = key;
    control.append(option);
  }
  control.value = value;
  return control;
}

function recordForm(record = {}) {
  const form = item("form");
  const fields = [
    ["company", "公司", "text", 120], ["title", "岗位名称", "text", 160], ["url", "岗位链接", "url", 2048],
    ["applied_on", "投递日期", "date", 10], ["interview_at", "面试时间", "datetime-local", 25],
  ];
  const grid = item("div");
  grid.className = "opportunity-preferences";
  for (const [name, text, type, limit] of fields) {
    const control = item("input");
    control.name = name;
    control.type = type;
    control.maxLength = limit;
    control.value = record[name] || "";
    control.required = name === "title";
    const label = item("label", text);
    label.append(control);
    grid.append(label);
  }
  const state = stageControl(item("select"), record.stage || "saved");
  state.name = "stage";
  const stateLabel = item("label", "当前进度");
  stateLabel.append(state);
  grid.append(stateLabel);
  const notes = item("textarea");
  notes.name = "notes";
  notes.maxLength = 2000;
  notes.rows = 2;
  notes.value = record.notes || "";
  const label = item("label", "备注");
  label.append(notes);
  const save = item("button", "保存投递记录");
  form.append(grid, label, save);
  form.onsubmit = (event) => {
    event.preventDefault();
    const payload = Object.fromEntries(new FormData(form));
    payload.applied_on ||= null;
    payload.interview_at ||= null;
    if (record.id) payload.revision = record.revision;
    runActivity(save, async () => {
      await endpoint("applications" + (record.id ? "/" + record.id : ""), record.id ? "PATCH" : "POST", payload);
      if (!record.id) { form.reset(); activityId("activity-add").open = false; }
      await refreshRecords();
      return "已保存投递记录。";
    });
  };
  return form;
}

function renderRecords() {
  const words = activityId("activity-filter").value.trim().toLowerCase();
  const stage = activityId("activity-stage").value;
  const root = activityId("activity-records");
  root.replaceChildren();
  for (const record of records) {
    if (stage && stage !== record.stage || words && !(record.company + " " + record.title).toLowerCase().includes(words)) continue;
    const card = item("article");
    card.className = "opportunity-row";
    card.append(item("h3", [record.company, record.title].filter(Boolean).join(" · ")),
      item("p", [stages[record.stage], record.applied_on, record.interview_at].filter(Boolean).join(" · ")));
    if (record.url) {
      const link = item("a", "查看原始招聘链接");
      link.href = record.url;
      link.rel = "noopener noreferrer";
      link.target = "_blank";
      card.append(link);
    }
    if (record.job_id && record.version_id) {
      const actions = item("div");
      actions.className = "actions";
      const params = new URLSearchParams({job_id:record.job_id, jd_version_id:record.version_id});
      for (const [title,path] of [["岗位简历","resumes"],["查看岗位诊断","diagnosis"]]) {
        const link = item("a",title);
        link.href = window.CareerV1.url("/career/" + path + "?" + params);
        actions.append(link);
      }
      card.append(actions);
    }
    const edit = item("details");
    edit.append(item("summary", "编辑投递进度"), recordForm(record));
    const history = item("details");
    history.append(item("summary", "查看状态历史"));
    for (const entry of record.history) history.append(item("p", stages[entry.stage] + " · " + new Date(entry.at).toLocaleString("zh-CN")));
    card.append(edit, history);
    root.append(card);
  }
  if (!root.children.length) root.append(item("p", "暂无符合筛选条件的投递记录。"));
}

async function refreshRecords() {
  records = (await endpoint("applications")).records;
  renderRecords();
}

async function refreshFeedback() {
  const { records } = await endpoint("feedback");
  const root = activityId("feedback-records");
  root.replaceChildren();
  for (const record of records) {
    const card = item("article");
    card.className = "opportunity-row";
    card.append(item("p", kinds[record.kind] + " · 已保存于本机 · " + new Date(record.created_at).toLocaleString("zh-CN")),
      item("p", record.message));
    if (record.diagnostic) card.append(item("pre", record.diagnostic));
    const remove = item("button", "删除这条反馈");
    remove.type = "button";
    remove.onclick = () => {
      if (window.confirm("删除这条本地反馈？")) runActivity(remove, async () => {
        await endpoint("feedback/" + record.id, "DELETE");
        await refreshFeedback();
        return "已删除反馈。";
      });
    };
    card.append(remove);
    root.append(card);
  }
}

stageControl(activityId("activity-stage"), "");
activityId("activity-add").append(recordForm());
const stageFilter = activityId("activity-stage");
const initialStage = new URLSearchParams(location.search).get("stage");
if (Object.hasOwn(stages, initialStage)) stageFilter.value = initialStage;
stageFilter.onchange = () => {
  const url = new URL(location.href);
  if (stageFilter.value) url.searchParams.set("stage",stageFilter.value);
  else url.searchParams.delete("stage");
  history.replaceState(null,"",url);
  renderRecords();
};
activityId("activity-filter").oninput = renderRecords;
activityId("feedback-form").onsubmit = (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  runActivity(event.submitter, async () => {
    await endpoint("feedback", "POST", Object.fromEntries(new FormData(form)));
    form.reset();
    await refreshFeedback();
    return "反馈已保存到本机。";
  });
};
activityId("feedback-issues").onclick = () => {
  if (window.confirm("打开公开 GitHub Issues？本机会保持反馈正文，外部网页只在你手动提交后收到内容。")) {
    window.open("https://github.com/zfen0061-lang/job-gap-agent/issues/new", "_blank", "noopener,noreferrer");
  }
};
Promise.all([refreshRecords(), refreshFeedback()]).catch((error) => { status.textContent = error.message; });
