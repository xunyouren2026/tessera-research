# -*- coding: utf-8 -*-
"""步骤 095/100 · response_letter_final：导师审阅后的回复信语气与论证终检。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=95 记录，本模块不另写一套）：
    职责  : 导师审阅回复信语气与论证
    输入  : 093（回复信 v1）/ 094（补充实验记录）
    输出  : 回复信终稿
    产物  : outputs/095_response_final.md
    验收  : 语气专业不对抗；每条论证有出处；承诺事项全部闭环
    关联  : researchkit writing.response（G5）

本模块把「终稿审阅」转成**四道可复算的终检**加一条承诺闭环，全部由录入材料、
上游产物与导师审阅记录推出：

    1. **语气终检**（``scan_tone`` / ``compute_tone_profile`` /
       ``tone_dispersion``）：对抗性/情绪化词表扫描必须**零命中**，命中即判
       不合格；同时按「礼貌 / 理由 / 让步 / 局限 / 无指责」五要素复算每条
       回应的语气得分，并计算语气得分的**离散度**（样本标准差、变异系数、
       极差、四分位距），离散度过大即判语气前后不一致。
    2. **论证出处终检**（``check_provenance``）：每条**论证条目**必须引用
       已登记的出处（证据编号 / 文献键），未引用即判「论证缺据」；引用了
       未登记的出处同样判不合格（悬空引用）。正文中出现的方括号引用标记
       也必须能在出处库中逐个登记。
    3. **承诺闭环**（``build_closure``）：093 承诺清单中的每一条承诺都必须在
       094 找到对应的补充实验执行记录；执行**成功 / 失败 / 未完成**同样算作
       「有记录」（状态分别记为 ``closed_success`` / ``closed_with_failure``
       / ``closed_with_incomplete``）；一条记录都没有的承诺判为
       ``open_no_record`` 并列为阻断问题，绝不静默丢弃。承诺闭环率必须为
       100%。
    4. **导师审阅意见逐条闭环**（``build_review_closure``）：每条导师审阅
       记录的结论必须是「通过」或「已按要求修订」，其余（需再修改 / 待定）
       判为未闭环并列为阻断问题；审阅记录必须能对应到回复信中真实存在的
       条目，否则判为悬空审阅。

产出的终稿正文**逐字来自研究者录入的条目**：本程序只做终检、登记与呈现，
不改写、不代写任何学术内容，也不替导师做审阅结论。

程序不做、也绝不伪装做的事：
    * 不代替导师做审阅结论：审阅结论、语气评分、修改要求均由导师录入，
      程序只核验其闭环状态；
    * 不代写论证：论证正文来自录入材料，程序只检查它是否带出处；
    * 不掩盖失败：补充实验执行失败或未完成的承诺同样登记、同样计入闭环，
      失败只额外标注状态，不被过滤；
    * 不伪造上游：093 / 094 产物缺失时如实记为不可用，绝不据此推断内容；
    * 不在正文写死任何方向名、文献题名、p 值、样本量或研究结论；
    * 不把合成自检材料当研究证据：自检产物携带 SYNTHETIC 血缘标记。

模块自包含：除 research_agent 框架外仅依赖标准库，可独立单跑：

    python 095_response_letter_final/s095_response_letter_final.py --self-test
    python 095_response_letter_final/s095_response_letter_final.py --selftest
    python -m research_agent run 095 --selftest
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
from pathlib import Path as _Path
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（095_response_letter_final/），不是
# Python 包。加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent。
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

STEP_NUM = 95
SLUG = "response_letter_final"

# 主产物名严格取自规格（文件型产物：outputs/095_response_final.md）。
ARTIFACT_MD = spec_of(STEP_NUM).artifact_rel          # 095_response_final.md
ARTIFACT_JSON = "095_response_final.json"
ARTIFACT_AUDIT_CSV = "095_final_audit.csv"
ARTIFACT_CLOSURE_CSV = "095_commitment_closure.csv"
ARTIFACT_REVIEW_CSV = "095_review_closure.csv"
ARTIFACT_LEDGER = "095_ledger.jsonl"
ARTIFACT_SELFTEST = "095_self_test.json"
ARTIFACT_VERIFICATION = "095_verification.json"

INPUT_NAME = "095_input"

# 上游（可选）：093 回复信 v1、094 补充实验记录。
UPSTREAM_LETTER_V1 = 93
UPSTREAM_SUPPLEMENTARY = 94

# ---- 终检一：语气 ----
# 对抗性 / 情绪化词表（双语）。命中即判语气不合格：零命中是硬性口径。
# (措辞, 严重度, 类别)。类别用于在产物中分组展示，不含任何学术内容。
TONE_ADVERSARIAL_TERMS: tuple[tuple[str, str, str], ...] = (
    ("你错了", "high", "direct-accusation"),
    ("你完全错了", "high", "direct-accusation"),
    ("明显错误", "high", "direct-accusation"),
    ("纯属捏造", "high", "fabrication-charge"),
    ("都是你们的错", "high", "blame-shift"),
    ("胡说", "high", "dismissive"),
    ("荒谬", "high", "dismissive"),
    ("荒谬绝伦", "high", "dismissive"),
    ("不可理喻", "high", "dismissive"),
    ("外行", "high", "dismissive"),
    ("幼稚", "medium", "dismissive"),
    ("无需解释", "medium", "dismissive"),
    ("不用解释", "medium", "dismissive"),
    ("恕难接受", "medium", "dismissive"),
    ("我们拒绝", "high", "imperative-refusal"),
    ("恕不接受", "medium", "imperative-refusal"),
    ("令人失望", "medium", "emotional"),
    ("极其失望", "medium", "emotional"),
    ("非常生气", "medium", "emotional"),
    ("obviously wrong", "high", "direct-accusation"),
    ("clearly wrong", "high", "direct-accusation"),
    ("you are wrong", "high", "direct-accusation"),
    ("you're wrong", "high", "direct-accusation"),
    ("you are mistaken", "medium", "direct-accusation"),
    ("nonsense", "high", "dismissive"),
    ("ridiculous", "high", "dismissive"),
    ("absurd", "high", "dismissive"),
    ("misguided", "medium", "dismissive"),
    ("fabricated", "high", "fabrication-charge"),
    ("completely baseless", "medium", "fabrication-charge"),
    ("no need to explain", "medium", "dismissive"),
    ("we refuse to explain", "high", "imperative-refusal"),
    ("we refuse", "high", "imperative-refusal"),
    ("unacceptable", "medium", "emotional"),
    ("outrageous", "medium", "emotional"),
    ("appalling", "medium", "emotional"),
)

TONE_SEVERITY_LABELS: dict[str, str] = {
    "high": "严重",
    "medium": "中等",
}

# ---- 语气五要素的标记词（用于复算语气得分） ----
COURTESY_MARKERS: tuple[str, ...] = (
    "感谢", "谢谢", "我们理解", "我们尊重", "我们注意到",
    "we thank", "we appreciate", "we are grateful", "we understand",
    "we respect",
)

REASON_MARKERS: tuple[str, ...] = (
    "根据", "依据", "因为", "由于", "基于", "参考", "按照",
    "according to", "based on", "because", "as shown", "shown in",
)

CONCESSION_MARKERS: tuple[str, ...] = (
    "我们同意", "我们接受", "我们采纳", "我们承认", "我们已按要求",
    "已按要求修订", "已采纳", "部分接受", "已按建议",
    "we agree", "we accept", "we acknowledge", "we have adopted",
)

LIMITATION_MARKERS: tuple[str, ...] = (
    "局限", "限制", "谨慎", "边界", "适用范围", "条件覆盖",
    "limitation", "caution", "caveat", "scope",
)

# 第二人称指责 / 推责标记：命中即扣分（语气要素「无指责」不成立）。
BLAME_MARKERS: tuple[str, ...] = (
    "你们", "你必须", "你应该", "你的责任", "完全是你们",
    "you must", "you should", "your fault", "you are responsible",
)

# 论证性语句标记：命中即视为「论证条目」，论证条目必须带出处。
ARGUMENT_MARKERS: tuple[str, ...] = (
    "依据", "证据", "文献", "因为", "由于", "基于", "数据表明",
    "according to", "based on", "because", "evidence",
)

# 语气要素权重（合计 100）。
TONE_WEIGHT_COURTESY = 25
TONE_WEIGHT_REASON = 20
TONE_WEIGHT_CONCESSION = 20
TONE_WEIGHT_LIMITATION = 15
TONE_WEIGHT_NO_BLAME = 20
TONE_WEIGHT_MAX = (TONE_WEIGHT_COURTESY + TONE_WEIGHT_REASON
                   + TONE_WEIGHT_CONCESSION + TONE_WEIGHT_LIMITATION
                   + TONE_WEIGHT_NO_BLAME)
TONE_PENALTY_ADVERSARIAL = 25
TONE_PENALTY_BLAME = 30

# ---- 条目类别 ----
ENTRY_ARGUMENT = "argument"
ENTRY_ACTION = "action"
ENTRY_ACKNOWLEDGEMENT = "acknowledgement"

ENTRY_ORDER: tuple[str, ...] = (
    ENTRY_ARGUMENT,
    ENTRY_ACTION,
    ENTRY_ACKNOWLEDGEMENT,
)

ENTRY_LABELS: dict[str, str] = {
    ENTRY_ARGUMENT: "论证",
    ENTRY_ACTION: "修改行动",
    ENTRY_ACKNOWLEDGEMENT: "确认致谢",
}

ENTRY_ALIASES: dict[str, str] = {
    "argument": ENTRY_ARGUMENT,
    "论证": ENTRY_ARGUMENT,
    "argumentative": ENTRY_ARGUMENT,
    "action": ENTRY_ACTION,
    "行动": ENTRY_ACTION,
    "修改": ENTRY_ACTION,
    "change": ENTRY_ACTION,
    "acknowledgement": ENTRY_ACKNOWLEDGEMENT,
    "acknowledgment": ENTRY_ACKNOWLEDGEMENT,
    "致谢": ENTRY_ACKNOWLEDGEMENT,
    "确认": ENTRY_ACKNOWLEDGEMENT,
    "thanks": ENTRY_ACKNOWLEDGEMENT,
}

# ---- 承诺闭环状态 ----
CLOSURE_SUCCESS = "closed_success"
CLOSURE_WITH_FAILURE = "closed_with_failure"
CLOSURE_WITH_INCOMPLETE = "closed_with_incomplete"
CLOSURE_OPEN = "open_no_record"

CLOSURE_ORDER: tuple[str, ...] = (
    CLOSURE_SUCCESS,
    CLOSURE_WITH_FAILURE,
    CLOSURE_WITH_INCOMPLETE,
    CLOSURE_OPEN,
)

CLOSURE_LABELS: dict[str, str] = {
    CLOSURE_SUCCESS: "已闭环（执行成功）",
    CLOSURE_WITH_FAILURE: "已闭环（存在失败执行，已如实登记）",
    CLOSURE_WITH_INCOMPLETE: "已闭环（存在未完成执行，已如实登记）",
    CLOSURE_OPEN: "未闭环（没有任何执行记录）",
}

# ---- 补充实验执行状态（与 094 的登记口径一致） ----
EXEC_SUCCESS = "success"
EXEC_FAILED = "failed"
EXEC_INCOMPLETE = "incomplete"

EXEC_STATUS_ORDER: tuple[str, ...] = (
    EXEC_SUCCESS,
    EXEC_FAILED,
    EXEC_INCOMPLETE,
)

EXEC_STATUS_LABELS: dict[str, str] = {
    EXEC_SUCCESS: "执行成功",
    EXEC_FAILED: "执行失败",
    EXEC_INCOMPLETE: "未完成",
}

EXEC_STATUS_ALIASES: dict[str, str] = {
    "success": EXEC_SUCCESS,
    "succeeded": EXEC_SUCCESS,
    "ok": EXEC_SUCCESS,
    "done": EXEC_SUCCESS,
    "completed": EXEC_SUCCESS,
    "成功": EXEC_SUCCESS,
    "failed": EXEC_FAILED,
    "failure": EXEC_FAILED,
    "error": EXEC_FAILED,
    "失败": EXEC_FAILED,
    "incomplete": EXEC_INCOMPLETE,
    "partial": EXEC_INCOMPLETE,
    "unfinished": EXEC_INCOMPLETE,
    "未完成": EXEC_INCOMPLETE,
    "部分完成": EXEC_INCOMPLETE,
}

# ---- 导师审阅结论 ----
REVIEW_PASS = "pass"
REVIEW_REVISED = "revised_as_required"
REVIEW_NEEDS_REVISION = "needs_revision"
REVIEW_PENDING = "pending"

REVIEW_VERDICT_ORDER: tuple[str, ...] = (
    REVIEW_PASS,
    REVIEW_REVISED,
    REVIEW_NEEDS_REVISION,
    REVIEW_PENDING,
)

REVIEW_VERDICT_LABELS: dict[str, str] = {
    REVIEW_PASS: "通过",
    REVIEW_REVISED: "已按要求修订",
    REVIEW_NEEDS_REVISION: "需再修改",
    REVIEW_PENDING: "待定",
}

REVIEW_VERDICT_ALIASES: dict[str, str] = {
    "pass": REVIEW_PASS,
    "passed": REVIEW_PASS,
    "approve": REVIEW_PASS,
    "approved": REVIEW_PASS,
    "通过": REVIEW_PASS,
    "同意": REVIEW_PASS,
    "revised": REVIEW_REVISED,
    "revisedasrequired": REVIEW_REVISED,
    "已按要求修订": REVIEW_REVISED,
    "按要求修订": REVIEW_REVISED,
    "已修订": REVIEW_REVISED,
    "needsrevision": REVIEW_NEEDS_REVISION,
    "rejected": REVIEW_NEEDS_REVISION,
    "需再修改": REVIEW_NEEDS_REVISION,
    "未通过": REVIEW_NEEDS_REVISION,
    "待修改": REVIEW_NEEDS_REVISION,
    "pending": REVIEW_PENDING,
    "待定": REVIEW_PENDING,
    "待审": REVIEW_PENDING,
}

# 审阅结论判定为「已闭环」的两种取值。
REVIEW_CLOSED_VERDICTS: frozenset[str] = frozenset(
    {REVIEW_PASS, REVIEW_REVISED})

# ---- 问题代码（机器可读；渲染、汇总、验收都按代码核对） ----
CODE_TONE_ADVERSARIAL = "TONE_ADVERSARIAL_TERM_HIT"
CODE_TONE_SCORE_LOW = "TONE_SCORE_BELOW_FLOOR"
CODE_TONE_DISPERSION_HIGH = "TONE_SCORE_DISPERSION_TOO_HIGH"
CODE_TONE_COURTESY_LOW = "TONE_COURTESY_COVERAGE_LOW"
CODE_ARGUMENT_NO_SOURCE = "ARGUMENT_WITHOUT_REGISTERED_SOURCE"
CODE_ARGUMENT_UNKNOWN_SOURCE = "ARGUMENT_CITES_UNREGISTERED_SOURCE"
CODE_DANGLING_BRACKET_CITATION = "TEXT_CITES_UNREGISTERED_SOURCE"
CODE_COMMITMENT_OPEN = "COMMITMENT_WITHOUT_EXECUTION_RECORD"
CODE_RECORD_UNKNOWN_COMMITMENT = "EXECUTION_REFERENCES_UNKNOWN_COMMITMENT"
CODE_RECORD_WITHOUT_COMMITMENT = "EXECUTION_WITHOUT_COMMITMENT"
CODE_REVIEW_NOT_CLOSED = "SUPERVISOR_REVIEW_NOT_CLOSED"
CODE_REVIEW_WITHOUT_ENTRY = "SUPERVISOR_REVIEW_WITHOUT_LETTER_ENTRY"
CODE_REVIEW_TONE_MISMATCH = "SUPERVISOR_TONE_SCORE_MISMATCH"
CODE_SOURCE_KIND_CONCENTRATION = "ARGUMENT_SOURCE_KIND_CONCENTRATED"

SEVERITY_BLOCKING = "blocking"
SEVERITY_WARNING = "warning"
SEVERITY_ORDER: dict[str, int] = {SEVERITY_BLOCKING: 0, SEVERITY_WARNING: 1}

_BLOCKING_CODES: frozenset[str] = frozenset({
    CODE_TONE_ADVERSARIAL,
    CODE_TONE_SCORE_LOW,
    CODE_TONE_DISPERSION_HIGH,
    CODE_TONE_COURTESY_LOW,
    CODE_ARGUMENT_NO_SOURCE,
    CODE_ARGUMENT_UNKNOWN_SOURCE,
    CODE_DANGLING_BRACKET_CITATION,
    CODE_COMMITMENT_OPEN,
    CODE_RECORD_UNKNOWN_COMMITMENT,
    CODE_REVIEW_NOT_CLOSED,
    CODE_REVIEW_WITHOUT_ENTRY,
})

_WARNING_CODES: frozenset[str] = frozenset({
    CODE_RECORD_WITHOUT_COMMITMENT,
    CODE_REVIEW_TONE_MISMATCH,
    CODE_SOURCE_KIND_CONCENTRATION,
})

# ---- 方法学阈值（可被 ctx.config_value 覆盖） ----
MIN_TONE_SCORE = 60                  # 单条回应的语气得分下限
MAX_TONE_DISPERSION = 12.0           # 语气得分离散度上限（样本标准差）
MIN_COURTESY_RATIO = 0.8             # 含礼貌要素的条目占比下限
MIN_ARGUMENT_SOURCE_RATIO = 1.0      # 论证条目带已登记出处的比例下限
MIN_COMMITMENT_CLOSURE_RATIO = 1.0   # 承诺闭环率下限（验收要求 100%）
MIN_REVIEW_CLOSURE_RATIO = 1.0       # 导师审阅意见闭环率下限
SOURCE_CHI2_ALPHA = 0.05             # 出处类型分布的卡方检验显著性水平
REVIEW_TONE_TOLERANCE = 30.0         # 导师语气评分与复算得分的允许偏差

THRESHOLD_KEYS: tuple[str, ...] = (
    "min_tone_score",
    "max_tone_score_dispersion",
    "min_courtesy_ratio",
    "min_argument_source_ratio",
    "min_commitment_closure_ratio",
    "min_review_closure_ratio",
    "source_chi2_alpha",
    "review_tone_tolerance",
)

CONFIG_KEYS: dict[str, str] = {
    "min_tone_score": "response_final_min_tone_score",
    "max_tone_score_dispersion": "response_final_max_tone_score_dispersion",
    "min_courtesy_ratio": "response_final_min_courtesy_ratio",
    "min_argument_source_ratio": "response_final_min_argument_source_ratio",
    "min_commitment_closure_ratio":
        "response_final_min_commitment_closure_ratio",
    "min_review_closure_ratio": "response_final_min_review_closure_ratio",
    "source_chi2_alpha": "response_final_source_chi2_alpha",
    "review_tone_tolerance": "response_final_review_tone_tolerance",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "min_tone_score": MIN_TONE_SCORE,
    "max_tone_score_dispersion": MAX_TONE_DISPERSION,
    "min_courtesy_ratio": MIN_COURTESY_RATIO,
    "min_argument_source_ratio": MIN_ARGUMENT_SOURCE_RATIO,
    "min_commitment_closure_ratio": MIN_COMMITMENT_CLOSURE_RATIO,
    "min_review_closure_ratio": MIN_REVIEW_CLOSURE_RATIO,
    "source_chi2_alpha": SOURCE_CHI2_ALPHA,
    "review_tone_tolerance": REVIEW_TONE_TOLERANCE,
}

# ---- 台账哈希链参与字段 ----
LEDGER_FIELDS: tuple[str, ...] = (
    "seq",
    "entry_id",
    "comment_id",
    "kind",
    "tone_score",
    "source_digest",
    "record_sha256",
    "prev_hash",
    "entry_hash",
)

# ---- 终检报告 CSV 表头 ----
AUDIT_CSV_FIELDS: tuple[str, ...] = (
    "entry_id",
    "comment_id",
    "reviewer_id",
    "kind",
    "kind_label",
    "is_argument_entry",
    "char_count",
    "courtesy",
    "reason",
    "concession",
    "limitation",
    "blame_free",
    "tone_score",
    "adversarial_hit_total",
    "adversarial_terms",
    "citation_total",
    "registered_citations",
    "unregistered_citations",
    "source_ok",
    "provenance_ok",
    "review_verdict",
    "review_verdict_label",
    "review_closed",
    "issue_codes",
)

# ---- 承诺闭环表 CSV 表头 ----
CLOSURE_CSV_FIELDS: tuple[str, ...] = (
    "commitment_id",
    "comment_id",
    "requested_experiment",
    "protocol_ref",
    "linked_record_ids",
    "record_total",
    "success_total",
    "failed_total",
    "incomplete_total",
    "closure_state",
    "closure_label",
    "issue_codes",
)

# ---- 审阅闭环表 CSV 表头 ----
REVIEW_CSV_FIELDS: tuple[str, ...] = (
    "review_id",
    "comment_id",
    "verdict",
    "verdict_label",
    "closed",
    "requirement",
    "tone_score",
    "recomputed_tone_score",
    "tone_score_delta",
    "issue_codes",
)

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

# 产物中必须出现的机器可检索标记（ASCII，便于 grep）。
TONE_TAG = (
    "TONE-AUDIT: ADVERSARIAL AND EMOTIONAL TERMS MUST NOT APPEAR; "
    "ZERO HITS IS A HARD REQUIREMENT"
)
PROVENANCE_TAG = (
    "PROVENANCE: EVERY ARGUMENT ENTRY MUST CITE A REGISTERED SOURCE"
)
CLOSURE_TAG = (
    "COMMITMENT-CLOSURE: EVERY COMMITMENT MUST HAVE AN EXECUTION RECORD OR "
    "BE FLAGGED AS OPEN"
)
REVIEW_TAG = (
    "REVIEW-CLOSURE: EVERY SUPERVISOR REVIEW MUST BE PASSED OR REVISED"
)
UPSTREAM_AVAILABILITY_TAG = (
    "UPSTREAM-AVAILABILITY-RECORDED: MISSING UPSTREAM IS REPORTED AS "
    "UNAVAILABLE, NEVER SUBSTITUTED"
)
NO_FABRICATION_TAG = (
    "NO-FABRICATION: LETTER TEXT IS VERBATIM FROM THE ENTERED ENTRIES; "
    "THIS PROGRAM DOES NOT WRITE ACADEMIC CONTENT"
)

WHITESPACE_RE = re.compile(r"\s+")
TOKEN_RE = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]")
CJK_RE = re.compile(r"[\u3400-\u9fff]")
NUMBER_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
ISO_HINT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")
BRACKET_CITATION_RE = re.compile(r"\[([A-Za-z0-9_\-.:]{1,48})\]")
SENTENCE_SPLIT_RE = re.compile(r"[。！？!?；;\n]+")
CLAUSE_SPLIT_RE = re.compile(r"[，,、]+")

# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「研究材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class ResponseSchemaError(ValueError):
    """095 输入材料的字段、类型或结构不符合 schema。"""


class LetterEntryError(ValueError):
    """回复信条目不可用（编号缺失/重复、类别非法、正文为空等）。"""


class CommitmentIdentityError(ValueError):
    """承诺编号缺失或重复，或执行记录引用了不存在的承诺。"""


class SourceRegistryError(ValueError):
    """出处库结构不可用（编号缺失/重复、类型非法等）。"""


class SupervisorReviewError(ValueError):
    """导师审阅记录不可用（结论无法归一、语气评分缺失等）。"""


class ResponseConsistencyError(RuntimeError):
    """判定在两遍独立计算之间不一致，属于程序错误。"""


# ---------------------------------------------------------------------------
# 2. 标量解析小工具（JSON 值 -> 受控 Python 值，绝不静默兜底）
# ---------------------------------------------------------------------------


def _as_text(value: Any) -> str:
    """把任意标量收敛为字符串；None 与布尔有专门处理。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _as_bool(value: Any, *, default: bool = False) -> bool:
    """宽松布尔解析：只接受明确的真/假书写，其余回落到默认值。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().casefold()
        if text in ("1", "true", "yes", "y", "on", "是"):
            return True
        if text in ("0", "false", "no", "n", "off", "否"):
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
    if not NUMBER_RE.match(text):
        return default
    try:
        return float(text)
    except ValueError:
        return default


def _is_number(value: Any) -> bool:
    """判断是否为可用的数值（含数字串），布尔不算数值。"""
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    return bool(NUMBER_RE.match(_as_text(value).strip()))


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
        parts = re.split(r"[;；,，]", value)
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


def _round(value: float, digits: int = 6) -> float:
    """统一保留位数，避免浮点尾差影响复算比对。"""
    return round(float(value) + 0.0, digits)


def _safe_ratio(numerator: float, denominator: float) -> float:
    """真实比值；分母为 0 时返回 0.0，不臆造 1.0。"""
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _relative_to_root(path: _Path) -> str:
    """把绝对路径折成相对项目根的展示路径。"""
    try:
        return str(_Path(path).resolve().relative_to(PROJECT_ROOT)) \
            .replace("\\", "/")
    except (ValueError, OSError):
        return str(path).replace("\\", "/")


def _sorted_unique(values: Iterable[str]) -> list[str]:
    """去重并排序（用于编号集合的可复算比较）。"""
    return sorted({str(item) for item in values if str(item).strip()})


# ---------------------------------------------------------------------------
# 3. 文本规范化、分句与相似度内核
# ---------------------------------------------------------------------------


def normalize_space(value: Any) -> str:
    """折叠连续空白（含换行、制表）为单个空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", _as_text(value)).strip()


def fold_unicode(value: Any) -> str:
    """NFKC 兼容归一化，供措辞扫描与标识符比较使用。"""
    return unicodedata.normalize("NFKC", _as_text(value))


def normalize_key(value: Any) -> str:
    """比较键：NFKC -> casefold -> 只保留字母数字与 CJK 字符。

    用于「编号是否同义」「承诺编号是否同义」这类比较，因此抹掉空格与标点。
    """
    text = fold_unicode(value).casefold()
    return "".join(ch for ch in text if ch.isalnum() or CJK_RE.match(ch))


def tokenize(value: Any) -> list[str]:
    """把文本切成词元（拉丁词 + 单个 CJK 字），保持出现顺序。"""
    return TOKEN_RE.findall(fold_unicode(value).casefold())


def token_set(value: Any) -> set[str]:
    """词元集合（去重）。"""
    return set(tokenize(value))


def token_jaccard(left: Any, right: Any) -> float:
    """词元集合的 Jaccard 相似度；并集为空时定义为 0.0。"""
    set_a, set_b = token_set(left), token_set(right)
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def levenshtein(left: Any, right: Any) -> int:
    """经典编辑距离（滚动 DP 矩阵），用于近名条目的配对提示。"""
    a, b = _as_text(left), _as_text(right)
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(b) > len(a):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for index, char_a in enumerate(a, 1):
        current = [index]
        for column, char_b in enumerate(b, 1):
            insert_cost = current[column - 1] + 1
            delete_cost = previous[column] + 1
            replace_cost = previous[column - 1] + (0 if char_a == char_b
                                                  else 1)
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
    flags_a = [False] * len(a)
    flags_b = [False] * len(b)
    matches = 0
    for index, char_a in enumerate(a):
        low = max(0, index - window)
        high = min(index + window + 1, len(b))
        for column in range(low, high):
            if flags_b[column] or b[column] != char_a:
                continue
            flags_a[index] = True
            flags_b[column] = True
            matches += 1
            break
    if matches == 0:
        return 0.0
    sequence_a = [a[i] for i in range(len(a)) if flags_a[i]]
    sequence_b = [b[j] for j in range(len(b)) if flags_b[j]]
    transpositions = sum(1 for x, y in zip(sequence_a, sequence_b) if x != y) // 2
    return (
        matches / len(a)
        + matches / len(b)
        + (matches - transpositions) / matches
    ) / 3.0


def jaro_winkler(left: Any, right: Any, *, scale: float = 0.1,
                 max_prefix: int = 4) -> float:
    """Jaro-Winkler 相似度：对公共前缀加权，用于近名条目的配对提示。"""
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


def find_term_positions(text: Any, term: Any) -> list[int]:
    """在文本中找出词表条目的全部出现位置（大小写不敏感、NFKC 归一）。

    返回位置基于归一化后的文本（可能与原文的字符偏移略有差异），
    仅用于摘录定位与计数，不用于学术判断。
    """
    body = fold_unicode(_as_text(text)).casefold()
    needle = fold_unicode(_as_text(term)).casefold()
    if not body or not needle:
        return []
    positions: list[int] = []
    start = 0
    while True:
        found = body.find(needle, start)
        if found < 0:
            break
        positions.append(found)
        start = found + max(1, len(needle))
    return positions


def split_sentences(text: Any) -> list[str]:
    """按句读切句（保留原文字符，不做改写）。"""
    raw = fold_unicode(_as_text(text))
    parts = [part.strip() for part in SENTENCE_SPLIT_RE.split(raw)]
    return [part for part in parts if part]


def split_clauses(sentence: Any) -> list[str]:
    """按逗号类标点切子句。"""
    raw = fold_unicode(_as_text(sentence))
    parts = [part.strip() for part in CLAUSE_SPLIT_RE.split(raw)]
    return [part for part in parts if part]


def text_length(value: Any) -> int:
    """去空白折叠后的字符数（中文按字计）。"""
    return len(normalize_space(value))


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


def flatten_mapping(data: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    """把嵌套映射摊平为「点分路径 -> 标量」。"""
    flat: dict[str, Any] = {}
    for key in sorted(str(item) for item in data.keys()):
        value = data[key]
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, Mapping):
            flat.update(flatten_mapping(value, path))
        else:
            flat[path] = value
    return flat


def extract_bracket_citations(text: Any) -> list[str]:
    """抽出正文中的方括号引用标记（如 [EV-01]），保持出现顺序、去重。"""
    found: list[str] = []
    for match in BRACKET_CITATION_RE.finditer(fold_unicode(_as_text(text))):
        token = match.group(1).strip()
        if token and token not in found:
            found.append(token)
    return found


# ---------------------------------------------------------------------------
# 4. 数值内核：集中趋势、离散度、分布函数与区间估计
# ---------------------------------------------------------------------------


def mean(values: Sequence[float]) -> float:
    """算术平均；空序列抛 ValueError（不返回 0 以免伪装成有效均值）。"""
    if not values:
        raise ValueError("mean() 需要至少一个数据点")
    return sum(float(item) for item in values) / len(values)


def sample_variance(values: Sequence[float]) -> float:
    """样本方差（分母 n-1）；少于 2 个点抛 ValueError。"""
    if len(values) < 2:
        raise ValueError("sample_variance() 需要至少两个数据点")
    average = mean(values)
    total = sum((float(item) - average) ** 2 for item in values)
    return total / (len(values) - 1)


def sample_stdev(values: Sequence[float]) -> float:
    """样本标准差（分母 n-1）；少于 2 个点抛 ValueError。"""
    return math.sqrt(sample_variance(values))


def standard_error(values: Sequence[float]) -> float:
    """均值标准误 s / sqrt(n)；少于 2 个点抛 ValueError。"""
    if len(values) < 2:
        raise ValueError("standard_error() 需要至少两个数据点")
    return sample_stdev(values) / math.sqrt(len(values))


def median(values: Sequence[float]) -> float:
    """中位数（偶数个点取中间两点的均值）；空序列抛 ValueError。"""
    if not values:
        raise ValueError("median() 需要至少一个数据点")
    ordered = sorted(float(item) for item in values)
    middle = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def quantile_linear(values: Sequence[float], probability: float) -> float:
    """线性插值分位数（R-7 型）；概率须落在 [0, 1]。"""
    if not values:
        raise ValueError("quantile_linear() 需要至少一个数据点")
    if not 0.0 <= probability <= 1.0:
        raise ValueError("quantile_linear() 的概率必须落在 [0, 1]")
    ordered = sorted(float(item) for item in values)
    if len(ordered) == 1:
        return ordered[0]
    position = probability * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[int(position)]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def interquartile_range(values: Sequence[float]) -> float:
    """四分位距 Q3 - Q1；少于 2 个点时返回 0.0。"""
    if len(values) < 2:
        return 0.0
    return quantile_linear(values, 0.75) - quantile_linear(values, 0.25)


def coefficient_of_variation(values: Sequence[float]) -> float:
    """变异系数 = 样本标准差 / 均值；均值接近 0 或点数不足时返回 0.0。"""
    if len(values) < 2:
        return 0.0
    average = mean(values)
    if abs(average) < 1e-12:
        return 0.0
    return sample_stdev(values) / abs(average)


def normal_cdf(value: float) -> float:
    """标准正态累积分布（误差函数闭式）。"""
    return 0.5 * (1.0 + math.erf(float(value) / math.sqrt(2.0)))


def _betacf(a: float, b: float, x: float) -> float:
    """不完全贝塔函数的连分数（Lentz 算法，供正则化不完全贝塔调用）。"""
    max_iterations = 300
    epsilon = 3.0e-16
    floor_value = 1.0e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < floor_value:
        d = floor_value
    d = 1.0 / d
    h = d
    for iteration in range(1, max_iterations + 1):
        m2 = 2 * iteration
        numerator = iteration * (b - iteration) * x / ((qam + m2) * (a + m2))
        d = 1.0 + numerator * d
        if abs(d) < floor_value:
            d = floor_value
        c = 1.0 + numerator / c
        if abs(c) < floor_value:
            c = floor_value
        d = 1.0 / d
        h *= d * c
        numerator = -(a + iteration) * (qab + iteration) * x / (
            (a + m2) * (qap + m2))
        d = 1.0 + numerator * d
        if abs(d) < floor_value:
            d = floor_value
        c = 1.0 + numerator / c
        if abs(c) < floor_value:
            c = floor_value
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < epsilon:
            break
    return h


def regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    """正则化不完全贝塔函数 I_x(a, b)（连分数 + 对称性）。"""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                 + a * math.log(x) + b * math.log1p(-x))
    front = math.exp(log_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def student_t_cdf(t_value: float, degrees: int) -> float:
    """Student t 分布的累积概率 P(T <= t)。"""
    if degrees <= 0:
        raise ValueError("student_t_cdf() 的自由度必须为正")
    t_abs = abs(float(t_value))
    x = degrees / (degrees + t_abs * t_abs)
    tail = 0.5 * regularized_incomplete_beta(degrees / 2.0, 0.5, x)
    return 1.0 - tail if t_value > 0 else tail


def t_critical(degrees: int, confidence: float = 0.95) -> float:
    """双侧置信区间用的 t 临界值（二分法求解 CDF = (1 + confidence) / 2）。"""
    if degrees <= 0:
        raise ValueError("t_critical() 的自由度必须为正")
    if not 0.5 < confidence < 1.0:
        raise ValueError("t_critical() 的 confidence 必须落在 (0.5, 1)")
    quantile = 0.5 * (1.0 + confidence)
    low, high = 0.0, 200.0
    for _ in range(200):
        middle = 0.5 * (low + high)
        if student_t_cdf(middle, degrees) < quantile:
            low = middle
        else:
            high = middle
    return 0.5 * (low + high)


def regularized_gamma_p(a: float, x: float) -> float:
    """正则化下不完全伽马函数 P(a, x)（级数展开）。"""
    if x < 0.0 or a <= 0.0:
        raise ValueError("regularized_gamma_p() 需要 a > 0 且 x >= 0")
    if x == 0.0:
        return 0.0
    total = 1.0 / a
    term = total
    denominator = a
    for index in range(1, 400):
        denominator += 1.0
        term *= x / denominator
        total += term
        if abs(term) < abs(total) * 3.0e-16:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def regularized_gamma_q(a: float, x: float) -> float:
    """正则化上不完全伽马函数 Q(a, x)（连分数展开）。"""
    if x < 0.0 or a <= 0.0:
        raise ValueError("regularized_gamma_q() 需要 a > 0 且 x >= 0")
    if x == 0.0:
        return 1.0
    tiny = 1.0e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b if abs(b) > tiny else 1.0 / tiny
    h = d
    for index in range(1, 400):
        an = -index * (index - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3.0e-16:
            break
    return h * math.exp(-x + a * math.log(x) - math.lgamma(a))


def chi2_sf(statistic: float, degrees: int) -> float:
    """卡方分布上尾概率 P(X > statistic)。"""
    if degrees <= 0:
        raise ValueError("chi2_sf() 的自由度必须为正")
    return regularized_gamma_q(degrees / 2.0, float(statistic) / 2.0)


def chi2_uniform_statistic(counts: Sequence[int]) -> tuple[float, int]:
    """卡方拟合优度统计量：把各组计数与均匀期望比较。

    返回 (统计量, 自由度)。组数为 1 时自由度为 0（分布无信息量）。
    """
    total = sum(int(item) for item in counts)
    groups = len(counts)
    if total <= 0 or groups <= 1:
        return (0.0, 0)
    expected = total / groups
    statistic = 0.0
    for count in counts:
        difference = int(count) - expected
        statistic += difference * difference / expected
    return (statistic, groups - 1)


def shannon_entropy(counts: Sequence[int]) -> float:
    """香农熵（以 2 为底，单位 bit）；全零时返回 0.0。"""
    total = sum(int(item) for item in counts)
    if total <= 0:
        return 0.0
    entropy = 0.0
    for count in counts:
        if count <= 0:
            continue
        probability = count / total
        entropy -= probability * math.log(probability, 2)
    return entropy


def wilson_interval(successes: int, total: int,
                    z: float = 1.96) -> tuple[float, float, float]:
    """Wilson 得分区间：返回 (下界, 上界, 中心点)。"""
    if total <= 0:
        return (0.0, 0.0, 0.0)
    proportion = successes / total
    denominator = 1.0 + (z * z) / total
    center = (proportion + (z * z) / (2.0 * total)) / denominator
    spread = (z / denominator) * math.sqrt(
        proportion * (1.0 - proportion) / total
        + (z * z) / (4.0 * total * total))
    return (max(0.0, center - spread), min(1.0, center + spread), center)


# ---------------------------------------------------------------------------
# 5. 数据模型（每个都有显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class SourceRecord:
    """出处库的一条登记记录：出处编号 + 类型 + 定位 + 备注。"""

    source_id: str = ""
    kind: str = ""
    locator: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "kind": self.kind,
            "locator": self.locator,
            "note": self.note,
            "source_key": normalize_key(self.source_id),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SourceRecord":
        data = _as_mapping(payload)
        return cls(
            source_id=normalize_space(data.get("source_id")
                                      or data.get("id")
                                      or data.get("evidence_id")),
            kind=normalize_space(data.get("kind")
                                 or data.get("type")
                                 or data.get("source_kind")),
            locator=normalize_space(data.get("locator")
                                    or data.get("location")
                                    or data.get("ref")),
            note=normalize_space(data.get("note")
                                 or data.get("description")),
        )


@dataclass
class LetterEntry:
    """回复信中的一条回应条目（来自 093 的 v1 条目，经导师审阅后的终稿版）。"""

    entry_id: str = ""
    comment_id: str = ""
    reviewer_id: str = ""
    kind: str = ENTRY_ACTION
    text: str = ""
    citations: list[str] = field(default_factory=list)
    change_location: str = ""
    commitment_ids: list[str] = field(default_factory=list)
    section_title: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "comment_id": self.comment_id,
            "reviewer_id": self.reviewer_id,
            "kind": self.kind,
            "kind_label": ENTRY_LABELS.get(self.kind, "未登记"),
            "text": self.text,
            "text_chars": text_length(self.text),
            "text_sha256": sha256_text(normalize_space(self.text)),
            "citations": list(self.citations),
            "citation_total": len(self.citations),
            "change_location": self.change_location,
            "commitment_ids": list(self.commitment_ids),
            "section_title": self.section_title,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LetterEntry":
        data = _as_mapping(payload)
        raw_kind = normalize_space(data.get("kind") or data.get("type"))
        kind = ENTRY_ALIASES.get(normalize_key(raw_kind), "") \
            if raw_kind else ENTRY_ACTION
        return cls(
            entry_id=normalize_space(data.get("entry_id")
                                     or data.get("id")
                                     or data.get("response_id")),
            comment_id=normalize_space(data.get("comment_id")
                                       or data.get("comment")),
            reviewer_id=normalize_space(data.get("reviewer_id")
                                        or data.get("reviewer")),
            kind=kind,
            text=normalize_space(data.get("text")
                                 or data.get("response_text")
                                 or data.get("body")),
            citations=_as_text_list(data.get("citations")
                                    or data.get("evidence_ids")
                                    or data.get("sources")),
            change_location=normalize_space(data.get("change_location")
                                            or data.get("location")),
            commitment_ids=_as_text_list(data.get("commitment_ids")
                                         or data.get("commitment_id")),
            section_title=normalize_space(data.get("section_title")
                                          or data.get("title")),
        )


@dataclass
class CommitmentItem:
    """093 承诺清单中的一条承诺。"""

    commitment_id: str = ""
    comment_id: str = ""
    statement: str = ""
    requested_experiment: str = ""
    protocol_ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "commitment_id": self.commitment_id,
            "comment_id": self.comment_id,
            "statement": self.statement,
            "statement_chars": text_length(self.statement),
            "statement_sha256": sha256_text(normalize_space(self.statement)),
            "requested_experiment": self.requested_experiment,
            "protocol_ref": self.protocol_ref,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CommitmentItem":
        data = _as_mapping(payload)
        return cls(
            commitment_id=normalize_space(data.get("commitment_id")
                                          or data.get("id")),
            comment_id=normalize_space(data.get("comment_id")
                                       or data.get("comment")),
            statement=normalize_space(data.get("statement")
                                      or data.get("content")
                                      or data.get("commitment")),
            requested_experiment=normalize_space(
                data.get("requested_experiment")
                or data.get("experiment")
                or data.get("planned_experiment")),
            protocol_ref=normalize_space(data.get("protocol_ref")
                                         or data.get("protocol")),
        )


@dataclass
class SupplementaryRecord:
    """094 的一条补充实验执行记录（用于核对承诺闭环）。"""

    record_id: str = ""
    commitment_ids: list[str] = field(default_factory=list)
    experiment_name: str = ""
    status: str = EXEC_SUCCESS
    summary: str = ""
    protocol_ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "commitment_ids": list(self.commitment_ids),
            "experiment_name": self.experiment_name,
            "status": self.status,
            "status_label": EXEC_STATUS_LABELS.get(self.status, "未登记"),
            "summary": self.summary,
            "summary_chars": text_length(self.summary),
            "protocol_ref": self.protocol_ref,
            "record_sha256": sha256_obj({
                "record_id": self.record_id,
                "commitment_ids": sorted(self.commitment_ids),
                "experiment_name": self.experiment_name,
                "status": self.status,
                "summary": normalize_space(self.summary),
            }),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SupplementaryRecord":
        data = _as_mapping(payload)
        raw_status = normalize_space(data.get("status")
                                     or data.get("state"))
        status = EXEC_STATUS_ALIASES.get(normalize_key(raw_status), "") \
            if raw_status else ""
        return cls(
            record_id=normalize_space(data.get("record_id")
                                      or data.get("id")
                                      or data.get("execution_id")),
            commitment_ids=_as_text_list(data.get("commitment_ids")
                                         or data.get("commitment_id")),
            experiment_name=normalize_space(data.get("experiment_name")
                                            or data.get("experiment")
                                            or data.get("name")),
            status=status,
            summary=normalize_space(data.get("summary")
                                    or data.get("note")
                                    or data.get("failure_reason")),
            protocol_ref=normalize_space(data.get("protocol_ref")
                                         or data.get("protocol")),
        )


@dataclass
class SupervisorReview:
    """一条导师审阅记录：意见 id、审阅结论、修改要求、语气评分。"""

    review_id: str = ""
    comment_id: str = ""
    verdict: str = ""
    requirement: str = ""
    tone_score: float = 0.0
    reviewed_at: str = ""
    reviewer: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "review_id": self.review_id,
            "comment_id": self.comment_id,
            "verdict": self.verdict,
            "verdict_label": REVIEW_VERDICT_LABELS.get(self.verdict,
                                                       "未登记"),
            "requirement": self.requirement,
            "requirement_chars": text_length(self.requirement),
            "tone_score": _round(self.tone_score, 4),
            "reviewed_at": self.reviewed_at,
            "reviewer": self.reviewer,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SupervisorReview":
        data = _as_mapping(payload)
        raw_verdict = normalize_space(data.get("verdict")
                                      or data.get("conclusion")
                                      or data.get("review_conclusion"))
        verdict = REVIEW_VERDICT_ALIASES.get(normalize_key(raw_verdict), "") \
            if raw_verdict else ""
        return cls(
            review_id=normalize_space(data.get("review_id")
                                      or data.get("id")),
            comment_id=normalize_space(data.get("comment_id")
                                       or data.get("comment")
                                       or data.get("opinion_id")),
            verdict=verdict,
            requirement=normalize_space(data.get("requirement")
                                        or data.get("revision_request")
                                        or data.get("modification_request")),
            tone_score=_as_float(data.get("tone_score")
                                 if data.get("tone_score") is not None
                                 else data.get("tone"), 0.0),
            reviewed_at=normalize_space(data.get("reviewed_at")
                                        or data.get("timestamp")),
            reviewer=normalize_space(data.get("reviewer")
                                     or data.get("supervisor")),
        )


@dataclass
class ToneFinding:
    """一次对抗性 / 情绪化措辞命中。"""

    entry_id: str = ""
    term: str = ""
    severity: str = "medium"
    category: str = ""
    position: int = 0
    excerpt: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "term": self.term,
            "severity": self.severity,
            "severity_label": TONE_SEVERITY_LABELS.get(self.severity,
                                                       "未登记"),
            "category": self.category,
            "position": self.position,
            "excerpt": self.excerpt,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ToneFinding":
        data = _as_mapping(payload)
        return cls(
            entry_id=_as_text(data.get("entry_id")),
            term=_as_text(data.get("term")),
            severity=_as_text(data.get("severity")) or "medium",
            category=_as_text(data.get("category")),
            position=_as_int(data.get("position"), 0),
            excerpt=_as_text(data.get("excerpt")),
        )


@dataclass
class ToneProfile:
    """一条回应的语气画像：五要素命中 + 复算得分 + 对抗性命中。"""

    entry_id: str = ""
    comment_id: str = ""
    courtesy: bool = False
    reason: bool = False
    concession: bool = False
    limitation: bool = False
    blame_free: bool = True
    courtesy_hits: list[str] = field(default_factory=list)
    reason_hits: list[str] = field(default_factory=list)
    concession_hits: list[str] = field(default_factory=list)
    limitation_hits: list[str] = field(default_factory=list)
    blame_hits: list[str] = field(default_factory=list)
    adversarial_terms: list[str] = field(default_factory=list)
    tone_score: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "comment_id": self.comment_id,
            "courtesy": self.courtesy,
            "reason": self.reason,
            "concession": self.concession,
            "limitation": self.limitation,
            "blame_free": self.blame_free,
            "courtesy_hits": list(self.courtesy_hits),
            "reason_hits": list(self.reason_hits),
            "concession_hits": list(self.concession_hits),
            "limitation_hits": list(self.limitation_hits),
            "blame_hits": list(self.blame_hits),
            "adversarial_terms": list(self.adversarial_terms),
            "adversarial_hit_total": len(self.adversarial_terms),
            "tone_score": self.tone_score,
            "tone_score_max": TONE_WEIGHT_MAX,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ToneProfile":
        data = _as_mapping(payload)
        return cls(
            entry_id=_as_text(data.get("entry_id")),
            comment_id=_as_text(data.get("comment_id")),
            courtesy=_as_bool(data.get("courtesy")),
            reason=_as_bool(data.get("reason")),
            concession=_as_bool(data.get("concession")),
            limitation=_as_bool(data.get("limitation")),
            blame_free=_as_bool(data.get("blame_free"), default=True),
            courtesy_hits=_as_text_list(data.get("courtesy_hits")),
            reason_hits=_as_text_list(data.get("reason_hits")),
            concession_hits=_as_text_list(data.get("concession_hits")),
            limitation_hits=_as_text_list(data.get("limitation_hits")),
            blame_hits=_as_text_list(data.get("blame_hits")),
            adversarial_terms=_as_text_list(data.get("adversarial_terms")),
            tone_score=_as_int(data.get("tone_score"), 0),
        )


@dataclass
class ProvenanceVerdict:
    """一条论证条目的出处终检结果。"""

    entry_id: str = ""
    comment_id: str = ""
    is_argument_entry: bool = False
    cited: list[str] = field(default_factory=list)
    registered: list[str] = field(default_factory=list)
    unregistered: list[str] = field(default_factory=list)
    bracket_citations: list[str] = field(default_factory=list)
    dangling_bracket_citations: list[str] = field(default_factory=list)
    source_ok: bool = False
    provenance_ok: bool = False
    source_kinds: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "comment_id": self.comment_id,
            "is_argument_entry": self.is_argument_entry,
            "cited": list(self.cited),
            "cited_total": len(self.cited),
            "registered": list(self.registered),
            "registered_total": len(self.registered),
            "unregistered": list(self.unregistered),
            "unregistered_total": len(self.unregistered),
            "bracket_citations": list(self.bracket_citations),
            "dangling_bracket_citations": list(
                self.dangling_bracket_citations),
            "source_ok": self.source_ok,
            "provenance_ok": self.provenance_ok,
            "source_kinds": list(self.source_kinds),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProvenanceVerdict":
        data = _as_mapping(payload)
        return cls(
            entry_id=_as_text(data.get("entry_id")),
            comment_id=_as_text(data.get("comment_id")),
            is_argument_entry=_as_bool(data.get("is_argument_entry")),
            cited=_as_text_list(data.get("cited")),
            registered=_as_text_list(data.get("registered")),
            unregistered=_as_text_list(data.get("unregistered")),
            bracket_citations=_as_text_list(data.get("bracket_citations")),
            dangling_bracket_citations=_as_text_list(
                data.get("dangling_bracket_citations")),
            source_ok=_as_bool(data.get("source_ok")),
            provenance_ok=_as_bool(data.get("provenance_ok")),
            source_kinds=_as_text_list(data.get("source_kinds")),
        )


@dataclass
class ClosureRow:
    """一条承诺的闭环状态：关联到哪些执行记录、其中成功/失败/未完成各几条。"""

    commitment_id: str = ""
    comment_id: str = ""
    requested_experiment: str = ""
    protocol_ref: str = ""
    linked_record_ids: list[str] = field(default_factory=list)
    success_total: int = 0
    failed_total: int = 0
    incomplete_total: int = 0
    closure_state: str = CLOSURE_OPEN
    issue_codes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "commitment_id": self.commitment_id,
            "comment_id": self.comment_id,
            "requested_experiment": self.requested_experiment,
            "protocol_ref": self.protocol_ref,
            "linked_record_ids": list(self.linked_record_ids),
            "linked_record_total": len(self.linked_record_ids),
            "success_total": self.success_total,
            "failed_total": self.failed_total,
            "incomplete_total": self.incomplete_total,
            "closure_state": self.closure_state,
            "closure_label": CLOSURE_LABELS.get(self.closure_state, "未登记"),
            "issue_codes": list(self.issue_codes),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClosureRow":
        data = _as_mapping(payload)
        return cls(
            commitment_id=_as_text(data.get("commitment_id")),
            comment_id=_as_text(data.get("comment_id")),
            requested_experiment=_as_text(data.get("requested_experiment")),
            protocol_ref=_as_text(data.get("protocol_ref")),
            linked_record_ids=_as_text_list(data.get("linked_record_ids")),
            success_total=_as_int(data.get("success_total"), 0),
            failed_total=_as_int(data.get("failed_total"), 0),
            incomplete_total=_as_int(data.get("incomplete_total"), 0),
            closure_state=_as_text(data.get("closure_state")) or CLOSURE_OPEN,
            issue_codes=_as_text_list(data.get("issue_codes")),
        )


@dataclass
class ReviewClosureRow:
    """一条导师审阅意见的闭环状态。"""

    review_id: str = ""
    comment_id: str = ""
    verdict: str = ""
    requirement: str = ""
    tone_score: float = 0.0
    recomputed_tone_score: float = 0.0
    tone_score_delta: float = 0.0
    entry_found: bool = False
    closed: bool = False
    issue_codes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "review_id": self.review_id,
            "comment_id": self.comment_id,
            "verdict": self.verdict,
            "verdict_label": REVIEW_VERDICT_LABELS.get(self.verdict,
                                                       "未登记"),
            "requirement": self.requirement,
            "tone_score": _round(self.tone_score, 4),
            "recomputed_tone_score": _round(self.recomputed_tone_score, 4),
            "tone_score_delta": _round(self.tone_score_delta, 4),
            "entry_found": self.entry_found,
            "closed": self.closed,
            "issue_codes": list(self.issue_codes),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewClosureRow":
        data = _as_mapping(payload)
        return cls(
            review_id=_as_text(data.get("review_id")),
            comment_id=_as_text(data.get("comment_id")),
            verdict=_as_text(data.get("verdict")),
            requirement=_as_text(data.get("requirement")),
            tone_score=_as_float(data.get("tone_score"), 0.0),
            recomputed_tone_score=_as_float(
                data.get("recomputed_tone_score"), 0.0),
            tone_score_delta=_as_float(data.get("tone_score_delta"), 0.0),
            entry_found=_as_bool(data.get("entry_found")),
            closed=_as_bool(data.get("closed")),
            issue_codes=_as_text_list(data.get("issue_codes")),
        )


# ---------------------------------------------------------------------------
# 6. 输入解析：结构不合规立即抛领域异常，不做静默兜底
# ---------------------------------------------------------------------------

_ENTRIES_KEYS = ("entries", "letter_entries", "responses", "回复信条目")
_COMMITMENTS_KEYS = ("commitments", "commitment_list", "承诺清单")
_RECORDS_KEYS = ("supplementary_records", "executions", "补充实验执行记录")
_SOURCES_KEYS = ("sources", "source_registry", "evidence_library", "出处库")
_REVIEWS_KEYS = ("supervisor_reviews", "reviews", "导师审阅记录")


def _pick_key(payload: Mapping[str, Any],
              candidates: Sequence[str]) -> tuple[str, Any]:
    """从多个候选键名中取第一个存在的键；返回 (键名, 值)。"""
    for key in candidates:
        if key in payload:
            return key, payload[key]
    return candidates[0], None


def _check_unique(items: Sequence[Any], attr: str, *, where: str,
                  error_type: type[ValueError] = LetterEntryError) -> None:
    """编号去重（按规范化形式比较），重复即输入不合规。"""
    seen: dict[str, int] = {}
    for index, item in enumerate(items):
        key = normalize_key(getattr(item, attr))
        if not key:
            raise error_type(f"{where} 第 {index + 1} 条 {attr} 为空")
        if key in seen:
            raise error_type(
                f"{where} 的 {attr} 重复：{getattr(item, attr)!r}"
                f"（第 {seen[key] + 1} 条与第 {index + 1} 条）")
        seen[key] = index


def parse_entries(payload: Mapping[str, Any]) -> list[LetterEntry]:
    """解析回复信条目：编号必填且唯一，正文不得为空，类别必须可归一。"""
    key, raw = _pick_key(payload, _ENTRIES_KEYS)
    if raw is None:
        raise ResponseSchemaError(
            f"095 输入缺字段 {key!r}（回复信条目）：没有条目就没有终稿")
    if not isinstance(raw, list):
        raise ResponseSchemaError(f"095 输入的 {key} 必须是列表")
    if not raw:
        raise ResponseSchemaError("095 输入的回复信条目为空：没有条目就没有终稿")
    entries: list[LetterEntry] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ResponseSchemaError(f"{key} 第 {index + 1} 条不是对象")
        entry = LetterEntry.from_dict(item)
        if not entry.entry_id:
            raise LetterEntryError(f"{key} 第 {index + 1} 条缺少 entry_id")
        if not entry.text:
            raise ResponseSchemaError(
                f"回复信条目 {entry.entry_id} 缺少正文，无法做语气与出处终检")
        if not entry.kind:
            raise LetterEntryError(
                f"回复信条目 {entry.entry_id} 的类别无法归一："
                f"原始值 {item.get('kind')!r}")
        if not entry.comment_id:
            raise LetterEntryError(
                f"回复信条目 {entry.entry_id} 缺少 comment_id，无法对应审阅意见")
        entries.append(entry)
    _check_unique(entries, "entry_id", where="回复信条目")
    return entries


def parse_commitments(payload: Mapping[str, Any]) -> list[CommitmentItem]:
    """解析 093 承诺清单：编号必填且唯一，承诺内容不得为空。"""
    key, raw = _pick_key(payload, _COMMITMENTS_KEYS)
    if raw is None:
        raise ResponseSchemaError(
            f"095 输入缺字段 {key!r}（093 承诺清单）：没有承诺清单就无法"
            "核对承诺闭环")
    if not isinstance(raw, list):
        raise ResponseSchemaError(f"095 输入的 {key} 必须是列表")
    if not raw:
        raise ResponseSchemaError("095 输入的承诺清单为空：没有承诺就无从闭环")
    commitments: list[CommitmentItem] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ResponseSchemaError(f"{key} 第 {index + 1} 条不是对象")
        commitment = CommitmentItem.from_dict(item)
        if not commitment.commitment_id:
            raise CommitmentIdentityError(
                f"{key} 第 {index + 1} 条缺少 commitment_id")
        if not commitment.statement:
            raise ResponseSchemaError(
                f"承诺 {commitment.commitment_id} 缺少承诺内容，无法核对闭环")
        commitments.append(commitment)
    _check_unique(commitments, "commitment_id", where="093 承诺清单",
                  error_type=CommitmentIdentityError)
    return commitments


def parse_records(payload: Mapping[str, Any]) -> list[SupplementaryRecord]:
    """解析 094 补充实验执行记录：编号必填且唯一，状态必须可归一。"""
    key, raw = _pick_key(payload, _RECORDS_KEYS)
    if raw is None:
        raise ResponseSchemaError(
            f"095 输入缺字段 {key!r}（094 补充实验执行记录）：没有执行记录"
            "就无法核对承诺闭环")
    if not isinstance(raw, list):
        raise ResponseSchemaError(f"095 输入的 {key} 必须是列表")
    records: list[SupplementaryRecord] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ResponseSchemaError(f"{key} 第 {index + 1} 条不是对象")
        record = SupplementaryRecord.from_dict(item)
        if not record.record_id:
            raise CommitmentIdentityError(
                f"{key} 第 {index + 1} 条缺少 record_id")
        if not record.status:
            raise ResponseSchemaError(
                f"执行记录 {record.record_id} 的状态无法归一："
                f"原始值 {item.get('status')!r}")
        records.append(record)
    _check_unique(records, "record_id", where="094 补充实验执行记录",
                  error_type=CommitmentIdentityError)
    return records


def parse_sources(payload: Mapping[str, Any]) -> list[SourceRecord]:
    """解析出处库：出处编号必填且唯一，类型不得为空。"""
    key, raw = _pick_key(payload, _SOURCES_KEYS)
    if raw is None:
        raise SourceRegistryError(
            f"095 输入缺字段 {key!r}（出处库）：没有出处库就无法判定"
            "论证是否带出处")
    if not isinstance(raw, list):
        raise SourceRegistryError(f"095 输入的 {key} 必须是列表")
    sources: list[SourceRecord] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise SourceRegistryError(f"{key} 第 {index + 1} 条不是对象")
        source = SourceRecord.from_dict(item)
        if not source.source_id:
            raise SourceRegistryError(
                f"{key} 第 {index + 1} 条缺少 source_id")
        if not source.kind:
            raise SourceRegistryError(
                f"出处 {source.source_id} 缺少类型（稿件数据 / 计算脚本 /"
                "外部文献等），无法统计出处分布")
        sources.append(source)
    _check_unique(sources, "source_id", where="出处库",
                  error_type=SourceRegistryError)
    return sources


def parse_reviews(payload: Mapping[str, Any]) -> list[SupervisorReview]:
    """解析导师审阅记录：编号必填且唯一，结论必须可归一，评分必须登记。"""
    key, raw = _pick_key(payload, _REVIEWS_KEYS)
    if raw is None:
        raise SupervisorReviewError(
            f"095 输入缺字段 {key!r}（导师审阅记录）：没有审阅记录就无法"
            "核对审阅意见闭环")
    if not isinstance(raw, list):
        raise SupervisorReviewError(f"095 输入的 {key} 必须是列表")
    if not raw:
        raise SupervisorReviewError("095 输入的导师审阅记录为空：无从闭环")
    reviews: list[SupervisorReview] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise SupervisorReviewError(f"{key} 第 {index + 1} 条不是对象")
        review = SupervisorReview.from_dict(item)
        if not review.review_id:
            raise SupervisorReviewError(
                f"{key} 第 {index + 1} 条缺少 review_id")
        if not review.verdict:
            raise SupervisorReviewError(
                f"审阅记录 {review.review_id} 的结论无法归一："
                f"原始值 {item.get('verdict')!r}")
        if not review.comment_id:
            raise SupervisorReviewError(
                f"审阅记录 {review.review_id} 缺少 comment_id，无法对应意见")
        if not review.requirement:
            raise SupervisorReviewError(
                f"审阅记录 {review.review_id} 缺少修改要求，无法核对是否按要求修订")
        raw_score = item.get("tone_score", item.get("tone"))
        if raw_score is None or not _is_number(raw_score):
            raise SupervisorReviewError(
                f"审阅记录 {review.review_id} 缺少可用的语气评分")
        reviews.append(review)
    _check_unique(reviews, "review_id", where="导师审阅记录",
                  error_type=SupervisorReviewError)
    return reviews


def parse_input(payload: Any) -> dict[str, Any]:
    """把整份输入解析为各部分模型；缺字段立即抛错。"""
    if not isinstance(payload, Mapping):
        raise ResponseSchemaError(
            f"095 输入必须是 JSON 对象，收到 {type(payload).__name__}")
    entries = parse_entries(payload)
    commitments = parse_commitments(payload)
    records = parse_records(payload)
    sources = parse_sources(payload)
    reviews = parse_reviews(payload)
    letter_meta = _as_mapping(payload.get("letter")
                              or payload.get("letter_meta"))
    return {
        "raw": {str(key): value for key, value in payload.items()},
        "synthetic": _as_bool(payload.get("synthetic"), default=False),
        "notice": _as_text(payload.get("notice")).strip(),
        "submission_ref": normalize_space(payload.get("submission_ref")
                                          or payload.get("manuscript_ref")),
        "review_round": normalize_space(payload.get("review_round")
                                        or payload.get("review_id")),
        "venue": normalize_space(payload.get("venue")),
        "letter_meta": {
            "version": normalize_space(letter_meta.get("version")),
            "salutation": normalize_space(letter_meta.get("salutation")),
            "closing": normalize_space(letter_meta.get("closing")),
            "source_label": normalize_space(letter_meta.get("source_label")),
        },
        "entries": entries,
        "commitments": commitments,
        "records": records,
        "sources": sources,
        "reviews": reviews,
    }


# ---------------------------------------------------------------------------
# 7. 核心算法一：语气终检（对抗性词表零命中 + 语气得分离散度）
# ---------------------------------------------------------------------------


def scan_tone(text: Any, entry_id: str = "") -> list[ToneFinding]:
    """扫描文本中的对抗性 / 情绪化措辞；命中即返回 ToneFinding 列表。

    命中即判语气不合格——这是零容忍口径，因此这里不做加权豁免。
    """
    body = _as_text(text)
    if not body.strip():
        return []
    findings: list[ToneFinding] = []
    for term, severity, category in TONE_ADVERSARIAL_TERMS:
        for position in find_term_positions(body, term):
            start = max(0, position - 18)
            findings.append(ToneFinding(
                entry_id=entry_id,
                term=term,
                severity=severity,
                category=category,
                position=position,
                excerpt=normalize_space(
                    body[start:position + len(term) + 18]),
            ))
    findings.sort(key=lambda item: (item.position, item.term))
    return findings


def marker_hits(text: Any, markers: Sequence[str]) -> list[str]:
    """返回文本中命中的标记词（去重、保序）。"""
    hits: list[str] = []
    for marker in markers:
        if find_term_positions(text, marker) and marker not in hits:
            hits.append(marker)
    return hits


def compute_tone_profile(entry: LetterEntry) -> ToneProfile:
    """由条目正文复算语气画像与语气得分（五要素加权 + 扣分项）。

    得分口径：礼貌 25 + 理由 20 + 让步 20 + 局限 15 + 无指责 20 = 100；
    命中对抗性措辞每次扣 25，命中第二人称指责每次扣 30，下限 0。
    """
    body = entry.text
    findings = scan_tone(body, entry.entry_id)
    profile = ToneProfile(entry_id=entry.entry_id,
                          comment_id=entry.comment_id)
    profile.courtesy_hits = marker_hits(body, COURTESY_MARKERS)
    profile.reason_hits = marker_hits(body, REASON_MARKERS)
    profile.concession_hits = marker_hits(body, CONCESSION_MARKERS)
    profile.limitation_hits = marker_hits(body, LIMITATION_MARKERS)
    profile.blame_hits = marker_hits(body, BLAME_MARKERS)
    profile.adversarial_terms = [item.term for item in findings]
    profile.courtesy = bool(profile.courtesy_hits)
    profile.reason = bool(profile.reason_hits)
    profile.concession = bool(profile.concession_hits)
    profile.limitation = bool(profile.limitation_hits)
    profile.blame_free = not profile.blame_hits
    score = 0
    if profile.courtesy:
        score += TONE_WEIGHT_COURTESY
    if profile.reason:
        score += TONE_WEIGHT_REASON
    if profile.concession:
        score += TONE_WEIGHT_CONCESSION
    if profile.limitation:
        score += TONE_WEIGHT_LIMITATION
    if profile.blame_free:
        score += TONE_WEIGHT_NO_BLAME
    score -= len(findings) * TONE_PENALTY_ADVERSARIAL
    score -= len(profile.blame_hits) * TONE_PENALTY_BLAME
    profile.tone_score = max(0, min(TONE_WEIGHT_MAX, score))
    return profile


def is_argument_entry(entry: LetterEntry) -> bool:
    """判定条目是否为「论证条目」：类别为论证，或正文含论证性语句标记。"""
    if entry.kind == ENTRY_ARGUMENT:
        return True
    return bool(marker_hits(entry.text, ARGUMENT_MARKERS))


def tone_dispersion(scores: Sequence[float]) -> dict[str, Any]:
    """语气得分的离散度：均值、样本标准差、变异系数、极差、四分位距。

    得分少于 2 条时无法估计离散度，如实返回 ``available=False``。
    """
    values = [float(item) for item in scores]
    if not values:
        return {
            "available": False,
            "reason": "没有语气得分可供计算离散度",
            "count": 0,
            "mean": 0.0,
            "stdev": 0.0,
            "cv": 0.0,
            "minimum": 0.0,
            "maximum": 0.0,
            "range": 0.0,
            "iqr": 0.0,
        }
    entry: dict[str, Any] = {
        "available": len(values) >= 2,
        "reason": "" if len(values) >= 2 else "语气得分少于 2 条，无法估计离散度",
        "count": len(values),
        "mean": _round(mean(values), 6),
        "stdev": 0.0,
        "cv": 0.0,
        "minimum": _round(min(values), 6),
        "maximum": _round(max(values), 6),
        "range": _round(max(values) - min(values), 6),
        "iqr": _round(interquartile_range(values), 6),
    }
    if len(values) >= 2:
        entry["stdev"] = _round(sample_stdev(values), 6)
        entry["cv"] = _round(coefficient_of_variation(values), 6)
    return entry


# ---------------------------------------------------------------------------
# 8. 核心算法二：论证出处终检（每条论证必须引用已登记出处）
# ---------------------------------------------------------------------------


def check_provenance(entry: LetterEntry,
                     sources: Sequence[SourceRecord]) -> ProvenanceVerdict:
    """核对一条条目的引用出处是否已在出处库登记。

    判定口径：
      1. 论证条目必须至少引用一个已登记出处，否则判「论证缺据」；
      2. 引用了未登记的出处，判「引用了未登记出处」；
      3. 正文中出现的方括号引用标记同样必须已登记，否则判「悬空引用」。

    非论证条目不强制要求出处，但正文里的方括号引用仍然核对。
    """
    registry = {normalize_key(item.source_id): item for item in sources}
    kind_by_key = {normalize_key(item.source_id): item.kind
                   for item in sources}
    verdict = ProvenanceVerdict(entry_id=entry.entry_id,
                                comment_id=entry.comment_id)
    verdict.is_argument_entry = is_argument_entry(entry)
    verdict.cited = list(entry.citations)
    for citation in entry.citations:
        key = normalize_key(citation)
        if key in registry:
            verdict.registered.append(citation)
            verdict.source_kinds.append(kind_by_key.get(key, "未登记"))
        else:
            verdict.unregistered.append(citation)
    verdict.bracket_citations = extract_bracket_citations(entry.text)
    for token in verdict.bracket_citations:
        if normalize_key(token) not in registry:
            verdict.dangling_bracket_citations.append(token)
    # 论证条目必须至少有一个已登记出处；非论证条目不强制要求出处，
    # 但引用了未登记出处或出现悬空引用一律判不合格。
    has_required_source = (bool(verdict.registered)
                           if verdict.is_argument_entry else True)
    verdict.source_ok = has_required_source and not verdict.unregistered
    verdict.provenance_ok = (verdict.source_ok
                             and not verdict.dangling_bracket_citations)
    return verdict


def source_kind_distribution(verdicts: Sequence[ProvenanceVerdict]) \
        -> dict[str, Any]:
    """统计论证条目所引用的出处类型分布（计数、熵、卡方拟合优度）。

    卡方检验的原假设是「各出处类型被均匀引用」；p 值过小说明出处过度集中，
    作为提示级问题登记（不阻断）。
    """
    kinds: list[str] = []
    for verdict in verdicts:
        if not verdict.is_argument_entry:
            continue
        kinds.extend(verdict.source_kinds)
    unique_kinds = _sorted_unique(kinds)
    counts = [kinds.count(kind) for kind in unique_kinds]
    statistic, degrees = chi2_uniform_statistic(counts)
    p_value = chi2_sf(statistic, degrees) if degrees > 0 else 1.0
    return {
        "kinds": unique_kinds,
        "counts": counts,
        "total": len(kinds),
        "entropy_bits": _round(shannon_entropy(counts), 6),
        "chi2_statistic": _round(statistic, 6),
        "chi2_degrees": degrees,
        "chi2_p_value": _round(p_value, 6),
    }


# ---------------------------------------------------------------------------
# 9. 核心算法三：承诺闭环（093 承诺 -> 094 执行记录）
# ---------------------------------------------------------------------------


def link_records_to_commitments(
        commitments: Sequence[CommitmentItem],
        records: Sequence[SupplementaryRecord]) \
        -> tuple[dict[str, list[str]], list[str]]:
    """建立「承诺 -> 执行记录编号」映射，并返回无法关联到承诺的记录编号。

    关联口径：执行记录登记的 ``commitment_ids`` 命中承诺编号即关联；
    未登记承诺编号时，按承诺要求的实验名与执行记录名做**规范化精确匹配**
    兜底关联（避免同一实验因命名写法差异而丢失关联）。

    无论用哪种口径，**没有执行记录的承诺不会被丢弃**——它会在闭环表里
    以 ``open_no_record`` 出现。
    """
    links: dict[str, list[str]] = {item.commitment_id: []
                                   for item in commitments}
    unmatched: list[str] = []
    index = {normalize_key(item.commitment_id): item for item in commitments}
    for record in records:
        matched = False
        for raw_id in record.commitment_ids:
            key = normalize_key(raw_id)
            if key in index:
                links[index[key].commitment_id].append(record.record_id)
                matched = True
        if not matched:
            unmatched.append(record.record_id)
    if unmatched:
        by_name: dict[str, list[CommitmentItem]] = {}
        for commitment in commitments:
            name_key = normalize_key(commitment.requested_experiment)
            if name_key:
                by_name.setdefault(name_key, []).append(commitment)
        for record in records:
            if record.record_id not in unmatched:
                continue
            candidates = by_name.get(normalize_key(record.experiment_name),
                                     [])
            if len(candidates) == 1:
                links[candidates[0].commitment_id].append(record.record_id)
                unmatched.remove(record.record_id)
    return links, unmatched


def build_closure(commitments: Sequence[CommitmentItem],
                  records: Sequence[SupplementaryRecord]) -> list[ClosureRow]:
    """逐条承诺生成闭环状态行（成功 / 失败 / 未完成 / 无记录）。"""
    links, _ = link_records_to_commitments(commitments, records)
    by_id = {item.record_id: item for item in records}
    rows: list[ClosureRow] = []
    for commitment in commitments:
        linked = links.get(commitment.commitment_id, [])
        success_total = sum(1 for record_id in linked
                            if by_id[record_id].status == EXEC_SUCCESS)
        failed_total = sum(1 for record_id in linked
                           if by_id[record_id].status == EXEC_FAILED)
        incomplete_total = sum(1 for record_id in linked
                               if by_id[record_id].status == EXEC_INCOMPLETE)
        codes: list[str] = []
        if not linked:
            state = CLOSURE_OPEN
            codes.append(CODE_COMMITMENT_OPEN)
        elif failed_total:
            state = CLOSURE_WITH_FAILURE
        elif incomplete_total:
            state = CLOSURE_WITH_INCOMPLETE
        else:
            state = CLOSURE_SUCCESS
        rows.append(ClosureRow(
            commitment_id=commitment.commitment_id,
            comment_id=commitment.comment_id,
            requested_experiment=commitment.requested_experiment,
            protocol_ref=commitment.protocol_ref,
            linked_record_ids=list(linked),
            success_total=success_total,
            failed_total=failed_total,
            incomplete_total=incomplete_total,
            closure_state=state,
            issue_codes=codes,
        ))
    return rows


# ---------------------------------------------------------------------------
# 10. 核心算法四：导师审阅意见逐条闭环
# ---------------------------------------------------------------------------


def build_review_closure(reviews: Sequence[SupervisorReview],
                          entries: Sequence[LetterEntry],
                          profiles: Sequence[ToneProfile],
                          *,
                          tolerance: float = REVIEW_TONE_TOLERANCE) \
        -> list[ReviewClosureRow]:
    """逐条审阅记录生成闭环状态行。

    判定口径：
      1. 审阅结论必须是「通过」或「已按要求修订」，否则判未闭环；
      2. 审阅记录必须能对应到回复信中真实存在的条目，否则判悬空审阅；
      3. 导师登记的语气评分与程序复算的语气得分偏差超过容差时，
         作为提示级问题登记（导师评分与规则复算口径可能不同，
         程序只如实登记差异，不覆盖导师评分）。
    """
    score_by_comment: dict[str, int] = {}
    for profile in profiles:
        score_by_comment.setdefault(profile.comment_id, profile.tone_score)
    known_comments = {normalize_key(item.comment_id) for item in entries}
    rows: list[ReviewClosureRow] = []
    for review in reviews:
        codes: list[str] = []
        comment_key = normalize_key(review.comment_id)
        entry_found = comment_key in known_comments
        recomputed = float(score_by_comment.get(review.comment_id, 0.0))
        delta = review.tone_score - recomputed
        closed = review.verdict in REVIEW_CLOSED_VERDICTS
        if not closed:
            codes.append(CODE_REVIEW_NOT_CLOSED)
        if not entry_found:
            codes.append(CODE_REVIEW_WITHOUT_ENTRY)
        if entry_found and abs(delta) > tolerance:
            codes.append(CODE_REVIEW_TONE_MISMATCH)
        rows.append(ReviewClosureRow(
            review_id=review.review_id,
            comment_id=review.comment_id,
            verdict=review.verdict,
            requirement=review.requirement,
            tone_score=review.tone_score,
            recomputed_tone_score=recomputed,
            tone_score_delta=delta,
            entry_found=entry_found,
            closed=closed and entry_found,
            issue_codes=codes,
        ))
    return rows


# ---------------------------------------------------------------------------
# 11. 问题清单与汇总总账
# ---------------------------------------------------------------------------


def collect_issues(profiles: Sequence[ToneProfile],
                   verdicts: Sequence[ProvenanceVerdict],
                   closure_rows: Sequence[ClosureRow],
                   review_rows: Sequence[ReviewClosureRow],
                   records: Sequence[SupplementaryRecord],
                   commitments: Sequence[CommitmentItem],
                   source_distribution: Mapping[str, Any],
                   *,
                   config: Mapping[str, Any]) -> list[dict[str, Any]]:
    """汇总问题清单：阻断级与提示级分开登记。"""
    issues: list[dict[str, Any]] = []

    def add(code: str, scope: str, subject: str, detail: str) -> None:
        severity = (SEVERITY_BLOCKING if code in _BLOCKING_CODES
                    else SEVERITY_WARNING)
        issues.append({
            "code": code,
            "severity": severity,
            "scope": scope,
            "subject": subject,
            "detail": detail,
        })

    min_score = _as_float(config.get("min_tone_score"), MIN_TONE_SCORE)
    max_dispersion = _as_float(config.get("max_tone_score_dispersion"),
                                MAX_TONE_DISPERSION)
    min_courtesy = _as_float(config.get("min_courtesy_ratio"),
                              MIN_COURTESY_RATIO)
    min_source_ratio = _as_float(config.get("min_argument_source_ratio"),
                                  MIN_ARGUMENT_SOURCE_RATIO)
    alpha = _as_float(config.get("source_chi2_alpha"), SOURCE_CHI2_ALPHA)

    for profile in profiles:
        if profile.adversarial_terms:
            add(CODE_TONE_ADVERSARIAL, "entry", profile.entry_id,
                "条目含对抗性或情绪化措辞："
                + "、".join(profile.adversarial_terms))
        if profile.tone_score < min_score:
            add(CODE_TONE_SCORE_LOW, "entry", profile.entry_id,
                f"语气得分 {profile.tone_score} 低于下限 {min_score:g}")
        if not profile.courtesy:
            add(CODE_TONE_COURTESY_LOW, "entry", profile.entry_id,
                "条目未出现礼貌性表述，语气专业度不足")

    dispersion = tone_dispersion([profile.tone_score for profile in profiles])
    if dispersion.get("available") and \
            _as_float(dispersion.get("stdev"), 0.0) > max_dispersion:
        add(CODE_TONE_DISPERSION_HIGH, "letter", "全体条目",
            f"语气得分离散度 {dispersion.get('stdev')} 超过上限 "
            f"{max_dispersion:g}")

    argument_total = sum(1 for verdict in verdicts
                         if verdict.is_argument_entry)
    argument_ok = sum(1 for verdict in verdicts
                      if verdict.is_argument_entry and verdict.source_ok)
    argument_ratio = _safe_ratio(argument_ok, argument_total)
    if argument_total and argument_ratio < min_source_ratio:
        add(CODE_ARGUMENT_NO_SOURCE, "letter", "论证条目",
            f"论证条目带已登记出处的比例 {argument_ratio:.4f} 低于下限 "
            f"{min_source_ratio:g}")

    for verdict in verdicts:
        if verdict.is_argument_entry and not verdict.registered:
            add(CODE_ARGUMENT_NO_SOURCE, "entry", verdict.entry_id,
                "论证条目未引用任何已登记出处")
        if verdict.unregistered:
            add(CODE_ARGUMENT_UNKNOWN_SOURCE, "entry", verdict.entry_id,
                "引用了未登记的出处："
                + "、".join(verdict.unregistered))
        if verdict.dangling_bracket_citations:
            add(CODE_DANGLING_BRACKET_CITATION, "entry", verdict.entry_id,
                "正文引用标记未在出处库登记："
                + "、".join(verdict.dangling_bracket_citations))

    for row in closure_rows:
        for code in row.issue_codes:
            add(code, "commitment", row.commitment_id,
                "该承诺没有任何补充实验执行记录")

    known_commitments = {normalize_key(item.commitment_id)
                         for item in commitments}
    for record in records:
        if not record.commitment_ids:
            add(CODE_RECORD_WITHOUT_COMMITMENT, "record", record.record_id,
                "执行记录没有关联任何承诺")
            continue
        for raw_id in record.commitment_ids:
            if normalize_key(raw_id) not in known_commitments:
                add(CODE_RECORD_UNKNOWN_COMMITMENT, "record", record.record_id,
                    f"执行记录引用了承诺清单中不存在的编号 {raw_id}")

    for row in review_rows:
        if CODE_REVIEW_NOT_CLOSED in row.issue_codes:
            add(CODE_REVIEW_NOT_CLOSED, "review", row.review_id,
                "审阅结论不是通过或已按要求修订："
                + REVIEW_VERDICT_LABELS.get(row.verdict, row.verdict))
        if CODE_REVIEW_WITHOUT_ENTRY in row.issue_codes:
            add(CODE_REVIEW_WITHOUT_ENTRY, "review", row.review_id,
                "审阅意见在回复信条目中没有对应条目")
        if CODE_REVIEW_TONE_MISMATCH in row.issue_codes:
            add(CODE_REVIEW_TONE_MISMATCH, "review", row.review_id,
                f"导师语气评分 {row.tone_score:g} 与复算得分 "
                f"{row.recomputed_tone_score:g} 的偏差超出容差")

    p_value = _as_float(source_distribution.get("chi2_p_value"), 1.0)
    if _as_int(source_distribution.get("chi2_degrees"), 0) > 0 \
            and p_value < alpha:
        add(CODE_SOURCE_KIND_CONCENTRATION, "letter", "出处类型分布",
            f"出处类型分布的卡方检验 p 值 {p_value} 低于 {alpha:g}，"
            "论证出处可能过度集中于单一类型")

    issues.sort(key=lambda entry: (
        SEVERITY_ORDER.get(entry["severity"], 9),
        entry["code"], entry["scope"], entry["subject"]))
    return issues


def compute_summary(entries: Sequence[LetterEntry],
                    profiles: Sequence[ToneProfile],
                    verdicts: Sequence[ProvenanceVerdict],
                    closure_rows: Sequence[ClosureRow],
                    review_rows: Sequence[ReviewClosureRow],
                    commitments: Sequence[CommitmentItem],
                    records: Sequence[SupplementaryRecord],
                    issues: Sequence[Mapping[str, Any]],
                    source_distribution: Mapping[str, Any],
                    dispersion: Mapping[str, Any],
                    *,
                    config: Mapping[str, Any]) -> dict[str, Any]:
    """总账：四道终检的达成情况 + 各类比率与区间估计。"""
    entry_total = len(entries)
    argument_entries = [verdict for verdict in verdicts
                        if verdict.is_argument_entry]
    argument_total = len(argument_entries)
    argument_ok = sum(1 for verdict in argument_entries
                      if verdict.source_ok)
    argument_ratio = _safe_ratio(argument_ok, argument_total)
    courtesy_total = sum(1 for profile in profiles if profile.courtesy)
    courtesy_ratio = _safe_ratio(courtesy_total, len(profiles))
    adversarial_total = sum(len(profile.adversarial_terms)
                            for profile in profiles)
    closed_total = sum(1 for row in closure_rows
                       if row.closure_state != CLOSURE_OPEN)
    closure_ratio = _safe_ratio(closed_total, len(closure_rows))
    review_closed = sum(1 for row in review_rows if row.closed)
    review_ratio = _safe_ratio(review_closed, len(review_rows))

    min_score = _as_float(config.get("min_tone_score"), MIN_TONE_SCORE)
    max_dispersion = _as_float(config.get("max_tone_score_dispersion"),
                                MAX_TONE_DISPERSION)
    min_courtesy = _as_float(config.get("min_courtesy_ratio"),
                              MIN_COURTESY_RATIO)
    min_source_ratio = _as_float(config.get("min_argument_source_ratio"),
                                  MIN_ARGUMENT_SOURCE_RATIO)
    min_closure = _as_float(config.get("min_commitment_closure_ratio"),
                             MIN_COMMITMENT_CLOSURE_RATIO)
    min_review_ratio = _as_float(config.get("min_review_closure_ratio"),
                                  MIN_REVIEW_CLOSURE_RATIO)

    scores = [profile.tone_score for profile in profiles]
    low_score_entries = [profile.entry_id for profile in profiles
                         if profile.tone_score < min_score]
    adversarial_entries = [profile.entry_id for profile in profiles
                           if profile.adversarial_terms]
    argument_missing = [verdict.entry_id for verdict in argument_entries
                        if not verdict.source_ok]
    open_commitments = [row.commitment_id for row in closure_rows
                        if row.closure_state == CLOSURE_OPEN]
    open_reviews = [row.review_id for row in review_rows if not row.closed]

    tone_gate = (not adversarial_entries
                 and not low_score_entries
                 and courtesy_ratio >= min_courtesy
                 and (not dispersion.get("available")
                      or _as_float(dispersion.get("stdev"), 0.0)
                      <= max_dispersion))
    provenance_gate = (argument_total > 0
                       and argument_ratio >= min_source_ratio
                       and not any(verdict.dangling_bracket_citations
                                   for verdict in verdicts)
                       and not any(verdict.unregistered
                                   for verdict in verdicts))
    commitment_gate = (len(closure_rows) > 0
                       and closure_ratio >= min_closure)
    review_gate = (len(review_rows) > 0
                   and review_ratio >= min_review_ratio)

    closure_lower, closure_upper, closure_center = wilson_interval(
        closed_total, len(closure_rows))
    review_lower, review_upper, review_center = wilson_interval(
        review_closed, len(review_rows))
    blocking_count = sum(1 for item in issues
                         if item.get("severity") == SEVERITY_BLOCKING)
    warning_count = sum(1 for item in issues
                        if item.get("severity") == SEVERITY_WARNING)
    return {
        "entry_total": entry_total,
        "argument_entry_total": argument_total,
        "argument_with_source_total": argument_ok,
        "argument_source_ratio": _round(argument_ratio, 6),
        "courtesy_entry_total": courtesy_total,
        "courtesy_ratio": _round(courtesy_ratio, 6),
        "adversarial_hit_total": adversarial_total,
        "adversarial_entry_total": len(adversarial_entries),
        "tone_score_min": min(scores) if scores else 0,
        "tone_score_max": max(scores) if scores else 0,
        "tone_score_mean": _round(dispersion.get("mean", 0.0), 6),
        "tone_score_stdev": _round(dispersion.get("stdev", 0.0), 6),
        "tone_score_cv": _round(dispersion.get("cv", 0.0), 6),
        "tone_score_range": _round(dispersion.get("range", 0.0), 6),
        "tone_score_iqr": _round(dispersion.get("iqr", 0.0), 6),
        "commitment_total": len(commitments),
        "record_total": len(records),
        "closed_total": closed_total,
        "open_total": len(open_commitments),
        "closure_ratio": _round(closure_ratio, 6),
        "closure_interval_lower": _round(closure_lower, 6),
        "closure_interval_upper": _round(closure_upper, 6),
        "closure_interval_center": _round(closure_center, 6),
        "review_total": len(review_rows),
        "review_closed_total": review_closed,
        "review_open_total": len(open_reviews),
        "review_closure_ratio": _round(review_ratio, 6),
        "review_interval_lower": _round(review_lower, 6),
        "review_interval_upper": _round(review_upper, 6),
        "review_interval_center": _round(review_center, 6),
        "gate_tone": bool(tone_gate),
        "gate_provenance": bool(provenance_gate),
        "gate_commitment": bool(commitment_gate),
        "gate_review": bool(review_gate),
        "gate_all": bool(tone_gate and provenance_gate
                         and commitment_gate and review_gate),
        "low_tone_entries": low_score_entries,
        "adversarial_entries": adversarial_entries,
        "argument_missing_source_entries": argument_missing,
        "open_commitments": open_commitments,
        "open_reviews": open_reviews,
        "blocking_issue_total": blocking_count,
        "warning_issue_total": warning_count,
        "source_kind_distribution": dict(source_distribution),
        "closure_counts": {
            state: sum(1 for row in closure_rows
                       if row.closure_state == state)
            for state in CLOSURE_ORDER
        },
        "review_verdict_counts": {
            verdict: sum(1 for row in review_rows
                         if row.verdict == verdict)
            for verdict in REVIEW_VERDICT_ORDER
        },
    }


# ---------------------------------------------------------------------------
# 12. 终稿条目台账：追加式哈希链与独立复核
# ---------------------------------------------------------------------------


def build_ledger(entries: Sequence[LetterEntry],
                 profiles: Sequence[ToneProfile],
                 verdicts: Sequence[ProvenanceVerdict]) \
        -> list[dict[str, Any]]:
    """按条目顺序追加，形成可复算的哈希链。

    参与哈希的字段固定集合（语气得分、出处摘要、条目判定摘要），
    因此任何对条目内容或判定的改动都会让链校验失败。
    """
    profile_index = {item.entry_id: item for item in profiles}
    verdict_index = {item.entry_id: item for item in verdicts}
    ordered = sorted(entries, key=lambda item: normalize_key(item.entry_id))
    prev = ""
    records: list[dict[str, Any]] = []
    for index, entry in enumerate(ordered, 1):
        profile = profile_index.get(entry.entry_id)
        verdict = verdict_index.get(entry.entry_id)
        source_digest = sha256_obj({
            "cited": sorted(verdict.cited) if verdict else [],
            "registered": sorted(verdict.registered) if verdict else [],
            "unregistered": sorted(verdict.unregistered) if verdict else [],
        })
        record = {
            "seq": index,
            "entry_id": entry.entry_id,
            "comment_id": entry.comment_id,
            "kind": entry.kind,
            "tone_score": profile.tone_score if profile else 0,
            "source_digest": source_digest,
            "record_sha256": sha256_obj({
                "entry": entry.to_dict(),
                "profile": profile.to_dict() if profile else {},
                "verdict": verdict.to_dict() if verdict else {},
            }),
            "prev_hash": prev,
            "entry_hash": "",
        }
        record["entry_hash"] = sha256_obj(ledger_payload(record))
        prev = record["entry_hash"]
        records.append(record)
    return records


def ledger_payload(entry: Mapping[str, Any]) -> dict[str, Any]:
    """参与哈希的字段：固定集合，避免渲染标签变化造成链校验误报。"""
    payload: dict[str, Any] = {}
    for key in LEDGER_FIELDS:
        if key == "entry_hash":
            continue
        payload[key] = entry.get(key, "")
    return payload


def verify_ledger(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """从台账行重算整条哈希链，逐条核对前驱哈希与记录哈希。"""
    ordered = sorted(rows, key=lambda item: int(_as_int(item.get("seq"), 0)))
    mismatches: list[str] = []
    prev = ""
    for index, row in enumerate(ordered, 1):
        if str(row.get("prev_hash", "")) != prev:
            mismatches.append(
                f"第 {index} 条（seq={row.get('seq')}）前驱哈希不连续")
        expected = sha256_obj(ledger_payload(row))
        if str(row.get("entry_hash", "")) != expected:
            mismatches.append(
                f"第 {index} 条（seq={row.get('seq')}）记录哈希不可复算")
        prev = str(row.get("entry_hash", ""))
    seqs = [int(_as_int(row.get("seq"), 0)) for row in ordered]
    return {
        "ok": bool(rows) and not mismatches
        and seqs == list(range(1, len(ordered) + 1)),
        "length": len(ordered),
        "head": prev,
        "mismatches": mismatches,
    }


# ---------------------------------------------------------------------------
# 13. 上游读取与交叉核对（可选；缺失如实记为不可用）
# ---------------------------------------------------------------------------


def describe_upstream_path(path: _Path) -> dict[str, Any]:
    """如实统计一个上游产物的字节数、文件数与指纹。

    上游主产物既可能是单个文件，也可能是一个目录（本步 094 的产物即目录）。
    两种形态都要给出可复算的统计，不允许因为形态不同就报「读取失败」。
    """
    if path.is_dir():
        files = sorted(item for item in path.rglob("*") if item.is_file())
        parts: list[str] = []
        total_bytes = 0
        heading_total = 0
        for item in files:
            try:
                payload = item.read_bytes()
            except OSError:
                continue
            total_bytes += len(payload)
            parts.append(f"{item.relative_to(path).as_posix()}"
                         f":{io.sha256_bytes(payload)}")
            if item.suffix.lower() == ".md":
                text = payload.decode("utf-8", errors="replace")
                heading_total += sum(1 for line in text.splitlines()
                                     if line.startswith("#"))
        return {
            "sha256": io.sha256_bytes("|".join(parts).encode("utf-8")),
            "size_bytes": total_bytes,
            "file_count": len(files),
            "heading_total": heading_total,
            "detail": (f"目录产物，共 {len(files)} 个文件，"
                       f"按目录内文件摘要合成指纹"),
        }
    payload = path.read_bytes()
    text = payload.decode("utf-8", errors="replace")
    return {
        "sha256": io.sha256_bytes(payload),
        "size_bytes": len(payload),
        "file_count": 1,
        "heading_total": sum(1 for line in text.splitlines()
                             if line.startswith("#")),
        "detail": f"按字符计 {len(text)} 个字符",
    }


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读取 093 回复信 v1 与 094 补充实验产物（可选）。

    上游不可用时**不得**据此推断内容，也不算本步失败——这里只如实登记
    「有没有、有什么、多大」，供人工判断。
    """
    summary: dict[str, Any] = {}
    for step, label in ((UPSTREAM_LETTER_V1, "093 回复信 v1 产物"),
                        (UPSTREAM_SUPPLEMENTARY, "094 补充实验产物")):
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
                "file_count": 0,
                "heading_total": 0,
                "detail": "",
                "reason": (f"上游 {step:03d} 产物不存在（按可选输入处理，"
                           "不推断其内容）"),
            }
            continue
        path = _Path(view.path)
        try:
            described = describe_upstream_path(path)
        except OSError as exc:
            summary[f"upstream_{step:03d}"] = {
                "step": step,
                "label": label,
                "available": True,
                "artifact": spec.artifact_rel,
                "path": _relative_to_root(path),
                "sha256": "",
                "size_bytes": 0,
                "file_count": 0,
                "heading_total": 0,
                "detail": "",
                "reason": f"上游 {step:03d} 读取失败：{exc}",
            }
            continue
        summary[f"upstream_{step:03d}"] = {
            "step": step,
            "label": label,
            "available": True,
            "artifact": spec.artifact_rel,
            "path": _relative_to_root(path),
            "sha256": described["sha256"],
            "size_bytes": described["size_bytes"],
            "file_count": described["file_count"],
            "heading_total": described["heading_total"],
            "detail": described["detail"],
            "reason": "",
        }
    return summary


def cross_check_upstream(summary: Mapping[str, Any],
                         entry_total: int) -> dict[str, Any]:
    """把上游可用性与本步条目数对照，输出可核对结论。"""
    letter_entry = _as_mapping(summary.get(
        f"upstream_{UPSTREAM_LETTER_V1:03d}"))
    record_entry = _as_mapping(summary.get(
        f"upstream_{UPSTREAM_SUPPLEMENTARY:03d}"))
    letter_available = _as_bool(letter_entry.get("available"))
    record_available = _as_bool(record_entry.get("available"))
    verifiable = letter_available or record_available
    if letter_available and record_available:
        detail = ("已登记上游 093 与 094 的产物可用性、字节数与 SHA-256，"
                  "可用于人工对照")
    elif letter_available:
        detail = "上游 093 可用、094 不可用：补充实验侧未做交叉核对"
    elif record_available:
        detail = "上游 094 可用、093 不可用：回复信侧未做交叉核对"
    else:
        detail = "上游 093 与 094 均不可用，未做对照（不据此判定缺失）"
    return {
        "letter_upstream_available": letter_available,
        "supplementary_upstream_available": record_available,
        "verifiable": verifiable,
        "entry_total": entry_total,
        "detail": detail,
    }


# ---------------------------------------------------------------------------
# 14. 产物渲染（一）：终检报告 CSV / 承诺闭环表 CSV / 审阅闭环表 CSV
# ---------------------------------------------------------------------------


def render_audit_rows(entries: Sequence[LetterEntry],
                      profiles: Sequence[ToneProfile],
                      verdicts: Sequence[ProvenanceVerdict],
                      review_rows: Sequence[ReviewClosureRow]) \
        -> list[dict[str, Any]]:
    """终检报告（CSV 行）：一条回复条目一行，含语气与出处两项判定。"""
    profile_index = {item.entry_id: item for item in profiles}
    verdict_index = {item.entry_id: item for item in verdicts}
    review_by_comment: dict[str, ReviewClosureRow] = {}
    for row in review_rows:
        review_by_comment.setdefault(normalize_key(row.comment_id), row)
    rows: list[dict[str, Any]] = []
    for entry in entries:
        profile = profile_index.get(entry.entry_id)
        verdict = verdict_index.get(entry.entry_id)
        review = review_by_comment.get(normalize_key(entry.comment_id))
        codes: list[str] = []
        if profile is not None:
            if profile.adversarial_terms:
                codes.append(CODE_TONE_ADVERSARIAL)
            if profile.tone_score < MIN_TONE_SCORE:
                codes.append(CODE_TONE_SCORE_LOW)
        if verdict is not None:
            if verdict.is_argument_entry and not verdict.registered:
                codes.append(CODE_ARGUMENT_NO_SOURCE)
            if verdict.unregistered:
                codes.append(CODE_ARGUMENT_UNKNOWN_SOURCE)
            if verdict.dangling_bracket_citations:
                codes.append(CODE_DANGLING_BRACKET_CITATION)
        if review is not None and not review.closed:
            codes.append(CODE_REVIEW_NOT_CLOSED)
        rows.append({
            "entry_id": entry.entry_id,
            "comment_id": entry.comment_id,
            "reviewer_id": entry.reviewer_id,
            "kind": entry.kind,
            "kind_label": ENTRY_LABELS.get(entry.kind, "未登记"),
            "is_argument_entry": bool(verdict.is_argument_entry)
            if verdict else False,
            "char_count": text_length(entry.text),
            "courtesy": bool(profile.courtesy) if profile else False,
            "reason": bool(profile.reason) if profile else False,
            "concession": bool(profile.concession) if profile else False,
            "limitation": bool(profile.limitation) if profile else False,
            "blame_free": bool(profile.blame_free) if profile else True,
            "tone_score": profile.tone_score if profile else 0,
            "adversarial_hit_total": len(profile.adversarial_terms)
            if profile else 0,
            "adversarial_terms": "; ".join(profile.adversarial_terms)
            if profile else "",
            "citation_total": len(verdict.cited) if verdict else 0,
            "registered_citations": "; ".join(verdict.registered)
            if verdict else "",
            "unregistered_citations": "; ".join(verdict.unregistered)
            if verdict else "",
            "source_ok": bool(verdict.source_ok) if verdict else False,
            "provenance_ok": bool(verdict.provenance_ok) if verdict else False,
            "review_verdict": review.verdict if review else "",
            "review_verdict_label": (REVIEW_VERDICT_LABELS.get(
                review.verdict, "未登记") if review else "未登记"),
            "review_closed": bool(review.closed) if review else False,
            "issue_codes": "; ".join(sorted(set(codes))),
        })
    return rows


def render_closure_rows(closure_rows: Sequence[ClosureRow]) \
        -> list[dict[str, Any]]:
    """承诺闭环表（CSV 行）：一行一条承诺，含闭环状态与问题代码。"""
    rows: list[dict[str, Any]] = []
    for row in closure_rows:
        rows.append({
            "commitment_id": row.commitment_id,
            "comment_id": row.comment_id,
            "requested_experiment": row.requested_experiment,
            "protocol_ref": row.protocol_ref,
            "linked_record_ids": "; ".join(row.linked_record_ids),
            "record_total": len(row.linked_record_ids),
            "success_total": row.success_total,
            "failed_total": row.failed_total,
            "incomplete_total": row.incomplete_total,
            "closure_state": row.closure_state,
            "closure_label": CLOSURE_LABELS.get(row.closure_state, "未登记"),
            "issue_codes": "; ".join(row.issue_codes),
        })
    return rows


def render_review_rows(review_rows: Sequence[ReviewClosureRow]) \
        -> list[dict[str, Any]]:
    """审阅闭环表（CSV 行）：一行一条导师审阅记录。"""
    rows: list[dict[str, Any]] = []
    for row in review_rows:
        rows.append({
            "review_id": row.review_id,
            "comment_id": row.comment_id,
            "verdict": row.verdict,
            "verdict_label": REVIEW_VERDICT_LABELS.get(row.verdict,
                                                       "未登记"),
            "closed": row.closed,
            "requirement": row.requirement,
            "tone_score": _round(row.tone_score, 4),
            "recomputed_tone_score": _round(row.recomputed_tone_score, 4),
            "tone_score_delta": _round(row.tone_score_delta, 4),
            "issue_codes": "; ".join(row.issue_codes),
        })
    return rows


# ---------------------------------------------------------------------------
# 15. 产物渲染（二）：回复信终稿 Markdown
# ---------------------------------------------------------------------------


def render_report(parsed: Mapping[str, Any],
                  entries: Sequence[LetterEntry],
                  profiles: Sequence[ToneProfile],
                  verdicts: Sequence[ProvenanceVerdict],
                  closure_rows: Sequence[ClosureRow],
                  review_rows: Sequence[ReviewClosureRow],
                  summary: Mapping[str, Any],
                  issues: Sequence[Mapping[str, Any]],
                  upstream: Mapping[str, Any],
                  ledger_check: Mapping[str, Any],
                  dispersion: Mapping[str, Any],
                  source_distribution: Mapping[str, Any],
                  fingerprint: str,
                  generated_at: str,
                  data_origin: str) -> str:
    """渲染主产物：回复信终稿正文 + 四道终检 + 承诺闭环 + 审阅闭环。"""
    spec = spec_of(STEP_NUM)
    meta = _as_mapping(parsed.get("letter_meta"))
    profile_index = {item.entry_id: item for item in profiles}
    verdict_index = {item.entry_id: item for item in verdicts}
    source_index = {normalize_key(item.source_id): item
                    for item in _as_sequence(parsed.get("sources"))}
    review_by_comment: dict[str, ReviewClosureRow] = {}
    for row in review_rows:
        review_by_comment.setdefault(normalize_key(row.comment_id), row)

    lines: list[str] = []
    lines.append(f"# {STEP_NUM:03d} 回复信终稿 · 导师审阅语气与论证终检"
                 f"（{SLUG}）")
    lines.append("")
    lines.append(f"> 职责：{spec.duty}；输入：{spec.inputs}；"
                 f"输出：{spec.outputs}")
    lines.append(f"> 验收：{spec.acceptance}")
    lines.append(f"> 关联：researchkit writing.response（rk={spec.rk}）")
    lines.append("")
    lines.append("## 0. 口径与边界")
    lines.append("")
    lines.append(f"- 数据来源：{data_origin}；生成时间（UTC）：{generated_at}")
    lines.append(f"- 终稿指纹（SHA-256）：{fingerprint}")
    lines.append(f"- 标记：`{TONE_TAG}`")
    lines.append(f"- 标记：`{PROVENANCE_TAG}`")
    lines.append(f"- 标记：`{CLOSURE_TAG}`")
    lines.append(f"- 标记：`{REVIEW_TAG}`")
    lines.append(f"- 标记：`{UPSTREAM_AVAILABILITY_TAG}`")
    lines.append(f"- 标记：`{NO_FABRICATION_TAG}`")
    lines.append("- 本程序不代写论证、不代导师做审阅结论：终稿正文逐字来自"
                 "录入的回复信条目，审阅结论与语气评分由导师录入。")
    lines.append("- 语气终检采用零命中口径：对抗性/情绪化措辞命中一次即判"
                 "不合格，不做加权豁免。")
    lines.append("- 论证出处终检只回答「是否引用了已登记的出处」，不判断"
                 "论证本身是否成立。")
    lines.append("- 承诺闭环中，执行失败或未完成的补充实验**同样算作有记录**，"
                 "只额外标注状态，不被过滤。")
    lines.append("")

    lines.append("### 0.1 输入概览")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["投稿编号", _as_text(parsed.get("submission_ref")) or "未记录"],
         ["审稿轮次", _as_text(parsed.get("review_round")) or "未记录"],
         ["投稿目标", _as_text(parsed.get("venue")) or "未记录"],
         ["回复信版本", _as_text(meta.get("version")) or "未记录"],
         ["回复信条目数", summary.get("entry_total", 0)],
         ["论证条目数", summary.get("argument_entry_total", 0)],
         ["承诺条数", summary.get("commitment_total", 0)],
         ["补充实验记录条数", summary.get("record_total", 0)],
         ["出处库条数", len(_as_sequence(parsed.get("sources")))],
         ["导师审阅记录条数", summary.get("review_total", 0)]],
    ))
    lines.append("")

    lines.append("## 1. 回复信终稿正文")
    lines.append("")
    lines.append("以下正文逐字来自研究者录入的回复信条目（093 的回复信 v1 "
                 "条目经导师审阅后的终稿版本）。本程序不改写、不代写任何"
                 "学术内容，只对每条条目附上语气、出处与审阅三项终检结论。")
    lines.append("")
    if _as_text(meta.get("salutation")):
        lines.append(f"**{_as_text(meta.get('salutation'))}**")
        lines.append("")
    for index, entry in enumerate(entries, 1):
        profile = profile_index.get(entry.entry_id)
        verdict = verdict_index.get(entry.entry_id)
        review = review_by_comment.get(normalize_key(entry.comment_id))
        title = entry.section_title or f"回应 {entry.comment_id}"
        lines.append(f"### 1.{index} {entry.entry_id} · {title}")
        lines.append("")
        lines.append(entry.text)
        lines.append("")
        detail: list[str] = []
        detail.append(
            f"语气判定："
            f"{'专业（未命中对抗性措辞）' if profile and not profile.adversarial_terms else '不合格（命中对抗性措辞）'}"
            f"；语气得分 {profile.tone_score if profile else 0}"
            f"/{TONE_WEIGHT_MAX}")
        if profile is not None:
            detail.append(
                "语气要素："
                f"礼貌{'✓' if profile.courtesy else '✗'}、"
                f"理由{'✓' if profile.reason else '✗'}、"
                f"让步{'✓' if profile.concession else '✗'}、"
                f"局限{'✓' if profile.limitation else '✗'}、"
                f"无指责{'✓' if profile.blame_free else '✗'}")
        if verdict is not None:
            if verdict.registered:
                sources_text = []
                for citation in verdict.registered:
                    source = source_index.get(normalize_key(citation))
                    if source is None:
                        sources_text.append(citation)
                    else:
                        sources_text.append(
                            f"{source.source_id}（{source.kind}；"
                            f"{source.locator or '未标注定位'}）")
                detail.append("论证出处：" + "；".join(sources_text))
            elif verdict.is_argument_entry:
                detail.append("论证出处：缺（论证条目未引用已登记出处）")
            else:
                detail.append("论证出处：本条为非论证条目，未要求出处")
            if verdict.unregistered:
                detail.append("未登记出处："
                              + "、".join(verdict.unregistered))
            if verdict.dangling_bracket_citations:
                detail.append("正文悬空引用："
                              + "、".join(verdict.dangling_bracket_citations))
        if review is not None:
            detail.append(
                f"导师审阅：{REVIEW_VERDICT_LABELS.get(review.verdict, '未登记')}"
                f"；修改要求：{review.requirement or '未登记'}"
                f"；导师语气评分 {review.tone_score:g}")
        for item in detail:
            lines.append(f"- {item}")
        if entry.change_location:
            lines.append(f"- 修改位置：{entry.change_location}")
        lines.append("")

    lines.append("## 2. 语气终检")
    lines.append("")
    lines.append("终检口径：对抗性/情绪化措辞**零命中**；每条回应按「礼貌 / "
                 "理由 / 让步 / 局限 / 无指责」五要素复算语气得分；"
                 "得分低于下限、礼貌要素缺失覆盖不足、或全体得分离散度"
                 "超过上限，均判语气终检不通过。")
    lines.append("")
    lines.append(io.markdown_table(
        ["条目", "评论", "类别", "字数", "礼貌", "理由", "让步", "局限",
         "无指责", "语气得分", "对抗性命中"],
        [[entry.entry_id,
          entry.comment_id,
          ENTRY_LABELS.get(entry.kind, "未登记"),
          text_length(entry.text),
          ("是" if profile and profile.courtesy else "否"),
          ("是" if profile and profile.reason else "否"),
          ("是" if profile and profile.concession else "否"),
          ("是" if profile and profile.limitation else "否"),
          ("是" if profile and profile.blame_free else "否"),
          (profile.tone_score if profile else 0),
          ("；".join(profile.adversarial_terms)
           if profile and profile.adversarial_terms else "无")]
         for entry in entries
         for profile in [profile_index.get(entry.entry_id)]],
    ))
    lines.append("")
    lines.append("### 2.1 语气得分离散度")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "值"],
        [["条目数", dispersion.get("count", 0)],
         ["平均得分", _as_float(dispersion.get("mean"), 0.0)],
         ["样本标准差", _as_float(dispersion.get("stdev"), 0.0)],
         ["变异系数", _as_float(dispersion.get("cv"), 0.0)],
         ["极差", _as_float(dispersion.get("range"), 0.0)],
         ["四分位距", _as_float(dispersion.get("iqr"), 0.0)],
         ["最低分", summary.get("tone_score_min", 0)],
         ["最高分", summary.get("tone_score_max", 0)]],
    ))
    lines.append(f"- 语气终检结论："
                 f"{'通过' if summary.get('gate_tone') else '不通过'}")
    lines.append(f"- 对抗性措辞命中总数："
                 f"{summary.get('adversarial_hit_total', 0)}"
                 f"（要求零命中）")
    lines.append(f"- 含礼貌要素的条目占比："
                 f"{_as_float(summary.get('courtesy_ratio'), 0.0):.4f}")
    lines.append("")

    lines.append("## 3. 论证出处终检")
    lines.append("")
    lines.append("终检口径：每条**论证条目**必须引用至少一个已登记出处；"
                 "引用未登记出处、或正文出现未登记的方括号引用标记，"
                 "一律判论证缺据。出处分布的卡方检验只作提示，不阻断。")
    lines.append("")
    lines.append(io.markdown_table(
        ["条目", "评论", "是否论证条目", "引用出处", "已登记出处",
         "未登记出处", "正文悬空引用", "出处判定"],
        [[verdict.entry_id,
          verdict.comment_id,
          "是" if verdict.is_argument_entry else "否",
          "；".join(verdict.cited) or "无",
          "；".join(verdict.registered) or "无",
          "；".join(verdict.unregistered) or "无",
          "；".join(verdict.dangling_bracket_citations) or "无",
          "有出处" if verdict.source_ok else "缺据"]
         for verdict in verdicts],
    ))
    lines.append(f"- 论证条目数：{summary.get('argument_entry_total', 0)}")
    lines.append(f"- 带已登记出处的论证条目数："
                 f"{summary.get('argument_with_source_total', 0)}")
    lines.append(f"- 论证出处覆盖率："
                 f"{_as_float(summary.get('argument_source_ratio'), 0.0):.4f}")
    lines.append(f"- 出处类型分布熵："
                 f"{_as_float(source_distribution.get('entropy_bits'), 0.0):.6f}"
                 f" bit")
    lines.append(f"- 出处类型分布卡方统计量："
                 f"{_as_float(source_distribution.get('chi2_statistic'), 0.0)}"
                 f"（自由度 {source_distribution.get('chi2_degrees', 0)}，"
                 f"p 值 "
                 f"{_as_float(source_distribution.get('chi2_p_value'), 1.0)}）")
    lines.append(f"- 论证出处终检结论："
                 f"{'通过' if summary.get('gate_provenance') else '不通过'}")
    lines.append("")

    lines.append("## 4. 承诺闭环表")
    lines.append("")
    lines.append("闭环口径：093 承诺清单中的每一条承诺都必须在 094 找到对应"
                 "的补充实验执行记录；执行成功、执行失败与未完成**同样算作"
                 "有记录**；一条记录都没有的承诺判为「未闭环」并单独列出，"
                 "绝不丢弃。验收要求承诺闭环率为 100%。")
    lines.append("")
    lines.append(io.markdown_table(
        ["承诺编号", "对应意见", "承诺的实验", "协议引用", "关联执行记录",
         "成功", "失败", "未完成", "闭环状态"],
        [[row.commitment_id,
          row.comment_id or "未标注",
          row.requested_experiment or "未标注",
          row.protocol_ref or "未标注",
          "；".join(row.linked_record_ids) or "无",
          row.success_total,
          row.failed_total,
          row.incomplete_total,
          CLOSURE_LABELS.get(row.closure_state, "未登记")]
         for row in closure_rows],
    ))
    lines.append(f"- 承诺闭环率："
                 f"{_as_float(summary.get('closure_ratio'), 0.0):.4f}"
                 f"（{summary.get('closed_total', 0)}/"
                 f"{summary.get('commitment_total', 0)}；Wilson 95% 区间 "
                 f"{_as_float(summary.get('closure_interval_lower'), 0.0):.4f}"
                 f" ~ "
                 f"{_as_float(summary.get('closure_interval_upper'), 0.0):.4f}）")
    lines.append(f"- 未闭环承诺数：{summary.get('open_total', 0)}")
    lines.append(f"- 承诺闭环终检结论："
                 f"{'通过' if summary.get('gate_commitment') else '不通过'}")
    lines.append("")

    lines.append("## 5. 导师审阅意见闭环表")
    lines.append("")
    lines.append("闭环口径：每条导师审阅记录的结论必须是「通过」或"
                 "「已按要求修订」，否则判未闭环；审阅意见必须能对应到"
                 "回复信中真实存在的条目，否则判为悬空审阅。")
    lines.append("")
    lines.append(io.markdown_table(
        ["审阅编号", "对应意见", "审阅结论", "修改要求", "导师语气评分",
         "复算语气得分", "偏差", "是否闭环"],
        [[row.review_id,
          row.comment_id,
          REVIEW_VERDICT_LABELS.get(row.verdict, "未登记"),
          row.requirement or "未登记",
          f"{row.tone_score:g}",
          f"{row.recomputed_tone_score:g}",
          f"{row.tone_score_delta:g}",
          "是" if row.closed else "否"]
         for row in review_rows],
    ))
    lines.append(f"- 审阅意见闭环率："
                 f"{_as_float(summary.get('review_closure_ratio'), 0.0):.4f}"
                 f"（{summary.get('review_closed_total', 0)}/"
                 f"{summary.get('review_total', 0)}）")
    lines.append(f"- 审阅意见闭环终检结论："
                 f"{'通过' if summary.get('gate_review') else '不通过'}")
    lines.append("")

    lines.append("## 6. 四道终检总表")
    lines.append("")
    lines.append(io.markdown_table(
        ["终检项", "口径", "实测", "结论"],
        [["语气终检",
          "对抗性措辞零命中；每条得分不低于下限；礼貌覆盖达标；离散度不超限",
          f"命中 {summary.get('adversarial_hit_total', 0)} 次；"
          f"最低分 {summary.get('tone_score_min', 0)}；"
          f"离散度 {_as_float(summary.get('tone_score_stdev'), 0.0)}",
          "通过" if summary.get("gate_tone") else "不通过"],
         ["论证出处终检",
          "每条论证条目至少引用一个已登记出处；无悬空引用",
          f"覆盖率 "
          f"{_as_float(summary.get('argument_source_ratio'), 0.0):.4f}",
          "通过" if summary.get("gate_provenance") else "不通过"],
         ["承诺闭环终检",
          "093 每条承诺在 094 都有执行记录；闭环率须为 100%",
          f"闭环率 "
          f"{_as_float(summary.get('closure_ratio'), 0.0):.4f}",
          "通过" if summary.get("gate_commitment") else "不通过"],
         ["审阅意见闭环终检",
          "每条导师审阅结论为通过或已按要求修订，且能对应到条目",
          f"闭环率 "
          f"{_as_float(summary.get('review_closure_ratio'), 0.0):.4f}",
          "通过" if summary.get("gate_review") else "不通过"]],
    ))
    lines.append(f"- 四道终检整体结论："
                 f"{'全部通过' if summary.get('gate_all') else '存在未通过项'}")
    lines.append("")

    lines.append("## 7. 问题清单")
    lines.append("")
    lines.append("阻断级 = 该项不满足验收口径；提示级 = 需要人工留意的提醒。"
                 "问题代码可直接用于下游核对。")
    lines.append("")
    if issues:
        lines.append(io.markdown_table(
            ["级别", "问题代码", "对象", "说明"],
            [[("阻断" if item.get("severity") == SEVERITY_BLOCKING else "提示"),
              item.get("code", ""), item.get("subject", "") or "—",
              item.get("detail", "")]
             for item in issues],
        ))
    else:
        lines.append("本批未检出任何问题。")
        lines.append("")
    lines.append(f"- 阻断级问题数：{summary.get('blocking_issue_total', 0)}")
    lines.append(f"- 提示级问题数：{summary.get('warning_issue_total', 0)}")
    lines.append("")

    lines.append("## 8. 终稿条目台账与独立复核")
    lines.append("")
    lines.append(f"- 台账长度：{_as_int(ledger_check.get('length'), 0)}")
    lines.append(f"- 台账链头（SHA-256）："
                 f"{_as_text(ledger_check.get('head')) or '无'}")
    lines.append(f"- 台账自检一致：{ledger_check.get('ok')}")
    if ledger_check.get("mismatches"):
        lines.append("- 台账不一致项："
                     + "；".join(ledger_check.get("mismatches", [])))
    lines.append("")

    lines.append("## 9. 上游交叉核对")
    lines.append("")
    lines.append(io.markdown_table(
        ["上游", "可用", "路径", "字节数", "文件数", "SHA-256（前 16 位）",
         "说明"],
        [[_as_text(_as_mapping(upstream.get(key)).get("label")) or key,
          "是" if _as_bool(_as_mapping(upstream.get(key)).get("available"))
          else "否",
          _as_text(_as_mapping(upstream.get(key)).get("path")) or "不可用",
          _as_int(_as_mapping(upstream.get(key)).get("size_bytes"), 0),
          _as_int(_as_mapping(upstream.get(key)).get("file_count"), 0),
          _as_text(_as_mapping(upstream.get(key)).get("sha256"))[:16] or "无",
          _as_text(_as_mapping(upstream.get(key)).get("detail"))
          or _as_text(_as_mapping(upstream.get(key)).get("reason"))
          or "无"]
         for key in sorted(upstream) if key.startswith("upstream_")],
    ))
    cross = _as_mapping(upstream.get("cross_check"))
    lines.append(f"- 上游对照可执行：{cross.get('verifiable')}")
    lines.append(f"- 对照说明：{cross.get('detail', '')}")
    lines.append("")

    lines.append("## 10. 复现与边界声明")
    lines.append("")
    lines.append("```bash")
    lines.append(f"python -m research_agent run {STEP_NUM} --selftest")
    lines.append(f"python {spec.import_path} --self-test")
    lines.append("```")
    lines.append("")
    lines.append("1. 本程序不代写回复信正文，也不替导师做审阅结论。")
    lines.append("2. 语气终检只按登记的措辞词表与要素规则判定，"
                 "不评价学术内容的好坏。")
    lines.append("3. 论证出处终检只核验「是否引用了已登记出处」，"
                 "不判断论证是否成立。")
    lines.append("4. 承诺闭环中失败与未完成的补充实验和成功实验同等登记，"
                 "不会被过滤。")
    lines.append("5. 承诺未闭环会被明确列出，程序不会替研究者补做实验。")
    lines.append("6. 上游 093 / 094 缺失时如实记为不可用，"
                 "不以任何方式推断其内容。")
    lines.append("7. 自检模式使用标注 SYNTHETIC 的材料，"
                 "其产物不是科研证据。")
    lines.append("")
    return "\n".join(lines)


def render_summary_payload(parsed: Mapping[str, Any],
                           entries: Sequence[LetterEntry],
                           profiles: Sequence[ToneProfile],
                           verdicts: Sequence[ProvenanceVerdict],
                           closure_rows: Sequence[ClosureRow],
                           review_rows: Sequence[ReviewClosureRow],
                           summary: Mapping[str, Any],
                           issues: Sequence[Mapping[str, Any]],
                           upstream: Mapping[str, Any],
                           ledger: Sequence[Mapping[str, Any]],
                           ledger_check: Mapping[str, Any],
                           dispersion: Mapping[str, Any],
                           source_distribution: Mapping[str, Any],
                           fingerprint: str,
                           generated_at: str,
                           data_origin: str) -> dict[str, Any]:
    """结构化终稿 JSON 载荷。"""
    spec = spec_of(STEP_NUM)
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec.duty,
        "spec_inputs": spec.inputs,
        "spec_outputs": spec.outputs,
        "spec_acceptance": spec.acceptance,
        "spec_rk": spec.rk,
        "submission_ref": _as_text(parsed.get("submission_ref")),
        "review_round": _as_text(parsed.get("review_round")),
        "venue": _as_text(parsed.get("venue")),
        "letter_meta": dict(_as_mapping(parsed.get("letter_meta"))),
        "entries": [item.to_dict() for item in entries],
        "tone_profiles": [item.to_dict() for item in profiles],
        "tone_dispersion": dict(dispersion),
        "provenance": [item.to_dict() for item in verdicts],
        "source_kind_distribution": dict(source_distribution),
        "commitments": [item.to_dict()
                        for item in _as_sequence(parsed.get("commitments"))],
        "records": [item.to_dict()
                    for item in _as_sequence(parsed.get("records"))],
        "sources": [item.to_dict()
                    for item in _as_sequence(parsed.get("sources"))],
        "reviews": [item.to_dict()
                    for item in _as_sequence(parsed.get("reviews"))],
        "closure": [item.to_dict() for item in closure_rows],
        "review_closure": [item.to_dict() for item in review_rows],
        "summary": dict(summary),
        "issues": [dict(item) for item in issues],
        "ledger": [dict(item) for item in ledger],
        "ledger_check": dict(ledger_check),
        "upstream": dict(upstream),
        "fingerprint": fingerprint,
        "generated_at": generated_at,
        "data_origin": data_origin,
        "synthetic": bool(parsed.get("synthetic")),
        "notice": _as_text(parsed.get("notice")),
        "entry_kind_order": list(ENTRY_ORDER),
        "closure_order": list(CLOSURE_ORDER),
        "review_verdict_order": list(REVIEW_VERDICT_ORDER),
        "tone_weight_max": TONE_WEIGHT_MAX,
        "tone_weights": {
            "courtesy": TONE_WEIGHT_COURTESY,
            "reason": TONE_WEIGHT_REASON,
            "concession": TONE_WEIGHT_CONCESSION,
            "limitation": TONE_WEIGHT_LIMITATION,
            "no_blame": TONE_WEIGHT_NO_BLAME,
            "adversarial_penalty": TONE_PENALTY_ADVERSARIAL,
            "blame_penalty": TONE_PENALTY_BLAME,
        },
        "disclaimers": [
            "本程序不代写回复信正文，终稿逐字来自录入的回复信条目。",
            "本程序不替导师做审阅结论，审阅结论与语气评分均由导师录入。",
            "语气终检采用零命中口径：对抗性措辞命中一次即判不合格。",
            "论证出处终检只核验引用是否已登记，不判断论证是否成立。",
            "承诺闭环中失败与未完成的执行和成功执行同等登记，不做过滤。",
            "上游 093 / 094 不可用时如实标注，不以任何方式推断其内容。",
            "自检产物携带 SYNTHETIC 声明，不是科研证据。",
        ],
    }


# ---------------------------------------------------------------------------
# 16. 纯函数主流程：解析 -> 终检 -> 汇总 -> 台账 -> 复核
# ---------------------------------------------------------------------------


def build_config(raw_thresholds: Any) -> dict[str, Any]:
    """仅由输入阈值构造配置（纯函数，供自测直接调用）。"""
    config: dict[str, Any] = dict(DEFAULT_CONFIG)
    if isinstance(raw_thresholds, Mapping):
        for key in THRESHOLD_KEYS:
            if key in raw_thresholds and raw_thresholds[key] is not None:
                config[key] = raw_thresholds[key]
    score = _as_float(config.get("min_tone_score"), -1.0)
    if not 0.0 <= score <= 100.0:
        raise ResponseSchemaError("min_tone_score 必须落在 [0, 100] 区间")
    config["min_tone_score"] = score
    dispersion = _as_float(config.get("max_tone_score_dispersion"), -1.0)
    if dispersion < 0.0:
        raise ResponseSchemaError("max_tone_score_dispersion 不得为负")
    config["max_tone_score_dispersion"] = dispersion
    for key in ("min_courtesy_ratio", "min_argument_source_ratio",
                "min_commitment_closure_ratio", "min_review_closure_ratio",
                "source_chi2_alpha"):
        ratio = _as_float(config.get(key), -1.0)
        if not 0.0 <= ratio <= 1.0:
            raise ResponseSchemaError(f"{key} 必须落在 [0, 1] 区间")
        config[key] = ratio
    tolerance = _as_float(config.get("review_tone_tolerance"), -1.0)
    if tolerance < 0.0:
        raise ResponseSchemaError("review_tone_tolerance 不得为负")
    config["review_tone_tolerance"] = tolerance
    return config


def effective_config(ctx: Any, raw_thresholds: Any) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config = build_config(raw_thresholds)
    for key in THRESHOLD_KEYS:
        override = ctx.config_value(CONFIG_KEYS[key], None)
        if override is None:
            continue
        if key == "max_tone_score_dispersion" or key == "review_tone_tolerance":
            parsed = _as_float(override, -1.0)
            if parsed < 0.0:
                raise ResponseSchemaError(f"{key} 不得为负")
            config[key] = parsed
        elif key == "min_tone_score":
            parsed = _as_float(override, -1.0)
            if not 0.0 <= parsed <= 100.0:
                raise ResponseSchemaError("min_tone_score 必须落在 [0, 100] 区间")
            config[key] = parsed
        else:
            parsed = _as_float(override, -1.0)
            if not 0.0 <= parsed <= 1.0:
                raise ResponseSchemaError(f"{key} 必须落在 [0, 1] 区间")
            config[key] = parsed
    return config


def build_bundle(parsed: Mapping[str, Any],
                 *,
                 config: Mapping[str, Any] | None = None,
                 upstream: Mapping[str, Any] | None = None,
                 generated_at: str = "",
                 data_origin: str = DATA_ORIGIN_REAL) -> dict[str, Any]:
    """把解析结果装配成终稿终检结果（全部判定都在此完成）。

    同一输入 + 同一配置必然得到完全一致的结果（无文件 IO、无随机、无网络）。
    """
    cfg = dict(config) if config is not None else build_config({})
    entries: list[LetterEntry] = list(parsed["entries"])
    commitments: list[CommitmentItem] = list(parsed["commitments"])
    records: list[SupplementaryRecord] = list(parsed["records"])
    sources: list[SourceRecord] = list(parsed["sources"])
    reviews: list[SupervisorReview] = list(parsed["reviews"])

    profiles = [compute_tone_profile(entry) for entry in entries]
    verdicts = [check_provenance(entry, sources) for entry in entries]
    dispersion = tone_dispersion([profile.tone_score for profile in profiles])
    source_distribution = source_kind_distribution(verdicts)
    closure_rows = build_closure(commitments, records)
    review_rows = build_review_closure(
        reviews, entries, profiles,
        tolerance=_as_float(cfg.get("review_tone_tolerance"),
                            REVIEW_TONE_TOLERANCE))
    issues = collect_issues(profiles, verdicts, closure_rows, review_rows,
                            records, commitments, source_distribution,
                            config=cfg)
    summary = compute_summary(entries, profiles, verdicts, closure_rows,
                              review_rows, commitments, records, issues,
                              source_distribution, dispersion, config=cfg)
    ledger = build_ledger(entries, profiles, verdicts)
    ledger_check = verify_ledger(ledger)

    upstream_info = dict(upstream or {})
    upstream_info["cross_check"] = cross_check_upstream(upstream_info,
                                                       len(entries))

    fingerprint = sha256_obj({
        "entries": [item.to_dict() for item in entries],
        "tone_profiles": [item.to_dict() for item in profiles],
        "provenance": [item.to_dict() for item in verdicts],
        "closure": [item.to_dict() for item in closure_rows],
        "review_closure": [item.to_dict() for item in review_rows],
        "summary": summary,
        "issues": issues,
        "ledger_head": ledger_check.get("head", ""),
    })
    return {
        "config": cfg,
        "parsed": parsed,
        "entries": entries,
        "profiles": profiles,
        "verdicts": verdicts,
        "dispersion": dispersion,
        "source_distribution": source_distribution,
        "closure": closure_rows,
        "review_closure": review_rows,
        "issues": issues,
        "summary": summary,
        "ledger": ledger,
        "ledger_check": ledger_check,
        "upstream": upstream_info,
        "fingerprint": fingerprint,
        "generated_at": generated_at or io.utc_now_iso(),
        "data_origin": data_origin,
    }


def recompute_bundle(parsed: Mapping[str, Any],
                     config: Mapping[str, Any],
                     reference: Mapping[str, Any]) -> dict[str, Any]:
    """独立第二遍：同输入同配置重跑，逐项比对判定表、分布与链头。"""
    fresh = build_bundle(parsed, config=config)
    mismatches: list[str] = []
    if [item.to_dict() for item in fresh["profiles"]] \
            != [item.to_dict() for item in reference["profiles"]]:
        mismatches.append("语气画像表与重算不一致")
    if [item.to_dict() for item in fresh["verdicts"]] \
            != [item.to_dict() for item in reference["verdicts"]]:
        mismatches.append("论证出处判定表与重算不一致")
    if [item.to_dict() for item in fresh["closure"]] \
            != [item.to_dict() for item in reference["closure"]]:
        mismatches.append("承诺闭环表与重算不一致")
    if [item.to_dict() for item in fresh["review_closure"]] \
            != [item.to_dict() for item in reference["review_closure"]]:
        mismatches.append("审阅闭环表与重算不一致")
    if fresh["summary"] != reference["summary"]:
        mismatches.append("汇总总账与重算不一致")
    if [dict(item) for item in fresh["issues"]] \
            != [dict(item) for item in reference["issues"]]:
        mismatches.append("问题清单与重算不一致")
    if fresh["ledger_check"].get("head") != \
            reference["ledger_check"].get("head"):
        mismatches.append("终稿台账链头与重算不一致")
    if fresh["fingerprint"] != reference["fingerprint"]:
        mismatches.append("终稿指纹与重算不一致")
    return {
        "ok": not mismatches,
        "checked_entries": len(fresh["entries"]),
        "checked_commitments": len(fresh["closure"]),
        "checked_reviews": len(fresh["review_closure"]),
        "checked_ledger_entries": len(fresh["ledger"]),
        "mismatches": mismatches,
        "recomputed_head": fresh["ledger_check"].get("head", ""),
    }


# ---------------------------------------------------------------------------
# 17. 输入装载与上游读取（数据血缘入口）
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """读取 095_input.json（real: inputs/；selftest: selftest_inputs/）。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，"
            f"收到 {type(payload).__name__}")
    config = effective_config(ctx, payload.get("thresholds", {}))
    return {str(key): value for key, value in payload.items()}, config


# ---------------------------------------------------------------------------
# 18. 内嵌自测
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


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：文本与相似度内核（已知参考值）、数值内核（已知参考值）、枚举归一化、
    数据模型往返、语气终检（命中 / 不命中 / 得分复算 / 离散度）、
    论证出处终检（有出处 / 缺出处 / 未登记出处 / 悬空引用）、
    承诺闭环（成功 / 失败 / 未完成 / 无记录）、导师审阅闭环（通过 / 已修订 /
    需再修改 / 悬空审阅）、上游记录与产物渲染、输入不合规分支。
    """
    cases: list[dict[str, Any]] = []

    def make_pack() -> dict[str, Any]:
        """自检用合成材料（仅用于 self_test，不写盘、不作为研究证据）。"""
        return {
            "synthetic": True,
            "notice": SELFTEST_NOTICE,
            "submission_ref": "SYN-SUB-0095",
            "review_round": "SYN-ROUND-2",
            "venue": "SYN-VENUE",
            "thresholds": {
                "min_tone_score": 60,
                "max_tone_score_dispersion": 12.0,
                "min_courtesy_ratio": 0.8,
                "min_argument_source_ratio": 1.0,
                "min_commitment_closure_ratio": 1.0,
                "min_review_closure_ratio": 1.0,
                "source_chi2_alpha": 0.05,
                "review_tone_tolerance": 30.0,
            },
            "letter": {
                "version": "SYN-FINAL-1",
                "salutation": "尊敬的编辑与审稿人：",
                "closing": "此致\n敬礼",
                "source_label": "合成终稿",
            },
            "entries": [
                {
                    "entry_id": "RS-01",
                    "comment_id": "C-01",
                    "reviewer_id": "R-1",
                    "kind": "argument",
                    "text": "感谢审稿人指出对照条件设置缺失的问题。根据登记的实验设置，"
                            "本轮修订已在方法节补充对照条件与补做口径 [EV-01]，"
                            "我们接受该条建议，因此该缺口已在本轮消除。",
                    "citations": ["EV-01"],
                    "change_location": "3.1",
                    "commitment_ids": ["CM-C-01-001"],
                    "section_title": "回应 C-01",
                },
                {
                    "entry_id": "RS-02",
                    "comment_id": "C-02",
                    "reviewer_id": "R-1",
                    "kind": "argument",
                    "text": "感谢审稿人要求核对读数的一致性。基于附录登记的计算脚本，"
                            "本文已逐点重算并说明差异来源 [EV-02]，我们同意该条意见"
                            "并已按要求修订对应结果节。",
                    "citations": ["EV-02"],
                    "change_location": "3.2",
                    "commitment_ids": ["CM-C-02-001"],
                    "section_title": "回应 C-02",
                },
                {
                    "entry_id": "RS-03",
                    "comment_id": "C-03",
                    "reviewer_id": "R-2",
                    "kind": "acknowledgement",
                    "text": "感谢审稿人的建议。我们接受在讨论部分补充边界说明的建议，"
                            "已按要求修订并说明受限条件下的适用范围。",
                    "citations": [],
                    "change_location": "4.1",
                    "commitment_ids": [],
                    "section_title": "回应 C-03",
                },
                {
                    "entry_id": "RS-04",
                    "comment_id": "C-04",
                    "reviewer_id": "R-2",
                    "kind": "argument",
                    "text": "感谢审稿人对结论适用范围的关注。我们理解该条意见的依据 "
                            "[EV-03]，但本文已覆盖的条件组合与尚未覆盖的组合并不相同，"
                            "因此我们不接受该条外推建议，并在局限性一节说明这一范围限制。",
                    "citations": ["EV-03"],
                    "change_location": "4.2",
                    "commitment_ids": ["CM-C-04-001"],
                    "section_title": "回应 C-04",
                },
                {
                    "entry_id": "RS-05",
                    "comment_id": "C-05",
                    "reviewer_id": "R-3",
                    "kind": "argument",
                    "text": "感谢审稿人关于校正口径的提醒。根据统计部分的登记内容，"
                            "我们保留现有校正方式的写法，并按建议补充其定义说明 [EV-04]，"
                            "我们同意在该处补充说明。",
                    "citations": ["EV-04"],
                    "change_location": "5.1",
                    "commitment_ids": [],
                    "section_title": "回应 C-05",
                },
                {
                    "entry_id": "RS-06",
                    "comment_id": "C-06",
                    "reviewer_id": "R-3",
                    "kind": "action",
                    "text": "感谢审稿人指出的编号错位。我们已按要求修订附录清单，"
                            "逐条对齐正文引用编号 [EV-04]。",
                    "citations": [],
                    "change_location": "5.2",
                    "commitment_ids": [],
                    "section_title": "回应 C-06",
                },
            ],
            "commitments": [
                {
                    "commitment_id": "CM-C-01-001",
                    "comment_id": "C-01",
                    "statement": "合成承诺一：在方法节补充对照条件与补做口径。",
                    "requested_experiment": "对照条件补做",
                    "protocol_ref": "056",
                },
                {
                    "commitment_id": "CM-C-02-001",
                    "comment_id": "C-02",
                    "statement": "合成承诺二：补写读数逐点核对说明。",
                    "requested_experiment": "读数逐点重算",
                    "protocol_ref": "056",
                },
                {
                    "commitment_id": "CM-C-04-001",
                    "comment_id": "C-04",
                    "statement": "合成承诺三：在局限性一节说明结论的适用范围。",
                    "requested_experiment": "适用范围重算",
                    "protocol_ref": "056",
                },
            ],
            "supplementary_records": [
                {
                    "record_id": "SE-01",
                    "commitment_ids": ["CM-C-01-001"],
                    "experiment_name": "对照条件补做",
                    "status": "success",
                    "summary": "合成执行记录：对照条件补做已按冻结协议完成。",
                    "protocol_ref": "056",
                },
                {
                    "record_id": "SE-02",
                    "commitment_ids": ["CM-C-02-001"],
                    "experiment_name": "读数逐点重算",
                    "status": "failed",
                    "summary": "合成执行记录：读数重算在受限条件下中断，"
                               "已登记失败原因。",
                    "protocol_ref": "056",
                },
                {
                    "record_id": "SE-03",
                    "commitment_ids": ["CM-C-04-001"],
                    "experiment_name": "适用范围重算",
                    "status": "incomplete",
                    "summary": "合成执行记录：适用范围重算只完成了第一轮，"
                               "已登记未完成说明。",
                    "protocol_ref": "056",
                },
            ],
            "sources": [
                {"source_id": "EV-01", "kind": "稿件数据",
                 "locator": "3.1 表 1", "note": "合成出处：对照条件读数登记。"},
                {"source_id": "EV-02", "kind": "计算脚本",
                 "locator": "附录 B", "note": "合成出处：读数重算脚本。"},
                {"source_id": "EV-03", "kind": "外部文献",
                 "locator": "参考文献清单", "note": "合成出处：适用范围既有说法。"},
                {"source_id": "EV-04", "kind": "稿件数据",
                 "locator": "5.2 附录清单", "note": "合成出处：附录编号登记。"},
            ],
            "supervisor_reviews": [
                {"review_id": "SR-01", "comment_id": "C-01", "verdict": "通过",
                 "requirement": "合成修改要求一：语气与出处均符合要求。",
                 "tone_score": 86, "reviewed_at": "2026-02-20T09:00:00+00:00",
                 "reviewer": "synthetic-supervisor"},
                {"review_id": "SR-02", "comment_id": "C-02", "verdict": "通过",
                 "requirement": "合成修改要求二：保留逐点核对说明即可。",
                 "tone_score": 84, "reviewed_at": "2026-02-20T09:10:00+00:00",
                 "reviewer": "synthetic-supervisor"},
                {"review_id": "SR-03", "comment_id": "C-03",
                 "verdict": "已按要求修订",
                 "requirement": "合成修改要求三：补充边界说明后即可。",
                 "tone_score": 80, "reviewed_at": "2026-02-20T09:20:00+00:00",
                 "reviewer": "synthetic-supervisor"},
                {"review_id": "SR-04", "comment_id": "C-04", "verdict": "通过",
                 "requirement": "合成修改要求四：保留有理有据的不同意见写法。",
                 "tone_score": 80, "reviewed_at": "2026-02-20T09:30:00+00:00",
                 "reviewer": "synthetic-supervisor"},
                {"review_id": "SR-05", "comment_id": "C-05", "verdict": "通过",
                 "requirement": "合成修改要求五：补充定义说明即可。",
                 "tone_score": 85, "reviewed_at": "2026-02-20T09:40:00+00:00",
                 "reviewer": "synthetic-supervisor"},
                {"review_id": "SR-06", "comment_id": "C-06", "verdict": "通过",
                 "requirement": "合成修改要求六：编号对齐后可提交。",
                 "tone_score": 65, "reviewed_at": "2026-02-20T09:50:00+00:00",
                 "reviewer": "synthetic-supervisor"},
            ],
        }

    # ---- A. 文本内核（已知参考值） ----
    cases.append(_case("levenshtein_known", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_equal", levenshtein("same", "same"), 0))
    cases.append(_case("levenshtein_empty_left", levenshtein("", "abc"), 3))
    cases.append(_case("jaro_winkler_martha",
                       _round(jaro_winkler("MARTHA", "MARHTA"), 4), 0.9611))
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
                       normalize_key("C-01"), "c01"))
    cases.append(_case("tokenize_mixed",
                       tokenize("Synth 作者 A"),
                       ["synth", "作", "者", "a"]))
    cases.append(_case("sha256_text_known",
                       sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb4"
                       + "10ff61f20015ad"))
    cases.append(_case("sha256_obj_key_order_invariant",
                       sha256_obj({"a": 1, "b": 2}) == sha256_obj(
                           {"b": 2, "a": 1}), True))
    cases.append(_case("sha256_hex_pattern",
                       bool(SHA256_HEX_RE.match(sha256_text("abc"))), True))
    cases.append(_case("text_length_counts_chars",
                       text_length("合成 承诺"), 5))
    cases.append(_case("text_length_collapses_inner_space",
                       text_length("合成   承诺"), 5))
    cases.append(_case("split_sentences_count",
                       len(split_sentences("第一句。第二句！第三句？")), 3))
    cases.append(_case("split_clauses_count",
                       len(split_clauses("甲，乙、丙")), 3))
    cases.append(_case("find_term_positions_count",
                       len(find_term_positions("荒谬与荒谬", "荒谬")), 2))
    cases.append(_case("bracket_citation_extracted",
                       extract_bracket_citations("见 [EV-01] 与 [EV-02]"),
                       ["EV-01", "EV-02"]))
    cases.append(_case("bracket_citation_dedup",
                       extract_bracket_citations("[EV-01] [EV-01]"),
                       ["EV-01"]))
    cases.append(_case("flatten_mapping_nested",
                       flatten_mapping({"a": {"b": 1}}), {"a.b": 1}))

    # ---- B. 数值内核（已知参考值） ----
    cases.append(_case("mean_known", _round(mean([1, 2, 3, 4]), 6), 2.5))
    cases.append(_case("sample_variance_known",
                       _round(sample_variance([1, 2, 3, 4]), 6), 1.666667))
    cases.append(_case("sample_variance_reference_set",
                       _round(sample_variance([2, 4, 4, 4, 5, 5, 7, 9]), 6),
                       4.571429))
    cases.append(_case("sample_stdev_known",
                       _round(sample_stdev([1, 2, 3, 4]), 6), 1.290994))
    cases.append(_case("standard_error_known",
                       _round(standard_error([1, 2, 3, 4]), 6), 0.645497))
    cases.append(_case("median_odd", median([3, 1, 2]), 2.0))
    cases.append(_case("median_even", median([4, 1, 3, 2]), 2.5))
    cases.append(_case("quantile_linear_known",
                       _round(quantile_linear([1, 2, 3, 4], 0.5), 6), 2.5))
    cases.append(_case("quantile_linear_zero",
                       quantile_linear([1, 2, 3, 4], 0.0), 1.0))
    cases.append(_case("interquartile_range_known",
                       _round(interquartile_range([1, 2, 3, 4, 5, 6, 7, 8]), 6),
                       3.5))
    cases.append(_case("coefficient_of_variation_known",
                       _round(coefficient_of_variation([80, 85, 90]), 6),
                       _round(sample_stdev([80, 85, 90]) / 85.0, 6)))
    cases.append(_case("normal_cdf_known",
                       _round(normal_cdf(1.96), 7), 0.9750021))
    cases.append(_case("normal_cdf_zero", _round(normal_cdf(0.0), 6), 0.5))
    cases.append(_case("student_t_cdf_zero",
                       _round(student_t_cdf(0.0, 7), 6), 0.5))
    cases.append(_case("t_critical_df10",
                       _round(t_critical(10), 6), 2.228139))
    cases.append(_case("t_critical_df1",
                       _round(t_critical(1), 6), 12.706205))
    cases.append(_case("t_critical_df30",
                       _round(t_critical(30), 6), 2.042272))
    cases.append(_case("regularized_incomplete_beta_half",
                       _round(regularized_incomplete_beta(0.5, 0.5, 0.5), 6),
                       0.5))
    cases.append(_case("regularized_incomplete_beta_zero",
                       regularized_incomplete_beta(2.0, 3.0, 0.0), 0.0))
    cases.append(_case("regularized_incomplete_beta_one",
                       regularized_incomplete_beta(2.0, 3.0, 1.0), 1.0))
    cases.append(_case("chi2_sf_known_df1",
                       _round(chi2_sf(3.84146, 1), 5), 0.05))
    cases.append(_case("chi2_sf_known_df2",
                       _round(chi2_sf(5.99146, 2), 5), 0.05))
    cases.append(_case("chi2_sf_known_df3",
                       _round(chi2_sf(7.81473, 3), 5), 0.05))
    cases.append(_case("chi2_uniform_statistic_known",
                       _round(chi2_uniform_statistic([4, 4, 4])[0], 6), 0.0))
    cases.append(_case("chi2_uniform_degrees_known",
                       chi2_uniform_statistic([4, 3, 3])[1], 2))
    cases.append(_case("shannon_entropy_uniform",
                       _round(shannon_entropy([2, 2]), 6), 1.0))
    cases.append(_case("shannon_entropy_single",
                       _round(shannon_entropy([5]), 6), 0.0))
    cases.append(_case("shannon_entropy_empty",
                       _round(shannon_entropy([]), 6), 0.0))
    cases.append(_case("wilson_interval_known_lower",
                       _round(wilson_interval(8, 10)[0], 4), 0.4902))
    cases.append(_case("wilson_interval_known_upper",
                       _round(wilson_interval(8, 10)[1], 4), 0.9433))
    cases.append(_case("wilson_interval_zero_total",
                       wilson_interval(0, 0), (0.0, 0.0, 0.0)))
    cases.append(_case("safe_ratio_zero_denominator", _safe_ratio(3, 0), 0.0))

    # ---- C. 枚举归一化 ----
    cases.append(_case("entry_alias_argument",
                       ENTRY_ALIASES[normalize_key("论证")], ENTRY_ARGUMENT))
    cases.append(_case("entry_alias_action",
                       ENTRY_ALIASES[normalize_key("action")], ENTRY_ACTION))
    cases.append(_case("entry_alias_unknown_absent",
                       "不存在的类别" in ENTRY_ALIASES, False))
    cases.append(_case("entry_label_known",
                       ENTRY_LABELS[ENTRY_ARGUMENT], "论证"))
    cases.append(_case("exec_status_alias_failed",
                       EXEC_STATUS_ALIASES[normalize_key("失败")], EXEC_FAILED))
    cases.append(_case("exec_status_alias_incomplete",
                       EXEC_STATUS_ALIASES[normalize_key("partial")],
                       EXEC_INCOMPLETE))
    cases.append(_case("exec_status_alias_unknown_absent",
                       "不存在" in EXEC_STATUS_ALIASES, False))
    cases.append(_case("review_verdict_alias_pass",
                       REVIEW_VERDICT_ALIASES[normalize_key("通过")],
                       REVIEW_PASS))
    cases.append(_case("review_verdict_alias_revised",
                       REVIEW_VERDICT_ALIASES[normalize_key("已按要求修订")],
                       REVIEW_REVISED))
    cases.append(_case("review_verdict_alias_needs",
                       REVIEW_VERDICT_ALIASES[normalize_key("需再修改")],
                       REVIEW_NEEDS_REVISION))
    cases.append(_case("review_closed_verdicts_two",
                       len(REVIEW_CLOSED_VERDICTS), 2))
    cases.append(_case("closure_label_known",
                       CLOSURE_LABELS[CLOSURE_OPEN],
                       "未闭环（没有任何执行记录）"))
    cases.append(_case("closure_order_has_four_states",
                       len(CLOSURE_ORDER), 4))
    cases.append(_case("tone_weight_max_is_hundred", TONE_WEIGHT_MAX, 100))
    cases.append(_case("artifact_md_from_spec", ARTIFACT_MD,
                       "095_response_final.md"))
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))

    # ---- D. 数据模型往返 ----
    pack = make_pack()
    parsed = parse_input(pack)
    cases.append(_case("parse_entry_count", len(parsed["entries"]), 6))
    cases.append(_case("parse_commitment_count",
                       len(parsed["commitments"]), 3))
    cases.append(_case("parse_record_count", len(parsed["records"]), 3))
    cases.append(_case("parse_source_count", len(parsed["sources"]), 4))
    cases.append(_case("parse_review_count", len(parsed["reviews"]), 6))
    cases.append(_case("parse_synthetic_flag", parsed["synthetic"], True))
    cases.append(_case("parse_notice_kept", parsed["notice"], SELFTEST_NOTICE))
    cases.append(_case("entry_roundtrip",
                       LetterEntry.from_dict(
                           parsed["entries"][0].to_dict()).to_dict(),
                       parsed["entries"][0].to_dict()))
    cases.append(_case("commitment_roundtrip",
                       CommitmentItem.from_dict(
                           parsed["commitments"][0].to_dict()).to_dict(),
                       parsed["commitments"][0].to_dict()))
    cases.append(_case("record_roundtrip",
                       SupplementaryRecord.from_dict(
                           parsed["records"][0].to_dict()).to_dict(),
                       parsed["records"][0].to_dict()))
    cases.append(_case("source_roundtrip",
                       SourceRecord.from_dict(
                           parsed["sources"][0].to_dict()).to_dict(),
                       parsed["sources"][0].to_dict()))
    cases.append(_case("review_roundtrip",
                       SupervisorReview.from_dict(
                           parsed["reviews"][0].to_dict()).to_dict(),
                       parsed["reviews"][0].to_dict()))
    cases.append(_case("tone_profile_roundtrip",
                       ToneProfile.from_dict(
                           ToneProfile(entry_id="RS-01",
                                       tone_score=85).to_dict()).to_dict(),
                       ToneProfile(entry_id="RS-01", tone_score=85).to_dict()))
    cases.append(_case("provenance_roundtrip",
                       ProvenanceVerdict.from_dict(
                           ProvenanceVerdict(entry_id="RS-01",
                                            source_ok=True).to_dict()
                       ).to_dict(),
                       ProvenanceVerdict(entry_id="RS-01",
                                         source_ok=True).to_dict()))
    cases.append(_case("closure_row_roundtrip",
                       ClosureRow.from_dict(
                           ClosureRow(commitment_id="CM-01",
                                      closure_state=CLOSURE_SUCCESS
                                      ).to_dict()).to_dict(),
                       ClosureRow(commitment_id="CM-01",
                                  closure_state=CLOSURE_SUCCESS).to_dict()))
    cases.append(_case("review_closure_roundtrip",
                       ReviewClosureRow.from_dict(
                           ReviewClosureRow(review_id="SR-01",
                                            closed=True).to_dict()).to_dict(),
                       ReviewClosureRow(review_id="SR-01",
                                        closed=True).to_dict()))
    cases.append(_case("tone_finding_roundtrip",
                       ToneFinding.from_dict(
                           ToneFinding(entry_id="RS-01",
                                       term="胡说").to_dict()).to_dict(),
                       ToneFinding(entry_id="RS-01", term="胡说").to_dict()))

    # ---- E. 正常分支：四道终检全部通过 ----
    bundle = build_bundle(parsed, generated_at="2026-02-21T00:00:00+00:00",
                          data_origin=DATA_ORIGIN_SELFTEST)
    summary = bundle["summary"]
    profiles = bundle["profiles"]
    verdicts = bundle["verdicts"]
    closure = bundle["closure"]
    review_rows = bundle["review_closure"]
    profile_index = {item.entry_id: item for item in profiles}
    verdict_index = {item.entry_id: item for item in verdicts}
    closure_index = {item.commitment_id: item for item in closure}
    review_index = {item.review_id: item for item in review_rows}
    cases.append(_case("bundle_gate_all_true", summary["gate_all"], True))
    cases.append(_case("bundle_gate_tone", summary["gate_tone"], True))
    cases.append(_case("bundle_gate_provenance",
                       summary["gate_provenance"], True))
    cases.append(_case("bundle_gate_commitment",
                       summary["gate_commitment"], True))
    cases.append(_case("bundle_gate_review", summary["gate_review"], True))
    cases.append(_case("bundle_adversarial_total_zero",
                       summary["adversarial_hit_total"], 0))
    cases.append(_case("bundle_argument_total",
                       summary["argument_entry_total"], 4))
    cases.append(_case("bundle_argument_source_ratio",
                       summary["argument_source_ratio"], 1.0))
    cases.append(_case("bundle_courtesy_ratio", summary["courtesy_ratio"], 1.0))
    cases.append(_case("bundle_closure_ratio", summary["closure_ratio"], 1.0))
    cases.append(_case("bundle_review_closure_ratio",
                       summary["review_closure_ratio"], 1.0))
    cases.append(_case("bundle_blocking_issue_zero",
                       summary["blocking_issue_total"], 0))
    cases.append(_case("bundle_tone_score_min",
                       summary["tone_score_min"], 65))
    cases.append(_case("bundle_tone_score_max",
                       summary["tone_score_max"], 85))
    cases.append(_case("bundle_tone_score_mean",
                       summary["tone_score_mean"], 80.0))
    cases.append(_case("bundle_tone_dispersion_known",
                       _round(summary["tone_score_stdev"], 6),
                       _round(sample_stdev([85, 85, 80, 80, 85, 65]), 6)))
    cases.append(_case("bundle_tone_range_known",
                       summary["tone_score_range"], 20.0))
    cases.append(_case("bundle_closure_cm01_success",
                       closure_index["CM-C-01-001"].closure_state,
                       CLOSURE_SUCCESS))
    cases.append(_case("bundle_closure_cm02_failure",
                       closure_index["CM-C-02-001"].closure_state,
                       CLOSURE_WITH_FAILURE))
    cases.append(_case("bundle_closure_cm04_incomplete",
                       closure_index["CM-C-04-001"].closure_state,
                       CLOSURE_WITH_INCOMPLETE))
    cases.append(_case("bundle_closure_failure_count",
                       closure_index["CM-C-02-001"].failed_total, 1))
    cases.append(_case("bundle_ledger_ok", bundle["ledger_check"]["ok"], True))
    cases.append(_case("bundle_ledger_length",
                       bundle["ledger_check"]["length"], 6))
    cases.append(_case("bundle_fingerprint_length",
                       len(bundle["fingerprint"]), 64))
    cases.append(_case("bundle_recompute_ok",
                       recompute_bundle(parsed, bundle["config"],
                                        bundle)["ok"], True))
    cases.append(_case("bundle_source_kinds_registered",
                       sorted(bundle["source_distribution"]["kinds"]),
                       sorted(["稿件数据", "计算脚本", "外部文献"])))
    cases.append(_case("bundle_source_entropy_positive",
                       bundle["source_distribution"]["entropy_bits"] > 0, True))

    # ---- F. 语气终检：命中对抗性措辞 ----
    hostile_pack = _deep_copy(pack)
    hostile_pack["entries"][0]["text"] = (
        "你们这个做法明显错误，根本是胡说，我们拒绝进一步解释。")
    hostile = build_bundle(parse_input(hostile_pack))
    hostile_profile = {item.entry_id: item
                       for item in hostile["profiles"]}["RS-01"]
    cases.append(_case("tone_hit_detected",
                       len(hostile_profile.adversarial_terms) >= 3, True))
    cases.append(_case("tone_hit_code",
                       any(item["code"] == CODE_TONE_ADVERSARIAL
                           for item in hostile["issues"]), True))
    cases.append(_case("tone_hit_gate_fails",
                       hostile["summary"]["gate_tone"], False))
    cases.append(_case("tone_hit_score_penalized",
                       hostile_profile.tone_score < 60, True))
    cases.append(_case("tone_hit_blocking_issue",
                       hostile["summary"]["blocking_issue_total"] >= 1, True))
    cases.append(_case("tone_hit_reported_in_summary",
                       hostile["summary"]["adversarial_hit_total"] >= 3, True))

    # ---- G. 语气终检：离散度过大 ----
    dispersed_pack = _deep_copy(pack)
    dispersed_pack["entries"][0]["text"] = "回应条目甲。"
    dispersed_pack["entries"][1]["text"] = "回应条目乙。"
    dispersed_pack["entries"][2]["text"] = "回应条目丙。"
    dispersed = build_bundle(parse_input(dispersed_pack))
    cases.append(_case("tone_dispersion_detected",
                       dispersed["summary"]["tone_score_stdev"] > 12.0, True))
    cases.append(_case("tone_dispersion_gate_fails",
                       dispersed["summary"]["gate_tone"], False))
    cases.append(_case("tone_dispersion_code_present",
                       any(item["code"] == CODE_TONE_DISPERSION_HIGH
                           for item in dispersed["issues"]), True))
    cases.append(_case("tone_dispersion_computed",
                       _round(bundle["dispersion"]["stdev"], 6),
                       _round(tone_dispersion([85, 85, 80, 80, 85, 65])
                              ["stdev"], 6)))

    # ---- H. 论证出处终检：论证条目缺出处 ----
    missing_pack = _deep_copy(pack)
    missing_pack["entries"][0]["citations"] = []
    missing_pack["entries"][0]["text"] = (
        "感谢审稿人指出对照条件设置缺失的问题。根据登记的实验设置，"
        "本轮修订已在方法节补充对照条件与补做口径，我们接受该条建议。")
    missing = build_bundle(parse_input(missing_pack))
    missing_verdict = {item.entry_id: item
                       for item in missing["verdicts"]}["RS-01"]
    cases.append(_case("argument_missing_source_flagged",
                       missing_verdict.source_ok, False))
    cases.append(_case("argument_missing_code",
                       any(item["code"] == CODE_ARGUMENT_NO_SOURCE
                           for item in missing["issues"]), True))
    cases.append(_case("argument_missing_gate_fails",
                       missing["summary"]["gate_provenance"], False))
    cases.append(_case("argument_missing_ratio",
                       _round(missing["summary"]["argument_source_ratio"], 6),
                       0.75))

    # ---- I. 论证出处终检：引用未登记出处 ----
    unknown_pack = _deep_copy(pack)
    unknown_pack["entries"][1]["citations"] = ["EV-99"]
    unknown = build_bundle(parse_input(unknown_pack))
    unknown_verdict = {item.entry_id: item
                       for item in unknown["verdicts"]}["RS-02"]
    cases.append(_case("unregistered_source_detected",
                       unknown_verdict.unregistered, ["EV-99"]))
    cases.append(_case("unregistered_source_code",
                       any(item["code"] == CODE_ARGUMENT_UNKNOWN_SOURCE
                           for item in unknown["issues"]), True))
    cases.append(_case("unregistered_source_gate_fails",
                       unknown["summary"]["gate_provenance"], False))

    # ---- J. 论证出处终检：正文悬空引用 ----
    dangling_pack = _deep_copy(pack)
    dangling_pack["entries"][5]["text"] = (
        "感谢审稿人指出的编号错位。我们已按要求修订附录清单，"
        "逐条对齐正文引用编号 [EV-77]。")
    dangling = build_bundle(parse_input(dangling_pack))
    dangling_verdict = {item.entry_id: item
                        for item in dangling["verdicts"]}["RS-06"]
    cases.append(_case("dangling_citation_detected",
                       dangling_verdict.dangling_bracket_citations,
                       ["EV-77"]))
    cases.append(_case("dangling_citation_code",
                       any(item["code"] == CODE_DANGLING_BRACKET_CITATION
                           for item in dangling["issues"]), True))
    cases.append(_case("dangling_citation_gate_fails",
                       dangling["summary"]["gate_provenance"], False))

    # ---- K. 承诺闭环：承诺无执行记录 ----
    open_pack = _deep_copy(pack)
    open_pack["supplementary_records"] = [
        row for row in open_pack["supplementary_records"]
        if row["record_id"] != "SE-03"]
    opened = build_bundle(parse_input(open_pack))
    opened_index = {item.commitment_id: item for item in opened["closure"]}
    cases.append(_case("commitment_open_state",
                       opened_index["CM-C-04-001"].closure_state,
                       CLOSURE_OPEN))
    cases.append(_case("commitment_open_code",
                       CODE_COMMITMENT_OPEN
                       in opened_index["CM-C-04-001"].issue_codes, True))
    cases.append(_case("commitment_open_total",
                       opened["summary"]["open_total"], 1))
    cases.append(_case("commitment_open_ratio",
                       _round(opened["summary"]["closure_ratio"], 6),
                       0.666667))
    cases.append(_case("commitment_open_gate_fails",
                       opened["summary"]["gate_commitment"], False))
    cases.append(_case("commitment_open_still_listed",
                       len(opened["closure"]), 3))

    # ---- L. 承诺闭环：执行失败同样算作有记录 ----
    cases.append(_case("failed_record_counts_as_recorded",
                       closure_index["CM-C-02-001"].closure_state
                       != CLOSURE_OPEN, True))
    cases.append(_case("failed_record_closure_ratio_kept",
                       summary["closure_ratio"], 1.0))
    cases.append(_case("incomplete_record_counts_as_recorded",
                       closure_index["CM-C-04-001"].closure_state
                       != CLOSURE_OPEN, True))

    # ---- M. 执行记录引用未知承诺 ----
    unknown_ref_pack = _deep_copy(pack)
    unknown_ref_pack["supplementary_records"][0]["commitment_ids"] = ["CM-99"]
    unknown_ref = build_bundle(parse_input(unknown_ref_pack))
    cases.append(_case("unknown_commitment_ref_code",
                       any(item["code"] == CODE_RECORD_UNKNOWN_COMMITMENT
                           for item in unknown_ref["issues"]), True))
    cases.append(_case("unknown_commitment_ref_blocking",
                       unknown_ref["summary"]["blocking_issue_total"] >= 1,
                       True))

    # ---- N. 导师审阅意见闭环 ----
    cases.append(_case("review_pass_closed",
                       review_index["SR-01"].closed, True))
    cases.append(_case("review_revised_closed",
                       review_index["SR-03"].closed, True))
    review_open_pack = _deep_copy(pack)
    review_open_pack["supervisor_reviews"][0]["verdict"] = "需再修改"
    review_open = build_bundle(parse_input(review_open_pack))
    review_open_index = {item.review_id: item
                         for item in review_open["review_closure"]}
    cases.append(_case("review_open_flagged",
                       review_open_index["SR-01"].closed, False))
    cases.append(_case("review_open_code",
                       CODE_REVIEW_NOT_CLOSED
                       in review_open_index["SR-01"].issue_codes, True))
    cases.append(_case("review_open_gate_fails",
                       review_open["summary"]["gate_review"], False))
    cases.append(_case("review_open_ratio",
                       _round(review_open["summary"]["review_closure_ratio"], 6),
                       0.833333))
    dangling_review_pack = _deep_copy(pack)
    dangling_review_pack["supervisor_reviews"][0]["comment_id"] = "C-99"
    dangling_review = build_bundle(parse_input(dangling_review_pack))
    dangling_review_index = {item.review_id: item
                             for item in dangling_review["review_closure"]}
    cases.append(_case("review_without_entry_flagged",
                       dangling_review_index["SR-01"].entry_found, False))
    cases.append(_case("review_without_entry_code",
                       CODE_REVIEW_WITHOUT_ENTRY
                       in dangling_review_index["SR-01"].issue_codes, True))

    # ---- O. 审阅语气评分与复算得分的偏差登记 ----
    mismatch_pack = _deep_copy(pack)
    mismatch_pack["supervisor_reviews"][0]["tone_score"] = 10
    mismatch = build_bundle(parse_input(mismatch_pack))
    mismatch_index = {item.review_id: item
                      for item in mismatch["review_closure"]}
    cases.append(_case("review_tone_delta_computed",
                       _round(mismatch_index["SR-01"].tone_score_delta, 4),
                       _round(10 - 85, 4)))
    cases.append(_case("review_tone_mismatch_code",
                       CODE_REVIEW_TONE_MISMATCH
                       in mismatch_index["SR-01"].issue_codes, True))
    cases.append(_case("review_tone_mismatch_is_warning",
                       any(item["code"] == CODE_REVIEW_TONE_MISMATCH
                           and item["severity"] == SEVERITY_WARNING
                           for item in mismatch["issues"]), True))

    # ---- P. 台账与篡改检测 ----
    ledger_rows = bundle["ledger"]
    cases.append(_case("ledger_row_count", len(ledger_rows), 6))
    cases.append(_case("ledger_seq_continuous",
                       [row["seq"] for row in ledger_rows],
                       list(range(1, 7))))
    cases.append(_case("ledger_chain_contiguous",
                       all(ledger_rows[index]["prev_hash"]
                           == ledger_rows[index - 1]["entry_hash"]
                           for index in range(1, len(ledger_rows))), True))
    tampered = _deep_copy(ledger_rows)
    tampered[0]["tone_score"] = 1
    cases.append(_case("ledger_detects_tamper",
                       verify_ledger(tampered)["ok"], False))
    cases.append(_case("ledger_tamper_reports_mismatch",
                       len(verify_ledger(tampered)["mismatches"]) >= 1, True))
    cases.append(_case("ledger_untampered_ok",
                       verify_ledger(ledger_rows)["ok"], True))

    # ---- Q. 上游记录 ----
    cross_absent = cross_check_upstream({}, 6)
    cases.append(_case("cross_unavailable_not_verifiable",
                       cross_absent["verifiable"], False))
    cross_present = cross_check_upstream({
        "upstream_093": {"available": True},
        "upstream_094": {"available": True},
    }, 6)
    cases.append(_case("cross_available_verifiable",
                       cross_present["verifiable"], True))
    cases.append(_case("cross_entry_total", cross_present["entry_total"], 6))

    # ---- Q2. 上游产物的两种形态（单文件 / 目录）都要如实统计 ----
    import tempfile
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_root = _Path(tmp_dir)
        single = tmp_root / "single.md"
        single.write_bytes(b"# Title\nbody line\n")
        single_view = describe_upstream_path(single)
        cases.append(_case("upstream_single_file_count",
                           single_view["file_count"], 1))
        cases.append(_case("upstream_single_heading_count",
                           single_view["heading_total"], 1))
        cases.append(_case("upstream_single_sha_length",
                           len(single_view["sha256"]), 64))
        cases.append(_case("upstream_single_sha_known",
                           single_view["sha256"],
                           "ee42ef99ce39e66069a0bd62e025b352"
                           "0773ef08854536d10dd131f1d998d4c6"))
        folder = tmp_root / "bundle"
        folder.mkdir()
        (folder / "a.md").write_text("# 甲\n内容\n", encoding="utf-8")
        (folder / "b.json").write_text("{\"k\": 1}\n", encoding="utf-8")
        dir_view = describe_upstream_path(folder)
        cases.append(_case("upstream_dir_file_count",
                           dir_view["file_count"], 2))
        cases.append(_case("upstream_dir_heading_count",
                           dir_view["heading_total"], 1))
        cases.append(_case("upstream_dir_sha_length",
                           len(dir_view["sha256"]), 64))
        cases.append(_case("upstream_dir_size_positive",
                           dir_view["size_bytes"] > 0, True))
        cases.append(_case("upstream_dir_sha_differs_from_file",
                           dir_view["sha256"] != single_view["sha256"], True))

    # ---- R. 产物渲染 ----
    markdown = render_report(
        parsed, bundle["entries"], profiles, verdicts, closure, review_rows,
        summary, bundle["issues"], bundle["upstream"], bundle["ledger_check"],
        bundle["dispersion"], bundle["source_distribution"],
        bundle["fingerprint"], bundle["generated_at"], DATA_ORIGIN_SELFTEST)
    cases.append(_case("markdown_has_title",
                       "# 095 回复信终稿" in markdown, True))
    cases.append(_case("markdown_has_letter_section",
                       "回复信终稿正文" in markdown, True))
    cases.append(_case("markdown_has_tone_section",
                       "语气终检" in markdown, True))
    cases.append(_case("markdown_has_provenance_section",
                       "论证出处终检" in markdown, True))
    cases.append(_case("markdown_has_closure_section",
                       "承诺闭环表" in markdown, True))
    cases.append(_case("markdown_has_review_section",
                       "导师审阅意见闭环表" in markdown, True))
    cases.append(_case("markdown_has_gate_section",
                       "四道终检总表" in markdown, True))
    cases.append(_case("markdown_lists_all_entries",
                       all(item["entry_id"] in markdown
                           for item in pack["entries"]), True))
    cases.append(_case("markdown_lists_all_commitments",
                       all(item["commitment_id"] in markdown
                           for item in pack["commitments"]), True))
    cases.append(_case("markdown_lists_all_reviews",
                       all(item["review_id"] in markdown
                           for item in pack["supervisor_reviews"]), True))
    cases.append(_case("markdown_has_tone_tag", TONE_TAG in markdown, True))
    cases.append(_case("markdown_has_provenance_tag",
                       PROVENANCE_TAG in markdown, True))
    cases.append(_case("markdown_has_closure_tag",
                       CLOSURE_TAG in markdown, True))
    cases.append(_case("markdown_has_review_tag", REVIEW_TAG in markdown, True))
    cases.append(_case("markdown_has_upstream_tag",
                       UPSTREAM_AVAILABILITY_TAG in markdown, True))
    cases.append(_case("markdown_has_no_fabrication_tag",
                       NO_FABRICATION_TAG in markdown, True))
    cases.append(_case("markdown_free_of_reserved_markers",
                       bool(PLACEHOLDER_RE.search(markdown)), False))
    cases.append(_case("markdown_carries_entry_text_verbatim",
                       pack["entries"][0]["text"] in markdown, True))
    payload = render_summary_payload(
        parsed, bundle["entries"], profiles, verdicts, closure, review_rows,
        summary, bundle["issues"], bundle["upstream"], bundle["ledger"],
        bundle["ledger_check"], bundle["dispersion"],
        bundle["source_distribution"], bundle["fingerprint"],
        bundle["generated_at"], DATA_ORIGIN_SELFTEST)
    cases.append(_case("json_entry_rows", len(payload["entries"]), 6))
    cases.append(_case("json_profile_rows", len(payload["tone_profiles"]), 6))
    cases.append(_case("json_provenance_rows", len(payload["provenance"]), 6))
    cases.append(_case("json_closure_rows", len(payload["closure"]), 3))
    cases.append(_case("json_review_closure_rows",
                       len(payload["review_closure"]), 6))
    cases.append(_case("json_ledger_rows", len(payload["ledger"]), 6))
    cases.append(_case("json_has_disclaimers",
                       len(payload["disclaimers"]) >= 6, True))
    cases.append(_case("json_fingerprint_length", len(payload["fingerprint"]), 64))
    cases.append(_case("json_gate_all_true", payload["summary"]["gate_all"],
                       True))
    audit_rows = render_audit_rows(bundle["entries"], profiles, verdicts,
                                   review_rows)
    cases.append(_case("audit_csv_row_count", len(audit_rows), 6))
    cases.append(_case("audit_csv_first_entry",
                       audit_rows[0]["entry_id"], "RS-01"))
    cases.append(_case("audit_csv_score_value",
                       audit_rows[0]["tone_score"], 85))
    closure_csv = render_closure_rows(closure)
    cases.append(_case("closure_csv_row_count", len(closure_csv), 3))
    cases.append(_case("closure_csv_failure_row_present",
                       any(row["closure_state"] == CLOSURE_WITH_FAILURE
                           for row in closure_csv), True))
    review_csv = render_review_rows(review_rows)
    cases.append(_case("review_csv_row_count", len(review_csv), 6))
    cases.append(_case("review_csv_all_closed",
                       all(row["closed"] for row in review_csv), True))

    # ---- S. 输入不合规分支 ----
    dup_entry = _deep_copy(pack)
    dup_entry["entries"][1]["entry_id"] = "RS-01"
    cases.append(_expect_raises(
        "duplicate_entry_id_raises", LetterEntryError,
        lambda: parse_input(dup_entry)))
    no_entry_id = _deep_copy(pack)
    no_entry_id["entries"][0].pop("entry_id")
    cases.append(_expect_raises(
        "missing_entry_id_raises", LetterEntryError,
        lambda: parse_input(no_entry_id)))
    empty_text = _deep_copy(pack)
    empty_text["entries"][0]["text"] = ""
    cases.append(_expect_raises(
        "empty_entry_text_raises", ResponseSchemaError,
        lambda: parse_input(empty_text)))
    bad_kind = _deep_copy(pack)
    bad_kind["entries"][0]["kind"] = "某种未定义的类别"
    cases.append(_expect_raises(
        "unknown_entry_kind_raises", LetterEntryError,
        lambda: parse_input(bad_kind)))
    no_comment = _deep_copy(pack)
    no_comment["entries"][0].pop("comment_id")
    cases.append(_expect_raises(
        "missing_entry_comment_raises", LetterEntryError,
        lambda: parse_input(no_comment)))
    no_entries = _deep_copy(pack)
    no_entries.pop("entries")
    cases.append(_expect_raises(
        "missing_entries_raises", ResponseSchemaError,
        lambda: parse_input(no_entries)))
    dup_commitment = _deep_copy(pack)
    dup_commitment["commitments"][1]["commitment_id"] = "CM-C-01-001"
    cases.append(_expect_raises(
        "duplicate_commitment_id_raises", CommitmentIdentityError,
        lambda: parse_input(dup_commitment)))
    no_commitment_id = _deep_copy(pack)
    no_commitment_id["commitments"][0].pop("commitment_id")
    cases.append(_expect_raises(
        "missing_commitment_id_raises", CommitmentIdentityError,
        lambda: parse_input(no_commitment_id)))
    dup_record = _deep_copy(pack)
    dup_record["supplementary_records"][1]["record_id"] = \
        dup_record["supplementary_records"][0]["record_id"]
    cases.append(_expect_raises(
        "duplicate_record_id_raises", CommitmentIdentityError,
        lambda: parse_input(dup_record)))
    dup_review = _deep_copy(pack)
    dup_review["supervisor_reviews"][1]["review_id"] = "SR-01"
    cases.append(_expect_raises(
        "duplicate_review_id_raises", SupervisorReviewError,
        lambda: parse_input(dup_review)))
    no_commitments = _deep_copy(pack)
    no_commitments["commitments"] = []
    cases.append(_expect_raises(
        "empty_commitments_raises", ResponseSchemaError,
        lambda: parse_input(no_commitments)))
    no_sources = _deep_copy(pack)
    no_sources.pop("sources")
    cases.append(_expect_raises(
        "missing_sources_raises", SourceRegistryError,
        lambda: parse_input(no_sources)))
    dup_source = _deep_copy(pack)
    dup_source["sources"][1]["source_id"] = "EV-01"
    cases.append(_expect_raises(
        "duplicate_source_id_raises", SourceRegistryError,
        lambda: parse_input(dup_source)))
    no_source_kind = _deep_copy(pack)
    no_source_kind["sources"][0]["kind"] = ""
    cases.append(_expect_raises(
        "missing_source_kind_raises", SourceRegistryError,
        lambda: parse_input(no_source_kind)))
    no_reviews = _deep_copy(pack)
    no_reviews.pop("supervisor_reviews")
    cases.append(_expect_raises(
        "missing_reviews_raises", SupervisorReviewError,
        lambda: parse_input(no_reviews)))
    bad_verdict = _deep_copy(pack)
    bad_verdict["supervisor_reviews"][0]["verdict"] = "某种无法归一的结论"
    cases.append(_expect_raises(
        "unknown_review_verdict_raises", SupervisorReviewError,
        lambda: parse_input(bad_verdict)))
    no_tone_score = _deep_copy(pack)
    no_tone_score["supervisor_reviews"][0].pop("tone_score")
    cases.append(_expect_raises(
        "missing_review_tone_score_raises", SupervisorReviewError,
        lambda: parse_input(no_tone_score)))
    no_requirement = _deep_copy(pack)
    no_requirement["supervisor_reviews"][0]["requirement"] = ""
    cases.append(_expect_raises(
        "missing_review_requirement_raises", SupervisorReviewError,
        lambda: parse_input(no_requirement)))
    bad_status = _deep_copy(pack)
    bad_status["supplementary_records"][0]["status"] = "某种没定义的状态"
    cases.append(_expect_raises(
        "unknown_record_status_raises", ResponseSchemaError,
        lambda: parse_input(bad_status)))
    bad_root = _deep_copy(pack)
    cases.append(_expect_raises(
        "non_mapping_root_raises", ResponseSchemaError,
        lambda: parse_input([1, 2, 3])))
    bad_threshold = _deep_copy(pack)
    bad_threshold["thresholds"] = {"min_courtesy_ratio": 1.5}
    cases.append(_expect_raises(
        "invalid_ratio_threshold_raises", ResponseSchemaError,
        lambda: build_config(bad_threshold["thresholds"])))
    bad_score_threshold = _deep_copy(pack)
    bad_score_threshold["thresholds"] = {"min_tone_score": 120}
    cases.append(_expect_raises(
        "invalid_score_threshold_raises", ResponseSchemaError,
        lambda: build_config(bad_score_threshold["thresholds"])))
    bad_dispersion_threshold = _deep_copy(pack)
    bad_dispersion_threshold["thresholds"] = {"max_tone_score_dispersion": -1}
    cases.append(_expect_raises(
        "invalid_dispersion_threshold_raises", ResponseSchemaError,
        lambda: build_config(bad_dispersion_threshold["thresholds"])))
    return cases


# ---------------------------------------------------------------------------
# 19. 步骤类
# ---------------------------------------------------------------------------


class Step095(Step):
    """095 response_letter_final：导师审阅后的回复信语气与论证终检。

    requires_human = True：审阅结论、修改要求与语气评分由导师录入；
    本步骤只做四道可复算的终检（语气、论证出处、承诺闭环、审阅意见闭环），
    不代替导师做审阅、不代写论证、不代做实验。
    """

    SPEC_NUM = 95  # 与 steps_data.py 的 num=95 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把 093 的回复信 v1 与 094 的补充实验记录转成可复算的回复信终稿终检："
        "（1）语气终检——对抗性/情绪化措辞按零命中口径扫描（命中一次即判"
        "不合格），并按礼貌/理由/让步/局限/无指责五要素复算每条回应的语气"
        "得分，再计算全体得分的离散度（样本标准差、变异系数、极差、"
        "四分位距），得分低于下限、礼貌覆盖不足或离散度超限即判不通过；"
        "（2）论证出处终检——每条论证条目必须引用已登记出处，引用未登记"
        "出处或正文出现未登记的方括号引用标记一律判论证缺据；"
        "（3）承诺闭环——093 每条承诺都必须在 094 有执行记录，执行成功/"
        "失败/未完成同样算作有记录，无记录的承诺判未闭环并列出，闭环率须"
        "为 100%；（4）导师审阅意见逐条闭环——每条审阅结论须为通过或已按"
        "要求修订，且能对应到回复信条目。产物为回复信终稿 Markdown、结构化"
        "JSON、终检报告 CSV、承诺闭环表 CSV、审阅闭环表 CSV 与终稿条目"
        "哈希链台账。本步不代写回复信正文、不替导师做审阅结论、不伪造"
        "实验读数、不隐藏失败。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.parsed: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.bundle: dict[str, Any] = {}
        self.upstream: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []
        self.recomputed: dict[str, Any] = {}
        self.removed_stale: list[str] = []

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        """装载 -> 终检 -> 写产物。"""
        self.ctx.event("load_input", name=INPUT_NAME, requires_human=True,
                       upstreams=[UPSTREAM_LETTER_V1, UPSTREAM_SUPPLEMENTARY])
        payload, self.config = load_input(self.ctx)
        self.parsed = parse_input(payload)
        self.upstream = read_upstream(self.ctx)
        self.upstream["cross_check"] = cross_check_upstream(
            self.upstream, len(self.parsed["entries"]))
        data_origin = (DATA_ORIGIN_SELFTEST if self.ctx.is_selftest
                       else DATA_ORIGIN_REAL)
        self.bundle = build_bundle(
            self.parsed,
            config=self.config,
            upstream=self.upstream,
            generated_at=io.utc_now_iso(),
            data_origin=data_origin)
        self.selftest_results = self_test()
        return self._write()

    # ---------- 产物写入 ----------
    def _write(self) -> StepResult:
        """写出全部产物并回填结果。"""
        bundle = self.bundle
        if not bundle:
            raise ResponseConsistencyError(
                "回复信终稿终检结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []

        written.append(store.write_csv(
            ARTIFACT_AUDIT_CSV,
            render_audit_rows(bundle["entries"], bundle["profiles"],
                              bundle["verdicts"], bundle["review_closure"]),
            AUDIT_CSV_FIELDS))
        written.append(store.write_csv(
            ARTIFACT_CLOSURE_CSV,
            render_closure_rows(bundle["closure"]),
            CLOSURE_CSV_FIELDS))
        written.append(store.write_csv(
            ARTIFACT_REVIEW_CSV,
            render_review_rows(bundle["review_closure"]),
            REVIEW_CSV_FIELDS))
        written.append(store.write_jsonl(
            ARTIFACT_LEDGER, [dict(item) for item in bundle["ledger"]]))
        written.append(store.write_json(
            ARTIFACT_JSON,
            render_summary_payload(
                bundle["parsed"], bundle["entries"], bundle["profiles"],
                bundle["verdicts"], bundle["closure"], bundle["review_closure"],
                bundle["summary"], bundle["issues"], bundle["upstream"],
                bundle["ledger"], bundle["ledger_check"], bundle["dispersion"],
                bundle["source_distribution"], bundle["fingerprint"],
                bundle["generated_at"], bundle["data_origin"])))
        written.append(store.write_text(
            ARTIFACT_MD,
            render_report(
                bundle["parsed"], bundle["entries"], bundle["profiles"],
                bundle["verdicts"], bundle["closure"], bundle["review_closure"],
                bundle["summary"], bundle["issues"], bundle["upstream"],
                bundle["ledger_check"], bundle["dispersion"],
                bundle["source_distribution"], bundle["fingerprint"],
                bundle["generated_at"], bundle["data_origin"])))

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
            render_verification_payload(bundle["summary"], self.artifact_records,
                                        self.recomputed, self.removed_stale)))

        summary = bundle["summary"]
        return self.ctx.result(
            artifacts=written,
            metrics={
                "entry_total": summary["entry_total"],
                "argument_entry_total": summary["argument_entry_total"],
                "argument_source_ratio": summary["argument_source_ratio"],
                "courtesy_ratio": summary["courtesy_ratio"],
                "adversarial_hit_total": summary["adversarial_hit_total"],
                "tone_score_mean": summary["tone_score_mean"],
                "tone_score_stdev": summary["tone_score_stdev"],
                "tone_score_range": summary["tone_score_range"],
                "commitment_total": summary["commitment_total"],
                "record_total": summary["record_total"],
                "closed_total": summary["closed_total"],
                "open_total": summary["open_total"],
                "closure_ratio": summary["closure_ratio"],
                "review_total": summary["review_total"],
                "review_closed_total": summary["review_closed_total"],
                "review_closure_ratio": summary["review_closure_ratio"],
                "gate_tone": summary["gate_tone"],
                "gate_provenance": summary["gate_provenance"],
                "gate_commitment": summary["gate_commitment"],
                "gate_review": summary["gate_review"],
                "gate_all": summary["gate_all"],
                "blocking_issue_total": summary["blocking_issue_total"],
                "warning_issue_total": summary["warning_issue_total"],
                "source_chi2_p_value":
                    summary["source_kind_distribution"].get("chi2_p_value"),
                "ledger_length": bundle["ledger_check"].get("length", 0),
                "upstream_letter_available": bool(
                    _as_mapping(self.upstream.get(
                        f"upstream_{UPSTREAM_LETTER_V1:03d}")).get(
                            "available")),
                "upstream_supplementary_available": bool(
                    _as_mapping(self.upstream.get(
                        f"upstream_{UPSTREAM_SUPPLEMENTARY:03d}")).get(
                            "available")),
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
                "fingerprint": bundle["fingerprint"],
            },
            note=("回复信终稿终检只做四道可复算的判定：语气零命中扫描与"
                  "得分离散度、论证出处登记核对、承诺闭环（失败与未完成同样"
                  "计为有记录）、导师审阅意见逐条闭环；终稿正文逐字来自"
                  "录入条目，程序没有代写论证、没有替导师做审阅结论、"
                  "没有伪造实验读数。"),
        )

    # ---------- 产物读取 ----------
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

    def _read_jsonl(self, name: str) -> list[dict[str, Any]]:
        try:
            return io.read_jsonl(self.store.resolve(name))
        except (FileNotFoundError, OSError, ValueError):
            return []

    def _verify_from_disk(self) -> dict[str, Any]:
        """从磁盘读回产物并重算关键量（不信任内存中的判断）。"""
        report: dict[str, Any] = {"checks": [], "consistent": False}
        bundle = self.bundle
        if not bundle:
            return report
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MD)
        stored_profiles = [_as_mapping(item) for item
                           in _as_sequence(payload.get("tone_profiles"))]
        fresh = build_bundle(bundle["parsed"], config=bundle["config"])
        recomputed_scores = [item.tone_score for item in fresh["profiles"]]
        stored_scores = [_as_int(item.get("tone_score"), -1)
                         for item in stored_profiles]
        report["checks"].append({
            "name": "tone_scores_match",
            "ok": recomputed_scores == stored_scores,
            "detail": ("从产物读回的语气得分与重新计算一致"
                       if recomputed_scores == stored_scores
                       else "语气得分与重新计算不一致"),
        })
        stored_closure = [_as_mapping(item) for item
                          in _as_sequence(payload.get("closure"))]
        recomputed_states = {row.commitment_id: row.closure_state
                             for row in fresh["closure"]}
        closure_ok = all(
            recomputed_states.get(_as_text(item.get("commitment_id")))
            == item.get("closure_state") for item in stored_closure)
        report["checks"].append({
            "name": "closure_states_match",
            "ok": closure_ok,
            "detail": ("承诺闭环状态与重新计算一致" if closure_ok
                       else "承诺闭环状态与重新计算不一致"),
        })
        recomputed_closure_ratio = fresh["summary"]["closure_ratio"]
        closure_ratio_ok = abs(
            _as_float(_as_mapping(payload.get("summary")).get("closure_ratio"),
                      -1.0) - recomputed_closure_ratio) <= 1e-9
        report["checks"].append({
            "name": "closure_ratio_matches",
            "ok": closure_ratio_ok,
            "detail": (f"复算承诺闭环率 {recomputed_closure_ratio}，"
                       f"产物记录 "
                       f"{_as_mapping(payload.get('summary')).get('closure_ratio')}"),
        })
        recomputed_review_ratio = fresh["summary"]["review_closure_ratio"]
        review_ratio_ok = abs(
            _as_float(
                _as_mapping(payload.get("summary")).get("review_closure_ratio"),
                -1.0) - recomputed_review_ratio) <= 1e-9
        report["checks"].append({
            "name": "review_closure_ratio_matches",
            "ok": review_ratio_ok,
            "detail": (f"复算审阅闭环率 {recomputed_review_ratio}，"
                       f"产物记录 "
                       f"{_as_mapping(payload.get('summary')).get('review_closure_ratio')}"),
        })
        stored_ledger = [_as_mapping(item) for item
                         in _as_sequence(payload.get("ledger"))]
        ledger_check = verify_ledger(stored_ledger)
        report["checks"].append({
            "name": "ledger_recomputed",
            "ok": bool(ledger_check.get("ok")),
            "detail": (f"台账 {ledger_check.get('length')} 条，"
                       f"链头 {(ledger_check.get('head') or '')[:16]}，"
                       f"一致={ledger_check.get('ok')}"),
        })
        report["checks"].append({
            "name": "markdown_carries_tone_tag",
            "ok": TONE_TAG in markdown,
            "detail": "主产物含语气终检标记",
        })
        report["checks"].append({
            "name": "markdown_carries_closure_tag",
            "ok": CLOSURE_TAG in markdown,
            "detail": "主产物含承诺闭环标记",
        })
        audit_csv = self._read_csv(ARTIFACT_AUDIT_CSV)
        report["checks"].append({
            "name": "audit_csv_row_count",
            "ok": len(audit_csv) == len(bundle["entries"]),
            "detail": (f"终检报告 {len(audit_csv)} 行 / 条目 "
                       f"{len(bundle['entries'])} 条"),
        })
        review_csv = self._read_csv(ARTIFACT_REVIEW_CSV)
        report["checks"].append({
            "name": "review_csv_row_count",
            "ok": len(review_csv) == len(bundle["review_closure"]),
            "detail": (f"审阅闭环表 {len(review_csv)} 行 / 审阅记录 "
                       f"{len(bundle['review_closure'])} 条"),
        })
        report["consistent"] = all(item["ok"] for item in report["checks"])
        report["closure_ratio"] = recomputed_closure_ratio
        report["review_closure_ratio"] = recomputed_review_ratio
        report["tone_score_mean"] = fresh["summary"]["tone_score_mean"]
        report["blocking_issue_total"] = fresh["summary"]["blocking_issue_total"]
        return report

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        """≥10 条基于产物内容与真实复算的断言。"""
        return self._checks()

    def _checks(self) -> list[Check]:
        bundle = self.bundle
        if not bundle:
            return [Check(name="bundle_built", passed=False,
                          detail="回复信终稿终检结果未生成，无法核对产物",
                          evidence=ARTIFACT_MD)]
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MD)
        summary = bundle["summary"]
        entries = bundle["entries"]
        closure = bundle["closure"]
        review_rows = bundle["review_closure"]
        checks: list[Check] = []

        # 1. 主产物存在且是真正的 Markdown 文件
        main_path = self.store.resolve(ARTIFACT_MD)
        checks.append(Check(
            name="main_artifact_exists",
            passed=main_path.is_file() and main_path.stat().st_size > 0,
            detail=(f"主产物 {ARTIFACT_MD} "
                    f"{'存在' if main_path.is_file() else '缺失'}，"
                    f"字节数 {main_path.stat().st_size if main_path.is_file() else 0}"),
            evidence=ARTIFACT_MD))

        # 2. 终稿正文逐字来自录入条目（没有程序代写的学术内容）
        missing_text = [item.entry_id for item in entries
                        if item.text not in markdown]
        checks.append(Check(
            name="letter_body_verbatim_from_entries",
            passed=(not missing_text and bool(entries)),
            detail=(f"回复信条目 {len(entries)} 条，未逐字出现在终稿中的 "
                    f"{missing_text}"),
            evidence=ARTIFACT_MD))

        # 3. 语气终检：对抗性措辞零命中
        adversarial_total = summary.get("adversarial_hit_total", 0)
        recomputed_adversarial = sum(len(profile.adversarial_terms)
                                     for profile in bundle["profiles"])
        checks.append(Check(
            name="tone_zero_adversarial_hits",
            passed=(adversarial_total == 0
                    and recomputed_adversarial == 0
                    and bool(entries)),
            detail=(f"对抗性措辞命中：产物记录 {adversarial_total} 次，"
                    f"复算 {recomputed_adversarial} 次（要求零命中）"),
            evidence=ARTIFACT_AUDIT_CSV))

        # 4. 语气得分离散度可由产物复算
        stored_dispersion = _as_mapping(payload.get("tone_dispersion"))
        recomputed_dispersion = bundle["dispersion"]
        dispersion_ok = (
            abs(_as_float(stored_dispersion.get("stdev"), -1.0)
                - _as_float(recomputed_dispersion.get("stdev"), -2.0)) <= 1e-9
            and abs(_as_float(stored_dispersion.get("cv"), -1.0)
                    - _as_float(recomputed_dispersion.get("cv"), -2.0)) <= 1e-9)
        checks.append(Check(
            name="tone_dispersion_recomputable",
            passed=dispersion_ok,
            detail=(f"复算离散度 stdev={recomputed_dispersion.get('stdev')}、"
                    f"cv={recomputed_dispersion.get('cv')}，产物记录 "
                    f"stdev={stored_dispersion.get('stdev')}、"
                    f"cv={stored_dispersion.get('cv')}"),
            evidence=ARTIFACT_JSON))

        # 5. 语气得分下限与离散度上限同时满足
        checks.append(Check(
            name="tone_scores_within_thresholds",
            passed=(summary.get("tone_score_min", 0)
                    >= _as_float(self.config.get("min_tone_score"),
                                 MIN_TONE_SCORE)
                    and _as_float(summary.get("tone_score_stdev"), 0.0)
                    <= _as_float(self.config.get("max_tone_score_dispersion"),
                                 MAX_TONE_DISPERSION)),
            detail=(f"最低语气得分 {summary.get('tone_score_min', 0)}，"
                    f"离散度 {_as_float(summary.get('tone_score_stdev'), 0.0)}，"
                    f"下限 {_as_float(self.config.get('min_tone_score'), 0.0):g}、"
                    f"上限 "
                    f"{_as_float(self.config.get('max_tone_score_dispersion'), 0.0):g}"),
            evidence=ARTIFACT_JSON))

        # 6. 论证出处终检：每条论证条目都有已登记出处
        argument_entries = [verdict for verdict in bundle["verdicts"]
                            if verdict.is_argument_entry]
        argument_bad = [verdict.entry_id for verdict in argument_entries
                        if not verdict.source_ok]
        checks.append(Check(
            name="every_argument_has_registered_source",
            passed=(not argument_bad and bool(argument_entries)
                    and summary.get("argument_source_ratio", 0.0) >= 1.0),
            detail=(f"论证条目 {len(argument_entries)} 条，缺已登记出处的 "
                    f"{argument_bad}；覆盖率 "
                    f"{_as_float(summary.get('argument_source_ratio'), 0.0):.4f}"),
            evidence=ARTIFACT_AUDIT_CSV))

        # 7. 无悬空引用（正文方括号引用全部已登记）
        dangling = [verdict.entry_id for verdict in bundle["verdicts"]
                    if verdict.dangling_bracket_citations]
        checks.append(Check(
            name="no_dangling_citations",
            passed=not dangling,
            detail=f"正文悬空引用所在条目 {dangling}",
            evidence=ARTIFACT_AUDIT_CSV))

        # 8. 承诺闭环：每条承诺都出现在闭环表中且有执行记录
        stored_closure = [_as_mapping(item) for item
                          in _as_sequence(payload.get("closure"))]
        stored_ids = [item.get("commitment_id") for item in stored_closure]
        expected_ids = [row.commitment_id for row in closure]
        open_rows = [row.commitment_id for row in closure
                     if row.closure_state == CLOSURE_OPEN]
        checks.append(Check(
            name="every_commitment_closed_with_record",
            passed=(stored_ids == expected_ids
                    and bool(expected_ids)
                    and not open_rows),
            detail=(f"承诺 {len(expected_ids)} 条，闭环表登记 "
                    f"{len(stored_closure)} 条，未闭环 {open_rows}"),
            evidence=ARTIFACT_CLOSURE_CSV))

        # 9. 承诺闭环率可复算且为 100%
        recomputed_closure_ratio = _safe_ratio(
            summary.get("closed_total", 0), summary.get("commitment_total", 0))
        stored_closure_ratio = _as_float(summary.get("closure_ratio"), -1.0)
        checks.append(Check(
            name="commitment_closure_ratio_is_full",
            passed=(abs(stored_closure_ratio - recomputed_closure_ratio) <= 1e-9
                    and recomputed_closure_ratio >= 1.0
                    and summary.get("commitment_total", 0) > 0),
            detail=(f"复算承诺闭环率 {recomputed_closure_ratio:.6f}，"
                    f"产物记录 {stored_closure_ratio}"),
            evidence=ARTIFACT_CLOSURE_CSV))

        # 10. 失败与未完成的执行同样登记在承诺闭环表里（未被过滤）
        failed_rows = [row for row in closure
                       if row.closure_state in (CLOSURE_WITH_FAILURE,
                                                CLOSURE_WITH_INCOMPLETE)]
        failure_visible = all(row.commitment_id in markdown
                              for row in failed_rows)
        checks.append(Check(
            name="failed_and_incomplete_kept_in_closure",
            passed=(bool(failed_rows) and failure_visible
                    and CLOSURE_TAG in markdown),
            detail=(f"含失败/未完成执行的承诺 {len(failed_rows)} 条，"
                    f"全部出现在终稿中={failure_visible}"),
            evidence=ARTIFACT_CLOSURE_CSV))

        # 11. 导师审阅意见逐条闭环
        stored_reviews = [_as_mapping(item) for item
                          in _as_sequence(payload.get("review_closure"))]
        stored_review_ids = [item.get("review_id") for item in stored_reviews]
        expected_review_ids = [row.review_id for row in review_rows]
        not_closed = [row.review_id for row in review_rows if not row.closed]
        checks.append(Check(
            name="every_supervisor_review_closed",
            passed=(stored_review_ids == expected_review_ids
                    and bool(expected_review_ids)
                    and not not_closed),
            detail=(f"审阅记录 {len(expected_review_ids)} 条，闭环表登记 "
                    f"{len(stored_reviews)} 条，未闭环 {not_closed}"),
            evidence=ARTIFACT_REVIEW_CSV))

        # 12. 审阅闭环率可复算
        recomputed_review_ratio = _safe_ratio(
            summary.get("review_closed_total", 0),
            summary.get("review_total", 0))
        stored_review_ratio = _as_float(summary.get("review_closure_ratio"), -1.0)
        checks.append(Check(
            name="review_closure_ratio_recomputable",
            passed=(abs(stored_review_ratio - recomputed_review_ratio) <= 1e-9
                    and recomputed_review_ratio >= 1.0
                    and summary.get("review_total", 0) > 0),
            detail=(f"复算审阅闭环率 {recomputed_review_ratio:.6f}，"
                    f"产物记录 {stored_review_ratio}"),
            evidence=ARTIFACT_REVIEW_CSV))

        # 13. 四道终检整体通过
        gates = {
            "语气终检": summary.get("gate_tone"),
            "论证出处终检": summary.get("gate_provenance"),
            "承诺闭环终检": summary.get("gate_commitment"),
            "审阅意见闭环终检": summary.get("gate_review"),
        }
        checks.append(Check(
            name="all_four_final_gates_passed",
            passed=all(bool(value) for value in gates.values()),
            detail="；".join(f"{key}={'通过' if value else '不通过'}"
                             for key, value in gates.items()),
            evidence=ARTIFACT_MD))

        # 14. 终稿台账哈希链可复算
        stored_ledger = [_as_mapping(item) for item
                         in _as_sequence(payload.get("ledger"))]
        ledger_check = verify_ledger(stored_ledger)
        checks.append(Check(
            name="letter_ledger_hash_chain_recomputed",
            passed=(bool(ledger_check.get("ok"))
                    and _as_int(ledger_check.get("length"), 0)
                    == len(entries)),
            detail=(f"台账 {ledger_check.get('length')} 条 / 回复信条目 "
                    f"{len(entries)} 条，链校验={ledger_check.get('ok')}"),
            evidence=ARTIFACT_JSON))

        # 15. 终检报告 CSV 与条目一一对应
        audit_csv = self._read_csv(ARTIFACT_AUDIT_CSV)
        audit_ids = [row.get("entry_id") for row in audit_csv]
        expected_entry_ids = [item.entry_id for item in entries]
        checks.append(Check(
            name="audit_csv_matches_entries",
            passed=(audit_ids == expected_entry_ids and bool(audit_ids)),
            detail=(f"终检报告 {len(audit_csv)} 行 / 条目 "
                    f"{len(expected_entry_ids)} 条；行序一致="
                    f"{audit_ids == expected_entry_ids}"),
            evidence=ARTIFACT_AUDIT_CSV))

        # 16. 终检报告 CSV 中的语气得分与复算一致
        stored_scores = {row.get("entry_id"): _as_int(row.get("tone_score"), -1)
                         for row in audit_csv}
        score_mismatch = [profile.entry_id for profile in bundle["profiles"]
                          if stored_scores.get(profile.entry_id)
                          != profile.tone_score]
        checks.append(Check(
            name="audit_csv_scores_match_recomputation",
            passed=(not score_mismatch and bool(audit_csv)),
            detail=f"终检报告中语气得分与复算不一致的条目 {score_mismatch}",
            evidence=ARTIFACT_AUDIT_CSV))

        # 17. 上游可用性如实记录（缺失也必须写明原因）
        stored_upstream = _as_mapping(payload.get("upstream"))
        upstream_ok = True
        upstream_detail: list[str] = []
        for step in (UPSTREAM_LETTER_V1, UPSTREAM_SUPPLEMENTARY):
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
            upstream_detail.append(f"{key} 可用={available}")
        checks.append(Check(
            name="upstream_availability_recorded_truthfully",
            passed=upstream_ok,
            detail=("；".join(upstream_detail)
                    + "；不可用时均写明原因，且与磁盘事实一致"),
            evidence=ARTIFACT_JSON))

        # 18. 数据来源被如实声明
        declared = _as_text(payload.get("data_origin"))
        checks.append(Check(
            name="data_origin_declared",
            passed=(declared in (DATA_ORIGIN_SELFTEST, DATA_ORIGIN_REAL)
                    and declared in markdown),
            detail=(f"数据来源标记 {declared}，主产物同步声明="
                    f"{declared in markdown}"),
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

        # 21. 独立第二遍重算与首次结果完全一致
        recompute_report = recompute_bundle(
            bundle["parsed"], bundle["config"], bundle)
        checks.append(Check(
            name="independent_recomputation_consistent",
            passed=_as_bool(recompute_report.get("ok")),
            detail=(f"独立重算条目 {recompute_report.get('checked_entries')} "
                    f"条、承诺 {recompute_report.get('checked_commitments')} "
                    f"条、审阅 {recompute_report.get('checked_reviews')} 条，"
                    f"一致={recompute_report.get('ok')}；"
                    f"不一致项 {recompute_report.get('mismatches')}"),
            evidence=ARTIFACT_VERIFICATION))

        # 22. 承诺闭环表与审阅闭环表均登记在产物中
        checks.append(Check(
            name="closure_and_review_tables_written",
            passed=(bool(self._read_csv(ARTIFACT_CLOSURE_CSV))
                    and bool(self._read_csv(ARTIFACT_REVIEW_CSV))
                    and bool(self._read_jsonl(ARTIFACT_LEDGER))),
            detail=(f"承诺闭环表 {len(self._read_csv(ARTIFACT_CLOSURE_CSV))} 行、"
                    f"审阅闭环表 {len(self._read_csv(ARTIFACT_REVIEW_CSV))} 行、"
                    f"台账 {len(self._read_jsonl(ARTIFACT_LEDGER))} 条"),
            evidence=ARTIFACT_CLOSURE_CSV))
        return checks


# ---------------------------------------------------------------------------
# 20. 命令行入口
# ---------------------------------------------------------------------------


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) \
        -> dict[str, Any]:
    """内嵌自测记录（写入产物目录，便于人工复看）。"""
    passed = sum(1 for case in cases if case.get("passed"))
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "generated_at": io.utc_now_iso(),
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "notice": SELFTEST_NOTICE,
        "cases": [dict(case) for case in cases],
    }


def render_verification_payload(summary: Mapping[str, Any],
                                artifact_records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any],
                                removed_stale: Sequence[str] = ()) \
        -> dict[str, Any]:
    """核验记录：产物清单、复算结论与边界说明。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "generated_at": io.utc_now_iso(),
        "artifact_count": len(artifact_records),
        "artifacts": [dict(item) for item in artifact_records],
        "recomputed": dict(recomputed),
        "all_artifacts_consistent": bool(recomputed.get("consistent")),
        "entry_total": _as_int(summary.get("entry_total"), 0),
        "argument_entry_total": _as_int(summary.get("argument_entry_total"), 0),
        "argument_source_ratio": _as_float(
            summary.get("argument_source_ratio"), 0.0),
        "adversarial_hit_total": _as_int(summary.get("adversarial_hit_total"), 0),
        "tone_score_mean": _as_float(summary.get("tone_score_mean"), 0.0),
        "tone_score_stdev": _as_float(summary.get("tone_score_stdev"), 0.0),
        "commitment_total": _as_int(summary.get("commitment_total"), 0),
        "closed_total": _as_int(summary.get("closed_total"), 0),
        "open_total": _as_int(summary.get("open_total"), 0),
        "closure_ratio": _as_float(summary.get("closure_ratio"), 0.0),
        "review_total": _as_int(summary.get("review_total"), 0),
        "review_closed_total": _as_int(summary.get("review_closed_total"), 0),
        "review_closure_ratio": _as_float(
            summary.get("review_closure_ratio"), 0.0),
        "gate_tone": bool(summary.get("gate_tone")),
        "gate_provenance": bool(summary.get("gate_provenance")),
        "gate_commitment": bool(summary.get("gate_commitment")),
        "gate_review": bool(summary.get("gate_review")),
        "gate_all": bool(summary.get("gate_all")),
        "blocking_issue_total": _as_int(summary.get("blocking_issue_total"), 0),
        "requires_human": True,
        "tone_tag": TONE_TAG,
        "provenance_tag": PROVENANCE_TAG,
        "closure_tag": CLOSURE_TAG,
        "review_tag": REVIEW_TAG,
        "upstream_tag": UPSTREAM_AVAILABILITY_TAG,
        "no_fabrication_tag": NO_FABRICATION_TAG,
        "stale_artifacts_removed": [str(item) for item in removed_stale],
        "stale_artifact_total": len(removed_stale),
        "note": ("回复信终稿终检只做四道可复算的判定：语气零命中扫描与"
                 "得分离散度、论证出处登记核对、承诺闭环（失败与未完成同样"
                 "计为有记录）、导师审阅意见逐条闭环；终稿正文逐字来自录入"
                 "条目，程序没有代写论证、没有替导师做审阅结论、没有伪造"
                 "实验读数。"),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 095 response_letter_final：回复信终稿的语气、"
                    "论证出处、承诺闭环与审阅意见闭环终检")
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


STEP_CLASS = Step095


if __name__ == "__main__":
    _sys.exit(main())
