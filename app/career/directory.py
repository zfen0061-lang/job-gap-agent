"""Third-party leads and local leads are never sources for official job verification."""
import json
import re
from functools import lru_cache

from company_registry import REGISTRY_FILE, directory_companies
from .finance import CODES

REGIONS = dict(zip(
    'United States of America|United Kingdom|India|Canada|France|Germany|Singapore|Hong Kong|China|Remote|Unspecified|Japan|South Korea|Australia|Malaysia|Indonesia|Vietnam|Thailand'.split('|'),
    '美国 英国 印度 加拿大 法国 德国 新加坡 中国香港 中国 仅标注远程 未标注 日本 韩国 澳大利亚 马来西亚 印度尼西亚 越南 泰国'.split()))
SECTORS = {'B2B': '企业服务', 'Healthcare': '医药与医疗', 'Fintech': '金融科技', 'Industrials': '工业',
           'Consumer': '消费与零售', 'Real Estate and Construction': '建筑与工程', 'Education': '教育科技',
           'Government': '政务', 'Unspecified': '其他'}


@lru_cache(maxsize=1)
def startups():
    rows = json.loads(REGISTRY_FILE.with_name('startups.json').read_text(encoding='utf8'))
    return [dict(id='yc-' + slug, name=name, name_en=name, team_size=size, remote=remote,
                 size_band=('unknown' if not size else 'small' if size <= 50 else 'medium' if size <= 200 else 'large'),
                 country_or_region=REGIONS.get(country, country), industry=SECTORS.get(sector, sector),
                 category='growth_tech', market=('domestic' if country == 'China' else
                 'unknown' if country in ('Remote', 'Unspecified') else 'international'),
                 status='yc', link=f'https://www.ycombinator.com/companies/{slug}/jobs')
            for slug, name, size, country, sector, remote in rows]


def directory(store):
    companies = directory_companies(reviewed=True)
    for row in companies:
        if row['id'] in CODES:
            row['issuer'] = CODES[row['id']]
    companies.extend(startups())
    def key(name):
        return re.sub(r'[\W_]', '', name.casefold())
    seen = {key(row[k]) for row in companies for k in ('name', 'name_en')}
    with store.connect() as db:
        if db is not None:
            for row in db.execute("SELECT metadata,url FROM career_job_versions WHERE url LIKE "
                                  "'https://www.zhipin.com/job_detail/%' ORDER BY checked_at DESC"):
                name = json.loads(row['metadata']).get('company')
                if not name or key(name) in seen:
                    continue
                seen.add(key(name))
                companies.append(dict(id='local-' + key(name), name=name, name_en='', status='local', link=row['url']))
    return companies
