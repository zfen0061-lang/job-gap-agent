// Project only job fields. No cookies, profiles, recruiter IDs, chat, resume or full exports.
export function project(task, done) {
  const fields = {title:160,company:120,location:120,salary:80,jd:12000};
  return (task.results || []).map(row => {
    const job = {jobId:String(row.job?.jobId || "")};
    if (!/^[\w-]{1,128}$/.test(job.jobId)) throw Error("岗位标识无效，请重新扫描。");
    for (const [key,max] of Object.entries(fields)) {
      job[key] = String(row.job[key] || "").slice(0,max);
    }
    const blocked = done.has(job.jobId) ? "已处理" : row.decision !== "pass" ?
      "插件已排除 · " + (row.reasonTexts || []).join("、").slice(0,120) : "";
    return {job,blocked};
  });
}

export function exactSelection(rows, ids) {
  if (!Array.isArray(ids) || !ids.length) throw Error("请先在投递助手勾选岗位。");
  const selected = new Set(ids);
  const found = rows.filter(r => selected.has(r.job.jobId));
  if (selected.size !== ids.length || found.length !== ids.length ||
      new Set(found.map(r=>r.job.jobId)).size !== ids.length ||
      found.some(r => r.blocked || !r.job.title.trim() || !r.job.jd.trim())) {
    throw Error("岗位已处理、重复、被排除或信息不全，请重新复核。");
  }
  return found.map(r => r.job);
}

export function snapshot(task, config, rows) {
  return JSON.stringify([task.id, config.filters, config.messageTemplate, rows]);
}
