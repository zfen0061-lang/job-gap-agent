import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from secrets import token_bytes

from flask import Flask, jsonify, request, send_file, send_from_directory
from itsdangerous import BadData, URLSafeTimedSerializer
from pydantic import Field, ValidationError
from werkzeug.exceptions import RequestEntityTooLarge

from agent import analyze, build_report, jd_text, model_request, offline_request, read_api_key, read_resume_pdf
from app.career.model_settings import active_model
from app.resume_profile.routes import profile as resume_profile
from jd_sources import JD_TEXT_FALLBACK, DeepSeekJobSource, Job
from job_discovery import fetch_public_job, public_link
from job_recommendations import recommend_jobs
from report_features import CandidateProfile, StrictModel
from resume_diff import check_manual_edit, normalized_resume, resume_digest, review_evidence, review_targeted
from resume_pdf import render_resume_pdf
from resume_review import review_resume


WEB_DIR = Path(__file__).with_name('web')
TEXT_LIMIT = 16_000
MAX_UPLOAD_SIZE = 10 * 1024 * 1024
SOURCE_RECEIPT_TTL = 8 * 60 * 60


class JobLink(StrictModel):
    url: str = Field(min_length=1, max_length=2048)


class CheckInput(StrictModel):
    title: str = Field(default='目标岗位', max_length=160, min_length=1)
    jd: str = Field(min_length=1, max_length=TEXT_LIMIT)
    resume: str = Field(min_length=1, max_length=TEXT_LIMIT)
    source_url: str | None = Field(default=None, max_length=2048)
    source_receipt: str | None = Field(default=None, max_length=4096)
    profile: CandidateProfile = Field(default_factory=CandidateProfile)


class ExportInput(StrictModel):
    resume: str = Field(min_length=1, max_length=TEXT_LIMIT)


class RecommendInput(ExportInput):
    profile: CandidateProfile = Field(default_factory=CandidateProfile)


class ReviewInput(ExportInput):
    target: str = Field(default='技术研发实习', max_length=160)
    jd: str = Field(default='', max_length=4000)


class ManualRewrite(StrictModel):
    sentence_id: str = Field(min_length=1, max_length=8)
    text: str = Field(min_length=1, max_length=460)


class TargetedReviewInput(ExportInput):
    context: str = Field(min_length=1, max_length=16000)
    edit: ManualRewrite | None = None


def required_key() -> str:
    key, _ = active_model(read_api_key)
    if not key:
        raise ValueError('此体检功能需要 DeepSeek API Key。可点「试用离线样例」，或进入职业工作台使用无需密钥的岗位核对和简历定制。')
    return key


def web_model():
    return active_model(read_api_key)[1]


def source_digest(title: str, text: str) -> str:
    normalized = text.replace('\r\n', '\n').replace('\r', '\n').strip()
    return sha256(json.dumps([title.strip(), normalized], ensure_ascii=False).encode()).hexdigest()


def receipt_source(payload: CheckInput, source: str | None, signer: URLSafeTimedSerializer) -> str:
    if not source or not payload.source_receipt:
        return 'user_provided'
    try:
        url, digest, retrieval = signer.loads(payload.source_receipt, max_age=SOURCE_RECEIPT_TTL)
    except BadData:
        return 'user_provided'
    if url != source:
        return 'user_provided'
    return retrieval if source_digest(payload.title, payload.jd) == digest else 'user_edited'


def create_app(config: dict | None = None) -> Flask:
    from app.career_routes import career
    from app.career.v1 import v1
    from app.career.model_settings import settings
    from app.resume_intelligence.routes import resumes

    app = Flask(__name__, static_folder=WEB_DIR, static_url_path='/assets')
    app.config.update(MAX_CONTENT_LENGTH=MAX_UPLOAD_SIZE + 1024 * 1024, TRUSTED_HOSTS=['127.0.0.1', 'localhost'])
    app.config['MASTER_RESUME_DB'] = Path(__file__).with_name('private') / 'master-resume.sqlite3'
    if config:
        app.config.update(config)
    app.register_blueprint(resume_profile)
    app.register_blueprint(career)
    app.register_blueprint(resumes)
    app.register_blueprint(v1)
    app.register_blueprint(settings)
    source_signer = URLSafeTimedSerializer(token_bytes(32), salt='job-source-receipt')
    review_signer = URLSafeTimedSerializer(token_bytes(32), salt='resume-review-context')

    def bind_review_context(report: dict, resume: str, *, offline: bool = False) -> None:
        report['review_context'] = review_signer.dumps({
            'resume': resume_digest(resume), 'target': report['target'],
            'evidence': review_evidence(report), 'offline': offline,
        })

    @app.after_request
    def prevent_resume_caching(response):
        if request.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.errorhandler(RequestEntityTooLarge)
    def upload_too_large(_):
        return {'error': '文件过大，请上传不超过 10 MB 的简历。'}, 413

    @app.errorhandler(ValidationError)
    def invalid_fields(error):
        fields = ['.'.join(map(str, entry['loc'])) for entry in error.errors(include_input=False)]
        return {'error': '请检查表单中的字段（' + '、'.join(fields) + '）。'}, 400

    @app.errorhandler(ValueError)
    def invalid_input(error):
        return {'error': str(error)}, 400

    @app.errorhandler(RuntimeError)
    def service_error(error):
        return {'error': str(error)}, 502

    @app.get('/')
    def index():
        return send_from_directory(WEB_DIR, 'index.html')

    @app.post('/api/extract')
    def extract():
        file = request.files.get('resume')
        if file is None or not file.filename:
            raise ValueError('请选择 PDF 或 UTF-8 TXT 简历。')
        size = file.stream.seek(0, 2)
        file.stream.seek(0)
        if size > MAX_UPLOAD_SIZE:
            raise RequestEntityTooLarge()
        suffix = Path(file.filename).suffix.casefold()
        if suffix == '.pdf':
            text = read_resume_pdf(file.stream)
        elif suffix == '.txt':
            try:
                text = file.stream.read().decode('utf-8-sig').strip()
            except UnicodeDecodeError:
                raise ValueError('TXT 编码无法读取，请保存为 UTF-8 后重新上传。') from None
        else:
            raise ValueError('请选择 PDF 或 UTF-8 TXT 简历。')
        if not 1 <= len(text) <= TEXT_LIMIT:
            raise ValueError('简历内容需为 1–16000 个字符。')
        return {'text': text}

    @app.post('/api/job')
    def fetch():
        payload = JobLink.model_validate(request.get_json())
        key, _ = active_model(read_api_key)
        source = DeepSeekJobSource(key) if key else None
        try:
            job = fetch_public_job(source, payload.url)
        except (ValueError, RuntimeError) as error:
            message = str(error)
            if JD_TEXT_FALLBACK in message:
                message = message.replace(JD_TEXT_FALLBACK, '你可以直接粘贴岗位正文，接着做体检。')
            return {'error': message, 'url': public_link(payload.url)}, 400 if isinstance(error, ValueError) else 502
        response = jsonify(title=job.title, text=job.text, url=job.url)
        verified_url = public_link(job.url) if job.url else None
        if verified_url:
            response.headers['X-Job-Source-Receipt'] = source_signer.dumps([
                verified_url, source_digest(job.title, job.text), job.retrieval or 'verified-fetch',
            ])
        return response

    @app.post('/api/check')
    def check():
        payload = CheckInput.model_validate(request.get_json())
        source = public_link(payload.source_url) if payload.source_url else None
        job = Job(payload.title, payload.jd, source, receipt_source(payload, source, source_signer))
        provider = model_request(required_key(), web_model())
        draft, attempts = analyze([job], payload.resume, provider)
        mode = '用户核对后的单岗 JD'
        report = build_report(draft, [job], job.title, mode, attempts, [], resume=payload.resume,
                              profile=payload.profile, single_job=True)
        bind_review_context(report, payload.resume)
        return {'report': report}

    @app.post('/api/recommend')
    def recommend():
        payload = RecommendInput.model_validate(request.get_json())
        key = required_key()
        provider = model_request(key, web_model())
        result = recommend_jobs(DeepSeekJobSource(key), provider, payload.resume, payload.profile)
        for item in result['results']:
            bind_review_context(item['report'], payload.resume)
        return result

    @app.post('/api/review')
    def review():
        payload = ReviewInput.model_validate(request.get_json())
        provider = model_request(required_key(), web_model())
        return review_resume(payload.resume, payload.target, payload.jd, provider)

    @app.post('/api/review/targeted')
    def targeted_review():
        payload = TargetedReviewInput.model_validate(request.get_json())
        resume = normalized_resume(payload.resume)
        try:
            context = review_signer.loads(payload.context, max_age=SOURCE_RECEIPT_TTL)
        except BadData:
            raise ValueError('改写依据无法核验或已过期，请重新生成岗位报告。') from None
        if context['resume'] != resume_digest(resume):
            raise ValueError('简历与生成体检报告时不同，请重新分析。')
        if payload.edit:
            item = check_manual_edit(resume, context['evidence'], payload.edit.sentence_id, payload.edit.text)
            return {'item': item}
        provider = None

        def run_model(messages):
            nonlocal provider
            if provider is None:
                provider = model_request(required_key(), web_model())
            return provider(messages)

        return review_targeted(resume, context['target'], context['evidence'],
                               None if context['offline'] else run_model)

    @app.get('/api/demo')
    def demo():
        resume = '林晓\n求职方向  AI Agent 应用研发实习\n\n技能\n熟悉 Python，了解 API。\n\n项目\n使用 Python 采集配置记录并去重。'
        job = Job('AI Agent 应用研发实习生（示例）', jd_text)
        sample_request = offline_request()

        def request_demo(messages):
            raw = sample_request(messages)
            if len(messages) == 2:
                return raw
            sample = json.loads(raw)
            sample['skills'][0]['resume_evidence'] = '熟悉 Python，了解 API。'
            sample['resume_edits'] = [{'job_id': 1, 'skill': 'Python', 'action': 'emphasize'}]
            return json.dumps(sample, ensure_ascii=False)

        draft, attempts = analyze([job], resume, request_demo)
        profile = CandidateProfile(degree='bachelor', graduation_year=2028, cities=['深圳'], days_per_week=5, months=2)
        report = build_report(draft, [job], job.title, '离线样例', attempts, [], resume=resume,
                              profile=profile, single_job=True)
        bind_review_context(report, resume, offline=True)
        return {'resume': resume, 'jd': jd_text, 'profile': profile.model_dump(), 'report': report}

    @app.post('/api/export')
    def export():
        payload = ExportInput.model_validate(request.get_json())
        pdf = BytesIO(render_resume_pdf(payload.resume))
        return send_file(pdf, mimetype='application/pdf', as_attachment=True, download_name='定制简历.pdf')

    return app


if __name__ == '__main__':
    create_app().run(host='127.0.0.1', port=8767, load_dotenv=False)
