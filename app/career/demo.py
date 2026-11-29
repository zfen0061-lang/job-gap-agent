from pathlib import Path
from threading import Lock

from flask import current_app, request

from jd_sources import Job


_seed_lock = Lock()
EXAMPLE = """林样例
求职意向：AI Agent 应用研发、Python 后端
教育经历
虚构示例大学 软件工程 本科 2023–2027
实习经历
参与 Python API 开发，使用 pytest 核对接口响应。
项目经历
资料检索助手 | 个人项目
使用 LangGraph 构建 Agent 工作流，使用 Python 实现资料检索。
使用 pytest 验证 12 条配置。
日志核对工具 | 个人项目
使用 SQL 查询日志，并使用 Pandas 核对数据。
专业技能
熟悉 Python、LangGraph、SQL。
"""
JOBS = (
    ('虚构示例 · Agent 应用开发', '示例软件（虚构）',
     '岗位职责：使用 Python 开发资料检索功能，使用 LangGraph 构建 Agent 工作流。\n'
     '任职要求：本科及以上学历，具有 Python、LangGraph 实践经验。\n加分项：有 RAG 项目经验。'),
    ('虚构示例 · Python 后端实习', '示例数据（虚构）',
     '岗位职责：使用 Python 开发 API，使用 pytest 建立接口测试。\n'
     '任职要求：本科及以上学历，有 Python、SQL 或后端项目实践。'),
)


def is_demo():
    return request.headers.get('X-Career-Demo') == '1'


def demo_path(name):
    profile = Path(current_app.config['MASTER_RESUME_DB']).resolve()
    directory = profile.parent / ('.v1-demo-' + profile.stem)
    path = directory / name
    if directory.is_symlink() or path.is_symlink() or getattr(directory, 'is_junction', lambda: False)():
        raise RuntimeError('演示目录须与真实资料分开。')
    if path.exists() and path.stat().st_nlink != 1:
        raise RuntimeError('演示数据库不能使用链接文件。')
    return path


def start_demo():
    from app.resume_profile.extractor import parse_resume
    from app.resume_profile.models import FactUpdate
    from app.resume_profile.repository import ProfileRepository

    archive = ProfileRepository(demo_path('profile.sqlite3'))
    with _seed_lock:
        if not archive.confirmed_facts() and not archive.snapshot()['facts']:
            archive.import_resume(parse_resume('虚构求职者演示档案.txt', EXAMPLE.encode()))
        for fact in archive.snapshot()['facts']:
            if fact['status'] == 'source_backed' and fact['source_filename'] == '虚构求职者演示档案.txt':
                archive.update_fact(fact['fact_id'], FactUpdate(revision=fact['revision']))
    return archive.snapshot()['stats']


def demo_results(facts, profile, preferences):
    from .matching import analyze_job

    cards = []
    for title, company, text in JOBS:
        card = analyze_job(Job(title, text, retrieval='snapshot'), facts, profile=profile, preferences=preferences)
        card.update(company=company, verification='demo', source_type='demo',
                    verification_note='虚构 JD，仅用于离线体验。')
        cards.append(card)
    return {'results': cards, 'pending': [], 'expired': [], 'excluded': [], 'directions': [],
            'notices': ['以下均为虚构示例，不对应真实招聘岗位。']}
