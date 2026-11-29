import json
import unittest
from urllib.parse import urlsplit

from app.resume_intelligence.growth import KNOWLEDGE_PATH, analyze_growth, retrieve_resources


def fact(identifier, text, *, category='project', status='user_confirmed'):
    return {
        'fact_id': identifier, 'text': text, 'category': category, 'status': status, 'revision': 2,
        'source_id': 7, 'source_line': identifier, 'source_filename': 'archive.md', 'source_quote': text,
    }


def job(jd, title='AI Agent 开发'):
    return {
        'job_id': 'target-1', 'jd_version_id': 'version-1', 'title': title, 'jd': jd,
        'url': 'https://example.org/jobs/target',
    }


class GrowthAnalysisTests(unittest.TestCase):
    def test_skill_report_distinguishes_proof_related_human_gap_and_unknown(self):
        target = job('熟悉 Python，有 LangGraph 项目经验。熟悉检索增强生成和向量检索。熟悉工程评测。')
        facts = [
            fact(1, '使用 Python 开发简历审核脚本。'),
            fact(2, '熟悉 LangGraph。', category='skill'),
            fact(3, '使用 FAISS 构建向量检索库。', status='repository_backed'),
            fact(4, '实现离线评测模块。', status='pending'),
        ]
        report = analyze_growth(target, facts, {'confirmed_gaps': ['RAG']})
        skills = {item['key']: item for item in report['skills']}
        self.assertEqual(skills['python']['status'], 'demonstrated')
        self.assertEqual(skills['python']['facts'][0]['fact_id'], 1)
        self.assertEqual(skills['python']['facts'][0]['source_filename'], 'archive.md')
        self.assertEqual(skills['langgraph']['status'], 'related')
        self.assertEqual(skills['langgraph']['facts'][0]['status'], 'declared')
        self.assertEqual(skills['rag']['status'], 'confirmed_gap')
        self.assertEqual(skills['vector-search']['status'], 'unknown')
        self.assertEqual(skills['engineering-evals']['status'], 'unknown')
        self.assertEqual(skills['vector-search']['facts'], [])
        self.assertEqual({item['key'] for item in report['project_gaps']}, {'langgraph'})
        self.assertTrue(all(item['jd_evidence'] in target['jd'] for item in report['skills']))

    def test_matching_project_closes_evidence_gap_but_work_evidence_remains_distinct(self):
        target = job('具备 RAG 项目经验。')
        work = [fact(1, '使用 RAG 实现可引用答案的问答服务。', category='work')]
        direct = analyze_growth(target, work)
        self.assertEqual(direct['skills'][0]['status'], 'demonstrated')
        self.assertEqual(direct['project_gaps'][0]['key'], 'rag')
        self.assertEqual(direct['projects'][0]['id'], 'traceable-rag')
        latest = analyze_growth(target, [fact(2, '使用 RAG 实现可引用答案的问答服务。')],
                                {'confirmed_gaps': ['rag']})
        self.assertEqual(latest['skills'][0]['status'], 'demonstrated')
        self.assertEqual(latest['project_gaps'], [])
        self.assertEqual(latest['projects'], [])

    def test_project_plans_and_paths_change_with_target(self):
        agent = analyze_growth(job('负责 RAG 落地与向量检索，熟悉工程评测。'), [])
        backend = analyze_growth(job('熟悉 FastAPI、PostgreSQL 和 Redis。', title='后端开发'), [])
        self.assertEqual(agent['projects'][0]['id'], 'traceable-rag')
        self.assertEqual(backend['projects'][0]['id'], 'backend-inventory')
        for result in (agent, backend):
            project = result['projects'][0]
            self.assertTrue(project['stack'] and project['features'] and project['steps'] and project['proof'])
            self.assertTrue(project['resources'])
            self.assertTrue(result['path'][0]['action'])
        self.assertEqual(agent['job']['jd_version_id'], 'version-1')

    def test_java_and_platform_roles_keep_the_requested_technology_in_learning(self):
        java = analyze_growth(job('使用 Java、Spring Boot 和 MySQL 开发后端接口。', title='Java 后端'), [])
        platform = analyze_growth(job('具备 Docker 和 Kubernetes 工作经验。', title='平台研发'), [])
        self.assertEqual(java['projects'][0]['id'], 'spring-ticketing')
        self.assertEqual(platform['projects'][0]['id'], 'deployment-check')
        self.assertIn('Spring Boot', java['projects'][0]['stack'])
        mysql = next(item for item in java['path'] if item['skill_key'] == 'mysql')
        self.assertEqual(mysql['resources'][0]['id'], 'mysql-tutorial')

    def test_negated_requirement_and_preference_are_distinguished(self):
        target = job('要求 Python，无需 Java。\n加分项\nLangGraph\n任职要求\nRAG 实战经验。')
        skills = {item['key']: item for item in analyze_growth(target, [])['skills']}
        self.assertNotIn('java', skills)
        self.assertEqual(skills['python']['priority'], 'required')
        self.assertEqual(skills['langgraph']['priority'], 'preferred')
        self.assertEqual(skills['rag']['priority'], 'required')

    def test_progress_tracks_explicit_actions_and_does_not_add_archive_facts(self):
        target = job('要求 RAG 项目经验。')
        facts = [fact(1, '了解 RAG。', category='skill')]
        outcome = analyze_growth(target, facts, {
            'projects': {'traceable-rag': {'status': 'done', 'completed_steps': [2, 0, 2, 999, True]}},
            'learning': {'langchain-retrieval': 'doing'},
        })
        self.assertEqual(outcome['projects'][0]['progress'], {'status': 'done', 'completed_steps': [0, 2]})
        self.assertEqual(outcome['resources'][0]['progress'], 'doing')
        self.assertEqual(outcome['skills'][0]['status'], 'related')
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]['text'], '了解 RAG。')

    def test_no_skill_from_title_and_irrelevant_resources_never_returned(self):
        outcome = analyze_growth(job('办公地点：北京；团队氛围良好。'), [])
        self.assertEqual(outcome['skills'], [])
        self.assertEqual(outcome['projects'], [])
        self.assertEqual(outcome['resources'], [])
        self.assertTrue(outcome['notices'])


class ResourcesRetrievalTests(unittest.TestCase):
    def test_manual_judgments_retrieve_targeted_official_material(self):
        cases = [
            (['检索增强生成'], 'langchain-retrieval'),
            (['向量检索', 'PostgreSQL'], 'pgvector'),
            (['LangGraph', 'Agent 工作流'], 'langgraph-workflows'),
            (['工程评测'], 'langsmith-evaluation'),
            (['FastAPI', '接口开发'], 'fastapi-tutorial'),
            (['pandas', '数据清洗'], 'pandas-tutorials'),
            (['用户研究'], 'govuk-user-research'),
            (['Playwright', '自动化测试'], 'playwright-tests'),
        ]
        for query, expected in cases:
            with self.subTest(query=query):
                result = retrieve_resources(query, limit=3)
                self.assertEqual(result[0]['id'], expected)
                self.assertTrue(result[0]['matched_skills'])
        self.assertEqual(retrieve_resources(['未登记的技能']), [])

    def test_knowledge_has_unique_ids_and_https_primary_links(self):
        catalog = json.loads(KNOWLEDGE_PATH.read_text(encoding='utf-8'))
        items = catalog['resources']
        self.assertEqual(len({item['id'] for item in items}), len(items))
        self.assertGreaterEqual(len(items), 15)
        accepted = {
            'docs.langchain.com', 'github.com', 'docs.python.org', 'fastapi.tiangolo.com', 'www.postgresql.org',
            'pandas.pydata.org', 'docs.pytest.org', 'playwright.dev', 'support.google.com',
            'www.gov.uk', 'docs.docker.com', 'redis.io', 'flask.palletsprojects.com', 'git-scm.com',
            'dev.mysql.com', 'dev.java', 'spring.io', 'go.dev', 'kubernetes.io', 'www.typescriptlang.org',
            'developer.mozilla.org', 'www.selenium.dev',
        }
        for resource in items:
            url = urlsplit(resource['url'])
            self.assertEqual(url.scheme, 'https')
            self.assertIn(url.hostname, accepted)
            self.assertTrue(resource['skills'])
