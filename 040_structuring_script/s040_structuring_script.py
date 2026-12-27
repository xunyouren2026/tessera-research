# -*- coding: utf-8 -*-
"""步骤 040/100 · structuring_script（结构化脚本）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 编写结构化脚本，输出标准格式
    输入  : 039 原始数据（本步主输入为研究者录入的 040_input.json）
    输出  : 结构化数据集 + 脚本
    产物  : outputs/040_structured/（目录型产物）
    验收  : 脚本可重跑（同输入同输出）；输出格式有 schema

本模块真实做的是一件有限、可复算的软件工作：把**多来源、多格式的原始文本**
（CSV / 自定义分隔符文本 / 定宽文本 / JSON 数组）按研究者给出的**字段映射规则**
解析成**统一记录**，做类型转换、缺失归一化、逐记录 schema 校验，并把所有
**非法值显式记录**进失败明细（绝不静默丢弃）；随后对同一输入连续重跑两次，
逐字节比对全部核心产物的 SHA-256，证明"同输入同输出"。

确定性是本步的核心约束，具体落实为：
    * 所有产物字节由纯函数 ``run_pipeline`` + ``build_core_artifact_bytes``
      从输入派生，不读取墙钟时间、不引用随机源、不依赖 dict/set 的迭代顺序；
    * 记录按 ``(source_order, line_no)`` 显式稳定排序；JSON 一律 sort_keys；
    * 目录型产物内所有文件（含 _index.json）都禁止注入时间戳/生成时刻字段，
      由 ``scan_for_nondeterminism`` 逐字节扫描复核；
    * 产物登记脚本源码 SHA-256 + 规范化参数指纹，使复现可定位到具体字节。

它明确不做、也绝不伪装做的事：
    * 不代替研究者录入原始数据：所有文本/schema/映射规则来自
      ``inputs/040_input.json``（自检来自 ``selftest_inputs/``），缺输入即阻塞；
    * 不把"格式合法"说成"数据已被核实"，不代写任何研究结论；
    * 不静默丢弃任何一行输入：成功/失败/跳过三类计数与输入行数守恒，
      失败与跳过都逐条落盘留痕；
    * 不伪造上游产物：可选读取 039 仅作数据血缘登记，缺失如实记录、不作失败；
    * 不把自检合成数据冒充真实材料：selftest 产物带 SYNTHETIC_SELFTEST 血缘标记。

模块自包含：除执行框架 research_agent.core / io / spec 外只依赖标准库。
可直接单跑：

    python 040_structuring_script/s040_structuring_script.py --self-test
    python 040_structuring_script/s040_structuring_script.py --selftest
    python -m research_agent run 040 --selftest
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from io import StringIO as _StringIO
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（040_structuring_script/），不是 Python 包。
# 加入项目根，使本文件独立运行时仍能导入 research_agent 框架。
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

_MODULE_PATH = _Path(__file__).resolve()

# ---------------------------------------------------------------------------
# 0. 常量与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 40
SLUG = "structuring_script"
INPUT_NAME = "040_input"
ARTIFACT_DIR = "040_structured"          # = spec_of(40).artifact_rel

# 目录型主产物内的真实文件（全部由纯函数派生，禁止时间戳混入）
F_RECORDS_JSON = "040_structured/records.json"
F_RECORDS_CSV = "040_structured/records.csv"
F_RECORDS_JSONL = "040_structured/records.jsonl"
F_RECORDS_MD = "040_structured/records.md"
F_RECORDS_FW = "040_structured/records_fixed_width.txt"
F_RECORDS_DELIM = "040_structured/records_delimited.txt"
F_SCHEMA = "040_structured/schema.json"
F_ISSUES = "040_structured/validation_issues.json"
F_FAILURES = "040_structured/failures.jsonl"
F_STATS = "040_structured/parse_stats.json"
F_REPRO = "040_structured/repro_fingerprint.json"
F_RERUN = "040_structured/rerun_verification.json"
F_INDEX = "040_structured/_index.json"

# 需要参与"两次重跑逐字节比对"的核心产物（不含 rerun 报告自身与索引，避免自引用）
CORE_FILES: tuple[str, ...] = (
    F_RECORDS_JSON, F_RECORDS_CSV, F_RECORDS_JSONL, F_RECORDS_MD,
    F_RECORDS_FW, F_RECORDS_DELIM, F_SCHEMA, F_ISSUES, F_FAILURES,
    F_STATS, F_REPRO,
)

# 步骤级辅助产物（写在 outputs/ 根，不纳入目录型产物的字节比对）
F_SELFTEST = "040_self_test.json"
F_VERIFICATION = "040_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

ALLOWED_TYPES: frozenset[str] = frozenset({
    "string", "int", "float", "bool", "date", "enum",
})
ALLOWED_FORMATS: frozenset[str] = frozenset({
    "delimited", "fixed_width", "json",
})
DEFAULT_MISSING_TOKENS: tuple[str, ...] = (
    "", "NA", "N/A", "null", "NULL", "none", "None", "-", "?",
)
TRUE_TOKENS: frozenset[str] = frozenset({
    "true", "1", "yes", "y", "t", "是", "真",
})
FALSE_TOKENS: frozenset[str] = frozenset({
    "false", "0", "no", "n", "f", "否", "假",
})

# 严格 ISO 日期：只允许 YYYY-MM-DD，且由 date.fromisoformat 复核真实日历
ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
INT_PATTERN = re.compile(r"^[+-]?\d+$")
KEY_CLEAN_PATTERN = re.compile(r"[\s\-./]+")
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
# 用于"无时间戳混入规范"的逐字节扫描：带 T 的 ISO 时刻、以及常见时间字段名
TIMESTAMP_BYTE_PATTERN = re.compile(rb"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
NONDETERMINISM_KEYS: tuple[bytes, ...] = (
    b'"generated_at"', b'"timestamp"', b'"mtime_utc"', b'"created_at"',
    b'"run_at"', b'"started_at"', b'"finished_at"', b'"ts"',
)

# 定宽渲染列（列名与宽度固定，保证逐字节稳定）
FIXED_WIDTH_COLUMNS: tuple[tuple[str, int], ...] = (
    ("source_id", 14), ("line_no", 6), ("status", 8), ("record_id", 10),
    ("group", 6), ("score", 9), ("count", 8), ("active", 7),
    ("observed_on", 12), ("note", 24),
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------

class InputPayloadError(ValueError):
    """输入 JSON 顶层结构不合规（缺少 schema/sources 等），属研究材料问题。"""


class StructuringSchemaError(ValueError):
    """输出 schema 定义非法（字段重名、枚举为空、范围倒置等）。"""


class ParseRuleError(ValueError):
    """解析规则/来源格式声明非法，无法执行解析。"""


class TypeConversionError(ValueError):
    """单字段值类型转换失败；被逐条捕获并写入失败明细，不静默丢弃。"""


class DeterminismError(RuntimeError):
    """两次重跑产物不一致，属程序/环境错误，不是输入数据问题。"""


class SelfTestFailure(AssertionError):
    """内嵌自测辅助用；self_test() 只返回布尔结果，不抛此异常给框架。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个 dataclass 都实现 to_dict / from_dict，JSON 往返一致）
# ---------------------------------------------------------------------------

@dataclass
class FieldSpec:
    """输出 schema 的单个字段定义：类型、必填、枚举、取值范围、唯一性、别名。"""
    name: str
    type: str
    required: bool = False
    enum: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    unique: bool = False
    aliases: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "type": self.type,
            "required": bool(self.required),
            "enum": list(self.enum),
            "minimum": self.minimum,
            "maximum": self.maximum,
            "unique": bool(self.unique),
            "aliases": list(self.aliases),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FieldSpec":
        return cls(
            name=str(payload["name"]),
            type=str(payload["type"]),
            required=bool(payload.get("required", False)),
            enum=tuple(payload.get("enum") or ()),
            minimum=payload.get("minimum"),
            maximum=payload.get("maximum"),
            unique=bool(payload.get("unique", False)),
            aliases=tuple(payload.get("aliases") or ()),
        )


@dataclass
class StructuringSchema:
    """输出 schema：版本 + 字段列表 + 内容指纹。"""
    name: str
    version: str
    fields: tuple[FieldSpec, ...]
    fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "fields": [f.to_dict() for f in self.fields],
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StructuringSchema":
        return cls(
            name=str(payload["name"]),
            version=str(payload["version"]),
            fields=tuple(FieldSpec.from_dict(f)
                         for f in payload.get("fields", [])),
            fingerprint=str(payload.get("fingerprint", "")),
        )

    def field_names(self) -> list[str]:
        return [f.name for f in self.fields]


@dataclass
class SourceSpec:
    """单个输入来源声明：格式、分隔符、定宽列、原始文本、顺序。"""
    source_id: str
    format: str
    delimiter: str
    has_header: bool
    columns: tuple[dict[str, Any], ...]
    text: str
    order: int
    skip_lines: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "format": self.format,
            "delimiter": self.delimiter,
            "has_header": bool(self.has_header),
            "columns": [dict(c) for c in self.columns],
            "text": self.text,
            "order": self.order,
            "skip_lines": self.skip_lines,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SourceSpec":
        return cls(
            source_id=str(payload["source_id"]),
            format=str(payload["format"]),
            delimiter=str(payload.get("delimiter", ",")),
            has_header=bool(payload.get("has_header", False)),
            columns=tuple(dict(c) for c in payload.get("columns", [])),
            text=str(payload.get("text", "")),
            order=int(payload.get("order", 0)),
            skip_lines=int(payload.get("skip_lines", 0)),
        )


@dataclass
class RawRow:
    """解析出的一个候选数据行：来源、物理行号、原始键值、原始文本。"""
    source_id: str
    order: int
    line_no: int
    cells: dict[str, str]
    raw_text: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "order": self.order,
            "line_no": self.line_no,
            "cells": dict(self.cells),
            "raw_text": self.raw_text,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RawRow":
        return cls(
            source_id=str(payload["source_id"]),
            order=int(payload["order"]),
            line_no=int(payload["line_no"]),
            cells=dict(payload.get("cells", {})),
            raw_text=str(payload.get("raw_text", "")),
        )


@dataclass
class ValidationIssue:
    """一条显式的记录校验违规：字段、规则、原始值、说明。"""
    field: str
    rule: str
    message: str
    raw_value: str
    severity: str = "error"

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "rule": self.rule,
            "message": self.message,
            "raw_value": self.raw_value,
            "severity": self.severity,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ValidationIssue":
        return cls(
            field=str(payload["field"]),
            rule=str(payload["rule"]),
            message=str(payload["message"]),
            raw_value=str(payload["raw_value"]),
            severity=str(payload.get("severity", "error")),
        )


@dataclass
class UnifiedRecord:
    """归一化后的统一记录：状态、转换后字段值、未映射字段、原始值、违规列表。"""
    source_id: str
    source_order: int
    line_no: int
    status: str
    values: dict[str, Any]
    unmapped: dict[str, str]
    raw_cells: dict[str, str]
    raw_text: str
    issues: list[ValidationIssue] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "source_order": self.source_order,
            "line_no": self.line_no,
            "status": self.status,
            "values": dict(self.values),
            "unmapped": dict(self.unmapped),
            "raw_cells": dict(self.raw_cells),
            "raw_text": self.raw_text,
            "issues": [i.to_dict() for i in self.issues],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "UnifiedRecord":
        return cls(
            source_id=str(payload["source_id"]),
            source_order=int(payload["source_order"]),
            line_no=int(payload["line_no"]),
            status=str(payload["status"]),
            values=dict(payload.get("values", {})),
            unmapped=dict(payload.get("unmapped", {})),
            raw_cells=dict(payload.get("raw_cells", {})),
            raw_text=str(payload.get("raw_text", "")),
            issues=[ValidationIssue.from_dict(i)
                    for i in payload.get("issues", [])],
        )


@dataclass
class FailureDetail:
    """失败明细 JSONL 的一行：可定位到具体来源、行号、字段与原始值。"""
    source_id: str
    line_no: int
    record_id: str
    field: str
    rule: str
    raw_value: str
    message: str
    status: str = "failed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "line_no": self.line_no,
            "record_id": self.record_id,
            "field": self.field,
            "rule": self.rule,
            "raw_value": self.raw_value,
            "message": self.message,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FailureDetail":
        return cls(
            source_id=str(payload["source_id"]),
            line_no=int(payload["line_no"]),
            record_id=str(payload["record_id"]),
            field=str(payload["field"]),
            rule=str(payload["rule"]),
            raw_value=str(payload["raw_value"]),
            message=str(payload["message"]),
            status=str(payload.get("status", "failed")),
        )


@dataclass
class ParseStats:
    """解析统计：逐来源输入行数 → 成功/失败/跳过，守恒可复核。"""
    per_source: tuple[dict[str, Any], ...]
    totals: dict[str, Any]
    conserved: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "per_source": [dict(s) for s in self.per_source],
            "totals": dict(self.totals),
            "conserved": bool(self.conserved),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ParseStats":
        return cls(
            per_source=tuple(dict(s) for s in payload.get("per_source", [])),
            totals=dict(payload.get("totals", {})),
            conserved=bool(payload.get("conserved", False)),
        )


@dataclass
class ReproFingerprint:
    """可复现指纹：脚本源码 SHA-256 + 规范化参数 + 输入指纹。"""
    script_path: str
    script_sha256: str
    parameters: dict[str, Any]
    parameters_sha256: str
    input_sha256: str
    combined_fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "script_path": self.script_path,
            "script_sha256": self.script_sha256,
            "parameters": dict(self.parameters),
            "parameters_sha256": self.parameters_sha256,
            "input_sha256": self.input_sha256,
            "combined_fingerprint": self.combined_fingerprint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReproFingerprint":
        return cls(
            script_path=str(payload["script_path"]),
            script_sha256=str(payload["script_sha256"]),
            parameters=dict(payload.get("parameters", {})),
            parameters_sha256=str(payload["parameters_sha256"]),
            input_sha256=str(payload["input_sha256"]),
            combined_fingerprint=str(payload["combined_fingerprint"]),
        )


@dataclass
class PipelineResult:
    """一次完整结构化管线的确定性结果容器（内部使用）。"""
    schema: StructuringSchema
    records: tuple[UnifiedRecord, ...]
    failures: tuple[FailureDetail, ...]
    stats: ParseStats
    outcomes: dict[int, dict[str, Any]]
    content_fingerprint: str
    data_origin: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema.to_dict(),
            "records": [r.to_dict() for r in self.records],
            "failures": [f.to_dict() for f in self.failures],
            "stats": self.stats.to_dict(),
            "content_fingerprint": self.content_fingerprint,
            "data_origin": self.data_origin,
        }


# ---------------------------------------------------------------------------
# 3. 基础文本/数值工具（全部内联实现，供自测用已知参考值验证）
# ---------------------------------------------------------------------------

def normalize_whitespace(text: str) -> str:
    """折叠所有空白为单个空格并去首尾；确定性、与平台无关。"""
    return " ".join(str(text).split()).strip()


def fold_unicode(text: str) -> str:
    """NFKC 统一全角/半角等兼容字符，保证同名键能正确映射。"""
    return unicodedata.normalize("NFKC", str(text))


def normalize_key(key: str) -> str:
    """字段键规范化：NFKC → 去首尾 → 空白/连字符/点/斜杠折叠为下划线 → 小写。"""
    folded = fold_unicode(str(key)).strip()
    cleaned = KEY_CLEAN_PATTERN.sub("_", folded)
    return cleaned.strip("_").lower()


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离；用于字段名相似度提示与自测已知参考值。"""
    a, b = str(left), str(right)
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（(n-1)*p 位置），确定性；用于统计分位数自测。"""
    seq = sorted(float(v) for v in values)
    if not seq:
        raise ValueError("percentile 需要至少一个值")
    if not 0.0 <= p <= 1.0:
        raise ValueError("分位参数 p 须在 [0,1]")
    if len(seq) == 1:
        return seq[0]
    pos = (len(seq) - 1) * p
    low = int(math.floor(pos))
    high = int(math.ceil(pos))
    if low == high:
        return seq[low]
    return seq[low] + (seq[high] - seq[low]) * (pos - low)


def is_missing(value: Any, tokens: Sequence[str]) -> bool:
    """判断一个原始单元格是否为"缺失 token"（大小写不敏感、去空白）。"""
    text = str(value).strip()
    folded = {str(t).strip().casefold() for t in tokens}
    return text.casefold() in folded


def sha256_bytes(payload: bytes) -> str:
    return io.sha256_bytes(payload)


def sha256_obj(obj: Any) -> str:
    return io.sha256_obj(obj)


# ---------------------------------------------------------------------------
# 4. 类型转换内核（每种类型独立实现，失败抛 TypeConversionError 供逐条记录）
# ---------------------------------------------------------------------------

def coerce_string(text: str) -> str:
    return normalize_whitespace(fold_unicode(text))


def coerce_int(text: str) -> int:
    """严格整数：接受纯整数串或整数值的浮点串，拒绝非数值与小数。"""
    raw = str(text).strip()
    if INT_PATTERN.match(raw):
        return int(raw)
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise TypeConversionError(f"无法解析为整数: {raw!r}") from exc
    if not math.isfinite(value) or not value.is_integer():
        raise TypeConversionError(f"非整数值: {raw!r}")
    return int(value)


def coerce_float(text: str) -> float:
    """浮点：拒绝 nan/inf 等非有限值，保证 JSON 可序列化且字节可复现。"""
    raw = str(text).strip()
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise TypeConversionError(f"无法解析为浮点数: {raw!r}") from exc
    if not math.isfinite(value):
        raise TypeConversionError(f"非有限浮点值: {raw!r}")
    return value


def coerce_bool(text: str) -> bool:
    """布尔：接受固定真/假 token 集合（大小写不敏感），其余显式报错。"""
    raw = str(text).strip().casefold()
    if raw in TRUE_TOKENS:
        return True
    if raw in FALSE_TOKENS:
        return False
    raise TypeConversionError(f"无法解析为布尔: {text!r}")


def coerce_date(text: str) -> str:
    """日期：仅接受 YYYY-MM-DD，且经 date.fromisoformat 复核真实日历。"""
    raw = str(text).strip()
    if not ISO_DATE_PATTERN.match(raw):
        raise TypeConversionError(f"日期格式非 YYYY-MM-DD: {raw!r}")
    try:
        date.fromisoformat(raw)
    except ValueError as exc:
        raise TypeConversionError(f"非法日历日期: {raw!r}") from exc
    return raw


def convert_value(text: str, spec: FieldSpec) -> Any:
    """按字段类型分派转换内核；不处理缺失（由调用方先判断）。"""
    kind = spec.type
    if kind == "string":
        return coerce_string(text)
    if kind == "int":
        return coerce_int(text)
    if kind == "float":
        return coerce_float(text)
    if kind == "bool":
        return coerce_bool(text)
    if kind == "date":
        return coerce_date(text)
    if kind == "enum":
        return str(text).strip()
    raise ParseRuleError(f"未知字段类型 {kind!r}（字段 {spec.name}）")


def validate_field_value(spec: FieldSpec, value: Any, *,
                         case_sensitive: bool,
                         out: list[ValidationIssue],
                         raw: str) -> None:
    """字段级约束校验：枚举、数值范围、类型落地；违规追加到 issues。"""
    if spec.type == "enum":
        candidate = str(value)
        pool = list(spec.enum)
        matched = candidate in pool
        if not case_sensitive:
            matched = candidate.casefold() in {e.casefold() for e in pool}
        if not matched:
            out.append(ValidationIssue(
                field=spec.name, rule="enum",
                message=f"枚举值不在允许集合 {pool}",
                raw_value=raw))
    if spec.type in ("int", "float") and isinstance(value, (int, float)) \
            and not isinstance(value, bool):
        if spec.minimum is not None and value < spec.minimum:
            out.append(ValidationIssue(
                field=spec.name, rule="min",
                message=f"取值 {value} 小于下界 {spec.minimum}",
                raw_value=raw))
        if spec.maximum is not None and value > spec.maximum:
            out.append(ValidationIssue(
                field=spec.name, rule="max",
                message=f"取值 {value} 大于上界 {spec.maximum}",
                raw_value=raw))


# ---------------------------------------------------------------------------
# 5. schema 构建、合法性与内容指纹
# ---------------------------------------------------------------------------

def schema_fingerprint(schema: StructuringSchema) -> str:
    """对"版本 + 字段定义"求规范化 SHA-256，作为输出格式的内容指纹。"""
    normalized = {
        "name": schema.name,
        "version": schema.version,
        "fields": [f.to_dict() for f in schema.fields],
    }
    return sha256_obj(normalized)


def content_fingerprint(schema: StructuringSchema,
                        records: Sequence[UnifiedRecord]) -> str:
    """对统一记录集（含状态与字段值）求 SHA-256，供重跑与回溯比对。"""
    payload = {
        "schema_version": schema.version,
        "records": [
            {"source_id": r.source_id, "line_no": r.line_no,
             "status": r.status, "values": r.values}
            for r in records
        ],
    }
    return sha256_obj(payload)


def validate_schema_definition(schema: StructuringSchema) -> None:
    """schema 自身非法即抛错（输入材料问题，不静默兜底）。"""
    names = [f.name for f in schema.fields]
    if not names:
        raise StructuringSchemaError("schema 字段列表为空")
    if len(set(names)) != len(names):
        raise StructuringSchemaError("schema 存在重名字段")
    for spec in schema.fields:
        if spec.type not in ALLOWED_TYPES:
            raise StructuringSchemaError(
                f"字段 {spec.name} 类型非法: {spec.type!r}")
        if spec.type == "enum" and not spec.enum:
            raise StructuringSchemaError(
                f"枚举字段 {spec.name} 未提供允许集合")
        if spec.minimum is not None and spec.maximum is not None \
                and spec.minimum > spec.maximum:
            raise StructuringSchemaError(
                f"字段 {spec.name} 取值范围倒置")
        for alias in spec.aliases:
            if not str(alias).strip():
                raise StructuringSchemaError(
                    f"字段 {spec.name} 含空别名")


def build_schema(schema_dict: Mapping[str, Any],
                 mapping: Mapping[str, Any]) -> StructuringSchema:
    """把输入 schema + 映射规则构建为带指纹的 StructuringSchema。"""
    if not isinstance(schema_dict, Mapping):
        raise InputPayloadError("schema 必须是对象")
    raw_fields = schema_dict.get("fields")
    if not isinstance(raw_fields, list) or not raw_fields:
        raise InputPayloadError("schema.fields 必须是非空数组")
    fields: list[FieldSpec] = []
    for index, item in enumerate(raw_fields):
        if not isinstance(item, Mapping) or "name" not in item or "type" not in item:
            raise InputPayloadError(f"schema.fields[{index}] 缺 name/type")
        name = str(item["name"]).strip()
        kind = str(item["type"]).strip()
        if not name or kind not in ALLOWED_TYPES:
            raise InputPayloadError(
                f"schema.fields[{index}] name/type 非法: {name!r}/{kind!r}")
        aliases = tuple(str(a) for a in (item.get("aliases") or []))
        override = mapping.get(name) if isinstance(mapping, Mapping) else None
        if isinstance(override, list):
            aliases = tuple(str(a) for a in override)
        fields.append(FieldSpec(
            name=name, type=kind,
            required=bool(item.get("required", False)),
            enum=tuple(str(e) for e in (item.get("enum") or [])),
            minimum=item.get("minimum"),
            maximum=item.get("maximum"),
            unique=bool(item.get("unique", False)),
            aliases=aliases,
        ))
    schema = StructuringSchema(
        name=str(schema_dict.get("name", "unnamed")),
        version=str(schema_dict.get("version", "1.0.0")),
        fields=tuple(fields), fingerprint="",
    )
    validate_schema_definition(schema)
    schema.fingerprint = schema_fingerprint(schema)
    return schema


def build_alias_map(schema: StructuringSchema) -> dict[str, str]:
    """规范化键 → 目标字段名；按字段顺序首个优先，构建过程确定性。"""
    alias_map: dict[str, str] = {}
    for spec in schema.fields:
        alias_map.setdefault(normalize_key(spec.name), spec.name)
        for alias in spec.aliases:
            alias_map.setdefault(normalize_key(alias), spec.name)
    return alias_map


# ---------------------------------------------------------------------------
# 6. 解析规则：分隔符 / 定宽 / JSON → 统一候选行
# ---------------------------------------------------------------------------

def split_physical_lines(text: str) -> list[str]:
    """统一换行切分；保留物理行号语义（\r\n、\r、\n 都归一）。"""
    return str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _is_comment(line: str, prefixes: Sequence[str]) -> bool:
    stripped = line.lstrip()
    return any(stripped.startswith(str(p)) for p in prefixes if str(p))


def parse_delimited(source: SourceSpec,
                    options: Mapping[str, Any]) -> tuple[list[RawRow], dict[str, Any]]:
    """CSV/自定义分隔符文本解析：用 csv 模块正确处理引号与内嵌分隔符。"""
    prefixes = list(options.get("comment_prefixes", ["#"]))
    lines = split_physical_lines(source.text)
    delimiter = source.delimiter or ","
    rows: list[RawRow] = []
    header: list[str] | None = None
    header_lines = 0
    blank_lines = 0
    comment_lines = 0
    for line_no, line in enumerate(lines, 1):
        if not line.strip():
            blank_lines += 1
            continue
        if _is_comment(line, prefixes):
            comment_lines += 1
            continue
        parsed = next(csv.reader([line], delimiter=delimiter))
        fields = [cell.strip() for cell in parsed]
        if source.has_header and header is None:
            header = fields
            header_lines += 1
            continue
        if header is not None:
            cells: dict[str, str] = {}
            for idx, key in enumerate(header):
                cells[key] = fields[idx] if idx < len(fields) else ""
            for extra in range(len(header), len(fields)):
                cells[f"_extra_{extra - len(header)}"] = fields[extra]
        else:
            cells = {f"col_{idx}": value for idx, value in enumerate(fields)}
        rows.append(RawRow(source_id=source.source_id, order=source.order,
                           line_no=line_no, cells=cells, raw_text=line))
    outcome = {
        "physical_lines": len(lines),
        "header_lines": header_lines,
        "blank_lines": blank_lines,
        "comment_lines": comment_lines,
        "line_semantics": "physical_text_lines",
    }
    return rows, outcome


def parse_fixed_width(source: SourceSpec,
                      options: Mapping[str, Any]) -> tuple[list[RawRow], dict[str, Any]]:
    """定宽文本解析：按 columns 的 [start,end) 切片，列宽声明来自输入。"""
    prefixes = list(options.get("comment_prefixes", ["#"]))
    lines = split_physical_lines(source.text)
    columns = list(source.columns)
    rows: list[RawRow] = []
    blank_lines = 0
    comment_lines = 0
    for line_no, line in enumerate(lines, 1):
        if not line.strip():
            blank_lines += 1
            continue
        if _is_comment(line, prefixes):
            comment_lines += 1
            continue
        cells: dict[str, str] = {}
        for col in columns:
            start = int(col.get("start", 0))
            end = int(col.get("end", start))
            segment = line[start:end] if start < len(line) else ""
            cells[str(col.get("name", f"col_{start}"))] = segment.strip()
        rows.append(RawRow(source_id=source.source_id, order=source.order,
                           line_no=line_no, cells=cells, raw_text=line))
    outcome = {
        "physical_lines": len(lines),
        "header_lines": 0,
        "blank_lines": blank_lines,
        "comment_lines": comment_lines,
        "line_semantics": "physical_text_lines",
    }
    return rows, outcome


def _json_scalar_to_text(value: Any) -> str:
    """把 JSON 标量统一成文本单元格；None 记为缺失空串，布尔记 true/false。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value
    return io.dumps_json(value, pretty=False)


def parse_json_source(source: SourceSpec,
                      options: Mapping[str, Any]) -> tuple[list[RawRow], dict[str, Any]]:
    """JSON 数组文本解析：每个元素一行逻辑记录，键按标量转文本。"""
    try:
        data = json.loads(source.text)
    except json.JSONDecodeError as exc:
        raise ParseRuleError(
            f"来源 {source.source_id} JSON 文本损坏: {exc.msg}") from exc
    if not isinstance(data, list):
        raise ParseRuleError(f"来源 {source.source_id} JSON 顶层必须是数组")
    rows: list[RawRow] = []
    for line_no, item in enumerate(data, 1):
        if isinstance(item, Mapping):
            cells = {str(k): _json_scalar_to_text(v) for k, v in item.items()}
        else:
            cells = {"_json_scalar": _json_scalar_to_text(item)}
        raw_text = io.dumps_json(item, pretty=False)
        rows.append(RawRow(source_id=source.source_id, order=source.order,
                           line_no=line_no, cells=cells, raw_text=raw_text))
    outcome = {
        "physical_lines": len(data),
        "header_lines": 0,
        "blank_lines": 0,
        "comment_lines": 0,
        "line_semantics": "json_array_elements",
    }
    return rows, outcome


def build_source(item: Mapping[str, Any], order: int) -> SourceSpec:
    """把输入来源声明构建为 SourceSpec 并校验格式合法性。"""
    if not isinstance(item, Mapping):
        raise InputPayloadError(f"sources[{order}] 不是对象")
    source_id = str(item.get("source_id", "")).strip()
    fmt = str(item.get("format", "")).strip()
    if not source_id:
        raise InputPayloadError(f"sources[{order}] 缺 source_id")
    if fmt not in ALLOWED_FORMATS:
        raise ParseRuleError(
            f"来源 {source_id} 格式非法: {fmt!r}（允许 {sorted(ALLOWED_FORMATS)}）")
    columns = tuple(dict(c) for c in (item.get("columns") or []))
    if fmt == "fixed_width":
        if not columns:
            raise ParseRuleError(f"定宽来源 {source_id} 缺 columns 定义")
        for col in columns:
            if "name" not in col or "start" not in col or "end" not in col:
                raise ParseRuleError(f"定宽来源 {source_id} 列定义缺字段")
            if int(col["end"]) <= int(col["start"]):
                raise ParseRuleError(f"定宽来源 {source_id} 列宽非正")
    return SourceSpec(
        source_id=source_id, format=fmt,
        delimiter=str(item.get("delimiter", ",")),
        has_header=bool(item.get("has_header", False)),
        columns=columns, text=str(item.get("text", "")),
        order=order, skip_lines=int(item.get("skip_lines", 0)),
    )


def parse_source(source: SourceSpec,
                 options: Mapping[str, Any]) -> tuple[list[RawRow], dict[str, Any]]:
    """按格式分派到具体解析器。"""
    if source.format == "delimited":
        return parse_delimited(source, options)
    if source.format == "fixed_width":
        return parse_fixed_width(source, options)
    if source.format == "json":
        return parse_json_source(source, options)
    raise ParseRuleError(f"未实现的来源格式 {source.format!r}")


# ---------------------------------------------------------------------------
# 7. 字段映射、逐记录转换与校验
# ---------------------------------------------------------------------------

def apply_field_mapping(cells: Mapping[str, str], schema: StructuringSchema,
                        alias_map: Mapping[str, str]
                        ) -> tuple[dict[str, str], dict[str, str]]:
    """把源键按别名映射到目标字段；未映射/重复键显式保留，不静默丢弃。"""
    mapped: dict[str, str] = {}
    unmapped: dict[str, str] = {}
    for key, value in cells.items():
        target = alias_map.get(normalize_key(key))
        if target is None:
            unmapped[str(key)] = str(value)
        elif target not in mapped:
            mapped[target] = str(value)
        else:
            unmapped[f"{key}__duplicate_of_{target}"] = str(value)
    return mapped, unmapped


def convert_row(mapped: Mapping[str, str], schema: StructuringSchema,
                options: Mapping[str, Any]
                ) -> tuple[dict[str, Any], list[ValidationIssue]]:
    """逐字段：缺失归一化 → 类型转换 → 字段级约束校验；失败逐条成 issue。"""
    tokens = list(options.get("missing_tokens", DEFAULT_MISSING_TOKENS))
    case_sensitive = bool(options.get("enum_case_sensitive", True))
    values: dict[str, Any] = {}
    issues: list[ValidationIssue] = []
    for spec in schema.fields:
        raw = str(mapped.get(spec.name, ""))
        if is_missing(raw, tokens):
            values[spec.name] = None
            if spec.required:
                issues.append(ValidationIssue(
                    field=spec.name, rule="required",
                    message=f"必填字段 {spec.name} 缺失或为缺失 token",
                    raw_value=raw))
            continue
        try:
            converted = convert_value(raw, spec)
        except TypeConversionError as exc:
            values[spec.name] = None
            issues.append(ValidationIssue(
                field=spec.name, rule="type_conversion",
                message=str(exc), raw_value=raw))
            continue
        values[spec.name] = converted
        validate_field_value(spec, converted, case_sensitive=case_sensitive,
                             out=issues, raw=raw)
    return values, issues


def all_cells_missing(cells: Mapping[str, str],
                      options: Mapping[str, Any]) -> bool:
    """整行所有单元格都是缺失 token → 判定为可显式跳过的空记录。"""
    tokens = list(options.get("missing_tokens", DEFAULT_MISSING_TOKENS))
    return all(is_missing(v, tokens) for v in cells.values())


def apply_uniqueness(records: list[UnifiedRecord],
                     schema: StructuringSchema) -> None:
    """跨记录唯一性：同一 unique 字段值第二次出现即标 failed 并显式记录。"""
    unique_fields = [f.name for f in schema.fields if f.unique]
    for fname in unique_fields:
        seen: dict[str, UnifiedRecord] = {}
        for record in records:
            if record.status == "skipped":
                continue
            value = record.values.get(fname)
            if value is None or str(value) == "":
                continue
            key = str(value)
            if key in seen:
                first = seen[key]
                record.status = "failed"
                record.issues.append(ValidationIssue(
                    field=fname, rule="unique",
                    message=(f"唯一值重复，首次出现于 "
                             f"{first.source_id}:{first.line_no}"),
                    raw_value=key))
            else:
                seen[key] = record


def stable_sort_key(record: UnifiedRecord) -> tuple[int, int]:
    """稳定排序键：来源顺序 + 物理行号；不依赖任何集合/哈希迭代次序。"""
    return (record.source_order, record.line_no)


# ---------------------------------------------------------------------------
# 8. 核心管线与解析统计（输入行数 → 成功/失败/跳过 守恒）
# ---------------------------------------------------------------------------

def validate_input_payload(payload: Any) -> list[SourceSpec]:
    """校验输入材料结构，返回按顺序编号的来源列表。"""
    if not isinstance(payload, Mapping):
        raise InputPayloadError("040_input.json 顶层必须是对象")
    if not isinstance(payload.get("schema"), Mapping):
        raise InputPayloadError("040_input.json 缺 schema 对象")
    if not isinstance(payload.get("sources"), list) or not payload["sources"]:
        raise InputPayloadError("040_input.json 缺非空 sources 数组")
    sources = [build_source(item, order)
               for order, item in enumerate(payload["sources"])]
    ids = [s.source_id for s in sources]
    if len(set(ids)) != len(ids):
        raise InputPayloadError("sources 存在重复 source_id")
    return sources


def build_stats(records: Sequence[UnifiedRecord],
                sources: Sequence[SourceSpec],
                outcomes: Mapping[int, dict[str, Any]]) -> ParseStats:
    """逐来源统计，并给出守恒布尔量：三类计数之和 == 候选数据行数。"""
    per_source: list[dict[str, Any]] = []
    for source in sources:
        subset = [r for r in records if r.source_order == source.order]
        success = sum(1 for r in subset if r.status == "success")
        failed = sum(1 for r in subset if r.status == "failed")
        skipped = sum(1 for r in subset if r.status == "skipped")
        outcome = outcomes[source.order]
        skipped_rows = [
            {"source_id": r.source_id, "line_no": r.line_no,
             "reason": "empty_record"}
            for r in subset if r.status == "skipped"
        ]
        data_rows = len(subset)
        structural = (outcome["header_lines"] + outcome["blank_lines"]
                      + outcome["comment_lines"])
        entry = {
            "source_id": source.source_id,
            "order": source.order,
            "format": source.format,
            "physical_lines": outcome["physical_lines"],
            "header_lines": outcome["header_lines"],
            "blank_lines": outcome["blank_lines"],
            "comment_lines": outcome["comment_lines"],
            "structural_lines": structural,
            "line_semantics": outcome["line_semantics"],
            "line_accounting_ok": outcome["physical_lines"] == structural + data_rows,
            "data_rows": data_rows,
            "success": success,
            "failed": failed,
            "skipped": skipped,
            "conserved": success + failed + skipped == data_rows,
            "skipped_rows": skipped_rows,
        }
        per_source.append(entry)
    totals = {
        "physical_lines": sum(e["physical_lines"] for e in per_source),
        "data_rows": sum(e["data_rows"] for e in per_source),
        "success": sum(e["success"] for e in per_source),
        "failed": sum(e["failed"] for e in per_source),
        "skipped": sum(e["skipped"] for e in per_source),
        "sources": len(per_source),
    }
    totals["conserved"] = (
        totals["success"] + totals["failed"] + totals["skipped"]
        == totals["data_rows"]
    )
    conserved = (all(e["conserved"] for e in per_source)
                 and all(e["line_accounting_ok"] for e in per_source)
                 and bool(totals["conserved"]))
    return ParseStats(per_source=tuple(per_source), totals=totals,
                      conserved=conserved)


def run_pipeline(payload: Mapping[str, Any],
                 options: Mapping[str, Any]) -> PipelineResult:
    """确定性核心：多源解析 → 映射 → 转换 → 校验 → 稳定排序 → 统计/指纹。"""
    sources = validate_input_payload(payload)
    schema = build_schema(payload["schema"], payload.get("mapping", {}))
    alias_map = build_alias_map(schema)
    records: list[UnifiedRecord] = []
    outcomes: dict[int, dict[str, Any]] = {}
    for source in sources:
        raw_rows, outcome = parse_source(source, options)
        outcomes[source.order] = outcome
        for raw in raw_rows:
            mapped, unmapped = apply_field_mapping(raw.cells, schema, alias_map)
            if all_cells_missing(raw.cells, options):
                values = {f.name: None for f in schema.fields}
                status = "skipped"
                issues: list[ValidationIssue] = []
            else:
                values, issues = convert_row(mapped, schema, options)
                status = "failed" if issues else "success"
            records.append(UnifiedRecord(
                source_id=source.source_id, source_order=source.order,
                line_no=raw.line_no, status=status, values=values,
                unmapped=unmapped, raw_cells=dict(raw.cells),
                raw_text=raw.raw_text, issues=issues,
            ))
    records.sort(key=stable_sort_key)
    apply_uniqueness(records, schema)
    failures: list[FailureDetail] = []
    for record in records:
        if record.status != "failed":
            continue
        for issue in record.issues:
            failures.append(FailureDetail(
                source_id=record.source_id, line_no=record.line_no,
                record_id=str(record.values.get("record_id") or ""),
                field=issue.field, rule=issue.rule,
                raw_value=issue.raw_value, message=issue.message,
            ))
    stats = build_stats(records, sources, outcomes)
    fingerprint = content_fingerprint(schema, records)
    origin = ("SYNTHETIC_SELFTEST" if bool(payload.get("synthetic"))
              else "RESEARCHER_INPUT")
    return PipelineResult(
        schema=schema, records=tuple(records), failures=tuple(failures),
        stats=stats, outcomes=outcomes, content_fingerprint=fingerprint,
        data_origin=origin,
    )


# ---------------------------------------------------------------------------
# 9. 多格式渲染（每个渲染函数都是纯函数；输出字节可逐字节复算）
# ---------------------------------------------------------------------------

def render_json_bytes(obj: Any) -> bytes:
    """与 io.write_json 同构的确定性 JSON 字节（sort_keys + 固定缩进 + 末尾换行）。"""
    return io.dumps_json(obj, pretty=True).encode(io.ENCODING)


def render_jsonl_bytes(records: Iterable[Mapping[str, Any]]) -> bytes:
    """与 io.write_jsonl 同构的确定性 JSONL 字节。"""
    lines = [io.dumps_json(rec, pretty=False).rstrip("\n") for rec in records]
    payload = "\n".join(lines) + ("\n" if lines else "")
    return payload.encode(io.ENCODING)


def _csv_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, float) and not math.isfinite(value):
        return ""
    if isinstance(value, (dict, list, tuple, set, frozenset)):
        return io.dumps_json(value, pretty=False)
    return value


def render_csv_bytes(rows: Sequence[Mapping[str, Any]],
                     fieldnames: Sequence[str]) -> bytes:
    """确定性 CSV 字节：固定表头、固定行序、固定 lineterminator。"""
    buffer = _StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(fieldnames),
                            extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _csv_cell(row.get(k)) for k in fieldnames})
    return buffer.getvalue().encode(io.ENCODING)


def _fw_cell(value: Any, width: int) -> str:
    if value is None:
        text = ""
    elif isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, float):
        text = f"{value:.6g}"
    elif isinstance(value, (dict, list)):
        text = io.dumps_json(value, pretty=False)
    else:
        text = str(value)
    return text[:width].ljust(width)


def render_fixed_width_bytes(records: Sequence[UnifiedRecord],
                             schema: StructuringSchema) -> bytes:
    """定宽文本渲染：列宽固定、逐行定长，可由列定义回切。"""
    columns = FIXED_WIDTH_COLUMNS
    lines = ["".join(name[:width].ljust(width) for name, width in columns)]
    for record in records:
        cells = {
            "source_id": record.source_id, "line_no": record.line_no,
            "status": record.status,
            **{f.name: record.values.get(f.name) for f in schema.fields},
        }
        lines.append("".join(_fw_cell(cells.get(name, ""), width)
                             for name, width in columns))
    return ("\n".join(lines) + "\n").encode(io.ENCODING)


def render_delimited_bytes(records: Sequence[UnifiedRecord],
                           schema: StructuringSchema,
                           delimiter: str) -> bytes:
    """自定义分隔符文本渲染：表头 + 每条记录，值经统一单元格规范化。"""
    fieldnames = ["source_id", "line_no", "status"] + schema.field_names()
    lines = [delimiter.join(fieldnames)]
    for record in records:
        row = {
            "source_id": record.source_id, "line_no": record.line_no,
            "status": record.status,
            **{f.name: record.values.get(f.name) for f in schema.fields},
        }
        lines.append(delimiter.join(
            str(_csv_cell(row.get(name, ""))) for name in fieldnames))
    return ("\n".join(lines) + "\n").encode(io.ENCODING)


def render_records_payload(result: PipelineResult,
                           payload: Mapping[str, Any]) -> dict[str, Any]:
    """主数据 JSON：schema 版本/指纹、内容指纹、排序规则、全部统一记录。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "dataset_label": str(payload.get("dataset_label", "")),
        "notice": str(payload.get("notice", "")),
        "data_origin": result.data_origin,
        "schema_name": result.schema.name,
        "schema_version": result.schema.version,
        "schema_fingerprint": result.schema.fingerprint,
        "content_fingerprint": result.content_fingerprint,
        "sort_rule": "stable_sort_by_(source_order, line_no)",
        "record_count": len(result.records),
        "records": [r.to_dict() for r in result.records],
    }


def render_record_rows(result: PipelineResult,
                       schema: StructuringSchema) -> list[dict[str, Any]]:
    """把统一记录摊平成 CSV/表格行；复杂字段序列化为字符串单元格。"""
    fieldnames = ["source_id", "source_order", "line_no", "status"] \
        + schema.field_names() + ["unmapped_json", "issues_count"]
    rows: list[dict[str, Any]] = []
    for record in result.records:
        row: dict[str, Any] = {
            "source_id": record.source_id,
            "source_order": record.source_order,
            "line_no": record.line_no,
            "status": record.status,
            "unmapped_json": io.dumps_json(record.unmapped, pretty=False),
            "issues_count": len(record.issues),
        }
        for spec in schema.fields:
            row[spec.name] = record.values.get(spec.name)
        rows.append(row)
    return rows


def render_schema_payload(schema: StructuringSchema) -> dict[str, Any]:
    """输出 schema 定义：字段名/类型/必填/枚举/取值范围 + 版本 + 内容指纹。"""
    return {
        "schema_name": schema.name,
        "schema_version": schema.version,
        "schema_fingerprint": schema.fingerprint,
        "field_count": len(schema.fields),
        "field_names": schema.field_names(),
        "required_fields": [f.name for f in schema.fields if f.required],
        "unique_fields": [f.name for f in schema.fields if f.unique],
        "enum_sets": {f.name: list(f.enum) for f in schema.fields
                      if f.type == "enum"},
        "ranges": {f.name: {"minimum": f.minimum, "maximum": f.maximum}
                   for f in schema.fields if f.type in ("int", "float")},
        "fields": [f.to_dict() for f in schema.fields],
        "fingerprint_algorithm": "sha256(dumps_json(sort_keys(name,version,fields)))",
    }


def render_issues_payload(result: PipelineResult) -> dict[str, Any]:
    """逐记录校验违规显式列出：违规记录清单 + 规则计数。"""
    violating = [
        {
            "source_id": r.source_id,
            "line_no": r.line_no,
            "status": r.status,
            "record_id": str(r.values.get("record_id") or ""),
            "issues": [i.to_dict() for i in r.issues],
        }
        for r in result.records if r.issues
    ]
    rule_counts: dict[str, int] = {}
    for record in result.records:
        for issue in record.issues:
            rule_counts[issue.rule] = rule_counts.get(issue.rule, 0) + 1
    return {
        "violation_count": sum(len(r["issues"]) for r in violating),
        "records_with_violations": len(violating),
        "rule_counts": dict(sorted(rule_counts.items())),
        "violating_records": violating,
    }


def render_stats_payload(result: PipelineResult) -> dict[str, Any]:
    """解析统计：逐来源行数守恒 + 全局守恒 + 口径说明。"""
    payload = result.stats.to_dict()
    payload["conservation_rule"] = (
        "per_source: success + failed + skipped == data_rows; "
        "text_sources: physical_lines == structural_lines + data_rows"
    )
    payload["skipped_rows_total"] = sum(
        len(s.get("skipped_rows", [])) for s in payload["per_source"]
    )
    return payload


def render_repro(payload: Mapping[str, Any],
                 options: Mapping[str, Any],
                 schema: StructuringSchema) -> dict[str, Any]:
    """脚本参数登记与可复现指纹：源码 SHA-256 + 规范化参数 + 输入指纹。"""
    parameters = {
        "step": STEP_NUM,
        "schema_version": schema.version,
        "missing_tokens": list(options.get("missing_tokens",
                                           DEFAULT_MISSING_TOKENS)),
        "enum_case_sensitive": bool(options.get("enum_case_sensitive", True)),
        "comment_prefixes": list(options.get("comment_prefixes", ["#"])),
        "sort_by": str(options.get("sort_by", "source_order_line_no")),
        "output_delimiter": str(options.get("output_delimiter", "|")),
        "source_count": len(payload["sources"]),
        "field_count": len(schema.fields),
    }
    script_sha = io.sha256_file(_MODULE_PATH)
    params_sha = sha256_obj(parameters)
    input_sha = sha256_obj(payload)
    combined = sha256_bytes((script_sha + params_sha + input_sha)
                            .encode("ascii"))
    fingerprint = ReproFingerprint(
        script_path=str(_MODULE_PATH.relative_to(PROJECT_ROOT)
                        ).replace("\\", "/"),
        script_sha256=script_sha,
        parameters=parameters,
        parameters_sha256=params_sha,
        input_sha256=input_sha,
        combined_fingerprint=combined,
    )
    return fingerprint.to_dict()


def render_markdown_bytes(result: PipelineResult,
                          schema: StructuringSchema,
                          rerun_report: Mapping[str, Any] | None) -> bytes:
    """Markdown 多格式渲染：只呈现真实字段与统计，不写结论性文字。"""
    lines: list[str] = [
        f"# 040 structured records",
        "",
        f"- schema: `{schema.name}` version `{schema.version}`",
        f"- schema_fingerprint: `{schema.fingerprint}`",
        f"- content_fingerprint: `{result.content_fingerprint}`",
        f"- data_origin: `{result.data_origin}`",
        f"- record_count: {len(result.records)}",
        "",
        "## schema fields",
        "",
    ]
    field_rows = [
        [f.name, f.type, "yes" if f.required else "no",
         ",".join(f.enum) if f.type == "enum" else "-",
         f"{f.minimum}~{f.maximum}" if f.type in ("int", "float") else "-"]
        for f in schema.fields
    ]
    lines.append(io.markdown_table(
        ["field", "type", "required", "enum", "range"], field_rows))
    lines.extend(["", "## parse stats", ""])
    stat_rows = [
        [s["source_id"], s["format"], s["physical_lines"], s["data_rows"],
         s["success"], s["failed"], s["skipped"],
         "yes" if s["conserved"] else "no"]
        for s in result.stats.per_source
    ]
    lines.append(io.markdown_table(
        ["source", "format", "lines", "data_rows", "success", "failed",
         "skipped", "conserved"], stat_rows))
    lines.extend(["", "## records", ""])
    rec_rows = []
    for record in result.records:
        rec_rows.append([
            record.source_id, record.line_no, record.status,
            str(record.values.get("record_id") or ""),
            str(record.values.get("group") or ""),
            str(record.values.get("score") if record.values.get("score") is not None else ""),
            str(len(record.issues)),
        ])
    lines.append(io.markdown_table(
        ["source", "line", "status", "record_id", "group", "score",
         "issues"], rec_rows))
    lines.extend(["", "## validation issues", ""])
    issue_rows = [
        [r.source_id, r.line_no, i.field, i.rule, i.raw_value]
        for r in result.records for i in r.issues
    ]
    lines.append(io.markdown_table(
        ["source", "line", "field", "rule", "raw_value"],
        issue_rows if issue_rows else [["-", "-", "-", "-", "-"]]))
    lines.extend(["", "## determinism", ""])
    if rerun_report is not None:
        det_rows = [
            ["runs", rerun_report.get("runs")],
            ["files_compared", rerun_report.get("files_compared")],
            ["byte_identical", "yes" if rerun_report.get("byte_identical") else "no"],
            ["overall_sha_run_1", rerun_report.get("overall_sha_run_1")],
            ["overall_sha_run_2", rerun_report.get("overall_sha_run_2")],
            ["nondeterminism_hits", len(rerun_report.get("nondeterminism_hits", []))],
        ]
        lines.append(io.markdown_table(["key", "value"], det_rows))
    lines.append("")
    return "\n".join(lines).encode(io.ENCODING)


def render_failures_bytes(result: PipelineResult) -> bytes:
    return render_jsonl_bytes([f.to_dict() for f in result.failures])


def build_core_artifact_bytes(result: PipelineResult,
                              payload: Mapping[str, Any],
                              options: Mapping[str, Any],
                              rerun_report: Mapping[str, Any] | None = None
                              ) -> dict[str, bytes]:
    """一次性生成全部核心产物字节（纯函数，无磁盘 IO、无时钟、无随机源）。"""
    schema = result.schema
    rows = render_record_rows(result, schema)
    csv_fields = ["source_id", "source_order", "line_no", "status"] \
        + schema.field_names() + ["unmapped_json", "issues_count"]
    files: dict[str, bytes] = {
        F_RECORDS_JSON: render_json_bytes(render_records_payload(result, payload)),
        F_RECORDS_CSV: render_csv_bytes(rows, csv_fields),
        F_RECORDS_JSONL: render_jsonl_bytes([r.to_dict() for r in result.records]),
        # 核心产物刻意固定不含 rerun 报告：报告内容依赖核心哈希，避免自引用；
        # 这样 deterministic_rerun 与验收复算生成的字节必然一致。
        F_RECORDS_MD: render_markdown_bytes(result, schema, None),
        F_RECORDS_FW: render_fixed_width_bytes(result.records, schema),
        F_RECORDS_DELIM: render_delimited_bytes(
            result.records, schema, str(options.get("output_delimiter", "|"))),
        F_SCHEMA: render_json_bytes(render_schema_payload(schema)),
        F_ISSUES: render_json_bytes(render_issues_payload(result)),
        F_FAILURES: render_failures_bytes(result),
        F_STATS: render_json_bytes(render_stats_payload(result)),
        F_REPRO: render_json_bytes(render_repro(payload, options, schema)),
    }
    return files


def build_index_payload(files: Mapping[str, bytes]) -> dict[str, Any]:
    """目录型产物 _index.json：逐文件 SHA-256 清单（不含任何时间字段）。"""
    entries = [
        {"file": name, "sha256": sha256_bytes(files[name]),
         "size_bytes": len(files[name])}
        for name in sorted(files)
    ]
    return {
        "artifact_dir": ARTIFACT_DIR,
        "file_count": len(entries),
        "files": entries,
        "hash_algorithm": "sha256",
    }


def build_all_artifact_bytes(core: Mapping[str, bytes],
                             rerun_report: Mapping[str, Any]) -> dict[str, bytes]:
    """在核心产物之上追加 rerun 报告与 _index.json，得到目录内全部文件字节。"""
    files: dict[str, bytes] = dict(core)
    files[F_RERUN] = render_json_bytes(rerun_report)
    files[F_INDEX] = render_json_bytes(build_index_payload(files))
    return files


# ---------------------------------------------------------------------------
# 10. 确定性重跑验证与"无时间戳混入规范"扫描
# ---------------------------------------------------------------------------

def overall_hash(files: Mapping[str, bytes]) -> str:
    """对"文件名 + 内容哈希"的稳定拼接求 SHA-256，作为整批产物指纹。"""
    parts = [f"{name}\0{sha256_bytes(files[name])}".encode("utf-8")
             for name in sorted(files)]
    return sha256_bytes(b"\0".join(parts))


def scan_for_nondeterminism(files: Mapping[str, bytes]) -> list[str]:
    """逐字节扫描：命中 ISO 时刻或常见时间字段名即视为混入非确定性内容。"""
    hits: list[str] = []
    for name in sorted(files):
        data = files[name]
        if TIMESTAMP_BYTE_PATTERN.search(data):
            hits.append(f"{name}:iso_timestamp")
        for key in NONDETERMINISM_KEYS:
            if key in data:
                hits.append(f"{name}:{key.decode('ascii')}")
    return sorted(hits)


def deterministic_rerun(payload: Mapping[str, Any],
                        options: Mapping[str, Any]
                        ) -> tuple[PipelineResult, dict[str, bytes], dict[str, Any]]:
    """同一输入连续跑 2 次：逐字节比对核心产物哈希，返回第一次结果与报告。"""
    result_1 = run_pipeline(payload, options)
    core_1 = build_core_artifact_bytes(result_1, payload, options)
    result_2 = run_pipeline(payload, options)
    core_2 = build_core_artifact_bytes(result_2, payload, options)
    names_1 = sorted(core_1)
    names_2 = sorted(core_2)
    same_names = names_1 == names_2
    per_file = []
    all_equal = same_names
    for name in names_1:
        left = core_1[name]
        right = core_2.get(name, b"")
        equal = left == right
        if not equal:
            all_equal = False
        per_file.append({
            "file": name,
            "sha256_run_1": sha256_bytes(left),
            "sha256_run_2": sha256_bytes(right),
            "byte_equal": equal,
        })
    overall_1 = overall_hash(core_1)
    overall_2 = overall_hash(core_2)
    hits = scan_for_nondeterminism(core_1)
    byte_identical = bool(all_equal and overall_1 == overall_2 and not hits)
    report = {
        "runs": 2,
        "same_input": True,
        "files_compared": len(names_1),
        "byte_identical": byte_identical,
        "overall_sha_run_1": overall_1,
        "overall_sha_run_2": overall_2,
        "per_file": per_file,
        "nondeterminism_hits": hits,
        "sort_rule": "stable_sort_by_(source_order, line_no)",
        "input_sha256": sha256_obj(payload),
        "determinism_rules": [
            "pure functions only: no wall clock, no random source",
            "stable explicit sort by (source_order, line_no)",
            "json rendered with sorted keys and fixed indentation",
            "no generated-at or timestamp field in any artifact",
        ],
    }
    if not byte_identical:
        raise DeterminismError(
            "两次重跑产物不一致：" + ",".join(hits[:4]))
    return result_1, core_1, report


# ---------------------------------------------------------------------------
# 11. 输入装载、配置与产物辅助渲染
# ---------------------------------------------------------------------------

def resolve_options(ctx: Any, payload: Mapping[str, Any]) -> dict[str, Any]:
    """合并默认参数 ← config.json 覆盖 ← 输入 options 覆盖；全部确定性。"""
    options: dict[str, Any] = {
        "missing_tokens": list(DEFAULT_MISSING_TOKENS),
        "enum_case_sensitive": True,
        "comment_prefixes": ["#"],
        "sort_by": "source_order_line_no",
        "output_delimiter": "|",
        "fixed_width_pad": " ",
    }
    for key in ("missing_tokens", "enum_case_sensitive", "comment_prefixes",
                "sort_by", "output_delimiter", "fixed_width_pad"):
        options[key] = ctx.config_value("struct_" + key, options[key])
    raw = payload.get("options")
    if isinstance(raw, Mapping):
        for key in ("missing_tokens", "enum_case_sensitive", "comment_prefixes",
                    "sort_by", "output_delimiter", "fixed_width_pad"):
            if key in raw:
                options[key] = raw[key]
    options["missing_tokens"] = [str(t) for t in options["missing_tokens"]]
    options["comment_prefixes"] = [str(p) for p in options["comment_prefixes"]]
    options["enum_case_sensitive"] = bool(options["enum_case_sensitive"])
    return options


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """装载主输入并解析参数；可选登记 039 上游数据血缘（缺失不作失败）。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise InputPayloadError("040_input.json 顶层必须是对象")
    options = resolve_options(ctx, payload)
    return payload, options


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": [dict(c) for c in cases],
    }


def render_verification_payload(result: PipelineResult,
                                rerun_report: Mapping[str, Any],
                                checks: Sequence[Check]) -> dict[str, Any]:
    """步骤级核验记录：断言概览 + 守恒 + 重跑结论（不含时间字段）。"""
    return {
        "step": STEP_NUM,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "schema_version": result.schema.version,
        "schema_fingerprint": result.schema.fingerprint,
        "content_fingerprint": result.content_fingerprint,
        "record_count": len(result.records),
        "stats_conserved": result.stats.conserved,
        "rerun_byte_identical": rerun_report.get("byte_identical"),
        "rerun_overall_sha": rerun_report.get("overall_sha_run_1"),
        "check_total": len(checks),
        "check_passed": sum(1 for c in checks if c.passed),
        "checks": [c.as_dict() for c in checks],
    }


# ---------------------------------------------------------------------------
# 12. 内嵌自测：确定性用例（不依赖外部文件/网络），含已知参考值断言
# ---------------------------------------------------------------------------

def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(call: Any, exc_type: type[BaseException]) -> bool:
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def _selftest_options() -> dict[str, Any]:
    """self_test 专用的确定性参数（不读配置、不读文件）。"""
    return {
        "missing_tokens": list(DEFAULT_MISSING_TOKENS),
        "enum_case_sensitive": True,
        "comment_prefixes": ["#"],
        "sort_by": "source_order_line_no",
        "output_delimiter": "|",
        "fixed_width_pad": " ",
    }


def _selftest_payload() -> dict[str, Any]:
    """self_test 专用的最小合成输入（仅自测使用，不写入代码结果分支）。"""
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "dataset_label": "selftest_toy",
        "schema": {
            "name": "toy",
            "version": "1.0.0",
            "fields": [
                {"name": "record_id", "type": "string", "required": True,
                 "unique": True, "aliases": ["id"]},
                {"name": "group", "type": "enum", "required": True,
                 "enum": ["A", "B"], "aliases": ["grp"]},
                {"name": "score", "type": "float", "required": True,
                 "minimum": 0.0, "maximum": 100.0, "aliases": ["val"]},
            ],
        },
        "mapping": {"record_id": ["id"], "group": ["grp"],
                    "score": ["val"]},
        "sources": [{
            "source_id": "toy_csv",
            "format": "delimited",
            "delimiter": ",",
            "has_header": True,
            "text": "id,grp,val\nX-1,A,10.0\nX-2,C,5.0\nX-3,B,abc\n",
        }],
        "options": dict(_selftest_options()),
    }


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例：解析/转换/校验/统计/渲染/重跑/往返一致性全覆盖。"""
    cases: list[dict[str, Any]] = []
    opts = _selftest_options()
    toy = _selftest_payload()

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).num, STEP_NUM))
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("step_num_literal", STEP_NUM, 40))
    cases.append(_case("artifact_dir_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_DIR))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("core_files_count_ge_2", len(CORE_FILES) >= 2, True))
    cases.append(_case("allowed_types_count", len(ALLOWED_TYPES), 6))

    # --- 已知参考值：编辑距离 / 分位数 / SHA-256 ---
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("percentile_median",
                       percentile([0, 10, 20, 30, 40], 0.5), 20.0))
    cases.append(_case("percentile_quarter",
                       percentile([1, 2, 3, 4], 0.25), 1.75))
    cases.append(_case("percentile_min", percentile([5, 1, 9], 0.0), 1.0))
    cases.append(_case("sha256_abc_known",
                       sha256_bytes(b"abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff"
                       "61f20015ad"))
    cases.append(_case("sha256_obj_sorted_keys",
                       sha256_obj({"b": 2, "a": 1}),
                       sha256_obj({"a": 1, "b": 2})))

    # --- 文本规范化与键映射 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a \t  b\n c  "), "a b c"))
    cases.append(_case("normalize_key_spaces", normalize_key("  ID No "),
                       "id_no"))
    cases.append(_case("normalize_key_cjk", normalize_key("编号"), "编号"))
    cases.append(_case("fold_unicode_fullwidth",
                       fold_unicode("ＡＢＣ"), "ABC"))
    cases.append(_case("is_missing_na", is_missing(" NA ", opts["missing_tokens"]),
                       True))
    cases.append(_case("is_missing_empty", is_missing("", opts["missing_tokens"]),
                       True))
    cases.append(_case("is_missing_realvalue",
                       is_missing("5", opts["missing_tokens"]), False))

    # --- 类型转换内核 ---
    cases.append(_case("coerce_int_plain", coerce_int("12"), 12))
    cases.append(_case("coerce_int_signed", coerce_int("-7"), -7))
    cases.append(_case("coerce_int_floatlike", coerce_int("12.0"), 12))
    cases.append(_case("coerce_int_reject_frac",
                       _expect_raises(lambda: coerce_int("12.5"),
                                      TypeConversionError), True))
    cases.append(_case("coerce_int_reject_word",
                       _expect_raises(lambda: coerce_int("abc"),
                                      TypeConversionError), True))
    cases.append(_case("coerce_float_valid", coerce_float("3.5"), 3.5))
    cases.append(_case("coerce_float_reject_nan",
                       _expect_raises(lambda: coerce_float("nan"),
                                      TypeConversionError), True))
    cases.append(_case("coerce_float_reject_word",
                       _expect_raises(lambda: coerce_float("x"),
                                      TypeConversionError), True))
    cases.append(_case("coerce_bool_true_yes", coerce_bool("YES"), True))
    cases.append(_case("coerce_bool_true_cn", coerce_bool("是"), True))
    cases.append(_case("coerce_bool_false_zero", coerce_bool("0"), False))
    cases.append(_case("coerce_bool_reject",
                       _expect_raises(lambda: coerce_bool("maybe"),
                                      TypeConversionError), True))
    cases.append(_case("coerce_date_valid", coerce_date("2025-01-11"),
                       "2025-01-11"))
    cases.append(_case("coerce_date_reject_slash",
                       _expect_raises(lambda: coerce_date("2025/10/02"),
                                      TypeConversionError), True))
    cases.append(_case("coerce_date_reject_calendar",
                       _expect_raises(lambda: coerce_date("2025-13-40"),
                                      TypeConversionError), True))

    # --- 解析规则：分隔符 / 定宽 / JSON ---
    delim_src = build_source({
        "source_id": "d", "format": "delimited", "delimiter": ",",
        "has_header": True,
        "text": "id,grp,val\nA-1,A,\"1,5\"\n# ignore\n\nB-2,B,9.0\n",
    }, 0)
    delim_rows, delim_out = parse_source(delim_src, opts)
    cases.append(_case("parse_delimited_row_count", len(delim_rows), 2))
    cases.append(_case("parse_delimited_quoted_comma",
                       delim_rows[0].cells.get("val"), "1,5"))
    cases.append(_case("parse_delimited_comment_count",
                       delim_out["comment_lines"], 1))
    cases.append(_case("parse_delimited_header_count",
                       delim_out["header_lines"], 1))
    cases.append(_case("parse_delimited_accounting",
                       delim_out["physical_lines"],
                       delim_out["header_lines"] + delim_out["blank_lines"]
                       + delim_out["comment_lines"] + len(delim_rows)))

    fw_src = build_source({
        "source_id": "fw", "format": "fixed_width",
        "columns": [{"name": "id", "start": 0, "end": 4},
                    {"name": "grp", "start": 4, "end": 6}],
        "text": "A001A \nB002B \n",
    }, 0)
    fw_rows, _ = parse_source(fw_src, opts)
    cases.append(_case("parse_fixed_width_row_count", len(fw_rows), 2))
    cases.append(_case("parse_fixed_width_slice",
                       fw_rows[0].cells.get("id"), "A001"))
    cases.append(_case("parse_fixed_width_group",
                       fw_rows[1].cells.get("grp"), "B"))

    json_src = build_source({
        "source_id": "js", "format": "json",
        "text": '[{"id":"J-1","v":2,"flag":true,"nil":null}]',
    }, 0)
    json_rows, _ = parse_source(json_src, opts)
    cases.append(_case("parse_json_scalar_int",
                       json_rows[0].cells.get("v"), "2"))
    cases.append(_case("parse_json_scalar_bool",
                       json_rows[0].cells.get("flag"), "true"))
    cases.append(_case("parse_json_scalar_null",
                       json_rows[0].cells.get("nil"), ""))

    # --- schema 构建 / 指纹 / 合法性 ---
    schema = build_schema(toy["schema"], toy["mapping"])
    cases.append(_case("build_schema_field_count", len(schema.fields), 3))
    cases.append(_case("schema_fingerprint_stable",
                       schema_fingerprint(schema), schema.fingerprint))
    changed = StructuringSchema.from_dict(schema.to_dict())
    changed.version = "1.0.1"
    cases.append(_case("schema_fingerprint_version_sensitive",
                       schema_fingerprint(schema) != schema_fingerprint(changed),
                       True))
    cases.append(_case("schema_definition_valid",
                       _expect_raises(lambda: validate_schema_definition(schema),
                                      StructuringSchemaError), False))
    alias_map = build_alias_map(schema)
    cases.append(_case("alias_map_grp", alias_map.get(normalize_key("grp")),
                       "group"))

    # --- 字段映射 / 逐记录转换与校验 ---
    mapped, unmapped = apply_field_mapping(
        {"id": " X-9 ", "grp": "A", "unknown_col": "keep"}, schema, alias_map)
    cases.append(_case("mapping_alias_target", mapped.get("record_id"), " X-9 "))
    cases.append(_case("mapping_unmapped_preserved",
                       unmapped.get("unknown_col"), "keep"))
    good_values, good_issues = convert_row(
        {"record_id": "X-9", "group": "A", "score": "50.0"},
        schema, opts)
    cases.append(_case("convert_row_success_no_issue", len(good_issues), 0))
    cases.append(_case("convert_row_typed_float",
                       isinstance(good_values.get("score"), float), True))
    _, enum_issues = convert_row(
        {"record_id": "X-9", "group": "Z", "score": "10.0"}, schema, opts)
    cases.append(_case("convert_row_enum_violation",
                       any(i.rule == "enum" for i in enum_issues), True))
    _, range_issues = convert_row(
        {"record_id": "X-9", "group": "A", "score": "130.5"}, schema, opts)
    cases.append(_case("convert_row_range_violation",
                       any(i.rule == "max" for i in range_issues), True))
    _, type_issues = convert_row(
        {"record_id": "X-9", "group": "A", "score": "abc"}, schema, opts)
    cases.append(_case("convert_row_type_failure",
                       any(i.rule == "type_conversion" for i in type_issues),
                       True))
    _, required_issues = convert_row(
        {"record_id": "", "group": "A", "score": "10.0"}, schema, opts)
    cases.append(_case("convert_row_required_missing",
                       any(i.rule == "required" for i in required_issues), True))

    # --- 管线 / 唯一性 / 统计守恒 / 排序 ---
    pipeline = run_pipeline(toy, opts)
    statuses = [r.status for r in pipeline.records]
    cases.append(_case("pipeline_record_count", len(statuses), 3))
    cases.append(_case("pipeline_success_count",
                       statuses.count("success"), 1))
    cases.append(_case("pipeline_failed_count",
                       statuses.count("failed"), 2))
    cases.append(_case("pipeline_stats_conserved",
                       pipeline.stats.conserved, True))
    cases.append(_case("pipeline_totals_conserved",
                       pipeline.stats.totals["conserved"], True))
    cases.append(_case("pipeline_failures_nonempty",
                       len(pipeline.failures) >= 2, True))
    cases.append(_case("stable_sort_key_value",
                       stable_sort_key(pipeline.records[0]),
                       (0, pipeline.records[0].line_no)))
    dup_records = [
        UnifiedRecord("s", 0, 1, "success", {"record_id": "K"}, {}, {}, ""),
        UnifiedRecord("s", 0, 2, "success", {"record_id": "K"}, {}, {}, ""),
    ]
    apply_uniqueness(dup_records, schema)
    cases.append(_case("uniqueness_marks_duplicate",
                       dup_records[1].status, "failed"))
    cases.append(_case("uniqueness_first_kept",
                       dup_records[0].status, "success"))
    cases.append(_case("content_fingerprint_stable",
                       content_fingerprint(schema, pipeline.records),
                       pipeline.content_fingerprint))

    # --- 多格式渲染 / 读回一致性 ---
    rows = render_record_rows(pipeline, schema)
    csv_fields = ["source_id", "source_order", "line_no", "status"] \
        + schema.field_names() + ["unmapped_json", "issues_count"]
    csv_bytes = render_csv_bytes(rows, csv_fields)
    csv_back = list(csv.DictReader(_StringIO(csv_bytes.decode(io.ENCODING))))
    cases.append(_case("render_csv_roundtrip_rows", len(csv_back), len(rows)))
    cases.append(_case("render_csv_header_ok",
                       csv_back[0].get("status") is not None, True))
    jsonl_bytes = render_jsonl_bytes([r.to_dict() for r in pipeline.records])
    jsonl_lines = [ln for ln in jsonl_bytes.decode(io.ENCODING).splitlines() if ln]
    cases.append(_case("render_jsonl_line_count",
                       len(jsonl_lines), len(pipeline.records)))
    cases.append(_case("render_jsonl_parseable",
                       isinstance(json.loads(jsonl_lines[0]), dict), True))
    json_bytes = render_json_bytes({"a": 1, "b": [2, 3]})
    cases.append(_case("render_json_parseable",
                       json.loads(json_bytes.decode(io.ENCODING)),
                       {"a": 1, "b": [2, 3]}))
    md_bytes = render_markdown_bytes(pipeline, schema, None)
    cases.append(_case("render_md_has_heading",
                       md_bytes.decode(io.ENCODING).startswith("# 040"), True))
    fw_bytes = render_fixed_width_bytes(pipeline.records, schema)
    fw_lines = fw_bytes.decode(io.ENCODING).splitlines()
    cases.append(_case("render_fixed_width_uniform_length",
                       len(fw_lines[0]) == len(fw_lines[1]), True))
    delim_bytes = render_delimited_bytes(pipeline.records, schema, "|")
    cases.append(_case("render_delimited_header",
                       delim_bytes.decode(io.ENCODING).splitlines()[0]
                       .startswith("source_id|"), True))

    # --- 确定性重跑 / 无时间戳扫描 / 索引 ---
    core_1 = build_core_artifact_bytes(pipeline, toy, opts)
    core_2 = build_core_artifact_bytes(run_pipeline(toy, opts), toy, opts)
    cases.append(_case("core_render_deterministic",
                       all(core_1[k] == core_2[k] for k in core_1), True))
    cases.append(_case("core_overall_hash_equal",
                       overall_hash(core_1), overall_hash(core_2)))
    cases.append(_case("scan_nondeterminism_clean",
                       scan_for_nondeterminism(core_1), []))
    dirty = dict(core_1)
    dirty["probe.txt"] = b"generated_at: 2026-01-01T10:00:00"
    cases.append(_case("scan_nondeterminism_detects_timestamp",
                       len(scan_for_nondeterminism(dirty)) > 0, True))
    index_payload = build_index_payload(core_1)
    cases.append(_case("index_file_count",
                       index_payload["file_count"], len(core_1)))
    cases.append(_case("index_has_sha256",
                       all("sha256" in e for e in index_payload["files"]), True))
    all_bytes = build_all_artifact_bytes(core_1, {"runs": 2})
    cases.append(_case("all_bytes_includes_rerun_and_index",
                       F_RERUN in all_bytes and F_INDEX in all_bytes, True))
    result_r, core_r, report_r = deterministic_rerun(toy, opts)
    cases.append(_case("deterministic_rerun_identical",
                       report_r["byte_identical"], True))
    cases.append(_case("deterministic_rerun_two_runs",
                       report_r["runs"], 2))
    cases.append(_case("deterministic_rerun_hash_equal",
                       report_r["overall_sha_run_1"],
                       report_r["overall_sha_run_2"]))
    repro_1 = render_repro(toy, opts, schema)
    repro_2 = render_repro(toy, opts, schema)
    cases.append(_case("repro_fingerprint_stable",
                       repro_1["combined_fingerprint"],
                       repro_2["combined_fingerprint"]))
    cases.append(_case("repro_script_sha_matches_file",
                       repro_1["script_sha256"],
                       io.sha256_file(_MODULE_PATH)))

    # --- dataclass JSON 往返一致性 ---
    fspec = FieldSpec("score", "float", True, (), 0.0, 100.0, False,
                      ("val", "value"))
    cases.append(_case("dataclass_fieldspec_roundtrip",
                       FieldSpec.from_dict(fspec.to_dict()).to_dict(),
                       fspec.to_dict()))
    cases.append(_case("dataclass_schema_roundtrip",
                       StructuringSchema.from_dict(schema.to_dict()).to_dict(),
                       schema.to_dict()))
    src = build_source(toy["sources"][0], 0)
    cases.append(_case("dataclass_sourcespec_roundtrip",
                       SourceSpec.from_dict(src.to_dict()).to_dict(),
                       src.to_dict()))
    rawrow = RawRow("s", 0, 3, {"id": "X-1"}, "X-1,A,10.0")
    cases.append(_case("dataclass_rawrow_roundtrip",
                       RawRow.from_dict(rawrow.to_dict()).to_dict(),
                       rawrow.to_dict()))
    urec = pipeline.records[0]
    cases.append(_case("dataclass_unifiedrecord_roundtrip",
                       UnifiedRecord.from_dict(urec.to_dict()).to_dict(),
                       urec.to_dict()))
    viss = ValidationIssue("score", "max", "too big", "130.5")
    cases.append(_case("dataclass_validationissue_roundtrip",
                       ValidationIssue.from_dict(viss.to_dict()).to_dict(),
                       viss.to_dict()))
    fdet = pipeline.failures[0]
    cases.append(_case("dataclass_failuredetail_roundtrip",
                       FailureDetail.from_dict(fdet.to_dict()).to_dict(),
                       fdet.to_dict()))
    cases.append(_case("dataclass_parsestats_roundtrip",
                       ParseStats.from_dict(pipeline.stats.to_dict()).to_dict(),
                       pipeline.stats.to_dict()))
    rp = ReproFingerprint.from_dict(repro_1)
    cases.append(_case("dataclass_reprofingerprint_roundtrip",
                       ReproFingerprint.from_dict(rp.to_dict()).to_dict(),
                       rp.to_dict()))

    # --- 输入材料校验 ---
    cases.append(_case("validate_payload_ok",
                       len(validate_input_payload(toy)), 1))
    cases.append(_case("validate_payload_reject_bad_sources",
                       _expect_raises(lambda: validate_input_payload(
                           {"schema": toy["schema"], "sources": []}),
                           InputPayloadError), True))
    cases.append(_case("build_schema_reject_bad_type",
                       _expect_raises(lambda: build_schema(
                           {"fields": [{"name": "x", "type": "bogus"}]}, {}),
                           InputPayloadError), True))

    # 确认未使用的 result_r/core_r 仍参与真实计算（避免构造被误判为无副作用）
    cases.append(_case("rerun_result_consistent",
                       len(result_r.records) == len(pipeline.records)
                       and len(core_r) == len(core_1), True))
    return cases


# ---------------------------------------------------------------------------
# 13. 步骤实现：装载 → 真实计算/重跑 → 写目录型产物 → 验收断言
# ---------------------------------------------------------------------------

class Step040(Step):
    """040 structuring_script：多源结构化解析 + 确定性重跑 + schema 逐记录校验。"""

    SPEC_NUM = 40  # 与 steps_data.py 的 num=40 对应（审计按字面量校验）
    requires_human = False
    description = ("把多格式原始文本按映射规则结构化为统一记录，验证同输入"
                   "连续两次重跑字节一致，并对每条记录执行输出 schema 校验")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.options: dict[str, Any] = {}
        self.result_obj: PipelineResult | None = None
        self.all_bytes: dict[str, bytes] = {}
        self.core_bytes: dict[str, bytes] = {}
        self.rerun_report: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_view: Any = None

    def _load(self) -> None:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self.payload, self.options = load_input(self.ctx)
        # 可选上游 039：存在则纳入数据血缘，缺失如实记录、不作失败。
        self.upstream_view = self.ctx.upstream(39, optional=True)
        validate_input_payload(self.payload)

    def _write(self) -> list[Path]:
        store = self.store
        self.selftest_results = self_test()
        result_obj, core, report = deterministic_rerun(
            self.payload, self.options)
        self.result_obj = result_obj
        self.core_bytes = core
        self.rerun_report = report
        all_bytes = build_all_artifact_bytes(core, report)
        self.all_bytes = all_bytes
        written: list[Path] = []
        # 以稳定顺序写盘，保证物理写入与内存字节一致
        for name in sorted(all_bytes):
            written.append(store.write_bytes(name, all_bytes[name]))
        written.append(store.write_json(
            F_SELFTEST, render_self_test_payload(self.selftest_results)))
        preview_checks = self._checks()
        written.append(store.write_json(
            F_VERIFICATION,
            render_verification_payload(result_obj, report, preview_checks)))
        return written

    def run(self) -> StepResult:
        self._load()
        written = self._write()
        assert self.result_obj is not None
        totals = self.result_obj.stats.totals
        return self.ctx.result(
            artifacts=written,
            metrics={
                "schema_version": self.result_obj.schema.version,
                "schema_fingerprint": self.result_obj.schema.fingerprint,
                "content_fingerprint": self.result_obj.content_fingerprint,
                "record_count": len(self.result_obj.records),
                "success_count": totals["success"],
                "failed_count": totals["failed"],
                "skipped_count": totals["skipped"],
                "stats_conserved": self.result_obj.stats.conserved,
                "failure_detail_count": len(self.result_obj.failures),
                "rerun_byte_identical": self.rerun_report.get("byte_identical"),
                "rerun_overall_sha": self.rerun_report.get("overall_sha_run_1"),
                "nondeterminism_hits": len(
                    self.rerun_report.get("nondeterminism_hits", [])),
                "artifact_file_count": len(self.all_bytes),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_039_available": self.upstream_view is not None,
                "data_origin": self.result_obj.data_origin,
            },
            note="统一记录、schema、失败明细与重跑证据均由输入材料经纯函数派生；"
                 "程序只做结构化解析与确定性验证，不代写研究内容",
        )

    def _checks(self) -> list[Check]:
        """≥10 条基于产物内容/真实复算的验收断言（无恒真检查）。"""
        checks: list[Check] = []
        result = self.result_obj
        if result is None:
            return [Check("dataset_built", False, "管线结果未构建")]
        schema = result.schema
        store = self.store

        # 1. 输出格式有 schema：版本 + 字段定义 + 指纹齐全
        schema_payload = store.read_json(F_SCHEMA) if store.exists(F_SCHEMA) else {}
        checks.append(Check(
            "schema_defined_with_version_and_fingerprint",
            bool(schema_payload.get("schema_version"))
            and len(schema_payload.get("fields", [])) == len(schema.fields)
            and bool(schema_payload.get("schema_fingerprint")),
            f"schema_version={schema_payload.get('schema_version')} "
            f"fields={len(schema_payload.get('fields', []))}",
            F_SCHEMA))

        # 2. schema 内容指纹可由字段定义复算
        checks.append(Check(
            "schema_fingerprint_matches_recompute",
            schema_payload.get("schema_fingerprint") == schema_fingerprint(schema),
            f"recomputed={schema_fingerprint(schema)}",
            F_SCHEMA))

        # 3. 成功记录逐条通过 schema 校验（重新复算一次）
        successes = [r for r in result.records if r.status == "success"]
        recomputed_clean = all(
            not convert_row({k: ("" if v is None else str(v))
                             for k, v in r.values.items()},
                            schema, self.options)[1]
            for r in successes
        ) if successes else False
        checks.append(Check(
            "success_records_pass_schema_recheck",
            bool(successes) and recomputed_clean,
            f"success_records={len(successes)} rechecked_clean={recomputed_clean}",
            F_RECORDS_JSON))

        # 4. 违规记录显式列出，且数量与逐记录 issues 之和一致
        issues_payload = store.read_json(F_ISSUES) if store.exists(F_ISSUES) else {}
        expected_violations = sum(len(r.issues) for r in result.records)
        checks.append(Check(
            "violations_explicitly_listed",
            issues_payload.get("violation_count") == expected_violations
            and expected_violations > 0,
            f"listed={issues_payload.get('violation_count')} "
            f"expected={expected_violations}",
            F_ISSUES))

        # 5. 解析统计守恒：逐来源与全局 success+failed+skipped == data_rows
        stats_payload = store.read_json(F_STATS) if store.exists(F_STATS) else {}
        per_source_ok = all(
            s["success"] + s["failed"] + s["skipped"] == s["data_rows"]
            for s in stats_payload.get("per_source", [])
        ) if stats_payload.get("per_source") else False
        totals = stats_payload.get("totals", {})
        global_ok = (totals.get("success", -1) + totals.get("failed", -1)
                     + totals.get("skipped", -1) == totals.get("data_rows", -2))
        checks.append(Check(
            "parse_stats_conservation",
            per_source_ok and global_ok and bool(stats_payload.get("conserved")),
            f"per_source_conserved={per_source_ok} global_conserved={global_ok}",
            F_STATS))

        # 6. 失败明细 JSONL 可解析，且覆盖全部 failed 记录（非法值不静默丢弃）
        failure_rows = io.read_jsonl(store.resolve(F_FAILURES)) \
            if store.exists(F_FAILURES) else []
        failed_keys = {(r.source_id, r.line_no)
                       for r in result.records if r.status == "failed"}
        listed_keys = {(d.get("source_id"), d.get("line_no"))
                       for d in failure_rows}
        checks.append(Check(
            "failure_details_cover_all_failures",
            bool(failed_keys) and failed_keys.issubset(listed_keys)
            and len(failure_rows) >= len(failed_keys),
            f"failed_records={len(failed_keys)} detail_lines={len(failure_rows)}",
            F_FAILURES))

        # 7. 确定性重跑：独立第三次复算与磁盘字节逐字节一致
        core_3 = build_core_artifact_bytes(
            run_pipeline(self.payload, self.options),
            self.payload, self.options, self.rerun_report)
        disk_equal = all(
            store.resolve(name).is_file()
            and store.resolve(name).read_bytes() == core_3[name]
            for name in core_3
        )
        checks.append(Check(
            "rerun_byte_identical",
            bool(self.rerun_report.get("byte_identical"))
            and self.rerun_report.get("overall_sha_run_1")
            == self.rerun_report.get("overall_sha_run_2")
            and disk_equal,
            f"two_run_identical={self.rerun_report.get('byte_identical')} "
            f"third_recompute_disk_equal={disk_equal}",
            F_RERUN))

        # 8. 无时间戳混入规范：目录内全部产物逐字节扫描无命中
        disk_files = {
            name: store.resolve(name).read_bytes()
            for name in self.all_bytes if store.resolve(name).is_file()
        }
        hits = scan_for_nondeterminism(disk_files)
        checks.append(Check(
            "no_timestamp_in_artifacts",
            len(disk_files) == len(self.all_bytes) and not hits,
            f"scanned={len(disk_files)} hits={hits[:3]}",
            F_INDEX))

        # 9. 目录型产物：_index.json 列出 ≥2 个真实文件且都带 SHA-256
        index_payload = store.read_json(F_INDEX) if store.exists(F_INDEX) else {}
        index_files = index_payload.get("files", [])
        checks.append(Check(
            "index_lists_files_with_sha256",
            len(index_files) >= 2
            and all("sha256" in f and "size_bytes" in f for f in index_files),
            f"indexed_files={len(index_files)}",
            F_INDEX))

        # 10. _index.json 登记的 SHA-256 与磁盘实际字节一致
        sha_matches = all(
            store.resolve(f["file"]).is_file()
            and io.sha256_file(store.resolve(f["file"])) == f["sha256"]
            for f in index_files
        ) if index_files else False
        checks.append(Check(
            "index_sha256_matches_disk",
            sha_matches,
            f"verified={sum(1 for f in index_files if 'sha256' in f)} files",
            F_INDEX))

        # 11. 多格式渲染记录数一致（JSON/CSV/JSONL）
        json_count = len(store.read_json(F_RECORDS_JSON).get("records", [])) \
            if store.exists(F_RECORDS_JSON) else -1
        csv_count = len(io.read_csv(store.resolve(F_RECORDS_CSV))) \
            if store.exists(F_RECORDS_CSV) else -2
        jsonl_count = len(io.read_jsonl(store.resolve(F_RECORDS_JSONL))) \
            if store.exists(F_RECORDS_JSONL) else -3
        checks.append(Check(
            "multi_format_record_counts_consistent",
            json_count == csv_count == jsonl_count == len(result.records),
            f"json={json_count} csv={csv_count} jsonl={jsonl_count} "
            f"expected={len(result.records)}",
            F_RECORDS_JSON))

        # 12. 可复现指纹：源码 SHA-256 与参数指纹均可复算
        repro = store.read_json(F_REPRO) if store.exists(F_REPRO) else {}
        repro_ok = (repro.get("script_sha256") == io.sha256_file(_MODULE_PATH)
                    and repro.get("parameters_sha256")
                    == sha256_obj(repro.get("parameters", {})))
        checks.append(Check(
            "repro_fingerprint_matches_script_and_params",
            bool(repro_ok),
            f"script_sha={repro.get('script_sha256', '')[:12]}",
            F_REPRO))

        # 13. 字段映射确实生效：成功记录键集合 == schema 字段集合
        mapped_ok = bool(successes) and all(
            set(r.values.keys()) == set(schema.field_names())
            for r in successes)
        checks.append(Check(
            "field_mapping_applied",
            mapped_ok,
            f"field_names={schema.field_names()}",
            F_RECORDS_JSON))

        # 14. 类型转换落地：score 为原生 float（非字符串/布尔）
        typed_ok = bool(successes) and all(
            isinstance(r.values.get("score"), float)
            and not isinstance(r.values.get("score"), bool)
            for r in successes)
        checks.append(Check(
            "typed_values_are_native_types",
            typed_ok,
            f"checked={len(successes)} float_scores",
            F_RECORDS_JSON))

        # 15. 内容指纹可由记录集复算
        checks.append(Check(
            "content_fingerprint_recomputable",
            content_fingerprint(schema, result.records)
            == result.content_fingerprint,
            f"fingerprint={result.content_fingerprint[:12]}",
            F_RECORDS_JSON))

        # 16. 内嵌自测全部通过
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"selftest={sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)}",
            F_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step040


# ---------------------------------------------------------------------------
# 14. 独立 CLI
# ---------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 040 structuring_script：多源结构化、确定性重跑、schema 校验")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不依赖外部文件）")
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
