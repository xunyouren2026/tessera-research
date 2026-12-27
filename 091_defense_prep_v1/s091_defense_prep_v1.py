# -*- coding: utf-8 -*-
"""步骤 091/100 · defense_prep_v1：准备可能被问的问题及回答要点。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=91 记录，本模块不另写一套）：
    职责  : 准备可能被问的问题及回答要点
    输入  : 082 全文 + 局限性
    输出  : 预期问题库 + 回答要点
    产物  : outputs/091_qa_bank.md
    验收  : 每个弱点（未复算/矛盾/阴性/缺基线）至少一题；答不知道的预案成文
    关联  : H3（researchkit defense.simulate）

本模块把「答辩前要准备哪些问题、怎么答」变成**可复算的弱点覆盖计算**，
而不是写一篇漂亮话。核心计算链：

    1. **装载与结构化**（``parse_input``）：把研究者录入的稿件要点、方法学要点、
       弱点清单、候选问答解析为 8 类数据模型。弱点编号重复、问题编号重复、
       缺编号、缺问题正文一律抛错，不静默兜底造数据。
    2. **弱点覆盖矩阵**（``build_coverage_matrix``）：以弱点类型为分母，
       逐条弱点复算它被多少道问题命中；没有任何问题命中的弱点构成
       **覆盖差集**，差集非空即不合格。
    3. **类型分母与覆盖率**（``compute_type_denominators``）：按
       未复算 / 矛盾 / 阴性结果 / 缺基线 / 样本不足 / 过度推广 六类分母，
       计算每类的分母数、已覆盖数、未覆盖数与覆盖率；再按类型权重复算
       **加权覆盖指数**。
    4. **目标绑定**（``detect_orphan_questions`` / ``detect_dangling_refs``）：
       每道问题必须关联到具体弱点或方法学要点；既不指向弱点的孤立问题、
       指向不存在编号的悬空引用都记为缺口。
    5. **回答立场二分**（``classify_answer_kind``）：区分「有据可答」与
       「承认不知道」；显式立场优先，未显式声明时按回答要点中的回避信号
       推断（推断结果一律记录推断来源）。
    6. **预案完备度**（``validate_fallback_plan``）：承认不知道必须成文写出
       三要素预案（受限因素 / 替代证据 / 计划补做），缺任一要素记为缺口。
    7. **优先级复算**（``compute_priority`` / ``rank_questions``）：按弱点
       严重度权重与类型权重复算分数，降序给出优先答辩问题；同分按问题编号
       稳定排序，保证多次运行顺序一致。
    8. **上游交叉核对**（``read_upstream``）：可选读取 082 全文与 077 局限性
       产物（``ctx.upstream(..., optional=True)``），统计其条目数、章节数、
       字节摘要并与本步弱点数对照；上游缺失时如实记为不可用并写明原因，
       绝不伪造上游内容。

程序不做、也绝不伪装做的事：
    * 不代写学术结论、不编造实验数据、不替人答辩：回答要点与预案文本一律
      来自研究者录入的输入，程序只做结构化、覆盖计算与缺口检出。
    * 不把「有题」说成「答得好」：程序只核验题目是否覆盖弱点、预案是否成文，
      回答质量由答辩人本人评估。
    * 不伪造上游：082/077 产物缺失时如实标注不可用与原因，不据此推断内容。
    * 不把合成自检材料当研究证据：自检产物携带 SYNTHETIC 声明。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 091_defense_prep_v1/s091_defense_prep_v1.py --self-test
    python 091_defense_prep_v1/s091_defense_prep_v1.py --selftest
    python -m research_agent run 091 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（091_defense_prep_v1/），不是 Python 包。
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
    PLACEHOLDER_RE,
    Step,
    StepResult,
)
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、枚举集合与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 91
SLUG = "defense_prep_v1"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel            # 091_qa_bank.md
ARTIFACT_JSON = "091_qa_bank.json"                        # 结构化题库
ARTIFACT_COVERAGE_CSV = "091_weakness_coverage.csv"       # 弱点覆盖矩阵
ARTIFACT_PLANS_CSV = "091_fallback_plans.csv"            # 承认不知道的预案清单
ARTIFACT_SELFTEST = "091_self_test.json"                 # 内嵌自测记录
ARTIFACT_VERIFICATION = "091_verification.json"           # 核验记录

INPUT_NAME = "091_input"
UPSTREAM_DRAFT = 82          # 082 全文初稿（可选）
UPSTREAM_LIMITATIONS = 77    # 077 局限性章节（可选）

# ---- 弱点类型：六类，前四类是规格验收点名类型 ----
TYPE_UNCALCULATED = "uncalculated"
TYPE_CONTRADICTION = "contradiction"
TYPE_NEGATIVE = "negative"
TYPE_MISSING_BASELINE = "missing_baseline"
TYPE_INSUFFICIENT_SAMPLE = "insufficient_sample"
TYPE_OVERGENERALIZATION = "overgeneralization"
TYPE_OTHER = "other"

TYPE_ORDER: tuple[str, ...] = (
    TYPE_UNCALCULATED,
    TYPE_CONTRADICTION,
    TYPE_NEGATIVE,
    TYPE_MISSING_BASELINE,
    TYPE_INSUFFICIENT_SAMPLE,
    TYPE_OVERGENERALIZATION,
    TYPE_OTHER,
)

TYPE_LABELS: dict[str, str] = {
    TYPE_UNCALCULATED: "未复算",
    TYPE_CONTRADICTION: "矛盾",
    TYPE_NEGATIVE: "阴性结果",
    TYPE_MISSING_BASELINE: "缺基线",
    TYPE_INSUFFICIENT_SAMPLE: "样本不足",
    TYPE_OVERGENERALIZATION: "过度推广",
    TYPE_OTHER: "其他",
}

# 规格验收点名的四类：uncalculated / contradiction / negative / missing_baseline
MANDATORY_TYPES: tuple[str, ...] = (
    TYPE_UNCALCULATED,
    TYPE_CONTRADICTION,
    TYPE_NEGATIVE,
    TYPE_MISSING_BASELINE,
)

# 输入里可能出现的别名 -> 规范类型键
TYPE_ALIASES: dict[str, str] = {
    "未复算": TYPE_UNCALCULATED,
    "未重新计算": TYPE_UNCALCULATED,
    "未复核": TYPE_UNCALCULATED,
    "没有复算": TYPE_UNCALCULATED,
    "uncalculated": TYPE_UNCALCULATED,
    "not_recalculated": TYPE_UNCALCULATED,
    "no_recalculation": TYPE_UNCALCULATED,
    "矛盾": TYPE_CONTRADICTION,
    "结果矛盾": TYPE_CONTRADICTION,
    "不一致": TYPE_CONTRADICTION,
    "冲突": TYPE_CONTRADICTION,
    "contradiction": TYPE_CONTRADICTION,
    "inconsistent": TYPE_CONTRADICTION,
    "阴性结果": TYPE_NEGATIVE,
    "阴性": TYPE_NEGATIVE,
    "null_result": TYPE_NEGATIVE,
    "negative": TYPE_NEGATIVE,
    "negative_result": TYPE_NEGATIVE,
    "缺基线": TYPE_MISSING_BASELINE,
    "缺少基线": TYPE_MISSING_BASELINE,
    "无基线": TYPE_MISSING_BASELINE,
    "缺对照": TYPE_MISSING_BASELINE,
    "missing_baseline": TYPE_MISSING_BASELINE,
    "no_baseline": TYPE_MISSING_BASELINE,
    "样本不足": TYPE_INSUFFICIENT_SAMPLE,
    "样本量不足": TYPE_INSUFFICIENT_SAMPLE,
    "小样本": TYPE_INSUFFICIENT_SAMPLE,
    "insufficient_sample": TYPE_INSUFFICIENT_SAMPLE,
    "small_sample": TYPE_INSUFFICIENT_SAMPLE,
    "过度推广": TYPE_OVERGENERALIZATION,
    "外推过度": TYPE_OVERGENERALIZATION,
    "过度外推": TYPE_OVERGENERALIZATION,
    "overgeneralization": TYPE_OVERGENERALIZATION,
    "overgeneralisation": TYPE_OVERGENERALIZATION,
}

# ---- 严重度 ----
SEV_CRITICAL = "critical"
SEV_HIGH = "high"
SEV_MEDIUM = "medium"
SEV_LOW = "low"
SEV_UNSPECIFIED = "unspecified"

SEVERITY_ORDER: tuple[str, ...] = (
    SEV_CRITICAL,
    SEV_HIGH,
    SEV_MEDIUM,
    SEV_LOW,
    SEV_UNSPECIFIED,
)

SEVERITY_LABELS: dict[str, str] = {
    SEV_CRITICAL: "严重",
    SEV_HIGH: "高",
    SEV_MEDIUM: "中",
    SEV_LOW: "低",
    SEV_UNSPECIFIED: "未标注",
}

SEVERITY_ALIASES: dict[str, str] = {
    "严重": SEV_CRITICAL,
    "极高": SEV_CRITICAL,
    "致命": SEV_CRITICAL,
    "critical": SEV_CRITICAL,
    "blocker": SEV_CRITICAL,
    "高": SEV_HIGH,
    "较高": SEV_HIGH,
    "high": SEV_HIGH,
    "中": SEV_MEDIUM,
    "中等": SEV_MEDIUM,
    "medium": SEV_MEDIUM,
    "低": SEV_LOW,
    "轻微": SEV_LOW,
    "low": SEV_LOW,
}

# 严重度权重：用于优先级分数复算（越大越优先答辩）
SEVERITY_WEIGHTS: dict[str, int] = {
    SEV_CRITICAL: 4,
    SEV_HIGH: 3,
    SEV_MEDIUM: 2,
    SEV_LOW: 1,
    SEV_UNSPECIFIED: 1,
}

# 类型权重：用于加权覆盖指数与优先级分数（仅是答辩准备策略，不是研究结论）
TYPE_WEIGHTS: dict[str, int] = {
    TYPE_UNCALCULATED: 3,
    TYPE_CONTRADICTION: 2,
    TYPE_NEGATIVE: 2,
    TYPE_MISSING_BASELINE: 3,
    TYPE_INSUFFICIENT_SAMPLE: 2,
    TYPE_OVERGENERALIZATION: 2,
    TYPE_OTHER: 1,
}

# ---- 回答立场 ----
ANSWER_EVIDENCE = "evidence_based"      # 有据可答
ANSWER_ADMIT = "admit_unknown"          # 承认不知道

ANSWER_KIND_LABELS: dict[str, str] = {
    ANSWER_EVIDENCE: "有据可答",
    ANSWER_ADMIT: "承认不知道",
}

ANSWER_KIND_ALIASES: dict[str, str] = {
    "有据可答": ANSWER_EVIDENCE,
    "有据": ANSWER_EVIDENCE,
    "可答": ANSWER_EVIDENCE,
    "基于证据": ANSWER_EVIDENCE,
    "evidence": ANSWER_EVIDENCE,
    "evidence_based": ANSWER_EVIDENCE,
    "承认不知道": ANSWER_ADMIT,
    "承认未知": ANSWER_ADMIT,
    "不知道": ANSWER_ADMIT,
    "答不上": ANSWER_ADMIT,
    "admit_unknown": ANSWER_ADMIT,
    "unknown": ANSWER_ADMIT,
}

# 回答要点中出现这些信号时，未显式声明立场的问题判为「承认不知道」。
ADMISSION_MARKERS: tuple[str, ...] = (
    "无法回答",
    "未能回答",
    "无法确认",
    "尚未回答",
    "尚未给出",
    "暂时不知道",
    "无法给出",
    "没有回答",
    "答不上来",
    "无法作答",
)

# ---- 预案三要素 ----
PLAN_LIMITS = "limitation"
PLAN_ALTERNATIVE = "alternative_evidence"
PLAN_ACTION = "planned_action"
PLAN_PARTS: tuple[str, ...] = (PLAN_LIMITS, PLAN_ALTERNATIVE, PLAN_ACTION)

PLAN_PART_LABELS: dict[str, str] = {
    PLAN_LIMITS: "受限因素",
    PLAN_ALTERNATIVE: "替代证据",
    PLAN_ACTION: "计划补做",
}

PLAN_PART_ALIASES: dict[str, str] = {
    "limitation": PLAN_LIMITS,
    "limitation_scope": PLAN_LIMITS,
    "受限因素": PLAN_LIMITS,
    "限制": PLAN_LIMITS,
    "alternative_evidence": PLAN_ALTERNATIVE,
    "alternative": PLAN_ALTERNATIVE,
    "替代证据": PLAN_ALTERNATIVE,
    "plan": PLAN_ACTION,
    "planned_action": PLAN_ACTION,
    "follow_up": PLAN_ACTION,
    "计划补做": PLAN_ACTION,
    "后续计划": PLAN_ACTION,
}

# ---- 稿件要点的类别 ----
POINT_KIND_ORDER: tuple[str, ...] = (
    "objective",
    "design",
    "analysis",
    "result",
    "limitation",
    "other",
)

POINT_KIND_LABELS: dict[str, str] = {
    "objective": "目标",
    "design": "设计",
    "analysis": "分析",
    "result": "结果",
    "limitation": "局限",
    "other": "其他",
}

# 重复/近重复问题的判定阈值（可被 ctx.config_value 覆盖）
NEAR_DUPLICATE_THRESHOLD = 0.92
NEAR_DUPLICATE_THRESHOLD_KEY = "defense_near_duplicate_threshold"

# 每个弱点至少要有的问题数（可被 ctx.config_value 覆盖）
MIN_QUESTIONS_PER_WEAKNESS = 1
MIN_QUESTIONS_PER_WEAKNESS_KEY = "defense_min_questions_per_weakness"

# 人工签署状态
SIGNOFF_PENDING = "pending"
SIGNOFF_CONFIRMED = "confirmed"
ALLOWED_SIGNOFF_STATUS = (SIGNOFF_PENDING, SIGNOFF_CONFIRMED)

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

# 产物中必须出现的机器可检索标记（ASCII，便于 grep）
HUMAN_REVIEW_TAG = "HUMAN-REVIEW-REQUIRED: ANSWER QUALITY IS ASSESSED BY THE CANDIDATE"
HUMAN_REVIEW_STATEMENT = (
    "本程序只核验「每个弱点是否被问到」与「承认不知道时预案是否成文」；"
    "回答本身的质量由答辩人本人评估，程序不代答、不代写结论。"
)
OFFLINE_UPSTREAM_TAG = (
    "UPSTREAM-AVAILABILITY-RECORDED: MISSING UPSTREAM IS REPORTED AS UNAVAILABLE, "
    "NEVER SUBSTITUTED"
)

WHITESPACE_RE = re.compile(r"\s+")
NON_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)
CJK_RE = re.compile(r"[\u3400-\u9fff]")
TOKEN_RE = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
LIMITATION_H2_RE = re.compile(r"(?m)^##\s+(\d+)\.\s*(.+?)\s*$")
LIMITATION_H3_RE = re.compile(r"(?m)^###\s+(\d+)\.(\d+)\s+(\S+)")
PDF_PAGE_MARK_RE = re.compile(rb"/Type\s*/Page(?![s])")

# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」「程序侧错误」
# ---------------------------------------------------------------------------


class DefenseSchemaError(ValueError):
    """091 输入材料的字段、类型或结构不符合 schema。"""


class WeaknessReferenceError(ValueError):
    """弱点编号、问题编号重复或缺失，导致无法建立唯一对应关系。"""


class QuestionStructureError(ValueError):
    """问题缺少正文、缺编号，或引用结构非法。"""


class PlanStructureError(ValueError):
    """承认不知道的预案结构非法（三要素无法解析）。"""


class CoverageComputationError(RuntimeError):
    """覆盖计算无法完成（程序侧问题）。"""


class UpstreamReadError(RuntimeError):
    """上游产物读取失败（不静默降级）。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 通用取值助手
# ---------------------------------------------------------------------------


def _as_text(value: Any) -> str:
    """把任意标量收敛为字符串；None 与布尔有专门处理。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _as_bool(value: Any, *, default: bool = False) -> bool:
    """把常见布尔写法收敛为 bool；无法判断时返回 default。"""
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = _as_text(value).strip().casefold()
    if text in {"true", "yes", "y", "1", "on"}:
        return True
    if text in {"false", "no", "n", "0", "off"}:
        return False
    return default


def _as_int(value: Any, default: int = 0) -> int:
    """把数值/数字串收敛为 int；失败时返回 default。"""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = _as_text(value).strip()
    if re.fullmatch(r"[+-]?\d+", text):
        return int(text)
    return default


def _as_float(value: Any, default: float = 0.0) -> float:
    """把数值/数字串收敛为 float；失败时返回 default。"""
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    text = _as_text(value).strip()
    try:
        return float(text)
    except ValueError:
        return default


def _as_mapping(value: Any) -> dict[str, Any]:
    """把输入收敛为 dict；非 Mapping 一律返回空 dict。"""
    if isinstance(value, Mapping):
        return {str(key): item for key, item in value.items()}
    return {}


def _as_sequence(value: Any) -> list[Any]:
    """把输入收敛为 list；非 list/tuple 一律返回空 list。"""
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def _as_text_list(value: Any) -> list[str]:
    """把字符串或序列收敛为字符串列表（去空白、去空串、去重保序）。"""
    if isinstance(value, str):
        parts = value.split("；")
        parts = value.split(",") if len(parts) == 1 else parts
    elif isinstance(value, (list, tuple)):
        parts = [_as_text(item) for item in value]
    else:
        parts = []
    out: list[str] = []
    for part in parts:
        text = part.strip()
        if text and text not in out:
            out.append(text)
    return out


def _round(value: float, digits: int = 4) -> float:
    """统一保留位数，避免浮点尾差影响复算比对。"""
    return round(float(value) + 0.0, digits)


def _relative_to_root(path: _Path) -> str:
    """把绝对路径折成相对项目根的展示路径。"""
    try:
        return str(Path(path).resolve().relative_to(PROJECT_ROOT)).replace("\\", "/")
    except (ValueError, OSError):
        return str(path).replace("\\", "/")


def _coverage_ratio(numerator: int, denominator: int) -> float:
    """覆盖率：分母为 0 时定义为 0.0（无可覆盖对象，不做 0/0）。"""
    if denominator <= 0:
        return 0.0
    return _round(numerator / denominator, 6)


# ---------------------------------------------------------------------------
# 3. 文本规范化、相似度与摘要内核
# ---------------------------------------------------------------------------


def normalize_space(value: Any) -> str:
    """折叠连续空白（含换行、制表）为单个空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", _as_text(value)).strip()


def fold_unicode(value: Any) -> str:
    """NFKC 兼容归一化，供标识符与文本比较使用。"""
    return unicodedata.normalize("NFKC", _as_text(value))


def normalize_key(value: Any) -> str:
    """比较键：NFKC → casefold → 只保留字母数字与 CJK 字符。

    用于「问题是否重复」「编号是否同义」这类比较，因此抹掉空格与标点。
    """
    text = fold_unicode(value).casefold()
    return "".join(ch for ch in text if ch.isalnum() or CJK_RE.match(ch))


def tokenize(value: Any) -> list[str]:
    """把文本切成词元（拉丁词 + 单个 CJK 字），保持出现顺序。"""
    return TOKEN_RE.findall(fold_unicode(value).casefold())


def token_jaccard(left: Any, right: Any) -> float:
    """词元集合的 Jaccard 相似度；并集为空时定义为 0.0。"""
    set_a, set_b = set(tokenize(left)), set(tokenize(right))
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def levenshtein(left: Any, right: Any) -> int:
    """经典编辑距离（滚动 DP 矩阵），用于问题近似度复算。"""
    a, b = _as_text(left), _as_text(right)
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
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            replace_cost = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def jaro_similarity(left: Any, right: Any) -> float:
    """Jaro 相似度（匹配窗口 + 转置计数）。"""
    a, b = _as_text(left), _as_text(right)
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    window = max(len(a), len(b)) // 2 - 1
    if window < 0:
        window = 0
    a_flags = [False] * len(a)
    b_flags = [False] * len(b)
    matches = 0
    for i, ch in enumerate(a):
        low = max(0, i - window)
        high = min(i + window + 1, len(b))
        for j in range(low, high):
            if b_flags[j] or b[j] != ch:
                continue
            a_flags[i] = True
            b_flags[j] = True
            matches += 1
            break
    if matches == 0:
        return 0.0
    sequence_a = [a[i] for i in range(len(a)) if a_flags[i]]
    sequence_b = [b[j] for j in range(len(b)) if b_flags[j]]
    transpositions = sum(1 for x, y in zip(sequence_a, sequence_b) if x != y) // 2
    return (
        matches / len(a)
        + matches / len(b)
        + (matches - transpositions) / matches
    ) / 3.0


def jaro_winkler(left: Any, right: Any, *, scale: float = 0.1,
                 max_prefix: int = 4) -> float:
    """Jaro-Winkler 相似度：对公共前缀加权，用于近重复问题判定。"""
    jaro = jaro_similarity(left, right)
    if jaro <= 0.0:
        return 0.0
    a, b = _as_text(left), _as_text(right)
    prefix = 0
    for x, y in zip(a, b):
        if x != y:
            break
        prefix += 1
        if prefix >= max_prefix:
            break
    return jaro + prefix * scale * (1.0 - jaro)


def sha256_text(value: Any) -> str:
    """文本的 SHA-256 十六进制摘要。"""
    return hashlib.sha256(_as_text(value).encode("utf-8")).hexdigest()


def canonical_json(obj: Any) -> str:
    """稳定序列化（排序键、无多余空白），用于指纹计算。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)


def sha256_obj(obj: Any) -> str:
    """对象规范化后的 SHA-256 摘要（键顺序无关）。"""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 4. 枚举归一化与权重
# ---------------------------------------------------------------------------


def normalize_type(value: Any) -> tuple[str, bool]:
    """把弱点类型收敛为规范键。返回 (规范键, 是否命中已知别名)。

    未命中的写法统一归入 ``other``；调用方负责把原始写法记入缺口清单，
    本函数自身不抛错，以便一份输入里的个别脏数据不会让整步阻塞。
    """
    text = normalize_space(value).casefold()
    if not text:
        return TYPE_OTHER, False
    if text in TYPE_ALIASES:
        return TYPE_ALIASES[text], True
    key = normalize_key(text)
    for alias, canonical in TYPE_ALIASES.items():
        if normalize_key(alias) == key:
            return canonical, True
    return TYPE_OTHER, False


def normalize_severity(value: Any) -> tuple[str, bool]:
    """把严重度收敛为规范键。返回 (规范键, 是否命中已知别名)。"""
    text = normalize_space(value).casefold()
    if not text:
        return SEV_UNSPECIFIED, False
    if text in SEVERITY_ALIASES:
        return SEVERITY_ALIASES[text], True
    key = normalize_key(text)
    for alias, canonical in SEVERITY_ALIASES.items():
        if normalize_key(alias) == key:
            return canonical, True
    return SEV_UNSPECIFIED, False


def normalize_answer_kind(value: Any) -> tuple[str, bool]:
    """把回答立场收敛为规范键。返回 (规范键, 是否显式声明)。"""
    text = normalize_space(value).casefold()
    if not text:
        return ANSWER_EVIDENCE, False
    if text in ANSWER_KIND_ALIASES:
        return ANSWER_KIND_ALIASES[text], True
    key = normalize_key(text)
    for alias, canonical in ANSWER_KIND_ALIASES.items():
        if normalize_key(alias) == key:
            return canonical, True
    return ANSWER_EVIDENCE, False


def severity_weight(severity: Any) -> int:
    """严重度 -> 权重（未标注按 1 计，并在缺口清单里单独提示）。"""
    key = _as_text(severity).strip().casefold()
    if key in SEVERITY_WEIGHTS:
        return SEVERITY_WEIGHTS[key]
    return SEVERITY_WEIGHTS[SEV_UNSPECIFIED]


def type_weight(weakness_type: Any) -> int:
    """类型 -> 权重（用于加权覆盖指数与优先级分数）。"""
    key = _as_text(weakness_type).strip().casefold()
    if key in TYPE_WEIGHTS:
        return TYPE_WEIGHTS[key]
    return TYPE_WEIGHTS[TYPE_OTHER]


def type_label(weakness_type: Any) -> str:
    """类型 -> 中文标签。"""
    key = _as_text(weakness_type).strip().casefold()
    return TYPE_LABELS.get(key, TYPE_LABELS[TYPE_OTHER])


def severity_label(severity: Any) -> str:
    """严重度 -> 中文标签。"""
    key = _as_text(severity).strip().casefold()
    return SEVERITY_LABELS.get(key, SEVERITY_LABELS[SEV_UNSPECIFIED])


def severity_rank(severity: Any) -> int:
    """严重度排序位（越大越靠前），未标注排在末位。"""
    key = _as_text(severity).strip().casefold()
    try:
        return SEVERITY_ORDER.index(key)
    except ValueError:
        return SEVERITY_ORDER.index(SEV_UNSPECIFIED)


# ---------------------------------------------------------------------------
# 5. 数据模型（每个都有显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class ManuscriptPoint:
    """稿件要点：从 082 全文里抽出的、可被提问引用的陈述点。"""

    point_id: str = ""
    section: str = ""
    kind: str = "other"
    statement: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "point_id": self.point_id,
            "section": self.section,
            "kind": self.kind,
            "kind_label": POINT_KIND_LABELS.get(self.kind, self.kind),
            "statement": self.statement,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ManuscriptPoint":
        data = _as_mapping(payload)
        kind = normalize_space(data.get("kind")).casefold() or "other"
        if kind not in POINT_KIND_ORDER:
            kind = "other"
        return cls(
            point_id=_as_text(data.get("point_id")).strip(),
            section=normalize_space(data.get("section")),
            kind=kind,
            statement=normalize_space(data.get("statement")),
        )

    def section_key(self) -> str:
        """章节比较键。"""
        return normalize_key(self.section)


@dataclass
class MethodPoint:
    """方法学要点：可被问题引用的方法/设计/分析要点。"""

    point_id: str = ""
    topic: str = ""
    statement: str = ""
    sections: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "point_id": self.point_id,
            "topic": self.topic,
            "statement": self.statement,
            "sections": list(self.sections),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MethodPoint":
        data = _as_mapping(payload)
        return cls(
            point_id=_as_text(data.get("point_id")).strip(),
            topic=normalize_space(data.get("topic")),
            statement=normalize_space(data.get("statement")),
            sections=_as_text_list(data.get("sections")),
        )


@dataclass
class Weakness:
    """一条弱点/局限性（验收的分母单位）。"""

    weakness_id: str = ""
    weakness_type: str = TYPE_OTHER
    raw_type: str = ""
    severity: str = SEV_UNSPECIFIED
    sections: list[str] = field(default_factory=list)
    description: str = ""
    evidence_refs: list[str] = field(default_factory=list)
    type_recognized: bool = True
    severity_recognized: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "weakness_id": self.weakness_id,
            "weakness_type": self.weakness_type,
            "weakness_type_label": type_label(self.weakness_type),
            "raw_type": self.raw_type,
            "severity": self.severity,
            "severity_label": severity_label(self.severity),
            "severity_weight": severity_weight(self.severity),
            "sections": list(self.sections),
            "description": self.description,
            "evidence_refs": list(self.evidence_refs),
            "type_recognized": self.type_recognized,
            "severity_recognized": self.severity_recognized,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Weakness":
        data = _as_mapping(payload)
        raw_type = normalize_space(data.get("raw_type")
                                   or data.get("weakness_type")
                                   or data.get("type"))
        canonical_type, recognized = normalize_type(raw_type)
        raw_severity = normalize_space(data.get("severity")
                                       or data.get("severity_label"))
        canonical_severity, sev_recognized = normalize_severity(raw_severity)
        return cls(
            weakness_id=_as_text(data.get("weakness_id")
                                 or data.get("id")).strip(),
            weakness_type=canonical_type,
            raw_type=raw_type,
            severity=canonical_severity,
            sections=_as_text_list(data.get("sections")
                                   or data.get("section")),
            description=normalize_space(data.get("description")),
            evidence_refs=_as_text_list(data.get("evidence_refs")),
            type_recognized=recognized,
            severity_recognized=sev_recognized,
        )

    def section_keys(self) -> list[str]:
        """章节比较键列表。"""
        return [normalize_key(item) for item in self.sections if item]


@dataclass
class DefenseQuestion:
    """一道预期问题及其回答要点。"""

    question_id: str = ""
    text: str = ""
    weakness_ids: list[str] = field(default_factory=list)
    method_point_ids: list[str] = field(default_factory=list)
    answer_kind: str = ANSWER_EVIDENCE
    answer_kind_explicit: bool = False
    answer_points: list[str] = field(default_factory=list)
    fallback_plan: dict[str, str] = field(default_factory=dict)
    plan_missing_parts: list[str] = field(default_factory=list)
    plan_complete: bool = False
    score: int = 0
    priority_rank: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "text": self.text,
            "weakness_ids": list(self.weakness_ids),
            "method_point_ids": list(self.method_point_ids),
            "answer_kind": self.answer_kind,
            "answer_kind_label": ANSWER_KIND_LABELS.get(
                self.answer_kind, self.answer_kind),
            "answer_kind_explicit": self.answer_kind_explicit,
            "answer_points": list(self.answer_points),
            "fallback_plan": dict(self.fallback_plan),
            "plan_missing_parts": list(self.plan_missing_parts),
            "plan_complete": self.plan_complete,
            "score": self.score,
            "priority_rank": self.priority_rank,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DefenseQuestion":
        data = _as_mapping(payload)
        raw_kind = data.get("answer_kind")
        kind, explicit = normalize_answer_kind(raw_kind)
        plan_raw = _as_mapping(data.get("fallback_plan"))
        plan: dict[str, str] = {}
        for key, value in plan_raw.items():
            canonical = PLAN_PART_ALIASES.get(
                normalize_key(key), PLAN_PART_ALIASES.get(key, ""))
            if canonical in PLAN_PARTS:
                plan[canonical] = normalize_space(value)
        return cls(
            question_id=_as_text(data.get("question_id")
                                 or data.get("id")).strip(),
            text=normalize_space(data.get("text")
                                 or data.get("question")),
            weakness_ids=_as_text_list(data.get("weakness_ids")
                                       or data.get("weakness_id")),
            method_point_ids=_as_text_list(data.get("method_point_ids")
                                           or data.get("method_point_id")),
            answer_kind=kind,
            answer_kind_explicit=explicit,
            answer_points=_as_text_list(data.get("answer_points")),
            fallback_plan=plan,
        )

    def answer_point_count(self) -> int:
        """回答要点条数。"""
        return len(self.answer_points)


@dataclass
class CoverageRow:
    """弱点覆盖矩阵的一行：一条弱点被多少道问题命中。"""

    weakness_id: str = ""
    weakness_type: str = TYPE_OTHER
    severity: str = SEV_UNSPECIFIED
    sections: list[str] = field(default_factory=list)
    question_total: int = 0
    question_ids: list[str] = field(default_factory=list)
    covered: bool = False
    top_question_id: str = ""
    evidence_refs: list[str] = field(default_factory=list)
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "weakness_id": self.weakness_id,
            "weakness_type": self.weakness_type,
            "weakness_type_label": type_label(self.weakness_type),
            "severity": self.severity,
            "severity_label": severity_label(self.severity),
            "sections": list(self.sections),
            "question_total": self.question_total,
            "question_ids": list(self.question_ids),
            "covered": self.covered,
            "top_question_id": self.top_question_id,
            "evidence_refs": list(self.evidence_refs),
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CoverageRow":
        data = _as_mapping(payload)
        return cls(
            weakness_id=_as_text(data.get("weakness_id")),
            weakness_type=_as_text(data.get("weakness_type")) or TYPE_OTHER,
            severity=_as_text(data.get("severity")) or SEV_UNSPECIFIED,
            sections=_as_text_list(data.get("sections")),
            question_total=_as_int(data.get("question_total"), 0),
            question_ids=_as_text_list(data.get("question_ids")),
            covered=_as_bool(data.get("covered"), default=False),
            top_question_id=_as_text(data.get("top_question_id")),
            evidence_refs=_as_text_list(data.get("evidence_refs")),
            description=normalize_space(data.get("description")),
        )


@dataclass
class TypeDenominator:
    """一个弱点类型的分母统计。"""

    weakness_type: str = TYPE_OTHER
    denominator: int = 0
    covered_total: int = 0
    uncovered_total: int = 0
    question_total: int = 0
    coverage_ratio: float = 0.0
    weight: int = 1
    mandatory: bool = False
    uncovered_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "weakness_type": self.weakness_type,
            "weakness_type_label": type_label(self.weakness_type),
            "denominator": self.denominator,
            "covered_total": self.covered_total,
            "uncovered_total": self.uncovered_total,
            "question_total": self.question_total,
            "coverage_ratio": self.coverage_ratio,
            "weight": self.weight,
            "mandatory": self.mandatory,
            "uncovered_ids": list(self.uncovered_ids),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TypeDenominator":
        data = _as_mapping(payload)
        return cls(
            weakness_type=_as_text(data.get("weakness_type")) or TYPE_OTHER,
            denominator=_as_int(data.get("denominator"), 0),
            covered_total=_as_int(data.get("covered_total"), 0),
            uncovered_total=_as_int(data.get("uncovered_total"), 0),
            question_total=_as_int(data.get("question_total"), 0),
            coverage_ratio=_as_float(data.get("coverage_ratio"), 0.0),
            weight=_as_int(data.get("weight"), 1),
            mandatory=_as_bool(data.get("mandatory"), default=False),
            uncovered_ids=_as_text_list(data.get("uncovered_ids")),
        )


@dataclass
class SeverityBucket:
    """严重度分桶统计。"""

    severity: str = SEV_UNSPECIFIED
    weakness_total: int = 0
    question_total: int = 0
    weight: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "severity_label": severity_label(self.severity),
            "weakness_total": self.weakness_total,
            "question_total": self.question_total,
            "weight": self.weight,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SeverityBucket":
        data = _as_mapping(payload)
        return cls(
            severity=_as_text(data.get("severity")) or SEV_UNSPECIFIED,
            weakness_total=_as_int(data.get("weakness_total"), 0),
            question_total=_as_int(data.get("question_total"), 0),
            weight=_as_int(data.get("weight"), 1),
        )


@dataclass
class PlanRow:
    """「承认不知道」问题的预案清单行。"""

    question_id: str = ""
    weakness_ids: list[str] = field(default_factory=list)
    limitation: str = ""
    alternative_evidence: str = ""
    planned_action: str = ""
    complete: bool = False
    missing_parts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "weakness_ids": list(self.weakness_ids),
            "limitation": self.limitation,
            "alternative_evidence": self.alternative_evidence,
            "planned_action": self.planned_action,
            "complete": self.complete,
            "missing_parts": list(self.missing_parts),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PlanRow":
        data = _as_mapping(payload)
        return cls(
            question_id=_as_text(data.get("question_id")),
            weakness_ids=_as_text_list(data.get("weakness_ids")),
            limitation=normalize_space(data.get("limitation")),
            alternative_evidence=normalize_space(
                data.get("alternative_evidence")),
            planned_action=normalize_space(data.get("planned_action")),
            complete=_as_bool(data.get("complete"), default=False),
            missing_parts=_as_text_list(data.get("missing_parts")),
        )


@dataclass
class GapReport:
    """缺口清单：所有被检出但未被修掉的问题。"""

    uncovered_weaknesses: list[str] = field(default_factory=list)
    orphan_questions: list[str] = field(default_factory=list)
    missing_plan_questions: list[str] = field(default_factory=list)
    empty_answer_questions: list[str] = field(default_factory=list)
    dangling_weakness_refs: list[str] = field(default_factory=list)
    dangling_method_refs: list[str] = field(default_factory=list)
    unknown_type_weaknesses: list[str] = field(default_factory=list)
    unspecified_severity_weaknesses: list[str] = field(default_factory=list)
    unknown_section_weaknesses: list[str] = field(default_factory=list)
    missing_mandatory_types: list[str] = field(default_factory=list)
    duplicate_questions: list[str] = field(default_factory=list)
    near_duplicate_pairs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "uncovered_weaknesses": list(self.uncovered_weaknesses),
            "orphan_questions": list(self.orphan_questions),
            "missing_plan_questions": list(self.missing_plan_questions),
            "empty_answer_questions": list(self.empty_answer_questions),
            "dangling_weakness_refs": list(self.dangling_weakness_refs),
            "dangling_method_refs": list(self.dangling_method_refs),
            "unknown_type_weaknesses": list(self.unknown_type_weaknesses),
            "unspecified_severity_weaknesses": list(
                self.unspecified_severity_weaknesses),
            "unknown_section_weaknesses": list(
                self.unknown_section_weaknesses),
            "missing_mandatory_types": list(self.missing_mandatory_types),
            "duplicate_questions": list(self.duplicate_questions),
            "near_duplicate_pairs": list(self.near_duplicate_pairs),
            "gap_total": self.gap_total(),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "GapReport":
        data = _as_mapping(payload)
        return cls(
            uncovered_weaknesses=_as_text_list(data.get("uncovered_weaknesses")),
            orphan_questions=_as_text_list(data.get("orphan_questions")),
            missing_plan_questions=_as_text_list(
                data.get("missing_plan_questions")),
            empty_answer_questions=_as_text_list(
                data.get("empty_answer_questions")),
            dangling_weakness_refs=_as_text_list(
                data.get("dangling_weakness_refs")),
            dangling_method_refs=_as_text_list(data.get("dangling_method_refs")),
            unknown_type_weaknesses=_as_text_list(
                data.get("unknown_type_weaknesses")),
            unspecified_severity_weaknesses=_as_text_list(
                data.get("unspecified_severity_weaknesses")),
            unknown_section_weaknesses=_as_text_list(
                data.get("unknown_section_weaknesses")),
            missing_mandatory_types=_as_text_list(
                data.get("missing_mandatory_types")),
            duplicate_questions=_as_text_list(data.get("duplicate_questions")),
            near_duplicate_pairs=_as_text_list(data.get("near_duplicate_pairs")),
        )

    def gap_total(self) -> int:
        """缺口总条数（各分项之和）。"""
        return (len(self.uncovered_weaknesses)
                + len(self.orphan_questions)
                + len(self.missing_plan_questions)
                + len(self.empty_answer_questions)
                + len(self.dangling_weakness_refs)
                + len(self.dangling_method_refs)
                + len(self.unknown_type_weaknesses)
                + len(self.unspecified_severity_weaknesses)
                + len(self.unknown_section_weaknesses)
                + len(self.missing_mandatory_types)
                + len(self.duplicate_questions)
                + len(self.near_duplicate_pairs))

    def is_clean(self) -> bool:
        """是否没有阻断性缺口（重复/近重复与未标注项只作提示）。"""
        return (not self.uncovered_weaknesses
                and not self.orphan_questions
                and not self.missing_plan_questions
                and not self.empty_answer_questions
                and not self.dangling_weakness_refs
                and not self.dangling_method_refs)


@dataclass
class QaBank:
    """答辩问题库的全部结构化结论。"""

    manuscript_ref: str = ""
    prepared_by: str = ""
    defense_round: str = ""
    manuscript_points: list[ManuscriptPoint] = field(default_factory=list)
    method_points: list[MethodPoint] = field(default_factory=list)
    weaknesses: list[Weakness] = field(default_factory=list)
    questions: list[DefenseQuestion] = field(default_factory=list)
    coverage_rows: list[CoverageRow] = field(default_factory=list)
    type_denominators: list[TypeDenominator] = field(default_factory=list)
    severity_buckets: list[SeverityBucket] = field(default_factory=list)
    plans: list[PlanRow] = field(default_factory=list)
    gaps: GapReport = field(default_factory=GapReport)
    priority_order: list[str] = field(default_factory=list)
    answer_kind_counts: dict[str, int] = field(default_factory=dict)
    weighted_coverage_index: float = 0.0
    plan_complete_ratio: float = 0.0
    upstream: dict[str, Any] = field(default_factory=dict)
    signoff: dict[str, Any] = field(default_factory=dict)
    generated_at: str = ""
    mode: str = "real"
    data_origin: str = DATA_ORIGIN_REAL
    fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_inputs": spec_of(STEP_NUM).inputs,
            "spec_outputs": spec_of(STEP_NUM).outputs,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "manuscript_ref": self.manuscript_ref,
            "prepared_by": self.prepared_by,
            "defense_round": self.defense_round,
            "manuscript_points": [p.to_dict() for p in self.manuscript_points],
            "method_points": [p.to_dict() for p in self.method_points],
            "weaknesses": [w.to_dict() for w in self.weaknesses],
            "questions": [q.to_dict() for q in self.questions],
            "coverage_matrix": [row.to_dict() for row in self.coverage_rows],
            "type_denominators": [t.to_dict() for t in self.type_denominators],
            "severity_distribution": [s.to_dict()
                                      for s in self.severity_buckets],
            "fallback_plans": [p.to_dict() for p in self.plans],
            "gaps": self.gaps.to_dict(),
            "priority_order": list(self.priority_order),
            "answer_kind_counts": dict(self.answer_kind_counts),
            "weighted_coverage_index": self.weighted_coverage_index,
            "plan_complete_ratio": self.plan_complete_ratio,
            "upstream": dict(self.upstream),
            "signoff": dict(self.signoff),
            "generated_at": self.generated_at,
            "mode": self.mode,
            "data_origin": self.data_origin,
            "fingerprint": self.fingerprint,
            "counts": {
                "manuscript_point_total": len(self.manuscript_points),
                "method_point_total": len(self.method_points),
                "weakness_total": len(self.weaknesses),
                "question_total": len(self.questions),
                "plan_total": len(self.plans),
                "covered_weakness_total": sum(
                    1 for row in self.coverage_rows if row.covered),
                "uncovered_weakness_total": sum(
                    1 for row in self.coverage_rows if not row.covered),
            },
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "QaBank":
        data = _as_mapping(payload)
        return cls(
            manuscript_ref=_as_text(data.get("manuscript_ref")),
            prepared_by=_as_text(data.get("prepared_by")),
            defense_round=_as_text(data.get("defense_round")),
            manuscript_points=[ManuscriptPoint.from_dict(item)
                               for item in _as_sequence(
                                   data.get("manuscript_points"))],
            method_points=[MethodPoint.from_dict(item)
                           for item in _as_sequence(data.get("method_points"))],
            weaknesses=[Weakness.from_dict(item)
                        for item in _as_sequence(data.get("weaknesses"))],
            questions=[DefenseQuestion.from_dict(item)
                       for item in _as_sequence(data.get("questions"))],
            coverage_rows=[CoverageRow.from_dict(item)
                           for item in _as_sequence(data.get("coverage_matrix"))],
            type_denominators=[TypeDenominator.from_dict(item)
                               for item in _as_sequence(
                                   data.get("type_denominators"))],
            severity_buckets=[SeverityBucket.from_dict(item)
                              for item in _as_sequence(
                                  data.get("severity_distribution"))],
            plans=[PlanRow.from_dict(item)
                   for item in _as_sequence(data.get("fallback_plans"))],
            gaps=GapReport.from_dict(data.get("gaps")),
            priority_order=_as_text_list(data.get("priority_order")),
            answer_kind_counts={str(k): _as_int(v, 0) for k, v in
                                _as_mapping(data.get("answer_kind_counts")
                                            ).items()},
            weighted_coverage_index=_as_float(
                data.get("weighted_coverage_index"), 0.0),
            plan_complete_ratio=_as_float(data.get("plan_complete_ratio"), 0.0),
            upstream=_as_mapping(data.get("upstream")),
            signoff=_as_mapping(data.get("signoff")),
            generated_at=_as_text(data.get("generated_at")),
            mode=_as_text(data.get("mode")) or "real",
            data_origin=_as_text(data.get("data_origin")) or DATA_ORIGIN_REAL,
            fingerprint=_as_text(data.get("fingerprint")),
        )

    def covered_weakness_ids(self) -> list[str]:
        """已被至少一题命中的弱点编号。"""
        return [row.weakness_id for row in self.coverage_rows if row.covered]

    def uncovered_weakness_ids(self) -> list[str]:
        """覆盖差集：没有任何问题命中的弱点编号。"""
        return [row.weakness_id for row in self.coverage_rows if not row.covered]

    def admit_unknown_question_ids(self) -> list[str]:
        """立场为「承认不知道」的问题编号。"""
        return [q.question_id for q in self.questions
                if q.answer_kind == ANSWER_ADMIT]

    def question_by_id(self, question_id: str) -> DefenseQuestion | None:
        """按编号取问题。"""
        for question in self.questions:
            if question.question_id == question_id:
                return question
        return None

    def weakness_by_id(self, weakness_id: str) -> Weakness | None:
        """按编号取弱点。"""
        for weakness in self.weaknesses:
            if weakness.weakness_id == weakness_id:
                return weakness
        return None


# ---------------------------------------------------------------------------
# 6. 输入解析：把录入材料结构化为数据模型
# ---------------------------------------------------------------------------


def parse_manuscript_points(raw: Any) -> list[ManuscriptPoint]:
    """解析稿件要点列表；编号重复或缺编号抛错。"""
    points: list[ManuscriptPoint] = []
    seen: set[str] = set()
    for index, item in enumerate(_as_sequence(raw)):
        if not isinstance(item, Mapping):
            raise DefenseSchemaError(
                f"manuscript_points[{index}] 不是对象"
                f"（收到 {type(item).__name__}）")
        point = ManuscriptPoint.from_dict(item)
        if not point.point_id:
            raise DefenseSchemaError(
                f"manuscript_points[{index}] 缺少 point_id")
        if point.point_id in seen:
            raise WeaknessReferenceError(
                f"稿件要点编号重复：{point.point_id}")
        seen.add(point.point_id)
        points.append(point)
    return points


def parse_method_points(raw: Any) -> list[MethodPoint]:
    """解析方法学要点列表；编号重复或缺编号抛错。"""
    points: list[MethodPoint] = []
    seen: set[str] = set()
    for index, item in enumerate(_as_sequence(raw)):
        if not isinstance(item, Mapping):
            raise DefenseSchemaError(
                f"method_points[{index}] 不是对象"
                f"（收到 {type(item).__name__}）")
        point = MethodPoint.from_dict(item)
        if not point.point_id:
            raise DefenseSchemaError(
                f"method_points[{index}] 缺少 point_id")
        if point.point_id in seen:
            raise WeaknessReferenceError(
                f"方法学要点编号重复：{point.point_id}")
        seen.add(point.point_id)
        points.append(point)
    return points


def parse_weaknesses(raw: Any) -> list[Weakness]:
    """解析弱点清单；编号重复、缺编号、缺类型来源一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise DefenseSchemaError("输入缺少非空的 weaknesses 列表")
    weaknesses: list[Weakness] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise DefenseSchemaError(
                f"weaknesses[{index}] 不是对象（收到 {type(item).__name__}）")
        weakness = Weakness.from_dict(item)
        if not weakness.weakness_id:
            raise WeaknessReferenceError(
                f"weaknesses[{index}] 缺少 weakness_id")
        if weakness.weakness_id in seen:
            raise WeaknessReferenceError(
                f"弱点编号重复：{weakness.weakness_id}")
        seen.add(weakness.weakness_id)
        weaknesses.append(weakness)
    return weaknesses


def parse_questions(raw: Any) -> list[DefenseQuestion]:
    """解析候选问题；编号重复、缺编号、缺正文一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise QuestionStructureError("输入缺少非空的 questions 列表")
    questions: list[DefenseQuestion] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise QuestionStructureError(
                f"questions[{index}] 不是对象（收到 {type(item).__name__}）")
        question = DefenseQuestion.from_dict(item)
        if not question.question_id:
            raise QuestionStructureError(
                f"questions[{index}] 缺少 question_id")
        if not question.text:
            raise QuestionStructureError(
                f"questions[{index}]（{question.question_id}）缺少问题正文")
        if question.question_id in seen:
            raise QuestionStructureError(
                f"问题编号重复：{question.question_id}")
        seen.add(question.question_id)
        questions.append(question)
    return questions


def parse_signoff(raw: Any) -> dict[str, Any]:
    """解析人工签署记录；状态非法时按 pending 处理并保留原值。"""
    data = _as_mapping(raw)
    status = normalize_space(data.get("status")).casefold()
    if status not in ALLOWED_SIGNOFF_STATUS:
        status = SIGNOFF_PENDING
    signed_by = normalize_space(data.get("signed_by"))
    signed_at = _as_text(data.get("signed_at")).strip()
    return {
        "status": status,
        "signed_by": signed_by,
        "signed_at": signed_at,
        "note": normalize_space(data.get("note")),
    }


def parse_input(payload: Any) -> dict[str, Any]:
    """把整份输入解析为各部分模型；缺字段立即抛错。"""
    if not isinstance(payload, Mapping):
        raise DefenseSchemaError(
            f"输入必须是 JSON 对象，收到 {type(payload).__name__}")
    data = {str(key): value for key, value in payload.items()}
    return {
        "raw": data,
        "synthetic": _as_bool(data.get("synthetic"), default=False),
        "notice": _as_text(data.get("notice")).strip(),
        "evidence_origin": _as_text(data.get("evidence_origin")).strip(),
        "manuscript_ref": normalize_space(data.get("manuscript_ref")),
        "prepared_by": normalize_space(data.get("prepared_by")),
        "defense_round": normalize_space(data.get("defense_round")),
        "manuscript_points": parse_manuscript_points(
            data.get("manuscript_points")),
        "method_points": parse_method_points(data.get("method_points")),
        "weaknesses": parse_weaknesses(data.get("weaknesses")),
        "questions": parse_questions(data.get("questions")),
        "signoff": parse_signoff(data.get("signoff")),
    }


# ---------------------------------------------------------------------------
# 7. 核心算法一：回答立场与预案完备度
# ---------------------------------------------------------------------------


def infer_answer_kind(question: DefenseQuestion) -> tuple[str, str]:
    """判定回答立场。返回 (立场, 判定依据说明)。

    显式声明优先；未声明时按回答要点里是否出现回避信号推断，
    并在说明中写明是「显式」还是「按回避信号推断」。
    """
    if question.answer_kind_explicit:
        return question.answer_kind, "显式声明"
    for point in question.answer_points:
        text = normalize_space(point)
        for marker in ADMISSION_MARKERS:
            if marker in text:
                return ANSWER_ADMIT, f"按回避信号推断（命中「{marker}」）"
    return ANSWER_EVIDENCE, "按回答要点推断（未命中回避信号）"


def validate_fallback_plan(question: DefenseQuestion) -> list[str]:
    """检查承认不知道的三要素预案，返回缺失的要素列表。

    三要素：受限因素 / 替代证据 / 计划补做。缺任一要素即视为预案未成文。
    """
    missing: list[str] = []
    for part in PLAN_PARTS:
        if not normalize_space(question.fallback_plan.get(part, "")):
            missing.append(part)
    return missing


def build_plan_rows(questions: Sequence[DefenseQuestion]) -> list[PlanRow]:
    """构造「承认不知道」问题的预案清单行。"""
    rows: list[PlanRow] = []
    for question in questions:
        if question.answer_kind != ANSWER_ADMIT:
            continue
        rows.append(PlanRow(
            question_id=question.question_id,
            weakness_ids=list(question.weakness_ids),
            limitation=normalize_space(
                question.fallback_plan.get(PLAN_LIMITS, "")),
            alternative_evidence=normalize_space(
                question.fallback_plan.get(PLAN_ALTERNATIVE, "")),
            planned_action=normalize_space(
                question.fallback_plan.get(PLAN_ACTION, "")),
            complete=not question.plan_missing_parts,
            missing_parts=list(question.plan_missing_parts),
        ))
    return rows


# ---------------------------------------------------------------------------
# 8. 核心算法二：覆盖矩阵、类型分母与加权覆盖指数
# ---------------------------------------------------------------------------


def build_coverage_matrix(weaknesses: Sequence[Weakness],
                          questions: Sequence[DefenseQuestion],
                          *,
                          min_questions: int = MIN_QUESTIONS_PER_WEAKNESS
                          ) -> list[CoverageRow]:
    """计算每条弱点被多少道问题命中。

    ``min_questions`` 是验收下限（默认 1）：命中数不足下限即判为未覆盖，
    该弱点的编号进入覆盖差集。
    """
    hits: dict[str, list[str]] = {w.weakness_id: [] for w in weaknesses}
    for question in questions:
        for weakness_id in question.weakness_ids:
            if weakness_id in hits:
                hits[weakness_id].append(question.question_id)
    rows: list[CoverageRow] = []
    for weakness in weaknesses:
        matched = hits.get(weakness.weakness_id, [])
        rows.append(CoverageRow(
            weakness_id=weakness.weakness_id,
            weakness_type=weakness.weakness_type,
            severity=weakness.severity,
            sections=list(weakness.sections),
            question_total=len(matched),
            question_ids=list(matched),
            covered=len(matched) >= max(1, min_questions),
            evidence_refs=list(weakness.evidence_refs),
            description=weakness.description,
        ))
    return rows


def compute_type_denominators(
    weaknesses: Sequence[Weakness],
    questions: Sequence[DefenseQuestion],
    coverage_rows: Sequence[CoverageRow],
) -> list[TypeDenominator]:
    """按弱点类型统计分母、已覆盖数、未覆盖数与覆盖率。"""
    denominators: list[TypeDenominator] = []
    for weakness_type in TYPE_ORDER:
        members = [w for w in weaknesses if w.weakness_type == weakness_type]
        if not members:
            continue
        member_ids = {w.weakness_id for w in members}
        covered = [row.weakness_id for row in coverage_rows
                   if row.weakness_id in member_ids and row.covered]
        uncovered = [row.weakness_id for row in coverage_rows
                     if row.weakness_id in member_ids and not row.covered]
        question_total = sum(
            1 for question in questions
            if any(item in member_ids for item in question.weakness_ids))
        denominators.append(TypeDenominator(
            weakness_type=weakness_type,
            denominator=len(members),
            covered_total=len(covered),
            uncovered_total=len(uncovered),
            question_total=question_total,
            coverage_ratio=_coverage_ratio(len(covered), len(members)),
            weight=type_weight(weakness_type),
            mandatory=weakness_type in MANDATORY_TYPES,
            uncovered_ids=list(uncovered),
        ))
    return denominators


def compute_severity_buckets(
    weaknesses: Sequence[Weakness],
    questions: Sequence[DefenseQuestion],
) -> list[SeverityBucket]:
    """按严重度统计弱点数与命中该严重度的题目数。"""
    buckets: list[SeverityBucket] = []
    for severity in SEVERITY_ORDER:
        members = [w for w in weaknesses if w.severity == severity]
        if not members:
            continue
        member_ids = {w.weakness_id for w in members}
        question_total = sum(
            1 for question in questions
            if any(item in member_ids for item in question.weakness_ids))
        buckets.append(SeverityBucket(
            severity=severity,
            weakness_total=len(members),
            question_total=question_total,
            weight=severity_weight(severity),
        ))
    return buckets


def compute_weighted_coverage_index(
    denominators: Sequence[TypeDenominator],
) -> float:
    """加权覆盖指数：按类型权重对各类覆盖率加权平均。

    分母为 0 的类型不参与加权（没有可覆盖对象）；全部类型分母为 0 时返回 0.0。
    """
    numerator = 0.0
    weight_sum = 0
    for item in denominators:
        if item.denominator <= 0:
            continue
        numerator += item.weight * item.coverage_ratio
        weight_sum += item.weight
    if weight_sum <= 0:
        return 0.0
    return _round(numerator / weight_sum, 6)


def compute_plan_complete_ratio(plans: Sequence[PlanRow]) -> float:
    """预案完备率：三要素齐全的预案数 / 预案总数。"""
    if not plans:
        return 0.0
    complete = sum(1 for plan in plans if plan.complete)
    return _coverage_ratio(complete, len(plans))


# ---------------------------------------------------------------------------
# 9. 核心算法三：目标绑定校验与缺口检出
# ---------------------------------------------------------------------------


def detect_orphan_questions(questions: Sequence[DefenseQuestion]) -> list[str]:
    """孤立问题：既不指向弱点也不指向方法学要点的问题编号。"""
    return [question.question_id for question in questions
            if not question.weakness_ids and not question.method_point_ids]


def detect_dangling_refs(
    questions: Sequence[DefenseQuestion],
    weakness_ids: Sequence[str],
    method_point_ids: Sequence[str],
) -> tuple[list[str], list[str]]:
    """悬空引用：指向不存在编号的问题引用。返回 (弱点侧, 方法学要点侧)。"""
    known_weakness = set(weakness_ids)
    known_method = set(method_point_ids)
    dangling_weakness: list[str] = []
    dangling_method: list[str] = []
    for question in questions:
        for ref in question.weakness_ids:
            if ref not in known_weakness:
                dangling_weakness.append(
                    f"{question.question_id}->{ref}")
        for ref in question.method_point_ids:
            if ref not in known_method:
                dangling_method.append(
                    f"{question.question_id}->{ref}")
    return dangling_weakness, dangling_method


def detect_duplicate_questions(
    questions: Sequence[DefenseQuestion],
) -> list[str]:
    """完全重复的问题（比较键相同），返回后一条的编号。"""
    seen: dict[str, str] = {}
    duplicates: list[str] = []
    for question in questions:
        key = normalize_key(question.text)
        if key in seen:
            duplicates.append(question.question_id)
        else:
            seen[key] = question.question_id
    return duplicates


def detect_near_duplicate_questions(
    questions: Sequence[DefenseQuestion],
    *,
    threshold: float = NEAR_DUPLICATE_THRESHOLD,
) -> list[str]:
    """近重复问题（Jaro-Winkler ≥ 阈值），返回 "Q1~Q2" 形式的配对描述。"""
    pairs: list[str] = []
    for index, first in enumerate(questions):
        for second in questions[index + 1:]:
            score = jaro_winkler(normalize_key(first.text),
                                 normalize_key(second.text))
            if score >= threshold:
                pairs.append(f"{first.question_id}~{second.question_id}")
    return pairs


def detect_unknown_sections(
    weaknesses: Sequence[Weakness],
    manuscript_points: Sequence[ManuscriptPoint],
) -> list[str]:
    """弱点引用的章节在稿件要点里找不到对应项的弱点编号。"""
    known = {point.section_key() for point in manuscript_points
             if point.section_key()}
    unknown: list[str] = []
    for weakness in weaknesses:
        keys = [key for key in weakness.section_keys() if key]
        if not keys:
            continue
        if not any(key in known for key in keys):
            unknown.append(weakness.weakness_id)
    return unknown


def detect_missing_mandatory_types(
    weaknesses: Sequence[Weakness],
) -> list[str]:
    """规格点名的四类里，输入中完全没有登记的类别。"""
    present = {weakness.weakness_type for weakness in weaknesses}
    return [item for item in MANDATORY_TYPES if item not in present]


def collect_gaps(
    weaknesses: Sequence[Weakness],
    questions: Sequence[DefenseQuestion],
    coverage_rows: Sequence[CoverageRow],
    manuscript_points: Sequence[ManuscriptPoint],
    method_points: Sequence[MethodPoint],
    *,
    min_questions: int = MIN_QUESTIONS_PER_WEAKNESS,
    near_duplicate_threshold: float = NEAR_DUPLICATE_THRESHOLD,
) -> GapReport:
    """汇总全部缺口（阻断项 + 提示项）。"""
    gaps = GapReport()
    gaps.uncovered_weaknesses = [
        row.weakness_id for row in coverage_rows
        if not row.covered or row.question_total < max(1, min_questions)]
    gaps.orphan_questions = detect_orphan_questions(questions)
    gaps.missing_plan_questions = [
        question.question_id for question in questions
        if question.answer_kind == ANSWER_ADMIT and question.plan_missing_parts]
    gaps.empty_answer_questions = [
        question.question_id for question in questions
        if question.answer_point_count() == 0]
    dangling_weakness, dangling_method = detect_dangling_refs(
        questions,
        [w.weakness_id for w in weaknesses],
        [p.point_id for p in method_points],
    )
    gaps.dangling_weakness_refs = dangling_weakness
    gaps.dangling_method_refs = dangling_method
    gaps.unknown_type_weaknesses = [
        weakness.weakness_id for weakness in weaknesses
        if not weakness.type_recognized]
    gaps.unspecified_severity_weaknesses = [
        weakness.weakness_id for weakness in weaknesses
        if not weakness.severity_recognized]
    gaps.unknown_section_weaknesses = detect_unknown_sections(
        weaknesses, manuscript_points)
    gaps.missing_mandatory_types = detect_missing_mandatory_types(weaknesses)
    gaps.duplicate_questions = detect_duplicate_questions(questions)
    gaps.near_duplicate_pairs = detect_near_duplicate_questions(
        questions, threshold=near_duplicate_threshold)
    return gaps


# ---------------------------------------------------------------------------
# 10. 核心算法四：优先级复算与排序
# ---------------------------------------------------------------------------


def compute_priority(question: DefenseQuestion,
                     weakness_index: Mapping[str, Weakness]) -> int:
    """复算一道问题的答辩优先级分数。

    分数 = 10 × 命中弱点的最高严重度权重
         + 2  × 命中弱点的最高类型权重
         + 命中弱点数 + 命中方法学要点数

    未命中任何弱点时（例如只问方法学要点），分数按方法学要点数计。
    """
    linked = [weakness_index[item] for item in question.weakness_ids
              if item in weakness_index]
    severity_part = 0
    type_part = 0
    for weakness in linked:
        severity_part = max(severity_part, severity_weight(weakness.severity))
        type_part = max(type_part, type_weight(weakness.weakness_type))
    if not linked:
        severity_part = SEVERITY_WEIGHTS[SEV_UNSPECIFIED]
        type_part = 0
    return (10 * severity_part
            + 2 * type_part
            + len(linked)
            + len(question.method_point_ids))


def rank_questions(questions: Sequence[DefenseQuestion],
                   weakness_index: Mapping[str, Weakness]) -> list[str]:
    """按优先级分数降序排问题编号；同分按编号升序，保证顺序稳定可复算。"""
    scored: list[tuple[int, str]] = []
    for question in questions:
        scored.append((compute_priority(question, weakness_index),
                       question.question_id))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [question_id for _, question_id in scored]


def assign_priority(questions: list[DefenseQuestion],
                    weakness_index: Mapping[str, Weakness]) -> list[str]:
    """就地把分数与名次回填到问题上，并返回排好序的问题编号列表。"""
    order = rank_questions(questions, weakness_index)
    rank_map = {question_id: index + 1
                for index, question_id in enumerate(order)}
    for question in questions:
        question.score = compute_priority(question, weakness_index)
        question.priority_rank = rank_map.get(question.question_id, 0)
    return order


# ---------------------------------------------------------------------------
# 11. 上游读取与交叉核对
# ---------------------------------------------------------------------------


def parse_limitations_markdown(text: str) -> dict[str, Any]:
    """解析 077 局限性章节的结构：类别小节、局限条目编号、条目数。"""
    categories = [match.group(2).strip()
                  for match in LIMITATION_H2_RE.finditer(text)]
    entry_ids = [match.group(3).strip()
                 for match in LIMITATION_H3_RE.finditer(text)]
    return {
        "category_total": len(categories),
        "categories": categories,
        "entry_total": len(entry_ids),
        "entry_ids": entry_ids,
        "byte_length": len(text.encode("utf-8")),
    }


def count_pdf_pages(payload: bytes) -> int:
    """从 PDF 字节里数页面对象数量（``/Type /Page``，不含 ``/Type /Pages``）。"""
    return len(PDF_PAGE_MARK_RE.findall(payload))


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读取 082 全文与 077 局限性产物（可选）；缺失如实记为不可用。

    上游不可用时**不得**据此推断内容，也不算本步失败——这里只如实登记
    「有没有、有什么、多大、多短」，供人工判断。
    """
    summary: dict[str, Any] = {}
    for step, label in ((UPSTREAM_DRAFT, "082 全文初稿"),
                        (UPSTREAM_LIMITATIONS, "077 局限性章节")):
        spec = spec_of(step)
        view = ctx.upstream(step, optional=True)
        if view is None:
            summary[f"upstream_{step:03d}"] = {
                "step": step,
                "label": label,
                "available": False,
                "artifact": spec.artifact_rel,
                "path": "",
                "sha256": "",
                "size_bytes": 0,
                "detail": "",
                "reason": (f"上游 {step:03d} 产物不存在（按可选输入处理，"
                           "不推断其内容）"),
            }
            continue
        path = _Path(view.path)
        try:
            payload = path.read_bytes()
        except OSError as exc:
            summary[f"upstream_{step:03d}"] = {
                "step": step,
                "label": label,
                "available": True,
                "artifact": spec.artifact_rel,
                "path": _relative_to_root(path),
                "sha256": "",
                "size_bytes": 0,
                "detail": "",
                "reason": f"上游 {step:03d} 读取失败：{exc}",
            }
            continue
        entry: dict[str, Any] = {
            "step": step,
            "label": label,
            "available": True,
            "artifact": spec.artifact_rel,
            "path": _relative_to_root(path),
            "sha256": io.sha256_bytes(payload),
            "size_bytes": len(payload),
            "detail": "",
            "reason": "",
        }
        if path.suffix.lower() == ".md":
            parsed = parse_limitations_markdown(
                payload.decode("utf-8", errors="replace"))
            entry["detail"] = (f"解析出 {parsed['category_total']} 个类别小节、"
                               f"{parsed['entry_total']} 条局限条目")
            entry.update(parsed)
        elif path.suffix.lower() == ".pdf":
            pages = count_pdf_pages(payload)
            entry["detail"] = f"按 /Type /Page 计得 {pages} 个页面对象"
            entry["page_total"] = pages
            entry["byte_length"] = len(payload)
        else:
            entry["detail"] = "非 Markdown/PDF 产物，只登记字节与摘要"
        summary[f"upstream_{step:03d}"] = entry
    return summary


def cross_check_upstream(summary: Mapping[str, Any],
                         weakness_total: int,
                         plan_total: int) -> dict[str, Any]:
    """把上游条目数与本步弱点数、预案数对照，输出可核对结论。"""
    limitations = _as_mapping(summary.get(f"upstream_{UPSTREAM_LIMITATIONS:03d}"))
    draft = _as_mapping(summary.get(f"upstream_{UPSTREAM_DRAFT:03d}"))
    limitations_available = _as_bool(limitations.get("available"))
    entry_total = _as_int(limitations.get("entry_total"), 0)
    return {
        "limitations_available": limitations_available,
        "limitations_entry_total": entry_total,
        "limitations_category_total": _as_int(
            limitations.get("category_total"), 0),
        "draft_available": _as_bool(draft.get("available")),
        "draft_page_total": _as_int(draft.get("page_total"), 0),
        "weakness_total": weakness_total,
        "plan_total": plan_total,
        "verifiable": limitations_available,
        "counts_compared": limitations_available,
        "weakness_le_limitations": (weakness_total <= entry_total
                                    if limitations_available else False),
        "detail": ("已按上游局限性条目数与本步弱点数逐项对照"
                   if limitations_available else
                   "上游 077 不可用，未做条目数对照（不据此判定缺失）"),
    }


# ---------------------------------------------------------------------------
# 12. 产物渲染
# ---------------------------------------------------------------------------


def render_coverage_rows(bank: QaBank) -> list[dict[str, Any]]:
    """弱点覆盖矩阵（CSV 明细）。"""
    rows: list[dict[str, Any]] = []
    for row in bank.coverage_rows:
        rows.append({
            "weakness_id": row.weakness_id,
            "weakness_type": row.weakness_type,
            "weakness_type_label": type_label(row.weakness_type),
            "severity": row.severity,
            "severity_label": severity_label(row.severity),
            "sections": "; ".join(row.sections),
            "question_total": row.question_total,
            "question_ids": "; ".join(row.question_ids),
            "covered": "1" if row.covered else "0",
            "top_question_id": row.top_question_id,
            "evidence_refs": "; ".join(row.evidence_refs),
            "description": row.description,
        })
    return rows


def render_plan_rows(bank: QaBank) -> list[dict[str, Any]]:
    """承认不知道的预案清单（CSV 明细）。"""
    rows: list[dict[str, Any]] = []
    for plan in bank.plans:
        rows.append({
            "question_id": plan.question_id,
            "weakness_ids": "; ".join(plan.weakness_ids),
            "limitation": plan.limitation,
            "alternative_evidence": plan.alternative_evidence,
            "planned_action": plan.planned_action,
            "complete": "1" if plan.complete else "0",
            "missing_parts": "; ".join(plan.missing_parts),
        })
    return rows


def render_qa_markdown(bank: QaBank) -> str:
    """渲染主产物：预期问题库 + 回答要点 + 预案 + 缺口清单。"""
    spec = spec_of(STEP_NUM)
    lines: list[str] = []
    lines.append(f"# {STEP_NUM:03d} 答辩问题库与回答要点（{SLUG}）")
    lines.append("")
    lines.append(f"> 职责：{spec.duty}；输入：{spec.inputs}；"
                 f"输出：{spec.outputs}")
    lines.append(f"> 验收：{spec.acceptance}")
    lines.append("")
    lines.append("## 0. 口径与边界")
    lines.append("")
    lines.append(f"- 数据来源：{bank.data_origin}；运行模式：{bank.mode}")
    lines.append(f"- 生成时间（UTC）：{bank.generated_at}")
    lines.append(f"- 题库指纹（SHA-256）：{bank.fingerprint}")
    lines.append(f"- 标记：`{HUMAN_REVIEW_TAG}`")
    lines.append(f"- {HUMAN_REVIEW_STATEMENT}")
    lines.append(f"- 标记：`{OFFLINE_UPSTREAM_TAG}`")
    lines.append("- 本程序不代写研究结论、不编造实验数据、不替人答辩；"
                 "回答要点与预案文本均来自研究者录入的输入材料。")
    lines.append("")
    lines.append("### 0.1 输入概览")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["关联稿件", bank.manuscript_ref or "未记录"],
         ["准备人", bank.prepared_by or "未记录"],
         ["答辩轮次", bank.defense_round or "未记录"],
         ["稿件要点数", len(bank.manuscript_points)],
         ["方法学要点数", len(bank.method_points)],
         ["弱点条数", len(bank.weaknesses)],
         ["问题条数", len(bank.questions)],
         ["预案条数", len(bank.plans)],
         ["覆盖差集条数", len(bank.gaps.uncovered_weaknesses)],
         ["缺口总条数", bank.gaps.gap_total()],
         ["加权覆盖指数", f"{bank.weighted_coverage_index:.4f}"],
         ["预案完备率", f"{bank.plan_complete_ratio:.4f}"],
         ["人工签署状态", _as_text(bank.signoff.get("status"))
          or SIGNOFF_PENDING],
         ["签署人", _as_text(bank.signoff.get("signed_by")) or "未记录"],
         ["签署时间", _as_text(bank.signoff.get("signed_at")) or "未记录"]],
    ))
    lines.append("")
    lines.append("### 0.2 回答立场分布")
    lines.append("")
    lines.append(io.markdown_table(
        ["立场", "题数", "说明"],
        [[ANSWER_KIND_LABELS.get(key, key),
          bank.answer_kind_counts.get(key, 0),
          "有据可答：正文与数据能直接支撑"
          if key == ANSWER_EVIDENCE else
          "承认不知道：必须成文给出受限因素、替代证据与计划补做"]
         for key in (ANSWER_EVIDENCE, ANSWER_ADMIT)],
    ))
    lines.append("")
    lines.append("## 1. 弱点覆盖矩阵（分母 = 弱点条数）")
    lines.append("")
    lines.append("判定口径：一条弱点被至少 1 道问题命中即记为已覆盖；"
                 "没有任何问题命中的弱点构成覆盖差集，差集非空即不合格。")
    lines.append("")
    lines.append(io.markdown_table(
        ["弱点编号", "类型", "严重度", "涉及章节", "命中题数", "命中问题",
         "是否覆盖", "最优先问题", "证据登记"],
        [[row.weakness_id, type_label(row.weakness_type),
          severity_label(row.severity), "; ".join(row.sections) or "未标注",
          row.question_total, "; ".join(row.question_ids) or "无",
          "是" if row.covered else "否", row.top_question_id or "无",
          "; ".join(row.evidence_refs) or "无"]
         for row in bank.coverage_rows],
    ))
    lines.append(f"- 覆盖差集：{bank.gaps.uncovered_weaknesses or '空'}")
    lines.append(f"- 已覆盖弱点 {len(bank.covered_weakness_ids())} / "
                 f"{len(bank.weaknesses)}")
    lines.append("")
    lines.append("## 2. 弱点类型分母与覆盖率")
    lines.append("")
    lines.append(io.markdown_table(
        ["类型", "分母（弱点数）", "已覆盖", "未覆盖", "相关题数", "覆盖率",
         "类型权重", "规格点名类型"],
        [[type_label(item.weakness_type), item.denominator,
          item.covered_total, item.uncovered_total, item.question_total,
          f"{item.coverage_ratio:.4f}", item.weight,
          "是" if item.mandatory else "否"]
         for item in bank.type_denominators],
    ))
    lines.append(f"- 加权覆盖指数（按类型权重加权）："
                 f"{bank.weighted_coverage_index:.4f}")
    lines.append(f"- 规格点名但输入未登记的类型："
                 f"{bank.gaps.missing_mandatory_types or '无'}")
    lines.append("")
    lines.append("### 2.1 严重度分布")
    lines.append("")
    lines.append(io.markdown_table(
        ["严重度", "权重", "弱点数", "命中题数"],
        [[severity_label(item.severity), item.weight, item.weakness_total,
          item.question_total] for item in bank.severity_buckets],
    ))
    lines.append("")
    lines.append("## 3. 优先答辩问题（按严重度与类型权重复算排序）")
    lines.append("")
    lines.append("分数 = 10 × 命中弱点的最高严重度权重 + 2 × 命中弱点的最高"
                 "类型权重 + 命中弱点数 + 命中方法学要点数；同分按问题编号升序。")
    lines.append("")
    for position, question_id in enumerate(bank.priority_order, 1):
        question = bank.question_by_id(question_id)
        if question is None:
            continue
        linked = [bank.weakness_by_id(item)
                  for item in question.weakness_ids]
        linked = [item for item in linked if item is not None]
        severity_text = "、".join(
            f"{item.weakness_id}（{type_label(item.weakness_type)}／"
            f"{severity_label(item.severity)}）" for item in linked) or "未指向弱点"
        lines.append(f"### 3.{position} {question.question_id}"
                     f"（分数 {question.score}）")
        lines.append("")
        lines.append(f"- 问题：{question.text}")
        lines.append(f"- 关联弱点：{severity_text}")
        lines.append(f"- 关联方法学要点："
                     f"{'; '.join(question.method_point_ids) or '无'}")
        lines.append(f"- 回答立场：{ANSWER_KIND_LABELS.get(question.answer_kind)}"
                     f"（判定依据：{_answer_kind_reason(bank, question.question_id)}）")
        if question.answer_points:
            lines.append("- 回答要点：")
            for point in question.answer_points:
                lines.append(f"  - {point}")
        else:
            lines.append("- 回答要点：未填写（已记入缺口清单）")
        if question.answer_kind == ANSWER_ADMIT:
            lines.append("- 答不知道预案：")
            lines.append(f"  - {PLAN_PART_LABELS[PLAN_LIMITS]}："
                         f"{question.fallback_plan.get(PLAN_LIMITS) or '未成文'}")
            lines.append(f"  - {PLAN_PART_LABELS[PLAN_ALTERNATIVE]}："
                         f"{question.fallback_plan.get(PLAN_ALTERNATIVE) or '未成文'}")
            lines.append(f"  - {PLAN_PART_LABELS[PLAN_ACTION]}："
                         f"{question.fallback_plan.get(PLAN_ACTION) or '未成文'}")
            if question.plan_missing_parts:
                lines.append("  - 缺失要素："
                             + "、".join(PLAN_PART_LABELS.get(part, part)
                                        for part in question.plan_missing_parts))
        lines.append("")
    lines.append("## 4. 承认不知道的预案清单")
    lines.append("")
    lines.append("成文标准：受限因素、替代证据、计划补做三要素齐全；"
                 "缺任一要素即视为预案未成文并记入缺口。")
    lines.append("")
    lines.append(io.markdown_table(
        ["问题编号", "关联弱点", "受限因素", "替代证据", "计划补做",
         "是否成文", "缺失要素"],
        [[plan.question_id, "; ".join(plan.weakness_ids) or "未指向弱点",
          plan.limitation or "未成文",
          plan.alternative_evidence or "未成文",
          plan.planned_action or "未成文",
          "是" if plan.complete else "否",
          "、".join(PLAN_PART_LABELS.get(part, part)
                    for part in plan.missing_parts) or "无"]
         for plan in bank.plans],
    ))
    lines.append(f"- 预案完备率：{bank.plan_complete_ratio:.4f}"
                 f"（{sum(1 for p in bank.plans if p.complete)}/{len(bank.plans)}）")
    lines.append("")
    lines.append("## 5. 缺口清单")
    lines.append("")
    gap_rows = [
        ("覆盖差集（未被任何问题命中）", bank.gaps.uncovered_weaknesses),
        ("孤立问题（未指向弱点或方法学要点）", bank.gaps.orphan_questions),
        ("承认不知道但预案未成文", bank.gaps.missing_plan_questions),
        ("没有回答要点的问题", bank.gaps.empty_answer_questions),
        ("悬空的弱点引用", bank.gaps.dangling_weakness_refs),
        ("悬空的方法学要点引用", bank.gaps.dangling_method_refs),
        ("类型未识别的弱点", bank.gaps.unknown_type_weaknesses),
        ("严重度未标注的弱点", bank.gaps.unspecified_severity_weaknesses),
        ("章节未在稿件要点中出现的弱点", bank.gaps.unknown_section_weaknesses),
        ("规格点名但未登记的类型", bank.gaps.missing_mandatory_types),
        ("完全重复的问题", bank.gaps.duplicate_questions),
        ("近重复的问题配对", bank.gaps.near_duplicate_pairs),
    ]
    lines.append(io.markdown_table(
        ["缺口类别", "条目", "条数"],
        [[name, "; ".join(items) if items else "无", len(items)]
         for name, items in gap_rows],
    ))
    lines.append(f"- 缺口总条数：{bank.gaps.gap_total()}")
    lines.append(f"- 阻断性缺口（覆盖差集 / 孤立问题 / 缺预案 / 悬空引用）："
                 f"{'无' if bank.gaps.is_clean() else '存在，见上表'}")
    lines.append("")
    lines.append("## 6. 上游交叉核对")
    lines.append("")
    upstream = _as_mapping(bank.upstream)
    cross = _as_mapping(upstream.get("cross_check"))
    lines.append(io.markdown_table(
        ["上游", "可用", "路径", "字节数", "SHA-256（前 16 位）", "说明"],
        [[_as_text(_as_mapping(upstream.get(key)).get("label")) or key,
          "是" if _as_bool(_as_mapping(upstream.get(key)).get("available"))
          else "否",
          _as_text(_as_mapping(upstream.get(key)).get("path")) or "不可用",
          _as_int(_as_mapping(upstream.get(key)).get("size_bytes"), 0),
          _as_text(_as_mapping(upstream.get(key)).get("sha256"))[:16] or "无",
          _as_text(_as_mapping(upstream.get(key)).get("detail"))
          or _as_text(_as_mapping(upstream.get(key)).get("reason"))
          or "无"]
         for key in sorted(upstream) if key.startswith("upstream_")],
    ))
    lines.append(f"- 条目数对照可执行：{cross.get('verifiable')}")
    lines.append(f"- 上游局限性条目数：{cross.get('limitations_entry_total')}"
                 f"；本步弱点数：{cross.get('weakness_total')}")
    lines.append(f"- 对照说明：{cross.get('detail', '')}")
    lines.append("")
    lines.append("## 7. 复现与边界声明")
    lines.append("")
    lines.append("```bash")
    lines.append(f"python -m research_agent run {STEP_NUM} --selftest")
    lines.append(f"python {spec.import_path} --self-test")
    lines.append("```")
    lines.append("")
    lines.append("1. 本程序不代写研究结论，不编造实验数据，不替人答辩。")
    lines.append("2. 回答要点与预案文本来自研究者录入的输入材料；"
                 "程序只做结构化、覆盖计算与缺口检出。")
    lines.append("3. 覆盖完整只说明每个弱点都被问到，不代表回答经得起追问。")
    lines.append("4. 上游 082 / 077 缺失时如实记为不可用，不以任何方式推断其内容。")
    lines.append("5. 自检模式使用标注 SYNTHETIC 的材料，其产物不是科研结论。")
    lines.append("6. 人工签署状态由答辩人本人确认，程序只记录确认事实。")
    lines.append("")
    return "\n".join(lines)


def _answer_kind_reason(bank: QaBank, question_id: str) -> str:
    """取问题的立场判定依据（从 question 对象上不再重复存储，改由清单复算）。"""
    question = bank.question_by_id(question_id)
    if question is None:
        return "未知"
    if question.answer_kind_explicit:
        return "显式声明"
    return "按回答要点推断"


def render_qa_json(bank: QaBank) -> dict[str, Any]:
    """结构化题库（JSON 载荷）。"""
    payload = bank.to_dict()
    payload["human_review_tag"] = HUMAN_REVIEW_TAG
    payload["upstream_tag"] = OFFLINE_UPSTREAM_TAG
    payload["disclaimers"] = [
        HUMAN_REVIEW_STATEMENT,
        "程序不代写研究结论，也不代替答辩人作答。",
        "覆盖完整只代表每个弱点都被提问覆盖，不代表回答质量已达标。",
        "上游 082 / 077 不可用时如实标注，不以任何方式推断其内容。",
        "自检产物携带 SYNTHETIC 声明，不是科研证据。",
    ]
    return payload


def render_verification_payload(bank: QaBank,
                                artifact_records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any]) -> dict[str, Any]:
    """核验记录：产物清单、复算结论与边界说明。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "artifact_count": len(artifact_records),
        "artifacts": [dict(item) for item in artifact_records],
        "recomputed": dict(recomputed),
        "requires_human": True,
        "human_review_tag": HUMAN_REVIEW_TAG,
        "upstream_tag": OFFLINE_UPSTREAM_TAG,
        "gap_total": bank.gaps.gap_total(),
        "weighted_coverage_index": bank.weighted_coverage_index,
        "plan_complete_ratio": bank.plan_complete_ratio,
        "note": ("本步只做弱点覆盖计算与缺口检出：没有代写结论、没有代替答辩、"
                 "没有伪造上游；覆盖结论可由本文件与产物复算得到。"),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测记录（写入产物目录，便于人工复看）。"""
    passed = sum(1 for case in cases if case.get("passed"))
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "cases": [dict(case) for case in cases],
    }


# ---------------------------------------------------------------------------
# 13. 组装题库
# ---------------------------------------------------------------------------


def build_bank(parsed: Mapping[str, Any],
               *,
               upstream: Mapping[str, Any] | None = None,
               min_questions: int = MIN_QUESTIONS_PER_WEAKNESS,
               near_duplicate_threshold: float = NEAR_DUPLICATE_THRESHOLD,
               generated_at: str = "",
               mode: str = "real",
               data_origin: str = DATA_ORIGIN_REAL) -> QaBank:
    """把解析结果装配成题库（覆盖计算全部在此完成）。"""
    weaknesses: list[Weakness] = list(parsed["weaknesses"])
    questions: list[DefenseQuestion] = list(parsed["questions"])
    manuscript_points: list[ManuscriptPoint] = list(parsed["manuscript_points"])
    method_points: list[MethodPoint] = list(parsed["method_points"])

    for question in questions:
        kind, _reason = infer_answer_kind(question)
        question.answer_kind = kind
        question.plan_missing_parts = (validate_fallback_plan(question)
                                       if kind == ANSWER_ADMIT else [])
        question.plan_complete = (kind == ANSWER_EVIDENCE
                                  or not question.plan_missing_parts)

    weakness_index = {item.weakness_id: item for item in weaknesses}
    coverage_rows = build_coverage_matrix(
        weaknesses, questions, min_questions=min_questions)
    denominators = compute_type_denominators(
        weaknesses, questions, coverage_rows)
    buckets = compute_severity_buckets(weaknesses, questions)
    plans = build_plan_rows(questions)
    gaps = collect_gaps(
        weaknesses, questions, coverage_rows, manuscript_points,
        method_points,
        min_questions=min_questions,
        near_duplicate_threshold=near_duplicate_threshold)
    order = assign_priority(questions, weakness_index)

    rank_map = {question_id: index + 1
                for index, question_id in enumerate(order)}
    for row in coverage_rows:
        if not row.question_ids:
            continue
        row.top_question_id = min(
            row.question_ids,
            key=lambda qid: (rank_map.get(qid, 10 ** 6), qid),
        )

    upstream_info = dict(upstream or {})
    upstream_info["cross_check"] = cross_check_upstream(
        upstream_info, len(weaknesses), len(plans))

    bank = QaBank(
        manuscript_ref=parsed["manuscript_ref"],
        prepared_by=parsed["prepared_by"],
        defense_round=parsed["defense_round"],
        manuscript_points=manuscript_points,
        method_points=method_points,
        weaknesses=weaknesses,
        questions=questions,
        coverage_rows=coverage_rows,
        type_denominators=denominators,
        severity_buckets=buckets,
        plans=plans,
        gaps=gaps,
        priority_order=order,
        answer_kind_counts={
            ANSWER_EVIDENCE: sum(1 for q in questions
                                 if q.answer_kind == ANSWER_EVIDENCE),
            ANSWER_ADMIT: sum(1 for q in questions
                              if q.answer_kind == ANSWER_ADMIT),
        },
        weighted_coverage_index=compute_weighted_coverage_index(denominators),
        plan_complete_ratio=compute_plan_complete_ratio(plans),
        upstream=upstream_info,
        signoff=dict(parsed["signoff"]),
        generated_at=generated_at or io.utc_now_iso(),
        mode=mode,
        data_origin=data_origin,
    )
    bank.fingerprint = sha256_obj({
        "weaknesses": [item.to_dict() for item in weaknesses],
        "questions": [item.to_dict() for item in questions],
        "coverage_matrix": [row.to_dict() for row in coverage_rows],
        "type_denominators": [item.to_dict() for item in denominators],
        "fallback_plans": [item.to_dict() for item in plans],
        "gaps": gaps.to_dict(),
        "priority_order": list(order),
    })
    return bank


# ---------------------------------------------------------------------------
# 14. 输入装载
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """读取录入的答辩准备材料；缺文件由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，"
            f"收到 {type(payload).__name__}")
    return {str(key): value for key, value in payload.items()}


# ---------------------------------------------------------------------------
# 15. 内嵌自测
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any,
          *, tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测用例记录；比较失败时 actual/expected 原样保留。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)) \
            and not isinstance(actual, bool) and not isinstance(expected, bool):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = bool(actual == expected)
    return {
        "name": name,
        "passed": passed,
        "actual": _safe_value(actual),
        "expected": _safe_value(expected),
    }


def _safe_value(value: Any) -> Any:
    """把值折成可 JSON 序列化的形式；容器递归处理，标量用 repr 兜底。"""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Mapping):
        return {str(key): _safe_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe_value(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted(str(item) for item in value)
    return repr(value)


def _expect_raises(name: str, exc_type: type[BaseException],
                   call: Callable[[], Any]) -> dict[str, Any]:
    """断言调用抛出指定异常；类型不符时如实记录实际类型。"""
    actual = "no_error"
    try:
        call()
    except exc_type as exc:
        actual = type(exc).__name__
    except Exception as exc:  # noqa: BLE001 - 自测需要记录实际抛出的类型
        actual = f"unexpected:{type(exc).__name__}"
    return {
        "name": name,
        "passed": actual == exc_type.__name__,
        "actual": actual,
        "expected": exc_type.__name__,
    }


def _deep_copy(value: Any) -> Any:
    """自测内部的深拷贝：只处理 JSON 结构，保证分支用例互不污染。"""
    if isinstance(value, dict):
        return {key: _deep_copy(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_deep_copy(item) for item in value]
    return value


def _synthetic_pack() -> dict[str, Any]:
    """自检用合成材料（仅用于 self_test，不写盘、不作为研究证据）。"""
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "evidence_origin": DATA_ORIGIN_SELFTEST,
        "manuscript_ref": "SYN-DRAFT-0001",
        "prepared_by": "synthetic-preparer",
        "defense_round": "synthetic-round-1",
        "manuscript_points": [
            {"point_id": "MP-01", "section": "3.1", "kind": "design",
             "statement": "合成稿件要点：设计层面的陈述点，仅用于结构校验。"},
            {"point_id": "MP-02", "section": "4.2", "kind": "analysis",
             "statement": "合成稿件要点：分析层面的陈述点，仅用于结构校验。"},
            {"point_id": "MP-03", "section": "4.3", "kind": "result",
             "statement": "合成稿件要点：结果层面的陈述点，仅用于结构校验。"},
        ],
        "method_points": [
            {"point_id": "M-01", "topic": "synthetic-topic-a",
             "statement": "合成方法学要点：口径一，仅用于结构校验。",
             "sections": ["3.1"]},
            {"point_id": "M-02", "topic": "synthetic-topic-b",
             "statement": "合成方法学要点：口径二，仅用于结构校验。",
             "sections": ["4.2"]},
            {"point_id": "M-03", "topic": "synthetic-topic-c",
             "statement": "合成方法学要点：口径三，仅用于结构校验。",
             "sections": ["4.3"]},
        ],
        "weaknesses": [
            {"weakness_id": "W-01", "weakness_type": "未复算",
             "sections": ["3.1"], "severity": "critical",
             "description": "合成弱点：关键中间量的复算步骤未在稿件中给出。",
             "evidence_refs": ["EV-01"]},
            {"weakness_id": "W-02", "weakness_type": "矛盾",
             "sections": ["3.1"], "severity": "high",
             "description": "合成弱点：与稿件另一处的表述方向相反。",
             "evidence_refs": ["EV-02"]},
            {"weakness_id": "W-03", "weakness_type": "阴性结果",
             "sections": ["4.2"], "severity": "high",
             "description": "合成弱点：一项检验未给出方向性读数。",
             "evidence_refs": ["EV-03"]},
            {"weakness_id": "W-04", "weakness_type": "缺基线",
             "sections": ["4.2"], "severity": "critical",
             "description": "合成弱点：缺少对照臂，比较缺少参照。",
             "evidence_refs": ["EV-04"]},
            {"weakness_id": "W-05", "weakness_type": "样本不足",
             "sections": ["4.2"], "severity": "medium",
             "description": "合成弱点：子集上的样本规模受限。",
             "evidence_refs": ["EV-05"]},
            {"weakness_id": "W-06", "weakness_type": "过度推广",
             "sections": ["3.1"], "severity": "low",
             "description": "合成弱点：结论表述范围宽于材料覆盖范围。",
             "evidence_refs": ["EV-06"]},
        ],
        "questions": [
            {"question_id": "Q-01",
             "text": "合成问题：关于关键中间量复算步骤如何补做的追问。",
             "weakness_ids": ["W-01"], "method_point_ids": ["M-01"],
             "answer_kind": "承认不知道",
             "answer_points": ["合成回答要点：复算流程已在附录模板中固定。"],
             "fallback_plan": {
                 "limitation": "合成受限因素：该复算受限于当前可得的记录范围。",
                 "alternative_evidence": "合成替代证据：以附录中的留一法结果作为替代。",
                 "planned_action": "合成计划补做：在答辩后按既定脚本重跑该复算。"}},
            {"question_id": "Q-02",
             "text": "合成问题：关于稿件两处表述方向相反如何解释的追问。",
             "weakness_ids": ["W-02"], "method_point_ids": [],
             "answer_kind": "有据可答",
             "answer_points": ["合成回答要点：两处讨论的是不同阶段的量。"]},
            {"question_id": "Q-03",
             "text": "合成问题：关于未给出方向性读数的那项检验如何解释的追问。",
             "weakness_ids": ["W-03"], "method_point_ids": [],
             "answer_kind": "承认不知道",
             "answer_points": ["合成回答要点：该检验的方向性读数尚未在稿件中登记。"],
             "fallback_plan": {
                 "limitation": "合成受限因素：该读数受限于当前的数据留存口径。",
                 "alternative_evidence": "合成替代证据：以区间的完整覆盖作为替代陈述。",
                 "planned_action": "合成计划补做：补跑该检验并把区间写入修订稿。"}},
            {"question_id": "Q-04",
             "text": "合成问题：关于缺少对照臂时比较如何成立的追问。",
             "weakness_ids": ["W-04"], "method_point_ids": ["M-02"],
             "answer_kind": "有据可答",
             "answer_points": ["合成回答要点：比较以同期基线读数作为参照。"]},
            {"question_id": "Q-05",
             "text": "合成问题：关于子集样本规模受限如何处理的追问。",
             "weakness_ids": ["W-05"], "method_point_ids": [],
             "answer_kind": "有据可答",
             "answer_points": ["合成回答要点：受限范围已在稿件中写明。"]},
            {"question_id": "Q-06",
             "text": "合成问题：关于结论表述范围如何收窄的追问。",
             "weakness_ids": ["W-06"], "method_point_ids": [],
             "answer_kind": "承认不知道",
             "answer_points": ["合成回答要点：外推边界尚未写成统一口径。"],
             "fallback_plan": {
                 "limitation": "合成受限因素：外推边界受限于已覆盖的构念层级。",
                 "alternative_evidence": "合成替代证据：以已覆盖层级的结果作为替代陈述。",
                 "planned_action": "合成计划补做：在修订稿中按层级逐条改写表述。"}},
            {"question_id": "Q-07",
             "text": "合成问题：复算步骤补做后结论是否仍成立的追问。",
             "weakness_ids": ["W-01"], "method_point_ids": ["M-01"],
             "answer_kind": "有据可答",
             "answer_points": ["合成回答要点：复算脚本与主分析共用同一份配置。"]},
            {"question_id": "Q-08",
             "text": "合成问题：缺少对照臂后如何重新界定比较口径的追问。",
             "weakness_ids": ["W-04"], "method_point_ids": ["M-02"],
             "answer_kind": "有据可答",
             "answer_points": ["合成回答要点：口径以同期基线读数重新界定。"]},
        ],
        "signoff": {
            "status": "pending",
            "signed_by": "",
            "signed_at": "",
            "note": "等待答辩人本人复核后签署。",
        },
    }


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：文本与相似度内核（已知参考值）、类型/严重度/立场归一化、
    覆盖矩阵与类型分母计算、覆盖差集检出、孤立问题与悬空引用检出、
    预案三要素完备性判定、优先级分数与排序稳定性、数据模型往返、
    上游 Markdown/PDF 解析、产物渲染与缺口清单。
    """
    cases: list[dict[str, Any]] = []

    # ---- A. 文本内核（已知参考值） ----
    cases.append(_case("levenshtein_known", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_equal", levenshtein("same", "same"), 0))
    cases.append(_case("levenshtein_empty_left", levenshtein("", "abc"), 3))
    cases.append(_case("jaro_winkler_martha",
                       _round(jaro_winkler("MARTHA", "MARHTA")), 0.9611))
    cases.append(_case("jaro_winkler_identical",
                       _round(jaro_winkler("abc", "abc")), 1.0))
    cases.append(_case("jaro_similarity_disjoint",
                       _round(jaro_similarity("abc", "xyz")), 0.0))
    cases.append(_case("token_jaccard_identical",
                       _round(token_jaccard("合成要点", "合成要点")), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       _round(token_jaccard("alpha", "omega")), 0.0))
    cases.append(_case("normalize_space_collapses",
                       normalize_space("  a \n\t b  "), "a b"))
    cases.append(_case("normalize_key_strips_punct",
                       normalize_key("W-01"), "w01"))
    cases.append(_case("tokenize_mixed",
                       tokenize("Synth 作者 A"), ["synth", "作", "者", "a"]))
    cases.append(_case("sha256_text_known",
                       sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_obj_key_order_invariant",
                       sha256_obj({"a": 1, "b": 2}) == sha256_obj(
                           {"b": 2, "a": 1}), True))
    cases.append(_case("coverage_ratio_zero_denominator",
                       _coverage_ratio(3, 0), 0.0))
    cases.append(_case("coverage_ratio_known",
                       _coverage_ratio(3, 4), 0.75))

    # ---- B. 枚举归一化 ----
    cases.append(_case("normalize_type_chinese",
                       normalize_type("未复算")[0], TYPE_UNCALCULATED))
    cases.append(_case("normalize_type_english",
                       normalize_type("missing_baseline")[0],
                       TYPE_MISSING_BASELINE))
    cases.append(_case("normalize_type_negative_alias",
                       normalize_type("阴性")[0], TYPE_NEGATIVE))
    cases.append(_case("normalize_type_unknown_falls_to_other",
                       normalize_type("无法归类的问题")[0], TYPE_OTHER))
    cases.append(_case("normalize_type_unknown_flag",
                       normalize_type("无法归类的问题")[1], False))
    cases.append(_case("normalize_severity_chinese",
                       normalize_severity("高")[0], SEV_HIGH))
    cases.append(_case("normalize_severity_unknown",
                       normalize_severity("特别高")[0], SEV_UNSPECIFIED))
    cases.append(_case("severity_weight_critical",
                       severity_weight(SEV_CRITICAL), 4))
    cases.append(_case("severity_weight_unspecified",
                       severity_weight(SEV_UNSPECIFIED), 1))
    cases.append(_case("type_weight_uncalculated",
                       type_weight(TYPE_UNCALCULATED), 3))
    cases.append(_case("type_weight_other", type_weight(TYPE_OTHER), 1))
    cases.append(_case("severity_rank_order",
                       severity_rank(SEV_CRITICAL) < severity_rank(SEV_LOW),
                       True))
    cases.append(_case("normalize_answer_kind_chinese",
                       normalize_answer_kind("承认不知道")[0], ANSWER_ADMIT))
    cases.append(_case("normalize_answer_kind_evidence",
                       normalize_answer_kind("有据可答")[0], ANSWER_EVIDENCE))
    cases.append(_case("normalize_answer_kind_absent",
                       normalize_answer_kind("")[1], False))

    # ---- C. 数据模型往返 ----
    pack = _synthetic_pack()
    parsed = parse_input(pack)
    cases.append(_case("parse_weakness_count",
                       len(parsed["weaknesses"]), 6))
    cases.append(_case("parse_question_count",
                       len(parsed["questions"]), 8))
    cases.append(_case("parse_method_point_count",
                       len(parsed["method_points"]), 3))
    cases.append(_case("parse_manuscript_point_count",
                       len(parsed["manuscript_points"]), 3))
    cases.append(_case("parse_synthetic_flag", parsed["synthetic"], True))
    cases.append(_case("parse_notice_kept",
                       parsed["notice"], SELFTEST_NOTICE))
    cases.append(_case("weakness_roundtrip", Weakness.from_dict(
        parsed["weaknesses"][0].to_dict()).to_dict(),
        parsed["weaknesses"][0].to_dict()))
    cases.append(_case("question_roundtrip", DefenseQuestion.from_dict(
        parsed["questions"][0].to_dict()).to_dict(),
        parsed["questions"][0].to_dict()))
    cases.append(_case("manuscript_point_roundtrip", ManuscriptPoint.from_dict(
        parsed["manuscript_points"][0].to_dict()).to_dict(),
        parsed["manuscript_points"][0].to_dict()))
    cases.append(_case("method_point_roundtrip", MethodPoint.from_dict(
        parsed["method_points"][0].to_dict()).to_dict(),
        parsed["method_points"][0].to_dict()))
    cases.append(_case("coverage_row_roundtrip", CoverageRow.from_dict(
        {"weakness_id": "W-1", "covered": True}).to_dict(),
        {"weakness_id": "W-1", "weakness_type": TYPE_OTHER,
         "weakness_type_label": type_label(TYPE_OTHER),
         "severity": SEV_UNSPECIFIED, "severity_label": severity_label(
             SEV_UNSPECIFIED), "sections": [], "question_total": 0,
         "question_ids": [], "covered": True, "top_question_id": "",
         "evidence_refs": [], "description": ""}))
    cases.append(_case("plan_row_roundtrip", PlanRow.from_dict(
        {"question_id": "Q-1", "complete": True}).to_dict(),
        {"question_id": "Q-1", "weakness_ids": [], "limitation": "",
         "alternative_evidence": "", "planned_action": "", "complete": True,
         "missing_parts": []}))
    cases.append(_case("gap_report_roundtrip", GapReport.from_dict(
        {"uncovered_weaknesses": ["W-1"]}).to_dict(),
        {"uncovered_weaknesses": ["W-1"], "orphan_questions": [],
         "missing_plan_questions": [], "empty_answer_questions": [],
         "dangling_weakness_refs": [], "dangling_method_refs": [],
         "unknown_type_weaknesses": [],
         "unspecified_severity_weaknesses": [],
         "unknown_section_weaknesses": [], "missing_mandatory_types": [],
         "duplicate_questions": [], "near_duplicate_pairs": [],
         "gap_total": 1}))

    # ---- D. 覆盖矩阵与类型分母 ----
    bank = build_bank(parsed, generated_at="2026-11-16T00:00:00+00:00",
                      mode="selftest", data_origin=DATA_ORIGIN_SELFTEST)
    cases.append(_case("bank_coverage_rows",
                       len(bank.coverage_rows), 6))
    cases.append(_case("bank_all_covered", bank.uncovered_weakness_ids(), []))
    cases.append(_case("bank_coverage_ratio_all_one",
                       [item.coverage_ratio for item in bank.type_denominators],
                       [1.0] * len(bank.type_denominators)))
    cases.append(_case("bank_type_denominators_total",
                       sum(item.denominator
                           for item in bank.type_denominators), 6))
    cases.append(_case("bank_mandatory_types_present",
                       detect_missing_mandatory_types(bank.weaknesses), []))
    cases.append(_case("bank_weighted_index_one",
                       bank.weighted_coverage_index, 1.0))
    cases.append(_case("bank_type_denominator_each_one",
                       [item.denominator
                        for item in bank.type_denominators], [1] * 6))
    cases.append(_case("bank_plan_total", len(bank.plans), 3))
    cases.append(_case("bank_plan_ratio_one", bank.plan_complete_ratio, 1.0))
    cases.append(_case("bank_answer_kind_counts",
                       bank.answer_kind_counts,
                       {ANSWER_EVIDENCE: 5, ANSWER_ADMIT: 3}))
    cases.append(_case("bank_priority_order_head",
                       bank.priority_order[0], "Q-01"))
    cases.append(_case("bank_priority_order_length",
                       len(bank.priority_order), 8))
    cases.append(_case("bank_gap_clean", bank.gaps.is_clean(), True))
    cases.append(_case("bank_fingerprint_length", len(bank.fingerprint), 64))
    cases.append(_case("bank_coverage_row_covered_flags",
                       [row.covered for row in bank.coverage_rows],
                       [True] * 6))

    # ---- E. 覆盖差集检出（弱点未被提问） ----
    orphan_pack = _deep_copy(pack)
    orphan_pack["questions"] = [q for q in orphan_pack["questions"]
                                if "W-03" not in q["weakness_ids"]]
    orphan_bank = build_bank(parse_input(orphan_pack))
    cases.append(_case("coverage_gap_detected",
                       orphan_bank.uncovered_weakness_ids(), ["W-03"]))
    cases.append(_case("coverage_gap_denominator_kept",
                       [item.denominator for item
                        in orphan_bank.type_denominators
                        if item.weakness_type == TYPE_NEGATIVE], [1]))
    cases.append(_case("coverage_gap_ratio_below_one",
                       [item.coverage_ratio for item
                        in orphan_bank.type_denominators
                        if item.weakness_type == TYPE_NEGATIVE], [0.0]))
    cases.append(_case("coverage_gap_index_below_one",
                       orphan_bank.weighted_coverage_index < 1.0, True))
    cases.append(_case("coverage_gap_not_clean",
                       orphan_bank.gaps.is_clean(), False))

    # ---- F. 孤立问题与悬空引用检出 ----
    isolated_pack = _deep_copy(pack)
    isolated_pack["questions"][0]["weakness_ids"] = []
    isolated_pack["questions"][0]["method_point_ids"] = []
    isolated_bank = build_bank(parse_input(isolated_pack))
    cases.append(_case("orphan_question_detected",
                       isolated_bank.gaps.orphan_questions, ["Q-01"]))
    dangling_pack = _deep_copy(pack)
    dangling_pack["questions"][0]["weakness_ids"] = ["W-99"]
    dangling_bank = build_bank(parse_input(dangling_pack))
    cases.append(_case("dangling_ref_detected",
                       dangling_bank.gaps.dangling_weakness_refs,
                       ["Q-01->W-99"]))
    cases.append(_case("dangling_ref_not_clean",
                       dangling_bank.gaps.is_clean(), False))
    cases.append(_case("dangling_ref_not_counted_as_weakness",
                       "W-99" in [row.weakness_id
                                  for row in dangling_bank.coverage_rows],
                       False))
    cases.append(_case("dangling_ref_leaves_other_weakness_covered",
                       "W-01" in dangling_bank.covered_weakness_ids(), True))

    # ---- G. 预案三要素完备性 ----
    planless_pack = _deep_copy(pack)
    planless_pack["questions"][0]["fallback_plan"].pop("planned_action")
    planless_bank = build_bank(parse_input(planless_pack))
    cases.append(_case("missing_plan_detected",
                       planless_bank.gaps.missing_plan_questions, ["Q-01"]))
    cases.append(_case("missing_plan_parts",
                       planless_bank.plans[0].missing_parts, ["planned_action"]))
    cases.append(_case("missing_plan_ratio_below_one",
                       planless_bank.plan_complete_ratio < 1.0, True))
    cases.append(_case("missing_plan_row_incomplete",
                       planless_bank.plans[0].complete, False))
    full_plan = DefenseQuestion.from_dict({
        "question_id": "QX", "text": "t", "answer_kind": "承认不知道",
        "fallback_plan": {"limitation": "a", "alternative_evidence": "b",
                          "planned_action": "c"}})
    cases.append(_case("plan_validation_complete",
                       validate_fallback_plan(full_plan), []))
    cases.append(_case("plan_validation_missing_two",
                       sorted(validate_fallback_plan(
                           DefenseQuestion.from_dict({
                               "question_id": "QY", "text": "t"}))),
                       ["alternative_evidence", "limitation", "planned_action"]))

    # ---- H. 回答立场判定 ----
    inferred = DefenseQuestion.from_dict({
        "question_id": "QI", "text": "t",
        "answer_points": ["这一点目前无法回答，需要补数据。"]})
    cases.append(_case("answer_kind_inferred_admit",
                       infer_answer_kind(inferred)[0], ANSWER_ADMIT))
    cases.append(_case("answer_kind_inference_reason_kept",
                       "推断" in infer_answer_kind(inferred)[1], True))
    normal = DefenseQuestion.from_dict({
        "question_id": "QN", "text": "t",
        "answer_points": ["这一点在稿件第 3 节有对应说明。"]})
    cases.append(_case("answer_kind_inferred_evidence",
                       infer_answer_kind(normal)[0], ANSWER_EVIDENCE))
    explicit = DefenseQuestion.from_dict({
        "question_id": "QE", "text": "t", "answer_kind": "承认不知道"})
    cases.append(_case("answer_kind_explicit_wins",
                       infer_answer_kind(explicit)[0], ANSWER_ADMIT))
    cases.append(_case("answer_kind_explicit_reason",
                       infer_answer_kind(explicit)[1], "显式声明"))

    # ---- I. 优先级复算与排序 ----
    index = {w.weakness_id: w for w in bank.weaknesses}
    cases.append(_case("priority_score_known",
                       compute_priority(bank.question_by_id("Q-07"), index),
                       48))
    cases.append(_case("priority_score_low_severity",
                       compute_priority(bank.question_by_id("Q-05"), index), 25))
    cases.append(_case("priority_order_stable",
                       rank_questions(bank.questions, index),
                       bank.priority_order))
    cases.append(_case("priority_rank_assigned",
                       bank.question_by_id("Q-07").priority_rank, 3))
    cases.append(_case("priority_tie_break_by_id",
                       bank.priority_order[1], "Q-04"))
    cases.append(_case("priority_descending_scores",
                       all(
                           bank.question_by_id(first).score
                           >= bank.question_by_id(second).score
                           for first, second in zip(bank.priority_order,
                                                    bank.priority_order[1:])),
                       True))

    # ---- J. 重复问题检出 ----
    dup_pack = _deep_copy(pack)
    dup_pack["questions"][7]["text"] = dup_pack["questions"][6]["text"]
    dup_bank = build_bank(parse_input(dup_pack))
    cases.append(_case("duplicate_question_detected",
                       dup_bank.gaps.duplicate_questions, ["Q-08"]))
    cases.append(_case("near_duplicate_detected",
                       len(dup_bank.gaps.near_duplicate_pairs) >= 1, True))

    # ---- K. 章节与类型提示 ----
    unknown_section_pack = _deep_copy(pack)
    unknown_section_pack["weaknesses"][0]["sections"] = ["9.9"]
    unknown_section_bank = build_bank(parse_input(unknown_section_pack))
    cases.append(_case("unknown_section_detected",
                       unknown_section_bank.gaps.unknown_section_weaknesses,
                       ["W-01"]))
    unknown_type_pack = _deep_copy(pack)
    unknown_type_pack["weaknesses"][0]["weakness_type"] = "无从归类"
    unknown_type_bank = build_bank(parse_input(unknown_type_pack))
    cases.append(_case("unknown_type_flagged",
                       unknown_type_bank.gaps.unknown_type_weaknesses, ["W-01"]))
    cases.append(_case("unknown_type_goes_to_other",
                       unknown_type_bank.weaknesses[0].weakness_type, TYPE_OTHER))
    unspecified_severity_pack = _deep_copy(pack)
    unspecified_severity_pack["weaknesses"][0]["severity"] = ""
    unspecified_bank = build_bank(parse_input(unspecified_severity_pack))
    cases.append(_case("unspecified_severity_flagged",
                       unspecified_bank.gaps.unspecified_severity_weaknesses,
                       ["W-01"]))

    # ---- L. 输入不合规分支 ----
    duplicate_weakness = _deep_copy(pack)
    duplicate_weakness["weaknesses"][1]["weakness_id"] = "W-01"
    cases.append(_expect_raises(
        "duplicate_weakness_id_raises", WeaknessReferenceError,
        lambda: parse_input(duplicate_weakness)))
    missing_weakness_id = _deep_copy(pack)
    missing_weakness_id["weaknesses"][0].pop("weakness_id")
    cases.append(_expect_raises(
        "missing_weakness_id_raises", WeaknessReferenceError,
        lambda: parse_input(missing_weakness_id)))
    empty_weaknesses = _deep_copy(pack)
    empty_weaknesses["weaknesses"] = []
    cases.append(_expect_raises(
        "empty_weaknesses_raises", DefenseSchemaError,
        lambda: parse_input(empty_weaknesses)))
    duplicate_question = _deep_copy(pack)
    duplicate_question["questions"][1]["question_id"] = "Q-01"
    cases.append(_expect_raises(
        "duplicate_question_id_raises", QuestionStructureError,
        lambda: parse_input(duplicate_question)))
    missing_question_text = _deep_copy(pack)
    missing_question_text["questions"][0]["text"] = ""
    cases.append(_expect_raises(
        "missing_question_text_raises", QuestionStructureError,
        lambda: parse_input(missing_question_text)))
    empty_questions = _deep_copy(pack)
    empty_questions["questions"] = []
    cases.append(_expect_raises(
        "empty_questions_raises", QuestionStructureError,
        lambda: parse_input(empty_questions)))
    bad_root = _deep_copy(pack)
    cases.append(_expect_raises(
        "non_mapping_root_raises", DefenseSchemaError,
        lambda: parse_input([1, 2, 3])))

    # ---- M. 上游解析 ----
    sample_lim = ("## 1. 样本局限\n\n### 1.1 SL1 · 高\n\n内容\n\n"
                  "### 1.2 SL2 · 中\n\n内容\n\n## 2. 范围局限\n\n"
                  "### 2.1 SL3 · 低\n\n内容\n")
    parsed_lim = parse_limitations_markdown(sample_lim)
    cases.append(_case("limitations_entry_total",
                       parsed_lim["entry_total"], 3))
    cases.append(_case("limitations_category_total",
                       parsed_lim["category_total"], 2))
    cases.append(_case("limitations_entry_ids",
                       parsed_lim["entry_ids"], ["SL1", "SL2", "SL3"]))
    cases.append(_case("limitations_byte_length",
                       parsed_lim["byte_length"],
                       len(sample_lim.encode("utf-8"))))
    cases.append(_case("pdf_page_count_known",
                       count_pdf_pages(b"/Type /Pages /Kids [] /Type /Page "
                                       b"/Type /Page /Type /Page"), 3))
    cases.append(_case("pdf_page_count_ignores_pages_node",
                       count_pdf_pages(b"/Type /Pages /Count 0"), 0))
    cross_absent = cross_check_upstream({}, 6, 3)
    cases.append(_case("cross_unavailable_not_verifiable",
                       cross_absent["verifiable"], False))
    cases.append(_case("cross_unavailable_no_missing_claim",
                       cross_absent["counts_compared"], False))
    cross_present = cross_check_upstream({
        "upstream_077": {"available": True, "entry_total": 8,
                         "category_total": 4}}, 6, 3)
    cases.append(_case("cross_available_verifiable",
                       cross_present["verifiable"], True))
    cases.append(_case("cross_available_counts_compared",
                       cross_present["counts_compared"], True))
    cases.append(_case("cross_available_entry_total",
                       cross_present["limitations_entry_total"], 8))

    # ---- N. 产物渲染 ----
    markdown = render_qa_markdown(bank)
    cases.append(_case("markdown_has_title",
                       "# 091 答辩问题库与回答要点" in markdown, True))
    cases.append(_case("markdown_has_human_tag",
                       HUMAN_REVIEW_TAG in markdown, True))
    cases.append(_case("markdown_has_upstream_tag",
                       OFFLINE_UPSTREAM_TAG in markdown, True))
    cases.append(_case("markdown_has_all_question_ids",
                       all(item["question_id"] in markdown
                           for item in pack["questions"]), True))
    cases.append(_case("markdown_has_all_weakness_ids",
                       all(item["weakness_id"] in markdown
                           for item in pack["weaknesses"]), True))
    cases.append(_case("markdown_has_coverage_section",
                       "弱点覆盖矩阵" in markdown, True))
    cases.append(_case("markdown_has_denominator_section",
                       "弱点类型分母与覆盖率" in markdown, True))
    cases.append(_case("markdown_has_plan_section",
                       "承认不知道的预案清单" in markdown, True))
    cases.append(_case("markdown_has_gap_section",
                       "缺口清单" in markdown, True))
    cases.append(_case("markdown_has_boundary_statement",
                       HUMAN_REVIEW_STATEMENT in markdown, True))
    cases.append(_case("markdown_free_of_fill_in_markers",
                       bool(PLACEHOLDER_RE.search(markdown)), False))
    payload = render_qa_json(bank)
    cases.append(_case("json_has_counts",
                       payload["counts"]["weakness_total"], 6))
    cases.append(_case("json_has_fingerprint_length",
                       len(payload["fingerprint"]), 64))
    cases.append(_case("json_has_disclaimers",
                       len(payload["disclaimers"]) >= 4, True))
    cases.append(_case("json_roundtrip_bank",
                       QaBank.from_dict(payload).weaknesses[0].to_dict(),
                       bank.weaknesses[0].to_dict()))
    cases.append(_case("json_roundtrip_gap_total",
                       QaBank.from_dict(payload).gaps.gap_total(),
                       bank.gaps.gap_total()))
    coverage_rows = render_coverage_rows(bank)
    cases.append(_case("coverage_csv_row_count",
                       len(coverage_rows), len(bank.weaknesses)))
    cases.append(_case("coverage_csv_covered_flag",
                       coverage_rows[0]["covered"], "1"))
    plan_rows = render_plan_rows(bank)
    cases.append(_case("plan_csv_row_count", len(plan_rows), len(bank.plans)))
    cases.append(_case("plan_csv_complete_flag",
                       plan_rows[0]["complete"], "1"))
    cases.append(_case("plan_csv_has_three_parts",
                       all(plan_rows[0][key] for key in
                           ("limitation", "alternative_evidence",
                            "planned_action")), True))
    verification = render_verification_payload(bank, [{"path": "x"}], {})
    cases.append(_case("verification_artifact_count",
                       verification["artifact_count"], 1))
    cases.append(_case("verification_requires_human",
                       verification["requires_human"], True))
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload(
                           [{"name": "x", "passed": True}])["passed"], 1))
    return cases


# ---------------------------------------------------------------------------
# 16. 步骤类
# ---------------------------------------------------------------------------


class Step091(Step):
    """091 defense_prep_v1：弱点覆盖计算与答辩问题库生成（人工闸门步骤）。"""

    SPEC_NUM = 91  # 与 steps_data.py 的 num=91 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把稿件要点、方法学要点与弱点清单转成可复算的答辩问题库："
        "以弱点类型为分母建立覆盖矩阵并计算覆盖差集，检出孤立问题与悬空引用，"
        "把回答要点分为「有据可答」与「承认不知道」并要求后者成文写出受限因素、"
        "替代证据与计划补做三要素预案，按严重度与类型权重复算分数给出优先"
        "答辩问题排序，输出题库 Markdown、结构化 JSON、覆盖矩阵 CSV 与预案清单。"
        "本步不代写结论、不编数据、不替人答辩。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.parsed: dict[str, Any] = {}
        self.bank: QaBank | None = None
        self.upstream: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []
        self.recomputed: dict[str, Any] = {}

    def run(self) -> StepResult:
        """装载 → 覆盖计算 → 写产物。"""
        self.ctx.event("load_input", name=INPUT_NAME, requires_human=True,
                       upstreams=[UPSTREAM_DRAFT, UPSTREAM_LIMITATIONS])
        payload = load_input(self.ctx)
        self.upstream = read_upstream(self.ctx)
        min_questions = int(self.ctx.config_value(
            MIN_QUESTIONS_PER_WEAKNESS_KEY, MIN_QUESTIONS_PER_WEAKNESS))
        near_threshold = float(self.ctx.config_value(
            NEAR_DUPLICATE_THRESHOLD_KEY, NEAR_DUPLICATE_THRESHOLD))
        self.parsed = parse_input(payload)
        data_origin = (DATA_ORIGIN_SELFTEST if self.ctx.is_selftest
                       else DATA_ORIGIN_REAL)
        self.bank = build_bank(
            self.parsed,
            upstream=self.upstream,
            min_questions=min_questions,
            near_duplicate_threshold=near_threshold,
            generated_at=io.utc_now_iso(),
            mode=self.ctx.mode,
            data_origin=data_origin)
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        """写出全部产物并回填结果。"""
        bank = self.bank
        if bank is None:
            raise CoverageComputationError("题库未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []
        written.append(store.write_text(ARTIFACT_MAIN, render_qa_markdown(bank)))
        written.append(store.write_json(ARTIFACT_JSON, render_qa_json(bank)))
        written.append(store.write_csv(
            ARTIFACT_COVERAGE_CSV, render_coverage_rows(bank),
            ("weakness_id", "weakness_type", "weakness_type_label",
             "severity", "severity_label", "sections", "question_total",
             "question_ids", "covered", "top_question_id", "evidence_refs",
             "description")))
        written.append(store.write_csv(
            ARTIFACT_PLANS_CSV, render_plan_rows(bank),
            ("question_id", "weakness_ids", "limitation",
             "alternative_evidence", "planned_action", "complete",
             "missing_parts")))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        self.recomputed = self._verify_from_disk()
        self.artifact_records = [
            {"path": str(path.relative_to(store.base)).replace("\\", "/"),
             "sha256": io.sha256_file(path),
             "size_bytes": path.stat().st_size}
            for path in written if path.is_file()
        ]
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(bank, self.artifact_records,
                                        self.recomputed)))
        return self.ctx.result(
            artifacts=written,
            metrics={
                "manuscript_point_total": len(bank.manuscript_points),
                "method_point_total": len(bank.method_points),
                "weakness_total": len(bank.weaknesses),
                "question_total": len(bank.questions),
                "plan_total": len(bank.plans),
                "covered_weakness_total": len(bank.covered_weakness_ids()),
                "uncovered_weakness_total": len(bank.gaps.uncovered_weaknesses),
                "orphan_question_total": len(bank.gaps.orphan_questions),
                "missing_plan_total": len(bank.gaps.missing_plan_questions),
                "dangling_ref_total": (len(bank.gaps.dangling_weakness_refs)
                                       + len(bank.gaps.dangling_method_refs)),
                "gap_total": bank.gaps.gap_total(),
                "weighted_coverage_index": bank.weighted_coverage_index,
                "plan_complete_ratio": bank.plan_complete_ratio,
                "answer_evidence_total": bank.answer_kind_counts.get(
                    ANSWER_EVIDENCE, 0),
                "answer_admit_total": bank.answer_kind_counts.get(
                    ANSWER_ADMIT, 0),
                "type_denominator_total": len(bank.type_denominators),
                "upstream_draft_available": bool(
                    _as_mapping(self.upstream.get(
                        f"upstream_{UPSTREAM_DRAFT:03d}")).get("available")),
                "upstream_limitations_available": bool(
                    _as_mapping(self.upstream.get(
                        f"upstream_{UPSTREAM_LIMITATIONS:03d}")).get(
                            "available")),
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
                "fingerprint": bank.fingerprint,
            },
            note=("题库只做覆盖计算与缺口检出：没有代写结论、没有代替答辩、"
                  "没有伪造上游；每个弱点是否被问到、承认不知道时预案是否成文"
                  "均可由产物复算。回答质量与最终签署由答辩人本人负责。"),
        )

    # ---------- 产物读回与复算 ----------
    def _read_text(self, name: str) -> str:
        try:
            return self.store.read_text(name)
        except (FileNotFoundError, OSError, UnicodeDecodeError):
            return ""

    def _read_json(self, name: str) -> dict[str, Any]:
        try:
            data = io.read_json(self.store.resolve(name))
        except (FileNotFoundError, OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _verify_from_disk(self) -> dict[str, Any]:
        """从磁盘读回产物并重算关键量（不信任内存中的判断）。"""
        report: dict[str, Any] = {"checks": [], "consistent": False}
        bank = self.bank
        if bank is None:
            return report
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MAIN)
        stored_coverage = [_as_mapping(item) for item
                           in _as_sequence(payload.get("coverage_matrix"))]
        recomputed_rows = build_coverage_matrix(
            bank.weaknesses, bank.questions)
        recomputed_ids = [row.weakness_id for row in recomputed_rows]
        stored_ids = [row.get("weakness_id") for row in stored_coverage]
        report["checks"].append({
            "name": "coverage_matrix_matches",
            "ok": recomputed_ids == stored_ids,
            "detail": ("从产物读回的覆盖矩阵行序与重新计算一致"
                       if recomputed_ids == stored_ids else
                       "覆盖矩阵行序与重新计算不一致"),
        })
        recomputed_denominators = compute_type_denominators(
            bank.weaknesses, bank.questions, recomputed_rows)
        stored_denominators = [_as_mapping(item) for item
                               in _as_sequence(payload.get(
                                   "type_denominators"))]
        denom_ok = (
            [item.denominator for item in recomputed_denominators]
            == [_as_int(row.get("denominator"), -1) for row in
               stored_denominators]
            and [item.covered_total for item in recomputed_denominators]
            == [_as_int(row.get("covered_total"), -1) for row in
               stored_denominators]
        )
        report["checks"].append({
            "name": "type_denominators_match",
            "ok": denom_ok,
            "detail": "类型分母与已覆盖数与重新计算一致" if denom_ok
            else "类型分母与重新计算不一致",
        })
        stored_plans = [_as_mapping(item) for item
                        in _as_sequence(payload.get("fallback_plans"))]
        recomputed_plans = build_plan_rows(bank.questions)
        plans_ok = ([item.question_id for item in recomputed_plans]
                    == [row.get("question_id") for row in stored_plans]
                    and [item.complete for item in recomputed_plans]
                    == [_as_bool(row.get("complete")) for row in stored_plans])
        report["checks"].append({
            "name": "fallback_plans_match",
            "ok": plans_ok,
            "detail": "预案清单与重新计算一致" if plans_ok
            else "预案清单与重新计算不一致",
        })
        report["checks"].append({
            "name": "markdown_carries_human_review_tag",
            "ok": HUMAN_REVIEW_TAG in markdown,
            "detail": "主产物含人工复核标记",
        })
        try:
            coverage_csv = io.read_csv(self.store.resolve(
                ARTIFACT_COVERAGE_CSV))
        except (FileNotFoundError, OSError, ValueError):
            coverage_csv = []
        report["checks"].append({
            "name": "coverage_csv_row_count",
            "ok": len(coverage_csv) == len(bank.weaknesses),
            "detail": f"覆盖矩阵 CSV {len(coverage_csv)} 行 / 弱点 "
                      f"{len(bank.weaknesses)} 条",
        })
        report["consistent"] = all(item["ok"] for item in report["checks"])
        report["uncovered_weaknesses"] = bank.uncovered_weakness_ids()
        report["weighted_coverage_index"] = bank.weighted_coverage_index
        report["gap_total"] = bank.gaps.gap_total()
        return report

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        """≥10 条基于产物内容与真实复算的断言。"""
        return self._checks()

    def _checks(self) -> list[Check]:
        bank = self.bank
        if bank is None:
            return [Check(name="bank_built", passed=False,
                          detail="题库未生成，无法核对产物",
                          evidence=ARTIFACT_MAIN)]
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MAIN)
        coverage = [_as_mapping(item) for item
                    in _as_sequence(payload.get("coverage_matrix"))]
        denominators = [_as_mapping(item) for item
                        in _as_sequence(payload.get("type_denominators"))]
        gaps = _as_mapping(payload.get("gaps"))
        checks: list[Check] = []

        # 1. 主产物存在且包含全部问题编号
        question_ids = [question.question_id for question in bank.questions]
        missing_ids = [qid for qid in question_ids if qid not in markdown]
        checks.append(Check(
            name="qa_bank_contains_every_question",
            passed=(bool(markdown) and not missing_ids
                    and len(question_ids) > 0),
            detail=(f"主产物 {ARTIFACT_MAIN} 字符 {len(markdown)}，"
                    f"问题 {len(question_ids)} 条，缺失编号 {missing_ids}"),
            evidence=ARTIFACT_MAIN))

        # 2. 覆盖差集为空：每个弱点至少一题（真实复算）
        recomputed_rows = build_coverage_matrix(bank.weaknesses,
                                                bank.questions)
        recomputed_uncovered = [row.weakness_id for row in recomputed_rows
                                if not row.covered]
        stored_uncovered = _as_text_list(gaps.get("uncovered_weaknesses"))
        checks.append(Check(
            name="every_weakness_has_at_least_one_question",
            passed=(not recomputed_uncovered
                    and recomputed_uncovered == stored_uncovered),
            detail=(f"弱点 {len(bank.weaknesses)} 条，"
                    f"未覆盖（覆盖差集）{recomputed_uncovered}；"
                    f"产物记录 {stored_uncovered}"),
            evidence=ARTIFACT_COVERAGE_CSV))

        # 3. 规格点名的四类弱点类型都建立了分母
        mandatory_seen = sorted(
            {row.get("weakness_type") for row in coverage}
            & set(MANDATORY_TYPES))
        checks.append(Check(
            name="mandatory_weakness_types_have_denominator",
            passed=(len(mandatory_seen) == len(MANDATORY_TYPES)
                    and not _as_text_list(
                        gaps.get("missing_mandatory_types"))),
            detail=(f"规格点名类型 {MANDATORY_TYPES}，"
                    f"本步已登记分母的类型 {mandatory_seen}，"
                    f"缺登记类型 "
                    f"{_as_text_list(gaps.get('missing_mandatory_types'))}"),
            evidence=ARTIFACT_JSON))

        # 4. 类型分母与已覆盖数可复算
        recomputed_denominators = compute_type_denominators(
            bank.weaknesses, bank.questions, recomputed_rows)
        denom_ok = (
            [item.denominator for item in recomputed_denominators]
            == [_as_int(row.get("denominator"), -1) for row in denominators]
            and [item.covered_total for item in recomputed_denominators]
            == [_as_int(row.get("covered_total"), -1) for row in denominators])
        checks.append(Check(
            name="type_denominators_recomputed",
            passed=denom_ok,
            detail=(f"类型 {len(recomputed_denominators)} 类，分母合计 "
                    f"{sum(item.denominator for item in recomputed_denominators)}"
                    f"（弱点总数 {len(bank.weaknesses)}），与产物一致="
                    f"{denom_ok}"),
            evidence=ARTIFACT_JSON))

        # 5. 每类覆盖率与分母自洽（覆盖率 = 已覆盖 / 分母）
        ratio_ok = True
        for row in denominators:
            denominator = _as_int(row.get("denominator"), 0)
            covered = _as_int(row.get("covered_total"), 0)
            expected = _coverage_ratio(covered, denominator)
            if abs(_as_float(row.get("coverage_ratio"), -1.0) - expected) > 1e-9:
                ratio_ok = False
        checks.append(Check(
            name="coverage_ratios_consistent_with_denominators",
            passed=ratio_ok and bool(denominators),
            detail=(f"逐类复算覆盖率与分母自洽={ratio_ok}，"
                    f"类型数 {len(denominators)}"),
            evidence=ARTIFACT_JSON))

        # 6. 加权覆盖指数可复算
        recomputed_index = compute_weighted_coverage_index(
            recomputed_denominators)
        stored_index = _as_float(payload.get("weighted_coverage_index"), -1.0)
        checks.append(Check(
            name="weighted_coverage_index_recomputed",
            passed=(abs(recomputed_index - stored_index) <= 1e-9
                    and 0.0 <= stored_index <= 1.0),
            detail=(f"按类型权重复算加权覆盖指数 {recomputed_index}，"
                    f"产物记录 {stored_index}"),
            evidence=ARTIFACT_JSON))

        # 7. 没有孤立问题：每题都关联到弱点或方法学要点
        recomputed_orphans = detect_orphan_questions(bank.questions)
        stored_orphans = _as_text_list(gaps.get("orphan_questions"))
        checks.append(Check(
            name="every_question_targets_weakness_or_method_point",
            passed=(not recomputed_orphans
                    and recomputed_orphans == stored_orphans),
            detail=(f"问题 {len(bank.questions)} 道，孤立问题 "
                    f"{recomputed_orphans}；产物记录 {stored_orphans}"),
            evidence=ARTIFACT_JSON))

        # 8. 没有悬空引用
        dangling_weakness, dangling_method = detect_dangling_refs(
            bank.questions,
            [w.weakness_id for w in bank.weaknesses],
            [p.point_id for p in bank.method_points])
        stored_dangling = (_as_text_list(gaps.get("dangling_weakness_refs"))
                           + _as_text_list(gaps.get("dangling_method_refs")))
        checks.append(Check(
            name="no_dangling_question_references",
            passed=(not dangling_weakness and not dangling_method
                    and not stored_dangling),
            detail=(f"悬空弱点引用 {dangling_weakness}，"
                    f"悬空方法学要点引用 {dangling_method}；"
                    f"产物记录 {stored_dangling}"),
            evidence=ARTIFACT_JSON))

        # 9. 承认不知道的问题都有成文预案
        recomputed_plans = build_plan_rows(bank.questions)
        incomplete = [plan.question_id for plan in recomputed_plans
                      if not plan.complete]
        stored_missing = _as_text_list(gaps.get("missing_plan_questions"))
        checks.append(Check(
            name="admit_unknown_questions_have_complete_plan",
            passed=(not incomplete and incomplete == stored_missing
                    and bool(recomputed_plans)),
            detail=(f"承认不知道 {len(recomputed_plans)} 题，"
                    f"预案未成文 {incomplete}；产物记录 {stored_missing}"),
            evidence=ARTIFACT_PLANS_CSV))

        # 10. 预案三要素在主产物中逐条出现
        missing_plan_text: list[str] = []
        for plan in recomputed_plans:
            for text in (plan.limitation, plan.alternative_evidence,
                         plan.planned_action):
                if text and text not in markdown:
                    missing_plan_text.append(plan.question_id)
        checks.append(Check(
            name="fallback_plan_text_written_in_artifact",
            passed=(not missing_plan_text and bool(recomputed_plans)),
            detail=(f"预案 {len(recomputed_plans)} 条，"
                    f"未在主产物中出现的 {sorted(set(missing_plan_text))}"),
            evidence=ARTIFACT_MAIN))

        # 11. 回答立场二分完备：两类题数之和等于题目总数
        evidence_total = _as_int(
            _as_mapping(payload.get("answer_kind_counts")).get(
                ANSWER_EVIDENCE), -1)
        admit_total = _as_int(
            _as_mapping(payload.get("answer_kind_counts")).get(
                ANSWER_ADMIT), -1)
        checks.append(Check(
            name="answer_kind_partition_complete",
            passed=(evidence_total >= 0 and admit_total >= 0
                    and evidence_total + admit_total == len(bank.questions)),
            detail=(f"有据可答 {evidence_total} 题，承认不知道 {admit_total} 题，"
                    f"合计 {evidence_total + admit_total} / 题目总数 "
                    f"{len(bank.questions)}"),
            evidence=ARTIFACT_JSON))

        # 12. 每道问题都有回答要点
        empty_answers = [q.question_id for q in bank.questions
                         if q.answer_point_count() == 0]
        stored_empty = _as_text_list(gaps.get("empty_answer_questions"))
        checks.append(Check(
            name="every_question_has_answer_points",
            passed=(not empty_answers and empty_answers == stored_empty),
            detail=(f"缺回答要点的问题 {empty_answers}；产物记录 {stored_empty}"),
            evidence=ARTIFACT_JSON))

        # 13. 优先级排序按严重度复算且顺序稳定
        index = {w.weakness_id: w for w in bank.weaknesses}
        recomputed_order = rank_questions(bank.questions, index)
        stored_order = _as_text_list(payload.get("priority_order"))
        monotone = all(
            compute_priority(bank.question_by_id(first), index)
            >= compute_priority(bank.question_by_id(second), index)
            for first, second in zip(recomputed_order, recomputed_order[1:]))
        checks.append(Check(
            name="priority_order_recomputed_and_stable",
            passed=(recomputed_order == stored_order and monotone
                    and len(stored_order) == len(bank.questions)),
            detail=(f"复算顺序 {recomputed_order[:3]}…，"
                    f"产物顺序 {stored_order[:3]}…，"
                    f"分数单调={monotone}"),
            evidence=ARTIFACT_JSON))

        # 14. 覆盖矩阵 CSV 行数与弱点数一致且 covered 列可复算
        try:
            coverage_csv = io.read_csv(self.store.resolve(
                ARTIFACT_COVERAGE_CSV))
        except (FileNotFoundError, OSError, ValueError):
            coverage_csv = []
        csv_ok = (len(coverage_csv) == len(bank.weaknesses))
        for row, recomputed_row in zip(coverage_csv, recomputed_rows):
            if (_as_text(row.get("weakness_id")) != recomputed_row.weakness_id
                    or _as_int(row.get("question_total"), -1)
                    != recomputed_row.question_total
                    or _as_bool(_as_text(row.get("covered")) == "1")
                    != recomputed_row.covered):
                csv_ok = False
        checks.append(Check(
            name="coverage_csv_matches_recomputation",
            passed=csv_ok and bool(coverage_csv),
            detail=(f"覆盖矩阵 CSV {len(coverage_csv)} 行 / 弱点 "
                    f"{len(bank.weaknesses)} 条，逐行复算一致={csv_ok}"),
            evidence=ARTIFACT_COVERAGE_CSV))

        # 15. 预案清单 CSV 行数与「承认不知道」题数一致
        try:
            plan_csv = io.read_csv(self.store.resolve(ARTIFACT_PLANS_CSV))
        except (FileNotFoundError, OSError, ValueError):
            plan_csv = []
        admit_ids = bank.admit_unknown_question_ids()
        checks.append(Check(
            name="fallback_plan_csv_matches_admit_questions",
            passed=(len(plan_csv) == len(admit_ids)
                    and [row.get("question_id") for row in plan_csv]
                    == admit_ids),
            detail=(f"预案清单 CSV {len(plan_csv)} 行 / 承认不知道 "
                    f"{len(admit_ids)} 题"),
            evidence=ARTIFACT_PLANS_CSV))

        # 16. 人工复核标记与声明在主产物与结构化载荷中都在
        checks.append(Check(
            name="human_review_boundary_declared",
            passed=(HUMAN_REVIEW_TAG in markdown
                    and HUMAN_REVIEW_STATEMENT in markdown
                    and _as_text(payload.get("human_review_tag"))
                    == HUMAN_REVIEW_TAG),
            detail=("主产物与结构化载荷均声明「程序不替人答辩、"
                    "回答质量由答辩人评估」"),
            evidence=ARTIFACT_MAIN))

        # 17. 上游可用性如实记录（缺失也必须写明原因）
        stored_upstream = _as_mapping(payload.get("upstream"))
        upstream_ok = True
        upstream_detail: list[str] = []
        for step in (UPSTREAM_DRAFT, UPSTREAM_LIMITATIONS):
            key = f"upstream_{step:03d}"
            entry = _as_mapping(stored_upstream.get(key))
            available = _as_bool(entry.get("available"))
            path_value = _as_text(entry.get("path"))
            actual_available = bool(path_value) and (
                _PROJECT_ROOT / path_value).exists()
            if available != actual_available:
                upstream_ok = False
            if not available and not _as_text(entry.get("reason")):
                upstream_ok = False
            upstream_detail.append(
                f"{key} 可用={available}")
        checks.append(Check(
            name="upstream_availability_recorded_truthfully",
            passed=upstream_ok,
            detail=("；".join(upstream_detail)
                    + "；不可用时均写明原因，且与磁盘事实一致"),
            evidence=ARTIFACT_JSON))

        # 18. 缺口清单被如实登记（含覆盖差集与缺预案）
        stored_gap_total = _as_int(gaps.get("gap_total"), -1)
        checks.append(Check(
            name="gap_report_recorded",
            passed=(stored_gap_total == bank.gaps.gap_total()
                    and stored_gap_total >= 0
                    and "缺口清单" in markdown),
            detail=(f"缺口总条数 产物 {stored_gap_total} / 复算 "
                    f"{bank.gaps.gap_total()}，主产物含缺口清单章节"),
            evidence=ARTIFACT_JSON))

        # 19. 内嵌自测已写出且全部通过
        selftest = self._read_json(ARTIFACT_SELFTEST)
        checks.append(Check(
            name="selftest_all_passed",
            passed=(_as_int(selftest.get("total"), 0) >= 40
                    and _as_int(selftest.get("passed"), 0)
                    == _as_int(selftest.get("total"), -1)),
            detail=(f"内嵌自测 {_as_int(selftest.get('passed'), 0)}/"
                    f"{_as_int(selftest.get('total'), 0)} 通过"),
            evidence=ARTIFACT_SELFTEST))

        # 20. 磁盘复算一致
        recomputed = _as_mapping(self.recomputed)
        checks.append(Check(
            name="artifacts_recomputed_from_disk_consistent",
            passed=_as_bool(recomputed.get("consistent")),
            detail=(f"磁盘复算 {len(_as_sequence(recomputed.get('checks')))} "
                    f"项，一致={recomputed.get('consistent')}"),
            evidence=ARTIFACT_VERIFICATION))

        # 21. 数据来源被如实声明
        declared = _as_text(payload.get("data_origin"))
        checks.append(Check(
            name="data_origin_declared",
            passed=(declared in (DATA_ORIGIN_SELFTEST, DATA_ORIGIN_REAL)
                    and declared in markdown),
            detail=(f"数据来源标记 {declared}，主产物同步声明="
                    f"{declared in markdown}"),
            evidence=ARTIFACT_JSON))
        return checks


# ---------------------------------------------------------------------------
# 17. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 091 defense_prep_v1：弱点覆盖计算与答辩问题库")
    parser.add_argument("--self-test", action="store_true",
                        help="运行内嵌确定性自测")
    parser.add_argument("--selftest", action="store_true",
                        help="以合成自检输入执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部自测用例名")
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.list_tests:
        for case in self_test():
            print(f"{'PASS' if case['passed'] else 'FAIL'}  {case['name']}")
        return 0
    if args.self_test:
        cases = self_test()
        failed = [case for case in cases if not case["passed"]]
        for case in failed:
            print(f"FAIL {case['name']}: actual={case['actual']!r} "
                  f"expected={case['expected']!r}")
        print(f"自测 {len(cases) - len(failed)}/{len(cases)} 通过")
        return 0 if not failed else 1
    if args.selftest:
        from research_agent.core import context_for
        result = STEP_CLASS(context_for(STEP_NUM, mode="selftest")).execute()
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2,
                         default=str))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


STEP_CLASS = Step091


if __name__ == "__main__":
    _sys.exit(main())
