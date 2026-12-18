import {project, exactSelection, snapshot} from "../shared/jg-selection.js";

let jgSignature = "", jgScan = "", jgBatch = "", jgPlanConfig = "";
async function jgRequest(action, data = {}) {
  const url = "http://127.0.0.1:8767/career/apply";
  const tabs = (await chrome.tabs.query({url})).filter(t => t.url === url);
  if (tabs.length !== 1) throw Error("请只打开一个投递助手页面 " + url);
  const reply = await chrome.tabs.sendMessage(tabs[0].id,{action,...data},{frameId:0});
  if (!reply || reply.error) throw Error(reply?.error || "请刷新投递助手页面。");
  return reply;
}
function jgRows() {
  const {task, runner} = state.config || {};
  if (!task?.results?.length || runner?.running || runner?.previewing || runner?.starting || runner?.targetLoop)
    throw Error("请先完成扫描预览。");
  if (!jgSignature || state.formDirty || state.messageDirty ||
      jgPlanConfig !== JSON.stringify([state.config.filters,state.config.messageTemplate]))
    throw Error("方案未读取或有修改，请重新读取并扫描。");
  return project(task, collectDoneJobIds(task.items,task.queue,task.testedJobIds));
}
function jgConfirm(jobs) {
  const dialog = document.createElement("dialog");
  dialog.style.cssText = "width:85%;max-height:75vh;overflow:auto;padding:18px;border:1px solid #ccc;border-radius:14px";
  const title = document.createElement("strong");
  title.textContent = "将向以下 " + jobs.length + " 个岗位发起沟通";
  const list = document.createElement("ol");
  for (const job of jobs) {
    const li = document.createElement("li");
    li.textContent = job.company + " · " + job.title + " · " + job.location;
    list.append(li);
  }
  const body = document.createElement("p");
  body.textContent = state.config.messageTemplate.segments[0].text;
  const warning = document.createElement("p");
  warning.textContent = "若平台已发送招呼语，插件可能跳过重复消息。不会自动发送简历附件。";
  const cancel = document.createElement("button"), send = document.createElement("button");
  cancel.className = send.className = "btn";
  cancel.textContent = "取消";
  send.textContent = "确认并开始沟通";
  dialog.append(title,list,body,warning,cancel,send);
  document.body.append(dialog);
  return new Promise(resolve => {
    cancel.onclick = () => dialog.close();
    send.onclick = e => { if (e.isTrusted) dialog.close("yes"); };
    dialog.onclose = () => { dialog.remove(); resolve(dialog.returnValue === "yes"); };
    dialog.showModal();
  });
}
function jgAction(id, run) {
  $(id).addEventListener("click",async event => {
    if (!event.isTrusted || state.jgBusy) return;
    state.jgBusy = true;
    try { await run(); } catch (err) { toast(err.message,"error",6000); }
    finally { state.jgBusy = false; }
  });
}
jgAction("jgPlan",async () => {
  const {plan} = await jgRequest("plan");
  const data = {version:1,filters:plan.filters,messageTemplate:plan.messageTemplate};
  if (!data.filters || data.messageTemplate?.segments?.length !== 1) throw Error("方案格式错误。");
  jgBatch = jgSignature = "";
  await ensureConfigSavedBeforeDelivery();
  const res = await enqueueConfigSave(() => api(MSG.IMPORT_CONFIG,{data}));
  if (!res?.ok) throw Error(res?.error || "读取失败");
  state.messageDirty = state.formDirty = false;
  await refresh({soft:false});
  jgSignature = JSON.stringify(plan);
  jgPlanConfig = JSON.stringify([state.config.filters,state.config.messageTemplate]);
  state.jgPreview = false;
  toast("方案已读取，请点扫描预览。","success");
});
jgAction("jgReview",async () => {
  if (!state.jgPreview) throw Error("请先读取方案并完成一次新扫描。");
  const rows = jgRows();
  const token = crypto.randomUUID();
  jgScan = snapshot(state.config.task,state.config,rows);
  jgBatch = "";
  await jgRequest("review",{rows,signature:jgSignature,batch:token});
  jgBatch = token;
  toast("岗位已送达，请回投递助手勾选。","success",4000);
});
async function jgChosen() {
  if (!jgBatch) throw Error("请先交给 Agent 复核。");
  const reply = await jgRequest("selection",{batch:jgBatch});
  const rows = jgRows();
  if (reply.signature !== jgSignature || snapshot(state.config.task,state.config,rows) !== jgScan)
    throw Error("岗位或方案已变更，请重新扫描复核。");
  return exactSelection(rows,reply.ids);
}
async function jgAuthorize() {
  const jobs = await jgChosen();
  if (!await jgConfirm(jobs)) return null;
  if (JSON.stringify(jobs) !== JSON.stringify(await jgChosen())) throw Error("选择已变化，请再次确认。");
  return jobs.map(j => j.jobId);
}
