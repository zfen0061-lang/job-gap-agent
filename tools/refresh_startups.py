"""Build the offline hiring-leads snapshot from a downloaded yc-oss hiring.json."""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from company_registry import directory_companies


def build(rows):
    known = directory_companies(reviewed=True)
    clean = lambda s: re.sub(r'[\W_]', '', s.casefold())
    names = {clean(x[field]) for x in known for field in ('id', 'name', 'name_en')}
    sites = {urlsplit(x['official_website'] or '').hostname for x in known}
    slugs = set()
    for x in rows:
        slug, name = x['slug'], x['name'].strip()
        site = urlsplit(x['website'] or '').hostname
        if (not x['isHiring'] or x['status'] != 'Active' or not site or site in sites or
                not re.fullmatch('[a-z0-9-]+', slug) or slug in slugs or clean(name) in names or
                x['url'] != 'https://www.ycombinator.com/companies/' + slug):
            continue
        slugs.add(slug)
        sites.add(site)
        names.add(clean(name))
        regions = x['regions'] or ['Unspecified']
        yield [slug, name, x['team_size'] or 0, regions[0], x['industry'], 'Remote' in regions]


if __name__ == '__main__':
    entries = sorted(build(json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))))
    if not entries:
        raise SystemExit('No active hiring companies')
    lines = [json.dumps(row, ensure_ascii=False, separators=(',', ':')) for row in entries]
    (ROOT / 'data/startups.json').write_text('[\n' + ',\n'.join(lines) + '\n]\n', encoding='utf8', newline='\n')
    print(len(entries))
