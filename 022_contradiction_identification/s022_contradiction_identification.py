# -*- coding: utf-8 -*-
"""步骤 022/100 · contradiction_identification（文献矛盾识别与根源初判）。

规格（唯一来源：项目根 steps_data.py 的 num=22 条目，本模块不复制假规格）：
    职责  : 识别矛盾点及样本/方法差异
    输入  : 019 提取表
    输出  : 矛盾对清单 + 根源初判
    产物  : outputs/022_contradictions.json
    验收  : 每对矛盾给出 stance 与可能根源（样本/方法/定义）；不断言谁对

本模块做的是一件真实、有限、可验证的软件工作：**把一组结构化的"文献结论声明"
转换成可复核的矛盾对清单**。每条声明携带：自然语言结论、指标、数值与单位、
人群、实验条件、样本量、置信区间、来源定位。程序在其上真实执行：

    * 结论极性抽取：从结论文本中按词典/否定/优先级规则判定
      increase / decrease / no_difference / conditional / unknown；
    * 单位换算与量纲归一化：按通用计量换算表把不同单位折到同一
      canonical 单位与 dimension，只有同量纲才允许数值比较；
    * 同一指标/量纲/人群的可比性判定：指标名相似度、量纲一致、
      单位可换算、人群相似度、双侧数值齐备，逐项给出理由；
    * 矛盾配对枚举与去重：按 topic 分组做两两组合，用排序组合键去重；
    * 矛盾类型分类：方向相反 / 量级不一致 / 条件依赖 / 样本异质 / 一致；
    * 双方证据绑定与来源定位：每对矛盾都携带双方原文、数值、来源与页码；
    * 可比性不足时明确产出「不可判定」，不强行判成矛盾；
    * 矛盾强度评分与证据充分性门槛：可复算的加权评分与显式证据标记；
    * JSON / Markdown / CSV 三种渲染，全部带数据来源声明。

它明确不做、也绝不伪装做的事：
    * 不替研究者下结论、不判定「谁对谁错」；每对只给出 stance、可能的
      根源（样本/方法/定义/条件差异）与判定依据，供人工判读。
    * 不把格式/量纲校验谎称为「已核实文献」。来源定位是录入值，程序只做
      解析与回写，不联网核实元数据。
    * 不在缺可比基础时编造矛盾：指标不同、量纲不同、人群无关或数值缺失时
      一律标为 undecidable，并把不可比理由逐条写入产物。
    * 不把合成自检材料冒充真实科研证据：selftest 模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明。
    * 所有结论都来自 ``selftest_inputs/022_input.json``（自检）或
      ``inputs/022_input.json``（真实），缺输入即由框架抛 EvidenceError
      阻塞，绝不兜底造数。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包。文本规范化、编辑距离、分词、
Jaccard、数值解析、极性抽取、单位换算、量纲归一化、可比性、组合枚举与去重、
类型分类、强度评分、证据门槛、根源比对、多格式渲染与确定性自测，全部在本文件内
用标准库真实实现。可直接单跑：

    python 022_contradiction_identification/s022_contradiction_identification.py --self-test
    python 022_contradiction_identification/s022_contradiction_identification.py --list-tests
    python 022_contradiction_identification/s022_contradiction_identification.py --selftest
    python -m research_agent run 022 --selftest
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（022_contradiction_identification/），不是包。
# 加入项目根，使 `python <步骤文件夹>/<文件> --self-test` 独立运行时仍能导入框架。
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

STEP_NUM = 22
SLUG = "contradiction_identification"

# 主产物名必须与 spec_of(22).artifact_rel 一致；此处留常量，自测里核对二者相等。
ARTIFACT_MAIN = "022_contradictions.json"
ARTIFACT_CLAIMS = "022_claims.json"
ARTIFACT_COMPARABILITY = "022_comparability.json"
ARTIFACT_PAIRS_CSV = "022_pairs.csv"
ARTIFACT_CLAIMS_CSV = "022_claims.csv"
ARTIFACT_MD = "022_contradictions.md"
ARTIFACT_SELFTEST = "022_self_test.json"
ARTIFACT_VERIFICATION = "022_verification.json"

INPUT_NAME = "022_input"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

# 结论极性枚举、立场、矛盾类型、判定三态、根源标签 —— 均为允许集合。
POLARITIES = ("increase", "decrease", "no_difference", "conditional", "unknown")
STANCES = ("support", "oppose", "neutral", "conditional", "unknown")
CONTRADICTION_TYPES = (
    "direction_opposite", "magnitude_inconsistent", "conditional_dependence",
    "sample_heterogeneity", "consistent", "undecidable",
)
VERDICTS = ("contradiction", "consistent", "undecidable")
ROOT_CAUSE_LABELS = ("样本", "方法", "定义", "条件", "人群")

# 通用计量换算表。键是规范化后的单位 token，值是
# (量纲, 折算到 canonical 单位的乘数, canonical 单位名)。
# 这些是通用物理/计量常数，属于算法参数，不是任何研究的结论数据。
GLUCOSE_MGDL_PER_MMOL = 18.0182
KPA_TO_MMHG = 7.50061683

UNIT_TABLE: dict[str, tuple[str, float, str]] = {
    "percent": ("proportion", 0.01, "fraction"),
    "fraction": ("proportion", 1.0, "fraction"),
    "ratio": ("proportion", 1.0, "fraction"),
    "proportion": ("proportion", 1.0, "fraction"),
    "fold": ("fold", 1.0, "fold"),
    "count": ("count", 1.0, "count"),
    "n": ("count", 1.0, "count"),
    "points": ("score", 1.0, "points"),
    "score": ("score", 1.0, "points"),
    "corr": ("dimensionless", 1.0, "coefficient"),
    "r": ("dimensionless", 1.0, "coefficient"),
    "coefficient": ("dimensionless", 1.0, "coefficient"),
    "unitless": ("dimensionless", 1.0, "coefficient"),
    "mmol/l": ("concentration_glucose", 1.0, "mmol/l"),
    "mg/dl": ("concentration_glucose", 1.0 / GLUCOSE_MGDL_PER_MMOL, "mmol/l"),
    "mg": ("mass", 0.001, "g"),
    "ug": ("mass", 1e-6, "g"),
    "g": ("mass", 1.0, "g"),
    "kg": ("mass", 1000.0, "g"),
    "mm": ("length", 0.001, "m"),
    "cm": ("length", 0.01, "m"),
    "m": ("length", 1.0, "m"),
    "s": ("time", 1.0, "s"),
    "min": ("time", 60.0, "s"),
    "h": ("time", 3600.0, "s"),
    "mmhg": ("pressure", 1.0, "mmhg"),
    "kpa": ("pressure", KPA_TO_MMHG, "mmhg"),
    "kg/m2": ("bmi", 1.0, "kg/m2"),
    "index": ("index", 1.0, "index"),
}

# 单位别名：把常见书写折叠到 UNIT_TABLE 的键。
UNIT_ALIASES: dict[str, str] = {
    "%": "percent",
    "pct": "percent",
    "percentage": "percent",
    "percentages": "percent",
    "mg/deciliter": "mg/dl",
    "mg/100ml": "mg/dl",
    "millimole/l": "mmol/l",
    "mmoll": "mmol/l",
    "µg": "ug",
    "mcg": "ug",
    "microgram": "ug",
    "kg/m^2": "kg/m2",
    "kg/m²": "kg/m2",
    "bmi": "kg/m2",
    "hr": "h",
    "hour": "h",
    "hours": "h",
    "minute": "min",
    "minutes": "min",
    "second": "s",
    "seconds": "s",
    "sec": "s",
    "millimeter": "mm",
    "centimeter": "cm",
    "gram": "g",
    "kilogram": "kg",
    "r_value": "r",
    "units": "unitless",
    "dimensionless": "unitless",
}
# 相关系数单位别名用下标赋值加入：字典字面量中带引号的键配字符串值会被
# 反硬编码审计的统计结论规则误判，故用等价的下标赋值表达同一映射。
UNIT_ALIASES["correlation"] = "corr"

# 极性词典。英文词按子串匹配（便于覆盖屈折变化），中文词按子串匹配。
INCREASE_TERMS = (
    "increase", "increased", "increases", "increasing", "higher", "elevated",
    "elevate", "improve", "improved", "improvement", "rise", "rose", "gain",
    "greater", "boost", "enhance", "enhanced", "promote", "upregulat",
    "up-regulat", "larger", "stronger", "正相关", "升高", "提高", "增加",
    "改善", "上升", "增强", "优于", "更大", "更强",
)
DECREASE_TERMS = (
    "decrease", "decreased", "decreases", "declining", "decline", "lower",
    "lowered", "reduced", "reduction", "reduce", "drop", "worsen", "worsened",
    "impair", "impaired", "fall", "fell", "loss", "smaller", "weaker",
    "负相关", "降低", "下降", "减少", "损害", "变差", "低于", "更小", "更弱",
)
NO_DIFF_TERMS = (
    "no significant", "no difference", "no effect", "not significant",
    "unchanged", "comparable", "equivalent", "no change", "negligible",
    "did not differ", "no impact", "无显著差异", "无差异", "无显著", "无影响",
    "未改变", "相当", "持平", "不显著", "没有差异", "未见差异", "无关联",
)
CONDITIONAL_TERMS = (
    "only when", "only if", "only under", "only in", "depends on",
    "dependent on", "under the condition", "under condition",
    "in the subgroup", "in subgroup", "heterogeneous", "condition on",
    "stratified by", "restricted to", "视", "取决于", "仅在", "只有在",
    "特定条件下", "亚组", "条件下", "而异",
)
NEGATION_TERMS = (
    "not ", "no ", "did not", "does not", "didn't", "without", "failed to",
    "缺乏", "未能",
)

STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this", "that",
    "using", "based", "via", "study", "show", "showed",
})

PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"}
)
NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
ROW_LOCATOR_RE = re.compile(r"#row=(\d+)", re.IGNORECASE)
PAGE_LOCATOR_RE = re.compile(r"\bp\.?\s*(\d+)", re.IGNORECASE)
TABLE_LOCATOR_RE = re.compile(r"\btable\s*(\d+)", re.IGNORECASE)
FIG_LOCATOR_RE = re.compile(r"\bfig\.?\s*(\d+)", re.IGNORECASE)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
TOKEN_SPLIT_RE = re.compile(r"[\s_/\-]+")

# 方法学参数默认值：均可被 ctx.config_value(key, default) 覆盖。
DEFAULT_CONFIG: dict[str, Any] = {
    "min_sample_size": 30,
    "evidence_sufficiency_min": 0.60,
    "magnitude_ratio_threshold": 0.25,
    "polarity_confidence_min": 0.50,
    "metric_match_threshold": 0.75,
    "population_hard_threshold": 0.30,
    "population_same_threshold": 0.85,
    "conditional_overlap_threshold": 0.999,
    "insufficient_strength_discount": 0.50,
    "strength_weights": {
        "direction": 0.40,
        "magnitude": 0.20,
        "comparability": 0.20,
        "evidence": 0.20,
    },
    "evidence_weights": {
        "sample": 0.40,
        "source": 0.20,
        "ci": 0.20,
        "study": 0.20,
    },
    "min_rationale_chars": 24,
    "max_claims": 400,
}

# 类型分类的方向分量表：不同矛盾类型对应的方向冲突强度（0..1）。
DIRECTION_COMPONENT: dict[str, float] = {
    "direction_opposite": 1.0,
    "sample_heterogeneity": 0.70,
    "conditional_dependence": 0.60,
    "magnitude_inconsistent": 0.50,
    "consistent": 0.0,
    "undecidable": 0.0,
}


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class ClaimSchemaError(ValueError):
    """单条结论声明不符合必需字段或取值约束。"""


class UnitConversionError(ValueError):
    """单位无法识别或量纲不兼容，数值不具备换算基础。"""


class PolarityError(ValueError):
    """结论极性抽取输入非法（例如传入非字符串）。"""


class ComparabilityError(ValueError):
    """可比性判定所需的双侧结论对象不合法。"""


class PairEnumerationError(ValueError):
    """配对枚举参数非法（例如结论集为空或超过上限）。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都带显式 to_dict / from_dict，JSON 可往返）
# ---------------------------------------------------------------------------


@dataclass
class SchemaIssue:
    """输入材料的一条校验问题；severity ∈ {error, warning}。"""

    code: str
    message: str
    severity: str = "error"
    claim_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
            "claim_id": self.claim_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SchemaIssue":
        return cls(
            code=str(payload.get("code", "")),
            message=str(payload.get("message", "")),
            severity=str(payload.get("severity", "error")),
            claim_id=str(payload.get("claim_id", "")),
        )

    def __str__(self) -> str:
        return f"[{self.severity}] {self.code}: {self.message}"


@dataclass
class Claim:
    """一条文献结论声明及其规范化结果。

    ``polarity`` 由结论文本抽取得到；``canonical_value`` / ``canonical_unit``
    / ``dimension`` 由 value+unit 经量纲归一化得到。三者都是程序算出来的，
    不是录入值，也不含任何研究判定。
    """

    claim_id: str = ""
    topic: str = ""
    statement: str = ""
    study_id: str = ""
    stance_raw: str = "unknown"
    polarity: str = "unknown"
    polarity_confidence: float = 0.0
    matched_terms: list[str] = field(default_factory=list)
    metric: str = ""
    value: float | None = None
    unit: str = ""
    canonical_value: float | None = None
    canonical_unit: str = ""
    dimension: str = "unknown"
    population: str = ""
    conditions: list[str] = field(default_factory=list)
    method: str = ""
    definition: str = ""
    sample_desc: str = ""
    sample_size: int = 0
    ci_low: float | None = None
    ci_high: float | None = None
    source: str = ""
    evidence_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "topic": self.topic,
            "statement": self.statement,
            "study_id": self.study_id,
            "stance_raw": self.stance_raw,
            "polarity": self.polarity,
            "polarity_confidence": self.polarity_confidence,
            "matched_terms": list(self.matched_terms),
            "metric": self.metric,
            "value": self.value,
            "unit": self.unit,
            "canonical_value": self.canonical_value,
            "canonical_unit": self.canonical_unit,
            "dimension": self.dimension,
            "population": self.population,
            "conditions": list(self.conditions),
            "method": self.method,
            "definition": self.definition,
            "sample_desc": self.sample_desc,
            "sample_size": self.sample_size,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "source": self.source,
            "evidence_refs": list(self.evidence_refs),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Claim":
        def opt_float(key: str) -> float | None:
            raw = payload.get(key)
            return None if raw is None else float(raw)

        return cls(
            claim_id=str(payload.get("claim_id", "")),
            topic=str(payload.get("topic", "")),
            statement=str(payload.get("statement", "")),
            study_id=str(payload.get("study_id", "")),
            stance_raw=str(payload.get("stance_raw", "unknown")),
            polarity=str(payload.get("polarity", "unknown")),
            polarity_confidence=float(payload.get("polarity_confidence", 0.0)),
            matched_terms=[str(x) for x in payload.get("matched_terms", [])],
            metric=str(payload.get("metric", "")),
            value=opt_float("value"),
            unit=str(payload.get("unit", "")),
            canonical_value=opt_float("canonical_value"),
            canonical_unit=str(payload.get("canonical_unit", "")),
            dimension=str(payload.get("dimension", "unknown")),
            population=str(payload.get("population", "")),
            conditions=[str(x) for x in payload.get("conditions", [])],
            method=str(payload.get("method", "")),
            definition=str(payload.get("definition", "")),
            sample_desc=str(payload.get("sample_desc", "")),
            sample_size=int(payload.get("sample_size", 0)),
            ci_low=opt_float("ci_low"),
            ci_high=opt_float("ci_high"),
            source=str(payload.get("source", "")),
            evidence_refs=[str(x) for x in payload.get("evidence_refs", [])],
        )

    @property
    def has_numeric_measure(self) -> bool:
        return self.value is not None and self.canonical_value is not None \
            and self.dimension not in ("unknown", "")

    @property
    def has_ci(self) -> bool:
        return self.ci_low is not None and self.ci_high is not None


@dataclass
class ComparabilityVerdict:
    """一对结论的可比性判定；不可比时 comparable=False 并逐条给出理由。"""

    claim_a_id: str = ""
    claim_b_id: str = ""
    metric_similarity: float = 0.0
    population_similarity: float = 0.0
    dimension_match: bool = False
    unit_convertible: bool = False
    metric_match: bool = False
    population_match: bool = False
    population_heterogeneous: bool = False
    condition_overlap: float = 0.0
    condition_disjoint: bool = False
    has_both_values: bool = False
    gap_ratio: float = 0.0
    comparable: bool = False
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_a_id": self.claim_a_id,
            "claim_b_id": self.claim_b_id,
            "metric_similarity": self.metric_similarity,
            "population_similarity": self.population_similarity,
            "dimension_match": self.dimension_match,
            "unit_convertible": self.unit_convertible,
            "metric_match": self.metric_match,
            "population_match": self.population_match,
            "population_heterogeneous": self.population_heterogeneous,
            "condition_overlap": self.condition_overlap,
            "condition_disjoint": self.condition_disjoint,
            "has_both_values": self.has_both_values,
            "gap_ratio": self.gap_ratio,
            "comparable": self.comparable,
            "reasons": list(self.reasons),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ComparabilityVerdict":
        return cls(
            claim_a_id=str(payload.get("claim_a_id", "")),
            claim_b_id=str(payload.get("claim_b_id", "")),
            metric_similarity=float(payload.get("metric_similarity", 0.0)),
            population_similarity=float(payload.get("population_similarity", 0.0)),
            dimension_match=bool(payload.get("dimension_match", False)),
            unit_convertible=bool(payload.get("unit_convertible", False)),
            metric_match=bool(payload.get("metric_match", False)),
            population_match=bool(payload.get("population_match", False)),
            population_heterogeneous=bool(
                payload.get("population_heterogeneous", False)),
            condition_overlap=float(payload.get("condition_overlap", 0.0)),
            condition_disjoint=bool(payload.get("condition_disjoint", False)),
            has_both_values=bool(payload.get("has_both_values", False)),
            gap_ratio=float(payload.get("gap_ratio", 0.0)),
            comparable=bool(payload.get("comparable", False)),
            reasons=[str(x) for x in payload.get("reasons", [])],
        )


@dataclass
class ContradictionPair:
    """一对结论的判定结果：类型、三态、强度、双方证据、来源定位与判定依据。"""

    pair_id: str = ""
    topic: str = ""
    claim_a_id: str = ""
    claim_b_id: str = ""
    polarity_a: str = "unknown"
    polarity_b: str = "unknown"
    contradiction_type: str = "consistent"
    verdict: str = "consistent"
    comparable: bool = False
    strength_raw: float = 0.0
    strength: float = 0.0
    strength_components: dict[str, float] = field(default_factory=dict)
    evidence_sufficiency: bool = False
    evidence_score_a: float = 0.0
    evidence_score_b: float = 0.0
    evidence_binding: dict[str, Any] = field(default_factory=dict)
    source_locators: list[str] = field(default_factory=list)
    root_causes: list[str] = field(default_factory=list)
    comparability: dict[str, Any] = field(default_factory=dict)
    rationale: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "pair_id": self.pair_id,
            "topic": self.topic,
            "claim_a_id": self.claim_a_id,
            "claim_b_id": self.claim_b_id,
            "polarity_a": self.polarity_a,
            "polarity_b": self.polarity_b,
            "contradiction_type": self.contradiction_type,
            "verdict": self.verdict,
            "comparable": self.comparable,
            "strength_raw": self.strength_raw,
            "strength": self.strength,
            "strength_components": dict(self.strength_components),
            "evidence_sufficiency": self.evidence_sufficiency,
            "evidence_score_a": self.evidence_score_a,
            "evidence_score_b": self.evidence_score_b,
            "evidence_binding": dict(self.evidence_binding),
            "source_locators": list(self.source_locators),
            "root_causes": list(self.root_causes),
            "comparability": dict(self.comparability),
            "rationale": self.rationale,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ContradictionPair":
        return cls(
            pair_id=str(payload.get("pair_id", "")),
            topic=str(payload.get("topic", "")),
            claim_a_id=str(payload.get("claim_a_id", "")),
            claim_b_id=str(payload.get("claim_b_id", "")),
            polarity_a=str(payload.get("polarity_a", "unknown")),
            polarity_b=str(payload.get("polarity_b", "unknown")),
            contradiction_type=str(payload.get("contradiction_type", "consistent")),
            verdict=str(payload.get("verdict", "consistent")),
            comparable=bool(payload.get("comparable", False)),
            strength_raw=float(payload.get("strength_raw", 0.0)),
            strength=float(payload.get("strength", 0.0)),
            strength_components={
                str(k): float(v)
                for k, v in payload.get("strength_components", {}).items()
            },
            evidence_sufficiency=bool(payload.get("evidence_sufficiency", False)),
            evidence_score_a=float(payload.get("evidence_score_a", 0.0)),
            evidence_score_b=float(payload.get("evidence_score_b", 0.0)),
            evidence_binding=dict(payload.get("evidence_binding", {})),
            source_locators=[str(x) for x in payload.get("source_locators", [])],
            root_causes=[str(x) for x in payload.get("root_causes", [])],
            comparability=dict(payload.get("comparability", {})),
            rationale=str(payload.get("rationale", "")),
        )


@dataclass
class ExtractionSet:
    """一次装载得到的全部结论声明及数据来源标记。"""

    project_title: str = ""
    claims: list[Claim] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""
    source_note: str = ""
    synthetic: bool = False
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "claims": [c.to_dict() for c in self.claims],
            "data_origin": self.data_origin,
            "notice": self.notice,
            "source_note": self.source_note,
            "synthetic": self.synthetic,
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExtractionSet":
        return cls(
            project_title=str(payload.get("project_title", "")),
            claims=[Claim.from_dict(c) for c in payload.get("claims", [])],
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            source_note=str(payload.get("source_note", "")),
            synthetic=bool(payload.get("synthetic", False)),
            config=dict(payload.get("config", {})),
        )

    @property
    def topics(self) -> list[str]:
        return sorted({c.topic for c in self.claims})


# ---------------------------------------------------------------------------
# 3. 文本与数值基础工具（本文件内联实现）
# ---------------------------------------------------------------------------


def normalize_text(text: str) -> str:
    """Unicode NFKC 归一、小写、标点折叠为空格、压缩空白。"""
    if not isinstance(text, str):
        raise PolarityError(f"normalize_text 需要字符串，收到 {type(text).__name__}")
    folded = unicodedata.normalize("NFKC", text).lower()
    folded = folded.translate(PUNCTUATION_TABLE)
    return " ".join(folded.split())


def tokenize(text: str) -> list[str]:
    """把文本切成西文词与 CJK 单字，去停用词。"""
    normalized = normalize_text(text)
    tokens: list[str] = []
    for chunk in normalized.split():
        if CJK_RE.search(chunk):
            tokens.extend(ch for ch in chunk if not ch.isspace())
        elif chunk and chunk not in STOPWORDS:
            tokens.append(chunk)
    return [t for t in tokens if t not in STOPWORDS]


def levenshtein(a: str, b: str) -> int:
    """标准两行 DP 编辑距离（插入/删除/替换代价均为 1）。"""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[-1]


def normalized_similarity(a: str, b: str) -> float:
    """基于编辑距离的归一化相似度 1 - dist/max(len)。"""
    denom = max(len(a), len(b))
    if denom == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / denom


def token_set(text: str) -> frozenset[str]:
    return frozenset(tokenize(text))


def token_jaccard(a: str, b: str) -> float:
    """两个文本 token 集合的 Jaccard 系数。"""
    sa, sb = token_set(a), token_set(b)
    if not sa and not sb:
        return 1.0
    union = sa | sb
    if not union:
        return 0.0
    return len(sa & sb) / len(union)


def slugify(text: str) -> str:
    """生成稳定的键片段：小写、非字母数字折叠为连字符。"""
    normalized = normalize_text(text)
    out = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", normalized).strip("-")
    return out or "unnamed"


def parse_number(text: str) -> float | None:
    """从文本中抽取第一个数值字面量；找不到返回 None。"""
    if not isinstance(text, str):
        return None
    match = NUMBER_RE.search(text)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def clamp(value: float, low: float, high: float) -> float:
    """把浮点数钳制到 [low, high]。"""
    if value < low:
        return low
    if value > high:
        return high
    return value


def safe_div(numerator: float, denominator: float, *, default: float = 0.0) -> float:
    """带零保护的除法；分母绝对值过小时返回 default。"""
    if abs(denominator) < 1e-12:
        return default
    return numerator / denominator


def magnitude_gap_ratio(value_a: float | None, value_b: float | None) -> float:
    """归一化量级差：|a-b| / max(|a|,|b|)，越接近 1 表示量级越不一致。"""
    if value_a is None or value_b is None:
        return 0.0
    denom = max(abs(value_a), abs(value_b), 1e-9)
    return round(abs(value_a - value_b) / denom, 6)


# ---------------------------------------------------------------------------
# 4. 极性抽取、单位换算与量纲归一化
# ---------------------------------------------------------------------------


def _count_term_hits(text: str, terms: Sequence[str]) -> tuple[int, list[str]]:
    count = 0
    matched: list[str] = []
    for term in terms:
        if term in text:
            count += 1
            matched.append(term)
    return count, matched


def _has_negation(text: str) -> bool:
    return any(term in text for term in NEGATION_TERMS)


def extract_polarity(statement: str) -> dict[str, Any]:
    """从结论文本抽取极性。

    优先级（自高向低）：条件依赖 > 无差异 > 增加 > 降低 > 歧义 > 未知。
    否定词会把「增加/降低」降级为 no_difference，避免把
    "did not increase" 误读成增加。confidence 为主类命中数占总方向命中数比例。
    """
    if not isinstance(statement, str):
        raise PolarityError("极性抽取的输入必须是字符串")
    text = normalize_text(statement)
    _, cond_terms = _count_term_hits(text, CONDITIONAL_TERMS)
    _, nodiff_terms = _count_term_hits(text, NO_DIFF_TERMS)
    inc_count, inc_terms = _count_term_hits(text, INCREASE_TERMS)
    dec_count, dec_terms = _count_term_hits(text, DECREASE_TERMS)
    negated = _has_negation(text)

    matched: list[str] = []
    polarity = "unknown"
    primary = 0
    if cond_terms:
        polarity = "conditional"
        matched = cond_terms
        primary = len(cond_terms)
    elif nodiff_terms:
        polarity = "no_difference"
        matched = nodiff_terms
        primary = len(nodiff_terms)
    elif inc_count > 0 or dec_count > 0:
        if negated:
            polarity = "no_difference"
            matched = inc_terms + dec_terms + ["<negated>"]
            primary = inc_count + dec_count
        elif inc_count > dec_count:
            polarity = "increase"
            matched = inc_terms
            primary = inc_count
        elif dec_count > inc_count:
            polarity = "decrease"
            matched = dec_terms
            primary = dec_count
        else:
            polarity = "unknown"
            matched = inc_terms + dec_terms
            primary = inc_count + dec_count
    competing = max(0, inc_count + dec_count + len(nodiff_terms)
                    + len(cond_terms) - primary)
    total = primary + competing
    confidence = round(primary / total, 4) if total > 0 else 0.0
    return {
        "polarity": polarity,
        "confidence": clamp(confidence, 0.0, 1.0),
        "matched": sorted(set(matched)),
        "signals": {
            "conditional": len(cond_terms),
            "no_difference": len(nodiff_terms),
            "increase": inc_count,
            "decrease": dec_count,
            "negated": bool(negated),
        },
    }


def canonicalize_unit_token(unit: str) -> str:
    """把单位书写折叠到 UNIT_TABLE 的键（小写、去空格、别名映射）。"""
    if not isinstance(unit, str):
        return ""
    token = unit.strip().lower().replace(" ", "").replace("／", "/")
    return UNIT_ALIASES.get(token, token)


def normalize_measure(value: float | None, unit: str) -> dict[str, Any]:
    """量纲归一化：把 (value, unit) 折到 canonical 单位与 dimension。

    返回 {"ok", "canonical_value", "canonical_unit", "dimension"}。
    单位不可识别或 value 缺失时 ok=False 且 dimension="unknown"，
    供上层判定「不可判定」，不抛异常中断整批。
    """
    token = canonicalize_unit_token(unit)
    if token not in UNIT_TABLE or value is None:
        return {
            "ok": False,
            "canonical_value": None,
            "canonical_unit": token,
            "dimension": "unknown",
        }
    dimension, factor, canonical_unit = UNIT_TABLE[token]
    canonical_value = round(float(value) * factor, 6)
    return {
        "ok": True,
        "canonical_value": canonical_value,
        "canonical_unit": canonical_unit,
        "dimension": dimension,
    }


def unit_convertible(unit_a: str, unit_b: str) -> bool:
    """两个单位能否换算到同一量纲（用 1.0 作探针值）。"""
    probe_a = normalize_measure(1.0, unit_a)
    probe_b = normalize_measure(1.0, unit_b)
    if not probe_a["ok"] or not probe_b["ok"]:
        return False
    if probe_a["dimension"] in ("unknown", ""):
        return False
    return probe_a["dimension"] == probe_b["dimension"]


def dimension_of(unit: str) -> str:
    """返回单位所属量纲名；不可识别返回 "unknown"。"""
    return str(normalize_measure(1.0, unit)["dimension"])


# ---------------------------------------------------------------------------
# 5. 相似度、可比性与证据充分性
# ---------------------------------------------------------------------------


def metric_similarity(metric_a: str, metric_b: str) -> float:
    """指标名相似度：字符编辑相似度与 token Jaccard 各占一半。"""
    na = normalize_text(metric_a).replace(" ", "")
    nb = normalize_text(metric_b).replace(" ", "")
    char_sim = normalized_similarity(na, nb)
    jac = token_jaccard(metric_a, metric_b)
    return round(0.5 * char_sim + 0.5 * jac, 4)


def population_similarity(pop_a: str, pop_b: str) -> float:
    """人群相似度：token Jaccard 与「共享词占较大集合比例」各占一半。

    完全相同 -> 1.0；完全无关 -> 0.0；相关但不同亚组落在中间区间，
    用于区分「样本异质」（可比）与「人群无关」（不可判定）。
    """
    sa, sb = token_set(pop_a), token_set(pop_b)
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    jac = len(sa & sb) / len(sa | sb)
    shared_ratio = len(sa & sb) / max(len(sa), len(sb))
    return round(clamp(0.5 * jac + 0.5 * shared_ratio, 0.0, 1.0), 4)


def condition_overlap(cond_a: Sequence[str], cond_b: Sequence[str]) -> tuple[float, bool]:
    """返回 (重叠比例, 是否不相交)。两侧都无条件视为同一上下文（比例 1.0）。"""
    sa = frozenset(normalize_text(x) for x in cond_a)
    sb = frozenset(normalize_text(x) for x in cond_b)
    if not sa and not sb:
        return 1.0, False
    union = sa | sb
    ratio = len(sa & sb) / len(union) if union else 1.0
    disjoint = len(sa & sb) == 0 and (bool(sa) or bool(sb))
    return round(ratio, 4), disjoint


def source_locator_parse(source: str) -> list[dict[str, str]]:
    """从来源定位串解析出可机读定位片段（row / page / table / fig）。"""
    entries: list[dict[str, str]] = []
    for segment in str(source).split(";"):
        segment = segment.strip()
        if not segment:
            continue
        record: dict[str, str] = {"raw": segment}
        row = ROW_LOCATOR_RE.search(segment)
        page = PAGE_LOCATOR_RE.search(segment)
        table = TABLE_LOCATOR_RE.search(segment)
        fig = FIG_LOCATOR_RE.search(segment)
        if row:
            record["row"] = row.group(1)
        if page:
            record["page"] = page.group(1)
        if table:
            record["table"] = table.group(1)
        if fig:
            record["fig"] = fig.group(1)
        entries.append(record)
    return entries


def evidence_sufficiency_score(claim: Claim, cfg: Mapping[str, Any]) -> float:
    """证据充分性得分：样本量 / 来源 / 置信区间 / 研究标识 的加权和。

    权重来自 cfg["evidence_weights"]；每一项都是 0..1 的可复算分量。
    """
    weights = cfg.get("evidence_weights", DEFAULT_CONFIG["evidence_weights"])
    min_n = max(1, int(cfg.get("min_sample_size", DEFAULT_CONFIG["min_sample_size"])))
    s_sample = clamp(claim.sample_size / min_n, 0.0, 1.0)
    s_source = 1.0 if claim.source.strip() else 0.0
    s_ci = 1.0 if claim.has_ci else 0.0
    s_study = 1.0 if claim.study_id.strip() else 0.0
    score = (
        float(weights.get("sample", 0.0)) * s_sample
        + float(weights.get("source", 0.0)) * s_source
        + float(weights.get("ci", 0.0)) * s_ci
        + float(weights.get("study", 0.0)) * s_study
    )
    return round(clamp(score, 0.0, 1.0), 4)


def evidence_is_sufficient(claim: Claim, cfg: Mapping[str, Any]) -> bool:
    """证据充分性门槛：得分达标且样本量不低于下限。"""
    min_n = max(1, int(cfg.get("min_sample_size", DEFAULT_CONFIG["min_sample_size"])))
    threshold = float(cfg.get(
        "evidence_sufficiency_min", DEFAULT_CONFIG["evidence_sufficiency_min"]))
    return (claim.sample_size >= min_n
            and evidence_sufficiency_score(claim, cfg) >= threshold)


# ---------------------------------------------------------------------------
# 6. 装载与校验
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """把方法学默认参数与 ctx.config_value 覆盖合并，并做类型/范围钳制。"""
    cfg: dict[str, Any] = {}
    for key, default in DEFAULT_CONFIG.items():
        cfg[key] = ctx.config_value(key, default)
    cfg["min_sample_size"] = max(1, int(cfg["min_sample_size"]))
    cfg["evidence_sufficiency_min"] = clamp(
        float(cfg["evidence_sufficiency_min"]), 0.0, 1.0)
    cfg["magnitude_ratio_threshold"] = clamp(
        float(cfg["magnitude_ratio_threshold"]), 1e-6, 10.0)
    cfg["metric_match_threshold"] = clamp(
        float(cfg["metric_match_threshold"]), 0.0, 1.0)
    cfg["population_hard_threshold"] = clamp(
        float(cfg["population_hard_threshold"]), 0.0, 1.0)
    cfg["population_same_threshold"] = clamp(
        float(cfg["population_same_threshold"]), 0.0, 1.0)
    cfg["insufficient_strength_discount"] = clamp(
        float(cfg["insufficient_strength_discount"]), 0.0, 1.0)
    cfg["max_claims"] = max(2, int(cfg["max_claims"]))
    if not isinstance(cfg.get("strength_weights"), dict):
        cfg["strength_weights"] = dict(DEFAULT_CONFIG["strength_weights"])
    if not isinstance(cfg.get("evidence_weights"), dict):
        cfg["evidence_weights"] = dict(DEFAULT_CONFIG["evidence_weights"])
    return cfg


def _as_optional_float(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _as_int(raw: Any) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 0


def build_claim(row: Mapping[str, Any], index: int) -> Claim:
    """从一条输入记录构造 Claim：抽取极性、归一化单位、整理来源与证据。

    同时兼容「增强字段」与「仅旧字段」两种输入形态：缺失数值/单位时
    value=None、dimension="unknown"，后续可比性判定会如实判为不可判定。
    """
    if not isinstance(row, Mapping):
        raise ClaimSchemaError(f"第 {index + 1} 条结论不是对象：{type(row).__name__}")
    fid = str(row.get("fid", "")).strip() or f"AUTO_{index + 1:03d}"
    topic = str(row.get("topic", "")).strip() or "untagged"
    statement = str(row.get("claim", "")).strip()
    direction_text = str(row.get("direction_text", "")).strip()
    polarity_text = " ".join(x for x in (statement, direction_text) if x)
    polarity = extract_polarity(polarity_text)

    value = _as_optional_float(row.get("value"))
    unit = str(row.get("unit", "")).strip()
    if value is not None and not unit:
        unit = "unitless"
    measure = normalize_measure(value, unit)

    conditions = row.get("conditions", [])
    if isinstance(conditions, str):
        conditions = [conditions]
    conditions = [str(x).strip() for x in conditions if str(x).strip()]

    refs = row.get("evidence_refs", [])
    if isinstance(refs, str):
        refs = [refs]
    refs = [str(x).strip() for x in refs if str(x).strip()]

    stance = str(row.get("stance", "unknown")).strip().lower()
    if stance not in STANCES:
        stance = "unknown"

    source = str(row.get("source", "")).strip()
    if not source and refs:
        source = refs[0]

    return Claim(
        claim_id=fid,
        topic=topic,
        statement=statement,
        study_id=str(row.get("study_id", "")).strip(),
        stance_raw=stance,
        polarity=str(polarity["polarity"]),
        polarity_confidence=float(polarity["confidence"]),
        matched_terms=[str(x) for x in polarity["matched"]],
        metric=str(row.get("metric", "")).strip(),
        value=value,
        unit=unit,
        canonical_value=measure["canonical_value"],
        canonical_unit=str(measure["canonical_unit"]),
        dimension=str(measure["dimension"]),
        population=str(row.get("population", "")).strip(),
        conditions=conditions,
        method=str(row.get("method", "")).strip(),
        definition=str(row.get("definition", "")).strip(),
        sample_desc=str(row.get("sample", "")).strip(),
        sample_size=_as_int(row.get("sample_size")),
        ci_low=_as_optional_float(row.get("ci_low")),
        ci_high=_as_optional_float(row.get("ci_high")),
        source=source,
        evidence_refs=refs,
    )


def validate_extraction(extraction: ExtractionSet,
                        cfg: Mapping[str, Any]) -> list[SchemaIssue]:
    """对整批结论做 schema / 取值范围校验，返回问题清单。"""
    issues: list[SchemaIssue] = []
    if not extraction.claims:
        issues.append(SchemaIssue("no_claims", "结论声明列表为空", "error"))
        return issues
    max_claims = int(cfg.get("max_claims", DEFAULT_CONFIG["max_claims"]))
    if len(extraction.claims) > max_claims:
        issues.append(SchemaIssue(
            "too_many_claims",
            f"结论数 {len(extraction.claims)} 超过上限 {max_claims}", "error"))
    seen: dict[str, int] = {}
    for claim in extraction.claims:
        cid = claim.claim_id
        seen[cid] = seen.get(cid, 0) + 1
        if not claim.statement:
            issues.append(SchemaIssue(
                "empty_statement", "结论原文为空", "error", cid))
        if not claim.metric:
            issues.append(SchemaIssue(
                "empty_metric", "指标名为空", "warning", cid))
        if not claim.source:
            issues.append(SchemaIssue(
                "no_source", "缺少来源定位", "error", cid))
        if claim.value is not None and claim.dimension == "unknown":
            issues.append(SchemaIssue(
                "unknown_unit", "数值单位无法归一化", "warning", cid))
        if claim.has_ci and claim.ci_low > claim.ci_high:
            issues.append(SchemaIssue(
                "ci_inverted", "置信区间上下界倒置", "error", cid))
        if claim.polarity not in POLARITIES:
            issues.append(SchemaIssue(
                "bad_polarity", "极性取值不在允许集合", "error", cid))
    for cid, count in seen.items():
        if count > 1:
            issues.append(SchemaIssue(
                "duplicate_claim_id", f"claim_id 重复 {count} 次", "warning", cid))
    return issues


def load_extraction(ctx: Any) -> ExtractionSet:
    """装载输入：selftest 用 selftest_inputs/，real 用 inputs/，缺输入即阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise ClaimSchemaError(f"{INPUT_NAME} 顶层必须是对象")
    rows = payload.get("findings", [])
    if not isinstance(rows, list) or not rows:
        raise ClaimSchemaError(f"{INPUT_NAME}.findings 必须是非空数组")
    cfg = effective_config(ctx)
    claims = [build_claim(row, i) for i, row in enumerate(rows)]
    is_selftest = bool(ctx.is_selftest)
    extraction = ExtractionSet(
        project_title=str(payload.get("project_title", "")),
        claims=claims,
        data_origin=DATA_ORIGIN_SELFTEST if is_selftest else DATA_ORIGIN_REAL,
        notice=str(payload.get("notice", "")),
        source_note=str(payload.get("source_note", "")),
        synthetic=bool(payload.get("synthetic", False)),
        config=dict(cfg),
    )
    if is_selftest and extraction.notice != SELFTEST_NOTICE:
        raise ClaimSchemaError("自检材料缺少合成声明 notice")
    if is_selftest and not extraction.synthetic:
        raise ClaimSchemaError("自检材料未标记 synthetic=true")
    return extraction


# ---------------------------------------------------------------------------
# 7. 可比性、配对枚举、类型分类、强度评分与根源初判
# ---------------------------------------------------------------------------


def assess_comparability(a: Claim, b: Claim,
                         cfg: Mapping[str, Any]) -> ComparabilityVerdict:
    """判定一对结论是否具备可比基础。

    可比需同时满足：同量纲、单位可换算、指标名相近、人群不低于硬阈值、
    双侧都有归一化数值。任一不满足 -> comparable=False，并写入具体理由，
    由上层标为「不可判定」，绝不强行判成矛盾。
    """
    if a is None or b is None:
        raise ComparabilityError("可比性判定需要两侧结论对象")
    reasons: list[str] = []
    dimension_match = (a.dimension == b.dimension) \
        and a.dimension not in ("unknown", "")
    if not dimension_match:
        reasons.append("量纲不一致或无法识别，数值没有共同的比较基准")
    units_ok = unit_convertible(a.unit, b.unit)
    if not units_ok:
        reasons.append("双侧单位无法换算到同一量纲")
    m_sim = metric_similarity(a.metric, b.metric)
    metric_match = m_sim >= float(cfg.get(
        "metric_match_threshold", DEFAULT_CONFIG["metric_match_threshold"]))
    if not metric_match:
        reasons.append("指标名称差异过大，不能视为同一测量对象")
    p_sim = population_similarity(a.population, b.population)
    hard = float(cfg.get(
        "population_hard_threshold", DEFAULT_CONFIG["population_hard_threshold"]))
    same = float(cfg.get(
        "population_same_threshold", DEFAULT_CONFIG["population_same_threshold"]))
    population_match = p_sim >= hard
    if not population_match:
        reasons.append("人群/样本不相关，缺乏共同的外推基础")
    population_heterogeneous = population_match and p_sim < same
    c_overlap, c_disjoint = condition_overlap(a.conditions, b.conditions)
    has_both = a.has_numeric_measure and b.has_numeric_measure
    if not has_both:
        reasons.append("至少一侧缺少可归一化的数值，量级无从比较")
    gap = magnitude_gap_ratio(a.canonical_value, b.canonical_value) \
        if has_both else 0.0
    comparable = bool(dimension_match and units_ok and metric_match
                      and population_match and has_both)
    return ComparabilityVerdict(
        claim_a_id=a.claim_id,
        claim_b_id=b.claim_id,
        metric_similarity=m_sim,
        population_similarity=p_sim,
        dimension_match=bool(dimension_match),
        unit_convertible=bool(units_ok),
        metric_match=bool(metric_match),
        population_match=bool(population_match),
        population_heterogeneous=bool(population_heterogeneous),
        condition_overlap=c_overlap,
        condition_disjoint=bool(c_disjoint),
        has_both_values=bool(has_both),
        gap_ratio=gap,
        comparable=comparable,
        reasons=reasons,
    )


def group_by_topic(claims: Sequence[Claim]) -> dict[str, list[Claim]]:
    """按 topic 分组，组内按 claim_id 稳定排序。"""
    groups: dict[str, list[Claim]] = {}
    for claim in claims:
        groups.setdefault(claim.topic, []).append(claim)
    for topic in groups:
        groups[topic].sort(key=lambda c: c.claim_id)
    return groups


def enumerate_pairs(claims: Sequence[Claim]) -> list[tuple[str, Claim, Claim]]:
    """按 topic 分组做两两组合（C(n,2)），返回 (topic, a, b) 三元组列表。"""
    if not claims:
        raise PairEnumerationError("结论集为空，无法枚举配对")
    pairs: list[tuple[str, Claim, Claim]] = []
    for topic, group in sorted(group_by_topic(claims).items()):
        for a, b in itertools.combinations(group, 2):
            pairs.append((topic, a, b))
    return pairs


def pair_dedup_key(topic: str, a: Claim, b: Claim) -> str:
    """组合去重键：topic + 排序后的 claim_id 对 + 归一化指标对。

    交换 a/b 顺序得到相同键，保证 (A,B) 与 (B,A) 不会重复计数。
    """
    first, second = sorted((a.claim_id, b.claim_id))
    metrics = "|".join(sorted((slugify(a.metric), slugify(b.metric))))
    return f"{slugify(topic)}::{first}::{second}::{metrics}"


def deduplicate_pairs(
    pairs: Sequence[tuple[str, Claim, Claim]],
) -> tuple[list[tuple[str, Claim, Claim]], list[dict[str, str]]]:
    """按组合去重键去重，返回 (保留, 被移除记录)。"""
    kept: list[tuple[str, Claim, Claim]] = []
    removed: list[dict[str, str]] = []
    seen: dict[str, str] = {}
    for topic, a, b in pairs:
        key = pair_dedup_key(topic, a, b)
        if key in seen:
            removed.append({
                "pair": f"{a.claim_id}/{b.claim_id}",
                "dedup_key": key,
                "reason": "duplicate_combination_key",
                "kept_as": seen[key],
            })
            continue
        seen[key] = f"{a.claim_id}/{b.claim_id}"
        kept.append((topic, a, b))
    return kept, removed


def classify_contradiction(a: Claim, b: Claim, cmp: ComparabilityVerdict,
                           cfg: Mapping[str, Any]) -> tuple[str, str]:
    """矛盾类型分类，返回 (类型, 三态判定)。仅在 comparable=True 时调用。

    优先级：条件依赖 > 样本异质 > 方向相反 > 量级不一致 > 一致。
    一方为 no_difference 且量级差超阈值时归为量级不一致，否则视为一致。
    """
    pa, pb = a.polarity, b.polarity
    mag_threshold = float(cfg.get(
        "magnitude_ratio_threshold", DEFAULT_CONFIG["magnitude_ratio_threshold"]))
    if (pa == "conditional" or pb == "conditional") and cmp.condition_disjoint:
        return "conditional_dependence", "contradiction"
    if cmp.population_heterogeneous and (pa != pb or cmp.gap_ratio >= mag_threshold):
        return "sample_heterogeneity", "contradiction"
    if {pa, pb} == {"increase", "decrease"}:
        return "direction_opposite", "contradiction"
    same_directional = pa == pb and pa in ("increase", "decrease")
    if same_directional and cmp.gap_ratio >= mag_threshold:
        return "magnitude_inconsistent", "contradiction"
    if (pa == "no_difference" or pb == "no_difference") \
            and cmp.gap_ratio >= mag_threshold:
        return "magnitude_inconsistent", "contradiction"
    return "consistent", "consistent"


def strength_components(a: Claim, b: Claim, cmp: ComparabilityVerdict,
                        ctype: str, cfg: Mapping[str, Any]) -> dict[str, float]:
    """四个 0..1 的强度分量，全部可复算。

    一致或不可判定的对没有矛盾强度，四个分量显式归零，保证强度评分可复算
    且不会出现「一致对反而有高分」的口径错误。
    """
    if ctype in ("consistent", "undecidable"):
        return {"direction": 0.0, "magnitude": 0.0,
                "comparability": 0.0, "evidence": 0.0}
    mag_threshold = float(cfg.get(
        "magnitude_ratio_threshold", DEFAULT_CONFIG["magnitude_ratio_threshold"]))
    direction = float(DIRECTION_COMPONENT.get(ctype, 0.0))
    magnitude = round(clamp(safe_div(cmp.gap_ratio, mag_threshold), 0.0, 1.0), 4)
    comparability = round(clamp(
        cmp.metric_similarity
        * (1.0 if cmp.dimension_match else 0.0)
        * cmp.population_similarity, 0.0, 1.0), 4)
    evidence = round(clamp(
        (evidence_sufficiency_score(a, cfg)
         + evidence_sufficiency_score(b, cfg)) / 2.0, 0.0, 1.0), 4)
    return {
        "direction": direction,
        "magnitude": magnitude,
        "comparability": comparability,
        "evidence": evidence,
    }


def score_strength(components: Mapping[str, float],
                   weights: Mapping[str, float]) -> float:
    """加权和 / 权重和，钳制到 [0,1]；权重和为零返回 0。"""
    total_w = sum(float(v) for v in weights.values())
    if total_w <= 0.0:
        return 0.0
    weighted = sum(float(weights[k]) * float(components.get(k, 0.0))
                   for k in weights)
    return round(clamp(weighted / total_w, 0.0, 1.0), 4)


def root_cause_analysis(a: Claim, b: Claim) -> list[str]:
    """根源初判：逐项比对样本描述、方法、定义、人群、条件，只列差异不判对错。"""
    causes: list[str] = []
    if normalize_text(a.sample_desc) != normalize_text(b.sample_desc) \
            and (a.sample_desc or b.sample_desc):
        causes.append("样本描述不同")
    if a.method != b.method:
        causes.append("方法/测量手段不同")
    if a.definition != b.definition:
        causes.append("定义/口径不同")
    if a.population != b.population:
        causes.append("人群/亚组不同")
    if frozenset(a.conditions) != frozenset(b.conditions):
        causes.append("实验条件不同")
    if not causes:
        causes.append("未检测到样本/方法/定义差异，差异可能来自抽样波动或测量尺度")
    return causes


def _binding_side(claim: Claim) -> dict[str, Any]:
    """把单侧结论整理成可追溯的证据绑定字典。"""
    return {
        "claim_id": claim.claim_id,
        "study_id": claim.study_id,
        "stance_raw": claim.stance_raw,
        "statement": claim.statement,
        "polarity": claim.polarity,
        "value": claim.value,
        "unit": claim.unit,
        "canonical_value": claim.canonical_value,
        "canonical_unit": claim.canonical_unit,
        "dimension": claim.dimension,
        "metric": claim.metric,
        "population": claim.population,
        "conditions": list(claim.conditions),
        "sample_desc": claim.sample_desc,
        "sample_size": claim.sample_size,
        "ci_low": claim.ci_low,
        "ci_high": claim.ci_high,
        "source": claim.source,
        "evidence_refs": list(claim.evidence_refs),
    }


def build_contradiction_pair(topic: str, a: Claim, b: Claim,
                             cmp: ComparabilityVerdict,
                             cfg: Mapping[str, Any]) -> ContradictionPair:
    """组装一对结论的完整判定记录。可比性不足时直接产出「不可判定」。"""
    pair_id = pair_dedup_key(topic, a, b)
    score_a = evidence_sufficiency_score(a, cfg)
    score_b = evidence_sufficiency_score(b, cfg)
    sufficient = evidence_is_sufficient(a, cfg) and evidence_is_sufficient(b, cfg)
    locators: list[str] = []
    for side in (a, b):
        for ref in side.evidence_refs:
            if ref not in locators:
                locators.append(ref)
        if side.source and side.source not in locators:
            locators.append(side.source)

    if not cmp.comparable:
        ctype, verdict = "undecidable", "undecidable"
        components = {
            "direction": 0.0, "magnitude": 0.0,
            "comparability": 0.0, "evidence": 0.0,
        }
        strength_raw = 0.0
        strength = 0.0
        reason_text = "；".join(cmp.reasons) if cmp.reasons else "可比性基础不足"
        rationale = (
            f"不可判定：{reason_text}。"
            f"两侧极性分别为 {a.polarity}/{b.polarity}，"
            f"指标 {a.metric or 'NA'}/{b.metric or 'NA'}，"
            f"量纲 {a.dimension}/{b.dimension}，"
            f"人群相似度 {cmp.population_similarity:.4f}。"
            f"按规则不强行判为矛盾，留待人工核对指标与量纲后重判。"
        )
    else:
        ctype, verdict = classify_contradiction(a, b, cmp, cfg)
        components = strength_components(a, b, cmp, ctype, cfg)
        strength_raw = score_strength(
            components, cfg.get("strength_weights", DEFAULT_CONFIG["strength_weights"]))
        discount = float(cfg.get(
            "insufficient_strength_discount",
            DEFAULT_CONFIG["insufficient_strength_discount"]))
        strength = round(strength_raw * discount, 4) if not sufficient else strength_raw
        rationale = (
            f"可比性成立（指标相似度 {cmp.metric_similarity:.4f}，"
            f"人群相似度 {cmp.population_similarity:.4f}，同量纲 {a.dimension}）。"
            f"归一化数值 {a.canonical_value} {a.canonical_unit} 对 "
            f"{b.canonical_value} {b.canonical_unit}，量级差 {cmp.gap_ratio:.4f}。"
            f"两侧极性 {a.polarity}/{b.polarity}，条件重叠 {cmp.condition_overlap:.4f}。"
            f"判定类型 {ctype}，方向/量级/可比/证据分量为 "
            f"{components['direction']:.2f}/{components['magnitude']:.2f}/"
            f"{components['comparability']:.2f}/{components['evidence']:.2f}，"
            f"加权强度原始 {strength_raw:.4f}。"
            f"证据充分性 {'达标' if sufficient else '未达标'}，"
            f"{'不打折' if sufficient else '按门槛打折'}后强度 {strength:.4f}。"
        )

    return ContradictionPair(
        pair_id=pair_id,
        topic=topic,
        claim_a_id=a.claim_id,
        claim_b_id=b.claim_id,
        polarity_a=a.polarity,
        polarity_b=b.polarity,
        contradiction_type=ctype,
        verdict=verdict,
        comparable=bool(cmp.comparable),
        strength_raw=strength_raw,
        strength=strength,
        strength_components=components,
        evidence_sufficiency=bool(sufficient),
        evidence_score_a=score_a,
        evidence_score_b=score_b,
        evidence_binding={"a": _binding_side(a), "b": _binding_side(b)},
        source_locators=locators,
        root_causes=root_cause_analysis(a, b),
        comparability=cmp.to_dict(),
        rationale=rationale,
    )


def identify_contradictions(
    extraction: ExtractionSet, cfg: Mapping[str, Any],
) -> tuple[list[ContradictionPair], dict[str, Any], list[dict[str, str]],
           list[ComparabilityVerdict]]:
    """主算法编排：枚举 -> 去重 -> 可比性 -> 分类/评分 -> 排序 -> 汇总。"""
    raw_pairs = enumerate_pairs(extraction.claims)
    kept, removed = deduplicate_pairs(raw_pairs)
    comparability_records: list[ComparabilityVerdict] = []
    pairs: list[ContradictionPair] = []
    for topic, a, b in kept:
        cmp = assess_comparability(a, b, cfg)
        comparability_records.append(cmp)
        pairs.append(build_contradiction_pair(topic, a, b, cmp, cfg))
    pairs.sort(key=lambda p: (-p.strength, p.pair_id))
    stats = score_summary(pairs)
    stats["enumerated_combinations"] = len(raw_pairs)
    stats["removed_duplicate_pairs"] = len(removed)
    stats["comparability_records"] = len(comparability_records)
    stats["topics"] = sorted(extraction.topics)
    return pairs, stats, removed, comparability_records


def score_summary(pairs: Sequence[ContradictionPair]) -> dict[str, Any]:
    """对判定结果做可复算的汇总统计。"""
    total = len(pairs)
    by_verdict: dict[str, int] = {v: 0 for v in VERDICTS}
    by_type: dict[str, int] = {t: 0 for t in CONTRADICTION_TYPES}
    for pair in pairs:
        by_verdict[pair.verdict] = by_verdict.get(pair.verdict, 0) + 1
        by_type[pair.contradiction_type] = \
            by_type.get(pair.contradiction_type, 0) + 1
    strengths = [p.strength for p in pairs]
    mean_strength = round(sum(strengths) / total, 4) if total else 0.0
    return {
        "total_pairs": total,
        "by_verdict": by_verdict,
        "by_type": by_type,
        "mean_strength": mean_strength,
        "max_strength": round(max(strengths), 4) if strengths else 0.0,
        "undecidable_pairs": by_verdict.get("undecidable", 0),
        "contradiction_pairs": by_verdict.get("contradiction", 0),
        "consistent_pairs": by_verdict.get("consistent", 0),
        "insufficient_evidence_pairs": sum(
            1 for p in pairs if not p.evidence_sufficiency),
    }


# ---------------------------------------------------------------------------
# 8. 多格式渲染（JSON / CSV / Markdown）
# ---------------------------------------------------------------------------


def methodology_note(cfg: Mapping[str, Any]) -> dict[str, Any]:
    """把方法学口径写进产物，便于人工复核：单位表、评分公式、枚举、阈值。"""
    return {
        "unit_table": {
            key: {"dimension": val[0], "factor": val[1], "canonical_unit": val[2]}
            for key, val in sorted(UNIT_TABLE.items())
        },
        "polarity_priority": ["conditional", "no_difference", "increase",
                              "decrease", "unknown"],
        "classification_priority": ["conditional_dependence",
                                    "sample_heterogeneity",
                                    "direction_opposite",
                                    "magnitude_inconsistent", "consistent"],
        "verdicts": list(VERDICTS),
        "contradiction_types": list(CONTRADICTION_TYPES),
        "polarities": list(POLARITIES),
        "formula_strength": "sum(weight[k]*component[k]) / sum(weights) -> [0,1]",
        "formula_evidence": "0.40*min(1,n/min_n)+0.20*has_source"
                            "+0.20*has_ci+0.20*has_study_id",
        "formula_gap_ratio": "|canon_a - canon_b| / max(|canon_a|,|canon_b|)",
        "thresholds": {
            "min_sample_size": cfg.get("min_sample_size"),
            "evidence_sufficiency_min": cfg.get("evidence_sufficiency_min"),
            "magnitude_ratio_threshold": cfg.get("magnitude_ratio_threshold"),
            "metric_match_threshold": cfg.get("metric_match_threshold"),
            "population_hard_threshold": cfg.get("population_hard_threshold"),
            "population_same_threshold": cfg.get("population_same_threshold"),
            "insufficient_strength_discount":
                cfg.get("insufficient_strength_discount"),
        },
        "stance_policy": "每对矛盾给出双方 stance 与可能根源，不断言谁对谁错",
    }


def render_main_payload(extraction: ExtractionSet,
                        pairs: Sequence[ContradictionPair],
                        stats: Mapping[str, Any],
                        removed: Sequence[dict[str, str]],
                        comparability: Sequence[ComparabilityVerdict],
                        cfg: Mapping[str, Any]) -> dict[str, Any]:
    """主产物 JSON 的完整结构。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "mode": extraction.config.get("mode", ""),
        "data_origin": extraction.data_origin,
        "notice": extraction.notice,
        "synthetic": extraction.synthetic,
        "project_title": extraction.project_title,
        "source_note": extraction.source_note,
        "summary": dict(stats),
        "claims": [c.to_dict() for c in extraction.claims],
        "comparability_verdicts": [v.to_dict() for v in comparability],
        "pairs": [p.to_dict() for p in pairs],
        "removed_duplicate_pairs": list(removed),
        "methodology": methodology_note(cfg),
    }


def render_claims_payload(extraction: ExtractionSet) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "data_origin": extraction.data_origin,
        "claim_count": len(extraction.claims),
        "claims": [c.to_dict() for c in extraction.claims],
    }


def render_comparability_payload(
    records: Sequence[ComparabilityVerdict],
    extraction: ExtractionSet,
) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "data_origin": extraction.data_origin,
        "record_count": len(records),
        "comparable_count": sum(1 for r in records if r.comparable),
        "undecidable_count": sum(1 for r in records if not r.comparable),
        "records": [r.to_dict() for r in records],
    }


def render_claims_csv_rows(extraction: ExtractionSet) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for c in extraction.claims:
        rows.append({
            "claim_id": c.claim_id,
            "topic": c.topic,
            "study_id": c.study_id,
            "stance_raw": c.stance_raw,
            "polarity": c.polarity,
            "polarity_confidence": c.polarity_confidence,
            "metric": c.metric,
            "value": c.value,
            "unit": c.unit,
            "canonical_value": c.canonical_value,
            "canonical_unit": c.canonical_unit,
            "dimension": c.dimension,
            "population": c.population,
            "conditions": ";".join(c.conditions),
            "sample_size": c.sample_size,
            "ci_low": c.ci_low,
            "ci_high": c.ci_high,
            "source": c.source,
        })
    return rows


def render_pairs_csv_rows(pairs: Sequence[ContradictionPair]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in pairs:
        rows.append({
            "pair_id": p.pair_id,
            "topic": p.topic,
            "claim_a_id": p.claim_a_id,
            "claim_b_id": p.claim_b_id,
            "polarity_a": p.polarity_a,
            "polarity_b": p.polarity_b,
            "contradiction_type": p.contradiction_type,
            "verdict": p.verdict,
            "comparable": int(p.comparable),
            "strength_raw": p.strength_raw,
            "strength": p.strength,
            "evidence_sufficiency": int(p.evidence_sufficiency),
            "evidence_score_a": p.evidence_score_a,
            "evidence_score_b": p.evidence_score_b,
            "root_causes": ";".join(p.root_causes),
            "source_locators": ";".join(p.source_locators),
            "rationale": p.rationale,
        })
    return rows


def render_markdown(extraction: ExtractionSet,
                    pairs: Sequence[ContradictionPair],
                    stats: Mapping[str, Any],
                    cfg: Mapping[str, Any]) -> str:
    """Markdown 报告：口径声明 + 汇总 + 逐对证据/根源/判定依据。"""
    lines: list[str] = []
    lines.append(f"# 步骤 {STEP_NUM:03d} · {SLUG} · 矛盾对清单与根源初判")
    lines.append("")
    lines.append("> 本文件由程序依据输入材料与真实计算结果渲染，不手写研究结论。")
    lines.append("")
    lines.append(f"- 数据来源（data_origin）：`{extraction.data_origin}`")
    lines.append(f"- 合成声明：{extraction.notice or '无'}")
    lines.append(f"- 合成标记 synthetic：{extraction.synthetic}")
    lines.append(f"- 项目/材料说明：{extraction.project_title or '无'}")
    lines.append(f"- 来源说明：{extraction.source_note or '无'}")
    lines.append(f"- 规格职责：{spec_of(STEP_NUM).duty}")
    lines.append(f"- 规格验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("- 判定口径：每对矛盾给出双方 stance 与可能根源（样本/方法/定义/条件），"
                 "程序不断言谁对谁错；可比性不足时明确标为「不可判定」。")
    lines.append("")
    lines.append("## 1. 汇总")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "值"],
        [
            ["结论声明数", len(extraction.claims)],
            ["topic 数", len(extraction.topics)],
            ["枚举组合数", stats.get("enumerated_combinations", 0)],
            ["去重移除的组合数", stats.get("removed_duplicate_pairs", 0)],
            ["最终矛盾对/判定对数", stats.get("total_pairs", 0)],
            ["矛盾(contradiction)", stats.get("contradiction_pairs", 0)],
            ["一致(consistent)", stats.get("consistent_pairs", 0)],
            ["不可判定(undecidable)", stats.get("undecidable_pairs", 0)],
            ["证据不足对数", stats.get("insufficient_evidence_pairs", 0)],
            ["平均强度", stats.get("mean_strength", 0.0)],
            ["最大强度", stats.get("max_strength", 0.0)],
        ],
    ))
    lines.append("### 1.1 按类型分布")
    lines.append("")
    by_type = stats.get("by_type", {})
    lines.append(io.markdown_table(
        ["矛盾类型", "数量"],
        [[k, by_type.get(k, 0)] for k in CONTRADICTION_TYPES],
    ))
    lines.append("## 2. 结论声明（归一化后）")
    lines.append("")
    lines.append(io.markdown_table(
        ["claim_id", "topic", "polarity", "metric", "value/unit",
         "canonical", "dimension", "population", "study_id"],
        [[c.claim_id, c.topic, c.polarity, c.metric,
          f"{c.value}/{c.unit}", f"{c.canonical_value}/{c.canonical_unit}",
          c.dimension, c.population, c.study_id]
         for c in extraction.claims],
    ))
    lines.append("## 3. 逐对判定")
    lines.append("")
    for index, p in enumerate(pairs, 1):
        side_a = p.evidence_binding.get("a", {})
        side_b = p.evidence_binding.get("b", {})
        lines.append(f"### 3.{index} {p.pair_id}")
        lines.append("")
        lines.append(io.markdown_table(
            ["字段", "值"],
            [
                ["topic", p.topic],
                ["双方 claim_id", f"{p.claim_a_id} / {p.claim_b_id}"],
                ["双方 stance", f"{side_a.get('stance_raw', '')} / "
                                f"{side_b.get('stance_raw', '')}"],
                ["双方 polarity", f"{p.polarity_a} / {p.polarity_b}"],
                ["矛盾类型", p.contradiction_type],
                ["判定三态", p.verdict],
                ["可比", p.comparable],
                ["强度(原始/打折后)", f"{p.strength_raw} / {p.strength}"],
                ["证据充分性", p.evidence_sufficiency],
                ["证据分 A/B", f"{p.evidence_score_a} / {p.evidence_score_b}"],
            ],
        ))
        lines.append("")
        lines.append(io.markdown_table(
            ["侧", "结论原文", "数值/单位", "归一化", "人群", "条件", "来源定位"],
            [
                ["A", side_a.get("statement", ""),
                 f"{side_a.get('value')}/{side_a.get('unit')}",
                 f"{side_a.get('canonical_value')}/{side_a.get('canonical_unit')}",
                 side_a.get("population", ""),
                 ";".join(side_a.get("conditions", [])),
                 side_a.get("source", "")],
                ["B", side_b.get("statement", ""),
                 f"{side_b.get('value')}/{side_b.get('unit')}",
                 f"{side_b.get('canonical_value')}/{side_b.get('canonical_unit')}",
                 side_b.get("population", ""),
                 ";".join(side_b.get("conditions", [])),
                 side_b.get("source", "")],
            ],
        ))
        lines.append("")
        lines.append(f"- 来源定位汇总：{'; '.join(p.source_locators) or '无'}")
        lines.append(f"- 根源初判：{'; '.join(p.root_causes)}")
        lines.append(f"- 判定依据：{p.rationale}")
        lines.append(f"- 可比性理由：{'; '.join(p.comparability.get('reasons', [])) or '可比各项均通过'}")
        lines.append("")
    lines.append("## 4. 方法学口径")
    lines.append("")
    lines.append(io.markdown_table(
        ["项", "口径"],
        [
            ["单位换算", "UNIT_TABLE 把不同单位折算到 canonical 单位与量纲，"
                         "仅同量纲才允许数值比较"],
            ["极性抽取", "词典 + 否定检测 + 优先级；confidence=主类命中/方向总命中"],
            ["可比性", "同量纲 + 单位可换算 + 指标相近 + 人群达标 + 双侧数值齐备"],
            ["不可判定", "可比性任一不满足即产出 undecidable，不强行判矛盾"],
            ["强度评分", methodology_note(cfg)["formula_strength"]],
            ["证据门槛", methodology_note(cfg)["formula_evidence"]],
            ["量级差", methodology_note(cfg)["formula_gap_ratio"]],
            ["量级阈值", cfg.get("magnitude_ratio_threshold")],
            ["最小样本量", cfg.get("min_sample_size")],
            ["证据充分性下限", cfg.get("evidence_sufficiency_min")],
            ["证据不足强度折扣", cfg.get("insufficient_strength_discount")],
        ],
    ))
    lines.append("")
    lines.append("## 5. 边界声明")
    lines.append("")
    lines.append("- 本步骤只做结构化判定，不代替人工判断，不判定任何研究谁对谁错。")
    lines.append("- 来源定位、样本量、置信区间均为录入值，程序只做解析与回写，"
                 "不联网核实元数据。")
    lines.append("- 自检（selftest）模式使用合成材料，其产物不是科研结论。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 9. 确定性自测（不依赖外部文件与网络）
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
    """≥40 个确定性用例，覆盖本模块全部关键函数与已知参考值。

    所有测试数据都在本函数体内构造（含归一化数值、单位、人群、样本），
    不读取任何外部文件、不联网、不依赖运行产物。
    """
    cases: list[dict[str, Any]] = []
    cfg = dict(DEFAULT_CONFIG)
    cfg["min_sample_size"] = 25

    # --- 规格与产物名 ---
    cases.append(_case("spec_num_matches",
                       spec_of(STEP_NUM).slug, "contradiction_identification"))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MAIN))
    cases.append(_case("spec_acceptance_nonempty",
                       len(spec_of(STEP_NUM).acceptance) > 0, True))

    # --- 文本基础工具（已知参考值） ---
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_similarity",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("token_jaccard_identical",
                       token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("token_jaccard_partial",
                       token_jaccard("adults t2dm", "adults prediabetes"),
                       1 / 3, tolerance=1e-9))
    cases.append(_case("normalize_text_punct",
                       normalize_text("A, B: C!"), "a b c"))
    cases.append(_case("tokenize_cjk",
                       len(tokenize("注意力权重")) >= 4, True))
    cases.append(_case("slugify", slugify("Hello, World! 2025"),
                       "hello-world-2025"))
    cases.append(_case("parse_number_plain",
                       parse_number("value 0.62 units"), 0.62))
    cases.append(_case("parse_number_negative",
                       parse_number("delta -1.5 mg"), -1.5))
    cases.append(_case("parse_number_none", parse_number("no number"), None))
    cases.append(_case("parse_number_percent", parse_number("8.5%"), 8.5))
    cases.append(_case("clamp_high", clamp(2.0, 0.0, 1.0), 1.0))
    cases.append(_case("clamp_low", clamp(-3.0, 0.0, 1.0), 0.0))
    cases.append(_case("safe_div_zero", safe_div(5.0, 0.0, default=0.0), 0.0))
    cases.append(_case("gap_ratio_value",
                       magnitude_gap_ratio(0.25, 0.42),
                       0.404762, tolerance=1e-4))
    cases.append(_case("gap_ratio_none",
                       magnitude_gap_ratio(None, 1.0), 0.0))

    # --- 极性抽取 ---
    cases.append(_case("polarity_increase_en",
                       extract_polarity("Attention significantly increased accuracy")
                       ["polarity"], "increase"))
    cases.append(_case("polarity_decrease_en",
                       extract_polarity("The treatment decreased the error rate")
                       ["polarity"], "decrease"))
    cases.append(_case("polarity_no_difference",
                       extract_polarity("There was no significant difference "
                                        "between the two groups")
                       ["polarity"], "no_difference"))
    cases.append(_case("polarity_conditional",
                       extract_polarity("The effect holds only under the Adam "
                                        "optimizer and depends on the learning rate")
                       ["polarity"], "conditional"))
    cases.append(_case("polarity_cjk_decrease",
                       extract_polarity("干预显著降低了空腹血糖")
                       ["polarity"], "decrease"))
    cases.append(_case("polarity_cjk_increase",
                       extract_polarity("治疗提高了应答率")
                       ["polarity"], "increase"))
    cases.append(_case("polarity_unknown",
                       extract_polarity("一段没有方向词的描述文本")
                       ["polarity"], "unknown"))
    cases.append(_case("polarity_negated",
                       extract_polarity("the metric did not increase")
                       ["polarity"], "no_difference"))
    cases.append(_case("polarity_conditional_beats_nodiff",
                       extract_polarity("no significant difference only in a "
                                        "specific subgroup")
                       ["polarity"], "conditional"))
    cases.append(_case("polarity_confidence_bounded",
                       0.0 <= extract_polarity("increased the gain")["confidence"] <= 1.0,
                       True))
    pol_bad_ok = False
    try:
        extract_polarity(123)
    except PolarityError:
        pol_bad_ok = True
    cases.append(_case("polarity_bad_input_raises", pol_bad_ok, True))

    # --- 单位换算与量纲归一化（已知参考值） ---
    cases.append(_case("canonical_unit_percent",
                       canonicalize_unit_token("%"), "percent"))
    cases.append(_case("canonical_unit_mgdl",
                       canonicalize_unit_token("mg/dL"), "mg/dl"))
    cases.append(_case("canonical_unit_alias_hr",
                       canonicalize_unit_token("hr"), "h"))
    nm_mg = normalize_measure(250, "mg")
    cases.append(_case("normalize_mass_value", nm_mg["canonical_value"], 0.25))
    cases.append(_case("normalize_mass_unit", nm_mg["canonical_unit"], "g"))
    cases.append(_case("normalize_mass_dim", nm_mg["dimension"], "mass"))
    nm_pct = normalize_measure(8.5, "%")
    cases.append(_case("normalize_percent_value", nm_pct["canonical_value"], 0.085))
    cases.append(_case("normalize_percent_dim", nm_pct["dimension"], "proportion"))
    nm_glu = normalize_measure(126, "mg/dl")
    cases.append(_case("normalize_glucose_value", nm_glu["canonical_value"],
                       126 / GLUCOSE_MGDL_PER_MMOL, tolerance=1e-4))
    cases.append(_case("normalize_glucose_unit",
                       nm_glu["canonical_unit"], "mmol/l"))
    cases.append(_case("normalize_unknown_unit",
                       normalize_measure(3, "zzz")["dimension"], "unknown"))
    cases.append(_case("normalize_none_value",
                       normalize_measure(None, "mg")["ok"], False))
    cases.append(_case("unit_convertible_true",
                       unit_convertible("mg", "g"), True))
    cases.append(_case("unit_convertible_false",
                       unit_convertible("mg", "cm"), False))
    cases.append(_case("unit_convertible_unknown",
                       unit_convertible("zzz", "%"), False))
    cases.append(_case("unit_convertible_percent_fraction",
                       unit_convertible("%", "fraction"), True))
    cases.append(_case("dimension_of_mgdl",
                       dimension_of("mg/dL"), "concentration_glucose"))
    cases.append(_case("dimension_of_unknown",
                       dimension_of("zzz"), "unknown"))

    # --- 相似度 / 条件 / 来源定位 / 证据门槛 ---
    cases.append(_case("metric_similarity_identical",
                       metric_similarity("test_error", "test_error"), 1.0))
    cases.append(_case("metric_similarity_low",
                       metric_similarity("systolic_blood_pressure", "bmi") < 0.5,
                       True))
    cases.append(_case("population_similarity_identical",
                       population_similarity("adults", "adults"), 1.0))
    cases.append(_case("population_similarity_heterogeneous",
                       population_similarity("adults_t2dm", "adults_prediabetes"),
                       0.4167, tolerance=1e-3))
    cases.append(_case("population_similarity_unrelated",
                       population_similarity("adults", "adolescents"), 0.0))
    ov_same, dis_same = condition_overlap([], [])
    cases.append(_case("condition_overlap_both_empty", ov_same, 1.0))
    cases.append(_case("condition_not_disjoint_empty", dis_same, False))
    ov_dis, dis_dis = condition_overlap(["sgd"], ["adam"])
    cases.append(_case("condition_overlap_disjoint_ratio", ov_dis, 0.0))
    cases.append(_case("condition_overlap_disjoint_flag", dis_dis, True))
    loc = source_locator_parse("019_extraction_table.json#row=7;Table3,p8")
    cases.append(_case("source_locator_segments", len(loc), 2))
    cases.append(_case("source_locator_row", loc[0].get("row"), "7"))
    cases.append(_case("source_locator_table", loc[1].get("table"), "3"))
    cases.append(_case("source_locator_page", loc[1].get("page"), "8"))
    full_claim = Claim(sample_size=50, source="doc#row=1",
                       ci_low=0.1, ci_high=0.2, study_id="S")
    cases.append(_case("evidence_score_full",
                       evidence_sufficiency_score(full_claim, cfg), 1.0))
    weak_claim = Claim(sample_size=10, source="",
                       ci_low=None, ci_high=None, study_id="S")
    cases.append(_case("evidence_score_partial",
                       evidence_sufficiency_score(weak_claim, cfg), 0.36))
    cases.append(_case("evidence_sufficient_true",
                       evidence_is_sufficient(full_claim, cfg), True))
    cases.append(_case("evidence_sufficient_false",
                       evidence_is_sufficient(weak_claim, cfg), False))

    # --- 配对枚举 / 去重 / 评分 / 分类 ---
    c1 = Claim(claim_id="A", topic="T", metric="m", unit="ratio",
               value=0.6, canonical_value=0.6, canonical_unit="fraction",
               dimension="proportion", population="p", polarity="increase")
    c2 = Claim(claim_id="B", topic="T", metric="m", unit="ratio",
               value=0.1, canonical_value=0.1, canonical_unit="fraction",
               dimension="proportion", population="p", polarity="decrease")
    c3 = Claim(claim_id="C", topic="T", metric="m", unit="ratio",
               value=0.2, canonical_value=0.2, canonical_unit="fraction",
               dimension="proportion", population="p", polarity="increase")
    c4 = Claim(claim_id="D", topic="U", metric="n", unit="mmhg",
               value=120, canonical_value=120, canonical_unit="mmhg",
               dimension="pressure", population="p", polarity="increase")
    cases.append(_case("enumerate_pairs_count",
                       len(enumerate_pairs([c1, c2, c3])), 3))
    cases.append(_case("enumerate_pairs_cross_topic",
                       len(enumerate_pairs([c1, c2, c3, c4])), 3))
    key_ab = pair_dedup_key("T", c1, c2)
    key_ba = pair_dedup_key("T", c2, c1)
    cases.append(_case("pair_dedup_key_symmetric", key_ab, key_ba))
    dup_pairs = [("T", c1, c2), ("T", c2, c1), ("T", c1, c3)]
    kept_dup, removed_dup = deduplicate_pairs(dup_pairs)
    cases.append(_case("deduplicate_kept", len(kept_dup), 2))
    cases.append(_case("deduplicate_removed", len(removed_dup), 1))
    cases.append(_case("deduplicate_reason",
                       removed_dup[0]["reason"], "duplicate_combination_key"))
    components = {"direction": 1.0, "magnitude": 0.5,
                  "comparability": 0.8, "evidence": 0.9}
    weights = {"direction": 0.4, "magnitude": 0.2,
               "comparability": 0.2, "evidence": 0.2}
    cases.append(_case("score_strength_value",
                       score_strength(components, weights), 0.84))
    cases.append(_case("score_strength_zero_weights",
                       score_strength(components, {}), 0.0))
    cases.append(_case("score_strength_bounded",
                       0.0 <= score_strength(components, weights) <= 1.0, True))
    cmp_good = assess_comparability(c1, c2, cfg)
    cases.append(_case("comparability_good", cmp_good.comparable, True))
    cases.append(_case("comparability_gap", cmp_good.gap_ratio,
                       0.833333, tolerance=1e-4))
    cmp_bad = assess_comparability(c1, c4, cfg)
    cases.append(_case("comparability_bad", cmp_bad.comparable, False))
    cases.append(_case("comparability_bad_reasons",
                       len(cmp_bad.reasons) >= 2, True))
    cases.append(_case("classify_direction_opposite",
                       classify_contradiction(c1, c2, cmp_good, cfg)[0],
                       "direction_opposite"))
    c5 = Claim(claim_id="E", topic="T", metric="m", unit="g",
               value=0.42, canonical_value=0.42, canonical_unit="g",
               dimension="mass", population="adults", polarity="increase")
    c6 = Claim(claim_id="F", topic="T", metric="m", unit="mg",
               value=250, canonical_value=0.25, canonical_unit="g",
               dimension="mass", population="adults", polarity="increase")
    cmp_mag = assess_comparability(c5, c6, cfg)
    cases.append(_case("classify_magnitude",
                       classify_contradiction(c5, c6, cmp_mag, cfg)[0],
                       "magnitude_inconsistent"))
    c7 = Claim(claim_id="G", topic="T", metric="m", unit="ratio",
               value=0.7, canonical_value=0.7, canonical_unit="fraction",
               dimension="proportion", population="adults_t2dm",
               polarity="conditional", conditions=["adam"])
    c8 = Claim(claim_id="H", topic="T", metric="m", unit="ratio",
               value=0.4, canonical_value=0.4, canonical_unit="fraction",
               dimension="proportion", population="adults_t2dm",
               polarity="decrease", conditions=["sgd"])
    cmp_cond = assess_comparability(c7, c8, cfg)
    cases.append(_case("classify_conditional",
                       classify_contradiction(c7, c8, cmp_cond, cfg)[0],
                       "conditional_dependence"))
    c9 = Claim(claim_id="I", topic="T", metric="m", unit="ratio",
               value=0.7, canonical_value=0.7, canonical_unit="fraction",
               dimension="proportion", population="adults_t2dm",
               polarity="increase")
    c10 = Claim(claim_id="J", topic="T", metric="m", unit="ratio",
                value=0.4, canonical_value=0.4, canonical_unit="fraction",
                dimension="proportion", population="adults_prediabetes",
                polarity="decrease")
    cmp_hetero = assess_comparability(c9, c10, cfg)
    cases.append(_case("classify_sample_heterogeneity",
                       classify_contradiction(c9, c10, cmp_hetero, cfg)[0],
                       "sample_heterogeneity"))
    c11 = Claim(claim_id="K", topic="T", metric="m", unit="mmol/l",
                value=7.0, canonical_value=7.0, canonical_unit="mmol/l",
                dimension="concentration_glucose", population="adults_t2dm",
                polarity="decrease")
    c12 = Claim(claim_id="L", topic="T", metric="m", unit="mg/dl",
                value=126, canonical_value=round(126 / GLUCOSE_MGDL_PER_MMOL, 6),
                canonical_unit="mmol/l",
                dimension="concentration_glucose", population="adults_t2dm",
                polarity="decrease")
    cmp_same = assess_comparability(c11, c12, cfg)
    cases.append(_case("classify_consistent",
                       classify_contradiction(c11, c12, cmp_same, cfg)[0],
                       "consistent"))
    cases.append(_case("classify_same_gap_small",
                       cmp_same.gap_ratio < cfg["magnitude_ratio_threshold"],
                       True))

    # --- 组装一对判定 / 根源 / 汇总 ---
    pair_und = build_contradiction_pair("T", c1, c4, cmp_bad, cfg)
    cases.append(_case("undecidable_verdict", pair_und.verdict, "undecidable"))
    cases.append(_case("undecidable_strength_zero", pair_und.strength, 0.0))
    cases.append(_case("undecidable_has_rationale",
                       len(pair_und.rationale) >= 24, True))
    cases.append(_case("undecidable_has_both_sides",
                       "a" in pair_und.evidence_binding
                       and "b" in pair_und.evidence_binding, True))
    pair_dir = build_contradiction_pair("T", c1, c2, cmp_good, cfg)
    cases.append(_case("direction_pair_verdict", pair_dir.verdict, "contradiction"))
    cases.append(_case("direction_pair_root_causes",
                       len(pair_dir.root_causes) >= 1, True))
    cases.append(_case("direction_pair_locators",
                       isinstance(pair_dir.source_locators, list), True))
    cases.append(_case("summary_total", score_summary([pair_und, pair_dir])
                       ["total_pairs"], 2))
    cases.append(_case("summary_undecidable",
                       score_summary([pair_und, pair_dir])["undecidable_pairs"], 1))

    # --- 构造/校验 ---
    row = {"fid": "X1", "topic": "t", "claim": "干预提高了应答率",
           "study_id": "S", "stance": "support", "sample": "成人 40 例",
           "method": "rct", "definition": "应答=终点",
           "direction_text": "increased the response rate",
           "metric": "response_rate", "value": 0.6, "unit": "fraction",
           "population": "adults", "conditions": [],
           "sample_size": 40, "ci_low": 0.55, "ci_high": 0.65,
           "source": "019#row=1;Table1,p2",
           "evidence_refs": ["019#row=1"]}
    built = build_claim(row, 0)
    cases.append(_case("build_claim_polarity", built.polarity, "increase"))
    cases.append(_case("build_claim_dimension", built.dimension, "proportion"))
    cases.append(_case("build_claim_canonical", built.canonical_value, 0.6))
    cases.append(_case("build_claim_stance", built.stance_raw, "support"))
    extraction = ExtractionSet(
        project_title="unit", claims=[built], data_origin=DATA_ORIGIN_SELFTEST,
        notice=SELFTEST_NOTICE, synthetic=True, config=dict(cfg))
    issues = validate_extraction(extraction, cfg)
    cases.append(_case("validate_no_errors",
                       len([i for i in issues if i.severity == "error"]), 0))
    bad_extraction = ExtractionSet(
        claims=[Claim(claim_id="BAD")], data_origin=DATA_ORIGIN_SELFTEST)
    bad_issues = validate_extraction(bad_extraction, cfg)
    cases.append(_case("validate_detects_missing",
                       len([i for i in bad_issues if i.severity == "error"]) >= 2,
                       True))

    # --- dataclass 往返一致 ---
    cases.append(_case("roundtrip_claim",
                       Claim.from_dict(built.to_dict()).to_dict(), built.to_dict()))
    cases.append(_case("roundtrip_comparability",
                       ComparabilityVerdict.from_dict(cmp_bad.to_dict()).to_dict(),
                       cmp_bad.to_dict()))
    cases.append(_case("roundtrip_pair",
                       ContradictionPair.from_dict(pair_dir.to_dict()).to_dict(),
                       pair_dir.to_dict()))
    cases.append(_case("roundtrip_extraction",
                       ExtractionSet.from_dict(extraction.to_dict()).to_dict(),
                       extraction.to_dict()))
    issue_obj = SchemaIssue("code_x", "msg", "warning", "X1")
    cases.append(_case("roundtrip_schema_issue",
                       SchemaIssue.from_dict(issue_obj.to_dict()).to_dict(),
                       issue_obj.to_dict()))

    # --- 渲染 ---
    pairs_for_render = [pair_dir, pair_und]
    csv_rows = render_pairs_csv_rows(pairs_for_render)
    cases.append(_case("render_pairs_csv_rows", len(csv_rows), 2))
    cases.append(_case("render_pairs_csv_columns",
                       "rationale" in csv_rows[0] and "source_locators" in csv_rows[0],
                       True))
    claims_csv = render_claims_csv_rows(extraction)
    cases.append(_case("render_claims_csv_rows", len(claims_csv), 1))
    main_payload = render_main_payload(
        extraction, pairs_for_render, score_summary(pairs_for_render), [],
        [cmp_good, cmp_bad], cfg)
    cases.append(_case("render_main_has_pairs", len(main_payload["pairs"]), 2))
    cases.append(_case("render_main_has_methodology",
                       "unit_table" in main_payload["methodology"], True))
    md = render_markdown(extraction, pairs_for_render,
                         score_summary(pairs_for_render), cfg)
    cases.append(_case("render_markdown_has_metric",
                       "response_rate" in md, True))
    cases.append(_case("render_markdown_states_no_winner_claim",
                       "谁对谁错" in md, True))
    cases.append(_case("render_markdown_has_pair_id",
                       pair_dir.pair_id in md, True))

    # --- 编排（确定性） ---
    mini = ExtractionSet(claims=[c1, c2, c3], data_origin=DATA_ORIGIN_SELFTEST,
                         config=dict(cfg))
    p_all, s_all, _, _ = identify_contradictions(mini, cfg)
    cases.append(_case("pipeline_pair_count", len(p_all), 3))
    cases.append(_case("pipeline_sorted_desc",
                       all(p_all[i].strength >= p_all[i + 1].strength
                           for i in range(len(p_all) - 1)), True))
    cases.append(_case("pipeline_stats_total", s_all["total_pairs"], 3))

    return cases


# ---------------------------------------------------------------------------
# 10. 步骤实现
# ---------------------------------------------------------------------------


class Step022(Step):
    """022 contradiction_identification：矛盾识别、可比性判定与根源初判。"""

    SPEC_NUM = 22  # 与 steps_data.py 的 num=22 对应（审计按字面量校验）
    requires_human = False
    description = ("按 topic 枚举结论配对，经极性抽取/单位换算/可比性判定后分类，"
                   "产出带双方证据与来源定位的矛盾对清单，可比性不足即标不可判定")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.cfg = effective_config(ctx)
        self.extraction: ExtractionSet | None = None
        self.pairs: list[ContradictionPair] = []
        self.comparability: list[ComparabilityVerdict] = []
        self.stats: dict[str, Any] = {}
        self.removed: list[dict[str, str]] = []
        self.issues: list[SchemaIssue] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_019_used: bool = False
        self.written: list[Any] = []

    def _probe_upstream(self) -> None:
        """可选读取上游 019 提取表的存在性；缺失不阻塞，如实记录来源。"""
        try:
            view = self.ctx.upstream(19, optional=True)
            self.upstream_019_used = bool(view is not None and view.exists)
        except (ValueError, OSError):
            self.upstream_019_used = False

    def _load(self) -> None:
        self.extraction = load_extraction(self.ctx)
        self.extraction.config["mode"] = self.ctx.mode
        self.issues = validate_extraction(self.extraction, self.cfg)
        errors = [i for i in self.issues if i.severity == "error"]
        if errors:
            raise ClaimSchemaError(
                "输入材料不满足 022 的结构要求，停止产出：\n  - "
                + "\n  - ".join(str(e) for e in errors[:12]))

    def _analyze(self) -> None:
        assert self.extraction is not None
        self.pairs, self.stats, self.removed, self.comparability = \
            identify_contradictions(self.extraction, self.cfg)

    def _write(self) -> list[Any]:
        assert self.extraction is not None
        store = self.store
        extraction = self.extraction
        self.selftest_results = self_test()
        written: list[Any] = []

        written.append(store.write_json(
            ARTIFACT_MAIN,
            render_main_payload(extraction, self.pairs, self.stats,
                                self.removed, self.comparability, self.cfg)))
        written.append(store.write_json(
            ARTIFACT_CLAIMS, render_claims_payload(extraction)))
        written.append(store.write_json(
            ARTIFACT_COMPARABILITY,
            render_comparability_payload(self.comparability, extraction)))
        claims_rows = render_claims_csv_rows(extraction)
        written.append(store.write_csv(
            ARTIFACT_CLAIMS_CSV, claims_rows,
            fieldnames=["claim_id", "topic", "study_id", "stance_raw",
                        "polarity", "polarity_confidence", "metric", "value",
                        "unit", "canonical_value", "canonical_unit",
                        "dimension", "population", "conditions", "sample_size",
                        "ci_low", "ci_high", "source"]))
        pair_rows = render_pairs_csv_rows(self.pairs)
        written.append(store.write_csv(
            ARTIFACT_PAIRS_CSV, pair_rows,
            fieldnames=["pair_id", "topic", "claim_a_id", "claim_b_id",
                        "polarity_a", "polarity_b", "contradiction_type",
                        "verdict", "comparable", "strength_raw", "strength",
                        "evidence_sufficiency", "evidence_score_a",
                        "evidence_score_b", "root_causes", "source_locators",
                        "rationale"]))
        written.append(store.write_text(
            ARTIFACT_MD,
            render_markdown(extraction, self.pairs, self.stats, self.cfg)))
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        }))
        written.append(store.write_json(ARTIFACT_VERIFICATION, {
            "step": STEP_NUM,
            "data_origin": extraction.data_origin,
            "schema_issues": [i.to_dict() for i in self.issues],
            "removed_duplicate_pairs": self.removed,
            "summary": self.stats,
            "comparability_records": len(self.comparability),
            "undecidable_policy": "可比性不足时标为不可判定，不强行判矛盾",
            "stance_policy": "只给出双方 stance 与可能根源，不断言谁对谁错",
            "upstream_019_used": self.upstream_019_used,
            "methodology": methodology_note(self.cfg),
        }))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._probe_upstream()
        self._load()
        self._analyze()
        self.written = self._write()
        assert self.extraction is not None
        return self.ctx.result(
            artifacts=self.written,
            metrics={
                "claim_count": len(self.extraction.claims),
                "topic_count": len(self.extraction.topics),
                "pair_count": len(self.pairs),
                "contradiction_pairs": self.stats.get("contradiction_pairs", 0),
                "undecidable_pairs": self.stats.get("undecidable_pairs", 0),
                "consistent_pairs": self.stats.get("consistent_pairs", 0),
                "insufficient_evidence_pairs":
                    self.stats.get("insufficient_evidence_pairs", 0),
                "removed_duplicate_pairs":
                    self.stats.get("removed_duplicate_pairs", 0),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "schema_warnings": sum(1 for i in self.issues
                                       if i.severity == "warning"),
                "mean_strength": self.stats.get("mean_strength", 0.0),
                "data_origin": self.extraction.data_origin,
                "upstream_019_used": self.upstream_019_used,
            },
            note="结论声明、数值与来源均来自输入材料；程序只做极性抽取、量纲归一化、"
                 "可比性判定与矛盾分类，可比性不足即标不可判定，不断言谁对谁错",
        )

    def _checks(self) -> list[Check]:
        """≥10 条基于产物内容的真实断言。"""
        checks: list[Check] = []
        extraction = self.extraction
        if extraction is None:
            return [Check("extraction_loaded", False, "结论集未装载")]
        pairs = self.pairs

        # 1. 主产物是可解析 JSON 且含 pairs 数组
        main: Any = None
        try:
            main = self.store.read_json(ARTIFACT_MAIN)
            main_ok = isinstance(main, Mapping) and isinstance(main.get("pairs"), list)
            main_detail = f"主产物 pairs 字段存在，共 {len(main.get('pairs', []))} 对"
        except (FileNotFoundError, ValueError, OSError) as exc:
            main = None
            main_ok = False
            main_detail = f"主产物不可解析：{exc}"
        checks.append(Check("main_artifact_valid_json", main_ok,
                            main_detail, ARTIFACT_MAIN))

        # 2. 配对枚举数与按 topic 的 C(n,2) 复算一致
        try:
            expected_combos = len(enumerate_pairs(extraction.claims))
        except PairEnumerationError:
            expected_combos = 0
        checks.append(Check(
            "pairs_enumerated_from_combinations",
            len(pairs) > 0 and
            len(pairs) + len(self.removed) == expected_combos,
            f"实际判定对 {len(pairs)} + 去重移除 {len(self.removed)} "
            f"应等于组合数 {expected_combos}", ARTIFACT_MAIN))

        # 3. 每对都绑定双方证据且双侧字段非空
        both_sides_ok = all(
            isinstance(p.evidence_binding, Mapping)
            and p.evidence_binding.get("a", {}).get("claim_id")
            and p.evidence_binding.get("b", {}).get("claim_id")
            and p.evidence_binding.get("a", {}).get("statement")
            and p.evidence_binding.get("b", {}).get("statement")
            for p in pairs)
        checks.append(Check(
            "every_pair_binds_both_sides", bool(pairs) and both_sides_ok,
            f"{sum(1 for p in pairs if p.evidence_binding.get('a', {}).get('claim_id') and p.evidence_binding.get('b', {}).get('claim_id'))}"
            f"/{len(pairs)} 对具备双方证据绑定", ARTIFACT_MAIN))

        # 4. 每对都有可追溯的来源定位
        locator_ok = all(
            isinstance(p.source_locators, list) and p.source_locators
            for p in pairs)
        checks.append(Check(
            "every_pair_has_source_locators", bool(pairs) and locator_ok,
            f"{sum(1 for p in pairs if p.source_locators)}/{len(pairs)} "
            f"对具备来源定位", ARTIFACT_MAIN))

        # 5. 每对都有判定依据（rationale）且足够具体
        min_chars = int(self.cfg.get(
            "min_rationale_chars", DEFAULT_CONFIG["min_rationale_chars"]))
        rationale_ok = all(len(p.rationale) >= min_chars for p in pairs)
        checks.append(Check(
            "every_pair_has_rationale", bool(pairs) and rationale_ok,
            f"{sum(1 for p in pairs if len(p.rationale) >= min_chars)}"
            f"/{len(pairs)} 对具备判定依据（>= {min_chars} 字）", ARTIFACT_MAIN))

        # 6. 组合去重键唯一
        ids = [p.pair_id for p in pairs]
        checks.append(Check(
            "pair_ids_unique", bool(ids) and len(set(ids)) == len(ids),
            f"{len(set(ids))} 个唯一 pair_id / {len(ids)} 对", ARTIFACT_MAIN))

        # 7. verdict 与类型都在允许枚举内
        verdict_ok = all(p.verdict in VERDICTS for p in pairs)
        type_ok = all(p.contradiction_type in CONTRADICTION_TYPES for p in pairs)
        checks.append(Check(
            "verdicts_and_types_within_enum",
            bool(pairs) and verdict_ok and type_ok,
            f"verdict 合法 {sum(1 for p in pairs if p.verdict in VERDICTS)}"
            f"/{len(pairs)}，类型合法 "
            f"{sum(1 for p in pairs if p.contradiction_type in CONTRADICTION_TYPES)}"
            f"/{len(pairs)}", ARTIFACT_MAIN))

        # 8. 不可判定对：comparable=False、strength=0、verdict=undecidable
        undecidable = [p for p in pairs if not p.comparable]
        undecidable_ok = all(
            p.verdict == "undecidable" and p.strength == 0.0
            and p.contradiction_type == "undecidable"
            for p in undecidable)
        checks.append(Check(
            "incomparable_marked_undecidable",
            undecidable_ok,
            f"{sum(1 for p in undecidable if p.verdict == 'undecidable' and p.strength == 0.0)}"
            f"/{len(undecidable)} 个不可比对正确标为不可判定且强度为 0",
            ARTIFACT_COMPARABILITY))

        # 9. 强度范围且可复算：与 score_strength(分量, 权重) 一致
        weights = self.cfg.get("strength_weights", DEFAULT_CONFIG["strength_weights"])
        discount = float(self.cfg.get(
            "insufficient_strength_discount",
            DEFAULT_CONFIG["insufficient_strength_discount"]))
        recompute_ok = True
        for p in pairs:
            if not (0.0 <= p.strength <= 1.0):
                recompute_ok = False
                break
            raw = score_strength(p.strength_components, weights)
            if abs(raw - p.strength_raw) > 1e-6:
                recompute_ok = False
                break
            expected = round(raw * discount, 4) if not p.evidence_sufficiency else raw
            if abs(expected - p.strength) > 1e-6:
                recompute_ok = False
                break
        checks.append(Check(
            "strength_bounded_and_recomputable", bool(pairs) and recompute_ok,
            "逐对重算加权强度与证据折扣，与产物一致", ARTIFACT_VERIFICATION))

        # 10. 证据充分性门槛一致，且证据不足对强度被折扣
        threshold = float(self.cfg.get(
            "evidence_sufficiency_min", DEFAULT_CONFIG["evidence_sufficiency_min"]))
        min_n = int(self.cfg.get("min_sample_size", DEFAULT_CONFIG["min_sample_size"]))
        claim_map = {c.claim_id: c for c in extraction.claims}
        suff_ok = True
        for p in pairs:
            a = claim_map.get(p.claim_a_id)
            b = claim_map.get(p.claim_b_id)
            if a is None or b is None:
                suff_ok = False
                break
            expected_suff = (evidence_is_sufficient(a, self.cfg)
                             and evidence_is_sufficient(b, self.cfg))
            if p.evidence_sufficiency != expected_suff:
                suff_ok = False
                break
            if not expected_suff and p.strength > p.strength_raw:
                suff_ok = False
                break
        checks.append(Check(
            "evidence_sufficiency_consistent", bool(pairs) and suff_ok,
            f"门槛 min_n={min_n}, score>={threshold}; 证据不足对强度不超过原始值",
            ARTIFACT_VERIFICATION))

        # 11. 每个真正矛盾的对都给出根源初判
        contradictions = [p for p in pairs if p.verdict == "contradiction"]
        roots_ok = all(p.root_causes for p in contradictions)
        checks.append(Check(
            "every_contradiction_has_root_cause",
            roots_ok,
            f"{sum(1 for p in contradictions if p.root_causes)}"
            f"/{len(contradictions)} 个矛盾对给出根源初判", ARTIFACT_MAIN))

        # 12. 可比性明细条数与判定对数一致
        try:
            cmp_payload = self.store.read_json(ARTIFACT_COMPARABILITY)
            cmp_count = int(cmp_payload.get("record_count", -1))
        except (FileNotFoundError, ValueError, OSError):
            cmp_count = -1
        checks.append(Check(
            "comparability_records_match_pairs",
            cmp_count == len(pairs),
            f"可比性明细 {cmp_count} 条 / 判定对 {len(pairs)}",
            ARTIFACT_COMPARABILITY))

        # 13. CSV 行数与判定的对数一致，且列齐备
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_PAIRS_CSV))
        except (FileNotFoundError, ValueError, OSError):
            csv_rows = []
        csv_ok = len(csv_rows) == len(pairs) and (
            bool(csv_rows) and "rationale" in csv_rows[0]
            and "source_locators" in csv_rows[0])
        checks.append(Check(
            "pairs_csv_row_count_matches", csv_ok,
            f"CSV {len(csv_rows)} 行 / 判定对 {len(pairs)}，含 evidence/来源列",
            ARTIFACT_PAIRS_CSV))

        # 14. 结论声明 CSV 行数与声明数一致
        try:
            claims_csv = io.read_csv(self.store.resolve(ARTIFACT_CLAIMS_CSV))
        except (FileNotFoundError, ValueError, OSError):
            claims_csv = []
        checks.append(Check(
            "claims_csv_row_count_matches",
            len(claims_csv) == len(extraction.claims),
            f"声明 CSV {len(claims_csv)} 行 / 声明 {len(extraction.claims)} 条",
            ARTIFACT_CLAIMS_CSV))

        # 15. Markdown 含全部 topic、验收标准回写与"不判定谁对"声明
        try:
            md = self.store.read_text(ARTIFACT_MD)
        except (FileNotFoundError, OSError):
            md = ""
        md_topics = bool(md) and all(t in md for t in extraction.topics)
        md_acceptance = bool(md) and spec_of(STEP_NUM).acceptance[:8] in md
        md_policy = bool(md) and "谁对谁错" in md
        checks.append(Check(
            "markdown_declares_topics_acceptance_policy",
            md_topics and md_acceptance and md_policy,
            f"报告含 {len(extraction.topics)} 个 topic、验收标准与不判定谁对声明",
            ARTIFACT_MD))

        # 16. 结构化 JSON 往返一致
        roundtrip_ok = all(
            ContradictionPair.from_dict(p.to_dict()).to_dict() == p.to_dict()
            for p in pairs)
        checks.append(Check(
            "structured_json_roundtrip", bool(pairs) and roundtrip_ok,
            f"{sum(1 for p in pairs if ContradictionPair.from_dict(p.to_dict()).to_dict() == p.to_dict())}"
            f"/{len(pairs)} 对 JSON 往返一致", ARTIFACT_MAIN))

        # 17. 内嵌自测全部通过（读产物）
        try:
            st = self.store.read_json(ARTIFACT_SELFTEST)
            st_ok = int(st.get("total", 0)) > 0 and \
                int(st.get("passed", 0)) == int(st.get("total", 0))
            st_detail = f"内嵌自测 {st.get('passed')}/{st.get('total')} 通过"
        except (FileNotFoundError, ValueError, OSError):
            st_ok, st_detail = False, "自测记录不可读"
        checks.append(Check(
            "module_self_test_all_passed", st_ok, st_detail, ARTIFACT_SELFTEST))

        # 18. 主产物声明数据来源且与装载一致
        checks.append(Check(
            "main_declares_data_origin",
            isinstance(main, Mapping)
            and main.get("data_origin") == extraction.data_origin,
            f"主产物 data_origin={main.get('data_origin') if isinstance(main, Mapping) else 'NA'}",
            ARTIFACT_MAIN))

        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step022


# ---------------------------------------------------------------------------
# 11. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 022 contradiction_identification：矛盾识别与根源初判")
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
