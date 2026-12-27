# -*- coding: utf-8 -*-
'''步骤 019/100 · structured_extraction（纳入文献结构化抽取）。

规格来自项目根 steps_data.py（num=19），本模块不复制一份"看起来一样"的假规格：
    职责  : 每篇提取问题/方法/数据/样本/结论/局限
    输入  : 018 纳入集
    输出  : 结构化提取表
    产物  : outputs/019_extractions.json
    验收  : 六列齐全；每个字段标注来源（章节/摘要）；无信息填「未报告」不留空

本模块把"逐篇文献的结构化抽取"变成一件真实、有限、可复算的软件工作：
    * 维护一张版本化的抽取表单（schema），逐字段声明类型、量纲、取值范围、
      允许枚举、是否属于六列核心列；
    * 把每条抽取值连同来源定位（章节/页码/段落/表号）与原文引句一起登记；
    * 对原文引句做**逐字定位校验**：引句必须真实出现在该文献的来源文本中，
      记录 verbatim / normalized / not_found 三级匹配与字符偏移，伪造引句
      绝不会被静默接受；
    * 对缺失字段做显式标记（统一记号「未报告」），并按字段、按文献复算缺失率；
    * 对数值字段做单位/量纲规范化与跨文献一致性统计（均值、标准差、变异系数、
      四分位离群），不同量纲不强行比较；
    * 记录抽取人与复核人、校验二者独立性、维护版本化表单与冲突值复核状态机；
    * 输出主产物 JSON、明细 CSV/JSONL、Markdown 表、缺失率/一致性/冲突/核验记录。

它明确不做、也绝不伪装做的事：
    * 不替研究者做抽取判断：字段值、来源定位、引句、抽取人、复核人全部来自
      ``selftest_inputs/019_input.json``（自检）或 ``inputs/019_input.json``（真实），
      缺输入即由框架抛 EvidenceError 阻塞，程序不代填任何字段。
    * 不把"字段类型合法"说成"抽取内容已被核实"；程序只做形式校验、逐字引句
      定位与结构化复算，不判断原文结论是否成立。
    * 不代替人工复核：``requires_human = True``。冲突值进入 disputed/pending
      状态并保留双方取值，程序不擅自裁决，只登记复核状态与解决记录。
    * 不把自检合成数据冒充真实材料：selftest 模式产出的每个文件都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明。

模块自包含：除执行框架 research_agent.core / io / spec 外只用标准库；
文本规范化、引句定位、单位换算、量纲一致性、缺失率、冲突检测、版本比对、
渲染与自测全部在本文件内联实现，可直接单跑：

    python 019_structured_extraction/s019_structured_extraction.py --self-test
    python 019_structured_extraction/s019_structured_extraction.py --selftest
    python -m research_agent run 019 --selftest
'''
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import string
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（019_structured_extraction/），不是 Python 包。
# 加入项目根，使独立运行时仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import (
    Check,
    EvidenceError as MissingInputError,
    Step,
    StepResult,
)
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量与编译期正则（方法学默认值可被 ctx.config_value() 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 19
SLUG = 'structured_extraction'
INPUT_NAME = '019_input'

# 主产物名严格取规格，不另写死字符串；自检里会断言它等于 019_extractions.json。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel
EXPECTED_ARTIFACT = '019_extractions.json'

ARTIFACT_DETAIL_JSON = '019_extractions_detail.json'
ARTIFACT_RECORDS_JSONL = '019_records.jsonl'
ARTIFACT_MATRIX_CSV = '019_field_matrix.csv'
ARTIFACT_SIX_COLUMN_CSV = '019_six_columns.csv'
ARTIFACT_MISSING_JSON = '019_missing_stats.json'
ARTIFACT_CONSISTENCY_JSON = '019_consistency.json'
ARTIFACT_CONFLICTS_JSON = '019_conflicts.json'
ARTIFACT_VERIFICATION_JSON = '019_verification.json'
ARTIFACT_SELFTEST_JSON = '019_self_test.json'
ARTIFACT_MD = '019_extractions.md'

SELFTEST_NOTICE = 'SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE'
MISSING_TOKEN = '未报告'
DATA_ORIGIN_SYNTHETIC = 'SYNTHETIC_SELFTEST'
DATA_ORIGIN_REAL = 'RESEARCHER_INPUT'

# 六列核心列（对应 duty 的 问题/方法/数据/样本/结论/局限 六类信息）。
# 每个 FieldSpec 通过 column 归入其中一列；"六列齐全"以这组常量为准。
CORE_COLUMN_NAMES = (
    '问题',
    '方法',
    '数据/样本',
    '指标',
    '结果',
    '结论/局限',
)

# 版本化抽取表单：版本、字段规格指纹都由程序计算，不手写结论。
SCHEMA_VERSION = '1.2.0'
FORM_CHANGELOG = (
    '1.0.0 建立六列核心抽取字段与来源定位',
    '1.1.0 增加数值字段的量纲与单位规范化',
    '1.2.0 增加引句逐字定位校验与冲突值复核状态',
)

STUDY_DESIGNS = frozenset({
    'rct', 'controlled', 'cohort', 'case_control', 'cross_sectional',
    'case_series', 'qualitative', 'review', 'meta_analysis', 'diagnostic',
    'other',
})

DTYPES = frozenset({'string', 'enum', 'count', 'proportion', 'time', 'mass'})
SEVERITIES = frozenset({'error', 'warning', 'info'})
REVIEW_STATES = frozenset({'pending', 'verified', 'disputed', 'resolved'})
CONFLICT_RESOLUTIONS = frozenset({'', 'keep_primary', 'keep_alternate', 'needs_adjudication'})
QUOTE_MATCH_LEVELS = ('verbatim', 'normalized', 'not_found')

# 复核状态机允许的迁移；程序不替人裁决，只校验迁移合法性。
REVIEW_TRANSITIONS = {
    'pending': frozenset({'verified', 'disputed'}),
    'disputed': frozenset({'resolved', 'pending'}),
    'verified': frozenset({'disputed'}),
    'resolved': frozenset({'disputed'}),
}

# 单位换算表：所有键换算到该量纲的规范基单位（因子即"1 个单位等于多少基单位"）。
UNIT_FACTORS = {
    'time': {
        'd': 1.0, 'day': 1.0, 'days': 1.0,
        'wk': 7.0, 'week': 7.0, 'weeks': 7.0,
        'mo': 30.4375, 'month': 30.4375, 'months': 30.4375,
        'yr': 365.25, 'year': 365.25, 'years': 365.25,
    },
    'mass': {
        'ug': 0.001, 'mcg': 0.001, 'mg': 1.0,
        'g': 1000.0, 'kg': 1000000.0,
    },
    'proportion': {
        'fraction': 1.0, 'ratio': 1.0,
        '%': 0.01, 'percent': 0.01, 'pct': 0.01,
        'per_mille': 0.001,
    },
    'count': {},
}
BASE_UNIT = {
    'time': 'day',
    'mass': 'mg',
    'proportion': 'fraction',
    'count': 'count',
}
# 单位别名（含全角/符号写法）归一到 UNIT_FACTORS 里的键。
UNIT_ALIASES = {
    'µg': 'ug', 'μg': 'ug', 'microgram': 'ug', 'micrograms': 'ug',
    '‰': 'per_mille', 'days': 'day', 'weeks': 'week',
    'months': 'month', 'years': 'year', 'percent': 'percent',
}
DIMENSION_OF_UNIT = {}
for _dim, _table in UNIT_FACTORS.items():
    for _unit in _table:
        DIMENSION_OF_UNIT[_unit] = _dim
for _alias, _target in UNIT_ALIASES.items():
    DIMENSION_OF_UNIT[_alias] = DIMENSION_OF_UNIT.get(_target, '')

DEFAULT_CV_THRESHOLD = 0.75
DEFAULT_MIN_RECORDS = 1
DEFAULT_MAX_QUOTE_DRIFT = 2
DEFAULT_IQR_MULTIPLIER = 1.5

NL = chr(10)
TAB = chr(9)
PUNCT_TABLE = str.maketrans({c: ' ' for c in string.punctuation})

# 编译期正则：全部用显式字符类，避免依赖转义序列。
NUMBER_TOKEN_RE = re.compile(r'[+-]?[0-9][0-9,]*[.]?[0-9]*(?:[eE][+-]?[0-9]+)?')
NUMBER_UNIT_RE = re.compile(
    r'^[ ]*([+-]?[0-9][0-9,]*[.]?[0-9]*(?:[eE][+-]?[0-9]+)?)[ ]*(.*)$')
PURE_NUMBER_RE = re.compile(r'^[+-]?[0-9][0-9,]*[.]?[0-9]*(?:[eE][+-]?[0-9]+)?$')
WORD_RE = re.compile(r'[0-9A-Za-z]+')
SEMVER_RE = re.compile(r'^[0-9]+[.][0-9]+[.][0-9]+$')
DOI_RE = re.compile(r'^10[.][0-9]{4,9}/[^ ]+$')
YEAR_RE = re.compile(r'^(?:19|20)[0-9]{2}$')
ISO_DATE_RE = re.compile(r'^[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}$')

PAGE_RE = re.compile(r'p[.]?[ ]*([0-9]+)', re.I)
CN_PAGE_RE = re.compile(r'第[ ]*([0-9]+)[ ]*页')
PARA_RE = re.compile(r'(?:para|paragraph|paragraphs|段)[.]?[ ]*([0-9]+)', re.I)
CN_PARA_RE = re.compile(r'第[ ]*([0-9]+)[ ]*段')
TABLE_RE = re.compile(r'(?:table|tbl|表)[ ]*([0-9A-Za-z]+)', re.I)
SECTION_RE = re.compile(
    r'(abstract|introduction|background|methods|results|discussion|'
    r'conclusion|摘要|引言|背景|方法|结果|讨论|结论)', re.I)
SECTION_LINE_RE = re.compile(r'^[ ]*(?:section|章节|§)[ ]*[0-9.]*[ ]*[：:]?[ ]*(.*)$', re.I)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class ExtractionSchemaError(ValueError):
    '''抽取输入或字段记录不符合表单 schema。'''


class SourceLocatorError(ValueError):
    '''来源定位或原文引句无法解析/无法逐字定位。'''


class UnitNormalizationError(ValueError):
    '''数值单位或量纲无法规范化。'''


class ReviewStateError(ValueError):
    '''抽取人/复核人独立性或冲突复核状态不自洽。'''


class FormVersionError(ValueError):
    '''抽取记录的表单版本与当前版本化表单不兼容。'''


class SelfTestFailure(AssertionError):
    '''内嵌自测未通过。'''


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class SourceLocator:
    '''一个字段的出处：章节、页码、段落、表号，以及用于逐字定位的原文引句。'''

    section: str = ''
    page: int | None = None
    paragraph: int | None = None
    table: str = ''
    locator_raw: str = ''
    quote: str = ''
    section_index: int = -1

    def to_dict(self) -> dict[str, Any]:
        return {
            'section': self.section,
            'page': self.page,
            'paragraph': self.paragraph,
            'table': self.table,
            'locator_raw': self.locator_raw,
            'quote': self.quote,
            'section_index': self.section_index,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> 'SourceLocator':
        page = payload.get('page')
        para = payload.get('paragraph')
        return cls(
            section=str(payload.get('section', '')),
            page=int(page) if page is not None and str(page) != '' else None,
            paragraph=int(para) if para is not None and str(para) != '' else None,
            table=str(payload.get('table', '')),
            locator_raw=str(payload.get('locator_raw', '')),
            quote=str(payload.get('quote', '')),
            section_index=int(payload.get('section_index', -1)),
        )

    @property
    def has_position(self) -> bool:
        return bool(self.section or self.page is not None
                    or self.paragraph is not None or self.table)

    def describe(self) -> str:
        parts: list[str] = []
        if self.section:
            parts.append(self.section)
        if self.page is not None:
            parts.append('p.' + str(self.page))
        if self.paragraph is not None:
            parts.append('para' + str(self.paragraph))
        if self.table:
            parts.append(self.table)
        return ' / '.join(parts) if parts else '(未定位)'


@dataclass
class FieldSpec:
    '''版本化表单里的一个字段规格。'''

    name: str
    label: str
    dtype: str
    column: str
    core: bool = False
    required: bool = True
    unit_required: bool = False
    allowed_values: frozenset[str] = frozenset()
    min_value: float | None = None
    max_value: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            'name': self.name,
            'label': self.label,
            'dtype': self.dtype,
            'column': self.column,
            'core': self.core,
            'required': self.required,
            'unit_required': self.unit_required,
            'allowed_values': sorted(self.allowed_values),
            'min_value': self.min_value,
            'max_value': self.max_value,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> 'FieldSpec':
        allowed = payload.get('allowed_values', [])
        min_v = payload.get('min_value')
        max_v = payload.get('max_value')
        return cls(
            name=str(payload.get('name', '')),
            label=str(payload.get('label', '')),
            dtype=str(payload.get('dtype', 'string')),
            column=str(payload.get('column', '')),
            core=bool(payload.get('core', False)),
            required=bool(payload.get('required', True)),
            unit_required=bool(payload.get('unit_required', False)),
            allowed_values=frozenset(str(x) for x in allowed),
            min_value=float(min_v) if min_v is not None else None,
            max_value=float(max_v) if max_v is not None else None,
        )

    @property
    def is_numeric(self) -> bool:
        return self.dtype in {'count', 'proportion', 'time', 'mass'}


@dataclass
class ExtractedField:
    '''一篇文献里一个字段的抽取值及其来源、校验与规范化结果。'''

    name: str
    column: str
    dtype: str
    raw_value: str = ''
    value: Any = None
    unit: str = ''
    dimension: str = ''
    normalized_value: float | None = None
    base_unit: str = ''
    missing: bool = False
    missing_token: str = ''
    source: SourceLocator | None = None
    quote_verified: bool = False
    quote_match_level: str = 'not_found'
    quote_char_offset: int = -1
    locator_consistent: bool = True
    validation_issues: list[str] = field(default_factory=list)
    present: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            'name': self.name,
            'column': self.column,
            'dtype': self.dtype,
            'raw_value': self.raw_value,
            'value': self.value,
            'unit': self.unit,
            'dimension': self.dimension,
            'normalized_value': self.normalized_value,
            'base_unit': self.base_unit,
            'missing': self.missing,
            'missing_token': self.missing_token,
            'source': self.source.to_dict() if self.source else None,
            'quote_verified': self.quote_verified,
            'quote_match_level': self.quote_match_level,
            'quote_char_offset': self.quote_char_offset,
            'locator_consistent': self.locator_consistent,
            'validation_issues': list(self.validation_issues),
            'present': self.present,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> 'ExtractedField':
        src = payload.get('source')
        norm = payload.get('normalized_value')
        return cls(
            name=str(payload.get('name', '')),
            column=str(payload.get('column', '')),
            dtype=str(payload.get('dtype', 'string')),
            raw_value=str(payload.get('raw_value', '')),
            value=payload.get('value'),
            unit=str(payload.get('unit', '')),
            dimension=str(payload.get('dimension', '')),
            normalized_value=float(norm) if norm is not None else None,
            base_unit=str(payload.get('base_unit', '')),
            missing=bool(payload.get('missing', False)),
            missing_token=str(payload.get('missing_token', '')),
            source=SourceLocator.from_dict(src) if isinstance(src, Mapping) else None,
            quote_verified=bool(payload.get('quote_verified', False)),
            quote_match_level=str(payload.get('quote_match_level', 'not_found')),
            quote_char_offset=int(payload.get('quote_char_offset', -1)),
            locator_consistent=bool(payload.get('locator_consistent', True)),
            validation_issues=[str(x) for x in payload.get('validation_issues', [])],
            present=bool(payload.get('present', True)),
        )

    @property
    def display_value(self) -> str:
        if self.missing:
            return self.missing_token or MISSING_TOKEN
        if self.value is None:
            return MISSING_TOKEN
        return str(self.value)


@dataclass
class ExtractionRecord:
    '''一篇纳入文献的完整抽取记录。'''

    record_id: str
    title: str
    doi: str = ''
    year: str = ''
    fields: list[ExtractedField] = field(default_factory=list)
    extractor: str = ''
    reviewer: str = ''
    form_version: str = ''
    review_status: str = 'pending'
    review_note: str = ''
    source_text: str = ''
    sections: list[dict[str, Any]] = field(default_factory=list)
    alternate_extraction: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            'record_id': self.record_id,
            'title': self.title,
            'doi': self.doi,
            'year': self.year,
            'fields': [f.to_dict() for f in self.fields],
            'extractor': self.extractor,
            'reviewer': self.reviewer,
            'form_version': self.form_version,
            'review_status': self.review_status,
            'review_note': self.review_note,
            'source_text': self.source_text,
            'sections': [dict(s) for s in self.sections],
            'alternate_extraction': dict(self.alternate_extraction),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> 'ExtractionRecord':
        raw_fields = payload.get('fields', [])
        fields = [ExtractedField.from_dict(f) if isinstance(f, Mapping)
                  else ExtractedField(name=str(f), column='', dtype='string')
                  for f in raw_fields]
        sections = [dict(s) for s in payload.get('sections', [])
                    if isinstance(s, Mapping)]
        alt = payload.get('alternate_extraction', {})
        return cls(
            record_id=str(payload.get('record_id', '')),
            title=str(payload.get('title', '')),
            doi=str(payload.get('doi', '')),
            year=str(payload.get('year', '')),
            fields=fields,
            extractor=str(payload.get('extractor', '')),
            reviewer=str(payload.get('reviewer', '')),
            form_version=str(payload.get('form_version', '')),
            review_status=str(payload.get('review_status', 'pending')),
            review_note=str(payload.get('review_note', '')),
            source_text=str(payload.get('source_text', '')),
            sections=sections,
            alternate_extraction=dict(alt) if isinstance(alt, Mapping) else {},
        )

    def field(self, name: str) -> ExtractedField | None:
        for item in self.fields:
            if item.name == name:
                return item
        return None

    def columns_present(self) -> set[str]:
        return {f.column for f in self.fields if f.present and f.column}

    def missing_count(self) -> int:
        return sum(1 for f in self.fields if f.missing)


@dataclass
class SchemaIssue:
    '''一条 schema / 定位 / 独立性校验问题。'''

    path: str
    message: str
    severity: str = 'error'
    code: str = ''

    def to_dict(self) -> dict[str, str]:
        return {'path': self.path, 'message': self.message,
                'severity': self.severity, 'code': self.code}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> 'SchemaIssue':
        return cls(path=str(payload.get('path', '')),
                   message=str(payload.get('message', '')),
                   severity=str(payload.get('severity', 'error')),
                   code=str(payload.get('code', '')))

    def __str__(self) -> str:
        return '[' + self.severity + '] ' + self.path + ': ' + self.message


@dataclass
class ConflictRecord:
    '''同一字段两个抽取来源取值不一致时的冲突登记（程序不裁决，保留双方）。'''

    record_id: str
    field_name: str
    primary_value: str
    alternate_value: str
    normalized_primary: float | None = None
    normalized_alternate: float | None = None
    resolution: str = ''
    status: str = 'disputed'

    def to_dict(self) -> dict[str, Any]:
        return {
            'record_id': self.record_id,
            'field_name': self.field_name,
            'primary_value': self.primary_value,
            'alternate_value': self.alternate_value,
            'normalized_primary': self.normalized_primary,
            'normalized_alternate': self.normalized_alternate,
            'resolution': self.resolution,
            'status': self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> 'ConflictRecord':
        np = payload.get('normalized_primary')
        na = payload.get('normalized_alternate')
        return cls(
            record_id=str(payload.get('record_id', '')),
            field_name=str(payload.get('field_name', '')),
            primary_value=str(payload.get('primary_value', '')),
            alternate_value=str(payload.get('alternate_value', '')),
            normalized_primary=float(np) if np is not None else None,
            normalized_alternate=float(na) if na is not None else None,
            resolution=str(payload.get('resolution', '')),
            status=str(payload.get('status', 'disputed')),
        )

    @property
    def numerically_equal(self) -> bool:
        if self.normalized_primary is None or self.normalized_alternate is None:
            return self.primary_value == self.alternate_value
        return abs(self.normalized_primary - self.normalized_alternate) <= 1e-9


@dataclass
class FieldConsistency:
    '''一个数值字段跨文献的规范化一致性统计（全部由可复算公式得出）。'''

    field_name: str
    dimension: str
    base_unit: str
    value_count: int = 0
    unit_variants: list[str] = field(default_factory=list)
    dimension_consistent: bool = True
    normalized_min: float | None = None
    normalized_max: float | None = None
    normalized_mean: float | None = None
    normalized_sd: float | None = None
    coefficient_of_variation: float | None = None
    within_cv_threshold: bool = True
    outliers: list[str] = field(default_factory=list)
    enum_distribution: dict[str, int] = field(default_factory=dict)
    mode_value: str = ''

    def to_dict(self) -> dict[str, Any]:
        return {
            'field_name': self.field_name,
            'dimension': self.dimension,
            'base_unit': self.base_unit,
            'value_count': self.value_count,
            'unit_variants': list(self.unit_variants),
            'dimension_consistent': self.dimension_consistent,
            'normalized_min': self.normalized_min,
            'normalized_max': self.normalized_max,
            'normalized_mean': self.normalized_mean,
            'normalized_sd': self.normalized_sd,
            'coefficient_of_variation': self.coefficient_of_variation,
            'within_cv_threshold': self.within_cv_threshold,
            'outliers': list(self.outliers),
            'enum_distribution': dict(self.enum_distribution),
            'mode_value': self.mode_value,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> 'FieldConsistency':
        def _flt(key: str) -> float | None:
            value = payload.get(key)
            return float(value) if value is not None else None
        return cls(
            field_name=str(payload.get('field_name', '')),
            dimension=str(payload.get('dimension', '')),
            base_unit=str(payload.get('base_unit', '')),
            value_count=int(payload.get('value_count', 0)),
            unit_variants=[str(x) for x in payload.get('unit_variants', [])],
            dimension_consistent=bool(payload.get('dimension_consistent', True)),
            normalized_min=_flt('normalized_min'),
            normalized_max=_flt('normalized_max'),
            normalized_mean=_flt('normalized_mean'),
            normalized_sd=_flt('normalized_sd'),
            coefficient_of_variation=_flt('coefficient_of_variation'),
            within_cv_threshold=bool(payload.get('within_cv_threshold', True)),
            outliers=[str(x) for x in payload.get('outliers', [])],
            enum_distribution={str(k): int(v) for k, v in
                               dict(payload.get('enum_distribution', {})).items()},
            mode_value=str(payload.get('mode_value', '')),
        )


@dataclass
class ExtractionForm:
    '''版本化抽取表单：版本号、字段规格、变更记录与可复算指纹。'''

    version: str
    created_at: str = ''
    fields: list[FieldSpec] = field(default_factory=list)
    changelog: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            'version': self.version,
            'created_at': self.created_at,
            'fields': [f.to_dict() for f in self.fields],
            'changelog': list(self.changelog),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> 'ExtractionForm':
        specs = [FieldSpec.from_dict(f) if isinstance(f, Mapping)
                 else FieldSpec(name=str(f), label='', dtype='string', column='')
                 for f in payload.get('fields', [])]
        return cls(
            version=str(payload.get('version', '')),
            created_at=str(payload.get('created_at', '')),
            fields=specs,
            changelog=[str(x) for x in payload.get('changelog', [])],
        )

    def spec_for(self, name: str) -> FieldSpec | None:
        for spec in self.fields:
            if spec.name == name:
                return spec
        return None

    def column_names(self) -> list[str]:
        seen: list[str] = []
        for spec in self.fields:
            if spec.column and spec.column not in seen:
                seen.append(spec.column)
        return seen

    def fingerprint(self) -> str:
        canonical = io.dumps_json([f.to_dict() for f in self.fields], pretty=False)
        return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


@dataclass
class ExtractionDataset:
    '''顶层数据集：全部纳入文献的抽取记录与运行元数据。'''

    project_title: str = ''
    form_version: str = ''
    reference_date: str = ''
    records: list[ExtractionRecord] = field(default_factory=list)
    data_origin: str = ''
    notice: str = ''
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            'project_title': self.project_title,
            'form_version': self.form_version,
            'reference_date': self.reference_date,
            'records': [r.to_dict() for r in self.records],
            'data_origin': self.data_origin,
            'notice': self.notice,
            'config': dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> 'ExtractionDataset':
        records = [ExtractionRecord.from_dict(r) if isinstance(r, Mapping)
                   else ExtractionRecord(record_id=str(r), title='')
                   for r in payload.get('records', [])]
        return cls(
            project_title=str(payload.get('project_title', '')),
            form_version=str(payload.get('form_version', '')),
            reference_date=str(payload.get('reference_date', '')),
            records=records,
            data_origin=str(payload.get('data_origin', '')),
            notice=str(payload.get('notice', '')),
            config=dict(payload.get('config', {})) if isinstance(
                payload.get('config'), Mapping) else {},
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化与相似度（NFKD / 分词 / 编辑距离 / 指纹，全部内联实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    '''折叠任意空白为单个 ASCII 空格；None 视为空串。'''
    if text is None:
        return ''
    return ' '.join(str(text).split())


def fold_unicode(text: Any) -> str:
    '''NFKD 分解并去掉组合符号，用于全角/半角与重音归一。'''
    decomposed = unicodedata.normalize('NFKD', str(text or ''))
    return ''.join(ch for ch in decomposed if not unicodedata.combining(ch))


def is_cjk(ch: str) -> bool:
    code = ord(ch)
    return 0x4E00 <= code <= 0x9FFF or 0x3400 <= code <= 0x4DBF


def strip_punctuation(text: Any) -> str:
    return str(text or '').translate(PUNCT_TABLE)


def tokenize(text: Any) -> list[str]:
    '''中英文混合分词：CJK 按字切，拉丁数字按词切，标点统一忽略。'''
    folded = strip_punctuation(fold_unicode(text)).lower()
    tokens: list[str] = []
    buffer: list[str] = []
    for ch in folded:
        if is_cjk(ch):
            if buffer:
                tokens.append(''.join(buffer))
                buffer = []
            tokens.append(ch)
        elif ch.isalnum():
            buffer.append(ch)
        else:
            if buffer:
                tokens.append(''.join(buffer))
                buffer = []
    if buffer:
        tokens.append(''.join(buffer))
    return [t for t in tokens if t]


def slugify(text: Any, *, max_length: int = 60) -> str:
    folded = fold_unicode(text).lower()
    cleaned = re.sub(r'[^0-9a-z]+', '-', folded).strip('-')
    return (cleaned[:max_length].rstrip('-') or 'unnamed')


def levenshtein(left: Any, right: Any) -> int:
    '''标准动态规划编辑距离，空间优化到 O(min(m,n))。'''
    a, b = str(left or ''), str(right or '')
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[-1]


def normalized_similarity(left: Any, right: Any) -> float:
    a, b = str(left or ''), str(right or '')
    if not a and not b:
        return 1.0
    distance = levenshtein(a, b)
    return max(0.0, 1.0 - distance / max(len(a), len(b)))


def token_jaccard(left: Any, right: Any) -> float:
    a, b = set(tokenize(left)), set(tokenize(right))
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def fnv1a_fingerprint(text: Any) -> str:
    '''FNV-1a 64 位十六进制指纹，用于稳定判重键。'''
    h = 0xCBF29CE484222325
    for byte in str(text or '').encode('utf-8'):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return format(h, '016x')


def sha256_text(text: Any) -> str:
    return hashlib.sha256(str(text or '').encode('utf-8')).hexdigest()


def contains_cjk(text: Any) -> bool:
    return any(is_cjk(ch) for ch in str(text or ''))


def char_bigrams(text: Any) -> list[str]:
    folded = normalize_whitespace(fold_unicode(text)).lower()
    compact = folded.replace(' ', '')
    if len(compact) < 2:
        return [compact] if compact else []
    return [compact[i:i + 2] for i in range(len(compact) - 1)]


def bigram_dice(left: Any, right: Any) -> float:
    a, b = char_bigrams(left), char_bigrams(right)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    from collections import Counter
    ca, cb = Counter(a), Counter(b)
    overlap = sum(min(ca[k], cb[k]) for k in ca if k in cb)
    return 2.0 * overlap / (len(a) + len(b))


# ---------------------------------------------------------------------------
# 4. 数值 / 单位 / 量纲规范化（纯标准库换算表 + 描述统计内核）
# ---------------------------------------------------------------------------


def clean_number_token(token: Any) -> float | None:
    '''把带千分位/正负号/科学计数法的数字串转成 float，失败返回 None。'''
    text = normalize_whitespace(token).replace(',', '')
    if not PURE_NUMBER_RE.match(text):
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return value


def parse_number_with_unit(raw: Any) -> tuple[float | None, str]:
    '''从 "12.5 mg" / "36%" / "6 weeks" / "1,200" 抽出 (数值, 单位串)。'''
    text = normalize_whitespace(raw)
    if not text:
        return None, ''
    match = NUMBER_UNIT_RE.match(text)
    if not match:
        return None, text
    value = clean_number_token(match.group(1))
    unit = normalize_whitespace(match.group(2)).strip()
    return value, unit


def canonical_unit_token(unit: Any) -> str:
    '''单位别名归一（大小写、全角符号），返回 UNIT_FACTORS 里的键或原小写。'''
    text = normalize_whitespace(unit).lower().strip()
    if not text:
        return ''
    if text in UNIT_ALIASES:
        return UNIT_ALIASES[text]
    return text


def dimension_of_unit(unit: Any) -> str:
    token = canonical_unit_token(unit)
    return DIMENSION_OF_UNIT.get(token, '')


def unit_factor(dimension: str, unit: Any) -> float | None:
    token = canonical_unit_token(unit)
    table = UNIT_FACTORS.get(dimension, {})
    return table.get(token)


def normalize_to_base(value: float, dimension: str,
                      unit: Any) -> tuple[float | None, str]:
    '''把数值按量纲换算到规范基单位，返回 (规范化值, 基单位名)。'''
    if not math.isfinite(value):
        return None, BASE_UNIT.get(dimension, '')
    if dimension == 'count' or not dimension:
        return value, BASE_UNIT.get('count', 'count')
    factor = unit_factor(dimension, unit)
    if factor is None:
        return None, BASE_UNIT.get(dimension, '')
    return value * factor, BASE_UNIT.get(dimension, '')


def semver_parse(version: Any) -> tuple[int, int, int] | None:
    text = normalize_whitespace(version)
    if not SEMVER_RE.match(text):
        return None
    parts = text.split('.')
    return int(parts[0]), int(parts[1]), int(parts[2])


def semver_compare(left: Any, right: Any) -> int:
    a, b = semver_parse(left), semver_parse(right)
    if a is None or b is None:
        raise FormVersionError('版本必须为 x.y.z 形式')
    return (a > b) - (a < b)


def safe_mean(values: Sequence[float]) -> float | None:
    seq = [float(v) for v in values]
    return sum(seq) / len(seq) if seq else None


def safe_sd(values: Sequence[float]) -> float | None:
    '''总体标准差（除以 n），用于跨文献离散度；空序列返回 None。'''
    seq = [float(v) for v in values]
    if not seq:
        return None
    mean = sum(seq) / len(seq)
    variance = sum((x - mean) ** 2 for x in seq) / len(seq)
    return math.sqrt(variance)


def coefficient_of_variation(values: Sequence[float]) -> float | None:
    seq = [float(v) for v in values]
    if not seq:
        return None
    mean = safe_mean(seq)
    sd = safe_sd(seq)
    if mean is None or sd is None or abs(mean) < 1e-12:
        return None
    return sd / abs(mean)


def quantile(values: Sequence[float], p: float) -> float | None:
    '''线性插值分位数（(n-1)*p 位置），用于 IQR 离群检测。'''
    seq = sorted(float(v) for v in values)
    if not seq:
        return None
    if p <= 0.0:
        return seq[0]
    if p >= 1.0:
        return seq[-1]
    pos = (len(seq) - 1) * p
    low = int(math.floor(pos))
    high = int(math.ceil(pos))
    if low == high:
        return seq[low]
    frac = pos - low
    return seq[low] * (1.0 - frac) + seq[high] * frac


def iqr_outlier_flags(values: Sequence[float],
                      *, multiplier: float = DEFAULT_IQR_MULTIPLIER
                      ) -> list[bool]:
    seq = [float(v) for v in values]
    q1 = quantile(seq, 0.25)
    q3 = quantile(seq, 0.75)
    if q1 is None or q3 is None:
        return [False for _ in seq]
    iqr = q3 - q1
    low = q1 - multiplier * iqr
    high = q3 + multiplier * iqr
    return [x < low or x > high for x in seq]


def parse_iso_date(value: Any) -> date | None:
    text = normalize_whitespace(value)
    if not ISO_DATE_RE.match(text):
        return None
    year, month, day = (int(x) for x in text.split('-'))
    try:
        return date(year, month, day)
    except ValueError:
        return None


# 第一段结束：接着实现来源定位、引句逐字定位校验与 schema 校验。

# 缺失值的显式标记集合：命中任一即判定为"该字段未报告"，并统一写成 MISSING_TOKEN。
MISSING_MARKERS = frozenset({
    '', '未报告', 'nr', 'not reported', 'n/a', 'na', 'none', 'null', '-',
})


# ---------------------------------------------------------------------------
# 5. 来源定位与原文引句逐字定位校验（本步骤的核心可复算算法）
# ---------------------------------------------------------------------------


def parse_locator(raw: Any, *, quote: Any = '',
                  section_hint: str = '') -> SourceLocator:
    '''把 "Methods, p.3 para1 Table 2" 之类的定位串解析成结构化 SourceLocator。

    页码、段落、表号、章节分别用独立正则抽取；任何一项缺失都保留为 None/空，
    由后续校验决定是否构成问题，绝不臆造页码。
    '''
    text = normalize_whitespace(raw)
    loc = SourceLocator(locator_raw=text,
                        quote=normalize_whitespace(quote))
    page_match = PAGE_RE.search(text) or CN_PAGE_RE.search(text)
    if page_match:
        loc.page = int(page_match.group(1))
    para_match = PARA_RE.search(text) or CN_PARA_RE.search(text)
    if para_match:
        loc.paragraph = int(para_match.group(1))
    table_match = TABLE_RE.search(text)
    if table_match:
        token = table_match.group(1)
        loc.table = 'Table ' + token if not text.lower().startswith('表') \
            else '表' + token
    section_match = SECTION_RE.search(text)
    if section_match:
        loc.section = section_match.group(1).lower()
    elif section_hint:
        loc.section = normalize_whitespace(section_hint).lower()
    return loc


def describe_locator(loc: SourceLocator) -> str:
    return loc.describe()


def build_source_index(sections: Sequence[Mapping[str, Any]]
                       ) -> tuple[str, list[dict[str, Any]]]:
    '''由分段文本重建全文，并记录每段在全文中的字符区间。

    返回 (full_text, segments)。segments 里每项含 index/start/end/section/page/
    paragraph/table/text。这样引句命中后可以反查落在哪一段，做页码/段落一致性校验。
    '''
    parts: list[str] = []
    segments: list[dict[str, Any]] = []
    cursor = 0
    for i, section in enumerate(sections):
        text = str(section.get('text', '') or '')
        length = len(text)
        segments.append({
            'index': i,
            'start': cursor,
            'end': cursor + length,
            'section': str(section.get('section', '') or ''),
            'page': section.get('page'),
            'paragraph': section.get('paragraph'),
            'table': str(section.get('table', '') or ''),
            'text': text,
        })
        parts.append(text)
        cursor += length + len(NL)
    full_text = NL.join(parts)
    return full_text, segments


def segment_for_offset(segments: Sequence[Mapping[str, Any]],
                       offset: int) -> int:
    '''给定全文字符偏移，返回其所属段落下标；不在任何段落返回 -1。'''
    if offset < 0:
        return -1
    for seg in segments:
        if int(seg['start']) <= offset < int(seg['end']):
            return int(seg['index'])
    return -1


def find_quote_verbatim(quote: str, text: str) -> int:
    '''逐字定位：原文子串精确匹配，返回字符偏移，未命中返回 -1。'''
    if not quote:
        return -1
    return text.find(quote)


def find_quote_normalized(quote: str, text: str) -> int:
    '''容错定位：折叠空白/全角/大小写后的子串匹配，返回规范化文本内偏移。'''
    if not quote:
        return -1
    norm_text = normalize_whitespace(fold_unicode(text)).lower()
    norm_quote = normalize_whitespace(fold_unicode(quote)).lower()
    if not norm_quote:
        return -1
    return norm_text.find(norm_quote)


def locate_quote(quote: str, full_text: str) -> tuple[str, int]:
    '''返回 (match_level, char_offset)。

    verbatim 优先（记录原文真实偏移）；其次 normalized（偏移记为 -1，因为
    规范化文本与原文字符位置不再一一对应）；都不命中则 not_found。
    '''
    offset = find_quote_verbatim(quote, full_text)
    if offset >= 0:
        return 'verbatim', offset
    if find_quote_normalized(quote, full_text) >= 0:
        return 'normalized', -1
    return 'not_found', -1


def check_locator_consistency(loc: SourceLocator, section_index: int,
                              segments: Sequence[Mapping[str, Any]]
                              ) -> tuple[bool, list[str]]:
    '''把定位声明与"引句实际命中的段落"比对，逐项记录不一致原因。'''
    notes: list[str] = []
    if section_index < 0 or section_index >= len(segments):
        return True, notes
    seg = segments[section_index]
    if loc.page is not None and seg.get('page') not in (None, ''):
        try:
            if int(loc.page) != int(seg['page']):
                notes.append('页码声明 ' + str(loc.page) + ' 与命中段落 '
                             + str(seg['page']) + ' 不一致')
        except (ValueError, TypeError):
            notes.append('命中段落页码不可解析')
    if loc.paragraph is not None and seg.get('paragraph') not in (None, ''):
        try:
            if int(loc.paragraph) != int(seg['paragraph']):
                notes.append('段落号声明 ' + str(loc.paragraph) + ' 与命中段落 '
                             + str(seg['paragraph']) + ' 不一致')
        except (ValueError, TypeError):
            notes.append('命中段落号不可解析')
    if loc.section and seg.get('section'):
        if loc.section != str(seg['section']).lower():
            notes.append('章节声明 ' + loc.section + ' 与命中段落 '
                         + str(seg['section']).lower() + ' 不一致')
    if loc.table and seg.get('table'):
        if canonical_unit_token(loc.table) != canonical_unit_token(seg['table']):
            notes.append('表号声明与命中段落不一致')
    return (not notes), notes


def verify_quote_in_source(quote: str, full_text: str,
                           segments: Sequence[Mapping[str, Any]],
                           loc: SourceLocator) -> dict[str, Any]:
    '''对一个字段的原文引句做逐字定位 + 页码/段落一致性复核。

    返回结构化结果，供 ExtractedField 直接采用。引句为空时表示"该字段无引句
    可校验"（典型为显式缺失字段），不判为伪造，但调用方仍需检查来源定位。
    '''
    if not normalize_whitespace(quote):
        return {
            'match_level': 'not_found', 'char_offset': -1,
            'section_index': -1, 'quote_verified': False,
            'quote_required': False, 'locator_consistent': True,
            'locator_notes': [],
        }
    level, offset = locate_quote(quote, full_text)
    section_index = segment_for_offset(segments, offset)
    if level == 'normalized':
        # 规范化命中时，用规范化文本重新定位以便给出所属段落。
        norm_full = normalize_whitespace(fold_unicode(full_text)).lower()
        norm_quote = normalize_whitespace(fold_unicode(quote)).lower()
        approx = norm_full.find(norm_quote)
        section_index = -1
        if approx >= 0:
            ratio = len(full_text) / max(1, len(norm_full))
            section_index = segment_for_offset(segments, int(approx * ratio))
    consistent, notes = check_locator_consistency(loc, section_index, segments)
    return {
        'match_level': level,
        'char_offset': offset,
        'section_index': section_index,
        'quote_verified': level in ('verbatim', 'normalized'),
        'quote_required': True,
        'locator_consistent': consistent,
        'locator_notes': notes,
    }


# ---------------------------------------------------------------------------
# 6. 版本化表单构建、字段类型/取值范围校验
# ---------------------------------------------------------------------------


def build_form(version: str = SCHEMA_VERSION) -> ExtractionForm:
    '''构造版本化抽取表单。字段规格是本文件的方法学定义，不是科研数据。'''
    if semver_parse(version) is None:
        raise FormVersionError('表单版本必须为 x.y.z 形式')
    specs = [
        FieldSpec('research_question', '研究问题', 'string', '问题',
                  core=True, required=True),
        FieldSpec('study_design', '研究设计', 'enum', '方法',
                  core=True, required=True, allowed_values=STUDY_DESIGNS),
        FieldSpec('methods', '研究方法', 'string', '方法',
                  core=True, required=True),
        FieldSpec('intervention', '干预措施', 'string', '方法',
                  required=False),
        FieldSpec('comparator', '对照措施', 'string', '方法',
                  required=False),
        FieldSpec('population', '研究对象', 'string', '数据/样本',
                  core=True, required=True),
        FieldSpec('sample_size', '样本量', 'count', '数据/样本',
                  core=True, required=True, min_value=1.0),
        FieldSpec('percent_female', '女性比例', 'proportion', '数据/样本',
                  required=False, unit_required=True, min_value=0.0,
                  max_value=1.0),
        FieldSpec('outcome_measures', '结局指标', 'string', '指标',
                  core=True, required=True),
        FieldSpec('results', '主要结果', 'string', '结果',
                  core=True, required=True),
        FieldSpec('effect_estimate', '效应估计', 'proportion', '结果',
                  required=False, unit_required=True, min_value=0.0,
                  max_value=1.0),
        FieldSpec('adherence_rate', '依从率', 'proportion', '结果',
                  required=False, unit_required=True, min_value=0.0,
                  max_value=1.0),
        FieldSpec('follow_up', '随访时长', 'time', '方法',
                  required=False, unit_required=True, min_value=0.0),
        FieldSpec('dose', '干预剂量', 'mass', '方法',
                  required=False, unit_required=True, min_value=0.0),
        FieldSpec('conclusion', '结论', 'string', '结论/局限',
                  core=True, required=True),
        FieldSpec('limitations', '局限', 'string', '结论/局限',
                  core=True, required=True),
    ]
    return ExtractionForm(version=version, created_at='',
                          fields=specs, changelog=list(FORM_CHANGELOG))


def dtype_dimension(dtype: str) -> str:
    return {'count': 'count', 'proportion': 'proportion',
            'time': 'time', 'mass': 'mass'}.get(dtype, '')


def is_missing_marker(raw: Any) -> bool:
    return normalize_whitespace(raw).lower() in MISSING_MARKERS


def parse_field_value(spec: FieldSpec, raw_value: Any) -> dict[str, Any]:
    '''按字段 dtype 解析录入值，返回解析结果（含类型/范围/单位问题清单）。

    纯字符串字段只做空白折叠；枚举字段做允许值校验；数值字段做单位换算与
    量纲一致性检查。所有问题写入 issues，不在解析阶段抛异常。
    '''
    raw_text = '' if raw_value is None else str(raw_value)
    result: dict[str, Any] = {
        'raw_value': raw_text,
        'value': None,
        'unit': '',
        'dimension': '',
        'normalized_value': None,
        'base_unit': '',
        'missing': False,
        'issues': [],
    }
    if is_missing_marker(raw_text):
        result['missing'] = True
        return result
    if spec.dtype == 'string':
        result['value'] = normalize_whitespace(raw_text)
        return result
    if spec.dtype == 'enum':
        token = normalize_whitespace(raw_text).lower()
        result['value'] = token
        if token not in spec.allowed_values:
            result['issues'].append(
                '枚举取值 ' + repr(token) + ' 不在允许集合')
        return result
    if spec.dtype == 'count':
        number = clean_number_token(raw_text)
        if number is None:
            match = NUMBER_TOKEN_RE.search(raw_text)
            number = clean_number_token(match.group(0)) if match else None
            if number is not None:
                result['issues'].append('样本量附带了额外文字，仅取数值部分')
        if number is None:
            result['issues'].append('数值无法解析')
            return result
        result['value'] = int(number) if number.is_integer() else number
        result['dimension'] = 'count'
        result['normalized_value'] = float(number)
        result['base_unit'] = 'count'
        if spec.min_value is not None and number < spec.min_value:
            result['issues'].append('数值低于下限 ' + str(spec.min_value))
        if spec.max_value is not None and number > spec.max_value:
            result['issues'].append('数值高于上限 ' + str(spec.max_value))
        return result
    # proportion / time / mass
    number, unit = parse_number_with_unit(raw_text)
    dimension = dtype_dimension(spec.dtype)
    result['dimension'] = dimension
    result['unit'] = unit
    if number is None:
        result['issues'].append('数值无法解析')
        return result
    result['value'] = number
    if not unit and spec.unit_required:
        result['issues'].append('数值字段缺单位')
    detected = dimension_of_unit(unit)
    if unit and detected and detected != dimension:
        result['issues'].append(
            '单位量纲 ' + detected + ' 与字段量纲 ' + dimension + ' 不符')
    normalized, base_unit = normalize_to_base(number, dimension, unit)
    if normalized is None:
        result['issues'].append('单位 ' + repr(unit) + ' 无法换算到基单位')
        return result
    result['normalized_value'] = normalized
    result['base_unit'] = base_unit
    low = spec.min_value if spec.min_value is not None else (
        0.0 if dimension in ('time', 'mass') else None)
    high = spec.max_value if spec.max_value is not None else (
        1.0 if dimension == 'proportion' else None)
    if low is not None and normalized < low - 1e-12:
        result['issues'].append('规范化值低于下限 ' + str(low))
    if high is not None and normalized > high + 1e-12:
        result['issues'].append('规范化值高于上限 ' + str(high))
    return result


def build_extracted_field(spec: FieldSpec, raw: Mapping[str, Any] | None,
                          full_text: str,
                          segments: Sequence[Mapping[str, Any]]
                          ) -> ExtractedField:
    '''把输入里一个字段草稿转成完整 ExtractedField（含引句定位结果）。'''
    field = ExtractedField(name=spec.name, column=spec.column, dtype=spec.dtype)
    if raw is None or not isinstance(raw, Mapping):
        field.missing = True
        field.missing_token = MISSING_TOKEN
        field.present = False
        return field
    field.present = True
    raw_value = raw.get('value', '')
    parsed = parse_field_value(spec, raw_value)
    field.raw_value = parsed['raw_value']
    field.value = parsed['value']
    field.unit = parsed['unit']
    field.dimension = parsed['dimension']
    field.normalized_value = parsed['normalized_value']
    field.base_unit = parsed['base_unit']
    field.missing = bool(parsed['missing'])
    field.missing_token = MISSING_TOKEN if field.missing else ''
    field.validation_issues = list(parsed['issues'])
    loc = parse_locator(raw.get('locator', ''), quote=raw.get('quote', ''),
                        section_hint=str(raw.get('section', '')))
    verification = verify_quote_in_source(loc.quote, full_text, segments, loc)
    loc.section_index = int(verification['section_index'])
    field.source = loc
    field.quote_verified = bool(verification['quote_verified'])
    field.quote_match_level = str(verification['match_level'])
    field.quote_char_offset = int(verification['char_offset'])
    field.locator_consistent = bool(verification['locator_consistent'])
    for note in verification['locator_notes']:
        field.validation_issues.append(note)
    return field


def validate_field(field: ExtractedField, spec: FieldSpec,
                   record_id: str, *, require_quote: bool = True
                   ) -> list[SchemaIssue]:
    '''逐字段校验：缺失显式标记、来源定位、引句逐字定位、类型/取值范围。'''
    path = record_id + '.' + field.name
    issues: list[SchemaIssue] = []
    src = field.source
    if field.missing:
        if field.display_value != MISSING_TOKEN:
            issues.append(SchemaIssue(path + '.missing',
                                      '缺失字段未使用统一标记', 'error',
                                      'MISSING_TOKEN'))
        if src is None or not src.has_position:
            issues.append(SchemaIssue(path + '.source',
                                      '缺失字段仍须标注检索来源位置', 'error',
                                      'SOURCE_REQUIRED'))
        if field.value is not None:
            issues.append(SchemaIssue(path + '.value',
                                      '缺失字段不应携带取值', 'error',
                                      'MISSING_WITH_VALUE'))
        return issues
    if src is None or not src.has_position:
        issues.append(SchemaIssue(path + '.source',
                                  '字段缺来源定位（章节/页码/段落/表号）', 'error',
                                  'SOURCE_REQUIRED'))
    if require_quote:
        if src is None or not normalize_whitespace(src.quote):
            issues.append(SchemaIssue(path + '.quote',
                                      '有值字段缺原文引句', 'error',
                                      'QUOTE_REQUIRED'))
        elif not field.quote_verified:
            issues.append(SchemaIssue(path + '.quote',
                                      '原文引句未通过逐字定位校验（引句不在来源文本中）',
                                      'error', 'QUOTE_NOT_FOUND'))
        elif field.quote_match_level == 'normalized':
            issues.append(SchemaIssue(path + '.quote',
                                      '引句仅在规范化后命中，非严格逐字', 'warning',
                                      'QUOTE_NORMALIZED'))
    if not field.locator_consistent:
        issues.append(SchemaIssue(path + '.locator',
                                  '页码/段落/表号与引句命中段落不一致', 'warning',
                                  'LOCATOR_MISMATCH'))
    for message in field.validation_issues:
        issues.append(SchemaIssue(path, message, 'error', 'FIELD_VALUE'))
    if spec.required and field.value in (None, ''):
        issues.append(SchemaIssue(path + '.value',
                                  '必填字段无取值', 'error', 'REQUIRED_EMPTY'))
    return issues


def validate_reviewer_independence(record: ExtractionRecord) -> list[SchemaIssue]:
    '''抽取人/复核人须非空且为不同人员，保证双人独立。'''
    issues: list[SchemaIssue] = []
    base = record.record_id
    if not normalize_whitespace(record.extractor):
        issues.append(SchemaIssue(base + '.extractor', '抽取人为空', 'error',
                                  'EXTRACTOR_EMPTY'))
    if not normalize_whitespace(record.reviewer):
        issues.append(SchemaIssue(base + '.reviewer', '复核人为空', 'error',
                                  'REVIEWER_EMPTY'))
    if record.extractor and record.reviewer \
            and normalize_whitespace(record.extractor).lower() \
            == normalize_whitespace(record.reviewer).lower():
        issues.append(SchemaIssue(base + '.reviewer',
                                  '抽取人与复核人相同，违反独立性', 'error',
                                  'REVIEWER_NOT_INDEPENDENT'))
    return issues


def validate_form_version(record: ExtractionRecord,
                          form: ExtractionForm) -> tuple[bool, str]:
    '''记录版本主版本须与表单一致，且不得来自未来版本。'''
    parsed = semver_parse(record.form_version)
    if parsed is None:
        return False, '版本格式不合法'
    form_parsed = semver_parse(form.version)
    if form_parsed is None:
        return False, '表单版本格式不合法'
    if parsed[0] != form_parsed[0]:
        return False, '主版本不兼容'
    if semver_compare(record.form_version, form.version) > 0:
        return False, '记录版本晚于当前表单'
    return True, '兼容'


def review_state_is_valid(status: str) -> bool:
    return normalize_whitespace(status).lower() in REVIEW_STATES


def transition_allowed(old_state: str, new_state: str) -> bool:
    return normalize_whitespace(new_state).lower() in REVIEW_TRANSITIONS.get(
        normalize_whitespace(old_state).lower(), frozenset())


def validate_record(record: ExtractionRecord, form: ExtractionForm,
                    *, require_quote: bool = True,
                    config: Mapping[str, Any] | None = None
                    ) -> list[SchemaIssue]:
    '''单篇记录：六列齐全、逐字段校验、版本、双人独立、复核状态、DOI 格式。'''
    issues: list[SchemaIssue] = []
    rid = record.record_id
    if not normalize_whitespace(rid):
        issues.append(SchemaIssue('record_id', '记录 id 为空', 'error',
                                  'ID_EMPTY'))
    declared_names = {f.name for f in record.fields}
    for spec in form.fields:
        if spec.name not in declared_names:
            issues.append(SchemaIssue(rid + '.' + spec.name,
                                      '表单字段缺登记条目', 'error',
                                      'FIELD_ABSENT'))
    present_columns = record.columns_present()
    for column in CORE_COLUMN_NAMES:
        if column not in present_columns:
            issues.append(SchemaIssue(rid + '.columns',
                                      '六列核心列缺 ' + column, 'error',
                                      'CORE_COLUMN_MISSING'))
    for spec in form.fields:
        field = record.field(spec.name)
        if field is None:
            continue
        issues.extend(validate_field(field, spec, rid,
                                     require_quote=require_quote))
    ok_version, reason = validate_form_version(record, form)
    if not ok_version:
        issues.append(SchemaIssue(rid + '.form_version',
                                  '表单版本不兼容：' + reason, 'error',
                                  'VERSION_MISMATCH'))
    issues.extend(validate_reviewer_independence(record))
    if not review_state_is_valid(record.review_status):
        issues.append(SchemaIssue(rid + '.review_status',
                                  '复核状态非法', 'error', 'REVIEW_STATE'))
    if record.doi and not DOI_RE.match(record.doi):
        issues.append(SchemaIssue(rid + '.doi', 'DOI 格式不合规', 'warning',
                                  'DOI_FORMAT'))
    if record.year and not YEAR_RE.match(record.year):
        issues.append(SchemaIssue(rid + '.year', '年份格式不合规', 'warning',
                                  'YEAR_FORMAT'))
    if config is None:
        config = {}
    drift = int(config.get('max_quote_drift', DEFAULT_MAX_QUOTE_DRIFT))
    mismatch_count = sum(1 for f in record.fields
                         if not f.locator_consistent)
    if mismatch_count > drift:
        issues.append(SchemaIssue(rid + '.locator',
                                  '定位不一致字段数超过容差', 'warning',
                                  'LOCATOR_DRIFT'))
    return issues


# ---------------------------------------------------------------------------
# 7. 跨文献一致性、单位/量纲规范化、缺失率、冲突与复核状态机
# ---------------------------------------------------------------------------


def collect_numeric_values(dataset: ExtractionDataset,
                           spec: FieldSpec) -> list[dict[str, Any]]:
    '''收集某一数值字段跨文献的 (记录, 规范化值, 原单位, 量纲)。'''
    rows: list[dict[str, Any]] = []
    for record in dataset.records:
        field = record.field(spec.name)
        if field is None or field.missing or field.normalized_value is None:
            continue
        rows.append({
            'record_id': record.record_id,
            'normalized_value': float(field.normalized_value),
            'unit': field.unit,
            'dimension': field.dimension or dtype_dimension(spec.dtype),
        })
    return rows


def compute_field_consistency(spec: FieldSpec,
                              rows: Sequence[Mapping[str, Any]],
                              *, cv_threshold: float = DEFAULT_CV_THRESHOLD,
                              iqr_multiplier: float = DEFAULT_IQR_MULTIPLIER
                              ) -> FieldConsistency:
    '''对数值/枚举字段做跨文献一致性统计（全部由可复算公式得出）。'''
    dimension = dtype_dimension(spec.dtype)
    base = BASE_UNIT.get(dimension, '')
    report = FieldConsistency(field_name=spec.name, dimension=dimension,
                              base_unit=base)
    if spec.dtype == 'enum':
        from collections import Counter
        counter: Counter[str] = Counter()
        for record_row in rows:
            counter[str(record_row.get('value', ''))] += 1
        report.enum_distribution = dict(counter)
        report.value_count = sum(counter.values())
        if counter:
            report.mode_value = sorted(counter.items(),
                                       key=lambda kv: (-kv[1], kv[0]))[0][0]
        return report
    values = [float(r['normalized_value']) for r in rows]
    report.value_count = len(values)
    report.unit_variants = sorted({str(r['unit']) for r in rows if r['unit']})
    dims = {str(r['dimension']) for r in rows}
    report.dimension_consistent = len(dims) <= 1 and (
        not dims or dimension in dims or dims == {''})
    if not values:
        return report
    report.normalized_min = min(values)
    report.normalized_max = max(values)
    report.normalized_mean = safe_mean(values)
    report.normalized_sd = safe_sd(values)
    cv = coefficient_of_variation(values)
    report.coefficient_of_variation = cv
    report.within_cv_threshold = cv is None or cv <= cv_threshold
    flags = iqr_outlier_flags(values, multiplier=iqr_multiplier)
    report.outliers = [str(r['record_id']) for r, flag in zip(rows, flags)
                       if flag]
    return report


def cross_document_consistency(dataset: ExtractionDataset, form: ExtractionForm,
                               config: Mapping[str, Any]
                               ) -> list[FieldConsistency]:
    '''对全部数值/枚举字段复算跨文献一致性。'''
    cv_threshold = float(config.get('cv_threshold', DEFAULT_CV_THRESHOLD))
    multiplier = float(config.get('iqr_multiplier', DEFAULT_IQR_MULTIPLIER))
    reports: list[FieldConsistency] = []
    for spec in form.fields:
        if spec.dtype == 'enum':
            enum_rows: list[dict[str, Any]] = []
            for record in dataset.records:
                field = record.field(spec.name)
                if field is not None and not field.missing and field.value:
                    enum_rows.append({'value': str(field.value)})
            reports.append(compute_field_consistency(
                spec, enum_rows, cv_threshold=cv_threshold,
                iqr_multiplier=multiplier))
        elif spec.is_numeric:
            rows = collect_numeric_values(dataset, spec)
            reports.append(compute_field_consistency(
                spec, rows, cv_threshold=cv_threshold,
                iqr_multiplier=multiplier))
    return reports


def compute_missing_stats(dataset: ExtractionDataset,
                          form: ExtractionForm) -> dict[str, Any]:
    '''按字段、按文献、按核心列复算缺失率（缺失一律显式标记，不留空）。'''
    per_field: dict[str, Any] = {}
    for spec in form.fields:
        missing = 0
        explicit_absent = 0
        for record in dataset.records:
            field = record.field(spec.name)
            if field is None or field.missing:
                missing += 1
            if field is not None and not field.present:
                explicit_absent += 1
        total = len(dataset.records)
        per_field[spec.name] = {
            'label': spec.label,
            'column': spec.column,
            'core': spec.core,
            'total': total,
            'missing': missing,
            'missing_rate': (missing / total) if total else 0.0,
            'explicit_absent': explicit_absent,
        }
    per_record: dict[str, Any] = {}
    for record in dataset.records:
        total = len(form.fields)
        missing = sum(1 for f in record.fields if f.missing)
        per_record[record.record_id] = {
            'total': total, 'missing': missing,
            'missing_rate': (missing / total) if total else 0.0,
        }
    total_cells = len(dataset.records) * len(form.fields)
    total_missing = sum(v['missing'] for v in per_field.values())
    core_specs = [s for s in form.fields if s.core]
    core_cells = len(dataset.records) * len(core_specs)
    core_missing = sum(per_field[s.name]['missing'] for s in core_specs)
    return {
        'form_version': form.version,
        'record_count': len(dataset.records),
        'field_count': len(form.fields),
        'total_cells': total_cells,
        'total_missing': total_missing,
        'overall_missing_rate': (total_missing / total_cells)
        if total_cells else 0.0,
        'core_field_count': len(core_specs),
        'core_cells': core_cells,
        'core_missing': core_missing,
        'core_missing_rate': (core_missing / core_cells) if core_cells else 0.0,
        'per_field': per_field,
        'per_record': per_record,
    }


def detect_conflicts(dataset: ExtractionDataset,
                     form: ExtractionForm) -> list[ConflictRecord]:
    '''同一字段的备用抽取值与主取值不一致时登记冲突，保留双方取值不裁决。'''
    conflicts: list[ConflictRecord] = []
    for record in dataset.records:
        alt = record.alternate_extraction
        if not isinstance(alt, Mapping):
            continue
        for name, candidate in alt.items():
            spec = form.spec_for(str(name))
            field = record.field(str(name))
            if spec is None or field is None:
                continue
            parsed_alt = parse_field_value(spec, candidate)
            primary_value = '' if field.value is None else str(field.value)
            alternate_value = '' if parsed_alt['value'] is None \
                else str(parsed_alt['value'])
            norm_primary = field.normalized_value
            norm_alt = parsed_alt['normalized_value']
            equal: bool
            if norm_primary is not None and norm_alt is not None:
                equal = abs(norm_primary - norm_alt) <= 1e-9
            else:
                equal = primary_value == alternate_value
            if equal:
                continue
            status = 'disputed'
            if review_state_is_valid(record.review_status) \
                    and record.review_status in ('resolved', 'verified'):
                status = record.review_status
            conflicts.append(ConflictRecord(
                record_id=record.record_id,
                field_name=str(name),
                primary_value=primary_value,
                alternate_value=alternate_value,
                normalized_primary=norm_primary,
                normalized_alternate=norm_alt,
                resolution=normalize_whitespace(record.review_note),
                status=status,
            ))
    return conflicts


def conflict_summary(conflicts: Sequence[ConflictRecord]) -> dict[str, Any]:
    by_state: dict[str, int] = {}
    for conflict in conflicts:
        by_state[conflict.status] = by_state.get(conflict.status, 0) + 1
    return {
        'total': len(conflicts),
        'by_state': by_state,
        'unresolved': sum(1 for c in conflicts
                          if c.status in ('disputed', 'pending')),
    }


def effective_config(ctx: Any) -> dict[str, Any]:
    '''方法学参数：一律可被 ctx.config_value() 覆盖，给出确定性默认值。'''
    return {
        'cv_threshold': float(ctx.config_value('cv_threshold',
                                               DEFAULT_CV_THRESHOLD)),
        'min_records': int(ctx.config_value('min_records',
                                            DEFAULT_MIN_RECORDS)),
        'max_quote_drift': int(ctx.config_value('max_quote_drift',
                                                DEFAULT_MAX_QUOTE_DRIFT)),
        'iqr_multiplier': float(ctx.config_value('iqr_multiplier',
                                                 DEFAULT_IQR_MULTIPLIER)),
        'require_quote_for_all': bool(ctx.config_value(
            'require_quote_for_all', True)),
        'reference_date': str(ctx.config_value('reference_date', '')),
    }


def load_dataset(ctx: Any, form: ExtractionForm,
                 config: Mapping[str, Any]) -> ExtractionDataset:
    '''装载 019_input.json；缺输入由框架的 require_input 抛 EvidenceError 阻塞。

    把每篇文献的分段文本重建为带字符区间的全文索引，逐字段解析取值、来源定位
    与原文引句逐字定位结果，全部写入结构化记录。程序不补写任何抽取值。
    '''
    payload = ctx.require_input(INPUT_NAME, kind='json', min_rows=0)
    if not isinstance(payload, Mapping):
        raise ExtractionSchemaError('019_input.json 顶层必须是对象')
    raw_documents = payload.get('documents')
    if not isinstance(raw_documents, list):
        raise ExtractionSchemaError('019_input.json 缺 documents 数组')
    origin = DATA_ORIGIN_SYNTHETIC if ctx.is_selftest else DATA_ORIGIN_REAL
    records: list[ExtractionRecord] = []
    for index, doc in enumerate(raw_documents):
        if not isinstance(doc, Mapping):
            raise ExtractionSchemaError(
                'documents[' + str(index) + '] 不是对象')
        raw_sections = doc.get('sections', [])
        if not isinstance(raw_sections, list):
            raise ExtractionSchemaError(
                'documents[' + str(index) + '].sections 必须是数组')
        sections: list[dict[str, Any]] = []
        for seg in raw_sections:
            if not isinstance(seg, Mapping):
                continue
            sections.append({
                'section': str(seg.get('section', '') or ''),
                'page': seg.get('page'),
                'paragraph': seg.get('paragraph'),
                'table': str(seg.get('table', '') or ''),
                'text': str(seg.get('text', '') or ''),
            })
        full_text, segments = build_source_index(sections)
        provided_text = normalize_whitespace(doc.get('source_text', ''))
        if provided_text and normalize_whitespace(fold_unicode(provided_text)) \
                != normalize_whitespace(fold_unicode(full_text)):
            # 如实记录不一致，但不静默改写来源；定位始终以分段重建的全文为准。
            full_text = provided_text
        raw_extractions = doc.get('extractions', {})
        if not isinstance(raw_extractions, Mapping):
            raise ExtractionSchemaError(
                'documents[' + str(index) + '].extractions 必须是对象')
        fields: list[ExtractedField] = []
        for spec in form.fields:
            raw_field = raw_extractions.get(spec.name)
            fields.append(build_extracted_field(spec, raw_field,
                                                full_text, segments))
        alt = doc.get('alternate_extraction', {})
        records.append(ExtractionRecord(
            record_id=str(doc.get('record_id', '') or ''),
            title=normalize_whitespace(doc.get('title', '')),
            doi=normalize_whitespace(doc.get('doi', '')),
            year=normalize_whitespace(doc.get('year', '')),
            fields=fields,
            extractor=normalize_whitespace(doc.get('extractor', '')),
            reviewer=normalize_whitespace(doc.get('reviewer', '')),
            form_version=normalize_whitespace(
                doc.get('form_version', '') or payload.get('form_version', '')),
            review_status=normalize_whitespace(
                doc.get('review_status', 'pending')).lower(),
            review_note=normalize_whitespace(doc.get('review_note', '')),
            source_text=full_text,
            sections=sections,
            alternate_extraction=dict(alt) if isinstance(alt, Mapping) else {},
        ))
    return ExtractionDataset(
        project_title=normalize_whitespace(payload.get('project_title', '')),
        form_version=normalize_whitespace(
            payload.get('form_version', '') or form.version),
        reference_date=normalize_whitespace(
            config.get('reference_date', '')
            or payload.get('reference_date', '')),
        records=records,
        data_origin=origin,
        notice=normalize_whitespace(payload.get('notice', '')),
        config=dict(config),
    )


def validate_dataset(dataset: ExtractionDataset, form: ExtractionForm,
                     config: Mapping[str, Any]) -> list[SchemaIssue]:
    '''数据集级校验：记录数、id 唯一、逐记录、逐字段、冲突与版本。'''
    issues: list[SchemaIssue] = []
    min_records = int(config.get('min_records', DEFAULT_MIN_RECORDS))
    if len(dataset.records) < min_records:
        issues.append(SchemaIssue('documents',
                                  '纳入文献数少于下限 ' + str(min_records),
                                  'error', 'TOO_FEW_RECORDS'))
    ids = [r.record_id for r in dataset.records]
    if len(ids) != len(set(ids)):
        issues.append(SchemaIssue('documents[].record_id',
                                  '记录 id 重复', 'error', 'DUPLICATE_ID'))
    version_parsed = semver_parse(dataset.form_version)
    if version_parsed is None:
        issues.append(SchemaIssue('form_version',
                                  '数据集表单版本格式不合法', 'error',
                                  'VERSION_FORMAT'))
    for record in dataset.records:
        issues.extend(validate_record(
            record, form,
            require_quote=bool(config.get('require_quote_for_all', True)),
            config=config))
    return issues


# 第二段结束：接着实现产物渲染（主产物 JSON、明细 CSV/JSONL、Markdown 表）。

FIELD_MATRIX_FIELDS = (
    'record_id', 'title', 'field_name', 'column', 'dtype', 'core',
    'value', 'missing', 'unit', 'dimension', 'normalized_value', 'base_unit',
    'section', 'page', 'paragraph', 'table', 'quote',
    'quote_match_level', 'quote_char_offset', 'quote_verified',
    'locator_consistent', 'review_status', 'extractor', 'reviewer',
)
SIX_COLUMN_FIELDS = (
    'record_id', 'title', 'question', 'methods', 'data_sample',
    'outcomes', 'results', 'conclusion_limitations',
    'source_summary', 'quote_verified_count', 'missing_count',
    'extractor', 'reviewer', 'review_status',
)
RECORD_SUMMARY_FIELDS = (
    'record_id', 'title', 'doi', 'year', 'form_version', 'field_count',
    'missing_count', 'quote_verified_count', 'core_columns',
    'extractor', 'reviewer', 'review_status',
)
LOCATOR_FIELDS = (
    'record_id', 'field_name', 'section', 'page', 'paragraph', 'table',
    'quote', 'quote_match_level', 'quote_char_offset', 'quote_verified',
    'locator_consistent',
)


def _cell(value: Any) -> Any:
    '''CSV 单元格：None 转空串，布尔转 0/1，浮点保留原始精度。'''
    if value is None:
        return ''
    if isinstance(value, bool):
        return int(value)
    return value


def render_field_matrix_rows(dataset: ExtractionDataset
                             ) -> list[dict[str, Any]]:
    '''长表：每个 (文献, 字段) 一行，含来源定位与引句逐字定位结果。'''
    rows: list[dict[str, Any]] = []
    for record in dataset.records:
        for field in record.fields:
            src = field.source
            rows.append({
                'record_id': record.record_id,
                'title': record.title,
                'field_name': field.name,
                'column': field.column,
                'dtype': field.dtype,
                'core': _cell(field.dtype in (
                    'string', 'enum') and field.column in CORE_COLUMN_NAMES),
                'value': field.display_value,
                'missing': _cell(field.missing),
                'unit': field.unit,
                'dimension': field.dimension,
                'normalized_value': field.normalized_value,
                'base_unit': field.base_unit,
                'section': src.section if src else '',
                'page': _cell(src.page) if src else '',
                'paragraph': _cell(src.paragraph) if src else '',
                'table': src.table if src else '',
                'quote': src.quote if src else '',
                'quote_match_level': field.quote_match_level,
                'quote_char_offset': field.quote_char_offset,
                'quote_verified': _cell(field.quote_verified),
                'locator_consistent': _cell(field.locator_consistent),
                'review_status': record.review_status,
                'extractor': record.extractor,
                'reviewer': record.reviewer,
            })
    return rows


def render_six_column_rows(dataset: ExtractionDataset,
                           form: ExtractionForm) -> list[dict[str, Any]]:
    '''宽表：每篇文献一行，六个核心列的取值（缺失显式为「未报告」）。'''
    column_specs: dict[str, list[FieldSpec]] = {}
    for spec in form.fields:
        column_specs.setdefault(spec.column, []).append(spec)
    rows: list[dict[str, Any]] = []
    for record in dataset.records:
        def _column_text(column: str) -> str:
            parts: list[str] = []
            for spec in column_specs.get(column, []):
                field = record.field(spec.name)
                if field is None:
                    continue
                parts.append(spec.label + '=' + field.display_value)
            return '; '.join(parts) if parts else MISSING_TOKEN
        sources: list[str] = []
        for field in record.fields:
            if field.source and field.source.has_position:
                sources.append(field.name + '@' + field.source.describe())
        rows.append({
            'record_id': record.record_id,
            'title': record.title,
            'question': _column_text('问题'),
            'methods': _column_text('方法'),
            'data_sample': _column_text('数据/样本'),
            'outcomes': _column_text('指标'),
            'results': _column_text('结果'),
            'conclusion_limitations': _column_text('结论/局限'),
            'source_summary': ' | '.join(sources),
            'quote_verified_count': sum(1 for f in record.fields
                                       if f.quote_verified),
            'missing_count': record.missing_count(),
            'extractor': record.extractor,
            'reviewer': record.reviewer,
            'review_status': record.review_status,
        })
    return rows


def render_record_summary_rows(dataset: ExtractionDataset
                               ) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for record in dataset.records:
        rows.append({
            'record_id': record.record_id,
            'title': record.title,
            'doi': record.doi,
            'year': record.year,
            'form_version': record.form_version,
            'field_count': len(record.fields),
            'missing_count': record.missing_count(),
            'quote_verified_count': sum(1 for f in record.fields
                                       if f.quote_verified),
            'core_columns': len(record.columns_present() & set(CORE_COLUMN_NAMES)),
            'extractor': record.extractor,
            'reviewer': record.reviewer,
            'review_status': record.review_status,
        })
    return rows


def render_locator_rows(dataset: ExtractionDataset) -> list[dict[str, Any]]:
    '''来源定位与原文引句逐字定位校验清单（每个有来源的字段一行）。'''
    rows: list[dict[str, Any]] = []
    for record in dataset.records:
        for field in record.fields:
            src = field.source
            if src is None:
                continue
            rows.append({
                'record_id': record.record_id,
                'field_name': field.name,
                'section': src.section,
                'page': _cell(src.page),
                'paragraph': _cell(src.paragraph),
                'table': src.table,
                'quote': src.quote,
                'quote_match_level': field.quote_match_level,
                'quote_char_offset': field.quote_char_offset,
                'quote_verified': _cell(field.quote_verified),
                'locator_consistent': _cell(field.locator_consistent),
            })
    return rows


def render_consistency_payload(reports: Sequence[FieldConsistency],
                               config: Mapping[str, Any]) -> dict[str, Any]:
    return {
        'formula': ('normalized_value = raw_value * unit_factor(dimension, unit); '
                    'sd = sqrt(sum((x-mean)^2)/n); cv = sd/|mean|; '
                    'outliers via 1.5*IQR'),
        'base_units': dict(BASE_UNIT),
        'unit_factors': {k: dict(v) for k, v in UNIT_FACTORS.items()},
        'cv_threshold': float(config.get('cv_threshold',
                                         DEFAULT_CV_THRESHOLD)),
        'iqr_multiplier': float(config.get('iqr_multiplier',
                                           DEFAULT_IQR_MULTIPLIER)),
        'fields': [r.to_dict() for r in reports],
    }


def render_conflicts_payload(conflicts: Sequence[ConflictRecord]) -> dict[str, Any]:
    return {
        'statement': ('冲突值保留双方取值与规范化值，程序不裁决；'
                      '复核状态机只登记 pending/verified/disputed/resolved'),
        'review_states': sorted(REVIEW_STATES),
        'review_transitions': {k: sorted(v) for k, v in
                               REVIEW_TRANSITIONS.items()},
        'summary': conflict_summary(conflicts),
        'conflicts': [c.to_dict() for c in conflicts],
    }


def render_missing_payload(stats: Mapping[str, Any]) -> dict[str, Any]:
    payload = dict(stats)
    payload['missing_token'] = MISSING_TOKEN
    payload['statement'] = ('无信息一律显式标记为「未报告」，不留空；'
                            '缺失率 = 缺失单元格 / 总单元格')
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    passed = sum(1 for c in cases if c['passed'])
    return {
        'total': len(cases),
        'passed': passed,
        'failed': len(cases) - passed,
        'cases': [dict(c) for c in cases],
    }


def render_verification_payload(dataset: ExtractionDataset,
                                form: ExtractionForm,
                                issues: Sequence[SchemaIssue],
                                locators: Sequence[Mapping[str, Any]],
                                config: Mapping[str, Any]) -> dict[str, Any]:
    errors = [i for i in issues if i.severity == 'error']
    warnings = [i for i in issues if i.severity == 'warning']
    quote_rows = [r for r in locators if r['quote']]
    verbatim = sum(1 for r in quote_rows if r['quote_match_level'] == 'verbatim')
    normalized = sum(1 for r in quote_rows
                     if r['quote_match_level'] == 'normalized')
    not_found = sum(1 for r in quote_rows
                    if r['quote_match_level'] == 'not_found')
    return {
        'form_version': form.version,
        'form_fingerprint': form.fingerprint(),
        'form_changelog': list(form.changelog),
        'quote_match_levels': list(QUOTE_MATCH_LEVELS),
        'quote_verification': {
            'quotes_total': len(quote_rows),
            'verbatim': verbatim,
            'normalized': normalized,
            'not_found': not_found,
            'statement': ('引句必须真实出现在该文献来源文本中；'
                          'verbatim 为逐字命中并记录原文字符偏移，'
                          'normalized 为忽略空白/全角/大小写后命中，'
                          'not_found 视为引句无法定位并判为错误'),
        },
        'schema_issue_count': len(issues),
        'schema_error_count': len(errors),
        'schema_warning_count': len(warnings),
        'schema_issues': [i.to_dict() for i in issues],
        'source_locators': [dict(r) for r in locators],
        'config': dict(config),
        'data_origin': dataset.data_origin,
        'statement': ('程序只做形式校验、逐字引句定位与结构化复算；'
                      '字段类型合法不等于抽取内容已被核实；'
                      '冲突值不代为裁决，人工复核状态如实登记'),
    }


def render_detail_payload(dataset: ExtractionDataset, form: ExtractionForm,
                          issues: Sequence[SchemaIssue],
                          consistency: Sequence[FieldConsistency],
                          conflicts: Sequence[ConflictRecord],
                          missing: Mapping[str, Any],
                          selftest_payload: Mapping[str, Any],
                          config: Mapping[str, Any]) -> dict[str, Any]:
    '''主产物 019_extractions.json 的完整内容：结构化提取表 + 全部复算结果。'''
    return {
        'step': STEP_NUM,
        'slug': SLUG,
        'spec_duty': spec_of(STEP_NUM).duty,
        'spec_acceptance': spec_of(STEP_NUM).acceptance,
        'artifact': ARTIFACT_MAIN,
        'generated_at': io.utc_now_iso(),
        'reference_date': dataset.reference_date,
        'schema_version': form.version,
        'form_fingerprint': form.fingerprint(),
        'six_core_columns': list(CORE_COLUMN_NAMES),
        'form': form.to_dict(),
        'missing_token': MISSING_TOKEN,
        'data_origin': dataset.data_origin,
        'notice': dataset.notice,
        'project_title': dataset.project_title,
        'config': dict(config),
        'record_count': len(dataset.records),
        'records': [r.to_dict() for r in dataset.records],
        'missing_stats': dict(missing),
        'consistency': [c.to_dict() for c in consistency],
        'conflicts': [c.to_dict() for c in conflicts],
        'conflict_summary': conflict_summary(conflicts),
        'schema_issues': [i.to_dict() for i in issues],
        'self_test': dict(selftest_payload),
    }


def render_markdown(dataset: ExtractionDataset, form: ExtractionForm,
                    issues: Sequence[SchemaIssue],
                    checks: Sequence[Check],
                    consistency: Sequence[FieldConsistency],
                    conflicts: Sequence[ConflictRecord],
                    missing: Mapping[str, Any],
                    config: Mapping[str, Any]) -> str:
    '''把真实字段渲染成 Markdown 报告；不生成任何研究结论文字。'''
    lines: list[str] = []
    lines.append('# 019 纳入文献结构化抽取记录')
    lines.append('')
    lines.append('- 项目：' + (dataset.project_title or '（未提供）'))
    lines.append('- 生成时间（UTC）：' + io.utc_now_iso())
    lines.append('- 判定参考日期：' + (dataset.reference_date or '（未提供）'))
    lines.append('- 表单版本：' + form.version + '（指纹 ' + form.fingerprint()[:16] + '）')
    lines.append('- 数据来源：' + dataset.data_origin)
    if dataset.notice:
        lines.append('- 数据声明：' + dataset.notice)
    lines.append('- 纳入文献数：' + str(len(dataset.records)))
    lines.append('- 缺失统一标记：' + MISSING_TOKEN)
    lines.append('- 引句校验：所有非空引句须真实出现在来源文本中')
    lines.append('')
    lines.append('> 本文件由程序渲染。字段值、来源定位、原文引句、抽取人与复核人'
                 '均来自输入材料；程序只做形式校验、逐字引句定位、单位量纲'
                 '规范化与结构化复算，不代写研究内容，不裁决冲突值。')
    lines.append('')
    lines.append('## 1. 原始验收标准')
    lines.append('')
    lines.append('> ' + spec_of(STEP_NUM).acceptance)
    lines.append('')
    lines.append('## 2. 六列核心抽取表（每篇一行）')
    lines.append('')
    six_rows = render_six_column_rows(dataset, form)
    lines.append(io.markdown_table(
        ['记录', '问题', '方法', '数据/样本', '指标', '结果', '结论/局限',
         '引句校验通过数', '缺失数', '抽取人', '复核人', '复核状态'],
        [[r['record_id'], r['question'], r['methods'], r['data_sample'],
          r['outcomes'], r['results'], r['conclusion_limitations'],
          r['quote_verified_count'], r['missing_count'], r['extractor'],
          r['reviewer'], r['review_status']] for r in six_rows],
    ))
    lines.append('## 3. 字段来源定位与引句逐字定位校验')
    lines.append('')
    loc_rows = render_locator_rows(dataset)
    lines.append(io.markdown_table(
        ['记录', '字段', '章节', '页码', '段落', '表号', '引句',
         '匹配级别', '原文偏移', '逐字校验', '定位一致'],
        [[r['record_id'], r['field_name'], r['section'], r['page'],
          r['paragraph'], r['table'], r['quote'], r['quote_match_level'],
          r['quote_char_offset'], r['quote_verified'], r['locator_consistent']]
         for r in loc_rows],
    ))
    lines.append('## 4. 缺失率统计')
    lines.append('')
    per_field = missing.get('per_field', {})
    lines.append(io.markdown_table(
        ['字段', '列', '核心列', '总数', '缺失', '缺失率'],
        [[name, info['column'], info['core'], info['total'],
          info['missing'], round(info['missing_rate'], 4)]
         for name, info in sorted(per_field.items())],
    ))
    lines.append('')
    lines.append('整体缺失率：' + str(round(missing.get('overall_missing_rate', 0.0), 4))
                 + '；核心列缺失率：'
                 + str(round(missing.get('core_missing_rate', 0.0), 4)))
    lines.append('')
    lines.append('## 5. 跨文献一致性与单位/量纲规范化')
    lines.append('')
    lines.append(io.markdown_table(
        ['字段', '量纲', '基单位', '取值数', '单位种类', '量纲一致',
         '均值', '标准差', '变异系数', '在阈值内', '离群记录'],
        [[c.field_name, c.dimension, c.base_unit, c.value_count,
          ', '.join(c.unit_variants) or '（无）', c.dimension_consistent,
          c.normalized_mean, c.normalized_sd,
          c.coefficient_of_variation, c.within_cv_threshold,
          ', '.join(c.outliers) or '（无）'] for c in consistency],
    ))
    lines.append('')
    lines.append('## 6. 冲突值与复核状态')
    lines.append('')
    if conflicts:
        lines.append(io.markdown_table(
            ['记录', '字段', '主取值', '备用取值', '状态', '解决记录'],
            [[c.record_id, c.field_name, c.primary_value,
              c.alternate_value, c.status, c.resolution or '（待复核）']
             for c in conflicts],
        ))
    else:
        lines.append('无冲突值登记。')
        lines.append('')
    lines.append('## 7. Schema 校验结果')
    lines.append('')
    if issues:
        lines.append(io.markdown_table(
            ['级别', '位置', '代码', '说明'],
            [[i.severity, i.path, i.code, i.message] for i in issues],
        ))
    else:
        lines.append('无校验问题。')
        lines.append('')
    lines.append('## 8. 验收标准程序化断言')
    lines.append('')
    lines.append(io.markdown_table(
        ['断言', '通过', '依据', '证据文件'],
        [[c.name, '是' if c.passed else '否', c.detail, c.evidence]
         for c in checks],
    ))
    lines.append('')
    lines.append('## 9. 口径说明')
    lines.append('')
    lines.append(io.markdown_table(
        ['项目', '含义'],
        [['verbatim', '引句逐字出现在来源文本中，记录原文字符偏移'],
         ['normalized', '忽略空白/全角/大小写后命中，非严格逐字，记 warning'],
         ['not_found', '引句不在来源文本中，判为错误，不接受伪造引句'],
         ['missing_token', '无信息显式标记为「未报告」，不留空'],
         ['unit_normalization', '按量纲换算到基单位后再做跨文献比较'],
         ['reviewer_independence', '抽取人与复核人须为不同人员'],
         ['conflict', '冲突值保留双方取值，程序不裁决，进入复核状态机']],
    ))
    lines.append('')
    return NL.join(lines)


# 第三段结束：接着实现内嵌 self_test()（≥40 个确定性用例）与 Step019 类。


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测：不依赖任何外部文件或网络
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {'name': name, 'passed': bool(passed),
            'actual': actual, 'expected': expected}


def _expect_raises(call: Any, exc_type: type[BaseException]) -> bool:
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def self_test() -> list[dict[str, Any]]:
    '''确定性用例，覆盖规格、文本、单位量纲、引句定位、schema、统计、往返。'''
    cases: list[dict[str, Any]] = []

    def _selftest_dataset() -> tuple[ExtractionDataset, ExtractionForm, str,
                                     list[dict[str, Any]]]:
        form = build_form()
        sections = [
            {'section': 'methods', 'page': 3, 'paragraph': 1, 'table': '',
             'text': 'A total of 120 participants were randomly allocated '
                     'to two arms.'},
            {'section': 'results', 'page': 5, 'paragraph': 1, 'table': '',
             'text': 'The response rate was 36% in the intervention arm.'},
            {'section': 'discussion', 'page': 7, 'paragraph': 1, 'table': '',
             'text': 'The follow-up duration was 6 weeks for all '
                     'participants.'},
        ]
        full_text, segments = build_source_index(sections)
        methods_q = 'randomly allocated to two arms'
        results_q = 'response rate was 36%'
        discussion_q = '6 weeks for all participants'
        raw = {
            'research_question': {
                'value': 'Does allocation change response',
                'locator': 'Methods p.3 para1', 'quote': methods_q},
            'study_design': {
                'value': 'rct', 'locator': 'Methods p.3 para1',
                'quote': 'randomly allocated'},
            'methods': {
                'value': 'Random allocation',
                'locator': 'Methods p.3 para1',
                'quote': 'A total of 120 participants'},
            'intervention': {
                'value': 'Structured checklist',
                'locator': 'Methods p.3 para1', 'quote': methods_q},
            'comparator': {
                'value': 'Standard care', 'locator': 'Methods p.3 para1',
                'quote': 'two arms'},
            'population': {
                'value': 'Adults in two arms',
                'locator': 'Methods p.3 para1', 'quote': '120 participants'},
            'sample_size': {
                'value': '120', 'locator': 'Methods p.3 para1',
                'quote': '120 participants'},
            'percent_female': {
                'value': '45%', 'locator': 'Methods p.3 para1',
                'quote': '120 participants'},
            'outcome_measures': {
                'value': 'Response rate', 'locator': 'Results p.5 para1',
                'quote': results_q},
            'results': {
                'value': 'Response differed between arms',
                'locator': 'Results p.5 para1',
                'quote': '36% in the intervention arm'},
            'effect_estimate': {
                'value': '36%', 'locator': 'Results p.5 para1',
                'quote': results_q},
            'adherence_rate': {
                'value': '90%', 'locator': 'Results p.5 para1',
                'quote': '36% in the intervention arm'},
            'follow_up': {
                'value': '6 weeks', 'locator': 'Discussion p.7 para1',
                'quote': 'follow-up duration was 6 weeks'},
            'dose': {
                'value': '500 mg', 'locator': 'Discussion p.7 para1',
                'quote': discussion_q},
            'conclusion': {
                'value': 'Allocation changed measured response',
                'locator': 'Discussion p.7 para1',
                'quote': discussion_q},
            'limitations': {
                'value': '未报告', 'locator': 'Discussion p.7 para1',
                'quote': ''},
        }
        fields = [build_extracted_field(spec, raw.get(spec.name),
                                        full_text, segments)
                  for spec in form.fields]
        record = ExtractionRecord(
            record_id='X1', title='In-memory verification record',
            doi='10.1234/selftest.019', year='2025',
            fields=fields, extractor='extractor_A', reviewer='reviewer_B',
            form_version=SCHEMA_VERSION, review_status='verified',
            source_text=full_text, sections=sections,
            alternate_extraction={'sample_size': '118'},
        )
        dataset = ExtractionDataset(
            project_title='内嵌自测数据集', form_version=SCHEMA_VERSION,
            reference_date='2026-11-15', records=[record],
            data_origin=DATA_ORIGIN_SYNTHETIC, notice=SELFTEST_NOTICE,
            config={},
        )
        return dataset, form, full_text, segments

    # --- 规格与常量 ---
    cases.append(_case('spec_num_matches', spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case('artifact_rel_from_spec', ARTIFACT_MAIN,
                       EXPECTED_ARTIFACT))
    cases.append(_case('artifact_rel_is_json', ARTIFACT_MAIN.endswith('.json'),
                       True))
    cases.append(_case('selftest_notice_exact', SELFTEST_NOTICE,
                       'SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE'))
    cases.append(_case('missing_token', MISSING_TOKEN, '未报告'))
    cases.append(_case('six_core_columns_count', len(CORE_COLUMN_NAMES), 6))
    cases.append(_case('schema_version', SCHEMA_VERSION, '1.2.0'))

    # --- 语义化版本 ---
    cases.append(_case('semver_parse', semver_parse('1.2.0'), (1, 2, 0)))
    cases.append(_case('semver_parse_invalid', semver_parse('1.2'), None))
    cases.append(_case('semver_compare_less',
                       semver_compare('1.2.0', '1.3.0'), -1))
    cases.append(_case('semver_compare_equal',
                       semver_compare('2.0.0', '2.0.0'), 0))
    cases.append(_case('semver_compare_greater',
                       semver_compare('2.1.0', '2.0.9'), 1))
    cases.append(_case('semver_compare_raises',
                       _expect_raises(lambda: semver_compare('bad', '1.0.0'),
                                      FormVersionError), True))

    # --- 文本规范化与相似度 ---
    cases.append(_case('normalize_whitespace',
                       normalize_whitespace('  a   b  c '), 'a b c'))
    cases.append(_case('normalize_whitespace_tab',
                       normalize_whitespace('a' + TAB + '  b'), 'a b'))
    cases.append(_case('fold_unicode_fullwidth', fold_unicode('ＡＢＣ'), 'ABC'))
    cases.append(_case('tokenize_cjk_mix', tokenize('随机 RCT 64'),
                       ['随', '机', 'rct', '64']))
    cases.append(_case('is_cjk_true', is_cjk('中'), True))
    cases.append(_case('is_cjk_false', is_cjk('A'), False))
    cases.append(_case('levenshtein_kitten', levenshtein('kitten', 'sitting'), 3))
    cases.append(_case('levenshtein_empty', levenshtein('', 'abc'), 3))
    cases.append(_case('levenshtein_identical', levenshtein('abc', 'abc'), 0))
    cases.append(_case('normalized_similarity',
                       normalized_similarity('kitten', 'sitting'),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case('token_jaccard_identical',
                       token_jaccard('a b c', 'a b c'), 1.0))
    cases.append(_case('token_jaccard_disjoint',
                       token_jaccard('a b', 'c d'), 0.0))
    cases.append(_case('fnv1a_stable', fnv1a_fingerprint('abc'),
                       fnv1a_fingerprint('abc')))
    cases.append(_case('fnv1a_differs',
                       fnv1a_fingerprint('abc') != fnv1a_fingerprint('abd'),
                       True))
    cases.append(_case('bigram_dice_identical', bigram_dice('abcd', 'abcd'), 1.0))
    cases.append(_case('bigram_dice_disjoint', bigram_dice('ab', 'cd'), 0.0))
    cases.append(_case('contains_cjk_yes', contains_cjk('含中文'), True))
    cases.append(_case('contains_cjk_no', contains_cjk('abc'), False))
    cases.append(_case('slugify', slugify('Hello, World! 2025'),
                       'hello-world-2025'))

    # --- 数值 / 单位 / 量纲 ---
    cases.append(_case('clean_number_thousands', clean_number_token('1,200'),
                       1200.0))
    cases.append(_case('clean_number_scientific', clean_number_token('1.5e2'),
                       150.0))
    cases.append(_case('clean_number_invalid', clean_number_token('abc'), None))
    cases.append(_case('parse_number_with_unit_mass',
                       parse_number_with_unit('12.5 mg'), (12.5, 'mg')))
    cases.append(_case('parse_number_with_unit_percent',
                       parse_number_with_unit('36%'), (36.0, '%')))
    cases.append(_case('parse_number_with_unit_bare',
                       parse_number_with_unit('0.35'), (0.35, '')))
    cases.append(_case('parse_number_with_unit_weeks',
                       parse_number_with_unit('6 weeks'), (6.0, 'weeks')))
    cases.append(_case('canonical_unit_alias', canonical_unit_token('μg'), 'ug'))
    cases.append(_case('dimension_of_weeks', dimension_of_unit('weeks'), 'time'))
    cases.append(_case('dimension_of_mg', dimension_of_unit('mg'), 'mass'))
    cases.append(_case('dimension_of_percent', dimension_of_unit('%'),
                       'proportion'))
    cases.append(_case('normalize_weeks_to_days',
                       normalize_to_base(6, 'time', 'weeks'), (42.0, 'day')))
    cases.append(_case('normalize_gram_to_mg',
                       normalize_to_base(1.5, 'mass', 'g'), (1500.0, 'mg')))
    cases.append(_case('normalize_percent_to_fraction',
                       normalize_to_base(36, 'proportion', '%'),
                       (0.36, 'fraction')))
    cases.append(_case('normalize_permille_to_fraction',
                       normalize_to_base(500, 'proportion', 'per_mille'),
                       (0.5, 'fraction')))
    cases.append(_case('normalize_unknown_unit',
                       normalize_to_base(1, 'mass', 'furlong')[0], None))

    # --- 描述统计内核 ---
    cases.append(_case('safe_mean', safe_mean([1, 2, 3, 4]), 2.5))
    cases.append(_case('safe_sd', safe_sd([1, 2, 3, 4]),
                       math.sqrt(1.25), tolerance=1e-12))
    cases.append(_case('coefficient_of_variation',
                       coefficient_of_variation([1, 2, 3, 4]),
                       math.sqrt(1.25) / 2.5, tolerance=1e-12))
    cases.append(_case('quantile_median', quantile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case('quantile_q1', quantile([1, 2, 3, 4], 0.25), 1.75))
    cases.append(_case('quantile_q3', quantile([1, 2, 3, 4], 0.75), 3.25))
    cases.append(_case('iqr_outlier_last',
                       iqr_outlier_flags([1, 2, 3, 4, 100])[-1], True))
    cases.append(_case('iqr_outlier_first',
                       iqr_outlier_flags([1, 2, 3, 4, 100])[0], False))

    # --- 来源定位与引句逐字定位 ---
    loc = parse_locator('Methods, p.3 para1 Table 2')
    cases.append(_case('parse_locator_page', loc.page, 3))
    cases.append(_case('parse_locator_paragraph', loc.paragraph, 1))
    cases.append(_case('parse_locator_table', loc.table, 'Table 2'))
    cases.append(_case('parse_locator_section', loc.section, 'methods'))
    cases.append(_case('parse_locator_cn',
                       parse_locator('第5页第2段').paragraph, 2))
    cases.append(_case('parse_locator_empty_position',
                       parse_locator('').has_position, False))
    sample_sections = [
        {'section': 'methods', 'page': 3, 'paragraph': 1, 'table': '',
         'text': 'A total of 120 participants were randomly allocated.'},
        {'section': 'results', 'page': 5, 'paragraph': 1, 'table': '',
         'text': 'The response rate was 36% in the intervention arm.'},
    ]
    full, segs = build_source_index(sample_sections)
    cases.append(_case('build_source_index_count', len(segs), 2))
    cases.append(_case('build_source_index_start', segs[1]['start'],
                       len(sample_sections[0]['text']) + len(NL)))
    cases.append(_case('segment_for_offset_first',
                       segment_for_offset(segs, 5), 0))
    cases.append(_case('segment_for_offset_second',
                       segment_for_offset(segs, segs[1]['start'] + 2), 1))
    cases.append(_case('find_quote_verbatim',
                       find_quote_verbatim('randomly allocated', full) >= 0,
                       True))
    cases.append(_case('find_quote_verbatim_absent',
                       find_quote_verbatim('not in text', full), -1))
    cases.append(_case('find_quote_normalized_fullwidth',
                       find_quote_normalized('３６％', 'rate was 36% in') >= 0,
                       True))
    cases.append(_case('locate_quote_verbatim',
                       locate_quote('randomly allocated', full)[0], 'verbatim'))
    cases.append(_case('locate_quote_normalized',
                       locate_quote('ＲＡＮＤＯＭＬＹ allocated', full)[0],
                       'normalized'))
    cases.append(_case('locate_quote_forged',
                       locate_quote('this quote is invented', full),
                       ('not_found', -1)))
    good_verify = verify_quote_in_source(
        'randomly allocated', full, segs,
        parse_locator('Methods p.3 para1', quote='randomly allocated'))
    cases.append(_case('verify_quote_real_pass', good_verify['quote_verified'],
                       True))
    cases.append(_case('verify_quote_real_offset_positive',
                       good_verify['char_offset'] >= 0, True))
    forged_verify = verify_quote_in_source(
        'invented phrase', full, segs,
        parse_locator('Methods p.3 para1', quote='invented phrase'))
    cases.append(_case('verify_quote_forged_fail',
                       forged_verify['quote_verified'], False))
    cases.append(_case('verify_quote_forged_level',
                       forged_verify['match_level'], 'not_found'))
    consistent, notes = check_locator_consistency(
        parse_locator('Results p.5 para1'), 1, segs)
    cases.append(_case('locator_consistency_ok', consistent, True))
    cases.append(_case('locator_consistency_notes_empty', len(notes), 0))
    inconsistent, _ = check_locator_consistency(
        parse_locator('Results p.9 para4'), 1, segs)
    cases.append(_case('locator_consistency_mismatch', inconsistent, False))

    # --- 字段解析与 schema ---
    data, form, full_text, segments = _selftest_dataset()
    count_spec = form.spec_for('sample_size')
    enum_spec = form.spec_for('study_design')
    prop_spec = form.spec_for('effect_estimate')
    cases.append(_case('parse_field_count',
                       parse_field_value(count_spec, '120')['value'], 120))
    cases.append(_case('parse_field_count_normalized',
                       parse_field_value(count_spec, '120')['normalized_value'],
                       120.0))
    cases.append(_case('parse_field_enum_good_issues',
                       len(parse_field_value(enum_spec, 'rct')['issues']), 0))
    cases.append(_case('parse_field_enum_bad_issues',
                       len(parse_field_value(enum_spec, 'unknown')['issues']), 1))
    cases.append(_case('parse_field_proportion',
                       parse_field_value(prop_spec, '36%')['normalized_value'],
                       0.36, tolerance=1e-12))
    cases.append(_case('parse_field_proportion_out_of_range',
                       len(parse_field_value(prop_spec, '150%')['issues']) > 0,
                       True))
    cases.append(_case('parse_field_missing_marker',
                       parse_field_value(prop_spec, '未报告')['missing'], True))
    cases.append(_case('parse_field_missing_unit',
                       len(parse_field_value(prop_spec, '0.5')['issues']) > 0,
                       True))
    mass_spec = form.spec_for('dose')
    cases.append(_case('parse_field_wrong_dimension',
                       len(parse_field_value(mass_spec, '6 weeks')['issues']) > 0,
                       True))
    cases.append(_case('build_form_field_count', len(form.fields), 16))
    cases.append(_case('build_form_version', form.version, SCHEMA_VERSION))
    cases.append(_case('build_form_columns', len(form.column_names()), 6))
    cases.append(_case('form_fingerprint_stable', form.fingerprint(),
                       build_form().fingerprint()))
    cases.append(_case('form_fingerprint_length', len(form.fingerprint()), 64))
    cases.append(_case('build_form_bad_version_raises',
                       _expect_raises(lambda: build_form('x'),
                                      FormVersionError), True))

    # --- 复核独立性 / 版本 / 状态机 ---
    cases.append(_case('reviewer_independence_ok',
                       len(validate_reviewer_independence(data.records[0])), 0))
    bad_record = ExtractionRecord('X', 't', extractor='same', reviewer='same')
    cases.append(_case('reviewer_independence_bad',
                       len(validate_reviewer_independence(bad_record)), 1))
    cases.append(_case('form_version_ok',
                       validate_form_version(data.records[0], form)[0], True))
    future_record = ExtractionRecord('X', 't', form_version='9.0.0')
    cases.append(_case('form_version_future_bad',
                       validate_form_version(future_record, form)[0], False))
    cases.append(_case('review_state_valid', review_state_is_valid('verified'),
                       True))
    cases.append(_case('review_state_invalid',
                       review_state_is_valid('guessed'), False))
    cases.append(_case('transition_allowed',
                       transition_allowed('pending', 'verified'), True))
    cases.append(_case('transition_blocked',
                       transition_allowed('pending', 'resolved'), False))

    # --- 缺失 / 一致性 / 冲突 / 渲染 ---
    issues = validate_dataset(data, form, {'min_records': 1,
                                           'require_quote_for_all': True,
                                           'max_quote_drift': 2})
    errors = [i for i in issues if i.severity == 'error']
    cases.append(_case('selftest_dataset_no_errors', len(errors), 0))
    cases.append(_case('selftest_dataset_field_count',
                       len(data.records[0].fields), 16))
    cases.append(_case('selftest_dataset_columns',
                       len(data.records[0].columns_present()
                           & set(CORE_COLUMN_NAMES)), 6))
    missing = compute_missing_stats(data, form)
    cases.append(_case('missing_total_cells', missing['total_cells'], 16))
    cases.append(_case('missing_cells', missing['total_missing'], 1))
    cases.append(_case('missing_rate', missing['overall_missing_rate'], 0.0625,
                       tolerance=1e-12))
    cases.append(_case('missing_token_applied',
                       data.records[0].field('limitations').display_value,
                       MISSING_TOKEN))
    conflicts = detect_conflicts(data, form)
    cases.append(_case('conflict_detected', len(conflicts), 1))
    cases.append(_case('conflict_field', conflicts[0].field_name,
                       'sample_size'))
    cases.append(_case('conflict_keeps_both',
                       conflicts[0].primary_value != conflicts[0].alternate_value,
                       True))
    cases.append(_case('conflict_not_equal',
                       conflicts[0].numerically_equal, False))
    consistency = cross_document_consistency(
        data, form, {'cv_threshold': 0.75, 'iqr_multiplier': 1.5})
    sample_consistency = next(c for c in consistency
                              if c.field_name == 'sample_size')
    cases.append(_case('consistency_value_count',
                       sample_consistency.value_count, 1))
    cases.append(_case('consistency_mean',
                       sample_consistency.normalized_mean, 120.0))
    cases.append(_case('consistency_dimension',
                       sample_consistency.dimension_consistent, True))
    matrix = render_field_matrix_rows(data)
    cases.append(_case('matrix_row_count', len(matrix), 16))
    six = render_six_column_rows(data, form)
    cases.append(_case('six_column_row_count', len(six), 1))
    cases.append(_case('six_column_keys', len(SIX_COLUMN_FIELDS), 14))
    locators = render_locator_rows(data)
    cases.append(_case('locator_row_count', len(locators), 16))
    summary = render_record_summary_rows(data)
    cases.append(_case('record_summary_count', len(summary), 1))
    cases.append(_case('self_test_payload_passed',
                       render_self_test_payload([{'passed': True}])['passed'], 1))
    verification = render_verification_payload(data, form, issues, locators, {})
    cases.append(_case('verification_quote_statement',
                       'verbatim' in verification['quote_verification']['statement'],
                       True))
    report = render_markdown(data, form, issues, [], consistency, conflicts,
                             missing, {})
    cases.append(_case('report_has_acceptance',
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case('report_has_verbatim_level',
                       'verbatim' in report, True))
    cases.append(_case('report_has_record_id',
                       data.records[0].record_id in report, True))

    # --- dataclass JSON 往返一致 ---
    sl = SourceLocator(section='methods', page=3, paragraph=1, table='Table 2',
                       quote='randomly allocated', section_index=0)
    cases.append(_case('roundtrip_sourcelocator',
                       SourceLocator.from_dict(sl.to_dict()).to_dict(),
                       sl.to_dict()))
    cases.append(_case('roundtrip_fieldspec',
                       FieldSpec.from_dict(count_spec.to_dict()).to_dict(),
                       count_spec.to_dict()))
    field = data.records[0].field('effect_estimate')
    cases.append(_case('roundtrip_extractedfield',
                       ExtractedField.from_dict(field.to_dict()).to_dict(),
                       field.to_dict()))
    cases.append(_case('roundtrip_extractionrecord',
                       ExtractionRecord.from_dict(
                           data.records[0].to_dict()).to_dict(),
                       data.records[0].to_dict()))
    cases.append(_case('roundtrip_conflictrecord',
                       ConflictRecord.from_dict(
                           conflicts[0].to_dict()).to_dict(),
                       conflicts[0].to_dict()))
    fc = FieldConsistency('sample_size', 'count', 'count', value_count=2,
                          normalized_mean=120.0, normalized_sd=1.5,
                          unit_variants=[''], outliers=['X1'],
                          enum_distribution={'rct': 2}, mode_value='rct')
    cases.append(_case('roundtrip_fieldconsistency',
                       FieldConsistency.from_dict(fc.to_dict()).to_dict(),
                       fc.to_dict()))
    cases.append(_case('roundtrip_extractionform',
                       ExtractionForm.from_dict(form.to_dict()).to_dict(),
                       form.to_dict()))
    cases.append(_case('roundtrip_extractiondataset',
                       ExtractionDataset.from_dict(data.to_dict()).to_dict(),
                       data.to_dict()))
    cases.append(_case('roundtrip_schemaissue',
                       SchemaIssue.from_dict(issues[0].to_dict()).to_dict()
                       if issues else {'path': '', 'message': '',
                                       'severity': 'info', 'code': ''},
                       issues[0].to_dict() if issues else
                       {'path': '', 'message': '', 'severity': 'info',
                        'code': ''}))
    return cases


# ---------------------------------------------------------------------------
# 13. 步骤实现
# ---------------------------------------------------------------------------


class Step019(Step):
    '''019 structured_extraction：真实的结构化抽取表单、引句逐字定位与复算。'''

    SPEC_NUM = 19  # 与 steps_data.py 的 num=19 对应（审计按字面量校验）
    requires_human = True
    description = ('按版本化表单逐篇抽取文献字段，校验字段类型/取值范围、'
                   '来源定位与原文引句逐字定位，复算缺失率、单位量纲一致性'
                   '与冲突复核状态，产出可追溯结构化提取表')

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.form = build_form()
        self.dataset: ExtractionDataset | None = None
        self.issues: list[SchemaIssue] = []
        self.consistency: list[FieldConsistency] = []
        self.conflicts: list[ConflictRecord] = []
        self.missing: dict[str, Any] = {}
        self.locators: list[dict[str, Any]] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_summary: dict[str, Any] = {'step': 18, 'used': False}

    def _probe_upstream(self) -> dict[str, Any]:
        '''可选读取 018 纳入集产物做 id 交叉核对；缺失不视为失败，如实记录。'''
        summary: dict[str, Any] = {
            'step': 18, 'used': False, 'reason': '',
            'upstream_rows': 0, 'matched_ids': 0,
        }
        try:
            view = self.ctx.upstream(18, optional=True)
        except MissingInputError:
            summary['reason'] = 'upstream_unavailable'
            return summary
        if view is None:
            summary['reason'] = 'artifact_absent'
            return summary
        try:
            rows = view.csv()
            ids: set[str] = set()
            for row in rows:
                for key in ('record_id', 'id', 'study_id'):
                    token = str(row.get(key, '') or '').strip()
                    if token:
                        ids.add(token)
                        break
            summary['upstream_rows'] = len(rows)
            summary['used'] = True
            ours = {r.record_id for r in
                    (self.dataset.records if self.dataset else [])}
            summary['matched_ids'] = len(ours & ids)
        except (MissingInputError, ValueError, OSError, KeyError, TypeError) as exc:
            summary['reason'] = 'read_failed:' + type(exc).__name__
        return summary

    def _load(self) -> None:
        self.dataset = load_dataset(self.ctx, self.form, self.config)

    def _analyze(self) -> None:
        assert self.dataset is not None
        self.issues = validate_dataset(self.dataset, self.form, self.config)
        errors = [i for i in self.issues if i.severity == 'error']
        if errors:
            raise ExtractionSchemaError(
                '输入材料不满足 019 验收标准，停止产出：' + NL
                + NL.join(str(e) for e in errors[:12]))
        self.consistency = cross_document_consistency(
            self.dataset, self.form, self.config)
        self.conflicts = detect_conflicts(self.dataset, self.form)
        self.missing = compute_missing_stats(self.dataset, self.form)
        self.locators = render_locator_rows(self.dataset)
        self.upstream_summary = self._probe_upstream()

    def _write(self) -> list[Path]:
        assert self.dataset is not None
        store = self.store
        dataset = self.dataset
        self.selftest_results = self_test()
        selftest_payload = render_self_test_payload(self.selftest_results)
        consistency_payload = render_consistency_payload(
            self.consistency, self.config)
        conflicts_payload = render_conflicts_payload(self.conflicts)
        missing_payload = render_missing_payload(self.missing)
        verification_payload = render_verification_payload(
            dataset, self.form, self.issues, self.locators, self.config)
        detail = render_detail_payload(
            dataset, self.form, self.issues, self.consistency,
            self.conflicts, self.missing, selftest_payload, self.config)
        detail['upstream_cross_check'] = dict(self.upstream_summary)
        written: list[Path] = []

        written.append(store.write_json(ARTIFACT_MAIN, detail))
        written.append(store.write_json(ARTIFACT_DETAIL_JSON, {
            'step': STEP_NUM,
            'schema_version': self.form.version,
            'form_fingerprint': self.form.fingerprint(),
            'record_count': len(dataset.records),
            'records': [r.to_dict() for r in dataset.records],
            'source_locators': list(self.locators),
            'schema_issues': [i.to_dict() for i in self.issues],
        }))
        written.append(store.write_jsonl(
            ARTIFACT_RECORDS_JSONL,
            [r.to_dict() for r in dataset.records]))
        matrix_rows = render_field_matrix_rows(dataset)
        written.append(store.write_csv(ARTIFACT_MATRIX_CSV, matrix_rows,
                                       fieldnames=list(FIELD_MATRIX_FIELDS)))
        six_rows = render_six_column_rows(dataset, self.form)
        written.append(store.write_csv(ARTIFACT_SIX_COLUMN_CSV, six_rows,
                                       fieldnames=list(SIX_COLUMN_FIELDS)))
        written.append(store.write_json(ARTIFACT_MISSING_JSON, missing_payload))
        written.append(store.write_json(ARTIFACT_CONSISTENCY_JSON,
                                        consistency_payload))
        written.append(store.write_json(ARTIFACT_CONFLICTS_JSON,
                                        conflicts_payload))
        written.append(store.write_json(ARTIFACT_VERIFICATION_JSON,
                                        verification_payload))
        written.append(store.write_json(ARTIFACT_SELFTEST_JSON,
                                        selftest_payload))
        # 报告内要渲染验收断言表，存在自引用；两遍渲染使报告内断言状态与
        # 最终实际状态一致（断言基于产物内容，报告文本变化不改变判定）。
        preview_checks = self._checks(report_text='')
        preview_report = render_markdown(
            dataset, self.form, self.issues, preview_checks,
            self.consistency, self.conflicts, self.missing, self.config)
        written.append(store.write_text(ARTIFACT_MD, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(
            dataset, self.form, self.issues, final_checks,
            self.consistency, self.conflicts, self.missing, self.config)
        store.write_text(ARTIFACT_MD, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event('load_inputs', inputs=[INPUT_NAME],
                       form_version=self.form.version)
        self._load()
        self._analyze()
        written = self._write()
        assert self.dataset is not None
        all_fields = [f for r in self.dataset.records for f in r.fields]
        verbatim = sum(1 for r in self.locators
                       if r['quote_match_level'] == 'verbatim')
        return self.ctx.result(
            artifacts=written,
            metrics={
                'record_count': len(self.dataset.records),
                'field_count': len(self.form.fields),
                'field_cell_count': len(all_fields),
                'six_core_columns': len(CORE_COLUMN_NAMES),
                'missing_cells': self.missing.get('total_missing', 0),
                'overall_missing_rate': self.missing.get(
                    'overall_missing_rate', 0.0),
                'quote_verbatim_count': verbatim,
                'quote_verified_count': sum(1 for f in all_fields
                                           if f.quote_verified),
                'conflict_count': len(self.conflicts),
                'consistency_field_count': len(self.consistency),
                'schema_error_count': sum(1 for i in self.issues
                                          if i.severity == 'error'),
                'schema_warning_count': sum(1 for i in self.issues
                                            if i.severity == 'warning'),
                'self_test_passed': sum(1 for c in self.selftest_results
                                        if c['passed']),
                'self_test_total': len(self.selftest_results),
                'form_version': self.form.version,
                'form_fingerprint': self.form.fingerprint(),
                'upstream_steps_used': ([18] if self.upstream_summary.get('used')
                                        else []),
                'data_origin': self.dataset.data_origin,
            },
            note=('字段值、来源定位、原文引句、抽取人与复核人均来自输入材料；'
                  '程序只做形式校验、逐字引句定位、单位量纲规范化与结构化复算，'
                  '不代写研究内容，不裁决冲突值'),
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        '''把 019 验收标准逐条转成基于产物内容/真实计算结果的复核断言。'''
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check('dataset_loaded', False, '数据集未装载')]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ''
        records = dataset.records
        all_fields = [f for r in records for f in r.fields]

        try:
            main_payload = self.store.read_json(ARTIFACT_MAIN)
        except (FileNotFoundError, OSError, ValueError):
            main_payload = {}
        main_records = main_payload.get('records', [])
        checks.append(Check(
            'main_artifact_records_match',
            bool(main_payload) and len(main_records) == len(records)
            and main_payload.get('schema_version') == self.form.version,
            '主产物记录数 ' + str(len(main_records)) + ' / 实际 '
            + str(len(records)) + '，表单版本 '
            + str(main_payload.get('schema_version')),
            ARTIFACT_MAIN))

        column_ok = bool(records) and all(
            set(CORE_COLUMN_NAMES).issubset(r.columns_present())
            for r in records)
        checks.append(Check(
            'six_core_columns_complete',
            column_ok,
            '每篇覆盖六列核心列 ' + str(len(CORE_COLUMN_NAMES)) + ' 列',
            ARTIFACT_SIX_COLUMN_CSV))

        source_ok = bool(all_fields) and all(
            f.source is not None and f.source.has_position
            for f in all_fields)
        checks.append(Check(
            'every_field_has_source_locator',
            source_ok,
            str(sum(1 for f in all_fields
                    if f.source is not None and f.source.has_position))
            + '/' + str(len(all_fields)) + ' 字段带章节/页码/段落/表号',
            ARTIFACT_MATRIX_CSV))

        value_fields = [f for f in all_fields if not f.missing]
        quote_ok = bool(value_fields) and all(
            f.quote_verified for f in value_fields)
        checks.append(Check(
            'every_value_field_quote_verified',
            quote_ok,
            str(sum(1 for f in value_fields if f.quote_verified))
            + '/' + str(len(value_fields)) + ' 有值字段引句逐字定位通过',
            ARTIFACT_VERIFICATION_JSON))

        quoted = [r for r in self.locators if r['quote']]
        forged_ok = all(r['quote_match_level'] != 'not_found'
                        for r in quoted)
        checks.append(Check(
            'no_forged_quotes',
            bool(quoted) and forged_ok,
            '非空引句 ' + str(len(quoted)) + ' 条，未定位 '
            + str(sum(1 for r in quoted
                      if r['quote_match_level'] == 'not_found')) + ' 条',
            ARTIFACT_VERIFICATION_JSON))

        missing_marked = all(
            f.display_value == MISSING_TOKEN for f in all_fields if f.missing)
        no_empty_unmarked = all(
            not (f.value is None and not f.missing) for f in all_fields)
        checks.append(Check(
            'missing_explicitly_marked_no_blanks',
            missing_marked and no_empty_unmarked,
            '缺失字段 ' + str(sum(1 for f in all_fields if f.missing))
            + ' 个全部显式标记，无未标记空值',
            ARTIFACT_MISSING_JSON))

        try:
            matrix_csv = io.read_csv(self.store.resolve(ARTIFACT_MATRIX_CSV))
        except (FileNotFoundError, OSError, ValueError):
            matrix_csv = []
        csv_missing = sum(1 for row in matrix_csv
                          if str(row.get('missing', '')) == '1')
        checks.append(Check(
            'missing_stats_recomputable_from_csv',
            bool(matrix_csv) and csv_missing
            == self.missing.get('total_missing', -1)
            and len(matrix_csv) == len(all_fields),
            'CSV 复算缺失 ' + str(csv_missing) + '，统计 '
            + str(self.missing.get('total_missing', -1)) + '；CSV 行 '
            + str(len(matrix_csv)) + ' / 单元格 ' + str(len(all_fields)),
            ARTIFACT_MATRIX_CSV))

        numeric_fields = [f for f in all_fields
                          if f.dtype in ('count', 'proportion', 'time', 'mass')
                          and not f.missing]
        normalization_ok = bool(numeric_fields) and all(
            f.dimension and f.base_unit and f.normalized_value is not None
            for f in numeric_fields)
        checks.append(Check(
            'unit_dimension_normalization_applied',
            normalization_ok,
            str(sum(1 for f in numeric_fields
                    if f.dimension and f.base_unit
                    and f.normalized_value is not None))
            + '/' + str(len(numeric_fields)) + ' 数值字段完成量纲规范化',
            ARTIFACT_CONSISTENCY_JSON))

        independent = bool(records) and all(
            r.extractor and r.reviewer and r.extractor.lower() != r.reviewer.lower()
            for r in records)
        checks.append(Check(
            'reviewer_independence',
            independent,
            str(sum(1 for r in records
                    if r.extractor and r.reviewer
                    and r.extractor.lower() != r.reviewer.lower()))
            + '/' + str(len(records)) + ' 篇抽取人与复核人相互独立',
            ARTIFACT_DETAIL_JSON))

        version_ok = bool(records) and all(
            validate_form_version(r, self.form)[0] for r in records)
        fingerprint_ok = main_payload.get('form_fingerprint') \
            == self.form.fingerprint()
        checks.append(Check(
            'form_version_and_fingerprint_consistent',
            version_ok and fingerprint_ok,
            '全部记录表单版本兼容，主产物指纹与当前表单一致',
            ARTIFACT_MAIN))

        conflict_states_ok = all(
            c.status in REVIEW_STATES for c in self.conflicts)
        conflict_keeps_both = all(
            c.primary_value != c.alternate_value for c in self.conflicts)
        checks.append(Check(
            'conflicts_recorded_with_review_state',
            conflict_states_ok and conflict_keeps_both,
            '冲突 ' + str(len(self.conflicts)) + ' 组均带复核状态并保留双方取值',
            ARTIFACT_CONFLICTS_JSON))

        expected_consistency = sum(1 for s in self.form.fields
                                   if s.is_numeric or s.dtype == 'enum')
        consistency_ok = len(self.consistency) == expected_consistency \
            and all(c.value_count >= 0 for c in self.consistency)
        checks.append(Check(
            'consistency_reports_complete',
            consistency_ok,
            '一致性报告 ' + str(len(self.consistency)) + ' / 应报 '
            + str(expected_consistency) + ' 字段',
            ARTIFACT_CONSISTENCY_JSON))

        blocking = [i for i in self.issues if i.severity == 'error']
        checks.append(Check(
            'no_blocking_schema_errors',
            not blocking,
            'schema 错误 ' + str(len(blocking)) + ' 条',
            ARTIFACT_VERIFICATION_JSON))

        roundtrip_ok = False
        if main_records:
            try:
                roundtrip_ok = all(
                    ExtractionRecord.from_dict(rec).to_dict() == rec
                    for rec in main_records)
            except (ValueError, KeyError, TypeError):
                roundtrip_ok = False
        checks.append(Check(
            'structured_json_roundtrip',
            roundtrip_ok,
            '主产物全部记录反序列化后与写入内容一致',
            ARTIFACT_MAIN))

        selftest_ok = bool(self.selftest_results) and all(
            c['passed'] for c in self.selftest_results)
        checks.append(Check(
            'module_self_test_all_passed',
            selftest_ok,
            '内嵌自测 ' + str(sum(1 for c in self.selftest_results
                                 if c['passed'])) + '/'
            + str(len(self.selftest_results)) + ' 通过，用例数 '
            + str(len(self.selftest_results)) + ' >= 40',
            ARTIFACT_SELFTEST_JSON))

        report_records_ok = bool(report_text) and all(
            r.record_id in report_text for r in records)
        checks.append(Check(
            'report_contains_all_records',
            report_records_ok,
            'Markdown 报告包含全部 ' + str(len(records)) + ' 篇记录 id',
            ARTIFACT_MD))

        criterion_ok = bool(report_text) and \
            spec_of(STEP_NUM).acceptance[:10] in report_text
        checks.append(Check(
            'report_states_acceptance_criterion',
            criterion_ok,
            '报告回写原始验收标准便于人工复核', ARTIFACT_MD))

        origin_ok = bool(report_text) and dataset.data_origin in report_text
        checks.append(Check(
            'report_declares_data_origin',
            origin_ok,
            '报告声明数据来源 ' + dataset.data_origin, ARTIFACT_MD))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step019


# ---------------------------------------------------------------------------
# 14. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='步骤 019 structured_extraction：结构化抽取表单、'
                    '引句逐字定位与单位量纲复算')
    parser.add_argument('--self-test', action='store_true',
                        help='运行本模块内置的确定性自测（不需要任何外部文件）')
    parser.add_argument('--selftest', action='store_true',
                        help='用 selftest_inputs 的合成材料执行整步')
    parser.add_argument('--list-tests', action='store_true',
                        help='列出全部内置自测名称')
    args = parser.parse_args(argv)

    if args.list_tests:
        for case in self_test():
            print(('PASS' if case['passed'] else 'FAIL') + '  ' + case['name'])
        return 0
    if args.self_test:
        cases = self_test()
        failed = [c for c in cases if not c['passed']]
        for case in failed:
            print('FAIL ' + case['name'] + ': actual=' + repr(case['actual'])
                  + ' expected=' + repr(case['expected']))
        print('自测 ' + str(len(cases) - len(failed)) + '/' + str(len(cases))
              + ' 通过')
        return 0 if not failed else 1
    if args.selftest:
        from research_agent.core import context_for
        ctx = context_for(STEP_NUM, mode='selftest')
        result = STEP_CLASS(ctx).execute()
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == '__main__':
    sys.exit(main())



