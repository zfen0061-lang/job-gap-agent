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
const fields = ["industry", "category", "market", "country_or_region", "grade", "status"];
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

function companyCard(company) {
  const card = element("article", "", "panel company-card");
  const verified = company.status === "verified";
  const name = element("div", "", "company-name");
  name.append(element("h3", company.name));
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
  return card;
}

function render() {
  const terms = $("query").value.trim().split(/\s+/).map(normalize).filter(Boolean);
  const filters = fields.map((field) => [field, $(field).value]);
  const matches = companies.filter((company) => terms.every(
    (term) => company.searchNames.some((name) => name.includes(term)),
  ) && filters.every(([field, value]) => !value || company[field] === value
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
    const response = await fetch("/api/career/companies?coverage=v32", {headers: {"X-Profile-Request": "1"}});
    if (!response.ok) throw new Error("directory unavailable");
    const data = await response.json();
    companies = data.companies.map((company) => ({
      ...company, searchNames: [company.name, company.name_en, company.id].map(normalize),
    }));
    $("summary").textContent = `目录 ${companies.length} 家 · 官方入口已核验 ${companies.filter((row) => row.status === "verified").length} 家`;
    for (const field of ["industry", "category", "country_or_region"]) {
      $(field).length = 1;
      const values = [...new Set(companies.map((company) => company[field]).filter(Boolean))];
      values.sort((a, b) => (categories[a] || a).localeCompare(categories[b] || b, "zh-CN"));
      for (const value of values) $(field).add(new Option(categories[value] || value, value));
    }
    const query = new URLSearchParams(location.search);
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
for (const field of fields) $(field).addEventListener("change", updateFilters);
for (const [id, step] of [["previous", -1], ["next", 1]]) {
  $(id).addEventListener("click", () => {
    page += step;
    render();
    $("results-title").scrollIntoView({block: "start"});
  });
}
$("retry").addEventListener("click", loadCompanies);
loadCompanies();
