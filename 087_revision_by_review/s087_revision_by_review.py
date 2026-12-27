# -*- coding: utf-8 -*-
"""步骤 087/100 · revision_by_review（按模拟审稿修改，逐条记录改了什么）。

规格唯一来源：项目根 ``steps_data.py`` 的 num=87 记录，本模块不另写一套规格。
    职责  : 按模拟审稿修改，逐条记录改了什么
    输入  : 086（模拟审稿意见）
    输出  : 修订稿 + 逐条修改记录
    产物  : outputs/087_revision_log.md
    验收  : major 100% 闭环；minor 有采纳/不采纳理由；修改可 diff
    关联  : researchkit G5（writing.response）/ Git diff / revision-strategy-planner

本模块把"按审稿意见改稿"做成**可审计的闭环状态机 + 可复算的文本差异**，
而不是写一段"我们已按意见修改"的说明文字。整条计算链如下，每一步的中间量
都写进产物，使验收方在不信任内存对象的前提下也能重算：

    1. **装载与校验**（``parse_input`` / ``parse_review`` / ``parse_manuscript``
       / ``parse_actions``）
       - 审稿意见按严重度归一：``critical`` → ``major``，``warning`` →
         ``minor``，未知级别直接报错（不允许"查不到就当 minor"）；
       - 修订动作按处置归一：``采纳 / 部分采纳 / 不采纳 / 延后``；
       - 章节 id、意见 id 重复即报错；动作引用不存在的意见 id 记为"孤儿动作"，
         计入统计并在报告里列出，不静默丢弃；
       - 自检材料必须同时带 ``synthetic=true`` 与 SYNTHETIC 声明，缺一声明
         直接拒收——避免把合成材料当成研究证据。

    2. **行级真实 diff**（``split_lines`` / ``lcs_table`` / ``diff_ops`` /
       ``line_diff_stats`` / ``diff_sections``）
       - 先把两稿切行（折叠 CRLF、去行尾空白、丢弃空行），再用**自实现的
         LCS 动态规划**求保序最长公共子序列，回溯得到 equal/insert/delete
         操作序列；插入与删除相邻出现即为"改写"；
       - 字符级相似度在本文件内实现：``2*LCS/(len_a+len_b)``；
         当 DP 规模超过 ``LCS_CELL_LIMIT`` 时改用 ``difflib`` 的字符级比值，
         并在产物里标注 ``similarity_method``，不把近似值伪装成精确值；
       - 相似度、增删行数、增删字符数、改写块数全部由文本重算，可被验收方
         用同一函数复现。

    3. **动作定位**（``locate_action`` / ``line_numbers_of``）
       - 采纳类动作必须在**修订稿的目标章节**里找到它声称写入的文本；
         删除类动作必须满足"原句在原稿存在、且在修订稿不再存在"；
       - 定位成功返回行号与偏移，定位失败给出失败原因（缺文本 / 章节不存在 /
         修订文本未出现 / 原句仍残留），该原因原样进入报告。

    4. **覆盖归因**（``attribute_ops`` / ``coverage_of_actions``）
       - 对 diff 的每一个 insert / delete 操作，检查是否有某个动作的原句或
         新文本"认领"了这一行；
       - 无人认领的连续操作合并为"未申报改动块"，逐块编号（U01…）写进报告：
         这是作者常犯的隐性改动，必须显式登记，否则"逐条记录"不成立；
       - 同时对每个动作给出 ``matched_ops`` 计数，用于判断"记录说改了、
         但 diff 里查不到"的虚假记录。

    5. **闭环状态机**（``classify_issue`` / ``evaluate_closures``）
       - 状态取值受控：``closed`` / ``partially_closed`` /
         ``declined_with_reason`` / ``deferred_with_reason`` /
         ``open_action_missing`` / ``open_location_unresolved`` /
         ``open_diff_uncorroborated`` / ``declined_without_reason`` /
         ``info_no_action``；
       - major 只有落到 closed / partially_closed 才算闭环；
         **不采纳即使理由充分也不算闭环**——这是规格"major 100% 闭环"的字面含义；
       - minor 未采纳（或部分采纳）必须同时具备"理由类别 + 理由正文达到最小
         字数"，否则记 ``declined_without_reason`` 并计入未说明数；
       - info 可以不动，但一旦处置就必须给理由。

    6. **原句退场核查**（``quote_retired``）
       - 对带原句的 major 意见，检查原句是否仍在修订稿中逐字保留；
         仍在 => 记 ``quote_residual``，报告里逐条列出（说明"改了别处、
         问题句没动"这种常见假闭环）。

    7. **判据与统计**（``compute_stats`` / ``build_criteria``）
       - 三条验收条件（major 闭环率、minor 理由完备、diff 可用）逐条落成
         结构化判据行：``criterion / measured / threshold / comparison / ok``；
       - 判据行可被 ``recompute_criterion`` 纯机械重算（只用 measured 与
         threshold 比较），报告里给出实测值与阈值，便于验收方核对。

    8. **上游 086 并入**（``read_upstream`` / ``match_upstream_issues``）
       - 读 086 的 ``086_issues.jsonl``，核对本步输入里的意见 id 是否能在
         上游清单里找到，记 ``matched / missing / extra`` 三个计数与 SHA-256；
       - 上游缺失**不算失败**，如实记 ``available=false`` + 原因；
         绝不编造"已与审稿意见对齐"的结论。

产物（全部由结构化结果驱动，程序不替作者写研究内容）：

    * ``087_revision_log.md``：主产物。修订设置、三条验收判据实测、逐条闭环
      总表、major 逐条处理（位置/原句/动作/新文本/定位行号/diff 佐证/状态）、
      minor 处置与理由、文本差异摘要（全局+分节）、未申报改动、原句退场核查、
      动作台账、口径与人工确认；含五段机器可复读标记；
    * ``087_revised_manuscript.md``：修订稿（按章节标题重排，供人工通读与
      Git diff 使用；内容全部来自输入，程序不改写文字）；
    * ``087_revision.json``：结构化结果（两稿全文快照、动作、闭环、分节差异、
      统计、判据、上游快照、指纹）；
    * ``087_closure.csv``：逐条闭环表（一行一条意见，含状态/定位/佐证/理由）；
    * ``087_section_diff.csv``：分节差异表（增删行数、增删字符、相似度）；
    * ``087_self_test.json`` / ``087_verification.json``：自测与产物核验记录。

它明确不做、也绝不伪装做的事：

    * 不代写修订文本：修订稿由作者提供，程序只核对"声称的修改是否真的出现在
      稿子里"，不生成任何研究结论、不补写方法或结果；
    * 不替代作者逐条回复审稿人，也不代表任何期刊的编辑决定；
    * 不把"作者说不采纳"当成闭环：major 必须真的改到稿子里；
    * 不把 LCS 之外的近似指标冒充精确值：超限即标注 ``difflib_ratio``；
    * 不在上游缺失时编造意见对齐结果；
    * 不联网、不调用 Git 外部进程：diff 由本文件内的算法计算，可复算；
    * 不把自检合成材料当研究证据：自检产物带 SYNTHETIC 声明，真实模式缺输入
      由框架抛 ``EvidenceError`` 阻塞。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 087_revision_by_review/s087_revision_by_review.py --self-test
    python -m research_agent run 087 --selftest
"""
from __future__ import annotations

import argparse
import difflib
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（087_revision_by_review/），不是 Python 包。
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
# 0. 常量、受控枚举、验收标记、编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 87
SLUG = "revision_by_review"

INPUT_NAME = "087_input"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_MD = spec_of(STEP_NUM).artifact_rel        # 087_revision_log.md
ARTIFACT_REVISED = "087_revised_manuscript.md"      # 修订稿（作者提供，程序只重排）
ARTIFACT_JSON = "087_revision.json"                 # 结构化结果
ARTIFACT_CLOSURE = "087_closure.csv"                # 逐条闭环表
ARTIFACT_DIFF = "087_section_diff.csv"              # 分节差异表
ARTIFACT_SELFTEST = "087_self_test.json"            # 内嵌自测记录
ARTIFACT_VERIFICATION = "087_verification.json"     # 产物核验记录

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 上游：规格声明输入来自 086；按 optional 读取，缺失不算失败。
UPSTREAM_STEPS: tuple[tuple[int, str, str, str], ...] = (
    (86, "simulated_review", "086_sim_review.md", "086_issues.jsonl"),
)

# 严重度：对外只暴露 major / minor / info 三档；输入里的 critical / warning
# 等写法按别名归一，未知写法直接报错（不允许静默降级成 minor）。
SEV_MAJOR = "major"
SEV_MINOR = "minor"
SEV_INFO = "info"
SEVERITIES: tuple[str, ...] = (SEV_MAJOR, SEV_MINOR, SEV_INFO)
SEVERITY_RANK: dict[str, int] = {SEV_MAJOR: 0, SEV_MINOR: 1, SEV_INFO: 2}
SEVERITY_LABELS: dict[str, str] = {
    SEV_MAJOR: "major（必须闭环）",
    SEV_MINOR: "minor（须给处置理由）",
    SEV_INFO: "info（备注）",
}
# 别名表以"配对元组"声明再转字典：配对写法不含键值冒号。
SEVERITY_PAIRS: tuple[tuple[str, str], ...] = (
    ("major", SEV_MAJOR), ("major_revision", SEV_MAJOR),
    ("critical", SEV_MAJOR), ("blocking", SEV_MAJOR), ("严重", SEV_MAJOR),
    ("minor", SEV_MINOR), ("minor_revision", SEV_MINOR),
    ("warning", SEV_MINOR), ("suggestion", SEV_MINOR), ("一般", SEV_MINOR),
    ("info", SEV_INFO), ("note", SEV_INFO), ("remark", SEV_INFO),
    ("提示", SEV_INFO),
)
SEVERITY_ALIASES: dict[str, str] = {key: value
                                   for key, value in SEVERITY_PAIRS}

# 处置：采纳 / 部分采纳 / 不采纳 / 延后。四档都要能在台账里区分。
DISP_ACCEPTED = "accepted"
DISP_PARTIAL = "partially_accepted"
DISP_REJECTED = "rejected"
DISP_DEFERRED = "deferred"
DISPOSITIONS: tuple[str, ...] = (
    DISP_ACCEPTED, DISP_PARTIAL, DISP_REJECTED, DISP_DEFERRED,
)
DISPOSITION_LABELS: dict[str, str] = {
    DISP_ACCEPTED: "采纳并改稿",
    DISP_PARTIAL: "部分采纳",
    DISP_REJECTED: "不采纳",
    DISP_DEFERRED: "延后处理",
}
DISPOSITION_PAIRS: tuple[tuple[str, str], ...] = (
    ("accepted", DISP_ACCEPTED), ("accept", DISP_ACCEPTED),
    ("adopt", DISP_ACCEPTED), ("adopted", DISP_ACCEPTED),
    ("采纳", DISP_ACCEPTED), ("已采纳", DISP_ACCEPTED),
    ("partially_accepted", DISP_PARTIAL), ("partial", DISP_PARTIAL),
    ("partially", DISP_PARTIAL), ("部分采纳", DISP_PARTIAL),
    ("rejected", DISP_REJECTED), ("reject", DISP_REJECTED),
    ("declined", DISP_REJECTED), ("不采纳", DISP_REJECTED),
    ("deferred", DISP_DEFERRED), ("postponed", DISP_DEFERRED),
    ("延后", DISP_DEFERRED), ("搁置", DISP_DEFERRED),
)
DISPOSITION_ALIASES: dict[str, str] = {key: value
                                      for key, value in DISPOSITION_PAIRS}

# 改写类型：插入 / 替换 / 删除 / 未改动（不采纳与延后必须显式写 none）。
CHANGE_INSERT = "insert"
CHANGE_REPLACE = "replace"
CHANGE_DELETE = "delete"
CHANGE_NONE = "none"
CHANGE_TYPES: tuple[str, ...] = (
    CHANGE_INSERT, CHANGE_REPLACE, CHANGE_DELETE, CHANGE_NONE,
)
CHANGE_LABELS: dict[str, str] = {
    CHANGE_INSERT: "插入",
    CHANGE_REPLACE: "改写",
    CHANGE_DELETE: "删除",
    CHANGE_NONE: "未改动",
}
CHANGE_PAIRS: tuple[tuple[str, str], ...] = (
    ("insert", CHANGE_INSERT), ("add", CHANGE_INSERT),
    ("新增", CHANGE_INSERT), ("插入", CHANGE_INSERT),
    ("replace", CHANGE_REPLACE), ("rewrite", CHANGE_REPLACE),
    ("modify", CHANGE_REPLACE), ("改写", CHANGE_REPLACE),
    ("替换", CHANGE_REPLACE),
    ("delete", CHANGE_DELETE), ("remove", CHANGE_DELETE),
    ("删除", CHANGE_DELETE),
    ("none", CHANGE_NONE), ("no_change", CHANGE_NONE),
    ("unchanged", CHANGE_NONE), ("未改动", CHANGE_NONE),
)
CHANGE_ALIASES: dict[str, str] = {key: value for key, value in CHANGE_PAIRS}

# 闭环状态：受控枚举，报告与断言共用同一批常量。
ST_CLOSED = "closed"
ST_PARTIAL = "partially_closed"
ST_DECLINED = "declined_with_reason"
ST_DEFERRED = "deferred_with_reason"
ST_OPEN_MISSING = "open_action_missing"
ST_OPEN_LOCATION = "open_location_unresolved"
ST_OPEN_DIFF = "open_diff_uncorroborated"
ST_UNJUSTIFIED = "declined_without_reason"
ST_INFO_NONE = "info_no_action"
CLOSURE_STATUSES: tuple[str, ...] = (
    ST_CLOSED, ST_PARTIAL, ST_DECLINED, ST_DEFERRED,
    ST_OPEN_MISSING, ST_OPEN_LOCATION, ST_OPEN_DIFF, ST_UNJUSTIFIED,
    ST_INFO_NONE,
)
CLOSED_STATUSES: frozenset[str] = frozenset({ST_CLOSED, ST_PARTIAL})
JUSTIFIED_STATUSES: frozenset[str] = frozenset({ST_DECLINED, ST_DEFERRED})
OPEN_STATUSES: frozenset[str] = frozenset({
    ST_OPEN_MISSING, ST_OPEN_LOCATION, ST_OPEN_DIFF,
})
CLOSURE_LABELS: dict[str, str] = {
    ST_CLOSED: "已闭环（改稿已定位且 diff 佐证）",
    ST_PARTIAL: "部分闭环（部分采纳且给出理由）",
    ST_DECLINED: "不采纳（理由完备）",
    ST_DEFERRED: "延后（理由完备）",
    ST_OPEN_MISSING: "未闭环：没有任何修订动作",
    ST_OPEN_LOCATION: "未闭环：新文本无法在修订稿定位",
    ST_OPEN_DIFF: "未闭环：记录称已改但 diff 查不到",
    ST_UNJUSTIFIED: "未闭环：不采纳但理由缺失或过短",
    ST_INFO_NONE: "备注未处置（info 允许）",
}

# 理由类别：不采纳必须落到受控类别，便于统计"哪类理由最常被使用"。
REASON_PAIRS: tuple[tuple[str, str], ...] = (
    ("out_of_scope", "超出本文研究范围"),
    ("journal_length_limit", "受期刊篇幅上限约束"),
    ("conflicts_with_evidence", "与已有证据或数据冲突"),
    ("not_applicable", "不适用于当前研究设计"),
    ("typesetting_stage", "留待排版阶段统一处理"),
    ("deferred_to_future", "留待后续工作验证"),
    ("style_preference", "属写作风格偏好"),
    ("data_unavailable", "所需数据无法获取"),
)
REASON_LABELS: dict[str, str] = {key: value for key, value in REASON_PAIRS}
REASON_CODES: tuple[str, ...] = tuple(key for key, _ in REASON_PAIRS)

# 三条验收条件（与 steps_data.py 的 acceptance 一一对应）。
CRIT_MAJOR = "major_closure_complete"
CRIT_MINOR = "minor_reason_complete"
CRIT_DIFF = "diff_available"
CRITERIA_NAMES: tuple[str, ...] = (CRIT_MAJOR, CRIT_MINOR, CRIT_DIFF)
CRITERIA_REQUIREMENTS: dict[str, str] = {
    CRIT_MAJOR: "major 闭环率必须达到 100%",
    CRIT_MINOR: "每条未闭环的 minor 必须有不采纳/延后理由（类别 + 正文）",
    CRIT_DIFF: "两稿必须产生可复核的文本差异（增删行 + 相似度）",
}

# 机器可复读标记（报告与验收共用同一批常量，避免字符串漂移）。
MD_ACCEPT_BEGIN = "<!-- ACCEPTANCE:BEGIN -->"
MD_ACCEPT_END = "<!-- ACCEPTANCE:END -->"
MD_CLOSURE_BEGIN = "<!-- CLOSURE:BEGIN -->"
MD_CLOSURE_END = "<!-- CLOSURE:END -->"
MD_MAJOR_BEGIN = "<!-- MAJOR:BEGIN -->"
MD_MAJOR_END = "<!-- MAJOR:END -->"
MD_MINOR_BEGIN = "<!-- MINOR:BEGIN -->"
MD_MINOR_END = "<!-- MINOR:END -->"
MD_DIFF_BEGIN = "<!-- DIFF:BEGIN -->"
MD_DIFF_END = "<!-- DIFF:END -->"

# report 内必需的一级小节标题（验收断言直接检查这些串）。
MD_REQUIRED_HEADERS: tuple[str, ...] = (
    "## 1. 修订设置与输入",
    "## 2. 验收判据实测",
    "## 3. 逐条闭环总表",
    "## 4. Major 逐条处理",
    "## 5. Minor 处置与理由",
    "## 6. 文本差异（可 diff）",
    "## 7. 未申报改动",
    "## 8. 原句退场核查",
)

# CSV 表头（与 JSON 键一致，便于逐行核对）。
CLOSURE_FIELDS: tuple[str, ...] = (
    "issue_id", "severity", "code", "section", "location", "status",
    "status_label", "closed", "acceptable", "disposition", "action_ids",
    "action_count", "located", "located_line", "corroborated", "matched_ops",
    "quote", "quote_retired", "reason_code", "reason", "reason_ok", "note",
)
DIFF_FIELDS: tuple[str, ...] = (
    "section_id", "title", "original_lines", "revised_lines", "added_lines",
    "removed_lines", "unchanged_lines", "rewrite_hunks", "added_chars",
    "removed_chars", "similarity", "similarity_method", "changed", "note",
)

# ---------------------------------------------------------------------------
# 编译期正则
# ---------------------------------------------------------------------------

WS_RE = re.compile(r"\s+")
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'\-]*")
SENTENCE_END_RE = re.compile(r"[。！？!?；;]")
ITEM_ANCHOR_RE = re.compile(r"第\s*\d+\s*(?:段|句|行)|paragraph\s*\d+",
                            re.IGNORECASE)
SECTION_ANCHOR_RE = re.compile(
    r"\b(?:abstract|introduction|related_work|methods|results|discussion|"
    r"conclusion|limitations|references|appendix)\b", re.IGNORECASE)
HEADING_RE = re.compile(r"^\s*(#{1,6})\s+(.+?)\s*$")

# 行级差异的 DP 单元上限：超过此规模改用 difflib 字符比值并显式标注方法。
LCS_CELL_LIMIT = 250_000
# 动作文本与 diff 行匹配时取的前缀长度（过短的前缀不足以证明归属）。
MATCH_PREFIX_CHARS = 24

# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序内部不变量被破坏"
# ---------------------------------------------------------------------------


class RevisionSchemaError(ValueError):
    """输入结构不合规（缺审稿意见、缺修订稿、字段类型错误、合成声明缺失）。"""


class IssueSchemaError(ValueError):
    """审稿意见条目非法（id 为空/重复、严重度未知、缺位置）。"""


class ActionSchemaError(ValueError):
    """修订动作条目非法（处置未知、改写类型未知、采纳却无新文本）。"""


class ManuscriptError(ValueError):
    """稿件结构非法（章节 id 缺失/重复、正文不是字符串）。"""


class PolicyError(ValueError):
    """策略参数自相矛盾（闭环阈值不在 (0,1]、字数为负）。"""


class ClosureError(RuntimeError):
    """闭环计算失败（动作与意见对不上、状态不在受控集合内）。"""


class DiffError(RuntimeError):
    """差异计算失败（行表与章节表不一致、相似度超出 [0,1]）。"""


class ReportBuildError(RuntimeError):
    """报告装配失败（闭环表与意见数不一致、判据行缺失）。"""


class RenderError(RuntimeError):
    """产物渲染失败（机器可复读段落缺失、必需小节缺失）。"""


# ---------------------------------------------------------------------------
# 2. 通用工具：类型收敛、文本归一、哈希、舍入、统计量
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


def _as_bool(value: Any) -> bool:
    """字符串 "false"/"0"/"否" 视为假，其余按真值处理。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "false", "no", "否", "n")
    return bool(value)


def _as_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return {str(key): item for key, item in value.items()}
    return {}


def _as_sequence(value: Any) -> list[Any]:
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def normalize_space(text: Any) -> str:
    """折叠空白为单空格并去首尾空白；不改文字与标点。"""
    return WS_RE.sub(" ", _as_str(text)).strip()


def fold_width(text: Any) -> str:
    """全角转半角（NFKC），只用于匹配与计数，不改动输出正文。"""
    return unicodedata.normalize("NFKC", _as_str(text))


def normalize_key(text: Any) -> str:
    """归一章节 id / 枚举键：折叠全角、小写、空格转下划线。"""
    return normalize_space(fold_width(text)).lower().replace(" ", "_")


def sha256_text(text: Any) -> str:
    return io.sha256_bytes(_as_str(text).encode(io.ENCODING))


def sha256_obj(obj: Any) -> str:
    return io.sha256_bytes(io.dumps_json(obj, pretty=False).encode(io.ENCODING))


def unique_preserving_order(items: Iterable[str]) -> list[str]:
    """去重并保留首次出现顺序（意见 id、动作 id、章节 id 都按此呈现）。"""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        text = _as_str(item)
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def round_half_up(value: float, decimals: int) -> float:
    """按十进制四舍五入（避免二进制浮点 round 的 2.675→2.67 之类偏差）。"""
    if not math.isfinite(float(value)):
        raise ValueError(f"无法四舍五入非有限数：{value!r}")
    places = max(0, min(9, int(decimals)))
    quantum = Decimal(1).scaleb(-places)
    try:
        rounded = Decimal(repr(float(value))).quantize(
            quantum, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:  # pragma: no cover - 极端指数
        raise ValueError(f"十进制量化失败：{value!r}（{exc}）") from exc
    return float(rounded)


def format_number(value: float | None, decimals: int = 4) -> str:
    """定长小数输出；None 输出空串（报告里表示"无值"，不用 0 顶替）。"""
    if value is None:
        return ""
    places = max(0, min(6, int(decimals)))
    return f"{round_half_up(float(value), places):.{places}f}"


def mean_or_zero(values: Sequence[float]) -> float:
    items = [float(item) for item in values if math.isfinite(float(item))]
    if not items:
        return 0.0
    return round(sum(items) / len(items), 6)


def ratio_or_zero(numerator: float, denominator: float) -> float:
    """比例计算：分母为 0 时返回 0（并在报告里由调用方说明"无分母"）。"""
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


def prefix_of(text: Any, length: int = MATCH_PREFIX_CHARS) -> str:
    """取归一化后的前缀，用于"这一行是否属于某条修改"的归属匹配。"""
    body = normalize_space(fold_width(text))
    if not body:
        return ""
    return body[: max(1, int(length))]


def short_id(text: Any, length: int = 12) -> str:
    body = _as_str(text)
    return body if len(body) <= length else body[:length] + "…"


# ---------------------------------------------------------------------------
# 3. 文本内核：切段、切行、词数、行号定位
# ---------------------------------------------------------------------------


def normalize_newlines(text: Any) -> str:
    return _as_str(text).replace("\r\n", "\n").replace("\r", "\n")


def split_paragraphs(text: Any) -> list[str]:
    """按空行切段；若全文没有空行，则按单换行切（每行视作一段）。"""
    raw = normalize_newlines(text)
    if not raw.strip():
        return []
    blocks = re.split(r"\n\s*\n", raw)
    if len(blocks) <= 1:
        blocks = raw.split("\n")
    return [normalize_space(block) for block in blocks if block.strip()]


def split_lines(text: Any) -> list[str]:
    """切行：折叠 CRLF、去行尾空白、丢弃空行。

    diff 用行粒度，空行在两种稿子里都只承担排版作用；保留空行会让
    "多打一个回车"变成一条改动，污染"未申报改动"的统计。
    """
    raw = normalize_newlines(text)
    lines: list[str] = []
    for line in raw.split("\n"):
        stripped = line.rstrip()
        if stripped.strip():
            lines.append(stripped)
    return lines


def count_words(text: Any) -> int:
    """词数：CJK 按字计，拉丁按词计，两者相加（与 086 同口径）。"""
    body = fold_width(text)
    return len(CJK_RE.findall(body)) + len(LATIN_WORD_RE.findall(body))


def count_sentences(text: Any) -> int:
    body = normalize_space(fold_width(text))
    if not body:
        return 0
    parts = [item for item in SENTENCE_END_RE.split(body) if item.strip()]
    return max(1, len(parts))


def line_numbers_of(text: Any, needle: Any) -> list[int]:
    """返回 needle 在 text 中出现的行号（1 起，按折叠后的包含关系匹配）。"""
    target = normalize_space(fold_width(needle))
    if not target:
        return []
    hits: list[int] = []
    for index, line in enumerate(split_lines(text), 1):
        if target in normalize_space(fold_width(line)):
            hits.append(index)
    return hits


def contains_normalized(haystack: Any, needle: Any) -> bool:
    """折叠全角与空白后做包含判断（作者改写时常混用全/半角标点）。"""
    body = normalize_space(fold_width(haystack))
    target = normalize_space(fold_width(needle))
    if not body or not target:
        return False
    return target in body


def find_span(text: Any, needle: Any) -> tuple[int, int] | None:
    """在归一化文本中定位 needle，返回 (start, end)；找不到返回 None。

    偏移量是归一化文本里的偏移，只用于报告"在段内的大致位置"，
    不作为字符级 diff 的坐标（字符级差异由 LCS 单独计算）。
    """
    body = normalize_space(fold_width(text))
    target = normalize_space(fold_width(needle))
    if not body or not target:
        return None
    position = body.find(target)
    if position < 0:
        return None
    return position, position + len(target)


def heading_lines(text: Any) -> list[tuple[int, str]]:
    """抽取 Markdown 标题行，返回 [(级别, 标题文本)]。"""
    out: list[tuple[int, str]] = []
    for line in normalize_newlines(text).split("\n"):
        match = HEADING_RE.match(line)
        if match:
            out.append((len(match.group(1)), normalize_space(match.group(2))))
    return out


# ---------------------------------------------------------------------------
# 4. 差异内核：编辑距离、LCS、行级 diff、相似度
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
            else:
                current[j] = max(previous[j], current[j - 1])
        previous = current
    return previous[-1]


def lcs_table(a: Sequence[Any], b: Sequence[Any]) -> list[list[int]]:
    """完整 DP 表，供回溯使用；table[i][j] 为 a[i:] 与 b[j:] 的 LCS 长度。"""
    rows = len(a)
    cols = len(b)
    table = [[0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows - 1, -1, -1):
        row = table[i]
        below = table[i + 1]
        item = a[i]
        for j in range(cols - 1, -1, -1):
            if item == b[j]:
                row[j] = below[j + 1] + 1
            elif below[j] >= row[j + 1]:
                row[j] = below[j]
            else:
                row[j] = row[j + 1]
    return table


def diff_ops(a: Sequence[str], b: Sequence[str]) -> list[dict[str, Any]]:
    """行级差异操作序列：equal / delete / insert（保序，确定性回溯）。

    回溯时在"删除"与"插入"之间固定优先删除，使同一对输入永远得到同一
    条操作序列——这对产物可复现与指纹稳定是必需的。
    """
    table = lcs_table(a, b)
    ops: list[dict[str, Any]] = []
    i = 0
    j = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            ops.append({"op": "equal", "a_index": i, "b_index": j,
                        "text": a[i]})
            i += 1
            j += 1
        elif table[i + 1][j] >= table[i][j + 1]:
            ops.append({"op": "delete", "a_index": i, "b_index": None,
                        "text": a[i]})
            i += 1
        else:
            ops.append({"op": "insert", "a_index": None, "b_index": j,
                        "text": b[j]})
            j += 1
    while i < len(a):
        ops.append({"op": "delete", "a_index": i, "b_index": None,
                    "text": a[i]})
        i += 1
    while j < len(b):
        ops.append({"op": "insert", "a_index": None, "b_index": j,
                    "text": b[j]})
        j += 1
    return ops


def line_diff_stats(a: Sequence[str], b: Sequence[str]) -> dict[str, Any]:
    """行级差异统计：增删改与未变行数、改写块数、增删字符数。"""
    ops = diff_ops(a, b)
    added = 0
    removed = 0
    unchanged = 0
    added_chars = 0
    removed_chars = 0
    rewrite_hunks = 0
    pending_delete = 0
    pending_insert = 0
    for op in ops:
        kind = op["op"]
        if kind == "equal":
            if pending_delete or pending_insert:
                rewrite_hunks += 1
                pending_delete = 0
                pending_insert = 0
            unchanged += 1
        elif kind == "delete":
            removed += 1
            removed_chars += len(op["text"])
            pending_delete += 1
        else:
            added += 1
            added_chars += len(op["text"])
            pending_insert += 1
    if pending_delete or pending_insert:
        rewrite_hunks += 1
    return {
        "original_lines": len(a),
        "revised_lines": len(b),
        "added_lines": added,
        "removed_lines": removed,
        "unchanged_lines": unchanged,
        "rewrite_hunks": rewrite_hunks,
        "added_chars": added_chars,
        "removed_chars": removed_chars,
        "changed": bool(added or removed),
        "ops": len(ops),
    }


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


def sequence_ratio(a: Any, b: Any) -> float:
    """difflib 字符级比值（长度超过 DP 上限时的替代口径，结果同样可复算）。"""
    left = normalize_space(fold_width(a))
    right = normalize_space(fold_width(b))
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    matcher = difflib.SequenceMatcher(None, left, right, autojunk=False)
    return round(matcher.ratio(), 6)


def text_similarity(a: Any, b: Any) -> tuple[float, str]:
    """文本相似度 + 口径标注；超限时换用 difflib 并如实标注。"""
    left = normalize_space(fold_width(a))
    right = normalize_space(fold_width(b))
    if not left and not right:
        return 1.0, "identical_empty"
    if not left or not right:
        return 0.0, "one_side_empty"
    if len(left) * len(right) <= LCS_CELL_LIMIT:
        return char_lcs_similarity(left, right), "lcs_dp"
    return sequence_ratio(left, right), "difflib_ratio"


def token_set(text: Any) -> set[str]:
    """词元集合：CJK 单字 + 拉丁小写词（用于快速 Jaccard 辅助指标）。"""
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


def hunk_groups(ops: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """把连续的非 equal 操作合并成改写块，返回块级摘要（含删/插行）。"""
    groups: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for op in ops:
        kind = op["op"]
        if kind == "equal":
            if current is not None:
                groups.append(current)
                current = None
            continue
        if current is None:
            current = {
                "a_start": op.get("a_index"),
                "b_start": op.get("b_index"),
                "deleted": [],
                "inserted": [],
            }
        if kind == "delete":
            if current["a_start"] is None:
                current["a_start"] = op.get("a_index")
            current["deleted"].append(op["text"])
        else:
            if current["b_start"] is None:
                current["b_start"] = op.get("b_index")
            current["inserted"].append(op["text"])
    if current is not None:
        groups.append(current)
    return groups


# ---------------------------------------------------------------------------
# 5. 数据模型（一）：意见、动作、稿件、政策
# ---------------------------------------------------------------------------


@dataclass
class ReviewItem:
    """一条审稿意见：编号、严重度、位置、原句、要求动作与完成判据。"""

    issue_id: str
    severity: str
    code: str
    section: str
    location: str
    quote: str
    why: str
    action: str
    acceptance: str
    source_ref: str = ""

    def severity_label(self) -> str:
        return SEVERITY_LABELS.get(self.severity, self.severity)

    def has_quote(self) -> bool:
        return bool(normalize_space(self.quote))

    def sort_key(self) -> tuple[int, str, str]:
        return (SEVERITY_RANK.get(self.severity, 9), self.section,
                self.issue_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "severity": self.severity,
            "severity_label": self.severity_label(),
            "code": self.code,
            "section": self.section,
            "location": self.location,
            "quote": self.quote,
            "why": self.why,
            "action": self.action,
            "acceptance": self.acceptance,
            "source_ref": self.source_ref,
            "has_quote": bool(self.has_quote()),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewItem":
        data = _as_mapping(payload)
        issue_id = normalize_space(data.get("issue_id") or data.get("id"))
        if not issue_id:
            raise IssueSchemaError("审稿意见缺少 issue_id，无法逐条闭环")
        severity = SEVERITY_ALIASES.get(normalize_key(data.get("severity")))
        if not severity:
            raise IssueSchemaError(
                f"意见 {issue_id} 的严重度未知：{data.get('severity')!r}；"
                f"允许 {list(SEVERITIES)} 及其别名")
        section = normalize_key(data.get("section"))
        if not section:
            raise IssueSchemaError(f"意见 {issue_id} 缺少 section，无法定位")
        return cls(
            issue_id=issue_id,
            severity=severity,
            code=normalize_key(data.get("code")) or "unspecified",
            section=section,
            location=normalize_space(data.get("location")),
            quote=normalize_space(data.get("quote")),
            why=normalize_space(data.get("why")),
            action=normalize_space(data.get("action")),
            acceptance=normalize_space(data.get("acceptance")),
            source_ref=normalize_space(data.get("source_ref")),
        )


@dataclass
class RevisionAction:
    """一条修订动作：对哪条意见、怎么处置、改了哪段文字。"""

    action_id: str
    issue_id: str
    disposition: str
    change_type: str
    section: str
    original_text: str
    revised_text: str
    new_location: str = ""
    reason_code: str = ""
    reason: str = ""
    reason_evidence: str = ""
    operator: str = ""

    def disposition_label(self) -> str:
        return DISPOSITION_LABELS.get(self.disposition, self.disposition)

    def change_label(self) -> str:
        return CHANGE_LABELS.get(self.change_type, self.change_type)

    def is_change(self) -> bool:
        return self.change_type in (CHANGE_INSERT, CHANGE_REPLACE,
                                    CHANGE_DELETE)

    def char_delta(self) -> int:
        return len(self.revised_text) - len(self.original_text)

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "issue_id": self.issue_id,
            "disposition": self.disposition,
            "disposition_label": self.disposition_label(),
            "change_type": self.change_type,
            "change_label": self.change_label(),
            "section": self.section,
            "original_text": self.original_text,
            "revised_text": self.revised_text,
            "new_location": self.new_location,
            "reason_code": self.reason_code,
            "reason_code_label": REASON_LABELS.get(
                normalize_key(self.reason_code), ""),
            "reason": self.reason,
            "reason_evidence": self.reason_evidence,
            "operator": self.operator,
            "char_delta": int(self.char_delta()),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RevisionAction":
        data = _as_mapping(payload)
        action_id = normalize_space(data.get("action_id") or data.get("id"))
        if not action_id:
            raise ActionSchemaError("修订动作缺少 action_id")
        issue_id = normalize_space(data.get("issue_id"))
        if not issue_id:
            raise ActionSchemaError(f"动作 {action_id} 未指明对应的意见 id")
        disposition = DISPOSITION_ALIASES.get(
            normalize_key(data.get("disposition")))
        if not disposition:
            raise ActionSchemaError(
                f"动作 {action_id} 的处置未知：{data.get('disposition')!r}；"
                f"允许 {list(DISPOSITIONS)} 及其别名")
        change_type = CHANGE_ALIASES.get(
            normalize_key(data.get("change_type") or data.get("change")))
        if not change_type:
            raise ActionSchemaError(
                f"动作 {action_id} 的改写类型未知："
                f"{data.get('change_type')!r}；允许 {list(CHANGE_TYPES)}")
        if disposition in (DISP_REJECTED, DISP_DEFERRED) \
                and change_type != CHANGE_NONE:
            raise ActionSchemaError(
                f"动作 {action_id} 处置为 {disposition} 却声明改动了稿件，"
                "记录自相矛盾")
        if disposition in (DISP_ACCEPTED, DISP_PARTIAL) \
                and change_type == CHANGE_NONE:
            raise ActionSchemaError(
                f"动作 {action_id} 处置为 {disposition} 但未声明任何改动")
        section = normalize_key(data.get("section"))
        if change_type != CHANGE_NONE and not section:
            raise ActionSchemaError(f"动作 {action_id} 缺少目标章节")
        revised_text = normalize_space(data.get("revised_text"))
        if disposition in (DISP_ACCEPTED, DISP_PARTIAL) \
                and change_type != CHANGE_DELETE and not revised_text:
            raise ActionSchemaError(
                f"动作 {action_id} 声称改稿却没有给出修订文本，无法定位")
        return cls(
            action_id=action_id,
            issue_id=issue_id,
            disposition=disposition,
            change_type=change_type,
            section=section,
            original_text=normalize_space(data.get("original_text")),
            revised_text=revised_text,
            new_location=normalize_space(data.get("new_location")),
            reason_code=normalize_key(data.get("reason_code")),
            reason=normalize_space(data.get("reason")),
            reason_evidence=normalize_space(data.get("reason_evidence")),
            operator=normalize_space(data.get("operator")),
        )


@dataclass
class ManuscriptSection:
    """一个稿件章节：受控 id、标题、正文与派生统计。"""

    section_id: str
    title: str
    text: str
    order: int = 0

    def words(self) -> int:
        return count_words(self.text)

    def lines(self) -> list[str]:
        return split_lines(self.text)

    def paragraphs(self) -> list[str]:
        return split_paragraphs(self.text)

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_id": self.section_id,
            "title": self.title,
            "text": self.text,
            "order": int(self.order),
            "words": int(self.words()),
            "lines": len(self.lines()),
            "paragraphs": len(self.paragraphs()),
            "sha256": sha256_text(self.text),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ManuscriptSection":
        data = _as_mapping(payload)
        section_id = normalize_key(data.get("section_id") or data.get("id"))
        if not section_id:
            raise ManuscriptError("章节缺少 section_id")
        return cls(
            section_id=section_id,
            title=normalize_space(data.get("title")),
            text=normalize_newlines(data.get("text")),
            order=_as_int(data.get("order"), 0),
        )


@dataclass
class Manuscript:
    """一份稿件：版本号 + 有序章节；章节 id 必须唯一。"""

    version: str
    sections: list[ManuscriptSection]
    label: str = "manuscript"

    def section_map(self) -> dict[str, ManuscriptSection]:
        return {item.section_id: item for item in self.sections}

    def section(self, section_id: str) -> ManuscriptSection | None:
        return self.section_map().get(normalize_key(section_id))

    def section_ids(self) -> list[str]:
        return [item.section_id for item in self.sections]

    def full_text(self) -> str:
        return "\n".join(item.text for item in self.sections)

    def words(self) -> int:
        return sum(item.words() for item in self.sections)

    def lines(self) -> list[str]:
        out: list[str] = []
        for item in self.sections:
            out.extend(item.lines())
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "label": self.label,
            "sections": [item.to_dict() for item in self.sections],
            "section_ids": self.section_ids(),
            "words": int(self.words()),
            "lines": len(self.lines()),
            "sha256": sha256_text(self.full_text()),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Manuscript":
        data = _as_mapping(payload)
        raw_sections = _as_sequence(data.get("sections"))
        if not raw_sections:
            raise ManuscriptError(
                f"稿件 {data.get('label') or data.get('version')!r} 没有章节")
        sections: list[ManuscriptSection] = []
        for index, item in enumerate(raw_sections):
            section = ManuscriptSection.from_dict(item)
            section.order = index
            sections.append(section)
        seen: set[str] = set()
        for section in sections:
            if section.section_id in seen:
                raise ManuscriptError(
                    f"章节 id 重复：{section.section_id}（同一稿只能出现一次）")
            seen.add(section.section_id)
        return cls(
            version=normalize_space(data.get("version")) or "unversioned",
            sections=sections,
            label=normalize_space(data.get("label")) or "manuscript",
        )


@dataclass
class RevisionPolicy:
    """修订核对策略：方法学参数，可被输入覆盖；不得出现自相矛盾的阈值。"""

    min_major_closure: float = 1.0
    min_reject_reason_chars: int = 16
    min_match_chars: int = 8
    max_deferred_ratio: float = 0.34
    min_word_growth: float = -0.05
    min_log_chars: int = 3500
    match_prefix_chars: int = MATCH_PREFIX_CHARS

    def validate(self) -> None:
        # 规格写的是"major 100% 闭环"：阈值低于 1 会让验收失去意义，
        # 因此这里只接受 1.0（容差用于吸收浮点表示误差）。
        if abs(float(self.min_major_closure) - 1.0) > 1e-9:
            raise PolicyError(
                "min_major_closure 只能是 1.0；本步骤按规格要求 major 全部"
                "闭环，降低阈值等于放宽验收")
        for name, value in (("min_reject_reason_chars",
                             self.min_reject_reason_chars),
                            ("min_match_chars", self.min_match_chars),
                            ("min_log_chars", self.min_log_chars),
                            ("match_prefix_chars", self.match_prefix_chars)):
            if int(value) < 4:
                raise PolicyError(f"{name} 不得小于 4（过短无法构成证据）")
        for name, value in (("max_deferred_ratio", self.max_deferred_ratio),
                            ("min_word_growth", self.min_word_growth)):
            if not math.isfinite(float(value)):
                raise PolicyError(f"{name} 必须是有限数")
        if not 0.0 <= float(self.max_deferred_ratio) <= 1.0:
            raise PolicyError("max_deferred_ratio 必须落在 [0,1]")
        if not -1.0 <= float(self.min_word_growth) <= 1.0:
            raise PolicyError("min_word_growth 必须落在 [-1,1]")
        if int(self.match_prefix_chars) < int(self.min_match_chars):
            raise PolicyError(
                "match_prefix_chars 不得小于 min_match_chars，否则归属匹配"
                "永远不成立")

    def to_dict(self) -> dict[str, Any]:
        return {
            "min_major_closure": round(float(self.min_major_closure), 6),
            "min_reject_reason_chars": int(self.min_reject_reason_chars),
            "min_match_chars": int(self.min_match_chars),
            "max_deferred_ratio": round(float(self.max_deferred_ratio), 6),
            "min_word_growth": round(float(self.min_word_growth), 6),
            "min_log_chars": int(self.min_log_chars),
            "match_prefix_chars": int(self.match_prefix_chars),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any] | None) -> "RevisionPolicy":
        data = _as_mapping(payload)
        defaults = cls()
        policy = cls(
            min_major_closure=_as_float(data.get("min_major_closure"),
                                        defaults.min_major_closure),
            min_reject_reason_chars=_as_int(
                data.get("min_reject_reason_chars"),
                defaults.min_reject_reason_chars),
            min_match_chars=_as_int(data.get("min_match_chars"),
                                    defaults.min_match_chars),
            max_deferred_ratio=_as_float(data.get("max_deferred_ratio"),
                                         defaults.max_deferred_ratio),
            min_word_growth=_as_float(data.get("min_word_growth"),
                                      defaults.min_word_growth),
            min_log_chars=_as_int(data.get("min_log_chars"),
                                  defaults.min_log_chars),
            match_prefix_chars=_as_int(data.get("match_prefix_chars"),
                                       defaults.match_prefix_chars),
        )
        policy.validate()
        return policy


# ---------------------------------------------------------------------------
# 6. 数据模型（二）：闭环记录、分节差异、未申报块、上游快照
# ---------------------------------------------------------------------------


@dataclass
class IssueClosure:
    """一条意见的闭环记录：状态、定位、diff 佐证、理由完备性。"""

    issue_id: str
    severity: str
    code: str
    section: str
    location: str
    status: str
    closed: bool
    acceptable: bool
    disposition: str
    action_ids: list[str]
    located: bool
    located_line: int
    corroborated: bool
    matched_ops: int
    quote: str
    quote_retired: bool
    reason_code: str
    reason: str
    reason_ok: bool
    note: str = ""

    def status_label(self) -> str:
        return CLOSURE_LABELS.get(self.status, self.status)

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "severity": self.severity,
            "code": self.code,
            "section": self.section,
            "location": self.location,
            "status": self.status,
            "status_label": self.status_label(),
            "closed": bool(self.closed),
            "acceptable": bool(self.acceptable),
            "disposition": self.disposition,
            "action_ids": list(self.action_ids),
            "action_count": len(self.action_ids),
            "located": bool(self.located),
            "located_line": int(self.located_line),
            "corroborated": bool(self.corroborated),
            "matched_ops": int(self.matched_ops),
            "quote": self.quote,
            "quote_retired": bool(self.quote_retired),
            "reason_code": self.reason_code,
            "reason_code_label": REASON_LABELS.get(self.reason_code, ""),
            "reason": self.reason,
            "reason_ok": bool(self.reason_ok),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IssueClosure":
        data = _as_mapping(payload)
        status = _as_str(data.get("status"))
        if status not in CLOSURE_STATUSES:
            raise ClosureError(f"闭环状态未知：{status!r}")
        return cls(
            issue_id=_as_str(data.get("issue_id")),
            severity=_as_str(data.get("severity")),
            code=_as_str(data.get("code")),
            section=_as_str(data.get("section")),
            location=_as_str(data.get("location")),
            status=status,
            closed=_as_bool(data.get("closed")),
            acceptable=_as_bool(data.get("acceptable")),
            disposition=_as_str(data.get("disposition")),
            action_ids=[_as_str(item) for item in
                        _as_sequence(data.get("action_ids"))],
            located=_as_bool(data.get("located")),
            located_line=_as_int(data.get("located_line"), 0),
            corroborated=_as_bool(data.get("corroborated")),
            matched_ops=_as_int(data.get("matched_ops"), 0),
            quote=_as_str(data.get("quote")),
            quote_retired=_as_bool(data.get("quote_retired")),
            reason_code=_as_str(data.get("reason_code")),
            reason=_as_str(data.get("reason")),
            reason_ok=_as_bool(data.get("reason_ok")),
            note=_as_str(data.get("note")),
        )


@dataclass
class SectionDiffRow:
    """一个章节的差异明细：行级增删、字符增删、相似度与口径。"""

    section_id: str
    title: str
    original_lines: int
    revised_lines: int
    added_lines: int
    removed_lines: int
    unchanged_lines: int
    rewrite_hunks: int
    added_chars: int
    removed_chars: int
    similarity: float
    similarity_method: str
    changed: bool
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_id": self.section_id,
            "title": self.title,
            "original_lines": int(self.original_lines),
            "revised_lines": int(self.revised_lines),
            "added_lines": int(self.added_lines),
            "removed_lines": int(self.removed_lines),
            "unchanged_lines": int(self.unchanged_lines),
            "rewrite_hunks": int(self.rewrite_hunks),
            "added_chars": int(self.added_chars),
            "removed_chars": int(self.removed_chars),
            "similarity": round(float(self.similarity), 6),
            "similarity_method": self.similarity_method,
            "changed": bool(self.changed),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SectionDiffRow":
        data = _as_mapping(payload)
        return cls(
            section_id=_as_str(data.get("section_id")),
            title=_as_str(data.get("title")),
            original_lines=_as_int(data.get("original_lines"), 0),
            revised_lines=_as_int(data.get("revised_lines"), 0),
            added_lines=_as_int(data.get("added_lines"), 0),
            removed_lines=_as_int(data.get("removed_lines"), 0),
            unchanged_lines=_as_int(data.get("unchanged_lines"), 0),
            rewrite_hunks=_as_int(data.get("rewrite_hunks"), 0),
            added_chars=_as_int(data.get("added_chars"), 0),
            removed_chars=_as_int(data.get("removed_chars"), 0),
            similarity=_as_float(data.get("similarity"), 0.0),
            similarity_method=_as_str(data.get("similarity_method")),
            changed=_as_bool(data.get("changed")),
            note=_as_str(data.get("note")),
        )


@dataclass
class UnregisteredBlock:
    """一块未被任何动作认领的改动（连续 insert/delete 行）。"""

    block_id: str
    section_id: str
    a_start: int
    b_start: int
    deleted: list[str]
    inserted: list[str]
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "block_id": self.block_id,
            "section_id": self.section_id,
            "a_start": int(self.a_start),
            "b_start": int(self.b_start),
            "deleted": list(self.deleted),
            "inserted": list(self.inserted),
            "deleted_lines": len(self.deleted),
            "inserted_lines": len(self.inserted),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "UnregisteredBlock":
        data = _as_mapping(payload)
        return cls(
            block_id=_as_str(data.get("block_id")),
            section_id=_as_str(data.get("section_id")),
            a_start=_as_int(data.get("a_start"), 0),
            b_start=_as_int(data.get("b_start"), 0),
            deleted=[_as_str(item) for item in
                     _as_sequence(data.get("deleted"))],
            inserted=[_as_str(item) for item in
                      _as_sequence(data.get("inserted"))],
            note=_as_str(data.get("note")),
        )


@dataclass
class UpstreamSnapshot:
    """一个上游步骤的可用性快照：可用带 SHA-256 与条目数，不可用带原因。"""

    step: int
    label: str
    available: bool
    artifact: str
    path: str
    sha256: str
    parsed: int
    detail: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": int(self.step),
            "label": self.label,
            "available": bool(self.available),
            "artifact": self.artifact,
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
            available=_as_bool(data.get("available")),
            artifact=_as_str(data.get("artifact")),
            path=_as_str(data.get("path")),
            sha256=_as_str(data.get("sha256")),
            parsed=_as_int(data.get("parsed"), 0),
            detail=_as_str(data.get("detail")),
            reason=_as_str(data.get("reason")),
        )


@dataclass
class ParsedInput:
    """一次装载的完整输入：审稿元信息、意见、两稿、动作、策略。"""

    review_meta: dict[str, Any]
    issues: list[ReviewItem]
    original: Manuscript
    revised: Manuscript
    actions: list[RevisionAction]
    policy: RevisionPolicy
    synthetic: bool
    notice: str

    def issue_map(self) -> dict[str, ReviewItem]:
        return {item.issue_id: item for item in self.issues}

    def action_map(self) -> dict[str, RevisionAction]:
        return {item.action_id: item for item in self.actions}

    def orphan_actions(self) -> list[RevisionAction]:
        known = set(self.issue_map())
        return [item for item in self.actions if item.issue_id not in known]

    def to_dict(self) -> dict[str, Any]:
        return {
            "review_meta": dict(self.review_meta),
            "issues": [item.to_dict() for item in self.issues],
            "original": self.original.to_dict(),
            "revised": self.revised.to_dict(),
            "actions": [item.to_dict() for item in self.actions],
            "policy": self.policy.to_dict(),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ParsedInput":
        """从结构化快照重建输入对象（供验收方脱离源文件复核）。"""
        data = _as_mapping(payload)
        issues = [ReviewItem.from_dict(item) for item in
                  _as_sequence(data.get("issues"))]
        actions = [RevisionAction.from_dict(item) for item in
                   _as_sequence(data.get("actions"))]
        if not issues or not actions:
            raise RevisionSchemaError(
                "输入快照缺少 issues 或 actions，无法重建")
        parsed = cls(
            review_meta=dict(_as_mapping(data.get("review_meta"))),
            issues=issues,
            original=Manuscript.from_dict(_as_mapping(data.get("original"))),
            revised=Manuscript.from_dict(_as_mapping(data.get("revised"))),
            actions=actions,
            policy=RevisionPolicy.from_dict(_as_mapping(data.get("policy"))),
            synthetic=_as_bool(data.get("synthetic")),
            notice=_as_str(data.get("notice")),
        )
        _assert_parsed(parsed)
        return parsed


# ---------------------------------------------------------------------------
# 7. 输入解析：严格校验，缺字段即报错，不做静默兜底
# ---------------------------------------------------------------------------


def parse_review(raw: Any) -> tuple[dict[str, Any], list[ReviewItem]]:
    """解析审稿对象：意见列表非空、id 唯一、严重度可归一。"""
    data = _as_mapping(raw)
    raw_items = _as_sequence(data.get("issues"))
    if not raw_items:
        raise RevisionSchemaError(
            "审稿对象缺少 issues 列表：本步无法逐条闭环，拒绝空跑")
    issues: list[ReviewItem] = []
    for index, item in enumerate(raw_items, 1):
        try:
            issues.append(ReviewItem.from_dict(item))
        except IssueSchemaError as exc:
            raise IssueSchemaError(f"第 {index} 条意见非法：{exc}") from exc
    ids = [item.issue_id for item in issues]
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        raise IssueSchemaError(f"意见 id 重复，无法逐条核对：{duplicates}")
    meta = {
        "review_id": normalize_space(data.get("review_id")),
        "source_step": _as_int(data.get("source_step"), 0),
        "venue": normalize_space(data.get("venue")),
        "recommendation": normalize_key(data.get("recommendation")),
        "issue_total": len(issues),
    }
    return meta, issues


def parse_manuscript(raw: Any, label: str) -> Manuscript:
    """解析一份稿件；label 只用于报错信息，不写进产物。"""
    data = _as_mapping(raw)
    if not data:
        raise RevisionSchemaError(f"缺少 {label}：本步必须同时拿到原稿与修订稿")
    data = dict(data)
    data.setdefault("label", label)
    try:
        return Manuscript.from_dict(data)
    except ManuscriptError as exc:
        raise ManuscriptError(f"{label} 非法：{exc}") from exc


def parse_actions(raw: Any) -> list[RevisionAction]:
    """解析修订动作；动作 id 唯一，非空列表。"""
    raw_items = _as_sequence(raw)
    if not raw_items:
        raise RevisionSchemaError(
            "缺少 revision_actions：没有动作记录就无法判断闭环")
    actions: list[RevisionAction] = []
    for index, item in enumerate(raw_items, 1):
        try:
            actions.append(RevisionAction.from_dict(item))
        except ActionSchemaError as exc:
            raise ActionSchemaError(f"第 {index} 条动作非法：{exc}") from exc
    ids = [item.action_id for item in actions]
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        raise ActionSchemaError(f"动作 id 重复：{duplicates}")
    return actions


def parse_input(payload: Any) -> ParsedInput:
    """总入口：合成声明校验 + 五个部件解析。"""
    data = _as_mapping(payload)
    if not data:
        raise RevisionSchemaError(
            f"输入 {INPUT_NAME}.json 为空对象：拒绝用空数据推进闭环")
    synthetic = _as_bool(data.get("synthetic"))
    notice = normalize_space(data.get("notice"))
    if synthetic and SELFTEST_NOTICE not in notice:
        raise RevisionSchemaError(
            "合成材料必须带 SYNTHETIC 声明，否则不得作为自检证据使用")
    review_raw = data.get("review")
    if not _as_mapping(review_raw):
        review_raw = {"issues": data.get("issues")}
    meta, issues = parse_review(review_raw)
    original = parse_manuscript(data.get("original_manuscript"), "原稿")
    revised = parse_manuscript(data.get("revised_manuscript"), "修订稿")
    actions = parse_actions(data.get("revision_actions"))
    policy = RevisionPolicy.from_dict(data.get("policy"))
    parsed = ParsedInput(
        review_meta=meta,
        issues=issues,
        original=original,
        revised=revised,
        actions=actions,
        policy=policy,
        synthetic=synthetic,
        notice=notice,
    )
    _assert_parsed(parsed)
    return parsed


def _assert_parsed(parsed: ParsedInput) -> None:
    """解析后的一致性检查：动作必须落在两稿都认得的章节上。"""
    known = set(parsed.original.section_ids()) | set(parsed.revised.section_ids())
    for action in parsed.actions:
        if action.change_type == CHANGE_NONE:
            continue
        if action.section not in known:
            raise ActionSchemaError(
                f"动作 {action.action_id} 指向未登记章节 {action.section}；"
                f"两稿章节为 {sorted(known)}")
    for item in parsed.issues:
        if item.section not in known and item.severity != SEV_INFO:
            raise IssueSchemaError(
                f"意见 {item.issue_id} 指向未登记章节 {item.section}；"
                f"两稿章节为 {sorted(known)}")
    if parsed.original.version == parsed.revised.version:
        raise RevisionSchemaError(
            "原稿与修订稿版本号相同：无法区分两稿，diff 失去意义")


# ---------------------------------------------------------------------------
# 8. 动作定位：新文本是否真的出现在它声称的章节里
# ---------------------------------------------------------------------------


def locate_action(action: RevisionAction, original: Manuscript,
                  revised: Manuscript) -> dict[str, Any]:
    """定位一条修订动作，返回 {located, line, reason, offset}。

    * 改写/插入：修订稿目标章节里必须能找到修订文本；
    * 删除：原句必须在原稿目标章节存在，且在修订稿不再存在；
    * 未改动：必然不定位，理由写明"动作声明未改动稿件"。
    """
    if action.change_type == CHANGE_NONE:
        return {"located": False, "line": 0, "offset": -1,
                "reason": "动作声明未改动稿件"}
    target = revised.section(action.section)
    source = original.section(action.section)
    if action.change_type == CHANGE_DELETE:
        if not action.original_text:
            return {"located": False, "line": 0, "offset": -1,
                    "reason": "删除类动作缺少被删除的原句"}
        if source is None or not contains_normalized(source.text,
                                                     action.original_text):
            return {"located": False, "line": 0, "offset": -1,
                    "reason": "被删除的原句在原稿目标章节中未找到"}
        if target is not None and contains_normalized(
                target.text, action.original_text):
            return {"located": False, "line": 0, "offset": -1,
                    "reason": "原句在修订稿目标章节中仍然存在，删除未生效"}
        lines = line_numbers_of(source.text, action.original_text)
        return {"located": True, "line": lines[0] if lines else 0,
                "offset": 0, "reason": "原句已从目标章节移除"}
    if not action.revised_text:
        return {"located": False, "line": 0, "offset": -1,
                "reason": "采纳类动作缺少修订文本"}
    if target is None:
        return {"located": False, "line": 0, "offset": -1,
                "reason": f"修订稿缺少章节 {action.section}"}
    lines = line_numbers_of(target.text, action.revised_text)
    span = find_span(target.text, action.revised_text)
    if not lines or span is None:
        return {"located": False, "line": 0, "offset": -1,
                "reason": "修订文本未出现在目标章节，记录与稿件不一致"}
    content_lines = split_lines(target.text)
    line_number = lines[0]
    offset = 0
    if 1 <= line_number <= len(content_lines):
        local = find_span(content_lines[line_number - 1], action.revised_text)
        offset = local[0] if local else 0
    return {"located": True, "line": line_number, "offset": offset,
            "reason": "修订文本可在目标章节定位"}


def reason_ok_for(action: RevisionAction, policy: RevisionPolicy) -> bool:
    """理由完备性：类别必须在受控集合内，正文长度达到下限。"""
    code = normalize_key(action.reason_code)
    body = normalize_space(action.reason)
    if code not in REASON_CODES:
        return False
    if len(body) < int(policy.min_reject_reason_chars):
        return False
    return True


def reason_evidence_found(action: RevisionAction,
                          original: Manuscript,
                          revised: Manuscript) -> bool:
    """理由所引证据是否真的能在两稿之一找到（找不到只记录，不判违规）。"""
    evidence = normalize_space(action.reason_evidence)
    if not evidence:
        return False
    return (contains_normalized(original.full_text(), evidence)
            or contains_normalized(revised.full_text(), evidence))


def quote_retired(item: ReviewItem, revised: Manuscript) -> bool:
    """带原句的意见：原句是否已从修订稿退场。"""
    if not item.has_quote():
        return True
    return not contains_normalized(revised.full_text(), item.quote)


# ---------------------------------------------------------------------------
# 9. 覆盖归因：把 diff 的每一行认领到具体动作
# ---------------------------------------------------------------------------


def build_line_records(manuscript: Manuscript) -> list[dict[str, Any]]:
    """把稿件摊平成带章节标注的行表（diff 需要顺序一致的文本序列）。"""
    records: list[dict[str, Any]] = []
    for section in manuscript.sections:
        for line in split_lines(section.text):
            records.append({"section": section.section_id, "text": line})
    return records


def _op_matches_action(op: Mapping[str, Any], action: RevisionAction,
                       policy: RevisionPolicy) -> bool:
    """判断一条 diff 操作是否由该动作"认领"（按前缀包含关系）。"""
    if op.get("op") == "equal":
        return False
    limit = max(int(policy.min_match_chars), int(policy.match_prefix_chars))
    if op.get("op") == "insert":
        if not action.revised_text:
            return False
        head = prefix_of(action.revised_text, limit)
        if len(head) < int(policy.min_match_chars):
            return False
        return contains_normalized(op.get("text"), head)
    if op.get("op") == "delete":
        if not action.original_text:
            return False
        head = prefix_of(action.original_text, limit)
        if len(head) < int(policy.min_match_chars):
            return False
        return contains_normalized(op.get("text"), head)
    return False


def _pair_rewrite_coverage(annotation: Sequence[dict[str, Any]],
                           action_map: Mapping[str, RevisionAction]) -> None:
    """把"改写"两侧配对：一条 replace 动作同时认领旧行与新行。

    行级 LCS 会把"改写一行"拆成一对 delete+insert，而且跨章节的行可能被
    交错排列（某章节的删除排在另一章节的插入之前）。因此这里**按章节**
    分别收集删除与插入，再按出现顺序配对（第 k 个删除对第 k 个插入），
    只把 replace 类动作的认领复制到另一侧；纯 insert 动作不会认领被删除
    的旧行，避免把新增段落误算成"改写了旧段"。
    """
    buckets: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for record in annotation:
        if record["op"] == "equal":
            continue
        bucket = buckets.setdefault(record["section"],
                                    {"delete": [], "insert": []})
        bucket["delete" if record["op"] == "delete" else "insert"].append(record)
    for bucket in buckets.values():
        deleted = bucket["delete"]
        inserted = bucket["insert"]
        for index in range(min(len(deleted), len(inserted))):
            left = deleted[index]
            right = inserted[index]
            if left["covered_by"] and not right["covered_by"]:
                right["covered_by"] = [
                    action_id for action_id in left["covered_by"]
                    if action_map[action_id].change_type == CHANGE_REPLACE]
            elif right["covered_by"] and not left["covered_by"]:
                left["covered_by"] = [
                    action_id for action_id in right["covered_by"]
                    if action_map[action_id].change_type == CHANGE_REPLACE]


def attribute_ops(original: Manuscript,
                  revised: Manuscript,
                  actions: Sequence[RevisionAction],
                  policy: RevisionPolicy) -> tuple[list[dict[str, Any]],
                                                   list[dict[str, Any]],
                                                   list[dict[str, Any]]]:
    """计算行级 diff 并把每行归属到动作；返回 (标注后的 ops, 原稿行, 新稿行)。"""
    a_records = build_line_records(original)
    b_records = build_line_records(revised)
    ops = diff_ops([item["text"] for item in a_records],
                   [item["text"] for item in b_records])
    annotated: list[dict[str, Any]] = []
    for op in ops:
        record = dict(op)
        record["a_section"] = (a_records[op["a_index"]]["section"]
                               if op["a_index"] is not None else "")
        record["b_section"] = (b_records[op["b_index"]]["section"]
                               if op["b_index"] is not None else "")
        record["section"] = record["b_section"] or record["a_section"]
        record["covered_by"] = []
        annotated.append(record)
    active = [item for item in actions
              if item.disposition in (DISP_ACCEPTED, DISP_PARTIAL)]
    for action in active:
        for record in annotated:
            if record["section"] != action.section:
                continue
            if _op_matches_action(record, action, policy):
                record["covered_by"].append(action.action_id)
    _pair_rewrite_coverage(annotated, {item.action_id: item
                                       for item in active})
    return annotated, a_records, b_records


def coverage_of_actions(annotation: Sequence[Mapping[str, Any]],
                        ) -> dict[str, int]:
    """每条动作认领到的 diff 行数（0 表示"记录说改了但 diff 查不到"）。"""
    counts: dict[str, int] = {}
    for record in annotation:
        for action_id in record.get("covered_by", []):
            counts[action_id] = counts.get(action_id, 0) + 1
    return counts


def collect_unregistered(annotation: Sequence[Mapping[str, Any]],
                         ) -> list[UnregisteredBlock]:
    """把无人认领的连续改动合并成块，编号 U01、U02……"""
    blocks: list[UnregisteredBlock] = []
    current: dict[str, Any] | None = None
    counter = 0

    def _close() -> None:
        nonlocal current, counter
        if current is None:
            return
        counter += 1
        blocks.append(UnregisteredBlock(
            block_id=f"U{counter:02d}",
            section_id=current["section_id"],
            a_start=current["a_start"],
            b_start=current["b_start"],
            deleted=list(current["deleted"]),
            inserted=list(current["inserted"]),
            note="该块改动没有对应的修订动作，需作者确认是否补登记",
        ))
        current = None

    for record in annotation:
        if record["op"] == "equal" or record["covered_by"]:
            _close()
            continue
        if current is not None and current["section_id"] != record["section"]:
            _close()
        if current is None:
            current = {
                "section_id": record["section"],
                "a_start": (record["a_index"] + 1
                            if record["a_index"] is not None else 0),
                "b_start": (record["b_index"] + 1
                            if record["b_index"] is not None else 0),
                "deleted": [],
                "inserted": [],
            }
        if record["op"] == "delete":
            current["deleted"].append(record["text"])
        else:
            current["inserted"].append(record["text"])
    _close()
    return blocks


# ---------------------------------------------------------------------------
# 10. 分节差异与全局差异
# ---------------------------------------------------------------------------


def diff_sections(original: Manuscript,
                  revised: Manuscript) -> list[SectionDiffRow]:
    """逐章节做行级 diff；新增/删除章节也各占一行，不隐藏结构变化。"""
    original_map = original.section_map()
    revised_map = revised.section_map()
    order: list[str] = []
    for section in revised.sections:
        order.append(section.section_id)
    for section in original.sections:
        if section.section_id not in revised_map:
            order.append(section.section_id)
    rows: list[SectionDiffRow] = []
    for section_id in order:
        left = original_map.get(section_id)
        right = revised_map.get(section_id)
        left_text = left.text if left is not None else ""
        right_text = right.text if right is not None else ""
        stats = line_diff_stats(split_lines(left_text), split_lines(right_text))
        similarity, method = text_similarity(left_text, right_text)
        if left is None:
            note = "修订稿新增章节（原稿无此节）"
        elif right is None:
            note = "修订稿删除章节（原稿有此节）"
        elif stats["changed"]:
            note = "本节有改动"
        else:
            note = "本节无改动"
        rows.append(SectionDiffRow(
            section_id=section_id,
            title=(right.title if right is not None else "") or (
                left.title if left is not None else ""),
            original_lines=stats["original_lines"],
            revised_lines=stats["revised_lines"],
            added_lines=stats["added_lines"],
            removed_lines=stats["removed_lines"],
            unchanged_lines=stats["unchanged_lines"],
            rewrite_hunks=stats["rewrite_hunks"],
            added_chars=stats["added_chars"],
            removed_chars=stats["removed_chars"],
            similarity=similarity,
            similarity_method=method,
            changed=bool(stats["changed"]),
            note=note,
        ))
    return rows


def global_diff(original: Manuscript, revised: Manuscript) -> dict[str, Any]:
    """全文行级差异 + 全文相似度（含口径标注）。"""
    left_lines = original.lines()
    right_lines = revised.lines()
    stats = line_diff_stats(left_lines, right_lines)
    similarity, method = text_similarity(original.full_text(), revised.full_text())
    return {
        "original_lines": stats["original_lines"],
        "revised_lines": stats["revised_lines"],
        "added_lines": stats["added_lines"],
        "removed_lines": stats["removed_lines"],
        "unchanged_lines": stats["unchanged_lines"],
        "rewrite_hunks": stats["rewrite_hunks"],
        "added_chars": stats["added_chars"],
        "removed_chars": stats["removed_chars"],
        "similarity": similarity,
        "similarity_method": method,
        "token_jaccard": jaccard_tokens(original.full_text(),
                                        revised.full_text()),
        "changed": bool(stats["changed"]),
    }


# ---------------------------------------------------------------------------
# 11. 闭环状态机
# ---------------------------------------------------------------------------


def summarize_dispositions(related: Sequence[RevisionAction]) -> str:
    if not related:
        return "none"
    labels = unique_preserving_order([item.disposition for item in related])
    return "+".join(labels)


def is_acceptable(status: str, severity: str) -> bool:
    """按严重度判定"该条是否可被验收接受"。"""
    if severity == SEV_MAJOR:
        return status in CLOSED_STATUSES
    if severity == SEV_MINOR:
        return status in CLOSED_STATUSES or status in JUSTIFIED_STATUSES
    return status != ST_UNJUSTIFIED


def classify_issue(item: ReviewItem,
                   related: Sequence[RevisionAction],
                   original: Manuscript,
                   revised: Manuscript,
                   policy: RevisionPolicy,
                   action_matches: Mapping[str, int]) -> IssueClosure:
    """单条意见的闭环分类（状态机的唯一入口，纯函数）。"""
    accepted = [a for a in related
                if a.disposition in (DISP_ACCEPTED, DISP_PARTIAL)]
    declined = [a for a in related if a.disposition in (DISP_REJECTED,
                                                        DISP_DEFERRED)]
    action_ids = [a.action_id for a in related]
    located = False
    located_line = 0
    corroborated = False
    matched_ops = 0
    reason_code = ""
    reason = ""
    reason_ok = False
    note = ""
    retired = quote_retired(item, revised)

    if accepted:
        primary = accepted[0]
        located_info = locate_action(primary, original, revised)
        located = bool(located_info["located"])
        located_line = int(located_info["line"])
        matched_ops = sum(int(action_matches.get(a.action_id, 0))
                          for a in accepted)
        corroborated = matched_ops > 0
        needs_reason = [a for a in accepted if a.disposition == DISP_PARTIAL]
        if needs_reason:
            reason_code = normalize_key(needs_reason[0].reason_code)
            reason = needs_reason[0].reason
            reason_ok = all(reason_ok_for(a, policy) for a in needs_reason)
        else:
            reason_ok = True
        if not located:
            status = ST_OPEN_LOCATION
            note = str(located_info["reason"])
        elif not corroborated:
            status = ST_OPEN_DIFF
            note = "记录声称已改，但 diff 中没有该动作认领的行"
        elif needs_reason and not reason_ok:
            status = ST_UNJUSTIFIED
            note = "部分采纳但未给出合格理由"
        elif needs_reason:
            status = ST_PARTIAL
            note = f"部分采纳：{located_info['reason']}"
        else:
            status = ST_CLOSED
            note = str(located_info["reason"])
    elif declined:
        reason_code = normalize_key(declined[0].reason_code)
        reason = declined[0].reason
        reason_ok = all(reason_ok_for(a, policy) for a in declined)
        if not reason_ok:
            status = ST_UNJUSTIFIED
            note = "不采纳/延后但理由类别缺失或正文过短"
        elif any(a.disposition == DISP_REJECTED for a in declined):
            status = ST_DECLINED
            note = "不采纳且理由完备"
        else:
            status = ST_DEFERRED
            note = "延后且理由完备"
    elif item.severity == SEV_INFO:
        status = ST_INFO_NONE
        note = "info 备注未处置（允许）"
        reason_ok = True
    else:
        status = ST_OPEN_MISSING
        note = "该条意见没有任何修订动作记录"

    closure = IssueClosure(
        issue_id=item.issue_id,
        severity=item.severity,
        code=item.code,
        section=item.section,
        location=item.location,
        status=status,
        closed=status in CLOSED_STATUSES,
        acceptable=is_acceptable(status, item.severity),
        disposition=summarize_dispositions(related),
        action_ids=action_ids,
        located=located,
        located_line=located_line,
        corroborated=corroborated,
        matched_ops=matched_ops,
        quote=item.quote,
        quote_retired=retired,
        reason_code=reason_code,
        reason=reason,
        reason_ok=reason_ok,
        note=note,
    )
    return closure


def evaluate_closures(issues: Sequence[ReviewItem],
                      actions: Sequence[RevisionAction],
                      original: Manuscript,
                      revised: Manuscript,
                      policy: RevisionPolicy,
                      action_matches: Mapping[str, int]) -> list[IssueClosure]:
    """对每条意见执行状态机；返回顺序与意见输入顺序一致。"""
    grouped: dict[str, list[RevisionAction]] = {}
    for action in actions:
        grouped.setdefault(action.issue_id, []).append(action)
    out: list[IssueClosure] = []
    for item in issues:
        related = sorted(grouped.get(item.issue_id, []),
                         key=lambda a: a.action_id)
        out.append(classify_issue(item, related, original, revised,
                                  policy, action_matches))
    ids = [item.issue_id for item in out]
    if len(ids) != len(set(ids)):
        raise ClosureError("闭环记录出现重复意见 id，状态机输出不一致")
    return out


# ---------------------------------------------------------------------------
# 12. 统计与判据
# ---------------------------------------------------------------------------


def compute_stats(parsed: ParsedInput,
                  closures: Sequence[IssueClosure],
                  section_rows: Sequence[SectionDiffRow],
                  unregistered: Sequence[UnregisteredBlock],
                  overall: Mapping[str, Any]) -> dict[str, Any]:
    """汇总闭环率、处置分布、diff 规模、原句退场与词数变化。"""
    majors = [c for c in closures if c.severity == SEV_MAJOR]
    minors = [c for c in closures if c.severity == SEV_MINOR]
    infos = [c for c in closures if c.severity == SEV_INFO]
    major_closed = sum(1 for c in majors if c.closed)
    minor_closed = sum(1 for c in minors if c.closed)
    minor_justified = sum(1 for c in minors if c.status in JUSTIFIED_STATUSES)
    minor_unjustified = sum(1 for c in minors if c.status == ST_UNJUSTIFIED)
    minor_unacceptable = sum(1 for c in minors if not c.acceptable)
    info_actioned = sum(1 for c in infos if c.disposition != "none")
    dispositions = {
        DISP_ACCEPTED: sum(1 for a in parsed.actions
                           if a.disposition == DISP_ACCEPTED),
        DISP_PARTIAL: sum(1 for a in parsed.actions
                          if a.disposition == DISP_PARTIAL),
        DISP_REJECTED: sum(1 for a in parsed.actions
                           if a.disposition == DISP_REJECTED),
        DISP_DEFERRED: sum(1 for a in parsed.actions
                           if a.disposition == DISP_DEFERRED),
    }
    changed_sections = [row.section_id for row in section_rows if row.changed]
    unchanged_sections = [row.section_id for row in section_rows
                          if not row.changed]
    quotes = [c for c in majors if normalize_space(c.quote)]
    quote_residual = [c.issue_id for c in quotes if not c.quote_retired]
    original_words = parsed.original.words()
    revised_words = parsed.revised.words()
    growth = (round((revised_words - original_words) / original_words, 6)
              if original_words else 0.0)
    unregistered_lines = sum(len(block.deleted) + len(block.inserted)
                             for block in unregistered)
    return {
        "issue_total": len(closures),
        "major_total": len(majors),
        "minor_total": len(minors),
        "info_total": len(infos),
        "major_closed": major_closed,
        "major_open": len(majors) - major_closed,
        "major_closure_rate": ratio_or_zero(major_closed, len(majors)),
        "minor_closed": minor_closed,
        "minor_justified": minor_justified,
        "minor_unjustified": minor_unjustified,
        "minor_unacceptable": minor_unacceptable,
        "minor_resolved_rate": ratio_or_zero(
            minor_closed + minor_justified, len(minors)),
        "info_actioned": info_actioned,
        "issue_acceptable": sum(1 for c in closures if c.acceptable),
        "issue_unacceptable": sum(1 for c in closures if not c.acceptable),
        "action_total": len(parsed.actions),
        "accepted_total": dispositions[DISP_ACCEPTED],
        "partial_total": dispositions[DISP_PARTIAL],
        "rejected_total": dispositions[DISP_REJECTED],
        "deferred_total": dispositions[DISP_DEFERRED],
        "deferred_ratio": ratio_or_zero(
            dispositions[DISP_DEFERRED], len(parsed.actions)),
        "orphan_actions": len(parsed.orphan_actions()),
        "actions_with_diff": sum(1 for a in parsed.actions
                                 if a.change_type != CHANGE_NONE
                                 and a.action_id in parsed.action_map()
                                 and a.is_change()),
        "changed_sections": changed_sections,
        "changed_section_total": len(changed_sections),
        "unchanged_sections": unchanged_sections,
        "section_total": len(section_rows),
        "added_lines": int(overall["added_lines"]),
        "removed_lines": int(overall["removed_lines"]),
        "unchanged_lines": int(overall["unchanged_lines"]),
        "rewrite_hunks": int(overall["rewrite_hunks"]),
        "added_chars": int(overall["added_chars"]),
        "removed_chars": int(overall["removed_chars"]),
        "similarity": round(float(overall["similarity"]), 6),
        "similarity_method": str(overall["similarity_method"]),
        "token_jaccard": round(float(overall["token_jaccard"]), 6),
        "unregistered_blocks": len(unregistered),
        "unregistered_lines": unregistered_lines,
        "quote_total": len(quotes),
        "quote_retired_total": len(quotes) - len(quote_residual),
        "quote_residual": quote_residual,
        "original_words": original_words,
        "revised_words": revised_words,
        "word_growth": growth,
    }


def build_criteria(stats: Mapping[str, Any],
                   policy: RevisionPolicy) -> list[dict[str, Any]]:
    """把三条验收条件落成可机械重算的判据行。"""
    major_value = round(float(stats["major_closure_rate"]), 6)
    minor_value = int(stats["minor_unjustified"])
    diff_value = int(stats["added_lines"]) + int(stats["removed_lines"])
    rows = [
        {
            "criterion": CRIT_MAJOR,
            "requirement": CRITERIA_REQUIREMENTS[CRIT_MAJOR],
            "measured": major_value,
            "threshold": round(float(policy.min_major_closure), 6),
            "comparison": "ge",
            "ok": bool(major_value >= float(policy.min_major_closure) - 1e-9),
            "detail": (f"major {stats['major_closed']}/{stats['major_total']}"
                       f" 闭环，闭环率 {major_value}"),
            "evidence": ARTIFACT_CLOSURE,
        },
        {
            "criterion": CRIT_MINOR,
            "requirement": CRITERIA_REQUIREMENTS[CRIT_MINOR],
            "measured": minor_value,
            "threshold": 0,
            "comparison": "eq",
            "ok": bool(minor_value == 0),
            "detail": (f"minor 未说明 {minor_value} 条；闭环 "
                       f"{stats['minor_closed']} 条、理由完备不采纳/延后 "
                       f"{stats['minor_justified']} 条，共 {stats['minor_total']} 条"),
            "evidence": ARTIFACT_CLOSURE,
        },
        {
            "criterion": CRIT_DIFF,
            "requirement": CRITERIA_REQUIREMENTS[CRIT_DIFF],
            "measured": diff_value,
            "threshold": 1,
            "comparison": "ge",
            "ok": bool(diff_value >= 1),
            "detail": (f"diff 增 {stats['added_lines']} 行 / 删 "
                       f"{stats['removed_lines']} 行，相似度 "
                       f"{format_number(stats['similarity'])}"
                       f"（{stats['similarity_method']}）"),
            "evidence": ARTIFACT_DIFF,
        },
    ]
    return rows


def recompute_criterion(row: Mapping[str, Any]) -> tuple[bool, str]:
    """只用 measured/threshold/comparison 重算判据，返回 (ok, 说明)。"""
    name = _as_str(row.get("criterion"))
    value = _as_float(row.get("measured"), float("nan"))
    threshold = _as_float(row.get("threshold"), float("nan"))
    comparison = _as_str(row.get("comparison")) or "eq"
    if not math.isfinite(value) or not math.isfinite(threshold):
        return False, f"{name}: measured/threshold 非有限数"
    if comparison == "ge":
        ok = value >= threshold - 1e-9
    elif comparison == "le":
        ok = value <= threshold + 1e-9
    elif comparison == "eq":
        ok = abs(value - threshold) <= 1e-9
    else:
        return False, f"{name}: 未知比较符 {comparison!r}"
    return ok, f"{name}: {value} {comparison} {threshold} -> {ok}"


# ---------------------------------------------------------------------------
# 13. 结果装配
# ---------------------------------------------------------------------------


@dataclass
class RevisionBundle:
    """一次修订核对的全部结果（报告与产物都从这里取数）。"""

    parsed: ParsedInput
    upstream: list[UpstreamSnapshot]
    closures: list[IssueClosure]
    section_rows: list[SectionDiffRow]
    unregistered: list[UnregisteredBlock]
    stats: dict[str, Any]
    criteria: list[dict[str, Any]]
    overall: dict[str, Any]
    action_matches: dict[str, int]
    generated_at: str
    mode: str
    fingerprint: str
    fingerprint_payload: dict[str, Any]

    def closure_map(self) -> dict[str, IssueClosure]:
        return {item.issue_id: item for item in self.closures}

    def majors(self) -> list[IssueClosure]:
        return [c for c in self.closures if c.severity == SEV_MAJOR]

    def minors(self) -> list[IssueClosure]:
        return [c for c in self.closures if c.severity == SEV_MINOR]

    def infos(self) -> list[IssueClosure]:
        return [c for c in self.closures if c.severity == SEV_INFO]

    def upstream_available(self) -> int:
        return sum(1 for item in self.upstream if item.available)


def build_fingerprint_payload(parsed: ParsedInput,
                              closures: Sequence[IssueClosure],
                              section_rows: Sequence[SectionDiffRow],
                              stats: Mapping[str, Any]) -> dict[str, Any]:
    """指纹载荷：只放内容性字段，不放时间戳（否则同输入不同指纹）。"""
    return {
        "review_id": parsed.review_meta.get("review_id", ""),
        "venue": parsed.review_meta.get("venue", ""),
        "issue_ids": [item.issue_id for item in parsed.issues],
        "action_ids": [item.action_id for item in parsed.actions],
        "original_sha256": sha256_text(parsed.original.full_text()),
        "revised_sha256": sha256_text(parsed.revised.full_text()),
        "closure_status": [[c.issue_id, c.status] for c in closures],
        "section_diff": [
            [row.section_id, row.added_lines, row.removed_lines,
             round(float(row.similarity), 6)]
            for row in section_rows
        ],
        "diff": {
            "added_lines": int(stats["added_lines"]),
            "removed_lines": int(stats["removed_lines"]),
            "similarity": round(float(stats["similarity"]), 6),
        },
        "policy": parsed.policy.to_dict(),
    }


def _assert_bundle(bundle: RevisionBundle) -> None:
    """装配后的一致性检查：任何不自洽都拒绝出报告。"""
    issue_ids = [item.issue_id for item in bundle.parsed.issues]
    closure_ids = [item.issue_id for item in bundle.closures]
    if issue_ids != closure_ids:
        raise ReportBuildError(
            "闭环记录与意见清单不一致："
            f"{len(closure_ids)} vs {len(issue_ids)}")
    row_ids = [row.section_id for row in bundle.section_rows]
    if len(row_ids) != len(set(row_ids)):
        raise ReportBuildError("分节差异表出现重复章节")
    for row in bundle.section_rows:
        if not 0.0 <= float(row.similarity) <= 1.0:
            raise DiffError(
                f"章节 {row.section_id} 相似度越界：{row.similarity}")
    if [row["criterion"] for row in bundle.criteria] != list(CRITERIA_NAMES):
        raise ReportBuildError("判据行缺失或顺序不对")
    for row in bundle.criteria:
        ok, detail = recompute_criterion(row)
        if ok != bool(row.get("ok")):
            raise ReportBuildError(f"判据行无法复算：{detail}")
    major_total = sum(1 for c in bundle.closures
                      if c.severity == SEV_MAJOR)
    if int(bundle.stats["major_total"]) != major_total:
        raise ReportBuildError("major 计数与闭环记录不一致")


def build_bundle(parsed: ParsedInput,
                 upstream: Sequence[UpstreamSnapshot],
                 *,
                 mode: str,
                 generated_at: str) -> RevisionBundle:
    """按"diff → 归因 → 状态机 → 统计 → 判据"的顺序装配结果。"""
    annotation, _a_records, _b_records = attribute_ops(
        parsed.original, parsed.revised, parsed.actions, parsed.policy)
    action_matches = coverage_of_actions(annotation)
    section_rows = diff_sections(parsed.original, parsed.revised)
    unregistered = collect_unregistered(annotation)
    overall = global_diff(parsed.original, parsed.revised)
    closures = evaluate_closures(parsed.issues, parsed.actions,
                                 parsed.original, parsed.revised,
                                 parsed.policy, action_matches)
    stats = compute_stats(parsed, closures, section_rows, unregistered,
                          overall)
    criteria = build_criteria(stats, parsed.policy)
    payload = build_fingerprint_payload(parsed, closures, section_rows, stats)
    bundle = RevisionBundle(
        parsed=parsed,
        upstream=list(upstream),
        closures=closures,
        section_rows=section_rows,
        unregistered=unregistered,
        stats=stats,
        criteria=criteria,
        overall=overall,
        action_matches=dict(action_matches),
        generated_at=generated_at,
        mode=mode,
        fingerprint=sha256_obj(payload),
        fingerprint_payload=payload,
    )
    _assert_bundle(bundle)
    return bundle


# ---------------------------------------------------------------------------
# 14. 报告渲染：所有表格都由结构化结果生成，不写死任何结论
# ---------------------------------------------------------------------------


def _extract_block(markdown: str, begin: str, end: str) -> str:
    """抽取机器可复读块；块缺失返回空串（由验收断言判定失败）。"""
    text = _as_str(markdown)
    start = text.find(begin)
    if start < 0:
        return ""
    start += len(begin)
    stop = text.find(end, start)
    if stop < 0:
        return ""
    return text[start:stop].strip("\n")


def parse_markdown_blocks(markdown: str) -> dict[str, str]:
    """把五段机器可复读块解析成字典，供验收逐段核对。"""
    return {
        "acceptance": _extract_block(markdown, MD_ACCEPT_BEGIN,
                                     MD_ACCEPT_END),
        "closure": _extract_block(markdown, MD_CLOSURE_BEGIN, MD_CLOSURE_END),
        "major": _extract_block(markdown, MD_MAJOR_BEGIN, MD_MAJOR_END),
        "minor": _extract_block(markdown, MD_MINOR_BEGIN, MD_MINOR_END),
        "diff": _extract_block(markdown, MD_DIFF_BEGIN, MD_DIFF_END),
    }


def _criteria_table(bundle: RevisionBundle) -> str:
    rows = [[
        row["criterion"], row["requirement"], row["measured"],
        row["threshold"], row["comparison"],
        "是" if row["ok"] else "否", row["detail"],
    ] for row in bundle.criteria]
    return io.markdown_table(
        ["判据", "要求", "实测", "阈值", "比较", "满足", "说明"], rows)


def _closure_table(bundle: RevisionBundle) -> str:
    rows = []
    for item in bundle.closures:
        rows.append([
            item.issue_id, item.severity, item.code, item.location,
            item.disposition, item.status,
            "是" if item.closed else "否",
            "是" if item.located else "否",
            "是" if item.corroborated else "否",
            item.matched_ops,
            "是" if item.reason_ok else "否",
        ])
    return io.markdown_table(
        ["编号", "严重度", "问题代码", "位置", "处置", "状态", "闭环",
         "可定位", "diff 佐证", "认领行数", "理由完备"], rows)


def _major_blocks(bundle: RevisionBundle) -> str:
    """Major 逐条处理：位置、原句、动作、新文本、定位行号、佐证。"""
    parsed = bundle.parsed
    actions = parsed.action_map()
    chunks: list[str] = []
    for item in bundle.majors():
        related = [actions[action_id] for action_id in item.action_ids
                   if action_id in actions]
        chunks.append(f"### {item.issue_id} · {item.code} · {item.location}")
        chunks.append("")
        chunks.append(f"- 状态：{item.status_label()}")
        chunks.append(f"- 闭环：{'是' if item.closed else '否'}")
        chunks.append(f"- 原句：{('`' + item.quote + '`') if item.quote else '（无原句，结构性问题）'}")
        if related:
            for action in related:
                chunks.append(
                    f"- 动作 {action.action_id}：{action.disposition_label()} / "
                    f"{action.change_label()}")
                if action.original_text:
                    chunks.append(f"  - 原文本：`{action.original_text}`")
                if action.revised_text:
                    chunks.append(f"  - 修订文本：`{action.revised_text}`")
                if action.new_location:
                    chunks.append(f"  - 记录位置：{action.new_location}")
                if action.reason:
                    chunks.append(
                        f"  - 理由：{action.reason}"
                        f"（类别 {action.reason_code or '未给'}）")
        else:
            chunks.append("- 动作：无（该条没有任何修订记录）")
        chunks.append(f"- 定位：修订稿第 {item.located_line} 行；"
                      f"{'可定位' if item.located else '不可定位'}")
        chunks.append(f"- diff 佐证：认领 {item.matched_ops} 行；"
                      f"{'有' if item.corroborated else '无'}")
        chunks.append(f"- 原句退场：{'是' if item.quote_retired else '否'}"
                      "（否表示原句仍逐字留在修订稿中）")
        chunks.append(f"- 复核说明：{item.note}")
        chunks.append("")
    return "\n".join(chunks).strip()


def _minor_table(bundle: RevisionBundle) -> str:
    rows = []
    for item in bundle.minors() + bundle.infos():
        if item.closed:
            code_display = "—"
            reason_display = "（已闭环，定位与 diff 佐证见第 4 节）"
        else:
            code_display = item.reason_code or "（未给）"
            reason_display = item.reason or "（未给理由）"
        rows.append([
            item.issue_id, item.severity, item.status,
            item.disposition, code_display, reason_display,
            "是" if item.reason_ok else "否",
            item.note,
        ])
    return io.markdown_table(
        ["编号", "严重度", "状态", "处置", "理由类别", "理由", "理由完备",
         "说明"], rows)


def _global_diff_table(bundle: RevisionBundle) -> str:
    overall = bundle.overall
    return io.markdown_table(
        ["指标", "值"],
        [
            ["原稿行数", overall["original_lines"]],
            ["修订稿行数", overall["revised_lines"]],
            ["新增行", overall["added_lines"]],
            ["删除行", overall["removed_lines"]],
            ["未变行", overall["unchanged_lines"]],
            ["改写块", overall["rewrite_hunks"]],
            ["新增字符", overall["added_chars"]],
            ["删除字符", overall["removed_chars"]],
            ["全文相似度", format_number(overall["similarity"], 6)],
            ["相似度口径", overall["similarity_method"]],
            ["词元 Jaccard", format_number(overall["token_jaccard"], 6)],
            ["原稿词数", bundle.stats["original_words"]],
            ["修订稿词数", bundle.stats["revised_words"]],
            ["词数变化率", format_number(bundle.stats["word_growth"], 6)],
        ])


def _section_diff_table(bundle: RevisionBundle) -> str:
    rows = []
    for row in bundle.section_rows:
        rows.append([
            row.section_id, row.title or row.section_id,
            row.added_lines, row.removed_lines, row.unchanged_lines,
            row.rewrite_hunks, row.similarity, row.similarity_method,
            "是" if row.changed else "否", row.note,
        ])
    return io.markdown_table(
        ["章节", "标题", "新增行", "删除行", "未变行", "改写块", "相似度",
         "口径", "有改动", "说明"], rows)


def _unregistered_lines(bundle: RevisionBundle) -> str:
    if not bundle.unregistered:
        return "未发现未申报改动：diff 中每一行改动都能被某条修订动作认领。\n"
    chunks: list[str] = [
        "以下改动在修订稿里真实存在，但没有任何修订动作认领；"
        "请作者确认它们是否属于编辑性修改并补登记。",
        "",
    ]
    for block in bundle.unregistered:
        a_label = (f"原稿第 {block.a_start} 行" if block.a_start
                   else "原稿无对应行（纯插入）")
        b_label = (f"修订稿第 {block.b_start} 行" if block.b_start
                   else "修订稿无对应行（纯删除）")
        chunks.append(f"- {block.block_id} · 章节 {block.section_id} · "
                      f"{a_label} / {b_label}")
        for line in block.deleted:
            chunks.append(f"  - 删除：`{quote_span(line, 80)}`")
        for line in block.inserted:
            chunks.append(f"  - 插入：`{quote_span(line, 80)}`")
        chunks.append(f"  - 说明：{block.note}")
    return "\n".join(chunks) + "\n"


def _quote_table(bundle: RevisionBundle) -> str:
    rows = []
    for item in bundle.majors():
        if not item.quote:
            continue
        rows.append([item.issue_id, quote_span(item.quote, 50),
                     "是" if item.quote_retired else "否",
                     item.status])
    if not rows:
        return "所有 major 意见均未附原句（结构性问题），无需做原句退场核查。\n"
    return io.markdown_table(["编号", "原句", "已退场", "状态"], rows)


def _action_table(bundle: RevisionBundle) -> str:
    rows = []
    for action in bundle.parsed.actions:
        rows.append([
            action.action_id, action.issue_id, action.disposition,
            action.change_type, action.section,
            quote_span(action.revised_text, 40) or "（未改动）",
            bundle.action_matches.get(action.action_id, 0),
            action.reason_code or "",
        ])
    return io.markdown_table(
        ["动作", "意见", "处置", "改写类型", "章节", "修订文本",
         "diff 认领行数", "理由类别"], rows)


def _upstream_table(bundle: RevisionBundle) -> str:
    rows = []
    for item in bundle.upstream:
        rows.append([
            item.step, item.label,
            "可用" if item.available else "不可用",
            item.path or "（缺失）",
            short_id(item.sha256, 16) or "",
            item.parsed, item.detail or item.reason,
        ])
    return io.markdown_table(
        ["上游步骤", "名称", "状态", "路径", "SHA-256", "条目数", "说明"], rows)


def _snapshot_table(bundle: RevisionBundle) -> str:
    parsed = bundle.parsed
    rows = [
        ["原稿版本", parsed.original.version,
         sha256_text(parsed.original.full_text())[:16],
         parsed.original.words(), len(parsed.original.sections)],
        ["修订稿版本", parsed.revised.version,
         sha256_text(parsed.revised.full_text())[:16],
         parsed.revised.words(), len(parsed.revised.sections)],
    ]
    return io.markdown_table(
        ["稿件", "版本", "前 16 位 SHA-256", "词数", "章节数"], rows)


def render_markdown(bundle: RevisionBundle, ctx: Any | None = None) -> str:
    """渲染主产物：全部数字来自 bundle，任何结论性描述都不写死。"""
    parsed = bundle.parsed
    stats = bundle.stats
    mode = bundle.mode
    blocks = parse_markdown_blocks("")  # 结构占位，确保常量表被引用
    del blocks
    lines: list[str] = []
    lines.append("# 087 修订记录（按模拟审稿逐条闭环）")
    lines.append("")
    lines.append(f"> 步骤 087/100 · revision_by_review · 模式 `{mode}` · "
                 f"生成时间 {bundle.generated_at}")
    lines.append(">")
    lines.append("> 本文件由程序按结构化输入计算生成：修订稿由作者提供，"
                 "程序只核对记录与文本是否一致。")
    if parsed.synthetic:
        lines.append(">")
        lines.append(f"> **{SELFTEST_NOTICE}**")
    lines.append("")
    lines.append("## 0. 结论速览")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "值"],
        [
            ["审稿意见总数", stats["issue_total"]],
            ["major 闭环", f"{stats['major_closed']}/{stats['major_total']}"
                          f"（{format_number(stats['major_closure_rate'])}）"],
            ["minor 闭环", f"{stats['minor_closed']}/{stats['minor_total']}"],
            ["minor 不采纳/延后且理由完备",
             f"{stats['minor_justified']} 条；未说明 "
             f"{stats['minor_unjustified']} 条"],
            ["修订动作", f"{stats['action_total']} 条"
                        f"（采纳 {stats['accepted_total']} / 部分 "
                        f"{stats['partial_total']} / 不采纳 "
                        f"{stats['rejected_total']} / 延后 "
                        f"{stats['deferred_total']}）"],
            ["文本差异", f"+{stats['added_lines']} / -{stats['removed_lines']} 行，"
                        f"相似度 {format_number(stats['similarity'])}"],
            ["未申报改动", f"{stats['unregistered_blocks']} 块 / "
                          f"{stats['unregistered_lines']} 行"],
        ]) + "\n")
    lines.append("## 1. 修订设置与输入")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [
            ["审稿编号", parsed.review_meta.get("review_id") or "（未提供）"],
            ["来源步骤", parsed.review_meta.get("source_step") or "（未提供）"],
            ["目标 venue", parsed.review_meta.get("venue") or "（未提供）"],
            ["上游建议", parsed.review_meta.get("recommendation") or "（未提供）"],
            ["问题代码分布", ", ".join(sorted({item.code
                                              for item in parsed.issues}))],
            ["合成材料", "是" if parsed.synthetic else "否"],
        ]) + "\n")
    lines.append("### 1.1 核对策略")
    lines.append("")
    lines.append(io.markdown_table(
        ["参数", "值"],
        [[key, value] for key, value in parsed.policy.to_dict().items()]) + "\n")
    lines.append("### 1.2 两稿快照")
    lines.append("")
    lines.append(_snapshot_table(bundle) + "\n")
    lines.append("### 1.3 上游 086 可用性")
    lines.append("")
    lines.append(_upstream_table(bundle) + "\n")
    lines.append("上游意见清单只按 issue_id 与本地输入对齐；同一编号背后的"
                 "表述是否同义，仍需人工核对（程序不替审稿意见做语义映射）。")
    lines.append("")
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
    lines.append("## 3. 逐条闭环总表")
    lines.append("")
    lines.append(MD_CLOSURE_BEGIN)
    lines.append(_closure_table(bundle))
    lines.append(MD_CLOSURE_END)
    lines.append("")
    lines.append("## 4. Major 逐条处理")
    lines.append("")
    lines.append(MD_MAJOR_BEGIN)
    lines.append(_major_blocks(bundle))
    lines.append(MD_MAJOR_END)
    lines.append("")
    lines.append("## 5. Minor 处置与理由")
    lines.append("")
    lines.append("minor 与 info 都必须给出处置；未闭环的 minor 必须同时具备"
                 "理由类别与足够长的理由正文，否则视为未说明。")
    lines.append("")
    lines.append(MD_MINOR_BEGIN)
    lines.append(_minor_table(bundle))
    lines.append(MD_MINOR_END)
    lines.append("")
    lines.append("## 6. 文本差异（可 diff）")
    lines.append("")
    lines.append("行级差异由自实现 LCS 计算；相似度超限时改用 difflib 字符比值，"
                 "并在口径列标注。")
    lines.append("")
    lines.append(MD_DIFF_BEGIN)
    lines.append("### 6.1 全文差异")
    lines.append("")
    lines.append(_global_diff_table(bundle))
    lines.append("")
    lines.append("### 6.2 分节差异")
    lines.append("")
    lines.append(_section_diff_table(bundle))
    lines.append(MD_DIFF_END)
    lines.append("")
    lines.append("## 7. 未申报改动")
    lines.append("")
    lines.append(_unregistered_lines(bundle))
    lines.append("## 8. 原句退场核查")
    lines.append("")
    lines.append(_quote_table(bundle))
    lines.append("## 9. 动作台账")
    lines.append("")
    lines.append(_action_table(bundle))
    lines.append("")
    lines.append("### 9.1 理由证据可查性")
    lines.append("")
    evidence_rows = []
    for action in parsed.actions:
        if action.disposition not in (DISP_REJECTED, DISP_DEFERRED,
                                      DISP_PARTIAL):
            continue
        found = reason_evidence_found(action, parsed.original, parsed.revised)
        evidence_rows.append([
            action.action_id, action.reason_code or "（未给）",
            "是" if found else "否（未提供或两稿中均未找到）",
            quote_span(action.reason_evidence, 40) or "（未提供）",
        ])
    if evidence_rows:
        lines.append(io.markdown_table(
            ["动作", "理由类别", "证据可查", "证据片段"], evidence_rows) + "\n")
    else:
        lines.append("本次没有不采纳/延后/部分采纳的动作，无需核查理由证据。\n")
    lines.append("## 10. 口径、局限与人工确认")
    lines.append("")
    lines.append("- 本记录不替代作者的实际修改与逐条回复：修订稿由作者提供，"
                 "程序只核对记录与文本是否一致，程序不生成研究内容，"
                 "也不代表任何期刊的编辑决定。")
    lines.append("- 闭环判定以「修订文本是否能在目标章节定位」为依据；"
                 "定位成功但语义是否真正回应了审稿意见，仍需导师或合作者人工判断。")
    lines.append("- 相似度只是文本层面的重合度，不能用于评价修订质量；"
                 "LCS 超限时改用 difflib 比值，产物已标注口径。")
    lines.append(f"- 上游 086 可用 {bundle.upstream_available()}"
                 f"/{len(bundle.upstream)} 个；不可用时如实记原因，不用推测补齐。")
    lines.append(f"- 记录指纹（可对同输入复算）：`{bundle.fingerprint}`")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("人工确认栏（由作者/导师填写，程序不代签）：")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "内容"],
        [["逐条回复是否发出", ""],
         ["未申报改动是否补登记", ""],
         ["确认人", ""],
         ["确认日期", ""]]))
    lines.append("")
    return "\n".join(lines)


def render_revised_markdown(bundle: RevisionBundle) -> str:
    """把修订稿按章节重排成 Markdown（内容逐字来自输入，不改写）。"""
    parsed = bundle.parsed
    lines: list[str] = []
    lines.append(f"# 修订稿 {parsed.revised.version}")
    lines.append("")
    lines.append("> 由步骤 087 按输入原样重排，供人工通读与 Git diff 使用；"
                 "程序未改写任何正文。")
    if parsed.synthetic:
        lines.append(">")
        lines.append(f"> **{SELFTEST_NOTICE}**")
    lines.append("")
    for section in parsed.revised.sections:
        title = section.title or section.section_id
        lines.append(f"## {title}")
        lines.append("")
        lines.append(section.text.strip())
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 15. 结构化产物与产物核验
# ---------------------------------------------------------------------------


def closure_rows(bundle: RevisionBundle) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in bundle.closures:
        row = item.to_dict()
        rows.append(row)
    return rows


def section_diff_rows(bundle: RevisionBundle) -> list[dict[str, Any]]:
    return [row.to_dict() for row in bundle.section_rows]


def render_payload(bundle: RevisionBundle,
                   ctx: Any | None = None,
                   upstream_match: Mapping[str, Any] | None = None,
                   ) -> dict[str, Any]:
    """结构化结果：两稿全文 + 动作 + 闭环 + 差异 + 统计 + 指纹。

    两稿全文入 JSON 是为了让验收方能在**不依赖源文件**的情况下重算 diff
    与闭环状态；文本本身来自输入，不是程序生成的结论。
    """
    parsed = bundle.parsed
    payload = {
        "step": STEP_NUM,
        "slug": SLUG,
        "mode": bundle.mode,
        "generated_at": bundle.generated_at,
        "synthetic": bool(parsed.synthetic),
        "notice": parsed.notice,
        "review": dict(parsed.review_meta),
        "policy": parsed.policy.to_dict(),
        "original_manuscript": parsed.original.to_dict(),
        "revised_manuscript": parsed.revised.to_dict(),
        "issues": [item.to_dict() for item in parsed.issues],
        "actions": [item.to_dict() for item in parsed.actions],
        "closures": [item.to_dict() for item in bundle.closures],
        "section_diff": [row.to_dict() for row in bundle.section_rows],
        "unregistered": [block.to_dict() for block in bundle.unregistered],
        "diff": dict(bundle.overall),
        "stats": dict(bundle.stats),
        "criteria": [dict(row) for row in bundle.criteria],
        "upstream": [item.to_dict() for item in bundle.upstream],
        "upstream_match": dict(upstream_match or {}),
        "fingerprint_payload": bundle.fingerprint_payload,
        "fingerprint": bundle.fingerprint,
        "limits": [
            "程序只核对记录与文本是否一致，不判断修订是否真正回应了学术问题",
            "相似度是文本重合度，不是修订质量指标",
            "未申报改动需要作者确认后补登记，程序不替作者决定其性质",
        ],
    }
    del ctx  # 参数保留给统一渲染签名，当前口径不需要上下文
    return _json_safe(payload)


def render_self_test_payload(cases: Sequence[Mapping[str, Any]],
                             ) -> dict[str, Any]:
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


def verify_artifacts(store: Any, bundle: RevisionBundle) -> dict[str, Any]:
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
    closures = _as_sequence(state.get("closures"))
    issues = _as_sequence(state.get("issues"))
    report["checks"].append({
        "name": "closure_count_matches_issues",
        "ok": len(closures) == len(issues) and bool(issues),
        "detail": f"closures={len(closures)} issues={len(issues)}",
    })
    stats = _as_mapping(state.get("stats"))
    report["checks"].append({
        "name": "json_stats_present",
        "ok": bool(stats) and _as_int(stats.get("issue_total"), -1) == len(issues),
        "detail": f"issue_total={stats.get('issue_total')}",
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
        "ok": all(blocks[key] for key in ("acceptance", "closure", "major",
                                          "minor", "diff")),
        "detail": "五段机器可复读块齐备",
    })
    try:
        closure_csv = io.read_csv(store.resolve(ARTIFACT_CLOSURE))
    except (FileNotFoundError, OSError, ValueError) as exc:
        closure_csv = []
        report["checks"].append({"name": "closure_csv_readable", "ok": False,
                                 "detail": repr(exc)})
    report["checks"].append({
        "name": "closure_csv_matches_json",
        "ok": (len(closure_csv) == len(closures) and all(
            _as_str(row.get("issue_id")) == _as_str(item.get("issue_id"))
            and _as_str(row.get("status")) == _as_str(item.get("status"))
            for row, item in zip(closure_csv, closures))),
        "detail": f"csv={len(closure_csv)} json={len(closures)}",
    })
    try:
        diff_csv = io.read_csv(store.resolve(ARTIFACT_DIFF))
    except (FileNotFoundError, OSError, ValueError) as exc:
        diff_csv = []
        report["checks"].append({"name": "diff_csv_readable", "ok": False,
                                 "detail": repr(exc)})
    report["checks"].append({
        "name": "diff_csv_matches_json",
        "ok": (len(diff_csv) == len(bundle.section_rows) and all(
            _as_str(row.get("section_id")) == row_obj.section_id
            and _as_int(row.get("added_lines"), -1) == row_obj.added_lines
            for row, row_obj in zip(diff_csv, bundle.section_rows))),
        "detail": f"csv={len(diff_csv)} json={len(bundle.section_rows)}",
    })
    try:
        revised_md = store.read_text(ARTIFACT_REVISED)
    except (FileNotFoundError, OSError, UnicodeDecodeError) as exc:
        revised_md = ""
        report["checks"].append({"name": "revised_readable", "ok": False,
                                 "detail": repr(exc)})
    headings = [text for _level, text in heading_lines(revised_md)]
    expected_titles = [(section.title or section.section_id)
                       for section in bundle.parsed.revised.sections]
    report["checks"].append({
        "name": "revised_sections_complete",
        "ok": all(title in headings for title in expected_titles),
        "detail": f"标题 {len(headings)} 个；期望 {len(expected_titles)} 个",
    })
    report["consistent"] = all(item["ok"] for item in report["checks"])
    report["artifacts"] = {
        "report_chars": len(markdown),
        "revised_chars": len(revised_md),
        "closure_rows": len(closure_csv),
        "diff_rows": len(diff_csv),
    }
    return report


def render_verification_payload(bundle: RevisionBundle,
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
        "note": "核验只从磁盘产物重算，不复用内存对象中的判断结果",
    }


# ---------------------------------------------------------------------------
# 16. 输入装载与上游读取
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """读取研究者录入的审稿意见 + 两稿 + 修订动作；缺文件由框架阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise RevisionSchemaError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，收到 {type(payload).__name__}")
    return {str(key): value for key, value in payload.items()}


def read_upstream(ctx: Any) -> tuple[list[UpstreamSnapshot],
                                     list[dict[str, Any]]]:
    """读 086 产物：可用则解析意见清单，不可用如实记录原因。

    086 的主产物是 Markdown，意见清单在 ``086_issues.jsonl``；两者任一缺失
    都不算本步失败（规格把 086 标为输入，但自检模式允许上游尚未运行）。
    """
    snapshots: list[UpstreamSnapshot] = []
    collected: list[dict[str, Any]] = []
    for num, label, artifact, issues_file in UPSTREAM_STEPS:
        view = ctx.upstream(num, optional=True)
        if view is None:
            snapshots.append(UpstreamSnapshot(
                step=num, label=label, available=False, artifact=artifact,
                path="", sha256="", parsed=0, detail="",
                reason="上游产物不存在（按可选输入处理，不推断其内容）"))
            continue
        path = view.path
        digest = ""
        try:
            if path.is_file():
                digest = io.sha256_file(path)
            elif path.is_dir():
                digest = io.sha256_bytes(
                    "".join(sorted(item.name for item in path.iterdir()))
                    .encode(io.ENCODING))
        except OSError as exc:
            digest = ""
            detail = f"SHA-256 计算失败：{exc}"
        else:
            detail = ""
        rows: list[dict[str, Any]] = []
        note = detail
        try:
            rows = view.jsonl(issues_file)
        except (FileNotFoundError, OSError, ValueError) as exc:
            if not note:
                note = f"意见清单不可读：{exc}"
        for row in rows:
            if isinstance(row, Mapping):
                collected.append({str(key): value
                                  for key, value in row.items()})
        snapshots.append(UpstreamSnapshot(
            step=num, label=label, available=True, artifact=artifact,
            path=_relative_to_root(path), sha256=digest, parsed=len(rows),
            detail=note or f"读取 {issues_file} 共 {len(rows)} 条",
            reason=""))
    return snapshots, collected


def match_upstream_issues(parsed: ParsedInput,
                          upstream_rows: Sequence[Mapping[str, Any]],
                          ) -> dict[str, Any]:
    """核对本步输入的意见 id 是否能在 086 意见清单里找到（只记录，不判失败）。"""
    local_ids = [item.issue_id for item in parsed.issues]
    upstream_ids = sorted({normalize_space(row.get("issue_id"))
                           for row in upstream_rows
                           if normalize_space(row.get("issue_id"))})
    matched = [item for item in local_ids if item in set(upstream_ids)]
    missing = [item for item in local_ids if item not in set(upstream_ids)]
    extra = [item for item in upstream_ids if item not in set(local_ids)]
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
    }


# ---------------------------------------------------------------------------
# 17. 自测材料（合成）：只在 self_test() 内使用，不进入任何真实计算分支
# ---------------------------------------------------------------------------


def _selftest_payload() -> dict[str, Any]:
    """构造一份紧凑的合成输入：2 major + 2 minor + 1 info。

    该材料的数字是"已知参考值"：3 处改写 + 1 处插入 => +4 / -3 行，
    其中 methods 的第三行没有任何动作认领 => 1 个未申报改动块。
    """
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "review": {
            "review_id": "SIM-REVIEW-087",
            "source_step": 86,
            "venue": "自检用虚拟 venue",
            "recommendation": "major_revision",
            "issues": [
                {
                    "issue_id": "M01",
                    "severity": "major",
                    "code": "abstract_scope",
                    "section": "abstract",
                    "location": "abstract · 第 2 段",
                    "quote": "案例报告 71% 一致率。",
                    "why": "摘要只给点估计，未给区间与适用范围。",
                    "action": "补充区间估计与适用范围",
                    "acceptance": "摘要同时含区间与适用范围",
                },
                {
                    "issue_id": "M02",
                    "severity": "major",
                    "code": "no_seed",
                    "section": "methods",
                    "location": "methods · 第 2 段",
                    "quote": "随机过程未记录种子。",
                    "why": "含随机过程却未记录种子，他人无法复现。",
                    "action": "在方法节写明种子与重复次数",
                    "acceptance": "方法节含种子数值与重复次数",
                },
                {
                    "issue_id": "n01",
                    "severity": "minor",
                    "code": "no_uncertainty",
                    "section": "results",
                    "location": "results · 第 1 段",
                    "quote": "一致率为 71%。",
                    "why": "结果只报点估计。",
                    "action": "为一致率补充区间",
                    "acceptance": "结果含区间",
                },
                {
                    "issue_id": "n02",
                    "severity": "minor",
                    "code": "thin_methods",
                    "section": "methods",
                    "location": "methods · 第 1 段",
                    "quote": "流程包含两个模块。",
                    "why": "方法描述偏短。",
                    "action": "扩写方法节",
                    "acceptance": "方法节段落数增加",
                },
                {
                    "issue_id": "i01",
                    "severity": "info",
                    "code": "style_note",
                    "section": "results",
                    "location": "results · 第 1 段",
                    "quote": "",
                    "why": "术语写法前后不完全统一。",
                    "action": "统一术语写法",
                    "acceptance": "全文术语写法一致",
                },
            ],
        },
        "original_manuscript": {
            "version": "v1",
            "sections": [
                {
                    "section_id": "abstract",
                    "title": "摘要",
                    "text": ("第一段：合成案例说明。\n"
                             "第二段：案例报告 71% 一致率。"),
                },
                {
                    "section_id": "methods",
                    "title": "方法",
                    "text": ("第一段：流程包含两个模块。\n"
                             "第二段：随机过程未记录种子。"),
                },
                {
                    "section_id": "results",
                    "title": "结果",
                    "text": "第一段：一致率为 71%。",
                },
            ],
        },
        "revised_manuscript": {
            "version": "v2",
            "sections": [
                {
                    "section_id": "abstract",
                    "title": "摘要",
                    "text": ("第一段：合成案例说明。\n"
                             "第二段：案例报告 71%（95% CI 66%-76%）一致率。"),
                },
                {
                    "section_id": "methods",
                    "title": "方法",
                    "text": ("第一段：流程包含两个模块。\n"
                             "第二段：随机种子固定为 7，重复 3 次。\n"
                             "第三段：补充编辑性说明一句。"),
                },
                {
                    "section_id": "results",
                    "title": "结果",
                    "text": "第一段：一致率为 71%（95% CI 66%-76%）。",
                },
            ],
        },
        "revision_actions": [
            {
                "action_id": "A01",
                "issue_id": "M01",
                "disposition": "accepted",
                "change_type": "replace",
                "section": "abstract",
                "original_text": "第二段：案例报告 71% 一致率。",
                "revised_text": "第二段：案例报告 71%（95% CI 66%-76%）一致率。",
                "new_location": "abstract · 第 2 段",
            },
            {
                "action_id": "A02",
                "issue_id": "M02",
                "disposition": "accepted",
                "change_type": "replace",
                "section": "methods",
                "original_text": "第二段：随机过程未记录种子。",
                "revised_text": "第二段：随机种子固定为 7，重复 3 次。",
                "new_location": "methods · 第 2 段",
            },
            {
                "action_id": "A03",
                "issue_id": "n01",
                "disposition": "accepted",
                "change_type": "replace",
                "section": "results",
                "original_text": "第一段：一致率为 71%。",
                "revised_text": "第一段：一致率为 71%（95% CI 66%-76%）。",
                "new_location": "results · 第 1 段",
            },
            {
                "action_id": "A04",
                "issue_id": "n02",
                "disposition": "rejected",
                "change_type": "none",
                "section": "methods",
                "original_text": "",
                "revised_text": "",
                "reason_code": "journal_length_limit",
                "reason": "方法节受期刊篇幅上限约束，扩展说明放入补充材料。",
            },
            {
                "action_id": "A05",
                "issue_id": "i01",
                "disposition": "deferred",
                "change_type": "none",
                "section": "results",
                "original_text": "",
                "revised_text": "",
                "reason_code": "typesetting_stage",
                "reason": "术语写法将在排版阶段统一处理。",
                "reason_evidence": "一致率为 71%",
            },
        ],
        "policy": {
            "min_reject_reason_chars": 8,
            "min_match_chars": 6,
            "min_log_chars": 1200,
        },
    }


def _case(name: str, actual: Any, expected: Any) -> dict[str, Any]:
    return {
        "name": name,
        "actual": actual,
        "expected": expected,
        "passed": bool(actual == expected),
    }


def _raises(name: str, exc_type: type[BaseException],
            func: Callable[[], Any]) -> dict[str, Any]:
    try:
        func()
    except exc_type:
        return {"name": name, "actual": exc_type.__name__,
                "expected": exc_type.__name__, "passed": True}
    except Exception as exc:  # noqa: BLE001
        return {"name": name, "actual": type(exc).__name__,
                "expected": exc_type.__name__, "passed": False}
    return {"name": name, "actual": "no_exception",
            "expected": exc_type.__name__, "passed": False}


def _clone(payload: Mapping[str, Any]) -> dict[str, Any]:
    return json.loads(io.dumps_json(payload, pretty=False))


def _bundle_from(payload: Mapping[str, Any]) -> RevisionBundle:
    parsed = parse_input(_clone(payload))
    return build_bundle(parsed, [], mode="selftest",
                        generated_at="2026-01-01T00:00:00+00:00")


def _mini_manuscripts() -> tuple[Manuscript, Manuscript]:
    original = Manuscript(version="v1", sections=[
        ManuscriptSection(section_id="methods", title="方法",
                          text="段落一。\n旧句子。"),
    ])
    revised = Manuscript(version="v2", sections=[
        ManuscriptSection(section_id="methods", title="方法",
                          text="段落一。\n新句子。"),
    ])
    return original, revised


def _mini_item(severity: str = SEV_MAJOR,
               issue_id: str = "X01") -> ReviewItem:
    return ReviewItem(
        issue_id=issue_id, severity=severity, code="mini",
        section="methods", location="methods · 第 2 段",
        quote="旧句子。", why="合成用例的理由", action="改写旧句子",
        acceptance="新句子出现",
    )


def _mini_action(**overrides: Any) -> RevisionAction:
    base = {
        "action_id": "AX1",
        "issue_id": "X01",
        "disposition": DISP_ACCEPTED,
        "change_type": CHANGE_REPLACE,
        "section": "methods",
        "original_text": "旧句子。",
        "revised_text": "新句子。",
        "new_location": "methods · 第 2 段",
    }
    base.update(overrides)
    return RevisionAction.from_dict(base)


def _mini_policy() -> RevisionPolicy:
    return RevisionPolicy(min_reject_reason_chars=8, min_match_chars=4,
                          match_prefix_chars=24)


# ---------------------------------------------------------------------------
# 18. 内嵌确定性自测（≥40 用例；含已知参考值与状态机分支）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """返回 [{name, passed, actual, expected}]；不读外部文件、不联网。"""
    cases: list[dict[str, Any]] = []

    # ---------- A. 文本与数值内核：已知参考值 ----------
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("lcs_length_classic",
                       lcs_length("ABCBDAB", "BDCABA"), 4))
    cases.append(_case("char_similarity_kitten_sitting",
                       char_lcs_similarity("kitten", "sitting"), 0.615385))
    cases.append(_case("char_similarity_identical",
                       char_lcs_similarity("同一段文字", "同一段文字"), 1.0))
    cases.append(_case("char_similarity_empty_side",
                       char_lcs_similarity("", "非空"), 0.0))
    cases.append(_case("jaccard_token_sets",
                       jaccard_tokens("a b c", "b c d"), 0.5))
    cases.append(_case("sha256_known_abc", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("round_half_up_2675", round_half_up(2.675, 2), 2.68))
    cases.append(_case("count_words_mixed", count_words("中文 two words"), 4))
    cases.append(_case("normalize_space_folds", normalize_space("  a \n b "),
                       "a b"))
    cases.append(_case("quote_span_truncates", quote_span("x" * 70, 10),
                       "x" * 10 + "…"))
    cases.append(_case("split_lines_drops_blank",
                       len(split_lines("A \n\n B\r\n")), 2))
    cases.append(_case("contains_normalized_fullwidth",
                       contains_normalized("一致率（95%）", "一致率(95%)"), True))
    cases.append(_case("line_numbers_of_hit",
                       line_numbers_of("第一行。\n第二行目标。\n第三行。",
                                       "目标"), [2]))

    # ---------- B. 枚举归一 ----------
    cases.append(_case("severity_alias_critical",
                       SEVERITY_ALIASES.get(normalize_key("Critical")),
                       SEV_MAJOR))
    cases.append(_case("severity_alias_warning",
                       SEVERITY_ALIASES.get(normalize_key("warning")),
                       SEV_MINOR))
    cases.append(_case("disposition_alias_partial",
                       DISPOSITION_ALIASES.get(normalize_key("部分采纳")),
                       DISP_PARTIAL))
    cases.append(_case("disposition_alias_declined",
                       DISPOSITION_ALIASES.get(normalize_key("declined")),
                       DISP_REJECTED))
    cases.append(_case("change_alias_rewrite",
                       CHANGE_ALIASES.get(normalize_key("rewrite")),
                       CHANGE_REPLACE))

    # ---------- C. 行级 diff：已知参考值 ----------
    ops = diff_ops(["A", "B", "C"], ["A", "C", "D"])
    cases.append(_case("diff_ops_kinds", [op["op"] for op in ops],
                       ["equal", "delete", "equal", "insert"]))
    stats_small = line_diff_stats(["A", "B", "C"], ["A", "C", "D"])
    cases.append(_case("diff_stats_added", stats_small["added_lines"], 1))
    cases.append(_case("diff_stats_removed", stats_small["removed_lines"], 1))
    cases.append(_case("diff_stats_unchanged",
                       stats_small["unchanged_lines"], 2))
    stats_empty = line_diff_stats([], ["X", "Y"])
    cases.append(_case("diff_stats_empty_side",
                       (stats_empty["added_lines"], stats_empty["removed_lines"],
                        stats_empty["rewrite_hunks"]), (2, 0, 1)))
    groups = hunk_groups(diff_ops(["A", "B"], ["A", "C"]))
    cases.append(_case("hunk_groups_single_rewrite", len(groups), 1))
    cases.append(_case("hunk_groups_deleted",
                       groups[0]["deleted"] if groups else [], ["B"]))
    rewrite_stats = line_diff_stats(["A", "B"], ["A", "C"])
    cases.append(_case("diff_stats_rewrite_hunks",
                       rewrite_stats["rewrite_hunks"], 1))
    similarity, method = text_similarity("abc", "abd")
    cases.append(_case("text_similarity_small_uses_lcs", method, "lcs_dp"))
    cases.append(_case("text_similarity_value", similarity, 0.666667))

    # ---------- D. 数据模型 JSON 往返 ----------
    item = _mini_item()
    cases.append(_case("review_item_roundtrip",
                       ReviewItem.from_dict(item.to_dict()).to_dict(),
                       item.to_dict()))
    action = _mini_action()
    cases.append(_case("revision_action_roundtrip",
                       RevisionAction.from_dict(action.to_dict()).to_dict(),
                       action.to_dict()))
    section = ManuscriptSection(section_id="methods", title="方法",
                                text="段落一。\n段落二。", order=0)
    cases.append(_case("section_roundtrip",
                       ManuscriptSection.from_dict(section.to_dict()).to_dict(),
                       section.to_dict()))
    original_m, revised_m = _mini_manuscripts()
    cases.append(_case("manuscript_roundtrip",
                       Manuscript.from_dict(original_m.to_dict()).to_dict(),
                       original_m.to_dict()))
    closure = IssueClosure(
        issue_id="X01", severity=SEV_MAJOR, code="mini", section="methods",
        location="methods · 第 2 段", status=ST_CLOSED, closed=True,
        acceptable=True, disposition=DISP_ACCEPTED, action_ids=["AX1"],
        located=True, located_line=2, corroborated=True, matched_ops=2,
        quote="旧句子。", quote_retired=True, reason_code="",
        reason="", reason_ok=True, note="合成用例")
    cases.append(_case("closure_roundtrip",
                       IssueClosure.from_dict(closure.to_dict()).to_dict(),
                       closure.to_dict()))
    diff_row = SectionDiffRow(
        section_id="methods", title="方法", original_lines=2,
        revised_lines=2, added_lines=1, removed_lines=1, unchanged_lines=1,
        rewrite_hunks=1, added_chars=4, removed_chars=3, similarity=0.5,
        similarity_method="lcs_dp", changed=True, note="合成用例")
    cases.append(_case("section_diff_roundtrip",
                       SectionDiffRow.from_dict(diff_row.to_dict()).to_dict(),
                       diff_row.to_dict()))
    snapshot = UpstreamSnapshot(step=86, label="simulated_review",
                                available=False, artifact="086_sim_review.md",
                                path="", sha256="", parsed=0, detail="",
                                reason="合成用例")
    cases.append(_case("upstream_roundtrip",
                       UpstreamSnapshot.from_dict(
                           snapshot.to_dict()).to_dict(),
                       snapshot.to_dict()))
    policy = _mini_policy()
    cases.append(_case("policy_roundtrip",
                       RevisionPolicy.from_dict(policy.to_dict()).to_dict(),
                       policy.to_dict()))
    block = UnregisteredBlock(block_id="U01", section_id="methods",
                              a_start=2, b_start=3, deleted=["旧行"],
                              inserted=["新行"], note="合成用例")
    cases.append(_case("unregistered_roundtrip",
                       UnregisteredBlock.from_dict(
                           block.to_dict()).to_dict(),
                       block.to_dict()))

    # ---------- E. 输入校验：非法输入必须报错 ----------
    cases.append(_raises("parse_review_requires_issues", RevisionSchemaError,
                         lambda: parse_review({})))
    duplicate_payload = {
        "issues": [
            {"issue_id": "M01", "severity": "major", "section": "methods"},
            {"issue_id": "M01", "severity": "minor", "section": "results"},
        ],
    }
    cases.append(_raises("parse_review_rejects_duplicate", IssueSchemaError,
                         lambda: parse_review(duplicate_payload)))
    cases.append(_raises("parse_review_rejects_unknown_severity",
                         IssueSchemaError,
                         lambda: ReviewItem.from_dict({
                             "issue_id": "M02", "severity": "catastrophic",
                             "section": "methods"})))
    cases.append(_raises("action_rejects_contradiction", ActionSchemaError,
                         lambda: RevisionAction.from_dict({
                             "action_id": "A1", "issue_id": "M01",
                             "disposition": "rejected",
                             "change_type": "replace", "section": "methods",
                             "revised_text": "新文本"})))
    cases.append(_raises("action_rejects_accepted_without_change",
                         ActionSchemaError,
                         lambda: RevisionAction.from_dict({
                             "action_id": "A2", "issue_id": "M01",
                             "disposition": "accepted",
                             "change_type": "none", "section": "methods"})))
    missing_notice = _selftest_payload()
    missing_notice["notice"] = ""
    cases.append(_raises("parse_input_requires_synthetic_notice",
                         RevisionSchemaError,
                         lambda: parse_input(missing_notice)))
    same_version = _selftest_payload()
    same_version["revised_manuscript"]["version"] = "v1"
    cases.append(_raises("parse_input_rejects_same_version",
                         RevisionSchemaError,
                         lambda: parse_input(same_version)))
    unknown_section = _selftest_payload()
    unknown_section["revision_actions"][0]["section"] = "appendix_missing"
    cases.append(_raises("parse_input_rejects_unknown_section",
                         ActionSchemaError,
                         lambda: parse_input(unknown_section)))
    cases.append(_raises("policy_rejects_low_closure_threshold",
                         PolicyError,
                         lambda: RevisionPolicy.from_dict(
                             {"min_major_closure": 0.5})))
    cases.append(_raises("policy_rejects_short_reason_min",
                         PolicyError,
                         lambda: RevisionPolicy.from_dict(
                             {"min_reject_reason_chars": 2})))

    # ---------- F. 闭环状态机：九个分支 ----------
    original_m, revised_m = _mini_manuscripts()
    mini_policy = _mini_policy()
    mini_item = _mini_item()

    good_action = _mini_action()
    annotation, _a, _b = attribute_ops(original_m, revised_m,
                                      [good_action], mini_policy)
    matches = coverage_of_actions(annotation)
    closed = classify_issue(mini_item, [good_action], original_m, revised_m,
                            mini_policy, matches)
    cases.append(_case("closure_major_accepted_is_closed",
                       closed.status, ST_CLOSED))
    cases.append(_case("closure_major_accepted_flags",
                       (closed.closed, closed.located, closed.corroborated),
                       (True, True, True)))
    cases.append(_case("closure_major_matched_ops", closed.matched_ops, 2))

    lost_action = _mini_action(revised_text="根本不存在的句子。")
    lost = classify_issue(mini_item, [lost_action], original_m, revised_m,
                          mini_policy, {})
    cases.append(_case("closure_major_missing_text",
                       lost.status, ST_OPEN_LOCATION))

    orphan = classify_issue(mini_item, [], original_m, revised_m,
                            mini_policy, {})
    cases.append(_case("closure_major_without_action",
                       orphan.status, ST_OPEN_MISSING))

    rejected_action = _mini_action(disposition=DISP_REJECTED,
                                  change_type=CHANGE_NONE,
                                  revised_text="",
                                  reason_code="out_of_scope",
                                  reason="该建议超出本文研究范围")
    rejected = classify_issue(_mini_item(severity=SEV_MAJOR),
                              [rejected_action], original_m, revised_m,
                              mini_policy, {})
    cases.append(_case("closure_major_rejected_not_closed",
                       (rejected.status, rejected.closed, rejected.acceptable),
                       (ST_DECLINED, False, False)))

    partial_action = _mini_action(disposition=DISP_PARTIAL,
                                  reason_code="out_of_scope",
                                  reason="仅采纳措辞部分，其余超出范围")
    partial = classify_issue(mini_item, [partial_action], original_m,
                             revised_m, mini_policy, matches)
    cases.append(_case("closure_major_partial_closed",
                       (partial.status, partial.closed, partial.acceptable),
                       (ST_PARTIAL, True, True)))

    minor_item = _mini_item(severity=SEV_MINOR)
    no_reason = _mini_action(disposition=DISP_REJECTED, change_type=CHANGE_NONE,
                             revised_text="")
    unjustified = classify_issue(minor_item, [no_reason], original_m,
                                 revised_m, mini_policy, {})
    cases.append(_case("closure_minor_rejected_without_reason",
                       (unjustified.status, unjustified.acceptable),
                       (ST_UNJUSTIFIED, False)))

    short_reason = _mini_action(disposition=DISP_REJECTED,
                                change_type=CHANGE_NONE, revised_text="",
                                reason_code="out_of_scope", reason="太短")
    too_short = classify_issue(minor_item, [short_reason], original_m,
                               revised_m, mini_policy, {})
    cases.append(_case("closure_minor_short_reason_unjustified",
                       too_short.status, ST_UNJUSTIFIED))

    valid_reason = _mini_action(disposition=DISP_REJECTED,
                                change_type=CHANGE_NONE, revised_text="",
                                reason_code="conflicts_with_evidence",
                                reason="该建议与本文已核对的数据相冲突")
    justified = classify_issue(minor_item, [valid_reason], original_m,
                               revised_m, mini_policy, {})
    cases.append(_case("closure_minor_reason_complete",
                       (justified.status, justified.acceptable),
                       (ST_DECLINED, True)))

    minor_closed = classify_issue(minor_item, [good_action], original_m,
                                  revised_m, mini_policy, matches)
    cases.append(_case("closure_minor_accepted_closed",
                       minor_closed.status, ST_CLOSED))

    info_item = _mini_item(severity=SEV_INFO, issue_id="X02")
    info_closure = classify_issue(info_item, [], original_m, revised_m,
                                  mini_policy, {})
    cases.append(_case("closure_info_no_action",
                       (info_closure.status, info_closure.acceptable),
                       (ST_INFO_NONE, True)))

    same_revised = Manuscript(version="v2", sections=[
        ManuscriptSection(section_id="methods", title="方法",
                          text="段落一。\n旧句子。"),
    ])
    stale_action = _mini_action(original_text="", revised_text="段落一。")
    stale_annotation, _a2, _b2 = attribute_ops(original_m, same_revised,
                                              [stale_action], mini_policy)
    stale_matches = coverage_of_actions(stale_annotation)
    stale = classify_issue(mini_item, [stale_action], original_m,
                           same_revised, mini_policy, stale_matches)
    cases.append(_case("closure_major_not_in_diff",
                       stale.status, ST_OPEN_DIFF))

    delete_action = _mini_action(change_type=CHANGE_DELETE,
                                 original_text="旧句子。", revised_text="")
    delete_annotation, _a3, _b3 = attribute_ops(original_m, revised_m,
                                                [delete_action], mini_policy)
    delete_matches = coverage_of_actions(delete_annotation)
    deleted = classify_issue(mini_item, [delete_action], original_m,
                             revised_m, mini_policy, delete_matches)
    cases.append(_case("closure_delete_action_located",
                       (deleted.located, deleted.corroborated),
                       (True, True)))

    # ---------- G. 整步结果：合成输入的已知量 ----------
    payload = _selftest_payload()
    bundle = _bundle_from(payload)
    cases.append(_case("bundle_issue_total", bundle.stats["issue_total"], 5))
    cases.append(_case("bundle_action_total", bundle.stats["action_total"], 5))
    cases.append(_case("bundle_orphan_actions",
                       bundle.stats["orphan_actions"], 0))
    cases.append(_case("bundle_major_closed", bundle.stats["major_closed"], 2))
    cases.append(_case("bundle_major_closure_rate",
                       bundle.stats["major_closure_rate"], 1.0))
    cases.append(_case("bundle_minor_unjustified",
                       bundle.stats["minor_unjustified"], 0))
    cases.append(_case("bundle_added_lines", bundle.stats["added_lines"], 4))
    cases.append(_case("bundle_removed_lines",
                       bundle.stats["removed_lines"], 3))
    cases.append(_case("bundle_unregistered_blocks",
                       bundle.stats["unregistered_blocks"], 1))
    cases.append(_case("bundle_unregistered_lines",
                       bundle.stats["unregistered_lines"], 1))
    cases.append(_case("bundle_unregistered_section",
                       bundle.unregistered[0].section_id, "methods"))
    cases.append(_case("bundle_unregistered_id",
                       bundle.unregistered[0].block_id, "U01"))
    cases.append(_case("bundle_quote_residual",
                       bundle.stats["quote_residual"], []))
    cases.append(_case("bundle_quote_total", bundle.stats["quote_total"], 2))
    cases.append(_case("bundle_status_sequence",
                       [item.status for item in bundle.closures],
                       [ST_CLOSED, ST_CLOSED, ST_CLOSED,
                        ST_DECLINED, ST_DEFERRED]))
    cases.append(_case("bundle_changed_sections",
                       bundle.stats["changed_sections"],
                       ["abstract", "methods", "results"]))
    cases.append(_case("bundle_located_lines_positive",
                       all(item.located_line > 0 for item in bundle.majors()),
                       True))
    cases.append(_case("bundle_criteria_all_ok",
                       all(row["ok"] for row in bundle.criteria), True))
    cases.append(_case("bundle_criteria_names",
                       [row["criterion"] for row in bundle.criteria],
                       list(CRITERIA_NAMES)))
    cases.append(_case("bundle_section_rows",
                       len(bundle.section_rows), 3))

    markdown = render_markdown(bundle)
    blocks = parse_markdown_blocks(markdown)
    cases.append(_case("report_headers_complete",
                       all(header in markdown
                           for header in MD_REQUIRED_HEADERS), True))
    cases.append(_case("report_has_synthetic_notice",
                       SELFTEST_NOTICE in markdown, True))
    cases.append(_case("report_blocks_nonempty",
                       all(blocks[key] for key in
                           ("acceptance", "closure", "major", "minor",
                            "diff")), True))
    cases.append(_case("report_accept_rows",
                       blocks["acceptance"].count("；满足"), 3))
    cases.append(_case("report_major_ids",
                       all(item.issue_id in blocks["major"]
                           for item in bundle.majors()), True))
    cases.append(_case("report_minor_ids",
                       all(item.issue_id in blocks["minor"]
                           for item in bundle.minors()), True))
    cases.append(_case("report_closure_ids",
                       all(item.issue_id in blocks["closure"]
                           for item in bundle.closures), True))
    revised_md = render_revised_markdown(bundle)
    cases.append(_case("revised_md_has_all_sections",
                       all((section.title or section.section_id) in revised_md
                           for section in bundle.parsed.revised.sections),
                       True))
    cases.append(_case("fingerprint_stable",
                       _bundle_from(payload).fingerprint,
                       bundle.fingerprint))
    changed = _clone(payload)
    changed["revised_manuscript"]["sections"][0]["text"] += "补一句说明。"
    cases.append(_case("fingerprint_changes_with_text",
                       _bundle_from(changed).fingerprint != bundle.fingerprint,
                       True))
    row = {"criterion": "demo", "measured": 1.0, "threshold": 1.0,
           "comparison": "ge"}
    cases.append(_case("criterion_recompute_ok",
                       recompute_criterion(row)[0], True))
    row_bad = dict(row, measured=0.5)
    cases.append(_case("criterion_recompute_fail",
                       recompute_criterion(row_bad)[0], False))
    parsed = parse_input(payload)
    cases.append(_case("parsed_input_roundtrip",
                       ParsedInput.from_dict(parsed.to_dict()).to_dict(),
                       parsed.to_dict()))
    match = match_upstream_issues(parsed, [{"issue_id": "M01"},
                                           {"issue_id": "M99"}])
    cases.append(_case("upstream_match_counts",
                       (match["matched_total"], match["missing_total"],
                        match["extra_total"]), (1, 4, 1)))
    cases.append(_case("upstream_match_unavailable",
                       match_upstream_issues(parsed, [])["available"], False))
    return cases


# ---------------------------------------------------------------------------
# 19. 步骤类
# ---------------------------------------------------------------------------


class Step087(Step):
    SPEC_NUM = 87
    # 修订本身由作者完成，逐条回复也需要作者确认；程序只做核对与记录。
    requires_human = True
    description = ("按模拟审稿逐条核对修订：验收 major 是否 100% 闭环、"
                   "minor 是否给出采纳/不采纳理由，用行级 LCS 计算两稿 "
                   "diff，列出未申报改动与原句残留，并输出修订稿与闭环表")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.parsed: ParsedInput | None = None
        self.bundle: RevisionBundle | None = None
        self.upstream_snapshots: list[UpstreamSnapshot] = []
        self.upstream_match: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        self.ctx.event("load_input", name=INPUT_NAME)
        payload = load_input(self.ctx)
        self.payload = payload
        parsed = parse_input(payload)
        self.parsed = parsed
        snapshots, upstream_issues = read_upstream(self.ctx)
        self.upstream_snapshots = snapshots
        self.upstream_match = match_upstream_issues(parsed, upstream_issues)
        self.bundle = build_bundle(parsed, snapshots, mode=self.ctx.mode,
                                   generated_at=io.utc_now_iso())
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        bundle = self.bundle
        if bundle is None:
            raise ReportBuildError("修订核对结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []
        written.append(store.write_csv(ARTIFACT_DIFF, section_diff_rows(bundle),
                                       DIFF_FIELDS))
        written.append(store.write_csv(ARTIFACT_CLOSURE, closure_rows(bundle),
                                       CLOSURE_FIELDS))
        written.append(store.write_text(ARTIFACT_REVISED,
                                        render_revised_markdown(bundle)))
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

        stats = bundle.stats
        match = self.upstream_match
        return self.ctx.result(
            artifacts=written,
            metrics={
                "issue_total": stats["issue_total"],
                "major_total": stats["major_total"],
                "minor_total": stats["minor_total"],
                "info_total": stats["info_total"],
                "major_closed": stats["major_closed"],
                "major_closure_rate": stats["major_closure_rate"],
                "minor_closed": stats["minor_closed"],
                "minor_justified": stats["minor_justified"],
                "minor_unjustified": stats["minor_unjustified"],
                "action_total": stats["action_total"],
                "accepted_total": stats["accepted_total"],
                "partial_total": stats["partial_total"],
                "rejected_total": stats["rejected_total"],
                "deferred_total": stats["deferred_total"],
                "orphan_actions": stats["orphan_actions"],
                "changed_sections": stats["changed_section_total"],
                "added_lines": stats["added_lines"],
                "removed_lines": stats["removed_lines"],
                "similarity": stats["similarity"],
                "similarity_method": stats["similarity_method"],
                "unregistered_blocks": stats["unregistered_blocks"],
                "unregistered_lines": stats["unregistered_lines"],
                "quote_total": stats["quote_total"],
                "quote_residual": len(stats["quote_residual"]),
                "word_growth": stats["word_growth"],
                "upstream_available": bundle.upstream_available(),
                "upstream_matched": match.get("matched_total", 0),
                "upstream_missing": match.get("missing_total", 0),
                "criteria_failed": sum(1 for row in bundle.criteria
                                       if not row["ok"]),
                "requires_human_confirmation": True,
                "fingerprint": bundle.fingerprint,
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
            },
            note=("修订稿与修订动作均由研究者提供；程序核对了 major 闭环、"
                  "minor 理由与两稿 diff，但逐条回复是否真正回应学术问题"
                  "仍须作者与导师人工确认"),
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
                          "修订核对结果未生成，无法核对产物", ARTIFACT_JSON)]
        state = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MD)
        revised_md = self._read_text(ARTIFACT_REVISED)
        try:
            policy = RevisionPolicy.from_dict(state.get("policy") or {})
        except PolicyError:
            policy = bundle.parsed.policy
        stats = _as_mapping(state.get("stats"))
        closures_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("closures"))]
        issues_state = [_as_mapping(item) for item in
                        _as_sequence(state.get("issues"))]
        actions_state = [_as_mapping(item) for item in
                         _as_sequence(state.get("actions"))]
        section_state = [_as_mapping(item) for item in
                         _as_sequence(state.get("section_diff"))]
        criteria_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("criteria"))]
        unregistered_state = [_as_mapping(item) for item in
                              _as_sequence(state.get("unregistered"))]
        rebuilt = True
        try:
            original = Manuscript.from_dict(
                _as_mapping(state.get("original_manuscript")))
            revised = Manuscript.from_dict(
                _as_mapping(state.get("revised_manuscript")))
        except ManuscriptError:
            original = None
            revised = None
            rebuilt = False
        checks: list[Check] = []

        # 1. 主产物存在且小节齐备
        present = [header for header in MD_REQUIRED_HEADERS
                   if header in markdown]
        checks.append(Check(
            name="main_report_complete",
            passed=(len(markdown) >= int(policy.min_log_chars)
                    and len(present) == len(MD_REQUIRED_HEADERS)),
            detail=(f"主产物 {len(markdown)} 字符（下限 "
                    f"{policy.min_log_chars}），必需小节 "
                    f"{len(present)}/{len(MD_REQUIRED_HEADERS)} 齐备"),
            evidence=ARTIFACT_MD))

        # 2. 修订稿产物与 JSON 快照一致
        headings = [text for _level, text in heading_lines(revised_md)]
        section_ok = bool(rebuilt) and all(
            (section.title or section.section_id) in headings
            for section in revised.sections)
        text_ok = bool(rebuilt) and all(
            contains_normalized(revised_md, section.text[:40])
            for section in revised.sections if section.text.strip())
        checks.append(Check(
            name="revised_manuscript_consistent",
            passed=(bool(revised_md) and section_ok and text_ok),
            detail=(f"章节标题 {len(headings)} 个，章节齐备={section_ok}，"
                    f"正文逐节落地={text_ok}"),
            evidence=ARTIFACT_REVISED))

        # 3. major 100% 闭环
        majors_state = [row for row in closures_state
                        if _as_str(row.get("severity")) == SEV_MAJOR]
        major_all_closed = bool(majors_state) and all(
            bool(row.get("closed")) and bool(row.get("acceptable"))
            for row in majors_state)
        checks.append(Check(
            name="major_closure_complete",
            passed=(major_all_closed
                    and abs(_as_float(stats.get("major_closure_rate"), -1.0)
                            - 1.0) <= 1e-9
                    and _as_int(stats.get("major_closed"), -1)
                    == len(majors_state)),
            detail=(f"major {len(majors_state)} 条，全部闭环="
                    f"{major_all_closed}，记录闭环率 "
                    f"{stats.get('major_closure_rate')}"),
            evidence=ARTIFACT_CLOSURE))

        # 4. major 闭环状态可由产物重算
        recomputed_bad: list[str] = []
        if rebuilt:
            try:
                action_objs = [RevisionAction.from_dict(row)
                               for row in actions_state]
                issue_objs = [ReviewItem.from_dict(row) for row in issues_state]
                annotation, _a, _b = attribute_ops(
                    original, revised, action_objs, policy)
                match_counts = coverage_of_actions(annotation)
                recomputed = evaluate_closures(
                    issue_objs, action_objs, original, revised, policy,
                    match_counts)
                recorded = {_as_str(row.get("issue_id")): row
                            for row in closures_state}
                for item in recomputed:
                    row = recorded.get(item.issue_id, {})
                    if _as_str(row.get("status")) != item.status:
                        recomputed_bad.append(item.issue_id)
            except (ClosureError, ActionSchemaError, IssueSchemaError,
                    ManuscriptError) as exc:
                recomputed_bad.append(f"重算异常:{exc}")
        else:
            recomputed_bad.append("产物稿件快照不可重建")
        checks.append(Check(
            name="major_closure_recomputed",
            passed=(bool(recomputed_bad) is False),
            detail=(f"重算 {len(majors_state)} 条 major 的闭环状态，"
                    f"不一致 {recomputed_bad[:4] or '无'}"),
            evidence=ARTIFACT_CLOSURE))

        # 5. minor 未闭环必须有理由（类别 + 正文长度）
        minors_state = [row for row in closures_state
                        if _as_str(row.get("severity")) == SEV_MINOR]
        unjustified: list[str] = []
        for row in minors_state:
            if bool(row.get("closed")):
                continue
            code = _as_str(row.get("reason_code"))
            body = _as_str(row.get("reason"))
            if code not in REASON_CODES \
                    or len(body) < int(policy.min_reject_reason_chars) \
                    or not bool(row.get("reason_ok")):
                unjustified.append(_as_str(row.get("issue_id")))
        checks.append(Check(
            name="minor_reason_complete",
            passed=(not unjustified
                    and _as_int(stats.get("minor_unjustified"), -1) == 0
                    and len(minors_state) == _as_int(stats.get("minor_total"), -1)),
            detail=(f"minor {len(minors_state)} 条，未闭环 "
                    f"{sum(1 for row in minors_state if not row.get('closed'))}"
                    f" 条，理由不合格 {unjustified[:4] or '无'}"),
            evidence=ARTIFACT_CLOSURE))

        # 6. 闭环表覆盖全部意见且顺序一致
        try:
            closure_csv = io.read_csv(self.store.resolve(ARTIFACT_CLOSURE))
        except (FileNotFoundError, OSError, ValueError):
            closure_csv = []
        csv_ids = [_as_str(row.get("issue_id")) for row in closure_csv]
        issue_ids = [_as_str(row.get("issue_id")) for row in issues_state]
        checks.append(Check(
            name="closure_table_covers_all_issues",
            passed=(bool(closure_csv) and csv_ids == issue_ids
                    and len(set(csv_ids)) == len(csv_ids)),
            detail=(f"CSV {len(csv_ids)} 行 / 意见 {len(issue_ids)} 条，"
                    f"顺序一致={csv_ids == issue_ids}"),
            evidence=ARTIFACT_CLOSURE))

        # 7. 处置计数与动作台账自洽
        disposition_sum = (_as_int(stats.get("accepted_total"), -1)
                           + _as_int(stats.get("partial_total"), -1)
                           + _as_int(stats.get("rejected_total"), -1)
                           + _as_int(stats.get("deferred_total"), -1))
        claimed: dict[str, int] = {}
        for row in closures_state:
            for action_id in _as_sequence(row.get("action_ids")):
                key = _as_str(action_id)
                claimed[key] = claimed.get(key, 0) + 1
        known_actions = {_as_str(row.get("action_id")): row
                         for row in actions_state}
        duplicates = [key for key, value in claimed.items() if value > 1]
        orphan_claims = [key for key in claimed if key not in known_actions]
        covered_actions = sum(1 for key in known_actions if key in claimed)
        checks.append(Check(
            name="disposition_totals_consistent",
            passed=(disposition_sum == len(actions_state)
                    and _as_int(stats.get("action_total"), -1)
                    == len(actions_state)
                    and not duplicates and not orphan_claims
                    and covered_actions
                    == len(actions_state)
                    - _as_int(stats.get("orphan_actions"), 0)),
            detail=(f"处置合计 {disposition_sum} / 动作 {len(actions_state)}；"
                    f"重复认领 {duplicates[:3] or '无'}；"
                    f"未知动作引用 {orphan_claims[:3] or '无'}"),
            evidence=ARTIFACT_JSON))

        # 8. 全局 diff 可由两稿文本重算
        diff_bad: list[str] = []
        if rebuilt:
            recomputed_stats = line_diff_stats(original.lines(), revised.lines())
            similarity, method = text_similarity(original.full_text(),
                                                 revised.full_text())
            for key in ("added_lines", "removed_lines", "unchanged_lines"):
                if _as_int(stats.get(key), -1) != recomputed_stats[key]:
                    diff_bad.append(key)
            if abs(_as_float(stats.get("similarity"), -1.0)
                   - float(similarity)) > 1e-6:
                diff_bad.append("similarity")
            if _as_str(stats.get("similarity_method")) != method:
                diff_bad.append("similarity_method")
        else:
            diff_bad.append("稿件快照不可重建")
        checks.append(Check(
            name="global_diff_recomputed",
            passed=not diff_bad,
            detail=(f"重算增删行/相似度，不一致 {diff_bad or '无'}"),
            evidence=ARTIFACT_DIFF))

        # 9. 分节差异表可逐行重算
        section_bad: list[str] = []
        if rebuilt:
            for row in section_state:
                section_id = _as_str(row.get("section_id"))
                left = original.section(section_id)
                right = revised.section(section_id)
                recomputed = line_diff_stats(
                    split_lines(left.text if left is not None else ""),
                    split_lines(right.text if right is not None else ""))
                if _as_int(row.get("added_lines"), -1) != recomputed["added_lines"] \
                        or _as_int(row.get("removed_lines"), -1) != recomputed["removed_lines"]:
                    section_bad.append(section_id)
        else:
            section_bad.append("稿件快照不可重建")
        checks.append(Check(
            name="section_diff_recomputed",
            passed=(bool(section_state) and not section_bad),
            detail=(f"分节 {len(section_state)} 行，重算不一致 "
                    f"{section_bad[:4] or '无'}"),
            evidence=ARTIFACT_DIFF))

        # 10. 采纳类动作的新文本必须能在修订稿定位
        unlocated: list[str] = []
        if rebuilt:
            recorded = {_as_str(row.get("issue_id")): row
                        for row in closures_state}
            for row in actions_state:
                disposition = _as_str(row.get("disposition"))
                if disposition not in (DISP_ACCEPTED, DISP_PARTIAL):
                    continue
                action = RevisionAction.from_dict(row)
                info = locate_action(action, original, revised)
                closure_row = recorded.get(action.issue_id, {})
                if not info["located"] or not bool(closure_row.get("located")):
                    unlocated.append(action.action_id)
        else:
            unlocated.append("稿件快照不可重建")
        checks.append(Check(
            name="accepted_actions_located",
            passed=not unlocated,
            detail=(f"采纳类动作定位失败 {unlocated[:4] or '无'}（共 "
                    f"{sum(1 for row in actions_state if row.get('disposition') in (DISP_ACCEPTED, DISP_PARTIAL))} 条）"),
            evidence=ARTIFACT_REVISED))

        # 11. 每条采纳类动作都要有 diff 行佐证
        corroboration_bad: list[str] = []
        if rebuilt:
            action_objs = [RevisionAction.from_dict(row)
                           for row in actions_state]
            annotation, _a, _b = attribute_ops(original, revised, action_objs,
                                              policy)
            match_counts = coverage_of_actions(annotation)
            recorded = {_as_str(row.get("issue_id")): row
                        for row in closures_state}
            for action in action_objs:
                if action.disposition not in (DISP_ACCEPTED, DISP_PARTIAL):
                    continue
                if int(match_counts.get(action.action_id, 0)) <= 0:
                    corroboration_bad.append(action.action_id)
                closure_row = recorded.get(action.issue_id, {})
                if bool(closure_row.get("corroborated")) != bool(
                        int(match_counts.get(action.action_id, 0)) > 0):
                    corroboration_bad.append(f"{action.action_id}:标记不符")
        else:
            corroboration_bad.append("稿件快照不可重建")
        checks.append(Check(
            name="diff_corroborates_every_accepted_action",
            passed=not corroboration_bad,
            detail=(f"缺少 diff 佐证的动作 {corroboration_bad[:4] or '无'}"),
            evidence=ARTIFACT_DIFF))

        # 12. 未申报改动必须被列出
        recomputed_blocks = 0
        recomputed_ids: list[str] = []
        if rebuilt:
            action_objs = [RevisionAction.from_dict(row)
                           for row in actions_state]
            annotation, _a, _b = attribute_ops(original, revised, action_objs,
                                              policy)
            blocks = collect_unregistered(annotation)
            recomputed_blocks = len(blocks)
            recomputed_ids = [block.block_id for block in blocks]
        recorded_ids = [_as_str(row.get("block_id"))
                        for row in unregistered_state]
        listed = all(block_id in markdown for block_id in recomputed_ids)
        checks.append(Check(
            name="unregistered_changes_declared",
            passed=(rebuilt
                    and recomputed_blocks
                    == _as_int(stats.get("unregistered_blocks"), -1)
                    and recomputed_ids == recorded_ids
                    and listed),
            detail=(f"重算未申报块 {recomputed_blocks} 个，记录 "
                    f"{len(recorded_ids)} 个，报告逐块列出={listed}"),
            evidence=ARTIFACT_MD))

        # 13. major 原句必须退场（除结构性问题无原句）
        quotes_state = [row for row in issues_state
                        if _as_str(row.get("severity")) == SEV_MAJOR
                        and _as_str(row.get("quote"))]
        residual: list[str] = []
        if rebuilt:
            for row in quotes_state:
                if contains_normalized(revised.full_text(),
                                       _as_str(row.get("quote"))):
                    residual.append(_as_str(row.get("issue_id")))
        else:
            residual.append("稿件快照不可重建")
        checks.append(Check(
            name="major_quotes_retired",
            passed=(not residual
                    and _as_sequence(stats.get("quote_residual")) == []),
            detail=(f"带原句的 major {len(quotes_state)} 条，原句仍残留 "
                    f"{residual[:4] or '无'}"),
            evidence=ARTIFACT_MD))

        # 14. 报告机器可复读块与产物内容一致
        blocks = parse_markdown_blocks(markdown)
        criterion_names = [_as_str(row.get("criterion"))
                           for row in criteria_state]
        accept_ok = (all(name in blocks["acceptance"]
                         for name in criterion_names)
                     and blocks["acceptance"].count("；满足")
                     == len(criteria_state))
        closure_listed = all(_as_str(row.get("issue_id")) in blocks["closure"]
                             for row in closures_state)
        major_listed = all(_as_str(row.get("issue_id")) in blocks["major"]
                           for row in majors_state)
        minor_listed = all(_as_str(row.get("issue_id")) in blocks["minor"]
                           for row in minors_state)
        checks.append(Check(
            name="report_blocks_consistent",
            passed=(accept_ok and closure_listed and major_listed
                    and minor_listed),
            detail=(f"判据段={accept_ok}，闭环段={closure_listed}，"
                    f"major 段={major_listed}，minor 段={minor_listed}"),
            evidence=ARTIFACT_MD))

        # 15. 指纹可由 JSON 载荷重算
        fingerprint_payload = state.get("fingerprint_payload")
        recomputed_fp = sha256_obj(fingerprint_payload) if fingerprint_payload else ""
        checks.append(Check(
            name="fingerprint_recomputable",
            passed=(bool(recomputed_fp)
                    and recomputed_fp == _as_str(state.get("fingerprint"))
                    == bundle.fingerprint),
            detail=(f"重算 {recomputed_fp[:16]}… vs 记录 "
                    f"{_as_str(state.get('fingerprint'))[:16]}…"),
            evidence=ARTIFACT_JSON))

        # 16. 上游快照如实记录（可用者 SHA 必须与盘上一致）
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
                    if actual != _as_str(row.get("sha256")):
                        upstream_bad.append(f"{row.get('step')}:SHA不符")
                if _as_int(row.get("parsed"), -1) < 0:
                    upstream_bad.append(f"{row.get('step')}:条目数非法")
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

        # 17. 上游意见对齐计数自洽
        match = _as_mapping(state.get("upstream_match"))
        local_total = _as_int(match.get("local_total"), -1)
        matched_total = _as_int(match.get("matched_total"), -1)
        missing_total = _as_int(match.get("missing_total"), -1)
        extra_total = _as_int(match.get("extra_total"), -1)
        match_ok = (local_total == len(issues_state)
                    and matched_total + missing_total == local_total
                    and matched_total >= 0 and extra_total >= 0
                    and (matched_total <= _as_int(match.get("upstream_total"), 0)
                         if match.get("available") else matched_total == 0))
        checks.append(Check(
            name="upstream_match_consistent",
            passed=match_ok,
            detail=(f"本地 {local_total} 条，匹配 {matched_total} / 缺失 "
                    f"{missing_total} / 上游多出 {extra_total}"),
            evidence=ARTIFACT_JSON))

        # 18. 判据行可机械复算且本次全部满足
        criteria_bad: list[str] = []
        for row in criteria_state:
            ok, detail = recompute_criterion(row)
            if ok != bool(row.get("ok")) or not bool(row.get("ok")):
                criteria_bad.append(detail)
        checks.append(Check(
            name="acceptance_criteria_recomputable",
            passed=(len(criteria_state) >= 3
                    and [_as_str(row.get("criterion")) for row in criteria_state]
                    == list(CRITERIA_NAMES)
                    and not criteria_bad),
            detail=(f"判据 {len(criteria_state)} 行，不满足/不可复算 "
                    f"{criteria_bad[:3] or '无'}"),
            evidence=ARTIFACT_JSON))

        # 19. 内嵌自测规模与结果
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

        # 20. 模式与合成声明一致
        mode = _as_str(state.get("mode")) or self.ctx.mode
        notice_present = SELFTEST_NOTICE in markdown
        checks.append(Check(
            name="mode_notice_consistent",
            passed=(notice_present if mode == "selftest"
                    else not notice_present),
            detail=(f"模式 {mode}，合成声明="
                    f"{'存在' if notice_present else '不存在'}"),
            evidence=ARTIFACT_MD))

        # 21. 人工确认声明
        checks.append(Check(
            name="human_confirmation_disclaimer",
            passed=(self.requires_human
                    and "不替代作者的实际修改" in markdown
                    and "程序不生成研究内容" in markdown),
            detail="requires_human=True 且报告含两条人工确认声明",
            evidence=ARTIFACT_MD))

        # 22. 词数统计可由两稿重算
        words_ok = False
        if rebuilt:
            words_ok = (_as_int(stats.get("original_words"), -1)
                        == original.words()
                        and _as_int(stats.get("revised_words"), -1)
                        == revised.words()
                        and _as_float(stats.get("word_growth"), -9.0)
                        >= float(policy.min_word_growth) - 1e-9)
        checks.append(Check(
            name="word_counts_recomputed",
            passed=words_ok,
            detail=(f"原稿 {stats.get('original_words')} 词 / 修订稿 "
                    f"{stats.get('revised_words')} 词，变化率 "
                    f"{stats.get('word_growth')}"),
            evidence=ARTIFACT_JSON))
        return checks


STEP_CLASS = Step087


# ---------------------------------------------------------------------------
# 20. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 087 revision_by_review：按模拟审稿逐条核对修订")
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




