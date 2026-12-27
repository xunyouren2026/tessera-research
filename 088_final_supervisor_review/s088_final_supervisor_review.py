# -*- coding: utf-8 -*-
"""步骤 088/100 · final_supervisor_review（导师终审：贡献声明与局限性）。

规格唯一来源：项目根 ``steps_data.py`` 的 num=88 记录，本模块不另写一套规格。
    职责  : 导师终审：贡献声明与局限性
    输入  : 087（按模拟审稿修改后的修订稿与逐条修改记录）
    输出  : 终审意见 + 修订
    产物  : outputs/088_final_review.md
    验收  : 贡献声明与 gap/假设对应；局限性覆盖红队清单；作者顺序/署名确认
    关联  : researchkit verify.claim_audit（I1）/ paper-sprint-review

本模块把「导师终审」转成**可校验的对应关系闭环**，程序只做账、只复核，
不替导师下学术判断，也不替作者改写贡献或局限文字。整条计算链如下，
每一步的中间量都写进产物，验收方不信任内存对象也能逐行重算：

    1. **装载与归一**（``canonical_id`` / ``parse_input``）
       - 所有编号（gap / 假设 / 贡献 / 局限 / 红队项 / 作者 / 证据 / 意见）
         走同一个归一函数：折叠全角、统一大小写、分隔符归一、
         数字段补足两位（``gap_1`` → ``GAP-01``、``RT-003`` → ``RT-03``），
         使 078 的 ``RT-001`` 与本次录入的 ``RT-1`` 能对上同一张清单；
       - 自检材料必须同时带 ``synthetic=true`` 与 SYNTHETIC 声明，缺一声明
         直接拒收，避免把合成材料当成评审证据；
       - 编号重复、类型未知、必填字段缺失一律报错，不做静默兜底。

    2. **贡献声明 ↔ gap/假设 存在性校验**（``check_contributions``）
       - 每条贡献必须声明至少一个锚点（gap 或假设）；锚点必须在已登记的
         gap 表 / 假设表里存在，证据编号必须在证据表里存在；
       - 状态受控：``linked`` / ``partially_linked`` / ``unlinked`` /
         ``no_anchor_declared``；只有 ``linked`` 且证据与署名归属都干净
         才记 ``link_ok``；
       - 作者归属双向核对：贡献声明的 ``author_ids`` 与作者表的认领清单
         必须一致，单边声明即记冲突，不静默合并。

    3. **局限性 → 红队清单覆盖**（``check_limitations`` / ``coverage_rows``）
       - 把红队清单（078 的 issue 清单）当作**覆盖分母**，局限条目引用
         的红队编号构成覆盖分子；``missing = 清单 − 覆盖``，必须为空；
       - 引用清单里不存在的编号记 ``unknown``，不允许"编个编号就算覆盖"；
       - 未被覆盖的红队项给出**建议匹配**（词元 Jaccard + 字符 LCS 相似度），
         只作人工排查线索，程序不据此认定已覆盖——这是本步最重要的诚实边界。

    4. **作者顺序与署名**（``check_authors`` / ``order_report``）
       - 顺序号必须是 1..N 的置换：重复、跳号、越界分别记问题；
       - 贡献归属用**二分图最大匹配**（Kuhn 增广路）判定是否存在
         无争议的"一条贡献至少一位署名人"指派，未被匹配的贡献记未归属；
       - 署名确认记录须有确认人、可解析的确认时间、与作者表一致的顺序；
         两套顺序的差异用 **Kendall tau 逆序数**度量（0 表示完全一致）；
       - 作者未签署、共同贡献没有首位责任人时如实列出，不替作者决定署名。

    5. **终审意见状态机**（``build_ledger`` / ``evaluate_decisions``）
       - 逐条意见按输入顺序串成**哈希链**（``record_hash = SHA256(prev + 载荷)``），
         任何一条被改动都能在复核时被发现；
       - 状态受控：``approved`` / ``needs_revision`` / ``rejected`` /
         ``pending_record_missing`` / ``ambiguous_timestamp`` / ``invalid_target``；
       - 每个受审目标（每条贡献、每条局限、作者顺序、署名、终稿）都必须有
         至少一条意见；**缺记录如实标 pending**，绝不默认放行；
       - 同一目标同一时刻出现两个不同结论记 ``ambiguous_timestamp``，
         要求导师澄清，程序不替导师挑一个。

    6. **待办与终审状态**（``build_followups`` / ``compute_summary``）
       - 结构问题（对应缺失、覆盖缺口、署名冲突）与意见结论（需修改、驳回、
         待补记录）统一转成待办，分「结构 / 意见 / 署名」三类并标阻塞性；
       - 终审状态按优先级排序：``rejected`` > ``needs_revision`` >
         ``blocked_structure`` > ``pending_decision_record`` >
         ``approved_records_complete``；
       - ``approved_records_complete`` 的字面含义是"材料层面的对应关系齐了"，
         仍须导师在报告签署栏手写确认，程序不代签、不代批。

    7. **判据与指纹**（``build_criteria`` / ``recompute_criterion``）
       - 三条规格验收条件 + 一条意见完备条件落成结构化判据行：
         ``criterion / requirement / measured / threshold / comparison / ok``；
       - 判据行可被纯机械重算（只用 measured 与 threshold 比较）；
       - 全部输入结构算一个 SHA-256 指纹，同输入必得同指纹。

    8. **上游 087 / 078 并入**（``read_upstream`` / ``cross_check_upstream``）
       - 读 087 的逐条闭环表与 078 的红队清单，核对本步引用的红队编号
         是否在上游清单里出现，记 ``matched / missing / extra`` 与 SHA-256；
       - 上游缺失**不算失败**，如实记 ``available=false`` + 原因，
         绝不编造"已与红队清单对齐"的结论。

产物（全部由结构化结果驱动，程序不替导师写意见）：

    * ``088_final_review.md``：主产物。终审速览、策略与血缘、判据实测、
      贡献声明对应矩阵、局限覆盖红队清单、作者顺序与署名、终审意见逐条、
      待办与修订清单、口径与人工签署栏；含六段机器可复读标记；
    * ``088_review.json``：结构化结果（全部输入结构、检查行、意见链、待办、
      统计、判据、指纹、上游快照）；
    * ``088_correspondence.csv``：对应关系矩阵（贡献↔gap/假设、局限↔红队项、
      作者↔贡献、作者顺序/署名），一行一条关系，可逐行复核；
    * ``088_followups.csv``：待办清单（分类、目标、原因、要求动作、是否阻塞）；
    * ``088_self_test.json`` / ``088_verification.json``：自测与产物核验记录。

它明确不做、也绝不伪装做的事：

    * 不替导师终审：不生成任何终审意见，不把"程序算齐了"当成"导师通过了"；
    * 不代写贡献声明或局限性文字：文字来自录入材料，程序只核对对应关系；
    * 不把相似度当覆盖证据：文本相近只作为人工排查线索写入报告；
    * 不默认放行缺记录的目标：缺终审记录一律 ``pending`` 并进入待办；
    * 不改写作者顺序，也不替作者决定共同贡献的首位责任人；
    * 不在上游缺失时编造对齐结论；
    * 不联网、不调用外部服务：全部计算在本文件内完成，可复算；
    * 不把自检合成材料当研究证据：产物带 SYNTHETIC 声明，真实模式缺输入
      由框架抛 ``EvidenceError`` 阻塞。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 088_final_supervisor_review/s088_final_supervisor_review.py --self-test
    python -m research_agent run 088 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（088_final_supervisor_review/），不是 Python 包。
# 加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
# 缺输入一律由框架抛 EvidenceError；此导入保持与其他步骤一致的契约。
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、受控枚举、机器标记、编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 88
SLUG = "final_supervisor_review"
INPUT_NAME = "088_input"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_MD = spec_of(STEP_NUM).artifact_rel          # 088_final_review.md
ARTIFACT_JSON = "088_review.json"                     # 结构化结果
ARTIFACT_MATRIX = "088_correspondence.csv"            # 对应关系矩阵
ARTIFACT_FOLLOWUPS = "088_followups.csv"                      # 待办清单
ARTIFACT_SELFTEST = "088_self_test.json"              # 内嵌自测记录
ARTIFACT_VERIFICATION = "088_verification.json"       # 产物核验记录

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 哈希链创世串：与具体输入无关，保证同输入同链、跨机器可复算。
LEDGER_GENESIS_PREFIX = "088|final_supervisor_review|ledger|v1"

# 上游：规格声明输入来自 087；078 的红队清单是本步覆盖分母的来源。
# 两者都按 optional 读取，缺失不算失败，如实记录。
UPSTREAM_STEPS: tuple[tuple[int, str, str, str], ...] = (
    (87, "revision_by_review", "087_revision_log.md", "087_closure.csv"),
    (78, "red_team_review", "078_redteam.md", "078_issues.jsonl"),
)

# 锚点类型：贡献只能回指到这两类已登记对象。
ANCHOR_GAP = "gap"
ANCHOR_HYPOTHESIS = "hypothesis"
ANCHOR_KINDS: tuple[str, ...] = (ANCHOR_GAP, ANCHOR_HYPOTHESIS)
ANCHOR_LABELS: dict[str, str] = {
    ANCHOR_GAP: "研究空白（gap）",
    ANCHOR_HYPOTHESIS: "研究假设",
}
ANCHOR_PAIRS: tuple[tuple[str, str], ...] = (
    ("gap", ANCHOR_GAP), ("gaps", ANCHOR_GAP), ("空白", ANCHOR_GAP),
    ("hypothesis", ANCHOR_HYPOTHESIS), ("hypotheses", ANCHOR_HYPOTHESIS),
    ("hyp", ANCHOR_HYPOTHESIS), ("假设", ANCHOR_HYPOTHESIS),
)
ANCHOR_ALIASES: dict[str, str] = {key: value for key, value in ANCHOR_PAIRS}

# 贡献类型：只用于分类统计，不参与合格判定。
CONTRIB_KINDS: tuple[str, ...] = (
    "method", "hypothesis_test", "benchmark", "artifact", "theory",
)
CONTRIB_KIND_LABELS: dict[str, str] = {
    "method": "方法/口径",
    "hypothesis_test": "假设检验",
    "benchmark": "对照/基线",
    "artifact": "数据或代码产物",
    "theory": "理论论证",
}

# 贡献对应状态：受控枚举，报告、CSV、断言共用同一批常量。
CONTRIB_LINKED = "linked"
CONTRIB_PARTIAL = "partially_linked"
CONTRIB_UNLINKED = "unlinked"
CONTRIB_NO_ANCHOR = "no_anchor_declared"
CONTRIB_LABELS: dict[str, str] = {
    CONTRIB_LINKED: "对应完整（锚点与证据均可查）",
    CONTRIB_PARTIAL: "部分对应（存在查不到的锚点或证据）",
    CONTRIB_UNLINKED: "未对应（锚点全部查不到）",
    CONTRIB_NO_ANCHOR: "未声明任何 gap/假设 锚点",
}

# 局限条目状态。
LIMIT_COVERED = "covered"
LIMIT_PARTIAL = "covered_with_unknown_ref"
LIMIT_NO_LINK = "no_red_team_link"
LIMIT_LABELS: dict[str, str] = {
    LIMIT_COVERED: "引用的红队编号全部在清单内",
    LIMIT_PARTIAL: "引用了清单外的红队编号",
    LIMIT_NO_LINK: "未引用任何清单内的红队编号",
}

# 红队清单条目的覆盖状态。
RT_COVERED = "covered"
RT_UNCOVERED = "uncovered"
RT_LABELS: dict[str, str] = {
    RT_COVERED: "已被局限章节覆盖",
    RT_UNCOVERED: "未被任何局限条目覆盖",
}

# 作者行状态码（可多条并存，故用元组而非单一枚举）。
AUTH_ORDER_DUP = "duplicate_order"
AUTH_ORDER_GAP = "order_gap"
AUTH_ORDER_OUT = "order_out_of_range"
AUTH_NO_CLAIM = "no_contribution_claimed"
AUTH_UNKNOWN_CLAIM = "claims_unknown_contribution"
AUTH_OWNERSHIP = "ownership_mismatch"
AUTH_UNSIGNED = "not_signed"
AUTH_CODE_LABELS: dict[str, str] = {
    AUTH_ORDER_DUP: "顺序号重复",
    AUTH_ORDER_GAP: "顺序号跳号",
    AUTH_ORDER_OUT: "顺序号越界",
    AUTH_NO_CLAIM: "未认领任何贡献",
    AUTH_UNKNOWN_CLAIM: "认领了不存在的贡献",
    AUTH_OWNERSHIP: "贡献归属与声明不一致",
    AUTH_UNSIGNED: "未记录签署",
}

# 终审意见状态（受控）。
DEC_APPROVED = "approved"
DEC_NEEDS_REVISION = "needs_revision"
DEC_REJECTED = "rejected"
DEC_PENDING = "pending_record_missing"
DEC_AMBIGUOUS = "ambiguous_timestamp"
DEC_INVALID_TARGET = "invalid_target"
DEC_STATES: tuple[str, ...] = (
    DEC_APPROVED, DEC_NEEDS_REVISION, DEC_REJECTED, DEC_PENDING,
    DEC_AMBIGUOUS, DEC_INVALID_TARGET,
)
DEC_LABELS: dict[str, str] = {
    DEC_APPROVED: "通过",
    DEC_NEEDS_REVISION: "需修改",
    DEC_REJECTED: "驳回",
    DEC_PENDING: "缺终审记录（待补）",
    DEC_AMBIGUOUS: "同一时刻两个结论（待澄清）",
    DEC_INVALID_TARGET: "指向未登记目标",
}
DEC_PAIRS: tuple[tuple[str, str], ...] = (
    ("approved", DEC_APPROVED), ("approve", DEC_APPROVED),
    ("pass", DEC_APPROVED), ("通过", DEC_APPROVED), ("同意", DEC_APPROVED),
    ("needs_revision", DEC_NEEDS_REVISION), ("revision", DEC_NEEDS_REVISION),
    ("revise", DEC_NEEDS_REVISION), ("需修改", DEC_NEEDS_REVISION),
    ("退回修改", DEC_NEEDS_REVISION),
    ("rejected", DEC_REJECTED), ("reject", DEC_REJECTED),
    ("驳回", DEC_REJECTED), ("不通过", DEC_REJECTED),
    ("pending", DEC_PENDING), ("待定", DEC_PENDING), ("未审定", DEC_PENDING),
)
DEC_ALIASES: dict[str, str] = {key: value for key, value in DEC_PAIRS}

# 受审目标类型：每条贡献、每条局限、作者顺序、署名记录、终稿各算一个目标。
TARGET_CONTRIBUTION = "contribution"
TARGET_LIMITATION = "limitation"
TARGET_AUTHOR_ORDER = "author_order"
TARGET_SIGNATURE = "signature"
TARGET_MANUSCRIPT = "manuscript"
TARGET_TYPES: tuple[str, ...] = (
    TARGET_CONTRIBUTION, TARGET_LIMITATION, TARGET_AUTHOR_ORDER,
    TARGET_SIGNATURE, TARGET_MANUSCRIPT,
)
AUTHOR_ORDER_ID = "AUTHOR-ORDER"
MANUSCRIPT_ID = "MANUSCRIPT"
SIGNATURE_FALLBACK_ID = "SIGNATURE"

# 待办来源与分类。
SRC_STRUCTURE = "structure"
SRC_DECISION = "decision"
SRC_SIGNATURE = "signature"
CATEGORY_CONTRIBUTION = "contribution_link"
CATEGORY_LIMITATION = "limitation_coverage"
CATEGORY_AUTHOR = "author_order"
CATEGORY_SIGNATURE = "signature"
CATEGORY_DECISION = "supervisor_decision"
CATEGORIES: tuple[str, ...] = (
    CATEGORY_CONTRIBUTION, CATEGORY_LIMITATION, CATEGORY_AUTHOR,
    CATEGORY_SIGNATURE, CATEGORY_DECISION,
)
CATEGORY_LABELS: dict[str, str] = {
    CATEGORY_CONTRIBUTION: "贡献声明对应",
    CATEGORY_LIMITATION: "局限性覆盖",
    CATEGORY_AUTHOR: "作者顺序/归属",
    CATEGORY_SIGNATURE: "署名确认",
    CATEGORY_DECISION: "终审意见",
}

# 终审状态（按优先级从重到轻）。
GATE_APPROVED = "approved_records_complete"
GATE_NEEDS_REVISION = "needs_revision"
GATE_REJECTED = "rejected"
GATE_BLOCKED_STRUCTURE = "blocked_structure"
GATE_PENDING = "pending_decision_record"
GATE_LABELS: dict[str, str] = {
    GATE_APPROVED: "记录齐备（仅代表材料闭环，仍须导师签署）",
    GATE_NEEDS_REVISION: "需修改：导师意见要求修订后再审",
    GATE_REJECTED: "已驳回：需重新提交终审",
    GATE_BLOCKED_STRUCTURE: "结构未闭环：存在对应/覆盖/署名问题",
    GATE_PENDING: "待补终审记录：存在未审定的目标",
}

# 四条验收判据（三条规格条件 + 一条意见完备条件）。
CRIT_CONTRIB = "contribution_anchor_linkage"
CRIT_LIMIT = "limitation_red_team_coverage"
CRIT_AUTHOR = "author_order_signature_confirmed"
CRIT_DECISION = "supervisor_decisions_recorded"
CRITERIA_NAMES: tuple[str, ...] = (
    CRIT_CONTRIB, CRIT_LIMIT, CRIT_AUTHOR, CRIT_DECISION,
)
CRITERIA_REQUIREMENTS: dict[str, str] = {
    CRIT_CONTRIB: "每条贡献声明都必须回指已登记的 gap 或假设（存在性校验）",
    CRIT_LIMIT: "局限性章节必须覆盖红队清单全部条目（差集为空）",
    CRIT_AUTHOR: "作者顺序为 1..N 置换、归属无冲突、署名确认与顺序一致",
    CRIT_DECISION: "每个受审目标都有当前终审意见，且意见理由达到最小字数",
}

# 机器可复读标记：报告与验收共用同一批常量，避免字符串漂移。
MD_ACCEPT_BEGIN = "<!-- ACCEPTANCE:BEGIN -->"
MD_ACCEPT_END = "<!-- ACCEPTANCE:END -->"
MD_CONTRIB_BEGIN = "<!-- CONTRIBUTION:BEGIN -->"
MD_CONTRIB_END = "<!-- CONTRIBUTION:END -->"
MD_LIMIT_BEGIN = "<!-- LIMITATION:BEGIN -->"
MD_LIMIT_END = "<!-- LIMITATION:END -->"
MD_AUTHOR_BEGIN = "<!-- AUTHOR:BEGIN -->"
MD_AUTHOR_END = "<!-- AUTHOR:END -->"
MD_DECISION_BEGIN = "<!-- DECISION:BEGIN -->"
MD_DECISION_END = "<!-- DECISION:END -->"
MD_FOLLOWUP_BEGIN = "<!-- FOLLOWUP:BEGIN -->"
MD_FOLLOWUP_END = "<!-- FOLLOWUP:END -->"

# report 内必需的小节标题（验收断言直接检查这些串）。
MD_REQUIRED_HEADERS: tuple[str, ...] = (
    "## 1. 终审设置与输入",
    "## 2. 验收判据实测",
    "## 3. 贡献声明与 gap/假设 对应",
    "## 4. 局限性覆盖红队清单",
    "## 5. 作者顺序与署名确认",
    "## 6. 导师终审意见逐条",
    "## 7. 待办与修订清单",
)

# CSV 表头（与 JSON 键一致，便于逐行核对）。
MATRIX_FIELDS: tuple[str, ...] = (
    "relation", "left_type", "left_id", "right_type", "right_id",
    "declared", "resolved", "status", "detail",
)
FOLLOWUP_FIELDS: tuple[str, ...] = (
    "followup_id", "category", "source", "target_type", "target_id", "reason",
    "required_action", "blocking", "owner",
)

# ---------------------------------------------------------------------------
# 编译期正则
# ---------------------------------------------------------------------------

WS_RE = re.compile(r"\s+")
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'\-]*")
ID_CORE_RE = re.compile(r"^([A-Z]+)-?(\d+)$")
SEP_RE = re.compile(r"[\s_./\\]+")
DASH_RE = re.compile(r"-{2,}")

# 编号补位宽度：gap_1 → GAP-01；三位及以上保持原样（RT-001 → RT-01）。
MIN_ID_DIGITS = 2
# 相似度建议的默认阈值（可被策略覆盖）。
DEFAULT_DUP_THRESHOLD = 0.82

# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序不变量被破坏"
# ---------------------------------------------------------------------------


class ReviewSchemaError(ValueError):
    """输入结构不合规（缺表、缺字段、类型错误、合成声明缺失）。"""


class AnchorSchemaError(ValueError):
    """锚点表非法（编号为空/重复、类型未知、来源步骤非法）。"""


class ContributionSchemaError(ValueError):
    """贡献声明非法（编号重复、类型未知、未声明作者或锚点字段类型错误）。"""


class LimitationSchemaError(ValueError):
    """局限条目非法（编号重复、缺正文、引用的编号格式非法）。"""


class AuthorSchemaError(ValueError):
    """作者记录非法（编号重复、顺序非整数、认领字段不是列表）。"""


class DecisionSchemaError(ValueError):
    """终审意见非法（结论未知、目标类型未知、时间不可解析）。"""


class PolicyError(ValueError):
    """策略参数自相矛盾（阈值越界、最小字数不合理）。"""


class LedgerError(RuntimeError):
    """意见哈希链不自洽（指针断裂或摘要不符）。"""


class ReportBuildError(RuntimeError):
    """报告装配失败（检查行数与输入不一致、必需段落缺失）。"""


# ---------------------------------------------------------------------------
# 2. 通用工具：类型收敛、文本归一、编号归一、哈希、舍入
# ---------------------------------------------------------------------------


def _as_str(value: Any) -> str:
    """把任意值收敛成字符串；None 收敛成空串（不用 "None" 顶替）。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _as_int(value: Any, default: int) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return int(value)
    if isinstance(value, str):
        try:
            return int(float(value.strip()))
        except (TypeError, ValueError):
            return default
    return default


def _as_float(value: Any, default: float) -> float:
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else default
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except (TypeError, ValueError):
            return default
        return number if math.isfinite(number) else default
    return default


def _as_bool(value: Any, *, default: bool = False) -> bool:
    """字符串 "false"/"0"/"否" 视为假，其余按真值处理。"""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("", "0", "false", "no", "n", "否"):
            return False
        if text in ("1", "true", "yes", "y", "是"):
            return True
        return default
    return bool(value)


def _as_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return {str(key): item for key, item in value.items()}
    return {}


def _as_sequence(value: Any) -> list[Any]:
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def _as_str_list(value: Any) -> list[str]:
    """把字符串或列表收敛成去空的字符串列表；其他类型收敛为空列表。"""
    if isinstance(value, str):
        return [item for item in (normalize_space(value),) if item]
    out: list[str] = []
    for item in _as_sequence(value):
        text = normalize_space(item)
        if text:
            out.append(text)
    return out


def normalize_space(text: Any) -> str:
    """折叠空白为单空格并去首尾空白；不改文字与标点。"""
    return WS_RE.sub(" ", _as_str(text)).strip()


def fold_width(text: Any) -> str:
    """全角转半角（NFKC），只用于匹配与计数，不改动输出正文。"""
    return unicodedata.normalize("NFKC", _as_str(text))


def normalize_key(text: Any) -> str:
    """归一枚举键：折叠全角、小写、空白转下划线。"""
    return normalize_space(fold_width(text)).lower().replace(" ", "_")


def canonical_id(raw: Any) -> str:
    """编号归一：``gap_1`` → ``GAP-01``，``RT-003`` → ``RT-03``。

    规则（与文档口径一致，可被 self_test 复现）：
    1. NFKC 折叠 + 去首尾空白 + 转大写；
    2. 空白、下划线、点、斜杠、反斜杠统一成 ``-``，连续 ``-`` 折叠；
    3. 形如 ``字母-数字`` 的编号，数字段补足两位（超过两位保持原样）。
    无数字段的编号只做第 1、2 步（如 ``AUTHOR-ORDER`` 保持原样）。
    """
    body = normalize_space(fold_width(_as_str(raw))).upper()
    if not body:
        return ""
    body = SEP_RE.sub("-", body)
    body = DASH_RE.sub("-", body).strip("-")
    match = ID_CORE_RE.match(body)
    if not match:
        return body
    letters, digits = match.group(1), match.group(2)
    number = int(digits)
    if number < 10 ** MIN_ID_DIGITS:
        return f"{letters}-{number:0{MIN_ID_DIGITS}d}"
    return f"{letters}-{number}"


def sha256_text(text: Any) -> str:
    return io.sha256_bytes(_as_str(text).encode(io.ENCODING))


def canonical_json(obj: Any) -> str:
    """规范 JSON 串：键排序、紧凑分隔，保证同对象同字节。"""
    return io.dumps_json(obj, pretty=False)


def sha256_obj(obj: Any) -> str:
    return io.sha256_bytes(canonical_json(obj).encode(io.ENCODING))


def unique_preserving_order(items: Iterable[str]) -> list[str]:
    """去重并保留首次出现顺序（编号清单按此呈现）。"""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        text = _as_str(item)
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def round_half_up(value: float, decimals: int) -> float:
    """按十进制四舍五入（避免二进制浮点 round 的 2.675→2.67 之类偏差）。"""
    if not math.isfinite(float(value)):
        raise ValueError(f"无法四舍五入非有限数：{value!r}")
    places = max(0, min(9, int(decimals)))
    quantum = Decimal(1).scaleb(-places)
    try:
        rounded = Decimal(repr(float(value))).quantize(
            quantum, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError(f"十进制量化失败：{value!r}（{exc}）") from exc
    return float(rounded)


def format_number(value: float | None, decimals: int = 4) -> str:
    """定长小数输出；None 输出空串（报告里表示"无值"，不用 0 顶替）。"""
    if value is None:
        return ""
    places = max(0, min(6, int(decimals)))
    return f"{round_half_up(float(value), places):.{places}f}"


def ratio_or_zero(numerator: float, denominator: float) -> float:
    """比例计算：分母为 0 时返回 0（调用方在报告里说明"无分母"）。"""
    if not denominator:
        return 0.0
    return round(float(numerator) / float(denominator), 6)


def _json_safe(value: Any) -> Any:
    """把 NaN/Inf 折成 None：产物必须能被 JSON 解析器读回。"""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def _relative_to_root(path: _Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def quote_span(text: Any, limit: int = 60) -> str:
    """切出可引用的短句（去首尾空白，超长截断并加省略号）。"""
    body = normalize_space(text)
    if not body:
        return ""
    if len(body) <= limit:
        return body
    return body[: max(1, int(limit))].rstrip() + "…"


def parse_iso(raw: Any) -> datetime | None:
    """解析 ISO-8601 时间；不可解析返回 None（由调用方记问题，不猜时间）。"""
    text = normalize_space(raw)
    if not text:
        return None
    candidate = text.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# 3. 算法内核（一）：字符级相似度、逆序数、置换、二分图匹配
# ---------------------------------------------------------------------------


def levenshtein(a: Any, b: Any) -> int:
    """编辑距离（插入/删除/替换各计 1），两行滚动数组实现。"""
    left = _as_str(a)
    right = _as_str(b)
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, ca in enumerate(left, 1):
        current = [i] + [0] * len(right)
        for j, cb in enumerate(right, 1):
            cost = 0 if ca == cb else 1
            current[j] = min(previous[j] + 1,
                             current[j - 1] + 1,
                             previous[j - 1] + cost)
        previous = current
    return previous[-1]


def lcs_length(a: Sequence[Any], b: Sequence[Any]) -> int:
    """最长公共子序列长度（滚动数组，只求长度）。"""
    if not a or not b:
        return 0
    previous = [0] * (len(b) + 1)
    for item in a:
        current = [0] * (len(b) + 1)
        for j, other in enumerate(b, 1):
            if item == other:
                current[j] = previous[j - 1] + 1
            elif previous[j] >= current[j - 1]:
                current[j] = previous[j]
            else:
                current[j] = current[j - 1]
        previous = current
    return previous[-1]


def char_lcs_similarity(a: Any, b: Any) -> float:
    """字符级相似度：``2*LCS/(len_a+len_b)``（Dice 形式的 LCS 比值）。"""
    left = normalize_space(fold_width(a))
    right = normalize_space(fold_width(b))
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    common = lcs_length(left, right)
    return round(2.0 * common / (len(left) + len(right)), 6)


def token_set(text: Any) -> set[str]:
    """词元集合：CJK 单字 + 拉丁小写词（用于覆盖率之外的相似度线索）。"""
    body = fold_width(text).lower()
    tokens = set(CJK_RE.findall(body))
    tokens.update(LATIN_WORD_RE.findall(body))
    return tokens


def jaccard_tokens(a: Any, b: Any) -> float:
    """词元 Jaccard 相似度；两侧都空视为 1，一侧为空视为 0。"""
    left = token_set(a)
    right = token_set(b)
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    union = left | right
    if not union:
        return 1.0
    return round(len(left & right) / len(union), 6)


def count_inversions(values: Sequence[int]) -> int:
    """逆序对计数（归并排序实现，O(n log n)），用于 Kendall tau 距离。"""
    if len(values) < 2:
        return 0

    def _sort(seq: list[int]) -> tuple[list[int], int]:
        if len(seq) <= 1:
            return list(seq), 0
        middle = len(seq) // 2
        left, left_count = _sort(seq[:middle])
        right, right_count = _sort(seq[middle:])
        merged: list[int] = []
        i = j = 0
        cross = 0
        while i < len(left) and j < len(right):
            if left[i] <= right[j]:
                merged.append(left[i])
                i += 1
            else:
                merged.append(right[j])
                j += 1
                cross += len(left) - i
        merged.extend(left[i:])
        merged.extend(right[j:])
        return merged, left_count + right_count + cross

    return _sort(list(values))[1]


def kendall_tau(left: Sequence[str], right: Sequence[str]) -> int:
    """两套顺序的 Kendall tau 逆序数：0 表示顺序完全一致。

    两侧必须是同一批编号的排列，否则抛 ``AuthorSchemaError``：
    分母不同的"顺序比较"没有意义，这里不做静默补齐。
    """
    left_ids = [canonical_id(item) for item in left]
    right_ids = [canonical_id(item) for item in right]
    if not left_ids and not right_ids:
        return 0
    if len(set(left_ids)) != len(left_ids) or len(set(right_ids)) != len(right_ids):
        raise AuthorSchemaError("顺序里存在重复编号，无法计算逆序数")
    if set(left_ids) != set(right_ids):
        raise AuthorSchemaError(
            f"两套顺序的编号集合不同：左 {sorted(set(left_ids) - set(right_ids))}，"
            f"右 {sorted(set(right_ids) - set(left_ids))}")
    rank = {key: index for index, key in enumerate(right_ids)}
    return count_inversions([rank[key] for key in left_ids])


def order_report(orders: Sequence[int]) -> dict[str, Any]:
    """顺序号体检：重复、跳号、越界，以及是否为 1..N 置换。"""
    values = [int(item) for item in orders]
    total = len(values)
    counts: dict[int, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    duplicates = sorted(value for value, count in counts.items() if count > 1)
    expected = set(range(1, total + 1))
    gaps = sorted(expected - set(values))
    extra = sorted(value for value in set(values) if value not in expected)
    return {
        "total": total,
        "values": values,
        "duplicates": duplicates,
        "gaps": gaps,
        "extra": extra,
        "permutation": bool(total) and not duplicates and not gaps and not extra,
    }


def bipartite_matching(left_keys: Sequence[str],
                       edges: Mapping[str, Sequence[str]],
                       ) -> dict[str, Any]:
    """二分图最大匹配（Kuhn 增广路），返回匹配大小与指派。

    用于判定"每条贡献是否至少能指派到一位署名人"：匹配大小等于左侧
    节点数时才说明不存在未归属的贡献。右端点按字母序尝试，保证同输入
    同结果（确定性），便于产物复算。
    """
    left = [canonical_id(item) for item in left_keys]
    match_right: dict[str, str] = {}

    def _augment(node: str, seen: set[str]) -> bool:
        for candidate in sorted(canonical_id(item)
                                for item in edges.get(node, [])):
            if candidate in seen:
                continue
            seen.add(candidate)
            owner = match_right.get(candidate)
            if owner is None or _augment(owner, seen):
                match_right[candidate] = node
                return True
        return False

    for node in left:
        _augment(node, set())
    assignment = {key: value for key, value in match_right.items()}
    matched_left = set(assignment.values())
    unmatched = [node for node in left if node not in matched_left]
    return {
        "left_total": len(left),
        "size": len(match_right),
        "assignment": assignment,
        "unmatched_left": unmatched,
        "complete": bool(left) and not unmatched,
    }


def set_coverage(checklist: Sequence[str],
                 covered: Sequence[str]) -> dict[str, Any]:
    """清单覆盖计算：``missing = 清单 − 覆盖``，``extra = 覆盖 − 清单``。

    保留清单原顺序，便于报告逐条列出；比值按清单基数计算。
    """
    order = unique_preserving_order(canonical_id(item) for item in checklist)
    covered_set = {canonical_id(item) for item in covered if canonical_id(item)}
    hit = [item for item in order if item in covered_set]
    missing = [item for item in order if item not in covered_set]
    extra = [item for item in sorted(covered_set) if item not in set(order)]
    return {
        "total": len(order),
        "hit": hit,
        "missing": missing,
        "extra": extra,
        "ratio": ratio_or_zero(len(hit), len(order)),
        "complete": bool(order) and not missing,
    }


# ---------------------------------------------------------------------------
# 4. 数据模型（一）：锚点、证据、贡献、局限、红队项
# ---------------------------------------------------------------------------


@dataclass
class GapAnchor:
    """一条已登记的 gap 或假设：贡献声明的对应目标。"""

    anchor_id: str
    anchor_kind: str
    statement: str
    source_step: int = 0
    status: str = ""
    parent_gaps: list[str] = field(default_factory=list)

    def kind_label(self) -> str:
        return ANCHOR_LABELS.get(self.anchor_kind, self.anchor_kind)

    def to_dict(self) -> dict[str, Any]:
        return {
            "anchor_id": self.anchor_id,
            "anchor_kind": self.anchor_kind,
            "anchor_kind_label": self.kind_label(),
            "statement": self.statement,
            "source_step": int(self.source_step),
            "status": self.status,
            "parent_gaps": list(self.parent_gaps),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "GapAnchor":
        data = _as_mapping(payload)
        raw_id = data.get("anchor_id") or data.get("gap_id") \
            or data.get("hypothesis_id") or data.get("id")
        anchor_id = canonical_id(raw_id)
        if not anchor_id:
            raise AnchorSchemaError("锚点缺少编号（gap_id / hypothesis_id）")
        hint = "hypothesis" if "hypothesis_id" in data else "gap"
        raw_kind = data.get("anchor_kind") or data.get("kind") or hint
        anchor_kind = ANCHOR_ALIASES.get(normalize_key(raw_kind))
        if not anchor_kind:
            raise AnchorSchemaError(
                f"锚点 {anchor_id} 的类型未知：{raw_kind!r}；"
                f"允许 {list(ANCHOR_KINDS)} 及其别名")
        statement = normalize_space(data.get("statement"))
        if not statement:
            raise AnchorSchemaError(f"锚点 {anchor_id} 缺少 statement")
        return cls(
            anchor_id=anchor_id,
            anchor_kind=anchor_kind,
            statement=statement,
            source_step=_as_int(data.get("source_step"), 0),
            status=normalize_key(data.get("status")),
            parent_gaps=[canonical_id(item)
                         for item in _as_str_list(data.get("parent_gaps"))
                         if canonical_id(item)],
        )


@dataclass
class EvidenceRef:
    """一条证据登记：贡献声明只能引用这里存在的编号。"""

    evidence_id: str
    kind: str
    locator: str
    source_step: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "kind": self.kind,
            "locator": self.locator,
            "source_step": int(self.source_step),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvidenceRef":
        data = _as_mapping(payload)
        evidence_id = canonical_id(data.get("evidence_id") or data.get("id"))
        if not evidence_id:
            raise AnchorSchemaError("证据缺少 evidence_id")
        return cls(
            evidence_id=evidence_id,
            kind=normalize_key(data.get("kind")) or "unspecified",
            locator=normalize_space(data.get("locator")),
            source_step=_as_int(data.get("source_step"), 0),
        )


@dataclass
class Contribution:
    """一条贡献声明：正文、类型、回指的 gap/假设、证据与声明作者。"""

    contribution_id: str
    statement: str
    kind: str
    anchor_ids: list[str]
    evidence_ids: list[str]
    section: str
    strength: int
    owner_ids: list[str]

    def kind_label(self) -> str:
        return CONTRIB_KIND_LABELS.get(self.kind, self.kind)

    def to_dict(self) -> dict[str, Any]:
        return {
            "contribution_id": self.contribution_id,
            "statement": self.statement,
            "kind": self.kind,
            "kind_label": self.kind_label(),
            "anchor_ids": list(self.anchor_ids),
            "evidence_ids": list(self.evidence_ids),
            "section": self.section,
            "strength": int(self.strength),
            "owner_ids": list(self.owner_ids),
            "statement_chars": len(self.statement),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Contribution":
        data = _as_mapping(payload)
        contribution_id = canonical_id(
            data.get("contribution_id") or data.get("claim_id") or data.get("id"))
        if not contribution_id:
            raise ContributionSchemaError("贡献声明缺少 contribution_id")
        statement = normalize_space(data.get("statement") or data.get("text"))
        if not statement:
            raise ContributionSchemaError(
                f"贡献 {contribution_id} 缺少 statement，无法核对表述")
        raw_kind = normalize_key(data.get("kind") or data.get("type"))
        if raw_kind not in CONTRIB_KINDS:
            raise ContributionSchemaError(
                f"贡献 {contribution_id} 的类型未知：{raw_kind!r}；"
                f"允许 {list(CONTRIB_KINDS)}")
        anchor_ids = unique_preserving_order(
            canonical_id(item) for item in _as_str_list(
                data.get("anchor_ids") or data.get("anchors")))
        strength = _as_int(data.get("strength"), 0)
        if strength < 0:
            raise ContributionSchemaError(
                f"贡献 {contribution_id} 的 strength 不得为负")
        return cls(
            contribution_id=contribution_id,
            statement=statement,
            kind=raw_kind,
            anchor_ids=anchor_ids,
            evidence_ids=unique_preserving_order(
                canonical_id(item) for item in _as_str_list(
                    data.get("evidence_ids") or data.get("evidence"))),
            section=normalize_key(data.get("section")),
            strength=strength,
            owner_ids=unique_preserving_order(
                canonical_id(item) for item in _as_str_list(
                    data.get("author_ids") or data.get("owner_ids"))),
        )


@dataclass
class Limitation:
    """一条局限性条目：正文、它覆盖的红队编号、所在章节与缓解措施。"""

    limitation_id: str
    statement: str
    red_team_ids: list[str]
    section: str
    severity: str
    mitigation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "limitation_id": self.limitation_id,
            "statement": self.statement,
            "red_team_ids": list(self.red_team_ids),
            "section": self.section,
            "severity": self.severity,
            "mitigation": self.mitigation,
            "statement_chars": len(self.statement),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Limitation":
        data = _as_mapping(payload)
        limitation_id = canonical_id(
            data.get("limitation_id") or data.get("id"))
        if not limitation_id:
            raise LimitationSchemaError("局限条目缺少 limitation_id")
        statement = normalize_space(data.get("statement") or data.get("text"))
        if not statement:
            raise LimitationSchemaError(
                f"局限 {limitation_id} 缺少 statement")
        return cls(
            limitation_id=limitation_id,
            statement=statement,
            red_team_ids=unique_preserving_order(
                canonical_id(item) for item in _as_str_list(
                    data.get("red_team_ids") or data.get("covers"))),
            section=normalize_key(data.get("section")) or "limitations",
            severity=normalize_key(data.get("severity")) or "unspecified",
            mitigation=normalize_space(data.get("mitigation")),
        )


@dataclass
class RedTeamIssue:
    """红队清单中的一条问题：本步的覆盖分母，来自 078。"""

    issue_id: str
    severity: str
    section: str
    quote: str
    directive: str
    status: str = "open"

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "severity": self.severity,
            "section": self.section,
            "quote": self.quote,
            "directive": self.directive,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RedTeamIssue":
        data = _as_mapping(payload)
        issue_id = canonical_id(data.get("issue_id") or data.get("id"))
        if not issue_id:
            raise ReviewSchemaError("红队条目缺少 issue_id")
        return cls(
            issue_id=issue_id,
            severity=normalize_key(data.get("severity")) or "unspecified",
            section=normalize_space(data.get("section")),
            quote=normalize_space(data.get("quote")),
            directive=normalize_space(data.get("directive")),
            status=normalize_key(data.get("status")) or "open",
        )


# ---------------------------------------------------------------------------
# 5. 数据模型（二）：作者、署名、终审意见、策略
# ---------------------------------------------------------------------------


@dataclass
class Author:
    """一位作者：顺序、角色、认领的贡献与签署状态。"""

    author_id: str
    name: str
    order: int
    role: str
    affiliation: str
    corresponding: bool
    claimed_contribution_ids: list[str]
    signed: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "author_id": self.author_id,
            "name": self.name,
            "order": int(self.order),
            "role": self.role,
            "affiliation": self.affiliation,
            "corresponding": bool(self.corresponding),
            "claimed_contribution_ids": list(self.claimed_contribution_ids),
            "signed": bool(self.signed),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Author":
        data = _as_mapping(payload)
        author_id = canonical_id(data.get("author_id") or data.get("id"))
        if not author_id:
            raise AuthorSchemaError("作者缺少 author_id")
        name = normalize_space(data.get("name"))
        if not name:
            raise AuthorSchemaError(f"作者 {author_id} 缺少姓名")
        order = _as_int(data.get("order"), 0)
        if order <= 0:
            raise AuthorSchemaError(
                f"作者 {author_id} 的 order 必须是正整数，收到 {data.get('order')!r}")
        return cls(
            author_id=author_id,
            name=name,
            order=order,
            role=normalize_key(data.get("role")) or "co_author",
            affiliation=normalize_space(data.get("affiliation")),
            corresponding=_as_bool(data.get("corresponding")),
            claimed_contribution_ids=unique_preserving_order(
                canonical_id(item) for item in _as_str_list(
                    data.get("claimed_contribution_ids")
                    or data.get("contributions"))),
            signed=_as_bool(data.get("signed")),
        )


@dataclass
class SignatureRecord:
    """署名顺序确认记录：由导师/通讯作者录入，程序只核对字段与顺序。"""

    signature_id: str
    confirmed_by: str
    confirmed_at: str
    order: list[str]
    statement: str
    covers_all_authors: bool
    dissenting_authors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "signature_id": self.signature_id,
            "confirmed_by": self.confirmed_by,
            "confirmed_at": self.confirmed_at,
            "order": list(self.order),
            "statement": self.statement,
            "covers_all_authors": bool(self.covers_all_authors),
            "dissenting_authors": list(self.dissenting_authors),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SignatureRecord":
        data = _as_mapping(payload)
        signature_id = canonical_id(data.get("signature_id")) \
            or SIGNATURE_FALLBACK_ID
        confirmed_by = normalize_space(data.get("confirmed_by"))
        if not confirmed_by:
            raise AuthorSchemaError("署名记录缺少 confirmed_by（确认人）")
        confirmed_at = normalize_space(data.get("confirmed_at"))
        if parse_iso(confirmed_at) is None:
            raise AuthorSchemaError(
                f"署名记录的 confirmed_at 不可解析：{confirmed_at!r}")
        return cls(
            signature_id=signature_id,
            confirmed_by=confirmed_by,
            confirmed_at=confirmed_at,
            order=[canonical_id(item)
                   for item in _as_str_list(data.get("order"))],
            statement=normalize_space(data.get("statement")),
            covers_all_authors=_as_bool(data.get("covers_all_authors")),
            dissenting_authors=[canonical_id(item)
                                for item in _as_str_list(
                                    data.get("dissenting_authors"))],
        )


@dataclass
class SupervisorDecision:
    """一条导师终审意见：目标、结论、理由、时间戳，以及哈希链指针。"""

    decision_id: str
    target_type: str
    target_id: str
    decision: str
    rationale: str
    issued_at: str
    supervisor: str
    prev_hash: str = ""
    record_hash: str = ""

    def state_label(self) -> str:
        return DEC_LABELS.get(self.decision, self.decision)

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "decision": self.decision,
            "state_label": self.state_label(),
            "rationale": self.rationale,
            "rationale_chars": len(self.rationale),
            "issued_at": self.issued_at,
            "supervisor": self.supervisor,
            "prev_hash": self.prev_hash,
            "record_hash": self.record_hash,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SupervisorDecision":
        data = _as_mapping(payload)
        decision_id = canonical_id(data.get("decision_id") or data.get("id"))
        if not decision_id:
            raise DecisionSchemaError("终审意见缺少 decision_id")
        target_type = normalize_key(data.get("target_type"))
        if target_type not in TARGET_TYPES:
            raise DecisionSchemaError(
                f"意见 {decision_id} 的目标类型未知：{data.get('target_type')!r}；"
                f"允许 {list(TARGET_TYPES)}")
        target_id = canonical_id(data.get("target_id"))
        if not target_id:
            raise DecisionSchemaError(f"意见 {decision_id} 缺少 target_id")
        decision = DEC_ALIASES.get(normalize_key(data.get("decision")))
        if not decision:
            raise DecisionSchemaError(
                f"意见 {decision_id} 的结论未知：{data.get('decision')!r}；"
                f"允许通过/需修改/驳回/待定及其英文写法")
        issued_at = normalize_space(data.get("issued_at"))
        if parse_iso(issued_at) is None:
            raise DecisionSchemaError(
                f"意见 {decision_id} 的 issued_at 不可解析：{issued_at!r}")
        supervisor = normalize_space(data.get("supervisor"))
        if not supervisor:
            raise DecisionSchemaError(f"意见 {decision_id} 缺少 supervisor")
        return cls(
            decision_id=decision_id,
            target_type=target_type,
            target_id=target_id,
            decision=decision,
            rationale=normalize_space(data.get("rationale")),
            issued_at=issued_at,
            supervisor=supervisor,
            prev_hash=_as_str(data.get("prev_hash")),
            record_hash=_as_str(data.get("record_hash")),
        )


@dataclass
class ReviewPolicy:
    """终审核对策略：方法学参数，可被输入/配置覆盖；不得自相矛盾。"""

    min_rationale_chars: int = 12
    min_report_chars: int = 3000
    min_statement_chars: int = 10
    duplicate_similarity_threshold: float = DEFAULT_DUP_THRESHOLD
    require_red_team_coverage: bool = True
    require_signature: bool = True
    require_all_targets_decided: bool = True

    def validate(self) -> None:
        for name, value in (("min_rationale_chars", self.min_rationale_chars),
                            ("min_report_chars", self.min_report_chars),
                            ("min_statement_chars", self.min_statement_chars)):
            if int(value) < 6:
                raise PolicyError(f"{name} 不得小于 6（过短无法构成证据）")
        threshold = float(self.duplicate_similarity_threshold)
        if not math.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
            raise PolicyError(
                "duplicate_similarity_threshold 必须落在 [0,1]")

    def to_dict(self) -> dict[str, Any]:
        return {
            "min_rationale_chars": int(self.min_rationale_chars),
            "min_report_chars": int(self.min_report_chars),
            "min_statement_chars": int(self.min_statement_chars),
            "duplicate_similarity_threshold": round(
                float(self.duplicate_similarity_threshold), 6),
            "require_red_team_coverage": bool(self.require_red_team_coverage),
            "require_signature": bool(self.require_signature),
            "require_all_targets_decided": bool(
                self.require_all_targets_decided),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any] | None) -> "ReviewPolicy":
        data = _as_mapping(payload)
        defaults = cls()
        policy = cls(
            min_rationale_chars=_as_int(
                data.get("min_rationale_chars"),
                defaults.min_rationale_chars),
            min_report_chars=_as_int(
                data.get("min_report_chars"), defaults.min_report_chars),
            min_statement_chars=_as_int(
                data.get("min_statement_chars"),
                defaults.min_statement_chars),
            duplicate_similarity_threshold=_as_float(
                data.get("duplicate_similarity_threshold"),
                defaults.duplicate_similarity_threshold),
            require_red_team_coverage=_as_bool(
                data.get("require_red_team_coverage"),
                default=defaults.require_red_team_coverage),
            require_signature=_as_bool(
                data.get("require_signature"),
                default=defaults.require_signature),
            require_all_targets_decided=_as_bool(
                data.get("require_all_targets_decided"),
                default=defaults.require_all_targets_decided),
        )
        policy.validate()
        return policy


# ---------------------------------------------------------------------------
# 6. 数据模型（三）：检查行、待办、上游快照
# ---------------------------------------------------------------------------


@dataclass
class ContributionCheck:
    """一条贡献声明的对应关系检查结果。"""

    contribution_id: str
    statement: str
    kind: str
    anchor_ids: list[str]
    resolved_anchor_ids: list[str]
    unresolved_anchor_ids: list[str]
    anchor_kinds: list[str]
    evidence_ids: list[str]
    unresolved_evidence_ids: list[str]
    status: str
    owner_ids: list[str]
    declared_owner_ids: list[str]
    ownership_conflicts: list[str]
    claim_ok: bool
    link_ok: bool
    note: str = ""

    def status_label(self) -> str:
        return CONTRIB_LABELS.get(self.status, self.status)

    def to_dict(self) -> dict[str, Any]:
        return {
            "contribution_id": self.contribution_id,
            "statement": self.statement,
            "kind": self.kind,
            "anchor_ids": list(self.anchor_ids),
            "resolved_anchor_ids": list(self.resolved_anchor_ids),
            "unresolved_anchor_ids": list(self.unresolved_anchor_ids),
            "anchor_kinds": list(self.anchor_kinds),
            "evidence_ids": list(self.evidence_ids),
            "unresolved_evidence_ids": list(self.unresolved_evidence_ids),
            "status": self.status,
            "status_label": self.status_label(),
            "owner_ids": list(self.owner_ids),
            "declared_owner_ids": list(self.declared_owner_ids),
            "ownership_conflicts": list(self.ownership_conflicts),
            "claim_ok": bool(self.claim_ok),
            "link_ok": bool(self.link_ok),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ContributionCheck":
        data = _as_mapping(payload)
        return cls(
            contribution_id=canonical_id(data.get("contribution_id")),
            statement=_as_str(data.get("statement")),
            kind=_as_str(data.get("kind")),
            anchor_ids=[canonical_id(item)
                        for item in _as_str_list(data.get("anchor_ids"))],
            resolved_anchor_ids=[canonical_id(item) for item in
                                 _as_str_list(data.get("resolved_anchor_ids"))],
            unresolved_anchor_ids=[canonical_id(item) for item in
                                   _as_str_list(data.get("unresolved_anchor_ids"))],
            anchor_kinds=_as_str_list(data.get("anchor_kinds")),
            evidence_ids=[canonical_id(item)
                          for item in _as_str_list(data.get("evidence_ids"))],
            unresolved_evidence_ids=[canonical_id(item) for item in
                                     _as_str_list(
                                         data.get("unresolved_evidence_ids"))],
            status=_as_str(data.get("status")),
            owner_ids=[canonical_id(item)
                       for item in _as_str_list(data.get("owner_ids"))],
            declared_owner_ids=[canonical_id(item) for item in
                                _as_str_list(data.get("declared_owner_ids"))],
            ownership_conflicts=_as_str_list(data.get("ownership_conflicts")),
            claim_ok=_as_bool(data.get("claim_ok")),
            link_ok=_as_bool(data.get("link_ok")),
            note=_as_str(data.get("note")),
        )


@dataclass
class LimitationCheck:
    """一条局限条目的覆盖检查结果。"""

    limitation_id: str
    statement: str
    red_team_ids: list[str]
    valid_ids: list[str]
    unknown_ids: list[str]
    status: str
    section: str
    severity: str
    mitigation: str

    def status_label(self) -> str:
        return LIMIT_LABELS.get(self.status, self.status)

    def to_dict(self) -> dict[str, Any]:
        return {
            "limitation_id": self.limitation_id,
            "statement": self.statement,
            "red_team_ids": list(self.red_team_ids),
            "valid_ids": list(self.valid_ids),
            "unknown_ids": list(self.unknown_ids),
            "status": self.status,
            "status_label": self.status_label(),
            "section": self.section,
            "severity": self.severity,
            "mitigation": self.mitigation,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LimitationCheck":
        data = _as_mapping(payload)
        return cls(
            limitation_id=canonical_id(data.get("limitation_id")),
            statement=_as_str(data.get("statement")),
            red_team_ids=[canonical_id(item)
                          for item in _as_str_list(data.get("red_team_ids"))],
            valid_ids=[canonical_id(item)
                       for item in _as_str_list(data.get("valid_ids"))],
            unknown_ids=[canonical_id(item)
                         for item in _as_str_list(data.get("unknown_ids"))],
            status=_as_str(data.get("status")),
            section=_as_str(data.get("section")),
            severity=_as_str(data.get("severity")),
            mitigation=_as_str(data.get("mitigation")),
        )


@dataclass
class RedTeamCoverage:
    """红队清单一条问题的覆盖结果（含人工排查用的建议匹配）。"""

    issue_id: str
    severity: str
    section: str
    directive: str
    covered_by: list[str]
    status: str
    suggestion_id: str = ""
    suggestion_score: float = 0.0

    def status_label(self) -> str:
        return RT_LABELS.get(self.status, self.status)

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "severity": self.severity,
            "section": self.section,
            "directive": self.directive,
            "covered_by": list(self.covered_by),
            "status": self.status,
            "status_label": self.status_label(),
            "suggestion_id": self.suggestion_id,
            "suggestion_score": round(float(self.suggestion_score), 6),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RedTeamCoverage":
        data = _as_mapping(payload)
        return cls(
            issue_id=canonical_id(data.get("issue_id")),
            severity=_as_str(data.get("severity")),
            section=_as_str(data.get("section")),
            directive=_as_str(data.get("directive")),
            covered_by=[canonical_id(item)
                        for item in _as_str_list(data.get("covered_by"))],
            status=_as_str(data.get("status")),
            suggestion_id=canonical_id(data.get("suggestion_id")),
            suggestion_score=_as_float(data.get("suggestion_score"), 0.0),
        )


@dataclass
class AuthorCheck:
    """一位作者的顺序、认领与签署检查结果。"""

    author_id: str
    name: str
    order: int
    role: str
    corresponding: bool
    claimed: list[str]
    unknown_claims: list[str]
    declared_only: list[str]
    shared: list[str]
    signed: bool
    codes: list[str]
    ok: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "author_id": self.author_id,
            "name": self.name,
            "order": int(self.order),
            "role": self.role,
            "corresponding": bool(self.corresponding),
            "claimed": list(self.claimed),
            "unknown_claims": list(self.unknown_claims),
            "declared_only": list(self.declared_only),
            "shared": list(self.shared),
            "signed": bool(self.signed),
            "codes": list(self.codes),
            "code_labels": [AUTH_CODE_LABELS.get(code, code)
                            for code in self.codes],
            "ok": bool(self.ok),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AuthorCheck":
        data = _as_mapping(payload)
        return cls(
            author_id=canonical_id(data.get("author_id")),
            name=_as_str(data.get("name")),
            order=_as_int(data.get("order"), 0),
            role=_as_str(data.get("role")),
            corresponding=_as_bool(data.get("corresponding")),
            claimed=[canonical_id(item)
                     for item in _as_str_list(data.get("claimed"))],
            unknown_claims=[canonical_id(item) for item in
                            _as_str_list(data.get("unknown_claims"))],
            declared_only=[canonical_id(item)
                           for item in _as_str_list(data.get("declared_only"))],
            shared=[canonical_id(item)
                    for item in _as_str_list(data.get("shared"))],
            signed=_as_bool(data.get("signed")),
            codes=_as_str_list(data.get("codes")),
            ok=_as_bool(data.get("ok")),
        )


@dataclass
class FollowupItem:
    """一条待办：来源、目标、原因、要求动作、是否阻塞终审。"""

    followup_id: str
    category: str
    source: str
    target_type: str
    target_id: str
    reason: str
    required_action: str
    blocking: bool
    owner: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "followup_id": self.followup_id,
            "category": self.category,
            "category_label": CATEGORY_LABELS.get(self.category, self.category),
            "source": self.source,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "reason": self.reason,
            "required_action": self.required_action,
            "blocking": bool(self.blocking),
            "owner": self.owner,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FollowupItem":
        data = _as_mapping(payload)
        return cls(
            followup_id=canonical_id(data.get("followup_id")),
            category=_as_str(data.get("category")),
            source=_as_str(data.get("source")),
            target_type=_as_str(data.get("target_type")),
            target_id=canonical_id(data.get("target_id")),
            reason=_as_str(data.get("reason")),
            required_action=_as_str(data.get("required_action")),
            blocking=_as_bool(data.get("blocking")),
            owner=_as_str(data.get("owner")),
        )


@dataclass
class UpstreamSnapshot:
    """一个上游步骤的可用性与摘要（不可用时必须写原因）。"""

    step: int
    label: str
    artifact: str
    available: bool
    path: str
    sha256: str
    parsed: int
    detail: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": int(self.step),
            "label": self.label,
            "artifact": self.artifact,
            "available": bool(self.available),
            "path": self.path,
            "sha256": self.sha256,
            "parsed": int(self.parsed),
            "detail": self.detail,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "UpstreamSnapshot":
        data = _as_mapping(payload)
        return cls(
            step=_as_int(data.get("step"), 0),
            label=_as_str(data.get("label")),
            artifact=_as_str(data.get("artifact")),
            available=_as_bool(data.get("available")),
            path=_as_str(data.get("path")),
            sha256=_as_str(data.get("sha256")),
            parsed=_as_int(data.get("parsed"), 0),
            detail=_as_str(data.get("detail")),
            reason=_as_str(data.get("reason")),
        )


# ---------------------------------------------------------------------------
# 7. 输入解析：严格校验，缺字段即报错，不做静默兜底
# ---------------------------------------------------------------------------


class ParsedReview:
    """一次装载的完整终审材料；构造后即为只读语义。"""

    def __init__(self, *, meta: dict[str, Any], policy: ReviewPolicy,
                 anchors: list[GapAnchor], evidence: list[EvidenceRef],
                 contributions: list[Contribution],
                 limitations: list[Limitation],
                 red_team: list[RedTeamIssue], authors: list[Author],
                 signature: SignatureRecord | None,
                 decisions: list[SupervisorDecision],
                 synthetic: bool, notice: str) -> None:
        self.meta = meta
        self.policy = policy
        self.anchors = anchors
        self.evidence = evidence
        self.contributions = contributions
        self.limitations = limitations
        self.red_team = red_team
        self.authors = authors
        self.signature = signature
        self.decisions = decisions
        self.synthetic = synthetic
        self.notice = notice

    def anchor_map(self) -> dict[str, GapAnchor]:
        return {item.anchor_id: item for item in self.anchors}

    def evidence_map(self) -> dict[str, EvidenceRef]:
        return {item.evidence_id: item for item in self.evidence}

    def contribution_map(self) -> dict[str, Contribution]:
        return {item.contribution_id: item for item in self.contributions}

    def limitation_map(self) -> dict[str, Limitation]:
        return {item.limitation_id: item for item in self.limitations}

    def red_team_map(self) -> dict[str, RedTeamIssue]:
        return {item.issue_id: item for item in self.red_team}

    def author_map(self) -> dict[str, Author]:
        return {item.author_id: item for item in self.authors}

    def ordered_authors(self) -> list[Author]:
        return sorted(self.authors, key=lambda item: (item.order, item.author_id))

    def supervisor(self) -> str:
        return normalize_space(self.meta.get("supervisor"))

    def signature_id(self) -> str:
        return self.signature.signature_id if self.signature \
            else SIGNATURE_FALLBACK_ID


def _require_list(payload: Mapping[str, Any], key: str, *,
                  where: str) -> list[Any]:
    rows = _as_sequence(payload.get(key))
    if not rows:
        raise ReviewSchemaError(
            f"{where} 缺少 {key} 列表；本步靠对应关系判定，拒绝空跑")
    return rows


def _check_unique_ids(items: Sequence[Any], attr: str, *,
                      where: str) -> None:
    ids = [getattr(item, attr) for item in items]
    duplicates = sorted({value for value in ids if ids.count(value) > 1})
    if duplicates:
        raise ReviewSchemaError(f"{where} 编号重复：{duplicates}")


def parse_anchors(payload: Mapping[str, Any]) -> list[GapAnchor]:
    """把 gap 表与假设表合并成统一锚点表（类型由来源表决定）。"""
    anchors: list[GapAnchor] = []
    gap_rows = _as_sequence(payload.get("gap_table"))
    hypothesis_rows = _as_sequence(payload.get("hypothesis_table"))
    if not gap_rows and not hypothesis_rows:
        raise ReviewSchemaError(
            "输入缺少 gap_table 与 hypothesis_table：贡献声明没有可回指的对象")
    for index, row in enumerate(gap_rows, 1):
        data = dict(_as_mapping(row))
        data.setdefault("anchor_kind", ANCHOR_GAP)
        try:
            anchors.append(GapAnchor.from_dict(data))
        except AnchorSchemaError as exc:
            raise AnchorSchemaError(f"gap 表第 {index} 行非法：{exc}") from exc
    for index, row in enumerate(hypothesis_rows, 1):
        data = dict(_as_mapping(row))
        data.setdefault("anchor_kind", ANCHOR_HYPOTHESIS)
        try:
            anchors.append(GapAnchor.from_dict(data))
        except AnchorSchemaError as exc:
            raise AnchorSchemaError(
                f"假设表第 {index} 行非法：{exc}") from exc
    _check_unique_ids(anchors, "anchor_id", where="锚点表")
    return anchors


def parse_contributions(payload: Mapping[str, Any]) -> list[Contribution]:
    rows = _require_list(payload, "contributions", where="输入")
    contributions: list[Contribution] = []
    for index, row in enumerate(rows, 1):
        try:
            contributions.append(Contribution.from_dict(row))
        except ContributionSchemaError as exc:
            raise ContributionSchemaError(
                f"第 {index} 条贡献非法：{exc}") from exc
    _check_unique_ids(contributions, "contribution_id", where="贡献声明")
    return contributions


def parse_limitations(payload: Mapping[str, Any]) -> list[Limitation]:
    rows = _require_list(payload, "limitations", where="输入")
    limitations: list[Limitation] = []
    for index, row in enumerate(rows, 1):
        try:
            limitations.append(Limitation.from_dict(row))
        except LimitationSchemaError as exc:
            raise LimitationSchemaError(
                f"第 {index} 条局限非法：{exc}") from exc
    _check_unique_ids(limitations, "limitation_id", where="局限章节")
    return limitations


def parse_red_team(payload: Mapping[str, Any]) -> list[RedTeamIssue]:
    rows = _require_list(payload, "red_team_issues", where="输入")
    issues = [RedTeamIssue.from_dict(row) for row in rows]
    _check_unique_ids(issues, "issue_id", where="红队清单")
    return issues


def parse_authors(payload: Mapping[str, Any]) -> list[Author]:
    rows = _require_list(payload, "authors", where="输入")
    authors = [Author.from_dict(row) for row in rows]
    _check_unique_ids(authors, "author_id", where="作者表")
    return authors


def parse_signature(payload: Mapping[str, Any]) -> SignatureRecord | None:
    """署名记录可以为空（真实场景可能尚未回收签署回执），但给了就必须合法。"""
    raw = payload.get("signature")
    if not _as_mapping(raw):
        return None
    return SignatureRecord.from_dict(raw)


def parse_decisions(payload: Mapping[str, Any]) -> list[SupervisorDecision]:
    """终审意见列表；顺序即哈希链顺序，必须至少一条。"""
    rows = _require_list(payload, "supervisor_decisions", where="输入")
    decisions: list[SupervisorDecision] = []
    for index, row in enumerate(rows, 1):
        try:
            decisions.append(SupervisorDecision.from_dict(row))
        except DecisionSchemaError as exc:
            raise DecisionSchemaError(
                f"第 {index} 条终审意见非法：{exc}") from exc
    _check_unique_ids(decisions, "decision_id", where="终审意见")
    return decisions


def parse_evidence(payload: Mapping[str, Any]) -> list[EvidenceRef]:
    rows = _as_sequence(payload.get("evidence_table"))
    evidence = [EvidenceRef.from_dict(row) for row in rows]
    _check_unique_ids(evidence, "evidence_id", where="证据表")
    return evidence


def parse_input(payload: Any, *,
                config: Mapping[str, Any] | None = None) -> ParsedReview:
    """总入口：合成声明校验 + 各部件解析 + 策略合成。"""
    data = _as_mapping(payload)
    if not data:
        raise ReviewSchemaError(
            f"输入 {INPUT_NAME}.json 为空对象：拒绝用空数据推进终审")
    synthetic = _as_bool(data.get("synthetic"))
    notice = normalize_space(data.get("notice"))
    if synthetic and SELFTEST_NOTICE not in notice:
        raise ReviewSchemaError(
            "合成材料必须带 SYNTHETIC 声明，否则不得作为自检证据使用")
    policy_payload = dict(_as_mapping(data.get("policy")))
    for key, value in _as_mapping(config).items():
        policy_payload.setdefault(key, value)
    policy = ReviewPolicy.from_dict(policy_payload)
    meta = dict(_as_mapping(data.get("review_meta")))
    meta["supervisor"] = normalize_space(meta.get("supervisor"))
    if not meta["supervisor"]:
        raise ReviewSchemaError(
            "review_meta 缺少 supervisor：没有终审人，本步无法登记意见")
    anchors = parse_anchors(data)
    evidence = parse_evidence(data)
    contributions = parse_contributions(data)
    limitations = parse_limitations(data)
    red_team = parse_red_team(data)
    authors = parse_authors(data)
    signature = parse_signature(data)
    decisions = parse_decisions(data)
    parsed = ParsedReview(
        meta=meta,
        policy=policy,
        anchors=anchors,
        evidence=evidence,
        contributions=contributions,
        limitations=limitations,
        red_team=red_team,
        authors=authors,
        signature=signature,
        decisions=decisions,
        synthetic=synthetic,
        notice=notice,
    )
    _assert_parsed(parsed)
    return parsed


def _assert_parsed(parsed: ParsedReview) -> None:
    """解析后的跨表一致性：署名顺序里的作者必须在作者表登记。"""
    known_authors = set(parsed.author_map())
    if parsed.signature is not None:
        unknown = [item for item in parsed.signature.order
                   if item not in known_authors]
        if unknown:
            raise AuthorSchemaError(
                f"署名顺序引用了未登记作者：{unknown}")
    for contribution in parsed.contributions:
        unknown_owners = [item for item in contribution.owner_ids
                          if item not in known_authors]
        if unknown_owners:
            raise ContributionSchemaError(
                f"贡献 {contribution.contribution_id} 的声明作者未登记："
                f"{unknown_owners}")
    for author in parsed.authors:
        if not author.claimed_contribution_ids:
            continue
        unknown = [item for item in author.claimed_contribution_ids
                   if item not in parsed.contribution_map()]
        if unknown:
            raise AuthorSchemaError(
                f"作者 {author.author_id} 认领了未登记贡献：{unknown}")
    if not any(author.corresponding for author in parsed.authors):
        raise AuthorSchemaError(
            "作者表没有任何 corresponding=True 的通讯作者，署名无法确认")


# ---------------------------------------------------------------------------
# 8. 核心检查（一）：贡献声明 ↔ gap/假设
# ---------------------------------------------------------------------------


def claim_index(authors: Sequence[Author]) -> dict[str, list[str]]:
    """把作者表的认领清单反转成 贡献 → 作者 列表。"""
    index: dict[str, list[str]] = {}
    for author in authors:
        for contribution_id in author.claimed_contribution_ids:
            index.setdefault(contribution_id, []).append(author.author_id)
    return {key: unique_preserving_order(value)
            for key, value in index.items()}


def check_contribution(contribution: Contribution,
                       anchors: Mapping[str, GapAnchor],
                       evidence: Mapping[str, EvidenceRef],
                       claims: Mapping[str, Sequence[str]],
                       author_ids: Sequence[str],
                       ) -> ContributionCheck:
    """单条贡献的对应关系与归属核对。"""
    resolved = [item for item in contribution.anchor_ids if item in anchors]
    unresolved = [item for item in contribution.anchor_ids
                  if item not in anchors]
    kinds = unique_preserving_order(
        anchors[item].anchor_kind for item in resolved)
    evidence_missing = [item for item in contribution.evidence_ids
                        if item not in evidence]
    owners = unique_preserving_order(claims.get(contribution.contribution_id,
                                                []))
    declared = unique_preserving_order(contribution.owner_ids)
    conflicts: list[str] = []
    for owner in owners:
        if declared and owner not in declared:
            conflicts.append(f"作者 {owner} 认领但未在贡献声明中署名")
        if owner not in author_ids:
            conflicts.append(f"作者 {owner} 未在作者表登记")
    for owner in declared:
        if owner not in owners:
            conflicts.append(f"贡献声明署名的 {owner} 未认领该贡献")
    if not declared and not owners:
        conflicts.append("贡献没有任何署名人（声明与认领均为空）")
    if not contribution.anchor_ids:
        status = CONTRIB_NO_ANCHOR
    elif unresolved and resolved:
        status = CONTRIB_PARTIAL
    elif unresolved:
        status = CONTRIB_UNLINKED
    else:
        status = CONTRIB_LINKED
    claim_ok = not conflicts and bool(owners)
    link_ok = (status == CONTRIB_LINKED and not evidence_missing
               and claim_ok)
    note_parts: list[str] = []
    if unresolved:
        note_parts.append(f"锚点未登记 {len(unresolved)} 个")
    if evidence_missing:
        note_parts.append(f"证据未登记 {len(evidence_missing)} 个")
    if len(owners) > 1:
        note_parts.append("共同贡献，按作者顺序确定首位署名人")
    return ContributionCheck(
        contribution_id=contribution.contribution_id,
        statement=contribution.statement,
        kind=contribution.kind,
        anchor_ids=list(contribution.anchor_ids),
        resolved_anchor_ids=resolved,
        unresolved_anchor_ids=unresolved,
        anchor_kinds=kinds,
        evidence_ids=list(contribution.evidence_ids),
        unresolved_evidence_ids=evidence_missing,
        status=status,
        owner_ids=owners,
        declared_owner_ids=declared,
        ownership_conflicts=conflicts,
        claim_ok=claim_ok,
        link_ok=link_ok,
        note="；".join(note_parts),
    )


def check_contributions(parsed: ParsedReview) -> list[ContributionCheck]:
    anchors = parsed.anchor_map()
    evidence = parsed.evidence_map()
    claims = claim_index(parsed.authors)
    author_ids = list(parsed.author_map())
    return [check_contribution(item, anchors, evidence, claims, author_ids)
            for item in parsed.contributions]


# ---------------------------------------------------------------------------
# 9. 核心检查（二）：局限性 → 红队清单覆盖
# ---------------------------------------------------------------------------


def normalized_edit_similarity(a: Any, b: Any) -> float:
    """归一化编辑距离相似度：``1 - lev/max(len)``，落在 [0,1]。"""
    left = normalize_space(fold_width(a))
    right = normalize_space(fold_width(b))
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    distance = levenshtein(left, right)
    return round(1.0 - distance / max(len(left), len(right)), 6)


def best_match(issue: RedTeamIssue,
               limitations: Sequence[Limitation],
               ) -> tuple[str, float]:
    """为未覆盖的红队项找文本上最接近的局限条目（只作排查线索）。

    评分为 ``0.45 * 词元 Jaccard + 0.35 * 字符 LCS 相似度 +
    0.20 * 归一化编辑距离相似度``，三项都是本文件内实现的实数指标，
    可被 self_test 复算；程序不据此认定"已覆盖"。
    """
    target = f"{issue.quote} {issue.directive}"
    best_id = ""
    best_score = 0.0
    for limitation in limitations:
        score = round(
            0.45 * jaccard_tokens(target, limitation.statement)
            + 0.35 * char_lcs_similarity(target, limitation.statement)
            + 0.20 * normalized_edit_similarity(target,
                                                limitation.statement),
            6)
        if score > best_score:
            best_id = limitation.limitation_id
            best_score = score
    return best_id, best_score


def check_limitations(parsed: ParsedReview,
                      ) -> tuple[list[LimitationCheck], list[RedTeamCoverage]]:
    """同时产出两视角结果：每条局限覆盖了什么、每个红队项被谁覆盖。"""
    red_team = parsed.red_team_map()
    coverage: dict[str, list[str]] = {key: [] for key in red_team}
    rows: list[LimitationCheck] = []
    for limitation in parsed.limitations:
        valid = [item for item in limitation.red_team_ids if item in red_team]
        unknown = [item for item in limitation.red_team_ids
                   if item not in red_team]
        for item in valid:
            coverage[item].append(limitation.limitation_id)
        if valid and not unknown:
            status = LIMIT_COVERED
        elif valid:
            status = LIMIT_PARTIAL
        else:
            status = LIMIT_NO_LINK
        rows.append(LimitationCheck(
            limitation_id=limitation.limitation_id,
            statement=limitation.statement,
            red_team_ids=list(limitation.red_team_ids),
            valid_ids=valid,
            unknown_ids=unknown,
            status=status,
            section=limitation.section,
            severity=limitation.severity,
            mitigation=limitation.mitigation,
        ))
    coverage_rows: list[RedTeamCoverage] = []
    for issue in parsed.red_team:
        covered_by = unique_preserving_order(coverage.get(issue.issue_id, []))
        if covered_by:
            coverage_rows.append(RedTeamCoverage(
                issue_id=issue.issue_id,
                severity=issue.severity,
                section=issue.section,
                directive=issue.directive,
                covered_by=covered_by,
                status=RT_COVERED,
            ))
            continue
        suggestion_id, score = best_match(issue, parsed.limitations)
        coverage_rows.append(RedTeamCoverage(
            issue_id=issue.issue_id,
            severity=issue.severity,
            section=issue.section,
            directive=issue.directive,
            covered_by=[],
            status=RT_UNCOVERED,
            suggestion_id=suggestion_id,
            suggestion_score=score,
        ))
    return rows, coverage_rows


# ---------------------------------------------------------------------------
# 10. 核心检查（三）：作者顺序与署名确认
# ---------------------------------------------------------------------------


def check_signature(parsed: ParsedReview,
                    declared_order: Sequence[str]) -> dict[str, Any]:
    """核对署名记录：确认人、时间、顺序、全体作者签署与异议。"""
    signature = parsed.signature
    if signature is None:
        return {
            "present": False,
            "valid": False,
            "tau": None,
            "checks": [],
            "problems": ["未提供署名确认记录"],
            "signature_id": SIGNATURE_FALLBACK_ID,
            "confirmed_by": "",
            "confirmed_at": "",
        }
    problems: list[str] = []
    checks: list[dict[str, Any]] = []
    supervisor = parsed.supervisor()

    def _add(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            problems.append(detail)

    _add("confirmer_matches_supervisor",
         signature.confirmed_by == supervisor,
         f"确认人 {signature.confirmed_by!r} 与终审人 {supervisor!r} 不一致")
    _add("confirmed_at_parseable",
         parse_iso(signature.confirmed_at) is not None,
         "确认时间不可解析")
    unresolved = [item for item in signature.order
                  if item not in parsed.author_map()]
    _add("order_authors_registered", not unresolved,
         f"署名顺序含未登记作者：{unresolved}")
    tau = None
    if signature.order and declared_order and not unresolved:
        try:
            tau = kendall_tau(declared_order, signature.order)
            _add("order_matches_author_table", tau == 0,
                 f"署名顺序与作者表顺序存在 {tau} 对逆序")
        except AuthorSchemaError as exc:
            _add("order_comparable", False, f"顺序不可比较：{exc}")
    else:
        _add("order_present", bool(signature.order),
             "署名顺序为空或作者表为空")
    _add("covers_all_authors", signature.covers_all_authors,
         "署名记录声明覆盖全部作者为否")
    _add("no_dissenting_author", not signature.dissenting_authors,
         f"存在异议作者：{signature.dissenting_authors}")
    unsigned = [author.author_id for author in parsed.authors
                if not author.signed]
    _add("all_authors_signed", not unsigned,
         f"未记录签署的作者：{unsigned}")
    _add("statement_present",
         len(signature.statement) >= parsed.policy.min_statement_chars,
         "署名说明过短（不足策略下限）")
    return {
        "present": True,
        "valid": all(item["ok"] for item in checks),
        "tau": tau,
        "checks": checks,
        "problems": problems,
        "signature_id": signature.signature_id,
        "confirmed_by": signature.confirmed_by,
        "confirmed_at": signature.confirmed_at,
    }


def check_authors(parsed: ParsedReview) -> dict[str, Any]:
    """作者顺序、贡献归属与署名确认的统一检查结果。"""
    contributions = parsed.contribution_map()
    claims = claim_index(parsed.authors)
    declared = parsed.ordered_authors()
    declared_order = [item.author_id for item in declared]
    report = order_report([item.order for item in parsed.authors])
    rows: list[AuthorCheck] = []
    for author in parsed.authors:
        codes: list[str] = []
        if author.order in report["duplicates"]:
            codes.append(AUTH_ORDER_DUP)
        if author.order in report["extra"]:
            codes.append(AUTH_ORDER_OUT)
        if not author.claimed_contribution_ids:
            codes.append(AUTH_NO_CLAIM)
        unknown = [item for item in author.claimed_contribution_ids
                   if item not in contributions]
        if unknown:
            codes.append(AUTH_UNKNOWN_CLAIM)
        declared_only: list[str] = []
        for contribution_id in author.claimed_contribution_ids:
            contribution = contributions.get(contribution_id)
            if contribution is None:
                continue
            if contribution.owner_ids \
                    and author.author_id not in contribution.owner_ids:
                codes.append(AUTH_OWNERSHIP)
                declared_only.append(contribution_id)
        if not author.signed:
            codes.append(AUTH_UNSIGNED)
        claimed_shared = [item for item in author.claimed_contribution_ids
                          if len(claims.get(item, [])) > 1]
        rows.append(AuthorCheck(
            author_id=author.author_id,
            name=author.name,
            order=author.order,
            role=author.role,
            corresponding=author.corresponding,
            claimed=list(author.claimed_contribution_ids),
            unknown_claims=unknown,
            declared_only=unique_preserving_order(declared_only),
            shared=claimed_shared,
            signed=author.signed,
            codes=unique_preserving_order(codes),
            ok=not codes,
        ))
    if report["gaps"]:
        for row in rows:
            row.codes = unique_preserving_order(list(row.codes) + [AUTH_ORDER_GAP])
            row.ok = not row.codes
    edges = {item.contribution_id: list(claims.get(item.contribution_id, []))
             for item in parsed.contributions}
    matching = bipartite_matching(
        [item.contribution_id for item in parsed.contributions], edges)
    signature = check_signature(parsed, declared_order)
    conflicts = unique_preserving_order(
        f"{row.author_id}:{AUTH_CODE_LABELS.get(code, code)}"
        for row in rows for code in row.codes)
    shared_contributions = [item.contribution_id
                            for item in parsed.contributions
                            if len(claims.get(item.contribution_id, [])) > 1]
    return {
        "rows": rows,
        "order": report,
        "declared_order": declared_order,
        "matching": matching,
        "signature": signature,
        "conflicts": conflicts,
        "shared_contributions": shared_contributions,
        "unowned_contributions": list(matching["unmatched_left"]),
        "conflict_total": len(conflicts),
        "order_ok": bool(report["permutation"]),
    }


# ---------------------------------------------------------------------------
# 11. 核心检查（四）：终审意见状态机与哈希链
# ---------------------------------------------------------------------------


def ledger_genesis(policy: ReviewPolicy) -> str:
    """创世哈希：由策略决定，保证同策略同起点。"""
    return sha256_text(f"{LEDGER_GENESIS_PREFIX}|{canonical_json(policy.to_dict())}")


def decision_payload(decision: SupervisorDecision) -> dict[str, Any]:
    """参与哈希的字段（不含链指针本身）。"""
    data = decision.to_dict()
    data.pop("prev_hash", None)
    data.pop("record_hash", None)
    data.pop("state_label", None)
    data.pop("rationale_chars", None)
    return data


def build_ledger(decisions: Sequence[SupervisorDecision],
                 genesis: str) -> list[SupervisorDecision]:
    """按输入顺序串成哈希链；指针与摘要都由本函数重算，不信任输入值。"""
    chained: list[SupervisorDecision] = []
    previous = genesis
    for decision in decisions:
        digest = sha256_text(
            previous + "|" + canonical_json(decision_payload(decision)))
        chained.append(replace(decision, prev_hash=previous,
                               record_hash=digest))
        previous = digest
    return chained


def verify_ledger(records: Sequence[SupervisorDecision],
                  genesis: str) -> dict[str, Any]:
    """复核哈希链：任一条被改写或顺序被调换都会被发现。"""
    problems: list[str] = []
    previous = genesis
    for index, record in enumerate(records, 1):
        if record.prev_hash != previous:
            problems.append(f"第 {index} 条 prev_hash 未接续")
        expected = sha256_text(
            previous + "|" + canonical_json(decision_payload(record)))
        if record.record_hash != expected:
            problems.append(f"第 {index} 条 record_hash 不符")
        previous = record.record_hash
    return {
        "ok": not problems,
        "problems": problems,
        "length": len(records),
        "head": previous,
        "genesis": genesis,
    }


def review_targets(parsed: ParsedReview) -> list[dict[str, str]]:
    """受审目标清单：每条贡献、每条局限、作者顺序、署名、终稿。"""
    targets: list[dict[str, str]] = []
    for item in parsed.contributions:
        targets.append({
            "target_type": TARGET_CONTRIBUTION,
            "target_id": item.contribution_id,
            "label": f"贡献声明 {item.contribution_id}",
        })
    for item in parsed.limitations:
        targets.append({
            "target_type": TARGET_LIMITATION,
            "target_id": item.limitation_id,
            "label": f"局限条目 {item.limitation_id}",
        })
    targets.append({
        "target_type": TARGET_AUTHOR_ORDER,
        "target_id": AUTHOR_ORDER_ID,
        "label": "作者顺序与署名次序",
    })
    targets.append({
        "target_type": TARGET_SIGNATURE,
        "target_id": parsed.signature_id(),
        "label": "署名确认记录",
    })
    targets.append({
        "target_type": TARGET_MANUSCRIPT,
        "target_id": MANUSCRIPT_ID,
        "label": "终稿整体",
    })
    return targets


def evaluate_decisions(records: Sequence[SupervisorDecision],
                       targets: Sequence[Mapping[str, str]],
                       policy: ReviewPolicy,
                       supervisor: str,
                       ) -> dict[str, Any]:
    """逐目标取当前结论；缺记录标 pending，同时刻两结论标 ambiguous。"""
    buckets: dict[tuple[str, str], list[SupervisorDecision]] = {}
    for record in records:
        buckets.setdefault((record.target_type, record.target_id),
                           []).append(record)
    known = {(item["target_type"], canonical_id(item["target_id"]))
             for item in targets}
    invalid: list[str] = []
    for key, group in buckets.items():
        if key not in known:
            for record in group:
                invalid.append(record.decision_id)
    mismatch: list[str] = []
    rows: list[dict[str, Any]] = []
    pending: list[str] = []
    non_approved: list[str] = []
    counts: dict[str, int] = {state: 0 for state in DEC_STATES}
    for target in targets:
        key = (target["target_type"], canonical_id(target["target_id"]))
        group = buckets.get(key, [])
        if not group:
            pending.append(target["target_id"])
            counts[DEC_PENDING] += 1
            non_approved.append(target["target_id"])
            rows.append({
                "target_type": target["target_type"],
                "target_id": target["target_id"],
                "label": target["label"],
                "state": DEC_PENDING,
                "state_label": DEC_LABELS[DEC_PENDING],
                "decision_id": "",
                "supervisor": "",
                "issued_at": "",
                "rationale": "",
                "rationale_ok": False,
                "history_count": 0,
                "ambiguous": False,
            })
            continue
        grouped: dict[str, set[str]] = {}
        for record in group:
            grouped.setdefault(record.issued_at, set()).add(record.decision)
        ambiguous = any(len(value) > 1 for value in grouped.values())
        latest = max(group, key=lambda item: (item.issued_at, item.decision_id))
        state = DEC_AMBIGUOUS if ambiguous else latest.decision
        counts[state] = counts.get(state, 0) + 1
        if state != DEC_APPROVED:
            non_approved.append(target["target_id"])
        for record in group:
            if record.supervisor != supervisor:
                mismatch.append(record.decision_id)
        rows.append({
            "target_type": target["target_type"],
            "target_id": target["target_id"],
            "label": target["label"],
            "state": state,
            "state_label": DEC_LABELS.get(state, state),
            "decision_id": latest.decision_id,
            "supervisor": latest.supervisor,
            "issued_at": latest.issued_at,
            "rationale": latest.rationale,
            "rationale_ok": len(latest.rationale)
                            >= policy.min_rationale_chars,
            "history_count": len(group),
            "ambiguous": ambiguous,
        })
    return {
        "rows": rows,
        "pending": pending,
        "invalid_targets": unique_preserving_order(invalid),
        "supervisor_mismatch": unique_preserving_order(mismatch),
        "non_approved": unique_preserving_order(non_approved),
        "counts": counts,
        "target_total": len(targets),
        "records_total": len(records),
        "approved_total": counts.get(DEC_APPROVED, 0),
        "needs_revision_total": counts.get(DEC_NEEDS_REVISION, 0),
        "rejected_total": counts.get(DEC_REJECTED, 0),
        "pending_total": counts.get(DEC_PENDING, 0),
        "ambiguous_total": counts.get(DEC_AMBIGUOUS, 0),
        "invalid_total": len(invalid),
    }


# ---------------------------------------------------------------------------
# 12. 待办、统计与判据
# ---------------------------------------------------------------------------


def build_followups(parsed: ParsedReview,
                contributions: Sequence[ContributionCheck],
                limitations: Sequence[LimitationCheck],
                coverage: Sequence[RedTeamCoverage],
                authors: Mapping[str, Any],
                decisions: Mapping[str, Any],
                ) -> list[FollowupItem]:
    """把结构问题与意见结论统一转成待办；blocking 决定终审能否继续。"""
    policy = parsed.policy
    owner_structure = "作者/导师"
    raw: list[dict[str, Any]] = []
    for row in contributions:
        if row.status != CONTRIB_LINKED:
            raw.append({
                "category": CATEGORY_CONTRIBUTION,
                "source": SRC_STRUCTURE,
                "target_type": TARGET_CONTRIBUTION,
                "target_id": row.contribution_id,
                "reason": f"对应状态 {row.status}：{row.status_label()}",
                "required_action": "补齐 gap/假设 编号或更正引用，使贡献可回溯",
                "blocking": True,
                "owner": owner_structure,
            })
        if row.unresolved_evidence_ids:
            raw.append({
                "category": CATEGORY_CONTRIBUTION,
                "source": SRC_STRUCTURE,
                "target_type": TARGET_CONTRIBUTION,
                "target_id": row.contribution_id,
                "reason": "证据编号未登记："
                          + ", ".join(row.unresolved_evidence_ids),
                "required_action": "在证据表登记或删除无效引用",
                "blocking": True,
                "owner": owner_structure,
            })
        if row.ownership_conflicts:
            raw.append({
                "category": CATEGORY_AUTHOR,
                "source": SRC_STRUCTURE,
                "target_type": TARGET_CONTRIBUTION,
                "target_id": row.contribution_id,
                "reason": "；".join(row.ownership_conflicts),
                "required_action": "对齐贡献声明与作者认领，明确责任人",
                "blocking": True,
                "owner": owner_structure,
            })
    for row in limitations:
        if row.status == LIMIT_NO_LINK:
            raw.append({
                "category": CATEGORY_LIMITATION,
                "source": SRC_STRUCTURE,
                "target_type": TARGET_LIMITATION,
                "target_id": row.limitation_id,
                "reason": "局限条目未引用任何清单内的红队编号",
                "required_action": "补引用对应红队编号，或说明该条局限对应的问题",
                "blocking": True,
                "owner": owner_structure,
            })
        elif row.status == LIMIT_PARTIAL:
            raw.append({
                "category": CATEGORY_LIMITATION,
                "source": SRC_STRUCTURE,
                "target_type": TARGET_LIMITATION,
                "target_id": row.limitation_id,
                "reason": "引用了清单外编号：" + ", ".join(row.unknown_ids),
                "required_action": "核对红队编号或更正录入",
                "blocking": True,
                "owner": owner_structure,
            })
    for row in coverage:
        if row.status == RT_UNCOVERED:
            hint = (f"；文本最接近 {row.suggestion_id}"
                    f"（{format_number(row.suggestion_score)}），仅供参考"
                    if row.suggestion_id else "")
            raw.append({
                "category": CATEGORY_LIMITATION,
                "source": SRC_STRUCTURE,
                "target_type": TARGET_LIMITATION,
                "target_id": row.issue_id,
                "reason": f"红队项 {row.issue_id} 未被任何局限条目覆盖{hint}",
                "required_action": "在局限性章节补一条覆盖该问题的条目",
                "blocking": bool(policy.require_red_team_coverage),
                "owner": owner_structure,
            })
    order = _as_mapping(authors.get("order"))
    if not _as_bool(order.get("permutation")):
        raw.append({
            "category": CATEGORY_AUTHOR,
            "source": SRC_STRUCTURE,
            "target_type": TARGET_AUTHOR_ORDER,
            "target_id": AUTHOR_ORDER_ID,
            "reason": "顺序号不是 1..N 置换：重复 "
                      f"{order.get('duplicates')}，跳号 {order.get('gaps')}，"
                      f"越界 {order.get('extra')}",
            "required_action": "重排序号后重新提交署名确认",
            "blocking": True,
            "owner": owner_structure,
        })
    for row in authors.get("rows", []):
        if isinstance(row, AuthorCheck) and row.codes:
            raw.append({
                "category": CATEGORY_AUTHOR,
                "source": SRC_STRUCTURE,
                "target_type": TARGET_AUTHOR_ORDER,
                "target_id": row.author_id,
                "reason": "作者行问题："
                          + "、".join(AUTH_CODE_LABELS.get(code, code)
                                     for code in row.codes),
                "required_action": "核对作者顺序、贡献认领与签署状态",
                "blocking": True,
                "owner": owner_structure,
            })
    unowned = _as_sequence(authors.get("unowned_contributions"))
    for contribution_id in unowned:
        raw.append({
            "category": CATEGORY_CONTRIBUTION,
            "source": SRC_STRUCTURE,
            "target_type": TARGET_CONTRIBUTION,
            "target_id": contribution_id,
            "reason": "二分图匹配显示该贡献没有任何可指派署名人",
            "required_action": "在作者表中登记该贡献的署名人",
            "blocking": True,
            "owner": owner_structure,
        })
    signature = _as_mapping(authors.get("signature"))
    if not _as_bool(signature.get("present")):
        raw.append({
            "category": CATEGORY_SIGNATURE,
            "source": SRC_SIGNATURE,
            "target_type": TARGET_SIGNATURE,
            "target_id": parsed.signature_id(),
            "reason": "未提供署名确认记录",
            "required_action": "回收全部作者的署名顺序确认并录入",
            "blocking": bool(policy.require_signature),
            "owner": "导师",
        })
    elif not _as_bool(signature.get("valid")):
        raw.append({
            "category": CATEGORY_SIGNATURE,
            "source": SRC_SIGNATURE,
            "target_type": TARGET_SIGNATURE,
            "target_id": parsed.signature_id(),
            "reason": "署名确认记录存在问题："
                      + "；".join(_as_sequence(signature.get("problems"))),
            "required_action": "补齐确认人/时间/顺序一致性后重新提交",
            "blocking": bool(policy.require_signature),
            "owner": "导师",
        })
    for row in decisions.get("rows", []):
        state = _as_str(_as_mapping(row).get("state"))
        target_type = _as_str(_as_mapping(row).get("target_type"))
        target_id = _as_str(_as_mapping(row).get("target_id"))
        if state == DEC_PENDING:
            raw.append({
                "category": CATEGORY_DECISION,
                "source": SRC_DECISION,
                "target_type": target_type,
                "target_id": target_id,
                "reason": "缺终审记录，未审定",
                "required_action": "由导师逐条给出结论与理由",
                "blocking": bool(policy.require_all_targets_decided),
                "owner": "导师",
            })
        elif state == DEC_NEEDS_REVISION:
            raw.append({
                "category": CATEGORY_DECISION,
                "source": SRC_DECISION,
                "target_type": target_type,
                "target_id": target_id,
                "reason": "导师意见为需修改",
                "required_action": "按意见修订后重新提交该目标",
                "blocking": True,
                "owner": "作者",
            })
        elif state == DEC_REJECTED:
            raw.append({
                "category": CATEGORY_DECISION,
                "source": SRC_DECISION,
                "target_type": target_type,
                "target_id": target_id,
                "reason": "导师意见为驳回",
                "required_action": "重写该目标或撤回相应表述",
                "blocking": True,
                "owner": "作者",
            })
        elif state == DEC_AMBIGUOUS:
            raw.append({
                "category": CATEGORY_DECISION,
                "source": SRC_DECISION,
                "target_type": target_type,
                "target_id": target_id,
                "reason": "同一时刻存在两个不同结论",
                "required_action": "由导师确认以哪一条为准",
                "blocking": True,
                "owner": "导师",
            })
        elif state == DEC_INVALID_TARGET:
            raw.append({
                "category": CATEGORY_DECISION,
                "source": SRC_DECISION,
                "target_type": target_type,
                "target_id": target_id,
                "reason": "意见指向未登记目标",
                "required_action": "核对目标编号或删除无效意见",
                "blocking": True,
                "owner": "导师",
            })
        if _as_bool(_as_mapping(row).get("ambiguous")) \
                and state != DEC_AMBIGUOUS:
            raw.append({
                "category": CATEGORY_DECISION,
                "source": SRC_DECISION,
                "target_type": target_type,
                "target_id": target_id,
                "reason": "该目标存在同一时刻的重复结论",
                "required_action": "澄清冲突意见后重新登记",
                "blocking": True,
                "owner": "导师",
            })
    for decision_id in _as_sequence(decisions.get("invalid_targets")):
        raw.append({
            "category": CATEGORY_DECISION,
            "source": SRC_DECISION,
            "target_type": "decision",
            "target_id": _as_str(decision_id),
            "reason": "意见指向未登记目标",
            "required_action": "核对目标编号或删除无效意见",
            "blocking": True,
            "owner": "导师",
        })
    for decision_id in _as_sequence(decisions.get("supervisor_mismatch")):
        raw.append({
            "category": CATEGORY_DECISION,
            "source": SRC_DECISION,
            "target_type": "decision",
            "target_id": _as_str(decision_id),
            "reason": "意见签署人与登记终审人不一致",
            "required_action": "确认终审人身份或更正记录",
            "blocking": True,
            "owner": "导师",
        })
    ordered = sorted(raw, key=lambda item: (
        CATEGORIES.index(item["category"]) if item["category"] in CATEGORIES
        else len(CATEGORIES),
        item["target_type"], item["target_id"], item["reason"]))
    followups: list[FollowupItem] = []
    for index, item in enumerate(ordered, 1):
        followups.append(FollowupItem(
            followup_id=f"T-{index:02d}",
            category=item["category"],
            source=item["source"],
            target_type=item["target_type"],
            target_id=canonical_id(item["target_id"]),
            reason=item["reason"],
            required_action=item["required_action"],
            blocking=bool(item["blocking"]),
            owner=item["owner"],
        ))
    return followups


def compute_summary(parsed: ParsedReview,
                    contributions: Sequence[ContributionCheck],
                    limitations: Sequence[LimitationCheck],
                    coverage: Sequence[RedTeamCoverage],
                    authors: Mapping[str, Any],
                    decisions: Mapping[str, Any],
                    followups: Sequence[FollowupItem],
                    ) -> dict[str, Any]:
    linked = [row for row in contributions if row.status == CONTRIB_LINKED]
    coverage_hit = [row for row in coverage if row.status == RT_COVERED]
    blocking = [row for row in followups if row.blocking]
    blocking_decision = [row for row in blocking
                         if row.source == SRC_DECISION]
    structure_blocking = [row for row in blocking
                          if row.source in (SRC_STRUCTURE, SRC_SIGNATURE)]
    signature = _as_mapping(authors.get("signature"))
    if _as_int(decisions.get("rejected_total"), 0) > 0:
        gate = GATE_REJECTED
    elif _as_int(decisions.get("needs_revision_total"), 0) > 0:
        gate = GATE_NEEDS_REVISION
    elif structure_blocking:
        gate = GATE_BLOCKED_STRUCTURE
    elif blocking_decision:
        gate = GATE_PENDING
    else:
        gate = GATE_APPROVED
    return {
        "contribution_total": len(contributions),
        "contribution_linked": len(linked),
        "contribution_partial": sum(
            1 for row in contributions if row.status == CONTRIB_PARTIAL),
        "contribution_unlinked": sum(
            1 for row in contributions if row.status == CONTRIB_UNLINKED),
        "contribution_no_anchor": sum(
            1 for row in contributions if row.status == CONTRIB_NO_ANCHOR),
        "contribution_ratio": ratio_or_zero(len(linked), len(contributions)),
        "anchor_total": len(parsed.anchors),
        "anchor_gap_total": sum(1 for item in parsed.anchors
                                if item.anchor_kind == ANCHOR_GAP),
        "anchor_hypothesis_total": sum(1 for item in parsed.anchors
                                       if item.anchor_kind == ANCHOR_HYPOTHESIS),
        "anchor_unresolved_total": sum(
            len(row.unresolved_anchor_ids) for row in contributions),
        "evidence_unresolved_total": sum(
            len(row.unresolved_evidence_ids) for row in contributions),
        "limitation_total": len(limitations),
        "limitation_linked": sum(1 for row in limitations
                                 if row.status == LIMIT_COVERED),
        "red_team_total": len(coverage),
        "red_team_covered": len(coverage_hit),
        "red_team_uncovered": len(coverage) - len(coverage_hit),
        "coverage_ratio": ratio_or_zero(len(coverage_hit), len(coverage)),
        "author_total": len(parsed.authors),
        "author_order_ok": bool(authors.get("order_ok")),
        "author_conflict_total": _as_int(authors.get("conflict_total"), 0),
        "author_unowned_total": len(_as_sequence(
            authors.get("unowned_contributions"))),
        "shared_contribution_total": len(_as_sequence(
            authors.get("shared_contributions"))),
        "signature_present": bool(signature.get("present")),
        "signature_valid": bool(signature.get("valid")),
        "signature_tau": signature.get("tau"),
        "decision_total": _as_int(decisions.get("records_total"), 0),
        "decision_target_total": _as_int(decisions.get("target_total"), 0),
        "decision_approved": _as_int(decisions.get("approved_total"), 0),
        "decision_needs_revision": _as_int(
            decisions.get("needs_revision_total"), 0),
        "decision_rejected": _as_int(decisions.get("rejected_total"), 0),
        "decision_pending": _as_int(decisions.get("pending_total"), 0),
        "decision_ambiguous": _as_int(decisions.get("ambiguous_total"), 0),
        "decision_invalid": _as_int(decisions.get("invalid_total"), 0),
        "decision_ratio": ratio_or_zero(
            _as_int(decisions.get("approved_total"), 0),
            _as_int(decisions.get("target_total"), 0)),
        "followup_total": len(followups),
        "followup_blocking": len(blocking),
        "gate_state": gate,
        "gate_label": GATE_LABELS.get(gate, gate),
    }


def build_criteria(summary: Mapping[str, Any]) -> list[dict[str, Any]]:
    """四条判据行；``measured`` 与 ``threshold`` 都必须来自真实计算。"""
    contribution_measure = round(
        float(summary.get("contribution_ratio", 0.0))
        if _as_int(summary.get("anchor_unresolved_total"), 0) == 0
        and _as_int(summary.get("evidence_unresolved_total"), 0) == 0
        and _as_int(summary.get("author_conflict_total"), 0) == 0
        else min(float(summary.get("contribution_ratio", 0.0)), 0.999999),
        6)
    coverage_measure = float(summary.get("coverage_ratio", 0.0))
    author_measure = 1.0 if (
        _as_bool(summary.get("author_order_ok"))
        and _as_int(summary.get("author_conflict_total"), 0) == 0
        and _as_int(summary.get("author_unowned_total"), 0) == 0
        and _as_bool(summary.get("signature_valid"))
        and summary.get("signature_tau") == 0) else 0.0
    decision_measure = float(summary.get("decision_ratio", 0.0))
    if _as_int(summary.get("decision_invalid"), 0) > 0 \
            or _as_int(summary.get("decision_ambiguous"), 0) > 0:
        decision_measure = min(decision_measure, 0.999999)
    rows = [
        {
            "criterion": CRIT_CONTRIB,
            "requirement": CRITERIA_REQUIREMENTS[CRIT_CONTRIB],
            "measured": round(contribution_measure, 6),
            "threshold": 1.0,
            "comparison": "==",
            "detail": (f"贡献 {summary.get('contribution_total')} 条，"
                       f"对应完整 {summary.get('contribution_linked')} 条；"
                       f"未登记锚点 "
                       f"{summary.get('anchor_unresolved_total')} 个，"
                       f"未登记证据 "
                       f"{summary.get('evidence_unresolved_total')} 个"),
            "evidence": ARTIFACT_MATRIX,
        },
        {
            "criterion": CRIT_LIMIT,
            "requirement": CRITERIA_REQUIREMENTS[CRIT_LIMIT],
            "measured": round(coverage_measure, 6),
            "threshold": 1.0,
            "comparison": ">=",
            "detail": (f"红队清单 {summary.get('red_team_total')} 条，"
                       f"已覆盖 {summary.get('red_team_covered')} 条，"
                       f"缺口 {summary.get('red_team_uncovered')} 条"),
            "evidence": ARTIFACT_MATRIX,
        },
        {
            "criterion": CRIT_AUTHOR,
            "requirement": CRITERIA_REQUIREMENTS[CRIT_AUTHOR],
            "measured": round(author_measure, 6),
            "threshold": 1.0,
            "comparison": "==",
            "detail": (f"作者 {summary.get('author_total')} 名；顺序合规 "
                       f"{summary.get('author_order_ok')}；归属冲突 "
                       f"{summary.get('author_conflict_total')} 处；"
                       f"署名确认 {summary.get('signature_valid')}；"
                       f"顺序逆序数 {summary.get('signature_tau')}"),
            "evidence": ARTIFACT_MATRIX,
        },
        {
            "criterion": CRIT_DECISION,
            "requirement": CRITERIA_REQUIREMENTS[CRIT_DECISION],
            "measured": round(decision_measure, 6),
            "threshold": 1.0,
            "comparison": "==",
            "detail": (f"受审目标 {summary.get('decision_target_total')} 个，"
                       f"意见 {summary.get('decision_total')} 条，通过 "
                       f"{summary.get('decision_approved')} 个，缺记录 "
                       f"{summary.get('decision_pending')} 个"),
            "evidence": ARTIFACT_JSON,
        },
    ]
    for row in rows:
        ok, _detail = recompute_criterion(row)
        row["ok"] = bool(ok)
    return rows


def recompute_criterion(row: Mapping[str, Any]) -> tuple[bool, str]:
    """只用 measured 与 threshold 机械重算判据，不读记录里的 ok。"""
    measured = _as_float(row.get("measured"), float("nan"))
    threshold = _as_float(row.get("threshold"), float("nan"))
    comparison = _as_str(row.get("comparison")) or ">="
    if not math.isfinite(measured) or not math.isfinite(threshold):
        return False, "measured/threshold 非有限数"
    if comparison == "==":
        ok = abs(measured - threshold) <= 1e-9
    elif comparison == ">=":
        ok = measured + 1e-9 >= threshold
    elif comparison == "<=":
        ok = measured - 1e-9 <= threshold
    else:
        return False, f"未知比较符 {comparison}"
    return ok, (f"{measured} {comparison} {threshold} -> "
                f"{'满足' if ok else '不满足'}")


# ---------------------------------------------------------------------------
# 13. 结果装配：Bundle、指纹与自检记录
# ---------------------------------------------------------------------------


class ReviewBundle:
    """一次终审核对的全部结果；渲染与验收都只读这里的结构化字段。"""

    def __init__(self, *, parsed: ParsedReview,
                 contributions: list[ContributionCheck],
                 limitations: list[LimitationCheck],
                 coverage: list[RedTeamCoverage],
                 authors: dict[str, Any],
                 decisions: dict[str, Any],
                 ledger: list[SupervisorDecision],
                 targets: list[dict[str, str]],
                 followups: list[FollowupItem],
                 summary: dict[str, Any],
                 criteria: list[dict[str, Any]],
                 ledger_check: dict[str, Any],
                 upstream: list[UpstreamSnapshot],
                 mode: str,
                 generated_at: str,
                 fingerprint_payload: dict[str, Any],
                 fingerprint: str,
                 genesis: str) -> None:
        self.parsed = parsed
        self.contributions = contributions
        self.limitations = limitations
        self.coverage = coverage
        self.authors = authors
        self.decisions = decisions
        self.ledger = ledger
        self.targets = targets
        self.followups = followups
        self.summary = summary
        self.criteria = criteria
        self.ledger_check = ledger_check
        self.upstream = upstream
        self.mode = mode
        self.generated_at = generated_at
        self.fingerprint_payload = fingerprint_payload
        self.fingerprint = fingerprint
        self.genesis = genesis

    def uncovered(self) -> list[RedTeamCoverage]:
        return [row for row in self.coverage if row.status == RT_UNCOVERED]

    def upstream_available(self) -> int:
        return sum(1 for item in self.upstream if item.available)


def build_fingerprint_payload(parsed: ParsedReview,
                              ledger: Sequence[SupervisorDecision],
                              genesis: str) -> dict[str, Any]:
    """指纹载荷：全部输入结构 + 意见链 + 创世哈希。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "policy": parsed.policy.to_dict(),
        "review_meta": dict(parsed.meta),
        "anchors": [item.to_dict() for item in parsed.anchors],
        "evidence": [item.to_dict() for item in parsed.evidence],
        "contributions": [item.to_dict() for item in parsed.contributions],
        "limitations": [item.to_dict() for item in parsed.limitations],
        "red_team": [item.to_dict() for item in parsed.red_team],
        "authors": [item.to_dict() for item in parsed.authors],
        "signature": parsed.signature.to_dict() if parsed.signature else None,
        "decisions": [item.to_dict() for item in ledger],
        "genesis": genesis,
    }


def build_bundle(payload: Any, *, config: Mapping[str, Any] | None = None,
                 mode: str = "real", generated_at: str = "",
                 upstream: Sequence[UpstreamSnapshot] = (),
                 ) -> ReviewBundle:
    """从原始输入一路算到 Bundle；任何一步失败都抛异常，不产出半成品。"""
    parsed = parse_input(payload, config=config)
    contributions = check_contributions(parsed)
    limitations, coverage = check_limitations(parsed)
    authors = check_authors(parsed)
    targets = review_targets(parsed)
    genesis = ledger_genesis(parsed.policy)
    ledger = build_ledger(parsed.decisions, genesis)
    ledger_check = verify_ledger(ledger, genesis)
    if not ledger_check["ok"]:
        raise LedgerError("意见哈希链不自洽：" + "；".join(
            ledger_check["problems"][:3]))
    decisions = evaluate_decisions(ledger, targets, parsed.policy,
                                   parsed.supervisor())
    followups = build_followups(parsed, contributions, limitations, coverage,
                        authors, decisions)
    summary = compute_summary(parsed, contributions, limitations, coverage,
                              authors, decisions, followups)
    criteria = build_criteria(summary)
    fingerprint_payload = build_fingerprint_payload(parsed, ledger, genesis)
    fingerprint = sha256_obj(fingerprint_payload)
    return ReviewBundle(
        parsed=parsed,
        contributions=contributions,
        limitations=limitations,
        coverage=coverage,
        authors=authors,
        decisions=decisions,
        ledger=ledger,
        targets=targets,
        followups=followups,
        summary=summary,
        criteria=criteria,
        ledger_check=ledger_check,
        upstream=list(upstream),
        mode=mode,
        generated_at=generated_at,
        fingerprint_payload=fingerprint_payload,
        fingerprint=fingerprint,
        genesis=genesis,
    )


# ---------------------------------------------------------------------------
# 14. 产物渲染（一）：主报告
# ---------------------------------------------------------------------------


def _extract_block(markdown: str, begin: str, end: str) -> str:
    start = markdown.find(begin)
    stop = markdown.find(end)
    if start < 0 or stop < 0 or stop <= start:
        return ""
    return markdown[start + len(begin):stop]


def parse_markdown_blocks(markdown: str) -> dict[str, str]:
    """抽取六段机器可复读内容，供验收断言逐段比对。"""
    return {
        "acceptance": _extract_block(markdown, MD_ACCEPT_BEGIN, MD_ACCEPT_END),
        "contribution": _extract_block(markdown, MD_CONTRIB_BEGIN,
                                       MD_CONTRIB_END),
        "limitation": _extract_block(markdown, MD_LIMIT_BEGIN, MD_LIMIT_END),
        "author": _extract_block(markdown, MD_AUTHOR_BEGIN, MD_AUTHOR_END),
        "decision": _extract_block(markdown, MD_DECISION_BEGIN,
                                   MD_DECISION_END),
        "followup": _extract_block(markdown, MD_FOLLOWUP_BEGIN, MD_FOLLOWUP_END),
    }


def _criteria_table(bundle: ReviewBundle) -> str:
    rows = []
    for row in bundle.criteria:
        rows.append([
            row["criterion"], row["requirement"],
            format_number(row["measured"], 6), row["comparison"],
            format_number(row["threshold"], 6),
            "满足" if row["ok"] else "不满足",
        ])
    return io.markdown_table(
        ["判据", "要求", "实测", "比较", "阈值", "结论"], rows)


def _contribution_table(bundle: ReviewBundle) -> str:
    rows = []
    for row in bundle.contributions:
        rows.append([
            row.contribution_id, row.kind, ", ".join(row.anchor_ids) or "（空）",
            ", ".join(row.resolved_anchor_ids) or "（无）",
            ", ".join(row.evidence_ids) or "（无）",
            ", ".join(row.owner_ids) or "（无）",
            row.status, "是" if row.link_ok else "否",
        ])
    return io.markdown_table(
        ["贡献", "类型", "声明锚点", "已登记锚点", "证据", "认领作者",
         "对应状态", "合格"], rows)


def _contribution_details(bundle: ReviewBundle) -> list[str]:
    lines: list[str] = []
    for row in bundle.contributions:
        lines.append(f"### {row.contribution_id} · {row.kind}")
        lines.append("")
        lines.append(f"- 贡献表述：{row.statement}")
        lines.append(f"- 回指锚点：{', '.join(row.anchor_ids) or '（未声明）'}"
                     f"；类型 {', '.join(row.anchor_kinds) or '（无）'}")
        if row.unresolved_anchor_ids:
            lines.append("- 未登记锚点：" + ", ".join(row.unresolved_anchor_ids))
        if row.unresolved_evidence_ids:
            lines.append("- 未登记证据："
                         + ", ".join(row.unresolved_evidence_ids))
        lines.append(f"- 认领作者：{', '.join(row.owner_ids) or '（无）'}；"
                     f"声明作者：{', '.join(row.declared_owner_ids) or '（无）'}")
        if row.ownership_conflicts:
            lines.append("- 归属冲突：" + "；".join(row.ownership_conflicts))
        if row.note:
            lines.append(f"- 备注：{row.note}")
        lines.append(f"- 状态：{row.status}（{row.status_label()}）")
        lines.append("")
    return lines


def _limitation_table(bundle: ReviewBundle) -> str:
    rows = []
    for row in bundle.limitations:
        rows.append([
            row.limitation_id, row.section, row.severity,
            ", ".join(row.red_team_ids) or "（空）",
            ", ".join(row.valid_ids) or "（无）",
            ", ".join(row.unknown_ids) or "（无）",
            row.status,
        ])
    return io.markdown_table(
        ["局限条目", "章节", "严重度", "引用红队编号", "清单内", "清单外",
         "状态"], rows)


def _coverage_table(bundle: ReviewBundle) -> str:
    rows = []
    for row in bundle.coverage:
        rows.append([
            row.issue_id, row.severity, row.section,
            ", ".join(row.covered_by) or "（未覆盖）",
            row.status,
            (f"{row.suggestion_id}"
             f"（{format_number(row.suggestion_score)}）"
             if row.suggestion_id else "（无）"),
        ])
    return io.markdown_table(
        ["红队项", "严重度", "章节", "覆盖条目", "状态", "文本最接近（仅供参考）"],
        rows)


def _author_table(bundle: ReviewBundle) -> str:
    rows = []
    for row in bundle.authors.get("rows", []):
        rows.append([
            row.author_id, row.name, row.order, row.role,
            "是" if row.corresponding else "否",
            ", ".join(row.claimed) or "（无）",
            "是" if row.signed else "否",
            "、".join(AUTH_CODE_LABELS.get(code, code) for code in row.codes)
            or "无",
        ])
    return io.markdown_table(
        ["作者", "姓名", "顺序", "角色", "通讯", "认领贡献", "已签署",
         "问题"], rows)


def _signature_table(bundle: ReviewBundle) -> str:
    signature = bundle.authors.get("signature", {})
    rows = [
        ["记录编号", signature.get("signature_id") or "（无）"],
        ["确认人", signature.get("confirmed_by") or "（无）"],
        ["确认时间", signature.get("confirmed_at") or "（无）"],
        ["记录存在", "是" if signature.get("present") else "否"],
        ["记录合规", "是" if signature.get("valid") else "否"],
        ["顺序逆序数", ("" if signature.get("tau") is None
                     else str(signature.get("tau")))],
    ]
    for item in _as_sequence(signature.get("checks")):
        row = _as_mapping(item)
        rows.append([f"检查·{row.get('name')}",
                     ("通过" if row.get("ok") else "未通过")
                     + f"（{row.get('detail')}）"
                     if not row.get("ok") else "通过"])
    return io.markdown_table(["项目", "值"], rows)


def _order_diagnostics(bundle: ReviewBundle) -> str:
    order = bundle.authors.get("order", {})
    rows = [
        ["顺序号", ", ".join(str(v) for v in _as_sequence(order.get("values")))],
        ["是否 1..N 置换", "是" if order.get("permutation") else "否"],
        ["重复序号", ", ".join(str(v) for v in
                            _as_sequence(order.get("duplicates"))) or "无"],
        ["跳号", ", ".join(str(v) for v in
                         _as_sequence(order.get("gaps"))) or "无"],
        ["越界序号", ", ".join(str(v) for v in
                          _as_sequence(order.get("extra"))) or "无"],
        ["作者表顺序", " > ".join(_as_sequence(
            bundle.authors.get("declared_order"))) or "（空）"],
        ["匹配大小", (f"{_as_mapping(bundle.authors.get('matching')).get('size')}"
                  f"/{_as_mapping(bundle.authors.get('matching')).get('left_total')}")],
        ["共同贡献", ", ".join(_as_sequence(
            bundle.authors.get("shared_contributions"))) or "无"],
    ]
    return io.markdown_table(["项目", "值"], rows)


def _decision_table(bundle: ReviewBundle) -> str:
    rows = []
    for row in bundle.decisions.get("rows", []):
        rows.append([
            row["target_type"], row["target_id"], row["state"],
            row["decision_id"] or "（无）", row["issued_at"] or "（无）",
            "是" if row["rationale_ok"] else "否",
            str(row["history_count"]),
            quote_span(row["rationale"], 48) or "（无理由）",
        ])
    return io.markdown_table(
        ["目标类型", "目标", "结论", "意见编号", "时间", "理由达标",
         "条数", "理由摘录"], rows)


def _followup_table(bundle: ReviewBundle) -> str:
    rows = []
    for row in bundle.followups:
        rows.append([
            row.followup_id, row.category, row.source, row.target_type,
            row.target_id, row.reason, row.required_action,
            "阻塞" if row.blocking else "提示", row.owner,
        ])
    return io.markdown_table(
        ["编号", "分类", "来源", "目标类型", "目标", "原因", "要求动作",
         "阻塞性", "责任人"], rows)


def _upstream_table(bundle: ReviewBundle) -> str:
    rows = []
    for item in bundle.upstream:
        rows.append([
            f"{item.step:03d}", item.label, item.artifact,
            "可用" if item.available else "不可用",
            item.parsed, item.path or "（无）",
            (item.sha256[:16] + "…") if item.sha256 else "（无）",
            item.detail or item.reason,
        ])
    return io.markdown_table(
        ["步骤", "名称", "产物", "状态", "条目数", "路径", "SHA-256 前16位",
         "说明"], rows)


def _lineage_table(ctx: Any | None) -> str:
    origins = _as_sequence(getattr(ctx, "data_origins", []))
    if not origins:
        return "本次执行未记录外部输入血缘（仅用于独立自测渲染）。\n"
    rows = []
    for item in origins:
        row = _as_mapping(item)
        rows.append([row.get("name"), row.get("path"), row.get("origin"),
                     _as_str(row.get("sha256"))[:16] + "…"])
    return io.markdown_table(["输入", "路径", "来源", "SHA-256 前16位"], rows)


def render_markdown(bundle: ReviewBundle, ctx: Any | None = None) -> str:
    """渲染主产物：全部数字来自 bundle，任何结论性描述都不写死。"""
    parsed = bundle.parsed
    summary = bundle.summary
    lines: list[str] = []
    lines.append("# 088 导师终审记录（贡献声明与局限性）")
    lines.append("")
    lines.append(f"> 步骤 088/100 · final_supervisor_review · 模式 `{bundle.mode}`"
                 f" · 生成时间 {bundle.generated_at}")
    lines.append(">")
    lines.append("> 本文件由程序按结构化输入计算生成：贡献声明、局限条目、"
                 "作者与终审意见均来自研究者/导师录入材料。")
    if parsed.synthetic:
        lines.append(">")
        lines.append(f"> **{SELFTEST_NOTICE}**")
    lines.append("")
    lines.append("## 0. 终审速览")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "值"],
        [
            ["贡献声明", f"{summary['contribution_total']} 条；对应完整 "
                        f"{summary['contribution_linked']} 条"
                        f"（{format_number(summary['contribution_ratio'])}）"],
            ["gap/假设 登记", f"{summary['anchor_total']} 条"
                            f"（gap {summary['anchor_gap_total']} / 假设 "
                            f"{summary['anchor_hypothesis_total']}）"],
            ["未登记锚点/证据",
             f"{summary['anchor_unresolved_total']} / "
             f"{summary['evidence_unresolved_total']}"],
            ["局限条目", f"{summary['limitation_total']} 条；红队清单 "
                        f"{summary['red_team_total']} 条，已覆盖 "
                        f"{summary['red_team_covered']} 条"
                        f"（{format_number(summary['coverage_ratio'])}）"],
            ["作者", f"{summary['author_total']} 名；顺序合规 "
                    f"{'是' if summary['author_order_ok'] else '否'}；"
                    f"归属冲突 {summary['author_conflict_total']} 处"],
            ["署名确认", f"{'已记录' if summary['signature_present'] else '缺记录'}"
                       f"；合规 {'是' if summary['signature_valid'] else '否'}；"
                       f"顺序逆序数 {summary['signature_tau']}"],
            ["终审意见", f"{summary['decision_total']} 条 / 受审目标 "
                        f"{summary['decision_target_total']} 个；通过 "
                        f"{summary['decision_approved']}、需修改 "
                        f"{summary['decision_needs_revision']}、驳回 "
                        f"{summary['decision_rejected']}、缺记录 "
                        f"{summary['decision_pending']}"],
            ["待办", f"{summary['followup_total']} 条（阻塞 "
                    f"{summary['followup_blocking']} 条）"],
            ["终审状态", f"{summary['gate_state']}（{summary['gate_label']}）"],
        ]) + "\n")
    lines.append("## 1. 终审设置与输入")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [
            ["终审编号", _as_str(parsed.meta.get("review_id")) or "（未提供）"],
            ["终审人", parsed.supervisor()],
            ["稿件版本", _as_str(parsed.meta.get("manuscript_version"))
                        or "（未提供）"],
            ["目标 venue", _as_str(parsed.meta.get("venue")) or "（未提供）"],
            ["来源步骤", _as_int(parsed.meta.get("source_step"), 0)],
            ["轮次", _as_int(parsed.meta.get("review_round"), 1)],
            ["合成材料", "是" if parsed.synthetic else "否"],
            ["意见链创世哈希", bundle.genesis[:32] + "…"],
        ]) + "\n")
    lines.append("### 1.1 核对策略")
    lines.append("")
    lines.append(io.markdown_table(
        ["参数", "值"],
        [[key, value] for key, value in parsed.policy.to_dict().items()]) + "\n")
    lines.append("### 1.2 上游可用性")
    lines.append("")
    lines.append(_upstream_table(bundle) + "\n")
    lines.append("上游只用于交叉核对编号是否对齐；不可用时如实记原因，"
                 "程序不推测其内容，也不据此重算覆盖关系。")
    lines.append("")
    lines.append("### 1.3 数据血缘")
    lines.append("")
    lines.append(_lineage_table(ctx) + "\n")
    lines.append("## 2. 验收判据实测")
    lines.append("")
    lines.append(MD_ACCEPT_BEGIN)
    lines.append(_criteria_table(bundle))
    for row in bundle.criteria:
        lines.append(f"- {row['criterion']}：{row['detail']}；"
                     f"证据 `{row['evidence']}`；"
                     f"{'满足' if row['ok'] else '不满足'}")
    lines.append(MD_ACCEPT_END)
    lines.append("")
    lines.append("## 3. 贡献声明与 gap/假设 对应")
    lines.append("")
    lines.append("对应判定只看编号是否存在：锚点必须出现在已登记的 gap 表或"
                 "假设表，证据必须出现在证据表；程序不判断贡献表述的学术价值。")
    lines.append("")
    lines.append(MD_CONTRIB_BEGIN)
    lines.append(_contribution_table(bundle))
    lines.append("")
    lines.extend(_contribution_details(bundle))
    lines.append(MD_CONTRIB_END)
    lines.append("")
    lines.append("## 4. 局限性覆盖红队清单")
    lines.append("")
    lines.append("覆盖分母是红队清单（078）的全部条目，分子是局限条目显式引用"
                 "且存在于清单中的编号；`missing = 清单 − 覆盖` 必须为空。"
                 "文本相似度只作为未覆盖项的排查线索，程序不据此认定已覆盖。")
    lines.append("")
    lines.append(MD_LIMIT_BEGIN)
    lines.append(_limitation_table(bundle))
    lines.append("")
    lines.append(_coverage_table(bundle))
    lines.append("")
    uncovered = bundle.uncovered()
    if uncovered:
        lines.append("未被覆盖的红队项（必须补写局限或说明为何不适用）：")
        lines.append("")
        for row in uncovered:
            lines.append(f"- {row.issue_id}（{row.severity}，{row.section}）："
                         f"{quote_span(row.directive, 80) or '（无指令）'}")
        lines.append("")
    else:
        lines.append("红队清单全部条目均已被局限条目覆盖，差集为空。")
        lines.append("")
    lines.append(MD_LIMIT_END)
    lines.append("")
    lines.append("## 5. 作者顺序与署名确认")
    lines.append("")
    lines.append(MD_AUTHOR_BEGIN)
    lines.append(_author_table(bundle))
    lines.append("")
    lines.append("### 5.1 顺序诊断")
    lines.append("")
    lines.append(_order_diagnostics(bundle))
    lines.append("")
    lines.append("### 5.2 署名确认记录")
    lines.append("")
    lines.append(_signature_table(bundle))
    lines.append(MD_AUTHOR_END)
    lines.append("")
    lines.append("## 6. 导师终审意见逐条")
    lines.append("")
    lines.append("每个受审目标都必须有当前意见；缺记录记 `pending_record_missing`，"
                 "程序不默认放行。同一时刻两个不同结论记 "
                 "`ambiguous_timestamp`，须由导师澄清。")
    lines.append("")
    lines.append(MD_DECISION_BEGIN)
    lines.append(_decision_table(bundle))
    lines.append("")
    non_approved = _as_sequence(bundle.decisions.get("non_approved"))
    if non_approved:
        lines.append("未通过/未审定的目标：")
        lines.append("")
        for target_id in non_approved:
            lines.append(f"- {target_id}")
        lines.append("")
    else:
        lines.append("全部受审目标的当前结论均为通过。")
        lines.append("")
    lines.append(MD_DECISION_END)
    lines.append("")
    lines.append("## 7. 待办与修订清单")
    lines.append("")
    lines.append("待办由结构问题与意见结论合并生成；`阻塞` 项未清零前，"
                 "本步不能视为终审通过。")
    lines.append("")
    lines.append(MD_FOLLOWUP_BEGIN)
    lines.append(_followup_table(bundle) if bundle.followups else "本次没有待办。\n")
    lines.append(MD_FOLLOWUP_END)
    lines.append("")
    lines.append("## 8. 口径、局限与人工签署栏")
    lines.append("")
    lines.append("- 程序不替代导师的实际终审，也不代表任何学位或期刊机构的审批；"
                 "本记录只证明材料层面的对应关系可以被逐条复核。")
    lines.append("- 程序不生成研究内容，也不改写贡献声明与局限性文字；"
                 "所有表述均来自录入材料。")
    lines.append("- 覆盖判定基于编号引用，不基于文本语义：一条局限只要引用了"
                 "红队编号即计入覆盖，其论证是否充分须人工判断。")
    lines.append("- 文本相似度只用于未覆盖项的排查提示，不构成覆盖证据。")
    lines.append("- 作者顺序与共同贡献的首位责任人由作者与导师确认，程序只核对一致性。")
    lines.append(f"- 上游可用 {bundle.upstream_available()}/"
                 f"{len(bundle.upstream)} 个；不可用时如实记录，不用推测补齐。")
    lines.append(f"- 材料指纹（同输入可复算）：`{bundle.fingerprint}`")
    lines.append(f"- 意见链头哈希：`{bundle.ledger_check.get('head', '')}`")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("人工签署栏（由导师手填，程序不代签）：")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "内容"],
        [["终审结论（通过/需修改/驳回）", ""],
         ["导师签字", ""],
         ["签署日期", ""],
         ["需保留的异议", ""]]))
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 15. 产物渲染（二）：结构化载荷、CSV 行与核验
# ---------------------------------------------------------------------------


def correspondence_rows(bundle: ReviewBundle) -> list[dict[str, Any]]:
    """对应关系矩阵：四类关系统一成一行一条，便于逐行复核。"""
    rows: list[dict[str, Any]] = []
    for row in bundle.contributions:
        for anchor_id in row.anchor_ids:
            resolved = anchor_id in row.resolved_anchor_ids
            rows.append({
                "relation": "contribution_to_anchor",
                "left_type": TARGET_CONTRIBUTION,
                "left_id": row.contribution_id,
                "right_type": "anchor",
                "right_id": anchor_id,
                "declared": 1,
                "resolved": 1 if resolved else 0,
                "status": "resolved" if resolved else "unresolved",
                "detail": ("锚点已登记" if resolved else "锚点未在 gap/假设表登记"),
            })
        if not row.anchor_ids:
            rows.append({
                "relation": "contribution_to_anchor",
                "left_type": TARGET_CONTRIBUTION,
                "left_id": row.contribution_id,
                "right_type": "anchor",
                "right_id": "",
                "declared": 0,
                "resolved": 0,
                "status": CONTRIB_NO_ANCHOR,
                "detail": "未声明任何 gap/假设 锚点",
            })
        for evidence_id in row.evidence_ids:
            resolved = evidence_id not in row.unresolved_evidence_ids
            rows.append({
                "relation": "contribution_to_evidence",
                "left_type": TARGET_CONTRIBUTION,
                "left_id": row.contribution_id,
                "right_type": "evidence",
                "right_id": evidence_id,
                "declared": 1,
                "resolved": 1 if resolved else 0,
                "status": "resolved" if resolved else "unresolved",
                "detail": ("证据已登记" if resolved else "证据未在证据表登记"),
            })
    for row in bundle.limitations:
        for issue_id in row.red_team_ids:
            valid = issue_id in row.valid_ids
            rows.append({
                "relation": "limitation_to_red_team",
                "left_type": TARGET_LIMITATION,
                "left_id": row.limitation_id,
                "right_type": "red_team_issue",
                "right_id": issue_id,
                "declared": 1,
                "resolved": 1 if valid else 0,
                "status": "resolved" if valid else "unknown_reference",
                "detail": ("红队编号在清单内" if valid else "红队编号不在清单内"),
            })
        if not row.red_team_ids:
            rows.append({
                "relation": "limitation_to_red_team",
                "left_type": TARGET_LIMITATION,
                "left_id": row.limitation_id,
                "right_type": "red_team_issue",
                "right_id": "",
                "declared": 0,
                "resolved": 0,
                "status": LIMIT_NO_LINK,
                "detail": "未引用任何红队编号",
            })
    for row in bundle.authors.get("rows", []):
        for contribution_id in row.claimed:
            declared = contribution_id not in row.declared_only
            rows.append({
                "relation": "author_to_contribution",
                "left_type": "author",
                "left_id": row.author_id,
                "right_type": TARGET_CONTRIBUTION,
                "right_id": contribution_id,
                "declared": 1,
                "resolved": 1 if declared else 0,
                "status": "consistent" if declared else AUTH_OWNERSHIP,
                "detail": ("与贡献声明一致" if declared
                           else "贡献声明未署名该作者"),
            })
    order = _as_mapping(bundle.authors.get("order"))
    for row in bundle.authors.get("rows", []):
        rows.append({
            "relation": "author_order",
            "left_type": "author",
            "left_id": row.author_id,
            "right_type": "order",
            "right_id": str(row.order),
            "declared": int(row.order),
            "resolved": 1 if order.get("permutation") else 0,
            "status": "ok" if order.get("permutation") else "order_invalid",
            "detail": "顺序号参与 1..N 置换" if order.get("permutation")
            else "顺序号存在重复/跳号/越界",
        })
    signature = _as_mapping(bundle.authors.get("signature"))
    rows.append({
        "relation": "signature_confirmation",
        "left_type": "signature",
        "left_id": _as_str(signature.get("signature_id"))
                  or SIGNATURE_FALLBACK_ID,
        "right_type": "author_order",
        "right_id": AUTHOR_ORDER_ID,
        "declared": 1 if signature.get("present") else 0,
        "resolved": 1 if signature.get("valid") else 0,
        "status": "valid" if signature.get("valid") else "invalid",
        "detail": ("；".join(_as_sequence(signature.get("problems")))
                   if signature.get("problems") else "署名确认记录合规"),
    })
    for row in bundle.decisions.get("rows", []):
        rows.append({
            "relation": "supervisor_decision",
            "left_type": "decision",
            "left_id": _as_str(row.get("decision_id"))
                      or f"{row.get('target_type')}:{row.get('target_id')}",
            "right_type": _as_str(row.get("target_type")),
            "right_id": _as_str(row.get("target_id")),
            "declared": 1,
            "resolved": 1 if row.get("state") == DEC_APPROVED else 0,
            "status": _as_str(row.get("state")),
            "detail": quote_span(row.get("rationale"), 60) or "（无理由）",
        })
    return rows


def followup_rows(bundle: ReviewBundle) -> list[dict[str, Any]]:
    return [row.to_dict() for row in bundle.followups]


def render_payload(bundle: ReviewBundle,
                   ctx: Any | None = None,
                   upstream_match: Mapping[str, Any] | None = None,
                   ) -> dict[str, Any]:
    """结构化结果：全部输入结构 + 检查行 + 意见链 + 待办 + 判据 + 指纹。"""
    parsed = bundle.parsed
    payload = {
        "step": STEP_NUM,
        "slug": SLUG,
        "mode": bundle.mode,
        "generated_at": bundle.generated_at,
        "requires_human": True,
        "synthetic": bool(parsed.synthetic),
        "notice": parsed.notice,
        "review_meta": dict(parsed.meta),
        "policy": parsed.policy.to_dict(),
        "anchors": [item.to_dict() for item in parsed.anchors],
        "evidence": [item.to_dict() for item in parsed.evidence],
        "contributions": [item.to_dict() for item in parsed.contributions],
        "limitations": [item.to_dict() for item in parsed.limitations],
        "red_team_issues": [item.to_dict() for item in parsed.red_team],
        "authors": [item.to_dict() for item in parsed.authors],
        "signature": parsed.signature.to_dict() if parsed.signature else None,
        "contribution_checks": [row.to_dict() for row in bundle.contributions],
        "limitation_checks": [row.to_dict() for row in bundle.limitations],
        "red_team_coverage": [row.to_dict() for row in bundle.coverage],
        "author_checks": [row.to_dict()
                          for row in bundle.authors.get("rows", [])],
        "author_order": dict(_as_mapping(bundle.authors.get("order"))),
        "author_matching": dict(_as_mapping(bundle.authors.get("matching"))),
        "author_conflicts": list(_as_sequence(
            bundle.authors.get("conflicts"))),
        "unowned_contributions": list(_as_sequence(
            bundle.authors.get("unowned_contributions"))),
        "shared_contributions": list(_as_sequence(
            bundle.authors.get("shared_contributions"))),
        "signature_check": dict(_as_mapping(bundle.authors.get("signature"))),
        "targets": [dict(item) for item in bundle.targets],
        "decisions": [item.to_dict() for item in bundle.ledger],
        "decision_rows": [dict(row) for row in
                          _as_sequence(bundle.decisions.get("rows"))],
        "decision_summary": {
            "pending": list(_as_sequence(bundle.decisions.get("pending"))),
            "invalid_targets": list(_as_sequence(
                bundle.decisions.get("invalid_targets"))),
            "supervisor_mismatch": list(_as_sequence(
                bundle.decisions.get("supervisor_mismatch"))),
            "non_approved": list(_as_sequence(
                bundle.decisions.get("non_approved"))),
            "counts": dict(_as_mapping(bundle.decisions.get("counts"))),
        },
        "ledger_check": dict(bundle.ledger_check),
        "followups": [row.to_dict() for row in bundle.followups],
        "summary": dict(bundle.summary),
        "criteria": [dict(row) for row in bundle.criteria],
        "upstream": [item.to_dict() for item in bundle.upstream],
        "upstream_match": dict(upstream_match or {}),
        "fingerprint_payload": bundle.fingerprint_payload,
        "fingerprint": bundle.fingerprint,
        "limits": [
            "程序只核对编号对应与覆盖关系，不判断贡献表述的学术价值",
            "覆盖判定基于显式引用，不基于文本语义；相似度只作排查线索",
            "作者顺序与共同贡献责任人由作者与导师确认，程序不代决",
            "缺终审记录的目标一律 pending，程序不默认放行",
        ],
    }
    del ctx  # 参数保留给统一渲染签名，当前口径不需要上下文
    return _json_safe(payload)


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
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


def verify_artifacts(store: Any, bundle: ReviewBundle) -> dict[str, Any]:
    """从磁盘读回产物并重算关键量；返回可写进核验记录的实测值。"""
    report: dict[str, Any] = {"checks": [], "consistent": False}
    try:
        state = io.read_json(store.resolve(ARTIFACT_JSON))
    except (FileNotFoundError, OSError, ValueError) as exc:
        report["checks"].append({"name": "json_readable", "ok": False,
                                 "detail": repr(exc)})
        return report
    report["checks"].append({"name": "json_readable", "ok": True,
                             "detail": ARTIFACT_JSON})
    contribution_rows = _as_sequence(state.get("contribution_checks"))
    coverage_rows = _as_sequence(state.get("red_team_coverage"))
    report["checks"].append({
        "name": "json_rows_match_bundle",
        "ok": (len(contribution_rows) == len(bundle.contributions)
               and len(coverage_rows) == len(bundle.coverage)),
        "detail": (f"contributions={len(contribution_rows)}"
                   f"/{len(bundle.contributions)} "
                   f"coverage={len(coverage_rows)}/{len(bundle.coverage)}"),
    })
    summary = _as_mapping(state.get("summary"))
    report["checks"].append({
        "name": "json_summary_present",
        "ok": bool(summary)
              and _as_int(summary.get("contribution_total"), -1)
              == len(bundle.contributions)
              and _as_int(summary.get("red_team_total"), -1)
              == len(bundle.coverage),
        "detail": (f"contribution_total={summary.get('contribution_total')} "
                   f"red_team_total={summary.get('red_team_total')}"),
    })
    try:
        markdown = store.read_text(ARTIFACT_MD)
    except (FileNotFoundError, OSError, UnicodeDecodeError) as exc:
        report["checks"].append({"name": "report_readable", "ok": False,
                                 "detail": repr(exc)})
        return report
    report["checks"].append({
        "name": "report_headers_complete",
        "ok": all(header in markdown for header in MD_REQUIRED_HEADERS),
        "detail": f"{len(markdown)} 字符",
    })
    blocks = parse_markdown_blocks(markdown)
    report["checks"].append({
        "name": "report_blocks_present",
        "ok": all(blocks[key] for key in ("acceptance", "contribution",
                                          "limitation", "author", "decision",
                                          "followup")),
        "detail": "六段机器可复读块齐备",
    })
    try:
        matrix_csv = io.read_csv(store.resolve(ARTIFACT_MATRIX))
    except (FileNotFoundError, OSError, ValueError) as exc:
        matrix_csv = []
        report["checks"].append({"name": "matrix_csv_readable", "ok": False,
                                 "detail": repr(exc)})
    report["checks"].append({
        "name": "matrix_csv_matches_bundle",
        "ok": len(matrix_csv) == len(correspondence_rows(bundle)),
        "detail": f"csv={len(matrix_csv)} "
                  f"recomputed={len(correspondence_rows(bundle))}",
    })
    try:
        followup_csv = io.read_csv(store.resolve(ARTIFACT_FOLLOWUPS))
    except (FileNotFoundError, OSError, ValueError) as exc:
        followup_csv = []
        report["checks"].append({"name": "followup_csv_readable", "ok": False,
                                 "detail": repr(exc)})
    report["checks"].append({
        "name": "followup_csv_matches_bundle",
        "ok": (len(followup_csv) == len(bundle.followups)
               and all(_as_str(row.get("followup_id")) == item.followup_id
                       for row, item in zip(followup_csv, bundle.followups))),
        "detail": f"csv={len(followup_csv)} bundle={len(bundle.followups)}",
    })
    report["consistent"] = all(item["ok"] for item in report["checks"])
    report["artifacts"] = {
        "report_chars": len(markdown),
        "matrix_rows": len(matrix_csv),
        "followup_rows": len(followup_csv),
        "contribution_rows": len(contribution_rows),
        "coverage_rows": len(coverage_rows),
    }
    return report


def render_verification_payload(bundle: ReviewBundle,
                                ctx: Any,
                                records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any],
                                upstream_match: Mapping[str, Any],
                                ) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "mode": _as_str(getattr(ctx, "mode", bundle.mode)),
        "generated_at": io.utc_now_iso(),
        "artifacts": [dict(item) for item in records],
        "recomputed": dict(recomputed),
        "upstream_match": dict(upstream_match),
        "artifact_total": len(records),
        "all_artifacts_consistent": bool(recomputed.get("consistent")),
        "fingerprint": bundle.fingerprint,
        "ledger_head": bundle.ledger_check.get("head", ""),
        "note": "核验只从磁盘产物重算，不复用内存对象中的判断结果",
    }


# ---------------------------------------------------------------------------
# 16. 输入装载与上游读取
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """读取研究者/导师录入的终审材料；缺文件由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise ReviewSchemaError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，收到 {type(payload).__name__}")
    return {str(key): value for key, value in payload.items()}


def summarize_upstream(view: Any, step: int, label: str,
                       artifact: str) -> tuple[UpstreamSnapshot, list[Any]]:
    """读取一个上游产物：可用则记 SHA 与条目数，不可用则记原因。"""
    path = view.path
    digest = ""
    detail = ""
    try:
        if path.is_file():
            digest = io.sha256_file(path)
        elif path.is_dir():
            digest = io.sha256_bytes(
                "".join(sorted(item.name for item in path.iterdir()))
                .encode(io.ENCODING))
    except OSError as exc:
        detail = f"SHA-256 计算失败：{exc}"
    rows: list[Any] = []
    if path.is_dir():
        for candidate in sorted(path.glob("*.jsonl")):
            try:
                rows.extend(io.read_jsonl(candidate))
            except (OSError, ValueError) as exc:
                if not detail:
                    detail = f"{candidate.name} 不可读：{exc}"
    elif path.suffix == ".jsonl":
        try:
            rows = io.read_jsonl(path)
        except (OSError, ValueError) as exc:
            if not detail:
                detail = f"{path.name} 不可读：{exc}"
    return UpstreamSnapshot(
        step=step,
        label=label,
        artifact=artifact,
        available=True,
        path=_relative_to_root(path),
        sha256=digest,
        parsed=len(rows),
        detail=detail or f"读取 {len(rows)} 条记录",
        reason="",
    ), rows


def read_upstream(ctx: Any) -> tuple[list[UpstreamSnapshot], dict[str, list[Any]]]:
    """读 087 / 078 产物；缺失不算失败，如实记 available=false + 原因。"""
    snapshots: list[UpstreamSnapshot] = []
    collected: dict[str, list[Any]] = {}
    for num, label, artifact, aux in UPSTREAM_STEPS:
        view = ctx.upstream(num, optional=True)
        if view is None:
            snapshots.append(UpstreamSnapshot(
                step=num, label=label, artifact=artifact, available=False,
                path="", sha256="", parsed=0, detail="",
                reason=f"上游 {num:03d} 产物不存在（按可选输入处理，不推断其内容）"))
            collected[str(num)] = []
            continue
        snapshot, rows = summarize_upstream(view, num, label, artifact)
        targets = [item for item in rows]
        aux_note = ""
        try:
            aux_path = view.path.parent / aux if view.path.is_file() \
                else view.path / aux
            if aux_path.is_file():
                if aux.endswith(".jsonl"):
                    targets.extend(io.read_jsonl(aux_path))
                    aux_note = aux_path.name
                elif aux.endswith(".csv"):
                    targets.extend(io.read_csv(aux_path))
                    aux_note = aux_path.name
        except (OSError, ValueError):
            targets = list(rows)
            aux_note = f"{aux} 不可读"
        collected[str(num)] = targets
        snapshots.append(replace(
            snapshot,
            parsed=len(targets),
            detail=(f"主产物 + {aux_note} 共 {len(targets)} 条"
                    if aux_note and not aux_note.endswith("不可读")
                    else (aux_note or f"读取 {len(targets)} 条记录"))))
    return snapshots, collected


def cross_check_upstream(parsed: ParsedReview,
                         upstream: Mapping[str, Sequence[Any]],
                         ) -> dict[str, Any]:
    """核对本步引用的红队编号是否在 078 清单中出现（只记录，不判失败）。"""
    local_ids = [item.issue_id for item in parsed.red_team]
    upstream_rows = _as_sequence(upstream.get("78"))
    upstream_ids = unique_preserving_order(
        canonical_id(_as_mapping(row).get("issue_id"))
        for row in upstream_rows if _as_mapping(row).get("issue_id"))
    matched = [item for item in local_ids if item in set(upstream_ids)]
    missing = [item for item in local_ids if item not in set(upstream_ids)]
    extra = [item for item in upstream_ids if item not in set(local_ids)]
    revision_rows = _as_sequence(upstream.get("87"))
    return {
        "available": bool(upstream_ids),
        "local_total": len(local_ids),
        "upstream_total": len(upstream_ids),
        "matched": matched,
        "missing": missing,
        "extra": extra,
        "matched_total": len(matched),
        "missing_total": len(missing),
        "extra_total": len(extra),
        "revision_rows": len(revision_rows),
        "note": ("核对仅按编号对齐；同一编号背后的表述是否同义须人工确认"
                 if upstream_ids else "上游红队清单不可用，未做编号对齐"),
    }


# ---------------------------------------------------------------------------
# 17. 自测材料（合成）：只在 self_test() 内使用，不进入真实计算分支
# ---------------------------------------------------------------------------


def _selftest_material() -> dict[str, Any]:
    """紧凑的合成终审材料：4 贡献 / 5 局限 / 5 红队项 / 4 作者 / 12 意见。

    数字都是"已知参考值"：贡献 4 条全部对应、红队 5 条全部覆盖、
    作者顺序 1..4 无重复、署名顺序与作者表一致（逆序数 0）、
    12 条意见覆盖 12 个受审目标，因此终审状态为 approved_records_complete。
    """
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "review_meta": {
            "review_id": "SIM-FINAL-088",
            "manuscript_version": "v0.9-sim",
            "supervisor": "导师-合成",
            "venue": "自检用虚拟 venue",
            "source_step": 87,
            "review_round": 1,
        },
        "policy": {
            "min_rationale_chars": 12,
            "min_report_chars": 3000,
            "min_statement_chars": 10,
            "duplicate_similarity_threshold": 0.82,
            "require_red_team_coverage": True,
            "require_signature": True,
            "require_all_targets_decided": True,
        },
        "gap_table": [
            {"gap_id": "GAP-01", "source_step": 5,
             "statement": "合成空白一：既有合成研究未给出可复算的分解口径。"},
            {"gap_id": "GAP-02", "source_step": 5,
             "statement": "合成空白二：合成基线缺少适用边界说明。"},
            {"gap_id": "GAP-03", "source_step": 5,
             "statement": "合成空白三：合成数据整理步骤未公开。"},
        ],
        "hypothesis_table": [
            {"hypothesis_id": "HYP-01", "linked_gap_ids": ["GAP-01"],
             "statement": "合成假设一：合成条件下方向与既有记录一致。"},
            {"hypothesis_id": "HYP-02", "linked_gap_ids": ["GAP-02"],
             "statement": "合成假设二：合成基线与主流程同口径可比。"},
        ],
        "evidence_table": [
            {"evidence_id": "SE-01", "kind": "table", "locator": "results/t1"},
            {"evidence_id": "SE-02", "kind": "figure", "locator": "results/f2"},
            {"evidence_id": "SE-03", "kind": "table", "locator": "results/t3"},
            {"evidence_id": "SE-04", "kind": "script", "locator": "artifact/s4"},
            {"evidence_id": "SE-05", "kind": "appendix", "locator": "appendix/a5"},
        ],
        "contributions": [
            {"contribution_id": "C-01", "kind": "method",
             "statement": "合成贡献一：给出合成指标的可加分解，并说明各分解项如何复算。",
             "anchor_ids": ["GAP-01"], "evidence_ids": ["SE-01"],
             "section": "results", "strength": 3,
             "author_ids": ["A-01", "A-02"]},
            {"contribution_id": "C-02", "kind": "hypothesis_test",
             "statement": "合成贡献二：在合成条件下检验合成假设一的方向并报告区间。",
             "anchor_ids": ["HYP-01"], "evidence_ids": ["SE-02"],
             "section": "results", "strength": 2, "author_ids": ["A-02"]},
            {"contribution_id": "C-03", "kind": "benchmark",
             "statement": "合成贡献三：给出合成场景下的对照基线并写明适用边界。",
             "anchor_ids": ["GAP-02", "HYP-02"], "evidence_ids": ["SE-03"],
             "section": "discussion", "strength": 3, "author_ids": ["A-03"]},
            {"contribution_id": "C-04", "kind": "artifact",
             "statement": "合成贡献四：公开合成数据整理脚本与校验规则，供第三方复跑。",
             "anchor_ids": ["GAP-03"], "evidence_ids": ["SE-04", "SE-05"],
             "section": "methods", "strength": 4,
             "author_ids": ["A-01", "A-04"]},
        ],
        "limitations": [
            {"limitation_id": "L-01",
             "statement": "合成局限一：合成样本只覆盖两个场景，外推需另行验证。",
             "red_team_ids": ["RT-01"], "severity": "high",
             "mitigation": "写明场景清单并限定适用范围。"},
            {"limitation_id": "L-02",
             "statement": "合成局限二：合成基线只在单一口径下比较，跨口径结论不成立。",
             "red_team_ids": ["RT-02"], "severity": "high",
             "mitigation": "补口径说明表并标明不可比部分。"},
            {"limitation_id": "L-03",
             "statement": "合成局限三：合成记录来自单一来源，未做第二来源核对。",
             "red_team_ids": ["RT-03"], "severity": "medium",
             "mitigation": "登记来源单一这一事实并列为后续工作。"},
            {"limitation_id": "L-04",
             "statement": "合成局限四：合成流程耗时未系统测量，效率表述只作描述。",
             "red_team_ids": ["RT-04"], "severity": "medium",
             "mitigation": "删除比较性措辞，只保留流程步骤描述。"},
            {"limitation_id": "L-05",
             "statement": "合成局限五：整理脚本依赖运行环境，环境差异可能影响复跑。",
             "red_team_ids": ["RT-05"], "severity": "low",
             "mitigation": "记录环境快照编号并在附录给出复跑步骤。"},
        ],
        "red_team_issues": [
            {"issue_id": "RT-01", "severity": "high", "section": "讨论",
             "quote": "合成结论可推广到其他场景",
             "directive": "限定适用范围或补其他场景记录。",
             "status": "resolved"},
            {"issue_id": "RT-02", "severity": "high", "section": "结果",
             "quote": "合成基线在同一口径下可比",
             "directive": "说明口径差异并删除不可比结论。",
             "status": "resolved"},
            {"issue_id": "RT-03", "severity": "medium", "section": "方法",
             "quote": "合成记录已做交叉核对",
             "directive": "如实写明单一来源或补第二来源。",
             "status": "resolved"},
            {"issue_id": "RT-04", "severity": "medium", "section": "讨论",
             "quote": "合成流程更省时",
             "directive": "删除未经测量的效率比较措辞。",
             "status": "resolved"},
            {"issue_id": "RT-05", "severity": "low", "section": "附录",
             "quote": "合成脚本可直接复跑",
             "directive": "补环境快照与复跑步骤。",
             "status": "resolved"},
        ],
        "authors": [
            {"author_id": "A-01", "name": "作者甲", "order": 1,
             "role": "first_author", "affiliation": "合成单位一",
             "corresponding": True, "signed": True,
             "claimed_contribution_ids": ["C-01", "C-04"]},
            {"author_id": "A-02", "name": "作者乙", "order": 2,
             "role": "co_author", "affiliation": "合成单位二",
             "corresponding": False, "signed": True,
             "claimed_contribution_ids": ["C-01", "C-02"]},
            {"author_id": "A-03", "name": "作者丙", "order": 3,
             "role": "co_author", "affiliation": "合成单位三",
             "corresponding": False, "signed": True,
             "claimed_contribution_ids": ["C-03"]},
            {"author_id": "A-04", "name": "作者丁", "order": 4,
             "role": "co_author", "affiliation": "合成单位一",
             "corresponding": False, "signed": True,
             "claimed_contribution_ids": ["C-04"]},
        ],
        "signature": {
            "signature_id": "SIG-01",
            "confirmed_by": "导师-合成",
            "confirmed_at": "2026-11-10T09:30:00+08:00",
            "order": ["A-01", "A-02", "A-03", "A-04"],
            "statement": "合成署名顺序与贡献声明一致，全体作者已阅读终稿。",
            "covers_all_authors": True,
            "dissenting_authors": [],
        },
        "supervisor_decisions": [
            {"decision_id": "D-01", "target_type": "contribution",
             "target_id": "C-01", "decision": "approved",
             "rationale": "贡献表述与 GAP-01 对应，证据 SE-01 可定位。",
             "issued_at": "2026-11-12T09:00:00+08:00",
             "supervisor": "导师-合成"},
            {"decision_id": "D-02", "target_type": "contribution",
             "target_id": "C-02", "decision": "approved",
             "rationale": "贡献表述与 HYP-01 对应，区间报告方式已确认。",
             "issued_at": "2026-11-12T09:05:00+08:00",
             "supervisor": "导师-合成"},
            {"decision_id": "D-03", "target_type": "contribution",
             "target_id": "C-03", "decision": "approved",
             "rationale": "两处对应关系均落地，适用边界已在贡献句内写明。",
             "issued_at": "2026-11-12T09:10:00+08:00",
             "supervisor": "导师-合成"},
            {"decision_id": "D-04", "target_type": "contribution",
             "target_id": "C-04", "decision": "approved",
             "rationale": "脚本与校验规则可复跑，证据两处均可定位。",
             "issued_at": "2026-11-12T09:15:00+08:00",
             "supervisor": "导师-合成"},
            {"decision_id": "D-05", "target_type": "limitation",
             "target_id": "L-01", "decision": "approved",
             "rationale": "覆盖 RT-01，适用范围限定写在局限句内。",
             "issued_at": "2026-11-12T09:20:00+08:00",
             "supervisor": "导师-合成"},
            {"decision_id": "D-06", "target_type": "limitation",
             "target_id": "L-02", "decision": "approved",
             "rationale": "覆盖 RT-02，口径差异以单独一张表说明。",
             "issued_at": "2026-11-12T09:25:00+08:00",
             "supervisor": "导师-合成"},
            {"decision_id": "D-07", "target_type": "limitation",
             "target_id": "L-03", "decision": "approved",
             "rationale": "覆盖 RT-03，单一来源已在方法章节登记。",
             "issued_at": "2026-11-12T09:30:00+08:00",
             "supervisor": "导师-合成"},
            {"decision_id": "D-08", "target_type": "limitation",
             "target_id": "L-04", "decision": "approved",
             "rationale": "覆盖 RT-04，比较性措辞已按建议删除。",
             "issued_at": "2026-11-12T09:35:00+08:00",
             "supervisor": "导师-合成"},
            {"decision_id": "D-09", "target_type": "limitation",
             "target_id": "L-05", "decision": "approved",
             "rationale": "覆盖 RT-05，环境快照编号已写入附录。",
             "issued_at": "2026-11-12T09:40:00+08:00",
             "supervisor": "导师-合成"},
            {"decision_id": "D-10", "target_type": "author_order",
             "target_id": "AUTHOR-ORDER", "decision": "approved",
             "rationale": "署名顺序与贡献声明一致，无重复序号。",
             "issued_at": "2026-11-12T09:45:00+08:00",
             "supervisor": "导师-合成"},
            {"decision_id": "D-11", "target_type": "signature",
             "target_id": "SIG-01", "decision": "approved",
             "rationale": "全体作者签署回执齐备，确认时间与轮次匹配。",
             "issued_at": "2026-11-12T09:50:00+08:00",
             "supervisor": "导师-合成"},
            {"decision_id": "D-12", "target_type": "manuscript",
             "target_id": "MANUSCRIPT", "decision": "approved",
             "rationale": "终稿版本与贡献、局限章节一致，可进入排版。",
             "issued_at": "2026-11-12T09:55:00+08:00",
             "supervisor": "导师-合成"},
        ],
    }


def _case(name: str, actual: Any, expected: Any) -> dict[str, Any]:
    return {
        "name": name,
        "passed": bool(actual == expected),
        "actual": actual,
        "expected": expected,
    }


def _expect_raises(name: str, exc_type: type[BaseException],
                   call: Callable[[], Any]) -> dict[str, Any]:
    actual = "no_error"
    try:
        call()
    except exc_type as exc:
        actual = type(exc).__name__
    except Exception as exc:  # noqa: BLE001 - 自测需要记录"抛错了类型"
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


def _bundle_from(payload: Mapping[str, Any]) -> ReviewBundle:
    return build_bundle(payload, mode="selftest",
                        generated_at="2026-11-16T00:00:00+00:00")


# ---------------------------------------------------------------------------
# 18. 内嵌自测：确定性用例，含已知参考值与五条分支
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件与网络。"""
    cases: list[dict[str, Any]] = []

    # ---- A. 编号归一（已知参考值） ----
    cases.append(_case("canonical_id_underscore", canonical_id("gap_1"), "GAP-01"))
    cases.append(_case("canonical_id_spaces", canonical_id(" RT-03 "), "RT-03"))
    cases.append(_case("canonical_id_three_digits",
                       canonical_id("RT-003"), "RT-03"))
    cases.append(_case("canonical_id_words",
                       canonical_id("Hypothesis 12"), "HYPOTHESIS-12"))
    cases.append(_case("canonical_id_plain_word",
                       canonical_id("author-order"), "AUTHOR-ORDER"))
    cases.append(_case("canonical_id_empty", canonical_id(""), ""))
    cases.append(_case("canonical_id_idempotent",
                       canonical_id(canonical_id("c_7")), "C-07"))

    # ---- B. 文本与集合内核（已知参考值） ----
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("normalized_edit_known",
                       normalized_edit_similarity("kitten", "sitting"),
                       round(1 - 3 / 7, 6)))
    cases.append(_case("lcs_length_known", lcs_length("ABCBDAB", "BDCABA"), 4))
    cases.append(_case("char_lcs_known",
                       char_lcs_similarity("ABCBDAB", "BDCABA"),
                       round(2 * 4 / 13, 6)))
    cases.append(_case("jaccard_known", jaccard_tokens("ab cd", "ab ef"),
                       round(1 / 3, 6)))
    cases.append(_case("jaccard_identical", jaccard_tokens("甲乙", "甲乙"), 1.0))
    cases.append(_case("char_lcs_empty_both", char_lcs_similarity("", ""), 1.0))

    # ---- C. 逆序数 / 置换 / 匹配（已知参考值） ----
    cases.append(_case("tau_identical",
                       kendall_tau(["A-01", "A-02", "A-03"],
                                   ["A-01", "A-02", "A-03"]), 0))
    cases.append(_case("tau_reversed",
                       kendall_tau(["A-01", "A-02", "A-03", "A-04"],
                                   ["A-04", "A-03", "A-02", "A-01"]), 6))
    cases.append(_case("tau_one_swap",
                       kendall_tau(["A-01", "A-02", "A-03"],
                                   ["A-02", "A-01", "A-03"]), 1))
    cases.append(_expect_raises(
        "tau_mismatched_sets", AuthorSchemaError,
        lambda: kendall_tau(["A-01"], ["A-02"])))
    cases.append(_case("inversions_empty", count_inversions([]), 0))
    cases.append(_case("inversions_known",
                       count_inversions([3, 2, 1, 0]), 6))
    cases.append(_case("order_permutation_ok",
                       order_report([1, 2, 3])["permutation"], True))
    cases.append(_case("order_permutation_dup",
                       order_report([1, 2, 2])["duplicates"], [2]))
    cases.append(_case("order_permutation_gap",
                       order_report([1, 3])["gaps"], [2]))
    cases.append(_case("order_permutation_extra",
                       order_report([1, 2, 5])["extra"], [5]))
    cases.append(_case("matching_complete",
                       bipartite_matching(
                           ["C-01", "C-02"],
                           {"C-01": ["A-01", "A-02"], "C-02": ["A-01"]})["size"],
                       2))
    cases.append(_case("matching_incomplete",
                       bipartite_matching(
                           ["C-01", "C-02"],
                           {"C-01": ["A-01"], "C-02": ["A-01"]})["size"],
                       1))
    cases.append(_case("matching_unmatched",
                       bipartite_matching(
                           ["C-01", "C-02"],
                           {"C-01": ["A-01"], "C-02": ["A-01"]})
                       ["unmatched_left"], ["C-02"]))
    cases.append(_case("coverage_missing",
                       set_coverage(["RT-01", "RT-02", "RT-03"],
                                    ["RT-01", "RT-03"])["missing"], ["RT-02"]))
    cases.append(_case("coverage_ratio",
                       set_coverage(["RT-01", "RT-02", "RT-03", "RT-04"],
                                    ["RT-01", "RT-02", "RT-04"])["ratio"],
                       0.75))
    cases.append(_case("coverage_extra",
                       set_coverage(["RT-01"], ["RT-01", "RT-09"])["extra"],
                       ["RT-09"]))
    cases.append(_case("ratio_zero_denominator", ratio_or_zero(0, 0), 0.0))
    cases.append(_case("round_half_up_known", round_half_up(2.675, 2), 2.68))
    cases.append(_case("format_number_known", format_number(1 / 3, 4), "0.3333"))
    cases.append(_case("parse_iso_valid",
                       parse_iso("2026-11-10T09:30:00+08:00") is not None, True))
    cases.append(_case("parse_iso_invalid",
                       parse_iso("not-a-time") is None, True))

    # ---- D. 数据模型往返 ----
    material = _selftest_material()
    parsed = parse_input(material)
    cases.append(_case("roundtrip_anchor",
                       GapAnchor.from_dict(parsed.anchors[0].to_dict()).to_dict(),
                       parsed.anchors[0].to_dict()))
    cases.append(_case("roundtrip_evidence",
                       EvidenceRef.from_dict(parsed.evidence[0].to_dict()).to_dict(),
                       parsed.evidence[0].to_dict()))
    cases.append(_case("roundtrip_contribution",
                       Contribution.from_dict(
                           parsed.contributions[0].to_dict()).to_dict(),
                       parsed.contributions[0].to_dict()))
    cases.append(_case("roundtrip_limitation",
                       Limitation.from_dict(
                           parsed.limitations[0].to_dict()).to_dict(),
                       parsed.limitations[0].to_dict()))
    cases.append(_case("roundtrip_red_team",
                       RedTeamIssue.from_dict(
                           parsed.red_team[0].to_dict()).to_dict(),
                       parsed.red_team[0].to_dict()))
    cases.append(_case("roundtrip_author",
                       Author.from_dict(parsed.authors[0].to_dict()).to_dict(),
                       parsed.authors[0].to_dict()))
    cases.append(_case("roundtrip_signature",
                       SignatureRecord.from_dict(
                           parsed.signature.to_dict()).to_dict(),
                       parsed.signature.to_dict()))
    cases.append(_case("roundtrip_decision",
                       SupervisorDecision.from_dict(
                           parsed.decisions[0].to_dict()).to_dict(),
                       parsed.decisions[0].to_dict()))
    cases.append(_case("roundtrip_policy",
                       ReviewPolicy.from_dict(
                           parsed.policy.to_dict()).to_dict(),
                       parsed.policy.to_dict()))

    # ---- E. 解析拒绝路径 ----
    bad_notice = _deep_copy(material)
    bad_notice["notice"] = ""
    cases.append(_expect_raises(
        "reject_synthetic_without_notice", ReviewSchemaError,
        lambda: parse_input(bad_notice)))
    cases.append(_expect_raises(
        "reject_empty_payload", ReviewSchemaError,
        lambda: parse_input({})))
    dup_contribution = _deep_copy(material)
    dup_contribution["contributions"].append(
        _deep_copy(material["contributions"][0]))
    cases.append(_expect_raises(
        "reject_duplicate_contribution", ReviewSchemaError,
        lambda: parse_input(dup_contribution)))
    bad_kind = _deep_copy(material)
    bad_kind["contributions"][0]["kind"] = "unknown_kind"
    cases.append(_expect_raises(
        "reject_unknown_contribution_kind", ContributionSchemaError,
        lambda: parse_input(bad_kind)))
    bad_decision = _deep_copy(material)
    bad_decision["supervisor_decisions"][0]["decision"] = "maybe"
    cases.append(_expect_raises(
        "reject_unknown_decision_state", DecisionSchemaError,
        lambda: parse_input(bad_decision)))
    bad_order = _deep_copy(material)
    bad_order["authors"][1]["order"] = 0
    cases.append(_expect_raises(
        "reject_zero_order", AuthorSchemaError,
        lambda: parse_input(bad_order)))
    bad_anchor = _deep_copy(material)
    bad_anchor["gap_table"][0]["anchor_kind"] = "rumour"
    cases.append(_expect_raises(
        "reject_unknown_anchor_kind", AnchorSchemaError,
        lambda: parse_input(bad_anchor)))

    # ---- F. 分支一：正常材料（全闭环） ----
    clean = _bundle_from(material)
    cases.append(_case("clean_contributions_linked",
                       clean.summary["contribution_linked"], 4))
    cases.append(_case("clean_contribution_ratio",
                       clean.summary["contribution_ratio"], 1.0))
    cases.append(_case("clean_red_team_covered",
                       clean.summary["red_team_covered"], 5))
    cases.append(_case("clean_coverage_ratio",
                       clean.summary["coverage_ratio"], 1.0))
    cases.append(_case("clean_author_order_ok",
                       clean.summary["author_order_ok"], True))
    cases.append(_case("clean_signature_valid",
                       clean.summary["signature_valid"], True))
    cases.append(_case("clean_signature_tau",
                       clean.summary["signature_tau"], 0))
    cases.append(_case("clean_decisions_approved",
                       clean.summary["decision_approved"], 12))
    cases.append(_case("clean_gate",
                       clean.summary["gate_state"], GATE_APPROVED))
    cases.append(_case("clean_followup_total", clean.summary["followup_total"], 0))
    cases.append(_case("clean_criteria_all_ok",
                       [row["ok"] for row in clean.criteria],
                       [True, True, True, True]))
    cases.append(_case("clean_ledger_ok", clean.ledger_check["ok"], True))
    cases.append(_case("clean_fingerprint_stable",
                       _bundle_from(material).fingerprint, clean.fingerprint))
    cases.append(_case("clean_markdown_headers",
                       [header in render_markdown(clean)
                        for header in MD_REQUIRED_HEADERS],
                       [True] * len(MD_REQUIRED_HEADERS)))
    cases.append(_case("clean_markdown_blocks",
                       [bool(value) for value in
                        parse_markdown_blocks(render_markdown(clean)).values()],
                       [True] * 6))

    # ---- G. 分支二：贡献无 gap 对应 ----
    unlinked = _deep_copy(material)
    unlinked["contributions"][1]["anchor_ids"] = []
    cases.append(_case("unlinked_status",
                       _bundle_from(unlinked).contributions[1].status,
                       CONTRIB_NO_ANCHOR))
    cases.append(_case("unlinked_gate",
                       _bundle_from(unlinked).summary["gate_state"],
                       GATE_BLOCKED_STRUCTURE))
    cases.append(_case("unlinked_followup_blocking",
                       [row.category for row in _bundle_from(unlinked).followups
                        if row.blocking], [CATEGORY_CONTRIBUTION]))
    unknown_anchor = _deep_copy(material)
    unknown_anchor["contributions"][0]["anchor_ids"] = ["GAP-99"]
    cases.append(_case("unknown_anchor_status",
                       _bundle_from(unknown_anchor).contributions[0].status,
                       CONTRIB_UNLINKED))
    cases.append(_case("unknown_anchor_resolved_list",
                       _bundle_from(unknown_anchor)
                       .contributions[0].unresolved_anchor_ids, ["GAP-99"]))

    # ---- H. 分支三：局限漏红队项 ----
    missing_limit = _deep_copy(material)
    missing_limit["limitations"] = missing_limit["limitations"][:4]
    cases.append(_case("missing_red_team_list",
                       _bundle_from(missing_limit).summary["red_team_uncovered"],
                       1))
    cases.append(_case("missing_red_team_id",
                       [row.issue_id for row in
                        _bundle_from(missing_limit).uncovered()],
                       ["RT-05"]))
    cases.append(_case("missing_red_team_coverage_ratio",
                       _bundle_from(missing_limit).summary["coverage_ratio"],
                       0.8))
    cases.append(_case("missing_red_team_gate",
                       _bundle_from(missing_limit).summary["gate_state"],
                       GATE_BLOCKED_STRUCTURE))
    cases.append(_case("suggestion_is_registered_limitation",
                       _bundle_from(missing_limit).uncovered()[0].suggestion_id
                       in {"L-01", "L-02", "L-03", "L-04"}, True))
    cases.append(_case("limitation_unlinked_status",
                       _bundle_from(missing_limit).limitations[0].status,
                       LIMIT_COVERED))

    # ---- I. 分支四：署名冲突 ----
    dup_claim = _deep_copy(material)
    dup_claim["authors"][2]["claimed_contribution_ids"] = ["C-03", "C-01"]
    cases.append(_case("ownership_conflict_detected",
                       _bundle_from(dup_claim)
                       .summary["author_conflict_total"] > 0, True))
    cases.append(_case("ownership_conflict_gate",
                       _bundle_from(dup_claim).summary["gate_state"],
                       GATE_BLOCKED_STRUCTURE))
    bad_sig = _deep_copy(material)
    bad_sig["signature"]["order"] = ["A-02", "A-01", "A-03", "A-04"]
    cases.append(_case("signature_tau_mismatch",
                       _bundle_from(bad_sig).summary["signature_tau"], 1))
    cases.append(_case("signature_invalid",
                       _bundle_from(bad_sig).summary["signature_valid"], False))
    unsigned = _deep_copy(material)
    unsigned["authors"][3]["signed"] = False
    cases.append(_case("unsigned_author_codes",
                       AUTH_UNSIGNED in
                       _bundle_from(unsigned).authors["rows"][3].codes, True))
    duplicate_order = _deep_copy(material)
    duplicate_order["authors"][1]["order"] = 1
    cases.append(_case("duplicate_order_permutation",
                       _bundle_from(duplicate_order)
                       .summary["author_order_ok"], False))

    # ---- J. 分支五：终审记录缺失（pending） ----
    pending = _deep_copy(material)
    pending["supervisor_decisions"] = [
        row for row in pending["supervisor_decisions"]
        if not (row["target_type"] == "signature")]
    cases.append(_case("pending_missing_signature_target",
                       [item["target_id"] for item in _bundle_from(pending).targets
                        if item["target_type"] == "signature"], ["SIG-01"]))
    cases.append(_case("pending_gate",
                       _bundle_from(pending).summary["gate_state"],
                       GATE_PENDING))
    cases.append(_case("pending_state_row",
                       [row["state"] for row in _bundle_from(pending)
                        .decisions["rows"] if row["target_id"] == "SIG-01"],
                       [DEC_PENDING]))
    cases.append(_case("pending_followup_category",
                       [row.category for row in _bundle_from(pending).followups],
                       [CATEGORY_DECISION]))

    # ---- K. 意见状态机其余分支 ----
    rejected = _deep_copy(material)
    rejected["supervisor_decisions"][0]["decision"] = "rejected"
    cases.append(_case("rejected_gate",
                       _bundle_from(rejected).summary["gate_state"],
                       GATE_REJECTED))
    needs_revision = _deep_copy(material)
    needs_revision["supervisor_decisions"][0]["decision"] = "需修改"
    cases.append(_case("needs_revision_gate",
                       _bundle_from(needs_revision).summary["gate_state"],
                       GATE_NEEDS_REVISION))
    cases.append(_case("decision_alias_parse",
                       SupervisorDecision.from_dict(
                           needs_revision["supervisor_decisions"][0]).decision,
                       DEC_NEEDS_REVISION))
    ambiguous = _deep_copy(material)
    ambiguous["supervisor_decisions"].append({
        "decision_id": "D-99", "target_type": "contribution",
        "target_id": "C-01", "decision": "rejected",
        "rationale": "同一时刻给出的另一个结论。",
        "issued_at": "2026-11-12T09:00:00+08:00",
        "supervisor": "导师-合成"})
    cases.append(_case("ambiguous_gate",
                       _bundle_from(ambiguous).summary["gate_state"],
                       GATE_PENDING))
    cases.append(_case("ambiguous_state",
                       [row["state"] for row in _bundle_from(ambiguous)
                        .decisions["rows"] if row["target_id"] == "C-01"],
                       [DEC_AMBIGUOUS]))
    invalid_target = _deep_copy(material)
    invalid_target["supervisor_decisions"].append({
        "decision_id": "D-98", "target_type": "contribution",
        "target_id": "C-77", "decision": "approved",
        "rationale": "指向未登记贡献的意见。",
        "issued_at": "2026-11-12T10:00:00+08:00",
        "supervisor": "导师-合成"})
    cases.append(_case("invalid_target_count",
                       _bundle_from(invalid_target)
                       .summary["decision_invalid"], 1))
    cases.append(_case("invalid_target_blocks_criterion",
                       _bundle_from(invalid_target).criteria[3]["ok"], False))

    # ---- L. 哈希链与产物一致性 ----
    first = _bundle_from(material)
    broken = [replace(item, rationale=item.rationale + "（被改写）")
              for item in first.ledger]
    cases.append(_case("ledger_tamper_detected",
                       verify_ledger(broken, first.genesis)["ok"], False))
    cases.append(_case("ledger_length", first.ledger_check["length"], 12))
    cases.append(_case("ledger_head_matches",
                       first.ledger_check["head"],
                       first.ledger[-1].record_hash))
    cases.append(_case("payload_json_roundtrip",
                       json.loads(io.dumps_json(
                           render_payload(first), pretty=True))["step"], 88))
    cases.append(_case("correspondence_rows_nonempty",
                       len(correspondence_rows(first)) > 0, True))
    cases.append(_case("followup_rows_empty_on_clean", followup_rows(first), []))
    cases.append(_case("criteria_names",
                       [row["criterion"] for row in first.criteria],
                       list(CRITERIA_NAMES)))
    cases.append(_case("criteria_recompute_all",
                       [recompute_criterion(row)[0] for row in first.criteria],
                       [True, True, True, True]))
    cases.append(_case("contribution_checks_count",
                       len(first.contributions), 4))
    cases.append(_case("limitation_checks_count",
                       len(first.limitations), 5))
    cases.append(_case("coverage_rows_count", len(first.coverage), 5))
    cases.append(_case("targets_count", len(first.targets), 12))
    cases.append(_case("author_rows_count",
                       len(first.authors["rows"]), 4))
    cases.append(_case("shared_contribution_list",
                       first.authors["shared_contributions"], ["C-01", "C-04"]))
    cases.append(_case("upstream_absent_is_not_failure",
                       first.upstream_available(), 0))
    return cases


# ---------------------------------------------------------------------------
# 19. 步骤类
# ---------------------------------------------------------------------------


class Step088(Step):
    """088 final_supervisor_review：导师终审的对应关系闭环与待办账本。"""

    SPEC_NUM = 88  # 与 steps_data.py 的 num=88 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把导师终审转成可校验的对应关系闭环：逐条核对贡献声明能否回指"
        "已登记的 gap 或假设、局限章节是否覆盖红队清单全部条目、作者顺序"
        "与署名确认是否一致；逐条登记终审意见并串成哈希链，缺记录如实标"
        "pending，未通过项全部进入待办。程序只核对与记账，不替导师终审。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.bundle: ReviewBundle | None = None
        self.upstream: list[UpstreamSnapshot] = []
        self.upstream_match: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        self.ctx.event("load_input", name=INPUT_NAME,
                       requires_human=True,
                       upstreams=[item[0] for item in UPSTREAM_STEPS])
        self.payload = load_input(self.ctx)
        snapshots, upstream_rows = read_upstream(self.ctx)
        self.upstream = snapshots
        config = {
            "min_rationale_chars": self.ctx.config_value(
                "final_review_min_rationale_chars", 12),
            "min_report_chars": self.ctx.config_value(
                "final_review_min_report_chars", 3000),
        }
        self.bundle = build_bundle(
            self.payload, config=config, mode=self.ctx.mode,
            generated_at=io.utc_now_iso(), upstream=snapshots)
        self.upstream_match = cross_check_upstream(self.bundle.parsed,
                                                  upstream_rows)
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        bundle = self.bundle
        if bundle is None:
            raise ReportBuildError("终审核对结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []
        written.append(store.write_csv(ARTIFACT_MATRIX,
                                       correspondence_rows(bundle),
                                       MATRIX_FIELDS))
        written.append(store.write_csv(ARTIFACT_FOLLOWUPS, followup_rows(bundle),
                                       FOLLOWUP_FIELDS))
        written.append(store.write_json(
            ARTIFACT_JSON,
            render_payload(bundle, self.ctx, self.upstream_match)))
        written.append(store.write_text(ARTIFACT_MD,
                                        render_markdown(bundle, self.ctx)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        recomputed = verify_artifacts(store, bundle)
        records: list[dict[str, Any]] = []
        for path in written:
            records.append({
                "path": path.name,
                "sha256": io.sha256_file(path),
                "size_bytes": path.stat().st_size,
            })
        self.artifact_records = list(records)
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(bundle, self.ctx, records,
                                        recomputed, self.upstream_match)))

        summary = bundle.summary
        return self.ctx.result(
            artifacts=written,
            metrics={
                "contribution_total": summary["contribution_total"],
                "contribution_linked": summary["contribution_linked"],
                "contribution_ratio": summary["contribution_ratio"],
                "anchor_unresolved_total": summary["anchor_unresolved_total"],
                "evidence_unresolved_total": summary["evidence_unresolved_total"],
                "limitation_total": summary["limitation_total"],
                "red_team_total": summary["red_team_total"],
                "red_team_covered": summary["red_team_covered"],
                "red_team_uncovered": summary["red_team_uncovered"],
                "coverage_ratio": summary["coverage_ratio"],
                "author_total": summary["author_total"],
                "author_order_ok": summary["author_order_ok"],
                "author_conflict_total": summary["author_conflict_total"],
                "author_unowned_total": summary["author_unowned_total"],
                "signature_present": summary["signature_present"],
                "signature_valid": summary["signature_valid"],
                "signature_tau": summary["signature_tau"],
                "decision_total": summary["decision_total"],
                "decision_target_total": summary["decision_target_total"],
                "decision_approved": summary["decision_approved"],
                "decision_needs_revision": summary["decision_needs_revision"],
                "decision_rejected": summary["decision_rejected"],
                "decision_pending": summary["decision_pending"],
                "decision_invalid": summary["decision_invalid"],
                "followup_total": summary["followup_total"],
                "followup_blocking": summary["followup_blocking"],
                "gate_state": summary["gate_state"],
                "criteria_failed": sum(1 for row in bundle.criteria
                                       if not row["ok"]),
                "ledger_ok": bundle.ledger_check["ok"],
                "ledger_length": bundle.ledger_check["length"],
                "upstream_available": bundle.upstream_available(),
                "upstream_matched": self.upstream_match.get("matched_total", 0),
                "upstream_missing": self.upstream_match.get("missing_total", 0),
                "requires_human_signature": True,
                "fingerprint": bundle.fingerprint,
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
            },
            note=("贡献声明、局限条目、作者与终审意见均来自录入材料；"
                  "程序核对了对应/覆盖/署名与意见完备性，但学术判断与最终"
                  "签署仍须导师本人完成，approved_records_complete 只表示"
                  "材料层面的对应关系齐备"),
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

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()

    def _checks(self) -> list[Check]:
        bundle = self.bundle
        if bundle is None:
            return [Check("bundle_built", False,
                          "终审核对结果未生成，无法核对产物", ARTIFACT_JSON)]
        state = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MD)
        policy = ReviewPolicy.from_dict(_as_mapping(state.get("policy")))
        summary = _as_mapping(state.get("summary"))
        contribution_state = [_as_mapping(item) for item in
                              _as_sequence(state.get("contributions"))]
        anchor_state = [_as_mapping(item) for item in
                        _as_sequence(state.get("anchors"))]
        evidence_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("evidence"))]
        limitation_state = [_as_mapping(item) for item in
                            _as_sequence(state.get("limitations"))]
        red_team_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("red_team_issues"))]
        author_state = [_as_mapping(item) for item in
                        _as_sequence(state.get("authors"))]
        signature_state = _as_mapping(state.get("signature"))
        decision_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("decisions"))]
        criteria_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("criteria"))]
        followup_state = [_as_mapping(item) for item in
                      _as_sequence(state.get("followups"))]
        checks: list[Check] = []

        # 1. 主产物结构完整
        present = [header for header in MD_REQUIRED_HEADERS
                   if header in markdown]
        checks.append(Check(
            name="main_report_complete",
            passed=(len(markdown) >= int(policy.min_report_chars)
                    and len(present) == len(MD_REQUIRED_HEADERS)),
            detail=(f"主产物 {len(markdown)} 字符（下限 "
                    f"{policy.min_report_chars}），必需小节 "
                    f"{len(present)}/{len(MD_REQUIRED_HEADERS)} 齐备"),
            evidence=ARTIFACT_MD))

        # 2. 贡献对应关系可由 JSON 快照重算
        contribution_rows = [Contribution.from_dict(row)
                             for row in contribution_state]
        anchors = {canonical_id(row.get("anchor_id")): GapAnchor.from_dict(row)
                   for row in anchor_state}
        evidence = {canonical_id(row.get("evidence_id")):
                    EvidenceRef.from_dict(row) for row in evidence_state}
        authors = [Author.from_dict(row) for row in author_state]
        claims = claim_index(authors)
        author_ids = [item.author_id for item in authors]
        recomputed = [check_contribution(item, anchors, evidence, claims,
                                        author_ids)
                      for item in contribution_rows]
        recorded_checks = [_as_mapping(item) for item in
                           _as_sequence(state.get("contribution_checks"))]
        mismatch = [
            item.contribution_id for item, row in
            zip(recomputed, recorded_checks)
            if item.status != _as_str(row.get("status"))
        ]
        checks.append(Check(
            name="contribution_link_recomputed",
            passed=(bool(recomputed)
                    and len(recorded_checks) == len(recomputed)
                    and not mismatch
                    and all(item.status == CONTRIB_LINKED
                            for item in recomputed)),
            detail=(f"重算 {len(recomputed)} 条贡献，全部对应完整="
                    f"{all(item.status == CONTRIB_LINKED for item in recomputed)}，"
                    f"状态不一致 {mismatch[:4] or '无'}"),
            evidence=ARTIFACT_JSON))

        # 3. 锚点与证据引用必须真实存在
        unresolved_anchor = [item for item in recomputed
                             if item.unresolved_anchor_ids]
        unresolved_evidence = [item for item in recomputed
                               if item.unresolved_evidence_ids]
        checks.append(Check(
            name="contribution_references_exist",
            passed=(not unresolved_anchor and not unresolved_evidence
                    and _as_int(summary.get("anchor_unresolved_total"), -1) == 0
                    and _as_int(summary.get("evidence_unresolved_total"), -1) == 0),
            detail=(f"锚点缺口 {len(unresolved_anchor)} 条，证据缺口 "
                    f"{len(unresolved_evidence)} 条；已登记锚点 "
                    f"{len(anchor_state)} 个、证据 {len(evidence_state)} 个"),
            evidence=ARTIFACT_MATRIX))

        # 4. 局限覆盖红队清单（差集为空）
        limitations = [Limitation.from_dict(row) for row in limitation_state]
        red_team = [RedTeamIssue.from_dict(row) for row in red_team_state]
        _limitation_checks, coverage = check_limitations(parsed_proxy(
            limitations, red_team))
        covered_ids = [row.issue_id for row in coverage
                       if row.status == RT_COVERED]
        expected_cov = set_coverage([item.issue_id for item in red_team],
                                    covered_ids)
        checks.append(Check(
            name="limitations_cover_red_team",
            passed=(bool(red_team) and expected_cov["complete"]
                    and _as_float(summary.get("coverage_ratio"), -1.0) == 1.0
                    and _as_int(summary.get("red_team_uncovered"), -1) == 0),
            detail=(f"红队清单 {len(red_team)} 条，已覆盖 {len(covered_ids)} 条，"
                    f"缺失 {expected_cov['missing'][:4] or '无'}"),
            evidence=ARTIFACT_MATRIX))

        # 5. 红队覆盖行逐条落地
        coverage_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("red_team_coverage"))]
        coverage_bad = [
            _as_str(row.get("issue_id")) for row in coverage_state
            if _as_str(row.get("status")) != RT_COVERED
            or not _as_sequence(row.get("covered_by"))
        ]
        checks.append(Check(
            name="red_team_coverage_rows_complete",
            passed=(len(coverage_state) == len(red_team) and not coverage_bad),
            detail=(f"覆盖行 {len(coverage_state)}/{len(red_team)}，"
                    f"未覆盖 {coverage_bad[:4] or '无'}"),
            evidence=ARTIFACT_JSON))

        # 6. 作者顺序为 1..N 置换
        order = order_report([item.order for item in authors])
        checks.append(Check(
            name="author_order_is_permutation",
            passed=(order["permutation"]
                    and _as_bool(summary.get("author_order_ok"))),
            detail=(f"顺序号 {order['values']}；重复 {order['duplicates']}，"
                    f"跳号 {order['gaps']}，越界 {order['extra']}"),
            evidence=ARTIFACT_MATRIX))

        # 7. 贡献归属无冲突且每条贡献有署名人
        conflicts = [item for item in recomputed
                     if item.ownership_conflicts]
        matching = bipartite_matching(
            [item.contribution_id for item in contribution_rows],
            {item.contribution_id: list(claims.get(item.contribution_id, []))
             for item in contribution_rows})
        checks.append(Check(
            name="author_contribution_consistent",
            passed=(not conflicts and matching["complete"]
                    and _as_int(summary.get("author_conflict_total"), -1) == 0
                    and _as_int(summary.get("author_unowned_total"), -1) == 0),
            detail=(f"归属冲突 {len(conflicts)} 条；匹配 "
                    f"{matching['size']}/{matching['left_total']}，"
                    f"未归属 {matching['unmatched_left'][:4] or '无'}"),
            evidence=ARTIFACT_MATRIX))

        # 8. 署名确认与作者顺序一致
        if signature_state:
            signature = SignatureRecord.from_dict(signature_state)
            declared_order = [item.author_id
                              for item in sorted(authors,
                                                 key=lambda row: (row.order,
                                                                  row.author_id))]
            tau = kendall_tau(declared_order, signature.order)
            signature_ok = (
                tau == 0
                and signature.covers_all_authors
                and not signature.dissenting_authors
                and signature.confirmed_by == _as_str(
                    _as_mapping(state.get("review_meta")).get("supervisor"))
                and all(item.signed for item in authors)
            )
        else:
            tau = None
            signature_ok = False
        checks.append(Check(
            name="signature_confirmed",
            passed=signature_ok
                   and _as_bool(summary.get("signature_valid"))
                   and summary.get("signature_tau") == 0,
            detail=(f"署名记录存在={bool(signature_state)}，顺序逆序数={tau}，"
                    f"合规={signature_ok}"),
            evidence=ARTIFACT_MD))

        # 9. 每个受审目标都有当前终审意见
        targets = review_targets(parsed_proxy_full(state))
        recorded_targets = {(canonical_id(row.get("target_type")),
                             canonical_id(row.get("target_id")))
                            for row in decision_state}
        wanted = {(canonical_id(item["target_type"]),
                   canonical_id(item["target_id"])) for item in targets}
        missing_targets = sorted(f"{t}:{i}" for t, i in wanted - recorded_targets)
        checks.append(Check(
            name="decisions_cover_all_targets",
            passed=(not missing_targets
                    and _as_int(summary.get("decision_pending"), -1) == 0),
            detail=(f"受审目标 {len(wanted)} 个，缺记录 "
                    f"{missing_targets[:4] or '无'}"),
            evidence=ARTIFACT_JSON))

        # 10. 意见状态与记录一致且计数自洽
        counts = {state_name: 0 for state_name in DEC_STATES}
        for row in decision_state:
            key = _as_str(row.get("decision"))
            counts[key] = counts.get(key, 0) + 1
        totals_ok = (counts[DEC_APPROVED] == summary.get("decision_approved")
                     and counts[DEC_REJECTED] == summary.get("decision_rejected")
                     and counts[DEC_PENDING] == summary.get("decision_pending")
                     and _as_int(summary.get("decision_total"), -1)
                     == len(decision_state))
        checks.append(Check(
            name="decision_counts_consistent",
            passed=totals_ok,
            detail=(f"记录 {len(decision_state)} 条；通过 "
                    f"{counts[DEC_APPROVED]}、驳回 {counts[DEC_REJECTED]}、"
                    f"缺记录 {counts[DEC_PENDING]}"),
            evidence=ARTIFACT_JSON))

        # 11. 未通过项全部进入待办
        non_approved = set(_as_sequence(_as_mapping(
            state.get("decision_summary")).get("non_approved")))
        followup_targets = {_as_str(row.get("target_id")) for row in followup_state}
        uncovered_followup = sorted(str(item) for item in non_approved
                                if _as_str(item) not in followup_targets
                                and _as_str(item) != "")
        checks.append(Check(
            name="followups_cover_non_approved",
            passed=(not uncovered_followup
                    and len(followup_state) == len(bundle.followups)),
            detail=(f"未通过/未审定 {len(non_approved)} 个，未进待办 "
                    f"{uncovered_followup[:4] or '无'}；待办 {len(followup_state)} 条"),
            evidence=ARTIFACT_FOLLOWUPS))

        # 12. 待办清单与 CSV 一致
        try:
            followup_csv = io.read_csv(self.store.resolve(ARTIFACT_FOLLOWUPS))
        except (FileNotFoundError, OSError, ValueError):
            followup_csv = []
        csv_ids = [_as_str(row.get("followup_id")) for row in followup_csv]
        json_ids = [_as_str(row.get("followup_id")) for row in followup_state]
        checks.append(Check(
            name="followup_table_matches_json",
            passed=(csv_ids == json_ids and len(set(csv_ids)) == len(csv_ids)),
            detail=(f"CSV {len(csv_ids)} 行 / JSON {len(json_ids)} 行，"
                    f"顺序一致={csv_ids == json_ids}"),
            evidence=ARTIFACT_FOLLOWUPS))

        # 13. 对应关系矩阵与重算一致
        try:
            matrix_csv = io.read_csv(self.store.resolve(ARTIFACT_MATRIX))
        except (FileNotFoundError, OSError, ValueError):
            matrix_csv = []
        recomputed_matrix = correspondence_rows(bundle)
        matrix_ok = (len(matrix_csv) == len(recomputed_matrix)
                     and all(_as_str(left.get("right_id"))
                             == _as_str(right.get("right_id"))
                             for left, right in zip(matrix_csv,
                                                    recomputed_matrix)))
        checks.append(Check(
            name="correspondence_matrix_recomputed",
            passed=matrix_ok and bool(matrix_csv),
            detail=(f"CSV {len(matrix_csv)} 行 / 重算 "
                    f"{len(recomputed_matrix)} 行"),
            evidence=ARTIFACT_MATRIX))

        # 14. 判据行可机械复算且本次全部满足
        criteria_bad: list[str] = []
        for row in criteria_state:
            ok, detail = recompute_criterion(row)
            if ok != bool(row.get("ok")) or not ok:
                criteria_bad.append(detail)
        checks.append(Check(
            name="acceptance_criteria_recomputable",
            passed=([_as_str(row.get("criterion")) for row in criteria_state]
                    == list(CRITERIA_NAMES)
                    and not criteria_bad),
            detail=(f"判据 {len(criteria_state)} 行，不满足/不可复算 "
                    f"{criteria_bad[:3] or '无'}"),
            evidence=ARTIFACT_JSON))

        # 15. 指纹可由载荷重算
        fingerprint_payload = state.get("fingerprint_payload")
        recomputed_fp = sha256_obj(fingerprint_payload) \
            if fingerprint_payload else ""
        checks.append(Check(
            name="fingerprint_recomputable",
            passed=(bool(recomputed_fp)
                    and recomputed_fp == _as_str(state.get("fingerprint"))
                    == bundle.fingerprint),
            detail=(f"重算 {recomputed_fp[:16]}… vs 记录 "
                    f"{_as_str(state.get('fingerprint'))[:16]}…"),
            evidence=ARTIFACT_JSON))

        # 16. 意见哈希链可复核
        ledger_records = [SupervisorDecision.from_dict(row)
                          for row in decision_state]
        ledger_check = verify_ledger(
            ledger_records, _as_str(state.get("ledger_check", {}).get("genesis"))
            or bundle.genesis)
        checks.append(Check(
            name="decision_ledger_chain_valid",
            passed=(bool(ledger_records) and ledger_check["ok"]
                    and _as_int(_as_mapping(state.get("ledger_check"))
                                .get("length"), -1) == len(ledger_records)),
            detail=(f"链长 {ledger_check['length']}，问题 "
                    f"{ledger_check['problems'][:3] or '无'}"),
            evidence=ARTIFACT_JSON))

        # 17. 内嵌自测规模与结果
        passed_cases = sum(1 for case in self.selftest_results
                           if case.get("passed"))
        checks.append(Check(
            name="module_self_test_sufficient",
            passed=(len(self.selftest_results) >= 40
                    and passed_cases == len(self.selftest_results)
                    and self.store.exists(ARTIFACT_SELFTEST)),
            detail=(f"内嵌自测 {passed_cases}/{len(self.selftest_results)} 通过，"
                    "要求 >= 40 且全过"),
            evidence=ARTIFACT_SELFTEST))

        # 18. 模式与合成声明一致
        mode = _as_str(state.get("mode")) or self.ctx.mode
        notice_present = SELFTEST_NOTICE in markdown
        checks.append(Check(
            name="mode_notice_consistent",
            passed=(notice_present if mode == "selftest" else not notice_present),
            detail=(f"模式 {mode}，合成声明="
                    f"{'存在' if notice_present else '不存在'}"),
            evidence=ARTIFACT_MD))

        # 19. 人工职责声明
        checks.append(Check(
            name="human_confirmation_disclaimer",
            passed=(self.requires_human
                    and "程序不替代导师的实际终审" in markdown
                    and "程序不生成研究内容" in markdown),
            detail="requires_human=True 且报告含两条人工职责声明",
            evidence=ARTIFACT_MD))

        # 20. 上游快照如实记录
        upstream_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("upstream"))]
        upstream_bad: list[str] = []
        for row in upstream_state:
            if row.get("available"):
                path = PROJECT_ROOT / _as_str(row.get("path"))
                if not _as_str(row.get("sha256")):
                    upstream_bad.append(f"{row.get('step')}:缺SHA")
                    continue
                if path.is_file():
                    try:
                        actual = io.sha256_file(path)
                    except OSError:
                        actual = ""
                    if actual and actual != _as_str(row.get("sha256")):
                        upstream_bad.append(f"{row.get('step')}:SHA不符")
            elif not _as_str(row.get("reason")):
                upstream_bad.append(f"{row.get('step')}:缺不可用原因")
        checks.append(Check(
            name="upstream_snapshots_truthful",
            passed=(len(upstream_state) == len(UPSTREAM_STEPS)
                    and not upstream_bad),
            detail=(f"上游 {len(upstream_state)} 个，异常 "
                    f"{upstream_bad[:4] or '无'}，可用 "
                    f"{sum(1 for row in upstream_state if row.get('available'))} 个"),
            evidence=ARTIFACT_JSON))
        return checks


# 把 JSON 快照还原成 check_limitations 需要的只读视图（避免重复解析整份输入）。
def parsed_proxy(limitations: Sequence[Limitation],
                 red_team: Sequence[RedTeamIssue]) -> Any:
    """构造只含局限与红队清单的最小视图对象。"""
    holder = type("_LimitationView", (), {})()
    holder.limitations = list(limitations)
    holder.red_team = list(red_team)
    holder.policy = ReviewPolicy()
    holder.meta = {}

    def _red_team_map() -> dict[str, RedTeamIssue]:
        return {item.issue_id: item for item in holder.red_team}

    holder.red_team_map = _red_team_map
    return holder


def parsed_proxy_full(state: Mapping[str, Any]) -> Any:
    """构造只含贡献/局限/署名与终审元信息的最小视图（供目标清单重算）。"""
    holder = type("_TargetView", (), {})()
    holder.contributions = [
        Contribution.from_dict(row)
        for row in _as_sequence(state.get("contributions"))]
    holder.limitations = [
        Limitation.from_dict(row)
        for row in _as_sequence(state.get("limitations"))]
    signature = _as_mapping(state.get("signature"))
    holder.signature = SignatureRecord.from_dict(signature) if signature else None
    meta = _as_mapping(state.get("review_meta"))
    holder.meta = dict(meta)
    holder.supervisor = lambda: normalize_space(meta.get("supervisor"))
    holder.signature_id = lambda: (
        holder.signature.signature_id if holder.signature
        else SIGNATURE_FALLBACK_ID)
    return holder


STEP_CLASS = Step088


# ---------------------------------------------------------------------------
# 20. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 088 final_supervisor_review：导师终审对应关系闭环")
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


if __name__ == "__main__":
    _sys.exit(main())
