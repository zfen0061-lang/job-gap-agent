"use strict";

function appendDiff(container, parts, side) {
  for (const part of parts) {
    if (part.op === "equal") container.append(part.text);
    else if (side === "original" && part.op === "delete") {
      container.append(element("del", part.text, "diff-delete"));
    } else if (side === "draft" && part.op === "insert") {
      container.append(element("ins", part.text, "diff-insert"));
    }
  }
}

function setupTargetedReview(report, rawResume, isCurrent) {
  const resume = rawResume.replace(/\r\n|\r/g, "\n").trim();
  const letters = Array.from(resume);
  const original = field("original");
  const draft = field("draft");
  const generate = field("expand-review");
  const decisions = new Map();
  let items = [];
  const labels = { ready: "可采纳", blocked: "事实核对未通过", unsupported: "岗位证据不足", unchanged: "保留原句" };

  function updateDraft() {
    original.replaceChildren();
    draft.replaceChildren();
    const accepted = items.filter((item) => decisions.get(item.id) === "accepted");
    const rejected = items.filter((item) => decisions.get(item.id) === "rejected");
    let start = 0;
    for (const item of accepted) {
      const prefix = letters.slice(start, item.start).join("");
      original.append(prefix);
      draft.append(prefix);
      appendDiff(original, item.diff, "original");
      const marked = element("span", "", "accepted-sentence");
      appendDiff(marked, item.diff, "draft");
      draft.append(marked);
      start = item.end;
    }
    const trailing = letters.slice(start).join("");
    original.append(trailing);
    draft.append(trailing);
    field("applied").textContent = "已采纳 " + accepted.length + " 条 · 已拒绝 " + rejected.length + " 条";
  }

  function decide(item, decision) {
    if (decisions.get(item.id) === decision) {
      decisions.delete(item.id);
    } else {
      const adjusted = items.reduce((length, other) => {
        if (other === item ? decision === "accepted" : decisions.get(other.id) === "accepted") {
          return length + Array.from(other.suggested_text).length - (other.end - other.start);
        }
        return length;
      }, letters.length);
      if (adjusted > 16000) {
        status("定制简历不能超过 16000 字，请先撤销部分采纳项。", true, "review-status");
        return;
      }
      decisions.set(item.id, decision);
    }
    status("", false, "review-status");
    updateDraft();
  }

  function showReview(considered, omitted) {
    showItems("rewrites", items, (row, item) => {
      const heading = element("h3", labels[item.status] || item.status);
      row.append(heading);
      if (item.jd_evidence) {
        row.append(element("p", "JD 原文「" + item.jd_evidence.quote + "」", "muted"));
      }
      if (item.status !== "ready") {
        row.append(element("p", item.original_text), element("p", item.reason, "muted"));
        return;
      }
      const comparison = element("div", "", "review-diff");
      for (const [side, label] of [["original", "原句"], ["draft", "建议写法"]]) {
        const pane = element("div", "");
        const text = element("p", "");
        appendDiff(text, item.diff, side);
        pane.append(element("h4", label), text);
        comparison.append(pane);
      }
      row.append(comparison);
      const decisionsRow = element("div", "", "actions");
      const accept = element("button", "采纳");
      const reject = element("button", "拒绝", "secondary");
      const refreshControls = () => {
        const current = decisions.get(item.id);
        heading.textContent = current === "accepted" ? "已采纳" : current === "rejected" ? "已拒绝" : labels.ready;
        accept.textContent = current === "accepted" ? "撤销采纳" : "采纳";
        reject.textContent = current === "rejected" ? "撤销拒绝" : "拒绝";
        accept.setAttribute("aria-pressed", String(current === "accepted"));
        reject.setAttribute("aria-pressed", String(current === "rejected"));
      };
      for (const [button, decision] of [[accept, "accepted"], [reject, "rejected"]]) {
        button.type = "button";
        button.addEventListener("click", () => { decide(item, decision); refreshControls(); });
      }
      refreshControls();
      decisionsRow.append(accept, reject);
      row.append(decisionsRow);
      const editor = element("details", "", "rewrite-editor");
      editor.append(element("summary", "编辑建议"));
      const wording = element("textarea", "");
      wording.setAttribute("aria-label", "编辑该建议");
      wording.value = item.suggested_text;
      wording.maxLength = 460;
      wording.rows = 2;
      const check = element("button", "核对编辑内容", "secondary");
      check.type = "button";
      check.addEventListener("click", () => run(check, "正在核对改写…", async () => {
        if (!wording.value.trim()) throw new Error("请输入要核对的改写。");
        const result = await api("review/targeted", { resume, context: report.review_context,
          edit: { sentence_id: item.id, text: wording.value.trim() } });
        if (!isCurrent()) return;
        if (result.item.status !== "ready") throw new Error(result.item.reason);
        items = items.map((entry) => entry.id === item.id ? result.item : entry);
        decisions.delete(item.id);
        updateDraft();
        showReview(considered, omitted);
      }, "review-status"));
      editor.append(wording, check);
      row.append(editor);
    }, "没有可核对的简历句子。");
    if (considered) {
      const detail = "已核对 " + considered + " 句" + (omitted ? "，另有 " + omitted + " 句超出本次上限。" : "。");
      field("rewrites").prepend(element("p", detail, "muted"));
    }
  }

  field("draft-key").textContent = "绿底为已采纳新增";
  generate.textContent = "生成逐句优化建议";
  field("rewrites").replaceChildren();
  field("review-status").textContent = "";
  updateDraft();
  generate.onclick = () => run(generate, "正在核对简历与岗位原文…", async () => {
    const result = await api("review/targeted", { resume, context: report.review_context });
    if (!isCurrent()) return;
    const decided = new Map(items.filter((item) => decisions.has(item.id)).map((item) => [item.id, item]));
    items = result.items.map((item) => decided.get(item.id) || item);
    showReview(result.considered, result.omitted);
    updateDraft();
  }, "review-status");
}
