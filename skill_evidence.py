import re
from dataclasses import dataclass
from typing import Literal

from report_features import KEYWORD_VARIANTS, MULTI_AGENT, PROMPT_TERMS, RAG_TERMS, keyword_pattern, rag_workflow_present


EvidenceState = Literal['declared', 'demonstrated', 'related', 'absent']
LEGACY_STATUS = {'declared': 'partial', 'demonstrated': 'matched', 'related': 'partial', 'absent': 'missing'}
GROUNDED_RELATED = {'adjacent_practice', 'technical_context'}
SECTION = re.compile(
    r'^\s*(?:#{1,6}\s*)?(?P<heading>专业技能|核心技能|技术技能|技术栈|技能|项目经历|个人项目|课程项目|实习经历|工作经历|'
    r'教育背景|教育经历|其他经历|个人简介|项目|实习|工作|Skills|Technical Skills|Projects|Experience|Education)'
    r'(?=\s|[：:｜|]|$)\s*[：:｜|]?\s*', re.I,
)
SKILL_SECTIONS = {'专业技能', '核心技能', '技术技能', '技术栈', '技能', 'skills', 'technical skills'}
TECH_ALIASES = {
    'python': ('Python',), 'sql': ('SQL', '结构化查询语言'), 'langgraph': ('LangGraph',),
    'api 开发': ('API', '接口开发'), 'api开发': ('API', '接口开发'),
    'agent 编排框架与平台': ('Agent Workflow', '智能体工作流', '智能体编排', 'LangGraph'),
}
LANGUAGES = {'python', 'javascript', 'typescript', 'java', 'go', 'rust', 'c++', 'c#', 'php', 'ruby'}
QUERY_SKILLS = {'sql', '结构化查询语言'}
WORKFLOW_SKILLS = {'langgraph', 'agent workflow', '智能体工作流', '智能体编排', 'agent 编排框架与平台'}
CITATION_TERMS = {'python', 'sql', 'langgraph'}
CLAUSE_BREAK = re.compile(r'[。！？；;，,]+|\.(?=\s|$)')
BULLET = re.compile(r'^(?:[-*•]\s+|\d+[.)]\s+|\d+、\s*)')
NEGATED = re.compile(
    r'尚未|从未|没有|不会|未(?:使用|编写|学习|参与|实践|做过|开发)|计划|打算|准备学习|希望学习|仅听说|'
    r'\b(?:never|not yet|no experience|plan to|planning to)\b', re.I,
)
MENTION_ONLY = re.compile(
    r'会议记录|会议纪要|文档整理|整理文档|被提及|译名|课程名称|会议中提到|团队其他同事|由(?:同事|他人)|'
    r'(?:团队|项目组)(?:统一)?(?:使用|采用)|候选方案|候选技术|尚未采用|会议示例|工具列表|技能清单|'
    r'\b(?:mentioned|meeting minutes|discussed|considered|used by colleagues)\b', re.I,
)
READING = re.compile(r'^(?:阅读|浏览|观看|只看过|查阅|(?:read|watch(?:ed)?|browsed)\b)', re.I)
SUPPORT_WORK = re.compile(r'协助|评审|参与|支持|\b(?:reviewed|supported|assisted)\b', re.I)
DECLARATION = re.compile(
    r'(?:熟悉|熟练(?:掌握|使用)?|了解|掌握|精通|学习过|接触过|入门|基础(?:的|使用)?|擅长|'
    r'familiar with|proficient in|knowledge of|basic knowledge of|learning)\s*$', re.I,
)
TOOL_LINK = re.compile(r'(?:使用|基于|采用|借助|利用|通过|用|\busing|\bwith|\bin)\s*$', re.I)
DEVELOP = r'开发|编写|编程|实现|构建|搭建|设计|重构|编排|部署|维护|测试|验证|采集|处理|自动化|集成|查询|分析|调试|优化|'
EN_ACTION = r'\b(?:build|built|develop(?:ed)?|wrote|write|writ(?:ten|ing)|implement(?:ed)?|test(?:ed)?|query|queried|analy[sz](?:e|ed)|automat(?:e|ed)|deploy(?:ed)?|maintain(?:ed)?)\b'
ACTION = re.compile(DEVELOP + EN_ACTION, re.I)
ACTION_AT_START = re.compile(
    r'^[\s：:\-]*(?:完成|负责|用于|来|to\s+)?\s*(?:数据库\s*)?(?:' + DEVELOP + EN_ACTION + ')', re.I,
)
BUILD_PREFIX = re.compile(
    r'(?:开发|编写|实现|构建|搭建|设计)(?:过|了)?(?:一个|一套|一项)?'
    r'(?:带[^\s]{1,18}的|基于)?\s*$',
)
TECH_OBJECT = re.compile(
    r'脚本|程序|游戏|服务|工具|接口|配置|数据库|查询|数据|流水线|工作流|系统|组件|模板|平台|问答|'
    r'\b(?:scripts?|applications?|apps?|games?|services?|tools?|APIs?|databases?|queries|data|workflows?|pipelines?|systems?|components?)\b',
    re.I,
)
PRACTICE_REQUIRED = re.compile(
    r'(?:有|具备|要求|需要|必须|至少)[^。；]{0,35}(?:使用|开发|项目|实操|实践|实战|工作)经验|'
    r'(?:开发|项目|实操|实践|实战|工作)经验|能够独立|能独立|必须[^。；]{0,18}(?:编写|开发|实践)|'
    r'\b(?:hands-on|professional experience|experience (?:with|using|in))\b', re.I,
)


@dataclass(frozen=True)
class SkillEvidence:
    state: EvidenceState
    reason: str
    quote: str = ''

    def report(self) -> dict:
        return {
            'status': self.state,
            'reason': self.reason,
            'quote': self.quote,
            'suggested_status': LEGACY_STATUS[self.state],
            'needs_confirmation': self.state in ('declared', 'related'),
        }


def normalize(text: str) -> str:
    return re.sub(r'\s+', '', text).casefold()


def aliases_for(name: str) -> tuple[str, ...]:
    key = name.casefold().strip()
    if KEYWORD_VARIANTS.get(key) == PROMPT_TERMS:
        return (*PROMPT_TERMS, 'Prompt', '提示词')
    if re.match(r'^RAG(?:$|[/ （(])', name, re.I):
        return RAG_TERMS
    return TECH_ALIASES.get(key, KEYWORD_VARIANTS.get(key, (name,)))


def clauses(resume: str):
    skill_section = False
    for line in resume.splitlines():
        line = BULLET.sub('', line.strip())
        heading = SECTION.match(line)
        if heading:
            skill_section = heading['heading'].casefold() in SKILL_SECTIONS
            line = line[heading.end():]
        for clause in CLAUSE_BREAK.split(line):
            if clause.strip():
                yield clause.strip(), skill_section


def classify_clause(name: str, matchers: tuple, clause: str, skill_section: bool) -> SkillEvidence:
    hits = [hit for matcher in matchers if (hit := matcher.search(clause))]
    key = name.casefold().strip()
    rag_workflow = aliases_for(name) == RAG_TERMS and rag_workflow_present(clause)
    multiple_agents = bool(MULTI_AGENT.search(name) and MULTI_AGENT.search(clause))
    if NEGATED.search(clause):
        return SkillEvidence('related', 'negated_or_planned', clause) if hits else SkillEvidence('absent', 'no_evidence')
    if MENTION_ONLY.search(clause) or READING.search(clause):
        return SkillEvidence('related', 'mention_only', clause) if hits else SkillEvidence('absent', 'no_evidence')
    if skill_section and hits:
        return SkillEvidence('declared', 'skills_section', clause)
    if (rag_workflow and ACTION.search(clause)) or (
        multiple_agents and re.search(r'分别负责|协作|并行|编排|orchestrat|cooperat', clause, re.I)
    ):
        return SkillEvidence('demonstrated', 'described_workflow', clause)
    for hit in hits:
        before, after = clause[:hit.start()], clause[hit.end():]
        if TOOL_LINK.search(before) and (
            ACTION_AT_START.match(after) or (ACTION.search(before) and TECH_OBJECT.search(before))
        ):
            return SkillEvidence('demonstrated', 'linked_action', clause)
        if ACTION_AT_START.match(after) and TECH_OBJECT.search(after):
            return SkillEvidence('demonstrated', 'linked_action', clause)
        if BUILD_PREFIX.search(before) and (
            TECH_OBJECT.search(after) or key in {'api 开发', 'api开发'} or aliases_for(name) == RAG_TERMS
        ):
            return SkillEvidence('demonstrated', 'linked_action', clause)
        if DECLARATION.search(before):
            return SkillEvidence('declared', 'stated_proficiency', clause)
    if hits:
        if SUPPORT_WORK.search(clause) and TECH_OBJECT.search(clause):
            return SkillEvidence('related', 'technical_context', clause)
        return SkillEvidence('related', 'mention_only', clause)
    adjacent = (
        r'编写.{0,10}(?:脚本|程序)|实现.{0,10}(?:服务|接口)|\bwrote scripts\b' if key in LANGUAGES else
        r'数据库查询|查询数据库|数据库报表|\bdatabase quer' if key in QUERY_SKILLS else
        r'编排.{0,10}(?:智能体|工作流)|(?:智能体|Agent).{0,8}工作流' if key in WORKFLOW_SKILLS else ''
    )
    if adjacent and re.search(adjacent, clause, re.I):
        return SkillEvidence('related', 'adjacent_practice', clause)
    return SkillEvidence('absent', 'no_evidence')


def assess_skill_evidence(name: str, resume: str, quote: str | None = None) -> SkillEvidence:
    matchers = tuple(re.compile(keyword_pattern(term), re.I) for term in aliases_for(name))
    selected = normalize(quote) if quote else ''
    eligible = [
        clause for clause in clauses(resume) if not selected
        or selected in normalize(clause[0]) or normalize(clause[0]) in selected
    ]
    ranked = [
        classify_clause(name, matchers, text, is_skills) for text, is_skills in eligible
    ]
    order = {'absent': 0, 'related': 1, 'declared': 2, 'demonstrated': 3}
    best = max(ranked, key=lambda item: (order[item.state], item.reason in GROUNDED_RELATED),
               default=SkillEvidence('absent', 'no_evidence'))
    if quote and best.state == 'demonstrated' and any(matcher.fullmatch(quote.strip()) for matcher in matchers):
        return SkillEvidence('related', 'quote_lacks_practice_context', quote)
    return best


def validate_skill_claim(name: str, jd_quote: str, resume: str, quote: str | None, status: str) -> None:
    matchers = tuple(re.compile(keyword_pattern(term), re.I) for term in aliases_for(name))
    relevant = [text for text, _ in clauses(jd_quote) if any(matcher.search(text) for matcher in matchers)]
    if name.casefold().strip() in CITATION_TERMS and not relevant:
        raise ValueError(f'{name} 的 JD 依据没有体现该技能，请改用相关岗位原文。')
    if status == 'missing' or not quote:
        return
    evidence = assess_skill_evidence(name, resume, quote)
    if evidence.state == 'absent' or (evidence.state == 'related' and (
        status == 'matched' or evidence.reason not in GROUNDED_RELATED
    )):
        raise ValueError(f'{name} 的 resume_evidence 未能证明该技能，请引用相关原文或标为 missing。')
    if status == 'matched' and evidence.state == 'declared' and any(
        PRACTICE_REQUIRED.search(clause) for clause in (relevant or [jd_quote])
    ):
        raise ValueError(f'{name} 的岗位要求实际经验，仅有简历自述，请改为 partial 或引用实践原文。')
