"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const {demo, headers} = window.CareerV1;
  const node = (tag, text, className = "") => Object.assign(document.createElement(tag), {textContent:text, className});
  const note = text => { $("status").textContent = text; };
  const words = id => [...new Set($(id).value.split(/[,，、\n]/).map(s => s.trim()).filter(Boolean))];
  let entries = [], source = "", batch = "", busy = false;
  const picked = () => entries.filter(r => r.input.checked && !r.input.disabled);
  const count = () => { $("count").textContent = "已选 " + picked().length + " / " + entries.length; };
  const config = () => {
    if ($("preferences").disabled) throw Error("档案尚未读取完成。");
    const text = $("greeting").value.trim();
    if (!text || text.replace(/\{(公司名称|职位名称)\}/g, "").match(/[{}]/)) throw Error("请填写招呼语，变量仅支持 {公司名称} 和 {职位名称}。");
    if (!$("salary").checkValidity()) throw Error("请检查最低月薪。");
    return {version:1, filters:{
      title:{or:words("titles"), not:words("exclude")},
      company:{or:[],not:words("block")}, jd:{or:words("include"),not:words("exclude")},
      location:{include:words("cities"),exclude:[]}, salaryMin:Number($("salary").value) || null,
      activeWithin:words("active"), excludeHunter:$("hunter").checked, excludeOutsource:$("outsource").checked
    }, messageTemplate:{version:1,segments:[{id:"intro",kind:"greeting",enabled:true,text}]}};
  };
  async function api(path, body) {
    const res = await fetch("/api/career/" + path, {headers:{...headers(),"Content-Type":"application/json"},
      method:body ? "POST" : "GET", body:body && JSON.stringify(body)});
    const value = await res.json();
    if (!res.ok) throw Error(value.error || "请检查岗位内容后重试。");
    return value;
  }
  function searchLink() {
    $("boss").href = "https://www.zhipin.com/web/geek/job?query=" + encodeURIComponent(words("titles")[0] || "");
  }
  async function load() {
    const plan = await api("apply/plan");
    $("basis").textContent = plan.directions.length ? "建议方向 · " + plan.directions.join("、")
      : "确认简历中的技能和经历后，可自动生成方向和话术。";
    $("edit-profile").hidden = Boolean(plan.confirmed && plan.directions.length);
    $("titles").value = plan.terms.join("、");
    $("cities").value = plan.cities.join("、");
    $("salary").value = plan.salary || "";
    $("greeting").value = plan.greeting;
    $("preferences").disabled = false;
    searchLink();
    if (demo) await sample();
  }
  $("download").onclick = () => {
    try {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(config(),null,2)],{type:"application/json"}));
      a.download = "job-gap-autocast.json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
      note("已导出。请先备份原版配置，再在插件中导入。");
    } catch (err) { note(err.message); }
  };
  function reset() {
    entries = [];
    source = batch = "";
    $("list").replaceChildren();
    $("review").hidden = true;
    $("setup").hidden = false;
    $("connection").textContent = "等待扫描";
    note("");
  }
  $("preferences").oninput = () => {
    searchLink();
    if (batch) {
      batch = "";
      note("方案已变更。请在插件重新读取方案并扫描。");
    }
    for (const entry of entries) entry.preview.textContent = greeting(entry.job);
  };
  function greeting(job) {
    return $("greeting").value.replaceAll("{公司名称}", () => job.company || "贵公司")
      .replaceAll("{职位名称}", () => job.title);
  }
  function display(job, result, blocked) {
    const item = node("article","");
    const input = document.createElement("input");
    input.type = "checkbox";
    const reason = blocked || result.reason;
    input.disabled = !!reason || !job.jd?.trim();
    input.onchange = count;
    const label = node("label",job.title);
    label.prepend(input);
    const top = node("div","","line");
    top.append(label);
    item.append(top,node("p",[job.company,job.location,job.salary].filter(Boolean).join(" · "),"muted"));
    const tag = reason || (!job.jd?.trim() ? "缺少岗位正文" : result.recommended ? "推荐" : "需要核对");
    top.append(node("span",tag,"tag " + (reason ? "skip" : result.recommended ? "" : "check")));
    const line = [result.known.length ? "已有证据 · " + result.known.join("、") : "暂无直接技能证据",
      result.gaps.length && "待补充 · " + result.gaps.join("、"), result.pending.length && "待核实 · " + result.pending.join("、")];
    if (!reason) item.append(node("p",line.filter(Boolean).join("\n")));
    const details = node("details","");
    const preview = node("p",greeting(job));
    details.append(node("summary","查看岗位和招呼语"),node("p",job.jd || "未读取到岗位正文"),preview);
    if (source === "boss" && result.url) {
      details.append(Object.assign(node("a","原岗位 ↗"),{href:result.url,target:"_blank",rel:"noopener noreferrer"}));
    }
    if (!reason) item.append(details);
    if (source !== "sample" && job.jd?.trim()) {
      const save = node("button",result.tracked ? "已有投递记录" : "加入待投递","secondary");
      save.disabled = !!result.tracked;
      save.onclick = async () => {
        save.disabled = true;
        try {
          const {results:[saved]} = await api("apply/review",{jobs:[job],save:true});
          const record = await api("applications",{job_id:saved.job_id,jd_version_id:saved.jd_version_id,
            title:job.title,company:job.company || "",stage:"saved"});
          save.textContent = record.existing ? "已有投递记录" : "已加入待投递";
        } catch (err) { note(err.message); save.disabled = false; }
      };
      item.append(save);
    }
    return {item, job, result, input, preview};
  }
  async function review(rows, kind, token = "") {
    if (busy) throw Error("正在分析上一批岗位。");
    if (!rows.length || rows.length > 500) throw Error("每批支持 1–500 个岗位。");
    const signature = JSON.stringify(config());
    busy = true;
    reset();
    source = kind;
    const seen = new Set(), items = [];
    try {
      for (let i=0;i<rows.length;i+=20) {
        note("正在本机复核 " + Math.min(i+20,rows.length) + " / " + rows.length);
        const part = rows.slice(i,i+20);
        const {results} = await api("apply/review",{jobs:part.map(r=>r.job)});
        part.forEach(({job,blocked},k) => {
          const key = job.jobId || job.title;
          items.push(display(job,results[k],seen.has(key) ? "本批重复" : blocked));
          seen.add(key);
        });
      }
      if (signature !== JSON.stringify(config())) throw Error("方案已变更，请重新分析。");
      entries = items.sort((a,b) => Number(a.input.disabled)-Number(b.input.disabled) ||
        Number(b.result.recommended)-Number(a.result.recommended) || b.result.known.length-a.result.known.length);
      batch = token;
      $("list").replaceChildren(...entries.map(row=>row.item));
      $("review").hidden = false;
      $("setup").hidden = true;
      $("connection").textContent = kind === "boss" ? "BOSS 直聘" : kind === "sample" ? "虚构示例" : "手动录入";
      $("next").textContent = kind === "boss" ? "选好后回插件点「核对并投递」。加入待投递可保留记录，不会发送消息。"
        : kind === "sample" ? "仅用于体验筛选，不会同步到插件或保存记录。" : "可保存到投递进度，再到原平台投递。";
      $("pick").disabled = !entries.some(r=>r.result.recommended && !r.input.disabled);
      count();
      note("");
    } finally { busy = false; }
  }
  $("reset").onclick = reset;
  $("pick").onclick = () => { for (const r of entries) r.input.checked = r.result.recommended && !r.input.disabled; count(); };
  $("clear").onclick = () => { for (const r of entries) r.input.checked = false; count(); };
  const sample = () => review([
    {job:{title:"AI Agent 开发",company:"示例 · 青杉科技",location:"深圳",salary:"15–22K",jd:"使用 Python 和 LangGraph 开发智能体。"}},
    {job:{title:"数据分析师",company:"示例 · 拾光数据",location:"上海",jd:"使用 SQL、Tableau 进行业务数据分析。"}},
    {job:{title:"驻场开发",company:"示例 · 松石软件",jd:"维护 Java 项目。"},blocked:"示例 · 插件已排除"}
  ],"sample");
  $("sample").onclick = () => sample().catch(err=>note(err.message));
  $("paste").onsubmit = async e => {
    e.preventDefault();
    try {
      await review([{job:Object.fromEntries(new FormData(e.target))}],"manual");
      $("manual").open = false;
    } catch (err) { note(err.message); }
  };
  if (!demo) window.addEventListener("message",async e => {
    const msg = e.data;
    if (e.source !== window || e.origin !== location.origin || msg?.from !== "jg-extension") return;
    const reply = data => window.postMessage({from:"jg-page",id:msg.id,...data},location.origin);
    try {
      if (msg.action === "plan") reply({plan:config()});
      if (msg.action === "review") {
        if (msg.signature !== JSON.stringify(config())) throw Error("请重新读取投递方案。");
        await review(msg.rows,"boss",msg.batch);
        reply({ok:true});
      }
      if (msg.action === "selection") {
        if (busy || !batch || msg.batch !== batch || source !== "boss") throw Error("请重新交给 Agent 筛选。");
        reply({ids:picked().map(r=>r.job.jobId),signature:JSON.stringify(config())});
      }
    } catch (err) { note(err.message); reply({error:err.message}); }
  });
  load().catch(err=>note(err.message));
})();
