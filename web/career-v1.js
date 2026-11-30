"use strict";

(() => {
  const demo = new URLSearchParams(location.search).get("demo") === "1";
  const guideKey = "job-gap-onboarding-v1";
  const tutorialKey = "job-gap-tutorial-v341";
  const tutorial = {
    read() {
      try {
        const state = JSON.parse(localStorage.getItem(tutorialKey)) || {};
        return {step:Number.isInteger(state.step) && state.step >= 0 && state.step < 9 ? state.step : 0,
          completed:Array.isArray(state.completed) ? state.completed : [], done:Boolean(state.done), skipped:Boolean(state.skipped)};
      } catch { return {step:0, completed:[], done:false, skipped:false}; }
    },
    write(state) {
      localStorage.setItem(tutorialKey, JSON.stringify(state));
      if (!state.skipped && localStorage.getItem(guideKey) === "skipped") localStorage.removeItem(guideKey);
    },
  };
  const node = (tag, text) => Object.assign(document.createElement(tag), { textContent: text });
  const headers = () => demo ? { "X-Profile-Request": "1", "X-Career-Demo": "1" } : { "X-Profile-Request": "1" };
  function url(path) {
    const value = new URL(path, location.href);
    if (demo && value.origin === location.origin && /^\/(?:career|profile)(?:\/|$)/.test(value.pathname)) {
      value.searchParams.set("demo", "1");
      return value.pathname + value.search + value.hash;
    }
    return path;
  }
  function complete(state = "done") {
    localStorage.setItem(guideKey, state);
    const welcome = document.getElementById("career-welcome");
    if (welcome) welcome.hidden = true;
  }
  function guide(facts = 0) {
    const host = document.getElementById("career-welcome");
    if (!host || demo) return;
    const progress = tutorial.read();
    const help = node("a", "开始九步教程");
    help.href = "/settings#help";
    if (progress.skipped || progress.done || localStorage.getItem(guideKey) === "skipped") return;
    if (facts || progress.step || progress.completed.length || localStorage.getItem(guideKey)) {
      host.hidden = false;
      help.textContent = "继续新手教程";
      host.replaceChildren(node("p", "已完成 " + progress.completed.length + " / 9 步。"), help);
      return;
    }
    host.hidden = false;
    const steps = node("ol", "");
    for (const entry of [
      "导入简历或项目资料，系统整理待审核的事实。",
      "查看原文，确认自己愿意用于求职的经历。",
      "开始搜索，查看岗位原文、匹配依据和条件。",
      "挑一个岗位生成专属简历，审核后下载。",
    ]) steps.append(node("li", entry));
    const real = node("a", "导入我的资料");
    real.href = location.pathname === "/career" ? "#career-import-title" : "/career#career-import-title";
    const tryDemo = node("button", "一键体验虚构档案");
    tryDemo.type = "button";
    tryDemo.onclick = () => launch(tryDemo, host.querySelector("[role=status]"));
    const skip = node("button", "跳过引导");
    skip.type = "button";
    skip.className = "secondary";
    skip.onclick = () => complete("skipped");
    const actions = node("div", "");
    actions.className = "actions";
    actions.append(help, tryDemo, real, skip);
    const status = node("p", "");
    status.setAttribute("role", "status");
    host.replaceChildren(node("h2", "第一次使用 Job Gap Agent"),
      node("p", "欢迎使用 Job Gap Agent，让我们一起找到适合你的职业机会。"), steps, actions, status);
  }
  window.CareerV1 = { demo, headers, url, guide, complete, tutorial };
  async function launch(control, status) {
    control.disabled = true;
    try {
      const response = await fetch("/api/career/demo/start", { method: "POST", headers: headers() });
      if (!response.ok) throw new Error("演示档案暂时无法创建。");
      location.href = "/career?demo=1";
    } catch (error) {
      status.textContent = error.message;
      control.disabled = false;
    }
  }
  for (const control of document.querySelectorAll("[data-launch-demo]")) {
    control.onclick = () => launch(control, document.getElementById("career-progress"));
  }
  if (demo) {
    const banner = node("p", "虚构演示 · 档案、投递和简历版本独立保存。 ");
    banner.className = "panel";
    const exit = node("a", "退出演示");
    exit.href = "/career";
    banner.append(exit);
    document.querySelector("main").prepend(banner);
    for (const anchor of document.querySelectorAll('a[href^="/"]')) {
      if (anchor !== exit) anchor.setAttribute("href", url(anchor.getAttribute("href")));
    }
    for (const restricted of document.querySelectorAll("[data-real-only]")) restricted.hidden = true;
  } else if (location.pathname === "/") {
    fetch("/api/profile", { headers: headers() }).then((response) => response.ok ? response.json() : {})
      .then((data) => guide(data.stats?.facts)).catch(() => {});
  }
})();
