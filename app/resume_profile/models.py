import re
from typing import Literal

from pydantic import Field, ValidationInfo, field_validator, model_validator

from report_features import StrictModel


Category = Literal['basic', 'education', 'work', 'internship', 'project', 'skill', 'other']
FactStatus = Literal['source_backed', 'repository_backed', 'user_confirmed', 'inferred', 'unknown']
SourceFormat = Literal['pdf', 'txt']
MAX_FACT_LENGTH = 2000
SECRET_MARKER = re.compile(
    r'(?i)\b(?:sk-[a-z0-9_-]{16,}|gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,})\b'
    r'|-----BEGIN [A-Z ]*PRIVATE KEY-----'
    r'|\b(?:[a-z0-9_]*[_-])?(?:api[ _-]?key|access[ _-]?token|client[ _-]?secret)\s*[:=：]\s*[\'"]?\S{8,}'
)


def reject_secret(text: str) -> str:
    if SECRET_MARKER.search(text):
        raise ValueError('资料中包含疑似访问密钥，请先在原文件副本中移除。')
    return text


class ExtractedFact(StrictModel):
    category: Category
    experience: str = Field(default='', max_length=160)
    text: str = Field(min_length=1, max_length=MAX_FACT_LENGTH)
    source_quote: str = Field(min_length=1, max_length=MAX_FACT_LENGTH)
    source_line: int = Field(ge=1)


class FactUpdate(StrictModel):
    revision: int = Field(ge=1, le=2_147_483_647)
    text: str | None = Field(default=None, min_length=1, max_length=MAX_FACT_LENGTH)
    category: Category | None = None
    experience: str | None = Field(default=None, max_length=160)

    @field_validator('text', 'experience')
    @classmethod
    def valid_user_text(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if info.field_name == 'text' and not value:
            raise ValueError('事实内容不能为空。')
        if any(ord(char) < 32 and char not in '\n\t' for char in value):
            raise ValueError('事实内容不能包含二进制控制字符。')
        return reject_secret(value)


class DeleteProfile(StrictModel):
    confirm: Literal['delete-profile']


class FactSelection(StrictModel):
    fact_id: int = Field(ge=1, le=9_223_372_036_854_775_807)
    revision: int = Field(ge=1, le=2_147_483_647)


class BulkFacts(StrictModel):
    action: Literal['confirm', 'delete']
    facts: list[FactSelection] = Field(min_length=1, max_length=300)
    confirm: Literal['delete-selected-facts'] | None = None

    @model_validator(mode='after')
    def validate_selection(self):
        if len({fact.fact_id for fact in self.facts}) != len(self.facts):
            raise ValueError('每条事实只能选择一次。')
        if self.action == 'delete' and not self.confirm:
            raise ValueError('请再次确认批量删除。')
        return self
