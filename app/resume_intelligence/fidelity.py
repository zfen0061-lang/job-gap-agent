"""Conservative local preservation of DOCX layouts and PDF round-trip exports."""

import os
import re
import shutil
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.dom import Node, minidom
from xml.parsers.expat import ExpatError
from xml.sax.saxutils import escape
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from PIL import Image, ImageChops
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from pypdf.generic import DictionaryObject

from app.resume_profile.extractor import MAX_FILE_BYTES
from app.resume_profile.importers import (
    MAX_DOCX_ENTRIES, MAX_DOCX_EXPANDED, MAX_DOCX_XML, XML_DECLARATION, _safe_member,
)
from resume_pdf import render_resume_pdf


WORD = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
XML = 'http://www.w3.org/XML/1998/namespace'
RELATIONSHIPS = 'http://schemas.openxmlformats.org/package/2006/relationships'
MAIN = 'word/document.xml'
BLOCKED_PARTS = ('vbaproject', 'word/embeddings/', 'word/activex/', 'word/afchunk')
DYNAMIC_FIELDS = re.compile(r'^\s*(?:DDE(?:AUTO)?|INCLUDETEXT|INCLUDEPICTURE|LINK|DATABASE|IMPORT)\b', re.I)
SHAPES = ('tbl', 'cols', 'drawing', 'pict', 'headerReference', 'footerReference', 'sectPr',
          'rFonts', 'sz', 'color', 'pgMar', 'pgSz', 'tblGrid', 'trHeight')
MAX_EXPORT_PAGES = 12
MAX_RENDERED_BYTES = 30 * 1024 * 1024
CANONICAL = {'docx', 'pdf'}
SOURCE_GUIDANCE = '请上传原始 Word（.docx）文件，或选择标准版式导出。'
WORD_GUIDANCE = '请使用排版稳定的 Word 副本，或选择标准版式导出。'


class QualityError(ValueError):
    def __init__(self, message, report=None):
        super().__init__(message)
        self.report = report or {'passed': False, 'checks': []}


def _xml(data):
    if len(data) > MAX_DOCX_XML:
        raise ValueError('DOCX 文档部分超过处理上限。')
    try:
        decoded = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValueError('DOCX 文档部分须为 UTF-8 XML。') from None
    if '\x00' in decoded or XML_DECLARATION.search(decoded):
        raise ValueError('DOCX 包含不受支持的 XML 声明。')
    try:
        return minidom.parseString(decoded)
    except ExpatError:
        raise ValueError('DOCX 文档 XML 格式无效。') from None


def _package(payload):
    if not 0 < len(payload) <= MAX_RENDERED_BYTES:
        raise ValueError('DOCX 大小超过处理上限。')
    try:
        with ZipFile(BytesIO(payload)) as document:
            members = document.infolist()
            if (len(members) > MAX_DOCX_ENTRIES
                    or sum(item.file_size for item in members) > MAX_DOCX_EXPANDED
                    or len({item.filename.casefold() for item in members}) != len(members)
                    or any(not _safe_member(item.filename) or item.flag_bits & 1 for item in members)):
                raise ValueError('DOCX 压缩结构超过处理上限或包含不安全条目。')
            parts = {}
            for item in members:
                if any(mark in item.filename.casefold() for mark in BLOCKED_PARTS):
                    raise ValueError('DOCX 包含无法安全处理的宏、外部插入内容或活动对象。')
                data = document.read(item)
                if item.filename.endswith('.rels'):
                    relations = _xml(data).getElementsByTagNameNS(RELATIONSHIPS, 'Relationship')
                    if any(rel.getAttribute('TargetMode').casefold() == 'external'
                           and not rel.getAttribute('Type').endswith('/hyperlink') for rel in relations):
                        raise ValueError('DOCX 包含无法安全处理的外部连接资源。')
                if item.filename.startswith('word/') and item.filename.endswith('.xml'):
                    part = _xml(data)
                    instructions = [
                        ''.join(child.data for child in node.childNodes if child.nodeType == Node.TEXT_NODE)
                        for node in part.getElementsByTagNameNS(WORD, 'instrText')
                    ]
                    fields = part.getElementsByTagNameNS(WORD, 'fldSimple')
                    if any(DYNAMIC_FIELDS.match(instruction) for instruction in [*instructions, ''.join(instructions)]) or any(
                        DYNAMIC_FIELDS.match(field.getAttributeNS(WORD, 'instr')) for field in fields
                    ):
                        raise ValueError('DOCX 包含会读取外部内容的自动字段。')
                parts[item.filename] = data
    except (BadZipFile, OSError, RuntimeError, NotImplementedError):
        raise ValueError('文件不是可读取的 DOCX。') from None
    if MAIN not in parts or '[Content_Types].xml' not in parts:
        raise ValueError('DOCX 缺少标准文档部件。')
    return parts


def _zip(parts):
    output = BytesIO()
    with ZipFile(output, 'w', compression=ZIP_DEFLATED) as document:
        for name, content in parts.items():
            document.writestr(name, content)
    return output.getvalue()


def _paragraphs(document):
    return document.getElementsByTagNameNS(WORD, 'p')


def _owned_text(paragraph):
    def belongs(node):
        parent = node.parentNode
        while parent is not paragraph:
            if parent.namespaceURI == WORD and parent.localName == 'p':
                return False
            parent = parent.parentNode
        return True

    return [node for node in paragraph.getElementsByTagNameNS(WORD, 't') if belongs(node)]


def _contents(node):
    return ''.join(part.data for part in node.childNodes if part.nodeType in (Node.TEXT_NODE, Node.CDATA_SECTION_NODE))


def _replace_range(nodes, start, end, replacement):
    """Copy equal spans to the same runs and inherit the nearest edited run for new text."""
    texts = [_contents(node) for node in nodes]
    original = ''.join(texts)
    owners = [index for index, value in enumerate(texts) for _ in value]
    written = [[] for _ in nodes]

    def same_span(left, right):
        for spot in range(left, right):
            written[owners[spot]].append(original[spot])

    same_span(0, start)
    matcher = SequenceMatcher(None, original[start:end], replacement, autojunk=False)
    for action, left, right, new_left, new_right in matcher.get_opcodes():
        if action == 'equal':
            same_span(start + left, start + right)
        elif action != 'delete':
            anchor = min(start + left, end - 1)
            written[owners[anchor]].append(replacement[new_left:new_right])
    same_span(end, len(original))
    for node, value in zip(nodes, written):
        result = ''.join(value)
        if result == _contents(node):
            continue
        for part in list(node.childNodes):
            node.removeChild(part)
        if result:
            node.appendChild(node.ownerDocument.createTextNode(result))
        if result != result.strip():
            node.setAttributeNS(XML, 'xml:space', 'preserve')


def _apply_docx(source, changes, expected_paragraphs):
    original = _package(source)
    document = _xml(original[MAIN])
    if document.documentElement.namespaceURI != WORD:
        raise ValueError('DOCX 正文命名空间不受支持。')
    paragraphs = [_owned_text(paragraph) for paragraph in _paragraphs(document)]
    original_text = [''.join(map(_contents, nodes)) for nodes in paragraphs]
    expected_text = original_text.copy()
    operations = defaultdict(list)
    for old, new in changes:
        hits = []
        for index, text in enumerate(original_text):
            hits.extend((index, match.start(), match.end()) for match in re.finditer(re.escape(old), text))
        if len(hits) != 1:
            raise ValueError('待修改文字在原稿中缺失或重复，无法安全定位。')
        index, start, end = hits[0]
        if any(start < other_end and other_start < end for other_start, other_end, _ in operations[index]):
            raise ValueError('待修改文字的范围重叠。')
        operations[index].append((start, end, new))
    for index, edits in operations.items():
        for start, end, value in sorted(edits, reverse=True):
            _replace_range(paragraphs[index], start, end, value)
            text = expected_text[index]
            expected_text[index] = text[:start] + value + text[end:]
    edited = dict(original)
    edited[MAIN] = document.toxml(encoding='utf-8')
    downloaded = _zip(edited)
    verified = _package(downloaded)
    actual_text = [''.join(map(_contents, _owned_text(paragraph)))
                   for paragraph in _paragraphs(_xml(verified[MAIN]))]
    if actual_text != expected_text or any(original[name] != value for name, value in verified.items() if name != MAIN):
        raise ValueError('修改后原始内容、图片或模板部件无法完整验证。')
    if _signature(original[MAIN]) != _signature(verified[MAIN]):
        raise ValueError('文档的表格、分栏、字体或其他模板结构发生变化。')
    if expected_paragraphs:
        values = iter(_compact(paragraph) for paragraph in actual_text)
        for text in expected_paragraphs:
            target = _compact(text)
            if not target or not any(value == target for value in values):
                raise ValueError('本模板无法容纳审核后的全部内容及顺序。')
    return downloaded


def _signature(content):
    root = _xml(content)
    return {tag: [element.toxml() for element in root.getElementsByTagNameNS(WORD, tag)]
            if tag not in ('tbl', 'drawing', 'pict') else len(root.getElementsByTagNameNS(WORD, tag))
            for tag in SHAPES}


def _compact(text):
    normal = unicodedata.normalize('NFKC', text).replace('\u00ad', '')
    return ''.join(character for character in normal if not character.isspace())


@dataclass
class PdfPage:
    size: tuple[float, float]
    text: str
    spans: list
    photos: list


def _pdf_pages(payload):
    if not payload.startswith(b'%PDF-') or len(payload) > MAX_RENDERED_BYTES:
        raise ValueError('文件不是可读取的 PDF 或超出处理上限。')
    try:
        result = PdfReader(BytesIO(payload))
        if result.is_encrypted or not 1 <= len(result.pages) <= MAX_EXPORT_PAGES:
            raise ValueError('PDF 已加密或超过十二页版式检查限制。')
        open_action = result.root_object.get('/OpenAction')
        if open_action is not None and hasattr(open_action, 'get_object'):
            open_action = open_action.get_object()
        if result.get_fields() or '/AA' in result.root_object or (
            isinstance(open_action, DictionaryObject) and open_action.get('/S') != '/GoTo'
        ) or (
            '/Names' in result.root_object and any(
                key in result.root_object['/Names'] for key in ('/JavaScript', '/EmbeddedFiles')
            )
        ):
            raise ValueError('PDF 含活动表单、附件或自动执行内容。')
        pages = []
        for page in result.pages:
            if '/AA' in page:
                raise ValueError('PDF 含页面自动执行内容。')
            spans = []
            color = ()

            def record_color(operator, values, *_):
                nonlocal color
                if operator in (b'rg', b'g', b'k'):
                    color = (operator, tuple(round(float(v), 2) for v in values))

            def record_text(text, cm, tm, font, size):
                text = _compact(text)
                if not text:
                    return
                if len(spans) >= 8000:
                    raise ValueError('PDF 文字布局超过处理上限。')
                name = str((font or {}).get('/BaseFont', '')).split('+')[-1]
                dx = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                dy = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                spans.append((text, dx, dy, name, round(float(size), 1), color))

            text = _compact(page.extract_text(visitor_text=record_text, visitor_operand_before=record_color) or '')
            photos = [entry.image.convert('RGB').resize((16, 16)).tobytes()
                      for entry in page.images if entry.image is not None]
            size = (float(page.mediabox.width), float(page.mediabox.height))
            if any(not 1 <= value <= 2000 for value in size):
                raise ValueError('PDF 纸张尺寸超出版式检查范围。')
            pages.append(PdfPage(size, text, spans, photos))
    except (PdfReadError, TypeError, KeyError, AttributeError, NotImplementedError, OSError):
        raise ValueError('PDF 无法解析或图片无法验证。') from None
    if not any(page.text for page in pages):
        raise ValueError('没有可提取的 PDF 文字层。')
    return pages


def _expected_pdf_text(original, changes):
    if not changes:
        return original
    normalized = [(_compact(old), _compact(new)) for old, new in changes]
    markers = {}
    for index, (old, new) in enumerate(normalized):
        if not old or original.count(old) != 1:
            raise ValueError('原稿渲染后出现缺字、重复或跨页歧义。')
        token = f'\x01{index}\x02'
        original = original.replace(old, token, 1)
        markers[token] = new
    for token, new in markers.items():
        original = original.replace(token, new, 1)
    return original


def _image_distance(left, right):
    return sum(abs(a - b) for a, b in zip(left, right)) / (len(left) * 255)


def _anchors(page, changed):
    counts = Counter(span[0] for span in page.spans)
    return {text: (x, y, font, size, color)
            for text, x, y, font, size, color in page.spans if len(text) >= 3
            and not any(text in term or term in text for term in changed)
            and counts[text] == 1}


def _review_pdf(reference, rendered, changes):
    before, after = _pdf_pages(reference), _pdf_pages(rendered)
    if len(before) != len(after):
        raise ValueError('修改后页数发生变化，可能存在溢出。')
    if _expected_pdf_text(''.join(page.text for page in before), changes) != ''.join(page.text for page in after):
        raise ValueError('PDF 原文或修改后文字不完整，或文字层顺序发生变化。')
    changed = [_compact(value) for pair in changes for value in pair if value.strip()]
    for prior, current in zip(before, after):
        if any(abs(left - right) > 2 for left, right in zip(prior.size, current.size)):
            raise ValueError('页面尺寸与原稿不同。')
        prior_images, new_images = prior.photos, current.photos.copy()
        if len(prior_images) != len(new_images):
            raise ValueError('照片、图标或其他图像数量发生变化。')
        for photo in prior_images:
            distances = [_image_distance(photo, candidate) for candidate in new_images]
            index = min(range(len(distances)), key=distances.__getitem__)
            if distances[index] > .09:
                raise ValueError('照片或图标的内容发生变化。')
            new_images.pop(index)
        if not {span[3:6] for span in current.spans} <= {span[3:6] for span in prior.spans}:
            raise ValueError('转换后检测到新的字体、字号或颜色。')
        width, height = current.size
        for _, x, y, *_ in current.spans:
            if x < -3 or y < -3 or x > width + 3 or y > height + 3:
                raise ValueError('检测到文字位于页面边界之外。')
        anchors = _anchors(prior, changed)
        new_anchors = _anchors(current, changed)
        for text, (x, y, font, size, color) in anchors.items():
            other = new_anchors.get(text)
            if not other or abs(x - other[0]) > 4 or abs(y - other[1]) > 4 or other[2:] != (font, size, color):
                raise ValueError('未修改的文字位置或样式发生变化，可能影响表格或分栏。')
    return {'pages': len(after), 'images': sum(len(page.photos) for page in after)}


def find_office():
    configured = os.environ.get('RESUME_SOFFICE')
    if configured:
        return _command_office(Path(configured)) if Path(configured).is_file() else None
    in_path = shutil.which('soffice.com') or shutil.which('soffice') or shutil.which('libreoffice')
    if in_path:
        return _command_office(Path(in_path))
    return next((_command_office(path) for root in ('PROGRAMFILES', 'PROGRAMFILES(X86)') if os.environ.get(root)
                 and (path := Path(os.environ[root]) / 'LibreOffice/program/soffice.exe').is_file()), None)


def _command_office(binary):
    console = binary.with_suffix('.com')
    return str(console if sys.platform == 'win32' and binary.name.casefold() == 'soffice.exe' and console.is_file() else binary)


def _run(command, *, timeout, work_directory=None):
    settings = {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {}
    if work_directory:
        settings['env'] = {**os.environ, **dict.fromkeys(('TEMP', 'TMP', 'TMPDIR'), str(work_directory))}
    try:
        completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, **settings)
    except (TimeoutError, subprocess.TimeoutExpired, OSError):
        raise ValueError('本机版式工具无法启动或处理超时。') from None
    if completed.returncode:
        raise ValueError('本机版式工具未能完成转换或渲染。')


def _office_converter(payload, source_format, target_format):
    binary = find_office()
    if binary is None:
        raise ValueError('当前环境没有可用的 LibreOffice，无法确认保真排版。')
    staging = os.environ.get('RESUME_CONVERTER_TMP')
    if staging and not Path(staging).is_dir():
        raise ValueError('配置的保真转换临时目录不存在。')
    with TemporaryDirectory(prefix='resume-layout-', dir=staging or None) as folder:
        base = Path(folder).resolve()
        source = base / f'layout.{source_format}'
        source.write_bytes(payload)
        profile = base / 'profile'
        user = profile / 'user'
        user.mkdir(parents=True)
        (user / 'registrymodifications.xcu').write_text(
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
            '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
            '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
            '</item></oor:items>', encoding='utf-8',
        )
        parameters = [binary, '-env:UserInstallation=' + profile.as_uri(), '--headless', '--nologo',
                      '--nodefault', '--norestore', '--nolockcheck']
        if source_format == 'pdf':
            parameters.append('--infilter=writer_pdf_import')
        target = 'pdf:writer_pdf_Export' if target_format == 'pdf' else 'docx:Office Open XML Text'
        _run([*parameters, '--convert-to', target, '--outdir', str(base), str(source)], timeout=40,
             work_directory=base)
        output = base / f'layout.{target_format}'
        if not output.is_file() or not 0 < output.stat().st_size <= MAX_RENDERED_BYTES:
            raise ValueError('本机转换没有产生可验证的文档。')
        return output.read_bytes()


def _review_raster(original, changed, pages, *, exact):
    binary = shutil.which('pdftoppm')
    if binary is None:
        raise ValueError('当前环境缺少 Poppler pdftoppm，无法执行可视版式检查。')
    greatest = 0.0
    with TemporaryDirectory(prefix='resume-preview-') as folder:
        base = Path(folder).resolve()
        for name, content in (('before', original), ('after', changed)):
            pdf = base / f'{name}.pdf'
            pdf.write_bytes(content)
            _run([binary, '-r', '95', '-f', '1', '-l', str(pages), '-png', str(pdf), str(base / name)], timeout=30)
        for page in range(1, pages + 1):
            suffix = f'{page:0{len(str(pages))}d}.png'
            try:
                with Image.open(base / ('before-' + suffix)) as left, Image.open(base / ('after-' + suffix)) as right:
                    if left.size != right.size:
                        raise ValueError('原稿与成品的渲染画布不同。')
                    difference = ImageChops.difference(left.convert('RGB'), right.convert('RGB')).convert('L')
                    painted = sum(difference.histogram()[32:])
                    ratio = painted / (left.width * left.height)
                    greatest = max(greatest, ratio)
                    if ratio > (.025 if exact else .11):
                        raise ValueError('渲染差异过大，可能存在照片、表格、分栏或文字溢出问题。')
            except OSError:
                raise ValueError('版式渲染结果不完整。') from None
    return round(greatest, 6)


def preview_pages(payload):
    binary = shutil.which('pdftoppm')
    if not binary:
        return []
    pages = len(_pdf_pages(payload))
    with TemporaryDirectory(prefix='resume-preview-') as folder:
        base = Path(folder).resolve()
        pdf = base / 'preview.pdf'
        pdf.write_bytes(payload)
        _run([binary, '-scale-to', '1100', '-f', '1', '-l', str(pages), '-png',
              str(pdf), str(base / 'page')], timeout=30)
        images = sorted(base.glob('page-*.png'))
        if len(images) != pages or sum(image.stat().st_size for image in images) > 12_000_000:
            raise ValueError('页面预览不完整或文件过大。可打开完整 PDF 查看。')
        return [image.read_bytes() for image in images]


def _validate_replacements(replacements):
    result = []
    for old, new in replacements:
        if not isinstance(old, str) or not isinstance(new, str) or not old.strip() or len(old) > 2000 or len(new) > 2000:
            raise ValueError('替换文字无效或过长。')
        if any(ord(character) < 32 for character in old + new):
            raise ValueError('跨行或跨段落修改需要重新排版。')
        if old != new:
            result.append((old, new))
    if len(result) > 100:
        raise ValueError('原稿保真模式一次最多处理 100 处文字变化。')
    return result


def export_preserving(filename, source, replacements, output_format, *, converter=None, expected_paragraphs=None):
    """Return artifact bytes only after package, text-layer and rendered-layout checks pass."""
    source_format = Path(filename).suffix.casefold().removeprefix('.')
    report = {'passed': False, 'source_format': source_format, 'format': output_format, 'checks': []}
    guidance = SOURCE_GUIDANCE if source_format == 'pdf' else WORD_GUIDANCE
    convert = converter or _office_converter
    try:
        if source_format not in CANONICAL or output_format not in CANONICAL or len(source) > MAX_FILE_BYTES:
            raise ValueError('请选择不超过 10 MB 的 PDF 或 DOCX 原稿。')
        changes = _validate_replacements(replacements)
        if source_format == 'pdf':
            _pdf_pages(source)
            from_word = convert(source, 'pdf', 'docx')
            _package(from_word)
            before_pdf = convert(from_word, 'docx', 'pdf')
            check = _review_pdf(source, before_pdf, [])
            report['pdf_roundtrip_visual_change_ratio'] = _review_raster(source, before_pdf, check['pages'], exact=True)
            report['checks'].append('PDF 转 Word 前后文字、图像和排版')
        else:
            from_word = source
            _package(from_word)
            before_pdf = convert(from_word, 'docx', 'pdf')
        edited = _apply_docx(from_word, changes, expected_paragraphs)
        report['checks'].append('原始部件、版式结构、图片及修改后正文')
        after_pdf = convert(edited, 'docx', 'pdf')
        report.update(_review_pdf(before_pdf, after_pdf, changes))
        report['visual_change_ratio'] = _review_raster(before_pdf, after_pdf, report['pages'], exact=False)
        report['checks'].extend(['页面数量与尺寸、字体颜色和图像', '文字层、可视布局差异与内容边界'])
    except ValueError as error:
        raise QualityError(str(error) + guidance, report) from None
    report['passed'] = True
    return (edited if output_format == 'docx' else after_pdf), report


def render_standard(text, output_format):
    if not isinstance(text, str) or not text.strip() or len(text) > 16000:
        raise ValueError('标准简历正文为空或超出长度限制。')
    if output_format == 'pdf':
        payload = render_resume_pdf(text)
        visible = ''.join(character for character in text if character.isprintable() or character.isspace())
        if ''.join(page.text for page in _pdf_pages(payload)) != _compact(visible):
            raise QualityError('标准 PDF 导出未通过文字层完整性检查，请选择 DOCX。')
        return payload
    if output_format != 'docx':
        raise ValueError('仅支持 DOCX 或 PDF。')
    paragraphs = []
    for line in text.splitlines():
        value = escape(''.join(char for char in line if char.isprintable()))
        paragraphs.append('<w:p><w:r><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" '
                          'w:eastAsia="Microsoft YaHei"/><w:sz w:val="22"/></w:rPr>'
                          f'<w:t xml:space="preserve">{value}</w:t></w:r></w:p>')
    payload = _zip({
        '[Content_Types].xml': b'<?xml version="1.0" encoding="UTF-8"?>'
                               b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                               b'<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                               b'<Default Extension="xml" ContentType="application/xml"/>'
                               b'<Override PartName="/word/document.xml" '
                               b'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                               b'</Types>',
        '_rels/.rels': (f'<Relationships xmlns="{RELATIONSHIPS}"><Relationship Id="rId1" '
                        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
                        'Target="word/document.xml"/></Relationships>').encode(),
        MAIN: (f'<w:document xmlns:w="{WORD}"><w:body>{"".join(paragraphs)}'
               '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="720" '
               'w:left="900" w:bottom="720" w:right="900"/></w:sectPr></w:body></w:document>').encode(),
    })
    paragraphs = _paragraphs(_xml(_package(payload)[MAIN]))
    if len(paragraphs) != len(text.splitlines()):
        raise QualityError('标准 DOCX 导出的段落完整性检查未通过。')
    return payload
