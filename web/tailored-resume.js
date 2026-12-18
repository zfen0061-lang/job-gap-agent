"use strict";

const ui = (name) => document.getElementById(name);
const query = new URLSearchParams(location.search);
const target = { job_id: query.get("job_id"), jd_version_id: query.get("jd_version_id") };
const hasTarget = Boolean(target.job_id && target.jd_version_id);
const path = "/api/career/resumes";
const states = { accepted: "已采纳", rejected: "保留原文", edited: "已手动确认" };
const kinds = { generated: "生成", reviewed: "审核", restored: "恢复" };
let current, decisions = {}, dirty = false, busy = false;
let aiConfigured = false;

window.addEventListener("beforeunload", event => {
  if (!dirty && !document.querySelector("textarea[data-unsaved]")) return;
  event.preventDefault();
  event.returnValue = true;
});

function node(tag, text, css) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (css) el.className = css;
  return el;
}

function button(title, action) {
  const el = node("button", title, "secondary");
  el.type = "button";
  el.addEventListener("click", action);
  return el;
}

function disclosure(title, ...children) {
  const el = node("details");
  el.append(node("summary", title), ...children);
  return el;
}

function safeLink(url, title) {
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== "https:" || parsed.username || parsed.password) return null;
    const el = node("a", title);
    el.href = parsed.href;
    el.target = "_blank";
    el.rel = "noopener noreferrer";
    return el;
  } catch { return null; }
}

function notice(text, error = false) {
  ui("tailor-status").textContent = text;
  ui("tailor-status").classList.toggle("danger", error);
}

async function requestDE(url, method = "GET", body) {
  const headers = window.CareerV1.headers();
  if (body && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const response = await fetch(url, { method, headers, body, cache: "no-store" });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const error = new Error(payload.error || "操作未完成，请重试。");
    error.quality = payload.quality;
    throw error;
  }
  return response;
}

async function apiDE(url, method, body) {
  return (await requestDE(url, method, body)).json();
}

async function action(control, pending, callback) {
  if (busy) return;
  busy = true;
  if (control) control.disabled = true;
  notice(pending);
  try { notice((await callback()) || ""); }
  catch (error) { notice(error.message, true); }
  finally {
    busy = false;
    if (control) control.disabled = false;
    syncReview();
  }
}

function diffPane(diff, side) {
  const view = node("pre");
  for (const segment of diff) {
    if (segment.op === "insert" && side === "left" || segment.op === "delete" && side === "right") continue;
    view.append(node({ insert: "ins", delete: "del", equal: "span" }[segment.op], segment.text));
  }
  return view;
}

function panes(left, right, labels = ["原句", "本版内容"]) {
  const result = node("div", undefined, "tailor-panes");
  [left, right].forEach((content, i) => {
    const panel = node("div");
    panel.append(node("h4", labels[i]), content);
    result.append(panel);
  });
  return result;
}

function textFor(item) {
  const mark = decisions[item.id];
  return mark?.decision === "edited" ? mark.text : mark?.decision === "rejected" ? item.original : item.suggested;
}

const canEdit = () => current?.is_current && !current.outdated;
const okayToSwitch = () => !dirty || window.confirm("已有未保存的审核，仍要切换吗？");

function syncReview() {
  if (!current) return;
  const sections = current.data.draft.sections;
  const all = sections.flatMap((section) => section.items);
  ui("tailor-review-count").textContent = "已审核 " + Object.keys(decisions).length + " / " + all.length + " 条" +
    (dirty ? " · 有未保存的修改" : current.outdated ? " · 引用档案已变化" : "");
  ui("tailor-preview").textContent = sections.flatMap((section) => {
    const lines = section.items.map(textFor).filter(Boolean);
    return lines.length ? [...(section.key === "basic" ? [] : [section.title]), ...lines, ""] : [];
  }).join("\n");
  ui("tailor-save").disabled = !canEdit() || !dirty;
  ui("tailor-accept-all").disabled = !canEdit() || all.every((item) => decisions[item.id]);
  ui("tailor-download").disabled = dirty || current.outdated || Object.keys(current.data.decisions).length !== all.length;
  ui("tailor-final-preview").disabled = ui("tailor-download").disabled;
  if (ui("tailor-download").disabled) clearFinalPreview();
}

function mark(item, decision, text) {
  decisions[item.id] = text === undefined ? { decision } : { decision, text };
  dirty = true;
  renderReview();
}

function renderItem(item) {
  const box = node("article", undefined, "tailor-row");
  const decision = decisions[item.id]?.decision;
  box.dataset.decision = decision || "pending";
  box.append(node("p", [item.heading ? "经历标题" : "", item.method, states[decision] || "待审核"].filter(Boolean).join(" · "), "muted"));
  const showDiff = item.diff?.length && (!decision || decision === "accepted");
  const before = showDiff ? diffPane(item.diff, "left") : node("pre", item.original || "新增简历内容");
  const after = showDiff ? diffPane(item.diff, "right") : node("pre", textFor(item) || "未纳入本版");
  box.append(panes(before, after));
  const evidence = disclosure("展开事实与岗位依据");
  for (const ref of item.evidence || []) {
    evidence.append(node("p", ["事实 #" + ref.fact_id, ref.source_filename, ref.locator || ref.source_line]
      .filter(Boolean).join(" · "), "muted"), node("blockquote", ref.source_quote));
    const link = safeLink(ref.locator, "查看固定版本的来源");
    if (link) evidence.append(link);
  }
  for (const quote of item.jd_evidence || []) evidence.append(node("blockquote", typeof quote === "string" ? quote : quote.quote));
  box.append(evidence);
  if (!canEdit()) return box;
  const controls = node("div", undefined, "actions");
  controls.append(button("采纳", () => mark(item, "accepted")), button("拒绝", () => mark(item, "rejected")));
  const editor = node("textarea");
  editor.rows = 3;
  editor.maxLength = 2400;
  editor.value = textFor(item);
  const initial = editor.value;
  editor.addEventListener("input", () => editor.toggleAttribute("data-unsaved",editor.value !== initial));
  editor.setAttribute("aria-label", "手动改写");
  const edit = disclosure("手动修改", editor, button("确认手动修改", () => {
    if (editor.value.trim()) mark(item, "edited", editor.value.trim());
    else notice("请输入要保留的文字。", true);
  }));
  if (aiConfigured && ["projects", "skills", "experience"].includes(item.section) && !item.heading) {
    const rewrite = button("获取 AI 改写参考", () => action(rewrite, "正在核对改写…", async () => {
      const result = await apiDE(path + "/" + current.id + "/ai-rewrite", "POST", {item_id:item.id});
      editor.value = result.text;
      return "改写已填入编辑框，请对照原文，再确认和保存。";
    }));
    edit.append(node("p", "点击会发送当前这一句和相关岗位节选，使用你的 DeepSeek 账户额度。"), rewrite);
  }
  box.append(controls, edit);
  return box;
}

function renderReview() {
  const draft = current.data.draft;
  const contact = ui("tailor-contact");
  contact.hidden = draft.sections.some((section) => section.key === "basic");
  if (!contact.hidden) {
    const link = node("a", "去档案补充");
    link.href = "/profile";
    contact.replaceChildren("本稿没有可用的已确认基本信息。正式投递前请核对姓名及联系方式。 ", link);
  }
  ui("tailor-original").textContent = draft.original_text;
  ui("tailor-requirements").replaceChildren(disclosure("生成依据", ...draft.requirements.map((rule) => node("p", rule.quote, "muted"))));
  ui("tailor-sections").replaceChildren(...draft.sections.map((section) => {
    const block = node("section", undefined, "panel tailor-section");
    block.append(node("h3", section.title), ...section.items.map(renderItem));
    return block;
  }));
  ui("tailor-empty").hidden = true;
  ui("tailor-review").hidden = false;
  ui("tailor-export").hidden = false;
  syncReview();
}

async function readVersion(id) {
  clearFinalPreview();
  const data = await apiDE(path + "/" + id);
  current = { ...data.version, outdated: data.outdated_facts.length > 0 };
  decisions = { ...current.data.decisions };
  dirty = false;
  ui("tailor-compare").hidden = true;
  renderReview();
  return current.outdated ? "引用事实已变化，请从最新档案重新生成。" : "";
}

async function loadHistory() {
  const { versions } = await apiDE(path + "?" + new URLSearchParams(target));
  const list = ui("tailor-versions");
  list.replaceChildren();
  ui("tailor-history").hidden = !versions.length;
  for (const entry of versions) {
    const row = node("div", undefined, "tailor-history-row");
    row.append(node("p", "#" + entry.id + " · " + kinds[entry.kind] + " · " +
      new Date(entry.created_at).toLocaleString("zh-CN") + (entry.outdated ? " · 档案已更新" : ""), "muted"));
    const show = button("查看版本 #" + entry.id, () => {
      if (okayToSwitch()) action(show, "正在读取版本…", () => readVersion(entry.id));
    });
    row.append(show);
    if (entry.id !== versions[0].id) {
      const compare = button("与最新版比较", () => action(compare, "正在比较版本…", async () => {
        const result = await apiDE(path + "/compare?left=" + entry.id + "&right=" + versions[0].id);
        const view = ui("tailor-compare");
        view.replaceChildren(node("h2", "版本比较"), panes(diffPane(result.diff, "left"), diffPane(result.diff, "right"), ["历史版", "最新版"]));
        view.hidden = false;
        view.scrollIntoView({ block: "nearest" });
      }));
      const restore = button("恢复此版", () => {
        if (!okayToSwitch() || !window.confirm("将选中版本恢复为一份新简历？")) return;
        action(restore, "正在恢复版本…", async () => {
          const { version } = await apiDE(path + "/series/" + entry.series_id + "/restore", "POST",
            { version_id: entry.id, current_id: versions[0].id });
          await loadHistory();
          return (await readVersion(version.id)) || "已恢复为新的简历版本。";
        });
      });
      row.append(compare, restore);
    }
    list.append(row);
  }
  return versions;
}

function showQuality(quality) {
  const view = ui("tailor-quality");
  view.replaceChildren();
  if (typeof quality?.passed === "boolean") view.append(node("p", quality.passed ? "保真校验通过" : "保真校验未通过", quality.passed ? "met" : "danger"));
  if (quality?.checks?.length) {
    const list = node("ul");
    for (const check of quality.checks) list.append(node("li", typeof check === "string" ? check : check.name));
    view.append(disclosure("校验明细", list));
  }
}

ui("tailor-generate").onclick = (event) => {
  if (!okayToSwitch()) return;
  action(event.currentTarget, "正在从已确认事实生成岗位简历…", async () => {
    const { version } = await apiDE(path, "POST", target);
    await loadHistory();
    await readVersion(version.id);
    window.CareerV1.complete();
    return "已生成完整定制稿，请逐条审核。";
  });
};
ui("tailor-accept-all").onclick = () => {
  for (const section of current.data.draft.sections) {
    for (const item of section.items) decisions[item.id] ||= { decision: "accepted" };
  }
  dirty = true;
  renderReview();
};
ui("tailor-save").onclick = (event) => action(event.currentTarget, "正在核验并保存…", async () => {
  const payload = Object.entries(decisions).map(([id, value]) => ({ id, ...value }));
  const { version } = await apiDE(path + "/" + current.id + "/review", "POST", { decisions: payload });
  await loadHistory();
  await readVersion(version.id);
  return "已保存为新的审核版本。";
});
const previewURLs = [];
function clearFinalPreview() {
  for (const url of previewURLs.splice(0)) URL.revokeObjectURL(url);
  ui("tailor-final-document").hidden = true;
  ui("tailor-final-pages").replaceChildren();
  ui("tailor-final-open").removeAttribute("href");
  ui("tailor-final-open").hidden = true;
}

function localPreviewURL(value, type) {
  const bytes = Uint8Array.from(atob(value), (letter) => letter.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([bytes], {type}));
  previewURLs.push(url);
  return url;
}

ui("tailor-template").addEventListener("change", clearFinalPreview);
ui("tailor-mode").onchange = () => {
  clearFinalPreview();
  const preserve = ui("tailor-mode").value === "preserve";
  ui("tailor-template-field").hidden = !preserve;
  ui("tailor-export-note").textContent = preserve ? "逐项校验原稿版式和拟修改文字。"
    : "使用本版审核过的内容生成新的单栏文档。";
  showQuality();
};
async function exportDocument(format, preview = false) {
  const mode = ui("tailor-mode").value;
  let body = {};
  if (mode === "preserve") {
    const file = ui("tailor-template").files[0];
    if (!file) throw new Error("请先选择原 DOCX 或有文字层的 PDF。");
    body = new FormData();
    body.set("template", file);
  }
  const query = new URLSearchParams({format, mode, ...(preview ? {preview:"pages"} : {})});
  const response = await requestDE(path + "/" + current.id + "/export?" + query, "POST", body);
  const quality = response.headers.get("X-Resume-Quality");
  if (quality) showQuality(JSON.parse(quality));
  return preview ? response.json() : response.blob();
}

ui("tailor-final-preview").onclick = (event) => action(event.currentTarget, "正在生成并检查预览…", async () => {
  clearFinalPreview();
  showQuality();
  const version = current.id, mode = ui("tailor-mode").value, file = ui("tailor-template").files[0];
  try {
    const content = await exportDocument("pdf", true);
    if (current.id !== version || mode !== ui("tailor-mode").value || dirty ||
        file !== ui("tailor-template").files[0]) return;
    showQuality(content.quality);
    for (const [index, page] of content.pages.entries()) {
      const image = node("img");
      image.src = localPreviewURL(page, "image/png");
      image.alt = "已通过检查的简历预览 · 第 " + (index + 1) + " 页";
      ui("tailor-final-pages").append(image);
    }
    if (content.pdf) {
      ui("tailor-final-open").href = localPreviewURL(content.pdf, "application/pdf");
      ui("tailor-final-open").hidden = false;
    }
    ui("tailor-final-note").textContent = mode === "preserve" ? "核对照片、联系方式、分页和原稿版式后再导出。"
      : "标准排版使用所选简历文字。需要保留原稿照片或分栏时，请切换保真模式。";
    ui("tailor-final-document").hidden = false;
    ui("tailor-final-document").focus();
    return "最终预览已通过检查。";
  } catch (error) {
    showQuality(error.quality);
    throw error;
  }
});

ui("tailor-download").onclick = (event) => action(event.currentTarget, "正在检查文档并生成文件…", async () => {
  const format = ui("tailor-format").value;
  showQuality();
  try {
    const url = URL.createObjectURL(await exportDocument(format));
    const link = node("a");
    link.href = url;
    link.download = "tailored-resume-" + current.id + "." + format;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    return "已生成下载。";
  } catch (error) {
    showQuality(error.quality);
    throw error;
  }
});

function resumeURL(job) {
  const ids = {job_id: job.job_id, jd_version_id: job.jd_version_id};
  return window.CareerV1.url("/career/resumes?" + new URLSearchParams(ids));
}

function renderOriginals(originals) {
  const host = ui("tailor-originals");
  host.replaceChildren();
  for (const copy of originals || []) {
    const endpoint = path + "/originals/" + copy.digest;
    const text = node("pre");
    const original = button("查看原文", () => action(original, "正在读取原件…", async () => {
      text.textContent = (await apiDE(endpoint + "?view=text")).text;
    }));
    const download = button("下载原件", () => action(download, "正在提取本机副本…", async () => {
      const response = await requestDE(endpoint);
      const url = URL.createObjectURL(await response.blob());
      const link = node("a");
      link.href = url;
      link.download = copy.filename;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }));
    const drop = button("移除副本", () => action(drop, "正在移除副本…", async () => {
      if (!window.confirm("移除这份本机副本？已确认经历和定制版本会保留。")) return;
      await requestDE(endpoint, "DELETE");
      renderOriginals((await apiDE(path)).originals);
    }));
    const review = button("用这份原件审核经历", () => action(review, "正在提取待审核经历…", async () => {
      await apiDE(endpoint + "/review", "POST", {});
      location.href = window.CareerV1.url("/career#bc-drafts");
    }));
    host.append(disclosure(copy.filename, original, download, review, drop, text));
  }
}

ui("tailor-original-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const file = ui("tailor-original-file").files[0];
  if (!file) return;
  action(event.submitter, "正在保存原件…", async () => {
    const form = new FormData();
    form.append("file", file);
    await apiDE(path + "/originals", "POST", form);
    renderOriginals((await apiDE(path)).originals);
    return "原件已保存。展开文件名，点「用这份原件审核经历」。";
  });
});
ui("tailor-target-select").addEventListener("submit", (event) => {
  event.preventDefault();
  const url = ui("tailor-target-job").value;
  if (url) location.href = url;
});
ui("tailor-target-paste").addEventListener("submit", (event) => {
  event.preventDefault();
  action(event.submitter, "正在保存这份 JD…", async () => {
    const result = await apiDE("/api/career/opportunities/analyze", "POST",
      {title: ui("tailor-target-title").value.trim(), jd: ui("tailor-target-jd").value.trim()});
    location.href = resumeURL(result.results[0]);
  });
});

async function openPage() {
  if (!window.CareerV1.demo) {
    try { aiConfigured = (await apiDE("/api/settings/model")).configured; }
    catch {}
  }
  const data = await apiDE(path + (hasTarget ? "?" + new URLSearchParams(target) : ""));
  if (!hasTarget) {
    renderOriginals(data.originals);
    for (const job of data.jobs || []) ui("tailor-target-job").add(new Option(job.title, resumeURL(job)));
    const list = ui("tailor-library"), seen = new Set();
    list.append(node("h2", "按岗位查看简历"));
    for (const version of data.versions) {
      const ids = { job_id: version.job_id, jd_version_id: version.jd_version_id };
      const key = new URLSearchParams(ids).toString();
      if (seen.has(key)) continue;
      seen.add(key);
      const row = node("p"), link = node("a", version.title + " · 最新版 #" + version.id + (version.outdated ? " · 档案已更新" : ""));
      link.href = window.CareerV1.url("/career/resumes?" + key);
      row.append(link);
      list.append(row);
    }
    if (!seen.size) list.append(node("p", "保存过的岗位简历会出现在这里。", "muted"));
    return;
  }
  const job = data.job;
  try {
    sessionStorage.setItem("jg-last-job-" + window.CareerV1.demo, target.job_id);
  } catch {}
  ui("tailor-entry").hidden = true;
  ui("tailor-job-title").textContent = job.title;
  ui("tailor-job-info").textContent = [job.company, job.location].filter(Boolean).join(" · ");
  const link = safeLink(job.url, "打开招聘来源");
  if (link) ui("tailor-job-info").append(" ", link);
  ui("tailor-jd").textContent = job.jd;
  ui("tailor-work").hidden = false;
  ui("tailor-growth-link").hidden = false;
  if (data.versions.length) {
    await loadHistory();
    const warning = await readVersion(data.versions[0].id);
    if (warning) notice(warning, true);
  }
}

openPage().catch((error) => notice(error.message, true));
