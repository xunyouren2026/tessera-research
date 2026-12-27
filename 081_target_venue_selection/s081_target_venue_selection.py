# -*- coding: utf-8 -*-
"""步骤 081/100 · target_venue_selection（目标期刊/会议遴选与格式清单）。

规格唯一来源：项目根 steps_data.py 的 num=81 记录，本模块不另写一套规格。
    职责  : 确定目标期刊/会议，下载模板与指南
    输入  : 080 确认稿（本步以稿件画像 + 候选 venue 目录作为结构化输入）
    输出  : 目标 venue + 模板 + 指南摘要
    产物  : outputs/081_venue.md
    验收  : scope 匹配本研究成果；格式要求清单化；备选 venue 一个
    人工  : 是（机器只给可复算的排序建议，投稿取舍由研究者确认）

本模块做的是一件真实、有限、可复核的软件工作：**把"选刊"翻译成一个可复算的
匹配打分问题**。具体是六层计算：

    1. 文本归一与主题向量：把稿件关键词/方法词与每个候选 venue 的 scope
       关键词做 NFKC 归一、分词（拉丁词干化 + 中文二元组）、去停用词；
       再用**候选集合自身**的词频统计构造 TF-IDF 向量（df 平滑），
       计算稿件文档与每个 venue 文档的余弦相似度。
    2. 关键词覆盖：稿件关键词分核心/非核心并带权重；核心关键词覆盖率
       （核心词的全部记号都被 venue scope 命中才算命中）与权重覆盖度
       分别复算，作为 scope 匹配的直接证据。
    3. 资格判定（硬门槛，先于排序）：scope 余弦或核心覆盖不足 → 范围不匹配；
       稿件类型不在 venue 收稿类型内 → 类型不兼容；venue 未列出格式要求 →
       无法产出清单；固定截止日期早于稿件准备窗 → 时间不可行。任一命中即
       取消排序资格，并逐条记录原因代码，不把不合格候选塞进推荐里凑数。
    4. 加权综合分：scope / 类型 / 格式可满足度 / 计量指标 / 投稿政策五项
       子分（各 [0,1]）按输入权重加权；权重在本文件内归一化并断言和为 1。
       计量指标只用四分位与影响因子的对数刻度（对数刻度在候选集合内
       min-max 缩放），不引入"声望越高越好"的臆断；接收率只作风险提示，
       不进入总分。
    5. 排序与主备选择：只对合格候选排序；排序键依次为总分降序、scope 余弦
       降序、必备格式项满足数降序、venue 编号升序（完全确定，无并列歧义）；
       取第 1 名为**主投**、第 2 名为**备选**，并计算分差。
    6. 格式清单与指南摘要：把主投 venue 声明的每条格式要求逐项展开为
       （编号、条目、类别、是否必备、能力键、稿件当前状态、动作），
       核对清单覆盖集合与 venue 声明集合完全一致；指南摘要只汇总输入中
       给出的字段并计算 SHA-256，不联网、不臆造官方页面内容。

产物（全部由结构化结果驱动，程序不新增研究句子）：
    * 主产物 `081_venue.md`：口径、稿件画像、候选资格、打分矩阵、主备选择、
      格式清单、模板与指南摘要、数据血缘与复核、后续动作、验收自检；
    * `081_selection.json`：完整结构化结果（含 bundle 全量字段与产物哈希）；
    * `081_candidate_scores.csv`：候选打分表（含不合格候选与原因代码）；
    * `081_format_checklist.csv`：主投 venue 的格式要求逐项清单；
    * `081_template_manifest.json`：模板来源登记与获取动作；
    * `081_self_test.json` / `081_verification.json`：自测与核验记录。

它明确不做、也绝不伪装做的事：
    * 不代替研究者拍板投哪一本；排序可复核，最终取舍由人工确认并签字；
    * 不联网"下载"模板：环境无网络，模板来源只在输入给出时登记，缺失项
      如实列为待获取动作，绝不伪造官方链接或声称已下载；
    * 不把"清单已列出"说成"稿件已合规"：每条格式项都带 satisfied/missing/
      unknown 状态，必备项未满足会使门禁降级，不会写成已满足；
    * 不在正文写死任何 venue 名称、影响因子、分区或研究结论：全部由输入
      候选数据算出（自检夹具仅存在于 self_test 及相关私有构造函数中）；
    * 不把缺失的上游 080 当作失败：可选读取，缺失如实记录原因；
    * 不读取编号不小于本步的产物，也不写任何别的步骤目录；
    * 缺必需输入时由框架抛 EvidenceError 阻塞，绝不兜底造假数据。

模块自包含：除 research_agent 框架外仅依赖标准库，可直接单跑：
    python 081_target_venue_selection/s081_target_venue_selection.py --self-test
    python 081_target_venue_selection/s081_target_venue_selection.py --selftest
    python -m research_agent run 081 --selftest
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（081_target_venue_selection/），不是包。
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
# 0. 常量、权重口径、阈值默认值与受控枚举
# ---------------------------------------------------------------------------

STEP_NUM = 81
SLUG = "target_venue_selection"

INPUT_NAME = "081_input"

ARTIFACT_MD = "081_venue.md"
ARTIFACT_JSON = "081_selection.json"
ARTIFACT_CANDIDATES = "081_candidate_scores.csv"
ARTIFACT_CHECKLIST = "081_format_checklist.csv"
ARTIFACT_TEMPLATE = "081_template_manifest.json"
ARTIFACT_SELFTEST = "081_self_test.json"
ARTIFACT_VERIFICATION = "081_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 五项子分及默认权重（输入可覆盖，最终一定归一化到 1）。
WEIGHT_SCOPE = "scope"
WEIGHT_TYPE = "type"
WEIGHT_FORMAT = "format"
WEIGHT_METRICS = "metrics"
WEIGHT_POLICY = "policy"
WEIGHT_KEYS = (WEIGHT_SCOPE, WEIGHT_TYPE, WEIGHT_FORMAT, WEIGHT_METRICS,
               WEIGHT_POLICY)
DEFAULT_WEIGHTS: dict[str, float] = {
    WEIGHT_SCOPE: 0.42,
    WEIGHT_TYPE: 0.12,
    WEIGHT_FORMAT: 0.18,
    WEIGHT_METRICS: 0.16,
    WEIGHT_POLICY: 0.12,
}
WEIGHT_LABELS = {
    WEIGHT_SCOPE: "范围匹配（核心覆盖 + TF-IDF 余弦）",
    WEIGHT_TYPE: "稿件类型兼容",
    WEIGHT_FORMAT: "格式要求可满足度",
    WEIGHT_METRICS: "计量指标（四分位 + 影响因子对数刻度）",
    WEIGHT_POLICY: "投稿政策（OA / 费用 / 截止）",
}

# 方法学阈值：全部可被输入 thresholds 或 ctx.config_value() 覆盖。
DEFAULT_THRESHOLDS: dict[str, Any] = {
    "min_scope_cosine": 0.10,
    "min_core_coverage": 0.34,
    "min_candidates": 2,
    "prep_days_min": 45,
    "max_primary_apc_usd": 2500.0,
    "optional_format_weight": 0.5,
    "idf_smoothing": 1.0,
    "min_format_items": 3,
}

# 子分内部的固定口径（不是研究参数，不开放覆盖，避免"调权重调出想要的结论"）。
SCOPE_CORE_SHARE = 0.55
SCOPE_COSINE_SHARE = 0.45
METRIC_QUARTILE_SHARE = 0.60
METRIC_IMPACT_SHARE = 0.40

QUARTILE_SCORE = {"Q1": 1.0, "Q2": 0.75, "Q3": 0.5, "Q4": 0.25}
QUARTILE_UNKNOWN_SCORE = 0.0

ARTICLE_TYPE_ANY = "any"
VENUE_KINDS = ("journal", "conference")
DEADLINE_ROLLING = "rolling"
DEADLINE_FIXED = "fixed"
DEADLINE_POLICIES = (DEADLINE_ROLLING, DEADLINE_FIXED)

TEMPLATE_PARTS = ("latex", "word", "guide")
TEMPLATE_PART_LABELS = {
    "latex": "LaTeX 模板包",
    "word": "Word 模板",
    "guide": "作者指南",
}

# 格式项状态：unknown 与 missing 都计为"未满足"，区别只在原因。
STATUS_SATISFIED = "satisfied"
STATUS_MISSING = "missing"
STATUS_UNKNOWN = "unknown"
FORMAT_STATUSES = (STATUS_SATISFIED, STATUS_MISSING, STATUS_UNKNOWN)
FORMAT_STATUS_LABELS = {
    STATUS_SATISFIED: "已满足（按稿件能力标记）",
    STATUS_MISSING: "未满足（能力标记为否）",
    STATUS_UNKNOWN: "未确认（缺能力标记）",
}

# 门禁状态：只描述"下一步能不能据此起草"，不表示论文已符合期刊要求。
GATE_READY = "ready_for_drafting"
GATE_READY_WITH_GAPS = "ready_with_mandatory_gaps"
GATE_BACKUP_MISSING = "backup_missing"
GATE_STATES = (GATE_READY, GATE_READY_WITH_GAPS, GATE_BACKUP_MISSING)
GATE_LABELS = {
    GATE_READY: "主备已选定且主投必备格式项全部满足，可按清单起草",
    GATE_READY_WITH_GAPS: "主备已选定，但主投必备格式项仍有缺口，须先补齐",
    GATE_BACKUP_MISSING: "只有一本合格候选，缺少验收要求的备选 venue",
}

# 资格原因代码（机器可读，渲染与验收都按代码核对）。
CODE_SCOPE_MISMATCH = "SCOPE_MISMATCH"
CODE_TYPE_INCOMPATIBLE = "ARTICLE_TYPE_INCOMPATIBLE"
CODE_FORMAT_SPEC_ABSENT = "FORMAT_SPEC_ABSENT"
CODE_DEADLINE_TOO_SOON = "DEADLINE_TOO_SOON"
ELIGIBILITY_LABELS = {
    CODE_SCOPE_MISMATCH: "scope 余弦或核心关键词覆盖低于阈值",
    CODE_TYPE_INCOMPATIBLE: "稿件类型不在该 venue 收稿类型内",
    CODE_FORMAT_SPEC_ABSENT: "该 venue 未列出足够格式要求，无法清单化",
    CODE_DEADLINE_TOO_SOON: "固定截止日期早于稿件准备窗",
}

# 记录级提醒代码（blocking 使整步不合格，warning 只登记并进入待办）。
SEVERITY_BLOCKING = "blocking"
SEVERITY_WARNING = "warning"
VIOLATION_ORDER = {SEVERITY_BLOCKING: 0, SEVERITY_WARNING: 1}

CODE_NO_CANDIDATES = "NO_CANDIDATES"
CODE_DUPLICATE_VENUE = "VENUE_ID_DUPLICATE"
CODE_UNKNOWN_QUARTILE = "QUARTILE_UNKNOWN"
CODE_MISSING_ACCEPTANCE = "ACCEPTANCE_RATE_MISSING"
CODE_APC_OVER_BUDGET = "APC_OVER_BUDGET"
CODE_TEMPLATE_MISSING = "TEMPLATE_SOURCE_MISSING"
CODE_CAPABILITY_UNUSED = "CAPABILITY_KEY_UNUSED"
CODE_SHORT_FORMAT_LIST = "FORMAT_LIST_TOO_SHORT"
CODE_LOW_ACCEPTANCE = "LOW_ACCEPTANCE_RATE"
CODE_BACKUP_MISSING = "BACKUP_VENUE_MISSING"
CODE_APPROVAL_REF_MISMATCH = "APPROVAL_REF_MISMATCH"
CODE_UPSTREAM_UNAVAILABLE = "UPSTREAM_080_UNAVAILABLE"
CODE_NO_CORE_KEYWORD = "NO_CORE_KEYWORD"

# 主产物固定章节（顺序即编号）。
DOC_SECTIONS = (
    "口径与总览",
    "稿件画像与主题关键词",
    "候选 venue 与资格判定",
    "匹配打分矩阵",
    "主投与备选选择",
    "主投 venue 格式要求清单",
    "模板与指南摘要",
    "数据血缘与独立复核",
    "后续动作与人工职责",
    "验收口径逐条自检",
)

# 候选打分表 CSV 表头（顺序固定，下游直接可用）。
CANDIDATE_FIELDS = (
    "rank", "venue_id", "name", "kind", "primary_field", "eligible",
    "eligibility_codes", "scope_cosine", "core_coverage", "weighted_overlap",
    "scope_score", "type_score", "format_score", "metrics_score",
    "policy_score", "total", "impact_factor", "quartile", "acceptance_rate",
    "open_access", "apc_usd", "deadline_policy", "next_deadline",
    "mandatory_total", "mandatory_satisfied", "matched_core_terms",
)

# 格式清单 CSV 表头（顺序固定）。
CHECKLIST_FIELDS = (
    "seq", "req_id", "item", "category", "mandatory", "capability_key",
    "capability_state", "status", "action",
)

IDENT_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TOKEN_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9+#]*|[\u4e00-\u9fff]+")
NON_WORD_PATTERN = re.compile(r"[^0-9a-z\u4e00-\u9fff+#]+")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")

# 功能词停用表：只去纯功能词，不去领域词，避免把主题词误删。
STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "in", "on", "for", "with", "to",
    "by", "from", "via", "under", "at", "as", "is", "are", "be", "been",
    "this", "that", "these", "those", "its", "their", "our", "we", "it",
    "using", "based", "into", "within", "between", "during", "than",
})

# 可选上游步骤：本步规格输入为 080 确认稿，按可选读取（缺失不算失败）。


# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「研究材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class VenueInputError(ValueError):
    """081_input.json 结构或字段不合规，属于研究材料问题而非程序 bug。"""


class ManuscriptProfileError(VenueInputError):
    """稿件画像不成立（缺标题/领域/类型、关键词为空、权重越界等）。"""


class VenueCatalogError(VenueInputError):
    """候选 venue 目录不成立（编号重复、字段缺失、日期非法等）。"""


class ThresholdConfigError(VenueInputError):
    """方法学阈值不成立（负数、权重全零、未知枚举等）。"""


class NoEligibleVenueError(RuntimeError):
    """全部候选都不满足硬门槛：无法给出任何主投 venue，必须阻塞。"""

    def __init__(self, message: str, codes: Sequence[str] | None = None) -> None:
        super().__init__(message)
        self.codes = sorted(set(codes or []))


class FormatCoverageError(RuntimeError):
    """格式清单覆盖集合与 venue 声明的格式要求不一致，属于程序错误。"""


# ---------------------------------------------------------------------------
# 2. JSON 值解析小工具（不静默兜底，解析失败让调用方决定是 raise 还是登记）
# ---------------------------------------------------------------------------


def _as_optional_int(raw: Any) -> int | None:
    """把 JSON 可表示的值转成整数或 None；布尔与不可解析值视为缺失。"""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError, OverflowError):
        return None


def _as_optional_float(raw: Any) -> float | None:
    """转成有限浮点或 None；NaN/inf 与布尔值都视为缺失。"""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _as_bool(raw: Any, *, default: bool = False) -> bool:
    """只接受明确的真/假书写，其余回落到默认值。"""
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return bool(raw)
    if isinstance(raw, str):
        text = raw.strip().lower()
        if text in ("1", "true", "yes", "y", "on", "是", "启用"):
            return True
        if text in ("0", "false", "no", "n", "off", "否", "关闭"):
            return False
    return default


def _as_str_list(raw: Any, *, split_commas: bool = False) -> list[str]:
    """把标量/列表统一成去空白的字符串列表，保序去重。"""
    if raw is None:
        return []
    items: list[str] = []
    if isinstance(raw, str):
        if split_commas:
            items = [part for part in re.split(r"[,;，；]", raw)]
        else:
            items = [raw]
    elif isinstance(raw, (list, tuple)):
        for entry in raw:
            if isinstance(entry, str):
                items.append(entry)
            elif isinstance(entry, (int, float)) and not isinstance(entry, bool):
                items.append(str(entry))
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        text = display_text(item)
        if not text:
            continue
        key = canonical_term(text)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out


def _as_mapping(raw: Any) -> dict[str, Any]:
    """只接受对象；其它类型返回空字典（调用方需要严格时自行校验）。"""
    if not isinstance(raw, Mapping):
        return {}
    return {str(key): raw[key] for key in raw}


def _require_mapping(raw: Any, *, where: str) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise VenueInputError(f"{where} 必须是对象")
    return {str(key): raw[key] for key in raw}


# ---------------------------------------------------------------------------
# 3. 文本内核：归一、分词、词干、记号集合、哈希与数值小工具
# ---------------------------------------------------------------------------


def normalize_text(value: Any) -> str:
    """NFKC 归一 + 空白折叠；只清理书写，不改动语义。"""
    if value is None:
        return ""
    folded = unicodedata.normalize("NFKC", str(value))
    return " ".join(folded.split())


def display_text(value: Any) -> str:
    """展示用清理：只折叠空白，不做 NFKC（避免改写中文标点）。"""
    if value is None:
        return ""
    return " ".join(str(value).split())


def canonical_term(value: Any) -> str:
    """主题词规范形：NFKC -> 小写 -> 分隔符归空格 -> 去标点 -> 折叠。"""
    folded = unicodedata.normalize("NFKC", str(value or "")).lower()
    folded = folded.replace("_", " ").replace("/", " ").replace("\\", " ")
    folded = NON_WORD_PATTERN.sub(" ", folded)
    return " ".join(folded.split())


def stem_token(token: str) -> str:
    """轻量英文词干化：只处理常见复数后缀，保持确定性且可解释。

    中文记号原样返回。该规则不做完整 Porter 词干化（标准库内不引入第三方），
    但对关键词/scope 这类名词短语足够，且同一规则同时作用于两侧，不会
    人为抬高相似度。
    """
    text = token
    if len(text) <= 3:
        return text
    if text.endswith("ies") and len(text) > 4:
        return text[:-3] + "y"
    if text.endswith(("ches", "shes", "xes", "zes", "ses")):
        return text[:-2]
    if text.endswith("s") and not text.endswith(("ss", "us", "is")):
        return text[:-1]
    return text


def tokenize(value: Any, *, cjk_bigrams: bool = True) -> list[str]:
    """分词：拉丁词（小写+词干）与中文二元组（单字保留），去停用词。

    中文按二元组切分是为了让"色谱指纹"能命中"色谱指纹图谱"这类较长 scope
    表述；一元组会把"色""谱"这类单字噪声带进向量。
    """
    folded = normalize_text(value)
    tokens: list[str] = []
    for match in TOKEN_PATTERN.finditer(folded):
        chunk = match.group(0)
        if chunk[0].isascii():
            lowered = chunk.lower()
            if lowered in STOPWORDS:
                continue
            stemmed = stem_token(lowered)
            if stemmed and stemmed not in STOPWORDS:
                tokens.append(stemmed)
            continue
        if len(chunk) == 1:
            tokens.append(chunk)
            continue
        if not cjk_bigrams:
            tokens.append(chunk)
            continue
        for index in range(len(chunk) - 1):
            tokens.append(chunk[index:index + 2])
    return tokens


def term_tokens(value: Any) -> set[str]:
    """把一个主题词转成记号集合（用于覆盖判定的子集比较）。"""
    return set(tokenize(value))


def jaccard_sets(left: Iterable[str], right: Iterable[str]) -> float:
    """两个集合的 Jaccard 相似度；两侧皆空返回 0.0（不臆造 1.0）。"""
    a = {str(x) for x in left}
    b = {str(x) for x in right}
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def clamp01(value: float) -> float:
    if not math.isfinite(value):
        return 0.0
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return float(value)


def round12(value: float) -> float:
    """统一保留 12 位小数，保证 JSON 往返与哈希稳定。"""
    if not math.isfinite(value):
        return 0.0
    return round(float(value), 12)


def safe_ratio(numerator: float, denominator: float) -> float:
    """真实比值；分母 <= 0 时返回 0.0，不臆造 1.0。"""
    if denominator <= 0:
        return 0.0
    return float(numerator) / float(denominator)


def mean_of(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return sum(float(v) for v in values) / float(len(values))


def sha256_text(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def canonical_json(obj: Any) -> str:
    """固定键序、固定分隔符的确定性 JSON（用于哈希，不用于展示）。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=_json_fallback)


def _json_fallback(value: Any) -> Any:
    if isinstance(value, (set, frozenset)):
        return sorted(str(item) for item in value)
    if isinstance(value, _Path):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    raise TypeError(f"不可规范化序列化的类型: {type(value).__name__}")


def sha256_obj(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def round_floats(obj: Any, *, digits: int = 12) -> Any:
    """递归四舍五入浮点，消除序列化造成的哈希抖动。"""
    if isinstance(obj, float):
        return round(obj, digits) if math.isfinite(obj) else None
    if isinstance(obj, Mapping):
        return {str(k): round_floats(v, digits=digits) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [round_floats(v, digits=digits) for v in obj]
    return obj


def fmt_number(value: Any, *, digits: int = 6) -> str:
    number = _as_optional_float(value)
    if number is None:
        return "—"
    return f"{number:.{digits}g}"


def parse_iso_date(raw: Any) -> date | None:
    """解析 YYYY-MM-DD；其余书写一律返回 None（由调用方决定如何处理）。"""
    text = normalize_text(raw)
    if not text or not DATE_PATTERN.match(text):
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def add_days(anchor: date, days: int) -> date:
    return anchor + timedelta(days=int(days))


def is_sha256(value: Any) -> bool:
    return bool(SHA256_PATTERN.match(str(value or "")))


# ---------------------------------------------------------------------------
# 4. 主题相似度内核：TF-IDF 向量与余弦（IDF 由候选集合自身统计）
# ---------------------------------------------------------------------------


def manuscript_scope_tokens(manuscript: "ManuscriptProfile") -> list[str]:
    """稿件主题记号：关键词（按出现次数）+ 方法词；核心词不做额外加权。

    TF-IDF 的 tf 部分来自记号频次，关键词权重只在覆盖度里使用。两套口径分开，
    避免"同一个权重既影响向量又影响覆盖"造成难以解释的双重计数。
    """
    tokens: list[str] = []
    for keyword in manuscript.keywords:
        tokens.extend(tokenize(keyword.term))
    for method in manuscript.methods:
        tokens.extend(tokenize(method))
    return tokens


def venue_scope_tokens(venue: "VenueProfile") -> list[str]:
    tokens: list[str] = []
    for keyword in venue.scope_keywords:
        tokens.extend(tokenize(keyword))
    return tokens


def build_scope_documents(manuscript: "ManuscriptProfile",
                          venues: Sequence["VenueProfile"]) -> list[Counter]:
    """构造文档集合：第 0 篇是稿件，其后依次是各候选 venue 的 scope。"""
    docs: list[Counter] = [Counter(manuscript_scope_tokens(manuscript))]
    for venue in venues:
        docs.append(Counter(venue_scope_tokens(venue)))
    return docs


def compute_idf(documents: Sequence[Mapping[str, int]],
                smoothing: float) -> dict[str, float]:
    """平滑 IDF：idf(t) = ln((N + s) / (df(t) + s)) + 1。

    s>0 保证未登录词与全集词都有有限值；N 为文档总数（含稿件文档）。
    """
    total = len(documents)
    if total <= 0:
        return {}
    s = max(1e-9, float(smoothing))
    df: Counter = Counter()
    for doc in documents:
        for term in doc:
            df[term] += 1
    return {
        term: math.log((total + s) / (df[term] + s)) + 1.0
        for term in sorted(df)
    }


def tfidf_vector(counts: Mapping[str, int],
                 idf: Mapping[str, float]) -> dict[str, float]:
    """次线性 TF（1 + ln tf）乘 IDF；只保留 idf 中存在的词。"""
    vector: dict[str, float] = {}
    for term, count in counts.items():
        if count <= 0 or term not in idf:
            continue
        vector[term] = (1.0 + math.log(float(count))) * float(idf[term])
    return vector


def cosine_vectors(left: Mapping[str, float],
                   right: Mapping[str, float]) -> float:
    """余弦相似度；任一向量为零向量时返回 0.0。"""
    if not left or not right:
        return 0.0
    shared = set(left) & set(right)
    dot = sum(float(left[key]) * float(right[key]) for key in shared)
    norm_left = math.sqrt(sum(float(v) * float(v) for v in left.values()))
    norm_right = math.sqrt(sum(float(v) * float(v) for v in right.values()))
    if norm_left <= 0.0 or norm_right <= 0.0:
        return 0.0
    return clamp01(dot / (norm_left * norm_right))


def scope_similarities(manuscript: "ManuscriptProfile",
                       venues: Sequence["VenueProfile"],
                       smoothing: float) -> dict[str, float]:
    """稿件文档与每个 venue 文档的 TF-IDF 余弦，键为 venue 编号。"""
    documents = build_scope_documents(manuscript, venues)
    idf = compute_idf(documents, smoothing)
    manuscript_vector = tfidf_vector(documents[0], idf)
    out: dict[str, float] = {}
    for index, venue in enumerate(venues, start=1):
        vector = tfidf_vector(documents[index], idf)
        out[venue.venue_id] = round12(
            cosine_vectors(manuscript_vector, vector))
    return out


def core_coverage(keywords: Sequence["Keyword"],
                  venue_tokens: Iterable[str]) -> tuple[float, list[str],
                                                        list[str]]:
    """核心关键词覆盖率：核心词的全部记号都出现在 venue scope 里才算命中。

    返回（覆盖率, 命中核心词原文, 全部核心词原文）。没有核心词时覆盖率 0.0，
    由解析阶段直接拒绝这种稿件画像。
    """
    pool = {str(token) for token in venue_tokens}
    core_terms = [keyword.term for keyword in keywords if keyword.core]
    matched: list[str] = []
    for keyword in keywords:
        if not keyword.core:
            continue
        tokens = term_tokens(keyword.term)
        if tokens and tokens <= pool:
            matched.append(keyword.term)
    return round12(safe_ratio(len(matched), len(core_terms))), matched, \
        list(core_terms)


def weighted_overlap(keywords: Sequence["Keyword"],
                     venue_tokens: Iterable[str]) -> float:
    """权重覆盖度：命中关键词的权重和 / 全部关键词权重和。"""
    pool = {str(token) for token in venue_tokens}
    total = sum(max(0.0, float(keyword.weight)) for keyword in keywords)
    if total <= 0.0:
        return 0.0
    matched = 0.0
    for keyword in keywords:
        tokens = term_tokens(keyword.term)
        if tokens and tokens <= pool:
            matched += max(0.0, float(keyword.weight))
    return round12(safe_ratio(matched, total))


# ---------------------------------------------------------------------------
# 5. 数据模型：全部带显式 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


@dataclass
class DeadlinePolicy:
    """venue 的截止政策：长期征稿或固定截止日期。"""

    policy: str = DEADLINE_ROLLING
    next_deadline: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy": self.policy,
            "next_deadline": self.next_deadline,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DeadlinePolicy":
        return cls(
            policy=str(payload.get("policy") or DEADLINE_ROLLING).strip().lower(),
            next_deadline=normalize_text(payload.get("next_deadline") or ""),
            note=display_text(payload.get("note") or ""),
        )

    def is_fixed(self) -> bool:
        return self.policy == DEADLINE_FIXED

    def deadline_date(self) -> date | None:
        return parse_iso_date(self.next_deadline)


@dataclass
class Keyword:
    """稿件主题关键词：原文 + 相对权重 + 是否核心。"""

    term: str
    weight: float = 1.0
    core: bool = False

    def tokens(self) -> list[str]:
        return sorted(term_tokens(self.term))

    def to_dict(self) -> dict[str, Any]:
        return {
            "term": self.term,
            "canonical": canonical_term(self.term),
            "weight": round12(self.weight),
            "core": bool(self.core),
            "tokens": self.tokens(),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Keyword":
        weight = _as_optional_float(payload.get("weight"))
        return cls(
            term=display_text(payload.get("term") or ""),
            weight=1.0 if weight is None else weight,
            core=_as_bool(payload.get("core"), default=False),
        )


@dataclass
class FormatRequirement:
    """venue 声明的一条格式要求；capability_key 用于核对稿件当前能力。"""

    req_id: str
    item: str
    capability_key: str
    mandatory: bool = True
    category: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "req_id": self.req_id,
            "item": self.item,
            "capability_key": self.capability_key,
            "mandatory": bool(self.mandatory),
            "category": self.category,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FormatRequirement":
        return cls(
            req_id=normalize_text(payload.get("req_id") or ""),
            item=display_text(payload.get("item") or ""),
            capability_key=normalize_text(payload.get("capability_key") or ""),
            mandatory=_as_bool(payload.get("mandatory"), default=True),
            category=normalize_text(payload.get("category") or ""),
            detail=display_text(payload.get("detail") or ""),
        )


@dataclass
class ManuscriptProfile:
    """稿件画像：全部来自输入材料，程序不臆造任何字段。"""

    manuscript_id: str = ""
    title: str = ""
    primary_field: str = ""
    article_type: str = ""
    keywords: list[Keyword] = field(default_factory=list)
    methods: list[str] = field(default_factory=list)
    word_count: int = 0
    figure_count: int = 0
    table_count: int = 0
    reference_count: int = 0
    open_access_preferred: bool = False
    apc_budget_usd: float = 0.0
    capabilities: dict[str, bool] = field(default_factory=dict)
    approval_ref: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "manuscript_id": self.manuscript_id,
            "title": self.title,
            "primary_field": self.primary_field,
            "article_type": self.article_type,
            "keywords": [item.to_dict() for item in self.keywords],
            "methods": list(self.methods),
            "word_count": int(self.word_count),
            "figure_count": int(self.figure_count),
            "table_count": int(self.table_count),
            "reference_count": int(self.reference_count),
            "open_access_preferred": bool(self.open_access_preferred),
            "apc_budget_usd": round12(self.apc_budget_usd),
            "capabilities": {str(k): bool(v)
                             for k, v in sorted(self.capabilities.items())},
            "approval_ref": dict(self.approval_ref),
            "keyword_total": len(self.keywords),
            "core_keyword_total": sum(1 for item in self.keywords if item.core),
            "capability_true_total": sum(1 for v in self.capabilities.values()
                                         if v),
            "scope_token_total": len(set(manuscript_scope_tokens(self))),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ManuscriptProfile":
        raw_keywords = payload.get("keywords")
        keywords: list[Keyword] = []
        if isinstance(raw_keywords, (list, tuple)):
            for row in raw_keywords:
                if isinstance(row, Mapping):
                    keywords.append(Keyword.from_dict(row))
                elif isinstance(row, str):
                    keywords.append(Keyword(term=row, weight=1.0))
        raw_caps = _as_mapping(payload.get("capabilities"))
        return cls(
            manuscript_id=normalize_text(payload.get("manuscript_id") or ""),
            title=display_text(payload.get("title") or ""),
            primary_field=normalize_text(payload.get("primary_field") or ""),
            article_type=normalize_text(payload.get("article_type") or ""),
            keywords=keywords,
            methods=_as_str_list(payload.get("methods")),
            word_count=int(_as_optional_int(payload.get("word_count")) or 0),
            figure_count=int(_as_optional_int(
                payload.get("figure_count")) or 0),
            table_count=int(_as_optional_int(payload.get("table_count")) or 0),
            reference_count=int(_as_optional_int(
                payload.get("reference_count")) or 0),
            open_access_preferred=_as_bool(
                payload.get("open_access_preferred"), default=False),
            apc_budget_usd=round12(_as_optional_float(
                payload.get("apc_budget_usd")) or 0.0),
            capabilities={str(k): _as_bool(v)
                          for k, v in raw_caps.items()},
            approval_ref=_as_mapping(payload.get("approval_ref")),
        )

    def core_keywords(self) -> list[Keyword]:
        return [item for item in self.keywords if item.core]

    def capability(self, key: str) -> bool | None:
        """读取稿件能力：缺键返回 None（未确认），而不是 False（未满足）。"""
        if key in self.capabilities:
            return bool(self.capabilities[key])
        return None


@dataclass
class VenueProfile:
    """一个候选期刊/会议的结构化画像。"""

    venue_id: str = ""
    name: str = ""
    kind: str = "journal"
    primary_field: str = ""
    scope_keywords: list[str] = field(default_factory=list)
    article_types: list[str] = field(default_factory=list)
    impact_factor: float = 0.0
    quartile: str = ""
    acceptance_rate: float = 0.0
    open_access: bool = False
    apc_usd: float = 0.0
    deadline: DeadlinePolicy = field(default_factory=DeadlinePolicy)
    format_requirements: list[FormatRequirement] = field(
        default_factory=list)
    template_sources: dict[str, str] = field(default_factory=dict)
    guide: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "venue_id": self.venue_id,
            "name": self.name,
            "kind": self.kind,
            "primary_field": self.primary_field,
            "scope_keywords": list(self.scope_keywords),
            "scope_tokens": sorted(set(venue_scope_tokens(self))),
            "article_types": list(self.article_types),
            "impact_factor": round12(self.impact_factor),
            "quartile": self.quartile,
            "acceptance_rate": round12(self.acceptance_rate),
            "open_access": bool(self.open_access),
            "apc_usd": round12(self.apc_usd),
            "deadline": self.deadline.to_dict(),
            "format_requirements": [item.to_dict()
                                    for item in self.format_requirements],
            "mandatory_total": sum(1 for item in self.format_requirements
                                   if item.mandatory),
            "template_sources": {str(k): str(v)
                                 for k, v in sorted(self.template_sources.items())},
            "template_parts_present": sorted(
                part for part in TEMPLATE_PARTS
                if str(self.template_sources.get(part, "")).strip()),
            "guide": dict(self.guide),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VenueProfile":
        raw_reqs = payload.get("format_requirements")
        reqs: list[FormatRequirement] = []
        if isinstance(raw_reqs, (list, tuple)):
            for row in raw_reqs:
                if isinstance(row, Mapping):
                    reqs.append(FormatRequirement.from_dict(row))
        sources = _as_mapping(payload.get("template_sources"))
        return cls(
            venue_id=normalize_text(payload.get("venue_id") or ""),
            name=display_text(payload.get("name") or ""),
            kind=normalize_text(payload.get("kind") or "journal").lower(),
            primary_field=normalize_text(payload.get("primary_field") or ""),
            scope_keywords=_as_str_list(payload.get("scope_keywords"),
                                        split_commas=True),
            article_types=[item.lower() for item in
                           _as_str_list(payload.get("article_types"),
                                        split_commas=True)],
            impact_factor=round12(_as_optional_float(
                payload.get("impact_factor")) or 0.0),
            quartile=normalize_text(payload.get("quartile") or "").upper(),
            acceptance_rate=round12(_as_optional_float(
                payload.get("acceptance_rate")) or 0.0),
            open_access=_as_bool(payload.get("open_access"), default=False),
            apc_usd=round12(_as_optional_float(payload.get("apc_usd")) or 0.0),
            deadline=DeadlinePolicy.from_dict(
                _as_mapping(payload.get("deadline"))),
            format_requirements=reqs,
            template_sources={str(k): display_text(v)
                              for k, v in sources.items()},
            guide=_as_mapping(payload.get("guide")),
        )

    def tokens(self) -> set[str]:
        return set(venue_scope_tokens(self))

    def mandatory_requirements(self) -> list[FormatRequirement]:
        return [item for item in self.format_requirements if item.mandatory]


@dataclass
class VenueScore:
    """一个候选 venue 的资格、子分与总分（全部可逐项复算）。"""

    venue_id: str = ""
    name: str = ""
    kind: str = "journal"
    eligible: bool = False
    eligibility_codes: list[str] = field(default_factory=list)
    scope_cosine: float = 0.0
    core_coverage: float = 0.0
    weighted_overlap: float = 0.0
    scope_score: float = 0.0
    type_score: float = 0.0
    format_score: float = 0.0
    metrics_score: float = 0.0
    policy_score: float = 0.0
    total: float = 0.0
    rank: int = 0
    mandatory_total: int = 0
    mandatory_satisfied: int = 0
    matched_core_terms: list[str] = field(default_factory=list)
    matched_keyword_terms: list[str] = field(default_factory=list)
    quartile_component: float = 0.0
    impact_component: float = 0.0
    oa_component: float = 0.0
    apc_component: float = 0.0
    deadline_component: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "venue_id": self.venue_id,
            "name": self.name,
            "kind": self.kind,
            "eligible": bool(self.eligible),
            "eligibility_codes": list(self.eligibility_codes),
            "scope_cosine": round12(self.scope_cosine),
            "core_coverage": round12(self.core_coverage),
            "weighted_overlap": round12(self.weighted_overlap),
            "scope_score": round12(self.scope_score),
            "type_score": round12(self.type_score),
            "format_score": round12(self.format_score),
            "metrics_score": round12(self.metrics_score),
            "policy_score": round12(self.policy_score),
            "total": round12(self.total),
            "rank": int(self.rank),
            "mandatory_total": int(self.mandatory_total),
            "mandatory_satisfied": int(self.mandatory_satisfied),
            "matched_core_terms": list(self.matched_core_terms),
            "matched_keyword_terms": list(self.matched_keyword_terms),
            "quartile_component": round12(self.quartile_component),
            "impact_component": round12(self.impact_component),
            "oa_component": round12(self.oa_component),
            "apc_component": round12(self.apc_component),
            "deadline_component": round12(self.deadline_component),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VenueScore":
        return cls(
            venue_id=normalize_text(payload.get("venue_id") or ""),
            name=display_text(payload.get("name") or ""),
            kind=normalize_text(payload.get("kind") or "journal"),
            eligible=_as_bool(payload.get("eligible"), default=False),
            eligibility_codes=_as_str_list(payload.get("eligibility_codes")),
            scope_cosine=round12(_as_optional_float(
                payload.get("scope_cosine")) or 0.0),
            core_coverage=round12(_as_optional_float(
                payload.get("core_coverage")) or 0.0),
            weighted_overlap=round12(_as_optional_float(
                payload.get("weighted_overlap")) or 0.0),
            scope_score=round12(_as_optional_float(
                payload.get("scope_score")) or 0.0),
            type_score=round12(_as_optional_float(
                payload.get("type_score")) or 0.0),
            format_score=round12(_as_optional_float(
                payload.get("format_score")) or 0.0),
            metrics_score=round12(_as_optional_float(
                payload.get("metrics_score")) or 0.0),
            policy_score=round12(_as_optional_float(
                payload.get("policy_score")) or 0.0),
            total=round12(_as_optional_float(payload.get("total")) or 0.0),
            rank=int(_as_optional_int(payload.get("rank")) or 0),
            mandatory_total=int(_as_optional_int(
                payload.get("mandatory_total")) or 0),
            mandatory_satisfied=int(_as_optional_int(
                payload.get("mandatory_satisfied")) or 0),
            matched_core_terms=_as_str_list(
                payload.get("matched_core_terms")),
            matched_keyword_terms=_as_str_list(
                payload.get("matched_keyword_terms")),
            quartile_component=round12(_as_optional_float(
                payload.get("quartile_component")) or 0.0),
            impact_component=round12(_as_optional_float(
                payload.get("impact_component")) or 0.0),
            oa_component=round12(_as_optional_float(
                payload.get("oa_component")) or 0.0),
            apc_component=round12(_as_optional_float(
                payload.get("apc_component")) or 0.0),
            deadline_component=round12(_as_optional_float(
                payload.get("deadline_component")) or 0.0),
        )


@dataclass
class FormatItem:
    """主投 venue 的一条格式要求及其在稿件中的当前状态（待办项）。"""

    seq: int = 0
    req_id: str = ""
    item: str = ""
    category: str = ""
    mandatory: bool = True
    capability_key: str = ""
    capability_state: str = STATUS_UNKNOWN
    status: str = STATUS_UNKNOWN
    action: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": int(self.seq),
            "req_id": self.req_id,
            "item": self.item,
            "category": self.category,
            "mandatory": bool(self.mandatory),
            "capability_key": self.capability_key,
            "capability_state": self.capability_state,
            "status": self.status,
            "status_label": FORMAT_STATUS_LABELS.get(self.status, "未登记"),
            "action": self.action,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FormatItem":
        return cls(
            seq=int(_as_optional_int(payload.get("seq")) or 0),
            req_id=normalize_text(payload.get("req_id") or ""),
            item=display_text(payload.get("item") or ""),
            category=normalize_text(payload.get("category") or ""),
            mandatory=_as_bool(payload.get("mandatory"), default=True),
            capability_key=normalize_text(payload.get("capability_key") or ""),
            capability_state=normalize_text(
                payload.get("capability_state") or STATUS_UNKNOWN),
            status=normalize_text(payload.get("status") or STATUS_UNKNOWN),
            action=display_text(payload.get("action") or ""),
            detail=display_text(payload.get("detail") or ""),
        )

    def satisfied(self) -> bool:
        return self.status == STATUS_SATISFIED

    def is_gap(self) -> bool:
        return self.status in (STATUS_MISSING, STATUS_UNKNOWN)


@dataclass
class SelectionSummary:
    """遴选总账：每个数字都能从打分表与清单独立重算。"""

    candidate_total: int = 0
    journal_total: int = 0
    conference_total: int = 0
    eligible_total: int = 0
    ineligible_total: int = 0
    scope_matched_total: int = 0
    type_matched_total: int = 0
    primary_id: str = ""
    backup_id: str = ""
    backup_present: bool = False
    primary_total: float = 0.0
    backup_total: float = 0.0
    rank_margin: float = 0.0
    mandatory_total: int = 0
    mandatory_satisfied: int = 0
    mandatory_missing: int = 0
    optional_total: int = 0
    format_completeness: float = 0.0
    checklist_total: int = 0
    core_keyword_total: int = 0
    core_matched_total: int = 0
    core_coverage_primary: float = 0.0
    warning_total: int = 0
    blocking_total: int = 0
    gate_state: str = GATE_BACKUP_MISSING
    weights_sum: float = 0.0
    mean_eligible_total: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_total": int(self.candidate_total),
            "journal_total": int(self.journal_total),
            "conference_total": int(self.conference_total),
            "eligible_total": int(self.eligible_total),
            "ineligible_total": int(self.ineligible_total),
            "scope_matched_total": int(self.scope_matched_total),
            "type_matched_total": int(self.type_matched_total),
            "primary_id": self.primary_id,
            "backup_id": self.backup_id,
            "backup_present": bool(self.backup_present),
            "primary_total": round12(self.primary_total),
            "backup_total": round12(self.backup_total),
            "rank_margin": round12(self.rank_margin),
            "mandatory_total": int(self.mandatory_total),
            "mandatory_satisfied": int(self.mandatory_satisfied),
            "mandatory_missing": int(self.mandatory_missing),
            "optional_total": int(self.optional_total),
            "format_completeness": round12(self.format_completeness),
            "checklist_total": int(self.checklist_total),
            "core_keyword_total": int(self.core_keyword_total),
            "core_matched_total": int(self.core_matched_total),
            "core_coverage_primary": round12(self.core_coverage_primary),
            "warning_total": int(self.warning_total),
            "blocking_total": int(self.blocking_total),
            "gate_state": self.gate_state,
            "weights_sum": round12(self.weights_sum),
            "mean_eligible_total": round12(self.mean_eligible_total),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SelectionSummary":
        return cls(
            candidate_total=int(_as_optional_int(
                payload.get("candidate_total")) or 0),
            journal_total=int(_as_optional_int(
                payload.get("journal_total")) or 0),
            conference_total=int(_as_optional_int(
                payload.get("conference_total")) or 0),
            eligible_total=int(_as_optional_int(
                payload.get("eligible_total")) or 0),
            ineligible_total=int(_as_optional_int(
                payload.get("ineligible_total")) or 0),
            scope_matched_total=int(_as_optional_int(
                payload.get("scope_matched_total")) or 0),
            type_matched_total=int(_as_optional_int(
                payload.get("type_matched_total")) or 0),
            primary_id=normalize_text(payload.get("primary_id") or ""),
            backup_id=normalize_text(payload.get("backup_id") or ""),
            backup_present=_as_bool(payload.get("backup_present"),
                                    default=False),
            primary_total=round12(_as_optional_float(
                payload.get("primary_total")) or 0.0),
            backup_total=round12(_as_optional_float(
                payload.get("backup_total")) or 0.0),
            rank_margin=round12(_as_optional_float(
                payload.get("rank_margin")) or 0.0),
            mandatory_total=int(_as_optional_int(
                payload.get("mandatory_total")) or 0),
            mandatory_satisfied=int(_as_optional_int(
                payload.get("mandatory_satisfied")) or 0),
            mandatory_missing=int(_as_optional_int(
                payload.get("mandatory_missing")) or 0),
            optional_total=int(_as_optional_int(
                payload.get("optional_total")) or 0),
            format_completeness=round12(_as_optional_float(
                payload.get("format_completeness")) or 0.0),
            checklist_total=int(_as_optional_int(
                payload.get("checklist_total")) or 0),
            core_keyword_total=int(_as_optional_int(
                payload.get("core_keyword_total")) or 0),
            core_matched_total=int(_as_optional_int(
                payload.get("core_matched_total")) or 0),
            core_coverage_primary=round12(_as_optional_float(
                payload.get("core_coverage_primary")) or 0.0),
            warning_total=int(_as_optional_int(
                payload.get("warning_total")) or 0),
            blocking_total=int(_as_optional_int(
                payload.get("blocking_total")) or 0),
            gate_state=normalize_text(payload.get("gate_state")
                                      or GATE_BACKUP_MISSING),
            weights_sum=round12(_as_optional_float(
                payload.get("weights_sum")) or 0.0),
            mean_eligible_total=round12(_as_optional_float(
                payload.get("mean_eligible_total")) or 0.0),
        )


@dataclass
class Violation:
    """一条记录级缺陷：blocking 使整步不合格，warning 只登记。"""

    code: str
    severity: str
    subject_id: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "subject_id": self.subject_id,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Violation":
        return cls(
            code=normalize_text(payload.get("code") or ""),
            severity=normalize_text(payload.get("severity")
                                    or SEVERITY_WARNING),
            subject_id=normalize_text(payload.get("subject_id") or ""),
            detail=display_text(payload.get("detail") or ""),
        )


@dataclass
class SelectionBundle:
    """一次遴选批次的完整结果（纯数据，无文件 IO）。"""

    config: dict[str, Any] = field(default_factory=dict)
    thresholds: dict[str, Any] = field(default_factory=dict)
    weights: dict[str, float] = field(default_factory=dict)
    as_of: str = ""
    run_ts: str = ""
    manuscript: ManuscriptProfile = field(default_factory=ManuscriptProfile)
    venues: list[VenueProfile] = field(default_factory=list)
    scores: list[VenueScore] = field(default_factory=list)
    primary_id: str = ""
    backup_id: str = ""
    checklist: list[FormatItem] = field(default_factory=list)
    guide_digest: dict[str, Any] = field(default_factory=dict)
    summary: SelectionSummary = field(default_factory=SelectionSummary)
    violations: list[Violation] = field(default_factory=list)
    upstream_check: dict[str, Any] = field(default_factory=dict)
    recompute_check: dict[str, Any] = field(default_factory=dict)
    fingerprint: str = ""
    synthetic: bool = False
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "config": dict(self.config),
            "thresholds": dict(self.thresholds),
            "weights": {str(k): round12(v)
                        for k, v in sorted(self.weights.items())},
            "as_of": self.as_of,
            "run_ts": self.run_ts,
            "manuscript": self.manuscript.to_dict(),
            "venues": [item.to_dict() for item in self.venues],
            "scores": [item.to_dict() for item in self.scores],
            "primary_id": self.primary_id,
            "backup_id": self.backup_id,
            "checklist": [item.to_dict() for item in self.checklist],
            "guide_digest": dict(self.guide_digest),
            "summary": self.summary.to_dict(),
            "violations": [item.to_dict() for item in self.violations],
            "upstream_check": dict(self.upstream_check),
            "recompute_check": dict(self.recompute_check),
            "fingerprint": self.fingerprint,
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SelectionBundle":
        raw_venues = payload.get("venues")
        raw_scores = payload.get("scores")
        raw_checklist = payload.get("checklist")
        raw_violations = payload.get("violations")
        weights = _as_mapping(payload.get("weights"))
        return cls(
            config=_as_mapping(payload.get("config")),
            thresholds=_as_mapping(payload.get("thresholds")),
            weights={str(k): round12(_as_optional_float(v) or 0.0)
                     for k, v in weights.items()},
            as_of=normalize_text(payload.get("as_of") or ""),
            run_ts=normalize_text(payload.get("run_ts") or ""),
            manuscript=ManuscriptProfile.from_dict(
                _as_mapping(payload.get("manuscript"))),
            venues=[VenueProfile.from_dict(row)
                    for row in (raw_venues or [])
                    if isinstance(row, Mapping)],
            scores=[VenueScore.from_dict(row)
                    for row in (raw_scores or [])
                    if isinstance(row, Mapping)],
            primary_id=normalize_text(payload.get("primary_id") or ""),
            backup_id=normalize_text(payload.get("backup_id") or ""),
            checklist=[FormatItem.from_dict(row)
                       for row in (raw_checklist or [])
                       if isinstance(row, Mapping)],
            guide_digest=_as_mapping(payload.get("guide_digest")),
            summary=SelectionSummary.from_dict(
                _as_mapping(payload.get("summary"))),
            violations=[Violation.from_dict(row)
                        for row in (raw_violations or [])
                        if isinstance(row, Mapping)],
            upstream_check=_as_mapping(payload.get("upstream_check")),
            recompute_check=_as_mapping(payload.get("recompute_check")),
            fingerprint=normalize_text(payload.get("fingerprint") or ""),
            synthetic=_as_bool(payload.get("synthetic"), default=False),
            notice=display_text(payload.get("notice") or ""),
        )

    # ---------- 查询辅助 ----------
    def score_of(self, venue_id: str) -> VenueScore | None:
        key = canonical_term(venue_id)
        for item in self.scores:
            if canonical_term(item.venue_id) == key:
                return item
        return None

    def venue_of(self, venue_id: str) -> VenueProfile | None:
        key = canonical_term(venue_id)
        for item in self.venues:
            if canonical_term(item.venue_id) == key:
                return item
        return None

    def primary(self) -> VenueScore | None:
        return self.score_of(self.primary_id)

    def backup(self) -> VenueScore | None:
        if not self.backup_id:
            return None
        return self.score_of(self.backup_id)

    def primary_venue(self) -> VenueProfile | None:
        return self.venue_of(self.primary_id)

    def ineligible_scores(self) -> list[VenueScore]:
        return [item for item in self.scores if not item.eligible]

    def blocking(self) -> list[Violation]:
        return [item for item in self.violations
                if item.severity == SEVERITY_BLOCKING]

    def mandatory_items(self) -> list[FormatItem]:
        return [item for item in self.checklist if item.mandatory]

    def mandatory_gaps(self) -> list[FormatItem]:
        return [item for item in self.checklist
                if item.mandatory and not item.satisfied()]

    def optional_items(self) -> list[FormatItem]:
        return [item for item in self.checklist if not item.mandatory]


# ---------------------------------------------------------------------------
# 6. 输入解析与 schema 校验（不合规立即抛领域异常，不静默兜底）
# ---------------------------------------------------------------------------


def _check_identifier(value: str, *, where: str) -> None:
    if not IDENT_PATTERN.match(str(value)):
        raise VenueInputError(f"{where} 编号非法：{value!r}")


def parse_keywords(raw: Any) -> list[Keyword]:
    """解析关键词：支持"字符串"或"对象"两种书写，权重限制在 (0, 1]。"""
    if not isinstance(raw, (list, tuple)):
        raise ManuscriptProfileError("manuscript.keywords 必须是列表")
    keywords: list[Keyword] = []
    for index, row in enumerate(raw):
        if isinstance(row, str):
            term = display_text(row)
            weight, core = 1.0, False
        elif isinstance(row, Mapping):
            term = display_text(row.get("term") or row.get("keyword") or "")
            parsed_weight = _as_optional_float(row.get("weight"))
            weight = 1.0 if parsed_weight is None else parsed_weight
            core = _as_bool(row.get("core"), default=False)
        else:
            raise ManuscriptProfileError(f"关键词第 {index + 1} 条类型不支持")
        if len(term) < 2:
            raise ManuscriptProfileError(
                f"关键词第 {index + 1} 条内容过短：{term!r}")
        if not (0.0 < weight <= 1.0):
            raise ManuscriptProfileError(
                f"关键词 {term!r} 的权重 {weight} 越界（须在 (0, 1]）")
        if not term_tokens(term):
            raise ManuscriptProfileError(
                f"关键词 {term!r} 无法切出有效记号（可能全是停用词）")
        keywords.append(Keyword(term=term, weight=round12(weight),
                                core=core))
    if not keywords:
        raise ManuscriptProfileError("manuscript.keywords 不能为空")
    # 同一规范词重复出现会导致覆盖率重复计数，直接拒绝而不是静默合并。
    seen: dict[str, int] = {}
    for index, keyword in enumerate(keywords):
        key = canonical_term(keyword.term)
        if key in seen:
            raise ManuscriptProfileError(
                f"关键词重复：{keyword.term!r}（第 {seen[key] + 1} 与 "
                f"第 {index + 1} 条）")
        seen[key] = index
    if not any(keyword.core for keyword in keywords):
        raise ManuscriptProfileError(
            f"{CODE_NO_CORE_KEYWORD}：至少需要一个核心关键词，"
            "否则无法判断 scope 是否匹配本研究成果")
    return keywords


def parse_manuscript(raw: Any) -> ManuscriptProfile:
    """解析并校验稿件画像；任何缺失都抛错，不补默认研究内容。"""
    payload = _require_mapping(raw, where="manuscript")
    manuscript = ManuscriptProfile.from_dict(payload)
    if not manuscript.manuscript_id:
        raise ManuscriptProfileError("manuscript.manuscript_id 不能为空")
    _check_identifier(manuscript.manuscript_id, where="稿件")
    if len(manuscript.title) < 6:
        raise ManuscriptProfileError(
            f"manuscript.title 过短（{len(manuscript.title)} 字），无法核对")
    if not manuscript.primary_field:
        raise ManuscriptProfileError("manuscript.primary_field 不能为空")
    if not manuscript.article_type:
        raise ManuscriptProfileError("manuscript.article_type 不能为空")
    manuscript.article_type = manuscript.article_type.lower()
    manuscript.keywords = parse_keywords(payload.get("keywords"))
    if manuscript.apc_budget_usd < 0:
        raise ManuscriptProfileError("manuscript.apc_budget_usd 不能为负")
    for key in ("word_count", "figure_count", "table_count",
                "reference_count"):
        if getattr(manuscript, key) < 0:
            raise ManuscriptProfileError(f"manuscript.{key} 不能为负")
    raw_caps = payload.get("capabilities")
    if raw_caps is not None and not isinstance(raw_caps, Mapping):
        raise ManuscriptProfileError("manuscript.capabilities 必须是对象")
    return manuscript


def parse_deadline(raw: Any, *, where: str) -> DeadlinePolicy:
    payload = _require_mapping(raw, where=f"{where}.deadline")
    deadline = DeadlinePolicy.from_dict(payload)
    if deadline.policy not in DEADLINE_POLICIES:
        raise VenueCatalogError(
            f"{where}.deadline.policy {deadline.policy!r} 不在 "
            f"{'/'.join(DEADLINE_POLICIES)} 内")
    if deadline.policy == DEADLINE_FIXED:
        if deadline.deadline_date() is None:
            raise VenueCatalogError(
                f"{where}.deadline.next_deadline 必须是 YYYY-MM-DD")
    elif deadline.next_deadline and deadline.deadline_date() is None:
        raise VenueCatalogError(
            f"{where}.deadline.next_deadline 书写非法（{deadline.next_deadline!r}）")
    return deadline


def parse_format_requirements(raw: Any, *, where: str) \
        -> list[FormatRequirement]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise VenueCatalogError(f"{where}.format_requirements 必须是列表")
    requirements: list[FormatRequirement] = []
    for index, row in enumerate(raw):
        if not isinstance(row, Mapping):
            raise VenueCatalogError(
                f"{where} 格式要求第 {index + 1} 条不是对象")
        item = FormatRequirement.from_dict(row)
        if not item.req_id:
            raise VenueCatalogError(
                f"{where} 格式要求第 {index + 1} 条缺 req_id")
        _check_identifier(item.req_id, where=f"{where} 格式要求")
        if not item.item:
            raise VenueCatalogError(
                f"{where} 格式要求 {item.req_id} 缺 item 描述")
        if not item.capability_key:
            raise VenueCatalogError(
                f"{where} 格式要求 {item.req_id} 缺 capability_key，"
                "无法核对稿件当前能力")
        requirements.append(item)
    seen: dict[str, int] = {}
    for index, item in enumerate(requirements):
        key = canonical_term(item.req_id)
        if key in seen:
            raise VenueCatalogError(
                f"{where} 格式要求 req_id 重复：{item.req_id!r}")
        seen[key] = index
    return requirements


def parse_venues(raw: Any, *, thresholds: Mapping[str, Any]) \
        -> list[VenueProfile]:
    if not isinstance(raw, (list, tuple)):
        raise VenueCatalogError("candidates 必须是列表")
    if len(raw) < int(thresholds.get("min_candidates", 2)):
        raise VenueCatalogError(
            f"{CODE_NO_CANDIDATES}：候选 venue 仅 {len(raw)} 个，少于下限 "
            f"{thresholds.get('min_candidates')}（验收要求至少一个备选）")
    venues: list[VenueProfile] = []
    for index, row in enumerate(raw):
        if not isinstance(row, Mapping):
            raise VenueCatalogError(f"候选 venue 第 {index + 1} 条不是对象")
        venue = VenueProfile.from_dict(row)
        where = f"候选 venue {venue.venue_id or index + 1}"
        if not venue.venue_id:
            raise VenueCatalogError(f"第 {index + 1} 个候选缺 venue_id")
        _check_identifier(venue.venue_id, where="候选 venue")
        if len(venue.name) < 4:
            raise VenueCatalogError(f"{where} 的 name 过短")
        if venue.kind not in VENUE_KINDS:
            raise VenueCatalogError(
                f"{where} 的 kind {venue.kind!r} 不在 "
                f"{'/'.join(VENUE_KINDS)} 内")
        if not venue.primary_field:
            raise VenueCatalogError(f"{where} 缺 primary_field")
        if not venue.scope_keywords:
            raise VenueCatalogError(f"{where} 的 scope_keywords 不能为空")
        if not venue.article_types:
            raise VenueCatalogError(f"{where} 的 article_types 不能为空")
        if venue.impact_factor < 0:
            raise VenueCatalogError(f"{where} 的 impact_factor 不能为负")
        if not (0.0 <= venue.acceptance_rate <= 1.0):
            raise VenueCatalogError(
                f"{where} 的 acceptance_rate 越界（须在 [0, 1]）")
        if venue.apc_usd < 0:
            raise VenueCatalogError(f"{where} 的 apc_usd 不能为负")
        venue.deadline = parse_deadline(row.get("deadline"), where=where)
        venue.format_requirements = parse_format_requirements(
            row.get("format_requirements"), where=where)
        if not venue.format_requirements:
            raise VenueCatalogError(
                f"venue {venue.venue_id} 的 format_requirements 不能为空："
                "没有格式要求就无法产出清单")
        if not isinstance(row.get("guide"), Mapping):
            raise VenueCatalogError(f"{where} 缺 guide 对象")
        venues.append(venue)
    seen: dict[str, int] = {}
    for index, venue in enumerate(venues):
        key = canonical_term(venue.venue_id)
        if key in seen:
            raise VenueCatalogError(
                f"{CODE_DUPLICATE_VENUE}：venue_id {venue.venue_id!r} 重复")
        seen[key] = index
    return venues


def build_thresholds(raw: Any) -> dict[str, Any]:
    """仅由输入阈值构造配置（纯函数）；未知键忽略，已知键严格校验。"""
    config: dict[str, Any] = copy.deepcopy(DEFAULT_THRESHOLDS)
    if raw is not None and not isinstance(raw, Mapping):
        raise ThresholdConfigError("thresholds 必须是对象")
    if isinstance(raw, Mapping):
        for key in DEFAULT_THRESHOLDS:
            if key in raw and raw[key] is not None:
                config[key] = raw[key]
    for key in ("min_scope_cosine", "min_core_coverage", "idf_smoothing",
                "optional_format_weight"):
        value = _as_optional_float(config.get(key))
        if value is None:
            raise ThresholdConfigError(f"thresholds.{key} 必须是数值")
        if key in ("min_scope_cosine", "min_core_coverage"):
            if not (0.0 <= value <= 1.0):
                raise ThresholdConfigError(
                    f"thresholds.{key} 须在 [0, 1]，收到 {value}")
        elif key == "idf_smoothing":
            if value <= 0.0:
                raise ThresholdConfigError("thresholds.idf_smoothing 必须 > 0")
        else:
            if not (0.0 <= value <= 1.0):
                raise ThresholdConfigError(
                    "thresholds.optional_format_weight 须在 [0, 1]")
        config[key] = round12(value)
    for key in ("min_candidates", "prep_days_min", "min_format_items"):
        value = _as_optional_int(config.get(key))
        if value is None or value < 1:
            raise ThresholdConfigError(f"thresholds.{key} 必须是 >= 1 的整数")
        config[key] = value
    apc_cap = _as_optional_float(config.get("max_primary_apc_usd"))
    if apc_cap is None or apc_cap < 0:
        raise ThresholdConfigError(
            "thresholds.max_primary_apc_usd 必须是 >= 0 的数值")
    config["max_primary_apc_usd"] = round12(apc_cap)
    return config


def effective_config(ctx: Any, raw_thresholds: Any) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config = build_thresholds(raw_thresholds)
    overrides = {
        "min_scope_cosine": ctx.config_value(
            "venue_min_scope_cosine", None),
        "min_core_coverage": ctx.config_value(
            "venue_min_core_coverage", None),
        "prep_days_min": ctx.config_value("venue_prep_days_min", None),
        "max_primary_apc_usd": ctx.config_value(
            "venue_max_primary_apc_usd", None),
    }
    for key, value in overrides.items():
        if value is None:
            continue
        if key == "prep_days_min":
            parsed = _as_optional_int(value)
            if parsed is None or parsed < 1:
                raise ThresholdConfigError(f"{key} 必须是 >= 1 的整数")
            config[key] = parsed
            continue
        parsed_float = _as_optional_float(value)
        if parsed_float is None or parsed_float < 0:
            raise ThresholdConfigError(f"{key} 必须是 >= 0 的数值")
        if key in ("min_scope_cosine", "min_core_coverage") \
                and parsed_float > 1.0:
            raise ThresholdConfigError(f"{key} 不能大于 1")
        config[key] = round12(parsed_float)
    return config


def normalize_weights(raw: Any) -> dict[str, float]:
    """把输入权重补齐、校验并归一化，保证 Σ=1。"""
    if raw is None:
        raw = {}
    if not isinstance(raw, Mapping):
        raise ThresholdConfigError("weights 必须是对象")
    values: dict[str, float] = {}
    for key in WEIGHT_KEYS:
        parsed = _as_optional_float(raw.get(key, DEFAULT_WEIGHTS[key]))
        if parsed is None:
            raise ThresholdConfigError(f"weights.{key} 必须是数值")
        if parsed < 0:
            raise ThresholdConfigError(f"weights.{key} 不能为负")
        values[key] = parsed
    total = sum(values.values())
    if total <= 0.0:
        raise ThresholdConfigError(
            "weights 全为 0：无法构造综合分，拒绝用默认值偷偷替代")
    return {key: round12(values[key] / total) for key in WEIGHT_KEYS}


# ---------------------------------------------------------------------------
# 7. 打分内核：子分、资格判定、排序
# ---------------------------------------------------------------------------


def quartile_component(quartile: str) -> float:
    """分区映射：Q1=1.00、Q2=0.75、Q3=0.50、Q4=0.25，未知 0.0。"""
    return QUARTILE_SCORE.get(str(quartile or "").strip().upper(),
                              QUARTILE_UNKNOWN_SCORE)


def impact_component(values: Sequence[float], value: float) -> float:
    """影响因子的对数刻度 min-max 归一；集合内全等时返回中立值 0.5。

    用 ln(1+IF) 而不是线性刻度，是为了避免高 IF 区间把小差异放大成
    决定性差距；全等时返回 0.5 而不是 1.0，避免"候选都一样"被算成满分。
    """
    numbers = [max(0.0, float(item)) for item in values]
    if len(numbers) < 2:
        return 0.5
    low = math.log(1.0 + min(numbers))
    high = math.log(1.0 + max(numbers))
    if high - low <= 1e-12:
        return 0.5
    target = math.log(1.0 + max(0.0, float(value)))
    return clamp01((target - low) / (high - low))


def article_type_component(article_type: str,
                           venue_types: Sequence[str]) -> float:
    """类型兼容：精确命中 1.0；venue 声明 any 记 0.6；不兼容 0.0。

    any 只给 0.6 而不是 1.0，因为"什么都能投"的 venue 通常意味着范围更宽，
    对本研究成果的针对性弱于明确列入该类型的 venue。
    """
    target = str(article_type or "").strip().lower()
    types = [str(item).strip().lower() for item in venue_types]
    if not target or not types:
        return 0.0
    if target in types:
        return 1.0
    if ARTICLE_TYPE_ANY in types:
        return 0.6
    return 0.0


def format_component(requirements: Sequence[FormatRequirement],
                     capabilities: Mapping[str, bool],
                     optional_weight: float) -> float:
    """格式可满足度：必备项权重 1，可选项权重 optional_weight。

    未登记的能力键按"未满足"计 0，因为"没写"不能当成"已具备"。
    """
    total = 0.0
    satisfied = 0.0
    for item in requirements:
        weight = 1.0 if item.mandatory else max(0.0, float(optional_weight))
        total += weight
        if bool(capabilities.get(item.capability_key, False)):
            satisfied += weight
    return round12(safe_ratio(satisfied, total))


def oa_component(preferred: bool, venue_open_access: bool) -> float:
    """OA 政策：稿件偏好 OA 时要求 venue 支持 OA；未偏好则不构成约束。"""
    if not preferred:
        return 1.0
    return 1.0 if venue_open_access else 0.0


def affordable_apc(budget: float, cap: float) -> float:
    """可承受费用上限：取稿件预算与全局限额中的较小者（预算为 0 视作未登记）。"""
    candidates = [float(cap)]
    if budget > 0:
        candidates.append(float(budget))
    return min(candidates)


def apc_component(apc_usd: float, budget: float, cap: float) -> float:
    return 1.0 if float(apc_usd) <= affordable_apc(budget, cap) + 1e-9 else 0.0


def deadline_component(deadline: DeadlinePolicy, as_of: date,
                       prep_days: int) -> float:
    """截止可行性：rolling=1；固定日期不早于 as_of+准备窗=1；否则 0。"""
    if not deadline.is_fixed():
        return 1.0
    target = deadline.deadline_date()
    if target is None:
        return 0.0
    return 1.0 if target >= add_days(as_of, prep_days) else 0.0


def eligibility_codes(scope_cosine: float, core_cov: float,
                      type_score: float,
                      requirements: Sequence[FormatRequirement],
                      deadline_ok: float,
                      thresholds: Mapping[str, Any]) -> list[str]:
    """资格判定：只返回原因代码，不改写分数（排序前统一使用）。"""
    codes: list[str] = []
    if scope_cosine < float(thresholds["min_scope_cosine"]) \
            or core_cov < float(thresholds["min_core_coverage"]):
        codes.append(CODE_SCOPE_MISMATCH)
    if type_score <= 0.0:
        codes.append(CODE_TYPE_INCOMPATIBLE)
    if len(requirements) < int(thresholds["min_format_items"]):
        codes.append(CODE_FORMAT_SPEC_ABSENT)
    if deadline_ok <= 0.0:
        codes.append(CODE_DEADLINE_TOO_SOON)
    return sorted(set(codes))


def score_venue(manuscript: ManuscriptProfile, venue: VenueProfile,
                weights: Mapping[str, float],
                thresholds: Mapping[str, Any],
                as_of: date,
                cosine: float,
                impact_values: Sequence[float]) -> VenueScore:
    """计算单个候选的资格与五项子分（纯函数，可独立复算）。"""
    coverage, matched_core, _all_core = core_coverage(
        manuscript.keywords, venue.tokens())
    overlap = weighted_overlap(manuscript.keywords, venue.tokens())
    matched_keywords = [
        keyword.term for keyword in manuscript.keywords
        if term_tokens(keyword.term) and term_tokens(keyword.term) <= venue.tokens()
    ]
    scope_score = round12(SCOPE_CORE_SHARE * coverage
                          + SCOPE_COSINE_SHARE * cosine)
    type_score = article_type_component(manuscript.article_type,
                                       venue.article_types)
    format_score = format_component(
        venue.format_requirements, manuscript.capabilities,
        float(thresholds["optional_format_weight"]))
    quartile = quartile_component(venue.quartile)
    impact = impact_component(impact_values, venue.impact_factor)
    metrics_score = round12(METRIC_QUARTILE_SHARE * quartile
                            + METRIC_IMPACT_SHARE * impact)
    oa = oa_component(manuscript.open_access_preferred, venue.open_access)
    apc = apc_component(venue.apc_usd, manuscript.apc_budget_usd,
                        float(thresholds["max_primary_apc_usd"]))
    deadline_ok = deadline_component(venue.deadline, as_of,
                                     int(thresholds["prep_days_min"]))
    policy_score = round12(mean_of([oa, apc, deadline_ok]))
    total = round12(
        float(weights[WEIGHT_SCOPE]) * scope_score
        + float(weights[WEIGHT_TYPE]) * type_score
        + float(weights[WEIGHT_FORMAT]) * format_score
        + float(weights[WEIGHT_METRICS]) * metrics_score
        + float(weights[WEIGHT_POLICY]) * policy_score
    )
    mandatory = venue.mandatory_requirements()
    satisfied_mandatory = sum(
        1 for item in mandatory
        if bool(manuscript.capabilities.get(item.capability_key, False)))
    codes = eligibility_codes(cosine, coverage, type_score,
                              venue.format_requirements, deadline_ok,
                              thresholds)
    return VenueScore(
        venue_id=venue.venue_id,
        name=venue.name,
        kind=venue.kind,
        eligible=not codes,
        eligibility_codes=codes,
        scope_cosine=round12(cosine),
        core_coverage=round12(coverage),
        weighted_overlap=round12(overlap),
        scope_score=scope_score,
        type_score=round12(type_score),
        format_score=format_score,
        metrics_score=metrics_score,
        policy_score=policy_score,
        total=total,
        rank=0,
        mandatory_total=len(mandatory),
        mandatory_satisfied=satisfied_mandatory,
        matched_core_terms=list(matched_core),
        matched_keyword_terms=matched_keywords,
        quartile_component=round12(quartile),
        impact_component=round12(impact),
        oa_component=round12(oa),
        apc_component=round12(apc),
        deadline_component=round12(deadline_ok),
    )


def rank_key(score: VenueScore) -> tuple[float, float, int, str]:
    """排序键：总分降、scope 余弦降、必备满足数降、编号升（完全确定）。"""
    return (-round12(score.total), -round12(score.scope_cosine),
            -int(score.mandatory_satisfied), score.venue_id)


def rank_eligible(scores: Sequence[VenueScore]) -> list[VenueScore]:
    """只对合格候选排序并写入 1..n 的名次；不合格候选 rank 保持 0。"""
    ordered = sorted((item for item in scores if item.eligible), key=rank_key)
    for index, item in enumerate(ordered, start=1):
        item.rank = index
    return ordered


def score_all(manuscript: ManuscriptProfile,
              venues: Sequence[VenueProfile],
              weights: Mapping[str, float],
              thresholds: Mapping[str, Any],
              as_of: date) -> list[VenueScore]:
    """对全部候选打分（含不合格者），并按输入顺序返回。"""
    cosines = scope_similarities(manuscript, venues,
                                 float(thresholds["idf_smoothing"]))
    impact_values = [venue.impact_factor for venue in venues]
    return [
        score_venue(manuscript, venue, weights, thresholds, as_of,
                    cosines.get(venue.venue_id, 0.0), impact_values)
        for venue in venues
    ]


# ---------------------------------------------------------------------------
# 8. 格式清单、模板登记与指南摘要
# ---------------------------------------------------------------------------


def build_checklist(manuscript: ManuscriptProfile,
                    venue: VenueProfile) -> list[FormatItem]:
    """把 venue 声明的每条格式要求展开成带状态的待办项。

    排序规则：必备项在前、同组内按 req_id 升序；seq 从 1 连续编号，便于
    下游与人工逐条勾选。状态映射：能力为 True -> satisfied；False ->
    missing；缺键 -> unknown（缺键不等于满足）。
    """
    ordered = sorted(venue.format_requirements,
                     key=lambda item: (0 if item.mandatory else 1,
                                       canonical_term(item.req_id)))
    items: list[FormatItem] = []
    for index, requirement in enumerate(ordered, start=1):
        capability = manuscript.capability(requirement.capability_key)
        if capability is True:
            status = STATUS_SATISFIED
            state = "true"
            action = "保持现状，投稿前按官方模板复核一次"
        elif capability is False:
            status = STATUS_MISSING
            state = "false"
            action = (f"补齐能力 {requirement.capability_key} 以满足 "
                      f"{requirement.req_id}")
        else:
            status = STATUS_UNKNOWN
            state = "absent"
            action = (f"登记稿件对 {requirement.capability_key} 的当前情况，"
                      f"再判定 {requirement.req_id}")
        items.append(FormatItem(
            seq=index,
            req_id=requirement.req_id,
            item=requirement.item,
            category=requirement.category,
            mandatory=requirement.mandatory,
            capability_key=requirement.capability_key,
            capability_state=state,
            status=status,
            action=action,
            detail=requirement.detail,
        ))
    return items


def assert_checklist_coverage(checklist: Sequence[FormatItem],
                              venue: VenueProfile) -> None:
    """断言清单覆盖集合与 venue 声明集合完全一致（不漏项、不增项）。"""
    declared = [canonical_term(item.req_id)
                for item in venue.format_requirements]
    listed = [canonical_term(item.req_id) for item in checklist]
    if len(declared) != len(set(declared)):
        raise FormatCoverageError(
            f"venue {venue.venue_id} 的格式要求 req_id 存在重复，无法核对覆盖")
    if set(declared) != set(listed):
        missing = sorted(set(declared) - set(listed))
        extra = sorted(set(listed) - set(declared))
        raise FormatCoverageError(
            f"格式清单与 venue {venue.venue_id} 声明不一致："
            f"缺 {missing}，多 {extra}")
    if len(listed) != len(set(listed)):
        raise FormatCoverageError("格式清单内 req_id 重复")


def build_guide_digest(venue: VenueProfile) -> dict[str, Any]:
    """指南摘要：只汇总输入给出的字段，并计算可复算的 SHA-256。"""
    guide = dict(venue.guide)
    requirement_pairs = [[item.req_id, bool(item.mandatory)]
                         for item in sorted(
                             venue.format_requirements,
                             key=lambda row: canonical_term(row.req_id))]
    parts = {part: str(venue.template_sources.get(part, "")).strip()
             for part in TEMPLATE_PARTS}
    provided = sorted(part for part, value in parts.items() if value)
    missing = sorted(part for part, value in parts.items() if not value)
    categories = sorted({item.category for item in venue.format_requirements
                         if item.category})
    digest_payload = {
        "venue_id": venue.venue_id,
        "guide": guide,
        "requirements": requirement_pairs,
    }
    return {
        "venue_id": venue.venue_id,
        "venue_name": venue.name,
        "guide_fields": sorted(guide),
        "guide_field_total": len(guide),
        "guide": guide,
        "requirement_total": len(venue.format_requirements),
        "mandatory_total": sum(1 for item in venue.format_requirements
                               if item.mandatory),
        "optional_total": sum(1 for item in venue.format_requirements
                              if not item.mandatory),
        "categories": categories,
        "template_parts": parts,
        "template_parts_provided": provided,
        "template_parts_missing": missing,
        "template_completeness": round12(
            safe_ratio(len(provided), len(TEMPLATE_PARTS))),
        "digest": sha256_obj(digest_payload),
    }


def build_template_manifest(bundle: SelectionBundle) -> dict[str, Any]:
    """模板来源登记：有则登记来源标识，无则给出获取动作（不联网）。"""
    venue = bundle.primary_venue()
    if venue is None:
        raise FormatCoverageError("主投 venue 未确定，无法生成模板登记")
    parts: list[dict[str, Any]] = []
    for part in TEMPLATE_PARTS:
        ref = str(venue.template_sources.get(part, "")).strip()
        provided = bool(ref)
        parts.append({
            "part": part,
            "part_label": TEMPLATE_PART_LABELS[part],
            "reference": ref,
            "provided": provided,
            "checked": False,
            "action": ("按来源标识获取并向作者确认版本"
                       if provided else
                       "研究者从 venue 官方站点获取后登记来源"),
        })
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "run_ts": bundle.run_ts,
        "venue_id": venue.venue_id,
        "venue_name": venue.name,
        "parts": parts,
        "provided_parts": [item["part"] for item in parts
                           if item["provided"]],
        "missing_parts": [item["part"] for item in parts
                          if not item["provided"]],
        "download_performed": False,
        "note": ("本步骤不联网：reference 只记录输入中给出的来源标识，"
                 "下载与版本核对由研究者在官网完成，程序不伪造链接"),
        "data_origin": ("SYNTHETIC_SELFTEST" if bundle.synthetic
                        else "RESEARCHER_INPUT"),
    }


# ---------------------------------------------------------------------------
# 9. 总账、门禁、违规登记与主流程
# ---------------------------------------------------------------------------


def build_violations(bundle: SelectionBundle,
                     thresholds: Mapping[str, Any]) -> list[Violation]:
    """登记记录级缺陷：全部由数据算出，不写死任何 venue。"""
    violations: list[Violation] = []
    manuscript = bundle.manuscript
    used_capabilities: set[str] = set()
    for venue in bundle.venues:
        for requirement in venue.format_requirements:
            used_capabilities.add(requirement.capability_key)
        if venue.quartile not in QUARTILE_SCORE:
            violations.append(Violation(
                code=CODE_UNKNOWN_QUARTILE, severity=SEVERITY_WARNING,
                subject_id=venue.venue_id,
                detail=(f"venue {venue.venue_id} 的分区 "
                        f"{venue.quartile!r} 不在 "
                        f"{'/'.join(sorted(QUARTILE_SCORE))} 内，"
                        "计量子分只按影响因子计算")))
        if venue.acceptance_rate <= 0.0:
            violations.append(Violation(
                code=CODE_MISSING_ACCEPTANCE, severity=SEVERITY_WARNING,
                subject_id=venue.venue_id,
                detail=f"venue {venue.venue_id} 未登记接收率，风险提示缺失"))
        elif venue.acceptance_rate < 0.15:
            violations.append(Violation(
                code=CODE_LOW_ACCEPTANCE, severity=SEVERITY_WARNING,
                subject_id=venue.venue_id,
                detail=(f"venue {venue.venue_id} 接收率 "
                        f"{venue.acceptance_rate:.3f} 低于 0.15，"
                        "仅作风险提示，不计入总分")))
        limit = affordable_apc(manuscript.apc_budget_usd,
                               float(thresholds["max_primary_apc_usd"]))
        if venue.apc_usd > limit + 1e-9:
            violations.append(Violation(
                code=CODE_APC_OVER_BUDGET, severity=SEVERITY_WARNING,
                subject_id=venue.venue_id,
                detail=(f"venue {venue.venue_id} 的 APC "
                        f"{venue.apc_usd:.0f} 超过可承受上限 {limit:.0f}")))
        if len(venue.format_requirements) < int(
                thresholds["min_format_items"]):
            violations.append(Violation(
                code=CODE_SHORT_FORMAT_LIST, severity=SEVERITY_WARNING,
                subject_id=venue.venue_id,
                detail=(f"venue {venue.venue_id} 只列出 "
                        f"{len(venue.format_requirements)} 条格式要求，"
                        "清单可能不完整，需按官方指南补录")))
    for key in sorted(manuscript.capabilities):
        if key not in used_capabilities:
            violations.append(Violation(
                code=CODE_CAPABILITY_UNUSED, severity=SEVERITY_WARNING,
                subject_id=key,
                detail=(f"稿件能力键 {key} 未被任何候选 venue 的格式要求"
                        "引用，可能拼写不一致")))
    if bundle.backup() is None:
        violations.append(Violation(
            code=CODE_BACKUP_MISSING, severity=SEVERITY_BLOCKING,
            subject_id="backup",
            detail=("合格候选不足两个：验收要求至少一个备选 venue，"
                    "当前只有主投")))
    primary = bundle.primary_venue()
    if primary is not None:
        for part in TEMPLATE_PARTS:
            if not str(primary.template_sources.get(part, "")).strip():
                violations.append(Violation(
                    code=CODE_TEMPLATE_MISSING, severity=SEVERITY_WARNING,
                    subject_id=f"{primary.venue_id}/{part}",
                    detail=(f"主投 venue 未提供 {TEMPLATE_PART_LABELS[part]} "
                            "来源标识，需研究者从官方站点获取")))
    return violations


def sort_violations(violations: Sequence[Violation]) -> list[Violation]:
    return sorted(violations,
                  key=lambda item: (VIOLATION_ORDER.get(item.severity, 9),
                                    item.code, item.subject_id, item.detail))


def summarize_violation_codes(violations: Sequence[Violation]) \
        -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in violations:
        counts[item.code] = counts.get(item.code, 0) + 1
    return dict(sorted(counts.items()))


def compute_gate(bundle: SelectionBundle) -> str:
    """门禁：备选缺失 > 必备格式缺口 > 就绪。"""
    if not bundle.summary.backup_present:
        return GATE_BACKUP_MISSING
    if bundle.mandatory_gaps():
        return GATE_READY_WITH_GAPS
    return GATE_READY


def compute_summary(bundle: SelectionBundle,
                    eligible_ordered: Sequence[VenueScore]) -> SelectionSummary:
    """总账：候选构成、资格构成、主备分差、必备缺口与权重和。"""
    primary = bundle.primary()
    backup = bundle.backup()
    mandatory = bundle.mandatory_items()
    mandatory_satisfied = sum(1 for item in mandatory if item.satisfied())
    mandatory_missing = len(mandatory) - mandatory_satisfied
    core_total = len(bundle.manuscript.core_keywords())
    core_matched = len(primary.matched_core_terms) if primary else 0
    blocking = sum(1 for item in bundle.violations
                   if item.severity == SEVERITY_BLOCKING)
    warning = sum(1 for item in bundle.violations
                  if item.severity == SEVERITY_WARNING)
    return SelectionSummary(
        candidate_total=len(bundle.venues),
        journal_total=sum(1 for item in bundle.venues
                          if item.kind == "journal"),
        conference_total=sum(1 for item in bundle.venues
                             if item.kind == "conference"),
        eligible_total=len(eligible_ordered),
        ineligible_total=len(bundle.venues) - len(eligible_ordered),
        scope_matched_total=sum(1 for item in bundle.scores
                                if CODE_SCOPE_MISMATCH
                                not in item.eligibility_codes),
        type_matched_total=sum(1 for item in bundle.scores
                               if CODE_TYPE_INCOMPATIBLE
                               not in item.eligibility_codes),
        primary_id=primary.venue_id if primary else "",
        backup_id=backup.venue_id if backup else "",
        backup_present=backup is not None,
        primary_total=round12(primary.total if primary else 0.0),
        backup_total=round12(backup.total if backup else 0.0),
        rank_margin=round12((primary.total - backup.total)
                            if primary and backup else 0.0),
        mandatory_total=len(mandatory),
        mandatory_satisfied=mandatory_satisfied,
        mandatory_missing=mandatory_missing,
        optional_total=len(bundle.checklist) - len(mandatory),
        format_completeness=round12(safe_ratio(mandatory_satisfied,
                                               len(mandatory))),
        checklist_total=len(bundle.checklist),
        core_keyword_total=core_total,
        core_matched_total=core_matched,
        core_coverage_primary=round12(safe_ratio(core_matched, core_total)),
        warning_total=warning,
        blocking_total=blocking,
        gate_state=bundle.summary.gate_state,
        weights_sum=round12(sum(bundle.weights.values())),
        mean_eligible_total=round12(mean_of(
            [item.total for item in eligible_ordered])),
    )


def selection_fingerprint(bundle: SelectionBundle) -> str:
    """选择指纹：主备、分数、清单状态、权重与指南摘要的确定性哈希。"""
    payload = {
        "as_of": bundle.as_of,
        "weights": bundle.weights,
        "primary_id": bundle.primary_id,
        "backup_id": bundle.backup_id,
        "scores": [[item.venue_id, item.total, item.eligible, item.rank]
                   for item in bundle.scores],
        "checklist": [[item.req_id, item.status] for item in bundle.checklist],
        "guide_digest": bundle.guide_digest.get("digest", ""),
    }
    return sha256_obj(round_floats(payload))


def plan_selection(payload: Mapping[str, Any], *,
                   config: Mapping[str, Any] | None = None,
                   run_ts: str = "",
                   with_recompute: bool = True) -> SelectionBundle:
    """纯函数主流程：解析 -> 打分 -> 资格 -> 排序 -> 清单 -> 总账。

    同一输入 + 同一 thresholds + 同一 run_ts 两次调用结果必须逐字段一致
    （无文件 IO、无随机、无网络）。批次时间戳必须显式给出，避免把
    "两次运行时间不同导致哈希不同"误判为记录被改写。
    """
    if not isinstance(payload, Mapping):
        raise VenueInputError("081_input 顶层必须是对象")
    thresholds = (dict(config) if config is not None
                  else build_thresholds(payload.get("thresholds")))
    ts = normalize_text(run_ts or payload.get("generated_at") or "")
    if not ts:
        raise VenueInputError("plan_selection 需要显式的批次时间戳 run_ts")
    as_of = parse_iso_date(payload.get("as_of")) or parse_iso_date(ts[:10])
    if as_of is None:
        raise VenueInputError("081_input 需要一个 YYYY-MM-DD 的 as_of")
    manuscript = parse_manuscript(payload.get("manuscript"))
    venues = parse_venues(payload.get("candidates"), thresholds=thresholds)
    weights = normalize_weights(payload.get("weights"))
    scores = score_all(manuscript, venues, weights, thresholds, as_of)
    ordered = rank_eligible(scores)
    if not ordered:
        codes = sorted({code for item in scores
                        for code in item.eligibility_codes})
        raise NoEligibleVenueError(
            "全部候选都不满足硬门槛，无法给出主投 venue："
            + "、".join(codes)
            + "。请补充候选或先修正 scope/类型/格式/截止字段。", codes)
    primary = ordered[0]
    backup = ordered[1] if len(ordered) > 1 else None
    primary_venue = next(item for item in venues
                         if canonical_term(item.venue_id)
                         == canonical_term(primary.venue_id))
    checklist = build_checklist(manuscript, primary_venue)
    assert_checklist_coverage(checklist, primary_venue)
    guide_digest = build_guide_digest(primary_venue)
    bundle = SelectionBundle(
        config=dict(thresholds),
        thresholds=dict(thresholds),
        weights=dict(weights),
        as_of=as_of.isoformat(),
        run_ts=ts,
        manuscript=manuscript,
        venues=[VenueProfile.from_dict(item.to_dict()) for item in venues],
        scores=scores,
        primary_id=primary.venue_id,
        backup_id=backup.venue_id if backup else "",
        checklist=checklist,
        guide_digest=guide_digest,
        synthetic=_as_bool(payload.get("synthetic"), default=False),
        notice=display_text(payload.get("notice") or ""),
    )
    bundle.violations = sort_violations(build_violations(bundle, thresholds))
    summary = compute_summary(bundle, ordered)
    bundle.summary = summary
    summary.gate_state = compute_gate(bundle)
    bundle.summary = summary
    bundle.fingerprint = selection_fingerprint(bundle)
    bundle.recompute_check = (
        recompute_bundle(payload, thresholds, bundle, ts)
        if with_recompute else
        {"ok": True, "skipped": True,
         "checked_scores": len(scores),
         "mismatches": []})
    return bundle


def recompute_bundle(payload: Mapping[str, Any],
                     thresholds: Mapping[str, Any],
                     reference: SelectionBundle,
                     run_ts: str) -> dict[str, Any]:
    """独立第二遍：同输入同阈值同时间戳重跑，逐项比对。"""
    fresh = plan_selection(payload, config=thresholds, run_ts=run_ts,
                           with_recompute=False)
    mismatches: list[str] = []
    if [item.to_dict() for item in fresh.scores] \
            != [item.to_dict() for item in reference.scores]:
        mismatches.append("打分表与重算不一致")
    if [item.to_dict() for item in fresh.checklist] \
            != [item.to_dict() for item in reference.checklist]:
        mismatches.append("格式清单与重算不一致")
    if fresh.primary_id != reference.primary_id:
        mismatches.append("主投 venue 与重算不一致")
    if fresh.backup_id != reference.backup_id:
        mismatches.append("备选 venue 与重算不一致")
    if round_floats(fresh.summary.to_dict()) \
            != round_floats(reference.summary.to_dict()):
        mismatches.append("总账与重算不一致")
    if fresh.fingerprint != reference.fingerprint:
        mismatches.append("选择指纹与重算不一致")
    if fresh.guide_digest.get("digest") \
            != reference.guide_digest.get("digest"):
        mismatches.append("指南摘要哈希与重算不一致")
    if [item.to_dict() for item in fresh.violations] \
            != [item.to_dict() for item in reference.violations]:
        mismatches.append("违规清单与重算不一致")
    return {
        "ok": not mismatches,
        "checked_scores": len(fresh.scores),
        "checked_checklist": len(fresh.checklist),
        "mismatches": mismatches,
        "recomputed_fingerprint": fresh.fingerprint,
    }


def compare_approval_ref(manuscript: ManuscriptProfile,
                         upstream: Mapping[str, Any]) -> dict[str, Any]:
    """把稿件画像声明的已放行主张编号与上游 080 放行清单做交叉核对。

    只登记事实：声明为空或上游不可用时 cross_checked=False，不推断结论。
    """
    declared = [str(item).strip() for item in
                (manuscript.approval_ref.get("released_claim_ids") or [])
                if str(item).strip()]
    released = [str(item).strip() for item in
                (upstream.get("released_claim_ids") or [])
                if str(item).strip()]
    if not declared:
        return {
            "cross_checked": False,
            "reason": "输入未声明已放行主张编号，仅记录上游放行数量",
            "declared_total": 0,
            "upstream_total": len(released),
            "only_declared": [],
            "only_upstream": [],
        }
    if not upstream.get("available") or not upstream.get("record_parsed"):
        return {
            "cross_checked": False,
            "reason": "上游 080 记录不可用或不可解析，未做编号交叉核对",
            "declared_total": len(declared),
            "upstream_total": len(released),
            "only_declared": [],
            "only_upstream": [],
        }
    declared_keys = {canonical_term(item) for item in declared}
    released_keys = {canonical_term(item) for item in released}
    only_declared = sorted(declared_keys - released_keys)
    only_upstream = sorted(released_keys - declared_keys)
    return {
        "cross_checked": True,
        "reason": ("已按编号集合比对稿件声明与上游放行清单"
                   if not (only_declared or only_upstream) else
                   "稿件声明与上游放行清单存在编号差异，需人工确认以哪份为准"),
        "declared_total": len(declared_keys),
        "upstream_total": len(released_keys),
        "only_declared": only_declared,
        "only_upstream": only_upstream,
    }


# ---------------------------------------------------------------------------
# 10. 渲染：主报告、CSV 行、结构化 payload
# ---------------------------------------------------------------------------


def candidate_rows(bundle: SelectionBundle) -> list[dict[str, Any]]:
    """候选打分表 CSV 行：不合格候选也保留，便于复核为何落选。"""
    rows: list[dict[str, Any]] = []
    ordered = sorted(bundle.scores,
                     key=lambda item: (0 if item.eligible else 1,
                                       item.rank if item.rank else 999,
                                       item.venue_id))
    for score in ordered:
        venue = bundle.venue_of(score.venue_id)
        rows.append({
            "rank": score.rank,
            "venue_id": score.venue_id,
            "name": score.name,
            "kind": score.kind,
            "primary_field": venue.primary_field if venue else "",
            "eligible": int(score.eligible),
            "eligibility_codes": "、".join(score.eligibility_codes),
            "scope_cosine": score.scope_cosine,
            "core_coverage": score.core_coverage,
            "weighted_overlap": score.weighted_overlap,
            "scope_score": score.scope_score,
            "type_score": score.type_score,
            "format_score": score.format_score,
            "metrics_score": score.metrics_score,
            "policy_score": score.policy_score,
            "total": score.total,
            "impact_factor": venue.impact_factor if venue else 0.0,
            "quartile": venue.quartile if venue else "",
            "acceptance_rate": venue.acceptance_rate if venue else 0.0,
            "open_access": int(bool(venue.open_access)) if venue else 0,
            "apc_usd": venue.apc_usd if venue else 0.0,
            "deadline_policy": venue.deadline.policy if venue else "",
            "next_deadline": venue.deadline.next_deadline if venue else "",
            "mandatory_total": score.mandatory_total,
            "mandatory_satisfied": score.mandatory_satisfied,
            "matched_core_terms": "、".join(score.matched_core_terms),
        })
    return rows


def checklist_rows(bundle: SelectionBundle) -> list[dict[str, Any]]:
    """格式清单 CSV 行：字段与 CHECKLIST_FIELDS 严格对应。"""
    return [{
        "seq": item.seq,
        "req_id": item.req_id,
        "item": item.item,
        "category": item.category,
        "mandatory": int(bool(item.mandatory)),
        "capability_key": item.capability_key,
        "capability_state": item.capability_state,
        "status": item.status,
        "action": item.action,
    } for item in bundle.checklist]


def render_overview_section(bundle: SelectionBundle,
                            upstream: Mapping[str, Any],
                            ctx: Any) -> list[str]:
    spec = spec_of(STEP_NUM)
    summary = bundle.summary
    lines: list[str] = []
    lines.append(f"- 步骤：{spec.number}/100 · `{spec.slug}`")
    lines.append(f"- 运行模式：`{getattr(ctx, 'mode', 'offline')}`")
    lines.append(f"- 职责：{spec.duty}")
    lines.append(f"- 输入：{spec.inputs}；本批读取 `{INPUT_NAME}.json`")
    lines.append(f"- 输出：{spec.outputs}")
    lines.append(f"- 验收：{spec.acceptance}")
    lines.append(f"- 批次时间戳：`{bundle.run_ts}` · 数据基准日："
                 f"`{bundle.as_of}`")
    lines.append(
        f"- 数据来源：`{'SYNTHETIC_SELFTEST' if bundle.synthetic else 'RESEARCHER_INPUT'}`"
        + (f"（{bundle.notice}）" if bundle.notice else ""))
    lines.append("")
    lines.append(io.markdown_table(
        ["口径项", "数值"],
        [["候选 venue", summary.candidate_total],
         ["其中期刊 / 会议", f"{summary.journal_total} / "
                            f"{summary.conference_total}"],
         ["合格候选", summary.eligible_total],
         ["不合格候选", summary.ineligible_total],
         ["scope 通过硬门槛", summary.scope_matched_total],
         ["类型兼容候选", summary.type_matched_total],
         ["主投 venue", summary.primary_id or "未定"],
         ["备选 venue", summary.backup_id or "缺失"],
         ["主备分差", fmt_number(summary.rank_margin)],
         ["主投必备格式项", f"{summary.mandatory_satisfied}/"
                          f"{summary.mandatory_total}"],
         ["必备缺口", summary.mandatory_missing],
         ["格式清单条数", summary.checklist_total],
         ["核心关键词命中", f"{summary.core_matched_total}/"
                          f"{summary.core_keyword_total}"],
         ["权重和", fmt_number(summary.weights_sum)],
         ["提醒级缺陷", summary.warning_total],
         ["阻断级缺陷", summary.blocking_total]]))
    lines.append("")
    lines.append(f"门禁状态：`{summary.gate_state}` — "
                 f"{GATE_LABELS.get(summary.gate_state, '')}")
    lines.append("")
    lines.append(f"上游 080 确认稿："
                 f"`{'可用' if upstream.get('available') else '不可用'}` · "
                 f"{upstream.get('reason', '')}")
    lines.append("")
    lines.append(io.markdown_table(
        ["权重项", "权重", "口径"],
        [[key, fmt_number(bundle.weights.get(key, 0.0)),
          WEIGHT_LABELS[key]] for key in WEIGHT_KEYS]))
    lines.append("")
    lines.append(io.markdown_table(
        ["阈值项", "取值", "用途"],
        [["min_scope_cosine", fmt_number(
            bundle.thresholds.get("min_scope_cosine")),
          "scope 余弦低于此值判为范围不匹配"],
         ["min_core_coverage", fmt_number(
             bundle.thresholds.get("min_core_coverage")),
          "核心关键词覆盖率低于此值判为范围不匹配"],
         ["min_candidates", bundle.thresholds.get("min_candidates"),
          "候选数量下限（含备选）"],
         ["prep_days_min", bundle.thresholds.get("prep_days_min"),
          "固定截止日期距基准日的最小准备天数"],
         ["max_primary_apc_usd", fmt_number(
             bundle.thresholds.get("max_primary_apc_usd")),
          "可承受 APC 上限（与稿件预算取较小者）"],
         ["optional_format_weight", fmt_number(
             bundle.thresholds.get("optional_format_weight")),
          "可选项在格式可满足度中的权重"],
         ["idf_smoothing", fmt_number(
             bundle.thresholds.get("idf_smoothing")),
          "TF-IDF 的 IDF 平滑系数"],
         ["min_format_items", bundle.thresholds.get("min_format_items"),
          "venue 至少列出的格式要求条数"]]))
    lines.append("")
    return lines


def render_manuscript_section(bundle: SelectionBundle) -> list[str]:
    manuscript = bundle.manuscript
    lines: list[str] = []
    lines.append(io.markdown_table(
        ["稿件项", "值"],
        [["稿件编号", manuscript.manuscript_id],
         ["标题", manuscript.title],
         ["主领域", manuscript.primary_field],
         ["成果类型", manuscript.article_type],
         ["正文词数", manuscript.word_count],
         ["图 / 表", f"{manuscript.figure_count} / "
                     f"{manuscript.table_count}"],
         ["参考文献", manuscript.reference_count],
         ["偏好开放获取", "是" if manuscript.open_access_preferred else "否"],
         ["APC 预算（USD）", fmt_number(manuscript.apc_budget_usd)],
         ["关键词数 / 核心词数",
          f"{len(manuscript.keywords)} / "
          f"{len(manuscript.core_keywords())}"]]))
    lines.append("")
    lines.append("主题关键词（权重与核心标记均由输入给出，程序不调整）：")
    lines.append("")
    lines.append(io.markdown_table(
        ["关键词", "规范形", "权重", "核心", "记号"],
        [[keyword.term, canonical_term(keyword.term),
          fmt_number(keyword.weight), "是" if keyword.core else "否",
          " / ".join(keyword.tokens())]
         for keyword in manuscript.keywords]))
    lines.append("")
    if manuscript.methods:
        lines.append("方法词（参与 TF-IDF 文档构造，不参与核心覆盖判定）：")
        lines.append("")
        lines.append("、".join(manuscript.methods))
        lines.append("")
    lines.append("稿件能力登记（格式清单逐项核对的依据；缺键按未确认处理）：")
    lines.append("")
    if manuscript.capabilities:
        lines.append(io.markdown_table(
            ["能力键", "当前值"],
            [[key, "具备" if value else "不具备"]
             for key, value in sorted(manuscript.capabilities.items())]))
    else:
        lines.append("本批未登记任何能力键：所有格式项都会标为未确认。")
    lines.append("")
    return lines


def render_candidates_section(bundle: SelectionBundle) -> list[str]:
    lines: list[str] = []
    lines.append("候选资格先于打分：下表列出每个候选的硬门槛结论与原因代码。"
                 "不合格候选不参与排序，但仍保留在打分表与 CSV 中备查。")
    lines.append("")
    rows = []
    topic_tokens: set[str] = set()
    for keyword in bundle.manuscript.keywords:
        topic_tokens |= term_tokens(keyword.term)
    for score in bundle.scores:
        venue = bundle.venue_of(score.venue_id)
        rows.append([
            score.venue_id,
            score.name,
            score.kind,
            venue.primary_field if venue else "",
            fmt_number(venue.impact_factor) if venue else "—",
            venue.quartile if venue else "",
            fmt_number(jaccard_sets(topic_tokens,
                                    venue.tokens() if venue else set())),
            "合格" if score.eligible else "不合格",
            "、".join(score.eligibility_codes) or "—",
        ])
    lines.append(io.markdown_table(
        ["编号", "名称", "类型", "领域", "影响因子", "分区",
         "关键词 Jaccard", "资格", "原因代码"], rows))
    lines.append("")
    ineligible = bundle.ineligible_scores()
    if ineligible:
        lines.append(f"不合格候选 {len(ineligible)} 个，逐条原因：")
        lines.append("")
        detail_rows = []
        for score in ineligible:
            for code in score.eligibility_codes:
                detail_rows.append([
                    score.venue_id,
                    code,
                    ELIGIBILITY_LABELS.get(code, "未登记原因"),
                    f"余弦 {fmt_number(score.scope_cosine)} / 核心覆盖 "
                    f"{fmt_number(score.core_coverage)} / 类型分 "
                    f"{fmt_number(score.type_score)}",
                ])
        lines.append(io.markdown_table(
            ["编号", "原因代码", "含义", "对应数值"], detail_rows))
        lines.append("")
    else:
        lines.append("本批全部候选均通过硬门槛。")
        lines.append("")
    return lines


def render_scores_section(bundle: SelectionBundle) -> list[str]:
    lines: list[str] = []
    lines.append("综合分 = Σ 权重 × 子分；子分均为 [0,1]。排序只作用于合格候选，"
                 "排序键为总分降序、scope 余弦降序、必备项满足数降序、编号升序。")
    lines.append("")
    rows = []
    for score in sorted(bundle.scores,
                        key=lambda item: (0 if item.eligible else 1,
                                          item.rank if item.rank else 999,
                                          item.venue_id)):
        rows.append([
            score.rank or "—",
            score.venue_id,
            fmt_number(score.scope_cosine),
            fmt_number(score.core_coverage),
            fmt_number(score.weighted_overlap),
            fmt_number(score.scope_score),
            fmt_number(score.type_score),
            fmt_number(score.format_score),
            fmt_number(score.metrics_score),
            fmt_number(score.policy_score),
            fmt_number(score.total),
            "合格" if score.eligible else "不合格",
        ])
    lines.append(io.markdown_table(
        ["名次", "编号", "scope 余弦", "核心覆盖", "权重覆盖", "scope 分",
         "类型分", "格式分", "指标分", "政策分", "总分", "资格"], rows))
    lines.append("")
    primary = bundle.primary()
    if primary is not None:
        lines.append("主投候选的子分拆解（每一列都可从候选数据复算）：")
        lines.append("")
        lines.append(io.markdown_table(
            ["子分", "组成", "取值"],
            [["scope", f"{SCOPE_CORE_SHARE} × 核心覆盖 + "
                       f"{SCOPE_COSINE_SHARE} × 余弦",
              fmt_number(primary.scope_score)],
             ["type", "类型精确命中=1，any=0.6，否则 0",
              fmt_number(primary.type_score)],
             ["format", "必备项权重 1、可选项按阈值加权",
              fmt_number(primary.format_score)],
             ["metrics", f"{METRIC_QUARTILE_SHARE} × 分区 + "
                         f"{METRIC_IMPACT_SHARE} × 影响因子对数刻度",
              fmt_number(primary.metrics_score)],
             ["policy", "OA / APC / 截止三项布尔均值",
              fmt_number(primary.policy_score)],
             ["total", "五项加权和", fmt_number(primary.total)]]))
        lines.append("")
        lines.append(io.markdown_table(
            ["政策分项", "取值", "口径"],
            [["OA 一致", fmt_number(primary.oa_component),
              "稿件偏好 OA 时要求 venue 支持 OA"],
             ["APC 可承受", fmt_number(primary.apc_component),
              "venue APC 不超过预算与全局限额的较小者"],
             ["截止可行", fmt_number(primary.deadline_component),
              f"固定截止需晚于基准日 + "
              f"{bundle.thresholds.get('prep_days_min')} 天"]]))
        lines.append("")
    return lines


def render_selection_section(bundle: SelectionBundle) -> list[str]:
    lines: list[str] = []
    primary = bundle.primary()
    backup = bundle.backup()
    if primary is None:
        lines.append("未产生主投候选（流程不应到达此处）。")
        lines.append("")
        return lines
    lines.append(io.markdown_table(
        ["角色", "编号", "名称", "总分", "名次"],
        [["主投", primary.venue_id, primary.name,
          fmt_number(primary.total), primary.rank],
         ["备选", (backup.venue_id if backup else "缺失"),
          (backup.name if backup else "无合格备选"),
          fmt_number(backup.total if backup else 0.0),
          backup.rank if backup else "—"]]))
    lines.append("")
    venue = bundle.primary_venue()
    if venue is not None:
        lines.append("主投选择依据（由数据直接生成，不含价值判断）：")
        lines.append("")
        reasons = [
            f"scope 余弦 {fmt_number(primary.scope_cosine)}，核心关键词命中 "
            f"{len(primary.matched_core_terms)}/"
            f"{len(bundle.manuscript.core_keywords())}，"
            f"权重覆盖 {fmt_number(primary.weighted_overlap)}",
            f"命中的核心关键词："
            + ("、".join(primary.matched_core_terms)
               if primary.matched_core_terms else "无"),
            f"类型分 {fmt_number(primary.type_score)}（稿件类型 "
            f"`{bundle.manuscript.article_type}`，venue 收稿类型 "
            + "、".join(venue.article_types) + "）",
            f"格式可满足度 {fmt_number(primary.format_score)}，"
            f"必备项满足 {primary.mandatory_satisfied}/"
            f"{primary.mandatory_total}",
            f"计量子分 {fmt_number(primary.metrics_score)}（分区 "
            f"{venue.quartile or '未登记'}，影响因子 "
            f"{fmt_number(venue.impact_factor)}）",
            f"政策子分 {fmt_number(primary.policy_score)}（OA 一致 "
            f"{fmt_number(primary.oa_component)}、APC 可承受 "
            f"{fmt_number(primary.apc_component)}、截止可行 "
            f"{fmt_number(primary.deadline_component)}）",
        ]
        if backup is not None:
            reasons.append(
                f"领先备选 {backup.venue_id} 总分 "
                f"{fmt_number(bundle.summary.rank_margin)}")
        for reason in reasons:
            lines.append(f"- {reason}")
        lines.append("")
    if backup is not None:
        lines.append(
            "备选的用途：主投被拒或格式无法在截止前满足时按同一清单改投；"
            "备选的格式要求尚未展开为清单，切换前需重跑本步。")
        lines.append("")
    return lines


def render_format_section(bundle: SelectionBundle) -> list[str]:
    lines: list[str] = []
    summary = bundle.summary
    lines.append(
        f"主投格式要求共 {summary.checklist_total} 条（必备 "
        f"{summary.mandatory_total}、可选 {summary.optional_total}）；"
        f"必备项满足 {summary.mandatory_satisfied} 条，缺口 "
        f"{summary.mandatory_missing} 条。")
    lines.append("")
    rows = []
    for item in bundle.checklist:
        rows.append([
            item.seq,
            item.req_id,
            item.item,
            item.category or "—",
            "必备" if item.mandatory else "可选",
            item.capability_key,
            FORMAT_STATUS_LABELS.get(item.status, item.status),
            item.action,
        ])
    lines.append(io.markdown_table(
        ["序", "编号", "格式要求", "类别", "级别", "能力键", "当前状态",
         "动作"], rows))
    lines.append("")
    gaps = bundle.mandatory_gaps()
    if gaps:
        lines.append("必备项缺口（未满足即不能按该 venue 定稿）：")
        lines.append("")
        lines.append(io.markdown_table(
            ["编号", "格式要求", "状态", "动作"],
            [[item.req_id, item.item,
              FORMAT_STATUS_LABELS.get(item.status, item.status),
              item.action] for item in gaps]))
        lines.append("")
    else:
        lines.append("主投必备格式项全部满足；仍须按官方模板复核版本差异。")
        lines.append("")
    return lines


def render_guide_section(bundle: SelectionBundle) -> list[str]:
    lines: list[str] = []
    digest = bundle.guide_digest
    lines.append("指南摘要只汇总输入中给出的字段，不做任何联网抓取；"
                 "摘要哈希用于确认下游引用的是同一版本登记。")
    lines.append("")
    lines.append(io.markdown_table(
        ["摘要项", "值"],
        [["venue", f"{digest.get('venue_id')} / {digest.get('venue_name')}"],
         ["指南字段数", digest.get("guide_field_total", 0)],
         ["指南字段", "、".join(digest.get("guide_fields", [])) or "未登记"],
         ["格式要求条数", digest.get("requirement_total", 0)],
         ["必备 / 可选", f"{digest.get('mandatory_total', 0)} / "
                        f"{digest.get('optional_total', 0)}"],
         ["要求类别", "、".join(digest.get("categories", [])) or "未登记"],
         ["模板来源完整度", fmt_number(digest.get("template_completeness"))],
         ["摘要 SHA-256", f"`{digest.get('digest', '')}`"]]))
    lines.append("")
    guide = digest.get("guide") or {}
    if guide:
        lines.append("指南字段明细：")
        lines.append("")
        lines.append(io.markdown_table(
            ["字段", "值"],
            [[key, str(guide[key])] for key in sorted(guide)]))
        lines.append("")
    lines.append("模板来源登记：")
    lines.append("")
    parts = digest.get("template_parts") or {}
    lines.append(io.markdown_table(
        ["部件", "来源标识", "状态"],
        [[TEMPLATE_PART_LABELS[part], parts.get(part) or "未提供",
          "已登记" if parts.get(part) else "待获取"] for part in TEMPLATE_PARTS]))
    lines.append("")
    lines.append(
        "程序不联网下载模板：来源标识为输入原样登记，下载、版本与许可证核对"
        "必须由研究者按 venue 官方站点完成；本报告不声称模板已获取或已适配。")
    lines.append("")
    return lines


def render_lineage_section(bundle: SelectionBundle,
                           upstream: Mapping[str, Any],
                           ctx: Any,
                           artifact_hashes: Mapping[str, str]) -> list[str]:
    lines: list[str] = []
    lines.append("数据血缘（程序从这些文件读取数据，产物可追溯到具体字节）：")
    lines.append("")
    origins = list(getattr(ctx, "data_origins", []))
    if origins:
        lines.append(io.markdown_table(
            ["来源", "路径", "行数", "SHA-256", "类型"],
            [[item.get("name", ""), item.get("path", ""),
              item.get("rows", 0), f"`{item.get('sha256', '')}`",
              item.get("origin", "")] for item in origins]))
    else:
        lines.append("本次运行没有登记任何数据来源，属异常状态。")
    lines.append("")
    lines.append(io.markdown_table(
        ["上游项", "值"],
        [["步骤", upstream.get("step", 80)],
         ["可用", upstream.get("available", False)],
         ["产物路径", upstream.get("artifact", "") or "未读取"],
         ["记录可解析", upstream.get("record_parsed", False)],
         ["放行清单条数", upstream.get("released_total", 0)],
         ["门禁状态", upstream.get("gate_state", "") or "未登记"],
         ["交叉核对", upstream.get("approval_cross_check", {}).get(
             "cross_checked", False)],
         ["说明", upstream.get("reason", "")]]))
    lines.append("")
    recompute = bundle.recompute_check
    lines.append(io.markdown_table(
        ["复核项", "结果"],
        [["独立重算", recompute.get("ok", False)],
         ["重算差异条数", len(recompute.get("mismatches", []))],
         ["重算候选数", recompute.get("checked_scores", 0)],
         ["重算清单条数", recompute.get("checked_checklist", 0)],
         ["选择指纹", f"`{bundle.fingerprint}`"],
         ["指纹一致性",
          recompute.get("recomputed_fingerprint", "") == bundle.fingerprint]]))
    lines.append("")
    if bundle.violations:
        lines.append("记录级缺陷清单（由候选数据与产物状态算出，不写死）：")
        lines.append("")
        lines.append(io.markdown_table(
            ["代码", "级别", "对象", "说明"],
            [[item.code, item.severity, item.subject_id or "—",
              item.detail] for item in bundle.violations]))
        lines.append("")
    else:
        lines.append("本次未登记任何记录级缺陷。")
        lines.append("")
    if artifact_hashes:
        lines.append("本次产物哈希（写入结构化记录，供下游核对）：")
        lines.append("")
        lines.append(io.markdown_table(
            ["产物", "SHA-256"],
            [[name, f"`{digest}`"]
             for name, digest in sorted(artifact_hashes.items())]))
        lines.append("")
    return lines


def build_actions(bundle: SelectionBundle,
                  upstream: Mapping[str, Any]) -> list[dict[str, Any]]:
    """后续动作：格式缺口、模板缺失、备选维护、上游补齐，全部由状态映射。"""
    actions: list[dict[str, Any]] = []
    for item in bundle.mandatory_gaps():
        actions.append({
            "action_id": f"AV-{len(actions) + 1:03d}",
            "type": "format_gap",
            "subject": item.req_id,
            "owner": "作者",
            "detail": item.action,
        })
    for item in bundle.optional_items():
        if item.satisfied():
            continue
        actions.append({
            "action_id": f"AV-{len(actions) + 1:03d}",
            "type": "format_optional",
            "subject": item.req_id,
            "owner": "作者",
            "detail": item.action,
        })
    for part in bundle.guide_digest.get("template_parts_missing", []):
        actions.append({
            "action_id": f"AV-{len(actions) + 1:03d}",
            "type": "template_missing",
            "subject": part,
            "owner": "作者",
            "detail": f"从主投 venue 官方站点获取"
                      f"{TEMPLATE_PART_LABELS.get(part, part)}并登记来源",
        })
    if bundle.summary.backup_present:
        actions.append({
            "action_id": f"AV-{len(actions) + 1:03d}",
            "type": "backup_keep",
            "subject": bundle.backup_id,
            "owner": "作者",
            "detail": ("保留备选；若主投被拒或截止不可行，切换前需以该备选"
                       "为输入重跑本步生成其格式清单"),
        })
    if not upstream.get("available"):
        actions.append({
            "action_id": f"AV-{len(actions) + 1:03d}",
            "type": "upstream_gap",
            "subject": "080",
            "owner": "作者",
            "detail": ("补齐 080 确认稿后重跑本步，以核对稿件声明与放行清单"
                       "是否一致"),
        })
    return actions


def render_actions_section(bundle: SelectionBundle,
                           upstream: Mapping[str, Any]) -> list[str]:
    lines: list[str] = []
    actions = build_actions(bundle, upstream)
    lines.append(f"共生成 {len(actions)} 条后续动作，按类型直接映射，不做模糊措辞。")
    lines.append("")
    if actions:
        lines.append(io.markdown_table(
            ["动作", "类型", "对象", "责任人", "说明"],
            [[item["action_id"], item["type"], item["subject"],
              item["owner"], item["detail"]] for item in actions]))
        lines.append("")
    lines.append("人工职责边界：")
    lines.append("")
    lines.append(io.markdown_table(
        ["事项", "由谁完成", "程序做了什么"],
        [["最终投哪一本", "作者与导师",
          "给出可复算排序、主备与分差，不代替决策"],
         ["获取模板与核对版本", "作者",
          "登记来源标识与缺失项，不联网、不伪造链接"],
         ["确认稿件是否满足格式项", "作者",
          "按能力键复算状态，缺键标未确认，不写成已满足"],
         ["向备选切换", "作者",
          "保留备选编号，切换后需重跑本步生成新清单"]]))
    lines.append("")
    return lines


def render_acceptance_section(bundle: SelectionBundle) -> list[str]:
    """把三条验收口径逐条落到可复算证据上（未达成如实写未达成）。"""
    summary = bundle.summary
    primary = bundle.primary()
    scope_ok = bool(primary and primary.scope_cosine
                    >= float(bundle.thresholds["min_scope_cosine"])
                    and primary.core_coverage
                    >= float(bundle.thresholds["min_core_coverage"])
                    and primary.matched_core_terms)
    format_ok = (len(bundle.checklist)
                 == len(bundle.primary_venue().format_requirements)
                 if bundle.primary_venue() else False)
    backup_ok = bool(bundle.backup_id) and bundle.backup_id != bundle.primary_id \
        and bool(bundle.backup() and bundle.backup().eligible)
    lines: list[str] = []
    lines.append(io.markdown_table(
        ["验收口径", "本批证据", "结论"],
        [["scope 匹配本研究成果",
          f"主投余弦 {fmt_number(primary.scope_cosine)}（阈值 "
          f"{fmt_number(bundle.thresholds['min_scope_cosine'])}）、核心覆盖 "
          f"{fmt_number(primary.core_coverage)}（阈值 "
          f"{fmt_number(bundle.thresholds['min_core_coverage'])}）、命中核心词 "
          f"{len(primary.matched_core_terms)} 个" if primary else "无主投",
          "达成" if scope_ok else "未达成"],
         ["格式要求清单化",
          f"清单 {summary.checklist_total} 条，覆盖主投声明 "
          f"{len(bundle.primary_venue().format_requirements) if bundle.primary_venue() else 0} 条，"
          f"每条带状态与动作",
          "达成" if format_ok else "未达成"],
         ["备选 venue 一个",
          f"备选 `{bundle.backup_id or '缺失'}`"
          + (f"（名次 {bundle.backup().rank}，总分 "
             f"{fmt_number(bundle.backup().total)}）"
             if bundle.backup() else ""),
          "达成" if backup_ok else "未达成"]]))
    lines.append("")
    lines.append(f"本批门禁：`{summary.gate_state}` — "
                 f"{GATE_LABELS.get(summary.gate_state, '')}")
    lines.append("")
    return lines


def render_markdown(bundle: SelectionBundle,
                    upstream: Mapping[str, Any],
                    ctx: Any,
                    artifact_hashes: Mapping[str, str]) -> str:
    """渲染主产物 Markdown；章节顺序与 DOC_SECTIONS 严格一致。"""
    sections = [
        ("口径与总览", render_overview_section(bundle, upstream, ctx)),
        ("稿件画像与主题关键词", render_manuscript_section(bundle)),
        ("候选 venue 与资格判定", render_candidates_section(bundle)),
        ("匹配打分矩阵", render_scores_section(bundle)),
        ("主投与备选选择", render_selection_section(bundle)),
        ("主投 venue 格式要求清单", render_format_section(bundle)),
        ("模板与指南摘要", render_guide_section(bundle)),
        ("数据血缘与独立复核",
         render_lineage_section(bundle, upstream, ctx, artifact_hashes)),
        ("后续动作与人工职责",
         render_actions_section(bundle, upstream)),
        ("验收口径逐条自检", render_acceptance_section(bundle)),
    ]
    header = [
        f"# 步骤 081 目标期刊/会议遴选 · {SLUG}",
        "",
        f"> 批次时间戳 `{bundle.run_ts}` · 数据基准日 `{bundle.as_of}` · "
        f"数据来源 "
        f"`{'SYNTHETIC_SELFTEST' if bundle.synthetic else 'RESEARCHER_INPUT'}`",
        "> 本文件由程序按结构化结果拼装：venue 属性、关键词、格式要求与稿件"
        "能力全部来自输入材料；程序不新增研究句子，也不代替研究者做投稿决策。",
        "",
    ]
    body: list[str] = []
    for index, (title, lines) in enumerate(sections, 1):
        body.append(f"## {index}. {title}")
        body.append("")
        body.extend(str(line) for line in lines)
        body.append("")
    compact: list[str] = []
    for line in header + body:
        text = str(line).rstrip("\n")
        if text == "" and compact and compact[-1] == "":
            continue
        compact.append(text)
    return "\n".join(compact).rstrip("\n") + "\n"


def render_selection_payload(bundle: SelectionBundle,
                             upstream: Mapping[str, Any],
                             ctx: Any,
                             artifact_hashes: Mapping[str, str]) -> \
        dict[str, Any]:
    """主结构化产物：规格 + 全量 bundle + 口径 + 产物哈希。"""
    spec = spec_of(STEP_NUM)
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "requires_human": True,
        "spec": {
            "number": spec.number,
            "duty": spec.duty,
            "inputs": spec.inputs,
            "outputs": spec.outputs,
            "acceptance": spec.acceptance,
            "artifact": spec.artifact,
            "rk": spec.rk,
        },
        "weights_meta": {
            "keys": list(WEIGHT_KEYS),
            "labels": {key: WEIGHT_LABELS[key] for key in WEIGHT_KEYS},
            "normalized": dict(bundle.weights),
            "sum": round12(sum(bundle.weights.values())),
        },
        "quartile_scale": dict(sorted(QUARTILE_SCORE.items())),
        "format_statuses": list(FORMAT_STATUSES),
        "gate_states": list(GATE_STATES),
        "candidate_fields": list(CANDIDATE_FIELDS),
        "checklist_fields": list(CHECKLIST_FIELDS),
        "doc_sections": list(DOC_SECTIONS),
        "upstream": dict(upstream),
        "artifact_hashes": {str(k): str(v)
                            for k, v in sorted(artifact_hashes.items())},
        "data_origin": ("SYNTHETIC_SELFTEST" if bundle.synthetic
                        else "RESEARCHER_INPUT"),
        "data_origins": [dict(item) for item in
                         getattr(ctx, "data_origins", [])],
        "bundle": bundle.to_dict(),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) \
        -> dict[str, Any]:
    passed = sum(1 for item in cases if item.get("passed"))
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "cases": [dict(item) for item in cases],
    }


def render_verification_payload(bundle: SelectionBundle,
                                upstream: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]],
                                artifact_hashes: Mapping[str, str]) -> \
        dict[str, Any]:
    """核验记录：复核结果、资格代码、缺口与哈希，供人工复核与追溯。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "run_ts": bundle.run_ts,
        "as_of": bundle.as_of,
        "recompute_check": dict(bundle.recompute_check),
        "fingerprint": bundle.fingerprint,
        "violation_codes": summarize_violation_codes(bundle.violations),
        "blocking_count": bundle.summary.blocking_total,
        "warning_count": bundle.summary.warning_total,
        "gate_state": bundle.summary.gate_state,
        "primary_id": bundle.primary_id,
        "backup_id": bundle.backup_id,
        "eligible_total": bundle.summary.eligible_total,
        "mandatory_missing": bundle.summary.mandatory_missing,
        "core_coverage_primary": bundle.summary.core_coverage_primary,
        "self_test": {
            "total": len(cases),
            "passed": sum(1 for item in cases if item.get("passed")),
        },
        "upstream": dict(upstream),
        "artifact_hashes": {str(k): str(v)
                            for k, v in sorted(artifact_hashes.items())},
        "data_origin": ("SYNTHETIC_SELFTEST" if bundle.synthetic
                        else "RESEARCHER_INPUT"),
    }


# ---------------------------------------------------------------------------
# 11. 输入装载与上游 080 读取（数据血缘入口）
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """读取 081_input.json（real: inputs/；selftest: selftest_inputs/）。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise VenueInputError("081_input 顶层必须是对象")
    config = effective_config(ctx, payload.get("thresholds"))
    return {str(key): payload[key] for key in payload}, config


def summarize_upstream(view: Any) -> dict[str, Any]:
    """上游 080 产物的可用性摘要：只登记事实，不推断其结论。"""
    files: list[str] = []
    try:
        files = [path.name for path in view.files("*") if path.is_file()]
    except MissingInputError:
        files = []
    try:
        artifact = str(view.path.relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        artifact = str(view.path)
    return {
        "step": int(getattr(view, "num", 0)),
        "available": True,
        "artifact": artifact,
        "files": sorted(files),
    }


def collect_upstream(ctx: Any, manuscript: ManuscriptProfile) \
        -> dict[str, Any]:
    """可选读取 080 确认稿：存在则交叉核对，缺失如实记因（不算失败）。"""
    view = ctx.upstream(80, optional=True)
    if view is None:
        return {
            "step": 80,
            "available": False,
            "record_parsed": False,
            "artifact": "",
            "files": [],
            "released_total": 0,
            "released_claim_ids": [],
            "gate_state": "",
            "section_total": 0,
            "approval_cross_check": compare_approval_ref(manuscript, {}),
            "reason": ("上游 080 确认稿产物不存在：本批未做稿件-放行清单"
                       "交叉核对，仅按 081 输入自身字段计算"),
        }
    summary = summarize_upstream(view)
    record: dict[str, Any] = {}
    try:
        record = view.json("080_approval_record.json")
    except (MissingInputError, FileNotFoundError, ValueError, OSError):
        record = {}
    section_total = 0
    main_text = ""
    try:
        main_text = view.text()
    except (MissingInputError, FileNotFoundError, ValueError, OSError):
        main_text = ""
    if main_text:
        section_total = sum(1 for line in main_text.splitlines()
                            if line.startswith("## "))
    released: list[str] = []
    gate_state = ""
    if isinstance(record, Mapping):
        raw_summary = record.get("summary")
        if isinstance(raw_summary, Mapping):
            released_total = int(_as_optional_int(
                raw_summary.get("includable_total")) or 0)
        else:
            released_total = 0
        raw_gate = record.get("gate")
        if isinstance(raw_gate, Mapping):
            gate_state = normalize_text(raw_gate.get("state") or "")
        raw_verdicts = record.get("verdicts")
        if isinstance(raw_verdicts, list):
            for row in raw_verdicts:
                if not isinstance(row, Mapping):
                    continue
                if _as_bool(row.get("included_in_manuscript"), default=False):
                    claim_id = normalize_text(row.get("claim_id") or "")
                    if claim_id:
                        released.append(claim_id)
        parsed = bool(raw_verdicts is not None or raw_gate or raw_summary)
    else:
        released_total = 0
        parsed = False
    approval = compare_approval_ref(manuscript, {
        "available": True,
        "record_parsed": parsed,
        "released_claim_ids": released,
    })
    if not parsed:
        reason = "上游 080 产物存在但结构化记录不可解析，未做放行清单交叉核对"
    elif not released:
        reason = "上游 080 记录可用，但其放行清单为空，无编号可比对"
    else:
        reason = (f"上游 080 记录可用，放行清单 {len(released)} 条；"
                  + approval["reason"])
    return {
        "step": 80,
        "available": True,
        "record_parsed": parsed,
        "artifact": summary["artifact"],
        "files": summary["files"],
        "released_total": released_total,
        "released_claim_ids": sorted(released),
        "gate_state": gate_state,
        "section_total": section_total,
        "approval_cross_check": approval,
        "reason": reason,
    }


def apply_upstream_violations(bundle: SelectionBundle,
                              upstream: Mapping[str, Any]) -> list[Violation]:
    """上游编号差异只登记提醒：最终以哪份为准属人工判断，不阻断本步。"""
    extra: list[Violation] = []
    check = upstream.get("approval_cross_check") or {}
    only_declared = list(check.get("only_declared") or [])
    only_upstream = list(check.get("only_upstream") or [])
    if only_declared or only_upstream:
        extra.append(Violation(
            code=CODE_APPROVAL_REF_MISMATCH, severity=SEVERITY_WARNING,
            subject_id="080",
            detail=(f"稿件声明放行编号与 080 清单不一致：仅声明侧 "
                    f"{only_declared or '无'}，仅上游侧 "
                    f"{only_upstream or '无'}；须人工确认以哪份为准")))
    if not upstream.get("available"):
        extra.append(Violation(
            code=CODE_UPSTREAM_UNAVAILABLE, severity=SEVERITY_WARNING,
            subject_id="080",
            detail="上游 080 确认稿不可用，本批未做放行清单交叉核对"))
    return extra


# ---------------------------------------------------------------------------
# 12. 自测辅助：合成夹具、断言构造与离线渲染上下文
# ---------------------------------------------------------------------------

SELFTEST_TS = "2020-01-01T00:00:00+00:00"
SELFTEST_AS_OF = "2020-01-01"


class _RenderProbe:
    """离线渲染用的最小上下文：只提供 mode 与 data_origins，不含研究数据。"""

    def __init__(self, origins: Sequence[Mapping[str, Any]] = (),
                 mode: str = "selftest") -> None:
        self.data_origins = [dict(item) for item in origins]
        self.mode = mode


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测记录；数值比较可给容差，其余按相等判定。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and not isinstance(actual, bool) \
            and isinstance(expected, (int, float)) \
            and not isinstance(expected, bool):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _raises(exc_type: type[BaseException],
            call: Any) -> bool:
    """断言调用抛出指定异常；抛其它异常或未抛出都算失败。"""
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def _selftest_payload() -> dict[str, Any]:
    """自测夹具：结构完整、编号与文字均为合成，不写入真实科研产物。

    覆盖：正常分支（三本合格 + 两本不合格）、必备缺口、模板缺失、
    固定截止、类型不兼容、scope 完全不匹配。
    """
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "as_of": SELFTEST_AS_OF,
        "weights": {
            "scope": 0.42, "type": 0.12, "format": 0.18,
            "metrics": 0.16, "policy": 0.12,
        },
        "thresholds": {
            "min_scope_cosine": 0.10,
            "min_core_coverage": 0.34,
            "min_candidates": 2,
            "prep_days_min": 45,
            "max_primary_apc_usd": 2500.0,
            "optional_format_weight": 0.5,
            "idf_smoothing": 1.0,
            "min_format_items": 3,
        },
        "manuscript": {
            "manuscript_id": "MS-SYN-081",
            "title": "Synthetic profile for venue matching checks",
            "primary_field": "synthetic analytical science",
            "article_type": "research_article",
            "keywords": [
                {"term": "marker stability", "weight": 0.95, "core": True},
                {"term": "chromatographic fingerprint", "weight": 0.9,
                 "core": True},
                {"term": "herbal matrix", "weight": 0.8, "core": True},
                {"term": "storage condition", "weight": 0.7, "core": True},
                {"term": "quality control", "weight": 0.65, "core": False},
                {"term": "method validation", "weight": 0.55, "core": False},
                {"term": "hplc", "weight": 0.6, "core": False},
            ],
            "methods": ["reversed phase separation",
                        "photodiode array detection"],
            "word_count": 8400,
            "figure_count": 6,
            "table_count": 3,
            "reference_count": 62,
            "open_access_preferred": True,
            "apc_budget_usd": 2500.0,
            "capabilities": {
                "double_blind_manuscript": False,
                "structured_abstract": True,
                "word_limit_8000": True,
                "figure_tiff_600dpi": False,
                "data_availability_statement": True,
                "reference_style_vancouver": True,
                "supplementary_material": True,
                "cover_letter": True,
                "graphical_abstract": False,
            },
            "approval_ref": {"step": 80, "released_claim_ids": []},
        },
        "candidates": [
            {
                "venue_id": "SYNV01",
                "name": "Synthetic Journal of Separation Studies",
                "kind": "journal",
                "primary_field": "synthetic analytical science",
                "scope_keywords": [
                    "marker stability", "chromatographic fingerprint",
                    "storage condition", "quality control", "herbal matrix",
                    "method validation", "hplc", "chemometrics",
                ],
                "article_types": ["research_article", "review"],
                "impact_factor": 3.8,
                "quartile": "Q2",
                "acceptance_rate": 0.24,
                "open_access": True,
                "apc_usd": 1800.0,
                "deadline": {"policy": "rolling", "next_deadline": "",
                             "note": "synthetic rolling policy"},
                "format_requirements": [
                    {"req_id": "F01", "item": "双盲稿件正文",
                     "capability_key": "double_blind_manuscript",
                     "mandatory": True, "category": "review_model"},
                    {"req_id": "F02", "item": "结构式摘要 250 词以内",
                     "capability_key": "structured_abstract",
                     "mandatory": True, "category": "front_matter"},
                    {"req_id": "F03", "item": "正文 8000 词以内",
                     "capability_key": "word_limit_8000",
                     "mandatory": True, "category": "length"},
                    {"req_id": "F04", "item": "图件 600 dpi TIFF",
                     "capability_key": "figure_tiff_600dpi",
                     "mandatory": True, "category": "figures"},
                    {"req_id": "F05", "item": "数据可得性声明",
                     "capability_key": "data_availability_statement",
                     "mandatory": True, "category": "statements"},
                    {"req_id": "F06", "item": "Vancouver 参考文献格式",
                     "capability_key": "reference_style_vancouver",
                     "mandatory": False, "category": "references"},
                    {"req_id": "F07", "item": "图文摘要 5×13 cm",
                     "capability_key": "graphical_abstract",
                     "mandatory": False, "category": "figures"},
                ],
                "template_sources": {
                    "latex": "synthetic://author-kit/latex",
                    "word": "synthetic://author-kit/docx",
                    "guide": "synthetic://author-kit/guide",
                },
                "guide": {
                    "abstract_limit_words": 250,
                    "figure_format": "TIFF 600 dpi",
                    "reference_style": "Vancouver",
                    "supplementary_allowed": True,
                    "word_limit": 8000,
                },
            },
            {
                "venue_id": "SYNV02",
                "name": "Synthetic Letters in Matrix Analysis",
                "kind": "journal",
                "primary_field": "synthetic natural product science",
                "scope_keywords": [
                    "marker stability", "quality control", "herbal matrix",
                    "extraction", "phytochemical profiling",
                ],
                "article_types": ["research_article", "short_communication"],
                "impact_factor": 2.4,
                "quartile": "Q3",
                "acceptance_rate": 0.31,
                "open_access": False,
                "apc_usd": 0.0,
                "deadline": {"policy": "rolling", "next_deadline": "",
                             "note": "synthetic rolling policy"},
                "format_requirements": [
                    {"req_id": "G01", "item": "双盲稿件正文",
                     "capability_key": "double_blind_manuscript",
                     "mandatory": True, "category": "review_model"},
                    {"req_id": "G02", "item": "结构式摘要",
                     "capability_key": "structured_abstract",
                     "mandatory": True, "category": "front_matter"},
                    {"req_id": "G03", "item": "正文 8000 词以内",
                     "capability_key": "word_limit_8000",
                     "mandatory": True, "category": "length"},
                    {"req_id": "G04", "item": "补充材料单列",
                     "capability_key": "supplementary_material",
                     "mandatory": False, "category": "supplement"},
                    {"req_id": "G05", "item": "Vancouver 参考文献格式",
                     "capability_key": "reference_style_vancouver",
                     "mandatory": False, "category": "references"},
                    {"req_id": "G06", "item": "投稿信",
                     "capability_key": "cover_letter",
                     "mandatory": False, "category": "submission"},
                ],
                "template_sources": {
                    "latex": "synthetic://letters-kit/latex",
                    "word": "",
                    "guide": "synthetic://letters-kit/guide",
                },
                "guide": {
                    "abstract_limit_words": 200,
                    "reference_style": "Vancouver",
                    "supplementary_allowed": True,
                    "word_limit": 8000,
                },
            },
            {
                "venue_id": "SYNV03",
                "name": "Synthetic Journal of Chemometric Methods",
                "kind": "journal",
                "primary_field": "synthetic chemometrics",
                "scope_keywords": [
                    "chemometrics", "multivariate calibration",
                    "method validation", "marker stability",
                    "storage condition", "spectral preprocessing",
                ],
                "article_types": ["research_article", "methods_article"],
                "impact_factor": 4.6,
                "quartile": "Q1",
                "acceptance_rate": 0.19,
                "open_access": True,
                "apc_usd": 2900.0,
                "deadline": {"policy": "fixed",
                             "next_deadline": "2020-06-30",
                             "note": "synthetic fixed cycle"},
                "format_requirements": [
                    {"req_id": "H01", "item": "双盲稿件正文",
                     "capability_key": "double_blind_manuscript",
                     "mandatory": True, "category": "review_model"},
                    {"req_id": "H02", "item": "结构式摘要",
                     "capability_key": "structured_abstract",
                     "mandatory": True, "category": "front_matter"},
                    {"req_id": "H03", "item": "正文词数上限",
                     "capability_key": "word_limit_8000",
                     "mandatory": True, "category": "length"},
                    {"req_id": "H04", "item": "数据可得性声明",
                     "capability_key": "data_availability_statement",
                     "mandatory": True, "category": "statements"},
                    {"req_id": "H05", "item": "Vancouver 参考文献格式",
                     "capability_key": "reference_style_vancouver",
                     "mandatory": False, "category": "references"},
                    {"req_id": "H06", "item": "图文摘要",
                     "capability_key": "graphical_abstract",
                     "mandatory": False, "category": "figures"},
                ],
                "template_sources": {
                    "latex": "synthetic://chemometrics-kit/latex",
                    "word": "synthetic://chemometrics-kit/docx",
                    "guide": "",
                },
                "guide": {
                    "abstract_limit_words": 250,
                    "reference_style": "Vancouver",
                    "word_limit": 8000,
                },
            },
            {
                "venue_id": "SYNV04",
                "name": "Synthetic Conference on Applied Measurement",
                "kind": "conference",
                "primary_field": "synthetic measurement science",
                "scope_keywords": [
                    "method validation", "quality control",
                    "instrumentation", "signal processing",
                ],
                "article_types": ["conference_paper"],
                "impact_factor": 0.0,
                "quartile": "",
                "acceptance_rate": 0.42,
                "open_access": False,
                "apc_usd": 600.0,
                "deadline": {"policy": "fixed",
                             "next_deadline": "2020-01-10",
                             "note": "synthetic conference cycle"},
                "format_requirements": [
                    {"req_id": "C01", "item": "四页短文",
                     "capability_key": "word_limit_8000",
                     "mandatory": True, "category": "length"},
                    {"req_id": "C02", "item": "匿名评审版本",
                     "capability_key": "double_blind_manuscript",
                     "mandatory": True, "category": "review_model"},
                    {"req_id": "C03", "item": "版权声明",
                     "capability_key": "cover_letter",
                     "mandatory": False, "category": "submission"},
                ],
                "template_sources": {
                    "latex": "synthetic://conference-kit/latex",
                    "word": "",
                    "guide": "synthetic://conference-kit/guide",
                },
                "guide": {"page_limit": 4, "blinding": "double-blind"},
            },
            {
                "venue_id": "SYNV05",
                "name": "Synthetic Journal of Energy Systems",
                "kind": "journal",
                "primary_field": "synthetic energy systems",
                "scope_keywords": [
                    "power grid", "load forecasting", "energy market",
                    "demand response",
                ],
                "article_types": ["research_article"],
                "impact_factor": 5.2,
                "quartile": "Q1",
                "acceptance_rate": 0.12,
                "open_access": True,
                "apc_usd": 2200.0,
                "deadline": {"policy": "rolling", "next_deadline": "",
                             "note": "synthetic rolling policy"},
                "format_requirements": [
                    {"req_id": "E01", "item": "结构式摘要",
                     "capability_key": "structured_abstract",
                     "mandatory": True, "category": "front_matter"},
                    {"req_id": "E02", "item": "正文词数上限",
                     "capability_key": "word_limit_8000",
                     "mandatory": True, "category": "length"},
                    {"req_id": "E03", "item": "数据可得性声明",
                     "capability_key": "data_availability_statement",
                     "mandatory": True, "category": "statements"},
                ],
                "template_sources": {
                    "latex": "synthetic://energy-kit/latex",
                    "word": "synthetic://energy-kit/docx",
                    "guide": "synthetic://energy-kit/guide",
                },
                "guide": {"abstract_limit_words": 200,
                          "reference_style": "numeric"},
            },
        ],
    }


def _variant_payload(*, drop_venue_ids: Sequence[str] = (),
                     keep_venue_ids: Sequence[str] | None = None,
                     patch: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """在自测夹具上做确定性裁剪，用于验证排序变化与阻塞分支。"""
    payload = copy.deepcopy(_selftest_payload())
    candidates = payload["candidates"]
    if keep_venue_ids is not None:
        keep = {canonical_term(item) for item in keep_venue_ids}
        payload["candidates"] = [
            row for row in candidates
            if canonical_term(row.get("venue_id", "")) in keep]
    else:
        drop = {canonical_term(item) for item in drop_venue_ids}
        payload["candidates"] = [
            row for row in candidates
            if canonical_term(row.get("venue_id", "")) not in drop]
    if patch:
        for key, value in patch.items():
            payload[key] = copy.deepcopy(value)
    return payload


# ---------------------------------------------------------------------------
# 13. 内嵌确定性自测（不依赖外部文件与网络）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖文本内核、TF-IDF、打分、资格、主备、门禁、schema 与往返的确定性自测。

    夹具在本函数体外的私有构造函数中构造（带 SYNTHETIC 标记），状态、分数、
    主备编号与哈希均用人工核算或解析式参考值验证。
    """
    cases: list[dict[str, Any]] = []

    # --- A. 规格与固定枚举 ---
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MD))
    cases.append(_case("step_num_literal", STEP_NUM, 81))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("doc_sections_count", len(DOC_SECTIONS), 10))
    cases.append(_case("candidate_fields_count", len(CANDIDATE_FIELDS), 26))
    cases.append(_case("checklist_fields_count", len(CHECKLIST_FIELDS), 9))
    cases.append(_case("weight_keys_count", len(WEIGHT_KEYS), 5))
    cases.append(_case("gate_states_count", len(GATE_STATES), 3))
    cases.append(_case("format_statuses_count", len(FORMAT_STATUSES), 3))

    # --- B. 文本与记号内核 ---
    cases.append(_case("normalize_collapses", normalize_text("  a   b  "),
                       "a b"))
    cases.append(_case("canonical_term_mixed",
                       canonical_term("Marker_Stability / QC"),
                       "marker stability qc"))
    cases.append(_case("canonical_term_keeps_cjk",
                       canonical_term("色谱 指纹"), "色谱 指纹"))
    cases.append(_case("stem_plural_ies", stem_token("stabilities"),
                       "stability"))
    cases.append(_case("stem_plural_s", stem_token("conditions"),
                       "condition"))
    cases.append(_case("stem_keeps_is", stem_token("analysis"), "analysis"))
    cases.append(_case("stem_short_word", stem_token("gas"), "gas"))
    cases.append(_case("tokenize_latin_and_cjk",
                       tokenize("HPLC 指纹 分析"),
                       ["hplc", "指纹", "分析"]))
    cases.append(_case("tokenize_cjk_bigrams",
                       tokenize("色谱指纹分析"),
                       ["色谱", "谱指", "指纹", "纹分", "分析"]))
    cases.append(_case("tokenize_drops_stopwords",
                       tokenize("the of and"), []))
    cases.append(_case("term_tokens_subset",
                       sorted(term_tokens("marker stability")),
                       ["marker", "stability"]))
    cases.append(_case("jaccard_known",
                       round(jaccard_sets({"a", "b"}, {"b", "c"}), 12),
                       round(1 / 3, 12)))
    cases.append(_case("jaccard_identical",
                       jaccard_sets({"a", "b"}, {"a", "b"}), 1.0))
    cases.append(_case("jaccard_empty", jaccard_sets(set(), set()), 0.0))
    cases.append(_case(
        "sha256_known_abc", sha256_text("abc"),
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("canonical_json_sorted",
                       canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'))
    parsed_date = parse_iso_date("2020-01-01")
    cases.append(_case("parse_iso_date_ok",
                       parsed_date.isoformat() if parsed_date else "",
                       "2020-01-01"))
    cases.append(_case("parse_iso_date_rejects_slash",
                       parse_iso_date("2020/01/01"), None))

    # --- C. TF-IDF 与余弦（含解析参考值） ---
    idf = compute_idf([{"a": 1, "b": 1}, {"a": 1}, {"c": 1},
                       {"a": 1, "d": 1}], 1.0)
    # a 出现在 3/4 篇文档，b 只出现在 1 篇：idf(a)=ln(5/4)+1
    cases.append(_case("idf_known_ratio", round(idf["a"], 12),
                       round(math.log(5 / 4) + 1, 12)))
    cases.append(_case("idf_rare_term_higher", idf["b"] > idf["a"], True))
    cases.append(_case("cosine_identical",
                       round(cosine_vectors({"a": 2.0, "b": 1.0},
                                            {"a": 2.0, "b": 1.0}), 12),
                       1.0))
    cases.append(_case("cosine_orthogonal",
                       cosine_vectors({"a": 1.0}, {"b": 1.0}), 0.0))
    cases.append(_case("cosine_symmetric",
                       round(cosine_vectors({"a": 1.0, "b": 2.0},
                                            {"b": 1.0, "c": 3.0}), 12),
                       round(cosine_vectors({"b": 1.0, "c": 3.0},
                                            {"a": 1.0, "b": 2.0}), 12)))
    # 两文档集合 {a,b} 与 {a,c}：dot=idf(a)^2，模长平方=idf(a)^2+idf(b)^2
    two_doc_expected = 1.0 / (1.0 + (math.log(1.5) + 1.0) ** 2)
    two_doc = compute_idf([{"a": 1, "b": 1}, {"a": 1, "c": 1}], 1.0)
    cases.append(_case(
        "cosine_two_doc_analytic",
        round(cosine_vectors(tfidf_vector({"a": 1, "b": 1}, two_doc),
                             tfidf_vector({"a": 1, "c": 1}, two_doc)), 12),
        round(two_doc_expected, 12), tolerance=1e-12))
    cases.append(_case("tfidf_sublinear_tf",
                       round(tfidf_vector({"a": 2}, {"a": 1.0})["a"], 12),
                       round(1.0 + math.log(2.0), 12)))

    # --- D. 子分内核 ---
    cases.append(_case("quartile_q1", quartile_component("Q1"), 1.0))
    cases.append(_case("quartile_q3", quartile_component("q3"), 0.5))
    cases.append(_case("quartile_unknown", quartile_component("Q9"), 0.0))
    cases.append(_case("impact_equal_values",
                       impact_component([3.0, 3.0], 3.0), 0.5))
    cases.append(_case("impact_min_value",
                       impact_component([2.0, 4.0], 2.0), 0.0))
    cases.append(_case("impact_max_value",
                       impact_component([2.0, 4.0], 4.0), 1.0))
    cases.append(_case("impact_single_value",
                       impact_component([3.0], 3.0), 0.5))
    type_reqs = [
        FormatRequirement("A1", "必备一", "k1", True),
        FormatRequirement("A2", "必备二", "k2", True),
        FormatRequirement("A3", "可选一", "k3", False),
    ]
    # 必备 2 项中满足 1 项、可选 1 项满足 -> (1 + 0.5) / (2 + 0.5) = 0.6
    cases.append(_case("format_component_weighted",
                       round(format_component(type_reqs,
                                              {"k1": True, "k2": False,
                                               "k3": True}, 0.5), 12),
                       0.6))
    cases.append(_case("format_component_empty",
                       format_component([], {}, 0.5), 0.0))
    cases.append(_case("oa_not_preferred", oa_component(False, False), 1.0))
    cases.append(_case("oa_preferred_missing", oa_component(True, False), 0.0))
    cases.append(_case("apc_with_budget", affordable_apc(1000.0, 2500.0),
                       1000.0))
    cases.append(_case("apc_without_budget", affordable_apc(0.0, 2500.0),
                       2500.0))
    cases.append(_case("deadline_rolling",
                       deadline_component(DeadlinePolicy("rolling"),
                                          date(2020, 1, 1), 45), 1.0))
    cases.append(_case("deadline_fixed_soon",
                       deadline_component(
                           DeadlinePolicy("fixed", "2020-01-10"),
                           date(2020, 1, 1), 45), 0.0))
    cases.append(_case("deadline_fixed_ok",
                       deadline_component(
                           DeadlinePolicy("fixed", "2020-06-30"),
                           date(2020, 1, 1), 45), 1.0))

    # --- E. 权重与阈值 ---
    weights = normalize_weights({})
    cases.append(_case("weights_default_sum",
                       round(sum(weights.values()), 12), 1.0))
    doubled = normalize_weights({key: 2.0 for key in WEIGHT_KEYS})
    cases.append(_case("weights_scale_invariant",
                       round(sum(doubled.values()), 12), 1.0))
    cases.append(_case("weights_any_positive",
                       all(value > 0 for value in doubled.values()), True))
    cases.append(_case("thresholds_default_scope",
                       build_thresholds({})["min_scope_cosine"], 0.10))
    cases.append(_case("thresholds_override",
                       build_thresholds({"min_scope_cosine": 0.25})
                       ["min_scope_cosine"], 0.25))

    # --- F. 主流程：正常分支 ---
    payload = _selftest_payload()
    bundle = plan_selection(payload, run_ts=SELFTEST_TS)
    scores = {item.venue_id: item for item in bundle.scores}
    cases.append(_case("candidate_total", bundle.summary.candidate_total, 5))
    cases.append(_case("eligible_total", bundle.summary.eligible_total, 3))
    cases.append(_case("ineligible_total", bundle.summary.ineligible_total, 2))
    cases.append(_case("primary_id", bundle.primary_id, "SYNV01"))
    cases.append(_case("backup_id", bundle.backup_id, "SYNV03"))
    cases.append(_case("primary_rank", scores["SYNV01"].rank, 1))
    cases.append(_case("backup_rank", scores["SYNV03"].rank, 2))
    cases.append(_case("third_rank", scores["SYNV02"].rank, 3))
    cases.append(_case("ineligible_rank_zero",
                       (scores["SYNV04"].rank, scores["SYNV05"].rank),
                       (0, 0)))
    cases.append(_case("primary_core_coverage",
                       scores["SYNV01"].core_coverage, 1.0))
    cases.append(_case("primary_scope_above_threshold",
                       scores["SYNV01"].scope_cosine
                       >= payload["thresholds"]["min_scope_cosine"], True))
    cases.append(_case("primary_matched_core_total",
                       len(scores["SYNV01"].matched_core_terms), 4))
    cases.append(_case("primary_mandatory_total",
                       scores["SYNV01"].mandatory_total, 5))
    cases.append(_case("primary_mandatory_satisfied",
                       scores["SYNV01"].mandatory_satisfied, 3))
    cases.append(_case("type_incompatible_flagged",
                       CODE_TYPE_INCOMPATIBLE
                       in scores["SYNV04"].eligibility_codes, True))
    cases.append(_case("scope_mismatch_flagged",
                       scores["SYNV05"].eligibility_codes,
                       [CODE_SCOPE_MISMATCH]))
    cases.append(_case("high_metric_ineligible_not_ranked",
                       scores["SYNV05"].eligible, False))
    cases.append(_case("gate_with_gaps", bundle.summary.gate_state,
                       GATE_READY_WITH_GAPS))
    cases.append(_case("mandatory_missing_total",
                       bundle.summary.mandatory_missing, 2))
    cases.append(_case("checklist_total", len(bundle.checklist), 7))
    cases.append(_case("checklist_first_is_mandatory",
                       (bundle.checklist[0].req_id,
                        bundle.checklist[0].mandatory), ("F01", True)))
    cases.append(_case("checklist_status_matches_capability",
                       bundle.checklist[0].status, STATUS_MISSING))
    cases.append(_case("checklist_unknown_branch",
                       build_checklist(
                           ManuscriptProfile(
                               keywords=[Keyword("marker stability", 1.0, True)],
                               capabilities={}),
                           bundle.venues[0])[0].status, STATUS_UNKNOWN))
    cases.append(_case("format_completeness",
                       bundle.summary.format_completeness,
                       round(3 / 5, 12)))
    cases.append(_case("checklist_coverage_matches_declared",
                       len(bundle.checklist),
                       len(bundle.primary_venue().format_requirements)))
    cases.append(_case("weights_summary",
                       round(bundle.summary.weights_sum, 12), 1.0))
    cases.append(_case("rank_margin_positive",
                       bundle.summary.rank_margin > 0, True))
    cases.append(_case("fingerprint_length",
                       len(bundle.fingerprint), 64))
    cases.append(_case("recompute_ok", bundle.recompute_check.get("ok"), True))

    # --- G. 不同候选集合：排序随之变化 ---
    altered = _variant_payload(drop_venue_ids=["SYNV01"])
    altered_bundle = plan_selection(altered, run_ts=SELFTEST_TS)
    cases.append(_case("altered_primary", altered_bundle.primary_id, "SYNV03"))
    cases.append(_case("altered_backup", altered_bundle.backup_id, "SYNV02"))
    cases.append(_case("altered_eligible", altered_bundle.summary.eligible_total,
                       2))
    narrowed = _variant_payload(keep_venue_ids=["SYNV03"])
    cases.append(_case("single_candidate_raises",
                       _raises(VenueCatalogError,
                               lambda: plan_selection(narrowed,
                                                      run_ts=SELFTEST_TS)),
                       True))

    # --- H. 阻塞与缺备选分支 ---
    only_one = _variant_payload(keep_venue_ids=["SYNV01", "SYNV04", "SYNV05"])
    one_bundle = plan_selection(only_one, run_ts=SELFTEST_TS)
    cases.append(_case("backup_missing_flag",
                       (one_bundle.backup_id,
                        one_bundle.summary.backup_present), ("", False)))
    cases.append(_case("backup_missing_gate", one_bundle.summary.gate_state,
                       GATE_BACKUP_MISSING))
    cases.append(_case("backup_missing_blocking",
                       CODE_BACKUP_MISSING in
                       {item.code for item in one_bundle.blocking()}, True))
    all_bad = _variant_payload(keep_venue_ids=["SYNV04", "SYNV05"])
    cases.append(_case("no_eligible_raises",
                       _raises(NoEligibleVenueError,
                               lambda: plan_selection(all_bad,
                                                      run_ts=SELFTEST_TS)),
                       True))
    try:
        plan_selection(all_bad, run_ts=SELFTEST_TS)
    except NoEligibleVenueError as exc:
        cases.append(_case("no_eligible_codes",
                           sorted(exc.codes),
                           [CODE_TYPE_INCOMPATIBLE,
                            CODE_DEADLINE_TOO_SOON,
                            CODE_SCOPE_MISMATCH]))
    else:
        cases.append(_case("no_eligible_codes", "未抛出", "应抛出"))
    no_gap = copy.deepcopy(payload)
    for candidate in no_gap["candidates"]:
        for requirement in candidate["format_requirements"]:
            requirement["capability_key"] = "structured_abstract"
    no_gap["candidates"] = [row for row in no_gap["candidates"]
                            if row["venue_id"] in ("SYNV01", "SYNV02")]
    gap_bundle = plan_selection(no_gap, run_ts=SELFTEST_TS)
    cases.append(_case("gate_ready_when_no_gap",
                       gap_bundle.summary.gate_state, GATE_READY))
    cases.append(_case("gate_ready_missing_zero",
                       gap_bundle.summary.mandatory_missing, 0))

    # --- I. schema 与输入异常 ---
    cases.append(_case("missing_manuscript_raises",
                       _raises(VenueInputError,
                               lambda: plan_selection(
                                   {"candidates": payload["candidates"]},
                                   run_ts=SELFTEST_TS)), True))
    empty_keywords = copy.deepcopy(payload)
    empty_keywords["manuscript"]["keywords"] = []
    cases.append(_case("empty_keywords_raises",
                       _raises(ManuscriptProfileError,
                               lambda: plan_selection(
                                   empty_keywords, run_ts=SELFTEST_TS)), True))
    no_core = copy.deepcopy(payload)
    for keyword in no_core["manuscript"]["keywords"]:
        keyword["core"] = False
    cases.append(_case("no_core_keyword_raises",
                       _raises(ManuscriptProfileError,
                               lambda: plan_selection(
                                   no_core, run_ts=SELFTEST_TS)), True))
    duplicate = copy.deepcopy(payload)
    duplicate["candidates"][1]["venue_id"] = duplicate["candidates"][0][
        "venue_id"]
    cases.append(_case("duplicate_venue_raises",
                       _raises(VenueCatalogError,
                               lambda: plan_selection(
                                   duplicate, run_ts=SELFTEST_TS)), True))
    negative_weight = copy.deepcopy(payload)
    negative_weight["weights"]["scope"] = -0.2
    cases.append(_case("negative_weight_raises",
                       _raises(ThresholdConfigError,
                               lambda: normalize_weights(
                                   negative_weight["weights"])), True))
    bad_deadline = copy.deepcopy(payload)
    bad_deadline["candidates"][0]["deadline"] = {
        "policy": "fixed", "next_deadline": "2020/06/30"}
    cases.append(_case("bad_deadline_raises",
                       _raises(VenueCatalogError,
                               lambda: plan_selection(
                                   bad_deadline, run_ts=SELFTEST_TS)), True))
    short_list = copy.deepcopy(payload)
    short_list["candidates"][0]["format_requirements"] = []
    cases.append(_case("empty_format_list_raises",
                       _raises(VenueCatalogError,
                               lambda: plan_selection(
                                   short_list, run_ts=SELFTEST_TS)), True))
    missing_ts = copy.deepcopy(payload)
    cases.append(_case("missing_run_ts_raises",
                       _raises(VenueInputError,
                               lambda: plan_selection(missing_ts)), True))

    # --- J. JSON 往返一致性 ---
    manuscript = payload["manuscript"]
    manuscript_obj = ManuscriptProfile.from_dict(manuscript)
    cases.append(_case("manuscript_roundtrip",
                       ManuscriptProfile.from_dict(
                           manuscript_obj.to_dict()).to_dict(),
                       manuscript_obj.to_dict()))
    venue_obj = VenueProfile.from_dict(payload["candidates"][0])
    cases.append(_case("venue_roundtrip",
                       VenueProfile.from_dict(venue_obj.to_dict()).to_dict(),
                       venue_obj.to_dict()))
    item_obj = FormatItem(seq=1, req_id="R1", item="条目",
                          capability_key="k1", status=STATUS_SATISFIED)
    cases.append(_case("format_item_roundtrip",
                       FormatItem.from_dict(item_obj.to_dict()).to_dict(),
                       item_obj.to_dict()))
    bundle_dict = bundle.to_dict()
    cases.append(_case("bundle_roundtrip",
                       SelectionBundle.from_dict(bundle_dict).to_dict(),
                       bundle_dict))
    summary_obj = bundle.summary
    cases.append(_case("summary_roundtrip",
                       SelectionSummary.from_dict(
                           summary_obj.to_dict()).to_dict(),
                       summary_obj.to_dict()))

    # --- K. 渲染与派生结构 ---
    rows = candidate_rows(bundle)
    cases.append(_case("candidate_rows_total", len(rows), 5))
    cases.append(_case("candidate_rows_fields",
                       sorted(rows[0]), sorted(CANDIDATE_FIELDS)))
    checklist_csv = checklist_rows(bundle)
    cases.append(_case("checklist_rows_total", len(checklist_csv), 7))
    cases.append(_case("checklist_rows_fields",
                       sorted(checklist_csv[0]), sorted(CHECKLIST_FIELDS)))
    guide = bundle.guide_digest
    cases.append(_case("guide_digest_length", len(guide["digest"]), 64))
    cases.append(_case("guide_digest_stable",
                       build_guide_digest(bundle.primary_venue())["digest"],
                       guide["digest"]))
    cases.append(_case("guide_template_missing_count",
                       len(guide["template_parts_missing"]), 0))
    manifest = build_template_manifest(bundle)
    cases.append(_case("template_manifest_no_download",
                       manifest["download_performed"], False))
    probe = _RenderProbe(origins=[{"name": "081_input"}])
    markdown = render_markdown(bundle, {"available": False, "reason": "自测"},
                               probe, {"081_venue.md": "0" * 64})
    heading_total = sum(1 for line in markdown.splitlines()
                        if line.startswith("## "))
    cases.append(_case("markdown_section_total", heading_total,
                       len(DOC_SECTIONS)))
    cases.append(_case("markdown_has_primary", "# 步骤 081" in markdown, True))
    actions = build_actions(bundle, {"available": False})
    cases.append(_case("actions_include_upstream_gap",
                       any(item["type"] == "upstream_gap" for item in actions),
                       True))
    cases.append(_case("actions_include_format_gap",
                       any(item["type"] == "format_gap" for item in actions),
                       True))
    same = plan_selection(payload, run_ts=SELFTEST_TS)
    cases.append(_case("deterministic_fingerprint", same.fingerprint,
                       bundle.fingerprint))
    cases.append(_case("approval_ref_empty_untested",
                       compare_approval_ref(
                           bundle.manuscript,
                           {"available": True, "record_parsed": True,
                            "released_claim_ids": ["X1"]})["cross_checked"],
                       False))
    return cases


# ---------------------------------------------------------------------------
# 14. Step 类：装载 -> 计算 -> 写产物 -> 断言
# ---------------------------------------------------------------------------


class Step081(Step):
    SPEC_NUM = 81
    # 机器只给排序建议；"投哪一本"与模板获取都必须由研究者确认。
    requires_human = True
    description = ("目标期刊/会议遴选：TF-IDF 范围匹配 + 加权打分 + 资格门槛 "
                   "+ 格式清单 + 备选 venue")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.bundle: SelectionBundle | None = None
        self.upstream: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_hashes: dict[str, str] = {}

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        self.ctx.event("load_input", name=INPUT_NAME)
        payload, config = load_input(self.ctx)
        self.payload = payload
        self.config = config
        run_ts = normalize_text(payload.get("generated_at") or "") \
            or io.utc_now_iso()
        bundle = plan_selection(payload, config=config, run_ts=run_ts)
        upstream = collect_upstream(self.ctx, bundle.manuscript)
        extra = apply_upstream_violations(bundle, upstream)
        if extra:
            bundle.violations = sort_violations(
                list(bundle.violations) + extra)
            bundle.summary = compute_summary(bundle, self._ordered(bundle))
            bundle.summary.gate_state = compute_gate(bundle)
            bundle.fingerprint = selection_fingerprint(bundle)
        bundle.upstream_check = dict(upstream)
        self.bundle = bundle
        self.upstream = upstream
        self.selftest_results = self_test()
        return self._write()

    @staticmethod
    def _ordered(bundle: SelectionBundle) -> list[VenueScore]:
        return sorted((item for item in bundle.scores if item.eligible),
                      key=lambda item: item.rank if item.rank else 999)

    def _write(self) -> StepResult:
        bundle = self.bundle
        if bundle is None:
            raise VenueInputError("遴选结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []

        written.append(store.write_csv(ARTIFACT_CANDIDATES,
                                       candidate_rows(bundle),
                                       CANDIDATE_FIELDS))
        written.append(store.write_csv(ARTIFACT_CHECKLIST,
                                       checklist_rows(bundle),
                                       CHECKLIST_FIELDS))
        written.append(store.write_json(ARTIFACT_TEMPLATE,
                                        build_template_manifest(bundle)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

        # 先算出除主报告以外的产物哈希，再写主报告：报告中列出的是它所依赖的
        # 产物哈希，不列自身（列自身会因重渲染而必然失效）。
        hashes: dict[str, str] = {}
        for path in written:
            hashes[path.name] = io.sha256_file(path)
        markdown = render_markdown(bundle, self.upstream, self.ctx, hashes)
        written.append(store.write_text(ARTIFACT_MD, markdown))
        hashes[ARTIFACT_MD] = io.sha256_file(store.resolve(ARTIFACT_MD))
        self.artifact_hashes = dict(hashes)

        written.append(store.write_json(
            ARTIFACT_JSON,
            render_selection_payload(bundle, self.upstream, self.ctx, hashes)))
        hashes[ARTIFACT_JSON] = io.sha256_file(store.resolve(ARTIFACT_JSON))
        self.artifact_hashes = dict(hashes)

        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(bundle, self.upstream,
                                        self.selftest_results, hashes)))

        return self.ctx.result(
            artifacts=written,
            metrics={
                "candidate_total": bundle.summary.candidate_total,
                "eligible_total": bundle.summary.eligible_total,
                "ineligible_total": bundle.summary.ineligible_total,
                "primary_id": bundle.primary_id,
                "backup_id": bundle.backup_id,
                "rank_margin": bundle.summary.rank_margin,
                "mandatory_total": bundle.summary.mandatory_total,
                "mandatory_missing": bundle.summary.mandatory_missing,
                "checklist_total": bundle.summary.checklist_total,
                "core_coverage_primary":
                    bundle.summary.core_coverage_primary,
                "gate_state": bundle.summary.gate_state,
                "warning_total": bundle.summary.warning_total,
                "blocking_total": bundle.summary.blocking_total,
                "fingerprint": bundle.fingerprint,
                "recompute_ok": bundle.recompute_check.get("ok", False),
                "upstream_available": self.upstream.get("available", False),
                "self_test_passed": sum(1 for item in self.selftest_results
                                        if item["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": ("SYNTHETIC_SELFTEST" if bundle.synthetic
                                else "RESEARCHER_INPUT"),
            },
            note=("遴选为程序化排序建议；最终投稿决策、模板下载与版本核对"
                  "需研究者人工完成"),
        )

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()

    def _checks(self) -> list[Check]:
        bundle = self.bundle
        if bundle is None:
            return [Check("selection_built", False,
                          "遴选结果未生成，无法核对产物", ARTIFACT_JSON)]
        checks: list[Check] = []
        store = self.store

        # 1. 主产物章节完整且可读
        try:
            markdown = store.read_text(ARTIFACT_MD)
        except (FileNotFoundError, OSError):
            markdown = ""
        headings = [line for line in markdown.splitlines()
                    if line.startswith("## ")]
        checks.append(Check(
            name="venue_report_sections_complete",
            passed=(len(headings) == len(DOC_SECTIONS)
                    and all(f"## {index}. {title}" in markdown
                            for index, title in enumerate(DOC_SECTIONS, 1))),
            detail=(f"主产物章节 {len(headings)} 个（要求 {len(DOC_SECTIONS)}），"
                    "标题与 DOC_SECTIONS 逐条一致"),
            evidence=ARTIFACT_MD))

        # 2. 候选打分表行数与字段完整
        try:
            rows = io.read_csv(store.resolve(ARTIFACT_CANDIDATES))
        except (FileNotFoundError, OSError, ValueError):
            rows = []
        checks.append(Check(
            name="candidate_csv_rows_match_candidates",
            passed=(len(rows) == len(bundle.venues)
                    and {row.get("venue_id", "") for row in rows}
                    == {item.venue_id for item in bundle.venues}
                    and list(rows[0].keys()) == list(CANDIDATE_FIELDS)
                    if rows else False),
            detail=(f"CSV 行数 {len(rows)}，候选数 {len(bundle.venues)}，"
                    f"表头 {len(rows[0]) if rows else 0} 列"),
            evidence=ARTIFACT_CANDIDATES))

        # 3. 排序单调且名次连续
        eligible = [item for item in bundle.scores if item.eligible]
        ordered = sorted(eligible, key=lambda item: item.rank)
        monotone = all(ordered[i].total >= ordered[i + 1].total - 1e-12
                       for i in range(len(ordered) - 1)) if ordered else False
        checks.append(Check(
            name="ranking_monotone_and_dense",
            passed=(bool(ordered)
                    and [item.rank for item in ordered]
                    == list(range(1, len(ordered) + 1))
                    and monotone),
            detail=(f"合格候选 {len(ordered)} 个，名次 "
                    f"{[item.rank for item in ordered]}，总分序列 "
                    f"{[round(item.total, 3) for item in ordered]} 单调不增"),
            evidence=ARTIFACT_JSON))

        # 4. scope 匹配由输入重算，并用阈值核对
        cosines = scope_similarities(bundle.manuscript, bundle.venues,
                                     float(bundle.thresholds["idf_smoothing"]))
        primary = bundle.primary()
        primary_venue = bundle.primary_venue()
        recomputed_cosine = cosines.get(primary.venue_id, -1.0) \
            if primary else -1.0
        coverage, matched_core, _core = core_coverage(
            bundle.manuscript.keywords,
            primary_venue.tokens() if primary_venue else set())
        threshold = float(bundle.thresholds["min_scope_cosine"])
        min_cov = float(bundle.thresholds["min_core_coverage"])
        checks.append(Check(
            name="primary_scope_match_recomputed",
            passed=(primary is not None
                    and abs(recomputed_cosine - primary.scope_cosine) < 1e-9
                    and recomputed_cosine >= threshold
                    and coverage >= min_cov
                    and bool(matched_core)),
            detail=(f"主投 {bundle.primary_id} 重算余弦 "
                    f"{recomputed_cosine:.6f}（阈值 {threshold}），核心覆盖 "
                    f"{coverage:.6f}（阈值 {min_cov}），命中核心词 "
                    f"{len(matched_core)} 个"),
            evidence=ARTIFACT_JSON))

        # 5. 备选存在、与主投不同、且自身合格
        backup = bundle.backup()
        checks.append(Check(
            name="backup_venue_present_and_eligible",
            passed=(bool(bundle.backup_id)
                    and bundle.backup_id != bundle.primary_id
                    and backup is not None and backup.eligible
                    and backup.rank == 2),
            detail=(f"备选 {bundle.backup_id or '缺失'}"
                    + (f"（名次 {backup.rank}、总分 {backup.total:.6f}）"
                       if backup else "，无合格备选")),
            evidence=ARTIFACT_JSON))

        # 6. 格式清单覆盖集合与 venue 声明完全一致
        declared = [item.req_id for item in
                    (primary_venue.format_requirements
                     if primary_venue else [])]
        listed = [item.req_id for item in bundle.checklist]
        checks.append(Check(
            name="format_checklist_covers_declared",
            passed=(bool(listed) and listed == sorted(
                declared, key=lambda value: (
                    0 if next(item.mandatory
                             for item in primary_venue.format_requirements
                             if item.req_id == value) else 1,
                    canonical_term(value)))
                if primary_venue else False),
            detail=(f"清单 {len(listed)} 条，venue 声明 {len(declared)} 条，"
                    "逐条按必备优先、编号升序排列"),
            evidence=ARTIFACT_CHECKLIST))

        # 7. 每条状态与稿件能力逐项一致
        mismatch: list[str] = []
        for item in bundle.checklist:
            capability = bundle.manuscript.capability(item.capability_key)
            expected = (STATUS_SATISFIED if capability is True else
                        STATUS_MISSING if capability is False else
                        STATUS_UNKNOWN)
            if item.status != expected:
                mismatch.append(f"{item.req_id}:{item.status}!={expected}")
        checks.append(Check(
            name="format_status_matches_capabilities",
            passed=bool(bundle.checklist) and not mismatch,
            detail=(f"逐项核对 {len(bundle.checklist)} 条状态，"
                    f"不一致 {len(mismatch)} 条"
                    + (f"：{mismatch[:3]}" if mismatch else "")),
            evidence=ARTIFACT_CHECKLIST))

        # 8. 必备缺口计数与门禁一致
        gaps = [item for item in bundle.checklist
                if item.mandatory and item.status != STATUS_SATISFIED]
        expected_gate = (GATE_BACKUP_MISSING if not bundle.backup_id else
                         GATE_READY_WITH_GAPS if gaps else GATE_READY)
        checks.append(Check(
            name="mandatory_gap_and_gate_consistent",
            passed=(bundle.summary.mandatory_missing == len(gaps)
                    and bundle.summary.gate_state == expected_gate),
            detail=(f"必备缺口 {bundle.summary.mandatory_missing} 条（重算 "
                    f"{len(gaps)}），门禁 {bundle.summary.gate_state}（应为 "
                    f"{expected_gate}）"),
            evidence=ARTIFACT_JSON))

        # 9. 权重由输入归一化得到，和恒为 1
        input_weights = normalize_weights(self.payload.get("weights"))
        checks.append(Check(
            name="weights_normalized_from_input",
            passed=(abs(sum(bundle.weights.values()) - 1.0) < 1e-9
                    and all(abs(bundle.weights[key]
                                - input_weights[key]) < 1e-12
                            for key in WEIGHT_KEYS)),
            detail=("权重 " + "、".join(
                f"{key}={bundle.weights[key]:.6f}" for key in WEIGHT_KEYS)
                + f"，和 {sum(bundle.weights.values()):.6f}"),
            evidence=ARTIFACT_JSON))

        # 10. 结构化产物 JSON 往返一致
        try:
            stored = store.read_json(ARTIFACT_JSON)
        except (FileNotFoundError, OSError, ValueError):
            stored = {}
        raw_bundle = stored.get("bundle") if isinstance(stored, Mapping) else None
        roundtrip_ok = False
        if isinstance(raw_bundle, Mapping):
            roundtrip_ok = (SelectionBundle.from_dict(raw_bundle).to_dict()
                            == dict(raw_bundle))
        checks.append(Check(
            name="selection_json_roundtrip",
            passed=roundtrip_ok,
            detail=("结构化 bundle 可被 from_dict 复原且逐字段一致"
                    if roundtrip_ok else
                    "bundle 往返不一致或产物缺失"),
            evidence=ARTIFACT_JSON))

        # 11. 独立重算与指纹一致
        recompute = bundle.recompute_check
        checks.append(Check(
            name="independent_recompute_matches",
            passed=(bool(recompute.get("ok"))
                    and recompute.get("recomputed_fingerprint")
                    == bundle.fingerprint
                    and is_sha256(bundle.fingerprint)),
            detail=(f"重算差异 {len(recompute.get('mismatches', []))} 条，"
                    f"指纹 {bundle.fingerprint[:16]}… 一致"),
            evidence=ARTIFACT_VERIFICATION))

        # 12. 指南摘要哈希可复算
        digest_ok = False
        if primary_venue is not None:
            digest_ok = (build_guide_digest(primary_venue)["digest"]
                         == bundle.guide_digest.get("digest"))
        checks.append(Check(
            name="guide_digest_recomputable",
            passed=digest_ok and is_sha256(
                bundle.guide_digest.get("digest", "")),
            detail=("指南摘要 SHA-256 与主投 venue 结构化字段复算一致"
                    if digest_ok else "指南摘要哈希不可复算或缺失"),
            evidence=ARTIFACT_JSON))

        # 13. 自测全过且数量达标
        try:
            self_payload = store.read_json(ARTIFACT_SELFTEST)
        except (FileNotFoundError, OSError, ValueError):
            self_payload = {}
        passed_cases = int(_as_optional_int(
            self_payload.get("passed")) or 0)
        total_cases = int(_as_optional_int(self_payload.get("total")) or 0)
        checks.append(Check(
            name="embedded_self_test_all_passed",
            passed=(total_cases >= 40 and passed_cases == total_cases),
            detail=f"内嵌自测 {passed_cases}/{total_cases} 通过",
            evidence=ARTIFACT_SELFTEST))

        # 14. 格式清单 CSV 与 JSON 一致
        try:
            csv_rows = io.read_csv(store.resolve(ARTIFACT_CHECKLIST))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        csv_ok = (len(csv_rows) == len(bundle.checklist)
                  and [row.get("req_id", "") for row in csv_rows]
                  == [item.req_id for item in bundle.checklist]
                  and all(row.get("status", "") == item.status
                          for row, item in zip(csv_rows, bundle.checklist)))
        checks.append(Check(
            name="format_checklist_csv_matches_json",
            passed=csv_ok,
            detail=(f"CSV {len(csv_rows)} 行与 JSON 清单逐条一致"
                    if csv_ok else "CSV 与 JSON 清单不一致或缺失"),
            evidence=ARTIFACT_CHECKLIST))

        # 15. 结构化记录里的产物哈希与磁盘逐一相符
        recorded_hashes = (stored.get("artifact_hashes")
                           if isinstance(stored, Mapping) else {}) or {}
        hash_mismatch: list[str] = []
        for name, digest in recorded_hashes.items():
            path = store.resolve(str(name))
            if not path.is_file():
                hash_mismatch.append(f"{name}:缺失")
                continue
            if io.sha256_file(path) != str(digest):
                hash_mismatch.append(f"{name}:哈希不符")
        checks.append(Check(
            name="recorded_hashes_match_disk",
            passed=bool(recorded_hashes) and not hash_mismatch,
            detail=(f"登记产物哈希 {len(recorded_hashes)} 个，"
                    f"不一致 {len(hash_mismatch)} 个"
                    + (f"：{hash_mismatch[:3]}" if hash_mismatch else "")),
            evidence=ARTIFACT_JSON))

        # 16. 数据血缘与上游可用性如实登记
        origins = list(getattr(self.ctx, "data_origins", []))
        has_input = any(item.get("name") == INPUT_NAME for item in origins)
        upstream_flag = self.upstream.get("available")
        checks.append(Check(
            name="data_lineage_recorded",
            passed=(has_input and isinstance(upstream_flag, bool)
                    and bool(origins)),
            detail=(f"输入来源 {len(origins)} 条（含 {INPUT_NAME}="
                    f"{has_input}），上游 080 可用={upstream_flag}"),
            evidence=ARTIFACT_VERIFICATION))

        # 17. 不合格候选未被写成推荐
        checks.append(Check(
            name="ineligible_never_recommended",
            passed=(bundle.primary_id not in
                    {item.venue_id for item in bundle.ineligible_scores()}
                    and (not bundle.backup_id
                         or bundle.backup_id not in
                         {item.venue_id
                          for item in bundle.ineligible_scores()})),
            detail=(f"主投 {bundle.primary_id} / 备选 "
                    f"{bundle.backup_id or '缺失'} 均来自合格集合"),
            evidence=ARTIFACT_CANDIDATES))

        return checks


STEP_CLASS = Step081


# ---------------------------------------------------------------------------
# 15. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 081 target_venue_selection：期刊/会议匹配遴选")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置确定性自测")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部内置自测名称")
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
        ctx = context_for(STEP_NUM, mode="selftest")
        result = STEP_CLASS(ctx).execute()
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2,
                         default=str))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    _sys.exit(main())
