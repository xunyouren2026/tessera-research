# -*- coding: utf-8 -*-
"""步骤 054/100 · version_tag（版本标签）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 提交 Git，打标签 v0.1-experiment
    输入  : 039-053（其中环境快照来自 053，可选上游）
    输出  : Git 标签 + 提交记录
    产物  : outputs/054_tag.txt
    验收  : 工作树干净；标签含环境快照引用；DVC 数据同步（如用）

本模块做的是一件真实、有限、可验证的软件工作：**把一次待发布的版本标签
变成带 schema、带语义化版本、带提交指纹、带环境快照引用、带文件 SHA-256
清单、带内容规范化指纹、带变更日志、带多格式渲染的结构化、可复核记录**。

它明确不做、也绝不伪装做的事：
    * 不代替研究者执行真实的 `git commit` / `git tag`，也不调用外部 git。
      本步骤是在流水线下游对"标签应当包含什么、是否满足打标签前置条件"
      做程序化校验与登记；标签名、语义版本、提交指纹、说明全部来自
      ``selftest_inputs/054_input.json``（或真实模式的 inputs/），缺输入即阻塞。
    * 不把"登记基线哈希"谎称为"已联网核实"。工作树干净校验是对输入提供的
      文件内容逐字节计算 SHA-256 后与登记基线做本地比对，报告显式写出
      比对层级；任何未登记变更 / 缺失 / 多余都会被判为 dirty 并拦截打标签。
    * 不伪造环境快照。标签里的环境快照引用 ID 必须命中输入的快照登记，
      悬空引用判不合格；与 053 可选上游产物交叉核对，上游缺失如实记录为
      unavailable，绝不编造上游内容。
    * 不伪造 DVC 同步。若输入声明使用 DVC，则逐条校验同步状态条目存在且
      哈希一致；若未声明，如实标记为 not_applicable，不假装已同步。
    * 不把自检合成数据冒充真实材料：selftest 模式产出的每个文件都携带
      data_origin=SYNTHETIC_SELFTEST 标记（由 RunContext 记录）。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包；所有文本规范化、语义化版本解析与
递增、内容寻址指纹、工作树比对、快照引用解析、DVC 同步核验、变更日志、
多格式渲染、自测均在本文件内真实实现，可直接单跑：

    python 054_version_tag/s054_version_tag.py --self-test
    python 054_version_tag/s054_version_tag.py --selftest
    python -m research_agent run 054 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（054_version_tag/），不是 Python 包。
# 加入项目根，使 `python 054_version_tag/s054_version_tag.py --self-test`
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
# 0. 常量、编译期正则与可覆盖的默认参数
# ---------------------------------------------------------------------------

STEP_NUM = 54
SLUG = "version_tag"
SCHEMA_VERSION = "1.0"
UPSTREAM_SNAPSHOT_NUM = 53
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

ARTIFACT_TXT = "054_tag.txt"
ARTIFACT_JSON = "054_tag.json"
ARTIFACT_MD = "054_tag.md"
ARTIFACT_CSV = "054_changelog.csv"
ARTIFACT_MANIFEST = "054_file_manifest.jsonl"
ARTIFACT_CHANGELOG = "054_changelog.json"
ARTIFACT_SELFTEST = "054_self_test.json"
ARTIFACT_VERIFICATION = "054_verification.json"

INPUT_NAME = "054_input"

DEFAULT_BUMP_LEVEL = "minor"
DEFAULT_DVC_SYNC_OK = "synced"
DEFAULT_MIN_FILES = 1
DEFAULT_MIN_CHANGELOG_ENTRIES = 1

BUMP_LEVELS = ("major", "minor", "patch")
DVC_SYNC_ACCEPTED = ("synced", "up_to_date")
TREE_LABELS = ("clean", "dirty")
CHANGE_CATEGORIES = ("added", "removed", "modified", "unchanged",
                     "version_bump", "snapshot_ref")
SNAPSHOT_REF_STATUS = ("resolved", "dangling")
DVC_STATUS = ("synced", "out_of_sync", "not_applicable")

# 严格语义化版本：v?MAJOR.MINOR.PATCH，禁止前导零，可带预发布与构建元数据。
SEMVER_RE = re.compile(
    r"v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?"
)
# Git 标签名：允许两段或三段版本号及一个连字符后缀（如 v0.1-experiment）。
TAG_NAME_RE = re.compile(
    r"^v?\d+\.\d+(?:\.\d+)?(?:-[0-9A-Za-z][0-9A-Za-z.-]*)?$"
)
# 从标签名抽取 major.minor 数字前缀，用于与严格语义版本交叉核对。
TAG_VERSION_PREFIX_RE = re.compile(r"^v?(\d+)\.(\d+)")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
SNAPSHOT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")
ISO_TS_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})$"
)
PATH_RE = re.compile(r"^[A-Za-z0-9_./-]+$")

# 标签 schema 的必填字段清单（顺序稳定，用于完整性校验与渲染）。
TAG_REQUIRED_FIELDS = (
    "tag_name", "semantic_version", "created_at", "commit_fingerprint",
    "environment_snapshot_ref", "file_manifest", "file_manifest_digest",
    "description", "content_fingerprint", "dvc_status", "schema_version",
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class TagSchemaError(ValueError):
    """标签/输入材料不满足本步骤规定的 schema 时抛出，属于输入不合规。"""


class VersionParseError(TagSchemaError):
    """语义化版本字符串无法按严格规则解析，或递增级别非法。"""


class WorkingTreeDirtyError(TagSchemaError):
    """工作树未登记变更/缺失/多余，按验收要求必须拦截打标签。"""


class SnapshotRefError(TagSchemaError):
    """标签引用的环境快照 ID 在快照登记中不存在（悬空引用）。"""


class DvcSyncError(TagSchemaError):
    """声明使用 DVC 但同步状态条目缺失或哈希不一致。"""


class DuplicateTagError(TagSchemaError):
    """标签名或内容指纹与前序标签重复，违反标签唯一性。"""


class FingerprintError(TagSchemaError):
    """内容规范化指纹重算不一致，标签内容不可复核。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都实现 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class SemanticVersion:
    """严格语义化版本 major.minor.patch[-prerelease][+build]。"""

    major: int = 0
    minor: int = 0
    patch: int = 0
    prerelease: str = ""
    build: str = ""

    def to_str(self) -> str:
        text = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            text = f"{text}-{self.prerelease}"
        if self.build:
            text = f"{text}+{self.build}"
        return text

    def to_dict(self) -> dict[str, Any]:
        return {
            "major": self.major,
            "minor": self.minor,
            "patch": self.patch,
            "prerelease": self.prerelease,
            "build": self.build,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SemanticVersion":
        return cls(
            major=int(payload.get("major", 0)),
            minor=int(payload.get("minor", 0)),
            patch=int(payload.get("patch", 0)),
            prerelease=str(payload.get("prerelease", "")),
            build=str(payload.get("build", "")),
        )

    def core_tuple(self) -> tuple[int, int, int]:
        """返回用于版本排序的三元组（不含预发布与构建元数据）。"""
        return (self.major, self.minor, self.patch)


@dataclass
class SnapshotEntry:
    """环境快照登记中的一条：ID、创建时间、Python/OS/种子/硬件与快照哈希。"""

    snapshot_id: str = ""
    created_at: str = ""
    python_version: str = ""
    os: str = ""
    seed: int = 0
    hardware: str = ""
    sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "created_at": self.created_at,
            "python_version": self.python_version,
            "os": self.os,
            "seed": self.seed,
            "hardware": self.hardware,
            "sha256": self.sha256,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SnapshotEntry":
        return cls(
            snapshot_id=str(payload.get("snapshot_id", "")),
            created_at=str(payload.get("created_at", "")),
            python_version=str(payload.get("python_version", "")),
            os=str(payload.get("os", "")),
            seed=int(payload.get("seed", 0)),
            hardware=str(payload.get("hardware", "")),
            sha256=str(payload.get("sha256", "")),
        )


@dataclass
class VersionedFile:
    """登记基线中的一条：路径与登记的期望 SHA-256。"""

    path: str = ""
    baseline_sha256: str = ""
    size_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "baseline_sha256": self.baseline_sha256,
            "size_bytes": self.size_bytes,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VersionedFile":
        return cls(
            path=str(payload.get("path", "")),
            baseline_sha256=str(payload.get("baseline_sha256", "")),
            size_bytes=int(payload.get("size_bytes", 0)),
        )


@dataclass
class WorkingFile:
    """工作树实测中的一条：路径与文件内容（程序据此逐字节计算 SHA-256）。"""

    path: str = ""
    content: str = ""

    def computed_sha256(self) -> str:
        return sha256_hex(self.content.encode("utf-8"))

    def computed_size(self) -> int:
        return len(self.content.encode("utf-8"))

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "content": self.content}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "WorkingFile":
        return cls(
            path=str(payload.get("path", "")),
            content=str(payload.get("content", "")),
        )


@dataclass
class DvcDataFile:
    """DVC 数据文件清单中的一条：路径、登记哈希与字节数。"""

    path: str = ""
    sha256: str = ""
    size_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DvcDataFile":
        return cls(
            path=str(payload.get("path", "")),
            sha256=str(payload.get("sha256", "")),
            size_bytes=int(payload.get("size_bytes", 0)),
        )


@dataclass
class DvcSyncEntry:
    """DVC 同步状态中的一条：路径、同步哈希、状态与远端。"""

    path: str = ""
    sha256: str = ""
    status: str = ""
    remote: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "status": self.status,
            "remote": self.remote,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DvcSyncEntry":
        return cls(
            path=str(payload.get("path", "")),
            sha256=str(payload.get("sha256", "")),
            status=str(payload.get("status", "")),
            remote=str(payload.get("remote", "")),
        )


@dataclass
class PreviousTag:
    """前序标签：用于唯一性/重复检测、版本 bump 基准与变更日志比对。"""

    tag_name: str = ""
    semantic_version: str = ""
    created_at: str = ""
    commit_fingerprint: str = ""
    environment_snapshot_ref: str = ""
    content_fingerprint: str = ""
    file_manifest: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag_name": self.tag_name,
            "semantic_version": self.semantic_version,
            "created_at": self.created_at,
            "commit_fingerprint": self.commit_fingerprint,
            "environment_snapshot_ref": self.environment_snapshot_ref,
            "content_fingerprint": self.content_fingerprint,
            "file_manifest": [dict(row) for row in self.file_manifest],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PreviousTag":
        return cls(
            tag_name=str(payload.get("tag_name", "")),
            semantic_version=str(payload.get("semantic_version", "")),
            created_at=str(payload.get("created_at", "")),
            commit_fingerprint=str(payload.get("commit_fingerprint", "")),
            environment_snapshot_ref=str(payload.get("environment_snapshot_ref", "")),
            content_fingerprint=str(payload.get("content_fingerprint", "")),
            file_manifest=[dict(row) for row in payload.get("file_manifest", [])],
        )


@dataclass
class TreeStatus:
    """工作树干净校验结果：三类异常清单 + 逐文件实测哈希 + 统计。"""

    clean: bool = True
    modified: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    file_digests: dict[str, str] = field(default_factory=dict)
    file_sizes: dict[str, int] = field(default_factory=dict)
    total_registered: int = 0
    total_observed: int = 0

    @property
    def label(self) -> str:
        return "clean" if self.clean else "dirty"

    @property
    def issue_count(self) -> int:
        return len(self.modified) + len(self.missing) + len(self.extra)

    def to_dict(self) -> dict[str, Any]:
        return {
            "clean": self.clean,
            "label": self.label,
            "modified": list(self.modified),
            "missing": list(self.missing),
            "extra": list(self.extra),
            "file_digests": dict(self.file_digests),
            "file_sizes": dict(self.file_sizes),
            "total_registered": self.total_registered,
            "total_observed": self.total_observed,
            "issue_count": self.issue_count,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TreeStatus":
        return cls(
            clean=bool(payload.get("clean", True)),
            modified=list(payload.get("modified", [])),
            missing=list(payload.get("missing", [])),
            extra=list(payload.get("extra", [])),
            file_digests=dict(payload.get("file_digests", {})),
            file_sizes=dict(payload.get("file_sizes", {})),
            total_registered=int(payload.get("total_registered", 0)),
            total_observed=int(payload.get("total_observed", 0)),
        )


@dataclass
class ChangeLogEntry:
    """变更日志中的一条：类别、路径、旧/新哈希与说明。"""

    change_id: str = ""
    category: str = ""
    path: str = ""
    old_sha256: str = ""
    new_sha256: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "change_id": self.change_id,
            "category": self.category,
            "path": self.path,
            "old_sha256": self.old_sha256,
            "new_sha256": self.new_sha256,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChangeLogEntry":
        return cls(
            change_id=str(payload.get("change_id", "")),
            category=str(payload.get("category", "")),
            path=str(payload.get("path", "")),
            old_sha256=str(payload.get("old_sha256", "")),
            new_sha256=str(payload.get("new_sha256", "")),
            detail=str(payload.get("detail", "")),
        )


@dataclass
class VersionTag:
    """本步骤的主数据模型：一条可复核的版本标签记录。"""

    tag_name: str = ""
    semantic_version: str = ""
    created_at: str = ""
    commit_fingerprint: str = ""
    environment_snapshot_ref: str = ""
    file_manifest: list[dict[str, Any]] = field(default_factory=list)
    file_manifest_digest: str = ""
    change_count: int = 0
    description: str = ""
    content_fingerprint: str = ""
    dvc_status: str = "not_applicable"
    upstream_053_status: str = "unavailable"
    schema_version: str = SCHEMA_VERSION
    data_origin: str = ""

    def fingerprint_source(self) -> dict[str, Any]:
        """返回用于内容寻址指纹的规范字段（不含指纹自身，避免自引用）。"""
        return {
            "tag_name": self.tag_name,
            "semantic_version": self.semantic_version,
            "created_at": self.created_at,
            "commit_fingerprint": self.commit_fingerprint,
            "environment_snapshot_ref": self.environment_snapshot_ref,
            "file_manifest": [dict(row) for row in self.file_manifest],
            "file_manifest_digest": self.file_manifest_digest,
            "change_count": self.change_count,
            "description": self.description,
            "dvc_status": self.dvc_status,
            "upstream_053_status": self.upstream_053_status,
            "schema_version": self.schema_version,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag_name": self.tag_name,
            "semantic_version": self.semantic_version,
            "created_at": self.created_at,
            "commit_fingerprint": self.commit_fingerprint,
            "environment_snapshot_ref": self.environment_snapshot_ref,
            "file_manifest": [dict(row) for row in self.file_manifest],
            "file_manifest_digest": self.file_manifest_digest,
            "change_count": self.change_count,
            "description": self.description,
            "content_fingerprint": self.content_fingerprint,
            "dvc_status": self.dvc_status,
            "upstream_053_status": self.upstream_053_status,
            "schema_version": self.schema_version,
            "data_origin": self.data_origin,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VersionTag":
        return cls(
            tag_name=str(payload.get("tag_name", "")),
            semantic_version=str(payload.get("semantic_version", "")),
            created_at=str(payload.get("created_at", "")),
            commit_fingerprint=str(payload.get("commit_fingerprint", "")),
            environment_snapshot_ref=str(payload.get("environment_snapshot_ref", "")),
            file_manifest=[dict(row) for row in payload.get("file_manifest", [])],
            file_manifest_digest=str(payload.get("file_manifest_digest", "")),
            change_count=int(payload.get("change_count", 0)),
            description=str(payload.get("description", "")),
            content_fingerprint=str(payload.get("content_fingerprint", "")),
            dvc_status=str(payload.get("dvc_status", "not_applicable")),
            upstream_053_status=str(payload.get("upstream_053_status", "unavailable")),
            schema_version=str(payload.get("schema_version", SCHEMA_VERSION)),
            data_origin=str(payload.get("data_origin", "")),
        )


@dataclass
class DirtySample:
    """故意构造的脏工作树分支样本，用于覆盖"dirty 拦截"路径。"""

    registered_baseline: list[VersionedFile] = field(default_factory=list)
    working_tree: list[WorkingFile] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "registered_baseline": [f.to_dict() for f in self.registered_baseline],
            "working_tree": [f.to_dict() for f in self.working_tree],
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DirtySample":
        return cls(
            registered_baseline=[VersionedFile.from_dict(row) for row in
                                 payload.get("registered_baseline", [])],
            working_tree=[WorkingFile.from_dict(row) for row in
                          payload.get("working_tree", [])],
            note=str(payload.get("note", "")),
        )


@dataclass
class TagInput:
    """load_tag_input 的产物：一次执行的全部输入视图（保留原始登记数据）。"""

    step: int = STEP_NUM
    synthetic: bool = False
    notice: str = ""
    candidate: dict[str, Any] = field(default_factory=dict)
    bump_level: str = DEFAULT_BUMP_LEVEL
    registered_baseline: list[dict[str, Any]] = field(default_factory=list)
    working_tree: list[dict[str, Any]] = field(default_factory=list)
    snapshot_registry: list[dict[str, Any]] = field(default_factory=list)
    previous_tags: list[dict[str, Any]] = field(default_factory=list)
    dvc: dict[str, Any] = field(default_factory=dict)
    dirty_sample: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "synthetic": self.synthetic,
            "notice": self.notice,
            "candidate": dict(self.candidate),
            "bump_level": self.bump_level,
            "registered_baseline": [dict(row) for row in self.registered_baseline],
            "working_tree": [dict(row) for row in self.working_tree],
            "snapshot_registry": [dict(row) for row in self.snapshot_registry],
            "previous_tags": [dict(row) for row in self.previous_tags],
            "dvc": dict(self.dvc),
            "dirty_sample": dict(self.dirty_sample),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TagInput":
        return cls(
            step=int(payload.get("step", STEP_NUM)),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            candidate=dict(payload.get("candidate", {})),
            bump_level=str(payload.get("bump_level", DEFAULT_BUMP_LEVEL)),
            registered_baseline=[dict(row) for row in payload.get("registered_baseline", [])],
            working_tree=[dict(row) for row in payload.get("working_tree", [])],
            snapshot_registry=[dict(row) for row in payload.get("snapshot_registry", [])],
            previous_tags=[dict(row) for row in payload.get("previous_tags", [])],
            dvc=dict(payload.get("dvc", {})),
            dirty_sample=dict(payload.get("dirty_sample", {})),
        )


# ---------------------------------------------------------------------------
# 3. 内联真实算法：文本规范化、内容寻址、语义化版本
# ---------------------------------------------------------------------------


def normalize_text(text: Any) -> str:
    """NFKC 归一 + 折叠连续空白 + 去首尾空白，用于确定性文本比对。"""
    value = unicodedata.normalize("NFKC", str(text))
    return re.sub(r"\s+", " ", value).strip()


def canonical_bytes(obj: Any) -> bytes:
    """确定性 JSON 字节流：排序键 + 紧凑分隔符 + UTF-8，保证指纹可复现。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str).encode("utf-8")


def canonical_json(obj: Any) -> str:
    """确定性 JSON 文本（canonical_bytes 的可读形式）。"""
    return canonical_bytes(obj).decode("utf-8")


def sha256_hex(data: bytes | str) -> str:
    """对字节（或 UTF-8 字符串）计算 SHA-256，返回小写十六进制。"""
    payload = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(payload).hexdigest()


def is_hex_digest(text: Any, length: int) -> bool:
    """判断是否为指定长度的小写十六进制摘要。"""
    value = str(text)
    if len(value) != length:
        return False
    return re.fullmatch(r"[0-9a-f]{%d}" % length, value) is not None


def validate_sha256(text: Any) -> bool:
    """校验 64 位小写十六进制 SHA-256 格式。"""
    return is_hex_digest(text, 64)


def validate_commit_fingerprint(text: Any) -> bool:
    """校验 40 位小写十六进制提交指纹（模拟 Git commit 对象名）。"""
    return is_hex_digest(text, 40)


def validate_snapshot_id(text: Any) -> bool:
    """校验环境快照引用 ID 的基本格式。"""
    return SNAPSHOT_ID_RE.fullmatch(str(text)) is not None


def validate_timestamp(text: Any) -> bool:
    """校验 ISO-8601 UTC 时间戳格式（含 Z 或 ±HH:MM 偏移）。"""
    return ISO_TS_RE.fullmatch(str(text)) is not None


def validate_path(text: Any) -> bool:
    """校验纳入版本的文件路径：相对路径、无空白、无反斜杠。"""
    value = str(text)
    return bool(value) and PATH_RE.fullmatch(value) is not None \
        and not value.startswith("/") and ".." not in value


def parse_semver(text: Any) -> SemanticVersion:
    """严格解析语义化版本；不合规直接抛 VersionParseError。

    要求 v?MAJOR.MINOR.PATCH，禁止数值段前导零，可选 -prerelease 与 +build。
    """
    value = str(text).strip()
    match = SEMVER_RE.fullmatch(value)
    if match is None:
        raise VersionParseError(f"非法语义化版本：{text!r}")
    return SemanticVersion(
        major=int(match.group(1)),
        minor=int(match.group(2)),
        patch=int(match.group(3)),
        prerelease=match.group(4) or "",
        build=match.group(5) or "",
    )


def format_semver(version: SemanticVersion) -> str:
    """把 SemanticVersion 渲染回标准字符串（与 to_str 等价的独立入口）。"""
    return version.to_str()


def _cmp_prerelease(left: str, right: str) -> int:
    """按 SemVer 规则比较两个预发布串：无预发布 > 有预发布。"""
    if left == right:
        return 0
    if left == "":
        return 1
    if right == "":
        return -1
    left_parts = left.split(".")
    right_parts = right.split(".")
    for a, b in zip(left_parts, right_parts):
        if a == b:
            continue
        a_num, b_num = a.isdigit(), b.isdigit()
        if a_num and b_num:
            return -1 if int(a) < int(b) else 1
        if a_num and not b_num:
            return -1
        if not a_num and b_num:
            return 1
        return -1 if a < b else 1
    if len(left_parts) == len(right_parts):
        return 0
    return -1 if len(left_parts) < len(right_parts) else 1


def compare_semver(left: SemanticVersion, right: SemanticVersion) -> int:
    """比较两个语义版本，返回 -1 / 0 / 1；构建元数据不参与比较。"""
    if left.core_tuple() != right.core_tuple():
        return -1 if left.core_tuple() < right.core_tuple() else 1
    return _cmp_prerelease(left.prerelease, right.prerelease)


def bump_semver(version: SemanticVersion, level: str) -> SemanticVersion:
    """按 major / minor / patch 递增版本；递增后清除预发布与构建元数据。"""
    if level not in BUMP_LEVELS:
        raise VersionParseError(f"未知版本递增级别：{level!r}")
    if level == "major":
        return SemanticVersion(version.major + 1, 0, 0)
    if level == "minor":
        return SemanticVersion(version.major, version.minor + 1, 0)
    return SemanticVersion(version.major, version.minor, version.patch + 1)


def parse_tag_version_prefix(tag_name: Any) -> tuple[int, int]:
    """从 Git 标签名抽取 (major, minor) 数字前缀，用于交叉核对。"""
    match = TAG_VERSION_PREFIX_RE.match(str(tag_name))
    if match is None:
        raise VersionParseError(f"标签名无法解析版本前缀：{tag_name!r}")
    return (int(match.group(1)), int(match.group(2)))


def validate_tag_name(text: Any) -> bool:
    """校验 Git 标签名格式（允许 v0.1-experiment 这类两段式后缀标签）。"""
    return TAG_NAME_RE.fullmatch(str(text)) is not None


def compute_file_digest(content: str) -> str:
    """逐字节计算单文件内容的 SHA-256（工作树干净校验的基础）。"""
    return sha256_hex(content.encode("utf-8"))


def build_file_manifest(working_files: Sequence[WorkingFile]) -> list[dict[str, Any]]:
    """把工作树实测文件转成按路径排序的清单（路径/哈希/字节数）。"""
    rows = [
        {
            "path": item.path,
            "sha256": compute_file_digest(item.content),
            "size_bytes": len(item.content.encode("utf-8")),
        }
        for item in working_files
    ]
    return sorted(rows, key=lambda row: row["path"])


def file_manifest_digest(manifest: Sequence[Mapping[str, Any]]) -> str:
    """对规范化文件清单做内容寻址，得到单一的清单摘要指纹。"""
    ordered = sorted(
        ({"path": str(row.get("path", "")),
          "sha256": str(row.get("sha256", ""))} for row in manifest),
        key=lambda row: row["path"],
    )
    return sha256_hex(canonical_bytes(ordered))


def check_working_tree_clean(
    registered: Sequence[VersionedFile],
    working: Sequence[WorkingFile],
) -> TreeStatus:
    """逐文件计算 SHA-256 并与登记基线比对，判定工作树是否干净。

    三类异常：
      * modified：登记文件在工作树中存在，但实测哈希 != 登记基线；
      * missing ：登记文件在工作树中不存在；
      * extra   ：工作树出现的文件不在登记基线中。
    任一异常即判 dirty；全部一致才判 clean。
    """
    baseline: dict[str, str] = {}
    for item in registered:
        baseline[item.path] = item.baseline_sha256
    observed: dict[str, str] = {}
    sizes: dict[str, int] = {}
    for item in working:
        observed[item.path] = compute_file_digest(item.content)
        sizes[item.path] = len(item.content.encode("utf-8"))

    modified = sorted(
        path for path, expected in baseline.items()
        if path in observed and observed[path] != expected
    )
    missing = sorted(path for path in baseline if path not in observed)
    extra = sorted(path for path in observed if path not in baseline)
    clean = not modified and not missing and not extra
    return TreeStatus(
        clean=clean,
        modified=modified,
        missing=missing,
        extra=extra,
        file_digests=dict(observed),
        file_sizes=dict(sizes),
        total_registered=len(baseline),
        total_observed=len(observed),
    )


def guard_clean_tree(status: TreeStatus) -> bool:
    """打标签前置闸门：dirty 直接抛 WorkingTreeDirtyError 拦截。"""
    if not status.clean:
        raise WorkingTreeDirtyError(
            "工作树不干净，拦截打标签："
            f"modified={status.modified} missing={status.missing} extra={status.extra}"
        )
    return True


def validate_snapshot_reference(
    ref: str, registry: Sequence[SnapshotEntry],
) -> dict[str, Any]:
    """校验标签的环境快照引用是否命中登记；悬空即判不合格。"""
    matches = [entry.to_dict() for entry in registry
               if entry.snapshot_id == ref]
    resolved = bool(matches) and validate_snapshot_id(ref)
    return {
        "resolved": resolved,
        "status": "resolved" if resolved else "dangling",
        "snapshot_id": ref,
        "matched_entry": matches[0] if resolved else None,
        "registry_size": len(registry),
    }


def validate_dvc_sync(
    declared: bool,
    data_files: Sequence[DvcDataFile],
    sync_entries: Sequence[DvcSyncEntry],
) -> dict[str, Any]:
    """DVC/数据同步校验：声明则校验同步条目存在且哈希一致；未声明标为不适用。"""
    if not declared:
        return {
            "applicable": False,
            "status": "not_applicable",
            "checked": 0,
            "mismatches": [],
            "detail": "输入未声明使用 DVC，按验收要求如实标记为不适用",
        }
    sync_map = {entry.path: entry for entry in sync_entries}
    mismatches: list[dict[str, Any]] = []
    for item in data_files:
        entry = sync_map.get(item.path)
        if entry is None:
            mismatches.append({"path": item.path, "reason": "sync_entry_missing"})
            continue
        if not validate_sha256(item.sha256):
            mismatches.append({"path": item.path, "reason": "invalid_data_hash"})
            continue
        if entry.sha256 != item.sha256:
            mismatches.append({"path": item.path, "reason": "hash_mismatch"})
            continue
        if entry.status not in DVC_SYNC_ACCEPTED:
            mismatches.append({"path": item.path, "reason": "status_not_synced"})
    status = "synced" if not mismatches else "out_of_sync"
    return {
        "applicable": True,
        "status": status,
        "checked": len(data_files),
        "mismatches": mismatches,
        "detail": ("数据文件清单与同步状态逐条哈希一致" if not mismatches
                   else f"发现 {len(mismatches)} 条同步不一致"),
    }


def compute_tag_fingerprint(tag: VersionTag) -> str:
    """对标签规范字段做 SHA-256 内容寻址（排除指纹自身）。"""
    return sha256_hex(canonical_bytes(tag.fingerprint_source()))


def recompute_fingerprint(source: Mapping[str, Any]) -> str:
    """独立复核入口：给定规范字段字典，重算内容指纹，不依赖标签对象。"""
    return sha256_hex(canonical_bytes(dict(source)))


def detect_duplicate_tag(
    tag: VersionTag, previous: Sequence[PreviousTag],
) -> dict[str, Any]:
    """标签唯一性/重复检测：比对标签名与内容指纹。"""
    reasons: list[str] = []
    for item in previous:
        if item.tag_name == tag.tag_name:
            reasons.append(f"tag_name_duplicate:{item.tag_name}")
        if item.content_fingerprint and \
                item.content_fingerprint == tag.content_fingerprint:
            reasons.append(f"fingerprint_duplicate:{item.tag_name}")
    return {
        "duplicate": bool(reasons),
        "reasons": reasons,
        "checked_previous": len(previous),
    }


def derive_next_version(previous: Sequence[PreviousTag], level: str) -> str:
    """从前序标签中取最大语义版本并按级别递增，得到建议的下一版本。"""
    if not previous:
        return bump_semver(parse_semver("0.0.0"), level).to_str()
    parsed: list[SemanticVersion] = []
    for item in previous:
        try:
            parsed.append(parse_semver(item.semantic_version))
        except VersionParseError:
            continue
    if not parsed:
        return bump_semver(parse_semver("0.0.0"), level).to_str()
    highest = parsed[0]
    for candidate in parsed[1:]:
        if compare_semver(candidate, highest) > 0:
            highest = candidate
    return bump_semver(highest, level).to_str()


def build_changelog(
    previous_manifest: Sequence[Mapping[str, str]],
    current_manifest: Sequence[Mapping[str, str]],
    from_version: str,
    to_version: str,
    snapshot_ref: str,
) -> list[ChangeLogEntry]:
    """基于前序标签文件清单与当前清单的真实比对生成变更日志。"""
    before = {str(row.get("path", "")): str(row.get("sha256", ""))
              for row in previous_manifest}
    after = {str(row.get("path", "")): str(row.get("sha256", ""))
             for row in current_manifest}
    rows: list[ChangeLogEntry] = []
    for path in sorted(set(before) | set(after)):
        old = before.get(path, "")
        new = after.get(path, "")
        if old and not new:
            rows.append(ChangeLogEntry("", "removed", path, old, "",
                                       "该文件在前序标签中存在，当前标签已移除"))
        elif new and not old:
            rows.append(ChangeLogEntry("", "added", path, "", new,
                                       "该文件为当前标签新增"))
        elif old != new:
            rows.append(ChangeLogEntry("", "modified", path, old, new,
                                       "文件内容哈希发生变化"))
        else:
            rows.append(ChangeLogEntry("", "unchanged", path, old, new,
                                       "文件内容哈希与前序标签一致"))
    rows.append(ChangeLogEntry(
        "", "version_bump", "", "", "",
        f"语义版本自 {from_version} 递增至 {to_version}"))
    rows.append(ChangeLogEntry(
        "", "snapshot_ref", "", "", "",
        f"本标签绑定环境快照引用 {snapshot_ref}"))
    rows.sort(key=lambda e: (e.category, e.path))
    for index, entry in enumerate(rows, 1):
        entry.change_id = f"CHG-{index:04d}"
    return rows


def validate_tag_schema(tag: VersionTag) -> dict[str, Any]:
    """校验标签 schema 的必填字段是否齐全且格式合法。"""
    data = tag.to_dict()
    missing = [key for key in TAG_REQUIRED_FIELDS
               if key not in data or data[key] in (None, "", [], {})]
    format_issues: list[str] = []
    if not validate_tag_name(tag.tag_name):
        format_issues.append("tag_name")
    try:
        parse_semver(tag.semantic_version)
    except VersionParseError:
        format_issues.append("semantic_version")
    if not validate_commit_fingerprint(tag.commit_fingerprint):
        format_issues.append("commit_fingerprint")
    if not validate_timestamp(tag.created_at):
        format_issues.append("created_at")
    if not validate_sha256(tag.file_manifest_digest):
        format_issues.append("file_manifest_digest")
    if not validate_sha256(tag.content_fingerprint):
        format_issues.append("content_fingerprint")
    return {
        "valid": not missing and not format_issues,
        "missing": missing,
        "format_issues": format_issues,
        "field_count": len(TAG_REQUIRED_FIELDS),
    }


# ---------------------------------------------------------------------------
# 4. 输入装载：只从 ctx.require_input 读取，缺输入由框架阻塞
# ---------------------------------------------------------------------------


def load_tag_input(ctx: Any) -> TagInput:
    """从 ``054_input.json`` 装载输入；校验 synthetic 标记与字段完整性。"""
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, Mapping):
        raise TagSchemaError("054_input.json 顶层必须是对象")
    if not bool(raw.get("synthetic", False)):
        raise TagSchemaError("自检材料缺少 synthetic=true 标记")
    if normalize_text(raw.get("notice", "")) != normalize_text(SELFTEST_NOTICE):
        raise TagSchemaError("自检材料缺少规定的 SYNTHETIC notice 标记")
    candidate = raw.get("tag_candidate")
    if not isinstance(candidate, Mapping):
        raise TagSchemaError("054_input.json 缺 tag_candidate 对象")
    for key in ("tag_name", "semantic_version", "created_at",
                "commit_fingerprint", "environment_snapshot_ref", "description"):
        if not str(candidate.get(key, "")).strip():
            raise TagSchemaError(f"tag_candidate 缺字段或为空：{key}")
    for key in ("registered_baseline", "working_tree", "snapshot_registry",
                "previous_tags"):
        if not isinstance(raw.get(key), list):
            raise TagSchemaError(f"054_input.json 的 {key} 必须是数组")
    if not isinstance(raw.get("dvc"), Mapping):
        raise TagSchemaError("054_input.json 缺 dvc 对象")
    return TagInput(
        step=int(raw.get("step", STEP_NUM)),
        synthetic=bool(raw.get("synthetic", False)),
        notice=str(raw.get("notice", "")),
        candidate=dict(candidate),
        bump_level=str(raw.get("bump_level", DEFAULT_BUMP_LEVEL)),
        registered_baseline=[dict(r) for r in raw["registered_baseline"]],
        working_tree=[dict(r) for r in raw["working_tree"]],
        snapshot_registry=[dict(r) for r in raw["snapshot_registry"]],
        previous_tags=[dict(r) for r in raw["previous_tags"]],
        dvc=dict(raw["dvc"]),
        dirty_sample=dict(raw.get("dirty_sample", {})),
    )


def _to_versioned_files(rows: Sequence[Mapping[str, Any]]) -> list[VersionedFile]:
    return [VersionedFile.from_dict(row) for row in rows]


def _to_working_files(rows: Sequence[Mapping[str, Any]]) -> list[WorkingFile]:
    return [WorkingFile.from_dict(row) for row in rows]


def _to_snapshot_entries(rows: Sequence[Mapping[str, Any]]) -> list[SnapshotEntry]:
    return [SnapshotEntry.from_dict(row) for row in rows]


def _to_previous_tags(rows: Sequence[Mapping[str, Any]]) -> list[PreviousTag]:
    return [PreviousTag.from_dict(row) for row in rows]


def _to_dvc_data_files(rows: Sequence[Mapping[str, Any]]) -> list[DvcDataFile]:
    return [DvcDataFile.from_dict(row) for row in rows]


def _to_dvc_sync_entries(rows: Sequence[Mapping[str, Any]]) -> list[DvcSyncEntry]:
    return [DvcSyncEntry.from_dict(row) for row in rows]


# ---------------------------------------------------------------------------
# 5. 产物渲染：txt 主产物 + JSON/CSV/Markdown + 文件清单 JSONL
# ---------------------------------------------------------------------------


def render_file_manifest_rows(status: TreeStatus) -> list[dict[str, Any]]:
    """把工作树实测结果渲染成文件清单 JSONL 行（含基线比对状态）。"""
    rows: list[dict[str, Any]] = []
    registered = {item.path: item.baseline_sha256 for item in _REGISTERED_CACHE}
    for path in sorted(status.file_digests):
        computed = status.file_digests[path]
        baseline = registered.get(path, "")
        if path in status.modified:
            flag = "modified"
        elif path in status.extra:
            flag = "extra"
        elif baseline and computed == baseline:
            flag = "matched"
        else:
            flag = "unregistered"
        rows.append({
            "path": path,
            "computed_sha256": computed,
            "baseline_sha256": baseline,
            "size_bytes": status.file_sizes.get(path, 0),
            "match": bool(baseline) and computed == baseline,
            "status": flag,
        })
    return rows


def render_changelog_rows(entries: Sequence[ChangeLogEntry]) -> list[dict[str, Any]]:
    """把变更日志渲染成 CSV 行。"""
    return [entry.to_dict() for entry in entries]


def render_tag_text(
    tag: VersionTag,
    tree: TreeStatus,
    snapshot_check: Mapping[str, Any],
    dvc_check: Mapping[str, Any],
    duplicate_check: Mapping[str, Any],
    entries: Sequence[ChangeLogEntry],
    manifest_rows: Sequence[Mapping[str, Any]],
    next_version: str,
    acceptance_text: str,
) -> str:
    """渲染主产物 ``054_tag.txt``：人可读、字段齐全、含验收标准回写。"""
    lines: list[str] = []
    lines.append("=" * 72)
    lines.append(f"VERSION TAG RECORD · step {STEP_NUM:03d} · {SLUG}")
    lines.append("=" * 72)
    lines.append(f"schema_version      : {tag.schema_version}")
    lines.append(f"tag_name            : {tag.tag_name}")
    lines.append(f"semantic_version    : {tag.semantic_version}")
    lines.append(f"derived_next_version: {next_version}")
    lines.append(f"created_at          : {tag.created_at}")
    lines.append(f"commit_fingerprint  : {tag.commit_fingerprint}")
    lines.append(f"environment_snapshot_ref : {tag.environment_snapshot_ref}")
    lines.append(f"snapshot_ref_status : {snapshot_check.get('status', '')}")
    lines.append(f"upstream_053_status : {tag.upstream_053_status}")
    lines.append(f"dvc_status          : {tag.dvc_status}")
    lines.append(f"description         : {tag.description}")
    lines.append(f"data_origin         : {tag.data_origin}")
    lines.append("-" * 72)
    lines.append("WORKING TREE (逐文件 SHA-256 与登记基线比对)")
    lines.append(f"label               : {tree.label}")
    lines.append(f"total_registered    : {tree.total_registered}")
    lines.append(f"total_observed      : {tree.total_observed}")
    lines.append(f"modified            : {tree.modified}")
    lines.append(f"missing             : {tree.missing}")
    lines.append(f"extra               : {tree.extra}")
    for row in manifest_rows:
        lines.append(
            f"  [{row['status']:<12}] {row['path']} "
            f"computed={row['computed_sha256']} "
            f"baseline={row['baseline_sha256'] or '-'}"
        )
    lines.append(f"file_manifest_digest: {tag.file_manifest_digest}")
    lines.append("-" * 72)
    lines.append("ENVIRONMENT SNAPSHOT REFERENCE")
    lines.append(f"resolved            : {snapshot_check.get('resolved', False)}")
    lines.append(f"registry_size       : {snapshot_check.get('registry_size', 0)}")
    matched = snapshot_check.get("matched_entry")
    if matched:
        lines.append(f"matched_snapshot_id : {matched.get('snapshot_id', '')}")
        lines.append(f"matched_sha256      : {matched.get('sha256', '')}")
        lines.append(f"matched_python      : {matched.get('python_version', '')}")
    lines.append("-" * 72)
    lines.append("DVC / DATA SYNC")
    lines.append(f"applicable          : {dvc_check.get('applicable', False)}")
    lines.append(f"status              : {dvc_check.get('status', '')}")
    lines.append(f"checked             : {dvc_check.get('checked', 0)}")
    lines.append(f"mismatches          : {dvc_check.get('mismatches', [])}")
    lines.append("-" * 72)
    lines.append("UNIQUENESS / DUPLICATE DETECTION")
    lines.append(f"duplicate           : {duplicate_check.get('duplicate', False)}")
    lines.append(f"checked_previous    : {duplicate_check.get('checked_previous', 0)}")
    lines.append(f"reasons             : {duplicate_check.get('reasons', [])}")
    lines.append("-" * 72)
    lines.append(f"CHANGE LOG ({len(entries)} entries)")
    for entry in entries:
        lines.append(f"  {entry.change_id} [{entry.category}] {entry.path} "
                     f"{entry.old_sha256[:12]} -> {entry.new_sha256[:12]} "
                     f"{entry.detail}")
    lines.append("-" * 72)
    lines.append("CONTENT FINGERPRINT (canonical JSON + SHA-256, 可复核重算)")
    lines.append(f"content_fingerprint : {tag.content_fingerprint}")
    lines.append(f"change_count        : {tag.change_count}")
    lines.append("-" * 72)
    lines.append("ACCEPTANCE CRITERIA (回写自 steps_data.py)")
    lines.append(f"  {acceptance_text}")
    lines.append("NOTE: 本记录为版本标签的程序化校验与登记，不代替真实 git 提交/打标签；")
    lines.append("      SHA-256 比对为本地内容寻址核验，不等于联网核实。")
    lines.append("=" * 72)
    return "\n".join(lines) + "\n"


def render_tag_json_payload(
    tag: VersionTag,
    tree: TreeStatus,
    snapshot_check: Mapping[str, Any],
    dvc_check: Mapping[str, Any],
    duplicate_check: Mapping[str, Any],
    schema_check: Mapping[str, Any],
    next_version: str,
    entries: Sequence[ChangeLogEntry],
) -> dict[str, Any]:
    """渲染结构化 ``054_tag.json``，字段与 to_dict 完全一致并附核验视图。"""
    payload = tag.to_dict()
    payload["spec_duty"] = spec_of(STEP_NUM).duty
    payload["spec_acceptance"] = spec_of(STEP_NUM).acceptance
    payload["generated_at"] = io.utc_now_iso()
    payload["derived_next_version"] = next_version
    payload["working_tree"] = tree.to_dict()
    payload["snapshot_reference_check"] = dict(snapshot_check)
    payload["dvc_check"] = dict(dvc_check)
    payload["duplicate_check"] = dict(duplicate_check)
    payload["schema_check"] = dict(schema_check)
    payload["changelog"] = [entry.to_dict() for entry in entries]
    return payload


def render_tag_markdown(
    tag: VersionTag,
    tree: TreeStatus,
    snapshot_check: Mapping[str, Any],
    dvc_check: Mapping[str, Any],
    entries: Sequence[ChangeLogEntry],
    manifest_rows: Sequence[Mapping[str, Any]],
) -> str:
    """渲染 ``054_tag.md``：Markdown 表格化视图，便于人工复核。"""
    lines: list[str] = []
    lines.append(f"# 步骤 {STEP_NUM:03d} · {SLUG} 版本标签")
    lines.append("")
    lines.append("> 本文件由程序基于真实输入与逐文件 SHA-256 复算生成，不手写结论。")
    lines.append("")
    lines.append("## 1. 标签字段")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["tag_name", tag.tag_name],
         ["semantic_version", tag.semantic_version],
         ["created_at", tag.created_at],
         ["commit_fingerprint", tag.commit_fingerprint],
         ["environment_snapshot_ref", tag.environment_snapshot_ref],
         ["snapshot_ref_status", snapshot_check.get("status", "")],
         ["upstream_053_status", tag.upstream_053_status],
         ["dvc_status", tag.dvc_status],
         ["description", tag.description],
         ["content_fingerprint", tag.content_fingerprint],
         ["file_manifest_digest", tag.file_manifest_digest]]))
    lines.append("## 2. 工作树干净校验（逐文件 SHA-256）")
    lines.append("")
    lines.append(f"- 判定：`{tree.label}`；登记 {tree.total_registered} 个，"
                 f"实测 {tree.total_observed} 个，异常 {tree.issue_count} 项")
    lines.append("")
    lines.append(io.markdown_table(
        ["path", "computed_sha256", "baseline_sha256", "status"],
        [[row["path"], row["computed_sha256"], row["baseline_sha256"] or "-",
          row["status"]] for row in manifest_rows]))
    lines.append("## 3. 环境快照引用 / DVC 同步")
    lines.append("")
    lines.append(io.markdown_table(
        ["项", "状态", "明细"],
        [["snapshot_ref", snapshot_check.get("status", ""),
          f"registry_size={snapshot_check.get('registry_size', 0)}"],
         ["dvc", dvc_check.get("status", ""),
          f"applicable={dvc_check.get('applicable', False)} "
          f"checked={dvc_check.get('checked', 0)}"]]))
    lines.append("## 4. 变更日志")
    lines.append("")
    lines.append(io.markdown_table(
        ["change_id", "category", "path", "old", "new", "detail"],
        [[e.change_id, e.category, e.path, e.old_sha256[:12],
          e.new_sha256[:12], e.detail] for e in entries]))
    lines.append("## 5. 说明")
    lines.append("")
    lines.append("- 标签名/语义版本/提交指纹/说明均来自输入材料；程序只做结构化与校验。")
    lines.append("- 逐文件 SHA-256 为本地内容寻址比对，未登记变更/缺失/多余一律判 dirty 并拦截。")
    lines.append("- 053 可选上游缺失时如实标为 unavailable，不伪造上游内容。")
    lines.append("")
    return "\n".join(lines) + "\n"


def render_verification_payload(
    tree: TreeStatus,
    dirty_tree: TreeStatus,
    dirty_intercepted: bool,
    dangling_check: Mapping[str, Any],
    dvc_not_applicable_check: Mapping[str, Any],
    duplicate_positive: Mapping[str, Any],
    fingerprint_check: Mapping[str, Any],
    schema_check: Mapping[str, Any],
    upstream_status: str,
) -> dict[str, Any]:
    """渲染 ``054_verification.json``：集中记录 clean/dirty 双分支与核验证据。"""
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "clean_branch": tree.to_dict(),
        "dirty_branch": dirty_tree.to_dict(),
        "dirty_intercepted": dirty_intercepted,
        "dirty_issue_classes": {
            "modified": len(dirty_tree.modified),
            "missing": len(dirty_tree.missing),
            "extra": len(dirty_tree.extra),
        },
        "dangling_snapshot_probe": dict(dangling_check),
        "dvc_not_applicable_probe": dict(dvc_not_applicable_check),
        "duplicate_positive_probe": dict(duplicate_positive),
        "fingerprint_recompute": dict(fingerprint_check),
        "schema_check": dict(schema_check),
        "upstream_053_status": upstream_status,
        "note": "clean 分支通过并生成标签；dirty 分支被 guard_clean_tree 拦截，未生成任何标签",
    }


def render_selftest_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """渲染 ``054_self_test.json``。"""
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": [dict(c) for c in cases],
    }


# 渲染文件清单时需要登记基线的映射，由 execute 在写产物前注入。
_REGISTERED_CACHE: list[VersionedFile] = []


# ---------------------------------------------------------------------------
# 6. 确定性自测：≥40 用例、含已知参考值、覆盖 clean/dirty 双分支
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0 and isinstance(actual, (int, float)) and \
            isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _raises(fn: Any, exc: type[BaseException]) -> bool:
    try:
        fn()
    except exc:
        return True
    return False


def _semver_tuple(text: str) -> tuple[int, int, int, str, str]:
    sv = parse_semver(text)
    return (sv.major, sv.minor, sv.patch, sv.prerelease, sv.build)


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性自测；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))

    # 语义化版本解析（已知参考值）
    cases.append(_case("semver_simple", _semver_tuple("1.2.3"),
                       (1, 2, 3, "", "")))
    cases.append(_case("semver_v_prefix", _semver_tuple("v2.0.0"),
                       (2, 0, 0, "", "")))
    cases.append(_case("semver_pre_build",
                       _semver_tuple("0.1.0-alpha.1+build.7"),
                       (0, 1, 0, "alpha.1", "build.7")))
    cases.append(_case("semver_reject_two_segments",
                       _raises(lambda: parse_semver("1.2"), VersionParseError), True))
    cases.append(_case("semver_reject_four_segments",
                       _raises(lambda: parse_semver("1.2.3.4"), VersionParseError), True))
    cases.append(_case("semver_reject_leading_zero",
                       _raises(lambda: parse_semver("01.2.3"), VersionParseError), True))
    cases.append(_case("semver_reject_negative",
                       _raises(lambda: parse_semver("1.2.-3"), VersionParseError), True))
    cases.append(_case("semver_format_roundtrip",
                       format_semver(parse_semver("1.2.3-alpha+meta")),
                       "1.2.3-alpha+meta"))
    cases.append(_case("semver_compare_numeric",
                       compare_semver(parse_semver("1.10.0"), parse_semver("1.9.0")), 1))
    cases.append(_case("semver_compare_prerelease_lower",
                       compare_semver(parse_semver("1.0.0-alpha"), parse_semver("1.0.0")), -1))
    cases.append(_case("semver_compare_prerelease_numeric",
                       compare_semver(parse_semver("1.0.0-alpha.2"),
                                      parse_semver("1.0.0-alpha.10")), -1))
    cases.append(_case("semver_compare_equal_build_ignored",
                       compare_semver(parse_semver("1.0.0+a"), parse_semver("1.0.0+b")), 0))

    # 版本 bump 规则（已知参考值）
    cases.append(_case("bump_major", bump_semver(parse_semver("1.2.3"), "major").to_str(),
                       "2.0.0"))
    cases.append(_case("bump_minor", bump_semver(parse_semver("1.2.3"), "minor").to_str(),
                       "1.3.0"))
    cases.append(_case("bump_patch", bump_semver(parse_semver("1.2.3"), "patch").to_str(),
                       "1.2.4"))
    cases.append(_case("bump_minor_from_001",
                       bump_semver(parse_semver("0.0.1"), "minor").to_str(), "0.1.0"))
    cases.append(_case("bump_patch_drops_prerelease",
                       bump_semver(parse_semver("1.2.3-rc.1"), "patch").to_str(), "1.2.4"))
    cases.append(_case("bump_invalid_level",
                       _raises(lambda: bump_semver(parse_semver("1.2.3"), "huge"),
                               VersionParseError), True))

    # 标签名 / 十六进制 / 时间戳校验
    cases.append(_case("tag_name_valid", validate_tag_name("v0.1-experiment"), True))
    cases.append(_case("tag_name_reject_space", validate_tag_name("bad tag"), False))
    cases.append(_case("tag_prefix", parse_tag_version_prefix("v0.1-experiment"), (0, 1)))
    cases.append(_case("hex64_valid", validate_sha256("a" * 64), True))
    cases.append(_case("hex64_reject_short", validate_sha256("a" * 63), False))
    cases.append(_case("hex40_valid", validate_commit_fingerprint("b" * 40), True))
    cases.append(_case("hex40_reject_upper", validate_commit_fingerprint("B" * 40), False))
    cases.append(_case("timestamp_valid", validate_timestamp("2026-11-15T09:30:00Z"), True))
    cases.append(_case("timestamp_reject", validate_timestamp("2026/11/15"), False))
    cases.append(_case("path_valid", validate_path("src/pipeline.py"), True))
    cases.append(_case("path_reject_traversal", validate_path("../secret.txt"), False))

    # SHA-256 已知参考值（标准测试向量）
    cases.append(_case("sha256_abc_known_value", sha256_hex("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_empty_known_value", sha256_hex(""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("normalize_text", normalize_text("  a\t b  \n c "), "a b c"))
    cases.append(_case("canonical_deterministic",
                       canonical_json({"b": 2, "a": 1}), '{"a":1,"b":2}'))
    cases.append(_case("canonical_roundtrip",
                       json.loads(canonical_json({"x": [1, 2]})), {"x": [1, 2]}))

    # dataclass JSON 往返一致
    semantic = SemanticVersion(1, 2, 3, "rc.1", "build.9")
    cases.append(_case("roundtrip_semanticversion",
                       SemanticVersion.from_dict(semantic.to_dict()).to_dict(),
                       semantic.to_dict()))
    snapshot = SnapshotEntry("ENV-1", "2026-11-15T08:00:00Z", "3.13.14",
                             "Windows", 20261115, "x86_64", "c" * 64)
    cases.append(_case("roundtrip_snapshotentry",
                       SnapshotEntry.from_dict(snapshot.to_dict()).to_dict(),
                       snapshot.to_dict()))
    versioned = VersionedFile("src/a.py", "d" * 64, 12)
    cases.append(_case("roundtrip_versionedfile",
                       VersionedFile.from_dict(versioned.to_dict()).to_dict(),
                       versioned.to_dict()))
    working = WorkingFile("src/a.py", "print(1)\n")
    cases.append(_case("roundtrip_workingfile",
                       WorkingFile.from_dict(working.to_dict()).to_dict(),
                       working.to_dict()))
    dvc_file = DvcDataFile("data/a.csv", "e" * 64, 30)
    cases.append(_case("roundtrip_dvcdatafile",
                       DvcDataFile.from_dict(dvc_file.to_dict()).to_dict(),
                       dvc_file.to_dict()))
    sync = DvcSyncEntry("data/a.csv", "e" * 64, "synced", "s3://bucket")
    cases.append(_case("roundtrip_dvcsyncentry",
                       DvcSyncEntry.from_dict(sync.to_dict()).to_dict(),
                       sync.to_dict()))
    prev = PreviousTag("v0.0.1-init", "0.0.1", "2026-11-10T10:00:00Z",
                       "f" * 40, "ENV-0", "a" * 64,
                       [{"path": "src/a.py", "sha256": "d" * 64}])
    cases.append(_case("roundtrip_previoustag",
                       PreviousTag.from_dict(prev.to_dict()).to_dict(),
                       prev.to_dict()))
    tree = TreeStatus(False, ["p"], ["q"], ["r"], {"p": "1"}, {"p": 3}, 2, 2)
    cases.append(_case("roundtrip_treestatus",
                       TreeStatus.from_dict(tree.to_dict()).to_dict(),
                       tree.to_dict()))
    change = ChangeLogEntry("CHG-0001", "added", "src/a.py", "", "a" * 64, "新增")
    cases.append(_case("roundtrip_changelogentry",
                       ChangeLogEntry.from_dict(change.to_dict()).to_dict(),
                       change.to_dict()))
    tag = VersionTag("v0.1-experiment", "0.1.0", "2026-11-15T09:30:00Z",
                     "3" * 40, "ENV-1",
                     [{"path": "src/a.py", "sha256": "a" * 64}], "b" * 64,
                     3, "基线标签", "c" * 64, "synced", "unavailable",
                     SCHEMA_VERSION, "SYNTHETIC_SELFTEST")
    cases.append(_case("roundtrip_versiontag",
                       VersionTag.from_dict(tag.to_dict()).to_dict(),
                       tag.to_dict()))
    dirty = DirtySample([versioned], [working], "分支样本")
    cases.append(_case("roundtrip_dirtysample",
                       DirtySample.from_dict(dirty.to_dict()).to_dict(),
                       dirty.to_dict()))
    tin = TagInput(step=54, synthetic=True, notice=SELFTEST_NOTICE,
                   candidate={"tag_name": "v0.1-experiment"}, bump_level="minor",
                   registered_baseline=[versioned.to_dict()],
                   working_tree=[working.to_dict()],
                   snapshot_registry=[snapshot.to_dict()],
                   previous_tags=[prev.to_dict()], dvc={"declared": False},
                   dirty_sample=dirty.to_dict())
    cases.append(_case("roundtrip_taginput",
                       TagInput.from_dict(tin.to_dict()).to_dict(),
                       tin.to_dict()))

    # 工作树干净校验：clean / modified / missing / extra 四分支
    reg_clean = [
        VersionedFile("a.py", compute_file_digest("A\n")),
        VersionedFile("b.py", compute_file_digest("B\n")),
    ]
    wk_clean = [WorkingFile("a.py", "A\n"), WorkingFile("b.py", "B\n")]
    clean_status = check_working_tree_clean(reg_clean, wk_clean)
    cases.append(_case("tree_clean_branch", clean_status.clean, True))
    cases.append(_case("tree_clean_no_issues", clean_status.issue_count, 0))
    cases.append(_case("tree_clean_digest_match",
                       clean_status.file_digests["a.py"], compute_file_digest("A\n")))
    wk_modified = [WorkingFile("a.py", "A\n"), WorkingFile("b.py", "B_changed\n")]
    mod_status = check_working_tree_clean(reg_clean, wk_modified)
    cases.append(_case("tree_modified_branch", mod_status.clean, False))
    cases.append(_case("tree_modified_list", mod_status.modified, ["b.py"]))
    wk_missing = [WorkingFile("a.py", "A\n")]
    miss_status = check_working_tree_clean(reg_clean, wk_missing)
    cases.append(_case("tree_missing_branch", miss_status.missing, ["b.py"]))
    wk_extra = [WorkingFile("a.py", "A\n"), WorkingFile("b.py", "B\n"),
                WorkingFile("c.py", "C\n")]
    extra_status = check_working_tree_clean(reg_clean, wk_extra)
    cases.append(_case("tree_extra_branch", extra_status.extra, ["c.py"]))

    # 打标签闸门：clean 放行，dirty 拦截
    cases.append(_case("guard_clean_passes", guard_clean_tree(clean_status), True))
    cases.append(_case("guard_dirty_intercepts",
                       _raises(lambda: guard_clean_tree(mod_status),
                               WorkingTreeDirtyError), True))

    # 环境快照引用：命中 / 悬空
    registry = [SnapshotEntry("ENV-1", "2026-11-15T08:00:00Z", "3.13.14",
                              "Windows", 20261115, "x86_64", "c" * 64)]
    resolved = validate_snapshot_reference("ENV-1", registry)
    cases.append(_case("snapshot_resolved", resolved["resolved"], True))
    dangling = validate_snapshot_reference("ENV-GHOST", registry)
    cases.append(_case("snapshot_dangling", dangling["status"], "dangling"))
    cases.append(_case("snapshot_dangling_no_entry",
                       dangling["matched_entry"], None))

    # DVC 同步：synced / not_applicable / out_of_sync
    dvc_ok = validate_dvc_sync(
        True, [DvcDataFile("data/a.csv", "e" * 64, 30)],
        [DvcSyncEntry("data/a.csv", "e" * 64, "synced", "s3://bucket")])
    cases.append(_case("dvc_synced", dvc_ok["status"], "synced"))
    dvc_na = validate_dvc_sync(False, [], [])
    cases.append(_case("dvc_not_applicable", dvc_na["status"], "not_applicable"))
    dvc_bad = validate_dvc_sync(
        True, [DvcDataFile("data/a.csv", "e" * 64, 30)],
        [DvcSyncEntry("data/a.csv", "0" * 64, "synced", "s3://bucket")])
    cases.append(_case("dvc_hash_mismatch", dvc_bad["status"], "out_of_sync"))
    dvc_missing = validate_dvc_sync(
        True, [DvcDataFile("data/a.csv", "e" * 64, 30)], [])
    cases.append(_case("dvc_entry_missing", dvc_missing["mismatches"][0]["reason"],
                       "sync_entry_missing"))

    # 标签唯一性 / 重复检测
    base_tag = VersionTag("v0.1-experiment", "0.1.0",
                          "2026-11-15T09:30:00Z", "3" * 40, "ENV-1",
                          [{"path": "a.py", "sha256": "a" * 64}], "b" * 64,
                          1, "说明", "c" * 64, "synced")
    no_dup = detect_duplicate_tag(base_tag,
                                  [PreviousTag("v0.0.1-init", "0.0.1",
                                               "2026-11-10T10:00:00Z", "f" * 40,
                                               "ENV-0", "a" * 64)])
    cases.append(_case("duplicate_none", no_dup["duplicate"], False))
    name_dup = detect_duplicate_tag(base_tag,
                                    [PreviousTag("v0.1-experiment", "0.0.1",
                                                 "2026-11-10T10:00:00Z", "f" * 40,
                                                 "ENV-0", "a" * 64)])
    cases.append(_case("duplicate_by_name", name_dup["duplicate"], True))
    fp_dup = detect_duplicate_tag(base_tag,
                                  [PreviousTag("v9.9.9", "9.9.9",
                                               "2026-11-10T10:00:00Z", "f" * 40,
                                               "ENV-0", "c" * 64)])
    cases.append(_case("duplicate_by_fingerprint", fp_dup["duplicate"], True))

    # 内容规范化指纹可复核重算
    source = base_tag.fingerprint_source()
    fp1 = compute_tag_fingerprint(base_tag)
    fp2 = recompute_fingerprint(source)
    cases.append(_case("fingerprint_recompute_equal", fp1, fp2))
    cases.append(_case("fingerprint_is_sha256", validate_sha256(fp1), True))
    changed = dict(source)
    changed["description"] = "改动后的说明"
    cases.append(_case("fingerprint_changes_on_edit",
                       recompute_fingerprint(changed) != fp1, True))

    # 变更日志与版本推导
    prev_manifest = [{"path": "a.py", "sha256": "a" * 64},
                     {"path": "gone.py", "sha256": "b" * 64}]
    curr_manifest = [{"path": "a.py", "sha256": "a" * 64},
                     {"path": "new.py", "sha256": "c" * 64}]
    log = build_changelog(prev_manifest, curr_manifest, "0.0.1", "0.1.0", "ENV-1")
    categories = [e.category for e in log]
    cases.append(_case("changelog_has_added", "added" in categories, True))
    cases.append(_case("changelog_has_removed", "removed" in categories, True))
    cases.append(_case("changelog_has_unchanged", "unchanged" in categories, True))
    cases.append(_case("changelog_has_version_bump", "version_bump" in categories, True))
    cases.append(_case("changelog_ids_unique",
                       len({e.change_id for e in log}), len(log)))
    next_v = derive_next_version([PreviousTag("v0.0.1-init", "0.0.1",
                                              "2026-11-10T10:00:00Z", "f" * 40,
                                              "ENV-0", "a" * 64)], "minor")
    cases.append(_case("derive_next_version", next_v, "0.1.0"))
    cases.append(_case("derive_next_version_empty",
                       derive_next_version([], "major"), "1.0.0"))

    # 文件清单构建与 schema 校验
    manifest = build_file_manifest([WorkingFile("b.py", "B\n"),
                                    WorkingFile("a.py", "A\n")])
    cases.append(_case("manifest_sorted", [r["path"] for r in manifest],
                       ["a.py", "b.py"]))
    cases.append(_case("manifest_digest_stable",
                       file_manifest_digest(manifest),
                       file_manifest_digest(list(reversed(manifest)))))
    good_schema = validate_tag_schema(base_tag)
    cases.append(_case("schema_valid", good_schema["valid"], True))
    bad_tag = VersionTag.from_dict(base_tag.to_dict())
    bad_tag.tag_name = ""
    cases.append(_case("schema_missing_field",
                       "tag_name" in validate_tag_schema(bad_tag)["missing"], True))
    bad_fp = VersionTag.from_dict(base_tag.to_dict())
    bad_fp.commit_fingerprint = "xyz"
    cases.append(_case("schema_bad_format",
                       "commit_fingerprint" in
                       validate_tag_schema(bad_fp)["format_issues"], True))
    return cases


# ---------------------------------------------------------------------------
# 7. 步骤主体
# ---------------------------------------------------------------------------


class Step054(Step):
    """054 version_tag：真实的工作树校验、快照引用、DVC 同步与标签登记。"""

    SPEC_NUM = 54  # 与 steps_data.py 的 num=54 对应（审计按字面量校验）
    requires_human = False
    description = ("校验工作树干净、环境快照引用、DVC 同步，生成带语义化版本、"
                   "文件 SHA-256 清单与内容指纹的可复核版本标签记录")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.data: TagInput | None = None
        self.registered: list[VersionedFile] = []
        self.working: list[WorkingFile] = []
        self.snapshots: list[SnapshotEntry] = []
        self.previous: list[PreviousTag] = []
        self.dvc_files: list[DvcDataFile] = []
        self.dvc_sync: list[DvcSyncEntry] = []
        self.dirty: DirtySample | None = None
        self.tree: TreeStatus | None = None
        self.dirty_tree: TreeStatus | None = None
        self.dirty_intercepted = False
        self.snapshot_check: dict[str, Any] = {}
        self.dangling_check: dict[str, Any] = {}
        self.dvc_check: dict[str, Any] = {}
        self.dvc_na_check: dict[str, Any] = {}
        self.duplicate_check: dict[str, Any] = {}
        self.duplicate_positive: dict[str, Any] = {}
        self.fingerprint_check: dict[str, Any] = {}
        self.schema_check: dict[str, Any] = {}
        self.next_version = ""
        self.entries: list[ChangeLogEntry] = []
        self.manifest_rows: list[dict[str, Any]] = []
        self.tag: VersionTag | None = None
        self.upstream_status = "unavailable"
        self.upstream_crosscheck = "not_performed"
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.data = load_tag_input(self.ctx)
        data = self.data
        self.registered = _to_versioned_files(data.registered_baseline)
        self.working = _to_working_files(data.working_tree)
        self.snapshots = _to_snapshot_entries(data.snapshot_registry)
        self.previous = _to_previous_tags(data.previous_tags)
        self.dvc_files = _to_dvc_data_files(data.dvc.get("data_files", []))
        self.dvc_sync = _to_dvc_sync_entries(data.dvc.get("sync_state", []))
        self.dirty = DirtySample.from_dict(data.dirty_sample)
        self._resolve_upstream()

    def _resolve_upstream(self) -> None:
        """与 053 可选上游交叉核对：存在则读取快照登记，缺失如实记录。"""
        view = self.ctx.upstream(UPSTREAM_SNAPSHOT_NUM, optional=True)
        if view is None:
            self.upstream_status = "unavailable"
            self.upstream_crosscheck = "缺失（053 产物不可用，未伪造上游内容）"
            return
        self.upstream_status = "available"
        try:
            payload = view.json()
        except (OSError, ValueError) as exc:
            self.upstream_crosscheck = f"读取失败：{type(exc).__name__}"
            return
        upstream_ids: set[str] = set()
        if isinstance(payload, Mapping):
            for key in ("snapshot_id", "id"):
                if payload.get(key):
                    upstream_ids.add(str(payload[key]))
            for row in payload.get("snapshots", []):
                if isinstance(row, Mapping) and row.get("snapshot_id"):
                    upstream_ids.add(str(row["snapshot_id"]))
        ref = str(self.data.candidate.get("environment_snapshot_ref", ""))
        self.upstream_crosscheck = (
            "引用命中上游快照登记" if ref in upstream_ids
            else "引用未出现在上游快照登记（如实记录）"
        )

    def _analyze(self) -> None:
        data = self.data
        assert data is not None
        # clean 分支：逐文件复算 SHA-256 与登记基线比对
        self.tree = check_working_tree_clean(self.registered, self.working)
        guard_clean_tree(self.tree)
        # dirty 分支：对故意构造的样本执行同一算法，验证拦截
        assert self.dirty is not None
        self.dirty_tree = check_working_tree_clean(
            self.dirty.registered_baseline, self.dirty.working_tree)
        try:
            guard_clean_tree(self.dirty_tree)
            self.dirty_intercepted = False
        except WorkingTreeDirtyError:
            self.dirty_intercepted = True

        ref = str(data.candidate.get("environment_snapshot_ref", ""))
        self.snapshot_check = validate_snapshot_reference(ref, self.snapshots)
        if not self.snapshot_check["resolved"]:
            raise SnapshotRefError(
                f"标签引用的环境快照 ID 悬空：{ref!r}（未命中快照登记）")
        # 悬空探针：用一个必然不存在的引用验证检测逻辑有效
        self.dangling_check = validate_snapshot_reference(
            "ENV-DANGLING-PROBE", self.snapshots)

        declared = bool(data.dvc.get("declared", False))
        self.dvc_check = validate_dvc_sync(declared, self.dvc_files, self.dvc_sync)
        if self.dvc_check["applicable"] and self.dvc_check["status"] != "synced":
            raise DvcSyncError(f"DVC 同步校验未通过：{self.dvc_check['mismatches']}")
        self.dvc_na_check = validate_dvc_sync(False, [], [])

        self.next_version = derive_next_version(self.previous, data.bump_level)
        manifest = build_file_manifest(self.working)
        prev_manifest = (self.previous[-1].file_manifest if self.previous else [])
        self.entries = build_changelog(
            prev_manifest, manifest,
            self.previous[-1].semantic_version if self.previous else "0.0.0",
            str(data.candidate.get("semantic_version", "")),
            ref,
        )

        origin = "SYNTHETIC_SELFTEST" if self.ctx.is_selftest else "RESEARCHER_INPUT"
        self.tag = VersionTag(
            tag_name=str(data.candidate.get("tag_name", "")),
            semantic_version=str(data.candidate.get("semantic_version", "")),
            created_at=str(data.candidate.get("created_at", "")),
            commit_fingerprint=str(data.candidate.get("commit_fingerprint", "")),
            environment_snapshot_ref=ref,
            file_manifest=manifest,
            file_manifest_digest=file_manifest_digest(manifest),
            change_count=len(self.entries),
            description=str(data.candidate.get("description", "")),
            content_fingerprint="",
            dvc_status=self.dvc_check["status"],
            upstream_053_status=self.upstream_status,
            schema_version=SCHEMA_VERSION,
            data_origin=origin,
        )
        self.tag.content_fingerprint = compute_tag_fingerprint(self.tag)

        self.duplicate_check = detect_duplicate_tag(self.tag, self.previous)
        if self.duplicate_check["duplicate"]:
            raise DuplicateTagError(
                f"标签重复：{self.duplicate_check['reasons']}")
        # 重复检测正例探针：构造一个必然重复的标签验证检测逻辑有效
        probe_tag = VersionTag.from_dict(self.tag.to_dict())
        probe_tag.tag_name = self.previous[0].tag_name if self.previous else ""
        self.duplicate_positive = detect_duplicate_tag(probe_tag, self.previous)

        self.fingerprint_check = {
            "stored": self.tag.content_fingerprint,
            "recomputed": recompute_fingerprint(self.tag.fingerprint_source()),
            "match": recompute_fingerprint(self.tag.fingerprint_source())
                     == self.tag.content_fingerprint,
        }
        if not self.fingerprint_check["match"]:
            raise FingerprintError("标签内容指纹重算不一致")
        self.schema_check = validate_tag_schema(self.tag)

    def _write(self) -> list[Path]:
        store = self.store
        tag = self.tag
        tree = self.tree
        assert tag is not None and tree is not None and self.data is not None
        self.selftest_results = self_test()

        global _REGISTERED_CACHE
        _REGISTERED_CACHE = list(self.registered)
        self.manifest_rows = render_file_manifest_rows(tree)

        written: list[Path] = []
        acceptance_text = self.spec.acceptance
        written.append(store.write_text(
            ARTIFACT_TXT,
            render_tag_text(tag, tree, self.snapshot_check, self.dvc_check,
                            self.duplicate_check, self.entries,
                            self.manifest_rows, self.next_version,
                            acceptance_text)))
        written.append(store.write_json(
            ARTIFACT_JSON,
            render_tag_json_payload(tag, tree, self.snapshot_check,
                                    self.dvc_check, self.duplicate_check,
                                    self.schema_check, self.next_version,
                                    self.entries)))
        written.append(store.write_text(
            ARTIFACT_MD,
            render_tag_markdown(tag, tree, self.snapshot_check,
                                self.dvc_check, self.entries,
                                self.manifest_rows)))
        written.append(store.write_csv(
            ARTIFACT_CSV, render_changelog_rows(self.entries),
            fieldnames=["change_id", "category", "path", "old_sha256",
                        "new_sha256", "detail"]))
        written.append(store.write_jsonl(ARTIFACT_MANIFEST, self.manifest_rows))
        written.append(store.write_json(
            ARTIFACT_CHANGELOG, {
                "step": STEP_NUM,
                "from_version": (self.previous[-1].semantic_version
                                 if self.previous else "0.0.0"),
                "to_version": tag.semantic_version,
                "count": len(self.entries),
                "entries": [e.to_dict() for e in self.entries],
            }))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_selftest_payload(self.selftest_results)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(
                tree, self.dirty_tree, self.dirty_intercepted,
                self.dangling_check, self.dvc_na_check,
                self.duplicate_positive, self.fingerprint_check,
                self.schema_check, self.upstream_status)))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream_optional=UPSTREAM_SNAPSHOT_NUM)
        self._load()
        self._analyze()
        written = self._write()
        tag = self.tag
        tree = self.tree
        assert tag is not None and tree is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "tag_name": tag.tag_name,
                "semantic_version": tag.semantic_version,
                "derived_next_version": self.next_version,
                "tree_clean": tree.clean,
                "tree_issue_count": tree.issue_count,
                "dirty_sample_blocked": self.dirty_intercepted,
                "dirty_issue_classes": {
                    "modified": len(self.dirty_tree.modified) if self.dirty_tree else 0,
                    "missing": len(self.dirty_tree.missing) if self.dirty_tree else 0,
                    "extra": len(self.dirty_tree.extra) if self.dirty_tree else 0,
                },
                "snapshot_ref_resolved": self.snapshot_check["resolved"],
                "dvc_status": tag.dvc_status,
                "upstream_053_status": self.upstream_status,
                "upstream_053_crosscheck": self.upstream_crosscheck,
                "duplicate": self.duplicate_check["duplicate"],
                "content_fingerprint": tag.content_fingerprint,
                "file_manifest_digest": tag.file_manifest_digest,
                "file_count": len(tag.file_manifest),
                "changelog_count": len(self.entries),
                "schema_valid": self.schema_check["valid"],
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
            },
            note="标签字段、纳入文件、快照登记、前序标签与 DVC 声明均来自输入材料；"
                 "程序只做逐文件 SHA-256 复算、快照引用解析、DVC 同步核验与多格式登记",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 054 的验收标准逐条转成可复核断言（全部基于产物/真实复算）。"""
        tag = self.tag
        tree = self.tree
        checks: list[Check] = []
        if tag is None or tree is None:
            return [Check("tag_and_tree_loaded", False, "标签或工作树状态未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_TXT)
            except (FileNotFoundError, OSError):
                report_text = ""

        # 1. 工作树干净（验收核心）
        checks.append(Check(
            "working_tree_clean",
            tree.clean and tree.issue_count == 0,
            f"工作树判定 {tree.label}，异常 {tree.issue_count} 项 "
            f"(modified={tree.modified} missing={tree.missing} extra={tree.extra})",
            ARTIFACT_VERIFICATION))
        # 2. 每个纳入文件实测哈希与登记基线一致
        matched = sum(1 for row in self.manifest_rows if row["match"])
        checks.append(Check(
            "every_file_hash_matches_baseline",
            bool(self.manifest_rows) and matched == len(self.manifest_rows),
            f"{matched}/{len(self.manifest_rows)} 个文件实测 SHA-256 与登记基线一致",
            ARTIFACT_MANIFEST))
        # 3. 环境快照引用命中登记（非悬空）
        checks.append(Check(
            "environment_snapshot_ref_resolved",
            bool(self.snapshot_check.get("resolved")) and
            self.snapshot_check.get("status") == "resolved",
            f"引用 {tag.environment_snapshot_ref} 状态 "
            f"{self.snapshot_check.get('status')}，登记条数 "
            f"{self.snapshot_check.get('registry_size')}",
            ARTIFACT_JSON))
        # 4. 标签必含环境快照引用字段
        checks.append(Check(
            "tag_declares_snapshot_reference",
            bool(tag.environment_snapshot_ref) and
            tag.environment_snapshot_ref in (report_text or ""),
            "标签 schema 含 environment_snapshot_ref 且主产物回写该引用",
            ARTIFACT_TXT))
        # 5. 内容规范化指纹可复核重算一致
        checks.append(Check(
            "content_fingerprint_recomputed",
            bool(self.fingerprint_check.get("match")) and
            validate_sha256(tag.content_fingerprint),
            f"指纹重算 {self.fingerprint_check.get('recomputed', '')[:16]}… "
            f"与写入值一致",
            ARTIFACT_JSON))
        # 6. 标签唯一性（无重复）
        checks.append(Check(
            "tag_unique_no_duplicate",
            not self.duplicate_check.get("duplicate", True),
            f"与前序 {self.duplicate_check.get('checked_previous', 0)} 个标签比对，"
            f"重复原因 {self.duplicate_check.get('reasons', [])}",
            ARTIFACT_JSON))
        # 7. 语义版本合法且与 bump 推导一致
        semver_ok = False
        try:
            parse_semver(tag.semantic_version)
            semver_ok = True
        except VersionParseError:
            semver_ok = False
        checks.append(Check(
            "semantic_version_valid_and_derived",
            semver_ok and tag.semantic_version == self.next_version,
            f"semantic_version={tag.semantic_version}, "
            f"derive_next_version={self.next_version}",
            ARTIFACT_JSON))
        # 8. 标签名与语义版本 major.minor 交叉核对
        prefix_ok = False
        try:
            parsed = parse_semver(tag.semantic_version)
            prefix_ok = parse_tag_version_prefix(tag.tag_name) == \
                (parsed.major, parsed.minor)
        except (VersionParseError, ValueError):
            prefix_ok = False
        checks.append(Check(
            "tag_name_version_prefix_consistent",
            validate_tag_name(tag.tag_name) and prefix_ok,
            f"tag_name={tag.tag_name} 与 semantic_version={tag.semantic_version} "
            "major.minor 一致",
            ARTIFACT_TXT))
        # 9. 提交指纹格式合法
        checks.append(Check(
            "commit_fingerprint_valid",
            validate_commit_fingerprint(tag.commit_fingerprint),
            "提交指纹为 40 位小写十六进制",
            ARTIFACT_TXT))
        # 10. 标签 schema 字段齐全
        checks.append(Check(
            "tag_schema_complete",
            bool(self.schema_check.get("valid")),
            f"必填字段 {self.schema_check.get('field_count')} 项，"
            f"缺失 {self.schema_check.get('missing')}，"
            f"格式问题 {self.schema_check.get('format_issues')}",
            ARTIFACT_JSON))
        # 11. 文件清单 JSONL 行数与纳入文件数一致
        jsonl_rows = io.read_jsonl(self.store.resolve(ARTIFACT_MANIFEST)) \
            if self.store.exists(ARTIFACT_MANIFEST) else []
        checks.append(Check(
            "manifest_jsonl_row_count_matches",
            len(jsonl_rows) == len(tag.file_manifest),
            f"JSONL {len(jsonl_rows)} 行，纳入文件 {len(tag.file_manifest)} 个",
            ARTIFACT_MANIFEST))
        # 12. CSV 变更日志行数与条目数一致
        csv_rows = io.read_csv(self.store.resolve(ARTIFACT_CSV)) \
            if self.store.exists(ARTIFACT_CSV) else []
        checks.append(Check(
            "changelog_csv_row_count_matches",
            len(csv_rows) == len(self.entries),
            f"CSV {len(csv_rows)} 行，变更日志条目 {len(self.entries)} 条",
            ARTIFACT_CSV))
        # 13. 变更日志条目数达标且类别齐全
        categories = {e.category for e in self.entries}
        checks.append(Check(
            "changelog_has_required_categories",
            len(self.entries) >= DEFAULT_MIN_CHANGELOG_ENTRIES and
            {"version_bump", "snapshot_ref"}.issubset(categories),
            f"变更日志 {len(self.entries)} 条，类别 {sorted(categories)}",
            ARTIFACT_CHANGELOG))
        # 14. DVC 同步状态如实登记（声明则已同步，未声明则不适用）
        dvc_ok = tag.dvc_status in DVC_STATUS and (
            (self.dvc_check["applicable"] and self.dvc_check["status"] == "synced")
            or (not self.dvc_check["applicable"] and
                tag.dvc_status == "not_applicable"))
        checks.append(Check(
            "dvc_sync_status_recorded",
            dvc_ok,
            f"applicable={self.dvc_check['applicable']} "
            f"status={tag.dvc_status} checked={self.dvc_check['checked']}",
            ARTIFACT_VERIFICATION))
        # 15. 主产物回写验收标准
        checks.append(Check(
            "report_restates_acceptance_criteria",
            bool(report_text) and self.spec.acceptance[:10] in report_text,
            "主产物回写 steps_data.py 的验收标准，便于人工复核",
            ARTIFACT_TXT))
        # 16. 多格式产物齐全且非空
        needed = [ARTIFACT_TXT, ARTIFACT_JSON, ARTIFACT_MD, ARTIFACT_CSV,
                  ARTIFACT_MANIFEST, ARTIFACT_CHANGELOG,
                  ARTIFACT_SELFTEST, ARTIFACT_VERIFICATION]
        existing = sum(1 for name in needed if self.store.exists(name))
        checks.append(Check(
            "all_rendered_formats_present",
            existing == len(needed),
            f"多格式产物 {existing}/{len(needed)} 存在（txt/json/md/csv/jsonl/…）",
            ARTIFACT_JSON))
        # 17. 结构化 JSON 往返一致
        checks.append(Check(
            "tag_json_roundtrip",
            VersionTag.from_dict(tag.to_dict()).to_dict() == tag.to_dict(),
            "主标签 JSON 往返一致",
            ARTIFACT_JSON))
        # 18. clean/dirty 双分支覆盖且 dirty 被拦截
        checks.append(Check(
            "clean_dirty_branches_verified",
            tree.clean and self.dirty_tree is not None and
            (not self.dirty_tree.clean) and self.dirty_intercepted and
            len(self.dirty_tree.modified) > 0 and
            len(self.dirty_tree.missing) > 0 and
            len(self.dirty_tree.extra) > 0,
            f"clean={tree.clean}, dirty 三类异常 "
            f"(modified/missing/extra)={self.dirty_tree.issue_count if self.dirty_tree else 0}，"
            f"拦截={self.dirty_intercepted}",
            ARTIFACT_VERIFICATION))
        # 19. 内嵌自测全通过
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results) and
            all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step054


# ---------------------------------------------------------------------------
# 8. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 054 version_tag：工作树/快照/DVC 校验与版本标签登记")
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
