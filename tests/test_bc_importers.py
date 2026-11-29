import base64
import ssl
import unittest
from hashlib import sha1
from io import BytesIO
from unittest.mock import Mock, patch
from urllib.error import URLError
from urllib.parse import parse_qs, unquote, urlsplit
from xml.sax.saxutils import escape
from zipfile import ZipFile

from app.resume_profile.importers import _github_json, fetch_github, parse_note, parse_upload, read_job_document


WORD_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
GIT_COMMIT = 'a' * 40
GIT_TREE = 'b' * 40


def paragraph(text, style=''):
    setup = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ''
    return f'<w:p>{setup}<w:r><w:t>{escape(text)}</w:t></w:r></w:p>'


def docx(body, *, preamble='', extras=()):
    buffer = BytesIO()
    with ZipFile(buffer, 'w') as archive:
        archive.writestr('word/document.xml',
                         f'{preamble}<w:document xmlns:w="{WORD_NS}"><w:body>{body}</w:body></w:document>')
        for name, data in extras:
            archive.writestr(name, data)
    return buffer.getvalue()


class DocumentInputsTests(unittest.TestCase):
    def test_docx_keeps_order_headings_and_origins_for_sections_and_table_cells(self):
        data = docx(
            paragraph('项目经历', 'Heading1')
            + paragraph('履历工具', 'Heading2')
            + paragraph('负责验证 12 条输入规则。')
            + f'<w:tbl><w:tr><w:tc>{paragraph("产出测试报告。")}</w:tc></w:tr></w:tbl>'
            + paragraph('教育经历', 'Heading1')
            + paragraph('示例大学 本科 2024.09–2028.06')
        )
        bundle = parse_upload('资料.docx', data)
        self.assertEqual(bundle.format, 'docx')
        self.assertEqual([fact.category for fact in bundle.facts], ['project', 'project', 'project', 'education'])
        self.assertEqual(bundle.facts[1].experience, '履历工具')
        self.assertEqual(bundle.facts[2].source_quote, '产出测试报告。')
        self.assertEqual(bundle.facts[2].locator, 'DOCX 表 1 · 第 1 行 · 第 1 列 · 第 1 段')
        self.assertEqual(bundle.facts[3].locator, 'DOCX 第 5 段')
        self.assertEqual(read_job_document('岗位.docx', data).splitlines()[:3],
                         ['项目经历', '履历工具', '负责验证 12 条输入规则。'])

    def test_markdown_keeps_line_numbers_and_groups_multiple_named_projects(self):
        data = ('# 项目经历\n\n## 配置工具\n- 负责 **Python** 开发。\n'
                '### 技术栈\n- Python、SQLite\n'
                '## 数据系统\n1. 产出[测试报告](https://example.invalid/reports)。\n').encode()
        bundle = parse_upload('资料.markdown', data)
        self.assertEqual(bundle.format, 'md')
        work = next(fact for fact in bundle.facts if fact.source_line == 4)
        self.assertEqual((work.experience, work.source_quote, work.text, work.locator), (
            '配置工具', '- 负责 **Python** 开发。', '负责 Python 开发。', 'Markdown 第 4 行',
        ))
        self.assertEqual(bundle.facts[-1].experience, '数据系统')
        self.assertEqual(bundle.facts[-1].text, '产出测试报告。')
        jd = read_job_document('岗位.md', data)
        self.assertIn('项目经历', jd.splitlines())
        self.assertNotIn('https://example.invalid', jd)

    def test_pdf_txt_routes_reuse_original_resume_formatting_and_jd_preserves_headings(self):
        from resume_pdf import render_resume_pdf

        resume = '项目经历\n配置检查工具 | 个人项目\n使用 Python 检查配置。'
        txt = parse_upload('简历.txt', resume.encode())
        pdf = parse_upload('简历.pdf', render_resume_pdf(resume))
        for bundle in (txt, pdf):
            self.assertEqual(bundle.facts[-1].experience, '配置检查工具')
            self.assertTrue(bundle.facts[-1].source_quote)
        self.assertEqual(read_job_document('岗位.txt', resume.encode()), resume)

    def test_rejects_invalid_oversized_or_unsafe_documents(self):
        examples = (
            ('bad.docx', b'not zip'),
            ('bad.docx', docx(paragraph('内容'), extras=(('../artifact', b'x'),))),
            ('bad.docx', docx(paragraph('内容'), preamble='<!DOCTYPE document>')),
            ('bad.docx', docx(paragraph('内容'), extras=(('word/Document.xml', b'x'),))),
            ('bad.md', b'bad\x00text'),
            ('bad.md', b'a' * 16001),
            ('bad.pptx', b'x'),
        )
        for name, data in examples:
            with self.subTest(name=name, size=len(data)), self.assertRaises(ValueError):
                parse_upload(name, data)

    def test_notes_preserve_original_claims_and_split_projects_without_promoting_status(self):
        text = ('我之前独立做过一个 Python 库存管理系统，负责数据库设计和主要业务逻辑。\n'
                '我做了一个数据看板，使用 SQL 完成整理。')
        bundle = parse_note(text)
        titles = {fact.experience for fact in bundle.facts}
        self.assertEqual(titles, {'Python 库存管理系统', '数据看板'})
        self.assertTrue(all(fact.status == 'source_backed' for fact in bundle.facts))
        self.assertTrue(all(fact.source_quote == text.splitlines()[fact.source_line - 1] for fact in bundle.facts))
        self.assertTrue({'Python', 'SQL'} <= {fact.text for fact in bundle.facts if fact.category == 'skill'})
        self.assertTrue(all(fact.text in fact.source_quote for fact in bundle.facts))
        self.assertTrue(all(fact.experience == '明确选择' for fact in parse_note(text, '明确选择').facts))

    def test_setext_project_titles_and_negated_skill_notes(self):
        wrapped = parse_upload('项目.md', '项目经历\n=========\n配置工具\n---------\n- 维护项目记录。'.encode())
        self.assertEqual(wrapped.facts[-1].experience, '配置工具')
        self.assertEqual(wrapped.facts[-1].source_line, 5)
        bundle = parse_note('我从未使用 SQL。参与 Java 项目评审。熟悉 Python。')
        self.assertEqual([fact.text for fact in bundle.facts if fact.category == 'skill'], ['Python'])


def mock_github(*, private=False, truncated=False):
    raw_files = {
        'README.md': '# 库存系统\nRepository evidence only.'.encode(),
        'requirements.txt': b'flask>=3\n',
        'app.py': b'from flask import Flask\ndef make_app():\n    return Flask(__name__)\n',
        'tests/test_app.py': b'def test_app_starts():\n    assert True\n',
        'credentials.py': b'import something',
        'settings.py': b'import os',
        '.env': b'blocked',
        'sym.py': b'import something',
    }
    files = {
        path: {
            'path': path, 'type': 'blob', 'mode': '120000' if path == 'sym.py' else '100644',
            'sha': sha1(f'blob {len(raw)}\0'.encode() + raw, usedforsecurity=False).hexdigest(), 'size': len(raw),
        }
        for path, raw in raw_files.items()
    }
    calls = []

    def read(url, limit):
        calls.append((url, limit))
        parts = urlsplit(url)
        assert parts.netloc == 'api.github.com'
        root = '/repos/person/inventory'
        if parts.path == root:
            return {'private': private, 'default_branch': 'main'}
        if parts.path == root + '/commits/main':
            return {'sha': GIT_COMMIT, 'commit': {'tree': {'sha': GIT_TREE}}}
        if parts.path == root + '/git/trees/' + GIT_TREE:
            return {'sha': GIT_TREE, 'tree': list(files.values()), 'truncated': truncated}
        path = unquote(parts.path.removeprefix(root + '/contents/'))
        if path not in ('README.md', 'requirements.txt', 'app.py', 'tests/test_app.py'):
            raise AssertionError(f'Unexpected file request: {path}')
        assert parse_qs(parts.query) == {'ref': [GIT_COMMIT]}
        return {**files[path], 'type': 'file', 'encoding': 'base64',
                'content': base64.b64encode(raw_files[path]).decode()}

    return read, calls


class GithubInputsTests(unittest.TestCase):
    def test_tls_eof_retries_with_certificate_validation_and_no_redirects(self):
        url = 'https://api.github.com/repos/example/project'
        first, fallback = Mock(), Mock()
        first.open.side_effect = URLError(ssl.SSLEOFError('connection closed'))
        fallback.open.return_value = BytesIO(b'{"private": false}')
        with patch('app.resume_profile.importers.build_opener', side_effect=[first, fallback]) as factory:
            self.assertEqual(_github_json(url, 1024), {'private': False})
        self.assertEqual(factory.call_count, 2)
        for call in factory.call_args_list:
            self.assertEqual(call.args[0].__name__, '_NoRedirect')
        context = factory.call_args_list[1].args[1]._context
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        first.open.side_effect = URLError(ssl.SSLCertVerificationError('invalid certificate'))
        with patch('app.resume_profile.importers.build_opener', return_value=first) as invalid:
            with self.assertRaisesRegex(ValueError, '暂时无法读取'):
                _github_json(url, 1024)
        self.assertEqual(invalid.call_count, 1)

    def test_github_evidence_uses_public_host_bounded_files_and_verified_pinned_locators(self):
        read, calls = mock_github(truncated=True)
        bundle = fetch_github('https://github.com/person/inventory', request_json=read)
        self.assertEqual(bundle.commit_sha, GIT_COMMIT)
        self.assertEqual(bundle.format, 'github')
        self.assertEqual(len(calls), 7)
        self.assertTrue(any('不完整' in notice for notice in bundle.notices))
        self.assertTrue(all(fact.status == 'repository_backed' for fact in bundle.facts))
        self.assertTrue(all(f'/blob/{GIT_COMMIT}/' in fact.locator for fact in bundle.facts))
        self.assertTrue(any(fact.locator.endswith('requirements.txt#L1') for fact in bundle.facts))
        self.assertTrue(any(fact.locator.endswith('tests/test_app.py#L1') for fact in bundle.facts))

    def test_private_and_unsupported_urls_are_rejected_before_content(self):
        read, calls = mock_github(private=True)
        for url in ('https://github.com.example/person/inventory', 'https://github.com/person/inventory/blob/main',
                    'https://github.com:443/person/inventory', 'https://user@github.com/person/inventory'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                fetch_github(url, request_json=read)
        self.assertEqual(calls, [])
        with self.assertRaisesRegex(ValueError, '公开'):
            fetch_github('https://github.com/person/inventory', request_json=read)
        self.assertEqual(len(calls), 1)

    def test_mismatched_blob_is_not_imported_and_partial_result_is_explicit(self):
        read, _ = mock_github()

        def altered(url, limit):
            result = read(url, limit)
            if '/contents/app.py?' in url:
                result['content'] = base64.b64encode(b'from different import value').decode()
            return result

        bundle = fetch_github('https://github.com/person/inventory', request_json=altered)
        self.assertTrue(any('内容校验' in item for item in bundle.notices))
        self.assertTrue(all('/app.py#' not in item.locator for item in bundle.facts))
