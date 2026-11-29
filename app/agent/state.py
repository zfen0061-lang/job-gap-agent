import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypedDict

from report_features import CandidateProfile


Mode = Literal['target', 'job-url', 'jobs-file']


class JobGapState(TypedDict, total=False):
    mode: Mode
    resume_text: str
    candidate_profile: dict | None
    target: str
    job_urls: list[str]
    jobs_file: str
    jd_texts: list[str]
    resume_facts: list[str]
    skills: list[dict]
    gaps: list[dict]
    evidence: list[dict]
    validation_errors: list[str]
    retry_count: int
    model_call_count: int
    report: dict
    output_path: str
    task_status: Literal['running', 'paused', 'failed', 'completed']
    error_message: str
    input_fingerprint: str
    draft_attempt: int
    score: float
    generated_at: str


@dataclass(frozen=True)
class JobGapInput:
    mode: Mode
    resume_text: str
    target: str
    output_path: Path
    business_db: Path
    candidate_profile: CandidateProfile | None = None
    job_url: str | None = None
    jobs_file: Path | None = None
    revised_resume: str | None = None
    limit: int = 10
    notices: tuple[str, ...] = ()
    model_name: str = 'deepseek-flash'

    def initial_state(self) -> JobGapState:
        if self.mode not in ('target', 'job-url', 'jobs-file'):
            raise ValueError('不支持的岗位分析模式。')
        if not 1 <= len(self.resume_text) <= 16000 or not 1 <= self.limit <= 10:
            raise ValueError('简历需为 1–16000 个字符，岗位数需为 1–10。')
        if self.revised_resume is not None and not 1 <= len(self.revised_resume) <= 16000:
            raise ValueError('新版简历技能描述需为 1–16000 个字符。')
        if self.mode == 'target' and not 1 <= len(self.target.strip()) <= 50:
            raise ValueError('目标岗位需为 1–50 个字符。')
        if self.mode == 'job-url' and not self.job_url:
            raise ValueError('指定单岗模式需要岗位详情链接。')
        if self.mode == 'jobs-file' and self.jobs_file is None:
            raise ValueError('岗位文件模式需要 JSON 文件。')
        source_file = self.jobs_file
        identity = {
            'mode': self.mode, 'target': self.target, 'url': self.job_url,
            'jobs_file': str(source_file.resolve()) if source_file else None,
            'jobs_digest': hashlib.sha256(source_file.read_bytes()).hexdigest() if source_file else None,
            'resume': self.resume_text, 'revised': self.revised_resume,
            'profile': self.candidate_profile.model_dump(mode='json') if self.candidate_profile else None,
            'output': str(self.output_path.resolve()), 'db': str(self.business_db.resolve()),
            'notices': self.notices, 'limit': self.limit, 'model': self.model_name,
        }
        fingerprint = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        return {
            'mode': self.mode, 'input_fingerprint': fingerprint, 'task_status': 'running',
            'model_call_count': 0, 'retry_count': 0, 'validation_errors': [],
        }
