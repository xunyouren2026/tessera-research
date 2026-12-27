# -*- coding: utf-8 -*-
"""步骤 085/100 · internal_consistency（检查正文数字与表格/图一致）。

规格唯一来源：项目根 ``steps_data.py`` 的 num=85 记录，本模块不另写一套规格。
    职责  : 检查正文数字与表格/图一致
    输入  : 082 全文初稿（本步另需研究者录入的四层数值记录）
    输出  : 一致性报告
    产物  : outputs/085_consistency.json
    验收  : 正文-表-图-摘要四层数字一致；不一致项 100% 修复
    关联  : researchkit G6（writing.consistency）/ K2（verify.text_consistency）
            / K3（verify.figure_audit）

本模块把"四层数字一致"变成**可逐条复算的数值比对**，而不是用一句"已核对"
糊过去。输入是同一指标在四个来源中的数值记录，每条含指标名、所属层、数值、
单位与上下文位置；四个层分别是：

    * ``body``     正文（结果段/讨论段中写出的数字）
    * ``table``    表格（单元格中的数字，通常是最原始的数据）
    * ``figure``   图（柱高/折线端点标注的数字）
    * ``abstract`` 摘要（摘要中复述的关键数字）

计算链（每一步的中间量都写进产物，可被验收独立重算）：

    1. **数值归一化**（``parse_value``）
       - 全角折半角（NFKC），去空白与货币/正负号修饰；
       - 千分位 ``1,234`` → 1234；科学计数 ``1.234e3`` → 1234.0；
       - 百分号 ``91.2%`` 与千分号 ``1.5‰`` 视为**数值自身的刻度标记**，
         优先于字段声明的单位（两者冲突时记 ``unit_marker_conflict``）；
       - 区间 ``88.1-90.4`` / ``88.1~90.4`` / ``88.1 至 90.4`` 解析为
         ``[low, high]``，保留端点小数位；``±0.3`` 记为不确定度标记；
       - 记录打印小数位 ``decimals``，用于"四舍五入容差"（见第 3 点）；
       - 无法解析的写法一律记 ``value_unparsable``，绝不猜数值。

    2. **单位归一与换算**（``unit_info`` / ``convert_value``）
       - 单位被折成 ``(量纲, 到基准的倍率)``：比例类 ratio(1)/percent(0.01)/
         permille(0.001)/ppm(1e-6)；计数类 count/千/万/百万；时间类
         s/ms/min/h/d；长度类 mm/cm/m/km；质量类 μg/mg/g/kg/t。
       - 同量纲可互换，跨量纲不可比（记 ``unit_incompatible``，不猜）；
       - 未知单位只与"完全相同的未知单位"可比，避免把不同物理量硬凑。

    3. **四层比对**（``analyze_metric``）
       - 每个 (指标, 层) 是一个单元格：单元格内多条记录若互不一致即
         ``within_layer_conflict``（同一层自相矛盾，比跨层偏差更严重）；
       - 参考值按策略选取：``priority`` 模式取优先级最高且有数据的层
         （默认 表 > 图 > 正文 > 摘要），``median`` 模式取全量记录中位数；
         两种模式的参考值都写进产物，便于复核"换参考值结论是否翻转"；
       - 偏差 = 记录与参考区间的距离（区间重叠即为 0），
         相对误差 = 距离 / max(|参考中点|, rel_floor)；
       - **判定容差** = max(tol_abs, tol_rel×|参考|) + 两侧四舍五入余量
         （各 0.5×10^-decimals×单位倍率）。因此 ``91.2%`` 与 ``91.20%``、
         ``91.2%`` 与 ``91.199%``（同保留 1 位）都判一致——这是"打印精度"
         而不是"放宽标准"，余量随小数位自动收紧；
       - 严重级按相对误差分档：一致为 info；不一致再分 minor / major /
         critical；跨量纲一律 critical。

    4. **修复建议与影子复检**（``plan_patches`` / ``run_repair_loop``）
       - 每个可修记录给出一条补丁：目标层、目标位置、原值、建议值
         （= 参考值换算回该记录单位后按其小数位输出）、建议单位、理由；
       - 补丁**只作用于内存中的影子副本**，逐轮复检直到零不一致；
         程序不修改任何原稿文件，也不声称已代作者改稿；
       - 不可自动修复项（单位跨量纲、数值无法解析、缺层、记录缺位置）
         单独列为"需作者处理"，逐条给出对象、原因与动作；
       - 最终残余不一致数写进产物；验收要求为 0。

    5. **上游 082 定位核对**（``read_upstream``）
       - 只读 082 的 ``082_manuscript.json``：章节 id、图号/表号映射；
       - 核对本步记录里引用的图号/表号/章节是否真的存在于上游初稿；
       - 上游缺失**不算失败**，如实记 ``available=false`` 与原因，
         绝不编造"已与初稿对照"的结论。

产物（全部由结构化结果驱动，程序不新增研究句子）：

    * ``085_consistency.json``：主产物。含口径声明、策略、逐条数值记录与解析结果、
      四层矩阵、指标级比对、问题清单、修复补丁、修复轮次、残余复核、
      约束实测、上游对照、统计与指纹；
    * ``085_consistency.md``：人读报告（含三段机器可复读标记）；
    * ``085_issues.csv``：不一致清单（层级/位置/原值/参考值/相对误差/严重级/动作）；
    * ``085_repairs.csv``：修复建议（补丁逐条，含应用后复检结果）；
    * ``085_metric_matrix.csv``：四层数值矩阵（指标 × 层，含归一值）；
    * ``085_self_test.json`` / ``085_verification.json``：自测与核验记录。

它明确不做、也绝不伪装做的事：

    * 不判断数字背后的科学含义：本步只比对"数值是否一致"，不评价指标是否
      选得对、不判断效应是否有意义、不做统计检验。
    * 不改原稿：修复只发生在影子副本里，产物是建议；改稿由作者完成。
    * 不编造缺失值：缺层记缺层，无法解析记无法解析，跨量纲记不可比，
      三者都不会被"补一个数"掩盖。
    * 不联网：不查期刊、不查数据仓库。
    * 不把自检合成材料当研究证据：自检模式产物带 SYNTHETIC 声明；
      真实模式缺输入由框架抛 ``EvidenceError`` 阻塞。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 085_internal_consistency/s085_internal_consistency.py --self-test
    python -m research_agent run 085 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（085_internal_consistency/），不是 Python 包。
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
# 0. 常量、受控枚举、单位表、编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 85
SLUG = "internal_consistency"

INPUT_NAME = "085_input"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_JSON = spec_of(STEP_NUM).artifact_rel       # 085_consistency.json
ARTIFACT_MD = "085_consistency.md"                   # 人读报告
ARTIFACT_ISSUES = "085_issues.csv"                   # 不一致清单
ARTIFACT_REPAIRS = "085_repairs.csv"                 # 修复建议
ARTIFACT_MATRIX = "085_metric_matrix.csv"            # 四层数值矩阵
ARTIFACT_SELFTEST = "085_self_test.json"             # 内嵌自测记录
ARTIFACT_VERIFICATION = "085_verification.json"      # 核验记录

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 上游：规格声明输入来自 082 全文初稿；只做可选读取，缺失不算失败。
UPSTREAM_STEP = 82
UPSTREAM_LABEL = "full_draft_v1"
UPSTREAM_MANUSCRIPT_FILE = "082_manuscript.json"

# 核查口径：只比对数值层面的一致性。
CONSISTENCY_SCOPE = "four_layer_numeric_layers"
SCOPE_STATEMENT = (
    "本报告只比对同一指标在正文/表/图/摘要四层中出现的数值是否一致；"
    "不评价指标选择、不做统计推断、不判断结论是否成立"
)
REPAIR_STATEMENT = (
    "修复补丁只作用于内存影子副本并逐轮复检，未修改任何原稿文件；"
    "采纳与否由作者决定，报告中的建议值不是已落地的修改"
)
REFERENCE_STATEMENT = (
    "参考值取表格优先（表>图>正文>摘要）且取该层中位数；"
    "表格通常是数据源头，若表格缺失则回退到下一层并在产物中写明"
)

# 四个层：正文 / 表 / 图 / 摘要。
LAYER_BODY = "body"
LAYER_TABLE = "table"
LAYER_FIGURE = "figure"
LAYER_ABSTRACT = "abstract"
LAYERS: tuple[str, ...] = (LAYER_BODY, LAYER_TABLE, LAYER_FIGURE, LAYER_ABSTRACT)
LAYER_LABELS: dict[str, str] = {
    LAYER_BODY: "正文",
    LAYER_TABLE: "表",
    LAYER_FIGURE: "图",
    LAYER_ABSTRACT: "摘要",
}
LAYER_ALIASES: dict[str, str] = {
    "body": LAYER_BODY, "main": LAYER_BODY, "text": LAYER_BODY,
    "正文": LAYER_BODY, "文本": LAYER_BODY, "主体": LAYER_BODY, "结果段": LAYER_BODY,
    "table": LAYER_TABLE, "tab": LAYER_TABLE, "tables": LAYER_TABLE,
    "表": LAYER_TABLE, "表格": LAYER_TABLE, "表数据": LAYER_TABLE,
    "figure": LAYER_FIGURE, "fig": LAYER_FIGURE, "figures": LAYER_FIGURE,
    "图": LAYER_FIGURE, "图数据": LAYER_FIGURE, "插图": LAYER_FIGURE,
    "abstract": LAYER_ABSTRACT, "summary": LAYER_ABSTRACT, "摘要": LAYER_ABSTRACT,
    "概要": LAYER_ABSTRACT,
}

# 参考层优先级：表格通常是数据源头，图次之，正文复述，摘要最后。
DEFAULT_REFERENCE_PRIORITY: tuple[str, ...] = (
    LAYER_TABLE, LAYER_FIGURE, LAYER_BODY, LAYER_ABSTRACT,
)
REFERENCE_MODE_PRIORITY = "priority"
REFERENCE_MODE_MEDIAN = "median"
REFERENCE_MODES: tuple[str, ...] = (REFERENCE_MODE_PRIORITY, REFERENCE_MODE_MEDIAN)

# 数值解析结果的四种形态。
KIND_SCALAR = "scalar"
KIND_INTERVAL = "interval"
KIND_UNPARSABLE = "unparsable"
KIND_MISSING = "missing"
READING_KINDS: tuple[str, ...] = (
    KIND_SCALAR, KIND_INTERVAL, KIND_UNPARSABLE, KIND_MISSING,
)

# 严重级：critical 阻断（必须改）/ major 重要 / minor 轻微 / info 提示。
SEVERITY_CRITICAL = "critical"
SEVERITY_MAJOR = "major"
SEVERITY_MINOR = "minor"
SEVERITY_INFO = "info"
SEVERITY_ORDER = {
    SEVERITY_CRITICAL: 0,
    SEVERITY_MAJOR: 1,
    SEVERITY_MINOR: 2,
    SEVERITY_INFO: 3,
}
SEVERITY_SET = frozenset(SEVERITY_ORDER)
SEVERITY_LABELS: dict[str, str] = {
    SEVERITY_CRITICAL: "阻断",
    SEVERITY_MAJOR: "重要",
    SEVERITY_MINOR: "轻微",
    SEVERITY_INFO: "提示",
}

# 全部问题代码：新增代码必须登记在此，产物自检与图例会用到。
ISSUE_CODES: tuple[str, ...] = (
    "value_unparsable",
    "value_missing",
    "record_location_missing",
    "record_metric_missing",
    "record_layer_unknown",
    "duplicate_record",
    "unit_incompatible",
    "unit_variant",
    "unit_marker_conflict",
    "within_layer_conflict",
    "cell_missing",
    "value_deviation",
    "single_layer_metric",
    "reference_missing",
    "upstream_unavailable",
    "upstream_section_absent",
    "upstream_figure_absent",
    "upstream_table_absent",
    "repair_unresolved",
)
ISSUE_CODE_SET = frozenset(ISSUE_CODES)

# 会破坏"四层数值一致"的问题代码：验收要求这些项在影子修复后归零。
INCONSISTENCY_CODES = frozenset({
    "value_unparsable",
    "value_missing",
    "record_metric_missing",
    "record_layer_unknown",
    "unit_incompatible",
    "within_layer_conflict",
    "cell_missing",
    "value_deviation",
    "reference_missing",
})

# 需作者处理（不可由本程序在影子副本里修好）的问题代码。
AUTHOR_REQUIRED_CODES = frozenset({
    "value_unparsable",
    "value_missing",
    "record_location_missing",
    "record_metric_missing",
    "record_layer_unknown",
    "unit_incompatible",
    "reference_missing",
    "upstream_unavailable",
    "upstream_section_absent",
    "upstream_figure_absent",
    "upstream_table_absent",
    "repair_unresolved",
})

# 参考口径：层优先级 与 全量中位数。
BASIS_PRIORITY = "layer_priority"
BASIS_MEDIAN = "consensus_median"
BASIS_NONE = "no_reference"

# 字段清单（CSV 表头与 JSON 键保持一致，便于逐行核对）。
MATRIX_FIELDS: tuple[str, ...] = (
    "metric_key", "metric_label", "layer", "layer_label", "record_count",
    "units", "value_display", "base_low", "base_high", "distance_to_reference",
    "rel_error", "consistent", "within_layer_conflict", "conflict_pair",
    "missing", "locations",
)
ISSUE_FIELDS: tuple[str, ...] = (
    "issue_id", "metric_key", "metric_label", "code", "severity", "layer",
    "location", "value_raw", "reference_display", "rel_error", "repairable",
    "resolved", "detail", "action", "evidence",
)
REPAIR_FIELDS: tuple[str, ...] = (
    "repair_id", "issue_id", "record_id", "metric_key", "layer", "location",
    "field_name", "old_display", "suggested_display", "suggested_unit",
    "round_no", "applied", "residual_after", "reason",
)
RECORD_FIELDS: tuple[str, ...] = (
    "record_id", "metric_key", "metric_label", "layer", "location", "section",
    "value_raw", "unit_raw", "kind", "value", "low", "high", "decimals",
    "unit", "dimension", "factor", "base_low", "base_high", "parse_codes",
)

MD_MATRIX_BEGIN = "<!-- MATRIX:BEGIN -->"
MD_MATRIX_END = "<!-- MATRIX:END -->"
MD_ISSUES_BEGIN = "<!-- ISSUES:BEGIN -->"
MD_ISSUES_END = "<!-- ISSUES:END -->"
MD_REPAIRS_BEGIN = "<!-- REPAIRS:BEGIN -->"
MD_REPAIRS_END = "<!-- REPAIRS:END -->"

# ---------------------------------------------------------------------------
# 编译期正则
# ---------------------------------------------------------------------------

WHITESPACE_RE = re.compile(r"\s+")
# 数值本体：可带符号、整数/小数、科学计数。千分位在进入此正则前已剥离。
NUMBER_BODY_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
THOUSAND_SEP_RE = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
INTERVAL_SEP_RE = re.compile(r"\s*(?:[-–—~～至到]|\.\.)\s*")
PERCENT_MARKERS = ("%", "％")
PERMILLE_MARKERS = ("‰", "‱")
PLUS_MINUS_MARKERS = ("±", "+/-", "+-")
CURRENCY_MARKERS = ("￥", "$", "¥", "€", "£", "元")
UNIT_SPLIT_RE = re.compile(r"[\s_·]+")
CJK_CHAR_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
DIGIT_GROUP_RE = re.compile(r"\d+(?:\.\d+)?")
LOCATION_FIGURE_RE = re.compile(
    r"(?:fig(?:ure)?\.?\s*|图\s*)([0-9]{1,3})([a-z]?)", re.IGNORECASE)
LOCATION_TABLE_RE = re.compile(
    r"(?:tab(?:le)?\.?\s*|表\s*)([0-9]{1,3})([a-z]?)", re.IGNORECASE)
LOCATION_SECTION_RE = re.compile(r"\b([a-z][a-z0-9_]{2,30})\b", re.IGNORECASE)
METRIC_PUNCT_RE = re.compile(r"[\s，,。；;：:、（）()\[\]{}“”\"'’‘·—\-–…]+")

# 单位别名表：别名 → (量纲, 相对基准单位的倍率)。
# 基准单位：ratio=1（比例）、count=1（个）、s=1（秒）、m=1（米）、g=1（克）。
# 注意：别名必须全局唯一，构建时会检查（"m" 只能属于长度，"t" 只能属于质量），
# 否则 ``meter`` 与 ``million`` 会互相冒充，导致跨量纲被误判为可比。
UNIT_ALIAS_GROUPS: tuple[tuple[str, float, tuple[str, ...]], ...] = (
    ("ratio", 1.0, ("ratio", "proportion", "fraction", "比例", "小数", "无量纲")),
    ("ratio", 0.01, ("percent", "pct", "%", "％", "百分比", "百分之")),
    ("ratio", 0.001, ("permille", "‰", "千分比", "千分之")),
    ("ratio", 0.0001, ("bp", "basis_point", "基点")),
    ("ratio", 0.000001, ("ppm", "百万分率")),
    ("count", 1.0, ("count", "counts", "n", "个", "例", "条", "人", "次", "张", "份")),
    ("count", 1000.0, ("thousand", "k", "千")),
    ("count", 10000.0, ("wan", "万")),
    ("count", 1000000.0, ("million", "百万")),
    ("time", 1.0, ("s", "sec", "second", "seconds", "秒")),
    ("time", 0.001, ("ms", "msec", "millisecond", "毫秒")),
    ("time", 60.0, ("min", "minute", "minutes", "分钟")),
    ("time", 3600.0, ("h", "hr", "hour", "hours", "小时")),
    ("time", 86400.0, ("d", "day", "days", "天")),
    ("length", 1.0, ("m", "meter", "metre", "米")),
    ("length", 0.001, ("mm", "millimeter", "毫米")),
    ("length", 0.01, ("cm", "centimeter", "厘米")),
    ("length", 1000.0, ("km", "kilometer", "千米", "公里")),
    ("length", 0.000001, ("um", "μm", "micrometer", "微米")),
    ("mass", 1.0, ("g", "gram", "克")),
    ("mass", 0.001, ("mg", "milligram", "毫克")),
    ("mass", 1000.0, ("kg", "kilogram", "千克", "公斤")),
    ("mass", 0.000001, ("ug", "μg", "microgram", "微克")),
    ("mass", 1000000.0, ("t", "ton", "tonne", "吨")),
)

UNIT_TABLE: dict[str, tuple[str, float]] = {}
UNIT_CANONICAL: dict[str, str] = {}
for _dimension, _factor, _aliases in UNIT_ALIAS_GROUPS:
    _primary = _aliases[0]
    for _alias in _aliases:
        _key = _alias.strip().lower()
        if _key in UNIT_TABLE:
            raise RuntimeError(f"单位别名重复登记：{_key!r}")
        UNIT_TABLE[_key] = (_dimension, float(_factor))
        UNIT_CANONICAL[_key] = _primary

UNSPECIFIED_UNIT = "unspecified"
UNSPECIFIED_DIMENSION = "unspecified"


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序内部不变量被破坏"
# ---------------------------------------------------------------------------


class ConsistencySchemaError(ValueError):
    """输入结构不合规（缺 records、条目不是对象、记录键重复）。"""


class RecordFieldError(ValueError):
    """单条数值记录字段类型错误（层不是字符串、数值是对象等）。"""


class PolicyError(ValueError):
    """策略参数不合法（阈值顺序颠倒、参考优先级缺层、轮次为负）。"""


class ValueNormalizationError(RuntimeError):
    """数值归一化的内部不变量被破坏（归一结果不是有限数）。"""


class RepairLoopError(RuntimeError):
    """修复复检不收敛（连续两轮问题数没有下降且仍未清零）。"""


class ReportBuildError(RuntimeError):
    """报告装配失败（指标数、记录数、矩阵行数、残余计数不自洽）。"""


class RenderError(RuntimeError):
    """产物渲染失败（机器可复读段落缺失）。"""


# ---------------------------------------------------------------------------
# 2. 通用工具：类型收敛、文本归一、哈希、统计量、格式化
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
    return WHITESPACE_RE.sub(" ", _as_str(text)).strip()


def fold_width(text: Any) -> str:
    """全角转半角（NFKC），用于解析与比对，不改动输出正文。"""
    return unicodedata.normalize("NFKC", _as_str(text))


def sha256_text(text: Any) -> str:
    return io.sha256_bytes(_as_str(text).encode(io.ENCODING))


def sha256_obj(obj: Any) -> str:
    return io.sha256_bytes(io.dumps_json(obj, pretty=False).encode(io.ENCODING))


def unique_preserving_order(items: Iterable[str]) -> list[str]:
    """去重并保留首次出现顺序（指标键、问题代码、层名都按此渲染）。"""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        text = _as_str(item)
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def is_finite_number(value: Any) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    return False


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def mean_or_zero(values: Sequence[float]) -> float:
    items = [float(item) for item in values if math.isfinite(float(item))]
    if not items:
        return 0.0
    return round(sum(items) / len(items), 6)


def median_of(values: Sequence[float]) -> float | None:
    """中位数：偶数个取中间两数均值；空序列返回 None（不返回 0 冒充）。"""
    items = sorted(float(item) for item in values
                   if math.isfinite(float(item)))
    if not items:
        return None
    count = len(items)
    middle = count // 2
    if count % 2 == 1:
        return round(items[middle], 9)
    return round((items[middle - 1] + items[middle]) / 2.0, 9)


def max_or_none(values: Sequence[float]) -> float | None:
    items = [float(item) for item in values if math.isfinite(float(item))]
    return round(max(items), 9) if items else None


def min_or_none(values: Sequence[float]) -> float | None:
    items = [float(item) for item in values if math.isfinite(float(item))]
    return round(min(items), 9) if items else None


def significant_digits(value: float) -> int:
    """有效数字位数（用于报告中说明建议值的精度来源）。"""
    if not math.isfinite(float(value)) or float(value) == 0.0:
        return 1
    text = f"{abs(float(value)):.12g}"
    digits = [ch for ch in text if ch.isdigit()]
    return max(1, len(digits))


def round_half_up(value: float, decimals: int) -> float:
    """按十进制四舍五入（不用二进制浮点 round，避免 2.675→2.67 这类偏差）。"""
    if not math.isfinite(float(value)):
        raise ValueNormalizationError(f"无法四舍五入非有限数：{value!r}")
    places = max(0, min(12, int(decimals)))
    quantum = Decimal(1).scaleb(-places)
    try:
        rounded = Decimal(repr(float(value))).quantize(
            quantum, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueNormalizationError(
            f"十进制量化失败：{value!r}（{exc}）") from exc
    return float(rounded)


def format_number(value: float | None, decimals: int = 6) -> str:
    """定长小数输出；None 输出空串（CSV/报告中表示无值，不用 0 顶替）。"""
    if value is None:
        return ""
    places = max(0, min(9, int(decimals)))
    return f"{round_half_up(float(value), places):.{places}f}"


def rounding_slack(decimals: int, factor: float = 1.0) -> float:
    """打印精度余量：保留 d 位小数的数，真值可能偏离至多半个末位。

    ``factor`` 是单位换算倍率：``91.2%`` 的末位是 0.1 个百分点 = 0.001 比例，
    因此余量必须先按小数位再乘倍率，否则百分比记录的容差会被放大 100 倍。
    """
    places = max(0, min(12, int(decimals)))
    return 0.5 * (10.0 ** (-places)) * abs(float(factor))


def short_hash(text: Any, length: int = 12) -> str:
    return sha256_text(text)[: max(1, int(length))]


def quantile_nearest_rank(values: Sequence[float],
                          fraction: float) -> float | None:
    """最近秩分位数（报告里给相对误差的分位数，用于复核集中程度）。"""
    items = sorted(float(item) for item in values
                   if math.isfinite(float(item)))
    if not items:
        return None
    rank = int(math.ceil(clamp(fraction, 0.0, 1.0) * len(items)))
    index = max(1, min(len(items), rank)) - 1
    return round(items[index], 9)


def _relative_to_root(path: _Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def _json_safe(value: Any) -> Any:
    """把浮点 NaN/Inf 折成 None：产物必须能被 JSON 解析器读回。"""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


# ---------------------------------------------------------------------------
# 3. 数值解析：千分位、科学计数、百分比、区间、不确定度
# ---------------------------------------------------------------------------


def strip_thousands(text: str) -> tuple[str, bool]:
    """剥离千分位逗号，返回 (新串, 是否命中)。

    只剥离"逗号后恰好三位数字且再往后不是数字"的位置，
    因此 ``1,234`` / ``1,234,567`` 会被处理，``1,23`` 保持原样（留给解析失败）。
    """
    cleaned = THOUSAND_SEP_RE.sub("", text)
    return cleaned, cleaned != text


def detect_scale_marker(text: str) -> tuple[str, str]:
    """识别数值自带的刻度标记，返回 (单位名, 去掉标记后的串)。

    百分号/千分号是数值的一部分（``91.2%`` 就是 0.912 的比例），
    因此它的优先级高于字段声明的 unit；冲突由调用方记录。
    """
    body = text
    for marker in PERCENT_MARKERS:
        if marker in body:
            return "percent", body.replace(marker, "")
    for marker in PERMILLE_MARKERS:
        if marker in body:
            return "permille", body.replace(marker, "")
    return "", body


def token_decimals(token: str) -> int:
    """打印小数位：科学计数按指数折算成普通小数后的位数。

    ``1.234e3`` → 0 位（=1234）；``1.2e-3`` → 4 位（=0.0012）；
    ``91.20`` → 2 位（保留末尾 0，说明作者按两位报数）。
    """
    body = token.strip().lower()
    mantissa, separator, exponent = body.partition("e")
    fraction = 0
    if "." in mantissa:
        fraction = len(mantissa.split(".", 1)[1])
    if separator:
        try:
            power = int(exponent)
        except ValueError:
            power = 0
        if power >= 0:
            fraction = max(0, fraction - power)
        else:
            fraction = fraction + abs(power)
    return max(0, min(12, fraction))


def parse_numeric_token(token: str) -> dict[str, Any]:
    """解析不带单位的数值 token，返回数值、小数位与解析标记。"""
    text = normalize_space(token)
    if not text:
        return {"ok": False, "value": None, "decimals": 0,
                "codes": ["value_missing"], "thousands": False,
                "scientific": False, "token": ""}
    body, had_thousands = strip_thousands(text)
    body = body.replace(" ", "")
    if not NUMBER_BODY_RE.match(body):
        return {"ok": False, "value": None, "decimals": 0,
                "codes": ["value_unparsable"], "thousands": had_thousands,
                "scientific": False, "token": text}
    try:
        value = float(body)
    except ValueError:
        return {"ok": False, "value": None, "decimals": 0,
                "codes": ["value_unparsable"], "thousands": had_thousands,
                "scientific": False, "token": text}
    if not math.isfinite(value):
        return {"ok": False, "value": None, "decimals": 0,
                "codes": ["value_unparsable"], "thousands": had_thousands,
                "scientific": "e" in body.lower(), "token": text}
    scientific = "e" in body.lower()
    return {"ok": True, "value": value,
            "decimals": token_decimals(body), "codes": [],
            "thousands": had_thousands, "scientific": scientific,
            "token": body}


def split_interval(text: str) -> tuple[str, str] | None:
    """把 ``88.1-90.4`` 切成两个端点；不是区间返回 None。

    规则：分隔符两侧都必须能独立解析成数值，否则不当作区间
    （避免把负号 ``-5`` 误判为区间分隔）。
    """
    for match in INTERVAL_SEP_RE.finditer(text):
        left = text[:match.start()].strip()
        right = text[match.end():].strip()
        if not left or not right:
            continue
        left_ok = parse_numeric_token(left)["ok"]
        right_ok = parse_numeric_token(right)["ok"]
        if left_ok and right_ok:
            return left, right
    return None


def unit_info(raw: Any) -> dict[str, Any]:
    """单位归一：返回规范单位名、量纲与到基准的倍率。

    未知单位不报错，而是折成 ``unit:<归一化写法>`` 的自定义量纲，
    只与完全相同的写法可比；这样"两个不同的陌生单位"不会被当成一致。
    """
    text = normalize_space(fold_width(raw)).lower()
    text = UNIT_SPLIT_RE.sub("", text)
    if not text:
        return {"unit": UNSPECIFIED_UNIT, "dimension": UNSPECIFIED_DIMENSION,
                "factor": 1.0, "known": False, "raw": normalize_space(raw)}
    if text in UNIT_TABLE:
        dimension, factor = UNIT_TABLE[text]
        return {"unit": UNIT_CANONICAL[text], "dimension": dimension,
                "factor": float(factor), "known": True,
                "raw": normalize_space(raw)}
    custom = f"unit:{text}"
    return {"unit": custom, "dimension": f"custom:{text}", "factor": 1.0,
            "known": False, "raw": normalize_space(raw)}


def convert_value(value: float, from_unit: str, to_unit: str) -> float | None:
    """同量纲换算；跨量纲返回 None（不可比，绝不硬凑）。"""
    if not math.isfinite(float(value)):
        return None
    source = unit_info(from_unit)
    target = unit_info(to_unit)
    if source["dimension"] != target["dimension"]:
        return None
    factor = float(source["factor"]) / float(target["factor"])
    converted = float(value) * factor
    if not math.isfinite(converted):
        return None
    # 十二位小数的舍入只消掉二进制表示噪声（820ms → 0.8200000000000001），
    # 不改变真实的有效数字，也不掩盖任何超过判定容差的差异。
    return round(converted, 12)


def units_compatible(left: str, right: str) -> bool:
    return unit_info(left)["dimension"] == unit_info(right)["dimension"]


def parse_value(raw: Any, declared_unit: Any = "") -> "ValueReading":
    """把一条记录的原始数值 + 声明单位解析成 ValueReading。

    处理顺序：刻度标记（% / ‰）→ 区间 → 正负号修饰 → 千分位 → 数值本体。
    声明单位与刻度标记冲突时，记 ``unit_marker_conflict`` 并以标记为准：
    因为 ``91.2%`` 的 "%" 是打印出来的，语义比字段元数据更硬。
    """
    declared = unit_info(declared_unit)
    codes: list[str] = []
    notes: list[str] = []
    raw_text = normalize_space(fold_width(raw))
    if raw is None or raw_text == "":
        return ValueReading(
            kind=KIND_MISSING, value=None, low=None, high=None, decimals=0,
            unit=declared["unit"], dimension=declared["dimension"],
            factor=float(declared["factor"]), codes=["value_missing"],
            notes=["该记录未给出数值"], raw="")
    text = raw_text
    for marker in CURRENCY_MARKERS:
        if marker in text:
            text = text.replace(marker, "")
            notes.append(f"已去除货币符号 {marker}")
    for marker in PLUS_MINUS_MARKERS:
        if marker in text:
            head, _, tail = text.partition(marker)
            if head.strip():
                # 不确定度只描述离散程度，中心值才是要核对的数字：
                # 取 "±" 之前的部分，"±" 之后的不确定度不参与四层比对。
                text = head.strip()
            else:
                text = text.replace(marker, "")
            notes.append(f"已去除不确定度标记 {marker}"
                         + (f"，忽略其后的 {tail.strip()!r}" if tail.strip()
                            else ""))
            codes.append("uncertainty_marker")
    scale_unit, text = detect_scale_marker(text)
    text = normalize_space(text)
    if scale_unit:
        if declared["known"] and declared["unit"] != UNSPECIFIED_UNIT \
                and declared["dimension"] == "ratio" \
                and declared["unit"] != scale_unit:
            codes.append("unit_marker_conflict")
            notes.append(
                f"数值自带 {scale_unit} 标记，与声明单位 {declared['unit']} 冲突，"
                "按标记解析")
        effective = unit_info(scale_unit)
    else:
        effective = declared
    pair = split_interval(text)
    if pair is not None:
        low_token, high_token = pair
        low_info = parse_numeric_token(low_token)
        high_info = parse_numeric_token(high_token)
        if not (low_info["ok"] and high_info["ok"]):
            return ValueReading(
                kind=KIND_UNPARSABLE, value=None, low=None, high=None,
                decimals=0, unit=effective["unit"],
                dimension=effective["dimension"],
                factor=float(effective["factor"]),
                codes=unique_preserving_order(
                    codes + low_info["codes"] + high_info["codes"]),
                notes=notes + [f"区间端点解析失败：{low_token!r}/{high_token!r}"],
                raw=raw_text)
        low = float(low_info["value"])
        high = float(high_info["value"])
        decimals = max(int(low_info["decimals"]), int(high_info["decimals"]))
        if high < low:
            low, high = high, low
            notes.append("区间端点顺序颠倒，已按数值大小重排")
        return ValueReading(
            kind=KIND_INTERVAL, value=None, low=low, high=high,
            decimals=decimals, unit=effective["unit"],
            dimension=effective["dimension"],
            factor=float(effective["factor"]),
            codes=unique_preserving_order(codes),
            notes=notes, raw=raw_text)
    parsed = parse_numeric_token(text)
    if not parsed["ok"]:
        return ValueReading(
            kind=KIND_UNPARSABLE, value=None, low=None, high=None, decimals=0,
            unit=effective["unit"], dimension=effective["dimension"],
            factor=float(effective["factor"]),
            codes=unique_preserving_order(codes + parsed["codes"]),
            notes=notes + [f"无法解析为数值：{raw_text!r}"], raw=raw_text)
    if parsed["thousands"]:
        notes.append("已剥离千分位逗号")
    if parsed["scientific"]:
        notes.append("已按科学计数换算")
    value = float(parsed["value"])
    if not math.isfinite(value):
        raise ValueNormalizationError(f"解析出非有限数：{raw_text!r}")
    return ValueReading(
        kind=KIND_SCALAR, value=value, low=value, high=value,
        decimals=int(parsed["decimals"]), unit=effective["unit"],
        dimension=effective["dimension"],
        factor=float(effective["factor"]),
        codes=unique_preserving_order(codes), notes=notes, raw=raw_text)


def parse_value_dict(raw: Any, declared_unit: Any = "") -> dict[str, Any]:
    """解析结果的字典视图（验收复算与自测都用它，避免构造对象）。"""
    return parse_value(raw, declared_unit).to_dict()


# ---------------------------------------------------------------------------
# 4. 区间与相对误差内核
# ---------------------------------------------------------------------------


def interval_distance(a_low: float, a_high: float,
                      b_low: float, b_high: float) -> float:
    """两个闭区间的距离：重叠为 0，分离时为间隙长度。"""
    left_low, left_high = (a_low, a_high) if a_low <= a_high else (a_high, a_low)
    right_low, right_high = (b_low, b_high) if b_low <= b_high else (b_high, b_low)
    if left_high < right_low:
        return float(right_low - left_high)
    if right_high < left_low:
        return float(left_low - right_high)
    return 0.0


def interval_overlaps(a_low: float, a_high: float,
                      b_low: float, b_high: float) -> bool:
    return interval_distance(a_low, a_high, b_low, b_high) == 0.0


def relative_error(value: float, reference: float,
                   floor: float = 1e-9) -> float:
    """相对误差 = |值-参考| / max(|参考|, floor)。

    参考为 0 时退化为"绝对误差 > floor 即记为 1.0"的保守口径，
    避免除零与"无穷大"写进 JSON。
    """
    if not math.isfinite(float(value)) or not math.isfinite(float(reference)):
        return 1.0
    denominator = max(abs(float(reference)), abs(float(floor)))
    gap = abs(float(value) - float(reference))
    if denominator <= 0.0:
        return 1.0 if gap > 0.0 else 0.0
    return round(gap / denominator, 9)


def interval_relative_error(value_low: float, value_high: float,
                            reference_low: float, reference_high: float,
                            reference_mid: float,
                            floor: float = 1e-9) -> float:
    """区间相对于参考区间的相对误差：距离 / max(|参考中点|, floor)。"""
    distance = interval_distance(value_low, value_high,
                                reference_low, reference_high)
    if not math.isfinite(distance):
        raise ValueNormalizationError(f"区间距离非有限：{distance!r}")
    denominator = max(abs(float(reference_mid)), abs(float(floor)))
    if denominator <= 0.0:
        return 0.0 if distance == 0.0 else 1.0
    return round(distance / denominator, 9)


def tolerance_for(reference: float, policy: "Policy",
                  record_decimals: int = 6,
                  reference_decimals: int = 6,
                  record_factor: float = 1.0,
                  reference_factor: float = 1.0) -> float:
    """判定容差 = 相对/绝对容差与两侧打印余量之和。

    这里的余量不是"放水"：两个都按 d 位小数打印的数，若真值相同，
    打印值最多相差 0.5×10^-d + 0.5×10^-d（再乘各自单位倍率）。
    小数位越少余量越大，因此 ``91`` 与 ``91.2`` 判一致（都可能是 91.2 的
    不同精度写法），而 ``91.2`` 与 ``91.4`` 不会被放过。
    """
    scale = max(abs(float(reference)), 0.0)
    base = max(float(policy.tol_abs), float(policy.tol_rel) * scale)
    slack = (rounding_slack(record_decimals, record_factor)
             + rounding_slack(reference_decimals, reference_factor))
    return float(base + slack)


def pair_tolerance(mid_left: float, mid_right: float,
                   decimals_left: int, decimals_right: int,
                   factor_left: float, factor_right: float,
                   policy: "Policy") -> float:
    """同一单元格内两条记录互相比较时的容差（没有"参考层"可用）。"""
    scale = max(abs(float(mid_left)), abs(float(mid_right)))
    base = max(float(policy.tol_abs), float(policy.tol_rel) * scale)
    return float(base + rounding_slack(decimals_left, factor_left)
                 + rounding_slack(decimals_right, factor_right))


def severity_for(consistent: bool, rel_error: float,
                 incompatible: bool, policy: "Policy") -> str:
    """严重级：一致为 info；不一致按相对误差分档；跨量纲直接 critical。"""
    if incompatible:
        return SEVERITY_CRITICAL
    if consistent:
        return SEVERITY_INFO
    value = abs(float(rel_error))
    if value <= float(policy.major_rel):
        return SEVERITY_MINOR
    if value <= float(policy.critical_rel):
        return SEVERITY_MAJOR
    return SEVERITY_CRITICAL


def severity_rank(severity: str) -> int:
    return SEVERITY_ORDER.get(severity, 9)


# ---------------------------------------------------------------------------
# 5. 指标键归一、记录去重、位置引用抽取
# ---------------------------------------------------------------------------


def _as_string_map(raw: Any) -> dict[str, str]:
    """把 {{别名: 正名}} 或 [[别名, 正名], ...] 统一成字典。"""
    if isinstance(raw, Mapping):
        return {normalize_space(fold_width(key)).lower(): _as_str(value)
                for key, value in raw.items() if normalize_space(key)}
    result: dict[str, str] = {}
    for item in _as_sequence(raw):
        pair = _as_sequence(item)
        if len(pair) != 2:
            continue
        alias = normalize_space(fold_width(pair[0])).lower()
        canonical = _as_str(pair[1])
        if alias and canonical:
            result[alias] = canonical
    return result


def normalize_metric_key(name: Any,
                         aliases: Mapping[str, str] | None = None) -> str:
    """指标名归一：全角折半角、小写、去空白与标点；再按别名表合并同义名。

    别名表来自输入（数据驱动），不在代码里写死任何学科指标名，
    避免把"作者自定义的同义指标"强行拆成两个指标。
    """
    folded = fold_width(name).strip().lower()
    folded = METRIC_PUNCT_RE.sub("", folded)
    if not folded:
        return ""
    table = {METRIC_PUNCT_RE.sub("", fold_width(key).strip().lower()): value
             for key, value in _as_string_map(aliases).items()}
    if folded in table:
        merged = table[folded]
        return METRIC_PUNCT_RE.sub("", fold_width(merged).strip().lower())
    return folded


def normalize_layer(raw: Any) -> str:
    """层名归一：接受中英文别名；未知层返回空串（由调用方记为未知层）。"""
    text = normalize_space(fold_width(raw)).lower()
    return LAYER_ALIASES.get(text, "")


def detect_duplicate_records(records: Sequence["NumericRecord"]) -> list[str]:
    """同一 (指标, 层, 位置, 数值写法) 出现多次 → 记录重复。"""
    seen: set[tuple[str, str, str, str]] = set()
    duplicates: list[str] = []
    for record in records:
        key = (record.metric_key, record.layer, record.location,
               normalize_space(record.value_raw))
        if key in seen:
            duplicates.append(record.record_id)
            continue
        seen.add(key)
    return duplicates


def extract_location_refs(location: str) -> dict[str, list[str]]:
    """从位置文本里抽出图号/表号/章节 id，供上游对照使用。"""
    text = normalize_space(location)
    figures = [f"Fig{number}{suffix}".lower()
               for number, suffix in LOCATION_FIGURE_RE.findall(text)]
    tables = [f"Tab{number}{suffix}".lower()
              for number, suffix in LOCATION_TABLE_RE.findall(text)]
    sections = [item.lower() for item in LOCATION_SECTION_RE.findall(text)
                if not item.lower().startswith(("fig", "tab"))]
    return {
        "figures": unique_preserving_order(figures),
        "tables": unique_preserving_order(tables),
        "sections": unique_preserving_order(sections),
    }


# ---------------------------------------------------------------------------
# 6. 数据模型：解析读数、数值记录、策略、层单元格、指标比对、问题、补丁、
#    修复轮次、整包报告。每个类都有 to_dict()/from_dict() 并做 JSON 往返自测。
# ---------------------------------------------------------------------------


def _round12(value: float | None) -> float | None:
    if value is None:
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return round(number, 12)


def _opt_float(value: Any) -> float | None:
    """把 JSON 里的可空数值读回 float；None/空串保持 None（不折成 0）。"""
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None
    return None


@dataclass
class ValueReading:
    """一条数值写法的解析结果：形态、端点、小数位、单位与倍率。"""

    kind: str
    value: float | None
    low: float | None
    high: float | None
    decimals: int
    unit: str
    dimension: str
    factor: float
    codes: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    raw: str = ""

    def usable(self) -> bool:
        """能否参与数值比对：只有标量与区间两种形态可参与。"""
        return (self.kind in (KIND_SCALAR, KIND_INTERVAL)
                and self.low is not None and self.high is not None)

    def base_low(self) -> float | None:
        if self.low is None:
            return None
        return _round12(float(self.low) * float(self.factor))

    def base_high(self) -> float | None:
        if self.high is None:
            return None
        return _round12(float(self.high) * float(self.factor))

    def base_mid(self) -> float | None:
        low = self.base_low()
        high = self.base_high()
        if low is None or high is None:
            return None
        return _round12((low + high) / 2.0)

    def display(self) -> str:
        """按原小数位重排的展示串（区间用连字符连接）。"""
        if self.kind == KIND_SCALAR and self.value is not None:
            return format_number(self.value, self.decimals)
        if self.kind == KIND_INTERVAL and self.low is not None \
                and self.high is not None:
            return (f"{format_number(self.low, self.decimals)}-"
                    f"{format_number(self.high, self.decimals)}")
        return self.raw

    def is_incompatible_with(self, dimension: str) -> bool:
        return self.dimension != dimension

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "value": _round12(self.value),
            "low": _round12(self.low),
            "high": _round12(self.high),
            "decimals": int(self.decimals),
            "unit": self.unit,
            "dimension": self.dimension,
            "factor": _round12(self.factor),
            "codes": list(self.codes),
            "notes": list(self.notes),
            "raw": self.raw,
            "usable": bool(self.usable()),
            "display": self.display(),
            "base_low": self.base_low(),
            "base_high": self.base_high(),
            "base_mid": self.base_mid(),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any] | None) -> "ValueReading":
        data = _as_mapping(payload)
        kind = _as_str(data.get("kind")) or KIND_MISSING
        if kind not in READING_KINDS:
            raise RecordFieldError(f"未知数值形态：{kind!r}")
        factor = _as_float(data.get("factor"), 1.0)
        return cls(
            kind=kind,
            value=_opt_float(data.get("value")),
            low=_opt_float(data.get("low")),
            high=_opt_float(data.get("high")),
            decimals=_as_int(data.get("decimals"), 0),
            unit=_as_str(data.get("unit")) or UNSPECIFIED_UNIT,
            dimension=_as_str(data.get("dimension")) or UNSPECIFIED_DIMENSION,
            factor=factor if factor > 0 else 1.0,
            codes=[_as_str(item) for item in _as_sequence(data.get("codes"))],
            notes=[_as_str(item) for item in _as_sequence(data.get("notes"))],
            raw=_as_str(data.get("raw")),
        )


@dataclass
class NumericRecord:
    """一条数值记录：指标 + 层 + 原始写法 + 位置 + 解析结果。"""

    record_id: str
    metric_key: str
    metric_label: str
    layer: str
    layer_raw: str
    value_raw: str
    unit_raw: str
    location: str
    section: str
    context: str
    index: int
    reading: ValueReading
    duplicate: bool = False

    def base_low(self) -> float | None:
        return self.reading.base_low()

    def base_high(self) -> float | None:
        return self.reading.base_high()

    def base_mid(self) -> float | None:
        return self.reading.base_mid()

    def layer_label(self) -> str:
        return LAYER_LABELS.get(self.layer, self.layer or "未知层")

    def signature(self) -> str:
        """记录签名：指标|层|位置|原值，用于重复检测与指纹。"""
        return "|".join((self.metric_key, self.layer, self.location,
                         normalize_space(self.value_raw)))

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "metric_key": self.metric_key,
            "metric_label": self.metric_label,
            "layer": self.layer,
            "layer_label": self.layer_label(),
            "layer_raw": self.layer_raw,
            "value_raw": self.value_raw,
            "unit_raw": self.unit_raw,
            "location": self.location,
            "section": self.section,
            "context": self.context,
            "index": int(self.index),
            "duplicate": bool(self.duplicate),
            "reading": self.reading.to_dict(),
            "base_low": self.base_low(),
            "base_high": self.base_high(),
            "base_mid": self.base_mid(),
            "signature": self.signature(),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "NumericRecord":
        data = _as_mapping(payload)
        return cls(
            record_id=_as_str(data.get("record_id")),
            metric_key=_as_str(data.get("metric_key")),
            metric_label=_as_str(data.get("metric_label")),
            layer=_as_str(data.get("layer")),
            layer_raw=_as_str(data.get("layer_raw")),
            value_raw=_as_str(data.get("value_raw")),
            unit_raw=_as_str(data.get("unit_raw")),
            location=_as_str(data.get("location")),
            section=_as_str(data.get("section")),
            context=_as_str(data.get("context")),
            index=_as_int(data.get("index"), 0),
            reading=ValueReading.from_dict(data.get("reading")),
            duplicate=bool(data.get("duplicate")),
        )


@dataclass
class Policy:
    """比对策略：方法学参数，可被输入覆盖；不得出现自相矛盾的阈值。"""

    tol_abs: float = 1.0e-9
    tol_rel: float = 0.001
    major_rel: float = 0.01
    critical_rel: float = 0.05
    rel_floor: float = 1.0e-9
    reference_mode: str = REFERENCE_MODE_PRIORITY
    priority: tuple[str, ...] = DEFAULT_REFERENCE_PRIORITY
    require_four_layers: bool = True
    max_repair_rounds: int = 6
    max_residual_inconsistency: int = 0
    max_unverifiable: int = 0
    max_residual_critical: int = 0
    max_residual_major: int = 0
    max_info_issues: int = 24
    max_issue_total: int = 80
    min_metrics: int = 1
    min_records: int = 4
    min_metric_consistent_rate: float = 1.0
    min_patch_coverage: float = 1.0

    def validate(self) -> None:
        if not math.isfinite(float(self.tol_abs)) or self.tol_abs < 0:
            raise PolicyError("tol_abs 必须是 >= 0 的有限数")
        for name, value in (("tol_rel", self.tol_rel),
                            ("major_rel", self.major_rel),
                            ("critical_rel", self.critical_rel)):
            if not math.isfinite(float(value)) or float(value) <= 0:
                raise PolicyError(f"{name} 必须是正的有限数")
        if not (self.tol_rel < self.major_rel < self.critical_rel):
            raise PolicyError(
                f"阈值必须严格递增：tol_rel={self.tol_rel} < "
                f"major_rel={self.major_rel} < critical_rel={self.critical_rel}")
        if self.critical_rel > 1.0:
            raise PolicyError("critical_rel 不应超过 1（100% 相对误差）")
        if not math.isfinite(float(self.rel_floor)) or self.rel_floor <= 0:
            raise PolicyError("rel_floor 必须是正的有限数")
        if self.reference_mode not in REFERENCE_MODES:
            raise PolicyError(
                f"reference_mode 只能是 {list(REFERENCE_MODES)}，"
                f"收到 {self.reference_mode!r}")
        layers = tuple(self.priority)
        if len(layers) != len(LAYERS) or set(layers) != set(LAYERS):
            raise PolicyError(
                f"参考层优先级必须恰好包含四层各一次，收到 {list(layers)}")
        if not isinstance(self.require_four_layers, bool):
            raise PolicyError("require_four_layers 必须是布尔值")
        if not 1 <= int(self.max_repair_rounds) <= 20:
            raise PolicyError("max_repair_rounds 必须落在 [1, 20]")
        for name, value in (("max_residual_inconsistency",
                             self.max_residual_inconsistency),
                            ("max_unverifiable", self.max_unverifiable),
                            ("max_residual_critical", self.max_residual_critical),
                            ("max_residual_major", self.max_residual_major),
                            ("max_info_issues", self.max_info_issues),
                            ("max_issue_total", self.max_issue_total),
                            ("min_metrics", self.min_metrics),
                            ("min_records", self.min_records)):
            if int(value) < 0:
                raise PolicyError(f"{name} 不得为负")
        for name, value in (("min_metric_consistent_rate",
                             self.min_metric_consistent_rate),
                            ("min_patch_coverage", self.min_patch_coverage)):
            if not 0.0 <= float(value) <= 1.0:
                raise PolicyError(f"{name} 必须落在 [0,1]")

    def priority_layers(self) -> tuple[str, ...]:
        return tuple(self.priority)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tol_abs": round(float(self.tol_abs), 12),
            "tol_rel": round(float(self.tol_rel), 9),
            "major_rel": round(float(self.major_rel), 9),
            "critical_rel": round(float(self.critical_rel), 9),
            "rel_floor": round(float(self.rel_floor), 12),
            "reference_mode": self.reference_mode,
            "priority": list(self.priority),
            "require_four_layers": bool(self.require_four_layers),
            "max_repair_rounds": int(self.max_repair_rounds),
            "max_residual_inconsistency": int(self.max_residual_inconsistency),
            "max_unverifiable": int(self.max_unverifiable),
            "max_residual_critical": int(self.max_residual_critical),
            "max_residual_major": int(self.max_residual_major),
            "max_info_issues": int(self.max_info_issues),
            "max_issue_total": int(self.max_issue_total),
            "min_metrics": int(self.min_metrics),
            "min_records": int(self.min_records),
            "min_metric_consistent_rate":
                round(float(self.min_metric_consistent_rate), 6),
            "min_patch_coverage": round(float(self.min_patch_coverage), 6),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any] | None) -> "Policy":
        data = _as_mapping(payload)
        defaults = cls()
        raw_priority = data.get("priority")
        if raw_priority is None:
            priority = tuple(defaults.priority)
        else:
            resolved: list[str] = []
            for item in _as_sequence(raw_priority):
                layer = normalize_layer(item)
                if not layer:
                    raise PolicyError(f"参考层优先级含未知层：{item!r}")
                resolved.append(layer)
            priority = tuple(resolved)
        mode = _as_str(data.get("reference_mode")) or defaults.reference_mode
        policy = cls(
            tol_abs=_as_float(data.get("tol_abs"), defaults.tol_abs),
            tol_rel=_as_float(data.get("tol_rel"), defaults.tol_rel),
            major_rel=_as_float(data.get("major_rel"), defaults.major_rel),
            critical_rel=_as_float(data.get("critical_rel"),
                                   defaults.critical_rel),
            rel_floor=_as_float(data.get("rel_floor"), defaults.rel_floor),
            reference_mode=mode,
            priority=priority,
            require_four_layers=bool(data.get("require_four_layers",
                                              defaults.require_four_layers)),
            max_repair_rounds=_as_int(data.get("max_repair_rounds"),
                                      defaults.max_repair_rounds),
            max_residual_inconsistency=_as_int(
                data.get("max_residual_inconsistency"),
                defaults.max_residual_inconsistency),
            max_unverifiable=_as_int(data.get("max_unverifiable"),
                                     defaults.max_unverifiable),
            max_residual_critical=_as_int(data.get("max_residual_critical"),
                                          defaults.max_residual_critical),
            max_residual_major=_as_int(data.get("max_residual_major"),
                                       defaults.max_residual_major),
            max_info_issues=_as_int(data.get("max_info_issues"),
                                    defaults.max_info_issues),
            max_issue_total=_as_int(data.get("max_issue_total"),
                                    defaults.max_issue_total),
            min_metrics=_as_int(data.get("min_metrics"), defaults.min_metrics),
            min_records=_as_int(data.get("min_records"), defaults.min_records),
            min_metric_consistent_rate=_as_float(
                data.get("min_metric_consistent_rate"),
                defaults.min_metric_consistent_rate),
            min_patch_coverage=_as_float(data.get("min_patch_coverage"),
                                         defaults.min_patch_coverage),
        )
        policy.validate()
        return policy


@dataclass
class LayerCell:
    """指标 × 层 的单元格：该层的全部数值、`层内冲突`判定与对参考的偏差。"""

    metric_key: str
    layer: str
    record_ids: list[str]
    usable_ids: list[str]
    units: list[str]
    dimensions: list[str]
    base_lows: list[float]
    base_highs: list[float]
    base_mids: list[float]
    decimals: list[int]
    factors: list[float]
    usable_count: int
    unparsable_count: int
    missing: bool
    conflict: bool
    conflict_distance: float
    conflict_pair: list[str]
    distance_to_reference: float | None
    rel_error: float | None
    consistent: bool
    value_display: str
    locations: list[str]

    def layer_label(self) -> str:
        return LAYER_LABELS.get(self.layer, self.layer)

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric_key": self.metric_key,
            "layer": self.layer,
            "layer_label": self.layer_label(),
            "record_ids": list(self.record_ids),
            "usable_ids": list(self.usable_ids),
            "units": list(self.units),
            "dimensions": list(self.dimensions),
            "base_lows": [_round12(item) for item in self.base_lows],
            "base_highs": [_round12(item) for item in self.base_highs],
            "base_mids": [_round12(item) for item in self.base_mids],
            "decimals": [int(item) for item in self.decimals],
            "factors": [_round12(item) for item in self.factors],
            "record_count": len(self.record_ids),
            "usable_count": int(self.usable_count),
            "unparsable_count": int(self.unparsable_count),
            "missing": bool(self.missing),
            "conflict": bool(self.conflict),
            "conflict_distance": _round12(self.conflict_distance),
            "conflict_pair": list(self.conflict_pair),
            "distance_to_reference": _round12(self.distance_to_reference),
            "rel_error": _round12(self.rel_error),
            "consistent": bool(self.consistent),
            "value_display": self.value_display,
            "locations": list(self.locations),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LayerCell":
        data = _as_mapping(payload)
        return cls(
            metric_key=_as_str(data.get("metric_key")),
            layer=_as_str(data.get("layer")),
            record_ids=[_as_str(item) for item in _as_sequence(
                data.get("record_ids"))],
            usable_ids=[_as_str(item) for item in _as_sequence(
                data.get("usable_ids"))],
            units=[_as_str(item) for item in _as_sequence(data.get("units"))],
            dimensions=[_as_str(item) for item in _as_sequence(
                data.get("dimensions"))],
            base_lows=[_as_float(item, 0.0) for item in _as_sequence(
                data.get("base_lows"))],
            base_highs=[_as_float(item, 0.0) for item in _as_sequence(
                data.get("base_highs"))],
            base_mids=[_as_float(item, 0.0) for item in _as_sequence(
                data.get("base_mids"))],
            decimals=[_as_int(item, 0) for item in _as_sequence(
                data.get("decimals"))],
            factors=[_as_float(item, 1.0) for item in _as_sequence(
                data.get("factors"))],
            usable_count=_as_int(data.get("usable_count"), 0),
            unparsable_count=_as_int(data.get("unparsable_count"), 0),
            missing=bool(data.get("missing")),
            conflict=bool(data.get("conflict")),
            conflict_distance=_as_float(data.get("conflict_distance"), 0.0),
            conflict_pair=[_as_str(item) for item in _as_sequence(
                data.get("conflict_pair"))],
            distance_to_reference=_opt_float(
                data.get("distance_to_reference")),
            rel_error=_opt_float(data.get("rel_error")),
            consistent=bool(data.get("consistent")),
            value_display=_as_str(data.get("value_display")),
            locations=[_as_str(item) for item in _as_sequence(
                data.get("locations"))],
        )


@dataclass
class MetricComparison:
    """一个指标的四方比对结果：参考值、四个单元格、逐记录判定与结论。"""

    metric_key: str
    metric_label: str
    cells: dict[str, LayerCell]
    reference: dict[str, Any]
    record_states: list[dict[str, Any]]
    issue_codes: list[str]
    consistent: bool
    complete: bool
    deviation_total: int
    conflict_total: int

    def cell(self, layer: str) -> LayerCell | None:
        return self.cells.get(layer)

    def reference_mid(self) -> float | None:
        return _opt_float(self.reference.get("mid"))

    def reference_display(self) -> str:
        return reference_display(self.reference)

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric_key": self.metric_key,
            "metric_label": self.metric_label,
            "cells": {layer: self.cells[layer].to_dict()
                      for layer in LAYERS if layer in self.cells},
            "reference": _json_safe(dict(self.reference)),
            "record_states": [_json_safe(dict(state))
                              for state in self.record_states],
            "issue_codes": list(self.issue_codes),
            "consistent": bool(self.consistent),
            "complete": bool(self.complete),
            "deviation_total": int(self.deviation_total),
            "conflict_total": int(self.conflict_total),
            "reference_display": self.reference_display(),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MetricComparison":
        data = _as_mapping(payload)
        raw_cells = _as_mapping(data.get("cells"))
        cells: dict[str, LayerCell] = {}
        for layer in LAYERS:
            if layer in raw_cells:
                cells[layer] = LayerCell.from_dict(raw_cells[layer])
        return cls(
            metric_key=_as_str(data.get("metric_key")),
            metric_label=_as_str(data.get("metric_label")),
            cells=cells,
            reference=_as_mapping(data.get("reference")),
            record_states=[_as_mapping(item) for item in _as_sequence(
                data.get("record_states"))],
            issue_codes=[_as_str(item) for item in _as_sequence(
                data.get("issue_codes"))],
            consistent=bool(data.get("consistent")),
            complete=bool(data.get("complete")),
            deviation_total=_as_int(data.get("deviation_total"), 0),
            conflict_total=_as_int(data.get("conflict_total"), 0),
        )


@dataclass
class ConsistencyIssue:
    """一条一致性问题：定位到指标/层/位置，附参考值、相对误差与动作。"""

    issue_id: str
    metric_key: str
    metric_label: str
    code: str
    severity: str
    layer: str
    location: str
    record_id: str
    value_raw: str
    reference_display: str
    rel_error: float | None
    repairable: bool
    resolved: bool
    residual: bool
    detail: str
    action: str
    evidence: str = ARTIFACT_ISSUES

    def layer_label(self) -> str:
        return LAYER_LABELS.get(self.layer, self.layer or "—")

    def sort_key(self) -> tuple[int, str, str, str]:
        return (severity_rank(self.severity), self.code, self.metric_key,
                self.issue_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "metric_key": self.metric_key,
            "metric_label": self.metric_label,
            "code": self.code,
            "severity": self.severity,
            "severity_label": SEVERITY_LABELS.get(self.severity, self.severity),
            "layer": self.layer,
            "layer_label": self.layer_label(),
            "location": self.location,
            "record_id": self.record_id,
            "value_raw": self.value_raw,
            "reference_display": self.reference_display,
            "rel_error": _round12(self.rel_error),
            "repairable": bool(self.repairable),
            "resolved": bool(self.resolved),
            "residual": bool(self.residual),
            "inconsistency": bool(self.code in INCONSISTENCY_CODES),
            "detail": self.detail,
            "action": self.action,
            "evidence": self.evidence,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConsistencyIssue":
        data = _as_mapping(payload)
        code = _as_str(data.get("code"))
        if code not in ISSUE_CODE_SET:
            raise ConsistencySchemaError(f"未知问题代码：{code!r}")
        severity = _as_str(data.get("severity"))
        return cls(
            issue_id=_as_str(data.get("issue_id")),
            metric_key=_as_str(data.get("metric_key")),
            metric_label=_as_str(data.get("metric_label")),
            code=code,
            severity=severity if severity in SEVERITY_SET else SEVERITY_INFO,
            layer=_as_str(data.get("layer")),
            location=_as_str(data.get("location")),
            record_id=_as_str(data.get("record_id")),
            value_raw=_as_str(data.get("value_raw")),
            reference_display=_as_str(data.get("reference_display")),
            rel_error=_opt_float(data.get("rel_error")),
            repairable=bool(data.get("repairable")),
            resolved=bool(data.get("resolved")),
            residual=bool(data.get("residual")),
            detail=_as_str(data.get("detail")),
            action=_as_str(data.get("action")),
            evidence=_as_str(data.get("evidence")) or ARTIFACT_ISSUES,
        )


@dataclass
class RepairPatch:
    """一条修复补丁：目标记录、原值、建议值/单位、应用轮次与复检结果。"""

    repair_id: str
    issue_id: str
    record_id: str
    metric_key: str
    layer: str
    location: str
    field_name: str
    old_display: str
    suggested_display: str
    suggested_unit: str
    round_no: int
    applied: bool
    residual_after: int
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "repair_id": self.repair_id,
            "issue_id": self.issue_id,
            "record_id": self.record_id,
            "metric_key": self.metric_key,
            "layer": self.layer,
            "layer_label": LAYER_LABELS.get(self.layer, self.layer),
            "location": self.location,
            "field_name": self.field_name,
            "old_display": self.old_display,
            "suggested_display": self.suggested_display,
            "suggested_unit": self.suggested_unit,
            "round_no": int(self.round_no),
            "applied": bool(self.applied),
            "residual_after": int(self.residual_after),
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RepairPatch":
        data = _as_mapping(payload)
        return cls(
            repair_id=_as_str(data.get("repair_id")),
            issue_id=_as_str(data.get("issue_id")),
            record_id=_as_str(data.get("record_id")),
            metric_key=_as_str(data.get("metric_key")),
            layer=_as_str(data.get("layer")),
            location=_as_str(data.get("location")),
            field_name=_as_str(data.get("field_name")),
            old_display=_as_str(data.get("old_display")),
            suggested_display=_as_str(data.get("suggested_display")),
            suggested_unit=_as_str(data.get("suggested_unit")),
            round_no=_as_int(data.get("round_no"), 1),
            applied=bool(data.get("applied")),
            residual_after=_as_int(data.get("residual_after"), 0),
            reason=_as_str(data.get("reason")),
        )


@dataclass
class RepairRound:
    """一轮影子修复的复核记录：修前/修后残余、应用条数与仍未消解项。"""

    round_no: int
    before_residual: int
    applied_count: int
    after_residual: int
    record_ids: list[str]
    unresolved: list[str]
    fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "round_no": int(self.round_no),
            "before_residual": int(self.before_residual),
            "applied_count": int(self.applied_count),
            "after_residual": int(self.after_residual),
            "record_ids": list(self.record_ids),
            "unresolved": list(self.unresolved),
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RepairRound":
        data = _as_mapping(payload)
        return cls(
            round_no=_as_int(data.get("round_no"), 1),
            before_residual=_as_int(data.get("before_residual"), 0),
            applied_count=_as_int(data.get("applied_count"), 0),
            after_residual=_as_int(data.get("after_residual"), 0),
            record_ids=[_as_str(item) for item in _as_sequence(
                data.get("record_ids"))],
            unresolved=[_as_str(item) for item in _as_sequence(
                data.get("unresolved"))],
            fingerprint=_as_str(data.get("fingerprint")),
        )


@dataclass
class ConsistencyReport:
    """一次四层一致性核查的完整结果：渲染、验收与复检都以它为准。"""

    manuscript: dict[str, Any]
    policy: Policy
    records: list[NumericRecord]
    records_initial: list[NumericRecord]
    metrics_initial: list[MetricComparison]
    metrics_final: list[MetricComparison]
    issues: list[ConsistencyIssue]
    patches: list[RepairPatch]
    rounds: list[RepairRound]
    residual: dict[str, Any]
    stats: dict[str, Any]
    constraint_rows: list[dict[str, Any]]
    upstream: dict[str, Any]
    mode: str
    generated_at: str
    fingerprint: str
    fingerprint_payload: dict[str, Any]

    def metric_by_key(self, key: str,
                      *, final: bool = True) -> MetricComparison | None:
        source = self.metrics_final if final else self.metrics_initial
        for item in source:
            if item.metric_key == key:
                return item
        return None

    def issue_by_id(self, issue_id: str) -> ConsistencyIssue | None:
        for item in self.issues:
            if item.issue_id == issue_id:
                return item
        return None

    def issues_by_severity(self, severity: str) -> list[ConsistencyIssue]:
        return [item for item in self.issues if item.severity == severity]

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": STEP_NUM,
            "slug": SLUG,
            "mode": self.mode,
            "generated_at": self.generated_at,
            "scope": {
                "consistency_scope": CONSISTENCY_SCOPE,
                "scope_statement": SCOPE_STATEMENT,
                "repair_statement": REPAIR_STATEMENT,
                "reference_statement": REFERENCE_STATEMENT,
                "layers": list(LAYERS),
                "layer_labels": dict(LAYER_LABELS),
                "network_checked": False,
            },
            "manuscript": dict(self.manuscript),
            "policy": self.policy.to_dict(),
            "records": [item.to_dict() for item in self.records],
            "records_initial": [item.to_dict() for item in self.records_initial],
            "metrics": [item.to_dict() for item in self.metrics_initial],
            "metrics_final": [item.to_dict() for item in self.metrics_final],
            "issues": [item.to_dict() for item in self.issues],
            "patches": [item.to_dict() for item in self.patches],
            "repair_rounds": [item.to_dict() for item in self.rounds],
            "residual": _json_safe(dict(self.residual)),
            "stats": _json_safe(dict(self.stats)),
            "constraint_rows": [_json_safe(dict(row))
                                for row in self.constraint_rows],
            "upstream": _json_safe(dict(self.upstream)),
            "fingerprint": self.fingerprint,
            "fingerprint_payload": _json_safe(dict(self.fingerprint_payload)),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConsistencyReport":
        data = _as_mapping(payload)
        return cls(
            manuscript=_as_mapping(data.get("manuscript")),
            policy=Policy.from_dict(data.get("policy") or {}),
            records=[NumericRecord.from_dict(item) for item in
                     _as_sequence(data.get("records"))],
            records_initial=[NumericRecord.from_dict(item) for item in
                             _as_sequence(data.get("records_initial"))],
            metrics_initial=[MetricComparison.from_dict(item) for item in
                             _as_sequence(data.get("metrics"))],
            metrics_final=[MetricComparison.from_dict(item) for item in
                           _as_sequence(data.get("metrics_final"))],
            issues=[ConsistencyIssue.from_dict(item) for item in
                    _as_sequence(data.get("issues"))],
            patches=[RepairPatch.from_dict(item) for item in
                     _as_sequence(data.get("patches"))],
            rounds=[RepairRound.from_dict(item) for item in
                    _as_sequence(data.get("repair_rounds"))],
            residual=_as_mapping(data.get("residual")),
            stats=_as_mapping(data.get("stats")),
            constraint_rows=[_as_mapping(item) for item in
                             _as_sequence(data.get("constraint_rows"))],
            upstream=_as_mapping(data.get("upstream")),
            mode=_as_str(data.get("mode")) or "selftest",
            generated_at=_as_str(data.get("generated_at")),
            fingerprint=_as_str(data.get("fingerprint")),
            fingerprint_payload=_as_mapping(data.get("fingerprint_payload")),
        )


@dataclass
class ParsedInput:
    """输入解析结果：稿件信息 + 数值记录 + 策略 + 别名表 + 声明字段。"""

    manuscript: dict[str, Any]
    records: list[NumericRecord]
    policy: Policy
    aliases: dict[str, str]
    synthetic: bool
    notice: str

    def metric_keys(self) -> list[str]:
        return unique_preserving_order(item.metric_key for item in self.records)

    def records_of(self, metric_key: str) -> list[NumericRecord]:
        return [item for item in self.records
                if item.metric_key == metric_key]

    def to_dict(self) -> dict[str, Any]:
        return {
            "manuscript": dict(self.manuscript),
            "records": [item.to_dict() for item in self.records],
            "policy": self.policy.to_dict(),
            "aliases": dict(self.aliases),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ParsedInput":
        data = _as_mapping(payload)
        return cls(
            manuscript=_as_mapping(data.get("manuscript")),
            records=[NumericRecord.from_dict(item) for item in
                     _as_sequence(data.get("records"))],
            policy=Policy.from_dict(data.get("policy") or {}),
            aliases=_as_string_map(data.get("aliases")),
            synthetic=bool(data.get("synthetic")),
            notice=_as_str(data.get("notice")),
        )


# ---------------------------------------------------------------------------
# 7. 输入解析：schema 严格校验，缺记录/类型错误一律报错
# ---------------------------------------------------------------------------

UNLABELED_METRIC = "unlabeled"
UNLABELED_LABEL = "未标注指标"
METRIC_LABEL_DEFAULT = "未命名指标"


def parse_policy(raw: Any) -> Policy:
    if raw is None:
        return Policy.from_dict({})
    if not isinstance(raw, Mapping):
        raise PolicyError(f"policy 必须是对象，收到 {type(raw).__name__}")
    return Policy.from_dict(dict(raw))


def _record_metric_raw(data: Mapping[str, Any]) -> str:
    for key in ("metric", "metric_name", "indicator", "name"):
        text = normalize_space(data.get(key))
        if text:
            return text
    return ""


def _record_value_raw(data: Mapping[str, Any]) -> Any:
    for key in ("value", "value_raw", "reading", "number"):
        if key in data and data.get(key) is not None:
            return data.get(key)
    return None


def parse_records(raw: Any, policy: Policy,
                  aliases: Mapping[str, str] | None = None) -> list[NumericRecord]:
    """数值记录解析：列表非空；每条必须有指标名与层名。

    指标名缺失时归入 ``unlabeled`` 伪指标并记问题（而不是替作者编一个指标名）；
    层名无法识别时归入"未知层"并记问题，绝不把记录悄悄塞进某一层。
    """
    if not isinstance(raw, (list, tuple)):
        raise ConsistencySchemaError(
            f"records 必须是数组，收到 {type(raw).__name__}")
    if not raw:
        raise ConsistencySchemaError("records 为空，无法核对任何数值")
    records: list[NumericRecord] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(raw, 1):
        if not isinstance(item, Mapping):
            raise ConsistencySchemaError(f"records 第 {index} 项必须是对象")
        data = _as_mapping(item)
        record_id = normalize_space(data.get("record_id")) or f"r{index:02d}"
        if record_id in seen_ids:
            raise ConsistencySchemaError(
                f"record_id 重复：{record_id!r}（补丁无法唯一指向记录）")
        seen_ids.add(record_id)
        metric_raw = _record_metric_raw(data)
        metric_key = normalize_metric_key(metric_raw, aliases)
        if not metric_key:
            metric_key = UNLABELED_METRIC
        metric_label = normalize_space(
            data.get("metric_label") or data.get("label")) \
            or metric_raw or METRIC_LABEL_DEFAULT
        layer_raw = normalize_space(data.get("layer"))
        layer = normalize_layer(layer_raw)
        unit_raw = normalize_space(data.get("unit"))
        value_raw = _record_value_raw(data)
        if isinstance(value_raw, (Mapping, list, tuple)):
            raise RecordFieldError(
                f"records[{index}].value 不能是对象或数组："
                f"{type(value_raw).__name__}")
        reading = parse_value(value_raw, unit_raw)
        location = normalize_space(data.get("location")
                                   or data.get("position"))
        section = normalize_space(data.get("section"))
        context = normalize_space(data.get("context"))
        records.append(NumericRecord(
            record_id=record_id,
            metric_key=metric_key,
            metric_label=metric_label,
            layer=layer,
            layer_raw=layer_raw,
            value_raw=normalize_space(value_raw) if value_raw is not None
            else "",
            unit_raw=unit_raw,
            location=location,
            section=section,
            context=context,
            index=index,
            reading=reading,
        ))
    duplicates = set(detect_duplicate_records(records))
    for record in records:
        if record.record_id in duplicates:
            record.duplicate = True
    return records


def parse_input(payload: Any) -> ParsedInput:
    """把输入 JSON 解析成记录 + 策略；结构不合规时抛领域异常。"""
    if not isinstance(payload, Mapping):
        raise ConsistencySchemaError("输入必须是 JSON 对象")
    data = _as_mapping(payload)
    manuscript_raw = _as_mapping(data.get("manuscript"))
    manuscript = {
        "title": normalize_space(manuscript_raw.get("title")),
        "venue": normalize_space(manuscript_raw.get("venue")),
        "language": normalize_space(manuscript_raw.get("language")) or "zh",
        "version": normalize_space(manuscript_raw.get("version")),
        "draft_ref": normalize_space(manuscript_raw.get("draft_ref")),
    }
    policy = parse_policy(data.get("policy"))
    aliases = _as_string_map(data.get("metric_aliases")
                             or data.get("aliases"))
    records = parse_records(data.get("records"), policy, aliases)
    if len(records) < policy.min_records:
        raise ConsistencySchemaError(
            f"数值记录 {len(records)} 条，低于策略下限 {policy.min_records}")
    metrics = unique_preserving_order(item.metric_key for item in records)
    if len(metrics) < policy.min_metrics:
        raise ConsistencySchemaError(
            f"指标 {len(metrics)} 个，低于策略下限 {policy.min_metrics}")
    return ParsedInput(
        manuscript=manuscript,
        records=records,
        policy=policy,
        aliases=aliases,
        synthetic=bool(data.get("synthetic")),
        notice=normalize_space(data.get("notice")),
    )


# ---------------------------------------------------------------------------
# 8. 四层比对内核：单元格、参考值、逐记录判定
# ---------------------------------------------------------------------------


def dominant_dimension(dimensions: Sequence[str]) -> str:
    """出现次数最多的量纲；并列取首次出现者（确定性，便于复现）。"""
    counts: dict[str, int] = {}
    order: list[str] = []
    for item in dimensions:
        text = _as_str(item)
        if not text:
            continue
        if text not in counts:
            counts[text] = 0
            order.append(text)
        counts[text] += 1
    if not order:
        return ""
    best = order[0]
    for item in order[1:]:
        if counts[item] > counts[best]:
            best = item
    return best


def cell_conflict(records: Sequence[NumericRecord],
                  policy: Policy) -> dict[str, Any]:
    """层内冲突：同层两条记录的距离超过互相容差即判定自相矛盾。

    只比较同量纲的记录（跨量纲由 ``unit_incompatible`` 单独处理，
    否则"12.5 mg 与 12.5 s"会被误判成层内冲突而不是单位错误）。
    """
    usable = [item for item in records if item.reading.usable()]
    worst = 0.0
    pair: list[str] = []
    for left_index in range(len(usable)):
        for right_index in range(left_index + 1, len(usable)):
            left = usable[left_index]
            right = usable[right_index]
            if left.reading.dimension != right.reading.dimension:
                continue
            distance = interval_distance(
                float(left.base_low()), float(left.base_high()),
                float(right.base_low()), float(right.base_high()))
            tolerance = pair_tolerance(
                float(left.base_mid()), float(right.base_mid()),
                left.reading.decimals, right.reading.decimals,
                left.reading.factor, right.reading.factor, policy)
            if distance > tolerance + 1e-12 and distance > worst:
                worst = distance
                pair = [left.record_id, right.record_id]
    return {"conflict": bool(pair), "distance": _round12(worst),
            "pair": pair}


def build_cell(metric_key: str, layer: str,
               records: Sequence[NumericRecord], policy: Policy) -> LayerCell:
    """构造一个 (指标, 层) 单元格；缺失层明确标记 missing，不填 0。"""
    usable = [item for item in records if item.reading.usable()]
    conflict = cell_conflict(records, policy)
    units = unique_preserving_order(item.reading.unit for item in usable)
    dimensions = unique_preserving_order(item.reading.dimension
                                         for item in usable)
    return LayerCell(
        metric_key=metric_key,
        layer=layer,
        record_ids=[item.record_id for item in records],
        usable_ids=[item.record_id for item in usable],
        units=units,
        dimensions=dimensions,
        base_lows=[float(item.base_low()) for item in usable],
        base_highs=[float(item.base_high()) for item in usable],
        base_mids=[float(item.base_mid()) for item in usable],
        decimals=[int(item.reading.decimals) for item in usable],
        factors=[float(item.reading.factor) for item in usable],
        usable_count=len(usable),
        unparsable_count=sum(1 for item in records
                             if not item.reading.usable()),
        missing=not usable,
        conflict=bool(conflict["conflict"]),
        conflict_distance=float(conflict["distance"]),
        conflict_pair=list(conflict["pair"]),
        distance_to_reference=None,
        rel_error=None,
        consistent=not records,
        value_display=" / ".join(item.reading.display() for item in records[:4]),
        locations=[item.location for item in records if item.location],
    )


def reference_display(reference: Mapping[str, Any]) -> str:
    """参考值的展示串：按参考层的单位倍率折回、再按最大小数位输出。

    参考值内部统一用基准单位保存（如 0.912），展示时要折回该层的书写单位
    （percent → 91.2），否则会出现"参考值 0.9"这种让人误解的串。
    """
    low = _opt_float(reference.get("low"))
    high = _opt_float(reference.get("high"))
    decimals = _as_int(reference.get("decimals"), 6)
    factor = _as_float(reference.get("factor"), 1.0)
    if not factor:
        factor = 1.0
    if low is None or high is None:
        return ""
    low_value = float(low) / factor
    high_value = float(high) / factor
    if abs(high_value - low_value) <= 1e-15:
        return format_number(low_value, decimals)
    return (f"{format_number(low_value, decimals)}-"
            f"{format_number(high_value, decimals)}")


def choose_reference(cells: Mapping[str, LayerCell],
                     policy: Policy) -> dict[str, Any]:
    """选取参考值：优先级层中位数，或全量中位数（两种口径都写进产物）。"""
    empty = {
        "basis": BASIS_NONE, "layer": "", "dimension": "",
        "low": None, "high": None, "mid": None, "unit": "",
        "decimals": 6, "factor": 1.0, "record_count": 0,
        "source_record_ids": [],
    }
    if policy.reference_mode == REFERENCE_MODE_MEDIAN:
        buckets: dict[str, list[tuple[float, float, int, float, str, str]]] = {}
        order: list[str] = []
        for layer in LAYERS:
            cell = cells.get(layer)
            if cell is None:
                continue
            for position, record_id in enumerate(cell.usable_ids):
                dimension = cell.dimensions[position] \
                    if position < len(cell.dimensions) else ""
                if not dimension:
                    continue
                if dimension not in buckets:
                    buckets[dimension] = []
                    order.append(dimension)
                buckets[dimension].append((
                    cell.base_lows[position], cell.base_highs[position],
                    cell.decimals[position], cell.factors[position],
                    cell.units[position] if position < len(cell.units) else "",
                    record_id))
        if not order:
            return empty
        chosen = order[0]
        for item in order[1:]:
            if len(buckets[item]) > len(buckets[chosen]):
                chosen = item
        rows = buckets[chosen]
        low = median_of([row[0] for row in rows])
        high = median_of([row[1] for row in rows])
        if low is None or high is None:
            return empty
        return {
            "basis": BASIS_MEDIAN,
            "layer": "",
            "dimension": chosen,
            "low": _round12(low),
            "high": _round12(high),
            "mid": _round12((low + high) / 2.0),
            "unit": "base",
            "decimals": max(int(row[2]) for row in rows),
            "factor": _round12(median_of([row[3] for row in rows]) or 1.0),
            "record_count": len(rows),
            "source_record_ids": [row[5] for row in rows],
        }
    for layer in policy.priority_layers():
        cell = cells.get(layer)
        if cell is None or cell.usable_count == 0:
            continue
        dimension = dominant_dimension(cell.dimensions)
        indices = [index for index, item in enumerate(cell.dimensions)
                   if item == dimension]
        if not indices:
            continue
        low = median_of([cell.base_lows[index] for index in indices])
        high = median_of([cell.base_highs[index] for index in indices])
        if low is None or high is None:
            continue
        factor = median_of([cell.factors[index] for index in indices]) or 1.0
        return {
            "basis": BASIS_PRIORITY,
            "layer": layer,
            "dimension": dimension,
            "low": _round12(low),
            "high": _round12(high),
            "mid": _round12((low + high) / 2.0),
            "unit": cell.units[indices[0]] if cell.units else "",
            "decimals": max(int(cell.decimals[index]) for index in indices),
            "factor": _round12(factor),
            "record_count": len(indices),
            "source_record_ids": [cell.usable_ids[index] for index in indices],
        }
    return empty


def evaluate_record(record: NumericRecord, reference: Mapping[str, Any],
                    policy: Policy) -> dict[str, Any]:
    """逐记录判定：距离、容差、相对误差、是否一致、严重级、是否可自动修复。"""
    ref_dimension = _as_str(reference.get("dimension"))
    ref_mid = _opt_float(reference.get("mid"))
    ref_low = _opt_float(reference.get("low"))
    ref_high = _opt_float(reference.get("high"))
    base_low = record.base_low()
    base_high = record.base_high()
    state: dict[str, Any] = {
        "record_id": record.record_id,
        "metric_key": record.metric_key,
        "metric_label": record.metric_label,
        "layer": record.layer,
        "layer_label": record.layer_label(),
        "location": record.location,
        "value_raw": record.value_raw,
        "unit": record.reading.unit,
        "dimension": record.reading.dimension,
        "base_low": base_low,
        "base_high": base_high,
        "base_mid": record.base_mid(),
        "distance": None,
        "rel_error": None,
        "tolerance": None,
        "consistent": False,
        "severity": SEVERITY_CRITICAL,
        "issue_code": "",
        "repairable": False,
        "reason": "",
        "reference_display": reference_display(reference),
    }
    if not record.layer:
        state["reason"] = "层名无法识别，无法归入任何一层"
        state["issue_code"] = "record_layer_unknown"
        return state
    if not record.reading.usable():
        if record.reading.kind == KIND_MISSING:
            state["reason"] = "该记录没有数值"
            state["issue_code"] = "value_missing"
        else:
            state["reason"] = "数值写法无法解析"
            state["issue_code"] = "value_unparsable"
        return state
    if ref_mid is None or ref_low is None or ref_high is None:
        state["reason"] = "没有任何可用的参考值（四层均缺可用数值）"
        state["issue_code"] = "reference_missing"
        return state
    if record.reading.dimension != ref_dimension:
        state["reason"] = (f"单位量纲 {record.reading.dimension} 与参考量纲 "
                           f"{ref_dimension} 不同，不可直接比较")
        state["issue_code"] = "unit_incompatible"
        return state
    distance = interval_distance(float(base_low), float(base_high),
                                 float(ref_low), float(ref_high))
    tolerance = tolerance_for(
        float(ref_mid), policy,
        record.reading.decimals, _as_int(reference.get("decimals"), 6),
        record.reading.factor, _as_float(reference.get("factor"), 1.0))
    rel = interval_relative_error(
        float(base_low), float(base_high),
        float(ref_low), float(ref_high), float(ref_mid), policy.rel_floor)
    consistent = distance <= tolerance + 1e-12
    severity = severity_for(consistent, rel, False, policy)
    state.update({
        "distance": _round12(distance),
        "rel_error": _round12(rel),
        "tolerance": _round12(tolerance),
        "consistent": bool(consistent),
        "severity": severity,
        "issue_code": "" if consistent else "value_deviation",
        "repairable": bool(not consistent and record.location),
        "reason": ("与参考值一致（距离为 0 或落在打印精度余量内）"
                   if consistent else
                   f"与参考值相差 {format_number(distance, 6)}，"
                   f"相对误差 {rel:.6f}"),
    })
    if not consistent and not record.location:
        state["repairable"] = False
        state["reason"] += "；且该记录没有位置信息，作者无法定位"
    return state


def analyze_metric(metric_key: str, metric_label: str,
                   records: Sequence[NumericRecord],
                   policy: Policy) -> MetricComparison:
    """一个指标的四方比对：单元格、参考值、逐记录判定与指标级结论。"""
    cells: dict[str, LayerCell] = {}
    for layer in LAYERS:
        cells[layer] = build_cell(
            metric_key, layer,
            [item for item in records if item.layer == layer], policy)
    reference = choose_reference(cells, policy)
    states = [evaluate_record(item, reference, policy) for item in records]
    # 单元格层面汇总：取该层最差的一条（保守口径），便于表格直接读。
    by_layer: dict[str, list[dict[str, Any]]] = {}
    for state in states:
        by_layer.setdefault(_as_str(state.get("layer")), []).append(state)
    for layer, cell in cells.items():
        layer_states = [state for state in by_layer.get(layer, [])
                        if state.get("distance") is not None]
        if layer_states:
            worst = max(layer_states, key=lambda item: float(
                item.get("distance") or 0.0))
            cell.distance_to_reference = _opt_float(worst.get("distance"))
            cell.rel_error = _opt_float(worst.get("rel_error"))
        cell.consistent = bool(
            cell.usable_count > 0
            and not cell.conflict
            and all(bool(state.get("consistent"))
                    for state in by_layer.get(layer, [])))
    complete = all(cell.usable_count > 0 for cell in cells.values())
    conflict_total = sum(1 for cell in cells.values() if cell.conflict)
    deviation_total = sum(1 for state in states
                          if not bool(state.get("consistent")))
    codes: list[str] = []
    for state in states:
        code = _as_str(state.get("issue_code"))
        if code:
            codes.append(code)
    for layer in LAYERS:
        if cells[layer].missing:
            codes.append("cell_missing")
        if cells[layer].conflict:
            codes.append("within_layer_conflict")
    usable_layers = [layer for layer in LAYERS
                     if cells[layer].usable_count > 0]
    if len(usable_layers) == 1:
        codes.append("single_layer_metric")
    units = unique_preserving_order(
        item.reading.unit for item in records if item.reading.usable())
    dimensions = unique_preserving_order(
        item.reading.dimension for item in records if item.reading.usable())
    if len(dimensions) == 1 and len(units) > 1:
        codes.append("unit_variant")
    consistent = bool(
        reference.get("mid") is not None
        and not any(not bool(state.get("consistent")) for state in states)
        and conflict_total == 0
        and (complete or not policy.require_four_layers)
        and usable_layers)
    return MetricComparison(
        metric_key=metric_key,
        metric_label=metric_label,
        cells=cells,
        reference=reference,
        record_states=states,
        issue_codes=unique_preserving_order(codes),
        consistent=consistent,
        complete=complete,
        deviation_total=deviation_total,
        conflict_total=conflict_total,
    )


def analyze_records(records: Sequence[NumericRecord],
                    policy: Policy) -> list[MetricComparison]:
    """按指标分组比对；指标顺序按首次出现，保证报告与 CSV 稳定。"""
    keys = unique_preserving_order(item.metric_key for item in records)
    comparisons: list[MetricComparison] = []
    for key in keys:
        items = [item for item in records if item.metric_key == key]
        label = items[0].metric_label if items else METRIC_LABEL_DEFAULT
        comparisons.append(analyze_metric(key, label, items, policy))
    return comparisons


# ---------------------------------------------------------------------------
# 9. 问题采集：结构问题 + 比对问题 + 单元格问题 + 上游问题
# ---------------------------------------------------------------------------

# 问题代码 -> (严重度, 建议动作)。value_deviation 的严重度由比对结果覆盖。
ISSUE_TEMPLATES: dict[str, tuple[str, str]] = {
    "value_deviation": (
        SEVERITY_MINOR,
        "按参考值改正该处数值；若怀疑参考值本身有误，改用表格原始数据后重跑"),
    "value_unparsable": (
        SEVERITY_CRITICAL,
        "把该处改写成可解析的数值（阿拉伯数字，必要时在 unit 字段注明单位）"),
    "value_missing": (
        SEVERITY_CRITICAL,
        "补写该处数值；确实未报告时改为明确的未报告标记并说明原因"),
    "record_location_missing": (
        SEVERITY_MAJOR,
        "补出该数值在稿件中的位置（章节/段落/表行/图元），否则作者无法定位"),
    "record_metric_missing": (
        SEVERITY_CRITICAL,
        "补出该数值所属指标名，否则无法与同指标的其他层比对"),
    "record_layer_unknown": (
        SEVERITY_CRITICAL,
        "把层名改为 正文/表/图/摘要 之一（或 body/table/figure/abstract）"),
    "duplicate_record": (
        SEVERITY_MINOR,
        "同一位置同一数值重复登记：删除重复记录或补充区分信息"),
    "unit_incompatible": (
        SEVERITY_CRITICAL,
        "该记录单位与同指标其他层不同量纲：核对是否抄错单位或指标"),
    "unit_variant": (
        SEVERITY_INFO,
        "同指标存在多种同量纲单位：本步已换算，建议在稿件中统一单位"),
    "unit_marker_conflict": (
        SEVERITY_MINOR,
        "数值自带百分号/千分号与 unit 字段冲突：确认哪一个是作者本意"),
    "within_layer_conflict": (
        SEVERITY_CRITICAL,
        "同一层内两处数值互相矛盾：确认哪一个正确后统一"),
    "cell_missing": (
        SEVERITY_MAJOR,
        "该层缺少该指标的数值：补写，或在稿件中声明该层不报告该指标"),
    "single_layer_metric": (
        SEVERITY_INFO,
        "该指标只在一个层出现过，无法做四层比对：确认是否漏写"),
    "reference_missing": (
        SEVERITY_CRITICAL,
        "四层都没有可用数值：无法选取参考值，需作者补数据"),
    "upstream_unavailable": (
        SEVERITY_INFO,
        "082 初稿不可用：本步不做图号/表号/章节对照，不影响数值比对"),
    "upstream_section_absent": (
        SEVERITY_MAJOR,
        "记录声明的章节不在 082 初稿中：核对章节 id 或改稿后重跑"),
    "upstream_figure_absent": (
        SEVERITY_MAJOR,
        "记录引用的图号不在 082 初稿图目录中：核对图号"),
    "upstream_table_absent": (
        SEVERITY_MAJOR,
        "记录引用的表号不在 082 初稿表目录中：核对表号"),
    "repair_unresolved": (
        SEVERITY_CRITICAL,
        "影子修复后仍不一致：多数是跨量纲或数值不可解析，需作者处理"),
}


def _issue(issue_id: str, metric_key: str, metric_label: str, code: str,
           severity: str, layer: str, location: str, record_id: str,
           value_raw: str, reference: str, rel_error: float | None,
           repairable: bool, detail: str,
           evidence: str = ARTIFACT_ISSUES) -> ConsistencyIssue:
    template = ISSUE_TEMPLATES.get(code, (SEVERITY_MINOR, "按报告说明修正"))
    return ConsistencyIssue(
        issue_id=issue_id,
        metric_key=metric_key,
        metric_label=metric_label,
        code=code,
        severity=severity if severity in SEVERITY_SET else template[0],
        layer=layer,
        location=location,
        record_id=record_id,
        value_raw=value_raw,
        reference_display=reference,
        rel_error=_round12(rel_error),
        repairable=bool(repairable),
        resolved=False,
        residual=False,
        detail=detail,
        action=template[1],
        evidence=evidence,
    )


def collect_issues(comparisons: Sequence[MetricComparison],
                   records: Sequence[NumericRecord],
                   policy: Policy) -> list[ConsistencyIssue]:
    """把比对结果翻译成问题清单：结构问题在前，数值问题随后，单元格问题最后。"""
    by_id = {item.record_id: item for item in records}
    issues: list[ConsistencyIssue] = []
    for metric_index, comparison in enumerate(comparisons, 1):
        counter = [0]

        def add(code: str, severity: str, *, layer: str = "",
                location: str = "", record_id: str = "", value_raw: str = "",
                reference: str = "", rel_error: float | None = None,
                repairable: bool = False, detail: str = "") -> None:
            counter[0] += 1
            issues.append(_issue(
                issue_id=f"M{metric_index:02d}-{counter[0]:02d}",
                metric_key=comparison.metric_key,
                metric_label=comparison.metric_label,
                code=code, severity=severity, layer=layer,
                location=location, record_id=record_id,
                value_raw=value_raw, reference=reference,
                rel_error=rel_error, repairable=repairable, detail=detail))

        metric_records = [by_id[state["record_id"]]
                          for state in comparison.record_states
                          if state.get("record_id") in by_id]
        for record in metric_records:
            if record.metric_key == UNLABELED_METRIC:
                add("record_metric_missing", SEVERITY_CRITICAL,
                    layer=record.layer, location=record.location,
                    record_id=record.record_id, value_raw=record.value_raw,
                    detail="该条记录没有可识别的指标名")
            if not record.layer:
                add("record_layer_unknown", SEVERITY_CRITICAL,
                    layer="", location=record.location,
                    record_id=record.record_id, value_raw=record.value_raw,
                    detail=f"层名 {record.layer_raw!r} 无法识别")
            if not record.location:
                add("record_location_missing", SEVERITY_MAJOR,
                    layer=record.layer, location="",
                    record_id=record.record_id, value_raw=record.value_raw,
                    detail="该条记录没有位置信息")
            if record.duplicate:
                add("duplicate_record", SEVERITY_MINOR,
                    layer=record.layer, location=record.location,
                    record_id=record.record_id, value_raw=record.value_raw,
                    detail=f"与已有记录同指标/同层/同位置/同写法：{record.signature()}")
            if "unit_marker_conflict" in record.reading.codes:
                add("unit_marker_conflict", SEVERITY_MINOR,
                    layer=record.layer, location=record.location,
                    record_id=record.record_id, value_raw=record.value_raw,
                    detail=(f"数值写法自带刻度标记，与 unit={record.unit_raw!r} "
                            "不一致"))
        reference_text = comparison.reference_display()
        for state in comparison.record_states:
            code = _as_str(state.get("issue_code"))
            if not code or code == "reference_missing":
                continue
            if code in ("record_layer_unknown", "record_metric_missing",
                        "record_location_missing"):
                continue
            add(code, _as_str(state.get("severity")) or SEVERITY_MINOR,
                layer=_as_str(state.get("layer")),
                location=_as_str(state.get("location")),
                record_id=_as_str(state.get("record_id")),
                value_raw=_as_str(state.get("value_raw")),
                reference=reference_text,
                rel_error=_opt_float(state.get("rel_error")),
                repairable=bool(state.get("repairable")),
                detail=_as_str(state.get("reason")))
        if comparison.reference.get("mid") is None \
                or comparison.reference.get("basis") == BASIS_NONE:
            add("reference_missing", SEVERITY_CRITICAL,
                detail="四层都没有可解析数值，无法选取参考值")
        for layer in LAYERS:
            cell = comparison.cells[layer]
            if cell.missing:
                add("cell_missing",
                    SEVERITY_MAJOR if policy.require_four_layers
                    else SEVERITY_INFO,
                    layer=layer,
                    detail=(f"{LAYER_LABELS[layer]}层没有该指标的可用数值"
                            f"（记录 {len(cell.record_ids)} 条，可解析 0 条）"))
            if cell.conflict:
                add("within_layer_conflict", SEVERITY_CRITICAL, layer=layer,
                    location="；".join(cell.locations[:3]),
                    record_id=(cell.conflict_pair[1]
                               if len(cell.conflict_pair) > 1 else ""),
                    value_raw=cell.value_display,
                    reference=reference_text,
                    rel_error=None,
                    repairable=bool(cell.conflict_pair),
                    detail=(f"{LAYER_LABELS[layer]}层内 "
                            f"{cell.conflict_pair} 相距 "
                            f"{format_number(cell.conflict_distance, 6)}，"
                            "超过互相容差"))
        if "single_layer_metric" in comparison.issue_codes:
            add("single_layer_metric", SEVERITY_INFO,
                detail="该指标只在一个层出现过，四层比对不成立")
        if "unit_variant" in comparison.issue_codes:
            units = unique_preserving_order(
                by_id[state["record_id"]].reading.unit
                for state in comparison.record_states
                if state.get("record_id") in by_id
                and by_id[state["record_id"]].reading.usable())
            add("unit_variant", SEVERITY_INFO,
                detail=f"同指标出现多种同量纲单位：{units}（已按倍率换算）")
    issues.sort(key=lambda item: item.sort_key())
    return issues


def resolve_issues(issues: Sequence[ConsistencyIssue],
                   final: Sequence[MetricComparison],
                   policy: Policy) -> list[ConsistencyIssue]:
    """用最终（影子修复后）比对结果回填每条问题的 resolved / residual。"""
    states = {state["record_id"]: state
              for comparison in final for state in comparison.record_states}
    cells = {(comparison.metric_key, layer): comparison.cells[layer]
             for comparison in final for layer in LAYERS}
    references = {comparison.metric_key: comparison.reference
                  for comparison in final}
    result: list[ConsistencyIssue] = []
    for issue in issues:
        if issue.severity == SEVERITY_INFO:
            # 提示项（同量纲多单位、单层指标）不需要改稿，直接记为已消解。
            issue.resolved = True
            issue.residual = False
            result.append(issue)
            continue
        if issue.code not in INCONSISTENCY_CODES:
            # 需作者处理但与"数值是否一致"无关（缺位置、图表号不在初稿等）：
            # 程序无法在影子副本里修好，如实记为未消解。
            issue.resolved = False
            issue.residual = True
            result.append(issue)
            continue
        resolved = False
        if issue.code in ("value_deviation", "unit_incompatible",
                          "value_unparsable", "value_missing"):
            state = states.get(issue.record_id)
            resolved = bool(state) and bool(state.get("consistent"))
        elif issue.code == "within_layer_conflict":
            cell = cells.get((issue.metric_key, issue.layer))
            resolved = bool(cell) and (not cell.conflict) \
                and cell.usable_count > 0
        elif issue.code == "cell_missing":
            cell = cells.get((issue.metric_key, issue.layer))
            resolved = bool(cell) and cell.usable_count > 0
        elif issue.code == "reference_missing":
            reference = references.get(issue.metric_key) or {}
            resolved = reference.get("mid") is not None
        else:
            resolved = False
        issue.resolved = bool(resolved)
        issue.residual = bool(not resolved)
        result.append(issue)
    return result


# ---------------------------------------------------------------------------
# 10. 修复计划与影子复检：只改内存副本，逐轮复检到零不一致
# ---------------------------------------------------------------------------


def suggested_display(reference_mid: float, record: NumericRecord) -> str:
    """把参考值换算回该记录单位，并按该记录的小数位输出建议写法。"""
    factor = float(record.reading.factor) if record.reading.factor else 1.0
    value_in_unit = float(reference_mid) / factor
    return format_number(value_in_unit, record.reading.decimals)


def plan_patches(comparisons: Sequence[MetricComparison],
                 issue_index: Mapping[tuple[str, str, str], str],
                 records_by_id: Mapping[str, NumericRecord],
                 policy: Policy, round_no: int) -> list[RepairPatch]:
    """生成补丁：每条不一致记录一条；层内冲突额外给"离参考最远"的记录补丁。"""
    patches: list[RepairPatch] = []
    covered: set[str] = set()

    def add_patch(record: NumericRecord, reason: str, code: str,
                  reference_mid: float) -> None:
        if record.record_id in covered:
            return
        if not record.location:
            return
        display = suggested_display(reference_mid, record)
        issue_id = issue_index.get(
            (comparison.metric_key, code, record.record_id)) \
            or issue_index.get((comparison.metric_key, code, record.layer)) \
            or issue_index.get((comparison.metric_key, code, "")) or ""
        patches.append(RepairPatch(
            repair_id=f"P{round_no:02d}-{len(patches) + 1:03d}",
            issue_id=issue_id,
            record_id=record.record_id,
            metric_key=record.metric_key,
            layer=record.layer,
            location=record.location,
            field_name="value",
            old_display=record.reading.display(),
            suggested_display=display,
            suggested_unit=record.unit_raw or record.reading.unit,
            round_no=int(round_no),
            applied=False,
            residual_after=0,
            reason=reason,
        ))
        covered.add(record.record_id)

    for comparison in comparisons:
        reference = comparison.reference
        reference_mid = _opt_float(reference.get("mid"))
        if reference_mid is None:
            continue
        consistent_ids = {_as_str(state.get("record_id"))
                          for state in comparison.record_states
                          if bool(state.get("consistent"))}
        for state in comparison.record_states:
            if bool(state.get("consistent")) or not bool(state.get("repairable")):
                continue
            record = records_by_id.get(_as_str(state.get("record_id")))
            if record is None:
                continue
            add_patch(record, f"与参考值相差，按参考值改写（{state['reason']}）",
                      "value_deviation", reference_mid)
        for layer in LAYERS:
            cell = comparison.cells[layer]
            if not cell.conflict:
                continue
            members = [records_by_id[record_id] for record_id in cell.conflict_pair
                       if record_id in records_by_id]
            for record in members:
                if not record.reading.usable():
                    continue
                if record.record_id in consistent_ids:
                    # 该记录本身已与参考值一致：冲突来自另一条记录，改对方即可。
                    continue
                add_patch(record,
                          f"{LAYER_LABELS[layer]}层内自相矛盾，按参考值统一",
                          "within_layer_conflict", reference_mid)
    return patches


def apply_patches(records: Sequence[NumericRecord],
                  patches: Sequence[RepairPatch]) -> list[NumericRecord]:
    """把补丁应用到内存副本：保留原记录字段，只替换数值写法与解析结果。"""
    patch_by_id = {patch.record_id: patch for patch in patches}
    updated: list[NumericRecord] = []
    for record in records:
        patch = patch_by_id.get(record.record_id)
        if patch is None:
            updated.append(record)
            continue
        reading = parse_value(patch.suggested_display,
                              patch.suggested_unit)
        updated.append(NumericRecord(
            record_id=record.record_id,
            metric_key=record.metric_key,
            metric_label=record.metric_label,
            layer=record.layer,
            layer_raw=record.layer_raw,
            value_raw=patch.suggested_display,
            unit_raw=patch.suggested_unit,
            location=record.location,
            section=record.section,
            context=record.context,
            index=record.index,
            reading=reading,
            duplicate=record.duplicate,
        ))
    return updated


def residual_items(comparisons: Sequence[MetricComparison],
                   policy: Policy) -> int:
    """残余项计数：不一致记录 + 层内冲突单元格 + 缺失层（按策略要求）。"""
    total = 0
    for comparison in comparisons:
        total += sum(1 for state in comparison.record_states
                     if not bool(state.get("consistent")))
        total += sum(1 for layer in LAYERS if comparison.cells[layer].conflict)
        if policy.require_four_layers:
            total += sum(1 for layer in LAYERS
                         if comparison.cells[layer].missing)
    return total


def run_repair_loop(records: Sequence[NumericRecord], policy: Policy,
                    ) -> tuple[list[NumericRecord], list[RepairRound],
                               list[RepairPatch], int]:
    """影子修复循环：逐轮复检，返回（副本记录、轮次记录、补丁、残余数）。

    补丁只作用于内存副本；若连续两轮残余没有下降且仍未清零，
    说明补丁与判定之间存在程序性矛盾，直接抛 ``RepairLoopError``，
    绝不用"多跑几轮"掩盖问题。
    """
    policy.validate()
    current = list(records)
    rounds: list[RepairRound] = []
    all_patches: list[RepairPatch] = []
    comparisons = analyze_records(current, policy)
    residual = residual_items(comparisons, policy)
    stagnant = 0
    for round_no in range(1, policy.max_repair_rounds + 1):
        if residual == 0:
            break
        issues = collect_issues(comparisons, current, policy)
        issue_index: dict[tuple[str, str, str], str] = {}
        for issue in issues:
            issue_index.setdefault(
                (issue.metric_key, issue.code, issue.record_id),
                issue.issue_id)
            issue_index.setdefault(
                (issue.metric_key, issue.code, issue.layer),
                issue.issue_id)
            issue_index.setdefault((issue.metric_key, issue.code, ""),
                                   issue.issue_id)
        patches = plan_patches(comparisons, issue_index,
                               {item.record_id: item for item in current},
                               policy, round_no)
        if not patches:
            break
        current = apply_patches(current, patches)
        after_comparisons = analyze_records(current, policy)
        new_residual = residual_items(after_comparisons, policy)
        unresolved = [state["record_id"]
                      for comparison in after_comparisons
                      for state in comparison.record_states
                      if not bool(state.get("consistent"))]
        for patch in patches:
            patch.applied = True
            patch.residual_after = int(new_residual)
        rounds.append(RepairRound(
            round_no=round_no,
            before_residual=int(residual),
            applied_count=len(patches),
            after_residual=int(new_residual),
            record_ids=[patch.record_id for patch in patches],
            unresolved=unresolved,
            fingerprint=short_hash(
                "|".join(patch.record_id + "=" + patch.suggested_display
                         for patch in patches), 16),
        ))
        all_patches.extend(patches)
        if new_residual >= residual:
            stagnant += 1
            if stagnant >= 2:
                raise RepairLoopError(
                    f"第 {round_no} 轮后残余 {new_residual} 未低于修前 "
                    f"{residual}：补丁与判定口径存在矛盾")
        else:
            stagnant = 0
        residual = int(new_residual)
        comparisons = after_comparisons
    return current, rounds, all_patches, int(residual)


# ---------------------------------------------------------------------------
# 11. 上游 082 初稿（可选）：只读对照，缺失如实记录
# ---------------------------------------------------------------------------


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读取 082 的 ``082_manuscript.json``；不可用只记录原因，绝不编造。"""
    state: dict[str, Any] = {
        "available": False,
        "step": UPSTREAM_STEP,
        "label": UPSTREAM_LABEL,
        "main_artifact": "",
        "path": "",
        "sections": [],
        "figures": [],
        "tables": [],
        "title": "",
        "sha256": "",
        "reason": "",
    }
    view = ctx.upstream(UPSTREAM_STEP, optional=True)
    if view is None:
        state["reason"] = "082 主产物不存在（可选上游，按不可用记录）"
        return state
    state["main_artifact"] = _relative_to_root(_Path(view.path))
    base = _Path(view.path)
    directory = base if base.is_dir() else base.parent
    candidate = directory / UPSTREAM_MANUSCRIPT_FILE
    if not candidate.is_file():
        state["reason"] = f"082 目录内没有 {UPSTREAM_MANUSCRIPT_FILE}"
        return state
    try:
        payload = io.read_json(candidate)
    except (OSError, ValueError) as exc:
        state["reason"] = f"082 初稿 JSON 读取失败：{exc}"
        return state
    if not isinstance(payload, Mapping):
        state["reason"] = "082 初稿 JSON 不是对象"
        return state
    data = _as_mapping(payload)
    sections: list[str] = []
    for item in _as_sequence(data.get("sections")):
        section = _as_mapping(item)
        identifier = normalize_space(section.get("id")).lower()
        if identifier:
            sections.append(identifier)
    report = _as_mapping(data.get("report"))
    figures = [normalize_space(key).lower()
               for key in _as_mapping(report.get("figure_map"))]
    tables = [normalize_space(key).lower()
              for key in _as_mapping(report.get("table_map"))]
    if "figure_map" not in report and _as_sequence(data.get("figures")):
        for item in _as_sequence(data.get("figures")):
            entry = _as_mapping(item)
            identifier = normalize_space(entry.get("id")).lower()
            if identifier:
                figures.append(identifier)
    if "table_map" not in report and _as_sequence(data.get("tables")):
        for item in _as_sequence(data.get("tables")):
            entry = _as_mapping(item)
            identifier = normalize_space(entry.get("id")).lower()
            if identifier:
                tables.append(identifier)
    state.update({
        "available": bool(sections),
        "path": _relative_to_root(candidate),
        "sections": unique_preserving_order(sections),
        "figures": unique_preserving_order(figures),
        "tables": unique_preserving_order(tables),
        "title": normalize_space(
            _as_mapping(data.get("manuscript")).get("title")),
        "sha256": io.sha256_file(candidate),
        "reason": ("已读取 082 初稿的章节/图/表目录用于定位核对"
                   if sections else "082 初稿没有章节列表"),
    })
    return state


def compare_upstream(state: Mapping[str, Any],
                     records: Sequence[NumericRecord]) -> dict[str, Any]:
    """核对记录里引用的图号/表号/章节是否真的存在于 082 初稿。"""
    result: dict[str, Any] = {
        "available": bool(state.get("available")),
        "figure_refs": 0,
        "table_refs": 0,
        "section_refs": 0,
        "matched": [],
        "missing_figures": [],
        "missing_tables": [],
        "missing_sections": [],
        "record_total": len(records),
    }
    if not state.get("available"):
        return result
    figures = {_as_str(item).lower() for item in _as_sequence(
        state.get("figures"))}
    tables = {_as_str(item).lower() for item in _as_sequence(
        state.get("tables"))}
    sections = {_as_str(item).lower() for item in _as_sequence(
        state.get("sections"))}
    seen_missing: set[tuple[str, str]] = set()
    for record in records:
        refs = extract_location_refs(record.location)
        for figure in refs["figures"]:
            result["figure_refs"] += 1
            if figure in figures:
                result["matched"].append({"record_id": record.record_id,
                                          "kind": "figure", "ref": figure})
            elif ("figure", figure) not in seen_missing:
                seen_missing.add(("figure", figure))
                result["missing_figures"].append({
                    "record_id": record.record_id,
                    "metric_key": record.metric_key,
                    "layer": record.layer,
                    "location": record.location,
                    "ref": figure,
                })
        for table in refs["tables"]:
            result["table_refs"] += 1
            if table in tables:
                result["matched"].append({"record_id": record.record_id,
                                          "kind": "table", "ref": table})
            elif ("table", table) not in seen_missing:
                seen_missing.add(("table", table))
                result["missing_tables"].append({
                    "record_id": record.record_id,
                    "metric_key": record.metric_key,
                    "layer": record.layer,
                    "location": record.location,
                    "ref": table,
                })
        if record.section:
            result["section_refs"] += 1
            section = record.section.lower()
            if section in sections:
                result["matched"].append({"record_id": record.record_id,
                                          "kind": "section", "ref": section})
            elif ("section", section) not in seen_missing:
                seen_missing.add(("section", section))
                result["missing_sections"].append({
                    "record_id": record.record_id,
                    "metric_key": record.metric_key,
                    "layer": record.layer,
                    "location": record.location,
                    "ref": section,
                })
    return result


def upstream_issues(state: Mapping[str, Any],
                    comparison: Mapping[str, Any]) -> list[ConsistencyIssue]:
    """把上游对照结果转成问题项；不可用记一条 info，不当作失败。"""
    issues: list[ConsistencyIssue] = []
    if not state.get("available"):
        issues.append(_issue(
            issue_id="U00-unavailable", metric_key="", metric_label="",
            code="upstream_unavailable", severity=SEVERITY_INFO,
            layer="", location="", record_id="", value_raw="",
            reference="", rel_error=None, repairable=False,
            detail=_as_str(state.get("reason")) or "082 初稿不可用",
            evidence=ARTIFACT_JSON))
        return issues
    counter = 0
    for item in _as_sequence(comparison.get("missing_figures")):
        counter += 1
        payload = _as_mapping(item)
        issues.append(_issue(
            issue_id=f"U{counter:02d}-figure", metric_key=_as_str(
                payload.get("metric_key")),
            metric_label="", code="upstream_figure_absent",
            severity=SEVERITY_MAJOR, layer=_as_str(payload.get("layer")),
            location=_as_str(payload.get("location")),
            record_id=_as_str(payload.get("record_id")), value_raw="",
            reference=_as_str(payload.get("ref")), rel_error=None,
            repairable=False,
            detail=(f"图号 {payload.get('ref')} 不在 082 初稿图目录中"
                    f"（位置：{payload.get('location')}）"),
            evidence=ARTIFACT_JSON))
    for item in _as_sequence(comparison.get("missing_tables")):
        counter += 1
        payload = _as_mapping(item)
        issues.append(_issue(
            issue_id=f"U{counter:02d}-table",
            metric_key=_as_str(payload.get("metric_key")), metric_label="",
            code="upstream_table_absent", severity=SEVERITY_MAJOR,
            layer=_as_str(payload.get("layer")),
            location=_as_str(payload.get("location")),
            record_id=_as_str(payload.get("record_id")), value_raw="",
            reference=_as_str(payload.get("ref")), rel_error=None,
            repairable=False,
            detail=(f"表号 {payload.get('ref')} 不在 082 初稿表目录中"
                    f"（位置：{payload.get('location')}）"),
            evidence=ARTIFACT_JSON))
    for item in _as_sequence(comparison.get("missing_sections")):
        counter += 1
        payload = _as_mapping(item)
        issues.append(_issue(
            issue_id=f"U{counter:02d}-section",
            metric_key=_as_str(payload.get("metric_key")), metric_label="",
            code="upstream_section_absent", severity=SEVERITY_MAJOR,
            layer=_as_str(payload.get("layer")),
            location=_as_str(payload.get("location")),
            record_id=_as_str(payload.get("record_id")), value_raw="",
            reference=_as_str(payload.get("ref")), rel_error=None,
            repairable=False,
            detail=(f"章节 {payload.get('ref')} 不在 082 初稿章节列表中"),
            evidence=ARTIFACT_JSON))
    return issues


# ---------------------------------------------------------------------------
# 12. 统计、约束实测、指纹与整包装配
# ---------------------------------------------------------------------------


def compute_stats(records: Sequence[NumericRecord],
                  initial: Sequence[MetricComparison],
                  final: Sequence[MetricComparison],
                  issues: Sequence[ConsistencyIssue],
                  patches: Sequence[RepairPatch],
                  rounds: Sequence[RepairRound],
                  policy: Policy,
                  upstream_comparison: Mapping[str, Any]) -> dict[str, Any]:
    """统计全部由逐条结论重新计数得到，不接受外部传入的汇总值。"""
    layer_counts = {layer: 0 for layer in LAYERS}
    for record in records:
        if record.layer in layer_counts:
            layer_counts[record.layer] += 1
    usable_records = [record for record in records if record.reading.usable()]
    unverifiable = [record for record in records
                    if not record.reading.usable() or not record.layer]
    metric_total = len(initial)
    complete_total = sum(1 for item in initial if item.complete)
    consistent_total = sum(1 for item in final if item.consistent)
    initial_deviation = sum(item.deviation_total for item in initial)
    initial_conflict = sum(item.conflict_total for item in initial)
    initial_missing_cells = sum(
        1 for item in initial for layer in LAYERS
        if item.cells[layer].missing)
    initial_inconsistent_metrics = sum(
        1 for item in initial if not item.consistent)
    residual_issues = [item for item in issues if item.residual]
    residual_set = residual_issues
    residual_inconsistency = sum(
        1 for item in residual_set if item.code in INCONSISTENCY_CODES)
    residual_severity = {
        SEVERITY_CRITICAL: sum(1 for item in residual_set
                               if item.severity == SEVERITY_CRITICAL),
        SEVERITY_MAJOR: sum(1 for item in residual_set
                            if item.severity == SEVERITY_MAJOR),
        SEVERITY_MINOR: sum(1 for item in residual_set
                            if item.severity == SEVERITY_MINOR),
    }
    residual_author = sum(
        1 for item in residual_set
        if item.code not in INCONSISTENCY_CODES
        and item.severity != SEVERITY_INFO)
    detected = {
        SEVERITY_CRITICAL: sum(1 for item in issues
                               if item.severity == SEVERITY_CRITICAL),
        SEVERITY_MAJOR: sum(1 for item in issues
                            if item.severity == SEVERITY_MAJOR),
        SEVERITY_MINOR: sum(1 for item in issues
                            if item.severity == SEVERITY_MINOR),
        SEVERITY_INFO: sum(1 for item in issues
                           if item.severity == SEVERITY_INFO),
    }
    repairable_target = sum(
        1 for item in issues
        if item.code == "value_deviation" and item.repairable)
    applied = sum(1 for item in patches if item.applied)
    patch_coverage = 1.0 if repairable_target == 0 else round(
        min(1.0, applied / repairable_target), 6)
    initial_rel = [_opt_float(state.get("rel_error"))
                   for comparison in initial
                   for state in comparison.record_states]
    initial_rel = [item for item in initial_rel if item is not None]
    final_rel = [_opt_float(state.get("rel_error"))
                 for comparison in final
                 for state in comparison.record_states]
    final_rel = [item for item in final_rel if item is not None]
    return {
        "metric_total": metric_total,
        "record_total": len(records),
        "usable_record_total": len(usable_records),
        "unverifiable_total": len(unverifiable),
        "layer_record_counts": layer_counts,
        "layer_coverage": round(
            sum(1 for value in layer_counts.values() if value > 0)
            / len(LAYERS), 6),
        "metric_complete_total": complete_total,
        "four_layer_coverage": round(complete_total / metric_total, 6)
        if metric_total else 0.0,
        "initial_deviation_total": initial_deviation,
        "initial_conflict_total": initial_conflict,
        "initial_missing_cell_total": initial_missing_cells,
        "initial_inconsistent_metric_total": initial_inconsistent_metrics,
        "initial_inconsistency_total":
            initial_deviation + initial_conflict + initial_missing_cells,
        "patch_total": len(patches),
        "patch_applied_total": applied,
        "repairable_target_total": repairable_target,
        "patch_coverage": patch_coverage,
        "repair_round_total": len(rounds),
        "residual_inconsistency": residual_inconsistency,
        "residual_critical": residual_severity[SEVERITY_CRITICAL],
        "residual_major": residual_severity[SEVERITY_MAJOR],
        "residual_minor": residual_severity[SEVERITY_MINOR],
        "residual_author_required": residual_author,
        "residual_max_rel_error": _round12(max_or_none(final_rel) or 0.0),
        "final_consistent_metric_total": consistent_total,
        "metric_consistent_rate": round(consistent_total / metric_total, 6)
        if metric_total else 0.0,
        "detected_critical": detected[SEVERITY_CRITICAL],
        "detected_major": detected[SEVERITY_MAJOR],
        "detected_minor": detected[SEVERITY_MINOR],
        "detected_info": detected[SEVERITY_INFO],
        "issue_total": len(issues),
        "resolved_total": sum(1 for item in issues if item.resolved),
        "unit_variant_total": sum(1 for item in issues
                                  if item.code == "unit_variant"),
        "unit_conversion_total": sum(
            1 for record in usable_records
            if abs(float(record.reading.factor) - 1.0) > 1e-12),
        "rel_error_mean": mean_or_zero(initial_rel),
        "rel_error_max": _round12(max_or_none(initial_rel) or 0.0),
        "rel_error_p90": _round12(quantile_nearest_rank(initial_rel, 0.9) or 0.0),
        "upstream_available": bool(upstream_comparison.get("available")),
        "upstream_figure_refs": _as_int(
            upstream_comparison.get("figure_refs"), 0),
        "upstream_table_refs": _as_int(
            upstream_comparison.get("table_refs"), 0),
        "upstream_section_refs": _as_int(
            upstream_comparison.get("section_refs"), 0),
        "upstream_missing_total": (
            len(_as_sequence(upstream_comparison.get("missing_figures")))
            + len(_as_sequence(upstream_comparison.get("missing_tables")))
            + len(_as_sequence(upstream_comparison.get("missing_sections")))),
        "policy_reference_mode": policy.reference_mode,
        "policy_priority": list(policy.priority_layers()),
        "scope": CONSISTENCY_SCOPE,
    }


def _constraint_row(name: str, scope: str, measured: float,
                    lower: float | None, upper: float | None) -> dict[str, Any]:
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


def evaluate_constraints(policy: Policy,
                         stats: Mapping[str, Any]) -> list[dict[str, Any]]:
    """约束实测表：每行都可由 JSON 中的 measured/lower/upper 复算状态。"""
    rows: list[dict[str, Any]] = []
    rows.append(_constraint_row(
        "metric_total", "metrics",
        _as_int(stats.get("metric_total"), 0), policy.min_metrics, None))
    rows.append(_constraint_row(
        "record_total", "records",
        _as_int(stats.get("record_total"), 0), policy.min_records, None))
    rows.append(_constraint_row(
        "four_layer_coverage", "metrics",
        _as_float(stats.get("four_layer_coverage"), 0.0),
        1.0 if policy.require_four_layers else 0.0, 1.0))
    rows.append(_constraint_row(
        "layer_coverage", "records",
        _as_float(stats.get("layer_coverage"), 0.0),
        1.0 if policy.require_four_layers else 0.0, 1.0))
    rows.append(_constraint_row(
        "residual_inconsistency", "repair",
        _as_int(stats.get("residual_inconsistency"), 0),
        0, policy.max_residual_inconsistency))
    rows.append(_constraint_row(
        "unverifiable_total", "records",
        _as_int(stats.get("unverifiable_total"), 0),
        0, policy.max_unverifiable))
    rows.append(_constraint_row(
        "residual_critical", "repair",
        _as_int(stats.get("residual_critical"), 0),
        0, policy.max_residual_critical))
    rows.append(_constraint_row(
        "residual_major", "repair",
        _as_int(stats.get("residual_major"), 0),
        0, policy.max_residual_major))
    rows.append(_constraint_row(
        "residual_author_required", "repair",
        _as_int(stats.get("residual_author_required"), 0),
        0, 0))
    rows.append(_constraint_row(
        "info_issue_total", "issues",
        _as_int(stats.get("detected_info"), 0),
        0, policy.max_info_issues))
    rows.append(_constraint_row(
        "issue_total", "issues",
        _as_int(stats.get("issue_total"), 0),
        0, policy.max_issue_total))
    rows.append(_constraint_row(
        "metric_consistent_rate", "metrics",
        _as_float(stats.get("metric_consistent_rate"), 0.0),
        policy.min_metric_consistent_rate, 1.0))
    rows.append(_constraint_row(
        "patch_coverage", "repair",
        _as_float(stats.get("patch_coverage"), 0.0),
        policy.min_patch_coverage, 1.0))
    rows.append(_constraint_row(
        "residual_max_rel_error", "repair",
        _as_float(stats.get("residual_max_rel_error"), 0.0),
        0.0, policy.critical_rel))
    return rows


def _fingerprint_payload(manuscript: Mapping[str, Any], policy: Policy,
                         records: Sequence[NumericRecord],
                         initial: Sequence[MetricComparison],
                         final: Sequence[MetricComparison],
                         issues: Sequence[ConsistencyIssue],
                         patches: Sequence[RepairPatch],
                         rounds: Sequence[RepairRound],
                         stats: Mapping[str, Any],
                         upstream: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "manuscript": {
            "title": _as_str(manuscript.get("title")),
            "venue": _as_str(manuscript.get("venue")),
            "language": _as_str(manuscript.get("language")),
            "version": _as_str(manuscript.get("version")),
            "draft_ref": _as_str(manuscript.get("draft_ref")),
        },
        "policy": policy.to_dict(),
        "records": [
            {"record_id": item.record_id, "metric_key": item.metric_key,
             "layer": item.layer, "value_raw": item.value_raw,
             "unit_raw": item.unit_raw,
             "base_low": item.base_low(), "base_high": item.base_high()}
            for item in records
        ],
        "metrics": [
            {"metric_key": item.metric_key,
             "reference": {key: item.reference.get(key)
                           for key in ("basis", "layer", "mid", "low",
                                       "high", "dimension", "record_count")},
             "consistent": item.consistent,
             "complete": item.complete,
             "deviation_total": item.deviation_total,
             "conflict_total": item.conflict_total}
            for item in initial
        ],
        "metrics_final": [
            {"metric_key": item.metric_key,
             "reference_mid": item.reference.get("mid"),
             "consistent": item.consistent,
             "deviation_total": item.deviation_total,
             "conflict_total": item.conflict_total}
            for item in final
        ],
        "issues": [
            {"issue_id": item.issue_id, "code": item.code,
             "severity": item.severity, "record_id": item.record_id,
             "resolved": item.resolved}
            for item in issues
        ],
        "patches": [
            {"repair_id": item.repair_id, "record_id": item.record_id,
             "suggested_display": item.suggested_display,
             "suggested_unit": item.suggested_unit,
             "applied": item.applied}
            for item in patches
        ],
        "rounds": [
            {"round_no": item.round_no,
             "before_residual": item.before_residual,
             "after_residual": item.after_residual,
             "applied_count": item.applied_count}
            for item in rounds
        ],
        "stats": dict(stats),
        "upstream_sha256": _as_str(upstream.get("sha256")),
        "upstream_available": bool(upstream.get("available")),
        "consistency_scope": CONSISTENCY_SCOPE,
    }


def assert_residual_alignment(final: Sequence[MetricComparison],
                              issues: Sequence[ConsistencyIssue]) -> None:
    """残余问题与最终比对结果必须双向对齐，否则是程序自身不自洽。"""
    residual_records = {(item.record_id, item.code)
                        for item in issues if item.residual}
    record_codes = ("value_deviation", "unit_incompatible", "value_unparsable",
                    "value_missing", "reference_missing",
                    "record_layer_unknown")
    for comparison in final:
        for state in comparison.record_states:
            if bool(state.get("consistent")):
                continue
            record_id = _as_str(state.get("record_id"))
            if not any((record_id, code) in residual_records
                       for code in record_codes):
                raise ReportBuildError(
                    f"记录 {record_id} 在最终结果中仍不一致，"
                    "但残余问题清单里没有对应条目")
    inconsistent_records = {
        _as_str(state.get("record_id"))
        for comparison in final for state in comparison.record_states
        if not bool(state.get("consistent"))
    }
    for item in issues:
        if not item.residual or item.code not in record_codes:
            continue
        if item.code == "record_layer_unknown":
            if item.record_id not in inconsistent_records:
                raise ReportBuildError(
                    f"残余问题 {item.issue_id} 指向的记录已不在最终结果中")
            continue
        if item.record_id not in inconsistent_records:
            raise ReportBuildError(
                f"残余问题 {item.issue_id}（{item.code}）指向的记录 "
                f"{item.record_id} 在最终结果中已一致，"
                "残余标记与复检结果矛盾")
    cells = {(item.metric_key, layer): item.cells[layer]
             for item in final for layer in LAYERS}
    for item in issues:
        if not item.residual:
            continue
        if item.code == "within_layer_conflict":
            cell = cells.get((item.metric_key, item.layer))
            if cell is None or not cell.conflict:
                raise ReportBuildError(
                    f"残余层内冲突 {item.issue_id} 在最终结果中已不存在")
        if item.code == "cell_missing":
            cell = cells.get((item.metric_key, item.layer))
            if cell is None or cell.usable_count > 0:
                raise ReportBuildError(
                    f"残余缺层问题 {item.issue_id} 在最终结果中已补齐")
    for comparison in final:
        for layer in LAYERS:
            cell = comparison.cells[layer]
            if not cell.conflict:
                continue
            if not any(item.residual and item.code == "within_layer_conflict"
                       and item.metric_key == comparison.metric_key
                       and item.layer == layer for item in issues):
                raise ReportBuildError(
                    f"{comparison.metric_key}/{layer} 最终仍有层内冲突，"
                    "但残余问题清单缺失该项")


def build_report(parsed: ParsedInput, upstream_state: Mapping[str, Any], *,
                 mode: str, generated_at: str) -> ConsistencyReport:
    """纯函数：解析结果 + 上游状态 → 一致性整包（不读写文件）。"""
    policy = parsed.policy
    policy.validate()
    records = list(parsed.records)
    initial = analyze_records(records, policy)
    if len(initial) != len(parsed.metric_keys()):
        raise ReportBuildError(
            f"指标比对 {len(initial)} 个，与输入指标 "
            f"{len(parsed.metric_keys())} 个不一致")
    if sum(len(item.record_states) for item in initial) != len(records):
        raise ReportBuildError("逐记录判定数与记录总数不一致")
    issues: list[ConsistencyIssue] = collect_issues(initial, records, policy)
    upstream_comparison = compare_upstream(upstream_state, records)
    issues.extend(upstream_issues(upstream_state, upstream_comparison))
    issues.sort(key=lambda item: item.sort_key())

    repaired, rounds, patches, residual_count = run_repair_loop(records, policy)
    final = analyze_records(repaired, policy)
    resolve_issues(issues, final, policy)
    residual_issues = [item for item in issues if item.residual]
    unresolved_ids = unique_preserving_order(
        item.issue_id for item in residual_issues)
    if residual_count > 0 and not unresolved_ids:
        raise ReportBuildError(
            f"修复循环报告残余 {residual_count} 项，但问题清单无残余条目")
    residual = {
        "inconsistency": sum(1 for item in residual_issues
                             if item.code in INCONSISTENCY_CODES),
        "critical": sum(1 for item in residual_issues
                        if item.severity == SEVERITY_CRITICAL),
        "major": sum(1 for item in residual_issues
                     if item.severity == SEVERITY_MAJOR),
        "minor": sum(1 for item in residual_issues
                     if item.severity == SEVERITY_MINOR),
        "author_required": sum(
            1 for item in residual_issues
            if item.code not in INCONSISTENCY_CODES
            and item.severity != SEVERITY_INFO),
        "unverifiable": sum(1 for item in records
                            if not item.reading.usable() or not item.layer),
        "patches_applied": sum(1 for item in patches if item.applied),
        "records_changed": len({item.record_id for item in patches
                                if item.applied}),
        "rounds": len(rounds),
        "max_rel_error": _round12(
            max_or_none([_opt_float(state.get("rel_error"))
                         for comparison in final
                         for state in comparison.record_states
                         if _opt_float(state.get("rel_error")) is not None])
            or 0.0),
        "converged": bool(residual_count == 0),
        "unresolved_issue_ids": unresolved_ids,
    }
    assert_residual_alignment(final, issues)
    stats = compute_stats(repaired, initial, final, issues, patches, rounds,
                          policy, upstream_comparison)
    constraints = evaluate_constraints(policy, stats)
    stats["constraint_total"] = len(constraints)
    stats["constraint_failed"] = sum(1 for row in constraints
                                     if not row.get("ok"))
    payload = _fingerprint_payload(parsed.manuscript, policy, repaired,
                                   initial, final, issues, patches, rounds,
                                   stats, upstream_state)
    fingerprint = sha256_obj(payload)
    return ConsistencyReport(
        manuscript=dict(parsed.manuscript),
        policy=policy,
        records=repaired,
        records_initial=records,
        metrics_initial=initial,
        metrics_final=final,
        issues=issues,
        patches=patches,
        rounds=rounds,
        residual=residual,
        stats=stats,
        constraint_rows=constraints,
        upstream={"state": dict(upstream_state),
                  "comparison": dict(upstream_comparison)},
        mode=mode,
        generated_at=generated_at,
        fingerprint=fingerprint,
        fingerprint_payload=payload,
    )


# ---------------------------------------------------------------------------
# 13. 渲染：逐条记录、四层矩阵、问题清单、补丁清单、Markdown 报告
# ---------------------------------------------------------------------------


def record_rows(bundle: ConsistencyReport) -> list[dict[str, Any]]:
    """逐条记录明细（一行一条记录），字段与 RECORD_FIELDS 一致。"""
    rows: list[dict[str, Any]] = []
    for item in bundle.records:
        rows.append({
            "record_id": item.record_id,
            "metric_key": item.metric_key,
            "metric_label": item.metric_label,
            "layer": item.layer,
            "location": item.location,
            "section": item.section,
            "value_raw": item.value_raw,
            "unit_raw": item.unit_raw,
            "kind": item.reading.kind,
            "value": "" if item.reading.value is None
            else f"{item.reading.value:.9g}",
            "low": "" if item.reading.low is None
            else f"{item.reading.low:.9g}",
            "high": "" if item.reading.high is None
            else f"{item.reading.high:.9g}",
            "decimals": item.reading.decimals,
            "unit": item.reading.unit,
            "dimension": item.reading.dimension,
            "factor": f"{item.reading.factor:.9g}",
            "base_low": "" if item.base_low() is None
            else f"{item.base_low():.9g}",
            "base_high": "" if item.base_high() is None
            else f"{item.base_high():.9g}",
            "parse_codes": "；".join(item.reading.codes),
        })
    return rows


def matrix_rows(bundle: ConsistencyReport) -> list[dict[str, Any]]:
    """四层数值矩阵：指标 × 层，一行一个单元格（初始状态，便于定位问题）。"""
    rows: list[dict[str, Any]] = []
    for comparison in bundle.metrics_initial:
        for layer in LAYERS:
            cell = comparison.cells[layer]
            rows.append({
                "metric_key": comparison.metric_key,
                "metric_label": comparison.metric_label,
                "layer": layer,
                "layer_label": LAYER_LABELS[layer],
                "record_count": len(cell.record_ids),
                "units": "；".join(cell.units),
                "value_display": cell.value_display,
                "base_low": format_number(
                    min(cell.base_lows), 9) if cell.base_lows else "",
                "base_high": format_number(
                    max(cell.base_highs), 9) if cell.base_highs else "",
                "distance_to_reference": format_number(
                    cell.distance_to_reference, 6),
                "rel_error": format_number(cell.rel_error, 6),
                "consistent": 1 if cell.consistent else 0,
                "within_layer_conflict": 1 if cell.conflict else 0,
                "conflict_pair": "；".join(cell.conflict_pair),
                "missing": 1 if cell.missing else 0,
                "locations": "；".join(cell.locations),
            })
    return rows


def issue_rows(bundle: ConsistencyReport) -> list[dict[str, Any]]:
    return [item.to_dict() for item in bundle.issues]


def patch_rows(bundle: ConsistencyReport) -> list[dict[str, Any]]:
    return [item.to_dict() for item in bundle.patches]


def _issue_table(issues: Sequence[ConsistencyIssue]) -> str:
    return io.markdown_table(
        ["ID", "指标", "层", "位置", "代码", "严重度", "原值", "参考值",
         "相对误差", "已消解", "说明"],
        [[item.issue_id, item.metric_label, item.layer_label(),
          item.location or "—", item.code,
          SEVERITY_LABELS.get(item.severity, item.severity),
          item.value_raw or "—", item.reference_display or "—",
          "" if item.rel_error is None else f"{item.rel_error:.6f}",
          "是" if item.resolved else "否", item.detail]
         for item in issues])


def _patch_table(patches: Sequence[RepairPatch]) -> str:
    return io.markdown_table(
        ["补丁", "指标", "层", "位置", "原值", "建议值", "单位", "轮次",
         "已应用", "应用后残余", "理由"],
        [[item.repair_id, item.metric_key, LAYER_LABELS.get(item.layer,
                                                            item.layer),
          item.location or "—", item.old_display, item.suggested_display,
          item.suggested_unit, item.round_no,
          "是" if item.applied else "否", item.residual_after, item.reason]
         for item in patches])


def _constraint_table(rows: Sequence[Mapping[str, Any]]) -> str:
    return io.markdown_table(
        ["约束", "范围", "下界", "上界", "实测", "状态"],
        [[row.get("constraint"), row.get("scope"),
          "" if row.get("lower") is None else row.get("lower"),
          "" if row.get("upper") is None else row.get("upper"),
          row.get("measured"),
          "通过" if row.get("ok") else row.get("status")]
         for row in rows])


def render_markdown(bundle: ConsistencyReport, ctx: Any | None = None) -> str:
    """人读报告：分节 + 三段机器可复读标记；不生成任何新的研究句子。"""
    policy = bundle.policy
    stats = bundle.stats
    upstream_state = _as_mapping(bundle.upstream.get("state"))
    comparison = _as_mapping(bundle.upstream.get("comparison"))
    lines: list[str] = []

    def add(text: str = "") -> None:
        lines.append(text)

    add("# 步骤 085 · 正文—表—图—摘要数字一致性报告（internal_consistency）")
    add()
    add("> 规格来源：`steps_data.py` num=85"
        "（职责：检查正文数字与表格/图一致）。")
    add("> 本文件由 `s085_internal_consistency.py` 依据研究者录入的四层数值记录"
        "计算生成；程序不新增研究结论，也不修改原稿。")
    add(f"> 核查口径：`{CONSISTENCY_SCOPE}`；{SCOPE_STATEMENT}。")
    add(f"> 修复口径：{REPAIR_STATEMENT}。")
    if bundle.mode == "selftest":
        add(f"> 材料性质：{SELFTEST_NOTICE}（自检产物，不是研究证据）。")
    else:
        add("> 材料性质：研究者录入的四层数值记录；结论须作者复核。")
    title = _as_str(bundle.manuscript.get("title"))
    if title:
        add(f"> 稿件题名：{title}")
    draft_ref = _as_str(bundle.manuscript.get("draft_ref"))
    if draft_ref:
        add(f"> 初稿引用：{draft_ref}")
    add(f"> 核查指纹（SHA-256 前 16 位）：`{bundle.fingerprint[:16]}`")
    add()

    add("## 1. 概览")
    add()
    add(io.markdown_table(
        ["项目", "值"],
        [["指标数", stats["metric_total"]],
         ["数值记录数", stats["record_total"]],
         ["可解析记录", stats["usable_record_total"]],
         ["无法核验记录", stats["unverifiable_total"]],
         ["四层齐全指标", f"{stats['metric_complete_total']}/"
                          f"{stats['metric_total']}"],
         ["初始不一致记录", stats["initial_deviation_total"]],
         ["初始层内冲突", stats["initial_conflict_total"]],
         ["修复补丁", f"{stats['patch_applied_total']}/"
                      f"{stats['patch_total']}"],
         ["修复轮次", stats["repair_round_total"]],
         ["残余不一致", stats["residual_inconsistency"]],
         ["四层一致指标", f"{stats['final_consistent_metric_total']}/"
                          f"{stats['metric_total']}"],
         ["问题项（阻断/重要/轻微/提示）",
          f"{stats['detected_critical']}/{stats['detected_major']}/"
          f"{stats['detected_minor']}/{stats['detected_info']}"]]))
    add()

    add("## 2. 口径与策略")
    add()
    add(io.markdown_table(
        ["参数", "值"],
        [["相对容差 tol_rel", policy.tol_rel],
         ["轻微/重要分界 major_rel", policy.major_rel],
         ["重要/阻断分界 critical_rel", policy.critical_rel],
         ["参考口径", policy.reference_mode],
         ["参考层优先级",
          " > ".join(LAYER_LABELS[layer] for layer in policy.priority)],
         ["要求四层齐全", "是" if policy.require_four_layers else "否"],
         ["最大修复轮次", policy.max_repair_rounds]]))
    add()
    add(REFERENCE_STATEMENT)
    add()

    add("## 3. 四层数值矩阵（初始状态）")
    add()
    add("同一指标的每一行是一个层；`可解析` 表示能参与比对的记录条数，"
        "`缺层` 表示该层没有可用数值。")
    add()
    add(MD_MATRIX_BEGIN)
    add(io.markdown_table(
        ["指标", "层", "记录数", "单位", "数值", "参考距离", "相对误差",
         "一致", "层内冲突", "缺层"],
        [[f"{comparison_item.metric_label}（{comparison_item.metric_key}）",
          LAYER_LABELS[layer],
          len(comparison_item.cells[layer].record_ids),
          "；".join(comparison_item.cells[layer].units) or "—",
          comparison_item.cells[layer].value_display or "—",
          format_number(comparison_item.cells[layer].distance_to_reference, 6)
          or "—",
          format_number(comparison_item.cells[layer].rel_error, 6) or "—",
          "是" if comparison_item.cells[layer].consistent else "否",
          "是" if comparison_item.cells[layer].conflict else "否",
          "是" if comparison_item.cells[layer].missing else "否"]
         for comparison_item in bundle.metrics_initial
         for layer in LAYERS]))
    add(MD_MATRIX_END)
    add()

    add("## 4. 指标级比对（参考值与结论）")
    add()
    add(io.markdown_table(
        ["指标", "参考层", "参考值", "参考口径", "参与记录", "偏差记录",
         "层内冲突", "四层齐全", "结论"],
        [[f"{item.metric_label}（{item.metric_key}）",
          LAYER_LABELS.get(_as_str(item.reference.get("layer")), "全量中位数"),
          item.reference_display() or "—",
          item.reference.get("basis"),
          item.reference.get("record_count"),
          item.deviation_total, item.conflict_total,
          "是" if item.complete else "否",
          "一致" if item.consistent else "不一致"]
         for item in bundle.metrics_initial]))
    add()

    add("## 5. 问题清单（含需作者处理项）")
    add()
    add(f"共 {len(bundle.issues)} 项：阻断 {stats['detected_critical']}、"
        f"重要 {stats['detected_major']}、轻微 {stats['detected_minor']}、"
        f"提示 {stats['detected_info']}；"
        f"其中已消解 {stats['resolved_total']} 项，"
        f"残余 {stats['residual_inconsistency']} 项。")
    add()
    add(MD_ISSUES_BEGIN)
    add(_issue_table(bundle.issues))
    add(MD_ISSUES_END)
    add()

    add("## 6. 修复补丁与逐轮复检")
    add()
    add("补丁只在内存副本上应用；`应用后残余` 是该轮结束时的残余项计数，"
        "不是原稿状态。")
    add()
    add(MD_REPAIRS_BEGIN)
    if bundle.patches:
        add(_patch_table(bundle.patches))
    else:
        add("本次不需要生成补丁（初始即无偏差）。")
    add(MD_REPAIRS_END)
    add()
    if bundle.rounds:
        add(io.markdown_table(
            ["轮次", "修前残余", "应用补丁", "修后残余", "补丁指纹"],
            [[item.round_no, item.before_residual, item.applied_count,
              item.after_residual, item.fingerprint]
             for item in bundle.rounds]))
    else:
        add("未发生修复轮次。")
    add()

    add("## 7. 影子复检后的最终状态")
    add()
    add(io.markdown_table(
        ["指标", "参考值", "偏差记录", "层内冲突", "结论"],
        [[f"{item.metric_label}（{item.metric_key}）",
          item.reference_display() or "—",
          item.deviation_total, item.conflict_total,
          "一致" if item.consistent else "不一致"]
         for item in bundle.metrics_final]))
    add()
    add(f"残余不一致 {stats['residual_inconsistency']} 项；"
        f"残余最大相对误差 "
        f"{format_number(stats['residual_max_rel_error'], 6)}。")
    unresolved = _as_sequence(bundle.residual.get("unresolved_issue_ids"))
    if unresolved:
        add()
        add("仍未消解的问题：" + "；".join(_as_str(item) for item in unresolved))
        add("这些项多属跨量纲、数值不可解析或缺层，需作者补数据后重跑。")
    add()

    add("## 8. 约束实测（可逐行复算）")
    add()
    add(_constraint_table(bundle.constraint_rows))
    add(f"约束 {len(bundle.constraint_rows)} 项，未通过 "
        f"{stats['constraint_failed']} 项。")
    add()

    add("## 9. 上游 082 对照与数据来源")
    add()
    if upstream_state.get("available"):
        add(io.markdown_table(
            ["项目", "值"],
            [["上游步骤", f"{UPSTREAM_STEP:03d} {UPSTREAM_LABEL}"],
             ["主产物", _as_str(upstream_state.get("main_artifact"))],
             ["初稿清单", _as_str(upstream_state.get("path"))],
             ["SHA-256", _as_str(upstream_state.get("sha256"))],
             ["章节", "、".join(_as_sequence(upstream_state.get("sections")))],
             ["图目录", "、".join(_as_sequence(upstream_state.get("figures")))],
             ["表目录", "、".join(_as_sequence(upstream_state.get("tables")))],
             ["图号引用 / 缺失",
              f"{comparison.get('figure_refs', 0)} / "
              f"{len(_as_sequence(comparison.get('missing_figures')))}"],
             ["表号引用 / 缺失",
              f"{comparison.get('table_refs', 0)} / "
              f"{len(_as_sequence(comparison.get('missing_tables')))}"],
             ["章节引用 / 缺失",
              f"{comparison.get('section_refs', 0)} / "
              f"{len(_as_sequence(comparison.get('missing_sections')))}"]]))
    else:
        add(f"- 082 初稿不可用："
            f"{_as_str(upstream_state.get('reason')) or '未读取'}")
        add("- 上游缺失不影响本步数值比对，但“与初稿图/表/章节对照”一项按不可用"
            "记录，报告不声明已完成该对照。")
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

    add("## 10. 口径与局限（如实写出）")
    add()
    add("- 只比对数值，不判断数值背后的科学含义；指标是否合适、结论是否成立"
        "都不在本步范围。")
    add("- 容差由打印小数位与相对阈值共同决定：保留位少的数容差自然更大，"
        "因此“91.2% 与 91%”判一致，而“91.2% 与 91.4%”不会放过。")
    add("- 参考值取表格优先的中位数；若表格本身抄错，所有层都会被拉向错误值，"
        "报告只能保证“相互一致”，不能保证“与真实测量一致”。")
    add("- 单位换算只覆盖本文件登记的量纲（比例/计数/时间/长度/质量）；"
        "复合单位（如 mg/mL）按未知单位处理，只与完全相同的写法可比。")
    add("- 修复建议是数值替换建议，不含措辞改写；采纳后需作者通读上下文，"
        "确认语义仍然正确。")
    add("- 图数据依赖研究者录入的数值标注；程序不读取图像像素，"
        "也不会从图片反推数字。")
    add()

    add("## 11. 复现命令")
    add()
    add("```bash")
    add("python -m research_agent run 085 --selftest")
    add("python 085_internal_consistency/s085_internal_consistency.py --self-test")
    add("```")
    add()
    text = "\n".join(lines)
    blocks = parse_markdown_blocks(text)
    if not blocks["matrix"] or not blocks["issues"] or not blocks["repairs"]:
        raise RenderError("报告缺少矩阵/问题/补丁机器段落，拒绝写出不完整产物")
    return text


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
    """取回矩阵/问题/补丁三段，供验收独立复算（不依赖内存对象）。"""
    return {
        "matrix": _extract_block(markdown, MD_MATRIX_BEGIN, MD_MATRIX_END),
        "issues": _extract_block(markdown, MD_ISSUES_BEGIN, MD_ISSUES_END),
        "repairs": _extract_block(markdown, MD_REPAIRS_BEGIN, MD_REPAIRS_END),
    }


# ---------------------------------------------------------------------------
# 14. 产物载荷：主 JSON、自测记录、核验记录与盘上复核
# ---------------------------------------------------------------------------


def render_payload(bundle: ConsistencyReport, ctx: Any | None = None) -> dict[str, Any]:
    payload = bundle.to_dict()
    origins = list(getattr(ctx, "data_origins", []) or []) if ctx else []
    payload["provenance"] = {
        "input_name": INPUT_NAME,
        "mode": bundle.mode,
        "data_origins": origins,
        "toolchain": ["G6 writing.consistency", "K2 verify.text_consistency",
                      "K3 verify.figure_audit"],
    }
    payload["technical_summary"] = {
        "record_rows": record_rows(bundle),
        "matrix_rows": matrix_rows(bundle),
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


def verify_artifacts(store: Any, bundle: ConsistencyReport) -> dict[str, Any]:
    """从盘上产物重新解析，核对与内存结果是否一致（不复用内存对象）。"""
    record: dict[str, Any] = {
        "json_readable": False,
        "markdown_readable": False,
        "issues_csv_readable": False,
        "repairs_csv_readable": False,
        "matrix_csv_readable": False,
        "fingerprint_matches": False,
        "record_count_matches": False,
        "metric_count_matches": False,
        "issue_rows_match": False,
        "patch_rows_match": False,
        "matrix_rows_match": False,
        "markdown_blocks_present": False,
        "markdown_has_all_metrics": False,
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
    record["record_count_matches"] = (
        len(_as_sequence(data.get("records"))) == len(bundle.records))
    record["metric_count_matches"] = (
        len(_as_sequence(data.get("metrics"))) == len(bundle.metrics_initial))
    markdown = ""
    try:
        markdown = store.read_text(ARTIFACT_MD)
        record["markdown_readable"] = True
    except (FileNotFoundError, OSError, UnicodeDecodeError) as exc:
        record["markdown_error"] = f"{type(exc).__name__}: {exc}"
    blocks = parse_markdown_blocks(markdown)
    record["markdown_blocks_present"] = bool(
        blocks["matrix"] and blocks["issues"] and blocks["repairs"])
    record["markdown_has_all_metrics"] = bool(blocks["matrix"]) and all(
        item.metric_label in blocks["matrix"] for item in bundle.metrics_initial)
    try:
        issue_csv = io.read_csv(store.resolve(ARTIFACT_ISSUES))
        record["issues_csv_readable"] = True
        record["issue_rows_match"] = (
            len(issue_csv) == len(bundle.issues)
            and all(row.get("issue_id") == item.issue_id
                    and row.get("code") == item.code
                    and row.get("resolved") in (
                        "1", "0", "", None)
                    for row, item in zip(issue_csv, bundle.issues)))
    except (FileNotFoundError, OSError, ValueError) as exc:
        record["issues_error"] = f"{type(exc).__name__}: {exc}"
    try:
        repair_csv = io.read_csv(store.resolve(ARTIFACT_REPAIRS))
        record["repairs_csv_readable"] = True
        record["patch_rows_match"] = (
            len(repair_csv) == len(bundle.patches)
            and all(row.get("repair_id") == item.repair_id
                    and row.get("record_id") == item.record_id
                    for row, item in zip(repair_csv, bundle.patches)))
    except (FileNotFoundError, OSError, ValueError) as exc:
        record["repairs_error"] = f"{type(exc).__name__}: {exc}"
    try:
        matrix_csv = io.read_csv(store.resolve(ARTIFACT_MATRIX))
        record["matrix_csv_readable"] = True
        record["matrix_rows_match"] = (
            len(matrix_csv) == len(bundle.metrics_initial) * len(LAYERS)
            and all(row.get("layer") in LAYERS for row in matrix_csv))
    except (FileNotFoundError, OSError, ValueError) as exc:
        record["matrix_error"] = f"{type(exc).__name__}: {exc}"
    return record


def render_verification_payload(bundle: ConsistencyReport, ctx: Any,
                                artifact_records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any],
                                ) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "mode": ctx.mode,
        "generated_at": io.utc_now_iso(),
        "consistency_scope": CONSISTENCY_SCOPE,
        "scope_statement": SCOPE_STATEMENT,
        "repair_statement": REPAIR_STATEMENT,
        "network_checked": False,
        "requires_human": False,
        "artifacts": [dict(item) for item in artifact_records],
        "recomputed_from_artifacts": dict(recomputed),
        "summary": {
            "metric_total": bundle.stats["metric_total"],
            "record_total": bundle.stats["record_total"],
            "four_layer_coverage": bundle.stats["four_layer_coverage"],
            "initial_inconsistency_total":
                bundle.stats["initial_inconsistency_total"],
            "patch_applied_total": bundle.stats["patch_applied_total"],
            "repair_round_total": bundle.stats["repair_round_total"],
            "residual_inconsistency":
                bundle.stats["residual_inconsistency"],
            "metric_consistent_rate":
                bundle.stats["metric_consistent_rate"],
            "issue_total": bundle.stats["issue_total"],
            "constraint_failed": bundle.stats["constraint_failed"],
        },
        "upstream": bundle.upstream,
        "fingerprint": bundle.fingerprint,
    }


# ---------------------------------------------------------------------------
# 15. 输入装载（必需输入；上游 082 为可选）
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    data = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(data, Mapping):
        raise ConsistencySchemaError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，收到 {type(data).__name__}")
    return dict(data)


# ---------------------------------------------------------------------------
# 16. 内嵌自测夹具（合成材料，仅用于验证代码路径）与自测
# ---------------------------------------------------------------------------


def _selftest_payload() -> dict[str, Any]:
    """构造自检输入：6 个指标 × 四层 = 25 条记录（全部为合成材料）。

    设计意图（每条都覆盖一个真实分支）：
      * 指标 1：正文/摘要按 2 位小数打印，与表格 3 位小数落在打印精度余量内；
      * 指标 2：正文多写了 0.2 个百分点（轻微偏差，需补丁修正）；
      * 指标 3：图用"千"为单位、正文用千分位逗号，验证单位换算与去千分位；
      * 指标 4：正文把 0.82 s 写成 0.95 s（阻断级偏差，需补丁修正）；
      * 指标 5：图用 μg、表用 mg，验证质量单位换算；
      * 指标 6：正文两处 76.8% 与 77.4% 自相矛盾（层内冲突 + 偏差）。
    """
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "manuscript": {
            "title": "合成自检：四层数字一致性输入",
            "venue": "自检用虚拟刊物",
            "language": "zh",
            "version": "v1",
            "draft_ref": "082_full_draft_v1/outputs/082_draft_v1.pdf",
        },
        "policy": {
            "tol_abs": 1e-09,
            "tol_rel": 0.001,
            "major_rel": 0.01,
            "critical_rel": 0.05,
            "rel_floor": 1e-09,
            "reference_mode": "priority",
            "priority": ["table", "figure", "body", "abstract"],
            "require_four_layers": True,
            "max_repair_rounds": 6,
            "max_residual_inconsistency": 0,
            "max_unverifiable": 0,
            "max_residual_critical": 0,
            "max_residual_major": 0,
            "max_info_issues": 24,
            "max_issue_total": 80,
            "min_metrics": 1,
            "min_records": 4,
            "min_metric_consistent_rate": 1.0,
            "min_patch_coverage": 1.0,
        },
        "metric_aliases": {"分割重合": "overlap_index"},
        "records": [
            {
                "record_id": "r01", "metric": "overlap_index",
                "metric_label": "分割重合指标", "layer": "table",
                "value": "0.841", "unit": "ratio",
                "location": "Tab1 第2行 第3列", "section": "results",
                "context": "表格给出的重合指标",
            },
            {
                "record_id": "r02", "metric": "overlap_index",
                "metric_label": "分割重合指标", "layer": "figure",
                "value": "0.841", "unit": "ratio",
                "location": "Fig1 柱A 标注", "section": "results",
                "context": "柱状图标注值",
            },
            {
                "record_id": "r03", "metric": "overlap_index",
                "metric_label": "分割重合指标", "layer": "body",
                "value": "0.84", "unit": "ratio",
                "location": "正文 results 节 第2段", "section": "results",
                "context": "结果段复述",
            },
            {
                "record_id": "r04", "metric": "overlap_index",
                "metric_label": "分割重合指标", "layer": "abstract",
                "value": "0.84", "unit": "ratio",
                "location": "摘要 第4句", "section": "abstract",
                "context": "摘要复述",
            },
            {
                "record_id": "r05", "metric": "sensitivity_index",
                "metric_label": "灵敏度指标", "layer": "table",
                "value": "91.2%", "unit": "percent",
                "location": "Tab1 第3行 第3列", "section": "results",
                "context": "表格给出的灵敏度",
            },
            {
                "record_id": "r06", "metric": "sensitivity_index",
                "metric_label": "灵敏度指标", "layer": "figure",
                "value": "91.2%", "unit": "percent",
                "location": "Fig1 柱B 标注", "section": "results",
                "context": "柱状图标注值",
            },
            {
                "record_id": "r07", "metric": "sensitivity_index",
                "metric_label": "灵敏度指标", "layer": "body",
                "value": "91.4%", "unit": "percent",
                "location": "正文 results 节 第3段", "section": "results",
                "context": "结果段复述（与表格差 0.2 个百分点）",
            },
            {
                "record_id": "r08", "metric": "sensitivity_index",
                "metric_label": "灵敏度指标", "layer": "abstract",
                "value": "91.2%", "unit": "percent",
                "location": "摘要 第5句", "section": "abstract",
                "context": "摘要复述",
            },
            {
                "record_id": "r09", "metric": "case_count",
                "metric_label": "纳入例数", "layer": "table",
                "value": "1240", "unit": "count",
                "location": "Tab2 合计行", "section": "results",
                "context": "表格合计",
            },
            {
                "record_id": "r10", "metric": "case_count",
                "metric_label": "纳入例数", "layer": "figure",
                "value": "1.24", "unit": "千",
                "location": "Fig2 柱A 标注", "section": "results",
                "context": "柱状图以千为单位标注",
            },
            {
                "record_id": "r11", "metric": "case_count",
                "metric_label": "纳入例数", "layer": "body",
                "value": "1,240", "unit": "count",
                "location": "正文 results 节 第1段", "section": "results",
                "context": "结果段带千分位逗号",
            },
            {
                "record_id": "r12", "metric": "case_count",
                "metric_label": "纳入例数", "layer": "abstract",
                "value": "1240", "unit": "count",
                "location": "摘要 第2句", "section": "abstract",
                "context": "摘要复述",
            },
            {
                "record_id": "r13", "metric": "processing_time",
                "metric_label": "单例处理耗时", "layer": "table",
                "value": "820", "unit": "ms",
                "location": "Tab2 第2行 第2列", "section": "results",
                "context": "表格以毫秒给出",
            },
            {
                "record_id": "r14", "metric": "processing_time",
                "metric_label": "单例处理耗时", "layer": "figure",
                "value": "0.82", "unit": "s",
                "location": "Fig2 柱B 标注", "section": "results",
                "context": "柱状图以秒标注",
            },
            {
                "record_id": "r15", "metric": "processing_time",
                "metric_label": "单例处理耗时", "layer": "body",
                "value": "0.95", "unit": "s",
                "location": "正文 results 节 第4段", "section": "results",
                "context": "结果段复述（与表格差 0.13 s）",
            },
            {
                "record_id": "r16", "metric": "processing_time",
                "metric_label": "单例处理耗时", "layer": "abstract",
                "value": "0.82", "unit": "s",
                "location": "摘要 第6句", "section": "abstract",
                "context": "摘要复述",
            },
            {
                "record_id": "r17", "metric": "dose_level",
                "metric_label": "给药剂量", "layer": "table",
                "value": "12.5", "unit": "mg",
                "location": "Tab2 第3行 第2列", "section": "results",
                "context": "表格以毫克给出",
            },
            {
                "record_id": "r18", "metric": "dose_level",
                "metric_label": "给药剂量", "layer": "figure",
                "value": "12500", "unit": "μg",
                "location": "Fig2 柱C 标注", "section": "results",
                "context": "柱状图以微克标注",
            },
            {
                "record_id": "r19", "metric": "dose_level",
                "metric_label": "给药剂量", "layer": "body",
                "value": "12.5", "unit": "mg",
                "location": "正文 methods 节 第2段", "section": "methods",
                "context": "方法段复述",
            },
            {
                "record_id": "r20", "metric": "dose_level",
                "metric_label": "给药剂量", "layer": "abstract",
                "value": "12.5", "unit": "mg",
                "location": "摘要 第7句", "section": "abstract",
                "context": "摘要复述",
            },
            {
                "record_id": "r21", "metric": "specificity_index",
                "metric_label": "特异度指标", "layer": "table",
                "value": "76.8%", "unit": "percent",
                "location": "Tab1 第4行 第3列", "section": "results",
                "context": "表格给出的特异度",
            },
            {
                "record_id": "r22", "metric": "specificity_index",
                "metric_label": "特异度指标", "layer": "figure",
                "value": "76.8%", "unit": "percent",
                "location": "Fig1 柱C 标注", "section": "results",
                "context": "柱状图标注值",
            },
            {
                "record_id": "r23", "metric": "specificity_index",
                "metric_label": "特异度指标", "layer": "body",
                "value": "76.8%", "unit": "percent",
                "location": "正文 results 节 第5段", "section": "results",
                "context": "结果段第一次复述",
            },
            {
                "record_id": "r24", "metric": "specificity_index",
                "metric_label": "特异度指标", "layer": "body",
                "value": "77.4%", "unit": "percent",
                "location": "正文 results 节 第6段", "section": "results",
                "context": "结果段第二次复述（与同层另一处矛盾）",
            },
            {
                "record_id": "r25", "metric": "specificity_index",
                "metric_label": "特异度指标", "layer": "abstract",
                "value": "76.8%", "unit": "percent",
                "location": "摘要 第8句", "section": "abstract",
                "context": "摘要复述",
            },
        ],
    }


def _upstream_state_available() -> dict[str, Any]:
    """自测用的上游状态：合成 082 章节/图/表目录（不读磁盘）。"""
    return {
        "available": True,
        "step": UPSTREAM_STEP,
        "label": UPSTREAM_LABEL,
        "main_artifact": "082_full_draft_v1/outputs/082_draft_v1.pdf",
        "path": "082_full_draft_v1/outputs/082_manuscript.json",
        "sections": ["abstract", "intro", "methods", "results"],
        "figures": ["fig1", "fig2"],
        "tables": ["tab1", "tab2"],
        "title": "合成自检稿件",
        "sha256": "0" * 64,
        "reason": "自测合成上游状态",
    }


def _upstream_state_missing() -> dict[str, Any]:
    return {
        "available": False,
        "step": UPSTREAM_STEP,
        "label": UPSTREAM_LABEL,
        "main_artifact": "",
        "path": "",
        "sections": [],
        "figures": [],
        "tables": [],
        "title": "",
        "sha256": "",
        "reason": "自测未提供上游产物",
    }


def _clone(payload: Mapping[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(payload, ensure_ascii=False))


def _bundle_from(payload: Mapping[str, Any], *,
                 upstream: Mapping[str, Any] | None = None,
                 mode: str = "selftest",
                 generated_at: str = "2026-01-01T00:00:00+00:00",
                 ) -> ConsistencyReport:
    parsed = parse_input(payload)
    state = dict(upstream) if upstream is not None \
        else _upstream_state_missing()
    return build_report(parsed, state, mode=mode, generated_at=generated_at)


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


def _record_index(bundle: ConsistencyReport) -> dict[str, NumericRecord]:
    return {item.record_id: item for item in bundle.records}


def self_test() -> list[dict[str, Any]]:
    """确定性自测：解析/单位/误差内核、参考值、修复循环、模型往返与坏分支。"""
    cases: list[dict[str, Any]] = []
    payload = _selftest_payload()
    bundle = _bundle_from(payload, upstream=_upstream_state_available())
    policy = Policy.from_dict(payload["policy"])

    # ---- 规格常量 ----
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_matches_spec", ARTIFACT_JSON,
                       spec_of(STEP_NUM).artifact_rel))
    cases.append(_case("layer_count", len(LAYERS), 4))
    cases.append(_case("severity_order_critical_first",
                       sorted([SEVERITY_INFO, SEVERITY_MAJOR, SEVERITY_MINOR,
                               SEVERITY_CRITICAL],
                              key=severity_rank),
                       [SEVERITY_CRITICAL, SEVERITY_MAJOR, SEVERITY_MINOR,
                        SEVERITY_INFO]))
    cases.append(_case("issue_codes_unique",
                       len(ISSUE_CODES), len(set(ISSUE_CODES))))
    cases.append(_case("unit_alias_groups_nonempty",
                       len(UNIT_ALIAS_GROUPS) >= 20, True))

    # ---- 数值解析（含已知参考值） ----
    thousands = parse_value("1,234")
    cases.append(_case("parse_thousands_value", thousands.value, 1234.0))
    cases.append(_case("parse_thousands_decimals", thousands.decimals, 0))
    scientific = parse_value("1.234e3")
    cases.append(_case("parse_scientific_value", scientific.value, 1234.0))
    cases.append(_case("parse_scientific_decimals", scientific.decimals, 0))
    percent = parse_value("91.2%")
    cases.append(_case("parse_percent_base", percent.base_low(), 0.912))
    cases.append(_case("parse_percent_factor", percent.factor, 0.01))
    permille = parse_value("1.5‰")
    cases.append(_case("parse_permille_base", permille.base_low(), 0.0015))
    interval = parse_value("88.1-90.4")
    cases.append(_case("parse_interval_kind", interval.kind, KIND_INTERVAL))
    cases.append(_case("parse_interval_low", interval.low, 88.1))
    cases.append(_case("parse_interval_high", interval.high, 90.4))
    cases.append(_case("parse_interval_decimals", interval.decimals, 1))
    pm = parse_value("12.5 ± 0.3", "mg")
    cases.append(_case("parse_plus_minus_code",
                       "uncertainty_marker" in pm.codes, True))
    cases.append(_case("parse_plus_minus_value", pm.value, 12.5))
    currency = parse_value("￥1,200")
    cases.append(_case("parse_currency_stripped", currency.value, 1200.0))
    cases.append(_case("parse_missing_kind", parse_value("").kind, KIND_MISSING))
    cases.append(_case("parse_unparsable_kind",
                       parse_value("n/a").kind, KIND_UNPARSABLE))
    cases.append(_case("parse_fullwidth_percent",
                       parse_value("９１.２％").base_low(), 0.912))
    cases.append(_case("token_decimals_scientific_positive",
                       token_decimals("1.234e3"), 0))
    cases.append(_case("token_decimals_scientific_negative",
                       token_decimals("1.2e-3"), 4))
    cases.append(_case("token_decimals_trailing_zero",
                       token_decimals("91.20"), 2))

    # ---- 单位归一与换算 ----
    cases.append(_case("unit_percent_factor",
                       unit_info("percent")["factor"], 0.01))
    cases.append(_case("unit_thousand_factor",
                       unit_info("千")["factor"], 1000.0))
    cases.append(_case("unit_mg_dimension",
                       unit_info("mg")["dimension"], "mass"))
    cases.append(_case("unit_unknown_custom",
                       unit_info("furlong")["dimension"], "custom:furlong"))
    cases.append(_case("convert_mg_to_g",
                       convert_value(12.5, "mg", "g"), 0.0125))
    cases.append(_case("convert_ms_to_s",
                       convert_value(820, "ms", "s"), 0.82))
    cases.append(_case("convert_thousand_to_count",
                       convert_value(1.24, "千", "count"), 1240.0))
    cases.append(_case("convert_incompatible_none",
                       convert_value(1.0, "mg", "s"), None))
    cases.append(_case("units_compatible_mg_g",
                       units_compatible("mg", "g"), True))
    cases.append(_case("units_compatible_mg_s",
                       units_compatible("mg", "s"), False))

    # ---- 区间与误差内核 ----
    cases.append(_case("interval_distance_separated",
                       interval_distance(1.0, 2.0, 3.0, 4.0), 1.0))
    cases.append(_case("interval_distance_overlap",
                       interval_distance(1.0, 3.0, 2.0, 4.0), 0.0))
    cases.append(_case("interval_distance_touching",
                       interval_distance(1.0, 2.0, 2.0, 3.0), 0.0))
    cases.append(_case("interval_distance_reversed_input",
                       interval_distance(4.0, 3.0, 1.0, 2.0), 1.0))
    cases.append(_case("relative_error_known",
                       relative_error(0.914, 0.912), 0.002192982,
                       tolerance=1e-9))
    cases.append(_case("rounding_slack_two_decimals",
                       rounding_slack(2), 0.005))
    cases.append(_case("rounding_slack_percent_one_decimal",
                       rounding_slack(1, 0.01), 0.0005))
    cases.append(_case("tolerance_percent_pair",
                       tolerance_for(0.912, policy, 1, 1, 0.01, 0.01),
                       0.001912, tolerance=1e-9))
    cases.append(_case("pair_tolerance_percent",
                       pair_tolerance(0.768, 0.774, 1, 1, 0.01, 0.01, policy),
                       0.001774, tolerance=1e-9))
    cases.append(_case("severity_consistent_is_info",
                       severity_for(True, 0.5, False, policy), SEVERITY_INFO))
    cases.append(_case("severity_major_boundary",
                       severity_for(False, 0.05, False, policy),
                       SEVERITY_MAJOR))
    cases.append(_case("severity_critical_above",
                       severity_for(False, 0.051, False, policy),
                       SEVERITY_CRITICAL))
    cases.append(_case("severity_incompatible_critical",
                       severity_for(True, 0.0, True, policy),
                       SEVERITY_CRITICAL))

    # ---- 指标键、层名、位置引用 ----
    cases.append(_case("metric_alias_merge",
                       normalize_metric_key("分割重合",
                                            {"分割重合": "overlap_index"}),
                       "overlap_index"))
    cases.append(_case("metric_key_strip_punct",
                       normalize_metric_key("Dice 系数"), "dice系数"))
    cases.append(_case("layer_alias_cjk", normalize_layer("正文"), LAYER_BODY))
    cases.append(_case("layer_alias_table", normalize_layer("Tab"), LAYER_TABLE))
    cases.append(_case("layer_unknown_empty",
                       normalize_layer("appendix"), ""))
    cases.append(_case("location_refs_figure",
                       extract_location_refs("Fig1 柱A 标注")["figures"],
                       ["fig1"]))
    cases.append(_case("location_refs_table",
                       extract_location_refs("Tab2 第2行")["tables"],
                       ["tab2"]))
    cases.append(_case("location_refs_section",
                       extract_location_refs("正文 results 节 第2段")["sections"],
                       ["results"]))
    duplicate_records = parse_records([
        {"record_id": "d1", "metric": "m", "layer": "table",
         "value": "1.0", "unit": "ratio", "location": "Tab1"},
        {"record_id": "d2", "metric": "m", "layer": "table",
         "value": "1.0", "unit": "ratio", "location": "Tab1"},
    ], policy)
    cases.append(_case("duplicate_record_flagged",
                       duplicate_records[1].duplicate, True))

    # ---- 策略校验 ----
    cases.append(_case("policy_default_valid",
                       Policy().validate() is None, True))
    cases.append(_case("policy_roundtrip",
                       Policy.from_dict(policy.to_dict()).to_dict(),
                       policy.to_dict()))
    cases.append(_raises(PolicyError, Policy.from_dict,
                         {"tol_rel": 0.02, "major_rel": 0.01}))
    cases.append(_raises(PolicyError, Policy.from_dict,
                         {"priority": ["table", "figure"]}))
    cases.append(_raises(PolicyError, Policy.from_dict,
                         {"max_repair_rounds": 0}))
    cases.append(_raises(PolicyError, Policy.from_dict,
                         {"reference_mode": "latest"}))

    # ---- 数据模型往返 ----
    cases.append(_case("reading_roundtrip",
                       ValueReading.from_dict(percent.to_dict()).to_dict(),
                       percent.to_dict()))
    record = bundle.records_initial[0]
    cases.append(_case("record_roundtrip",
                       NumericRecord.from_dict(record.to_dict()).to_dict(),
                       record.to_dict()))
    comparison = bundle.metrics_initial[0]
    cases.append(_case("cell_roundtrip",
                       LayerCell.from_dict(
                           comparison.cells[LAYER_TABLE].to_dict()).to_dict(),
                       comparison.cells[LAYER_TABLE].to_dict()))
    cases.append(_case("metric_roundtrip",
                       MetricComparison.from_dict(
                           comparison.to_dict()).to_dict(),
                       comparison.to_dict()))
    first_issue = bundle.issues[0]
    cases.append(_case("issue_roundtrip",
                       ConsistencyIssue.from_dict(
                           first_issue.to_dict()).to_dict(),
                       first_issue.to_dict()))
    first_patch = bundle.patches[0]
    cases.append(_case("patch_roundtrip",
                       RepairPatch.from_dict(
                           first_patch.to_dict()).to_dict(),
                       first_patch.to_dict()))
    first_round = bundle.rounds[0]
    cases.append(_case("round_roundtrip",
                       RepairRound.from_dict(
                           first_round.to_dict()).to_dict(),
                       first_round.to_dict()))
    parsed = parse_input(payload)
    cases.append(_case("parsed_roundtrip",
                       ParsedInput.from_dict(parsed.to_dict()).to_dict(),
                       parsed.to_dict()))
    cases.append(_case("bundle_roundtrip",
                       ConsistencyReport.from_dict(
                           bundle.to_dict()).to_dict(),
                       bundle.to_dict()))

    # ---- 正常分支：整包结论 ----
    cases.append(_case("bundle_metric_count", len(bundle.metrics_initial), 6))
    cases.append(_case("bundle_record_count", len(bundle.records), 25))
    cases.append(_case("bundle_usable_records",
                       bundle.stats["usable_record_total"], 25))
    cases.append(_case("bundle_four_layer_coverage",
                       bundle.stats["four_layer_coverage"], 1.0))
    cases.append(_case("bundle_initial_deviation_total",
                       bundle.stats["initial_deviation_total"], 3))
    cases.append(_case("bundle_initial_conflict_total",
                       bundle.stats["initial_conflict_total"], 1))
    cases.append(_case("bundle_initial_inconsistency_total",
                       bundle.stats["initial_inconsistency_total"], 4))
    cases.append(_case("bundle_patch_count", len(bundle.patches), 3))
    cases.append(_case("bundle_patch_records",
                       sorted(item["record_id"] for item in
                              (patch.to_dict() for patch in bundle.patches)),
                       ["r07", "r15", "r24"]))
    cases.append(_case("bundle_patch_time_display",
                       [item.suggested_display for item in bundle.patches
                        if item.record_id == "r15"], ["0.82"]))
    cases.append(_case("bundle_patch_percent_display",
                       [item.suggested_display for item in bundle.patches
                        if item.record_id == "r07"], ["91.2"]))
    cases.append(_case("bundle_round_count", len(bundle.rounds), 1))
    cases.append(_case("bundle_round_before",
                       bundle.rounds[0].before_residual, 4))
    cases.append(_case("bundle_round_after",
                       bundle.rounds[0].after_residual, 0))
    cases.append(_case("bundle_residual_zero",
                       bundle.stats["residual_inconsistency"], 0))
    cases.append(_case("bundle_residual_author_zero",
                       bundle.stats["residual_author_required"], 0))
    cases.append(_case("bundle_final_metric_consistent",
                       bundle.stats["final_consistent_metric_total"], 6))
    cases.append(_case("bundle_metric_consistent_rate",
                       bundle.stats["metric_consistent_rate"], 1.0))
    cases.append(_case("bundle_issue_total",
                       bundle.stats["issue_total"], 7))
    cases.append(_case("bundle_detected_critical",
                       bundle.stats["detected_critical"], 2))
    cases.append(_case("bundle_detected_info",
                       bundle.stats["detected_info"], 3))
    cases.append(_case("bundle_patch_coverage",
                       bundle.stats["patch_coverage"], 1.0))
    cases.append(_case("bundle_unit_conversion_total",
                       bundle.stats["unit_conversion_total"], 15))
    cases.append(_case("bundle_rel_error_max",
                       bundle.stats["rel_error_max"], 0.158537,
                       tolerance=1e-5))
    cases.append(_case("bundle_rel_error_p90",
                       bundle.stats["rel_error_p90"], 0.002192982,
                       tolerance=1e-9))
    cases.append(_case("bundle_constraint_count",
                       len(bundle.constraint_rows), 14))
    cases.append(_case("bundle_constraints_all_ok",
                       all(row["ok"] for row in bundle.constraint_rows), True))
    cases.append(_case("bundle_upstream_available",
                       bundle.stats["upstream_available"], True))
    cases.append(_case("bundle_upstream_missing_zero",
                       bundle.stats["upstream_missing_total"], 0))
    cases.append(_case("bundle_reference_priority_layer",
                       bundle.metrics_initial[0].reference.get("layer"),
                       LAYER_TABLE))
    cases.append(_case("bundle_reference_display",
                       bundle.metrics_initial[0].reference_display(), "0.841"))
    cases.append(_case("bundle_reference_display_percent",
                       bundle.metrics_initial[1].reference_display(), "91.2"))
    cases.append(_case("bundle_metric2_body_rel_error",
                       bundle.metrics_initial[1].cell(LAYER_BODY).rel_error,
                       0.002193, tolerance=1e-6))
    cases.append(_case("bundle_metric6_conflict_pair_count",
                       len(bundle.metrics_initial[5].cells[LAYER_BODY]
                           .conflict_pair), 2))
    cases.append(_case("bundle_time_deviation_critical",
                       [state["severity"] for state in
                        bundle.metrics_initial[3].record_states
                        if state["record_id"] == "r15"], [SEVERITY_CRITICAL]))
    cases.append(_case("bundle_fingerprint_reproducible",
                       _bundle_from(
                           payload,
                           upstream=_upstream_state_available()).fingerprint,
                       bundle.fingerprint))
    cases.append(_case("bundle_fingerprint_matches_payload",
                       sha256_obj(bundle.fingerprint_payload),
                       bundle.fingerprint))
    cases.append(_case("bundle_json_serializable",
                       isinstance(io.dumps_json(bundle.to_dict()), str), True))

    # ---- 校验独立复算路径（与验收断言同源，但在这里先跑一遍） ----
    reparsed_ok = True
    for item in bundle.records_initial:
        again = parse_value(item.value_raw, item.unit_raw)
        if abs((again.base_low() or 0.0) - (item.base_low() or 0.0)) > 1e-9:
            reparsed_ok = False
    cases.append(_case("records_reparse_consistent", reparsed_ok, True))
    conflict_ok = True
    for item in bundle.metrics_initial:
        for layer in LAYERS:
            items = [record for record in bundle.records_initial
                     if record.metric_key == item.metric_key
                     and record.layer == layer]
            recomputed = cell_conflict(items, policy)
            if bool(recomputed["conflict"]) != item.cells[layer].conflict:
                conflict_ok = False
    cases.append(_case("conflict_recompute_consistent", conflict_ok, True))
    reference_ok = True
    for item in bundle.metrics_initial:
        cells = {layer: build_cell(
            item.metric_key, layer,
            [record for record in bundle.records_initial
             if record.metric_key == item.metric_key
             and record.layer == layer], policy)
            for layer in LAYERS}
        recomputed = choose_reference(cells, policy)
        if recomputed.get("basis") != item.reference.get("basis") \
                or abs((recomputed.get("mid") or 0.0)
                       - (item.reference.get("mid") or 0.0)) > 1e-9:
            reference_ok = False
    cases.append(_case("reference_recompute_consistent", reference_ok, True))
    patch_value_ok = True
    for patch in bundle.patches:
        reading = parse_value(patch.suggested_display, patch.suggested_unit)
        metric = bundle.metric_by_key(patch.metric_key, final=False)
        if metric is None or reading.base_mid() is None:
            patch_value_ok = False
            continue
        if abs(reading.base_mid() - float(metric.reference.get("mid"))) > 1e-6:
            patch_value_ok = False
    cases.append(_case("patch_values_equal_reference", patch_value_ok, True))

    # ---- 坏分支：不可解析 / 跨量纲 / 缺层 / 重复 / 未知层 / 缺位置 ----
    unparsable_payload = _clone(payload)
    unparsable_payload["records"][0]["value"] = "n/a"
    unparsable_bundle = _bundle_from(unparsable_payload,
                                     upstream=_upstream_state_available())
    cases.append(_case("branch_unparsable_detected",
                       "value_unparsable" in
                       {item.code for item in unparsable_bundle.issues}, True))
    cases.append(_case("branch_unparsable_residual_positive",
                       unparsable_bundle.stats["residual_inconsistency"] > 0,
                       True))

    incompatible_payload = _clone(payload)
    incompatible_payload["records"][12]["unit"] = "kg"
    incompatible_bundle = _bundle_from(incompatible_payload,
                                       upstream=_upstream_state_available())
    cases.append(_case("branch_incompatible_detected",
                       "unit_incompatible" in
                       {item.code for item in incompatible_bundle.issues}, True))
    cases.append(_case("branch_incompatible_inconsistent_metric",
                       incompatible_bundle.metrics_initial[3].consistent,
                       False))

    missing_cell_payload = _clone(payload)
    missing_cell_payload["records"] = [
        item for item in missing_cell_payload["records"]
        if not (item["metric"] == "overlap_index"
                and item["layer"] == "abstract")]
    missing_cell_bundle = _bundle_from(missing_cell_payload,
                                       upstream=_upstream_state_available())
    cases.append(_case("branch_missing_cell_detected",
                       "cell_missing" in
                       {item.code for item in missing_cell_bundle.issues}, True))
    cases.append(_case("branch_missing_cell_coverage",
                       missing_cell_bundle.stats["four_layer_coverage"] < 1.0,
                       True))

    duplicate_payload = _clone(payload)
    duplicate_payload["records"].append({
        "record_id": "r26", "metric": "overlap_index",
        "metric_label": "分割重合指标", "layer": "table",
        "value": "0.841", "unit": "ratio",
        "location": "Tab1 第2行 第3列", "section": "results",
        "context": "重复登记",
    })
    duplicate_bundle = _bundle_from(duplicate_payload,
                                    upstream=_upstream_state_available())
    cases.append(_case("branch_duplicate_detected",
                       "duplicate_record" in
                       {item.code for item in duplicate_bundle.issues}, True))

    unknown_layer_payload = _clone(payload)
    unknown_layer_payload["records"][0]["layer"] = "appendix"
    unknown_layer_bundle = _bundle_from(unknown_layer_payload,
                                        upstream=_upstream_state_available())
    cases.append(_case("branch_unknown_layer_detected",
                       "record_layer_unknown" in
                       {item.code for item in unknown_layer_bundle.issues}, True))
    cases.append(_case("branch_unknown_layer_unverifiable",
                       unknown_layer_bundle.stats["unverifiable_total"], 1))

    missing_location_payload = _clone(payload)
    missing_location_payload["records"][6]["location"] = ""
    missing_location_bundle = _bundle_from(
        missing_location_payload, upstream=_upstream_state_available())
    cases.append(_case("branch_missing_location_detected",
                       "record_location_missing" in
                       {item.code for item in missing_location_bundle.issues},
                       True))
    cases.append(_case("branch_missing_location_author_residual",
                       missing_location_bundle.stats[
                           "residual_author_required"] > 0, True))

    # ---- 参考口径切换：中位数模式 ----
    median_payload = _clone(payload)
    median_payload["policy"]["reference_mode"] = "median"
    median_bundle = _bundle_from(median_payload,
                                 upstream=_upstream_state_available())
    cases.append(_case("median_reference_basis",
                       {item.reference.get("basis")
                        for item in median_bundle.metrics_initial},
                       {BASIS_MEDIAN}))
    cases.append(_case("median_reference_residual_zero",
                       median_bundle.stats["residual_inconsistency"], 0))

    # ---- 上游不可用 / 图号缺失 ----
    no_upstream_bundle = _bundle_from(payload, upstream=_upstream_state_missing())
    cases.append(_case("upstream_missing_flag",
                       no_upstream_bundle.stats["upstream_available"], False))
    cases.append(_case("upstream_missing_issue",
                       "upstream_unavailable" in
                       {item.code for item in no_upstream_bundle.issues}, True))
    cases.append(_case("upstream_missing_not_inconsistency",
                       no_upstream_bundle.stats["residual_inconsistency"], 0))
    partial_upstream = _upstream_state_available()
    partial_upstream["figures"] = ["fig2"]
    partial_bundle = _bundle_from(payload, upstream=partial_upstream)
    cases.append(_case("upstream_figure_absent_issue",
                       "upstream_figure_absent" in
                       {item.code for item in partial_bundle.issues}, True))
    cases.append(_case("upstream_figure_absent_counts",
                       partial_bundle.stats["upstream_missing_total"], 1))

    # ---- 输入/策略错误 ----
    cases.append(_raises(ConsistencySchemaError, parse_input,
                         {"records": []}))
    cases.append(_raises(ConsistencySchemaError, parse_input, []))
    duplicate_id_payload = _clone(payload)
    duplicate_id_payload["records"][1]["record_id"] = "r01"
    cases.append(_raises(ConsistencySchemaError, parse_input,
                         duplicate_id_payload))
    narrow_payload = _clone(payload)
    narrow_payload["policy"]["min_records"] = 100
    cases.append(_raises(ConsistencySchemaError, parse_input, narrow_payload))

    # ---- 渲染与行数 ----
    markdown = render_markdown(bundle)
    blocks = parse_markdown_blocks(markdown)
    cases.append(_case("markdown_matrix_block",
                       bool(blocks["matrix"]), True))
    cases.append(_case("markdown_issues_block", bool(blocks["issues"]), True))
    cases.append(_case("markdown_repairs_block", bool(blocks["repairs"]), True))
    cases.append(_case("markdown_has_scope", "只比对数值" in markdown, True))
    cases.append(_case("markdown_has_residual_section",
                       "## 7. 影子复检后的最终状态" in markdown, True))
    cases.append(_case("markdown_matrix_all_metrics",
                       all(item.metric_label in blocks["matrix"]
                           for item in bundle.metrics_initial), True))
    cases.append(_case("matrix_rows_count",
                       len(matrix_rows(bundle)), 24))
    cases.append(_case("issue_rows_count", len(issue_rows(bundle)),
                       len(bundle.issues)))
    cases.append(_case("patch_rows_count", len(patch_rows(bundle)), 3))
    cases.append(_case("record_rows_count", len(record_rows(bundle)), 25))
    self_test_payload = render_self_test_payload(
        [{"name": "a", "passed": True}, {"name": "b", "passed": False}])
    cases.append(_case("self_test_payload_counts",
                       (self_test_payload["total"], self_test_payload["passed"],
                        self_test_payload["failed"]), (2, 1, 1)))
    cases.append(_case("recompute_constraint_ok",
                       recompute_constraint({"measured": 1.0, "lower": 1.0,
                                             "upper": 1.0}), (True, "ok")))
    cases.append(_case("recompute_constraint_above",
                       recompute_constraint({"measured": 2.0, "lower": None,
                                             "upper": 1.0}),
                       (False, "above_upper")))
    return cases


# ---------------------------------------------------------------------------
# 17. 步骤类：装载 → 四层比对 → 影子修复 → 写产物 → 验收断言
# ---------------------------------------------------------------------------


class Step085(Step):
    SPEC_NUM = 85
    # 一致性核查是程序化比对：补丁由作者决定是否采纳，本步不冒充已改稿。
    requires_human = False
    description = ("四层数字一致性核查：正文/表/图/摘要按指标对齐，"
                   "数值归一（千分位/百分比/科学计数/区间）与单位换算后"
                   "逐记录比对，判定层内冲突与偏差严重级，"
                   "在内存影子副本上逐轮修复复检到零残余，"
                   "并核对 082 初稿的图号/表号/章节引用")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.parsed: ParsedInput | None = None
        self.bundle: ConsistencyReport | None = None
        self.upstream: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        self.ctx.event("load_input", name=INPUT_NAME)
        payload = load_input(self.ctx)
        self.payload = payload
        parsed = parse_input(payload)
        self.parsed = parsed
        upstream = read_upstream(self.ctx)
        self.upstream = upstream
        self.bundle = build_report(parsed, upstream, mode=self.ctx.mode,
                                   generated_at=io.utc_now_iso())
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        bundle = self.bundle
        if bundle is None:
            raise ReportBuildError("一致性结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []
        written.append(store.write_csv(ARTIFACT_MATRIX, matrix_rows(bundle),
                                       MATRIX_FIELDS))
        written.append(store.write_csv(ARTIFACT_ISSUES, issue_rows(bundle),
                                       ISSUE_FIELDS))
        written.append(store.write_csv(ARTIFACT_REPAIRS, patch_rows(bundle),
                                       REPAIR_FIELDS))
        written.append(store.write_json(ARTIFACT_JSON,
                                        render_payload(bundle, self.ctx)))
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
            render_verification_payload(bundle, self.ctx, records,
                                        recomputed)))

        stats = bundle.stats
        return self.ctx.result(
            artifacts=written,
            metrics={
                "metric_total": stats["metric_total"],
                "record_total": stats["record_total"],
                "usable_record_total": stats["usable_record_total"],
                "unverifiable_total": stats["unverifiable_total"],
                "four_layer_coverage": stats["four_layer_coverage"],
                "initial_deviation_total": stats["initial_deviation_total"],
                "initial_conflict_total": stats["initial_conflict_total"],
                "initial_inconsistency_total":
                    stats["initial_inconsistency_total"],
                "patch_total": stats["patch_total"],
                "patch_applied_total": stats["patch_applied_total"],
                "repair_round_total": stats["repair_round_total"],
                "residual_inconsistency": stats["residual_inconsistency"],
                "residual_author_required": stats["residual_author_required"],
                "metric_consistent_rate": stats["metric_consistent_rate"],
                "issue_total": stats["issue_total"],
                "detected_critical": stats["detected_critical"],
                "detected_major": stats["detected_major"],
                "detected_minor": stats["detected_minor"],
                "detected_info": stats["detected_info"],
                "constraint_total": stats["constraint_total"],
                "constraint_failed": stats["constraint_failed"],
                "upstream_available": stats["upstream_available"],
                "upstream_missing_total": stats["upstream_missing_total"],
                "consistency_scope": CONSISTENCY_SCOPE,
                "fingerprint": bundle.fingerprint,
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
            },
            note=("四层数值按指标对齐后逐记录比对；补丁只在内存影子副本复检，"
                  "未修改原稿；残余不一致 0 表示影子副本内已一致，"
                  "采纳修改仍由作者完成"),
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
                          "一致性结果未生成，无法核对产物", ARTIFACT_JSON)]
        state = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MD)
        metrics_state = [_as_mapping(item) for item in
                         _as_sequence(state.get("metrics"))]
        final_state = [_as_mapping(item) for item in
                       _as_sequence(state.get("metrics_final"))]
        records_state = [_as_mapping(item) for item in
                         _as_sequence(state.get("records"))]
        initial_state = [_as_mapping(item) for item in
                         _as_sequence(state.get("records_initial"))]
        issues_state = [_as_mapping(item) for item in
                        _as_sequence(state.get("issues"))]
        patches_state = [_as_mapping(item) for item in
                         _as_sequence(state.get("patches"))]
        rounds_state = [_as_mapping(item) for item in
                        _as_sequence(state.get("repair_rounds"))]
        stats = _as_mapping(state.get("stats"))
        residual = _as_mapping(state.get("residual"))
        try:
            policy = Policy.from_dict(state.get("policy") or {})
        except PolicyError:
            policy = Policy()
        checks: list[Check] = []

        # 1. 每个指标四层齐全（验收核心：正文-表-图-摘要四层可比）
        four_layers_ok = bool(final_state) and all(
            len(_as_mapping(item.get("cells"))) == len(LAYERS)
            and all(_as_mapping(_as_mapping(item.get("cells")).get(layer))
                    .get("usable_count", 0) > 0 for layer in LAYERS)
            for item in final_state)
        checks.append(Check(
            name="every_metric_has_four_layers",
            passed=(bool(final_state) and four_layers_ok
                    and _as_float(stats.get("four_layer_coverage"), 0.0) == 1.0),
            detail=(f"指标 {len(final_state)} 个，四层齐全="
                    f"{four_layers_ok}，覆盖率 "
                    f"{stats.get('four_layer_coverage')}"),
            evidence=ARTIFACT_JSON))

        # 2. 记录数值可由原始写法 + 单位重算（不接受内存里的解析结果）
        records_by_id = {_as_str(item.get("record_id")): item
                         for item in records_state}
        initial_by_id = {_as_str(item.get("record_id")): item
                         for item in initial_state}
        reparse_bad: list[str] = []
        for record_id, item in initial_by_id.items():
            again = parse_value(_as_str(item.get("value_raw")),
                                _as_str(item.get("unit_raw")))
            stored = _as_mapping(item.get("reading"))
            if abs((again.base_low() or 0.0)
                   - _as_float(stored.get("base_low"), 0.0)) > 1e-9 \
                    or abs((again.base_high() or 0.0)
                           - _as_float(stored.get("base_high"), 0.0)) > 1e-9 \
                    or again.kind != _as_str(stored.get("kind")):
                reparse_bad.append(record_id)
        checks.append(Check(
            name="records_recomputed_from_raw",
            passed=(bool(initial_by_id)
                    and len(initial_by_id) == len(bundle.records_initial)
                    and not reparse_bad),
            detail=(f"重算 {len(initial_by_id)} 条记录的归一值，"
                    f"不一致 {reparse_bad or '无'}"),
            evidence=ARTIFACT_JSON))

        # 3. 偏差/容差/一致性可由产物中的参考值与记录重算
        deviation_bad: list[str] = []
        compared = 0
        for metric in metrics_state:
            reference = _as_mapping(metric.get("reference"))
            ref_mid = _opt_float(reference.get("mid"))
            if ref_mid is None:
                continue
            for cell_state in metric.get("record_states") or []:
                payload_state = _as_mapping(cell_state)
                if payload_state.get("distance") is None:
                    continue
                record_id = _as_str(payload_state.get("record_id"))
                record = initial_by_id.get(record_id)
                if record is None:
                    deviation_bad.append(f"{record_id}:缺记录")
                    continue
                reading = _as_mapping(record.get("reading"))
                distance = interval_distance(
                    _as_float(reading.get("base_low"), 0.0),
                    _as_float(reading.get("base_high"), 0.0),
                    _as_float(reference.get("low"), 0.0),
                    _as_float(reference.get("high"), 0.0))
                tolerance = tolerance_for(
                    ref_mid, policy, _as_int(reading.get("decimals"), 0),
                    _as_int(reference.get("decimals"), 6),
                    _as_float(reading.get("factor"), 1.0),
                    _as_float(reference.get("factor"), 1.0))
                consistent = distance <= tolerance + 1e-12
                compared += 1
                if abs(distance - _as_float(
                        payload_state.get("distance"), -1.0)) > 1e-9 \
                        or abs(tolerance - _as_float(
                            payload_state.get("tolerance"), -1.0)) > 1e-9 \
                        or consistent != bool(payload_state.get("consistent")):
                    deviation_bad.append(record_id)
        checks.append(Check(
            name="deviation_and_tolerance_recomputed",
            passed=(compared > 0 and not deviation_bad),
            detail=(f"重算 {compared} 条记录的偏差/容差，"
                    f"不一致 {deviation_bad[:5] or '无'}"),
            evidence=ARTIFACT_JSON))

        # 4. 严重级可由一致性与相对误差重算
        severity_bad: list[str] = []
        for metric in metrics_state:
            for cell_state in metric.get("record_states") or []:
                payload_state = _as_mapping(cell_state)
                code = _as_str(payload_state.get("issue_code"))
                if code == "unit_incompatible":
                    recomputed = SEVERITY_CRITICAL
                elif payload_state.get("distance") is None:
                    recomputed = SEVERITY_CRITICAL
                else:
                    recomputed = severity_for(
                        bool(payload_state.get("consistent")),
                        _as_float(payload_state.get("rel_error"), 0.0),
                        False, policy)
                if recomputed != _as_str(payload_state.get("severity")):
                    severity_bad.append(_as_str(payload_state.get("record_id")))
        checks.append(Check(
            name="severity_recomputable",
            passed=not severity_bad,
            detail=(f"逐条重算严重级，不一致 {severity_bad[:5] or '无'}"),
            evidence=ARTIFACT_JSON))

        # 5. 层内冲突可由同层记录重算
        conflict_bad: list[str] = []
        conflict_checked = 0
        for metric in metrics_state:
            metric_key = _as_str(metric.get("metric_key"))
            cells = _as_mapping(metric.get("cells"))
            for layer in LAYERS:
                items = [NumericRecord.from_dict(item)
                         for item in initial_state
                         if _as_str(item.get("metric_key")) == metric_key
                         and _as_str(item.get("layer")) == layer]
                recomputed = cell_conflict(items, policy)
                stored = _as_mapping(cells.get(layer))
                conflict_checked += 1
                if bool(recomputed["conflict"]) != bool(stored.get("conflict")):
                    conflict_bad.append(f"{metric_key}/{layer}")
        checks.append(Check(
            name="within_layer_conflict_recomputed",
            passed=(conflict_checked > 0 and not conflict_bad),
            detail=(f"重算 {conflict_checked} 个单元格的层内冲突，"
                    f"不一致 {conflict_bad[:5] or '无'}"),
            evidence=ARTIFACT_MATRIX))

        # 6. 参考值可由记录重建（不依赖内存中的参考值）
        reference_bad: list[str] = []
        for metric in metrics_state:
            metric_key = _as_str(metric.get("metric_key"))
            cells = {layer: build_cell(
                metric_key, layer,
                [NumericRecord.from_dict(item) for item in initial_state
                 if _as_str(item.get("metric_key")) == metric_key
                 and _as_str(item.get("layer")) == layer], policy)
                for layer in LAYERS}
            recomputed = choose_reference(cells, policy)
            stored = _as_mapping(metric.get("reference"))
            if recomputed.get("basis") != _as_str(stored.get("basis")) \
                    or abs((_opt_float(recomputed.get("mid")) or 0.0)
                           - (_opt_float(stored.get("mid")) or 0.0)) > 1e-9 \
                    or _as_str(recomputed.get("layer")) != _as_str(
                        stored.get("layer")):
                reference_bad.append(metric_key)
        checks.append(Check(
            name="reference_values_recomputed",
            passed=(bool(metrics_state) and not reference_bad),
            detail=(f"重算 {len(metrics_state)} 个指标的参考值，"
                    f"不一致 {reference_bad[:5] or '无'}"),
            evidence=ARTIFACT_JSON))

        # 7. 每条补丁的建议值确实落在该指标的参考值上
        patch_bad: list[str] = []
        for patch in patches_state:
            record_id = _as_str(patch.get("record_id"))
            record = records_by_id.get(record_id)
            metric = next((item for item in metrics_state
                           if _as_str(item.get("metric_key"))
                           == _as_str(patch.get("metric_key"))), {})
            reference = _as_mapping(_as_mapping(metric).get("reference"))
            ref_mid = _opt_float(reference.get("mid"))
            if record is None or ref_mid is None:
                patch_bad.append(f"{record_id}:缺记录或参考值")
                continue
            reading = parse_value(_as_str(patch.get("suggested_display")),
                                  _as_str(patch.get("suggested_unit")))
            if reading.base_mid() is None \
                    or abs(reading.base_mid() - ref_mid) > 1e-6:
                patch_bad.append(record_id)
            if _as_str(patch.get("issue_id")) not in {
                    _as_str(item.get("issue_id")) for item in issues_state}:
                patch_bad.append(f"{record_id}:悬空问题号")
        checks.append(Check(
            name="patches_resolve_to_reference",
            passed=(bool(patches_state) and not patch_bad),
            detail=(f"补丁 {len(patches_state)} 条，建议值落在参考值上="
                    f"{not patch_bad}；异常 {patch_bad[:5] or '无'}"),
            evidence=ARTIFACT_REPAIRS))

        # 8. 残余为零：最终指标全部一致，且残余计数为 0
        final_consistent = bool(final_state) and all(
            bool(item.get("consistent")) for item in final_state)
        checks.append(Check(
            name="residual_inconsistency_zero",
            passed=(final_consistent
                    and _as_int(stats.get("residual_inconsistency"), -1) == 0
                    and _as_int(stats.get("residual_author_required"), -1) == 0
                    and bool(residual.get("converged"))),
            detail=(f"最终一致指标 {sum(1 for item in final_state if item.get('consistent'))}"
                    f"/{len(final_state)}，残余不一致 "
                    f"{stats.get('residual_inconsistency')}，"
                    f"残余待作者项 {stats.get('residual_author_required')}"),
            evidence=ARTIFACT_JSON))

        # 9. 修复轮次确实收敛（每轮残余下降，最后一轮为 0）
        rounds_ok = bool(rounds_state) and all(
            _as_int(rounds_state[index].get("after_residual"), -1)
            <= _as_int(rounds_state[index].get("before_residual"), -1) + 1
            for index in range(len(rounds_state))) \
            and _as_int(rounds_state[-1].get("after_residual"), -1) == 0
        checks.append(Check(
            name="repair_rounds_converge",
            passed=rounds_ok,
            detail=(f"{len(rounds_state)} 轮修复，末轮残余 "
                    f"{rounds_state[-1].get('after_residual') if rounds_state else '—'}"),
            evidence=ARTIFACT_REPAIRS))

        # 10. 问题清单 CSV 与 JSON 逐行一致
        try:
            issue_csv = io.read_csv(self.store.resolve(ARTIFACT_ISSUES))
        except (FileNotFoundError, OSError, ValueError):
            issue_csv = []
        issue_csv_ok = len(issue_csv) == len(issues_state) and all(
            _as_str(row.get("issue_id")) == _as_str(item.get("issue_id"))
            and _as_str(row.get("code")) == _as_str(item.get("code"))
            and _as_str(row.get("severity")) == _as_str(item.get("severity"))
            for row, item in zip(issue_csv, issues_state))
        checks.append(Check(
            name="issues_csv_matches_json",
            passed=bool(issue_csv) and issue_csv_ok,
            detail=(f"CSV {len(issue_csv)} 行 / JSON {len(issues_state)} 项，"
                    f"逐行一致={issue_csv_ok}"),
            evidence=ARTIFACT_ISSUES))

        # 11. 补丁 CSV 与 JSON 逐行一致
        try:
            repair_csv = io.read_csv(self.store.resolve(ARTIFACT_REPAIRS))
        except (FileNotFoundError, OSError, ValueError):
            repair_csv = []
        repair_csv_ok = len(repair_csv) == len(patches_state) and all(
            _as_str(row.get("repair_id")) == _as_str(item.get("repair_id"))
            and _as_str(row.get("record_id")) == _as_str(item.get("record_id"))
            and _as_str(row.get("suggested_display"))
            == _as_str(item.get("suggested_display"))
            for row, item in zip(repair_csv, patches_state))
        checks.append(Check(
            name="repairs_csv_matches_json",
            passed=bool(repair_csv) and repair_csv_ok,
            detail=(f"CSV {len(repair_csv)} 行 / JSON {len(patches_state)} 项，"
                    f"逐行一致={repair_csv_ok}"),
            evidence=ARTIFACT_REPAIRS))

        # 12. 四层矩阵 CSV 覆盖全部指标 × 层
        try:
            matrix_csv = io.read_csv(self.store.resolve(ARTIFACT_MATRIX))
        except (FileNotFoundError, OSError, ValueError):
            matrix_csv = []
        expected_pairs = {(item.get("metric_key"), layer)
                          for item in metrics_state for layer in LAYERS}
        actual_pairs = {(row.get("metric_key"), row.get("layer"))
                        for row in matrix_csv}
        checks.append(Check(
            name="matrix_csv_covers_metrics_and_layers",
            passed=(len(matrix_csv) == len(metrics_state) * len(LAYERS)
                    and actual_pairs == expected_pairs),
            detail=(f"矩阵 {len(matrix_csv)} 行，应有 "
                    f"{len(metrics_state) * len(LAYERS)} 行，"
                    f"指标×层对上={actual_pairs == expected_pairs}"),
            evidence=ARTIFACT_MATRIX))

        # 13. 统计口径自洽（分项之和 = 总数）
        layer_sum = sum(_as_int(value, 0) for value in
                        _as_mapping(stats.get("layer_record_counts")).values())
        severity_sum = (_as_int(stats.get("detected_critical"), -1)
                        + _as_int(stats.get("detected_major"), -1)
                        + _as_int(stats.get("detected_minor"), -1)
                        + _as_int(stats.get("detected_info"), -1))
        residual_sum = (_as_int(stats.get("residual_critical"), -1)
                        + _as_int(stats.get("residual_major"), -1)
                        + _as_int(stats.get("residual_minor"), -1))
        residual_actual = sum(1 for item in issues_state if item.get("residual"))
        checks.append(Check(
            name="stats_consistent",
            passed=(layer_sum == _as_int(stats.get("record_total"), -1)
                    and severity_sum == len(issues_state)
                    and _as_int(stats.get("issue_total"), -1)
                    == len(issues_state)
                    and residual_sum == residual_actual
                    and _as_int(stats.get("patch_total"), -1)
                    == len(patches_state)),
            detail=(f"层记录和 {layer_sum} / 记录总数 "
                    f"{stats.get('record_total')}；严重度和 {severity_sum} / "
                    f"问题 {len(issues_state)}；残余和 {residual_sum} / "
                    f"实际 {residual_actual}"),
            evidence=ARTIFACT_JSON))

        # 14. 约束实测表可逐行复算且本次全部通过
        constraint_rows = [_as_mapping(item) for item in
                           _as_sequence(state.get("constraint_rows"))]
        row_names = {_as_str(row.get("constraint")) for row in constraint_rows}
        required = {"metric_total", "record_total", "four_layer_coverage",
                    "residual_inconsistency", "unverifiable_total",
                    "residual_critical", "residual_major", "issue_total",
                    "metric_consistent_rate", "patch_coverage"}
        rows_consistent = all(
            recompute_constraint(row) == (bool(row.get("ok")),
                                          _as_str(row.get("status")))
            for row in constraint_rows)
        checks.append(Check(
            name="constraint_table_recomputable",
            passed=(len(constraint_rows) >= 10 and required <= row_names
                    and rows_consistent
                    and all(bool(row.get("ok")) for row in constraint_rows)
                    and _as_int(stats.get("constraint_failed"), -1) == 0),
            detail=(f"约束 {len(constraint_rows)} 行，必备项齐备="
                    f"{required <= row_names}，逐行可复算={rows_consistent}，"
                    f"未通过 {stats.get('constraint_failed')} 项"),
            evidence=ARTIFACT_JSON))

        # 15. 指纹可由 JSON 内的载荷重算
        fingerprint_payload = state.get("fingerprint_payload")
        recomputed_fingerprint = sha256_obj(fingerprint_payload) \
            if fingerprint_payload else ""
        checks.append(Check(
            name="fingerprint_recomputable",
            passed=(bool(recomputed_fingerprint)
                    and recomputed_fingerprint
                    == _as_str(state.get("fingerprint"))
                    == bundle.fingerprint),
            detail=(f"重算 {recomputed_fingerprint[:16]}… vs 记录 "
                    f"{_as_str(state.get('fingerprint'))[:16]}…"),
            evidence=ARTIFACT_JSON))

        # 16. 报告含矩阵/问题/补丁三段，且覆盖全部指标与问题
        blocks = parse_markdown_blocks(markdown)
        metrics_in_matrix = [
            item for item in metrics_state
            if _as_str(item.get("metric_label")) in blocks["matrix"]]
        issues_in_block = [
            item for item in issues_state
            if _as_str(item.get("issue_id")) in blocks["issues"]]
        checks.append(Check(
            name="report_states_matrix_issues_and_repairs",
            passed=(bool(blocks["matrix"]) and bool(blocks["issues"])
                    and bool(blocks["repairs"])
                    and len(metrics_in_matrix) == len(metrics_state)
                    and len(issues_in_block) == len(issues_state)
                    and "残余不一致" in markdown),
            detail=(f"矩阵段含 {len(metrics_in_matrix)}/{len(metrics_state)} 个指标，"
                    f"问题段含 {len(issues_in_block)}/{len(issues_state)} 项，"
                    f"补丁段非空={bool(blocks['repairs'])}"),
            evidence=ARTIFACT_MD))

        # 17. 上游记录与实际文件一致（可用则核对 SHA 与目录，不可用核对原因）
        upstream = _as_mapping(state.get("upstream"))
        upstream_state = _as_mapping(upstream.get("state"))
        comparison = _as_mapping(upstream.get("comparison"))
        if upstream_state.get("available"):
            path = PROJECT_ROOT / _as_str(upstream_state.get("path"))
            try:
                actual_sha = io.sha256_file(path) if path.is_file() else ""
            except OSError:
                actual_sha = ""
            upstream_ok = (bool(actual_sha)
                           and actual_sha == _as_str(upstream_state.get("sha256"))
                           and bool(_as_sequence(upstream_state.get("sections")))
                           and _as_int(comparison.get("figure_refs"), -1) >= 0)
            upstream_detail = (
                f"上游 {_as_str(upstream_state.get('path'))} SHA 一致="
                f"{actual_sha == _as_str(upstream_state.get('sha256'))}，"
                f"章节 {len(_as_sequence(upstream_state.get('sections')))} 个，"
                f"图/表引用 {comparison.get('figure_refs')}/"
                f"{comparison.get('table_refs')}，"
                f"缺失 {stats.get('upstream_missing_total')}")
        else:
            upstream_ok = (bool(_as_str(upstream_state.get("reason")))
                           and not _as_sequence(upstream_state.get("sections")))
            upstream_detail = (
                f"上游不可用，原因：{_as_str(upstream_state.get('reason'))}")
        checks.append(Check(
            name="upstream_record_consistent",
            passed=upstream_ok,
            detail=upstream_detail,
            evidence=ARTIFACT_JSON))

        # 18. 自检模式必须声明合成材料；真实模式不得出现该声明
        mode = _as_str(state.get("mode")) or self.ctx.mode
        notice_present = SELFTEST_NOTICE in markdown
        checks.append(Check(
            name="mode_notice_consistent",
            passed=(notice_present if mode == "selftest"
                    else not notice_present),
            detail=(f"模式 {mode}，合成声明="
                    f"{'存在' if notice_present else '不存在'}"),
            evidence=ARTIFACT_MD))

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

        # 20. 残余清单里不能有可自动修复项（有则说明循环提前退出）
        unresolved = [_as_str(item) for item in
                      _as_sequence(residual.get("unresolved_issue_ids"))]
        unresolved_repairable = [
            item.issue_id for item in bundle.issues
            if item.issue_id in unresolved and item.repairable]
        checks.append(Check(
            name="no_repairable_item_left_unresolved",
            passed=not unresolved_repairable,
            detail=(f"残余 {len(unresolved)} 项，其中仍可自动修复 "
                    f"{len(unresolved_repairable)} 项 "
                    f"{(unresolved_repairable or [])[:5]}"),
            evidence=ARTIFACT_JSON))
        return checks


STEP_CLASS = Step085


# ---------------------------------------------------------------------------
# 18. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 085 internal_consistency：四层数字一致性核查")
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
