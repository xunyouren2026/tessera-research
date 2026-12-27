# -*- coding: utf-8 -*-
"""步骤 099/100 · mock_defense：2 次模拟答辩，记录被问住的问题并补答案。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=99 记录，本模块不另写一套）：
    职责  : 2 次模拟答辩，记录被问住的问题并补答案
    输入  : 098（答辩 slides）+ 091（QA 库）
    输出  : 模拟答辩记录 + 补答
    产物  : outputs/099_mock_defense.md
    验收  : 两轮完整计时；被问住问题 100% 有补答或预案
    关联  : researchkit defense.simulate（H3）

本模块把「做两次模拟答辩、把被问住的问题补上答案」这一科研职责，转成
**可复算、可核对、可留痕**的闭环判定（全部由输入材料与上游 098/091 产物
推出，正文不含任何写死的学术内容）：

    1. **两轮完整计时**（``build_round_timings``）：必须有且只有 2 轮；每一轮
       都必须对**每一页**留下用时记录，缺页即判不合格（重复登记、登记了
       不存在的页同样不合格）。每轮的「记录用时合计」必须与该轮申报的总
       用时一致（容差 ``ROUND_TOTAL_TOLERANCE``）；同时按「每页讲稿词数 ÷
       语速」独立复算一份估算用时，两者的偏差 ``deviation_minutes`` 与
       ``deviation_ratio`` 被逐轮记录，偏差超过容差时登记为提示级问题。
    2. **被问住问题 100% 有补答或预案**（``resolve_closures``）：把每一轮
       里所有判定为「被问住」的**提问**与**追问**展开成补答义务清单；每条
       义务必须由「该轮的补答记录（精确对应追问序号）」或「该题在 QA 库里
       已成文的预案（三要素齐全：受限因素 / 替代证据 / 计划补做）」关闭。
       **未关闭义务的差集必须为空**，差集非空即判不合格。追问与提问被
       同等计数，不允许用「问题本身答上了」抹掉追问的义务。
    3. **两轮结果对比**（``build_round_comparison``）：把两轮问到的同一道题
       配对（先按题号配对；题号不同则用问题文本的 Jaro-Winkler 相似度配对，
       相似度不低于 ``CROSS_ROUND_MATCH_THRESHOLD``），逐题给出「改善 /
       未改善 / 退步 / 保持」的转变判定，并复算改善率。
    4. **上游交叉核对**（``read_upstreams``）：可选读取 098 答辩 slides 与
       091 QA 库的真实产物（``ctx.upstream(..., optional=True)``），把本步
       记录的页数/讲稿词数与上游 slides 对齐、把本步 QA 库与上游题库的题目
       编号与预案完备度对齐；上游缺失时如实记为不可用，绝不伪造。

程序不做、也绝不伪装做的事：
    * 不代写学术结论、不编造实验数据、不发明评委问题；
    * 不替人答辩：提问记录、评委问题、判定与补答文本全部来自研究者录入的
      输入材料，程序只做结构化、计时复算与补答闭环校验；
    * 不把「有补答」说成「答得好」：补答的学术质量由答辩人本人评估；
    * 不把合成自检材料当研究证据：自检产物携带 SYNTHETIC 血缘标记；
    * 不伪造上游 098/091 产物：上游缺失时如实记为不可用并写明原因。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 099_mock_defense/s099_mock_defense.py --self-test
    python 099_mock_defense/s099_mock_defense.py --selftest
    python -m research_agent run 099 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys as _sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path as _Path
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（099_mock_defense/），不是 Python 包。
# 加入项目根，使本文件独立运行 `--self-test` 时仍能导入框架。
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
# 0. 常量、受控枚举、机器标记与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 99
SLUG = "mock_defense"

# 主产物名严格取自规格（Markdown 记录），保证代码与 steps_data.py 同源。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel          # 099_mock_defense.md
ARTIFACT_JSON = "099_mock_defense.json"                  # 结构化模拟答辩报告
ARTIFACT_TIMING_CSV = "099_timing_table.csv"             # 逐轮逐页计时表
ARTIFACT_CLOSURE_CSV = "099_supplement_closure.csv"      # 被问住问题补答闭环表
ARTIFACT_COMPARE_CSV = "099_round_comparison.csv"        # 两轮结果对比表
ARTIFACT_SELFTEST = "099_self_test.json"                 # 内嵌自测记录
ARTIFACT_VERIFICATION = "099_verification.json"          # 核验记录

INPUT_NAME = "099_input"

# 可选上游：098 答辩 slides（PDF 单文件产物）与 091 QA 库（Markdown 产物）。
UPSTREAM_SLIDES = 98
UPSTREAM_QA = 91

# 规格点名的轮次数：必须恰有 2 轮。
REQUIRED_ROUNDS = 2

# ---- 评审判定 ----
VERDICT_PASSED = "passed"        # 答上了
VERDICT_STUMPED = "stumped"      # 被问住
VERDICT_UNKNOWN = "unknown"      # 判定缺失或无法识别（按保守口径处理）

VERDICT_LABELS: dict[str, str] = {
    VERDICT_PASSED: "答上",
    VERDICT_STUMPED: "被问住",
    VERDICT_UNKNOWN: "未判定",
}

VERDICT_ALIASES: dict[str, str] = {
    "通过": VERDICT_PASSED,
    "答上": VERDICT_PASSED,
    "答上来了": VERDICT_PASSED,
    "已回答": VERDICT_PASSED,
    "passed": VERDICT_PASSED,
    "pass": VERDICT_PASSED,
    "answer": VERDICT_PASSED,
    "被问住": VERDICT_STUMPED,
    "问住": VERDICT_STUMPED,
    "卡住": VERDICT_STUMPED,
    "答不上": VERDICT_STUMPED,
    "没答上来": VERDICT_STUMPED,
    "未答出": VERDICT_STUMPED,
    "stumped": VERDICT_STUMPED,
    "stuck": VERDICT_STUMPED,
    "blocked": VERDICT_STUMPED,
}

# ---- 题目难度 ----
DIFFICULTY_EASY = "easy"
DIFFICULTY_MEDIUM = "medium"
DIFFICULTY_HARD = "hard"
DIFFICULTY_UNSPECIFIED = "unspecified"

DIFFICULTY_ORDER: tuple[str, ...] = (
    DIFFICULTY_HARD,
    DIFFICULTY_MEDIUM,
    DIFFICULTY_EASY,
    DIFFICULTY_UNSPECIFIED,
)

DIFFICULTY_LABELS: dict[str, str] = {
    DIFFICULTY_EASY: "低",
    DIFFICULTY_MEDIUM: "中",
    DIFFICULTY_HARD: "高",
    DIFFICULTY_UNSPECIFIED: "未标注",
}

DIFFICULTY_WEIGHTS: dict[str, int] = {
    DIFFICULTY_HARD: 3,
    DIFFICULTY_MEDIUM: 2,
    DIFFICULTY_EASY: 1,
    DIFFICULTY_UNSPECIFIED: 1,
}

DIFFICULTY_ALIASES: dict[str, str] = {
    "容易": DIFFICULTY_EASY,
    "简单": DIFFICULTY_EASY,
    "低": DIFFICULTY_EASY,
    "easy": DIFFICULTY_EASY,
    "中": DIFFICULTY_MEDIUM,
    "中等": DIFFICULTY_MEDIUM,
    "medium": DIFFICULTY_MEDIUM,
    "难": DIFFICULTY_HARD,
    "困难": DIFFICULTY_HARD,
    "高": DIFFICULTY_HARD,
    "hard": DIFFICULTY_HARD,
}

# ---- 预案三要素（与 091 QA 库的 admit_unknown 预案同构） ----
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

# ---- 回答立场（沿用 091 的二分口径） ----
ANSWER_EVIDENCE = "evidence_based"
ANSWER_ADMIT = "admit_unknown"

ANSWER_KIND_LABELS: dict[str, str] = {
    ANSWER_EVIDENCE: "有据可答",
    ANSWER_ADMIT: "承认不知道",
}

# ---- 补答义务类型 ----
OBLIGATION_QUESTION = "question"      # 提问本身被问住
OBLIGATION_FOLLOW_UP = "follow_up"    # 追问被问住

OBLIGATION_LABELS: dict[str, str] = {
    OBLIGATION_QUESTION: "提问",
    OBLIGATION_FOLLOW_UP: "追问",
}

# ---- 关闭方式 ----
CLOSURE_SUPPLEMENT = "supplement"          # 由该轮的补答记录关闭
CLOSURE_PLAN = "plan"                      # 由 QA 库中成文的预案关闭
CLOSURE_PLAN_UPSTREAM = "plan_upstream"    # 由上游 091 题库的成文预案关闭
CLOSURE_NONE = "none"                      # 未关闭

CLOSURE_LABELS: dict[str, str] = {
    CLOSURE_SUPPLEMENT: "补答",
    CLOSURE_PLAN: "预案",
    CLOSURE_PLAN_UPSTREAM: "预案(上游091)",
    CLOSURE_NONE: "未关闭",
}

# ---- 两轮对比的转变类型 ----
TRANSITION_IMPROVED = "improved"      # 被问住 → 答上
TRANSITION_PERSISTED = "persisted"    # 被问住 → 仍被问住
TRANSITION_REGRESSED = "regressed"    # 答上 → 被问住
TRANSITION_UNCHANGED = "unchanged"    # 答上 → 仍答上

TRANSITION_LABELS: dict[str, str] = {
    TRANSITION_IMPROVED: "改善",
    TRANSITION_PERSISTED: "未改善",
    TRANSITION_REGRESSED: "退步",
    TRANSITION_UNCHANGED: "保持",
}

# ---- 配对方式 ----
MATCH_BY_ID = "id"                    # 题号相同
MATCH_BY_TEXT = "text"                # 题号不同但问题文本高度相似
MATCH_ONLY_FIRST = "round1_only"      # 只在第一轮出现
MATCH_ONLY_SECOND = "round2_only"     # 只在第二轮出现

MATCH_LABELS: dict[str, str] = {
    MATCH_BY_ID: "题号相同",
    MATCH_BY_TEXT: "问题文本相似",
    MATCH_ONLY_FIRST: "仅第一轮",
    MATCH_ONLY_SECOND: "仅第二轮",
}

# ---- 严重度 ----
SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_INFO = "info"

# ---- 问题码 ----
CODE_ROUND_COUNT_INVALID = "ROUND_COUNT_INVALID"
CODE_DUPLICATE_ROUND_NO = "DUPLICATE_ROUND_NUMBER"
CODE_ROUND_WITHOUT_QUESTIONS = "ROUND_WITHOUT_QUESTIONS"
CODE_MISSING_PAGE_TIMING = "MISSING_PAGE_TIMING"
CODE_DUPLICATE_PAGE_TIMING = "DUPLICATE_PAGE_TIMING"
CODE_UNKNOWN_TIMING_SLIDE = "UNKNOWN_TIMING_SLIDE"
CODE_INVALID_PAGE_MINUTES = "INVALID_PAGE_MINUTES"
CODE_ROUND_TOTAL_MISMATCH = "ROUND_TOTAL_MISMATCH"
CODE_TIMING_DEVIATION = "TIMING_DEVIATION"
CODE_QA_TIME_EXCEEDS_ROUND = "QA_TIME_EXCEEDS_ROUND"
CODE_STUMPED_QUESTION_UNCLOSED = "STUMPED_QUESTION_UNCLOSED"
CODE_FOLLOW_UP_UNCLOSED = "FOLLOW_UP_UNCLOSED"
CODE_INCOMPLETE_PLAN = "INCOMPLETE_FALLBACK_PLAN"
CODE_SUPPLEMENT_DANGLING = "DANGLING_SUPPLEMENT"
CODE_UNKNOWN_QUESTION_ID = "UNKNOWN_QUESTION_ID"
CODE_UNKNOWN_VERDICT = "UNKNOWN_VERDICT"
CODE_NEAR_DUPLICATE_ACROSS_ROUNDS = "NEAR_DUPLICATE_ACROSS_ROUNDS"
CODE_SCRIPT_WORD_MISMATCH = "SCRIPT_WORD_MISMATCH"
CODE_SCRIPT_EMPTY = "SCRIPT_EMPTY"
CODE_UPSTREAM_UNAVAILABLE = "UPSTREAM_UNAVAILABLE"
CODE_UPSTREAM_MISMATCH = "UPSTREAM_MISMATCH"

# ---- 默认方法学参数（均可被 ctx.config_value 覆盖） ----
DEFAULT_WORDS_PER_MINUTE = 130
# 每轮「记录用时合计」与该轮申报总用时之间允许的偏差（分钟）。
ROUND_TOTAL_TOLERANCE = 0.01
# 记录用时与语速估算用时之间允许的偏差：绝对下限 + 相对比例。
TIMING_ABSOLUTE_TOLERANCE = 1.0
TIMING_RELATIVE_TOLERANCE = 0.15
# 跨轮配对时问题文本相似度阈值（Jaro-Winkler）。
CROSS_ROUND_MATCH_THRESHOLD = 0.82
# 跨轮近重复提示阈值。
NEAR_DUPLICATE_THRESHOLD = 0.92
# 每轮问答耗时（秒）换算分钟。
SECONDS_PER_MINUTE = 60.0

# 人工闸门状态（本步是答辩演练类步骤，必须由答辩人本人复核）。
HUMAN_CONFIRMED = "confirmed"
HUMAN_AWAITING = "awaiting_confirmation"

# 总体状态。
STATE_READY = "ready_for_final_defense"
STATE_NEEDS_REWORK = "needs_rework"

# 数据血缘标记。
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# ---- 机器可检索标记（ASCII，便于 grep 与产物核对） ----
TWO_ROUND_TAG = ("TWO-ROUND-TIMING: BOTH SIMULATED DEFENSE ROUNDS ARE FULLY "
                 "TIMED PAGE BY PAGE")
CLOSURE_TAG = ("CLOSURE-100: EVERY STUMPED QUESTION AND FOLLOW-UP HAS A "
               "SUPPLEMENT OR A WRITTEN FALLBACK PLAN")
COMPARISON_TAG = ("ROUND-COMPARISON: THE SAME QUESTION IS TRACKED ACROSS BOTH "
                  "ROUNDS")
HUMAN_TAG = ("HUMAN-ASSESSMENT-REQUIRED: THE ANSWER QUALITY IS JUDGED BY THE "
             "CANDIDATE, NOT BY THIS PROGRAM")

SCOPE_STATEMENT = (
    "本程序只做模拟答辩的**计时复算与补答闭环校验**：两轮是否都逐页计时、"
    "每条被问住的提问与追问是否都有补答或成文预案、两轮同一题的表现是否"
    "可比；不评价回答的学术质量，也不代写研究结论或答辩话术。"
)
UPSTREAM_STATEMENT = (
    "上游 098 答辩 slides 与 091 QA 库的可用性按实际读取情况如实记录："
    "缺失时记为不可用，不以任何方式推断或补写其内容。"
)
SYNTHETIC_STATEMENT = (
    "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE："
    "本产物由合成自检材料生成，仅用于验证代码路径，不构成任何研究证据。"
)

# ---- 编译期正则 ----
WHITESPACE_RE = re.compile(r"\s+")
NON_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)
TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:['\-][A-Za-z0-9]+)*|[㐀-䶿一-鿿]+")
CJK_RE = re.compile(r"[㐀-䶿一-鿿]")
LATIN_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['\-][A-Za-z0-9]+)*")
PDF_PAGE_MARK_RE = re.compile(rb"/Type\s*/Page(?![s])")
ROUND_HEADING_RE = re.compile(r"(?m)^##\s+第\s*(\d+)\s*轮")
FOLLOW_UP_MARK_RE = re.compile(r"(?m)^-\s*追问\s*(\d+)\s*[：:]")

# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序侧错误」
# ---------------------------------------------------------------------------


class MockDefenseSchemaError(ValueError):
    """输入材料的顶层结构不符合 schema（不是对象、缺少必需分区等）。"""


class SlideStructureError(ValueError):
    """答辩 slides 结构非法（编号重复、缺编号、缺标题等）。"""


class QaBankStructureError(ValueError):
    """QA 库结构非法（题目编号重复、缺编号、缺题干等）。"""


class RoundStructureError(ValueError):
    """模拟答辩轮次结构非法（轮数不符、轮次编号重复、缺提问记录等）。"""


class TimingRecordError(ValueError):
    """计时记录结构非法（页号缺失、分钟数为负、重复登记等）。"""


class ClosureComputationError(RuntimeError):
    """补答闭环计算过程内部一致性被破坏（程序侧问题）。"""


class UpstreamReadError(RuntimeError):
    """上游产物读取失败（不静默降级为「看起来完整」的结果）。"""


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
        return float(default)
    if isinstance(value, (int, float)):
        return float(value)
    text = _as_text(value).strip()
    try:
        return float(text)
    except ValueError:
        return float(default)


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
    """把字符串或序列收敛为字符串列表（去空白、去空串、去重保序）。

    字符串按**逗号**切分（与项目内其它步骤一致的登记口径）。
    """
    if isinstance(value, str):
        parts = value.split(",")
    elif isinstance(value, (list, tuple)):
        parts = [_as_text(item) for item in value]
    else:
        parts = []
    out: list[str] = []
    for part in parts:
        item = part.strip()
        if item and item not in out:
            out.append(item)
    return out


def _round(value: float, digits: int = 4) -> float:
    """统一保留位数，避免浮点尾差影响复算比对。"""
    return round(float(value) + 0.0, digits)


def _ratio(numerator: float, denominator: float) -> float:
    """比值：分母为 0 时定义为 0.0（不做 0/0）。"""
    if denominator == 0:
        return 0.0
    return _round(float(numerator) / float(denominator), 6)


def _mean(values: Sequence[float]) -> float:
    """算术平均；空序列返回 0.0。"""
    if not values:
        return 0.0
    return sum(float(item) for item in values) / len(values)


def _percentile(sorted_values: Sequence[float], fraction: float) -> float:
    """线性插值分位数（输入必须已排序）；空序列返回 0.0。"""
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    position = min(max(fraction, 0.0), 1.0) * (len(sorted_values) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(sorted_values[int(position)])
    weight = position - lower
    return (float(sorted_values[lower]) * (1.0 - weight)
            + float(sorted_values[upper]) * weight)


def _sample_std(values: Sequence[float]) -> float:
    """样本标准差（n-1 分母）；样本不足 2 个时返回 0.0。"""
    if len(values) < 2:
        return 0.0
    average = _mean(values)
    variance = sum((float(item) - average) ** 2 for item in values) \
        / (len(values) - 1)
    return math.sqrt(variance)


def _relative_to_root(path: Any) -> str:
    """把绝对路径折成相对项目根的展示路径。"""
    try:
        return str(_Path(path).resolve().relative_to(PROJECT_ROOT)).replace(
            "\\", "/")
    except (ValueError, OSError, TypeError):
        return _as_text(path).replace("\\", "/")


def utc_now_iso() -> str:
    """当前 UTC 时间（秒精度 ISO 字符串）。"""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_timestamp(value: Any) -> datetime:
    """解析 ISO 风格时间戳；带时区则保留 tzinfo，不带时区则为 naive。"""
    raw = _as_text(value).strip()
    if not raw:
        raise ValueError("时间戳为空")
    text = raw.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"无法解析的时间戳：{raw!r}") from exc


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
    """比较键：NFKC → casefold → 只保留字母数字与 CJK 字符。"""
    text = fold_unicode(value).casefold()
    return "".join(ch for ch in text if ch.isalnum() or CJK_RE.match(ch))


def tokenize(value: Any) -> list[str]:
    """把文本切成词元（拉丁词 + 连续 CJK 串），保持出现顺序。"""
    return TOKEN_RE.findall(fold_unicode(value).casefold())


def token_set(value: Any) -> set[str]:
    """把文本切成词元集合（用于比较类计算）。"""
    return {token for token in tokenize(value)}


def token_jaccard(left: Any, right: Any) -> float:
    """词元集合的 Jaccard 相似度；并集为空时定义为 0.0。"""
    set_a, set_b = token_set(left), token_set(right)
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def levenshtein(left: Any, right: Any) -> int:
    """经典编辑距离（滚动 DP 矩阵），用于近似串比较。"""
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
    transpositions = sum(1 for x, y in zip(sequence_a, sequence_b)
                         if x != y) // 2
    return (
        matches / len(a)
        + matches / len(b)
        + (matches - transpositions) / matches
    ) / 3.0


def jaro_winkler(left: Any, right: Any, *, scale: float = 0.1,
                 max_prefix: int = 4) -> float:
    """Jaro-Winkler 相似度：对公共前缀加权，用于跨轮配对与近重复判定。"""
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


def shingle_set(value: Any, size: int = 3) -> set[str]:
    """把文本切成字符 n-gram 集合（用于近似重复问题检测）。"""
    if size < 1:
        raise ValueError(f"shingle 长度必须为正整数，收到 {size}")
    text = NON_WORD_RE.sub("", fold_unicode(value).casefold())
    if not text:
        return set()
    if len(text) <= size:
        return {text}
    return {text[index:index + size] for index in
            range(len(text) - size + 1)}


def shingle_similarity(left: Any, right: Any, size: int = 3) -> float:
    """两段文本的字符 n-gram Jaccard 相似度。"""
    set_a, set_b = shingle_set(left, size), shingle_set(right, size)
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def term_frequencies(value: Any) -> dict[str, int]:
    """词频表：拉丁词按词、CJK 按连续串统计。"""
    counts: dict[str, int] = {}
    for token in tokenize(value):
        counts[token] = counts.get(token, 0) + 1
    return counts


def cosine_similarity(left: Any, right: Any) -> float:
    """两段文本的词频余弦相似度（零向量时定义为 0.0）。"""
    vec_a, vec_b = term_frequencies(left), term_frequencies(right)
    if not vec_a or not vec_b:
        return 0.0
    common = set(vec_a) & set(vec_b)
    dot = sum(vec_a[token] * vec_b[token] for token in common)
    norm_a = math.sqrt(sum(value * value for value in vec_a.values()))
    norm_b = math.sqrt(sum(value * value for value in vec_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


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


def contains_any_marker(text: Any, markers: Sequence[str]) -> list[str]:
    """返回文本中命中的标注词列表（大小写不敏感、保序去重）。"""
    lowered = _as_text(text).casefold()
    hits: list[str] = []
    for marker in markers:
        token = _as_text(marker).strip()
        if token and token.casefold() in lowered and token not in hits:
            hits.append(token)
    return hits


# ---------------------------------------------------------------------------
# 4. 枚举归一化
# ---------------------------------------------------------------------------


def normalize_verdict(value: Any) -> tuple[str, bool]:
    """把评审判定收敛为受控枚举。返回 (规范键, 是否命中已知别名)。

    无法识别或缺省时返回 ``unknown``；调用方按保守口径处理——判定缺失的
    提问一律当作「被问住」，宁可多补一条答，也不让漏补变成漏检。
    """
    text = normalize_space(value).casefold()
    if not text:
        return VERDICT_UNKNOWN, False
    if text in VERDICT_ALIASES:
        return VERDICT_ALIASES[text], True
    key = normalize_key(text)
    for alias, canonical in VERDICT_ALIASES.items():
        if normalize_key(alias) == key:
            return canonical, True
    return VERDICT_UNKNOWN, False


def normalize_difficulty(value: Any) -> tuple[str, bool]:
    """把题目难度收敛为受控枚举。返回 (规范键, 是否命中已知别名)。"""
    text = normalize_space(value).casefold()
    if not text:
        return DIFFICULTY_UNSPECIFIED, False
    if text in DIFFICULTY_ALIASES:
        return DIFFICULTY_ALIASES[text], True
    key = normalize_key(text)
    for alias, canonical in DIFFICULTY_ALIASES.items():
        if normalize_key(alias) == key:
            return canonical, True
    return DIFFICULTY_UNSPECIFIED, False


def difficulty_weight(difficulty: Any) -> int:
    """难度 → 权重（未标注按 1 计）。"""
    key = _as_text(difficulty).strip().casefold()
    if key in DIFFICULTY_WEIGHTS:
        return DIFFICULTY_WEIGHTS[key]
    return DIFFICULTY_WEIGHTS[DIFFICULTY_UNSPECIFIED]


def difficulty_label(difficulty: Any) -> str:
    """难度 → 中文标签。"""
    key = _as_text(difficulty).strip().casefold()
    return DIFFICULTY_LABELS.get(key, DIFFICULTY_LABELS[DIFFICULTY_UNSPECIFIED])


def normalize_plan(raw: Any) -> dict[str, str]:
    """把预案字典收敛为三要素字典；未登记的键丢弃。"""
    data = _as_mapping(raw)
    plan: dict[str, str] = {}
    for key, value in data.items():
        canonical = PLAN_PART_ALIASES.get(normalize_key(key),
                                          PLAN_PART_ALIASES.get(key, ""))
        if canonical in PLAN_PARTS:
            plan[canonical] = normalize_space(value)
    return plan


def plan_missing_parts(plan: Mapping[str, str]) -> list[str]:
    """返回预案中未成文的要素列表（三要素齐全时返回空列表）。"""
    missing: list[str] = []
    for part in PLAN_PARTS:
        if not normalize_space(plan.get(part, "")):
            missing.append(part)
    return missing


def plan_is_complete(plan: Mapping[str, str]) -> bool:
    """预案三要素是否齐全。"""
    return not plan_missing_parts(plan)


def count_speech_units(value: Any) -> int:
    """估算讲稿的「语速单位」数。

    中文按字符计（每个汉字算一个语速单位），英文按单词计（连续字母数字串
    算一个单位），标点不计数。这个口径与 098 步骤的讲稿词数口径一致，
    因此本步可以用同一公式复算每页用时。
    """
    text = _as_text(value)
    if not text.strip():
        return 0
    units = len(CJK_RE.findall(text))
    units += len(LATIN_WORD_RE.findall(text))
    return units


def estimate_minutes(speech_units: float, words_per_minute: int) -> float:
    """按语速把语速单位换算成分钟（保留 4 位小数）。"""
    if words_per_minute <= 0:
        raise TimingRecordError(
            f"语速必须是正整数，收到 {words_per_minute}")
    return _round(float(speech_units) / float(words_per_minute))


# ---------------------------------------------------------------------------
# 5. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class SlidePage:
    """答辩 slides 里的一页（与上游 098 的页一一对应）。"""

    slide_id: str = ""
    index: int = 0
    title: str = ""
    section: str = ""
    script_words: int = 0
    script_text: str = ""
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "slide_id": self.slide_id,
            "index": int(self.index),
            "title": self.title,
            "section": self.section,
            "script_words": int(self.script_words),
            "script_text": self.script_text,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SlidePage":
        data = _as_mapping(payload)
        return cls(
            slide_id=_as_text(data.get("slide_id")
                              or data.get("id")).strip(),
            index=_as_int(data.get("index"), 0),
            title=normalize_space(data.get("title")),
            section=normalize_space(data.get("section")),
            script_words=_as_int(data.get("script_words")
                                 or data.get("words"), 0),
            script_text=normalize_space(data.get("script_text")),
            source=normalize_space(data.get("source")),
        )

    def measured_units(self) -> int:
        """由讲稿文本实测的语速单位数（文本缺失时为 0）。"""
        return count_speech_units(self.script_text)


@dataclass
class QaItem:
    """QA 库里的一题：题干、关联弱点、难度、回答要点与预案。"""

    question_id: str = ""
    text: str = ""
    weakness_ids: list[str] = field(default_factory=list)
    difficulty: str = DIFFICULTY_UNSPECIFIED
    difficulty_recognized: bool = True
    answer_kind: str = ANSWER_EVIDENCE
    answer_points: list[str] = field(default_factory=list)
    fallback_plan: dict[str, str] = field(default_factory=dict)
    plan_missing_parts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "text": self.text,
            "weakness_ids": list(self.weakness_ids),
            "difficulty": self.difficulty,
            "difficulty_label": difficulty_label(self.difficulty),
            "difficulty_weight": difficulty_weight(self.difficulty),
            "difficulty_recognized": bool(self.difficulty_recognized),
            "answer_kind": self.answer_kind,
            "answer_kind_label": ANSWER_KIND_LABELS.get(
                self.answer_kind, self.answer_kind),
            "answer_points": list(self.answer_points),
            "answer_point_total": len(self.answer_points),
            "fallback_plan": dict(self.fallback_plan),
            "plan_missing_parts": list(self.plan_missing_parts),
            "plan_complete": not self.plan_missing_parts,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "QaItem":
        data = _as_mapping(payload)
        difficulty, recognized = normalize_difficulty(
            data.get("difficulty") or data.get("level"))
        kind_text = normalize_space(data.get("answer_kind")).casefold()
        answer_kind = (ANSWER_ADMIT if kind_text in
                       {"承认不知道", "admit_unknown", "unknown", "答不上"}
                       else ANSWER_EVIDENCE)
        plan = normalize_plan(data.get("fallback_plan"))
        return cls(
            question_id=_as_text(data.get("question_id")
                                 or data.get("id")).strip(),
            text=normalize_space(data.get("text")
                                 or data.get("question")),
            weakness_ids=_as_text_list(data.get("weakness_ids")
                                       or data.get("weakness_id")),
            difficulty=difficulty,
            difficulty_recognized=recognized,
            answer_kind=answer_kind,
            answer_points=_as_text_list(data.get("answer_points")),
            fallback_plan=plan,
            plan_missing_parts=plan_missing_parts(plan),
        )

    def plan_is_complete(self) -> bool:
        """本题的预案是否三要素齐全。"""
        return not self.plan_missing_parts


@dataclass
class FollowUp:
    """评委对某道题的追问（单独计时、单独判定）。"""

    text: str = ""
    elapsed_seconds: int = 0
    verdict: str = VERDICT_UNKNOWN
    verdict_recognized: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "elapsed_seconds": int(self.elapsed_seconds),
            "verdict": self.verdict,
            "verdict_label": VERDICT_LABELS.get(self.verdict, self.verdict),
            "verdict_recognized": bool(self.verdict_recognized),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FollowUp":
        data = _as_mapping(payload)
        verdict, recognized = normalize_verdict(
            data.get("verdict") or data.get("judgment"))
        return cls(
            text=normalize_space(data.get("text")
                                 or data.get("question")),
            elapsed_seconds=_as_int(data.get("elapsed_seconds")
                                    or data.get("seconds"), 0),
            verdict=verdict,
            verdict_recognized=recognized,
        )


@dataclass
class QuestionRecord:
    """一轮里评委提出的一道问题及其判定。"""

    question_id: str = ""
    judge_question: str = ""
    elapsed_seconds: int = 0
    verdict: str = VERDICT_UNKNOWN
    verdict_recognized: bool = False
    follow_ups: list[FollowUp] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "judge_question": self.judge_question,
            "elapsed_seconds": int(self.elapsed_seconds),
            "verdict": self.verdict,
            "verdict_label": VERDICT_LABELS.get(self.verdict, self.verdict),
            "verdict_recognized": bool(self.verdict_recognized),
            "follow_up_total": len(self.follow_ups),
            "follow_ups": [item.to_dict() for item in self.follow_ups],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "QuestionRecord":
        data = _as_mapping(payload)
        verdict, recognized = normalize_verdict(
            data.get("verdict") or data.get("judgment"))
        follow_ups = [FollowUp.from_dict(item)
                      for item in _as_sequence(data.get("follow_ups"))]
        return cls(
            question_id=_as_text(data.get("question_id")
                                 or data.get("id")).strip(),
            judge_question=normalize_space(data.get("judge_question")
                                           or data.get("text")
                                           or data.get("question")),
            elapsed_seconds=_as_int(data.get("elapsed_seconds")
                                    or data.get("seconds"), 0),
            verdict=verdict,
            verdict_recognized=recognized,
            follow_ups=follow_ups,
        )

    def stumped_follow_up_count(self) -> int:
        """本题中被问住的追问条数。"""
        return sum(1 for item in self.follow_ups
                   if item.verdict == VERDICT_STUMPED)


@dataclass
class Supplement:
    """一条补答记录（针对某轮某题的某一次追问）。"""

    supplement_id: str = ""
    question_id: str = ""
    follow_up_index: int = 0
    content: str = ""
    author: str = ""
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "supplement_id": self.supplement_id,
            "question_id": self.question_id,
            "follow_up_index": int(self.follow_up_index),
            "follow_up_scope": ("提问" if int(self.follow_up_index) == 0
                                else f"追问{int(self.follow_up_index)}"),
            "content": self.content,
            "content_length": len(self.content),
            "author": self.author,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Supplement":
        data = _as_mapping(payload)
        return cls(
            supplement_id=_as_text(data.get("supplement_id")
                                   or data.get("id")).strip(),
            question_id=_as_text(data.get("question_id")
                                 or data.get("question")).strip(),
            follow_up_index=_as_int(data.get("follow_up_index"), 0),
            content=normalize_space(data.get("content")
                                    or data.get("answer")
                                    or data.get("supplement")),
            author=normalize_space(data.get("author")
                                   or data.get("by")),
            created_at=_as_text(data.get("created_at")).strip(),
        )


@dataclass
class PageTimingInput:
    """一轮里某一页的用时登记。"""

    slide_id: str = ""
    minutes: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "slide_id": self.slide_id,
            "minutes": _round(self.minutes),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PageTimingInput":
        data = _as_mapping(payload)
        return cls(
            slide_id=_as_text(data.get("slide_id")
                              or data.get("page_id")).strip(),
            minutes=_as_float(data.get("minutes")
                              or data.get("used_minutes")
                              or data.get("time_minutes"), 0.0),
        )


@dataclass
class RoundRecord:
    """一轮模拟答辩的完整记录。"""

    round_no: int = 0
    date: str = ""
    panel: str = ""
    declared_total_minutes: float = 0.0
    questions: list[QuestionRecord] = field(default_factory=list)
    timings: list[PageTimingInput] = field(default_factory=list)
    supplements: list[Supplement] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "round_no": int(self.round_no),
            "date": self.date,
            "panel": self.panel,
            "declared_total_minutes": _round(self.declared_total_minutes),
            "question_total": len(self.questions),
            "questions": [item.to_dict() for item in self.questions],
            "timing_total": len(self.timings),
            "timings": [item.to_dict() for item in self.timings],
            "supplement_total": len(self.supplements),
            "supplements": [item.to_dict() for item in self.supplements],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RoundRecord":
        data = _as_mapping(payload)
        return cls(
            round_no=_as_int(data.get("round_no")
                             or data.get("round"), 0),
            date=_as_text(data.get("date")).strip(),
            panel=normalize_space(data.get("panel")
                                  or data.get("committee")),
            declared_total_minutes=_as_float(
                data.get("declared_total_minutes")
                or data.get("total_minutes")
                or data.get("timed_minutes"), 0.0),
            questions=[QuestionRecord.from_dict(item)
                       for item in _as_sequence(data.get("questions"))],
            timings=[PageTimingInput.from_dict(item)
                     for item in _as_sequence(data.get("timings")
                                             or data.get("timing"))],
            supplements=[Supplement.from_dict(item)
                         for item in _as_sequence(data.get("supplements")
                                                 or data.get("supplement"))],
        )

    def recorded_minutes(self) -> float:
        """该轮所有页的用时登记之和。"""
        return _round(sum(item.minutes for item in self.timings))

    def elapsed_seconds_total(self) -> int:
        """该轮问答（含追问）的耗时合计（秒）。"""
        total = sum(item.elapsed_seconds for item in self.questions)
        for question in self.questions:
            total += sum(fu.elapsed_seconds for fu in question.follow_ups)
        return int(total)

    def stumped_question_total(self) -> int:
        """该轮被判为「被问住」的提问数。"""
        return sum(1 for item in self.questions
                   if item.verdict == VERDICT_STUMPED)

    def follow_up_total(self) -> int:
        """该轮追问总数。"""
        return sum(len(item.follow_ups) for item in self.questions)

    def stumped_follow_up_total(self) -> int:
        """该轮被判为「被问住」的追问数。"""
        return sum(item.stumped_follow_up_count() for item in self.questions)


@dataclass
class RoundTiming:
    """一轮里逐页的计时复算结果（记录值 + 语速估算值 + 偏差）。"""

    round_no: int = 0
    slide_id: str = ""
    slide_index: int = 0
    script_words: int = 0
    words_per_minute: int = DEFAULT_WORDS_PER_MINUTE
    estimated_minutes: float = 0.0
    recorded_minutes: float = 0.0
    cumulative_recorded_minutes: float = 0.0
    cumulative_estimated_minutes: float = 0.0
    deviation_minutes: float = 0.0
    deviation_ratio: float = 0.0
    within_tolerance: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "round_no": int(self.round_no),
            "slide_id": self.slide_id,
            "slide_index": int(self.slide_index),
            "script_words": int(self.script_words),
            "words_per_minute": int(self.words_per_minute),
            "estimated_minutes": _round(self.estimated_minutes),
            "recorded_minutes": _round(self.recorded_minutes),
            "cumulative_recorded_minutes": _round(
                self.cumulative_recorded_minutes),
            "cumulative_estimated_minutes": _round(
                self.cumulative_estimated_minutes),
            "deviation_minutes": _round(self.deviation_minutes),
            "deviation_ratio": self.deviation_ratio,
            "within_tolerance": bool(self.within_tolerance),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RoundTiming":
        data = _as_mapping(payload)
        return cls(
            round_no=_as_int(data.get("round_no"), 0),
            slide_id=_as_text(data.get("slide_id")),
            slide_index=_as_int(data.get("slide_index"), 0),
            script_words=_as_int(data.get("script_words"), 0),
            words_per_minute=_as_int(data.get("words_per_minute"),
                                     DEFAULT_WORDS_PER_MINUTE),
            estimated_minutes=_as_float(data.get("estimated_minutes"), 0.0),
            recorded_minutes=_as_float(data.get("recorded_minutes"), 0.0),
            cumulative_recorded_minutes=_as_float(
                data.get("cumulative_recorded_minutes"), 0.0),
            cumulative_estimated_minutes=_as_float(
                data.get("cumulative_estimated_minutes"), 0.0),
            deviation_minutes=_as_float(data.get("deviation_minutes"), 0.0),
            deviation_ratio=_as_float(data.get("deviation_ratio"), 0.0),
            within_tolerance=_as_bool(data.get("within_tolerance"),
                                      default=True),
        )


@dataclass
class Obligation:
    """一条补答义务：由「被问住」的提问或追问展开而来。"""

    round_no: int = 0
    question_id: str = ""
    follow_up_index: int = 0
    kind: str = OBLIGATION_QUESTION
    judge_question: str = ""
    elapsed_seconds: int = 0
    closed: bool = False
    closure_mode: str = CLOSURE_NONE
    supplement_ids: list[str] = field(default_factory=list)
    plan_reference: str = ""
    plan_source: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "round_no": int(self.round_no),
            "question_id": self.question_id,
            "follow_up_index": int(self.follow_up_index),
            "kind": self.kind,
            "kind_label": OBLIGATION_LABELS.get(self.kind, self.kind),
            "judge_question": self.judge_question,
            "elapsed_seconds": int(self.elapsed_seconds),
            "closed": bool(self.closed),
            "closure_mode": self.closure_mode,
            "closure_mode_label": CLOSURE_LABELS.get(
                self.closure_mode, self.closure_mode),
            "supplement_ids": list(self.supplement_ids),
            "plan_reference": self.plan_reference,
            "plan_source": self.plan_source,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Obligation":
        data = _as_mapping(payload)
        return cls(
            round_no=_as_int(data.get("round_no"), 0),
            question_id=_as_text(data.get("question_id")),
            follow_up_index=_as_int(data.get("follow_up_index"), 0),
            kind=_as_text(data.get("kind")) or OBLIGATION_QUESTION,
            judge_question=_as_text(data.get("judge_question")),
            elapsed_seconds=_as_int(data.get("elapsed_seconds"), 0),
            closed=_as_bool(data.get("closed"), default=False),
            closure_mode=_as_text(data.get("closure_mode")) or CLOSURE_NONE,
            supplement_ids=_as_text_list(data.get("supplement_ids")),
            plan_reference=_as_text(data.get("plan_reference")),
            plan_source=_as_text(data.get("plan_source")),
            note=_as_text(data.get("note")),
        )

    def obligation_key(self) -> str:
        """义务的唯一键（轮次 + 题号 + 追问序号）。"""
        return f"R{self.round_no:02d}:{self.question_id}:F{self.follow_up_index}"


@dataclass
class ComparisonRow:
    """两轮里同一道题的表现对比。"""

    round1_question_id: str = ""
    round2_question_id: str = ""
    match_method: str = MATCH_BY_ID
    text_similarity: float = 0.0
    round1_verdict: str = VERDICT_UNKNOWN
    round2_verdict: str = VERDICT_UNKNOWN
    transition: str = TRANSITION_UNCHANGED
    round1_elapsed_seconds: int = 0
    round2_elapsed_seconds: int = 0
    elapsed_delta_seconds: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "round1_question_id": self.round1_question_id,
            "round2_question_id": self.round2_question_id,
            "match_method": self.match_method,
            "match_method_label": MATCH_LABELS.get(
                self.match_method, self.match_method),
            "text_similarity": self.text_similarity,
            "round1_verdict": self.round1_verdict,
            "round1_verdict_label": VERDICT_LABELS.get(
                self.round1_verdict, self.round1_verdict),
            "round2_verdict": self.round2_verdict,
            "round2_verdict_label": VERDICT_LABELS.get(
                self.round2_verdict, self.round2_verdict),
            "transition": self.transition,
            "transition_label": TRANSITION_LABELS.get(
                self.transition, self.transition),
            "round1_elapsed_seconds": int(self.round1_elapsed_seconds),
            "round2_elapsed_seconds": int(self.round2_elapsed_seconds),
            "elapsed_delta_seconds": int(self.elapsed_delta_seconds),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ComparisonRow":
        data = _as_mapping(payload)
        return cls(
            round1_question_id=_as_text(data.get("round1_question_id")),
            round2_question_id=_as_text(data.get("round2_question_id")),
            match_method=_as_text(data.get("match_method")) or MATCH_BY_ID,
            text_similarity=_as_float(data.get("text_similarity"), 0.0),
            round1_verdict=_as_text(data.get("round1_verdict")),
            round2_verdict=_as_text(data.get("round2_verdict")),
            transition=_as_text(data.get("transition")) or TRANSITION_UNCHANGED,
            round1_elapsed_seconds=_as_int(
                data.get("round1_elapsed_seconds"), 0),
            round2_elapsed_seconds=_as_int(
                data.get("round2_elapsed_seconds"), 0),
            elapsed_delta_seconds=_as_int(
                data.get("elapsed_delta_seconds"), 0),
        )


@dataclass
class RoundMetrics:
    """一轮模拟答辩的汇总指标。"""

    round_no: int = 0
    question_total: int = 0
    stumped_question_total: int = 0
    follow_up_total: int = 0
    stumped_follow_up_total: int = 0
    elapsed_seconds_total: int = 0
    qa_minutes_total: float = 0.0
    declared_total_minutes: float = 0.0
    recorded_total_minutes: float = 0.0
    estimated_total_minutes: float = 0.0
    deviation_minutes: float = 0.0
    deviation_ratio: float = 0.0
    timing_complete: bool = False
    missing_page_total: int = 0
    timed_page_total: int = 0
    supplement_total: int = 0
    obligation_total: int = 0
    closed_total: int = 0
    unclosed_total: int = 0
    closure_ratio: float = 0.0
    stumped_rate: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "round_no": int(self.round_no),
            "question_total": int(self.question_total),
            "stumped_question_total": int(self.stumped_question_total),
            "follow_up_total": int(self.follow_up_total),
            "stumped_follow_up_total": int(self.stumped_follow_up_total),
            "elapsed_seconds_total": int(self.elapsed_seconds_total),
            "qa_minutes_total": _round(self.qa_minutes_total),
            "declared_total_minutes": _round(self.declared_total_minutes),
            "recorded_total_minutes": _round(self.recorded_total_minutes),
            "estimated_total_minutes": _round(self.estimated_total_minutes),
            "deviation_minutes": _round(self.deviation_minutes),
            "deviation_ratio": self.deviation_ratio,
            "timing_complete": bool(self.timing_complete),
            "missing_page_total": int(self.missing_page_total),
            "timed_page_total": int(self.timed_page_total),
            "supplement_total": int(self.supplement_total),
            "obligation_total": int(self.obligation_total),
            "closed_total": int(self.closed_total),
            "unclosed_total": int(self.unclosed_total),
            "closure_ratio": self.closure_ratio,
            "stumped_rate": self.stumped_rate,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RoundMetrics":
        data = _as_mapping(payload)
        return cls(
            round_no=_as_int(data.get("round_no"), 0),
            question_total=_as_int(data.get("question_total"), 0),
            stumped_question_total=_as_int(
                data.get("stumped_question_total"), 0),
            follow_up_total=_as_int(data.get("follow_up_total"), 0),
            stumped_follow_up_total=_as_int(
                data.get("stumped_follow_up_total"), 0),
            elapsed_seconds_total=_as_int(data.get("elapsed_seconds_total"), 0),
            qa_minutes_total=_as_float(data.get("qa_minutes_total"), 0.0),
            declared_total_minutes=_as_float(
                data.get("declared_total_minutes"), 0.0),
            recorded_total_minutes=_as_float(
                data.get("recorded_total_minutes"), 0.0),
            estimated_total_minutes=_as_float(
                data.get("estimated_total_minutes"), 0.0),
            deviation_minutes=_as_float(data.get("deviation_minutes"), 0.0),
            deviation_ratio=_as_float(data.get("deviation_ratio"), 0.0),
            timing_complete=_as_bool(data.get("timing_complete"),
                                     default=False),
            missing_page_total=_as_int(data.get("missing_page_total"), 0),
            timed_page_total=_as_int(data.get("timed_page_total"), 0),
            supplement_total=_as_int(data.get("supplement_total"), 0),
            obligation_total=_as_int(data.get("obligation_total"), 0),
            closed_total=_as_int(data.get("closed_total"), 0),
            unclosed_total=_as_int(data.get("unclosed_total"), 0),
            closure_ratio=_as_float(data.get("closure_ratio"), 0.0),
            stumped_rate=_as_float(data.get("stumped_rate"), 0.0),
        )


@dataclass
class Finding:
    """一条核对结论（error 级为阻断项）。"""

    code: str = ""
    severity: str = SEVERITY_ERROR
    scope: str = ""
    subject: str = ""
    detail: str = ""
    evidence: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "scope": self.scope,
            "subject": self.subject,
            "detail": self.detail,
            "evidence": self.evidence,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Finding":
        data = _as_mapping(payload)
        severity = _as_text(data.get("severity")).strip() or SEVERITY_WARNING
        if severity not in (SEVERITY_ERROR, SEVERITY_WARNING, SEVERITY_INFO):
            severity = SEVERITY_WARNING
        return cls(
            code=_as_text(data.get("code")),
            severity=severity,
            scope=_as_text(data.get("scope")),
            subject=_as_text(data.get("subject")),
            detail=_as_text(data.get("detail")),
            evidence=_as_text(data.get("evidence")),
        )


@dataclass
class MockDefenseBundle:
    """模拟答辩与补答闭环的全部结构化结论。"""

    slides: list[SlidePage] = field(default_factory=list)
    qa_items: list[QaItem] = field(default_factory=list)
    rounds: list[RoundRecord] = field(default_factory=list)
    timings: list[RoundTiming] = field(default_factory=list)
    obligations: list[Obligation] = field(default_factory=list)
    comparisons: list[ComparisonRow] = field(default_factory=list)
    round_metrics: list[RoundMetrics] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    words_per_minute: int = DEFAULT_WORDS_PER_MINUTE
    timing_tolerance_minutes: float = TIMING_ABSOLUTE_TOLERANCE
    timing_relative_tolerance: float = TIMING_RELATIVE_TOLERANCE
    upstream: dict[str, Any] = field(default_factory=dict)
    defense: dict[str, Any] = field(default_factory=dict)
    signoff: dict[str, Any] = field(default_factory=dict)
    closure_ratio: float = 0.0
    improvement_rate: float = 0.0
    comparable_question_total: int = 0
    overall_state: str = STATE_NEEDS_REWORK
    generated_at: str = ""
    mode: str = "real"
    data_origin: str = DATA_ORIGIN_REAL
    fingerprint: str = ""
    human_gate_state: str = HUMAN_AWAITING
    human_confirmed_by: str = ""
    human_confirmed_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_inputs": spec_of(STEP_NUM).inputs,
            "spec_outputs": spec_of(STEP_NUM).outputs,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "slides": [item.to_dict() for item in self.slides],
            "qa_items": [item.to_dict() for item in self.qa_items],
            "rounds": [item.to_dict() for item in self.rounds],
            "timings": [item.to_dict() for item in self.timings],
            "obligations": [item.to_dict() for item in self.obligations],
            "comparisons": [item.to_dict() for item in self.comparisons],
            "round_metrics": [item.to_dict() for item in self.round_metrics],
            "findings": [item.to_dict() for item in self.findings],
            "words_per_minute": int(self.words_per_minute),
            "timing_tolerance_minutes": _round(
                self.timing_tolerance_minutes),
            "timing_relative_tolerance": _round(
                self.timing_relative_tolerance),
            "upstream": dict(self.upstream),
            "defense": dict(self.defense),
            "signoff": dict(self.signoff),
            "closure_ratio": self.closure_ratio,
            "improvement_rate": self.improvement_rate,
            "comparable_question_total": int(self.comparable_question_total),
            "overall_state": self.overall_state,
            "generated_at": self.generated_at,
            "mode": self.mode,
            "data_origin": self.data_origin,
            "fingerprint": self.fingerprint,
            "human_gate_state": self.human_gate_state,
            "human_confirmed_by": self.human_confirmed_by,
            "human_confirmed_at": self.human_confirmed_at,
            "counts": {
                "slide_total": len(self.slides),
                "qa_item_total": len(self.qa_items),
                "round_total": len(self.rounds),
                "timing_row_total": len(self.timings),
                "obligation_total": len(self.obligations),
                "closed_obligation_total": sum(
                    1 for item in self.obligations if item.closed),
                "unclosed_obligation_total": sum(
                    1 for item in self.obligations if not item.closed),
                "comparison_row_total": len(self.comparisons),
                "stumped_question_total": sum(
                    item.stumped_question_total for item in self.round_metrics),
                "stumped_follow_up_total": sum(
                    item.stumped_follow_up_total for item in self.round_metrics),
            },
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MockDefenseBundle":
        data = _as_mapping(payload)
        return cls(
            slides=[SlidePage.from_dict(item)
                    for item in _as_sequence(data.get("slides"))],
            qa_items=[QaItem.from_dict(item)
                       for item in _as_sequence(data.get("qa_items"))],
            rounds=[RoundRecord.from_dict(item)
                    for item in _as_sequence(data.get("rounds"))],
            timings=[RoundTiming.from_dict(item)
                     for item in _as_sequence(data.get("timings"))],
            obligations=[Obligation.from_dict(item)
                         for item in _as_sequence(data.get("obligations"))],
            comparisons=[ComparisonRow.from_dict(item)
                         for item in _as_sequence(data.get("comparisons"))],
            round_metrics=[RoundMetrics.from_dict(item)
                           for item in _as_sequence(data.get("round_metrics"))],
            findings=[Finding.from_dict(item)
                      for item in _as_sequence(data.get("findings"))],
            words_per_minute=_as_int(data.get("words_per_minute"),
                                     DEFAULT_WORDS_PER_MINUTE),
            timing_tolerance_minutes=_as_float(
                data.get("timing_tolerance_minutes"),
                TIMING_ABSOLUTE_TOLERANCE),
            timing_relative_tolerance=_as_float(
                data.get("timing_relative_tolerance"),
                TIMING_RELATIVE_TOLERANCE),
            upstream=dict(_as_mapping(data.get("upstream"))),
            defense=dict(_as_mapping(data.get("defense"))),
            signoff=dict(_as_mapping(data.get("signoff"))),
            closure_ratio=_as_float(data.get("closure_ratio"), 0.0),
            improvement_rate=_as_float(data.get("improvement_rate"), 0.0),
            comparable_question_total=_as_int(
                data.get("comparable_question_total"), 0),
            overall_state=_as_text(data.get("overall_state"))
            or STATE_NEEDS_REWORK,
            generated_at=_as_text(data.get("generated_at")),
            mode=_as_text(data.get("mode")) or "real",
            data_origin=_as_text(data.get("data_origin"))
            or DATA_ORIGIN_REAL,
            fingerprint=_as_text(data.get("fingerprint")),
            human_gate_state=_as_text(data.get("human_gate_state"))
            or HUMAN_AWAITING,
            human_confirmed_by=_as_text(data.get("human_confirmed_by")),
            human_confirmed_at=_as_text(data.get("human_confirmed_at")),
        )

    def error_findings(self) -> list[Finding]:
        """阻断性问题列表。"""
        return [item for item in self.findings
                if item.severity == SEVERITY_ERROR]

    def warning_findings(self) -> list[Finding]:
        """提示级问题列表。"""
        return [item for item in self.findings
                if item.severity == SEVERITY_WARNING]

    def unclosed_obligations(self) -> list[Obligation]:
        """补答闭环差集：没有补答也没有预案的义务。"""
        return [item for item in self.obligations if not item.closed]

    def qa_item_by_id(self, question_id: str) -> QaItem | None:
        """按题号取 QA 条目；不存在时返回 None。"""
        for item in self.qa_items:
            if item.question_id == question_id:
                return item
        return None

    def round_by_no(self, round_no: int) -> RoundRecord | None:
        """按轮次号取轮次记录；不存在时返回 None。"""
        for item in self.rounds:
            if item.round_no == round_no:
                return item
        return None


# ---------------------------------------------------------------------------
# 6. 输入解析：把录入材料结构化为数据模型
# ---------------------------------------------------------------------------


def parse_slides(raw: Any) -> list[SlidePage]:
    """解析答辩 slides 列表；编号重复、缺编号、缺标题一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise SlideStructureError("输入缺少非空的 slides 列表")
    slides: list[SlidePage] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise SlideStructureError(
                f"slides[{index}] 不是对象（收到 {type(item).__name__}）")
        slide = SlidePage.from_dict(item)
        slide.index = index + 1
        if not slide.slide_id:
            raise SlideStructureError(f"slides[{index}] 缺少 slide_id")
        if slide.slide_id in seen:
            raise SlideStructureError(f"幻灯片编号重复：{slide.slide_id}")
        if not slide.title:
            raise SlideStructureError(
                f"slides[{index}]（{slide.slide_id}）缺少 title")
        if slide.script_words < 0:
            raise SlideStructureError(
                f"slides[{index}]（{slide.slide_id}）的讲稿词数不能为负")
        seen.add(slide.slide_id)
        slides.append(slide)
    return slides


def parse_qa_bank(raw: Any) -> list[QaItem]:
    """解析 QA 库；编号重复、缺编号、缺题干一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise QaBankStructureError("输入缺少非空的 qa_bank 列表")
    bank: list[QaItem] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise QaBankStructureError(
                f"qa_bank[{index}] 不是对象（收到 {type(item).__name__}）")
        qa = QaItem.from_dict(item)
        if not qa.question_id:
            raise QaBankStructureError(f"qa_bank[{index}] 缺少 question_id")
        if qa.question_id in seen:
            raise QaBankStructureError(f"QA 题目编号重复：{qa.question_id}")
        if not qa.text:
            raise QaBankStructureError(
                f"qa_bank[{index}]（{qa.question_id}）缺少题干")
        seen.add(qa.question_id)
        bank.append(qa)
    return bank


def parse_supplements(raw: Any, round_no: int) -> list[Supplement]:
    """解析一轮里的补答记录；编号重复、缺编号、缺正文一律抛错。"""
    items = _as_sequence(raw)
    supplements: list[Supplement] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise RoundStructureError(
                f"第 {round_no} 轮 supplements[{index}] 不是对象"
                f"（收到 {type(item).__name__}）")
        supplement = Supplement.from_dict(item)
        if not supplement.supplement_id:
            supplement.supplement_id = f"SUP-R{round_no:02d}-{index + 1:02d}"
        if supplement.supplement_id in seen:
            raise RoundStructureError(
                f"第 {round_no} 轮补答编号重复：{supplement.supplement_id}")
        if not supplement.question_id:
            raise RoundStructureError(
                f"第 {round_no} 轮补答 {supplement.supplement_id} 缺少 question_id")
        if not supplement.content:
            raise RoundStructureError(
                f"第 {round_no} 轮补答 {supplement.supplement_id} 缺少补答内容")
        if supplement.follow_up_index < 0:
            raise RoundStructureError(
                f"第 {round_no} 轮补答 {supplement.supplement_id} 的追问序号不能为负")
        seen.add(supplement.supplement_id)
        supplements.append(supplement)
    return supplements


def parse_timings(raw: Any, round_no: int) -> list[PageTimingInput]:
    """解析一轮里的逐页计时记录；缺页号、分钟数为负一律抛错。"""
    items = _as_sequence(raw)
    timings: list[PageTimingInput] = []
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise TimingRecordError(
                f"第 {round_no} 轮 timings[{index}] 不是对象"
                f"（收到 {type(item).__name__}）")
        timing = PageTimingInput.from_dict(item)
        if not timing.slide_id:
            raise TimingRecordError(
                f"第 {round_no} 轮 timings[{index}] 缺少 slide_id")
        if timing.minutes < 0:
            raise TimingRecordError(
                f"第 {round_no} 轮 {timing.slide_id} 的用时不能为负")
        timings.append(timing)
    return timings


def parse_rounds(raw: Any) -> list[RoundRecord]:
    """解析模拟答辩轮次；轮数必须恰为 2，轮次编号不得重复。"""
    items = _as_sequence(raw)
    if len(items) != REQUIRED_ROUNDS:
        raise RoundStructureError(
            f"模拟答辩必须有且只有 {REQUIRED_ROUNDS} 轮，收到 {len(items)} 轮")
    rounds: list[RoundRecord] = []
    seen: set[int] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise RoundStructureError(
                f"rounds[{index}] 不是对象（收到 {type(item).__name__}）")
        record = RoundRecord.from_dict(item)
        if record.round_no <= 0:
            record.round_no = index + 1
        if record.round_no in seen:
            raise RoundStructureError(f"轮次编号重复：{record.round_no}")
        if not record.questions:
            raise RoundStructureError(
                f"第 {record.round_no} 轮没有任何提问记录")
        seen.add(record.round_no)
        record.timings = parse_timings(
            _as_sequence(item.get("timings") or item.get("timing")),
            record.round_no)
        record.supplements = parse_supplements(
            _as_sequence(item.get("supplements") or item.get("supplement")),
            record.round_no)
        rounds.append(record)
    rounds.sort(key=lambda entry: entry.round_no)
    return rounds


def parse_signoff(raw: Any) -> dict[str, Any]:
    """解析人工签署记录；状态非法时按 pending 处理并保留原值。"""
    data = _as_mapping(raw)
    status = normalize_space(data.get("status")).casefold()
    if status not in (HUMAN_CONFIRMED, "pending"):
        status = "pending"
    return {
        "status": status,
        "signed_by": normalize_space(data.get("signed_by")),
        "signed_at": _as_text(data.get("signed_at")).strip(),
        "note": normalize_space(data.get("note")),
    }


def parse_input(payload: Any) -> dict[str, Any]:
    """把整份输入解析为各部分模型；缺字段立即抛错。"""
    if not isinstance(payload, Mapping):
        raise MockDefenseSchemaError(
            f"输入必须是 JSON 对象，收到 {type(payload).__name__}")
    data = {str(key): value for key, value in payload.items()}
    defense = _as_mapping(data.get("defense"))
    speaking = _as_mapping(data.get("speaking"))
    words_per_minute = _as_int(speaking.get("words_per_minute"),
                               DEFAULT_WORDS_PER_MINUTE)
    if words_per_minute <= 0:
        raise TimingRecordError(
            f"语速必须是正整数，收到 {words_per_minute}")
    return {
        "raw": data,
        "synthetic": _as_bool(data.get("synthetic"), default=False),
        "notice": _as_text(data.get("notice")).strip(),
        "evidence_origin": _as_text(data.get("evidence_origin")).strip(),
        "defense": {
            "title": normalize_space(defense.get("title")),
            "presenter": normalize_space(defense.get("presenter")),
            "occasion": normalize_space(defense.get("occasion")),
            "date": _as_text(defense.get("date")).strip(),
        },
        "slides": parse_slides(data.get("slides")),
        "qa_bank": parse_qa_bank(data.get("qa_bank")),
        "rounds": parse_rounds(data.get("rounds")),
        "signoff": parse_signoff(data.get("signoff")),
        "words_per_minute": words_per_minute,
        "timing_tolerance_minutes": _as_float(
            speaking.get("timing_tolerance_minutes"),
            TIMING_ABSOLUTE_TOLERANCE),
        "timing_relative_tolerance": _as_float(
            speaking.get("timing_relative_tolerance"),
            TIMING_RELATIVE_TOLERANCE),
    }


# ---------------------------------------------------------------------------
# 7. 核心算法一：两轮完整计时（逐页覆盖 + 语速估算复算）
# ---------------------------------------------------------------------------


def slide_estimated_minutes(slide: SlidePage, words_per_minute: int
                             ) -> float:
    """按「讲稿词数 ÷ 语速」复算一页的估算用时（分钟）。"""
    return estimate_minutes(slide.script_words, words_per_minute)


def timing_tolerance_for(estimated_total: float,
                          absolute_tolerance: float,
                          relative_tolerance: float) -> float:
    """允许的偏差上限 = 绝对下限与相对比例取大者。"""
    return max(float(absolute_tolerance),
               float(relative_tolerance) * float(estimated_total))


def build_round_timings(record: RoundRecord,
                         slides: Sequence[SlidePage],
                         words_per_minute: int,
                         *,
                         absolute_tolerance: float = TIMING_ABSOLUTE_TOLERANCE,
                         relative_tolerance: float = TIMING_RELATIVE_TOLERANCE
                         ) -> tuple[list[RoundTiming], list[Finding],
                                    dict[str, Any]]:
    """复算一轮的逐页计时，并核对「逐页不漏、合计一致」。

    返回 ``(逐页计时, 问题清单, 指标)``：

    * 每一页都必须有一次用时登记——缺页记阻断级 ``MISSING_PAGE_TIMING``；
    * 同一页重复登记记阻断级 ``DUPLICATE_PAGE_TIMING``；
    * 登记了 slides 里不存在的页记提示级 ``UNKNOWN_TIMING_SLIDE``；
    * 该轮「记录用时合计」必须与申报总用时一致（容差
      ``ROUND_TOTAL_TOLERANCE``），否则记阻断级 ``ROUND_TOTAL_MISMATCH``；
    * 记录用时与语速估算用时的偏差逐页与逐轮记录，偏差超过容差记提示级
      ``TIMING_DEVIATION``（现场语速与估算不同是正常现象，故不阻断）。
    """
    findings: list[Finding] = []
    slide_ids = [slide.slide_id for slide in slides]
    known = set(slide_ids)
    recorded: dict[str, float] = {}
    duplicate_ids: list[str] = []
    unknown_ids: list[str] = []
    for timing in record.timings:
        if timing.slide_id not in known:
            unknown_ids.append(timing.slide_id)
            continue
        if timing.slide_id in recorded:
            duplicate_ids.append(timing.slide_id)
            continue
        recorded[timing.slide_id] = timing.minutes

    missing_ids = [slide_id for slide_id in slide_ids
                   if slide_id not in recorded]
    if missing_ids:
        findings.append(Finding(
            code=CODE_MISSING_PAGE_TIMING,
            severity=SEVERITY_ERROR,
            scope=f"round_{record.round_no:02d}",
            subject="、".join(missing_ids),
            detail=(f"第 {record.round_no} 轮有 {len(missing_ids)} 页没有用时"
                    f"记录（{'、'.join(missing_ids)}）：两轮完整计时要求每一页"
                    "都留下用时登记，缺页即不合格"),
            evidence=ARTIFACT_TIMING_CSV))
    if duplicate_ids:
        findings.append(Finding(
            code=CODE_DUPLICATE_PAGE_TIMING,
            severity=SEVERITY_ERROR,
            scope=f"round_{record.round_no:02d}",
            subject="、".join(sorted(set(duplicate_ids))),
            detail=(f"第 {record.round_no} 轮的页 "
                    f"{'、'.join(sorted(set(duplicate_ids)))} 有重复的用时登记，"
                    "同一页只能有一次用时记录"),
            evidence=ARTIFACT_TIMING_CSV))
    if unknown_ids:
        findings.append(Finding(
            code=CODE_UNKNOWN_TIMING_SLIDE,
            severity=SEVERITY_WARNING,
            scope=f"round_{record.round_no:02d}",
            subject="、".join(sorted(set(unknown_ids))),
            detail=(f"第 {record.round_no} 轮登记了 slides 里不存在的页 "
                    f"{'、'.join(sorted(set(unknown_ids)))}，这些登记不计入"
                    "逐页计时核对"),
            evidence=ARTIFACT_TIMING_CSV))

    recorded_total = _round(sum(recorded.get(slide_id, 0.0)
                                for slide_id in slide_ids))
    estimated_total = _round(sum(slide_estimated_minutes(slide,
                                                         words_per_minute)
                                 for slide in slides))
    if record.declared_total_minutes and abs(
            record.declared_total_minutes - recorded_total) > ROUND_TOTAL_TOLERANCE:
        findings.append(Finding(
            code=CODE_ROUND_TOTAL_MISMATCH,
            severity=SEVERITY_ERROR,
            scope=f"round_{record.round_no:02d}",
            subject=f"round_{record.round_no:02d}",
            detail=(f"第 {record.round_no} 轮申报总用时 "
                    f"{record.declared_total_minutes:.4f} 分钟，逐页记录合计 "
                    f"{recorded_total:.4f} 分钟，两者不一致（容差 "
                    f"{ROUND_TOTAL_TOLERANCE} 分钟）"),
            evidence=ARTIFACT_TIMING_CSV))

    deviation = _round(recorded_total - estimated_total)
    allowed = timing_tolerance_for(estimated_total, absolute_tolerance,
                                    relative_tolerance)
    deviation_ratio = _ratio(deviation, estimated_total)
    if abs(deviation) > allowed:
        findings.append(Finding(
            code=CODE_TIMING_DEVIATION,
            severity=SEVERITY_WARNING,
            scope=f"round_{record.round_no:02d}",
            subject=f"round_{record.round_no:02d}",
            detail=(f"第 {record.round_no} 轮记录用时 {recorded_total:.4f} 分钟，"
                    f"按讲稿词数与语速 {words_per_minute} 词/分 估算为 "
                    f"{estimated_total:.4f} 分钟，偏差 {deviation:.4f} 分钟"
                    f"（允许 ±{allowed:.4f} 分钟）"),
            evidence=ARTIFACT_TIMING_CSV))

    timings: list[RoundTiming] = []
    cumulative_recorded = 0.0
    cumulative_estimated = 0.0
    for index, slide in enumerate(slides):
        estimated = slide_estimated_minutes(slide, words_per_minute)
        used = _round(recorded.get(slide.slide_id, 0.0))
        cumulative_recorded = _round(cumulative_recorded + used)
        cumulative_estimated = _round(cumulative_estimated + estimated)
        page_deviation = _round(used - estimated)
        page_allowed = timing_tolerance_for(estimated, absolute_tolerance,
                                            relative_tolerance)
        timings.append(RoundTiming(
            round_no=record.round_no,
            slide_id=slide.slide_id,
            slide_index=index + 1,
            script_words=slide.script_words,
            words_per_minute=words_per_minute,
            estimated_minutes=estimated,
            recorded_minutes=used,
            cumulative_recorded_minutes=cumulative_recorded,
            cumulative_estimated_minutes=cumulative_estimated,
            deviation_minutes=page_deviation,
            deviation_ratio=_ratio(page_deviation, estimated),
            within_tolerance=abs(page_deviation) <= page_allowed,
        ))

    qa_minutes = _round(record.elapsed_seconds_total() / SECONDS_PER_MINUTE)
    if qa_minutes > recorded_total + ROUND_TOTAL_TOLERANCE:
        findings.append(Finding(
            code=CODE_QA_TIME_EXCEEDS_ROUND,
            severity=SEVERITY_WARNING,
            scope=f"round_{record.round_no:02d}",
            subject=f"round_{record.round_no:02d}",
            detail=(f"第 {record.round_no} 轮问答耗时合计 {qa_minutes:.4f} 分钟，"
                    f"超过该轮逐页计时合计 {recorded_total:.4f} 分钟，请核对"
                    "两套计时是否登记在同一口径上"),
            evidence=ARTIFACT_TIMING_CSV))

    metrics = {
        "round_no": record.round_no,
        "page_total": len(slides),
        "timed_page_total": len(recorded),
        "missing_page_ids": list(missing_ids),
        "duplicate_page_ids": sorted(set(duplicate_ids)),
        "unknown_page_ids": sorted(set(unknown_ids)),
        "recorded_total_minutes": recorded_total,
        "estimated_total_minutes": estimated_total,
        "declared_total_minutes": _round(record.declared_total_minutes),
        "deviation_minutes": deviation,
        "deviation_ratio": deviation_ratio,
        "allowed_deviation_minutes": _round(allowed),
        "qa_minutes_total": qa_minutes,
        "elapsed_seconds_total": record.elapsed_seconds_total(),
        "timing_complete": not missing_ids and not duplicate_ids,
    }
    return timings, findings, metrics


# ---------------------------------------------------------------------------
# 8. 核心算法二：补答闭环（被问住的提问与追问都必须有补答或预案）
# ---------------------------------------------------------------------------


def build_obligations(rounds: Sequence[RoundRecord]) -> list[Obligation]:
    """把「被问住」的提问与追问展开成补答义务清单。

    判定口径（保守）：
        * 提问被问住 → 产生一条 ``question`` 义务；
        * 追问被问住 → 产生一条 ``follow_up`` 义务（追问序号从 1 开始）；
        * 判定缺失或无法识别的提问，**按被问住处理**（宁可多补，不可漏检）。

    追问与提问被同等计数：不允许用「问题本身答上了」抹掉追问的义务。
    """
    obligations: list[Obligation] = []
    for record in rounds:
        for question in record.questions:
            if question.verdict != VERDICT_PASSED:
                obligations.append(Obligation(
                    round_no=record.round_no,
                    question_id=question.question_id,
                    follow_up_index=0,
                    kind=OBLIGATION_QUESTION,
                    judge_question=question.judge_question,
                    elapsed_seconds=question.elapsed_seconds,
                ))
            for index, follow_up in enumerate(question.follow_ups, 1):
                if follow_up.verdict != VERDICT_PASSED:
                    obligations.append(Obligation(
                        round_no=record.round_no,
                        question_id=question.question_id,
                        follow_up_index=index,
                        kind=OBLIGATION_FOLLOW_UP,
                        judge_question=follow_up.text,
                        elapsed_seconds=follow_up.elapsed_seconds,
                    ))
    return obligations


def index_supplements(rounds: Sequence[RoundRecord]
                      ) -> dict[tuple[int, str, int], list[str]]:
    """建立「(轮次, 题号, 追问序号) → 补答编号」的索引。"""
    index: dict[tuple[int, str, int], list[str]] = {}
    for record in rounds:
        for supplement in record.supplements:
            key = (record.round_no, supplement.question_id,
                   supplement.follow_up_index)
            index.setdefault(key, []).append(supplement.supplement_id)
    return index


def resolve_closures(obligations: Sequence[Obligation],
                     rounds: Sequence[RoundRecord],
                     qa_index: Mapping[str, QaItem],
                     upstream_plans: Mapping[str, dict[str, str]] | None = None
                     ) -> tuple[list[Obligation], list[Finding]]:
    """判定每条补答义务是否已关闭。

    关闭来源（按优先级）：
        1. **补答**：该轮存在与义务精确对应的补答记录（追问序号一致，
           追问序号 0 表示针对提问本身）；
        2. **预案**：该题在 QA 库里已成文的预案（三要素齐全）；
        3. **上游预案**：上游 091 题库中该题已成文的预案（若上游可用）。

    仍未关闭的义务进入差集，并按「提问 / 追问」分别记阻断级问题码。
    """
    findings: list[Finding] = []
    supplement_index = index_supplements(rounds)
    upstream_map = dict(upstream_plans or {})
    resolved: list[Obligation] = []
    for obligation in obligations:
        key = (obligation.round_no, obligation.question_id,
               obligation.follow_up_index)
        supplement_ids = list(supplement_index.get(key, []))
        if supplement_ids:
            obligation.closed = True
            obligation.closure_mode = CLOSURE_SUPPLEMENT
            obligation.supplement_ids = supplement_ids
            obligation.plan_source = ""
            obligation.note = (f"由该轮补答 "
                               f"{'、'.join(supplement_ids)} 关闭")
            resolved.append(obligation)
            continue
        qa_item = qa_index.get(obligation.question_id)
        if qa_item is not None and qa_item.plan_is_complete():
            obligation.closed = True
            obligation.closure_mode = CLOSURE_PLAN
            obligation.plan_reference = qa_item.question_id
            obligation.plan_source = "qa_bank"
            obligation.note = ("由该题在 QA 库中已成文的预案关闭"
                               "（受限因素 / 替代证据 / 计划补做 三要素齐全）")
            resolved.append(obligation)
            continue
        upstream_plan = upstream_map.get(obligation.question_id)
        if upstream_plan and plan_is_complete(upstream_plan):
            obligation.closed = True
            obligation.closure_mode = CLOSURE_PLAN_UPSTREAM
            obligation.plan_reference = obligation.question_id
            obligation.plan_source = f"upstream_{UPSTREAM_QA:03d}"
            obligation.note = ("由上游 091 题库中该题已成文的预案关闭")
            resolved.append(obligation)
            continue
        obligation.closed = False
        obligation.closure_mode = CLOSURE_NONE
        if qa_item is not None and qa_item.plan_missing_parts:
            missing_labels = "、".join(
                PLAN_PART_LABELS.get(part, part)
                for part in qa_item.plan_missing_parts)
            obligation.note = (f"该题预案未成文（缺 {missing_labels}），"
                                "且没有对应的补答记录")
            findings.append(Finding(
                code=CODE_INCOMPLETE_PLAN,
                severity=SEVERITY_WARNING,
                scope=f"round_{obligation.round_no:02d}",
                subject=obligation.question_id,
                detail=(f"第 {obligation.round_no} 轮题目 "
                        f"{obligation.question_id} 的预案缺少要素：{missing_labels}；"
                        "预案不完整时不能用来关闭补答义务"),
                evidence=ARTIFACT_CLOSURE_CSV))
        else:
            obligation.note = "既没有补答记录，也没有成文的预案"
        resolved.append(obligation)

    for obligation in resolved:
        if obligation.closed:
            continue
        if obligation.kind == OBLIGATION_FOLLOW_UP:
            findings.append(Finding(
                code=CODE_FOLLOW_UP_UNCLOSED,
                severity=SEVERITY_ERROR,
                scope=f"round_{obligation.round_no:02d}",
                subject=obligation.obligation_key(),
                detail=(f"第 {obligation.round_no} 轮题目 "
                        f"{obligation.question_id} 的第 "
                        f"{obligation.follow_up_index} 次追问被判为被问住，"
                        "但既没有针对该追问的补答，也没有成文的预案"),
                evidence=ARTIFACT_CLOSURE_CSV))
        else:
            findings.append(Finding(
                code=CODE_STUMPED_QUESTION_UNCLOSED,
                severity=SEVERITY_ERROR,
                scope=f"round_{obligation.round_no:02d}",
                subject=obligation.obligation_key(),
                detail=(f"第 {obligation.round_no} 轮题目 "
                        f"{obligation.question_id} 被判为被问住，"
                        "但既没有补答记录，也没有成文的预案"),
                evidence=ARTIFACT_CLOSURE_CSV))
    return resolved, findings


# ---------------------------------------------------------------------------
# 9. 核心算法三：两轮结果对比（同一题在两轮的表现变化）
# ---------------------------------------------------------------------------


def classify_transition(first_verdict: str, second_verdict: str) -> str:
    """把两轮判定映射为转变类型。"""
    if first_verdict == VERDICT_STUMPED and second_verdict == VERDICT_PASSED:
        return TRANSITION_IMPROVED
    if first_verdict == VERDICT_STUMPED and second_verdict == VERDICT_STUMPED:
        return TRANSITION_PERSISTED
    if first_verdict == VERDICT_PASSED and second_verdict == VERDICT_STUMPED:
        return TRANSITION_REGRESSED
    return TRANSITION_UNCHANGED


def best_text_match(source: QuestionRecord,
                     candidates: Sequence[QuestionRecord],
                     threshold: float) -> tuple[QuestionRecord | None, float]:
    """在候选中找出与 source 问题文本最相似的记录。

    相似度用 Jaro-Winkler（比较前先做规范化：折叠空白、去标点、小写）。
    相似度不低于阈值才算匹配；没有合格候选时返回 (None, 0.0)。
    """
    source_key = normalize_key(source.judge_question)
    best: QuestionRecord | None = None
    best_score = 0.0
    for candidate in candidates:
        score = jaro_winkler(source_key, normalize_key(candidate.judge_question))
        if score > best_score + 1e-12:
            best_score = score
            best = candidate
    if best is None or best_score < threshold:
        return None, _round(best_score)
    return best, _round(best_score)


def build_round_comparison(rounds: Sequence[RoundRecord],
                            *,
                            threshold: float = CROSS_ROUND_MATCH_THRESHOLD
                            ) -> tuple[list[ComparisonRow], dict[str, Any]]:
    """把两轮问到的同一道题配对，并逐题给出转变判定。

    配对顺序：先按题号精确配对；题号不同的再用问题文本相似度配对
    （相似度不低于阈值，且只从未被配上的候选里挑）。配不上的题分别记为
    「仅第一轮 / 仅第二轮」。
    """
    if len(rounds) < 2:
        raise ClosureComputationError(
            "两轮对比至少需要 2 轮记录，"
            f"当前只有 {len(rounds)} 轮")
    first_round, second_round = rounds[0], rounds[1]
    rows: list[ComparisonRow] = []
    used_second: set[int] = set()

    for first_question in first_round.questions:
        partner: QuestionRecord | None = None
        partner_index = -1
        method = MATCH_BY_ID
        for index, second_question in enumerate(second_round.questions):
            if index in used_second:
                continue
            if second_question.question_id == first_question.question_id:
                partner = second_question
                partner_index = index
                break
        best_score = 0.0
        if partner is None:
            candidates = [(index, question)
                          for index, question in enumerate(second_round.questions)
                          if index not in used_second]
            candidate, score = best_text_match(first_question,
                                               [item[1] for item in candidates],
                                               threshold)
            best_score = score
            if candidate is not None:
                for index, question in candidates:
                    if question is candidate:
                        partner = question
                        partner_index = index
                        method = MATCH_BY_TEXT
                        break
        if partner is None:
            rows.append(ComparisonRow(
                round1_question_id=first_question.question_id,
                round2_question_id="",
                match_method=MATCH_ONLY_FIRST,
                text_similarity=best_score,
                round1_verdict=first_question.verdict,
                round2_verdict=VERDICT_UNKNOWN,
                transition=TRANSITION_UNCHANGED,
                round1_elapsed_seconds=first_question.elapsed_seconds,
                round2_elapsed_seconds=0,
                elapsed_delta_seconds=-first_question.elapsed_seconds,
            ))
            continue
        similarity = _round(jaro_winkler(
            normalize_key(first_question.judge_question),
            normalize_key(partner.judge_question)))
        rows.append(ComparisonRow(
            round1_question_id=first_question.question_id,
            round2_question_id=partner.question_id,
            match_method=method,
            text_similarity=similarity,
            round1_verdict=first_question.verdict,
            round2_verdict=partner.verdict,
            transition=classify_transition(first_question.verdict,
                                          partner.verdict),
            round1_elapsed_seconds=first_question.elapsed_seconds,
            round2_elapsed_seconds=partner.elapsed_seconds,
            elapsed_delta_seconds=(partner.elapsed_seconds
                                   - first_question.elapsed_seconds),
        ))
        used_second.add(partner_index)

    for index, second_question in enumerate(second_round.questions):
        if index in used_second:
            continue
        rows.append(ComparisonRow(
            round1_question_id="",
            round2_question_id=second_question.question_id,
            match_method=MATCH_ONLY_SECOND,
            text_similarity=0.0,
            round1_verdict=VERDICT_UNKNOWN,
            round2_verdict=second_question.verdict,
            transition=TRANSITION_UNCHANGED,
            round1_elapsed_seconds=0,
            round2_elapsed_seconds=second_question.elapsed_seconds,
            elapsed_delta_seconds=second_question.elapsed_seconds,
        ))

    comparable = [row for row in rows
                  if row.match_method in (MATCH_BY_ID, MATCH_BY_TEXT)]
    improved = sum(1 for row in comparable
                   if row.transition == TRANSITION_IMPROVED)
    persisted = sum(1 for row in comparable
                    if row.transition == TRANSITION_PERSISTED)
    regressed = sum(1 for row in comparable
                    if row.transition == TRANSITION_REGRESSED)
    unchanged = sum(1 for row in comparable
                    if row.transition == TRANSITION_UNCHANGED)
    metrics = {
        "comparison_row_total": len(rows),
        "comparable_total": len(comparable),
        "improved_total": improved,
        "persisted_total": persisted,
        "regressed_total": regressed,
        "unchanged_total": unchanged,
        "improvement_rate": _ratio(improved, len(comparable)),
        "match_by_id_total": sum(1 for row in rows
                                 if row.match_method == MATCH_BY_ID),
        "match_by_text_total": sum(1 for row in rows
                                    if row.match_method == MATCH_BY_TEXT),
        "only_first_total": sum(1 for row in rows
                                if row.match_method == MATCH_ONLY_FIRST),
        "only_second_total": sum(1 for row in rows
                                 if row.match_method == MATCH_ONLY_SECOND),
        "match_threshold": _round(threshold),
    }
    return rows, metrics


def detect_near_duplicate_across_rounds(rounds: Sequence[RoundRecord],
                                         *,
                                         threshold: float = NEAR_DUPLICATE_THRESHOLD
                                         ) -> list[str]:
    """跨轮近重复问题检测（返回「第一轮题号~第二轮题号」形式的描述）。"""
    if len(rounds) < 2:
        return []
    first_round, second_round = rounds[0], rounds[1]
    pairs: list[str] = []
    for first_question in first_round.questions:
        for second_question in second_round.questions:
            if first_question.question_id == second_question.question_id:
                continue
            score = jaro_winkler(normalize_key(first_question.judge_question),
                                 normalize_key(second_question.judge_question))
            if score >= threshold:
                pairs.append(f"{first_question.question_id}~"
                             f"{second_question.question_id}")
    return pairs


# ---------------------------------------------------------------------------
# 10. 上游读取与交叉核对（098 答辩 slides / 091 QA 库）
# ---------------------------------------------------------------------------


def read_upstream_slides(ctx: Any) -> dict[str, Any]:
    """读取上游 098 答辩 slides（可选）；缺失不算失败，如实记不可用。

    上游 098 的主产物是 PDF（合法 PDF 1.4），本步只登记它有多少页、多少
    字节，并对同目录下的结构化报告做一次交叉核对；不复制、不改写其内容。
    """
    spec = spec_of(UPSTREAM_SLIDES)
    view = ctx.upstream(UPSTREAM_SLIDES, optional=True)
    if view is None:
        return {
            "step": UPSTREAM_SLIDES,
            "label": spec.slug,
            "artifact": spec.artifact_rel,
            "available": False,
            "path": "",
            "sha256": "",
            "byte_length": 0,
            "page_total": 0,
            "slide_total": 0,
            "detail": "",
            "reason": (f"上游 {UPSTREAM_SLIDES:03d} 产物不存在（按可选输入处理，"
                       "不推断其内容）"),
        }
    byte_length = 0
    page_total = 0
    digest = ""
    slide_total = 0
    detail = ""
    try:
        payload = _Path(view.path).read_bytes()
        byte_length = len(payload)
        digest = io.sha256_bytes(payload)
        page_total = len(PDF_PAGE_MARK_RE.findall(payload))
        detail = (f"按 /Type /Page 计得 {page_total} 个页面对象，"
                  f"{byte_length} 字节")
    except (OSError, ValueError) as exc:
        return {
            "step": UPSTREAM_SLIDES,
            "label": spec.slug,
            "artifact": spec.artifact_rel,
            "available": True,
            "path": _relative_to_root(view.path),
            "sha256": "",
            "byte_length": 0,
            "page_total": 0,
            "slide_total": 0,
            "detail": "",
            "reason": f"上游 {UPSTREAM_SLIDES:03d} 读取失败：{exc}",
        }
    structured = _Path(view.path).parent / "098_defense_slides.json"
    if structured.is_file():
        try:
            payload_json = io.read_json(structured)
            slide_total = _as_int(
                _as_mapping(payload_json.get("counts")).get("slide_total"), 0)
            detail += (f"；结构化报告登记幻灯片 {slide_total} 张")
        except (OSError, ValueError) as exc:
            detail += f"；结构化报告读取失败：{exc}"
    return {
        "step": UPSTREAM_SLIDES,
        "label": spec.slug,
        "artifact": spec.artifact_rel,
        "available": True,
        "path": _relative_to_root(view.path),
        "sha256": digest,
        "byte_length": byte_length,
        "page_total": page_total,
        "slide_total": slide_total,
        "detail": detail,
        "reason": "",
    }


def read_upstream_qa(ctx: Any) -> dict[str, Any]:
    """读取上游 091 QA 库（可选）；缺失不算失败，如实记不可用。

    主产物是 Markdown；同目录下的结构化 JSON 才是逐题预案的结构化来源，
    因此本步只在它确实存在时读取，并逐题登记「预案是否三要素齐全」。
    """
    spec = spec_of(UPSTREAM_QA)
    view = ctx.upstream(UPSTREAM_QA, optional=True)
    if view is None:
        return {
            "step": UPSTREAM_QA,
            "label": spec.slug,
            "artifact": spec.artifact_rel,
            "available": False,
            "path": "",
            "sha256": "",
            "byte_length": 0,
            "question_total": 0,
            "plan_complete_total": 0,
            "plans": {},
            "detail": "",
            "reason": (f"上游 {UPSTREAM_QA:03d} 产物不存在（按可选输入处理，"
                       "不推断其内容）"),
        }
    path = _Path(view.path)
    try:
        payload = path.read_bytes()
    except OSError as exc:
        return {
            "step": UPSTREAM_QA,
            "label": spec.slug,
            "artifact": spec.artifact_rel,
            "available": True,
            "path": _relative_to_root(path),
            "sha256": "",
            "byte_length": 0,
            "question_total": 0,
            "plan_complete_total": 0,
            "plans": {},
            "detail": "",
            "reason": f"上游 {UPSTREAM_QA:03d} 读取失败：{exc}",
        }
    digest = io.sha256_bytes(payload)
    byte_length = len(payload)
    structured = path.parent / "091_qa_bank.json"
    plans: dict[str, dict[str, str]] = {}
    question_total = 0
    detail = f"主产物 {byte_length} 字节"
    if structured.is_file():
        try:
            payload_json = io.read_json(structured)
            questions = _as_sequence(payload_json.get("questions"))
            question_total = len(questions)
            complete_total = 0
            for item in questions:
                data = _as_mapping(item)
                question_id = _as_text(data.get("question_id")).strip()
                if not question_id:
                    continue
                plan = normalize_plan(data.get("fallback_plan"))
                plans[question_id] = plan
                if plan_is_complete(plan):
                    complete_total += 1
            detail += (f"；结构化题库 {question_total} 题，其中 "
                       f"{complete_total} 题预案三要素齐全")
            return {
                "step": UPSTREAM_QA,
                "label": spec.slug,
                "artifact": spec.artifact_rel,
                "available": True,
                "path": _relative_to_root(path),
                "sha256": digest,
                "byte_length": byte_length,
                "question_total": question_total,
                "plan_complete_total": complete_total,
                "plans": plans,
                "detail": detail,
                "reason": "",
            }
        except (OSError, ValueError) as exc:
            detail += f"；结构化题库读取失败：{exc}"
    return {
        "step": UPSTREAM_QA,
        "label": spec.slug,
        "artifact": spec.artifact_rel,
        "available": True,
        "path": _relative_to_root(path),
        "sha256": digest,
        "byte_length": byte_length,
        "question_total": question_total,
        "plan_complete_total": 0,
        "plans": {},
        "detail": detail,
        "reason": "",
    }


def read_upstreams(ctx: Any) -> dict[str, Any]:
    """读取两个上游产物并汇总为一份可核对的可用性记录。"""
    slides = read_upstream_slides(ctx)
    qa = read_upstream_qa(ctx)
    return {
        f"upstream_{UPSTREAM_SLIDES:03d}": slides,
        f"upstream_{UPSTREAM_QA:03d}": qa,
        "available_total": sum(1 for item in (slides, qa)
                               if item.get("available")),
        "unavailable_ids": [f"{item['step']:03d}" for item in (slides, qa)
                            if not item.get("available")],
    }


def cross_check_upstream(upstream: Mapping[str, Any],
                         slides: Sequence[SlidePage],
                         qa_items: Sequence[QaItem]) -> dict[str, Any]:
    """把本步登记的页数与 QA 库同上游产物逐项对照。"""
    slides_info = _as_mapping(upstream.get(f"upstream_{UPSTREAM_SLIDES:03d}"))
    qa_info = _as_mapping(upstream.get(f"upstream_{UPSTREAM_QA:03d}"))
    slides_available = _as_bool(slides_info.get("available"))
    qa_available = _as_bool(qa_info.get("available"))
    upstream_page_total = _as_int(slides_info.get("page_total"), 0)
    upstream_question_total = _as_int(qa_info.get("question_total"), 0)
    upstream_plans = _as_mapping(qa_info.get("plans"))
    shared_question_ids = sorted({item.question_id for item in qa_items}
                                 & set(upstream_plans.keys()))
    plan_agreement_total = 0
    for question_id in shared_question_ids:
        local = next((item for item in qa_items
                      if item.question_id == question_id), None)
        if local is None:
            continue
        if local.plan_is_complete() == plan_is_complete(
                upstream_plans.get(question_id, {})):
            plan_agreement_total += 1
    return {
        "slides_available": slides_available,
        "slides_page_total": upstream_page_total,
        "local_slide_total": len(slides),
        "slide_count_matches": (upstream_page_total == len(slides)
                                if slides_available else False),
        "qa_available": qa_available,
        "qa_question_total": upstream_question_total,
        "local_qa_total": len(qa_items),
        "shared_question_ids": shared_question_ids,
        "shared_question_total": len(shared_question_ids),
        "plan_agreement_total": plan_agreement_total,
        "plan_agreement_ratio": _ratio(plan_agreement_total,
                                       len(shared_question_ids)),
        "detail": ("已按上游页数与题库逐项对照" if slides_available
                   else "上游 098 不可用，未做页数对照（不据此判定缺失）"),
    }


# ---------------------------------------------------------------------------
# 11. 整合计算：把四组判定装配成可复算的结果集合
# ---------------------------------------------------------------------------


def build_round_metrics(rounds: Sequence[RoundRecord],
                        timings_by_round: Mapping[int, Sequence[RoundTiming]],
                        timing_metrics_by_round: Mapping[int, Mapping[str, Any]],
                        obligations: Sequence[Obligation]) -> list[RoundMetrics]:
    """逐轮汇总指标（题数、被问住数、追问数、计时、闭环率）。"""
    metrics: list[RoundMetrics] = []
    for record in rounds:
        round_timings = list(timings_by_round.get(record.round_no, []))
        timing_metrics = _as_mapping(timing_metrics_by_round.get(record.round_no))
        round_obligations = [item for item in obligations
                             if item.round_no == record.round_no]
        closed = [item for item in round_obligations if item.closed]
        unclosed = [item for item in round_obligations if not item.closed]
        recorded_total = _as_float(timing_metrics.get("recorded_total_minutes"),
                                    0.0)
        estimated_total = _as_float(timing_metrics.get("estimated_total_minutes"),
                                    0.0)
        deviation = _round(recorded_total - estimated_total)
        metrics.append(RoundMetrics(
            round_no=record.round_no,
            question_total=len(record.questions),
            stumped_question_total=record.stumped_question_total(),
            follow_up_total=record.follow_up_total(),
            stumped_follow_up_total=record.stumped_follow_up_total(),
            elapsed_seconds_total=record.elapsed_seconds_total(),
            qa_minutes_total=_as_float(timing_metrics.get("qa_minutes_total"),
                                       0.0),
            declared_total_minutes=_as_float(
                timing_metrics.get("declared_total_minutes"), 0.0),
            recorded_total_minutes=recorded_total,
            estimated_total_minutes=estimated_total,
            deviation_minutes=deviation,
            deviation_ratio=_ratio(deviation, estimated_total),
            timing_complete=bool(timing_metrics.get("timing_complete")),
            missing_page_total=len(
                _as_sequence(timing_metrics.get("missing_page_ids"))),
            timed_page_total=len(round_timings),
            supplement_total=len(record.supplements),
            obligation_total=len(round_obligations),
            closed_total=len(closed),
            unclosed_total=len(unclosed),
            closure_ratio=_ratio(len(closed), len(round_obligations)),
            stumped_rate=_ratio(record.stumped_question_total(),
                                len(record.questions)),
        ))
    return metrics


def collect_audit_findings(parsed: Mapping[str, Any],
                            rounds: Sequence[RoundRecord],
                            qa_items: Sequence[QaItem],
                            upstream: Mapping[str, Any]
                            ) -> list[Finding]:
    """收集与结构相关的提示级问题（判定缺失、悬空引用、上游不可用等）。"""
    findings: list[Finding] = []
    known_ids = {item.question_id for item in qa_items}
    for record in rounds:
        for question in record.questions:
            if not question.verdict_recognized:
                findings.append(Finding(
                    code=CODE_UNKNOWN_VERDICT,
                    severity=SEVERITY_WARNING,
                    scope=f"round_{record.round_no:02d}",
                    subject=question.question_id,
                    detail=(f"第 {record.round_no} 轮题目 "
                            f"{question.question_id} 的判定未登记或无法识别，"
                            "已按「被问住」处理以免漏补"),
                    evidence=ARTIFACT_CLOSURE_CSV))
            if question.question_id not in known_ids:
                findings.append(Finding(
                    code=CODE_UNKNOWN_QUESTION_ID,
                    severity=SEVERITY_WARNING,
                    scope=f"round_{record.round_no:02d}",
                    subject=question.question_id,
                    detail=(f"第 {record.round_no} 轮题目 "
                            f"{question.question_id} 不在 QA 库中，"
                            "该题无法引用 QA 库的预案，只能靠补答闭环"),
                    evidence=ARTIFACT_CLOSURE_CSV))
            for follow_up in question.follow_ups:
                if not follow_up.verdict_recognized:
                    findings.append(Finding(
                        code=CODE_UNKNOWN_VERDICT,
                        severity=SEVERITY_WARNING,
                        scope=f"round_{record.round_no:02d}",
                        subject=f"{question.question_id}#F",
                        detail=(f"第 {record.round_no} 轮题目 "
                                f"{question.question_id} 的追问判定未登记或"
                                "无法识别，已按「被问住」处理以免漏补"),
                        evidence=ARTIFACT_CLOSURE_CSV))
        known_supplement_keys = {
            (question.question_id, index)
            for question in record.questions
            for index in range(0, len(question.follow_ups) + 1)
        }
        for supplement in record.supplements:
            key = (supplement.question_id, supplement.follow_up_index)
            if key not in known_supplement_keys:
                findings.append(Finding(
                    code=CODE_SUPPLEMENT_DANGLING,
                    severity=SEVERITY_WARNING,
                    scope=f"round_{record.round_no:02d}",
                    subject=supplement.supplement_id,
                    detail=(f"第 {record.round_no} 轮补答 "
                            f"{supplement.supplement_id} 指向题目 "
                            f"{supplement.question_id} 的第 "
                            f"{supplement.follow_up_index} 次追问，"
                            "但该轮记录里没有这一提问/追问"),
                    evidence=ARTIFACT_CLOSURE_CSV))
    for slide in parsed.get("slides", []):
        if slide.script_text and slide.measured_units() != slide.script_words:
            findings.append(Finding(
                code=CODE_SCRIPT_WORD_MISMATCH,
                severity=SEVERITY_WARNING,
                scope="slides",
                subject=slide.slide_id,
                detail=(f"第 {slide.slide_id} 页登记讲稿词数 "
                        f"{slide.script_words}，按同一口径实测讲稿文本为 "
                        f"{slide.measured_units()} 个语速单位，"
                        "时长估算以登记词数为准，请核对两者"),
                evidence=ARTIFACT_TIMING_CSV))
        if slide.script_words == 0:
            findings.append(Finding(
                code=CODE_SCRIPT_EMPTY,
                severity=SEVERITY_WARNING,
                scope="slides",
                subject=slide.slide_id,
                detail=(f"第 {slide.slide_id} 页的讲稿词数为 0，"
                        "该页估算用时为 0 分钟，无法参与时长复算"),
                evidence=ARTIFACT_TIMING_CSV))
    for key, info in upstream.items():
        if not key.startswith("upstream_"):
            continue
        if not _as_bool(_as_mapping(info).get("available")):
            findings.append(Finding(
                code=CODE_UPSTREAM_UNAVAILABLE,
                severity=SEVERITY_WARNING,
                scope="upstream",
                subject=key,
                detail=(f"{key} 不可用："
                        f"{_as_text(_as_mapping(info).get('reason')) or '未登记原因'}"
                        "；本次未据此推断任何上游内容"),
                evidence=ARTIFACT_JSON))
    near_duplicates = detect_near_duplicate_across_rounds(rounds)
    for pair in near_duplicates:
        findings.append(Finding(
            code=CODE_NEAR_DUPLICATE_ACROSS_ROUNDS,
            severity=SEVERITY_WARNING,
            scope="comparison",
            subject=pair,
            detail=(f"两轮中的 {pair} 问的是几乎同一件事，"
                    "请确认是否需要合并准备或改用不同角度作答"),
            evidence=ARTIFACT_COMPARE_CSV))
    return findings


def build_mock_defense_bundle(parsed: Mapping[str, Any], *,
                               upstream: Mapping[str, Any] | None = None,
                               config: Mapping[str, Any] | None = None,
                               generated_at: str = "",
                               mode: str = "real",
                               data_origin: str = DATA_ORIGIN_REAL
                               ) -> MockDefenseBundle:
    """执行模拟答辩核对，返回结构化结果（纯函数：不写文件、不依赖外部状态）。"""
    settings = dict(config or {})
    slides: list[SlidePage] = list(parsed.get("slides", []))
    qa_items: list[QaItem] = list(parsed.get("qa_bank", []))
    rounds: list[RoundRecord] = list(parsed.get("rounds", []))
    words_per_minute = _as_int(settings.get("defense_words_per_minute"),
                                _as_int(parsed.get("words_per_minute"),
                                        DEFAULT_WORDS_PER_MINUTE))
    if words_per_minute <= 0:
        raise TimingRecordError(
            f"语速必须是正整数，收到 {words_per_minute}")
    absolute_tolerance = _as_float(
        settings.get("defense_timing_tolerance_minutes"),
        _as_float(parsed.get("timing_tolerance_minutes"),
                   TIMING_ABSOLUTE_TOLERANCE))
    relative_tolerance = _as_float(
        settings.get("defense_timing_relative_tolerance"),
        _as_float(parsed.get("timing_relative_tolerance"),
                   TIMING_RELATIVE_TOLERANCE))

    findings: list[Finding] = []
    if len(rounds) != REQUIRED_ROUNDS:
        findings.append(Finding(
            code=CODE_ROUND_COUNT_INVALID,
            severity=SEVERITY_ERROR,
            scope="rounds",
            subject="rounds",
            detail=(f"模拟答辩必须恰有 {REQUIRED_ROUNDS} 轮，"
                    f"当前登记 {len(rounds)} 轮"),
            evidence=ARTIFACT_MAIN))
    seen_round_ids: set[int] = set()
    for record in rounds:
        if record.round_no in seen_round_ids:
            findings.append(Finding(
                code=CODE_DUPLICATE_ROUND_NO,
                severity=SEVERITY_ERROR,
                scope="rounds",
                subject=f"round_{record.round_no:02d}",
                detail=f"轮次编号重复：{record.round_no}",
                evidence=ARTIFACT_MAIN))
        seen_round_ids.add(record.round_no)
        if not record.questions:
            findings.append(Finding(
                code=CODE_ROUND_WITHOUT_QUESTIONS,
                severity=SEVERITY_ERROR,
                scope=f"round_{record.round_no:02d}",
                subject=f"round_{record.round_no:02d}",
                detail=f"第 {record.round_no} 轮没有任何提问记录",
                evidence=ARTIFACT_MAIN))

    timings: list[RoundTiming] = []
    timings_by_round: dict[int, list[RoundTiming]] = {}
    timing_metrics_by_round: dict[int, dict[str, Any]] = {}
    for record in rounds:
        round_timings, round_findings, round_metrics = build_round_timings(
            record, slides, words_per_minute,
            absolute_tolerance=absolute_tolerance,
            relative_tolerance=relative_tolerance)
        timings.extend(round_timings)
        timings_by_round[record.round_no] = round_timings
        timing_metrics_by_round[record.round_no] = round_metrics
        findings.extend(round_findings)

    qa_index = {item.question_id: item for item in qa_items}
    upstream_info = dict(upstream or {})
    upstream_plans = _as_mapping(
        _as_mapping(upstream_info.get(f"upstream_{UPSTREAM_QA:03d}"))
        .get("plans"))
    obligations = build_obligations(rounds)
    obligations, closure_findings = resolve_closures(
        obligations, rounds, qa_index, upstream_plans)
    findings.extend(closure_findings)

    comparison_rows: list[ComparisonRow] = []
    comparison_metrics: dict[str, Any] = {}
    if len(rounds) >= 2:
        comparison_rows, comparison_metrics = build_round_comparison(rounds)
    round_metrics = build_round_metrics(rounds, timings_by_round,
                                        timing_metrics_by_round, obligations)
    findings.extend(collect_audit_findings(parsed, rounds, qa_items,
                                            upstream_info))

    closed_total = sum(1 for item in obligations if item.closed)
    closure_ratio = _ratio(closed_total, len(obligations))
    upstream_cross = cross_check_upstream(upstream_info, slides, qa_items)
    signoff = dict(parsed.get("signoff", {}))
    gate = (HUMAN_CONFIRMED
            if _as_text(signoff.get("status")) == HUMAN_CONFIRMED
            and _as_text(signoff.get("signed_by"))
            else HUMAN_AWAITING)

    bundle = MockDefenseBundle(
        slides=slides,
        qa_items=qa_items,
        rounds=rounds,
        timings=timings,
        obligations=obligations,
        comparisons=comparison_rows,
        round_metrics=round_metrics,
        findings=findings,
        words_per_minute=words_per_minute,
        timing_tolerance_minutes=absolute_tolerance,
        timing_relative_tolerance=relative_tolerance,
        upstream={**upstream_info, "cross_check": upstream_cross},
        defense=dict(parsed.get("defense", {})),
        signoff=signoff,
        closure_ratio=closure_ratio,
        improvement_rate=_as_float(
            comparison_metrics.get("improvement_rate"), 0.0),
        comparable_question_total=_as_int(
            comparison_metrics.get("comparable_total"), 0),
        generated_at=generated_at or utc_now_iso(),
        mode=mode,
        data_origin=data_origin,
        human_gate_state=gate,
        human_confirmed_by=_as_text(signoff.get("signed_by")),
        human_confirmed_at=_as_text(signoff.get("signed_at")),
    )
    bundle.overall_state = (STATE_READY if not bundle.error_findings()
                            else STATE_NEEDS_REWORK)
    bundle.fingerprint = sha256_obj({
        "slides": [item.to_dict() for item in slides],
        "qa_items": [item.to_dict() for item in qa_items],
        "rounds": [item.to_dict() for item in rounds],
        "timings": [item.to_dict() for item in timings],
        "obligations": [item.to_dict() for item in obligations],
        "comparisons": [item.to_dict() for item in comparison_rows],
        "round_metrics": [item.to_dict() for item in round_metrics],
        "findings": [item.to_dict() for item in findings],
        "words_per_minute": words_per_minute,
        "closure_ratio": closure_ratio,
        "improvement_rate": bundle.improvement_rate,
        "overall_state": bundle.overall_state,
    })
    return bundle


# ---------------------------------------------------------------------------
# 12. 产物渲染：模拟答辩记录（Markdown 主产物）
# ---------------------------------------------------------------------------


def render_round_section(bundle: MockDefenseBundle,
                         record: RoundRecord,
                         metrics: RoundMetrics) -> list[str]:
    """渲染一轮模拟答辩的完整记录（逐题 + 计时 + 本轮小结）。"""
    lines: list[str] = []
    lines.append(f"## 第 {record.round_no} 轮模拟答辩记录")
    lines.append("")
    lines.append(f"- 日期：{record.date or '未登记'}")
    lines.append(f"- 评委组：{record.panel or '未登记'}")
    lines.append(f"- 提问数：{metrics.question_total}；"
                 f"追问数：{metrics.follow_up_total}；"
                 f"被判为被问住的提问 {metrics.stumped_question_total} 次、"
                 f"追问 {metrics.stumped_follow_up_total} 次")
    lines.append(f"- 计时：申报总用时 {metrics.declared_total_minutes:.4f} 分钟；"
                 f"逐页记录合计 {metrics.recorded_total_minutes:.4f} 分钟；"
                 f"按讲稿词数 ÷ 语速 {bundle.words_per_minute} 词/分 估算 "
                 f"{metrics.estimated_total_minutes:.4f} 分钟；"
                 f"偏差 {metrics.deviation_minutes:.4f} 分钟")
    lines.append(f"- 计时完整（逐页不漏）："
                 f"{'是' if metrics.timing_complete else '否'}"
                 f"（缺页 {metrics.missing_page_total} 页）")
    lines.append(f"- 问答耗时合计：{metrics.qa_minutes_total:.4f} 分钟"
                 f"（{metrics.elapsed_seconds_total} 秒）")
    lines.append(f"- 补答记录 {metrics.supplement_total} 条；"
                 f"补答义务 {metrics.obligation_total} 条，"
                 f"已关闭 {metrics.closed_total} 条，"
                 f"未关闭 {metrics.unclosed_total} 条，"
                 f"闭环率 {metrics.closure_ratio:.4f}")
    lines.append("")
    lines.append(f"### 第 {record.round_no} 轮 · 逐题记录")
    lines.append("")
    qa_index = {item.question_id: item for item in bundle.qa_items}
    for question in record.questions:
        qa_item = qa_index.get(question.question_id)
        lines.append(f"#### {question.question_id} · "
                     f"{VERDICT_LABELS.get(question.verdict, question.verdict)}")
        lines.append("")
        lines.append(f"- 评委问题：{question.judge_question or '未登记'}")
        lines.append(f"- 提问耗时：{question.elapsed_seconds} 秒")
        lines.append(f"- 评审判定："
                     f"{VERDICT_LABELS.get(question.verdict, question.verdict)}")
        if qa_item is not None:
            lines.append(f"- 关联弱点：{'、'.join(qa_item.weakness_ids) or '未登记'}"
                         f"｜难度：{difficulty_label(qa_item.difficulty)}"
                         f"｜立场：{ANSWER_KIND_LABELS.get(qa_item.answer_kind, qa_item.answer_kind)}")
            if qa_item.answer_points:
                lines.append("- 标准回答要点：")
                for point in qa_item.answer_points:
                    lines.append(f"  - {point}")
            if qa_item.fallback_plan:
                lines.append("- 该题预案（QA 库）：")
                for part in PLAN_PARTS:
                    value = qa_item.fallback_plan.get(part, "")
                    lines.append(f"  - {PLAN_PART_LABELS[part]}：{value or '未成文'}")
        else:
            lines.append("- 该题不在 QA 库中，无法引用标准回答要点与预案")
        lines.append(f"- 追问数：{len(question.follow_ups)}")
        for follow_index, follow_up in enumerate(question.follow_ups, 1):
            lines.append(f"- 追问 {follow_index}：{follow_up.text or '未登记'}"
                         f"｜耗时 {follow_up.elapsed_seconds} 秒"
                         f"｜判定 "
                         f"{VERDICT_LABELS.get(follow_up.verdict, follow_up.verdict)}")
        lines.append("- 本题补答与预案：")
        related = [item for item in bundle.obligations
                   if item.round_no == record.round_no
                   and item.question_id == question.question_id]
        if related:
            for obligation in related:
                lines.append(
                    f"  - {OBLIGATION_LABELS.get(obligation.kind, obligation.kind)}"
                    f"（序号 {obligation.follow_up_index}）→ "
                    f"{CLOSURE_LABELS.get(obligation.closure_mode, obligation.closure_mode)}"
                    f"：{obligation.note}")
                for supplement_id in obligation.supplement_ids:
                    supplement = next(
                        (item for item in record.supplements
                         if item.supplement_id == supplement_id), None)
                    if supplement is None:
                        continue
                    lines.append(f"    - 补答 {supplement.supplement_id}"
                                 f"：{supplement.content}")
        else:
            lines.append("  - 本题两轮判定均未被问住，无需补答义务")
        lines.append("")
    return lines


def render_markdown(bundle: MockDefenseBundle) -> str:
    """渲染主产物：两轮模拟答辩记录 + 被问住问题补答 + 两轮对比。"""
    spec = spec_of(STEP_NUM)
    lines: list[str] = []
    lines.append(f"# {STEP_NUM:03d} 模拟答辩记录与补答闭环（{SLUG}）")
    lines.append("")
    lines.append(f"> 职责：{spec.duty}；输入：{spec.inputs}；"
                 f"输出：{spec.outputs}")
    lines.append(f"> 验收：{spec.acceptance}")
    lines.append("")
    lines.append("## 0. 口径与边界")
    lines.append("")
    lines.append(f"- 数据来源：{bundle.data_origin}；运行模式：{bundle.mode}")
    lines.append(f"- 生成时间（UTC）：{bundle.generated_at}")
    lines.append(f"- 记录指纹（SHA-256）：{bundle.fingerprint}")
    lines.append(f"- 标记：`{TWO_ROUND_TAG}`")
    lines.append(f"- 标记：`{CLOSURE_TAG}`")
    lines.append(f"- 标记：`{COMPARISON_TAG}`")
    lines.append(f"- 标记：`{HUMAN_TAG}`")
    lines.append(f"- {SCOPE_STATEMENT}")
    lines.append(f"- {UPSTREAM_STATEMENT}")
    if bundle.data_origin == DATA_ORIGIN_SELFTEST:
        lines.append(f"- {SYNTHETIC_STATEMENT}")
    lines.append("")
    lines.append("### 0.1 输入概览")
    lines.append("")
    closed_total = sum(1 for item in bundle.obligations if item.closed)
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["题目", bundle.defense.get("title") or "未登记"],
         ["答辩人", bundle.defense.get("presenter") or "未登记"],
         ["场合", bundle.defense.get("occasion") or "未登记"],
         ["幻灯片页数", len(bundle.slides)],
         ["QA 库题目数", len(bundle.qa_items)],
         ["模拟答辩轮数", len(bundle.rounds)],
         ["被问住的提问总数", sum(item.stumped_question_total
                                  for item in bundle.round_metrics)],
         ["被问住的追问总数", sum(item.stumped_follow_up_total
                                  for item in bundle.round_metrics)],
         ["补答义务总数", len(bundle.obligations)],
         ["已关闭义务数", closed_total],
         ["未关闭义务数", len(bundle.obligations) - closed_total],
         ["补答闭环率", f"{bundle.closure_ratio:.4f}"],
         ["两轮可比题数", bundle.comparable_question_total],
         ["改善率", f"{bundle.improvement_rate:.4f}"],
         ["语速（词/分）", bundle.words_per_minute],
         ["计时容差（分钟）", f"{bundle.timing_tolerance_minutes:.4f}"],
         ["总体状态", bundle.overall_state],
         ["人工复核状态", bundle.human_gate_state],
         ["复核人", bundle.human_confirmed_by or "未登记"]],
    ))
    lines.append("")
    lines.append("### 0.2 计时复算口径")
    lines.append("")
    lines.append("- 每页估算用时 = 该页讲稿词数 ÷ 语速（词/分）；"
                 "讲稿词数与 098 步骤的讲稿语速单位口径一致"
                 "（汉字逐字计数、英文逐词计数、标点不计）。")
    lines.append("- 每轮「记录用时合计」= 该轮全部页的用时登记之和，"
                 f"必须与该轮申报的总用时一致（容差 {ROUND_TOTAL_TOLERANCE} 分钟），"
                 "否则该轮计时不合格。")
    lines.append("- 记录用时与语速估算用时的偏差逐轮记录；"
                 f"偏差超过 max({bundle.timing_tolerance_minutes:.4f} 分钟, "
                 f"{bundle.timing_relative_tolerance:.4f} × 估算总用时) "
                 "时登记为提示项（现场语速与估算不同是正常现象）。")
    lines.append("")
    lines.append("### 0.3 补答闭环口径")
    lines.append("")
    lines.append("- 每条被判定为「被问住」的**提问**产生一条补答义务；"
                 "每条被判定为「被问住」的**追问**同样产生一条义务，"
                 "追问序号从 1 开始。")
    lines.append("- 判定缺失或无法识别的提问按「被问住」处理（宁可多补，"
                 "不可漏检）。")
    lines.append("- 关闭来源：① 该轮针对同一提问/同一追问序号的补答记录；"
                 "② 该题在 QA 库中已成文的预案（受限因素 / 替代证据 / "
                 "计划补做 三要素齐全）；③ 上游 091 题库中该题成文的预案。")
    lines.append("- 差集（未关闭义务）必须为空，差集非空即不合格。")
    lines.append("")

    lines.append("## 1. 幻灯片与语速基线")
    lines.append("")
    lines.append(io.markdown_table(
        ["页号", "页标识", "标题", "讲稿词数", "估算用时(分钟)"],
        [[slide.index, slide.slide_id, slide.title, slide.script_words,
          f"{slide_estimated_minutes(slide, bundle.words_per_minute):.4f}"]
         for slide in bundle.slides],
    ))
    lines.append("")

    for record in bundle.rounds:
        metrics = next((item for item in bundle.round_metrics
                        if item.round_no == record.round_no), None)
        if metrics is None:
            metrics = RoundMetrics(round_no=record.round_no)
        lines.extend(render_round_section(bundle, record, metrics))
        lines.append(f"### 第 {record.round_no} 轮 · 逐页计时明细")
        lines.append("")
        round_timings = [item for item in bundle.timings
                         if item.round_no == record.round_no]
        lines.append(io.markdown_table(
            ["页号", "页标识", "讲稿词数", "估算分钟", "记录分钟",
             "累计记录", "累计估算", "偏差分钟", "偏差比", "容差内"],
            [[item.slide_index, item.slide_id, item.script_words,
              f"{item.estimated_minutes:.4f}", f"{item.recorded_minutes:.4f}",
              f"{item.cumulative_recorded_minutes:.4f}",
              f"{item.cumulative_estimated_minutes:.4f}",
              f"{item.deviation_minutes:.4f}", f"{item.deviation_ratio:.4f}",
              "是" if item.within_tolerance else "否"]
             for item in round_timings],
        ))
        lines.append("")

    lines.append("## 2. 被问住问题与补答闭环表")
    lines.append("")
    if bundle.obligations:
        lines.append(io.markdown_table(
            ["义务键", "轮次", "题号", "类型", "追问序号", "判定",
             "关闭方式", "补答编号", "预案来源", "说明"],
            [[item.obligation_key(), item.round_no, item.question_id,
              OBLIGATION_LABELS.get(item.kind, item.kind),
              item.follow_up_index,
              VERDICT_LABELS.get(VERDICT_STUMPED, VERDICT_STUMPED),
              CLOSURE_LABELS.get(item.closure_mode, item.closure_mode),
              "、".join(item.supplement_ids) or "-",
              item.plan_source or "-", item.note]
             for item in bundle.obligations],
        ))
    else:
        lines.append("两轮模拟答辩中没有出现被问住的提问或追问，无补答义务。")
    lines.append("")
    unclosed = bundle.unclosed_obligations()
    lines.append(f"- 补答义务总数：{len(bundle.obligations)}；"
                 f"已关闭 {len(bundle.obligations) - len(unclosed)}；"
                 f"未关闭 {len(unclosed)}")
    lines.append(f"- 补答闭环率：{bundle.closure_ratio:.4f}"
                 f"（未关闭差集为空即合格）")
    lines.append("")

    lines.append("## 3. 两轮结果对比")
    lines.append("")
    if bundle.comparisons:
        lines.append(io.markdown_table(
            ["第一轮题号", "第二轮题号", "配对方式", "文本相似度",
             "第一轮判定", "第二轮判定", "转变", "耗时变化(秒)"],
            [[item.round1_question_id or "-", item.round2_question_id or "-",
              MATCH_LABELS.get(item.match_method, item.match_method),
              f"{item.text_similarity:.4f}",
              VERDICT_LABELS.get(item.round1_verdict, item.round1_verdict),
              VERDICT_LABELS.get(item.round2_verdict, item.round2_verdict),
              TRANSITION_LABELS.get(item.transition, item.transition),
              item.elapsed_delta_seconds]
             for item in bundle.comparisons],
        ))
    else:
        lines.append("两轮记录不足以做对比（需要恰有 2 轮提问记录）。")
    lines.append("")
    lines.append(f"- 两轮可比题数：{bundle.comparable_question_total}；"
                 f"改善率：{bundle.improvement_rate:.4f}")
    lines.append("")

    lines.append("## 4. 逐轮汇总")
    lines.append("")
    lines.append(io.markdown_table(
        ["轮次", "提问数", "被问住提问", "追问数", "被问住追问",
         "问答耗时(分钟)", "申报总用时", "记录合计", "估算合计", "偏差",
         "计时完整", "补答义务", "已关闭", "闭环率"],
        [[item.round_no, item.question_total, item.stumped_question_total,
          item.follow_up_total, item.stumped_follow_up_total,
          f"{item.qa_minutes_total:.4f}",
          f"{item.declared_total_minutes:.4f}",
          f"{item.recorded_total_minutes:.4f}",
          f"{item.estimated_total_minutes:.4f}",
          f"{item.deviation_minutes:.4f}",
          "是" if item.timing_complete else "否",
          item.obligation_total, item.closed_total,
          f"{item.closure_ratio:.4f}"]
         for item in bundle.round_metrics],
    ))
    lines.append("")

    lines.append("## 5. 上游产物可用性")
    lines.append("")
    upstream_rows: list[list[Any]] = []
    for key in sorted(bundle.upstream):
        if not key.startswith("upstream_"):
            continue
        info = _as_mapping(bundle.upstream.get(key))
        upstream_rows.append([
            info.get("step"),
            info.get("label"),
            "可用" if _as_bool(info.get("available")) else "不可用",
            info.get("artifact") or "-",
            info.get("path") or "-",
            info.get("byte_length", 0),
            (info.get("sha256") or "-")[:16],
            info.get("detail") or "-",
            info.get("reason") or "-",
        ])
    if upstream_rows:
        lines.append(io.markdown_table(
            ["步骤", "名称", "可用性", "产物", "路径", "字节", "摘要前缀",
             "说明", "不可用原因"],
            upstream_rows,
        ))
    else:
        lines.append("本步没有登记任何上游产物。")
    lines.append("")
    cross = _as_mapping(_as_mapping(bundle.upstream.get("cross_check")))
    lines.append(io.markdown_table(
        ["核对项", "本步", "上游", "一致"],
        [["幻灯片页数", cross.get("local_slide_total", 0),
          cross.get("slides_page_total", 0),
          "是" if _as_bool(cross.get("slide_count_matches")) else "否"],
         ["QA 题目数", cross.get("local_qa_total", 0),
          cross.get("qa_question_total", 0),
          "是" if _as_int(cross.get("local_qa_total"), 0)
          == _as_int(cross.get("qa_question_total"), 0) else "否"],
         ["共有题号数", cross.get("shared_question_total", 0), "-", "-"],
         ["预案完备度一致数", cross.get("plan_agreement_total", 0), "-",
          f"一致率 {cross.get('plan_agreement_ratio', 0.0)}"]],
    ))
    lines.append("")

    lines.append("## 6. 核对结论清单")
    lines.append("")
    if bundle.findings:
        lines.append(io.markdown_table(
            ["级别", "代码", "范围", "对象", "说明", "证据"],
            [[item.severity, item.code, item.scope, item.subject, item.detail,
              item.evidence] for item in bundle.findings],
        ))
    else:
        lines.append("本次核对未发现阻断性问题或提示项。")
        lines.append("")
    lines.append("")

    lines.append("## 7. 边界声明")
    lines.append("")
    lines.append("1. 本程序只做模拟答辩的计时复算与补答闭环校验，"
                 "不评价回答的学术质量，也不代写答辩话术。")
    lines.append("2. 「补答闭环率 100%」指的是每条被问住的提问与追问"
                 "都有补答记录或成文预案，不等于这些回答经得起专家追问。")
    lines.append("3. 计时是研究者录入的现场记录，程序只核对覆盖完整性与"
                 "合计一致性，并用语速口径独立复算一份估算值供对照。")
    lines.append("4. 两轮对比的配对先按题号、再按问题文本相似度，"
                 "配对结果与转变判定都写在表里，可逐条复核。")
    lines.append("5. 上游 098 / 091 缺失时如实记为不可用，不推断其内容。")
    lines.append("6. 自检模式使用合成材料，其产物不是研究证据。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 13. 产物渲染：结构化 JSON 与 CSV 明细
# ---------------------------------------------------------------------------


def timing_rows(bundle: MockDefenseBundle) -> list[dict[str, Any]]:
    """逐轮逐页计时表（CSV 明细）。"""
    return [{
        "round_no": item.round_no,
        "slide_id": item.slide_id,
        "slide_index": item.slide_index,
        "script_words": item.script_words,
        "words_per_minute": item.words_per_minute,
        "estimated_minutes": f"{item.estimated_minutes:.4f}",
        "recorded_minutes": f"{item.recorded_minutes:.4f}",
        "cumulative_recorded_minutes": f"{item.cumulative_recorded_minutes:.4f}",
        "cumulative_estimated_minutes": f"{item.cumulative_estimated_minutes:.4f}",
        "deviation_minutes": f"{item.deviation_minutes:.4f}",
        "deviation_ratio": f"{item.deviation_ratio:.4f}",
        "within_tolerance": "1" if item.within_tolerance else "0",
    } for item in bundle.timings]


def closure_rows(bundle: MockDefenseBundle) -> list[dict[str, Any]]:
    """被问住问题的补答闭环表（CSV 明细）。"""
    rows: list[dict[str, Any]] = []
    for item in bundle.obligations:
        rows.append({
            "obligation_key": item.obligation_key(),
            "round_no": item.round_no,
            "question_id": item.question_id,
            "kind": item.kind,
            "kind_label": OBLIGATION_LABELS.get(item.kind, item.kind),
            "follow_up_index": item.follow_up_index,
            "judge_question": item.judge_question,
            "elapsed_seconds": item.elapsed_seconds,
            "closed": "1" if item.closed else "0",
            "closure_mode": item.closure_mode,
            "closure_mode_label": CLOSURE_LABELS.get(
                item.closure_mode, item.closure_mode),
            "supplement_ids": "; ".join(item.supplement_ids),
            "plan_reference": item.plan_reference,
            "plan_source": item.plan_source,
            "note": item.note,
        })
    return rows


def comparison_rows(bundle: MockDefenseBundle) -> list[dict[str, Any]]:
    """两轮结果对比表（CSV 明细）。"""
    return [{
        "round1_question_id": item.round1_question_id,
        "round2_question_id": item.round2_question_id,
        "match_method": item.match_method,
        "match_method_label": MATCH_LABELS.get(item.match_method,
                                                 item.match_method),
        "text_similarity": f"{item.text_similarity:.4f}",
        "round1_verdict": item.round1_verdict,
        "round2_verdict": item.round2_verdict,
        "transition": item.transition,
        "transition_label": TRANSITION_LABELS.get(item.transition,
                                                   item.transition),
        "round1_elapsed_seconds": item.round1_elapsed_seconds,
        "round2_elapsed_seconds": item.round2_elapsed_seconds,
        "elapsed_delta_seconds": item.elapsed_delta_seconds,
    } for item in bundle.comparisons]


def render_json(bundle: MockDefenseBundle) -> dict[str, Any]:
    """结构化模拟答辩报告（JSON 载荷）。"""
    payload = bundle.to_dict()
    payload["spec"] = {
        "step": STEP_NUM,
        "slug": SLUG,
        "duty": spec_of(STEP_NUM).duty,
        "inputs": spec_of(STEP_NUM).inputs,
        "outputs": spec_of(STEP_NUM).outputs,
        "acceptance": spec_of(STEP_NUM).acceptance,
        "artifact_rel": spec_of(STEP_NUM).artifact_rel,
    }
    payload["two_round_tag"] = TWO_ROUND_TAG
    payload["closure_tag"] = CLOSURE_TAG
    payload["comparison_tag"] = COMPARISON_TAG
    payload["human_tag"] = HUMAN_TAG
    payload["scope_statement"] = SCOPE_STATEMENT
    payload["upstream_statement"] = UPSTREAM_STATEMENT
    payload["closed_obligation_total"] = sum(
        1 for item in bundle.obligations if item.closed)
    payload["unclosed_obligation_total"] = sum(
        1 for item in bundle.obligations if not item.closed)
    payload["unclosed_obligation_keys"] = [
        item.obligation_key() for item in bundle.unclosed_obligations()]
    payload["disclaimers"] = [
        SCOPE_STATEMENT,
        UPSTREAM_STATEMENT,
        "两轮完整计时只说明逐页用时记录齐全且合计自洽，"
        "不代表现场陈述达到预期水平。",
        "补答闭环率 100% 只说明每条被问住的提问与追问都有补答记录或成文预案，"
        "回答质量由答辩人本人评估。",
        "两轮对比的配对方式与转变判定逐条写在对比表中，可人工复核。",
        "自检模式使用合成材料，其产物不是研究证据。",
    ]
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]
                             ) -> dict[str, Any]:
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


def render_verification_payload(bundle: MockDefenseBundle,
                                artifact_records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any]
                                ) -> dict[str, Any]:
    """核验记录：产物清单、复算结论与边界说明。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "overall_state": bundle.overall_state,
        "artifact_count": len(artifact_records),
        "artifacts": [dict(item) for item in artifact_records],
        "recomputed": dict(recomputed),
        "round_total": len(bundle.rounds),
        "obligation_total": len(bundle.obligations),
        "closed_obligation_total": sum(
            1 for item in bundle.obligations if item.closed),
        "unclosed_obligation_total": sum(
            1 for item in bundle.obligations if not item.closed),
        "closure_ratio": bundle.closure_ratio,
        "improvement_rate": bundle.improvement_rate,
        "error_finding_total": len(bundle.error_findings()),
        "warning_finding_total": len(bundle.warning_findings()),
        "requires_human": True,
        "human_gate_state": bundle.human_gate_state,
        "offline": True,
        "note": ("本步只做模拟答辩的计时复算与补答闭环校验：两轮是否都逐页计时、"
                 "每条被问住的提问与追问是否都有补答或成文预案、两轮同一题的"
                 "表现是否可比，全部由输入材料与上游产物复算得到；"
                 "不评价回答质量、不代写研究结论、不代替作者上台答辩。"),
    }


# ---------------------------------------------------------------------------
# 14. 输入装载
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """读取模拟答辩记录材料；缺文件由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，"
            f"收到 {type(payload).__name__}")
    return {str(key): value for key, value in payload.items()}


def _bundle_timing_complete(bundle: MockDefenseBundle) -> bool:
    """核对一个核对结果集合里每一轮是否都逐页计时（缺页数必须全为 0）。"""
    if not bundle.round_metrics:
        return False
    return all(item.missing_page_total == 0 and item.timing_complete
               for item in bundle.round_metrics)


def _closure_mode_distribution(bundle: MockDefenseBundle) -> str:
    """把义务的关闭方式分布渲染成可读短串（用于断言说明）。"""
    counts: dict[str, int] = {}
    for item in bundle.obligations:
        counts[item.closure_mode] = counts.get(item.closure_mode, 0) + 1
    if not counts:
        return "无义务"
    parts = [f"{CLOSURE_LABELS.get(key, key)} {value}"
             for key, value in sorted(counts.items())]
    return "、".join(parts)


# ---------------------------------------------------------------------------
# 15. 步骤类
# ---------------------------------------------------------------------------


class Step099(Step):
    """099 mock_defense：两次模拟答辩，记录被问住的问题并补上答案。"""

    SPEC_NUM = 99  # 与 steps_data.py 的 num=99 对应（审计按字面量校验）
    requires_human = True
    description = (
        "组织并复算两轮模拟答辩：把 098 答辩 slides 的页与讲稿词数、091 QA "
        "库里的题干/关联弱点/难度/标准回答要点/预案，与研究者录入的两轮答辩"
        "记录（提问、评委问题、耗时、评审判定、追问、补答）合并成一组可复算"
        "的判定。第一，两轮必须**完整计时**：每轮每一页都要有用时登记，缺页、"
        "重复登记、登记不存在的页一律不合格，该轮记录用时合计必须与申报总用时"
        "一致，并按「讲稿词数 ÷ 语速」独立复算一份估算用时供对照。"
        "第二，被问住的问题必须**100% 有补答或预案**：每条被判为被问住的提问"
        "与每条被判为被问住的追问都展开为补答义务，由该轮针对同一提问/同一"
        "追问序号的补答记录、或该题在 QA 库中已成文的预案（受限因素 / 替代证据 / "
        "计划补做 三要素齐全）关闭，未关闭差集非空即不合格。第三，两轮同一道题"
        "的表现变化被逐条对比（先按题号配对，再按问题文本相似度配对），给出"
        "改善 / 未改善 / 退步 / 保持的判定与改善率。可选读取上游 098 与 091 的"
        "真实产物做页数、题库与预案完备度的交叉核对，上游缺失时如实记为不可用。"
        "输出模拟答辩记录 Markdown（逐轮逐题）、结构化 JSON、逐轮逐页计时表 "
        "CSV、被问住问题补答闭环表 CSV 与两轮结果对比表 CSV。本步只做计时复算"
        "与补答闭环校验，不评价回答质量、不代写结论、不代替作者上台答辩。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.parsed: dict[str, Any] = {}
        self.bundle: MockDefenseBundle | None = None
        self.upstream: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []
        self.recomputed: dict[str, Any] = {}

    # ---------- 配置 ----------
    def _settings(self) -> dict[str, Any]:
        """从 ctx 读取可覆盖的方法学参数。"""
        return {
            "defense_words_per_minute": _as_int(self.ctx.config_value(
                "defense_words_per_minute"), DEFAULT_WORDS_PER_MINUTE),
            "defense_timing_tolerance_minutes": _as_float(
                self.ctx.config_value("defense_timing_tolerance_minutes"),
                TIMING_ABSOLUTE_TOLERANCE),
            "defense_timing_relative_tolerance": _as_float(
                self.ctx.config_value("defense_timing_relative_tolerance"),
                TIMING_RELATIVE_TOLERANCE),
        }

    def run(self) -> StepResult:
        """装载 → 复算 → 写产物。"""
        self.ctx.event("load_input", name=INPUT_NAME, requires_human=True,
                       upstreams=[UPSTREAM_SLIDES, UPSTREAM_QA])
        payload = load_input(self.ctx)
        self.upstream = read_upstreams(self.ctx)
        self.parsed = parse_input(payload)
        data_origin = (DATA_ORIGIN_SELFTEST if self.ctx.is_selftest
                       else DATA_ORIGIN_REAL)
        self.bundle = build_mock_defense_bundle(
            self.parsed,
            upstream=self.upstream,
            config=self._settings(),
            generated_at=io.utc_now_iso(),
            mode=self.ctx.mode,
            data_origin=data_origin)
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        """写出全部产物并回填结果。"""
        bundle = self.bundle
        if bundle is None:
            raise ClosureComputationError(
                "模拟答辩核对结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []
        written.append(store.write_text(ARTIFACT_MAIN, render_markdown(bundle)))
        written.append(store.write_json(ARTIFACT_JSON, render_json(bundle)))
        written.append(store.write_csv(
            ARTIFACT_TIMING_CSV, timing_rows(bundle),
            ("round_no", "slide_id", "slide_index", "script_words",
             "words_per_minute", "estimated_minutes", "recorded_minutes",
             "cumulative_recorded_minutes", "cumulative_estimated_minutes",
             "deviation_minutes", "deviation_ratio", "within_tolerance")))
        written.append(store.write_csv(
            ARTIFACT_CLOSURE_CSV, closure_rows(bundle),
            ("obligation_key", "round_no", "question_id", "kind", "kind_label",
             "follow_up_index", "judge_question", "elapsed_seconds", "closed",
             "closure_mode", "closure_mode_label", "supplement_ids",
             "plan_reference", "plan_source", "note")))
        written.append(store.write_csv(
            ARTIFACT_COMPARE_CSV, comparison_rows(bundle),
            ("round1_question_id", "round2_question_id", "match_method",
             "match_method_label", "text_similarity", "round1_verdict",
             "round2_verdict", "transition", "transition_label",
             "round1_elapsed_seconds", "round2_elapsed_seconds",
             "elapsed_delta_seconds")))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

        self.recomputed = self._verify_from_disk()
        self.artifact_records = [
            {"path": str(path.relative_to(store.base)).replace("\\", "/"),
             "sha256": io.sha256_file(path),
             "size_bytes": path.stat().st_size}
            for path in written if path.is_file()
        ]
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(bundle, self.artifact_records,
                                        self.recomputed)))

        return self.ctx.result(
            artifacts=written,
            metrics={
                "overall_state": bundle.overall_state,
                "defense_title": bundle.defense.get("title", ""),
                "slide_total": len(bundle.slides),
                "qa_item_total": len(bundle.qa_items),
                "round_total": len(bundle.rounds),
                "question_total": sum(item.question_total
                                      for item in bundle.round_metrics),
                "stumped_question_total": sum(item.stumped_question_total
                                             for item in bundle.round_metrics),
                "stumped_follow_up_total": sum(item.stumped_follow_up_total
                                               for item in bundle.round_metrics),
                "follow_up_total": sum(item.follow_up_total
                                       for item in bundle.round_metrics),
                "obligation_total": len(bundle.obligations),
                "closed_obligation_total": sum(
                    1 for item in bundle.obligations if item.closed),
                "unclosed_obligation_total": sum(
                    1 for item in bundle.obligations if not item.closed),
                "closure_ratio": bundle.closure_ratio,
                "comparable_question_total": bundle.comparable_question_total,
                "improvement_rate": bundle.improvement_rate,
                "round_recorded_minutes": [
                    item.recorded_total_minutes
                    for item in bundle.round_metrics],
                "round_estimated_minutes": [
                    item.estimated_total_minutes
                    for item in bundle.round_metrics],
                "round_deviation_minutes": [
                    item.deviation_minutes for item in bundle.round_metrics],
                "round_timing_complete": [
                    item.timing_complete for item in bundle.round_metrics],
                "words_per_minute": bundle.words_per_minute,
                "upstream_slides_available": bool(
                    _as_mapping(bundle.upstream.get(
                        f"upstream_{UPSTREAM_SLIDES:03d}")).get("available")),
                "upstream_qa_available": bool(
                    _as_mapping(bundle.upstream.get(
                        f"upstream_{UPSTREAM_QA:03d}")).get("available")),
                "upstream_unavailable_ids": _as_text_list(
                    bundle.upstream.get("unavailable_ids")),
                "error_finding_total": len(bundle.error_findings()),
                "warning_finding_total": len(bundle.warning_findings()),
                "requires_human_confirmation": True,
                "human_gate_state": bundle.human_gate_state,
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
                "fingerprint": bundle.fingerprint,
            },
            note=("模拟答辩只做计时复算与补答闭环校验：两轮是否都逐页计时、"
                  "每条被问住的提问与追问是否都有补答或成文预案、两轮同一题的"
                  "表现是否可比，全部由输入材料与上游 098/091 产物复算得到；"
                  "不评价回答质量、不代写研究结论、不代替作者上台答辩。"
                  "上游缺失时如实记为不可用，不以任何方式推断其内容。"),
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

    def _read_csv(self, name: str) -> list[dict[str, str]]:
        try:
            return io.read_csv(self.store.resolve(name))
        except (FileNotFoundError, OSError, ValueError):
            return []

    def _verify_from_disk(self) -> dict[str, Any]:
        """从磁盘读回产物并重算关键量（不信任内存中的判断）。"""
        report: dict[str, Any] = {"checks": [], "consistent": False}
        bundle = self.bundle
        if bundle is None:
            return report
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MAIN)
        timing_table = self._read_csv(ARTIFACT_TIMING_CSV)
        closure_table = self._read_csv(ARTIFACT_CLOSURE_CSV)
        compare_table = self._read_csv(ARTIFACT_COMPARE_CSV)

        report["checks"].append({
            "name": "json_readable",
            "ok": bool(payload),
            "detail": f"读回 {ARTIFACT_JSON}",
        })

        recomputed = build_mock_defense_bundle(
            self.parsed, upstream=self.upstream, config=self._settings(),
            generated_at=bundle.generated_at, mode=bundle.mode,
            data_origin=bundle.data_origin)
        report["checks"].append({
            "name": "bundle_recomputed_matches",
            "ok": (recomputed.fingerprint == bundle.fingerprint
                   and recomputed.closure_ratio == bundle.closure_ratio
                   and recomputed.improvement_rate == bundle.improvement_rate
                   and len(recomputed.obligations) == len(bundle.obligations)
                   and recomputed.overall_state == bundle.overall_state),
            "detail": "从磁盘材料重新计算的模拟答辩核对结论与内存结果一致",
        })

        report["checks"].append({
            "name": "markdown_carries_declarations",
            "ok": (TWO_ROUND_TAG in markdown and CLOSURE_TAG in markdown
                   and COMPARISON_TAG in markdown and HUMAN_TAG in markdown),
            "detail": "中文全文含全部机器可检索核对标记",
        })

        report["checks"].append({
            "name": "markdown_round_headings_match",
            "ok": markdown.count("## 第 ") >= len(bundle.rounds)
                   and len(ROUND_HEADING_RE.findall(markdown))
                   == len(bundle.rounds),
            "detail": (f"全文中的轮次小节 "
                       f"{len(ROUND_HEADING_RE.findall(markdown))} 个 / "
                       f"登记轮次 {len(bundle.rounds)} 轮"),
        })

        expected_timing_rows = len(bundle.slides) * len(bundle.rounds)
        report["checks"].append({
            "name": "timing_csv_row_count_matches",
            "ok": len(timing_table) == expected_timing_rows,
            "detail": (f"计时表 {len(timing_table)} 行 / 期望 "
                       f"{expected_timing_rows} 行（页数 × 轮数）"),
        })

        csv_recorded: dict[int, float] = {}
        for row in timing_table:
            round_no = _as_int(row.get("round_no"), 0)
            csv_recorded[round_no] = _round(
                csv_recorded.get(round_no, 0.0)
                + _as_float(row.get("recorded_minutes"), 0.0))
        recorded_ok = True
        for metrics in bundle.round_metrics:
            expected = metrics.recorded_total_minutes
            actual = csv_recorded.get(metrics.round_no, 0.0)
            if abs(expected - actual) > 1e-3:
                recorded_ok = False
        report["checks"].append({
            "name": "timing_csv_recorded_sum_matches",
            "ok": recorded_ok,
            "detail": ("计时表逐轮记录合计与复算一致"
                       if recorded_ok else "计时表逐轮记录合计与复算不一致"),
        })

        unclosed_csv = [row for row in closure_table
                        if row.get("closed") != "1"]
        report["checks"].append({
            "name": "closure_csv_has_no_open_row",
            "ok": len(closure_table) == len(bundle.obligations)
                   and not unclosed_csv,
            "detail": (f"闭环表 {len(closure_table)} 行，其中未关闭 "
                       f"{len(unclosed_csv)} 行"),
        })

        report["checks"].append({
            "name": "comparison_csv_row_count_matches",
            "ok": len(compare_table) == len(bundle.comparisons),
            "detail": (f"对比表 {len(compare_table)} 行 / 结构化报告 "
                       f"{len(bundle.comparisons)} 行"),
        })

        stored_unclosed = _as_text_list(payload.get("unclosed_obligation_keys"))
        report["checks"].append({
            "name": "unclosed_difference_is_empty",
            "ok": not stored_unclosed
                   and not bundle.unclosed_obligations(),
            "detail": (f"未关闭义务差集 {len(stored_unclosed)} 条"
                       f"（键：{'、'.join(stored_unclosed) or '空'}）"),
        })

        report["consistent"] = all(item["ok"] for item in report["checks"])
        report["overall_state"] = bundle.overall_state
        report["closure_ratio"] = bundle.closure_ratio
        return report

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        """≥10 条基于产物内容与真实复算的断言。"""
        return self._checks()

    def _checks(self) -> list[Check]:
        bundle = self.bundle
        if bundle is None:
            return [Check(name="bundle_built", passed=False,
                          detail="模拟答辩核对结果未生成，无法核对产物",
                          evidence=ARTIFACT_MAIN)]
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MAIN)
        timing_table = self._read_csv(ARTIFACT_TIMING_CSV)
        closure_table = self._read_csv(ARTIFACT_CLOSURE_CSV)
        compare_table = self._read_csv(ARTIFACT_COMPARE_CSV)
        checks: list[Check] = []

        # 1. 主产物存在且含两轮记录与全部核对标记
        main_path = self.store.resolve(ARTIFACT_MAIN)
        checks.append(Check(
            name="mock_defense_record_exists_with_two_rounds",
            passed=(main_path.is_file() and bool(markdown)
                    and TWO_ROUND_TAG in markdown and CLOSURE_TAG in markdown
                    and COMPARISON_TAG in markdown
                    and len(ROUND_HEADING_RE.findall(markdown))
                    == len(bundle.rounds)),
            detail=(f"主产物 {ARTIFACT_MAIN} {len(markdown)} 字符，"
                    f"轮次小节 {len(ROUND_HEADING_RE.findall(markdown))} 个 / "
                    f"登记轮次 {len(bundle.rounds)} 轮，含全部机器标记"),
            evidence=ARTIFACT_MAIN))

        # 2. 恰有两轮（规格点名）
        recomputed = build_mock_defense_bundle(
            self.parsed, upstream=self.upstream, config=self._settings(),
            generated_at=bundle.generated_at, mode=bundle.mode,
            data_origin=bundle.data_origin)
        checks.append(Check(
            name="exactly_two_rounds_recorded",
            passed=(len(bundle.rounds) == REQUIRED_ROUNDS
                    and len(recomputed.rounds) == REQUIRED_ROUNDS
                    and len({item.round_no for item in bundle.rounds})
                    == REQUIRED_ROUNDS),
            detail=(f"登记轮次 {len(bundle.rounds)} 轮（要求 {REQUIRED_ROUNDS} 轮），"
                    f"轮次编号去重后 {len({item.round_no for item in bundle.rounds})}"
                    " 个"),
            evidence=ARTIFACT_MAIN))

        # 3. 两轮逐页计时完整（每轮每页都有用时记录）
        checks.append(Check(
            name="both_rounds_timed_page_by_page",
            passed=(all(item.timing_complete
                        for item in bundle.round_metrics)
                    and len(bundle.round_metrics) == REQUIRED_ROUNDS
                    and all(item.missing_page_total == 0
                            for item in bundle.round_metrics)
                    and _bundle_timing_complete(recomputed)),
            detail=("；".join(
                f"第 {item.round_no} 轮缺页 {item.missing_page_total} 页、"
                f"计时完整={item.timing_complete}"
                for item in bundle.round_metrics)),
            evidence=ARTIFACT_TIMING_CSV))

        # 4. 计时表行数 = 页数 × 轮数，且每轮记录合计与申报总用时一致
        csv_recorded: dict[int, float] = {}
        for row in timing_table:
            round_no = _as_int(row.get("round_no"), 0)
            csv_recorded[round_no] = _round(
                csv_recorded.get(round_no, 0.0)
                + _as_float(row.get("recorded_minutes"), 0.0))
        totals_consistent = True
        for metrics in bundle.round_metrics:
            if abs(csv_recorded.get(metrics.round_no, 0.0)
                   - metrics.declared_total_minutes) > ROUND_TOTAL_TOLERANCE:
                totals_consistent = False
        checks.append(Check(
            name="timing_csv_covers_every_page_of_every_round",
            passed=(len(timing_table) == len(bundle.slides) * len(bundle.rounds)
                    and totals_consistent),
            detail=(f"计时表 {len(timing_table)} 行 / 期望 "
                    f"{len(bundle.slides) * len(bundle.rounds)} 行；"
                    f"各轮记录合计与申报总用时一致={totals_consistent}"),
            evidence=ARTIFACT_TIMING_CSV))

        # 5. 计时可复算：记录用时与「讲稿词数 ÷ 语速」的估算逐轮对照
        estimate_ok = True
        for metrics in bundle.round_metrics:
            manual = sum(slide.script_words
                         / float(bundle.words_per_minute)
                         for slide in bundle.slides)
            if abs(manual - metrics.estimated_total_minutes) > 1e-3:
                estimate_ok = False
        checks.append(Check(
            name="timing_estimate_recomputed_from_script_words",
            passed=(estimate_ok
                    and abs(sum(item.recorded_total_minutes
                                for item in bundle.round_metrics)
                            - sum(csv_recorded.values())) < 1e-3),
            detail=(f"逐轮估算用时由讲稿词数 ÷ 语速 "
                    f"{bundle.words_per_minute} 词/分 复算得到；"
                    f"CSV 记录合计 {sum(csv_recorded.values()):.4f} 分钟，"
                    f"内存记录合计 "
                    f"{sum(item.recorded_total_minutes for item in bundle.round_metrics):.4f}"
                    " 分钟"),
            evidence=ARTIFACT_TIMING_CSV))

        # 6. 被问住问题 100% 有补答或预案（差集为空，重新计算）
        recomputed_unclosed = recomputed.unclosed_obligations()
        checks.append(Check(
            name="every_stumped_question_has_supplement_or_plan",
            passed=(not bundle.unclosed_obligations()
                    and not recomputed_unclosed
                    and len(bundle.obligations) >= 1
                    and bundle.closure_ratio == 1.0),
            detail=(f"补答义务 {len(bundle.obligations)} 条，"
                    f"已关闭 {sum(1 for item in bundle.obligations if item.closed)}"
                    f" 条，未关闭 {len(bundle.unclosed_obligations())} 条，"
                    f"闭环率 {bundle.closure_ratio:.4f}；"
                    f"重算未关闭 {len(recomputed_unclosed)} 条"),
            evidence=ARTIFACT_CLOSURE_CSV))

        # 7. 追问被计数并纳入补答义务
        stumped_follow_ups = sum(item.stumped_follow_up_total
                                 for item in bundle.round_metrics)
        follow_up_obligations = sum(
            1 for item in bundle.obligations
            if item.kind == OBLIGATION_FOLLOW_UP)
        checks.append(Check(
            name="follow_ups_counted_as_closure_obligations",
            passed=(follow_up_obligations == stumped_follow_ups
                    and stumped_follow_ups >= 1
                    and all(item.closed for item in bundle.obligations
                            if item.kind == OBLIGATION_FOLLOW_UP)),
            detail=(f"被判为被问住的追问 {stumped_follow_ups} 次，"
                    f"对应追问义务 {follow_up_obligations} 条，"
                    f"全部已关闭="
                    f"{all(item.closed for item in bundle.obligations if item.kind == OBLIGATION_FOLLOW_UP)}"),
            evidence=ARTIFACT_CLOSURE_CSV))

        # 8. 闭环表与复算义务逐条对齐，且没有未关闭行
        closure_keys = {row.get("obligation_key") for row in closure_table}
        bundle_keys = {item.obligation_key() for item in bundle.obligations}
        open_rows = [row for row in closure_table
                     if row.get("closed") != "1"]
        checks.append(Check(
            name="closure_table_matches_recomputed_obligations",
            passed=(closure_keys == bundle_keys
                    and len(closure_table) == len(bundle.obligations)
                    and not open_rows),
            detail=(f"闭环表 {len(closure_table)} 行 / 义务 {len(bundle.obligations)}"
                    f" 条；键集合一致={closure_keys == bundle_keys}；"
                    f"未关闭行 {len(open_rows)} 行"),
            evidence=ARTIFACT_CLOSURE_CSV))

        # 9. 补答关闭方式确实来自补答记录或成文预案
        supplement_ids = {supplement.supplement_id
                          for record in bundle.rounds
                          for supplement in record.supplements}
        closure_modes_ok = True
        for item in bundle.obligations:
            if item.closure_mode == CLOSURE_SUPPLEMENT:
                if not item.supplement_ids or not set(
                        item.supplement_ids) <= supplement_ids:
                    closure_modes_ok = False
            elif item.closure_mode == CLOSURE_PLAN:
                qa_item = bundle.qa_item_by_id(item.question_id)
                if qa_item is None or not qa_item.plan_is_complete():
                    closure_modes_ok = False
            elif item.closure_mode == CLOSURE_PLAN_UPSTREAM:
                upstream_plans = _as_mapping(
                    _as_mapping(
                        _as_mapping(bundle.upstream.get(
                            f"upstream_{UPSTREAM_QA:03d}")).get("plans")))
                if not plan_is_complete(
                        upstream_plans.get(item.question_id, {})):
                    closure_modes_ok = False
            else:
                closure_modes_ok = False
        checks.append(Check(
            name="closure_source_is_supplement_or_written_plan",
            passed=closure_modes_ok and len(bundle.obligations) >= 1,
            detail=(f"每条义务的关闭方式都能追溯到补答记录或成文预案："
                    f"{closure_modes_ok}；补答记录 {len(supplement_ids)} 条，"
                    f"按方式分布 "
                    f"{_closure_mode_distribution(bundle)}"),
            evidence=ARTIFACT_CLOSURE_CSV))

        # 10. 两轮结果对比：可比题数与改善率可复算
        improved = sum(1 for item in bundle.comparisons
                       if item.transition == TRANSITION_IMPROVED)
        comparable = sum(1 for item in bundle.comparisons
                         if item.match_method in (MATCH_BY_ID, MATCH_BY_TEXT))
        manual_rate = _ratio(improved, comparable)
        checks.append(Check(
            name="round_comparison_recomputed_matches",
            passed=(len(compare_table) == len(bundle.comparisons)
                    and comparable == bundle.comparable_question_total
                    and abs(manual_rate - bundle.improvement_rate) < 1e-6
                    and comparable >= 1),
            detail=(f"对比表 {len(compare_table)} 行 / 比较 {len(bundle.comparisons)}"
                    f" 行；可比题数 {comparable}，改善 {improved} 题，"
                    f"改善率复算 {manual_rate:.4f} / 记录 "
                    f"{bundle.improvement_rate:.4f}"),
            evidence=ARTIFACT_COMPARE_CSV))

        # 11. 对比表逐行自洽：转变类型与两轮判定一致
        transition_ok = all(
            item.transition == classify_transition(item.round1_verdict,
                                                   item.round2_verdict)
            for item in bundle.comparisons)
        checks.append(Check(
            name="comparison_transition_consistent_with_verdicts",
            passed=transition_ok,
            detail=(f"对比表 {len(compare_table)} 行的转变类型均由两轮判定"
                    f"重新推导得到：{transition_ok}"),
            evidence=ARTIFACT_COMPARE_CSV))

        # 12. 结构化报告区块齐备
        required_blocks = ("slides", "qa_items", "rounds", "timings",
                           "obligations", "comparisons", "round_metrics",
                           "findings", "upstream", "spec", "counts",
                           "disclaimers", "two_round_tag", "closure_tag",
                           "comparison_tag", "human_tag", "scope_statement")
        missing_blocks = [block for block in required_blocks
                          if block not in payload]
        counts_block = _as_mapping(payload.get("counts"))
        recorded_round_total = _as_int(counts_block.get("round_total"), 0)
        checks.append(Check(
            name="structured_report_complete",
            passed=(not missing_blocks
                    and bool(payload.get("fingerprint"))
                    and recorded_round_total == len(bundle.rounds)),
            detail=(f"结构化报告区块 {len(required_blocks) - len(missing_blocks)}"
                    f"/{len(required_blocks)} 齐备，缺失 {missing_blocks}；"
                    f"登记轮次 {recorded_round_total}"),
            evidence=ARTIFACT_JSON))

        # 13. 上游可用性如实记录
        stored_slides = _as_mapping(
            payload.get("upstream", {}).get(
                f"upstream_{UPSTREAM_SLIDES:03d}") if isinstance(
                    payload.get("upstream"), Mapping) else {})
        stored_qa = _as_mapping(
            payload.get("upstream", {}).get(
                f"upstream_{UPSTREAM_QA:03d}") if isinstance(
                    payload.get("upstream"), Mapping) else {})
        live_slides = _as_mapping(bundle.upstream.get(
            f"upstream_{UPSTREAM_SLIDES:03d}"))
        live_qa = _as_mapping(bundle.upstream.get(f"upstream_{UPSTREAM_QA:03d}"))
        upstream_ok = (
            _as_bool(stored_slides.get("available"))
            == _as_bool(live_slides.get("available"))
            and _as_bool(stored_qa.get("available"))
            == _as_bool(live_qa.get("available"))
            and (_as_bool(live_slides.get("available"))
                 or bool(_as_text(live_slides.get("reason"))))
            and (_as_bool(live_qa.get("available"))
                 or bool(_as_text(live_qa.get("reason")))))
        checks.append(Check(
            name="upstream_availability_recorded_truthfully",
            passed=upstream_ok,
            detail=(f"上游 {UPSTREAM_SLIDES:03d} 可用="
                    f"{_as_bool(live_slides.get('available'))}，"
                    f"上游 {UPSTREAM_QA:03d} 可用="
                    f"{_as_bool(live_qa.get('available'))}；"
                    f"不可用时原因已登记="
                    f"{bool(_as_text(live_slides.get('reason')) or _as_text(live_qa.get('reason')))}"),
            evidence=ARTIFACT_JSON))

        # 14. 人工复核闸门状态与登记一致
        checks.append(Check(
            name="human_review_gate_state_consistent",
            passed=(bundle.human_gate_state
                    in (HUMAN_CONFIRMED, HUMAN_AWAITING)
                    and _as_text(payload.get("human_gate_state"))
                    == bundle.human_gate_state
                    and HUMAN_TAG in markdown),
            detail=(f"人工复核状态 {bundle.human_gate_state}；"
                    f"复核人 {bundle.human_confirmed_by or '未登记'}；"
                    f"产物中带有人工评估标记={HUMAN_TAG in markdown}"),
            evidence=ARTIFACT_JSON))

        # 15. 核验记录与内嵌自测已写出
        verification = self._read_json(ARTIFACT_VERIFICATION)
        selftest = self._read_json(ARTIFACT_SELFTEST)
        checks.append(Check(
            name="verification_and_selftest_records_written",
            passed=(_as_int(selftest.get("total"), 0) >= 40
                    and _as_int(selftest.get("passed"), 0)
                    == _as_int(selftest.get("total"), -1)
                    and _as_int(verification.get("artifact_count"), 0) >= 4),
            detail=(f"内嵌自测 {_as_int(selftest.get('passed'), 0)}/"
                    f"{_as_int(selftest.get('total'), 0)} 通过，"
                    f"核验记录登记 {_as_int(verification.get('artifact_count'), 0)}"
                    " 个产物"),
            evidence=ARTIFACT_SELFTEST))

        # 16. 磁盘复算一致
        recomputed_report = _as_mapping(self.recomputed)
        checks.append(Check(
            name="artifacts_recomputed_from_disk_consistent",
            passed=_as_bool(recomputed_report.get("consistent")),
            detail=(f"磁盘复算 {len(_as_sequence(recomputed_report.get('checks')))}"
                    f" 项，一致={recomputed_report.get('consistent')}"),
            evidence=ARTIFACT_VERIFICATION))

        # 17. 边界声明在产物中可检索
        checks.append(Check(
            name="scope_statements_declared_in_artifacts",
            passed=(SCOPE_STATEMENT in markdown
                    and SCOPE_STATEMENT in _as_text(
                        payload.get("scope_statement"))
                    and len(_as_text_list(payload.get("disclaimers"))) >= 5),
            detail=(f"边界声明在中文全文与结构化报告中均出现，"
                    f"声明条目 {len(_as_text_list(payload.get('disclaimers')))} 条"),
            evidence=ARTIFACT_JSON))

        # 18. 总体状态与分项结论自洽
        checks.append(Check(
            name="overall_state_consistent_with_components",
            passed=(bundle.overall_state
                    == (STATE_READY if not bundle.error_findings()
                        else STATE_NEEDS_REWORK)
                    and _as_text(payload.get("overall_state"))
                    == bundle.overall_state),
            detail=(f"产物记录的总体状态 {bundle.overall_state}；"
                    f"阻断性问题 {len(bundle.error_findings())} 条，"
                    f"提示 {len(bundle.warning_findings())} 条"),
            evidence=ARTIFACT_JSON))

        # 19. 指纹可复算
        checks.append(Check(
            name="bundle_fingerprint_recomputed_matches",
            passed=(recomputed.fingerprint == bundle.fingerprint
                    and _as_text(payload.get("fingerprint"))
                    == bundle.fingerprint),
            detail=(f"重新计算的指纹 {recomputed.fingerprint[:16]}…，"
                    f"产物记录 {bundle.fingerprint[:16]}…"),
            evidence=ARTIFACT_JSON))
        return checks


# ---------------------------------------------------------------------------
# 16. 内嵌自测
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any) -> dict[str, Any]:
    """构造一条自测用例记录；比较失败时 actual/expected 原样保留。"""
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
    if isinstance(value, datetime):
        return value.isoformat()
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


def _selftest_material() -> dict[str, Any]:
    """自检用合成材料（仅用于 self_test，不写盘、不作为研究证据）。

    合成材料刻意覆盖：两轮各 4 页逐页计时、被问住的提问与追问、靠补答关闭
    与靠成文预案关闭两条路径、题号相同与仅文本相近两种跨轮配对、以及一条
    预案未成文的题，使每一条判定都有确定的期望值。全部内容为合成材料，
    不得当作研究证据或结论。
    """
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "evidence_origin": DATA_ORIGIN_SELFTEST,
        "defense": {
            "title": "Synthetic Simulated Defense Session",
            "presenter": "Synthetic Candidate",
            "occasion": "Synthetic Review Panel",
            "date": "2026-11-16",
        },
        "speaking": {
            "words_per_minute": 120,
            "timing_tolerance_minutes": 1.0,
            "timing_relative_tolerance": 0.15,
        },
        "slides": [
            {"slide_id": "S01", "title": "Synthetic scope page",
             "section": "question", "script_words": 120},
            {"slide_id": "S02", "title": "Synthetic method page",
             "section": "method", "script_words": 180},
            {"slide_id": "S03", "title": "Synthetic evidence page",
             "section": "contribution", "script_words": 150},
            {"slide_id": "S04", "title": "Synthetic boundary page",
             "section": "limitation", "script_words": 90},
        ],
        "qa_bank": [
            {"question_id": "Q-01", "text": "合成问题：缺少对照臂时比较如何成立",
             "weakness_ids": ["W-01"], "difficulty": "hard",
             "answer_kind": "承认不知道",
             "answer_points": ["合成回答要点：以同期对照读数界定比较口径。"],
             "fallback_plan": {
                 "limitation": "合成受限因素：对照臂受限于登记范围。",
                 "alternative_evidence": "合成替代证据：以同期读数作为参照。",
                 "planned_action": "合成计划补做：按脚本重跑对照臂登记。"}},
            {"question_id": "Q-02", "text": "合成问题：方向性读数缺失时如何解释",
             "weakness_ids": ["W-02"], "difficulty": "medium",
             "answer_kind": "承认不知道",
             "answer_points": ["合成回答要点：读数方向尚未登记。"],
             "fallback_plan": {
                 "limitation": "合成受限因素：受限于数据留存口径。",
                 "alternative_evidence": "合成替代证据：以区间完整覆盖替代。",
                 "planned_action": "合成计划补做：补跑检验并写入修订稿。"}},
            {"question_id": "Q-03", "text": "合成问题：子集样本规模受限如何处理",
             "weakness_ids": ["W-03"], "difficulty": "hard",
             "answer_kind": "有据可答",
             "answer_points": ["合成回答要点：受限范围已写明。"]},
            {"question_id": "Q-04", "text": "合成问题：结论范围宽于材料覆盖",
             "weakness_ids": ["W-04"], "difficulty": "easy",
             "answer_kind": "承认不知道",
             "answer_points": ["合成回答要点：表述范围待收窄。"],
             "fallback_plan": {
                 "limitation": "合成受限因素：外推边界受限于已覆盖层级。",
                 "alternative_evidence": "合成替代证据：以已覆盖层级结果替代。"}},
            {"question_id": "Q-05", "text": "合成问题：中间量未复算如何补救",
             "weakness_ids": ["W-05"], "difficulty": "medium",
             "answer_kind": "有据可答",
             "answer_points": ["合成回答要点：复算脚本与主分析同配置。"]},
            {"question_id": "Q-02R", "text": "合成问题：方向性读数缺失时如何解释",
             "weakness_ids": ["W-02"], "difficulty": "medium",
             "answer_kind": "有据可答",
             "answer_points": ["合成回答要点：同一条缺口的另一种问法。"]},
        ],
        "rounds": [
            {
                "round_no": 1,
                "date": "2026-11-16T09:00:00+00:00",
                "panel": "Synthetic Panel Alpha",
                "declared_total_minutes": 4.8,
                "questions": [
                    {"question_id": "Q-01",
                     "judge_question": "合成评委提问：缺少对照臂时比较如何成立",
                     "elapsed_seconds": 45, "verdict": "被问住"},
                    {"question_id": "Q-02",
                     "judge_question": "合成评委提问：方向性读数缺失时如何解释",
                     "elapsed_seconds": 50, "verdict": "被问住",
                     "follow_ups": [
                         {"text": "合成评委追问：替代证据具体是什么",
                          "elapsed_seconds": 20, "verdict": "被问住"}]},
                    {"question_id": "Q-03",
                     "judge_question": "合成评委提问：子集样本规模受限如何处理",
                     "elapsed_seconds": 30, "verdict": "通过"},
                    {"question_id": "Q-04",
                     "judge_question": "合成评委提问：结论范围宽于材料覆盖",
                     "elapsed_seconds": 25, "verdict": "通过"},
                ],
                "timings": [
                    {"slide_id": "S01", "minutes": 1.1},
                    {"slide_id": "S02", "minutes": 1.6},
                    {"slide_id": "S03", "minutes": 1.3},
                    {"slide_id": "S04", "minutes": 0.8},
                ],
                "supplements": [
                    {"supplement_id": "SUP-R1-01", "question_id": "Q-02",
                     "follow_up_index": 0,
                     "content": "合成补答：针对提问本身的补答文本。"},
                    {"supplement_id": "SUP-R1-02", "question_id": "Q-02",
                     "follow_up_index": 1,
                     "content": "合成补答：针对第一次追问的补答文本。"},
                ],
            },
            {
                "round_no": 2,
                "date": "2026-11-16T14:00:00+00:00",
                "panel": "Synthetic Panel Beta",
                "declared_total_minutes": 4.5,
                "questions": [
                    {"question_id": "Q-01",
                     "judge_question": "合成评委提问：缺少对照臂时比较如何成立",
                     "elapsed_seconds": 40, "verdict": "通过"},
                    {"question_id": "Q-03",
                     "judge_question": "合成评委提问：子集样本规模受限如何处理",
                     "elapsed_seconds": 55, "verdict": "被问住",
                     "follow_ups": [
                         {"text": "合成评委追问：受限范围如何写进修订稿",
                          "elapsed_seconds": 25, "verdict": "被问住"}]},
                    {"question_id": "Q-02R",
                     "judge_question": "合成评委提问：方向性读数缺失时如何解释",
                     "elapsed_seconds": 30, "verdict": "被问住"},
                    {"question_id": "Q-05",
                     "judge_question": "合成评委提问：中间量未复算如何补救",
                     "elapsed_seconds": 35, "verdict": "通过"},
                ],
                "timings": [
                    {"slide_id": "S01", "minutes": 1.0},
                    {"slide_id": "S02", "minutes": 1.5},
                    {"slide_id": "S03", "minutes": 1.2},
                    {"slide_id": "S04", "minutes": 0.8},
                ],
                "supplements": [
                    {"supplement_id": "SUP-R2-01", "question_id": "Q-03",
                     "follow_up_index": 0,
                     "content": "合成补答：第二轮针对提问本身的补答文本。"},
                    {"supplement_id": "SUP-R2-02", "question_id": "Q-03",
                     "follow_up_index": 1,
                     "content": "合成补答：第二轮针对追问的补答文本。"},
                    {"supplement_id": "SUP-R2-03", "question_id": "Q-02R",
                     "follow_up_index": 0,
                     "content": "合成补答：第二轮针对另一种问法的补答文本。"},
                ],
            },
        ],
        "signoff": {
            "status": "confirmed",
            "signed_by": "Synthetic Candidate",
            "signed_at": "2026-11-16T15:00:00+00:00",
            "note": "合成签署记录：仅用于验证记录路径。",
        },
    }


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：文本与相似度内核（已知参考值）、数据模型往返、输入解析的异常
    分支、两轮完整计时（含缺页/重复登记/合计不符）、被问住问题的补答闭环
    （含追问未闭环、预案未成文）、两轮结果对比、以及产物渲染。
    """
    cases: list[dict[str, Any]] = []

    # ---- A. 文本与相似度内核（已知参考值） ----
    cases.append(_case("levenshtein_known",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_equal", levenshtein("same", "same"), 0))
    cases.append(_case("levenshtein_empty_left", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_empty_right", levenshtein("abc", ""), 3))
    cases.append(_case("jaro_known", _round(jaro_similarity("MARTHA",
                                                            "MARHTA"), 6),
                       0.944444))
    cases.append(_case("jaro_winkler_known",
                       _round(jaro_winkler("MARTHA", "MARHTA"), 6), 0.961111))
    cases.append(_case("jaro_identical", jaro_similarity("abc", "abc"), 1.0))
    cases.append(_case("jaro_empty", jaro_similarity("", "abc"), 0.0))
    cases.append(_case("token_jaccard_known",
                       _round(token_jaccard("a b", "b c"), 6), 0.333333))
    cases.append(_case("token_jaccard_empty", token_jaccard("", ""), 0.0))
    cases.append(_case("shingle_similarity_identical",
                       _round(shingle_similarity("alpha beta", "alpha beta"),
                              6), 1.0))
    cases.append(_case("shingle_similarity_disjoint",
                       _round(shingle_similarity("alpha", "zzzz"), 6), 0.0))
    cases.append(_case("cosine_similarity_identical",
                       _round(cosine_similarity("alpha beta", "alpha beta"), 6),
                       1.0))
    cases.append(_case("cosine_similarity_disjoint",
                       _round(cosine_similarity("alpha", "omega"), 6), 0.0))
    cases.append(_case("sha256_text_known",
                       sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_obj_key_order_invariant",
                       sha256_obj({"a": 1, "b": 2}) == sha256_obj(
                           {"b": 2, "a": 1}), True))
    cases.append(_case("normalize_space_collapses",
                       normalize_space("  a \n\t b  "), "a b"))
    cases.append(_case("normalize_key_strips_punctuation",
                       normalize_key("Q-01: 合成？"), "q01合成"))
    cases.append(_case("normalize_space_empty", normalize_space("   "), ""))
    cases.append(_case("as_bool_true_text", _as_bool("yes"), True))
    cases.append(_case("as_bool_default", _as_bool("unknown", default=True),
                       True))
    cases.append(_case("as_int_from_text", _as_int(" 42 "), 42))
    cases.append(_case("as_int_bad_text", _as_int("4x2", default=-1), -1))
    cases.append(_case("as_float_from_text", _round(_as_float("1.5")), 1.5))
    cases.append(_case("as_float_bad_text",
                       _round(_as_float("x", default=2.5)), 2.5))
    cases.append(_case("as_text_list_from_string",
                       _as_text_list("a, b ,c"), ["a", "b", "c"]))
    cases.append(_case("mean_known", _round(_mean([1.0, 2.0, 3.0])), 2.0))
    cases.append(_case("percentile_median_known",
                       _round(_percentile([1.0, 2.0, 3.0, 4.0], 0.5)), 2.5))
    cases.append(_case("percentile_empty", _percentile([], 0.5), 0.0))
    cases.append(_case("sample_std_known",
                       _round(_sample_std([2, 4, 4, 4, 5, 5, 7, 9])), 2.1381))
    cases.append(_case("sample_std_single", _sample_std([5.0]), 0.0))
    cases.append(_case("ratio_zero_denominator", _ratio(1.0, 0.0), 0.0))
    cases.append(_case("speech_units_latin",
                       count_speech_units("alpha beta gamma"), 3))
    cases.append(_case("speech_units_cjk", count_speech_units("测试文本"), 4))
    cases.append(_case("speech_units_mixed",
                       count_speech_units("测试 alpha"), 3))
    cases.append(_case("speech_units_empty", count_speech_units("   "), 0))
    cases.append(_case("estimate_minutes_known",
                       estimate_minutes(240, 120), 2.0))
    cases.append(_case("estimate_minutes_half",
                       estimate_minutes(90, 120), 0.75))
    cases.append(_case("estimate_minutes_rejects_zero_speed",
                       _expect_raises("estimate_minutes_zero_speed",
                                      TimingRecordError,
                                      lambda: estimate_minutes(100, 0))[
                           "passed"], True))
    cases.append(_case("timing_tolerance_uses_max",
                       _round(timing_tolerance_for(10.0, 1.0, 0.15)), 1.5))
    cases.append(_case("timing_tolerance_absolute_floor",
                       _round(timing_tolerance_for(2.0, 1.0, 0.15)), 1.0))

    # ---- B. 枚举归一化 ----
    cases.append(_case("verdict_alias_cn",
                       normalize_verdict("被问住")[0], VERDICT_STUMPED))
    cases.append(_case("verdict_alias_passed",
                       normalize_verdict("通过")[0], VERDICT_PASSED))
    cases.append(_case("verdict_alias_en",
                       normalize_verdict("stumped")[0], VERDICT_STUMPED))
    cases.append(_case("verdict_empty_is_unknown",
                       normalize_verdict("")[0], VERDICT_UNKNOWN))
    cases.append(_case("verdict_unrecognized",
                       normalize_verdict("毫无头绪")[0], VERDICT_UNKNOWN))
    cases.append(_case("difficulty_alias_cn",
                       normalize_difficulty("困难")[0], DIFFICULTY_HARD))
    cases.append(_case("difficulty_unknown_is_unspecified",
                       normalize_difficulty("")[0], DIFFICULTY_UNSPECIFIED))
    cases.append(_case("difficulty_weight_known",
                       difficulty_weight(DIFFICULTY_HARD), 3))
    cases.append(_case("difficulty_label_known",
                       difficulty_label(DIFFICULTY_MEDIUM), "中"))
    cases.append(_case("plan_missing_parts_empty",
                       plan_missing_parts({PLAN_LIMITS: "a", PLAN_ALTERNATIVE: "b",
                                           PLAN_ACTION: "c"}), []))
    cases.append(_case("plan_missing_parts_detects_gap",
                       plan_missing_parts({PLAN_LIMITS: "a"}),
                       [PLAN_ALTERNATIVE, PLAN_ACTION]))
    cases.append(_case("plan_is_complete_true",
                       plan_is_complete({PLAN_LIMITS: "a", PLAN_ALTERNATIVE: "b",
                                         PLAN_ACTION: "c"}), True))
    cases.append(_case("plan_is_complete_false",
                       plan_is_complete({PLAN_LIMITS: "a"}), False))
    cases.append(_case("normalize_plan_maps_alias",
                       sorted(normalize_plan({"受限因素": "x"}).keys()),
                       [PLAN_LIMITS]))
    cases.append(_case("classify_transition_improved",
                       classify_transition(VERDICT_STUMPED, VERDICT_PASSED),
                       TRANSITION_IMPROVED))
    cases.append(_case("classify_transition_persisted",
                       classify_transition(VERDICT_STUMPED, VERDICT_STUMPED),
                       TRANSITION_PERSISTED))
    cases.append(_case("classify_transition_regressed",
                       classify_transition(VERDICT_PASSED, VERDICT_STUMPED),
                       TRANSITION_REGRESSED))
    cases.append(_case("classify_transition_unchanged",
                       classify_transition(VERDICT_PASSED, VERDICT_PASSED),
                       TRANSITION_UNCHANGED))

    # ---- C. 数据模型往返 ----
    material = _selftest_material()
    parsed = parse_input(material)
    slide = parsed["slides"][0]
    cases.append(_case("slide_roundtrip",
                       SlidePage.from_dict(slide.to_dict()).to_dict(),
                       slide.to_dict()))
    qa_item = parsed["qa_bank"][0]
    cases.append(_case("qa_item_roundtrip",
                       QaItem.from_dict(qa_item.to_dict()).to_dict(),
                       qa_item.to_dict()))
    question = parsed["rounds"][0].questions[1]
    cases.append(_case("question_roundtrip",
                       QuestionRecord.from_dict(question.to_dict()).to_dict(),
                       question.to_dict()))
    follow_up = question.follow_ups[0]
    cases.append(_case("followup_roundtrip",
                       FollowUp.from_dict(follow_up.to_dict()).to_dict(),
                       follow_up.to_dict()))
    supplement = parsed["rounds"][0].supplements[0]
    cases.append(_case("supplement_roundtrip",
                       Supplement.from_dict(supplement.to_dict()).to_dict(),
                       supplement.to_dict()))
    round_record = parsed["rounds"][0]
    cases.append(_case("round_roundtrip",
                       RoundRecord.from_dict(round_record.to_dict()).to_dict(),
                       round_record.to_dict()))
    timing_probe = RoundTiming(round_no=1, slide_id="S01", slide_index=1,
                               script_words=120, estimated_minutes=1.0,
                               recorded_minutes=1.1, deviation_minutes=0.1)
    cases.append(_case("roundtiming_roundtrip",
                       RoundTiming.from_dict(timing_probe.to_dict()).to_dict(),
                       timing_probe.to_dict()))
    obligation_probe = Obligation(round_no=1, question_id="Q-01",
                                  follow_up_index=1,
                                  kind=OBLIGATION_FOLLOW_UP, closed=True,
                                  closure_mode=CLOSURE_SUPPLEMENT)
    cases.append(_case("obligation_roundtrip",
                       Obligation.from_dict(
                           obligation_probe.to_dict()).to_dict(),
                       obligation_probe.to_dict()))
    comparison_probe = ComparisonRow(round1_question_id="Q-01",
                                      round2_question_id="Q-01",
                                      match_method=MATCH_BY_ID,
                                      transition=TRANSITION_IMPROVED)
    cases.append(_case("comparison_roundtrip",
                       ComparisonRow.from_dict(
                           comparison_probe.to_dict()).to_dict(),
                       comparison_probe.to_dict()))
    metrics_probe = RoundMetrics(round_no=1, question_total=3,
                                 stumped_question_total=2)
    cases.append(_case("roundmetrics_roundtrip",
                       RoundMetrics.from_dict(
                           metrics_probe.to_dict()).to_dict(),
                       metrics_probe.to_dict()))
    finding_probe = Finding(code=CODE_MISSING_PAGE_TIMING,
                             severity=SEVERITY_ERROR, subject="S04")
    cases.append(_case("finding_roundtrip",
                       Finding.from_dict(finding_probe.to_dict()).to_dict(),
                       finding_probe.to_dict()))

    # ---- D. 输入解析 ----
    cases.append(_case("parse_slide_total", len(parsed["slides"]), 4))
    cases.append(_case("parse_qa_total", len(parsed["qa_bank"]), 6))
    cases.append(_case("parse_round_total", len(parsed["rounds"]), 2))
    cases.append(_case("parse_synthetic_flag", parsed["synthetic"], True))
    cases.append(_case("parse_notice_kept", parsed["notice"], SELFTEST_NOTICE))
    cases.append(_case("parse_words_per_minute",
                       parsed["words_per_minute"], 120))
    cases.append(_case("parse_defense_title", parsed["defense"]["title"],
                       "Synthetic Simulated Defense Session"))
    cases.append(_case("parse_signoff_status", parsed["signoff"]["status"],
                       HUMAN_CONFIRMED))
    cases.append(_case("parse_round_question_total",
                       len(parsed["rounds"][0].questions), 4))
    cases.append(_case("parse_round_timing_total",
                       len(parsed["rounds"][0].timings), 4))
    cases.append(_case("parse_round_supplement_total",
                       len(parsed["rounds"][1].supplements), 3))
    cases.append(_case("parse_followup_total",
                       len(parsed["rounds"][0].questions[1].follow_ups), 1))
    cases.append(_case("parse_plan_complete_count",
                       sum(1 for item in parsed["qa_bank"]
                           if item.plan_is_complete()), 2))
    cases.append(_expect_raises("parse_non_object_raises",
                                MockDefenseSchemaError,
                                lambda: parse_input([1, 2, 3])))
    one_round = _deep_copy(material)
    one_round["rounds"] = one_round["rounds"][:1]
    cases.append(_expect_raises("parse_single_round_raises",
                                RoundStructureError,
                                lambda: parse_input(one_round)))
    three_rounds = _deep_copy(material)
    three_rounds["rounds"].append(_deep_copy(three_rounds["rounds"][0]))
    three_rounds["rounds"][2]["round_no"] = 3
    cases.append(_expect_raises("parse_three_rounds_raises",
                                RoundStructureError,
                                lambda: parse_input(three_rounds)))
    duplicate_round = _deep_copy(material)
    duplicate_round["rounds"][1]["round_no"] = 1
    cases.append(_expect_raises("parse_duplicate_round_raises",
                                RoundStructureError,
                                lambda: parse_input(duplicate_round)))
    duplicate_slide = _deep_copy(material)
    duplicate_slide["slides"][1]["slide_id"] = "S01"
    cases.append(_expect_raises("parse_duplicate_slide_raises",
                                SlideStructureError,
                                lambda: parse_input(duplicate_slide)))
    missing_slide_id = _deep_copy(material)
    missing_slide_id["slides"][0].pop("slide_id")
    cases.append(_expect_raises("parse_missing_slide_id_raises",
                                SlideStructureError,
                                lambda: parse_input(missing_slide_id)))
    missing_title = _deep_copy(material)
    missing_title["slides"][0].pop("title")
    cases.append(_expect_raises("parse_missing_slide_title_raises",
                                SlideStructureError,
                                lambda: parse_input(missing_title)))
    empty_slides = _deep_copy(material)
    empty_slides["slides"] = []
    cases.append(_expect_raises("parse_empty_slides_raises",
                                SlideStructureError,
                                lambda: parse_input(empty_slides)))
    empty_qa = _deep_copy(material)
    empty_qa["qa_bank"] = []
    cases.append(_expect_raises("parse_empty_qa_raises",
                                QaBankStructureError,
                                lambda: parse_input(empty_qa)))
    duplicate_qa = _deep_copy(material)
    duplicate_qa["qa_bank"][1]["question_id"] = "Q-01"
    cases.append(_expect_raises("parse_duplicate_qa_raises",
                                QaBankStructureError,
                                lambda: parse_input(duplicate_qa)))
    missing_qa_text = _deep_copy(material)
    missing_qa_text["qa_bank"][0].pop("text")
    cases.append(_expect_raises("parse_missing_qa_text_raises",
                                QaBankStructureError,
                                lambda: parse_input(missing_qa_text)))
    negative_minutes = _deep_copy(material)
    negative_minutes["rounds"][0]["timings"][0]["minutes"] = -1
    cases.append(_expect_raises("parse_negative_minutes_raises",
                                TimingRecordError,
                                lambda: parse_input(negative_minutes)))
    missing_timing_slide = _deep_copy(material)
    missing_timing_slide["rounds"][0]["timings"][0].pop("slide_id")
    cases.append(_expect_raises("parse_missing_timing_slide_raises",
                                TimingRecordError,
                                lambda: parse_input(missing_timing_slide)))
    missing_supplement_content = _deep_copy(material)
    missing_supplement_content["rounds"][0]["supplements"][0]["content"] = ""
    cases.append(_expect_raises("parse_missing_supplement_content_raises",
                                RoundStructureError,
                                lambda: parse_input(missing_supplement_content)))
    missing_supplement_question = _deep_copy(material)
    missing_supplement_question["rounds"][0]["supplements"][0].pop(
        "question_id")
    cases.append(_expect_raises("parse_missing_supplement_question_raises",
                                RoundStructureError,
                                lambda: parse_input(missing_supplement_question)))
    empty_round_questions = _deep_copy(material)
    empty_round_questions["rounds"][0]["questions"] = []
    cases.append(_expect_raises("parse_empty_round_questions_raises",
                                RoundStructureError,
                                lambda: parse_input(empty_round_questions)))
    bad_speed = _deep_copy(material)
    bad_speed["speaking"]["words_per_minute"] = 0
    cases.append(_expect_raises("parse_zero_speed_raises",
                                TimingRecordError,
                                lambda: parse_input(bad_speed)))

    # ---- E. 正常分支：两轮完整计时 + 100% 补答闭环 ----
    bundle = build_mock_defense_bundle(
        parsed, upstream={"upstream_098": {"available": False, "reason": "x"},
                          "upstream_091": {"available": False, "reason": "y"}},
        generated_at="2026-11-16T10:00:00+00:00", mode="selftest",
        data_origin=DATA_ORIGIN_SELFTEST)
    codes = [item.code for item in bundle.error_findings()]
    cases.append(_case("bundle_no_error_finding", codes, []))
    cases.append(_case("bundle_round_total", len(bundle.rounds), 2))
    cases.append(_case("bundle_slide_total", len(bundle.slides), 4))
    cases.append(_case("bundle_timing_row_total", len(bundle.timings), 8))
    cases.append(_case("bundle_obligation_total", len(bundle.obligations), 6))
    cases.append(_case("bundle_closed_total",
                       sum(1 for item in bundle.obligations if item.closed), 6))
    cases.append(_case("bundle_unclosed_total",
                       len(bundle.unclosed_obligations()), 0))
    cases.append(_case("bundle_closure_ratio", bundle.closure_ratio, 1.0))
    cases.append(_case("bundle_followup_obligation_total",
                       sum(1 for item in bundle.obligations
                           if item.kind == OBLIGATION_FOLLOW_UP), 2))
    cases.append(_case("bundle_stumped_followup_total",
                       sum(item.stumped_follow_up_total
                           for item in bundle.round_metrics), 2))
    cases.append(_case("bundle_closure_by_supplement",
                       sum(1 for item in bundle.obligations
                           if item.closure_mode == CLOSURE_SUPPLEMENT), 5))
    cases.append(_case("bundle_closure_by_plan",
                       sum(1 for item in bundle.obligations
                           if item.closure_mode == CLOSURE_PLAN), 1))
    cases.append(_case("bundle_closure_by_plan_upstream",
                       sum(1 for item in bundle.obligations
                           if item.closure_mode == CLOSURE_PLAN_UPSTREAM), 0))
    cases.append(_case("bundle_timing_complete_all",
                       all(item.timing_complete
                           for item in bundle.round_metrics), True))
    cases.append(_case("bundle_missing_page_total",
                       sum(item.missing_page_total
                           for item in bundle.round_metrics), 0))
    cases.append(_case("bundle_timed_page_total",
                       sum(item.timed_page_total
                           for item in bundle.round_metrics), 8))
    cases.append(_case("bundle_round1_recorded_minutes",
                       bundle.round_metrics[0].recorded_total_minutes, 4.8))
    cases.append(_case("bundle_round2_recorded_minutes",
                       bundle.round_metrics[1].recorded_total_minutes, 4.5))
    cases.append(_case("bundle_round1_estimated_minutes",
                       bundle.round_metrics[0].estimated_total_minutes, 4.5))
    cases.append(_case("bundle_round1_deviation",
                       bundle.round_metrics[0].deviation_minutes, 0.3))
    cases.append(_case("bundle_round2_deviation",
                       bundle.round_metrics[1].deviation_minutes, 0.0))
    cases.append(_case("bundle_overall_ready",
                       bundle.overall_state, STATE_READY))
    cases.append(_case("bundle_human_gate_confirmed",
                       bundle.human_gate_state, HUMAN_CONFIRMED))
    cases.append(_case("bundle_fingerprint_length", len(bundle.fingerprint),
                       64))
    cases.append(_case("bundle_bundle_roundtrip",
                       MockDefenseBundle.from_dict(
                           bundle.to_dict()).to_dict(), bundle.to_dict()))
    cases.append(_case("bundle_closure_mode_distribution",
                       _closure_mode_distribution(bundle),
                       "预案 1、补答 5"))

    # ---- F. 两轮结果对比 ----
    result_rows = bundle.comparisons
    cases.append(_case("comparison_row_total", len(result_rows), 5))
    cases.append(_case("comparison_improved_total",
                       sum(1 for item in result_rows
                           if item.transition == TRANSITION_IMPROVED), 1))
    cases.append(_case("comparison_persisted_total",
                       sum(1 for item in result_rows
                           if item.transition == TRANSITION_PERSISTED), 1))
    cases.append(_case("comparison_regressed_total",
                       sum(1 for item in result_rows
                           if item.transition == TRANSITION_REGRESSED), 1))
    cases.append(_case("comparison_only_first_total",
                       sum(1 for item in result_rows
                           if item.match_method == MATCH_ONLY_FIRST), 1))
    cases.append(_case("comparison_only_second_total",
                       sum(1 for item in result_rows
                           if item.match_method == MATCH_ONLY_SECOND), 1))
    cases.append(_case("comparison_by_text_total",
                       sum(1 for item in result_rows
                           if item.match_method == MATCH_BY_TEXT), 1))
    cases.append(_case("comparison_by_id_total",
                       sum(1 for item in result_rows
                           if item.match_method == MATCH_BY_ID), 2))
    cases.append(_case("comparison_unchanged_total",
                       sum(1 for item in result_rows
                           if item.transition == TRANSITION_UNCHANGED), 2))
    cases.append(_case("comparison_improvement_rate",
                       bundle.improvement_rate, 0.333333))
    cases.append(_case("comparison_comparable_total",
                       bundle.comparable_question_total, 3))
    cases.append(_case("comparison_text_match_similarity",
                       _round(next(item.text_similarity
                                   for item in result_rows
                                   if item.match_method == MATCH_BY_TEXT), 4),
                       1.0))
    cases.append(_case("comparison_text_match_pairs_q02",
                       sorted(item.round2_question_id
                              for item in result_rows
                              if item.match_method == MATCH_BY_TEXT),
                       ["Q-02R"]))

    # ---- G. 分支：只有一轮 ----
    single_round_bundle = build_mock_defense_bundle(
        {**parsed, "rounds": parsed["rounds"][:1]})
    single_codes = [item.code for item in single_round_bundle.error_findings()]
    cases.append(_case("branch_single_round_code",
                       CODE_ROUND_COUNT_INVALID in single_codes, True))
    cases.append(_case("branch_single_round_state",
                       single_round_bundle.overall_state, STATE_NEEDS_REWORK))

    # ---- H. 分支：计时缺失 ----
    missing_timing = _deep_copy(material)
    missing_timing["rounds"][0]["timings"] = missing_timing["rounds"][0][
        "timings"][:2]
    missing_bundle = build_mock_defense_bundle(parse_input(missing_timing))
    missing_codes = [item.code for item in missing_bundle.error_findings()]
    cases.append(_case("branch_missing_timing_code",
                       CODE_MISSING_PAGE_TIMING in missing_codes, True))
    cases.append(_case("branch_missing_timing_metric",
                       missing_bundle.round_metrics[0].missing_page_total, 2))
    cases.append(_case("branch_missing_timing_complete",
                       missing_bundle.round_metrics[0].timing_complete, False))
    cases.append(_case("branch_missing_timing_state",
                       missing_bundle.overall_state, STATE_NEEDS_REWORK))
    cases.append(_case("branch_missing_timing_subject",
                       any(item.subject == "S03、S04"
                           for item in missing_bundle.error_findings()), True))

    # ---- I. 分支：计时重复登记 ----
    duplicate_timing = _deep_copy(material)
    duplicate_timing["rounds"][1]["timings"].append(
        {"slide_id": "S02", "minutes": 0.4})
    duplicate_bundle = build_mock_defense_bundle(parse_input(duplicate_timing))
    duplicate_codes = [item.code
                       for item in duplicate_bundle.error_findings()]
    cases.append(_case("branch_duplicate_timing_code",
                       CODE_DUPLICATE_PAGE_TIMING in duplicate_codes, True))
    cases.append(_case("branch_duplicate_timing_state",
                       duplicate_bundle.overall_state, STATE_NEEDS_REWORK))

    # ---- J. 分支：申报总用时与逐页合计不符 ----
    mismatch = _deep_copy(material)
    mismatch["rounds"][0]["declared_total_minutes"] = 9.9
    mismatch_bundle = build_mock_defense_bundle(parse_input(mismatch))
    mismatch_codes = [item.code for item in mismatch_bundle.error_findings()]
    cases.append(_case("branch_total_mismatch_code",
                       CODE_ROUND_TOTAL_MISMATCH in mismatch_codes, True))
    cases.append(_case("branch_total_mismatch_state",
                       mismatch_bundle.overall_state, STATE_NEEDS_REWORK))

    # ---- K. 分支：被问住但没有补答也没有预案 ----
    no_supplement = _deep_copy(material)
    no_supplement["rounds"][1]["supplements"] = [
        item for item in no_supplement["rounds"][1]["supplements"]
        if item["question_id"] != "Q-03"]
    no_supplement["qa_bank"][0].pop("fallback_plan")
    no_supplement_bundle = build_mock_defense_bundle(parse_input(no_supplement))
    no_supplement_codes = [item.code
                           for item in no_supplement_bundle.error_findings()]
    cases.append(_case("branch_unclosed_code",
                       CODE_STUMPED_QUESTION_UNCLOSED
                       in no_supplement_codes, True))
    cases.append(_case("branch_unclosed_followup_code",
                       CODE_FOLLOW_UP_UNCLOSED
                       in no_supplement_codes, True))
    cases.append(_case("branch_unclosed_count",
                       len(no_supplement_bundle.unclosed_obligations()), 3))
    cases.append(_case("branch_unclosed_closure_ratio_below_one",
                       no_supplement_bundle.closure_ratio < 1.0, True))
    cases.append(_case("branch_unclosed_state",
                       no_supplement_bundle.overall_state, STATE_NEEDS_REWORK))

    # ---- L. 分支：追问未闭环 ----
    no_followup_supplement = _deep_copy(material)
    no_followup_supplement["rounds"][1]["supplements"] = [
        item for item in no_followup_supplement["rounds"][1]["supplements"]
        if item.get("follow_up_index") != 1]
    no_followup_bundle = build_mock_defense_bundle(
        parse_input(no_followup_supplement))
    followup_codes = [item.code
                      for item in no_followup_bundle.error_findings()]
    cases.append(_case("branch_followup_unclosed_code",
                       CODE_FOLLOW_UP_UNCLOSED in followup_codes, True))
    cases.append(_case("branch_followup_unclosed_count",
                       len(no_followup_bundle.unclosed_obligations()), 1))
    cases.append(_case("branch_followup_obligation_kind",
                       no_followup_bundle.unclosed_obligations()[0].kind,
                       OBLIGATION_FOLLOW_UP))

    # ---- M. 分支：预案未成文 ----
    incomplete_plan = _deep_copy(material)
    incomplete_plan["qa_bank"][0]["fallback_plan"].pop("planned_action")
    incomplete_bundle = build_mock_defense_bundle(parse_input(incomplete_plan))
    incomplete_codes = [item.code
                        for item in incomplete_bundle.warning_findings()]
    cases.append(_case("branch_incomplete_plan_code",
                       CODE_INCOMPLETE_PLAN in incomplete_codes, True))
    cases.append(_case("branch_incomplete_plan_unclosed",
                       len(incomplete_bundle.unclosed_obligations()), 1))
    cases.append(_case("branch_incomplete_plan_state",
                       incomplete_bundle.overall_state, STATE_NEEDS_REWORK))

    # ---- N. 分支：判定缺失按被问住处理 ----
    missing_verdict = _deep_copy(material)
    missing_verdict["rounds"][1]["questions"][1].pop("verdict")
    missing_verdict_bundle = build_mock_defense_bundle(
        parse_input(missing_verdict))
    missing_verdict_codes = [item.code
                             for item in missing_verdict_bundle.warning_findings()]
    cases.append(_case("branch_unknown_verdict_code",
                       CODE_UNKNOWN_VERDICT in missing_verdict_codes, True))
    cases.append(_case("branch_unknown_verdict_treated_as_stumped",
                       any(item.question_id == "Q-03"
                           and item.kind == OBLIGATION_QUESTION
                           for item in missing_verdict_bundle.obligations),
                       True))

    # ---- N2. 分支：题目不在 QA 库中 ----
    unknown_id = _deep_copy(material)
    unknown_id["rounds"][0]["questions"][0]["question_id"] = "Q-99"
    unknown_id_bundle = build_mock_defense_bundle(parse_input(unknown_id))
    unknown_id_codes = [item.code
                        for item in unknown_id_bundle.warning_findings()]
    cases.append(_case("branch_unknown_question_id_code",
                       CODE_UNKNOWN_QUESTION_ID in unknown_id_codes, True))
    cases.append(_case("branch_unknown_question_id_unclosed",
                       len(unknown_id_bundle.unclosed_obligations()), 1))

    # ---- N3. 分支：补答指向不存在的追问 ----
    dangling = _deep_copy(material)
    dangling["rounds"][0]["supplements"].append({
        "supplement_id": "SUP-R1-99", "question_id": "Q-04",
        "follow_up_index": 3, "content": "合成悬空补答：指向不存在的追问。"})
    dangling_bundle = build_mock_defense_bundle(parse_input(dangling))
    dangling_codes = [item.code
                      for item in dangling_bundle.warning_findings()]
    cases.append(_case("branch_dangling_supplement_code",
                       CODE_SUPPLEMENT_DANGLING in dangling_codes, True))

    # ---- O. 分支：上游预案可以关闭义务 ----
    # Q-02R 在 QA 库里没有成文预案、第二轮也没有针对它的补答，
    # 此时只有上游 091 题库里的预案能关闭这条义务。
    upstream_material = _deep_copy(material)
    upstream_material["rounds"][1]["supplements"] = [
        item for item in upstream_material["rounds"][1]["supplements"]
        if item.get("question_id") != "Q-02R"]
    upstream_plan_bundle = build_mock_defense_bundle(
        parse_input(upstream_material), upstream={
            "upstream_098": {"available": False, "reason": "absent"},
            "upstream_091": {
                "available": True,
                "plans": {"Q-02R": {
                    "limitation": "合成受限因素",
                    "alternative_evidence": "合成替代证据",
                    "planned_action": "合成计划补做"}},
            },
        })
    upstream_closed = [item for item in upstream_plan_bundle.obligations
                       if item.closure_mode == CLOSURE_PLAN_UPSTREAM]
    cases.append(_case("branch_upstream_plan_closes_obligation",
                       len(upstream_closed), 1))
    cases.append(_case("branch_upstream_plan_round",
                       upstream_closed[0].round_no, 2))
    cases.append(_case("branch_upstream_plan_question",
                       upstream_closed[0].question_id, "Q-02R"))
    cases.append(_case("branch_upstream_plan_source",
                       upstream_closed[0].plan_source, "upstream_091"))

    # ---- P. 分支：讲稿词数与实测不一致 ----
    script_mismatch = _deep_copy(material)
    script_mismatch["slides"][0]["script_text"] = "合成讲稿文本"
    script_mismatch_bundle = build_mock_defense_bundle(
        parse_input(script_mismatch))
    script_codes = [item.code
                    for item in script_mismatch_bundle.warning_findings()]
    cases.append(_case("branch_script_mismatch_code",
                       CODE_SCRIPT_WORD_MISMATCH in script_codes, True))
    empty_script = _deep_copy(material)
    empty_script["slides"][2]["script_words"] = 0
    empty_script_bundle = build_mock_defense_bundle(parse_input(empty_script))
    empty_script_codes = [item.code
                          for item in empty_script_bundle.warning_findings()]
    cases.append(_case("branch_empty_script_code",
                       CODE_SCRIPT_EMPTY in empty_script_codes, True))

    # ---- Q. 分支：问答耗时超过该轮计时 ----
    qa_exceeds = _deep_copy(material)
    qa_exceeds["rounds"][0]["questions"][0]["elapsed_seconds"] = 900
    qa_exceeds_bundle = build_mock_defense_bundle(parse_input(qa_exceeds))
    qa_exceeds_codes = [item.code
                        for item in qa_exceeds_bundle.warning_findings()]
    cases.append(_case("branch_qa_time_exceeds_code",
                       CODE_QA_TIME_EXCEEDS_ROUND in qa_exceeds_codes, True))

    # ---- R. 分支：两轮对比只配上一题 ----
    partial_rounds = _deep_copy(material)
    partial_rounds["rounds"][1]["questions"] = [
        item for item in partial_rounds["rounds"][1]["questions"]
        if item["question_id"] == "Q-01"]
    partial_bundle = build_mock_defense_bundle(parse_input(partial_rounds))
    partial_rows = partial_bundle.comparisons
    cases.append(_case("branch_partial_match_total", len(partial_rows), 4))
    cases.append(_case("branch_partial_only_first",
                       sum(1 for item in partial_rows
                           if item.match_method == MATCH_ONLY_FIRST), 3))
    cases.append(_case("branch_partial_only_second",
                       sum(1 for item in partial_rows
                           if item.match_method == MATCH_ONLY_SECOND), 0))
    cases.append(_case("branch_partial_comparable",
                       sum(1 for item in partial_rows
                           if item.match_method in (MATCH_BY_ID, MATCH_BY_TEXT)), 1))

    # ---- S. 产物渲染 ----
    markdown = render_markdown(bundle)
    cases.append(_case("markdown_has_two_round_tag",
                       TWO_ROUND_TAG in markdown, True))
    cases.append(_case("markdown_has_closure_tag",
                       CLOSURE_TAG in markdown, True))
    cases.append(_case("markdown_has_comparison_tag",
                       COMPARISON_TAG in markdown, True))
    cases.append(_case("markdown_has_human_tag", HUMAN_TAG in markdown, True))
    cases.append(_case("markdown_has_scope_statement",
                       SCOPE_STATEMENT in markdown, True))
    cases.append(_case("markdown_free_of_unfilled_markers",
                       PLACEHOLDER_RE.search(markdown) is None, True))
    cases.append(_case("markdown_round_heading_count",
                       len(ROUND_HEADING_RE.findall(markdown)), 2))
    cases.append(_case("markdown_contains_question_ids",
                       all(f"Q-0{index}" in markdown for index in range(1, 6)),
                       True))
    cases.append(_case("markdown_contains_supplement_ids",
                       all(item in markdown for item in
                           ("SUP-R1-01", "SUP-R2-01", "SUP-R2-02", "SUP-R2-03")),
                       True))
    timing_table = timing_rows(bundle)
    cases.append(_case("timing_rows_count", len(timing_table), 8))
    cases.append(_case("timing_rows_within_tolerance",
                       all(row["within_tolerance"] == "1"
                           for row in timing_table), True))
    cases.append(_case("timing_rows_round_coverage",
                       sorted({row["round_no"] for row in timing_table}),
                       [1, 2]))
    closure_table = closure_rows(bundle)
    cases.append(_case("closure_rows_count", len(closure_table), 6))
    cases.append(_case("closure_rows_all_closed",
                       all(row["closed"] == "1" for row in closure_table),
                       True))
    cases.append(_case("closure_rows_have_two_modes",
                       sorted({row["closure_mode"] for row in closure_table}),
                       [CLOSURE_PLAN, CLOSURE_SUPPLEMENT]))
    compare_table = comparison_rows(bundle)
    cases.append(_case("comparison_rows_count", len(compare_table), 5))
    cases.append(_case("comparison_rows_have_transitions",
                       all(row["transition_label"] for row in compare_table),
                       True))
    payload = render_json(bundle)
    cases.append(_case("json_payload_state", payload["overall_state"],
                       STATE_READY))
    cases.append(_case("json_payload_unclosed_total",
                       payload["unclosed_obligation_total"], 0))
    cases.append(_case("json_payload_disclaimers",
                       len(payload["disclaimers"]) >= 5, True))
    cases.append(_case("json_payload_counts_round_total",
                       payload["counts"]["round_total"], 2))
    cases.append(_case("json_payload_has_spec", payload["spec"]["step"],
                       STEP_NUM))
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload(
                           [{"name": "x", "passed": True, "actual": 1,
                             "expected": 1}])["passed"], 1))
    verification_payload = render_verification_payload(bundle, [], {})
    cases.append(_case("verification_payload_requires_human",
                       verification_payload["requires_human"], True))
    cases.append(_case("verification_payload_closure_ratio",
                       verification_payload["closure_ratio"], 1.0))
    return cases


# ---------------------------------------------------------------------------
# 17. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 099 mock_defense：两次模拟答辩的计时复算与补答闭环")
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


STEP_CLASS = Step099


if __name__ == "__main__":
    _sys.exit(main())
