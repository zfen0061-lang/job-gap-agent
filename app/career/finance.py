"""Opt-in A-share company research. Send only the issuer code and annual report options."""
import json
import math
from http.client import HTTPSConnection, HTTPException

from agent import read_api_key
from company_registry import REGISTRY_FILE

CODES = json.loads(REGISTRY_FILE.with_name('issuer_codes.json').read_text(encoding='utf8'))
LEADS = json.loads(REGISTRY_FILE.with_name('issuer_leads.json').read_text(encoding='utf8'))
CODES.update({'issuer-' + code[:6]:code for code in LEADS})
FIELDS = ('operating_income', 'research_and_development_expenses', 'net_profit')


def reports(code):
    key = read_api_key('HITHINK_FINANCE_API_KEY')
    if not key:
        return {'setup': True, 'reports': []}
    client = HTTPSConnection('fuyao.aicubes.cn', timeout=8)
    try:
        client.request('GET', '/api/a-share/financials/income-statements?thscode=' + code + '&period=annual&limit=2',
                       headers={'X-api-key': key})
        response = client.getresponse()
        if response.status != 200:
            raise ValueError
        value = json.loads(response.read(262144))
        if value['code'] != 0:
            raise ValueError
        items = []
        for row in value['data']['item']:
            if (row['thscode'] != code or row['period'] != 'annual' or row['currency'] != 'CNY'
                    or type(row['fiscal_year']) is not int):
                raise ValueError
            item = {'year': row['fiscal_year']}
            for field in FIELDS:
                amount = row.get(field)
                if amount is not None and (type(amount) not in (int, float) or not math.isfinite(amount)):
                    raise ValueError
                item[field] = amount
            items.append(item)
        return {'reports': sorted(items, key=lambda r: -r['year'])[:2]}
    except (OSError, HTTPException, ValueError, KeyError, TypeError, OverflowError):
        raise ValueError('未能读取年报，请检查同花顺授权、查询额度或网络后重试。') from None
    finally:
        client.close()
