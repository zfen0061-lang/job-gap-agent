const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

class Element {
  constructor() {
    this.children = [];
    this.handlers = new Map();
    this.value = "";
    this.checked = false;
    this.classList = { toggle() {} };
  }

  get textContent() {
    return (this.text || "") + this.children.map((child) => child.textContent ?? child).join("");
  }

  set textContent(text) { this.text = text; this.children = []; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  setAttribute(name, value) { this[name] = value; }
  removeAttribute(name) { delete this[name]; }
  addEventListener(event, handler) { this.handlers.set(event, handler); }
  focus() {}
}

const fields = new Map();
function field(id) {
  if (!fields.has(id)) fields.set(id, new Element());
  return fields.get(id);
}

const url = "https://example.com/official/job/detail";
const source = { url, source_type: "official", retrieval: "official-search" };
const report = {
  target: "测试岗位", mode: "测试", match_percentage: 33.3,
  sources: [source],
  eligibility: [{
    conditions: [
      { label: "学历", status: "符合", jd_evidence: "本科门槛", required: "本科", candidate: "本科" },
      { label: "毕业届次", status: "待确认", reason: "jd_unavailable" },
      { label: "工作地点", status: "不符合", jd_evidence: "工作地点上海", required: "上海", candidate: "深圳" },
      { label: "实习时长", status: "待确认", reason: "availability_lower_bound" },
    ],
  }],
  job_check: { risk: "关键信息待确认", keywords: [] },
  skills: [], gap_analysis: [], resume_suggestions: [],
};
const calls = [];
const context = vm.createContext({
  document: { getElementById: field, createElement: () => new Element() },
  FormData: class {},
  async fetch(endpoint, options) {
    calls.push([endpoint, JSON.parse(options.body)]);
    return {
      ok: true,
      headers: { get: (name) => name === "X-Job-Source-Receipt" ? "signed-receipt" : "application/json" },
      async json() {
        return endpoint === "/api/job" ? { title: "测试岗位", text: "岗位原文", url } : { report };
      },
    };
  },
});
vm.runInContext(fs.readFileSync(path.join(__dirname, "../web/app.js"), "utf8"), context);

async function main() {
  context.renderRecommendations({
    direction: "AI Agent",
    results: [{
      company: "测试公司", report, stars: 2, label: "先确认", missing: [],
      match_evidence: [{ skill: "Python", resume: "熟悉 Python", jd: "JD 要求 Python",
                         skill_evidence: { status: "declared" } }],
    }],
    notices: [],
  }, "模拟简历");
  const card = field("recommendation-list").textContent;
  for (const text of ["学历 · 符合", "毕业届次 · 待确认", "工作地点 · 不符合", "实习时长 · 待确认",
    "JD 要求 Python", "技能自述 · 实践待确认", "在招状态以官网为准"]) {
    assert.ok(card.includes(text), text);
  }

  field("url").value = url;
  field("resume").value = "模拟简历";
  await field("fetch").handlers.get("click")();
  field("analysis").handlers.get("submit")({ preventDefault() {} });
  await new Promise(setImmediate);
  assert.equal(calls[1][1].source_receipt, "signed-receipt");
  assert.equal(calls[1][1].source_url, url);
  assert.match(field("source-status").textContent, /招聘官网来源/);

  field("url").value = "https://example.com/manual";
  field("url").handlers.get("input")();
  field("analysis").handlers.get("submit")({ preventDefault() {} });
  await new Promise(setImmediate);
  assert.equal(calls[2][1].source_url, "https://example.com/manual");
  assert.equal(calls[2][1].source_receipt, undefined);

  context.renderReport({ ...report, sources: [{ url, source_type: "user_edited" }] }, "模拟简历");
  assert.equal(field("source-status").textContent, "抓取后由用户编辑");
  assert.equal(field("official-link").textContent, "打开原岗位链接");
  process.stdout.write("P0-2 Web rendering and source-receipt flow passed.\n");
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
