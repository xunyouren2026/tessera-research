# -*- coding: utf-8 -*-
"""步骤 008/100 · feasibility_assessment（四维可行性评估）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 评估数据、算力、时间、伦理四维可行性
    输入  : 006/007 + 资源清单
    输出  : 可行性评分 + 风险 + 备选方案
    产物  : outputs/008_feasibility.md
    验收  : 四维各有量化或明确判断；高风险项有替代路径；伦理涉及人/动物/敏感数据时触发合规清单

本模块做的是一件真实、有限、可验证的软件工作：把"四维指标原始值 + 权重 +
风险清单 + 伦理标记 + 替代路径 + 资源约束"变成带可复算加权评分、风险矩阵、
伦理合规清单、替代路径闭环与资源约束求解的结构化记录。

它明确不做、也绝不伪装做的事：
    * 不替研究者拍板"课题可行/不可行"。输出的是由阈值映射出的中性分类
      （above_high_reference / between_references / below_medium_reference），
      评分与分类完全由输入数值计算得到，不预置任何结论。
    * 不把"合规清单已生成"说成"伦理审查已通过"。清单条目只有
      evidence_recorded / pending 两种状态，审批属于人工环节。
    * 不把"资源求解得到一组任务组合"说成"资源已落实"，只给出在给定
      容量约束下可复算的最优/贪心选择与可行性核验。
    * 不把合成自检材料冒充真实材料：selftest 模式产物携带
      data_origin=SYNTHETIC_SELFTEST 与 SYNTHETIC 声明。

真实实现的算法（全部在本文件内联，只用标准库）：
    * 四维评分模型：benchmark / piecewise / logistic 三种归一化 + 加权平均，
      权重可校验、可从产物字段复算；
    * 风险矩阵：可能性×影响打分、四级分类、5x5 矩阵聚合、Gini 集中度；
    * 伦理触发器规则引擎：any_flags / all_flags 匹配 + 合规清单生成 + 证据绑定；
    * 替代路径闭环：mitigation 后重算残余风险并判定是否降级；
    * 资源约束求解：多约束贪心、子集枚举精确解、单约束分数 LP 上界、可行性复核；
    * 敏感性分析：逐维权重 ±δ 扰动、重归一化、记录判定是否翻转；
    * 多格式渲染：主 Markdown + 结构化 JSON/CSV/JSONL/HTML + 附属结构产物。

可独立运行：
    python 008_feasibility_assessment/s008_feasibility_assessment.py --self-test
    python 008_feasibility_assessment/s008_feasibility_assessment.py --selftest
    python -m research_agent run 008 --selftest
"""
from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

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
# 0. 常量、枚举集合与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 8
SLUG = "feasibility_assessment"

ARTIFACT_PRIMARY = "008_feasibility.md"
ARTIFACT_JSON = "008_feasibility.json"
ARTIFACT_SCORES_CSV = "008_dimension_scores.csv"
ARTIFACT_RISKS_CSV = "008_risk_register.csv"
ARTIFACT_JSONL = "008_records.jsonl"
ARTIFACT_HTML = "008_feasibility.html"
ARTIFACT_RISK_MATRIX = "008_risk_matrix.json"
ARTIFACT_ETHICS = "008_ethics_checklist.json"
ARTIFACT_ALTERNATIVES = "008_alternatives.json"
ARTIFACT_RESOURCES = "008_resource_solution.json"
ARTIFACT_SENSITIVITY = "008_sensitivity.json"
ARTIFACT_SELFTEST = "008_self_test.json"
ARTIFACT_VERIFICATION = "008_verification.json"

INPUT_NAME = "008_input"

DIMENSIONS = ("data", "compute", "time", "ethics")
DIMENSION_LABELS = {
    "data": "数据可行性", "compute": "算力可行性",
    "time": "时间可行性", "ethics": "伦理可行性",
}
NORMALIZATION_METHODS = frozenset({"benchmark", "piecewise", "logistic"})
INDICATOR_METHOD_DEFAULTS = "benchmark"

DEFAULT_SCORE_THRESHOLDS = {"medium": 0.55, "high": 0.75}
DEFAULT_RISK_THRESHOLDS = {"medium": 6, "high": 10, "critical": 15}
DEFAULT_SENSITIVITY_DELTA = 0.05
DEFAULT_MAX_EXACT_ITEMS = 20
DEFAULT_WEIGHT_TOLERANCE = 1e-6

LIKELIHOOD_MIN = 1
LIKELIHOOD_MAX = 5
IMPACT_MIN = 1
IMPACT_MAX = 5
RISK_LEVELS = ("low", "medium", "high", "critical")
HIGH_RISK_LEVELS = frozenset({"high", "critical"})
CLOSED_RISK_LEVELS = frozenset({"low", "medium"})

COMPLIANCE_STATUSES = frozenset({"evidence_recorded", "pending"})
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]*$")
TOKEN_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
CJK_PATTERN = re.compile(r"[\u4e00-\u9fff]")
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"}
)

# 伦理触发器规则引擎的规则清单。any_flags 命中任一即触发；
# all_flags 非空时还要求全部命中。每条规则绑定一组合规清单条目规格。
ETHICS_RULE_SPECS = (
    {
        "trigger_id": "E01", "label": "人类受试者",
        "any_flags": ["involves_human_subjects", "human_participants", "patient_data"],
        "all_flags": [],
        "checklist": [
            {"item_id": "C01-IRB", "requirement": "伦理审查委员会审批编号",
             "evidence_expected": "irb_approval_ref", "mandatory": True},
            {"item_id": "C01-CONSENT", "requirement": "知情同意书模板与签署记录",
             "evidence_expected": "consent_form_ref", "mandatory": True},
            {"item_id": "C01-WITHDRAW", "requirement": "受试退出与数据删除流程",
             "evidence_expected": "withdrawal_sop_ref", "mandatory": True},
            {"item_id": "C01-DEID", "requirement": "去标识化处理说明",
             "evidence_expected": "deid_note_ref", "mandatory": False},
        ],
    },
    {
        "trigger_id": "E02", "label": "动物实验",
        "any_flags": ["involves_animals", "animal_model"],
        "all_flags": [],
        "checklist": [
            {"item_id": "C02-IACUC", "requirement": "实验动物伦理委员会审批",
             "evidence_expected": "iacuc_ref", "mandatory": True},
            {"item_id": "C02-3R", "requirement": "3R 原则落实说明",
             "evidence_expected": "three_r_ref", "mandatory": True},
            {"item_id": "C02-WELFARE", "requirement": "动物福利与终点 humane 说明",
             "evidence_expected": "welfare_ref", "mandatory": False},
        ],
    },
    {
        "trigger_id": "E03", "label": "敏感个人数据",
        "any_flags": ["sensitive_personal_data", "pii", "phi"],
        "all_flags": [],
        "checklist": [
            {"item_id": "C03-MINIMIZE", "requirement": "数据最小化与目的限定说明",
             "evidence_expected": "minimization_ref", "mandatory": True},
            {"item_id": "C03-ENCRYPT", "requirement": "静态与传输加密配置",
             "evidence_expected": "encryption_ref", "mandatory": True},
            {"item_id": "C03-ACCESS", "requirement": "访问控制矩阵与权限审计",
             "evidence_expected": "access_ref", "mandatory": True},
            {"item_id": "C03-RETENTION", "requirement": "数据留存与销毁策略",
             "evidence_expected": "retention_ref", "mandatory": False},
        ],
    },
    {
        "trigger_id": "E04", "label": "健康医疗数据",
        "any_flags": ["health_data", "medical_records"],
        "all_flags": [],
        "checklist": [
            {"item_id": "C04-LEGALBASIS", "requirement": "敏感健康数据处理的法律依据",
             "evidence_expected": "legal_basis_ref", "mandatory": True},
            {"item_id": "C04-SEGREGATE", "requirement": "健康数据隔离存储方案",
             "evidence_expected": "segregation_ref", "mandatory": True},
            {"item_id": "C04-BREACH", "requirement": "数据泄露应急响应预案",
             "evidence_expected": "breach_ref", "mandatory": False},
        ],
    },
    {
        "trigger_id": "E05", "label": "未成年人或弱势群体",
        "any_flags": ["minors", "vulnerable_group"],
        "all_flags": [],
        "checklist": [
            {"item_id": "C05-GUARDIAN", "requirement": "监护人同意与本人 assent 记录",
             "evidence_expected": "guardian_ref", "mandatory": True},
            {"item_id": "C05-PROTECT", "requirement": "额外保护措施说明",
             "evidence_expected": "protection_ref", "mandatory": True},
        ],
    },
    {
        "trigger_id": "E06", "label": "遗传或生物识别数据",
        "any_flags": ["genetic_data", "biometric_data"],
        "all_flags": [],
        "checklist": [
            {"item_id": "C06-SPECIAL", "requirement": "特殊类别数据专项评估",
             "evidence_expected": "special_category_ref", "mandatory": True},
            {"item_id": "C06-NOREID", "requirement": "禁止再识别承诺与控制",
             "evidence_expected": "no_reid_ref", "mandatory": True},
        ],
    },
    {
        "trigger_id": "E07", "label": "跨境数据传输",
        "any_flags": ["cross_border_transfer", "third_country_transfer"],
        "all_flags": [],
        "checklist": [
            {"item_id": "C07-TIA", "requirement": "传输影响评估（TIA）",
             "evidence_expected": "tia_ref", "mandatory": True},
            {"item_id": "C07-LOCAL", "requirement": "数据本地化或等效保护方案",
             "evidence_expected": "localization_ref", "mandatory": True},
            {"item_id": "C07-CONTRACT", "requirement": "标准合同条款或约束性公司规则",
             "evidence_expected": "contract_ref", "mandatory": False},
        ],
    },
    {
        "trigger_id": "E08", "label": "二次利用或同意豁免",
        "any_flags": ["secondary_use", "consent_waiver"],
        "all_flags": [],
        "checklist": [
            {"item_id": "C08-SCOPE", "requirement": "原始同意范围与再利用相容性核验",
             "evidence_expected": "scope_ref", "mandatory": True},
            {"item_id": "C08-WAIVER", "requirement": "同意豁免审批与记录",
             "evidence_expected": "waiver_ref", "mandatory": True},
        ],
    },
    {
        "trigger_id": "E09", "label": "隐私影响",
        "any_flags": ["privacy_sensitive", "public_release"],
        "all_flags": [],
        "checklist": [
            {"item_id": "C09-NOTICE", "requirement": "隐私告知与主体权利响应渠道",
             "evidence_expected": "privacy_notice_ref", "mandatory": True},
            {"item_id": "C09-DPIA", "requirement": "数据保护影响评估（DPIA）",
             "evidence_expected": "dpia_ref", "mandatory": True},
            {"item_id": "C09-AUDIT", "requirement": "处理活动记录与定期审计",
             "evidence_expected": "audit_ref", "mandatory": False},
        ],
    },
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class FeasibilitySchemaError(ValueError):
    """可行性输入材料不符合本步 schema。"""


class WeightError(ValueError):
    """权重集合非法（非正、和不为 1）。"""


class NumericDomainError(ValueError):
    """数值计算输入超出定义域（如基准值非正、可能性越界）。"""


class EthicsRuleError(ValueError):
    """伦理触发器规则或证据绑定不自洽。"""


class ResourceError(ValueError):
    """资源约束求解的输入或规模不合规。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过，步骤拒绝继续产出。"""


# ---------------------------------------------------------------------------
# 2. 通用强制转换辅助
# ---------------------------------------------------------------------------


def _s(payload: Mapping[str, Any], key: str, default: str = "") -> str:
    value = payload.get(key, default)
    return "" if value is None else str(value)


def _f(payload: Mapping[str, Any], key: str, default: float = 0.0) -> float:
    value = payload.get(key, default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _i(payload: Mapping[str, Any], key: str, default: int = 0) -> int:
    value = payload.get(key, default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _b(payload: Mapping[str, Any], key: str, default: bool = False) -> bool:
    return bool(payload.get(key, default))


def _l(payload: Mapping[str, Any], key: str) -> list[Any]:
    value = payload.get(key, [])
    return list(value) if isinstance(value, (list, tuple)) else []


def _d(payload: Mapping[str, Any], key: str) -> dict[str, Any]:
    value = payload.get(key, {})
    return dict(value) if isinstance(value, Mapping) else {}


def _float_dict(payload: Mapping[str, Any], key: str) -> dict[str, float]:
    raw = _d(payload, key)
    result: dict[str, float] = {}
    for name, value in raw.items():
        try:
            result[str(name)] = float(value)
        except (TypeError, ValueError):
            continue
    return result


def _str_list(payload: Mapping[str, Any], key: str) -> list[str]:
    return [str(x) for x in _l(payload, key)]


# ---------------------------------------------------------------------------
# 3. 文本规范化
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def fold_unicode(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_key(text: str) -> str:
    folded = fold_unicode(str(text)).lower().translate(PUNCTUATION_TABLE)
    return normalize_whitespace(folded).replace(" ", "_")


def tokenize(text: str) -> list[str]:
    normalized = fold_unicode(str(text)).lower().translate(PUNCTUATION_TABLE)
    words = TOKEN_PATTERN.findall(normalize_whitespace(normalized))
    tokens: list[str] = []
    for word in words:
        if CJK_PATTERN.search(word):
            tokens.extend(list(word))
        else:
            tokens.append(word)
    return tokens


def jaccard(left: Sequence[Any], right: Sequence[Any]) -> float:
    set_a = set(left)
    set_b = set(right)
    if not set_a and not set_b:
        return 1.0
    union = set_a | set_b
    if not union:
        return 1.0
    return len(set_a & set_b) / len(union)


def token_jaccard(left: str, right: str) -> float:
    return jaccard(tokenize(left), tokenize(right))


# ---------------------------------------------------------------------------
# 4. 数据模型（全部带显式 to_dict / from_dict）
# ---------------------------------------------------------------------------


@dataclass
class Indicator:
    """四维评分模型中的单个指标。"""

    key: str = ""
    label: str = ""
    raw_value: float = 0.0
    benchmark: float = 0.0
    higher_is_better: bool = True
    method: str = "benchmark"
    weight: float = 0.0
    breakpoints: list[float] = field(default_factory=list)
    piecewise_scores: list[float] = field(default_factory=list)
    midpoint: float = 0.0
    steepness: float = 1.0
    normalized: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "raw_value": float(self.raw_value),
            "benchmark": float(self.benchmark),
            "higher_is_better": bool(self.higher_is_better),
            "method": self.method,
            "weight": float(self.weight),
            "breakpoints": [float(x) for x in self.breakpoints],
            "piecewise_scores": [float(x) for x in self.piecewise_scores],
            "midpoint": float(self.midpoint),
            "steepness": float(self.steepness),
            "normalized": float(self.normalized),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Indicator":
        return cls(
            key=_s(payload, "key"),
            label=_s(payload, "label"),
            raw_value=_f(payload, "raw_value"),
            benchmark=_f(payload, "benchmark"),
            higher_is_better=_b(payload, "higher_is_better", True),
            method=_s(payload, "method", INDICATOR_METHOD_DEFAULTS),
            weight=_f(payload, "weight"),
            breakpoints=[float(x) for x in _l(payload, "breakpoints")],
            piecewise_scores=[float(x) for x in _l(payload, "piecewise_scores")],
            midpoint=_f(payload, "midpoint"),
            steepness=_f(payload, "steepness", 1.0),
            normalized=_f(payload, "normalized"),
        )


@dataclass
class DimensionScore:
    """单维评分结果。"""

    dimension: str = ""
    weight: float = 0.0
    indicators: list[Indicator] = field(default_factory=list)
    weighted_score: float = 0.0
    verdict: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension,
            "weight": float(self.weight),
            "indicators": [i.to_dict() for i in self.indicators],
            "weighted_score": float(self.weighted_score),
            "verdict": self.verdict,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DimensionScore":
        return cls(
            dimension=_s(payload, "dimension"),
            weight=_f(payload, "weight"),
            indicators=[Indicator.from_dict(i) for i in _l(payload, "indicators")
                        if isinstance(i, Mapping)],
            weighted_score=_f(payload, "weighted_score"),
            verdict=_s(payload, "verdict"),
        )


@dataclass
class RiskItem:
    """风险登记项：可能性与影响均为 1-5 的整数。"""

    risk_id: str = ""
    description: str = ""
    dimension: str = ""
    likelihood: int = 1
    impact: int = 1
    score: int = 1
    level: str = "low"
    alternative_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "risk_id": self.risk_id,
            "description": self.description,
            "dimension": self.dimension,
            "likelihood": int(self.likelihood),
            "impact": int(self.impact),
            "score": int(self.score),
            "level": self.level,
            "alternative_ids": list(self.alternative_ids),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RiskItem":
        return cls(
            risk_id=_s(payload, "risk_id"),
            description=_s(payload, "description"),
            dimension=_s(payload, "dimension"),
            likelihood=_i(payload, "likelihood", 1),
            impact=_i(payload, "impact", 1),
            score=_i(payload, "score", 1),
            level=_s(payload, "level", "low"),
            alternative_ids=_str_list(payload, "alternative_ids"),
        )


@dataclass
class Alternative:
    """高风险项的替代路径，含缓解比例与重算后的残余风险。"""

    alternative_id: str = ""
    risk_id: str = ""
    description: str = ""
    likelihood_reduction: float = 0.0
    impact_reduction: float = 0.0
    residual_likelihood: int = 1
    residual_impact: int = 1
    residual_score: int = 1
    closes: bool = False
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "alternative_id": self.alternative_id,
            "risk_id": self.risk_id,
            "description": self.description,
            "likelihood_reduction": float(self.likelihood_reduction),
            "impact_reduction": float(self.impact_reduction),
            "residual_likelihood": int(self.residual_likelihood),
            "residual_impact": int(self.residual_impact),
            "residual_score": int(self.residual_score),
            "closes": bool(self.closes),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Alternative":
        return cls(
            alternative_id=_s(payload, "alternative_id"),
            risk_id=_s(payload, "risk_id"),
            description=_s(payload, "description"),
            likelihood_reduction=_f(payload, "likelihood_reduction"),
            impact_reduction=_f(payload, "impact_reduction"),
            residual_likelihood=_i(payload, "residual_likelihood", 1),
            residual_impact=_i(payload, "residual_impact", 1),
            residual_score=_i(payload, "residual_score", 1),
            closes=_b(payload, "closes"),
            note=_s(payload, "note"),
        )


@dataclass
class EthicsTrigger:
    """伦理触发器规则及其命中结果。"""

    trigger_id: str = ""
    label: str = ""
    any_flags: list[str] = field(default_factory=list)
    all_flags: list[str] = field(default_factory=list)
    checklist_spec: list[dict[str, Any]] = field(default_factory=list)
    fired: bool = False
    matched_flags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trigger_id": self.trigger_id,
            "label": self.label,
            "any_flags": list(self.any_flags),
            "all_flags": list(self.all_flags),
            "checklist_spec": [dict(x) for x in self.checklist_spec],
            "fired": bool(self.fired),
            "matched_flags": list(self.matched_flags),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EthicsTrigger":
        return cls(
            trigger_id=_s(payload, "trigger_id"),
            label=_s(payload, "label"),
            any_flags=_str_list(payload, "any_flags"),
            all_flags=_str_list(payload, "all_flags"),
            checklist_spec=[dict(x) for x in _l(payload, "checklist_spec")
                            if isinstance(x, Mapping)],
            fired=_b(payload, "fired"),
            matched_flags=_str_list(payload, "matched_flags"),
        )


@dataclass
class ComplianceItem:
    """合规清单条目：证据引用与状态（不含审批结论）。"""

    item_id: str = ""
    trigger_id: str = ""
    requirement: str = ""
    evidence_expected: str = ""
    mandatory: bool = True
    evidence_ref: str = ""
    status: str = "pending"

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "trigger_id": self.trigger_id,
            "requirement": self.requirement,
            "evidence_expected": self.evidence_expected,
            "mandatory": bool(self.mandatory),
            "evidence_ref": self.evidence_ref,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ComplianceItem":
        return cls(
            item_id=_s(payload, "item_id"),
            trigger_id=_s(payload, "trigger_id"),
            requirement=_s(payload, "requirement"),
            evidence_expected=_s(payload, "evidence_expected"),
            mandatory=_b(payload, "mandatory", True),
            evidence_ref=_s(payload, "evidence_ref"),
            status=_s(payload, "status", "pending"),
        )


@dataclass
class ResourceTask:
    """待选任务：价值与各资源的消耗量。"""

    task_id: str = ""
    label: str = ""
    value: float = 0.0
    consumption: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "label": self.label,
            "value": float(self.value),
            "consumption": {str(k): float(v) for k, v in self.consumption.items()},
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResourceTask":
        return cls(
            task_id=_s(payload, "task_id"),
            label=_s(payload, "label"),
            value=_f(payload, "value"),
            consumption=_float_dict(payload, "consumption"),
        )


@dataclass
class ResourceSolution:
    """资源约束求解结果。"""

    method: str = ""
    selected_ids: list[str] = field(default_factory=list)
    total_value: float = 0.0
    consumption: dict[str, float] = field(default_factory=dict)
    capacities: dict[str, float] = field(default_factory=dict)
    feasible: bool = False
    upper_bound: float = 0.0
    gap: float = 0.0
    task_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "selected_ids": list(self.selected_ids),
            "total_value": float(self.total_value),
            "consumption": {str(k): float(v) for k, v in self.consumption.items()},
            "capacities": {str(k): float(v) for k, v in self.capacities.items()},
            "feasible": bool(self.feasible),
            "upper_bound": float(self.upper_bound),
            "gap": float(self.gap),
            "task_count": int(self.task_count),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResourceSolution":
        return cls(
            method=_s(payload, "method"),
            selected_ids=_str_list(payload, "selected_ids"),
            total_value=_f(payload, "total_value"),
            consumption=_float_dict(payload, "consumption"),
            capacities=_float_dict(payload, "capacities"),
            feasible=_b(payload, "feasible"),
            upper_bound=_f(payload, "upper_bound"),
            gap=_f(payload, "gap"),
            task_count=_i(payload, "task_count"),
        )


@dataclass
class ClosureRecord:
    """高风险项替代路径闭环记录。"""

    risk_id: str = ""
    level: str = ""
    original_score: int = 0
    alternative_ids: list[str] = field(default_factory=list)
    best_residual_score: int = 0
    closed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "risk_id": self.risk_id,
            "level": self.level,
            "original_score": int(self.original_score),
            "alternative_ids": list(self.alternative_ids),
            "best_residual_score": int(self.best_residual_score),
            "closed": bool(self.closed),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClosureRecord":
        return cls(
            risk_id=_s(payload, "risk_id"),
            level=_s(payload, "level"),
            original_score=_i(payload, "original_score"),
            alternative_ids=_str_list(payload, "alternative_ids"),
            best_residual_score=_i(payload, "best_residual_score"),
            closed=_b(payload, "closed"),
        )


@dataclass
class FeasibilityDataset:
    """本步完整结构化数据集，可整体 JSON 往返。"""

    project_title: str = ""
    reference_date: str = ""
    synthetic: bool = False
    notice: str = ""
    data_origin: str = ""
    source_file: str = ""
    upstream_bindings: list[str] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)
    dimension_order: list[str] = field(default_factory=list)
    dimension_scores: list[DimensionScore] = field(default_factory=list)
    overall_score: float = 0.0
    overall_verdict: str = ""
    risks: list[RiskItem] = field(default_factory=list)
    alternatives: list[Alternative] = field(default_factory=list)
    closures: list[ClosureRecord] = field(default_factory=list)
    risk_matrix: dict[str, Any] = field(default_factory=dict)
    ethics_flags: dict[str, bool] = field(default_factory=dict)
    ethics_triggers: list[EthicsTrigger] = field(default_factory=list)
    compliance_items: list[ComplianceItem] = field(default_factory=list)
    resource_tasks: list[ResourceTask] = field(default_factory=list)
    capacities: dict[str, float] = field(default_factory=dict)
    exact_solution: ResourceSolution = field(default_factory=ResourceSolution)
    greedy_solution: ResourceSolution = field(default_factory=ResourceSolution)
    sensitivity: dict[str, Any] = field(default_factory=dict)
    summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "reference_date": self.reference_date,
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
            "data_origin": self.data_origin,
            "source_file": self.source_file,
            "upstream_bindings": list(self.upstream_bindings),
            "config": dict(self.config),
            "dimension_order": list(self.dimension_order),
            "dimension_scores": [d.to_dict() for d in self.dimension_scores],
            "overall_score": float(self.overall_score),
            "overall_verdict": self.overall_verdict,
            "risks": [r.to_dict() for r in self.risks],
            "alternatives": [a.to_dict() for a in self.alternatives],
            "closures": [c.to_dict() for c in self.closures],
            "risk_matrix": dict(self.risk_matrix),
            "ethics_flags": {str(k): bool(v) for k, v in self.ethics_flags.items()},
            "ethics_triggers": [t.to_dict() for t in self.ethics_triggers],
            "compliance_items": [c.to_dict() for c in self.compliance_items],
            "resource_tasks": [t.to_dict() for t in self.resource_tasks],
            "capacities": {str(k): float(v) for k, v in self.capacities.items()},
            "exact_solution": self.exact_solution.to_dict(),
            "greedy_solution": self.greedy_solution.to_dict(),
            "sensitivity": dict(self.sensitivity),
            "summary": dict(self.summary),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FeasibilityDataset":
        flags = _d(payload, "ethics_flags")
        return cls(
            project_title=_s(payload, "project_title"),
            reference_date=_s(payload, "reference_date"),
            synthetic=_b(payload, "synthetic"),
            notice=_s(payload, "notice"),
            data_origin=_s(payload, "data_origin"),
            source_file=_s(payload, "source_file"),
            upstream_bindings=_str_list(payload, "upstream_bindings"),
            config=_d(payload, "config"),
            dimension_order=_str_list(payload, "dimension_order"),
            dimension_scores=[DimensionScore.from_dict(d)
                              for d in _l(payload, "dimension_scores")
                              if isinstance(d, Mapping)],
            overall_score=_f(payload, "overall_score"),
            overall_verdict=_s(payload, "overall_verdict"),
            risks=[RiskItem.from_dict(r) for r in _l(payload, "risks")
                   if isinstance(r, Mapping)],
            alternatives=[Alternative.from_dict(a) for a in _l(payload, "alternatives")
                          if isinstance(a, Mapping)],
            closures=[ClosureRecord.from_dict(c) for c in _l(payload, "closures")
                      if isinstance(c, Mapping)],
            risk_matrix=_d(payload, "risk_matrix"),
            ethics_flags={str(k): bool(v) for k, v in flags.items()},
            ethics_triggers=[EthicsTrigger.from_dict(t)
                             for t in _l(payload, "ethics_triggers")
                             if isinstance(t, Mapping)],
            compliance_items=[ComplianceItem.from_dict(c)
                              for c in _l(payload, "compliance_items")
                              if isinstance(c, Mapping)],
            resource_tasks=[ResourceTask.from_dict(t)
                            for t in _l(payload, "resource_tasks")
                            if isinstance(t, Mapping)],
            capacities=_float_dict(payload, "capacities"),
            exact_solution=ResourceSolution.from_dict(_d(payload, "exact_solution")),
            greedy_solution=ResourceSolution.from_dict(_d(payload, "greedy_solution")),
            sensitivity=_d(payload, "sensitivity"),
            summary=_d(payload, "summary"),
        )


# ---------------------------------------------------------------------------
# 5. 评分模型：归一化 / 加权 / 分类
# ---------------------------------------------------------------------------


def clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    """把数值截断到 [lo, hi]。"""
    return max(float(lo), min(float(hi), float(value)))


def safe_div(numerator: float, denominator: float,
             default: float = 0.0) -> float:
    """零分母安全除法。"""
    d = float(denominator)
    if abs(d) < 1e-12:
        return float(default)
    return float(numerator) / d


def normalize_benchmark(value: float, benchmark: float,
                        higher_is_better: bool) -> float:
    """按基准值归一化到 [0,1]；低优指标用反比。"""
    v = float(value)
    b = float(benchmark)
    if b <= 0:
        raise NumericDomainError(f"基准值须为正，收到 {b!r}")
    if higher_is_better:
        if v < 0:
            return 0.0
        return clamp(v / b)
    if v <= 0:
        return 1.0
    return clamp(b / v)


def normalize_piecewise(value: float, breakpoints: Sequence[float],
                        scores: Sequence[float]) -> float:
    """分段线性插值归一化；断点之外按端点截断。"""
    xs = [float(x) for x in breakpoints]
    ys = [float(y) for y in scores]
    if len(xs) < 2 or len(xs) != len(ys):
        raise NumericDomainError("piecewise 需等长且至少 2 个断点/分值")
    if any(xs[i] >= xs[i + 1] for i in range(len(xs) - 1)):
        raise NumericDomainError("piecewise 断点须严格递增")
    v = float(value)
    if v <= xs[0]:
        return clamp(ys[0])
    if v >= xs[-1]:
        return clamp(ys[-1])
    for i in range(len(xs) - 1):
        if xs[i] <= v <= xs[i + 1]:
            ratio = (v - xs[i]) / (xs[i + 1] - xs[i])
            return clamp(ys[i] + ratio * (ys[i + 1] - ys[i]))
    return clamp(ys[-1])


def logistic_score(value: float, midpoint: float, steepness: float) -> float:
    """逻辑斯蒂打分，值域 (0,1)。"""
    k = float(steepness)
    return 1.0 / (1.0 + math.exp(-k * (float(value) - float(midpoint))))


def normalize_indicator(ind: Indicator) -> float:
    """按指标方法分派归一化，结果截断到 [0,1]。"""
    if ind.method == "piecewise":
        return normalize_piecewise(ind.raw_value, ind.breakpoints,
                                   ind.piecewise_scores)
    if ind.method == "logistic":
        return clamp(logistic_score(ind.raw_value, ind.midpoint, ind.steepness))
    if ind.method == "benchmark":
        return normalize_benchmark(ind.raw_value, ind.benchmark,
                                   ind.higher_is_better)
    raise NumericDomainError(f"未知归一化方法 {ind.method!r}")


def validate_weights(weights: Sequence[float],
                     tolerance: float = DEFAULT_WEIGHT_TOLERANCE) -> bool:
    """权重须全部为正且总和为 1（容差内）。"""
    values = [float(w) for w in weights]
    if not values or any(w < 0 for w in values):
        return False
    return abs(sum(values) - 1.0) <= float(tolerance)


def weighted_mean(pairs: Sequence[tuple[float, float]]) -> float:
    """加权平均；自动按权重和归一化。"""
    items = [(float(v), float(w)) for v, w in pairs if float(w) > 0]
    total = sum(w for _, w in items)
    if total <= 0:
        return 0.0
    return sum(v * w for v, w in items) / total


def weighted_geometric_mean(pairs: Sequence[tuple[float, float]]) -> float:
    """加权几何平均；用于集中度/稳健性对照，值须为正。"""
    items = [(float(v), float(w)) for v, w in pairs
             if float(w) > 0 and float(v) > 0]
    total = sum(w for _, w in items)
    if total <= 0:
        return 0.0
    return math.exp(sum(w * math.log(v) for v, w in items) / total)


def classify_feasibility(score: float,
                         thresholds: Mapping[str, float]) -> str:
    """把评分映射为中性分类（不写结论性文字）。"""
    s = float(score)
    high = float(thresholds.get("high", DEFAULT_SCORE_THRESHOLDS["high"]))
    medium = float(thresholds.get("medium", DEFAULT_SCORE_THRESHOLDS["medium"]))
    if s >= high:
        return "above_high_reference"
    if s >= medium:
        return "between_references"
    return "below_medium_reference"


def score_dimension(name: str, weight: float,
                    indicators: Sequence[Indicator],
                    thresholds: Mapping[str, float]) -> DimensionScore:
    """计算单维可复算加权得分，并回填每个指标的归一化值。"""
    normalized = [round(normalize_indicator(ind), 6) for ind in indicators]
    for ind, value in zip(indicators, normalized):
        ind.normalized = value
    score = round(weighted_mean(
        [(value, ind.weight) for value, ind in zip(normalized, indicators)]), 6)
    return DimensionScore(
        dimension=name,
        weight=float(weight),
        indicators=list(indicators),
        weighted_score=score,
        verdict=classify_feasibility(score, thresholds),
    )


def score_all_dimensions(specs: Sequence[tuple[str, float, Sequence[Indicator]]],
                         thresholds: Mapping[str, float]) -> tuple[list[DimensionScore], float, str]:
    """计算四维得分与总体加权评分。"""
    scores = [score_dimension(name, weight, inds, thresholds)
              for name, weight, inds in specs]
    overall = round(weighted_mean(
        [(s.weighted_score, s.weight) for s in scores]), 6)
    return scores, overall, classify_feasibility(overall, thresholds)


def recompute_from_normalized(dataset: FeasibilityDataset) -> tuple[list[float], float]:
    """从产物中的归一化字段复算各维与总体得分（验收复算用）。"""
    dim_scores: list[float] = []
    for dim in dataset.dimension_scores:
        dim_scores.append(round(weighted_mean(
            [(ind.normalized, ind.weight) for ind in dim.indicators]), 6))
    overall = round(weighted_mean(
        [(value, dim.weight) for value, dim in zip(dim_scores,
                                                   dataset.dimension_scores)]), 6)
    return dim_scores, overall


# ---------------------------------------------------------------------------
# 6. 风险矩阵 / 残余风险 / 闭环
# ---------------------------------------------------------------------------


def validate_likelihood_impact(value: int) -> int:
    """可能性/影响须为 1-5 的整数。"""
    number = int(value)
    if not (LIKELIHOOD_MIN <= number <= LIKELIHOOD_MAX):
        raise NumericDomainError(f"可能性/影响须在 1-5，收到 {number!r}")
    return number


def risk_score(likelihood: int, impact: int) -> int:
    """风险分 = 可能性 × 影响。"""
    return validate_likelihood_impact(likelihood) * validate_likelihood_impact(impact)


def classify_risk_level(score: int,
                        thresholds: Mapping[str, int]) -> str:
    """按阈值把风险分映射为 low/medium/high/critical。"""
    s = int(score)
    critical = int(thresholds.get("critical",
                                  DEFAULT_RISK_THRESHOLDS["critical"]))
    high = int(thresholds.get("high", DEFAULT_RISK_THRESHOLDS["high"]))
    medium = int(thresholds.get("medium", DEFAULT_RISK_THRESHOLDS["medium"]))
    if s >= critical:
        return "critical"
    if s >= high:
        return "high"
    if s >= medium:
        return "medium"
    return "low"


def build_risk_matrix(risks: Sequence[RiskItem]) -> dict[str, Any]:
    """5x5 可能性×影响矩阵聚合，返回单元格计数与分级统计。"""
    cells: list[dict[str, Any]] = []
    for likelihood in range(LIKELIHOOD_MIN, LIKELIHOOD_MAX + 1):
        for impact in range(IMPACT_MIN, IMPACT_MAX + 1):
            count = sum(1 for r in risks
                        if r.likelihood == likelihood and r.impact == impact)
            cells.append({
                "likelihood": likelihood,
                "impact": impact,
                "product": likelihood * impact,
                "count": count,
            })
    by_level = {level: sum(1 for r in risks if r.level == level)
                for level in RISK_LEVELS}
    scores = [r.score for r in risks]
    return {
        "cells": cells,
        "cell_count": len(cells),
        "total_risks": len(risks),
        "by_level": by_level,
        "expected_product": round(sum(scores) / len(scores), 6) if scores else 0.0,
        "max_product": max(scores) if scores else 0,
    }


def gini(values: Sequence[float]) -> float:
    """Gini 集中度，基于成对绝对差，定义在 [0,1]。"""
    xs = [float(v) for v in values]
    n = len(xs)
    if n == 0:
        return 0.0
    mean = sum(xs) / n
    if mean <= 0:
        return 0.0
    total = 0.0
    for a in xs:
        for b in xs:
            total += abs(a - b)
    return total / (2.0 * n * n * mean)


def risk_concentration(risks: Sequence[RiskItem]) -> float:
    """按维度聚合风险分后的 Gini 集中度。"""
    totals: dict[str, float] = {}
    for r in risks:
        totals[r.dimension] = totals.get(r.dimension, 0.0) + r.score
    return round(gini(list(totals.values())), 6)


def apply_mitigation(likelihood: int, impact: int,
                     likelihood_reduction: float,
                     impact_reduction: float) -> tuple[int, int, int]:
    """应用缓解比例，重算残余可能性/影响/风险分（下限为 1）。"""
    lr = clamp(likelihood_reduction)
    ir = clamp(impact_reduction)
    residual_l = max(1, int(round(likelihood * (1.0 - lr))))
    residual_i = max(1, int(round(impact * (1.0 - ir))))
    return residual_l, residual_i, residual_l * residual_i


def evaluate_closure(risk: RiskItem,
                     alternatives: Sequence[Alternative],
                     thresholds: Mapping[str, int]) -> ClosureRecord:
    """判定高风险项是否被至少一条替代路径降级到非高风险。"""
    bound = [a for a in alternatives if a.risk_id == risk.risk_id]
    residual_scores: list[int] = []
    for alt in bound:
        residual_scores.append(alt.residual_score)
    best = min(residual_scores) if residual_scores else risk.score
    level = classify_risk_level(best, thresholds)
    return ClosureRecord(
        risk_id=risk.risk_id,
        level=risk.level,
        original_score=risk.score,
        alternative_ids=[a.alternative_id for a in bound],
        best_residual_score=best,
        closed=bool(bound) and level in CLOSED_RISK_LEVELS,
    )


# ---------------------------------------------------------------------------
# 7. 伦理触发器规则引擎与合规清单
# ---------------------------------------------------------------------------


def trigger_matches(spec: Mapping[str, Any],
                    flags: Mapping[str, bool]) -> tuple[bool, list[str]]:
    """按 any_flags / all_flags 判定触发器是否命中，并给出命中标记。"""
    any_flags = [str(x) for x in spec.get("any_flags", [])]
    all_flags = [str(x) for x in spec.get("all_flags", [])]
    matched = [name for name in any_flags if bool(flags.get(name, False))]
    any_ok = bool(matched) if any_flags else True
    all_ok = all(bool(flags.get(name, False)) for name in all_flags) \
        if all_flags else True
    return (any_ok and all_ok), matched


def evaluate_ethics_triggers(flags: Mapping[str, bool],
                             specs: Sequence[Mapping[str, Any]] = ETHICS_RULE_SPECS
                             ) -> list[EthicsTrigger]:
    """对全部伦理规则求值，返回带命中状态的触发器清单。"""
    triggers: list[EthicsTrigger] = []
    seen: set[str] = set()
    for spec in specs:
        trigger_id = str(spec.get("trigger_id", ""))
        if not trigger_id or trigger_id in seen:
            raise EthicsRuleError(f"伦理规则标识缺失或重复：{trigger_id!r}")
        seen.add(trigger_id)
        checklist = spec.get("checklist", [])
        if not isinstance(checklist, (list, tuple)) or not checklist:
            raise EthicsRuleError(f"{trigger_id} 缺合规清单规格")
        fired, matched = trigger_matches(spec, flags)
        triggers.append(EthicsTrigger(
            trigger_id=trigger_id,
            label=str(spec.get("label", "")),
            any_flags=[str(x) for x in spec.get("any_flags", [])],
            all_flags=[str(x) for x in spec.get("all_flags", [])],
            checklist_spec=[dict(x) for x in checklist if isinstance(x, Mapping)],
            fired=bool(fired),
            matched_flags=matched,
        ))
    return triggers


def build_compliance_checklist(triggers: Sequence[EthicsTrigger],
                               evidence: Mapping[str, str]) -> list[ComplianceItem]:
    """由命中触发器生成合规清单；状态只区分已录证据/待补，不声称审批通过。"""
    items: list[ComplianceItem] = []
    for trigger in triggers:
        if not trigger.fired:
            continue
        for spec in trigger.checklist_spec:
            item_id = str(spec.get("item_id", ""))
            if not item_id:
                raise EthicsRuleError(f"{trigger.trigger_id} 清单条目缺 item_id")
            ref = str(evidence.get(item_id, "")).strip()
            items.append(ComplianceItem(
                item_id=item_id,
                trigger_id=trigger.trigger_id,
                requirement=str(spec.get("requirement", "")),
                evidence_expected=str(spec.get("evidence_expected", "")),
                mandatory=bool(spec.get("mandatory", True)),
                evidence_ref=ref,
                status="evidence_recorded" if ref else "pending",
            ))
    return items


def compliance_summary(triggers: Sequence[EthicsTrigger],
                       items: Sequence[ComplianceItem]) -> dict[str, Any]:
    """合规清单汇总（计数与覆盖率，不含审批结论）。"""
    fired = [t.trigger_id for t in triggers if t.fired]
    mandatory = [c for c in items if c.mandatory]
    recorded = [c for c in items if c.status == "evidence_recorded"]
    return {
        "trigger_count": len(triggers),
        "fired_triggers": fired,
        "fired_count": len(fired),
        "checklist_count": len(items),
        "mandatory_count": len(mandatory),
        "mandatory_recorded": sum(1 for c in mandatory
                                  if c.status == "evidence_recorded"),
        "recorded_count": len(recorded),
        "coverage": round(len(recorded) / len(items), 6) if items else 0.0,
    }


# ---------------------------------------------------------------------------
# 8. 资源约束求解：贪心 / 精确 / 分数 LP 上界 / 可行性复核
# ---------------------------------------------------------------------------


def greedy_ratio(task: ResourceTask,
                 capacities: Mapping[str, float]) -> float:
    """价值 / 归一化资源足迹，作为贪心排序键。"""
    footprint = 0.0
    for resource, cap in capacities.items():
        if float(cap) > 0:
            footprint += float(task.consumption.get(resource, 0.0)) / float(cap)
    if footprint <= 0:
        return float("inf")
    return float(task.value) / footprint


def fits(task: ResourceTask, used: Mapping[str, float],
         capacities: Mapping[str, float]) -> bool:
    """在已用资源基础上，任务是否仍满足全部容量约束。"""
    for resource, cap in capacities.items():
        if float(used.get(resource, 0.0)) + float(task.consumption.get(resource, 0.0)) \
                > float(cap) + 1e-9:
            return False
    return True


def consumption_of(tasks: Sequence[ResourceTask],
                   selected_ids: Sequence[str],
                   capacities: Mapping[str, float]) -> dict[str, float]:
    """重算被选任务集合的各资源消耗总量。"""
    by_id = {t.task_id: t for t in tasks}
    used = {str(r): 0.0 for r in capacities}
    for tid in selected_ids:
        task = by_id.get(tid)
        if task is None:
            continue
        for resource in capacities:
            used[str(resource)] += float(task.consumption.get(resource, 0.0))
    return used


def verify_feasibility(selected_ids: Sequence[str],
                       tasks: Sequence[ResourceTask],
                       capacities: Mapping[str, float]) -> bool:
    """独立复核一组任务是否在容量内可行。"""
    used = consumption_of(tasks, selected_ids, capacities)
    for resource, cap in capacities.items():
        if used.get(str(resource), 0.0) > float(cap) + 1e-9:
            return False
    return True


def total_value_of(tasks: Sequence[ResourceTask],
                   selected_ids: Sequence[str]) -> float:
    by_id = {t.task_id: t.value for t in tasks}
    return sum(by_id.get(tid, 0.0) for tid in selected_ids)


def fractional_knapsack_bound(tasks: Sequence[ResourceTask],
                              capacities: Mapping[str, float]) -> float:
    """单约束分数背包 LP 最优值，对每个资源求上界后取最小，作为 0/1 多约束
    整数最优值的可证明上界（任何可行整数解对每个单约束也必可行）。"""
    if not capacities:
        return sum(float(t.value) for t in tasks)
    bounds: list[float] = []
    for resource, cap in capacities.items():
        capacity = float(cap)
        if capacity <= 0:
            raise NumericDomainError(f"资源容量须为正：{resource!r}={cap!r}")
        free = sum(float(t.value) for t in tasks
                   if float(t.consumption.get(resource, 0.0)) <= 0)
        consuming = [t for t in tasks
                     if float(t.consumption.get(resource, 0.0)) > 0]
        consuming.sort(key=lambda t: (-float(t.value)
                                      / float(t.consumption[resource]),
                                      t.task_id))
        remaining = capacity
        value = free
        for task in consuming:
            if remaining <= 0:
                break
            cost = float(task.consumption[resource])
            fraction = min(1.0, remaining / cost)
            value += float(task.value) * fraction
            remaining -= fraction * cost
        bounds.append(value)
    return round(min(bounds), 6)


def greedy_resource_allocation(tasks: Sequence[ResourceTask],
                               capacities: Mapping[str, float],
                               upper_bound: float = 0.0) -> ResourceSolution:
    """按价值/足迹比贪心选择可行任务集合。"""
    ordered = sorted(tasks, key=lambda t: (-greedy_ratio(t, capacities), t.task_id))
    selected: list[str] = []
    used = {str(r): 0.0 for r in capacities}
    for task in ordered:
        if fits(task, used, capacities):
            selected.append(task.task_id)
            for resource in capacities:
                used[str(resource)] += float(task.consumption.get(resource, 0.0))
    value = round(total_value_of(tasks, selected), 6)
    return ResourceSolution(
        method="greedy_ratio",
        selected_ids=selected,
        total_value=value,
        consumption={k: round(v, 6) for k, v in used.items()},
        capacities={str(k): float(v) for k, v in capacities.items()},
        feasible=verify_feasibility(selected, tasks, capacities),
        upper_bound=round(upper_bound, 6),
        gap=round(upper_bound - value, 6),
        task_count=len(selected),
    )


def exact_resource_solver(tasks: Sequence[ResourceTask],
                          capacities: Mapping[str, float],
                          upper_bound: float = 0.0,
                          max_items: int = DEFAULT_MAX_EXACT_ITEMS) -> ResourceSolution:
    """子集枚举精确求 0/1 多约束最优解；小规模确定性、可按位掩码复算。"""
    n = len(tasks)
    if n > int(max_items):
        raise ResourceError(f"精确求解任务数 {n} 超过上限 {max_items}")
    best_value = -1.0
    best_ids: tuple[str, ...] = ()
    for mask in range(1 << n):
        ids = tuple(sorted(tasks[i].task_id for i in range(n)
                           if (mask >> i) & 1))
        used = consumption_of(tasks, ids, capacities)
        if any(used.get(str(r), 0.0) > float(cap) + 1e-9
               for r, cap in capacities.items()):
            continue
        value = total_value_of(tasks, ids)
        if value > best_value or (value == best_value and ids < best_ids):
            best_value = value
            best_ids = ids
    selected = list(best_ids)
    used = consumption_of(tasks, selected, capacities)
    value = round(total_value_of(tasks, selected), 6)
    return ResourceSolution(
        method="exact_subset_enumeration",
        selected_ids=selected,
        total_value=value,
        consumption={k: round(v, 6) for k, v in used.items()},
        capacities={str(k): float(v) for k, v in capacities.items()},
        feasible=verify_feasibility(selected, tasks, capacities),
        upper_bound=round(upper_bound, 6),
        gap=round(upper_bound - value, 6),
        task_count=len(selected),
    )


# ---------------------------------------------------------------------------
# 9. 敏感性分析
# ---------------------------------------------------------------------------


def perturb_sensitivity(dimension_scores: Sequence[DimensionScore],
                        delta: float,
                        thresholds: Mapping[str, float]) -> dict[str, Any]:
    """逐维权重 ±δ 扰动、重归一化、重算总体评分并记录判定是否翻转。"""
    weights = {d.dimension: d.weight for d in dimension_scores}
    scores = {d.dimension: d.weighted_score for d in dimension_scores}
    baseline = round(weighted_mean(
        [(scores[k], weights[k]) for k in weights]), 6)
    baseline_verdict = classify_feasibility(baseline, thresholds)
    records: list[dict[str, Any]] = []
    for dim in sorted(weights):
        for direction in (-1, 1):
            perturbed = dict(weights)
            perturbed[dim] = max(0.0, perturbed[dim] + direction * float(delta))
            total = sum(perturbed.values())
            if total <= 0:
                continue
            normalized = {k: v / total for k, v in perturbed.items()}
            recomputed = round(weighted_mean(
                [(scores[k], normalized[k]) for k in normalized]), 6)
            verdict = classify_feasibility(recomputed, thresholds)
            records.append({
                "dimension": dim,
                "direction": "minus" if direction < 0 else "plus",
                "perturbed_weight": round(perturbed[dim], 6),
                "renormalized_weight": round(normalized[dim], 6),
                "recomputed_score": recomputed,
                "baseline_verdict": baseline_verdict,
                "perturbed_verdict": verdict,
                "flip": verdict != baseline_verdict,
            })
    return {
        "delta": float(delta),
        "baseline_score": baseline,
        "baseline_verdict": baseline_verdict,
        "record_count": len(records),
        "flip_count": sum(1 for r in records if r["flip"]),
        "records": records,
    }


# ---------------------------------------------------------------------------
# 10. 输入装载与数据集构建
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学参数，全部允许被 ctx.config_value() 覆盖。"""
    return {
        "score_thresholds": dict(ctx.config_value(
            "feasibility_score_thresholds", DEFAULT_SCORE_THRESHOLDS)),
        "risk_thresholds": dict(ctx.config_value(
            "feasibility_risk_thresholds", DEFAULT_RISK_THRESHOLDS)),
        "sensitivity_delta": float(ctx.config_value(
            "sensitivity_delta", DEFAULT_SENSITIVITY_DELTA)),
        "max_exact_items": int(ctx.config_value(
            "max_exact_items", DEFAULT_MAX_EXACT_ITEMS)),
        "weight_tolerance": float(ctx.config_value(
            "weight_tolerance", DEFAULT_WEIGHT_TOLERANCE)),
    }


def parse_dimension_specs(raw: Mapping[str, Any],
                          config: Mapping[str, Any],
                          tolerance: float) -> list[tuple[str, float, list[Indicator]]]:
    """解析四维原始指标，校验权重和，返回评分规格。"""
    dimensions = _d(raw, "dimensions")
    specs: list[tuple[str, float, list[Indicator]]] = []
    dim_weights: list[float] = []
    for name in DIMENSIONS:
        block = dimensions.get(name)
        if not isinstance(block, Mapping):
            raise FeasibilitySchemaError(f"缺维度 {name} 的录入块")
        weight = _f(block, "weight")
        dim_weights.append(weight)
        raw_indicators = block.get("indicators")
        if not isinstance(raw_indicators, (list, tuple)) or not raw_indicators:
            raise FeasibilitySchemaError(f"维度 {name} 缺 indicators 数组")
        indicators: list[Indicator] = []
        for index, item in enumerate(raw_indicators, 1):
            if not isinstance(item, Mapping):
                raise FeasibilitySchemaError(f"{name}.indicators[{index}] 非对象")
            ind = Indicator.from_dict(item)
            if not ID_PATTERN.match(ind.key):
                raise FeasibilitySchemaError(
                    f"{name}.indicators[{index}].key 非法：{ind.key!r}")
            if ind.method not in NORMALIZATION_METHODS:
                raise FeasibilitySchemaError(
                    f"{name}.indicators[{index}].method 非法：{ind.method!r}")
            indicators.append(ind)
        if not validate_weights([i.weight for i in indicators], tolerance):
            raise WeightError(f"维度 {name} 指标权重和非 1")
        specs.append((name, weight, indicators))
    if not validate_weights(dim_weights, tolerance):
        raise WeightError(f"四维权重和非 1：{dim_weights}")
    return specs


def parse_risks(raw: Mapping[str, Any],
                thresholds: Mapping[str, int]) -> list[RiskItem]:
    """解析风险清单并重算风险分与等级。"""
    items = raw.get("risks")
    if not isinstance(items, (list, tuple)):
        raise FeasibilitySchemaError("缺 risks 数组")
    risks: list[RiskItem] = []
    for index, item in enumerate(items, 1):
        if not isinstance(item, Mapping):
            raise FeasibilitySchemaError(f"risks[{index}] 非对象")
        likelihood = validate_likelihood_impact(_i(item, "likelihood", 1))
        impact = validate_likelihood_impact(_i(item, "impact", 1))
        score = risk_score(likelihood, impact)
        risks.append(RiskItem(
            risk_id=_s(item, "risk_id") or f"RK{index:02d}",
            description=normalize_whitespace(_s(item, "description")),
            dimension=_s(item, "dimension"),
            likelihood=likelihood,
            impact=impact,
            score=score,
            level=classify_risk_level(score, thresholds),
            alternative_ids=_str_list(item, "alternative_ids"),
        ))
    return risks


def parse_alternatives(raw: Mapping[str, Any],
                       risks: Sequence[RiskItem],
                       thresholds: Mapping[str, int]) -> list[Alternative]:
    """解析替代路径，重算残余风险并判定是否闭环。"""
    items = raw.get("alternatives")
    if not isinstance(items, (list, tuple)):
        raise FeasibilitySchemaError("缺 alternatives 数组")
    by_id = {r.risk_id: r for r in risks}
    alternatives: list[Alternative] = []
    for index, item in enumerate(items, 1):
        if not isinstance(item, Mapping):
            raise FeasibilitySchemaError(f"alternatives[{index}] 非对象")
        risk_id = _s(item, "risk_id")
        risk = by_id.get(risk_id)
        if risk is None:
            raise FeasibilitySchemaError(f"替代路径引用未知风险 {risk_id!r}")
        rl, ri, rs = apply_mitigation(
            risk.likelihood, risk.impact,
            _f(item, "likelihood_reduction"),
            _f(item, "impact_reduction"))
        residual_level = classify_risk_level(rs, thresholds)
        alternatives.append(Alternative(
            alternative_id=_s(item, "alternative_id") or f"AL{index:02d}",
            risk_id=risk_id,
            description=normalize_whitespace(_s(item, "description")),
            likelihood_reduction=clamp(_f(item, "likelihood_reduction")),
            impact_reduction=clamp(_f(item, "impact_reduction")),
            residual_likelihood=rl,
            residual_impact=ri,
            residual_score=rs,
            closes=residual_level in CLOSED_RISK_LEVELS,
            note=_s(item, "note"),
        ))
    return alternatives


def parse_resources(raw: Mapping[str, Any]) -> tuple[dict[str, float], list[ResourceTask]]:
    """解析资源容量与任务清单。"""
    block = _d(raw, "resources")
    capacities = _float_dict(block, "capacities")
    if not capacities:
        raise FeasibilitySchemaError("resources.capacities 为空")
    for name, cap in capacities.items():
        if cap <= 0:
            raise NumericDomainError(f"资源容量须为正：{name!r}={cap!r}")
    raw_tasks = block.get("tasks")
    if not isinstance(raw_tasks, (list, tuple)) or not raw_tasks:
        raise FeasibilitySchemaError("resources.tasks 为空")
    tasks: list[ResourceTask] = []
    for index, item in enumerate(raw_tasks, 1):
        if not isinstance(item, Mapping):
            raise FeasibilitySchemaError(f"tasks[{index}] 非对象")
        task = ResourceTask.from_dict(item)
        if not ID_PATTERN.match(task.task_id):
            raise FeasibilitySchemaError(f"tasks[{index}].task_id 非法")
        if set(task.consumption) != set(capacities):
            raise FeasibilitySchemaError(
                f"任务 {task.task_id} 消耗字段与容量字段不一致")
        tasks.append(task)
    return capacities, tasks


def build_dataset(raw: Any, config: Mapping[str, Any],
                  data_origin: str, notice: str) -> FeasibilityDataset:
    """纯函数：把录入材料构建为完整可行性数据集（不依赖 ctx，便于自测）。"""
    if not isinstance(raw, dict):
        raise FeasibilitySchemaError("008_input.json 顶层必须是对象")
    tolerance = float(config.get("weight_tolerance", DEFAULT_WEIGHT_TOLERANCE))
    score_thresholds = dict(config.get("score_thresholds",
                                       DEFAULT_SCORE_THRESHOLDS))
    risk_thresholds = dict(config.get("risk_thresholds",
                                      DEFAULT_RISK_THRESHOLDS))
    delta = float(config.get("sensitivity_delta", DEFAULT_SENSITIVITY_DELTA))
    max_items = int(config.get("max_exact_items", DEFAULT_MAX_EXACT_ITEMS))

    specs = parse_dimension_specs(raw, config, tolerance)
    scores, overall, verdict = score_all_dimensions(specs, score_thresholds)
    risks = parse_risks(raw, risk_thresholds)
    alternatives = parse_alternatives(raw, risks, risk_thresholds)
    closures = [evaluate_closure(r, alternatives, risk_thresholds)
                for r in risks if r.level in HIGH_RISK_LEVELS]
    risk_matrix = build_risk_matrix(risks)

    flags_raw = _d(raw, "ethics_flags")
    flags = {str(k): bool(v) for k, v in flags_raw.items()}
    triggers = evaluate_ethics_triggers(flags)
    evidence_raw = _d(raw, "compliance_evidence")
    evidence = {str(k): str(v) for k, v in evidence_raw.items()}
    items = build_compliance_checklist(triggers, evidence)

    capacities, tasks = parse_resources(raw)
    upper = fractional_knapsack_bound(tasks, capacities)
    exact = exact_resource_solver(tasks, capacities, upper, max_items)
    greedy = greedy_resource_allocation(tasks, capacities, upper)

    sensitivity = perturb_sensitivity(scores, delta, score_thresholds)
    summary = {
        "dimension_count": len(scores),
        "indicator_count": sum(len(d.indicators) for d in scores),
        "overall_score": overall,
        "overall_verdict": verdict,
        "risk_count": len(risks),
        "high_risk_count": sum(1 for r in risks if r.level in HIGH_RISK_LEVELS),
        "closed_high_risk_count": sum(1 for c in closures if c.closed),
        "fired_trigger_count": sum(1 for t in triggers if t.fired),
        "checklist_count": len(items),
        "mandatory_recorded": compliance_summary(triggers, items)["mandatory_recorded"],
        "exact_value": exact.total_value,
        "greedy_value": greedy.total_value,
        "upper_bound": upper,
        "sensitivity_flip_count": sensitivity["flip_count"],
        "risk_concentration": risk_concentration(risks),
    }
    return FeasibilityDataset(
        project_title=normalize_whitespace(_s(raw, "project_title")),
        reference_date=_s(raw, "reference_date"),
        synthetic=_b(raw, "synthetic"),
        notice=notice,
        data_origin=data_origin,
        source_file=INPUT_NAME,
        upstream_bindings=_str_list(raw, "upstream_bindings"),
        config=dict(config),
        dimension_order=list(DIMENSIONS),
        dimension_scores=scores,
        overall_score=overall,
        overall_verdict=verdict,
        risks=risks,
        alternatives=alternatives,
        closures=closures,
        risk_matrix=risk_matrix,
        ethics_flags=flags,
        ethics_triggers=triggers,
        compliance_items=items,
        resource_tasks=tasks,
        capacities=capacities,
        exact_solution=exact,
        greedy_solution=greedy,
        sensitivity=sensitivity,
        summary=summary,
    )


def load_payload(ctx: Any, config: Mapping[str, Any]) -> FeasibilityDataset:
    """装载真实/自检输入并构建数据集；缺输入由框架阻塞。"""
    raw = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    merged = dict(config)
    if isinstance(raw, dict):
        if isinstance(raw.get("score_thresholds"), dict):
            merged["score_thresholds"] = dict(raw["score_thresholds"])
        if isinstance(raw.get("risk_thresholds"), dict):
            merged["risk_thresholds"] = dict(raw["risk_thresholds"])
        if "sensitivity_delta" in raw:
            merged["sensitivity_delta"] = _f(raw, "sensitivity_delta",
                                             merged["sensitivity_delta"])
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    notice = SELFTEST_NOTICE if ctx.is_selftest else ""
    return build_dataset(raw, merged, origin, notice)


# ---------------------------------------------------------------------------
# 11. 多格式渲染
# ---------------------------------------------------------------------------


def render_structured_payload(ds: FeasibilityDataset) -> dict[str, Any]:
    """结构化 JSON 产物。"""
    spec = spec_of(STEP_NUM)
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec.duty,
        "spec_acceptance": spec.acceptance,
        "artifact_rel": spec.artifact_rel,
        "generated_at": io.utc_now_iso(),
        "data_origin": ds.data_origin,
        "notice": ds.notice,
        "synthetic": bool(ds.synthetic),
        "dataset": ds.to_dict(),
        "compliance": compliance_summary(ds.ethics_triggers, ds.compliance_items),
    }


def render_score_rows(ds: FeasibilityDataset) -> list[dict[str, Any]]:
    """四维评分 CSV：每维一行 + 总体一行。"""
    rows: list[dict[str, Any]] = []
    for dim in ds.dimension_scores:
        rows.append({
            "row_type": "dimension",
            "key": dim.dimension,
            "weight": dim.weight,
            "score": dim.weighted_score,
            "verdict": dim.verdict,
            "indicator_count": len(dim.indicators),
            "arithmetic_mean": round(weighted_mean(
                [(i.normalized, 1.0) for i in dim.indicators]), 6),
            "geometric_mean": round(weighted_geometric_mean(
                [(i.normalized, i.weight) for i in dim.indicators]), 6),
        })
    rows.append({
        "row_type": "overall",
        "key": "overall",
        "weight": 1.0,
        "score": ds.overall_score,
        "verdict": ds.overall_verdict,
        "indicator_count": sum(len(d.indicators) for d in ds.dimension_scores),
        "arithmetic_mean": round(weighted_mean(
            [(d.weighted_score, 1.0) for d in ds.dimension_scores]), 6),
        "geometric_mean": round(weighted_geometric_mean(
            [(d.weighted_score, d.weight) for d in ds.dimension_scores]), 6),
    })
    return rows


SCORE_CSV_FIELDS = ["row_type", "key", "weight", "score", "verdict",
                    "indicator_count", "arithmetic_mean", "geometric_mean"]
RISK_CSV_FIELDS = ["risk_id", "dimension", "likelihood", "impact", "score",
                   "level", "alternative_ids", "closed", "best_residual_score"]


def render_risk_rows(ds: FeasibilityDataset) -> list[dict[str, Any]]:
    """风险登记 CSV。"""
    closure_by_id = {c.risk_id: c for c in ds.closures}
    rows: list[dict[str, Any]] = []
    for risk in ds.risks:
        closure = closure_by_id.get(risk.risk_id)
        rows.append({
            "risk_id": risk.risk_id,
            "dimension": risk.dimension,
            "likelihood": risk.likelihood,
            "impact": risk.impact,
            "score": risk.score,
            "level": risk.level,
            "alternative_ids": ",".join(risk.alternative_ids),
            "closed": int(closure.closed) if closure else 0,
            "best_residual_score": closure.best_residual_score if closure else risk.score,
        })
    return rows


def render_jsonl_records(ds: FeasibilityDataset) -> list[dict[str, Any]]:
    """每维、每风险、每清单条目一条 JSONL 记录。"""
    records: list[dict[str, Any]] = []
    for dim in ds.dimension_scores:
        records.append({
            "record_type": "dimension",
            "key": dim.dimension,
            "weight": dim.weight,
            "score": dim.weighted_score,
            "verdict": dim.verdict,
        })
    for risk in ds.risks:
        records.append({
            "record_type": "risk",
            "key": risk.risk_id,
            "score": risk.score,
            "level": risk.level,
            "alternative_ids": list(risk.alternative_ids),
        })
    for trigger in ds.ethics_triggers:
        records.append({
            "record_type": "ethics_trigger",
            "key": trigger.trigger_id,
            "fired": trigger.fired,
            "matched_flags": list(trigger.matched_flags),
        })
    for item in ds.compliance_items:
        records.append({
            "record_type": "compliance_item",
            "key": item.item_id,
            "status": item.status,
            "mandatory": item.mandatory,
        })
    return records


def render_markdown(ds: FeasibilityDataset) -> str:
    """主产物 008_feasibility.md：四维量化判断 + 风险 + 合规 + 资源 + 敏感性。"""
    spec = spec_of(STEP_NUM)
    comp = compliance_summary(ds.ethics_triggers, ds.compliance_items)
    lines: list[str] = []
    lines.append("# 008 四维可行性评估记录")
    lines.append("")
    lines.append(f"- 项目：{ds.project_title or '（未提供）'}")
    lines.append(f"- 参考日期：{ds.reference_date or '（未提供）'}")
    lines.append(f"- 数据来源：{ds.data_origin}")
    lines.append(f"- 数据声明：{ds.notice or '（真实录入材料）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 总体评分：{ds.overall_score:.6f}；分类：{ds.overall_verdict}")
    lines.append("")
    lines.append("> 本文件由程序渲染。评分、风险等级、合规清单、资源组合均由输入数值"
                 "计算得到；程序不代写可行性结论，不代替伦理审批，"
                 "也不把清单已生成说成审查已通过。")
    lines.append("")
    lines.append("## 1. 四维量化评分")
    lines.append("")
    lines.append(io.markdown_table(
        ["维度", "权重", "加权得分", "分类", "指标数"],
        [[DIMENSION_LABELS.get(d.dimension, d.dimension), d.weight,
          f"{d.weighted_score:.6f}", d.verdict, len(d.indicators)]
         for d in ds.dimension_scores],
    ))
    for dim in ds.dimension_scores:
        lines.append(f"### {DIMENSION_LABELS.get(dim.dimension, dim.dimension)}")
        lines.append("")
        lines.append(io.markdown_table(
            ["指标", "原始值", "基准", "方法", "高优", "权重", "归一化", "可复算"],
            [[i.label, i.raw_value, i.benchmark, i.method,
              "是" if i.higher_is_better else "否", i.weight,
              f"{i.normalized:.6f}",
              f"{round(normalize_indicator(i), 6):.6f}"]
             for i in dim.indicators],
        ))
    dim_recompute, overall_recompute = recompute_from_normalized(ds)
    lines.append(f"从归一化字段复算各维：{dim_recompute}；"
                 f"复算总体：{overall_recompute:.6f}")
    lines.append("")
    lines.append("## 2. 风险矩阵（可能性 × 影响）")
    lines.append("")
    lines.append(io.markdown_table(
        ["风险", "维度", "可能性", "影响", "乘积", "等级", "绑定替代路径"],
        [[r.risk_id, r.dimension, r.likelihood, r.impact, r.score,
          r.level, ",".join(r.alternative_ids) or "-"] for r in ds.risks],
    ))
    lines.append(f"矩阵单元格数：{ds.risk_matrix['cell_count']}；"
                 f"风险数：{ds.risk_matrix['total_risks']}；"
                 f"期望乘积：{ds.risk_matrix['expected_product']}；"
                 f"最大乘积：{ds.risk_matrix['max_product']}")
    lines.append("")
    lines.append(io.markdown_table(
        ["等级", "数量"],
        [[level, ds.risk_matrix["by_level"].get(level, 0)]
         for level in RISK_LEVELS],
    ))
    lines.append("")
    lines.append("### 2.1 5x5 矩阵非零单元")
    lines.append("")
    lines.append(io.markdown_table(
        ["可能性", "影响", "乘积", "风险数"],
        [[c["likelihood"], c["impact"], c["product"], c["count"]]
         for c in ds.risk_matrix["cells"] if c["count"] > 0],
    ))
    lines.append("")
    lines.append("## 3. 高风险项替代路径与闭环")
    lines.append("")
    lines.append(io.markdown_table(
        ["风险", "原等级", "原乘积", "替代路径", "最小残余乘积", "降级闭环"],
        [[c.risk_id, c.level, c.original_score,
          ",".join(c.alternative_ids) or "-", c.best_residual_score,
          "是" if c.closed else "否"] for c in ds.closures],
    ))
    lines.append("")
    lines.append(io.markdown_table(
        ["替代路径", "风险", "可能性缓解", "影响缓解", "残余可能性",
         "残余影响", "残余乘积", "闭环"],
        [[a.alternative_id, a.risk_id, a.likelihood_reduction,
          a.impact_reduction, a.residual_likelihood, a.residual_impact,
          a.residual_score, "是" if a.closes else "否"]
         for a in ds.alternatives],
    ))
    lines.append("")
    lines.append("## 4. 伦理触发器与合规清单")
    lines.append("")
    lines.append(f"命中触发器：{comp['fired_triggers']}；"
                 f"清单条目：{comp['checklist_count']}；"
                 f"必需条目：{comp['mandatory_count']}；"
                 f"必需已录证据：{comp['mandatory_recorded']}；"
                 f"证据覆盖率：{comp['coverage']}")
    lines.append("")
    lines.append(io.markdown_table(
        ["触发器", "标签", "命中", "命中标记", "any_flags"],
        [[t.trigger_id, t.label, "是" if t.fired else "否",
          ",".join(t.matched_flags) or "-", ",".join(t.any_flags)]
         for t in ds.ethics_triggers],
    ))
    lines.append("")
    lines.append(io.markdown_table(
        ["条目", "触发器", "要求", "期望证据", "必需", "证据引用", "状态"],
        [[c.item_id, c.trigger_id, c.requirement, c.evidence_expected,
          "是" if c.mandatory else "否", c.evidence_ref or "-", c.status]
         for c in ds.compliance_items],
    ))
    lines.append("")
    lines.append("## 5. 资源约束求解")
    lines.append("")
    lines.append(io.markdown_table(
        ["方法", "选中任务", "任务数", "总价值", "分数上界", "差值", "可行"],
        [[s.method, ",".join(s.selected_ids) or "-", s.task_count,
          f"{s.total_value:.6f}", f"{s.upper_bound:.6f}",
          f"{s.gap:.6f}", "是" if s.feasible else "否"]
         for s in (ds.exact_solution, ds.greedy_solution)],
    ))
    lines.append("")
    lines.append(io.markdown_table(
        ["资源", "容量", "精确解消耗", "贪心解消耗"],
        [[r, ds.capacities.get(r, 0),
          ds.exact_solution.consumption.get(r, 0),
          ds.greedy_solution.consumption.get(r, 0)]
         for r in ds.capacities],
    ))
    lines.append("")
    lines.append("## 6. 敏感性分析（逐维权重扰动）")
    lines.append("")
    lines.append(f"扰动幅度 δ={ds.sensitivity['delta']}；"
                 f"基线评分={ds.sensitivity['baseline_score']}；"
                 f"分类={ds.sensitivity['baseline_verdict']}；"
                 f"翻转次数={ds.sensitivity['flip_count']}")
    lines.append("")
    lines.append(io.markdown_table(
        ["维度", "方向", "扰动权重", "重归一权重", "复算评分", "复算分类", "翻转"],
        [[r["dimension"], r["direction"], r["perturbed_weight"],
          r["renormalized_weight"], r["recomputed_score"],
          r["perturbed_verdict"], "是" if r["flip"] else "否"]
         for r in ds.sensitivity["records"]],
    ))
    lines.append("")
    lines.append("## 7. 验收标准（程序化复核用）")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec.acceptance}")
    lines.append("")
    lines.append("## 8. 口径说明")
    lines.append("")
    lines.append("- 评分为阈值映射出的中性分类，不等于对课题可行性的最终判断。")
    lines.append("- 合规清单状态仅区分已录证据与待补，伦理审批属于人工环节。")
    lines.append("- 资源求解只给出给定容量下的可复算任务组合，不代表资源已落实。")
    lines.append("- 自检（selftest）模式产物携带 SYNTHETIC 声明，不是科研结论。")
    lines.append("")
    return "\n".join(lines)


def render_html(ds: FeasibilityDataset) -> str:
    """把四维评分与风险表渲染为合法 HTML。"""
    def esc(value: Any) -> str:
        return html.escape(str(value), quote=True)

    parts: list[str] = []
    parts.append("<!DOCTYPE html>")
    parts.append("<html lang=\"zh\"><head><meta charset=\"utf-8\">")
    parts.append("<title>008 可行性评估</title></head><body>")
    parts.append("<h1>008 四维可行性评估</h1>")
    parts.append(f"<p>数据来源：{esc(ds.data_origin)}</p>")
    parts.append(f"<p>总体评分：{esc(ds.overall_score)}；"
                 f"分类：{esc(ds.overall_verdict)}</p>")
    parts.append("<h2>四维评分</h2>")
    parts.append("<table border=\"1\"><thead><tr>")
    for header in ["维度", "权重", "得分", "分类"]:
        parts.append(f"<th>{esc(header)}</th>")
    parts.append("</tr></thead><tbody>")
    for dim in ds.dimension_scores:
        parts.append("<tr>")
        for cell in [dim.dimension, dim.weight, dim.weighted_score, dim.verdict]:
            parts.append(f"<td>{esc(cell)}</td>")
        parts.append("</tr>")
    parts.append("</tbody></table>")
    parts.append("<h2>风险登记</h2>")
    parts.append("<table border=\"1\"><thead><tr>")
    for header in ["风险", "维度", "可能性", "影响", "乘积", "等级"]:
        parts.append(f"<th>{esc(header)}</th>")
    parts.append("</tr></thead><tbody>")
    for risk in ds.risks:
        parts.append("<tr>")
        for cell in [risk.risk_id, risk.dimension, risk.likelihood,
                     risk.impact, risk.score, risk.level]:
            parts.append(f"<td>{esc(cell)}</td>")
        parts.append("</tr>")
    parts.append("</tbody></table>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def render_risk_matrix_payload(ds: FeasibilityDataset) -> dict[str, Any]:
    return {
        "risk_matrix": dict(ds.risk_matrix),
        "risk_concentration": risk_concentration(ds.risks),
        "levels": list(RISK_LEVELS),
    }


def render_ethics_payload(ds: FeasibilityDataset) -> dict[str, Any]:
    return {
        "ethics_flags": dict(ds.ethics_flags),
        "triggers": [t.to_dict() for t in ds.ethics_triggers],
        "checklist": [c.to_dict() for c in ds.compliance_items],
        "summary": compliance_summary(ds.ethics_triggers, ds.compliance_items),
        "statement": "合规清单只记录证据与待补状态，不代表伦理审批已通过。",
    }


def render_alternatives_payload(ds: FeasibilityDataset) -> dict[str, Any]:
    return {
        "alternatives": [a.to_dict() for a in ds.alternatives],
        "closures": [c.to_dict() for c in ds.closures],
        "all_high_risk_closed": all(c.closed for c in ds.closures),
    }


def render_resources_payload(ds: FeasibilityDataset) -> dict[str, Any]:
    return {
        "capacities": dict(ds.capacities),
        "tasks": [t.to_dict() for t in ds.resource_tasks],
        "exact_solution": ds.exact_solution.to_dict(),
        "greedy_solution": ds.greedy_solution.to_dict(),
        "upper_bound": fractional_knapsack_bound(ds.resource_tasks, ds.capacities),
        "exact_verified": verify_feasibility(
            ds.exact_solution.selected_ids, ds.resource_tasks, ds.capacities),
    }


def render_sensitivity_payload(ds: FeasibilityDataset) -> dict[str, Any]:
    return dict(ds.sensitivity)


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


def render_verification_payload(ds: FeasibilityDataset,
                                written: Sequence[Path]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "main_artifact": ARTIFACT_PRIMARY,
        "artifact_count": len(written),
        "artifact_names": [p.name for p in written],
        "artifact_sha256": [io.sha256_file(p) for p in written],
        "data_origin": ds.data_origin,
        "notice": ds.notice,
        "statement": "评分为可复算加权结果，合规清单不代表审批通过，"
                     "资源求解不代表资源已落实。",
    }


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if (tolerance > 0 and isinstance(actual, (int, float))
            and isinstance(expected, (int, float))
            and not isinstance(actual, bool) and not isinstance(expected, bool)):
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


def _mini_config() -> dict[str, Any]:
    return {
        "score_thresholds": dict(DEFAULT_SCORE_THRESHOLDS),
        "risk_thresholds": dict(DEFAULT_RISK_THRESHOLDS),
        "sensitivity_delta": DEFAULT_SENSITIVITY_DELTA,
        "max_exact_items": DEFAULT_MAX_EXACT_ITEMS,
        "weight_tolerance": DEFAULT_WEIGHT_TOLERANCE,
    }


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例，含已知参考值断言与 JSON 往返一致断言。"""
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_PRIMARY))
    cases.append(_case("project_root_contains_module",
                       spec_of(STEP_NUM).module_file.is_relative_to(PROJECT_ROOT), True))

    # 文本规范化
    cases.append(_case("normalize_key_basic", normalize_key("GPU Hours!"),
                       "gpu_hours"))
    cases.append(_case("normalize_whitespace_folds",
                       normalize_whitespace("  a \t b  "), "a b"))
    cases.append(_case("fold_unicode_fullwidth", fold_unicode("ＡＢＣ"), "ABC"))
    cases.append(_case("jaccard_disjoint", jaccard([1, 2], [3, 4]), 0.0))
    cases.append(_case("jaccard_identical", jaccard(["a", "b"], ["a", "b"]), 1.0))
    cases.append(_case("token_jaccard_same",
                       token_jaccard("数据 算力", "数据 算力"), 1.0))

    # 数值工具与归一化：已知参考值
    cases.append(_case("clamp_upper", clamp(1.5, 0.0, 1.0), 1.0))
    cases.append(_case("clamp_lower", clamp(-0.3, 0.0, 1.0), 0.0))
    cases.append(_case("clamp_middle", clamp(0.42, 0.0, 1.0), 0.42,
                       tolerance=1e-12))
    cases.append(_case("safe_div_zero", safe_div(5.0, 0.0, 9.0), 9.0))
    cases.append(_case("safe_div_normal", safe_div(10.0, 4.0), 2.5))
    cases.append(_case("bench_high_half", normalize_benchmark(50, 100, True),
                       0.5))
    cases.append(_case("bench_high_cap", normalize_benchmark(150, 100, True),
                       1.0))
    cases.append(_case("bench_low_half", normalize_benchmark(0.10, 0.05, False),
                       0.5))
    cases.append(_case("bench_low_zero", normalize_benchmark(0.0, 0.05, False),
                       1.0))
    cases.append(_case("bench_bad_benchmark",
                       _expect_raises(lambda: normalize_benchmark(1, 0, True),
                                      NumericDomainError), True))
    cases.append(_case("piecewise_mid",
                       normalize_piecewise(45, [0, 30, 60, 100],
                                           [0.2, 0.5, 0.8, 1.0]), 0.65,
                       tolerance=1e-9))
    cases.append(_case("piecewise_left_clamp",
                       normalize_piecewise(-5, [0, 30, 60, 100],
                                           [0.2, 0.5, 0.8, 1.0]), 0.2))
    cases.append(_case("piecewise_right_clamp",
                       normalize_piecewise(120, [0, 30, 60, 100],
                                           [0.2, 0.5, 0.8, 1.0]), 1.0))
    cases.append(_case("piecewise_bad_breakpoints",
                       _expect_raises(lambda: normalize_piecewise(
                           5, [0, 0, 10], [0.1, 0.5, 0.9]),
                           NumericDomainError), True))
    cases.append(_case("logistic_midpoint", logistic_score(0.5, 0.5, 4.0),
                       0.5, tolerance=1e-12))
    cases.append(_case("logistic_high", logistic_score(1.5, 0.5, 4.0),
                       0.9820137900379085, tolerance=1e-9))
    cases.append(_case("weighted_mean_basic",
                       weighted_mean([(1.0, 0.2), (2.0, 0.8)]), 1.8,
                       tolerance=1e-9))
    cases.append(_case("weighted_mean_normalizes",
                       weighted_mean([(1.0, 1.0), (3.0, 3.0)]), 2.5,
                       tolerance=1e-9))
    cases.append(_case("weighted_geometric_mean",
                       weighted_geometric_mean([(1.0, 0.5), (4.0, 0.5)]), 2.0,
                       tolerance=1e-9))
    cases.append(_case("validate_weights_ok",
                       validate_weights([0.3, 0.25, 0.2, 0.25]), True))
    cases.append(_case("validate_weights_bad",
                       validate_weights([0.5, 0.6]), False))
    cases.append(_case("validate_weights_negative",
                       validate_weights([1.2, -0.2]), False))
    cases.append(_case("classify_feasibility_high",
                       classify_feasibility(0.8, DEFAULT_SCORE_THRESHOLDS),
                       "above_high_reference"))
    cases.append(_case("classify_feasibility_mid",
                       classify_feasibility(0.6, DEFAULT_SCORE_THRESHOLDS),
                       "between_references"))
    cases.append(_case("classify_feasibility_low",
                       classify_feasibility(0.4, DEFAULT_SCORE_THRESHOLDS),
                       "below_medium_reference"))

    # 风险矩阵
    cases.append(_case("risk_score_basic", risk_score(3, 4), 12))
    cases.append(_case("risk_score_domain",
                       _expect_raises(lambda: risk_score(6, 2),
                                      NumericDomainError), True))
    cases.append(_case("risk_level_low",
                       classify_risk_level(4, DEFAULT_RISK_THRESHOLDS), "low"))
    cases.append(_case("risk_level_medium",
                       classify_risk_level(8, DEFAULT_RISK_THRESHOLDS), "medium"))
    cases.append(_case("risk_level_high",
                       classify_risk_level(12, DEFAULT_RISK_THRESHOLDS), "high"))
    cases.append(_case("risk_level_critical",
                       classify_risk_level(16, DEFAULT_RISK_THRESHOLDS),
                       "critical"))
    cases.append(_case("gini_uniform", gini([1, 1, 1, 1]), 0.0))
    cases.append(_case("gini_concentrated", gini([0, 0, 0, 4]), 0.75,
                       tolerance=1e-9))
    demo_risks = [
        RiskItem(risk_id="R1", dimension="data", likelihood=2, impact=2,
                 score=4, level="low"),
        RiskItem(risk_id="R2", dimension="time", likelihood=5, impact=5,
                 score=25, level="critical"),
    ]
    matrix = build_risk_matrix(demo_risks)
    cases.append(_case("matrix_cell_count", matrix["cell_count"], 25))
    cases.append(_case("matrix_total", matrix["total_risks"], 2))
    cases.append(_case("matrix_cell_sum",
                       sum(c["count"] for c in matrix["cells"]), 2))
    cases.append(_case("matrix_max_product", matrix["max_product"], 25))
    cases.append(_case("apply_mitigation_residual",
                       apply_mitigation(4, 4, 0.6, 0.5), (2, 2, 4)))

    # 伦理规则引擎
    demo_flags = {"involves_human_subjects": True, "involves_animals": False,
                  "sensitive_personal_data": True, "privacy_sensitive": True}
    fired = evaluate_ethics_triggers(demo_flags)
    fired_ids = [t.trigger_id for t in fired if t.fired]
    cases.append(_case("ethics_fired_ids", fired_ids,
                       ["E01", "E03", "E09"]))
    cases.append(_case("ethics_fired_count", len(fired_ids), 3))
    cases.append(_case("ethics_no_false_animal",
                       any(t.trigger_id == "E02" and t.fired for t in fired),
                       False))
    demo_items = build_compliance_checklist(fired, {"C01-IRB": "irb/1"})
    cases.append(_case("checklist_count_matches_fired",
                       len(demo_items),
                       sum(len(t.checklist_spec) for t in fired if t.fired)))
    cases.append(_case("checklist_status_domain",
                       all(c.status in COMPLIANCE_STATUSES for c in demo_items),
                       True))
    cases.append(_case("checklist_recorded_one",
                       sum(1 for c in demo_items
                           if c.status == "evidence_recorded"), 1))

    # 资源求解
    demo_tasks = [
        ResourceTask(task_id="A", label="A", value=10.0,
                     consumption={"r": 5.0}),
        ResourceTask(task_id="B", label="B", value=6.0,
                     consumption={"r": 5.0}),
    ]
    demo_caps = {"r": 5.0}
    bound = fractional_knapsack_bound(demo_tasks, demo_caps)
    cases.append(_case("fractional_bound_single", bound, 10.0))
    exact = exact_resource_solver(demo_tasks, demo_caps, bound)
    cases.append(_case("exact_value_single", exact.total_value, 10.0))
    cases.append(_case("exact_selected_single", exact.selected_ids, ["A"]))
    greedy = greedy_resource_allocation(demo_tasks, demo_caps, bound)
    cases.append(_case("greedy_le_exact", greedy.total_value <= exact.total_value,
                       True))
    cases.append(_case("verify_feasible_true",
                       verify_feasibility(["A"], demo_tasks, demo_caps), True))
    cases.append(_case("verify_feasible_false",
                       verify_feasibility(["A", "B"], demo_tasks, demo_caps),
                       False))
    cases.append(_case("exact_ge_greedy_multi",
                       _multi_exact_ge_greedy(), True))

    # dataclass 往返
    ind = Indicator(key="k", label="K", raw_value=5.0, benchmark=10.0,
                    method="benchmark", weight=0.5, normalized=0.5)
    dim = DimensionScore(dimension="data", weight=0.3, indicators=[ind],
                         weighted_score=0.5, verdict="between_references")
    cases.append(_case("indicator_roundtrip",
                       Indicator.from_dict(ind.to_dict()).to_dict(), ind.to_dict()))
    cases.append(_case("dimension_roundtrip",
                       DimensionScore.from_dict(dim.to_dict()).to_dict(),
                       dim.to_dict()))
    cases.append(_case("risk_roundtrip",
                       RiskItem.from_dict(demo_risks[0].to_dict()).to_dict(),
                       demo_risks[0].to_dict()))
    alt = Alternative(alternative_id="AL1", risk_id="R2", description="d",
                      likelihood_reduction=0.5, impact_reduction=0.5,
                      residual_likelihood=2, residual_impact=2,
                      residual_score=4, closes=True, note="n")
    cases.append(_case("alternative_roundtrip",
                       Alternative.from_dict(alt.to_dict()).to_dict(),
                       alt.to_dict()))
    trig = fired[0]
    cases.append(_case("trigger_roundtrip",
                       EthicsTrigger.from_dict(trig.to_dict()).to_dict(),
                       trig.to_dict()))
    cases.append(_case("compliance_roundtrip",
                       ComplianceItem.from_dict(demo_items[0].to_dict()).to_dict(),
                       demo_items[0].to_dict()))
    cases.append(_case("task_roundtrip",
                       ResourceTask.from_dict(demo_tasks[0].to_dict()).to_dict(),
                       demo_tasks[0].to_dict()))
    cases.append(_case("solution_roundtrip",
                       ResourceSolution.from_dict(exact.to_dict()).to_dict(),
                       exact.to_dict()))
    closure = evaluate_closure(demo_risks[1], [alt], DEFAULT_RISK_THRESHOLDS)
    cases.append(_case("closure_roundtrip",
                       ClosureRecord.from_dict(closure.to_dict()).to_dict(),
                       closure.to_dict()))
    cases.append(_case("closure_closes_high_risk", closure.closed, True))

    # 端到端构建（纯函数，内存输入）
    config = _mini_config()
    config["score_thresholds"] = dict(DEFAULT_SCORE_THRESHOLDS)
    config["risk_thresholds"] = dict(DEFAULT_RISK_THRESHOLDS)
    e2e_raw = {
        "project_title": "端到端自检",
        "dimensions": {
            "data": {"weight": 0.4, "indicators": [
                {"key": "a", "raw_value": 5, "benchmark": 10,
                 "higher_is_better": True, "method": "benchmark", "weight": 1.0}]},
            "compute": {"weight": 0.3, "indicators": [
                {"key": "b", "raw_value": 8, "benchmark": 10,
                 "higher_is_better": True, "method": "benchmark", "weight": 1.0}]},
            "time": {"weight": 0.2, "indicators": [
                {"key": "c", "raw_value": 5, "benchmark": 10,
                 "higher_is_better": True, "method": "benchmark", "weight": 1.0}]},
            "ethics": {"weight": 0.1, "indicators": [
                {"key": "d", "raw_value": 5, "benchmark": 10,
                 "higher_is_better": True, "method": "benchmark", "weight": 1.0}]},
        },
        "risks": [
            {"risk_id": "RK1", "description": "r1", "dimension": "data",
             "likelihood": 4, "impact": 4, "alternative_ids": ["AL1"]},
        ],
        "alternatives": [
            {"alternative_id": "AL1", "risk_id": "RK1", "description": "a1",
             "likelihood_reduction": 0.6, "impact_reduction": 0.5},
        ],
        "ethics_flags": {"involves_human_subjects": True},
        "compliance_evidence": {"C01-IRB": "irb/e2e"},
        "resources": {
            "capacities": {"r": 5.0},
            "tasks": [
                {"task_id": "A", "label": "A", "value": 10,
                 "consumption": {"r": 5.0}},
                {"task_id": "B", "label": "B", "value": 6,
                 "consumption": {"r": 5.0}},
            ],
        },
    }
    e2e = build_dataset(e2e_raw, config, "SYNTHETIC_SELFTEST", SELFTEST_NOTICE)
    cases.append(_case("e2e_dimension_count", len(e2e.dimension_scores), 4))
    cases.append(_case("e2e_overall_in_range",
                       0.0 <= e2e.overall_score <= 1.0, True))
    cases.append(_case("e2e_weighted_recompute",
                       recompute_from_normalized(e2e)[1], e2e.overall_score))
    cases.append(_case("e2e_high_risk_closed",
                       all(c.closed for c in e2e.closures), True))
    cases.append(_case("e2e_trigger_fired", any(t.fired for t in e2e.ethics_triggers),
                       True))
    cases.append(_case("e2e_checklist_nonempty", len(e2e.compliance_items) > 0,
                       True))
    cases.append(_case("e2e_exact_feasible", e2e.exact_solution.feasible, True))
    cases.append(_case("e2e_exact_le_bound",
                       e2e.exact_solution.total_value
                       <= e2e.exact_solution.upper_bound + 1e-6, True))
    cases.append(_case("e2e_sensitivity_records",
                       e2e.sensitivity["record_count"], 8))
    cases.append(_case("e2e_dataset_roundtrip",
                       FeasibilityDataset.from_dict(e2e.to_dict()).to_dict(),
                       e2e.to_dict()))
    return cases


def _multi_exact_ge_greedy() -> bool:
    """多约束情形下精确解不小于贪心解的性质检查（自测专用内存实例）。"""
    tasks = [
        ResourceTask(task_id="T1", value=9.0,
                     consumption={"a": 4.0, "b": 3.0}),
        ResourceTask(task_id="T2", value=8.0,
                     consumption={"a": 3.0, "b": 4.0}),
        ResourceTask(task_id="T3", value=7.0,
                     consumption={"a": 2.0, "b": 2.0}),
        ResourceTask(task_id="T4", value=6.0,
                     consumption={"a": 5.0, "b": 1.0}),
    ]
    caps = {"a": 9.0, "b": 8.0}
    bound = fractional_knapsack_bound(tasks, caps)
    exact = exact_resource_solver(tasks, caps, bound)
    greedy = greedy_resource_allocation(tasks, caps, bound)
    return exact.total_value >= greedy.total_value


# ---------------------------------------------------------------------------
# 13. 步骤类
# ---------------------------------------------------------------------------


class Step008(Step):
    """008 feasibility_assessment：四维评分、风险矩阵、伦理清单、资源求解。"""

    SPEC_NUM = 8
    requires_human = False
    description = ("评估数据/算力/时间/伦理四维可行性，生成可复算加权评分、"
                   "风险矩阵、伦理合规清单、替代路径闭环与资源约束求解")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.ds: FeasibilityDataset | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.written: list[Path] = []
        self.upstream_probe: dict[str, bool] = {}

    def _probe_upstreams(self) -> dict[str, bool]:
        """可选读取 006/007 产物以纳入数据血缘；缺失不视为失败。"""
        probe: dict[str, bool] = {}
        for num in (6, 7):
            view = self.ctx.upstream(num, optional=True)
            probe[f"step{num:03d}_present"] = view is not None
        return probe

    def _load(self) -> None:
        self.ds = load_payload(self.ctx, self.config)

    def _write(self) -> list[Path]:
        assert self.ds is not None
        ds = self.ds
        store = self.store
        self.selftest_results = self_test()
        if any(not c["passed"] for c in self.selftest_results):
            raise SelfTestFailure(
                "内嵌自测未全部通过，拒绝产出 008 可行性文件："
                + ", ".join(c["name"] for c in self.selftest_results
                            if not c["passed"])
            )
        written: list[Path] = []
        written.append(store.write_json(ARTIFACT_JSON,
                                        render_structured_payload(ds)))
        written.append(store.write_csv(ARTIFACT_SCORES_CSV,
                                       render_score_rows(ds),
                                       fieldnames=SCORE_CSV_FIELDS))
        written.append(store.write_csv(ARTIFACT_RISKS_CSV,
                                       render_risk_rows(ds),
                                       fieldnames=RISK_CSV_FIELDS))
        written.append(store.write_jsonl(ARTIFACT_JSONL,
                                         render_jsonl_records(ds)))
        written.append(store.write_text(ARTIFACT_HTML, render_html(ds)))
        written.append(store.write_json(ARTIFACT_RISK_MATRIX,
                                        render_risk_matrix_payload(ds)))
        written.append(store.write_json(ARTIFACT_ETHICS,
                                        render_ethics_payload(ds)))
        written.append(store.write_json(ARTIFACT_ALTERNATIVES,
                                        render_alternatives_payload(ds)))
        written.append(store.write_json(ARTIFACT_RESOURCES,
                                        render_resources_payload(ds)))
        written.append(store.write_json(ARTIFACT_SENSITIVITY,
                                        render_sensitivity_payload(ds)))
        written.append(store.write_json(ARTIFACT_SELFTEST,
                                        render_self_test_payload(
                                            self.selftest_results)))
        main_report = render_markdown(ds)
        written.append(store.write_text(ARTIFACT_PRIMARY, main_report))
        written.append(store.write_json(ARTIFACT_VERIFICATION,
                                        render_verification_payload(ds, written)))
        self.written = written
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self.upstream_probe = self._probe_upstreams()
        self._load()
        written = self._write()
        assert self.ds is not None
        summary = dict(self.ds.summary)
        return self.ctx.result(
            artifacts=written,
            metrics={
                **summary,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.ds.data_origin,
                "upstream_probe": dict(self.upstream_probe),
            },
            note=("四维评分、风险等级、合规清单、资源组合均由输入数值计算得到；"
                  "程序不代写可行性结论，不代替伦理审批，不声称资源已落实"),
        )

    def _checks(self) -> list[Check]:
        """≥10 条基于产物内容/真实计算结果的验收断言。"""
        ds = self.ds
        checks: list[Check] = []
        if ds is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        payload = self.store.read_json(ARTIFACT_JSON)
        dataset_payload = payload.get("dataset", {})
        md_text = self.store.read_text(ARTIFACT_PRIMARY)
        json_text = self.store.read_text(ARTIFACT_JSON)
        checks.append(Check(
            "primary_artifact_name_matches_spec",
            spec_of(STEP_NUM).artifact_rel == ARTIFACT_PRIMARY,
            f"主产物名 {ARTIFACT_PRIMARY} 与规格一致", ARTIFACT_PRIMARY))
        checks.append(Check(
            "primary_artifact_nonempty_markdown",
            bool(md_text.strip()) and md_text.startswith("# 008")
            and "## 1." in md_text and "## 4." in md_text,
            "主 Markdown 存在且含四维/风险/合规章节", ARTIFACT_PRIMARY))
        checks.append(Check(
            "four_dimensions_scored",
            len(ds.dimension_scores) == len(DIMENSIONS)
            and {d.dimension for d in ds.dimension_scores} == set(DIMENSIONS)
            and all(0.0 <= d.weighted_score <= 1.0 for d in ds.dimension_scores),
            f"四维得分 {[(d.dimension, d.weighted_score) for d in ds.dimension_scores]}",
            ARTIFACT_JSON))
        checks.append(Check(
            "weights_sum_to_one",
            validate_weights([d.weight for d in ds.dimension_scores],
                             self.config["weight_tolerance"])
            and all(validate_weights([i.weight for i in d.indicators],
                                     self.config["weight_tolerance"])
                    for d in ds.dimension_scores),
            "维度权重与各维指标权重均和为 1", ARTIFACT_JSON))
        recomputed_dims, recomputed_overall = recompute_from_normalized(ds)
        checks.append(Check(
            "weighted_score_recomputable",
            recomputed_dims == [d.weighted_score for d in ds.dimension_scores]
            and abs(recomputed_overall - ds.overall_score) < 1e-9,
            f"复算总体 {recomputed_overall} 与存储 {ds.overall_score} 一致",
            ARTIFACT_JSON))
        checks.append(Check(
            "indicator_normalization_recomputable",
            all(abs(round(normalize_indicator(i), 6) - i.normalized) < 1e-9
                for d in ds.dimension_scores for i in d.indicators),
            "每个指标归一化值可由原始值复算", ARTIFACT_SCORES_CSV))
        checks.append(Check(
            "risk_matrix_recomputable",
            all(r.score == risk_score(r.likelihood, r.impact)
                and r.level == classify_risk_level(
                    r.score, self.ds.config["risk_thresholds"])
                for r in ds.risks)
            and sum(c["count"] for c in ds.risk_matrix["cells"])
            == len(ds.risks),
            f"风险分与等级可复算，矩阵单元合计 {len(ds.risks)}",
            ARTIFACT_RISK_MATRIX))
        high_risks = [r for r in ds.risks if r.level in HIGH_RISK_LEVELS]
        checks.append(Check(
            "high_risk_have_alternatives",
            all(bool(r.alternative_ids) for r in high_risks),
            f"高风险/临界风险 {len(high_risks)} 项均绑定替代路径",
            ARTIFACT_ALTERNATIVES))
        checks.append(Check(
            "alternative_closure_verified",
            all(c.closed for c in ds.closures)
            and {c.risk_id for c in ds.closures}
            == {r.risk_id for r in high_risks},
            f"高风险闭环 {sum(1 for c in ds.closures if c.closed)}"
            f"/{len(ds.closures)}", ARTIFACT_ALTERNATIVES))
        fired = [t for t in ds.ethics_triggers if t.fired]
        checks.append(Check(
            "ethics_triggers_fired_when_flagged",
            bool(fired) and all(
                bool(t.matched_flags)
                and any(bool(ds.ethics_flags.get(f, False)) for f in t.any_flags)
                for t in fired),
            f"命中触发器 {[t.trigger_id for t in fired]}", ARTIFACT_ETHICS))
        spec_items = {s["item_id"] for t in fired for s in t.checklist_spec}
        generated = {c.item_id for c in ds.compliance_items}
        checks.append(Check(
            "compliance_checklist_bound_to_triggers",
            bool(ds.compliance_items)
            and spec_items.issubset(generated)
            and all(c.trigger_id in {t.trigger_id for t in fired}
                    for c in ds.compliance_items),
            f"合规清单 {len(ds.compliance_items)} 条覆盖 "
            f"{len(spec_items)} 个规格条目", ARTIFACT_ETHICS))
        checks.append(Check(
            "compliance_status_honest",
            all(c.status in COMPLIANCE_STATUSES for c in ds.compliance_items)
            and all(not c.mandatory or c.evidence_ref
                    or c.status == "pending" for c in ds.compliance_items),
            "清单状态仅含已录证据/待补，未声称审批通过", ARTIFACT_ETHICS))
        checks.append(Check(
            "resource_solution_feasible",
            ds.exact_solution.feasible
            and verify_feasibility(ds.exact_solution.selected_ids,
                                  ds.resource_tasks, ds.capacities),
            "精确解通过独立可行性复核", ARTIFACT_RESOURCES))
        checks.append(Check(
            "resource_solution_value_le_upper_bound",
            ds.exact_solution.total_value
            <= ds.exact_solution.upper_bound + 1e-6,
            f"精确值 {ds.exact_solution.total_value} <= "
            f"上界 {ds.exact_solution.upper_bound}", ARTIFACT_RESOURCES))
        checks.append(Check(
            "exact_at_least_greedy",
            ds.exact_solution.total_value >= ds.greedy_solution.total_value - 1e-6,
            f"精确 {ds.exact_solution.total_value} >= "
            f"贪心 {ds.greedy_solution.total_value}", ARTIFACT_RESOURCES))
        checks.append(Check(
            "self_test_all_passed",
            len(self.selftest_results) >= 40
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 "
            f"{sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))
        checks.append(Check(
            "csv_row_counts_match",
            len(io.read_csv(self.store.resolve(ARTIFACT_SCORES_CSV)))
            == len(ds.dimension_scores) + 1
            and len(io.read_csv(self.store.resolve(ARTIFACT_RISKS_CSV)))
            == len(ds.risks),
            f"评分 CSV {len(ds.dimension_scores) + 1} 行，"
            f"风险 CSV {len(ds.risks)} 行", ARTIFACT_SCORES_CSV))
        checks.append(Check(
            "markdown_contains_all_dimensions",
            all(DIMENSION_LABELS[d] in md_text for d in DIMENSIONS),
            "报告含全部四维名称", ARTIFACT_PRIMARY))
        checks.append(Check(
            "sensitivity_record_present_and_deterministic",
            ds.sensitivity["record_count"] == 2 * len(DIMENSIONS)
            and perturb_sensitivity(ds.dimension_scores,
                                    ds.config["sensitivity_delta"],
                                    ds.config["score_thresholds"])
            == ds.sensitivity,
            f"敏感性记录 {ds.sensitivity['record_count']} 条且可复算一致",
            ARTIFACT_SENSITIVITY))
        checks.append(Check(
            "structured_json_roundtrip",
            FeasibilityDataset.from_dict(dataset_payload).to_dict()
            == dataset_payload,
            "结构化 JSON 可完整往返", ARTIFACT_JSON))
        checks.append(Check(
            "data_origin_declared",
            bool(ds.data_origin) and ds.data_origin in json_text
            and ds.data_origin in md_text,
            f"产物声明数据来源 {ds.data_origin}", ARTIFACT_PRIMARY))
        checks.append(Check(
            "acceptance_criterion_restated",
            spec_of(STEP_NUM).acceptance[:10] in md_text
            and spec_of(STEP_NUM).acceptance[:10] in json_text,
            "主产物与结构化 JSON 回写原始验收标准", ARTIFACT_PRIMARY))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step008


# ---------------------------------------------------------------------------
# 14. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 008 feasibility_assessment：四维可行性评估")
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
