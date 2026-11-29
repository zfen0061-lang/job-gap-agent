import base64
import binascii
import json
import re
import ssl
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from hashlib import sha1, sha256
from io import BytesIO
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
from zipfile import BadZipFile, ZipFile

from agent import read_resume_pdf

from .extractor import MAX_FACTS, MAX_FILE_BYTES, MAX_PDF_PAGES, MAX_TEXT, SECTION, SECTION_NAMES, extract_facts, parse_resume
from .models import MAX_FACT_LENGTH, reject_secret


MAX_DOCX_ENTRIES = 250
MAX_DOCX_EXPANDED = 30 * 1024 * 1024
MAX_DOCX_XML = 4 * 1024 * 1024
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
CONTROLS = re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029]')
XML_DECLARATION = re.compile(r'<!\s*(?:DOCTYPE|ENTITY)\b', re.I)
MARKDOWN_HEADING = re.compile(r'^\s{0,3}(#{1,6})[ \t]+(.+?)(?:\s+#+)?\s*$')
SETEXT = re.compile(r'^\s{0,3}(=+|-+)\s*$')
LIST_MARKER = re.compile(r'^\s*(?:[-*+]\s+|\d+[.)]\s+)')
INLINE_LINK = re.compile(r'!?\[([^]\n]*)\]\([^\n)]*\)')
INLINE_HTML = re.compile(r'</?[A-Za-z][A-Za-z0-9]*(?:\s[^<>]*)?/?>')
GENERIC_HEADING = re.compile(r'^(?:背景|目标|概述|摘要|需求|功能|个人贡献|职责|难点|方案|实现|技术栈|成果|'
                             r'结果|工作内容|总结|参考|附录|架构|环境|测试|background|overview|results?|setup|'
                             r'architecture|tests?|usage|installation)(?:$|\s|[:：])', re.I)
PROJECT_TITLE = re.compile(r'.{2,110}(?:系统|工具|服务|平台|应用|程序|项目|网站|脚本|看板|Agent|API)$', re.I)
NOTE_PROJECT = re.compile(
    r'^(?:我|本人)?(?:之前|曾经|曾)?(?:独立|自主|和同学一起)?(?:做过|做了|开发过|开发了|参与了|参与过|搭建了)'
    r'(?:名为|一个|一套|一款)?\s*[「“《]?([^，,。；;！!？?」”》]{2,90}?(?:系统|工具|服务|平台|应用|程序|'
    r'项目|网站|脚本|看板|Agent|API))(?=[，,。；;！!？?」”》]|$)', re.I,
)
NOTE_SPLIT = re.compile(
    r'(?<=[。！？；!?;])\s*|(?<=[，,])(?=\s*(?:我|本人|主要负责|负责|协助|主导|使用|基于|采用|实现|解决))'
)
NOTE_TECH = re.compile(
    r'(?<![\w.])(?:Python|JavaScript|TypeScript|Java|Go|C\+\+|SQL|SQLite|PostgreSQL|MySQL|'
    r'LangGraph|Flask|FastAPI|React|Vue|PyTorch|Docker|Redis|Pandas|Spark|RAG)(?![A-Za-z0-9_])',
    re.I | re.ASCII,
)
NOTE_TECH_CUE = re.compile(
    r'^(?:我|本人)?(?:独立|主要)?(?:使用的是|使用了|使用|用了|用|基于|采用了|采用|熟悉|掌握)\s*'
)
GITHUB_HOST = 'https://api.github.com'
REPO_URL = re.compile(r'([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,100})')
GIT_SHA = re.compile(r'[a-f0-9]{40}')
MAX_GITHUB_REQUESTS = 8
MAX_GITHUB_FILE = 128 * 1024
MAX_GITHUB_BODY = 512 * 1024
MAX_GITHUB_TREE = 2 * 1024 * 1024
MANIFESTS = {'requirements.txt', 'pyproject.toml', 'package.json', 'go.mod', 'cargo.toml',
             'pom.xml', 'build.gradle', 'build.gradle.kts', 'gemfile', 'composer.json'}
SOURCE_SUFFIXES = {'.py', '.js', '.ts', '.tsx', '.go', '.rs', '.java', '.kt', '.rb', '.php', '.sql', '.cs'}
SENSITIVE_PATH = re.compile(
    r'(?:^|[/_.-])(?:secrets?|credentials?|passwd|passwords?|tokens?|keyrings?|private|certs?|keys?|'
    r'config|configs|settings|id_rsa|id_ed25519|env)(?:$|[/_.-])', re.I,
)


@dataclass(frozen=True)
class CandidateFact:
    category: str
    experience: str
    text: str
    source_quote: str
    source_line: int
    locator: str
    status: str = 'source_backed'


@dataclass(frozen=True)
class CandidateBundle:
    filename: str
    format: str
    digest: str
    facts: tuple[CandidateFact, ...]
    source_url: str = ''
    commit_sha: str = ''
    notices: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Line:
    quote: str
    text: str
    locator: str
    heading: int = 0


def _text_limit(text: str) -> str:
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    if not text.strip() or len(text) > MAX_TEXT or CONTROLS.search(text):
        raise ValueError(f'资料须包含有效文本，且最多 {MAX_TEXT} 个字符。')
    return reject_secret(text)


def _filename(filename: str, content: bytes) -> tuple[str, str]:
    filename = PurePosixPath(filename.replace('\\', '/')).name
    if not filename or len(filename) > 180 or not filename.isprintable():
        raise ValueError('资料文件名无效。')
    if not 1 <= len(content) <= MAX_FILE_BYTES:
        raise ValueError('请上传非空且不超过 10 MB 的资料。')
    return reject_secret(filename), PurePosixPath(filename).suffix.casefold()


def _decode(content: bytes, label: str) -> str:
    try:
        return content.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValueError(f'{label} 需要使用 UTF-8 文本编码。') from None


def _markdown(content: bytes) -> list[_Line]:
    text = _text_limit(_decode(content, 'Markdown'))
    lines = []
    originals = text.split('\n')
    active_fence = ''
    for number, original in enumerate(originals, 1):
        line = original.strip()
        locator = f'Markdown 第 {number} 行'
        fence = re.match(r'^(`{3,}|~{3,})(.*)$', line)
        if fence and (not active_fence or (fence[1].startswith(active_fence) and not fence[2].strip())):
            active_fence = '' if active_fence else fence[1]
            lines.append(_Line(original, '', locator))
            continue
        heading = MARKDOWN_HEADING.match(line) if not active_fence else None
        depth = len(heading[1]) if heading else 0
        if not active_fence:
            next_heading = SETEXT.fullmatch(originals[number]) if number < len(originals) else None
            setext_marker = SETEXT.fullmatch(original)
            if setext_marker and number > 1 and lines[-1].heading and not MARKDOWN_HEADING.match(lines[-1].quote):
                lines.append(_Line(original, '', locator))
                continue
            if not heading and line and not LIST_MARKER.match(line) and not setext_marker and next_heading:
                depth = 1 if next_heading[1].startswith('=') else 2
            line = heading[2] if heading else LIST_MARKER.sub('', line)
            line = INLINE_HTML.sub('', INLINE_LINK.sub(r'\1', line)).strip()
            line = re.sub(r'\*\*(.+?)\*\*|__(.+?)__', lambda match: match[1] or match[2], line)
        lines.append(_Line(original, line, locator, depth))
    return lines


def _safe_member(name: str) -> bool:
    parts = name.rstrip('/').split('/')
    return not any(part in ('', '.', '..') or ':' in part or '\\' in part for part in parts)


def _docx_xml(content: bytes) -> ET.Element:
    try:
        with ZipFile(BytesIO(content)) as package:
            entries = package.infolist()
            if (
                len(entries) > MAX_DOCX_ENTRIES
                or sum(item.file_size for item in entries) > MAX_DOCX_EXPANDED
                or any(not _safe_member(item.filename) or item.flag_bits & 1 for item in entries)
                or len({item.filename.casefold() for item in entries}) != len(entries)
            ):
                raise ValueError('DOCX 压缩包超过解析限制或包含不安全条目。')
            main = package.getinfo('word/document.xml')
            if main.file_size > MAX_DOCX_XML:
                raise ValueError('DOCX 正文超过解析限制。')
            with package.open(main) as document:
                raw = document.read(MAX_DOCX_XML + 1)
    except (KeyError, BadZipFile, NotImplementedError, RuntimeError, OSError):
        raise ValueError('文件不是可识别的 DOCX 文档。') from None
    xml = _decode(raw, 'DOCX 正文')
    if len(raw) > MAX_DOCX_XML or '\x00' in xml or XML_DECLARATION.search(xml):
        raise ValueError('DOCX 正文超过限制或包含不支持的 XML 声明。')
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        raise ValueError('DOCX 正文 XML 无法解析。') from None
    if root.tag != W + 'document':
        raise ValueError('DOCX 缺少标准文档正文。')
    return root


def _paragraph(paragraph: ET.Element) -> tuple[str, int]:
    fragments = []
    nodes = list(reversed(paragraph))
    while nodes:
        element = nodes.pop()
        if element.tag == W + 't':
            fragments.append(element.text or '')
        elif element.tag in (W + 'tab', W + 'br', W + 'cr'):
            fragments.append(' ')
        elif element.tag in (W + 'r', W + 'hyperlink', W + 'sdt', W + 'sdtContent', W + 'smartTag', W + 'ins'):
            nodes.extend(reversed(element))
    style = paragraph.find(W + 'pPr/' + W + 'pStyle')
    outline = paragraph.find(W + 'pPr/' + W + 'outlineLvl')
    name = style.get(W + 'val', '') if style is not None else ''
    heading = re.fullmatch(r'(?:heading|标题)\s*([1-9])', name, re.I)
    outline_level = outline.get(W + 'val', '') if outline is not None else ''
    level = int(heading[1]) if heading else (int(outline_level) + 1 if outline_level in '0 1 2 3 4 5 6 7 8'.split() else 0)
    return ''.join(fragments).strip(), level


def _docx(content: bytes) -> list[_Line]:
    body = _docx_xml(content).find(W + 'body')
    if body is None:
        raise ValueError('DOCX 缺少文档正文。')
    lines = []
    paragraphs = tables = 0
    for node in body:
        if node.tag == W + 'p':
            paragraphs += 1
            text, level = _paragraph(node)
            locator = f'DOCX 第 {paragraphs} 段'
            if node.find(W + 'pPr/' + W + 'numPr') is not None:
                locator += ' · 列表项'
            lines.append(_Line(text, text, locator, level))
        elif node.tag == W + 'tbl':
            tables += 1
            for row, row_node in enumerate(node.findall(W + 'tr'), 1):
                for cell, cell_node in enumerate(row_node.findall(W + 'tc'), 1):
                    for para, para_node in enumerate(cell_node.findall(W + 'p'), 1):
                        text, level = _paragraph(para_node)
                        lines.append(_Line(text, text, f'DOCX 表 {tables} · 第 {row} 行 · 第 {cell} 列 · 第 {para} 段', level))
        if len(lines) > MAX_FACTS * 2:
            raise ValueError('DOCX 段落及表格条目过多。')
    _text_limit('\n'.join(line.text for line in lines))
    return lines


def _resume_structure(lines: list[_Line]) -> list[str]:
    normalized = []
    project_depth = project_title_depth = 0
    for line in lines:
        text = line.text
        depth = line.heading
        section = SECTION.fullmatch(text) if text else None
        category = SECTION_NAMES[section['name'].casefold()] if section else None
        if depth and project_depth and depth > project_depth and category == 'skill':
            text = f"使用技术：{section['contents']}" if section['contents'] else ''
        elif category == 'project':
            project_depth = depth
            project_title_depth = 0
        elif category:
            project_depth = project_title_depth = 0
        elif depth and not GENERIC_HEADING.match(text) and (
            (project_depth and depth > project_depth and (not project_title_depth or depth <= project_title_depth))
            or (PROJECT_TITLE.fullmatch(text) and (not project_title_depth or depth <= project_title_depth))
        ):
            text = f'项目经历：项目名称：{text}'
            project_depth = project_depth or depth
            project_title_depth = depth
        elif depth and project_depth and depth <= project_depth:
            text = f'其他经历：{text}'
            project_depth = project_title_depth = 0
        normalized.append(text)
    return normalized


def _document_lines(suffix: str, content: bytes) -> list[_Line]:
    if suffix == '.docx':
        return _docx(content)
    if suffix in ('.md', '.markdown'):
        return _markdown(content)
    raise ValueError('支持 PDF、TXT、DOCX 和 Markdown 文件。')


def parse_upload(filename: str, content: bytes) -> CandidateBundle:
    filename, suffix = _filename(filename, content)
    if suffix in ('.pdf', '.txt'):
        parsed = parse_resume(filename, content)
        facts = tuple(CandidateFact(
            fact.category, fact.experience, fact.text, fact.source_quote, fact.source_line,
            f'提取文本第 {fact.source_line} 行',
        ) for fact in parsed.facts)
        return CandidateBundle(filename, parsed.format, parsed.digest, facts)
    lines = _document_lines(suffix, content)
    normalized = _resume_structure(lines)
    facts = []
    for fact in extract_facts('\n'.join(normalized)):
        line = lines[fact.source_line - 1]
        original = line.quote.strip()
        if len(original) > MAX_FACT_LENGTH:
            raise ValueError('资料中的原文片段过长，请先拆分。')
        text = line.text if normalized[fact.source_line - 1].startswith('项目经历：项目名称：') else fact.text
        facts.append(CandidateFact(
            fact.category, fact.experience, text, original, fact.source_line, line.locator,
        ))
    digest = sha256('\n'.join(line.quote for line in lines).strip().encode()).hexdigest()
    return CandidateBundle(filename, 'docx' if suffix == '.docx' else 'md', digest, tuple(facts))


def read_job_document(filename: str, content: bytes) -> str:
    _, suffix = _filename(filename, content)
    if suffix == '.pdf':
        if not content.startswith(b'%PDF-'):
            raise ValueError('该文件不是有效的 PDF 岗位说明。')
        return _text_limit(read_resume_pdf(BytesIO(content), max_pages=MAX_PDF_PAGES)).strip()
    if suffix == '.txt':
        return _text_limit(_decode(content, 'TXT')).strip()
    lines = _document_lines(suffix, content)
    return _text_limit('\n'.join(line.text for line in lines)).strip()


def parse_note(text: str, project: str = '') -> CandidateBundle:
    text = _text_limit(text)
    project = reject_secret(project.strip())
    if len(project) > 160 or not all(char.isprintable() for char in project):
        raise ValueError('项目名称无效。')
    selected_project = project
    facts = []
    technologies = set()
    for number, raw in enumerate(text.split('\n'), 1):
        original = raw.strip()
        if len(original) > MAX_FACT_LENGTH:
            raise ValueError('补充内容的单行过长，请先换行。')
        for part in NOTE_SPLIT.split(original):
            part = part.strip()
            if not part:
                continue
            named = NOTE_PROJECT.match(part)
            if named and not selected_project:
                project = named[1].strip()
            facts.append(CandidateFact('project' if project else 'other', project, part, original,
                                       number, f'补充原文第 {number} 行'))
            cue = NOTE_TECH_CUE.match(part)
            declared = named[1] if named else (part[cue.end():] if cue and NOTE_TECH.match(part[cue.end():]) else '')
            if declared:
                for match in NOTE_TECH.finditer(re.split(r'[，,。；;！!？?]|但是|不过', declared, maxsplit=1)[0]):
                    term = match[0]
                    key = (project, term.casefold())
                    if key not in technologies:
                        technologies.add(key)
                        facts.append(CandidateFact('skill', project, term, original, number,
                                                   f'补充原文第 {number} 行'))
        if len(facts) > MAX_FACTS:
            raise ValueError('补充提取的候选事实过多，请分开提交。')
    identity = json.dumps([selected_project, text.strip()], ensure_ascii=False)
    return CandidateBundle('本人补充.txt', 'note', sha256(identity.encode()).hexdigest(), tuple(facts))


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open_github(request: Request):
    try:
        return build_opener(_NoRedirect).open(request, timeout=7)
    except URLError as error:
        if not isinstance(error.reason, ssl.SSLEOFError):
            raise
    # Some Windows connections close the OpenSSL TLS 1.3 handshake. Keep certificate validation.
    verified = ssl.create_default_context()
    verified.minimum_version = ssl.TLSVersion.TLSv1_2
    verified.maximum_version = ssl.TLSVersion.TLSv1_2
    return build_opener(_NoRedirect, HTTPSHandler(context=verified)).open(request, timeout=7)


def _github_json(url: str, max_bytes: int) -> dict:
    request = Request(url, headers={
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent': 'Job-Gap-Agent-Public-Portfolio',
    })
    try:
        with _open_github(request) as response:
            raw = response.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise ValueError('GitHub 响应超过读取上限。')
        payload = json.loads(raw)
    except HTTPError as error:
        if error.code in (403, 429):
            raise ValueError('GitHub 暂不允许读取或已达到请求限制。') from None
        if error.code == 404:
            raise ValueError('无法读取此公开 GitHub 仓库或文件。') from None
        raise ValueError('GitHub 返回不可用响应。') from None
    except (URLError, OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError('暂时无法读取 GitHub 公共资料。') from None
    if not isinstance(payload, dict):
        raise ValueError('GitHub 返回的资料格式不可用。')
    return payload


def _github_repo(url: str) -> tuple[str, str]:
    if len(url) > 300 or not url.isascii() or any(char.isspace() or ord(char) < 32 for char in url):
        raise ValueError('请使用 GitHub 公开仓库主页的 HTTPS 链接。')
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise ValueError('请使用 GitHub 公开仓库主页的 HTTPS 链接。') from None
    match = REPO_URL.fullmatch(parsed.path.removeprefix('/').removesuffix('/'))
    if (parsed.scheme != 'https' or parsed.netloc.lower() != 'github.com'
        or parsed.query or parsed.fragment or not match or match[2] in ('.', '..')):
        raise ValueError('请使用 GitHub 公开仓库主页的 HTTPS 链接。')
    name = match[2].removesuffix('.git')
    if not name or name in ('.', '..'):
        raise ValueError('GitHub 仓库名称无效。')
    return match[1], name


def _github_file(entry: dict) -> str | None:
    path = entry.get('path')
    size = entry.get('size')
    if (
        not isinstance(path, str) or len(path) > 250 or not path.isprintable()
        or entry.get('type') != 'blob' or entry.get('mode') not in ('100644', '100755')
        or type(size) is not int or not 1 <= size <= MAX_GITHUB_FILE
        or not _safe_member(path) or SENSITIVE_PATH.search(path) or any(part.startswith('.') for part in path.split('/'))
    ):
        return None
    name = PurePosixPath(path).name.casefold()
    if name in ('readme', 'readme.md', 'readme.rst', 'readme.txt'):
        return 'readme'
    if name in MANIFESTS:
        return 'manifest'
    if PurePosixPath(name).suffix not in SOURCE_SUFFIXES:
        return None
    if re.search(r'(?:^|/)(?:tests?|specs?)/|(?:^|/)test_|(?:\.test|\.spec|_test)\.', path, re.I):
        return 'test'
    return 'source'


def _blob_text(payload: dict, entry: dict) -> tuple[str, int]:
    encoded = payload.get('content')
    if (payload.get('type') != 'file' or payload.get('encoding') != 'base64'
        or payload.get('path') != entry['path'] or not isinstance(encoded, str) or len(encoded) > MAX_GITHUB_FILE * 2):
        raise ValueError('仓库文件格式不可用。')
    try:
        raw = base64.b64decode(encoded.replace('\n', ''), validate=True)
    except (ValueError, binascii.Error):
        raise ValueError('仓库文件内容无法解码。') from None
    digest = sha1(f'blob {len(raw)}\0'.encode() + raw, usedforsecurity=False).hexdigest()
    if len(raw) != entry['size'] or digest != entry.get('sha') or digest != payload.get('sha'):
        raise ValueError('GitHub 文件未通过提交内容校验。')
    text = _decode(raw, '仓库文件')
    if CONTROLS.search(text.replace('\r\n', '\n').replace('\r', '\n')):
        raise ValueError('跳过无法作为文本读取的仓库文件。')
    return reject_secret(text), len(raw)


def _repo_facts(text: str, source_url: str, name: str, kind: str) -> list[CandidateFact]:
    facts = []
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if len(line) < 3 or len(line) > 500 or not any(char.isalnum() for char in line):
            continue
        if kind in ('source', 'test') and not re.search(
            r'\b(?:import|class|def|function|describe|test|func|fn|it|select|create)\b|=>', line, re.I
        ):
            continue
        facts.append(CandidateFact(
            'project', name, line, line, line_no, f'{source_url}#L{line_no}', 'repository_backed',
        ))
        if len(facts) == 6:
            break
    return facts


def fetch_github(url: str, *, request_json=None) -> CandidateBundle:
    owner, name = _github_repo(url)
    read = request_json if request_json is not None else _github_json
    api = f'{GITHUB_HOST}/repos/{owner}/{name}'
    repo_url = f'https://github.com/{owner}/{name}'
    repo = read(api, 64 * 1024)
    if repo.get('private') is not False or repo.get('visibility', 'public') != 'public':
        raise ValueError('只能读取公开的 GitHub 仓库。')
    branch = repo.get('default_branch')
    if not isinstance(branch, str) or not branch or len(branch) > 180 or not branch.isprintable():
        raise ValueError('GitHub 仓库没有可用的默认分支。')
    commit = read(f'{api}/commits/{quote(branch, safe="")}', 512 * 1024)
    sha = commit.get('sha')
    detail = commit.get('commit')
    tree = detail.get('tree') if isinstance(detail, dict) else None
    tree_sha = tree.get('sha') if isinstance(tree, dict) else None
    if not (isinstance(sha, str) and GIT_SHA.fullmatch(sha) and isinstance(tree_sha, str) and GIT_SHA.fullmatch(tree_sha)):
        raise ValueError('GitHub 没有返回完整提交和文件树标识。')
    listing = read(f'{api}/git/trees/{tree_sha}?recursive=1', MAX_GITHUB_TREE)
    if listing.get('sha') != tree_sha or not isinstance(listing.get('tree'), list):
        raise ValueError('GitHub 文件树未通过核对。')
    notices = ['只读公开仓库的固定提交；候选证据仅描述仓库内容。']
    if listing.get('truncated') is True:
        notices.append('GitHub 文件树返回不完整，本次只检查了已返回的条目。')
    candidates = {'readme': [], 'manifest': [], 'source': [], 'test': []}
    for entry in listing['tree']:
        kind = _github_file(entry) if isinstance(entry, dict) else None
        if kind:
            candidates[kind].append(entry)
    for entries in candidates.values():
        entries.sort(key=lambda item: (item['path'].count('/'), item['path'].casefold()))
    chosen = [(kind, entries[0]) for kind, entries in candidates.items() if entries]
    chosen.extend((kind, entries[1]) for kind, entries in candidates.items() if len(entries) > 1)
    facts = []
    used_bytes = 0
    for kind, entry in chosen[:MAX_GITHUB_REQUESTS - 3]:
        if used_bytes + entry['size'] > MAX_GITHUB_BODY:
            notices.append('达到仓库正文读取上限，已跳过部分文件。')
            break
        path = entry['path']
        escaped = quote(path, safe='/')
        try:
            response = read(f'{api}/contents/{escaped}?{urlencode({"ref": sha})}', MAX_GITHUB_FILE * 2)
            text, size = _blob_text(response, entry)
        except ValueError as error:
            notices.append(str(error))
            continue
        used_bytes += size
        facts.extend(_repo_facts(text, f'{repo_url}/blob/{sha}/{escaped}', name, kind))
    if not facts:
        raise ValueError('公开仓库没有可安全提取的文本证据。')
    identity = f'{owner.casefold()}/{name.casefold()}@{sha}'
    return CandidateBundle(
        f'{owner}/{name}', 'github', sha256(identity.encode()).hexdigest(), tuple(facts),
        source_url=f'{repo_url}/tree/{sha}', commit_sha=sha, notices=tuple(dict.fromkeys(notices)),
    )
