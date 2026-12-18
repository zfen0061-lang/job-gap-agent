"""Build a separate company prospecting index from CNINFO's szse_stock.json."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from company_registry import directory_companies


def build(source):
    names = {row['name'] for row in directory_companies(reviewed=True)}
    for row in source['stockList']:
        code, name = row['code'], row['zwjc'].strip()
        if (row['category'] != 'A股' or not re.fullmatch(r'(300|301|688)\d{3}', code)
                or name in names or re.search(r'退市|ST|^退|退$|[*]',name,re.I)):
            continue
        names.add(name)
        yield code + ('.SH' if code.startswith('6') else '.SZ'), name


if __name__ == '__main__':
    companies = dict(sorted(build(json.loads(Path(sys.argv[1]).read_text(encoding='utf8')))))
    if not companies:
        raise SystemExit('No companies found')
    (ROOT/'data/issuer_leads.json').write_text(json.dumps(companies,ensure_ascii=False,indent=2)+'\n',
                                              encoding='utf8',newline='\n')
    print(len(companies))
