# -*- coding: utf-8 -*-
"""步骤 065/100 · data_backup（原始数据备份与校验和登记）。

规格（唯一来源：项目根 steps_data.py 的 num=65 条目，本模块不复制假规格）：
    职责  : 原始数据备份，计算校验和
    输入  : 039-064 产物（本实现读取 065_input.json 内嵌的待备份内容，并可选
            读取 064 完整性报告作为上游血缘）
    输出  : 备份 + 校验和清单
    产物  : outputs/065_backup_manifest.json
    验收  : 备份后哈希比对一致；异地/异介质一份；校验和登记

本模块做的是一件真实、有限、可验证的软件工作：把「待备份文件 + 介质/位置
声明」变成**逐文件真实读盘复制、复制后分块重算 SHA-256 并逐条比对、登记
校验和与聚合指纹、生成可被标准解析器读回的归档、从归档解包做恢复演练、
并对缺源/损坏/篡改做程序化检测**的备份清单。所有哈希都由本文件内联的分块
读盘内核计算，不复用内存字节充当磁盘结果。

它明确不做、也绝不伪装做的事：
    * 不把「只写了一份清单」当作「已完成备份」。每个源文件都会被真实复制到
      每一个介质目录下，复制后再对源与备份分别分块计算 SHA-256 并逐条比对，
      任一不一致即记录为不合格条目并列出。
    * 不把「同一目录复制两遍」当作「异地/异介质」。程序要求至少两个互异的
      介质/位置标识（标识精确去重且归一化编辑距离足够大），并要求至少一份
      异地（offsite）副本，且逐份校验备份文件真实存在、哈希一致。
    * 不把「登记过的校验和」当作「已核实」。校验和逐条可由磁盘重算复核，
      聚合清单指纹由排序后的条目字段确定性重算。
    * 不伪造文件类型。tarball/zip 归档由标准库 tarfile/zipfile 生成，能被
      同名标准解析器读回；恢复演练从归档解包并逐文件比对哈希。
    * 不代替研究者提供原始数据；不把合成自检材料冒充科研证据。自检模式
      每个产物都携带 data_origin=SYNTHETIC_SELFTEST 与合成声明。

模块自包含：除执行框架 research_agent.core / research_agent.io /
research_agent.spec 外不依赖第三方包。分块哈希、分块复制、内容解码、
路径规范化、介质互异判定、编辑距离、聚合指纹、校验和文件、tar/zip 归档、
恢复演练、篡改/缺源检测、多格式渲染与确定性自测，全部在本文件内用标准库
真实实现。可直接单跑：

    python 065_data_backup/s065_data_backup.py --self-test
    python 065_data_backup/s065_data_backup.py --list-tests
    python 065_data_backup/s065_data_backup.py --selftest
    python -m research_agent run 065 --selftest
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import sys
import tarfile
import tempfile
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（065_data_backup/），不是 Python 包。
# 加入项目根，使 `python 065_data_backup/s065_data_backup.py --self-test`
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

STEP_NUM = 65
SLUG = "data_backup"

# 主产物名必须等于 spec_of(65).artifact_rel（去掉 outputs/ 前缀）。
ARTIFACT_MANIFEST = "065_backup_manifest.json"
ARTIFACT_ENTRIES_CSV = "065_backup_entries.csv"
ARTIFACT_ENTRIES_JSONL = "065_backup_entries.jsonl"
ARTIFACT_CHECKSUMS_SHA = "065_checksums.sha256"
ARTIFACT_CHECKSUMS_JSON = "065_checksums.json"
ARTIFACT_ARCHIVE_META = "065_archives.json"
ARTIFACT_REPORT_MD = "065_backup_report.md"
ARTIFACT_SELFTEST = "065_self_test.json"
ARTIFACT_VERIFICATION = "065_verification.json"

INPUT_NAME = "065_input"
UPSTREAM_INTEGRITY_STEP = 64

# 方法学参数默认值：均可通过 ctx.config_value(key, default) 覆盖。
DEFAULT_CHUNK_SIZE = 65536
DEFAULT_MIN_MEDIA = 2
DEFAULT_MEDIA_MIN_DISTANCE = 2
DEFAULT_SOURCE_ROOT = "source"
DEFAULT_BACKUP_ROOT = "backups"
DEFAULT_ARCHIVE_ROOT = "archives"
DEFAULT_RESTORE_ROOT = "restore"

SUPPORTED_ENCODINGS = frozenset({"utf-8", "base64", "hex"})
ARCHIVE_FORMATS = ("tar.gz", "zip")
ENTRY_STATUSES = ("copied_verified", "hash_mismatch", "missing_source",
                  "missing_backup", "source_changed", "backup_changed")
ISSUE_SEVERITIES = ("error", "warning")
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

AGGREGATE_ALGORITHM = (
    "sha256 of sorted 'entry_id|media_id|source_sha256|backup_sha256|"
    "size_bytes|status' joined by newline"
)
SHA256SUM_HEADER_NOTE = (
    "每行格式：<小写 sha256>  两个空格  <相对 outputs 的备份路径>"
)

CSV_FIELDS = (
    "entry_id", "source_path", "backup_path", "media_id", "size_bytes",
    "source_sha256", "backup_sha256", "backed_up_at", "status", "hash_match",
)
MANIFEST_TOP_FIELDS = (
    "sources", "media", "entries", "checksums", "archives",
    "restore_drills", "conservation", "integrity", "data_origin",
)
ENTRY_REQUIRED_FIELDS = (
    "entry_id", "source_path", "backup_path", "media_id", "size_bytes",
    "source_sha256", "backup_sha256", "backed_up_at", "status", "hash_match",
)

SAFE_REL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-/]*$")
MEDIA_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]*$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
ABS_PATH_RE = re.compile(r"^[A-Za-z]:[/\\]")


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class BackupSchemaError(ValueError):
    """备份输入清单或产物 schema 不符合约定。"""


class MediaConfigError(ValueError):
    """介质/位置声明不足、重复或过于相似，无法满足异地/异介质要求。"""


class ContentDecodeError(ValueError):
    """内嵌文件内容无法按声明的编码解码为字节。"""


class HashMismatchError(RuntimeError):
    """备份后源与副本哈希不一致，或磁盘重算与登记值不一致。"""


class ArchiveError(RuntimeError):
    """归档生成或标准解析器读回归档失败。"""


class RestoreError(RuntimeError):
    """恢复演练解包或逐文件哈希比对失败。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class SourceFile:
    """一个待备份源文件（内嵌内容物化到磁盘后的描述）。"""

    entry_id: str
    rel_path: str
    size_bytes: int
    sha256: str
    content_encoding: str = "utf-8"
    materialized_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "rel_path": self.rel_path,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "content_encoding": self.content_encoding,
            "materialized_at": self.materialized_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SourceFile":
        return cls(
            entry_id=str(payload.get("entry_id", "")),
            rel_path=str(payload.get("rel_path", "")),
            size_bytes=int(payload.get("size_bytes", 0)),
            sha256=str(payload.get("sha256", "")),
            content_encoding=str(payload.get("content_encoding", "utf-8")),
            materialized_at=str(payload.get("materialized_at", "")),
        )


@dataclass
class MediaTarget:
    """一个备份介质/位置声明。offsite=True 表示异地副本。"""

    media_id: str
    label: str = ""
    location: str = ""
    kind: str = ""
    offsite: bool = False
    target_dir: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "media_id": self.media_id,
            "label": self.label,
            "location": self.location,
            "kind": self.kind,
            "offsite": bool(self.offsite),
            "target_dir": self.target_dir,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MediaTarget":
        return cls(
            media_id=str(payload.get("media_id", "")),
            label=str(payload.get("label", "")),
            location=str(payload.get("location", "")),
            kind=str(payload.get("kind", "")),
            offsite=bool(payload.get("offsite", False)),
            target_dir=str(payload.get("target_dir", "")),
        )


@dataclass
class BackupEntry:
    """备份清单条目：一次「源文件 -> 某介质副本」的真实复制结果。

    字段覆盖验收要求的：条目 ID / 源路径 / 备份路径 / 介质标识 / 字节数 /
    源 SHA-256 / 备份 SHA-256 / 时间 / 状态；hash_match 记录复制后逐条比对结果。
    """

    entry_id: str
    source_path: str
    backup_path: str
    media_id: str
    size_bytes: int
    source_sha256: str
    backup_sha256: str
    backed_up_at: str = ""
    status: str = "copied_verified"
    hash_match: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "source_path": self.source_path,
            "backup_path": self.backup_path,
            "media_id": self.media_id,
            "size_bytes": self.size_bytes,
            "source_sha256": self.source_sha256,
            "backup_sha256": self.backup_sha256,
            "backed_up_at": self.backed_up_at,
            "status": self.status,
            "hash_match": bool(self.hash_match),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BackupEntry":
        return cls(
            entry_id=str(payload.get("entry_id", "")),
            source_path=str(payload.get("source_path", "")),
            backup_path=str(payload.get("backup_path", "")),
            media_id=str(payload.get("media_id", "")),
            size_bytes=int(payload.get("size_bytes", 0)),
            source_sha256=str(payload.get("source_sha256", "")),
            backup_sha256=str(payload.get("backup_sha256", "")),
            backed_up_at=str(payload.get("backed_up_at", "")),
            status=str(payload.get("status", "copied_verified")),
            hash_match=bool(payload.get("hash_match", True)),
        )


@dataclass
class ChecksumRecord:
    """一个备份副本的校验和登记（可逐条由磁盘重算复核）。"""

    record_id: str
    scope: str
    media_id: str
    rel_path: str
    sha256: str
    registered_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "scope": self.scope,
            "media_id": self.media_id,
            "rel_path": self.rel_path,
            "sha256": self.sha256,
            "registered_at": self.registered_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChecksumRecord":
        return cls(
            record_id=str(payload.get("record_id", "")),
            scope=str(payload.get("scope", "")),
            media_id=str(payload.get("media_id", "")),
            rel_path=str(payload.get("rel_path", "")),
            sha256=str(payload.get("sha256", "")),
            registered_at=str(payload.get("registered_at", "")),
        )


@dataclass
class ArchiveRecord:
    """一份归档（tar.gz 或 zip）的登记，含成员级哈希。"""

    media_id: str
    fmt: str
    rel_path: str
    sha256: str
    member_count: int
    members: list[dict[str, Any]] = field(default_factory=list)
    verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "media_id": self.media_id,
            "fmt": self.fmt,
            "rel_path": self.rel_path,
            "sha256": self.sha256,
            "member_count": self.member_count,
            "members": [dict(m) for m in self.members],
            "verified": bool(self.verified),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ArchiveRecord":
        return cls(
            media_id=str(payload.get("media_id", "")),
            fmt=str(payload.get("fmt", "")),
            rel_path=str(payload.get("rel_path", "")),
            sha256=str(payload.get("sha256", "")),
            member_count=int(payload.get("member_count", 0)),
            members=[dict(m) for m in payload.get("members", [])],
            verified=bool(payload.get("verified", False)),
        )


@dataclass
class IntegrityIssue:
    """缺源/损坏/篡改/丢失副本等检测出的问题记录。"""

    issue_id: str
    kind: str
    path: str
    detail: str = ""
    severity: str = "error"

    def to_dict(self) -> dict[str, str]:
        return {
            "issue_id": self.issue_id,
            "kind": self.kind,
            "path": self.path,
            "detail": self.detail,
            "severity": self.severity,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IntegrityIssue":
        return cls(
            issue_id=str(payload.get("issue_id", "")),
            kind=str(payload.get("kind", "")),
            path=str(payload.get("path", "")),
            detail=str(payload.get("detail", "")),
            severity=str(payload.get("severity", "error")),
        )


@dataclass
class RestoreDrill:
    """一次从归档解包并逐文件比对哈希的恢复演练结果。"""

    media_id: str
    source_dir: str
    files_compared: int
    all_match: bool
    details: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "media_id": self.media_id,
            "source_dir": self.source_dir,
            "files_compared": self.files_compared,
            "all_match": bool(self.all_match),
            "details": [dict(d) for d in self.details],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RestoreDrill":
        return cls(
            media_id=str(payload.get("media_id", "")),
            source_dir=str(payload.get("source_dir", "")),
            files_compared=int(payload.get("files_compared", 0)),
            all_match=bool(payload.get("all_match", False)),
            details=[dict(d) for d in payload.get("details", [])],
        )


@dataclass
class BackupManifest:
    """聚合备份清单的数据模型；to_dict/from_dict 保证整体 JSON 往返一致。"""

    step: int = STEP_NUM
    slug: str = SLUG
    data_origin: str = ""
    notice: str = ""
    generated_at: str = ""
    aggregate_fingerprint: str = ""
    sources: list[SourceFile] = field(default_factory=list)
    media: list[MediaTarget] = field(default_factory=list)
    entries: list[BackupEntry] = field(default_factory=list)
    checksums: list[ChecksumRecord] = field(default_factory=list)
    archives: list[ArchiveRecord] = field(default_factory=list)
    restore_drills: list[RestoreDrill] = field(default_factory=list)
    issues: list[IntegrityIssue] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "slug": self.slug,
            "data_origin": self.data_origin,
            "notice": self.notice,
            "generated_at": self.generated_at,
            "aggregate_fingerprint": self.aggregate_fingerprint,
            "sources": [x.to_dict() for x in self.sources],
            "media": [x.to_dict() for x in self.media],
            "entries": [x.to_dict() for x in self.entries],
            "checksums": [x.to_dict() for x in self.checksums],
            "archives": [x.to_dict() for x in self.archives],
            "restore_drills": [x.to_dict() for x in self.restore_drills],
            "issues": [x.to_dict() for x in self.issues],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BackupManifest":
        return cls(
            step=int(payload.get("step", STEP_NUM)),
            slug=str(payload.get("slug", SLUG)),
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            generated_at=str(payload.get("generated_at", "")),
            aggregate_fingerprint=str(payload.get("aggregate_fingerprint", "")),
            sources=[SourceFile.from_dict(x) for x in payload.get("sources", [])],
            media=[MediaTarget.from_dict(x) for x in payload.get("media", [])],
            entries=[BackupEntry.from_dict(x) for x in payload.get("entries", [])],
            checksums=[ChecksumRecord.from_dict(x)
                       for x in payload.get("checksums", [])],
            archives=[ArchiveRecord.from_dict(x)
                      for x in payload.get("archives", [])],
            restore_drills=[RestoreDrill.from_dict(x)
                           for x in payload.get("restore_drills", [])],
            issues=[IntegrityIssue.from_dict(x)
                    for x in payload.get("issues", [])],
        )


# ---------------------------------------------------------------------------
# 3. 文本/路径规范化与确定性内核
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text).split())


def fold_unicode(text: Any) -> str:
    """NFKD 分解并去掉组合符号，用于标识键比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_rel_path(raw: Any) -> str:
    """把相对路径规范化：反斜杠转正斜杠、折叠重复斜杠、去首尾斜杠。"""
    text = str(raw or "").strip().replace("\\", "/")
    while "//" in text:
        text = text.replace("//", "/")
    return text.strip("/")


def validate_rel_path(raw: Any) -> str:
    """校验并返回安全的相对路径；拒绝绝对路径、盘符、穿越与非法字符。"""
    original = str(raw or "").strip()
    if not original:
        raise BackupSchemaError("相对路径为空")
    if original.startswith(("/", "\\")) or ABS_PATH_RE.match(original):
        raise BackupSchemaError(f"不允许绝对路径作为产物内相对路径：{original!r}")
    text = normalize_rel_path(original)
    parts = [p for p in text.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        raise BackupSchemaError(f"相对路径含空段或目录穿越：{original!r}")
    if not SAFE_REL_RE.match(text):
        raise BackupSchemaError(f"相对路径含非法字符：{original!r}")
    return text


def normalize_media_key(text: Any) -> str:
    """介质标识的归一化键：Unicode 折叠后只保留字母数字并小写。"""
    folded = fold_unicode(text).lower()
    return "".join(ch for ch in folded if ch.isalnum())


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


def fnv1a_64(text: Any) -> str:
    """FNV-1a 64 位指纹（16 进制），用于生成稳定的确定性键。"""
    h = 0xCBF29CE484222325
    for byte in str(text).encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def sha256_of_bytes(payload: bytes) -> str:
    """字节串的 SHA-256（十六进制小写）。"""
    return hashlib.sha256(payload).hexdigest()


def hash_equal(left: Any, right: Any) -> bool:
    """常量时间比较两段十六进制摘要（大小写不敏感）。"""
    a = str(left).strip().lower().encode("utf-8")
    b = str(right).strip().lower().encode("utf-8")
    return hmac.compare_digest(a, b)


def chunked_sha256(path: Any, chunk_size: int = DEFAULT_CHUNK_SIZE) -> tuple[str, int]:
    """对磁盘文件分块读盘计算 SHA-256，返回 (十六进制摘要, 实际字节数)。

    这是备份后哈希比对与校验和复核的唯一内核：无论登记还是复算，都真实
    重新打开磁盘文件分块读取，绝不复用内存字节冒充读盘结果。
    """
    size = max(1, int(chunk_size))
    digest = hashlib.sha256()
    total = 0
    with Path(path).open("rb") as handle:
        while True:
            chunk = handle.read(size)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
    return digest.hexdigest(), total


def copy_file_chunked(src: Any, dst: Any,
                      chunk_size: int = DEFAULT_CHUNK_SIZE) -> int:
    """逐文件真实读盘复制：以二进制分块从 src 读到 dst，返回复制字节数。"""
    size = max(1, int(chunk_size))
    src_path = Path(src)
    dst_path = Path(dst)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    copied = 0
    with src_path.open("rb") as source, dst_path.open("wb") as target:
        while True:
            chunk = source.read(size)
            if not chunk:
                break
            target.write(chunk)
            copied += len(chunk)
        target.flush()
    return copied


def decode_embedded_content(encoding: Any, content: Any) -> bytes:
    """按声明编码把输入里的内嵌内容解码为字节（utf-8 / base64 / hex）。"""
    enc = str(encoding or "utf-8").strip().lower()
    if enc not in SUPPORTED_ENCODINGS:
        raise ContentDecodeError(
            f"不支持的内容编码 {enc!r}，允许 {sorted(SUPPORTED_ENCODINGS)}")
    if not isinstance(content, str):
        raise ContentDecodeError("内嵌 content 必须是字符串")
    if enc == "utf-8":
        return content.encode("utf-8")
    if enc == "base64":
        try:
            return base64.b64decode(content, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ContentDecodeError(f"base64 内容无法解码：{exc}") from exc
    try:
        return bytes.fromhex(content)
    except ValueError as exc:
        raise ContentDecodeError(f"hex 内容无法解码：{exc}") from exc


# ---------------------------------------------------------------------------
# 4. 介质配置校验（异地/异介质一份的程序化判定）
# ---------------------------------------------------------------------------


def media_identifiers_distinct(
        media_list: Sequence[Any], *,
        min_distance: int = DEFAULT_MEDIA_MIN_DISTANCE) -> tuple[bool, list[str]]:
    """判定介质标识是否互异：精确去重 + 归一化编辑距离不得过小。

    仅字符串不等还不够：``disk-1`` 与 ``disk-2`` 归一化后编辑距离为 1，
    视为「过于相似、不足以证明不同介质/位置」，判不合格。
    """
    ids = [m.media_id if isinstance(m, MediaTarget) else str(m)
           for m in media_list]
    keys = [normalize_media_key(i) for i in ids]
    reasons: list[str] = []
    if len(set(ids)) != len(ids):
        reasons.append("存在完全相同的介质标识")
    for a_idx in range(len(keys)):
        for b_idx in range(a_idx + 1, len(keys)):
            if levenshtein(keys[a_idx], keys[b_idx]) < min_distance:
                reasons.append(
                    f"{ids[a_idx]} 与 {ids[b_idx]} 归一化后过于相似")
    return (len(reasons) == 0), reasons


def validate_media_config(raw_media: Any,
                          min_media: int = DEFAULT_MIN_MEDIA) -> list[MediaTarget]:
    """构造并严格校验介质列表；不足/重复/无异地副本一律判不合格。"""
    if not isinstance(raw_media, list) or len(raw_media) < min_media:
        raise MediaConfigError(
            f"异地/异介质要求至少 {min_media} 份不同介质/位置副本，"
            f"实际声明 {0 if not isinstance(raw_media, list) else len(raw_media)} 份；"
            "只有一份即判不合格")
    targets: list[MediaTarget] = []
    for index, item in enumerate(raw_media):
        if not isinstance(item, Mapping):
            raise MediaConfigError(f"media[{index}] 必须是对象")
        media_id = str(item.get("media_id", "")).strip()
        if not MEDIA_ID_RE.match(media_id):
            raise MediaConfigError(f"media[{index}].media_id 非法：{media_id!r}")
        target_dir = validate_rel_path(
            item.get("target_dir", f"{DEFAULT_BACKUP_ROOT}/{media_id}"))
        targets.append(MediaTarget(
            media_id=media_id,
            label=normalize_whitespace(item.get("label", "")),
            location=normalize_whitespace(item.get("location", "")),
            kind=normalize_whitespace(item.get("kind", "")),
            offsite=bool(item.get("offsite", False)),
            target_dir=target_dir,
        ))
    distinct, reasons = media_identifiers_distinct(targets)
    if not distinct:
        raise MediaConfigError("介质标识互异校验失败：" + "; ".join(reasons))
    locations = [t.location for t in targets]
    if len(set(locations)) != len(locations) or any(not x for x in locations):
        raise MediaConfigError("位置标识必须互异且非空")
    dirs = [t.target_dir for t in targets]
    if len(set(dirs)) != len(dirs):
        raise MediaConfigError("目标目录必须互异（不得把同一目录算作两份备份）")
    if not any(t.offsite for t in targets):
        raise MediaConfigError("至少需要一份 offsite=True 的异地/异介质副本")
    return targets


# ---------------------------------------------------------------------------
# 5. 源文件构建、物化与真实复制 + 备份后哈希比对
# ---------------------------------------------------------------------------


def build_sources(raw_files: Any, source_root: str) -> tuple[list[SourceFile], dict[str, tuple[str, bytes]]]:
    """把输入内嵌内容解码、计算哈希，构造 SourceFile 与 (路径, 字节) 映射。"""
    if not isinstance(raw_files, list) or not raw_files:
        raise BackupSchemaError("files 必须是非空数组")
    root = validate_rel_path(source_root)
    sources: list[SourceFile] = []
    payloads: dict[str, tuple[str, bytes]] = {}
    seen: set[str] = set()
    for index, item in enumerate(raw_files):
        if not isinstance(item, Mapping):
            raise BackupSchemaError(f"files[{index}] 必须是对象")
        entry_id = str(item.get("entry_id", "")).strip() or f"SRC-{index + 1:03d}"
        if entry_id in seen:
            raise BackupSchemaError(f"files[].entry_id 重复：{entry_id!r}")
        seen.add(entry_id)
        rel = validate_rel_path(item.get("rel_path", ""))
        encoding = str(item.get("encoding", "utf-8"))
        data = decode_embedded_content(encoding, item.get("content", ""))
        src_rel = f"{root}/{rel}"
        sources.append(SourceFile(
            entry_id=entry_id,
            rel_path=src_rel,
            size_bytes=len(data),
            sha256=sha256_of_bytes(data),
            content_encoding=encoding,
            materialized_at=io.utc_now_iso(),
        ))
        payloads[entry_id] = (src_rel, data)
    return sources, payloads


def materialize_source_files(store: Any, sources: Sequence[SourceFile],
                             payloads: Mapping[str, tuple[str, bytes]],
                             *, chunk_size: int) -> dict[str, Path]:
    """把内嵌内容真实写成磁盘源文件，并分块读盘复算确认与登记哈希一致。"""
    paths: dict[str, Path] = {}
    for source in sources:
        rel, data = payloads[source.entry_id]
        path = store.write_bytes(rel, data)
        disk_hash, disk_size = chunked_sha256(path, chunk_size)
        if not hash_equal(disk_hash, source.sha256) or disk_size != source.size_bytes:
            raise HashMismatchError(
                f"源 {source.entry_id} 落盘后分块复算哈希不一致：{path}")
        paths[source.entry_id] = path
    return paths


def source_tail(rel_path: str) -> str:
    """去掉第一段根前缀，得到归档/备份内使用的相对尾巴。"""
    if "/" in rel_path:
        return rel_path.split("/", 1)[1]
    return rel_path


def backup_one_copy(src_path: Any, dst_path: Any, *,
                    chunk_size: int) -> dict[str, Any]:
    """一次真实复制 + 复制后对源/备份分别分块计算 SHA-256 并比对。"""
    copied = copy_file_chunked(src_path, dst_path, chunk_size)
    src_hash, src_size = chunked_sha256(src_path, chunk_size)
    dst_hash, dst_size = chunked_sha256(dst_path, chunk_size)
    match = (hash_equal(src_hash, dst_hash)
             and src_size == dst_size == copied)
    return {
        "copied_bytes": copied,
        "source_size": src_size,
        "backup_size": dst_size,
        "source_sha256": src_hash,
        "backup_sha256": dst_hash,
        "hash_match": match,
    }


def backup_all_copies(store: Any, sources: Sequence[SourceFile],
                      media: Sequence[MediaTarget],
                      source_paths: Mapping[str, Path], *,
                      chunk_size: int) -> tuple[list[BackupEntry], list[IntegrityIssue]]:
    """对每个介质逐文件真实复制并比对；不一致即记录为不合格条目并列出。"""
    entries: list[BackupEntry] = []
    issues: list[IntegrityIssue] = []
    for target in media:
        for source in sources:
            src_path = source_paths[source.entry_id]
            backup_rel = f"{target.target_dir}/{source_tail(source.rel_path)}"
            dst_path = store.resolve(backup_rel)
            result = backup_one_copy(src_path, dst_path, chunk_size=chunk_size)
            status = "copied_verified" if result["hash_match"] else "hash_mismatch"
            if not result["hash_match"]:
                issues.append(IntegrityIssue(
                    issue_id=f"ISS-{source.entry_id}-{target.media_id}",
                    kind="hash_mismatch",
                    path=backup_rel,
                    detail=("复制后源/备份分块 SHA-256 不一致："
                            f"source={result['source_sha256']} "
                            f"backup={result['backup_sha256']}"),
                    severity="error",
                ))
            entries.append(BackupEntry(
                entry_id=f"{source.entry_id}-{target.media_id}",
                source_path=source.rel_path,
                backup_path=backup_rel,
                media_id=target.media_id,
                size_bytes=result["backup_size"],
                source_sha256=result["source_sha256"],
                backup_sha256=result["backup_sha256"],
                backed_up_at=io.utc_now_iso(),
                status=status,
                hash_match=result["hash_match"],
            ))
    return entries, issues


def count_files_under(dir_path: Any) -> int:
    """统计目录内真实文件数（排除隐藏文件），用于备份守恒。"""
    base = Path(dir_path)
    if not base.is_dir():
        return 0
    return sum(1 for p in base.rglob("*")
               if p.is_file() and not p.name.startswith("."))


def conservation_report(sources: Sequence[SourceFile],
                        media: Sequence[MediaTarget],
                        base_dir: Any,
                        entries: Sequence[BackupEntry] | None = None) -> dict[str, Any]:
    """备份守恒：源文件数应等于每份介质下的真实备份文件数。

    提供 entries 时按「本轮登记的备份条目 + 磁盘真实存在」逐个计数，避免
    历史运行残留文件干扰目录全量计数；未提供时退回目录遍历（自测用）。
    """
    base = Path(base_dir)
    source_count = len(sources)
    per_media: dict[str, int] = {}
    for m in media:
        if entries is None:
            per_media[m.media_id] = count_files_under(base / m.target_dir)
        else:
            per_media[m.media_id] = sum(
                1 for e in entries
                if e.media_id == m.media_id
                and (base / e.backup_path).is_file())
    all_equal = (source_count > 0 and bool(per_media)
                 and all(v == source_count for v in per_media.values()))
    return {
        "source_count": source_count,
        "per_media_counts": per_media,
        "all_equal": all_equal,
    }


# ---------------------------------------------------------------------------
# 6. 校验和登记与逐条可复核重算
# ---------------------------------------------------------------------------


def aggregate_fingerprint(entries: Sequence[BackupEntry]) -> str:
    """聚合清单指纹：排序后的条目关键字段拼接再取 SHA-256（确定性可复算）。"""
    parts: list[str] = []
    for e in sorted(entries, key=lambda x: (x.entry_id, x.media_id)):
        parts.append("|".join((
            e.entry_id, e.media_id, e.source_sha256, e.backup_sha256,
            str(e.size_bytes), e.status,
        )))
    return sha256_of_bytes("\n".join(parts).encode("utf-8"))


def build_checksum_records(entries: Sequence[BackupEntry],
                           registered_at: str) -> list[ChecksumRecord]:
    """为每个备份副本登记一条校验和。"""
    return [
        ChecksumRecord(
            record_id=f"CHK-{e.entry_id}",
            scope="backup_copy",
            media_id=e.media_id,
            rel_path=e.backup_path,
            sha256=e.backup_sha256,
            registered_at=registered_at,
        )
        for e in entries
    ]


def render_sha256sum_lines(entries: Sequence[BackupEntry]) -> list[str]:
    """标准 sha256sum 行：<hash>  两个空格  <路径>（按路径排序）。"""
    return [
        f"{e.backup_sha256}  {e.backup_path}"
        for e in sorted(entries, key=lambda x: x.backup_path)
    ]


def parse_sha256sum_lines(text: Any) -> dict[str, str]:
    """解析 sha256sum 文件为 {路径: 小写摘要}，跳过注释与非法行。"""
    out: dict[str, str] = {}
    for raw in str(text).splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, path = parts[0].lower(), parts[1].strip()
        if HEX64_RE.match(digest):
            out[path] = digest
    return out


def recompute_checksums_from_disk(
        entries: Sequence[BackupEntry], base_dir: Any, *,
        chunk_size: int) -> tuple[list[dict[str, Any]], list[IntegrityIssue]]:
    """逐条复核重算：重新读盘计算每个副本 SHA-256，与登记值比对。"""
    base = Path(base_dir)
    records: list[dict[str, Any]] = []
    issues: list[IntegrityIssue] = []
    for e in entries:
        path = base / e.backup_path
        if not path.is_file():
            issues.append(IntegrityIssue(
                issue_id=f"RCK-{e.entry_id}",
                kind="missing_backup",
                path=e.backup_path,
                detail="复核重算时备份文件不存在",
                severity="error",
            ))
            records.append({"rel_path": e.backup_path,
                            "registered": e.backup_sha256,
                            "recomputed": "", "match": False})
            continue
        digest, size = chunked_sha256(path, chunk_size)
        match = hash_equal(digest, e.backup_sha256) and size == e.size_bytes
        if not match:
            issues.append(IntegrityIssue(
                issue_id=f"RCK-{e.entry_id}",
                kind="backup_changed",
                path=e.backup_path,
                detail=("登记值与磁盘重算不一致："
                        f"registered={e.backup_sha256} recomputed={digest}"),
                severity="error",
            ))
        records.append({"rel_path": e.backup_path,
                        "registered": e.backup_sha256,
                        "recomputed": digest, "match": match})
    return records, issues


# ---------------------------------------------------------------------------
# 7. tarball / zip 归档（标准库生成，标准解析器读回）
# ---------------------------------------------------------------------------


def build_tar_gz_bytes(members: Sequence[tuple[str, bytes]]) -> bytes:
    """用 tarfile 生成合法 tar.gz 字节（固定元数据便于复现）。"""
    buf = BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for arcname, data in members:
            info = tarfile.TarInfo(name=arcname)
            info.size = len(data)
            info.mtime = 0
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            info.mode = 0o644
            tar.addfile(info, BytesIO(data))
    return buf.getvalue()


def read_tar_gz_bytes(payload: bytes) -> dict[str, bytes]:
    """用 tarfile 读回 tar.gz，返回 {成员名: 字节内容}。"""
    try:
        with tarfile.open(fileobj=BytesIO(payload), mode="r:gz") as tar:
            out: dict[str, bytes] = {}
            for member in tar.getmembers():
                if not member.isfile():
                    continue
                handle = tar.extractfile(member)
                out[member.name] = handle.read() if handle else b""
            return out
    except (tarfile.TarError, OSError, EOFError, ValueError) as exc:
        raise ArchiveError(f"tar.gz 归档无法被标准解析器读回：{exc}") from exc


def build_zip_bytes(members: Sequence[tuple[str, bytes]]) -> bytes:
    """用 zipfile 生成合法 zip 字节（固定时间戳便于复现）。"""
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, data in members:
            info = zipfile.ZipInfo(arcname, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, data)
    return buf.getvalue()


def read_zip_bytes(payload: bytes) -> dict[str, bytes]:
    """用 zipfile 读回 zip，返回 {成员名: 字节内容}。"""
    try:
        with zipfile.ZipFile(BytesIO(payload), "r") as zf:
            return {name: zf.read(name) for name in zf.namelist()
                    if not name.endswith("/")}
    except (zipfile.BadZipFile, OSError, RuntimeError, ValueError) as exc:
        raise ArchiveError(f"zip 归档无法被标准解析器读回：{exc}") from exc


def read_archive_bytes(payload: bytes, fmt: str) -> dict[str, bytes]:
    """按格式分派到对应标准解析器。"""
    if fmt == "tar.gz":
        return read_tar_gz_bytes(payload)
    if fmt == "zip":
        return read_zip_bytes(payload)
    raise ArchiveError(f"未知归档格式 {fmt!r}")


def verify_archive_members(payload: bytes, fmt: str,
                           expected: Mapping[str, str]) -> tuple[bool, list[dict[str, Any]]]:
    """读回归档并逐成员比对期望 SHA-256，返回 (是否全部一致, 明细)。"""
    data = read_archive_bytes(payload, fmt)
    details: list[dict[str, Any]] = []
    for name, expected_hash in sorted(expected.items()):
        actual = sha256_of_bytes(data.get(name, b""))
        details.append({
            "name": name,
            "expected": expected_hash,
            "actual": actual,
            "match": hash_equal(actual, expected_hash),
        })
    all_match = (len(data) == len(expected)
                 and all(d["match"] for d in details))
    return all_match, details


def build_all_archives(store: Any, media: Sequence[MediaTarget],
                       entries: Sequence[BackupEntry],
                       *, archive_root: str,
                       chunk_size: int) -> list[ArchiveRecord]:
    """为每个介质各生成 tar.gz 与 zip 归档，登记成员级哈希并即时读回校验。"""
    base = store.base
    root = validate_rel_path(archive_root)
    records: list[ArchiveRecord] = []
    for target in media:
        pairs: list[tuple[str, bytes]] = []
        expected: dict[str, str] = {}
        for e in entries:
            if e.media_id != target.media_id:
                continue
            data = (base / e.backup_path).read_bytes()
            arcname = source_tail(e.source_path)
            pairs.append((arcname, data))
            expected[arcname] = e.source_sha256
        pairs.sort(key=lambda item: item[0])
        for fmt in ARCHIVE_FORMATS:
            payload = (build_tar_gz_bytes(pairs) if fmt == "tar.gz"
                       else build_zip_bytes(pairs))
            suffix = "tar.gz" if fmt == "tar.gz" else "zip"
            rel = f"{root}/{target.media_id}.{suffix}"
            store.write_bytes(rel, payload)
            verified, _details = verify_archive_members(payload, fmt, expected)
            members = [
                {"name": name, "size_bytes": len(data),
                 "sha256": sha256_of_bytes(data)}
                for name, data in pairs
            ]
            records.append(ArchiveRecord(
                media_id=target.media_id,
                fmt=fmt,
                rel_path=rel,
                sha256=sha256_of_bytes(payload),
                member_count=len(expected),
                members=members,
                verified=verified,
            ))
    return records


# ---------------------------------------------------------------------------
# 8. 恢复演练、缺源/损坏/篡改检测
# ---------------------------------------------------------------------------


def restore_archive_to_dir(payload: bytes, fmt: str, dest_dir: Any, *,
                           chunk_size: int) -> dict[str, dict[str, Any]]:
    """把归档解包到目标目录并逐文件分块重算哈希，返回 {相对路径: 描述}。"""
    data = read_archive_bytes(payload, fmt)
    dest = Path(dest_dir)
    out: dict[str, dict[str, Any]] = {}
    for arcname, content in sorted(data.items()):
        rel = validate_rel_path(arcname)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as handle:
            handle.write(content)
            handle.flush()
        digest, size = chunked_sha256(target, chunk_size)
        out[rel] = {"size_bytes": size, "sha256": digest}
    return out


def run_restore_drills(store: Any, media: Sequence[MediaTarget],
                       sources: Sequence[SourceFile],
                       archives: Sequence[ArchiveRecord], *,
                       restore_root: str,
                       chunk_size: int) -> list[RestoreDrill]:
    """从每个介质的 zip 归档解包，逐文件与源 SHA-256 比对。"""
    base = store.base
    root = validate_rel_path(restore_root)
    source_hash = {source_tail(s.rel_path): s.sha256 for s in sources}
    drills: list[RestoreDrill] = []
    for target in media:
        record = next((a for a in archives
                       if a.media_id == target.media_id and a.fmt == "zip"), None)
        if record is None:
            raise RestoreError(f"介质 {target.media_id} 缺少可恢复的 zip 归档")
        payload = (base / record.rel_path).read_bytes()
        dest = base / f"{root}/{target.media_id}/zip"
        restored = restore_archive_to_dir(payload, "zip", dest,
                                          chunk_size=chunk_size)
        details: list[dict[str, Any]] = []
        for rel, info in sorted(restored.items()):
            expected = source_hash.get(rel, "")
            match = bool(expected) and hash_equal(info["sha256"], expected)
            details.append({
                "rel_path": rel,
                "expected_sha256": expected,
                "restored_sha256": info["sha256"],
                "match": match,
            })
        all_match = (len(details) == len(sources)
                     and all(d["match"] for d in details))
        drills.append(RestoreDrill(
            media_id=target.media_id,
            source_dir=f"{root}/{target.media_id}/zip",
            files_compared=len(details),
            all_match=all_match,
            details=details,
        ))
    return drills


def detect_missing(path: Any) -> bool:
    """缺源/缺副本检测：路径不是文件即为缺失。"""
    return not Path(path).is_file()


def detect_tamper(path: Any, expected_sha256: str, *,
                  chunk_size: int) -> bool:
    """损坏/篡改检测：重新分块读盘，与期望摘要不一致即为被改动。"""
    target = Path(path)
    if not target.is_file():
        return True
    digest, _size = chunked_sha256(target, chunk_size)
    return not hash_equal(digest, expected_sha256)


def verify_disk_state(sources: Sequence[SourceFile],
                      entries: Sequence[BackupEntry], base_dir: Any, *,
                      chunk_size: int) -> list[IntegrityIssue]:
    """综合核验磁盘：缺源/源被改/缺副本/副本被改，返回全部问题。"""
    base = Path(base_dir)
    issues: list[IntegrityIssue] = []
    for s in sources:
        path = base / s.rel_path
        if not path.is_file():
            issues.append(IntegrityIssue(
                issue_id=f"DS-SRC-{s.entry_id}", kind="missing_source",
                path=s.rel_path, detail="源文件缺失", severity="error"))
        else:
            digest, size = chunked_sha256(path, chunk_size)
            if not hash_equal(digest, s.sha256) or size != s.size_bytes:
                issues.append(IntegrityIssue(
                    issue_id=f"DS-SRC-{s.entry_id}", kind="source_changed",
                    path=s.rel_path, detail="源文件哈希与登记不一致",
                    severity="error"))
    for e in entries:
        path = base / e.backup_path
        if not path.is_file():
            issues.append(IntegrityIssue(
                issue_id=f"DS-BAK-{e.entry_id}", kind="missing_backup",
                path=e.backup_path, detail="备份副本缺失", severity="error"))
        else:
            digest, size = chunked_sha256(path, chunk_size)
            if not hash_equal(digest, e.backup_sha256) or size != e.size_bytes:
                issues.append(IntegrityIssue(
                    issue_id=f"DS-BAK-{e.entry_id}", kind="backup_changed",
                    path=e.backup_path, detail="备份副本哈希与登记不一致",
                    severity="error"))
    return issues


def tamper_drill(temp_root: Any, *, chunk_size: int) -> dict[str, Any]:
    """在临时目录里做一次确定性演练：正常一致 -> 改一字节应判不一致 -> 删源应判缺失。

    该函数只操作临时目录，不触碰任何产物；结果写进核验产物并有自测断言覆盖。
    """
    root = Path(temp_root)
    src = root / "source" / "raw" / "sample.bin"
    bak = root / "backups" / "M" / "raw" / "sample.bin"
    payload = bytes(range(64)) + b"payload-block" * 3
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(payload)
    copy_file_chunked(src, bak, chunk_size)
    src_hash, _ = chunked_sha256(src, chunk_size)
    bak_hash, _ = chunked_sha256(bak, chunk_size)
    clean_match = hash_equal(src_hash, bak_hash)
    with bak.open("r+b") as handle:
        handle.seek(0)
        first = handle.read(1)
        handle.seek(0)
        handle.write(bytes([first[0] ^ 0x01]))
    tampered_hash, _ = chunked_sha256(bak, chunk_size)
    tamper_detected = not hash_equal(src_hash, tampered_hash)
    copy_file_chunked(src, bak, chunk_size)
    src.unlink()
    missing_detected = detect_missing(src)
    return {
        "clean_match": clean_match,
        "tamper_detected": tamper_detected,
        "missing_detected": missing_detected,
        "src_sha256": src_hash,
        "tampered_sha256": tampered_hash,
        "changed_byte_count": 1,
    }


# ---------------------------------------------------------------------------
# 9. 多格式渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_entries_csv_rows(entries: Sequence[BackupEntry]) -> list[dict[str, Any]]:
    return [e.to_dict() for e in entries]


def render_entries_jsonl_records(entries: Sequence[BackupEntry]) -> list[dict[str, Any]]:
    return [e.to_dict() for e in entries]


def render_manifest_dict(state: Mapping[str, Any]) -> dict[str, Any]:
    """主产物：备份清单 schema + 校验和 + 归档 + 恢复 + 守恒 + 完整性复核。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": state["generated_at"],
        "data_origin": state["data_origin"],
        "notice": state["notice"],
        "synthetic": bool(state["synthetic"]),
        "config": {
            "chunk_size_bytes": state["chunk"],
            "min_media_copies": state["min_media"],
            "source_root": state["source_root"],
            "backup_root": state["backup_root"],
            "archive_root": state["archive_root"],
            "restore_root": state["restore_root"],
        },
        "roots": {
            "source": state["source_root"],
            "backup": state["backup_root"],
            "archive": state["archive_root"],
            "restore": state["restore_root"],
        },
        "sources": [s.to_dict() for s in state["sources"]],
        "media": [m.to_dict() for m in state["media"]],
        "entries": [e.to_dict() for e in state["entries"]],
        "checksums": {
            "algorithm": "sha256",
            "chunk_size_bytes": state["chunk"],
            "per_copy": [r.to_dict() for r in state["checksum_records"]],
            "aggregate_fingerprint": state["aggregate_fp"],
            "aggregate_algorithm": AGGREGATE_ALGORITHM,
            "registered_at": state["registered_at"],
            "checksum_file": ARTIFACT_CHECKSUMS_SHA,
            "checksum_json": ARTIFACT_CHECKSUMS_JSON,
        },
        "archives": [a.to_dict() for a in state["archives"]],
        "restore_drills": [d.to_dict() for d in state["restore_drills"]],
        "conservation": state["conservation"],
        "integrity": {
            "copy_issues": [i.to_dict() for i in state["copy_issues"]],
            "recomputed": state["recomputed"],
            "recompute_issues": [i.to_dict() for i in state["recompute_issues"]],
            "disk_issues": [i.to_dict() for i in state["disk_issues"]],
            "tamper_drill": state["tamper_drill"],
        },
        "upstream_064_available": bool(state["upstream_available"]),
        "verification_file": ARTIFACT_VERIFICATION,
    }


def render_checksums_json(state: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "algorithm": "sha256",
        "chunk_size_bytes": state["chunk"],
        "generated_at": state["registered_at"],
        "aggregate_fingerprint": state["aggregate_fp"],
        "aggregate_algorithm": AGGREGATE_ALGORITHM,
        "per_copy": [r.to_dict() for r in state["checksum_records"]],
        "sha256sum_file": ARTIFACT_CHECKSUMS_SHA,
        "sha256sum_format": SHA256SUM_HEADER_NOTE,
        "lines": render_sha256sum_lines(state["entries"]),
    }


def render_archive_meta_dict(state: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "generated_at": state["generated_at"],
        "formats": list(ARCHIVE_FORMATS),
        "archives": [a.to_dict() for a in state["archives"]],
        "restore_drills": [d.to_dict() for d in state["restore_drills"]],
    }


def render_verification_dict(state: Mapping[str, Any],
                             selftest_summary: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "copy_issues": [i.to_dict() for i in state["copy_issues"]],
        "recompute": {
            "per_copy": state["recomputed"],
            "issues": [i.to_dict() for i in state["recompute_issues"]],
        },
        "disk_state": [i.to_dict() for i in state["disk_issues"]],
        "tamper_drill": state["tamper_drill"],
        "conservation": state["conservation"],
        "self_test": dict(selftest_summary),
        "upstream_064_available": bool(state["upstream_available"]),
        "statement": (
            "校验和均由分块读盘重算得出；登记值可被逐条复核；"
            "归档格式合法不等于内容已核实；合成自检材料不作为科研证据。"
        ),
    }


def render_report_md(state: Mapping[str, Any]) -> str:
    """Markdown 报告：回写真实字段、验收标准原文与口径说明。"""
    lines: list[str] = []
    lines.append("# 065 数据备份与校验和登记记录")
    lines.append("")
    lines.append(f"- 生成时间（UTC）：{state['generated_at']}")
    lines.append(f"- 数据来源：{state['data_origin']}")
    if state["notice"]:
        lines.append(f"- 数据声明：{state['notice']}")
    lines.append(f"- 分块大小：{state['chunk']} 字节；"
                 f"最少介质副本：{state['min_media']}")
    lines.append(f"- 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append("> 本文件由程序渲染；源文件、备份路径、介质标识、校验和均来自"
                 "真实执行结果。程序不代写研究内容。")
    lines.append("")
    lines.append("## 1. 备份清单（源文件）")
    lines.append("")
    lines.append(io.markdown_table(
        ["条目 ID", "源路径", "编码", "字节数", "源 SHA-256"],
        [[s.entry_id, s.rel_path, s.content_encoding, s.size_bytes, s.sha256]
         for s in state["sources"]],
    ))
    lines.append("## 2. 介质/位置声明")
    lines.append("")
    lines.append(io.markdown_table(
        ["介质标识", "标签", "位置", "类型", "异地", "目标目录"],
        [[m.media_id, m.label, m.location, m.kind,
          "是" if m.offsite else "否", m.target_dir]
         for m in state["media"]],
    ))
    lines.append("## 3. 备份条目（复制后逐条哈希比对）")
    lines.append("")
    lines.append(io.markdown_table(
        ["条目 ID", "介质", "源路径", "备份路径", "字节数", "状态", "哈希一致"],
        [[e.entry_id, e.media_id, e.source_path, e.backup_path,
          e.size_bytes, e.status, "是" if e.hash_match else "否"]
         for e in state["entries"]],
    ))
    lines.append("## 4. 校验和登记")
    lines.append("")
    lines.append(f"- 聚合清单指纹：{state['aggregate_fp']}")
    lines.append(f"- 聚合算法：{AGGREGATE_ALGORITHM}")
    lines.append(f"- 校验和文件：{ARTIFACT_CHECKSUMS_SHA}（{SHA256SUM_HEADER_NOTE}）")
    lines.append("")
    lines.append(io.markdown_table(
        ["登记 ID", "介质", "备份路径", "SHA-256"],
        [[r.record_id, r.media_id, r.rel_path, r.sha256]
         for r in state["checksum_records"]],
    ))
    lines.append("## 5. 归档清单")
    lines.append("")
    lines.append(io.markdown_table(
        ["介质", "格式", "归档路径", "成员数", "归档 SHA-256", "读回校验"],
        [[a.media_id, a.fmt, a.rel_path, a.member_count, a.sha256,
          "是" if a.verified else "否"] for a in state["archives"]],
    ))
    lines.append("## 6. 恢复演练")
    lines.append("")
    lines.append(io.markdown_table(
        ["介质", "解包目录", "比对文件数", "全部一致"],
        [[d.media_id, d.source_dir, d.files_compared,
          "是" if d.all_match else "否"] for d in state["restore_drills"]],
    ))
    lines.append("## 7. 备份守恒与完整性复核")
    lines.append("")
    cons = state["conservation"]
    lines.append(io.markdown_table(
        ["介质", "备份文件数", "源文件数"],
        [[mid, cnt, cons["source_count"]]
         for mid, cnt in sorted(cons["per_media_counts"].items())],
    ))
    lines.append(f"- 守恒结论字段：all_equal = {cons['all_equal']}")
    lines.append(f"- 复制后不一致条目：{len(state['copy_issues'])}")
    lines.append(f"- 校验和复核问题：{len(state['recompute_issues'])}")
    lines.append(f"- 磁盘状态问题：{len(state['disk_issues'])}")
    drill = state["tamper_drill"]
    lines.append(f"- 篡改演练：正常一致={drill['clean_match']}，"
                 f"改一字节判不一致={drill['tamper_detected']}，"
                 f"删源判缺失={drill['missing_detected']}")
    lines.append("")
    lines.append("## 8. 口径说明")
    lines.append("")
    lines.append("- 备份是逐文件真实读盘复制，复制后对源与副本分别分块计算 "
                 "SHA-256 并逐条比对；只写清单不复制内容不被视为备份。")
    lines.append("- 异地/异介质要求至少两个互异介质标识与至少一份 offsite 副本，"
                 "并逐份校验备份文件存在与哈希一致；只有一份即判不合格。")
    lines.append("- 校验和逐条可由磁盘重算复核；聚合清单指纹可由排序后的"
                 "条目字段确定性重算。")
    lines.append("- 归档由标准库 tarfile/zipfile 生成，可被同名标准解析器读回；"
                 "恢复演练从归档解包并逐文件比对哈希。")
    lines.append("- 自检（selftest）模式使用明确标注 SYNTHETIC 的材料，"
                 "其产物不是科研结论，仅用于验证代码路径真实可执行。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 10. 输入装载与配置
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学参数默认值，均可被 ctx.config_value(key, default) 覆盖。"""
    return {
        "chunk_size_bytes": int(ctx.config_value(
            "backup_chunk_size_bytes", DEFAULT_CHUNK_SIZE)),
        "min_media_copies": int(ctx.config_value(
            "backup_min_media_copies", DEFAULT_MIN_MEDIA)),
        "source_root": DEFAULT_SOURCE_ROOT,
        "backup_root": DEFAULT_BACKUP_ROOT,
        "archive_root": DEFAULT_ARCHIVE_ROOT,
        "restore_root": DEFAULT_RESTORE_ROOT,
    }


def load_backup_input(ctx: Any, config: Mapping[str, Any]) -> dict[str, Any]:
    """装载 065_input.json：内嵌文件内容 + 介质/位置声明 + 目标目录声明。

    真实模式下缺文件由框架抛 EvidenceError 阻塞，绝不兜底造数。
    """
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise BackupSchemaError("065_input.json 顶层必须是对象")
    raw_files = payload.get("files")
    raw_media = payload.get("media")
    if not isinstance(raw_files, list) or not raw_files:
        raise BackupSchemaError("065_input.json 缺 files 非空数组")
    if not isinstance(raw_media, list):
        raise BackupSchemaError("065_input.json 缺 media 数组")
    roots = {}
    for key, default in (("source_root", config["source_root"]),
                         ("backup_root", config["backup_root"]),
                         ("archive_root", config["archive_root"]),
                         ("restore_root", config["restore_root"])):
        roots[key] = validate_rel_path(payload.get(key, default))
    chunk = int(payload.get("chunk_size_bytes",
                            config["chunk_size_bytes"]))
    if chunk < 1:
        raise BackupSchemaError("chunk_size_bytes 必须 >= 1")
    min_media = int(payload.get("min_media_copies",
                                config["min_media_copies"]))
    if min_media < 2:
        raise BackupSchemaError("min_media_copies 必须 >= 2（异地/异介质要求）")
    return {
        "payload": payload,
        "raw_files": raw_files,
        "raw_media": raw_media,
        "roots": roots,
        "chunk": chunk,
        "min_media": min_media,
    }


# ---------------------------------------------------------------------------
# 11. 内嵌确定性自测（不依赖外部文件或网络，仅用临时目录做磁盘演练）
# ---------------------------------------------------------------------------


def _jsonable(value: Any) -> Any:
    """把用例的 actual/expected 规整为 JSON 可序列化形式（bytes 转十六进制）。"""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, bytes):
        return "bytes:" + value.hex()
    if isinstance(value, (list, tuple)):
        return [_jsonable(x) for x in value]
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    return str(value)


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": _jsonable(actual), "expected": _jsonable(expected)}


def _expect_raises(call: Any, exc_type: type[BaseException]) -> bool:
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def self_test() -> list[dict[str, Any]]:
    """确定性用例：覆盖哈希内核、复制、介质判定、归档、恢复、篡改、往返。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MANIFEST))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("step_num_literal", STEP_NUM, 65))
    cases.append(_case("archive_formats", list(ARCHIVE_FORMATS),
                       ["tar.gz", "zip"]))

    # --- SHA-256 已知参考值（NIST）与交叉验证 ---
    cases.append(_case("sha256_empty_reference", sha256_of_bytes(b""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("sha256_abc_reference", sha256_of_bytes(b"abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_matches_framework_io",
                       sha256_of_bytes(b"abc"), io.sha256_bytes(b"abc")))
    cases.append(_case("hash_equal_case_insensitive",
                       hash_equal("ABCDEF", "abcdef"), True))
    cases.append(_case("hash_equal_different",
                       hash_equal("abcdef", "abcdeg"), False))

    # --- 数值/文本内核的已知参考值 ---
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("crc32_reference", zlib.crc32(b"123456789"),
                       0xCBF43926))
    cases.append(_case("fnv1a_empty_reference", fnv1a_64(""),
                       "cbf29ce484222325"))
    cases.append(_case("fnv1a_stable", fnv1a_64("backup-entry"),
                       fnv1a_64("backup-entry")))
    cases.append(_case("normalize_media_key",
                       normalize_media_key("MEDIA-LOCAL_A"), "medialocala"))

    # --- 路径规范化与校验 ---
    cases.append(_case("normalize_rel_backslash",
                       normalize_rel_path("raw\\sub\\a.bin"), "raw/sub/a.bin"))
    cases.append(_case("normalize_rel_dup_slash",
                       normalize_rel_path("//raw///a.bin/"), "raw/a.bin"))
    cases.append(_case("validate_rel_accepts",
                       validate_rel_path("raw/measurements_001.csv"),
                       "raw/measurements_001.csv"))
    cases.append(_case("validate_rel_rejects_traversal",
                       _expect_raises(
                           lambda: validate_rel_path("raw/../../etc/passwd"),
                           BackupSchemaError), True))
    cases.append(_case("validate_rel_rejects_absolute",
                       _expect_raises(
                           lambda: validate_rel_path("/etc/passwd"),
                           BackupSchemaError), True))
    cases.append(_case("validate_rel_rejects_drive",
                       _expect_raises(
                           lambda: validate_rel_path("C:/secret"),
                           BackupSchemaError), True))
    cases.append(_case("source_tail_strips_root",
                       source_tail("source/raw/x.csv"), "raw/x.csv"))

    # --- 内容解码 ---
    cases.append(_case("decode_utf8", decode_embedded_content("utf-8", "abc"),
                       b"abc"))
    cases.append(_case("decode_base64",
                       decode_embedded_content("base64", "AAECAwoN/4BBQkM="),
                       bytes([0, 1, 2, 3, 10, 13, 255, 128, 65, 66, 67])))
    cases.append(_case("decode_hex",
                       decode_embedded_content("hex", "000102030a0dff80414243"),
                       bytes([0, 1, 2, 3, 10, 13, 255, 128, 65, 66, 67])))
    cases.append(_case("decode_unknown_encoding_raises",
                       _expect_raises(
                           lambda: decode_embedded_content("rot13", "abc"),
                           ContentDecodeError), True))
    cases.append(_case("decode_bad_base64_raises",
                       _expect_raises(
                           lambda: decode_embedded_content("base64", "!!!"),
                           ContentDecodeError), True))

    # --- 介质互异判定 ---
    good_media = [MediaTarget("MEDIA_LOCAL_DISK_A", location="onprem/a",
                              offsite=False, target_dir="backups/A"),
                  MediaTarget("MEDIA_OFFSITE_TAPE_B", location="offsite/b",
                              offsite=True, target_dir="backups/B")]
    distinct, reasons = media_identifiers_distinct(good_media)
    cases.append(_case("media_distinct_true", distinct, True))
    cases.append(_case("media_distinct_no_reasons", reasons, []))
    dupe_media = [MediaTarget("MEDIA_A", location="a", offsite=False),
                  MediaTarget("MEDIA_A", location="b", offsite=True)]
    cases.append(_case("media_distinct_false_duplicate",
                       media_identifiers_distinct(dupe_media)[0], False))
    similar_media = [MediaTarget("disk-1", location="a", offsite=False),
                     MediaTarget("disk-2", location="b", offsite=True)]
    cases.append(_case("media_distinct_false_similar",
                       media_identifiers_distinct(similar_media)[0], False))
    cases.append(_case("validate_media_config_ok",
                       len(validate_media_config(
                           [m.to_dict() for m in good_media], 2)), 2))
    cases.append(_case("validate_media_single_raises",
                       _expect_raises(
                           lambda: validate_media_config(
                               [good_media[0].to_dict()], 2),
                           MediaConfigError), True))
    cases.append(_case("validate_media_no_offsite_raises",
                       _expect_raises(
                           lambda: validate_media_config(
                               [{"media_id": "AAA", "location": "a",
                                 "offsite": False},
                                {"media_id": "BBB", "location": "b",
                                 "offsite": False}], 2),
                           MediaConfigError), True))

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        sample = b"0123456789" * 100 + bytes(range(256))
        src = root / "sample.bin"
        src.write_bytes(sample)
        expected_hash = sha256_of_bytes(sample)

        # --- 分块哈希与真实复制 ---
        for chunk in (1, 3, 7, 64, 65536):
            digest, size = chunked_sha256(src, chunk)
            cases.append(_case(f"chunked_sha256_chunk_{chunk}", digest,
                               expected_hash))
            cases.append(_case(f"chunked_sha256_size_{chunk}", size,
                               len(sample)))
        dst = root / "copy" / "sample.bin"
        cases.append(_case("copy_returns_size",
                           copy_file_chunked(src, dst, 7), len(sample)))
        cases.append(_case("copy_content_identical",
                           dst.read_bytes(), sample))
        cases.append(_case("copy_hash_identical",
                           chunked_sha256(dst, 13)[0], expected_hash))

        # --- 备份后哈希比对 ---
        one = backup_one_copy(src, root / "backup_one.bin", chunk_size=9)
        cases.append(_case("backup_one_hash_match", one["hash_match"], True))
        cases.append(_case("backup_one_src_equals_dst",
                           one["source_sha256"], one["backup_sha256"]))

        # --- 篡改/缺源检测 ---
        cases.append(_case("detect_tamper_unchanged",
                           detect_tamper(dst, expected_hash, chunk_size=11),
                           False))
        with dst.open("r+b") as handle:
            handle.seek(0)
            first = handle.read(1)
            handle.seek(0)
            handle.write(bytes([first[0] ^ 0x01]))
        cases.append(_case("detect_tamper_after_modify",
                           detect_tamper(dst, expected_hash, chunk_size=11),
                           True))
        cases.append(_case("detect_missing_now", detect_missing(dst), False))
        missing_path = root / "does_not_exist.bin"
        cases.append(_case("detect_missing_true",
                           detect_missing(missing_path), True))

    # --- 聚合指纹确定性 ---
    e_a = BackupEntry("E1", "source/a", "backups/A/a", "A", 10,
                      "a" * 64, "a" * 64, status="copied_verified")
    e_b = BackupEntry("E2", "source/b", "backups/B/b", "B", 20,
                      "b" * 64, "b" * 64, status="copied_verified")
    fp1 = aggregate_fingerprint([e_a, e_b])
    fp2 = aggregate_fingerprint([e_b, e_a])
    cases.append(_case("aggregate_deterministic", fp1, fp2))
    cases.append(_case("aggregate_changes_on_edit",
                       fp1 == aggregate_fingerprint([
                           e_a, BackupEntry("E2", "source/b",
                                            "backups/B/b", "B", 20,
                                            "b" * 64, "c" * 64,
                                            status="copied_verified")]),
                       False))

    # --- 校验和登记与 sha256sum 文件 ---
    recs = build_checksum_records([e_a, e_b], "2026-01-01T00:00:00+00:00")
    cases.append(_case("checksum_records_count", len(recs), 2))
    cases.append(_case("checksum_record_hash", recs[0].sha256, "a" * 64))
    lines = render_sha256sum_lines([e_a, e_b])
    cases.append(_case("sha256sum_line_format",
                       lines[0], "a" * 64 + "  backups/A/a"))
    parsed = parse_sha256sum_lines("\n".join(lines))
    cases.append(_case("sha256sum_parse_count", len(parsed), 2))
    cases.append(_case("sha256sum_parse_value",
                       parsed["backups/B/b"], "b" * 64))
    cases.append(_case("sha256sum_ignores_bad_line",
                       len(parse_sha256sum_lines("# note\nnothex  p\n"
                                                + "d" * 64 + "  q\n")), 1))

    # --- 归档生成与标准解析器读回 ---
    members = [("raw/a.bin", b"alpha"), ("raw/b.bin", b"beta")]
    tar_payload = build_tar_gz_bytes(members)
    zip_payload = build_zip_bytes(members)
    cases.append(_case("tar_starts_with_gzip_magic",
                       tar_payload[:2], b"\x1f\x8b"))
    cases.append(_case("zip_starts_with_pk_magic",
                       zip_payload[:2], b"PK"))
    tar_back = read_tar_gz_bytes(tar_payload)
    zip_back = read_zip_bytes(zip_payload)
    cases.append(_case("tar_readback_members", sorted(tar_back.keys()),
                       ["raw/a.bin", "raw/b.bin"]))
    cases.append(_case("tar_readback_content", tar_back["raw/a.bin"],
                       b"alpha"))
    cases.append(_case("zip_readback_content", zip_back["raw/b.bin"],
                       b"beta"))
    cases.append(_case("tar_bad_payload_raises",
                       _expect_raises(
                           lambda: read_tar_gz_bytes(b"not a tar"),
                           ArchiveError), True))
    cases.append(_case("zip_bad_payload_raises",
                       _expect_raises(
                           lambda: read_zip_bytes(b"not a zip"),
                           ArchiveError), True))
    expected_members = {"raw/a.bin": sha256_of_bytes(b"alpha"),
                        "raw/b.bin": sha256_of_bytes(b"beta")}
    cases.append(_case("verify_archive_members_ok",
                       verify_archive_members(tar_payload, "tar.gz",
                                             expected_members)[0], True))
    bad_expected = {"raw/a.bin": "0" * 64, "raw/b.bin": "0" * 64}
    cases.append(_case("verify_archive_detects_bad_hash",
                       verify_archive_members(zip_payload, "zip",
                                             bad_expected)[0], False))
    cases.append(_case("read_archive_unknown_format_raises",
                       _expect_raises(
                           lambda: read_archive_bytes(tar_payload, "rar"),
                           ArchiveError), True))

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        restored = restore_archive_to_dir(zip_payload, "zip",
                                          root / "restored", chunk_size=5)
        cases.append(_case("restore_file_count", len(restored), 2))
        cases.append(_case("restore_hash_matches_source",
                           restored["raw/a.bin"]["sha256"],
                           sha256_of_bytes(b"alpha")))
        cases.append(_case("restore_file_on_disk",
                           (root / "restored" / "raw" / "a.bin").read_bytes(),
                           b"alpha"))
        cases.append(_case("count_files_under",
                           count_files_under(root / "restored"), 2))

    # --- 备份守恒 ---
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("x.bin", "y.bin", "z.bin"):
            (root / "backups" / "M").mkdir(parents=True, exist_ok=True)
            (root / "backups" / "M" / name).write_bytes(name.encode())
        fake_sources = [SourceFile(f"S{i}", f"source/{n}", 4, "a" * 64)
                        for i, n in enumerate(("x.bin", "y.bin", "z.bin"))]
        fake_media = [MediaTarget("M", location="loc", offsite=True,
                                  target_dir="backups/M")]
        cons = conservation_report(fake_sources, fake_media, root)
        cases.append(_case("conservation_source_count",
                           cons["source_count"], 3))
        cases.append(_case("conservation_per_media",
                           cons["per_media_counts"]["M"], 3))
        cases.append(_case("conservation_all_equal",
                           cons["all_equal"], True))

    # --- 磁盘状态综合核验（缺源/篡改） ---
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        s_path = root / "source" / "a.bin"
        b_path = root / "backups" / "A" / "a.bin"
        s_path.parent.mkdir(parents=True, exist_ok=True)
        b_path.parent.mkdir(parents=True, exist_ok=True)
        data = b"disk-state-sample"
        s_path.write_bytes(data)
        b_path.write_bytes(data)
        digest = sha256_of_bytes(data)
        s_model = SourceFile("S1", "source/a.bin", len(data), digest)
        e_model = BackupEntry("E1", "source/a.bin", "backups/A/a.bin",
                              "A", len(data), digest, digest)
        cases.append(_case("disk_state_clean",
                           len(verify_disk_state([s_model], [e_model],
                                                 root, chunk_size=4)), 0))
        with b_path.open("r+b") as handle:
            handle.seek(0)
            handle.write(b"X")
        changed = verify_disk_state([s_model], [e_model], root,
                                    chunk_size=4)
        cases.append(_case("disk_state_detects_backup_changed",
                           any(i.kind == "backup_changed" for i in changed),
                           True))
        s_path.unlink()
        missing = verify_disk_state([s_model], [e_model], root,
                                    chunk_size=4)
        cases.append(_case("disk_state_detects_missing_source",
                           any(i.kind == "missing_source" for i in missing),
                           True))

    # --- 篡改演练 ---
    with tempfile.TemporaryDirectory() as tmp:
        drill = tamper_drill(tmp, chunk_size=8)
        cases.append(_case("tamper_drill_clean_match",
                           drill["clean_match"], True))
        cases.append(_case("tamper_drill_detects_modification",
                           drill["tamper_detected"], True))
        cases.append(_case("tamper_drill_detects_missing",
                           drill["missing_detected"], True))
        cases.append(_case("tamper_drill_hash_changed",
                           drill["src_sha256"] != drill["tampered_sha256"],
                           True))

    # --- dataclass JSON 往返一致 ---
    s_obj = SourceFile("S1", "source/a", 12, "a" * 64, "hex", "ts")
    m_obj = MediaTarget("M1", "label", "loc", "ssd", True, "backups/M1")
    e_obj = BackupEntry("E1", "source/a", "backups/M1/a", "M1", 12,
                        "a" * 64, "a" * 64, "ts", "copied_verified", True)
    c_obj = ChecksumRecord("C1", "backup_copy", "M1", "backups/M1/a",
                           "a" * 64, "ts")
    a_obj = ArchiveRecord("M1", "zip", "archives/M1.zip", "b" * 64, 1,
                          [{"name": "a", "sha256": "a" * 64}], True)
    i_obj = IntegrityIssue("I1", "missing_backup", "backups/M1/a", "d")
    r_obj = RestoreDrill("M1", "restore/M1/zip", 1, True,
                         [{"rel_path": "a", "match": True}])
    cases.append(_case("roundtrip_source_file",
                       SourceFile.from_dict(s_obj.to_dict()).to_dict(),
                       s_obj.to_dict()))
    cases.append(_case("roundtrip_media_target",
                       MediaTarget.from_dict(m_obj.to_dict()).to_dict(),
                       m_obj.to_dict()))
    cases.append(_case("roundtrip_backup_entry",
                       BackupEntry.from_dict(e_obj.to_dict()).to_dict(),
                       e_obj.to_dict()))
    cases.append(_case("roundtrip_checksum_record",
                       ChecksumRecord.from_dict(c_obj.to_dict()).to_dict(),
                       c_obj.to_dict()))
    cases.append(_case("roundtrip_archive_record",
                       ArchiveRecord.from_dict(a_obj.to_dict()).to_dict(),
                       a_obj.to_dict()))
    cases.append(_case("roundtrip_integrity_issue",
                       IntegrityIssue.from_dict(i_obj.to_dict()).to_dict(),
                       i_obj.to_dict()))
    cases.append(_case("roundtrip_restore_drill",
                       RestoreDrill.from_dict(r_obj.to_dict()).to_dict(),
                       r_obj.to_dict()))
    manifest = BackupManifest(
        data_origin="SYNTHETIC_SELFTEST", notice=SELFTEST_NOTICE,
        generated_at="ts", aggregate_fingerprint=fp1,
        sources=[s_obj], media=[m_obj], entries=[e_obj],
        checksums=[c_obj], archives=[a_obj], restore_drills=[r_obj],
        issues=[i_obj])
    cases.append(_case("roundtrip_manifest",
                       BackupManifest.from_dict(
                           manifest.to_dict()).to_dict(),
                       manifest.to_dict()))

    # --- 渲染函数 ---
    cases.append(_case("render_csv_rows_count",
                       len(render_entries_csv_rows([e_a, e_b])), 2))
    cases.append(_case("render_jsonl_rows_count",
                       len(render_entries_jsonl_records([e_a, e_b])), 2))
    cases.append(_case("build_sources_count",
                       len(build_sources([
                           {"entry_id": "X", "rel_path": "a/x.bin",
                            "encoding": "hex", "content": "00ff"}],
                           "source")[0]), 1))
    return cases


# ---------------------------------------------------------------------------
# 12. 步骤实现
# ---------------------------------------------------------------------------


class Step065(Step):
    """065 data_backup：真实复制 + 哈希比对 + 双介质备份 + 校验和登记。"""

    SPEC_NUM = 65  # 与 steps_data.py 的 num=65 对应（审计按字面量校验）
    requires_human = False
    description = ("逐文件真实读盘复制并做备份后哈希比对，登记多介质备份的"
                   "校验和与聚合指纹，生成 tar/zip 归档并做恢复演练")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.chunk = int(self.config["chunk_size_bytes"])
        self.min_media = int(self.config["min_media_copies"])
        self.source_root = ""
        self.backup_root = ""
        self.archive_root = ""
        self.restore_root = ""
        self.sources: list[SourceFile] = []
        self.media: list[MediaTarget] = []
        self.entries: list[BackupEntry] = []
        self.checksum_records: list[ChecksumRecord] = []
        self.archives: list[ArchiveRecord] = []
        self.restore_drills: list[RestoreDrill] = []
        self.copy_issues: list[IntegrityIssue] = []
        self.recompute_issues: list[IntegrityIssue] = []
        self.disk_issues: list[IntegrityIssue] = []
        self.recomputed: list[dict[str, Any]] = []
        self.conservation: dict[str, Any] = {}
        self.tamper_drill: dict[str, Any] = {}
        self.aggregate_fp = ""
        self.registered_at = ""
        self.generated_at = ""
        self.data_origin = ""
        self.notice = ""
        self.synthetic = False
        self.expected_source_count = 0
        self.upstream_available = False
        self.selftest_results: list[dict[str, Any]] = []
        self.state: dict[str, Any] = {}

    def _json(self, rel: str) -> Any:
        try:
            return io.read_json(self.store.resolve(rel))
        except (FileNotFoundError, OSError, ValueError):
            return {}

    def _text(self, rel: str) -> str:
        try:
            return self.store.read_text(rel)
        except (FileNotFoundError, OSError):
            return ""

    def _ensure_managed_dirs(self) -> None:
        """确保本步骤管理的输出子目录存在；不删除任何既有文件。"""
        names = {self.source_root, self.backup_root,
                 self.archive_root, self.restore_root}
        names.update(m.target_dir for m in self.media)
        for name in names:
            self.store.resolve(name).mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        loaded = load_backup_input(self.ctx, self.config)
        payload = loaded["payload"]
        self.chunk = loaded["chunk"]
        self.min_media = loaded["min_media"]
        self.source_root = loaded["roots"]["source_root"]
        self.backup_root = loaded["roots"]["backup_root"]
        self.archive_root = loaded["roots"]["archive_root"]
        self.restore_root = loaded["roots"]["restore_root"]
        self.expected_source_count = len(loaded["raw_files"])

        # 可选上游：064 完整性报告，存在则纳入血缘，缺失不作失败。
        upstream_view = self.ctx.upstream(UPSTREAM_INTEGRITY_STEP,
                                          optional=True)
        self.upstream_available = upstream_view is not None
        self.ctx.event("read_upstream_064",
                       available=self.upstream_available)

        self.media = validate_media_config(loaded["raw_media"],
                                           self.min_media)
        self.sources, payloads = build_sources(loaded["raw_files"],
                                               self.source_root)
        self._ensure_managed_dirs()
        source_paths = materialize_source_files(
            self.store, self.sources, payloads, chunk_size=self.chunk)
        self.ctx.event("materialized_sources", count=len(self.sources))

        self.entries, self.copy_issues = backup_all_copies(
            self.store, self.sources, self.media, source_paths,
            chunk_size=self.chunk)
        self.ctx.event("backup_copies_done", entries=len(self.entries),
                       mismatches=len(self.copy_issues))

        self.registered_at = io.utc_now_iso()
        self.generated_at = self.registered_at
        self.checksum_records = build_checksum_records(
            self.entries, self.registered_at)
        self.aggregate_fp = aggregate_fingerprint(self.entries)

        self.conservation = conservation_report(
            self.sources, self.media, self.store.base, self.entries)
        self.archives = build_all_archives(
            self.store, self.media, self.entries,
            archive_root=self.archive_root, chunk_size=self.chunk)
        self.restore_drills = run_restore_drills(
            self.store, self.media, self.sources, self.archives,
            restore_root=self.restore_root, chunk_size=self.chunk)

        self.recomputed, self.recompute_issues = \
            recompute_checksums_from_disk(
                self.entries, self.store.base, chunk_size=self.chunk)
        self.disk_issues = verify_disk_state(
            self.sources, self.entries, self.store.base,
            chunk_size=self.chunk)
        with tempfile.TemporaryDirectory() as tmp:
            self.tamper_drill = tamper_drill(tmp, chunk_size=self.chunk)

        self.data_origin = ("SYNTHETIC_SELFTEST" if self.ctx.is_selftest
                            else "RESEARCHER_INPUT")
        self.notice = normalize_whitespace(payload.get("notice", ""))
        self.synthetic = bool(payload.get("synthetic", False))

        if self.copy_issues:
            raise HashMismatchError(
                "备份后哈希比对不一致，判不合格并列出：\n  - "
                + "\n  - ".join(i.detail for i in self.copy_issues[:12]))
        if self.recompute_issues or self.disk_issues:
            raise HashMismatchError(
                "校验和复核或磁盘状态核验发现问题，判不合格：\n  - "
                + "\n  - ".join(
                    i.detail for i in
                    (self.recompute_issues + self.disk_issues)[:12]))

        self.state = {
            "generated_at": self.generated_at,
            "registered_at": self.registered_at,
            "data_origin": self.data_origin,
            "notice": self.notice,
            "synthetic": self.synthetic,
            "chunk": self.chunk,
            "min_media": self.min_media,
            "source_root": self.source_root,
            "backup_root": self.backup_root,
            "archive_root": self.archive_root,
            "restore_root": self.restore_root,
            "sources": self.sources,
            "media": self.media,
            "entries": self.entries,
            "checksum_records": self.checksum_records,
            "aggregate_fp": self.aggregate_fp,
            "archives": self.archives,
            "restore_drills": self.restore_drills,
            "copy_issues": self.copy_issues,
            "recomputed": self.recomputed,
            "recompute_issues": self.recompute_issues,
            "disk_issues": self.disk_issues,
            "conservation": self.conservation,
            "tamper_drill": self.tamper_drill,
            "upstream_available": self.upstream_available,
        }

    def _write(self) -> list[Path]:
        store = self.store
        self.selftest_results = self_test()
        selftest_summary = {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
        }
        written: list[Path] = []
        written.append(store.write_json(
            ARTIFACT_MANIFEST, render_manifest_dict(self.state)))
        written.append(store.write_csv(
            ARTIFACT_ENTRIES_CSV,
            render_entries_csv_rows(self.entries),
            fieldnames=list(CSV_FIELDS)))
        written.append(store.write_jsonl(
            ARTIFACT_ENTRIES_JSONL,
            render_entries_jsonl_records(self.entries)))
        sha_lines = render_sha256sum_lines(self.entries)
        written.append(store.write_text(
            ARTIFACT_CHECKSUMS_SHA, "\n".join(sha_lines) + "\n"))
        written.append(store.write_json(
            ARTIFACT_CHECKSUMS_JSON, render_checksums_json(self.state)))
        written.append(store.write_json(
            ARTIFACT_ARCHIVE_META, render_archive_meta_dict(self.state)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_dict(self.state, selftest_summary)))
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": selftest_summary["total"],
            "passed": selftest_summary["passed"],
            "cases": self.selftest_results,
        }))
        written.append(store.write_text(
            ARTIFACT_REPORT_MD, render_report_md(self.state)))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        written = self._write()
        return self.ctx.result(
            artifacts=written,
            metrics={
                "source_count": len(self.sources),
                "media_count": len(self.media),
                "backup_entry_count": len(self.entries),
                "checksum_record_count": len(self.checksum_records),
                "archive_count": len(self.archives),
                "restore_drill_count": len(self.restore_drills),
                "hash_mismatch_count": len(self.copy_issues),
                "recompute_issue_count": len(self.recompute_issues),
                "disk_issue_count": len(self.disk_issues),
                "conservation_all_equal": self.conservation["all_equal"],
                "aggregate_fingerprint": self.aggregate_fp,
                "offsite_copies": sum(1 for m in self.media if m.offsite),
                "archive_formats": list(ARCHIVE_FORMATS),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_064_available": self.upstream_available,
                "upstream_064_used": bool(self.upstream_available),
                "data_origin": self.data_origin,
            },
            note=("源文件、备份副本、介质标识、校验和均来自真实读盘复制与"
                  "分块重算；程序只做备份、核验与登记，不代写研究内容"),
        )

    def _checks(self) -> list[Check]:
        """把 065 的验收标准逐条转成基于产物内容与真实复算的断言。"""
        checks: list[Check] = []
        manifest = self._json(ARTIFACT_MANIFEST)
        raw_entries = manifest.get("entries", []) if isinstance(manifest, dict) else []
        entries_loaded = [BackupEntry.from_dict(x) for x in raw_entries]
        base = self.store.base

        checks.append(Check(
            "main_artifact_parses",
            isinstance(manifest, dict)
            and manifest.get("step") == STEP_NUM
            and manifest.get("slug") == SLUG,
            "主产物 JSON 可解析且步骤号/slug 正确", ARTIFACT_MANIFEST))
        checks.append(Check(
            "manifest_schema_complete",
            isinstance(manifest, dict)
            and all(k in manifest for k in MANIFEST_TOP_FIELDS),
            "清单含 sources/media/entries/checksums/archives/restore_drills/"
            "conservation/integrity/data_origin", ARTIFACT_MANIFEST))
        schema_ok = bool(raw_entries) and all(
            all(f in e and str(e[f]) != "" for f in ENTRY_REQUIRED_FIELDS)
            and bool(HEX64_RE.match(str(e["source_sha256"])))
            and bool(HEX64_RE.match(str(e["backup_sha256"])))
            and int(e["size_bytes"]) >= 0
            for e in raw_entries)
        checks.append(Check(
            "entry_schema_nine_fields",
            schema_ok,
            "每条含 ID/源路径/备份路径/介质/字节数/双 SHA-256/时间/状态且哈希为 64 位",
            ARTIFACT_MANIFEST))
        checks.append(Check(
            "source_count_matches_input",
            isinstance(manifest, dict)
            and len(manifest.get("sources", [])) == self.expected_source_count
            and self.expected_source_count > 0,
            f"源文件数 {self.expected_source_count} 与输入一致",
            ARTIFACT_MANIFEST))
        src_exist = bool(self.sources) and all(
            (base / s.rel_path).is_file() for s in self.sources)
        checks.append(Check(
            "source_files_materialized_on_disk",
            src_exist, "每个源文件真实存在于磁盘", ARTIFACT_MANIFEST))
        src_hash_ok = bool(self.sources) and all(
            hash_equal(chunked_sha256(base / s.rel_path, self.chunk)[0],
                       s.sha256) for s in self.sources)
        checks.append(Check(
            "source_hashes_recompute_match",
            src_hash_ok, "源文件分块重算 SHA-256 与登记一致",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "all_backup_hashes_equal_source",
            bool(self.entries)
            and all(e.hash_match and e.source_sha256 == e.backup_sha256
                    for e in self.entries),
            "复制后源与备份 SHA-256 逐条相等",
            ARTIFACT_ENTRIES_CSV))
        bak_hash_ok = bool(self.entries) and all(
            (base / e.backup_path).is_file()
            and hash_equal(
                chunked_sha256(base / e.backup_path, self.chunk)[0],
                e.backup_sha256)
            for e in self.entries)
        checks.append(Check(
            "backup_hashes_recompute_match",
            bak_hash_ok, "备份副本分块重算 SHA-256 与登记一致",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "no_hash_mismatch_entries",
            not self.copy_issues
            and all(e.status == "copied_verified" for e in self.entries),
            "无哈希不一致条目（不一致即判不合格并列出）",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "media_count_ge_two",
            len(self.media) >= self.min_media and len(self.media) >= 2,
            f"介质/位置副本 {len(self.media)} 份（要求 >= 2）",
            ARTIFACT_MANIFEST))
        distinct, reasons = media_identifiers_distinct(self.media)
        checks.append(Check(
            "media_identifiers_distinct",
            distinct,
            "; ".join(reasons) if reasons else "介质标识互异且归一化距离足够",
            ARTIFACT_MANIFEST))
        offsite_media = [m for m in self.media if m.offsite]
        offsite_ok = bool(offsite_media) and all(
            (base / m.target_dir).is_dir()
            and sum(1 for e in self.entries
                    if e.media_id == m.media_id
                    and (base / e.backup_path).is_file()) == len(self.sources)
            for m in offsite_media)
        checks.append(Check(
            "offsite_copy_registered_and_present",
            offsite_ok, "至少一份异地副本，备份文件真实存在且数量守恒",
            ARTIFACT_MANIFEST))
        checks.append(Check(
            "each_media_backups_exist",
            bool(self.media) and bool(self.entries)
            and all((base / e.backup_path).is_file() for e in self.entries),
            "每个介质的每个备份文件真实存在", ARTIFACT_ENTRIES_CSV))
        cons = self.conservation
        checks.append(Check(
            "conservation_source_equals_each_media",
            bool(cons.get("all_equal"))
            and all(v == len(self.sources)
                    for v in cons.get("per_media_counts", {}).values()),
            "备份守恒：源文件数 = 每份备份文件数", ARTIFACT_MANIFEST))
        checks.append(Check(
            "checksum_registration_recomputable",
            not self.recompute_issues
            and len(self.recomputed) == len(self.entries)
            and all(r["match"] for r in self.recomputed),
            "每个副本校验和逐条可由磁盘重算复核",
            ARTIFACT_CHECKSUMS_JSON))
        fp_ok = bool(entries_loaded) and hash_equal(
            aggregate_fingerprint(entries_loaded),
            str(manifest.get("checksums", {}).get("aggregate_fingerprint", "")))
        checks.append(Check(
            "aggregate_fingerprint_recomputable",
            fp_ok, "聚合清单指纹可由读回条目确定性重算",
            ARTIFACT_CHECKSUMS_JSON))
        sha_text = self._text(ARTIFACT_CHECKSUMS_SHA)
        parsed = parse_sha256sum_lines(sha_text)
        sha_file_ok = len(parsed) == len(self.entries)
        for rel, dig in parsed.items():
            path = base / rel
            if not path.is_file() or not hash_equal(
                    chunked_sha256(path, self.chunk)[0], dig):
                sha_file_ok = False
                break
        checks.append(Check(
            "sha256sum_file_matches_disk",
            sha_file_ok, "校验和文件每行 hash 与磁盘重算一致",
            ARTIFACT_CHECKSUMS_SHA))
        tar_ok = True
        tar_count = 0
        for a in self.archives:
            if a.fmt != "tar.gz":
                continue
            tar_count += 1
            path = base / a.rel_path
            if not path.is_file():
                tar_ok = False
                break
            data = read_tar_gz_bytes(path.read_bytes())
            if len(data) != a.member_count or not a.verified:
                tar_ok = False
                break
        checks.append(Check(
            "tar_gz_archives_readable",
            tar_count > 0 and tar_ok,
            "tar.gz 归档可被标准解析器读回且成员/哈希一致",
            ARTIFACT_ARCHIVE_META))
        zip_ok = True
        zip_count = 0
        for a in self.archives:
            if a.fmt != "zip":
                continue
            zip_count += 1
            path = base / a.rel_path
            if not path.is_file():
                zip_ok = False
                break
            data = read_zip_bytes(path.read_bytes())
            if len(data) != a.member_count or not a.verified:
                zip_ok = False
                break
        checks.append(Check(
            "zip_archives_readable",
            zip_count > 0 and zip_ok,
            "zip 归档可被标准解析器读回且成员/哈希一致",
            ARTIFACT_ARCHIVE_META))
        checks.append(Check(
            "restore_drills_all_match",
            bool(self.restore_drills)
            and all(d.all_match and d.files_compared == len(self.sources)
                    for d in self.restore_drills),
            "恢复演练从归档解包并逐文件比对哈希一致",
            ARTIFACT_ARCHIVE_META))
        drill = self.tamper_drill
        checks.append(Check(
            "tamper_and_missing_detection",
            bool(drill) and drill.get("clean_match") is True
            and drill.get("tamper_detected") is True
            and drill.get("missing_detected") is True,
            "备份内容被改后复算判不一致、删源判缺失",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "disk_state_no_integrity_issues",
            not self.disk_issues,
            "磁盘状态核验无缺源/损坏/篡改问题",
            ARTIFACT_VERIFICATION))
        csv_rows: list[dict[str, str]] = []
        jsonl_rows: list[dict[str, Any]] = []
        chk_json = self._json(ARTIFACT_CHECKSUMS_JSON)
        report = self._text(ARTIFACT_REPORT_MD)
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_ENTRIES_CSV))
            jsonl_rows = io.read_jsonl(
                self.store.resolve(ARTIFACT_ENTRIES_JSONL))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
            jsonl_rows = []
        multi_ok = (
            len(csv_rows) == len(self.entries)
            and len(jsonl_rows) == len(self.entries)
            and isinstance(chk_json, dict)
            and "aggregate_fingerprint" in chk_json
            and bool(report)
            and "备份清单" in report
            and spec_of(STEP_NUM).acceptance[:10] in report)
        checks.append(Check(
            "multi_format_artifacts_parse",
            multi_ok,
            "JSON 主产物 + CSV/JSONL/Markdown + 校验和文件均存在且可解析",
            ARTIFACT_ENTRIES_CSV))
        st = self._json(ARTIFACT_SELFTEST)
        checks.append(Check(
            "embedded_self_test_all_passed",
            isinstance(st, dict) and st.get("total", 0) >= 40
            and st.get("passed") == st.get("total"),
            "内嵌自测 >= 40 且全部通过", ARTIFACT_SELFTEST))
        checks.append(Check(
            "data_provenance_declared",
            isinstance(manifest, dict)
            and manifest.get("data_origin") in
            ("SYNTHETIC_SELFTEST", "RESEARCHER_INPUT")
            and bool(self.ctx.data_origins),
            "主产物声明数据来源且运行期存在输入血缘",
            ARTIFACT_MANIFEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step065


# ---------------------------------------------------------------------------
# 13. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 065 data_backup：真实复制、哈希比对、双介质备份、校验和登记")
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
