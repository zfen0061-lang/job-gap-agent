"use strict";

(() => {
  const id = (name) => document.getElementById(name);
  const key = id("model-key"), model = id("model-name"), form = id("model-form");
  const output = id("model-message");
  const url = "/api/settings/model";
  const steps = [
    ["上传简历", "先导入你的 PDF、Word 或项目资料，系统会提取可审核的文字。", "在职业档案页点「提取并审核」，然后核对系统找到的经历。", "/career#career-import-title", "去上传"],
    ["确认职业档案", "核对原文并确认准确的经历，之后的推荐和定制会引用这些内容。", "勾选事实并保存。确认一条有代表性的经历，就可以继续。", "/career#bc-drafts", "去核对"],
    ["选择求职方向", "选择你想试的岗位类型和地区，也可以先看系统根据档案给出的建议。", "到「发现岗位」打开「设置方向与偏好」，选好后搜索。", "/career#job-search", "选方向"],
    ["发现适合的岗位", "系统会从部分公开招聘入口查找岗位，并告诉你这次实际查到了什么。", "查看岗位原文和搜索范围；有现成目标时直接粘贴 JD。", "/career#job-search", "找岗位"],
    ["查看竞争力诊断", "先看有依据的分项，空白项会提示可以补充什么。", "生成诊断，再决定是补一条经历还是继续定制简历。", "/career/diagnosis", "去诊断"],
    ["定制岗位专属简历", "用已确认的经历写一份对应这条岗位的简历。", "在简历管理选择已有岗位，或直接粘贴岗位要求。生成后进入审核。", "/career/resumes", "去定制"],
    ["审核并导出", "对照原文核对建议，按你的决定保留或改写，再看最终排版。", "保存审核后打开「查看最终预览」，然后选 PDF 或 DOCX 导出。", "/career/resumes", "查看简历"],
    ["管理投递进度", "把实际投递、面试等进度保存在本机，方便下次继续。", "从岗位卡片加入投递记录，之后在求职管理里更新进度。", "/career/activity", "去管理"],
    ["可选配置 DeepSeek", "用自己的 DeepSeek 账户获取额外解释或文案建议。", "在本页输入自己的密钥，测试连接；也可以直接结束教程。", "#model-title", "打开模型设置"],
  ];

  async function api(method, suffix = "", body) {
    const headers = window.CareerV1.headers();
    if (body) headers["Content-Type"] = "application/json";
    const response = await fetch(url + suffix, {method, headers, cache:"no-store", body: body ? JSON.stringify(body) : undefined});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "暂时无法完成操作。");
    return data;
  }
  function show(data) {
    model.value = data.model;
    id("model-state").textContent = data.connected ? "已连接 · 当前模型已实际通过测试。" :
      data.configured ? "已配置 · 当前模型等待测试。" : "未配置 · 可以继续使用基础功能。";
  }
  async function apply(work) {
    for (const element of form.elements) element.disabled = true;
    output.textContent = "正在处理…";
    try { output.textContent = await work(); }
    catch (error) { output.textContent = error.message; }
    finally { for (const element of form.elements) element.disabled = false; }
  }
  const payload = () => ({model:model.value, api_key:key.value.trim()});
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    apply(async () => {
      show(await api("PUT", "", payload()));
      key.value = "";
      return "已保存。可以测试所选模型。";
    });
  });
  id("model-test").addEventListener("click", () => apply(async () => {
    const candidate = payload();
    const tested = await api("POST", "/test", candidate);
    if (!candidate.api_key) show(await api("GET"));
    return tested.connected && candidate.api_key ? "连接测试通过。保存后即可使用这份配置。" : "连接测试通过。";
  }));
  id("model-delete").addEventListener("click", () => {
    if (!window.confirm("删除本机网页配置并关闭 AI 增强？")) return;
    apply(async () => {
      show(await api("DELETE"));
      key.value = "";
      return "已移除。基础功能继续可用。";
    });
  });
  api("GET").then(show).catch((error) => { output.textContent = error.message; });

  const select = id("tutorial-step"), state = window.CareerV1.tutorial;
  steps.forEach((step, index) => select.add(new Option((index + 1) + ". " + step[0], index)));
  function stepValue(index) {
    select.value = String(index);
    render();
  }
  function render() {
    const index = Number(select.value) || 0;
    const [title, purpose, action, to, label] = steps[index];
    const heading = document.createElement("h3"), explanation = document.createElement("p"), instruction = document.createElement("p");
    const link = document.createElement("a");
    heading.textContent = title;
    explanation.textContent = purpose;
    instruction.textContent = action;
    link.textContent = label;
    link.href = window.CareerV1.url(to);
    id("tutorial-content").replaceChildren(heading, explanation, instruction, link);
    const progress = state.read();
    id("tutorial-progress").textContent = progress.done ? "教程已完成，可以随时回看。" :
      progress.skipped ? "已跳过自动引导，仍可以继续查看这份教程。" : "已完成 " + progress.completed.length + " / 9 步";
  }
  select.addEventListener("change", () => {
    state.write({...state.read(), step:Number(select.value)});
    render();
  });
  id("tutorial-next").addEventListener("click", () => {
    const index = Number(select.value), progress = state.read(), completed = [...new Set([...progress.completed, index])];
    const next = Math.min(index + 1, steps.length - 1);
    state.write({step:next, completed, skipped:false, done:completed.length === steps.length});
    stepValue(next);
  });
  id("tutorial-skip").addEventListener("click", () => {
    state.write({...state.read(), skipped:true});
    window.CareerV1.complete("skipped");
    render();
  });
  id("tutorial-restart").addEventListener("click", () => {
    state.write({step:0, completed:[], skipped:false, done:false});
    stepValue(0);
  });
  stepValue(state.read().step);
})();
