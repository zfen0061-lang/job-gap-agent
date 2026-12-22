"use strict";

(() => {
  const paths = {
    home: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5",
    file: "M6 2.5h8l5 5v14H5v-19zM14 3v5h5M9 12h6M9 16h4",
    track: "M4 4h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5zM8 9v5M12 9v8M16 9v2",
    profile: "M16 7a4 4 0 1 0-8 0 4 4 0 1 0 8 0ZM4 21v-2a8 6 0 0 1 16 0v2",
    growth: "M3 19h18M5 14l5-5 4 3 6-7M15 5h5v5",
    company: "M2 21h20M5 21V3h10v18M15 10h5v11M9 7h2M9 11h2M9 15h2",
    settings: "M3 7h4m5 0h9M3 17h9m5 0h4M12 7a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0ZM17 17a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
    shield: "M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8.5 11.5l2.5 2.5 4.5-5",
    paste: "M8 5H5v16h14V5h-3M9 3h6v4H9zM9 12h6M9 16h4",
    help: "M22 12a10 10 0 1 0-20 0 10 10 0 1 0 20 0ZM9 9a3 3 0 1 1 4 2.8q-1 .4-1 2M12 17h.01",
    menu: "M3 6h18M3 12h18M3 18h18"
  };
  const icon = key => '<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="' + paths[key] + '"/></svg>';
  const demo = new URLSearchParams(location.search).get("demo") === "1";
  const pages = [
    ["/", "工作台", "home"], ["/career", "发现岗位", "search"],
    ["/career/resumes", "简历中心", "file"], ["/career/apply", "投递助手", "paste"],
    ["/career/activity", "投递进度", "track"],
    ["/profile", "职业档案", "profile"], ["/career/diagnosis", "竞争力诊断", "growth"],
    ["/companies", "企业目录", "company"], ["/settings", "设置与帮助", "settings"]
  ];
  const rail = document.createElement("div");
  rail.className = "app-rail";
  const suffix = demo ? "?demo=1" : "";
  rail.innerHTML = '<a class="app-logo" href="/' + suffix + '"><span>JG</span>Job Gap Agent</a>' +
    '<button class="secondary" aria-controls="app-nav" aria-expanded="false" aria-label="主菜单">' + icon("menu") + '</button>' +
    '<nav id="app-nav" aria-label="产品导航">' + pages.filter(([, , key]) => !demo || !["company","settings"].includes(key))
    .map(([href, label, key]) => '<a href="' + href + suffix + '"' +
      (location.pathname === href ? ' aria-current="page"' : '') + '>' + icon(key) + label + '</a>').join("") +
    '</nav><div class="local">' + icon("shield") + (demo ? "虚构演示" : "本机工作区") + '</div>';
  document.body.prepend(rail);
  const toggle = rail.querySelector("button");
  function menu(open) {
    rail.classList.toggle("open", open);
    toggle.setAttribute("aria-expanded", String(open));
  }
  toggle.onclick = () => menu(!rail.classList.contains("open"));
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && rail.classList.contains("open")) {
      menu(false);
      toggle.focus();
    }
  });
  document.addEventListener("click", event => {
    if (!rail.contains(event.target)) menu(false);
  });
  for (const node of document.querySelectorAll("[data-icon]")) node.innerHTML = icon(node.dataset.icon);
  if (demo) for (const link of document.querySelectorAll('main a[href^="/settings"],main a[href="/companies"]')) link.hidden = true;
})();
