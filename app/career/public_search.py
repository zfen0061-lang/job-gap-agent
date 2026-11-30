"""Optional search-index discovery. Search snippets are never JD evidence."""

import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from public_recruiting import NoRedirect


class BraveJobSearch:
    search_only = True
    provider = 'brave'
    endpoint = 'https://api.search.brave.com/res/v1/web/search'
    max_response = 512 * 1024

    def __init__(self, api_key, official_reader=None):
        self._api_key = api_key
        self._official_reader = official_reader

    def post(self, endpoint, payload):
        if endpoint != 'search':
            if self._official_reader:
                return self._official_reader.post(endpoint, payload)
            raise RuntimeError('公开搜索只提供候选链接，请通过招聘官网读取 JD。')
        phrase = payload['query'].strip()
        query = urlencode({'q': phrase[:350], 'count': min(10, payload.get('count', 10)), 'safesearch': 'moderate'})
        request = Request(f'{self.endpoint}?{query}', headers={
            'Accept': 'application/json', 'X-Subscription-Token': self._api_key,
        })
        try:
            with build_opener(NoRedirect()).open(request, timeout=8) as response:
                raw = response.read(self.max_response + 1)
            if len(raw) > self.max_response:
                raise RuntimeError('Brave Search 响应超过大小限制。')
            document = json.loads(raw)
        except HTTPError as error:
            raise RuntimeError(f'Brave Search HTTP {error.code}。') from None
        except (OSError, ValueError):
            raise RuntimeError('Brave Search 未取得有效响应。') from None
        if not isinstance(document, dict):
            raise RuntimeError('Brave Search 响应格式不符。')
        # Brave omits the web bucket when the query has no web results.
        web = document.get('web', {})
        rows = web.get('results', []) if isinstance(web, dict) else None
        if not isinstance(rows, list):
            raise RuntimeError('Brave Search 响应格式不符。')
        return {'results': [{'url': row['url'], 'title': row['title']} for row in rows[:10]
                            if isinstance(row, dict) and isinstance(row.get('url'), str)
                            and isinstance(row.get('title'), str)]}

    def fetch_job(self, link):
        if self._official_reader:
            return self._official_reader.fetch_job(link)
        raise RuntimeError('未配置网页读取服务。请粘贴官方 JD 原文。')
