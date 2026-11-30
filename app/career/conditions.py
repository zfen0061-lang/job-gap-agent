import re

from career_catalog import major_fields
from report_features import CandidateProfile, DEGREES, DEGREE_WORDS, PREFERENCE


BASE_FIELDS = {
    '学历': 'degree_requirement', '毕业届次': 'graduation_year_requirement', '工作地点': 'location_requirement',
    '每周出勤': 'attendance_requirement', '实习时长': 'internship_duration',
}
INSTITUTIONS = {'985': '985', '211': '211', 'double_first_class': '双一流', 'non_key': '明确双非', 'general': '普通本科',
                'tier_one': '一本', 'tier_two': '二本'}
MAJORS = {
    '计算机': r'计算机(?:科学与技术|类|专业)?|computer science', '软件工程': r'软件工程|software engineering',
    '数据科学': r'数据科学|data science', '统计学': r'统计[学类]|statistics', '市场营销': r'市场营销|marketing',
    '信息系统': r'信息系统|information systems', '电子工程': r'电子(?:信息)?工程|electrical engineering',
    '数学': r'数学|mathematics', '机械工程': r'机械工程|mechanical engineering',
}
CLOSED = re.compile(r'仅限|只接受|只招|只考虑|必须|须为|required|only|must', re.I)
ALTERNATIVE = re.compile(r'或者有|或具备|或同等|或有相关|其他院校|equivalent|or equivalent|均可|不限', re.I)
OVERSEAS = re.compile(r'海外|境外|国外|留学|overseas|foreign universit', re.I)
DEGREE_CONTEXT = re.compile(
    r'(?:专科|大专|本科|硕士|博士|学士)(?:学历|学位|毕业|在读|及以上|生)|学历.{0,16}(?:专科|大专|本科|硕士|博士)'
    r'|\b(?:associate|bachelor|master)(?:[’\x27]s)?\s+degree\b'
    r'|\b(?:college|university|undergraduate|postgraduate|graduate|academic|doctoral|advanced)\s+degree\b'
    r'|\bdegree\s+(?:in|(?:is\s+)?required)\b', re.I,
)
DOCTOR_ENROLLMENT = re.compile(
    r'\b(?:currently (?:in|enrolled in|pursuing)|must (?:be enrolled in|be pursuing|hold))\s+'
    r'(?:(?:a|the|your)\s+)?(?:ph\.?d\.?|doctoral)\b', re.I)
ADVANCED_DEGREE = re.compile(r'\badvanced degree\s*\(\s*master[’\x27]s\s+or\s+mba\b', re.I)
EXPERIENCE_EXPLICIT_MINIMUM = re.compile(
    r'^(?:experience|minimum experience)\s*:\s*(?:at least\s+)?(\d{1,2})\s*(?:\+\s*|years?\s+minimum\b)'
    r'(?:years?\b)?', re.I)
EXPERIENCE_RANGE = re.compile(
    r'\b(\d{1,2})\s*[-–—]\s*(\d{1,2})\s+years?\s+of\s+'
    r'(?:(?:progressive|relevant|professional)\s+){1,3}.{0,70}\bexperience\b', re.I)
ENGINEERING_EXPERIENCE_RANGE = re.compile(
    r'^[-•*\s]*(\d{1,2})\s*[-–—]\s*(\d{1,2})\s+years?\s+of\s+'
    r'(?:software engineering(?: and coding)?|coding|software development)\s+experience\b', re.I)
ACCEPTED = re.compile(r'(?:接受|欢迎|认可).{0,16}(?:海外|境外|国外|留学)|(?:海外|境外|国外|留学).{0,12}(?:均可|可投|可申请)|overseas.{0,20}accept', re.I)
DECLINED = re.compile(r'(?:不接受|不考虑|不认可).{0,16}(?:海外|境外|国外|留学)|仅限(?:国内|境内|大陆)(?:高校|院校|学历)|overseas.{0,20}not accepted', re.I)
EXPERIENCE = re.compile(r'(?:至少|不少于|at least)?\s*(\d{1,2})\s*(?:年|years?)\s*(?:及以上|以上|\+)?\s*(?:的\s*|of\s+)?(?:全职|正式|相关)?\s*(?:工作经验|从业经验|professional experience|work experience)', re.I)
LOWER_BOUND = re.compile(r'至少|及以上|以上|不少于|\+|at least|required|不低于', re.I)
UPPER_OR_RANGE = re.compile(r'至多|以内|少于|不超过|\d\s*[-–—~～至]\s*\d')
STUDENT_ONLY = re.compile(r'仅限.{0,16}在读|必须.{0,12}在读|只接受.{0,16}在校生|'
                          r'must be (?:a |currently )?(?:current )?(?:college or university |university |enrolled )student', re.I)
STUDENT_PROOF = re.compile(r'(?:本科|硕士|博士|大专|专科|学生|学位).{0,12}在读|在校生|'
                           r'currently enrolled|currently studying|current university student', re.I)
ADDITIONAL_REQUIREMENTS = (
    ('工作许可', 'work_authorization', re.compile(
        r'合法工作许可|具备.{0,12}工作授权|不提供.{0,10}签证担保|\b(?:full|unrestricted) work rights\b|'
        r'\bmust (?:be (?:legally )?authorized|have (?:current )?authorization) to work\b|'
        r'\bno (?:visa )?sponsorship\b', re.I)),
    ('语言要求', 'language_requirement', re.compile(
        r'(?:必须|须|要求).{0,16}(?:英语|日语|普通话|粤语).{0,8}(?:流利|熟练|证书)|'
        r'\b(?:fluent|fluency in) (?:English|Chinese|Mandarin|Japanese|French|German)\b', re.I)),
)


def _check(label, key, evidence='', expected='', supplied='', outcome=None):
    return {'label': label, 'field': key, 'status': (
        '未说明' if not evidence else '符合' if outcome is True else '不符合' if outcome is False else '待确认'
    ), 'required': expected or 'JD 未说明', 'candidate': supplied, 'jd_evidence': evidence,
        'reason': 'checked' if outcome is not None else 'review_needed' if evidence else 'jd_unavailable'}


def _major_name(value):
    catalog = {area['name'] for area in major_fields(value or '')}
    return catalog or {name for name, pattern in MAJORS.items() if re.search(pattern, value or '', re.I)}


def _institution(lines, profile):
    label, key = '院校背景', 'institution_requirement'
    quote = next((line for line in lines if re.search(r'(?<!\d)(?:985|211)(?!\d)|双一流', line)
                  and re.search(r'高校|院校|大学|高校毕业|背景|重点', line)), '')
    groups = {name for name, label in INSTITUTIONS.items() if label in quote and name not in ('general', 'non_key')}
    supplied = INSTITUTIONS.get(profile.institution_type, '')
    explicit = quote and CLOSED.search(quote) and not (
        PREFERENCE.search(quote) or ALTERNATIVE.search(quote) or re.search(r'非(?:985|211)|不要求', quote)
    )
    match = None
    if explicit and profile.institution_type not in (None, 'general', 'tier_one', 'tier_two'):
        if profile.institution_type in groups or profile.institution_type == '985' and '211' in groups:
            match = True
        elif profile.institution_type == 'non_key' and 'double_first_class' not in groups:
            match = False
        elif profile.institution_type == '211' and groups == {'985'}:
            # A verified 211 affiliation alone does not establish or exclude 985.
            match = None
    return _check(label, key, quote, quote, supplied, match)


def _major(lines, profile):
    label, key = '专业', 'major_requirement'
    unrestricted = next((line for line in lines if re.search(
        r'不限专业|专业不限|接受跨专业|欢迎跨专业|any (?:academic )?major|all majors (?:welcome|accepted)', line, re.I
    ) and not re.search(r'不接受|不欢迎|not allowed', line, re.I)), '')
    quote = next((line for line in lines if re.search(r'专业|field of study|major in|degree in', line, re.I)
                  and _major_name(line)), '')
    if unrestricted and (not quote or not CLOSED.search(quote)):
        return _check(label, key, unrestricted, 'JD 明确接受跨专业或不限专业', profile.major, True)
    disclosed = _major_name(quote)
    supplied = profile.major or ''
    candidates = _major_name(supplied)
    match = None
    if quote and not PREFERENCE.search(quote):
        if candidates & disclosed:
            match = True
        elif candidates and re.search(r'仅限|只接受|only applicants', quote, re.I) and not (
            re.search(r'相关|related', quote, re.I) or ALTERNATIVE.search(quote)
        ):
            match = False
    return _check(label, key, quote, quote, supplied, match)


def _overseas(lines, profile):
    label, key = '境外学历', 'overseas_degree_acceptance'
    quote = next((line for line in lines if (OVERSEAS.search(line) and re.search(
        r'学历|高校|院校|毕业|学位|资格|degree|universit|graduates?', line, re.I)
    ) or DECLINED.search(line)), '')
    supplied = {'overseas': '境外', 'domestic': '境内'}.get(profile.degree_origin, '')
    match = None
    if quote and not PREFERENCE.search(quote):
        if DECLINED.search(quote) and supplied:
            match = profile.degree_origin == 'domestic'
        elif ACCEPTED.search(quote) and profile.degree_origin == 'overseas':
            match = True
    return _check(label, key, quote, quote, supplied, match)


def _experience(lines, profile):
    label, key = '工作年限', 'experience_requirement'
    quote = next((line for line in lines if EXPERIENCE.search(line) and re.search(
        r'要求|工作经验|从业经验|requirements?|professional experience', line, re.I)), '')
    amount = EXPERIENCE.search(quote)
    years = profile.experience_years
    match = None
    if amount and LOWER_BOUND.search(quote) and not (
        PREFERENCE.search(quote) or UPPER_OR_RANGE.search(quote) or ALTERNATIVE.search(quote) or '实习经验' in quote
    ) and years is not None:
        match = years >= int(amount[1])
    return _check(label, key, quote, quote, str(years) + ' 年' if years is not None else '', match)


def _qualifications(lines):
    preferred = False
    for line in lines:
        if re.match(r'^(?:preferred qualifications|nice to have|加分项)\b', line, re.I):
            preferred = True
        elif re.match(r'^(?:minimum qualifications|required qualifications|requirements|任职要求)\b', line, re.I):
            preferred = False
        if not preferred and not PREFERENCE.search(line):
            yield line


def annotate_conditions(eligibility: dict, lines: list[str], profile: CandidateProfile, *, expanded=False) -> None:
    conditions = eligibility['conditions']
    for row in conditions:
        row['field'] = BASE_FIELDS[row['label']]
        if not row['jd_evidence']:
            row.update(status='未说明', required='JD 未说明')
    degree = conditions[0]
    if not degree['jd_evidence']:
        quote = next((line for line in lines if re.search(r'学历不限|不限学历|no degree (?:is )?required', line, re.I)), '')
        if quote:
            degree.update(status='符合', required='JD 明确写明学历不限', jd_evidence=quote, reason='checked')
        else:
            degree_quote = next((line for line in lines if DEGREE_CONTEXT.search(line)
                                 and not re.search(r'学历不代表|no college degree', line, re.I)), '')
            if degree_quote:
                exact = re.search(r'(?:仅限|只接受|只招)\s*(?:全日制)?\s*(中职|中专|职高|高职|专科|大专|本科|硕士|博士)(?:生|学历|学位|毕业)?', degree_quote)
                if exact and profile.degree and not (
                    PREFERENCE.search(degree_quote) or ALTERNATIVE.search(degree_quote)
                    or re.search(r'及以上|以上|或者|或|[、/]', degree_quote)
                ):
                    expected = next(level for level, words in DEGREE_WORDS.items() if re.fullmatch(words, exact[1], re.I))
                    degree.update(status='符合' if profile.degree == expected else '不符合',
                                  candidate=DEGREES[profile.degree], required=degree_quote, jd_evidence=degree_quote,
                                  reason='checked')
                else:
                    degree.update(status='待确认', required=degree_quote, jd_evidence=degree_quote, reason='review_needed')
    experience = _experience(lines, profile)
    if expanded:
        for line in _qualifications(lines):
            doctoral = DOCTOR_ENROLLMENT.search(line) and not ALTERNATIVE.search(line)
            advanced = ADVANCED_DEGREE.search(line) and not ALTERNATIVE.search(line)
            below_master = profile.degree in ('vocational', 'associate', 'bachelor')
            # A doctorate clause may allow other advanced paths. It cannot establish current enrollment.
            if (doctoral or advanced) and (below_master or not degree['jd_evidence']):
                degree.update(_check('学历', 'degree_requirement', line, line, DEGREES.get(profile.degree, ''),
                                     False if below_master else None))
                break
        if not experience['jd_evidence']:
            for line in _qualifications(lines):
                amount = (EXPERIENCE_RANGE.search(line) or EXPERIENCE_EXPLICIT_MINIMUM.search(line)
                          or ENGINEERING_EXPERIENCE_RANGE.search(line))
                if amount and not ALTERNATIVE.search(line):
                    years = profile.experience_years
                    experience = _check('工作年限', 'experience_requirement', line, line,
                                        f'{years} 年' if years is not None else '',
                                        False if years is not None and years < int(amount[1]) else None)
                    experience['minimum_years'] = int(amount[1])
                    break
    conditions.extend([_institution(lines, profile), _major(lines, profile), _overseas(lines, profile), experience])
    statuses = {row['status'] for row in conditions if row['jd_evidence']}
    if '不符合' in statuses:
        eligibility['status'] = '不符合已披露条件'
    elif statuses == {'符合'}:
        eligibility['status'] = '符合已核对条件'
    else:
        eligibility['status'] = '待确认'


def annotate_student_status(eligibility, lines, education):
    quote = next((line for line in lines if STUDENT_ONLY.search(line)), '')
    if not quote:
        return
    evidence = [item for item in education if STUDENT_PROOF.search(item['evidence'])]
    row = _check('在读状态', 'student_requirement', quote, 'JD 要求当前在读',
                 '档案明确在读' if evidence else '', True if evidence else None)
    row['facts'] = evidence[:3]
    eligibility['conditions'].append(row)
    if not evidence and eligibility['status'] != '不符合已披露条件':
        eligibility['status'] = '待确认'


def annotate_additional_requirements(eligibility, lines):
    for label, field, pattern in ADDITIONAL_REQUIREMENTS:
        quote = next((line for line in lines if pattern.search(line) and not PREFERENCE.search(line)), '')
        if not quote:
            continue
        eligibility['conditions'].append(_check(label, field, quote, quote))
        if eligibility['status'] != '不符合已披露条件':
            eligibility['status'] = '待确认'
