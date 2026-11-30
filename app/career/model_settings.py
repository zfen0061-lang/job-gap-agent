"""Local DeepSeek configuration and explicitly requested model calls."""

import json
import os
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from flask import Blueprint, current_app, request, send_from_directory
from pydantic import Field

from agent import read_api_key
from app.resume_profile.routes import no_profile_cache, restrict_local_access
from report_features import StrictModel
from public_recruiting import NoRedirect


BASE_URL = 'https://api.deepseek.com'
Model = Literal['deepseek-flash', 'deepseek-v4-pro']
DEFAULT_MODEL = 'deepseek-flash'
MODELS = (DEFAULT_MODEL, 'deepseek-v4-pro')
settings = Blueprint('model_settings', __name__)
settings.before_request(restrict_local_access)
settings.after_request(no_profile_cache)


class ModelOptions(StrictModel):
    model: Model = DEFAULT_MODEL
    api_key: str = Field(default='', max_length=180, pattern=r'^[A-Za-z0-9_-]*$')


class ModelFailure(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _file():
    return Path(current_app.config['MASTER_RESUME_DB']).with_name('deepseek-settings.json')


def _stored():
    try:
        value = json.loads(_file().read_text(encoding='utf8'))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        raise ValueError('无法读取本机模型配置，请重新保存。') from None
    if not isinstance(value, dict):
        raise ValueError('无法读取本机模型配置，请重新保存。')
    return value


def _write(value):
    path = _file()
    path.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
    try:
        with NamedTemporaryFile(mode='w', encoding='utf8', dir=path.parent, prefix='.deepseek-', delete=False) as handle:
            temp = Path(handle.name)
            json.dump(value, handle)
        try:
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    except OSError:
        raise RuntimeError('无法保存本机模型配置，请核对项目数据目录权限。') from None


def active_model(fallback=read_api_key):
    try:
        data = _stored()
    except ValueError:
        return '', DEFAULT_MODEL
    if data.get('disabled'):
        return '', DEFAULT_MODEL
    if isinstance(data.get('api_key'), str) and data['api_key']:
        return data['api_key'], data['model'] if data.get('model') in MODELS else DEFAULT_MODEL
    model = os.getenv('DEEPSEEK_MODEL', DEFAULT_MODEL)
    return fallback(), model if model in MODELS else DEFAULT_MODEL


def status_for(key, model):
    tested = current_app.extensions.get('deepseek_verified')
    digest = sha256(key.encode()).digest() if key else None
    return {'configured': bool(key), 'connected': bool(key) and tested == (digest, model),
            'model': model, 'base_url': BASE_URL, 'models': list(MODELS)}


def model_completion(key, model, messages, *, max_tokens, json_output=False):
    payload = {'model': model, 'messages': messages, 'max_tokens': max_tokens,
               'thinking': {'type': 'disabled'}, 'stream': False}
    if json_output:
        payload['response_format'] = {'type': 'json_object'}
    outgoing = Request(BASE_URL + '/chat/completions', data=json.dumps(payload, ensure_ascii=False).encode(),
                       headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    try:
        with build_opener(NoRedirect()).open(outgoing, timeout=16) as response:
            raw = response.read(96 * 1024 + 1)
        if len(raw) > 96 * 1024:
            raise ValueError()
        result = json.loads(raw)
        text = result['choices'][0]['message']['content']
        if not isinstance(text, str) or not text.strip() or key in text:
            raise ValueError()
        return text.strip()
    except HTTPError as error:
        code, message = {
            401: ('authentication', '认证失败，请核对自己的 DeepSeek API Key。'),
            402: ('balance', 'DeepSeek 账户余额不足，请检查账户余额。'),
            403: ('authentication', 'DeepSeek 拒绝访问，请检查密钥权限。'),
            400: ('model', '模型请求未被接受，请核对所选模型。'),
            404: ('model', '所选模型暂不可用。'),
            422: ('model', '所选模型或请求格式暂不可用。'),
            429: ('rate_limited', 'DeepSeek 限流，请稍后再试。'),
        }.get(error.code, ('service', 'DeepSeek 暂时未能完成请求。'))
        error.close()
        raise ModelFailure(code, message) from None
    except (OSError, URLError):
        raise ModelFailure('network', '无法连接 DeepSeek，请检查网络后重试。') from None
    except (ValueError, TypeError, IndexError, KeyError):
        raise ModelFailure('response', 'DeepSeek 返回的内容暂不可用。') from None


@settings.errorhandler(ModelFailure)
def model_failure(error):
    return {'error': str(error), 'code': error.code}, 502


@settings.get('/settings')
def settings_page():
    return send_from_directory(current_app.static_folder, 'settings.html')


@settings.get('/api/settings/model')
def model_status():
    return status_for(*active_model())


@settings.put('/api/settings/model')
def save_model():
    options = ModelOptions.model_validate(request.get_json())
    key = options.api_key or active_model()[0]
    if not key:
        raise ValueError('请输入你自己的 DeepSeek API Key。')
    _write({'model': options.model, 'api_key': key})
    return status_for(key, options.model)


@settings.delete('/api/settings/model')
def remove_model():
    _write({'disabled': True})
    current_app.extensions.pop('deepseek_verified', None)
    return status_for('', DEFAULT_MODEL)


@settings.post('/api/settings/model/test')
def test_model():
    options = ModelOptions.model_validate(request.get_json())
    key = options.api_key or active_model()[0]
    if not key:
        raise ValueError('先输入 DeepSeek API Key。')
    digest = sha256(key.encode()).digest(), options.model
    try:
        model_completion(key, options.model, [{'role': 'user', 'content': 'Reply with OK.'}], max_tokens=8)
    except ModelFailure:
        if current_app.extensions.get('deepseek_verified') == digest:
            current_app.extensions.pop('deepseek_verified', None)
        raise
    current_app.extensions['deepseek_verified'] = digest
    return status_for(key, options.model)
