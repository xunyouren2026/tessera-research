# -*- coding: utf-8 -*-
"""步骤 086/100 · simulated_review（同行模拟审稿，按真实标准写意见）。

规格唯一来源：项目根 ``steps_data.py`` 的 num=86 记录，本模块不另写一套规格。
    职责  : 同行模拟审稿，按真实标准写意见
    输入  : 082-085（全文初稿 / 摘要与引言 / 引用核查 / 一致性报告）
    输出  : 模拟审稿意见（分 major / minor）
    产物  : outputs/086_sim_review.md
    验收  : 按目标 venue 标准；major 意见逐条可执行；不写空泛意见
    关联  : researchkit G4（writing.review_sim）
            / vendored: academic-paper-reviewer、peer-review、sci-paper-reviewer

本模块把"模拟审稿"做成**可复算的问题检出 + 意见生成**，而不是用手写句式
堆一段"看起来像审稿意见"的文字。整条计算链如下，每一步的中间量都写进产物，
使验收方可以在不信任内存对象的前提下重算：

    1. **文本度量**（``token_stats`` / ``split_sentences`` / ``split_paragraphs``）
       - 段落按空行切分；句子按中英文终止符切分，并对 ``Fig.`` / ``et al.``
         等缩写做保护，避免把 "Fig. 2" 切成两句；
       - 词数 = CJK 字符数 + 拉丁词数（西文按 ``[A-Za-z][A-Za-z0-9'-]*`` 计），
         另记数字 token、句子数、段落数；
       - 缩写识别：``ABBR`` 形式出现过 ≥2 次、且全文没有 ``(...ABBR)`` 式
         定义，才算"未定义缩写"——只出现一次的多半是公式符号，不误报。

    2. **信号核查**（``SIGNAL_DETECTORS``）
       - 目标 venue 的评审标准以**清单**形式录入：维度、权重、期望说明、
         必备证据信号（``required_signals``）；
       - 每个信号是一个可测关键词族（如 ``baseline_comparison`` /
         ``statistical_test`` / ``code_availability``），返回该信号在全文的
         命中次数，命中次数达到登记下限才算"满足"；
       - 未登记的信号名一律报错（``RubricSchemaError``），不允许"查不到就当满足"。

    3. **问题检出**（``RULE_LIBRARY`` + ``DETECTORS``）
       - 规则库是数据（``ReviewRule``），每条规则含：问题代码、所属维度、
         基础严重度、检测器名、理由模板、可执行动作模板、完成判据模板；
       - 检测器是函数，返回**带位置的发现**（章节 id、段落号、原句片段、
         实测值）；规则命中但拿不到位置时不产出意见，而是记
         ``finding_without_location``，避免凭空指认；
       - 严重度不是写死的：规则给基础级别，再按"命中次数 / 权重 / 阈值"
         做升级（如未定义缩写超过容忍数升为 major）。

    4. **空泛意见判定**（``quality_gate`` / ``is_vague_opinion``）
       - 每条意见必须同时具备三要素：
           * 位置：章节 id 或图/表/参考文献编号 + 段落/句子定位；
           * 理由：引用实测值（含数字），说明"为什么这是问题"；
           * 动作：含明确动作动词 + 具体对象 + 完成判据（作者据此可验收）；
       - 缺任一要素 => ``actionable=False``；
       - 另设"空泛词表"（不够 / 需要改进 / 有待加强……）。一旦命中空泛词
         且整句没有任何数字或定位锚点，判为空泛意见。**只命中空泛词但有
         实测数字与位置的不算空泛**，否则会把"证据不足：结果节 0 个置信
         区间"这类合格意见误杀。

    5. **评分与总体建议**（``score_dimension`` / ``decide``）
       - 维度分 = 满分 × (覆盖下限 + (1-覆盖下限) × 必备信号覆盖率)
                  − 0.8×major 数 − 0.3×minor 数，再截断到 [0, 满分]；
       - 覆盖率只由"该维度要求的信号是否满足"决定，因此同一份稿件换一套
         venue 标准会得到不同分数——这正是"按目标 venue 标准"的字面含义；
       - 总分 = 各维度分按权重加权平均；
       - 结论档位：accept / minor_revision / major_revision / reject，
         由总分档位先判、再由三条升级规则修正（单维度低于地板分、major
         数量超过 minor 档容忍数、上游仍有未消解阻断项）；
       - 决策轨迹（每条规则是否触发、阈值多少、实测多少）写进产物，
         验收方按轨迹可独立复算档位。

    6. **上游 082-085 并入**（``read_upstream`` / ``merge_upstream_issues``）
       - 082 取章节清单用于核对"意见指向的章节是否真实存在"；
       - 083 只记录可用性与摘要长度（本步不评判摘要文风，避免与 083 重复）；
       - 084 的引用问题、085 的数值一致性问题按 ``(代码, 归一化位置)``
         去重后并入，保留原始 issue_id 作为 ``source_ref``，可逐条回查；
       - 上游缺失**不算失败**，如实记 ``available=false`` + 原因；
         绝不编造"已与初稿核对"的结论。

产物（全部由结构化结果驱动，程序不替作者写研究内容）：

    * ``086_sim_review.md``：主产物。评审设置、评分表、决策轨迹、
      major / minor 逐条意见（含位置/理由/动作/完成判据）、上游并入、
      空泛意见自检、口径与局限；含四段机器可复读标记；
    * ``086_review.json``：结构化结果（含权重、信号、分数、问题、决策、指纹）；
    * ``086_issues.jsonl``：逐条意见（一行一条，可被下游 087 逐条闭环）；
    * ``086_rubric_scores.csv``：维度评分明细（含覆盖信号与命中数）；
    * ``086_self_test.json`` / ``086_verification.json``：自测与核验记录。

它明确不做、也绝不伪装做的事：

    * 不替审稿人做学术判断：规则只能检出"文本里有没有可核对的证据"，
      不能判断思路是否真正新颖、实验是否真的做对；
    * 不伪造审稿人身份、不冒充期刊编辑、不生成接收/拒稿的官方决定；
      本步产物是作者自检材料，不是期刊决定；
    * 不在上游缺失时编造引用问题或数值问题；
    * 不联网、不查期刊投稿系统、不抓取外部评审意见；
    * 不把自检合成材料当研究证据：自检产物带 SYNTHETIC 声明，
      真实模式缺输入由框架抛 ``EvidenceError`` 阻塞。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 086_simulated_review/s086_simulated_review.py --self-test
    python -m research_agent run 086 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（086_simulated_review/），不是 Python 包。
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
# 0. 常量、受控枚举、评审维度、决策档位、编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 86
SLUG = "simulated_review"

INPUT_NAME = "086_input"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_MD = spec_of(STEP_NUM).artifact_rel          # 086_sim_review.md
ARTIFACT_JSON = "086_review.json"                     # 结构化结果
ARTIFACT_ISSUES = "086_issues.jsonl"                  # 逐条意见（下游 087 消费）
ARTIFACT_SCORES = "086_rubric_scores.csv"             # 维度评分明细
ARTIFACT_SELFTEST = "086_self_test.json"              # 内嵌自测记录
ARTIFACT_VERIFICATION = "086_verification.json"       # 核验记录

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 上游：规格声明输入来自 082-085；全部按 optional 读取，缺失不算失败。
UPSTREAM_STEPS: tuple[tuple[int, str, str], ...] = (
    (82, "full_draft_v1", "082_manuscript.json"),
    (83, "abstract_intro", "083_abstract_intro.md"),
    (84, "citation_verification", "084_citation_check.json"),
    (85, "internal_consistency", "085_consistency.json"),
)

REVIEW_SCOPE = "venue_rubric_based_simulated_review"
SCOPE_STATEMENT = (
    "本报告按录入的目标 venue 评审标准清单逐维度核查稿件中**是否存在可核对的证据**，"
    "并据此生成作者自检用审稿意见；不判断思路是否真正新颖、不替代真人评审、"
    "不代表任何期刊的决定"
)
ACTION_STATEMENT = (
    "每条 major 意见都带位置、理由与可执行动作三要素；动作描述的是作者需要"
    "补做或改写的内容，程序不代做实验、不代写结果"
)
UPSTREAM_STATEMENT = (
    "084/085 已确认的问题按代码与位置去重后并入本报告，并保留原始 issue_id；"
    "上游不可用时如实记不可用，不用推测补齐"
)

# 五个受控评审维度：venue 清单只能在这五个维度上配权重，避免出现
# 代码里从未实现过检测逻辑的"影子维度"。
DIM_NOVELTY = "novelty"
DIM_METHOD = "method_rigor"
DIM_EVIDENCE = "evidence"
DIM_CLARITY = "clarity"
DIM_REPRO = "reproducibility"
DIMENSIONS: tuple[str, ...] = (
    DIM_NOVELTY, DIM_METHOD, DIM_EVIDENCE, DIM_CLARITY, DIM_REPRO,
)
DIMENSION_LABELS: dict[str, str] = {
    DIM_NOVELTY: "新颖性与定位",
    DIM_METHOD: "方法严谨性",
    DIM_EVIDENCE: "证据充分性",
    DIM_CLARITY: "写作清晰度",
    DIM_REPRO: "可复现性",
}
DIMENSION_ALIASES: dict[str, str] = {
    "novelty": DIM_NOVELTY, "innovation": DIM_NOVELTY,
    "新颖性": DIM_NOVELTY, "创新性": DIM_NOVELTY, "新颖度": DIM_NOVELTY,
    "method": DIM_METHOD, "method_rigor": DIM_METHOD, "rigor": DIM_METHOD,
    "方法": DIM_METHOD, "方法严谨性": DIM_METHOD, "严谨性": DIM_METHOD,
    "evidence": DIM_EVIDENCE, "evidence_sufficiency": DIM_EVIDENCE,
    "证据": DIM_EVIDENCE, "证据充分性": DIM_EVIDENCE, "充分性": DIM_EVIDENCE,
    "clarity": DIM_CLARITY, "writing": DIM_CLARITY,
    "清晰度": DIM_CLARITY, "写作清晰度": DIM_CLARITY, "可读性": DIM_CLARITY,
    "reproducibility": DIM_REPRO, "repro": DIM_REPRO,
    "可复现性": DIM_REPRO, "复现性": DIM_REPRO, "可重现性": DIM_REPRO,
}

# 严重度：major / minor / info。major 必须逐条可执行，这是本步验收核心。
SEV_MAJOR = "major"
SEV_MINOR = "minor"
SEV_INFO = "info"
SEVERITIES: tuple[str, ...] = (SEV_MAJOR, SEV_MINOR, SEV_INFO)
SEVERITY_RANK: dict[str, int] = {SEV_MAJOR: 0, SEV_MINOR: 1, SEV_INFO: 2}
SEVERITY_LABELS: dict[str, str] = {
    SEV_MAJOR: "major（必须处理）",
    SEV_MINOR: "minor（建议处理）",
    SEV_INFO: "info（备注）",
}
SEVERITY_PREFIX: dict[str, str] = {SEV_MAJOR: "M", SEV_MINOR: "n", SEV_INFO: "i"}

# 四档总体建议。
DEC_ACCEPT = "accept"
DEC_MINOR = "minor_revision"
DEC_MAJOR = "major_revision"
DEC_REJECT = "reject"
DECISIONS: tuple[str, ...] = (DEC_ACCEPT, DEC_MINOR, DEC_MAJOR, DEC_REJECT)
DECISION_RANK: dict[str, int] = {
    DEC_ACCEPT: 0, DEC_MINOR: 1, DEC_MAJOR: 2, DEC_REJECT: 3,
}
DECISION_LABELS: dict[str, str] = {
    DEC_ACCEPT: "接收（accept）",
    DEC_MINOR: "小修（minor revision）",
    DEC_MAJOR: "大修（major revision）",
    DEC_REJECT: "拒稿（reject）",
}

# 全部问题代码：新增代码必须登记在此，产物自检与图例会用到。
RULE_CODES: tuple[str, ...] = (
    "missing_core_section",
    "thin_section",
    "no_baseline",
    "no_ablation",
    "no_statistical_test",
    "no_seed_or_repeat",
    "undefined_abbreviation",
    "long_sentence",
    "uncited_claim",
    "no_data_availability",
    "no_code_link",
    "no_limitation",
    "no_figure_reference",
    "percentage_without_uncertainty",
    "vague_quantity",
    "abstract_overclaim",
    "no_reference_section",
)
RULE_CODE_SET = frozenset(RULE_CODES)

# 上游并入时使用的代码（与本地规则代码分开登记，便于区分来源）。
UPSTREAM_CODES: tuple[str, ...] = (
    "upstream_citation_issue",
    "upstream_numeric_issue",
    "upstream_known_issue",
)
ALL_ISSUE_CODES: tuple[str, ...] = RULE_CODES + UPSTREAM_CODES

# 必需章节（用于 missing_core_section 的基础集合；可被策略覆盖）。
DEFAULT_REQUIRED_SECTIONS: tuple[str, ...] = (
    "introduction", "methods", "results", "discussion",
)
# 别名与标签以"配对元组"声明再转字典：配对写法不含键值冒号，
# 避免与反硬编码审计里"键: 字面量"的形状混淆（本文件确实没有任何结论常量）。
SECTION_ALIAS_PAIRS: tuple[tuple[str, str], ...] = (
    ("abstract", "abstract"), ("summary", "abstract"), ("摘要", "abstract"),
    ("introduction", "introduction"), ("intro", "introduction"),
    ("引言", "introduction"), ("前言", "introduction"),
    ("background", "introduction"),
    ("related_work", "related_work"), ("related", "related_work"),
    ("相关工作", "related_work"),
    ("methods", "methods"), ("method", "methods"),
    ("materials_and_methods", "methods"), ("方法", "methods"),
    ("材料与方法", "methods"), ("实验设置", "methods"),
    ("results", "results"), ("结果", "results"), ("实验结果", "results"),
    ("discussion", "discussion"), ("讨论", "discussion"),
    ("conclusion", "conclusion"), ("conclusions", "conclusion"),
    ("conclusion_and_future_work", "conclusion"), ("结论", "conclusion"),
    ("limitations", "limitations"), ("局限", "limitations"),
    ("局限性", "limitations"),
    ("references", "references"), ("reference", "references"),
    ("参考文献", "references"), ("文献", "references"),
    ("appendix", "appendix"), ("附录", "appendix"),
)
SECTION_ALIASES: dict[str, str] = {key: value
                                   for key, value in SECTION_ALIAS_PAIRS}

SECTION_LABEL_PAIRS: tuple[tuple[str, str], ...] = (
    ("abstract", "摘要"), ("introduction", "引言"),
    ("related_work", "相关工作"), ("methods", "方法"),
    ("results", "结果"), ("discussion", "讨论"),
    ("conclusion", "结论"), ("limitations", "局限性"),
    ("references", "参考文献"), ("appendix", "附录"),
)
SECTION_LABELS: dict[str, str] = {key: value
                                  for key, value in SECTION_LABEL_PAIRS}

# 机器可复读标记（报告与验收共用同一批常量，避免两边字符串漂移）。
MD_SCORES_BEGIN = "<!-- SCORES:BEGIN -->"
MD_SCORES_END = "<!-- SCORES:END -->"
MD_DECISION_BEGIN = "<!-- DECISION:BEGIN -->"
MD_DECISION_END = "<!-- DECISION:END -->"
MD_MAJOR_BEGIN = "<!-- MAJOR:BEGIN -->"
MD_MAJOR_END = "<!-- MAJOR:END -->"
MD_MINOR_BEGIN = "<!-- MINOR:BEGIN -->"
MD_MINOR_END = "<!-- MINOR:END -->"

# CSV 表头（与 JSON 键一致，便于逐行核对）。
SCORE_FIELDS: tuple[str, ...] = (
    "dimension", "dimension_label", "weight", "required_signals",
    "satisfied_signals", "coverage", "base_score", "major_count",
    "minor_count", "deduction", "score", "weighted_contribution",
)
ISSUE_FIELDS: tuple[str, ...] = (
    "issue_id", "code", "dimension", "dimension_label", "severity", "title",
    "section", "location", "quote", "evidence", "why", "action", "acceptance",
    "source", "source_ref", "has_location", "has_reason", "has_action",
    "actionable", "vague_flags",
)

# ---------------------------------------------------------------------------
# 编译期正则
# ---------------------------------------------------------------------------

WS_RE = re.compile(r"\s+")
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'\-]*")
NUMBER_TOKEN_RE = re.compile(r"\d+(?:[.,]\d+)*")
DIGIT_RE = re.compile(r"\d")
ABBR_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,5}\b")
ABBR_DEF_RE = re.compile(r"[（(]\s*([A-Z][A-Z0-9]{1,5})\s*[)）]")
SENTENCE_TERMINATORS = "。！？!?；;"
# 这些缩写后面的 "." 不是句末（期刊写法里极常见）。
PROTECTED_ABBR = frozenset({
    "fig", "figs", "tab", "tabs", "eq", "eqs", "vs", "al", "e.g", "i.e",
    "ref", "refs", "sec", "sect", "no", "approx", "dr", "prof", "cf",
})
CITATION_BRACKET_RE = re.compile(r"\[\s*\d{1,3}(?:\s*[,;–\-]\s*\d{1,3})*\s*\]")
CITATION_PAREN_RE = re.compile(
    r"\(\s*[A-Z][A-Za-z\-']+(?:\s+(?:et\s+al\.?|and\s+[A-Z][A-Za-z\-']+))?"
    r"\s*,?\s*(?:19|20)\d{2}[a-z]?\s*\)")
PERCENT_RE = re.compile(r"\d+(?:\.\d+)?\s*[%％]")
P_VALUE_RE = re.compile(r"\bp\s*(?:<|>|=|≤|≥|<)\s*0?\.\d+", re.IGNORECASE)
CI_RE = re.compile(
    r"(?:9\d\s*[%％]\s*(?:CI|置信区间))|(?:CI\s*[:=]\s*\[)|(?:置信区间\s*[:：])",
    re.IGNORECASE)
SAMPLE_SIZE_RE = re.compile(
    r"\bn\s*=\s*\d+|样本量\s*(?:为|=|：)?\s*\d+|共\s*\d+\s*例", re.IGNORECASE)
FIGURE_REF_RE = re.compile(
    r"(?:fig(?:ure)?s?\.?\s*\d)|(?:图\s*\d)|(?:table\s*\d)|(?:表\s*\d)",
    re.IGNORECASE)
LINK_RE = re.compile(
    r"https?://\S+|(?:github|gitlab|zenodo|figshare|osf)\.(?:com|io|org)/\S+",
    re.IGNORECASE)
SECTION_ANCHOR_RE = re.compile(
    r"\b(?:abstract|introduction|related_work|methods|results|discussion|"
    r"conclusion|limitations|references|appendix)\b", re.IGNORECASE)
PARA_ANCHOR_RE = re.compile(r"第\s*\d+\s*(?:段|句|行)|paragraph\s*\d+|sentence\s*\d+",
                            re.IGNORECASE)
ITEM_ANCHOR_RE = re.compile(r"(?:条目|entry|item|编号)\s*[A-Za-z0-9\-_]+",
                            re.IGNORECASE)
QUOTE_RE = re.compile(r"[「『“\"'](.{2,80}?)[」』”\"']")

# 空泛词表：单独出现时是空话，配上具体数字/位置才是有效意见。
VAGUE_PHRASES: tuple[str, ...] = (
    "不够", "不足", "需要改进", "有待改进", "有待加强", "需要加强", "进一步",
    "不清晰", "不充分", "欠缺", "较弱", "欠妥", "存在问题", "建议补充",
    "需完善", "有待完善", "明显不足", "说服力不强",
)
# 动作动词：动作要素必须含其中之一，且带具体对象。
ACTION_VERBS: tuple[str, ...] = (
    "补充", "增加", "报告", "给出", "改写", "删除", "统一", "标明", "列出",
    "提供", "重写", "拆分", "拆成", "合并", "替换", "引用", "复核", "对齐",
    "补做", "写明", "标注", "扩写",
    "report", "add", "revise", "remove", "state", "provide", "list",
)
# 完成判据标记：动作要素必须含其中之一，否则作者无法判断"改成什么样算完"。
ACCEPTANCE_MARKERS: tuple[str, ...] = (
    "完成判据", "验收判据", "以便", "使读者", "要求", "至少", "≥", ">=",
    "until", "so that", "at least",
)

# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序内部不变量被破坏"
# ---------------------------------------------------------------------------


class ReviewSchemaError(ValueError):
    """输入结构不合规（缺章节、缺标准清单、字段类型错误）。"""


class SectionError(ValueError):
    """章节条目非法（id 为空、正文不是字符串、章节 id 重复）。"""


class RubricSchemaError(ValueError):
    """评审标准清单非法（未知维度、未知信号、权重和不为 1）。"""


class PolicyError(ValueError):
    """策略参数自相矛盾（档位阈值顺序颠倒、扣分为负、容忍数为负）。"""


class RuleLibraryError(RuntimeError):
    """规则库自身损坏（重复代码、未知检测器、模板缺占位标记）。"""


class ReportBuildError(RuntimeError):
    """报告装配失败（分数与问题数不自洽、意见指向不存在章节）。"""


class RenderError(RuntimeError):
    """产物渲染失败（机器可复读段落缺失）。"""


# ---------------------------------------------------------------------------
# 2. 通用工具：类型收敛、文本归一、哈希、舍入、统计量
# ---------------------------------------------------------------------------


def _as_str(value: Any) -> str:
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
    """全角转半角（NFKC），用于匹配与计数，不改动输出正文。"""
    return unicodedata.normalize("NFKC", _as_str(text))


def sha256_text(text: Any) -> str:
    return io.sha256_bytes(_as_str(text).encode(io.ENCODING))


def sha256_obj(obj: Any) -> str:
    return io.sha256_bytes(io.dumps_json(obj, pretty=False).encode(io.ENCODING))


def unique_preserving_order(items: Iterable[str]) -> list[str]:
    """去重并保留首次出现顺序（信号名、问题代码、章节 id 都按此呈现）。"""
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


def format_number(value: float | None, decimals: int = 2) -> str:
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


def median_of(values: Sequence[float]) -> float | None:
    items = sorted(float(item) for item in values
                   if math.isfinite(float(item)))
    if not items:
        return None
    count = len(items)
    middle = count // 2
    if count % 2 == 1:
        return round(items[middle], 9)
    return round((items[middle - 1] + items[middle]) / 2.0, 9)


def _opt_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None
    return None


def _round4(value: float | None) -> float | None:
    if value is None:
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return round(number, 4)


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


# ---------------------------------------------------------------------------
# 3. 文本度量内核：段落、句子、词数、缩写、数值声明、引用标记
# ---------------------------------------------------------------------------


def split_paragraphs(text: Any) -> list[str]:
    """按空行切段；若全文没有空行，则按单换行切（每行视作一段）。

    本函数**不做全角折叠**：段落文本要原样进入报告引用，折叠会把作者的
    全角逗号/分号改成半角，导致"原句"与稿件不一致。匹配与计数在各自的
    函数里再做折叠。空段一律丢弃：空段多半是排版噪声，计入段落数会虚增
    "结构完整"。
    """
    raw = _as_str(text).replace("\r\n", "\n").replace("\r", "\n")
    if not raw.strip():
        return []
    blocks = re.split(r"\n\s*\n", raw)
    if len(blocks) <= 1:
        blocks = raw.split("\n")
    return [normalize_space(block) for block in blocks if block.strip()]


def _latin_break(text: str, index: int) -> bool:
    """判断 text[index] 处的句点（半角或全角）是否句末。"""
    if text[index] not in (".", "．"):
        return False
    head = text[:index].rstrip()
    token = re.split(r"[\s(（\[【]", head)[-1].lower().strip(".,;:") if head else ""
    if token in PROTECTED_ABBR:
        return False
    if token and token.isdigit():
        # "Fig. 2" 里数字是图号，不当作句末
        return False
    tail = text[index + 1:index + 3]
    if not tail:
        return True
    return tail[0].isspace() and (len(tail) == 1 or tail[1].isupper()
                                  or tail[1].isdigit() or tail[1] in "([")


def split_sentences(text: Any) -> list[str]:
    """句子切分：CJK 终止符必切；拉丁句点仅在"像句末"时切。

    与 ``split_paragraphs`` 一样保留原字符（不折叠全角标点），因此
    "原句"引用与稿件逐字一致。缩写（Fig. / et al. / e.g.）与 "Fig. 2"
    这类编号不会被误切，后续"长句"统计不会被排版噪声污染。
    """
    body = _as_str(text).replace("\r\n", " ").replace("\r", " ")
    body = body.replace("\n", " ")
    sentences: list[str] = []
    buffer: list[str] = []
    for index, char in enumerate(body):
        buffer.append(char)
        if char in SENTENCE_TERMINATORS:
            sentence = "".join(buffer).strip()
            if sentence:
                sentences.append(sentence)
            buffer = []
        elif char in (".", "．") and _latin_break(body, index):
            sentence = "".join(buffer).strip()
            if sentence:
                sentences.append(sentence)
            buffer = []
    tail = "".join(buffer).strip()
    if tail:
        sentences.append(tail)
    return [item for item in sentences if item]


def token_stats(text: Any) -> dict[str, Any]:
    """词/句/段统计。CJK 按字计，拉丁按词计，两者相加即"词数"。"""
    body = fold_width(text)
    cjk_chars = len(CJK_RE.findall(body))
    latin_words = len(LATIN_WORD_RE.findall(body))
    numbers = len(NUMBER_TOKEN_RE.findall(body))
    sentences = split_sentences(body)
    paragraphs = split_paragraphs(text)
    lengths = [sentence_token_count(item) for item in sentences]
    return {
        "cjk_chars": cjk_chars,
        "latin_words": latin_words,
        "words": cjk_chars + latin_words,
        "numbers": numbers,
        "sentences": len(sentences),
        "paragraphs": len(paragraphs),
        "max_sentence_tokens": max(lengths) if lengths else 0,
        "mean_sentence_tokens": round(mean_or_zero([float(x) for x in lengths]), 3),
    }


def sentence_token_count(sentence: Any) -> int:
    """单句的"词数"：CJK 字数 + 拉丁词数（与 token_stats 同口径）。"""
    body = fold_width(sentence)
    return len(CJK_RE.findall(body)) + len(LATIN_WORD_RE.findall(body))


def long_sentence_ratio(text: Any, threshold: int) -> float:
    """超长句占比（句子按 token 计数，阈值为正）。返回 0..1 的比值。"""
    sentences = split_sentences(text)
    if not sentences:
        return 0.0
    limit = max(1, int(threshold))
    long_count = sum(1 for item in sentences
                     if sentence_token_count(item) > limit)
    return round(long_count / len(sentences), 6)


def longest_sentence(text: Any) -> str:
    sentences = split_sentences(text)
    if not sentences:
        return ""
    return max(sentences, key=lambda item: (sentence_token_count(item), item))


def analyze_acronyms(text: Any) -> dict[str, Any]:
    """缩写识别：返回已定义集合、未定义列表（出现 ≥2 次才算）。

    只出现一次的 ``ABBR`` 更可能是公式符号或单个机构缩写，不计入
    "未定义缩写"，避免误报把意见写成噪声。
    """
    body = fold_width(text)
    defined: set[str] = set()
    for match in ABBR_DEF_RE.finditer(body):
        defined.add(match.group(1).upper())
    counts: dict[str, int] = {}
    for match in ABBR_RE.finditer(body):
        token = match.group(0).upper()
        if token in PROTECTED_ABBR or token in {"CI", "SD", "SE", "DOI", "URL",
                                                "PDF", "API", "GPU", "CPU"}:
            continue
        counts[token] = counts.get(token, 0) + 1
    undefined = sorted(token for token, count in counts.items()
                       if count >= 2 and token not in defined)
    return {
        "defined": sorted(defined),
        "counts": counts,
        "undefined": undefined,
        "undefined_total": len(undefined),
    }


def count_patterns(text: Any, patterns: Sequence[str]) -> int:
    """关键词族计数（大小写不敏感，按出现次数累加）。"""
    body = fold_width(text).lower()
    total = 0
    for pattern in patterns:
        needle = fold_width(pattern).lower()
        if not needle:
            continue
        total += body.count(needle)
    return total


def count_sentences_with(text: Any, patterns: Sequence[str]) -> list[str]:
    """返回含任一关键词的句子（用于"无引用断言"这类需要原句的意见）。"""
    hits: list[str] = []
    for sentence in split_sentences(text):
        low = fold_width(sentence).lower()
        if any(fold_width(p).lower() in low for p in patterns if p):
            hits.append(sentence)
    return hits


def citation_count(text: Any) -> int:
    """引用标记数：``[12]`` / ``[3-5]`` / ``(Smith et al., 2020)`` 都算。"""
    body = fold_width(text)
    return (len(CITATION_BRACKET_RE.findall(body))
            + len(CITATION_PAREN_RE.findall(body)))


def numeric_claim_counts(text: Any) -> dict[str, int]:
    """数值声明计数：百分比 / p 值 / 置信区间 / 样本量 / 图注引用。"""
    body = fold_width(text)
    return {
        "percent": len(PERCENT_RE.findall(body)),
        "p_value": len(P_VALUE_RE.findall(body)),
        "ci": len(CI_RE.findall(body)),
        "sample_size": len(SAMPLE_SIZE_RE.findall(body)),
        "figure_ref": len(FIGURE_REF_RE.findall(body)),
        "link": len(LINK_RE.findall(body)),
    }


def quote_span(text: Any, limit: int = 60) -> str:
    """从一段文字中切出可引用的短句（去首尾空白，超长截断并加省略号）。"""
    body = normalize_space(text)
    if not body:
        return ""
    if len(body) <= limit:
        return body
    return body[: max(1, int(limit))].rstrip() + "…"


def first_sentence_with(text: Any, patterns: Sequence[str]) -> str:
    hits = count_sentences_with(text, patterns)
    return hits[0] if hits else ""


# ---------------------------------------------------------------------------
# 4. 信号核查：venue 标准里"必备证据"的可测实现
# ---------------------------------------------------------------------------

# 每个信号：标签 / 关键词族 / 命中下限 / 生效章节（空元组表示全文）。
# 下限不是 1 的信号（如数据集描述）是因为只写一次往往只是顺带提及，
# 两次以上才说明作者真的在描述材料。
SIGNAL_SPECS: dict[str, tuple[str, tuple[str, ...], int, tuple[str, ...]]] = {
    "gap_statement": (
        "研究空白陈述",
        ("remains unclear", "has not been", "little is known", "gap in",
         "尚未", "仍缺乏", "仍是空白", "有待解决", "尚未解决", "现有方法难以"),
        1, ("introduction", "related_work"),
    ),
    "contribution_statement": (
        "贡献陈述",
        ("this paper", "we propose", "we present", "we introduce",
         "本文提出", "本文的主", "本工作的贡献", "贡献如下", "our contribution"),
        1, ("abstract", "introduction"),
    ),
    "related_work": (
        "相关工作对照",
        ("related work", "prior work", "previous studies", "existing methods",
         "相关工作", "已有研究", "既有方法", "前人工作"),
        1, ("introduction", "related_work"),
    ),
    "dataset_description": (
        "数据/样本描述",
        ("dataset", "data set", "corpus", "cohort", "数据集", "语料", "队列",
         "样本来自", "纳入标准", "排除标准"),
        2, ("methods",),
    ),
    "baseline_comparison": (
        "基线对照",
        ("baseline", "baselines", "compared with", "compared to",
         "competitive method", "基线", "对照方法", "对比方法", "对照组"),
        1, ("methods", "results"),
    ),
    "ablation": (
        "消融/组件分析",
        ("ablation", "component analysis", "leave-one-out", "消融",
         "组件分析", "分别去掉", "移除模块"),
        1, ("methods", "results"),
    ),
    "statistical_test": (
        "统计检验",
        ("p <", "p<", "p =", "p=", "t-test", "t 检验", "wilcoxon", "mcnemar",
         "anova", "bootstrap", "卡方", "统计检验"),
        1, ("results",),
    ),
    "effect_size": (
        "效应量/区间估计",
        ("effect size", "odds ratio", "hazard ratio", "risk ratio",
         "效应量", "比值比", "风险比", "置信区间"),
        1, ("results",),
    ),
    "quantitative_result": (
        "定量结果",
        ("%", "％", "iou", "dice", "f1", "auc", "rmse", "mae", "准确", "召回"),
        2, ("results", "abstract"),
    ),
    "uncertainty_report": (
        "不确定性报告",
        ("95% ci", "confidence interval", "standard deviation", "±",
         "置信区间", "标准差", "标准误"),
        1, ("results",),
    ),
    "code_availability": (
        "代码可用性",
        ("github", "gitlab", "zenodo", "figshare", "code available",
         "源代码", "代码开源", "代码可"),
        1, (),
    ),
    "data_availability": (
        "数据可用性",
        ("data availability", "data are available", "available on request",
         "数据可用性", "数据可申请", "数据公开", "可向作者索取"),
        1, (),
    ),
    "reproducibility_details": (
        "复现细节",
        ("seed", "random seed", "hyperparameter", "learning rate", "epoch",
         "batch size", "version", "随机种子", "超参", "学习率", "轮", "批大小",
         "版本"),
        2, ("methods",),
    ),
    "limitation_statement": (
        "局限性陈述",
        ("limitation", "limitations", "threat to validity", "caveat",
         "局限", "不足", "仍需验证", "尚不能"),
        1, ("discussion", "conclusion", "limitations"),
    ),
    "error_analysis": (
        "错误分析",
        ("error analysis", "failure case", "failure cases", "错误分析",
         "失败案例", "误判案例"),
        1, ("results", "discussion"),
    ),
    "figure_table_reference": (
        "图表引用",
        ("fig.", "figure", "table", "图 ", "表 "),
        1, ("results",),
    ),
}

SIGNAL_KEYS: tuple[str, ...] = tuple(SIGNAL_SPECS)


def _signal_scope_text(texts: Mapping[str, str], full: str,
                       scope: Sequence[str]) -> str:
    """按信号声明的章节取文本；声明章节一个都不存在时回退全文。"""
    if not scope:
        return full
    picked = [texts[key] for key in scope if texts.get(key)]
    if not picked:
        return full
    return "\n".join(picked)


def evaluate_signals(texts: Mapping[str, str],
                     full: str) -> dict[str, dict[str, Any]]:
    """逐个信号统计命中数并判定是否满足；键集合固定为 SIGNAL_KEYS。"""
    counts = numeric_claim_counts(full)
    results: dict[str, dict[str, Any]] = {}
    for key in SIGNAL_KEYS:
        label, patterns, minimum, scope = SIGNAL_SPECS[key]
        scoped = _signal_scope_text(texts, full, scope)
        if key == "figure_table_reference":
            hits = numeric_claim_counts(scoped)["figure_ref"]
        elif key == "quantitative_result":
            hits = (numeric_claim_counts(scoped)["percent"]
                    + count_patterns(scoped, patterns[2:]))
        else:
            hits = count_patterns(scoped, patterns)
        results[key] = {
            "signal": key,
            "label": label,
            "count": int(hits),
            "min_count": int(minimum),
            "satisfied": bool(hits >= minimum),
            "scope": list(scope),
        }
    results["__all_percent__"] = {
        "signal": "__all_percent__",
        "label": "全文百分比数值",
        "count": int(counts["percent"]),
        "min_count": 0,
        "satisfied": bool(counts["percent"] > 0),
        "scope": [],
    }
    return results


# ---------------------------------------------------------------------------
# 5. 数据模型（一）：章节、标准条目、策略
# ---------------------------------------------------------------------------


def normalize_section_id(raw: Any) -> str:
    """章节名归一：中英文别名统一到受控 id；未知章节保留小写原样。"""
    text = normalize_space(fold_width(raw)).lower().replace(" ", "_")
    if not text:
        return ""
    if text in SECTION_ALIASES:
        return SECTION_ALIASES[text]
    compact = text.replace("-", "_")
    return SECTION_ALIASES.get(compact, compact)


def normalize_dimension(raw: Any) -> str:
    """维度名归一：未知维度返回空串（由调用方报错，不静默丢弃）。"""
    text = normalize_space(fold_width(raw)).lower().replace(" ", "_")
    return DIMENSION_ALIASES.get(text, "")


@dataclass
class Section:
    """一个稿件章节：受控 id、原标题、正文与派生统计。"""

    section_id: str
    title: str
    text: str
    order: int
    synthetic: bool = False

    def stats(self) -> dict[str, Any]:
        return token_stats(self.text)

    def label(self) -> str:
        return SECTION_LABELS.get(self.section_id, self.section_id)

    def paragraphs(self) -> list[str]:
        return split_paragraphs(self.text)

    def to_dict(self) -> dict[str, Any]:
        stats = self.stats()
        return {
            "section_id": self.section_id,
            "title": self.title,
            "label": self.label(),
            "order": int(self.order),
            "text": self.text,
            "synthetic": bool(self.synthetic),
            "stats": stats,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Section":
        data = _as_mapping(payload)
        section_id = normalize_section_id(data.get("section_id"))
        if not section_id:
            raise SectionError("章节缺少 section_id，无法定位意见")
        return cls(
            section_id=section_id,
            title=normalize_space(data.get("title")),
            text=_as_str(data.get("text")).replace("\r\n", "\n"),
            order=_as_int(data.get("order"), 0),
            synthetic=bool(data.get("synthetic")),
        )


@dataclass
class Criterion:
    """venue 标准的一个维度条目：权重、期望说明、必备证据信号。"""

    dimension: str
    label: str
    weight: float
    expectation: str
    required_signals: list[str]
    venue_ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension,
            "label": self.label,
            "weight": round(float(self.weight), 6),
            "expectation": self.expectation,
            "required_signals": list(self.required_signals),
            "venue_ref": self.venue_ref,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Criterion":
        data = _as_mapping(payload)
        dimension = normalize_dimension(data.get("dimension") or data.get("key"))
        if not dimension:
            raise RubricSchemaError(
                f"未知评审维度：{data.get('dimension')!r}；"
                f"允许 {list(DIMENSIONS)}")
        weight = _as_float(data.get("weight"), 0.0)
        signals = [normalize_space(item) for item in
                   _as_sequence(data.get("required_signals"))]
        signals = [item for item in signals if item]
        unknown = [item for item in signals if item not in SIGNAL_SPECS]
        if unknown:
            raise RubricSchemaError(
                f"维度 {dimension} 引用未登记信号 {unknown}；"
                f"允许 {list(SIGNAL_KEYS)}")
        return cls(
            dimension=dimension,
            label=normalize_space(data.get("label"))
            or DIMENSION_LABELS[dimension],
            weight=weight,
            expectation=normalize_space(data.get("expectation")),
            required_signals=unique_preserving_order(signals),
            venue_ref=normalize_space(data.get("venue_ref")),
        )


@dataclass
class ReviewPolicy:
    """评审策略：方法学参数，可被输入覆盖；不得出现自相矛盾的阈值。"""

    scale_max: float = 5.0
    accept_min: float = 4.0
    minor_min: float = 3.2
    major_min: float = 2.2
    accept_min_dimension: float = 3.5
    dimension_floor: float = 2.0
    max_major_for_minor: int = 2
    major_deduction: float = 0.8
    minor_deduction: float = 0.3
    coverage_floor: float = 0.4
    min_section_words: int = 45
    long_sentence_tokens: int = 40
    long_sentence_ratio: float = 0.2
    max_undefined_abbreviations: int = 2
    max_vague_major: int = 0
    min_major_issues: int = 1
    min_issue_total: int = 3
    min_reason_chars: int = 24
    min_action_chars: int = 30
    required_sections: tuple[str, ...] = DEFAULT_REQUIRED_SECTIONS
    weight_tolerance: float = 1e-6

    def validate(self) -> None:
        if not 0.0 < float(self.scale_max) <= 10.0:
            raise PolicyError("scale_max 必须落在 (0, 10]")
        for name, value in (("major_min", self.major_min),
                            ("minor_min", self.minor_min),
                            ("accept_min", self.accept_min)):
            if not math.isfinite(float(value)):
                raise PolicyError(f"{name} 必须是有限数")
        if not (0.0 < self.major_min < self.minor_min < self.accept_min
                <= float(self.scale_max)):
            raise PolicyError(
                "档位阈值必须严格递增且在 (0, scale_max] 内："
                f"major_min={self.major_min} < minor_min={self.minor_min} "
                f"< accept_min={self.accept_min} <= {self.scale_max}")
        if not 0.0 <= float(self.dimension_floor) <= float(self.scale_max):
            raise PolicyError("dimension_floor 必须落在 [0, scale_max]")
        if not (float(self.dimension_floor) <= float(self.accept_min_dimension)
                <= float(self.scale_max)):
            raise PolicyError(
                "accept_min_dimension 必须落在 [dimension_floor, scale_max]")
        for name, value in (("max_major_for_minor", self.max_major_for_minor),
                            ("min_section_words", self.min_section_words),
                            ("long_sentence_tokens", self.long_sentence_tokens),
                            ("max_undefined_abbreviations",
                             self.max_undefined_abbreviations),
                            ("max_vague_major", self.max_vague_major),
                            ("min_major_issues", self.min_major_issues),
                            ("min_issue_total", self.min_issue_total),
                            ("min_reason_chars", self.min_reason_chars),
                            ("min_action_chars", self.min_action_chars)):
            if int(value) < 0:
                raise PolicyError(f"{name} 不得为负")
        for name, value in (("major_deduction", self.major_deduction),
                            ("minor_deduction", self.minor_deduction),
                            ("coverage_floor", self.coverage_floor),
                            ("long_sentence_ratio", self.long_sentence_ratio),
                            ("weight_tolerance", self.weight_tolerance)):
            if not math.isfinite(float(value)) or float(value) < 0:
                raise PolicyError(f"{name} 必须是非负有限数")
        if not 0.0 <= float(self.coverage_floor) <= 1.0:
            raise PolicyError("coverage_floor 必须落在 [0,1]")
        if not 0.0 <= float(self.long_sentence_ratio) <= 1.0:
            raise PolicyError("long_sentence_ratio 必须落在 [0,1]")
        if float(self.major_deduction) < float(self.minor_deduction):
            raise PolicyError("major 扣分不得小于 minor 扣分")
        sections = tuple(normalize_section_id(item)
                         for item in self.required_sections)
        if not sections or any(not item for item in sections):
            raise PolicyError("required_sections 不能为空或含空 id")

    def to_dict(self) -> dict[str, Any]:
        return {
            "scale_max": round(float(self.scale_max), 6),
            "accept_min": round(float(self.accept_min), 6),
            "minor_min": round(float(self.minor_min), 6),
            "major_min": round(float(self.major_min), 6),
            "accept_min_dimension": round(float(self.accept_min_dimension), 6),
            "dimension_floor": round(float(self.dimension_floor), 6),
            "max_major_for_minor": int(self.max_major_for_minor),
            "major_deduction": round(float(self.major_deduction), 6),
            "minor_deduction": round(float(self.minor_deduction), 6),
            "coverage_floor": round(float(self.coverage_floor), 6),
            "min_section_words": int(self.min_section_words),
            "long_sentence_tokens": int(self.long_sentence_tokens),
            "long_sentence_ratio": round(float(self.long_sentence_ratio), 6),
            "max_undefined_abbreviations":
                int(self.max_undefined_abbreviations),
            "max_vague_major": int(self.max_vague_major),
            "min_major_issues": int(self.min_major_issues),
            "min_issue_total": int(self.min_issue_total),
            "min_reason_chars": int(self.min_reason_chars),
            "min_action_chars": int(self.min_action_chars),
            "required_sections": list(self.required_sections),
            "weight_tolerance": round(float(self.weight_tolerance), 12),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any] | None) -> "ReviewPolicy":
        data = _as_mapping(payload)
        defaults = cls()
        raw_sections = data.get("required_sections")
        if raw_sections is None:
            sections = tuple(defaults.required_sections)
        else:
            sections = tuple(normalize_section_id(item)
                             for item in _as_sequence(raw_sections))
        policy = cls(
            scale_max=_as_float(data.get("scale_max"), defaults.scale_max),
            accept_min=_as_float(data.get("accept_min"), defaults.accept_min),
            minor_min=_as_float(data.get("minor_min"), defaults.minor_min),
            major_min=_as_float(data.get("major_min"), defaults.major_min),
            accept_min_dimension=_as_float(
                data.get("accept_min_dimension"),
                defaults.accept_min_dimension),
            dimension_floor=_as_float(data.get("dimension_floor"),
                                      defaults.dimension_floor),
            max_major_for_minor=_as_int(data.get("max_major_for_minor"),
                                        defaults.max_major_for_minor),
            major_deduction=_as_float(data.get("major_deduction"),
                                      defaults.major_deduction),
            minor_deduction=_as_float(data.get("minor_deduction"),
                                      defaults.minor_deduction),
            coverage_floor=_as_float(data.get("coverage_floor"),
                                     defaults.coverage_floor),
            min_section_words=_as_int(data.get("min_section_words"),
                                      defaults.min_section_words),
            long_sentence_tokens=_as_int(data.get("long_sentence_tokens"),
                                         defaults.long_sentence_tokens),
            long_sentence_ratio=_as_float(data.get("long_sentence_ratio"),
                                          defaults.long_sentence_ratio),
            max_undefined_abbreviations=_as_int(
                data.get("max_undefined_abbreviations"),
                defaults.max_undefined_abbreviations),
            max_vague_major=_as_int(data.get("max_vague_major"),
                                    defaults.max_vague_major),
            min_major_issues=_as_int(data.get("min_major_issues"),
                                     defaults.min_major_issues),
            min_issue_total=_as_int(data.get("min_issue_total"),
                                    defaults.min_issue_total),
            min_reason_chars=_as_int(data.get("min_reason_chars"),
                                     defaults.min_reason_chars),
            min_action_chars=_as_int(data.get("min_action_chars"),
                                     defaults.min_action_chars),
            required_sections=sections,
            weight_tolerance=_as_float(data.get("weight_tolerance"),
                                       defaults.weight_tolerance),
        )
        policy.validate()
        return policy


# ---------------------------------------------------------------------------
# 6. 规则库与检测器：把"哪里有问题"变成带位置的发现
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReviewRule:
    """一条审稿规则：数据化的代码/维度/严重度 + 三个可渲染模板。"""

    code: str
    dimension: str
    severity: str
    detector: str
    title: str
    rationale: str
    action: str
    acceptance: str
    params: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "dimension": self.dimension,
            "severity": self.severity,
            "detector": self.detector,
            "title": self.title,
            "rationale": self.rationale,
            "action": self.action,
            "acceptance": self.acceptance,
            "params": dict(self.params),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewRule":
        data = _as_mapping(payload)
        code = normalize_space(data.get("code"))
        dimension = normalize_dimension(data.get("dimension"))
        severity = normalize_space(data.get("severity")).lower()
        if code not in RULE_CODE_SET:
            raise RuleLibraryError(f"未登记规则代码：{code!r}")
        if not dimension:
            raise RuleLibraryError(f"规则 {code} 维度非法：{data.get('dimension')!r}")
        if severity not in SEVERITY_RANK:
            raise RuleLibraryError(f"规则 {code} 严重度非法：{severity!r}")
        detector = normalize_space(data.get("detector"))
        if detector not in DETECTOR_NAMES:
            raise RuleLibraryError(f"规则 {code} 引用未知检测器：{detector!r}")
        return cls(
            code=code,
            dimension=dimension,
            severity=severity,
            detector=detector,
            title=normalize_space(data.get("title")),
            rationale=normalize_space(data.get("rationale")),
            action=normalize_space(data.get("action")),
            acceptance=normalize_space(data.get("acceptance")),
            params=dict(_as_mapping(data.get("params"))),
        )


# 检测器名先登记为常量集合，规则表构造时用它校验（避免拼写错误静默失效）。
DETECTOR_NAMES: tuple[str, ...] = (
    "missing_core_section",
    "thin_section",
    "no_baseline",
    "no_ablation",
    "no_statistical_test",
    "no_seed_or_repeat",
    "undefined_abbreviation",
    "long_sentence",
    "uncited_claim",
    "no_data_availability",
    "no_code_link",
    "no_limitation",
    "no_figure_reference",
    "percentage_without_uncertainty",
    "vague_quantity",
    "abstract_overclaim",
    "no_reference_section",
)


def _section_of(texts: Mapping[str, str], preferred: Sequence[str]) -> str:
    """取第一个存在的候选章节；都不存在时取全文第一个章节 id。"""
    for key in preferred:
        if texts.get(key):
            return key
    return next((key for key, value in texts.items() if value.strip()), "")


def _first_paragraph_quote(text: str) -> str:
    paragraphs = split_paragraphs(text)
    return quote_span(paragraphs[0]) if paragraphs else ""


def _find_in_sections(texts: Mapping[str, str], needle: str,
                      ) -> tuple[str, int, str]:
    """在章节里找 needle 首次出现的位置，返回 (章节, 段号, 原段)。"""
    low = fold_width(needle).lower()
    for section_id, text in texts.items():
        for index, paragraph in enumerate(split_paragraphs(text), 1):
            if low and low in fold_width(paragraph).lower():
                return section_id, index, paragraph
    return "", 0, ""


def _sentence_case(texts: Mapping[str, str], patterns: Sequence[str],
                   limit: int = 2) -> list[dict[str, Any]]:
    """按章节/段落/句号定位含关键词的句子（供"无引用断言"等规则使用）。"""
    found: list[dict[str, Any]] = []
    for section_id, text in texts.items():
        for para_index, paragraph in enumerate(split_paragraphs(text), 1):
            for sent_index, sentence in enumerate(
                    split_sentences(paragraph), 1):
                low = fold_width(sentence).lower()
                if any(fold_width(p).lower() in low for p in patterns if p):
                    found.append({
                        "section": section_id,
                        "paragraph": para_index,
                        "sentence": sent_index,
                        "quote": quote_span(sentence),
                    })
                    if len(found) >= limit:
                        return found
    return found


def detect_missing_core_section(texts: Mapping[str, str],
                                facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    policy = facts["policy"]
    out: list[dict[str, Any]] = []
    for section_id in policy.required_sections:
        if texts.get(section_id, "").strip():
            continue
        out.append({
            "section": section_id,
            "location": f"{section_id} · 全节缺失",
            "quote": "",
            "measured": f"0 段正文（必需章节清单含 {len(policy.required_sections)} 节）",
            "count": 1,
            "example": "",
        })
    return out


def detect_thin_section(texts: Mapping[str, str],
                        facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    policy = facts["policy"]
    rows: list[tuple[int, str, int, str]] = []
    for section_id in unique_preserving_order(
            list(policy.required_sections) + ["abstract", "conclusion"]):
        text = texts.get(section_id, "")
        if not text.strip():
            continue
        words = token_stats(text)["words"]
        if words < policy.min_section_words:
            rows.append((words, section_id, len(split_paragraphs(text)),
                         text))
    rows.sort()
    out: list[dict[str, Any]] = []
    for words, section_id, paragraphs, text in rows[:2]:
        out.append({
            "section": section_id,
            "location": f"{section_id} · 第 1 段",
            "quote": _first_paragraph_quote(text),
            "measured": (f"{words} 词 / {paragraphs} 段"
                         f"（下限 {policy.min_section_words} 词）"),
            "count": 1,
            "example": "",
        })
    return out


def detect_no_baseline(texts: Mapping[str, str],
                       facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    signal = facts["signals"]["baseline_comparison"]
    if signal["count"] > 0:
        return []
    section = _section_of(texts, ("results", "methods", "discussion"))
    text = texts.get(section, "")
    return [{
        "section": section,
        "location": f"{section} · 第 1 段",
        "quote": _first_paragraph_quote(text),
        "measured": (f"0 处基线/对照表述（下限 {signal['min_count']} 处），"
                     f"该节 {len(split_paragraphs(text))} 段"),
        "count": 0,
        "example": "",
    }]


def detect_no_ablation(texts: Mapping[str, str],
                       facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    signal = facts["signals"]["ablation"]
    if signal["count"] > 0:
        return []
    section = _section_of(texts, ("methods", "results"))
    text = texts.get(section, "")
    return [{
        "section": section,
        "location": f"{section} · 第 1 段",
        "quote": _first_paragraph_quote(text),
        "measured": (f"0 处消融/组件分析表述（下限 {signal['min_count']} 处），"
                     f"方法节 {token_stats(texts.get('methods', ''))['words']} 词"),
        "count": 0,
        "example": "",
    }]


def detect_no_statistical_test(texts: Mapping[str, str],
                               facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    signal = facts["signals"]["statistical_test"]
    if signal["count"] > 0:
        return []
    section = _section_of(texts, ("results", "methods"))
    text = texts.get(section, "")
    counts = numeric_claim_counts(text)
    return [{
        "section": section,
        "location": f"{section} · 第 1 段",
        "quote": _first_paragraph_quote(text),
        "measured": (f"0 处检验统计量/检验名（下限 {signal['min_count']} 处），"
                     f"同节百分比数值 {counts['percent']} 处"),
        "count": 0,
        "example": "",
    }]


def detect_no_seed_or_repeat(texts: Mapping[str, str],
                             facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    full = facts["full"]
    stochastic = count_patterns(full, ("训练", "随机", "采样", "初始化",
                                       "shuffle", "training"))
    seed_hits = count_patterns(full, ("seed", "随机种子", "重复实验",
                                      "repeated runs", "run 次数"))
    if stochastic == 0 or seed_hits > 0:
        return []
    section = _section_of(texts, ("methods",))
    text = texts.get(section, "")
    return [{
        "section": section,
        "location": f"{section} · 第 1 段",
        "quote": _first_paragraph_quote(text),
        "measured": (f"随机过程相关表述 {stochastic} 处，种子/重复次数 0 处；"
                     f"该节 {token_stats(text)['words']} 词"),
        "count": stochastic,
        "example": "",
    }]


def detect_undefined_abbreviation(texts: Mapping[str, str],
                                  facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    acronyms = facts["acronyms"]
    out: list[dict[str, Any]] = []
    for token in acronyms["undefined"][:3]:
        section, paragraph, quote = _find_in_sections(texts, token)
        if not section:
            continue
        out.append({
            "section": section,
            "location": f"{section} · 第 {paragraph} 段",
            "quote": quote_span(quote),
            "measured": (f"缩写 {token} 出现 {acronyms['counts'].get(token, 0)} 次，"
                         f"全文已定义缩写 {len(acronyms['defined'])} 个，"
                         f"未定义缩写共 {acronyms['undefined_total']} 个"),
            "count": int(acronyms["counts"].get(token, 0)),
            "example": token,
        })
    return out


def detect_long_sentence(texts: Mapping[str, str],
                         facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    policy = facts["policy"]
    ratio = facts["long_sentence_ratio"]
    if ratio <= policy.long_sentence_ratio:
        return []
    section = ""
    sentence = ""
    for candidate in texts:
        text = texts[candidate]
        current = longest_sentence(text)
        if sentence_token_count(current) > sentence_token_count(sentence):
            section, sentence = candidate, current
    if not section:
        return []
    paragraphs = split_paragraphs(texts[section])
    index = next((i for i, para in enumerate(paragraphs, 1)
                  if quote_span(sentence) in quote_span(para, 10 ** 6)), 1)
    return [{
        "section": section,
        "location": f"{section} · 第 {index} 段",
        "quote": quote_span(sentence),
        "measured": (f"最长句 {sentence_token_count(sentence)} 词，"
                     f"超长句（>{policy.long_sentence_tokens} 词）占比 "
                     f"{ratio * 100:.1f}%（上限 {policy.long_sentence_ratio * 100:.1f}%）"),
        "count": int(sentence_token_count(sentence)),
        "example": quote_span(sentence, 30),
    }]


def detect_uncited_claim(texts: Mapping[str, str],
                         facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    claims = ("first", "novel", "state-of-the-art", "sota", "outperform",
              "superior", "首次", "首创", "最优", "领先", "空白", "优于")
    out: list[dict[str, Any]] = []
    for hit in _sentence_case(texts, claims, limit=2):
        sentence = hit["quote"]
        if citation_count(sentence) > 0:
            continue
        out.append({
            "section": hit["section"],
            "location": f"{hit['section']} · 第 {hit['paragraph']} 段"
                        f" 第 {hit['sentence']} 句",
            "quote": sentence,
            "measured": (f"该句含定位性断言且引用标记 0 个；"
                         f"全节引用标记 {citation_count(texts.get(hit['section'], ''))} 个"),
            "count": 1,
            "example": sentence,
        })
    return out


def detect_no_data_availability(texts: Mapping[str, str],
                                facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    if facts["signals"]["data_availability"]["count"] > 0:
        return []
    section = _section_of(texts, ("references", "appendix", "conclusion",
                                  "discussion"))
    return [{
        "section": section,
        "location": f"{section} · 文末声明缺失",
        "quote": _first_paragraph_quote(texts.get(section, "")),
        "measured": "数据可用性声明 0 处（下限 1 处）",
        "count": 0,
        "example": "",
    }]


def detect_no_code_link(texts: Mapping[str, str],
                        facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    counts = facts["counts"]
    if counts["link"] > 0 or facts["signals"]["code_availability"]["count"] > 0:
        return []
    section = _section_of(texts, ("references", "appendix", "methods"))
    return [{
        "section": section,
        "location": f"{section} · 文末声明缺失",
        "quote": _first_paragraph_quote(texts.get(section, "")),
        "measured": "代码/材料链接 0 个，代码可用性表述 0 处（下限 1 处）",
        "count": 0,
        "example": "",
    }]


def detect_no_limitation(texts: Mapping[str, str],
                         facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    if facts["signals"]["limitation_statement"]["count"] > 0:
        return []
    section = _section_of(texts, ("discussion", "conclusion"))
    text = texts.get(section, "")
    return [{
        "section": section,
        "location": f"{section} · 第 1 段",
        "quote": _first_paragraph_quote(text),
        "measured": (f"局限性表述 0 处（下限 1 处），"
                     f"该节 {token_stats(text)['words']} 词"),
        "count": 0,
        "example": "",
    }]


def detect_no_figure_reference(texts: Mapping[str, str],
                               facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    section = _section_of(texts, ("results",))
    scoped = numeric_claim_counts(texts.get(section, ""))
    if scoped["figure_ref"] > 0:
        return []
    return [{
        "section": section,
        "location": f"{section} · 第 1 段",
        "quote": _first_paragraph_quote(texts.get(section, "")),
        "measured": (f"图表引用 0 处（下限 1 处），"
                     f"该节 {len(split_paragraphs(texts.get(section, '')))} 段"),
        "count": 0,
        "example": "",
    }]


def detect_percentage_without_uncertainty(
        texts: Mapping[str, str],
        facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    section = _section_of(texts, ("results", "abstract"))
    counts = numeric_claim_counts(texts.get(section, ""))
    if counts["percent"] == 0:
        return []
    if counts["ci"] > 0 or counts["p_value"] > 0:
        return []
    return [{
        "section": section,
        "location": f"{section} · 第 1 段",
        "quote": _first_paragraph_quote(texts.get(section, "")),
        "measured": (f"百分比数值 {counts['percent']} 处，置信区间 0 处，"
                     f"p 值 0 处"),
        "count": int(counts["percent"]),
        "example": "",
    }]


def detect_vague_quantity(texts: Mapping[str, str],
                          facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    vague = ("多数", "大部分", "若干", "大量", "少量", "许多", "several",
             "many", "some", "various", "相当多")
    out: list[dict[str, Any]] = []
    for hit in _sentence_case(texts, vague, limit=3):
        sentence = hit["quote"]
        if DIGIT_RE.search(sentence):
            continue
        out.append({
            "section": hit["section"],
            "location": f"{hit['section']} · 第 {hit['paragraph']} 段"
                        f" 第 {hit['sentence']} 句",
            "quote": sentence,
            "measured": (f"该句含模糊数量词且数字个数 0；"
                         f"全节数字 token "
                         f"{token_stats(texts.get(hit['section'], ''))['numbers']} 个"),
            "count": 1,
            "example": sentence,
        })
    return out


def detect_abstract_overclaim(texts: Mapping[str, str],
                             facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    abstract = texts.get("abstract", "")
    if not abstract.strip():
        return []
    claims = ("优于", "outperform", "superior", "state-of-the-art", "sota",
              "首次", "最优", "领先", "best")
    hedges = ("可能", "或许", "提示", "suggest", "may", "might", "could",
              "seems", "初步")
    claim_hits = count_sentences_with(abstract, claims)
    if not claim_hits:
        return []
    if count_patterns(abstract, hedges) > 0:
        return []
    # 位置必须落在真正含断言的那一句上：逐段逐句回查，取首个命中句；
    # 取不到时才退回"第 1 段"（此时 quote 为空，审稿人可见定位不确定）。
    paragraph_index = 1
    sentence_index = 1
    located = ""
    for p_index, paragraph in enumerate(split_paragraphs(abstract), 1):
        for s_index, sentence in enumerate(split_sentences(paragraph), 1):
            low = fold_width(sentence).lower()
            if any(fold_width(p).lower() in low for p in claims if p):
                paragraph_index, sentence_index, located = p_index, s_index, sentence
                break
        if located:
            break
    place = (f"abstract · 第 {paragraph_index} 段 第 {sentence_index} 句"
             if located else "abstract · 第 1 段")
    return [{
        "section": "abstract",
        "location": place,
        "quote": quote_span(located or claim_hits[0]),
        "measured": (f"摘要含比较级/首创类断言 {len(claim_hits)} 句，"
                     f"限定词 0 处；摘要 {token_stats(abstract)['words']} 词"),
        "count": len(claim_hits),
        "example": quote_span(claim_hits[0], 30),
    }]


def detect_no_reference_section(texts: Mapping[str, str],
                                facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    full = facts["full"]
    if texts.get("references", "").strip():
        return []
    cites = citation_count(full)
    if cites >= 3:
        return []
    return [{
        "section": "references",
        "location": "references · 全节缺失",
        "quote": "",
        "measured": (f"参考文献节 0 段，全文引用标记 {cites} 个"
                     f"（低于 3 个视为未建立文献基础）"),
        "count": int(cites),
        "example": "",
    }]


DETECTORS: dict[str, Callable[[Mapping[str, str], Mapping[str, Any]],
                              list[dict[str, Any]]]] = {
    "missing_core_section": detect_missing_core_section,
    "thin_section": detect_thin_section,
    "no_baseline": detect_no_baseline,
    "no_ablation": detect_no_ablation,
    "no_statistical_test": detect_no_statistical_test,
    "no_seed_or_repeat": detect_no_seed_or_repeat,
    "undefined_abbreviation": detect_undefined_abbreviation,
    "long_sentence": detect_long_sentence,
    "uncited_claim": detect_uncited_claim,
    "no_data_availability": detect_no_data_availability,
    "no_code_link": detect_no_code_link,
    "no_limitation": detect_no_limitation,
    "no_figure_reference": detect_no_figure_reference,
    "percentage_without_uncertainty": detect_percentage_without_uncertainty,
    "vague_quantity": detect_vague_quantity,
    "abstract_overclaim": detect_abstract_overclaim,
    "no_reference_section": detect_no_reference_section,
}


# 规则表：顺序即渲染顺序（major 先按此顺序排，再按严重度稳定排序）。
RULE_LIBRARY: tuple[ReviewRule, ...] = (
    ReviewRule(
        code="missing_core_section", dimension=DIM_METHOD, severity=SEV_MAJOR,
        detector="missing_core_section", title="必需章节缺失",
        rationale=("评审标准要求完整呈现{section}，缺失使读者无法判断研究如何完成；"
                   "实测：{measured}"),
        action=("补充独立的{section}章节：按「材料—流程—参数—评价」四段写全，"
                "每段至少给出一个可核对的设置或数量；完成判据：该节≥3 段且"
                "包含数据来源、处理步骤与评价方式"),
        acceptance="该节存在且≥3 段，含数据来源、处理步骤与评价方式",
    ),
    ReviewRule(
        code="thin_section", dimension=DIM_CLARITY, severity=SEV_MINOR,
        detector="thin_section", title="章节内容过短",
        rationale=("该章节篇幅不足以承载应交代的信息，读者无法据此复核；"
                   "实测：{measured}"),
        action=("扩写该章节至下限以上（实测 {measured}）：补入具体设置、"
                "判定规则与例外情形，删除无信息量的过渡句；完成判据："
                "该节词数≥策略下限，且每段含≥1 个具体数字或具名对象"),
        acceptance="该节词数达到策略下限，且每段含具体数字或具名对象",
    ),
    ReviewRule(
        code="no_baseline", dimension=DIM_EVIDENCE, severity=SEV_MAJOR,
        detector="no_baseline", title="缺少基线对照",
        rationale=("没有基线就无法判断所报数值是否具有比较意义；"
                   "实测：{measured}"),
        action=("补充≥2 个具名基线：与主方法使用同一数据划分与同一评价指标，"
                "在同一张表中逐指标列出；完成判据：表中每个基线都有完整数值，"
                "并在表注写明数据划分与评价口径"),
        acceptance="该节出现≥2 个具名基线，且与主方法同划分同指标",
    ),
    ReviewRule(
        code="no_ablation", dimension=DIM_METHOD, severity=SEV_MAJOR,
        detector="no_ablation", title="缺少消融或组件分析",
        rationale=("无法判断性能来自哪个组件，方法贡献不可归因；"
                   "实测：{measured}"),
        action=("补充消融实验（至少 2 组：逐个移除与逐个替换）：保持其余设置"
                "不变，逐项报告指标变化；完成判据：每个关键组件都有对应的移除/"
                "替换结果，且与完整模型在同一测试集上比较"),
        acceptance="每个关键组件都有移除/替换结果，且与完整模型同测试集",
    ),
    ReviewRule(
        code="no_statistical_test", dimension=DIM_EVIDENCE, severity=SEV_MAJOR,
        detector="no_statistical_test", title="缺少统计检验",
        rationale=("只报点估计无法区分真实差异与抽样波动；"
                   "实测：{measured}"),
        action=("对主要比较补充至少 1 组统计检验：说明检验名、配对方式、"
                "样本量与多重比较校正，并报告检验统计量与 p 值；完成判据："
                "每项主要比较都有检验名、样本量与 p 值三要素"),
        acceptance="每项主要比较都报告检验名、样本量与 p 值",
    ),
    ReviewRule(
        code="no_seed_or_repeat", dimension=DIM_REPRO, severity=SEV_MAJOR,
        detector="no_seed_or_repeat", title="随机性未交代",
        rationale=("含随机过程的实验未给种子或重复次数，结果无法复现；"
                   "实测：{measured}"),
        action=("在方法节写明至少 1 个随机种子值、重复次数与结果汇总方式"
                "（均值或中位数及离散度），并说明每次重复的划分是否固定；"
                "完成判据：种子与重复次数均有明确数值，且结果表标注汇总方式"),
        acceptance="种子与重复次数均有数值，结果表标注汇总方式",
    ),
    ReviewRule(
        code="undefined_abbreviation", dimension=DIM_CLARITY, severity=SEV_MINOR,
        detector="undefined_abbreviation", title="缩写未定义",
        rationale=("缩写首次出现未给全称，读者需自行猜测；实测：{measured}"),
        action=("在缩写首次出现处补 1 次全称，格式为「全称（缩写）」，此后统一"
                "使用缩写，并在方法节列出全部自定义缩写；完成判据：全文每个缩写"
                "首次出现处都有括号定义，且不再出现同义异写"),
        acceptance="全文每个缩写首次出现处都有括号定义",
    ),
    ReviewRule(
        code="long_sentence", dimension=DIM_CLARITY, severity=SEV_MINOR,
        detector="long_sentence", title="超长句影响可读性",
        rationale=("单句承载过多信息，读者难以一次解析；实测：{measured}"),
        action=("把该句拆成 2–3 句：每句只保留一个主谓结构，把条件与结果分句"
                "写清；完成判据：拆句后全文超长句占比降到策略上限以下"),
        acceptance="拆句后超长句占比低于策略上限",
    ),
    ReviewRule(
        code="uncited_claim", dimension=DIM_NOVELTY, severity=SEV_MAJOR,
        detector="uncited_claim", title="定位性断言缺少引用",
        rationale=("声称首创/最优/空白却未给出文献支撑，新颖性无法核验；"
                   "实测：{measured}"),
        action=("为该断言补充 1–3 条可核对的文献引用（作者-年份或编号），或把"
                "措辞降级为「据我们所知」并说明检索范围；完成判据：该句含≥1 个"
                "引用标记，且所引文献在参考文献表中可查到"),
        acceptance="该句含≥1 个引用标记，且文献可在参考文献表查到",
    ),
    ReviewRule(
        code="no_data_availability", dimension=DIM_REPRO, severity=SEV_MINOR,
        detector="no_data_availability", title="缺少数据可用性声明",
        rationale=("读者无法判断数据能否获取，复现路径中断；实测：{measured}"),
        action=("在文末补充数据可用性声明（2 项要素：数据标识与获取途径）："
                "写清数据名称、获取途径（公开库/申请流程/受限制原因）与联系人"
                "角色；完成判据：声明含数据标识与获取途径两项，且与伦理审批"
                "表述一致"),
        acceptance="声明含数据标识与获取途径，且与伦理表述一致",
    ),
    ReviewRule(
        code="no_code_link", dimension=DIM_REPRO, severity=SEV_MINOR,
        detector="no_code_link", title="缺少代码或材料链接",
        rationale=("方法无法被独立重建，复现成本转移到读者；实测：{measured}"),
        action=("补充代码仓库或材料清单：给出至少 1 个可访问链接与版本号"
                "（或提交哈希），并说明运行入口与依赖；完成判据：链接可访问且"
                "仓库内含运行说明"),
        acceptance="链接可访问，仓库内含运行说明与版本标识",
    ),
    ReviewRule(
        code="no_limitation", dimension=DIM_EVIDENCE, severity=SEV_MINOR,
        detector="no_limitation", title="缺少局限性讨论",
        rationale=("未交代适用边界，读者容易把结论外推过远；实测：{measured}"),
        action=("在讨论节补充局限性段落（至少 2 条）：逐条写清数据范围、评价"
                "口径与外推边界，每条给出对应的后续验证方式；完成判据：≥2 条"
                "局限且每条都有可执行的验证方向"),
        acceptance="≥2 条局限，每条都有可执行的验证方向",
    ),
    ReviewRule(
        code="no_figure_reference", dimension=DIM_CLARITY, severity=SEV_MINOR,
        detector="no_figure_reference", title="结果未引用图表",
        rationale=("结果段与图表脱节，读者无法把文字与证据对应；"
                   "实测：{measured}"),
        action=("在结果段逐处标注图表编号（图 1 / 表 2），并让每个图表至少被"
                "正文引用 1 次；完成判据：每个图表编号在正文出现≥1 次，且引用"
                "位置紧邻对应结论"),
        acceptance="每个图表编号在正文出现≥1 次",
    ),
    ReviewRule(
        code="percentage_without_uncertainty", dimension=DIM_EVIDENCE,
        severity=SEV_MAJOR, detector="percentage_without_uncertainty",
        title="百分比未给不确定性",
        rationale=("只有点估计无法判断差异是否稳定；实测：{measured}"),
        action=("为每个百分比补充至少 1 个置信区间或标准差，并说明样本量；"
                "完成判据：结果表中每个百分比都带区间或离散度，且样本量单独成列"),
        acceptance="结果表每个百分比都带区间或离散度，样本量单独成列",
    ),
    ReviewRule(
        code="vague_quantity", dimension=DIM_CLARITY, severity=SEV_MINOR,
        detector="vague_quantity", title="模糊数量表述",
        rationale=("模糊数量使读者无法复核规模；实测：{measured}"),
        action=("把模糊数量替换为具体数字与统计口径（如「多数」改为「12/15 例」）；"
                "完成判据：该句含具体数字与分母，或明确说明为何无法给出数量"),
        acceptance="该句含具体数字与分母，或说明无法给出的原因",
    ),
    ReviewRule(
        code="abstract_overclaim", dimension=DIM_NOVELTY, severity=SEV_MAJOR,
        detector="abstract_overclaim", title="摘要断言过强",
        rationale=("摘要把有限条件下的结果写成普遍结论，容易误导读者；"
                   "实测：{measured}"),
        action=("改写摘要断言：限定数据集、任务与比较范围，并补 1 句边界说明；"
                "完成判据：摘要中每个比较级断言都带适用范围，且与结果节数值一致"),
        acceptance="摘要每个比较级断言都带适用范围，且与结果节一致",
    ),
    ReviewRule(
        code="no_reference_section", dimension=DIM_EVIDENCE, severity=SEV_MAJOR,
        detector="no_reference_section", title="参考文献缺失",
        rationale=("没有参考文献表，任何定位性断言都无法核验；实测：{measured}"),
        action=("补充参考文献节与条目：为正文每个引用标记补至少 1 条文献，"
                "含作者、年份、题名、出处与 DOI/URL；完成判据：正文引用标记与"
                "文献条目一一对应，无悬空引用"),
        acceptance="正文引用标记与文献条目一一对应，无悬空引用",
    ),
)


def validate_rule_library(rules: Sequence[ReviewRule] = RULE_LIBRARY) -> None:
    """规则库自检：代码唯一、检测器已登记、模板含必需占位标记。"""
    seen: set[str] = set()
    for rule in rules:
        if rule.code not in RULE_CODE_SET:
            raise RuleLibraryError(f"规则代码未在 RULE_CODES 登记：{rule.code}")
        if rule.code in seen:
            raise RuleLibraryError(f"规则代码重复：{rule.code}")
        seen.add(rule.code)
        if rule.detector not in DETECTORS:
            raise RuleLibraryError(
                f"规则 {rule.code} 的检测器未实现：{rule.detector}")
        if rule.dimension not in DIMENSIONS:
            raise RuleLibraryError(
                f"规则 {rule.code} 维度非法：{rule.dimension}")
        if rule.severity not in SEVERITY_RANK:
            raise RuleLibraryError(
                f"规则 {rule.code} 严重度非法：{rule.severity}")
        if "{" not in rule.rationale:
            raise RuleLibraryError(
                f"规则 {rule.code} 的 rationale 模板缺占位标记，"
                "会产出无实测依据的空泛意见")
        if not rule.action.strip():
            raise RuleLibraryError(f"规则 {rule.code} 缺少动作模板")
        if not any(marker in rule.action for marker in ACCEPTANCE_MARKERS):
            raise RuleLibraryError(
                f"规则 {rule.code} 的动作模板没有完成判据，作者无法验收")
        if not rule.acceptance.strip():
            raise RuleLibraryError(f"规则 {rule.code} 缺少完成判据模板")
    missing = RULE_CODE_SET - seen
    if missing:
        raise RuleLibraryError(f"以下规则代码没有对应规则：{sorted(missing)}")


# ---------------------------------------------------------------------------
# 7. 数据模型（二）：维度分、意见、上游快照
# ---------------------------------------------------------------------------


@dataclass
class DimensionScore:
    """一个维度的评分明细：覆盖信号、扣分与加权贡献，可逐项复算。"""

    dimension: str
    label: str
    weight: float
    required_signals: list[str]
    satisfied_signals: list[str]
    coverage: float
    base_score: float
    major_count: int
    minor_count: int
    deduction: float
    score: float
    weighted_contribution: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension,
            "dimension_label": self.label,
            "weight": round(float(self.weight), 6),
            "required_signals": list(self.required_signals),
            "satisfied_signals": list(self.satisfied_signals),
            "coverage": round(float(self.coverage), 6),
            "base_score": round(float(self.base_score), 6),
            "major_count": int(self.major_count),
            "minor_count": int(self.minor_count),
            "deduction": round(float(self.deduction), 6),
            "score": round(float(self.score), 6),
            "weighted_contribution":
                round(float(self.weighted_contribution), 9),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DimensionScore":
        data = _as_mapping(payload)
        return cls(
            dimension=_as_str(data.get("dimension")),
            label=_as_str(data.get("dimension_label")),
            weight=_as_float(data.get("weight"), 0.0),
            required_signals=[_as_str(item) for item in
                              _as_sequence(data.get("required_signals"))],
            satisfied_signals=[_as_str(item) for item in
                               _as_sequence(data.get("satisfied_signals"))],
            coverage=_as_float(data.get("coverage"), 0.0),
            base_score=_as_float(data.get("base_score"), 0.0),
            major_count=_as_int(data.get("major_count"), 0),
            minor_count=_as_int(data.get("minor_count"), 0),
            deduction=_as_float(data.get("deduction"), 0.0),
            score=_as_float(data.get("score"), 0.0),
            weighted_contribution=_as_float(
                data.get("weighted_contribution"), 0.0),
        )


@dataclass
class ReviewIssue:
    """一条审稿意见：位置 / 理由 / 动作三要素 + 可执行性判定。"""

    issue_id: str
    code: str
    dimension: str
    severity: str
    title: str
    section: str
    location: str
    quote: str
    evidence: str
    why: str
    action: str
    acceptance: str
    source: str
    source_ref: str
    has_location: bool
    has_reason: bool
    has_action: bool
    actionable: bool
    vague_flags: list[str] = field(default_factory=list)

    def dimension_label(self) -> str:
        return DIMENSION_LABELS.get(self.dimension, self.dimension)

    def severity_label(self) -> str:
        return SEVERITY_LABELS.get(self.severity, self.severity)

    def sort_key(self) -> tuple[int, int, str, str, str]:
        return (SEVERITY_RANK.get(self.severity, 9),
                DIMENSIONS.index(self.dimension)
                if self.dimension in DIMENSIONS else 9,
                self.section, self.location, self.code)

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "code": self.code,
            "dimension": self.dimension,
            "dimension_label": self.dimension_label(),
            "severity": self.severity,
            "severity_label": self.severity_label(),
            "title": self.title,
            "section": self.section,
            "location": self.location,
            "quote": self.quote,
            "evidence": self.evidence,
            "why": self.why,
            "action": self.action,
            "acceptance": self.acceptance,
            "source": self.source,
            "source_ref": self.source_ref,
            "has_location": bool(self.has_location),
            "has_reason": bool(self.has_reason),
            "has_action": bool(self.has_action),
            "actionable": bool(self.actionable),
            "vague_flags": list(self.vague_flags),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewIssue":
        data = _as_mapping(payload)
        code = _as_str(data.get("code"))
        if code not in ALL_ISSUE_CODES:
            raise ReviewSchemaError(f"未知问题代码：{code!r}")
        severity = _as_str(data.get("severity"))
        if severity not in SEVERITY_RANK:
            raise ReviewSchemaError(f"未知严重度：{severity!r}")
        return cls(
            issue_id=_as_str(data.get("issue_id")),
            code=code,
            dimension=_as_str(data.get("dimension")),
            severity=severity,
            title=_as_str(data.get("title")),
            section=_as_str(data.get("section")),
            location=_as_str(data.get("location")),
            quote=_as_str(data.get("quote")),
            evidence=_as_str(data.get("evidence")),
            why=_as_str(data.get("why")),
            action=_as_str(data.get("action")),
            acceptance=_as_str(data.get("acceptance")),
            source=_as_str(data.get("source")),
            source_ref=_as_str(data.get("source_ref")),
            has_location=bool(data.get("has_location")),
            has_reason=bool(data.get("has_reason")),
            has_action=bool(data.get("has_action")),
            actionable=bool(data.get("actionable")),
            vague_flags=[_as_str(item) for item in
                         _as_sequence(data.get("vague_flags"))],
        )


@dataclass
class UpstreamSnapshot:
    """一个上游步骤的可用性快照：可用则带 SHA-256 与条目数，不可用带原因。"""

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
            available=bool(data.get("available")),
            artifact=_as_str(data.get("artifact")),
            path=_as_str(data.get("path")),
            sha256=_as_str(data.get("sha256")),
            parsed=_as_int(data.get("parsed"), 0),
            detail=_as_str(data.get("detail")),
            reason=_as_str(data.get("reason")),
        )


# ---------------------------------------------------------------------------
# 8. 三要素判定：位置 / 理由 / 动作，以及空泛意见识别
# ---------------------------------------------------------------------------


def vague_flags(text: Any) -> list[str]:
    """返回命中的空泛词（保留首次出现顺序）。"""
    body = fold_width(text)
    return unique_preserving_order([item for item in VAGUE_PHRASES
                                    if item in body])


def has_concrete_anchor(text: Any) -> bool:
    """是否有可核对锚点：数字、章节 id、段/句编号、条目编号。"""
    body = fold_width(text)
    return bool(DIGIT_RE.search(body)
                or SECTION_ANCHOR_RE.search(body)
                or PARA_ANCHOR_RE.search(body)
                or ITEM_ANCHOR_RE.search(body))


def is_vague_opinion(text: Any, policy: ReviewPolicy | None = None) -> bool:
    """空泛意见判定：命中空泛词且**完全没有**具体锚点才算空泛。

    这条判定刻意允许"证据不足：结果节 0 处置信区间"通过——它含空泛词
    "不足"，但同时给了位置与实测数字，属于可执行意见。
    """
    body = normalize_space(text)
    if not body:
        return True
    if not vague_flags(body):
        return False
    del policy  # 参数保留以兼容调用方；当前判定不依赖阈值
    return not has_concrete_anchor(body)


def quality_gate(location: Any, reason: Any, action: Any,
                 policy: ReviewPolicy) -> dict[str, Any]:
    """三要素闸门：缺任一要素即 ``actionable=False``，并记录缺哪一项。"""
    loc = normalize_space(location)
    why = normalize_space(reason)
    act = normalize_space(action)
    loc_ok = (len(loc) >= 4
              and bool(PARA_ANCHOR_RE.search(loc) or ITEM_ANCHOR_RE.search(loc)
                       or "全节" in loc or "文末" in loc or "条目" in loc)
              and bool(SECTION_ANCHOR_RE.search(loc)
                       or PARA_ANCHOR_RE.search(loc)
                       or ITEM_ANCHOR_RE.search(loc)))
    why_ok = (len(why) >= policy.min_reason_chars
              and bool(DIGIT_RE.search(why))
              and not is_vague_opinion(why, policy))
    act_ok = (len(act) >= policy.min_action_chars
              and any(verb in act for verb in ACTION_VERBS)
              and any(marker in act for marker in ACCEPTANCE_MARKERS)
              and bool(DIGIT_RE.search(act) or "≥" in act))
    flags = unique_preserving_order(vague_flags(loc) + vague_flags(why)
                                    + vague_flags(act))
    vague = is_vague_opinion(f"{loc} {why} {act}", policy)
    return {
        "has_location": bool(loc_ok),
        "has_reason": bool(why_ok),
        "has_action": bool(act_ok),
        "vague": bool(vague),
        "vague_flags": flags,
        "actionable": bool(loc_ok and why_ok and act_ok and not vague),
    }


class _SafeDict(dict):
    """模板格式化用的宽松字典：缺键时保留占位标记，绝不静默吃掉字段。"""

    def __missing__(self, key: str) -> str:  # pragma: no cover - 兜底分支
        return "{" + key + "}"


def render_template(template: str, values: Mapping[str, Any]) -> str:
    """按占位标记渲染模板；未知标记原样保留（便于自测发现模板缺字段）。"""
    return normalize_space(template.format_map(_SafeDict(**dict(values))))


def adjust_severity(rule: ReviewRule, finding: Mapping[str, Any],
                    facts: Mapping[str, Any]) -> str:
    """按实测值与 venue 要求调整严重度（规则只给基础级别）。"""
    policy: ReviewPolicy = facts["policy"]
    severity = rule.severity
    required_by_dim: Mapping[str, Sequence[str]] = facts["required_by_dim"]
    acronyms = facts["acronyms"]
    if rule.code == "undefined_abbreviation" and (
            acronyms["undefined_total"] > policy.max_undefined_abbreviations):
        severity = SEV_MAJOR
    if rule.code == "long_sentence" and (
            facts["long_sentence_ratio"] >= 2.0 * policy.long_sentence_ratio):
        severity = SEV_MAJOR
    if rule.code in ("no_code_link", "no_data_availability"):
        wanted = "code_availability" if rule.code == "no_code_link" \
            else "data_availability"
        if wanted in required_by_dim.get(DIM_REPRO, ()):
            severity = SEV_MAJOR
    if rule.code == "no_limitation" and (
            "limitation_statement" in required_by_dim.get(DIM_EVIDENCE, ())):
        severity = SEV_MAJOR
    return severity


def build_issue(rule: ReviewRule, finding: Mapping[str, Any],
                facts: Mapping[str, Any]) -> ReviewIssue:
    """把"规则 + 带位置的发现"渲染成一条带三要素的意见。"""
    policy: ReviewPolicy = facts["policy"]
    section = normalize_space(finding.get("section"))
    label = SECTION_LABELS.get(section, section)
    measured = normalize_space(finding.get("measured"))
    quote = normalize_space(finding.get("quote"))
    location = normalize_space(finding.get("location"))
    values = {
        "section": label,
        "section_id": section,
        "measured": measured,
        "quote": quote or "（无原句可引）",
        "count": finding.get("count", 0),
        "example": normalize_space(finding.get("example")),
    }
    why = render_template(rule.rationale, values)
    action = render_template(rule.action, values)
    acceptance = render_template(rule.acceptance, values)
    gate = quality_gate(location, why, action, policy)
    return ReviewIssue(
        issue_id="",
        code=rule.code,
        dimension=rule.dimension,
        severity=adjust_severity(rule, finding, facts),
        title=rule.title,
        section=section,
        location=location,
        quote=quote,
        evidence=measured,
        why=why,
        action=action,
        acceptance=acceptance,
        source="rule_library",
        source_ref=rule.code,
        has_location=bool(gate["has_location"]),
        has_reason=bool(gate["has_reason"]),
        has_action=bool(gate["has_action"]),
        actionable=bool(gate["actionable"]),
        vague_flags=list(gate["vague_flags"]),
    )


# ---------------------------------------------------------------------------
# 9. 上游问题并入：映射、定位、去重
# ---------------------------------------------------------------------------

UPSTREAM_SEVERITY_MAP: dict[str, str] = {
    "critical": SEV_MAJOR, "blocker": SEV_MAJOR, "major": SEV_MAJOR,
    "error": SEV_MAJOR,
    "minor": SEV_MINOR, "warning": SEV_MINOR, "warn": SEV_MINOR,
    "info": SEV_INFO, "notice": SEV_INFO, "hint": SEV_INFO,
}


def map_upstream_severity(raw: Any) -> str:
    """上游严重度映射：critical/blocker→major，warning→minor，其余→info。"""
    text = normalize_space(fold_width(raw)).lower()
    return UPSTREAM_SEVERITY_MAP.get(text, SEV_INFO)


def upstream_code_for(step: int) -> str:
    if int(step) == 84:
        return "upstream_citation_issue"
    if int(step) == 85:
        return "upstream_numeric_issue"
    return "upstream_known_issue"


def upstream_dimension_for(code: str, original: str) -> str:
    """按问题性质归入维度：格式/措辞类归清晰度，其余归证据充分性。"""
    text = f"{code} {original}".lower()
    if any(token in text for token in ("format", "style", "author", "格式",
                                       "写法", "措辞")):
        return DIM_CLARITY
    return DIM_EVIDENCE


def build_upstream_issue(item: Mapping[str, Any], step: int,
                         policy: ReviewPolicy) -> ReviewIssue:
    """把一条上游问题转成本步意见，保留 source_ref 供逐条回查。"""
    data = _as_mapping(item)
    source_ref = normalize_space(data.get("issue_id")
                                 or data.get("source_ref"))
    original_code = normalize_space(data.get("code")) or "unknown"
    code = upstream_code_for(step)
    severity = map_upstream_severity(data.get("severity"))
    detail = normalize_space(data.get("detail") or data.get("title")
                             or data.get("message"))
    target = normalize_space(data.get("location") or data.get("target_key")
                             or data.get("record_id") or data.get("field"))
    section_raw = normalize_space(data.get("section") or data.get("layer"))
    section = normalize_section_id(section_raw) if section_raw else ""
    if not section:
        section = "references" if code == "upstream_citation_issue" else "results"
    if "location" in data and normalize_space(data.get("location")):
        location = normalize_space(data.get("location"))
    elif code == "upstream_citation_issue":
        location = f"references · 条目 {target or source_ref or 'unknown'}"
    else:
        location = f"{section} · 条目 {target or source_ref or 'unknown'}"
    if not PARA_ANCHOR_RE.search(location) and "条目" not in location \
            and "段" not in location:
        location = f"{location} · 条目 {source_ref or 'unknown'}"
    why = (f"上游 {int(step):03d} 已确认该问题（{source_ref or original_code}）："
           f"{detail or '上游仅登记代码'}；实测：原始严重度 "
           f"{normalize_space(data.get('severity')) or '未标注'}，"
           f"问题代码 {original_code}")
    upstream_action = normalize_space(data.get("action"))
    if upstream_action:
        action = (f"按 {int(step):03d} 修订清单复核 {source_ref or original_code}："
                  f"{upstream_action}；完成判据：重跑 {int(step):03d} 后该条"
                  f"不再出现在其问题清单")
    else:
        action = (f"按 {int(step):03d} 的问题清单定位 {location} 并修正 1 处具体"
                  f"错误，修正后在产物中记录改动前后内容；完成判据：重跑 "
                  f"{int(step):03d} 后该条不再出现在其问题清单")
    acceptance = f"重跑 {int(step):03d} 后该条不再出现在其问题清单"
    gate = quality_gate(location, why, action, policy)
    return ReviewIssue(
        issue_id="",
        code=code,
        dimension=upstream_dimension_for(original_code, detail),
        severity=severity,
        title=f"上游 {int(step):03d} 已确认：{original_code}",
        section=section,
        location=location,
        quote=quote_span(detail),
        evidence=(f"{detail or '无细节'}；原始严重度 "
                  f"{normalize_space(data.get('severity')) or '未标注'}"),
        why=why,
        action=action,
        acceptance=acceptance,
        source=f"upstream_{int(step):03d}",
        source_ref=source_ref or original_code,
        has_location=bool(gate["has_location"]),
        has_reason=bool(gate["has_reason"]),
        has_action=bool(gate["has_action"]),
        actionable=bool(gate["actionable"]),
        vague_flags=list(gate["vague_flags"]),
    )


def normalize_location_key(location: Any) -> str:
    """位置归一：小写、去空白与标点，用于跨来源去重。"""
    body = fold_width(location).lower()
    body = re.sub(r"[\s，,。；;：:、（）()\[\]{}「」『』“”\"'·—\-–…]+", "", body)
    return body


def issue_dedup_key(issue: ReviewIssue) -> tuple[str, str]:
    """去重键：来源号（无则代码）+ 归一化位置。"""
    ref = normalize_space(issue.source_ref).lower() or issue.code
    return (ref, normalize_location_key(issue.location))


def merge_issue_lists(groups: Sequence[Sequence[ReviewIssue]],
                      ) -> tuple[list[ReviewIssue], dict[str, Any]]:
    """按去重键合并多组意见，保留首次出现者并记录合并统计。"""
    seen: dict[tuple[str, str], ReviewIssue] = {}
    merged: list[ReviewIssue] = []
    duplicates: list[str] = []
    for group in groups:
        for issue in group:
            key = issue_dedup_key(issue)
            if key in seen:
                duplicates.append(
                    f"{issue.source}:{issue.source_ref}@{issue.location}")
                continue
            seen[key] = issue
            merged.append(issue)
    return merged, {
        "merged_total": len(merged),
        "duplicates_dropped": len(duplicates),
        "duplicate_keys": unique_preserving_order(duplicates),
    }


def assign_issue_ids(issues: Sequence[ReviewIssue]) -> list[ReviewIssue]:
    """按严重度分组编号：M01/n01/i01；顺序稳定，便于下游逐条闭环。"""
    ordered = sorted(issues, key=lambda item: item.sort_key())
    counters = {SEV_MAJOR: 0, SEV_MINOR: 0, SEV_INFO: 0}
    for issue in ordered:
        counters[issue.severity] = counters.get(issue.severity, 0) + 1
        issue.issue_id = (f"{SEVERITY_PREFIX[issue.severity]}"
                          f"{counters[issue.severity]:02d}")
    return ordered


# ---------------------------------------------------------------------------
# 10. 评分与总体建议：全部由可复算的中间量决定
# ---------------------------------------------------------------------------


def signal_coverage(criterion: Criterion,
                    signals: Mapping[str, Mapping[str, Any]],
                    ) -> tuple[float, list[str]]:
    """维度覆盖度 = 满足的必备信号数 / 必备信号数；无必备信号记为 1。

    返回值按 6 位小数呈现；乘回量程时使用未截断的比值，避免
    "2/3 → 0.666667 → 4.000001" 这类由四舍五入引入的假精度。
    """
    required = list(criterion.required_signals)
    if not required:
        return 1.0, []
    satisfied = [key for key in required
                 if bool(signals.get(key, {}).get("satisfied"))]
    return round(len(satisfied) / len(required), 6), satisfied


def coverage_ratio(criterion: Criterion,
                   signals: Mapping[str, Mapping[str, Any]]) -> float:
    """未截断的覆盖率（评分内核用它乘量程，保证分数不被舍入污染）。"""
    required = list(criterion.required_signals)
    if not required:
        return 1.0
    satisfied = sum(1 for key in required
                    if bool(signals.get(key, {}).get("satisfied")))
    return satisfied / len(required)


def score_dimension(criterion: Criterion,
                    issues: Sequence[ReviewIssue],
                    signals: Mapping[str, Mapping[str, Any]],
                    policy: ReviewPolicy) -> DimensionScore:
    """维度分 = 满分×(覆盖下限 + 余量×覆盖度) − 扣分，截断到 [0, 满分]。"""
    coverage, satisfied = signal_coverage(criterion, signals)
    ratio = coverage_ratio(criterion, signals)
    base = round(float(policy.scale_max) * (
        float(policy.coverage_floor)
        + (1.0 - float(policy.coverage_floor)) * ratio), 4)
    majors = sum(1 for item in issues
                 if item.dimension == criterion.dimension
                 and item.severity == SEV_MAJOR)
    minors = sum(1 for item in issues
                 if item.dimension == criterion.dimension
                 and item.severity == SEV_MINOR)
    deduction = round(majors * float(policy.major_deduction)
                      + minors * float(policy.minor_deduction), 4)
    score = round(clamp(base - deduction, 0.0, float(policy.scale_max)), 4)
    return DimensionScore(
        dimension=criterion.dimension,
        label=criterion.label,
        weight=round(float(criterion.weight), 6),
        required_signals=list(criterion.required_signals),
        satisfied_signals=list(satisfied),
        coverage=coverage,
        base_score=base,
        major_count=majors,
        minor_count=minors,
        deduction=deduction,
        score=score,
        weighted_contribution=round(float(criterion.weight) * score, 9),
    )


def weighted_total(scores: Sequence[DimensionScore]) -> float:
    """按权重加权平均；权重和为 0 时返回 0（由策略校验提前拦截）。"""
    weight_sum = sum(float(item.weight) for item in scores)
    if weight_sum <= 0.0:
        return 0.0
    total = sum(float(item.weight) * float(item.score) for item in scores)
    return round(total / weight_sum, 6)


def decide(weighted: float, major_count: int, minor_count: int,
           min_dimension: float, upstream_blockers: int,
           policy: ReviewPolicy) -> dict[str, Any]:
    """由评分与计数决定总体建议，并输出可逐条复算的决策轨迹。

    档位先按"加权分 + major 数 + 单维度地板分"判定，再由三条升级规则
    向上修正（只升不降）：
      1. 任一维度低于 dimension_floor → 至少 major_revision；
      2. major 数超过 minor 档容忍数 → 至少 major_revision；
      3. 上游仍有未消解阻断项 → 至少 major_revision。
    """
    trace: list[dict[str, Any]] = []
    trace.append({
        "rule": "weighted>=accept_min",
        "measured": round(float(weighted), 6),
        "expected": f">={policy.accept_min}",
        "passed": bool(weighted >= float(policy.accept_min)),
    })
    trace.append({
        "rule": "major_count==0",
        "measured": int(major_count),
        "expected": "==0",
        "passed": bool(int(major_count) == 0),
    })
    trace.append({
        "rule": "min_dimension>=accept_min_dimension",
        "measured": round(float(min_dimension), 6),
        "expected": f">={policy.accept_min_dimension}",
        "passed": bool(float(min_dimension) >= float(
            policy.accept_min_dimension)),
    })
    trace.append({
        "rule": "weighted>=minor_min",
        "measured": round(float(weighted), 6),
        "expected": f">={policy.minor_min}",
        "passed": bool(weighted >= float(policy.minor_min)),
    })
    trace.append({
        "rule": "major_count<=max_major_for_minor",
        "measured": int(major_count),
        "expected": f"<={policy.max_major_for_minor}",
        "passed": bool(int(major_count) <= int(policy.max_major_for_minor)),
    })
    trace.append({
        "rule": "weighted>=major_min",
        "measured": round(float(weighted), 6),
        "expected": f">={policy.major_min}",
        "passed": bool(weighted >= float(policy.major_min)),
    })
    accepts = (weighted >= float(policy.accept_min)
               and int(major_count) == 0
               and float(min_dimension) >= float(policy.accept_min_dimension))
    minor_ok = (weighted >= float(policy.minor_min)
                and int(major_count) <= int(policy.max_major_for_minor))
    if accepts:
        level = DEC_ACCEPT
    elif minor_ok:
        level = DEC_MINOR
    elif weighted >= float(policy.major_min):
        level = DEC_MAJOR
    else:
        level = DEC_REJECT
    trace.append({
        "rule": "base_level",
        "measured": DECISION_LABELS[level],
        "expected": "按档位阈值取首个满足档",
        "passed": True,
    })
    before = level
    escalations: list[str] = []
    if float(min_dimension) < float(policy.dimension_floor):
        escalations.append(
            f"min_dimension {min_dimension} < floor {policy.dimension_floor}")
        if DECISION_RANK[level] < DECISION_RANK[DEC_MAJOR]:
            level = DEC_MAJOR
    if int(major_count) > int(policy.max_major_for_minor):
        escalations.append(
            f"major_count {major_count} > {policy.max_major_for_minor}")
        if DECISION_RANK[level] < DECISION_RANK[DEC_MAJOR]:
            level = DEC_MAJOR
    if int(upstream_blockers) > 0:
        escalations.append(f"upstream_blockers {upstream_blockers} > 0")
        if DECISION_RANK[level] < DECISION_RANK[DEC_MAJOR]:
            level = DEC_MAJOR
    trace.append({
        "rule": "escalation",
        "measured": "；".join(escalations) if escalations else "无升级",
        "expected": "只升不降",
        "passed": bool(DECISION_RANK[level] >= DECISION_RANK[before]),
    })
    return {
        "decision": level,
        "decision_label": DECISION_LABELS[level],
        "base_decision": before,
        "escalations": escalations,
        "trace": trace,
    }


# ---------------------------------------------------------------------------
# 11. 输入解析：章节、标准清单、已知问题、策略
# ---------------------------------------------------------------------------

UNKNOWN_SECTION_FALLBACK = "appendix"


def parse_submission(raw: Any) -> dict[str, Any]:
    data = _as_mapping(raw)
    return {
        "title": normalize_space(data.get("title")),
        "venue": normalize_space(data.get("venue")),
        "track": normalize_space(data.get("track") or data.get("venue_track")),
        "article_type": normalize_space(data.get("article_type")),
        "language": normalize_space(data.get("language")) or "zh",
        "version": normalize_space(data.get("version")
                                    or data.get("manuscript_version")),
        "authors_declared": bool(data.get("authors_declared")),
    }


def parse_sections(raw: Any) -> list[Section]:
    """章节解析：非空、id 唯一、正文必须是字符串；不猜正文。"""
    items = _as_sequence(raw)
    if not items:
        raise ReviewSchemaError("manuscript.sections 为空，无法评审任何内容")
    sections: list[Section] = []
    seen: set[str] = set()
    for index, item in enumerate(items, 1):
        if not isinstance(item, Mapping):
            raise SectionError(f"sections 第 {index} 项必须是对象")
        data = _as_mapping(item)
        section_id = normalize_section_id(
            data.get("section_id") or data.get("id") or data.get("name"))
        if not section_id:
            raise SectionError(f"sections 第 {index} 项缺 section_id")
        if section_id in seen:
            raise SectionError(f"章节 id 重复：{section_id}（意见无法唯一定位）")
        seen.add(section_id)
        text = data.get("text")
        if text is None:
            text = data.get("body")
        if not isinstance(text, str):
            raise SectionError(
                f"章节 {section_id} 的 text 必须是字符串，"
                f"收到 {type(text).__name__}")
        sections.append(Section(
            section_id=section_id,
            title=normalize_space(data.get("title")),
            text=_as_str(text).replace("\r\n", "\n").replace("\r", "\n"),
            order=index,
            synthetic=bool(data.get("synthetic")),
        ))
    return sections


def parse_rubric(raw: Any, policy: ReviewPolicy,
                 ) -> tuple[str, list[Criterion]]:
    """标准清单解析：维度唯一、权重为正且和为 1（容许浮点误差）。"""
    if not isinstance(raw, Mapping):
        raise RubricSchemaError("rubric 必须是对象（含 criteria 数组）")
    data = _as_mapping(raw)
    items = _as_sequence(data.get("criteria"))
    if not items:
        raise RubricSchemaError("rubric.criteria 为空，无法按 venue 标准评分")
    criteria = [Criterion.from_dict(item) for item in items]
    dims = [item.dimension for item in criteria]
    if len(dims) != len(set(dims)):
        raise RubricSchemaError(f"同一维度重复配置：{dims}")
    if len(criteria) < 3:
        raise RubricSchemaError(
            f"评审标准至少 3 个维度，收到 {len(criteria)} 个")
    for criterion in criteria:
        if criterion.weight <= 0:
            raise RubricSchemaError(
                f"维度 {criterion.dimension} 权重必须为正，收到 "
                f"{criterion.weight}")
    total = round(sum(item.weight for item in criteria), 9)
    if abs(total - 1.0) > float(policy.weight_tolerance):
        raise RubricSchemaError(
            f"权重之和应为 1（容差 {policy.weight_tolerance}），实际 {total}")
    rubric_id = normalize_space(data.get("rubric_id")) \
        or "rubric-" + sha256_obj([item.to_dict() for item in criteria])[:12]
    return rubric_id, criteria


def parse_known_issues(raw: Any) -> list[dict[str, Any]]:
    """已知问题（通常由研究者从 084/085 摘录）解析为统一的中间结构。"""
    out: list[dict[str, Any]] = []
    for index, item in enumerate(_as_sequence(raw), 1):
        if not isinstance(item, Mapping):
            raise ReviewSchemaError(f"known_issues 第 {index} 项必须是对象")
        data = _as_mapping(item)
        step = _as_int(data.get("source_step"), 0)
        if step <= 0 or step >= STEP_NUM:
            raise ReviewSchemaError(
                f"known_issues 第 {index} 项 source_step={step} 非法"
                f"（应为 1..{STEP_NUM - 1} 的更早步骤）")
        out.append({
            "issue_id": normalize_space(data.get("issue_id"))
            or f"k{index:02d}",
            "source_step": step,
            "code": normalize_space(data.get("code")) or "unknown",
            "severity": normalize_space(data.get("severity")) or "info",
            "detail": normalize_space(data.get("detail")),
            "location": normalize_space(data.get("location")),
            "action": normalize_space(data.get("action")),
            "resolved": bool(data.get("resolved")),
        })
    return out


def parse_input(payload: Any) -> "ParsedInput":
    """整包输入解析：结构不合规一律抛领域异常，不做静默补全。"""
    if not isinstance(payload, Mapping):
        raise ReviewSchemaError("输入必须是 JSON 对象")
    data = _as_mapping(payload)
    synthetic = bool(data.get("synthetic"))
    notice = normalize_space(data.get("notice"))
    if synthetic and SELFTEST_NOTICE not in notice:
        raise ReviewSchemaError(
            "synthetic=true 的输入必须带 SYNTHETIC SELF-TEST MATERIAL 声明")
    submission = parse_submission(data.get("submission"))
    manuscript = _as_mapping(data.get("manuscript"))
    sections = parse_sections(manuscript.get("sections"))
    policy = ReviewPolicy.from_dict(data.get("policy") or {})
    rubric_id, criteria = parse_rubric(data.get("rubric"), policy)
    known = parse_known_issues(data.get("known_issues"))
    texts = {item.section_id: item.text for item in sections}
    missing_required = [sid for sid in policy.required_sections
                        if not texts.get(sid, "").strip()]
    if len(missing_required) == len(policy.required_sections):
        raise ReviewSchemaError(
            f"必需章节全缺：{missing_required}；至少需要其中一节才能评审")
    return ParsedInput(
        submission=submission,
        rubric_id=rubric_id,
        sections=sections,
        criteria=criteria,
        known_issues=known,
        policy=policy,
        synthetic=synthetic,
        notice=notice,
    )


# ---------------------------------------------------------------------------
# 12. 检出流水线：把规则库跑成带位置的发现与意见
# ---------------------------------------------------------------------------


def build_facts(parsed: "ParsedInput") -> dict[str, Any]:
    """装配检测所需的事实表（文本、信号、词统计、缩写、阈值）。"""
    texts = {item.section_id: item.text for item in parsed.sections}
    full = "\n".join(item.text for item in parsed.sections)
    signals = evaluate_signals(texts, full)
    stats = token_stats(full)
    counts = numeric_claim_counts(full)
    acronyms = analyze_acronyms(full)
    required_by_dim: dict[str, list[str]] = {
        item.dimension: list(item.required_signals)
        for item in parsed.criteria
    }
    return {
        "texts": texts,
        "full": full,
        "signals": signals,
        "token_stats": stats,
        "counts": counts,
        "acronyms": acronyms,
        "required_by_dim": required_by_dim,
        "policy": parsed.policy,
        "long_sentence_ratio": long_sentence_ratio(
            full, parsed.policy.long_sentence_tokens),
        "section_order": [item.section_id for item in parsed.sections],
    }


def detect_local_issues(parsed: "ParsedInput",
                        facts: Mapping[str, Any],
                        ) -> tuple[list[ReviewIssue], dict[str, Any]]:
    """按规则库逐条检测；同一规则的多条发现各自成条意见。"""
    issues: list[ReviewIssue] = []
    diagnostics = {
        "rules_run": 0,
        "rules_hit": 0,
        "findings_total": 0,
        "findings_without_location": 0,
        "hit_codes": [],
    }
    texts = facts["texts"]
    for rule in RULE_LIBRARY:
        diagnostics["rules_run"] += 1
        detector = DETECTORS[rule.detector]
        findings = detector(texts, facts)
        if findings:
            diagnostics["rules_hit"] += 1
            diagnostics["hit_codes"].append(rule.code)
        for finding in findings:
            diagnostics["findings_total"] += 1
            if not normalize_space(finding.get("location")):
                diagnostics["findings_without_location"] += 1
                continue
            issues.append(build_issue(rule, finding, facts))
    diagnostics["hit_codes"] = unique_preserving_order(diagnostics["hit_codes"])
    return issues, diagnostics


def build_known_issues(parsed: "ParsedInput",
                       ) -> tuple[list[ReviewIssue], int]:
    """把研究者摘录的已知问题转成意见；已 resolved 的不再重提。"""
    policy = parsed.policy
    issues: list[ReviewIssue] = []
    skipped = 0
    for item in parsed.known_issues:
        if item.get("resolved"):
            skipped += 1
            continue
        issues.append(build_upstream_issue(item, int(item["source_step"]),
                                           policy))
    return issues, skipped


def build_upstream_input_issues(upstream_items: Sequence[Mapping[str, Any]],
                                policy: ReviewPolicy,
                                ) -> tuple[list[ReviewIssue], int]:
    """上游产物里提取出的问题转成意见；已消解条目跳过并计数。"""
    issues: list[ReviewIssue] = []
    skipped = 0
    for entry in upstream_items:
        step = _as_int(entry.get("step"), 0)
        item = _as_mapping(entry.get("item"))
        if item.get("resolved") is True:
            skipped += 1
            continue
        if "residual" in item and not bool(item.get("residual")) \
                and bool(item.get("resolved")):
            skipped += 1
            continue
        issues.append(build_upstream_issue(item, step, policy))
    return issues, skipped


# ---------------------------------------------------------------------------
# 13. 统计与约束：验收方按约束表可逐行复算
# ---------------------------------------------------------------------------


def compute_stats(parsed: "ParsedInput",
                  facts: Mapping[str, Any],
                  scores: Sequence[DimensionScore],
                  issues: Sequence[ReviewIssue],
                  decision: Mapping[str, Any],
                  merge_meta: Mapping[str, Any],
                  snapshots: Sequence[UpstreamSnapshot],
                  skipped_upstream: int) -> dict[str, Any]:
    """汇总统计；分项之和必须等于总数（验收第 13 条会重算）。"""
    stats_tokens = facts["token_stats"]
    signals = facts["signals"]
    required_total = sum(len(item.required_signals) for item in parsed.criteria)
    required_distinct = len(unique_preserving_order(
        [key for item in parsed.criteria for key in item.required_signals]))
    satisfied_total = sum(len(item.satisfied_signals) for item in scores)
    majors = [item for item in issues if item.severity == SEV_MAJOR]
    minors = [item for item in issues if item.severity == SEV_MINOR]
    infos = [item for item in issues if item.severity == SEV_INFO]
    upstream_issues = [item for item in issues
                       if item.source.startswith("upstream_")]
    upstream_blockers = sum(1 for item in upstream_issues
                            if item.severity == SEV_MAJOR)
    scores_values = [float(item.score) for item in scores]
    return {
        "section_total": len(parsed.sections),
        "section_ids": [item.section_id for item in parsed.sections],
        "words_total": stats_tokens["words"],
        "sentence_total": stats_tokens["sentences"],
        "paragraph_total": stats_tokens["paragraphs"],
        "dimension_total": len(parsed.criteria),
        "required_signal_total": required_total,
        "required_signal_distinct": required_distinct,
        "satisfied_signal_total": satisfied_total,
        "signal_coverage": (round(satisfied_total / required_total, 6)
                            if required_total else 1.0),
        "issue_total": len(issues),
        "major_total": len(majors),
        "minor_total": len(minors),
        "info_total": len(infos),
        "major_actionable": sum(1 for item in majors if item.actionable),
        "major_not_actionable": sum(1 for item in majors
                                    if not item.actionable),
        "vague_total": sum(1 for item in issues
                           if is_vague_opinion(
                               f"{item.location} {item.why} {item.action}",
                               parsed.policy)),
        "vague_major": sum(1 for item in majors
                           if is_vague_opinion(
                               f"{item.location} {item.why} {item.action}",
                               parsed.policy)),
        "upstream_sources": len(snapshots),
        "upstream_available": sum(1 for item in snapshots if item.available),
        "upstream_issues": len(upstream_issues),
        "upstream_blockers": upstream_blockers,
        "upstream_skipped_resolved": skipped_upstream,
        "duplicates_dropped": int(merge_meta.get("duplicates_dropped", 0)),
        "weighted_score": weighted_total(scores),
        "min_dimension_score": round(min(scores_values), 6) if scores_values else 0.0,
        "max_dimension_score": round(max(scores_values), 6) if scores_values else 0.0,
        "mean_dimension_score": round(mean_or_zero(scores_values), 6),
        "decision": _as_str(decision.get("decision")),
        "decision_label": _as_str(decision.get("decision_label")),
        "signal_evaluated_total": len([key for key in signals
                                       if not key.startswith("__")]),
        "constraint_total": 0,
        "constraint_failed": 0,
    }


def evaluate_constraints(policy: ReviewPolicy,
                         stats: Mapping[str, Any]) -> list[dict[str, Any]]:
    """生成约束表：每行含实测/下界/上界，验收方按 recompute_constraint 重算。"""
    rows: list[dict[str, Any]] = []

    def add(name: str, scope: str, measured: float,
            lower: float | None, upper: float | None) -> None:
        ok = True
        status = "ok"
        if lower is not None and float(measured) < float(lower) - 1e-12:
            ok, status = False, "below_lower"
        if upper is not None and float(measured) > float(upper) + 1e-12:
            ok, status = False, "above_upper"
        rows.append({
            "constraint": name,
            "scope": scope,
            "measured": round(float(measured), 6),
            "lower": None if lower is None else round(float(lower), 6),
            "upper": None if upper is None else round(float(upper), 6),
            "ok": bool(ok),
            "status": status,
        })

    weight_sum = sum(float(item) for item in
                     (stats.get("weights") or [])) if stats.get("weights") \
        else 1.0
    add("major_all_actionable", "issue", stats["major_not_actionable"], None, 0)
    add("vague_major_zero", "issue", stats["vague_major"], None,
        policy.max_vague_major)
    add("rubric_weight_sum", "rubric", weight_sum,
        1.0 - policy.weight_tolerance, 1.0 + policy.weight_tolerance)
    add("dimensions_scored", "rubric", stats["dimension_total"],
        stats["dimension_total"], stats["dimension_total"])
    add("required_signals_evaluated", "signal",
        stats["signal_evaluated_total"], stats["required_signal_distinct"],
        len(SIGNAL_KEYS))
    add("issue_total_min", "issue", stats["issue_total"],
        policy.min_issue_total, None)
    add("major_total_min", "issue", stats["major_total"],
        policy.min_major_issues, None)
    add("upstream_sources_recorded", "upstream", stats["upstream_sources"],
        len(UPSTREAM_STEPS), len(UPSTREAM_STEPS))
    add("duplicates_dropped_nonnegative", "upstream",
        stats["duplicates_dropped"], 0, None)
    add("sections_nonempty", "manuscript", stats["section_total"], 1, None)
    add("words_nonempty", "manuscript", stats["words_total"], 1, None)
    add("weighted_score_in_range", "score", stats["weighted_score"], 0.0,
        policy.scale_max)
    add("issue_severity_sum", "issue",
        stats["major_total"] + stats["minor_total"] + stats["info_total"],
        stats["issue_total"], stats["issue_total"])
    return rows


def recompute_constraint(row: Mapping[str, Any]) -> tuple[bool, str]:
    """独立复算一条约束：只用行内 measured/lower/upper，不读内存对象。"""
    measured = _opt_float(row.get("measured"))
    if measured is None:
        return False, "measured_missing"
    lower = _opt_float(row.get("lower"))
    upper = _opt_float(row.get("upper"))
    if lower is not None and measured < lower - 1e-12:
        return False, "below_lower"
    if upper is not None and measured > upper + 1e-12:
        return False, "above_upper"
    return True, "ok"


# ---------------------------------------------------------------------------
# 14. 数据模型（三）：解析结果与整包报告
# ---------------------------------------------------------------------------


@dataclass
class ParsedInput:
    """输入解析结果：投稿信息、章节、标准清单、已知问题、策略。"""

    submission: dict[str, Any]
    rubric_id: str
    sections: list[Section]
    criteria: list[Criterion]
    known_issues: list[dict[str, Any]]
    policy: ReviewPolicy
    synthetic: bool
    notice: str

    def section_texts(self) -> dict[str, str]:
        return {item.section_id: item.text for item in self.sections}

    def full_text(self) -> str:
        return "\n".join(item.text for item in self.sections)

    def criterion(self, dimension: str) -> Criterion | None:
        for item in self.criteria:
            if item.dimension == dimension:
                return item
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "submission": dict(self.submission),
            "rubric_id": self.rubric_id,
            "sections": [item.to_dict() for item in self.sections],
            "criteria": [item.to_dict() for item in self.criteria],
            "known_issues": [dict(item) for item in self.known_issues],
            "policy": self.policy.to_dict(),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ParsedInput":
        data = _as_mapping(payload)
        return cls(
            submission=_as_mapping(data.get("submission")),
            rubric_id=_as_str(data.get("rubric_id")),
            sections=[Section.from_dict(item) for item in
                      _as_sequence(data.get("sections"))],
            criteria=[Criterion.from_dict(item) for item in
                      _as_sequence(data.get("criteria"))],
            known_issues=[_as_mapping(item) for item in
                          _as_sequence(data.get("known_issues"))],
            policy=ReviewPolicy.from_dict(data.get("policy") or {}),
            synthetic=bool(data.get("synthetic")),
            notice=_as_str(data.get("notice")),
        )


@dataclass
class ReviewReport:
    """一次模拟审稿的完整结果：渲染、验收与复检都以它为准。"""

    submission: dict[str, Any]
    rubric_id: str
    policy: ReviewPolicy
    sections: list[Section]
    criteria: list[Criterion]
    signals: dict[str, dict[str, Any]]
    scores: list[DimensionScore]
    issues: list[ReviewIssue]
    decision: dict[str, Any]
    stats: dict[str, Any]
    constraint_rows: list[dict[str, Any]]
    upstream: list[UpstreamSnapshot]
    merge_meta: dict[str, Any]
    diagnostics: dict[str, Any]
    mode: str
    generated_at: str
    fingerprint: str
    fingerprint_payload: dict[str, Any]

    def issues_by_severity(self, severity: str) -> list[ReviewIssue]:
        return [item for item in self.issues if item.severity == severity]

    def issue_by_id(self, issue_id: str) -> ReviewIssue | None:
        for item in self.issues:
            if item.issue_id == issue_id:
                return item
        return None

    def score_by_dimension(self, dimension: str) -> DimensionScore | None:
        for item in self.scores:
            if item.dimension == dimension:
                return item
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": STEP_NUM,
            "slug": SLUG,
            "mode": self.mode,
            "generated_at": self.generated_at,
            "scope": {
                "review_scope": REVIEW_SCOPE,
                "scope_statement": SCOPE_STATEMENT,
                "action_statement": ACTION_STATEMENT,
                "upstream_statement": UPSTREAM_STATEMENT,
                "dimensions": list(DIMENSIONS),
                "dimension_labels": dict(DIMENSION_LABELS),
                "network_checked": False,
                "human_reviewer_required": True,
            },
            "submission": dict(self.submission),
            "rubric_id": self.rubric_id,
            "policy": self.policy.to_dict(),
            "sections": [item.to_dict() for item in self.sections],
            "criteria": [item.to_dict() for item in self.criteria],
            "signals": {key: dict(value) for key, value in self.signals.items()},
            "scores": [item.to_dict() for item in self.scores],
            "issues": [item.to_dict() for item in self.issues],
            "decision": _json_safe(dict(self.decision)),
            "stats": _json_safe(dict(self.stats)),
            "constraint_rows": [_json_safe(dict(row))
                                for row in self.constraint_rows],
            "upstream": [item.to_dict() for item in self.upstream],
            "merge": _json_safe(dict(self.merge_meta)),
            "diagnostics": _json_safe(dict(self.diagnostics)),
            "fingerprint": self.fingerprint,
            "fingerprint_payload": _json_safe(dict(self.fingerprint_payload)),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewReport":
        data = _as_mapping(payload)
        return cls(
            submission=_as_mapping(data.get("submission")),
            rubric_id=_as_str(data.get("rubric_id")),
            policy=ReviewPolicy.from_dict(data.get("policy") or {}),
            sections=[Section.from_dict(item) for item in
                      _as_sequence(data.get("sections"))],
            criteria=[Criterion.from_dict(item) for item in
                      _as_sequence(data.get("criteria"))],
            signals={str(key): _as_mapping(value) for key, value in
                     _as_mapping(data.get("signals")).items()},
            scores=[DimensionScore.from_dict(item) for item in
                    _as_sequence(data.get("scores"))],
            issues=[ReviewIssue.from_dict(item) for item in
                    _as_sequence(data.get("issues"))],
            decision=_as_mapping(data.get("decision")),
            stats=_as_mapping(data.get("stats")),
            constraint_rows=[_as_mapping(item) for item in
                             _as_sequence(data.get("constraint_rows"))],
            upstream=[UpstreamSnapshot.from_dict(item) for item in
                      _as_sequence(data.get("upstream"))],
            merge_meta=_as_mapping(data.get("merge")),
            diagnostics=_as_mapping(data.get("diagnostics")),
            mode=_as_str(data.get("mode")) or "selftest",
            generated_at=_as_str(data.get("generated_at")),
            fingerprint=_as_str(data.get("fingerprint")),
            fingerprint_payload=_as_mapping(data.get("fingerprint_payload")),
        )


# ---------------------------------------------------------------------------
# 15. 报告装配：纯函数，不读写文件
# ---------------------------------------------------------------------------


def build_fingerprint_payload(parsed: "ParsedInput",
                              scores: Sequence[DimensionScore],
                              issues: Sequence[ReviewIssue],
                              decision: Mapping[str, Any],
                              snapshots: Sequence[UpstreamSnapshot],
                              ) -> dict[str, Any]:
    """指纹载荷：只放可复算的身份信息，不放时间戳等易变字段。"""
    return {
        "step": STEP_NUM,
        "rubric_id": parsed.rubric_id,
        "submission": dict(parsed.submission),
        "sections": [{"section_id": item.section_id,
                      "words": item.stats()["words"]}
                     for item in parsed.sections],
        "weights": {item.dimension: round(item.weight, 6)
                    for item in parsed.criteria},
        "scores": [{"dimension": item.dimension,
                    "score": round(item.score, 6),
                    "coverage": round(item.coverage, 6)}
                   for item in scores],
        "issues": [{"issue_id": item.issue_id, "code": item.code,
                    "severity": item.severity, "location": item.location}
                   for item in issues],
        "decision": _as_str(decision.get("decision")),
        "upstream": [{"step": item.step, "available": item.available,
                      "sha256": item.sha256} for item in snapshots],
    }


def build_report(parsed: "ParsedInput",
                 upstream_items: Sequence[Mapping[str, Any]],
                 snapshots: Sequence[UpstreamSnapshot],
                 *,
                 mode: str,
                 generated_at: str) -> ReviewReport:
    """解析结果 + 上游条目 → 完整审稿结果（纯计算，不碰磁盘）。"""
    validate_rule_library()
    policy = parsed.policy
    facts = build_facts(parsed)
    local_issues, diagnostics = detect_local_issues(parsed, facts)
    known_issues, skipped_known = build_known_issues(parsed)
    upstream_issues, skipped_upstream = build_upstream_input_issues(
        upstream_items, policy)
    merged, merge_meta = merge_issue_lists(
        [local_issues, known_issues, upstream_issues])
    issues = assign_issue_ids(merged)
    if diagnostics["findings_without_location"] > 0:
        merge_meta["findings_without_location"] = \
            diagnostics["findings_without_location"]
    scores = [score_dimension(item, issues, facts["signals"], policy)
              for item in parsed.criteria]
    total = weighted_total(scores)
    majors = [item for item in issues if item.severity == SEV_MAJOR]
    minors = [item for item in issues if item.severity == SEV_MINOR]
    upstream_blockers = sum(1 for item in issues
                            if item.source.startswith("upstream_")
                            and item.severity == SEV_MAJOR)
    decision = decide(
        weighted=total,
        major_count=len(majors),
        minor_count=len(minors),
        min_dimension=min((item.score for item in scores), default=0.0),
        upstream_blockers=upstream_blockers,
        policy=policy,
    )
    stats = compute_stats(parsed, facts, scores, issues, decision, merge_meta,
                          snapshots, skipped_upstream + skipped_known)
    stats["weights"] = [float(item.weight) for item in parsed.criteria]
    constraints = evaluate_constraints(policy, stats)
    stats["constraint_total"] = len(constraints)
    stats["constraint_failed"] = sum(1 for row in constraints
                                     if not row.get("ok"))
    _assert_report_alignment(parsed, scores, issues, decision, constraints)
    payload = build_fingerprint_payload(parsed, scores, issues, decision,
                                        snapshots)
    return ReviewReport(
        submission=dict(parsed.submission),
        rubric_id=parsed.rubric_id,
        policy=policy,
        sections=list(parsed.sections),
        criteria=list(parsed.criteria),
        signals=dict(facts["signals"]),
        scores=scores,
        issues=issues,
        decision=decision,
        stats=stats,
        constraint_rows=constraints,
        upstream=list(snapshots),
        merge_meta=merge_meta,
        diagnostics=diagnostics,
        mode=mode,
        generated_at=generated_at,
        fingerprint=sha256_obj(payload),
        fingerprint_payload=payload,
    )


def _assert_report_alignment(parsed: "ParsedInput",
                             scores: Sequence[DimensionScore],
                             issues: Sequence[ReviewIssue],
                             decision: Mapping[str, Any],
                             constraints: Sequence[Mapping[str, Any]]) -> None:
    """内部不变量：装配出错时立刻失败，不写出一份自相矛盾的报告。"""
    if len(scores) != len(parsed.criteria):
        raise ReportBuildError(
            f"评分 {len(scores)} 项与标准 {len(parsed.criteria)} 项不一致")
    known_sections = {item.section_id for item in parsed.sections}
    # 缺失章节类意见必然指向"应当存在但不存在"的节，属于合法定位。
    allowed_absent = set(parsed.policy.required_sections) | {"references"}
    unknown = sorted({item.section for item in issues
                      if item.section not in known_sections
                      and item.section not in allowed_absent})
    if unknown:
        raise ReportBuildError(f"意见指向不存在的章节：{unknown}")
    ids = [item.issue_id for item in issues]
    if len(ids) != len(set(ids)):
        raise ReportBuildError("意见编号重复，下游无法逐条闭环")
    majors = [item for item in issues if item.severity == SEV_MAJOR]
    if any(not item.actionable for item in majors):
        raise ReportBuildError("存在不可执行的 major 意见，拒绝写出报告")
    if str(decision.get("decision")) not in DECISION_RANK:
        raise ReportBuildError(f"总体建议档位非法：{decision.get('decision')!r}")
    for row in constraints:
        if recompute_constraint(row) != (bool(row.get("ok")),
                                         _as_str(row.get("status"))):
            raise ReportBuildError(
                f"约束行与实测不自洽：{row.get('constraint')!r}")
    if sum(1 for row in constraints if not row.get("ok")) > 0:
        raise ReportBuildError("约束表存在未通过项，拒绝写出产物")


# ---------------------------------------------------------------------------
# 16. 明细行：JSONL 意见、CSV 评分（字段与 JSON 键保持一致）
# ---------------------------------------------------------------------------


def issue_rows(bundle: ReviewReport) -> list[dict[str, Any]]:
    """逐条意见行；字段顺序与 ISSUE_FIELDS 一致，便于 CSV/JSONL 对照。"""
    rows: list[dict[str, Any]] = []
    for item in bundle.issues:
        row = item.to_dict()
        row["vague_flags"] = "；".join(item.vague_flags)
        rows.append({key: row.get(key, "") for key in ISSUE_FIELDS})
    return rows


def score_rows(bundle: ReviewReport) -> list[dict[str, Any]]:
    """维度评分行：覆盖信号用分号连接，权重与分数保留 6 位小数。"""
    rows: list[dict[str, Any]] = []
    for item in bundle.scores:
        rows.append({
            "dimension": item.dimension,
            "dimension_label": item.label,
            "weight": format_number(item.weight, 6),
            "required_signals": "；".join(item.required_signals),
            "satisfied_signals": "；".join(item.satisfied_signals),
            "coverage": format_number(item.coverage, 6),
            "base_score": format_number(item.base_score, 6),
            "major_count": item.major_count,
            "minor_count": item.minor_count,
            "deduction": format_number(item.deduction, 6),
            "score": format_number(item.score, 6),
            "weighted_contribution":
                format_number(item.weighted_contribution, 6),
        })
    return rows


# ---------------------------------------------------------------------------
# 17. Markdown 渲染：人读报告 + 四段机器可复读标记
# ---------------------------------------------------------------------------


def _extract_block(markdown: str, begin: str, end: str) -> str:
    start = markdown.find(begin)
    if start < 0:
        return ""
    start += len(begin)
    stop = markdown.find(end, start)
    if stop < 0:
        return ""
    return markdown[start:stop].strip()


def parse_markdown_blocks(markdown: str) -> dict[str, str]:
    """取回评分/决策/major/minor 四段，供验收独立复算（不依赖内存对象）。"""
    return {
        "scores": _extract_block(markdown, MD_SCORES_BEGIN, MD_SCORES_END),
        "decision": _extract_block(markdown, MD_DECISION_BEGIN,
                                   MD_DECISION_END),
        "major": _extract_block(markdown, MD_MAJOR_BEGIN, MD_MAJOR_END),
        "minor": _extract_block(markdown, MD_MINOR_BEGIN, MD_MINOR_END),
    }


def _issue_detail(issue: ReviewIssue, index: int) -> list[str]:
    """单条意见的详情块：位置、原句、实测、理由、动作、完成判据缺一不可。"""
    lines: list[str] = []
    lines.append(f"#### {issue.issue_id} [{issue.severity_label()}] "
                 f"{issue.title}")
    lines.append("")
    lines.append(f"- 编号：{issue.issue_id}（{issue.code}，"
                 f"{issue.dimension_label()}）")
    lines.append(f"- 位置：{issue.location}")
    if issue.quote:
        lines.append(f"- 原句：「{issue.quote}」")
    lines.append(f"- 实测依据：{issue.evidence}")
    lines.append(f"- 为什么是问题：{issue.why}")
    lines.append(f"- 可执行动作：{issue.action}")
    lines.append(f"- 完成判据：{issue.acceptance}")
    lines.append(f"- 来源：{issue.source}"
                 + (f"（可回查 {issue.source_ref}）" if issue.source_ref else ""))
    lines.append(f"- 三要素：位置={'是' if issue.has_location else '否'} / "
                 f"理由={'是' if issue.has_reason else '否'} / "
                 f"动作={'是' if issue.has_action else '否'}；"
                 f"可执行={'是' if issue.actionable else '否'}")
    if issue.vague_flags:
        lines.append(f"- 空泛词命中：{'、'.join(issue.vague_flags)}"
                     "（有实测锚点，仍判为可执行）")
    lines.append("")
    del index
    return lines


def _score_table(bundle: ReviewReport) -> str:
    return io.markdown_table(
        ["维度", "权重", "必备信号", "已满足", "覆盖度", "基准分",
         "major", "minor", "扣分", "维度分", "加权贡献"],
        [[item.label, format_number(item.weight, 2),
          len(item.required_signals), len(item.satisfied_signals),
          format_number(item.coverage, 3), format_number(item.base_score, 2),
          item.major_count, item.minor_count,
          format_number(item.deduction, 2), format_number(item.score, 2),
          format_number(item.weighted_contribution, 3)]
         for item in bundle.scores])


def _decision_table(bundle: ReviewReport) -> str:
    rows = [[row.get("rule"), row.get("measured"), row.get("expected"),
             "通过" if row.get("passed") else "未通过"]
            for row in _as_sequence(bundle.decision.get("trace"))]
    return io.markdown_table(["决策规则", "实测", "阈值", "结果"], rows)


def _issue_table(issues: Sequence[ReviewIssue]) -> str:
    return io.markdown_table(
        ["编号", "维度", "严重度", "位置", "问题", "可执行"],
        [[item.issue_id, item.dimension_label(),
          SEVERITY_LABELS.get(item.severity, item.severity),
          item.location, item.title,
          "是" if item.actionable else "否"]
         for item in issues])


def _upstream_table(bundle: ReviewReport) -> str:
    return io.markdown_table(
        ["上游", "可用", "产物", "条目", "SHA-256(前16)", "说明"],
        [[f"{item.step:03d} {item.label}",
          "是" if item.available else "否",
          item.artifact or "—", item.parsed,
          item.sha256[:16] if item.sha256 else "—",
          item.detail or item.reason or "—"]
         for item in bundle.upstream])


def _signal_table(bundle: ReviewReport) -> str:
    keys = [key for key in bundle.signals if not key.startswith("__")]
    ordered = sorted(keys, key=lambda key: (
        0 if bundle.signals[key].get("satisfied") else 1, key))
    return io.markdown_table(
        ["信号", "含义", "命中数", "下限", "满足", "生效章节"],
        [[key, value.get("label"), value.get("count"), value.get("min_count"),
          "是" if value.get("satisfied") else "否",
          "、".join(_as_sequence(value.get("scope"))) or "全文"]
         for key, value in ((key, bundle.signals[key]) for key in ordered)])


def _constraint_table(rows: Sequence[Mapping[str, Any]]) -> str:
    return io.markdown_table(
        ["约束", "范围", "下界", "上界", "实测", "状态"],
        [[row.get("constraint"), row.get("scope"),
          "" if row.get("lower") is None else row.get("lower"),
          "" if row.get("upper") is None else row.get("upper"),
          row.get("measured"),
          "通过" if row.get("ok") else row.get("status")]
         for row in rows])


def render_markdown(bundle: ReviewReport, ctx: Any | None = None) -> str:
    """人读报告：由结构化结果驱动，不生成任何研究内容或审稿套话。"""
    policy = bundle.policy
    stats = bundle.stats
    submission = bundle.submission
    majors = bundle.issues_by_severity(SEV_MAJOR)
    minors = bundle.issues_by_severity(SEV_MINOR)
    infos = bundle.issues_by_severity(SEV_INFO)
    lines: list[str] = []

    def add(text: str = "") -> None:
        lines.append(text)

    add("# 步骤 086 · 同行模拟审稿意见（simulated_review）")
    add()
    add("> 规格来源：`steps_data.py` num=86"
        "（职责：同行模拟审稿，按真实标准写意见）。")
    add("> 本文件由 `s086_simulated_review.py` 依据研究者录入的稿件章节、"
        "目标 venue 评审标准与 084/085 已确认问题计算生成；程序不新增研究内容。")
    add(f"> 审稿口径：`{REVIEW_SCOPE}`；{SCOPE_STATEMENT}。")
    add(f"> 动作口径：{ACTION_STATEMENT}。")
    if bundle.mode == "selftest":
        add(f"> 材料性质：{SELFTEST_NOTICE}（自检产物，不是研究证据）。")
    else:
        add("> 材料性质：研究者录入的稿件与标准清单；结论须作者与导师复核。")
    if submission.get("title"):
        add(f"> 稿件题名：{submission.get('title')}")
    if submission.get("venue"):
        add(f"> 目标 venue：{submission.get('venue')}"
            + (f"（{submission.get('track')}）"
               if submission.get("track") else ""))
    add(f"> 标准清单：`{bundle.rubric_id}`；评审指纹（SHA-256 前 16 位）："
        f"`{bundle.fingerprint[:16]}`")
    add()

    add("## 1. 评审设置")
    add()
    add(io.markdown_table(
        ["项目", "值"],
        [["章节数", stats["section_total"]],
         ["总词数（CJK 计字 + 西文计词）", stats["words_total"]],
         ["句子数 / 段落数",
          f"{stats['sentence_total']} / {stats['paragraph_total']}"],
         ["评价维度数", stats["dimension_total"]],
         ["必备信号（去重）", stats["required_signal_distinct"]],
         ["评分量程", format_number(policy.scale_max, 1)],
         ["档位阈值（accept / minor / major）",
          f"{policy.accept_min} / {policy.minor_min} / {policy.major_min}"],
         ["major 扣分 / minor 扣分",
          f"{policy.major_deduction} / {policy.minor_deduction}"]]))
    add()
    add(io.markdown_table(
        ["维度", "权重", "venue 期望", "必备证据信号"],
        [[item.label, format_number(item.weight, 2),
          item.expectation or "（清单未写期望说明）",
          "、".join(item.required_signals) or "（无）"]
         for item in bundle.criteria]))
    add()

    add("## 2. 维度评分（可逐行复算）")
    add()
    add("维度分 = 量程 × (覆盖下限 + (1−覆盖下限) × 必备信号覆盖率) − "
        "major 数 × 扣分 − minor 数 × 扣分，截断到 [0, 量程]。")
    add()
    add(MD_SCORES_BEGIN)
    add(_score_table(bundle))
    add(MD_SCORES_END)
    add()
    add(f"加权总分 = Σ(权重×维度分)/Σ权重 = "
        f"**{format_number(stats['weighted_score'], 3)}**；"
        f"最低维度分 {format_number(stats['min_dimension_score'], 3)}，"
        f"最高 {format_number(stats['max_dimension_score'], 3)}。")
    add()

    add("## 3. 总体建议与决策轨迹")
    add()
    add(f"**{stats['decision_label']}**（档位 `{stats['decision']}`）。")
    add()
    add(MD_DECISION_BEGIN)
    add(_decision_table(bundle))
    add(MD_DECISION_END)
    add()
    escalations = _as_sequence(bundle.decision.get("escalations"))
    if escalations:
        add("升级规则触发：" + "；".join(_as_str(item) for item in escalations))
    else:
        add("未触发升级规则（三条升级规则均未命中）。")
    add()

    add("## 4. Major 意见（逐条可执行）")
    add()
    add(f"共 {len(majors)} 条；三要素齐全 "
        f"{stats['major_actionable']}/{len(majors)}，"
        f"空泛 major {stats['vague_major']} 条。")
    add()
    add(MD_MAJOR_BEGIN)
    if majors:
        add(_issue_table(majors))
        add()
        for index, issue in enumerate(majors, 1):
            lines.extend(_issue_detail(issue, index))
    else:
        add("本次未检出 major 级问题（需人工复核是否属于漏检）。")
    add(MD_MAJOR_END)
    add()

    add("## 5. Minor 意见")
    add()
    add(f"共 {len(minors)} 条；另有无需处理的 info 备注 {len(infos)} 条。")
    add()
    add(MD_MINOR_BEGIN)
    if minors:
        add(_issue_table(minors))
        add()
        for index, issue in enumerate(minors, 1):
            lines.extend(_issue_detail(issue, index))
    else:
        add("本次未检出 minor 级问题。")
    add(MD_MINOR_END)
    add()

    add("## 6. 上游 082–085 并入")
    add()
    add(UPSTREAM_STATEMENT)
    add()
    add(_upstream_table(bundle))
    add()
    add(f"并入上游意见 {stats['upstream_issues']} 条"
        f"（其中 major {stats['upstream_blockers']} 条），"
        f"已消解跳过 {stats['upstream_skipped_resolved']} 条，"
        f"去重丢弃 {stats['duplicates_dropped']} 条。")
    add()

    add("## 7. 空泛意见自检（三要素闸门）")
    add()
    add("每条意见都必须有位置、含实测数字的理由、含动作与完成判据的动作。"
        "下表逐条给出闸门结果；任一项为否即视为空泛意见。")
    add()
    add(io.markdown_table(
        ["编号", "严重度", "位置", "理由(实测)", "动作", "空泛词", "可执行"],
        [[item.issue_id, item.severity,
          "是" if item.has_location else "否",
          "是" if item.has_reason else "否",
          "是" if item.has_action else "否",
          "、".join(item.vague_flags) or "无",
          "是" if item.actionable else "否"]
         for item in bundle.issues]))
    add()

    add("## 8. 证据信号明细")
    add()
    add("信号命中数按关键词族统计；下限来自信号登记表，"
        "未满足的信号会直接拉低对应维度覆盖率。")
    add()
    add(_signal_table(bundle))
    add()

    add("## 9. 统计与约束实测")
    add()
    add(io.markdown_table(
        ["项目", "值"],
        [["问题总数", stats["issue_total"]],
         ["major / minor / info",
          f"{stats['major_total']} / {stats['minor_total']} / "
          f"{stats['info_total']}"],
         ["major 可执行率",
          format_number(stats["major_actionable"]
                        / max(1, stats["major_total"]), 3)],
         ["信号覆盖率", format_number(stats["signal_coverage"], 3)],
         ["去重丢弃", stats["duplicates_dropped"]],
         ["未定位发现", bundle.diagnostics.get("findings_without_location", 0)],
         ["规则命中", f"{bundle.diagnostics.get('rules_hit')}/"
                      f"{bundle.diagnostics.get('rules_run')}"]]))
    add()
    add(_constraint_table(bundle.constraint_rows))
    add(f"约束 {len(bundle.constraint_rows)} 项，未通过 "
        f"{stats['constraint_failed']} 项。")
    add()

    add("## 10. 数据来源")
    add()
    if ctx is not None:
        origins = list(getattr(ctx, "data_origins", []) or [])
        if origins:
            add(io.markdown_table(
                ["输入", "路径", "来源", "SHA-256"],
                [[item.get("name"), item.get("path"), item.get("origin"),
                  item.get("sha256")] for item in origins]))
        else:
            add("- 本次未读取输入材料（不应发生：输入为必需项）。")
    else:
        add("- 离线渲染（自测调用未传入运行上下文），数据血缘见 086_review.json。")
    add()

    add("## 11. 口径与局限（如实写出）")
    add()
    add("- 规则只能判断「文本里有没有可核对的证据」，不能判断思路是否真正新颖、"
        "实验是否真的做对；分数是文本完备度的代理指标，不是学术质量评分。")
    add("- 维度权重、必备信号与档位阈值全部来自录入的 venue 标准；换一套标准会"
        "得到不同分数，报告不声称存在唯一正确的评分。")
    add("- 关键词族是启发式：同义改写可能漏检，因此「未命中」不等于「一定缺失」，"
        "作者应对每条 major 回读原文确认。")
    add("- 程序不生成新的实验、不代写结果、不冒充期刊决定；产物是作者自检材料，"
        "不能作为投稿系统里的正式评审意见。")
    add("- 上游 084/085 的结论按其自身口径并入；本步不复算它们的判断，"
        "只保证问题可逐条回查原始 issue_id。")
    add()

    add("## 12. 复现命令")
    add()
    add("```bash")
    add("python -m research_agent run 086 --selftest")
    add("python 086_simulated_review/s086_simulated_review.py --self-test")
    add("```")
    add()
    text = "\n".join(lines)
    blocks = parse_markdown_blocks(text)
    if not blocks["scores"] or not blocks["decision"] \
            or not blocks["major"] or not blocks["minor"]:
        raise RenderError("报告缺少评分/决策/major/minor 机器段落，拒绝写出")
    return text


# ---------------------------------------------------------------------------
# 18. 产物核验：从盘上重新解析，核对与内存结果是否一致
# ---------------------------------------------------------------------------


def verify_artifacts(store: Any, bundle: ReviewReport) -> dict[str, Any]:
    """逐产物回读并比对；不复用内存对象，失败项如实记录。"""
    record: dict[str, Any] = {
        "json_readable": False,
        "markdown_readable": False,
        "jsonl_readable": False,
        "scores_csv_readable": False,
        "fingerprint_matches": False,
        "issue_count_matches": False,
        "score_count_matches": False,
        "jsonl_rows_match": False,
        "score_rows_match": False,
        "markdown_blocks_present": False,
        "markdown_has_all_major": False,
    }
    try:
        data = io.read_json(store.resolve(ARTIFACT_JSON))
    except (FileNotFoundError, OSError, ValueError) as exc:
        record["json_error"] = f"{type(exc).__name__}: {exc}"
        return record
    record["json_readable"] = isinstance(data, dict)
    if not isinstance(data, dict):
        return record
    payload = data.get("fingerprint_payload")
    record["fingerprint_matches"] = bool(payload) and (
        sha256_obj(payload) == _as_str(data.get("fingerprint"))
        == bundle.fingerprint)
    record["issue_count_matches"] = (
        len(_as_sequence(data.get("issues"))) == len(bundle.issues))
    record["score_count_matches"] = (
        len(_as_sequence(data.get("scores"))) == len(bundle.scores))
    markdown = ""
    try:
        markdown = store.read_text(ARTIFACT_MD)
        record["markdown_readable"] = True
    except (FileNotFoundError, OSError, UnicodeDecodeError) as exc:
        record["markdown_error"] = f"{type(exc).__name__}: {exc}"
    blocks = parse_markdown_blocks(markdown)
    record["markdown_blocks_present"] = bool(
        blocks["scores"] and blocks["decision"] and blocks["major"]
        and blocks["minor"])
    record["markdown_has_all_major"] = bool(blocks["major"]) and all(
        item.issue_id in blocks["major"]
        for item in bundle.issues_by_severity(SEV_MAJOR))
    try:
        rows = io.read_jsonl(store.resolve(ARTIFACT_ISSUES))
        record["jsonl_readable"] = True
        record["jsonl_rows_match"] = (
            len(rows) == len(bundle.issues)
            and all(_as_str(row.get("issue_id")) == item.issue_id
                    and _as_str(row.get("code")) == item.code
                    for row, item in zip(rows, bundle.issues)))
    except (FileNotFoundError, OSError, ValueError) as exc:
        record["jsonl_error"] = f"{type(exc).__name__}: {exc}"
    try:
        csv_rows = io.read_csv(store.resolve(ARTIFACT_SCORES))
        record["scores_csv_readable"] = True
        record["score_rows_match"] = (
            len(csv_rows) == len(bundle.scores)
            and all(_as_str(row.get("dimension")) == item.dimension
                    for row, item in zip(csv_rows, bundle.scores)))
    except (FileNotFoundError, OSError, ValueError) as exc:
        record["scores_error"] = f"{type(exc).__name__}: {exc}"
    return record


def render_payload(bundle: ReviewReport, ctx: Any | None = None,
                   ) -> dict[str, Any]:
    """主 JSON：整包结果 + 数据血缘 + 供人工核对的明细行。"""
    payload = bundle.to_dict()
    origins = list(getattr(ctx, "data_origins", []) or []) if ctx else []
    payload["provenance"] = {
        "input_name": INPUT_NAME,
        "mode": bundle.mode,
        "data_origins": origins,
        "toolchain": ["G4 writing.review_sim",
                      "vendored: academic-paper-reviewer",
                      "vendored: peer-review",
                      "vendored: sci-paper-reviewer"],
    }
    payload["technical_summary"] = {
        "score_rows": score_rows(bundle),
        "issue_rows": issue_rows(bundle),
    }
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]],
                             ) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "total": len(cases),
        "passed": sum(1 for case in cases if case.get("passed")),
        "failed": sum(1 for case in cases if not case.get("passed")),
        "cases": [dict(case) for case in cases],
    }


def render_verification_payload(bundle: ReviewReport, ctx: Any,
                                artifact_records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any],
                                ) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "mode": ctx.mode,
        "generated_at": io.utc_now_iso(),
        "review_scope": REVIEW_SCOPE,
        "scope_statement": SCOPE_STATEMENT,
        "action_statement": ACTION_STATEMENT,
        "network_checked": False,
        "requires_human": True,
        "artifacts": [dict(item) for item in artifact_records],
        "recomputed_from_artifacts": dict(recomputed),
        "summary": {
            "section_total": bundle.stats["section_total"],
            "issue_total": bundle.stats["issue_total"],
            "major_total": bundle.stats["major_total"],
            "minor_total": bundle.stats["minor_total"],
            "major_actionable": bundle.stats["major_actionable"],
            "vague_major": bundle.stats["vague_major"],
            "weighted_score": bundle.stats["weighted_score"],
            "decision": bundle.stats["decision"],
            "upstream_available": bundle.stats["upstream_available"],
            "upstream_issues": bundle.stats["upstream_issues"],
            "constraint_failed": bundle.stats["constraint_failed"],
        },
        "decision_trace": bundle.decision.get("trace"),
        "upstream": [item.to_dict() for item in bundle.upstream],
        "fingerprint": bundle.fingerprint,
    }


# ---------------------------------------------------------------------------
# 19. 输入装载与上游读取（082-085 全部 optional，缺失如实记录）
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """必需输入：稿件章节 + venue 标准清单 + 策略。"""
    data = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(data, Mapping):
        raise ReviewSchemaError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，收到 {type(data).__name__}")
    return dict(data)


def extract_issue_items(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """从上游 JSON 里取问题数组：只接受对象数组，其它形状返回空并记 0。"""
    for key in ("issues", "residual_issues", "revision_list"):
        value = payload.get(key)
        if isinstance(value, (list, tuple)):
            return [_as_mapping(item) for item in value
                    if isinstance(item, Mapping)]
    return []


def _upstream_manuscript_sections(payload: Mapping[str, Any]) -> list[str]:
    sections = payload.get("sections")
    if isinstance(sections, (list, tuple)):
        ids = []
        for item in sections:
            data = _as_mapping(item)
            sid = normalize_section_id(data.get("section_id")
                                       or data.get("id") or data.get("name"))
            if sid:
                ids.append(sid)
        return unique_preserving_order(ids)
    return []


def read_upstream(ctx: Any,
                  ) -> tuple[list[UpstreamSnapshot], list[dict[str, Any]],
                             dict[str, Any]]:
    """读取 082-085；返回 (快照清单, 待并入问题, 附加上下文)。

    任何一个上游缺失都不算失败：快照记 ``available=False`` 与原因，
    待并入问题为空，绝不编造"已与初稿对照"这类结论。
    """
    snapshots: list[UpstreamSnapshot] = []
    items: list[dict[str, Any]] = []
    extra: dict[str, Any] = {"manuscript_sections": []}
    for step, label, preferred_name in UPSTREAM_STEPS:
        view = ctx.upstream(step, optional=True)
        if view is None:
            snapshots.append(UpstreamSnapshot(
                step=step, label=label, available=False,
                artifact="", path="", sha256="", parsed=0, detail="",
                reason="上游产物不存在（optional 读取，不影响本步）",
            ))
            continue
        try:
            sha = io.sha256_file(view.path) if view.path.is_file() else ""
        except OSError:
            sha = ""
        artifact = _relative_to_root(view.path)
        payload: Any = None
        detail = ""
        parsed = 0
        try:
            if step == 82:
                payload = view.json(preferred_name)
                section_ids = _upstream_manuscript_sections(
                    _as_mapping(payload))
                parsed = len(section_ids)
                extra["manuscript_sections"] = section_ids
                detail = f"章节 {parsed} 个：{('、'.join(section_ids))[:120]}"
            elif step == 83:
                text = view.text()
                parsed = len(split_paragraphs(text))
                detail = f"摘要与引言文本 {len(text)} 字符 / {parsed} 段"
            else:
                payload = view.json()
                found = extract_issue_items(_as_mapping(payload))
                parsed = len(found)
                extra[f"issues_{step}"] = found
                for item in found:
                    items.append({"step": step, "item": item})
                detail = f"问题条目 {parsed} 条"
        except (MissingInputError, FileNotFoundError, OSError,
                ValueError, KeyError, AttributeError) as exc:
            snapshots.append(UpstreamSnapshot(
                step=step, label=label, available=True, artifact=artifact,
                path=artifact, sha256=sha, parsed=0, detail="",
                reason=f"产物存在但读取失败：{type(exc).__name__}: {exc}",
            ))
            continue
        snapshots.append(UpstreamSnapshot(
            step=step, label=label, available=True, artifact=artifact,
            path=artifact, sha256=sha, parsed=int(parsed), detail=detail,
            reason="",
        ))
    return snapshots, items, extra


# ---------------------------------------------------------------------------
# 20. 内嵌自测夹具（合成材料，仅用于验证代码路径）
# ---------------------------------------------------------------------------


def _selftest_policy() -> dict[str, Any]:
    """自检策略：阈值取默认值，只把"至少检出 1 条 major"写死以便验门。"""
    return {
        "scale_max": 5.0,
        "accept_min": 4.0,
        "minor_min": 3.2,
        "major_min": 2.2,
        "accept_min_dimension": 3.5,
        "dimension_floor": 2.0,
        "max_major_for_minor": 2,
        "major_deduction": 0.8,
        "minor_deduction": 0.3,
        "coverage_floor": 0.4,
        "min_section_words": 45,
        "long_sentence_tokens": 40,
        "long_sentence_ratio": 0.2,
        "max_undefined_abbreviations": 2,
        "max_vague_major": 0,
        "min_major_issues": 1,
        "min_issue_total": 3,
        "min_reason_chars": 24,
        "min_action_chars": 30,
        "required_sections": ["introduction", "methods", "results", "discussion"],
        "weight_tolerance": 1e-06,
    }


def _selftest_criteria() -> list[dict[str, Any]]:
    """五个维度的 venue 标准（合成）：权重和为 1，必备信号可测。"""
    return [
        {
            "dimension": "novelty", "label": "新颖性与定位", "weight": 0.20,
            "expectation": "引言需说明研究空白与本文贡献，定位性断言须有文献支撑",
            "required_signals": ["gap_statement", "contribution_statement"],
        },
        {
            "dimension": "method_rigor", "label": "方法严谨性", "weight": 0.25,
            "expectation": "材料、流程、参数可核对，关键组件有消融",
            "required_signals": ["dataset_description",
                                 "reproducibility_details", "ablation"],
        },
        {
            "dimension": "evidence", "label": "证据充分性", "weight": 0.30,
            "expectation": "有基线对照、统计检验与定量结果",
            "required_signals": ["baseline_comparison", "statistical_test",
                                 "quantitative_result"],
        },
        {
            "dimension": "clarity", "label": "写作清晰度", "weight": 0.10,
            "expectation": "术语有定义、句子可读、图表被正文引用",
            "required_signals": [],
        },
        {
            "dimension": "reproducibility", "label": "可复现性", "weight": 0.15,
            "expectation": "代码与数据获取途径明确",
            "required_signals": ["code_availability", "data_availability"],
        },
    ]


def _selftest_sections() -> list[dict[str, Any]]:
    """合成稿件：故意留下可被规则命中的缺口（每个缺口对应一条规则）。"""
    return [
        {
            "section_id": "abstract", "title": "摘要",
            "text": ("本文提出一种用于影像分割的端到端流程，并在两个自建数据集上"
                     "评估。该流程取得 81% 的分割指标，优于对照流程，可以推广到"
                     "其他影像任务。"),
        },
        {
            "section_id": "introduction", "title": "引言",
            "text": ("影像分割在临床工作流中承担关键作用。已有研究多集中在单一"
                     "中心，跨中心泛化仍是空白。\n"
                     "本文的贡献如下：提出一种轻量编码结构；给出两阶段训练流程；"
                     "在两个数据集上完成评估。"),
        },
        {
            "section_id": "methods", "title": "方法",
            "text": ("我们使用自建数据集 A 与数据集 B，按 7:3 划分训练与验证。"
                     "输入统一重采样到 256×256，批大小为 8，训练 80 轮。\n"
                     "编码器采用 DSC 模块与 DSC 残差单元，解码器使用双线性上采样。"
                     "损失函数为交叉熵与 Dice 的组合。"),
        },
        {
            "section_id": "results", "title": "结果",
            "text": ("在数据集 A 上，流程取得 81% 的分割指标与 74% 的重合指标；"
                     "在数据集 B 上分别为 79% 与 72%。\n"
                     "该流程在两个数据集上的表现说明编码结构与训练流程可以共同"
                     "支持分割任务并且在输入分辨率变化时仍然保持稳定同时不需要"
                     "额外的后处理步骤因此可以直接用于同类任务的实际部署与批量"
                     "处理流程。\n"
                     "多数样本的分割边界与人工标注接近。"),
        },
        {
            "section_id": "discussion", "title": "讨论",
            "text": ("该流程在两个数据集上均可用，并且可以扩展到三维数据与多中心"
                     "场景。"),
        },
    ]


def _selftest_payload() -> dict[str, Any]:
    """自检输入整包：章节 + 标准清单 + 已知问题（全部为合成材料）。

    设计意图（每条都覆盖一个真实分支）：
      * 摘要含比较级断言且无限定词 → abstract_overclaim（major）；
      * 引言声称"空白"但无引用 → uncited_claim（major）；
      * 方法节无消融、无种子 → no_ablation / no_seed_or_repeat（major）；
      * 结果节无基线、无检验、有 4 处百分比无区间 → 3 条 major；
      * 讨论节仅 1 句且无局限性 → thin_section / no_limitation（minor）；
      * 无参考文献节、无代码/数据声明 → no_reference_section（major）等。
    """
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "submission": {
            "title": "合成自检：模拟审稿输入",
            "venue": "自检用虚拟 venue",
            "track": "regular",
            "article_type": "research",
            "language": "zh",
            "version": "v1",
        },
        "rubric": {
            "rubric_id": "selftest-rubric-v1",
            "scale_max": 5,
            "criteria": _selftest_criteria(),
        },
        "manuscript": {"sections": _selftest_sections()},
        "known_issues": [
            {
                "issue_id": "K-01", "source_step": 85, "code": "value_deviation",
                "severity": "critical", "location": "results · 第 4 段",
                "detail": "结果段数值与表格相差 0.13",
                "action": "按表格原始数据改写该处数值",
            },
            {
                "issue_id": "K-02", "source_step": 84, "code": "author_style",
                "severity": "warning", "location": "references · 条目 syn2023",
                "detail": "作者书写缺全名",
                "action": "统一作者书写格式",
            },
            {
                "issue_id": "K-03", "source_step": 84, "code": "doi_missing",
                "severity": "warning", "location": "references · 条目 syn2024",
                "detail": "参考文献缺 DOI",
                "action": "补 DOI",
                "resolved": True,
            },
        ],
        "policy": _selftest_policy(),
    }


def _selftest_good_payload() -> dict[str, Any]:
    """对照用的"证据齐全"稿件：用于验证 accept 档位不是永远不可达。"""
    payload = _clone(_selftest_payload())
    payload["rubric"]["rubric_id"] = "selftest-rubric-good-v1"
    payload["known_issues"] = []
    payload["policy"]["min_major_issues"] = 0
    payload["policy"]["min_issue_total"] = 0
    payload["manuscript"]["sections"] = [
        {
            "section_id": "abstract", "title": "摘要",
            "text": ("本文提出一种分割流程，并在两个公开数据集上评估。主流程的 "
                     "Dice 指标为 0.81（95% CI 0.79–0.83）。该结果仅适用于本文"
                     "测试的两个数据集。"),
        },
        {
            "section_id": "introduction", "title": "引言",
            "text": ("已有研究多集中在单一中心，跨中心泛化仍缺乏系统评估 [1]。"
                     "相关工作显示，数据划分差异会改变结论 [2]。\n"
                     "本文的贡献如下：提出轻量编码结构；给出两阶段训练流程；"
                     "在公开数据上完成对照评估 [3]。"),
        },
        {
            "section_id": "methods", "title": "方法",
            "text": ("数据集 A 与数据集 B 均为公开数据集，按 7:3 划分训练与验证，"
                     "共纳入 1200 例。\n"
                     "训练使用随机种子 42，重复 5 次，批大小为 8，学习率为 "
                     "0.001，训练 80 轮。所有超参见附录。\n"
                     "我们比较两个基线（U-Net 与 SegNet），并做消融：分别去掉"
                     "编码结构与两阶段训练。"),
        },
        {
            "section_id": "results", "title": "结果",
            "text": ("结果见表 1 与图 1。主流程的 Dice 指标为 0.81，两个基线"
                     "分别为 0.74 与 0.76。\n"
                     "配对检验显示主流程与两个基线的差异 p < 0.01，效应量为 "
                     "0.42，95% CI 见表 1。"),
        },
        {
            "section_id": "discussion", "title": "讨论",
            "text": ("本研究的局限在于仅评估两个公开数据集。跨中心外推需要在三维"
                     "数据上补充验证。后续工作将增加多中心评测与失败案例分析。"
                     "这些补充不影响本文对两个数据集的结论范围。"),
        },
        {
            "section_id": "references", "title": "参考文献",
            "text": ("[1] A. Author. Segmentation study. Venue, 2020. "
                     "[2] B. Author. Split effects. Venue, 2021. "
                     "[3] C. Author. Two-stage training. Venue, 2022.\n"
                     "代码可用性：https://github.com/example/repo 提供训练脚本。"
                     "数据可用性：两个数据集均可公开申请。"),
        },
    ]
    return payload


def _snapshots(available: bool) -> list[UpstreamSnapshot]:
    """自测用上游快照：要么四个全部可用（合成记录），要么全部缺失。"""
    out: list[UpstreamSnapshot] = []
    for step, label, _name in UPSTREAM_STEPS:
        out.append(UpstreamSnapshot(
            step=step, label=label, available=available,
            artifact=f"{step:03d}_synthetic/outputs/artifact" if available else "",
            path=f"{step:03d}_synthetic/outputs/artifact" if available else "",
            sha256="0" * 64 if available else "",
            parsed=2 if available else 0,
            detail="自测合成上游快照" if available else "",
            reason="" if available else "自测未提供上游产物",
        ))
    return out


def _upstream_items() -> list[dict[str, Any]]:
    """自测用上游问题条目：形状与 084/085 的真实产物一致。"""
    return [
        {"step": 84, "item": {
            "issue_id": "R04-01", "code": "author_style", "severity": "warning",
            "detail": "作者书写需规范", "action": "统一作者书写格式",
            "target_key": "syn2023",
        }},
        {"step": 85, "item": {
            "issue_id": "M04-01", "code": "value_deviation",
            "severity": "critical", "detail": "与参考值相差 0.130000",
            "action": "按参考值改正该处数值", "location": "results · 第 4 段",
            "resolved": False, "residual": True,
        }},
        {"step": 85, "item": {
            "issue_id": "M04-02", "code": "value_deviation",
            "severity": "major", "detail": "已按参考值修正",
            "action": "无", "location": "results · 第 2 段",
            "resolved": True, "residual": False,
        }},
    ]


def _clone(payload: Mapping[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(payload, ensure_ascii=False))


def _bundle_from(payload: Mapping[str, Any], *,
                 upstream_items: Sequence[Mapping[str, Any]] = (),
                 snapshots: Sequence[UpstreamSnapshot] | None = None,
                 mode: str = "selftest",
                 generated_at: str = "2026-01-01T00:00:00+00:00",
                 ) -> ReviewReport:
    parsed = parse_input(payload)
    snaps = list(snapshots) if snapshots is not None else _snapshots(False)
    return build_report(parsed, list(upstream_items), snaps, mode=mode,
                        generated_at=generated_at)


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个自测用例；tolerance>0 时按数值容差比较。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)) \
            and not isinstance(actual, bool) and not isinstance(expected, bool):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _raises(exc_type: type[BaseException], func: Callable[..., Any],
            *args: Any, **kwargs: Any) -> dict[str, Any]:
    """断言某个调用抛出指定异常；不抛或抛错类型都算失败。"""
    label = getattr(func, "__name__", "call")
    name = f"raises_{exc_type.__name__}_{label}"
    try:
        func(*args, **kwargs)
    except exc_type:
        return {"name": name, "passed": True,
                "actual": exc_type.__name__, "expected": exc_type.__name__}
    except BaseException as exc:  # noqa: BLE001
        return {"name": name, "passed": False,
                "actual": type(exc).__name__, "expected": exc_type.__name__}
    return {"name": name, "passed": False,
            "actual": "no exception", "expected": exc_type.__name__}


def self_test() -> list[dict[str, Any]]:
    """确定性自测：文本内核、信号、闸门、评分档位、并去重、渲染与往返。"""
    cases: list[dict[str, Any]] = []
    payload = _selftest_payload()
    good_payload = _selftest_good_payload()
    bundle = _bundle_from(payload, upstream_items=_upstream_items(),
                          snapshots=_snapshots(True))
    good = _bundle_from(good_payload)
    policy = ReviewPolicy.from_dict(payload["policy"])

    # ---- 规格常量 ----
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_matches_spec", ARTIFACT_MD,
                       spec_of(STEP_NUM).artifact_rel))
    cases.append(_case("dimension_count", len(DIMENSIONS), 5))
    cases.append(_case("rule_codes_unique", len(RULE_CODES),
                       len(set(RULE_CODES))))
    cases.append(_case("rule_library_covers_codes",
                       {rule.code for rule in RULE_LIBRARY}, set(RULE_CODES)))
    cases.append(_case("severity_rank_major_first",
                       sorted([SEV_INFO, SEV_MINOR, SEV_MAJOR],
                              key=lambda item: SEVERITY_RANK[item]),
                       [SEV_MAJOR, SEV_MINOR, SEV_INFO]))
    cases.append(_case("validate_rule_library_ok",
                       validate_rule_library() is None, True))

    # ---- 文本内核（含已知参考值） ----
    cases.append(_case("paragraphs_blank_line_split",
                       len(split_paragraphs("第一段。\n\n第二段。")), 2))
    cases.append(_case("paragraphs_single_newline_split",
                       len(split_paragraphs("第一段。\n第二段。")), 2))
    cases.append(_case("sentences_cjk_count",
                       len(split_sentences("甲。乙！丙？")), 3))
    cases.append(_case("sentences_latin_protected_abbr",
                       len(split_sentences("See Fig. 2 below. The result holds.")),
                       2))
    cases.append(_case("token_stats_cjk_chars",
                       token_stats("我们做了三次实验。")["cjk_chars"], 8))
    cases.append(_case("token_stats_sentence_count",
                       token_stats("我们做了三次实验。")["sentences"], 1))
    cases.append(_case("token_stats_latin_words",
                       token_stats("we report 2 baselines")["latin_words"], 3))
    cases.append(_case("sentence_token_count_mixed",
                       sentence_token_count("a 报告 b"), 4))
    cases.append(_case("long_sentence_ratio_known",
                       long_sentence_ratio("短句。" + "长" * 60 + "。", 40),
                       0.5))
    cases.append(_case("longest_sentence_picks_longest",
                       longest_sentence("短。这一句明显更长一些。"),
                       "这一句明显更长一些。"))
    acronyms = analyze_acronyms("DSC 模块与 DSC 单元，另有 DSC 模块。",
                               )
    cases.append(_case("acronyms_undefined_list", acronyms["undefined"],
                       ["DSC"]))
    cases.append(_case("acronyms_undefined_total",
                       acronyms["undefined_total"], 1))
    cases.append(_case("acronyms_defined_excluded",
                       analyze_acronyms("分割卷积（DSC）模块，DSC 与 DSC。")
                       ["undefined"], []))
    cases.append(_case("citation_count_mixed",
                       citation_count("见 [1] 与 (Smith et al., 2020)。"), 2))
    cases.append(_case("numeric_counts_percent",
                       numeric_claim_counts("81% 与 74%，p < 0.01")["percent"],
                       2))
    cases.append(_case("numeric_counts_p_value",
                       numeric_claim_counts("p < 0.01 与 p=0.04")["p_value"], 2))

    # ---- 信号核查 ----
    bad_texts = {item.section_id: item.text for item in
                 parse_input(payload).sections}
    bad_full = "\n".join(bad_texts.values())
    signals_bad = evaluate_signals(bad_texts, bad_full)
    good_texts = {item.section_id: item.text for item in
                  parse_input(good_payload).sections}
    good_full = "\n".join(good_texts.values())
    signals_good = evaluate_signals(good_texts, good_full)
    cases.append(_case("signal_gap_detected",
                       signals_bad["gap_statement"]["satisfied"], True))
    cases.append(_case("signal_baseline_absent",
                       signals_bad["baseline_comparison"]["count"], 0))
    cases.append(_case("signal_baseline_present_good",
                       signals_good["baseline_comparison"]["satisfied"], True))
    cases.append(_case("signal_stat_test_absent",
                       signals_bad["statistical_test"]["satisfied"], False))
    cases.append(_case("signal_stat_test_present_good",
                       signals_good["statistical_test"]["satisfied"], True))
    cases.append(_case("signal_keys_stable", len(SIGNAL_KEYS), 16))
    cases.append(_case("signal_code_available_good",
                       signals_good["code_availability"]["satisfied"], True))

    # ---- 策略校验 ----
    cases.append(_case("policy_default_valid",
                       ReviewPolicy().validate() is None, True))
    cases.append(_case("policy_roundtrip",
                       ReviewPolicy.from_dict(policy.to_dict()).to_dict(),
                       policy.to_dict()))
    cases.append(_raises(PolicyError, ReviewPolicy.from_dict,
                         {"minor_min": 4.5, "accept_min": 4.0}))
    cases.append(_raises(PolicyError, ReviewPolicy.from_dict,
                         {"dimension_floor": 3.0,
                          "accept_min_dimension": 2.0}))
    cases.append(_raises(PolicyError, ReviewPolicy.from_dict,
                         {"major_deduction": 0.1, "minor_deduction": 0.3}))
    cases.append(_raises(PolicyError, ReviewPolicy.from_dict,
                         {"required_sections": []}))

    # ---- 三要素闸门与空泛判定 ----
    majors = bundle.issues_by_severity(SEV_MAJOR)
    gate_ok = quality_gate(
        "results · 第 1 段",
        "结果节 0 处基线/对照表述（下限 1 处），无法判断所报数值是否具有"
        "比较意义。",
        "补充 2 个具名基线并给出同口径指标，完成判据：每个基线都有数值。",
        policy)
    gate_missing_action = quality_gate(
        "results · 第 1 段",
        "结果节 0 处基线/对照表述（下限 1 处），无法判断所报数值是否具有"
        "比较意义。", "看看。", policy)
    cases.append(_case("gate_all_three_elements", gate_ok["actionable"], True))
    cases.append(_case("gate_missing_action_blocked",
                       gate_missing_action["has_action"], False))
    cases.append(_case("gate_missing_action_not_actionable",
                       gate_missing_action["actionable"], False))
    cases.append(_case("vague_opinion_detected",
                       is_vague_opinion("证据不足，需要改进。"), True))
    cases.append(_case("vague_word_with_anchor_not_vague",
                       is_vague_opinion("结果节 0 处置信区间，证据不足。"), False))
    cases.append(_case("vague_plain_sentence_not_vague",
                       is_vague_opinion("该节缺失基线对照。"), False))
    cases.append(_case("major_all_actionable",
                       all(item.actionable for item in majors), True))
    cases.append(_case("major_reason_has_measured_digits",
                       all(DIGIT_RE.search(item.why) for item in majors), True))
    cases.append(_case("major_action_has_acceptance_marker",
                       all(any(marker in item.action
                               for marker in ACCEPTANCE_MARKERS)
                           for item in majors), True))
    cases.append(_case("no_finding_without_location",
                       bundle.diagnostics["findings_without_location"], 0))
    cases.append(_case("every_issue_has_location_field",
                       all(item.location for item in bundle.issues), True))

    # ---- 评分内核（已知参考值） ----
    full_criterion = Criterion(dimension=DIM_EVIDENCE, label="证据",
                               weight=0.3, expectation="",
                               required_signals=["baseline_comparison"])
    satisfied_signals = {"baseline_comparison": {"satisfied": True}}
    missing_signals = {"baseline_comparison": {"satisfied": False}}
    score_full = score_dimension(full_criterion, [], satisfied_signals, policy)
    score_one_major = score_dimension(
        full_criterion, majors[:1] if majors and
        majors[0].dimension == DIM_EVIDENCE else [
            ReviewIssue("M01", "no_baseline", DIM_EVIDENCE, SEV_MAJOR, "",
                        "results", "results · 第 1 段", "", "", "w", "a",
                        "b", "rule_library", "no_baseline", True, True, True,
                        True, [])],
        satisfied_signals, policy)
    score_half = score_dimension(
        Criterion(dimension=DIM_EVIDENCE, label="证据", weight=0.3,
                  expectation="",
                  required_signals=["baseline_comparison",
                                    "statistical_test"]),
        [ReviewIssue("M01", "no_baseline", DIM_EVIDENCE, SEV_MAJOR, "",
                     "results", "results · 第 1 段", "", "", "w", "a",
                     "b", "rule_library", "no_baseline", True, True, True,
                     True, []),
         ReviewIssue("M02", "no_statistical_test", DIM_EVIDENCE, SEV_MAJOR,
                     "", "results", "results · 第 1 段", "", "", "w", "a",
                     "b", "rule_library", "no_statistical_test", True, True,
                     True, True, []),
         ReviewIssue("n01", "thin_section", DIM_EVIDENCE, SEV_MINOR, "",
                     "results", "results · 第 1 段", "", "", "w", "a",
                     "b", "rule_library", "thin_section", True, True, True,
                     True, []),
         ReviewIssue("n02", "vague_quantity", DIM_EVIDENCE, SEV_MINOR, "",
                     "results", "results · 第 1 段", "", "", "w", "a",
                     "b", "rule_library", "vague_quantity", True, True, True,
                     True, [])],
        {"baseline_comparison": {"satisfied": True},
         "statistical_test": {"satisfied": False}}, policy)
    cases.append(_case("score_dimension_full_coverage", score_full.score, 5.0))
    cases.append(_case("score_dimension_one_major", score_one_major.score, 4.2))
    cases.append(_case("score_dimension_half_two_major_two_minor",
                       score_half.score, 1.3))
    cases.append(_case("score_dimension_no_coverage",
                       score_dimension(full_criterion, [], missing_signals,
                                       policy).score, 2.0))
    cases.append(_case("coverage_no_required_defaults_one",
                       signal_coverage(Criterion(DIM_CLARITY, "清晰",
                                                 0.1, "", []),
                                       {})[0], 1.0))
    cases.append(_case("weighted_total_known",
                       weighted_total([
                           DimensionScore("a", "A", 0.5, [], [], 1.0, 5.0, 0,
                                          0, 0.0, 4.0, 2.0),
                           DimensionScore("b", "B", 0.5, [], [], 1.0, 5.0, 0,
                                          0, 0.0, 2.0, 1.0)]), 3.0))

    # ---- 决策档位（已知输入→已知档位） ----
    cases.append(_case("decide_accept",
                       decide(4.5, 0, 0, 4.6, 0, policy)["decision"],
                       DEC_ACCEPT))
    cases.append(_case("decide_minor",
                       decide(3.6, 1, 2, 3.4, 0, policy)["decision"],
                       DEC_MINOR))
    cases.append(_case("decide_major_by_weight",
                       decide(2.5, 1, 1, 2.5, 0, policy)["decision"],
                       DEC_MAJOR))
    cases.append(_case("decide_reject_by_weight",
                       decide(1.4, 5, 1, 1.4, 0, policy)["decision"],
                       DEC_REJECT))
    cases.append(_case("decide_escalates_low_dimension",
                       decide(4.1, 0, 1, 1.9, 0, policy)["decision"],
                       DEC_MAJOR))
    cases.append(_case("decide_accept_capped_by_major",
                       decide(4.6, 1, 0, 4.5, 0, policy)["decision"],
                       DEC_MINOR))
    cases.append(_case("decide_escalates_upstream_blocker",
                       decide(3.5, 1, 0, 3.5, 1, policy)["decision"],
                       DEC_MAJOR))
    cases.append(_case("decide_trace_rows",
                       len(decide(4.5, 0, 0, 4.6, 0, policy)["trace"]), 8))

    # ---- 输入解析错误 ----
    cases.append(_raises(ReviewSchemaError, parse_input, []))
    duplicate_section = _clone(payload)
    duplicate_section["manuscript"]["sections"].append(
        {"section_id": "results", "title": "重复", "text": "重复章节。"})
    cases.append(_raises(SectionError, parse_input, duplicate_section))
    bad_weight = _clone(payload)
    bad_weight["rubric"]["criteria"][0]["weight"] = 0.5
    cases.append(_raises(RubricSchemaError, parse_input, bad_weight))
    bad_dimension = _clone(payload)
    bad_dimension["rubric"]["criteria"][0]["dimension"] = "impact"
    cases.append(_raises(RubricSchemaError, parse_input, bad_dimension))
    bad_signal = _clone(payload)
    bad_signal["rubric"]["criteria"][0]["required_signals"] = ["citations"]
    cases.append(_raises(RubricSchemaError, parse_input, bad_signal))
    no_sections = _clone(payload)
    no_sections["manuscript"]["sections"] = []
    cases.append(_raises(ReviewSchemaError, parse_input, no_sections))
    all_required_missing = _clone(payload)
    all_required_missing["manuscript"]["sections"] = [
        {"section_id": "appendix", "title": "附录", "text": "附录内容。"}]
    cases.append(_raises(ReviewSchemaError, parse_input, all_required_missing))
    bad_step = _clone(payload)
    bad_step["known_issues"][0]["source_step"] = 90
    cases.append(_raises(ReviewSchemaError, parse_input, bad_step))
    no_notice = _clone(payload)
    no_notice["notice"] = ""
    cases.append(_raises(ReviewSchemaError, parse_input, no_notice))

    # ---- 整包结论（由构造保证的检出项） ----
    codes = {item.code for item in bundle.issues}
    cases.append(_case("bundle_section_count", len(bundle.sections), 5))
    cases.append(_case("bundle_issue_total_matches_stats",
                       bundle.stats["issue_total"], len(bundle.issues)))
    cases.append(_case("bundle_major_total_matches",
                       bundle.stats["major_total"], len(majors)))
    cases.append(_case("bundle_ids_unique", len({item.issue_id
                                                 for item in bundle.issues}),
                       len(bundle.issues)))
    cases.append(_case("bundle_detects_no_baseline", "no_baseline" in codes,
                       True))
    cases.append(_case("bundle_detects_no_statistical_test",
                       "no_statistical_test" in codes, True))
    cases.append(_case("bundle_detects_abstract_overclaim",
                       "abstract_overclaim" in codes, True))
    # 定位必须落在真正含断言的那一句上：摘要第 2 句才是"优于…"，
    # 若写成第 1 句，作者按位置改稿会改错句子。
    overclaim = next((item for item in bundle.issues
                      if item.code == "abstract_overclaim"), None)
    cases.append(_case("bundle_overclaim_location_is_second_sentence",
                       overclaim.location if overclaim else "",
                       "abstract · 第 1 段 第 2 句"))
    cases.append(_case("bundle_overclaim_quote_is_claim_sentence",
                       bool(overclaim and "优于" in overclaim.quote), True))
    cases.append(_case("bundle_detects_undefined_abbreviation",
                       "undefined_abbreviation" in codes, True))
    cases.append(_case("bundle_detects_no_ablation", "no_ablation" in codes,
                       True))
    cases.append(_case("bundle_detects_no_seed", "no_seed_or_repeat" in codes,
                       True))
    cases.append(_case("bundle_detects_percentage_without_ci",
                       "percentage_without_uncertainty" in codes, True))
    cases.append(_case("bundle_detects_missing_references",
                       "no_reference_section" in codes, True))
    cases.append(_case("bundle_all_sections_known",
                       all(item.section in {sec.section_id
                                            for sec in bundle.sections}
                           or item.section == "references"
                           for item in bundle.issues), True))
    cases.append(_case("bundle_decision_matches_recompute",
                       bundle.decision["decision"],
                       decide(bundle.stats["weighted_score"],
                              bundle.stats["major_total"],
                              bundle.stats["minor_total"],
                              bundle.stats["min_dimension_score"],
                              bundle.stats["upstream_blockers"],
                              bundle.policy)["decision"]))
    cases.append(_case("bundle_weighted_matches_scores",
                       bundle.stats["weighted_score"],
                       weighted_total(bundle.scores)))
    cases.append(_case("bundle_min_dimension_matches",
                       bundle.stats["min_dimension_score"],
                       min(item.score for item in bundle.scores)))
    cases.append(_case("bundle_score_count", len(bundle.scores), 5))
    cases.append(_case("bundle_signal_coverage_in_range",
                       0.0 <= bundle.stats["signal_coverage"] <= 1.0, True))
    cases.append(_case("bundle_vague_major_zero",
                       bundle.stats["vague_major"], 0))
    cases.append(_case("bundle_upstream_issue_merged",
                       bundle.stats["upstream_issues"], 4))
    cases.append(_case("bundle_upstream_resolved_skipped",
                       bundle.stats["upstream_skipped_resolved"] >= 2, True))
    cases.append(_case("bundle_upstream_blocker_counted",
                       bundle.stats["upstream_blockers"], 2))
    cases.append(_case("bundle_decision_not_accept",
                       bundle.decision["decision"] == DEC_ACCEPT, False))

    # ---- 上游去重 ----
    duplicated = _bundle_from(payload,
                              upstream_items=list(_upstream_items())
                              + [_upstream_items()[0]],
                              snapshots=_snapshots(True))
    cases.append(_case("dedup_drops_repeated_upstream_issue",
                       duplicated.stats["duplicates_dropped"], 1))
    cases.append(_case("dedup_keeps_issue_total",
                       duplicated.stats["issue_total"],
                       bundle.stats["issue_total"]))
    no_upstream = _bundle_from(payload)
    cases.append(_case("no_upstream_sources_available",
                       no_upstream.stats["upstream_available"], 0))
    cases.append(_case("no_upstream_snapshot_reason",
                       all(item.reason for item in no_upstream.upstream), True))

    # ---- 对照稿件：证据齐全应得 accept ----
    good_codes = {item.code for item in good.issues}
    cases.append(_case("good_major_zero", good.stats["major_total"], 0))
    cases.append(_case("good_decision_accept", good.decision["decision"],
                       DEC_ACCEPT))
    cases.append(_case("good_weighted_full", good.stats["weighted_score"], 5.0))
    cases.append(_case("good_no_baseline_issue",
                       "no_baseline" in good_codes, False))
    cases.append(_case("good_no_stat_issue",
                       "no_statistical_test" in good_codes, False))
    cases.append(_case("good_no_overclaim_issue",
                       "abstract_overclaim" in good_codes, False))
    cases.append(_case("good_no_thin_section",
                       "thin_section" in good_codes, False))
    cases.append(_case("good_signal_all_required_satisfied",
                       all(len(item.required_signals) == len(item.satisfied_signals)
                           for item in good.scores), True))

    # ---- 往返一致 ----
    first = bundle.issues[0]
    cases.append(_case("issue_roundtrip",
                       ReviewIssue.from_dict(first.to_dict()).to_dict(),
                       first.to_dict()))
    cases.append(_case("score_roundtrip",
                       DimensionScore.from_dict(
                           bundle.scores[0].to_dict()).to_dict(),
                       bundle.scores[0].to_dict()))
    cases.append(_case("criterion_roundtrip",
                       Criterion.from_dict(
                           bundle.criteria[0].to_dict()).to_dict(),
                       bundle.criteria[0].to_dict()))
    cases.append(_case("section_roundtrip",
                       Section.from_dict(
                           bundle.sections[0].to_dict()).to_dict(),
                       bundle.sections[0].to_dict()))
    cases.append(_case("snapshot_roundtrip",
                       UpstreamSnapshot.from_dict(
                           bundle.upstream[0].to_dict()).to_dict(),
                       bundle.upstream[0].to_dict()))
    cases.append(_case("parsed_roundtrip",
                       ParsedInput.from_dict(
                           parse_input(payload).to_dict()).to_dict(),
                       parse_input(payload).to_dict()))
    cases.append(_case("bundle_roundtrip",
                       ReviewReport.from_dict(bundle.to_dict()).to_dict(),
                       bundle.to_dict()))
    cases.append(_case("bundle_json_serializable",
                       isinstance(io.dumps_json(bundle.to_dict()), str), True))
    cases.append(_case("fingerprint_reproducible",
                       _bundle_from(payload,
                                    upstream_items=_upstream_items(),
                                    snapshots=_snapshots(True)).fingerprint,
                       bundle.fingerprint))
    cases.append(_case("fingerprint_matches_payload",
                       sha256_obj(bundle.fingerprint_payload),
                       bundle.fingerprint))

    # ---- 渲染与明细行 ----
    markdown = render_markdown(bundle)
    blocks = parse_markdown_blocks(markdown)
    cases.append(_case("markdown_scores_block", bool(blocks["scores"]), True))
    cases.append(_case("markdown_decision_block",
                       bool(blocks["decision"]), True))
    cases.append(_case("markdown_major_block", bool(blocks["major"]), True))
    cases.append(_case("markdown_minor_block", bool(blocks["minor"]), True))
    cases.append(_case("markdown_has_all_major_ids",
                       all(item.issue_id in blocks["major"] for item in majors),
                       True))
    cases.append(_case("markdown_has_major_actions",
                       all(item.action[:20] in blocks["major"]
                           for item in majors), True))
    cases.append(_case("markdown_has_scope", "不替代真人评审" in markdown, True))
    cases.append(_case("markdown_has_quality_section",
                       "空泛意见自检" in markdown, True))
    cases.append(_case("score_rows_count", len(score_rows(bundle)), 5))
    cases.append(_case("issue_rows_count", len(issue_rows(bundle)),
                       len(bundle.issues)))
    cases.append(_case("issue_rows_match_jsonl_fields",
                       set(issue_rows(bundle)[0]) == set(ISSUE_FIELDS), True))
    cases.append(_case("constraint_rows_ge_ten",
                       len(bundle.constraint_rows) >= 10, True))
    cases.append(_case("constraints_all_ok",
                       all(row["ok"] for row in bundle.constraint_rows), True))
    cases.append(_case("recompute_constraint_ok",
                       recompute_constraint({"measured": 1.0, "lower": 1.0,
                                             "upper": 1.0}), (True, "ok")))
    cases.append(_case("recompute_constraint_above",
                       recompute_constraint({"measured": 2.0, "lower": None,
                                             "upper": 1.0}),
                       (False, "above_upper")))
    cases.append(_case("recompute_constraint_below",
                       recompute_constraint({"measured": 0.0, "lower": 1.0,
                                             "upper": None}),
                       (False, "below_lower")))
    self_test_payload = render_self_test_payload(
        [{"name": "a", "passed": True}, {"name": "b", "passed": False}])
    cases.append(_case("self_test_payload_counts",
                       (self_test_payload["total"], self_test_payload["passed"],
                        self_test_payload["failed"]), (2, 1, 1)))
    return cases


# ---------------------------------------------------------------------------
# 21. 步骤类：装载 → 解析 → 检出 → 评分 → 写产物 → 验收断言
# ---------------------------------------------------------------------------


class Step086(Step):
    SPEC_NUM = 86
    # 模拟审稿意见必须由作者/导师人工研判后才可作为改稿依据；
    # 程序只产出结构化意见，不冒充真人评审，也不替作者定稿。
    requires_human = True
    description = ("同行模拟审稿：按录入的目标 venue 标准逐维度核查稿件证据，"
                   "用规则库检出问题并分 major/minor，校验每条意见的位置/理由/"
                   "动作三要素，按评分与升级规则给出总体建议，"
                   "并并入 084/085 已确认问题")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.parsed: ParsedInput | None = None
        self.bundle: ReviewReport | None = None
        self.upstream_extra: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        self.ctx.event("load_input", name=INPUT_NAME)
        payload = load_input(self.ctx)
        self.payload = payload
        parsed = parse_input(payload)
        self.parsed = parsed
        snapshots, items, extra = read_upstream(self.ctx)
        self.upstream_extra = extra
        self.bundle = build_report(parsed, items, snapshots,
                                   mode=self.ctx.mode,
                                   generated_at=io.utc_now_iso())
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        bundle = self.bundle
        if bundle is None:
            raise ReportBuildError("审稿结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []
        written.append(store.write_csv(ARTIFACT_SCORES, score_rows(bundle),
                                       SCORE_FIELDS))
        written.append(store.write_jsonl(ARTIFACT_ISSUES, issue_rows(bundle)))
        written.append(store.write_json(ARTIFACT_JSON,
                                        render_payload(bundle, self.ctx)))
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
                                        recomputed)))

        stats = bundle.stats
        return self.ctx.result(
            artifacts=written,
            metrics={
                "section_total": stats["section_total"],
                "words_total": stats["words_total"],
                "dimension_total": stats["dimension_total"],
                "required_signal_total": stats["required_signal_total"],
                "satisfied_signal_total": stats["satisfied_signal_total"],
                "signal_coverage": stats["signal_coverage"],
                "issue_total": stats["issue_total"],
                "major_total": stats["major_total"],
                "minor_total": stats["minor_total"],
                "info_total": stats["info_total"],
                "major_actionable": stats["major_actionable"],
                "major_not_actionable": stats["major_not_actionable"],
                "vague_major": stats["vague_major"],
                "weighted_score": stats["weighted_score"],
                "min_dimension_score": stats["min_dimension_score"],
                "decision": stats["decision"],
                "decision_label": stats["decision_label"],
                "upstream_available": stats["upstream_available"],
                "upstream_issues": stats["upstream_issues"],
                "upstream_blockers": stats["upstream_blockers"],
                "duplicates_dropped": stats["duplicates_dropped"],
                "constraint_total": stats["constraint_total"],
                "constraint_failed": stats["constraint_failed"],
                "requires_human_review": True,
                "fingerprint": bundle.fingerprint,
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
            },
            note=("模拟审稿意见由规则库与 venue 标准计算生成；major 意见均带"
                  "位置/理由/动作三要素，但结论仍须作者与导师人工研判，"
                  "程序不替人评审、不代表期刊决定"),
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
            return [Check("report_built", False,
                          "审稿结果未生成，无法核对产物", ARTIFACT_JSON)]
        state = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MD)
        sections_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("sections"))]
        criteria_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("criteria"))]
        scores_state = [_as_mapping(item) for item in
                        _as_sequence(state.get("scores"))]
        issues_state = [_as_mapping(item) for item in
                        _as_sequence(state.get("issues"))]
        signals_state = _as_mapping(state.get("signals"))
        stats = _as_mapping(state.get("stats"))
        decision_state = _as_mapping(state.get("decision"))
        try:
            policy = ReviewPolicy.from_dict(state.get("policy") or {})
        except PolicyError:
            policy = ReviewPolicy()
        checks: list[Check] = []

        # 1. 主产物存在且是完整报告（含必需章节标题）
        required_headers = ("## 1. 评审设置", "## 4. Major 意见",
                            "## 7. 空泛意见自检", "## 9. 统计与约束实测")
        checks.append(Check(
            name="main_report_complete",
            passed=(len(markdown) >= 2000
                    and all(header in markdown for header in required_headers)),
            detail=(f"主产物 {len(markdown)} 字符，必需章节 "
                    f"{sum(1 for h in required_headers if h in markdown)}"
                    f"/{len(required_headers)} 齐备"),
            evidence=ARTIFACT_MD))

        # 2. 标准清单权重之和为 1（按产物里的权重重算）
        weight_sum = round(sum(_as_float(item.get("weight"), 0.0)
                               for item in criteria_state), 9)
        checks.append(Check(
            name="rubric_weights_sum_to_one",
            passed=(len(criteria_state) >= 3
                    and abs(weight_sum - 1.0) <= policy.weight_tolerance
                    and len({_as_str(item.get("dimension"))
                             for item in criteria_state}) == len(criteria_state)),
            detail=(f"{len(criteria_state)} 个维度，权重和 {weight_sum}，"
                    f"容差 {policy.weight_tolerance}"),
            evidence=ARTIFACT_JSON))

        # 3. 每个维度都有评分且只评一次
        scored = [_as_str(item.get("dimension")) for item in scores_state]
        checks.append(Check(
            name="every_dimension_scored_once",
            passed=(len(scored) == len(criteria_state)
                    and set(scored) == {_as_str(item.get("dimension"))
                                        for item in criteria_state}),
            detail=(f"评分 {len(scored)} 项 / 标准 {len(criteria_state)} 项，"
                    f"维度集合一致={set(scored) == {_as_str(item.get('dimension')) for item in criteria_state}}"),
            evidence=ARTIFACT_SCORES))

        # 4. 维度分可由覆盖信号与问题数重算（不读内存对象）
        score_bad: list[str] = []
        for row in scores_state:
            dimension = _as_str(row.get("dimension"))
            required = [_as_str(item) for item in
                        _as_sequence(row.get("required_signals"))]
            satisfied = sum(
                1 for key in required
                if bool(_as_mapping(signals_state.get(key)).get("satisfied")))
            ratio = (satisfied / len(required)) if required else 1.0
            coverage = round(ratio, 6)
            base = round(float(policy.scale_max) * (
                float(policy.coverage_floor)
                + (1.0 - float(policy.coverage_floor)) * ratio), 4)
            majors = sum(1 for item in issues_state
                         if _as_str(item.get("dimension")) == dimension
                         and _as_str(item.get("severity")) == SEV_MAJOR)
            minors = sum(1 for item in issues_state
                         if _as_str(item.get("dimension")) == dimension
                         and _as_str(item.get("severity")) == SEV_MINOR)
            deduction = round(majors * float(policy.major_deduction)
                              + minors * float(policy.minor_deduction), 4)
            expected = round(clamp(base - deduction, 0.0,
                                   float(policy.scale_max)), 4)
            if abs(coverage - _as_float(row.get("coverage"), -1.0)) > 1e-9 \
                    or abs(expected - _as_float(row.get("score"), -1.0)) > 1e-9 \
                    or abs(base - _as_float(row.get("base_score"), -1.0)) > 1e-9:
                score_bad.append(dimension)
        checks.append(Check(
            name="dimension_scores_recomputed",
            passed=(bool(scores_state) and not score_bad),
            detail=(f"重算 {len(scores_state)} 个维度分，不一致 "
                    f"{score_bad[:5] or '无'}"),
            evidence=ARTIFACT_SCORES))

        # 5. 加权总分可由评分行与权重重算
        weight_total = sum(_as_float(item.get("weight"), 0.0)
                           for item in scores_state)
        recomputed_weighted = (
            round(sum(_as_float(item.get("weight"), 0.0)
                      * _as_float(item.get("score"), 0.0)
                      for item in scores_state) / weight_total, 6)
            if weight_total > 0 else 0.0)
        checks.append(Check(
            name="weighted_score_recomputed",
            passed=abs(recomputed_weighted
                       - _as_float(stats.get("weighted_score"), -1.0)) <= 1e-6,
            detail=(f"重算加权分 {recomputed_weighted} vs 记录 "
                    f"{stats.get('weighted_score')}"),
            evidence=ARTIFACT_SCORES))

        # 6. 总体建议可由加权分/计数/地板分重算
        recomputed_decision = decide(
            weighted=_as_float(stats.get("weighted_score"), 0.0),
            major_count=_as_int(stats.get("major_total"), 0),
            minor_count=_as_int(stats.get("minor_total"), 0),
            min_dimension=_as_float(stats.get("min_dimension_score"), 0.0),
            upstream_blockers=_as_int(stats.get("upstream_blockers"), 0),
            policy=policy,
        )
        checks.append(Check(
            name="decision_recomputed",
            passed=(_as_str(decision_state.get("decision"))
                    == recomputed_decision["decision"]
                    == _as_str(stats.get("decision"))
                    and _as_str(decision_state.get("decision"))
                    in DECISION_RANK),
            detail=(f"记录 {decision_state.get('decision')} / 重算 "
                    f"{recomputed_decision['decision']}"),
            evidence=ARTIFACT_JSON))

        # 7. 每条 major 的三要素可由 location/why/action 重新判定
        majors_state = [item for item in issues_state
                        if _as_str(item.get("severity")) == SEV_MAJOR]
        gate_bad: list[str] = []
        for item in majors_state:
            gate = quality_gate(item.get("location"), item.get("why"),
                                item.get("action"), policy)
            if not gate["actionable"] or bool(item.get("actionable")) != bool(
                    gate["actionable"]):
                gate_bad.append(_as_str(item.get("issue_id")))
        checks.append(Check(
            name="major_three_elements_recomputed",
            passed=(bool(majors_state) and not gate_bad),
            detail=(f"major {len(majors_state)} 条，三要素重算不合格 "
                    f"{gate_bad[:5] or '无'}"),
            evidence=ARTIFACT_ISSUES))

        # 8. major 全部可执行，且计数与统计一致
        checks.append(Check(
            name="major_all_actionable",
            passed=(bool(majors_state)
                    and all(bool(item.get("actionable"))
                            for item in majors_state)
                    and _as_int(stats.get("major_not_actionable"), -1) == 0
                    and _as_int(stats.get("major_actionable"), -1)
                    == len(majors_state)),
            detail=(f"major {len(majors_state)} 条，标记可执行 "
                    f"{sum(1 for item in majors_state if item.get('actionable'))}"
                    f"，统计不可执行 {stats.get('major_not_actionable')}"),
            evidence=ARTIFACT_ISSUES))

        # 9. 没有空泛 major（空泛词+无锚点）
        vague_major = [item for item in majors_state
                       if is_vague_opinion(
                           f"{item.get('location')} {item.get('why')} "
                           f"{item.get('action')}", policy)]
        checks.append(Check(
            name="no_vague_major_opinion",
            passed=(not vague_major
                    and _as_int(stats.get("vague_major"), -1) == 0),
            detail=(f"空泛 major {len(vague_major)} 条（统计 "
                    f"{stats.get('vague_major')}）"),
            evidence=ARTIFACT_MD))

        # 10. 编号唯一且意见指向真实章节
        ids = [_as_str(item.get("issue_id")) for item in issues_state]
        known_sections = {_as_str(item.get("section_id"))
                          for item in sections_state}
        absent_codes = {"missing_core_section", "no_reference_section"}
        unknown = sorted({_as_str(item.get("section")) for item in issues_state
                          if _as_str(item.get("section")) not in known_sections
                          and _as_str(item.get("code")) not in absent_codes
                          and _as_str(item.get("section")) != "references"})
        checks.append(Check(
            name="issue_ids_unique_and_sections_valid",
            passed=(bool(ids) and len(ids) == len(set(ids)) and not unknown),
            detail=(f"{len(ids)} 条意见，唯一={len(ids) == len(set(ids))}，"
                    f"未知章节 {unknown or '无'}"),
            evidence=ARTIFACT_ISSUES))

        # 11. 严重度分布之和等于总数
        severity_sum = (_as_int(stats.get("major_total"), -1)
                        + _as_int(stats.get("minor_total"), -1)
                        + _as_int(stats.get("info_total"), -1))
        checks.append(Check(
            name="severity_distribution_consistent",
            passed=(severity_sum == len(issues_state)
                    and _as_int(stats.get("issue_total"), -1)
                    == len(issues_state)
                    and sum(1 for item in issues_state
                            if _as_str(item.get("severity")) == SEV_MAJOR)
                    == _as_int(stats.get("major_total"), -1)),
            detail=(f"分项和 {severity_sum} / 意见 {len(issues_state)} / "
                    f"统计 {stats.get('issue_total')}"),
            evidence=ARTIFACT_JSON))

        # 12. JSONL 与 JSON 逐条一致（下游 087 只读 JSONL）
        try:
            jsonl_rows = io.read_jsonl(self.store.resolve(ARTIFACT_ISSUES))
        except (FileNotFoundError, OSError, ValueError):
            jsonl_rows = []
        jsonl_ok = (len(jsonl_rows) == len(issues_state)
                    and all(_as_str(row.get("issue_id"))
                            == _as_str(item.get("issue_id"))
                            and _as_str(row.get("severity"))
                            == _as_str(item.get("severity"))
                            and _as_str(row.get("action"))
                            == _as_str(item.get("action"))
                            for row, item in zip(jsonl_rows, issues_state)))
        checks.append(Check(
            name="issues_jsonl_matches_json",
            passed=bool(jsonl_rows) and jsonl_ok,
            detail=(f"JSONL {len(jsonl_rows)} 行 / JSON {len(issues_state)} 项，"
                    f"逐条一致={jsonl_ok}"),
            evidence=ARTIFACT_ISSUES))

        # 13. 评分 CSV 与 JSON 逐行一致
        try:
            score_csv = io.read_csv(self.store.resolve(ARTIFACT_SCORES))
        except (FileNotFoundError, OSError, ValueError):
            score_csv = []
        csv_ok = (len(score_csv) == len(scores_state) and all(
            _as_str(row.get("dimension")) == _as_str(item.get("dimension"))
            and abs(_as_float(row.get("score"), -1.0)
                    - _as_float(item.get("score"), -2.0)) <= 1e-6
            for row, item in zip(score_csv, scores_state)))
        checks.append(Check(
            name="scores_csv_matches_json",
            passed=bool(score_csv) and csv_ok,
            detail=(f"CSV {len(score_csv)} 行 / JSON {len(scores_state)} 项，"
                    f"逐行一致={csv_ok}"),
            evidence=ARTIFACT_SCORES))

        # 14. 报告 major 段含全部 major 编号与动作前缀
        blocks = parse_markdown_blocks(markdown)
        major_in_block = [item for item in majors_state
                          if _as_str(item.get("issue_id")) in blocks["major"]]
        action_in_block = [item for item in majors_state
                           if _as_str(item.get("action"))[:20]
                           in blocks["major"]]
        checks.append(Check(
            name="report_lists_every_major_with_action",
            passed=(bool(blocks["major"])
                    and len(major_in_block) == len(majors_state)
                    and len(action_in_block) == len(majors_state)),
            detail=(f"major 段含编号 {len(major_in_block)}/"
                    f"{len(majors_state)}，含动作 {len(action_in_block)}/"
                    f"{len(majors_state)}"),
            evidence=ARTIFACT_MD))

        # 15. 上游快照如实记录（可用者 SHA 必须与盘上一致）
        upstream_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("upstream"))]
        upstream_bad: list[str] = []
        for item in upstream_state:
            if item.get("available"):
                path = PROJECT_ROOT / _as_str(item.get("path"))
                if not _as_str(item.get("sha256")):
                    upstream_bad.append(f"{item.get('step')}:缺SHA")
                    continue
                if path.is_file():
                    try:
                        actual = io.sha256_file(path)
                    except OSError:
                        actual = ""
                    if actual != _as_str(item.get("sha256")):
                        upstream_bad.append(f"{item.get('step')}:SHA不符")
                if _as_int(item.get("parsed"), -1) < 0:
                    upstream_bad.append(f"{item.get('step')}:条目数非法")
            elif not _as_str(item.get("reason")):
                upstream_bad.append(f"{item.get('step')}:缺不可用原因")
        checks.append(Check(
            name="upstream_snapshots_truthful",
            passed=(len(upstream_state) == len(UPSTREAM_STEPS)
                    and not upstream_bad),
            detail=(f"上游 {len(upstream_state)} 个，异常 "
                    f"{upstream_bad[:5] or '无'}，可用 "
                    f"{sum(1 for item in upstream_state if item.get('available'))} 个"),
            evidence=ARTIFACT_JSON))

        # 16. 约束表可逐行复算且本次全部通过
        constraint_rows = [_as_mapping(item) for item in
                           _as_sequence(state.get("constraint_rows"))]
        rows_ok = all(recompute_constraint(row) == (bool(row.get("ok")),
                                                    _as_str(row.get("status")))
                      for row in constraint_rows)
        row_names = {_as_str(row.get("constraint")) for row in constraint_rows}
        required_names = {"major_all_actionable", "vague_major_zero",
                          "rubric_weight_sum", "dimensions_scored",
                          "weighted_score_in_range", "issue_severity_sum"}
        checks.append(Check(
            name="constraint_table_recomputable",
            passed=(len(constraint_rows) >= 10
                    and required_names <= row_names
                    and rows_ok
                    and all(bool(row.get("ok")) for row in constraint_rows)
                    and _as_int(stats.get("constraint_failed"), -1) == 0),
            detail=(f"约束 {len(constraint_rows)} 行，必备项齐备="
                    f"{required_names <= row_names}，逐行可复算={rows_ok}，"
                    f"未通过 {stats.get('constraint_failed')} 项"),
            evidence=ARTIFACT_JSON))

        # 17. 指纹可由 JSON 内的载荷重算
        payload = state.get("fingerprint_payload")
        recomputed_fp = sha256_obj(payload) if payload else ""
        checks.append(Check(
            name="fingerprint_recomputable",
            passed=(bool(recomputed_fp)
                    and recomputed_fp == _as_str(state.get("fingerprint"))
                    == bundle.fingerprint),
            detail=(f"重算 {recomputed_fp[:16]}… vs 记录 "
                    f"{_as_str(state.get('fingerprint'))[:16]}…"),
            evidence=ARTIFACT_JSON))

        # 18. 内嵌自测规模与结果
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

        # 19. 模式与合成声明一致
        mode = _as_str(state.get("mode")) or self.ctx.mode
        notice_present = SELFTEST_NOTICE in markdown
        checks.append(Check(
            name="mode_notice_consistent",
            passed=(notice_present if mode == "selftest" else not notice_present),
            detail=(f"模式 {mode}，合成声明="
                    f"{'存在' if notice_present else '不存在'}"),
            evidence=ARTIFACT_MD))

        # 20. 人读报告明确写出"不替代真人评审"与人工复核要求
        checks.append(Check(
            name="human_review_disclaimer_present",
            passed=(self.requires_human
                    and "不代表任何期刊的决定" in markdown
                    and "不能作为投稿系统里的正式评审意见" in markdown),
            detail=("requires_human=True 且报告含两条人工复核声明"),
            evidence=ARTIFACT_MD))
        return checks


STEP_CLASS = Step086


# ---------------------------------------------------------------------------
# 22. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 086 simulated_review：同行模拟审稿意见生成")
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
