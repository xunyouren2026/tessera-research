# -*- coding: utf-8 -*-
"""步骤 093/100 · response_letter_v1：逐条回应信撰写与合规复算。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=93 记录，本模块不另写一套）：
    职责  : 逐条修改「必须改」，有理有据回复「不同意」
    输入  : 092 + 修订稿
    输出  : 回复信 v1
    产物  : outputs/093_response_v1.md
    验收  : 每条意见有回应；不同意项有证据与礼貌论证；修改位置可定位
    关联  : G5（response_draft）

这是**人工主导步骤**（``requires_human = True``）。回复信正文由作者撰写，
程序不代写任何学术回应内容；程序只做可复算的**逐条覆盖判定、修改位置
字符串定位校验、证据引用核对、礼貌论证要素检测与语气合规审计**：

    1. **逐条覆盖**（``build_verdicts``）：092 意见清单中的每一条都必须有且
       只有一条回应记录；缺回应判「未回应」，重复回应与悬空回应同样阻断。
    2. **必须改项落实**（``check_must_fix``）：必须改项必须标记已修改、
       给出修改说明，且修改位置能在修订稿中**字符串定位**（章节锚点 /
       行号锚点 / 正文锚点三选一命中），定位不到即判「修改位置不可定位」。
    3. **不同意项论证**（``check_disagree``）：不同意项必须引用 ≥1 条
       **已登记**的证据编号（引用不存在的编号同样阻断），且回应文本必须
       同时具备**事实陈述 / 理由 / 局限承认**三要素；要素缺失即判
       「礼貌论证不完整」。礼貌用语作为附加要素单列为提示级。
    4. **语气合规**（``audit_tone``）：用可配置的双语对抗性措辞词表扫描
       回应文本，命中即登记问题代码并标记「需润色」；作者自报语气与
       实测语气不一致时另行登记。
    5. **承诺清单**（``extract_commitments``）：从回应文本中抽取面向后续
       轮次的承诺句（可配置的中英标记词表），形成可交给下一步的承诺台账。
    6. **分布与复算**（``compute_summary``）：回应覆盖率、类别分布、论证
       完整率、语气合规率、承诺条数等全部由输入复算得到，可从产物逐项重算。
    7. **防篡改与独立复核**（``build_ledger`` / ``verify_ledger`` /
       ``recompute_bundle``）：回应记录按意见编号排序后串成 SHA-256 哈希链；
       再以同一输入独立重跑一遍，逐字段比对回应表、分布与链头。
    8. **上游交叉核对**（``read_upstream``）：可选读取 092 意见分类结果与
       087 修订记录（``ctx.upstream(..., optional=True)``），只登记可用性、
       字节摘要与可对照的计数；上游缺失如实记为不可用，绝不伪造上游内容。

程序不做、也绝不伪装做的事：
    * 不代写任何学术回应内容：回复信正文逐字来自录入的回应记录；
    * 不代替作者判断学术问题是否成立：只核验「有没有回应」「位置能不能
      定位」「证据编号是否已登记」「论证要素是否齐备」「语气是否命中对抗措辞」；
    * 不替作者或导师签署回复信：签核状态按录入记录如实登记，缺失记为待签核；
    * 不在正文写死任何方向名、文献题名、p 值、样本量、效应量或研究结论；
    * 不把合成自检材料当研究证据：自检产物携带 SYNTHETIC 血缘标记；
    * 缺必需输入时由框架抛 EvidenceError 阻塞，绝不兜底造假数据。

模块自包含：除 research_agent 框架外仅依赖标准库，可独立单跑：

    python 093_response_letter_v1/s093_response_letter_v1.py --self-test
    python 093_response_letter_v1/s093_response_letter_v1.py --selftest
    python -m research_agent run 093 --selftest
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
from datetime import datetime
from pathlib import Path as _Path
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（093_response_letter_v1/），不是 Python 包。
# 加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent 框架。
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

STEP_NUM = 93
SLUG = "response_letter_v1"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel            # 093_response_v1.md
ARTIFACT_JSON = "093_response_v1.json"                     # 结构化回复信
ARTIFACT_CSV = "093_responses.csv"                         # 逐条回应明细
ARTIFACT_TONE_JSONL = "093_tone_audit.jsonl"               # 语气审计流水
ARTIFACT_SELFTEST = "093_self_test.json"                   # 内嵌自测记录
ARTIFACT_VERIFICATION = "093_verification.json"             # 核验记录

INPUT_NAME = "093_input"
UPSTREAM_CLASSIFICATION = 92   # 092 意见分类表（可选）
UPSTREAM_REVISION_LOG = 87     # 087 修订记录（可选）

# ---- 意见类别（沿用 092 的三分类口径） ----
CATEGORY_MUST_FIX = "must_fix"
CATEGORY_DISCUSS = "discuss"
CATEGORY_DISAGREE = "disagree"

CATEGORY_ORDER: tuple[str, ...] = (
    CATEGORY_MUST_FIX,
    CATEGORY_DISCUSS,
    CATEGORY_DISAGREE,
)

CATEGORY_LABELS: dict[str, str] = {
    CATEGORY_MUST_FIX: "必须改",
    CATEGORY_DISCUSS: "可讨论",
    CATEGORY_DISAGREE: "不同意",
}

CATEGORY_DESCRIPTIONS: dict[str, str] = {
    CATEGORY_MUST_FIX: "已在修订稿中落实，回复须给出可定位的修改位置",
    CATEGORY_DISCUSS: "已在正文中说明，回复须给出回应正文",
    CATEGORY_DISAGREE: "不采纳该意见，回复须引用已登记证据并给出礼貌论证",
}

CATEGORY_ALIASES: dict[str, str] = {
    "mustfix": CATEGORY_MUST_FIX,
    "must": CATEGORY_MUST_FIX,
    "mandatory": CATEGORY_MUST_FIX,
    "required": CATEGORY_MUST_FIX,
    "必须改": CATEGORY_MUST_FIX,
    "必须修改": CATEGORY_MUST_FIX,
    "必改": CATEGORY_MUST_FIX,
    "必须修正": CATEGORY_MUST_FIX,
    "必修": CATEGORY_MUST_FIX,
    "discuss": CATEGORY_DISCUSS,
    "discussion": CATEGORY_DISCUSS,
    "可讨论": CATEGORY_DISCUSS,
    "讨论": CATEGORY_DISCUSS,
    "讨论即可": CATEGORY_DISCUSS,
    "optional": CATEGORY_DISCUSS,
    "disagree": CATEGORY_DISAGREE,
    "disagreement": CATEGORY_DISAGREE,
    "不同意": CATEGORY_DISAGREE,
    "不认同": CATEGORY_DISAGREE,
    "异议": CATEGORY_DISAGREE,
    "reject": CATEGORY_DISAGREE,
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
    SEV_CRITICAL: "致命",
    SEV_HIGH: "高",
    SEV_MEDIUM: "中",
    SEV_LOW: "低",
    SEV_UNSPECIFIED: "未标注",
}

SEVERITY_ALIASES: dict[str, str] = {
    "致命": SEV_CRITICAL,
    "严重": SEV_CRITICAL,
    "critical": SEV_CRITICAL,
    "blocker": SEV_CRITICAL,
    "fatal": SEV_CRITICAL,
    "高": SEV_HIGH,
    "较高": SEV_HIGH,
    "major": SEV_HIGH,
    "high": SEV_HIGH,
    "中": SEV_MEDIUM,
    "中等": SEV_MEDIUM,
    "medium": SEV_MEDIUM,
    "minor": SEV_MEDIUM,
    "低": SEV_LOW,
    "轻微": SEV_LOW,
    "low": SEV_LOW,
}

SEVERITY_WEIGHTS: dict[str, int] = {
    SEV_CRITICAL: 4,
    SEV_HIGH: 3,
    SEV_MEDIUM: 2,
    SEV_LOW: 1,
    SEV_UNSPECIFIED: 0,
}

# ---- 逐条闭环状态（互斥且穷尽） ----
STATUS_CLOSED = "closed"                              # 回应齐备且合规
STATUS_MISSING_RESPONSE = "missing_response"          # 没有回应记录
STATUS_DUPLICATE_RESPONSE = "duplicate_response"      # 同一条有多份回应
STATUS_DANGLING_RESPONSE = "dangling_response"        # 回应指向未知意见
STATUS_MUST_FIX_UNMODIFIED = "must_fix_unmodified"    # 必须改未标记已修改
STATUS_MUST_FIX_INCOMPLETE = "must_fix_incomplete"    # 必须改缺修改说明
STATUS_LOCATION_UNRESOLVED = "location_unresolved"    # 修改位置不可定位
STATUS_DISAGREE_EVIDENCE_MISSING = "disagree_evidence_missing"
STATUS_DISAGREE_EVIDENCE_UNKNOWN = "disagree_evidence_unknown"
STATUS_DISAGREE_EVIDENCE_NOT_CITED = "disagree_evidence_not_cited"
STATUS_ARGUMENT_INCOMPLETE = "argument_incomplete"    # 礼貌论证要素缺失
STATUS_RESPONSE_TOO_SHORT = "response_too_short"      # 回应正文过短
STATUS_TONE_CONFLICT = "tone_conflict"                # 语气需润色

RESPONSE_STATUS_ORDER: tuple[str, ...] = (
    STATUS_CLOSED,
    STATUS_MISSING_RESPONSE,
    STATUS_DUPLICATE_RESPONSE,
    STATUS_DANGLING_RESPONSE,
    STATUS_MUST_FIX_UNMODIFIED,
    STATUS_MUST_FIX_INCOMPLETE,
    STATUS_LOCATION_UNRESOLVED,
    STATUS_DISAGREE_EVIDENCE_MISSING,
    STATUS_DISAGREE_EVIDENCE_UNKNOWN,
    STATUS_ARGUMENT_INCOMPLETE,
    STATUS_DISAGREE_EVIDENCE_NOT_CITED,
    STATUS_RESPONSE_TOO_SHORT,
    STATUS_TONE_CONFLICT,
)

RESPONSE_STATUS_LABELS: dict[str, str] = {
    STATUS_CLOSED: "回应齐备且合规",
    STATUS_MISSING_RESPONSE: "未回应",
    STATUS_DUPLICATE_RESPONSE: "重复回应（一条意见登记了多份回应）",
    STATUS_DANGLING_RESPONSE: "悬空回应（指向不存在的意见）",
    STATUS_MUST_FIX_UNMODIFIED: "必须改项未标记已修改",
    STATUS_MUST_FIX_INCOMPLETE: "必须改项缺少修改说明",
    STATUS_LOCATION_UNRESOLVED: "修改位置在修订稿中不可定位",
    STATUS_DISAGREE_EVIDENCE_MISSING: "不同意项未引用已登记证据",
    STATUS_DISAGREE_EVIDENCE_UNKNOWN: "不同意项引用了未登记的证据编号",
    STATUS_ARGUMENT_INCOMPLETE: "不同意项的礼貌论证要素不完整",
    STATUS_DISAGREE_EVIDENCE_NOT_CITED: "不同意项的证据编号未写进回应正文",
    STATUS_RESPONSE_TOO_SHORT: "回应正文过短，无法逐条复核",
    STATUS_TONE_CONFLICT: "回应语气命中对抗性措辞，需润色",
}

# ---- 违规严重度 ----
SEVERITY_BLOCKING = "blocking"
SEVERITY_WARNING = "warning"
VIOLATION_ORDER: dict[str, int] = {SEVERITY_BLOCKING: 0, SEVERITY_WARNING: 1}

# ---- 违规代码（机器可读；渲染、核验、验收都按代码核对） ----
CODE_MISSING_RESPONSE = "RESPONSE_MISSING"
CODE_DUPLICATE_RESPONSE = "RESPONSE_DUPLICATED"
CODE_DANGLING_RESPONSE = "RESPONSE_DANGLING"
CODE_RESPONSE_TOO_SHORT = "RESPONSE_TOO_SHORT"
CODE_MUST_FIX_NOT_MODIFIED = "MUST_FIX_NOT_MODIFIED"
CODE_MUST_FIX_NO_SUMMARY = "MUST_FIX_CHANGE_SUMMARY_MISSING"
CODE_LOCATION_MISSING = "CHANGE_LOCATION_MISSING"
CODE_LOCATION_UNRESOLVED = "CHANGE_LOCATION_UNRESOLVED"
CODE_LOCATION_WEAK_ALIGNMENT = "CHANGE_LOCATION_WEAK_ALIGNMENT"
CODE_DISAGREE_EVIDENCE_MISSING = "DISAGREE_EVIDENCE_MISSING"
CODE_DISAGREE_EVIDENCE_UNKNOWN = "DISAGREE_EVIDENCE_ID_UNKNOWN"
CODE_DISAGREE_EVIDENCE_NOT_CITED = "DISAGREE_EVIDENCE_NOT_CITED"
CODE_ARGUMENT_FACT_MISSING = "ARGUMENT_FACT_MISSING"
CODE_ARGUMENT_REASON_MISSING = "ARGUMENT_REASON_MISSING"
CODE_ARGUMENT_LIMITATION_MISSING = "ARGUMENT_LIMITATION_MISSING"
CODE_ARGUMENT_COURTESY_MISSING = "ARGUMENT_COURTESY_MISSING"
CODE_ARGUMENT_INCOMPLETE = "ARGUMENT_INCOMPLETE"
CODE_TONE_ADVERSARIAL = "TONE_ADVERSARIAL_TERM"
CODE_TONE_LABEL_MISMATCH = "TONE_LABEL_MISMATCH"
CODE_DISAGREE_MARKED_MODIFIED = "DISAGREE_MARKED_AS_MODIFIED"
CODE_SIGNOFF_MISSING = "SIGNOFF_MISSING"
CODE_SIGNOFF_PENDING = "SIGNOFF_PENDING"
CODE_SIGNOFF_TIMESTAMP_INVALID = "SIGNOFF_TIMESTAMP_INVALID"
CODE_SIGNOFF_TIMESTAMP_NO_TZ = "SIGNOFF_TIMESTAMP_NO_TIMEZONE"
CODE_COMMITMENT_UNLINKED = "COMMITMENT_WITHOUT_COMMENT"
CODE_REVISION_MISSING = "REVISION_DOCUMENT_MISSING"
CODE_EVIDENCE_UNUSED = "EVIDENCE_NOT_CITED"

# 仅作提示、不阻断的问题代码
_WARNING_CODES: frozenset[str] = frozenset({
    CODE_LOCATION_WEAK_ALIGNMENT,
    CODE_ARGUMENT_COURTESY_MISSING,
    CODE_TONE_LABEL_MISMATCH,
    CODE_DISAGREE_MARKED_MODIFIED,
    CODE_SIGNOFF_PENDING,
    CODE_SIGNOFF_TIMESTAMP_NO_TZ,
    CODE_EVIDENCE_UNUSED,
})

# ---- 论证要素（不同意项的礼貌论证结构） ----
ELEMENT_FACT = "fact"              # 事实陈述
ELEMENT_REASON = "reason"          # 理由
ELEMENT_LIMITATION = "limitation"  # 局限承认
ELEMENT_COURTESY = "courtesy"      # 礼貌用语（附加要素，提示级）

ELEMENT_ORDER: tuple[str, ...] = (
    ELEMENT_FACT,
    ELEMENT_REASON,
    ELEMENT_LIMITATION,
    ELEMENT_COURTESY,
)

ELEMENT_LABELS: dict[str, str] = {
    ELEMENT_FACT: "事实陈述",
    ELEMENT_REASON: "理由",
    ELEMENT_LIMITATION: "局限承认",
    ELEMENT_COURTESY: "礼貌用语",
}

# 构成「论证齐备」的必需要素（礼貌用语不在其中，单列为提示级）
REQUIRED_ELEMENTS: tuple[str, ...] = (
    ELEMENT_FACT,
    ELEMENT_REASON,
    ELEMENT_LIMITATION,
)

# 事实陈述的通用措辞标记（中英；只标记「有据可依」的表达方式，不含任何学术内容）
FACT_MARKERS: tuple[str, ...] = (
    "根据", "依据", "按照", "数据", "实验", "结果", "记录", "登记",
    "证据", "观测", "测量", "报告", "附录", "正文", "表格", "附图",
    "清单", "口径", "读数", "对照", "核对", "复核",
    "according to", "based on", "data", "experiment", "results",
    "recorded", "evidence", "observation", "measurement", "reported",
    "appendix", "as shown", "table", "figure",
)

# 因果/理由连接词
REASON_MARKERS: tuple[str, ...] = (
    "因为", "由于", "因此", "所以", "因而", "这使得", "导致", "从而",
    "基于", "鉴于", "原因是", "以此", "换言之", "据此",
    "because", "since", "therefore", "hence", "thus", "due to",
    "as a result", "consequently", "which means", "so that",
)

# 局限承认的措辞
LIMITATION_MARKERS: tuple[str, ...] = (
    "局限", "限制", "不足", "有待", "尚未", "未覆盖", "并未覆盖",
    "我们承认", "本文承认", "未来工作", "进一步工作", "下一步",
    "适用范围", "仍然存在", "难以",
    "limitation", "limited", "caveat", "we acknowledge", "we admit",
    "future work", "further work", "not covered", "does not cover",
)

# 礼貌用语
COURTESY_MARKERS: tuple[str, ...] = (
    "感谢", "谢谢", "抱歉", "敬请", "详阅", "指正", "宝贵意见",
    "we thank", "thank you", "we appreciate", "sincerely",
    "respectfully", "apologize", "please find", "grateful",
)

# 承诺句标记（面向后续轮次的承诺，用于生成承诺清单）
COMMITMENT_MARKERS: tuple[str, ...] = (
    "我们将", "我们会", "我们打算", "我们计划", "下一版", "下一轮",
    "在修订稿中", "将补充", "将修改", "将提供", "会补充", "会修改",
    "会提供", "承诺", "予以补充", "予以说明",
    "we will", "we plan", "we intend", "in the revised",
    "in the next revision", "we shall", "will be added", "will clarify",
)

# ---- 对抗性措辞词表（双语；命中即需润色） ----
# (措辞, 严重度, 类别)。类别用于在产物中分组展示，不含任何学术内容。
TONE_ADVERSARIAL_TERMS: tuple[tuple[str, str, str], ...] = (
    ("你错了", "high", "direct-accusation"),
    ("你完全错了", "high", "direct-accusation"),
    ("明显错误", "high", "direct-accusation"),
    ("纯属捏造", "high", "fabrication-charge"),
    ("胡说", "high", "dismissive"),
    ("荒谬", "high", "dismissive"),
    ("荒谬绝伦", "high", "dismissive"),
    ("不可理喻", "high", "dismissive"),
    ("外行", "high", "dismissive"),
    ("幼稚", "medium", "dismissive"),
    ("无需解释", "medium", "dismissive"),
    ("不用解释", "medium", "dismissive"),
    ("恕难接受", "medium", "dismissive"),
    ("obviously", "high", "direct-accusation"),
    ("clearly wrong", "high", "direct-accusation"),
    ("you are wrong", "high", "direct-accusation"),
    ("you're wrong", "high", "direct-accusation"),
    ("you are mistaken", "medium", "direct-accusation"),
    ("nonsense", "high", "dismissive"),
    ("ridiculous", "high", "dismissive"),
    ("absurd", "high", "dismissive"),
    ("misguided", "medium", "dismissive"),
    ("fabricated", "high", "fabrication-charge"),
    ("no need to explain", "medium", "dismissive"),
    ("we refuse to explain", "high", "dismissive"),
    ("completely baseless", "medium", "fabrication-charge"),
)

TONE_SEVERITY_LABELS: dict[str, str] = {
    "high": "严重",
    "medium": "中等",
}

# ---- 语气标签（作者自报） ----
TONE_COURTEOUS = "courteous"
TONE_NEUTRAL = "neutral"
TONE_POLITE = "polite"
TONE_FORMAL = "formal"
TONE_DEFENSIVE = "defensive"
TONE_HOSTILE = "hostile"

TONE_LABEL_ORDER: tuple[str, ...] = (
    TONE_COURTEOUS,
    TONE_POLITE,
    TONE_NEUTRAL,
    TONE_FORMAL,
    TONE_DEFENSIVE,
    TONE_HOSTILE,
)

TONE_LABELS: dict[str, str] = {
    TONE_COURTEOUS: "礼貌",
    TONE_POLITE: "客气",
    TONE_NEUTRAL: "中性",
    TONE_FORMAL: "正式",
    TONE_DEFENSIVE: "辩解式",
    TONE_HOSTILE: "对抗式",
}

TONE_LABEL_ALIASES: dict[str, str] = {
    "courteous": TONE_COURTEOUS,
    "polite": TONE_POLITE,
    "neutral": TONE_NEUTRAL,
    "formal": TONE_FORMAL,
    "defensive": TONE_DEFENSIVE,
    "hostile": TONE_HOSTILE,
    "礼貌": TONE_COURTEOUS,
    "客气": TONE_POLITE,
    "中性": TONE_NEUTRAL,
    "正式": TONE_FORMAL,
    "辩解": TONE_DEFENSIVE,
    "对抗": TONE_HOSTILE,
}

# 实测语气（由扫描结果推出）
TONE_OBSERVED_ADVERSARIAL = "adversarial"
TONE_OBSERVED_COURTEOUS = "courteous"
TONE_OBSERVED_NEUTRAL = "neutral"

# ---- 签核状态 ----
SIGNOFF_CONFIRMED = "confirmed"
SIGNOFF_PENDING = "pending"
SIGNOFF_REJECTED = "rejected"
SIGNOFF_REVISION = "revision_requested"

SIGNOFF_ORDER: tuple[str, ...] = (
    SIGNOFF_CONFIRMED,
    SIGNOFF_PENDING,
    SIGNOFF_REJECTED,
    SIGNOFF_REVISION,
)

SIGNOFF_LABELS: dict[str, str] = {
    SIGNOFF_CONFIRMED: "作者已签核",
    SIGNOFF_PENDING: "待作者签核",
    SIGNOFF_REJECTED: "作者要求重写",
    SIGNOFF_REVISION: "作者要求修改",
}

SIGNOFF_ALIASES: dict[str, str] = {
    "confirmed": SIGNOFF_CONFIRMED,
    "confirm": SIGNOFF_CONFIRMED,
    "signed": SIGNOFF_CONFIRMED,
    "已签核": SIGNOFF_CONFIRMED,
    "已确认": SIGNOFF_CONFIRMED,
    "通过": SIGNOFF_CONFIRMED,
    "pending": SIGNOFF_PENDING,
    "待签核": SIGNOFF_PENDING,
    "未签核": SIGNOFF_PENDING,
    "rejected": SIGNOFF_REJECTED,
    "reject": SIGNOFF_REJECTED,
    "需重写": SIGNOFF_REJECTED,
    "revisionrequested": SIGNOFF_REVISION,
    "revise": SIGNOFF_REVISION,
    "需修改": SIGNOFF_REVISION,
}

# ---- 方法学阈值（可被 ctx.config_value 覆盖） ----
MIN_RESPONSE_CHARS = 12
MIN_CHANGE_SUMMARY_CHARS = 4
WEAK_ALIGNMENT_THRESHOLD = 0.06
LOCATION_CONTEXT_CHARS = 80

THRESHOLD_KEYS: tuple[str, ...] = (
    "min_response_chars",
    "min_change_summary_chars",
    "weak_alignment_threshold",
)

CONFIG_KEYS: dict[str, str] = {
    "min_response_chars": "response_letter_min_response_chars",
    "min_change_summary_chars": "response_letter_min_change_summary_chars",
    "weak_alignment_threshold": "response_letter_weak_alignment_threshold",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "min_response_chars": MIN_RESPONSE_CHARS,
    "min_change_summary_chars": MIN_CHANGE_SUMMARY_CHARS,
    "weak_alignment_threshold": WEAK_ALIGNMENT_THRESHOLD,
}

# 优先级分数权重（固定公式，可复算）
PRIORITY_CATEGORY_FACTOR = 10
PRIORITY_SEVERITY_FACTOR = 6
PRIORITY_EVIDENCE_FACTOR = 4
PRIORITY_ELEMENT_FACTOR = 3

# 回应台账哈希字段
LEDGER_FIELDS: tuple[str, ...] = (
    "seq",
    "comment_id",
    "category",
    "response_sha256",
    "modified",
    "location",
    "location_resolved",
    "evidence_ids",
    "elements",
    "prev_hash",
    "entry_hash",
)

# 逐条回应 CSV 表头
RESPONSE_CSV_FIELDS: tuple[str, ...] = (
    "comment_id",
    "reviewer_id",
    "category",
    "category_label",
    "severity",
    "severity_label",
    "response_id",
    "has_response",
    "response_chars",
    "response_sha256",
    "modified",
    "change_summary",
    "change_location",
    "location_resolved",
    "location_kind",
    "location_detail",
    "alignment_score",
    "evidence_ids",
    "evidence_resolved",
    "evidence_unknown",
    "evidence_cited_in_text",
    "element_fact",
    "element_reason",
    "element_limitation",
    "element_courtesy",
    "argument_complete",
    "declared_tone",
    "observed_tone",
    "tone_hit_count",
    "tone_terms",
    "commitment_count",
    "status",
    "status_label",
    "issue_codes",
    "priority_score",
)

# 承诺清单 CSV 表头
COMMITMENT_CSV_FIELDS: tuple[str, ...] = (
    "commitment_id",
    "comment_id",
    "category",
    "marker",
    "statement",
    "statement_chars",
    "status",
)

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

# 产物中必须出现的机器可检索标记（ASCII，便于 grep）
HUMAN_REVIEW_TAG = ("HUMAN-REVIEW-REQUIRED: THE REPLY LETTER IS AUTHORED AND "
                    "SIGNED BY THE RESEARCHER, NOT BY THE PROGRAM")
HUMAN_REVIEW_STATEMENT = (
    "本程序只核验「每条意见是否都有回应」「必须改项的修改位置能否在修订稿中"
    "定位」「不同意项是否引用了已登记证据且论证要素是否齐备」「回应语气是否"
    "命中对抗性措辞」；回复信正文与学术论证由作者本人撰写，程序不代写。"
)
OFFLINE_UPSTREAM_TAG = (
    "UPSTREAM-AVAILABILITY-RECORDED: MISSING UPSTREAM IS REPORTED AS UNAVAILABLE, "
    "NEVER SUBSTITUTED"
)

WHITESPACE_RE = re.compile(r"\s+")
TOKEN_RE = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]")
CJK_RE = re.compile(r"[\u3400-\u9fff]")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
ISO_HINT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")

# 行号锚点：第 12 行 / L12 / line 12 / 行 12
LINE_ANCHOR_RES: tuple[re.Pattern[str], ...] = (
    re.compile(r"第\s*(\d{1,4})\s*行"),
    re.compile(r"\bL\s*(\d{1,4})\b"),
    re.compile(r"\bline\s+(\d{1,4})\b", re.IGNORECASE),
    re.compile(r"行\s*(\d{1,4})"),
)

# 句子切分（用于承诺句与要素检测的片段级扫描）
SENTENCE_SPLIT_RE = re.compile(r"[。！？；!?;\n]+")

# 子句切分（承诺抽取的最小单位：并列的两项承诺用逗号连接）
CLAUSE_SPLIT_RE = re.compile(r"[，,、]+")

# 拉丁文词边界匹配用
LATIN_RE = re.compile(r"^[a-z0-9 ]+$")

# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「研究材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class ReplySchemaError(ValueError):
    """093 输入材料的字段、类型或结构不符合 schema。"""


class ResponseIdentityError(ValueError):
    """回应记录缺少 comment_id、编号重复，或指向不存在的意见。"""


class RevisionDocumentError(ValueError):
    """修订稿材料不可用（缺正文、缺章节、章节编号重复等）。"""


class EvidenceRegistryError(ValueError):
    """证据库结构不可用（编号缺失或重复）。"""


class ResponseConsistencyError(RuntimeError):
    """判定在两遍独立计算之间不一致，属于程序错误。"""


class UpstreamReadError(RuntimeError):
    """上游产物读取失败（不静默降级）。"""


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
    """去重并排序（用于证据编号集合的可复算比较）。"""
    return sorted({str(item) for item in values if str(item).strip()})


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
    """比较键：NFKC -> casefold -> 只保留字母数字与 CJK 字符。

    用于「编号是否同义」「章节号是否一致」这类比较，因此抹掉空格与标点。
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
    """经典编辑距离（滚动 DP 矩阵），用于回应文本近似重复判定。"""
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
            replace_cost = previous[column - 1] + (0 if char_a == char_b else 1)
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
    """Jaro-Winkler 相似度：对公共前缀加权，用于回应近似重复判定。"""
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


def text_length(value: Any) -> int:
    """去空白折叠后的字符数（中文按字计）。"""
    return len(normalize_space(value))


def split_sentences(value: Any) -> list[str]:
    """按中英文句读切分句子，返回非空片段。"""
    parts = SENTENCE_SPLIT_RE.split(_as_text(value))
    return [part.strip() for part in parts if part.strip()]


def split_clauses(value: Any) -> list[str]:
    """把文本按中英文逗号、顿号切成子句（承诺抽取的最小单位）。

    并列的两项承诺常写成「……，并且……」，按句抽取会把它们并成一条，
    因此承诺抽取下沉到子句一级。
    """
    parts = CLAUSE_SPLIT_RE.split(_as_text(value))
    return [part.strip() for part in parts if part.strip()]


def is_latin_term(term: str) -> bool:
    """判断词表条目是否为拉丁文（决定用词边界还是直接子串匹配）。"""
    return bool(LATIN_RE.match(term.strip()))


def find_term_positions(text: str, term: str) -> list[int]:
    """在文本中找出词表条目的全部出现位置。

    拉丁文按词边界匹配（避免 inside 命中 insist），中文按直接子串匹配。
    """
    if not text or not term:
        return []
    haystack = fold_unicode(text).casefold()
    needle = fold_unicode(term).casefold()
    if not needle:
        return []
    positions: list[int] = []
    if is_latin_term(term):
        pattern = re.compile(
            r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])")
        for match in pattern.finditer(haystack):
            positions.append(match.start())
        return positions
    start = haystack.find(needle)
    while start != -1:
        positions.append(start)
        start = haystack.find(needle, start + 1)
    return positions


# ---------------------------------------------------------------------------
# 4. 数值内核：区间估计与分布统计
# ---------------------------------------------------------------------------


def parse_iso_datetime(value: Any) -> Any:
    """解析 ISO 8601 时间戳；带 Z 后缀按 UTC 处理，失败返回 None。"""
    text = normalize_space(value)
    if not text or not ISO_HINT_RE.match(text):
        return None
    candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        return None


def has_timezone(stamp: Any) -> bool:
    """时间戳是否带时区信息。"""
    if stamp is None:
        return False
    return stamp.tzinfo is not None and stamp.utcoffset() is not None


def wilson_interval(successes: int, total: int,
                    z: float = 1.96) -> tuple[float, float, float]:
    """Wilson 得分区间：返回 (下界, 上界, 中心点)。

    小样本下比正态近似稳健；分母为 0 时返回 (0.0, 0.0, 0.0)。
    """
    if total <= 0:
        return (0.0, 0.0, 0.0)
    proportion = successes / total
    denominator = 1.0 + (z * z) / total
    center = (proportion + (z * z) / (2.0 * total)) / denominator
    spread = (z / denominator) * math.sqrt(
        proportion * (1.0 - proportion) / total
        + (z * z) / (4.0 * total * total))
    lower = max(0.0, center - spread)
    upper = min(1.0, center + spread)
    return (lower, upper, center)


def shannon_entropy(counts: Sequence[int]) -> float:
    """分布的香农熵（自然对数，单位 nat）。全 0 返回 0.0；单一取值熵为 0.0。"""
    total = sum(int(item) for item in counts)
    if total <= 0:
        return 0.0
    entropy = 0.0
    for item in counts:
        count = int(item)
        if count <= 0:
            continue
        proportion = count / total
        entropy -= proportion * math.log(proportion)
    return entropy


def herfindahl_index(counts: Sequence[int]) -> float:
    """分布的赫芬达尔指数：Σ(份额²)。全部同取一类为 1.0；三类均分为 1/3。"""
    total = sum(int(item) for item in counts)
    if total <= 0:
        return 0.0
    return sum((int(item) / total) ** 2 for item in counts)


def cohens_kappa(pairs: Sequence[tuple[str, str]]) -> float | None:
    """Cohen's Kappa：两个标注者对同一批条目的分类一致性。

    样本少于 2 条时 Kappa 无定义，返回 None；期望一致度为 1 时按定义取
    1.0（完全一致）或 0.0（完全不一致）。
    """
    if len(pairs) < 2:
        return None
    total = len(pairs)
    observed = sum(1 for left, right in pairs if left == right) / total
    counts_left: dict[str, int] = {}
    counts_right: dict[str, int] = {}
    for left, right in pairs:
        counts_left[left] = counts_left.get(left, 0) + 1
        counts_right[right] = counts_right.get(right, 0) + 1
    labels = set(counts_left) | set(counts_right)
    expected = sum(
        (counts_left.get(label, 0) / total) * (counts_right.get(label, 0) / total)
        for label in labels)
    if abs(1.0 - expected) < 1e-12:
        return 1.0 if abs(observed - 1.0) < 1e-12 else 0.0
    return (observed - expected) / (1.0 - expected)


# ---------------------------------------------------------------------------
# 5. 枚举归一化：类别、严重度、语气标签、签核状态
# ---------------------------------------------------------------------------


def parse_category(value: Any) -> str | None:
    """把类别书写解析为三分类之一；无法解析返回 None。"""
    if value is None or isinstance(value, bool) or isinstance(value, (int, float)):
        return None
    text = normalize_space(value)
    if not text:
        return None
    return CATEGORY_ALIASES.get(normalize_key(text))


def category_label(value: Any) -> str:
    """类别 -> 中文标签。"""
    key = _as_text(value).strip()
    return CATEGORY_LABELS.get(key, "未分类")


def parse_severity(value: Any) -> tuple[str, bool]:
    """把严重度解析为规范键。返回 (规范键, 是否命中已知别名)。"""
    if value is None or isinstance(value, bool) or isinstance(value, (int, float)):
        return SEV_UNSPECIFIED, False
    text = normalize_space(value)
    if not text:
        return SEV_UNSPECIFIED, False
    canonical = SEVERITY_ALIASES.get(normalize_key(text))
    if canonical is None:
        return SEV_UNSPECIFIED, False
    return canonical, True


def severity_label(value: Any) -> str:
    """严重度 -> 中文标签。"""
    key = _as_text(value).strip()
    return SEVERITY_LABELS.get(key, SEVERITY_LABELS[SEV_UNSPECIFIED])


def severity_weight(value: Any) -> int:
    """严重度 -> 优先级权重（未标注计 0）。"""
    key = _as_text(value).strip()
    return SEVERITY_WEIGHTS.get(key, 0)


def parse_tone_label(value: Any) -> tuple[str, bool]:
    """把作者自报语气解析为规范键。返回 (规范键, 是否命中已知别名)。"""
    if value is None or isinstance(value, bool) or isinstance(value, (int, float)):
        return "", False
    text = normalize_space(value)
    if not text:
        return "", False
    canonical = TONE_LABEL_ALIASES.get(normalize_key(text))
    if canonical is None:
        return "", False
    return canonical, True


def tone_label(value: Any) -> str:
    """语气标签 -> 中文标签。"""
    key = _as_text(value).strip()
    return TONE_LABELS.get(key, "未标注")


def parse_signoff(value: Any) -> str | None:
    """把签核书写解析为四种受控状态之一；无法解析返回 None。"""
    if value is None or isinstance(value, bool) or isinstance(value, (int, float)):
        return None
    text = normalize_space(value)
    if not text:
        return None
    return SIGNOFF_ALIASES.get(normalize_key(text))


def signoff_label(value: Any) -> str:
    """签核状态 -> 中文标签。"""
    key = _as_text(value).strip()
    return SIGNOFF_LABELS.get(key, "未登记")


# ---------------------------------------------------------------------------
# 6. 数据模型（每个都有显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class ReviewComment:
    """一条审稿意见（来自 092 的三分类结果）：正文 + 类别 + 严重度 + 章节。"""

    comment_id: str = ""
    reviewer_id: str = ""
    text: str = ""
    category: str = ""
    category_valid: bool = False
    severity: str = SEV_UNSPECIFIED
    severity_recognized: bool = True
    sections: list[str] = field(default_factory=list)
    rationale: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self.comment_id,
            "reviewer_id": self.reviewer_id,
            "text": self.text,
            "text_length": text_length(self.text),
            "text_sha256": sha256_text(normalize_space(self.text)),
            "category": self.category,
            "category_label": category_label(self.category),
            "category_valid": self.category_valid,
            "severity": self.severity,
            "severity_label": severity_label(self.severity),
            "severity_weight": severity_weight(self.severity),
            "sections": list(self.sections),
            "rationale": self.rationale,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewComment":
        data = _as_mapping(payload)
        raw_category = normalize_space(data.get("category")
                                       or data.get("classification")
                                       or data.get("decision"))
        parsed_category = parse_category(raw_category)
        raw_severity = normalize_space(data.get("severity")
                                       or data.get("reviewer_severity"))
        severity, recognized = parse_severity(raw_severity)
        return cls(
            comment_id=_as_text(data.get("comment_id")
                               or data.get("id")).strip(),
            reviewer_id=normalize_space(data.get("reviewer_id")
                                       or data.get("reviewer")),
            text=normalize_space(data.get("text")
                                 or data.get("comment")
                                 or data.get("body")),
            category=(parsed_category or raw_category),
            category_valid=parsed_category is not None,
            severity=severity,
            severity_recognized=recognized,
            sections=_as_text_list(data.get("sections")
                                   or data.get("section")),
            rationale=normalize_space(data.get("rationale")
                                      or data.get("reason")),
        )


@dataclass
class EvidenceItem:
    """稿件证据库中的一条已登记证据。"""

    evidence_id: str = ""
    kind: str = ""
    locator: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "kind": self.kind,
            "locator": self.locator,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvidenceItem":
        data = _as_mapping(payload)
        return cls(
            evidence_id=_as_text(data.get("evidence_id")
                                 or data.get("id")).strip(),
            kind=normalize_space(data.get("kind") or data.get("type")),
            locator=normalize_space(data.get("locator")
                                    or data.get("section")
                                    or data.get("location")),
            note=normalize_space(data.get("note") or data.get("description")),
        )


@dataclass
class RevisionSection:
    """修订稿中的一个章节（用于章节号锚点定位）。"""

    section_id: str = ""
    title: str = ""
    body: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_id": self.section_id,
            "title": self.title,
            "body": self.body,
            "body_length": text_length(self.body),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RevisionSection":
        data = _as_mapping(payload)
        return cls(
            section_id=_as_text(data.get("section_id")
                               or data.get("id")
                               or data.get("number")).strip(),
            title=normalize_space(data.get("title") or data.get("name")),
            body=normalize_space(data.get("body")
                                 or data.get("text")
                                 or data.get("content")),
        )


@dataclass
class RevisionDocument:
    """修订稿：正文（逐行）+ 章节表。修改位置即在这份材料中定位。"""

    version: str = ""
    text: str = ""
    sections: list[RevisionSection] = field(default_factory=list)
    source_label: str = ""

    def lines(self) -> list[str]:
        """修订稿正文按行切分（保留原始行序，便于行号锚点定位）。"""
        return self.text.splitlines()

    def section_index(self) -> dict[str, RevisionSection]:
        """章节号（规范化）-> 章节。"""
        return {normalize_key(item.section_id): item
                for item in self.sections if item.section_id}

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "source_label": self.source_label,
            "text": self.text,
            "text_length": text_length(self.text),
            "line_total": len(self.lines()),
            "section_total": len(self.sections),
            "sections": [item.to_dict() for item in self.sections],
            "text_sha256": sha256_text(self.text),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RevisionDocument":
        data = _as_mapping(payload)
        raw_sections = data.get("sections")
        sections: list[RevisionSection] = []
        if isinstance(raw_sections, list):
            for item in raw_sections:
                if not isinstance(item, Mapping):
                    raise RevisionDocumentError("修订稿 sections 含非对象元素")
                sections.append(RevisionSection.from_dict(item))
        return cls(
            version=normalize_space(data.get("version")
                                    or data.get("revision_id")),
            text=_as_text(data.get("text") or data.get("body")),
            sections=sections,
            source_label=normalize_space(data.get("source_label")
                                         or data.get("label")),
        )


@dataclass
class ResponseRecord:
    """一条回应记录：回应正文 / 是否已修改 / 修改位置 / 引用证据 / 语气标签。"""

    response_id: str = ""
    comment_id: str = ""
    response_text: str = ""
    modified: bool = False
    change_summary: str = ""
    change_location: str = ""
    evidence_ids: list[str] = field(default_factory=list)
    declared_tone: str = ""
    declared_tone_valid: bool = True
    responder: str = ""
    responded_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "response_id": self.response_id,
            "comment_id": self.comment_id,
            "response_text": self.response_text,
            "response_length": text_length(self.response_text),
            "response_sha256": sha256_text(normalize_space(self.response_text)),
            "modified": self.modified,
            "change_summary": self.change_summary,
            "change_summary_length": text_length(self.change_summary),
            "change_location": self.change_location,
            "evidence_ids": list(self.evidence_ids),
            "evidence_count": len(self.evidence_ids),
            "declared_tone": self.declared_tone,
            "declared_tone_label": tone_label(self.declared_tone),
            "declared_tone_valid": self.declared_tone_valid,
            "responder": self.responder,
            "responded_at": self.responded_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResponseRecord":
        data = _as_mapping(payload)
        raw_tone = normalize_space(data.get("tone")
                                   or data.get("declared_tone")
                                   or data.get("tone_label"))
        parsed_tone, tone_valid = parse_tone_label(raw_tone)
        return cls(
            response_id=_as_text(data.get("response_id")
                                 or data.get("id")).strip(),
            comment_id=_as_text(data.get("comment_id")
                                or data.get("comment")).strip(),
            response_text=normalize_space(data.get("response_text")
                                          or data.get("reply")
                                          or data.get("text")),
            modified=_as_bool(data.get("modified")
                              or data.get("revised")
                              or data.get("is_modified")),
            change_summary=normalize_space(data.get("change_summary")
                                           or data.get("changes")
                                           or data.get("modification")),
            change_location=normalize_space(data.get("change_location")
                                            or data.get("location")
                                            or data.get("revision_loc")),
            evidence_ids=_as_text_list(data.get("evidence_ids")
                                       or data.get("evidence_id")),
            declared_tone=(parsed_tone or raw_tone),
            declared_tone_valid=parsed_tone is not None,
            responder=normalize_space(data.get("responder")
                                      or data.get("author")),
            responded_at=normalize_space(data.get("responded_at")
                                         or data.get("responded")),
        )


@dataclass
class ToneFinding:
    """一次对抗性措辞命中。"""

    comment_id: str = ""
    term: str = ""
    severity: str = "high"
    category: str = ""
    position: int = 0
    excerpt: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self.comment_id,
            "term": self.term,
            "severity": self.severity,
            "severity_label": TONE_SEVERITY_LABELS.get(self.severity,
                                                       self.severity),
            "category": self.category,
            "position": self.position,
            "excerpt": self.excerpt,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ToneFinding":
        data = _as_mapping(payload)
        return cls(
            comment_id=_as_text(data.get("comment_id")),
            term=_as_text(data.get("term")),
            severity=_as_text(data.get("severity")) or "high",
            category=_as_text(data.get("category")),
            position=_as_int(data.get("position"), 0),
            excerpt=_as_text(data.get("excerpt")),
        )


@dataclass
class Commitment:
    """从回应文本中抽取的一条承诺（面向后续轮次的动作）。"""

    commitment_id: str = ""
    comment_id: str = ""
    category: str = ""
    marker: str = ""
    statement: str = ""
    status: str = "open"

    def to_dict(self) -> dict[str, Any]:
        return {
            "commitment_id": self.commitment_id,
            "comment_id": self.comment_id,
            "category": self.category,
            "marker": self.marker,
            "statement": self.statement,
            "statement_length": text_length(self.statement),
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Commitment":
        data = _as_mapping(payload)
        return cls(
            commitment_id=_as_text(data.get("commitment_id")),
            comment_id=_as_text(data.get("comment_id")),
            category=_as_text(data.get("category")),
            marker=_as_text(data.get("marker")),
            statement=_as_text(data.get("statement")),
            status=_as_text(data.get("status")) or "open",
        )


@dataclass
class ResponseVerdict:
    """一条意见的最终判定：回应 + 修改落实 + 证据 + 论证要素 + 语气 + 状态。"""

    comment_id: str = ""
    reviewer_id: str = ""
    category: str = ""
    severity: str = SEV_UNSPECIFIED
    sections: list[str] = field(default_factory=list)
    response_id: str = ""
    has_response: bool = False
    response_text: str = ""
    response_chars: int = 0
    response_sha256: str = ""
    modified: bool = False
    change_summary: str = ""
    change_location: str = ""
    location_resolved: bool = False
    location_kind: str = ""
    location_detail: str = ""
    location_anchor: str = ""
    alignment_score: float = 0.0
    evidence_ids: list[str] = field(default_factory=list)
    resolved_evidence_ids: list[str] = field(default_factory=list)
    unknown_evidence_ids: list[str] = field(default_factory=list)
    cited_evidence_ids: list[str] = field(default_factory=list)
    elements: dict[str, bool] = field(default_factory=dict)
    argument_complete: bool = False
    declared_tone: str = ""
    observed_tone: str = TONE_OBSERVED_NEUTRAL
    tone_findings: list[ToneFinding] = field(default_factory=list)
    commitment_count: int = 0
    status: str = STATUS_MISSING_RESPONSE
    issue_codes: list[str] = field(default_factory=list)
    priority_score: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self.comment_id,
            "reviewer_id": self.reviewer_id,
            "category": self.category,
            "category_label": category_label(self.category),
            "severity": self.severity,
            "severity_label": severity_label(self.severity),
            "sections": list(self.sections),
            "response_id": self.response_id,
            "has_response": self.has_response,
            "response_text": self.response_text,
            "response_chars": self.response_chars,
            "response_sha256": self.response_sha256,
            "modified": self.modified,
            "change_summary": self.change_summary,
            "change_location": self.change_location,
            "location_resolved": self.location_resolved,
            "location_kind": self.location_kind,
            "location_detail": self.location_detail,
            "location_anchor": self.location_anchor,
            "alignment_score": _round(self.alignment_score, 6),
            "evidence_ids": list(self.evidence_ids),
            "resolved_evidence_ids": list(self.resolved_evidence_ids),
            "unknown_evidence_ids": list(self.unknown_evidence_ids),
            "cited_evidence_ids": list(self.cited_evidence_ids),
            "evidence_required": self.category == CATEGORY_DISAGREE,
            "elements": {key: bool(self.elements.get(key))
                         for key in ELEMENT_ORDER},
            "argument_complete": self.argument_complete,
            "declared_tone": self.declared_tone,
            "declared_tone_label": tone_label(self.declared_tone),
            "observed_tone": self.observed_tone,
            "tone_finding_total": len(self.tone_findings),
            "tone_findings": [item.to_dict() for item in self.tone_findings],
            "commitment_count": self.commitment_count,
            "status": self.status,
            "status_label": RESPONSE_STATUS_LABELS.get(self.status, "未登记"),
            "issue_codes": list(self.issue_codes),
            "priority_score": self.priority_score,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResponseVerdict":
        data = _as_mapping(payload)
        raw_elements = _as_mapping(data.get("elements"))
        findings = [ToneFinding.from_dict(item) for item
                    in _as_sequence(data.get("tone_findings"))]
        return cls(
            comment_id=_as_text(data.get("comment_id")),
            reviewer_id=_as_text(data.get("reviewer_id")),
            category=_as_text(data.get("category")),
            severity=_as_text(data.get("severity")) or SEV_UNSPECIFIED,
            sections=_as_text_list(data.get("sections")),
            response_id=_as_text(data.get("response_id")),
            has_response=_as_bool(data.get("has_response")),
            response_text=_as_text(data.get("response_text")),
            response_chars=_as_int(data.get("response_chars"), 0),
            response_sha256=_as_text(data.get("response_sha256")),
            modified=_as_bool(data.get("modified")),
            change_summary=_as_text(data.get("change_summary")),
            change_location=_as_text(data.get("change_location")),
            location_resolved=_as_bool(data.get("location_resolved")),
            location_kind=_as_text(data.get("location_kind")),
            location_detail=_as_text(data.get("location_detail")),
            location_anchor=_as_text(data.get("location_anchor")),
            alignment_score=_as_float(data.get("alignment_score"), 0.0),
            evidence_ids=_as_text_list(data.get("evidence_ids")),
            resolved_evidence_ids=_as_text_list(
                data.get("resolved_evidence_ids")),
            unknown_evidence_ids=_as_text_list(data.get("unknown_evidence_ids")),
            cited_evidence_ids=_as_text_list(data.get("cited_evidence_ids")),
            elements={key: _as_bool(raw_elements.get(key))
                      for key in ELEMENT_ORDER},
            argument_complete=_as_bool(data.get("argument_complete")),
            declared_tone=_as_text(data.get("declared_tone")),
            observed_tone=_as_text(data.get("observed_tone"))
            or TONE_OBSERVED_NEUTRAL,
            tone_findings=findings,
            commitment_count=_as_int(data.get("commitment_count"), 0),
            status=_as_text(data.get("status")) or STATUS_MISSING_RESPONSE,
            issue_codes=_as_text_list(data.get("issue_codes")),
            priority_score=_as_int(data.get("priority_score"), 0),
        )

    def is_closed(self) -> bool:
        """该条是否回应齐备且合规。"""
        return self.status == STATUS_CLOSED

    def has_blocking_issue(self) -> bool:
        """是否含阻断级问题（以问题代码集合判定，规则见 collect_issues）。"""
        return any(code not in _WARNING_CODES for code in self.issue_codes)


@dataclass
class SignoffRecord:
    """作者（或导师）对本版回复信的签核记录。"""

    state: str = SIGNOFF_PENDING
    signer: str = ""
    signed_at: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "state_label": signoff_label(self.state),
            "signer": self.signer,
            "signed_at": self.signed_at,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SignoffRecord":
        data = _as_mapping(payload)
        raw_state = normalize_space(data.get("state")
                                    or data.get("status")
                                    or data.get("decision"))
        parsed = parse_signoff(raw_state)
        return cls(
            state=(parsed or raw_state or SIGNOFF_PENDING),
            signer=normalize_space(data.get("signer")
                                   or data.get("author")
                                   or data.get("advisor")),
            signed_at=normalize_space(data.get("signed_at")
                                      or data.get("confirmed_at")
                                      or data.get("timestamp")),
            note=normalize_space(data.get("note") or data.get("comment")),
        )


# ---------------------------------------------------------------------------
# 7. 输入解析：结构不合规立即抛领域异常，不做静默兜底
# ---------------------------------------------------------------------------

_COMMENT_KEYS = ("comments", "review_comments", "意见清单")
_EVIDENCE_KEYS = ("evidence", "evidence_library", "manuscript_evidence", "证据库")
_RESPONSE_KEYS = ("responses", "reply_records", "replies", "回应记录")
_REVISION_KEYS = ("revision", "revised_manuscript", "修订稿")
_SIGNOFF_KEYS = ("signoff", "letter_signoff", "签核记录")

# 092 意见分类结果的结构化 JSON 文件名（可选上游）
UPSTREAM_CLASSIFICATION_JSON = "092_review_classification.json"


def _pick_key(payload: Mapping[str, Any],
              candidates: Sequence[str]) -> tuple[str, Any]:
    """从多个候选键名中取第一个存在的键；返回 (键名, 值)。"""
    for key in candidates:
        if key in payload:
            return key, payload[key]
    return candidates[0], None


def _check_unique(items: Sequence[Any], attr: str, *, where: str) -> None:
    """编号去重（按规范化形式比较），重复即输入不合规。"""
    seen: dict[str, int] = {}
    for index, item in enumerate(items):
        key = normalize_key(getattr(item, attr))
        if not key:
            raise ReplySchemaError(f"{where} 第 {index + 1} 条 {attr} 为空")
        if key in seen:
            raise ReplySchemaError(
                f"{where} 的 {attr} 重复：{getattr(item, attr)!r}"
                f"（第 {seen[key] + 1} 条与第 {index + 1} 条）")
        seen[key] = index


def parse_comments(payload: Mapping[str, Any]) -> list[ReviewComment]:
    """解析 092 意见分类清单：编号必填且唯一，正文不得为空，类别须可归一。"""
    key, raw = _pick_key(payload, _COMMENT_KEYS)
    if raw is None:
        raise ReplySchemaError(f"093 输入缺字段 {key!r}（092 意见分类清单）")
    if not isinstance(raw, list):
        raise ReplySchemaError(f"093 输入的 {key} 必须是列表")
    if not raw:
        raise ReplySchemaError("093 输入的意见清单为空：没有意见就无从回复")
    comments: list[ReviewComment] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ReplySchemaError(f"{key} 第 {index + 1} 条不是对象")
        comment = ReviewComment.from_dict(item)
        if not comment.comment_id:
            raise ResponseIdentityError(f"{key} 第 {index + 1} 条缺少 comment_id")
        if not comment.text:
            raise ReplySchemaError(
                f"意见 {comment.comment_id} 缺少正文，无法逐条回复")
        comments.append(comment)
    _check_unique(comments, "comment_id", where="092 意见分类清单")
    return comments


def parse_evidence(payload: Mapping[str, Any]) -> list[EvidenceItem]:
    """解析证据库：编号必填且唯一；空库允许（不同意项会因此判理由不足）。"""
    key, raw = _pick_key(payload, _EVIDENCE_KEYS)
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ReplySchemaError(f"093 输入的 {key} 必须是列表")
    items: list[EvidenceItem] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ReplySchemaError(f"{key} 第 {index + 1} 条不是对象")
        evidence = EvidenceItem.from_dict(item)
        if not evidence.evidence_id:
            raise EvidenceRegistryError(
                f"{key} 第 {index + 1} 条缺少 evidence_id")
        items.append(evidence)
    _check_unique(items, "evidence_id", where="稿件证据库")
    return items


def parse_responses(payload: Mapping[str, Any],
                    comment_index: Mapping[str, ReviewComment]) \
        -> list[ResponseRecord]:
    """解析回应记录：comment_id 必填，必须指向已知意见。

    注意：指向未知意见的回应**不抛错**，而是留到判定阶段登记为「悬空回应」，
    因为作者可能先行写了回应再补录意见编号；但同一条意见重复登记两份回应
    在这里即判输入不合规（每条意见应当只有一份回应）。
    """
    key, raw = _pick_key(payload, _RESPONSE_KEYS)
    if raw is None:
        raise ReplySchemaError(f"093 输入缺字段 {key!r}（逐条回应记录）")
    if not isinstance(raw, list):
        raise ReplySchemaError(f"093 输入的 {key} 必须是列表")
    responses: list[ResponseRecord] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ReplySchemaError(f"{key} 第 {index + 1} 条不是对象")
        response = ResponseRecord.from_dict(item)
        if not response.comment_id:
            raise ResponseIdentityError(
                f"{key} 第 {index + 1} 条缺少 comment_id")
        if not response.response_id:
            response.response_id = f"RS-{index + 1:03d}"
        responses.append(response)
    seen: dict[str, int] = {}
    for index, response in enumerate(responses):
        key_value = normalize_key(response.comment_id)
        if key_value in seen:
            raise ReplySchemaError(
                f"{key} 中意见 {response.comment_id!r} 登记了多份回应"
                f"（第 {seen[key_value] + 1} 条与第 {index + 1} 条）；"
                "每条意见应当只有一份回应")
        seen[key_value] = index
    return responses


def parse_revision(payload: Mapping[str, Any]) -> RevisionDocument:
    """解析修订稿：正文必填（用于定位修改位置），章节号不得重复。"""
    key, raw = _pick_key(payload, _REVISION_KEYS)
    if raw is None:
        raise RevisionDocumentError(
            "093 输入缺字段 'revision'（修订稿正文）：没有修订稿就无法"
            "核对「修改位置可定位」")
    if not isinstance(raw, Mapping):
        raise RevisionDocumentError("093 输入的 revision 必须是对象")
    document = RevisionDocument.from_dict(raw)
    if not document.text.strip():
        raise RevisionDocumentError("修订稿正文为空，无法定位修改位置")
    _check_unique(document.sections, "section_id", where="修订稿章节表")
    return document


def parse_signoff_payload(payload: Mapping[str, Any]) -> SignoffRecord:
    """解析签核记录；缺记录时按「待签核」如实登记，不自动通过。"""
    key, raw = _pick_key(payload, _SIGNOFF_KEYS)
    if raw is None:
        return SignoffRecord(state=SIGNOFF_PENDING)
    if not isinstance(raw, Mapping):
        raise ReplySchemaError(f"093 输入的 {key} 必须是对象")
    return SignoffRecord.from_dict(raw)


def parse_input(payload: Any) -> dict[str, Any]:
    """把整份输入解析为各部分模型；缺字段立即抛错。"""
    if not isinstance(payload, Mapping):
        raise ReplySchemaError(
            f"093 输入必须是 JSON 对象，收到 {type(payload).__name__}")
    comments = parse_comments(payload)
    comment_index = {normalize_key(item.comment_id): item for item in comments}
    evidence = parse_evidence(payload)
    responses = parse_responses(payload, comment_index)
    revision = parse_revision(payload)
    signoff = parse_signoff_payload(payload)
    return {
        "raw": {str(key): value for key, value in payload.items()},
        "synthetic": _as_bool(payload.get("synthetic"), default=False),
        "notice": _as_text(payload.get("notice")).strip(),
        "submission_ref": normalize_space(payload.get("submission_ref")
                                          or payload.get("manuscript_ref")),
        "review_id": normalize_space(payload.get("review_id")
                                     or payload.get("review_round")),
        "venue": normalize_space(payload.get("venue")),
        "comments": comments,
        "evidence": evidence,
        "responses": responses,
        "revision": revision,
        "signoff": signoff,
    }


# ---------------------------------------------------------------------------
# 8. 核心算法一：修改位置在修订稿中的字符串定位
# ---------------------------------------------------------------------------


def extract_line_anchor(location: str) -> int | None:
    """从修改位置字符串中解析行号；解析不出返回 None。"""
    text = normalize_space(location)
    if not text:
        return None
    for pattern in LINE_ANCHOR_RES:
        match = pattern.search(text)
        if match:
            value = _as_int(match.group(1), 0)
            if value > 0:
                return value
    return None


def find_section_anchor(location: str,
                        section_index: Mapping[str, RevisionSection]) \
        -> tuple[str, RevisionSection] | None:
    """在章节表中查找与修改位置匹配的章节锚点。

    匹配要求章节号出现在位置串中，且左右不是数字/字母/小数点，避免
    「3.2 节」误命中「12.2 节」这类情形。
    """
    text = normalize_space(location)
    if not text:
        return None
    for section_id, section in section_index.items():
        raw_id = section.section_id
        if not raw_id:
            continue
        pattern = re.compile(
            r"(?<![0-9A-Za-z.])" + re.escape(raw_id) + r"(?![0-9])")
        if pattern.search(text):
            return raw_id, section
        title_key = normalize_key(section.title)
        if len(title_key) >= 2 and title_key in normalize_key(text):
            return raw_id, section
    return None


def find_text_anchor(location: str, revision_text: str) -> int | None:
    """在修订稿正文中查找与修改位置相符的片段（位置串本身出现在正文中）。

    先用「字符之间允许出现空白与连接号」的正则在**原文**中定位，
    这样返回的偏移量可以直接切出原文片段；找不到再退回到规范化比较。

    返回原文中的起始偏移；找不到返回 None。
    """
    raw = normalize_space(location)
    if len(raw) < 2:
        return None
    pieces = [re.escape(char) for char in raw
              if char.isalnum() or CJK_RE.match(char)]
    if not pieces:
        return None
    pattern = re.compile(r"[\s\-–—]*".join(pieces))
    match = pattern.search(fold_unicode(revision_text))
    if match is None:
        return None
    return match.start()


def resolve_change_location(location: str,
                            revision: RevisionDocument) \
        -> dict[str, Any]:
    """在修订稿中定位修改位置。

    依次尝试三种锚点：
      1. **章节锚点**：位置串中出现已登记的章节号（或章节标题）；
      2. **行号锚点**：位置串给出「第 N 行 / L N / line N」，且该行存在非空内容；
      3. **正文锚点**：位置串本身出现在修订稿正文中。

    返回字典：resolved / kind / detail / anchor_text / alignment_source。
    """
    text = normalize_space(location)
    result: dict[str, Any] = {
        "resolved": False,
        "kind": "",
        "detail": "",
        "anchor_text": "",
        "alignment_source": "",
    }
    if not text:
        result["detail"] = "未给出修改位置"
        return result

    section_hit = find_section_anchor(text, revision.section_index())
    if section_hit is not None:
        raw_id, section = section_hit
        result.update({
            "resolved": True,
            "kind": "section",
            "detail": f"章节锚点：第 {raw_id} 节"
                       f"（{section.title or '未命名章节'}）",
            "anchor_text": section.body,
            "alignment_source": "section",
        })
        return result

    line_number = extract_line_anchor(text)
    if line_number is not None:
        lines = revision.lines()
        if line_number <= len(lines):
            anchor = lines[line_number - 1]
            if anchor.strip():
                result.update({
                    "resolved": True,
                    "kind": "line",
                    "detail": f"行号锚点：第 {line_number} 行"
                               f"（修订稿共 {len(lines)} 行）",
                    "anchor_text": anchor.strip(),
                    "alignment_source": "line",
                })
                return result
        result["detail"] = (f"行号锚点：第 {line_number} 行超出修订稿范围"
                            f"（共 {len(revision.lines())} 行）或该行为空")
        result["kind"] = "line"
        return result

    position = find_text_anchor(text, revision.text)
    if position is not None:
        snippet = revision.text[max(0, position - 20):position + LOCATION_CONTEXT_CHARS]
        result.update({
            "resolved": True,
            "kind": "text",
            "detail": "正文锚点：修改位置串在修订稿正文中出现",
            "anchor_text": normalize_space(snippet),
            "alignment_source": "text",
        })
        return result

    result["detail"] = "未能在修订稿中定位该修改位置（章节/行号/正文三种锚点均未命中）"
    result["kind"] = "unresolved"
    return result


def compute_alignment(comment_text: str, anchor_text: str) -> float:
    """修改位置与意见原文的词元重合度（Jaccard），用于提示人工复核。

    这是可复算的相似度，不是对「改动是否切题」的判断；分数偏低只登记为
    提示级问题，不阻断回复信。
    """
    if not normalize_space(anchor_text):
        return 0.0
    return _round(token_jaccard(comment_text, anchor_text), 6)


# ---------------------------------------------------------------------------
# 9. 核心算法二：礼貌论证要素检测与语气合规审计
# ---------------------------------------------------------------------------


def detect_argument_elements(text: str,
                             evidence_ids: Sequence[str] = (),
                             evidence_index: Mapping[str, EvidenceItem] | None = None) \
        -> dict[str, Any]:
    """检测回应文本中的礼貌论证要素。

    要素定义（只标记表达方式，不含任何学术内容）：
      * fact       事实陈述：出现「根据/数据/记录」类措辞，或直接引用了
                    已登记证据的编号；
      * reason     理由：出现因果或推论连接词；
      * limitation 局限承认：出现「局限/有待/未覆盖」类措辞；
      * courtesy   礼貌用语：出现「感谢/谢谢」类措辞（附加要素）。

    返回 {"elements": {要素: bool}, "matched": {要素: [命中词]}}。
    """
    body = normalize_space(text)
    body_key = normalize_key(body)
    matched: dict[str, list[str]] = {}

    fact_hits: list[str] = []
    for marker in FACT_MARKERS:
        if find_term_positions(body, marker):
            fact_hits.append(marker)
    for evidence_id in evidence_ids:
        key = normalize_key(evidence_id)
        if key and key in body_key:
            fact_hits.append(evidence_id)
    if fact_hits:
        matched[ELEMENT_FACT] = fact_hits

    reason_hits = [marker for marker in REASON_MARKERS
                   if find_term_positions(body, marker)]
    if reason_hits:
        matched[ELEMENT_REASON] = reason_hits

    limitation_hits = [marker for marker in LIMITATION_MARKERS
                       if find_term_positions(body, marker)]
    if limitation_hits:
        matched[ELEMENT_LIMITATION] = limitation_hits

    courtesy_hits = [marker for marker in COURTESY_MARKERS
                     if find_term_positions(body, marker)]
    if courtesy_hits:
        matched[ELEMENT_COURTESY] = courtesy_hits

    elements = {key: key in matched for key in ELEMENT_ORDER}
    return {"elements": elements, "matched": matched}


def audit_tone(text: str, comment_id: str = "") -> list[ToneFinding]:
    """扫描回应文本中的对抗性措辞，命中即返回 ToneFinding 列表。"""
    body = _as_text(text)
    if not body.strip():
        return []
    folded = fold_unicode(body).casefold()
    findings: list[ToneFinding] = []
    for term, severity, category in TONE_ADVERSARIAL_TERMS:
        for position in find_term_positions(body, term):
            start = max(0, position - 18)
            findings.append(ToneFinding(
                comment_id=comment_id,
                term=term,
                severity=severity,
                category=category,
                position=position,
                excerpt=normalize_space(body[start:position + len(term) + 18]),
            ))
    findings.sort(key=lambda item: (item.position, item.term))
    return findings


def observed_tone(findings: Sequence[ToneFinding],
                  elements: Mapping[str, bool]) -> str:
    """由扫描结果推出实测语气标签。"""
    if findings:
        return TONE_OBSERVED_ADVERSARIAL
    if elements.get(ELEMENT_COURTESY):
        return TONE_OBSERVED_COURTEOUS
    return TONE_OBSERVED_NEUTRAL


def extract_commitments(text: str, comment_id: str = "",
                        category: str = "") -> list[Commitment]:
    """从回应文本中抽取承诺条目（面向后续轮次的动作），形成承诺清单。

    抽取单位是**子句**：先按句读切句，再按中英文逗号切子句；只要子句中
    出现承诺标记词，即登记为一条承诺，并保留所在整句作为 ``statement``。
    这样「……，并且……」式并列的两项承诺会被登记为两条而不是一条。
    """
    commitments: list[Commitment] = []
    sequence = 0
    for sentence in split_sentences(text):
        clauses = split_clauses(sentence)
        for clause in clauses:
            matched = [marker for marker in COMMITMENT_MARKERS
                       if find_term_positions(clause, marker)]
            if not matched:
                continue
            sequence += 1
            commitments.append(Commitment(
                commitment_id=f"CM-{comment_id or 'NA'}-{sequence:03d}",
                comment_id=comment_id,
                category=category,
                marker=matched[0],
                statement=sentence,
                status="open",
            ))
    return commitments


# ---------------------------------------------------------------------------
# 10. 核心算法三：逐条判定（覆盖 / 必须改 / 不同意 / 语气）
# ---------------------------------------------------------------------------


def group_responses(responses: Sequence[ResponseRecord]) \
        -> dict[str, list[ResponseRecord]]:
    """按意见编号分组回应记录（键为规范化意见编号）。"""
    grouped: dict[str, list[ResponseRecord]] = {}
    for response in responses:
        grouped.setdefault(normalize_key(response.comment_id),
                           []).append(response)
    return grouped


def check_must_fix(response: ResponseRecord,
                   location: Mapping[str, Any],
                   alignment: float,
                   min_change_summary_chars: int,
                   weak_alignment_threshold: float) -> list[str]:
    """核对必须改项：是否已修改、是否有修改说明、修改位置能否定位。

    返回问题代码列表；定位与重合度由调用方算好后传入，保证同一份判定
    在总账、CSV 与主产物中口径一致。
    """
    codes: list[str] = []
    if not response.modified:
        codes.append(CODE_MUST_FIX_NOT_MODIFIED)
    if text_length(response.change_summary) < max(1, min_change_summary_chars):
        codes.append(CODE_MUST_FIX_NO_SUMMARY)
    if not normalize_space(response.change_location):
        codes.append(CODE_LOCATION_MISSING)
    elif not _as_bool(location.get("resolved")):
        codes.append(CODE_LOCATION_UNRESOLVED)
    elif alignment < weak_alignment_threshold:
        codes.append(CODE_LOCATION_WEAK_ALIGNMENT)
    return codes


def resolve_evidence_citations(
        response: ResponseRecord,
        evidence_index: Mapping[str, EvidenceItem]) \
        -> tuple[list[str], list[str], list[str]]:
    """核对回应记录中的证据引用。

    返回 (已登记证据编号, 未登记证据编号, 回应正文中明确出现的证据编号)。
    「正文明确出现」要求编号本身出现在回应文本里——否则证据只登记在
    表格里而没有真正写进回复信。
    """
    resolved: list[str] = []
    unknown: list[str] = []
    cited: list[str] = []
    body_key = normalize_key(response.response_text)
    for evidence_id in response.evidence_ids:
        key = normalize_key(evidence_id)
        if key in evidence_index:
            resolved.append(evidence_id)
            if key and key in body_key:
                cited.append(evidence_id)
        else:
            unknown.append(evidence_id)
    return resolved, unknown, cited


def check_disagree(response: ResponseRecord,
                   resolved: Sequence[str],
                   unknown: Sequence[str],
                   cited: Sequence[str],
                   elements: Mapping[str, bool]) -> list[str]:
    """核对不同意项：证据引用是否成立、礼貌论证要素是否齐备。

    返回问题代码列表。
    """
    codes: list[str] = []
    if not response.evidence_ids:
        codes.append(CODE_DISAGREE_EVIDENCE_MISSING)
    else:
        if unknown:
            codes.append(CODE_DISAGREE_EVIDENCE_UNKNOWN)
        if not resolved:
            codes.append(CODE_DISAGREE_EVIDENCE_MISSING)
        elif not cited:
            codes.append(CODE_DISAGREE_EVIDENCE_NOT_CITED)
    argument_complete = all(bool(elements.get(key))
                            for key in REQUIRED_ELEMENTS)
    if not argument_complete:
        codes.append(CODE_ARGUMENT_INCOMPLETE)
        if not elements.get(ELEMENT_FACT):
            codes.append(CODE_ARGUMENT_FACT_MISSING)
        if not elements.get(ELEMENT_REASON):
            codes.append(CODE_ARGUMENT_REASON_MISSING)
        if not elements.get(ELEMENT_LIMITATION):
            codes.append(CODE_ARGUMENT_LIMITATION_MISSING)
    if not elements.get(ELEMENT_COURTESY):
        codes.append(CODE_ARGUMENT_COURTESY_MISSING)
    return codes


def derive_status(codes: Sequence[str], category: str,
                  has_response: bool) -> str:
    """由问题代码推导该条的闭环状态（优先级从高到低）。

    顺序：未回应 > 重复/悬空 > 必须改未修改 > 必须改缺说明 > 位置不可定位 >
          证据编号未登记 > 完全没引用已登记证据 > 论证不完整 >
          证据编号未写进正文 > 回应过短 > 语气需润色 > 已闭环。

    「论证不完整」排在「证据编号未写进正文」之前：事实/理由/局限三要素缺失
    是「有理有据」的实质缺陷，而编号只在正文重复一次属于可追溯性瑕疵。
    """
    code_set = set(codes)
    if not has_response:
        return STATUS_MISSING_RESPONSE
    if CODE_DUPLICATE_RESPONSE in code_set:
        return STATUS_DUPLICATE_RESPONSE
    if CODE_DANGLING_RESPONSE in code_set:
        return STATUS_DANGLING_RESPONSE
    if CODE_MUST_FIX_NOT_MODIFIED in code_set:
        return STATUS_MUST_FIX_UNMODIFIED
    if CODE_MUST_FIX_NO_SUMMARY in code_set:
        return STATUS_MUST_FIX_INCOMPLETE
    if (CODE_LOCATION_MISSING in code_set
            or CODE_LOCATION_UNRESOLVED in code_set):
        return STATUS_LOCATION_UNRESOLVED
    if CODE_DISAGREE_EVIDENCE_UNKNOWN in code_set:
        return STATUS_DISAGREE_EVIDENCE_UNKNOWN
    if CODE_DISAGREE_EVIDENCE_MISSING in code_set:
        return STATUS_DISAGREE_EVIDENCE_MISSING
    if CODE_ARGUMENT_INCOMPLETE in code_set:
        return STATUS_ARGUMENT_INCOMPLETE
    if CODE_DISAGREE_EVIDENCE_NOT_CITED in code_set:
        return STATUS_DISAGREE_EVIDENCE_NOT_CITED
    if CODE_RESPONSE_TOO_SHORT in code_set:
        return STATUS_RESPONSE_TOO_SHORT
    if CODE_TONE_ADVERSARIAL in code_set:
        return STATUS_TONE_CONFLICT
    if category and category not in CATEGORY_ORDER:
        return STATUS_MISSING_RESPONSE
    return STATUS_CLOSED


def compute_priority(verdict: ResponseVerdict) -> int:
    """复算一条意见的处理优先级分数。

    分数 = 10 × 类别权重 + 6 × 严重度权重 + 4 × 已登记证据数(上限 3)
         + 3 × 论证要素数；未分类的类别权重记 0。
    """
    category_weight = {
        CATEGORY_MUST_FIX: 3,
        CATEGORY_DISCUSS: 2,
        CATEGORY_DISAGREE: 1,
    }.get(verdict.category, 0)
    evidence_count = min(3, len(verdict.resolved_evidence_ids))
    element_count = sum(1 for key in ELEMENT_ORDER
                        if verdict.elements.get(key))
    return (PRIORITY_CATEGORY_FACTOR * category_weight
            + PRIORITY_SEVERITY_FACTOR * severity_weight(verdict.severity)
            + PRIORITY_EVIDENCE_FACTOR * evidence_count
            + PRIORITY_ELEMENT_FACTOR * element_count)


def build_verdicts(comments: Sequence[ReviewComment],
                   responses: Sequence[ResponseRecord],
                   evidence: Sequence[EvidenceItem],
                   revision: RevisionDocument,
                   *,
                   min_response_chars: int = MIN_RESPONSE_CHARS,
                   min_change_summary_chars: int = MIN_CHANGE_SUMMARY_CHARS,
                   weak_alignment_threshold: float = WEAK_ALIGNMENT_THRESHOLD) \
        -> tuple[list[ResponseVerdict], list[Commitment]]:
    """为每条意见生成唯一判定：回应、修改落实、证据、论证要素与语气状态。"""
    evidence_index = {normalize_key(item.evidence_id): item
                      for item in evidence}
    response_groups = group_responses(responses)
    verdicts: list[ResponseVerdict] = []
    commitments: list[Commitment] = []
    used_evidence: set[str] = set()

    for comment in comments:
        key = normalize_key(comment.comment_id)
        matched = response_groups.get(key, [])
        codes: list[str] = []
        verdict = ResponseVerdict(
            comment_id=comment.comment_id,
            reviewer_id=comment.reviewer_id,
            category=comment.category if comment.category_valid else "",
            severity=comment.severity,
            sections=list(comment.sections),
        )
        if not matched:
            verdict.has_response = False
            verdict.status = STATUS_MISSING_RESPONSE
            codes.append(CODE_MISSING_RESPONSE)
            verdict.elements = {item: False for item in ELEMENT_ORDER}
            verdict.issue_codes = sorted(set(codes))
            verdict.priority_score = compute_priority(verdict)
            verdicts.append(verdict)
            continue

        response = matched[0]
        verdict.has_response = True
        verdict.response_id = response.response_id
        verdict.response_text = response.response_text
        verdict.response_chars = text_length(response.response_text)
        verdict.response_sha256 = sha256_text(normalize_space(response.response_text))
        verdict.modified = response.modified
        verdict.change_summary = response.change_summary
        verdict.change_location = response.change_location
        verdict.declared_tone = response.declared_tone
        verdict.evidence_ids = list(response.evidence_ids)

        if verdict.response_chars < max(1, min_response_chars):
            codes.append(CODE_RESPONSE_TOO_SHORT)

        detection = detect_argument_elements(
            response.response_text, response.evidence_ids, evidence_index)
        verdict.elements = dict(detection["elements"])

        location = resolve_change_location(response.change_location, revision)
        verdict.location_resolved = bool(location.get("resolved"))
        verdict.location_kind = _as_text(location.get("kind"))
        verdict.location_detail = _as_text(location.get("detail"))
        verdict.location_anchor = _as_text(location.get("anchor_text"))
        verdict.alignment_score = compute_alignment(
            comment.text, verdict.location_anchor)

        resolved_ids, unknown_ids, cited_ids = resolve_evidence_citations(
            response, evidence_index)
        verdict.resolved_evidence_ids = list(resolved_ids)
        verdict.unknown_evidence_ids = list(unknown_ids)
        verdict.cited_evidence_ids = list(cited_ids)

        if verdict.category == CATEGORY_MUST_FIX:
            codes.extend(check_must_fix(
                response, location, verdict.alignment_score,
                min_change_summary_chars, weak_alignment_threshold))
        elif verdict.category == CATEGORY_DISAGREE:
            codes.extend(check_disagree(
                response, resolved_ids, unknown_ids, cited_ids,
                verdict.elements))
            verdict.argument_complete = all(
                bool(verdict.elements.get(key)) for key in REQUIRED_ELEMENTS)
            if response.modified:
                codes.append(CODE_DISAGREE_MARKED_MODIFIED)
        else:
            verdict.argument_complete = all(
                bool(verdict.elements.get(key)) for key in REQUIRED_ELEMENTS)

        for evidence_id in verdict.resolved_evidence_ids:
            used_evidence.add(normalize_key(evidence_id))

        findings = audit_tone(response.response_text, comment.comment_id)
        verdict.tone_findings = findings
        if findings:
            codes.append(CODE_TONE_ADVERSARIAL)
        verdict.observed_tone = observed_tone(findings, verdict.elements)

        if (response.declared_tone
                and response.declared_tone_valid
                and response.declared_tone in (TONE_NEUTRAL, TONE_FORMAL,
                                               TONE_POLITE, TONE_COURTEOUS)
                and verdict.observed_tone == TONE_OBSERVED_ADVERSARIAL):
            codes.append(CODE_TONE_LABEL_MISMATCH)

        extracted = extract_commitments(response.response_text,
                                        comment.comment_id, verdict.category)
        commitments.extend(extracted)
        verdict.commitment_count = len(extracted)

        verdict.issue_codes = sorted(set(codes))
        verdict.status = derive_status(verdict.issue_codes, verdict.category,
                                       True)
        verdict.priority_score = compute_priority(verdict)
        verdicts.append(verdict)

    # 悬空回应：指向不在意见清单中的回应记录
    comment_keys = {normalize_key(item.comment_id) for item in comments}
    for response in responses:
        if normalize_key(response.comment_id) in comment_keys:
            continue
        codes = [CODE_DANGLING_RESPONSE]
        verdict = ResponseVerdict(
            comment_id=response.comment_id,
            category=CATEGORY_DISCUSS,
            severity=SEV_UNSPECIFIED,
            response_id=response.response_id,
            has_response=True,
            response_text=response.response_text,
            response_chars=text_length(response.response_text),
            response_sha256=sha256_text(normalize_space(response.response_text)),
            modified=response.modified,
            change_summary=response.change_summary,
            change_location=response.change_location,
            declared_tone=response.declared_tone,
            elements={item: False for item in ELEMENT_ORDER},
            issue_codes=codes,
            status=STATUS_DANGLING_RESPONSE,
        )
        verdict.tone_findings = audit_tone(response.response_text,
                                           response.comment_id)
        verdict.observed_tone = observed_tone(verdict.tone_findings,
                                              verdict.elements)
        verdict.priority_score = compute_priority(verdict)
        verdicts.append(verdict)

    return verdicts, commitments


def collect_issues(verdicts: Sequence[ResponseVerdict],
                   evidence: Sequence[EvidenceItem],
                   commitments: Sequence[Commitment],
                   signoff: SignoffRecord) -> list[dict[str, Any]]:
    """汇总问题清单：阻断级与提示级分开登记。"""
    issues: list[dict[str, Any]] = []
    for verdict in verdicts:
        for code in verdict.issue_codes:
            severity = (SEVERITY_WARNING if code in _WARNING_CODES
                        else SEVERITY_BLOCKING)
            issues.append({
                "code": code,
                "severity": severity,
                "comment_id": verdict.comment_id,
                "category": verdict.category,
                "detail": _issue_detail(code, verdict),
            })
    for commitment in commitments:
        if not commitment.comment_id:
            issues.append({
                "code": CODE_COMMITMENT_UNLINKED,
                "severity": SEVERITY_WARNING,
                "comment_id": "",
                "category": commitment.category,
                "detail": f"承诺 {commitment.commitment_id} 未关联到具体意见",
            })
    used: set[str] = set()
    for verdict in verdicts:
        for evidence_id in verdict.resolved_evidence_ids:
            used.add(normalize_key(evidence_id))
    for item in evidence:
        if normalize_key(item.evidence_id) not in used:
            issues.append({
                "code": CODE_EVIDENCE_UNUSED,
                "severity": SEVERITY_WARNING,
                "comment_id": "",
                "category": "",
                "detail": f"证据 {item.evidence_id} 已登记但未被任何回应引用",
            })
    if not signoff.signer:
        issues.append({
            "code": CODE_SIGNOFF_MISSING,
            "severity": SEVERITY_WARNING,
            "comment_id": "",
            "category": "",
            "detail": "没有签核记录：回复信尚未由作者确认",
        })
    elif signoff.state == SIGNOFF_PENDING:
        issues.append({
            "code": CODE_SIGNOFF_PENDING,
            "severity": SEVERITY_WARNING,
            "comment_id": "",
            "category": "",
            "detail": "签核状态为待签核：程序不代替作者确认",
        })
    stamp = parse_iso_datetime(signoff.signed_at)
    if signoff.signed_at and stamp is None:
        issues.append({
            "code": CODE_SIGNOFF_TIMESTAMP_INVALID,
            "severity": SEVERITY_WARNING,
            "comment_id": "",
            "category": "",
            "detail": "签核时间戳无法解析",
        })
    elif stamp is not None and not has_timezone(stamp):
        issues.append({
            "code": CODE_SIGNOFF_TIMESTAMP_NO_TZ,
            "severity": SEVERITY_WARNING,
            "comment_id": "",
            "category": "",
            "detail": "签核时间戳缺少时区信息",
        })
    issues.sort(key=lambda entry: (
        VIOLATION_ORDER.get(entry["severity"], 9),
        entry["code"], entry["comment_id"], entry["detail"]))
    return issues


def _issue_detail(code: str, verdict: ResponseVerdict) -> str:
    """问题代码 -> 可读说明（只描述事实，不给学术判断）。"""
    mapping: dict[str, str] = {
        CODE_MISSING_RESPONSE: "该条意见没有回应记录",
        CODE_DUPLICATE_RESPONSE: "该条意见登记了多份回应",
        CODE_DANGLING_RESPONSE: "该条回应指向不存在的意见编号",
        CODE_RESPONSE_TOO_SHORT: "回应正文过短，无法逐条复核",
        CODE_MUST_FIX_NOT_MODIFIED: "必须改项未标记为已修改",
        CODE_MUST_FIX_NO_SUMMARY: "必须改项缺少修改说明",
        CODE_LOCATION_MISSING: "未给出修改位置",
        CODE_LOCATION_UNRESOLVED: "修改位置在修订稿中无法定位",
        CODE_LOCATION_WEAK_ALIGNMENT: "修改位置与意见原文的词元重合度偏低，需人工复核",
        CODE_DISAGREE_EVIDENCE_MISSING: "不同意项没有引用已登记证据",
        CODE_DISAGREE_EVIDENCE_UNKNOWN: "不同意项引用了未登记的证据编号",
        CODE_DISAGREE_EVIDENCE_NOT_CITED: "不同意项引用的证据编号未出现在回应正文中",
        CODE_ARGUMENT_FACT_MISSING: "不同意项的回应缺少事实陈述",
        CODE_ARGUMENT_REASON_MISSING: "不同意项的回应缺少理由",
        CODE_ARGUMENT_LIMITATION_MISSING: "不同意项的回应缺少局限承认",
        CODE_ARGUMENT_COURTESY_MISSING: "不同意项的回应缺少礼貌用语",
        CODE_ARGUMENT_INCOMPLETE: "不同意项的事实陈述/理由/局限承认三要素未齐备",
        CODE_TONE_ADVERSARIAL: "回应正文命中对抗性措辞，需润色",
        CODE_TONE_LABEL_MISMATCH: "作者自报语气与实测语气不一致",
        CODE_DISAGREE_MARKED_MODIFIED: "不同意项被标记为已修改，与「不采纳」矛盾",
        CODE_SIGNOFF_MISSING: "没有签核记录",
        CODE_SIGNOFF_PENDING: "签核状态为待签核",
        CODE_SIGNOFF_TIMESTAMP_INVALID: "签核时间戳无法解析",
        CODE_SIGNOFF_TIMESTAMP_NO_TZ: "签核时间戳缺少时区信息",
        CODE_COMMITMENT_UNLINKED: "承诺未关联到具体意见",
        CODE_REVISION_MISSING: "缺少修订稿材料",
        CODE_EVIDENCE_UNUSED: "证据已登记但未被引用",
    }
    return mapping.get(code, code)


# ---------------------------------------------------------------------------
# 11. 核心算法四：分布统计、门禁与优先级
# ---------------------------------------------------------------------------


def linked_verdicts(verdicts: Sequence[ResponseVerdict]) \
        -> list[ResponseVerdict]:
    """只保留与意见清单对应的判定（剔除指向清单外意见的悬空回应）。"""
    return [item for item in verdicts
            if item.status != STATUS_DANGLING_RESPONSE]


def compute_category_counts(verdicts: Sequence[ResponseVerdict]) \
        -> dict[str, int]:
    """三类计数：未回应的意见不计入任何一类；悬空回应不计入任何一类。"""
    counts = {key: 0 for key in CATEGORY_ORDER}
    for verdict in linked_verdicts(verdicts):
        if verdict.category in counts and verdict.has_response:
            counts[verdict.category] += 1
    return counts


def compute_summary(comments: Sequence[ReviewComment],
                    responses: Sequence[ResponseRecord],
                    evidence: Sequence[EvidenceItem],
                    verdicts: Sequence[ResponseVerdict],
                    commitments: Sequence[Commitment],
                    issues: Sequence[Mapping[str, Any]],
                    signoff: SignoffRecord) -> dict[str, Any]:
    """总账：覆盖率、类别分布、论证完整率、语气合规率与承诺条数。"""
    comment_total = len(comments)
    linked = linked_verdicts(verdicts)
    responded_total = sum(1 for item in linked if item.has_response)
    missing_total = sum(1 for item in linked if not item.has_response)
    dangling_total = len(verdicts) - len(linked)
    counts = compute_category_counts(verdicts)
    must_fix_total = counts.get(CATEGORY_MUST_FIX, 0)
    must_fix_located = sum(
        1 for item in linked
        if item.category == CATEGORY_MUST_FIX and item.location_resolved)
    must_fix_modified = sum(
        1 for item in linked
        if item.category == CATEGORY_MUST_FIX and item.modified)
    disagree_total = counts.get(CATEGORY_DISAGREE, 0)
    disagree_evidence_ok = sum(
        1 for item in linked
        if item.category == CATEGORY_DISAGREE
        and item.resolved_evidence_ids and not item.unknown_evidence_ids)
    disagree_argument_ok = sum(
        1 for item in linked
        if item.category == CATEGORY_DISAGREE and item.argument_complete)
    tone_hit_total = sum(len(item.tone_findings) for item in linked)
    tone_flagged = sum(1 for item in linked if item.tone_findings)
    closed_total = sum(1 for item in linked if item.is_closed())
    blocking_count = sum(1 for issue in issues
                         if issue.get("severity") == SEVERITY_BLOCKING)
    warning_count = sum(1 for issue in issues
                        if issue.get("severity") == SEVERITY_WARNING)
    lower, upper, center = wilson_interval(responded_total, comment_total)
    element_totals = {
        key: sum(1 for item in linked if item.elements.get(key))
        for key in ELEMENT_ORDER
    }
    return {
        "comment_total": comment_total,
        "response_total": len(responses),
        "responded_total": responded_total,
        "missing_total": missing_total,
        "dangling_total": dangling_total,
        "coverage_ratio": _round(_safe_ratio(responded_total, comment_total), 6),
        "coverage_interval_lower": _round(lower, 6),
        "coverage_interval_upper": _round(upper, 6),
        "coverage_interval_center": _round(center, 6),
        "category_counts": dict(counts),
        "category_ratios": {
            key: _round(_safe_ratio(counts.get(key, 0), comment_total), 6)
            for key in CATEGORY_ORDER},
        "must_fix_total": must_fix_total,
        "must_fix_modified_total": must_fix_modified,
        "must_fix_located_total": must_fix_located,
        "must_fix_compliance_ratio": _round(
            _safe_ratio(must_fix_located, must_fix_total), 6),
        "disagree_total": disagree_total,
        "disagree_evidence_ok_total": disagree_evidence_ok,
        "disagree_evidence_ratio": _round(
            _safe_ratio(disagree_evidence_ok, disagree_total), 6),
        "disagree_argument_ok_total": disagree_argument_ok,
        "disagree_argument_ratio": _round(
            _safe_ratio(disagree_argument_ok, disagree_total), 6),
        "disagree_full_compliance_total": sum(
            1 for item in linked
            if item.category == CATEGORY_DISAGREE
            and item.resolved_evidence_ids
            and not item.unknown_evidence_ids
            and item.argument_complete),
        "element_totals": element_totals,
        "element_coverage": {
            key: _round(_safe_ratio(element_totals[key], comment_total), 6)
            for key in ELEMENT_ORDER},
        "tone_finding_total": tone_hit_total,
        "tone_flagged_total": tone_flagged,
        "tone_compliance_ratio": _round(
            _safe_ratio(comment_total - tone_flagged, comment_total), 6),
        "commitment_total": len(commitments),
        "evidence_total": len(evidence),
        "closed_total": closed_total,
        "closure_ratio": _round(_safe_ratio(closed_total, comment_total), 6),
        "blocking_issue_total": blocking_count,
        "warning_issue_total": warning_count,
        "signoff_state": signoff.state,
        "signoff_label": signoff_label(signoff.state),
    }


def compute_gate(verdicts: Sequence[ResponseVerdict],
                 signoff: SignoffRecord) -> dict[str, Any]:
    """阶段门禁：未回应 / 阻断问题 > 待签核 > 全部闭环。

    程序不替作者签核，也不替作者判断学术分歧；门禁只反映可复算的状态。
    """
    missing = [item.comment_id for item in verdicts
               if item.status == STATUS_MISSING_RESPONSE]
    dangling = [item.comment_id for item in verdicts
                if item.status == STATUS_DANGLING_RESPONSE]
    unclosed = [item.comment_id for item in verdicts
                if not item.is_closed()]
    if missing or dangling:
        state = "blocked_missing_response"
    elif unclosed:
        state = "blocked_open_items"
    elif signoff.state == SIGNOFF_CONFIRMED:
        state = "signed_off_by_author"
    elif signoff.state == SIGNOFF_REJECTED:
        state = "blocked_author_rejected"
    elif signoff.state == SIGNOFF_REVISION:
        state = "blocked_author_revision_requested"
    else:
        state = "pending_author_signoff"
    reasons: list[str] = []
    if missing:
        reasons.append(f"{len(missing)} 条意见没有回应")
    if dangling:
        reasons.append(f"{len(dangling)} 条回应指向不存在的意见")
    if unclosed and not missing and not dangling:
        reasons.append(f"{len(unclosed)} 条意见的回应尚未满足验收口径")
    if signoff.state != SIGNOFF_CONFIRMED:
        reasons.append(f"签核状态：{signoff_label(signoff.state)}")
    if not reasons:
        reasons.append("全部意见均已回应且满足验收口径，且已由作者签核")
    return {
        "state": state,
        "missing_comment_ids": missing,
        "dangling_comment_ids": dangling,
        "open_comment_ids": unclosed,
        "blocking_reasons": reasons,
    }


# ---------------------------------------------------------------------------
# 12. 回应台账：追加式哈希链与逐条复算
# ---------------------------------------------------------------------------


def build_ledger(verdicts: Sequence[ResponseVerdict]) -> list[dict[str, Any]]:
    """按意见编号排序后逐条追加，形成可复算的哈希链。"""
    ordered = sorted(verdicts, key=lambda item: (
        normalize_key(item.comment_id), normalize_key(item.response_id)))
    prev = ""
    entries: list[dict[str, Any]] = []
    for index, item in enumerate(ordered, 1):
        entry = {
            "seq": index,
            "comment_id": item.comment_id,
            "category": item.category,
            "response_sha256": item.response_sha256 or sha256_text(""),
            "modified": "1" if item.modified else "0",
            "location": item.change_location,
            "location_resolved": "1" if item.location_resolved else "0",
            "evidence_ids": "; ".join(item.evidence_ids),
            "elements": "".join(
                "1" if item.elements.get(key) else "0"
                for key in ELEMENT_ORDER),
            "prev_hash": prev,
            "entry_hash": "",
        }
        entry["entry_hash"] = sha256_obj(ledger_payload(entry))
        prev = entry["entry_hash"]
        entries.append(entry)
    return entries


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
    ordered = sorted(rows, key=lambda item: int(
        _as_int(item.get("seq"), 0)))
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


def summarize_upstream(view: Any) -> dict[str, Any]:
    """上游产物可用性摘要：只登记事实，不推断其结论。"""
    files: list[str] = []
    try:
        files = sorted(p.name for p in view.files("*") if p.is_file())
    except (MissingInputError, FileNotFoundError, OSError):
        files = []
    try:
        artifact = str(view.path.relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        artifact = str(view.path)
    return {
        "step": int(getattr(view, "num", 0)),
        "available": True,
        "artifact": artifact,
        "files": files,
    }


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读取 092 意见分类表与 087 修订记录（可选）；缺失如实记为不可用。

    上游不可用时**不得**据此推断内容，也不算本步失败——这里只如实登记
    「有没有、有什么、多大」，供人工判断。
    """
    summary: dict[str, Any] = {}
    for step, label in ((UPSTREAM_CLASSIFICATION, "092 意见分类表"),
                        (UPSTREAM_REVISION_LOG, "087 修订记录")):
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
        text = payload.decode("utf-8", errors="replace")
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
        entry["detail"] = (f"按字符计 {len(text)} 个字符；"
                           f"标题行 {text.count(chr(10) + '#')} 处")
        entry["heading_total"] = sum(
            1 for line in text.splitlines() if line.startswith("#"))
        entry["byte_length"] = len(payload)
        summary[f"upstream_{step:03d}"] = entry
    return summary


def read_upstream_classification(view: Any) -> dict[str, Any]:
    """尝试读取 092 的结构化分类表 JSON，用于与本步输入做计数对照。

    上游不可用或格式不符时如实记为不可用，绝不据此推断任何意见内容。
    """
    result: dict[str, Any] = {
        "available": False,
        "reason": "",
        "comment_total": 0,
        "category_counts": {key: 0 for key in CATEGORY_ORDER},
    }
    try:
        payload = view.json(UPSTREAM_CLASSIFICATION_JSON)
    except (MissingInputError, FileNotFoundError, OSError, ValueError) as exc:
        result["reason"] = f"未能读取上游结构化分类表：{exc}"
        return result
    table = payload.get("classification_table") if isinstance(payload, Mapping) \
        else None
    if not isinstance(table, list):
        result["reason"] = "上游结构化分类表缺少 classification_table 字段"
        return result
    counts = {key: 0 for key in CATEGORY_ORDER}
    for row in table:
        if not isinstance(row, Mapping):
            continue
        category = _as_text(row.get("category")).strip()
        if category in counts:
            counts[category] += 1
    result["available"] = True
    result["comment_total"] = len(table)
    result["category_counts"] = counts
    result["reason"] = ""
    return result


def cross_check_upstream(summary: Mapping[str, Any],
                         comment_total: int) -> dict[str, Any]:
    """把上游可用性与本步意见数对照，输出可核对结论。"""
    classification = _as_mapping(summary.get(f"upstream_{UPSTREAM_CLASSIFICATION:03d}"))
    revision = _as_mapping(summary.get(f"upstream_{UPSTREAM_REVISION_LOG:03d}"))
    classification_available = _as_bool(classification.get("available"))
    revision_available = _as_bool(revision.get("available"))
    upstream_total = _as_int(
        _as_mapping(classification.get("classification_counts")).get("comment_total"),
        0)
    comparable = classification_available and upstream_total > 0
    detail = "已按上游产物可用性与本步意见数登记对照口径"
    if comparable:
        if upstream_total == comment_total:
            detail = (f"上游 092 登记 {upstream_total} 条意见，"
                      f"与本步输入 {comment_total} 条一致")
        else:
            detail = (f"上游 092 登记 {upstream_total} 条意见，"
                      f"与本步输入 {comment_total} 条不一致，需人工核对")
    elif not classification_available and not revision_available:
        detail = "上游 092 与 087 均不可用，未做对照（不据此判定缺失）"
    return {
        "classification_available": classification_available,
        "revision_log_available": revision_available,
        "upstream_comment_total": upstream_total,
        "comment_total": comment_total,
        "verifiable": classification_available or revision_available,
        "counts_comparable": comparable,
        "counts_match": (upstream_total == comment_total) if comparable else None,
        "detail": detail,
    }


# ---------------------------------------------------------------------------
# 14. 产物渲染
# ---------------------------------------------------------------------------


def render_response_rows(verdicts: Sequence[ResponseVerdict]) \
        -> list[dict[str, Any]]:
    """逐条回应明细（CSV 行）。"""
    rows: list[dict[str, Any]] = []
    for verdict in verdicts:
        rows.append({
            "comment_id": verdict.comment_id,
            "reviewer_id": verdict.reviewer_id,
            "category": verdict.category,
            "category_label": category_label(verdict.category),
            "severity": verdict.severity,
            "severity_label": severity_label(verdict.severity),
            "response_id": verdict.response_id,
            "has_response": "1" if verdict.has_response else "0",
            "response_chars": verdict.response_chars,
            "response_sha256": verdict.response_sha256,
            "modified": "1" if verdict.modified else "0",
            "change_summary": verdict.change_summary,
            "change_location": verdict.change_location,
            "location_resolved": "1" if verdict.location_resolved else "0",
            "location_kind": verdict.location_kind,
            "location_detail": verdict.location_detail,
            "alignment_score": _round(verdict.alignment_score, 6),
            "evidence_ids": "; ".join(verdict.evidence_ids),
            "evidence_resolved": "; ".join(verdict.resolved_evidence_ids),
            "evidence_unknown": "; ".join(verdict.unknown_evidence_ids),
            "evidence_cited_in_text": "; ".join(verdict.cited_evidence_ids),
            "element_fact": "1" if verdict.elements.get(ELEMENT_FACT) else "0",
            "element_reason": "1" if verdict.elements.get(ELEMENT_REASON) else "0",
            "element_limitation":
                "1" if verdict.elements.get(ELEMENT_LIMITATION) else "0",
            "element_courtesy":
                "1" if verdict.elements.get(ELEMENT_COURTESY) else "0",
            "argument_complete": "1" if verdict.argument_complete else "0",
            "declared_tone": verdict.declared_tone,
            "observed_tone": verdict.observed_tone,
            "tone_hit_count": len(verdict.tone_findings),
            "tone_terms": "; ".join(item.term for item in verdict.tone_findings),
            "commitment_count": verdict.commitment_count,
            "status": verdict.status,
            "status_label": RESPONSE_STATUS_LABELS.get(verdict.status, "未登记"),
            "issue_codes": "; ".join(verdict.issue_codes),
            "priority_score": verdict.priority_score,
        })
    return rows


def render_commitment_rows(commitments: Sequence[Commitment]) \
        -> list[dict[str, Any]]:
    """承诺清单（CSV 行）：面向后续轮次的动作逐条登记。"""
    rows: list[dict[str, Any]] = []
    for commitment in commitments:
        rows.append({
            "commitment_id": commitment.commitment_id,
            "comment_id": commitment.comment_id,
            "category": commitment.category,
            "marker": commitment.marker,
            "statement": commitment.statement,
            "statement_chars": text_length(commitment.statement),
            "status": commitment.status,
        })
    return rows


def render_tone_audit(verdicts: Sequence[ResponseVerdict]) \
        -> list[dict[str, Any]]:
    """语气审计（JSONL 行）：每条回应一行，含命中词与要素判定。"""
    records: list[dict[str, Any]] = []
    for verdict in verdicts:
        records.append({
            "comment_id": verdict.comment_id,
            "category": verdict.category,
            "declared_tone": verdict.declared_tone,
            "observed_tone": verdict.observed_tone,
            "tone_hit_count": len(verdict.tone_findings),
            "tone_hits": [item.to_dict() for item in verdict.tone_findings],
            "elements": {key: bool(verdict.elements.get(key))
                         for key in ELEMENT_ORDER},
            "argument_complete": verdict.argument_complete,
            "status": verdict.status,
        })
    return records


def render_markdown(parsed: Mapping[str, Any],
                    verdicts: Sequence[ResponseVerdict],
                    commitments: Sequence[Commitment],
                    summary: Mapping[str, Any],
                    gate: Mapping[str, Any],
                    issues: Sequence[Mapping[str, Any]],
                    upstream: Mapping[str, Any],
                    ledger_check: Mapping[str, Any],
                    fingerprint: str,
                    generated_at: str,
                    data_origin: str) -> str:
    """渲染主产物：逐条回应信 v1（含每条意见的回应、修改位置与论证要素）。"""
    spec = spec_of(STEP_NUM)
    counts = _as_mapping(summary.get("category_counts"))
    lines: list[str] = []
    lines.append(f"# {STEP_NUM:03d} 回复信 v1（{SLUG}）")
    lines.append("")
    lines.append(f"> 职责：{spec.duty}；输入：{spec.inputs}；"
                 f"输出：{spec.outputs}")
    lines.append(f"> 验收：{spec.acceptance}")
    lines.append("")
    lines.append("## 0. 口径与边界")
    lines.append("")
    lines.append(f"- 数据来源：{data_origin}；生成时间（UTC）：{generated_at}")
    lines.append(f"- 回复信指纹（SHA-256）：{fingerprint}")
    lines.append(f"- 标记：`{HUMAN_REVIEW_TAG}`")
    lines.append(f"- {HUMAN_REVIEW_STATEMENT}")
    lines.append(f"- 标记：`{OFFLINE_UPSTREAM_TAG}`")
    lines.append("- 回应正文逐字来自录入的回应记录；本程序不撰写、不补写、"
                 "不润色任何学术回应内容，只登记结构判定与问题代码。")
    lines.append("")
    lines.append("### 0.1 分类口径与本步要求")
    lines.append("")
    lines.append(io.markdown_table(
        ["类别", "键名", "口径", "本步必须满足的要求"],
        [[CATEGORY_LABELS[key], key, CATEGORY_DESCRIPTIONS[key],
          "标记已修改 + 给出修改说明 + 修改位置能在修订稿中定位"
          if key == CATEGORY_MUST_FIX else
          ("引用 ≥1 条已登记证据 + 事实陈述/理由/局限承认三要素齐备"
           if key == CATEGORY_DISAGREE else "给出回应正文即可")]
         for key in CATEGORY_ORDER],
    ))
    lines.append("")
    lines.append("### 0.2 论证要素检测口径")
    lines.append("")
    lines.append(io.markdown_table(
        ["要素", "键名", "判定方式", "级别"],
        [[ELEMENT_LABELS[key], key,
          "回应正文命中对应的通用措辞标记"
          + ("，或直接引用已登记证据编号"
             if key == ELEMENT_FACT else ""),
          "必需要素" if key in REQUIRED_ELEMENTS else "附加要素"]
         for key in ELEMENT_ORDER],
    ))
    lines.append("")
    lines.append("### 0.3 输入概览")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["投稿编号", _as_text(parsed.get("submission_ref")) or "未记录"],
         ["审稿轮次", _as_text(parsed.get("review_id")) or "未记录"],
         ["投稿载体", _as_text(parsed.get("venue")) or "未记录"],
         ["意见条数", summary.get("comment_total", 0)],
         ["回应记录数", summary.get("response_total", 0)],
         ["已回应意见数", summary.get("responded_total", 0)],
         ["证据库条数", summary.get("evidence_total", 0)],
         ["承诺条数", summary.get("commitment_total", 0)],
         ["签核状态", summary.get("signoff_label", "未登记")],
         ["门禁状态", gate.get("state", "")]],
    ))
    lines.append("")
    lines.append("## 1. 逐条回应总览")
    lines.append("")
    lines.append("覆盖率 = 已回应意见数 / 意见总数；「已闭环」要求该条回应"
                 "齐备且未命中任何阻断级问题。")
    lines.append("")
    lines.append(io.markdown_table(
        ["意见编号", "类别", "回应", "已修改", "修改位置可定位", "证据数",
         "论证要素", "实测语气", "状态"],
        [[verdict.comment_id,
          category_label(verdict.category),
          "有" if verdict.has_response else "无",
          "是" if verdict.modified else "否",
          (verdict.location_kind or "不适用")
          if verdict.category == CATEGORY_MUST_FIX else "不适用",
          len(verdict.resolved_evidence_ids),
          "".join("1" if verdict.elements.get(key) else "0"
                  for key in REQUIRED_ELEMENTS),
          verdict.observed_tone,
          RESPONSE_STATUS_LABELS.get(verdict.status, "未登记")]
         for verdict in verdicts],
    ))
    lines.append(f"- 回应覆盖率："
                 f"{_as_float(summary.get('coverage_ratio'), 0.0):.4f}"
                 f"（{summary.get('responded_total', 0)}/"
                 f"{summary.get('comment_total', 0)}；Wilson 95% 区间 "
                 f"{_as_float(summary.get('coverage_interval_lower'), 0.0):.4f} ~ "
                 f"{_as_float(summary.get('coverage_interval_upper'), 0.0):.4f}）")
    lines.append(f"- 已闭环条数：{summary.get('closed_total', 0)}"
                 f"（闭环率 "
                 f"{_as_float(summary.get('closure_ratio'), 0.0):.4f}）")
    lines.append("")
    lines.append("## 2. 逐条回应正文")
    lines.append("")
    lines.append("每条意见一节：先复述意见与其分类，再逐字给出录入的回应正文，"
                 "然后登记修改位置、证据引用、论证要素与语气判定。")
    lines.append("")
    for position, verdict in enumerate(verdicts, 1):
        lines.append(f"### 2.{position} {verdict.comment_id}"
                     f"（{category_label(verdict.category)}）")
        lines.append("")
        lines.append(f"- 审稿人：{verdict.reviewer_id or '未记录'}")
        lines.append(f"- 严重度：{severity_label(verdict.severity)}")
        lines.append(f"- 涉及章节："
                     f"{'; '.join(verdict.sections) or '未标注'}")
        lines.append(f"- 回应状态："
                     f"{RESPONSE_STATUS_LABELS.get(verdict.status, '未登记')}")
        lines.append(f"- 是否已修改：{'是' if verdict.modified else '否'}")
        if verdict.change_summary:
            lines.append(f"- 修改说明：{verdict.change_summary}")
        if verdict.change_location:
            lines.append(f"- 修改位置（录入）：{verdict.change_location}")
        if verdict.category == CATEGORY_MUST_FIX:
            lines.append(f"- 修改位置判定："
                         f"{'可定位' if verdict.location_resolved else '不可定位'}"
                         f"（{verdict.location_detail or '未判定'}）")
            if verdict.location_anchor:
                lines.append(f"- 定位到的修订稿片段：{verdict.location_anchor}")
            lines.append(f"- 与意见原文词元重合度："
                         f"{_as_float(verdict.alignment_score, 0.0):.4f}")
        if verdict.evidence_ids:
            lines.append(f"- 引用证据：{'; '.join(verdict.evidence_ids)}")
        if verdict.resolved_evidence_ids:
            lines.append(f"- 已登记证据："
                         f"{'; '.join(verdict.resolved_evidence_ids)}")
        if verdict.unknown_evidence_ids:
            lines.append(f"- 未登记证据编号："
                         f"{'; '.join(verdict.unknown_evidence_ids)}")
        if verdict.cited_evidence_ids:
            lines.append(f"- 正文明确引用的证据："
                         f"{'; '.join(verdict.cited_evidence_ids)}")
        lines.append("- 礼貌论证要素："
                     + "、".join(
                         f"{ELEMENT_LABELS[key]}"
                         f"{'（有）' if verdict.elements.get(key) else '（无）'}"
                         for key in ELEMENT_ORDER))
        lines.append(f"- 论证是否齐备："
                     f"{'是' if verdict.argument_complete else '否'}")
        lines.append(f"- 实测语气：{verdict.observed_tone}"
                     f"（作者自报："
                     f"{tone_label(verdict.declared_tone) if verdict.declared_tone else '未标注'}）")
        if verdict.tone_findings:
            lines.append("- 命中的对抗性措辞："
                         + "、".join(item.term for item in verdict.tone_findings))
        lines.append(f"- 承诺条数：{verdict.commitment_count}")
        if verdict.issue_codes:
            lines.append("- 问题代码："
                         + "、".join(verdict.issue_codes))
        lines.append("")
        if verdict.has_response:
            lines.append(f"回应正文（作者撰写，程序逐字引用）：")
            lines.append("")
            lines.append(f"> {verdict.response_text}")
            lines.append("")
        else:
            lines.append("本条尚无回应记录，未生成回应正文。")
            lines.append("")
    lines.append("## 3. 修改位置核对表")
    lines.append("")
    lines.append("核对口径：必须改项的修改位置必须在修订稿中**字符串定位**"
                 "（章节锚点 / 行号锚点 / 正文锚点三选一命中）；定位不到即判"
                 "「修改位置不可定位」。")
    lines.append("")
    must_fix_rows = [verdict for verdict in verdicts
                     if verdict.category == CATEGORY_MUST_FIX]
    if must_fix_rows:
        lines.append(io.markdown_table(
            ["意见编号", "录入位置", "锚点类型", "可定位", "判定依据",
             "重合度"],
            [[verdict.comment_id,
              verdict.change_location or "未给出",
              verdict.location_kind or "未判定",
              "是" if verdict.location_resolved else "否",
              verdict.location_detail or "无",
              f"{_as_float(verdict.alignment_score, 0.0):.4f}"]
             for verdict in must_fix_rows],
        ))
    else:
        lines.append("本批没有归入「必须改」的条目，修改位置核对表为空。")
        lines.append("")
    lines.append(f"- 必须改项定位达成率："
                 f"{_as_float(summary.get('must_fix_compliance_ratio'), 0.0):.4f}"
                 f"（{summary.get('must_fix_located_total', 0)}/"
                 f"{summary.get('must_fix_total', 0)}）")
    lines.append("")
    lines.append("## 4. 不同意项的证据与论证核对")
    lines.append("")
    lines.append("核对口径：不同意项必须引用 ≥1 条**已登记**证据编号，"
                 "且回应正文须同时具备事实陈述、理由与局限承认三要素；"
                 "缺一即判「礼貌论证不完整」。")
    lines.append("")
    disagree_rows = [verdict for verdict in verdicts
                     if verdict.category == CATEGORY_DISAGREE]
    if disagree_rows:
        lines.append(io.markdown_table(
            ["意见编号", "引用证据", "已登记", "未登记", "正文引用",
             "事实陈述", "理由", "局限承认", "论证齐备"],
            [[verdict.comment_id,
              "; ".join(verdict.evidence_ids) or "无",
              "; ".join(verdict.resolved_evidence_ids) or "无",
              "; ".join(verdict.unknown_evidence_ids) or "无",
              "; ".join(verdict.cited_evidence_ids) or "无",
              "有" if verdict.elements.get(ELEMENT_FACT) else "无",
              "有" if verdict.elements.get(ELEMENT_REASON) else "无",
              "有" if verdict.elements.get(ELEMENT_LIMITATION) else "无",
              "是" if verdict.argument_complete else "否"]
             for verdict in disagree_rows],
        ))
    else:
        lines.append("本批没有归入「不同意」的条目，证据与论证核对表为空。")
        lines.append("")
    lines.append(f"- 不同意项证据达成率："
                 f"{_as_float(summary.get('disagree_evidence_ratio'), 0.0):.4f}"
                 f"（{summary.get('disagree_evidence_ok_total', 0)}/"
                 f"{summary.get('disagree_total', 0)}）")
    lines.append(f"- 不同意项论证达成率："
                 f"{_as_float(summary.get('disagree_argument_ratio'), 0.0):.4f}"
                 f"（{summary.get('disagree_argument_ok_total', 0)}/"
                 f"{summary.get('disagree_total', 0)}）")
    lines.append("")
    lines.append("## 5. 语气合规审计")
    lines.append("")
    lines.append("审计口径：用可配置的双语对抗性措辞词表扫描每条回应正文，"
                 "命中即登记问题代码并标记「需润色」；词表本身不包含任何"
                 "学术内容，只描述表达方式。")
    lines.append("")
    lines.append(io.markdown_table(
        ["意见编号", "作者自报语气", "实测语气", "命中次数", "命中措辞"],
        [[verdict.comment_id,
          tone_label(verdict.declared_tone) if verdict.declared_tone else "未标注",
          verdict.observed_tone,
          len(verdict.tone_findings),
          "、".join(item.term for item in verdict.tone_findings) or "无"]
         for verdict in verdicts],
    ))
    lines.append(f"- 语气合规率："
                 f"{_as_float(summary.get('tone_compliance_ratio'), 0.0):.4f}"
                 f"（命中条目 {summary.get('tone_flagged_total', 0)} / "
                 f"{summary.get('comment_total', 0)}）")
    lines.append(f"- 命中措辞总次数：{summary.get('tone_finding_total', 0)}")
    lines.append("")
    lines.append("## 6. 承诺清单")
    lines.append("")
    lines.append("抽取口径：回应正文中出现承诺类措辞的整句登记为一条承诺，"
                 "承诺须在后续轮次闭环。")
    lines.append("")
    if commitments:
        lines.append(io.markdown_table(
            ["承诺编号", "意见编号", "类别", "标记", "承诺句"],
            [[commitment.commitment_id, commitment.comment_id or "未关联",
              category_label(commitment.category), commitment.marker,
              commitment.statement]
             for commitment in commitments],
        ))
    else:
        lines.append("本批回应中未检出承诺类表述。")
        lines.append("")
    lines.append(f"- 承诺条数：{summary.get('commitment_total', 0)}")
    lines.append("")
    lines.append("## 7. 问题清单")
    lines.append("")
    lines.append("阻断级 = 该条不满足验收口径；提示级 = 需要人工留意的提醒。"
                 "问题代码可直接用于下游核对。")
    lines.append("")
    if issues:
        lines.append(io.markdown_table(
            ["级别", "问题代码", "意见编号", "说明"],
            [[("阻断" if item.get("severity") == SEVERITY_BLOCKING else "提示"),
              item.get("code", ""), item.get("comment_id", "") or "—",
              item.get("detail", "")]
             for item in issues],
        ))
    else:
        lines.append("本批未检出任何问题。")
        lines.append("")
    lines.append(f"- 阻断级问题数：{summary.get('blocking_issue_total', 0)}")
    lines.append(f"- 提示级问题数：{summary.get('warning_issue_total', 0)}")
    lines.append("")
    lines.append("## 8. 签核状态")
    lines.append("")
    lines.append("签核口径：回复信是否可用由作者（或导师）本人确认；"
                 "缺签核记录一律记为待签核，程序不代为签字、不自动通过。")
    lines.append("")
    signoff = _as_mapping(parsed.get("signoff"))
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["签核状态", signoff_label(signoff.get("state"))],
         ["签核人", _as_text(signoff.get("signer")) or "未记录"],
         ["签核时间", _as_text(signoff.get("signed_at")) or "未记录"],
         ["备注", _as_text(signoff.get("note")) or "无"]],
    ))
    lines.append("")
    lines.append("## 9. 回应台账与独立复核")
    lines.append("")
    lines.append(f"- 台账长度：{_as_int(ledger_check.get('length'), 0)}")
    lines.append(f"- 台账链头（SHA-256）："
                 f"{_as_text(ledger_check.get('head')) or '无'}")
    lines.append(f"- 台账自检一致：{ledger_check.get('ok')}")
    if ledger_check.get("mismatches"):
        lines.append("- 台账不一致项："
                     + "；".join(ledger_check.get("mismatches", [])))
    lines.append("")
    lines.append("## 10. 上游交叉核对")
    lines.append("")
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
    cross = _as_mapping(upstream.get("cross_check"))
    lines.append(f"- 上游对照可执行：{cross.get('verifiable')}")
    lines.append(f"- 对照说明：{cross.get('detail', '')}")
    lines.append("")
    lines.append("## 11. 复现与边界声明")
    lines.append("")
    lines.append("```bash")
    lines.append(f"python -m research_agent run {STEP_NUM} --selftest")
    lines.append(f"python {spec.import_path} --self-test")
    lines.append("```")
    lines.append("")
    lines.append("1. 本程序不代写回应正文；每条回应逐字来自录入的回应记录。")
    lines.append("2. 回复信是否可用、学术论证是否成立，由作者与导师本人判断。")
    lines.append("3. 缺签核记录一律记为待签核，程序不自动通过、不代为签字。")
    lines.append("4. 证据引用只核验「编号是否已登记且确实存在」，"
                 "不核验证据内容是否成立。")
    lines.append("5. 论证要素只核验表达结构齐备与否，不判断论证的学术正确性。")
    lines.append("6. 上游 092 / 087 缺失时如实记为不可用，不以任何方式推断其内容。")
    lines.append("7. 自检模式使用标注 SYNTHETIC 的材料，其产物不是科研结论。")
    lines.append("")
    return "\n".join(lines)


def render_json_payload(parsed: Mapping[str, Any],
                        verdicts: Sequence[ResponseVerdict],
                        commitments: Sequence[Commitment],
                        summary: Mapping[str, Any],
                        gate: Mapping[str, Any],
                        issues: Sequence[Mapping[str, Any]],
                        upstream: Mapping[str, Any],
                        ledger: Sequence[Mapping[str, Any]],
                        ledger_check: Mapping[str, Any],
                        fingerprint: str,
                        generated_at: str,
                        data_origin: str) -> dict[str, Any]:
    """结构化回复信（JSON 载荷）。"""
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
        "review_id": _as_text(parsed.get("review_id")),
        "venue": _as_text(parsed.get("venue")),
        "category_order": list(CATEGORY_ORDER),
        "category_labels": dict(CATEGORY_LABELS),
        "element_order": list(ELEMENT_ORDER),
        "required_elements": list(REQUIRED_ELEMENTS),
        "response_status_labels": dict(RESPONSE_STATUS_LABELS),
        "responses": [item.to_dict() for item in verdicts],
        "commitments": [item.to_dict() for item in commitments],
        "summary": dict(summary),
        "gate": dict(gate),
        "issues": [dict(item) for item in issues],
        "ledger": [dict(item) for item in ledger],
        "ledger_check": dict(ledger_check),
        "upstream": dict(upstream),
        "fingerprint": fingerprint,
        "generated_at": generated_at,
        "data_origin": data_origin,
        "synthetic": bool(parsed.get("synthetic")),
        "notice": _as_text(parsed.get("notice")),
        "human_review_tag": HUMAN_REVIEW_TAG,
        "upstream_tag": OFFLINE_UPSTREAM_TAG,
        "disclaimers": [
            HUMAN_REVIEW_STATEMENT,
            "回应正文逐字来自录入材料，程序不代写、不补写学术回应内容。",
            "证据引用只核验编号是否已登记且确实存在，不核验证据内容是否成立。",
            "论证要素只核验表达结构齐备与否，不判断论证的学术正确性。",
            "缺签核记录一律记为待签核，程序不自动通过、不代为签字。",
            "上游 092 / 087 不可用时如实标注，不以任何方式推断其内容。",
            "自检产物携带 SYNTHETIC 声明，不是科研证据。",
        ],
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) \
        -> dict[str, Any]:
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


def render_verification_payload(summary: Mapping[str, Any],
                                gate: Mapping[str, Any],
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
        "coverage_ratio": _as_float(summary.get("coverage_ratio"), 0.0),
        "must_fix_compliance_ratio": _as_float(
            summary.get("must_fix_compliance_ratio"), 0.0),
        "disagree_argument_ratio": _as_float(
            summary.get("disagree_argument_ratio"), 0.0),
        "tone_compliance_ratio": _as_float(
            summary.get("tone_compliance_ratio"), 0.0),
        "gate_state": _as_text(gate.get("state")),
        "blocking_issue_total": _as_int(summary.get("blocking_issue_total"), 0),
        "note": ("本步只做逐条覆盖判定、修改位置字符串定位、证据引用核对、"
                 "礼貌论证要素检测与语气合规审计：没有代替作者撰写回应、"
                 "没有代替作者签核、没有伪造上游；"
                 "每条回应与统计量均可由产物逐条复算得到。"),
    }


# ---------------------------------------------------------------------------
# 15. 纯函数主流程：解析 -> 判定 -> 汇总 -> 门禁 -> 台账 -> 复核
# ---------------------------------------------------------------------------


def build_config(raw_thresholds: Any) -> dict[str, Any]:
    """仅由输入阈值构造配置（纯函数，供自测直接调用）。"""
    config: dict[str, Any] = dict(DEFAULT_CONFIG)
    if isinstance(raw_thresholds, Mapping):
        for key in THRESHOLD_KEYS:
            if key in raw_thresholds and raw_thresholds[key] is not None:
                config[key] = raw_thresholds[key]
    for key in ("min_response_chars", "min_change_summary_chars"):
        value = _as_int(config.get(key), -1)
        if value < 1:
            raise ReplySchemaError(f"{key} 必须是 >= 1 的整数")
        config[key] = value
    threshold = _as_float(config.get("weak_alignment_threshold"), -1.0)
    if not 0.0 <= threshold <= 1.0:
        raise ReplySchemaError("weak_alignment_threshold 必须落在 [0, 1] 区间")
    config["weak_alignment_threshold"] = threshold
    return config


def effective_config(ctx: Any, raw_thresholds: Any) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config = build_config(raw_thresholds)
    for key in THRESHOLD_KEYS:
        override = ctx.config_value(CONFIG_KEYS[key], None)
        if override is None:
            continue
        if key in ("min_response_chars", "min_change_summary_chars"):
            parsed = _as_int(override, -1)
            if parsed < 1:
                raise ReplySchemaError(f"{key} 必须是 >= 1 的整数")
            config[key] = parsed
        else:
            parsed_float = _as_float(override, -1.0)
            if not 0.0 <= parsed_float <= 1.0:
                raise ReplySchemaError(
                    "weak_alignment_threshold 必须落在 [0, 1] 区间")
            config[key] = parsed_float
    return config


def build_bundle(parsed: Mapping[str, Any],
                 *,
                 config: Mapping[str, Any] | None = None,
                 upstream: Mapping[str, Any] | None = None,
                 generated_at: str = "",
                 data_origin: str = DATA_ORIGIN_REAL) -> dict[str, Any]:
    """把解析结果装配成回复信（全部判定都在此完成）。

    同一输入 + 同一配置必然得到完全一致的结果（无文件 IO、无随机、无网络）。
    """
    cfg = dict(config) if config is not None else build_config({})
    comments: list[ReviewComment] = list(parsed["comments"])
    evidence: list[EvidenceItem] = list(parsed["evidence"])
    responses: list[ResponseRecord] = list(parsed["responses"])
    revision: RevisionDocument = parsed["revision"]
    signoff: SignoffRecord = parsed["signoff"]

    verdicts, commitments = build_verdicts(
        comments, responses, evidence, revision,
        min_response_chars=int(cfg.get("min_response_chars",
                                       MIN_RESPONSE_CHARS)),
        min_change_summary_chars=int(cfg.get("min_change_summary_chars",
                                             MIN_CHANGE_SUMMARY_CHARS)),
        weak_alignment_threshold=float(cfg.get("weak_alignment_threshold",
                                                WEAK_ALIGNMENT_THRESHOLD)))
    issues = collect_issues(verdicts, evidence, commitments, signoff)
    summary = compute_summary(comments, responses, evidence, verdicts,
                              commitments, issues, signoff)
    gate = compute_gate(verdicts, signoff)
    ledger = build_ledger(verdicts)
    ledger_check = verify_ledger(ledger)
    upstream_info = dict(upstream or {})
    upstream_info["cross_check"] = cross_check_upstream(
        upstream_info, len(comments))

    fingerprint = sha256_obj({
        "verdicts": [item.to_dict() for item in verdicts],
        "commitments": [item.to_dict() for item in commitments],
        "summary": summary,
        "gate": gate,
        "issues": issues,
        "ledger_head": ledger_check.get("head", ""),
    })
    return {
        "config": cfg,
        "parsed": parsed,
        "comments": comments,
        "evidence": evidence,
        "responses": responses,
        "revision": revision,
        "signoff": signoff,
        "verdicts": verdicts,
        "commitments": commitments,
        "issues": issues,
        "summary": summary,
        "gate": gate,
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
    """独立第二遍：同输入同配置重跑，逐项比对判定表、分布、门禁与链头。"""
    fresh = build_bundle(parsed, config=config)
    mismatches: list[str] = []
    if [item.to_dict() for item in fresh["verdicts"]] \
            != [item.to_dict() for item in reference["verdicts"]]:
        mismatches.append("逐条回应判定表与重算不一致")
    if [item.to_dict() for item in fresh["commitments"]] \
            != [item.to_dict() for item in reference["commitments"]]:
        mismatches.append("承诺清单与重算不一致")
    if fresh["summary"] != reference["summary"]:
        mismatches.append("分布总账与重算不一致")
    if fresh["gate"] != reference["gate"]:
        mismatches.append("门禁结论与重算不一致")
    if [dict(item) for item in fresh["issues"]] \
            != [dict(item) for item in reference["issues"]]:
        mismatches.append("问题清单与重算不一致")
    if fresh["ledger_check"].get("head") != \
            reference["ledger_check"].get("head"):
        mismatches.append("台账链头与重算不一致")
    if fresh["fingerprint"] != reference["fingerprint"]:
        mismatches.append("回复信指纹与重算不一致")
    return {
        "ok": not mismatches,
        "checked_comments": len(fresh["verdicts"]),
        "checked_ledger_entries": len(fresh["ledger"]),
        "checked_commitments": len(fresh["commitments"]),
        "mismatches": mismatches,
        "recomputed_head": fresh["ledger_check"].get("head", ""),
    }


# ---------------------------------------------------------------------------
# 16. 输入装载与上游读取（数据血缘入口）
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """读取 093_input.json（real: inputs/；selftest: selftest_inputs/）。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，"
            f"收到 {type(payload).__name__}")
    config = effective_config(ctx, payload.get("thresholds", {}))
    return {str(key): value for key, value in payload.items()}, config


# ---------------------------------------------------------------------------
# 17. 内嵌自测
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
        "submission_ref": "SYN-SUB-0093",
        "review_id": "SYN-ROUND-1",
        "venue": "SYN-VENUE",
        "thresholds": {
            "min_response_chars": 12,
            "min_change_summary_chars": 4,
            "weak_alignment_threshold": 0.06,
        },
        "comments": [
            {"comment_id": "C-01", "reviewer_id": "R-1",
             "text": "合成意见一：请补充对照条件的设置与补做口径。",
             "category": "must_fix", "severity": "严重",
             "sections": ["3.1"]},
            {"comment_id": "C-02", "reviewer_id": "R-1",
             "text": "合成意见二：图三读数与登记脚本的输出不一致，请逐点核对。",
             "category": "must_fix", "severity": "高",
             "sections": ["3.2"]},
            {"comment_id": "C-03", "reviewer_id": "R-2",
             "text": "合成意见三：建议在讨论部分补充受限条件下的边界说明。",
             "category": "discuss", "severity": "中",
             "sections": ["4.1"]},
            {"comment_id": "C-04", "reviewer_id": "R-2",
             "text": "合成意见四：不认同把本文结论外推到尚未覆盖的条件组合。",
             "category": "disagree", "severity": "高",
             "sections": ["4.2"]},
            {"comment_id": "C-05", "reviewer_id": "R-3",
             "text": "合成意见五：校正方式的定义是否需要再讨论。",
             "category": "discuss", "severity": "低",
             "sections": ["5.1"]},
            {"comment_id": "C-06", "reviewer_id": "R-3",
             "text": "合成意见六：附录登记的编号需要与正文引用逐条对齐。",
             "category": "must_fix", "severity": "中",
             "sections": ["5.2"]},
        ],
        "evidence": [
            {"evidence_id": "EV-01", "kind": "稿件数据",
             "locator": "3.1 表 1", "note": "合成证据：对照条件的读数登记。"},
            {"evidence_id": "EV-02", "kind": "计算脚本",
             "locator": "附录 B", "note": "合成证据：读数重算脚本。"},
            {"evidence_id": "EV-03", "kind": "外部文献",
             "locator": "参考文献清单", "note": "合成证据：适用范围的既有说法。"},
            {"evidence_id": "EV-04", "kind": "稿件数据",
             "locator": "5.2 附录清单", "note": "合成证据：附录编号登记。"},
        ],
        "revision": {
            "version": "SYN-REV-1",
            "source_label": "合成修订稿",
            "sections": [
                {"section_id": "3.1", "title": "合成方法节",
                 "body": "本节登记对照条件的设置与补做口径。"},
                {"section_id": "3.2", "title": "合成结果节",
                 "body": "本节登记读数重算结果与逐点核对说明。"},
                {"section_id": "4.1", "title": "合成讨论节",
                 "body": "本节登记受限条件下的边界说明。"},
                {"section_id": "4.2", "title": "合成范围节",
                 "body": "本节登记结论的适用范围与未覆盖的条件组合。"},
                {"section_id": "5.1", "title": "合成统计节",
                 "body": "本节登记校正方式的定义。"},
                {"section_id": "5.2", "title": "合成附录节",
                 "body": "本节登记附录编号与正文引用的对齐结果。"},
            ],
            "text": "合成修订稿第一行：本次修订覆盖合成意见 C-01 与 C-02。\n"
                    "合成修订稿第二行：对照条件的设置与补做口径已写入正文。\n"
                    "合成修订稿第三行：读数重算与逐点核对说明已写入正文。\n"
                    "合成修订稿第四行：受限条件下的边界说明已写入讨论部分。\n"
                    "合成修订稿第五行：结论的适用范围与未覆盖条件已写明。\n"
                    "合成修订稿第六行：附录编号与正文引用已逐条对齐。\n",
        },
        "responses": [
            {"response_id": "RS-01", "comment_id": "C-01",
             "response_text": "感谢审稿人指出对照条件缺失的问题。根据登记的 "
                              "实验设置，本文已在合成修订稿第二行补充对照条件"
                              "与补做口径，因此该缺口已在本轮修订中消除。",
             "modified": True,
             "change_summary": "补充对照条件与补做口径",
             "change_location": "第 2 行",
             "evidence_ids": ["EV-01"],
             "tone": "礼貌",
             "responder": "synthetic-author",
             "responded_at": "2026-02-01T10:00:00+00:00"},
            {"response_id": "RS-02", "comment_id": "C-02",
             "response_text": "感谢审稿人核对读数的要求。根据计算脚本的登记"
                              "记录，本文已在合成修订稿第三行写明逐点核对的结果，"
                              "因此差异来源已在正文中说明。",
             "modified": True,
             "change_summary": "补写读数逐点核对说明",
             "change_location": "第 3 行",
             "evidence_ids": ["EV-02"],
             "tone": "礼貌",
             "responder": "synthetic-author",
             "responded_at": "2026-02-01T10:05:00+00:00"},
            {"response_id": "RS-03", "comment_id": "C-03",
             "response_text": "感谢审稿人的建议。根据讨论部分的登记内容，本文"
                              "已在合成修订稿第四行补充边界说明，因此该建议已采纳。",
             "modified": True,
             "change_summary": "补充边界说明",
             "change_location": "第 4 行",
             "evidence_ids": [],
             "tone": "礼貌",
             "responder": "synthetic-author",
             "responded_at": "2026-02-01T10:10:00+00:00"},
            {"response_id": "RS-04", "comment_id": "C-04",
             "response_text": "感谢审稿人对适用范围的关注。根据证据 EV-03 的"
                              "登记内容，本文已覆盖的条件组合与尚未覆盖的组合"
                              "并不相同，因此我们暂不接受该条外推建议，并在"
                              "局限性一节说明这一范围的局限。",
             "modified": False,
             "change_summary": "在局限性一节说明适用范围",
             "change_location": "第 5 行",
             "evidence_ids": ["EV-03"],
             "tone": "礼貌",
             "responder": "synthetic-author",
             "responded_at": "2026-02-01T10:15:00+00:00"},
            {"response_id": "RS-05", "comment_id": "C-05",
             "response_text": "感谢审稿人的提醒。根据统计部分的登记内容，本文"
                              "保留现有校正方式的写法并在正文中补充定义说明，"
                              "因此该条建议按可讨论处理。",
             "modified": True,
             "change_summary": "补充校正方式定义说明",
             "change_location": "第 4.1 节",
             "evidence_ids": [],
             "tone": "礼貌",
             "responder": "synthetic-author",
             "responded_at": "2026-02-01T10:20:00+00:00"},
            {"response_id": "RS-06", "comment_id": "C-06",
             "response_text": "感谢审稿人指出的编号错位。根据附录登记清单，本文"
                              "已在合成修订稿第六行逐条对齐编号，因此该项已修复。",
             "modified": True,
             "change_summary": "逐条对齐附录编号与正文引用",
             "change_location": "第 6 行",
             "evidence_ids": ["EV-04"],
             "tone": "礼貌",
             "responder": "synthetic-author",
             "responded_at": "2026-02-01T10:25:00+00:00"},
        ],
        "signoff": {
            "state": "confirmed",
            "signer": "synthetic-author",
            "signed_at": "2026-02-02T09:00:00+00:00",
            "note": "合成签核：确认本版回复信可以提交下一轮。",
        },
    }


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：文本与相似度内核（已知参考值）、数值内核（已知参考值）、枚举归一化、
    数据模型往返、逐条覆盖（缺回应/重复回应/悬空回应）、必须改项落实
    （未修改/缺修改说明/位置不可定位/三种锚点定位）、不同意项论证
    （缺证据/未登记证据/要素缺失）、语气合规（命中对抗措辞/自报语气不符）、
    承诺抽取、分布统计与门禁、回应台账哈希链、上游记录、产物渲染。
    """
    cases: list[dict[str, Any]] = []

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
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_obj_key_order_invariant",
                       sha256_obj({"a": 1, "b": 2}) == sha256_obj(
                           {"b": 2, "a": 1}), True))
    cases.append(_case("sha256_hex_pattern",
                       bool(SHA256_HEX_RE.match(sha256_text("abc"))), True))
    cases.append(_case("split_sentences_count",
                       len(split_sentences("一。二！三")), 3))
    cases.append(_case("find_term_positions_latin_whole_word",
                       len(find_term_positions("this is obviously wrong",
                                              "obviously")), 1))
    cases.append(_case("find_term_positions_latin_boundary_blocks_partial",
                       len(find_term_positions("this is obviously wrong",
                                              "obvious")), 0))
    cases.append(_case("find_term_positions_latin_single_letter_not_word",
                       len(find_term_positions("this is obviously wrong",
                                              "s")), 0))
    cases.append(_case("find_term_positions_cjk_substring",
                       len(find_term_positions("这一条明显错误啊", "明显错误")), 1))
    cases.append(_case("is_latin_term_true", is_latin_term("obviously"), True))
    cases.append(_case("is_latin_term_false", is_latin_term("明显错误"), False))

    # ---- B. 数值内核（已知参考值） ----
    cases.append(_case("wilson_interval_known_lower",
                       _round(wilson_interval(8, 10)[0], 4), 0.4902))
    cases.append(_case("wilson_interval_known_upper",
                       _round(wilson_interval(8, 10)[1], 4), 0.9433))
    cases.append(_case("wilson_interval_zero_total",
                       wilson_interval(0, 0), (0.0, 0.0, 0.0)))
    cases.append(_case("entropy_uniform_three",
                       _round(shannon_entropy([1, 1, 1]), 6), 1.098612))
    cases.append(_case("entropy_single_class", shannon_entropy([5, 0, 0]), 0.0))
    cases.append(_case("entropy_zero_total", shannon_entropy([]), 0.0))
    cases.append(_case("hhi_uniform_three",
                       _round(herfindahl_index([1, 1, 1]), 6), 0.333333))
    cases.append(_case("hhi_single_class", herfindahl_index([4, 0, 0]), 1.0))
    cases.append(_case("kappa_perfect_agreement",
                       _round(cohens_kappa([("a", "a"), ("b", "b")]), 6), 1.0))
    cases.append(_case("kappa_single_pair_undefined",
                       cohens_kappa([("a", "a")]), None))
    cases.append(_case("safe_ratio_zero_denominator", _safe_ratio(3, 0), 0.0))
    cases.append(_case("safe_ratio_known", _safe_ratio(3, 4), 0.75))

    # ---- C. 枚举归一化 ----
    cases.append(_case("parse_category_must_fix",
                       parse_category("必须改"), CATEGORY_MUST_FIX))
    cases.append(_case("parse_category_english",
                       parse_category("must_fix"), CATEGORY_MUST_FIX))
    cases.append(_case("parse_category_discuss",
                       parse_category("可讨论"), CATEGORY_DISCUSS))
    cases.append(_case("parse_category_disagree",
                       parse_category("不同意"), CATEGORY_DISAGREE))
    cases.append(_case("parse_category_unknown",
                       parse_category("随便归个类"), None))
    cases.append(_case("parse_category_numeric_rejected",
                       parse_category(3), None))
    cases.append(_case("parse_category_empty", parse_category(""), None))
    cases.append(_case("parse_severity_chinese",
                       parse_severity("严重")[0], SEV_CRITICAL))
    cases.append(_case("parse_severity_english",
                       parse_severity("high")[0], SEV_HIGH))
    cases.append(_case("parse_severity_unknown",
                       parse_severity("特别高")[0], SEV_UNSPECIFIED))
    cases.append(_case("severity_weight_critical",
                       severity_weight(SEV_CRITICAL), 4))
    cases.append(_case("parse_tone_label_chinese",
                       parse_tone_label("礼貌")[0], TONE_COURTEOUS))
    cases.append(_case("parse_tone_label_unknown",
                       parse_tone_label("阴阳怪气")[0], ""))
    cases.append(_case("parse_signoff_chinese",
                       parse_signoff("已签核"), SIGNOFF_CONFIRMED))
    cases.append(_case("parse_signoff_unknown", parse_signoff("随便"), None))
    cases.append(_case("category_label_unknown", category_label("zzz"), "未分类"))
    cases.append(_case("tone_label_unknown", tone_label("zzz"), "未标注"))
    cases.append(_case("signoff_label_unknown", signoff_label("zzz"), "未登记"))

    # ---- D. 数据模型往返 ----
    pack = _synthetic_pack()
    parsed = parse_input(pack)
    cases.append(_case("parse_comment_count", len(parsed["comments"]), 6))
    cases.append(_case("parse_response_count", len(parsed["responses"]), 6))
    cases.append(_case("parse_evidence_count", len(parsed["evidence"]), 4))
    cases.append(_case("parse_revision_sections",
                       len(parsed["revision"].sections), 6))
    cases.append(_case("parse_synthetic_flag", parsed["synthetic"], True))
    cases.append(_case("parse_notice_kept", parsed["notice"], SELFTEST_NOTICE))
    cases.append(_case("comment_roundtrip", ReviewComment.from_dict(
        parsed["comments"][0].to_dict()).to_dict(),
        parsed["comments"][0].to_dict()))
    cases.append(_case("evidence_roundtrip", EvidenceItem.from_dict(
        parsed["evidence"][0].to_dict()).to_dict(),
        parsed["evidence"][0].to_dict()))
    cases.append(_case("response_roundtrip", ResponseRecord.from_dict(
        parsed["responses"][0].to_dict()).to_dict(),
        parsed["responses"][0].to_dict()))
    cases.append(_case("section_roundtrip", RevisionSection.from_dict(
        parsed["revision"].sections[0].to_dict()).to_dict(),
        parsed["revision"].sections[0].to_dict()))
    cases.append(_case("revision_roundtrip", RevisionDocument.from_dict(
        parsed["revision"].to_dict()).to_dict(),
        parsed["revision"].to_dict()))
    cases.append(_case("signoff_roundtrip", SignoffRecord.from_dict(
        parsed["signoff"].to_dict()).to_dict(),
        parsed["signoff"].to_dict()))
    finding = ToneFinding(comment_id="C-01", term="obviously", severity="high",
                          category="direct-accusation", position=3,
                          excerpt="片段")
    cases.append(_case("tone_finding_roundtrip",
                       ToneFinding.from_dict(finding.to_dict()).to_dict(),
                       finding.to_dict()))
    commitment = Commitment(commitment_id="CM-1", comment_id="C-01",
                            category=CATEGORY_MUST_FIX, marker="我们将",
                            statement="我们将补充说明。", status="open")
    cases.append(_case("commitment_roundtrip",
                       Commitment.from_dict(commitment.to_dict()).to_dict(),
                       commitment.to_dict()))

    # ---- E. 正常分支：逐条覆盖 + 必须改落实 + 不同意论证 + 语气 ----
    bundle = build_bundle(parsed, generated_at="2026-02-03T00:00:00+00:00",
                          data_origin=DATA_ORIGIN_SELFTEST)
    verdicts = bundle["verdicts"]
    summary = bundle["summary"]
    index = {item.comment_id: item for item in verdicts}
    cases.append(_case("bundle_verdict_count", len(verdicts), 6))
    cases.append(_case("bundle_coverage_ratio_one",
                       summary["coverage_ratio"], 1.0))
    cases.append(_case("bundle_missing_total", summary["missing_total"], 0))
    cases.append(_case("bundle_category_counts",
                       summary["category_counts"],
                       {CATEGORY_MUST_FIX: 3, CATEGORY_DISCUSS: 2,
                        CATEGORY_DISAGREE: 1}))
    cases.append(_case("bundle_closed_total", summary["closed_total"], 6))
    cases.append(_case("bundle_closure_ratio_one",
                       summary["closure_ratio"], 1.0))
    cases.append(_case("bundle_must_fix_located_total",
                       summary["must_fix_located_total"], 3))
    cases.append(_case("bundle_must_fix_compliance_ratio",
                       summary["must_fix_compliance_ratio"], 1.0))
    cases.append(_case("bundle_disagree_argument_ratio",
                       summary["disagree_argument_ratio"], 1.0))
    cases.append(_case("bundle_disagree_evidence_ratio",
                       summary["disagree_evidence_ratio"], 1.0))
    cases.append(_case("bundle_tone_compliance_ratio",
                       summary["tone_compliance_ratio"], 1.0))
    cases.append(_case("bundle_tone_finding_total",
                       summary["tone_finding_total"], 0))
    cases.append(_case("bundle_gate_signed_off",
                       bundle["gate"]["state"], "signed_off_by_author"))
    cases.append(_case("bundle_ledger_ok", bundle["ledger_check"]["ok"], True))
    cases.append(_case("bundle_ledger_length",
                       bundle["ledger_check"]["length"], 6))
    cases.append(_case("bundle_fingerprint_length",
                       len(bundle["fingerprint"]), 64))
    cases.append(_case("bundle_line_anchor_resolved",
                       index["C-01"].location_kind, "line"))
    cases.append(_case("bundle_line_anchor_detail_mentions_line",
                       "行" in index["C-01"].location_detail, True))
    cases.append(_case("bundle_section_anchor_resolved",
                       index["C-05"].location_kind, "section"))
    cases.append(_case("bundle_courtesy_element_detected",
                       index["C-01"].elements[ELEMENT_COURTESY], True))
    cases.append(_case("bundle_fact_element_detected",
                       index["C-04"].elements[ELEMENT_FACT], True))
    cases.append(_case("bundle_reason_element_detected",
                       index["C-04"].elements[ELEMENT_REASON], True))
    cases.append(_case("bundle_limitation_element_detected",
                       index["C-04"].elements[ELEMENT_LIMITATION], True))
    cases.append(_case("bundle_disagree_evidence_cited",
                       index["C-04"].cited_evidence_ids, ["EV-03"]))
    cases.append(_case("bundle_observed_tone_courteous",
                       index["C-04"].observed_tone, TONE_OBSERVED_COURTEOUS))
    cases.append(_case("bundle_recompute_ok",
                       recompute_bundle(parsed, bundle["config"],
                                        bundle)["ok"], True))
    cases.append(_case("bundle_coverage_interval_ordered",
                       summary["coverage_interval_lower"]
                       <= summary["coverage_interval_upper"], True))

    # ---- F. 缺回应 ----
    missing_pack = _deep_copy(pack)
    missing_pack["responses"] = [row for row in missing_pack["responses"]
                                 if row["comment_id"] != "C-05"]
    missing = build_bundle(parse_input(missing_pack))
    missing_index = {item.comment_id: item for item in missing["verdicts"]}
    cases.append(_case("missing_response_code",
                       CODE_MISSING_RESPONSE
                       in missing_index["C-05"].issue_codes, True))
    cases.append(_case("missing_response_status",
                       missing_index["C-05"].status, STATUS_MISSING_RESPONSE))
    cases.append(_case("missing_response_coverage_below_one",
                       missing["summary"]["coverage_ratio"] < 1.0, True))
    cases.append(_case("missing_response_coverage_known",
                       missing["summary"]["coverage_ratio"], 0.833333))
    cases.append(_case("missing_response_gate_blocked",
                       missing["gate"]["state"], "blocked_missing_response"))
    cases.append(_case("missing_response_not_closed",
                       missing_index["C-05"].is_closed(), False))

    # ---- G. 重复回应 ----
    duplicate_pack = _deep_copy(pack)
    duplicate_row = _deep_copy(duplicate_pack["responses"][2])
    duplicate_pack["responses"].append(duplicate_row)
    cases.append(_expect_raises(
        "duplicate_response_raises", ReplySchemaError,
        lambda: parse_input(duplicate_pack)))

    # ---- H. 悬空回应（指向不存在的意见） ----
    dangling_pack = _deep_copy(pack)
    dangling_row = _deep_copy(dangling_pack["responses"][0])
    dangling_row["comment_id"] = "C-404"
    dangling_row["response_id"] = "RS-404"
    dangling_pack["responses"].append(dangling_row)
    dangling = build_bundle(parse_input(dangling_pack))
    dangling_index = {item.comment_id: item for item in dangling["verdicts"]}
    cases.append(_case("dangling_response_status",
                       dangling_index["C-404"].status, STATUS_DANGLING_RESPONSE))
    cases.append(_case("dangling_response_code",
                       CODE_DANGLING_RESPONSE
                       in dangling_index["C-404"].issue_codes, True))
    cases.append(_case("dangling_response_gate_blocked",
                       dangling["gate"]["state"], "blocked_missing_response"))

    # ---- I. 必须改项未修改 ----
    unmodified_pack = _deep_copy(pack)
    for row in unmodified_pack["responses"]:
        if row["comment_id"] == "C-02":
            row["modified"] = False
    unmodified = build_bundle(parse_input(unmodified_pack))
    unmodified_index = {item.comment_id: item for item in unmodified["verdicts"]}
    cases.append(_case("must_fix_unmodified_code",
                       CODE_MUST_FIX_NOT_MODIFIED
                       in unmodified_index["C-02"].issue_codes, True))
    cases.append(_case("must_fix_unmodified_status",
                       unmodified_index["C-02"].status,
                       STATUS_MUST_FIX_UNMODIFIED))
    cases.append(_case("must_fix_unmodified_not_closed",
                       unmodified_index["C-02"].is_closed(), False))

    # ---- J. 必须改项缺修改说明 ----
    no_summary_pack = _deep_copy(pack)
    for row in no_summary_pack["responses"]:
        if row["comment_id"] == "C-06":
            row["change_summary"] = ""
    no_summary = build_bundle(parse_input(no_summary_pack))
    no_summary_index = {item.comment_id: item for item in no_summary["verdicts"]}
    cases.append(_case("must_fix_no_summary_code",
                       CODE_MUST_FIX_NO_SUMMARY
                       in no_summary_index["C-06"].issue_codes, True))
    cases.append(_case("must_fix_no_summary_status",
                       no_summary_index["C-06"].status,
                       STATUS_MUST_FIX_INCOMPLETE))

    # ---- K. 修改位置不可定位 ----
    unlocated_pack = _deep_copy(pack)
    for row in unlocated_pack["responses"]:
        if row["comment_id"] == "C-01":
            row["change_location"] = "第 999 行"
    unlocated = build_bundle(parse_input(unlocated_pack))
    unlocated_index = {item.comment_id: item for item in unlocated["verdicts"]}
    cases.append(_case("unlocated_code",
                       CODE_LOCATION_UNRESOLVED
                       in unlocated_index["C-01"].issue_codes, True))
    cases.append(_case("unlocated_status",
                       unlocated_index["C-01"].status,
                       STATUS_LOCATION_UNRESOLVED))
    cases.append(_case("unlocated_kind",
                       unlocated_index["C-01"].location_kind, "line"))
    cases.append(_case("unlocated_not_resolved",
                       unlocated_index["C-01"].location_resolved, False))

    # ---- L. 修改位置缺失 ----
    no_location_pack = _deep_copy(pack)
    for row in no_location_pack["responses"]:
        if row["comment_id"] == "C-02":
            row["change_location"] = ""
    no_location = build_bundle(parse_input(no_location_pack))
    no_location_index = {item.comment_id: item for item in no_location["verdicts"]}
    cases.append(_case("location_missing_code",
                       CODE_LOCATION_MISSING
                       in no_location_index["C-02"].issue_codes, True))
    cases.append(_case("location_missing_status",
                       no_location_index["C-02"].status,
                       STATUS_LOCATION_UNRESOLVED))

    # ---- M. 正文锚点定位 ----
    text_anchor = resolve_change_location(
        "合成修订稿第六行", parsed["revision"])
    cases.append(_case("text_anchor_resolved", text_anchor["resolved"], True))
    cases.append(_case("text_anchor_kind", text_anchor["kind"], "text"))
    cases.append(_case("text_anchor_contains_fragment",
                       "附录编号" in text_anchor["anchor_text"], True))
    cases.append(_case("unknown_anchor_unresolved",
                       resolve_change_location(
                           "不存在的章节编号 XYZ",
                           parsed["revision"])["resolved"], False))

    # ---- N. 不同意项缺证据 ----
    no_evidence_pack = _deep_copy(pack)
    for row in no_evidence_pack["responses"]:
        if row["comment_id"] == "C-04":
            row["evidence_ids"] = []
    no_evidence = build_bundle(parse_input(no_evidence_pack))
    no_evidence_index = {item.comment_id: item for item in no_evidence["verdicts"]}
    cases.append(_case("disagree_without_evidence_code",
                       CODE_DISAGREE_EVIDENCE_MISSING
                       in no_evidence_index["C-04"].issue_codes, True))
    cases.append(_case("disagree_without_evidence_status",
                       no_evidence_index["C-04"].status,
                       STATUS_DISAGREE_EVIDENCE_MISSING))
    cases.append(_case("disagree_without_evidence_ratio",
                       no_evidence["summary"]["disagree_evidence_ratio"], 0.0))

    # ---- O. 不同意项引用未登记证据 ----
    unknown_evidence_pack = _deep_copy(pack)
    for row in unknown_evidence_pack["responses"]:
        if row["comment_id"] == "C-04":
            row["evidence_ids"] = ["EV-404"]
    unknown_evidence = build_bundle(parse_input(unknown_evidence_pack))
    unknown_evidence_index = {item.comment_id: item
                              for item in unknown_evidence["verdicts"]}
    cases.append(_case("disagree_unknown_evidence_code",
                       CODE_DISAGREE_EVIDENCE_UNKNOWN
                       in unknown_evidence_index["C-04"].issue_codes, True))
    cases.append(_case("disagree_unknown_evidence_list",
                       unknown_evidence_index["C-04"].unknown_evidence_ids,
                       ["EV-404"]))

    # ---- P. 不同意项论证要素缺失 ----
    weak_argument_pack = _deep_copy(pack)
    for row in weak_argument_pack["responses"]:
        if row["comment_id"] == "C-04":
            row["response_text"] = "根据登记内容，这一处我们不接受。"
    weak_argument = build_bundle(parse_input(weak_argument_pack))
    weak_argument_index = {item.comment_id: item
                           for item in weak_argument["verdicts"]}
    cases.append(_case("argument_incomplete_code",
                       CODE_ARGUMENT_INCOMPLETE
                       in weak_argument_index["C-04"].issue_codes, True))
    cases.append(_case("argument_incomplete_status",
                       weak_argument_index["C-04"].status,
                       STATUS_ARGUMENT_INCOMPLETE))
    cases.append(_case("argument_incomplete_ratio",
                       weak_argument["summary"]["disagree_argument_ratio"],
                       0.0))
    cases.append(_case("argument_incomplete_reason_missing",
                       weak_argument_index["C-04"].elements[ELEMENT_REASON],
                       False))

    # ---- Q. 语气命中对抗性措辞 ----
    hostile_pack = _deep_copy(pack)
    for row in hostile_pack["responses"]:
        if row["comment_id"] == "C-03":
            row["response_text"] = ("该意见 obviously 明显错误，我们拒绝接受，"
                                     "因此不再讨论。")
    hostile = build_bundle(parse_input(hostile_pack))
    hostile_index = {item.comment_id: item for item in hostile["verdicts"]}
    cases.append(_case("tone_adversarial_code",
                       CODE_TONE_ADVERSARIAL
                       in hostile_index["C-03"].issue_codes, True))
    cases.append(_case("tone_adversarial_status",
                       hostile_index["C-03"].status, STATUS_TONE_CONFLICT))
    cases.append(_case("tone_adversarial_observed",
                       hostile_index["C-03"].observed_tone,
                       TONE_OBSERVED_ADVERSARIAL))
    cases.append(_case("tone_adversarial_hit_count",
                       len(hostile_index["C-03"].tone_findings) >= 2, True))
    cases.append(_case("tone_adversarial_ratio_below_one",
                       hostile["summary"]["tone_compliance_ratio"] < 1.0, True))
    cases.append(_case("tone_label_mismatch_code",
                       CODE_TONE_LABEL_MISMATCH
                       in hostile_index["C-03"].issue_codes, True))
    cases.append(_case("tone_label_mismatch_is_warning",
                       CODE_TONE_LABEL_MISMATCH in _WARNING_CODES, True))

    # ---- R. 承诺抽取 ----
    commitment_text = ("感谢审稿人的建议。我们将在下一轮修订中补充对照口径，"
                       "并且会提供完整的核对清单。")
    commitments = extract_commitments(commitment_text, "C-01",
                                      CATEGORY_MUST_FIX)
    cases.append(_case("commitment_extracted_count", len(commitments), 2))
    cases.append(_case("commitment_linked", commitments[0].comment_id, "C-01"))
    cases.append(_case("commitment_marker",
                       commitments[0].marker, "我们将"))
    cases.append(_case("commitment_status", commitments[0].status, "open"))
    cases.append(_case("commitment_none_in_plain_text",
                       len(extract_commitments("本文已按意见修改了相应段落。",
                                               "C-01")), 0))

    # ---- S. 分布与门禁复算 ----
    counts = compute_category_counts(verdicts)
    cases.append(_case("category_counts_recomputed",
                       counts[CATEGORY_MUST_FIX], 3))
    cases.append(_case("category_ratios_sum_to_one",
                       _round(sum(summary["category_ratios"].values()), 4),
                       1.0))
    cases.append(_case("coverage_ratio_known", summary["coverage_ratio"], 1.0))
    cases.append(_case("element_coverage_fact",
                       summary["element_coverage"][ELEMENT_FACT], 1.0))

    # ---- T. 台账与独立复核 ----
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
    # 篡改参与哈希的字段：把该位翻转到与原值相反的一侧，确保链校验必然失败。
    tampered[0]["location_resolved"] = (
        "0" if tampered[0].get("location_resolved") == "1" else "1")
    cases.append(_case("ledger_detects_tamper",
                       verify_ledger(tampered)["ok"], False))
    cases.append(_case("ledger_tamper_reports_mismatch",
                       len(verify_ledger(tampered)["mismatches"]) >= 1, True))
    cases.append(_case("ledger_untampered_ok",
                       verify_ledger(ledger_rows)["ok"], True))

    # ---- U. 上游记录 ----
    cross_absent = cross_check_upstream({}, 6)
    cases.append(_case("cross_unavailable_not_verifiable",
                       cross_absent["verifiable"], False))
    cases.append(_case("cross_unavailable_no_counts_compared",
                       cross_absent["counts_comparable"], False))
    cross_present = cross_check_upstream({
        "upstream_092": {"available": True, "classification_counts":
                          {"comment_total": 6}},
        "upstream_087": {"available": False},
    }, 6)
    cases.append(_case("cross_available_verifiable",
                       cross_present["verifiable"], True))
    cases.append(_case("cross_counts_match",
                       cross_present["counts_match"], True))
    cases.append(_case("cross_comment_total", cross_present["comment_total"], 6))

    # ---- V. 产物渲染 ----
    markdown = render_markdown(
        parsed, verdicts, bundle["commitments"], summary, bundle["gate"],
        bundle["issues"], bundle["upstream"], bundle["ledger_check"],
        bundle["fingerprint"], bundle["generated_at"], DATA_ORIGIN_SELFTEST)
    cases.append(_case("markdown_has_title",
                       "# 093 回复信 v1" in markdown, True))
    cases.append(_case("markdown_has_human_tag",
                       HUMAN_REVIEW_TAG in markdown, True))
    cases.append(_case("markdown_has_upstream_tag",
                       OFFLINE_UPSTREAM_TAG in markdown, True))
    cases.append(_case("markdown_has_all_comment_ids",
                       all(item["comment_id"] in markdown
                           for item in pack["comments"]), True))
    cases.append(_case("markdown_has_location_section",
                       "修改位置核对表" in markdown, True))
    cases.append(_case("markdown_has_disagree_section",
                       "证据与论证核对" in markdown, True))
    cases.append(_case("markdown_has_tone_section",
                       "语气合规审计" in markdown, True))
    cases.append(_case("markdown_has_commitment_section",
                       "承诺清单" in markdown, True))
    cases.append(_case("markdown_has_gate_state",
                       str(bundle["gate"]["state"]) in markdown, True))
    cases.append(_case("markdown_has_boundary_statement",
                       HUMAN_REVIEW_STATEMENT in markdown, True))
    cases.append(_case("markdown_quotes_response_text",
                       "感谢审稿人指出对照条件缺失的问题。" in markdown, True))
    cases.append(_case("markdown_free_of_reserved_markers",
                       bool(PLACEHOLDER_RE.search(markdown)), False))
    payload = render_json_payload(
        parsed, verdicts, bundle["commitments"], summary, bundle["gate"],
        bundle["issues"], bundle["upstream"], bundle["ledger"],
        bundle["ledger_check"], bundle["fingerprint"], bundle["generated_at"],
        DATA_ORIGIN_SELFTEST)
    cases.append(_case("json_has_response_rows",
                       len(payload["responses"]), 6))
    cases.append(_case("json_has_required_elements",
                       payload["required_elements"], list(REQUIRED_ELEMENTS)))
    cases.append(_case("json_has_disclaimers",
                       len(payload["disclaimers"]) >= 5, True))
    cases.append(_case("json_fingerprint_length",
                       len(payload["fingerprint"]), 64))
    cases.append(_case("json_summary_coverage",
                       payload["summary"]["coverage_ratio"], 1.0))
    response_rows = render_response_rows(verdicts)
    cases.append(_case("response_csv_row_count", len(response_rows), 6))
    cases.append(_case("response_csv_location_flag",
                       response_rows[0]["location_resolved"], "1"))
    cases.append(_case("response_csv_argument_flag",
                       response_rows[3]["argument_complete"], "1"))
    commitment_rows = render_commitment_rows(bundle["commitments"])
    cases.append(_case("commitment_csv_row_count_matches",
                       len(commitment_rows),
                       summary["commitment_total"]))
    tone_rows = render_tone_audit(verdicts)
    cases.append(_case("tone_audit_row_count", len(tone_rows), 6))
    cases.append(_case("tone_audit_observed_courteous",
                       tone_rows[0]["observed_tone"], TONE_OBSERVED_COURTEOUS))
    verification = render_verification_payload(summary, bundle["gate"],
                                               [{"path": "x"}], {})
    cases.append(_case("verification_artifact_count",
                       verification["artifact_count"], 1))
    cases.append(_case("verification_requires_human",
                       verification["requires_human"], True))
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload(
                           [{"name": "x", "passed": True}])["passed"], 1))

    # ---- W. 输入不合规分支 ----
    duplicate_id = _deep_copy(pack)
    duplicate_id["comments"][1]["comment_id"] = "C-01"
    cases.append(_expect_raises(
        "duplicate_comment_id_raises", ReplySchemaError,
        lambda: parse_input(duplicate_id)))
    missing_id = _deep_copy(pack)
    missing_id["comments"][0].pop("comment_id")
    cases.append(_expect_raises(
        "missing_comment_id_raises", ResponseIdentityError,
        lambda: parse_input(missing_id)))
    missing_text = _deep_copy(pack)
    missing_text["comments"][0]["text"] = ""
    cases.append(_expect_raises(
        "missing_comment_text_raises", ReplySchemaError,
        lambda: parse_input(missing_text)))
    empty_comments = _deep_copy(pack)
    empty_comments["comments"] = []
    cases.append(_expect_raises(
        "empty_comments_raises", ReplySchemaError,
        lambda: parse_input(empty_comments)))
    missing_revision = _deep_copy(pack)
    missing_revision.pop("revision")
    cases.append(_expect_raises(
        "missing_revision_raises", RevisionDocumentError,
        lambda: parse_input(missing_revision)))
    empty_revision = _deep_copy(pack)
    empty_revision["revision"]["text"] = "   "
    cases.append(_expect_raises(
        "empty_revision_raises", RevisionDocumentError,
        lambda: parse_input(empty_revision)))
    duplicate_evidence = _deep_copy(pack)
    duplicate_evidence["evidence"][1]["evidence_id"] = "EV-01"
    cases.append(_expect_raises(
        "duplicate_evidence_id_raises", ReplySchemaError,
        lambda: parse_input(duplicate_evidence)))
    bad_root = _deep_copy(pack)
    cases.append(_expect_raises(
        "non_mapping_root_raises", ReplySchemaError,
        lambda: parse_input([1, 2, 3])))
    bad_threshold = _deep_copy(pack)
    bad_threshold["thresholds"] = {"min_response_chars": 0}
    cases.append(_expect_raises(
        "invalid_threshold_raises", ReplySchemaError,
        lambda: build_config(bad_threshold["thresholds"])))
    bad_alignment = _deep_copy(pack)
    bad_alignment["thresholds"] = {"weak_alignment_threshold": 1.5}
    cases.append(_expect_raises(
        "invalid_alignment_threshold_raises", ReplySchemaError,
        lambda: build_config(bad_alignment["thresholds"])))
    return cases


# ---------------------------------------------------------------------------
# 18. 步骤类
# ---------------------------------------------------------------------------


class Step093(Step):
    """093 response_letter_v1：逐条回应信撰写与合规复算。

    requires_human = True：回复信正文由作者撰写、签核由作者（或导师）作出；
    本步骤只做逐条覆盖判定、修改位置定位、证据引用核对、礼貌论证要素检测
    与语气合规审计。
    """

    SPEC_NUM = 93  # 与 steps_data.py 的 num=93 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把 092 的三分类结果与修订稿转成可复算的逐条回应信：每条意见必须有"
        "且只有一条回应记录（缺回应即判不合格），必须改项必须标记已修改、"
        "给出修改说明且修改位置能在修订稿中字符串定位（章节/行号/正文三种"
        "锚点），不同意项必须引用已登记证据并具备事实陈述、理由与局限承认"
        "三要素（缺一即判礼貌论证不完整），回应语气按可配置的双语对抗性措辞"
        "词表审计（命中即标记需润色），并抽取承诺清单、复算回应覆盖率与"
        "各类达成率，输出回复信 Markdown、结构化 JSON、逐条回应 CSV、"
        "承诺清单 CSV 与语气审计 JSONL。本步不代写任何学术回应内容，"
        "不代替作者签核，不伪造上游。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.parsed: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.bundle: dict[str, Any] = {}
        self.upstream: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []
        self.recomputed: dict[str, Any] = {}

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        """装载 → 逐条判定 → 写产物。"""
        self.ctx.event("load_input", name=INPUT_NAME, requires_human=True,
                       upstreams=[UPSTREAM_CLASSIFICATION,
                                  UPSTREAM_REVISION_LOG])
        payload, self.config = load_input(self.ctx)
        self.parsed = parse_input(payload)
        self.upstream = read_upstream(self.ctx)
        self.upstream["cross_check"] = cross_check_upstream(
            self.upstream, len(self.parsed["comments"]))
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

    def _write(self) -> StepResult:
        """写出全部产物并回填结果。"""
        bundle = self.bundle
        if not bundle:
            raise ResponseConsistencyError(
                "回复信未生成，拒绝写出空产物")
        store = self.store
        verdicts = bundle["verdicts"]
        written: list[_Path] = []
        written.append(store.write_text(
            ARTIFACT_MAIN,
            render_markdown(
                bundle["parsed"], verdicts, bundle["commitments"],
                bundle["summary"], bundle["gate"], bundle["issues"],
                bundle["upstream"], bundle["ledger_check"],
                bundle["fingerprint"], bundle["generated_at"],
                bundle["data_origin"])))
        written.append(store.write_json(
            ARTIFACT_JSON,
            render_json_payload(
                bundle["parsed"], verdicts, bundle["commitments"],
                bundle["summary"], bundle["gate"], bundle["issues"],
                bundle["upstream"], bundle["ledger"], bundle["ledger_check"],
                bundle["fingerprint"], bundle["generated_at"],
                bundle["data_origin"])))
        written.append(store.write_csv(
            ARTIFACT_CSV, render_response_rows(verdicts),
            RESPONSE_CSV_FIELDS))
        written.append(store.write_csv(
            "093_commitments.csv",
            render_commitment_rows(bundle["commitments"]),
            COMMITMENT_CSV_FIELDS))
        written.append(store.write_jsonl(
            ARTIFACT_TONE_JSONL, render_tone_audit(verdicts)))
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
            render_verification_payload(bundle["summary"], bundle["gate"],
                                        self.artifact_records,
                                        self.recomputed)))
        return self.ctx.result(
            artifacts=written,
            metrics={
                "comment_total": len(bundle["comments"]),
                "response_total": len(bundle["responses"]),
                "responded_total": bundle["summary"]["responded_total"],
                "missing_total": bundle["summary"]["missing_total"],
                "coverage_ratio": bundle["summary"]["coverage_ratio"],
                "must_fix_total": bundle["summary"]["must_fix_total"],
                "must_fix_located_total":
                    bundle["summary"]["must_fix_located_total"],
                "must_fix_compliance_ratio":
                    bundle["summary"]["must_fix_compliance_ratio"],
                "disagree_total": bundle["summary"]["disagree_total"],
                "disagree_evidence_ok_total":
                    bundle["summary"]["disagree_evidence_ok_total"],
                "disagree_argument_ok_total":
                    bundle["summary"]["disagree_argument_ok_total"],
                "disagree_argument_ratio":
                    bundle["summary"]["disagree_argument_ratio"],
                "tone_finding_total": bundle["summary"]["tone_finding_total"],
                "tone_compliance_ratio":
                    bundle["summary"]["tone_compliance_ratio"],
                "commitment_total": bundle["summary"]["commitment_total"],
                "closed_total": bundle["summary"]["closed_total"],
                "closure_ratio": bundle["summary"]["closure_ratio"],
                "blocking_issue_total":
                    bundle["summary"]["blocking_issue_total"],
                "warning_issue_total": bundle["summary"]["warning_issue_total"],
                "signoff_state": bundle["signoff"].state,
                "gate_state": bundle["gate"]["state"],
                "upstream_classification_available": bool(
                    _as_mapping(self.upstream.get(
                        f"upstream_{UPSTREAM_CLASSIFICATION:03d}")).get(
                            "available")),
                "upstream_revision_log_available": bool(
                    _as_mapping(self.upstream.get(
                        f"upstream_{UPSTREAM_REVISION_LOG:03d}")).get(
                            "available")),
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
                "fingerprint": bundle["fingerprint"],
            },
            note=("回复信只做逐条覆盖判定、修改位置定位、证据引用核对、"
                  "礼貌论证要素检测与语气合规审计：没有代替作者撰写回应、"
                  "没有代替作者签核、没有伪造上游；"
                  "每条回应的覆盖、定位、论证与语气判定均可由产物逐条复算。"),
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
        markdown = self._read_text(ARTIFACT_MAIN)
        stored_rows = [_as_mapping(item) for item
                       in _as_sequence(payload.get("responses"))]
        fresh = build_bundle(bundle["parsed"], config=bundle["config"])
        recomputed_ids = [item.comment_id for item in fresh["verdicts"]]
        stored_ids = [item.get("comment_id") for item in stored_rows]
        report["checks"].append({
            "name": "response_table_matches",
            "ok": recomputed_ids == stored_ids,
            "detail": ("从产物读回的回应表行序与重新计算一致"
                       if recomputed_ids == stored_ids
                       else "回应表行序与重新计算不一致"),
        })
        stored_summary = _as_mapping(payload.get("summary"))
        recomputed_coverage = fresh["summary"]["coverage_ratio"]
        coverage_ok = abs(_as_float(stored_summary.get("coverage_ratio"), -1.0)
                           - recomputed_coverage) <= 1e-9
        report["checks"].append({
            "name": "coverage_ratio_matches",
            "ok": coverage_ok,
            "detail": (f"复算覆盖率 {recomputed_coverage}，"
                       f"产物记录 {stored_summary.get('coverage_ratio')}"),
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
            "name": "markdown_carries_human_review_tag",
            "ok": HUMAN_REVIEW_TAG in markdown,
            "detail": "主产物含人工签核标记",
        })
        response_csv = self._read_csv(ARTIFACT_CSV)
        report["checks"].append({
            "name": "response_csv_row_count",
            "ok": len(response_csv) == len(bundle["verdicts"]),
            "detail": (f"逐条回应 CSV {len(response_csv)} 行 / 意见 "
                       f"{len(bundle['verdicts'])} 条"),
        })
        tone_rows = self._read_jsonl(ARTIFACT_TONE_JSONL)
        report["checks"].append({
            "name": "tone_audit_row_count",
            "ok": len(tone_rows) == len(bundle["verdicts"]),
            "detail": (f"语气审计 JSONL {len(tone_rows)} 行 / 意见 "
                       f"{len(bundle['verdicts'])} 条"),
        })
        report["consistent"] = all(item["ok"] for item in report["checks"])
        report["coverage_ratio"] = recomputed_coverage
        report["gate_state"] = fresh["gate"]["state"]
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
                          detail="回复信未生成，无法核对产物",
                          evidence=ARTIFACT_MAIN)]
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MAIN)
        verdicts = bundle["verdicts"]
        summary = bundle["summary"]
        gate = bundle["gate"]
        checks: list[Check] = []

        # 1. 主产物存在且包含每一条意见编号
        comment_ids = [item.comment_id for item in bundle["comments"]]
        missing_ids = [cid for cid in comment_ids if cid not in markdown]
        checks.append(Check(
            name="response_letter_contains_every_comment",
            passed=(bool(markdown) and not missing_ids and bool(comment_ids)),
            detail=(f"主产物 {ARTIFACT_MAIN} 字符 {len(markdown)}，"
                    f"意见 {len(comment_ids)} 条，缺失编号 {missing_ids}"),
            evidence=ARTIFACT_MAIN))

        # 2. 每条意见都有回应（覆盖率 = 1）
        missing_responses = [item.comment_id for item in verdicts
                             if not item.has_response]
        stored_coverage = _as_float(summary.get("coverage_ratio"), -1.0)
        checks.append(Check(
            name="every_comment_has_a_response",
            passed=(not missing_responses
                    and abs(stored_coverage - 1.0) <= 1e-9
                    and len(verdicts) == len(comment_ids)),
            detail=(f"意见 {len(comment_ids)} 条，有回应 "
                    f"{summary.get('responded_total', 0)} 条，"
                    f"缺回应 {missing_responses}，复算覆盖率 {stored_coverage}"),
            evidence=ARTIFACT_CSV))

        # 3. 没有悬空回应（每条回应都指向清单内的意见）
        dangling = [item.comment_id for item in verdicts
                    if item.status == STATUS_DANGLING_RESPONSE]
        checks.append(Check(
            name="no_dangling_response",
            passed=not dangling and bool(verdicts),
            detail=f"指向清单外意见的回应：{dangling}",
            evidence=ARTIFACT_JSON))

        # 4. 必须改项都标记了已修改
        must_fix = [item for item in verdicts
                    if item.category == CATEGORY_MUST_FIX]
        unmodified = [item.comment_id for item in must_fix
                      if not item.modified]
        checks.append(Check(
            name="must_fix_items_marked_modified",
            passed=(not unmodified and bool(must_fix)),
            detail=(f"必须改项 {len(must_fix)} 条，未标记已修改 {unmodified}"),
            evidence=ARTIFACT_CSV))

        # 5. 必须改项的修改位置都能在修订稿中定位
        unlocated = [item.comment_id for item in must_fix
                     if not item.location_resolved]
        stored_located = _as_int(summary.get("must_fix_located_total"), -1)
        checks.append(Check(
            name="must_fix_change_location_resolvable",
            passed=(not unlocated and bool(must_fix)
                    and stored_located == len(must_fix)),
            detail=(f"必须改项 {len(must_fix)} 条，不可定位 {unlocated}，"
                    f"产物记录定位 {stored_located} 条"),
            evidence=ARTIFACT_CSV))

        # 6. 修改位置的定位类型都是三种锚点之一
        valid_kinds = {"section", "line", "text"}
        bad_kinds = [item.comment_id for item in must_fix
                     if item.location_resolved
                     and item.location_kind not in valid_kinds]
        checks.append(Check(
            name="change_location_anchor_kind_valid",
            passed=not bad_kinds,
            detail=(f"定位类型不在 章节/行号/正文 三选一内的条目：{bad_kinds}"),
            evidence=ARTIFACT_CSV))

        # 7. 不同意项都引用了已登记证据
        disagree = [item for item in verdicts
                    if item.category == CATEGORY_DISAGREE]
        no_evidence = [item.comment_id for item in disagree
                       if not item.resolved_evidence_ids
                       or item.unknown_evidence_ids]
        checks.append(Check(
            name="disagree_items_cite_registered_evidence",
            passed=(not no_evidence and bool(disagree)),
            detail=(f"不同意项 {len(disagree)} 条，"
                    f"证据未齐备或含未登记编号：{no_evidence}"),
            evidence=ARTIFACT_JSON))

        # 8. 不同意项的礼貌论证三要素齐备
        weak = [item.comment_id for item in disagree
                if not item.argument_complete]
        stored_arg_ratio = _as_float(summary.get("disagree_argument_ratio"),
                                     -1.0)
        checks.append(Check(
            name="disagree_items_have_polite_argument",
            passed=(not weak and bool(disagree)
                    and abs(stored_arg_ratio - 1.0) <= 1e-9),
            detail=(f"不同意项 {len(disagree)} 条，论证要素不齐备 {weak}，"
                    f"复算达成率 {stored_arg_ratio}"),
            evidence=ARTIFACT_JSON))

        # 9. 语气合规：没有条目命中对抗性措辞
        tone_flagged = [item.comment_id for item in verdicts
                        if item.tone_findings]
        stored_tone_ratio = _as_float(summary.get("tone_compliance_ratio"),
                                      -1.0)
        checks.append(Check(
            name="tone_compliance_no_adversarial_term",
            passed=(not tone_flagged
                    and abs(stored_tone_ratio - 1.0) <= 1e-9),
            detail=(f"命中对抗性措辞的条目：{tone_flagged}，"
                    f"复算合规率 {stored_tone_ratio}"),
            evidence=ARTIFACT_TONE_JSONL))

        # 10. 语气审计 JSONL 逐行与复算一致
        tone_rows = self._read_jsonl(ARTIFACT_TONE_JSONL)
        tone_ok = len(tone_rows) == len(verdicts)
        for row, verdict in zip(tone_rows, verdicts):
            if (_as_text(row.get("comment_id")) != verdict.comment_id
                    or _as_text(row.get("observed_tone"))
                    != verdict.observed_tone
                    or _as_int(row.get("tone_hit_count"), -1)
                    != len(verdict.tone_findings)):
                tone_ok = False
        checks.append(Check(
            name="tone_audit_jsonl_matches_recomputation",
            passed=tone_ok and bool(tone_rows),
            detail=(f"语气审计 JSONL {len(tone_rows)} 行 / 意见 "
                    f"{len(verdicts)} 条，逐行复算一致={tone_ok}"),
            evidence=ARTIFACT_TONE_JSONL))

        # 11. 逐条回应 CSV 行数与逐行字段和复算一致
        response_csv = self._read_csv(ARTIFACT_CSV)
        csv_ok = len(response_csv) == len(verdicts)
        for row, verdict in zip(response_csv, verdicts):
            if (_as_text(row.get("comment_id")) != verdict.comment_id
                    or _as_text(row.get("status")) != verdict.status
                    or _as_text(row.get("location_resolved"))
                    != ("1" if verdict.location_resolved else "0")
                    or _as_text(row.get("argument_complete"))
                    != ("1" if verdict.argument_complete else "0")):
                csv_ok = False
        checks.append(Check(
            name="response_csv_matches_recomputation",
            passed=csv_ok and bool(response_csv),
            detail=(f"逐条回应 CSV {len(response_csv)} 行 / 意见 "
                    f"{len(verdicts)} 条，逐行复算一致={csv_ok}"),
            evidence=ARTIFACT_CSV))

        # 12. 每条回应都在主产物中逐字出现（不得替作者改写）
        rewritten = [item.comment_id for item in verdicts
                     if item.has_response and item.response_text
                     and item.response_text not in markdown]
        checks.append(Check(
            name="response_text_quoted_verbatim",
            passed=not rewritten,
            detail=(f"回应正文未逐字出现在主产物中的条目：{rewritten}"),
            evidence=ARTIFACT_MAIN))

        # 13. 回应正文与结构化 JSON 中的摘要一致
        stored_rows = [_as_mapping(item) for item
                       in _as_sequence(payload.get("responses"))]
        digest_ok = len(stored_rows) == len(verdicts)
        for row, verdict in zip(stored_rows, verdicts):
            if (_as_text(row.get("response_sha256"))
                    != verdict.response_sha256
                    or _as_text(row.get("status")) != verdict.status
                    or _as_int(row.get("response_chars"), -1)
                    != verdict.response_chars):
                digest_ok = False
        checks.append(Check(
            name="response_digest_recorded_consistently",
            passed=digest_ok and bool(stored_rows),
            detail=(f"结构化回复信 {len(stored_rows)} 行，"
                    f"逐行摘要与状态复算一致={digest_ok}"),
            evidence=ARTIFACT_JSON))

        # 14. 承诺清单与总账一致，且每条承诺都关联到具体意见
        stored_commitments = [_as_mapping(item) for item
                              in _as_sequence(payload.get("commitments"))]
        commitment_ok = (len(stored_commitments)
                         == _as_int(summary.get("commitment_total"), -1))
        unlinked = [item.get("commitment_id", "") for item
                    in stored_commitments if not item.get("comment_id")]
        if unlinked:
            commitment_ok = False
        checks.append(Check(
            name="commitment_ledger_consistent",
            passed=commitment_ok,
            detail=(f"承诺 {len(stored_commitments)} 条，"
                    f"总账记 {_as_int(summary.get('commitment_total'), 0)} 条，"
                    f"未关联意见 {unlinked}"),
            evidence="093_commitments.csv"))

        # 15. 台账哈希链可复算且与产物一致
        stored_ledger = [_as_mapping(item) for item
                         in _as_sequence(payload.get("ledger"))]
        ledger_check = verify_ledger(stored_ledger)
        checks.append(Check(
            name="response_ledger_hash_chain_recomputed",
            passed=(bool(ledger_check.get("ok"))
                    and _as_int(ledger_check.get("length"), 0)
                    == len(verdicts)),
            detail=(f"台账 {ledger_check.get('length')} 条 / 回应 "
                    f"{len(verdicts)} 条，链校验={ledger_check.get('ok')}"),
            evidence=ARTIFACT_JSON))

        # 16. 覆盖率与门禁结论可复算
        recomputed_gate = compute_gate(verdicts, bundle["signoff"])
        checks.append(Check(
            name="gate_state_matches_recomputation",
            passed=(recomputed_gate["state"] == gate["state"]
                    and recomputed_gate["blocking_reasons"]
                    == gate["blocking_reasons"]),
            detail=(f"复算门禁 {recomputed_gate['state']}，"
                    f"产物记录 {gate['state']}"),
            evidence=ARTIFACT_JSON))

        # 17. 签核状态如实登记（未签核即 pending，不自动通过）
        signoff = bundle["signoff"]
        stored_signoff = _as_text(summary.get("signoff_state"))
        checks.append(Check(
            name="signoff_state_recorded_truthfully",
            passed=(stored_signoff == signoff.state
                    and stored_signoff in SIGNOFF_ORDER),
            detail=(f"签核状态：{signoff_label(signoff.state)}"
                    f"（签核人 {signoff.signer or '未记录'}）"),
            evidence=ARTIFACT_JSON))

        # 18. 上游可用性如实记录（缺失也必须写明原因）
        stored_upstream = _as_mapping(payload.get("upstream"))
        upstream_ok = True
        upstream_detail: list[str] = []
        for step in (UPSTREAM_CLASSIFICATION, UPSTREAM_REVISION_LOG):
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

        # 19. 问题清单被如实登记（阻断项与提示项分开）
        stored_issues = [_as_mapping(item) for item
                         in _as_sequence(payload.get("issues"))]
        stored_blocking = sum(1 for item in stored_issues
                              if _as_text(item.get("severity"))
                              == SEVERITY_BLOCKING)
        stored_warning = sum(1 for item in stored_issues
                             if _as_text(item.get("severity"))
                             == SEVERITY_WARNING)
        checks.append(Check(
            name="issue_report_recorded",
            passed=(stored_blocking
                    == _as_int(summary.get("blocking_issue_total"), -1)
                    and stored_warning
                    == _as_int(summary.get("warning_issue_total"), -1)
                    and "问题清单" in markdown),
            detail=(f"问题清单 {len(stored_issues)} 条（阻断 {stored_blocking}，"
                    f"提示 {stored_warning}），总账阻断 "
                    f"{summary.get('blocking_issue_total')} / 提示 "
                    f"{summary.get('warning_issue_total')}"),
            evidence=ARTIFACT_JSON))

        # 20. 人工边界声明在主产物与结构化载荷中都在
        checks.append(Check(
            name="human_review_boundary_declared",
            passed=(HUMAN_REVIEW_TAG in markdown
                    and HUMAN_REVIEW_STATEMENT in markdown
                    and _as_text(payload.get("human_review_tag"))
                    == HUMAN_REVIEW_TAG),
            detail=("主产物与结构化载荷均声明「回应由作者撰写、签核由作者作出，"
                    "程序不代写也不代为签字」"),
            evidence=ARTIFACT_MAIN))

        # 21. 内嵌自测已写出且全部通过
        selftest = self._read_json(ARTIFACT_SELFTEST)
        checks.append(Check(
            name="selftest_all_passed",
            passed=(_as_int(selftest.get("total"), 0) >= 40
                    and _as_int(selftest.get("passed"), 0)
                    == _as_int(selftest.get("total"), -1)),
            detail=(f"内嵌自测 {_as_int(selftest.get('passed'), 0)}/"
                    f"{_as_int(selftest.get('total'), 0)} 通过"),
            evidence=ARTIFACT_SELFTEST))

        # 22. 磁盘复算一致
        recomputed = _as_mapping(self.recomputed)
        checks.append(Check(
            name="artifacts_recomputed_from_disk_consistent",
            passed=_as_bool(recomputed.get("consistent")),
            detail=(f"磁盘复算 {len(_as_sequence(recomputed.get('checks')))} "
                    f"项，一致={recomputed.get('consistent')}"),
            evidence=ARTIFACT_VERIFICATION))

        # 23. 数据来源被如实声明
        declared = _as_text(payload.get("data_origin"))
        checks.append(Check(
            name="data_origin_declared",
            passed=(declared in (DATA_ORIGIN_SELFTEST, DATA_ORIGIN_REAL)
                    and declared in markdown),
            detail=(f"数据来源标记 {declared}，主产物同步声明="
                    f"{declared in markdown}"),
            evidence=ARTIFACT_JSON))

        # 24. 独立第二遍重算与首次结果完全一致
        recompute_report = recompute_bundle(
            bundle["parsed"], bundle["config"], bundle)
        checks.append(Check(
            name="independent_recomputation_consistent",
            passed=_as_bool(recompute_report.get("ok")),
            detail=(f"独立重算意见 {recompute_report.get('checked_comments')} "
                    f"条、台账 {recompute_report.get('checked_ledger_entries')} "
                    f"条，一致={recompute_report.get('ok')}；"
                    f"不一致项 {recompute_report.get('mismatches')}"),
            evidence=ARTIFACT_VERIFICATION))
        return checks


# ---------------------------------------------------------------------------
# 19. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 093 response_letter_v1：逐条回应信撰写与合规复算")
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


STEP_CLASS = Step093


if __name__ == "__main__":
    _sys.exit(main())
