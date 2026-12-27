# -*- coding: utf-8 -*-
"""步骤 006/100 · research_question（一句可证伪、有边界的研究问题）。

规格（唯一真实来源：项目根 steps_data.py 的 num=6 条目，本模块不复制假规格）：
    职责  : 收窄成一句可证伪、有边界的研究问题
    输入  : 005 gap 清单
    输出  : 唯一主问题陈述（PICO/变量形式）
    产物  : outputs/006_research_question.md
    验收  : 问题含人群/对象、干预或现象、结局三要素；可证伪；边界明确不含无限外推

本模块做的是一件真实、有限、可验证的软件工作：**把"一句主问题 + PICO 要素 +
变量 + 边界声明 + 上游 gap 对应 + 版本历史"变成可解析、可标注、可判定、
可追溯、带程序化验收的结构化研究问题记录**。问题文本、PICO、变量、边界、
版本历史都来自录入材料，程序只做解析、检查、计算与渲染，不替研究者写问题。

它明确不做、也绝不伪装做的事：
    * 不代替研究者拟定研究问题。question_text、pico、variables、boundaries、
      versions 必须来自 ``selftest_inputs/006_input.json``（自检）或
      ``inputs/006_input.json``（真实），缺输入即由框架抛 EvidenceError 阻塞。
    * 不把"含可测量词"说成"结局已被实测"，也不把"分类/检查通过"说成
      "问题已被实证检验"。可证伪性是文本结构与要素层面的可复算判定。
    * 不把上游 gap 缺失当作失败；真实读取 005 产物（可选）并与输入自带的
      gap 目录交叉，如实记录使用了哪个来源。
    * 不把合成自检材料冒充真实科研证据。自检模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明。

真实实现的算法（全部在本文件内联，仅用标准库）：
    * PICO / 变量要素解析与标注：结构化要素优先、缺失时按规则从文本抽取，
      并在问题原文中标注每个要素的字符跨度；
    * 可证伪性检查：可测量结局信号、可比较条件、疑问/对照结构、三要素齐备、
      无无限外推，多条件加权评分；
    * 边界词与无限外推检测：边界限定词命中、外推绝对化词命中、边界明确度；
    * 与上游 gap 的对应校验：合并输入 gap 目录与可选 005 产物，按 id 存在性
      与问题同 gap 陈述的词元重合给出对齐判定；
    * 问题版本化：版本链构造、父版本指针、逐版本内容哈希、词元级变更 diff；
    * 多格式渲染：主产物 Markdown、结构化 JSON、PICO/变量 CSV、版本 JSONL、
      指标/核验/自测记录。

可独立运行：
    python 006_research_question/s006_research_question.py --self-test
    python 006_research_question/s006_research_question.py --list-tests
    python 006_research_question/s006_research_question.py --selftest
    python -m research_agent run 006 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（006_research_question/），不是 Python 包。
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
# 0. 常量与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 6
SLUG = "research_question"

ARTIFACT_MD = "006_research_question.md"
ARTIFACT_JSON = "006_question.json"
ARTIFACT_PICO_CSV = "006_pico_rows.csv"
ARTIFACT_VERSION_JSONL = "006_versions.jsonl"
ARTIFACT_METRICS_JSON = "006_metrics.json"
ARTIFACT_VERIFICATION = "006_verification.json"
ARTIFACT_SELFTEST = "006_self_test.json"

INPUT_NAME = "006_input"
UPSTREAM_STEP = 5

# PICO 要素角色与变量角色。
PICO_ROLES: tuple[str, ...] = ("population", "intervention", "comparator", "outcome")
REQUIRED_PICO_ROLES: tuple[str, ...] = ("population", "intervention", "outcome")
VARIABLE_ROLES = frozenset({"independent", "dependent", "control", "covariate"})
PICO_LABELS = {
    "population": "人群/对象",
    "intervention": "干预或现象",
    "comparator": "对照/比较条件",
    "outcome": "结局",
}

# 可测量结局信号词（指标/量纲/可数线索）。
MEASURABLE_OUTCOME_TERMS: tuple[str, ...] = (
    "率", "量", "分", "分数", "准确率", "错误率", "次数", "时间", "比例",
    "百分比", "数量", "浓度", "评分", "指标", "均值", "方差", "频率",
    "召回", "精度", "相关性", "单位", "计数", "距离", "误差", "耗时",
    "占比", "发生率", "一致率", "覆盖率", "得分", "F1", "AUC",
)
OUTCOME_UNIT_RE = re.compile(r"\d|%|／|/|分|率|量|次|秒|毫秒|小时|天")

# 可比较条件信号词（对照/比较/差异/疑问式可检验结构）。
COMPARISON_TERMS: tuple[str, ...] = (
    "相较于", "相比", "相对于", "对照", "对比", "比较", "versus", "vs",
    "是否", "能否", "会不会", "差异", "高于", "低于", "改变", "影响",
    "提升", "降低", "不同", "有无", "组间", "是否显著", "优于", "劣于",
    "与", "之间", "前后", "干预前后",
)
INTERROGATIVE_TERMS: tuple[str, ...] = (
    "?", "？", "是否", "能否", "会不会", "何以", "如何", "有无", "多大",
    "是否显著", "是否存在", "是否改变",
)

# 边界限定词（时间/范围/领域/任务/人群/语料层面的收窄线索）。
BOUNDARY_TERMS: tuple[str, ...] = (
    "在", "中", "年", "至", "期间", "范围内", "针对", "限于", "截至",
    "以", "为对象", "场景", "任务", "领域", "语料", "数据集", "特定",
    "限定", "阶段", "条件下", "子群", "样本", "英文", "中文", "范围",
)
YEAR_RE = re.compile(r"(19|20)\d{2}")

# 无限外推（绝对化）词：主问题一旦命中即判为边界不合格。
OVERREACH_TERMS: tuple[str, ...] = (
    "所有", "任何", "一切", "普遍", "永远", "总是", "全部", "任意",
    "无条件", "必然", "绝对", "广泛适用", "普适", "无一例外", "放之四海",
    "所有场景", "任意领域", "一切情况", "始终", "总是成立", "毫无疑问",
    "完全通用", "不限", "任何条件下",
)

# 方法学阈值：均可通过 ctx.config_value(key, default) 覆盖。
DEFAULT_MIN_QUESTION_CHARS = 10
DEFAULT_MIN_BOUNDARY_HITS = 2
DEFAULT_MIN_GAP_OVERLAP = 0.0
DEFAULT_MIN_VERSIONS = 2
DEFAULT_FALSIFIABILITY_THRESHOLD = 0.5

# 可证伪性评分权重（公开、可复算，总和 1.0）。
FALSIFIABILITY_WEIGHTS = {
    "measurable": 0.25,
    "comparable": 0.25,
    "interrogative": 0.15,
    "three_elements": 0.20,
    "overreach_free": 0.15,
}
# 边界明确度评分权重。
BOUNDARY_WEIGHTS = {
    "has_boundary": 0.55,
    "declared_scopes": 0.20,
    "overreach_free": 0.25,
}

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
PUNCTUATION_TABLE = str.maketrans({c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})
CJK_RANGE = re.compile(r"[\u4e00-\u9fff]")
STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this", "that",
    "的", "与", "和", "及", "在", "对", "中", "基于", "一个", "其", "了",
})


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class QuestionSchemaError(ValueError):
    """主问题或其结构化记录不符合 schema。"""


class PICOParseError(ValueError):
    """PICO 要素解析失败。"""


class FalsifiabilityError(ValueError):
    """可证伪性评估输入不合法。"""


class BoundaryError(ValueError):
    """边界/外推检测输入不合法。"""


class GapAlignmentError(ValueError):
    """上游 gap 对应校验输入不合法。"""


class VersionError(ValueError):
    """问题版本链构造不合法。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过（仅用于 CLI 汇总提示）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class PICOElements:
    """PICO 四要素、变量表与在问题原文中的字符跨度标注。"""

    population: str = ""
    intervention: str = ""
    comparator: str = ""
    outcome: str = ""
    variables: list[dict[str, Any]] = field(default_factory=list)
    spans: list[dict[str, Any]] = field(default_factory=list)
    source: str = "structured"

    def to_dict(self) -> dict[str, Any]:
        return {
            "population": self.population,
            "intervention": self.intervention,
            "comparator": self.comparator,
            "outcome": self.outcome,
            "variables": [dict(v) for v in self.variables],
            "spans": [dict(s) for s in self.spans],
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PICOElements":
        return cls(
            population=str(payload.get("population", "")),
            intervention=str(payload.get("intervention", "")),
            comparator=str(payload.get("comparator", "")),
            outcome=str(payload.get("outcome", "")),
            variables=[dict(v) for v in payload.get("variables", [])],
            spans=[dict(s) for s in payload.get("spans", [])],
            source=str(payload.get("source", "structured")),
        )

    def value_of(self, role: str) -> str:
        return str(getattr(self, role, ""))

    @property
    def required_present(self) -> bool:
        return all(bool(self.value_of(role).strip())
                   for role in REQUIRED_PICO_ROLES)


@dataclass
class FalsifiabilityAssessment:
    """可证伪性评估：可测量结局、可比较条件、疑问结构、三要素、无外推。"""

    measurable_outcome: bool = False
    outcome_signals: list[str] = field(default_factory=list)
    comparable_condition: bool = False
    comparison_signals: list[str] = field(default_factory=list)
    interrogative: bool = False
    three_elements: bool = False
    overreach_free: bool = False
    falsifiable: bool = False
    score: float = 0.0
    blockers: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "measurable_outcome": bool(self.measurable_outcome),
            "outcome_signals": list(self.outcome_signals),
            "comparable_condition": bool(self.comparable_condition),
            "comparison_signals": list(self.comparison_signals),
            "interrogative": bool(self.interrogative),
            "three_elements": bool(self.three_elements),
            "overreach_free": bool(self.overreach_free),
            "falsifiable": bool(self.falsifiable),
            "score": round(float(self.score), 6),
            "blockers": list(self.blockers),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FalsifiabilityAssessment":
        return cls(
            measurable_outcome=bool(payload.get("measurable_outcome", False)),
            outcome_signals=[str(x) for x in payload.get("outcome_signals", [])],
            comparable_condition=bool(payload.get("comparable_condition", False)),
            comparison_signals=[str(x) for x in payload.get("comparison_signals", [])],
            interrogative=bool(payload.get("interrogative", False)),
            three_elements=bool(payload.get("three_elements", False)),
            overreach_free=bool(payload.get("overreach_free", False)),
            falsifiable=bool(payload.get("falsifiable", False)),
            score=float(payload.get("score", 0.0) or 0.0),
            blockers=[str(x) for x in payload.get("blockers", [])],
        )


@dataclass
class BoundaryAssessment:
    """边界明确度评估：限定词命中、外推词命中、声明的范围维度。"""

    boundary_hits: list[str] = field(default_factory=list)
    overreach_hits: list[str] = field(default_factory=list)
    has_boundary: bool = False
    overreach_free: bool = False
    declared_scopes: dict[str, str] = field(default_factory=dict)
    score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "boundary_hits": list(self.boundary_hits),
            "overreach_hits": list(self.overreach_hits),
            "has_boundary": bool(self.has_boundary),
            "overreach_free": bool(self.overreach_free),
            "declared_scopes": dict(self.declared_scopes),
            "score": round(float(self.score), 6),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BoundaryAssessment":
        return cls(
            boundary_hits=[str(x) for x in payload.get("boundary_hits", [])],
            overreach_hits=[str(x) for x in payload.get("overreach_hits", [])],
            has_boundary=bool(payload.get("has_boundary", False)),
            overreach_free=bool(payload.get("overreach_free", False)),
            declared_scopes={str(k): str(v)
                             for k, v in dict(payload.get("declared_scopes", {})).items()},
            score=float(payload.get("score", 0.0) or 0.0),
        )


@dataclass
class QuestionVersion:
    """问题的一个版本：父指针、内容哈希与相对父版本的词元变更。"""

    version_id: str = ""
    text: str = ""
    parent_id: str = ""
    created_at: str = ""
    change_note: str = ""
    content_hash: str = ""
    token_diff: list[str] = field(default_factory=list)
    position: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "version_id": self.version_id,
            "text": self.text,
            "parent_id": self.parent_id,
            "created_at": self.created_at,
            "change_note": self.change_note,
            "content_hash": self.content_hash,
            "token_diff": list(self.token_diff),
            "position": int(self.position),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "QuestionVersion":
        return cls(
            version_id=str(payload.get("version_id", "")),
            text=str(payload.get("text", "")),
            parent_id=str(payload.get("parent_id", "")),
            created_at=str(payload.get("created_at", "")),
            change_note=str(payload.get("change_note", "")),
            content_hash=str(payload.get("content_hash", "")),
            token_diff=[str(x) for x in payload.get("token_diff", [])],
            position=int(payload.get("position", 0) or 0),
        )


@dataclass
class GapAlignment:
    """主问题与上游/输入 gap 的对应校验结果。"""

    gap_id: str = ""
    exists: bool = False
    gap_type: str = ""
    statement: str = ""
    overlap: float = 0.0
    aligned: bool = False
    source: str = ""
    catalog_size: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "gap_id": self.gap_id,
            "exists": bool(self.exists),
            "gap_type": self.gap_type,
            "statement": self.statement,
            "overlap": round(float(self.overlap), 6),
            "aligned": bool(self.aligned),
            "source": self.source,
            "catalog_size": int(self.catalog_size),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "GapAlignment":
        return cls(
            gap_id=str(payload.get("gap_id", "")),
            exists=bool(payload.get("exists", False)),
            gap_type=str(payload.get("gap_type", "")),
            statement=str(payload.get("statement", "")),
            overlap=float(payload.get("overlap", 0.0) or 0.0),
            aligned=bool(payload.get("aligned", False)),
            source=str(payload.get("source", "")),
            catalog_size=int(payload.get("catalog_size", 0) or 0),
        )


@dataclass
class ResearchQuestion:
    """顶层容器：问题文本、要素、评估、版本、对应与溯源。"""

    project_title: str = ""
    question_text: str = ""
    target_gap_id: str = ""
    pico: PICOElements = field(default_factory=PICOElements)
    falsifiability: FalsifiabilityAssessment = field(default_factory=FalsifiabilityAssessment)
    boundary: BoundaryAssessment = field(default_factory=BoundaryAssessment)
    gap_alignment: GapAlignment = field(default_factory=GapAlignment)
    versions: list[QuestionVersion] = field(default_factory=list)
    gap_catalog: list[dict[str, Any]] = field(default_factory=list)
    boundaries: dict[str, str] = field(default_factory=dict)
    synthetic: bool = False
    notice: str = ""
    data_origin: str = ""
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "question_text": self.question_text,
            "target_gap_id": self.target_gap_id,
            "pico": self.pico.to_dict(),
            "falsifiability": self.falsifiability.to_dict(),
            "boundary": self.boundary.to_dict(),
            "gap_alignment": self.gap_alignment.to_dict(),
            "versions": [v.to_dict() for v in self.versions],
            "gap_catalog": [dict(g) for g in self.gap_catalog],
            "boundaries": dict(self.boundaries),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
            "data_origin": self.data_origin,
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResearchQuestion":
        return cls(
            project_title=str(payload.get("project_title", "")),
            question_text=str(payload.get("question_text", "")),
            target_gap_id=str(payload.get("target_gap_id", "")),
            pico=PICOElements.from_dict(payload.get("pico", {})),
            falsifiability=FalsifiabilityAssessment.from_dict(
                payload.get("falsifiability", {})),
            boundary=BoundaryAssessment.from_dict(payload.get("boundary", {})),
            gap_alignment=GapAlignment.from_dict(payload.get("gap_alignment", {})),
            versions=[QuestionVersion.from_dict(v)
                      for v in payload.get("versions", [])],
            gap_catalog=[dict(g) for g in payload.get("gap_catalog", [])],
            boundaries={str(k): str(v)
                        for k, v in dict(payload.get("boundaries", {})).items()},
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            data_origin=str(payload.get("data_origin", "")),
            config=dict(payload.get("config", {})),
        )

    @property
    def current_version(self) -> QuestionVersion | None:
        return self.versions[-1] if self.versions else None


# ---------------------------------------------------------------------------
# 3. 文本规范化与相似度/哈希（供词元重叠、版本 diff、指纹复用）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text if text is not None else "").split())


def fold_unicode(text: Any) -> str:
    """NFKD 分解并去掉组合符号。"""
    decomposed = unicodedata.normalize("NFKD", str(text if text is not None else ""))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_text(text: Any) -> str:
    """比较用规范串：Unicode 折叠 -> 小写 -> 标点转空格 -> 折叠空白。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    return " ".join(folded.split())


def tokenize(text: Any) -> list[str]:
    """中英文混合分词：CJK 按字切，拉丁按词切，去停用词。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    tokens: list[str] = []
    buffer: list[str] = []
    for char in folded:
        if CJK_RANGE.match(char):
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
            tokens.append(char)
        elif char.isalnum():
            buffer.append(char)
        else:
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
    if buffer:
        tokens.append("".join(buffer))
    return [t for t in tokens if t and t not in STOPWORDS]


def normalize_title(text: Any) -> str:
    tokens = [t for t in WORD_PATTERN.findall(
        fold_unicode(text).lower().translate(PUNCTUATION_TABLE))
        if t and t not in STOPWORDS]
    return " ".join(sorted(tokens))


def levenshtein(left: Any, right: Any) -> int:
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
    a, b = str(left), str(right)
    if not a and not b:
        return 1.0
    return max(0.0, 1.0 - levenshtein(a, b) / max(len(a), len(b)))


def jaro_similarity(left: Any, right: Any) -> float:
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
    transpositions = sum(1 for x, y in zip(seq1, seq2) if x != y) / 2.0
    return (matches / len1 + matches / len2 +
            (matches - transpositions) / matches) / 3.0


def jaro_winkler(left: Any, right: Any, *, prefix_scale: float = 0.1) -> float:
    jaro = jaro_similarity(left, right)
    prefix = 0
    for x, y in zip(str(left)[:4], str(right)[:4]):
        if x != y:
            break
        prefix += 1
    return jaro + prefix * prefix_scale * (1.0 - jaro)


def token_jaccard(left: Any, right: Any) -> float:
    a, b = set(tokenize(left)), set(tokenize(right))
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def title_fingerprint(text: Any) -> str:
    normalized = normalize_title(text)
    h = 0xCBF29CE484222325
    for byte in normalized.encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def sha256_text(text: Any) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def collect_terms(text: Any, terms: Sequence[str]) -> list[str]:
    """返回文本中命中的信号词（按词表顺序、去重）。"""
    body = normalize_whitespace(text)
    hits: list[str] = []
    for term in terms:
        if term in body and term not in hits:
            hits.append(term)
    return hits


# ---------------------------------------------------------------------------
# 4. PICO / 变量要素解析与标注
# ---------------------------------------------------------------------------


def _extract_by_comparator(question_text: str) -> tuple[str, str, str]:
    """在无结构化 pico 时，按比较词切出「对象/干预/对照」的保守抽取。

    只做确定性的窗口切分，抽不到的字段留空由调用方判定，不臆造内容。
    """
    text = normalize_whitespace(question_text)
    population = ""
    intervention = ""
    comparator = ""
    for marker in ("相较于", "相比", "相对于", "对比", "对照"):
        if marker in text:
            left, _, right = text.partition(marker)
            population = left.strip(" ，,？?。;；")
            tail = right.strip()
            for stop in ("，", ",", "是否", "能否", "会不会"):
                if stop in tail:
                    comparator = tail.split(stop, 1)[0].strip()
                    break
            if not comparator:
                comparator = tail[:12].strip()
            break
    for verb in ("是否会改变", "是否改变", "是否影响", "是否提升", "是否降低"):
        if verb in text:
            intervention = text.split(verb, 1)[0].strip(" ，,")
            break
    return population, intervention, comparator


def extract_pico(structured: Mapping[str, Any] | None,
                 question_text: str,
                 variables: Sequence[Mapping[str, Any]]) -> PICOElements:
    """结构化要素优先；缺失字段按规则从问题文本保守补齐并标注来源。"""
    if structured is None:
        structured = {}
    elif not hasattr(structured, "items"):
        raise PICOParseError("pico 结构化字段必须是对象")
    structured = dict(structured)
    values: dict[str, str] = {}
    for role in PICO_ROLES:
        raw = normalize_whitespace(structured.get(role, ""))
        if raw:
            values[role] = raw
    source = "structured" if len(values) == len(PICO_ROLES) else "structured_with_fallback"
    if any(not values.get(role) for role in REQUIRED_PICO_ROLES):
        source = "structured_with_fallback"
        pop, inter, comp = _extract_by_comparator(question_text)
        for role, fallback in (("population", pop), ("intervention", inter),
                              ("comparator", comp)):
            if not values.get(role) and fallback:
                values[role] = fallback
    if not values.get("outcome"):
        for term in MEASURABLE_OUTCOME_TERMS:
            idx = question_text.rfind(term)
            if idx >= 0:
                start = max(0, idx - 6)
                values["outcome"] = normalize_whitespace(question_text[start:idx + len(term)])
                break
    cleaned_vars: list[dict[str, Any]] = []
    for item in variables:
        cleaned_vars.append({
            "name": normalize_whitespace(item.get("name", "")),
            "role": normalize_whitespace(item.get("role", "")),
            "levels": list(item.get("levels", [])) if isinstance(item.get("levels", []), (list, tuple)) else [],
            "unit": normalize_whitespace(item.get("unit", "")),
            "measure": normalize_whitespace(item.get("measure", "")),
        })
    pico = PICOElements(
        population=values.get("population", ""),
        intervention=values.get("intervention", ""),
        comparator=values.get("comparator", ""),
        outcome=values.get("outcome", ""),
        variables=cleaned_vars,
        source=source,
    )
    pico.spans = annotate_pico_spans(question_text, pico)
    return pico


def annotate_pico_spans(question_text: str, pico: PICOElements) -> list[dict[str, Any]]:
    """在问题原文中标注每个非空要素的字符起止；找不到时 start=-1 如实记录。"""
    spans: list[dict[str, Any]] = []
    for role in PICO_ROLES:
        value = pico.value_of(role)
        if not value:
            continue
        start = question_text.find(value)
        end = start + len(value) if start >= 0 else -1
        spans.append({
            "element": role,
            "label": PICO_LABELS[role],
            "value": value,
            "start": start,
            "end": end,
            "matched": start >= 0,
        })
    return spans


def spans_all_matched(spans: Sequence[Mapping[str, Any]]) -> bool:
    return bool(spans) and all(bool(s.get("matched")) for s in spans)


def pico_completeness(pico: PICOElements) -> dict[str, Any]:
    present = [role for role in PICO_ROLES if pico.value_of(role).strip()]
    return {
        "present_roles": present,
        "present_count": len(present),
        "required_present": pico.required_present,
        "missing_required": [role for role in REQUIRED_PICO_ROLES
                             if not pico.value_of(role).strip()],
    }


# ---------------------------------------------------------------------------
# 5. 可证伪性检查（可测量结局 + 可比较条件 + 疑问结构 + 三要素 + 无外推）
# ---------------------------------------------------------------------------


def detect_measurable_outcome(outcome: Any, question_text: Any) -> tuple[bool, list[str]]:
    """结局可测量：结局字段或问题文本命中指标/量纲信号。"""
    signals = collect_terms(outcome, MEASURABLE_OUTCOME_TERMS)
    for term in collect_terms(question_text, MEASURABLE_OUTCOME_TERMS):
        if term not in signals:
            signals.append(term)
    unit_hit = bool(OUTCOME_UNIT_RE.search(normalize_whitespace(outcome)))
    return (bool(signals) or unit_hit), signals


def detect_comparable_condition(pico: PICOElements,
                                question_text: Any) -> tuple[bool, list[str]]:
    """可比较条件：比较词命中且有对照/比较要素或对照变量。"""
    signals = collect_terms(question_text, COMPARISON_TERMS)
    has_comparator = bool(pico.value_of("comparator").strip())
    has_control_var = any(
        v.get("role") in ("independent", "control") and
        len(v.get("levels", [])) >= 2
        for v in pico.variables
    )
    return (bool(signals) and (has_comparator or has_control_var)), signals


def detect_interrogative(question_text: Any) -> tuple[bool, list[str]]:
    text = normalize_whitespace(question_text)
    hits = [t for t in INTERROGATIVE_TERMS if t in text]
    return bool(hits), hits


def assess_falsifiability(pico: PICOElements, question_text: Any,
                          boundary: BoundaryAssessment,
                          *, threshold: float) -> FalsifiabilityAssessment:
    """多条件加权的可证伪性判定与评分。"""
    measurable, outcome_signals = detect_measurable_outcome(
        pico.value_of("outcome"), question_text)
    comparable, comparison_signals = detect_comparable_condition(pico, question_text)
    interrogative, _interrog_hits = detect_interrogative(question_text)
    three = pico.required_present
    overreach_free = boundary.overreach_free
    conditions = {
        "measurable": measurable,
        "comparable": comparable,
        "interrogative": interrogative,
        "three_elements": three,
        "overreach_free": overreach_free,
    }
    falsifiable = all(conditions.values())
    score = sum(FALSIFIABILITY_WEIGHTS[k] * (1.0 if v else 0.0)
                for k, v in conditions.items())
    if score + 1e-9 < threshold:
        falsifiable = False
    blockers = [k for k, v in conditions.items() if not v]
    return FalsifiabilityAssessment(
        measurable_outcome=measurable,
        outcome_signals=outcome_signals,
        comparable_condition=comparable,
        comparison_signals=comparison_signals,
        interrogative=interrogative,
        three_elements=three,
        overreach_free=overreach_free,
        falsifiable=falsifiable,
        score=round(score, 6),
        blockers=blockers,
    )


# ---------------------------------------------------------------------------
# 6. 边界词与无限外推检测
# ---------------------------------------------------------------------------


def detect_boundary_terms(question_text: Any,
                          declared: Mapping[str, Any]) -> list[str]:
    """边界限定词命中：问题原文 + 声明的各维度范围文本。"""
    body = normalize_whitespace(question_text)
    hits: list[str] = []
    for term in BOUNDARY_TERMS:
        if term in body and term not in hits:
            hits.append(term)
    for value in declared.values():
        piece = normalize_whitespace(value)
        for term in BOUNDARY_TERMS:
            if term in piece and term not in hits:
                hits.append(term)
    if YEAR_RE.search(body):
        tag = "year_literal"
        if tag not in hits:
            hits.append(tag)
    return hits


def detect_overreach_terms(question_text: Any) -> list[str]:
    """无限外推（绝对化）词命中；只看主问题一句，边界声明另作范围补充。"""
    return collect_terms(question_text, OVERREACH_TERMS)


def assess_boundary(question_text: Any,
                    declared: Mapping[str, Any],
                    *, min_hits: int) -> BoundaryAssessment:
    """边界明确度：限定词数量、声明维度、无外推词的加权评分。"""
    boundary_hits = detect_boundary_terms(question_text, declared)
    overreach_hits = detect_overreach_terms(question_text)
    has_boundary = len(boundary_hits) >= min_hits
    overreach_free = not overreach_hits
    scopes = {str(k): normalize_whitespace(v)
              for k, v in dict(declared).items()}
    scope_factor = min(1.0, len(scopes) / 4.0)
    score = (BOUNDARY_WEIGHTS["has_boundary"] * (1.0 if has_boundary else 0.0)
             + BOUNDARY_WEIGHTS["declared_scopes"] * scope_factor
             + BOUNDARY_WEIGHTS["overreach_free"] * (1.0 if overreach_free else 0.0))
    return BoundaryAssessment(
        boundary_hits=boundary_hits,
        overreach_hits=overreach_hits,
        has_boundary=has_boundary,
        overreach_free=overreach_free,
        declared_scopes=scopes,
        score=round(score, 6),
    )


# ---------------------------------------------------------------------------
# 7. 与上游 gap 的对应校验
# ---------------------------------------------------------------------------


def normalize_gap_catalog(entries: Sequence[Mapping[str, Any]],
                          source: str) -> list[dict[str, Any]]:
    """把 gap 条目规范成统一结构（gap_id/type/statement/source）。"""
    catalog: list[dict[str, Any]] = []
    for item in entries:
        catalog.append({
            "gap_id": normalize_whitespace(item.get("gap_id", "")),
            "gap_type": normalize_whitespace(
                item.get("gap_type", item.get("type", ""))),
            "statement": normalize_whitespace(item.get("statement", "")),
            "source": source,
        })
    return catalog


def merge_gap_catalogs(primary: Sequence[Mapping[str, Any]],
                       secondary: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """按 gap_id 合并两份目录；secondary（上游）优先覆盖同 id 条目。"""
    merged: dict[str, dict[str, Any]] = {}
    for item in primary:
        merged[item["gap_id"]] = dict(item)
    for item in secondary:
        merged[item["gap_id"]] = dict(item)
    return [merged[key] for key in sorted(merged)]


def align_with_gap(target_gap_id: str, question_text: str,
                   catalog: Sequence[Mapping[str, Any]],
                   *, min_overlap: float) -> GapAlignment:
    """按 id 存在性与问题/gap 陈述词元重合给出对齐判定。"""
    match = next((g for g in catalog if g.get("gap_id") == target_gap_id), None)
    if match is None:
        return GapAlignment(gap_id=target_gap_id, exists=False,
                            catalog_size=len(catalog), source="none")
    overlap = token_jaccard(question_text, match.get("statement", ""))
    aligned = overlap > min_overlap
    return GapAlignment(
        gap_id=target_gap_id,
        exists=True,
        gap_type=str(match.get("gap_type", "")),
        statement=str(match.get("statement", "")),
        overlap=round(overlap, 6),
        aligned=aligned,
        source=str(match.get("source", "")),
        catalog_size=len(catalog),
    )


def probe_upstream(ctx: Any) -> dict[str, Any]:
    """可选读取 005 gap 清单，补充 gap 目录；缺失/结构不符都不当失败。"""
    record: dict[str, Any] = {"used": False, "entries": [], "note": ""}
    try:
        view = ctx.upstream(UPSTREAM_STEP, optional=True)
    except (ValueError, RuntimeError, OSError) as exc:
        record["note"] = f"upstream_probe_skipped: {type(exc).__name__}"
        return record
    if view is None:
        record["note"] = "upstream_005_absent_optional"
        return record
    try:
        payload = view.json()
        raw = payload.get("gaps", []) if isinstance(payload, dict) else []
        entries = normalize_gap_catalog(raw, "upstream_005")
        record["used"] = True
        record["entries"] = entries
        record["note"] = f"upstream_005_gaps={len(entries)}"
    except (ValueError, OSError, TypeError, AttributeError) as exc:
        record["note"] = f"upstream_005_unparsed: {type(exc).__name__}"
    return record


# ---------------------------------------------------------------------------
# 8. 问题版本化（版本链 / 内容哈希 / 词元级 diff）
# ---------------------------------------------------------------------------


def token_diff(left: Any, right: Any) -> list[str]:
    """相对父版本的词元增删：返回形如 ['+x', '-y'] 的确定性列表。"""
    lc, rc = Counter(tokenize(left)), Counter(tokenize(right))
    added = sorted((rc - lc).elements())
    removed = sorted((lc - rc).elements())
    return [f"+{t}" for t in added] + [f"-{t}" for t in removed]


def version_content_hash(text: Any) -> str:
    return sha256_text(normalize_text(text))


def build_version_chain(raw_versions: Sequence[Mapping[str, Any]],
                        current_text: str,
                        *, current_id: str = "v_current") -> list[QuestionVersion]:
    """构造版本链：历史版本按序连父指针，末尾追加当前主问题版本。"""
    chain: list[QuestionVersion] = []
    previous_text = ""
    previous_id = ""
    for position, item in enumerate(raw_versions, 1):
        text = normalize_whitespace(item.get("text", ""))
        if not text:
            raise VersionError(f"第 {position} 个历史版本 text 为空")
        vid = normalize_whitespace(item.get("version_id", "")) or f"v{position}"
        if any(v.version_id == vid for v in chain):
            raise VersionError(f"版本 id 重复 {vid}")
        chain.append(QuestionVersion(
            version_id=vid,
            text=text,
            parent_id=previous_id,
            created_at=normalize_whitespace(item.get("created_at", "")),
            change_note=normalize_whitespace(item.get("change_note", "")),
            content_hash=version_content_hash(text),
            token_diff=token_diff(previous_text, text) if previous_text else [],
            position=position,
        ))
        previous_text = text
        previous_id = vid
    final_text = normalize_whitespace(current_text)
    if not final_text:
        raise VersionError("当前主问题 text 为空")
    if any(v.version_id == current_id for v in chain):
        raise VersionError(f"当前版本 id 与历史冲突 {current_id}")
    chain.append(QuestionVersion(
        version_id=current_id,
        text=final_text,
        parent_id=previous_id,
        created_at=io.utc_now_iso(),
        change_note="收窄为可证伪、有边界的唯一主问题",
        content_hash=version_content_hash(final_text),
        token_diff=token_diff(previous_text, final_text) if previous_text else [],
        position=len(chain) + 1,
    ))
    return chain


def validate_version_chain(chain: Sequence[QuestionVersion]) -> list[str]:
    """返回版本链结构问题清单（空表示合法）。"""
    problems: list[str] = []
    if len(chain) < 2:
        problems.append("版本数不足 2")
    ids = [v.version_id for v in chain]
    if len(set(ids)) != len(ids):
        problems.append("版本 id 重复")
    hashes = [v.content_hash for v in chain]
    if len(set(hashes)) != len(hashes):
        problems.append("内容哈希重复")
    for position, version in enumerate(chain):
        expected_parent = "" if position == 0 else chain[position - 1].version_id
        if version.parent_id != expected_parent:
            problems.append(f"{version.version_id} 父指针不连续")
        if version.content_hash != version_content_hash(version.text):
            problems.append(f"{version.version_id} 内容哈希不匹配")
        if version.position != position + 1:
            problems.append(f"{version.version_id} 位置序号错误")
    return problems


# ---------------------------------------------------------------------------
# 9. schema 校验与综合评分
# ---------------------------------------------------------------------------


def validate_question(q: ResearchQuestion,
                      *, min_question_chars: int,
                      min_boundary_hits: int,
                      min_versions: int) -> list[dict[str, str]]:
    """把 006 验收标准转成逐条校验；error 级会阻塞产出。"""
    issues: list[dict[str, str]] = []
    if len(q.question_text.strip()) < min_question_chars:
        issues.append({"level": "error", "path": "question_text",
                       "message": f"主问题少于 {min_question_chars} 字符"})
    completeness = pico_completeness(q.pico)
    if not completeness["required_present"]:
        issues.append({"level": "error", "path": "pico",
                       "message": f"缺三要素 {completeness['missing_required']}"})
    if not spans_all_matched(q.pico.spans):
        issues.append({"level": "warning", "path": "pico.spans",
                       "message": "部分 PICO 要素未能在问题原文中定位，已如实标注"})
    if not q.falsifiability.falsifiable:
        issues.append({"level": "error", "path": "falsifiability",
                       "message": f"不可证伪，阻断项 {q.falsifiability.blockers}"})
    if not q.boundary.has_boundary:
        issues.append({"level": "error", "path": "boundary",
                       "message": f"边界限定词不足 {min_boundary_hits} 个"})
    if not q.boundary.overreach_free:
        issues.append({"level": "error", "path": "boundary.overreach",
                       "message": "含无限外推绝对化词，边界不合格"})
    if not q.gap_alignment.exists:
        issues.append({"level": "error", "path": "gap_alignment",
                       "message": f"目标 gap {q.target_gap_id} 不在目录中"})
    elif not q.gap_alignment.aligned:
        issues.append({"level": "error", "path": "gap_alignment",
                       "message": "主问题与 gap 陈述无词元重合，无法确认承接关系"})
    if len(q.versions) < min_versions:
        issues.append({"level": "error", "path": "versions",
                       "message": f"版本数少于 {min_versions}"})
    problems = validate_version_chain(q.versions)
    for problem in problems:
        issues.append({"level": "error", "path": "versions",
                       "message": problem})
    for var in q.pico.variables:
        if var.get("role") and var["role"] not in VARIABLE_ROLES:
            issues.append({"level": "warning", "path": "variables[].role",
                           "message": f"变量角色 {var['role']!r} 未登记"})
    return issues


def question_metrics(q: ResearchQuestion) -> dict[str, Any]:
    completeness = pico_completeness(q.pico)
    return {
        "question_char_length": len(q.question_text),
        "question_token_count": len(tokenize(q.question_text)),
        "pico_present_count": completeness["present_count"],
        "pico_required_present": completeness["required_present"],
        "falsifiability_score": q.falsifiability.score,
        "boundary_score": q.boundary.score,
        "boundary_hit_count": len(q.boundary.boundary_hits),
        "overreach_hit_count": len(q.boundary.overreach_hits),
        "gap_overlap": q.gap_alignment.overlap,
        "version_count": len(q.versions),
        "variable_count": len(q.pico.variables),
    }


# ---------------------------------------------------------------------------
# 10. 输入装载（真实模式缺文件即阻塞）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    return {
        "min_question_chars": int(ctx.config_value(
            "min_question_chars", DEFAULT_MIN_QUESTION_CHARS)),
        "min_boundary_hits": int(ctx.config_value(
            "min_boundary_hits", DEFAULT_MIN_BOUNDARY_HITS)),
        "min_gap_overlap": float(ctx.config_value(
            "min_gap_overlap", DEFAULT_MIN_GAP_OVERLAP)),
        "min_versions": int(ctx.config_value(
            "min_versions", DEFAULT_MIN_VERSIONS)),
        "falsifiability_threshold": float(ctx.config_value(
            "falsifiability_threshold", DEFAULT_FALSIFIABILITY_THRESHOLD)),
    }


def load_payload(ctx: Any, config: Mapping[str, Any],
                 upstream: Mapping[str, Any]) -> ResearchQuestion:
    """装载问题文本、PICO、变量、边界、版本与 gap 目录。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise QuestionSchemaError("006_input.json 顶层必须是对象")
    question_text = normalize_whitespace(payload.get("question_text", ""))
    if not question_text:
        raise QuestionSchemaError("006_input.json 缺 question_text")

    raw_catalog = payload.get("gap_catalog", [])
    if not isinstance(raw_catalog, list):
        raise QuestionSchemaError("gap_catalog 必须是数组")
    primary = normalize_gap_catalog(raw_catalog, "input_catalog")
    secondary = list(upstream.get("entries", []))
    catalog = merge_gap_catalogs(primary, secondary)

    raw_versions = payload.get("versions", [])
    if not isinstance(raw_versions, list):
        raise QuestionSchemaError("versions 必须是数组")

    boundaries = {str(k): normalize_whitespace(v)
                  for k, v in dict(payload.get("boundaries", {})).items()}
    variables = payload.get("variables", [])
    if not isinstance(variables, list):
        raise QuestionSchemaError("variables 必须是数组")

    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return ResearchQuestion(
        project_title=normalize_whitespace(payload.get("project_title", "")),
        question_text=question_text,
        target_gap_id=normalize_whitespace(payload.get("target_gap_id", "")),
        gap_catalog=catalog,
        boundaries=boundaries,
        synthetic=bool(payload.get("synthetic", False)),
        notice=normalize_whitespace(payload.get("notice", "")),
        data_origin=origin,
        config=dict(config),
        versions=[],
        pico=PICOElements(),
    )


# ---------------------------------------------------------------------------
# 11. 产物渲染
# ---------------------------------------------------------------------------


def render_pico_rows(q: ResearchQuestion) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for role in PICO_ROLES:
        value = q.pico.value_of(role)
        span = next((s for s in q.pico.spans if s.get("element") == role), None)
        rows.append({
            "kind": "pico",
            "name": PICO_LABELS[role],
            "role": role,
            "value": value,
            "unit": "",
            "measure": "",
            "start": span.get("start", -1) if span else -1,
            "matched": int(bool(span and span.get("matched"))),
        })
    for var in q.pico.variables:
        rows.append({
            "kind": "variable",
            "name": var.get("name", ""),
            "role": var.get("role", ""),
            "value": " / ".join(str(x) for x in var.get("levels", [])),
            "unit": var.get("unit", ""),
            "measure": var.get("measure", ""),
            "start": -1,
            "matched": 0,
        })
    return rows


def render_version_rows(q: ResearchQuestion) -> list[dict[str, Any]]:
    return [v.to_dict() for v in q.versions]


def render_main_payload(q: ResearchQuestion,
                        issues: Sequence[Mapping[str, str]],
                        version_problems: Sequence[str]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "data_origin": q.data_origin,
        "synthetic": q.synthetic,
        "notice": q.notice,
        "project_title": q.project_title,
        "question_text": q.question_text,
        "target_gap_id": q.target_gap_id,
        "pico": q.pico.to_dict(),
        "pico_completeness": pico_completeness(q.pico),
        "falsifiability": q.falsifiability.to_dict(),
        "boundary": q.boundary.to_dict(),
        "gap_alignment": q.gap_alignment.to_dict(),
        "gap_catalog": [dict(g) for g in q.gap_catalog],
        "boundaries": dict(q.boundaries),
        "versions": [v.to_dict() for v in q.versions],
        "version_problems": list(version_problems),
        "metrics": question_metrics(q),
        "schema_issues": [dict(i) for i in issues],
        "dataset_roundtrip": q.to_dict(),
    }


def render_markdown(q: ResearchQuestion,
                    pico_rows: Sequence[Mapping[str, Any]],
                    version_rows: Sequence[Mapping[str, Any]],
                    issues: Sequence[Mapping[str, str]],
                    checks: Sequence[Check],
                    config: Mapping[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# 006 唯一主问题陈述（PICO / 变量形式）")
    lines.append("")
    lines.append(f"- 项目：{q.project_title or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 数据来源：{q.data_origin}")
    lines.append(f"- 合成自检材料：{'是' if q.synthetic else '否'}")
    if q.notice:
        lines.append(f"- 数据声明：{q.notice}")
    lines.append(f"- 目标 gap：{q.target_gap_id}")
    lines.append("")
    lines.append("> 本文件由程序渲染。问题文本、PICO 要素、变量、边界与版本历史均来自"
                 "输入材料；程序只做解析、检查、计算与渲染，不代写研究问题。"
                 "可证伪性与边界判定是文本/要素层面的可复算检查，不等于问题已实证检验。")
    lines.append("")
    lines.append("## 1. 主问题（唯一）")
    lines.append("")
    lines.append(f"**{q.question_text}**")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append("## 2. PICO / 变量要素")
    lines.append("")
    lines.append(io.markdown_table(
        ["要素", "角色", "内容", "原文起止", "已定位"],
        [[PICO_LABELS[role], role, q.pico.value_of(role),
          next((f"{s.get('start')}-{s.get('end')}"
                for s in q.pico.spans if s.get("element") == role), "未定位"),
          "是" if any(s.get("element") == role and s.get("matched")
                      for s in q.pico.spans) else "否"]
         for role in PICO_ROLES],
    ))
    lines.append("")
    lines.append(io.markdown_table(
        ["变量", "角色", "水平", "单位", "度量"],
        [[v.get("name", ""), v.get("role", ""),
          " / ".join(str(x) for x in v.get("levels", [])),
          v.get("unit", ""), v.get("measure", "")]
         for v in q.pico.variables],
    ))
    lines.append("")
    lines.append("## 3. 可证伪性评估")
    lines.append("")
    f = q.falsifiability
    lines.append(io.markdown_table(
        ["条件", "满足", "命中信号"],
        [["可测量结局", "是" if f.measurable_outcome else "否",
          ", ".join(f.outcome_signals) or "（无）"],
         ["可比较条件", "是" if f.comparable_condition else "否",
          ", ".join(f.comparison_signals) or "（无）"],
         ["疑问/检验结构", "是" if f.interrogative else "否", "—"],
         ["三要素齐备", "是" if f.three_elements else "否", "—"],
         ["无无限外推", "是" if f.overreach_free else "否", "—"]],
    ))
    lines.append(f"- 综合可证伪：{'是' if f.falsifiable else '否'}；"
                 f"评分 {f.score:.4f}；阻断项 {f.blockers or '（无）'}")
    lines.append("")
    lines.append("## 4. 边界与无限外推检测")
    lines.append("")
    b = q.boundary
    lines.append(f"- 边界限定词命中（{len(b.boundary_hits)}）："
                 f"{', '.join(b.boundary_hits) or '（无）'}")
    lines.append(f"- 无限外推词命中（{len(b.overreach_hits)}）："
                 f"{', '.join(b.overreach_hits) or '（无）'}")
    lines.append(f"- 边界明确：{'是' if b.has_boundary else '否'}；"
                 f"无外推：{'是' if b.overreach_free else '否'}；"
                 f"评分 {b.score:.4f}")
    lines.append("")
    lines.append(io.markdown_table(
        ["范围维度", "声明"],
        [[k, v] for k, v in sorted(b.declared_scopes.items())],
    ))
    lines.append("")
    lines.append("## 5. 与上游 gap 的对应")
    lines.append("")
    g = q.gap_alignment
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["目标 gap_id", g.gap_id], ["目录中存在", "是" if g.exists else "否"],
         ["gap 类型", g.gap_type or "—"],
         ["gap 陈述", g.statement or "—"],
         ["词元重合度", f"{g.overlap:.4f}"],
         ["对齐", "是" if g.aligned else "否"],
         ["依据来源", g.source or "—"],
         ["目录条目数", g.catalog_size]],
    ))
    lines.append("")
    lines.append("## 6. 问题版本链")
    lines.append("")
    lines.append(io.markdown_table(
        ["版本", "父版本", "位置", "内容哈希(前12)", "词元变更", "说明"],
        [[v.version_id, v.parent_id or "—", v.position,
          v.content_hash[:12], ", ".join(v.token_diff) or "（首个）",
          v.change_note] for v in q.versions],
    ))
    lines.append("")
    lines.append("## 7. Schema 校验问题")
    lines.append("")
    if issues:
        lines.append(io.markdown_table(
            ["级别", "位置", "说明"],
            [[i.get("level"), i.get("path"), i.get("message")] for i in issues],
        ))
    else:
        lines.append("无校验问题。")
    lines.append("")
    lines.append("## 8. 验收标准程序化断言")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    ))
    lines.append("")
    lines.append("## 9. 口径说明")
    lines.append("")
    lines.append("- 三要素 = 人群/对象 + 干预或现象 + 结局；对照为可比较条件的支撑。")
    lines.append("- 可证伪 = 可测量结局 + 可比较条件 + 疑问/检验结构 + 三要素 + 无外推。")
    lines.append("- 边界由限定词与声明范围共同刻画；绝对化外推词命中即判不合格。")
    lines.append("- 版本哈希为规范化文本的 SHA-256；词元变更由 Counter 差集复算。")
    lines.append("- 自检（selftest）产物不是科研结论；真实模式缺输入会被阻塞。")
    lines.append("")
    return "\n".join(lines)


def render_metrics_payload(q: ResearchQuestion,
                           issues: Sequence[Mapping[str, str]]) -> dict[str, Any]:
    return {
        "falsifiability_formula": "0.25*measurable + 0.25*comparable + "
                                  "0.15*interrogative + 0.20*three_elements "
                                  "+ 0.15*overreach_free",
        "boundary_formula": "0.55*has_boundary + 0.20*min(1,scopes/4) "
                            "+ 0.25*overreach_free",
        "weights": {
            "falsifiability": dict(FALSIFIABILITY_WEIGHTS),
            "boundary": dict(BOUNDARY_WEIGHTS),
        },
        "metrics": question_metrics(q),
        "pico_completeness": pico_completeness(q.pico),
        "error_count": sum(1 for i in issues if i.get("level") == "error"),
        "warning_count": sum(1 for i in issues if i.get("level") == "warning"),
    }


def render_verification_payload(issues: Sequence[Mapping[str, str]],
                                q: ResearchQuestion,
                                upstream: Mapping[str, Any],
                                version_problems: Sequence[str]) -> dict[str, Any]:
    return {
        "schema_issues": [dict(i) for i in issues],
        "error_count": sum(1 for i in issues if i.get("level") == "error"),
        "warning_count": sum(1 for i in issues if i.get("level") == "warning"),
        "gap_alignment": q.gap_alignment.to_dict(),
        "gap_catalog": [dict(g) for g in q.gap_catalog],
        "upstream_probe": {k: v for k, v in upstream.items() if k != "entries"},
        "upstream_entries_count": len(upstream.get("entries", [])),
        "version_problems": list(version_problems),
        "falsifiability_blockers": list(q.falsifiability.blockers),
        "boundary_overreach_hits": list(q.boundary.overreach_hits),
        "verification_scope": "文本/要素层面的可复算检查；不声称问题已被实证检验",
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": [dict(c) for c in cases],
    }


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测（不依赖任何外部文件或网络）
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


def _expect_raises(exc_type: type[BaseException], func: Any,
                   *args: Any, **kwargs: Any) -> bool:
    try:
        func(*args, **kwargs)
    except exc_type:
        return True
    except Exception:
        return False
    return False


def _selftest_question() -> ResearchQuestion:
    question = ("在 2020 至 2025 年英文生物医学摘要的科研智能体长文本生成任务中，"
                "相较于无检索基线，检索增强是否会改变事实性错误率？")
    pico = PICOElements(
        population="2020 至 2025 年英文生物医学摘要的科研智能体长文本生成任务",
        intervention="检索增强",
        comparator="无检索基线",
        outcome="事实性错误率",
        variables=[
            {"name": "检索条件", "role": "independent",
             "levels": ["检索增强", "无检索基线"], "unit": "", "measure": ""},
            {"name": "事实性错误率", "role": "dependent",
             "levels": [], "unit": "百分比", "measure": "错误论断数 / 论断总数"},
        ],
    )
    pico.spans = annotate_pico_spans(question, pico)
    boundary = assess_boundary(
        question,
        {"time_scope": "2020 至 2025 年", "domain_scope": "英文生物医学摘要"},
        min_hits=DEFAULT_MIN_BOUNDARY_HITS)
    fals = assess_falsifiability(
        pico, question, boundary,
        threshold=DEFAULT_FALSIFIABILITY_THRESHOLD)
    catalog = normalize_gap_catalog([
        {"gap_id": "G01", "type": "unexplored",
         "statement": "针对科研智能体长文本生成的跨领域幻觉分布，尚缺统一评测基准"},
    ], "input_catalog")
    alignment = align_with_gap("G01", question, catalog,
                               min_overlap=DEFAULT_MIN_GAP_OVERLAP)
    versions = build_version_chain(
        [{"version_id": "v1", "text": "检索增强能否提升科研智能体的可信度？",
          "change_note": "初始宽泛问题", "created_at": "2026-01-05T09:00:00Z"},
         {"version_id": "v2",
          "text": "在英文摘要的科研智能体生成中，检索增强是否改变事实性错误率？",
          "change_note": "加入对象、比较条件与可测量结局",
          "created_at": "2026-01-08T09:00:00Z"}],
        question)
    return ResearchQuestion(
        project_title="自检", question_text=question, target_gap_id="G01",
        pico=pico, falsifiability=fals, boundary=boundary,
        gap_alignment=alignment, versions=versions, gap_catalog=catalog,
        boundaries={"time_scope": "2020 至 2025 年",
                    "domain_scope": "英文生物医学摘要"},
        synthetic=True, notice=SELFTEST_NOTICE,
        data_origin="SYNTHETIC_SELFTEST",
        config={"min_question_chars": DEFAULT_MIN_QUESTION_CHARS,
                "min_boundary_hits": DEFAULT_MIN_BOUNDARY_HITS,
                "min_versions": DEFAULT_MIN_VERSIONS},
    )


def self_test() -> list[dict[str, Any]]:
    """覆盖本模块全部关键函数的确定性用例，含已知参考值。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("step_num_literal", STEP_NUM, 6))
    cases.append(_case("artifact_rel_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("pico_roles_cardinality", len(PICO_ROLES), 4))
    cases.append(_case("required_roles_three", len(REQUIRED_PICO_ROLES), 3))
    cases.append(_case("fals_weights_sum",
                       sum(FALSIFIABILITY_WEIGHTS.values()), 1.0, tolerance=1e-9))
    cases.append(_case("boundary_weights_sum",
                       sum(BOUNDARY_WEIGHTS.values()), 1.0, tolerance=1e-9))

    # --- 文本规范化与相似度 ---
    cases.append(_case("normalize_whitespace_collapse",
                       normalize_whitespace("  a   b\t c "), "a b c"))
    cases.append(_case("fold_unicode_accent", fold_unicode("café"), "cafe"))
    cases.append(_case("normalize_text_punct",
                       normalize_text("A, Study: of X!"), "a study of x"))
    cases.append(_case("tokenize_cjk", tokenize("科研智能体"),
                       ["科", "研", "智", "能", "体"]))
    cases.append(_case("tokenize_mixed", tokenize("agent 检索"),
                       ["agent", "检", "索"]))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("normalized_similarity_kitten",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("jaro_winkler_classic",
                       jaro_winkler("MARTHA", "MARHTA"),
                       0.9611111111111111, tolerance=1e-9))
    cases.append(_case("token_jaccard_identical",
                       token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("title_fingerprint_stable",
                       title_fingerprint("A Study of X"),
                       title_fingerprint("a, study: of X!")))
    cases.append(_case("sha256_length", len(sha256_text("abc")), 64))
    cases.append(_case("collect_terms_order",
                       collect_terms("相较于无检索基线，是否改变",
                                     ("是否", "相较于", "改变")),
                       ["是否", "相较于", "改变"]))

    # --- PICO 解析与标注 ---
    q = _selftest_question()
    cases.append(_case("pico_required_present", q.pico.required_present, True))
    cases.append(_case("pico_completeness_four",
                       pico_completeness(q.pico)["present_count"], 4))
    cases.append(_case("pico_outcome_value", q.pico.value_of("outcome"),
                       "事实性错误率"))
    cases.append(_case("pico_spans_count", len(q.pico.spans), 4))
    cases.append(_case("pico_spans_all_matched", spans_all_matched(q.pico.spans), True))
    cases.append(_case("pico_span_population_start",
                       q.pico.spans[0]["start"] >= 0, True))
    extracted = extract_pico(
        {"population": "对象", "intervention": "干预", "comparator": "对照",
         "outcome": "错误率"},
        "在对象范围内，相较于对照，干预是否会改变错误率？",
        [{"name": "v", "role": "independent", "levels": ["a", "b"]}])
    cases.append(_case("extract_pico_structured_source",
                       extracted.source, "structured"))
    cases.append(_case("extract_pico_structured_outcome",
                       extracted.value_of("outcome"), "错误率"))
    fallback = extract_pico(
        {}, "在英文摘要生成中，相较于无检索基线，检索增强是否会改变事实性错误率？", [])
    cases.append(_case("extract_pico_fallback_source",
                       fallback.source, "structured_with_fallback"))
    cases.append(_case("extract_pico_fallback_population",
                       bool(fallback.value_of("population")), True))
    cases.append(_case("extract_pico_fallback_outcome",
                       bool(fallback.value_of("outcome")), True))
    cases.append(_case("extract_pico_bad_raises",
                       _expect_raises(PICOParseError, extract_pico,
                                      "not-a-mapping", "文本", []), True))

    # --- 可证伪性检查 ---
    measurable, signals = detect_measurable_outcome(
        q.pico.value_of("outcome"), q.question_text)
    cases.append(_case("outcome_measurable", measurable, True))
    cases.append(_case("outcome_signal_rate", "率" in signals, True))
    comparable, comp_signals = detect_comparable_condition(q.pico, q.question_text)
    cases.append(_case("condition_comparable", comparable, True))
    cases.append(_case("condition_signal", "相较于" in comp_signals, True))
    cases.append(_case("interrogative_true",
                       detect_interrogative(q.question_text)[0], True))
    cases.append(_case("interrogative_false",
                       detect_interrogative("一个陈述句。")[0], False))
    cases.append(_case("falsifiable_flag", q.falsifiability.falsifiable, True))
    cases.append(_case("falsifiable_score_full",
                       q.falsifiability.score, 1.0, tolerance=1e-9))
    cases.append(_case("falsifiable_no_blockers",
                       q.falsifiability.blockers, []))
    weak = assess_falsifiability(
        PICOElements(population="", intervention="", outcome=""),
        "一个宽泛的陈述，无比较无可测量结局",
        BoundaryAssessment(overreach_free=True),
        threshold=DEFAULT_FALSIFIABILITY_THRESHOLD)
    cases.append(_case("falsifiable_weak_false", weak.falsifiable, False))
    cases.append(_case("falsifiable_weak_blockers_nonempty",
                       bool(weak.blockers), True))
    cases.append(_case("falsifiable_weak_score_low",
                       weak.score < DEFAULT_FALSIFIABILITY_THRESHOLD, True))

    # --- 边界与无限外推 ---
    cases.append(_case("boundary_has_hits", q.boundary.has_boundary, True))
    cases.append(_case("boundary_overreach_free", q.boundary.overreach_free, True))
    cases.append(_case("boundary_hits_include_year",
                       "year_literal" in q.boundary.boundary_hits, True))
    cases.append(_case("boundary_score_positive", q.boundary.score > 0.0, True))
    overreach_text = "在所有场景中，检索增强是否永远降低一切错误率？"
    cases.append(_case("overreach_hits_detected",
                       len(detect_overreach_terms(overreach_text)) >= 3, True))
    cases.append(_case("overreach_all_hit",
                       "所有" in detect_overreach_terms(overreach_text), True))
    bad_boundary = assess_boundary(
        overreach_text, {}, min_hits=DEFAULT_MIN_BOUNDARY_HITS)
    cases.append(_case("overreach_free_false", bad_boundary.overreach_free, False))
    cases.append(_case("boundary_declared_scopes",
                       len(q.boundary.declared_scopes), 2))
    cases.append(_case("boundary_year_regex",
                       bool(YEAR_RE.search("2020 至 2025 年")), True))

    # --- 与上游 gap 对应 ---
    cases.append(_case("align_exists", q.gap_alignment.exists, True))
    cases.append(_case("align_aligned", q.gap_alignment.aligned, True))
    cases.append(_case("align_overlap_positive",
                       q.gap_alignment.overlap > 0.0, True))
    cases.append(_case("align_gap_type",
                       q.gap_alignment.gap_type, "unexplored"))
    missing = align_with_gap("GZZ", q.question_text, q.gap_catalog,
                             min_overlap=DEFAULT_MIN_GAP_OVERLAP)
    cases.append(_case("align_missing_exists_false", missing.exists, False))
    catalog_a = normalize_gap_catalog(
        [{"gap_id": "G1", "type": "flawed", "statement": "甲"}], "input_catalog")
    catalog_b = normalize_gap_catalog(
        [{"gap_id": "G1", "type": "unexplored", "statement": "乙"}], "upstream_005")
    merged = merge_gap_catalogs(catalog_a, catalog_b)
    cases.append(_case("merge_catalog_size", len(merged), 1))
    cases.append(_case("merge_catalog_upstream_wins",
                       merged[0]["gap_type"], "unexplored"))

    # --- 版本化 ---
    cases.append(_case("version_chain_size", len(q.versions), 3))
    cases.append(_case("version_chain_first_parent",
                       q.versions[0].parent_id, ""))
    cases.append(_case("version_chain_last_parent",
                       q.versions[-1].parent_id, "v2"))
    cases.append(_case("version_hash_unique",
                       len({v.content_hash for v in q.versions}), 3))
    cases.append(_case("version_problems_none",
                       validate_version_chain(q.versions), []))
    cases.append(_case("version_diff_nonempty",
                       bool(q.versions[-1].token_diff), True))
    cases.append(_case("token_diff_basic",
                       token_diff("a b", "a c"), ["+c", "-b"]))
    cases.append(_case("token_diff_identical",
                       token_diff("检索增强", "检索增强"), []))
    cases.append(_case("version_hash_stable",
                       version_content_hash("A Study"),
                       version_content_hash("a, study:")))
    broken = [QuestionVersion("v1", "x", "", "", "", "wrong", [], 1),
              QuestionVersion("v2", "y", "v1", "", "", "wrong", [], 2)]
    cases.append(_case("version_chain_broken_hash",
                       any("哈希" in p for p in validate_version_chain(broken)), True))
    cases.append(_case("version_build_empty_raises",
                       _expect_raises(VersionError, build_version_chain,
                                      [{"version_id": "v1", "text": ""}], "当前"), True))

    # --- 校验与指标 ---
    issues = validate_question(
        q, min_question_chars=DEFAULT_MIN_QUESTION_CHARS,
        min_boundary_hits=DEFAULT_MIN_BOUNDARY_HITS,
        min_versions=DEFAULT_MIN_VERSIONS)
    cases.append(_case("validate_clean_no_errors",
                       sum(1 for i in issues if i["level"] == "error"), 0))
    bad_q = _selftest_question()
    bad_q.falsifiability = FalsifiabilityAssessment(falsifiable=False,
                                                    blockers=["measurable"])
    bad_issues = validate_question(
        bad_q, min_question_chars=DEFAULT_MIN_QUESTION_CHARS,
        min_boundary_hits=DEFAULT_MIN_BOUNDARY_HITS,
        min_versions=DEFAULT_MIN_VERSIONS)
    cases.append(_case("validate_unfalsifiable_error",
                       any(i["level"] == "error" and "不可证伪" in i["message"]
                           for i in bad_issues), True))
    metrics = question_metrics(q)
    cases.append(_case("metrics_version_count", metrics["version_count"], 3))
    cases.append(_case("metrics_pico_present", metrics["pico_present_count"], 4))

    # --- 数据模型往返 ---
    cases.append(_case("roundtrip_pico",
                       PICOElements.from_dict(q.pico.to_dict()).to_dict(),
                       q.pico.to_dict()))
    cases.append(_case("roundtrip_falsifiability",
                       FalsifiabilityAssessment.from_dict(
                           q.falsifiability.to_dict()).to_dict(),
                       q.falsifiability.to_dict()))
    cases.append(_case("roundtrip_boundary",
                       BoundaryAssessment.from_dict(q.boundary.to_dict()).to_dict(),
                       q.boundary.to_dict()))
    cases.append(_case("roundtrip_version",
                       QuestionVersion.from_dict(q.versions[0].to_dict()).to_dict(),
                       q.versions[0].to_dict()))
    cases.append(_case("roundtrip_alignment",
                       GapAlignment.from_dict(q.gap_alignment.to_dict()).to_dict(),
                       q.gap_alignment.to_dict()))
    cases.append(_case("roundtrip_question",
                       ResearchQuestion.from_dict(q.to_dict()).to_dict(),
                       q.to_dict()))

    # --- 渲染 ---
    pico_rows = render_pico_rows(q)
    cases.append(_case("render_pico_rows_count", len(pico_rows), 6))
    cases.append(_case("render_version_rows_count",
                       len(render_version_rows(q)), 3))
    report = render_markdown(q, pico_rows, render_version_rows(q), issues,
                             [Check("self_test_check", True, "自测构造")],
                             q.config)
    cases.append(_case("render_report_contains_question",
                       q.question_text in report, True))
    cases.append(_case("render_report_contains_acceptance",
                       spec_of(STEP_NUM).acceptance[:8] in report, True))
    cases.append(_case("render_report_contains_pico_table",
                       "PICO" in report or "人群/对象" in report, True))
    main = render_main_payload(q, issues, [])
    cases.append(_case("render_main_has_roundtrip",
                       "dataset_roundtrip" in main, True))
    ver = render_verification_payload(issues, q, {"used": False}, [])
    cases.append(_case("render_verification_error_zero",
                       ver["error_count"], 0))
    m = render_metrics_payload(q, issues)
    cases.append(_case("render_metrics_keys",
                       all(k in m for k in ("metrics", "weights", "error_count")), True))
    cases.append(_case("render_selftest_payload",
                       render_self_test_payload([{"passed": True}])["total"], 1))
    return cases


# ---------------------------------------------------------------------------
# 13. 步骤实现
# ---------------------------------------------------------------------------


class Step006(Step):
    """006 research_question：PICO 解析、可证伪性/边界检查、gap 对应与版本化。"""

    SPEC_NUM = 6  # 与 steps_data.py 的 num=6 对应（审计按字面量校验）
    requires_human = False
    description = ("收窄为一句可证伪、有边界的主问题，解析 PICO 要素、"
                   "核验可证伪性与边界、对齐上游 gap 并维护版本链")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.question: ResearchQuestion | None = None
        self.upstream: dict[str, Any] = {}
        self.version_problems: list[str] = []
        self.issues: list[dict[str, str]] = []
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.upstream = probe_upstream(self.ctx)
        self.question = load_payload(self.ctx, self.config, self.upstream)

    def _analyze(self) -> None:
        assert self.question is not None
        q = self.question
        structured = _structured_from_input(self.ctx)
        q.pico = extract_pico(structured, q.question_text,
                              _variables_from_input(self.ctx))
        q.boundary = assess_boundary(
            q.question_text, q.boundaries,
            min_hits=int(self.config["min_boundary_hits"]))
        q.falsifiability = assess_falsifiability(
            q.pico, q.question_text, q.boundary,
            threshold=float(self.config["falsifiability_threshold"]))
        q.gap_alignment = align_with_gap(
            q.target_gap_id, q.question_text, q.gap_catalog,
            min_overlap=float(self.config["min_gap_overlap"]))
        q.versions = build_version_chain(
            _raw_versions_from_input(self.ctx), q.question_text)
        self.version_problems = validate_version_chain(q.versions)
        self.issues = validate_question(
            q,
            min_question_chars=int(self.config["min_question_chars"]),
            min_boundary_hits=int(self.config["min_boundary_hits"]),
            min_versions=int(self.config["min_versions"]))
        errors = [issue for issue in self.issues if issue["level"] == "error"]
        if errors:
            raise QuestionSchemaError(
                "输入材料不满足 006 验收标准，停止产出：\n  - "
                + "\n  - ".join(str(e["message"]) for e in errors[:12]))

    def _write(self) -> list[Any]:
        assert self.question is not None
        store = self.store
        self.selftest_results = self_test()
        q = self.question
        pico_rows = render_pico_rows(q)
        version_rows = render_version_rows(q)
        written: list[Any] = []

        written.append(store.write_json(
            ARTIFACT_JSON,
            render_main_payload(q, self.issues, self.version_problems)))
        written.append(store.write_csv(
            ARTIFACT_PICO_CSV, pico_rows,
            fieldnames=["kind", "name", "role", "value", "unit", "measure",
                        "start", "matched"]))
        written.append(store.write_jsonl(ARTIFACT_VERSION_JSONL, version_rows))
        written.append(store.write_json(
            ARTIFACT_METRICS_JSON,
            render_metrics_payload(q, self.issues)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(self.issues, q, self.upstream,
                                        self.version_problems)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        preview = self._checks(report_text="")
        preview_report = render_markdown(
            q, pico_rows, version_rows, self.issues, preview, self.config)
        written.append(store.write_text(ARTIFACT_MD, preview_report))
        final = self._checks(report_text=preview_report)
        final_report = render_markdown(
            q, pico_rows, version_rows, self.issues, final, self.config)
        store.write_text(ARTIFACT_MD, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream_optional=UPSTREAM_STEP)
        self._load()
        self._analyze()
        written = self._write()
        assert self.question is not None
        q = self.question
        return self.ctx.result(
            artifacts=written,
            metrics={
                "question_char_length": len(q.question_text),
                "pico_required_present": q.pico.required_present,
                "falsifiable": q.falsifiability.falsifiable,
                "falsifiability_score": q.falsifiability.score,
                "boundary_has_hits": q.boundary.has_boundary,
                "boundary_overreach_free": q.boundary.overreach_free,
                "gap_aligned": q.gap_alignment.aligned,
                "gap_overlap": q.gap_alignment.overlap,
                "gap_catalog_size": q.gap_alignment.catalog_size,
                "upstream_used": self.upstream.get("used", False),
                "version_count": len(q.versions),
                "version_problems": len(self.version_problems),
                "schema_error_count": sum(1 for i in self.issues
                                          if i["level"] == "error"),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": q.data_origin,
            },
            note="问题文本、PICO、变量、边界、版本均来自输入材料；程序只做解析、"
                 "可证伪性/边界检查、gap 对应与版本化，不代写研究问题",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 006 验收标准逐条转成基于产物内容/真实计算结果的复核断言。"""
        q = self.question
        checks: list[Check] = []
        if q is None:
            return [Check("question_loaded", False, "问题记录未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""

        checks.append(Check(
            "question_text_nonempty",
            len(q.question_text.strip()) >= int(self.config["min_question_chars"]),
            f"主问题长度 {len(q.question_text)} 字符", ARTIFACT_JSON))
        checks.append(Check(
            "pico_three_elements_present", q.pico.required_present,
            f"缺失三要素 {pico_completeness(q.pico)['missing_required']}",
            ARTIFACT_JSON))
        checks.append(Check(
            "pico_annotated_spans_valid", spans_all_matched(q.pico.spans),
            f"已定位要素 {sum(1 for s in q.pico.spans if s.get('matched'))}"
            f"/{len(q.pico.spans)}", ARTIFACT_PICO_CSV))
        checks.append(Check(
            "outcome_measurable", q.falsifiability.measurable_outcome,
            f"可测量结局信号 {q.falsifiability.outcome_signals}",
            ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "comparable_condition_present", q.falsifiability.comparable_condition,
            f"比较信号 {q.falsifiability.comparison_signals}",
            ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "interrogative_structure", q.falsifiability.interrogative,
            "主问题含疑问/可检验结构", ARTIFACT_JSON))
        checks.append(Check(
            "falsifiable_flag_true", q.falsifiability.falsifiable,
            f"可证伪评分 {q.falsifiability.score:.4f}，"
            f"阻断项 {q.falsifiability.blockers}", ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "falsifiability_recomputable",
            assess_falsifiability(
                q.pico, q.question_text, q.boundary,
                threshold=float(self.config["falsifiability_threshold"])).to_dict()
            == q.falsifiability.to_dict(),
            "从问题文本/PICO 重算可证伪性与写入值一致", ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "boundary_terms_present", q.boundary.has_boundary,
            f"边界限定词 {len(q.boundary.boundary_hits)} 个",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "no_unbounded_extrapolation", q.boundary.overreach_free,
            f"无限外推词 {q.boundary.overreach_hits}", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "gap_alignment_exists", q.gap_alignment.exists,
            f"目标 gap {q.target_gap_id} 在目录 {q.gap_alignment.catalog_size} 条内",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "gap_alignment_overlap_positive",
            q.gap_alignment.aligned and q.gap_alignment.overlap > 0.0,
            f"与 gap 陈述词元重合 {q.gap_alignment.overlap:.4f}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "version_chain_valid", not self.version_problems,
            f"版本链问题 {self.version_problems}", ARTIFACT_VERSION_JSONL))
        checks.append(Check(
            "version_count_sufficient",
            len(q.versions) >= int(self.config["min_versions"]),
            f"版本数 {len(q.versions)}", ARTIFACT_VERSION_JSONL))
        checks.append(Check(
            "version_hash_unique",
            len({v.content_hash for v in q.versions}) == len(q.versions),
            "各版本内容哈希互不相同", ARTIFACT_VERSION_JSONL))
        checks.append(Check(
            "structured_json_roundtrip",
            ResearchQuestion.from_dict(
                self.store.read_json(ARTIFACT_JSON)["dataset_roundtrip"]).to_dict()
            == self.store.read_json(ARTIFACT_JSON)["dataset_roundtrip"],
            "结构化 JSON 反序列化后与写入内容一致", ARTIFACT_JSON))
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_PICO_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        checks.append(Check(
            "pico_csv_row_count_matches",
            len(csv_rows) == len(pico_rows_from(q)),
            f"CSV 行数 {len(csv_rows)} 应等于要素+变量数 {len(pico_rows_from(q))}",
            ARTIFACT_PICO_CSV))
        checks.append(Check(
            "version_jsonl_row_count_matches",
            len(io.read_jsonl(self.store.resolve(ARTIFACT_VERSION_JSONL)))
            == len(q.versions),
            f"版本 JSONL 行数应等于版本数 {len(q.versions)}",
            ARTIFACT_VERSION_JSONL))
        checks.append(Check(
            "main_markdown_contains_question",
            bool(report_text) and q.question_text in report_text,
            "主产物 Markdown 含唯一主问题原文", ARTIFACT_MD))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text) and spec_of(STEP_NUM).acceptance[:8] in report_text,
            "报告回写原始验收标准便于人工复核", ARTIFACT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and q.data_origin in report_text,
            f"报告声明数据来源 {q.data_origin}", ARTIFACT_MD))
        checks.append(Check(
            "no_blocking_schema_errors",
            not [i for i in self.issues if i["level"] == "error"],
            f"schema 错误 {sum(1 for i in self.issues if i['level'] == 'error')} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results) and
            all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


def pico_rows_from(q: ResearchQuestion) -> list[dict[str, Any]]:
    """供验收断言复用的行数计算（不写文件）。"""
    return render_pico_rows(q)


STEP_CLASS = Step006


# ---------------------------------------------------------------------------
# 14. 输入辅助读取（从同一份输入材料读取结构化字段，避免重复解析分歧）
# ---------------------------------------------------------------------------


def _read_input_payload(ctx: Any) -> dict[str, Any]:
    data = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(data, dict):
        raise QuestionSchemaError("006_input.json 顶层必须是对象")
    return data


def _structured_from_input(ctx: Any) -> dict[str, Any]:
    payload = _read_input_payload(ctx)
    pico = payload.get("pico", {})
    return dict(pico) if isinstance(pico, dict) else {}


def _variables_from_input(ctx: Any) -> list[dict[str, Any]]:
    payload = _read_input_payload(ctx)
    variables = payload.get("variables", [])
    return list(variables) if isinstance(variables, list) else []


def _raw_versions_from_input(ctx: Any) -> list[dict[str, Any]]:
    payload = _read_input_payload(ctx)
    versions = payload.get("versions", [])
    return list(versions) if isinstance(versions, list) else []


# ---------------------------------------------------------------------------
# 15. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 006 research_question：PICO 解析、可证伪性/边界检查与版本化")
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
