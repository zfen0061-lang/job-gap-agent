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
  }
  window.CareerV1 = { demo, headers, url, complete, tutorial };
  async function launch(control, status) {
    control.disabled = true;
    try {
      const response = await fetch("/api/career/demo/start", { method: "POST", headers: headers() });
      if (!response.ok) throw new Error("演示档案暂时无法创建。");
      location.href = "/career?demo=1&sample=1";
    } catch (error) {
      status.textContent = error.message;
      control.disabled = false;
    }
  }
  for (const control of document.querySelectorAll("[data-launch-demo]")) {
    control.onclick = () => launch(control, document.getElementById("career-progress"));
  }
  if (demo) {
    const banner = node("p", "虚构演示 · 与个人资料隔离");
    banner.className = "demo-note";
    const exit = node("a", "退出演示");
    exit.href = "/";
    banner.append(exit);
    document.querySelector("main").prepend(banner);
    for (const anchor of document.querySelectorAll('a[href^="/"]')) {
      if (anchor !== exit) anchor.setAttribute("href", url(anchor.getAttribute("href")));
    }
    for (const restricted of document.querySelectorAll("[data-real-only]")) restricted.hidden = true;
  }
})();
