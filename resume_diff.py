import re
from difflib import SequenceMatcher
from hashlib import sha256

from pydantic import Field

from agent import request_validated
from report_features import StrictModel, rewrite_resume_line
from resume_review import NUMBERED, PROMPT, SECTION, preserves_facts
from skill_evidence import assess_skill_evidence


MAX_SENTENCES = 16
SENTENCE = re.compile(r'[^。！？；!?;\n]+[。！？；!?;]*')
UNEDITED_SECTIONS = {'教育背景', '教育经历'}
JOB_PROMPT = PROMPT + '''
每个 block_id 是一条完整原句。jd_fragments 是可引用的岗位原文。
每项修改必须在 allowed_evidence[block_id] 中选择一个 jd_evidence_id。
优先清理同义工具用词或标点，保留原句事实的顺序、归属、程度、数字以及技术名称。
仅输出能够以原句核验的变化。没有可信改写时省略该项。'''


class TargetedRewrite(StrictModel):
    block_id: int = Field(ge=1, le=MAX_SENTENCES)
    jd_evidence_id: int = Field(ge=1, le=70)
    revision: str = Field(min_length=1, max_length=460)


class TargetedReview(StrictModel):
    edits: list[TargetedRewrite] = Field(max_length=MAX_SENTENCES)


def normalized_resume(resume: str) -> str:
    return resume.replace('\r\n', '\n').replace('\r', '\n').strip()


def resume_digest(resume: str) -> str:
    return sha256(normalized_resume(resume).encode()).hexdigest()


def review_evidence(report: dict) -> list[dict]:
    return [{'skill': row['name'], 'quote': row['jd_evidence']} for row in report['skills'] if row.get('jd_evidence')]


def sentence_spans(resume: str) -> list[tuple[int, int]]:
    spans = []
    offset = 0
    lines = resume.splitlines(keepends=True)
    active = not any(SECTION.fullmatch(line.strip()) for line in lines)
    for line in lines:
        body = line.strip()
        leading = len(line) - len(line.lstrip())
        if SECTION.fullmatch(body):
            active = body.rstrip('：:') not in UNEDITED_SECTIONS
            offset += len(line)
            continue
        marker = NUMBERED.match(body)
        if marker:
            leading += marker.end()
            body = body[marker.end():]
        if active and body:
            for match in SENTENCE.finditer(body):
                text = match.group()
                start = offset + leading + match.start() + len(text) - len(text.lstrip())
                end = offset + leading + match.start() + len(text.rstrip())
                if 6 <= end - start <= 400:
                    spans.append((start, end))
        offset += len(line)
    return spans


def structured_diff(original: str, revised: str) -> list[dict]:
    result = []
    for operation, begin, end, left, right in SequenceMatcher(None, original, revised, autojunk=False).get_opcodes():
        if operation == 'equal':
            result.append({'op': 'equal', 'text': original[begin:end]})
        if operation in ('replace', 'delete'):
            result.append({'op': 'delete', 'text': original[begin:end]})
        if operation in ('replace', 'insert'):
            result.append({'op': 'insert', 'text': revised[left:right]})
    return result


def review_rows(resume: str, evidence: list[dict]) -> tuple[list[dict], int]:
    spans = sentence_spans(resume)
    rows = []
    for index, (start, end) in enumerate(spans[:MAX_SENTENCES], 1):
        source = resume[start:end]
        supported = [
            evidence_id for evidence_id, item in enumerate(evidence, 1)
            if assess_skill_evidence(item['skill'], source).state in ('declared', 'demonstrated')
        ]
        rows.append({
            'id': str(index), 'start': start, 'end': end, 'original_text': source, 'allowed': supported,
        })
    return rows, max(0, len(spans) - MAX_SENTENCES)


def review_item(row: dict, evidence: list[dict], revision: str | None, evidence_id: int | None) -> dict:
    valid_source = evidence_id in row['allowed']
    if not valid_source:
        state = 'unsupported'
        reason = '本句没有可核对的岗位证据。' if not row['allowed'] else '改写引用了与本句无关的 JD 片段。'
    elif revision is None:
        state, reason = 'unchanged', '保留原句，未找到通过核对的改写。'
    elif not preserves_facts(row['original_text'], revision):
        state, reason = 'blocked', '改写未通过事实保护，原句已保留。'
    else:
        state, reason = 'ready', '已核对岗位引用和原句事实。'
    return {
        **{key: row[key] for key in ('id', 'start', 'end', 'original_text')},
        'status': state, 'reason': reason,
        'jd_evidence': evidence[evidence_id - 1] if valid_source else None,
        'suggested_text': revision if state == 'ready' else None,
        'diff': structured_diff(row['original_text'], revision) if state == 'ready' else [],
    }


def review_targeted(resume: str, target: str, evidence: list[dict], request=None) -> dict:
    rows, omitted = review_rows(resume, evidence)
    viable = [row for row in rows if row['allowed']]
    model_edits = {}
    if viable and request is not None:
        payload = {
            'target': target, 'blocks': {row['id']: row['original_text'] for row in viable},
            'allowed_evidence': {row['id']: row['allowed'] for row in viable},
            'jd_fragments': dict(enumerate(evidence, 1)),
        }
        proposal, _ = request_validated(TargetedReview, JOB_PROMPT, payload, request, lambda _: None)
        for edit in proposal.edits:
            model_edits.setdefault(str(edit.block_id), (edit.revision, edit.jd_evidence_id))
    items = []
    for row in rows:
        evidence_id = next(iter(row['allowed']), None)
        revision = None
        if row['id'] in model_edits:
            revision, evidence_id = model_edits[row['id']]
        elif evidence_id:
            revision, _ = rewrite_resume_line(row['original_text'])
        items.append(review_item(row, evidence, revision, evidence_id))
    return {'items': items, 'considered': len(rows), 'omitted': omitted}


def check_manual_edit(resume: str, evidence: list[dict], sentence_id: str, revision: str) -> dict:
    rows, _ = review_rows(resume, evidence)
    row = next((row for row in rows if row['id'] == sentence_id), None)
    if row is None:
        raise ValueError('这条改写的原句已找不到，请重新开始核对。')
    return review_item(row, evidence, revision, next(iter(row['allowed']), None))
