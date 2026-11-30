"""Curated career vocabulary shared by search, ranking and the directory."""

import json
import re
from functools import lru_cache
from pathlib import Path


CATALOG_FILE = Path(__file__).with_name('data') / 'career_catalog.json'
V32_FILE = CATALOG_FILE.with_name('career_catalog_v32.json')
RANKING_FIELDS = ('skills', 'experience', 'major', 'eligibility', 'preferences', 'growth')
DEFAULT_SCORING = 'v3.0'


@lru_cache(maxsize=2)
def load_catalog(expanded: bool = False) -> dict:
    catalog = json.loads(CATALOG_FILE.read_text(encoding='utf-8'))
    for weights in catalog['ranking'].values():
        if (set(weights) != set(RANKING_FIELDS)
                or any(type(value) is not int or value <= 0 for value in weights.values())
                or sum(weights.values()) != 100):
            raise ValueError('职业评分配置必须包含六项正整数权重，且合计为 100。')
    if expanded:
        extra = json.loads(V32_FILE.read_text(encoding='utf-8-sig'))
        for group in catalog['groups']:
            group['fields'].extend(extra['fields'].get(group['id'], ()))
        catalog['groups'].extend(extra['groups'])
        catalog['roles'].extend(extra['roles'])
    return catalog


@lru_cache(maxsize=1)
def roles() -> dict[str, dict]:
    return {role['id']: role for role in load_catalog(True)['roles']}


def role_terms(role: dict) -> tuple[str, ...]:
    return tuple(dict.fromkeys((*role['skills'], *role['tools'])))


def major_patterns() -> dict[str, str]:
    return {
        area['name']: '|'.join(
            rf'(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])' if name.isascii() else re.escape(name)
            for name in (area['name'], *area['aliases'])
        )
        for group in load_catalog()['groups'] for area in group['fields']
    }


def major_fields(text: str) -> tuple[dict, ...]:
    matches = []
    areas = {}
    for group in load_catalog(True)['groups']:
        for area in group['fields']:
            name = area['name']
            areas[name] = {**area, 'group': group['label']}
            for alias in (name, *area['aliases']):
                pattern = rf'\b{re.escape(alias)}\b' if alias.isascii() else re.escape(alias)
                matches.extend((match.start(), match.end(), name) for match in re.finditer(pattern, text, re.I))
    occupied = set()
    selected = {}
    for start, end, name in sorted(matches, key=lambda match: (match[0] - match[1], match[0])):
        positions = set(range(start, end))
        if not (positions & occupied):
            selected[name] = areas[name]
            occupied.update(positions)
    return tuple(selected.values())


def ranking_profiles() -> dict[str, dict]:
    return load_catalog()['ranking']
