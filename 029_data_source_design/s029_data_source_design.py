# -*- coding: utf-8 -*-
"""步骤 029/100 · data_source_design（数据来源设计与采集协议）。

规格（唯一来源：项目根 steps_data.py 的 num=29 条目，本模块不复制假规格）：
    职责  : 确定数据来源与采集方式
    输入  : 028（条件矩阵），并需研究者录入的数据源清单与 026 变量表镜像
    输出  : 数据来源清单 + 采集协议
    产物  : outputs/029_data_plan.md
    验收  : 来源合法可核（许可/伦理）；采集字段与 026 变量一一对应

本模块做的是一件真实、有限、可验证的软件工作：**把「数据源清单 + 采集
字段 + 026 变量表 + 许可证/伦理元数据」变成带 schema、带合法可核校验、
带伦理触发器判定、带变量一一对应双向校验、带可靠性分级、带程序化验收的
结构化数据来源设计与采集协议记录**。所有来源、字段、变量、许可证、审批号
均来自 ``selftest_inputs/029_input.json``（自检）或 ``inputs/029_input.json``
（真实），程序只做解析、校验、复算与渲染。

它明确不做、也绝不伪装做的事：
    * 不代替研究者决定要采集哪些数据源，不生成「看起来合理」的来源名称、
      许可证或伦理审批号。缺输入即由框架抛 EvidenceError 阻塞，绝不兜底造数。
    * 不把「许可证标识存在于允许枚举、审批号格式合法」谎称为「已完成法务/
      伦理委员会审批」。``requires_human = True``；程序只做标识符级与规则级
      核验，报告显式写出核验层级，把最终审批保留给人工。
    * 不把「字段与变量名字对上了」谎称为「数据已经采集完成」。一一对应校验
      只判定设计层的映射完整性与类型/单位/取值范围一致性。
    * 不擅自删除疑似重复来源。去重结果只作为「交人工核实的疑似重复」列出，
      不改动主数据，避免破坏变量映射的可追溯性。
    * 不把合成自检材料冒充真实科研证据。自检模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明；可选上游 026/028 缺失时
      如实记录，不当作失败，也不凭空补写上游内容。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包。文本规范化、标识符解析、许可证
别名归一、伦理审批号格式校验、编辑距离与 Jaro-Winkler、FNV-1a 指纹、字段
取值范围签名、伦理触发器规则引擎、合法可核校验、双向映射、来源判重、
可靠性分级、采样/脱敏计划校验、多格式渲染与确定性自测，全部在本文件内
用标准库真实实现。可直接单跑：

    python 029_data_source_design/s029_data_source_design.py --self-test
    python 029_data_source_design/s029_data_source_design.py --list-tests
    python 029_data_source_design/s029_data_source_design.py --selftest
    python -m research_agent run 029 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（029_data_source_design/），不是 Python 包。
# 加入项目根，使 `python 029_data_source_design/s029_data_source_design.py
# --self-test` 独立运行时仍能导入 research_agent 框架。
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
# 0. 常量与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 29
SLUG = "data_source_design"
INPUT_NAME = "029_input"

# 主产物名与 spec_of(STEP_NUM).artifact_rel 严格一致；在 self_test 中断言相等。
ARTIFACT_MD = "029_data_plan.md"
ARTIFACT_PLAN_JSON = "029_data_plan.json"
ARTIFACT_SOURCES_CSV = "029_sources.csv"
ARTIFACT_FIELDS_CSV = "029_fields.csv"
ARTIFACT_COMPLIANCE_CSV = "029_compliance.csv"
ARTIFACT_RELIABILITY_CSV = "029_reliability.csv"
ARTIFACT_MAPPING_JSON = "029_variable_mapping.json"
ARTIFACT_ETHICS_JSON = "029_ethics_triggers.json"
ARTIFACT_CHECKLIST_JSON = "029_compliance_checklist.json"
ARTIFACT_SELFTEST = "029_self_test.json"
ARTIFACT_VERIFICATION = "029_verification.json"

# CSV 表头（固定顺序，保证字节级可复现）
SOURCE_CSV_FIELDS = (
    "id", "name", "type", "provider", "license_id", "license_normalized",
    "ethics_approval_no", "acquisition_method", "verifiable_ref",
    "update_frequency", "retention_period", "field_count",
    "contains_human_subjects", "contains_animal_data",
    "contains_sensitive_data", "privacy_basis", "compliance_status",
)
FIELD_CSV_FIELDS = (
    "source_id", "field_id", "name", "maps_to", "data_type", "unit",
    "value_range", "allowed_values", "nullable", "pii_flag",
    "consistent_with_variable",
)
COMPLIANCE_CSV_FIELDS = (
    "source_id", "license_allowed", "ethics_required", "ethics_valid",
    "violation_count", "violation_codes", "status",
)
RELIABILITY_CSV_FIELDS = (
    "source_id", "score", "tier", "source_type_base", "license_score",
    "update_score", "ethics_governance", "verifiable_reference",
)

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 方法学参数默认值：均可通过 ctx.config_value(key, default) 覆盖。
DEFAULT_DEDUP_THRESHOLD = 0.92
DEFAULT_TIER_A = 0.80
DEFAULT_TIER_B = 0.62
DEFAULT_TIER_C = 0.42
DEFAULT_MIN_VARIABLES = 1
DEFAULT_MIN_SOURCES = 1
MIN_NAME_CHARS = 2

# 允许的许可证枚举：合法可核校验的基准。任何来源的 license_id 归一后
# 不在此集合内即判不合规（LICENSE_NOT_ALLOWED）。这是「来源合法可核」的
# 第一条机器可判规则；保留人工复核，程序不声称已完成法务审查。
ALLOWED_LICENSES = frozenset({
    "CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "CC-BY-NC-4.0",
    "CC-BY-ND-4.0", "ODbL-1.0", "OGL-3.0", "MIT", "Apache-2.0",
    "GPL-3.0", "BSD-3-Clause", "public-domain", "internal-approved",
    "institutional-license", "publisher-permission",
})

# 常见许可证别名 -> 允许枚举内的规范名（键为折叠后的小写连字符形式）。
LICENSE_ALIASES: dict[str, str] = {
    "cc0": "CC0-1.0", "cc-zero": "CC0-1.0", "creativecommons-zero": "CC0-1.0",
    "pd": "public-domain", "public-domain": "public-domain",
    "ccby": "CC-BY-4.0", "cc-by": "CC-BY-4.0", "cc-by-4": "CC-BY-4.0",
    "ccbysa": "CC-BY-SA-4.0", "cc-by-sa": "CC-BY-SA-4.0",
    "ccbync": "CC-BY-NC-4.0", "cc-by-nc": "CC-BY-NC-4.0",
    "ccbynd": "CC-BY-ND-4.0", "cc-by-nd": "CC-BY-ND-4.0",
    "odbl": "ODbL-1.0", "ogl": "OGL-3.0", "ogl-3": "OGL-3.0",
    "open-government-licence": "OGL-3.0",
    "mit-license": "MIT", "apache": "Apache-2.0", "apache-2": "Apache-2.0",
    "gpl": "GPL-3.0", "bsd": "BSD-3-Clause",
    "internal": "internal-approved", "institution": "institutional-license",
}

# 可靠性分级里「许可证类别」贡献的分值（可复算）。
LICENSE_RELIABILITY: dict[str, float] = {
    "CC0-1.0": 0.25, "public-domain": 0.25,
    "CC-BY-4.0": 0.22, "CC-BY-SA-4.0": 0.22, "ODbL-1.0": 0.22,
    "OGL-3.0": 0.22, "MIT": 0.22, "Apache-2.0": 0.22,
    "BSD-3-Clause": 0.22, "GPL-3.0": 0.20,
    "CC-BY-NC-4.0": 0.16, "CC-BY-ND-4.0": 0.14,
    "institutional-license": 0.14, "publisher-permission": 0.12,
    "internal-approved": 0.12,
}

# 来源类型枚举与其可靠性基础分（合计与其余分量上限之和为 1.0）。
SOURCE_TYPES = frozenset({
    "public_dataset", "institutional_database", "registry",
    "administrative_record", "benchmark", "survey", "sensor_log",
    "self_collected", "web_scrape", "simulation",
})
SOURCE_TYPE_BASE: dict[str, float] = {
    "public_dataset": 0.30, "institutional_database": 0.28,
    "registry": 0.27, "administrative_record": 0.26,
    "benchmark": 0.22, "survey": 0.18, "sensor_log": 0.18,
    "self_collected": 0.15, "web_scrape": 0.10, "simulation": 0.08,
}

# 数据类型 / 变量角色 / 采集方式 / 更新频率枚举。
DATA_TYPES = frozenset({
    "int", "float", "str", "text", "bool", "date", "datetime",
    "enum", "category", "id", "binary",
})
VARIABLE_ROLES = frozenset({
    "IV", "DV", "control", "confounder", "covariate", "metric",
})
ACQUISITION_METHODS = frozenset({
    "REST API", "bulk_download", "database_query", "manual_entry",
    "survey_collection", "sensor_export", "web_crawl", "file_transfer",
    "third_party_export",
})
UPDATE_FREQUENCIES = frozenset({
    "static", "daily", "weekly", "monthly", "quarterly", "annual",
    "irregular", "real_time", "on_demand",
})
UPDATE_SCORE: dict[str, float] = {
    "real_time": 0.20, "daily": 0.18, "weekly": 0.16,
    "monthly": 0.14, "quarterly": 0.12, "annual": 0.09,
    "on_demand": 0.08, "static": 0.10, "irregular": 0.04,
}

# 采样 / 脱敏方法枚举。
SAMPLING_METHODS = frozenset({
    "full_census", "simple_random", "stratified", "systematic",
    "cluster", "convenience", "time_window",
})
DESENSITIZATION_METHODS = frozenset({
    "pseudonymization", "hashing", "aggregation", "redaction",
    "k-anonymity", "differential-privacy", "tokenization", "not-required",
})

# 伦理触发器：由输入特征触发；触发即要求伦理审批号（含人类受试/敏感数据时
# 缺审批号直接判不合规）。隐私依据属于需记录依据的类别时也触发。
ETHICS_TRIGGER_KEYS = (
    "ANIMAL", "HUMAN_SUBJECTS", "PRIVACY_LEGAL_BASIS", "SENSITIVE_DATA",
)
PRIVACY_BASES_REQUIRING_REVIEW = frozenset({
    "consent", "legal_obligation", "legitimate_interest",
    "public_interest", "public_task",
})

RELIABILITY_TIERS = ("A", "B", "C", "D")
COMPLIANCE_STATUSES = ("compliant", "non_compliant")

# 单位别名归一表：不同写法收敛到同一规范单位，便于字段/变量一致性比较。
UNIT_ALIASES: dict[str, str] = {
    "percent": "%", "percentage": "%", "pct": "%", "％": "%",
    "years": "年", "year": "年", "yrs": "年",
    "count": "条", "records": "条", "items": "条", "条数": "条",
    "seconds": "s", "sec": "s", "s.": "s",
    "utc": "UTC", "iso8601": "UTC", "iso-8601": "UTC",
    "none": "", "n/a": "", "unitless": "", "无": "",
}

# 编译期正则。
ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,15}$")
ETHICS_APPROVAL_PATTERN = re.compile(
    r"^(?:IRB|IACUC|ERC|REC|HREC|CREC|RERC|ETH)-[12]\d{3}-\d{3,6}$",
    re.IGNORECASE,
)
RETENTION_PATTERN = re.compile(
    r"^(?:P\d+[YMWD]|\d+\s*(?:years?|months?|days?)|permanent|until_project_end)$",
    re.IGNORECASE,
)
YEAR_PATTERN = re.compile(r"^(19|20)\d{2}$")
ISO_DATE_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
SLASH_DATE_PATTERN = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")
ISO_MONTH_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})$")
CN_DATE_PATTERN = re.compile(r"^(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?$")

WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
CJK_RANGE = re.compile(r"[\u4e00-\u9fff]")
PUNCTUATION_TABLE = str.maketrans({c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})
HEX64_PATTERN = re.compile(r"^[0-9a-f]{16}$")


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class DataSourceSchemaError(ValueError):
    """数据源/字段/变量记录不符合 schema（结构、必填项或枚举非法）。"""


class LicenseComplianceError(ValueError):
    """许可证或伦理审批相关的合法可核校验无法完成或输入自相矛盾。"""


class EthicsApprovalError(ValueError):
    """伦理触发器判定所需的输入特征不可用或审批号格式无法解析。"""


class VariableMappingError(ValueError):
    """采集字段与 026 变量进行一一对应校验时输入结构不完整。"""


class RenderingError(ValueError):
    """产物渲染所需的结构化结果缺失或类型不符。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过（仅用于 self_test 内部显式抛出）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class VariableDef:
    """026 变量表中的一条变量定义（作为采集字段的对照基准）。"""

    variable_id: str = ""
    name: str = ""
    role: str = ""
    data_type: str = ""
    unit: str = ""
    value_range: dict[str, Any] = field(default_factory=dict)
    allowed_values: list[str] = field(default_factory=list)
    measurement: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "variable_id": self.variable_id,
            "name": self.name,
            "role": self.role,
            "data_type": self.data_type,
            "unit": self.unit,
            "value_range": dict(self.value_range),
            "allowed_values": list(self.allowed_values),
            "measurement": self.measurement,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VariableDef":
        allowed = payload.get("allowed_values", [])
        if isinstance(allowed, str):
            allowed = [part.strip() for part in allowed.split(",") if part.strip()]
        raw_range = payload.get("value_range", {})
        return cls(
            variable_id=str(payload.get("variable_id", "")),
            name=str(payload.get("name", "")),
            role=str(payload.get("role", "")),
            data_type=str(payload.get("data_type", "")),
            unit=str(payload.get("unit", "")),
            value_range=dict(raw_range) if isinstance(raw_range, Mapping) else {},
            allowed_values=[str(x) for x in allowed],
            measurement=str(payload.get("measurement", "")),
            description=str(payload.get("description", "")),
        )

    @property
    def normalized_type(self) -> str:
        return self.data_type.strip().lower()

    @property
    def normalized_unit(self) -> str:
        return normalize_unit(self.unit)

    @property
    def range_signature(self) -> str:
        return range_signature(self.data_type, self.value_range, self.allowed_values)


@dataclass
class FieldDef:
    """一个数据源里的采集字段，通过 maps_to 指向 026 变量。"""

    field_id: str = ""
    name: str = ""
    maps_to: str = ""
    data_type: str = ""
    unit: str = ""
    value_range: dict[str, Any] = field(default_factory=dict)
    allowed_values: list[str] = field(default_factory=list)
    nullable: bool = False
    pii_flag: bool = False
    source_id: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "field_id": self.field_id,
            "name": self.name,
            "maps_to": self.maps_to,
            "data_type": self.data_type,
            "unit": self.unit,
            "value_range": dict(self.value_range),
            "allowed_values": list(self.allowed_values),
            "nullable": bool(self.nullable),
            "pii_flag": bool(self.pii_flag),
            "source_id": self.source_id,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FieldDef":
        allowed = payload.get("allowed_values", [])
        if isinstance(allowed, str):
            allowed = [part.strip() for part in allowed.split(",") if part.strip()]
        raw_range = payload.get("value_range", {})
        return cls(
            field_id=str(payload.get("field_id", "")),
            name=str(payload.get("name", "")),
            maps_to=str(payload.get("maps_to", "")),
            data_type=str(payload.get("data_type", "")),
            unit=str(payload.get("unit", "")),
            value_range=dict(raw_range) if isinstance(raw_range, Mapping) else {},
            allowed_values=[str(x) for x in allowed],
            nullable=bool(payload.get("nullable", False)),
            pii_flag=bool(payload.get("pii_flag", False)),
            source_id=str(payload.get("source_id", "")),
            description=str(payload.get("description", "")),
        )

    @property
    def normalized_unit(self) -> str:
        return normalize_unit(self.unit)

    @property
    def range_signature(self) -> str:
        return range_signature(self.data_type, self.value_range, self.allowed_values)


@dataclass
class DataSource:
    """一条数据源的完整 schema（含 10 项必填要素与伦理触发特征）。

    必填要素：ID/名称/类型/提供方/许可证标识/伦理审批号(按触发)/获取方式/
    字段清单/更新频率/留存期限。伦理审批号在无触发时可为空，有触发时由合法
    可核校验强制要求。
    """

    id: str = ""
    name: str = ""
    type: str = ""
    provider: str = ""
    license_id: str = ""
    ethics_approval_no: str = ""
    acquisition_method: str = ""
    verifiable_ref: str = ""
    update_frequency: str = ""
    retention_period: str = ""
    fields: list[FieldDef] = field(default_factory=list)
    contains_human_subjects: bool = False
    contains_animal_data: bool = False
    contains_sensitive_data: bool = False
    privacy_basis: str = ""
    sampling_plan: dict[str, Any] = field(default_factory=dict)
    desensitization_plan: dict[str, Any] = field(default_factory=dict)
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "provider": self.provider,
            "license_id": self.license_id,
            "ethics_approval_no": self.ethics_approval_no,
            "acquisition_method": self.acquisition_method,
            "verifiable_ref": self.verifiable_ref,
            "update_frequency": self.update_frequency,
            "retention_period": self.retention_period,
            "fields": [f.to_dict() for f in self.fields],
            "contains_human_subjects": bool(self.contains_human_subjects),
            "contains_animal_data": bool(self.contains_animal_data),
            "contains_sensitive_data": bool(self.contains_sensitive_data),
            "privacy_basis": self.privacy_basis,
            "sampling_plan": dict(self.sampling_plan),
            "desensitization_plan": dict(self.desensitization_plan),
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DataSource":
        raw_fields = payload.get("fields", [])
        if not isinstance(raw_fields, list):
            raise DataSourceSchemaError("DataSource.fields 必须是列表")
        fields = [
            FieldDef.from_dict(f) if isinstance(f, Mapping)
            else FieldDef(field_id=str(f))
            for f in raw_fields
        ]
        return cls(
            id=str(payload.get("id", "")),
            name=str(payload.get("name", "")),
            type=str(payload.get("type", "")),
            provider=str(payload.get("provider", "")),
            license_id=str(payload.get("license_id", "")),
            ethics_approval_no=str(payload.get("ethics_approval_no", "")),
            acquisition_method=str(payload.get("acquisition_method", "")),
            verifiable_ref=str(payload.get("verifiable_ref", "")),
            update_frequency=str(payload.get("update_frequency", "")),
            retention_period=str(payload.get("retention_period", "")),
            fields=fields,
            contains_human_subjects=bool(payload.get("contains_human_subjects", False)),
            contains_animal_data=bool(payload.get("contains_animal_data", False)),
            contains_sensitive_data=bool(payload.get("contains_sensitive_data", False)),
            privacy_basis=str(payload.get("privacy_basis", "")),
            sampling_plan=dict(payload.get("sampling_plan", {}))
            if isinstance(payload.get("sampling_plan", {}), Mapping) else {},
            desensitization_plan=dict(payload.get("desensitization_plan", {}))
            if isinstance(payload.get("desensitization_plan", {}), Mapping) else {},
            notes=str(payload.get("notes", "")),
        )

    @property
    def field_count(self) -> int:
        return len(self.fields)

    @property
    def normalized_license(self) -> str:
        return normalize_license(self.license_id)


@dataclass
class EthicsTrigger:
    """一个数据源的伦理触发器规则引擎评估结果。"""

    source_id: str = ""
    triggered: list[str] = field(default_factory=list)
    requires_approval: bool = False
    approval_present: bool = False
    approval_valid: bool = False
    rationale: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "triggered": list(self.triggered),
            "requires_approval": bool(self.requires_approval),
            "approval_present": bool(self.approval_present),
            "approval_valid": bool(self.approval_valid),
            "rationale": self.rationale,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EthicsTrigger":
        triggered = payload.get("triggered", [])
        if isinstance(triggered, str):
            triggered = [part.strip() for part in triggered.split(",") if part.strip()]
        return cls(
            source_id=str(payload.get("source_id", "")),
            triggered=[str(x) for x in triggered],
            requires_approval=bool(payload.get("requires_approval", False)),
            approval_present=bool(payload.get("approval_present", False)),
            approval_valid=bool(payload.get("approval_valid", False)),
            rationale=str(payload.get("rationale", "")),
        )


@dataclass
class ComplianceRecord:
    """一个数据源的合法可核校验结果（许可证枚举 + 伦理审批必填）。"""

    source_id: str = ""
    license_raw: str = ""
    license_normalized: str = ""
    license_allowed: bool = False
    ethics_required: bool = False
    ethics_approval_present: bool = False
    ethics_approval_valid: bool = False
    ethics_valid: bool = False
    violations: list[dict[str, str]] = field(default_factory=list)
    status: str = "non_compliant"

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "license_raw": self.license_raw,
            "license_normalized": self.license_normalized,
            "license_allowed": bool(self.license_allowed),
            "ethics_required": bool(self.ethics_required),
            "ethics_approval_present": bool(self.ethics_approval_present),
            "ethics_approval_valid": bool(self.ethics_approval_valid),
            "ethics_valid": bool(self.ethics_valid),
            "violations": [dict(v) for v in self.violations],
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ComplianceRecord":
        violations = payload.get("violations", [])
        return cls(
            source_id=str(payload.get("source_id", "")),
            license_raw=str(payload.get("license_raw", "")),
            license_normalized=str(payload.get("license_normalized", "")),
            license_allowed=bool(payload.get("license_allowed", False)),
            ethics_required=bool(payload.get("ethics_required", False)),
            ethics_approval_present=bool(payload.get("ethics_approval_present", False)),
            ethics_approval_valid=bool(payload.get("ethics_approval_valid", False)),
            ethics_valid=bool(payload.get("ethics_valid", False)),
            violations=[dict(v) if isinstance(v, Mapping) else {"message": str(v)}
                        for v in violations],
            status=str(payload.get("status", "non_compliant")),
        )

    @property
    def violation_codes(self) -> list[str]:
        return [str(v.get("code", "")) for v in self.violations]


@dataclass
class MappingResult:
    """采集字段与 026 变量一一对应的双向校验结果。"""

    variable_ids: list[str] = field(default_factory=list)
    field_targets: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    aligned: list[str] = field(default_factory=list)
    duplicate_targets: dict[str, int] = field(default_factory=dict)
    one_to_one: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "variable_ids": list(self.variable_ids),
            "field_targets": list(self.field_targets),
            "missing": list(self.missing),
            "extra": list(self.extra),
            "aligned": list(self.aligned),
            "duplicate_targets": dict(self.duplicate_targets),
            "one_to_one": bool(self.one_to_one),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MappingResult":
        return cls(
            variable_ids=[str(x) for x in payload.get("variable_ids", [])],
            field_targets=[str(x) for x in payload.get("field_targets", [])],
            missing=[str(x) for x in payload.get("missing", [])],
            extra=[str(x) for x in payload.get("extra", [])],
            aligned=[str(x) for x in payload.get("aligned", [])],
            duplicate_targets={str(k): int(v)
                               for k, v in dict(payload.get("duplicate_targets", {})).items()},
            one_to_one=bool(payload.get("one_to_one", False)),
        )


@dataclass
class ReliabilityGrade:
    """一个数据源的可复算可靠性评分与分级。"""

    source_id: str = ""
    score: float = 0.0
    tier: str = "D"
    breakdown: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "score": round(self.score, 6),
            "tier": self.tier,
            "breakdown": dict(self.breakdown),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReliabilityGrade":
        return cls(
            source_id=str(payload.get("source_id", "")),
            score=float(payload.get("score", 0.0)),
            tier=str(payload.get("tier", "D")),
            breakdown={str(k): float(v)
                       for k, v in dict(payload.get("breakdown", {})).items()},
        )


@dataclass
class DataPlan:
    """顶层聚合：项目、026 变量表、数据源清单、血缘与上游状态。"""

    project_title: str = ""
    variables: list[VariableDef] = field(default_factory=list)
    sources: list[DataSource] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""
    config: dict[str, Any] = field(default_factory=dict)
    upstream_status: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "variables": [v.to_dict() for v in self.variables],
            "sources": [s.to_dict() for s in self.sources],
            "data_origin": self.data_origin,
            "notice": self.notice,
            "config": dict(self.config),
            "upstream_status": dict(self.upstream_status),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DataPlan":
        return cls(
            project_title=str(payload.get("project_title", "")),
            variables=[VariableDef.from_dict(v)
                       for v in payload.get("variables", [])],
            sources=[DataSource.from_dict(s)
                     for s in payload.get("sources", [])],
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            config=dict(payload.get("config", {})),
            upstream_status=dict(payload.get("upstream_status", {})),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化、相似度与指纹（内联真实算法）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text).split())


def fold_unicode(text: Any) -> str:
    """NFKD 分解并去掉组合符号，用于标题/名称指纹比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_key(text: Any) -> str:
    """名称指纹：Unicode 折叠 -> 小写 -> 标点转空格 -> 排序词元，用于判重。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    tokens = [t for t in WORD_PATTERN.findall(folded) if t]
    return " ".join(sorted(tokens))


def slugify(text: Any, *, max_length: int = 48) -> str:
    """生成 URL/文件名安全的短标识。"""
    folded = fold_unicode(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return (cleaned[:max_length].rstrip("-") or "unnamed")


def levenshtein(left: Any, right: Any) -> int:
    """标准动态规划编辑距离，空间优化到 O(min(m,n))。"""
    a, b = str(left), str(right)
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
    """1 - 归一化编辑距离，范围 [0,1]。"""
    a, b = str(left), str(right)
    if not a and not b:
        return 1.0
    distance = levenshtein(a, b)
    return max(0.0, 1.0 - distance / max(len(a), len(b)))


def jaro_similarity(left: Any, right: Any) -> float:
    """Jaro 相似度，匹配窗口为 floor(max_len/2)-1。"""
    s1, s2 = str(left), str(right)
    if s1 == s2:
        return 1.0
    len1, len2 = len(s1), len(s2)
    if len1 == 0 or len2 == 0:
        return 0.0
    window = max(0, max(len1, len2) // 2 - 1)
    flags1 = [False] * len1
    flags2 = [False] * len2
    matches = 0
    for i, ch in enumerate(s1):
        low = max(0, i - window)
        high = min(i + window + 1, len2)
        for j in range(low, high):
            if not flags2[j] and s2[j] == ch:
                flags1[i] = True
                flags2[j] = True
                matches += 1
                break
    if matches == 0:
        return 0.0
    seq1 = [s1[i] for i in range(len1) if flags1[i]]
    seq2 = [s2[j] for j in range(len2) if flags2[j]]
    transpositions = sum(1 for a, b in zip(seq1, seq2) if a != b) / 2.0
    return (matches / len1 + matches / len2 +
            (matches - transpositions) / matches) / 3.0


def jaro_winkler(left: Any, right: Any, *, prefix_scale: float = 0.1) -> float:
    """Jaro-Winkler：对共同前缀加权，前缀最长 4 字符。"""
    jaro = jaro_similarity(left, right)
    prefix = 0
    for a, b in zip(str(left)[:4], str(right)[:4]):
        if a != b:
            break
        prefix += 1
    return jaro + prefix * prefix_scale * (1.0 - jaro)


def fnv1a_64(text: Any) -> str:
    """FNV-1a 64 位十六进制指纹，用于来源判重的稳定键。"""
    h = 0xCBF29CE484222325
    for byte in str(text).encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def parse_date(value: Any) -> date:
    """把常见日期写法解析为 date；缺月/缺日按 1 补齐。"""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    text = normalize_whitespace(str(value or ""))
    if not text:
        raise ValueError("日期为空")
    if text[:4].isdigit() and text[4:5] == "-" and "T" in text:
        text = text.split("T", 1)[0]
    patterns: list[tuple[re.Pattern[str], tuple[int, int, int]]] = [
        (ISO_DATE_PATTERN, (1, 2, 3)),
        (SLASH_DATE_PATTERN, (1, 2, 3)),
        (ISO_MONTH_PATTERN, (1, 2, 0)),
        (CN_DATE_PATTERN, (1, 2, 3)),
    ]
    for pattern, order in patterns:
        match = pattern.match(text)
        if not match:
            continue
        year = int(match.group(order[0]))
        month = int(match.group(order[1])) if order[1] else 1
        day = int(match.group(order[2])) if order[2] else 1
        try:
            return date(year, month, day)
        except ValueError as exc:
            raise ValueError(f"非法日期 {text!r}: {exc}") from exc
    if YEAR_PATTERN.match(text):
        return date(int(text), 1, 1)
    raise ValueError(f"不支持的日期写法 {text!r}")


def normalize_license(raw: Any) -> str:
    """把许可证写法归一到允许枚举内的规范名。

    先做小写/连字符折叠，再查别名表，最后按不区分大小写与忽略连字符的方式
    匹配枚举；无法识别时返回去空白的原串（合法可核校验会判不合规）。
    """
    text = normalize_whitespace(raw).strip()
    folded = re.sub(r"-+", "-", re.sub(r"[\s_]+", "-", text.lower())).strip("-")
    if folded in LICENSE_ALIASES:
        return LICENSE_ALIASES[folded]
    compact = folded.replace("-", "")
    for license_name in sorted(ALLOWED_LICENSES):
        candidate = license_name.lower()
        if candidate == folded or candidate.replace("-", "") == compact:
            return license_name
    return text


def license_check(raw: Any, *, allowed: frozenset[str] = ALLOWED_LICENSES) -> dict[str, Any]:
    """合法可核校验第一条：许可证是否属于允许枚举。"""
    text = normalize_whitespace(raw).strip()
    normalized = normalize_license(text)
    is_allowed = normalized in allowed
    if is_allowed:
        reason = "许可证归一后命中允许枚举"
    elif not text:
        reason = "许可证标识为空"
    else:
        reason = "许可证归一后不在允许枚举内，需人工核验来源授权"
    return {
        "license_raw": text,
        "license_normalized": normalized,
        "license_allowed": bool(is_allowed),
        "reason": reason,
    }


def validate_ethics_approval(raw: Any) -> bool:
    """伦理审批号的本地格式校验（格式合法 != 已完成伦理审批）。"""
    text = normalize_whitespace(raw).strip()
    return bool(ETHICS_APPROVAL_PATTERN.match(text))


def validate_id_format(raw: Any) -> bool:
    """变量/字段/数据源 ID 的本地格式校验。"""
    return bool(ID_PATTERN.match(normalize_whitespace(raw).strip()))


def validate_retention_period(raw: Any) -> bool:
    """留存期限写法校验：ISO 周期 / 自然语言年限 / 永久 / 至项目结束。"""
    return bool(RETENTION_PATTERN.match(normalize_whitespace(raw).strip()))


def validate_acquisition_method(raw: Any) -> bool:
    """采集方式是否属于允许枚举。"""
    return normalize_whitespace(raw).strip() in ACQUISITION_METHODS


def normalize_unit(raw: Any) -> str:
    """单位别名归一；空单位返回空串，未知单位保留原串。"""
    text = normalize_whitespace(raw).strip()
    if not text:
        return ""
    return UNIT_ALIASES.get(text.lower(), text)


def range_signature(data_type: Any, value_range: Any,
                    allowed_values: Any = ()) -> str:
    """把「类型 + 取值范围 + 枚举取值」折叠成可比较的规范签名字符串。

    用于字段与变量定义一致性校验：签名相等即视为类型/范围一致。数值边界按
    字符串比较（保留录入精度），枚举取值排序后拼接，避免顺序差异误判。
    """
    dtype = str(data_type).strip().lower()
    vr = dict(value_range) if isinstance(value_range, Mapping) else {}
    lower = str(vr.get("min", "")) if vr.get("min", "") is not None else ""
    upper = str(vr.get("max", "")) if vr.get("max", "") is not None else ""
    allowed = allowed_values if isinstance(allowed_values, (list, tuple)) else []
    allowed_text = ",".join(sorted(str(x) for x in allowed))
    return f"{dtype}|{lower}|{upper}|{allowed_text}"


# ---------------------------------------------------------------------------
# 4. 输入解析：把录入材料严格类型化（缺字段即抛错，绝不补写）
# ---------------------------------------------------------------------------


def build_variable(raw: Any, *, index: int) -> VariableDef:
    """把输入里的一条 026 变量定义转成严格类型化的 VariableDef。"""
    if not isinstance(raw, Mapping):
        raise DataSourceSchemaError(f"variables[{index}] 必须是对象")
    required = ("variable_id", "name", "role", "data_type")
    missing = [k for k in required
               if k not in raw or str(raw.get(k, "")).strip() == ""]
    if missing:
        raise DataSourceSchemaError(f"variables[{index}] 缺必填字段 {missing}")
    vid = normalize_whitespace(raw["variable_id"]).strip()
    if not validate_id_format(vid):
        raise DataSourceSchemaError(f"variables[{index}].variable_id 格式非法: {vid!r}")
    role = normalize_whitespace(raw["role"]).strip()
    if role not in VARIABLE_ROLES:
        raise DataSourceSchemaError(
            f"variables[{index}].role 不在 {sorted(VARIABLE_ROLES)}: {role!r}")
    dtype = normalize_whitespace(raw["data_type"]).strip().lower()
    if dtype not in DATA_TYPES:
        raise DataSourceSchemaError(
            f"variables[{index}].data_type 不在 {sorted(DATA_TYPES)}: {dtype!r}")
    return VariableDef(
        variable_id=vid,
        name=normalize_whitespace(raw["name"]).strip(),
        role=role,
        data_type=dtype,
        unit=normalize_whitespace(raw.get("unit", "")).strip(),
        value_range=dict(raw.get("value_range", {}))
        if isinstance(raw.get("value_range", {}), Mapping) else {},
        allowed_values=[str(x) for x in raw.get("allowed_values", [])]
        if isinstance(raw.get("allowed_values", []), (list, tuple)) else [],
        measurement=normalize_whitespace(raw.get("measurement", "")).strip(),
        description=normalize_whitespace(raw.get("description", "")).strip(),
    )


def build_field(raw: Any, *, source_id: str, index: int) -> FieldDef:
    """把输入里的一条采集字段转成严格类型化的 FieldDef。"""
    if not isinstance(raw, Mapping):
        raise DataSourceSchemaError(f"数据源 {source_id} fields[{index}] 必须是对象")
    required = ("field_id", "name", "maps_to", "data_type")
    missing = [k for k in required
               if k not in raw or str(raw.get(k, "")).strip() == ""]
    if missing:
        raise DataSourceSchemaError(
            f"数据源 {source_id} fields[{index}] 缺必填字段 {missing}")
    fid = normalize_whitespace(raw["field_id"]).strip()
    if not validate_id_format(fid):
        raise DataSourceSchemaError(
            f"数据源 {source_id} fields[{index}].field_id 格式非法: {fid!r}")
    maps_to = normalize_whitespace(raw["maps_to"]).strip()
    dtype = normalize_whitespace(raw["data_type"]).strip().lower()
    if dtype not in DATA_TYPES:
        raise DataSourceSchemaError(
            f"数据源 {source_id} fields[{index}].data_type 非法: {dtype!r}")
    return FieldDef(
        field_id=fid,
        name=normalize_whitespace(raw["name"]).strip(),
        maps_to=maps_to,
        data_type=dtype,
        unit=normalize_whitespace(raw.get("unit", "")).strip(),
        value_range=dict(raw.get("value_range", {}))
        if isinstance(raw.get("value_range", {}), Mapping) else {},
        allowed_values=[str(x) for x in raw.get("allowed_values", [])]
        if isinstance(raw.get("allowed_values", []), (list, tuple)) else [],
        nullable=bool(raw.get("nullable", False)),
        pii_flag=bool(raw.get("pii_flag", False)),
        source_id=source_id,
        description=normalize_whitespace(raw.get("description", "")).strip(),
    )


def build_source(raw: Any, *, index: int) -> DataSource:
    """把输入里的一条数据源转成严格类型化的 DataSource（含 10 项要素）。"""
    if not isinstance(raw, Mapping):
        raise DataSourceSchemaError(f"data_sources[{index}] 必须是对象")
    required = (
        "id", "name", "type", "provider", "license_id", "acquisition_method",
        "update_frequency", "retention_period", "fields",
    )
    missing = [k for k in required if k not in raw]
    if missing:
        raise DataSourceSchemaError(f"data_sources[{index}] 缺必填要素 {missing}")
    sid = normalize_whitespace(raw["id"]).strip()
    if not validate_id_format(sid):
        raise DataSourceSchemaError(f"data_sources[{index}].id 格式非法: {sid!r}")
    name = normalize_whitespace(raw["name"]).strip()
    if len(name) < MIN_NAME_CHARS:
        raise DataSourceSchemaError(f"data_sources[{index}].name 过短")
    stype = normalize_whitespace(raw["type"]).strip()
    if stype not in SOURCE_TYPES:
        raise DataSourceSchemaError(
            f"data_sources[{index}].type 不在 {sorted(SOURCE_TYPES)}: {stype!r}")
    method = normalize_whitespace(raw["acquisition_method"]).strip()
    if not validate_acquisition_method(method):
        raise DataSourceSchemaError(
            f"data_sources[{index}].acquisition_method 非法: {method!r}")
    freq = normalize_whitespace(raw["update_frequency"]).strip()
    if freq not in UPDATE_FREQUENCIES:
        raise DataSourceSchemaError(
            f"data_sources[{index}].update_frequency 不在 "
            f"{sorted(UPDATE_FREQUENCIES)}: {freq!r}")
    retention = normalize_whitespace(raw["retention_period"]).strip()
    if not validate_retention_period(retention):
        raise DataSourceSchemaError(
            f"data_sources[{index}].retention_period 格式非法: {retention!r}")
    raw_fields = raw["fields"]
    if not isinstance(raw_fields, list):
        raise DataSourceSchemaError(f"data_sources[{index}].fields 必须是列表")
    fields = [build_field(f, source_id=sid, index=j)
              for j, f in enumerate(raw_fields)]
    return DataSource(
        id=sid,
        name=name,
        type=stype,
        provider=normalize_whitespace(raw["provider"]).strip(),
        license_id=normalize_whitespace(raw["license_id"]).strip(),
        ethics_approval_no=normalize_whitespace(raw.get("ethics_approval_no", "")).strip(),
        acquisition_method=method,
        verifiable_ref=normalize_whitespace(raw.get("verifiable_ref", "")).strip(),
        update_frequency=freq,
        retention_period=retention,
        fields=fields,
        contains_human_subjects=bool(raw.get("contains_human_subjects", False)),
        contains_animal_data=bool(raw.get("contains_animal_data", False)),
        contains_sensitive_data=bool(raw.get("contains_sensitive_data", False)),
        privacy_basis=normalize_whitespace(raw.get("privacy_basis", "")).strip(),
        sampling_plan=dict(raw.get("sampling_plan", {}))
        if isinstance(raw.get("sampling_plan", {}), Mapping) else {},
        desensitization_plan=dict(raw.get("desensitization_plan", {}))
        if isinstance(raw.get("desensitization_plan", {}), Mapping) else {},
        notes=normalize_whitespace(raw.get("notes", "")).strip(),
    )


# ---------------------------------------------------------------------------
# 5. 核心算法：合法可核校验 / 伦理触发器 / 一一对应 / 去重 / 分级
# ---------------------------------------------------------------------------


def evaluate_ethics_triggers(source: DataSource) -> EthicsTrigger:
    """伦理触发器规则引擎：由四类输入特征触发伦理审查要求。

    触发规则（全部为确定性布尔判断，可复算）：
        * contains_human_subjects  -> HUMAN_SUBJECTS
        * contains_animal_data     -> ANIMAL
        * contains_sensitive_data  -> SENSITIVE_DATA
        * privacy_basis 属于需记录依据类别 -> PRIVACY_LEGAL_BASIS
    任一触发即 requires_approval=True；审批号是否存在与格式是否合法分别记录，
    由 validate_source_legality 判定合规与否（含人类受试/敏感数据时缺审批号
    直接判不合规）。
    """
    triggered: list[str] = []
    if source.contains_human_subjects:
        triggered.append("HUMAN_SUBJECTS")
    if source.contains_animal_data:
        triggered.append("ANIMAL")
    if source.contains_sensitive_data:
        triggered.append("SENSITIVE_DATA")
    basis = source.privacy_basis.strip().lower()
    if basis in PRIVACY_BASES_REQUIRING_REVIEW:
        triggered.append("PRIVACY_LEGAL_BASIS")
    triggered = sorted(triggered)
    approval_present = bool(source.ethics_approval_no.strip())
    approval_valid = approval_present and validate_ethics_approval(source.ethics_approval_no)
    if triggered:
        rationale = ("命中特征 " + ", ".join(triggered)
                     + "；" + ("审批号已提供" if approval_present else "缺审批号"))
    else:
        rationale = "未命中人类受试/动物/敏感数据/隐私依据特征，不强制伦理审批号"
    return EthicsTrigger(
        source_id=source.id,
        triggered=triggered,
        requires_approval=bool(triggered),
        approval_present=approval_present,
        approval_valid=approval_valid,
        rationale=rationale,
    )


def validate_source_legality(source: DataSource, trigger: EthicsTrigger,
                             *, allowed: frozenset[str] = ALLOWED_LICENSES) -> ComplianceRecord:
    """合法可核校验：许可证必须属于允许枚举；触发伦理审查时审批号必填。

    缺失伦理审批号（或审批号格式不合规）在含人类受试/敏感数据时直接判
    ``non_compliant``。程序只判定规则与格式，最终审批保留给人工。
    """
    info = license_check(source.license_id, allowed=allowed)
    violations: list[dict[str, str]] = []
    if not info["license_allowed"]:
        violations.append({
            "code": "LICENSE_NOT_ALLOWED",
            "severity": "error",
            "message": (f"许可证 {info['license_raw']!r}（归一为 "
                        f"{info['license_normalized']!r}）不在允许枚举内"),
        })
    approval_present = bool(source.ethics_approval_no.strip())
    approval_valid = approval_present and validate_ethics_approval(source.ethics_approval_no)
    ethics_required = bool(trigger.requires_approval)
    if ethics_required and not (approval_present and approval_valid):
        code = "ETHICS_APPROVAL_MISSING" if not approval_present \
            else "ETHICS_APPROVAL_INVALID"
        violations.append({
            "code": code,
            "severity": "error",
            "message": (f"触发伦理审查（{', '.join(trigger.triggered)}）"
                        "但伦理审批号缺失或格式不合规"),
        })
    ethics_valid = (not ethics_required) or (approval_present and approval_valid)
    status = "compliant" if not violations else "non_compliant"
    return ComplianceRecord(
        source_id=source.id,
        license_raw=info["license_raw"],
        license_normalized=info["license_normalized"],
        license_allowed=bool(info["license_allowed"]),
        ethics_required=ethics_required,
        ethics_approval_present=approval_present,
        ethics_approval_valid=approval_valid,
        ethics_valid=ethics_valid,
        violations=violations,
        status=status,
    )


def collect_variable_index(variables: Sequence[VariableDef]) -> dict[str, VariableDef]:
    """按 variable_id 建立 026 变量索引；重复 id 抛错（不允许含糊基准）。"""
    index: dict[str, VariableDef] = {}
    for variable in variables:
        if variable.variable_id in index:
            raise VariableMappingError(
                f"026 变量 id 重复: {variable.variable_id!r}")
        index[variable.variable_id] = variable
    return index


def collect_field_targets(sources: Sequence[DataSource]) -> dict[str, list[tuple[str, FieldDef]]]:
    """按 maps_to 汇总采集字段；返回 变量id -> [(来源id, 字段)]。"""
    targets: dict[str, list[tuple[str, FieldDef]]] = {}
    for source in sources:
        for fld in source.fields:
            targets.setdefault(fld.maps_to, []).append((source.id, fld))
    return targets


def bidirectional_mapping(variables: Sequence[VariableDef],
                          sources: Sequence[DataSource]) -> MappingResult:
    """采集字段与 026 变量一一对应双向校验。

    双向分别列出：
        * missing : 026 有变量但没有任何采集字段指向它（缺失字段）
        * extra   : 采集字段指向了 026 不存在的变量（多余字段）
        * duplicate_targets : 多个采集字段指向同一变量（破坏一对一）
    三者皆空时 one_to_one=True，即「采集字段与 026 变量一一对应」。
    """
    variable_index = collect_variable_index(variables)
    targets = collect_field_targets(sources)
    variable_ids = sorted(variable_index)
    field_targets = sorted(targets)
    var_set = set(variable_ids)
    target_set = set(field_targets)
    missing = sorted(var_set - target_set)
    extra = sorted(target_set - var_set)
    aligned = sorted(var_set & target_set)
    duplicates = {vid: len(refs) for vid, refs in targets.items()
                  if len(refs) > 1}
    one_to_one = not missing and not extra and not duplicates
    return MappingResult(
        variable_ids=variable_ids,
        field_targets=field_targets,
        missing=missing,
        extra=extra,
        aligned=aligned,
        duplicate_targets=dict(sorted(duplicates.items())),
        one_to_one=bool(one_to_one),
    )


def compare_field_variable(field: FieldDef, variable: VariableDef) -> list[dict[str, str]]:
    """比较单个采集字段与对应 026 变量的类型/单位/取值范围一致性。"""
    mismatches: list[dict[str, str]] = []
    if field.data_type.strip().lower() != variable.data_type.strip().lower():
        mismatches.append({
            "field_id": field.field_id,
            "source_id": field.source_id,
            "maps_to": field.maps_to,
            "dimension": "data_type",
            "field_value": field.data_type,
            "variable_value": variable.data_type,
        })
    if field.normalized_unit != variable.normalized_unit:
        mismatches.append({
            "field_id": field.field_id,
            "source_id": field.source_id,
            "maps_to": field.maps_to,
            "dimension": "unit",
            "field_value": field.unit,
            "variable_value": variable.unit,
        })
    if field.range_signature != variable.range_signature:
        mismatches.append({
            "field_id": field.field_id,
            "source_id": field.source_id,
            "maps_to": field.maps_to,
            "dimension": "value_range",
            "field_value": field.range_signature,
            "variable_value": variable.range_signature,
        })
    return mismatches


def check_field_variable_consistency(variables: Sequence[VariableDef],
                                     sources: Sequence[DataSource]) -> list[dict[str, str]]:
    """对所有能匹配上 026 变量的采集字段做类型/单位/取值范围一致性校验。"""
    variable_index = collect_variable_index(variables)
    results: list[dict[str, str]] = []
    for source in sources:
        for fld in source.fields:
            variable = variable_index.get(fld.maps_to)
            if variable is None:
                continue
            results.extend(compare_field_variable(fld, variable))
    return results


def source_dedup_key(source: DataSource) -> str:
    """来源判重主键：提供方 + 名称 + 类型的规范化拼接，再取 FNV-1a 指纹。"""
    parts = "|".join([
        normalize_key(source.provider),
        normalize_key(source.name),
        normalize_key(source.type),
    ])
    return fnv1a_64(parts)


def deduplicate_sources(sources: Sequence[DataSource], *,
                        threshold: float = DEFAULT_DEDUP_THRESHOLD
                        ) -> tuple[list[DataSource], list[dict[str, Any]]]:
    """来源去重：先按指纹键判重，再对同提供方下名称做 Jaro-Winkler 近似判重。

    疑似重复只记录、不删除主数据（返回保留列表供复核，交人工核实后再处置）。
    """
    kept: list[DataSource] = []
    removed: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    for source in sources:
        key = source_dedup_key(source)
        if key in seen:
            removed.append({
                "source_id": source.id,
                "reason": "duplicate_fingerprint",
                "duplicate_of": kept[seen[key]].id,
                "key": key,
            })
            continue
        fuzzy_hit: tuple[int, float] | None = None
        for i, existing in enumerate(kept):
            if normalize_key(existing.provider) != normalize_key(source.provider):
                continue
            sim = jaro_winkler(normalize_key(source.name),
                               normalize_key(existing.name))
            if sim >= threshold:
                fuzzy_hit = (i, sim)
                break
        if fuzzy_hit is not None:
            i, sim = fuzzy_hit
            removed.append({
                "source_id": source.id,
                "reason": "fuzzy_duplicate",
                "duplicate_of": kept[i].id,
                "similarity": round(sim, 6),
            })
            continue
        seen[key] = len(kept)
        kept.append(source)
    return kept, removed


def reliability_breakdown(source: DataSource, trigger: EthicsTrigger, *,
                          allowed: frozenset[str] = ALLOWED_LICENSES) -> dict[str, float]:
    """可靠性评分的公开可复算分量。

    score = 来源类型基础分 + 许可证类别分 + 更新频率分
            + 伦理治理分(触发且审批不合法时为 0) + 可核引用分
    各分量上限之和为 1.0，故 score ∈ [0, 1]。
    """
    base = SOURCE_TYPE_BASE.get(source.type, 0.08)
    normalized = normalize_license(source.license_id)
    lic = LICENSE_RELIABILITY.get(normalized, 0.0) if normalized in allowed else 0.0
    upd = UPDATE_SCORE.get(source.update_frequency, 0.04)
    ethics_ok = (not trigger.requires_approval) or trigger.approval_valid
    gov = 0.15 if ethics_ok else 0.0
    ref = 0.10 if source.verifiable_ref.strip() else 0.0
    total = round(base + lic + upd + gov + ref, 6)
    return {
        "source_type_base": round(base, 6),
        "license_score": round(lic, 6),
        "update_score": round(upd, 6),
        "ethics_governance": round(gov, 6),
        "verifiable_reference": round(ref, 6),
        "total": total,
    }


def tier_of(score: float, *, a: float = DEFAULT_TIER_A,
            b: float = DEFAULT_TIER_B, c: float = DEFAULT_TIER_C) -> str:
    """按阈值把可靠性分数映射为 A/B/C/D 分级。"""
    if score >= a:
        return "A"
    if score >= b:
        return "B"
    if score >= c:
        return "C"
    return "D"


def grade_reliability(source: DataSource, trigger: EthicsTrigger, *,
                      a: float = DEFAULT_TIER_A, b: float = DEFAULT_TIER_B,
                      c: float = DEFAULT_TIER_C) -> ReliabilityGrade:
    """对单个数据源做可靠性评分与分级。"""
    breakdown = reliability_breakdown(source, trigger)
    score = breakdown["total"]
    return ReliabilityGrade(
        source_id=source.id,
        score=score,
        tier=tier_of(score, a=a, b=b, c=c),
        breakdown=breakdown,
    )


def validate_sampling_plan(source: DataSource) -> list[dict[str, str]]:
    """采样计划校验：方法属于枚举、比例在 (0,1]、确定性种子存在。"""
    issues: list[dict[str, str]] = []
    plan = source.sampling_plan
    method = normalize_whitespace(plan.get("method", "")).strip()
    if method not in SAMPLING_METHODS:
        issues.append({
            "source_id": source.id, "check": "sampling_method",
            "severity": "error",
            "message": f"采样方法 {method!r} 不在 {sorted(SAMPLING_METHODS)}",
            "suggestion": "补录合法的采样方法并说明抽样框",
        })
    fraction = plan.get("fraction", None)
    if fraction is None:
        issues.append({
            "source_id": source.id, "check": "sampling_fraction",
            "severity": "error", "message": "缺采样比例 fraction",
            "suggestion": "给出 (0,1] 区间内的采样比例或明确全量普查",
        })
    else:
        try:
            value = float(fraction)
            if not (0.0 < value <= 1.0):
                issues.append({
                    "source_id": source.id, "check": "sampling_fraction",
                    "severity": "error",
                    "message": f"采样比例 {value} 不在 (0,1] 区间",
                    "suggestion": "修正采样比例为 (0,1]",
                })
        except (TypeError, ValueError):
            issues.append({
                "source_id": source.id, "check": "sampling_fraction",
                "severity": "error", "message": "采样比例不是数值",
                "suggestion": "以数值形式给出采样比例",
            })
    if "seed" not in plan:
        issues.append({
            "source_id": source.id, "check": "sampling_seed",
            "severity": "warning", "message": "缺确定性采样种子",
            "suggestion": "补录随机种子以保证采样可复现",
        })
    return issues


def validate_desensitization_plan(source: DataSource,
                                  trigger: EthicsTrigger) -> list[dict[str, str]]:
    """脱敏计划校验：方法属于枚举；含人类受试/敏感数据时不得为 not-required。"""
    issues: list[dict[str, str]] = []
    plan = source.desensitization_plan
    method = normalize_whitespace(plan.get("method", "")).strip()
    if method not in DESENSITIZATION_METHODS:
        issues.append({
            "source_id": source.id, "check": "desensitization_method",
            "severity": "error",
            "message": f"脱敏方法 {method!r} 不在 "
                       f"{sorted(DESENSITIZATION_METHODS)}",
            "suggestion": "补录合法脱敏方法",
        })
    needs = ("HUMAN_SUBJECTS" in trigger.triggered
             or "SENSITIVE_DATA" in trigger.triggered)
    if needs and method == "not-required":
        issues.append({
            "source_id": source.id, "check": "desensitization_required",
            "severity": "error",
            "message": "含人类受试/敏感数据但脱敏计划标注 not-required",
            "suggestion": "改用假名化/哈希/聚合/抑制等脱敏方法并列出目标字段",
        })
    if needs and not isinstance(plan.get("fields", []), (list, tuple)):
        issues.append({
            "source_id": source.id, "check": "desensitization_fields",
            "severity": "warning", "message": "脱敏目标字段缺失或类型不符",
            "suggestion": "列出需要脱敏的字段清单",
        })
    return issues


def build_compliance_checklist(sources: Sequence[DataSource],
                               compliance: Mapping[str, ComplianceRecord],
                               triggers: Mapping[str, EthicsTrigger],
                               sampling_issues: Sequence[Mapping[str, str]],
                               desens_issues: Sequence[Mapping[str, str]],
                               reliability: Mapping[str, ReliabilityGrade]
                               ) -> list[dict[str, Any]]:
    """逐来源逐检查项生成合规清单（状态全部来自真实校验结果）。"""
    sampling_by_source: dict[str, int] = {}
    for item in sampling_issues:
        if item.get("severity") == "error":
            sampling_by_source[item["source_id"]] = \
                sampling_by_source.get(item["source_id"], 0) + 1
    desens_by_source: dict[str, int] = {}
    for item in desens_issues:
        if item.get("severity") == "error":
            desens_by_source[item["source_id"]] = \
                desens_by_source.get(item["source_id"], 0) + 1
    rows: list[dict[str, Any]] = []
    for source in sources:
        rec = compliance.get(source.id)
        trg = triggers.get(source.id)
        grd = reliability.get(source.id)
        if rec is None or trg is None or grd is None:
            raise RenderingError(f"合规清单缺来源 {source.id} 的校验结果")
        checks = [
            ("license_in_allowed_enum", rec.license_allowed, "许可证属于允许枚举"),
            ("ethics_approval_when_required", rec.ethics_valid, "伦理审批号按触发要求齐备"),
            ("schema_ten_elements_complete", bool(
                source.id and source.name and source.type and source.provider
                and source.license_id and source.acquisition_method
                and source.fields and source.update_frequency
                and source.retention_period), "数据源十项要素齐备"),
            ("sampling_plan_valid", sampling_by_source.get(source.id, 0) == 0,
             "采样计划合法"),
            ("desensitization_plan_valid", desens_by_source.get(source.id, 0) == 0,
             "脱敏计划合法"),
            ("reliability_graded", grd.tier in RELIABILITY_TIERS,
             "可靠性已分级"),
            ("verifiable_reference_present", bool(source.verifiable_ref.strip()),
             "存在可核引用（URL/登记号等）"),
        ]
        for name, passed, label in checks:
            rows.append({
                "source_id": source.id,
                "check": name,
                "label": label,
                "passed": bool(passed),
                "detail": ("通过" if passed else "未通过，见未决项"),
            })
    return rows


def collect_unresolved_items(compliance: Mapping[str, ComplianceRecord],
                             mapping: MappingResult,
                             mismatches: Sequence[Mapping[str, str]],
                             dedup_removed: Sequence[Mapping[str, Any]],
                             sampling_issues: Sequence[Mapping[str, str]],
                             desens_issues: Sequence[Mapping[str, str]]
                             ) -> list[dict[str, str]]:
    """汇总所有未决项（合规违规 / 缺失与多余字段 / 一致性 / 计划 / 疑似重复）。"""
    items: list[dict[str, str]] = []
    for source_id in sorted(compliance):
        for violation in compliance[source_id].violations:
            items.append({
                "category": "legal_verifiability",
                "ref": source_id,
                "severity": str(violation.get("severity", "error")),
                "code": str(violation.get("code", "")),
                "message": str(violation.get("message", "")),
                "suggestion": "补齐合法许可或伦理审批材料后重新校验",
            })
    for vid in mapping.missing:
        items.append({
            "category": "variable_mapping", "ref": vid, "severity": "error",
            "code": "MISSING_FIELD",
            "message": f"026 变量 {vid} 没有对应采集字段",
            "suggestion": "为该变量补录采集字段并标注来源",
        })
    for vid in mapping.extra:
        items.append({
            "category": "variable_mapping", "ref": vid, "severity": "error",
            "code": "EXTRA_FIELD",
            "message": f"采集字段指向 026 不存在的变量 {vid}",
            "suggestion": "核对变量 id 或把该字段纳入 026 变量表",
        })
    for vid, count in sorted(mapping.duplicate_targets.items()):
        items.append({
            "category": "variable_mapping", "ref": vid, "severity": "error",
            "code": "DUPLICATE_TARGET",
            "message": f"变量 {vid} 被 {count} 个采集字段同时指向",
            "suggestion": "合并字段或明确主来源，保证一对一",
        })
    for mismatch in mismatches:
        items.append({
            "category": "field_consistency",
            "ref": str(mismatch.get("field_id", "")), "severity": "error",
            "code": "DEFINITION_MISMATCH",
            "message": (f"字段 {mismatch.get('field_id', '')} 的 "
                        f"{mismatch.get('dimension', '')} 与 026 变量不一致"),
            "suggestion": "统一字段与变量的类型/单位/取值范围定义",
        })
    for issue in list(sampling_issues) + list(desens_issues):
        items.append({
            "category": "collection_plan",
            "ref": str(issue.get("source_id", "")),
            "severity": str(issue.get("severity", "error")),
            "code": str(issue.get("check", "")),
            "message": str(issue.get("message", "")),
            "suggestion": str(issue.get("suggestion", "")),
        })
    for dup in dedup_removed:
        items.append({
            "category": "source_deduplication",
            "ref": str(dup.get("source_id", "")), "severity": "warning",
            "code": str(dup.get("reason", "")),
            "message": (f"来源 {dup.get('source_id', '')} 疑似与 "
                        f"{dup.get('duplicate_of', '')} 重复"),
            "suggestion": "人工核实后决定是否合并，程序不自动删除",
        })
    return items


# ---------------------------------------------------------------------------
# 6. 配置、上游探测与输入装载
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学参数默认值，全部可被 ctx.config_value(key, default) 覆盖。"""
    return {
        "reference_date": str(ctx.config_value("reference_date", "")),
        "dedup_similarity_threshold": float(ctx.config_value(
            "dedup_similarity_threshold", DEFAULT_DEDUP_THRESHOLD)),
        "reliability_tier_a": float(ctx.config_value(
            "reliability_tier_a", DEFAULT_TIER_A)),
        "reliability_tier_b": float(ctx.config_value(
            "reliability_tier_b", DEFAULT_TIER_B)),
        "reliability_tier_c": float(ctx.config_value(
            "reliability_tier_c", DEFAULT_TIER_C)),
        "min_variables": int(ctx.config_value("min_variables", DEFAULT_MIN_VARIABLES)),
        "min_sources": int(ctx.config_value("min_sources", DEFAULT_MIN_SOURCES)),
    }


def reference_date_of(config: Mapping[str, Any]) -> date:
    """判定参考日期：配置优先，否则取当天（不硬编码具体研究日期）。"""
    raw = str(config.get("reference_date", "")).strip()
    return parse_date(raw) if raw else date.today()


def _count_upstream_variables(payload: Any) -> int:
    """尝试从 026 变量表产物里数出变量条数（只读，用于交叉核对记录）。"""
    if isinstance(payload, list):
        return sum(1 for x in payload if isinstance(x, Mapping))
    if isinstance(payload, Mapping):
        for key in ("variables", "items", "rows", "data"):
            value = payload.get(key)
            if isinstance(value, list):
                return sum(1 for x in value if isinstance(x, Mapping))
        return sum(1 for v in payload.values() if isinstance(v, Mapping))
    return 0


def probe_upstream(ctx: Any, num: int, label: str) -> dict[str, Any]:
    """只读探测可选上游产物；缺失时如实记录，绝不阻塞、绝不补写上上游内容。"""
    view = ctx.upstream(num, optional=True)
    record: dict[str, Any] = {
        "step": int(num),
        "label": label,
        "available": bool(view is not None),
        "file_count": 0,
        "variable_count": 0,
        "note": "",
    }
    if view is None:
        record["note"] = (
            "可选上游产物在当前环境不存在；变量对照基准取自输入内嵌的 026 "
            "变量表镜像，未从上游补写任何内容"
        )
        return record
    try:
        files = view.files()
        record["file_count"] = len(files)
        payload = view.json()
        record["variable_count"] = _count_upstream_variables(payload)
        record["note"] = "可选上游产物已定位并只读解析，用于交叉核对记录"
    except (ValueError, OSError, TypeError, KeyError) as exc:
        record["note"] = f"可选上游产物存在但只读解析失败: {type(exc).__name__}"
    return record


def load_data_plan(ctx: Any, config: Mapping[str, Any]) -> DataPlan:
    """装载 029 输入材料：缺文件即由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise DataSourceSchemaError("029_input.json 顶层必须是对象")
    raw_variables = payload.get("variables_026")
    if not isinstance(raw_variables, list):
        raise DataSourceSchemaError("029_input.json 缺 variables_026 数组")
    raw_sources = payload.get("data_sources")
    if not isinstance(raw_sources, list):
        raise DataSourceSchemaError("029_input.json 缺 data_sources 数组")
    variables = [build_variable(v, index=i)
                 for i, v in enumerate(raw_variables)]
    sources = [build_source(s, index=i)
               for i, s in enumerate(raw_sources)]
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    upstream_status = {
        "step_026_variables": probe_upstream(ctx, 26, "026 变量表"),
        "step_028_conditions": probe_upstream(ctx, 28, "028 条件矩阵"),
    }
    return DataPlan(
        project_title=normalize_whitespace(payload.get("project_title", "")).strip(),
        variables=variables,
        sources=sources,
        data_origin=origin,
        notice=normalize_whitespace(payload.get("notice", "")).strip(),
        config=dict(config),
        upstream_status=upstream_status,
    )


def build_analysis(plan: DataPlan) -> dict[str, Any]:
    """跑完全部核心算法，聚合成渲染/验收共用的分析结果。"""
    triggers = {s.id: evaluate_ethics_triggers(s) for s in plan.sources}
    compliance = {s.id: validate_source_legality(s, triggers[s.id])
                  for s in plan.sources}
    mapping = bidirectional_mapping(plan.variables, plan.sources)
    mismatches = check_field_variable_consistency(plan.variables, plan.sources)
    threshold = float(plan.config.get("dedup_similarity_threshold",
                                      DEFAULT_DEDUP_THRESHOLD))
    kept, removed = deduplicate_sources(plan.sources, threshold=threshold)
    reliability = {s.id: grade_reliability(
        s, triggers[s.id],
        a=float(plan.config.get("reliability_tier_a", DEFAULT_TIER_A)),
        b=float(plan.config.get("reliability_tier_b", DEFAULT_TIER_B)),
        c=float(plan.config.get("reliability_tier_c", DEFAULT_TIER_C)),
    ) for s in plan.sources}
    sampling_issues: list[dict[str, str]] = []
    desens_issues: list[dict[str, str]] = []
    for source in plan.sources:
        sampling_issues.extend(validate_sampling_plan(source))
        desens_issues.extend(
            validate_desensitization_plan(source, triggers[source.id]))
    checklist = build_compliance_checklist(
        plan.sources, compliance, triggers, sampling_issues,
        desens_issues, reliability)
    unresolved = collect_unresolved_items(
        compliance, mapping, mismatches, removed,
        sampling_issues, desens_issues)
    advisory = [
        f"上游 026 变量表：{'可用' if plan.upstream_status['step_026_variables']['available'] else '缺失（如实记录）'}",
        f"上游 028 条件矩阵：{'可用' if plan.upstream_status['step_028_conditions']['available'] else '缺失（如实记录）'}",
        "程序只做标识符级与规则级核验；许可证合规与伦理审批的最终确认保留给人工",
        "疑似重复来源仅标记、不自动删除，交人工核实后处置",
    ]
    return {
        "triggers": triggers,
        "compliance": compliance,
        "mapping": mapping,
        "mismatches": mismatches,
        "kept": kept,
        "dedup_removed": removed,
        "reliability": reliability,
        "sampling_issues": sampling_issues,
        "desens_issues": desens_issues,
        "checklist": checklist,
        "unresolved": unresolved,
        "advisory": advisory,
    }


# ---------------------------------------------------------------------------
# 7. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_source_rows(plan: DataPlan, analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """数据源清单 CSV 行。"""
    rows: list[dict[str, Any]] = []
    for source in plan.sources:
        rec = analysis["compliance"][source.id]
        rows.append({
            "id": source.id,
            "name": source.name,
            "type": source.type,
            "provider": source.provider,
            "license_id": source.license_id,
            "license_normalized": rec.license_normalized,
            "ethics_approval_no": source.ethics_approval_no or "（未触发/无）",
            "acquisition_method": source.acquisition_method,
            "verifiable_ref": source.verifiable_ref,
            "update_frequency": source.update_frequency,
            "retention_period": source.retention_period,
            "field_count": source.field_count,
            "contains_human_subjects": int(source.contains_human_subjects),
            "contains_animal_data": int(source.contains_animal_data),
            "contains_sensitive_data": int(source.contains_sensitive_data),
            "privacy_basis": source.privacy_basis or "none",
            "compliance_status": rec.status,
        })
    return rows


def render_field_rows(plan: DataPlan, analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """采集字段明细 CSV 行（含字段-变量一致性标记）。"""
    mismatch_ids = {str(m.get("field_id", "")) for m in analysis["mismatches"]}
    rows: list[dict[str, Any]] = []
    for source in plan.sources:
        for fld in source.fields:
            rows.append({
                "source_id": source.id,
                "field_id": fld.field_id,
                "name": fld.name,
                "maps_to": fld.maps_to,
                "data_type": fld.data_type,
                "unit": fld.unit or "（无单位）",
                "value_range": json.dumps(fld.value_range, ensure_ascii=False,
                                          sort_keys=True),
                "allowed_values": ",".join(fld.allowed_values),
                "nullable": int(fld.nullable),
                "pii_flag": int(fld.pii_flag),
                "consistent_with_variable": int(fld.field_id not in mismatch_ids),
            })
    return rows


def render_compliance_rows(plan: DataPlan,
                           analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """合法可核校验结果 CSV 行。"""
    rows: list[dict[str, Any]] = []
    for source in plan.sources:
        rec = analysis["compliance"][source.id]
        rows.append({
            "source_id": source.id,
            "license_allowed": int(rec.license_allowed),
            "ethics_required": int(rec.ethics_required),
            "ethics_valid": int(rec.ethics_valid),
            "violation_count": len(rec.violations),
            "violation_codes": ",".join(rec.violation_codes) or "（无）",
            "status": rec.status,
        })
    return rows


def render_reliability_rows(plan: DataPlan,
                            analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """可靠性分级结果 CSV 行。"""
    rows: list[dict[str, Any]] = []
    for source in plan.sources:
        grade = analysis["reliability"][source.id]
        bd = grade.breakdown
        rows.append({
            "source_id": source.id,
            "score": grade.score,
            "tier": grade.tier,
            "source_type_base": bd["source_type_base"],
            "license_score": bd["license_score"],
            "update_score": bd["update_score"],
            "ethics_governance": bd["ethics_governance"],
            "verifiable_reference": bd["verifiable_reference"],
        })
    return rows


def render_mapping_payload(analysis: Mapping[str, Any]) -> dict[str, Any]:
    """变量一一对应与字段定义一致性 JSON 载荷。"""
    mapping: MappingResult = analysis["mapping"]
    return {
        "criterion": "采集字段与 026 变量一一对应（双向：缺失字段 / 多余字段）",
        "mapping": mapping.to_dict(),
        "missing_fields": mapping.missing,
        "extra_fields": mapping.extra,
        "duplicate_targets": mapping.duplicate_targets,
        "one_to_one": mapping.one_to_one,
        "field_definition_mismatches": [dict(m) for m in analysis["mismatches"]],
        "mismatch_count": len(analysis["mismatches"]),
    }


def render_ethics_payload(plan: DataPlan,
                          analysis: Mapping[str, Any]) -> dict[str, Any]:
    """伦理触发器规则引擎与合法可核校验 JSON 载荷。"""
    return {
        "trigger_keys": list(ETHICS_TRIGGER_KEYS),
        "privacy_bases_requiring_review": sorted(PRIVACY_BASES_REQUIRING_REVIEW),
        "allowed_licenses": sorted(ALLOWED_LICENSES),
        "triggers": {sid: analysis["triggers"][sid].to_dict()
                     for sid in sorted(analysis["triggers"])},
        "compliance": {sid: analysis["compliance"][sid].to_dict()
                       for sid in sorted(analysis["compliance"])},
        "sources_total": len(plan.sources),
        "compliant_count": sum(1 for r in analysis["compliance"].values()
                               if r.status == "compliant"),
    }


def render_checklist_payload(analysis: Mapping[str, Any]) -> dict[str, Any]:
    """合规清单与未决项 JSON 载荷。"""
    return {
        "checklist": [dict(row) for row in analysis["checklist"]],
        "checklist_total": len(analysis["checklist"]),
        "checklist_passed": sum(1 for row in analysis["checklist"]
                                if row["passed"]),
        "unresolved_items": [dict(item) for item in analysis["unresolved"]],
        "unresolved_count": len(analysis["unresolved"]),
        "blocking_unresolved_count": sum(
            1 for item in analysis["unresolved"]
            if item["severity"] == "error"),
        "advisory_notes": list(analysis["advisory"]),
    }


def render_verification_payload(plan: DataPlan,
                                analysis: Mapping[str, Any]) -> dict[str, Any]:
    """核验记录 JSON 载荷（去重、分级口径、上游状态、合成声明）。"""
    mapping: MappingResult = analysis["mapping"]
    return {
        "deduplication": {
            "kept_count": len(analysis["kept"]),
            "removed": [dict(d) for d in analysis["dedup_removed"]],
            "note": "疑似重复仅标记不删除，交人工核实",
        },
        "reliability_formula": (
            "score = source_type_base + license_score + update_score "
            "+ ethics_governance + verifiable_reference；上限合计 1.0"
        ),
        "reliability_tiers": list(RELIABILITY_TIERS),
        "sampling_issues": [dict(i) for i in analysis["sampling_issues"]],
        "desensitization_issues": [dict(i) for i in analysis["desens_issues"]],
        "mapping_one_to_one": mapping.one_to_one,
        "upstream_status": dict(plan.upstream_status),
        "data_origin": plan.data_origin,
        "synthetic_notice": plan.notice,
        "verification_level": (
            "本地规则与标识符级校验；许可证枚举与审批号格式合法不等于"
            "已完成法务/伦理委员会审批，最终确认保留给人工"
        ),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测结果 JSON 载荷。"""
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


def render_markdown(plan: DataPlan, analysis: Mapping[str, Any],
                    checks: Sequence[Check], reference: date) -> str:
    """渲染主产物 029_data_plan.md：数据来源清单 + 采集协议 + 程序化验收。"""
    mapping: MappingResult = analysis["mapping"]
    triggers = analysis["triggers"]
    compliance = analysis["compliance"]
    reliability = analysis["reliability"]
    lines: list[str] = []
    lines.append("# 029 数据来源设计与采集协议记录")
    lines.append("")
    lines.append(f"- 项目：{plan.project_title or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 判定参考日期：{reference.isoformat()}")
    lines.append(f"- 数据来源：{plan.data_origin}")
    if plan.notice:
        lines.append(f"- 数据声明：{plan.notice}")
    lines.append(f"- 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append("> 本文件由程序渲染，来源、字段、变量、许可证、审批号均来自输入材料；"
                 "程序只做结构化、合法可核校验与一一对应复算，不代写研究内容。"
                 "许可证枚举与审批号格式合法不等于已完成法务/伦理审批。")
    lines.append("")

    lines.append("## 1. 数据来源清单（含十项要素）")
    lines.append("")
    lines.append(io.markdown_table(
        ["ID", "名称", "类型", "提供方", "许可证", "伦理审批号", "获取方式",
         "字段数", "更新频率", "留存期限", "可核引用", "合规状态"],
        [[s.id, s.name, s.type, s.provider, s.license_id,
          s.ethics_approval_no or "（未触发）", s.acquisition_method,
          s.field_count, s.update_frequency, s.retention_period,
          s.verifiable_ref or "（无）", compliance[s.id].status]
         for s in plan.sources],
    ))

    lines.append("## 2. 026 变量表（字段对照基准）")
    lines.append("")
    up26 = plan.upstream_status.get("step_026_variables", {})
    lines.append(f"- 上游 026 产物：{'可用' if up26.get('available') else '缺失（如实记录）'}；"
                 f"变量对照基准取自输入内嵌的 026 变量表镜像。")
    lines.append("")
    lines.append(io.markdown_table(
        ["变量ID", "名称", "角色", "数据类型", "单位", "取值范围", "枚举取值", "测量定义"],
        [[v.variable_id, v.name, v.role, v.data_type, v.unit or "（无）",
          json.dumps(v.value_range, ensure_ascii=False, sort_keys=True),
          ",".join(v.allowed_values) or "（无）", v.measurement or v.description]
         for v in plan.variables],
    ))

    lines.append("## 3. 合法可核校验（许可/伦理）")
    lines.append("")
    lines.append(io.markdown_table(
        ["来源ID", "许可证原始值", "归一值", "许可证允许", "需伦理审批",
         "审批号存在", "审批号格式合法", "违规项", "状态"],
        [[sid, compliance[sid].license_raw, compliance[sid].license_normalized,
          "是" if compliance[sid].license_allowed else "否",
          "是" if compliance[sid].ethics_required else "否",
          "是" if compliance[sid].ethics_approval_present else "否",
          "是" if compliance[sid].ethics_approval_valid else "否",
          ",".join(compliance[sid].violation_codes) or "（无）",
          compliance[sid].status]
         for sid in sorted(compliance)],
    ))

    lines.append("## 4. 伦理触发器规则引擎")
    lines.append("")
    lines.append(io.markdown_table(
        ["来源ID", "人类受试", "动物", "敏感数据", "隐私依据", "触发的审查",
         "需审批", "审批号合法", "判定说明"],
        [[sid,
          "是" if next(s for s in plan.sources if s.id == sid).contains_human_subjects else "否",
          "是" if next(s for s in plan.sources if s.id == sid).contains_animal_data else "否",
          "是" if next(s for s in plan.sources if s.id == sid).contains_sensitive_data else "否",
          next(s for s in plan.sources if s.id == sid).privacy_basis or "none",
          ",".join(triggers[sid].triggered) or "（无）",
          "是" if triggers[sid].requires_approval else "否",
          "是" if triggers[sid].approval_valid else "否",
          triggers[sid].rationale]
         for sid in sorted(triggers)],
    ))

    lines.append("## 5. 采集字段与 026 变量一一对应（双向校验）")
    lines.append("")
    lines.append(f"- 变量数：{len(mapping.variable_ids)}；"
                 f"采集字段指向的变量数：{len(mapping.field_targets)}；"
                 f"一对一成立：{'是' if mapping.one_to_one else '否'}")
    lines.append("")
    lines.append("**缺失字段（026 有变量但无采集字段）**：")
    lines.append("")
    lines.append(io.markdown_table(
        ["变量ID"],
        [[vid] for vid in mapping.missing] if mapping.missing else [["（无）"]],
    ))
    lines.append("**多余字段（采集字段指向 026 不存在的变量）**：")
    lines.append("")
    lines.append(io.markdown_table(
        ["变量ID"],
        [[vid] for vid in mapping.extra] if mapping.extra else [["（无）"]],
    ))
    lines.append("**一对多指向（多个字段指向同一变量）**：")
    lines.append("")
    lines.append(io.markdown_table(
        ["变量ID", "字段数"],
        [[vid, cnt] for vid, cnt in sorted(mapping.duplicate_targets.items())]
        if mapping.duplicate_targets else [["（无）", 0]],
    ))
    lines.append("**字段定义一致性（类型/单位/取值范围）不一致项**：")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段ID", "来源", "指向变量", "维度", "字段值", "变量值"],
        [[m.get("field_id", ""), m.get("source_id", ""), m.get("maps_to", ""),
          m.get("dimension", ""), m.get("field_value", ""),
          m.get("variable_value", "")]
         for m in analysis["mismatches"]]
        if analysis["mismatches"] else [["（无）", "", "", "", "", ""]],
    ))

    lines.append("## 6. 来源去重与可靠性分级")
    lines.append("")
    lines.append(io.markdown_table(
        ["来源ID", "评分", "分级", "类型基础", "许可证分", "更新分", "伦理治理", "可核引用"],
        [[sid, reliability[sid].score, reliability[sid].tier,
          reliability[sid].breakdown["source_type_base"],
          reliability[sid].breakdown["license_score"],
          reliability[sid].breakdown["update_score"],
          reliability[sid].breakdown["ethics_governance"],
          reliability[sid].breakdown["verifiable_reference"]]
         for sid in sorted(reliability)],
    ))
    lines.append(f"- 疑似重复来源（仅标记、不自动删除）："
                 f"{len(analysis['dedup_removed'])} 组")
    lines.append("")
    if analysis["dedup_removed"]:
        lines.append(io.markdown_table(
            ["来源ID", "原因", "疑似重复于", "相似度/键"],
            [[d.get("source_id", ""), d.get("reason", ""),
              d.get("duplicate_of", ""),
              d.get("similarity", d.get("key", ""))]
             for d in analysis["dedup_removed"]],
        ))

    lines.append("## 7. 采样与脱敏计划")
    lines.append("")
    lines.append(io.markdown_table(
        ["来源ID", "采样方法", "采样比例", "随机种子", "分层", "脱敏方法", "脱敏字段"],
        [[s.id, s.sampling_plan.get("method", "（缺）"),
          s.sampling_plan.get("fraction", "（缺）"),
          s.sampling_plan.get("seed", "（缺）"),
          ",".join(str(x) for x in s.sampling_plan.get("strata", [])) or "（无）",
          s.desensitization_plan.get("method", "（缺）"),
          ",".join(str(x) for x in s.desensitization_plan.get("fields", [])) or "（无）"]
         for s in plan.sources],
    ))
    plan_issues = list(analysis["sampling_issues"]) + list(analysis["desens_issues"])
    lines.append(f"- 采样/脱敏计划校验问题：{len(plan_issues)} 条"
                 f"（其中阻断级 {sum(1 for i in plan_issues if i['severity'] == 'error')} 条）")
    lines.append("")

    lines.append("## 8. 合规清单")
    lines.append("")
    lines.append(io.markdown_table(
        ["来源ID", "检查项", "说明", "通过"],
        [[row["source_id"], row["check"], row["label"],
          "是" if row["passed"] else "否"]
         for row in analysis["checklist"]],
    ))
    lines.append(f"- 清单合计 {len(analysis['checklist'])} 项，通过 "
                 f"{sum(1 for r in analysis['checklist'] if r['passed'])} 项。")
    lines.append("")

    lines.append("## 9. 未决项与提示")
    lines.append("")
    if analysis["unresolved"]:
        lines.append(io.markdown_table(
            ["类别", "引用", "级别", "代码", "说明", "处置建议"],
            [[it["category"], it["ref"], it["severity"], it["code"],
              it["message"], it["suggestion"]]
             for it in analysis["unresolved"]],
        ))
    else:
        lines.append("无未决项：全部来源合法可核、字段与 026 变量一一对应、"
                     "采集协议齐备。")
        lines.append("")
    lines.append("**提示（不阻塞，供人工复核）**：")
    lines.append("")
    for note in analysis["advisory"]:
        lines.append(f"- {note}")
    lines.append("")

    lines.append("## 10. 验收标准程序化断言")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据"],
        [[c.name, "是" if c.passed else "否", c.detail or c.evidence]
         for c in checks],
    ))
    lines.append("")

    lines.append("## 11. 口径说明")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "说明"],
        [["合法可核", "许可证须属于允许枚举；含人类受试/敏感数据等技术特征触发伦理审查时审批号必填，缺失即判不合规"],
         ["一一对应", "每个 026 变量恰有一个采集字段；缺失字段与多余字段双向分别列出"],
         ["字段一致性", "类型/单位/取值范围按规范化签名与 026 变量定义逐项比较"],
         ["去重", "按提供方+名称+类型指纹与名称相似度标记疑似重复，不自动删除"],
         ["可靠性", "按公开公式复算并分 A/B/C/D 级，非主观评分"],
         ["核验层级", "本地规则与标识符级；最终法务/伦理审批保留给人工（requires_human）"]],
    ))
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 8. 内嵌确定性自测：每个文件都自带真实可运行测试
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个确定性用例；浮点可给容差。"""
    if tolerance > 0 and isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。

    测试数据均为本函数内的最小构造对象，用于验证算法参考值与 JSON 往返，
    不参与真实运行路径；合成自检材料另放 selftest_inputs/029_input.json。
    """
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("allowed_licenses_nonempty", len(ALLOWED_LICENSES) >= 10, True))
    cases.append(_case("reliability_tiers_order",
                       list(RELIABILITY_TIERS), ["A", "B", "C", "D"]))

    # --- 文本规范化与相似度（含已知参考值） ---
    cases.append(_case("whitespace_fold", normalize_whitespace("  a\t b\n c  "),
                       "a b c"))
    cases.append(_case("fold_unicode_accent", fold_unicode("café"), "cafe"))
    cases.append(_case("normalize_key_stable", normalize_key("A, Study: of X!"),
                       normalize_key("a study of X")))
    cases.append(_case("slugify", slugify("Hello, World! 2025"),
                       "hello-world-2025"))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_similarity",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("jaro_identical", jaro_similarity("abc", "abc"), 1.0))
    cases.append(_case("jaro_winkler_reference",
                       jaro_winkler("MARTHA", "MARHTA"),
                       0.9611111111111111, tolerance=1e-9))
    cases.append(_case("fnv1a_stable", fnv1a_64("OpenAlex|文献库|public_dataset"),
                       fnv1a_64("OpenAlex|文献库|public_dataset")))
    cases.append(_case("fnv1a_is_hex16",
                       bool(HEX64_PATTERN.match(fnv1a_64("abc"))), True))
    cases.append(_case("fnv1a_differs", fnv1a_64("abc") != fnv1a_64("abd"), True))

    # --- 日期解析 ---
    cases.append(_case("date_iso", parse_date("2025-03-14").isoformat(),
                       "2025-03-14"))
    cases.append(_case("date_slash", parse_date("2025/3/4").isoformat(),
                       "2025-03-04"))
    cases.append(_case("date_month", parse_date("2025-03").isoformat(),
                       "2025-03-01"))
    cases.append(_case("date_year", parse_date("2025").isoformat(), "2025-01-01"))
    cases.append(_case("date_cn", parse_date("2025年3月14日").isoformat(),
                       "2025-03-14"))
    date_bad = False
    try:
        parse_date("2025-02-30")
    except ValueError:
        date_bad = True
    cases.append(_case("date_invalid_raises", date_bad, True))

    # --- 许可证归一与合法可核校验 ---
    cases.append(_case("license_ccby", normalize_license("CC-BY-4.0"),
                       "CC-BY-4.0"))
    cases.append(_case("license_spaced", normalize_license("cc by 4.0"),
                       "CC-BY-4.0"))
    cases.append(_case("license_internal", normalize_license("internal"),
                       "internal-approved"))
    cases.append(_case("license_cc0_alias", normalize_license("CC0"),
                       "CC0-1.0"))
    cases.append(_case("license_check_allowed",
                       license_check("CC-BY-4.0")["license_allowed"], True))
    cases.append(_case("license_check_rejected",
                       license_check("proprietary-unknown")["license_allowed"], False))
    cases.append(_case("license_check_empty",
                       license_check("")["license_allowed"], False))

    # --- 伦理审批号与 ID 格式 ---
    cases.append(_case("ethics_valid", validate_ethics_approval("IRB-2025-017"), True))
    cases.append(_case("ethics_iacuc_valid",
                       validate_ethics_approval("IACUC-2024-0012"), True))
    cases.append(_case("ethics_invalid_short",
                       validate_ethics_approval("IRB-2025-17"), False))
    cases.append(_case("ethics_invalid_plain",
                       validate_ethics_approval("approval-001"), False))
    cases.append(_case("id_valid", validate_id_format("V01"), True))
    cases.append(_case("id_invalid_space", validate_id_format("V 01"), False))
    cases.append(_case("retention_valid", validate_retention_period("P5Y"), True))
    cases.append(_case("retention_invalid", validate_retention_period("forever"), False))
    cases.append(_case("acquisition_valid",
                       validate_acquisition_method("REST API"), True))
    cases.append(_case("acquisition_invalid",
                       validate_acquisition_method("telepathy"), False))

    # --- 单位与取值范围签名 ---
    cases.append(_case("unit_percent", normalize_unit("percentage"), "%"))
    cases.append(_case("unit_years", normalize_unit("years"), "年"))
    cases.append(_case("unit_empty", normalize_unit(""), ""))
    cases.append(_case("unit_unitless", normalize_unit("N/A"), ""))
    sig_a = range_signature("int", {"min": 0, "max": 100}, [])
    sig_b = range_signature("int", {"min": 0, "max": 100}, [])
    sig_c = range_signature("int", {"min": 0, "max": 99}, [])
    cases.append(_case("range_signature_equal", sig_a, sig_b))
    cases.append(_case("range_signature_diff", sig_a == sig_c, False))
    sig_enum_a = range_signature("enum", {}, ["baseline", "improved"])
    sig_enum_b = range_signature("enum", {}, ["improved", "baseline"])
    cases.append(_case("range_signature_enum_order_insensitive",
                       sig_enum_a, sig_enum_b))

    # --- 伦理触发器规则引擎 ---
    def _mk_source(**kwargs: Any) -> DataSource:
        base: dict[str, Any] = dict(
            id="DS01", name="合成来源", type="public_dataset",
            provider="合成提供方", license_id="CC-BY-4.0",
            ethics_approval_no="", acquisition_method="REST API",
            verifiable_ref="https://example.org/ds01",
            update_frequency="weekly", retention_period="P5Y",
            fields=[], contains_human_subjects=False,
            contains_animal_data=False, contains_sensitive_data=False,
            privacy_basis="none", sampling_plan={}, desensitization_plan={},
        )
        base.update(kwargs)
        return DataSource(**base)

    t_none = evaluate_ethics_triggers(_mk_source())
    cases.append(_case("trigger_none", t_none.triggered, []))
    cases.append(_case("trigger_none_requires", t_none.requires_approval, False))
    t_human = evaluate_ethics_triggers(_mk_source(contains_human_subjects=True))
    cases.append(_case("trigger_human", t_human.triggered, ["HUMAN_SUBJECTS"]))
    t_multi = evaluate_ethics_triggers(_mk_source(
        contains_human_subjects=True, contains_sensitive_data=True,
        privacy_basis="consent"))
    cases.append(_case("trigger_multi_sorted", t_multi.triggered,
                       ["HUMAN_SUBJECTS", "PRIVACY_LEGAL_BASIS", "SENSITIVE_DATA"]))
    t_animal = evaluate_ethics_triggers(_mk_source(contains_animal_data=True))
    cases.append(_case("trigger_animal", t_animal.triggered, ["ANIMAL"]))
    t_privacy = evaluate_ethics_triggers(_mk_source(privacy_basis="legitimate_interest"))
    cases.append(_case("trigger_privacy", t_privacy.triggered,
                       ["PRIVACY_LEGAL_BASIS"]))

    # --- 合法可核校验 ---
    good_src = _mk_source()
    rec_good = validate_source_legality(good_src, t_none)
    cases.append(_case("legality_good_status", rec_good.status, "compliant"))
    cases.append(_case("legality_good_no_violations",
                       len(rec_good.violations), 0))
    bad_license = _mk_source(license_id="proprietary-unknown")
    rec_license = validate_source_legality(bad_license, t_none)
    cases.append(_case("legality_bad_license", rec_license.status, "non_compliant"))
    cases.append(_case("legality_bad_license_code",
                       rec_license.violation_codes, ["LICENSE_NOT_ALLOWED"]))
    human_no_approval = _mk_source(contains_human_subjects=True)
    rec_ethics = validate_source_legality(
        human_no_approval, evaluate_ethics_triggers(human_no_approval))
    cases.append(_case("legality_ethics_missing", rec_ethics.status,
                       "non_compliant"))
    cases.append(_case("legality_ethics_code",
                       rec_ethics.violation_codes,
                       ["ETHICS_APPROVAL_MISSING"]))
    human_ok = _mk_source(contains_human_subjects=True,
                          ethics_approval_no="IRB-2025-017")
    rec_ok = validate_source_legality(
        human_ok, evaluate_ethics_triggers(human_ok))
    cases.append(_case("legality_ethics_satisfied", rec_ok.status, "compliant"))

    # --- 双向映射与字段一致性（构造最小合规数据集） ---
    def _mk_var(vid: str, dtype: str = "int", unit: str = "条",
                vr: dict[str, Any] | None = None,
                allowed: list[str] | None = None) -> VariableDef:
        return VariableDef(variable_id=vid, name=f"变量{vid}",
                           role="DV", data_type=dtype, unit=unit,
                           value_range=vr or {}, allowed_values=allowed or [],
                           measurement="操作化测量定义")

    def _mk_field(fid: str, vid: str, dtype: str = "int", unit: str = "条",
                  vr: dict[str, Any] | None = None,
                  allowed: list[str] | None = None) -> FieldDef:
        return FieldDef(field_id=fid, name=f"字段{fid}", maps_to=vid,
                        data_type=dtype, unit=unit, value_range=vr or {},
                        allowed_values=allowed or [], source_id="DS01")

    vars_ok = [_mk_var("V01"), _mk_var("V02")]
    src_ok = _mk_source(fields=[_mk_field("F01", "V01"),
                                _mk_field("F02", "V02")])
    map_ok = bidirectional_mapping(vars_ok, [src_ok])
    cases.append(_case("mapping_one_to_one", map_ok.one_to_one, True))
    cases.append(_case("mapping_no_missing", map_ok.missing, []))
    cases.append(_case("mapping_no_extra", map_ok.extra, []))
    cases.append(_case("mapping_aligned", map_ok.aligned, ["V01", "V02"]))
    vars_three = [_mk_var("V01"), _mk_var("V02"), _mk_var("V03")]
    map_missing = bidirectional_mapping(vars_three, [src_ok])
    cases.append(_case("mapping_missing_detected", map_missing.missing, ["V03"]))
    src_extra = _mk_source(fields=[_mk_field("F01", "V01"),
                                   _mk_field("F02", "V02"),
                                   _mk_field("F03", "V99")])
    map_extra = bidirectional_mapping(vars_ok, [src_extra])
    cases.append(_case("mapping_extra_detected", map_extra.extra, ["V99"]))
    src_dup = _mk_source(fields=[_mk_field("F01", "V01"),
                                 _mk_field("F02", "V01")])
    map_dup = bidirectional_mapping([_mk_var("V01")], [src_dup])
    cases.append(_case("mapping_duplicate_target",
                       map_dup.duplicate_targets, {"V01": 2}))

    cases.append(_case("consistency_ok",
                       len(check_field_variable_consistency(vars_ok, [src_ok])), 0))
    src_bad_unit = _mk_source(fields=[_mk_field("F01", "V01", unit="percentage"),
                                      _mk_field("F02", "V02")])
    mism = check_field_variable_consistency(vars_ok, [src_bad_unit])
    cases.append(_case("consistency_unit_mismatch", len(mism), 1))
    cases.append(_case("consistency_mismatch_dim",
                       mism[0]["dimension"], "unit"))

    # --- 来源判重 ---
    s1 = _mk_source(id="DS01", name="公开文献库", provider="OpenAlex")
    s2 = _mk_source(id="DS02", name="公开文献库", provider="OpenAlex")
    kept, removed = deduplicate_sources([s1, s2])
    cases.append(_case("dedup_exact", len(kept), 1))
    cases.append(_case("dedup_reason", removed[0]["reason"],
                       "duplicate_fingerprint"))
    s3 = _mk_source(id="DS03", name="公开文献库甲", provider="OpenAlex")
    s4 = _mk_source(id="DS04", name="公开文献库乙", provider="OpenAlex")
    kept_f, removed_f = deduplicate_sources([s3, s4])
    cases.append(_case("dedup_fuzzy", len(kept_f), 1))
    cases.append(_case("dedup_fuzzy_reason", removed_f[0]["reason"],
                       "fuzzy_duplicate"))
    s5 = _mk_source(id="DS05", name="完全不同的库", provider="OtherOrg")
    kept_n, removed_n = deduplicate_sources([s1, s5])
    cases.append(_case("dedup_none", len(removed_n), 0))

    # --- 可靠性分级（含边界参考值） ---
    full_src = _mk_source(type="public_dataset", license_id="CC0-1.0",
                          update_frequency="real_time",
                          verifiable_ref="https://example.org/x")
    full_grade = grade_reliability(full_src, evaluate_ethics_triggers(full_src))
    cases.append(_case("reliability_full_score", full_grade.score, 1.0,
                       tolerance=1e-9))
    cases.append(_case("reliability_full_tier", full_grade.tier, "A"))
    low_src = _mk_source(type="simulation", license_id="proprietary-unknown",
                         update_frequency="irregular", verifiable_ref="",
                         contains_human_subjects=True)
    low_grade = grade_reliability(low_src, evaluate_ethics_triggers(low_src))
    cases.append(_case("reliability_low_score", low_grade.score, 0.12,
                       tolerance=1e-9))
    cases.append(_case("reliability_low_tier", low_grade.tier, "D"))
    cases.append(_case("tier_boundary_a", tier_of(0.80), "A"))
    cases.append(_case("tier_boundary_b", tier_of(0.62), "B"))
    cases.append(_case("tier_boundary_c", tier_of(0.42), "C"))
    cases.append(_case("tier_boundary_d", tier_of(0.41), "D"))
    cases.append(_case("reliability_score_bounded",
                       0.0 <= full_grade.score <= 1.0, True))

    # --- 采样 / 脱敏计划校验 ---
    sampled = _mk_source(
        sampling_plan={"method": "stratified", "fraction": 0.3, "seed": 42,
                       "strata": ["role"]})
    cases.append(_case("sampling_plan_valid",
                       len(validate_sampling_plan(sampled)), 0))
    cases.append(_case("sampling_plan_missing_method",
                       len(validate_sampling_plan(_mk_source(
                           sampling_plan={"fraction": 1.0, "seed": 1}))) >= 1, True))
    cases.append(_case("sampling_plan_bad_fraction",
                       any(i["check"] == "sampling_fraction"
                           for i in validate_sampling_plan(_mk_source(
                               sampling_plan={"method": "simple_random",
                                              "fraction": 1.5, "seed": 1}))), True))
    sensitive_src = _mk_source(contains_sensitive_data=True,
                               desensitization_plan={"method": "hashing",
                                                     "fields": ["name"]})
    t_sensitive = evaluate_ethics_triggers(sensitive_src)
    cases.append(_case("desens_valid",
                       len(validate_desensitization_plan(sensitive_src,
                                                         t_sensitive)), 0))
    careless = _mk_source(contains_sensitive_data=True,
                          desensitization_plan={"method": "not-required",
                                                "fields": []})
    desens_issues = validate_desensitization_plan(
        careless, evaluate_ethics_triggers(careless))
    cases.append(_case("desens_required_flagged",
                       any(i["check"] == "desensitization_required"
                           for i in desens_issues), True))

    # --- dataclass 往返一致 ---
    cases.append(_case("roundtrip_variabledef",
                       VariableDef.from_dict(_mk_var("V01").to_dict()).to_dict(),
                       _mk_var("V01").to_dict()))
    cases.append(_case("roundtrip_fielddef",
                       FieldDef.from_dict(_mk_field("F01", "V01").to_dict()).to_dict(),
                       _mk_field("F01", "V01").to_dict()))
    ds_round = _mk_source(fields=[_mk_field("F01", "V01")],
                          sampling_plan={"method": "full_census", "fraction": 1.0,
                                         "seed": 7},
                          desensitization_plan={"method": "not-required",
                                                "fields": []})
    cases.append(_case("roundtrip_datasource",
                       DataSource.from_dict(ds_round.to_dict()).to_dict(),
                       ds_round.to_dict()))
    cases.append(_case("roundtrip_ethicstrigger",
                       EthicsTrigger.from_dict(t_multi.to_dict()).to_dict(),
                       t_multi.to_dict()))
    cases.append(_case("roundtrip_compliancerecord",
                       ComplianceRecord.from_dict(rec_license.to_dict()).to_dict(),
                       rec_license.to_dict()))
    cases.append(_case("roundtrip_mappingresult",
                       MappingResult.from_dict(map_extra.to_dict()).to_dict(),
                       map_extra.to_dict()))
    cases.append(_case("roundtrip_reliabilitygrade",
                       ReliabilityGrade.from_dict(full_grade.to_dict()).to_dict(),
                       full_grade.to_dict()))

    # --- 端到端最小分析 + 渲染 + 往返 ---
    mini_source = _mk_source(
        fields=[_mk_field("F01", "V01"), _mk_field("F02", "V02")],
        sampling_plan={"method": "full_census", "fraction": 1.0, "seed": 7},
        desensitization_plan={"method": "not-required", "fields": []},
    )
    mini_plan = DataPlan(
        project_title="自检项目",
        variables=vars_ok,
        sources=[mini_source],
        data_origin="SYNTHETIC_SELFTEST",
        notice=SELFTEST_NOTICE,
        config={"dedup_similarity_threshold": DEFAULT_DEDUP_THRESHOLD,
                "reliability_tier_a": DEFAULT_TIER_A,
                "reliability_tier_b": DEFAULT_TIER_B,
                "reliability_tier_c": DEFAULT_TIER_C},
        upstream_status={"step_026_variables": {"available": False, "note": "缺失"},
                         "step_028_conditions": {"available": False, "note": "缺失"}},
    )
    mini = build_analysis(mini_plan)
    cases.append(_case("mini_mapping_one_to_one", mini["mapping"].one_to_one, True))
    cases.append(_case("mini_all_compliant",
                       all(r.status == "compliant"
                           for r in mini["compliance"].values()), True))
    cases.append(_case("mini_no_unresolved", len(mini["unresolved"]), 0))
    cases.append(_case("roundtrip_dataplan",
                       DataPlan.from_dict(mini_plan.to_dict()).to_dict(),
                       mini_plan.to_dict()))
    demo_check = Check("demo_license_allowed",
                       license_check("CC-BY-4.0")["license_allowed"],
                       "自检构造：许可证枚举命中")
    report = render_markdown(mini_plan, mini, [demo_check], date(2026, 1, 1))
    cases.append(_case("report_has_source_id", "DS01" in report, True))
    cases.append(_case("report_has_variable_id", "V01" in report, True))
    cases.append(_case("report_has_acceptance_criterion",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case("report_has_sections",
                       all(f"## {i}." in report for i in range(1, 12)), True))
    cases.append(_case("report_declares_origin",
                       "SYNTHETIC_SELFTEST" in report, True))
    field_rows = render_field_rows(mini_plan, mini)
    cases.append(_case("field_csv_row_count", len(field_rows), 2))
    source_rows = render_source_rows(mini_plan, mini)
    cases.append(_case("source_csv_row_count", len(source_rows), 1))
    demo_case = {"name": "x", "passed": True, "actual": 1, "expected": 1}
    cases.append(_case("self_test_payload_total",
                       render_self_test_payload([demo_case])["total"], 1))
    cases.append(_case("checklist_payload_shape",
                       "checklist" in render_checklist_payload(mini), True))
    cases.append(_case("verification_payload_one_to_one",
                       render_verification_payload(mini_plan, mini)["mapping_one_to_one"],
                       True))
    return cases


# ---------------------------------------------------------------------------
# 9. 步骤实现
# ---------------------------------------------------------------------------


class Step029(Step):
    """029 data_source_design：真实的数据源 schema、合法可核校验与变量一一对应。"""

    SPEC_NUM = 29  # 与 steps_data.py 的 num=29 对应（审计按字面量校验）
    requires_human = True
    description = ("登记数据来源清单与采集协议，做许可证/伦理合法可核校验、"
                   "采集字段与 026 变量一一对应双向校验、可靠性分级与程序化验收")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.reference = reference_date_of(self.config)
        self.plan: DataPlan | None = None
        self.analysis: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.plan = load_data_plan(self.ctx, self.config)

    def _analyze(self) -> None:
        assert self.plan is not None
        self.analysis = build_analysis(self.plan)

    def _validate_input(self) -> None:
        """输入的最小结构门槛：变量数/来源数达到配置下限，否则阻塞。"""
        assert self.plan is not None
        min_vars = int(self.config["min_variables"])
        min_sources = int(self.config["min_sources"])
        if len(self.plan.variables) < min_vars:
            raise VariableMappingError(
                f"026 变量数 {len(self.plan.variables)} 少于下限 {min_vars}")
        if len(self.plan.sources) < min_sources:
            raise DataSourceSchemaError(
                f"数据源数 {len(self.plan.sources)} 少于下限 {min_sources}")

    def _write(self) -> list[Any]:
        assert self.plan is not None
        store = self.store
        self.selftest_results = self_test()
        plan = self.plan
        analysis = self.analysis
        written: list[Any] = []

        written.append(store.write_json(ARTIFACT_PLAN_JSON, {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            "reference_date": self.reference.isoformat(),
            "plan": plan.to_dict(),
        }))
        written.append(store.write_csv(
            ARTIFACT_SOURCES_CSV, render_source_rows(plan, analysis),
            fieldnames=list(SOURCE_CSV_FIELDS)))
        written.append(store.write_csv(
            ARTIFACT_FIELDS_CSV, render_field_rows(plan, analysis),
            fieldnames=list(FIELD_CSV_FIELDS)))
        written.append(store.write_csv(
            ARTIFACT_COMPLIANCE_CSV, render_compliance_rows(plan, analysis),
            fieldnames=list(COMPLIANCE_CSV_FIELDS)))
        written.append(store.write_csv(
            ARTIFACT_RELIABILITY_CSV, render_reliability_rows(plan, analysis),
            fieldnames=list(RELIABILITY_CSV_FIELDS)))
        written.append(store.write_json(
            ARTIFACT_MAPPING_JSON, render_mapping_payload(analysis)))
        written.append(store.write_json(
            ARTIFACT_ETHICS_JSON, render_ethics_payload(plan, analysis)))
        written.append(store.write_json(
            ARTIFACT_CHECKLIST_JSON, render_checklist_payload(analysis)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION, render_verification_payload(plan, analysis)))

        # 报告内要渲染验收断言表，存在自引用；两遍渲染使报告内断言状态与最终一致。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(
            plan, analysis, preview_checks, self.reference)
        main_rel = self.spec.artifact_rel
        written.append(store.write_text(main_rel, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(
            plan, analysis, final_checks, self.reference)
        store.write_text(main_rel, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._validate_input()
        self._analyze()
        written = self._write()
        assert self.plan is not None
        mapping: MappingResult = self.analysis["mapping"]
        compliant = sum(1 for r in self.analysis["compliance"].values()
                        if r.status == "compliant")
        return self.ctx.result(
            artifacts=written,
            metrics={
                "source_count": len(self.plan.sources),
                "variable_count": len(self.plan.variables),
                "field_count": sum(s.field_count for s in self.plan.sources),
                "compliant_source_count": compliant,
                "mapping_one_to_one": mapping.one_to_one,
                "missing_field_count": len(mapping.missing),
                "extra_field_count": len(mapping.extra),
                "field_definition_mismatch_count": len(self.analysis["mismatches"]),
                "duplicate_source_count": len(self.analysis["dedup_removed"]),
                "unresolved_item_count": len(self.analysis["unresolved"]),
                "upstream_026_available": bool(
                    self.plan.upstream_status["step_026_variables"]["available"]),
                "upstream_028_available": bool(
                    self.plan.upstream_status["step_028_conditions"]["available"]),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.plan.data_origin,
            },
            note="来源、字段、变量、许可证、审批号均来自输入材料；程序只做结构化、"
                 "合法可核校验与一一对应复算，不代写研究内容、不代替人工审批",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 029 的验收标准逐条转成基于产物内容/真实结果的复核断言。"""
        plan = self.plan
        checks: list[Check] = []
        if plan is None or not self.analysis:
            return [Check("dataset_loaded", False, "数据集或分析结果未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(self.spec.artifact_rel)
            except (FileNotFoundError, OSError):
                report_text = ""
        analysis = self.analysis
        compliance = analysis["compliance"]
        triggers = analysis["triggers"]
        reliability = analysis["reliability"]
        mapping: MappingResult = analysis["mapping"]
        main_rel = self.spec.artifact_rel

        checks.append(Check(
            "main_artifact_named_by_spec",
            self.store.exists(main_rel) and main_rel == ARTIFACT_MD,
            f"主产物 {main_rel} 存在且与 spec_of({STEP_NUM}).artifact_rel 一致",
            main_rel))
        checks.append(Check(
            "every_source_license_in_allowed_enum",
            bool(plan.sources) and all(
                compliance[s.id].license_allowed for s in plan.sources),
            f"{sum(1 for s in plan.sources if compliance[s.id].license_allowed)}"
            f"/{len(plan.sources)} 个来源许可证属于允许枚举",
            ARTIFACT_ETHICS_JSON))
        checks.append(Check(
            "ethics_approval_present_when_required",
            all((not triggers[s.id].requires_approval)
                or compliance[s.id].ethics_approval_valid
                for s in plan.sources),
            "触发伦理审查的来源均具备格式合法的审批号",
            ARTIFACT_ETHICS_JSON))
        checks.append(Check(
            "no_non_compliant_sources",
            bool(plan.sources) and all(
                compliance[s.id].status == "compliant" for s in plan.sources),
            f"合规来源 {sum(1 for r in compliance.values() if r.status == 'compliant')}"
            f"/{len(compliance)}",
            ARTIFACT_COMPLIANCE_CSV))
        checks.append(Check(
            "variable_field_one_to_one",
            mapping.one_to_one and not mapping.missing and not mapping.extra
            and not mapping.duplicate_targets,
            f"一一对应={mapping.one_to_one}，缺失 {len(mapping.missing)} 个，"
            f"多余 {len(mapping.extra)} 个",
            ARTIFACT_MAPPING_JSON))
        checks.append(Check(
            "no_field_definition_mismatch",
            not analysis["mismatches"],
            f"字段类型/单位/取值范围不一致 {len(analysis['mismatches'])} 项",
            ARTIFACT_MAPPING_JSON))
        checks.append(Check(
            "no_duplicate_sources",
            not analysis["dedup_removed"],
            f"疑似重复来源 {len(analysis['dedup_removed'])} 组（仅标记不删除）",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "every_source_has_valid_sampling_plan",
            not [i for i in analysis["sampling_issues"]
                 if i["severity"] == "error"],
            f"采样计划阻断级问题 "
            f"{sum(1 for i in analysis['sampling_issues'] if i['severity'] == 'error')} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "sensitive_sources_have_desensitization",
            not [i for i in analysis["desens_issues"]
                 if i["severity"] == "error"],
            f"脱敏计划阻断级问题 "
            f"{sum(1 for i in analysis['desens_issues'] if i['severity'] == 'error')} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "no_blocking_unresolved_items",
            not [i for i in analysis["unresolved"] if i["severity"] == "error"],
            f"阻断级未决项 "
            f"{sum(1 for i in analysis['unresolved'] if i['severity'] == 'error')} 条",
            ARTIFACT_CHECKLIST_JSON))
        checks.append(Check(
            "all_reliability_tiers_valid",
            bool(plan.sources) and all(
                reliability[s.id].tier in RELIABILITY_TIERS
                and 0.0 <= reliability[s.id].score <= 1.0
                for s in plan.sources),
            "全部来源可靠性已按公开公式分级且分数在 [0,1]",
            ARTIFACT_RELIABILITY_CSV))
        try:
            plan_payload = self.store.read_json(ARTIFACT_PLAN_JSON)
            roundtrip_ok = (DataPlan.from_dict(plan_payload["plan"]).to_dict()
                            == plan_payload["plan"])
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "结构化 JSON 反序列化后与写入内容一致",
            ARTIFACT_PLAN_JSON))
        expected_field_rows = sum(s.field_count for s in plan.sources)
        try:
            csv_field_rows = io.read_csv(self.store.resolve(ARTIFACT_FIELDS_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_field_rows = []
        checks.append(Check(
            "field_csv_row_count_matches",
            len(csv_field_rows) == expected_field_rows,
            f"字段 CSV 行数 {len(csv_field_rows)} 应等于采集字段总数 "
            f"{expected_field_rows}",
            ARTIFACT_FIELDS_CSV))
        checks.append(Check(
            "report_contains_all_source_ids",
            bool(report_text) and all(s.id in report_text for s in plan.sources),
            "Markdown 报告包含全部数据源 ID",
            ARTIFACT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and plan.data_origin in report_text,
            f"报告声明数据来源 {plan.data_origin}",
            ARTIFACT_MD))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准，便于人工复核",
            ARTIFACT_MD))
        checks.append(Check(
            "upstream_status_recorded",
            "step_026_variables" in plan.upstream_status
            and "step_028_conditions" in plan.upstream_status
            and all("available" in v for v in plan.upstream_status.values()),
            "可选上游 026/028 的存在性如实记录（缺失不阻塞）",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step029


# ---------------------------------------------------------------------------
# 10. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 029 data_source_design：数据源清单、合法可核校验、"
                    "采集字段与 026 变量一一对应、可靠性分级与程序化验收")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不需要任何外部文件）")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部内置自测名称")
    args = parser.parse_args(argv)

    if args.list_tests:
        for case in self_test():
            print(f"{'PASS' if case['passed'] else 'FAIL'}  {case['name']}")
        return 0
    if args.self_test:
        cases = self_test()
        failed = [c for c in cases if not c["passed"]]
        for case in failed:
            print(f"FAIL {case['name']}: actual={case['actual']!r} "
                  f"expected={case['expected']!r}")
        print(f"自测 {len(cases) - len(failed)}/{len(cases)} 通过")
        return 0 if not failed else 1
    if args.selftest:
        from research_agent.core import context_for
        ctx = context_for(STEP_NUM, mode="selftest")
        result = STEP_CLASS(ctx).execute()
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
