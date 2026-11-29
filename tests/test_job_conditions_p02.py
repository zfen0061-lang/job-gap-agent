import json
import unittest
from unittest.mock import Mock

from agent import analyze, build_report, demo_analysis_json, evidence_fragments, jd_text, my_resume
from jd_sources import Job
from report_features import CandidateProfile, HardRequirement, graduation_years, validate_requirement


class JobConditionTests(unittest.TestCase):
    def test_preferred_attendance_is_not_a_hard_condition(self):
        requirement = HardRequirement(job_id=1, kind='days_per_week', values=['4'], jd_evidence_id=1)
        for quote in ('每周到岗 4 天者优先', '建议每周到岗 4 天', 'Ideally 4 days per week'):
            with self.subTest(quote=quote), self.assertRaises(ValueError):
                validate_requirement(requirement, quote)
        validate_requirement(requirement, '每周至少 4 天，5 天者优先。')

    def test_ambiguous_duration_does_not_produce_a_single_threshold(self):
        requirement = HardRequirement(job_id=1, kind='months', values=['3'], jd_evidence_id=1)
        with self.assertRaises(ValueError):
            validate_requirement(requirement, '研发组实习 3 个月，平台组实习 5 个月。')
        validate_requirement(requirement, '实习 3–5 个月。')
        with self.assertRaises(ValueError):
            validate_requirement(requirement, '实习 3 个月者优先。')

    def test_cohort_list_requires_all_explicit_options(self):
        requirement = HardRequirement(job_id=1, kind='graduation_year', values=['2027'], jd_evidence_id=1)
        for text in ('面向 2027 届、2028 届。', '接受 27、28 届。', 'Class of 2027 or 2028.'):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    validate_requirement(requirement, text)
                validate_requirement(requirement.model_copy(update={'values': ['2028', '2027']}), text)
        with self.assertRaises(ValueError):
            validate_requirement(requirement, '面向 2027 届', jd_text='面向 2027 届。也接受 2028 届。')
        self.assertEqual(graduation_years('2027–2029 届可咨询。'), set())

    def test_cohort_with_exclusion_needs_a_clear_positive_clause(self):
        requirement = HardRequirement(job_id=1, kind='graduation_year', values=['2027', '2026'], jd_evidence_id=1)
        with self.assertRaises(ValueError):
            validate_requirement(requirement, '面向 2027 届，但不接受 2026 届。')
        self.assertEqual(graduation_years('不接受 2026 届。仅面向 2027 届。'), {'2027'})

    def test_incomplete_cohort_is_corrected_before_eligibility(self):
        job = Job('模拟岗位', jd_text)
        fragment = next(i for i, text in enumerate(evidence_fragments(jd_text), 1) if '面向' in text and '2027' in text)
        base = json.loads(demo_analysis_json())
        base['requirements'] = [{'job_id': 1, 'kind': 'graduation_year', 'values': ['2027'], 'jd_evidence_id': fragment}]
        incomplete = json.dumps(base)
        base['requirements'][0]['values'].append('2028')
        provider = Mock(side_effect=[incomplete, json.dumps(base)])
        draft, count = analyze([job], my_resume, provider)
        result = build_report(draft, [job], '岗位', 'test', count, [], profile=CandidateProfile(graduation_year=2028),
                              single_job=True)
        self.assertEqual(count, 2)
        conditions = {item['label']: item for item in result['eligibility'][0]['conditions']}
        self.assertEqual((conditions['毕业届次']['status'], conditions['毕业届次']['reason']), ('符合', 'checked'))
        self.assertEqual((conditions['工作地点']['status'], conditions['工作地点']['reason']), ('待确认', 'jd_unavailable'))
