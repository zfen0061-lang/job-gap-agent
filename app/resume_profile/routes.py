from ipaddress import ip_address
from pathlib import Path

from flask import Blueprint, Response, current_app, request, send_from_directory
from werkzeug.exceptions import RequestEntityTooLarge
from app.career.demo import demo_path, is_demo

from .extractor import MAX_FILE_BYTES, parse_resume
from .models import BulkFacts, DeleteProfile, FactUpdate
from .repository import ProfileConflict, ProfileNotFound, ProfileRepository
from .workspace import export_profile, project_cards


profile = Blueprint('resume_profile', __name__)


def repository() -> ProfileRepository:
    if is_demo():
        return ProfileRepository(demo_path('profile.sqlite3'))
    return ProfileRepository(Path(current_app.config['MASTER_RESUME_DB']))


@profile.before_request
def restrict_local_access():
    try:
        local = ip_address(request.remote_addr or '').is_loopback
    except ValueError:
        local = False
    origin = request.headers.get('Origin')
    fetch_site = request.headers.get('Sec-Fetch-Site')
    if (
        not local or (origin and origin != request.host_url.rstrip('/'))
        or fetch_site in ('cross-site', 'same-site')
        or (request.path.startswith('/api/') and request.headers.get('X-Profile-Request') != '1')
    ):
        return {'error': '个人职业档案仅允许本机同源页面访问。'}, 403


@profile.after_request
def no_profile_cache(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Content-Security-Policy'] = "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    return response


@profile.errorhandler(ProfileNotFound)
def missing_fact(error):
    return {'error': str(error)}, 404


@profile.errorhandler(ProfileConflict)
def conflicting_update(error):
    return {'error': str(error)}, 409


@profile.get('/profile')
def dashboard():
    return send_from_directory(current_app.static_folder, 'profile.html')


@profile.get('/api/profile')
def snapshot():
    data = repository().snapshot()
    if request.args.get('view') == 'workspace':
        data['projects'] = project_cards(data['facts'])
    return data


@profile.get('/api/profile/export')
def download_profile():
    file_format = request.args.get('format', 'json')
    data = repository().snapshot(with_history=True)
    content = export_profile(data, file_format)
    response = Response(content, mimetype='application/json' if file_format == 'json' else 'text/plain')
    response.headers['Content-Disposition'] = f'attachment; filename="career-profile.{file_format}"'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@profile.post('/api/profile/import')
def import_resume():
    upload = request.files.get('resume')
    if upload is None or not upload.filename:
        raise ValueError('请选择一份 PDF 或 UTF-8 TXT 简历。')
    content = upload.stream.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise RequestEntityTooLarge()
    parsed = parse_resume(upload.filename, content)
    result = repository().import_resume(parsed)
    return result, 200 if result['duplicate'] else 201


@profile.patch('/api/profile/facts/<int:fact_id>')
def change_fact(fact_id):
    payload = FactUpdate.model_validate(request.get_json())
    return {'fact': repository().update_fact(fact_id, payload)}


@profile.get('/api/profile/facts/<int:fact_id>/history')
def fact_history(fact_id):
    return {'revisions': repository().fact_history(fact_id)}


@profile.post('/api/profile/facts/batch')
def update_selected_facts():
    payload = BulkFacts.model_validate(request.get_json())
    return {'changed': repository().bulk_facts(payload)}


@profile.delete('/api/profile/facts/<int:fact_id>')
def delete_fact(fact_id):
    repository().delete_fact(fact_id)
    return '', 204


@profile.delete('/api/profile/sources/<int:source_id>')
def delete_source(source_id):
    repository().delete_source(source_id)
    return '', 204


@profile.delete('/api/profile')
def delete_profile():
    DeleteProfile.model_validate(request.get_json())
    repository().clear()
    return '', 204
