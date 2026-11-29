import re
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath

from agent import read_resume_pdf

from .models import ExtractedFact, MAX_FACT_LENGTH, SourceFormat, reject_secret


MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TEXT = 16000
MAX_PDF_PAGES = 30
MAX_FACTS = 300
SECTION_NAMES = {
    '基本信息': 'basic', '个人信息': 'basic', '联系方式': 'basic', 'personal information': 'basic',
    '教育背景': 'education', '教育经历': 'education', '教育信息': 'education', 'education': 'education',
    '工作经历': 'work', '工作经验': 'work', 'work experience': 'work', 'employment': 'work', 'experience': 'work',
    '实习经历': 'internship', '实习经验': 'internship', '实习': 'internship', 'internships': 'internship',
    '项目经历': 'project', '项目经验': 'project', '个人项目': 'project', '课程项目': 'project',
    '科研项目': 'project', '项目': 'project', 'projects': 'project',
    '专业技能': 'skill', '核心技能': 'skill', '技术技能': 'skill', '技能': 'skill', '技术栈': 'skill',
    'skills': 'skill', 'technical skills': 'skill',
    '其他经历': 'other', '获奖经历': 'other', '个人总结': 'other', '自我评价': 'other',
    '奖项与证书': 'other', '个人简介': 'other', 'awards': 'other', 'summary': 'other',
}
SECTION = re.compile(
    r'^(?:#{1,6}\s*)?(?P<name>' + '|'.join(re.escape(name) for name in sorted(SECTION_NAMES, key=len, reverse=True))
    + r')(?:(?:\s*[：:|｜]\s*)(?P<contents>.*)|\s*)$', re.I,
)
NAMED_EXPERIENCE = re.compile(r'^(?:项目名称|项目名|公司名称|公司|机构|project name|employer)\s*[：:]\s*(.+)$', re.I)
PROJECT_TAG = re.compile(r'^(.{1,150}?)\s*[|｜]\s*(?:独立开发|个人项目|团队项目|课程项目)\s*$')
CONTACT = re.compile(r'^(?:姓名|联系信息|邮箱|电子邮箱|手机|电话|微信|求职意向|name|e-?mail|phone)\s*[：:]', re.I)
NAME = re.compile(r'[\u3400-\u9fff]{2,4}')
DATE = re.compile(r'20\d{2}\s*(?:[年./-]|$)')
EDUCATION_TERM = re.compile(r'大学|学院|学士|硕士|博士|本科|university|college|bachelor|master', re.I)
DIVIDER = re.compile(r'^[=—_─\-\s]{2,}$')


@dataclass(frozen=True)
class ParsedResume:
    filename: str
    format: SourceFormat
    digest: str
    facts: tuple[ExtractedFact, ...]


def extract_facts(text: str) -> tuple[ExtractedFact, ...]:
    reject_secret(text)
    facts = []
    category = 'other'
    experience = ''
    explicit_section = False
    for number, raw_line in enumerate(text.splitlines(), 1):
        quote = raw_line.strip()
        if not quote or DIVIDER.fullmatch(quote):
            continue
        if len(quote) > MAX_FACT_LENGTH:
            raise ValueError(f'提取文本第 {number} 行过长，请调整换行后重试。')
        section = SECTION.fullmatch(quote)
        if section:
            category = SECTION_NAMES[section['name'].casefold()]
            experience = ''
            explicit_section = True
            if not section['contents']:
                continue
        value = section['contents'] if section else quote
        local_category = category
        if CONTACT.search(value) or (not facts and NAME.fullmatch(value) and not explicit_section):
            local_category = 'basic'
        elif not explicit_section and DATE.search(value) and EDUCATION_TERM.search(value):
            local_category = 'education'
        title = NAMED_EXPERIENCE.fullmatch(value) if local_category in ('project', 'work', 'internship') else None
        if local_category == 'project' and title is None:
            title = PROJECT_TAG.fullmatch(value)
        if title:
            experience = title[1].strip()
            if len(experience) > 160:
                raise ValueError(f'提取文本第 {number} 行的经历名称过长。')
        facts.append(ExtractedFact(
            category=local_category, experience=experience if local_category in ('project', 'work', 'internship') else '',
            text=value, source_quote=quote, source_line=number,
        ))
        if len(facts) > MAX_FACTS:
            raise ValueError(f'提取到的条目超过 {MAX_FACTS} 条，请先精简简历。')
    if not facts:
        raise ValueError('简历没有可保存的经历正文。')
    return tuple(facts)


def parse_resume(filename: str, content: bytes) -> ParsedResume:
    filename = PurePosixPath(filename.replace('\\', '/')).name
    if not filename or len(filename) > 180 or any(not char.isprintable() for char in filename):
        raise ValueError('简历文件名无效。')
    reject_secret(filename)
    if not content or len(content) > MAX_FILE_BYTES:
        raise ValueError('请上传非空且不超过 10 MB 的简历。')
    suffix = PurePosixPath(filename).suffix.casefold()
    if suffix == '.pdf':
        if not content.startswith(b'%PDF-'):
            raise ValueError('该文件不是有效的 PDF 简历。')
        text = read_resume_pdf(BytesIO(content), max_pages=MAX_PDF_PAGES)
        file_format = 'pdf'
    elif suffix == '.txt':
        try:
            text = content.decode('utf-8-sig')
        except UnicodeDecodeError:
            raise ValueError('请将 TXT 简历保存为 UTF-8 后重试。') from None
        file_format = 'txt'
    else:
        raise ValueError('本阶段支持带文字层的 PDF 或 UTF-8 TXT 简历。')
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    if not 1 <= len(text) <= MAX_TEXT or any(ord(char) < 32 and char not in '\n\t' for char in text):
        raise ValueError(f'简历需要 1–{MAX_TEXT} 个可提取文本字符，并且不能包含二进制控制字符。')
    return ParsedResume(filename, file_format, sha256(text.strip().encode()).hexdigest(), extract_facts(text))
