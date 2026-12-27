# -*- coding: utf-8 -*-
"""步骤 053/100 · environment_snapshot（环境快照采集与同版本绑定）。

规格（唯一来源：项目根 steps_data.py 的 num=53 条目，本模块不复制假规格）：
    职责  : 记录依赖、版本、随机种子、硬件
    输入  : 052 运行环境
    输出  : 环境快照文件
    产物  : outputs/053_env_snapshot.json
    验收  : 快照含 Python/OS/关键依赖/种子/硬件；与结果文件同版本提交

本模块做的是一件真实、有限、可验证的软件工作：**把运行本步骤的解释器、
操作系统、硬件、已安装依赖、随机种子、研究相关环境变量、关键文件的
SHA-256 清单，真实采集并规范化为一份带内容指纹、带版本绑定、带双向一致性
校验、带程序化验收的结构化环境快照**。所有环境值都在运行时向系统探测，
代码中不写死任何版本号、平台串或硬件数字。

真实采集（全部运行时向系统询问，不是硬编码字符串）：
    * ``sys.version`` / ``sys.version_info`` / ``sys.implementation``
      （名称、版本命名元组、cache_tag、hexversion）；
    * ``platform.platform()`` / ``platform.system()`` / ``platform.release()``
      / ``platform.machine()`` / ``platform.processor()`` /
      ``platform.architecture()`` / ``platform.uname()``；
    * ``os.cpu_count()``（逻辑处理器数，可能为 None，如实记录）；
    * ``sys.byteorder``（字节序）、``sys.getfilesystemencoding()``
      （文件系统编码）、``sys.getdefaultencoding()``、
      ``struct.calcsize("P")``（指针位宽）；
    * 已安装关键模块的真实版本：先用 ``importlib.metadata.version`` 探测
      distribution 元数据，再用模块 ``__version__`` 兜底，两处都取不到
      时如实记为「未安装 / 可导入但未暴露版本」，绝不编造版本号；
    * 随机种子登记：主种子 + 分项种子 + 框架种子，全部来自输入声明；
    * 环境变量白名单中与研究相关的项（脱敏、截断后记值），密钥类只记
      存在与否，绝不写入值；对环境中其它疑似敏感键只统计数量不列名字；
    * 关键文件的 SHA-256 清单：对输入声明的代码/数据/配置/结果文件
      逐文件真实读盘、分块计算，并给出整份清单的 SHA-256 指纹；
    * 可选硬件信息：内存（Windows 用 ctypes.GlobalMemoryStatusEx，Unix 用
      os.sysconf）、磁盘（shutil.disk_usage），不可用字段如实标注
      ``available=False`` 与原因，不猜测数值。

「与结果文件同版本提交」的实现口径（双向一致性校验）：
    * 本快照用确定性公式 ``compute_snapshot_id(version_tag, primary_seed)``
      生成 ``snapshot_id``，并显式记录 ``version_tag``；
    * 输入声明一组「结果文件引用」，每条既带契约中的 ``declares_snapshot_id``
      与 ``declares_version_tag``，又指向一个真实存在的结果文件；
    * 程序真实读盘打开该结果文件，从中提取它引用的
      ``environment_snapshot_id`` / ``version_tag`` 字段；
    * 双向校验：快照侧（snapshot_id / version_tag）必须等于每条结果引用的
      契约声明，也必须等于结果文件内实际引用的字段；任何一侧缺失、为空或
      不相等，``bidirectional_consistent`` 即为 False，验收判为不合格。
    * 快照内容用规范化 JSON（排序键、紧凑分隔、Unicode 不转义）序列化后
      计算 SHA-256 指纹 ``content_sha256``；指纹对除采集时间与指纹字段本身
      之外的全部实质内容复算，可在验收阶段再次核验。

它明确不做、也绝不伪装做的事：
    * 不把「本地格式/一致性校验通过」谎称为「环境已第三方认证」；
    * 不代写任何研究结论、不臆造依赖版本、不把探测不到的包写成已安装；
    * 不把合成自检材料冒充真实科研证据：自检模式产物携带
      ``data_origin=SYNTHETIC_SELFTEST`` 与合成声明；
    * 不代替人工提交 Git / 打标签（那是 054 的职责）；本步只产出可被
      结果文件引用、可双向校验的快照 ID 与版本标签。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外只依赖标准库。文本规范化、SHA-256 分块内核、
规范化 JSON 与指纹、版本 ID 计算、模块版本探测、环境变量脱敏、硬件探测、
文件哈希清单、双向一致性校验、Markdown/CSV/JSONL/指纹文件渲染、确定性
自测，全部在本文件内联实现。可直接单跑：

    python 053_environment_snapshot/s053_environment_snapshot.py --self-test
    python 053_environment_snapshot/s053_environment_snapshot.py --list-tests
    python 053_environment_snapshot/s053_environment_snapshot.py --selftest
    python -m research_agent run 053 --selftest
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import math
import os
import platform
import posixpath
import re
import shutil
import struct
import sys
import unicodedata
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（053_environment_snapshot/），不是 Python 包。
# 加入项目根，使 `python 053_environment_snapshot/s053_...py --self-test`
# 独立运行时仍能导入 research_agent 框架。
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

STEP_NUM = 53
SLUG = "environment_snapshot"

# 主产物名必须等于 spec_of(53).artifact_rel。
ARTIFACT_JSON = "053_env_snapshot.json"
ARTIFACT_MD = "053_env_snapshot.md"
ARTIFACT_CSV = "053_env_snapshot.csv"
ARTIFACT_SHA256 = "053_env_snapshot.sha256"
ARTIFACT_FINGERPRINT_JSON = "053_env_snapshot.fingerprint.json"
ARTIFACT_DEPENDENCIES = "053_env_dependencies.jsonl"
ARTIFACT_SELFTEST = "053_self_test.json"
ARTIFACT_VERIFICATION = "053_verification.json"

INPUT_NAME = "053_input"

SCHEMA_VERSION = "1.0"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

SNAPSHOT_ID_PREFIX = "esnap-"
SNAPSHOT_ID_HEX_LEN = 24

DEFAULT_SNAPSHOT_ID_FIELD = "environment_snapshot_id"
DEFAULT_VERSION_TAG_FIELD = "version_tag"

# 方法学默认参数：均可被 ctx.config_value(key, default) 覆盖，也可被输入
# methodology 段覆盖；这里只放默认值，不放任何科研数据或结论。
DEFAULT_CHUNK_SIZE = 131072
DEFAULT_ENV_VALUE_MAX_CHARS = 256
DEFAULT_MIN_FILE_DIGESTS = 1
DEFAULT_MIN_RESULT_REFERENCES = 1
DEFAULT_UPSTREAM_STEP = 52

INSTALLED_STATUSES = ("installed", "importable_no_version", "not_installed")
FILE_ROLES = frozenset({"code", "data", "config", "result", "unspecified"})
ENV_CATEGORIES = frozenset({"research_whitelisted", "secret"})

# 模块名到 distribution 名的映射，仅影响 importlib.metadata 的查询键。
DIST_ALIASES: dict[str, str] = {
    "PyYAML": "PyYAML",
    "yaml": "PyYAML",
    "PIL": "Pillow",
    "cv2": "opencv-python",
    "dateutil": "python-dateutil",
    "sklearn": "scikit-learn",
}
# 模块名到 import 名的映射，仅影响 __version__ 兜底探测。
IMPORT_ALIASES: dict[str, str] = {
    "PyYAML": "yaml",
    "yaml": "yaml",
}

VERSION_TAG_PATTERN = re.compile(
    r"^v\d+\.\d+(?:\.\d+)?(?:-[A-Za-z0-9._-]+)?$")
HEX64_PATTERN = re.compile(r"^[0-9a-f]{64}$")
ENV_SECRET_HINT = re.compile(
    r"(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|PRIVATE|AUTH)", re.I)
CONTROL_OR_NONPRINTABLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

CSV_FIELDS = ("section", "key", "value", "detail")


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class InputSchemaError(MissingInputError):
    """053_input 结构不合规（缺字段、类型错误、声明不符）。"""


class VersionTagError(MissingInputError):
    """版本标签不符合约定格式。"""


class SeedRegistryError(MissingInputError):
    """随机种子登记不合规或无法解析为整数。"""


class VersionBindingError(MissingInputError):
    """结果文件引用声明缺失或不完整（按同版本提交要求，缺失即不合格）。"""


class FileDigestError(RuntimeError):
    """文件哈希清单构造时的程序错误（如路径越出项目根）。"""


class FingerprintError(RuntimeError):
    """规范化 JSON / SHA-256 指纹计算时的程序错误。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class ModuleVersion:
    """一个关键模块的真实版本探测结果。

    ``status`` 取值见 ``INSTALLED_STATUSES``：installed 表示拿到了真实版本
    号；importable_no_version 表示模块可导入但未暴露版本（不编造版本号）；
    not_installed 表示元数据与导入都失败（如实记为未安装）。
    """

    name: str
    version: str = ""
    installed: bool = False
    status: str = "not_installed"
    source: str = "not_found"
    distribution: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "installed": bool(self.installed),
            "status": self.status,
            "source": self.source,
            "distribution": self.distribution,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ModuleVersion":
        return cls(
            name=str(payload.get("name", "")),
            version=str(payload.get("version", "")),
            installed=bool(payload.get("installed", False)),
            status=str(payload.get("status", "not_installed")),
            source=str(payload.get("source", "not_found")),
            distribution=str(payload.get("distribution", "")),
            note=str(payload.get("note", "")),
        )

    @property
    def status_label(self) -> str:
        if self.status == "installed":
            return "已安装"
        if self.status == "importable_no_version":
            return "可导入但未暴露版本"
        return "未安装"


@dataclass
class FileDigest:
    """一个关键文件的真实 SHA-256 记录。

    文件不存在或读取失败时 ``exists=False`` 且 ``error`` 写明原因，
    ``sha256`` 保持为空，绝不填充一个看起来像哈希值的占位串。
    """

    path: str
    role: str = "unspecified"
    sha256: str = ""
    size_bytes: int = 0
    exists: bool = False
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "role": self.role,
            "sha256": self.sha256,
            "size_bytes": int(self.size_bytes),
            "exists": bool(self.exists),
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FileDigest":
        return cls(
            path=str(payload.get("path", "")),
            role=str(payload.get("role", "unspecified")),
            sha256=str(payload.get("sha256", "")),
            size_bytes=int(payload.get("size_bytes", 0) or 0),
            exists=bool(payload.get("exists", False)),
            error=str(payload.get("error", "")),
        )

    @property
    def is_verified(self) -> bool:
        return bool(self.exists and HEX64_PATTERN.fullmatch(self.sha256))


@dataclass
class SeedRecord:
    """一条随机种子登记（名称、整数值、来源声明）。"""

    name: str
    value: int
    source: str = "declared_by_researcher"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": int(self.value),
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SeedRecord":
        return cls(
            name=str(payload.get("name", "")),
            value=int(payload.get("value", 0) or 0),
            source=str(payload.get("source", "")),
        )


@dataclass
class ResultReference:
    """一条结果文件引用声明及其双向校验状态。

    ``declares_*`` 是输入契约侧声明；``extracted_*`` 是从结果文件真实读盘
    提取到的引用；二者都必须与快照的 snapshot_id / version_tag 相等。
    """

    path: str
    declares_snapshot_id: str = ""
    declares_version_tag: str = ""
    snapshot_id_field: str = DEFAULT_SNAPSHOT_ID_FIELD
    version_tag_field: str = DEFAULT_VERSION_TAG_FIELD
    artifact_role: str = "result"
    file_sha256: str = ""
    file_present: bool = False
    extracted_snapshot_id: str | None = None
    extracted_version_tag: str | None = None
    consistent: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "declares_snapshot_id": self.declares_snapshot_id,
            "declares_version_tag": self.declares_version_tag,
            "snapshot_id_field": self.snapshot_id_field,
            "version_tag_field": self.version_tag_field,
            "artifact_role": self.artifact_role,
            "file_sha256": self.file_sha256,
            "file_present": bool(self.file_present),
            "extracted_snapshot_id": self.extracted_snapshot_id,
            "extracted_version_tag": self.extracted_version_tag,
            "consistent": bool(self.consistent),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResultReference":
        sid = payload.get("extracted_snapshot_id")
        tag = payload.get("extracted_version_tag")
        return cls(
            path=str(payload.get("path", "")),
            declares_snapshot_id=str(payload.get("declares_snapshot_id", "")),
            declares_version_tag=str(payload.get("declares_version_tag", "")),
            snapshot_id_field=str(payload.get("snapshot_id_field",
                                             DEFAULT_SNAPSHOT_ID_FIELD)),
            version_tag_field=str(payload.get("version_tag_field",
                                             DEFAULT_VERSION_TAG_FIELD)),
            artifact_role=str(payload.get("artifact_role", "result")),
            file_sha256=str(payload.get("file_sha256", "")),
            file_present=bool(payload.get("file_present", False)),
            extracted_snapshot_id=(str(sid) if isinstance(sid, str) else None),
            extracted_version_tag=(str(tag) if isinstance(tag, str) else None),
            consistent=bool(payload.get("consistent", False)),
        )


@dataclass
class VersionBinding:
    """快照 ID / 版本标签与结果文件引用的绑定及双向一致性结论。"""

    snapshot_id: str
    version_tag: str
    primary_seed: int = 0
    result_references: list[ResultReference] = field(default_factory=list)
    bidirectional_consistent: bool = False
    direction_snapshot_to_result: str = ""
    direction_result_to_snapshot: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "version_tag": self.version_tag,
            "primary_seed": int(self.primary_seed),
            "result_references": [r.to_dict() for r in self.result_references],
            "bidirectional_consistent": bool(self.bidirectional_consistent),
            "direction_snapshot_to_result": self.direction_snapshot_to_result,
            "direction_result_to_snapshot": self.direction_result_to_snapshot,
            "reference_count": len(self.result_references),
            "consistent_count": sum(1 for r in self.result_references
                                    if r.consistent),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VersionBinding":
        raw_refs = payload.get("result_references", [])
        refs: list[ResultReference] = []
        if isinstance(raw_refs, list):
            for item in raw_refs:
                if isinstance(item, Mapping):
                    refs.append(ResultReference.from_dict(item))
        return cls(
            snapshot_id=str(payload.get("snapshot_id", "")),
            version_tag=str(payload.get("version_tag", "")),
            primary_seed=int(payload.get("primary_seed", 0) or 0),
            result_references=refs,
            bidirectional_consistent=bool(
                payload.get("bidirectional_consistent", False)),
            direction_snapshot_to_result=str(
                payload.get("direction_snapshot_to_result", "")),
            direction_result_to_snapshot=str(
                payload.get("direction_result_to_snapshot", "")),
        )

    @property
    def reference_count(self) -> int:
        return len(self.result_references)


@dataclass
class EnvironmentSnapshot:
    """顶层环境快照：聚合全部真实采集段与版本绑定。

    ``canonical_payload()`` 给出参与内容指纹计算的实质内容（不含采集时间
    与指纹字段本身），``to_dict()`` 在其之上附加 ``generated_at`` 与
    ``content_sha256`` 作为主产物落盘结构。
    """

    snapshot_id: str = ""
    version_tag: str = ""
    schema_version: str = SCHEMA_VERSION
    python_runtime: dict[str, Any] = field(default_factory=dict)
    os_runtime: dict[str, Any] = field(default_factory=dict)
    hardware: dict[str, Any] = field(default_factory=dict)
    dependencies: dict[str, Any] = field(default_factory=dict)
    seeds: dict[str, Any] = field(default_factory=dict)
    environment_variables: dict[str, Any] = field(default_factory=dict)
    file_digests: list[FileDigest] = field(default_factory=list)
    file_manifest_sha256: str = ""
    version_binding: VersionBinding | None = None
    data_origin: str = ""
    notice: str = ""
    sources_available: dict[str, Any] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)
    generated_at: str = ""
    content_sha256: str = ""

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "snapshot_id": self.snapshot_id,
            "version_tag": self.version_tag,
            "version_binding": (self.version_binding.to_dict()
                                if self.version_binding is not None else None),
            "python_runtime": dict(self.python_runtime),
            "os_runtime": dict(self.os_runtime),
            "hardware": dict(self.hardware),
            "dependencies": dict(self.dependencies),
            "seeds": dict(self.seeds),
            "environment_variables": dict(self.environment_variables),
            "file_digests": [d.to_dict() for d in self.file_digests],
            "file_manifest_sha256": self.file_manifest_sha256,
            "data_origin": self.data_origin,
            "notice": self.notice,
            "sources_available": dict(self.sources_available),
            "config": dict(self.config),
        }

    def to_dict(self) -> dict[str, Any]:
        payload = self.canonical_payload()
        payload["generated_at"] = self.generated_at
        payload["content_sha256"] = self.content_sha256
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EnvironmentSnapshot":
        raw_digests = payload.get("file_digests", [])
        digests: list[FileDigest] = []
        if isinstance(raw_digests, list):
            for item in raw_digests:
                if isinstance(item, Mapping):
                    digests.append(FileDigest.from_dict(item))
        binding_raw = payload.get("version_binding")
        binding = (VersionBinding.from_dict(binding_raw)
                   if isinstance(binding_raw, Mapping) else None)
        return cls(
            snapshot_id=str(payload.get("snapshot_id", "")),
            version_tag=str(payload.get("version_tag", "")),
            schema_version=str(payload.get("schema_version", SCHEMA_VERSION)),
            python_runtime=dict(payload.get("python_runtime", {}) or {}),
            os_runtime=dict(payload.get("os_runtime", {}) or {}),
            hardware=dict(payload.get("hardware", {}) or {}),
            dependencies=dict(payload.get("dependencies", {}) or {}),
            seeds=dict(payload.get("seeds", {}) or {}),
            environment_variables=dict(
                payload.get("environment_variables", {}) or {}),
            file_digests=digests,
            file_manifest_sha256=str(payload.get("file_manifest_sha256", "")),
            version_binding=binding,
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            sources_available=dict(payload.get("sources_available", {}) or {}),
            config=dict(payload.get("config", {}) or {}),
            generated_at=str(payload.get("generated_at", "")),
            content_sha256=str(payload.get("content_sha256", "")),
        )


# ---------------------------------------------------------------------------
# 3. 基础工具：文本规范化、路径解析、SHA-256 内核、规范化 JSON 与指纹
# ---------------------------------------------------------------------------


def normalize_text(text: str) -> str:
    """NFKC 规范化 + 合并空白 + 去首尾空白，用于键名/标签的稳定化。"""
    folded = unicodedata.normalize("NFKC", str(text))
    return re.sub(r"\s+", " ", folded).strip()


def normalize_rel_path(rel: str) -> str:
    """把相对路径统一成 POSIX 形式并解析 ``.`` / ``..`` 段。

    先统一分隔符，再用 posixpath.normpath 折叠当前目录与上级目录段，
    使清单里记录的路径与真实解析到的路径保持同一种规范形式。
    """
    return posixpath.normpath(str(rel).replace("\\", "/"))


def resolve_project_path(root: Path, rel: str) -> Path:
    """把相对路径解析为项目根内的绝对路径；越界直接抛程序错误。"""
    root_resolved = Path(root).resolve()
    candidate = (root_resolved / str(rel)).resolve()
    if not candidate.is_relative_to(root_resolved):
        raise FileDigestError(f"文件哈希路径越出项目根：{rel!r}")
    return candidate


def sha256_of_stream(stream: Any, *, chunk_size: int = DEFAULT_CHUNK_SIZE) -> str:
    """对任何具备 ``read(n)`` 的二进制流分块计算 SHA-256。

    分块读取使大文件哈希与一次性读入内存得到完全相同的结果，且内存占用
    与文件大小无关；本函数不关心流来自磁盘还是内存，便于确定性自测。
    """
    digest = hashlib.sha256()
    size = max(1, int(chunk_size))
    for chunk in iter(lambda: stream.read(size), b""):
        if not isinstance(chunk, (bytes, bytearray)):
            raise FingerprintError("二进制流 read() 必须返回 bytes")
        digest.update(chunk)
    return digest.hexdigest()


def sha256_hex_bytes(data: bytes) -> str:
    """对一段内存字节计算 SHA-256（走同一个分块内核）。"""
    return sha256_of_stream(BytesIO(bytes(data)))


def sha256_hex_file(path: Path) -> str:
    """对磁盘文件真实读盘、分块计算 SHA-256。"""
    with Path(path).open("rb") as handle:
        return sha256_of_stream(handle)


def _json_fallback(value: Any) -> Any:
    """规范化 JSON 的类型兜底：集合排序、字节转 hex、路径转字符串。"""
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    if isinstance(value, PurePosixPath):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    raise TypeError(f"不可规范化为 JSON 的类型: {type(value).__name__}")


def canonical_json(obj: Any) -> str:
    """确定性规范化 JSON：排序键、紧凑分隔、Unicode 不转义。

    相同语义的对象无论字典插入顺序如何都得到逐字节相同的字符串，因此
    可以作为内容指纹与双向校验的稳定输入。
    """
    try:
        return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), default=_json_fallback)
    except (TypeError, ValueError) as exc:
        raise FingerprintError(f"规范化 JSON 失败：{exc}") from exc


def content_fingerprint(payload: Mapping[str, Any]) -> str:
    """对规范化后的快照内容计算 SHA-256 指纹。"""
    return hashlib.sha256(canonical_json(dict(payload)).encode("utf-8")).hexdigest()


def _probe_field(label: str, fn: Any) -> Any:
    """安全采集单个系统字段；探测失败时如实返回带原因的结构而非猜测值。"""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"{label}:{type(exc).__name__}"}


# ---------------------------------------------------------------------------
# 4. 版本 ID 计算、标签/种子校验
# ---------------------------------------------------------------------------


def compute_snapshot_id(version_tag: str, primary_seed: int,
                        step_num: int = STEP_NUM) -> str:
    """由版本标签、主种子、步骤号确定性推导快照 ID。

    公式只包含输入完全可控的三个量，因此结果文件可以在提交前预知并
    声明自己引用的快照 ID；程序在运行时用同一公式重算，用于双向一致性
    校验。该 ID 是版本标识，不含环境内容；环境内容的指纹另由
    ``content_fingerprint`` 基于全部采集段给出。
    """
    material = "|".join([
        "environment_snapshot",
        str(int(step_num)),
        normalize_text(version_tag),
        str(int(primary_seed)),
    ])
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return SNAPSHOT_ID_PREFIX + digest[:SNAPSHOT_ID_HEX_LEN]


def validate_version_tag(tag: str) -> bool:
    """校验版本标签是否形如 v0.1 / v1.2.3 / v0.1-experiment。"""
    return bool(VERSION_TAG_PATTERN.match(normalize_text(tag)))


def coerce_seed(value: Any, *, where: str) -> int:
    """把种子值规整为整数；布尔值与不可解析值一律拒绝。"""
    if isinstance(value, bool):
        raise SeedRegistryError(f"{where} 不能是布尔值")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise SeedRegistryError(f"{where} 无法解析为整数：{value!r}") from exc


def register_seeds(raw: Mapping[str, Any], *, source: str) -> list[SeedRecord]:
    """把输入声明的分项种子登记为按名称排序的确定性记录列表。"""
    if not isinstance(raw, Mapping) or not raw:
        raise SeedRegistryError("random_seeds 必须是非空对象")
    records: list[SeedRecord] = []
    for name in sorted(raw, key=lambda x: str(x)):
        value = coerce_seed(raw[name], where=f"random_seeds.{name}")
        records.append(SeedRecord(name=str(name), value=value, source=str(source)))
    return records


def distribution_name(module: str) -> str:
    """模块名到 distribution 名的映射（仅影响元数据查询键）。"""
    return DIST_ALIASES.get(module, module)


def import_module_name(module: str) -> str:
    """模块名到 import 名的映射（仅影响 __version__ 兜底探测）。"""
    return IMPORT_ALIASES.get(module, module)


def classify_env_key(key: str, whitelist: Sequence[str],
                     secrets: Sequence[str]) -> str:
    """环境键分类：密钥名单优先于研究白名单，其余归为未登记。

    分类大小写不敏感，以适配 Windows 上大小写不敏感的环境变量语义。
    """
    upper = str(key).upper()
    secret_set = {str(s).upper() for s in secrets}
    whitelist_set = {str(w).upper() for w in whitelist}
    if upper in secret_set:
        return "secret"
    if upper in whitelist_set:
        return "research_whitelisted"
    return "unlisted"


def sanitize_env_value(raw: str, max_chars: int) -> str:
    """环境变量值脱敏：替换控制字符、合并换行，超长如实截断并标记。"""
    cleaned = CONTROL_OR_NONPRINTABLE.sub(" ", str(raw))
    cleaned = cleaned.replace("\r", " ").replace("\n", " ")
    limit = max(1, int(max_chars))
    if len(cleaned) > limit:
        return cleaned[:limit] + "…(truncated)"
    return cleaned


# ---------------------------------------------------------------------------
# 5. 真实环境采集：Python / OS / 依赖 / 环境变量 / 硬件
# ---------------------------------------------------------------------------


def collect_python_runtime() -> dict[str, Any]:
    """采集解释器运行时信息，全部来自 sys / platform 的真实询问。"""
    impl = sys.implementation
    info = sys.version_info
    impl_version = impl.version
    return {
        "version": sys.version,
        "version_info": {
            "major": int(info.major),
            "minor": int(info.minor),
            "micro": int(info.micro),
            "releaselevel": str(info.releaselevel),
            "serial": int(info.serial),
        },
        "implementation_name": str(impl.name),
        "implementation_version": {
            "major": int(impl_version[0]),
            "minor": int(impl_version[1]),
            "micro": int(impl_version[2]),
            "releaselevel": str(impl_version[3]),
            "serial": int(impl_version[4]),
        },
        "implementation_cache_tag": str(impl.cache_tag),
        "implementation_hexversion": int(getattr(impl, "hexversion", 0) or 0),
        "executable": str(sys.executable),
        "byteorder": str(sys.byteorder),
        "filesystem_encoding": str(sys.getfilesystemencoding()),
        "default_encoding": str(sys.getdefaultencoding()),
        "stdout_encoding": _probe_field(
            "stdout_encoding",
            lambda: (sys.stdout.encoding if getattr(sys, "stdout", None)
                     is not None else None)),
        "maxsize_bits": int(struct.calcsize("P") * 8),
        "maxsize": int(sys.maxsize),
        "api_version": int(sys.api_version),
        "python_implementation": str(platform.python_implementation()),
        "python_compiler": _probe_field(
            "python_compiler", lambda: str(platform.python_compiler())),
        "collection_note": "以上字段在运行时向 sys / platform 真实询问，未在代码内写死",
    }


def collect_os_runtime() -> dict[str, Any]:
    """采集操作系统与 CPU 信息，全部来自 platform / os 的真实询问。"""
    return {
        "platform": str(platform.platform()),
        "platform_aliased": _probe_field(
            "platform_aliased", lambda: str(platform.platform(aliased=True))),
        "system": str(platform.system()),
        "release": str(platform.release()),
        "version": str(platform.version()),
        "machine": str(platform.machine()),
        "processor": str(platform.processor()),
        "architecture": _probe_field(
            "architecture", lambda: list(platform.architecture())),
        "node": _probe_field("node", lambda: str(platform.node())),
        "uname": _probe_field(
            "uname", lambda: [str(x) for x in platform.uname()]),
        "os_name": str(os.name),
        "cpu_count": os.cpu_count(),
        "cpu_count_note": "os.cpu_count() 为逻辑处理器数；返回 None 时如实保留空值",
        "collection_note": "以上字段在运行时向 platform / os 真实询问，未在代码内写死",
    }


def probe_stdlib_modules(names: Sequence[str]) -> dict[str, bool]:
    """用 importlib.util.find_spec 真实检测标准库模块是否可定位。"""
    result: dict[str, bool] = {}
    for name in names:
        key = str(name)
        try:
            result[key] = importlib.util.find_spec(key) is not None
        except (ImportError, ValueError, AttributeError, ModuleNotFoundError):
            result[key] = False
    return result


def _probe_module_attr_fallback(name: str, dist: str, reason: str) -> ModuleVersion:
    """元数据探测失败后，尝试导入模块读取 __version__；仍失败则如实记未安装。"""
    import_name = import_module_name(name)
    try:
        module = importlib.import_module(import_name)
    except Exception as exc:  # noqa: BLE001
        return ModuleVersion(
            name=name, installed=False, status="not_installed",
            source="not_found", distribution=dist,
            note=f"{reason};import_error:{type(exc).__name__}")
    attr = getattr(module, "__version__", None)
    if isinstance(attr, str) and attr.strip():
        return ModuleVersion(
            name=name, version=normalize_text(attr), installed=True,
            status="installed", source="module.__version__",
            distribution=dist, note=reason)
    return ModuleVersion(
        name=name, installed=True, status="importable_no_version",
        source="import_ok", distribution=dist,
        note=f"{reason};no_version_attribute")


def probe_one_module(name: str) -> ModuleVersion:
    """探测单个关键模块的真实版本：metadata 优先，__version__ 兜底。"""
    dist = distribution_name(name)
    try:
        version = importlib.metadata.version(dist)
    except importlib.metadata.PackageNotFoundError:
        return _probe_module_attr_fallback(name, dist, "metadata_not_found")
    except Exception as exc:  # noqa: BLE001
        return _probe_module_attr_fallback(
            name, dist, f"metadata_error:{type(exc).__name__}")
    text = normalize_text(str(version))
    if not text:
        return _probe_module_attr_fallback(name, dist, "metadata_empty")
    return ModuleVersion(
        name=name, version=text, installed=True, status="installed",
        source="importlib.metadata", distribution=dist, note="")


def collect_dependencies(key_modules: Sequence[str],
                         stdlib_names: Sequence[str]) -> dict[str, Any]:
    """汇总关键模块版本与标准库可用性统计。"""
    versions = [probe_one_module(str(n)) for n in key_modules]
    installed = sum(1 for v in versions if v.status == "installed")
    no_version = sum(1 for v in versions
                     if v.status == "importable_no_version")
    not_installed = sum(1 for v in versions if v.status == "not_installed")
    return {
        "key_modules": [v.to_dict() for v in versions],
        "installed_count": installed,
        "importable_no_version_count": no_version,
        "not_installed_count": not_installed,
        "stdlib_modules": probe_stdlib_modules(stdlib_names),
        "probe_method": "importlib.metadata.version then module.__version__",
        "version_source_note": "版本号来自运行时探测；探测不到不编造，如实标记状态",
        "status_enum": list(INSTALLED_STATUSES),
    }


def collect_env_vars(whitelist: Sequence[str], secret_names: Sequence[str],
                     environ: Mapping[str, str], *,
                     max_chars: int = DEFAULT_ENV_VALUE_MAX_CHARS) -> dict[str, Any]:
    """只采集白名单研究相关项的值；密钥类只记存在与否，绝不写入值。"""
    wl_keys = [str(w) for w in whitelist]
    sec_keys = [str(s) for s in secret_names]
    lookup = {str(k).upper(): str(k) for k in environ}
    wl_upper = {w.upper() for w in wl_keys}
    sec_upper = {s.upper() for s in sec_keys}
    records: list[dict[str, Any]] = []
    for declared in wl_keys:
        category = classify_env_key(declared, wl_keys, sec_keys)
        actual = lookup.get(declared.upper())
        if category == "secret":
            records.append({
                "key": declared, "category": "secret",
                "present": actual is not None, "value": None,
                "disclosure": "existence_only",
            })
        elif actual is None:
            records.append({
                "key": declared, "category": "research_whitelisted",
                "present": False, "value": None,
            })
        else:
            records.append({
                "key": declared, "category": "research_whitelisted",
                "present": True,
                "value": sanitize_env_value(str(environ[actual]), max_chars),
            })
    for declared in sec_keys:
        actual = lookup.get(declared.upper())
        records.append({
            "key": declared, "category": "secret",
            "present": actual is not None, "value": None,
            "disclosure": "existence_only",
        })
    auto_sensitive = sum(
        1 for k in environ
        if ENV_SECRET_HINT.search(str(k))
        and str(k).upper() not in wl_upper
        and str(k).upper() not in sec_upper
    )
    disclosed = sum(1 for r in records
                    if r["category"] == "research_whitelisted" and r["present"])
    secrets_present = sum(1 for r in records
                          if r["category"] == "secret" and r["present"])
    value_leak = any(r["category"] == "secret" and r["value"] is not None
                     for r in records)
    return {
        "records": records,
        "whitelist_size": len(wl_keys),
        "secret_size": len(sec_keys),
        "total_environ_keys": len(environ),
        "disclosed_value_count": disclosed,
        "secret_present_count": secrets_present,
        "auto_sensitive_key_count": auto_sensitive,
        "secret_value_disclosed": value_leak,
        "policy": "仅采集白名单研究相关项的值；密钥类只记存在与否，绝不写入值",
        "value_max_chars": int(max_chars),
    }


def _parse_memory_status(total_bytes: int, avail_bytes: int,
                         method: str) -> dict[str, Any]:
    """把系统内存探测结果整理为统一结构（纯函数，便于确定性自测）。"""
    total = int(total_bytes)
    avail = int(avail_bytes)
    return {
        "available": True,
        "total_bytes": total,
        "available_bytes": avail,
        "used_bytes": total - avail,
        "method": method,
    }


def probe_memory() -> dict[str, Any]:
    """用标准库探测物理内存；Windows 用 ctypes，Unix 用 os.sysconf。"""
    if os.name == "nt":
        try:
            class _MemStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = _MemStatus()
            status.dwLength = ctypes.sizeof(_MemStatus)
            ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(
                ctypes.byref(status))
            if ok:
                return _parse_memory_status(
                    int(status.ullTotalPhys), int(status.ullAvailPhys),
                    "ctypes.GlobalMemoryStatusEx")
            return {"available": False, "method": "ctypes.GlobalMemoryStatusEx",
                    "reason": "api_returned_zero"}
        except Exception as exc:  # noqa: BLE001
            return {"available": False, "method": "ctypes.GlobalMemoryStatusEx",
                    "reason": type(exc).__name__}
    if hasattr(os, "sysconf"):
        try:
            page = int(os.sysconf("SC_PAGE_SIZE"))
            pages = int(os.sysconf("SC_PHYS_PAGES"))
            total = page * pages
            avail = None
            if "SC_AVPHYS_PAGES" in os.sysconf_names:
                avail = page * int(os.sysconf("SC_AVPHYS_PAGES"))
            if avail is None:
                return {"available": True, "total_bytes": total,
                        "available_bytes": None, "used_bytes": None,
                        "method": "os.sysconf"}
            return _parse_memory_status(total, avail, "os.sysconf")
        except (ValueError, OSError, AttributeError, KeyError) as exc:
            return {"available": False, "method": "os.sysconf",
                    "reason": type(exc).__name__}
    return {"available": False, "method": "none",
            "reason": "unsupported_platform"}


def _summarize_disk(total: int, used: int, free: int, *, path: str,
                    method: str) -> dict[str, Any]:
    """把磁盘用量整理为统一结构并计算使用率（纯函数，便于确定性自测）。"""
    t, u, f = int(total), int(used), int(free)
    ratio = (u / t) if t > 0 else 0.0
    return {
        "available": True,
        "path": str(path),
        "total_bytes": t,
        "used_bytes": u,
        "free_bytes": f,
        "used_ratio": round(ratio, 6),
        "method": method,
    }


def probe_disk(path: Path) -> dict[str, Any]:
    """用 shutil.disk_usage 真实探测磁盘；失败如实记录原因。"""
    try:
        usage = shutil.disk_usage(str(path))
        return _summarize_disk(int(usage.total), int(usage.used),
                               int(usage.free), path=str(path),
                               method="shutil.disk_usage")
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "path": str(path),
                "method": "shutil.disk_usage", "reason": type(exc).__name__}


def collect_hardware(root: Path) -> dict[str, Any]:
    """汇总 CPU / 内存 / 磁盘 / 字节序 / 位宽，全部标准库探测。"""
    return {
        "cpu_count": os.cpu_count(),
        "memory": probe_memory(),
        "disk": probe_disk(Path(root)),
        "byteorder": str(sys.byteorder),
        "pointer_bits": int(struct.calcsize("P") * 8),
        "collection_policy": "仅用标准库探测；不可用字段如实标注 available=False 与原因",
    }


# ---------------------------------------------------------------------------
# 6. 文件哈希清单、结果引用装载与双向一致性校验
# ---------------------------------------------------------------------------


def build_file_digest(root: Path, rel: str, role: str) -> FileDigest:
    """对单个声明文件真实读盘计算 SHA-256；缺失/失败如实标注。"""
    normalized = normalize_rel_path(rel)
    normalized_role = str(role) if str(role) in FILE_ROLES else "unspecified"
    path = resolve_project_path(root, normalized)
    if not path.is_file():
        return FileDigest(path=normalized, role=normalized_role,
                          exists=False, error="file_not_found")
    try:
        digest = sha256_hex_file(path)
        size = int(path.stat().st_size)
        return FileDigest(path=normalized, role=normalized_role,
                          sha256=digest, size_bytes=size, exists=True)
    except OSError as exc:
        return FileDigest(path=normalized, role=normalized_role,
                          exists=False, error=f"read_error:{type(exc).__name__}")


def build_hash_manifest(root: Path,
                        entries: Sequence[Any]) -> list[FileDigest]:
    """按输入声明逐文件构造哈希清单，并按路径排序保证确定性。"""
    digests: list[FileDigest] = []
    for entry in entries:
        if isinstance(entry, Mapping):
            rel = str(entry.get("path", ""))
            role = str(entry.get("role", "unspecified"))
        else:
            rel = str(entry)
            role = "unspecified"
        if not rel:
            raise InputSchemaError("files_to_hash 中存在空的 path")
        digests.append(build_file_digest(root, rel, role))
    digests.sort(key=lambda d: d.path)
    return digests


def hash_manifest_fingerprint(digests: Sequence[FileDigest]) -> str:
    """对整份文件哈希清单计算派生 SHA-256（仅纳入成功读取的文件）。

    先按路径排序再拼接，使指纹与清单传入顺序无关，便于独立复算。
    """
    ordered = sorted((d for d in digests if d.is_verified),
                     key=lambda d: d.path)
    lines = [f"{d.path}:{d.sha256}\n" for d in ordered]
    return hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()


def build_result_reference(raw: Mapping[str, Any]) -> ResultReference:
    """把输入里的结果引用声明转成数据模型；缺 path 即视为不合格输入。"""
    if not isinstance(raw, Mapping):
        raise VersionBindingError("结果引用声明必须是对象")
    path = str(raw.get("path", "")).strip()
    if not path:
        raise VersionBindingError("结果引用声明缺 path（同版本提交要求不可缺失）")
    return ResultReference(
        path=normalize_rel_path(path),
        declares_snapshot_id=str(raw.get("declares_snapshot_id", "") or ""),
        declares_version_tag=str(raw.get("declares_version_tag", "") or ""),
        snapshot_id_field=str(raw.get("snapshot_id_field",
                                     DEFAULT_SNAPSHOT_ID_FIELD)
                              or DEFAULT_SNAPSHOT_ID_FIELD),
        version_tag_field=str(raw.get("version_tag_field",
                                     DEFAULT_VERSION_TAG_FIELD)
                              or DEFAULT_VERSION_TAG_FIELD),
        artifact_role=str(raw.get("artifact_role", "result") or "result"),
    )


def load_result_reference(root: Path, ref: ResultReference) -> ResultReference:
    """真实读盘打开结果文件，提取它引用的快照 ID / 版本标签。

    结果文件不存在、不是合法 JSON 或缺字段时，相应 extracted 字段保持
    None，双向一致性校验会据此判定不合格（缺失即判不合格）。
    """
    path = resolve_project_path(root, ref.path)
    if not path.is_file():
        ref.file_present = False
        ref.file_sha256 = ""
        ref.extracted_snapshot_id = None
        ref.extracted_version_tag = None
        return ref
    ref.file_present = True
    try:
        ref.file_sha256 = sha256_hex_file(path)
    except OSError:
        ref.file_sha256 = ""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        payload = {}
    if isinstance(payload, Mapping):
        sid = payload.get(ref.snapshot_id_field)
        tag = payload.get(ref.version_tag_field)
        ref.extracted_snapshot_id = (
            str(sid) if isinstance(sid, str) and sid.strip() else None)
        ref.extracted_version_tag = (
            str(tag) if isinstance(tag, str) and tag.strip() else None)
    return ref


def verify_bidirectional(snapshot_id: str, version_tag: str,
                         refs: Sequence[ResultReference]) -> bool:
    """双向一致性校验：结果引用的快照 ID 必须等于本快照 ID，缺失即不合格。

    每条引用需同时满足四个条件：
      * 契约声明的 snapshot_id 非空且等于本快照 ID（快照 -> 结果方向）；
      * 契约声明的 version_tag 非空且等于本快照版本标签；
      * 结果文件内提取的 snapshot_id 非空且等于本快照 ID（结果 -> 快照方向）；
      * 结果文件内提取的 version_tag 非空且等于本快照版本标签。
    """
    if not refs:
        return False
    all_ok = True
    for ref in refs:
        declared_id_ok = (bool(ref.declares_snapshot_id)
                          and ref.declares_snapshot_id == snapshot_id)
        declared_tag_ok = (bool(ref.declares_version_tag)
                           and ref.declares_version_tag == version_tag)
        extracted_id_ok = (bool(ref.file_present)
                           and bool(ref.extracted_snapshot_id)
                           and ref.extracted_snapshot_id == snapshot_id)
        extracted_tag_ok = (bool(ref.file_present)
                            and bool(ref.extracted_version_tag)
                            and ref.extracted_version_tag == version_tag)
        ref.consistent = (declared_id_ok and declared_tag_ok
                          and extracted_id_ok and extracted_tag_ok)
        all_ok = all_ok and ref.consistent
    return bool(all_ok)


def build_version_binding(snapshot_id: str, version_tag: str,
                          primary_seed: int,
                          refs: Sequence[ResultReference]) -> VersionBinding:
    """组装版本绑定并给出双向一致性结论。"""
    consistent = verify_bidirectional(snapshot_id, version_tag, refs)
    return VersionBinding(
        snapshot_id=snapshot_id,
        version_tag=version_tag,
        primary_seed=int(primary_seed),
        result_references=list(refs),
        bidirectional_consistent=consistent,
        direction_snapshot_to_result=(
            "每条结果引用契约声明的快照 ID / 版本标签必须等于本快照"),
        direction_result_to_snapshot=(
            "每个结果文件内引用的快照 ID / 版本标签必须等于本快照"),
    )


def collect_upstream_availability(ctx: Any, step_num: int) -> dict[str, Any]:
    """可选读取上游运行环境产物；缺失不作失败，但如实记录可用性。"""
    try:
        view = ctx.upstream(int(step_num), optional=True)
    except (ValueError, KeyError) as exc:
        return {"step": int(step_num), "available": False,
                "reason": f"invalid_upstream:{type(exc).__name__}"}
    if view is None:
        return {"step": int(step_num), "available": False,
                "reason": "upstream_artifact_absent"}
    try:
        files = view.files()
    except Exception as exc:  # noqa: BLE001
        return {"step": int(step_num), "available": True,
                "file_count": 0, "reason": f"enumerate_error:{type(exc).__name__}"}
    return {"step": int(step_num), "available": True,
            "file_count": len(files),
            "paths": [str(p) for p in files[:20]]}


# ---------------------------------------------------------------------------
# 7. 输入装载、schema 校验与方法学参数
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """用 require_input 真实装载 053_input.json；缺文件由框架阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise InputSchemaError("053_input 必须是 JSON 对象")
    return dict(payload)


def validate_input(payload: Mapping[str, Any]) -> dict[str, Any]:
    """校验输入结构；只做字段与类型检查，不改动任何输入数据。"""
    required = ("version_tag", "primary_seed", "random_seeds",
                "files_to_hash", "result_references")
    missing = [k for k in required if k not in payload]
    if missing:
        raise InputSchemaError(f"053_input 缺字段：{missing}")
    if bool(payload.get("synthetic", False)):
        notice = normalize_text(str(payload.get("notice", "")))
        if notice != normalize_text(SELFTEST_NOTICE):
            raise InputSchemaError("自检材料的 notice 声明与规定不一致")
    tag = str(payload.get("version_tag", ""))
    if not validate_version_tag(tag):
        raise VersionTagError(f"版本标签不符合约定格式：{tag!r}")
    coerce_seed(payload.get("primary_seed"), where="primary_seed")
    seeds = payload.get("random_seeds")
    if not isinstance(seeds, Mapping) or not seeds:
        raise SeedRegistryError("random_seeds 必须是非空对象")
    for name, value in seeds.items():
        coerce_seed(value, where=f"random_seeds.{name}")
    files = payload.get("files_to_hash")
    if not isinstance(files, (list, tuple)) or not files:
        raise InputSchemaError("files_to_hash 必须是非空列表")
    refs = payload.get("result_references")
    if not isinstance(refs, (list, tuple)) or not refs:
        raise VersionBindingError("result_references 缺失即判不合格")
    return dict(payload)


def effective_config(ctx: Any, payload: Mapping[str, Any]) -> dict[str, Any]:
    """方法学参数：框架 config_value 覆盖默认值，输入 methodology 再覆盖。"""
    defaults: dict[str, Any] = {
        "chunk_size_bytes": DEFAULT_CHUNK_SIZE,
        "env_value_max_chars": DEFAULT_ENV_VALUE_MAX_CHARS,
        "min_file_digests": DEFAULT_MIN_FILE_DIGESTS,
        "min_result_references": DEFAULT_MIN_RESULT_REFERENCES,
        "upstream_step": DEFAULT_UPSTREAM_STEP,
    }
    cfg: dict[str, Any] = {
        key: ctx.config_value(key, value) for key, value in defaults.items()
    }
    overrides = payload.get("methodology", {})
    if isinstance(overrides, Mapping):
        for key in defaults:
            if key in overrides:
                cfg[key] = overrides[key]
    for key in ("chunk_size_bytes", "env_value_max_chars",
                "min_file_digests", "min_result_references", "upstream_step"):
        cfg[key] = int(cfg[key])
    cfg["chunk_size_bytes"] = max(1, cfg["chunk_size_bytes"])
    cfg["env_value_max_chars"] = max(1, cfg["env_value_max_chars"])
    return cfg


# ---------------------------------------------------------------------------
# 8. 多格式渲染：主产物 JSON / Markdown 报告 / CSV / 指纹文件 / JSONL
# ---------------------------------------------------------------------------


def _md_value(value: Any) -> str:
    """把任意采集值转成可放进 Markdown 表格单元的字符串。"""
    if isinstance(value, (dict, list, tuple)):
        return canonical_json(value).replace("|", "\\|")
    if value is None:
        return ""
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(snap: EnvironmentSnapshot,
                    upstream_info: Mapping[str, Any]) -> str:
    """人类可读报告：逐段表格呈现真实采集内容，不生成任何研究结论。"""
    lines: list[str] = []
    lines.append(f"# 步骤 053/100 · 环境快照（{snap.snapshot_id}）")
    lines.append("")
    lines.append(f"- 版本标签：`{snap.version_tag}`")
    lines.append(f"- 快照 ID：`{snap.snapshot_id}`")
    lines.append(f"- 规范化内容 SHA-256：`{snap.content_sha256}`")
    lines.append(f"- 文件清单 SHA-256：`{snap.file_manifest_sha256}`")
    lines.append(f"- 采集时间(UTC)：`{snap.generated_at}`")
    lines.append(f"- 数据来源：`{snap.data_origin}`")
    lines.append(f"- 声明：`{snap.notice}`")
    lines.append("")
    lines.append("## 1. 验收标准（来自 steps_data.py）")
    lines.append("")
    lines.append(spec_of(STEP_NUM).acceptance)
    lines.append("")
    lines.append("## 2. Python 运行时")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [[k, _md_value(v)] for k, v in sorted(snap.python_runtime.items())]))
    lines.append("## 3. 操作系统（OS）与 CPU")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [[k, _md_value(v)] for k, v in sorted(snap.os_runtime.items())]))
    lines.append("## 4. 硬件（内存 / 磁盘）")
    lines.append("")
    hw_rows: list[list[Any]] = []
    for key, value in sorted(snap.hardware.items()):
        if isinstance(value, dict):
            for sub_key, sub_value in sorted(value.items()):
                hw_rows.append([f"{key}.{sub_key}", _md_value(sub_value)])
        else:
            hw_rows.append([key, _md_value(value)])
    lines.append(io.markdown_table(["字段", "值"], hw_rows))
    lines.append("## 5. 关键依赖（真实版本探测）")
    lines.append("")
    dep_rows = []
    for module in snap.dependencies.get("key_modules", []):
        dep_rows.append([
            module.get("name", ""),
            module.get("version", "") or "（无版本号）",
            module.get("status", ""),
            module.get("source", ""),
            module.get("distribution", ""),
        ])
    lines.append(io.markdown_table(
        ["模块", "版本", "状态", "来源", "distribution"], dep_rows))
    lines.append(f"标准库可定位情况："
                 f"{_md_value(snap.dependencies.get('stdlib_modules', {}))}")
    lines.append("")
    lines.append("## 6. 随机种子登记")
    lines.append("")
    seed_rows = [[s.get("name", ""), s.get("value", ""), s.get("source", "")]
                 for s in snap.seeds.get("registered", [])]
    seed_rows.append(["primary_seed", snap.seeds.get("primary_seed", ""),
                      snap.seeds.get("seed_source", "")])
    seed_rows.append(["framework_seed", snap.seeds.get("framework_seed", ""),
                      "research_agent.core.DEFAULT_CONFIG"])
    lines.append(io.markdown_table(["种子名", "值", "来源"], seed_rows))
    lines.append("## 7. 环境变量（白名单记值，密钥类只记存在）")
    lines.append("")
    env_rows = []
    for record in snap.environment_variables.get("records", []):
        value = record.get("value")
        if value is None:
            shown = "<existence_only>" if record.get("category") == "secret" \
                else "<absent>"
        else:
            shown = value
        env_rows.append([
            record.get("key", ""), record.get("category", ""),
            bool(record.get("present", False)), shown,
        ])
    lines.append(io.markdown_table(
        ["键", "分类", "存在", "值"], env_rows))
    lines.append("## 8. 关键文件 SHA-256 清单")
    lines.append("")
    digest_rows = [[d.path, d.role, d.sha256 or "（文件缺失）",
                    d.size_bytes, bool(d.exists)]
                   for d in snap.file_digests]
    lines.append(io.markdown_table(
        ["路径", "角色", "SHA-256", "字节", "存在"], digest_rows))
    lines.append("## 9. 版本绑定与双向一致性")
    lines.append("")
    binding = snap.version_binding
    if binding is not None:
        lines.append(io.markdown_table(
            ["字段", "值"],
            [["snapshot_id", binding.snapshot_id],
             ["version_tag", binding.version_tag],
             ["primary_seed", binding.primary_seed],
             ["bidirectional_consistent", binding.bidirectional_consistent],
             ["reference_count", binding.reference_count],
             ["direction_snapshot_to_result",
              binding.direction_snapshot_to_result],
             ["direction_result_to_snapshot",
              binding.direction_result_to_snapshot]]))
        lines.append("")
        ref_rows = []
        for ref in binding.result_references:
            ref_rows.append([
                ref.path, ref.declares_snapshot_id,
                ref.extracted_snapshot_id or "（缺失）",
                ref.declares_version_tag,
                ref.extracted_version_tag or "（缺失）",
                bool(ref.file_present), bool(ref.consistent),
            ])
        lines.append(io.markdown_table(
            ["结果文件", "契约快照ID", "文件内快照ID", "契约标签",
             "文件内标签", "文件存在", "一致"], ref_rows))
    lines.append("")
    lines.append("## 10. 上游可用性与口径说明")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [[k, _md_value(v)] for k, v in sorted(upstream_info.items())]))
    lines.append("")
    lines.append("- 「与结果文件同版本提交」以双向一致性校验落实：结果引用的"
                 "快照 ID 必须等于本快照 ID，缺失即判不合格。")
    lines.append("- 依赖版本探测不到时如实标记状态，不编造版本号；标识符格式"
                 "或本地一致性通过不等于第三方认证。")
    lines.append("- 自检（selftest）模式使用明确标注 SYNTHETIC 的合成材料，"
                 "产物不是科研证据；真实模式要求研究者录入输入材料。")
    return "\n".join(lines) + "\n"


def _csv_value(value: Any) -> Any:
    """把采集值转成适合 CSV 单元的标量或紧凑字符串。"""
    if isinstance(value, (dict, list, tuple)):
        return canonical_json(value)
    if value is None:
        return ""
    return value


def render_csv_rows(snap: EnvironmentSnapshot) -> list[dict[str, Any]]:
    """把全部采集段压平成 (section, key, value, detail) 的 CSV 行。"""
    rows: list[dict[str, Any]] = []

    def add(section: str, key: Any, value: Any, detail: str = "") -> None:
        rows.append({"section": section, "key": str(key),
                     "value": _csv_value(value), "detail": str(detail)})

    for key, value in sorted(snap.python_runtime.items()):
        add("python_runtime", key, value)
    for key, value in sorted(snap.os_runtime.items()):
        add("os_runtime", key, value)
    for key, value in sorted(snap.hardware.items()):
        if isinstance(value, dict):
            for sub_key, sub_value in sorted(value.items()):
                add("hardware", f"{key}.{sub_key}", sub_value)
        else:
            add("hardware", key, value)
    for module in snap.dependencies.get("key_modules", []):
        add("dependency", module.get("name", ""),
            module.get("version", "") or module.get("status", ""),
            f"status={module.get('status','')};source={module.get('source','')}")
    for name, present in sorted(
            snap.dependencies.get("stdlib_modules", {}).items()):
        add("stdlib", name, present)
    for seed in snap.seeds.get("registered", []):
        add("seed", seed.get("name", ""), seed.get("value", ""),
            f"source={seed.get('source','')}")
    add("seed", "primary_seed", snap.seeds.get("primary_seed", ""))
    add("seed", "framework_seed", snap.seeds.get("framework_seed", ""))
    for record in snap.environment_variables.get("records", []):
        value = record.get("value")
        if value is None:
            shown = "<existence_only>" if record.get("category") == "secret" \
                else "<absent>"
        else:
            shown = value
        add("environment_variable", record.get("key", ""), shown,
            f"present={record.get('present', False)};"
            f"category={record.get('category','')}")
    for digest in snap.file_digests:
        add("file_digest", digest.path, digest.sha256,
            f"role={digest.role};size={digest.size_bytes};"
            f"exists={digest.exists}")
    if snap.version_binding is not None:
        for ref in snap.version_binding.result_references:
            add("result_reference", ref.path,
                ref.extracted_snapshot_id or "<missing>",
                f"consistent={ref.consistent};"
                f"file_sha256={ref.file_sha256}")
        add("version_binding", "bidirectional_consistent",
            snap.version_binding.bidirectional_consistent)
    add("version_binding", "snapshot_id", snap.snapshot_id)
    add("version_binding", "version_tag", snap.version_tag)
    add("fingerprint", "content_sha256", snap.content_sha256)
    add("fingerprint", "file_manifest_sha256", snap.file_manifest_sha256)
    return rows


def render_fingerprint_text(snap: EnvironmentSnapshot) -> str:
    """纯文本指纹文件，首行形如 sha256sum，可被逐行解析复核。"""
    lines = [
        f"{snap.content_sha256}  {ARTIFACT_JSON}",
        f"{snap.file_manifest_sha256}  {ARTIFACT_JSON}#file_digests",
        f"snapshot_id={snap.snapshot_id}",
        f"version_tag={snap.version_tag}",
        f"algorithm=sha256_of_canonical_json",
    ]
    return "\n".join(lines) + "\n"


def render_fingerprint_obj(snap: EnvironmentSnapshot) -> dict[str, Any]:
    """结构化指纹对象，说明指纹算法与作用域。"""
    return {
        "algorithm": "sha256",
        "canonical_json": True,
        "primary_artifact": ARTIFACT_JSON,
        "content_sha256": snap.content_sha256,
        "file_manifest_sha256": snap.file_manifest_sha256,
        "snapshot_id": snap.snapshot_id,
        "version_tag": snap.version_tag,
        "fingerprint_scope": (
            "canonical_payload_excluding_generated_at_and_content_sha256"),
        "canonical_json_rule": "sort_keys=True,separators=(',',':'),ensure_ascii=False",
    }


def render_dependency_rows(snap: EnvironmentSnapshot) -> list[dict[str, Any]]:
    """依赖明细 JSONL 行：关键模块 + 标准库可定位情况。"""
    rows: list[dict[str, Any]] = []
    for module in snap.dependencies.get("key_modules", []):
        rows.append({
            "type": "module",
            "name": module.get("name", ""),
            "version": module.get("version", ""),
            "status": module.get("status", ""),
            "source": module.get("source", ""),
            "snapshot_id": snap.snapshot_id,
        })
    for name, present in sorted(
            snap.dependencies.get("stdlib_modules", {}).items()):
        rows.append({
            "type": "stdlib", "name": name, "present": bool(present),
            "snapshot_id": snap.snapshot_id,
        })
    return rows


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """自测记录产物：逐条用例 + 通过统计。"""
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": [dict(c) for c in cases],
    }


def render_verification_payload(snap: EnvironmentSnapshot,
                                upstream_info: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """核验记录产物：双向一致性规则、采集口径、上游可用性、自测摘要。"""
    binding = snap.version_binding
    return {
        "generated_at": io.utc_now_iso(),
        "snapshot_id": snap.snapshot_id,
        "version_tag": snap.version_tag,
        "content_sha256": snap.content_sha256,
        "file_manifest_sha256": snap.file_manifest_sha256,
        "bidirectional_consistent": (binding.bidirectional_consistent
                                     if binding is not None else False),
        "result_references": ([r.to_dict() for r in binding.result_references]
                              if binding is not None else []),
        "bidirectional_rule": (
            "结果引用的快照 ID 必须等于本快照 ID；缺失即判不合格"),
        "collection_policy": {
            "python_os": "运行时向 sys / platform / os 真实询问",
            "dependencies": "importlib.metadata 优先，__version__ 兜底，探测不到不编造",
            "seeds": "来自输入声明 + 框架种子",
            "files": "对声明文件逐文件真实读盘分块计算 SHA-256",
            "environment": "白名单记脱敏值，密钥类只记存在与否",
            "hardware": "标准库探测，不可用如实标注 available=False 与原因",
        },
        "upstream_availability": dict(upstream_info),
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "self_test_summary": {
            "total": len(cases),
            "passed": sum(1 for c in cases if c.get("passed")),
        },
    }


# ---------------------------------------------------------------------------
# 9. 确定性内嵌自测（不依赖任何外部文件或网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测用例；数值型可给容差，其余做精确相等比较。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(call: Any, exc_type: type[BaseException]) -> bool:
    """断言某调用抛出指定异常类型；抛别的异常或都不抛都算失败。"""
    try:
        call()
    except exc_type:
        return True
    except Exception:  # noqa: BLE001
        return False
    return False


def self_test() -> list[dict[str, Any]]:
    """≥40 条确定性用例，覆盖本模块全部关键函数与数据模型往返。

    所有材料都在函数内以内存对象构造；不读项目文件、不联网、不写磁盘，
    因此对执行环境无依赖，可在任意 cwd 重复运行。
    """
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))

    # 快照 ID 与版本标签
    cases.append(_case("snapshot_id_known_value",
                       compute_snapshot_id("v0.1-experiment", 20261115, 53),
                       "esnap-febc65ba5f0af5964de516fe"))
    cases.append(_case("snapshot_id_deterministic",
                       compute_snapshot_id("v1.0", 7, 53),
                       compute_snapshot_id("v1.0", 7, 53)))
    cases.append(_case("snapshot_id_changes_with_seed",
                       compute_snapshot_id("v1.0", 7, 53)
                       != compute_snapshot_id("v1.0", 8, 53), True))
    cases.append(_case("snapshot_id_changes_with_tag",
                       compute_snapshot_id("v1.0", 7, 53)
                       != compute_snapshot_id("v2.0", 7, 53), True))
    cases.append(_case("snapshot_id_prefix",
                       compute_snapshot_id("v1.0", 1, 53).startswith(SNAPSHOT_ID_PREFIX),
                       True))
    cases.append(_case("snapshot_id_hex_length",
                       len(compute_snapshot_id("v1.0", 1, 53))
                       - len(SNAPSHOT_ID_PREFIX), SNAPSHOT_ID_HEX_LEN))
    cases.append(_case("version_tag_good", validate_version_tag("v0.1-experiment"), True))
    cases.append(_case("version_tag_patch", validate_version_tag("v1.2.3"), True))
    cases.append(_case("version_tag_bad", validate_version_tag("1.0"), False))
    cases.append(_case("version_tag_bad_suffix", validate_version_tag("v1.0 bad tag"), False))

    # 文本与路径规范化
    cases.append(_case("normalize_whitespace", normalize_text("  a   b \t c "),
                       "a b c"))
    cases.append(_case("normalize_nfkc_fullwidth",
                       normalize_text("ＡＢＣ"), "ABC"))
    cases.append(_case("normalize_rel_backslash",
                       normalize_rel_path("research_agent\\core.py"),
                       "research_agent/core.py"))
    cases.append(_case("normalize_rel_dot",
                       normalize_rel_path("./a/../b/c.py"), "b/c.py"))

    # 规范化 JSON 与指纹
    cases.append(_case("canonical_json_sorted_keys",
                       canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'))
    cases.append(_case("canonical_json_compact",
                       "," in canonical_json({"a": 1, "b": 2})
                       and ": " not in canonical_json({"a": 1, "b": 2}), True))
    cases.append(_case("canonical_json_unicode",
                       canonical_json({"k": "中"}), '{"k":"中"}'))
    cases.append(_case("content_fingerprint_known",
                       content_fingerprint({"a": 1}),
                       hashlib.sha256(b'{"a":1}').hexdigest()))
    cases.append(_case("content_fingerprint_key_order_free",
                       content_fingerprint({"a": 1, "b": 2}),
                       content_fingerprint({"b": 2, "a": 1})))
    cases.append(_case("content_fingerprint_changes",
                       content_fingerprint({"a": 1})
                       != content_fingerprint({"a": 2}), True))

    # SHA-256 分块内核
    cases.append(_case("sha256_abc_known", sha256_hex_bytes(b"abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_empty_known", sha256_hex_bytes(b""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    big = b"a" * 200000
    cases.append(_case("sha256_stream_chunked", sha256_of_stream(BytesIO(big)),
                       hashlib.sha256(big).hexdigest()))
    cases.append(_case("sha256_stream_matches_hashlib",
                       sha256_of_stream(BytesIO(big), chunk_size=7),
                       hashlib.sha256(big).hexdigest()))
    cases.append(_case("sha256_bytes_vs_hashlib",
                       sha256_hex_bytes(b"hello world"),
                       hashlib.sha256(b"hello world").hexdigest()))

    # 标签/种子
    cases.append(_case("coerce_seed_int", coerce_seed(42, where="t"), 42))
    cases.append(_case("coerce_seed_str", coerce_seed("42", where="t"), 42))
    cases.append(_case("coerce_seed_bool_raises",
                       _expect_raises(lambda: coerce_seed(True, where="t"),
                                      SeedRegistryError), True))
    cases.append(_case("coerce_seed_bad_raises",
                       _expect_raises(lambda: coerce_seed("nope", where="t"),
                                      SeedRegistryError), True))
    seeds = register_seeds({"numpy": 42, "global": 7, "dataloader": 1},
                           source="self_test")
    cases.append(_case("register_seeds_count", len(seeds), 3))
    cases.append(_case("register_seeds_sorted",
                       [s.name for s in seeds],
                       ["dataloader", "global", "numpy"]))
    cases.append(_case("register_seeds_values",
                       [s.value for s in seeds], [1, 7, 42]))
    cases.append(_case("register_seeds_empty_raises",
                       _expect_raises(lambda: register_seeds({}, source="t"),
                                      SeedRegistryError), True))

    # 模块名映射与环境键分类
    cases.append(_case("distribution_alias_yaml", distribution_name("yaml"), "PyYAML"))
    cases.append(_case("distribution_alias_cv2", distribution_name("cv2"),
                       "opencv-python"))
    cases.append(_case("distribution_passthrough", distribution_name("numpy"), "numpy"))
    cases.append(_case("import_alias_yaml", import_module_name("PyYAML"), "yaml"))
    cases.append(_case("env_classify_whitelisted",
                       classify_env_key("PYTHONHASHSEED", ["PYTHONHASHSEED"], ["API_KEY"]),
                       "research_whitelisted"))
    cases.append(_case("env_classify_secret",
                       classify_env_key("api_key", ["PYTHONHASHSEED"], ["API_KEY"]),
                       "secret"))
    cases.append(_case("env_classify_unlisted",
                       classify_env_key("SOMETHING", ["PYTHONHASHSEED"], ["API_KEY"]),
                       "unlisted"))
    cases.append(_case("env_classify_secret_wins",
                       classify_env_key("API_KEY", ["API_KEY"], ["API_KEY"]),
                       "secret"))

    # 环境变量脱敏
    cases.append(_case("sanitize_control_chars",
                       sanitize_env_value("a\x01b\x7fc", 256), "a b c"))
    cases.append(_case("sanitize_newlines",
                       sanitize_env_value("a\nb\rc", 256), "a b c"))
    cases.append(_case("sanitize_no_truncation",
                       sanitize_env_value("short", 256), "short"))
    truncated = sanitize_env_value("x" * 50, 10)
    cases.append(_case("sanitize_truncated_flag", truncated.endswith("…(truncated)"), True))
    cases.append(_case("sanitize_truncated_length",
                       len(truncated), 10 + len("…(truncated)")))

    # 环境变量采集（注入内存字典，不读真实 os.environ）
    injected = {"PYTHONHASHSEED": "0", "OMP_NUM_THREADS": "4",
                "OPENAI_API_KEY": "supersecret", "SomeOtherKey": "1"}
    env = collect_env_vars(["PYTHONHASHSEED", "OMP_NUM_THREADS", "TZ"],
                           ["OPENAI_API_KEY", "HF_TOKEN"], injected, max_chars=32)
    env_by_key = {r["key"]: r for r in env["records"]}
    cases.append(_case("env_whitelist_value", env_by_key["PYTHONHASHSEED"]["value"], "0"))
    cases.append(_case("env_whitelist_present", env_by_key["OMP_NUM_THREADS"]["present"], True))
    cases.append(_case("env_whitelist_absent", env_by_key["TZ"]["present"], False))
    cases.append(_case("env_whitelist_absent_value", env_by_key["TZ"]["value"], None))
    cases.append(_case("env_secret_value_hidden", env_by_key["OPENAI_API_KEY"]["value"], None))
    cases.append(_case("env_secret_present", env_by_key["OPENAI_API_KEY"]["present"], True))
    cases.append(_case("env_secret_absent", env_by_key["HF_TOKEN"]["present"], False))
    cases.append(_case("env_secret_no_disclosure", env["secret_value_disclosed"], False))
    cases.append(_case("env_disclosed_count", env["disclosed_value_count"], 2))
    cases.append(_case("env_secret_present_count", env["secret_present_count"], 1))
    cases.append(_case("env_total_keys", env["total_environ_keys"], 4))
    cases.append(_case("env_auto_sensitive_count", env["auto_sensitive_key_count"], 1))
    cases.append(_case("env_no_secret_leak_in_values",
                       all("supersecret" not in str(r.get("value", ""))
                           for r in env["records"]), True))
    cases.append(_case("env_categories_only_whitelisted",
                       all(r["category"] in ENV_CATEGORIES for r in env["records"]),
                       True))

    # 标准库探测（纯内存，find_spec 不触发外部文件）
    std = probe_stdlib_modules(["sys", "json", "definitely_not_a_module_xyz"])
    cases.append(_case("stdlib_sys_present", std.get("sys"), True))
    cases.append(_case("stdlib_json_present", std.get("json"), True))
    cases.append(_case("stdlib_unknown_absent",
                       std.get("definitely_not_a_module_xyz"), False))

    # 磁盘 / 内存纯函数
    disk = _summarize_disk(100, 25, 75, path="/x", method="shutil.disk_usage")
    cases.append(_case("disk_used_ratio", disk["used_ratio"], 0.25))
    cases.append(_case("disk_available", disk["available"], True))
    cases.append(_case("disk_conservation",
                       disk["used_bytes"] + disk["free_bytes"], disk["total_bytes"]))
    cases.append(_case("disk_zero_total_ratio",
                       _summarize_disk(0, 0, 0, path="/x", method="t")["used_ratio"],
                       0.0))
    mem = _parse_memory_status(1000, 400, "t")
    cases.append(_case("memory_used_bytes", mem["used_bytes"], 600))
    cases.append(_case("memory_available", mem["available"], True))
    cases.append(_case("memory_method", mem["method"], "t"))

    # 探测字段安全封装
    cases.append(_case("probe_field_normal",
                       _probe_field("t", lambda: 5), 5))
    probe_bad = _probe_field("t", lambda: 1 / 0)
    cases.append(_case("probe_field_error_available", probe_bad.get("available"), False))
    cases.append(_case("probe_field_error_type",
                       "ZeroDivisionError" in probe_bad.get("error", ""), True))

    # 数据模型 JSON 往返一致
    m = ModuleVersion(name="numpy", version="1.0", installed=True,
                      status="installed", source="importlib.metadata")
    cases.append(_case("roundtrip_module_version",
                       ModuleVersion.from_dict(m.to_dict()).to_dict(), m.to_dict()))
    d = FileDigest(path="a.py", role="code", sha256="a" * 64,
                   size_bytes=12, exists=True)
    cases.append(_case("roundtrip_file_digest",
                       FileDigest.from_dict(d.to_dict()).to_dict(), d.to_dict()))
    cases.append(_case("file_digest_is_verified", d.is_verified, True))
    s = SeedRecord(name="global", value=7, source="declared")
    cases.append(_case("roundtrip_seed_record",
                       SeedRecord.from_dict(s.to_dict()).to_dict(), s.to_dict()))
    r = ResultReference(path="r.json", declares_snapshot_id="esnap-1",
                        declares_version_tag="v1.0",
                        extracted_snapshot_id=None,
                        extracted_version_tag="v1.0",
                        file_present=True, consistent=True)
    cases.append(_case("roundtrip_result_reference",
                       ResultReference.from_dict(r.to_dict()).to_dict(), r.to_dict()))
    vb = VersionBinding(snapshot_id="esnap-1", version_tag="v1.0",
                        primary_seed=7, result_references=[r],
                        bidirectional_consistent=True)
    cases.append(_case("roundtrip_version_binding",
                       VersionBinding.from_dict(vb.to_dict()).to_dict(), vb.to_dict()))
    cases.append(_case("version_binding_reference_count", vb.reference_count, 1))

    # 文件清单派生指纹
    digest_list = [FileDigest(path="a.py", sha256="a" * 64, exists=True),
                   FileDigest(path="b.py", sha256="b" * 64, exists=True)]
    fp1 = hash_manifest_fingerprint(digest_list)
    cases.append(_case("manifest_fingerprint_order_free",
                       fp1, hash_manifest_fingerprint(list(reversed(digest_list)))))
    cases.append(_case("manifest_fingerprint_changes",
                       fp1 != hash_manifest_fingerprint([digest_list[0]]), True))
    cases.append(_case("manifest_fingerprint_hex", bool(HEX64_PATTERN.fullmatch(fp1)), True))

    # 双向一致性校验
    def make_ref(declares_id, extracted_id, declares_tag, extracted_tag,
                 present=True):
        return ResultReference(
            path="r.json", declares_snapshot_id=declares_id,
            declares_version_tag=declares_tag, file_present=present,
            extracted_snapshot_id=extracted_id,
            extracted_version_tag=extracted_tag)

    good = [make_ref("esnap-x", "esnap-x", "v1.0", "v1.0")]
    cases.append(_case("bidirectional_all_consistent",
                       verify_bidirectional("esnap-x", "v1.0", good), True))
    cases.append(_case("bidirectional_extracted_mismatch",
                       verify_bidirectional("esnap-x", "v1.0",
                                           [make_ref("esnap-x", "esnap-y",
                                                     "v1.0", "v1.0")]), False))
    cases.append(_case("bidirectional_declared_mismatch",
                       verify_bidirectional("esnap-x", "v1.0",
                                           [make_ref("esnap-y", "esnap-x",
                                                     "v1.0", "v1.0")]), False))
    cases.append(_case("bidirectional_missing_declares",
                       verify_bidirectional("esnap-x", "v1.0",
                                           [make_ref("", "esnap-x",
                                                     "v1.0", "v1.0")]), False))
    cases.append(_case("bidirectional_missing_extracted",
                       verify_bidirectional("esnap-x", "v1.0",
                                           [make_ref("esnap-x", None,
                                                     "v1.0", "v1.0")]), False))
    cases.append(_case("bidirectional_file_absent",
                       verify_bidirectional("esnap-x", "v1.0",
                                           [make_ref("esnap-x", "esnap-x",
                                                     "v1.0", "v1.0", present=False)]),
                       False))
    cases.append(_case("bidirectional_empty_refs",
                       verify_bidirectional("esnap-x", "v1.0", []), False))
    cases.append(_case("bidirectional_tag_mismatch",
                       verify_bidirectional("esnap-x", "v1.0",
                                           [make_ref("esnap-x", "esnap-x",
                                                     "v1.0", "v2.0")]), False))
    built = build_version_binding("esnap-x", "v1.0", 7, good)
    cases.append(_case("build_binding_consistent", built.bidirectional_consistent, True))
    cases.append(_case("build_binding_sets_ref_consistent",
                       built.result_references[0].consistent, True))
    cases.append(_case("build_binding_directions_declared",
                       bool(built.direction_snapshot_to_result)
                       and bool(built.direction_result_to_snapshot), True))

    # 输入 schema 校验（内存构造）
    def valid_payload():
        return {
            "synthetic": True,
            "notice": SELFTEST_NOTICE,
            "version_tag": "v0.1-experiment",
            "primary_seed": 20261115,
            "random_seeds": {"global": 20261115},
            "files_to_hash": [{"path": "a.py", "role": "code"}],
            "result_references": [{"path": "r.json",
                                   "declares_snapshot_id": "esnap-x",
                                   "declares_version_tag": "v0.1-experiment"}],
        }

    cases.append(_case("validate_input_accepts",
                       validate_input(valid_payload())["version_tag"],
                       "v0.1-experiment"))
    no_refs = valid_payload()
    no_refs["result_references"] = []
    cases.append(_case("validate_input_rejects_missing_refs",
                       _expect_raises(lambda: validate_input(no_refs),
                                      VersionBindingError), True))
    bad_notice = valid_payload()
    bad_notice["notice"] = "wrong notice"
    cases.append(_case("validate_input_rejects_bad_notice",
                       _expect_raises(lambda: validate_input(bad_notice),
                                      InputSchemaError), True))
    bad_tag = valid_payload()
    bad_tag["version_tag"] = "1.0"
    cases.append(_case("validate_input_rejects_bad_tag",
                       _expect_raises(lambda: validate_input(bad_tag),
                                      VersionTagError), True))
    missing_field = valid_payload()
    del missing_field["random_seeds"]
    cases.append(_case("validate_input_rejects_missing_field",
                       _expect_raises(lambda: validate_input(missing_field),
                                      InputSchemaError), True))
    cases.append(_case("build_result_reference_ok",
                       build_result_reference({"path": "a\\b.json",
                                              "declares_snapshot_id": "esnap-x",
                                              "declares_version_tag": "v1.0"}).path,
                       "a/b.json"))
    cases.append(_case("build_result_reference_no_path_raises",
                       _expect_raises(lambda: build_result_reference({"path": ""}),
                                      VersionBindingError), True))

    # 顶层 EnvironmentSnapshot 往返 + 指纹作用域 + 渲染
    def make_snapshot():
        ref = make_ref("esnap-z", "esnap-z", "v1.0", "v1.0")
        return EnvironmentSnapshot(
            snapshot_id="esnap-z", version_tag="v1.0",
            python_runtime={"version": "3.13.0", "byteorder": "little"},
            os_runtime={"platform": "TestOS", "machine": "AMD64"},
            hardware={"cpu_count": 4, "memory": {"available": False}},
            dependencies={"key_modules": [m.to_dict()], "installed_count": 1},
            seeds={"primary_seed": 7, "registered": [s.to_dict()],
                   "framework_seed": 7, "seed_source": "declared"},
            environment_variables=env,
            file_digests=digest_list,
            file_manifest_sha256=hash_manifest_fingerprint(digest_list),
            version_binding=build_version_binding("esnap-z", "v1.0", 7, [ref]),
            data_origin="SYNTHETIC_SELFTEST", notice=SELFTEST_NOTICE,
            sources_available={"step": 52, "available": False},
            config={"chunk_size_bytes": 131072},
        )

    snap = make_snapshot()
    snap.content_sha256 = content_fingerprint(snap.canonical_payload())
    snap.generated_at = "2026-01-01T00:00:00+00:00"
    cases.append(_case("roundtrip_environment_snapshot",
                       EnvironmentSnapshot.from_dict(snap.to_dict()).to_dict(),
                       snap.to_dict()))
    canonical = snap.canonical_payload()
    cases.append(_case("canonical_excludes_generated_at",
                       "generated_at" in canonical, False))
    cases.append(_case("canonical_excludes_fingerprint",
                       "content_sha256" in canonical, False))
    cases.append(_case("fingerprint_recompute_from_to_dict",
                       content_fingerprint({k: v for k, v in snap.to_dict().items()
                                           if k not in ("generated_at",
                                                        "content_sha256")}),
                       snap.content_sha256))
    cases.append(_case("fingerprint_hex_format",
                       bool(HEX64_PATTERN.fullmatch(snap.content_sha256)), True))
    md = render_markdown(snap, {"step": 52, "available": False})
    cases.append(_case("markdown_has_python_section", "Python" in md, True))
    cases.append(_case("markdown_has_os_section", "OS" in md, True))
    cases.append(_case("markdown_has_dependency_section", "依赖" in md, True))
    cases.append(_case("markdown_has_seed_section", "种子" in md, True))
    cases.append(_case("markdown_has_hardware_section", "硬件" in md, True))
    cases.append(_case("markdown_has_snapshot_id", snap.snapshot_id in md, True))
    cases.append(_case("markdown_has_acceptance",
                       spec_of(STEP_NUM).acceptance in md, True))
    csv_rows = render_csv_rows(snap)
    cases.append(_case("csv_rows_nonempty", len(csv_rows) > 10, True))
    cases.append(_case("csv_rows_fields",
                       all(set(CSV_FIELDS).issubset(set(row)) for row in csv_rows),
                       True))
    cases.append(_case("csv_rows_match_recompute",
                       len(csv_rows), len(render_csv_rows(make_snapshot()))))
    fp_text = render_fingerprint_text(snap)
    cases.append(_case("fingerprint_text_starts_with_hash",
                       fp_text.startswith(snap.content_sha256), True))
    cases.append(_case("fingerprint_text_has_artifact",
                       ARTIFACT_JSON in fp_text, True))
    fp_obj = render_fingerprint_obj(snap)
    cases.append(_case("fingerprint_obj_algorithm", fp_obj["algorithm"], "sha256"))
    cases.append(_case("fingerprint_obj_scope",
                       "canonical" in fp_obj["fingerprint_scope"], True))
    dep_rows = render_dependency_rows(snap)
    cases.append(_case("dependency_rows_nonempty", len(dep_rows) >= 1, True))
    cases.append(_case("dependency_rows_have_type",
                       all("type" in row for row in dep_rows), True))
    st_payload = render_self_test_payload([{"name": "a", "passed": True}])
    cases.append(_case("selftest_payload_total", st_payload["total"], 1))
    cases.append(_case("selftest_payload_passed", st_payload["passed"], 1))
    ver = render_verification_payload(snap, {"step": 52, "available": False},
                                      st_payload["cases"])
    cases.append(_case("verification_rule_recorded",
                       "同版本" in ver["bidirectional_rule"]
                       or "快照 ID" in ver["bidirectional_rule"], True))
    cases.append(_case("verification_upstream_recorded",
                       ver["upstream_availability"]["step"], 52))
    cases.append(_case("verification_binding_consistent",
                       ver["bidirectional_consistent"], True))

    # safe_name / 角色枚举等边界
    cases.append(_case("file_role_known", "code" in FILE_ROLES, True))
    cases.append(_case("status_enum_values", tuple(INSTALLED_STATUSES),
                       ("installed", "importable_no_version", "not_installed")))
    cases.append(_case("hex64_pattern_good",
                       bool(HEX64_PATTERN.fullmatch("0" * 64)), True))
    cases.append(_case("hex64_pattern_bad",
                       bool(HEX64_PATTERN.fullmatch("0" * 63)), False))
    cases.append(_case("md_value_dict",
                       _md_value({"a": 1}), '{"a":1}'))
    cases.append(_case("csv_value_dict",
                       _csv_value({"a": 1}), '{"a":1}'))
    cases.append(_case("csv_value_none", _csv_value(None), ""))
    return cases


# ---------------------------------------------------------------------------
# 10. 步骤实现
# ---------------------------------------------------------------------------


class Step053(Step):
    """053 environment_snapshot：真实采集环境、登记版本绑定、程序化验收。"""

    SPEC_NUM = 53  # 与 steps_data.py 的 num=53 对应（审计按字面量校验）
    requires_human = False
    description = ("真实采集 Python/OS/依赖/种子/硬件与关键文件 SHA-256，"
                   "产出带内容指纹与结果文件同版本双向绑定的环境快照")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config: dict[str, Any] = {}
        self.payload: dict[str, Any] = {}
        self.snapshot: EnvironmentSnapshot | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_info: dict[str, Any] = {}
        self.result_refs: list[ResultReference] = []

    def _load(self) -> None:
        self.payload = load_input(self.ctx)
        validate_input(self.payload)
        self.config = effective_config(self.ctx, self.payload)
        self.ctx.event("load_inputs", input=INPUT_NAME,
                       files=len(self.payload.get("files_to_hash", [])))

    def _collect(self) -> None:
        payload = self.payload
        cfg = self.config
        tag = str(payload["version_tag"])
        primary_seed = coerce_seed(payload["primary_seed"], where="primary_seed")

        seeds = register_seeds(payload["random_seeds"],
                               source=str(payload.get("seed_source",
                                                      "declared_by_researcher")))
        seeds_payload: dict[str, Any] = {
            "primary_seed": primary_seed,
            "seed_source": str(payload.get("seed_source", "")),
            "registered": [s.to_dict() for s in seeds],
            "registry_count": len(seeds),
            "framework_seed": int(self.ctx.seed),
        }

        python_rt = collect_python_runtime()
        os_rt = collect_os_runtime()
        deps = collect_dependencies(
            list(payload.get("key_modules", [])),
            list(payload.get("stdlib_probe", [])))
        env_vars = collect_env_vars(
            list(payload.get("env_whitelist", [])),
            list(payload.get("secret_env_names", [])),
            os.environ,
            max_chars=int(cfg["env_value_max_chars"]))
        hardware = collect_hardware(self.ctx.root)

        digests = build_hash_manifest(self.ctx.root,
                                      list(payload["files_to_hash"]))
        manifest_sha = hash_manifest_fingerprint(digests)

        snapshot_id = compute_snapshot_id(tag, primary_seed, STEP_NUM)
        self.result_refs = [
            load_result_reference(self.ctx.root, build_result_reference(raw))
            for raw in payload["result_references"]
        ]
        binding = build_version_binding(snapshot_id, tag, primary_seed,
                                        self.result_refs)

        self.upstream_info = collect_upstream_availability(
            self.ctx, int(cfg["upstream_step"]))

        snap = EnvironmentSnapshot(
            snapshot_id=snapshot_id,
            version_tag=tag,
            python_runtime=python_rt,
            os_runtime=os_rt,
            hardware=hardware,
            dependencies=deps,
            seeds=seeds_payload,
            environment_variables=env_vars,
            file_digests=digests,
            file_manifest_sha256=manifest_sha,
            version_binding=binding,
            data_origin=("SYNTHETIC_SELFTEST" if self.ctx.is_selftest
                         else "RESEARCHER_INPUT"),
            notice=str(payload.get("notice", "")),
            sources_available=dict(self.upstream_info),
            config=dict(cfg),
        )
        snap.content_sha256 = content_fingerprint(snap.canonical_payload())
        snap.generated_at = io.utc_now_iso()
        self.snapshot = snap

    def _write(self) -> list[Path]:
        assert self.snapshot is not None
        store = self.store
        self.selftest_results = self_test()
        snap = self.snapshot
        written: list[Path] = []
        written.append(store.write_json(ARTIFACT_JSON, snap.to_dict()))
        written.append(store.write_text(
            ARTIFACT_MD, render_markdown(snap, self.upstream_info)))
        written.append(store.write_csv(
            ARTIFACT_CSV, render_csv_rows(snap), fieldnames=CSV_FIELDS))
        written.append(store.write_text(
            ARTIFACT_SHA256, render_fingerprint_text(snap)))
        written.append(store.write_json(
            ARTIFACT_FINGERPRINT_JSON, render_fingerprint_obj(snap)))
        written.append(store.write_jsonl(
            ARTIFACT_DEPENDENCIES, render_dependency_rows(snap)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(snap, self.upstream_info,
                                        self.selftest_results)))
        return written

    def run(self) -> StepResult:
        self.ctx.event("collect_environment_start", upstream_step=DEFAULT_UPSTREAM_STEP)
        self._load()
        self._collect()
        written = self._write()
        assert self.snapshot is not None
        snap = self.snapshot
        binding = snap.version_binding
        return self.ctx.result(
            artifacts=written,
            metrics={
                "snapshot_id": snap.snapshot_id,
                "version_tag": snap.version_tag,
                "content_sha256": snap.content_sha256,
                "file_manifest_sha256": snap.file_manifest_sha256,
                "python_version": str(snap.python_runtime.get("version", "")).split()[0],
                "platform": snap.os_runtime.get("platform", ""),
                "cpu_count": snap.os_runtime.get("cpu_count"),
                "dependency_count": len(snap.dependencies.get("key_modules", [])),
                "installed_dependency_count": snap.dependencies.get("installed_count", 0),
                "seed_count": snap.seeds.get("registry_count", 0),
                "file_digest_count": len(snap.file_digests),
                "result_reference_count": (binding.reference_count
                                           if binding is not None else 0),
                "bidirectional_consistent": (binding.bidirectional_consistent
                                             if binding is not None else False),
                "env_secret_value_disclosed": snap.environment_variables.get(
                    "secret_value_disclosed", True),
                "upstream_step": self.upstream_info.get("step"),
                "upstream_available": self.upstream_info.get("available", False),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": snap.data_origin,
            },
            note="环境信息全部运行时真实采集；依赖版本探测不到如实记为未安装；"
                 "与结果文件引用做双向一致性校验，缺失即判不合格",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 053 验收标准逐条转成可复核断言，全部基于产物或真实复算。"""
        snap = self.snapshot
        checks: list[Check] = []
        if snap is None:
            return [Check("snapshot_assembled", False, "快照未组装")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError, ValueError):
                report_text = ""

        # --- Python 运行时真实采集 ---
        py = snap.python_runtime
        checks.append(Check(
            "python_version_real",
            bool(py.get("version")) and py.get("version") == sys.version
            and bool(py.get("implementation_name")),
            f"sys.version 与快照一致；实现={py.get('implementation_name')}",
            ARTIFACT_JSON))
        checks.append(Check(
            "byteorder_and_fs_encoding_real",
            py.get("byteorder") in {"little", "big"}
            and py.get("byteorder") == sys.byteorder
            and py.get("filesystem_encoding") == sys.getfilesystemencoding()
            and int(py.get("maxsize_bits", 0)) in {32, 64},
            f"字节序={py.get('byteorder')}；文件系统编码="
            f"{py.get('filesystem_encoding')}；位宽={py.get('maxsize_bits')}",
            ARTIFACT_JSON))

        # --- OS / CPU 真实采集 ---
        osrt = snap.os_runtime
        checks.append(Check(
            "os_platform_real",
            bool(osrt.get("platform"))
            and osrt.get("platform") == platform.platform()
            and bool(osrt.get("machine"))
            and "cpu_count" in osrt,
            f"platform={osrt.get('platform')}；machine={osrt.get('machine')}",
            ARTIFACT_JSON))
        checks.append(Check(
            "os_processor_field_present",
            "processor" in osrt,
            f"processor 字段真实记录：{str(osrt.get('processor'))[:40]}",
            ARTIFACT_JSON))

        # --- 关键依赖真实探测 ---
        deps = snap.dependencies
        modules = deps.get("key_modules", [])
        checks.append(Check(
            "dependencies_matches_input_declared",
            bool(modules) and len(modules) == len(self.payload.get("key_modules", [])),
            f"探测模块数 {len(modules)}，声明数 "
            f"{len(self.payload.get('key_modules', []))}",
            ARTIFACT_JSON))
        checks.append(Check(
            "dependencies_status_enum_valid",
            bool(modules) and all(m.get("status") in INSTALLED_STATUSES
                                  for m in modules),
            "全部模块状态属于 installed/importable_no_version/not_installed",
            ARTIFACT_JSON))
        checks.append(Check(
            "uninstalled_versions_not_fabricated",
            all(m.get("version", "") == "" for m in modules
                if m.get("status") != "installed"),
            "未安装或未暴露版本的模块不写任何版本号",
            ARTIFACT_DEPENDENCIES))
        checks.append(Check(
            "installed_count_recount",
            deps.get("installed_count", -1)
            == sum(1 for m in modules if m.get("status") == "installed"),
            f"installed_count={deps.get('installed_count')} 与列表复算一致",
            ARTIFACT_JSON))

        # --- 随机种子登记 ---
        seeds = snap.seeds
        checks.append(Check(
            "seeds_registered_match_input",
            seeds.get("registry_count", -1)
            == len(self.payload.get("random_seeds", {}))
            and seeds.get("primary_seed")
            == coerce_seed(self.payload["primary_seed"], where="primary_seed")
            and seeds.get("framework_seed") == int(self.ctx.seed),
            f"登记 {seeds.get('registry_count')} 项；主种子="
            f"{seeds.get('primary_seed')}；框架种子={seeds.get('framework_seed')}",
            ARTIFACT_JSON))

        # --- 环境变量脱敏 ---
        env = snap.environment_variables
        env_records = env.get("records", [])
        checks.append(Check(
            "env_secret_values_not_disclosed",
            bool(env_records)
            and all(r.get("value") is None for r in env_records
                    if r.get("category") == "secret")
            and env.get("secret_value_disclosed") is False,
            f"密钥类 {env.get('secret_size')} 项，仅记存在与否",
            ARTIFACT_JSON))
        checks.append(Check(
            "env_whitelist_only_categories",
            bool(env_records)
            and all(r.get("category") in ENV_CATEGORIES for r in env_records),
            "环境变量记录分类仅含白名单研究项与密钥项",
            ARTIFACT_JSON))

        # --- 硬件标准库探测 ---
        hw = snap.hardware
        mem = hw.get("memory", {})
        disk = hw.get("disk", {})
        checks.append(Check(
            "hardware_sections_present",
            "cpu_count" in hw and isinstance(mem, dict)
            and isinstance(disk, dict)
            and (mem.get("available") is True
                 or bool(mem.get("reason")))
            and (disk.get("available") is True
                 or bool(disk.get("reason"))),
            f"cpu_count={hw.get('cpu_count')}；内存可用={mem.get('available')}；"
            f"磁盘可用={disk.get('available')}",
            ARTIFACT_JSON))

        # --- 关键文件 SHA-256 清单（真实读盘复算）---
        digests = snap.file_digests
        all_present = bool(digests) and all(d.exists for d in digests)
        checks.append(Check(
            "all_declared_files_present",
            all_present and len(digests) >= int(self.config["min_file_digests"]),
            f"声明 {len(digests)} 个文件，存在 "
            f"{sum(1 for d in digests if d.exists)} 个",
            ARTIFACT_JSON))
        recomputed_ok = bool(digests)
        for digest in digests:
            if not digest.is_verified:
                recomputed_ok = False
                continue
            try:
                actual = sha256_hex_file(Path(self.ctx.root) / digest.path)
            except OSError:
                recomputed_ok = False
                continue
            if actual != digest.sha256:
                recomputed_ok = False
        checks.append(Check(
            "file_digests_recomputed_match",
            recomputed_ok,
            "逐文件真实读盘复算 SHA-256 与清单记录一致",
            ARTIFACT_JSON))
        checks.append(Check(
            "file_manifest_sha256_matches",
            bool(snap.file_manifest_sha256)
            and hash_manifest_fingerprint(digests) == snap.file_manifest_sha256,
            "整份文件清单派生 SHA-256 复算一致",
            ARTIFACT_FINGERPRINT_JSON))

        # --- 规范化内容指纹（从主产物复算）---
        try:
            saved = self.store.read_json(ARTIFACT_JSON)
            body = {k: v for k, v in saved.items()
                    if k not in ("generated_at", "content_sha256")}
            recomputed_fp = content_fingerprint(body)
            fp_ok = (bool(recomputed_fp)
                     and recomputed_fp == saved.get("content_sha256")
                     == snap.content_sha256)
        except (OSError, ValueError):
            fp_ok = False
        checks.append(Check(
            "content_sha256_recomputed_from_artifact",
            fp_ok,
            "主产物规范化 JSON 的 SHA-256 指纹复算一致",
            ARTIFACT_JSON))

        # --- 同版本提交：双向一致性 ---
        binding = snap.version_binding
        checks.append(Check(
            "version_binding_bidirectional_consistent",
            binding is not None and binding.bidirectional_consistent,
            "快照与结果文件引用的双向一致性校验通过",
            ARTIFACT_VERIFICATION))
        refs = binding.result_references if binding is not None else []
        checks.append(Check(
            "result_refs_snapshot_id_equal",
            bool(refs)
            and all(r.declares_snapshot_id == snap.snapshot_id
                    and r.extracted_snapshot_id == snap.snapshot_id
                    for r in refs),
            "每条结果引用的快照 ID 等于本快照 ID（缺失即不合格）",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "result_refs_version_tag_equal",
            bool(refs)
            and all(r.declares_version_tag == snap.version_tag
                    and r.extracted_version_tag == snap.version_tag
                    for r in refs),
            "每条结果引用的版本标签等于本快照版本标签",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "result_refs_files_present_and_hashed",
            bool(refs)
            and len(refs) >= int(self.config["min_result_references"])
            and all(r.file_present
                    and bool(HEX64_PATTERN.fullmatch(r.file_sha256))
                    for r in refs),
            f"结果文件 {len(refs)} 个，均真实存在并计算 SHA-256",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "snapshot_id_formula_matches",
            snap.snapshot_id
            == compute_snapshot_id(snap.version_tag,
                                   int(seeds.get("primary_seed", 0)), STEP_NUM),
            "快照 ID 由版本标签与主种子按确定性公式重算一致",
            ARTIFACT_FINGERPRINT_JSON))

        # --- 数据血缘、上游、自测、往返、报告与多格式 ---
        checks.append(Check(
            "data_origin_declared",
            snap.data_origin in {"SYNTHETIC_SELFTEST", "RESEARCHER_INPUT"}
            and snap.data_origin == ("SYNTHETIC_SELFTEST"
                                    if self.ctx.is_selftest
                                    else "RESEARCHER_INPUT"),
            f"数据来源声明 {snap.data_origin} 与运行模式一致",
            ARTIFACT_JSON))
        checks.append(Check(
            "upstream_availability_recorded",
            "step" in snap.sources_available
            and "available" in snap.sources_available,
            f"上游 {snap.sources_available.get('step')} 可用性如实记录："
            f"{snap.sources_available.get('available')}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and len(self.selftest_results) >= 40
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        checks.append(Check(
            "structured_json_roundtrip",
            EnvironmentSnapshot.from_dict(snap.to_dict()).to_dict()
            == snap.to_dict(),
            "顶层快照 JSON 往返一致",
            ARTIFACT_JSON))
        report_ok = bool(report_text) and all(
            token in report_text
            for token in ("Python", "OS", "依赖", "种子", "硬件",
                          snap.snapshot_id, snap.content_sha256))
        checks.append(Check(
            "markdown_report_contains_core_sections",
            report_ok,
            "Markdown 报告含 Python/OS/依赖/种子/硬件各段及快照 ID/指纹",
            ARTIFACT_MD))
        try:
            fp_text = self.store.read_text(ARTIFACT_SHA256)
            fp_file_ok = (snap.content_sha256 in fp_text
                          and ARTIFACT_JSON in fp_text)
        except (OSError, ValueError):
            fp_file_ok = False
        checks.append(Check(
            "fingerprint_file_matches",
            fp_file_ok,
            "独立指纹文件记录的内容 SHA-256 与主产物一致",
            ARTIFACT_SHA256))
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_CSV))
            csv_ok = len(csv_rows) == len(render_csv_rows(snap)) \
                and len(csv_rows) > 0
        except (OSError, ValueError):
            csv_ok = False
        checks.append(Check(
            "csv_row_count_matches_recompute",
            csv_ok,
            "CSV 行数与重新渲染的行数一致",
            ARTIFACT_CSV))
        try:
            jsonl_rows = io.read_jsonl(
                self.store.resolve(ARTIFACT_DEPENDENCIES))
            jsonl_ok = len(jsonl_rows) == len(render_dependency_rows(snap)) \
                and len(jsonl_rows) > 0
        except (OSError, ValueError):
            jsonl_ok = False
        checks.append(Check(
            "dependency_jsonl_parseable",
            jsonl_ok,
            "依赖明细 JSONL 可被标准解析器读回且行数匹配",
            ARTIFACT_DEPENDENCIES))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step053


# ---------------------------------------------------------------------------
# 11. 独立 CLI：本文件可单独运行自检 / 整步
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 053 environment_snapshot：环境真实采集与同版本绑定")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不需要任何外部文件）")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部内置自测名称及通过状态")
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
