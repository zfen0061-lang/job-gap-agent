import runpy
import shutil
import unittest
from pathlib import Path

from app.resume_intelligence.fidelity import (
    MAIN, QualityError, _apply_docx, _compact, _package, _pdf_pages, _zip,
    export_preserving, find_office, render_standard,
)


SAMPLES = runpy.run_path(str(Path(__file__).parent / 'fixtures/de_fidelity/build_samples.py'))
WORD = SAMPLES['word_sample']
PDF = SAMPLES['pdf_sample']
OLD, NEW = SAMPLES['OLD'], SAMPLES['NEW']


class FidelityTests(unittest.TestCase):
    def test_package_retains_picture_header_table_columns_and_run_styles(self):
        source = WORD()
        parsed = _package(source)
        updated = _package(_apply_docx(source, [(OLD, NEW)], ['Sample Resume', NEW, 'Python', 'SQL', 'Experience notes']))
        self.assertIn(b'w:num="2"', updated[MAIN])
        self.assertIn(b'<w:tblGrid>', updated[MAIN])
        self.assertIn(b'<w:color w:val="1A5668"', updated[MAIN])
        self.assertEqual({k: v for k, v in parsed.items() if k != MAIN}, {k: v for k, v in updated.items() if k != MAIN})
        self.assertIn(b'Built a ', updated[MAIN])

    def test_ambiguous_anchor_and_unfulfilled_tailoring_fail(self):
        with self.assertRaisesRegex(ValueError, '缺失或重复'):
            _apply_docx(WORD(), [('unmatched anchor', 'replacement')], None)
        with self.assertRaisesRegex(ValueError, '全部内容及顺序'):
            _apply_docx(WORD(), [(OLD, NEW)], ['Experience notes', 'Python'])
        with self.assertRaisesRegex(ValueError, '范围重叠'):
            _apply_docx(WORD(), [(OLD, NEW), ('booking API', 'other API')], None)

    @unittest.skipUnless(shutil.which('pdftoppm'), 'Poppler pdftoppm required for visual validation')
    def test_preservation_pipeline_checks_real_binary_test_samples(self):
        conversions = []

        def contract(blob, direction, target):
            conversions.append((direction, target))
            if direction == 'pdf':
                return WORD()
            changed = b'Built a ' in _package(blob)[MAIN]
            return PDF(NEW if changed else OLD)

        source = PDF()
        updated, report = export_preserving('sample.pdf', source, [(OLD, NEW)], 'pdf', converter=contract)
        self.assertEqual(conversions, [('pdf', 'docx'), ('docx', 'pdf'), ('docx', 'pdf')])
        self.assertTrue(report['passed'])
        self.assertEqual((report['pages'], report['images']), (1, 1))
        self.assertIn(_compact(NEW), _pdf_pages(updated)[0].text)
        self.assertNotIn(_compact(NEW), _pdf_pages(source)[0].text)
        self.assertIn('PDF 转 Word 前后文字、图像和排版', report['checks'])

    def test_quality_blocks_scan_missing_photo_shift_and_page_overflow(self):
        with self.assertRaisesRegex(QualityError, 'PDF 文字层'):
            export_preserving('scan.pdf', PDF(scan=True), [], 'docx')
        for rendering, expected in [
            (PDF(NEW, photo=False), '图像数量'), (PDF(NEW, shifted=True), '文字位置'),
            (PDF(NEW, pages=2), '页数'), (PDF(OLD), '文字不完整'),
        ]:
            with self.subTest(expected=expected), self.assertRaisesRegex(QualityError, expected) as caught:
                outputs = iter((PDF(), rendering))
                export_preserving('sample.docx', WORD(), [(OLD, NEW)], 'docx', converter=lambda *_: next(outputs))
            self.assertFalse(caught.exception.report['passed'])

    def test_standard_downloads_have_selectable_text(self):
        first = '样本简历'
        text = first + '\nPython API'
        self.assertIn(first, _package(render_standard(text, 'docx'))[MAIN].decode())
        self.assertIn(first, _pdf_pages(render_standard(text, 'pdf'))[0].text)

    def test_rejects_docx_external_content_fields_before_invoking_office(self):
        files = _package(WORD())
        files[MAIN] = files[MAIN].replace(
            b'</w:body>', b'<w:p><w:fldSimple w:instr="INCLUDETEXT"><w:r><w:t>sample</w:t>'
            b'</w:r></w:fldSimple></w:p></w:body>',
        )

        def uncalled(*_):
            self.fail('Converter received a document with external fields')

        with self.assertRaisesRegex(QualityError, '自动字段'):
            export_preserving('sample.docx', _zip(files), [(OLD, NEW)], 'pdf', converter=uncalled)

    @unittest.skipUnless(find_office() and shutil.which('pdftoppm'), 'LibreOffice and Poppler required for real conversion')
    def test_real_office_rewrites_formatted_source_to_both_formats(self):
        source = WORD()
        for target in ('docx', 'pdf'):
            with self.subTest(target=target):
                artifact, report = export_preserving('formatted-resume.docx', source, [(OLD, NEW)], target)
                self.assertTrue(report['passed'])
                self.assertEqual(report['pages'], 1)
                self.assertGreaterEqual(report['images'], 1)
                if target == 'pdf':
                    self.assertIn(_compact(NEW), _pdf_pages(artifact)[0].text)
                else:
                    self.assertIn(SAMPLES['PHOTO'], _package(artifact))

    @unittest.skipUnless(find_office() and shutil.which('pdftoppm'), 'LibreOffice and Poppler required for real conversion')
    def test_real_office_pdf_roundtrip_enforces_quality_gate(self):
        try:
            result, quality = export_preserving('photo-columns-table.pdf', PDF(), [(OLD, NEW)], 'pdf')
        except QualityError as failure:
            self.assertRegex(str(failure), '(文字|图像|版式|字体|页数|尺寸).*上传原始 Word')
            self.assertFalse(failure.report['passed'])
        else:
            self.assertTrue(quality['passed'])
            self.assertEqual(quality['images'], 1)
            self.assertIn(_compact(NEW), _pdf_pages(result)[0].text)
