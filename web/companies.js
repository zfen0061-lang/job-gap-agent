"use strict";

const categories = {
  top_tech: "头部互联网与科技",
  established_software: "中大型互联网与软件",
  software_services: "软件与企业服务",
  ai_robotics: "AI、独角兽与机器人",
  growth_tech: "中小型科技与成长企业",
  international: "外企、合资与国际科技",
  finance: "金融机构", consumer: "消费与零售", media: "传媒与创意",
  industrial: "工程制造", health: "医药与医疗", professional: "专业机构",
  logistics: "物流与供应链", travel: "酒店与旅游", built: "建筑与环境",
};
const unverified = {
  needs_review: "待验证",
  no_career_page: "未找到招聘入口",
  inactive: "招聘入口已失效",
  rejected: "来源不实",
};
const prospects = new URLSearchParams(location.search).get("source") === "issuers";
const fields = prospects ? ["board"] : ["industry", "category", "market", "country_or_region", "grade", "status", "size_band", "remote"];
const perPage = 24;
const $ = (id) => document.getElementById("company-" + id);
const normalize = (text) => text.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
let companies = [];
let page = 0;

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function capability(value) {
  return value === true ? "有公开依据" : value === false ? "不支持" : "待确认";
}

function research(company) {
  const box = element("div", "", "research");
  const button = element("button", "查年报 · " + company.issuer, "secondary");
  const body = element("div", "");
  body.setAttribute("role", "status");
  box.append(button, body);
  button.onclick = async () => {
    button.disabled = true;
    body.textContent = "正在向同花顺查询年报…";
    try {
      const response = await fetch("/api/career/companies/" + company.id + "/reports",
        {method:"POST", headers:{"X-Profile-Request":"1"}});
      const data = await response.json();
      if (!response.ok) throw Error(data.error || "年报查询失败。");
      if (data.setup) {
        const link = element("a","获取同花顺 API Key ↗");
        link.href = "https://fuyao.aicubes.cn/admin/";
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        body.replaceChildren(link,element("p","将密钥设为本机用户环境变量 HITHINK_FINANCE_API_KEY，重启求职助手。","muted"));
        return;
      }
      if (!data.reports.length) throw Error("没有可用年报。");
      const table = element("table","");
      const header = element("tr","");
      for (const field of ["年度","营业收入","研发费用","净利润"]) header.append(element("th",field));
      table.append(header);
      const format = n => n == null ? "未披露" : (n/1e8).toLocaleString("zh-CN",{maximumFractionDigits:3});
      for (const row of data.reports) {
        const tr = element("tr","");
        tr.append(element("th",row.year));
        for (const n of [row.operating_income,row.research_and_development_expenses,row.net_profit]) tr.append(element("td",format(n)));
        table.append(tr);
      }
      body.replaceChildren(element("p","同花顺 · 合并年报 · 单位为亿元","muted"),table,
        element("p","面试可以问问，这个团队今年重点投入的项目是什么？如何衡量项目成效？"));
      button.hidden = true;
    } catch (error) { body.textContent = error.message; }
    finally { button.disabled = false; }
  };
  return box;
}

function companyCard(company) {
  const card = element("article", "", "panel company-card");
  const verified = company.status === "verified";
  const name = element("div", "", "company-name");
  name.append(element("h3", company.name));
  if (company.status === "issuer") {
    const link = element("a","在 BOSS 搜这家公司 ↗");
    link.href = "https://www.zhipin.com/web/geek/job?query=" + encodeURIComponent(company.name);
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    card.append(name, element("p",(company.board === "gem" ? "创业板" : "科创板") + " · " + company.issuer,"muted"), link, research(company));
    return card;
  }
  if (["yc", "local"].includes(company.status)) {
    const yc = company.status === "yc";
    const link = element("a", yc ? "查看 YC 岗位 ↗" : "打开 BOSS 原岗位 ↗");
    link.href = company.link;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    card.append(name, element("p", yc ? [company.industry, company.country_or_region,
      company.team_size && company.team_size + " 人", company.remote && "含远程"].filter(Boolean).join(" · ")
      : "本机保存 · 在招状态以原岗位为准", "muted"), link);
    return card;
  }
  if (company.name_en && company.name_en !== company.name) {
    name.append(element("p", company.name_en, "muted"));
  }
  const status = element("p", verified ? "已核验 · " + company.grade + " 级" : (unverified[company.verification_status] || "待验证"),
    verified ? "opportunity-verified" : "opportunity-pending");
  const head = element("div", "", "company-card-header");
  head.append(name, status);
  const skills = element("dl", "", "company-details");
  skills.append(element("dt", "实习"), element("dd", capability(company.internship)),
    element("dt", "校招"), element("dd", capability(company.campus)));
  const profile = [company.industry, company.company_type || categories[company.category] || company.category,
    company.country_or_region].filter(Boolean);
  card.append(head, element("p", profile.join(" · "), "muted"), skills);
  const audit = [];
  if (company.entry_access === "restricted") audit.push("官方入口 · 自动访问受限");
  if (company.jd_readability === "read") audit.push("已抽检职位正文");
  if (company.identity_verification === "unconfirmed") audit.push("企业身份待复核");
  if (audit.length) card.append(element("p", audit.join(" · "), "muted"));
  if (verified) {
    const links = element("ul", "", "company-links");
    const seen = new Set();
    for (const entry of company.entrances) {
      const url = new URL(entry.url);
      if (url.protocol !== "https:" || seen.has(url.href)) continue;
      seen.add(url.href);
      const link = element("a", url.hostname + (url.pathname === "/" ? "" : url.pathname));
      link.href = url.href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      const area = entry.scope === "global" ? "全球或海外" : "中国地区";
      const item = element("li", "");
      item.append(link, element("span", " · " + area + " · " + entry.grade + " 级", "muted"));
      links.append(item);
    }
    card.append(links);
  } else {
    card.append(element("p", company.verification_note || "招聘入口待核验", "muted"));
  }
  if (company.issuer) card.append(research(company));
  return card;
}

function render() {
  const terms = $("query").value.trim().split(/\s+/).map(normalize).filter(Boolean);
  const filters = fields.map((field) => [field, $(field).value]);
  const matches = companies.filter((company) => (!$("listed").checked || company.issuer) && terms.every(
    (term) => company.searchNames.some((name) => name.includes(term)),
  ) && filters.every(([field, value]) => !value || String(company[field]) === value
    || (field === "status" && company.verification_status === value)));
  const start = perPage * page;
  const shown = matches.slice(start, start + perPage);
  $("results").replaceChildren(...shown.map(companyCard));
  $("count").textContent = matches.length
    ? "共 " + matches.length + " 家 · 显示 " + (start + 1) + "–" + (start + shown.length) + " 家"
    : "没有符合筛选条件的企业";
  $("pages").hidden = matches.length <= perPage;
  $("previous").disabled = page === 0;
  $("next").disabled = start + perPage >= matches.length;
}

function updateFilters() {
  page = 0;
  const url = new URL(location.href);
  if ($("listed").checked) url.searchParams.set("listed","1");
  else url.searchParams.delete("listed");
  for (const field of ["query", ...fields]) {
    const value = $(field).value;
    if (value) url.searchParams.set(field, value);
    else url.searchParams.delete(field);
  }
  history.replaceState(null, "", url);
  render();
}

async function loadCompanies() {
  $("retry").hidden = true;
  $("count").textContent = "正在读取企业目录…";
  try {
    const response = await fetch("/api/career/companies?coverage=" + (prospects ? "issuers" : "all"), {headers: {"X-Profile-Request": "1"}});
    if (!response.ok) throw new Error("directory unavailable");
    const data = await response.json();
    companies = data.companies.map((company) => ({
      ...company, searchNames: [company.name, company.name_en, company.id, company.issuer || ""].map(normalize),
    }));
    const count = status => companies.filter(row => row.status === status).length;
    $("summary").textContent = `共 ${companies.length} 家 · 官网已核验 ${count("verified")} · 待验证 ${count("pending")} · YC 线索 ${count("yc")} · 本机新增 ${count("local")}`;
    if (prospects) $("summary").textContent = "巨潮资讯证券简称 · 共 " + companies.length + " 条企业线索 · 不代表正在招聘";
    for (const field of ["industry", "category", "country_or_region"]) {
      $(field).length = 1;
      const values = [...new Set(companies.map((company) => company[field]).filter(Boolean))];
      values.sort((a, b) => (categories[a] || a).localeCompare(categories[b] || b, "zh-CN"));
      for (const value of values) $(field).add(new Option(categories[value] || value, value));
    }
    const query = new URLSearchParams(location.search);
    $("listed").checked = !prospects && query.get("listed") === "1";
    $("extra").open = ["market","country_or_region","grade","status"].some(k=>query.has(k));
    for (const field of ["query", ...fields]) {
      if (query.has(field)) $(field).value = query.get(field);
    }
    updateFilters();
  } catch {
    $("count").textContent = "暂时无法读取企业目录。";
    $("retry").hidden = false;
  }
}

$("filters").addEventListener("submit", (event) => event.preventDefault());
$("filters").addEventListener("reset", () => setTimeout(updateFilters, 0));
$("query").addEventListener("input", updateFilters);
$("listed").addEventListener("change", updateFilters);
for (const field of fields) $(field).addEventListener("change", updateFilters);
for (const [id, step] of [["previous", -1], ["next", 1]]) {
  $(id).addEventListener("click", () => {
    page += step;
    render();
    $("results-title").scrollIntoView({block: "start"});
  });
}
$("retry").addEventListener("click", loadCompanies);
$(prospects ? "issuers" : "directory").setAttribute("aria-current","page");
$("standard").hidden = prospects;
$("boards").hidden = !prospects;
if (prospects) $("guide").textContent = "先找国内目标公司，再到 BOSS 看岗位。请核对招聘主体与证券简称是否一致。";
loadCompanies();
