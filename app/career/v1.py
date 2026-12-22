import json
import re
from datetime import date, datetime, timezone
from typing import Literal

from flask import Blueprint, request, current_app, send_from_directory
from pydantic import Field, model_validator

from app.career_routes import SearchOptions, local_jobs, repository
from .assistant import Scan, plan, review
from .finance import CODES, reports
from app.resume_profile.models import reject_secret
from app.resume_profile.routes import restrict_local_access, no_profile_cache
from job_discovery import public_link
from report_features import StrictModel
from .demo import start_demo


v1 = Blueprint('career_v1', __name__)
v1.before_request(restrict_local_access)
v1.after_request(no_profile_cache)

Stage = Literal['saved', 'applied', 'test', 'interview', 'offer', 'rejected', 'withdrawn']
PRIVATE = re.compile(r'\b(?:Bearer\s+\S+|eyJ[\w-]+\.[\w-]+\.[\w-]+)|[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?<!\d)1[3-9]\d{9}(?!\d)', re.I)


class Application(StrictModel):
    job_id: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    jd_version_id: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    company: str = Field(default='', max_length=120)
    title: str = Field(default='', max_length=160)
    url: str = Field(default='', max_length=2048)
    stage: Stage = 'saved'
    applied_on: str | None = Field(default=None, max_length=10)
    interview_at: str | None = Field(default=None, max_length=25)
    notes: str = Field(default='', max_length=2000)
    revision: int | None = Field(default=None, ge=1)

    @model_validator(mode='after')
    def validate_record(self):
        if bool(self.job_id) != bool(self.jd_version_id):
            raise ValueError('请同时提供岗位与版本。')
        if not self.job_id and not self.title.strip():
            raise ValueError('请填写岗位名称。')
        if self.applied_on and date.fromisoformat(self.applied_on).isoformat() != self.applied_on:
            raise ValueError('投递日期格式无效。')
        if self.interview_at and not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d', self.interview_at):
            raise ValueError('请输入本机时间的面试日期和时间。')
        if self.interview_at:
            datetime.fromisoformat(self.interview_at)
        if self.url and not public_link(self.url):
            raise ValueError('请输入公开 HTTPS 岗位链接。')
        for value in (self.url, self.company, self.title, self.notes):
            reject_secret(value)
        return self


class Feedback(StrictModel):
    kind: Literal['bug', 'feature', 'experience']
    message: str = Field(min_length=1, max_length=2000)
    diagnostic: str = Field(default='', max_length=1500)

    @model_validator(mode='after')
    def check_privacy(self):
        if not self.message.strip():
            raise ValueError('请输入反馈内容。')
        for value in (self.message, self.diagnostic):
            reject_secret(value)
            if PRIVATE.search(value):
                raise ValueError('请先移除令牌、邮箱、手机号或其他个人信息。')
        return self


def now():
    return datetime.now(timezone.utc).isoformat()


def read_table(db, name):
    if db is None or not db.execute('SELECT 1 FROM sqlite_master WHERE type=? AND name=?', ('table', name)).fetchone():
        return []
    if name == 'career_applications':
        return [{**dict(row), 'history': json.loads(row['history'])} for row in db.execute(
            'SELECT * FROM career_applications ORDER BY id DESC')]
    return [dict(row) for row in db.execute('SELECT * FROM career_feedback ORDER BY id DESC')]


@v1.get('/career/activity')
def activity():
    return send_from_directory(current_app.static_folder, 'career-activity.html')


@v1.get('/career/apply')
def assistant_page():
    return send_from_directory(current_app.static_folder, 'apply.html')


@v1.post('/api/career/companies/<company_id>/reports')
def company_reports(company_id):
    from .demo import is_demo
    if is_demo() or company_id not in CODES:
        return {'error': '没有可查询的企业代码。'}, 404
    return reports(CODES[company_id])


@v1.get('/api/career/apply/plan')
def assistant_plan():
    options = SearchOptions.model_validate(local_jobs().preferences() or {})
    return plan(repository().confirmed_facts(), options)


@v1.post('/api/career/apply/review')
def assistant_review():
    scan = Scan.model_validate(request.get_json())
    store = local_jobs()
    with store.connect() as db:
        records = read_table(db, 'career_applications')
    options = SearchOptions.model_validate(store.preferences() or {})
    return {'results': review(scan, repository().confirmed_facts(), options, store, records)}


@v1.post('/api/career/demo/start')
def activate_demo():
    return {'stats': start_demo(), 'fictional': True}


@v1.get('/api/career/applications')
def application_list():
    with local_jobs().connect() as db:
        return {'records': read_table(db, 'career_applications')}


def save_application(record_id=None):
    payload = Application.model_validate(request.get_json())
    store = local_jobs()
    job = store.job_version(payload.job_id, payload.jd_version_id) if payload.job_id else None
    if payload.job_id and job is None:
        return {'error': '找不到岗位版本。'}, 404
    values = (payload.company.strip() or (job or {}).get('company') or '',
              payload.title.strip() or (job or {}).get('title') or '',
              public_link(payload.url) if payload.url else (job or {}).get('url'),
              payload.stage, payload.applied_on or None, payload.interview_at or None, payload.notes.strip())
    with store.connect(write=True) as db:
        if record_id is None and payload.job_id:
            row = db.execute('SELECT id FROM career_applications WHERE job_id=?', (payload.job_id,)).fetchone()
            if row:
                return {'id': row['id'], 'existing': True}
        if record_id is None:
            entry = [{'stage': payload.stage, 'at': now()}]
            inserted = db.execute(
                '''INSERT INTO career_applications
                (job_id,version_id,company,title,url,stage,applied_on,interview_at,notes,history,revision)
                VALUES(?,?,?,?,?,?,?,?,?,?,1)''', (payload.job_id, payload.jd_version_id, *values, json.dumps(entry)))
            return {'id': inserted.lastrowid}, 201
        row = db.execute('SELECT * FROM career_applications WHERE id=?', (record_id,)).fetchone()
        if row is None:
            return {'error': '投递记录不存在。'}, 404
        if payload.revision != row['revision']:
            return {'error': '记录已更新，请刷新后重试。'}, 409
        history = json.loads(row['history'])
        if row['stage'] != payload.stage:
            history.append({'stage': payload.stage, 'at': now()})
        db.execute(
            '''UPDATE career_applications SET company=?,title=?,url=?,stage=?,applied_on=?,interview_at=?,
               notes=?,history=?,revision=revision+1 WHERE id=?''', (*values, json.dumps(history), record_id))
    return {'id': record_id}


v1.add_url_rule('/api/career/applications', view_func=save_application, methods=['POST'])
v1.add_url_rule('/api/career/applications/<int:record_id>', endpoint='edit_application',
                view_func=save_application, methods=['PATCH'])


@v1.route('/api/career/feedback', methods=['GET', 'POST'])
def feedback():
    store = local_jobs()
    if request.method == 'GET':
        with store.connect() as db:
            return {'records': read_table(db, 'career_feedback')}
    item = Feedback.model_validate(request.get_json())
    with store.connect(write=True) as db:
        inserted = db.execute('INSERT INTO career_feedback(kind,message,diagnostic,created_at) VALUES(?,?,?,?)',
                              (item.kind, item.message.strip(), item.diagnostic.strip(), now()))
        return {'id': inserted.lastrowid, 'status': 'saved_locally'}, 201


@v1.delete('/api/career/feedback/<int:record_id>')
def delete_feedback(record_id):
    with local_jobs().connect(write=True) as db:
        db.execute('DELETE FROM career_feedback WHERE id=?', (record_id,))
    return '', 204
