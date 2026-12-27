# -*- coding: utf-8 -*-
"""步骤 039/100 · raw_data_collection（原始数据采集与只读留存）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 收集原始数据/材料，清洗格式
    输入  : 029 数据计划
    输出  : 原始数据集（未修改保留）
    产物  : outputs/039_raw_data/            （目录型主产物）
    验收  : 原始文件只读留存；清洗脚本与原始数据分离；记录数据字典

本模块做的是一件真实、有限、可验证的软件工作：**把"一批待留存的原始文件"
变成带来源标识、采集时间、字节数、SHA-256、只读标记、许可信息的登记清单，
把文件字节原样落盘并封存为只读，随后写盘重算哈希与大小确认留存无损，
把清洗脚本写到与原始数据物理隔离的另一目录并程序化判违规，最后记录逐字段
数据字典并与原始表头做双向一致性核对**。

它明确不做、也绝不伪装做的事：
    * 不修改、不清洗、不重编码任何原始文件字节。原始内容来自
      ``inputs/039_input.json``（真实模式）或 ``selftest_inputs/039_input.json``
      （自检模式），程序按 UTF-8 原样写盘，缺输入即由框架抛 EvidenceError 阻塞。
    * 不把"文件已封只读"等同于"内容永远不变"；只读标记依据文件权限位与
      登记标记两者共同表达，报告写明这是本地文件系统的留存约束。
    * 不代替研究者判定许可或伦理合规；许可信息只做登记与引用完整性校验，
      不声称已获授权、不声称通过伦理审查。
    * 不把合成自检材料冒充真实科研数据：selftest 模式产出的登记清单与索引
      都携带 SYNTHETIC_SELFTEST 来源标记与约定 notice。
    * 不在原始数据目录内生成任何脚本；清洗脚本单独落盘并由程序化扫描复核。

模块自包含：除执行框架 research_agent.core / io / spec 外只依赖标准库；
文本规范化、编辑距离、SHA-256 封装、CSV 表头解析、权限位判断、分位数与
正态/卡方尾概率、取值范围解析、重复来源分组、批次指纹、清单守恒、
数据字典双向核对、只读留存复算、多格式渲染与全部自测均在本文件内联实现，
可直接单跑：

    python 039_raw_data_collection/s039_raw_data_collection.py --self-test
    python 039_raw_data_collection/s039_raw_data_collection.py --selftest
    python -m research_agent run 039 --selftest
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import stat
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence
import io as _io

# 本实现文件位于步骤自己的文件夹内（039_raw_data_collection/），不是 Python 包。
# 加入项目根，使 ``python 039_raw_data_collection/s039_*.py --self-test``
# 独立运行时仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、配置默认值与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 39
SLUG = "raw_data_collection"

# 主产物为目录型：spec_of(39).artifact_rel == "039_raw_data"。
RAW_DIR = "039_raw_data"
CLEAN_DIR = "039_cleaning_scripts"
INDEX_NAME = "_index.json"
CLEAN_SCRIPT_NAME = "clean_and_summarize.py"
CLEAN_README_NAME = "README.md"

ART_REGISTER = "039_collection_register.json"
ART_DICT_CSV = "039_data_dictionary.csv"
ART_INTEGRITY_JSONL = "039_integrity.jsonl"
ART_DUP_JSON = "039_duplicate_report.json"
ART_VERIFICATION = "039_verification.json"
ART_SELFTEST = "039_self_test.json"
ART_REPORT_MD = "039_collection_report.md"
ART_FINGERPRINT_TXT = "039_batch_fingerprint.txt"

INPUT_NAME = "039_input"
NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 只读封存使用的权限位。Windows 上 chmod(0o444) 会清除所有者的写位，
# stat.S_IMODE 观测到写位为 0；覆盖旧文件前先恢复 0o666 以允许 os.replace。
READ_ONLY_MODE = 0o444
WRITABLE_MODE = 0o666

# 数据字典允许的数据类型；缺失编码必须显式登记；文件格式枚举。
ALLOWED_DTYPES = frozenset({
    "string", "integer", "float", "boolean", "date", "text",
})
ALLOWED_FORMATS = frozenset({"csv", "tsv", "txt", "json", "md"})

# 取值范围前缀与其解析规则。
RANGE_NUMERIC_PREFIX = "numeric:"
RANGE_REGEX_PREFIX = "regex:"
RANGE_ENUM_PREFIX = "enum:"

# 判定"脚本混入原始数据目录"的后缀集合与命名特征。
SCRIPT_SUFFIXES = frozenset({
    ".py", ".pyc", ".pyw", ".ipynb", ".r", ".rmd", ".m",
    ".sh", ".bash", ".sql", ".js", ".bat", ".ps1",
})
SCRIPT_NAME_TOKENS = (
    "clean", "script", "清洗", "transform", "preprocess", "sanitize", "etl",
)

DICT_COLUMNS = (
    "field_name", "dtype", "unit", "value_range", "missing_code",
    "source_file", "description",
)
REGISTER_COLUMNS = (
    "source_id", "filename", "format", "byte_size", "sha256",
    "license_id", "collected_at", "source_uri", "read_only", "permission_mode",
)

# 方法学默认值：允许被 ctx.config_value() 覆盖；枚举集合在 effective_config 内收窄。
CONFIG_DEFAULTS: dict[str, Any] = {
    "raw_data_min_files": 2,
    "strict_license": True,
    "read_only_enabled": True,
    "duplicate_policy": "reject",
    "fingerprint_algorithm": "sha256",
}
DUPLICATE_POLICIES = frozenset({"reject", "report"})
FINGERPRINT_ALGORITHMS = frozenset({"sha256"})

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
FIELD_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
NON_FIELD_CHARS_RE = re.compile(r"[^a-z0-9]+")
UNSAFE_FILENAME_RE = re.compile(r"[/\\]|\.\.")
ISO_TIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\+00:00|Z)?$"
)
RANGE_SPLIT_RE = re.compile(r"^\s*|\s*$")


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class InputSchemaError(ValueError):
    """039_input 结构不满足原始文件登记 schema。"""


class UnsafeFilenameError(ValueError):
    """原始文件登记名含路径片段或非法字符，可能越出原始数据目录。"""


class DictionarySchemaError(ValueError):
    """数据字典字段定义不合规或来源文件无法对应。"""


class CollectionIntegrityError(ValueError):
    """采集清单 / 只读封存 / 物理分离约束未通过，停止产出。"""


class DuplicateSourceError(ValueError):
    """检测到重复来源且策略为拒绝。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class SourceFile:
    """一条原始文件登记。

    ``content`` 是来自输入材料的原始文本/CSV 内容；``expected_sha256`` 与
    ``expected_size`` 由内容编码后预先计算，落盘后用真实文件复算比对。
    ``read_only`` / ``permission_mode`` / ``sealed`` 在封存与核验后回填。
    """

    source_id: str = ""
    filename: str = ""
    fmt: str = "csv"
    source_uri: str = ""
    license_id: str = ""
    collected_at: str = ""
    content: str = ""
    expected_sha256: str = ""
    expected_size: int = 0
    read_only: bool = False
    permission_mode: str = ""
    sealed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "filename": self.filename,
            "fmt": self.fmt,
            "source_uri": self.source_uri,
            "license_id": self.license_id,
            "collected_at": self.collected_at,
            "content": self.content,
            "expected_sha256": self.expected_sha256,
            "expected_size": self.expected_size,
            "read_only": self.read_only,
            "permission_mode": self.permission_mode,
            "sealed": self.sealed,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SourceFile":
        return cls(
            source_id=str(payload.get("source_id", "")),
            filename=str(payload.get("filename", "")),
            fmt=str(payload.get("fmt", "csv")),
            source_uri=str(payload.get("source_uri", "")),
            license_id=str(payload.get("license_id", "")),
            collected_at=str(payload.get("collected_at", "")),
            content=str(payload.get("content", "")),
            expected_sha256=str(payload.get("expected_sha256", "")),
            expected_size=int(payload.get("expected_size", 0)),
            read_only=bool(payload.get("read_only", False)),
            permission_mode=str(payload.get("permission_mode", "")),
            sealed=bool(payload.get("sealed", False)),
        )

    def to_public_dict(self) -> dict[str, Any]:
        """登记清单对外投影：不复制原始文件正文，只保留溯源与校验元数据。"""
        record = self.to_dict()
        record.pop("content", None)
        return record

    def identity_label(self) -> str:
        """稳定的来源标签，用于报告展示，不参与任何哈希计算。"""
        return f"{self.source_id}::{self.filename}"


@dataclass
class License:
    """许可登记。只做引用完整性校验，不宣称已获得授权。"""

    license_id: str = ""
    name: str = ""
    requires_attribution: bool = False
    allows_redistribution: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "license_id": self.license_id,
            "name": self.name,
            "requires_attribution": self.requires_attribution,
            "allows_redistribution": self.allows_redistribution,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "License":
        return cls(
            license_id=str(payload.get("license_id", "")),
            name=str(payload.get("name", "")),
            requires_attribution=bool(payload.get("requires_attribution", False)),
            allows_redistribution=bool(payload.get("allows_redistribution", False)),
        )


@dataclass
class DictionaryField:
    """数据字典的一项：字段名/类型/单位/取值范围/缺失编码/来源文件/说明。"""

    field_name: str = ""
    dtype: str = "string"
    unit: str = ""
    value_range: str = ""
    missing_code: str = ""
    source_file: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "field_name": self.field_name,
            "dtype": self.dtype,
            "unit": self.unit,
            "value_range": self.value_range,
            "missing_code": self.missing_code,
            "source_file": self.source_file,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DictionaryField":
        return cls(
            field_name=str(payload.get("field_name", "")),
            dtype=str(payload.get("dtype", "string")),
            unit=str(payload.get("unit", "")),
            value_range=str(payload.get("value_range", "")),
            missing_code=str(payload.get("missing_code", "")),
            source_file=str(payload.get("source_file", "")),
            description=str(payload.get("description", "")),
        )


@dataclass
class IntegrityRecord:
    """写盘后重算结果：期望/实测哈希与大小、只读权限位、封存结论。"""

    filename: str = ""
    expected_sha256: str = ""
    observed_sha256: str = ""
    expected_size: int = 0
    observed_size: int = 0
    read_only_marker: bool = False
    permission_mode: str = ""
    no_write_bit: bool = False
    hash_match: bool = False
    size_match: bool = False
    sealed_ok: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "expected_sha256": self.expected_sha256,
            "observed_sha256": self.observed_sha256,
            "expected_size": self.expected_size,
            "observed_size": self.observed_size,
            "read_only_marker": self.read_only_marker,
            "permission_mode": self.permission_mode,
            "no_write_bit": self.no_write_bit,
            "hash_match": self.hash_match,
            "size_match": self.size_match,
            "sealed_ok": self.sealed_ok,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IntegrityRecord":
        return cls(
            filename=str(payload.get("filename", "")),
            expected_sha256=str(payload.get("expected_sha256", "")),
            observed_sha256=str(payload.get("observed_sha256", "")),
            expected_size=int(payload.get("expected_size", 0)),
            observed_size=int(payload.get("observed_size", 0)),
            read_only_marker=bool(payload.get("read_only_marker", False)),
            permission_mode=str(payload.get("permission_mode", "")),
            no_write_bit=bool(payload.get("no_write_bit", False)),
            hash_match=bool(payload.get("hash_match", False)),
            size_match=bool(payload.get("size_match", False)),
            sealed_ok=bool(payload.get("sealed_ok", False)),
        )


@dataclass
class DuplicateFinding:
    """一组重复来源：按哪一种键重复、键值、涉及的文件名。"""

    key_kind: str = ""
    key_value: str = ""
    source_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key_kind": self.key_kind,
            "key_value": self.key_value,
            "source_ids": list(self.source_ids),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DuplicateFinding":
        raw_ids = payload.get("source_ids", [])
        return cls(
            key_kind=str(payload.get("key_kind", "")),
            key_value=str(payload.get("key_value", "")),
            source_ids=[str(x) for x in raw_ids],
        )


@dataclass
class Violation:
    """一条程序化检测到的约束违规。"""

    path: str = ""
    reason: str = ""
    severity: str = "error"

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "reason": self.reason,
            "severity": self.severity,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Violation":
        return cls(
            path=str(payload.get("path", "")),
            reason=str(payload.get("reason", "")),
            severity=str(payload.get("severity", "error")),
        )

    def __str__(self) -> str:
        return f"[{self.severity}] {self.path}: {self.reason}"


@dataclass
class CollectionBatch:
    """一次采集批次的完整登记：批次信息、原始文件、数据字典、许可、血缘。"""

    batch_id: str = ""
    collected_at: str = ""
    collector: str = ""
    protocol_ref: str = ""
    files: list[SourceFile] = field(default_factory=list)
    dictionary: list[DictionaryField] = field(default_factory=list)
    licenses: list[License] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""
    synthetic: bool = False
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "collected_at": self.collected_at,
            "collector": self.collector,
            "protocol_ref": self.protocol_ref,
            "files": [f.to_dict() for f in self.files],
            "dictionary": [d.to_dict() for d in self.dictionary],
            "licenses": [l.to_dict() for l in self.licenses],
            "data_origin": self.data_origin,
            "notice": self.notice,
            "synthetic": self.synthetic,
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CollectionBatch":
        files = payload.get("files", [])
        dictionary = payload.get("dictionary", [])
        licenses = payload.get("licenses", [])
        return cls(
            batch_id=str(payload.get("batch_id", "")),
            collected_at=str(payload.get("collected_at", "")),
            collector=str(payload.get("collector", "")),
            protocol_ref=str(payload.get("protocol_ref", "")),
            files=[SourceFile.from_dict(x) for x in files],
            dictionary=[DictionaryField.from_dict(x) for x in dictionary],
            licenses=[License.from_dict(x) for x in licenses],
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            synthetic=bool(payload.get("synthetic", False)),
            config=dict(payload.get("config", {})),
        )

    def filenames(self) -> list[str]:
        return [f.filename for f in self.files]

    def csv_headers(self) -> dict[str, list[str]]:
        return {
            f.filename: parse_csv_header(f.content)
            for f in self.files if f.fmt == "csv"
        }


# ---------------------------------------------------------------------------
# 3. 内联文本规范化、编辑距离、哈希与 CSV 解析
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """把任意空白折叠成单个 ASCII 空格，并去掉首尾空白。"""
    return " ".join(str(text).split())


def fold_unicode(text: str) -> str:
    """NFKC 归一（全角转半角等）后大小写折叠，用于稳定比较。"""
    return unicodedata.normalize("NFKC", str(text)).casefold()


def normalize_field_name(name: str) -> str:
    """字段名规范化：NFKC + 折叠 + 非字母数字合并为下划线 + 去首尾下划线。"""
    folded = fold_unicode(name).strip()
    replaced = NON_FIELD_CHARS_RE.sub("_", folded)
    return replaced.strip("_")


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离（插入/删除/替换各计 1）。"""
    a = str(left)
    b = str(right)
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            current.append(min(
                previous[j] + 1,
                current[j - 1] + 1,
                previous[j - 1] + cost,
            ))
        previous = current
    return previous[-1]


def normalized_similarity(left: str, right: str) -> float:
    """基于编辑距离的规范化相似度，落在 [0, 1]。"""
    a = fold_unicode(normalize_whitespace(left))
    b = fold_unicode(normalize_whitespace(right))
    if not a and not b:
        return 1.0
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def sha256_hex(payload: bytes) -> str:
    """对字节串计算 SHA-256，返回 64 位小写十六进制。"""
    return hashlib.sha256(payload).hexdigest()


def sha256_text(text: str) -> str:
    """对文本按 UTF-8 编码后计算 SHA-256。"""
    return sha256_hex(str(text).encode("utf-8"))


def byte_length(text: str) -> int:
    """文本按 UTF-8 编码后的字节数（中文字符通常占 3 字节）。"""
    return len(str(text).encode("utf-8"))


def parse_csv_header(text: str) -> list[str]:
    """取第一个非空行作为表头，用 csv 模块正确拆列并 strip。"""
    for line in str(text).splitlines():
        if line.strip():
            row = next(csv.reader(_io.StringIO(line)))
            return [cell.strip() for cell in row]
    return []


def parse_csv_rows(text: str) -> list[dict[str, str]]:
    """用 csv.DictReader 解析文本为字典行列表；无表头时返回空列表。"""
    reader = csv.DictReader(_io.StringIO(str(text)))
    if reader.fieldnames is None:
        return []
    return [dict(row) for row in reader]


def safe_filename(name: str) -> str:
    """把文件名收敛到 [A-Za-z0-9._-]，避免路径片段写入产物目录。"""
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", str(name).strip())
    return cleaned.strip(".") or "unnamed"


def is_unsafe_filename(name: str) -> bool:
    """登记名含路径分隔符、父目录片段或空名即为不安全。"""
    text = str(name).strip()
    if not text:
        return True
    if UNSAFE_FILENAME_RE.search(text):
        return True
    if text.startswith("."):
        return True
    return False


# ---------------------------------------------------------------------------
# 4. 权限位、分位数与小型数值内核（用于取值范围/离群判定的参考量）
# ---------------------------------------------------------------------------


def mode_has_no_write_bit(mode: int) -> bool:
    """判断权限位是否清除了所有者/组/其他的全部写位。"""
    return (int(mode) & 0o222) == 0


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（与常见 R-7 定义一致）；空序列返回 nan。"""
    if not values:
        return float("nan")
    ordered = sorted(float(v) for v in values)
    if p <= 0.0:
        return ordered[0]
    if p >= 1.0:
        return ordered[-1]
    position = (len(ordered) - 1) * float(p)
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def normal_cdf(x: float) -> float:
    """标准正态 CDF，用 math.erf 精确实现：0.5*(1+erf(x/sqrt(2)))。"""
    return 0.5 * (1.0 + math.erf(float(x) / math.sqrt(2.0)))


def chi2_sf_df1(x: float) -> float:
    """自由度为 1 的卡方生存函数：erfc(sqrt(x/2))。"""
    if x < 0:
        return 1.0
    return math.erfc(math.sqrt(float(x) / 2.0))


def iqr_bounds(values: Sequence[float], k: float = 1.5) -> tuple[float, float]:
    """用四分位数给出 Tukey 上下界，供数值列取值范围合理性参考。"""
    q1 = percentile(values, 0.25)
    q3 = percentile(values, 0.75)
    spread = q3 - q1
    return q1 - k * spread, q3 + k * spread


# ---------------------------------------------------------------------------
# 5. 取值范围解析与逐值校验
# ---------------------------------------------------------------------------


def parse_value_range(spec: str) -> dict[str, Any] | None:
    """解析取值范围描述，支持 numeric/regex/enum 三类；无法识别返回 None。"""
    text = str(spec).strip()
    if not text:
        return None
    if text.startswith(RANGE_NUMERIC_PREFIX):
        parts = text.split(":")
        if len(parts) != 3:
            return None
        try:
            low = float(parts[1])
            high = float(parts[2])
        except ValueError:
            return None
        if not (math.isfinite(low) and math.isfinite(high)) or low > high:
            return None
        return {"kind": "numeric", "min": low, "max": high}
    if text.startswith(RANGE_REGEX_PREFIX):
        pattern = text[len(RANGE_REGEX_PREFIX):]
        if not pattern:
            return None
        try:
            re.compile(pattern)
        except re.error:
            return None
        return {"kind": "regex", "pattern": pattern}
    if text.startswith(RANGE_ENUM_PREFIX):
        body = text[len(RANGE_ENUM_PREFIX):]
        members = [part.strip() for part in body.split(",") if part.strip()]
        if not members:
            return None
        return {"kind": "enum", "values": members}
    return None


def value_in_range(value: Any, spec: str) -> bool:
    """按字典的取值范围判断单个取值是否合规；无约束时视为通过。"""
    parsed = parse_value_range(spec)
    if parsed is None:
        return True
    text = str(value)
    kind = parsed["kind"]
    if kind == "numeric":
        try:
            number = float(text)
        except ValueError:
            return False
        return parsed["min"] <= number <= parsed["max"]
    if kind == "regex":
        return re.fullmatch(parsed["pattern"], text) is not None
    if kind == "enum":
        return text in parsed["values"]
    return True


# ---------------------------------------------------------------------------
# 6. 脚本混入检测与目录物理分离判定
# ---------------------------------------------------------------------------


def is_script_like(rel: str) -> bool:
    """按后缀或命名特征判断某文件是否像清洗/处理脚本。"""
    name = str(rel).replace("\\", "/").split("/")[-1].lower()
    suffix = Path(name).suffix.lower()
    if suffix in SCRIPT_SUFFIXES:
        return True
    if any(token in name for token in SCRIPT_NAME_TOKENS):
        return True
    return False


def scan_for_misplaced_scripts(entries: Iterable[str]) -> list[Violation]:
    """程序化检测原始数据目录内是否混入脚本；返回违规清单。

    参数是一组相对路径（内存条目），使该函数既可用于真实落盘目录，
    也可在 self_test 里以纯内存方式验证检测逻辑。
    """
    findings: list[Violation] = []
    for rel in entries:
        name = str(rel).replace("\\", "/").split("/")[-1]
        suffix = Path(name).suffix.lower()
        if suffix in SCRIPT_SUFFIXES:
            findings.append(Violation(
                path=str(rel), reason="原始数据目录内出现脚本后缀文件",
            ))
        elif any(token in name.lower() for token in SCRIPT_NAME_TOKENS):
            findings.append(Violation(
                path=str(rel), reason="原始数据目录内出现脚本命名特征文件",
            ))
    return findings


def paths_are_separated(a: str, b: str) -> bool:
    """判断两个目录路径是否互不重叠（不相等、不互为父子）。"""
    pa = str(a).replace("\\", "/").rstrip("/")
    pb = str(b).replace("\\", "/").rstrip("/")
    if pa == pb:
        return False
    if pb.startswith(pa + "/"):
        return False
    if pa.startswith(pb + "/"):
        return False
    return True


def relative_entries(root: Path, *, exclude: frozenset[str]) -> list[str]:
    """列举目录内所有文件的相对路径，排除给定文件名（如 _index.json）。"""
    out: list[str] = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.name not in exclude:
            out.append(str(path.relative_to(root)).replace("\\", "/"))
    return out


# ---------------------------------------------------------------------------
# 7. 重复来源检测、批次指纹与清单守恒
# ---------------------------------------------------------------------------


def detect_duplicate_sources(records: Sequence[SourceFile]) -> list[DuplicateFinding]:
    """按来源标识、内容 SHA-256、来源 URI 三种键分组找重复。"""
    buckets: dict[str, dict[str, list[str]]] = {
        "source_id": {},
        "content_sha256": {},
        "source_uri": {},
    }
    for rec in records:
        buckets["source_id"].setdefault(rec.source_id, []).append(rec.filename)
        buckets["content_sha256"].setdefault(
            rec.expected_sha256, []).append(rec.filename)
        buckets["source_uri"].setdefault(rec.source_uri, []).append(rec.filename)
    findings: list[DuplicateFinding] = []
    for kind, groups in buckets.items():
        for value, names in groups.items():
            if value and len(names) > 1:
                findings.append(DuplicateFinding(
                    key_kind=kind, key_value=value,
                    source_ids=sorted(names),
                ))
    return sorted(findings, key=lambda f: (f.key_kind, f.key_value))


def compute_batch_fingerprint(records: Sequence[SourceFile]) -> str:
    """批次指纹：按文件名排序后拼接各文件溯源字段，再算 SHA-256。

    排序保证指纹与输入顺序无关；任一文件的哈希/大小/来源变化都会改变指纹。
    """
    parts: list[str] = []
    for rec in sorted(records, key=lambda r: (r.filename, r.expected_sha256)):
        parts.append("|".join((
            rec.filename, rec.source_id, rec.expected_sha256,
            str(rec.expected_size), rec.license_id, rec.source_uri,
        )))
    return sha256_hex("\n".join(parts).encode("utf-8"))


def check_manifest_conservation(
    registered_names: Sequence[str], disk_names: Sequence[str],
) -> dict[str, Any]:
    """采集清单守恒：登记集合 == 落盘集合，且两侧计数相等。"""
    registered = set(registered_names)
    on_disk = set(disk_names)
    return {
        "ok": registered == on_disk
              and len(registered_names) == len(disk_names),
        "registered": len(registered_names),
        "on_disk": len(disk_names),
        "missing": sorted(registered - on_disk),
        "extra": sorted(on_disk - registered),
    }


# ---------------------------------------------------------------------------
# 8. 数据字典逐字段校验、双向表头一致与取值范围复核
# ---------------------------------------------------------------------------


def validate_dictionary_field(
    field: DictionaryField, known_files: Iterable[str],
) -> list[Violation]:
    """逐字段校验：名称规范化、类型枚举、取值范围可解析、缺失编码、
    来源文件存在、说明非空。"""
    known = set(known_files)
    issues: list[Violation] = []
    label = field.field_name or field.source_file or "<unnamed>"

    def add(reason: str) -> None:
        issues.append(Violation(path=label, reason=reason))

    if not str(field.field_name).strip():
        add("字段名为空")
    elif normalize_field_name(field.field_name) != field.field_name:
        add("字段名不是规范化小写下划线形式")
    if field.dtype not in ALLOWED_DTYPES:
        add("数据类型不在允许集合")
    if parse_value_range(field.value_range) is None:
        add("取值范围无法解析")
    if not str(field.missing_code).strip():
        add("缺失编码为空")
    if field.source_file not in known:
        add("来源文件未在登记清单中")
    if not str(field.description).strip():
        add("字段说明为空")
    return issues


def validate_dictionary(
    fields: Sequence[DictionaryField], known_files: Iterable[str],
) -> list[Violation]:
    """全表逐字段校验，并检测同一来源文件内字段名重复。"""
    issues: list[Violation] = []
    for field in fields:
        issues.extend(validate_dictionary_field(field, known_files))
    seen: set[tuple[str, str]] = set()
    for field in fields:
        key = (field.source_file, field.field_name)
        if key in seen:
            issues.append(Violation(
                path=f"{field.source_file}:{field.field_name}",
                reason="同一来源文件内字段重复登记",
            ))
        seen.add(key)
    return issues


def check_dictionary_header_consistency(
    fields: Sequence[DictionaryField], csv_headers: Mapping[str, Sequence[str]],
) -> dict[str, Any]:
    """数据字典字段与原始 CSV 表头的双向一致性核对。

    双向含义：表头每一列都必须有字典定义（missing_in_dict 为空），
    字典里指向该文件的每一字段都必须出现在表头（extra_in_dict 为空）。
    非表格文件（txt/md/json）不参与表头比对。
    """
    declared: dict[str, set[str]] = {}
    for field in fields:
        declared.setdefault(field.source_file, set()).add(field.field_name)
    result: dict[str, Any] = {
        "ok": True,
        "missing_in_dict": [],
        "extra_in_dict": [],
        "per_file": {},
        "not_applicable": [],
    }
    for name, columns in csv_headers.items():
        cols = set(columns)
        defs = declared.get(name, set())
        missing = sorted(cols - defs)
        extra = sorted(defs - cols)
        result["per_file"][name] = {
            "columns": sorted(cols),
            "dictionary_fields": sorted(defs),
            "consistent": not missing and not extra,
        }
        if missing:
            result["missing_in_dict"].append({"file": name, "columns": missing})
        if extra:
            result["extra_in_dict"].append({"file": name, "fields": extra})
        if missing or extra:
            result["ok"] = False
    for name in declared:
        if name not in csv_headers:
            result["extra_in_dict"].append(
                {"file": name, "fields": sorted(declared[name])})
            result["ok"] = False
    return result


def check_value_ranges(
    files: Sequence[SourceFile], fields: Sequence[DictionaryField],
) -> list[Violation]:
    """对 CSV 数据行逐值复核是否落在字典取值范围；缺失编码跳过。"""
    spec_map = {
        (field.source_file, field.field_name): field for field in fields
    }
    violations: list[Violation] = []
    for rec in files:
        if rec.fmt != "csv":
            continue
        for row in parse_csv_rows(rec.content):
            for column, value in row.items():
                field = spec_map.get((rec.filename, column))
                if field is None:
                    continue
                if str(value) == field.missing_code:
                    continue
                if not value_in_range(value, field.value_range):
                    violations.append(Violation(
                        path=f"{rec.filename}:{column}",
                        reason="取值超出数据字典登记范围",
                    ))
    return violations


def check_licenses(
    files: Sequence[SourceFile], licenses: Sequence[License],
) -> list[Violation]:
    """许可引用完整性：每个原始文件的许可标识都必须在许可表中登记。"""
    known = {lic.license_id: lic for lic in licenses}
    issues: list[Violation] = []
    for rec in files:
        if rec.license_id not in known:
            issues.append(Violation(
                path=rec.filename,
                reason="许可标识未在许可表中登记",
            ))
    return issues


def assess_integrity(
    filename: str, expected_sha: str, observed_sha: str,
    expected_size: int, observed_size: int, mode: int,
) -> IntegrityRecord:
    """依据写盘后重算值构造只读留存核验记录（纯计算，便于内嵌自测）。"""
    no_write = mode_has_no_write_bit(mode)
    hash_match = expected_sha == observed_sha
    size_match = int(expected_size) == int(observed_size)
    return IntegrityRecord(
        filename=filename,
        expected_sha256=expected_sha,
        observed_sha256=observed_sha,
        expected_size=int(expected_size),
        observed_size=int(observed_size),
        read_only_marker=True,
        permission_mode=oct(int(mode)),
        no_write_bit=no_write,
        hash_match=hash_match,
        size_match=size_match,
        sealed_ok=hash_match and size_match and no_write,
    )


# ---------------------------------------------------------------------------
# 9. 输入装载：用 ctx.require_input 读取登记材料，缺输入由框架阻塞
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """读取方法学参数（可被 config.json 覆盖），并收窄枚举取值。"""
    config: dict[str, Any] = {}
    for key, default in CONFIG_DEFAULTS.items():
        config[key] = ctx.config_value(key, default)
    if str(config["duplicate_policy"]) not in DUPLICATE_POLICIES:
        config["duplicate_policy"] = "reject"
    if str(config["fingerprint_algorithm"]) not in FINGERPRINT_ALGORITHMS:
        config["fingerprint_algorithm"] = "sha256"
    try:
        config["raw_data_min_files"] = max(2, int(config["raw_data_min_files"]))
    except (TypeError, ValueError):
        config["raw_data_min_files"] = 2
    config["read_only_enabled"] = bool(config["read_only_enabled"])
    config["strict_license"] = bool(config["strict_license"])
    return config


def build_source_record(item: Mapping[str, Any], index: int) -> SourceFile:
    """把一条原始文件输入转为 SourceFile 登记，预计算字节数与 SHA-256。"""
    where = f"raw_files[{index}]"
    for key in ("source_id", "filename", "format", "license_id",
                "collected_at", "source_uri"):
        if not str(item.get(key, "")).strip():
            raise InputSchemaError(f"{where} 缺字段 {key}")
    raw_name = str(item["filename"]).strip()
    if is_unsafe_filename(raw_name) or safe_filename(raw_name) != raw_name:
        raise UnsafeFilenameError(
            f"{where} 文件名含路径片段或非法字符：{raw_name!r}")
    fmt = str(item["format"]).strip().lower()
    if fmt not in ALLOWED_FORMATS:
        raise InputSchemaError(f"{where} 文件格式 {fmt!r} 不在允许集合")
    if "content" not in item:
        raise InputSchemaError(f"{where} 缺原始内容 content")
    content = str(item["content"])
    payload = content.encode("utf-8")
    return SourceFile(
        source_id=str(item["source_id"]).strip(),
        filename=raw_name,
        fmt=fmt,
        source_uri=str(item["source_uri"]).strip(),
        license_id=str(item["license_id"]).strip(),
        collected_at=str(item["collected_at"]).strip(),
        content=content,
        expected_sha256=sha256_hex(payload),
        expected_size=len(payload),
    )


def load_039_input(ctx: Any) -> CollectionBatch:
    """装载 039_input.json，构造 CollectionBatch。

    require_input 在缺文件时抛 EvidenceError 让框架阻塞，不返回兜底材料。
    """
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, dict):
        raise InputSchemaError("039_input 必须是 JSON 对象")
    for key in ("synthetic", "notice", "batch", "licenses",
                "raw_files", "data_dictionary"):
        if key not in payload:
            raise InputSchemaError(f"039_input 缺顶层字段 {key}")
    if not bool(payload.get("synthetic")):
        raise InputSchemaError("自检材料必须标记 synthetic=true")
    if str(payload.get("notice")) != NOTICE:
        raise InputSchemaError("notice 与约定文本不一致")
    if not isinstance(payload["raw_files"], list) or not payload["raw_files"]:
        raise InputSchemaError("raw_files 必须是非空列表")
    if not isinstance(payload["data_dictionary"], list):
        raise InputSchemaError("data_dictionary 必须是列表")
    if not isinstance(payload["licenses"], list):
        raise InputSchemaError("licenses 必须是列表")
    batch_info = payload["batch"]
    if not isinstance(batch_info, dict):
        raise InputSchemaError("batch 必须是对象")

    files = [
        build_source_record(item, i)
        for i, item in enumerate(payload["raw_files"])
    ]
    dictionary = [
        DictionaryField.from_dict(item) if isinstance(item, Mapping)
        else DictionaryField(description=str(item))
        for item in payload["data_dictionary"]
    ]
    licenses = [
        License.from_dict(item) if isinstance(item, Mapping)
        else License(name=str(item))
        for item in payload["licenses"]
    ]
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return CollectionBatch(
        batch_id=str(batch_info.get("batch_id", "")),
        collected_at=str(batch_info.get("collected_at", "")),
        collector=str(batch_info.get("collector", "")),
        protocol_ref=str(batch_info.get("protocol_ref", "")),
        files=files,
        dictionary=dictionary,
        licenses=licenses,
        data_origin=origin,
        notice=str(payload.get("notice", "")),
        synthetic=bool(payload.get("synthetic", False)),
    )


# ---------------------------------------------------------------------------
# 10. 产物渲染：登记清单、索引、清洗脚本、核验记录、报告（多格式）
# ---------------------------------------------------------------------------


def render_register_payload(
    batch: CollectionBatch, upstream_ref: Mapping[str, Any] | None,
    fingerprint: str,
) -> dict[str, Any]:
    """登记清单结构化 JSON（不含原始文件正文，只留溯源与校验元数据）。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "batch_id": batch.batch_id,
        "collected_at": batch.collected_at,
        "collector": batch.collector,
        "protocol_ref": batch.protocol_ref,
        "data_origin": batch.data_origin,
        "notice": batch.notice,
        "synthetic": batch.synthetic,
        "config": dict(batch.config),
        "batch_fingerprint": fingerprint,
        "upstream_029": dict(upstream_ref) if upstream_ref else None,
        "file_count": len(batch.files),
        "files": [f.to_public_dict() for f in batch.files],
        "license_count": len(batch.licenses),
        "licenses": [l.to_dict() for l in batch.licenses],
        "dictionary_field_count": len(batch.dictionary),
    }


def render_dictionary_rows(
    fields: Sequence[DictionaryField],
) -> list[dict[str, Any]]:
    """数据字典 CSV 行。"""
    return [
        {
            "field_name": f.field_name,
            "dtype": f.dtype,
            "unit": f.unit,
            "value_range": f.value_range,
            "missing_code": f.missing_code,
            "source_file": f.source_file,
            "description": f.description,
        }
        for f in fields
    ]


def render_register_rows(
    files: Sequence[SourceFile],
) -> list[dict[str, Any]]:
    """登记清单 CSV 行（若需要表格化展示）。"""
    return [
        {
            "source_id": f.source_id,
            "filename": f.filename,
            "format": f.fmt,
            "byte_size": f.expected_size,
            "sha256": f.expected_sha256,
            "license_id": f.license_id,
            "collected_at": f.collected_at,
            "source_uri": f.source_uri,
            "read_only": f.read_only,
            "permission_mode": f.permission_mode,
        }
        for f in files
    ]


def render_integrity_jsonl(
    records: Sequence[IntegrityRecord],
) -> list[dict[str, Any]]:
    """逐文件只读留存核验记录（JSONL）。"""
    return [rec.to_dict() for rec in records]


def render_index_payload(
    batch: CollectionBatch, integrity: Sequence[IntegrityRecord],
    fingerprint: str,
) -> dict[str, Any]:
    """目录型主产物的 _index.json：列出每个原始数据文件及其 SHA-256。"""
    by_name = {rec.filename: rec for rec in integrity}
    entries: list[dict[str, Any]] = []
    for rec in sorted(batch.files, key=lambda f: f.filename):
        observed = by_name.get(rec.filename)
        entries.append({
            "name": rec.filename,
            "source_id": rec.source_id,
            "format": rec.fmt,
            "license_id": rec.license_id,
            "sha256": observed.observed_sha256 if observed else rec.expected_sha256,
            "size_bytes": observed.observed_size if observed else rec.expected_size,
            "read_only": bool(observed and observed.no_write_bit),
            "permission_mode": observed.permission_mode if observed else "",
        })
    return {
        "artifact_type": "directory",
        "step": STEP_NUM,
        "artifact_rel": spec_of(STEP_NUM).artifact_rel,
        "batch_id": batch.batch_id,
        "batch_fingerprint": fingerprint,
        "read_only_mode": oct(READ_ONLY_MODE),
        "file_count": len(entries),
        "files": entries,
        "notice": batch.notice,
        "data_origin": batch.data_origin,
        "generated_at": io.utc_now_iso(),
    }


def render_duplicate_payload(
    findings: Sequence[DuplicateFinding],
) -> dict[str, Any]:
    """重复来源检测报告。"""
    return {
        "step": STEP_NUM,
        "detection_keys": ["source_id", "content_sha256", "source_uri"],
        "count": len(findings),
        "findings": [f.to_dict() for f in findings],
        "generated_at": io.utc_now_iso(),
    }


def render_cleaning_script() -> str:
    """与原始数据物理分离的清洗脚本正文。

    脚本只读遍历原始数据目录并统计行数，不改动任何原始文件；其存在本身
    就是"清洗脚本与原始数据分离"的可核验证据。
    """
    lines = [
        "# -*- coding: utf-8 -*-",
        '"""步骤 039 清洗脚本：只读遍历原始数据目录，统计各 CSV 行数。',
        "",
        "本脚本刻意存放在与 outputs/039_raw_data/ 不同的目录；",
        "它绝不写回、重命名或重编码任何原始文件。",
        '"""',
        "import csv",
        "import sys",
        "from pathlib import Path",
        "",
        "",
        "def summarize(raw_dir):",
        "    root = Path(raw_dir)",
        "    total = 0",
        "    for path in sorted(root.glob('*.csv')):",
        "        with path.open('r', encoding='utf-8', newline='') as handle:",
        "            reader = csv.DictReader(handle)",
        "            rows = list(reader)",
        "        total += len(rows)",
        "        print(path.name, len(rows))",
        "    return total",
        "",
        "",
        "if __name__ == '__main__':",
        "    target = sys.argv[1] if len(sys.argv) > 1 else '039_raw_data'",
        "    print('total_rows', summarize(target))",
        "",
    ]
    return "\n".join(lines)


def render_cleaning_readme() -> str:
    """清洗脚本目录说明：明确分离原则与只读约束。"""
    lines = [
        "# 039 清洗脚本目录",
        "",
        "本目录（outputs/039_cleaning_scripts/）与主产物目录",
        "outputs/039_raw_data/ 是两个互不重叠的路径。原始数据目录内只保留",
        "原始文件字节与 _index.json，不得出现任何脚本文件；清洗与结构化",
        "逻辑一律放在本目录。程序化扫描见实现文件中的",
        "scan_for_misplaced_scripts 与 paths_are_separated。",
        "",
        f"- 脚本文件：{CLEAN_SCRIPT_NAME}",
        "- 原始文件权限位：只读（无写位），由登记清单与权限位共同表达",
        "- 清洗脚本对原始数据只读，不回写",
        "",
    ]
    return "\n".join(lines)


def render_verification_payload(step: "Step039") -> dict[str, Any]:
    """核验记录：汇总只读留存、分离、字典、守恒、重复、指纹等结果。"""
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "read_only_mode": oct(READ_ONLY_MODE),
        "integrity_records": [r.to_dict() for r in step.integrity_records],
        "sealed_count": sum(1 for r in step.integrity_records if r.sealed_ok),
        "raw_dir": RAW_DIR,
        "clean_dir": CLEAN_DIR,
        "physical_separation": paths_are_separated(RAW_DIR, CLEAN_DIR),
        "misplaced_scripts": [v.to_dict() for v in step.misplaced_scripts],
        "dictionary_issues": [v.to_dict() for v in step.dict_issues],
        "header_consistency": step.header_consistency,
        "value_violations": [v.to_dict() for v in step.value_violations],
        "license_issues": [v.to_dict() for v in step.license_issues],
        "duplicates": [d.to_dict() for d in step.duplicates],
        "manifest_conservation": step.conservation,
        "batch_fingerprint": step.fingerprint,
        "upstream_029": step.upstream_ref,
        "statement": "只读标记来自权限位清除写位与登记标记两者；"
                     "写盘后重算哈希与大小确认留存无损；"
                     "脚本分离由目录路径与目录内后缀扫描共同判定。",
    }


def render_self_test_payload(
    cases: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """内嵌自测结果记录。"""
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": [dict(c) for c in cases],
        "generated_at": io.utc_now_iso(),
    }


def render_fingerprint_text(
    fingerprint: str, batch: CollectionBatch,
) -> str:
    """批次指纹纯文本产物。"""
    lines = [
        "STEP 039 RAW DATA COLLECTION - BATCH FINGERPRINT",
        f"batch_id: {batch.batch_id}",
        f"algorithm: sha256",
        f"file_count: {len(batch.files)}",
        f"data_origin: {batch.data_origin}",
        f"batch_fingerprint: {fingerprint}",
        f"notice: {batch.notice}",
        "",
        "指纹由各文件的 文件名|来源标识|SHA-256|字节数|许可|来源URI",
        "按文件名排序后拼接再计算 SHA-256，顺序无关且任一字节变化即改变。",
        "",
    ]
    return "\n".join(lines)


def render_collection_report(step: "Step039",
                             checks: Sequence[Check]) -> str:
    """主报告 Markdown：登记、只读留存、字典、分离、守恒与验收断言逐条结果。"""
    batch = step.batch
    assert batch is not None
    spec = spec_of(STEP_NUM)
    lines: list[str] = []
    lines.append(f"# 步骤 {STEP_NUM:03d} {SLUG} · 原始数据采集与只读留存报告")
    lines.append("")
    lines.append("> 本报告由程序依据本次真实执行结果生成；不手写研究结论，"
                 "不把合成自检材料表述为科研证据。")
    lines.append("")
    lines.append("## 1. 步骤规格")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [
            ["步骤", f"{spec.number}/100"],
            ["阶段", spec.phase_name],
            ["职责", spec.duty],
            ["输入", spec.inputs],
            ["输出", spec.outputs],
            ["主产物", spec.artifact],
            ["验收标准", spec.acceptance],
        ],
    ))
    lines.append("## 2. 数据来源与批次")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [
            ["数据血缘标记", batch.data_origin],
            ["合成自检材料", "是" if batch.synthetic else "否"],
            ["notice", batch.notice],
            ["批次编号", batch.batch_id],
            ["采集时间", batch.collected_at],
            ["采集者", batch.collector],
            ["采集协议引用", batch.protocol_ref],
            ["批次指纹", step.fingerprint],
            ["上游 029 可用", "是" if step.upstream_available else "否"],
            ["原始文件数", str(len(batch.files))],
            ["数据字典字段数", str(len(batch.dictionary))],
            ["许可登记数", str(len(batch.licenses))],
        ],
    ))
    lines.append("## 3. 原始文件登记清单")
    lines.append("")
    lines.append(io.markdown_table(
        ["文件名", "来源标识", "格式", "字节数", "SHA-256(前16)",
         "许可", "只读", "权限位"],
        [
            [
                f.filename, f.source_id, f.fmt, f.expected_size,
                f.expected_sha256[:16], f.license_id,
                "是" if f.read_only else "否", f.permission_mode or "-",
            ]
            for f in sorted(batch.files, key=lambda x: x.filename)
        ],
    ))
    lines.append("## 4. 只读留存校验（写盘后重算）")
    lines.append("")
    lines.append(io.markdown_table(
        ["文件名", "期望SHA=实测SHA", "期望字节=实测字节",
         "无写位", "封存通过"],
        [
            [
                r.filename,
                "是" if r.hash_match else "否",
                "是" if r.size_match else "否",
                "是" if r.no_write_bit else "否",
                "是" if r.sealed_ok else "否",
            ]
            for r in step.integrity_records
        ],
    ))
    lines.append("只读封存通过权限位清除写位（0o444）与登记标记共同表达；"
                 "每次文件落盘后重新读取字节计算 SHA-256 与大小，与登记值逐项比对。")
    lines.append("")
    lines.append("## 5. 数据字典")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段名", "类型", "单位", "取值范围", "缺失编码", "来源文件", "说明"],
        [
            [f.field_name, f.dtype, f.unit or "-", f.value_range,
             f.missing_code, f.source_file, f.description]
            for f in batch.dictionary
        ],
    ))
    consistent = step.header_consistency.get("ok", False)
    lines.append(f"字典字段与原始 CSV 表头双向一致性："
                 f"{'通过' if consistent else '未通过'}；"
                 f"逐字段 schema 问题 {len(step.dict_issues)} 条；"
                 f"取值越界 {len(step.value_violations)} 条。")
    lines.append("")
    lines.append("## 6. 清洗脚本与原始数据物理分离")
    lines.append("")
    separation = paths_are_separated(RAW_DIR, CLEAN_DIR)
    lines.append(io.markdown_table(
        ["项目", "值"],
        [
            ["原始数据目录", f"outputs/{RAW_DIR}/"],
            ["清洗脚本目录", f"outputs/{CLEAN_DIR}/"],
            ["路径互不重叠", "是" if separation else "否"],
            ["清洗脚本", f"outputs/{CLEAN_DIR}/{CLEAN_SCRIPT_NAME}"],
            ["原始目录内脚本违规数", str(len(step.misplaced_scripts))],
            ["脚本检测后缀集合", ", ".join(sorted(SCRIPT_SUFFIXES))],
        ],
    ))
    lines.append("程序对原始数据目录做递归扫描，凡出现脚本后缀或脚本命名"
                 "特征的文件即判违规；清洗脚本写在不同目录，不回写原始文件。")
    lines.append("")
    lines.append("## 7. 守恒、重复来源与许可")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "值"],
        [
            ["登记文件数", str(step.conservation.get("registered", 0))],
            ["落盘文件数", str(step.conservation.get("on_disk", 0))],
            ["清单守恒通过", "是" if step.conservation.get("ok") else "否"],
            ["重复来源组数", str(len(step.duplicates))],
            ["许可引用问题数", str(len(step.license_issues))],
            ["批次指纹可复现", "是" if step.fingerprint else "否"],
        ],
    ))
    lines.append("## 8. 验收断言逐条结果")
    lines.append("")
    if checks:
        lines.append(io.markdown_table(
            ["断言", "通过", "依据", "证据"],
            [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
             for c in checks],
        ))
    else:
        lines.append("本次执行未产生验收断言。")
        lines.append("")
    lines.append("## 9. 口径说明")
    lines.append("")
    lines.append("- 自检（selftest）模式使用 selftest_inputs 中明确标注 "
                 "SYNTHETIC 的材料，其产物不是科研结论，仅用于验证代码路径真实可执行。")
    lines.append("- 真实（real）模式要求 inputs 中由研究者录入的材料；"
                 "缺输入时步骤被阻塞，程序不生成任何替代内容。")
    lines.append("- 只读留存是本地文件系统层的约束，不等于异地备份或法律意义"
                 "上的原始数据封存；许可登记只做引用完整性校验。")
    lines.append("- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 11. 内嵌确定性自测（≥40 用例，含已知参考值与 JSON 往返）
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


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("step_num_literal", STEP_NUM, 39))
    cases.append(_case("artifact_rel_is_dir",
                       spec_of(STEP_NUM).artifact_is_dir, True))
    cases.append(_case("raw_dir_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, RAW_DIR))

    # --- 文本规范化 ---
    cases.append(_case("normalize_ws",
                       normalize_whitespace("  a  b\n c "), "a b c"))
    cases.append(_case("fold_fullwidth", fold_unicode("ＡＢＣ"), "abc"))
    cases.append(_case("field_norm_basic",
                       normalize_field_name("record_id"), "record_id"))
    cases.append(_case("field_norm_parens",
                       normalize_field_name("  Depth (m) "), "depth_m"))
    cases.append(_case("field_norm_spaces",
                       normalize_field_name("A B"), "a_b"))

    # --- 编辑距离与相似度（已知参考值） ---
    cases.append(_case("levenshtein_known",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_identical",
                       levenshtein("abc", "abc"), 0))
    cases.append(_case("levenshtein_empty",
                       levenshtein("", "abcd"), 4))
    cases.append(_case("norm_similarity_case",
                       normalized_similarity("Kitten", "kitten"), 1.0))

    # --- 哈希与字节 ---
    cases.append(_case("sha256_known_abc", sha256_hex(b"abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_len", len(sha256_hex(b"x")), 64))
    cases.append(_case("sha256_text_matches",
                       sha256_text("abc"), sha256_hex(b"abc")))
    cases.append(_case("byte_len_cjk", byte_length("中文"), 6))

    # --- CSV 表头与行解析 ---
    cases.append(_case("csv_header",
                       parse_csv_header("a,b,c\n1,2,3"), ["a", "b", "c"]))
    cases.append(_case("csv_header_empty", parse_csv_header(""), []))
    cases.append(_case("csv_header_skips_blank",
                       parse_csv_header("\n\na,b\n1,2\n"), ["a", "b"]))
    cases.append(_case("csv_rows",
                       parse_csv_rows("a,b\n1,2\n3,4"),
                       [{"a": "1", "b": "2"}, {"a": "3", "b": "4"}]))

    # --- 权限位判断 ---
    cases.append(_case("mode_444_readonly", mode_has_no_write_bit(0o444), True))
    cases.append(_case("mode_400_readonly", mode_has_no_write_bit(0o400), True))
    cases.append(_case("mode_644_writable", mode_has_no_write_bit(0o644), False))
    cases.append(_case("mode_666_writable", mode_has_no_write_bit(0o666), False))

    # --- 分位数与分布尾概率（已知参考值） ---
    cases.append(_case("percentile_median_even",
                       percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("percentile_q1",
                       percentile([1, 2, 3, 4, 5], 0.25), 2.0))
    cases.append(_case("percentile_min",
                       percentile([1, 2, 3, 4], 0.0), 1.0, tolerance=1e-9))
    cases.append(_case("normal_cdf_196",
                       round(normal_cdf(1.96), 7), 0.9750021))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5))
    cases.append(_case("chi2_sf_1df", chi2_sf_df1(3.84146), 0.05,
                       tolerance=0.001))
    cases.append(_case("iqr_bounds_ordered",
                       iqr_bounds([1, 2, 3, 4, 5])[0]
                       < iqr_bounds([1, 2, 3, 4, 5])[1], True))

    # --- 取值范围解析与逐值校验 ---
    cases.append(_case("range_numeric_parse",
                       parse_value_range("numeric:10.0:25.0"),
                       {"kind": "numeric", "min": 10.0, "max": 25.0}))
    cases.append(_case("range_regex_parse",
                       parse_value_range("regex:^[A-Z]"),
                       {"kind": "regex", "pattern": "^[A-Z]"}))
    cases.append(_case("range_enum_parse",
                       parse_value_range("enum:OK,WARN"),
                       {"kind": "enum", "values": ["OK", "WARN"]}))
    cases.append(_case("range_garbage", parse_value_range("garbage"), None))
    cases.append(_case("range_numeric_bad",
                       parse_value_range("numeric:x:y"), None))
    cases.append(_case("range_numeric_reversed",
                       parse_value_range("numeric:9:1"), None))
    cases.append(_case("value_in_numeric_ok",
                       value_in_range("18.4", "numeric:10.0:25.0"), True))
    cases.append(_case("value_in_numeric_bad",
                       value_in_range("30.0", "numeric:10.0:25.0"), False))
    cases.append(_case("value_in_regex_ok",
                       value_in_range("A001", "regex:^[A-Z][0-9]{3}$"), True))
    cases.append(_case("value_in_regex_bad",
                       value_in_range("a001", "regex:^[A-Z][0-9]{3}$"), False))
    cases.append(_case("value_in_enum_ok",
                       value_in_range("OK", "enum:OK,WARN"), True))
    cases.append(_case("value_in_enum_bad",
                       value_in_range("BAD", "enum:OK,WARN"), False))

    # --- 文件名安全、脚本混入检测、目录分离 ---
    cases.append(_case("safe_filename", safe_filename("a/b?.csv"), "a_b_.csv"))
    cases.append(_case("safe_filename_plain",
                       safe_filename("station_alpha.csv"), "station_alpha.csv"))
    cases.append(_case("unsafe_traversal",
                       is_unsafe_filename("../etc/data.csv"), True))
    cases.append(_case("unsafe_absolute",
                       is_unsafe_filename("C:/tmp/x.csv"), True))
    cases.append(_case("safe_plain_name",
                       is_unsafe_filename("station_alpha.csv"), False))
    cases.append(_case("script_like_py", is_script_like("clean.py"), True))
    cases.append(_case("script_like_csv", is_script_like("data.csv"), False))
    cases.append(_case("script_like_cn", is_script_like("清洗脚本.py"), True))
    cases.append(_case("script_like_r", is_script_like("preprocess.R"), True))
    cases.append(_case("scan_clean_tree",
                       len(scan_for_misplaced_scripts(["a.csv", "b.txt"])), 0))
    cases.append(_case("scan_detects_py",
                       len(scan_for_misplaced_scripts(["a.csv", "clean.py"])), 1))
    cases.append(_case("scan_detects_two",
                       len(scan_for_misplaced_scripts(
                           ["清洗说明.md", "preprocess.R"])), 2))
    cases.append(_case("separated_ok",
                       paths_are_separated("out/raw", "out/clean"), True))
    cases.append(_case("separated_same",
                       paths_are_separated("out/raw", "out/raw"), False))
    cases.append(_case("separated_nested",
                       paths_are_separated("out/raw", "out/raw/sub"), False))

    # --- 内存样本（真实 SHA-256 值，保证指纹/索引断言可复算） ---
    h_a = sha256_hex(b"a")
    h_b = sha256_hex(b"b")

    def sample(sid: str, name: str, digest: str,
               uri: str, size: int = 10) -> SourceFile:
        return SourceFile(
            source_id=sid, filename=name, fmt="csv", source_uri=uri,
            license_id="L1", collected_at="2026-11-15T08:00:00+00:00",
            content="a,b\n1,2\n", expected_sha256=digest,
            expected_size=size,
        )

    f1 = sample("S1", "a.csv", h_a, "u/1")
    f2 = sample("S2", "b.csv", h_b, "u/2")
    f3 = sample("S1", "c.csv", sha256_hex(b"c"), "u/3")
    f4 = sample("S3", "d.csv", h_a, "u/4")

    # --- 重复来源检测 ---
    cases.append(_case("dup_none",
                       len(detect_duplicate_sources([f1, f2])), 0))
    cases.append(_case("dup_by_source_id",
                       len(detect_duplicate_sources([f1, f3])), 1))
    cases.append(_case("dup_by_content_sha",
                       len(detect_duplicate_sources([f1, f4])), 1))

    # --- 批次指纹 ---
    cases.append(_case("fingerprint_order_invariant",
                       compute_batch_fingerprint([f1, f2]),
                       compute_batch_fingerprint([f2, f1])))
    cases.append(_case("fingerprint_changes",
                       compute_batch_fingerprint([f1, f2])
                       == compute_batch_fingerprint([f1, f4]), False))
    cases.append(_case("fingerprint_is_hex64",
                       bool(SHA256_RE.match(compute_batch_fingerprint([f1, f2]))),
                       True))

    # --- 清单守恒 ---
    cases.append(_case("conservation_equal",
                       check_manifest_conservation(
                           ["a", "b", "c"], ["a", "b", "c"])["ok"], True))
    cases.append(_case("conservation_missing",
                       check_manifest_conservation(
                           ["a", "b", "c"], ["a", "b"])["ok"], False))
    cases.append(_case("conservation_extra",
                       check_manifest_conservation(
                           ["a", "b"], ["a", "b", "c"])["ok"], False))
    cases.append(_case("conservation_dup_name",
                       check_manifest_conservation(
                           ["a", "a", "b"], ["a", "b", "c"])["ok"], False))

    # --- 数据字典逐字段与双向表头 ---
    known = {"t.csv"}
    good = DictionaryField("a", "float", "m", "numeric:0.0:5.0",
                           "NA", "t.csv", "某数值列")
    good2 = DictionaryField("b", "float", "m", "numeric:0.0:5.0",
                            "NA", "t.csv", "另一数值列")
    cases.append(_case("dict_field_valid",
                       len(validate_dictionary_field(good, known)), 0))
    cases.append(_case("dict_field_bad_dtype",
                       len(validate_dictionary_field(
                           DictionaryField("a", "unknown", "m",
                                           "numeric:0.0:5.0", "NA",
                                           "t.csv", "说明"), known)) >= 1, True))
    cases.append(_case("dict_field_bad_range",
                       len(validate_dictionary_field(
                           DictionaryField("a", "float", "m", "garbage",
                                           "NA", "t.csv", "说明"), known)) >= 1, True))
    cases.append(_case("dict_field_bad_name",
                       len(validate_dictionary_field(
                           DictionaryField("Bad Name", "float", "m",
                                           "numeric:0.0:5.0", "NA",
                                           "t.csv", "说明"), known)) >= 1, True))
    cases.append(_case("dict_field_bad_source",
                       len(validate_dictionary_field(
                           DictionaryField("a", "float", "m",
                                           "numeric:0.0:5.0", "NA",
                                           "missing.csv", "说明"), known)) >= 1, True))
    cases.append(_case("dict_duplicate_field",
                       len(validate_dictionary([good, good], known)) >= 1, True))
    cases.append(_case("header_consistent",
                       check_dictionary_header_consistency(
                           [good, good2], {"t.csv": ["a", "b"]})["ok"], True))
    cases.append(_case("header_missing_in_dict",
                       check_dictionary_header_consistency(
                           [good], {"t.csv": ["a", "b"]})["ok"], False))
    cases.append(_case("header_extra_in_dict",
                       check_dictionary_header_consistency(
                           [good, good2], {"t.csv": ["a"]})["ok"], False))

    # --- 取值范围逐值复核 ---
    vr_file = SourceFile(
        source_id="S", filename="t.csv", fmt="csv", source_uri="u",
        license_id="L1", collected_at="t", content="a,b\n1,2\n",
        expected_sha256=h_a, expected_size=8,
    )
    vr_bad_range = DictionaryField("a", "float", "", "numeric:0.0:0.5",
                                   "NA", "t.csv", "窄范围")
    cases.append(_case("value_ranges_ok",
                       len(check_value_ranges([vr_file], [good, good2])), 0))
    cases.append(_case("value_ranges_violation",
                       len(check_value_ranges([vr_file],
                                              [vr_bad_range, good2])), 1))

    # --- 许可引用完整性 ---
    lic = License("L1", "CC0-1.0", False, True)
    cases.append(_case("license_ok",
                       len(check_licenses([f1], [lic])), 0))
    cases.append(_case("license_missing",
                       len(check_licenses([f1], [])), 1))

    # --- 只读留存核验记录（纯计算） ---
    ig_ok = assess_integrity("a.csv", h_a, h_a, 10, 10, 0o444)
    ig_hash = assess_integrity("a.csv", h_a, h_b, 10, 10, 0o444)
    ig_size = assess_integrity("a.csv", h_a, h_a, 10, 11, 0o444)
    ig_mode = assess_integrity("a.csv", h_a, h_a, 10, 10, 0o644)
    cases.append(_case("integrity_sealed", ig_ok.sealed_ok, True))
    cases.append(_case("integrity_hash_match", ig_ok.hash_match, True))
    cases.append(_case("integrity_hash_mismatch", ig_hash.sealed_ok, False))
    cases.append(_case("integrity_size_mismatch", ig_size.sealed_ok, False))
    cases.append(_case("integrity_writable_not_sealed",
                       ig_mode.sealed_ok, False))

    # --- 目录型产物 _index.json 渲染 ---
    mini = CollectionBatch(
        batch_id="B", collected_at="t", collector="agent",
        protocol_ref="p", files=[f1, f2], dictionary=[good],
        licenses=[lic], data_origin="SYNTHETIC_SELFTEST",
        notice=NOTICE, synthetic=True,
    )
    ig1 = assess_integrity("a.csv", h_a, h_a, 10, 10, 0o444)
    ig2 = assess_integrity("b.csv", h_b, h_b, 10, 10, 0o444)
    index_payload = render_index_payload(mini, [ig1, ig2], "FP")
    cases.append(_case("index_file_count", index_payload["file_count"], 2))
    cases.append(_case("index_every_entry_has_sha",
                       all("sha256" in e and bool(SHA256_RE.match(e["sha256"]))
                           for e in index_payload["files"]), True))
    cases.append(_case("index_artifact_type",
                       index_payload["artifact_type"], "directory"))
    cases.append(_case("index_rel_matches_spec",
                       index_payload["artifact_rel"], RAW_DIR))

    # --- 自测结果结构 ---
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload(
                           [{"passed": True}, {"passed": True}])["passed"], 2))

    # --- dataclass JSON 往返一致 ---
    cases.append(_case("roundtrip_source_file",
                       SourceFile.from_dict(f1.to_dict()).to_dict()
                       == f1.to_dict(), True))
    cases.append(_case("roundtrip_dict_field",
                       DictionaryField.from_dict(good.to_dict()).to_dict()
                       == good.to_dict(), True))
    cases.append(_case("roundtrip_integrity",
                       IntegrityRecord.from_dict(ig_ok.to_dict()).to_dict()
                       == ig_ok.to_dict(), True))
    cases.append(_case("roundtrip_license",
                       License.from_dict(lic.to_dict()).to_dict()
                       == lic.to_dict(), True))
    cases.append(_case("roundtrip_violation",
                       Violation.from_dict(
                           Violation("p", "r").to_dict()).to_dict()
                       == Violation("p", "r").to_dict(), True))
    cases.append(_case("roundtrip_duplicate",
                       DuplicateFinding.from_dict(
                           DuplicateFinding("k", "v", ["a"]).to_dict()).to_dict()
                       == DuplicateFinding("k", "v", ["a"]).to_dict(), True))
    cases.append(_case("roundtrip_batch",
                       CollectionBatch.from_dict(mini.to_dict()).to_dict()
                       == mini.to_dict(), True))

    return cases


# ---------------------------------------------------------------------------
# 12. Step039：装载 → 分析 → 落盘封存 → 多格式产物 → 验收
# ---------------------------------------------------------------------------


class Step039(Step):
    """039 raw_data_collection：登记、只读封存、脚本分离、数据字典与守恒校验。"""

    SPEC_NUM = 39  # 与 steps_data.py 的 num=39 对应（审计按字面量校验）
    requires_human = False
    description = ("登记原始文件并只读封存，清洗脚本物理分离，"
                   "记录逐字段数据字典并做双向表头核对")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.batch: CollectionBatch | None = None
        self.integrity_records: list[IntegrityRecord] = []
        self.duplicates: list[DuplicateFinding] = []
        self.dict_issues: list[Violation] = []
        self.header_consistency: dict[str, Any] = {}
        self.conservation: dict[str, Any] = {}
        self.value_violations: list[Violation] = []
        self.license_issues: list[Violation] = []
        self.misplaced_scripts: list[Violation] = []
        self.fingerprint: str = ""
        self.upstream_ref: dict[str, Any] | None = None
        self.upstream_available: bool = False
        self.selftest_results: list[dict[str, Any]] = []
        self.raw_dir: Path | None = None
        self.clean_dir: Path | None = None
        self.written: list[Any] = []

    def _prepare_dirs(self) -> None:
        """准备原始数据目录与清洗脚本目录，并清理上一轮的派生文件。

        原始文件是只读封存的，覆盖前先恢复可写；清洗脚本目录不与原始目录重叠。
        """
        raw = self.store.resolve(RAW_DIR)
        clean = self.store.resolve(CLEAN_DIR)
        io.ensure_dir(raw)
        io.ensure_dir(clean)
        for path in sorted(raw.iterdir()):
            if path.is_file():
                os.chmod(path, WRITABLE_MODE)
                path.unlink()
        for path in sorted(clean.iterdir()):
            if path.is_file():
                path.unlink()
        self.raw_dir = raw
        self.clean_dir = clean

    def _load(self) -> None:
        self.batch = load_039_input(self.ctx)
        self.batch.config = dict(self.config)
        view = self.ctx.upstream(29, optional=True)
        if view is not None:
            upstream_files = view.files()
            digest = io.sha256_bytes(
                "".join(io.sha256_file(p) for p in upstream_files).encode("ascii")
            )
            self.upstream_available = True
            self.upstream_ref = {
                "step": 29,
                "available": True,
                "file_count": len(upstream_files),
                "combined_sha256": digest,
                "protocol_ref": self.batch.protocol_ref,
            }
        else:
            self.upstream_available = False
            self.upstream_ref = {
                "step": 29,
                "available": False,
                "file_count": 0,
                "combined_sha256": "",
                "reason": "上游数据计划产物不可用，本步不将其缺失视为失败",
            }

    def _analyze(self) -> None:
        assert self.batch is not None
        batch = self.batch
        known = batch.filenames()
        self.duplicates = detect_duplicate_sources(batch.files)
        self.dict_issues = validate_dictionary(batch.dictionary, known)
        self.header_consistency = check_dictionary_header_consistency(
            batch.dictionary, batch.csv_headers())
        self.value_violations = check_value_ranges(
            batch.files, batch.dictionary)
        self.license_issues = check_licenses(batch.files, batch.licenses)
        self.fingerprint = compute_batch_fingerprint(batch.files)

        blocking: list[str] = []
        if self.duplicates and self.config["duplicate_policy"] == "reject":
            blocking.append(f"重复来源 {len(self.duplicates)} 组")
        if self.dict_issues:
            blocking.append(f"数据字典问题 {len(self.dict_issues)} 条")
        if self.value_violations:
            blocking.append(f"取值越界 {len(self.value_violations)} 条")
        if self.config["strict_license"] and self.license_issues:
            blocking.append(f"许可引用问题 {len(self.license_issues)} 条")
        if not self.header_consistency.get("ok"):
            blocking.append("字典与表头双向不一致")
        if blocking:
            raise CollectionIntegrityError(
                "原始数据采集材料未通过约束校验，停止产出："
                + "；".join(blocking)
            )

    def _seal_raw_file(self, filename: str, payload: bytes) -> Path:
        """把原始字节原子写入原始数据目录，随后清除写位封存为只读。"""
        assert self.raw_dir is not None
        rel = f"{RAW_DIR}/{filename}"
        target = self.store.resolve(rel)
        if target.exists():
            os.chmod(target, WRITABLE_MODE)
        self.store.write_bytes(rel, payload)
        if self.config["read_only_enabled"]:
            os.chmod(target, READ_ONLY_MODE)
        return target

    def _verify_written_file(self, target: Path,
                             rec: SourceFile) -> IntegrityRecord:
        """写盘后重算 SHA-256、字节数与权限位，构造只读留存核验记录。"""
        observed_sha = io.sha256_file(target)
        observed_size = target.stat().st_size
        observed_mode = stat.S_IMODE(target.stat().st_mode)
        return assess_integrity(
            filename=rec.filename,
            expected_sha=rec.expected_sha256,
            observed_sha=observed_sha,
            expected_size=rec.expected_size,
            observed_size=observed_size,
            mode=observed_mode,
        )

    def _write(self) -> list[Any]:
        assert self.batch is not None
        assert self.raw_dir is not None
        assert self.clean_dir is not None
        batch = self.batch
        store = self.store
        written: list[Any] = []

        # 1) 原始文件原样落盘 + 只读封存 + 写盘后重算
        for rec in batch.files:
            payload = rec.content.encode("utf-8")
            target = self._seal_raw_file(rec.filename, payload)
            integrity = self._verify_written_file(target, rec)
            self.integrity_records.append(integrity)
            rec.read_only = integrity.no_write_bit
            rec.permission_mode = integrity.permission_mode
            rec.sealed = integrity.sealed_ok

        # 2) 程序化检测：原始数据目录内是否混入脚本
        excluded = frozenset({INDEX_NAME})
        on_disk_names = sorted(
            p.name for p in self.raw_dir.iterdir()
            if p.is_file() and p.name not in excluded
        )
        all_entries = relative_entries(self.raw_dir, exclude=excluded)
        self.misplaced_scripts = scan_for_misplaced_scripts(all_entries)

        # 3) 采集清单守恒：登记数 == 落盘文件数
        self.conservation = check_manifest_conservation(
            batch.filenames(), on_disk_names)

        # 4) 目录型主产物 _index.json（含每个文件 SHA-256）
        index_payload = render_index_payload(
            batch, self.integrity_records, self.fingerprint)
        written.append(store.write_json(f"{RAW_DIR}/{INDEX_NAME}",
                                        index_payload))

        # 5) 清洗脚本写到物理隔离的另一目录
        written.append(store.write_text(
            f"{CLEAN_DIR}/{CLEAN_SCRIPT_NAME}", render_cleaning_script()))
        written.append(store.write_text(
            f"{CLEAN_DIR}/{CLEAN_README_NAME}", render_cleaning_readme()))

        # 6) 多格式产物：JSON / CSV / JSONL / MD / TXT
        written.append(store.write_json(
            ART_REGISTER,
            render_register_payload(batch, self.upstream_ref, self.fingerprint)))
        written.append(store.write_csv(
            ART_DICT_CSV, render_dictionary_rows(batch.dictionary),
            fieldnames=list(DICT_COLUMNS)))
        written.append(store.write_jsonl(
            ART_INTEGRITY_JSONL,
            render_integrity_jsonl(self.integrity_records)))
        written.append(store.write_json(
            ART_DUP_JSON, render_duplicate_payload(self.duplicates)))
        written.append(store.write_json(
            ART_VERIFICATION, render_verification_payload(self)))
        self.selftest_results = self_test()
        written.append(store.write_json(
            ART_SELFTEST, render_self_test_payload(self.selftest_results)))
        written.append(store.write_text(
            ART_FINGERPRINT_TXT,
            render_fingerprint_text(self.fingerprint, batch)))

        # 7) 报告两遍渲染，保持报告内断言表与最终实际状态一致
        preview_checks = self._checks(report_text="")
        preview_report = render_collection_report(self, preview_checks)
        written.append(store.write_text(ART_REPORT_MD, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_collection_report(self, final_checks)
        store.write_text(ART_REPORT_MD, final_report)

        # 目录型主产物本身列入产物清单
        written.append(self.raw_dir)
        written.append(self.clean_dir)
        self.written = written
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._prepare_dirs()
        self._load()
        self._analyze()
        written = self._write()
        assert self.batch is not None
        batch = self.batch
        return self.ctx.result(
            artifacts=written,
            metrics={
                "file_count": len(batch.files),
                "csv_count": sum(1 for f in batch.files if f.fmt == "csv"),
                "dictionary_field_count": len(batch.dictionary),
                "license_count": len(batch.licenses),
                "readonly_sealed_count": sum(
                    1 for r in self.integrity_records if r.sealed_ok),
                "post_write_hash_matches": sum(
                    1 for r in self.integrity_records if r.hash_match),
                "duplicates_found": len(self.duplicates),
                "dictionary_issues": len(self.dict_issues),
                "header_consistent": bool(self.header_consistency.get("ok")),
                "value_violations": len(self.value_violations),
                "license_issues": len(self.license_issues),
                "misplaced_script_count": len(self.misplaced_scripts),
                "physical_separation": paths_are_separated(RAW_DIR, CLEAN_DIR),
                "manifest_conservation_ok": bool(self.conservation.get("ok")),
                "batch_fingerprint": self.fingerprint,
                "upstream_029_available": self.upstream_available,
                "upstream_029_files": (self.upstream_ref or {}).get(
                    "file_count", 0),
                "self_test_passed": sum(
                    1 for c in self.selftest_results if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": batch.data_origin,
            },
            note="原始文件按登记字节只读封存，清洗脚本物理分离，"
                 "数据字典逐字段登记并与表头双向核对；程序不改写原始内容、"
                 "不判定许可合规、不代写研究结论",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 039 的验收标准逐条转成基于产物内容与真实复算的断言。"""
        checks: list[Check] = []
        if self.batch is None:
            return [Check("batch_loaded", False, "采集批次未装载",
                          ART_REGISTER)]
        batch = self.batch
        if report_text is None:
            try:
                report_text = self.store.read_text(ART_REPORT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""

        index = self.store.read_json(f"{RAW_DIR}/{INDEX_NAME}")
        entries = index["files"]

        # 1) 只读封存：权限位 + 哈希 + 大小，全部基于落盘文件真实复算
        seal_ok = bool(entries)
        for entry in entries:
            path = self.store.resolve(f"{RAW_DIR}/{entry['name']}")
            if not path.is_file():
                seal_ok = False
                continue
            observed_mode = stat.S_IMODE(path.stat().st_mode)
            if not mode_has_no_write_bit(observed_mode):
                seal_ok = False
            if io.sha256_file(path) != entry["sha256"]:
                seal_ok = False
            if path.stat().st_size != entry["size_bytes"]:
                seal_ok = False
        checks.append(Check(
            "post_write_readonly_seal_and_hash",
            seal_ok,
            f"{len(entries)} 个原始文件权限位无写位且哈希/大小与索引一致",
            f"{RAW_DIR}/{INDEX_NAME}",
        ))

        hash_ok = bool(entries) and all(
            io.sha256_file(self.store.resolve(f"{RAW_DIR}/{e['name']}"))
            == e["sha256"] for e in entries
        )
        checks.append(Check(
            "post_write_sha256_recomputed", hash_ok,
            "写盘后重算 SHA-256 与登记期望值逐项一致",
            f"{RAW_DIR}/{INDEX_NAME}",
        ))
        size_ok = bool(entries) and all(
            self.store.resolve(f"{RAW_DIR}/{e['name']}").stat().st_size
            == e["size_bytes"] for e in entries
        )
        checks.append(Check(
            "post_write_size_recomputed", size_ok,
            "写盘后重算字节数与登记期望值逐项一致",
            ART_INTEGRITY_JSONL,
        ))

        # 2) 原始数据目录内不含任何脚本（程序化扫描）
        excluded = frozenset({INDEX_NAME})
        all_entries = relative_entries(self.store.resolve(RAW_DIR),
                                       exclude=excluded)
        script_scan = scan_for_misplaced_scripts(all_entries)
        checks.append(Check(
            "raw_dir_contains_no_script",
            bool(all_entries) and not script_scan,
            f"原始数据目录 {len(all_entries)} 个文件，脚本类违规 "
            f"{len(script_scan)} 个（含 .py 后缀检查）",
            ART_VERIFICATION,
        ))

        # 3) 清洗脚本与原始数据物理分离
        clean_script = self.store.resolve(
            f"{CLEAN_DIR}/{CLEAN_SCRIPT_NAME}")
        separated = (
            paths_are_separated(RAW_DIR, CLEAN_DIR)
            and clean_script.is_file()
        )
        checks.append(Check(
            "cleaning_scripts_physically_separated",
            separated,
            f"原始目录 {RAW_DIR} 与脚本目录 {CLEAN_DIR} 不重叠，"
            f"脚本文件 {clean_script.is_file()}",
            f"{CLEAN_DIR}/{CLEAN_SCRIPT_NAME}",
        ))

        # 4) 目录型产物：≥2 个真实文件 + _index.json（含每文件 SHA-256）
        index_path = self.store.resolve(f"{RAW_DIR}/{INDEX_NAME}")
        data_files = [
            p for p in self.store.resolve(RAW_DIR).iterdir()
            if p.is_file() and p.name != INDEX_NAME
        ]
        index_ok = (
            index["file_count"] == len(entries) == len(batch.files)
            and all(bool(SHA256_RE.match(e["sha256"])) for e in entries)
        )
        checks.append(Check(
            "index_lists_every_file_sha256", index_ok,
            f"索引列出 {len(entries)} 个文件且 SHA-256 均为 64 位十六进制",
            f"{RAW_DIR}/{INDEX_NAME}",
        ))
        checks.append(Check(
            "directory_artifact_min_two_files",
            len(data_files) >= int(self.config["raw_data_min_files"])
            and index_path.is_file(),
            f"目录型主产物含 {len(data_files)} 个真实数据文件 + _index.json",
            f"{RAW_DIR}/{INDEX_NAME}",
        ))

        # 5) 数据字典逐字段合法
        checks.append(Check(
            "dictionary_all_fields_valid",
            bool(batch.dictionary) and not self.dict_issues,
            f"数据字典 {len(batch.dictionary)} 字段，schema 问题 "
            f"{len(self.dict_issues)} 条",
            ART_DICT_CSV,
        ))
        dict_csv_rows = io.read_csv(self.store.resolve(ART_DICT_CSV))
        checks.append(Check(
            "dictionary_csv_row_count_matches",
            len(dict_csv_rows) == len(batch.dictionary),
            f"字典 CSV 行数 {len(dict_csv_rows)} 应等于字段数 "
            f"{len(batch.dictionary)}",
            ART_DICT_CSV,
        ))

        # 6) 字典字段与原始表头双向一致
        checks.append(Check(
            "dictionary_header_bidirectional",
            bool(self.header_consistency.get("ok")),
            "表头每列有字典定义、字典每字段出现在表头",
            ART_VERIFICATION,
        ))

        # 7) 采集清单守恒
        checks.append(Check(
            "collection_manifest_conservation",
            bool(self.conservation.get("ok")),
            f"登记 {self.conservation.get('registered', 0)} 个，"
            f"落盘 {self.conservation.get('on_disk', 0)} 个",
            ART_REGISTER,
        ))

        # 8) 重复来源与批次指纹
        checks.append(Check(
            "no_duplicate_sources", not self.duplicates,
            f"按来源标识/内容哈希/来源URI 检测重复，发现 "
            f"{len(self.duplicates)} 组",
            ART_DUP_JSON,
        ))
        recomputed = compute_batch_fingerprint(batch.files)
        fingerprint_ok = (
            bool(recomputed)
            and recomputed == self.fingerprint
            and recomputed == index["batch_fingerprint"]
        )
        checks.append(Check(
            "batch_fingerprint_reproducible", fingerprint_ok,
            "按文件溯源字段重算批次指纹与索引记录一致",
            ART_FINGERPRINT_TXT,
        ))

        # 9) 许可与取值范围
        checks.append(Check(
            "licenses_declared_for_all_files",
            not self.license_issues and bool(batch.licenses),
            f"许可表 {len(batch.licenses)} 条，引用问题 "
            f"{len(self.license_issues)} 条",
            ART_REGISTER,
        ))
        checks.append(Check(
            "values_within_dictionary_ranges",
            not self.value_violations,
            f"CSV 数据逐值复核，越界 {len(self.value_violations)} 条",
            ART_VERIFICATION,
        ))

        # 10) 内嵌自测与多格式产物
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 "
            f"{sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ART_SELFTEST,
        ))
        fmt_ok = all(self.store.exists(name) for name in (
            ART_REGISTER, ART_DICT_CSV, ART_INTEGRITY_JSONL,
            ART_REPORT_MD, ART_FINGERPRINT_TXT, ART_SELFTEST,
            ART_VERIFICATION, ART_DUP_JSON,
        ))
        checks.append(Check(
            "multi_format_artifacts_present", fmt_ok,
            "JSON/CSV/JSONL/MD/TXT 多格式产物齐全",
            ART_REGISTER,
        ))

        # 11) 报告与数据血缘
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and batch.data_origin in report_text,
            f"报告声明数据血缘 {batch.data_origin}",
            ART_REPORT_MD,
        ))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准，便于人工复核",
            ART_REPORT_MD,
        ))
        checks.append(Check(
            "report_lists_all_raw_files",
            bool(report_text)
            and all(f.filename in report_text for f in batch.files),
            "报告登记清单包含全部原始文件名",
            ART_REPORT_MD,
        ))
        checks.append(Check(
            "collection_batch_json_roundtrip",
            CollectionBatch.from_dict(batch.to_dict()).to_dict()
            == batch.to_dict(),
            "采集批次数据模型 JSON 往返一致",
            ART_REGISTER,
        ))
        checks.append(Check(
            "input_provenance_recorded",
            bool(self.ctx.data_origins),
            f"数据血缘 {len(self.ctx.data_origins)} 条",
            "_result.json",
        ))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step039


# ---------------------------------------------------------------------------
# 13. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 039 raw_data_collection：原始文件只读封存、"
                    "脚本分离、数据字典与清单守恒校验")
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
