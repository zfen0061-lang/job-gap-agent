"use strict";

const growthPath = "/api/career/growth";
const skillStates = { demonstrated: "有实践证据", related: "有相关经历，待补证明", confirmed_gap: "本人确认的缺口", unknown: "资料不足，无法判断" };
const progressStates = { todo: "未开始", doing: "进行中", done: "已完成" };

function bulletList(values, tag = "ul") {
  const list = node(tag);
  for (const value of values) list.append(node("li", value));
  return list;
}

function updateGrowth(control, kind, item, state) {
  return action(control, "正在保存成长进度…", async () => {
    try {
      renderGrowth(await apiDE(growthPath + "/progress", "POST", { ...target, kind, item_id: item, state }));
      return "已更新成长进度。";
    } catch (error) {
      await loadGrowth();
      throw error;
    }
  });
}

function progressControl(label, kind, id, value) {
  const dropdown = node("select");
  dropdown.setAttribute("aria-label", label);
  for (const [value, text] of Object.entries(progressStates)) {
    const option = node("option", text);
    option.value = value;
    dropdown.append(option);
  }
  dropdown.value = value || "todo";
  dropdown.onchange = () => updateGrowth(dropdown, kind, id, dropdown.value);
  return dropdown;
}

function skillCard(skill) {
  const card = node("article");
  card.append(node("h4", skill.name), node("p", skillStates[skill.status], skill.status === "demonstrated" ? "met" : "muted"),
    node("p", skill.reason));
  const evidence = disclosure("查看岗位与档案证据", node("blockquote", skill.jd_evidence));
  for (const fact of skill.facts) {
    evidence.append(node("p", "事实 #" + fact.fact_id + (fact.source_filename ? " · " + fact.source_filename : ""), "muted"),
      node("blockquote", fact.source_quote || fact.evidence));
  }
  card.append(evidence);
  if (skill.status !== "demonstrated") {
    const confirmed = skill.status === "confirmed_gap";
    const control = button(confirmed ? "撤销缺口确认" : "我确认需要提升这项能力", () => {
      updateGrowth(control, "gap", skill.key, confirmed ? "todo" : "confirmed_gap");
    });
    card.append(control);
  }
  return card;
}

function projectCard(project) {
  const card = node("article");
  card.append(node("h4", project.title), node("p", project.reason), node("p", "技术栈 · " + project.stack.join("、"), "muted"),
    disclosure("核心功能与证明方式", node("h4", "核心功能"), bulletList(project.features),
      node("h4", "交付物与证据"), bulletList(project.proof)));
  const steps = node("ol");
  project.steps.forEach((text, index) => {
    const check = node("input");
    check.type = "checkbox";
    check.checked = project.progress.completed_steps.includes(index);
    check.onchange = () => updateGrowth(check, "project", project.id + "/step/" + index, check.checked ? "done" : "todo");
    const label = node("label"), row = node("li");
    label.append(check, " " + text);
    row.append(label);
    steps.append(row);
  });
  card.append(disclosure("实施步骤", steps), progressControl(project.title + "的进度", "project", project.id, project.progress.status));
  if (project.progress.status === "done") {
    const input = node("textarea");
    input.rows = 3;
    input.maxLength = 3000;
    input.setAttribute("aria-label", "实际完成的项目证据");
    input.placeholder = "写下你本人实际完成的工作、技术做法和可核对结果。";
    const check = node("input");
    check.type = "checkbox";
    const label = node("label");
    label.append(check, " 我确认这项实践已经完成");
    const submit = button("送入档案审核", () => action(submit, "正在建立档案审核草稿…", async () => {
      if (!check.checked || !input.value.trim()) throw new Error("请先确认实践已完成，并填写实际交付证据。");
      const result = await apiDE(growthPath + "/completion", "POST", { ...target, project_id: project.id,
        actually_completed: true, evidence: input.value.trim() });
      const link = node("a", "打开档案审核草稿");
      link.href = window.CareerV1.url(result.review_url);
      evidence.replaceChildren(node("summary", "已创建审核草稿"), link);
      return "已创建待审核草稿。";
    }));
    const evidence = disclosure("把已完成的项目补充到档案", input, label, submit);
    card.append(evidence);
  }
  return card;
}

function renderGrowth(plan) {
  ui("growth-status").textContent = plan.notices.join(" ");
  const skills = node("div", undefined, "growth-grid");
  skills.append(...plan.skills.map(skillCard));
  const root = ui("growth-results");
  root.replaceChildren(node("h3", "技能与依据"), skills);
  if (plan.project_gaps.length) root.append(disclosure("需要项目证明的要求", ...plan.project_gaps.map((gap) =>
    node("p", gap.name + " · " + gap.reason))));
  if (plan.projects.length) root.append(node("h3", "可做的实践项目"), ...plan.projects.map(projectCard));
  if (plan.path.length) root.append(disclosure("学习顺序", bulletList(plan.path.map((item) => item.skill + " · " + item.action), "ol")));
  if (plan.resources.length) {
    const sources = disclosure("有出处的学习资料");
    sources.open = true;
    for (const resource of plan.resources) {
      const row = node("article");
      row.append(safeLink(resource.url, resource.title) || node("span", resource.title),
        node("p", [resource.kind, resource.level || resource.difficulty].filter(Boolean).join(" · "), "muted"),
        progressControl(resource.title + "的学习进度", "learning", resource.id, resource.progress));
      sources.append(row);
    }
    root.append(sources);
  }
}

async function loadGrowth() {
  renderGrowth(await apiDE(growthPath + "?" + new URLSearchParams(target)));
}
ui("growth-load").onclick = (event) => action(event.currentTarget, "正在核对岗位要求和职业档案…", loadGrowth);
