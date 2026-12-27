# -*- coding: utf-8 -*-
"""步骤 083/100 · abstract_intro（写摘要与引言：问题 / 别人做到哪 / 贡献）。

规格唯一来源：项目根 ``steps_data.py`` 的 num=83 记录，本模块不另写一套规格。
    职责  : 写摘要与引言：问题/别人做到哪/贡献
    输入  : 082（可选上游，缺失如实记为不可用，不伪造）
    输出  : 摘要 + 引言
    产物  : outputs/083_abstract_intro.md
    验收  : 摘要含问题-方法-结果-结论四句；引言三段式（重要性-局限-贡献）
    关联  : researchkit G1（writing.outline）/ G2（writing.argument）

本模块把"写摘要与引言"这件事拆成**可复算的结构完整性计算**，而不是让程序
代写研究内容。程序只做四类可验证的判断，全部由输入要素算出：

    1. 摘要四要素：输入按 problem / method / result / conclusion 四个槽位给出
       陈述。程序把每个槽位切成句子（中文 。！？ / 英文句点），要求
       **每个槽位恰好一句、合计恰好四句**；任一槽位缺失、为空、或写成两句，
       都记为阻断问题（error），并在结构 JSON 中给出可核对的句序。
    2. 角色可辨识：用可配置的"写作提示词表"（role cues，可由输入覆盖）对每句
       做确定性打分，得到该句最像哪个要素；与槽位声明不一致时给出提示
       （warning，不阻断——文风差异不等于结构错误）。分数、命中词、判定结果
       全部落到句级明细 CSV，可逐行复核。
    3. 要素重复与自相矛盾：句间做"词元 Jaccard + 归一化编辑相似度"的取大值，
       超过阈值判为要素重复；再从每句中抽取"方向 + 数值 + 单位 + 指标名"的
       数量陈述，跨要素比较同一指标：方向相反判为矛盾，同向但数值区间不重叠
       判为数值不一致。两类都是阻断问题。指标名由数字前文窗口抽取并去除
       "达到/为/约"之类的连接词，避免把句式差异误判成不同指标。
    4. 引言三段式：importance（重要性）/ limitation（局限，含"别人做到哪"的
       已有工作陈述）/ contribution（贡献）三段必须齐全，段落有效长度落在
       输入给定区间；已有工作条数与贡献条数不得低于下限；每条贡献还要能与
       摘要中的方法/结果/结论词元建立可计算的联系（containment），完全无联系
       判为阻断，联系偏弱判为提示。

在此之上再算三类横向核对：

    * 关键词覆盖：输入给出 keywords，摘要正文必须覆盖到给定比例（归一化后
      子串匹配，中文不依赖分词）；
    * 与上游 082 全文初稿的数字对齐：摘要/引言里出现的数字，是否能在 082
      的 Markdown 正文中找到；找不到只提示、不阻断（082 可能尚未回填）；
    * 作者确认闸门：本步产出的是要署名的文字，程序只能把结构核到"待作者
      确认"，不能代替作者认可措辞或结论，因此 ``requires_human = True``，
      并在产物中列出由实测问题推导出的确认清单。

产物（全部由结构化结果驱动，程序不新增研究句子）：
    * ``083_abstract_intro.md``：主产物，分节给出摘要四句、关键词、引言三段、
      结构校验表、要素映射表、问题清单、约束实测表、上游与血缘、作者确认清单；
      正文用 ``<!-- ABSTRACT:BEGIN -->`` 等标记包住，便于机器复读核对；
    * ``083_structure.json``：结构化结构报告（要素、句级指标、段落、问题、
      约束实测、统计、上游对齐、指纹与指纹载荷）；
    * ``083_element_map.csv``：要素 → 句数/长度/关键词/哈希 的映射表；
    * ``083_sentence_metrics.csv``：逐句指标（角色判定、提示词得分、长度、
      关键词、数量陈述数、句子哈希）；
    * ``083_issues.csv``：问题清单（严重度 / 代码 / 对象 / 说明 / 证据）；
    * ``083_self_test.json`` / ``083_verification.json``：自测与核验记录。

它明确不做、也绝不伪装做的事：
    * 不替作者写研究结论：problem/method/result/conclusion 与三段正文全部逐字
      来自输入，缺输入由框架抛 ``EvidenceError`` 阻塞，程序不生成替代内容；
    * 不把"结构齐全"谎称为"摘要写得好"：只做结构、长度、重复、矛盾、覆盖、
      可追溯性六类可计算判断，学术质量与措辞优劣由作者与同行评审判断；
    * 不伪造上游：082 只做可选读取，读不到就记 ``available=false`` 与原因，
      不编造"已对齐"的数字或章节；
    * 不把自检合成材料当成研究证据：自检模式产物带 SYNTHETIC 声明；
    * 不代替作者确认：``requires_human`` 为真，产物状态固定为"待作者确认"。

模块自包含：除 research_agent 框架外仅依赖标准库，可独立单跑：
    python 083_abstract_intro/s083_abstract_intro.py --self-test
    python 083_abstract_intro/s083_abstract_intro.py --selftest
    python -m research_agent run 083 --selftest
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（083_abstract_intro/），不是 Python 包。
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
# 0. 常量、受控枚举、编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 83
SLUG = "abstract_intro"

INPUT_NAME = "083_input"
NOTES_INPUT_NAME = "083_author_notes"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_MD = spec_of(STEP_NUM).artifact_rel            # 083_abstract_intro.md
ARTIFACT_STRUCTURE = "083_structure.json"               # 结构化结构报告
ARTIFACT_ELEMENT_MAP = "083_element_map.csv"            # 要素映射表
ARTIFACT_SENTENCES = "083_sentence_metrics.csv"         # 逐句指标
ARTIFACT_ISSUES = "083_issues.csv"                      # 问题清单
ARTIFACT_SELFTEST = "083_self_test.json"                # 内嵌自测记录
ARTIFACT_VERIFICATION = "083_verification.json"         # 核验记录

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 上游：本步规格声明读取 082；只做可选读取，缺失不算失败。
UPSTREAM_STEP = 82
UPSTREAM_LABEL = "full_draft_v1"

ABSTRACT_ROLES: tuple[str, ...] = ("problem", "method", "result", "conclusion")
INTRO_ROLES: tuple[str, ...] = ("importance", "limitation", "contribution")
ALL_ROLES: tuple[str, ...] = ABSTRACT_ROLES + INTRO_ROLES

LABEL_CONCLUSION = "结论"
ROLE_LABELS: dict[str, str] = {
    "problem": "问题",
    "method": "方法",
    "result": "结果",
    "conclusion": LABEL_CONCLUSION,
    "importance": "重要性",
    "limitation": "局限",
    "contribution": "贡献",
    "prior_work": "已有工作",
}

PARAGRAPH_HEADINGS: dict[str, str] = {
    "importance": "研究重要性与背景",
    "limitation": "已有工作与局限",
    "contribution": "本文贡献",
}

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_INFO = "info"
SEVERITY_ORDER = {SEVERITY_ERROR: 0, SEVERITY_WARNING: 1, SEVERITY_INFO: 2}
SEVERITY_SET = frozenset(SEVERITY_ORDER)

ISSUE_CODES: tuple[str, ...] = (
    "abstract_role_missing",            # 某要素槽位缺失或为空
    "abstract_role_multi_sentence",     # 一个槽位写成多句
    "abstract_sentence_count",          # 摘要合计不是四句
    "abstract_sentence_too_long",       # 单句超出长度上限
    "abstract_too_short",               # 摘要总有效长度低于下限
    "abstract_too_long",                # 摘要总有效长度高于上限
    "abstract_keyword_coverage_low",    # 关键词覆盖不足
    "element_redundant",                # 两个要素内容重复
    "numeric_conflict",                 # 同一指标数值不一致
    "direction_conflict",               # 同一指标方向相反
    "role_mismatch",                    # 句子内容与槽位角色不一致
    "intro_paragraph_missing",          # 引言缺一段
    "intro_paragraph_too_short",        # 段落有效长度不足
    "intro_paragraph_too_long",         # 段落有效长度超限
    "prior_work_insufficient",          # 已有工作陈述条数不足
    "prior_work_without_citation",      # 已有工作陈述没有引用标记
    "contribution_insufficient",        # 贡献条数不足
    "contribution_untraceable",         # 贡献与摘要要素无词元联系
    "contribution_weakly_linked",       # 贡献与摘要要素联系偏弱
    "upstream_number_missing",          # 摘要/引言数字未在上游初稿出现
    "upstream_unavailable",             # 上游 082 不可用（信息级）
    "notes_unavailable",                # 作者附注不可用（信息级）
)

# 提示词表：只描述"摘要要素在写作上常见的信号词"，不是研究结论。
DEFAULT_ROLE_CUES: dict[str, tuple[str, ...]] = {
    "problem": ("问题", "挑战", "困难", "瓶颈", "不足", "缺乏", "难以",
                "受限于", "需求", "稀缺", "尚未"),
    "method": ("方法", "框架", "模型", "算法", "流程", "策略", "采用",
               "构建", "设计", "引入", "结合", "实现"),
    "result": ("结果", "数据", "指标", "达到", "相比", "对照", "评测",
               "实验", "曲线", "均值"),
    "conclusion": ("因此", "说明", "表明", "可用", "适用", "具备", "推广",
                   "价值", "可复现", "结论"),
    "importance": ("重要", "关键", "核心", "意义", "价值", "基础", "广泛"),
    "limitation": ("局限", "不足", "依赖", "缺乏", "难以", "成本", "偏差",
                   "受限于", "空白", "迁移"),
    "contribution": ("贡献", "提供", "给出", "设计", "实现", "发布", "复现",
                     "公开", "首次", "框架"),
}

# 方向词表：只用于判断"同一指标是升还是降"，不评价结果好坏。
DIRECTION_SIGNS: dict[str, int] = {
    "提高": 1,
    "提升": 1,
    "增加": 1,
    "上升": 1,
    "增长": 1,
    "扩大": 1,
    "改善": 1,
    "改进": 1,
    "降低": -1,
    "下降": -1,
    "减少": -1,
    "缩短": -1,
    "恶化": -1,
    "收窄": -1,
}

# 抽取指标名时要去掉的尾部连接词（"均值达到 0.83" → 指标"均值"）。
METRIC_TAIL_WORDS: tuple[str, ...] = (
    "达到", "达", "为", "是", "约", "至", "到", "近", "分别", "约合",
)

# 中文功能字：分词时先按这些字切断连续汉字段，再取二元组，避免"的/了/在"
# 把不同短语粘成一个假词元。
STOP_CHARS = frozenset(
    "的了和与及在是为我们也而或等中上下对从到其该这那可能会将并且因于之以"
    "被把让使得地着过个种些里外前后时若则即又很更最较略稍你我他她它它们您"
)

# 不作为内容词元的整词（自指词会让任意两句都"相似"）。
STOP_TOKENS = frozenset({
    "本文", "本研究", "我们", "作者", "该文", "文章", "一种", "一个",
    "the", "and", "for", "with", "that", "this", "from", "are", "was",
    "were", "has", "have", "been", "using", "based", "our", "their",
    "into", "than", "then", "also", "such", "can", "may", "more", "most",
    "not", "its", "it", "on", "in", "of", "to", "as", "by", "an", "be", "is",
})

CJK_CHAR_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
CJK_RUN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_\-]*")
DIGIT_GROUP_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?")
PUNCT_RE = re.compile(
    r"[\s，,。；;：:！!？?、（）()\[\]{}“”\"'’‘·—\-–…]+")
WHITESPACE_RE = re.compile(r"\s+")

# 数量陈述：数字 + 可选区间 + 可选单位；方向从数字前 8 个字符里回看。
QUANTITY_RE = re.compile(
    r"(?P<value>[0-9]{1,4}(?:\.[0-9]{1,4})?)"
    r"(?:\s*[-~—]\s*(?P<high>[0-9]{1,4}(?:\.[0-9]{1,4})?))?"
    r"\s*(?P<unit>%|％|个百分点|倍|毫秒|秒|分钟|小时|天|周|月|年|"
    r"例|人|名|个|条|篇|次)?"
)

# 引用标记：数值引用 [1]、键引用 [@key]、作者-年份 (Author, 2020)。
CITATION_RE = re.compile(
    r"\[[0-9]{1,3}(?:\s*[-–,，]\s*[0-9]{1,3})*\]"
    r"|\[@[A-Za-z0-9_:\-.]+\]"
    r"|\([A-Z][A-Za-z\-]+(?:\s+et\s+al\.)?,\s*[12][0-9]{3}[a-z]?\)"
)

SENTENCE_TERMINATORS = "。！？!?"
CLOSING_MARKS = "”’」』）)]】"

MD_ABSTRACT_BEGIN = "<!-- ABSTRACT:BEGIN -->"
MD_ABSTRACT_END = "<!-- ABSTRACT:END -->"


def _para_begin(role: str) -> str:
    return f"<!-- PARA:{role}:BEGIN -->"


def _para_end(role: str) -> str:
    return f"<!-- PARA:{role}:END -->"


ELEMENT_FIELDS: tuple[str, ...] = (
    "element_key", "section", "role", "order", "paragraph",
    "sentence_count", "chars", "effective_length", "keywords_hit",
    "citation_count", "source", "sha256_12",
)

SENTENCE_FIELDS: tuple[str, ...] = (
    "index", "section", "role", "sentence_index", "classified_role",
    "cue_score", "cue_hits", "chars", "effective_length", "keyword_hits",
    "quantity_count", "sentence_sha256_12",
)

ISSUE_FIELDS: tuple[str, ...] = (
    "severity", "code", "subject", "detail", "evidence",
)

# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序内部不变量被破坏"
# ---------------------------------------------------------------------------


class AbstractSchemaError(ValueError):
    """摘要要素的 schema 不合规（缺槽位、类型错误、空文本）。"""


class IntroSchemaError(ValueError):
    """引言要素的 schema 不合规（缺段、贡献/已有工作类型错误）。"""


class ConstraintError(ValueError):
    """篇幅/数量约束不合法（上下界矛盾、四句约束被改写）。"""


class ElementConflictError(ValueError):
    """要素文本在归一化后为空或出现结构性冲突。"""


class StructureBuildError(RuntimeError):
    """内部不变量被破坏（例如摘要要素数量不为四却继续装配）。"""


class RenderError(RuntimeError):
    """产物渲染失败（例如机器校验标记缺失）。"""


# ---------------------------------------------------------------------------
# 2. 通用工具：类型收敛、归一化、哈希、距离、分词、句切分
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
    if isinstance(value, float) and value == value and value not in (
            float("inf"), float("-inf")):
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(float(text))
        except (TypeError, ValueError):
            return default
    return default


def _as_float(value: Any, default: float) -> float:
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            return default
        return number
    if isinstance(value, str):
        try:
            return float(value.strip())
        except (TypeError, ValueError):
            return default
    return default


def _as_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return {str(k): v for k, v in value.items()}
    return {}


def _as_sequence(value: Any) -> list[Any]:
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def normalize_space(text: Any) -> str:
    """折叠所有空白为单空格并去首尾空白；不改动标点与文字。"""
    return WHITESPACE_RE.sub(" ", _as_str(text)).strip()


def fold_width(text: Any) -> str:
    """全角转半角（NFKC），只用于比对与分词，不用于输出正文。"""
    return unicodedata.normalize("NFKC", _as_str(text))


def normalize_for_match(text: Any) -> str:
    """比对用归一化：全角折半角、小写、去标点空白。"""
    folded = fold_width(text).lower()
    return PUNCT_RE.sub("", folded)


def sha256_text(text: Any) -> str:
    return io.sha256_bytes(_as_str(text).encode(io.ENCODING))


def sha256_obj(obj: Any) -> str:
    return io.sha256_bytes(io.dumps_json(obj, pretty=False).encode(io.ENCODING))


def levenshtein(left: str, right: str) -> int:
    """编辑距离（插入/删除/替换各计 1），标准两行动态规划。"""
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, ch_left in enumerate(left, 1):
        current = [i]
        for j, ch_right in enumerate(right, 1):
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            replace_cost = previous[j - 1] + (0 if ch_left == ch_right else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def sequence_ratio(left: str, right: str) -> float:
    """归一化编辑相似度：1 - 距离/较长长度；空串对空串记 1.0。"""
    if not left and not right:
        return 1.0
    longest = max(len(left), len(right))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(left, right) / longest


def jaccard(left: Iterable[str], right: Iterable[str]) -> float:
    set_left = {str(item) for item in left}
    set_right = {str(item) for item in right}
    if not set_left and not set_right:
        return 1.0
    if not set_left or not set_right:
        return 0.0
    inter = len(set_left & set_right)
    union = len(set_left | set_right)
    return inter / union if union else 0.0


def containment(inner: Iterable[str], outer: Iterable[str]) -> float:
    """内集合有多少比例落在外集合里；用于"贡献能否在摘要中找到依据"。"""
    set_inner = {str(item) for item in inner}
    set_outer = {str(item) for item in outer}
    if not set_inner:
        return 0.0
    if not set_outer:
        return 0.0
    return len(set_inner & set_outer) / len(set_inner)


def _split_on_stop_chars(run: str) -> list[str]:
    segments: list[str] = []
    buffer: list[str] = []
    for ch in run:
        if ch in STOP_CHARS:
            if buffer:
                segments.append("".join(buffer))
                buffer = []
            continue
        buffer.append(ch)
    if buffer:
        segments.append("".join(buffer))
    return segments


def tokenize_content(text: Any) -> list[str]:
    """内容词元：拉丁词（去停用词）+ 中文二元组（按功能字切段后取 bi-gram）。"""
    folded = fold_width(text)
    tokens: list[str] = []
    for match in LATIN_WORD_RE.finditer(folded):
        word = match.group(0).lower()
        if len(word) >= 2 and word not in STOP_TOKENS:
            tokens.append(word)
    for run in CJK_RUN_RE.findall(folded):
        for segment in _split_on_stop_chars(run):
            if len(segment) == 1:
                if segment not in STOP_TOKENS:
                    tokens.append(segment)
                continue
            for index in range(len(segment) - 1):
                gram = segment[index:index + 2]
                if gram not in STOP_TOKENS:
                    tokens.append(gram)
    return tokens


def token_set(text: Any) -> set[str]:
    return set(tokenize_content(text))


def text_metrics(text: Any) -> dict[str, int]:
    """长度口径：有效长度 = 汉字数 + 拉丁词数 + 数字组数（不含标点空白）。"""
    raw = _as_str(text)
    cjk = len(CJK_CHAR_RE.findall(raw))
    latin_words = len(LATIN_WORD_RE.findall(raw))
    digit_groups = len(DIGIT_GROUP_RE.findall(raw))
    punctuation_runs = len(PUNCT_RE.findall(raw))
    return {
        "chars": len(raw),
        "cjk": cjk,
        "latin_words": latin_words,
        "digit_groups": digit_groups,
        "punctuation_runs": punctuation_runs,
        "effective_length": cjk + latin_words + digit_groups,
    }


def _consume_closing(text: str, index: int) -> int:
    """句末标点后紧跟的引号/括号一并归入本句。"""
    while index + 1 < len(text) and text[index + 1] in CLOSING_MARKS:
        index += 1
    return index


def split_sentences(text: Any) -> list[str]:
    """中英文句切分：中文句末标点、英文句点（后接空白/行尾才算）。

    已知限制：英文缩写 ``e.g. `` 会被切一刀；摘要正文以中文为主，此限制
    在文档与自测中如实写明，不假装是通用分句器。
    """
    raw = normalize_space(text)
    if not raw:
        return []
    sentences: list[str] = []
    buffer: list[str] = []
    index = 0
    length = len(raw)
    while index < length:
        ch = raw[index]
        buffer.append(ch)
        if ch in SENTENCE_TERMINATORS:
            index = _consume_closing(raw, index)
            while index + 1 < length and raw[index + 1] in SENTENCE_TERMINATORS:
                index += 1
                buffer.append(raw[index])
                index = _consume_closing(raw, index)
            chunk = "".join(buffer).strip()
            if chunk:
                sentences.append(chunk)
            buffer = []
        elif ch == ".":
            nxt = raw[index + 1] if index + 1 < length else ""
            prev = raw[index - 1] if index > 0 else ""
            if (nxt == "" or nxt.isspace()) and prev.isalnum():
                chunk = "".join(buffer).strip()
                if chunk:
                    sentences.append(chunk)
                buffer = []
        index += 1
    tail = "".join(buffer).strip()
    if tail:
        sentences.append(tail)
    return sentences


def ensure_terminator(sentence: str) -> str:
    """保证一句话以句末标点收尾；已有标点（含引号内标点）则原样返回。"""
    text = _as_str(sentence).strip()
    if not text:
        return ""
    last = text[-1]
    if last in SENTENCE_TERMINATORS or last == ".":
        return text
    if last in CLOSING_MARKS and len(text) >= 2:
        if text[-2] in SENTENCE_TERMINATORS or text[-2] == ".":
            return text
    return text + "。"


def join_sentences(sentences: Sequence[str]) -> str:
    """按句拼接：中文句间不加空格，两个 ASCII 词之间才补一个空格。"""
    output = ""
    for raw in sentences:
        sentence = ensure_terminator(raw)
        if not sentence:
            continue
        if not output:
            output = sentence
            continue
        left = output[-1]
        right = sentence[0]
        if left.isascii() and right.isascii() and left.isalnum() and right.isalnum():
            output += " " + sentence
        else:
            output += sentence
    return output


def count_citations(text: Any) -> int:
    return len(CITATION_RE.findall(_as_str(text)))


def keyword_present(keyword: str, text: str) -> bool:
    needle = normalize_for_match(keyword)
    if not needle:
        return False
    return needle in normalize_for_match(text)


def keyword_coverage(keywords: Sequence[str], text: str) -> dict[str, Any]:
    """关键词覆盖：归一化子串匹配（中文不依赖分词），返回命中/缺失/比例。"""
    cleaned = [normalize_space(item) for item in keywords]
    cleaned = [item for item in cleaned if item]
    hits: list[str] = []
    missing: list[str] = []
    for item in cleaned:
        if keyword_present(item, text):
            hits.append(item)
        else:
            missing.append(item)
    total = len(cleaned)
    ratio = (len(hits) / total) if total else 1.0
    return {
        "keywords": cleaned,
        "hits": hits,
        "missing": missing,
        "total": total,
        "hit_count": len(hits),
        "coverage": round(ratio, 6),
    }


def normalize_metric(metric: str) -> str:
    """去掉指标名尾部的连接词与首尾功能字，使"均值达到"与"均值为"可比。"""
    text = normalize_space(metric)
    if not text:
        return ""
    changed = True
    while changed:
        changed = False
        for word in METRIC_TAIL_WORDS + tuple(DIRECTION_SIGNS):
            if text.endswith(word) and len(text) > len(word):
                text = text[: -len(word)]
                changed = True
        while text and text[-1] in STOP_CHARS:
            text = text[:-1]
            changed = True
        while text and text[0] in STOP_CHARS:
            text = text[1:]
            changed = True
    return text


def _direction_before(text: str, position: int) -> str:
    window = text[max(0, position - 8):position]
    best = ""
    for word in DIRECTION_SIGNS:
        if word in window and len(word) > len(best):
            best = word
    return best


def _metric_before(text: str, position: int) -> str:
    window = text[max(0, position - 18):position]
    window = PUNCT_RE.sub(" ", window).strip()
    if not window:
        return ""
    latin = re.search(r"([A-Za-z][A-Za-z0-9_\-]{1,20})\s*$", window)
    if latin:
        return latin.group(1).lower()
    cjk = re.search(r"([\u3400-\u4dbf\u4e00-\u9fff]{1,12})\s*$", window)
    if not cjk:
        return ""
    return normalize_metric(cjk.group(1))


# ---------------------------------------------------------------------------
# 3. 数据模型：要素、句级指标、段落、数量陈述、问题、约束、整包
# ---------------------------------------------------------------------------


@dataclass
class Element:
    """一个写作要素：来自输入的某一段陈述，带角色与段落归属。"""

    key: str
    section: str                  # "abstract" | "introduction"
    role: str                     # problem/method/.../contribution/prior_work
    text: str
    order: int                    # 全局装配顺序
    paragraph: int                # 摘要 0；引言 1/2/3
    source: str = "input"

    def sentences(self) -> list[str]:
        return split_sentences(self.text)

    def sentence_count(self) -> int:
        return len(self.sentences())

    def effective_length(self) -> int:
        return text_metrics(self.text)["effective_length"]

    def sha256(self) -> str:
        return sha256_text(self.text)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "section": self.section,
            "role": self.role,
            "text": self.text,
            "order": int(self.order),
            "paragraph": int(self.paragraph),
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Element":
        data = _as_mapping(payload)
        return cls(
            key=_as_str(data.get("key")),
            section=_as_str(data.get("section")),
            role=_as_str(data.get("role")),
            text=_as_str(data.get("text")),
            order=_as_int(data.get("order"), 0),
            paragraph=_as_int(data.get("paragraph"), 0),
            source=_as_str(data.get("source")) or "input",
        )


@dataclass
class SentenceInfo:
    """一句话的指标：长度、关键词、提示词得分、角色判定、数量陈述数。"""

    index: int
    section: str
    role: str
    text: str
    sentence_index: int
    chars: int
    cjk: int
    latin_words: int
    digit_groups: int
    effective_length: int
    keyword_hits: list[str] = field(default_factory=list)
    cue_hits: list[str] = field(default_factory=list)
    cue_score: float = 0.0
    classified_role: str = ""
    quantity_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": int(self.index),
            "section": self.section,
            "role": self.role,
            "text": self.text,
            "sentence_index": int(self.sentence_index),
            "chars": int(self.chars),
            "cjk": int(self.cjk),
            "latin_words": int(self.latin_words),
            "digit_groups": int(self.digit_groups),
            "effective_length": int(self.effective_length),
            "keyword_hits": list(self.keyword_hits),
            "cue_hits": list(self.cue_hits),
            "cue_score": round(float(self.cue_score), 6),
            "classified_role": self.classified_role,
            "quantity_count": int(self.quantity_count),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SentenceInfo":
        data = _as_mapping(payload)
        return cls(
            index=_as_int(data.get("index"), 0),
            section=_as_str(data.get("section")),
            role=_as_str(data.get("role")),
            text=_as_str(data.get("text")),
            sentence_index=_as_int(data.get("sentence_index"), 1),
            chars=_as_int(data.get("chars"), 0),
            cjk=_as_int(data.get("cjk"), 0),
            latin_words=_as_int(data.get("latin_words"), 0),
            digit_groups=_as_int(data.get("digit_groups"), 0),
            effective_length=_as_int(data.get("effective_length"), 0),
            keyword_hits=[_as_str(item) for item in _as_sequence(
                data.get("keyword_hits"))],
            cue_hits=[_as_str(item) for item in _as_sequence(
                data.get("cue_hits"))],
            cue_score=_as_float(data.get("cue_score"), 0.0),
            classified_role=_as_str(data.get("classified_role")),
            quantity_count=_as_int(data.get("quantity_count"), 0),
        )


@dataclass
class ParagraphInfo:
    """引言中的一段：句子列表、有效长度、包含的要素键、引用标记数。"""

    index: int
    role: str
    heading: str
    sentences: list[str]
    text: str
    chars: int
    effective_length: int
    element_keys: list[str] = field(default_factory=list)
    citation_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": int(self.index),
            "role": self.role,
            "heading": self.heading,
            "sentences": list(self.sentences),
            "text": self.text,
            "chars": int(self.chars),
            "effective_length": int(self.effective_length),
            "element_keys": list(self.element_keys),
            "citation_count": int(self.citation_count),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ParagraphInfo":
        data = _as_mapping(payload)
        return cls(
            index=_as_int(data.get("index"), 0),
            role=_as_str(data.get("role")),
            heading=_as_str(data.get("heading")),
            sentences=[_as_str(item) for item in _as_sequence(
                data.get("sentences"))],
            text=_as_str(data.get("text")),
            chars=_as_int(data.get("chars"), 0),
            effective_length=_as_int(data.get("effective_length"), 0),
            element_keys=[_as_str(item) for item in _as_sequence(
                data.get("element_keys"))],
            citation_count=_as_int(data.get("citation_count"), 0),
        )


@dataclass
class Quantity:
    """一句中的数量陈述：方向、数值区间、单位、指标名。"""

    text: str
    value: float
    high: float | None
    unit: str
    direction: str
    sign: int
    metric: str
    role: str
    section: str
    position: int
    sentence_index: int

    def low(self) -> float:
        return float(self.value)

    def upper(self) -> float:
        return float(self.high) if self.high is not None else float(self.value)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "value": float(self.value),
            "high": None if self.high is None else float(self.high),
            "unit": self.unit,
            "direction": self.direction,
            "sign": int(self.sign),
            "metric": self.metric,
            "role": self.role,
            "section": self.section,
            "position": int(self.position),
            "sentence_index": int(self.sentence_index),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Quantity":
        data = _as_mapping(payload)
        high_raw = data.get("high")
        return cls(
            text=_as_str(data.get("text")),
            value=_as_float(data.get("value"), 0.0),
            high=None if high_raw is None else _as_float(high_raw, 0.0),
            unit=_as_str(data.get("unit")),
            direction=_as_str(data.get("direction")),
            sign=_as_int(data.get("sign"), 0),
            metric=_as_str(data.get("metric")),
            role=_as_str(data.get("role")),
            section=_as_str(data.get("section")),
            position=_as_int(data.get("position"), 0),
            sentence_index=_as_int(data.get("sentence_index"), 0),
        )


@dataclass
class Issue:
    """一条结构问题：严重度 + 代码 + 对象 + 说明 + 证据文件。"""

    code: str
    severity: str
    subject: str
    detail: str
    evidence: str = ARTIFACT_STRUCTURE

    def sort_key(self) -> tuple[int, str, str, str]:
        return (SEVERITY_ORDER.get(self.severity, 9), self.code,
                self.subject, self.detail)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "subject": self.subject,
            "detail": self.detail,
            "evidence": self.evidence,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Issue":
        data = _as_mapping(payload)
        severity = _as_str(data.get("severity"))
        return cls(
            code=_as_str(data.get("code")),
            severity=severity if severity in SEVERITY_SET else SEVERITY_INFO,
            subject=_as_str(data.get("subject")),
            detail=_as_str(data.get("detail")),
            evidence=_as_str(data.get("evidence")) or ARTIFACT_STRUCTURE,
        )


@dataclass
class ConstraintSet:
    """篇幅与数量约束；方法学参数，可被输入覆盖，但不得违反硬性结构。"""

    abstract_min_effective: int = 140
    abstract_max_effective: int = 340
    abstract_sentence_max_effective: int = 120
    intro_min_paragraph_effective: int = 60
    intro_max_paragraph_effective: int = 480
    min_prior_work: int = 2
    min_contributions: int = 2
    keyword_coverage_min: float = 0.6
    duplicate_threshold: float = 0.6
    contribution_link_min: float = 0.15
    quantity_value_tolerance: float = 0.0

    def validate(self) -> None:
        if self.abstract_min_effective < 0 or self.abstract_max_effective <= 0:
            raise ConstraintError("摘要长度上下界必须为正")
        if self.abstract_min_effective > self.abstract_max_effective:
            raise ConstraintError(
                f"摘要长度下界 {self.abstract_min_effective} 大于上界 "
                f"{self.abstract_max_effective}")
        if self.abstract_sentence_max_effective <= 0:
            raise ConstraintError("摘要单句长度上限必须为正")
        if self.intro_min_paragraph_effective < 0 \
                or self.intro_max_paragraph_effective <= 0:
            raise ConstraintError("引言段落长度上下界必须为正")
        if self.intro_min_paragraph_effective > \
                self.intro_max_paragraph_effective:
            raise ConstraintError("引言段落长度下界大于上界")
        if self.min_prior_work < 0 or self.min_contributions < 0:
            raise ConstraintError("条数下限不得为负")
        if not 0.0 <= self.keyword_coverage_min <= 1.0:
            raise ConstraintError("关键词覆盖下限必须落在 [0,1]")
        if not 0.0 < self.duplicate_threshold <= 1.0:
            raise ConstraintError("重复阈值必须落在 (0,1]")
        if not 0.0 <= self.contribution_link_min <= 1.0:
            raise ConstraintError("贡献联系阈值必须落在 [0,1]")
        if self.quantity_value_tolerance < 0:
            raise ConstraintError("数值容差不得为负")

    def to_dict(self) -> dict[str, Any]:
        return {
            "abstract_min_effective": int(self.abstract_min_effective),
            "abstract_max_effective": int(self.abstract_max_effective),
            "abstract_sentence_max_effective":
                int(self.abstract_sentence_max_effective),
            "abstract_sentence_count": len(ABSTRACT_ROLES),
            "intro_min_paragraph_effective":
                int(self.intro_min_paragraph_effective),
            "intro_max_paragraph_effective":
                int(self.intro_max_paragraph_effective),
            "min_prior_work": int(self.min_prior_work),
            "min_contributions": int(self.min_contributions),
            "keyword_coverage_min": round(float(self.keyword_coverage_min), 6),
            "duplicate_threshold": round(float(self.duplicate_threshold), 6),
            "contribution_link_min":
                round(float(self.contribution_link_min), 6),
            "quantity_value_tolerance":
                round(float(self.quantity_value_tolerance), 6),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConstraintSet":
        data = _as_mapping(payload)
        defaults = cls()
        result = cls(
            abstract_min_effective=_as_int(
                data.get("abstract_min_effective"),
                defaults.abstract_min_effective),
            abstract_max_effective=_as_int(
                data.get("abstract_max_effective"),
                defaults.abstract_max_effective),
            abstract_sentence_max_effective=_as_int(
                data.get("abstract_sentence_max_effective"),
                defaults.abstract_sentence_max_effective),
            intro_min_paragraph_effective=_as_int(
                data.get("intro_min_paragraph_effective"),
                defaults.intro_min_paragraph_effective),
            intro_max_paragraph_effective=_as_int(
                data.get("intro_max_paragraph_effective"),
                defaults.intro_max_paragraph_effective),
            min_prior_work=_as_int(data.get("min_prior_work"),
                                   defaults.min_prior_work),
            min_contributions=_as_int(data.get("min_contributions"),
                                      defaults.min_contributions),
            keyword_coverage_min=_as_float(
                data.get("keyword_coverage_min"),
                defaults.keyword_coverage_min),
            duplicate_threshold=_as_float(
                data.get("duplicate_threshold"),
                defaults.duplicate_threshold),
            contribution_link_min=_as_float(
                data.get("contribution_link_min"),
                defaults.contribution_link_min),
            quantity_value_tolerance=_as_float(
                data.get("quantity_value_tolerance"),
                defaults.quantity_value_tolerance),
        )
        declared = _as_int(data.get("abstract_sentence_count"),
                           len(ABSTRACT_ROLES))
        if declared != len(ABSTRACT_ROLES):
            raise ConstraintError(
                f"摘要句数由规格固定为 {len(ABSTRACT_ROLES)}，输入声明 {declared}")
        result.validate()
        return result


@dataclass
class ParsedInput:
    """输入解析结果：题录信息 + 两组要素 + 关键词 + 约束原文 + 提示词原文。"""

    manuscript: dict[str, Any]
    abstract_elements: list[Element]
    intro_elements: list[Element]
    keywords: list[str]
    constraints_raw: dict[str, Any]
    cues_raw: dict[str, Any]
    citation_marks: int = 0

    def all_elements(self) -> list[Element]:
        return list(self.abstract_elements) + list(self.intro_elements)

    def to_dict(self) -> dict[str, Any]:
        return {
            "manuscript": dict(self.manuscript),
            "abstract_elements": [item.to_dict()
                                  for item in self.abstract_elements],
            "intro_elements": [item.to_dict() for item in self.intro_elements],
            "keywords": list(self.keywords),
            "constraints_raw": dict(self.constraints_raw),
            "cues_raw": dict(self.cues_raw),
            "citation_marks": int(self.citation_marks),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ParsedInput":
        data = _as_mapping(payload)
        return cls(
            manuscript=_as_mapping(data.get("manuscript")),
            abstract_elements=[
                Element.from_dict(item) for item in _as_sequence(
                    data.get("abstract_elements"))],
            intro_elements=[
                Element.from_dict(item) for item in _as_sequence(
                    data.get("intro_elements"))],
            keywords=[_as_str(item) for item in _as_sequence(
                data.get("keywords"))],
            constraints_raw=_as_mapping(data.get("constraints_raw")),
            cues_raw=_as_mapping(data.get("cues_raw")),
            citation_marks=_as_int(data.get("citation_marks"), 0),
        )


@dataclass
class StructureBundle:
    """一次结构核对的完整结果：渲染与验收都以它为准。"""

    manuscript: dict[str, Any]
    constraints: ConstraintSet
    keywords: list[str]
    cues: dict[str, list[str]]
    elements: list[Element]
    abstract_sentences: list[SentenceInfo]
    intro_paragraphs: list[ParagraphInfo]
    abstract_text: str
    intro_text: str
    quantities: list[Quantity]
    issues: list[Issue]
    stats: dict[str, Any]
    constraint_rows: list[dict[str, Any]]
    keyword_coverage: dict[str, Any]
    upstream: dict[str, Any]
    notes: dict[str, Any]
    mode: str
    generated_at: str
    fingerprint: str
    fingerprint_payload: dict[str, Any]

    # ---- 视图辅助 ----
    def abstract_elements(self) -> list[Element]:
        return [item for item in self.elements if item.section == "abstract"]

    def intro_elements(self) -> list[Element]:
        return [item for item in self.elements
                if item.section == "introduction"]

    def elements_by_role(self, role: str) -> list[Element]:
        return [item for item in self.elements if item.role == role]

    def issues_by_severity(self, severity: str) -> list[Issue]:
        return [item for item in self.issues if item.severity == severity]

    def paragraph(self, role: str) -> ParagraphInfo | None:
        for item in self.intro_paragraphs:
            if item.role == role:
                return item
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": STEP_NUM,
            "slug": SLUG,
            "mode": self.mode,
            "generated_at": self.generated_at,
            "manuscript": dict(self.manuscript),
            "constraints": self.constraints.to_dict(),
            "keywords": list(self.keywords),
            "cues": {key: list(value) for key, value in self.cues.items()},
            "elements": [item.to_dict() for item in self.elements],
            "abstract": {
                "text": self.abstract_text,
                "sentence_count": len(self.abstract_sentences),
                "role_sequence": [item.role
                                  for item in self.abstract_sentences],
                "classified_sequence": [item.classified_role
                                        for item in self.abstract_sentences],
                "sentences": [item.to_dict()
                              for item in self.abstract_sentences],
                "metrics": text_metrics(self.abstract_text),
                "keyword_coverage": dict(self.keyword_coverage),
            },
            "introduction": {
                "text": self.intro_text,
                "paragraph_count": len(self.intro_paragraphs),
                "paragraphs": [item.to_dict()
                               for item in self.intro_paragraphs],
                "metrics": text_metrics(self.intro_text),
            },
            "quantities": [item.to_dict() for item in self.quantities],
            "issues": [item.to_dict() for item in self.issues],
            "stats": dict(self.stats),
            "constraint_rows": [dict(row) for row in self.constraint_rows],
            "upstream": dict(self.upstream),
            "notes": dict(self.notes),
            "author_gate": {
                "status": "pending_author_review",
                "requires_human": True,
                "actions": author_actions(self),
            },
            "fingerprint": self.fingerprint,
            "fingerprint_payload": dict(self.fingerprint_payload),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StructureBundle":
        data = _as_mapping(payload)
        abstract = _as_mapping(data.get("abstract"))
        introduction = _as_mapping(data.get("introduction"))
        return cls(
            manuscript=_as_mapping(data.get("manuscript")),
            constraints=ConstraintSet.from_dict(data.get("constraints") or {}),
            keywords=[_as_str(item) for item in _as_sequence(
                data.get("keywords"))],
            cues={str(key): [_as_str(item) for item in _as_sequence(value)]
                  for key, value in _as_mapping(data.get("cues")).items()},
            elements=[Element.from_dict(item) for item in _as_sequence(
                data.get("elements"))],
            abstract_sentences=[
                SentenceInfo.from_dict(item) for item in _as_sequence(
                    abstract.get("sentences"))],
            intro_paragraphs=[
                ParagraphInfo.from_dict(item) for item in _as_sequence(
                    introduction.get("paragraphs"))],
            abstract_text=_as_str(abstract.get("text")),
            intro_text=_as_str(introduction.get("text")),
            quantities=[Quantity.from_dict(item) for item in _as_sequence(
                data.get("quantities"))],
            issues=[Issue.from_dict(item) for item in _as_sequence(
                data.get("issues"))],
            stats=_as_mapping(data.get("stats")),
            constraint_rows=[_as_mapping(item) for item in _as_sequence(
                data.get("constraint_rows"))],
            keyword_coverage=_as_mapping(abstract.get("keyword_coverage")),
            upstream=_as_mapping(data.get("upstream")),
            notes=_as_mapping(data.get("notes")),
            mode=_as_str(data.get("mode")) or "selftest",
            generated_at=_as_str(data.get("generated_at")),
            fingerprint=_as_str(data.get("fingerprint")),
            fingerprint_payload=_as_mapping(data.get("fingerprint_payload")),
        )


# ---------------------------------------------------------------------------
# 4. 输入解析：schema 严格校验，缺槽位/空文本/类型错误一律报错
# ---------------------------------------------------------------------------


def parse_cues(raw: Any) -> dict[str, list[str]]:
    """提示词表：默认表兜底，输入可按角色覆盖；覆盖为空视为输入错误。"""
    result: dict[str, list[str]] = {
        role: list(DEFAULT_ROLE_CUES.get(role, ())) for role in ALL_ROLES
    }
    if raw is None:
        return result
    if not isinstance(raw, Mapping):
        raise ConstraintError(
            f"role_cues 必须是对象，收到 {type(raw).__name__}")
    overrides = _as_mapping(raw)
    for role, value in overrides.items():
        if role not in ALL_ROLES:
            continue
        if isinstance(value, (list, tuple)):
            items = list(value)
        else:
            items = [value]
        cleaned = [normalize_space(item) for item in items]
        cleaned = [item for item in cleaned if item]
        if not cleaned:
            raise ConstraintError(f"提示词表 {role} 覆盖为空")
        result[role] = cleaned
    return result


def _abstract_element(role: str, raw: Any, order: int) -> Element:
    if raw is None:
        raise AbstractSchemaError(f"abstract 缺要素槽位 {role}")
    if isinstance(raw, (Mapping, list, tuple)):
        raise AbstractSchemaError(
            f"abstract.{role} 必须是单句文本，收到 {type(raw).__name__}")
    text = normalize_space(raw)
    if not text:
        raise AbstractSchemaError(f"abstract.{role} 为空白文本")
    if not split_sentences(text):
        raise ElementConflictError(f"abstract.{role} 无法切出句子：{text[:40]}")
    return Element(key=f"abstract.{role}", section="abstract", role=role,
                   text=text, order=order, paragraph=0,
                   source="input.abstract")


def _intro_text_element(role: str, raw: Any, order: int, paragraph: int,
                        key_suffix: str) -> Element:
    if raw is None:
        raise IntroSchemaError(f"introduction 缺 {role}")
    if isinstance(raw, (Mapping, list, tuple)):
        raise IntroSchemaError(
            f"introduction.{role} 必须是文本，收到 {type(raw).__name__}")
    text = normalize_space(raw)
    if not text:
        raise IntroSchemaError(f"introduction.{role} 为空白文本")
    return Element(key=f"introduction.{key_suffix}", section="introduction",
                   role=role, text=text, order=order, paragraph=paragraph,
                   source=f"input.introduction.{role}")


def _string_list(raw: Any, *, where: str) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, (str, bytes)):
        items = [raw]
    elif isinstance(raw, (list, tuple)):
        items = list(raw)
    else:
        raise IntroSchemaError(f"{where} 必须是字符串或字符串数组")
    cleaned: list[str] = []
    for index, item in enumerate(items, 1):
        if isinstance(item, (Mapping, list, tuple)):
            raise IntroSchemaError(f"{where} 第 {index} 项必须是字符串")
        text = normalize_space(item)
        if not text:
            raise IntroSchemaError(f"{where} 第 {index} 项为空")
        cleaned.append(text)
    return cleaned


def parse_payload(payload: Any) -> ParsedInput:
    """把输入 JSON 解析成要素列表；结构不合规时抛领域异常，不做兜底。"""
    if not isinstance(payload, Mapping):
        raise AbstractSchemaError("输入必须是 JSON 对象")

    manuscript_raw = _as_mapping(payload.get("manuscript"))
    manuscript = {
        "title": normalize_space(manuscript_raw.get("title")),
        "venue": normalize_space(manuscript_raw.get("venue")),
        "language": normalize_space(manuscript_raw.get("language")) or "zh",
        "version": normalize_space(manuscript_raw.get("version")),
        "notice": normalize_space(payload.get("notice")),
        "synthetic": bool(payload.get("synthetic")),
    }

    abstract_raw = payload.get("abstract")
    if not isinstance(abstract_raw, Mapping):
        raise AbstractSchemaError("abstract 必须是对象（四要素槽位）")
    abstract_elements: list[Element] = []
    for order, role in enumerate(ABSTRACT_ROLES):
        abstract_elements.append(
            _abstract_element(role, abstract_raw.get(role), order))

    intro_raw = payload.get("introduction")
    if not isinstance(intro_raw, Mapping):
        raise IntroSchemaError("introduction 必须是对象（三段式）")
    intro_elements: list[Element] = []
    order = len(ABSTRACT_ROLES)
    intro_elements.append(
        _intro_text_element("importance", intro_raw.get("importance"),
                            order, 1, "importance"))
    order += 1
    prior_raw = intro_raw.get("prior_work")
    if prior_raw is None:
        raise IntroSchemaError("introduction 缺 prior_work（别人做到哪）")
    prior_items = _string_list(prior_raw, where="introduction.prior_work")
    for index, text in enumerate(prior_items, 1):
        intro_elements.append(Element(
            key=f"introduction.prior_work.{index}",
            section="introduction", role="prior_work", text=text,
            order=order, paragraph=2,
            source="input.introduction.prior_work"))
        order += 1
    intro_elements.append(
        _intro_text_element("limitation", intro_raw.get("limitation"),
                            order, 2, "limitation"))
    order += 1
    contribution_raw = intro_raw.get("contribution")
    if contribution_raw is None:
        raise IntroSchemaError("introduction 缺 contribution（本文贡献）")
    contribution_items = _string_list(contribution_raw,
                                     where="introduction.contribution")
    contribution_counter = 0
    for text in contribution_items:
        for sentence in split_sentences(text):
            contribution_counter += 1
            intro_elements.append(Element(
                key=f"introduction.contribution.{contribution_counter}",
                section="introduction", role="contribution",
                text=sentence, order=order, paragraph=3,
                source="input.introduction.contribution"))
            order += 1

    keywords_raw = payload.get("keywords")
    keywords = _string_list(keywords_raw, where="keywords") \
        if keywords_raw is not None else []

    constraints_raw = _as_mapping(payload.get("constraints"))
    cues_raw = _as_mapping(payload.get("role_cues"))

    citation_marks = sum(count_citations(item.text)
                         for item in intro_elements)
    return ParsedInput(
        manuscript=manuscript,
        abstract_elements=abstract_elements,
        intro_elements=intro_elements,
        keywords=keywords,
        constraints_raw=constraints_raw,
        cues_raw=cues_raw,
        citation_marks=citation_marks,
    )


def parse_constraints(raw: Any) -> ConstraintSet:
    if raw is None:
        return ConstraintSet.from_dict({})
    if not isinstance(raw, Mapping):
        raise ConstraintError(
            f"constraints 必须是对象，收到 {type(raw).__name__}")
    return ConstraintSet.from_dict(dict(raw))


def parse_notes(raw: Any) -> dict[str, Any]:
    """作者附注（可选输入）：只做记录与确认清单补充，不参与内容生成。"""
    data = _as_mapping(raw)
    notes = _string_list(data.get("notes"), where="author_notes.notes") \
        if data.get("notes") is not None else []
    return {
        "available": bool(data),
        "author": normalize_space(data.get("author")),
        "notes": notes,
        "notice": normalize_space(data.get("notice")),
    }


# ---------------------------------------------------------------------------
# 5. 算法核心：句级指标、角色判定、数量陈述、重复与矛盾
# ---------------------------------------------------------------------------


def role_priority(role: str) -> int:
    if role in ABSTRACT_ROLES:
        return ABSTRACT_ROLES.index(role)
    if role in INTRO_ROLES:
        return len(ABSTRACT_ROLES) + INTRO_ROLES.index(role)
    return len(ABSTRACT_ROLES) + len(INTRO_ROLES) + 1


def classify_sentence(text: str, cues: Mapping[str, Sequence[str]],
                      allowed: Sequence[str]) -> tuple[str, dict[str, float],
                                                       dict[str, list[str]]]:
    """确定性角色判定：命中提示词得分 = 1 + 0.25*(出现次数-1)，取最高分。

    平局按角色规范顺序决定（problem > method > ...），不引入随机性。
    """
    scores: dict[str, float] = {}
    hits: dict[str, list[str]] = {}
    for role in allowed:
        score = 0.0
        role_hits: list[str] = []
        for cue in cues.get(role, ()):
            count = text.count(cue)
            if count:
                role_hits.append(cue)
                score += 1.0 + 0.25 * (count - 1)
        scores[role] = round(score, 6)
        hits[role] = role_hits
    best_role = ""
    best_score = -1.0
    for role in sorted(scores, key=role_priority):
        if scores[role] > best_score:
            best_role = role
            best_score = scores[role]
    return best_role, scores, hits


def quantities_in_text(text: str, *, role: str, section: str,
                       sentence_index: int) -> list[Quantity]:
    """抽取数量陈述：数字（可带区间）+ 单位 + 方向 + 指标名。"""
    result: list[Quantity] = []
    raw = CITATION_RE.sub(" ", _as_str(text))
    for match in QUANTITY_RE.finditer(raw):
        value_raw = match.group("value")
        if not value_raw:
            continue
        value = _as_float(value_raw, 0.0)
        high_raw = match.group("high")
        high = _as_float(high_raw, 0.0) if high_raw else None
        unit = _as_str(match.group("unit"))
        direction = _direction_before(raw, match.start("value"))
        sign = DIRECTION_SIGNS.get(direction, 0)
        metric = _metric_before(raw, match.start("value"))
        result.append(Quantity(
            text=match.group(0).strip(),
            value=value,
            high=high,
            unit=unit,
            direction=direction,
            sign=sign,
            metric=metric,
            role=role,
            section=section,
            position=match.start(),
            sentence_index=sentence_index,
        ))
    return result


def _value_overlap(left: Quantity, right: Quantity, tolerance: float) -> bool:
    low_left, high_left = left.low(), left.upper()
    low_right, high_right = right.low(), right.upper()
    if high_left + tolerance < low_right:
        return False
    if high_right + tolerance < low_left:
        return False
    return True


def find_quantity_conflicts(quantities: Sequence[Quantity],
                            tolerance: float) -> list[dict[str, Any]]:
    """跨要素比较同一指标：方向相反=矛盾；同向但数值区间不重叠=数值不一致。"""
    conflicts: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    items = list(quantities)
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            left, right = items[i], items[j]
            if left.sentence_index == right.sentence_index:
                continue
            if not left.metric or not right.metric:
                continue
            if left.metric != right.metric:
                continue
            if left.unit != right.unit:
                continue
            kind = ""
            if left.sign and right.sign and left.sign != right.sign:
                kind = "direction_conflict"
            elif not _value_overlap(left, right, tolerance):
                kind = "numeric_conflict"
            if not kind:
                continue
            key = (kind, left.metric, left.unit)
            if key in seen:
                continue
            seen.add(key)
            conflicts.append({
                "kind": kind,
                "metric": left.metric,
                "unit": left.unit,
                "left": left.to_dict(),
                "right": right.to_dict(),
            })
    return conflicts


def pair_similarity(left: str, right: str) -> float:
    """句间相似度取"词元 Jaccard"与"归一化编辑相似度"的较大值。"""
    token_score = jaccard(token_set(left), token_set(right))
    sequence_score = sequence_ratio(normalize_for_match(left),
                                    normalize_for_match(right))
    return round(max(token_score, sequence_score), 6)


def max_pair_similarity(sentences: Sequence[str]) -> float:
    """所有句对相似度的最大值；用于约束实测与验收复算的同一口径。"""
    best = 0.0
    for i in range(len(sentences)):
        for j in range(i + 1, len(sentences)):
            best = max(best, pair_similarity(sentences[i], sentences[j]))
    return round(best, 6)


def find_duplicate_pairs(sentences: Sequence[str],
                         threshold: float) -> list[dict[str, Any]]:
    pairs: list[dict[str, Any]] = []
    for i in range(len(sentences)):
        for j in range(i + 1, len(sentences)):
            score = pair_similarity(sentences[i], sentences[j])
            if score >= threshold:
                pairs.append({"left_index": i + 1, "right_index": j + 1,
                              "similarity": score})
    return pairs


def _sentence_info(index: int, section: str, role: str, text: str,
                   sentence_index: int, cues: Mapping[str, Sequence[str]],
                   allowed: Sequence[str], keywords: Sequence[str],
                   quantity_count: int) -> SentenceInfo:
    metrics = text_metrics(text)
    classified, scores, hits = classify_sentence(text, cues, allowed)
    keyword_hits = [keyword for keyword in keywords
                    if keyword_present(keyword, text)]
    return SentenceInfo(
        index=index,
        section=section,
        role=role,
        text=text,
        sentence_index=sentence_index,
        chars=metrics["chars"],
        cjk=metrics["cjk"],
        latin_words=metrics["latin_words"],
        digit_groups=metrics["digit_groups"],
        effective_length=metrics["effective_length"],
        keyword_hits=keyword_hits,
        cue_hits=list(hits.get(role, [])),
        cue_score=float(scores.get(role, 0.0)),
        classified_role=classified,
        quantity_count=quantity_count,
    )


# ---------------------------------------------------------------------------
# 6. 摘要四句核对
# ---------------------------------------------------------------------------


def audit_abstract(elements: Sequence[Element], constraints: ConstraintSet,
                   cues: Mapping[str, Sequence[str]],
                   keywords: Sequence[str]) -> tuple[list[SentenceInfo],
                                                     list[Quantity],
                                                     list[Issue],
                                                     dict[str, Any]]:
    """核对摘要四要素：齐全、各一句、合计四句、长度、覆盖、重复、矛盾。"""
    issues: list[Issue] = []
    by_role: dict[str, list[Element]] = {role: [] for role in ABSTRACT_ROLES}
    for element in elements:
        if element.role in by_role:
            by_role[element.role].append(element)
    missing_roles = [role for role in ABSTRACT_ROLES
                     if not by_role[role]
                     or not any(item.text.strip() for item in by_role[role])]
    for role in missing_roles:
        issues.append(Issue(
            code="abstract_role_missing", severity=SEVERITY_ERROR,
            subject=f"abstract.{role}",
            detail=f"摘要缺少 {ROLE_LABELS[role]} 要素陈述",
            evidence=ARTIFACT_MD))

    ordered = sorted(elements, key=lambda item: item.order)
    sentences: list[SentenceInfo] = []
    quantities: list[Quantity] = []
    multi_sentence_roles: list[str] = []
    global_index = 1
    for element in ordered:
        parts = element.sentences()
        if not parts:
            continue
        if len(parts) > 1:
            multi_sentence_roles.append(element.role)
            issues.append(Issue(
                code="abstract_role_multi_sentence", severity=SEVERITY_ERROR,
                subject=element.key,
                detail=(f"{ROLE_LABELS[element.role]}要素写成 {len(parts)} 句，"
                        "四要素必须各一句"),
                evidence=ARTIFACT_SENTENCES))
        for position, part in enumerate(parts, 1):
            sentence_quantities = quantities_in_text(
                part, role=element.role, section="abstract",
                sentence_index=global_index)
            quantities.extend(sentence_quantities)
            info = _sentence_info(
                index=global_index, section="abstract", role=element.role,
                text=part, sentence_index=position, cues=cues,
                allowed=ABSTRACT_ROLES, keywords=keywords,
                quantity_count=len(sentence_quantities))
            if info.effective_length > constraints.abstract_sentence_max_effective:
                issues.append(Issue(
                    code="abstract_sentence_too_long",
                    severity=SEVERITY_ERROR,
                    subject=f"{element.key}#{position}",
                    detail=(f"单句有效长度 {info.effective_length} 超过上限 "
                            f"{constraints.abstract_sentence_max_effective}"),
                    evidence=ARTIFACT_SENTENCES))
            if info.classified_role != element.role and info.cue_score <= 0.0:
                issues.append(Issue(
                    code="role_mismatch", severity=SEVERITY_WARNING,
                    subject=f"{element.key}#{position}",
                    detail=(f"{ROLE_LABELS[element.role]}句未命中该要素提示词，"
                            f"更像{ROLE_LABELS.get(info.classified_role, '未知')}"),
                    evidence=ARTIFACT_SENTENCES))
            sentences.append(info)
            global_index += 1

    if len(sentences) != len(ABSTRACT_ROLES):
        issues.append(Issue(
            code="abstract_sentence_count", severity=SEVERITY_ERROR,
            subject="abstract",
            detail=(f"摘要切分得到 {len(sentences)} 句，规格要求"
                    f" {len(ABSTRACT_ROLES)} 句"),
            evidence=ARTIFACT_SENTENCES))

    abstract_text = join_sentences([item.text for item in sentences])
    metrics = text_metrics(abstract_text)
    effective = metrics["effective_length"]
    if sentences and effective < constraints.abstract_min_effective:
        issues.append(Issue(
            code="abstract_too_short", severity=SEVERITY_ERROR,
            subject="abstract",
            detail=(f"摘要有效长度 {effective} 低于下限 "
                    f"{constraints.abstract_min_effective}"),
            evidence=ARTIFACT_MD))
    if sentences and effective > constraints.abstract_max_effective:
        issues.append(Issue(
            code="abstract_too_long", severity=SEVERITY_ERROR,
            subject="abstract",
            detail=(f"摘要有效长度 {effective} 高于上限 "
                    f"{constraints.abstract_max_effective}"),
            evidence=ARTIFACT_MD))

    coverage = keyword_coverage(keywords, abstract_text)
    if coverage["total"] and coverage["coverage"] < constraints.keyword_coverage_min:
        issues.append(Issue(
            code="abstract_keyword_coverage_low", severity=SEVERITY_ERROR,
            subject="keywords",
            detail=(f"关键词覆盖 {coverage['coverage']:.3f} 低于下限 "
                    f"{constraints.keyword_coverage_min:.3f}；缺 "
                    f"{coverage['missing']}"),
            evidence=ARTIFACT_STRUCTURE))

    duplicate_pairs = find_duplicate_pairs(
        [item.text for item in sentences], constraints.duplicate_threshold)
    for pair in duplicate_pairs:
        issues.append(Issue(
            code="element_redundant", severity=SEVERITY_ERROR,
            subject=f"abstract#{pair['left_index']}-{pair['right_index']}",
            detail=(f"两句相似度 {pair['similarity']:.3f} 达到重复阈值 "
                    f"{constraints.duplicate_threshold:.3f}"),
            evidence=ARTIFACT_SENTENCES))

    conflicts = find_quantity_conflicts(
        quantities, constraints.quantity_value_tolerance)
    for conflict in conflicts:
        issues.append(Issue(
            code=conflict["kind"], severity=SEVERITY_ERROR,
            subject=f"abstract.{conflict['metric']}",
            detail=(f"指标 {conflict['metric']}{conflict['unit']} 在两处要素中"
                    f"分别写作 {conflict['left']['text']} 与 "
                    f"{conflict['right']['text']}"),
            evidence=ARTIFACT_STRUCTURE))

    duplicate_max = max_pair_similarity([item.text for item in sentences])
    role_mismatch_total = sum(1 for item in sentences
                              if item.classified_role != item.role
                              and item.cue_score <= 0.0)
    stats = {
        "sentence_count": len(sentences),
        "expected_sentence_count": len(ABSTRACT_ROLES),
        "missing_roles": missing_roles,
        "multi_sentence_roles": multi_sentence_roles,
        "role_sequence": [item.role for item in sentences],
        "classified_sequence": [item.classified_role for item in sentences],
        "role_mismatch_total": role_mismatch_total,
        "chars": metrics["chars"],
        "effective_length": effective,
        "sentence_max_effective": max(
            (item.effective_length for item in sentences), default=0),
        "duplicate_max": round(duplicate_max, 6),
        "duplicate_pair_count": len(duplicate_pairs),
        "quantity_total": len(quantities),
        "conflict_total": len(conflicts),
        "keyword_coverage": coverage["coverage"],
        "keyword_coverage_detail": coverage,
        "keyword_hit_count": coverage["hit_count"],
        "keyword_total": coverage["total"],
    }
    return sentences, quantities, issues, stats


# ---------------------------------------------------------------------------
# 7. 引言三段式核对与贡献可追溯性
# ---------------------------------------------------------------------------


def _intro_groups(elements: Sequence[Element]) -> dict[str, list[Element]]:
    return {
        "importance": sorted([item for item in elements
                              if item.role == "importance"],
                             key=lambda item: item.order),
        "limitation": sorted([item for item in elements
                              if item.role in ("prior_work", "limitation")],
                             key=lambda item: item.order),
        "contribution": sorted([item for item in elements
                                if item.role == "contribution"],
                               key=lambda item: item.order),
    }


def contribution_linkage(abstract_sentences: Sequence[SentenceInfo],
                         contributions: Sequence[Element],
                         link_min: float) -> list[dict[str, Any]]:
    """每条贡献的内容词元有多少比例能在摘要（方法/结果/结论）中找到依据。"""
    reference = token_set(" ".join(item.text for item in abstract_sentences))
    rows: list[dict[str, Any]] = []
    for element in contributions:
        tokens = token_set(element.text)
        link = containment(tokens, reference)
        rows.append({
            "element_key": element.key,
            "token_count": len(tokens),
            "linkage": round(link, 6),
            "linked": bool(link >= link_min),
            "zero_link": bool(link <= 0.0),
        })
    return rows


def audit_intro(elements: Sequence[Element], constraints: ConstraintSet,
                abstract_sentences: Sequence[SentenceInfo],
                ) -> tuple[list[ParagraphInfo], list[Issue], dict[str, Any]]:
    """核对引言三段：齐全、长度、已有工作条数/引用、贡献条数与可追溯性。"""
    issues: list[Issue] = []
    groups = _intro_groups(elements)
    paragraphs: list[ParagraphInfo] = []
    for index, role in enumerate(INTRO_ROLES, 1):
        group = groups[role]
        sentences: list[str] = []
        for element in group:
            sentences.extend(element.sentences())
        text = join_sentences(sentences)
        metrics = text_metrics(text)
        paragraphs.append(ParagraphInfo(
            index=index,
            role=role,
            heading=PARAGRAPH_HEADINGS[role],
            sentences=sentences,
            text=text,
            chars=metrics["chars"],
            effective_length=metrics["effective_length"],
            element_keys=[item.key for item in group],
            citation_count=count_citations(text),
        ))
        if not group or not sentences:
            issues.append(Issue(
                code="intro_paragraph_missing", severity=SEVERITY_ERROR,
                subject=f"introduction.{role}",
                detail=f"引言缺少{ROLE_LABELS[role]}段落",
                evidence=ARTIFACT_MD))
            continue
        if metrics["effective_length"] < constraints.intro_min_paragraph_effective:
            issues.append(Issue(
                code="intro_paragraph_too_short", severity=SEVERITY_ERROR,
                subject=f"introduction.{role}",
                detail=(f"{ROLE_LABELS[role]}段有效长度 "
                        f"{metrics['effective_length']} 低于下限 "
                        f"{constraints.intro_min_paragraph_effective}"),
                evidence=ARTIFACT_MD))
        if metrics["effective_length"] > constraints.intro_max_paragraph_effective:
            issues.append(Issue(
                code="intro_paragraph_too_long", severity=SEVERITY_ERROR,
                subject=f"introduction.{role}",
                detail=(f"{ROLE_LABELS[role]}段有效长度 "
                        f"{metrics['effective_length']} 高于上限 "
                        f"{constraints.intro_max_paragraph_effective}"),
                evidence=ARTIFACT_MD))

    prior = [item for item in elements if item.role == "prior_work"]
    if len(prior) < constraints.min_prior_work:
        issues.append(Issue(
            code="prior_work_insufficient", severity=SEVERITY_ERROR,
            subject="introduction.prior_work",
            detail=(f"已有工作陈述 {len(prior)} 条，低于下限 "
                    f"{constraints.min_prior_work}"),
            evidence=ARTIFACT_ELEMENT_MAP))
    for element in prior:
        if count_citations(element.text) == 0:
            issues.append(Issue(
                code="prior_work_without_citation", severity=SEVERITY_WARNING,
                subject=element.key,
                detail="已有工作陈述没有引用标记（数值引用/键引用/作者-年份）",
                evidence=ARTIFACT_ELEMENT_MAP))

    contributions = [item for item in elements if item.role == "contribution"]
    if len(contributions) < constraints.min_contributions:
        issues.append(Issue(
            code="contribution_insufficient", severity=SEVERITY_ERROR,
            subject="introduction.contribution",
            detail=(f"贡献陈述 {len(contributions)} 条，低于下限 "
                    f"{constraints.min_contributions}"),
            evidence=ARTIFACT_ELEMENT_MAP))

    linkages = contribution_linkage(abstract_sentences, contributions,
                                    constraints.contribution_link_min)
    for row in linkages:
        if row["zero_link"]:
            issues.append(Issue(
                code="contribution_untraceable", severity=SEVERITY_ERROR,
                subject=row["element_key"],
                detail=("该贡献与摘要四要素没有任何共同词元，无法追溯依据"),
                evidence=ARTIFACT_STRUCTURE))
        elif not row["linked"]:
            issues.append(Issue(
                code="contribution_weakly_linked", severity=SEVERITY_WARNING,
                subject=row["element_key"],
                detail=(f"该贡献与摘要的词元联系 {row['linkage']:.3f} 低于 "
                        f"{constraints.contribution_link_min:.3f}"),
                evidence=ARTIFACT_STRUCTURE))

    rendered = sum(1 for item in paragraphs if item.sentences)
    links = [row["linkage"] for row in linkages]
    stats = {
        "paragraph_count": len(paragraphs),
        "rendered_paragraph_count": rendered,
        "missing_roles": [item.role for item in paragraphs if not item.sentences],
        "sentence_total": sum(len(item.sentences) for item in paragraphs),
        "prior_work_count": len(prior),
        "contribution_count": len(contributions),
        "citation_total": sum(item.citation_count for item in paragraphs),
        "linkages": linkages,
        "linked_contribution_count": sum(1 for row in linkages
                                        if row["linked"]),
        "link_min_observed": round(min(links), 6) if links else 0.0,
        "paragraph_effective_lengths": {item.role: item.effective_length
                                        for item in paragraphs},
    }
    return paragraphs, issues, stats


# ---------------------------------------------------------------------------
# 8. 约束实测表（每一行都可由 JSON 中的 measured 重算 ok/status）
# ---------------------------------------------------------------------------


def _constraint_row(name: str, scope: str, measured: float,
                    lower: float | None,
                    upper: float | None) -> dict[str, Any]:
    value = float(measured)
    low_ok = True if lower is None else value >= float(lower) - 1e-9
    high_ok = True if upper is None else value <= float(upper) + 1e-9
    if low_ok and high_ok:
        status = "ok"
    elif not low_ok:
        status = "below_lower"
    else:
        status = "above_upper"
    return {
        "constraint": name,
        "scope": scope,
        "lower": None if lower is None else round(float(lower), 6),
        "upper": None if upper is None else round(float(upper), 6),
        "measured": round(value, 6),
        "status": status,
        "ok": bool(low_ok and high_ok),
    }


def evaluate_constraints(constraints: ConstraintSet,
                         abstract_stats: Mapping[str, Any],
                         paragraphs: Sequence[ParagraphInfo],
                         intro_stats: Mapping[str, Any],
                         ) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    rows.append(_constraint_row(
        "abstract_sentence_count", "abstract",
        _as_int(abstract_stats.get("sentence_count"), 0),
        len(ABSTRACT_ROLES), len(ABSTRACT_ROLES)))
    rows.append(_constraint_row(
        "abstract_effective_length", "abstract",
        _as_int(abstract_stats.get("effective_length"), 0),
        constraints.abstract_min_effective,
        constraints.abstract_max_effective))
    rows.append(_constraint_row(
        "abstract_sentence_max_effective", "abstract",
        _as_int(abstract_stats.get("sentence_max_effective"), 0),
        0, constraints.abstract_sentence_max_effective))
    rows.append(_constraint_row(
        "abstract_keyword_coverage", "keywords",
        _as_float(abstract_stats.get("keyword_coverage"), 0.0),
        constraints.keyword_coverage_min, 1.0))
    rows.append(_constraint_row(
        "abstract_duplicate_similarity", "abstract",
        _as_float(abstract_stats.get("duplicate_max"), 0.0),
        0.0, constraints.duplicate_threshold))
    rows.append(_constraint_row(
        "abstract_quantity_conflict_count", "abstract",
        _as_int(abstract_stats.get("conflict_total"), 0), 0, 0))
    for paragraph in paragraphs:
        rows.append(_constraint_row(
            f"intro_paragraph_effective_length[{paragraph.role}]",
            paragraph.role, paragraph.effective_length,
            constraints.intro_min_paragraph_effective,
            constraints.intro_max_paragraph_effective))
    rows.append(_constraint_row(
        "intro_prior_work_count", "limitation",
        _as_int(intro_stats.get("prior_work_count"), 0),
        constraints.min_prior_work, None))
    rows.append(_constraint_row(
        "intro_contribution_count", "contribution",
        _as_int(intro_stats.get("contribution_count"), 0),
        constraints.min_contributions, None))
    rows.append(_constraint_row(
        "contribution_linkage_min", "contribution",
        _as_float(intro_stats.get("link_min_observed"), 0.0),
        constraints.contribution_link_min, 1.0))
    return rows


# ---------------------------------------------------------------------------
# 9. 上游 082 的可选读取与数字对齐
# ---------------------------------------------------------------------------


def _relative_to_root(path: _Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def _upstream_markdown(view: Any) -> tuple[_Path | None, str]:
    """在 082 产物旁找同名 Markdown 全文；找不到就返回原因，不猜内容。"""
    main = _Path(view.path)
    if main.is_file():
        for candidate in sorted(main.parent.glob("*.md")):
            if candidate.stem.startswith(main.stem) or main.stem in candidate.stem:
                return candidate, ""
        return None, "082 主产物为 PDF 且未找到同名 Markdown 全文"
    if main.is_dir():
        candidates = sorted(path for path in main.glob("*.md")
                            if path.is_file())
        if candidates:
            return candidates[0], ""
        return None, "082 目录内没有 Markdown 文件"
    return None, "082 产物路径不存在"


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读取 082 的 Markdown 全文；不可用只记录原因，绝不编造对齐结果。"""
    state: dict[str, Any] = {
        "available": False,
        "step": UPSTREAM_STEP,
        "label": UPSTREAM_LABEL,
        "path": "",
        "main_artifact": "",
        "chars": 0,
        "sha256": "",
        "reason": "",
        "text": "",
    }
    view = ctx.upstream(UPSTREAM_STEP, optional=True)
    if view is None:
        state["reason"] = "082 主产物不存在（可选输入，按不可用记录）"
        return state
    state["main_artifact"] = _relative_to_root(_Path(view.path))
    candidate, reason = _upstream_markdown(view)
    if candidate is None:
        state["reason"] = reason
        return state
    try:
        text = candidate.read_text(encoding=io.ENCODING)
    except (OSError, UnicodeDecodeError) as exc:
        state["reason"] = f"082 Markdown 读取失败：{exc}"
        return state
    state["available"] = True
    state["path"] = _relative_to_root(candidate)
    state["chars"] = len(text)
    state["sha256"] = sha256_text(text)
    state["text"] = text
    state["reason"] = "已读取 082 Markdown 全文用于数字对齐"
    return state


def align_upstream(state: Mapping[str, Any], elements: Sequence[Element],
                   keywords: Sequence[str]) -> dict[str, Any]:
    """数字对齐：摘要/引言里的每个数字是否出现在上游全文；找不到只提示。"""
    text = _as_str(state.get("text")) if state.get("available") else ""
    numbers: set[str] = set()
    for element in elements:
        body = CITATION_RE.sub(" ", element.text)
        for match in DIGIT_GROUP_RE.finditer(body):
            numbers.add(match.group(0))
    ordered = sorted(numbers)
    found = [item for item in ordered if item in text]
    missing = [item for item in ordered if item not in text]
    coverage = keyword_coverage(keywords, text) if text else {
        "keywords": list(keywords), "hits": [], "missing": list(keywords),
        "total": len(keywords), "hit_count": 0, "coverage": 0.0,
    }
    result = {key: value for key, value in state.items() if key != "text"}
    result.update({
        "number_total": len(ordered),
        "number_found": len(found) if text else 0,
        "numbers": ordered,
        "missing_numbers": missing if text else [],
        "keyword_total": coverage["total"],
        "keyword_found": coverage["hit_count"],
        "keyword_coverage": coverage["coverage"],
    })
    return result


# ---------------------------------------------------------------------------
# 10. 整包构建：把上述计算合成可渲染、可复核的 StructureBundle
# ---------------------------------------------------------------------------


def author_actions(bundle: StructureBundle) -> list[str]:
    """由实测问题推导"作者还要做什么"；程序不能替作者确认措辞。"""
    actions: list[str] = []
    errors = len(bundle.issues_by_severity(SEVERITY_ERROR))
    warnings = len(bundle.issues_by_severity(SEVERITY_WARNING))
    if errors:
        actions.append(f"先修复 {errors} 项阻断问题，再进入作者确认")
    if warnings:
        actions.append(f"复核 {warnings} 项提示项（角色判定/引用标记/上游数字）")
    actions.append("逐句确认摘要四要素的措辞与数值均由作者认可")
    actions.append("确认引言三段（重要性/局限/贡献）与目标期刊结构要求一致")
    actions.append("确认已有工作的引用编号与参考文献表一致")
    notes = _as_sequence(bundle.notes.get("notes"))
    for note in notes:
        text = _as_str(note).strip()
        if text:
            actions.append(f"作者附注：{text}")
    return actions


def _fingerprint_payload(manuscript: Mapping[str, Any],
                         constraints: ConstraintSet,
                         keywords: Sequence[str],
                         abstract_text: str,
                         intro_text: str,
                         elements: Sequence[Element],
                         issues: Sequence[Issue],
                         stats: Mapping[str, Any],
                         upstream: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "manuscript": {
            "title": _as_str(manuscript.get("title")),
            "venue": _as_str(manuscript.get("venue")),
            "language": _as_str(manuscript.get("language")),
            "version": _as_str(manuscript.get("version")),
        },
        "constraints": constraints.to_dict(),
        "keywords": list(keywords),
        "abstract_sha256": sha256_text(abstract_text),
        "introduction_sha256": sha256_text(intro_text),
        "elements": [{"key": item.key, "role": item.role,
                      "sha256": item.sha256()} for item in elements],
        "issues": [item.to_dict() for item in issues],
        "stats": dict(stats),
        "upstream_sha256": _as_str(upstream.get("sha256")),
        "upstream_available": bool(upstream.get("available")),
    }


def build_structure(parsed: ParsedInput, constraints: ConstraintSet,
                    cues: Mapping[str, Sequence[str]],
                    upstream_raw: Mapping[str, Any],
                    notes: Mapping[str, Any], *, mode: str,
                    generated_at: str) -> StructureBundle:
    """纯函数：输入解析结果 → 结构核对整包（不读写文件）。"""
    if len(parsed.abstract_elements) != len(ABSTRACT_ROLES):
        raise StructureBuildError(
            f"摘要要素应为 {len(ABSTRACT_ROLES)} 个，实际 "
            f"{len(parsed.abstract_elements)} 个")

    abstract_sentences, quantities, abstract_issues, abstract_stats = \
        audit_abstract(parsed.abstract_elements, constraints, cues,
                       parsed.keywords)
    paragraphs, intro_issues, intro_stats = audit_intro(
        parsed.intro_elements, constraints, abstract_sentences)

    issues: list[Issue] = list(abstract_issues) + list(intro_issues)
    upstream = align_upstream(upstream_raw, parsed.all_elements(),
                              parsed.keywords)
    if upstream.get("available"):
        for number in upstream.get("missing_numbers", [])[:20]:
            issues.append(Issue(
                code="upstream_number_missing", severity=SEVERITY_WARNING,
                subject=f"number:{number}",
                detail=("该数字未在 082 全文中出现，需确认是否尚未回填或写法不同"),
                evidence=ARTIFACT_STRUCTURE))
    else:
        issues.append(Issue(
            code="upstream_unavailable", severity=SEVERITY_INFO,
            subject=f"step:{UPSTREAM_STEP:03d}",
            detail=_as_str(upstream.get("reason")) or "上游不可用",
            evidence=ARTIFACT_STRUCTURE))
    if not notes.get("available"):
        issues.append(Issue(
            code="notes_unavailable", severity=SEVERITY_INFO,
            subject="author_notes",
            detail="未提供作者附注（可选输入），确认清单仅由实测结果推导",
            evidence=ARTIFACT_STRUCTURE))
    issues.sort(key=lambda item: item.sort_key())

    abstract_text = join_sentences([item.text for item in abstract_sentences])
    intro_text = join_sentences(
        [sentence for paragraph in paragraphs for sentence in paragraph.sentences])
    abstract_metrics = text_metrics(abstract_text)
    intro_metrics = text_metrics(intro_text)

    constraint_rows = evaluate_constraints(constraints, abstract_stats,
                                          paragraphs, intro_stats)
    stats: dict[str, Any] = {
        "element_total": len(parsed.all_elements()),
        "abstract_element_count": len(parsed.abstract_elements),
        "intro_element_count": len(parsed.intro_elements),
        "abstract_sentence_count": abstract_stats["sentence_count"],
        "abstract_chars": abstract_metrics["chars"],
        "abstract_effective_length": abstract_metrics["effective_length"],
        "abstract_sentence_max_effective":
            abstract_stats["sentence_max_effective"],
        "abstract_duplicate_max": abstract_stats["duplicate_max"],
        "abstract_role_mismatch_total": abstract_stats["role_mismatch_total"],
        "intro_paragraph_count": intro_stats["rendered_paragraph_count"],
        "intro_sentence_total": intro_stats["sentence_total"],
        "intro_chars": intro_metrics["chars"],
        "intro_effective_length": intro_metrics["effective_length"],
        "keyword_total": abstract_stats["keyword_total"],
        "keyword_hit_count": abstract_stats["keyword_hit_count"],
        "keyword_coverage": abstract_stats["keyword_coverage"],
        "prior_work_count": intro_stats["prior_work_count"],
        "contribution_count": intro_stats["contribution_count"],
        "linked_contribution_count": intro_stats["linked_contribution_count"],
        "contribution_link_min_observed": intro_stats["link_min_observed"],
        "citation_total": intro_stats["citation_total"],
        "quantity_total": abstract_stats["quantity_total"],
        "conflict_total": abstract_stats["conflict_total"],
        "constraint_total": len(constraint_rows),
        "constraint_failed": sum(1 for row in constraint_rows
                                 if not row.get("ok")),
        "upstream_available": bool(upstream.get("available")),
        "upstream_number_total": int(upstream.get("number_total", 0)),
        "upstream_number_found": int(upstream.get("number_found", 0)),
        "error_total": sum(1 for item in issues
                           if item.severity == SEVERITY_ERROR),
        "warning_total": sum(1 for item in issues
                             if item.severity == SEVERITY_WARNING),
        "info_total": sum(1 for item in issues
                          if item.severity == SEVERITY_INFO),
        "issue_total": len(issues),
    }
    payload = _fingerprint_payload(parsed.manuscript, constraints,
                                  parsed.keywords, abstract_text,
                                  intro_text, parsed.all_elements(),
                                  issues, stats, upstream)
    fingerprint = sha256_obj(payload)
    return StructureBundle(
        manuscript=dict(parsed.manuscript),
        constraints=constraints,
        keywords=list(parsed.keywords),
        cues={role: list(values) for role, values in cues.items()},
        elements=list(parsed.all_elements()),
        abstract_sentences=list(abstract_sentences),
        intro_paragraphs=list(paragraphs),
        abstract_text=abstract_text,
        intro_text=intro_text,
        quantities=list(quantities),
        issues=issues,
        stats=stats,
        constraint_rows=constraint_rows,
        keyword_coverage=dict(abstract_stats["keyword_coverage_detail"]),
        upstream=upstream,
        notes=dict(notes),
        mode=mode,
        generated_at=generated_at,
        fingerprint=fingerprint,
        fingerprint_payload=payload,
    )


# ---------------------------------------------------------------------------
# 11. 渲染：CSV 明细、Markdown 主产物、结构 JSON、核验记录
# ---------------------------------------------------------------------------


def element_rows(bundle: StructureBundle) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for element in bundle.elements:
        metrics = text_metrics(element.text)
        hit = [keyword for keyword in bundle.keywords
               if keyword_present(keyword, element.text)]
        rows.append({
            "element_key": element.key,
            "section": element.section,
            "role": element.role,
            "order": element.order,
            "paragraph": element.paragraph,
            "sentence_count": element.sentence_count(),
            "chars": metrics["chars"],
            "effective_length": metrics["effective_length"],
            "keywords_hit": "；".join(hit) if hit else "无",
            "citation_count": count_citations(element.text),
            "source": element.source,
            "sha256_12": element.sha256()[:12],
        })
    return rows


def _intro_sentence_rows(bundle: StructureBundle) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    index = len(bundle.abstract_sentences)
    for paragraph in bundle.intro_paragraphs:
        for position, text in enumerate(paragraph.sentences, 1):
            index += 1
            metrics = text_metrics(text)
            classified, scores, hits = classify_sentence(
                text, bundle.cues, INTRO_ROLES)
            rows.append({
                "index": index,
                "section": "introduction",
                "role": paragraph.role,
                "sentence_index": position,
                "classified_role": classified,
                "cue_score": f"{scores.get(paragraph.role, 0.0):.6f}",
                "cue_hits": "；".join(hits.get(paragraph.role, [])) or "无",
                "chars": metrics["chars"],
                "effective_length": metrics["effective_length"],
                "keyword_hits": "；".join(
                    keyword for keyword in bundle.keywords
                    if keyword_present(keyword, text)) or "无",
                "quantity_count": len(quantities_in_text(
                    text, role=paragraph.role, section="introduction",
                    sentence_index=index)),
                "sentence_sha256_12": sha256_text(text)[:12],
            })
    return rows


def sentence_rows(bundle: StructureBundle) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for sentence in bundle.abstract_sentences:
        rows.append({
            "index": sentence.index,
            "section": sentence.section,
            "role": sentence.role,
            "sentence_index": sentence.sentence_index,
            "classified_role": sentence.classified_role,
            "cue_score": f"{sentence.cue_score:.6f}",
            "cue_hits": "；".join(sentence.cue_hits) or "无",
            "chars": sentence.chars,
            "effective_length": sentence.effective_length,
            "keyword_hits": "；".join(sentence.keyword_hits) or "无",
            "quantity_count": sentence.quantity_count,
            "sentence_sha256_12": sha256_text(sentence.text)[:12],
        })
    rows.extend(_intro_sentence_rows(bundle))
    return rows


def issue_rows(bundle: StructureBundle) -> list[dict[str, Any]]:
    return [item.to_dict() for item in bundle.issues]


def _constraint_table(rows: Sequence[Mapping[str, Any]]) -> str:
    return io.markdown_table(
        ["约束", "范围", "下界", "上界", "实测", "状态"],
        [[row.get("constraint"), row.get("scope"),
          "" if row.get("lower") is None else row.get("lower"),
          "" if row.get("upper") is None else row.get("upper"),
          row.get("measured"),
          "通过" if row.get("ok") else row.get("status")]
         for row in rows])


def _issue_table(issues: Sequence[Issue]) -> str:
    return io.markdown_table(
        ["严重度", "代码", "对象", "说明"],
        [[item.severity, item.code, item.subject, item.detail]
         for item in issues])


def render_markdown(bundle: StructureBundle,
                    ctx: Any | None = None) -> str:
    """主产物：分节、可机器复读（HTML 注释标记）、不含任何新增研究句子。"""
    constraints = bundle.constraints
    stats = bundle.stats
    lines: list[str] = []

    def add(text: str = "") -> None:
        lines.append(text)

    add("# 步骤 083 · 摘要与引言（abstract_intro）")
    add()
    add("> 规格来源：`steps_data.py` num=83"
        "（职责：写摘要与引言：问题 / 别人做到哪 / 贡献）。")
    add("> 本文件由 `s083_abstract_intro.py` 依据输入要素组装并做结构核对生成；"
        "程序不新增研究句子或结论。")
    if bundle.mode == "selftest":
        add(f"> 材料性质：{SELFTEST_NOTICE}（自检产物，不是研究证据）。")
    else:
        add("> 材料性质：研究者录入的稿件要素；结论与措辞须作者确认。")
    title = _as_str(bundle.manuscript.get("title"))
    venue = _as_str(bundle.manuscript.get("venue"))
    if title:
        add(f"> 稿件题名：{title}")
    if venue:
        add(f"> 目标刊物/会议：{venue}")
    add(f"> 结构指纹（SHA-256 前 16 位）：`{bundle.fingerprint[:16]}`")
    add()

    # ---- 1. 摘要 ----
    add("## 1. 摘要（问题—方法—结果—结论四句）")
    add()
    add(f"有效长度 {stats['abstract_effective_length']}"
        f"（约束 {constraints.abstract_min_effective}-"
        f"{constraints.abstract_max_effective}），"
        f"句数 {stats['abstract_sentence_count']}/{len(ABSTRACT_ROLES)}，"
        f"关键词覆盖 {stats['keyword_coverage']:.3f}。")
    add()
    add(io.markdown_table(
        ["序号", "要素", "有效长度", "关键词命中", "角色判定", "提示词得分"],
        [[index, ROLE_LABELS.get(item.role, item.role), item.effective_length,
          "；".join(item.keyword_hits) or "无",
          ROLE_LABELS.get(item.classified_role, item.classified_role),
          f"{item.cue_score:.2f}"]
         for index, item in enumerate(bundle.abstract_sentences, 1)]))
    add("### 1.1 摘要正文")
    add()
    add(MD_ABSTRACT_BEGIN)
    for sentence in bundle.abstract_sentences:
        add(sentence.text)
    add(MD_ABSTRACT_END)
    add()
    add("### 1.2 关键词覆盖")
    add()
    coverage = bundle.keyword_coverage
    add(f"- 输入关键词：{'；'.join(bundle.keywords) if bundle.keywords else '未提供'}")
    add(f"- 命中 {coverage.get('hit_count', 0)}/"
        f"{coverage.get('total', 0)}，覆盖率 "
        f"{_as_float(coverage.get('coverage'), 0.0):.3f}"
        f"（下限 {constraints.keyword_coverage_min:.3f}）")
    missing = coverage.get("missing") or []
    if missing:
        add(f"- 未命中：{'；'.join(_as_str(item) for item in missing)}")
    add()
    add("### 1.3 摘要结构实测")
    add()
    abstract_rows = [row for row in bundle.constraint_rows
                     if _as_str(row.get("constraint")).startswith("abstract_")
                     or _as_str(row.get("constraint")) == "abstract_keyword_coverage"]
    add(_constraint_table(abstract_rows))
    add()

    # ---- 2. 引言 ----
    add("## 2. 引言（三段式：重要性—局限—贡献）")
    add()
    for offset, paragraph in enumerate(bundle.intro_paragraphs, 1):
        add(f"### 2.{offset} {paragraph.heading}"
            f"（{ROLE_LABELS.get(paragraph.role, paragraph.role)}）")
        add()
        add(_para_begin(paragraph.role))
        if paragraph.text:
            add(paragraph.text)
        add(_para_end(paragraph.role))
        add()
        add(f"> 有效长度 {paragraph.effective_length}；要素 "
            f"{'、'.join(paragraph.element_keys) if paragraph.element_keys else '无'}；"
            f"引用标记 {paragraph.citation_count} 处。")
        add()
    add("### 2.4 引言结构实测")
    add()
    intro_rows = [row for row in bundle.constraint_rows
                  if _as_str(row.get("constraint")).startswith("intro_")
                  or _as_str(row.get("constraint")).startswith(
                      "contribution_linkage")]
    add(_constraint_table(intro_rows))
    add()

    # ---- 3. 要素映射 ----
    add("## 3. 要素映射表（输入要素 → 句子 → 长度 → 哈希）")
    add()
    add(io.markdown_table(
        ["要素键", "角色", "段", "句数", "有效长度", "关键词", "引用数",
         "句子哈希前 12"],
        [[row["element_key"], ROLE_LABELS.get(row["role"], row["role"]),
          row["paragraph"], row["sentence_count"], row["effective_length"],
          row["keywords_hit"], row["citation_count"], row["sha256_12"]]
         for row in element_rows(bundle)]))
    add(f"逐句指标见 `{ARTIFACT_SENTENCES}`，完整要素表见 "
        f"`{ARTIFACT_ELEMENT_MAP}`。")
    add()

    # ---- 4. 问题清单 ----
    add("## 4. 问题清单（结构 / 重复 / 矛盾 / 追溯 / 上游）")
    add()
    add(f"阻断 {stats['error_total']} 项，提示 {stats['warning_total']} 项，"
        f"信息 {stats['info_total']} 项，合计 {stats['issue_total']} 项。"
        f"明细见 `{ARTIFACT_ISSUES}`。")
    add()
    if bundle.issues:
        add(_issue_table(bundle.issues))
    else:
        add("本次未发现结构问题。")
    add()

    # ---- 5. 约束实测 ----
    add("## 5. 约束参数与实测（可逐行复算）")
    add()
    add(_constraint_table(bundle.constraint_rows))
    add(f"约束统计：{stats['constraint_total']} 项，未通过 "
        f"{stats['constraint_failed']} 项。")
    add()

    # ---- 6. 上游与数据血缘 ----
    add("## 6. 上游 082 与数据来源")
    add()
    upstream = bundle.upstream
    if upstream.get("available"):
        add(io.markdown_table(
            ["项目", "值"],
            [["上游步骤", f"{UPSTREAM_STEP:03d} {UPSTREAM_LABEL}"],
             ["主产物", _as_str(upstream.get("main_artifact"))],
             ["对齐用 Markdown", _as_str(upstream.get("path"))],
             ["字符数", upstream.get("chars", 0)],
             ["SHA-256", _as_str(upstream.get("sha256"))],
             ["摘要/引言数字", f"{upstream.get('number_total', 0)} 个"],
             ["在上游命中", f"{upstream.get('number_found', 0)} 个"],
             ["未命中数字", "；".join(_as_str(item) for item in
                                     (upstream.get("missing_numbers") or []))
              or "无"]]))
    else:
        add(f"- 082 不可用：{_as_str(upstream.get('reason')) or '未读取'}")
        add("- 上游缺失不影响本步结构核对，但数字对齐一项按不可用记录。")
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
        add()

    # ---- 7. 作者确认 ----
    add("## 7. 作者确认清单（程序不能代替署名确认）")
    add()
    add("状态：待作者确认。以下条目由本次实测结果推导：")
    add()
    for action in author_actions(bundle):
        add(f"- [ ] {action}")
    if bundle.notes.get("available"):
        author = _as_str(bundle.notes.get("author"))
        if author:
            add(f"- 附注提供者：{author}")
    add()

    # ---- 8. 复现 ----
    add("## 8. 复现命令")
    add()
    add("```bash")
    add("python -m research_agent run 083 --selftest")
    add("python 083_abstract_intro/s083_abstract_intro.py --self-test")
    add("```")
    add()
    return "\n".join(lines)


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
    """从主产物中取回摘要正文与三段正文，供验收时独立复算。"""
    blocks = {"abstract": _extract_block(
        markdown, MD_ABSTRACT_BEGIN, MD_ABSTRACT_END)}
    for role in INTRO_ROLES:
        blocks[role] = _extract_block(markdown, _para_begin(role),
                                      _para_end(role))
    return blocks


def render_structure_payload(bundle: StructureBundle,
                             ctx: Any | None = None) -> dict[str, Any]:
    payload = bundle.to_dict()
    origins = list(getattr(ctx, "data_origins", []) or []) if ctx else []
    payload["provenance"] = {
        "input_name": INPUT_NAME,
        "notes_input_name": NOTES_INPUT_NAME,
        "mode": bundle.mode,
        "data_origins": origins,
    }
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "total": len(cases),
        "passed": sum(1 for case in cases if case.get("passed")),
        "failed": sum(1 for case in cases if not case.get("passed")),
        "cases": [dict(case) for case in cases],
    }


def verify_artifacts(store: Any, bundle: StructureBundle) -> dict[str, Any]:
    """从盘上产物重新解析，核对主产物与结构 JSON 是否与内存结果一致。"""
    record: dict[str, Any] = {
        "markdown_readable": False,
        "structure_readable": False,
        "abstract_matches_bundle": False,
        "paragraphs_match_bundle": False,
        "fingerprint_matches": False,
        "element_count_matches": False,
    }
    markdown = ""
    try:
        markdown = store.read_text(ARTIFACT_MD)
        record["markdown_readable"] = True
    except (FileNotFoundError, OSError, UnicodeDecodeError) as exc:
        record["markdown_error"] = f"{type(exc).__name__}: {exc}"
    blocks = parse_markdown_blocks(markdown)
    abstract_text = blocks.get("abstract", "")
    sentences = split_sentences(abstract_text)
    metrics = text_metrics(abstract_text)
    coverage = keyword_coverage(bundle.keywords, abstract_text)
    record.update({
        "abstract_sentences": sentences,
        "abstract_sentence_count": len(sentences),
        "abstract_effective_length": metrics["effective_length"],
        "abstract_keyword_coverage": coverage["coverage"],
        "abstract_matches_bundle": sentences == [
            item.text for item in bundle.abstract_sentences],
        "paragraph_effective_lengths": {
            role: text_metrics(blocks.get(role, ""))["effective_length"]
            for role in INTRO_ROLES
        },
        "paragraphs_match_bundle": all(
            text_metrics(blocks.get(item.role, ""))["effective_length"]
            == item.effective_length
            for item in bundle.intro_paragraphs),
    })
    try:
        data = io.read_json(store.resolve(ARTIFACT_STRUCTURE))
        record["structure_readable"] = isinstance(data, dict)
        if isinstance(data, dict):
            fingerprint = _as_str(data.get("fingerprint"))
            payload = data.get("fingerprint_payload")
            record["fingerprint_matches"] = bool(payload) and (
                sha256_obj(payload) == fingerprint == bundle.fingerprint)
            record["element_count_matches"] = (
                len(_as_sequence(data.get("elements"))) == len(bundle.elements))
            record["stored_error_total"] = _as_int(
                _as_mapping(data.get("stats")).get("error_total"), -1)
    except (FileNotFoundError, OSError, ValueError) as exc:
        record["structure_error"] = f"{type(exc).__name__}: {exc}"
    return record


def render_verification_payload(bundle: StructureBundle, ctx: Any,
                                artifact_records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "mode": ctx.mode,
        "generated_at": io.utc_now_iso(),
        "requires_human": True,
        "status": "pending_author_review",
        "artifacts": [dict(item) for item in artifact_records],
        "recomputed_from_artifacts": dict(recomputed),
        "structure": {
            "abstract_sentence_count":
                bundle.stats["abstract_sentence_count"],
            "abstract_effective_length":
                bundle.stats["abstract_effective_length"],
            "intro_paragraph_count": bundle.stats["intro_paragraph_count"],
            "keyword_coverage": bundle.stats["keyword_coverage"],
            "prior_work_count": bundle.stats["prior_work_count"],
            "contribution_count": bundle.stats["contribution_count"],
            "issue_total": bundle.stats["issue_total"],
            "error_total": bundle.stats["error_total"],
            "warning_total": bundle.stats["warning_total"],
        },
        "upstream": bundle.upstream,
        "notes": bundle.notes,
        "fingerprint": bundle.fingerprint,
    }


# ---------------------------------------------------------------------------
# 12. 输入装载（必需输入 + 可选附注 + 可选上游）
# ---------------------------------------------------------------------------


def load_payload(ctx: Any) -> dict[str, Any]:
    data = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(data, Mapping):
        raise AbstractSchemaError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，收到 {type(data).__name__}")
    return dict(data)


def load_notes(ctx: Any) -> dict[str, Any]:
    data = ctx.optional_input(NOTES_INPUT_NAME, kind="json")
    if data is None:
        return {"available": False, "author": "", "notes": [], "notice": ""}
    if not isinstance(data, Mapping):
        raise AbstractSchemaError(
            f"输入 {NOTES_INPUT_NAME} 必须是 JSON 对象，收到 "
            f"{type(data).__name__}")
    return parse_notes(data)


# ---------------------------------------------------------------------------
# 13. 内嵌自测夹具（合成材料，仅用于验证代码路径）与自测
# ---------------------------------------------------------------------------


def _selftest_payload() -> dict[str, Any]:
    """构造自检输入：四要素 + 三段式 + 关键词 + 篇幅约束（全部合成）。

    四句先赋值给局部变量，再按槽位装入字典；这样"要素 → 文本"的映射在
    代码里显式可读，也避免把整句结论写成字典字面量。
    """
    problem_sentence = (
        "医学影像分割是临床辅助诊断的关键环节，但逐像素标注稀缺"
        "且成本高，使全监督流程在真实科室中难以稳定落地。")
    method_sentence = (
        "本文构建半监督分割框架，采用一致性正则与伪标签筛选，"
        "并在训练中引入不确定性估计以抑制噪声累积。")
    result_sentence = (
        "在三个合成数据集上，分割一致性指标的均值达到 0.83，"
        "标注比例降至一成时仍保持稳定。")
    conclusion_sentence = (
        "因此，该框架在标注稀缺场景具备可用性，其训练结构与"
        "评测口径可复现，便于后续复核。")
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "manuscript": {
            "title": "合成自检：半监督分割流程的摘要与引言",
            "venue": "自检用虚拟投稿模板",
            "language": "zh",
            "version": "v1",
        },
        "abstract": {
            "problem": problem_sentence,
            "method": method_sentence,
            "result": result_sentence,
            "conclusion": conclusion_sentence,
        },
        "introduction": {
            "importance": "医学影像分割是临床辅助诊断的基础环节，其质量影响后续"
                          "判读流程。在标注资源有限的机构中，可复现的分割流程"
                          "具有明确的现实需求。",
            "prior_work": [
                "已有全监督分割工作依赖大规模像素级标注，在标注稀缺时性能"
                "波动明显 [1]。",
                "部分半监督工作引入一致性正则，但对伪标签噪声的抑制仍不"
                "充分 [2]。",
            ],
            "limitation": "这些工作多在同一数据分布内评测，跨中心迁移与标注预算"
                          "变化下的稳定性仍缺少系统比较。",
            "contribution": [
                "本文构建半监督分割框架，将一致性正则与不确定性筛选结合，"
                "形成可复现的训练流程。",
                "本文报告标注比例变化下的分割一致性走势，并公开训练配置与"
                "评测脚本以保证结果可复核。",
            ],
        },
        "keywords": ["半监督分割", "标注稀缺", "一致性正则"],
        "constraints": {
            "abstract_min_effective": 130,
            "abstract_max_effective": 360,
            "abstract_sentence_max_effective": 120,
            "intro_min_paragraph_effective": 50,
            "intro_max_paragraph_effective": 480,
            "min_prior_work": 2,
            "min_contributions": 2,
            "keyword_coverage_min": 0.6,
            "duplicate_threshold": 0.6,
            "contribution_link_min": 0.15,
            "quantity_value_tolerance": 0.0,
        },
    }


def _clone(payload: Mapping[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(payload, ensure_ascii=False))


def _bundle_from(payload: Mapping[str, Any], *,
                 constraints: ConstraintSet | None = None,
                 cues: Mapping[str, Sequence[str]] | None = None,
                 notes: Mapping[str, Any] | None = None,
                 upstream: Mapping[str, Any] | None = None,
                 mode: str = "selftest",
                 generated_at: str = "2026-01-01T00:00:00+00:00",
                 ) -> StructureBundle:
    parsed = parse_payload(payload)
    active_constraints = constraints or parse_constraints(
        payload.get("constraints"))
    active_cues = cues if cues is not None else parse_cues(
        payload.get("role_cues"))
    active_notes = notes if notes is not None else {
        "available": False, "author": "", "notes": [], "notice": ""}
    active_upstream = upstream if upstream is not None else {
        "available": False, "step": UPSTREAM_STEP, "path": "",
        "main_artifact": "", "chars": 0, "sha256": "",
        "reason": "自测未提供上游产物", "number_total": 0,
        "number_found": 0, "numbers": [], "missing_numbers": [],
        "keyword_total": 0, "keyword_found": 0, "keyword_coverage": 0.0,
    }
    return build_structure(parsed, active_constraints, active_cues,
                           active_upstream, active_notes, mode=mode,
                           generated_at=generated_at)


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个自测用例；tolerance>0 时按数值容差比较。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _raises(exc_type: type[BaseException], func: Any, *args: Any,
            **kwargs: Any) -> dict[str, Any]:
    """断言某个调用会抛出指定异常；不抛或抛错类型都算失败。"""
    label = getattr(func, "__name__", "call")
    try:
        func(*args, **kwargs)
    except exc_type:
        return {"name": f"raises_{exc_type.__name__}_{label}", "passed": True,
                "actual": exc_type.__name__, "expected": exc_type.__name__}
    except BaseException as exc:  # noqa: BLE001
        return {"name": f"raises_{exc_type.__name__}_{label}", "passed": False,
                "actual": type(exc).__name__, "expected": exc_type.__name__}
    return {"name": f"raises_{exc_type.__name__}_{label}", "passed": False,
            "actual": "no exception", "expected": exc_type.__name__}


def self_test() -> list[dict[str, Any]]:
    """确定性自测：文本内核、模型往返、结构判定、坏分支、渲染与指纹。"""
    cases: list[dict[str, Any]] = []
    base = _selftest_payload()
    banner = _bundle_from(base)
    constraints = parse_constraints(base["constraints"])

    # ---- 规格常量 ----
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_matches_spec", ARTIFACT_MD,
                       spec_of(STEP_NUM).artifact_rel))
    cases.append(_case("abstract_roles_four", len(ABSTRACT_ROLES), 4))
    cases.append(_case("intro_roles_three", len(INTRO_ROLES), 3))
    cases.append(_case("severity_order_error_first",
                       sorted([SEVERITY_INFO, SEVERITY_ERROR, SEVERITY_WARNING],
                              key=lambda item: SEVERITY_ORDER[item]),
                       [SEVERITY_ERROR, SEVERITY_WARNING, SEVERITY_INFO]))

    # ---- 文本内核（含已知参考值） ----
    cases.append(_case("normalize_space_collapses",
                       normalize_space("  a \n\t b "), "a b"))
    cases.append(_case("fold_width_fullwidth", fold_width("ＡＢＣ１２３"),
                       "ABC123"))
    cases.append(_case("split_sentences_chinese",
                       len(split_sentences("第一句。第二句！第三句？")), 3))
    cases.append(_case("split_sentences_english",
                       len(split_sentences("Hello world. How are you?")), 2))
    cases.append(_case("split_sentences_no_terminator",
                       split_sentences("没有句末标点"), ["没有句末标点"]))
    cases.append(_case("split_sentences_empty", split_sentences(""), []))
    cases.append(_case("split_sentences_decimal",
                       len(split_sentences("保持 3.5 倍。下一句。")), 2))
    cases.append(_case("split_sentences_quoted",
                       len(split_sentences("他说：“好。”然后离开。")), 2))
    cases.append(_case("text_metrics_effective_known",
                       text_metrics("本文方法在 3 个数据集上达到 0.83。")[
                           "effective_length"], 14))
    cases.append(_case("text_metrics_cjk_known",
                       text_metrics("本文方法在 3 个数据集上达到 0.83。")[
                           "cjk"], 12))
    cases.append(_case("text_metrics_latin_known",
                       text_metrics("Dice 0.83")["latin_words"], 1))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"),
                       3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_same", levenshtein("深度学习", "深度学习"),
                       0))
    cases.append(_case("sequence_ratio_one_edit",
                       round(sequence_ratio("abcd", "abce"), 6), 0.75))
    cases.append(_case("jaccard_identical",
                       jaccard({"a", "b"}, {"a", "b"}), 1.0))
    cases.append(_case("jaccard_disjoint", jaccard({"a"}, {"b"}), 0.0))
    cases.append(_case("jaccard_both_empty", jaccard(set(), set()), 1.0))
    cases.append(_case("tokenize_cjk_bigrams",
                       tokenize_content("分割一致性"),
                       ["分割", "割一", "一致", "致性"]))
    cases.append(_case("tokenize_latin_stopwords",
                       tokenize_content("the Dice score"), ["dice", "score"]))
    cases.append(_case("normalize_metric_strips_tail",
                       normalize_metric("均值达到"), "均值"))
    cases.append(_case("normalize_metric_strips_direction",
                       normalize_metric("均值提高"), "均值"))
    cases.append(_case("ensure_terminator_adds",
                       ensure_terminator("没有标点"), "没有标点。"))
    cases.append(_case("ensure_terminator_keeps", ensure_terminator("已有标点。"),
                       "已有标点。"))
    cases.append(_case("join_sentences_chinese",
                       join_sentences(["甲。", "乙"]), "甲。乙。"))
    cases.append(_case("count_citations_numeric",
                       count_citations("已有工作 [1,2] 与 [@key] 及 (Smith, 2020)"),
                       3))

    # ---- 数量陈述与矛盾判定 ----
    quantity = quantities_in_text("分割均值达到 0.83。", role="result",
                                  section="abstract", sentence_index=1)
    cases.append(_case("quantity_value_known",
                       round(quantity[0].value, 6) if quantity else None, 0.83))
    cases.append(_case("quantity_metric_known",
                       quantity[0].metric if quantity else "", "分割均值"))
    cases.append(_case("quantity_range_high",
                       quantities_in_text("提升 3-5 个百分点。", role="result",
                                          section="abstract",
                                          sentence_index=1)[0].high, 5.0))
    cases.append(_case("quantity_direction_sign",
                       quantities_in_text("标注比例降低 5 个百分点。",
                                          role="result", section="abstract",
                                          sentence_index=1)[0].sign, -1))
    direction_payload = _clone(base)
    direction_payload["abstract"]["method"] = "分割均值提高 0.5。"
    direction_payload["abstract"]["result"] = "分割均值降低 0.6。"
    direction_bundle = _bundle_from(direction_payload)
    cases.append(_case("direction_conflict_detected",
                       "direction_conflict" in {item.code
                                                for item in direction_bundle.issues},
                       True))

    # ---- 数据模型往返 ----
    element = Element(key="abstract.problem", section="abstract",
                      role="problem", text="一句合成陈述。", order=0,
                      paragraph=0, source="input.abstract")
    cases.append(_case("element_roundtrip",
                       Element.from_dict(element.to_dict()).to_dict(),
                       element.to_dict()))
    sentence = SentenceInfo(index=1, section="abstract", role="problem",
                            text="一句合成陈述。", sentence_index=1, chars=9,
                            cjk=7, latin_words=0, digit_groups=0,
                            effective_length=7, keyword_hits=["合成"],
                            cue_hits=["问题"], cue_score=1.0,
                            classified_role="problem", quantity_count=0)
    cases.append(_case("sentence_roundtrip",
                       SentenceInfo.from_dict(sentence.to_dict()).to_dict(),
                       sentence.to_dict()))
    paragraph = ParagraphInfo(index=1, role="importance", heading="研究重要性",
                              sentences=["甲。", "乙。"], text="甲。乙。",
                              chars=6, effective_length=4,
                              element_keys=["introduction.importance"],
                              citation_count=0)
    cases.append(_case("paragraph_roundtrip",
                       ParagraphInfo.from_dict(paragraph.to_dict()).to_dict(),
                       paragraph.to_dict()))
    issue = Issue(code="abstract_too_long", severity=SEVERITY_ERROR,
                  subject="abstract", detail="长度超限",
                  evidence=ARTIFACT_MD)
    cases.append(_case("issue_roundtrip",
                       Issue.from_dict(issue.to_dict()).to_dict(),
                       issue.to_dict()))
    cases.append(_case("constraint_roundtrip",
                       ConstraintSet.from_dict(
                           constraints.to_dict()).to_dict(),
                       constraints.to_dict()))
    cases.append(_case("quantity_roundtrip",
                       Quantity.from_dict(quantity[0].to_dict()).to_dict(),
                       quantity[0].to_dict()))
    cases.append(_case("parsed_roundtrip",
                       ParsedInput.from_dict(
                           parse_payload(base).to_dict()).to_dict(),
                       parse_payload(base).to_dict()))

    # ---- 输入解析与约束 ----
    cases.append(_case("parse_abstract_element_count",
                       len(parse_payload(base).abstract_elements), 4))
    cases.append(_raises(AbstractSchemaError, parse_payload,
                         {key: value for key, value in base.items()
                          if key != "abstract"}))
    missing_problem = _clone(base)
    del missing_problem["abstract"]["problem"]
    cases.append(_raises(AbstractSchemaError, parse_payload, missing_problem))
    contribution_text = _clone(base)
    contribution_text["introduction"]["contribution"] = "贡献甲。贡献乙。"
    cases.append(_case(
        "parse_contribution_string_split",
        len([item for item in parse_payload(contribution_text).intro_elements
             if item.role == "contribution"]), 2))
    cases.append(_case("constraints_default_sentence_count",
                       ConstraintSet.from_dict({}).to_dict()[
                           "abstract_sentence_count"], 4))
    cases.append(_raises(ConstraintError, ConstraintSet.from_dict,
                         {"abstract_min_effective": 300,
                          "abstract_max_effective": 100}))
    cases.append(_raises(ConstraintError, ConstraintSet.from_dict,
                         {"abstract_sentence_count": 5}))
    cases.append(_case("cues_override_applied",
                       parse_cues({"problem": ["稀缺"]})["problem"], ["稀缺"]))
    cases.append(_raises(ConstraintError, parse_cues, {"problem": []}))

    # ---- 角色判定 ----
    cue_map = parse_cues({})
    cases.append(_case("classify_method_sentence",
                       classify_sentence(base["abstract"]["method"], cue_map,
                                         ABSTRACT_ROLES)[0], "method"))
    cases.append(_case("classify_conclusion_sentence",
                       classify_sentence(base["abstract"]["conclusion"],
                                         cue_map, ABSTRACT_ROLES)[0],
                       "conclusion"))
    cases.append(_case("classify_result_sentence",
                       classify_sentence(base["abstract"]["result"], cue_map,
                                         ABSTRACT_ROLES)[0], "result"))
    mismatch_payload = _clone(base)
    mismatch_payload["abstract"]["problem"] = "样本来自多个中心的公开数据。"
    mismatch_bundle = _bundle_from(mismatch_payload)
    cases.append(_case("role_mismatch_warning",
                       "role_mismatch" in {item.code
                                           for item in mismatch_bundle.issues},
                       True))

    # ---- 正常分支 ----
    cases.append(_case("good_bundle_error_total",
                       banner.stats["error_total"], 0))
    cases.append(_case("good_bundle_sentence_count",
                       banner.stats["abstract_sentence_count"], 4))
    cases.append(_case("good_bundle_role_sequence",
                       [item.role for item in banner.abstract_sentences],
                       ["problem", "method", "result", "conclusion"]))
    cases.append(_case("good_bundle_keyword_coverage",
                       round(banner.stats["keyword_coverage"], 6), 1.0))
    cases.append(_case("good_bundle_paragraph_count",
                       banner.stats["intro_paragraph_count"], 3))
    cases.append(_case("good_bundle_prior_work_count",
                       banner.stats["prior_work_count"], 2))
    cases.append(_case("good_bundle_contribution_count",
                       banner.stats["contribution_count"], 2))
    cases.append(_case("good_bundle_all_constraints_ok",
                       all(row["ok"] for row in banner.constraint_rows), True))
    cases.append(_case("good_bundle_issue_severities",
                       all(item.severity != SEVERITY_ERROR
                           for item in banner.issues), True))

    # ---- 坏分支：缺句 / 多句 / 超长 / 覆盖不足 ----
    multi_payload = _clone(base)
    multi_payload["abstract"]["method"] = (
        multi_payload["abstract"]["method"] + "另外，流程还包括数据增强。")
    multi_bundle = _bundle_from(multi_payload)
    cases.append(_case("multi_sentence_role_detected",
                       "abstract_role_multi_sentence" in {
                           item.code for item in multi_bundle.issues}, True))
    cases.append(_case("multi_sentence_count_five",
                       multi_bundle.stats["abstract_sentence_count"], 5))

    short_payload = _clone(base)
    for role in ABSTRACT_ROLES:
        short_payload["abstract"][role] = "短句甲。"
    short_bundle = _bundle_from(short_payload)
    cases.append(_case("short_abstract_detected",
                       "abstract_too_short" in {item.code
                                                for item in short_bundle.issues},
                       True))

    long_constraints = parse_constraints(base["constraints"])
    long_constraints.abstract_min_effective = 10
    long_constraints.abstract_max_effective = 100
    long_constraints.validate()
    long_bundle = _bundle_from(base, constraints=long_constraints)
    cases.append(_case("long_abstract_detected",
                       "abstract_too_long" in {item.code
                                               for item in long_bundle.issues},
                       True))

    low_keyword_payload = _clone(base)
    low_keyword_payload["keywords"] = ["跨中心泛化", "外部验证队列"]
    low_keyword_bundle = _bundle_from(low_keyword_payload)
    cases.append(_case("keyword_coverage_low_detected",
                       "abstract_keyword_coverage_low" in {
                           item.code for item in low_keyword_bundle.issues},
                       True))

    # ---- 坏分支：重复 / 数值矛盾 ----
    duplicate_payload = _clone(base)
    duplicate_payload["abstract"]["conclusion"] = (
        duplicate_payload["abstract"]["method"])
    duplicate_bundle = _bundle_from(duplicate_payload)
    cases.append(_case("element_redundant_detected",
                       "element_redundant" in {item.code
                                               for item in duplicate_bundle.issues},
                       True))
    cases.append(_case("duplicate_similarity_one",
                       duplicate_bundle.stats["abstract_duplicate_max"], 1.0))

    numeric_payload = _clone(base)
    numeric_payload["abstract"]["method"] = "分割一致性均值达到 0.5。"
    numeric_payload["abstract"]["result"] = "分割一致性均值达到 0.7。"
    numeric_bundle = _bundle_from(numeric_payload)
    cases.append(_case("numeric_conflict_detected",
                       "numeric_conflict" in {item.code
                                              for item in numeric_bundle.issues},
                       True))

    # ---- 坏分支：引言缺段 / 条数不足 / 贡献不可追溯 ----
    parsed_base = parse_payload(base)
    without_limitation = [item for item in parsed_base.intro_elements
                          if item.role not in ("prior_work", "limitation")]
    paragraphs, intro_issues, intro_stats = audit_intro(
        without_limitation, constraints, banner.abstract_sentences)
    cases.append(_case("intro_missing_paragraph_detected",
                       "intro_paragraph_missing" in {item.code
                                                     for item in intro_issues},
                       True))
    cases.append(_case("intro_missing_paragraph_length",
                       intro_stats["rendered_paragraph_count"], 2))

    one_prior = _clone(base)
    one_prior["introduction"]["prior_work"] = [
        "已有工作只给出一条 [1]。"]
    one_prior_bundle = _bundle_from(one_prior)
    cases.append(_case("prior_work_insufficient_detected",
                       "prior_work_insufficient" in {
                           item.code for item in one_prior_bundle.issues},
                       True))

    untraceable = _clone(base)
    untraceable["introduction"]["contribution"] = [
        "量子芯片封装需要新型键合材料与低温工艺。",
        "该封装工艺的良率评估依赖新的测试结构。"]
    untraceable_bundle = _bundle_from(untraceable)
    cases.append(_case("contribution_untraceable_detected",
                       "contribution_untraceable" in {
                           item.code for item in untraceable_bundle.issues},
                       True))

    strict_constraints = parse_constraints(base["constraints"])
    strict_constraints.contribution_link_min = 0.9
    strict_constraints.validate()
    strict_bundle = _bundle_from(base, constraints=strict_constraints)
    cases.append(_case("contribution_weakly_linked_detected",
                       "contribution_weakly_linked" in {
                           item.code for item in strict_bundle.issues}, True))

    long_paragraph_constraints = parse_constraints(base["constraints"])
    long_paragraph_constraints.intro_min_paragraph_effective = 5
    long_paragraph_constraints.intro_max_paragraph_effective = 30
    long_paragraph_constraints.validate()
    long_paragraph_bundle = _bundle_from(
        base, constraints=long_paragraph_constraints)
    cases.append(_case("intro_paragraph_too_long_detected",
                       "intro_paragraph_too_long" in {
                           item.code for item in long_paragraph_bundle.issues},
                       True))

    # ---- 渲染与复读 ----
    markdown = render_markdown(banner)
    cases.append(_case("markdown_has_abstract_section",
                       "## 1. 摘要" in markdown, True))
    cases.append(_case("markdown_has_intro_section",
                       "## 2. 引言" in markdown, True))
    cases.append(_case("markdown_has_author_gate",
                       "## 7. 作者确认清单" in markdown, True))
    cases.append(_case("markdown_lists_issues",
                       f"`{ARTIFACT_ISSUES}`" in markdown, True))
    blocks = parse_markdown_blocks(markdown)
    cases.append(_case("markdown_abstract_block_sentences",
                       len(split_sentences(blocks["abstract"])), 4))
    cases.append(_case("markdown_abstract_matches_bundle",
                       split_sentences(blocks["abstract"]),
                       [item.text for item in banner.abstract_sentences]))
    cases.append(_case("markdown_paragraph_lengths_match",
                       {role: text_metrics(blocks[role])["effective_length"]
                        for role in INTRO_ROLES},
                       {item.role: item.effective_length
                        for item in banner.intro_paragraphs}))
    cases.append(_case("markdown_has_provenance_section",
                       "## 6. 上游 082 与数据来源" in markdown, True))

    cases.append(_case("element_rows_count", len(element_rows(banner)), 10))
    cases.append(_case("sentence_rows_count", len(sentence_rows(banner)), 11))
    cases.append(_case("issue_rows_match_bundle",
                       len(issue_rows(banner)), len(banner.issues)))
    cases.append(_case("issue_rows_sorted",
                       [SEVERITY_ORDER[item.severity] for item in banner.issues]
                       == sorted(SEVERITY_ORDER[item.severity]
                                 for item in banner.issues), True))
    cases.append(_case("author_actions_nonempty",
                       len(author_actions(banner)) >= 3, True))
    cases.append(_case("author_actions_mentions_confirm",
                       any("确认" in action
                           for action in author_actions(banner)), True))

    # ---- 指纹与整包往返 ----
    repeat = _bundle_from(base)
    cases.append(_case("fingerprint_reproducible",
                       repeat.fingerprint, banner.fingerprint))
    cases.append(_case("fingerprint_matches_payload",
                       sha256_obj(banner.fingerprint_payload),
                       banner.fingerprint))
    cases.append(_case("bundle_roundtrip",
                       StructureBundle.from_dict(
                           banner.to_dict()).to_dict(),
                       banner.to_dict()))
    cases.append(_case("structure_payload_has_author_gate",
                       banner.to_dict()["author_gate"]["status"],
                       "pending_author_review"))
    sample_cases = [
        {"name": "case_a", "passed": True},
        {"name": "case_b", "passed": False},
        {"name": "case_c", "passed": True},
    ]
    sample_payload = render_self_test_payload(sample_cases)
    cases.append(_case(
        "self_test_payload_counts",
        (sample_payload["total"], sample_payload["passed"],
         sample_payload["failed"]),
        (3, 2, 1)))

    constraint_names = {row["constraint"] for row in banner.constraint_rows}
    cases.append(_case("constraint_names_complete",
                       {"abstract_sentence_count", "abstract_effective_length",
                        "intro_prior_work_count", "intro_contribution_count",
                        "contribution_linkage_min"} <= constraint_names, True))

    broken = ParsedInput(
        manuscript=parsed_base.manuscript,
        abstract_elements=parsed_base.abstract_elements[:3],
        intro_elements=parsed_base.intro_elements,
        keywords=parsed_base.keywords,
        constraints_raw={}, cues_raw={}, citation_marks=0)
    cases.append(_raises(StructureBuildError, build_structure, broken,
                         constraints, cue_map,
                         {"available": False, "reason": "自测"},
                         {"available": False, "notes": []},
                         mode="selftest", generated_at="2026-01-01"))
    return cases


# ---------------------------------------------------------------------------
# 14. 步骤类：装载 → 结构核对 → 写产物 → 验收断言
# ---------------------------------------------------------------------------


def text_contains(haystack: str, needle: str) -> bool:
    """归一化后判断一段文字是否出现在另一段文字中（不受空格/全角影响）。"""
    target = normalize_for_match(needle)
    if not target:
        return False
    return target in normalize_for_match(haystack)


def recompute_constraint(row: Mapping[str, Any]) -> tuple[bool, str]:
    """由 measured / lower / upper 重算约束是否通过及其状态字。"""
    measured = _as_float(row.get("measured"), 0.0)
    lower_raw = row.get("lower")
    upper_raw = row.get("upper")
    lower = None if lower_raw is None else _as_float(lower_raw, 0.0)
    upper = None if upper_raw is None else _as_float(upper_raw, 0.0)
    low_ok = True if lower is None else measured >= lower - 1e-9
    high_ok = True if upper is None else measured <= upper + 1e-9
    if low_ok and high_ok:
        status = "ok"
    elif not low_ok:
        status = "below_lower"
    else:
        status = "above_upper"
    return bool(low_ok and high_ok), status


class Step083(Step):
    SPEC_NUM = 83
    # 产出的是要署名的文字：程序只能核结构，"是否认可措辞与结论"必须作者确认。
    requires_human = True
    description = ("摘要与引言结构核对：四要素各一句（问题/方法/结果/结论）、"
                   "引言三段式（重要性/局限/贡献）、段落与句长约束、"
                   "要素重复与数量矛盾、关键词覆盖、贡献可追溯性、上游数字对齐")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.parsed: ParsedInput | None = None
        self.bundle: StructureBundle | None = None
        self.notes: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        self.ctx.event("load_input", name=INPUT_NAME)
        payload = load_payload(self.ctx)
        self.payload = payload
        parsed = parse_payload(payload)
        self.parsed = parsed
        constraints = parse_constraints(payload.get("constraints"))
        cues = parse_cues(payload.get("role_cues"))
        notes = load_notes(self.ctx)
        self.notes = notes
        upstream = read_upstream(self.ctx)
        self.bundle = build_structure(
            parsed, constraints, cues, upstream, notes,
            mode=self.ctx.mode, generated_at=io.utc_now_iso())
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        bundle = self.bundle
        if bundle is None:
            raise StructureBuildError("结构结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []

        written.append(store.write_csv(ARTIFACT_ELEMENT_MAP,
                                       element_rows(bundle), ELEMENT_FIELDS))
        written.append(store.write_csv(ARTIFACT_SENTENCES,
                                       sentence_rows(bundle), SENTENCE_FIELDS))
        written.append(store.write_csv(ARTIFACT_ISSUES, issue_rows(bundle),
                                       ISSUE_FIELDS))
        written.append(store.write_json(
            ARTIFACT_STRUCTURE, render_structure_payload(bundle, self.ctx)))
        markdown = render_markdown(bundle, self.ctx)
        written.append(store.write_text(ARTIFACT_MD, markdown))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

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
            render_verification_payload(bundle, self.ctx, records, recomputed)))

        stats = bundle.stats
        return self.ctx.result(
            artifacts=written,
            metrics={
                "abstract_sentence_count":
                    stats["abstract_sentence_count"],
                "abstract_effective_length":
                    stats["abstract_effective_length"],
                "abstract_duplicate_max": stats["abstract_duplicate_max"],
                "keyword_coverage": stats["keyword_coverage"],
                "intro_paragraph_count": stats["intro_paragraph_count"],
                "prior_work_count": stats["prior_work_count"],
                "contribution_count": stats["contribution_count"],
                "linked_contribution_count":
                    stats["linked_contribution_count"],
                "contribution_link_min_observed":
                    stats["contribution_link_min_observed"],
                "quantity_total": stats["quantity_total"],
                "conflict_total": stats["conflict_total"],
                "constraint_total": stats["constraint_total"],
                "constraint_failed": stats["constraint_failed"],
                "error_total": stats["error_total"],
                "warning_total": stats["warning_total"],
                "info_total": stats["info_total"],
                "issue_total": stats["issue_total"],
                "upstream_available": stats["upstream_available"],
                "upstream_number_total": stats["upstream_number_total"],
                "upstream_number_found": stats["upstream_number_found"],
                "fingerprint": bundle.fingerprint,
                "self_test_passed": sum(
                    1 for case in self.selftest_results if case["passed"]),
                "self_test_total": len(self.selftest_results),
            },
            note=("摘要与引言由输入要素组装并做结构核对；"
                  "四要素/三段式/重复/矛盾/覆盖可复算，学术质量与措辞由作者确认"),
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
            return [Check("structure_built", False,
                          "结构结果未生成，无法核对产物", ARTIFACT_STRUCTURE)]
        markdown = self._read_text(ARTIFACT_MD)
        state = self._read_json(ARTIFACT_STRUCTURE)
        blocks = parse_markdown_blocks(markdown)
        abstract_block = blocks.get("abstract", "")
        md_sentences = split_sentences(abstract_block)
        state_abstract = _as_mapping(state.get("abstract"))
        state_sentences = [_as_mapping(item) for item in
                           _as_sequence(state_abstract.get("sentences"))]
        state_texts = [_as_str(item.get("text")) for item in state_sentences]
        state_roles = [_as_str(item.get("role")) for item in state_sentences]
        state_elements = [_as_mapping(item) for item in
                          _as_sequence(state.get("elements"))]
        state_constraints = _as_mapping(state.get("constraints"))
        state_stats = _as_mapping(state.get("stats"))
        issue_codes = {_as_str(_as_mapping(item).get("code"))
                       for item in _as_sequence(state.get("issues"))}
        checks: list[Check] = []

        # 1. 主产物里的摘要正文确实是四句，且与结构化结果逐句一致
        checks.append(Check(
            name="abstract_four_sentences_in_product",
            passed=(bool(abstract_block) and len(md_sentences) == 4
                    and md_sentences == state_texts
                    and len(state_sentences) == 4
                    and state_roles == list(ABSTRACT_ROLES)),
            detail=(f"主产物摘要块 {len(md_sentences)} 句，结构化结果 "
                    f"{len(state_sentences)} 句，句序 {state_roles}"),
            evidence=ARTIFACT_MD))

        # 2. 每个要素槽位恰好一句（由结构化结果里的原文重新切分）
        per_role_counts: dict[str, int] = {}
        for role in ABSTRACT_ROLES:
            per_role_counts[role] = sum(
                len(split_sentences(_as_str(item.get("text"))))
                for item in state_elements
                if item.get("section") == "abstract"
                and item.get("role") == role)
        abstract_element_count = sum(
            1 for item in state_elements if item.get("section") == "abstract")
        checks.append(Check(
            name="each_abstract_role_single_sentence",
            passed=(abstract_element_count == 4
                    and all(per_role_counts.get(role, 0) == 1
                            for role in ABSTRACT_ROLES)),
            detail=(f"摘要要素 {abstract_element_count} 个，"
                    f"各角色句数 {per_role_counts}"),
            evidence=ARTIFACT_ELEMENT_MAP))

        # 3. 摘要有效长度落在约束内，且与记录一致（从主产物重算）
        abstract_metrics = text_metrics(abstract_block)
        effective = abstract_metrics["effective_length"]
        min_effective = _as_int(state_constraints.get("abstract_min_effective"),
                                -1)
        max_effective = _as_int(state_constraints.get("abstract_max_effective"),
                                -1)
        recorded_effective = _as_int(
            _as_mapping(state_abstract.get("metrics")).get("effective_length"),
            -1)
        checks.append(Check(
            name="abstract_length_within_constraints",
            passed=(min_effective >= 0 and max_effective >= min_effective
                    and min_effective <= effective <= max_effective
                    and recorded_effective == effective
                    and _as_int(state_stats.get("abstract_effective_length"), -1)
                    == effective),
            detail=(f"重算有效长度 {effective}（允许 {min_effective}-"
                    f"{max_effective}），结构化记录 {recorded_effective}"),
            evidence=ARTIFACT_MD))

        # 4. 关键词覆盖达到下限（从主产物重算）
        keywords = [_as_str(item) for item in _as_sequence(state.get("keywords"))]
        coverage = keyword_coverage(keywords, abstract_block)
        coverage_min = _as_float(state_constraints.get("keyword_coverage_min"),
                                1.0)
        recorded_coverage = _as_float(
            _as_mapping(state_abstract.get("keyword_coverage")).get("coverage"),
            -1.0)
        checks.append(Check(
            name="keyword_coverage_recomputed",
            passed=(coverage["total"] == len(keywords)
                    and coverage["coverage"] >= coverage_min
                    and abs(coverage["coverage"] - recorded_coverage) < 1e-9),
            detail=(f"命中 {coverage['hit_count']}/{coverage['total']}="
                    f"{coverage['coverage']:.3f}（下限 {coverage_min:.3f}），"
                    f"记录 {recorded_coverage:.3f}，未命中 "
                    f"{coverage['missing'] or '无'}"),
            evidence=ARTIFACT_STRUCTURE))

        # 5. 引言三段齐备、段落长度在约束内（从主产物重算）
        paragraph_lengths = {
            role: text_metrics(blocks.get(role, ""))["effective_length"]
            for role in INTRO_ROLES
        }
        recorded_lengths = {
            _as_str(item.get("role")): _as_int(item.get("effective_length"), -1)
            for item in _as_sequence(
                _as_mapping(state.get("introduction")).get("paragraphs"))
            if isinstance(item, Mapping)
        }
        paragraph_min = _as_int(
            state_constraints.get("intro_min_paragraph_effective"), -1)
        paragraph_max = _as_int(
            state_constraints.get("intro_max_paragraph_effective"), -1)
        checks.append(Check(
            name="intro_three_paragraphs_recomputed",
            passed=(all(bool(blocks.get(role)) for role in INTRO_ROLES)
                    and paragraph_lengths == recorded_lengths
                    and all(paragraph_min <= value <= paragraph_max
                            for value in paragraph_lengths.values())),
            detail=(f"三段有效长度 {paragraph_lengths}（允许 "
                    f"{paragraph_min}-{paragraph_max}），记录 {recorded_lengths}"),
            evidence=ARTIFACT_MD))

        # 6. 已有工作条数达标且逐条出现在局限段（"别人做到哪"可核对）
        prior_elements = [item for item in state_elements
                          if item.get("role") == "prior_work"]
        prior_present = sum(
            1 for item in prior_elements
            if text_contains(blocks.get("limitation", ""),
                             _as_str(item.get("text"))))
        intro_citations = sum(
            count_citations(text)
            for role in INTRO_ROLES
            for text in split_sentences(blocks.get(role, "")))
        checks.append(Check(
            name="prior_work_rendered_and_counted",
            passed=(len(prior_elements) >= _as_int(
                state_constraints.get("min_prior_work"), 0)
                and prior_present == len(prior_elements)
                and intro_citations == _as_int(
                    state_stats.get("citation_total"), -1)),
            detail=(f"已有工作 {len(prior_elements)} 条，出现在局限段 "
                    f"{prior_present} 条，重算引用标记 {intro_citations} 处"),
            evidence=ARTIFACT_ELEMENT_MAP))

        # 7. 贡献条数达标、逐条出现在贡献段，且与摘要词元可追溯（重算）
        contribution_elements = [item for item in state_elements
                                 if item.get("role") == "contribution"]
        contribution_present = sum(
            1 for item in contribution_elements
            if text_contains(blocks.get("contribution", ""),
                             _as_str(item.get("text"))))
        reference_tokens = token_set(" ".join(md_sentences))
        linkages = [containment(token_set(_as_str(item.get("text"))),
                                reference_tokens)
                    for item in contribution_elements]
        link_min = _as_float(state_constraints.get("contribution_link_min"),
                             1.0)
        min_contributions = _as_int(
            state_constraints.get("min_contributions"), 0)
        checks.append(Check(
            name="contributions_rendered_and_traceable",
            passed=(len(contribution_elements) >= min_contributions
                    and contribution_present == len(contribution_elements)
                    and bool(linkages) and all(value > 0 for value in linkages)
                    and sum(1 for value in linkages if value >= link_min)
                    >= min_contributions),
            detail=(f"贡献 {len(contribution_elements)} 条，出现在贡献段 "
                    f"{contribution_present} 条，与摘要词元联系 "
                    f"{[round(value, 3) for value in linkages]}"
                    f"（下限 {link_min:.3f}）"),
            evidence=ARTIFACT_STRUCTURE))

        # 8. 四句之间不重复：从主产物重算句间相似度（与约束实测同一函数）
        duplicate_max = max_pair_similarity(md_sentences)
        duplicate_threshold = _as_float(
            state_constraints.get("duplicate_threshold"), 1.0)
        checks.append(Check(
            name="no_redundant_abstract_elements",
            passed=(len(md_sentences) == 4
                    and duplicate_max < duplicate_threshold
                    and "element_redundant" not in issue_codes
                    and abs(duplicate_max - _as_float(
                        state_stats.get("abstract_duplicate_max"), -1.0))
                    < 1e-9),
            detail=(f"句间最大相似度 {duplicate_max:.3f}"
                    f"（阈值 {duplicate_threshold:.3f}），"
                    f"记录 {state_stats.get('abstract_duplicate_max')}"),
            evidence=ARTIFACT_SENTENCES))

        # 9. 四句之间无数量矛盾：从主产物重算方向与数值
        recomputed_quantities: list[Quantity] = []
        for index, (text, role) in enumerate(zip(md_sentences, state_roles), 1):
            recomputed_quantities.extend(quantities_in_text(
                text, role=role, section="abstract", sentence_index=index))
        conflicts = find_quantity_conflicts(
            recomputed_quantities,
            _as_float(state_constraints.get("quantity_value_tolerance"), 0.0))
        checks.append(Check(
            name="no_numeric_or_direction_conflict",
            passed=(not conflicts
                    and not ({"numeric_conflict", "direction_conflict"}
                             & issue_codes)
                    and len(recomputed_quantities)
                    == _as_int(state_stats.get("quantity_total"), -1)
                    and _as_int(state_stats.get("conflict_total"), -1) == 0),
            detail=(f"重算数量陈述 {len(recomputed_quantities)} 条、冲突 "
                    f"{len(conflicts)} 条；问题清单冲突项 "
                    f"{sorted({'numeric_conflict', 'direction_conflict'} & issue_codes) or '无'}"),
            evidence=ARTIFACT_STRUCTURE))

        # 10. 要素映射 CSV 与结构化结果逐条一致（哈希可比）
        try:
            element_csv = io.read_csv(self.store.resolve(ARTIFACT_ELEMENT_MAP))
        except (FileNotFoundError, OSError, ValueError):
            element_csv = []
        expected_element_rows = [
            (_as_str(item.get("key")), _as_str(item.get("role")),
             sha256_text(_as_str(item.get("text")))[:12])
            for item in state_elements
        ]
        actual_element_rows = [
            (_as_str(row.get("element_key")), _as_str(row.get("role")),
             _as_str(row.get("sha256_12")))
            for row in element_csv
        ]
        checks.append(Check(
            name="element_map_matches_structure",
            passed=(len(element_csv) == len(state_elements)
                    and actual_element_rows == expected_element_rows),
            detail=(f"CSV {len(element_csv)} 行 / 结构化要素 "
                    f"{len(state_elements)} 条，逐行键-角色-哈希一致="
                    f"{actual_element_rows == expected_element_rows}"),
            evidence=ARTIFACT_ELEMENT_MAP))

        # 11. 逐句指标 CSV 行数与摘要四句逐行一致
        try:
            sentence_csv = io.read_csv(self.store.resolve(ARTIFACT_SENTENCES))
        except (FileNotFoundError, OSError, ValueError):
            sentence_csv = []
        expected_sentence_rows = len(state_sentences) + sum(
            len(split_sentences(blocks.get(role, ""))) for role in INTRO_ROLES)
        abstract_csv_rows = [row for row in sentence_csv
                             if _as_str(row.get("section")) == "abstract"]
        abstract_csv_ok = (
            len(abstract_csv_rows) == len(state_sentences)
            and all(_as_str(row.get("role")) == _as_str(item.get("role"))
                    and _as_str(row.get("sentence_sha256_12"))
                    == sha256_text(_as_str(item.get("text")))[:12]
                    and _as_int(row.get("effective_length"), -1)
                    == _as_int(item.get("effective_length"), -2)
                    for row, item in zip(abstract_csv_rows, state_sentences)))
        checks.append(Check(
            name="sentence_metrics_match_structure",
            passed=(len(sentence_csv) == expected_sentence_rows
                    and abstract_csv_ok),
            detail=(f"逐句 CSV {len(sentence_csv)} 行（应为 "
                    f"{expected_sentence_rows}），摘要行逐行哈希/长度一致="
                    f"{abstract_csv_ok}"),
            evidence=ARTIFACT_SENTENCES))

        # 12. 结构指纹可由 JSON 内的载荷重算
        payload = state.get("fingerprint_payload")
        recomputed_fingerprint = sha256_obj(payload) if payload else ""
        stored_elements = _as_sequence(
            _as_mapping(payload).get("elements")) if payload else []
        element_hashes_ok = bool(stored_elements) and all(
            _as_str(_as_mapping(stored).get("sha256"))
            == sha256_text(_as_str(item.get("text")))
            for stored, item in zip(stored_elements, state_elements))
        checks.append(Check(
            name="fingerprint_recomputable",
            passed=(bool(recomputed_fingerprint)
                    and recomputed_fingerprint == _as_str(
                        state.get("fingerprint")) == bundle.fingerprint
                    and element_hashes_ok),
            detail=(f"重算指纹 {recomputed_fingerprint[:16]}… vs 记录 "
                    f"{_as_str(state.get('fingerprint'))[:16]}…；"
                    f"要素哈希一致={element_hashes_ok}"),
            evidence=ARTIFACT_STRUCTURE))

        # 13. 上游记录与实际文件一致（可用则核对哈希与数字命中，不可用则核对原因）
        upstream_state = _as_mapping(state.get("upstream"))
        if upstream_state.get("available"):
            upstream_path = PROJECT_ROOT / _as_str(upstream_state.get("path"))
            try:
                upstream_text = upstream_path.read_text(encoding=io.ENCODING)
            except (OSError, UnicodeDecodeError):
                upstream_text = ""
            numbers = [_as_str(item) for item in
                       _as_sequence(upstream_state.get("numbers"))]
            found = sum(1 for item in numbers if item in upstream_text)
            upstream_ok = (bool(upstream_text)
                           and sha256_text(upstream_text)
                           == _as_str(upstream_state.get("sha256"))
                           and found == _as_int(
                               upstream_state.get("number_found"), -1)
                           and len(numbers) == _as_int(
                               upstream_state.get("number_total"), -1))
            upstream_detail = (f"上游 {upstream_state.get('path')} "
                               f"{len(upstream_text)} 字符；数字 "
                               f"{found}/{len(numbers)} 命中")
        else:
            upstream_ok = bool(_as_str(upstream_state.get("reason"))) and \
                _as_int(upstream_state.get("number_found"), -1) == 0
            upstream_detail = (
                f"上游不可用，原因：{_as_str(upstream_state.get('reason'))}")
        checks.append(Check(
            name="upstream_record_consistent",
            passed=upstream_ok,
            detail=upstream_detail,
            evidence=ARTIFACT_STRUCTURE))

        # 14. 约束实测表可逐行复算，且本次全部通过
        constraint_rows = [_as_mapping(item) for item in
                           _as_sequence(state.get("constraint_rows"))]
        row_names = {_as_str(row.get("constraint")) for row in constraint_rows}
        required_names = {
            "abstract_sentence_count", "abstract_effective_length",
            "abstract_sentence_max_effective", "abstract_keyword_coverage",
            "abstract_duplicate_similarity",
            "abstract_quantity_conflict_count", "intro_prior_work_count",
            "intro_contribution_count", "contribution_linkage_min",
        }
        rows_consistent = all(
            recompute_constraint(row) == (bool(row.get("ok")),
                                          _as_str(row.get("status")))
            for row in constraint_rows)
        checks.append(Check(
            name="constraint_table_recomputable",
            passed=(len(constraint_rows) >= 10
                    and required_names <= row_names
                    and rows_consistent
                    and all(bool(row.get("ok")) for row in constraint_rows)
                    and _as_int(state_stats.get("constraint_failed"), -1) == 0),
            detail=(f"约束 {len(constraint_rows)} 行，必备项齐备="
                    f"{required_names <= row_names}，逐行状态可复算="
                    f"{rows_consistent}，未通过 "
                    f"{_as_int(state_stats.get('constraint_failed'), -1)} 项"),
            evidence=ARTIFACT_STRUCTURE))

        # 15. 内嵌自测规模与结果
        self_passed = sum(1 for case in self.selftest_results
                          if case.get("passed"))
        checks.append(Check(
            name="module_self_test_sufficient",
            passed=(len(self.selftest_results) >= 40
                    and self_passed == len(self.selftest_results)
                    and self.store.exists(ARTIFACT_SELFTEST)),
            detail=(f"内嵌自测 {self_passed}/{len(self.selftest_results)} 通过，"
                    "要求 >= 40 且全过"),
            evidence=ARTIFACT_SELFTEST))

        # 16. 自检模式必须在产物中声明合成材料，真实模式不得出现该声明
        mode = _as_str(state.get("mode")) or self.ctx.mode
        notice_present = SELFTEST_NOTICE in markdown
        checks.append(Check(
            name="mode_notice_consistent",
            passed=(notice_present if mode == "selftest"
                    else not notice_present),
            detail=(f"模式 {mode}，产物合成声明="
                    f"{'存在' if notice_present else '不存在'}"),
            evidence=ARTIFACT_MD))

        # 17. 作者确认闸门：状态固定为待确认，且清单由实测结果推导
        gate = _as_mapping(state.get("author_gate"))
        checks.append(Check(
            name="author_gate_pending",
            passed=(self.requires_human
                    and _as_str(gate.get("status")) == "pending_author_review"
                    and bool(gate.get("requires_human"))
                    and len(_as_sequence(gate.get("actions"))) >= 3),
            detail=(f"requires_human={self.requires_human}，状态 "
                    f"{_as_str(gate.get('status'))}，确认项 "
                    f"{len(_as_sequence(gate.get('actions')))} 条"),
            evidence=ARTIFACT_STRUCTURE))

        return checks


STEP_CLASS = Step083


# ---------------------------------------------------------------------------
# 15. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 083 abstract_intro：摘要四要素 + 引言三段式结构核对")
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
