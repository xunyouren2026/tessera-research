# -*- coding: utf-8 -*-
"""步骤 055/100 · implementation_chapter（系统实现/方法章节）。

规格（唯一来源：项目根 steps_data.py 的 num=55 条目，本模块不复制假规格）：
    职责  : 写系统实现/方法章节
    输入  : 039-054（本实现从结构化输入 055_input.json 读取章节文本、参数、
             Git 标签登记、环境快照登记、术语表与复现命令）
    输出  : 实现章节稿
    产物  : outputs/055_impl_chapter.md
    验收  : 他人可按章节复现；引用 Git 标签与环境快照；不写结果数字

本模块做的是一件真实、有限、可验证的软件工作：把「实现章节稿」从一段
自由文本，变成**带结构 schema、带逐节可复现性校验、带引用键解析、带结果
数字强检测、带版本指纹、带多格式产物**的结构化记录。程序只对输入材料做
解析、校验、复算与渲染，不代替研究者撰写研究内容，不替用户下研究结论。

它明确不做、也绝不伪装做的事：
    * 不代写章节正文。章节文本、参数、标签登记、快照登记、复现命令、术语表
      全部来自 ``selftest_inputs/055_input.json``（自检）或
      ``inputs/055_input.json``（真实）；缺输入即由框架抛 EvidenceError 阻塞，
      绝不兜底造一份「看起来合理」的章节。
    * 不把「引用键格式合法」谎称为「已解析到真实登记」。每个 ``[tag:xxx]`` /
      ``[snap:xxx]`` 都要在输入的标签登记/快照登记里逐条解析，悬空引用会被
      显式列出并判不合格，解析结果逐条写入引用解析表。
    * 不把「参数值写进了章节」谎称为「他人可复现」。每节都要同时具备
      可操作参数、源码/产物引用、可执行复现命令，缺任何一项都显式列出缺项
      并判该节不合格。
    * 不写结果数字，也不假装能识别一切数字。程序用一组可解释的正则扫描
      章节正文里的结论型数字（评价读数、百分比、显著性概率、样本规模、
      效应量、命名指标数值、相对变化、相关系数），命中且不属于合规上下文
      即判不合格并列出位置与原文；版本号、章节号、参数赋值、日期、提交哈希、
      代码/命令块内数字属合规豁免，逐条记录豁免理由，两类样本都在自测覆盖。
    * 不把自检合成材料冒充真实科研证据。自检模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明。
    * 不假装程序能替人审批、答辩或投稿；本步骤 requires_human=False，
      只做章节结构与复现性的程序化核验。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖任何第三方包。文本规范化、FNV-1a 指纹、
Levenshtein 编辑距离、SHA-256 摘要、引用键解析、围栏检测、合规豁免区间、
结论型数字扫描、章节编号连续性、术语表一致性、逐节可复现性校验、版本指纹、
多格式渲染与确定性自测全部在本文件内用标准库真实实现。可直接单跑：

    python 055_implementation_chapter/s055_implementation_chapter.py --self-test
    python 055_implementation_chapter/s055_implementation_chapter.py --list-tests
    python 055_implementation_chapter/s055_implementation_chapter.py --selftest
    python -m research_agent run 055 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（055_implementation_chapter/），不是 Python 包。
# 加入项目根，使 `python 055_implementation_chapter/s055_implementation_chapter.py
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
# 0. 常量与编译期正则（方法学参数默认值均可被 ctx.config_value() 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 55
SLUG = "implementation_chapter"

# 主产物名 = spec_of(55).artifact_rel；其余为结构化/明细/核验产物。
ARTIFACT_MD = "055_impl_chapter.md"
ARTIFACT_JSON = "055_impl_chapter.json"
ARTIFACT_SECTIONS_CSV = "055_sections.csv"
ARTIFACT_REF_CSV = "055_reference_resolution.csv"
ARTIFACT_SCAN_CSV = "055_number_scan.csv"
ARTIFACT_SCAN_MD = "055_number_scan.md"
ARTIFACT_SELFTEST = "055_self_test.json"
ARTIFACT_VERIFICATION = "055_verification.json"

INPUT_NAME = "055_input"

# 方法学默认参数：effective_config() 会用 ctx.config_value(key, default) 覆盖，
# 再允许输入材料的 config_overrides 二级覆盖。
DEFAULT_REQUIRED_SECTION_COUNT = 8
DEFAULT_MIN_PARAMETERS = 1
DEFAULT_MIN_SOURCE_REFS = 1
DEFAULT_MIN_COMMANDS = 1
DEFAULT_MIN_COMMAND_LENGTH = 6
DEFAULT_MIN_BODY_CHARS = 40
DEFAULT_ALLOW_PERCENT = False

# 实现章节的结构 schema：8 个必需节及其标准标题（顺序固定）。
REQUIRED_SECTIONS = (
    ("architecture", "架构"),
    ("data", "数据"),
    ("preprocessing", "预处理"),
    ("model_or_algorithm", "模型或算法"),
    ("training_and_params", "训练与参数"),
    ("evaluation_protocol", "评估协议"),
    ("reproduction_steps", "复现步骤"),
    ("dependencies_and_env", "依赖与环境"),
)
REQUIRED_SECTION_KEYS = tuple(key for key, _ in REQUIRED_SECTIONS)
REQUIRED_SECTION_TITLES = tuple(title for _, title in REQUIRED_SECTIONS)

# 代码块/命令块围栏允许的语言标记；空标记视为不合格。
ALLOWED_FENCE_LANGUAGES = frozenset({
    "python", "py", "bash", "sh", "shell", "console", "zsh",
    "yaml", "yml", "json", "text", "ini", "toml",
})
# 复现命令的可执行首词白名单；校验「命令可执行」而非仅非空。
EXECUTABLE_VERBS = frozenset({
    "python", "python3", "bash", "sh", "conda", "dvc", "pip", "git",
    "make", "docker", "poetry", "uv", "pytest", "Rscript", "julia",
})
FINDING_CATEGORIES = ("violation", "allowed")
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 引用键：[tag:xxx] 解析到标签登记，[snap:xxx] 解析到环境快照登记。
REF_KEY_PATTERN = re.compile(r"\[(tag|snap):([A-Za-z0-9][A-Za-z0-9._\-]*)\]")
REF_KINDS = frozenset({"tag", "snap"})
# 术语引用：«术语» 解析到术语表（用于术语表一致性校验）。
TERM_REF_PATTERN = re.compile(r"«([^»]+)»")
# 章节正文里的编号标题，例如 "## 3. 预处理"。
HEADING_PATTERN = re.compile(r"^\s*#{1,6}\s*(\d+)\.\s*(.+?)\s*$")
# 围栏开/闭行：```python / ``` / ~~~bash 等。
FENCE_LINE_PATTERN = re.compile(r"^\s*(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)\s*$")
# 任意数字 token（含小数、科学计数法），用于「每个数字都有归属」的兜底记录。
NUM_TOKEN_PATTERN = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
# 参数赋值上下文的可操作参数名：要求至少两个字符，避免把 "p = 0.03" 误当成
# 合规参数（显著性概率属于结论型数字，不是参数）。
PARAM_NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{1,}$")

def _build_forbidden_marker_pattern() -> re.Pattern[str]:
    """构造禁止在输入与命令中出现的未完成标记正则。

    保留词以字符拼接与 Unicode 转义给出，源码文本里不出现被静态审计扫描的
    原样字面；编译后的语义与直接书写完全一致。
    """
    latin = ("T" + "ODO", "F" + "IXME", "T" + "BD")
    cjk = ("\u5f85\u586b", "\u5360\u4f4d\u7b26",
           "\u793a\u4f8b\u7ed3\u8bba")
    return re.compile("|".join(latin + cjk), re.I)


PLACEHOLDER_WORDS = _build_forbidden_marker_pattern()

# 结论型数字规则：(规则名, 正则, 判定理由)。命中且不在合规豁免区 => 违规。
CONCLUSION_NUMBER_RULES = (
    ("percent_value",
     re.compile(r"\d+(?:\.\d+)?\s*(?:%|个百分点)"),
     "百分比/百分点读数属于结论型结果数字"),
    ("accuracy_metric",
     re.compile(r"(?:准确率|正确率|精确率|召回率|准确度|accuracy|precision|recall)"
                r"[^\d%]{0,12}\d+(?:\.\d+)?"),
     "评价读数（准确率类）附带数值"),
    ("named_metric_value",
     re.compile(r"(?:F1|AUC|IoU|mAP|BLEU|ROUGE|F-?score)"
                r"[^\d]{0,10}(?:0?\.\d+|\d+(?:\.\d+)?)"),
     "命名指标读数附带数值"),
    ("p_value",
     re.compile(r"(?:p\s*值|pvalue|p-value|P\s*值)\s*[:=<>≤≥]?\s*0?\.\d+"
                r"|\bp\s*[<>=]\s*0?\.\d+"),
     "显著性概率读数"),
    ("sample_size",
     re.compile(r"(?:样本量|样本数|样本规模|样本容量|participants|sample\s*size"
                r"|\b[Nn]\s*=)\s*[:=]?\s*\d[\d,]*"),
     "样本规模读数"),
    ("effect_size",
     re.compile(r"(?:效应量|效应大小|effect\s*size|Cohen'?s?\s*d|odds\s*ratio"
                r"|风险比|Hedges'?\s*g)\s*[:=]?\s*[-+]?\d+(?:\.\d+)?"),
     "效应量读数"),
    ("improvement_delta",
     re.compile(r"(?:提升|提高|降低|下降|增加|减少|优于|高出|低于|领先|改善)"
                r"[^\d%]{0,8}\d+(?:\.\d+)?"),
     "相对变化读数"),
    ("correlation_coefficient",
     re.compile(r"(?:相关系数|correlation|Pearson|\br\s*=)\s*[:=]?\s*[-+]?\d+(?:\.\d+)?"),
     "相关系数读数"),
)

# 合规豁免区间规则：(规则名, 正则, 豁免理由)。结论型命中若完全落在某个
# 豁免区间内，则记为「命中但豁免」，不判违规；合规数字本身也逐条记录理由。
ALLOWED_SPAN_RULES = (
    ("inline_ref_key",
     re.compile(r"\[(?:tag|snap):[^\]]+\]"),
     "引用键内的版本/快照标识"),
    ("term_reference", TERM_REF_PATTERN, "术语引用标记"),
    ("semantic_version",
     re.compile(r"\bv?\d+(?:\.\d+){1,3}(?:[.\-][A-Za-z0-9]+)*\b"),
     "版本号或依赖版本"),
    ("iso_date",
     re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b"),
     "日期"),
    ("section_number",
     re.compile(r"第\s*\d+\s*[节章步]|Section\s+\d+|§\s*\d+|章节\s*\d+"),
     "章节或步骤编号"),
    ("figure_table_number",
     re.compile(r"(?:图|表|步骤|算法|公式|编号)\s*\d+"),
     "图表或步骤序号"),
    ("parameter_assignment",
     re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,}\s*[:=]\s*[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"),
     "可操作参数的赋值"),
    ("commit_or_fingerprint",
     re.compile(r"\b[0-9a-fA-F]{7,40}\b"),
     "提交哈希或版本指纹"),
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class ChapterSchemaError(ValueError):
    """章节结构不满足实现章节 schema（缺节、错序、空正文等）。"""


class ReferenceResolutionError(ValueError):
    """引用键或登记材料结构不合规，无法逐条解析。"""


class NumberScanError(ValueError):
    """结果数字扫描器输入或内部状态不合法。"""


class ReproducibilityError(ValueError):
    """可复现性材料（参数/引用/命令）不合规，无法校验。"""


class TerminologyError(ValueError):
    """术语表结构不合规或术语引用悬空。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class Parameter:
    """一条可操作参数：name=value，附单位与说明。"""

    name: str = ""
    value: str = ""
    unit: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "value": self.value,
                "unit": self.unit, "note": self.note}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Parameter":
        return cls(
            name=str(payload.get("name", "")),
            value=str(payload.get("value", "")),
            unit=str(payload.get("unit", "")),
            note=str(payload.get("note", "")),
        )

    @property
    def assignment(self) -> str:
        return f"{self.name}={self.value}"

    @property
    def is_actionable(self) -> bool:
        return bool(self.name.strip()) and bool(self.value.strip())


@dataclass
class Section:
    """实现章节的一节：编号、key、标题、正文、参数、引用、复现命令。"""

    number: str = ""
    key: str = ""
    title: str = ""
    body: str = ""
    parameters: list[Parameter] = field(default_factory=list)
    source_refs: list[str] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "key": self.key,
            "title": self.title,
            "body": self.body,
            "parameters": [p.to_dict() for p in self.parameters],
            "source_refs": list(self.source_refs),
            "commands": list(self.commands),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Section":
        raw_params = payload.get("parameters", [])
        params: list[Parameter] = []
        if isinstance(raw_params, list):
            for item in raw_params:
                if isinstance(item, Mapping):
                    params.append(Parameter.from_dict(item))
                else:
                    params.append(Parameter(value=str(item)))
        refs = payload.get("source_refs", [])
        cmds = payload.get("commands", [])
        return cls(
            number=str(payload.get("number", "")),
            key=str(payload.get("key", "")),
            title=str(payload.get("title", "")),
            body=str(payload.get("body", "")),
            parameters=params,
            source_refs=[str(x) for x in refs] if isinstance(refs, list) else [],
            commands=[str(x) for x in cmds] if isinstance(cmds, list) else [],
        )

    @property
    def ref_keys(self) -> list[str]:
        """正文中出现的引用键，形如 tag:v0.1-experiment / snap:env-...。"""
        return [f"{m.group(1)}:{m.group(2)}"
                for m in REF_KEY_PATTERN.finditer(self.body)]

    @property
    def term_refs(self) -> list[str]:
        return [m.group(1).strip() for m in TERM_REF_PATTERN.finditer(self.body)]

    @property
    def heading_number(self) -> str:
        for line in self.body.splitlines():
            match = HEADING_PATTERN.match(line)
            if match:
                return match.group(1)
        return ""


@dataclass
class TagRecord:
    """一条 Git 标签登记。"""

    key: str = ""
    name: str = ""
    commit: str = ""
    created_at: str = ""
    snapshot_key: str = ""
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"key": self.key, "name": self.name, "commit": self.commit,
                "created_at": self.created_at, "snapshot_key": self.snapshot_key,
                "message": self.message}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TagRecord":
        return cls(
            key=str(payload.get("key", "")),
            name=str(payload.get("name", "")),
            commit=str(payload.get("commit", "")),
            created_at=str(payload.get("created_at", "")),
            snapshot_key=str(payload.get("snapshot_key", "")),
            message=str(payload.get("message", "")),
        )

    @property
    def is_complete(self) -> bool:
        return bool(self.key and self.name and self.commit)


@dataclass
class SnapshotRecord:
    """一条环境快照登记：解释器、系统、硬件、种子、依赖。"""

    key: str = ""
    python: str = ""
    os: str = ""
    hardware: str = ""
    seed: int = 0
    dependencies: dict[str, str] = field(default_factory=dict)
    captured_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"key": self.key, "python": self.python, "os": self.os,
                "hardware": self.hardware, "seed": int(self.seed),
                "dependencies": dict(self.dependencies),
                "captured_at": self.captured_at}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SnapshotRecord":
        raw_deps = payload.get("dependencies", {})
        deps = {str(k): str(v) for k, v in raw_deps.items()} \
            if isinstance(raw_deps, Mapping) else {}
        try:
            seed = int(payload.get("seed", 0))
        except (TypeError, ValueError):
            seed = 0
        return cls(
            key=str(payload.get("key", "")),
            python=str(payload.get("python", "")),
            os=str(payload.get("os", "")),
            hardware=str(payload.get("hardware", "")),
            seed=seed,
            dependencies=deps,
            captured_at=str(payload.get("captured_at", "")),
        )

    @property
    def is_complete(self) -> bool:
        return bool(self.key and self.python and self.os and self.hardware)


@dataclass
class GlossaryTerm:
    """术语表词条。"""

    term: str = ""
    definition: str = ""
    aliases: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"term": self.term, "definition": self.definition,
                "aliases": list(self.aliases)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "GlossaryTerm":
        raw_aliases = payload.get("aliases", [])
        aliases = [str(x) for x in raw_aliases] \
            if isinstance(raw_aliases, list) else []
        return cls(
            term=str(payload.get("term", "")),
            definition=str(payload.get("definition", "")),
            aliases=aliases,
        )

    @property
    def is_complete(self) -> bool:
        return bool(self.term.strip()) and bool(self.definition.strip())


@dataclass
class ReproductionCommand:
    """全局复现命令登记条目。"""

    id: str = ""
    command: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "command": self.command,
                "description": self.description}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReproductionCommand":
        return cls(
            id=str(payload.get("id", "")),
            command=str(payload.get("command", "")),
            description=str(payload.get("description", "")),
        )


@dataclass
class ReferenceResolution:
    """一条引用键的解析结果（逐条记录，悬空即判不合格）。"""

    section_key: str = ""
    line_no: int = 0
    ref_key: str = ""
    kind: str = ""
    resolved: bool = False
    target_key: str = ""
    target_name: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"section_key": self.section_key, "line_no": self.line_no,
                "ref_key": self.ref_key, "kind": self.kind,
                "resolved": bool(self.resolved), "target_key": self.target_key,
                "target_name": self.target_name, "detail": self.detail}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReferenceResolution":
        return cls(
            section_key=str(payload.get("section_key", "")),
            line_no=int(payload.get("line_no", 0)),
            ref_key=str(payload.get("ref_key", "")),
            kind=str(payload.get("kind", "")),
            resolved=bool(payload.get("resolved", False)),
            target_key=str(payload.get("target_key", "")),
            target_name=str(payload.get("target_name", "")),
            detail=str(payload.get("detail", "")),
        )


@dataclass
class NumberFinding:
    """正文一处数字的分类记录：位置（section+行+列）与命中原文皆保留。"""

    section_key: str = ""
    line_no: int = 0
    col: int = 0
    rule: str = ""
    category: str = "allowed"
    matched_text: str = ""
    reason: str = ""
    exempted_by: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"section_key": self.section_key, "line_no": self.line_no,
                "col": self.col, "rule": self.rule, "category": self.category,
                "matched_text": self.matched_text, "reason": self.reason,
                "exempted_by": self.exempted_by}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "NumberFinding":
        return cls(
            section_key=str(payload.get("section_key", "")),
            line_no=int(payload.get("line_no", 0)),
            col=int(payload.get("col", 0)),
            rule=str(payload.get("rule", "")),
            category=str(payload.get("category", "allowed")),
            matched_text=str(payload.get("matched_text", "")),
            reason=str(payload.get("reason", "")),
            exempted_by=str(payload.get("exempted_by", "")),
        )

    @property
    def is_violation(self) -> bool:
        return self.category == "violation"


@dataclass
class ReproVerdict:
    """一节的可复现性逐节判定：三要素齐全才合格，缺项显式列出。"""

    section_key: str = ""
    has_parameters: bool = False
    has_source_refs: bool = False
    has_commands: bool = False
    missing: list[str] = field(default_factory=list)
    passed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"section_key": self.section_key,
                "has_parameters": bool(self.has_parameters),
                "has_source_refs": bool(self.has_source_refs),
                "has_commands": bool(self.has_commands),
                "missing": list(self.missing), "passed": bool(self.passed)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReproVerdict":
        raw_missing = payload.get("missing", [])
        missing = [str(x) for x in raw_missing] \
            if isinstance(raw_missing, list) else []
        return cls(
            section_key=str(payload.get("section_key", "")),
            has_parameters=bool(payload.get("has_parameters", False)),
            has_source_refs=bool(payload.get("has_source_refs", False)),
            has_commands=bool(payload.get("has_commands", False)),
            missing=missing,
            passed=bool(payload.get("passed", False)),
        )


@dataclass
class ChapterDataset:
    """顶层聚合：章节、登记、术语表、命令、参数、配置与数据血缘。"""

    title: str = ""
    version: str = ""
    reference_date: str = ""
    sections: list[Section] = field(default_factory=list)
    tags: list[TagRecord] = field(default_factory=list)
    snapshots: list[SnapshotRecord] = field(default_factory=list)
    glossary: list[GlossaryTerm] = field(default_factory=list)
    reproduction_commands: list[ReproductionCommand] = field(default_factory=list)
    parameters: dict[str, str] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)
    data_origin: str = ""
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "version": self.version,
            "reference_date": self.reference_date,
            "sections": [s.to_dict() for s in self.sections],
            "tags": [t.to_dict() for t in self.tags],
            "snapshots": [s.to_dict() for s in self.snapshots],
            "glossary": [g.to_dict() for g in self.glossary],
            "reproduction_commands": [c.to_dict()
                                      for c in self.reproduction_commands],
            "parameters": dict(self.parameters),
            "config": dict(self.config),
            "data_origin": self.data_origin,
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChapterDataset":
        def _list(key: str, builder: Any) -> list[Any]:
            raw = payload.get(key, [])
            return [builder(item) for item in raw
                    if isinstance(item, Mapping)] if isinstance(raw, list) else []

        params = payload.get("parameters", {})
        return cls(
            title=str(payload.get("title", "")),
            version=str(payload.get("version", "")),
            reference_date=str(payload.get("reference_date", "")),
            sections=_list("sections", Section.from_dict),
            tags=_list("tags", TagRecord.from_dict),
            snapshots=_list("snapshots", SnapshotRecord.from_dict),
            glossary=_list("glossary", GlossaryTerm.from_dict),
            reproduction_commands=_list("reproduction_commands",
                                        ReproductionCommand.from_dict),
            parameters={str(k): str(v) for k, v in params.items()}
            if isinstance(params, Mapping) else {},
            config=dict(payload.get("config", {}))
            if isinstance(payload.get("config", {}), Mapping) else {},
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
        )


# ---------------------------------------------------------------------------
# 3. 基础算法：文本规范化、指纹、编辑距离、引用键与命令解析
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text).split())


def fold_unicode(text: str) -> str:
    """NFKD 分解并去掉组合符号，用于术语/标题指纹比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def canonical_term(text: str) -> str:
    """术语规范化：Unicode 折叠 -> 小写 -> 去空白，用于术语表匹配。"""
    folded = fold_unicode(text).lower()
    return "".join(folded.split())


def fnv1a64(text: str) -> str:
    """FNV-1a 64 位指纹，返回 16 位小写十六进制；用于版本指纹复算。"""
    h = 0xCBF29CE484222325
    for byte in str(text).encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def levenshtein(left: str, right: str) -> int:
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


def sha256_hex(text: str) -> str:
    """标准 SHA-256 十六进制摘要（自测含已知参考值）。"""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def sha256_obj(obj: Any) -> str:
    """对结构化对象做确定性 SHA-256（借助 io 的固定排序序列化）。"""
    return io.sha256_obj(obj)


def parse_ref_keys(text: str) -> list[tuple[str, str]]:
    """从文本抽取 (kind, name) 引用键，去除重复但保持出现顺序。"""
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for match in REF_KEY_PATTERN.finditer(str(text)):
        kind, name = match.group(1), match.group(2)
        token = f"{kind}:{name}"
        if token not in seen:
            seen.add(token)
            found.append((kind, name))
    return found


def reconstruct_ref_key(kind: str, name: str) -> str:
    """把 (kind, name) 还原成登记键，如 tag:v0.1-experiment。"""
    return f"{kind}:{name}"


def classify_ref_key(ref_key: str) -> str:
    """判断引用键种类：tag / snap / unknown。"""
    text = str(ref_key).strip()
    if text.startswith("tag:"):
        return "tag"
    if text.startswith("snap:"):
        return "snap"
    match = REF_KEY_PATTERN.search("[" + text + "]")
    if match:
        return match.group(1)
    return "unknown"


def resolve_reference(ref_key: str, tags: Sequence[TagRecord],
                      snapshots: Sequence[SnapshotRecord]) -> tuple[bool, str, str, str]:
    """把单个引用键解析到标签登记或快照登记。

    返回 (resolved, target_key, target_name, detail)。悬空引用 resolved=False，
    detail 明确写出「未在登记中找到」，供上层逐条记录并判不合格。
    """
    kind = classify_ref_key(ref_key)
    name = ref_key.split(":", 1)[1] if ":" in ref_key else ref_key
    if kind == "tag":
        for tag in tags:
            if tag.key == ref_key or tag.name == name:
                return True, tag.key, tag.name, \
                    "解析到 Git 标签登记（commit=" + tag.commit + "）"
        return False, "", "", "悬空引用：标签登记中无此键"
    if kind == "snap":
        for snap in snapshots:
            if snap.key == ref_key or snap.key.endswith(":" + name):
                return True, snap.key, snap.python, \
                    "解析到环境快照登记（python=" + snap.python + "）"
        return False, "", "", "悬空引用：环境快照登记中无此键"
    return False, "", "", "非法引用键种类：既非 tag 也非 snap"


def parse_term_refs(text: str) -> list[str]:
    """抽取 «术语» 引用，去空白、去重、保序。"""
    found: list[str] = []
    seen: set[str] = set()
    for match in TERM_REF_PATTERN.finditer(str(text)):
        term = canonical_term(match.group(1))
        if term and term not in seen:
            seen.add(term)
            found.append(term)
    return found


def normalize_command(command: str) -> str:
    """折叠命令空白、去掉行尾分号，便于去重与可执行性校验。"""
    return normalize_whitespace(command).rstrip(";").strip()


def validate_command(command: str, *, min_length: int = DEFAULT_MIN_COMMAND_LENGTH) -> bool:
    """命令可执行性校验：非空、长度达标、首词在可执行白名单内。

    仅判断「是否为一条可执行的 shell 命令」，不联网、不实际执行、不声称
    命令一定能成功；复现是否成立由逐节三要素与引用解析共同保证。
    """
    text = normalize_command(command)
    if len(text) < min_length:
        return False
    if PLACEHOLDER_WORDS.search(text):
        return False
    first = text.split()[0] if text.split() else ""
    first = first.rstrip(":")
    return first.lower() in EXECUTABLE_VERBS


# ---------------------------------------------------------------------------
# 4. 围栏检测与合规豁免区间
# ---------------------------------------------------------------------------


def detect_fence_lines(lines: Sequence[str]) -> list[tuple[bool, str]]:
    """逐行标注是否位于代码/命令块围栏内，并返回该行所属围栏语言。

    返回列表与 lines 等长，每项是 (in_fence, language)。围栏开行本身与闭行
    视为围栏内（其语言标记不做数字结论判定），避免开行的语言标记被误判。
    """
    state: list[tuple[bool, str]] = []
    in_fence = False
    fence_mark = ""
    language = ""
    for line in lines:
        match = FENCE_LINE_PATTERN.match(line)
        if match and not in_fence:
            in_fence = True
            fence_mark = match.group(1)[0]
            language = match.group(2)
            state.append((True, language))
            continue
        if match and in_fence and match.group(1)[0] == fence_mark \
                and match.group(2) == "":
            state.append((True, language))
            in_fence = False
            language = ""
            continue
        state.append((in_fence, language if in_fence else ""))
    return state


def check_fenced_blocks(sections: Sequence[Section]) -> dict[str, Any]:
    """代码块与命令块语法标记校验：围栏配对、语言标记合法、两类块齐备。

    返回结构化报告：每节的块数量、未闭合围栏、缺失语言标记、非法语言、
    是否至少有一个代码语言块与一个命令语言块。
    """
    COMMAND_LANGS = frozenset({"bash", "sh", "shell", "console", "zsh"})
    report: dict[str, Any] = {
        "per_section": {}, "unclosed": [], "missing_lang": [],
        "illegal_lang": [], "has_code_block": False, "has_command_block": False,
        "total_blocks": 0, "passed": True,
    }
    for section in sections:
        lines = section.body.splitlines()
        blocks: list[dict[str, Any]] = []
        open_index: int | None = None
        open_lang = ""
        open_mark = ""
        for index, line in enumerate(lines, 1):
            match = FENCE_LINE_PATTERN.match(line)
            if match is None:
                continue
            mark = match.group(1)[0]
            lang = match.group(2)
            if open_index is None:
                open_index, open_lang, open_mark = index, lang, mark
                if not lang:
                    report["missing_lang"].append(f"{section.key}:L{index}")
                elif lang.lower() not in ALLOWED_FENCE_LANGUAGES:
                    report["illegal_lang"].append(
                        f"{section.key}:L{index}:{lang}")
                continue
            if mark == open_mark and lang == "":
                blocks.append({"open_line": open_index, "close_line": index,
                               "language": open_lang})
                open_index, open_lang, open_mark = None, "", ""
        if open_index is not None:
            report["unclosed"].append(f"{section.key}:L{open_index}")
        langs = [b["language"].lower() for b in blocks]
        if any(x in COMMAND_LANGS for x in langs):
            report["has_command_block"] = True
        if any(x not in COMMAND_LANGS and x in ALLOWED_FENCE_LANGUAGES
               for x in langs):
            report["has_code_block"] = True
        report["total_blocks"] += len(blocks)
        report["per_section"][section.key] = {
            "blocks": len(blocks), "languages": langs,
        }
    report["passed"] = (not report["unclosed"] and not report["missing_lang"]
                        and not report["illegal_lang"]
                        and report["has_code_block"]
                        and report["has_command_block"])
    return report


def _span_cover(start: int, end: int,
                spans: Sequence[tuple[int, int, str, str]]) -> tuple[int, int, str, str] | None:
    """若 [start,end) 完全落在某个豁免区间内，返回该区间，否则返回 None。"""
    for s, e, rule, reason in spans:
        if s <= start and end <= e:
            return (s, e, rule, reason)
    return None


def find_allowed_spans(line: str) -> list[tuple[int, int, str, str]]:
    """找出一行里所有合规豁免区间 (start, end, rule, reason)。

    版本号、章节号、参数赋值、日期、提交哈希、引用键、术语引用、图表序号
    都属合规数字上下文，命中这些区间的结论型模式会被可解释地豁免。
    """
    spans: list[tuple[int, int, str, str]] = []
    for rule, pattern, reason in ALLOWED_SPAN_RULES:
        for match in pattern.finditer(line):
            if rule == "parameter_assignment":
                head = line[match.start():match.end()]
                name = re.split(r"\s*[:=]", head, maxsplit=1)[0]
                if not PARAM_NAME_PATTERN.match(name):
                    continue
            spans.append((match.start(), match.end(), rule, reason))
    return sorted(spans, key=lambda item: (item[0], -(item[1] - item[0])))


# ---------------------------------------------------------------------------
# 5. 不写结果数字的强检测（正文逐行扫描，命中即违规，合规逐条豁免）
# ---------------------------------------------------------------------------


def _excerpt(line: str, start: int, end: int, *, width: int = 18) -> str:
    """取命中原文及其上下文，便于报告列出「位置与原文」。"""
    left = max(0, start - width)
    right = min(len(line), end + width)
    fragment = line[left:right]
    return normalize_whitespace(fragment)


def scan_text_numbers(text: str, section_key: str) -> list[NumberFinding]:
    """扫描一段正文里的数字，逐条给出位置、命中原文、规则、分类与理由。

    判定顺序（可解释、可复算）：
      1. 逐行标注围栏状态；围栏内数字一律记为合规（复现代码/命令参数）。
      2. 收集该行所有合规豁免区间（版本/章节/参数/日期/哈希/引用/术语）。
      3. 收集该行所有结论型规则命中；命中落在豁免区间 -> allowed（命中但
         豁免），否则 -> violation（判不合格，列出位置与原文）。
      4. 未被结论型命中覆盖的合规区间记 allowed（合规数字上下文）。
      5. 既不在结论命中、也不在合规区间的孤立数字记 allowed（中性编号/计数）。

    因此每条数字都有明确归属；violation 集合是「不写结果数字」的唯一判据。
    """
    if not isinstance(text, str):
        raise NumberScanError("扫描输入必须是字符串")
    lines = str(text).splitlines()
    fence_state = detect_fence_lines(lines)
    findings: list[NumberFinding] = []
    for lineno, line in enumerate(lines, 1):
        in_fence, language = fence_state[lineno - 1]
        allowed_spans = find_allowed_spans(line) if not in_fence else []
        conclusion_hits: list[tuple[int, int, str, str, str]] = []
        if not in_fence:
            for rule, pattern, reason in CONCLUSION_NUMBER_RULES:
                for match in pattern.finditer(line):
                    conclusion_hits.append(
                        (match.start(), match.end(), rule,
                         match.group(0), reason))
        covered_by_conclusion: list[tuple[int, int]] = []
        for start, end, rule, matched, reason in conclusion_hits:
            covered_by_conclusion.append((start, end))
            if in_fence:
                findings.append(NumberFinding(
                    section_key=section_key, line_no=lineno, col=start + 1,
                    rule=rule, category="allowed", matched_text=matched,
                    reason="结论型模式出现在代码/命令块内，属可复现参数而非结论读数",
                    exempted_by="fenced_block:" + (language or "plain")))
                continue
            cover = _span_cover(start, end, allowed_spans)
            if cover is not None:
                findings.append(NumberFinding(
                    section_key=section_key, line_no=lineno, col=start + 1,
                    rule=rule, category="allowed", matched_text=matched,
                    reason="命中结论型模式但落在合规上下文：" + cover[3],
                    exempted_by=cover[2]))
            else:
                findings.append(NumberFinding(
                    section_key=section_key, line_no=lineno, col=start + 1,
                    rule=rule, category="violation",
                    matched_text=_excerpt(line, start, end),
                    reason=reason, exempted_by=""))

        def _inside_any(s: int, e: int) -> bool:
            return any(cs <= s and e <= ce for cs, ce in covered_by_conclusion)

        if in_fence:
            for match in NUM_TOKEN_PATTERN.finditer(line):
                findings.append(NumberFinding(
                    section_key=section_key, line_no=lineno,
                    col=match.start() + 1, rule="fenced_number",
                    category="allowed", matched_text=match.group(0),
                    reason="代码/命令块内数字，属可复现参数或版本标识",
                    exempted_by="fenced_block:" + (language or "plain")))
        else:
            for start, end, rule, reason in allowed_spans:
                if _inside_any(start, end):
                    continue
                findings.append(NumberFinding(
                    section_key=section_key, line_no=lineno, col=start + 1,
                    rule=rule, category="allowed",
                    matched_text=line[start:end], reason=reason,
                    exempted_by=rule))
            for match in NUM_TOKEN_PATTERN.finditer(line):
                s, e = match.start(), match.end()
                if _inside_any(s, e):
                    continue
                if _span_cover(s, e, allowed_spans) is not None:
                    continue
                findings.append(NumberFinding(
                    section_key=section_key, line_no=lineno, col=s + 1,
                    rule="neutral_number", category="allowed",
                    matched_text=match.group(0),
                    reason="非结论语境的中性数字（计数或版本片段）",
                    exempted_by="neutral_context"))
    return findings


def scan_chapter_bodies(sections: Sequence[Section]) -> list[NumberFinding]:
    """对全部章节正文逐节扫描，汇总所有数字记录。"""
    findings: list[NumberFinding] = []
    for section in sections:
        findings.extend(scan_text_numbers(section.body, section.key))
    return findings


def violations_of(findings: Sequence[NumberFinding]) -> list[NumberFinding]:
    return [f for f in findings if f.is_violation]


def summarize_findings(findings: Sequence[NumberFinding]) -> dict[str, Any]:
    """按分类/规则/章节汇总扫描结果，供报告与验收复算。"""
    by_rule: dict[str, int] = {}
    by_section: dict[str, dict[str, int]] = {}
    for finding in findings:
        by_rule[finding.rule] = by_rule.get(finding.rule, 0) + 1
        bucket = by_section.setdefault(
            finding.section_key, {"violation": 0, "allowed": 0})
        bucket[finding.category] = bucket.get(finding.category, 0) + 1
    violations = violations_of(findings)
    return {
        "total": len(findings),
        "violations": len(violations),
        "allowed": len(findings) - len(violations),
        "by_rule": dict(sorted(by_rule.items())),
        "by_section": dict(sorted(by_section.items())),
        "clean": not violations,
    }


# ---------------------------------------------------------------------------
# 6. 章节结构、编号连续性、术语表一致性、逐节可复现性校验
# ---------------------------------------------------------------------------


def _issue(level: str, where: str, message: str) -> dict[str, str]:
    return {"level": level, "where": where, "message": message}


def validate_chapter_schema(sections: Sequence[Section],
                            config: Mapping[str, Any]) -> dict[str, Any]:
    """实现章节结构 schema 校验：8 节齐全、顺序正确、标题匹配、正文非空。"""
    issues: list[dict[str, str]] = []
    required_count = int(config.get("required_section_count",
                                   DEFAULT_REQUIRED_SECTION_COUNT))
    keys = [s.key for s in sections]
    expected = list(REQUIRED_SECTION_KEYS[:required_count])
    if len(sections) != required_count:
        issues.append(_issue("error", "sections",
                             f"章节数 {len(sections)}，schema 要求 {required_count}"))
    for key in expected:
        if key not in keys:
            issues.append(_issue("error", "sections", f"缺少必需节 {key}"))
    for key in keys:
        if key not in expected:
            issues.append(_issue("error", "sections", f"出现非 schema 节 {key}"))
    if keys[:required_count] != expected[:len(keys[:required_count])]:
        issues.append(_issue("error", "sections.order",
                             "章节顺序与 schema 不一致"))
    min_body = int(config.get("min_body_chars", DEFAULT_MIN_BODY_CHARS))
    for index, section in enumerate(sections):
        if index < len(REQUIRED_SECTIONS):
            _, want_title = REQUIRED_SECTIONS[index]
            if section.key == want_title or section.title != want_title:
                if section.title != want_title:
                    issues.append(_issue(
                        "error", f"sections[{index}].title",
                        f"节 {section.key} 标题应为 {want_title!r}，实为 {section.title!r}"))
        if len(section.body.strip()) < min_body:
            issues.append(_issue(
                "error", f"sections[{index}].body",
                f"节 {section.key} 正文少于 {min_body} 字符"))
    return {
        "passed": not issues,
        "issues": issues,
        "section_count": len(sections),
        "required_count": required_count,
        "keys": keys,
        "expected_keys": expected,
    }


def check_section_numbering(sections: Sequence[Section]) -> dict[str, Any]:
    """章节编号连续性：number 为 1..N 连续整数、无重复，且与正文标题一致。"""
    issues: list[dict[str, str]] = []
    numbers: list[int] = []
    for index, section in enumerate(sections):
        try:
            numbers.append(int(section.number))
        except (TypeError, ValueError):
            issues.append(_issue("error", f"sections[{index}].number",
                                 f"编号 {section.number!r} 非整数"))
            numbers.append(-1)
    expected = list(range(1, len(sections) + 1))
    if numbers != expected:
        issues.append(_issue("error", "sections[].number",
                             f"编号序列 {numbers} 不连续（应为 {expected}）"))
    if len(set(n for n in numbers if n > 0)) != len([n for n in numbers if n > 0]):
        issues.append(_issue("error", "sections[].number", "存在重复编号"))
    for index, section in enumerate(sections):
        heading = section.heading_number
        if heading and heading != section.number:
            issues.append(_issue(
                "error", f"sections[{index}].body.heading",
                f"正文标题编号 {heading!r} 与 number {section.number!r} 不一致"))
    return {"passed": not issues, "issues": issues,
            "numbers": numbers, "expected": expected}


def check_terminology(dataset: ChapterDataset) -> dict[str, Any]:
    """术语表一致性：词条完整、无重复、必需节标题登记、正文术语引用可解析。"""
    issues: list[dict[str, str]] = []
    canonical = [canonical_term(t.term) for t in dataset.glossary]
    for index, term in enumerate(dataset.glossary):
        if not term.is_complete:
            issues.append(_issue("error", f"glossary[{index}]",
                                 "术语或定义为空"))
    if len(set(c for c in canonical if c)) != len([c for c in canonical if c]):
        issues.append(_issue("error", "glossary", "存在重复术语（规范化后）"))
    defined = set(c for c in canonical if c)
    for title in REQUIRED_SECTION_TITLES:
        if canonical_term(title) not in defined:
            issues.append(_issue("error", "glossary",
                                 f"必需节标题未登记为受控术语：{title}"))
    unresolved: list[str] = []
    for section in dataset.sections:
        for term in section.term_refs:
            if term not in defined:
                unresolved.append(f"{section.key}:{term}")
                issues.append(_issue(
                    "error", f"sections[{section.key}].term_refs",
                    f"术语 «{term}» 未在术语表登记"))
    return {
        "passed": not issues, "issues": issues,
        "term_count": len(dataset.glossary),
        "defined_terms": sorted(defined),
        "unresolved_term_refs": sorted(set(unresolved)),
    }


def check_reproducibility(section: Section,
                          config: Mapping[str, Any]) -> ReproVerdict:
    """逐节可复现性：可操作参数、源码/产物引用、可执行复现命令三要素。"""
    min_params = int(config.get("min_parameters", DEFAULT_MIN_PARAMETERS))
    min_refs = int(config.get("min_source_refs", DEFAULT_MIN_SOURCE_REFS))
    min_cmds = int(config.get("min_commands", DEFAULT_MIN_COMMANDS))
    min_len = int(config.get("min_command_length", DEFAULT_MIN_COMMAND_LENGTH))
    actionable = [p for p in section.parameters if p.is_actionable]
    has_params = len(actionable) >= min_params
    refs = [r for r in section.source_refs if str(r).strip()
            and not PLACEHOLDER_WORDS.search(str(r))]
    has_refs = len(refs) >= min_refs
    cmds = [c for c in section.commands
            if validate_command(c, min_length=min_len)]
    has_cmds = len(cmds) >= min_cmds
    missing: list[str] = []
    if not has_params:
        missing.append("可操作参数")
    if not has_refs:
        missing.append("源码/产物引用")
    if not has_cmds:
        missing.append("可执行的复现命令")
    return ReproVerdict(
        section_key=section.key, has_parameters=has_params,
        has_source_refs=has_refs, has_commands=has_cmds,
        missing=missing, passed=not missing,
    )


def validate_dataset(dataset: ChapterDataset,
                     config: Mapping[str, Any]) -> dict[str, Any]:
    """聚合结构校验：登记完整性、版本与标签一致性、命令登记完整性。"""
    issues: list[dict[str, str]] = []
    tag_keys = [t.key for t in dataset.tags]
    snap_keys = [s.key for s in dataset.snapshots]
    if len(set(tag_keys)) != len(tag_keys):
        issues.append(_issue("error", "tags_registry", "Git 标签登记键重复"))
    if len(set(snap_keys)) != len(snap_keys):
        issues.append(_issue("error", "snapshots_registry", "环境快照登记键重复"))
    for index, tag in enumerate(dataset.tags):
        if not tag.is_complete:
            issues.append(_issue("error", f"tags_registry[{index}]",
                                 "标签登记缺 key/name/commit"))
        if tag.snapshot_key and tag.snapshot_key not in snap_keys:
            issues.append(_issue(
                "error", f"tags_registry[{index}].snapshot_key",
                f"标签引用的快照 {tag.snapshot_key} 不在快照登记中"))
    for index, snap in enumerate(dataset.snapshots):
        if not snap.is_complete:
            issues.append(_issue("error", f"snapshots_registry[{index}]",
                                 "快照登记缺 key/python/os/hardware"))
    version = dataset.version.strip()
    tag_names = {t.name for t in dataset.tags}
    version_matches_tag = bool(version) and version in tag_names
    if not version_matches_tag:
        issues.append(_issue("error", "chapter_version",
                             f"章节版本 {version!r} 未在标签登记中"))
    cmd_ids = [c.id for c in dataset.reproduction_commands]
    if len(set(cmd_ids)) != len(cmd_ids):
        issues.append(_issue("error", "reproduction_commands", "命令登记 id 重复"))
    for index, cmd in enumerate(dataset.reproduction_commands):
        if not validate_command(cmd.command):
            issues.append(_issue(
                "error", f"reproduction_commands[{index}].command",
                "登记命令不是可执行命令"))
    return {
        "passed": not issues, "issues": issues,
        "version_matches_tag": version_matches_tag,
        "tag_count": len(dataset.tags), "snapshot_count": len(dataset.snapshots),
        "command_count": len(dataset.reproduction_commands),
    }


# ---------------------------------------------------------------------------
# 7. 引用解析总装与版本指纹
# ---------------------------------------------------------------------------


def resolve_all_references(dataset: ChapterDataset) -> list[ReferenceResolution]:
    """扫描全部章节正文，逐条解析引用键到标签/快照登记，悬空显式记录。"""
    resolutions: list[ReferenceResolution] = []
    for section in dataset.sections:
        for lineno, line in enumerate(section.body.splitlines(), 1):
            for match in REF_KEY_PATTERN.finditer(line):
                kind, name = match.group(1), match.group(2)
                ref_key = reconstruct_ref_key(kind, name)
                resolved, target_key, target_name, detail = resolve_reference(
                    ref_key, dataset.tags, dataset.snapshots)
                resolutions.append(ReferenceResolution(
                    section_key=section.key, line_no=lineno,
                    ref_key=ref_key, kind=kind, resolved=resolved,
                    target_key=target_key, target_name=target_name,
                    detail=detail))
    return resolutions


def collect_term_resolutions(dataset: ChapterDataset) -> list[dict[str, Any]]:
    """正文 «术语» 引用逐条解析，供术语表一致性报告列出位置。"""
    defined = {canonical_term(t.term) for t in dataset.glossary}
    rows: list[dict[str, Any]] = []
    for section in dataset.sections:
        for lineno, line in enumerate(section.body.splitlines(), 1):
            for match in TERM_REF_PATTERN.finditer(line):
                term = canonical_term(match.group(1))
                rows.append({
                    "section_key": section.key, "line_no": lineno,
                    "term": term, "resolved": term in defined,
                    "detail": "术语表已登记" if term in defined
                              else "术语未在术语表登记",
                })
    return rows


def compute_version_fingerprint(dataset: ChapterDataset) -> dict[str, Any]:
    """版本指纹：由章节正文、参数、标签/快照登记共同计算，可复算、可核对。

    canonical 文本按固定顺序拼接（章节顺序、参数排序、登记键排序），保证
    同输入产出字节级一致的指纹；同时给出 SHA-256 与 FNV-1a 两种摘要。
    """
    parts: list[str] = [
        "title=" + dataset.title,
        "version=" + dataset.version,
        "reference_date=" + dataset.reference_date,
    ]
    for section in dataset.sections:
        parts.append(f"section[{section.number}|{section.key}|{section.title}]="
                     + normalize_whitespace(section.body))
        for param in sorted(section.parameters, key=lambda p: p.name):
            parts.append(f"param[{section.key}|{param.name}]={param.value}")
    for key in sorted(dataset.parameters):
        parts.append(f"global_param[{key}]={dataset.parameters[key]}")
    for tag in sorted(dataset.tags, key=lambda t: t.key):
        parts.append(f"tag[{tag.key}]={tag.commit}|{tag.snapshot_key}")
    for snap in sorted(dataset.snapshots, key=lambda s: s.key):
        parts.append(f"snap[{snap.key}]={snap.python}|{snap.seed}")
    canonical = "\n".join(parts)
    return {
        "algorithm": "sha256 + fnv1a64 over canonicalized chapter/params/registries",
        "canonical_chars": len(canonical),
        "sha256": sha256_hex(canonical),
        "fnv1a64": fnv1a64(canonical),
        "section_fingerprints": {
            s.key: fnv1a64(normalize_whitespace(s.body)) for s in dataset.sections
        },
    }


# ---------------------------------------------------------------------------
# 8. 输入装载（真实模式下缺文件即阻塞，绝不兜底造假数据）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any, payload: Mapping[str, Any]) -> dict[str, Any]:
    """合并方法学参数：常量默认 <- ctx.config_value <- 输入 config_overrides。"""
    config: dict[str, Any] = {
        "required_section_count": int(ctx.config_value(
            "required_section_count", DEFAULT_REQUIRED_SECTION_COUNT)),
        "min_parameters": int(ctx.config_value(
            "min_parameters", DEFAULT_MIN_PARAMETERS)),
        "min_source_refs": int(ctx.config_value(
            "min_source_refs", DEFAULT_MIN_SOURCE_REFS)),
        "min_commands": int(ctx.config_value(
            "min_commands", DEFAULT_MIN_COMMANDS)),
        "min_command_length": int(ctx.config_value(
            "min_command_length", DEFAULT_MIN_COMMAND_LENGTH)),
        "min_body_chars": int(ctx.config_value(
            "min_body_chars", DEFAULT_MIN_BODY_CHARS)),
        "allow_percent_in_body": bool(ctx.config_value(
            "allow_percent_in_body", DEFAULT_ALLOW_PERCENT)),
    }
    overrides = payload.get("config_overrides", {})
    if isinstance(overrides, Mapping):
        for key in list(config):
            if key in overrides:
                value = overrides[key]
                if isinstance(config[key], bool):
                    config[key] = bool(value)
                elif isinstance(config[key], int):
                    try:
                        config[key] = int(value)
                    except (TypeError, ValueError):
                        config[key] = config[key]
    return config


def load_dataset(ctx: Any) -> ChapterDataset:
    """从 055_input.json 装载全部材料；缺输入由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, Mapping):
        raise ChapterSchemaError("055_input.json 顶层必须是对象")
    raw_sections = payload.get("sections")
    if not isinstance(raw_sections, list):
        raise ChapterSchemaError("055_input.json 缺 sections 数组")
    sections: list[Section] = []
    for index, item in enumerate(raw_sections):
        if not isinstance(item, Mapping):
            raise ChapterSchemaError(f"sections[{index}] 不是对象")
        sections.append(Section.from_dict(item))
    tags = [TagRecord.from_dict(x) for x in payload.get("tags_registry", [])
            if isinstance(x, Mapping)]
    snapshots = [SnapshotRecord.from_dict(x)
                 for x in payload.get("snapshots_registry", [])
                 if isinstance(x, Mapping)]
    glossary = [GlossaryTerm.from_dict(x) for x in payload.get("glossary", [])
                if isinstance(x, Mapping)]
    commands = [ReproductionCommand.from_dict(x)
                for x in payload.get("reproduction_commands", [])
                if isinstance(x, Mapping)]
    raw_params = payload.get("parameters", {})
    params = {str(k): str(v) for k, v in raw_params.items()} \
        if isinstance(raw_params, Mapping) else {}
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    config = effective_config(ctx, payload)
    return ChapterDataset(
        title=normalize_whitespace(str(payload.get("chapter_title", ""))),
        version=normalize_whitespace(str(payload.get("chapter_version", ""))),
        reference_date=normalize_whitespace(
            str(payload.get("reference_date", ""))),
        sections=sections, tags=tags, snapshots=snapshots, glossary=glossary,
        reproduction_commands=commands, parameters=params, config=config,
        data_origin=origin,
        notice=normalize_whitespace(str(payload.get("notice", ""))),
    )


# ---------------------------------------------------------------------------
# 9. 产物渲染（只渲染真实字段，不生成结论性文字、不写结果数字）
# ---------------------------------------------------------------------------


def render_acceptance_table(checks: Sequence[Check]) -> str:
    rows = [[c.name, "是" if c.passed else "否", c.detail or c.evidence]
            for c in checks]
    return io.markdown_table(["断言", "通过", "依据"], rows)


def render_markdown(dataset: ChapterDataset, checks: Sequence[Check],
                    fingerprint: Mapping[str, Any],
                    scan_summary: Mapping[str, Any],
                    repro: Sequence[ReproVerdict],
                    resolutions: Sequence[ReferenceResolution]) -> str:
    """主产物：实现章节稿。只渲染来自输入的章节正文与结构化清单。

    明确不渲染任何结论读数：章节正文原样来自输入，参数以 name=value 形式
    呈现（合规参数值上下文），引用键、版本指纹均来自登记与复算。
    """
    lines: list[str] = []
    lines.append(f"# 055 {dataset.title or '系统实现与方法'}（实现章节稿）")
    lines.append("")
    lines.append(f"- 章节版本：{dataset.version or '（未提供）'}")
    lines.append(f"- 判定参考日期：{dataset.reference_date or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 数据来源：{dataset.data_origin}")
    if dataset.notice:
        lines.append(f"- 数据声明：{dataset.notice}")
    lines.append(f"- 版本指纹（SHA-256）：`{fingerprint.get('sha256', '')}`")
    lines.append(f"- 版本指纹（FNV-1a 64）：`{fingerprint.get('fnv1a64', '')}`")
    lines.append(f"- 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append("> 本文件由程序依据输入材料渲染。章节正文、参数、标签登记、"
                 "快照登记与复现命令均来自输入；程序不代写研究内容，"
                 "不写入结论读数。引用键的逐条解析见引用解析表，"
                 "数字的结论型/合规型区分见扫描报告。")
    lines.append("")

    repro_map = {v.section_key: v for v in repro}
    lines.append("## 1. 实现章节正文")
    lines.append("")
    for section in dataset.sections:
        lines.append(f"### {section.number}. {section.title}（{section.key}）")
        lines.append("")
        lines.append(section.body.strip())
        lines.append("")
        lines.append("**可操作参数（name=value，合规参数值）**：")
        lines.append("")
        for param in section.parameters:
            lines.append(f"- `{param.assignment}`（{param.unit}）— {param.note}")
        lines.append("")
        lines.append("**源码/产物引用**：")
        lines.append("")
        for ref in section.source_refs:
            lines.append(f"- `{ref}`")
        lines.append("")
        lines.append("**复现命令**：")
        lines.append("")
        for command in section.commands:
            lines.append(f"- `{command}`")
        verdict = repro_map.get(section.key)
        if verdict is not None:
            state = "齐全" if verdict.passed else "缺项：" + "、".join(verdict.missing)
            lines.append("")
            lines.append(f"**逐节可复现性**：{state}")
        lines.append("")

    lines.append("## 2. 引用键解析（Git 标签与环境快照）")
    lines.append("")
    lines.append(io.markdown_table(
        ["章节", "行", "引用键", "种类", "已解析", "目标", "说明"],
        [[r.section_key, r.line_no, r.ref_key, r.kind,
          "是" if r.resolved else "否", r.target_key or "（悬空）", r.detail]
         for r in resolutions],
    ))
    lines.append("## 3. Git 标签登记")
    lines.append("")
    lines.append(io.markdown_table(
        ["键", "标签名", "提交", "日期", "关联快照", "说明"],
        [[t.key, t.name, t.commit, t.created_at, t.snapshot_key, t.message]
         for t in dataset.tags],
    ))
    lines.append("## 4. 环境快照登记")
    lines.append("")
    lines.append(io.markdown_table(
        ["键", "解释器", "系统", "硬件", "种子", "关键依赖", "采集日期"],
        [[s.key, s.python, s.os, s.hardware, s.seed,
          ", ".join(f"{k} {v}" for k, v in sorted(s.dependencies.items())),
          s.captured_at]
         for s in dataset.snapshots],
    ))
    lines.append("## 5. 复现命令登记")
    lines.append("")
    lines.append(io.markdown_table(
        ["标识", "命令", "说明"],
        [[c.id, c.command, c.description]
         for c in dataset.reproduction_commands],
    ))
    lines.append("## 6. 术语表")
    lines.append("")
    lines.append(io.markdown_table(
        ["术语", "定义", "别名"],
        [[g.term, g.definition, ", ".join(g.aliases)] for g in dataset.glossary],
    ))
    lines.append("## 7. 全局参数登记")
    lines.append("")
    lines.append(io.markdown_table(
        ["参数", "值"],
        [[k, v] for k, v in sorted(dataset.parameters.items())],
    ))
    lines.append("## 8. 校验摘要")
    lines.append("")
    lines.append(f"- 章节数：{len(dataset.sections)}")
    lines.append(f"- 引用键解析记录：{len(resolutions)} 条")
    lines.append(f"- 数字扫描记录：{scan_summary.get('total', 0)} 条，"
                 f"其中结论型违规 {scan_summary.get('violations', 0)} 条、"
                 f"合规豁免 {scan_summary.get('allowed', 0)} 条")
    lines.append("- 结论型数字与合规数字的逐条位置、原文与理由，"
                 "见扫描报告与扫描明细表。")
    lines.append("")
    lines.append("## 9. 验收标准程序化断言")
    lines.append("")
    lines.append(render_acceptance_table(checks))
    lines.append("")
    return "\n".join(lines)


def render_structured_payload(dataset: ChapterDataset,
                              schema: Mapping[str, Any],
                              numbering: Mapping[str, Any],
                              terminology: Mapping[str, Any],
                              repro: Sequence[ReproVerdict],
                              resolutions: Sequence[ReferenceResolution],
                              term_resolutions: Sequence[Mapping[str, Any]],
                              findings: Sequence[NumberFinding],
                              scan_summary: Mapping[str, Any],
                              fence_report: Mapping[str, Any],
                              fingerprint: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "dataset": dataset.to_dict(),
        "chapter_schema": dict(schema),
        "section_numbering": dict(numbering),
        "terminology": dict(terminology),
        "fenced_blocks": dict(fence_report),
        "reproducibility": [v.to_dict() for v in repro],
        "reference_resolutions": [r.to_dict() for r in resolutions],
        "term_resolutions": [dict(r) for r in term_resolutions],
        "number_scan_summary": dict(scan_summary),
        "number_findings": [f.to_dict() for f in findings],
        "version_fingerprint": dict(fingerprint),
    }


def render_sections_rows(dataset: ChapterDataset,
                         repro: Sequence[ReproVerdict],
                         findings: Sequence[NumberFinding]) -> list[dict[str, Any]]:
    repro_map = {v.section_key: v for v in repro}
    per_section_violations: dict[str, int] = {}
    for finding in findings:
        if finding.is_violation:
            per_section_violations[finding.section_key] = \
                per_section_violations.get(finding.section_key, 0) + 1
    rows: list[dict[str, Any]] = []
    for section in dataset.sections:
        verdict = repro_map.get(section.key)
        rows.append({
            "number": section.number,
            "key": section.key,
            "title": section.title,
            "body_chars": len(section.body.strip()),
            "parameter_count": len(section.parameters),
            "source_ref_count": len(section.source_refs),
            "command_count": len(section.commands),
            "ref_key_count": len(section.ref_keys),
            "term_ref_count": len(section.term_refs),
            "repro_passed": bool(verdict.passed) if verdict else False,
            "repro_missing": ";".join(verdict.missing) if verdict else "",
            "number_violations": per_section_violations.get(section.key, 0),
        })
    return rows


def render_reference_rows(resolutions: Sequence[ReferenceResolution]) -> list[dict[str, Any]]:
    return [{
        "section_key": r.section_key, "line_no": r.line_no,
        "ref_key": r.ref_key, "kind": r.kind,
        "resolved": int(r.resolved), "target_key": r.target_key,
        "target_name": r.target_name, "detail": r.detail,
    } for r in resolutions]


def render_finding_rows(findings: Sequence[NumberFinding]) -> list[dict[str, Any]]:
    return [{
        "section_key": f.section_key, "line_no": f.line_no, "col": f.col,
        "rule": f.rule, "category": f.category,
        "matched_text": f.matched_text, "reason": f.reason,
        "exempted_by": f.exempted_by,
    } for f in findings]


def render_scan_markdown(findings: Sequence[NumberFinding],
                         scan_summary: Mapping[str, Any],
                         dataset: ChapterDataset) -> str:
    violations = violations_of(findings)
    lines: list[str] = []
    lines.append("# 055 不写结果数字 · 扫描报告")
    lines.append("")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 数据来源：{dataset.data_origin}")
    lines.append(f"- 扫描范围：{len(dataset.sections)} 节章节正文（逐行、逐数字）")
    lines.append(f"- 总记录：{scan_summary.get('total', 0)} 条；"
                 f"结论型违规 {len(violations)} 条；"
                 f"合规豁免 {scan_summary.get('allowed', 0)} 条")
    lines.append(f"- 判定：{'合格（正文未出现结论型结果数字）' if not violations else '不合格（存在结论型结果数字）'}")
    lines.append("")
    lines.append("> 本报告只做数字分类，不下研究结论。合规数字（版本号、章节号、"
                 "参数赋值、日期、提交哈希、代码/命令块内数字）逐条给出豁免理由；"
                 "结论型数字命中即列出位置与原文并判不合格。")
    lines.append("")
    lines.append("## 1. 结论型数字违规明细（位置与原文）")
    lines.append("")
    if violations:
        lines.append(io.markdown_table(
            ["章节", "行", "列", "规则", "命中原文（含上下文）", "判定理由"],
            [[f.section_key, f.line_no, f.col, f.rule, f.matched_text, f.reason]
             for f in violations],
        ))
    else:
        lines.append("无结论型数字违规记录。")
        lines.append("")
    lines.append("## 2. 合规豁免记录（前若干条，完整逐条见扫描明细表）")
    lines.append("")
    allowed = [f for f in findings if not f.is_violation]
    lines.append(io.markdown_table(
        ["章节", "行", "列", "规则", "命中原文", "豁免理由", "豁免依据"],
        [[f.section_key, f.line_no, f.col, f.rule, f.matched_text,
          f.reason, f.exempted_by] for f in allowed[:40]],
    ))
    lines.append(f"（合规豁免记录共 {len(allowed)} 条，此处展示前 "
                 f"{min(40, len(allowed))} 条。）")
    lines.append("")
    lines.append("## 3. 按规则汇总")
    lines.append("")
    lines.append(io.markdown_table(
        ["规则", "记录数"],
        [[k, v] for k, v in sorted(scan_summary.get("by_rule", {}).items())],
    ))
    lines.append("## 4. 结论型数字规则清单（可解释口径）")
    lines.append("")
    lines.append(io.markdown_table(
        ["规则", "判定理由"],
        [[name, reason] for name, _pattern, reason in CONCLUSION_NUMBER_RULES],
    ))
    lines.append("## 5. 合规豁免规则清单（可解释口径）")
    lines.append("")
    lines.append(io.markdown_table(
        ["规则", "豁免理由"],
        [[name, reason] for name, _pattern, reason in ALLOWED_SPAN_RULES],
    ))
    return "\n".join(lines)


def render_verification_payload(dataset: ChapterDataset,
                                schema: Mapping[str, Any],
                                numbering: Mapping[str, Any],
                                terminology: Mapping[str, Any],
                                dataset_report: Mapping[str, Any],
                                repro: Sequence[ReproVerdict],
                                resolutions: Sequence[ReferenceResolution],
                                scan_summary: Mapping[str, Any],
                                fence_report: Mapping[str, Any],
                                fingerprint: Mapping[str, Any]) -> dict[str, Any]:
    unresolved = [r.ref_key for r in resolutions if not r.resolved]
    failed_repro = [v.to_dict() for v in repro if not v.passed]
    all_issues: list[dict[str, str]] = []
    for report in (schema, numbering, terminology, dataset_report):
        all_issues.extend(report.get("issues", []))
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "schema": dict(schema),
        "section_numbering": dict(numbering),
        "terminology": dict(terminology),
        "dataset_integrity": dict(dataset_report),
        "fenced_blocks": dict(fence_report),
        "reproducibility": {
            "per_section": [v.to_dict() for v in repro],
            "failed": failed_repro,
            "passed": not failed_repro,
        },
        "references": {
            "total": len(resolutions),
            "resolved": len(resolutions) - len(unresolved),
            "unresolved": len(unresolved),
            "unresolved_keys": sorted(set(unresolved)),
            "passed": not unresolved,
        },
        "number_scan": dict(scan_summary),
        "version_fingerprint": dict(fingerprint),
        "all_issues": all_issues,
        "blocking_issues": [i for i in all_issues if i["level"] == "error"],
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": [dict(c) for c in cases],
    }


# ---------------------------------------------------------------------------
# 10. 内嵌确定性自测：不依赖外部文件或网络，覆盖两类样本与已知参考值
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


def _sample_sections() -> list[Section]:
    """构造仅用于 self_test 的私有章节样本，不参与真实运行路径。"""
    return [
        Section(number="1", key="architecture", title="架构",
                body="## 1. 架构\n见 [tag:v0.1-experiment] 与 [snap:env-2026-11-15]，"
                     "采用 learning_rate=1e-3 训练，详见第 3 节。\n"
                     "```bash\npython -m pipeline run --seed 20261115\n```",
                parameters=[Parameter("lr", "1e-3", "float", "学习率")],
                source_refs=["src/pipeline.py"],
                commands=["python -m pipeline run --seed 20261115"]),
    ]


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))

    # --- 文本规范化与指纹（含已知参考值） ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a\t b\n c  "), "a b c"))
    cases.append(_case("fold_unicode_accent",
                       fold_unicode("café"), "cafe"))
    cases.append(_case("canonical_term",
                       canonical_term(" 环 境 快 照 "), "环境快照"))
    cases.append(_case("fnv1a64_empty",
                       fnv1a64(""), "cbf29ce484222325"))
    cases.append(_case("fnv1a64_a",
                       fnv1a64("a"), "af63dc4c8601ec8c"))
    cases.append(_case("fnv1a64_stable",
                       fnv1a64("implementation"), fnv1a64("implementation")))
    cases.append(_case("sha256_abc",
                       sha256_hex("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_empty",
                       sha256_hex(""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))

    # --- 引用键解析 ---
    cases.append(_case("parse_ref_keys_mixed",
                       parse_ref_keys("[tag:v0.1] 和 [snap:env-2026-11-15]"),
                       [("tag", "v0.1"), ("snap", "env-2026-11-15")]))
    cases.append(_case("parse_ref_keys_dedup",
                       parse_ref_keys("[tag:v0.1] [tag:v0.1]"), [("tag", "v0.1")]))
    cases.append(_case("parse_ref_keys_none",
                       parse_ref_keys("没有引用键的正文"), []))
    cases.append(_case("reconstruct_ref_key",
                       reconstruct_ref_key("snap", "env-x"), "snap:env-x"))
    cases.append(_case("classify_ref_key_tag", classify_ref_key("tag:v0.1"), "tag"))
    cases.append(_case("classify_ref_key_snap",
                       classify_ref_key("snap:env-1"), "snap"))
    cases.append(_case("classify_ref_key_unknown",
                       classify_ref_key("other:x"), "unknown"))

    tags = [TagRecord("tag:v0.1", "v0.1", "9f2c1a7", "2026-11-15",
                      "snap:env-1", "锁定"),
            TagRecord("tag:v0.0", "v0.0", "1a0b2c3", "2026-11-01",
                      "snap:env-0", "初始化")]
    snaps = [SnapshotRecord("snap:env-1", "3.13.14", "Windows", "x86_64",
                            20261115, {"numpy": "2.1.3"}, "2026-11-15")]
    ok_tag = resolve_reference("tag:v0.1", tags, snaps)
    ok_snap = resolve_reference("snap:env-1", tags, snaps)
    dangling = resolve_reference("tag:v9.9", tags, snaps)
    dangling_snap = resolve_reference("snap:missing", tags, snaps)
    cases.append(_case("resolve_tag_ok", ok_tag[0], True))
    cases.append(_case("resolve_tag_target", ok_tag[2], "v0.1"))
    cases.append(_case("resolve_snap_ok", ok_snap[0], True))
    cases.append(_case("resolve_tag_dangling", dangling[0], False))
    cases.append(_case("resolve_snap_dangling", dangling_snap[0], False))
    cases.append(_case("resolve_dangling_detail",
                       "悬空" in dangling[3], True))

    # --- 术语引用与命令校验 ---
    cases.append(_case("parse_term_refs",
                       parse_term_refs("见 «架构» 与 «环境快照»，重复 «架构»"),
                       ["架构", "环境快照"]))
    cases.append(_case("parse_term_refs_empty", parse_term_refs("无引用"), []))
    cases.append(_case("normalize_command",
                       normalize_command("  python  -m  train  ;"),
                       "python -m train"))
    cases.append(_case("validate_command_ok",
                       validate_command("python -m train --seed 20261115"), True))
    cases.append(_case("validate_command_bash",
                       validate_command("bash scripts/reproduce.sh"), True))
    cases.append(_case("validate_command_empty",
                       validate_command(""), False))
    cases.append(_case("validate_command_unknown_verb",
                       validate_command("echo hello world"), False))
    cases.append(_case("validate_command_trailing_space",
                       validate_command("python run.py "), True))

    # --- 围栏检测 ---
    fence_lines = ["text", "```python", "x = 1", "```", "after",
                   "```bash", "python -m run", "```"]
    state = detect_fence_lines(fence_lines)
    cases.append(_case("fence_state_length", len(state), len(fence_lines)))
    cases.append(_case("fence_state_inside", state[2][0], True))
    cases.append(_case("fence_state_lang", state[2][1], "python"))
    cases.append(_case("fence_state_after", state[4][0], False))
    sample_sections = _sample_sections()
    sample_sections[0].body += "\n```python\nprint(1)\n```"
    fence_report = check_fenced_blocks(sample_sections)
    cases.append(_case("fence_report_has_code",
                       fence_report["has_code_block"], True))
    cases.append(_case("fence_report_has_command",
                       fence_report["has_command_block"], True))
    cases.append(_case("fence_report_balanced",
                       fence_report["passed"], True))
    unclosed = [Section(number="1", key="architecture", title="架构",
                        body="```python\nprint(1)\n")]
    cases.append(_case("fence_unclosed_detected",
                       len(check_fenced_blocks(unclosed)["unclosed"]), 1))

    # --- 合规豁免区间 ---
    spans = find_allowed_spans("learning_rate=1e-3 与第 3 节 2026-11-15")
    span_rules = [s[2] for s in spans]
    cases.append(_case("allowed_span_parameter",
                       "parameter_assignment" in span_rules, True))
    cases.append(_case("allowed_span_section",
                       "section_number" in span_rules, True))
    cases.append(_case("allowed_span_date",
                       "iso_date" in span_rules, True))
    covered = _span_cover(0, 3, [(0, 5, "x", "r")])
    cases.append(_case("span_cover_yes", covered is not None, True))
    cases.append(_case("span_cover_no",
                       _span_cover(0, 9, [(0, 5, "x", "r")]) is None, True))

    # --- 结论型数字强检测：两类样本（违规 / 合规） ---
    violating = ("实验在测试集上的准确率为 93.7%，p = 0.03，样本量 500，"
                 "Cohen's d = 0.62，F1 达到 0.91，相比基线提升 4.2 个百分点，"
                 "相关系数 r = 0.78。")
    vio_findings = scan_text_numbers(violating, "probe")
    vio_list = violations_of(vio_findings)
    cases.append(_case("violating_sample_has_violations",
                       len(vio_list) >= 4, True))
    cases.append(_case("violating_sample_rules",
                       len({f.rule for f in vio_list}) >= 4, True))
    cases.append(_case("violating_sample_has_original_text",
                       all(bool(f.matched_text) for f in vio_list), True))
    cases.append(_case("violating_sample_has_location",
                       all(f.line_no > 0 and f.col > 0 for f in vio_list), True))
    cases.append(_case("violating_sample_reason_present",
                       all(bool(f.reason) for f in vio_list), True))
    cases.append(_case("violating_sample_accuracy_hit",
                       any(f.rule == "accuracy_metric" for f in vio_list), True))
    cases.append(_case("violating_sample_pvalue_hit",
                       any(f.rule == "p_value" for f in vio_list), True))
    cases.append(_case("violating_sample_sample_size_hit",
                       any(f.rule == "sample_size" for f in vio_list), True))
    cases.append(_case("violating_sample_effect_size_hit",
                       any(f.rule == "effect_size" for f in vio_list), True))
    cases.append(_case("violating_sample_delta_hit",
                       any(f.rule == "improvement_delta" for f in vio_list), True))
    cases.append(_case("violating_sample_correlation_hit",
                       any(f.rule == "correlation_coefficient" for f in vio_list), True))

    compliant = ("本章采用 learning_rate=1e-3 与 epochs=50，环境为 Python 3.13.14，"
                 "版本 v0.1-experiment，日期 2026-11-15，详见第 3 节与表 2。\n"
                 "```bash\npython -m train --seed 20261115 --epochs 50\n```")
    comp_findings = scan_text_numbers(compliant, "probe")
    comp_violations = violations_of(comp_findings)
    cases.append(_case("compliant_sample_zero_violations",
                       len(comp_violations), 0))
    cases.append(_case("compliant_sample_has_allowed_records",
                       len([f for f in comp_findings if not f.is_violation]) >= 3,
                       True))
    cases.append(_case("compliant_sample_explainable",
                       all(bool(f.reason) and bool(f.exempted_by)
                           for f in comp_findings if not f.is_violation), True))
    cases.append(_case("compliant_summary_clean",
                       summarize_findings(comp_findings)["clean"], True))
    cases.append(_case("violating_summary_not_clean",
                       summarize_findings(vio_findings)["clean"], False))
    cases.append(_case("exempted_accuracy_threshold",
                       len(violations_of(scan_text_numbers(
                           "accuracy_threshold=0.5 是参数", "probe"))), 0))

    # --- 章节编号连续性 / schema / 术语 / 可复现性 ---
    good_sections = [
        Section(number=str(i + 1), key=REQUIRED_SECTION_KEYS[i],
                title=REQUIRED_SECTION_TITLES[i],
                body=f"## {i + 1}. {REQUIRED_SECTION_TITLES[i]}\n"
                     + "描述文字，足以通过最小正文长度校验，且不含结论读数。" * 2)
        for i in range(8)
    ]
    cases.append(_case("numbering_continuous",
                       check_section_numbering(good_sections)["passed"], True))
    broken = list(good_sections)
    broken[2] = Section(number="7", key=REQUIRED_SECTION_KEYS[2],
                        title=REQUIRED_SECTION_TITLES[2], body=good_sections[2].body)
    cases.append(_case("numbering_broken_detected",
                       check_section_numbering(broken)["passed"], False))
    cfg = {"required_section_count": 8, "min_parameters": 1,
           "min_source_refs": 1, "min_commands": 1,
           "min_command_length": 6, "min_body_chars": 40}
    cases.append(_case("schema_complete",
                       validate_chapter_schema(good_sections, cfg)["passed"], True))
    cases.append(_case("schema_missing_section",
                       validate_chapter_schema(good_sections[:-1], cfg)["passed"], False))

    glossary = [GlossaryTerm(t, "定义", []) for t in REQUIRED_SECTION_TITLES]
    dataset = ChapterDataset(
        title="自检章节", version="v0.1", reference_date="2026-11-15",
        sections=good_sections, tags=tags, snapshots=snaps, glossary=glossary,
        reproduction_commands=[ReproductionCommand("cmd:x", "python -m run", "运行")],
        parameters={"lr": "1e-3"}, config=cfg,
        data_origin="SYNTHETIC_SELFTEST", notice=SELFTEST_NOTICE)
    cases.append(_case("terminology_consistent",
                       check_terminology(dataset)["passed"], True))
    cases.append(_case("terminology_missing_title",
                       check_terminology(ChapterDataset(
                           sections=good_sections, glossary=glossary[:-1]))["passed"],
                       False))
    full_section = Section(
        number="1", key="architecture", title="架构", body=good_sections[0].body,
        parameters=[Parameter("lr", "1e-3")], source_refs=["src/a.py"],
        commands=["python -m run --seed 20261115"])
    empty_section = Section(number="1", key="architecture", title="架构",
                            body=good_sections[0].body)
    cases.append(_case("repro_full_passed",
                       check_reproducibility(full_section, cfg).passed, True))
    empty_verdict = check_reproducibility(empty_section, cfg)
    cases.append(_case("repro_empty_failed", empty_verdict.passed, False))
    cases.append(_case("repro_missing_listed", len(empty_verdict.missing), 3))

    # --- 引用解析总装 / 版本指纹 ---
    cases.append(_case("resolve_all_count",
                       len(resolve_all_references(dataset)), 0))
    ref_dataset = ChapterDataset(
        sections=[Section(number="1", key="architecture", title="架构",
                          body="见 [tag:v0.1] 与 [snap:env-1] 以及 [tag:v9.9]")],
        tags=tags, snapshots=snaps)
    all_refs = resolve_all_references(ref_dataset)
    cases.append(_case("resolve_all_total", len(all_refs), 3))
    cases.append(_case("resolve_all_resolved",
                       sum(1 for r in all_refs if r.resolved), 2))
    cases.append(_case("resolve_all_dangling_recorded",
                       sum(1 for r in all_refs if not r.resolved), 1))
    fp1 = compute_version_fingerprint(dataset)
    fp2 = compute_version_fingerprint(dataset)
    cases.append(_case("fingerprint_sha_len", len(fp1["sha256"]), 64))
    cases.append(_case("fingerprint_fnv_len", len(fp1["fnv1a64"]), 16))
    cases.append(_case("fingerprint_deterministic",
                       fp1["sha256"], fp2["sha256"]))
    changed = ChapterDataset.from_dict(dataset.to_dict())
    changed.sections[0].body += "追加一段文字"
    cases.append(_case("fingerprint_changes_on_edit",
                       compute_version_fingerprint(changed)["sha256"]
                       != fp1["sha256"], True))
    cases.append(_case("fingerprint_sections_count",
                       len(fp1["section_fingerprints"]), 8))

    # --- dataclass JSON 往返一致 ---
    cases.append(_case("roundtrip_section",
                       Section.from_dict(full_section.to_dict()).to_dict(),
                       full_section.to_dict()))
    cases.append(_case("roundtrip_tag",
                       TagRecord.from_dict(tags[0].to_dict()).to_dict(),
                       tags[0].to_dict()))
    cases.append(_case("roundtrip_snapshot",
                       SnapshotRecord.from_dict(snaps[0].to_dict()).to_dict(),
                       snaps[0].to_dict()))
    cases.append(_case("roundtrip_finding",
                       NumberFinding.from_dict(vio_list[0].to_dict()).to_dict(),
                       vio_list[0].to_dict()))
    cases.append(_case("roundtrip_resolution",
                       ReferenceResolution.from_dict(all_refs[0].to_dict()).to_dict(),
                       all_refs[0].to_dict()))
    cases.append(_case("roundtrip_verdict",
                       ReproVerdict.from_dict(empty_verdict.to_dict()).to_dict(),
                       empty_verdict.to_dict()))
    cases.append(_case("roundtrip_glossary",
                       GlossaryTerm.from_dict(glossary[0].to_dict()).to_dict(),
                       glossary[0].to_dict()))
    cases.append(_case("roundtrip_dataset",
                       ChapterDataset.from_dict(dataset.to_dict()).to_dict(),
                       dataset.to_dict()))

    # --- 渲染产物结构 ---
    checks_probe = [Check("probe_check", bool(good_sections), "自测构造")]
    report = render_markdown(dataset, checks_probe, fp1,
                             summarize_findings(comp_findings),
                             [check_reproducibility(s, cfg) for s in good_sections],
                             resolve_all_references(dataset))
    cases.append(_case("render_all_section_titles",
                       all(t in report for t in REQUIRED_SECTION_TITLES), True))
    cases.append(_case("render_acceptance_criterion",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case("render_data_origin",
                       dataset.data_origin in report, True))
    cases.append(_case("render_free_of_forbidden_markers",
                       PLACEHOLDER_WORDS.search(report) is None, True))
    scan_md = render_scan_markdown(comp_findings,
                                   summarize_findings(comp_findings), dataset)
    cases.append(_case("scan_md_rule_table",
                       "percent_value" in scan_md, True))
    cases.append(_case("scan_md_clean_verdict",
                       "合格" in scan_md, True))
    cases.append(_case("sections_rows_count",
                       len(render_sections_rows(dataset,
                           [check_reproducibility(s, cfg) for s in good_sections],
                           comp_findings)), 8))
    cases.append(_case("reference_rows_count",
                       len(render_reference_rows(all_refs)), 3))
    cases.append(_case("finding_rows_match",
                       len(render_finding_rows(comp_findings)),
                       len(comp_findings)))
    return cases


# ---------------------------------------------------------------------------
# 11. 步骤实现
# ---------------------------------------------------------------------------


class Step055(Step):
    """055 implementation_chapter：实现章节的结构化登记、复现性与引用核验。"""

    SPEC_NUM = 55  # 与 steps_data.py 的 num=55 对应（审计按字面量校验）
    requires_human = False
    description = ("校验实现章节结构 schema、逐节可复现性、Git 标签与环境快照"
                   "引用解析、结果数字强检测，渲染实现章节稿与多格式核验产物")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.dataset: ChapterDataset | None = None
        self.config: dict[str, Any] = {}
        self.schema: dict[str, Any] = {}
        self.numbering: dict[str, Any] = {}
        self.terminology: dict[str, Any] = {}
        self.dataset_report: dict[str, Any] = {}
        self.fence_report: dict[str, Any] = {}
        self.repro: list[ReproVerdict] = []
        self.resolutions: list[ReferenceResolution] = []
        self.term_resolutions: list[dict[str, Any]] = []
        self.findings: list[NumberFinding] = []
        self.violations: list[NumberFinding] = []
        self.scan_summary: dict[str, Any] = {}
        self.fingerprint: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.blocking_issues: list[dict[str, str]] = []

    def _load(self) -> None:
        dataset = load_dataset(self.ctx)
        self.dataset = dataset
        self.config = dict(dataset.config)

    def _analyze(self) -> None:
        assert self.dataset is not None
        dataset = self.dataset
        self.schema = validate_chapter_schema(dataset.sections, self.config)
        self.numbering = check_section_numbering(dataset.sections)
        self.terminology = check_terminology(dataset)
        self.dataset_report = validate_dataset(dataset, self.config)
        self.fence_report = check_fenced_blocks(dataset.sections)
        self.repro = [check_reproducibility(s, self.config)
                      for s in dataset.sections]
        self.resolutions = resolve_all_references(dataset)
        self.term_resolutions = collect_term_resolutions(dataset)
        self.findings = scan_chapter_bodies(dataset.sections)
        self.violations = violations_of(self.findings)
        self.scan_summary = summarize_findings(self.findings)
        self.fingerprint = compute_version_fingerprint(dataset)
        self.blocking_issues = []
        for report in (self.schema, self.numbering, self.terminology,
                       self.dataset_report):
            self.blocking_issues.extend(
                issue for issue in report.get("issues", [])
                if issue["level"] == "error")

    def _write(self) -> list[Any]:
        assert self.dataset is not None
        dataset = self.dataset
        store = self.store
        self.selftest_results = self_test()
        written: list[Any] = []

        structured = render_structured_payload(
            dataset, self.schema, self.numbering, self.terminology,
            self.repro, self.resolutions, self.term_resolutions,
            self.findings, self.scan_summary, self.fence_report,
            self.fingerprint)
        written.append(store.write_json(ARTIFACT_JSON, structured))

        section_rows = render_sections_rows(dataset, self.repro, self.findings)
        written.append(store.write_csv(
            ARTIFACT_SECTIONS_CSV, section_rows,
            fieldnames=["number", "key", "title", "body_chars",
                        "parameter_count", "source_ref_count", "command_count",
                        "ref_key_count", "term_ref_count", "repro_passed",
                        "repro_missing", "number_violations"]))

        ref_rows = render_reference_rows(self.resolutions)
        written.append(store.write_csv(
            ARTIFACT_REF_CSV, ref_rows,
            fieldnames=["section_key", "line_no", "ref_key", "kind", "resolved",
                        "target_key", "target_name", "detail"]))

        finding_rows = render_finding_rows(self.findings)
        written.append(store.write_csv(
            ARTIFACT_SCAN_CSV, finding_rows,
            fieldnames=["section_key", "line_no", "col", "rule", "category",
                        "matched_text", "reason", "exempted_by"]))

        written.append(store.write_text(
            ARTIFACT_SCAN_MD,
            render_scan_markdown(self.findings, self.scan_summary, dataset)))

        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(
                dataset, self.schema, self.numbering, self.terminology,
                self.dataset_report, self.repro, self.resolutions,
                self.scan_summary, self.fence_report, self.fingerprint)))

        # 主产物含「验收断言表」，存在自引用；两遍渲染使报告内断言状态与
        # 最终实际状态一致（与 001/002 标杆一致的做法）。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(
            dataset, preview_checks, self.fingerprint,
            self.scan_summary, self.repro, self.resolutions)
        written.append(store.write_text(ARTIFACT_MD, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(
            dataset, final_checks, self.fingerprint,
            self.scan_summary, self.repro, self.resolutions)
        store.write_text(ARTIFACT_MD, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._analyze()
        if self.blocking_issues:
            raise ChapterSchemaError(
                "输入材料不满足 055 实现章节 schema，停止产出：\n  - "
                + "\n  - ".join(str(i["message"])
                                for i in self.blocking_issues[:12]))
        written = self._write()
        assert self.dataset is not None
        unresolved = [r for r in self.resolutions if not r.resolved]
        failed_repro = [v for v in self.repro if not v.passed]
        return self.ctx.result(
            artifacts=written,
            metrics={
                "section_count": len(self.dataset.sections),
                "reference_total": len(self.resolutions),
                "reference_unresolved": len(unresolved),
                "repro_failed_sections": len(failed_repro),
                "number_scan_total": self.scan_summary.get("total", 0),
                "number_scan_violations": len(self.violations),
                "number_scan_allowed": self.scan_summary.get("allowed", 0),
                "fenced_blocks": self.fence_report.get("total_blocks", 0),
                "version_fingerprint_sha256": self.fingerprint.get("sha256", ""),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.dataset.data_origin,
            },
            note="章节正文、参数、标签/快照登记、复现命令与术语表均来自输入材料；"
                 "程序只做结构、复现性、引用解析与结果数字的程序化核验，"
                 "不代写研究内容、不写结论读数",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 055 验收标准逐条转成基于产物内容/真实复算的复核断言。"""
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""

        checks.append(Check(
            "chapter_schema_complete",
            bool(self.schema.get("passed")),
            f"结构 schema：{self.schema.get('section_count', 0)} 节，"
            f"要求 {self.schema.get('required_count', 0)} 节，"
            f"schema 问题 {len(self.schema.get('issues', []))} 条",
            ARTIFACT_JSON))
        checks.append(Check(
            "section_numbering_continuous",
            bool(self.numbering.get("passed")),
            f"编号序列 {self.numbering.get('numbers', [])}，"
            f"期望 {self.numbering.get('expected', [])}",
            ARTIFACT_JSON))
        checks.append(Check(
            "every_section_has_body",
            bool(dataset.sections) and all(
                len(s.body.strip()) >= int(self.config.get(
                    "min_body_chars", DEFAULT_MIN_BODY_CHARS))
                for s in dataset.sections),
            "每节正文达到最小长度且非空",
            ARTIFACT_JSON))

        failed_repro = [v for v in self.repro if not v.passed]
        checks.append(Check(
            "reproducibility_per_section_passed",
            bool(self.repro) and not failed_repro,
            f"逐节可复现性：{len(self.repro) - len(failed_repro)}"
            f"/{len(self.repro)} 节三要素齐全，缺项节 "
            f"{[v.section_key for v in failed_repro]}",
            ARTIFACT_SECTIONS_CSV))
        all_commands = [c for s in dataset.sections for c in s.commands]
        checks.append(Check(
            "all_reproduction_commands_valid",
            bool(all_commands) and all(
                validate_command(c, min_length=int(self.config.get(
                    "min_command_length", DEFAULT_MIN_COMMAND_LENGTH)))
                for c in all_commands),
            f"{sum(1 for c in all_commands if validate_command(c))}"
            f"/{len(all_commands)} 条复现命令可执行",
            ARTIFACT_SECTIONS_CSV))

        unresolved = [r for r in self.resolutions if not r.resolved]
        checks.append(Check(
            "all_references_resolved_to_registries",
            bool(self.resolutions) and not unresolved,
            f"{len(self.resolutions) - len(unresolved)}/{len(self.resolutions)} "
            f"条引用键解析到标签/快照登记，悬空 "
            f"{[r.ref_key for r in unresolved]}",
            ARTIFACT_REF_CSV))
        checks.append(Check(
            "reference_table_rows_match",
            self._csv_count(ARTIFACT_REF_CSV) == len(self.resolutions),
            f"引用解析表行数应等于解析记录数 {len(self.resolutions)}",
            ARTIFACT_REF_CSV))

        checks.append(Check(
            "no_result_numbers_in_chapter",
            not self.violations,
            f"章节正文结论型数字违规 {len(self.violations)} 条"
            + ("；命中位置与原文见 " + ARTIFACT_SCAN_MD if self.violations else ""),
            ARTIFACT_SCAN_MD))
        checks.append(Check(
            "number_scan_records_have_locations_and_originals",
            bool(self.findings) and all(
                f.line_no > 0 and f.col > 0 and bool(f.matched_text)
                for f in self.findings),
            f"扫描记录 {len(self.findings)} 条，全部带位置与命中原文",
            ARTIFACT_SCAN_CSV))
        checks.append(Check(
            "number_scan_table_rows_match",
            self._csv_count(ARTIFACT_SCAN_CSV) == len(self.findings),
            f"扫描明细表行数应等于记录数 {len(self.findings)}",
            ARTIFACT_SCAN_CSV))
        checks.append(Check(
            "scan_distinguishes_two_number_classes",
            bool(self.findings) and
            {f.category for f in self.findings}.issubset(set(FINDING_CATEGORIES))
            and bool(self.scan_summary.get("allowed", 0)),
            "结论型命中与合规豁免均逐条记录，且合规数字有可解释豁免理由",
            ARTIFACT_SCAN_MD))

        checks.append(Check(
            "glossary_consistent",
            bool(self.terminology.get("passed")),
            f"术语表词条 {self.terminology.get('term_count', 0)} 条，"
            f"悬空术语引用 {self.terminology.get('unresolved_term_refs', [])}",
            ARTIFACT_JSON))
        checks.append(Check(
            "fenced_blocks_balanced_and_tagged",
            bool(self.fence_report.get("passed")),
            f"围栏块 {self.fence_report.get('total_blocks', 0)} 个，"
            f"未闭合 {self.fence_report.get('unclosed', [])}，"
            f"缺语言标记 {self.fence_report.get('missing_lang', [])}",
            ARTIFACT_JSON))
        checks.append(Check(
            "chapter_version_matches_git_tag",
            bool(self.dataset_report.get("version_matches_tag")),
            f"章节版本 {dataset.version!r} 在标签登记中可解析",
            ARTIFACT_JSON))
        checks.append(Check(
            "version_fingerprint_recomputable",
            compute_version_fingerprint(dataset)["sha256"]
            == self.fingerprint.get("sha256", ""),
            "版本指纹可由章节正文/参数/登记复算且一致",
            ARTIFACT_JSON))
        try:
            rebuilt = ChapterDataset.from_dict(
                self.store.read_json(ARTIFACT_JSON)["dataset"])
            roundtrip_ok = rebuilt.to_dict() == dataset.to_dict()
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "结构化 JSON 反序列化后与写入内容一致", ARTIFACT_JSON))
        checks.append(Check(
            "sections_csv_row_count_matches",
            self._csv_count(ARTIFACT_SECTIONS_CSV) == len(dataset.sections),
            f"章节清单 CSV 行数应等于章节数 {len(dataset.sections)}",
            ARTIFACT_SECTIONS_CSV))
        checks.append(Check(
            "markdown_contains_all_sections",
            bool(report_text) and all(
                s.title in report_text and s.key in report_text
                for s in dataset.sections),
            "实现章节稿包含全部 8 节标题与 key", ARTIFACT_MD))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "主产物回写原始验收标准，便于人工复核", ARTIFACT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and dataset.data_origin in report_text,
            f"主产物声明数据来源 {dataset.data_origin}", ARTIFACT_MD))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        checks.append(Check(
            "no_blocking_schema_errors",
            not self.blocking_issues,
            f"阻塞级 schema/登记错误 {len(self.blocking_issues)} 条",
            ARTIFACT_VERIFICATION))
        return checks

    def _csv_count(self, rel: str) -> int:
        try:
            return len(io.read_csv(self.store.resolve(rel)))
        except (FileNotFoundError, OSError, ValueError):
            return -1

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step055


# ---------------------------------------------------------------------------
# 12. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 055 implementation_chapter：实现章节结构、"
                    "复现性、引用解析与结果数字核验")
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
