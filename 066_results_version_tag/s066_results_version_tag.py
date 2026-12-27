# -*- coding: utf-8 -*-
"""步骤 066/100 · results_version_tag（结果版本标签）。

规格（来自项目根 steps_data.py 的 num=66 条目，本模块不复制一份"看起来一样"
的假规格；运行时通过 spec_of(66) 回读真实规格用于验收断言）：
    职责  : 提交结果，打标签 v1.0-results
    输入  : 057-065（结果集、运行环境快照、分析代码的登记）
    输出  : Git 标签 v1.0-results
    产物  : outputs/066_tag.txt
    验收  : 结果+环境+代码同标签；标签说明写清复现命令

本模块做的是一件真实、有限、可复算的软件工作：把"结果文件清单 +
环境快照引用 + 代码文件清单 + 复现命令"组装成一个带 schema、带语义化版本、
带规范化内容指纹、带逐文件 SHA-256 完整性核验、带程序化拦截门的结构化
**结果版本标签**。

它明确不做、也绝不伪装做的事：
    * 不调用 git、不创建真实的 Git 对象、不把文本改名冒充二进制标签对象；
      环境里没有可写的 Git 仓库，本步产出的是"标签说明文件"（066_tag.txt），
      真实记录标签应绑定的三类引用与复现命令，供后续由研究者据此执行打标签。
    * 不代替研究者决定标签名或版本；tag_name / baseline_version / 三类登记 /
      复现命令全部来自 ``inputs/066_input.json``（自检模式来自
      ``selftest_inputs/066_input.json``），缺输入即阻塞。
    * 不把"登记了一个哈希字符串"谎称为"文件已核验"。每个登记项都在运行时
      真实解析到项目内文件、逐文件读盘计算 SHA-256，并与登记值比对；任一
      缺失 / 悬空 / 越界 / 哈希不符，程序化拦截打标签（抛 TagIntegrityError，
      不产出合格标签）。
    * 不把自检合成数据冒充真实材料：selftest 模式产出的每个文件都声明
      data_origin=SYNTHETIC_SELFTEST 并携带 notice 原文。

标签 schema（8 个要素，缺一不可）：
    1. 标签名 tag_name
    2. 语义化版本 version（SemVer：major.minor.patch[-prerelease][+build]）
    3. 创建时间 created_at
    4. 结果文件清单 result_files（逐项 path / role / SHA-256）
    5. 环境快照引用 environment（snapshot_ref / SHA-256 / toolchain）
    6. 代码文件清单 code_files（逐项 path / role / SHA-256）
    7. 复现命令 repro（命令字符串 / 工作目录 / 预期产物 / 参数）
    8. 说明 description

真实实现的能力（全部在本文件内联，可复算、可自测）：
    * 语义化版本解析、格式化、major/minor/patch bump 与三段比较；
    * 从 ``v1.0-results`` 这类标签名反解语义化版本核心；
    * 三类清单守恒校验与按规范化路径去重；
    * 规范化标签内容的 SHA-256 指纹与可复核重算；
    * 逐文件真实读盘 SHA-256 与登记比对（缺失/悬空/越界/哈希不符均拦截）；
    * 工作树 clean/dirty 变更检测（登记哈希 vs 当前读盘哈希）；
    * 标签唯一性与重复检测；
    * 复现命令成文校验（非空 / 可执行入口 / 产物引用 / 工作目录 / 参数）
      与"预期产物 == 本步真实产物"一致性校验；
    * 程序化拦截门 gate_tagging 汇总全部条件；
    * 拦截探针（含故意哈希不符样本）验证拦截逻辑确实生效；
    * 多格式渲染：txt 主产物 + JSON + CSV + Markdown + 清单 JSONL +
      自测记录 + 核验记录。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包；所有规范化、哈希、解析、核验、
渲染、自测均在本文件内真实实现，可直接单跑：

    python 066_results_version_tag/s066_results_version_tag.py --self-test
    python 066_results_version_tag/s066_results_version_tag.py --selftest
    python -m research_agent run 66 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（066_results_version_tag/），不是 Python 包。
# 加入项目根，使独立运行 `python 066_results_version_tag/s066_...py --self-test`
# 时仍能导入 research_agent 框架。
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
# 0. 常量、枚举与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 66
SLUG = "results_version_tag"

# 主产物名必须与 spec_of(66).artifact_rel 一致；其余为本步补充产物。
ARTIFACT_TXT = "066_tag.txt"
ARTIFACT_JSON = "066_tag.json"
ARTIFACT_CSV = "066_manifest.csv"
ARTIFACT_MD = "066_tag.md"
ARTIFACT_JSONL = "066_manifest.jsonl"
ARTIFACT_SELFTEST = "066_self_test.json"
ARTIFACT_VERIFICATION = "066_verification.json"

INPUT_NAME = "066_input"

# 本步会写出的全部产物文件名；复现命令的"预期产物"必须来自这个集合，
# 否则视为产物引用悬空（check_repro_artifact_consistency 会拦截）。
ALL_ARTIFACTS = (
    ARTIFACT_TXT, ARTIFACT_JSON, ARTIFACT_CSV, ARTIFACT_MD,
    ARTIFACT_JSONL, ARTIFACT_SELFTEST, ARTIFACT_VERIFICATION,
)

# 方法学默认参数；全部允许被 ctx.config_value() 覆盖。
DEFAULT_MIN_RESULT_FILES = 1
DEFAULT_MIN_CODE_FILES = 1
DEFAULT_REQUIRE_ENTRYPOINT = True
DEFAULT_REQUIRE_ARTIFACT_REF = True
DEFAULT_ALLOW_PRERELEASE = True

# 三类引用角色；"结果+环境+代码同标签"要求三者同时出现。
REF_ROLES = frozenset({"result", "environment", "code"})
CATEGORIES = ("result", "environment", "code")
BUMP_LEVELS = ("major", "minor", "patch")
CHANGE_STATES = ("clean", "dirty")

# 完整性问题原因；拦截探针据此声明"应当被拦截的理由"。
ISSUE_REASONS = (
    "unsafe_path",       # 路径越界/绝对/含 .. /盘符
    "missing_file",      # 登记项解析不到真实文件（悬空引用）
    "invalid_digest",    # 登记哈希不是合法 64 位十六进制
    "hash_mismatch",     # 真实读盘哈希与登记不符
)

# 标准语义化版本：可选的 v 前缀、三段数字、可选预发布与构建元数据。
SEMVER_RE = re.compile(
    r"^[vV]?(\d+)\.(\d+)\.(\d+)"
    r"(?:-([0-9A-Za-z][0-9A-Za-z.-]*))?"
    r"(?:\+([0-9A-Za-z][0-9A-Za-z.-]*))?$"
)
# 标签名里的版本核心（如 v1.0-results -> 1 / 0 / 补 0 / prerelease=results）。
TAG_VERSION_RE = re.compile(
    r"^[vV]?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:-([0-9A-Za-z][0-9A-Za-z.-]*))?"
)
# 合法 SHA-256（64 位十六进制）。
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
# 可执行入口检测：python / python3 / .py / -m / bash / sh / research_agent。
ENTRYPOINT_RE = re.compile(
    r"(?:\bpython3?\b|\.py\b|-\s?m\b|\bbash\b|\bsh\b|research_agent)"
)
# 空白折叠。
WHITESPACE_RE = re.compile(r"\s+")
# Windows 盘符开头的绝对路径。
DRIVE_RE = re.compile(r"^[A-Za-z]:")

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class TagSchemaError(ValueError):
    """标签登记材料不符合 schema（字段缺失、类型错误、枚举越界）。"""


class SemVerError(ValueError):
    """语义化版本字符串无法解析，或 bump 级别非法。"""


class TagIntegrityError(ValueError):
    """逐文件完整性核验不通过，程序化拦截打标签。"""


class ReproCommandError(ValueError):
    """复现命令未成文（缺命令/入口/产物引用/工作目录/参数）。"""


class TagUniquenessError(ValueError):
    """标签名与已有标签重复，拒绝重复打标签。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class FileRef:
    """单个被登记文件：规范化相对路径、角色、登记 SHA-256、备注。"""

    path: str
    sha256: str
    role: str = "result"
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "role": self.role,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FileRef":
        return cls(
            path=str(payload.get("path", "")),
            sha256=str(payload.get("sha256", "")),
            role=str(payload.get("role", "result")),
            note=str(payload.get("note", "")),
        )

    def normalized_path(self) -> str:
        return normalize_relpath(self.path)


@dataclass
class SemVer:
    """语义化版本；prerelease / build 允许为空字符串。"""

    major: int = 0
    minor: int = 0
    patch: int = 0
    prerelease: str = ""
    build: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "major": self.major,
            "minor": self.minor,
            "patch": self.patch,
            "prerelease": self.prerelease,
            "build": self.build,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SemVer":
        return cls(
            major=int(payload.get("major", 0)),
            minor=int(payload.get("minor", 0)),
            patch=int(payload.get("patch", 0)),
            prerelease=str(payload.get("prerelease", "")),
            build=str(payload.get("build", "")),
        )

    def core(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)


@dataclass
class ReproCommand:
    """复现命令：命令字符串、工作目录、预期产物、参数、备注。"""

    command: str = ""
    working_dir: str = ""
    expected_artifacts: list[str] = field(default_factory=list)
    parameters: dict[str, Any] = field(default_factory=dict)
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "working_dir": self.working_dir,
            "expected_artifacts": list(self.expected_artifacts),
            "parameters": dict(self.parameters),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReproCommand":
        raw_artifacts = payload.get("expected_artifacts", [])
        if isinstance(raw_artifacts, str):
            artifacts = [a.strip() for a in raw_artifacts.split(",") if a.strip()]
        else:
            artifacts = [str(a) for a in raw_artifacts]
        raw_params = payload.get("parameters", {})
        params = dict(raw_params) if isinstance(raw_params, dict) else {}
        return cls(
            command=str(payload.get("command", "")),
            working_dir=str(payload.get("working_dir", "")),
            expected_artifacts=artifacts,
            parameters=params,
            note=str(payload.get("note", "")),
        )


@dataclass
class EnvironmentRef:
    """环境快照引用：快照文件、SHA-256、工具链、采集时间、备注。"""

    snapshot_ref: str = ""
    sha256: str = ""
    toolchain: dict[str, Any] = field(default_factory=dict)
    captured_at: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "snapshot_ref": self.snapshot_ref,
            "sha256": self.sha256,
            "toolchain": dict(self.toolchain),
            "captured_at": self.captured_at,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EnvironmentRef":
        raw_tool = payload.get("toolchain", {})
        tool = dict(raw_tool) if isinstance(raw_tool, dict) else {}
        return cls(
            snapshot_ref=str(payload.get("snapshot_ref", "")),
            sha256=str(payload.get("sha256", "")),
            toolchain=tool,
            captured_at=str(payload.get("captured_at", "")),
            note=str(payload.get("note", "")),
        )

    def as_file_ref(self) -> FileRef:
        """把环境快照引用折叠为一个 FileRef，复用逐文件核验逻辑。"""
        return FileRef(
            path=normalize_relpath(self.snapshot_ref),
            sha256=self.sha256,
            role="environment",
            note=self.note,
        )


@dataclass
class TagRecord:
    """完整标签 schema：8 要素 + 规范化内容指纹 + 前序标签。"""

    tag_name: str = ""
    version: SemVer = field(default_factory=SemVer)
    created_at: str = ""
    result_files: list[FileRef] = field(default_factory=list)
    environment: EnvironmentRef = field(default_factory=EnvironmentRef)
    code_files: list[FileRef] = field(default_factory=list)
    repro: ReproCommand = field(default_factory=ReproCommand)
    description: str = ""
    previous_tags: list[str] = field(default_factory=list)
    fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag_name": self.tag_name,
            "version": self.version.to_dict(),
            "created_at": self.created_at,
            "result_files": [r.to_dict() for r in self.result_files],
            "environment": self.environment.to_dict(),
            "code_files": [r.to_dict() for r in self.code_files],
            "repro": self.repro.to_dict(),
            "description": self.description,
            "previous_tags": list(self.previous_tags),
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TagRecord":
        raw_version = payload.get("version", {})
        version = (SemVer.from_dict(raw_version)
                   if isinstance(raw_version, dict) else SemVer())
        raw_env = payload.get("environment", {})
        env = (EnvironmentRef.from_dict(raw_env)
               if isinstance(raw_env, dict) else EnvironmentRef())
        raw_repro = payload.get("reproducibility", payload.get("repro", {}))
        repro = (ReproCommand.from_dict(raw_repro)
                 if isinstance(raw_repro, dict) else ReproCommand())
        results_raw = payload.get("result_files", [])
        code_raw = payload.get("code_files", [])
        prev_raw = payload.get("previous_tags", [])
        return cls(
            tag_name=str(payload.get("tag_name", "")),
            version=version,
            created_at=str(payload.get("created_at", "")),
            result_files=[FileRef.from_dict(r) for r in results_raw
                          if isinstance(r, dict)],
            environment=env,
            code_files=[FileRef.from_dict(r) for r in code_raw
                        if isinstance(r, dict)],
            repro=repro,
            description=str(payload.get("description", "")),
            previous_tags=[str(t) for t in prev_raw],
            fingerprint=str(payload.get("fingerprint", "")),
        )

    def all_refs(self) -> list[FileRef]:
        """三类清单展开为一个列表，便于逐文件统一核验。"""
        return list(self.result_files) + [self.environment.as_file_ref()] \
            + list(self.code_files)


@dataclass
class IntegrityIssue:
    """一条完整性问题；verify_file_ref 返回它表示"该登记项不合格"。"""

    category: str
    path: str
    reason: str
    expected: str = ""
    actual: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "path": self.path,
            "reason": self.reason,
            "expected": self.expected,
            "actual": self.actual,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IntegrityIssue":
        return cls(
            category=str(payload.get("category", "")),
            path=str(payload.get("path", "")),
            reason=str(payload.get("reason", "")),
            expected=str(payload.get("expected", "")),
            actual=str(payload.get("actual", "")),
            detail=str(payload.get("detail", "")),
        )


@dataclass
class LoadedInput:
    """装载结果：标签草稿 + 拦截探针 + 生效配置（用于 JSON 往返自测）。"""

    tag: TagRecord
    probes: list[dict[str, Any]]
    config: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag": self.tag.to_dict(),
            "probes": [dict(p) for p in self.probes],
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LoadedInput":
        raw_tag = payload.get("tag", {})
        tag = TagRecord.from_dict(raw_tag) if isinstance(raw_tag, dict) \
            else TagRecord()
        probes = [dict(p) for p in payload.get("probes", [])
                  if isinstance(p, dict)]
        raw_config = payload.get("config", {})
        config = dict(raw_config) if isinstance(raw_config, dict) else {}
        return cls(tag=tag, probes=probes, config=config)


# ---------------------------------------------------------------------------
# 3. 内联工具函数：文本/路径规范化、SHA-256 内核
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠任意空白为单个空格并去除首尾；用于规范化比较与指纹。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def normalize_relpath(text: str) -> str:
    """规范化登记路径：统一分隔符、去 ./ 前缀、去首尾空白。

    刻意不消解 ``..`` 段、不去前导 ``/``：这两类形态必须保留给
    is_safe_relpath 判定为越界，避免把危险路径悄悄"洗白"。
    """
    cleaned = str(text).strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.strip()


def is_safe_relpath(path: str) -> bool:
    """判定登记路径是否可安全解析到项目根内的相对文件。"""
    if not path or "\x00" in path:
        return False
    if path.startswith("/") or path.startswith("\\"):
        return False
    if DRIVE_RE.match(path):
        return False
    segments = path.split("/")
    if any(seg == ".." for seg in segments):
        return False
    if "\\" in path:
        return False
    return True


def sha256_of_bytes(payload: bytes) -> str:
    """内联 SHA-256（字节）；与 hashlib.sha256 等价，便于自测参考值比对。"""
    digest = hashlib.sha256()
    digest.update(payload)
    return digest.hexdigest()


def sha256_of_text(text: str) -> str:
    """对 UTF-8 文本计算 SHA-256。"""
    return sha256_of_bytes(str(text).encode("utf-8"))


def sha256_of_file(path: Path) -> str:
    """逐块真实读盘计算 SHA-256；文件较大时避免一次性载入内存。"""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 128), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_sha256_hex(value: str) -> bool:
    """登记哈希必须是合法 64 位十六进制字符串。"""
    return bool(SHA256_RE.match(str(value).strip()))


def canonical_json(obj: Any) -> str:
    """规范化 JSON：键排序、紧凑分隔、不转义非 ASCII；用于指纹与可复核重算。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


# ---------------------------------------------------------------------------
# 4. 语义化版本：解析、格式化、bump、比较、标签名反解
# ---------------------------------------------------------------------------


def parse_semver(raw: str) -> SemVer:
    """解析标准语义化版本；失败抛 SemVerError（拒绝静默兜底）。"""
    match = SEMVER_RE.match(str(raw).strip())
    if match is None:
        raise SemVerError(f"非法语义化版本：{raw!r}")
    return SemVer(
        major=int(match.group(1)),
        minor=int(match.group(2)),
        patch=int(match.group(3)),
        prerelease=match.group(4) or "",
        build=match.group(5) or "",
    )


def format_semver(version: SemVer) -> str:
    """把 SemVer 格式化回标准字符串（往返一致）。"""
    core = f"{version.major}.{version.minor}.{version.patch}"
    if version.prerelease:
        core += "-" + version.prerelease
    if version.build:
        core += "+" + version.build
    return core


def bump_semver(version: SemVer, level: str) -> str:
    """按 major/minor/patch 递增；bump 时低位段清零、预发布与构建元数据丢弃。"""
    if level not in BUMP_LEVELS:
        raise SemVerError(f"非法 bump 级别：{level!r}（应为 {BUMP_LEVELS}）")
    major, minor, patch = version.major, version.minor, version.patch
    if level == "major":
        major, minor, patch = major + 1, 0, 0
    elif level == "minor":
        minor, patch = minor + 1, 0
    else:
        patch = patch + 1
    return format_semver(SemVer(major, minor, patch, "", ""))


def compare_semver(left: SemVer, right: SemVer) -> int:
    """比较三段核心版本；返回 -1 / 0 / 1（预发布不参与本次科研流程比较）。"""
    if left.core() < right.core():
        return -1
    if left.core() > right.core():
        return 1
    return 0


def version_from_tag_name(tag_name: str) -> SemVer:
    """从 ``v1.0-results`` 这类标签名反解版本核心，缺段补 0。"""
    match = TAG_VERSION_RE.match(str(tag_name).strip())
    if match is None:
        raise SemVerError(f"标签名不含可解析版本：{tag_name!r}")
    return SemVer(
        major=int(match.group(1)),
        minor=int(match.group(2) or 0),
        patch=int(match.group(3) or 0),
        prerelease=match.group(4) or "",
        build="",
    )


# ---------------------------------------------------------------------------
# 5. 三类清单：去重、守恒、规范化指纹
# ---------------------------------------------------------------------------


def dedupe_file_refs(refs: Sequence[FileRef]) -> tuple[list[FileRef], list[dict[str, Any]]]:
    """按规范化路径去重，保留首次出现；返回 (保留列表, 重复记录列表)。"""
    kept: list[FileRef] = []
    seen: dict[str, int] = {}
    duplicates: list[dict[str, Any]] = []
    for index, ref in enumerate(refs):
        key = ref.normalized_path()
        if key in seen:
            duplicates.append({
                "path": key,
                "duplicate_of_index": seen[key],
                "index": index,
                "reason": "duplicate_path",
            })
        else:
            seen[key] = index
            kept.append(ref)
    return kept, duplicates


def check_manifest_conservation(result_files: Sequence[FileRef],
                                environment: EnvironmentRef,
                                code_files: Sequence[FileRef],
                                config: Mapping[str, Any]) -> tuple[bool, list[str], dict[str, Any]]:
    """三类清单守恒校验：各自非空、内部无重复、跨类路径不重复。"""
    issues: list[str] = []
    min_result = int(config.get("min_result_files", DEFAULT_MIN_RESULT_FILES))
    min_code = int(config.get("min_code_files", DEFAULT_MIN_CODE_FILES))
    if len(result_files) < min_result:
        issues.append("result_category_empty")
    if len(code_files) < min_code:
        issues.append("code_category_empty")
    if not environment.snapshot_ref.strip():
        issues.append("environment_category_empty")

    for label, refs in (("result", result_files), ("code", code_files)):
        kept, dups = dedupe_file_refs(refs)
        if dups:
            issues.append(f"{label}_duplicate_path")

    result_paths = {r.normalized_path() for r in result_files}
    code_paths = {r.normalized_path() for r in code_files}
    env_path = environment.as_file_ref().normalized_path()
    if result_paths & code_paths:
        issues.append("cross_category_duplicate_result_code")
    if env_path and env_path in (result_paths | code_paths):
        issues.append("cross_category_duplicate_environment")

    total = len(result_files) + len(code_files) + (1 if env_path else 0)
    distinct = len(result_paths | code_paths | ({env_path} if env_path else set()))
    stats = {
        "result_count": len(result_files),
        "code_count": len(code_files),
        "environment_count": 1 if env_path else 0,
        "total": total,
        "distinct": distinct,
    }
    return (len(issues) == 0, issues, stats)


def canonical_tag_payload(tag: TagRecord) -> dict[str, Any]:
    """构造规范化标签内容：清单按路径排序、文本折叠、键结构固定。

    刻意不包含运行时生成时间戳，使指纹只依赖标签自身内容，
    从而可在任意时刻"可复核重算"并得到同一结果。
    """
    def ref_entry(ref: FileRef) -> dict[str, Any]:
        return {
            "path": ref.normalized_path(),
            "role": ref.role,
            "sha256": ref.sha256.strip().lower(),
        }

    payload = {
        "tag_name": normalize_whitespace(tag.tag_name),
        "version": format_semver(tag.version),
        "created_at": tag.created_at.strip(),
        "description": normalize_whitespace(tag.description),
        "result_files": sorted((ref_entry(r) for r in tag.result_files),
                               key=lambda e: e["path"]),
        "environment": {
            "snapshot_ref": tag.environment.as_file_ref().normalized_path(),
            "sha256": tag.environment.sha256.strip().lower(),
            "toolchain": {str(k): str(v) for k, v in
                          sorted(tag.environment.toolchain.items())},
        },
        "code_files": sorted((ref_entry(r) for r in tag.code_files),
                             key=lambda e: e["path"]),
        "reproducibility": {
            "command": normalize_whitespace(tag.repro.command),
            "working_dir": tag.repro.working_dir.strip(),
            "expected_artifacts": sorted(a.strip() for a in
                                         tag.repro.expected_artifacts),
            "parameters": {str(k): str(v) for k, v in
                           sorted(tag.repro.parameters.items())},
        },
        "previous_tags": sorted(t.strip() for t in tag.previous_tags),
    }
    return payload


def tag_fingerprint(tag: TagRecord) -> str:
    """标签规范化内容的 SHA-256 指纹；可复核重算。"""
    return sha256_of_text(canonical_json(canonical_tag_payload(tag)))


def recompute_fingerprint(tag: TagRecord) -> str:
    """独立重算入口：走一遍 JSON 往返再算指纹，验证 schema 往返不失真。"""
    return tag_fingerprint(TagRecord.from_dict(tag.to_dict()))


# ---------------------------------------------------------------------------
# 6. 逐文件真实读盘核验、变更检测、唯一性、复现命令、拦截门
# ---------------------------------------------------------------------------


def verify_file_ref(ref: FileRef, root: Path,
                    category: str = "result") -> IntegrityIssue | None:
    """逐文件真实读盘计算 SHA-256 并与登记比对。

    返回 None 表示该登记项合格；否则返回 IntegrityIssue 说明不合格原因。
    检查顺序：路径安全 -> 文件存在 -> 登记哈希合法 -> 真实读盘比对。
    任一环节不合格都不会继续，避免用危险路径或空值蒙混过关。
    """
    path = normalize_relpath(ref.path)
    if not is_safe_relpath(path):
        return IntegrityIssue(
            category=category, path=path, reason="unsafe_path",
            detail="登记路径越界/绝对/含上级段，拒绝解析",
        )
    target = (Path(root) / path)
    if not target.is_file():
        return IntegrityIssue(
            category=category, path=path, reason="missing_file",
            detail="登记项解析不到真实文件（悬空引用）",
        )
    if not is_sha256_hex(ref.sha256):
        return IntegrityIssue(
            category=category, path=path, reason="invalid_digest",
            expected=ref.sha256, detail="登记 SHA-256 非 64 位十六进制",
        )
    actual = sha256_of_file(target)
    if actual.lower() != ref.sha256.strip().lower():
        return IntegrityIssue(
            category=category, path=path, reason="hash_mismatch",
            expected=ref.sha256.strip().lower(), actual=actual,
            detail="真实读盘 SHA-256 与登记值不符",
        )
    return None


def verify_category(refs: Sequence[FileRef], root: Path,
                    category: str) -> tuple[list[IntegrityIssue], list[dict[str, Any]]]:
    """核验一类清单；返回 (问题列表, 合格明细列表含真实读盘哈希)。"""
    issues: list[IntegrityIssue] = []
    verified: list[dict[str, Any]] = []
    for ref in refs:
        issue = verify_file_ref(ref, root, category)
        if issue is None:
            path = normalize_relpath(ref.path)
            verified.append({
                "category": category,
                "path": path,
                "role": ref.role,
                "sha256_registered": ref.sha256.strip().lower(),
                "sha256_actual": sha256_of_file(Path(root) / path),
                "verified": True,
            })
        else:
            issues.append(issue)
    return issues, verified


def detect_changes(expected: Mapping[str, str],
                   actual: Mapping[str, str]) -> dict[str, Any]:
    """工作树变更检测：登记哈希映射 vs 当前读盘哈希映射。

    clean 表示两类映射键集合相同且每个键的哈希一致；否则 dirty，
    并列出 added / removed / modified 三类差异。
    """
    exp = {k: str(v).lower() for k, v in expected.items()}
    act = {k: str(v).lower() for k, v in actual.items()}
    added = sorted(set(act) - set(exp))
    removed = sorted(set(exp) - set(act))
    modified = sorted(p for p in (set(exp) & set(act))
                      if exp[p] != act[p])
    state = "dirty" if (added or removed or modified) else "clean"
    return {
        "state": state,
        "added": added,
        "removed": removed,
        "modified": modified,
        "compared": len(exp),
        "observed": len(act),
    }


def check_tag_uniqueness(tag_name: str,
                         previous_tags: Sequence[str]) -> tuple[bool, list[str]]:
    """标签唯一性检测；大小写不敏感，返回 (是否唯一, 冲突标签列表)。"""
    norm = str(tag_name).strip().lower()
    duplicates = [str(t) for t in previous_tags
                  if str(t).strip().lower() == norm]
    return (len(duplicates) == 0, duplicates)


def validate_repro_command(repro: ReproCommand,
                           main_artifact: str,
                           config: Mapping[str, Any]) -> tuple[bool, list[str]]:
    """复现命令成文校验：命令非空、含可执行入口、含产物引用、工作目录、参数。"""
    issues: list[str] = []
    command = repro.command.strip()
    if not command:
        issues.append("empty_command")
    require_entry = bool(config.get("require_entrypoint",
                                   DEFAULT_REQUIRE_ENTRYPOINT))
    require_ref = bool(config.get("require_artifact_ref",
                                  DEFAULT_REQUIRE_ARTIFACT_REF))
    if require_entry and not ENTRYPOINT_RE.search(command):
        issues.append("no_executable_entrypoint")
    if not repro.working_dir.strip():
        issues.append("empty_working_dir")
    if not isinstance(repro.parameters, dict) or not repro.parameters:
        issues.append("empty_parameters")
    if not repro.expected_artifacts:
        issues.append("empty_expected_artifacts")
    artifact_ref = (main_artifact in command
                    or main_artifact in [a.strip() for a in
                                         repro.expected_artifacts])
    if require_ref and not artifact_ref:
        issues.append("no_artifact_reference")
    return (len(issues) == 0, issues)


def check_repro_artifact_consistency(repro: ReproCommand) -> tuple[bool, list[str]]:
    """复现命令"预期产物"必须全部属于本步真实产物集合，否则引用悬空。"""
    declared = set(ALL_ARTIFACTS)
    missing = [str(a).strip() for a in repro.expected_artifacts
               if str(a).strip() not in declared]
    return (len(missing) == 0, missing)


def gate_tagging(tag: TagRecord, *,
                 integrity_issues: Sequence[IntegrityIssue],
                 change_state: str,
                 unique: bool,
                 repro_ok: bool,
                 repro_consistency_ok: bool,
                 conservation_ok: bool,
                 fingerprint_ok: bool,
                 semver_ok: bool) -> tuple[bool, list[str]]:
    """程序化拦截门：汇总全部硬性条件，任一不达标即拒绝打标签。"""
    reasons: list[str] = []
    if integrity_issues:
        reasons.append(
            f"integrity_failed:{len(integrity_issues)}_issues")
    if change_state != "clean":
        reasons.append(f"worktree_{change_state}")
    if not unique:
        reasons.append("duplicate_tag_name")
    if not repro_ok:
        reasons.append("repro_command_incomplete")
    if not repro_consistency_ok:
        reasons.append("repro_artifact_reference_dangling")
    if not conservation_ok:
        reasons.append("manifest_not_conserved")
    if not fingerprint_ok:
        reasons.append("fingerprint_mismatch")
    if not semver_ok:
        reasons.append("semver_core_mismatch")
    if not is_sha256_hex(tag.fingerprint):
        reasons.append("missing_or_invalid_fingerprint")
    return (len(reasons) == 0, reasons)


# ---------------------------------------------------------------------------
# 7. 输入装载：只从 require_input 读取真实录入材料
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学参数，全部允许被 ctx.config_value() 覆盖。"""
    return {
        "min_result_files": int(ctx.config_value(
            "066_min_result_files", DEFAULT_MIN_RESULT_FILES)),
        "min_code_files": int(ctx.config_value(
            "066_min_code_files", DEFAULT_MIN_CODE_FILES)),
        "require_entrypoint": bool(ctx.config_value(
            "066_require_entrypoint", DEFAULT_REQUIRE_ENTRYPOINT)),
        "require_artifact_ref": bool(ctx.config_value(
            "066_require_artifact_ref", DEFAULT_REQUIRE_ARTIFACT_REF)),
        "allow_prerelease": bool(ctx.config_value(
            "066_allow_prerelease", DEFAULT_ALLOW_PRERELEASE)),
    }


def coerce_file_ref(raw: Any, expected_role: str, where: str) -> FileRef:
    """把输入里的登记项解析为 FileRef；字段缺失直接抛 schema 错误。"""
    if not isinstance(raw, dict):
        raise TagSchemaError(f"{where} 必须是对象")
    path = normalize_relpath(str(raw.get("path", "")))
    if not path:
        raise TagSchemaError(f"{where}.path 为空")
    return FileRef(
        path=path,
        sha256=str(raw.get("sha256", "")).strip().lower(),
        role=str(raw.get("role", "")).strip() or expected_role,
        note=str(raw.get("note", "")),
    )


def coerce_environment(raw: Any) -> EnvironmentRef:
    """解析环境快照引用。"""
    if not isinstance(raw, dict):
        raise TagSchemaError("environment 必须是对象")
    return EnvironmentRef(
        snapshot_ref=normalize_relpath(str(raw.get("snapshot_ref", ""))),
        sha256=str(raw.get("sha256", "")).strip().lower(),
        toolchain=dict(raw.get("toolchain", {}))
        if isinstance(raw.get("toolchain", {}), dict) else {},
        captured_at=str(raw.get("captured_at", "")),
        note=str(raw.get("note", "")),
    )


def coerce_repro(raw: Any) -> ReproCommand:
    """解析复现命令；命令字符串为空也先保留，由拦截门给出明确拒绝理由。"""
    if not isinstance(raw, dict):
        raise TagSchemaError("reproducibility 必须是对象")
    return ReproCommand.from_dict(raw)


def coerce_probes(raw: Any) -> list[dict[str, Any]]:
    """解析拦截探针；每条必须声明 expected_block_reason。"""
    if not isinstance(raw, list):
        raise TagSchemaError("interception_probes 必须是数组")
    probes: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise TagSchemaError(f"interception_probes[{index}] 必须是对象")
        reason = str(item.get("expected_block_reason", "")).strip()
        if reason not in ISSUE_REASONS:
            raise TagSchemaError(
                f"interception_probes[{index}].expected_block_reason 非法：{reason!r}")
        probes.append({
            "path": normalize_relpath(str(item.get("path", ""))),
            "role": str(item.get("role", "result")),
            "sha256": str(item.get("sha256", "")).strip().lower(),
            "expected_block_reason": reason,
            "note": str(item.get("note", "")),
        })
    return probes


def load_payload(ctx: Any, config: Mapping[str, Any]) -> LoadedInput:
    """装载 066_input.json，结构化成标签草稿 + 拦截探针。

    缺输入由 ctx.require_input 抛 EvidenceError 阻塞，绝不兜底造假数据。
    """
    raw = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(raw, dict):
        raise TagSchemaError("066_input.json 顶层必须是对象")
    if not isinstance(raw.get("result_files"), list):
        raise TagSchemaError("066_input.json 缺 result_files 数组")
    if not isinstance(raw.get("code_files"), list):
        raise TagSchemaError("066_input.json 缺 code_files 数组")
    if not isinstance(raw.get("previous_tags"), list):
        raise TagSchemaError("066_input.json 缺 previous_tags 数组")

    version = parse_semver(str(raw.get("baseline_version", "1.0.0")))
    result_files = [coerce_file_ref(x, "result", f"result_files[{i}]")
                    for i, x in enumerate(raw["result_files"])]
    code_files = [coerce_file_ref(x, "code", f"code_files[{i}]")
                  for i, x in enumerate(raw["code_files"])]
    environment = coerce_environment(raw.get("environment", {}))
    repro = coerce_repro(raw.get("reproducibility", {}))
    probes = coerce_probes(raw.get("interception_probes", []))

    tag = TagRecord(
        tag_name=str(raw.get("tag_name", "")).strip(),
        version=version,
        created_at=str(raw.get("created_at", "")).strip(),
        result_files=result_files,
        environment=environment,
        code_files=code_files,
        repro=repro,
        description=str(raw.get("description", "")).strip(),
        previous_tags=[str(t) for t in raw["previous_tags"]],
        fingerprint="",
    )
    tag.fingerprint = tag_fingerprint(tag)
    return LoadedInput(tag=tag, probes=probes, config=dict(config))


# ---------------------------------------------------------------------------
# 8. 核心评估：真实读盘核验 + 拦截门 + 探针演示
# ---------------------------------------------------------------------------


def evaluate_tag(loaded: LoadedInput, root: Path) -> dict[str, Any]:
    """对标签执行全部真实计算，返回可直接写入产物的评估字典。

    这一步不写文件，只读盘计算；因此 self_test 也能用内存构造的
    LoadedInput 复用其中大部分纯函数。
    """
    tag = loaded.tag
    config = loaded.config

    # (1) 三类清单逐文件真实读盘核验
    result_issues, result_verified = verify_category(
        tag.result_files, root, "result")
    code_issues, code_verified = verify_category(
        tag.code_files, root, "code")
    env_ref = tag.environment.as_file_ref()
    env_issues, env_verified = verify_category(
        [env_ref], root, "environment")
    all_issues = list(result_issues) + list(env_issues) + list(code_issues)
    all_verified = list(result_verified) + list(env_verified) + list(code_verified)

    # (2) 工作树 clean/dirty：登记哈希 vs 当前读盘哈希
    expected_map = {r.normalized_path(): r.sha256.strip().lower()
                    for r in tag.all_refs()}
    actual_map: dict[str, str] = {}
    for key in expected_map:
        target = Path(root) / key
        if target.is_file():
            actual_map[key] = sha256_of_file(target)
    change = detect_changes(expected_map, actual_map)

    # (3) 标签唯一性
    unique, duplicates = check_tag_uniqueness(tag.tag_name, tag.previous_tags)

    # (4) 复现命令成文与产物引用一致性
    repro_ok, repro_issues = validate_repro_command(
        tag.repro, ARTIFACT_TXT, config)
    repro_cons_ok, repro_missing = check_repro_artifact_consistency(tag.repro)

    # (5) 三类清单守恒与去重
    cons_ok, cons_issues, cons_stats = check_manifest_conservation(
        tag.result_files, tag.environment, tag.code_files, config)

    # (6) 指纹可复核重算
    recomputed = recompute_fingerprint(tag)
    fingerprint_ok = (recomputed == tag.fingerprint
                      and is_sha256_hex(tag.fingerprint))

    # (7) 标签名版本核心与语义化版本一致
    try:
        core_from_name = version_from_tag_name(tag.tag_name).core()
        semver_ok = (core_from_name == tag.version.core())
    except SemVerError:
        semver_ok = False

    # (8) 拦截探针：逐条验证"应被拦截"的样本确实被程序化拒绝
    probe_results: list[dict[str, Any]] = []
    for probe in loaded.probes:
        ref = FileRef(path=probe["path"], sha256=probe["sha256"],
                      role=probe["role"], note=probe.get("note", ""))
        issue = verify_file_ref(ref, root, probe["role"])
        observed = issue.reason if issue is not None else "accepted"
        probe_results.append({
            "path": ref.normalized_path(),
            "expected_block_reason": probe["expected_block_reason"],
            "observed_reason": observed,
            "blocked": issue is not None,
            "reason_match": observed == probe["expected_block_reason"],
        })

    # (9) 程序化拦截门
    allowed, reasons = gate_tagging(
        tag,
        integrity_issues=all_issues,
        change_state=change["state"],
        unique=unique,
        repro_ok=repro_ok,
        repro_consistency_ok=repro_cons_ok,
        conservation_ok=cons_ok,
        fingerprint_ok=fingerprint_ok,
        semver_ok=semver_ok,
    )

    payload = {
        "allowed": allowed,
        "gate_reasons": list(reasons),
        "integrity_issues": [i.to_dict() for i in all_issues],
        "issue_reasons": sorted({i.reason for i in all_issues}),
        "verified": all_verified,
        "verified_count": len(all_verified),
        "expected_count": len(tag.all_refs()),
        "change": change,
        "unique": unique,
        "duplicate_tags": duplicates,
        "repro_ok": repro_ok,
        "repro_issues": list(repro_issues),
        "repro_consistency_ok": repro_cons_ok,
        "repro_missing_artifacts": list(repro_missing),
        "conservation_ok": cons_ok,
        "conservation_issues": list(cons_issues),
        "conservation_stats": cons_stats,
        "fingerprint": tag.fingerprint,
        "fingerprint_recomputed": recomputed,
        "fingerprint_ok": fingerprint_ok,
        "semver_ok": semver_ok,
        "probe_results": probe_results,
        "probes_all_blocked": bool(probe_results)
        and all(p["blocked"] and p["reason_match"] for p in probe_results),
    }
    return payload


# ---------------------------------------------------------------------------
# 9. 产物渲染（txt 主产物 + JSON/CSV/Markdown + 清单 JSONL + 记录）
# ---------------------------------------------------------------------------


def render_tag_txt(tag: TagRecord, evaluation: Mapping[str, Any],
                   origin: str) -> str:
    """渲染主产物 066_tag.txt：标签说明，重点写清复现命令。"""
    lines: list[str] = []
    bar = "=" * 72
    lines.append(bar)
    lines.append("RESULTS VERSION TAG / 结果版本标签说明")
    lines.append(bar)
    lines.append(f"tag_name         : {tag.tag_name}")
    lines.append(f"semantic_version : {format_semver(tag.version)}")
    lines.append(f"created_at       : {tag.created_at}")
    lines.append(f"content_sha256   : {tag.fingerprint}")
    lines.append(f"description      : {tag.description}")
    lines.append("")

    lines.append("[1] RESULT FILES / 结果文件清单")
    lines.append(f"    count = {len(tag.result_files)}")
    for ref in tag.result_files:
        match = next((v for v in evaluation.get("verified", [])
                      if v["path"] == ref.normalized_path()), None)
        status = "VERIFIED" if match else "NOT_VERIFIED"
        lines.append(f"    - path    : {ref.normalized_path()}")
        lines.append(f"      role    : {ref.role}")
        lines.append(f"      sha256  : {ref.sha256}")
        lines.append(f"      status  : {status}")
        if ref.note:
            lines.append(f"      note    : {ref.note}")
    lines.append("")

    env = tag.environment
    lines.append("[2] ENVIRONMENT SNAPSHOT / 环境快照引用")
    lines.append(f"    snapshot_ref : {env.as_file_ref().normalized_path()}")
    lines.append(f"    sha256       : {env.sha256}")
    lines.append(f"    captured_at  : {env.captured_at}")
    lines.append(f"    toolchain    : {canonical_json(env.toolchain)}")
    lines.append(f"    status       : "
                 f"{'VERIFIED' if not any(i['reason'] == 'missing_file' and 'environment' in i['category'] for i in evaluation.get('integrity_issues', [])) else 'NOT_VERIFIED'}")
    lines.append("")

    lines.append("[3] CODE FILES / 代码文件清单")
    lines.append(f"    count = {len(tag.code_files)}")
    for ref in tag.code_files:
        match = next((v for v in evaluation.get("verified", [])
                      if v["path"] == ref.normalized_path()), None)
        status = "VERIFIED" if match else "NOT_VERIFIED"
        lines.append(f"    - path    : {ref.normalized_path()}")
        lines.append(f"      role    : {ref.role}")
        lines.append(f"      sha256  : {ref.sha256}")
        lines.append(f"      status  : {status}")
    lines.append("")

    lines.append("[4] RESULT + ENVIRONMENT + CODE UNDER ONE TAG / 三类同标签校验")
    stats = evaluation.get("conservation_stats", {})
    lines.append(f"    result_count      : {stats.get('result_count', 0)}")
    lines.append(f"    environment_count : {stats.get('environment_count', 0)}")
    lines.append(f"    code_count        : {stats.get('code_count', 0)}")
    lines.append(f"    all_resolved      : "
                 f"{evaluation.get('verified_count', 0) == evaluation.get('expected_count', 0)}")
    lines.append(f"    integrity_issues  : {len(evaluation.get('integrity_issues', []))}")
    lines.append(f"    worktree_state    : {evaluation.get('change', {}).get('state', '')}")
    lines.append(f"    tag_unique        : {evaluation.get('unique', False)}")
    lines.append(f"    tagging_allowed   : {evaluation.get('allowed', False)}")
    lines.append("")

    repro = tag.repro
    lines.append("[5] REPRODUCTION COMMAND / 复现命令（标签说明核心）")
    lines.append(f"    command           : {repro.command}")
    lines.append(f"    working_dir       : {repro.working_dir}")
    lines.append(f"    expected_artifacts: {', '.join(repro.expected_artifacts)}")
    lines.append(f"    parameters        : {canonical_json(repro.parameters)}")
    lines.append(f"    entrypoint_present: "
                 f"{bool(ENTRYPOINT_RE.search(repro.command))}")
    lines.append(f"    artifact_ref      : "
                 f"{ARTIFACT_TXT in repro.command or ARTIFACT_TXT in repro.expected_artifacts}")
    if repro.note:
        lines.append(f"    note              : {repro.note}")
    lines.append("")

    lines.append("[6] PREVIOUS TAGS / 前序标签")
    for prev in tag.previous_tags:
        lines.append(f"    - {prev}")
    lines.append("")

    lines.append("[7] INTERCEPTION PROBES / 程序化拦截记录")
    for probe in evaluation.get("probe_results", []):
        lines.append(
            f"    - path={probe['path']} "
            f"expected={probe['expected_block_reason']} "
            f"observed={probe['observed_reason']} "
            f"blocked={probe['blocked']} match={probe['reason_match']}")
    lines.append("")

    lines.append(bar)
    lines.append(f"DATA ORIGIN : {origin}")
    lines.append(f"NOTICE      : {SELFTEST_NOTICE}")
    lines.append(bar)
    return "\n".join(lines) + "\n"


def render_tag_json_payload(tag: TagRecord,
                            evaluation: Mapping[str, Any],
                            origin: str) -> dict[str, Any]:
    """结构化 JSON：完整标签 + 评估摘要 + 血缘。"""
    payload = {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "data_origin": origin,
        "notice": SELFTEST_NOTICE,
        "tag": tag.to_dict(),
        "semantic_version_string": format_semver(tag.version),
        "categories": list(CATEGORIES),
        "evaluation": {
            "allowed": evaluation.get("allowed", False),
            "verified_count": evaluation.get("verified_count", 0),
            "expected_count": evaluation.get("expected_count", 0),
            "integrity_issue_count": len(evaluation.get("integrity_issues", [])),
            "worktree_state": evaluation.get("change", {}).get("state", ""),
            "tag_unique": evaluation.get("unique", False),
            "repro_ok": evaluation.get("repro_ok", False),
            "fingerprint_ok": evaluation.get("fingerprint_ok", False),
            "semver_ok": evaluation.get("semver_ok", False),
        },
    }
    return payload


def render_manifest_rows(tag: TagRecord,
                         evaluation: Mapping[str, Any]) -> list[dict[str, Any]]:
    """三类清单扁平化为 CSV 行；每行带登记哈希与真实读盘哈希。"""
    verified = {v["path"]: v for v in evaluation.get("verified", [])}
    rows: list[dict[str, Any]] = []
    for category, refs in (("result", tag.result_files),
                           ("environment", [tag.environment.as_file_ref()]),
                           ("code", tag.code_files)):
        for ref in refs:
            path = ref.normalized_path()
            hit = verified.get(path)
            rows.append({
                "category": category,
                "path": path,
                "role": ref.role,
                "sha256_registered": ref.sha256.strip().lower(),
                "sha256_actual": hit["sha256_actual"] if hit else "",
                "verified": bool(hit),
                "status": "clean" if hit else "dirty",
            })
    return rows


def render_manifest_jsonl_rows(tag: TagRecord,
                               evaluation: Mapping[str, Any]) -> list[dict[str, Any]]:
    """清单 JSONL：每文件一条，含完整核验状态，可被标准解析器逐行读回。"""
    rows = render_manifest_rows(tag, evaluation)
    issue_map = {i["path"]: i["reason"]
                 for i in evaluation.get("integrity_issues", [])}
    records: list[dict[str, Any]] = []
    for row in rows:
        record = dict(row)
        record["issue_reason"] = issue_map.get(row["path"], "")
        record["tag_name"] = tag.tag_name
        record["fingerprint"] = tag.fingerprint
        records.append(record)
    return records


def render_markdown(tag: TagRecord,
                    evaluation: Mapping[str, Any],
                    origin: str) -> str:
    """Markdown 渲染：标签要素表 + 三类清单表 + 复现命令表 + 拦截记录表。"""
    parts: list[str] = []
    parts.append("# 066 结果版本标签 · 结构化说明\n")
    parts.append(f"> 数据来源：{origin}；{SELFTEST_NOTICE}\n")
    parts.append("## 1. 标签要素\n")
    parts.append(io.markdown_table(
        ["字段", "值"],
        [["tag_name", tag.tag_name],
         ["semantic_version", format_semver(tag.version)],
         ["created_at", tag.created_at],
         ["content_sha256", tag.fingerprint],
         ["description", tag.description],
         ["tagging_allowed", str(evaluation.get("allowed", False))]]))
    parts.append("\n## 2. 结果 + 环境 + 代码 三类清单\n")
    rows = render_manifest_rows(tag, evaluation)
    parts.append(io.markdown_table(
        ["类别", "路径", "角色", "登记 SHA-256", "读盘 SHA-256", "已核验"],
        [[r["category"], r["path"], r["role"], r["sha256_registered"],
          r["sha256_actual"], r["verified"]] for r in rows]))
    parts.append("\n## 3. 复现命令（写清命令/工作目录/预期产物/参数）\n")
    repro = tag.repro
    parts.append(io.markdown_table(
        ["字段", "值"],
        [["command", repro.command],
         ["working_dir", repro.working_dir],
         ["expected_artifacts", ", ".join(repro.expected_artifacts)],
         ["parameters", canonical_json(repro.parameters)]]))
    parts.append("\n## 4. 程序化拦截记录\n")
    parts.append(io.markdown_table(
        ["路径", "期望拦截原因", "实测原因", "已拦截", "匹配"],
        [[p["path"], p["expected_block_reason"], p["observed_reason"],
          p["blocked"], p["reason_match"]]
         for p in evaluation.get("probe_results", [])]))
    return "".join(parts)


def render_verification_payload(tag: TagRecord,
                                evaluation: Mapping[str, Any]) -> dict[str, Any]:
    """核验记录：完整性问题、变更、唯一性、复现、守恒、指纹、拦截门。"""
    payload = {
        "tag_name": tag.tag_name,
        "allowed": evaluation.get("allowed", False),
        "gate_reasons": list(evaluation.get("gate_reasons", [])),
        "integrity_issues": list(evaluation.get("integrity_issues", [])),
        "issue_reasons": list(evaluation.get("issue_reasons", [])),
        "verified_count": evaluation.get("verified_count", 0),
        "expected_count": evaluation.get("expected_count", 0),
        "change": dict(evaluation.get("change", {})),
        "unique": evaluation.get("unique", False),
        "duplicate_tags": list(evaluation.get("duplicate_tags", [])),
        "repro_ok": evaluation.get("repro_ok", False),
        "repro_issues": list(evaluation.get("repro_issues", [])),
        "repro_consistency_ok": evaluation.get("repro_consistency_ok", False),
        "repro_missing_artifacts": list(evaluation.get("repro_missing_artifacts", [])),
        "conservation_ok": evaluation.get("conservation_ok", False),
        "conservation_issues": list(evaluation.get("conservation_issues", [])),
        "conservation_stats": dict(evaluation.get("conservation_stats", {})),
        "fingerprint": evaluation.get("fingerprint", ""),
        "fingerprint_recomputed": evaluation.get("fingerprint_recomputed", ""),
        "fingerprint_ok": evaluation.get("fingerprint_ok", False),
        "semver_ok": evaluation.get("semver_ok", False),
        "probe_results": list(evaluation.get("probe_results", [])),
        "probes_all_blocked": evaluation.get("probes_all_blocked", False),
    }
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """自测记录：总数、通过数、逐条用例。"""
    payload = {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }
    return payload


# ---------------------------------------------------------------------------
# 10. 内嵌确定性自测（≥40 用例；含已知参考值与 JSON 往返）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测用例；浮点可选容差比较。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部预置文件的确定性自测，覆盖本模块全部关键函数。

    需要真实读盘的用例使用 tempfile.TemporaryDirectory() 现场创建临时文件，
    自包含且确定；不读取项目里预置的材料，不访问网络。
    """
    cases: list[dict[str, Any]] = []

    def sample_tag() -> TagRecord:
        """内存构造一个用于渲染/指纹/往返自测的标签对象。"""
        return TagRecord(
            tag_name="v1.0-results",
            version=SemVer(1, 0, 0, "", ""),
            created_at="2026-11-15T00:00:00Z",
            result_files=[
                FileRef("results/metrics.txt", "a" * 64, "result", "r1"),
                FileRef("results/summary.txt", "b" * 64, "result", "r2"),
            ],
            environment=EnvironmentRef(
                "env/snapshot.txt", "c" * 64,
                {"python": "3.13.12", "os": "win32"},
                "2026-11-15T00:00:00Z", "env"),
            code_files=[
                FileRef("code/pipeline.py", "d" * 64, "code", "c1"),
                FileRef("code/config.py", "e" * 64, "code", "c2"),
            ],
            repro=ReproCommand(
                "python -m research_agent run 66 --selftest && cat 066_tag.txt",
                "/e/research_project",
                ["066_tag.txt", "066_tag.json"],
                {"mode": "selftest", "step": 66}, "repro note"),
            description="sample tag for deterministic self test",
            previous_tags=["v0.9-results", "v0.8-baseline"],
            fingerprint="f" * 64,
        )

    # --- A. 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_TXT))
    cases.append(_case("acceptance_mentions_repro",
                       "复现" in spec_of(STEP_NUM).acceptance, True))

    # --- B. 文本/路径规范化 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a \t  b\n c "), "a b c"))
    cases.append(_case("normalize_relpath_backslash",
                       normalize_relpath("dir\\sub\\f.txt"), "dir/sub/f.txt"))
    cases.append(_case("normalize_relpath_dot_prefix",
                       normalize_relpath("././dir/f.txt"), "dir/f.txt"))
    cases.append(_case("is_safe_relpath_good",
                       is_safe_relpath("selftest_inputs/x.txt"), True))
    cases.append(_case("is_safe_relpath_parent_reject",
                       is_safe_relpath("../outside.txt"), False))
    cases.append(_case("is_safe_relpath_absolute_reject",
                       is_safe_relpath("/etc/passwd"), False))
    cases.append(_case("is_safe_relpath_drive_reject",
                       is_safe_relpath("C:/temp/x.txt"), False))

    # --- C. SHA-256 内核（已知参考值） ---
    cases.append(_case("sha256_empty_known",
                       sha256_of_bytes(b""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("sha256_abc_known",
                       sha256_of_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_bytes_text_equal",
                       sha256_of_bytes("abc".encode("utf-8")),
                       sha256_of_text("abc")))
    cases.append(_case("is_sha256_hex_good", is_sha256_hex("A" * 64), True))
    cases.append(_case("is_sha256_hex_bad", is_sha256_hex("xyz"), False))
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        disk = tmp / "payload.bin"
        disk.write_bytes(b"abc")
        cases.append(_case("sha256_of_file_real_read",
                           sha256_of_file(disk), sha256_of_text("abc")))
        cases.append(_case("verify_file_ref_ok",
                           verify_file_ref(
                               FileRef("payload.bin", sha256_of_text("abc"),
                                       "result", ""), tmp) is None,
                           True))
        cases.append(_case("verify_file_ref_hash_mismatch",
                           (verify_file_ref(
                               FileRef("payload.bin", "0" * 64, "result", ""),
                               tmp) or IntegrityIssue("", "", "none")).reason,
                           "hash_mismatch"))
        cases.append(_case("verify_file_ref_missing",
                           (verify_file_ref(
                               FileRef("absent.bin", "a" * 64, "result", ""),
                               tmp) or IntegrityIssue("", "", "none")).reason,
                           "missing_file"))
        cases.append(_case("verify_file_ref_unsafe",
                           (verify_file_ref(
                               FileRef("../escape.bin", "a" * 64, "result", ""),
                               tmp) or IntegrityIssue("", "", "none")).reason,
                           "unsafe_path"))
        cat_issues, cat_verified = verify_category(
            [FileRef("payload.bin", sha256_of_text("abc"), "result", "")],
            tmp, "result")
        cases.append(_case("verify_category_counts",
                           (len(cat_issues), len(cat_verified)), (0, 1)))

    # --- D. 语义化版本（已知参考值） ---
    cases.append(_case("parse_semver_basic",
                       parse_semver("1.2.3").to_dict(),
                       SemVer(1, 2, 3, "", "").to_dict()))
    cases.append(_case("parse_semver_vprefix",
                       parse_semver("v2.0.0").core(), (2, 0, 0)))
    cases.append(_case("parse_semver_prerelease_build",
                       (parse_semver("2.0.0-rc.1+build.5").prerelease,
                        parse_semver("2.0.0-rc.1+build.5").build),
                       ("rc.1", "build.5")))
    cases.append(_case("format_semver_roundtrip",
                       format_semver(parse_semver("1.2.3-rc.1+meta")),
                       "1.2.3-rc.1+meta"))
    cases.append(_case("bump_patch_known",
                       bump_semver(parse_semver("1.2.3"), "patch"), "1.2.4"))
    cases.append(_case("bump_minor_known",
                       bump_semver(parse_semver("1.2.3"), "minor"), "1.3.0"))
    cases.append(_case("bump_major_known",
                       bump_semver(parse_semver("1.2.3"), "major"), "2.0.0"))
    cases.append(_case("bump_minor_resets_patch",
                       bump_semver(parse_semver("1.2.9"), "minor"), "1.3.0"))
    cases.append(_case("bump_major_resets_all",
                       bump_semver(parse_semver("2.9.9"), "major"), "3.0.0"))
    cases.append(_case("compare_semver_less",
                       compare_semver(parse_semver("1.2.3"),
                                      parse_semver("1.2.4")), -1))
    cases.append(_case("compare_semver_greater",
                       compare_semver(parse_semver("2.0.0"),
                                      parse_semver("1.9.9")), 1))
    cases.append(_case("compare_semver_equal",
                       compare_semver(parse_semver("1.0.0"),
                                      parse_semver("1.0.0")), 0))
    cases.append(_case("version_from_tag_name",
                       format_semver(version_from_tag_name("v1.0-results")),
                       "1.0.0-results"))
    bad_semver = False
    try:
        parse_semver("not.a.version")
    except SemVerError:
        bad_semver = True
    cases.append(_case("parse_semver_invalid_raises", bad_semver, True))
    bad_bump = False
    try:
        bump_semver(parse_semver("1.0.0"), "unknown")
    except SemVerError:
        bad_bump = True
    cases.append(_case("bump_invalid_level_raises", bad_bump, True))

    # --- E. 清单去重与守恒 ---
    clean_refs = [FileRef("a.txt", "a" * 64), FileRef("b.txt", "b" * 64)]
    kept, dups = dedupe_file_refs(clean_refs)
    cases.append(_case("dedupe_no_duplicates", (len(kept), len(dups)), (2, 0)))
    dup_refs = [FileRef("a.txt", "a" * 64), FileRef("./a.txt", "a" * 64)]
    kept2, dups2 = dedupe_file_refs(dup_refs)
    cases.append(_case("dedupe_with_duplicate", (len(kept2), len(dups2)), (1, 1)))
    cfg = {"min_result_files": 1, "min_code_files": 1,
           "require_entrypoint": True, "require_artifact_ref": True,
           "allow_prerelease": True}
    good_env = EnvironmentRef("env.txt", "c" * 64, {"python": "3"}, "", "")
    cons_ok, cons_issues, cons_stats = check_manifest_conservation(
        clean_refs, good_env, [FileRef("c.py", "d" * 64)], cfg)
    cases.append(_case("conservation_ok", cons_ok, True))
    cases.append(_case("conservation_total", cons_stats["total"], 4))
    empty_ok, empty_issues, _ = check_manifest_conservation(
        [], good_env, [], cfg)
    cases.append(_case("conservation_empty_category", empty_ok, False))
    dup_ok, dup_issues, _ = check_manifest_conservation(
        dup_refs, good_env, [FileRef("c.py", "d" * 64)], cfg)
    cases.append(_case("conservation_duplicate_path", dup_ok, False))
    cross_ok, cross_issues, _ = check_manifest_conservation(
        [FileRef("shared.txt", "a" * 64)], good_env,
        [FileRef("shared.txt", "a" * 64)], cfg)
    cases.append(_case("conservation_cross_category", cross_ok, False))

    # --- F. 规范化指纹 ---
    tag = sample_tag()
    fp = tag_fingerprint(tag)
    cases.append(_case("fingerprint_length_64", len(fp), 64))
    cases.append(_case("fingerprint_roundtrip_stable",
                       recompute_fingerprint(tag), fp))
    tampered = TagRecord.from_dict(tag.to_dict())
    tampered.description = "altered description"
    cases.append(_case("fingerprint_changes_on_tamper",
                       tag_fingerprint(tampered) == fp, False))
    cases.append(_case("canonical_json_key_order",
                       canonical_json({"b": 1, "a": 2}),
                       canonical_json({"a": 2, "b": 1})))

    # --- G. 标签唯一性 ---
    cases.append(_case("unique_true",
                       check_tag_uniqueness("v1.0-results",
                                            ["v0.9-results"])[0], True))
    cases.append(_case("unique_false_duplicate",
                       check_tag_uniqueness("v1.0-results",
                                            ["v1.0-results"])[0], False))
    cases.append(_case("unique_case_insensitive",
                       check_tag_uniqueness("V1.0-RESULTS",
                                            ["v1.0-results"])[1],
                       ["v1.0-results"]))

    # --- H. 工作树 clean/dirty 双分支 ---
    exp_map = {"a.txt": "a" * 64, "b.txt": "b" * 64}
    clean_change = detect_changes(exp_map, dict(exp_map))
    cases.append(_case("change_clean", clean_change["state"], "clean"))
    dirty_mod = dict(exp_map)
    dirty_mod["a.txt"] = "f" * 64
    dirty_change = detect_changes(exp_map, dirty_mod)
    cases.append(_case("change_dirty_modified", dirty_change["state"], "dirty"))
    cases.append(_case("change_dirty_modified_list",
                       dirty_change["modified"], ["a.txt"]))
    dirty_add = dict(exp_map)
    dirty_add["c.txt"] = "c" * 64
    cases.append(_case("change_dirty_added",
                       detect_changes(exp_map, dirty_add)["added"], ["c.txt"]))
    dirty_rm = {"a.txt": "a" * 64}
    cases.append(_case("change_dirty_removed",
                       detect_changes(exp_map, dirty_rm)["removed"], ["b.txt"]))

    # --- I. 复现命令校验与产物引用一致性 ---
    good_repro = ReproCommand(
        "python -m research_agent run 66 --selftest && cat 066_tag.txt",
        "/e/research_project", ["066_tag.txt", "066_tag.json"],
        {"mode": "selftest"}, "")
    cases.append(_case("repro_valid",
                       validate_repro_command(good_repro, ARTIFACT_TXT, cfg)[0],
                       True))
    empty_cmd = ReproCommand("", "/e/research_project",
                             ["066_tag.txt"], {"mode": "selftest"}, "")
    cases.append(_case("repro_empty_command",
                       "empty_command" in
                       validate_repro_command(empty_cmd, ARTIFACT_TXT, cfg)[1],
                       True))
    no_entry = ReproCommand("echo done", "/e/research_project",
                            ["066_tag.txt"], {"mode": "selftest"}, "")
    cases.append(_case("repro_no_entrypoint",
                       "no_executable_entrypoint" in
                       validate_repro_command(no_entry, ARTIFACT_TXT, cfg)[1],
                       True))
    no_ref = ReproCommand("python -m research_agent run 66",
                          "/e/research_project", ["other.txt"],
                          {"mode": "selftest"}, "")
    cases.append(_case("repro_no_artifact_ref",
                       "no_artifact_reference" in
                       validate_repro_command(no_ref, ARTIFACT_TXT, cfg)[1],
                       True))
    cases.append(_case("repro_consistency_ok",
                       check_repro_artifact_consistency(good_repro)[0], True))
    bad_cons = ReproCommand("python -m research_agent run 66",
                            "/e/research_project", ["ghost.txt"],
                            {"mode": "selftest"}, "")
    cases.append(_case("repro_consistency_bad",
                       check_repro_artifact_consistency(bad_cons)[1],
                       ["ghost.txt"]))

    # --- J. 程序化拦截门 ---
    good_gate = gate_tagging(
        tag, integrity_issues=[], change_state="clean", unique=True,
        repro_ok=True, repro_consistency_ok=True, conservation_ok=True,
        fingerprint_ok=True, semver_ok=True)
    cases.append(_case("gate_allows_clean", good_gate[0], True))
    bad_issue = IntegrityIssue("result", "a.txt", "hash_mismatch",
                               "a" * 64, "f" * 64, "mismatch")
    bad_gate = gate_tagging(
        tag, integrity_issues=[bad_issue], change_state="clean", unique=True,
        repro_ok=True, repro_consistency_ok=True, conservation_ok=True,
        fingerprint_ok=True, semver_ok=True)
    cases.append(_case("gate_blocks_integrity_issue", bad_gate[0], False))
    dirty_gate = gate_tagging(
        tag, integrity_issues=[], change_state="dirty", unique=True,
        repro_ok=True, repro_consistency_ok=True, conservation_ok=True,
        fingerprint_ok=True, semver_ok=True)
    cases.append(_case("gate_blocks_dirty", dirty_gate[0], False))

    # --- K. dataclass JSON 往返 ---
    cases.append(_case("roundtrip_fileref",
                       FileRef.from_dict(clean_refs[0].to_dict()).to_dict(),
                       clean_refs[0].to_dict()))
    cases.append(_case("roundtrip_semver",
                       SemVer.from_dict(parse_semver("1.2.3-rc.1+b").to_dict()).to_dict(),
                       parse_semver("1.2.3-rc.1+b").to_dict()))
    cases.append(_case("roundtrip_repro",
                       ReproCommand.from_dict(good_repro.to_dict()).to_dict(),
                       good_repro.to_dict()))
    cases.append(_case("roundtrip_environment",
                       EnvironmentRef.from_dict(good_env.to_dict()).to_dict(),
                       good_env.to_dict()))
    cases.append(_case("roundtrip_tagrecord",
                       TagRecord.from_dict(tag.to_dict()).to_dict(),
                       tag.to_dict()))
    issue = IntegrityIssue("code", "x.py", "missing_file", "", "", "gone")
    cases.append(_case("roundtrip_integrityissue",
                       IntegrityIssue.from_dict(issue.to_dict()).to_dict(),
                       issue.to_dict()))
    loaded = LoadedInput(tag, [{"path": "a", "expected_block_reason": "hash_mismatch"}],
                         dict(cfg))
    cases.append(_case("roundtrip_loadedinput",
                       LoadedInput.from_dict(loaded.to_dict()).to_dict(),
                       loaded.to_dict()))

    # --- L. 多格式渲染 ---
    eval_stub = {
        "verified": [{"path": r.normalized_path(),
                      "sha256_actual": r.sha256,
                      "category": c}
                     for c, group in (("result", tag.result_files),
                                      ("environment", [tag.environment.as_file_ref()]),
                                      ("code", tag.code_files))
                     for r in group],
        "integrity_issues": [],
        "conservation_stats": {"result_count": 2, "environment_count": 1,
                               "code_count": 2},
        "change": {"state": "clean"},
        "unique": True,
        "allowed": True,
        "probe_results": [
            {"path": "a.txt", "expected_block_reason": "hash_mismatch",
             "observed_reason": "hash_mismatch", "blocked": True,
             "reason_match": True}],
        "verified_count": 5,
        "expected_count": 5,
    }
    txt = render_tag_txt(tag, eval_stub, "SYNTHETIC_SELFTEST")
    cases.append(_case("render_txt_has_tag_and_repro",
                       ("v1.0-results" in txt
                        and "REPRODUCTION COMMAND" in txt
                        and good_repro.command in txt), True))
    cases.append(_case("render_txt_three_categories",
                       all(h in txt for h in ("RESULT FILES",
                                              "ENVIRONMENT SNAPSHOT",
                                              "CODE FILES")), True))
    json_payload = render_tag_json_payload(tag, eval_stub, "SYNTHETIC_SELFTEST")
    cases.append(_case("render_json_payload_parseable",
                       json.loads(canonical_json(json_payload))["step"], STEP_NUM))
    cases.append(_case("render_manifest_rows_count",
                       len(render_manifest_rows(tag, eval_stub)), 5))
    md = render_markdown(tag, eval_stub, "SYNTHETIC_SELFTEST")
    cases.append(_case("render_markdown_has_table", "|---" in md, True))
    cases.append(_case("render_markdown_has_header",
                       "# 066" in md and "| 类别 |" in md, True))
    jsonl_rows = render_manifest_jsonl_rows(tag, eval_stub)
    cases.append(_case("render_manifest_jsonl_rows",
                       len(jsonl_rows), 5))
    cases.append(_case("render_jsonl_rows_parseable",
                       all(isinstance(json.loads(canonical_json(r)), dict)
                           for r in jsonl_rows), True))

    # --- M. 拦截探针原因全集 ---
    cases.append(_case("probe_reason_hash_mismatch_supported",
                       "hash_mismatch" in ISSUE_REASONS, True))
    cases.append(_case("probe_reason_missing_supported",
                       "missing_file" in ISSUE_REASONS, True))
    cases.append(_case("probe_reason_unsafe_supported",
                       "unsafe_path" in ISSUE_REASONS, True))

    return cases


# ---------------------------------------------------------------------------
# 11. Step 实现
# ---------------------------------------------------------------------------


class Step066(Step):
    """066 results_version_tag：结果+环境+代码同标签，说明写清复现命令。"""

    SPEC_NUM = 66  # 与 steps_data.py 的 num=66 对应（审计按字面量校验）
    requires_human = False
    description = ("登记结果文件/环境快照/代码文件三类引用到同一标签，逐文件读盘 "
                   "校验 SHA-256 并程序化拦截不合格打标签，写清复现命令")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.loaded: LoadedInput | None = None
        self.evaluation: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"

    def _load(self) -> None:
        """装载输入材料；缺输入由框架抛 EvidenceError 阻塞。"""
        self.loaded = load_payload(self.ctx, self.config)

    def _evaluate(self) -> None:
        """执行全部真实计算；拦截门不合格则抛异常，不产出合格标签。"""
        assert self.loaded is not None
        self.evaluation = evaluate_tag(self.loaded, PROJECT_ROOT)
        if not self.evaluation["allowed"]:
            raise TagIntegrityError(
                "程序化拦截打标签："
                + "; ".join(self.evaluation["gate_reasons"]))
        if not self.evaluation["probes_all_blocked"]:
            raise TagIntegrityError(
                "拦截探针未被正确拒绝，拒绝打标签（拦截逻辑需复核）")

    def _write(self) -> list[Any]:
        """写主产物 + 结构化 JSON + CSV/JSONL + Markdown + 自测/核验记录。"""
        assert self.loaded is not None
        store = self.store
        tag = self.loaded.tag
        evaluation = self.evaluation
        self.selftest_results = self_test()
        written: list[Any] = []

        written.append(store.write_json(
            ARTIFACT_JSON,
            render_tag_json_payload(tag, evaluation, self.origin)))
        manifest_rows = render_manifest_rows(tag, evaluation)
        written.append(store.write_csv(
            ARTIFACT_CSV, manifest_rows,
            fieldnames=["category", "path", "role", "sha256_registered",
                        "sha256_actual", "verified", "status"]))
        written.append(store.write_jsonl(
            ARTIFACT_JSONL, render_manifest_jsonl_rows(tag, evaluation)))
        written.append(store.write_text(
            ARTIFACT_MD, render_markdown(tag, evaluation, self.origin)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION, render_verification_payload(tag, evaluation)))
        written.append(store.write_text(
            ARTIFACT_TXT, render_tag_txt(tag, evaluation, self.origin)))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._evaluate()
        written = self._write()
        assert self.loaded is not None
        tag = self.loaded.tag
        evaluation = self.evaluation
        return self.ctx.result(
            artifacts=written,
            metrics={
                "tag_name": tag.tag_name,
                "semantic_version": format_semver(tag.version),
                "result_file_count": len(tag.result_files),
                "code_file_count": len(tag.code_files),
                "environment_snapshot": tag.environment.snapshot_ref,
                "verified_file_count": evaluation["verified_count"],
                "integrity_issue_count": len(evaluation["integrity_issues"]),
                "worktree_state": evaluation["change"]["state"],
                "tag_unique": evaluation["unique"],
                "repro_command_ok": evaluation["repro_ok"],
                "repro_artifact_consistency": evaluation["repro_consistency_ok"],
                "fingerprint_ok": evaluation["fingerprint_ok"],
                "content_fingerprint": tag.fingerprint,
                "probes_all_blocked": evaluation["probes_all_blocked"],
                "tagging_allowed": evaluation["allowed"],
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.origin,
            },
            note="标签三类引用、版本与复现命令均来自输入材料；程序做真实读盘 "
                 "SHA-256 核验、程序化拦截与多格式登记，不执行 git 打标签",
        )

    def _checks(self) -> list[Check]:
        """把 066 验收标准逐条转成基于产物内容 / 真实复算的断言。"""
        assert self.loaded is not None
        tag = self.loaded.tag
        evaluation = self.evaluation
        checks: list[Check] = []

        # 1. 主产物存在且含标签名
        try:
            txt = self.store.read_text(ARTIFACT_TXT)
        except (FileNotFoundError, OSError):
            txt = ""
        main_nonempty = bool(txt) and tag.tag_name in txt
        checks.append(Check(
            "main_tag_txt_contains_tag_name", main_nonempty,
            f"主产物 {ARTIFACT_TXT} 长度 {len(txt)}，含标签名 {tag.tag_name}",
            ARTIFACT_TXT))

        # 2. 主产物含完整 schema 字段
        required_markers = ("tag_name", "semantic_version", "created_at",
                            "content_sha256", "description",
                            "REPRODUCTION COMMAND", "RESULT FILES",
                            "ENVIRONMENT SNAPSHOT", "CODE FILES")
        schema_ok = bool(txt) and all(m in txt for m in required_markers)
        checks.append(Check(
            "tag_txt_has_full_schema", schema_ok,
            "主产物含标签名/版本/创建时间/指纹/说明/三类清单/复现命令",
            ARTIFACT_TXT))

        # 3. 结构化 JSON 里三类引用齐全（结果+环境+代码同标签）
        try:
            payload = self.store.read_json(ARTIFACT_JSON)
        except (FileNotFoundError, OSError, ValueError):
            payload = {}
        result_n = len(payload.get("tag", {}).get("result_files", []))
        code_n = len(payload.get("tag", {}).get("code_files", []))
        env_ref = payload.get("tag", {}).get("environment", {}).get(
            "snapshot_ref", "")
        three_ok = result_n > 0 and code_n > 0 and bool(env_ref)
        checks.append(Check(
            "three_categories_present_in_one_tag", three_ok,
            f"结果 {result_n} / 代码 {code_n} / 环境快照 {env_ref!r} 同标签",
            ARTIFACT_JSON))

        # 4. 结果清单逐文件真实读盘核验全通过
        result_issues = [i for i in evaluation["integrity_issues"]
                         if i["category"] == "result"]
        result_verified = sum(1 for v in evaluation["verified"]
                              if v["category"] == "result")
        result_ok = (not result_issues
                     and result_verified == len(tag.result_files)
                     and all(r.sha256.strip().lower()
                             == io.sha256_file(PROJECT_ROOT / r.normalized_path())
                             for r in tag.result_files))
        checks.append(Check(
            "every_result_file_hash_verified", result_ok,
            f"结果清单 {result_verified}/{len(tag.result_files)} 读盘核验一致，"
            f"问题 {len(result_issues)} 条",
            ARTIFACT_VERIFICATION))

        # 5. 代码清单逐文件真实读盘核验全通过
        code_issues = [i for i in evaluation["integrity_issues"]
                       if i["category"] == "code"]
        code_verified = sum(1 for v in evaluation["verified"]
                            if v["category"] == "code")
        code_ok = (not code_issues
                   and code_verified == len(tag.code_files)
                   and all(r.sha256.strip().lower()
                           == io.sha256_file(PROJECT_ROOT / r.normalized_path())
                           for r in tag.code_files))
        checks.append(Check(
            "every_code_file_hash_verified", code_ok,
            f"代码清单 {code_verified}/{len(tag.code_files)} 读盘核验一致",
            ARTIFACT_VERIFICATION))

        # 6. 环境快照引用解析到输入登记且哈希一致
        env_path = tag.environment.as_file_ref().normalized_path()
        env_issue = [i for i in evaluation["integrity_issues"]
                     if i["category"] == "environment"]
        env_file = PROJECT_ROOT / env_path
        env_ok = (not env_issue and env_file.is_file()
                  and tag.environment.sha256.strip().lower()
                  == io.sha256_file(env_file))
        checks.append(Check(
            "environment_snapshot_resolved_and_verified", env_ok,
            f"环境快照 {env_path} 读盘哈希与登记一致",
            ARTIFACT_VERIFICATION))

        # 7. 无缺失/悬空引用
        dangling = [i for i in evaluation["integrity_issues"]
                    if i["reason"] in ("missing_file", "unsafe_path")]
        checks.append(Check(
            "no_missing_or_dangling_refs", not dangling,
            f"缺失/悬空/越界引用 {len(dangling)} 条", ARTIFACT_VERIFICATION))

        # 8. 正式清单无哈希不符
        mismatch = [i for i in evaluation["integrity_issues"]
                    if i["reason"] == "hash_mismatch"]
        checks.append(Check(
            "no_hash_mismatch_in_formal_manifest", not mismatch,
            f"正式清单哈希不符 {len(mismatch)} 条", ARTIFACT_VERIFICATION))

        # 9. 工作树 clean
        change_state = evaluation["change"]["state"]
        checks.append(Check(
            "worktree_clean", change_state == "clean",
            f"工作树状态 {change_state}（登记哈希 vs 读盘哈希）",
            ARTIFACT_VERIFICATION))

        # 10. 复现命令成文（非空/入口/产物引用/工作目录/参数）
        repro = tag.repro
        repro_ok, repro_issues = validate_repro_command(
            repro, ARTIFACT_TXT, self.config)
        checks.append(Check(
            "repro_command_complete", repro_ok,
            f"复现命令问题 {repro_issues}；命令={repro.command!r}",
            ARTIFACT_TXT))

        # 11. 命令字符串含可执行入口与产物引用
        entry_ok = bool(ENTRYPOINT_RE.search(repro.command))
        ref_ok = (ARTIFACT_TXT in repro.command
                  or ARTIFACT_TXT in repro.expected_artifacts)
        checks.append(Check(
            "repro_has_entrypoint_and_artifact_ref", entry_ok and ref_ok,
            f"可执行入口 {entry_ok}；主产物引用 {ref_ok}", ARTIFACT_TXT))

        # 12. 复现命令全文写入标签说明
        repro_in_txt = bool(txt) and repro.command in txt
        checks.append(Check(
            "tag_txt_writes_full_repro_command", repro_in_txt,
            "主产物 [5] 节含完整复现命令字符串/工作目录/预期产物/参数",
            ARTIFACT_TXT))

        # 13. 预期产物与本步真实产物一致
        repro_cons_ok, repro_missing = check_repro_artifact_consistency(repro)
        checks.append(Check(
            "repro_artifact_reference_consistency", repro_cons_ok,
            f"悬空产物引用 {repro_missing}", ARTIFACT_JSON))

        # 14. 规范化内容指纹可复核重算
        recomputed = tag_fingerprint(TagRecord.from_dict(tag.to_dict()))
        fp_ok = (recomputed == tag.fingerprint
                 and is_sha256_hex(tag.fingerprint)
                 and evaluation["fingerprint_ok"])
        checks.append(Check(
            "content_fingerprint_recompute_matches", fp_ok,
            f"指纹 {tag.fingerprint[:12]}… 重算一致", ARTIFACT_JSON))

        # 15. 标签唯一性
        unique, duplicates = check_tag_uniqueness(
            tag.tag_name, tag.previous_tags)
        checks.append(Check(
            "tag_name_unique", unique and evaluation["unique"],
            f"与 {len(tag.previous_tags)} 个前序标签比较，冲突 {duplicates}",
            ARTIFACT_JSON))

        # 16. 语义化版本可解析且标签名核心一致
        semver_ok = (parse_semver(format_semver(tag.version)).core()
                     == tag.version.core()
                     and evaluation["semver_ok"])
        checks.append(Check(
            "semantic_version_consistent_with_tag_name", semver_ok,
            f"版本 {format_semver(tag.version)} 与标签名 {tag.tag_name} 核心一致",
            ARTIFACT_JSON))

        # 17. 三类清单守恒（无重复路径）
        cons_ok, cons_issues, cons_stats = check_manifest_conservation(
            tag.result_files, tag.environment, tag.code_files, self.config)
        cons_clean = (cons_ok and cons_stats["total"] == cons_stats["distinct"])
        checks.append(Check(
            "three_manifests_conserved_and_deduped", cons_clean,
            f"守恒问题 {cons_issues}；总数 {cons_stats['total']} "
            f"去重后 {cons_stats['distinct']}", ARTIFACT_CSV))

        # 18. 拦截探针全部被正确拒绝（含故意哈希不符样本）
        probes = evaluation["probe_results"]
        probes_ok = bool(probes) and all(
            p["blocked"] and p["reason_match"] for p in probes)
        checks.append(Check(
            "interception_probes_all_blocked", probes_ok,
            f"{sum(1 for p in probes if p['reason_match'])}/{len(probes)} "
            f"探针按预期理由被拦截", ARTIFACT_VERIFICATION))

        # 19. 拦截探针覆盖故意哈希不符样本
        hash_probe = [p for p in probes
                      if p["expected_block_reason"] == "hash_mismatch"
                      and p["observed_reason"] == "hash_mismatch"]
        checks.append(Check(
            "hash_mismatch_sample_intercepted", bool(hash_probe),
            "故意哈希不符样本被 hash_mismatch 理由拦截", ARTIFACT_VERIFICATION))

        # 20. 内嵌自测全通过
        st_ok = bool(self.selftest_results) and all(
            c["passed"] for c in self.selftest_results)
        checks.append(Check(
            "module_self_test_all_passed", st_ok,
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))

        # 21. 标签 schema JSON 往返一致
        rt_ok = (TagRecord.from_dict(tag.to_dict()).to_dict() == tag.to_dict())
        checks.append(Check(
            "tag_schema_json_roundtrip", rt_ok,
            "TagRecord.to_dict/from_dict 往返一致", ARTIFACT_JSON))

        # 22. 清单 JSONL 可被解析且行数 = 三类文件总数
        try:
            jsonl_path = self.store.resolve(ARTIFACT_JSONL)
            jsonl_rows = io.read_jsonl(jsonl_path)
        except (FileNotFoundError, OSError, ValueError):
            jsonl_rows = []
        expected_rows = len(tag.all_refs())
        jsonl_ok = (len(jsonl_rows) == expected_rows
                    and all(is_sha256_hex(str(r.get("sha256_registered", "")))
                            for r in jsonl_rows))
        checks.append(Check(
            "manifest_jsonl_parseable_and_complete", jsonl_ok,
            f"JSONL {len(jsonl_rows)} 行 / 期望 {expected_rows} 行，哈希列合法",
            ARTIFACT_JSONL))

        # 23. 明细 CSV 行数与三类文件总数一致
        try:
            csv_path = self.store.resolve(ARTIFACT_CSV)
            csv_rows = io.read_csv(csv_path)
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        csv_ok = len(csv_rows) == expected_rows
        checks.append(Check(
            "manifest_csv_row_count_matches", csv_ok,
            f"CSV {len(csv_rows)} 行 / 期望 {expected_rows} 行", ARTIFACT_CSV))

        # 24. Markdown 含三类清单表与复现命令表
        try:
            md = self.store.read_text(ARTIFACT_MD)
        except (FileNotFoundError, OSError):
            md = ""
        md_ok = ("| 类别 |" in md and "复现命令" in md
                 and tag.tag_name in md)
        checks.append(Check(
            "markdown_renders_tables_and_repro", md_ok,
            "Markdown 含三类清单表头与复现命令小节", ARTIFACT_MD))

        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step066


# ---------------------------------------------------------------------------
# 12. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 066 results_version_tag：结果+环境+代码同标签，"
                    "逐文件 SHA-256 核验、程序化拦截与复现命令登记")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不依赖外部预置文件）")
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
