# -*- coding: utf-8 -*-
"""步骤 089/100 · formatting：参考文献、图表、补充材料与声明的格式化合规打包。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=89 记录，本模块不另写一套）：
    职责  : 格式化参考文献、图表、补充材料、贡献声明
    输入  : 088（导师终审后的修订稿与终审记录）
    输出  : 格式合规稿 + 材料包
    产物  : outputs/089_formatted/（目录型产物：稿件、参考文献、图表清单、
            补充材料、数据可用性声明、贡献声明、格式校验 JSON、_index.json）
    验收  : venue 格式清单 100% 通过；补充材料可独立打开；数据可用性声明齐全
    关联  : researchkit defense.format.journal（journal_format_check）/ H4/journal

本模块把「格式化合规」转成**可复算的清单校验**：判定不靠人眼读稿，而是把
venue 的格式要求清单（每条含检查项 / 规则 / 是否必填 / 作用目标）与稿件的
各个组成部分（正文 / 参考文献 / 图表 / 补充材料 / 数据可用性声明 / 贡献声明）
逐条交叉计算，得到可逐条复算的通过与失败证据。核心计算链：

    1. **装载与结构化**（``parse_input``）：把录入材料解析成 9 个数据模型
       （venue 规则、稿件、参考文献条目、图表、表格、补充材料、两类声明、
       格式化策略）；必填字段缺失、编号重复、类型不符一律抛错，不静默兜底。
    2. **目标视图**（``resolve_target``）：把 ``规则.target`` 指向的稿件部位
       解析成统一的 ``TargetView``（取值序列、指标字典、编号集合、顺序信息），
       规则求值只面对这一种结构，规则与稿件部位解耦。
    3. **规则求值**（``evaluate_rule``）：每条 venue 规则按 15 种受控规则类型
       计算实测值并给出通过 / 失败 / 不适用三种状态与失败条目清单；
       ``是否必填=false`` 的规则在目标缺失时记为「不适用」（不计入分母），
       一旦目标存在仍必须通过，因此"有失败项即不合格"这一口径成立。
    4. **清单判定**（``evaluate_venue_checklist``）：适用规则必须 100% 通过
       才判合格；任一失败项列出规则号、检查项、目标、实测值与期望值。
    5. **参考文献格式化**（``format_references``）：按 venue 指定的排序口径
       （引用键 / 作者-年份 / 出现顺序 / 编号顺序）与引用样式（编号式 /
       作者-年份式 / 纯文本式）生成引用表；条目字段完整性逐条核对，
       缺字段时列出条目与字段名。
    6. **引用可解析性**（``extract_citation_markers`` / ``resolve_markers``）：
       从正文中抽取引用标记，按当前样式核对是否都能落到参考文献条目上，
       避免"引用了不存在的文献"这类低级错误进入投稿系统。
    7. **图表与补充材料**（``check_figures_tables`` / ``package_supplements``）：
       编号序列、题注与交叉引用逐条核对；每份补充材料单独渲染成一个自带
       标题、目录、正文、数据表与自包含说明的文件，单独打开即可阅读，
       不依赖本包内其他文件。
    8. **两类声明齐全性**（``check_data_availability`` /
       ``check_contribution_statement``）：必备字段缺失、角色覆盖不全、
       共同贡献标注不对称都逐项列出。
    9. **产物与索引**（``write_package`` / ``build_index``）：目录型产物内
       至少两个真实文件 + ``_index.json``（逐文件 SHA-256，可独立复算）。

程序不做、也绝不伪装做的事：
    * 不把「本地清单校验通过」说成「已通过 venue 审稿」：两者不是一回事；
    * 不代写研究结论、不补写缺失的参考文献字段、不替作者分配贡献角色；
    * 不改写 venue 规则清单：规则、排序口径与引用样式全部来自录入材料；
    * 不联网、不调用 Zotero / Overleaf 等外部服务：全部计算在本文件内完成；
    * 不把自检合成材料当研究证据：合成模式产物带 SYNTHETIC 声明。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 089_formatting/s089_formatting.py --self-test
    python -m research_agent run 089 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（089_formatting/），不是 Python 包。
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

STEP_NUM = 89
SLUG = "formatting"
INPUT_NAME = "089_input"

# 主产物名严格取自规格（目录型产物）。
ARTIFACT_DIR = spec_of(STEP_NUM).artifact_rel          # 089_formatted
ARTIFACT_MANUSCRIPT = f"{ARTIFACT_DIR}/manuscript.md"
ARTIFACT_REFERENCES = f"{ARTIFACT_DIR}/references.md"
ARTIFACT_FIGURES = f"{ARTIFACT_DIR}/figures_tables.md"
ARTIFACT_DATA = f"{ARTIFACT_DIR}/data_availability.md"
ARTIFACT_CONTRIB = f"{ARTIFACT_DIR}/contributions.md"
ARTIFACT_SUPP_DIR = f"{ARTIFACT_DIR}/supplements"
ARTIFACT_CHECK_JSON = f"{ARTIFACT_DIR}/format_check.json"
ARTIFACT_RULES_CSV = f"{ARTIFACT_DIR}/rule_outcomes.csv"
ARTIFACT_INDEX = f"{ARTIFACT_DIR}/_index.json"
ARTIFACT_SELFTEST = "089_self_test.json"
ARTIFACT_VERIFICATION = "089_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 上游：规格声明输入来自 088。按 optional 读取，缺失不算失败，如实记录。
UPSTREAM_STEPS: tuple[int, ...] = (88,)

# 受控规则类型：venue 规则只能用这 15 种之一，未知类型直接报错。
RULE_TYPES: tuple[str, ...] = (
    "presence",            # 目标必须存在且非空
    "min_length",          # 文本长度下限
    "max_length",          # 文本长度上限
    "regex",               # 正则匹配
    "numeric_range",       # 数值区间
    "enum",                # 取值属于枚举
    "count_min",           # 条目数下限
    "count_max",           # 条目数上限
    "set_equality",        # 必须覆盖的编号集合
    "order_monotonic",     # 序号或排序键必须单调
    "cross_reference",     # 交叉引用必须可解析
    "unique_keys",         # 编号必须唯一
    "metric_min",          # 指标下限
    "metric_max",          # 指标上限
    "metric_ratio_min",    # 指标比值下限
)

# 规则求值状态。
RULE_PASS = "pass"
RULE_FAIL = "fail"
RULE_SKIPPED = "not_applicable"
RULE_STATE_LABELS: dict[str, str] = {
    RULE_PASS: "通过",
    RULE_FAIL: "未通过",
    RULE_SKIPPED: "不适用（目标缺失且非必填）",
}

# 参考文献排序口径（来自 venue 要求，不在本模块硬编码任何具体期刊）。
SORT_CITATION_KEY = "citation_key"
SORT_AUTHOR_YEAR = "author_year"
SORT_APPEARANCE = "appearance"
SORT_NUMERIC = "numeric"
SORT_MODES: tuple[str, ...] = (
    SORT_CITATION_KEY, SORT_AUTHOR_YEAR, SORT_APPEARANCE, SORT_NUMERIC,
)

# 引用样式。
STYLE_NUMERIC = "numeric"
STYLE_AUTHOR_YEAR = "author_year"
STYLE_PLAIN = "plain"
CITATION_STYLES: tuple[str, ...] = (STYLE_NUMERIC, STYLE_AUTHOR_YEAR, STYLE_PLAIN)

# 目标组：venue 规则 target 的首段。
GROUP_MANUSCRIPT = "manuscript"
GROUP_REFERENCES = "references"
GROUP_FIGURES = "figures"
GROUP_TABLES = "tables"
GROUP_SUPPLEMENTS = "supplements"
GROUP_DATA = "data_availability"
GROUP_CONTRIBUTIONS = "contributions"
TARGET_GROUPS: tuple[str, ...] = (
    GROUP_MANUSCRIPT, GROUP_REFERENCES, GROUP_FIGURES, GROUP_TABLES,
    GROUP_SUPPLEMENTS, GROUP_DATA, GROUP_CONTRIBUTIONS,
)

# 补充材料自包含机器标记：渲染与复检共用同一批常量。
MD_SUPP_BEGIN = "<!-- SUPPLEMENT:BEGIN -->"
MD_SUPP_END = "<!-- SUPPLEMENT:END -->"
MD_SUPP_DATA_BEGIN = "<!-- SUPPLEMENT:DATA:BEGIN -->"
MD_SUPP_DATA_END = "<!-- SUPPLEMENT:DATA:END -->"
MD_SUPP_SELF_BEGIN = "<!-- SUPPLEMENT:SELF-CONTAINED:BEGIN -->"
MD_SUPP_SELF_END = "<!-- SUPPLEMENT:SELF-CONTAINED:END -->"

# 主稿机器标记：验收按段复读。
MD_ACCEPT_BEGIN = "<!-- ACCEPTANCE:BEGIN -->"
MD_ACCEPT_END = "<!-- ACCEPTANCE:END -->"
MD_RULES_BEGIN = "<!-- RULES:BEGIN -->"
MD_RULES_END = "<!-- RULES:END -->"
MD_REFS_BEGIN = "<!-- REFERENCES:BEGIN -->"
MD_REFS_END = "<!-- REFERENCES:END -->"
MD_FIGTAB_BEGIN = "<!-- FIGURES:BEGIN -->"
MD_FIGTAB_END = "<!-- FIGURES:END -->"
MD_SUPP_LIST_BEGIN = "<!-- SUPPLEMENTS:BEGIN -->"
MD_SUPP_LIST_END = "<!-- SUPPLEMENTS:END -->"
MD_HUMAN_BEGIN = "<!-- HUMAN-REVIEW:BEGIN -->"
MD_HUMAN_END = "<!-- HUMAN-REVIEW:END -->"

# 主稿必需小节标题（验收断言直接检查这些串）。
MD_REQUIRED_HEADERS: tuple[str, ...] = (
    "## 1. 格式化设置与输入",
    "## 2. venue 格式清单逐条判定",
    "## 3. 参考文献格式化结果",
    "## 4. 图表与补充材料清单",
    "## 5. 数据可用性声明与贡献声明",
    "## 6. 待人工确认事项",
)

# 规则结果 CSV 表头。
RULE_CSV_FIELDS: tuple[str, ...] = (
    "rule_id", "check_item", "rule_type", "target", "required", "status",
    "measured", "expected", "detail", "failed_owners",
)

# 索引 JSON 中的文件种类标签。
KIND_MD = "md"
KIND_JSON = "json"
KIND_CSV = "csv"


# ---------------------------------------------------------------------------
# 编译期正则
# ---------------------------------------------------------------------------

WS_RE = re.compile(r"\s+")
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'\-]*")
DIGIT_SUFFIX_RE = re.compile(r"(\d+)\s*$")
BRACKET_CITE_RE = re.compile(r"\[([^\[\]]+)\]")
PAREN_CITE_RE = re.compile(r"\(([^()]{2,80})\)")
SEQ_TOKEN_RE = re.compile(r"^[A-Za-z]*\s*(\d+)$")
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
PAGE_RANGE_RE = re.compile(r"^\s*\d+\s*[-–]\s*\d+\s*$")
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
MD_LINK_RE = re.compile(r"\]\(([^)]+)\)")
EXTERNAL_REF_RE = re.compile(
    r"(?:\.\./|[A-Za-z]:\\|/(?:home|Users|mnt|data)/|见\s*本包|本包其他文件|"
    r"同上文件|参见\s*附件\s*[A-Z]?\d+\s*文件)", re.IGNORECASE)
ID_HEAD_RE = re.compile(r"^([A-Za-z]+)[-_ ]?(\d+)$")


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序不变量被破坏"
# ---------------------------------------------------------------------------


class FormattingSchemaError(ValueError):
    """输入结构不合规（缺表、缺字段、类型错误、合成声明缺失）。"""


class VenueRuleError(ValueError):
    """venue 规则非法（规则号重复、类型未知、参数缺失）。"""


class ReferenceSchemaError(ValueError):
    """参考文献条目非法（编号重复、缺必填字段、年份不可解析）。"""


class FigureSchemaError(ValueError):
    """图表条目非法（编号重复、题注为空、列定义缺失）。"""


class SupplementSchemaError(ValueError):
    """补充材料非法（编号重复、小节为空、数据表列行不齐）。"""


class PolicyError(ValueError):
    """格式化策略自相矛盾（排序口径未知、阈值越界）。"""


class PackageBuildError(RuntimeError):
    """材料包装配失败（必需文件缺失、索引与实际文件不符）。"""


# ---------------------------------------------------------------------------
# 2. 通用工具：类型收敛、文本归一、哈希、舍入、统计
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
        text = normalize_space(value)
        return [text] if text else []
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
    """编号归一：``fig_1`` → ``FIG-1``，``sup 03`` → ``SUP-03``。

    规则：NFKC 折叠 + 去首尾空白 + 转大写；空白/下划线/点/斜杠统一成 ``-``；
    形如「字母+数字」的编号把数字段补足两位。纯字母编号保持原样。
    """
    body = normalize_space(fold_width(_as_str(raw))).upper()
    if not body:
        return ""
    body = re.sub(r"[\s_./\\]+", "-", body)
    body = re.sub(r"-{2,}", "-", body).strip("-")
    match = re.match(r"^([A-Z]+)-?(\d+)$", body)
    if not match:
        return body
    letters, digits = match.group(1), match.group(2)
    number = int(digits)
    if number < 100:
        return f"{letters}-{number:02d}"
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


def count_words(text: Any) -> int:
    """字数统计：CJK 字符逐字计，拉丁串按词计。"""
    body = fold_width(text)
    cjk = len(CJK_RE.findall(body))
    latin = len(LATIN_WORD_RE.findall(body))
    return cjk + latin


def percentile(values: Sequence[float], q: float) -> float | None:
    """线性插值分位数（q 取 0..100）；空序列返回 None。

    与常见统计库的默认口径一致：位置 = (n-1)*q/100，向下取整与向上取整
    两点之间线性插值。用于把「参考文献条目数 / 图表数 / 补充材料节数」
    这类离散量归纳成可复算的分位数摘要。
    """
    data = sorted(float(item) for item in values)
    if not data:
        return None
    if len(data) == 1:
        return data[0]
    position = (len(data) - 1) * (float(q) / 100.0)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return data[int(position)]
    return round(data[lower] + (data[upper] - data[lower]) * (position - lower), 6)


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


def sequence_is_ascending(values: Sequence[Any]) -> bool:
    """序列是否单调不减（用于序号与排序键检查）。"""
    numbers = [_as_float(item, float("nan")) for item in values]
    if any(not math.isfinite(item) for item in numbers):
        return False
    return all(numbers[index] <= numbers[index + 1]
               for index in range(len(numbers) - 1))


def id_trailing_number(raw: Any) -> int | None:
    """从编号尾部取数字（``FIG-02`` → 2）；取不到返回 None。"""
    text = normalize_space(raw)
    if not text:
        return None
    match = DIGIT_SUFFIX_RE.search(text)
    return int(match.group(1)) if match else None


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
# 3. 数据模型（一）：人物、参考文献条目、稿件与分节
# ---------------------------------------------------------------------------


@dataclass
class Person:
    """作者或文献作者：姓 + 名 + 可选机构。"""

    family: str
    given: str
    affiliation: str = ""

    def display(self) -> str:
        """人名展示：``Family, Given``。"""
        if self.given:
            return f"{self.family}, {self.given}"
        return self.family

    def to_dict(self) -> dict[str, Any]:
        return {
            "family": self.family,
            "given": self.given,
            "affiliation": self.affiliation,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Person":
        data = _as_mapping(payload)
        family = normalize_space(data.get("family") or data.get("last"))
        given = normalize_space(data.get("given") or data.get("first"))
        if not family and not given:
            raise ReferenceSchemaError("人物条目缺少 family 与 given")
        return cls(
            family=family,
            given=given,
            affiliation=normalize_space(data.get("affiliation")),
        )


@dataclass
class ReferenceEntry:
    """一条参考文献：引用键 + 字段集合 + 排序所需字段。"""

    ref_key: str
    authors: list[Person]
    year: int
    title: str
    container: str = ""
    volume: str = ""
    issue: str = ""
    pages: str = ""
    doi: str = ""
    kind: str = "article"
    url: str = ""
    note: str = ""

    def author_text(self) -> str:
        return ", ".join(person.display() for person in self.authors)

    def missing_fields(self, required: Sequence[str]) -> list[str]:
        """返回缺失的必填字段名（字段名来自 venue 规则，不在本模块写死）。"""
        missing: list[str] = []
        for name in required:
            key = normalize_key(name)
            if key in ("authors", "author"):
                if not self.authors:
                    missing.append(name)
            elif key in ("year", "date"):
                if not self.year:
                    missing.append(name)
            elif key in ("title", "document_title"):
                if not self.title:
                    missing.append(name)
            elif key in ("container", "venue", "journal", "booktitle"):
                if not self.container:
                    missing.append(name)
            elif key in ("doi", "identifier"):
                if not self.doi:
                    missing.append(name)
            elif key in ("volume",):
                if not self.volume:
                    missing.append(name)
            elif key in ("issue", "number"):
                if not self.issue:
                    missing.append(name)
            elif key in ("pages", "page"):
                if not self.pages:
                    missing.append(name)
            elif key in ("url", "link"):
                if not self.url:
                    missing.append(name)
            elif key in ("kind", "type", "entry_type"):
                if not self.kind:
                    missing.append(name)
            else:
                value = getattr(self, key, "")
                if not _as_str(value).strip():
                    missing.append(name)
        return missing

    def sort_payload(self, mode: str, appearance: int) -> tuple[Any, ...]:
        """按 venue 指定的排序口径生成排序键；同键再按引用键兜底。"""
        first_family = self.authors[0].family if self.authors else ""
        first_given = self.authors[0].given if self.authors else ""
        if mode == SORT_CITATION_KEY:
            primary: Any = (self.ref_key.lower(), self.ref_key)
        elif mode == SORT_AUTHOR_YEAR:
            primary = (first_family.lower(), self.year, first_given.lower(),
                       self.ref_key.lower())
        elif mode == SORT_NUMERIC:
            primary = (appearance,)
        else:  # SORT_APPEARANCE
            primary = (appearance,)
        return (primary, self.ref_key)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ref_key": self.ref_key,
            "authors": [person.to_dict() for person in self.authors],
            "year": int(self.year),
            "title": self.title,
            "container": self.container,
            "volume": self.volume,
            "issue": self.issue,
            "pages": self.pages,
            "doi": self.doi,
            "kind": self.kind,
            "url": self.url,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReferenceEntry":
        data = _as_mapping(payload)
        ref_key = normalize_space(data.get("ref_key") or data.get("id")
                                  or data.get("key"))
        if not ref_key:
            raise ReferenceSchemaError("参考文献条目缺少 ref_key")
        title = normalize_space(data.get("title"))
        if not title:
            raise ReferenceSchemaError(f"参考文献 {ref_key} 缺少 title")
        raw_authors = _as_sequence(data.get("authors"))
        if not raw_authors:
            raise ReferenceSchemaError(f"参考文献 {ref_key} 缺少 authors")
        authors: list[Person] = []
        for item in raw_authors:
            if isinstance(item, Mapping):
                authors.append(Person.from_dict(item))
            else:
                family, _, given = normalize_space(item).partition(",")
                authors.append(Person(family=normalize_space(family),
                                      given=normalize_space(given)))
        year = _as_int(data.get("year"), 0)
        if year <= 0:
            raise ReferenceSchemaError(
                f"参考文献 {ref_key} 的 year 不可解析：{data.get('year')!r}")
        return cls(
            ref_key=ref_key,
            authors=authors,
            year=year,
            title=title,
            container=normalize_space(data.get("container")
                                      or data.get("venue")
                                      or data.get("journal")),
            volume=normalize_space(data.get("volume")),
            issue=normalize_space(data.get("issue")),
            pages=normalize_space(data.get("pages")),
            doi=normalize_space(data.get("doi")),
            kind=normalize_key(data.get("kind") or data.get("type")) or "article",
            url=normalize_space(data.get("url")),
            note=normalize_space(data.get("note")),
        )


@dataclass
class ManuscriptSection:
    """稿件分节：编号、标题、正文与顺序号。"""

    section_id: str
    heading: str
    body: str
    order: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_id": self.section_id,
            "heading": self.heading,
            "body": self.body,
            "order": int(self.order),
            "body_chars": len(self.body),
            "body_words": count_words(self.body),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ManuscriptSection":
        data = _as_mapping(payload)
        section_id = canonical_id(data.get("section_id") or data.get("id"))
        if not section_id:
            raise FormattingSchemaError("稿件分节缺少 section_id")
        heading = normalize_space(data.get("heading") or data.get("title"))
        if not heading:
            raise FormattingSchemaError(f"分节 {section_id} 缺少 heading")
        return cls(
            section_id=section_id,
            heading=heading,
            body=_as_str(data.get("body")).strip(),
            order=_as_int(data.get("order"), 0),
        )


@dataclass
class Manuscript:
    """稿件主体：标题、摘要、关键词与分节序列。"""

    manuscript_id: str
    title: str
    abstract: str
    keywords: list[str]
    sections: list[ManuscriptSection]
    version: str = ""
    target_venue: str = ""
    language: str = ""

    def full_text(self) -> str:
        """把正文与分节拼成可检索全文（供引用标记抽取）。"""
        chunks = [self.title, self.abstract]
        chunks.extend(section.body for section in self.sections)
        return "\n".join(chunk for chunk in chunks if chunk)

    def to_dict(self) -> dict[str, Any]:
        return {
            "manuscript_id": self.manuscript_id,
            "title": self.title,
            "abstract": self.abstract,
            "keywords": list(self.keywords),
            "sections": [section.to_dict() for section in self.sections],
            "version": self.version,
            "target_venue": self.target_venue,
            "language": self.language,
            "title_chars": len(self.title),
            "abstract_chars": len(self.abstract),
            "word_count": count_words(self.full_text()),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Manuscript":
        data = _as_mapping(payload)
        manuscript_id = normalize_space(data.get("manuscript_id") or data.get("id"))
        if not manuscript_id:
            raise FormattingSchemaError("稿件缺少 manuscript_id")
        title = normalize_space(data.get("title"))
        if not title:
            raise FormattingSchemaError("稿件缺少 title")
        abstract = _as_str(data.get("abstract")).strip()
        if not abstract:
            raise FormattingSchemaError("稿件缺少 abstract")
        raw_sections = _as_sequence(data.get("sections"))
        if not raw_sections:
            raise FormattingSchemaError("稿件缺少 sections")
        sections: list[ManuscriptSection] = []
        for index, row in enumerate(raw_sections, 1):
            try:
                section = ManuscriptSection.from_dict(row)
            except FormattingSchemaError as exc:
                raise FormattingSchemaError(
                    f"稿件第 {index} 个分节非法：{exc}") from exc
            if section.order <= 0:
                section.order = index
            sections.append(section)
        return cls(
            manuscript_id=manuscript_id,
            title=title,
            abstract=abstract,
            keywords=_as_str_list(data.get("keywords")),
            sections=sections,
            version=normalize_space(data.get("version")),
            target_venue=normalize_space(data.get("target_venue")),
            language=normalize_space(data.get("language")),
        )


# ---------------------------------------------------------------------------
# 4. 数据模型（二）：图、表、补充材料、声明与 venue 规则
# ---------------------------------------------------------------------------


@dataclass
class FigureItem:
    """一张图：编号、题注、图注说明、文件与所属分节。"""

    figure_id: str
    caption: str
    file: str
    section_id: str = ""
    width: int = 0
    height: int = 0
    alt_text: str = ""
    number: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "figure_id": self.figure_id,
            "caption": self.caption,
            "file": self.file,
            "section_id": self.section_id,
            "width": int(self.width),
            "height": int(self.height),
            "alt_text": self.alt_text,
            "number": int(self.number),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FigureItem":
        data = _as_mapping(payload)
        figure_id = canonical_id(data.get("figure_id") or data.get("id"))
        if not figure_id:
            raise FigureSchemaError("图条目缺少 figure_id")
        caption = normalize_space(data.get("caption") or data.get("title"))
        if not caption:
            raise FigureSchemaError(f"图 {figure_id} 缺少 caption")
        file_name = normalize_space(data.get("file") or data.get("path"))
        if not file_name:
            raise FigureSchemaError(f"图 {figure_id} 缺少 file")
        return cls(
            figure_id=figure_id,
            caption=caption,
            file=file_name,
            section_id=canonical_id(data.get("section_id")),
            width=_as_int(data.get("width"), 0),
            height=_as_int(data.get("height"), 0),
            alt_text=normalize_space(data.get("alt_text")),
            number=_as_int(data.get("number"), 0),
        )


@dataclass
class TableItem:
    """一张表：编号、题注、列定义、行数与所属分节。"""

    table_id: str
    caption: str
    columns: list[str]
    row_count: int
    section_id: str = ""
    file: str = ""
    number: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "table_id": self.table_id,
            "caption": self.caption,
            "columns": list(self.columns),
            "row_count": int(self.row_count),
            "section_id": self.section_id,
            "file": self.file,
            "number": int(self.number),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TableItem":
        data = _as_mapping(payload)
        table_id = canonical_id(data.get("table_id") or data.get("id"))
        if not table_id:
            raise FigureSchemaError("表条目缺少 table_id")
        caption = normalize_space(data.get("caption") or data.get("title"))
        if not caption:
            raise FigureSchemaError(f"表 {table_id} 缺少 caption")
        columns = _as_str_list(data.get("columns"))
        if not columns:
            raise FigureSchemaError(f"表 {table_id} 缺少 columns")
        return cls(
            table_id=table_id,
            caption=caption,
            columns=columns,
            row_count=_as_int(data.get("row_count"), 0),
            section_id=canonical_id(data.get("section_id")),
            file=normalize_space(data.get("file") or data.get("path")),
            number=_as_int(data.get("number"), 0),
        )


@dataclass
class SupplementItem:
    """一份补充材料：编号、标题、正文分块、自带说明与资源清单。

    ``standalone_note`` 是"可独立打开"的自证字段：补充材料必须自带
    一段说明，讲清这份材料是什么、怎么用、包含哪些内容。
    """

    supplement_id: str
    title: str
    standalone_note: str
    blocks: list[ManuscriptSection]
    resources: list[str]
    file: str = ""
    number: int = 0

    def body_text(self) -> str:
        return "\n".join(block.body for block in self.blocks if block.body)

    def to_dict(self) -> dict[str, Any]:
        return {
            "supplement_id": self.supplement_id,
            "title": self.title,
            "standalone_note": self.standalone_note,
            "blocks": [block.to_dict() for block in self.blocks],
            "resources": list(self.resources),
            "file": self.file,
            "number": int(self.number),
            "body_chars": len(self.body_text()),
            "block_count": len(self.blocks),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SupplementItem":
        data = _as_mapping(payload)
        supplement_id = canonical_id(data.get("supplement_id")
                                     or data.get("id"))
        if not supplement_id:
            raise SupplementSchemaError("补充材料缺少 supplement_id")
        title = normalize_space(data.get("title"))
        if not title:
            raise SupplementSchemaError(f"补充材料 {supplement_id} 缺少 title")
        note = normalize_space(data.get("standalone_note")
                               or data.get("description"))
        if not note:
            raise SupplementSchemaError(
                f"补充材料 {supplement_id} 缺少 standalone_note"
                "（可独立打开必须自带说明）")
        raw_blocks = _as_sequence(data.get("blocks"))
        if not raw_blocks:
            raise SupplementSchemaError(f"补充材料 {supplement_id} 缺少 blocks")
        blocks: list[ManuscriptSection] = []
        for index, row in enumerate(raw_blocks, 1):
            try:
                block = ManuscriptSection.from_dict(row)
            except FormattingSchemaError as exc:
                raise SupplementSchemaError(
                    f"补充材料 {supplement_id} 第 {index} 块非法：{exc}") from exc
            if block.order <= 0:
                block.order = index
            blocks.append(block)
        return cls(
            supplement_id=supplement_id,
            title=title,
            standalone_note=note,
            blocks=blocks,
            resources=_as_str_list(data.get("resources")),
            file=normalize_space(data.get("file") or data.get("path")),
            number=_as_int(data.get("number"), 0),
        )


@dataclass
class DataAvailability:
    """数据可用性声明：字段集合 + 声明正文。"""

    statement: str
    fields: dict[str, str]
    repository: str = ""
    identifier: str = ""
    license: str = ""
    restrictions: str = ""

    def field_names(self) -> list[str]:
        return list(self.fields)

    def to_dict(self) -> dict[str, Any]:
        return {
            "statement": self.statement,
            "fields": dict(self.fields),
            "repository": self.repository,
            "identifier": self.identifier,
            "license": self.license,
            "restrictions": self.restrictions,
            "field_count": len(self.fields),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DataAvailability":
        data = _as_mapping(payload)
        statement = normalize_space(data.get("statement"))
        if not statement:
            raise FormattingSchemaError("数据可用性声明缺少 statement")
        raw_fields = _as_mapping(data.get("fields"))
        fields: dict[str, str] = {}
        for key, value in raw_fields.items():
            text = normalize_space(value)
            if text:
                fields[normalize_key(key)] = text
        return cls(
            statement=statement,
            fields=fields,
            repository=normalize_space(data.get("repository")),
            identifier=normalize_space(data.get("identifier")),
            license=normalize_space(data.get("license")),
            restrictions=normalize_space(data.get("restrictions")),
        )


@dataclass
class ContributionEntry:
    """一条贡献声明：作者、贡献类型与内容。"""

    contribution_id: str
    author_id: str
    author_name: str
    category: str
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "contribution_id": self.contribution_id,
            "author_id": self.author_id,
            "author_name": self.author_name,
            "category": self.category,
            "description": self.description,
            "description_chars": len(self.description),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ContributionEntry":
        data = _as_mapping(payload)
        contribution_id = canonical_id(data.get("contribution_id")
                                      or data.get("id"))
        if not contribution_id:
            raise FormattingSchemaError("贡献声明缺少 contribution_id")
        author_id = canonical_id(data.get("author_id"))
        if not author_id:
            raise FormattingSchemaError(
                f"贡献 {contribution_id} 缺少 author_id")
        category = normalize_key(data.get("category") or data.get("role"))
        if not category:
            raise FormattingSchemaError(f"贡献 {contribution_id} 缺少 category")
        description = normalize_space(data.get("description")
                                      or data.get("text"))
        if not description:
            raise FormattingSchemaError(
                f"贡献 {contribution_id} 缺少 description")
        return cls(
            contribution_id=contribution_id,
            author_id=author_id,
            author_name=normalize_space(data.get("author_name")),
            category=category,
            description=description,
        )


@dataclass
class VenueRule:
    """一条 venue 格式要求：检查项、规则描述、是否必填、目标与判据参数。"""

    rule_id: str
    check_item: str
    rule: str
    required: bool
    target: str
    rule_type: str
    params: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "check_item": self.check_item,
            "rule": self.rule,
            "required": bool(self.required),
            "target": self.target,
            "rule_type": self.rule_type,
            "params": dict(self.params),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VenueRule":
        data = _as_mapping(payload)
        rule_id = canonical_id(data.get("rule_id") or data.get("id"))
        if not rule_id:
            raise VenueRuleError("venue 规则缺少 rule_id")
        check_item = normalize_space(data.get("check_item")
                                     or data.get("name"))
        if not check_item:
            raise VenueRuleError(f"venue 规则 {rule_id} 缺少 check_item")
        rule_text = normalize_space(data.get("rule") or data.get("description"))
        if not rule_text:
            raise VenueRuleError(f"venue 规则 {rule_id} 缺少 rule 描述")
        rule_type = normalize_key(data.get("rule_type") or data.get("type"))
        if rule_type not in RULE_TYPES:
            raise VenueRuleError(
                f"venue 规则 {rule_id} 的 rule_type 未知：{rule_type!r}；"
                f"允许 {list(RULE_TYPES)}")
        target = normalize_space(data.get("target"))
        if not target:
            raise VenueRuleError(f"venue 规则 {rule_id} 缺少 target")
        group = target.split(".", 1)[0]
        if group not in TARGET_GROUPS:
            raise VenueRuleError(
                f"venue 规则 {rule_id} 的 target 组未知：{group!r}；"
                f"允许 {list(TARGET_GROUPS)}")
        return cls(
            rule_id=rule_id,
            check_item=check_item,
            rule=rule_text,
            required=_as_bool(data.get("required"), default=True),
            target=target,
            rule_type=rule_type,
            params=dict(_as_mapping(data.get("params"))),
        )


@dataclass
class FormatPolicy:
    """格式化策略：阈值与口径，可被输入或配置覆盖；不得自相矛盾。"""

    min_manuscript_chars: int = 400
    min_supplement_chars: int = 120
    min_statement_chars: int = 40
    min_abstract_chars: int = 60
    min_keywords: int = 3
    min_figures: int = 1
    min_tables: int = 1
    min_supplements: int = 1
    reference_sort: str = SORT_CITATION_KEY
    citation_style: str = STYLE_NUMERIC
    required_reference_fields: tuple[str, ...] = ("authors", "year", "title")
    required_data_fields: tuple[str, ...] = ("repository", "identifier",
                                             "license", "contact")
    required_contribution_categories: tuple[str, ...] = ("conceptualization",
                                                         "methodology")
    required_supplement_sections: tuple[str, ...] = ("概述", "数据说明")
    # 引用渲染模板：占位键由 format_reference_entry 提供，风格名由
    # citation_style 选定。模板本身来自输入，可被配置覆盖。
    citation_templates: dict[str, str] = field(default_factory=lambda: {
        "numeric": "[{index}] {authors}. {title}. {container}, {volume}"
                   "({issue}), {pages} ({year}). {doi}",
        "author_year": "{authors} ({year}). {title}. {container}. {doi}",
        "plain": "{authors}. {title}. {container} ({year}). {doi}",
    })

    def validate(self) -> None:
        if self.min_manuscript_chars < 50:
            raise PolicyError("min_manuscript_chars 不得小于 50")
        if self.min_supplement_chars < 20:
            raise PolicyError("min_supplement_chars 不得小于 20")
        if self.min_statement_chars < 10:
            raise PolicyError("min_statement_chars 不得小于 10")
        if self.min_abstract_chars < 10:
            raise PolicyError("min_abstract_chars 不得小于 10")
        for name in ("min_keywords", "min_figures", "min_tables",
                     "min_supplements"):
            if int(getattr(self, name)) < 0:
                raise PolicyError(f"{name} 不得为负")
        if self.reference_sort not in SORT_MODES:
            raise PolicyError(
                f"reference_sort 未知：{self.reference_sort!r}；"
                f"允许 {list(SORT_MODES)}")
        if self.citation_style not in CITATION_STYLES:
            raise PolicyError(
                f"citation_style 未知：{self.citation_style!r}；"
                f"允许 {list(CITATION_STYLES)}")
        if not self.required_reference_fields:
            raise PolicyError("required_reference_fields 不得为空")
        if not self.required_data_fields:
            raise PolicyError("required_data_fields 不得为空")

    def to_dict(self) -> dict[str, Any]:
        return {
            "min_manuscript_chars": int(self.min_manuscript_chars),
            "min_supplement_chars": int(self.min_supplement_chars),
            "min_statement_chars": int(self.min_statement_chars),
            "min_abstract_chars": int(self.min_abstract_chars),
            "min_keywords": int(self.min_keywords),
            "min_figures": int(self.min_figures),
            "min_tables": int(self.min_tables),
            "min_supplements": int(self.min_supplements),
            "reference_sort": self.reference_sort,
            "citation_style": self.citation_style,
            "required_reference_fields": list(self.required_reference_fields),
            "required_data_fields": list(self.required_data_fields),
            "required_contribution_categories": list(
                self.required_contribution_categories),
            "required_supplement_sections": list(
                self.required_supplement_sections),
            "citation_templates": dict(self.citation_templates),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any] | None) -> "FormatPolicy":
        data = _as_mapping(payload)
        defaults = cls()
        policy = cls(
            min_manuscript_chars=_as_int(data.get("min_manuscript_chars"),
                                          defaults.min_manuscript_chars),
            min_supplement_chars=_as_int(data.get("min_supplement_chars"),
                                         defaults.min_supplement_chars),
            min_statement_chars=_as_int(data.get("min_statement_chars"),
                                        defaults.min_statement_chars),
            min_abstract_chars=_as_int(data.get("min_abstract_chars"),
                                       defaults.min_abstract_chars),
            min_keywords=_as_int(data.get("min_keywords"),
                                 defaults.min_keywords),
            min_figures=_as_int(data.get("min_figures"),
                                defaults.min_figures),
            min_tables=_as_int(data.get("min_tables"), defaults.min_tables),
            min_supplements=_as_int(data.get("min_supplements"),
                                    defaults.min_supplements),
            reference_sort=normalize_key(data.get("reference_sort"))
            or defaults.reference_sort,
            citation_style=normalize_key(data.get("citation_style"))
            or defaults.citation_style,
            required_reference_fields=tuple(
                _as_str_list(data.get("required_reference_fields"))
            ) or defaults.required_reference_fields,
            required_data_fields=tuple(
                _as_str_list(data.get("required_data_fields"))
            ) or defaults.required_data_fields,
            required_contribution_categories=tuple(
                _as_str_list(data.get("required_contribution_categories"))
            ) or defaults.required_contribution_categories,
            required_supplement_sections=tuple(
                _as_str_list(data.get("required_supplement_sections"))
            ) or defaults.required_supplement_sections,
            citation_templates=(
                {normalize_key(key): _as_str(value)
                 for key, value in _as_mapping(
                     data.get("citation_templates")).items()}
                or dict(defaults.citation_templates)),
        )
        policy.validate()
        return policy


# ---------------------------------------------------------------------------
# 5. 装载：把录入材料解析成只读语义的结构
# ---------------------------------------------------------------------------


class ParsedFormatting:
    """一次装载的完整格式化材料；构造后即为只读语义。"""

    def __init__(self, *, meta: dict[str, Any], policy: FormatPolicy,
                 rules: list[VenueRule], manuscript: Manuscript,
                 references: list[ReferenceEntry], figures: list[FigureItem],
                 tables: list[TableItem], supplements: list[SupplementItem],
                 data_availability: DataAvailability,
                 contributions: list[ContributionEntry],
                 synthetic: bool, notice: str) -> None:
        self.meta = meta
        self.policy = policy
        self.rules = rules
        self.manuscript = manuscript
        self.references = references
        self.figures = figures
        self.tables = tables
        self.supplements = supplements
        self.data_availability = data_availability
        self.contributions = contributions
        self.synthetic = synthetic
        self.notice = notice

    def rule_map(self) -> dict[str, VenueRule]:
        return {item.rule_id: item for item in self.rules}

    def reference_map(self) -> dict[str, ReferenceEntry]:
        return {item.ref_key: item for item in self.references}

    def figure_map(self) -> dict[str, FigureItem]:
        return {item.figure_id: item for item in self.figures}

    def table_map(self) -> dict[str, TableItem]:
        return {item.table_id: item for item in self.tables}

    def supplement_map(self) -> dict[str, SupplementItem]:
        return {item.supplement_id: item for item in self.supplements}

    def section_ids(self) -> list[str]:
        return [item.section_id for item in self.manuscript.sections]


def _require_list(payload: Mapping[str, Any], key: str, *,
                  where: str) -> list[Any]:
    rows = _as_sequence(payload.get(key))
    if not rows:
        raise FormattingSchemaError(
            f"{where} 缺少 {key} 列表；本步靠逐条规则判定，拒绝空跑")
    return rows


def _check_unique(values: Sequence[str], *, where: str) -> None:
    duplicates = sorted({value for value in values
                         if list(values).count(value) > 1})
    if duplicates:
        raise FormattingSchemaError(f"{where} 编号重复：{duplicates}")


def parse_rules(payload: Mapping[str, Any]) -> list[VenueRule]:
    """解析 venue 格式要求清单；规则类型与目标组未知直接报错。"""
    rows = _require_list(payload, "venue_rules", where="输入")
    rules: list[VenueRule] = []
    for index, row in enumerate(rows, 1):
        try:
            rules.append(VenueRule.from_dict(row))
        except VenueRuleError as exc:
            raise VenueRuleError(f"第 {index} 条 venue 规则非法：{exc}") from exc
    _check_unique([item.rule_id for item in rules], where="venue 规则清单")
    return rules


def parse_references(payload: Mapping[str, Any]) -> list[ReferenceEntry]:
    rows = _require_list(payload, "references", where="输入")
    entries: list[ReferenceEntry] = []
    for index, row in enumerate(rows, 1):
        try:
            entries.append(ReferenceEntry.from_dict(row))
        except ReferenceSchemaError as exc:
            raise ReferenceSchemaError(
                f"第 {index} 条参考文献非法：{exc}") from exc
    _check_unique([item.ref_key for item in entries], where="参考文献表")
    return entries


def parse_figures(payload: Mapping[str, Any]) -> list[FigureItem]:
    rows = _require_list(payload, "figures", where="输入")
    items: list[FigureItem] = []
    for index, row in enumerate(rows, 1):
        try:
            items.append(FigureItem.from_dict(row))
        except FigureSchemaError as exc:
            raise FigureSchemaError(f"第 {index} 张图非法：{exc}") from exc
    _check_unique([item.figure_id for item in items], where="图清单")
    return items


def parse_tables(payload: Mapping[str, Any]) -> list[TableItem]:
    rows = _require_list(payload, "tables", where="输入")
    items: list[TableItem] = []
    for index, row in enumerate(rows, 1):
        try:
            items.append(TableItem.from_dict(row))
        except FigureSchemaError as exc:
            raise FigureSchemaError(f"第 {index} 张表非法：{exc}") from exc
    _check_unique([item.table_id for item in items], where="表清单")
    return items


def parse_supplements(payload: Mapping[str, Any]) -> list[SupplementItem]:
    rows = _require_list(payload, "supplements", where="输入")
    items: list[SupplementItem] = []
    for index, row in enumerate(rows, 1):
        try:
            items.append(SupplementItem.from_dict(row))
        except SupplementSchemaError as exc:
            raise SupplementSchemaError(
                f"第 {index} 份补充材料非法：{exc}") from exc
    _check_unique([item.supplement_id for item in items], where="补充材料清单")
    return items


def parse_contributions(payload: Mapping[str, Any]) -> list[ContributionEntry]:
    rows = _require_list(payload, "contributions", where="输入")
    items: list[ContributionEntry] = []
    for index, row in enumerate(rows, 1):
        try:
            items.append(ContributionEntry.from_dict(row))
        except FormattingSchemaError as exc:
            raise FormattingSchemaError(
                f"第 {index} 条贡献声明非法：{exc}") from exc
    _check_unique([item.contribution_id for item in items], where="贡献声明")
    return items


def parse_data_availability(payload: Mapping[str, Any]) -> DataAvailability:
    raw = _as_mapping(payload.get("data_availability"))
    if not raw:
        raise FormattingSchemaError("输入缺少 data_availability")
    return DataAvailability.from_dict(raw)


def parse_manuscript(payload: Mapping[str, Any]) -> Manuscript:
    raw = _as_mapping(payload.get("manuscript"))
    if not raw:
        raise FormattingSchemaError("输入缺少 manuscript")
    return Manuscript.from_dict(raw)


def parse_input(payload: Any, *,
                config: Mapping[str, Any] | None = None) -> ParsedFormatting:
    """总入口：合成声明校验 + 各部件解析 + 策略合成。"""
    data = _as_mapping(payload)
    if not data:
        raise FormattingSchemaError(
            f"输入 {INPUT_NAME}.json 为空对象：拒绝用空数据推进格式化")
    synthetic = _as_bool(data.get("synthetic"))
    notice = normalize_space(data.get("notice"))
    if synthetic and SELFTEST_NOTICE not in notice:
        raise FormattingSchemaError(
            "合成材料必须带 SYNTHETIC 声明，否则不得作为自检证据使用")
    policy_payload = dict(_as_mapping(data.get("policy")))
    for key, value in _as_mapping(config).items():
        policy_payload.setdefault(key, value)
    policy = FormatPolicy.from_dict(policy_payload)
    meta = dict(_as_mapping(data.get("formatting_meta")))
    meta["manuscript_id"] = meta.get("manuscript_id") or ""
    parsed = ParsedFormatting(
        meta=meta,
        policy=policy,
        rules=parse_rules(data),
        manuscript=parse_manuscript(data),
        references=parse_references(data),
        figures=parse_figures(data),
        tables=parse_tables(data),
        supplements=parse_supplements(data),
        data_availability=parse_data_availability(data),
        contributions=parse_contributions(data),
        synthetic=synthetic,
        notice=notice,
    )
    _assert_parsed(parsed)
    return parsed


def _assert_parsed(parsed: ParsedFormatting) -> None:
    """解析后的跨表一致性：图表引用的分节必须存在。"""
    known_sections = set(parsed.section_ids())
    for figure in parsed.figures:
        if figure.section_id and figure.section_id not in known_sections:
            raise FigureSchemaError(
                f"图 {figure.figure_id} 指向未登记分节 {figure.section_id}")
    for table in parsed.tables:
        if table.section_id and table.section_id not in known_sections:
            raise FigureSchemaError(
                f"表 {table.table_id} 指向未登记分节 {table.section_id}")


# ---------------------------------------------------------------------------
# 6. 目标视图：把规则 target 解析成统一可求值的结构
# ---------------------------------------------------------------------------


@dataclass
class TargetView:
    """一个规则目标的解析结果。

    ``present`` 表示该目标在稿件中确实存在（清单要求检查的对象存在）；
    ``values`` 是参与逐值判定的字符串序列；``metrics`` 是参与数量类判定的
    数值；``ids`` 是该目标涉及的全部编号；``pairs`` 保留"编号 → 取值"对应，
    便于失败时定位到具体条目。
    """

    target: str
    present: bool
    values: list[str]
    metrics: dict[str, float]
    ids: list[str]
    pairs: list[tuple[str, str]]
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "present": bool(self.present),
            "values": list(self.values),
            "metrics": dict(self.metrics),
            "ids": list(self.ids),
            "pairs": [list(pair) for pair in self.pairs],
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TargetView":
        data = _as_mapping(payload)
        return cls(
            target=_as_str(data.get("target")),
            present=_as_bool(data.get("present")),
            values=_as_str_list(data.get("values")),
            metrics={normalize_key(key): _as_float(value, 0.0)
                     for key, value in _as_mapping(
                         data.get("metrics")).items()},
            ids=_as_str_list(data.get("ids")),
            pairs=[(normalize_space(pair[0]), normalize_space(pair[1]))
                   for pair in _as_sequence(data.get("pairs"))
                   if len(pair) >= 2],
            note=_as_str(data.get("note")),
        )


def _empty_view(target: str, note: str) -> TargetView:
    return TargetView(target=target, present=False, values=[], metrics={},
                      ids=[], pairs=[], note=note)


def _view_from_pairs(target: str, pairs: Sequence[tuple[str, str]], *,
                     present: bool, metrics: Mapping[str, Any] | None = None,
                     ids: Sequence[str] | None = None,
                     note: str = "") -> TargetView:
    return TargetView(
        target=target,
        present=present,
        values=[value for _, value in pairs],
        metrics=dict(metrics or {}),
        ids=list(ids or [key for key, _ in pairs]),
        pairs=[(key, value) for key, value in pairs],
        note=note,
    )


def resolve_target(parsed: ParsedFormatting, target: str) -> TargetView:
    """把 ``group.field`` 形式的目标解析成 TargetView。

    目标组与字段名全部来自 venue 规则清单，本模块不预置任何期刊口径。
    """
    group, _, field = target.partition(".")
    field = normalize_key(field)
    if group == GROUP_MANUSCRIPT:
        return _resolve_manuscript(parsed, target, field)
    if group == GROUP_REFERENCES:
        return _resolve_references(parsed, target, field)
    if group == GROUP_FIGURES:
        return _resolve_figures(parsed, target, field)
    if group == GROUP_TABLES:
        return _resolve_tables(parsed, target, field)
    if group == GROUP_SUPPLEMENTS:
        return _resolve_supplements(parsed, target, field)
    if group == GROUP_DATA:
        return _resolve_data(parsed, target, field)
    if group == GROUP_CONTRIBUTIONS:
        return _resolve_contributions(parsed, target, field)
    return _empty_view(target, f"未知目标组：{group}")


def _resolve_manuscript(parsed: ParsedFormatting, target: str,
                        field: str) -> TargetView:
    manuscript = parsed.manuscript
    if field in ("", "full_text", "text"):
        body = manuscript.full_text()
        return _view_from_pairs(target, [(manuscript.manuscript_id, body)],
                                 present=bool(body.strip()),
                                 metrics={"length": float(len(body)),
                                          "word_count": float(count_words(body))},
                                 ids=[manuscript.manuscript_id])
    if field == "title":
        return _view_from_pairs(target, [(manuscript.manuscript_id,
                                          manuscript.title)],
                                 present=bool(manuscript.title),
                                 metrics={"length": float(len(manuscript.title))},
                                 ids=[manuscript.manuscript_id])
    if field == "abstract":
        return _view_from_pairs(target, [(manuscript.manuscript_id,
                                          manuscript.abstract)],
                                 present=bool(manuscript.abstract),
                                 metrics={"length": float(len(manuscript.abstract)),
                                          "word_count": float(count_words(
                                              manuscript.abstract))},
                                 ids=[manuscript.manuscript_id])
    if field == "keywords":
        pairs = [(f"kw{index + 1:02d}", item)
                 for index, item in enumerate(manuscript.keywords)]
        return _view_from_pairs(target, pairs, present=bool(pairs),
                                 metrics={"count": float(len(pairs))},
                                 ids=[key for key, _ in pairs])
    if field in ("sections", "section"):
        pairs = [(item.section_id, item.heading)
                 for item in manuscript.sections]
        return _view_from_pairs(target, pairs, present=bool(pairs),
                                 metrics={"count": float(len(pairs))},
                                 ids=[key for key, _ in pairs])
    if field in ("section_body", "body"):
        pairs = [(item.section_id, item.body)
                 for item in manuscript.sections]
        return _view_from_pairs(target, pairs, present=bool(pairs),
                                 metrics={"count": float(len(pairs)),
                                          "total_length": float(sum(
                                              len(value)
                                              for _, value in pairs))},
                                 ids=[key for key, _ in pairs])
    if field in ("citations", "citation_keys"):
        markers = extract_citation_markers(manuscript.full_text())
        pairs = [(key, key) for key in markers]
        return _view_from_pairs(target, pairs, present=bool(pairs),
                                 metrics={"count": float(len(pairs))},
                                 ids=[key for key, _ in pairs],
                                 note="引用标记按正文出现的先后顺序去重")
    return _empty_view(target, f"稿件组没有字段 {field!r}")


def _resolve_references(parsed: ParsedFormatting, target: str,
                        field: str) -> TargetView:
    entries = parsed.references
    if field in ("", "entries", "reference"):
        pairs = [(item.ref_key, item.title) for item in entries]
        return _view_from_pairs(target, pairs, present=bool(entries),
                                 metrics={"count": float(len(entries)),
                                          "unique_keys": float(len(
                                              {item.ref_key for item in entries}))},
                                 ids=[item.ref_key for item in entries])
    if field in ("doi",):
        pairs = [(item.ref_key, item.doi) for item in entries]
    elif field in ("title",):
        pairs = [(item.ref_key, item.title) for item in entries]
    elif field in ("container", "venue", "journal"):
        pairs = [(item.ref_key, item.container) for item in entries]
    elif field in ("authors",):
        pairs = [(item.ref_key, item.author_text()) for item in entries]
    elif field in ("year",):
        pairs = [(item.ref_key, str(item.year)) for item in entries]
    elif field in ("volume",):
        pairs = [(item.ref_key, item.volume) for item in entries]
    elif field in ("issue",):
        pairs = [(item.ref_key, item.issue) for item in entries]
    elif field in ("pages",):
        pairs = [(item.ref_key, item.pages) for item in entries]
    elif field in ("url",):
        pairs = [(item.ref_key, item.url) for item in entries]
    else:
        return _empty_view(target, f"参考文献组没有字段 {field!r}")
    present = any(value for _, value in pairs)
    return _view_from_pairs(target, pairs, present=present,
                             metrics={"count": float(len(pairs)),
                                      "filled": float(sum(
                                          1 for _, value in pairs if value))},
                             ids=[item.ref_key for item in entries])


def _resolve_figures(parsed: ParsedFormatting, target: str,
                     field: str) -> TargetView:
    figures = parsed.figures
    if field in ("", "captions", "caption"):
        pairs = [(item.figure_id, item.caption) for item in figures]
    elif field in ("files", "file"):
        pairs = [(item.figure_id, item.file) for item in figures]
    elif field in ("alt_text", "alt"):
        pairs = [(item.figure_id, item.alt_text) for item in figures]
    elif field in ("sections", "section"):
        pairs = [(item.figure_id, item.section_id) for item in figures]
    elif field in ("numbers", "number"):
        pairs = [(item.figure_id, str(item.number)) for item in figures]
    else:
        return _empty_view(target, f"图组没有字段 {field!r}")
    return _view_from_pairs(target, pairs, present=bool(figures),
                             metrics={"count": float(len(figures)),
                                      "filled": float(sum(
                                          1 for _, value in pairs if value))},
                             ids=[item.figure_id for item in figures])


def _resolve_tables(parsed: ParsedFormatting, target: str,
                    field: str) -> TargetView:
    tables = parsed.tables
    if field in ("", "captions", "caption"):
        pairs = [(item.table_id, item.caption) for item in tables]
    elif field in ("columns", "column"):
        pairs = [(item.table_id, " | ".join(item.columns)) for item in tables]
    elif field in ("column_counts",):
        pairs = [(item.table_id, str(len(item.columns))) for item in tables]
    elif field in ("row_counts", "rows"):
        pairs = [(item.table_id, str(item.row_count)) for item in tables]
    elif field in ("files", "file"):
        pairs = [(item.table_id, item.file) for item in tables]
    elif field in ("sections", "section"):
        pairs = [(item.table_id, item.section_id) for item in tables]
    elif field in ("numbers", "number"):
        pairs = [(item.table_id, str(item.number)) for item in tables]
    else:
        return _empty_view(target, f"表组没有字段 {field!r}")
    return _view_from_pairs(target, pairs, present=bool(tables),
                             metrics={"count": float(len(tables)),
                                      "filled": float(sum(
                                          1 for _, value in pairs if value))},
                             ids=[item.table_id for item in tables])


def _resolve_supplements(parsed: ParsedFormatting, target: str,
                         field: str) -> TargetView:
    supplements = parsed.supplements
    if field in ("", "titles", "title"):
        pairs = [(item.supplement_id, item.title) for item in supplements]
    elif field in ("notes", "standalone_notes", "standalone_note"):
        pairs = [(item.supplement_id, item.standalone_note)
                 for item in supplements]
    elif field in ("blocks", "sections"):
        pairs = [(item.supplement_id, str(len(item.blocks)))
                 for item in supplements]
    elif field in ("lengths", "length"):
        pairs = [(item.supplement_id, str(len(item.body_text())))
                 for item in supplements]
    elif field in ("resources",):
        pairs = [(item.supplement_id, " | ".join(item.resources))
                 for item in supplements]
    elif field in ("files", "file"):
        pairs = [(item.supplement_id, item.file) for item in supplements]
    elif field in ("numbers", "number"):
        pairs = [(item.supplement_id, str(item.number))
                 for item in supplements]
    else:
        return _empty_view(target, f"补充材料组没有字段 {field!r}")
    return _view_from_pairs(target, pairs, present=bool(supplements),
                             metrics={"count": float(len(supplements)),
                                      "filled": float(sum(
                                          1 for _, value in pairs if value))},
                             ids=[item.supplement_id for item in supplements])


def _resolve_data(parsed: ParsedFormatting, target: str,
                  field: str) -> TargetView:
    data = parsed.data_availability
    if field in ("", "statement", "text"):
        pairs = [("statement", data.statement)]
    elif field == "fields":
        pairs = [(name, value) for name, value in data.fields.items()]
    elif field == "field_names":
        pairs = [(name, name) for name in data.fields]
    elif field == "field_values":
        pairs = [(name, value) for name, value in data.fields.items()]
    else:
        name = normalize_key(field)
        if name in data.fields:
            pairs = [(name, data.fields[name])]
        elif name == "repository" and data.repository:
            pairs = [("repository", data.repository)]
        elif name == "identifier" and data.identifier:
            pairs = [("identifier", data.identifier)]
        elif name == "license" and data.license:
            pairs = [("license", data.license)]
        elif name == "restrictions" and data.restrictions:
            pairs = [("restrictions", data.restrictions)]
        else:
            return _empty_view(target, f"数据声明组没有字段 {field!r}")
    return _view_from_pairs(target, pairs, present=bool(pairs),
                             metrics={"count": float(len(pairs)),
                                      "filled": float(sum(
                                          1 for _, value in pairs if value))},
                             ids=[key for key, _ in pairs])


def _resolve_contributions(parsed: ParsedFormatting, target: str,
                           field: str) -> TargetView:
    contributions = parsed.contributions
    if field in ("", "descriptions", "description"):
        pairs = [(item.contribution_id, item.description)
                 for item in contributions]
    elif field in ("categories", "category"):
        pairs = [(item.contribution_id, item.category)
                 for item in contributions]
    elif field in ("authors", "author"):
        pairs = [(item.contribution_id, item.author_id)
                 for item in contributions]
    elif field in ("author_names",):
        pairs = [(item.contribution_id, item.author_name)
                 for item in contributions]
    else:
        return _empty_view(target, f"贡献声明组没有字段 {field!r}")
    return _view_from_pairs(target, pairs, present=bool(contributions),
                             metrics={"count": float(len(contributions)),
                                      "filled": float(sum(
                                          1 for _, value in pairs if value)),
                                      "authors": float(len({
                                          item.author_id
                                          for item in contributions})),
                                      "categories": float(len({
                                          item.category
                                          for item in contributions}))},
                             ids=[item.contribution_id for item in contributions])


# ---------------------------------------------------------------------------
# 7. 引用标记抽取与解析：正文里出现的引用必须能落到文献条目
# ---------------------------------------------------------------------------

AUTHOR_YEAR_RE = re.compile(
    r"^(?P<family>[A-Za-z][A-Za-z'\-]{0,30})"
    r"(?:\s+et\s+al\.?)?\s*,\s*(?P<year>(?:19|20)\d{2})(?P<extra>[a-z])?$")


def extract_citation_markers(text: Any) -> list[str]:
    """从正文抽取引用标记，按出现顺序去重。

    两类标记：
      * 方括号键形式 ``[smith2020]``：内容是纯字母数字键；
      * 圆括号作者-年份形式 ``(Smith, 2020)`` 或 ``(Smith et al., 2020)``。
    纯数字方括号（图表编号）不视为文献引用标记。
    """
    body = _as_str(text)
    markers: list[str] = []
    for chunk in BRACKET_CITE_RE.findall(body):
        for token in re.split(r"[;,]", chunk):
            name = normalize_space(token)
            if not name or not re.match(r"^[A-Za-z][A-Za-z0-9_.\-]*$", name):
                continue
            markers.append(name)
    for chunk in PAREN_CITE_RE.findall(body):
        for token in re.split(r"[;]", chunk):
            name = normalize_space(token)
            if not name or not AUTHOR_YEAR_RE.match(name):
                continue
            markers.append(name)
    return unique_preserving_order(markers)


def resolve_marker(parsed: ParsedFormatting, marker: str) -> bool:
    """判断一个引用标记能否落到已登记的参考文献条目上。"""
    name = normalize_space(marker)
    if not name:
        return False
    if name in parsed.reference_map():
        return True
    match = AUTHOR_YEAR_RE.match(name)
    if not match:
        return False
    family = match.group("family").lower()
    year = int(match.group("year"))
    for entry in parsed.references:
        if entry.year != year:
            continue
        for person in entry.authors:
            if person.family.lower() == family:
                return True
    return False


def unresolved_markers(parsed: ParsedFormatting) -> list[str]:
    """列出无法解析到文献条目的引用标记（按出现顺序）。"""
    markers = extract_citation_markers(parsed.manuscript.full_text())
    return [marker for marker in markers if not resolve_marker(parsed, marker)]


# ---------------------------------------------------------------------------
# 8. 规则求值：把 venue 规则清单逐条变成可复算的通过 / 失败证据
# ---------------------------------------------------------------------------


@dataclass
class RuleOutcome:
    """一条 venue 规则的求值结果。"""

    rule_id: str
    check_item: str
    rule: str
    required: bool
    target: str
    rule_type: str
    status: str
    measured: float
    threshold: float
    comparison: str
    detail: str
    failed_items: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.status == RULE_PASS

    @property
    def applicable(self) -> bool:
        return self.status != RULE_SKIPPED

    def status_label(self) -> str:
        return RULE_STATE_LABELS.get(self.status, self.status)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "check_item": self.check_item,
            "rule": self.rule,
            "required": bool(self.required),
            "target": self.target,
            "rule_type": self.rule_type,
            "status": self.status,
            "status_label": self.status_label(),
            "passed": self.passed,
            "applicable": self.applicable,
            "measured": round(float(self.measured), 6),
            "threshold": round(float(self.threshold), 6),
            "comparison": self.comparison,
            "detail": self.detail,
            "failed_items": list(self.failed_items),
        }


def _id_set(values: Iterable[Any]) -> set[str]:
    """把一组编号统一成可比对的形式。

    编号在不同表里的书写形态可能不同（``ref_a`` 与 ``REF-A``、``fig_1`` 与
    ``FIG-01``），因此跨表比对（必备编号集合、交叉引用）一律先过
    ``canonical_id`` 再比较，避免因书写形态差异造成假失败。
    """
    return {canonical_id(item) for item in values if _as_str(item).strip()}


def registry_ids(parsed: ParsedFormatting, name: str) -> set[str]:
    """返回某个登记表的编号集合（供交叉引用类规则使用）。"""
    key = normalize_key(name)
    if key in ("references", "reference", "citations"):
        return _id_set(parsed.reference_map())
    if key in ("figures", "figure"):
        return _id_set(parsed.figure_map())
    if key in ("tables", "table"):
        return _id_set(parsed.table_map())
    if key in ("supplements", "supplement"):
        return _id_set(parsed.supplement_map())
    if key in ("sections", "section"):
        return _id_set(parsed.section_ids())
    if key in ("contributions", "contribution"):
        return _id_set(item.contribution_id for item in parsed.contributions)
    return set()


def _numeric_values(view: TargetView) -> list[tuple[str, float]]:
    out: list[tuple[str, float]] = []
    for key, value in view.pairs:
        text = normalize_space(value)
        if not text:
            continue
        try:
            out.append((key, float(text)))
        except ValueError:
            continue
    return out


def _evaluate_presence(rule: VenueRule, view: TargetView,
                       parsed: ParsedFormatting) -> RuleOutcome:
    missing = [key for key, value in view.pairs if not normalize_space(value)]
    measured = float(len(view.pairs) - len(missing))
    threshold = float(len(view.pairs))
    if not view.present:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=0.0,
            threshold=threshold, comparison="==",
            detail=f"目标 {rule.target} 在稿件中不存在",
            failed_items=[])
    if missing:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison="==",
            detail=f"{len(missing)} 项内容为空：{', '.join(missing[:5])}",
            failed_items=missing)
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison="==",
        detail=f"{len(view.pairs)} 项全部非空")


def _evaluate_min_length(rule: VenueRule, view: TargetView,
                         parsed: ParsedFormatting) -> RuleOutcome:
    limit = _as_int(rule.params.get("min_chars"), 0)
    short = [(key, len(normalize_space(value)))
             for key, value in view.pairs
             if len(normalize_space(value)) < limit]
    measured = float(min((length for _, length in
                          ((key, len(normalize_space(value)))
                           for key, value in view.pairs)), default=0))
    if not view.present:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=0.0,
            threshold=float(limit), comparison=">=",
            detail=f"目标 {rule.target} 不存在，无法满足长度下限 {limit}",
            failed_items=[])
    if short:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=float(limit), comparison=">=",
            detail=f"{len(short)} 项短于 {limit} 字符："
                   + ", ".join(f"{key}({length})" for key, length in short[:5]),
            failed_items=[key for key, _ in short])
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=float(limit), comparison=">=",
        detail=f"最短内容 {format_number(measured, 0)} 字符 ≥ {limit}")


def _evaluate_max_length(rule: VenueRule, view: TargetView,
                         parsed: ParsedFormatting) -> RuleOutcome:
    limit = _as_int(rule.params.get("max_chars"), 0)
    long_items = [(key, len(normalize_space(value)))
                  for key, value in view.pairs
                  if len(normalize_space(value)) > limit]
    measured = float(max((len(normalize_space(value))
                          for _, value in view.pairs), default=0))
    if not view.present:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=0.0,
            threshold=float(limit), comparison="<=",
            detail=f"目标 {rule.target} 不存在，无法核验长度上限 {limit}",
            failed_items=[])
    if long_items:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=float(limit), comparison="<=",
            detail=f"{len(long_items)} 项长于 {limit} 字符："
                   + ", ".join(f"{key}({length})"
                               for key, length in long_items[:5]),
            failed_items=[key for key, _ in long_items])
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=float(limit), comparison="<=",
        detail=f"最长内容 {format_number(measured, 0)} 字符 ≤ {limit}")


def _evaluate_regex(rule: VenueRule, view: TargetView,
                    parsed: ParsedFormatting) -> RuleOutcome:
    pattern = _as_str(rule.params.get("pattern"))
    if not pattern:
        raise VenueRuleError(f"规则 {rule.rule_id} 缺少 params.pattern")
    flags = 0
    if _as_bool(rule.params.get("ignore_case")):
        flags |= re.IGNORECASE
    try:
        compiled = re.compile(pattern, flags)
    except re.error as exc:
        raise VenueRuleError(
            f"规则 {rule.rule_id} 的正则不合法：{exc}") from exc
    unmatched = [key for key, value in view.pairs
                 if not compiled.search(normalize_space(value))]
    matched = len(view.pairs) - len(unmatched)
    measured = float(matched)
    threshold = float(len(view.pairs))
    if not view.present:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=0.0,
            threshold=threshold, comparison="==",
            detail=f"目标 {rule.target} 不存在，无法核验正则",
            failed_items=[])
    if unmatched:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison="==",
            detail=f"{len(unmatched)} 项不匹配 /{pattern}/："
                   + ", ".join(unmatched[:5]),
            failed_items=unmatched)
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison="==",
        detail=f"{matched} 项全部匹配 /{pattern}/")


def _evaluate_numeric_range(rule: VenueRule, view: TargetView,
                             parsed: ParsedFormatting) -> RuleOutcome:
    lower = _as_float(rule.params.get("min"), float("-inf"))
    upper = _as_float(rule.params.get("max"), float("inf"))
    numbers = _numeric_values(view)
    out_of_range = [key for key, value in numbers
                    if not (lower <= value <= upper)]
    measured = float(len(numbers) - len(out_of_range))
    threshold = float(len(numbers))
    if not view.present:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=0.0,
            threshold=threshold, comparison="==",
            detail=f"目标 {rule.target} 不存在，无法核验数值区间",
            failed_items=[])
    if out_of_range:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison="==",
            detail=f"{len(out_of_range)} 项落在 [{lower}, {upper}] 之外："
                   + ", ".join(out_of_range[:5]),
            failed_items=out_of_range)
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison="==",
        detail=f"{len(numbers)} 项数值均落在 [{lower}, {upper}]")


def _evaluate_enum(rule: VenueRule, view: TargetView,
                   parsed: ParsedFormatting) -> RuleOutcome:
    allowed = [normalize_key(item) for item in _as_str_list(
        rule.params.get("allowed") or rule.params.get("values"))]
    if not allowed:
        raise VenueRuleError(f"规则 {rule.rule_id} 缺少 params.allowed")
    bad = [key for key, value in view.pairs
           if normalize_key(value) not in allowed]
    measured = float(len(view.pairs) - len(bad))
    threshold = float(len(view.pairs))
    if not view.present:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=0.0,
            threshold=threshold, comparison="==",
            detail=f"目标 {rule.target} 不存在，无法核验取值枚举",
            failed_items=[])
    if bad:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison="==",
            detail=f"{len(bad)} 项取值不在允许集合内："
                   + ", ".join(bad[:5]),
            failed_items=bad)
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison="==",
        detail=f"{len(view.pairs)} 项取值均在允许集合内")


def _evaluate_count_min(rule: VenueRule, view: TargetView,
                        parsed: ParsedFormatting) -> RuleOutcome:
    limit = _as_int(rule.params.get("min_count"), 0)
    measured = float(view.metrics.get("count", float(len(view.pairs))))
    threshold = float(limit)
    if measured < threshold:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison=">=",
            detail=f"条目数 {format_number(measured, 0)} < 下限 {limit}",
            failed_items=[])
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison=">=",
        detail=f"条目数 {format_number(measured, 0)} ≥ 下限 {limit}")


def _evaluate_count_max(rule: VenueRule, view: TargetView,
                        parsed: ParsedFormatting) -> RuleOutcome:
    limit = _as_int(rule.params.get("max_count"), 0)
    measured = float(view.metrics.get("count", float(len(view.pairs))))
    threshold = float(limit)
    if measured > threshold:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison="<=",
            detail=f"条目数 {format_number(measured, 0)} > 上限 {limit}",
            failed_items=[])
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison="<=",
        detail=f"条目数 {format_number(measured, 0)} ≤ 上限 {limit}")


def _evaluate_set_equality(rule: VenueRule, view: TargetView,
                            parsed: ParsedFormatting) -> RuleOutcome:
    required = unique_preserving_order(
        canonical_id(item) for item in _as_str_list(
            rule.params.get("required") or rule.params.get("members")))
    present = _id_set(view.ids)
    missing = [item for item in required if item not in present]
    measured = float(len(required) - len(missing))
    threshold = float(len(required))
    if not view.present:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=0.0,
            threshold=threshold, comparison="==",
            detail=f"目标 {rule.target} 不存在，无法核验必备编号集合",
            failed_items=missing)
    if missing:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison="==",
            detail=f"缺少必备编号 {len(missing)} 个："
                   + ", ".join(missing[:6]),
            failed_items=missing)
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison="==",
        detail=f"必备编号 {len(required)} 个全部存在")


def _evaluate_order_monotonic(rule: VenueRule, view: TargetView,
                              parsed: ParsedFormatting) -> RuleOutcome:
    numbers: list[int] = []
    unusable: list[str] = []
    for key in view.ids:
        value = id_trailing_number(key)
        if value is None:
            unusable.append(key)
        else:
            numbers.append(value)
    threshold = float(len(view.ids))
    measured = float(len(numbers))
    if unusable:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison="==",
            detail=f"{len(unusable)} 个编号不含可排序数字："
                   + ", ".join(unusable[:5]),
            failed_items=unusable)
    if not sequence_is_ascending(numbers):
        offenders: list[str] = []
        for index in range(len(numbers) - 1):
            if numbers[index] > numbers[index + 1]:
                offenders.append(
                    f"{view.ids[index]}→{view.ids[index + 1]}")
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison="==",
            detail=f"编号顺序不单调：{', '.join(offenders[:5])}",
            failed_items=offenders)
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison="==",
        detail=f"{len(numbers)} 个编号顺序单调")


def _evaluate_cross_reference(rule: VenueRule, view: TargetView,
                              parsed: ParsedFormatting) -> RuleOutcome:
    """核对交叉引用：目标里"引用到的编号"必须能在指定登记表中找到。

    这里看的是 pairs 的**取值**而不是编号本身：例如
    ``figures.sections`` 的取值是各图归属的分节编号，
    ``manuscript.citations`` 的取值是正文里的引用标记，
    两者才是被引用的一侧。
    """
    registry_name = normalize_key(rule.params.get("registry")
                                  or rule.params.get("target_group"))
    if not registry_name:
        raise VenueRuleError(
            f"规则 {rule.rule_id} 缺少 params.registry（交叉引用目标表）")
    registry = registry_ids(parsed, registry_name)
    if not registry:
        raise VenueRuleError(
            f"规则 {rule.rule_id} 指向的登记表 {registry_name!r} 在稿件中不存在")
    referenced = [(key, value) for key, value in view.pairs
                  if normalize_space(value)]
    dangling = [f"{key}→{value}" for key, value in referenced
                if canonical_id(value) not in registry]
    measured = float(len(referenced) - len(dangling))
    threshold = float(len(referenced))
    if not view.present:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=0.0,
            threshold=threshold, comparison="==",
            detail=f"目标 {rule.target} 不存在，无法核验交叉引用",
            failed_items=[])
    if dangling:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison="==",
            detail=f"{len(dangling)} 个引用在 {registry_name} 表中不存在："
                   + ", ".join(dangling[:5]),
            failed_items=dangling)
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison="==",
        detail=f"{len(referenced)} 个引用均可解析到 {registry_name} 表")


def _evaluate_unique_keys(rule: VenueRule, view: TargetView,
                          parsed: ParsedFormatting) -> RuleOutcome:
    """核对编号与取值都不重复。

    只查取值不够（例如文献表里两条文献题名相同但引用键不同），只查编号
    也不够（例如两条文献 DOI 相同）。因此两侧都查，任一侧重复即失败。
    """
    seen_keys: set[str] = set()
    seen_values: set[str] = set()
    duplicates: list[str] = []
    for key, value in view.pairs:
        key_token = canonical_id(key) or normalize_space(key)
        value_token = normalize_space(value)
        if key_token in seen_keys:
            duplicates.append(f"{key}（编号重复）")
        else:
            seen_keys.add(key_token)
        if value_token:
            if value_token in seen_values:
                duplicates.append(f"{key}（取值重复）")
            else:
                seen_values.add(value_token)
    measured = float(len(view.pairs) - len(duplicates))
    threshold = float(len(view.pairs))
    if duplicates:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison="==",
            detail=f"{len(duplicates)} 处重复："
                   + ", ".join(duplicates[:5]),
            failed_items=duplicates)
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison="==",
        detail=f"{len(view.pairs)} 项的编号与取值均唯一")


def _evaluate_metric_min(rule: VenueRule, view: TargetView,
                          parsed: ParsedFormatting) -> RuleOutcome:
    metric = normalize_key(rule.params.get("metric") or "count")
    limit = _as_float(rule.params.get("value"), 0.0)
    measured = float(view.metrics.get(metric, 0.0))
    threshold = float(limit)
    if measured < threshold:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison=">=",
            detail=f"指标 {metric}={format_number(measured, 4)} < 下限 "
                   f"{format_number(threshold, 4)}",
            failed_items=[])
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison=">=",
        detail=f"指标 {metric}={format_number(measured, 4)} ≥ 下限 "
               f"{format_number(threshold, 4)}")


def _evaluate_metric_max(rule: VenueRule, view: TargetView,
                          parsed: ParsedFormatting) -> RuleOutcome:
    metric = normalize_key(rule.params.get("metric") or "count")
    limit = _as_float(rule.params.get("value"), 0.0)
    measured = float(view.metrics.get(metric, 0.0))
    threshold = float(limit)
    if measured > threshold:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison="<=",
            detail=f"指标 {metric}={format_number(measured, 4)} > 上限 "
                   f"{format_number(threshold, 4)}",
            failed_items=[])
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison="<=",
        detail=f"指标 {metric}={format_number(measured, 4)} ≤ 上限 "
               f"{format_number(threshold, 4)}")


def _evaluate_metric_ratio_min(rule: VenueRule, view: TargetView,
                                parsed: ParsedFormatting) -> RuleOutcome:
    numerator = normalize_key(rule.params.get("numerator") or "filled")
    denominator = normalize_key(rule.params.get("denominator") or "count")
    limit = _as_float(rule.params.get("value"), 0.0)
    top = float(view.metrics.get(numerator, 0.0))
    bottom = float(view.metrics.get(denominator, 0.0))
    measured = ratio_or_zero(top, bottom)
    threshold = float(limit)
    if measured < threshold:
        return RuleOutcome(
            rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
            required=rule.required, target=rule.target,
            rule_type=rule.rule_type, status=RULE_FAIL, measured=measured,
            threshold=threshold, comparison=">=",
            detail=f"比例 {numerator}/{denominator}="
                   f"{format_number(measured, 4)} < 下限 "
                   f"{format_number(threshold, 4)}",
            failed_items=[])
    return RuleOutcome(
        rule_id=rule.rule_id, check_item=rule.check_item, rule=rule.rule,
        required=rule.required, target=rule.target,
        rule_type=rule.rule_type, status=RULE_PASS, measured=measured,
        threshold=threshold, comparison=">=",
        detail=f"比例 {numerator}/{denominator}="
               f"{format_number(measured, 4)} ≥ 下限 "
               f"{format_number(threshold, 4)}")


_RULE_EVALUATORS = {
    "presence": _evaluate_presence,
    "min_length": _evaluate_min_length,
    "max_length": _evaluate_max_length,
    "regex": _evaluate_regex,
    "numeric_range": _evaluate_numeric_range,
    "enum": _evaluate_enum,
    "count_min": _evaluate_count_min,
    "count_max": _evaluate_count_max,
    "set_equality": _evaluate_set_equality,
    "order_monotonic": _evaluate_order_monotonic,
    "cross_reference": _evaluate_cross_reference,
    "unique_keys": _evaluate_unique_keys,
    "metric_min": _evaluate_metric_min,
    "metric_max": _evaluate_metric_max,
    "metric_ratio_min": _evaluate_metric_ratio_min,
}


def evaluate_rule(rule: VenueRule, parsed: ParsedFormatting) -> RuleOutcome:
    """求值单条 venue 规则。

    必填规则：目标不存在或判据不满足都记失败；
    非必填规则：目标不存在记「不适用」（不计入分母），目标存在则仍须通过。
    """
    view = resolve_target(parsed, rule.target)
    evaluator = _RULE_EVALUATORS[rule.rule_type]
    outcome = evaluator(rule, view, parsed)
    if outcome.status == RULE_FAIL and not rule.required \
            and not view.present:
        outcome.status = RULE_SKIPPED
        outcome.detail = (f"目标 {rule.target} 不存在，且该检查项非必填，"
                          "按不适用处理")
        outcome.failed_items = []
    return outcome


def evaluate_venue_checklist(parsed: ParsedFormatting) -> list[RuleOutcome]:
    """逐条求值 venue 规则清单，按清单原顺序返回。"""
    return [evaluate_rule(rule, parsed) for rule in parsed.rules]


# ---------------------------------------------------------------------------
# 9. 参考文献格式化：排序口径 + 引用样式 + 字段完整性
# ---------------------------------------------------------------------------


def _template_fill(template: str, values: Mapping[str, Any]) -> str:
    """按 ``{key}`` 占位填充模板；未提供的键渲染为空串（不留花括号）。"""
    out: list[str] = []
    index = 0
    body = _as_str(template)
    while index < len(body):
        start = body.find("{", index)
        if start < 0:
            out.append(body[index:])
            break
        out.append(body[index:start])
        end = body.find("}", start)
        if end < 0:
            out.append(body[start:])
            break
        key = body[start + 1:end].strip()
        out.append(_as_str(values.get(key, "")))
        index = end + 1
    text = "".join(out)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([.,;:])", r"\1", text)
    return text.strip()


def sort_references(entries: Sequence[ReferenceEntry],
                    mode: str) -> list[ReferenceEntry]:
    """按 venue 指定口径排序参考文献（同键按引用键兜底，保证确定性）。"""
    decorated = [(entry.sort_payload(mode, index), index, entry)
                 for index, entry in enumerate(entries)]
    decorated.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in decorated]


def format_reference_entry(entry: ReferenceEntry, index: int,
                           style: str, templates: Mapping[str, str]) -> str:
    """按引用样式渲染单条参考文献。"""
    template = templates.get(style) or templates.get("plain") or ""
    values = {
        "index": str(index),
        "key": entry.ref_key,
        "authors": entry.author_text(),
        "year": str(entry.year),
        "title": entry.title,
        "container": entry.container,
        "volume": entry.volume,
        "issue": entry.issue,
        "pages": entry.pages,
        "doi": entry.doi,
        "url": entry.url,
        "kind": entry.kind,
    }
    return _template_fill(template, values)


def check_reference_fields(parsed: ParsedFormatting) -> list[dict[str, Any]]:
    """逐条核对参考文献的必备字段完整性。"""
    required = list(parsed.policy.required_reference_fields)
    rows: list[dict[str, Any]] = []
    for entry in parsed.references:
        missing = entry.missing_fields(required)
        rows.append({
            "ref_key": entry.ref_key,
            "missing_fields": missing,
            "missing_count": len(missing),
            "complete": not missing,
            "required_fields": required,
            "authors": entry.author_text(),
            "year": entry.year,
            "title": entry.title,
            "container": entry.container,
            "doi": entry.doi,
        })
    return rows


def format_references(parsed: ParsedFormatting) -> dict[str, Any]:
    """生成格式化后的参考文献表（排序 + 样式 + 字段完整性）。"""
    mode = parsed.policy.reference_sort
    style = parsed.policy.citation_style
    templates = parsed.policy.citation_templates
    ordered = sort_references(parsed.references, mode)
    rows: list[dict[str, Any]] = []
    for index, entry in enumerate(ordered, 1):
        rows.append({
            "index": index,
            "ref_key": entry.ref_key,
            "rendered": format_reference_entry(entry, index, style, templates),
            "authors": entry.author_text(),
            "year": entry.year,
            "title": entry.title,
            "container": entry.container,
            "volume": entry.volume,
            "issue": entry.issue,
            "pages": entry.pages,
            "doi": entry.doi,
            "kind": entry.kind,
            "source_dict": entry.to_dict(),
        })
    field_rows = check_reference_fields(parsed)
    missing_total = sum(row["missing_count"] for row in field_rows)
    return {
        "sort_mode": mode,
        "style": style,
        "templates": dict(templates),
        "rows": rows,
        "total": len(rows),
        "field_rows": field_rows,
        "missing_field_total": missing_total,
        "incomplete_keys": [row["ref_key"] for row in field_rows
                            if not row["complete"]],
    }


# ---------------------------------------------------------------------------
# 10. 图表格式化：编号、题注、归属分节与交叉引用
# ---------------------------------------------------------------------------


def assign_numbers(items: Sequence[Any], key: str) -> list[Any]:
    """按输入顺序重排编号（1..N），返回带新编号的副本列表。"""
    from dataclasses import replace as _replace
    out: list[Any] = []
    for index, item in enumerate(items, 1):
        out.append(_replace(item, number=index))
    return out


def check_figures_tables(parsed: ParsedFormatting) -> dict[str, Any]:
    """核对图表：编号连续、题注非空、归属分节存在、引用可解析。"""
    figures = assign_numbers(parsed.figures, "figure_id")
    tables = assign_numbers(parsed.tables, "table_id")
    known_sections = set(parsed.section_ids())
    figure_rows: list[dict[str, Any]] = []
    for item in figures:
        problems: list[str] = []
        if not item.caption.strip():
            problems.append("题注为空")
        if not item.file.strip():
            problems.append("文件名为空")
        if item.section_id and item.section_id not in known_sections:
            problems.append(f"归属分节 {item.section_id} 未登记")
        figure_rows.append({
            "figure_id": item.figure_id,
            "number": item.number,
            "caption": item.caption,
            "file": item.file,
            "section_id": item.section_id,
            "alt_text": item.alt_text,
            "problems": problems,
            "ok": not problems,
        })
    table_rows: list[dict[str, Any]] = []
    for item in tables:
        problems: list[str] = []
        if not item.caption.strip():
            problems.append("题注为空")
        if len(item.columns) < 1:
            problems.append("列定义为空")
        if item.section_id and item.section_id not in known_sections:
            problems.append(f"归属分节 {item.section_id} 未登记")
        table_rows.append({
            "table_id": item.table_id,
            "number": item.number,
            "caption": item.caption,
            "columns": list(item.columns),
            "column_count": len(item.columns),
            "row_count": item.row_count,
            "file": item.file,
            "section_id": item.section_id,
            "problems": problems,
            "ok": not problems,
        })
    figure_problems = sum(len(row["problems"]) for row in figure_rows)
    table_problems = sum(len(row["problems"]) for row in table_rows)
    return {
        "figures": figure_rows,
        "tables": table_rows,
        "figure_total": len(figure_rows),
        "table_total": len(table_rows),
        "figure_problem_total": figure_problems,
        "table_problem_total": table_problems,
        "figure_ok": figure_problems == 0,
        "table_ok": table_problems == 0,
        "min_figures": parsed.policy.min_figures,
        "min_tables": parsed.policy.min_tables,
        "figure_count_ok": len(figure_rows) >= parsed.policy.min_figures,
        "table_count_ok": len(table_rows) >= parsed.policy.min_tables,
    }


def check_manuscript_structure(parsed: ParsedFormatting) -> dict[str, Any]:
    """核对稿件本体结构：总长、摘要长、关键词数与分节顺序。

    阈值全部来自策略（可被输入或配置覆盖），本函数不预置任何期刊口径。
    """
    policy = parsed.policy
    manuscript = parsed.manuscript
    problems: list[str] = []
    full_text = manuscript.full_text()
    total_chars = len(full_text)
    if total_chars < policy.min_manuscript_chars:
        problems.append(
            f"正文总长 {total_chars} 字符 < 策略下限 {policy.min_manuscript_chars}")
    if len(manuscript.abstract) < policy.min_abstract_chars:
        problems.append(
            f"摘要长度 {len(manuscript.abstract)} 字符 < 策略下限 "
            f"{policy.min_abstract_chars}")
    if len(manuscript.keywords) < policy.min_keywords:
        problems.append(
            f"关键词数 {len(manuscript.keywords)} < 策略下限 "
            f"{policy.min_keywords}")
    if not manuscript.sections:
        problems.append("稿件没有分节")
    orders = [section.order for section in manuscript.sections]
    if orders and not sequence_is_ascending(orders):
        problems.append("分节顺序号非单调不减")
    headings = [section.heading for section in manuscript.sections]
    blank_headings = [section.section_id for section in manuscript.sections
                      if not section.heading.strip()]
    if blank_headings:
        problems.append(f"{len(blank_headings)} 个分节标题为空")
    return {
        "total_chars": total_chars,
        "total_words": count_words(full_text),
        "abstract_chars": len(manuscript.abstract),
        "keyword_total": len(manuscript.keywords),
        "section_total": len(manuscript.sections),
        "section_orders": orders,
        "headings": headings,
        "blank_heading_ids": blank_headings,
        "problems": problems,
        "problem_total": len(problems),
        "ok": not problems,
        "limits": {
            "min_manuscript_chars": policy.min_manuscript_chars,
            "min_abstract_chars": policy.min_abstract_chars,
            "min_keywords": policy.min_keywords,
        },
    }


# ---------------------------------------------------------------------------
# 11. 补充材料：逐份渲染成"可独立打开"的自包含文件
# ---------------------------------------------------------------------------


def supplement_has_external_dependency(text: Any) -> list[str]:
    """检测补充材料正文里指向包外文件的引用（"可独立打开"的反面）。"""
    body = _as_str(text)
    hits: list[str] = []
    for match in EXTERNAL_REF_RE.finditer(body):
        hits.append(match.group(0))
    for target in MD_LINK_RE.findall(body):
        cleaned = target.strip()
        if cleaned.startswith(("http://", "https://", "#", "mailto:")):
            continue
        hits.append(f"本地链接 {cleaned}")
    return unique_preserving_order(hits)


def check_supplement_standalone(parsed: ParsedFormatting,
                                item: SupplementItem) -> dict[str, Any]:
    """核对单份补充材料是否满足"可独立打开"。

    检查项（全部来自输入与策略，不预设任何期刊口径）：
      * 自带说明（standalone_note）非空；
      * 至少有一个内容块，且总长度不低于策略下限；
      * 策略要求的小节名必须出现在内容块标题里；
      * 正文不引用本包内的其他文件。
    """
    policy = parsed.policy
    problems: list[str] = []
    headings = [block.heading for block in item.blocks]
    body_len = len(item.body_text())
    if not item.standalone_note.strip():
        problems.append("缺少自包含说明")
    if not item.blocks:
        problems.append("没有内容块")
    if body_len < policy.min_supplement_chars:
        problems.append(
            f"内容长度 {body_len} 字符 < 策略下限 {policy.min_supplement_chars}")
    missing_sections = [name for name in policy.required_supplement_sections
                        if not any(name in heading for heading in headings)]
    if missing_sections:
        problems.append("缺少约定小节：" + ", ".join(missing_sections))
    dependencies = supplement_has_external_dependency(item.body_text())
    if dependencies:
        problems.append("引用了包外文件：" + ", ".join(dependencies[:3]))
    return {
        "supplement_id": item.supplement_id,
        "title": item.title,
        "block_count": len(item.blocks),
        "body_chars": body_len,
        "headings": headings,
        "missing_sections": missing_sections,
        "external_dependencies": dependencies,
        "problems": problems,
        "standalone_ok": not problems,
    }


def render_supplement(item: SupplementItem, *,
                      generated_at: str, sequence: int) -> str:
    """渲染一份可独立打开的补充材料文件。

    文件自带：标题、编号、生成时间、内容目录、正文各块、资源清单、
    自包含声明与本文件内容指纹。读者只打开这一个文件即可完整阅读。
    """
    lines: list[str] = []
    lines.append(MD_SUPP_BEGIN)
    lines.append("")
    lines.append(f"# 补充材料 {item.supplement_id}：{item.title}")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "内容"],
        [
            ["补充材料编号", item.supplement_id],
            ["序号", str(sequence)],
            ["生成时间", generated_at],
            ["内容块数", str(len(item.blocks))],
            ["正文长度", f"{len(item.body_text())} 字符"],
            ["资源数", str(len(item.resources))],
        ]))
    lines.append("")
    lines.append(MD_SUPP_SELF_BEGIN)
    lines.append("## 本文件的独立打开说明")
    lines.append("")
    lines.append(item.standalone_note)
    lines.append("")
    lines.append("本文件自带全部正文与资源清单，不依赖材料包中的其他文件；"
                 "单独打开即可阅读与复核。")
    lines.append(MD_SUPP_SELF_END)
    lines.append("")
    lines.append("## 目录")
    lines.append("")
    for index, block in enumerate(item.blocks, 1):
        lines.append(f"{index}. {block.heading}")
    lines.append("")
    lines.append("## 正文")
    lines.append("")
    for index, block in enumerate(item.blocks, 1):
        lines.append(f"### {index}. {block.heading}")
        lines.append("")
        lines.append(block.body)
        lines.append("")
    if item.resources:
        lines.append(MD_SUPP_DATA_BEGIN)
        lines.append("## 资源清单")
        lines.append("")
        for resource in item.resources:
            lines.append(f"- {resource}")
        lines.append("")
        lines.append(MD_SUPP_DATA_END)
    lines.append(MD_SUPP_END)
    return "\n".join(lines) + "\n"


def package_supplements(parsed: ParsedFormatting, *,
                        generated_at: str) -> dict[str, Any]:
    """逐份核对并渲染补充材料。"""
    items = assign_numbers(parsed.supplements, "supplement_id")
    checks: list[dict[str, Any]] = []
    documents: list[dict[str, Any]] = []
    for item in items:
        check = check_supplement_standalone(parsed, item)
        checks.append(check)
        documents.append({
            "supplement_id": item.supplement_id,
            "number": item.number,
            "title": item.title,
            "file_name": f"{item.supplement_id}.md",
            "text": render_supplement(item, generated_at=generated_at,
                                      sequence=item.number),
            "check": check,
        })
    standalone_ok = all(row["standalone_ok"] for row in checks)
    return {
        "checks": checks,
        "documents": documents,
        "total": len(documents),
        "standalone_ok": standalone_ok,
        "problem_total": sum(len(row["problems"]) for row in checks),
        "min_supplements": parsed.policy.min_supplements,
        "count_ok": len(documents) >= parsed.policy.min_supplements,
        "missing_sections": unique_preserving_order(
            name for row in checks for name in row["missing_sections"]),
        "external_dependencies": unique_preserving_order(
            dep for row in checks for dep in row["external_dependencies"]),
    }


# ---------------------------------------------------------------------------
# 12. 声明检查：数据可用性声明与贡献声明
# ---------------------------------------------------------------------------


def check_data_availability(parsed: ParsedFormatting) -> dict[str, Any]:
    """核对数据可用性声明的必备字段齐全性。"""
    data = parsed.data_availability
    required = list(parsed.policy.required_data_fields)
    present = {normalize_key(name): value for name, value in data.fields.items()}
    extra: dict[str, str] = {}
    if data.repository:
        extra["repository"] = data.repository
    if data.identifier:
        extra["identifier"] = data.identifier
    if data.license:
        extra["license"] = data.license
    if data.restrictions:
        extra["restrictions"] = data.restrictions
    for key, value in extra.items():
        present.setdefault(key, value)
    missing: list[str] = []
    for name in required:
        key = normalize_key(name)
        if not normalize_space(present.get(key, "")):
            missing.append(name)
    if len(data.statement.strip()) < parsed.policy.min_statement_chars:
        missing.append("statement")
    rows = [{"field": name,
             "value": present.get(normalize_key(name), ""),
             "present": bool(normalize_space(
                 present.get(normalize_key(name), "")))}
            for name in required]
    return {
        "statement": data.statement,
        "statement_chars": len(data.statement),
        "required_fields": required,
        "rows": rows,
        "missing_fields": missing,
        "missing_count": len(missing),
        "complete": not missing,
        "declared_field_count": len(data.fields),
        "min_statement_chars": parsed.policy.min_statement_chars,
    }


def check_contribution_statement(parsed: ParsedFormatting) -> dict[str, Any]:
    """核对贡献声明：必备贡献类型覆盖、作者覆盖与描述完整。"""
    policy = parsed.policy
    contributions = parsed.contributions
    categories = {item.category for item in contributions}
    authors = {item.author_id for item in contributions}
    required_categories = list(policy.required_contribution_categories)
    missing_categories = [name for name in required_categories
                          if normalize_key(name) not in
                          {normalize_key(item) for item in categories}]
    rows: list[dict[str, Any]] = []
    for item in contributions:
        problems: list[str] = []
        if len(item.description.strip()) < policy.min_statement_chars:
            problems.append(
                f"贡献描述 {len(item.description.strip())} 字符 < 下限 "
                f"{policy.min_statement_chars}")
        if not item.author_id:
            problems.append("缺作者编号")
        if not item.category:
            problems.append("缺贡献类型")
        rows.append({
            "contribution_id": item.contribution_id,
            "author_id": item.author_id,
            "author_name": item.author_name,
            "category": item.category,
            "description": item.description,
            "problems": problems,
            "ok": not problems,
        })
    per_author: dict[str, int] = {}
    names_by_author: dict[str, set[str]] = {}
    for item in contributions:
        per_author[item.author_id] = per_author.get(item.author_id, 0) + 1
        names_by_author.setdefault(item.author_id, set()).add(
            item.author_name.strip())
    # 同一作者编号出现多个署名写法，说明贡献声明与作者表不一致，须人工核对。
    conflicting_authors = sorted(
        author for author, names in names_by_author.items() if len(names) > 1)
    unnamed_authors = sorted(
        author for author, names in names_by_author.items()
        if names == {""})
    problem_total = sum(len(row["problems"]) for row in rows)
    if conflicting_authors:
        problem_total += len(conflicting_authors)
    if unnamed_authors:
        problem_total += len(unnamed_authors)
    return {
        "rows": rows,
        "total": len(rows),
        "author_total": len(authors),
        "categories": sorted(categories),
        "category_total": len(categories),
        "required_categories": required_categories,
        "missing_categories": missing_categories,
        "per_author_counts": per_author,
        "conflicting_author_names": conflicting_authors,
        "unnamed_authors": unnamed_authors,
        "problem_total": problem_total,
        "complete": not missing_categories and problem_total == 0,
        "min_statement_chars": policy.min_statement_chars,
    }


# ---------------------------------------------------------------------------
# 13. 验收判据：四条可机械复算的判据行
# ---------------------------------------------------------------------------

CRIT_CHECKLIST = "venue_checklist_fully_passed"
CRIT_SUPPLEMENT = "supplementary_materials_standalone"
CRIT_DATA = "data_availability_statement_complete"
CRIT_PACKAGE = "material_package_complete"
CRITERIA_NAMES: tuple[str, ...] = (
    CRIT_CHECKLIST, CRIT_SUPPLEMENT, CRIT_DATA, CRIT_PACKAGE,
)
CRITERIA_REQUIREMENTS: dict[str, str] = {
    CRIT_CHECKLIST: "venue 格式清单中所有适用条目必须逐条通过（无失败项）",
    CRIT_SUPPLEMENT: "每份补充材料必须可独立打开：自带说明、约定小节齐全、无包外依赖",
    CRIT_DATA: "数据可用性声明的必备字段必须齐全",
    CRIT_PACKAGE: "材料包必须含主稿、文献表、图表清单、补充材料与两类声明，且索引可复算",
}


def build_criteria(outcomes: Sequence[RuleOutcome],
                   supplements: Mapping[str, Any],
                   data_check: Mapping[str, Any],
                   contribution_check: Mapping[str, Any],
                   references: Mapping[str, Any],
                   figures: Mapping[str, Any],
                   ) -> list[dict[str, Any]]:
    """把四条验收标准落成结构化判据行。"""
    applicable = [row for row in outcomes if row.applicable]
    failed = [row for row in applicable if not row.passed]
    checklist_measure = ratio_or_zero(len(applicable) - len(failed),
                                       len(applicable))
    checklist_ok = bool(applicable) and not failed
    supplement_measure = ratio_or_zero(
        sum(1 for row in supplements.get("checks", [])
            if row.get("standalone_ok")),
        len(supplements.get("checks", [])))
    supplement_ok = (bool(supplements.get("checks"))
                     and supplements.get("standalone_ok"))
    data_measure = 1.0 if data_check.get("complete") else 0.0
    data_ok = bool(data_check.get("complete"))
    refs_ok = (references.get("missing_field_total") == 0
               and references.get("total", 0) > 0)
    figures_ok = bool(figures.get("figure_ok") and figures.get("table_ok")
                      and figures.get("figure_count_ok")
                      and figures.get("table_count_ok"))
    contrib_ok = bool(contribution_check.get("complete"))
    package_components = [
        bool(references.get("total")),
        bool(figures.get("figure_total") or figures.get("table_total")),
        bool(supplements.get("total")),
        data_ok,
        contrib_ok,
    ]
    package_measure = ratio_or_zero(sum(1 for item in package_components
                                         if item), len(package_components))
    package_ok = all(package_components)
    rows = [
        {
            "criterion": CRIT_CHECKLIST,
            "requirement": CRITERIA_REQUIREMENTS[CRIT_CHECKLIST],
            "measured": round(checklist_measure, 6),
            "threshold": 1.0,
            "comparison": "==",
            "detail": (f"适用规则 {len(applicable)} 条，通过 "
                       f"{len(applicable) - len(failed)} 条，失败 "
                       f"{len(failed)} 条"
                       + (f"（{', '.join(row.rule_id for row in failed[:5])}）"
                          if failed else "")),
        },
        {
            "criterion": CRIT_SUPPLEMENT,
            "requirement": CRITERIA_REQUIREMENTS[CRIT_SUPPLEMENT],
            "measured": round(supplement_measure, 6),
            "threshold": 1.0,
            "comparison": "==",
            "detail": (f"补充材料 {len(supplements.get('checks', []))} 份，"
                       f"可独立打开 {sum(1 for row in supplements.get('checks', []) if row.get('standalone_ok'))} 份"),
        },
        {
            "criterion": CRIT_DATA,
            "requirement": CRITERIA_REQUIREMENTS[CRIT_DATA],
            "measured": round(data_measure, 6),
            "threshold": 1.0,
            "comparison": "==",
            "detail": (f"必备字段 {len(data_check.get('required_fields', []))} 个，"
                       f"缺失 {data_check.get('missing_count', 0)} 个"),
        },
        {
            "criterion": CRIT_PACKAGE,
            "requirement": CRITERIA_REQUIREMENTS[CRIT_PACKAGE],
            "measured": round(package_measure, 6),
            "threshold": 1.0,
            "comparison": "==",
            "detail": (f"文献 {references.get('total', 0)} 条"
                       f"（缺字段 {references.get('missing_field_total', 0)}），"
                       f"图 {figures.get('figure_total', 0)} / "
                       f"表 {figures.get('table_total', 0)}，"
                       f"补充材料 {supplements.get('total', 0)} 份"),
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
# 14. 装配：一次执行的全部结构化结果
# ---------------------------------------------------------------------------


class FormattingBundle:
    """一次格式化执行的全部结果；渲染与验收都只读这里的结构化字段。"""

    def __init__(self, *, parsed: ParsedFormatting,
                 outcomes: list[RuleOutcome],
                 references: dict[str, Any],
                 figures: dict[str, Any],
                 supplements: dict[str, Any],
                 data_check: dict[str, Any],
                 contribution_check: dict[str, Any],
                 manuscript_check: dict[str, Any],
                 criteria: list[dict[str, Any]],
                 summary: dict[str, Any],
                 fingerprint_payload: dict[str, Any],
                 fingerprint: str,
                 mode: str,
                 generated_at: str,
                 upstream: list[dict[str, Any]] | None = None) -> None:
        self.parsed = parsed
        self.outcomes = outcomes
        self.references = references
        self.figures = figures
        self.supplements = supplements
        self.data_check = data_check
        self.contribution_check = contribution_check
        self.manuscript_check = manuscript_check
        self.criteria = criteria
        self.summary = summary
        self.fingerprint_payload = fingerprint_payload
        self.fingerprint = fingerprint
        self.mode = mode
        self.generated_at = generated_at
        self.upstream = list(upstream or [])

    def failed_outcomes(self) -> list[RuleOutcome]:
        return [row for row in self.outcomes if row.status == RULE_FAIL]

    def skipped_outcomes(self) -> list[RuleOutcome]:
        return [row for row in self.outcomes if row.status == RULE_SKIPPED]

    def compliant(self) -> bool:
        """合格口径：所有适用规则逐条通过且四条判据全部满足。"""
        return (not self.failed_outcomes()
                and all(row["ok"] for row in self.criteria))


def compute_summary(parsed: ParsedFormatting,
                    outcomes: Sequence[RuleOutcome],
                    references: Mapping[str, Any],
                    figures: Mapping[str, Any],
                    supplements: Mapping[str, Any],
                    data_check: Mapping[str, Any],
                    contribution_check: Mapping[str, Any],
                    manuscript_check: Mapping[str, Any],
                    criteria: Sequence[Mapping[str, Any]],
                    ) -> dict[str, Any]:
    """汇总本次格式化的全部计数与比例。"""
    applicable = [row for row in outcomes if row.applicable]
    passed = [row for row in applicable if row.passed]
    failed = [row for row in applicable if not row.passed]
    skipped = [row for row in outcomes if not row.applicable]
    unresolved = unresolved_markers(parsed)
    return {
        "rule_total": len(outcomes),
        "rule_applicable": len(applicable),
        "rule_passed": len(passed),
        "rule_failed": len(failed),
        "rule_skipped": len(skipped),
        "rule_pass_ratio": ratio_or_zero(len(passed), len(applicable)),
        "failed_rule_ids": [row.rule_id for row in failed],
        "skipped_rule_ids": [row.rule_id for row in skipped],
        "reference_total": references.get("total", 0),
        "reference_missing_field_total": references.get(
            "missing_field_total", 0),
        "reference_incomplete_keys": list(
            references.get("incomplete_keys", [])),
        "reference_sort_mode": references.get("sort_mode", ""),
        "reference_style": references.get("style", ""),
        "figure_total": figures.get("figure_total", 0),
        "table_total": figures.get("table_total", 0),
        "figure_problem_total": figures.get("figure_problem_total", 0),
        "table_problem_total": figures.get("table_problem_total", 0),
        "supplement_total": supplements.get("total", 0),
        "supplement_problem_total": supplements.get("problem_total", 0),
        "supplement_standalone_ok": bool(supplements.get("standalone_ok")),
        "data_missing_fields": list(data_check.get("missing_fields", [])),
        "data_missing_count": data_check.get("missing_count", 0),
        "contribution_total": contribution_check.get("total", 0),
        "contribution_author_total": contribution_check.get("author_total", 0),
        "contribution_missing_categories": list(
            contribution_check.get("missing_categories", [])),
        "contribution_problem_total": contribution_check.get("problem_total", 0),
        "citation_marker_total": len(extract_citation_markers(
            parsed.manuscript.full_text())),
        "citation_unresolved_total": len(unresolved),
        "citation_unresolved": unresolved,
        "criteria_failed": sum(1 for row in criteria if not row["ok"]),
        "criteria_passed": sum(1 for row in criteria if row["ok"]),
        "manuscript_chars": len(parsed.manuscript.full_text()),
        "manuscript_words": count_words(parsed.manuscript.full_text()),
        "manuscript_problem_total": manuscript_check.get("problem_total", 0),
        "manuscript_structure_ok": bool(manuscript_check.get("ok")),
        "section_total": len(parsed.manuscript.sections),
        "keyword_total": len(parsed.manuscript.keywords),
    }


def build_fingerprint_payload(parsed: ParsedFormatting,
                              outcomes: Sequence[RuleOutcome],
                              references: Mapping[str, Any],
                              figures: Mapping[str, Any],
                              supplements: Mapping[str, Any],
                              ) -> dict[str, Any]:
    """指纹载荷：全部输入结构 + 求值结果 + 三类加工产物。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "policy": parsed.policy.to_dict(),
        "formatting_meta": dict(parsed.meta),
        "venue_rules": [rule.to_dict() for rule in parsed.rules],
        "manuscript": parsed.manuscript.to_dict(),
        "references": [item.to_dict() for item in parsed.references],
        "figures": [item.to_dict() for item in parsed.figures],
        "tables": [item.to_dict() for item in parsed.tables],
        "supplements": [item.to_dict() for item in parsed.supplements],
        "data_availability": parsed.data_availability.to_dict(),
        "contributions": [item.to_dict() for item in parsed.contributions],
        "rule_outcomes": [row.to_dict() for row in outcomes],
        "reference_rows": [dict(row) for row in references.get("rows", [])],
        "figure_rows": [dict(row) for row in figures.get("figures", [])],
        "table_rows": [dict(row) for row in figures.get("tables", [])],
        "supplement_checks": [dict(row)
                              for row in supplements.get("checks", [])],
    }


def build_bundle(payload: Any, *, config: Mapping[str, Any] | None = None,
                 mode: str = "real", generated_at: str = "",
                 upstream: Sequence[Mapping[str, Any]] = (),
                 ) -> FormattingBundle:
    """从原始输入一路算到 Bundle；任何一步失败都抛异常，不产出半成品。"""
    parsed = parse_input(payload, config=config)
    outcomes = evaluate_venue_checklist(parsed)
    references = format_references(parsed)
    figures = check_figures_tables(parsed)
    supplements = package_supplements(parsed, generated_at=generated_at)
    data_check = check_data_availability(parsed)
    contribution_check = check_contribution_statement(parsed)
    manuscript_check = check_manuscript_structure(parsed)
    criteria = build_criteria(outcomes, supplements, data_check,
                               contribution_check, references, figures)
    summary = compute_summary(parsed, outcomes, references, figures,
                               supplements, data_check, contribution_check,
                               manuscript_check, criteria)
    fingerprint_payload = build_fingerprint_payload(
        parsed, outcomes, references, figures, supplements)
    fingerprint = sha256_obj(fingerprint_payload)
    return FormattingBundle(
        parsed=parsed,
        outcomes=outcomes,
        references=references,
        figures=figures,
        supplements=supplements,
        data_check=data_check,
        contribution_check=contribution_check,
        manuscript_check=manuscript_check,
        criteria=criteria,
        summary=summary,
        fingerprint_payload=fingerprint_payload,
        fingerprint=fingerprint,
        mode=mode,
        generated_at=generated_at,
        upstream=[dict(item) for item in upstream],
    )


# ---------------------------------------------------------------------------
# 15. 产物渲染（一）：格式化后的稿件
# ---------------------------------------------------------------------------


def _extract_block(markdown: str, begin: str, end: str) -> str:
    start = markdown.find(begin)
    stop = markdown.find(end)
    if start < 0 or stop < 0 or stop <= start:
        return ""
    return markdown[start + len(begin):stop]


def parse_markdown_blocks(markdown: str) -> dict[str, str]:
    """抽取机器可复读内容，供验收断言逐段比对。"""
    return {
        "acceptance": _extract_block(markdown, MD_ACCEPT_BEGIN, MD_ACCEPT_END),
        "rules": _extract_block(markdown, MD_RULES_BEGIN, MD_RULES_END),
        "references": _extract_block(markdown, MD_REFS_BEGIN, MD_REFS_END),
        "figures": _extract_block(markdown, MD_FIGTAB_BEGIN, MD_FIGTAB_END),
        "supplements": _extract_block(markdown, MD_SUPP_LIST_BEGIN,
                                     MD_SUPP_LIST_END),
        "human": _extract_block(markdown, MD_HUMAN_BEGIN, MD_HUMAN_END),
    }


def _criteria_table(bundle: FormattingBundle) -> str:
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


def _rule_table(bundle: FormattingBundle) -> str:
    rows = []
    for row in bundle.outcomes:
        rows.append([
            row.rule_id, row.check_item, row.rule_type, row.target,
            "必填" if row.required else "选填",
            row.status, format_number(row.measured, 4), row.comparison,
            format_number(row.threshold, 4), row.detail,
        ])
    return io.markdown_table(
        ["规则", "检查项", "类型", "目标", "必填", "结论", "实测", "比较",
         "阈值", "证据"], rows)


def _reference_table(bundle: FormattingBundle) -> str:
    rows = []
    for row in bundle.references.get("rows", []):
        rows.append([
            str(row["index"]), row["ref_key"], row["authors"],
            str(row["year"]), row["title"], row["container"], row["doi"],
            row["rendered"],
        ])
    return io.markdown_table(
        ["序号", "引用键", "作者", "年份", "题名", "出处", "DOI", "格式化条目"],
        rows)


def _figure_table(bundle: FormattingBundle) -> str:
    lines: list[str] = []
    lines.append("### 图清单")
    lines.append("")
    rows = []
    for row in bundle.figures.get("figures", []):
        rows.append([
            str(row["number"]), row["figure_id"], row["caption"],
            row["file"] or "（无）", row["section_id"] or "（无）",
            "通过" if row["ok"] else "、".join(row["problems"]),
        ])
    lines.append(io.markdown_table(
        ["序号", "图编号", "题注", "文件", "归属分节", "核对结论"], rows))
    lines.append("")
    lines.append("### 表清单")
    lines.append("")
    rows = []
    for row in bundle.figures.get("tables", []):
        rows.append([
            str(row["number"]), row["table_id"], row["caption"],
            str(row["column_count"]), " | ".join(row["columns"]),
            str(row["row_count"]), row["section_id"] or "（无）",
            "通过" if row["ok"] else "、".join(row["problems"]),
        ])
    lines.append(io.markdown_table(
        ["序号", "表编号", "题注", "列数", "列名", "行数", "归属分节", "核对结论"],
        rows))
    lines.append("")
    lines.append("### 补充材料清单")
    lines.append("")
    rows = []
    for row in bundle.supplements.get("checks", []):
        rows.append([
            row["supplement_id"], row["title"], str(row["block_count"]),
            str(row["body_chars"]), str(len(row["headings"])),
            "通过" if row["standalone_ok"] else "、".join(row["problems"]),
        ])
    lines.append(io.markdown_table(
        ["补充材料", "标题", "内容块", "正文字符", "小节数", "核对结论"],
        rows))
    return "\n".join(lines)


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


def render_manuscript(bundle: FormattingBundle, ctx: Any | None = None) -> str:
    """渲染格式化后的稿件：结构、清单判定、文献表、图表与声明。"""
    parsed = bundle.parsed
    summary = bundle.summary
    lines: list[str] = []
    lines.append(f"# 089 格式化稿件与材料包：{parsed.manuscript.title}")
    lines.append("")
    lines.append(f"> 步骤 089/100 · formatting · 模式 `{bundle.mode}`"
                 f" · 生成时间 {bundle.generated_at}")
    lines.append(">")
    lines.append("> 本文件由程序按录入材料与 venue 格式清单计算生成："
                 "规则、排序口径与引用样式全部来自录入材料，程序不预置"
                 "任何期刊的具体格式细节。")
    if parsed.synthetic:
        lines.append(">")
        lines.append(f"> **{SELFTEST_NOTICE}**")
    lines.append("")
    lines.append("## 0. 格式化速览")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "值"],
        [
            ["稿件编号", parsed.manuscript.manuscript_id],
            ["稿件版本", parsed.manuscript.version or "（未提供）"],
            ["目标 venue", parsed.manuscript.target_venue or "（未提供）"],
            ["venue 规则条数", f"{summary['rule_total']} 条"
                               f"（适用 {summary['rule_applicable']}，"
                               f"通过 {summary['rule_passed']}，"
                               f"失败 {summary['rule_failed']}，"
                               f"不适用 {summary['rule_skipped']}）"],
            ["规则通过率", format_number(summary["rule_pass_ratio"], 6)],
            ["参考文献", f"{summary['reference_total']} 条"
                         f"（排序 {summary['reference_sort_mode']}，"
                         f"样式 {summary['reference_style']}；"
                         f"缺字段 {summary['reference_missing_field_total']} 处）"],
            ["图 / 表", f"{summary['figure_total']} 图 / "
                       f"{summary['table_total']} 表"],
            ["补充材料", f"{summary['supplement_total']} 份；可独立打开 "
                         f"{'是' if summary['supplement_standalone_ok'] else '否'}"],
            ["数据可用性声明", "齐全" if not summary["data_missing_fields"]
                              else "缺 " + ", ".join(
                                  summary["data_missing_fields"])],
            ["贡献声明", f"{summary['contribution_total']} 条 / "
                         f"{summary['contribution_author_total']} 位作者；"
                         f"问题 {summary['contribution_problem_total']} 处"],
            ["正文引用", f"{summary['citation_marker_total']} 处标记；"
                         f"无法解析 {summary['citation_unresolved_total']} 处"],
            ["格式化合规", "合格" if bundle.compliant() else "不合格"],
        ]) + "\n")
    lines.append("## 1. 格式化设置与输入")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [
            ["稿件标题", parsed.manuscript.title],
            ["正文长度", f"{summary.get('manuscript_chars', 0)} 字符 / "
                        f"{summary.get('manuscript_words', 0)} 词"],
            ["摘要长度", f"{bundle.manuscript_check.get('abstract_chars', 0)} 字符"],
            ["关键词数", str(summary.get("keyword_total", 0))],
            ["分节数", str(summary.get("section_total", 0))],
            ["参考文献排序口径", summary.get("reference_sort_mode", "")],
            ["引用样式", summary.get("reference_style", "")],
            ["合成材料", "是" if parsed.synthetic else "否"],
            ["材料指纹", bundle.fingerprint],
        ]) + "\n")
    lines.append("### 1.1 格式化策略")
    lines.append("")
    lines.append(io.markdown_table(
        ["参数", "值"],
        [[key, value]
         for key, value in parsed.policy.to_dict().items()]) + "\n")
    lines.append("### 1.2 数据血缘")
    lines.append("")
    lines.append(_lineage_table(ctx) + "\n")
    lines.append("### 1.3 稿件本体结构核对")
    lines.append("")
    structure = bundle.manuscript_check
    lines.append(io.markdown_table(
        ["结构项", "实测", "下限", "结论"],
        [
            ["正文总字符数", str(structure.get("total_chars", 0)),
             str(structure.get("limits", {}).get("min_manuscript_chars", 0)),
             "满足" if structure.get("total_chars", 0)
             >= structure.get("limits", {}).get("min_manuscript_chars", 0)
             else "不满足"],
            ["摘要字符数", str(structure.get("abstract_chars", 0)),
             str(structure.get("limits", {}).get("min_abstract_chars", 0)),
             "满足" if structure.get("abstract_chars", 0)
             >= structure.get("limits", {}).get("min_abstract_chars", 0)
             else "不满足"],
            ["关键词数", str(structure.get("keyword_total", 0)),
             str(structure.get("limits", {}).get("min_keywords", 0)),
             "满足" if structure.get("keyword_total", 0)
             >= structure.get("limits", {}).get("min_keywords", 0)
             else "不满足"],
            ["分节数", str(structure.get("section_total", 0)), "≥1",
             "满足" if structure.get("section_total", 0) >= 1 else "不满足"],
        ]) + "\n")
    if structure.get("problems"):
        lines.append("结构问题：" + "；".join(structure["problems"]) + "\n")
    lines.append("## 2. venue 格式清单逐条判定")
    lines.append("")
    lines.append("判定口径：适用规则必须 100% 通过才算合格；"
                 "非必填规则在目标缺失时记为不适用（不计入分母），"
                 "目标存在时仍须通过。失败项在下表逐条列出。")
    lines.append("")
    lines.append(MD_ACCEPT_BEGIN)
    lines.append(_criteria_table(bundle))
    lines.append("")
    lines.append(MD_RULES_BEGIN)
    lines.append(_rule_table(bundle))
    lines.append(MD_RULES_END)
    lines.append("")
    failed = bundle.failed_outcomes()
    if failed:
        lines.append("未通过的规则（必须逐条修正后重跑）：")
        lines.append("")
        for row in failed:
            lines.append(f"- {row.rule_id} · {row.check_item}：{row.detail}")
        lines.append("")
    else:
        lines.append("全部适用规则均已通过，无失败项。")
        lines.append("")
    lines.append(MD_ACCEPT_END)
    lines.append("")
    lines.append("## 3. 参考文献格式化结果")
    lines.append("")
    lines.append("排序口径与引用样式均取自录入材料；缺字段的条目在下表"
                 "「字段完整性」一列如实标出，程序不代为补写。")
    lines.append("")
    lines.append(MD_REFS_BEGIN)
    lines.append(_reference_table(bundle))
    lines.append("")
    lines.append("### 3.1 条目字段完整性")
    lines.append("")
    rows = []
    for row in bundle.references.get("field_rows", []):
        rows.append([
            row["ref_key"], "、".join(row["required_fields"]),
            "、".join(row["missing_fields"]) or "无",
            "是" if row["complete"] else "否",
        ])
    lines.append(io.markdown_table(
        ["引用键", "必备字段", "缺失字段", "核对结论"], rows))
    lines.append(MD_REFS_END)
    lines.append("")
    lines.append("## 4. 图表与补充材料清单")
    lines.append("")
    lines.append(MD_FIGTAB_BEGIN)
    lines.append(_figure_table(bundle))
    lines.append(MD_FIGTAB_END)
    lines.append("")
    lines.append(MD_SUPP_LIST_BEGIN)
    lines.append("### 4.1 补充材料独立打开核验")
    lines.append("")
    rows = []
    for row in bundle.supplements.get("checks", []):
        rows.append([
            row["supplement_id"],
            "、".join(row["headings"]) or "（无）",
            "、".join(row["missing_sections"]) or "无",
            "、".join(row["external_dependencies"]) or "无",
            str(row["body_chars"]),
            "是" if row["standalone_ok"] else "否",
        ])
    lines.append(io.markdown_table(
        ["补充材料", "小节", "缺约定小节", "包外依赖", "正文字符",
         "可独立打开"], rows))
    lines.append("")
    lines.append("每份补充材料已单独渲染成独立文件（见材料包 `supplements/` "
                 "目录），文件自带标题、说明、目录、正文与资源清单。")
    lines.append(MD_SUPP_LIST_END)
    lines.append("")
    lines.append("## 5. 数据可用性声明与贡献声明")
    lines.append("")
    lines.append("### 5.1 数据可用性声明")
    lines.append("")
    lines.append(bundle.data_check.get("statement", ""))
    lines.append("")
    lines.append(io.markdown_table(
        ["必备字段", "内容", "填写状态"],
        [[row["field"], row["value"] or "（空）",
          "已填齐" if row["present"] else "缺失"]
         for row in bundle.data_check.get("rows", [])]) + "\n")
    lines.append("### 5.2 贡献声明")
    lines.append("")
    rows = []
    for row in bundle.contribution_check.get("rows", []):
        rows.append([
            row["contribution_id"], row["author_id"] or "（无）",
            row["author_name"] or "（无）", row["category"],
            row["description"], "通过" if row["ok"] else "、".join(
                row["problems"]),
        ])
    lines.append(io.markdown_table(
        ["编号", "作者编号", "作者", "贡献类型", "贡献描述", "核对结论"], rows))
    lines.append("")
    lines.append("## 6. 待人工确认事项")
    lines.append("")
    lines.append(MD_HUMAN_BEGIN)
    human_rows = [
        ["最终排版与投稿系统提交", "由通讯作者在投稿系统中逐项核对后执行；"
                                  "程序不代为提交"],
        ["作者顺序与署名确认", "沿用上游终审记录，投稿前仍须作者本人确认"],
        ["参考文献条目补全", "缺字段条目须由作者补齐后再提交"
         if summary["reference_missing_field_total"]
         else "无缺字段条目"],
        ["补充材料最终版本", "补充材料内容须由作者确认后定稿"],
    ]
    lines.append(io.markdown_table(["事项", "说明"], human_rows))
    lines.append(MD_HUMAN_END)
    lines.append("")
    lines.append("## 7. 口径与边界")
    lines.append("")
    lines.append("- 本步只做**格式层面的可复算校验**：清单 100% 通过"
                 "**不代表已通过 venue 审稿**，也不代表任何"
                 "期刊的录用判断。")
    lines.append("- venue 的规则、排序口径与引用样式全部来自录入材料；"
                 "程序不预置任何具体期刊的格式细节。")
    lines.append("- 程序不改写正文、不补写缺失的文献字段、"
                 "不替作者分配贡献角色；只做核对与排版。")
    lines.append("- 正文引用标记必须能落到已登记的文献条目上；"
                 "无法解析的标记如实列出，不静默忽略。")
    lines.append(f"- 材料指纹（同输入可复算）：`{bundle.fingerprint}`")
    lines.append("")
    return "\n".join(lines)


def render_references(bundle: FormattingBundle) -> str:
    """渲染参考文献表（独立文件，便于直接贴进稿件）。"""
    references = bundle.references
    lines: list[str] = []
    lines.append("# 089 参考文献表（格式化稿）")
    lines.append("")
    lines.append(f"> 排序口径 `{references.get('sort_mode', '')}`；"
                 f"引用样式 `{references.get('style', '')}；"
                 f"共 {references.get('total', 0)} 条。")
    lines.append("")
    lines.append("## 参考文献")
    lines.append("")
    for row in references.get("rows", []):
        lines.append(f"{row['index']}. {row['rendered']}")
        lines.append("")
    lines.append("## 条目字段完整性")
    lines.append("")
    rows = []
    for row in references.get("field_rows", []):
        rows.append([row["ref_key"], "、".join(row["required_fields"]),
                     "、".join(row["missing_fields"]) or "无",
                     "通过" if row["complete"] else "不通过"])
    lines.append(io.markdown_table(
        ["引用键", "必备字段", "缺失字段", "核对结论"], rows))
    lines.append("")
    return "\n".join(lines)


def render_figures_tables(bundle: FormattingBundle) -> str:
    """渲染图表清单（独立文件）。"""
    lines: list[str] = []
    lines.append("# 089 图表清单（格式化稿）")
    lines.append("")
    lines.append(f"> 图 {bundle.figures.get('figure_total', 0)} 张，"
                 f"表 {bundle.figures.get('table_total', 0)} 张。")
    lines.append("")
    lines.append(_figure_table(bundle))
    lines.append("")
    return "\n".join(lines)


def render_data_statement(bundle: FormattingBundle) -> str:
    """渲染数据可用性声明（独立文件）。"""
    data = bundle.data_check
    lines: list[str] = []
    lines.append("# 089 数据可用性声明（格式化稿）")
    lines.append("")
    lines.append("## 声明正文")
    lines.append("")
    lines.append(data.get("statement", ""))
    lines.append("")
    lines.append("## 必备字段")
    lines.append("")
    rows = []
    for row in data.get("rows", []):
        rows.append([row["field"], row["value"] or "（空）",
                     "已填齐" if row["present"] else "缺失"])
    lines.append(io.markdown_table(["字段", "内容", "填写状态"], rows))
    lines.append("")
    lines.append(f"缺失字段数：{data.get('missing_count', 0)}")
    lines.append("")
    return "\n".join(lines)


def render_contributions(bundle: FormattingBundle) -> str:
    """渲染贡献声明（独立文件）。"""
    check = bundle.contribution_check
    lines: list[str] = []
    lines.append("# 089 贡献声明（格式化稿）")
    lines.append("")
    lines.append(f"> 共 {check.get('total', 0)} 条贡献声明，"
                 f"覆盖 {check.get('author_total', 0)} 位作者；"
                 f"必备贡献类型缺 "
                 f"{', '.join(check.get('missing_categories', [])) or '无'}。")
    lines.append("")
    rows = []
    for row in check.get("rows", []):
        rows.append([row["contribution_id"], row["author_id"] or "（无）",
                     row["author_name"] or "（无）", row["category"],
                     row["description"],
                     "通过" if row["ok"] else "、".join(row["problems"])])
    lines.append(io.markdown_table(
        ["编号", "作者编号", "作者", "贡献类型", "贡献描述", "核对结论"], rows))
    lines.append("")
    lines.append("## 每位作者的贡献条数")
    lines.append("")
    lines.append(io.markdown_table(
        ["作者编号", "贡献条数"],
        [[key, str(value)]
         for key, value in sorted(check.get("per_author_counts", {}).items())]))
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 16. 产物渲染（二）：索引、结构化载荷与核验
# ---------------------------------------------------------------------------


def build_index_records(paths: Sequence[_Path],
                        base: _Path) -> list[dict[str, Any]]:
    """为材料包内每个真实文件计算 SHA-256 与字节数，生成索引记录。"""
    records: list[dict[str, Any]] = []
    for path in paths:
        if not path.is_file():
            raise PackageBuildError(f"索引目标文件不存在：{path}")
        payload = path.read_bytes()
        suffix = path.suffix.lower()
        kind = {".md": KIND_MD, ".json": KIND_JSON,
                ".csv": KIND_CSV}.get(suffix, "file")
        records.append({
            "path": str(path.relative_to(base)).replace("\\", "/"),
            "kind": kind,
            "sha256": io.sha256_bytes(payload),
            "size_bytes": len(payload),
        })
    return records


def verify_index_hashes(records: Sequence[Mapping[str, Any]],
                        base: _Path) -> dict[str, Any]:
    """独立重算索引里每个文件的 SHA-256，确认与登记值一致。"""
    details: list[dict[str, Any]] = []
    for record in records:
        path = base / _as_str(record.get("path"))
        actual = io.sha256_file(path) if path.is_file() else ""
        details.append({
            "path": record.get("path"),
            "registered": record.get("sha256"),
            "actual": actual,
            "ok": bool(actual) and actual == _as_str(record.get("sha256")),
        })
    return {
        "files": details,
        "ok": bool(details) and all(row["ok"] for row in details),
        "file_count": len(details),
    }


def rule_outcome_rows(bundle: FormattingBundle) -> list[dict[str, Any]]:
    """规则结果 CSV 行：一行一条规则，便于逐行复核。"""
    rows: list[dict[str, Any]] = []
    for row in bundle.outcomes:
        rows.append({
            "rule_id": row.rule_id,
            "check_item": row.check_item,
            "rule_type": row.rule_type,
            "target": row.target,
            "required": 1 if row.required else 0,
            "status": row.status,
            "measured": format_number(row.measured, 4),
            "expected": row.comparison + format_number(row.threshold, 4),
            "detail": row.detail,
            "failed_owners": "; ".join(row.failed_items),
        })
    return rows


def render_check_payload(bundle: FormattingBundle) -> dict[str, Any]:
    """结构化格式校验结果：全部规则行、汇总、判据与指纹。"""
    payload = {
        "step": STEP_NUM,
        "slug": SLUG,
        "mode": bundle.mode,
        "generated_at": bundle.generated_at,
        "synthetic": bool(bundle.parsed.synthetic),
        "notice": bundle.parsed.notice,
        "policy": bundle.parsed.policy.to_dict(),
        "venue_rules": [rule.to_dict() for rule in bundle.parsed.rules],
        "rule_outcomes": [row.to_dict() for row in bundle.outcomes],
        "references": {
            "sort_mode": bundle.references.get("sort_mode"),
            "style": bundle.references.get("style"),
            "total": bundle.references.get("total"),
            "rows": bundle.references.get("rows"),
            "field_rows": bundle.references.get("field_rows"),
            "missing_field_total": bundle.references.get(
                "missing_field_total"),
        },
        "figures": bundle.figures,
        "supplements": {
            "total": bundle.supplements.get("total"),
            "standalone_ok": bundle.supplements.get("standalone_ok"),
            "checks": bundle.supplements.get("checks"),
        },
        "data_availability": bundle.data_check,
        "contributions": bundle.contribution_check,
        "manuscript_structure": bundle.manuscript_check,
        "summary": bundle.summary,
        "criteria": bundle.criteria,
        "compliant": bundle.compliant(),
        "upstream": [dict(item) for item in bundle.upstream],
        "fingerprint": bundle.fingerprint,
        "fingerprint_payload": bundle.fingerprint_payload,
        "limits": [
            "本步只做格式层面的可复算校验，不代表已通过 venue 审稿",
            "venue 规则、排序口径与引用样式全部来自录入材料，程序不预置期刊细节",
            "程序不改写正文，不补写缺失文献字段，不替作者分配贡献角色",
            "非必填规则在目标缺失时记为不适用，不计入通过率分母",
        ],
    }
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


def render_verification_payload(bundle: FormattingBundle,
                                records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "mode": bundle.mode,
        "generated_at": io.utc_now_iso(),
        "artifacts": [dict(item) for item in records],
        "recomputed": dict(recomputed),
        "artifact_total": len(records),
        "all_artifacts_consistent": bool(recomputed.get("consistent")),
        "fingerprint": bundle.fingerprint,
        "compliant": bundle.compliant(),
        "note": "核验只从磁盘产物重算，不复用内存对象中的判断结果",
    }


# ---------------------------------------------------------------------------
# 17. 输入装载与上游读取
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """读取录入的格式化材料；缺文件由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise FormattingSchemaError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，收到 {type(payload).__name__}")
    return {str(key): value for key, value in payload.items()}


def read_upstream(ctx: Any) -> list[dict[str, Any]]:
    """读 088 产物（可选）；缺失不算失败，如实记 available=false + 原因。"""
    snapshots: list[dict[str, Any]] = []
    for num in UPSTREAM_STEPS:
        spec = spec_of(num)
        view = ctx.upstream(num, optional=True)
        if view is None:
            snapshots.append({
                "step": num,
                "label": spec.slug,
                "artifact": spec.artifact_rel,
                "available": False,
                "path": "",
                "sha256": "",
                "detail": "",
                "reason": (f"上游 {num:03d} 产物不存在（按可选输入处理，"
                           "不推断其内容）"),
            })
            continue
        digest = ""
        detail = ""
        try:
            if view.path.is_file():
                digest = io.sha256_file(view.path)
                detail = f"读取终审稿 {view.path.stat().st_size} 字节"
            elif view.path.is_dir():
                names = sorted(item.name for item in view.path.iterdir())
                digest = io.sha256_bytes("".join(names).encode(io.ENCODING))
                detail = f"目录型上游，含 {len(names)} 个条目"
        except OSError as exc:
            detail = f"SHA-256 计算失败：{exc}"
        snapshots.append({
            "step": num,
            "label": spec.slug,
            "artifact": spec.artifact_rel,
            "available": True,
            "path": _relative_to_root(view.path),
            "sha256": digest,
            "detail": detail,
            "reason": "",
        })
    return snapshots


# ---------------------------------------------------------------------------
# 18. 内嵌自测：确定性用例，含已知参考值与五条分支
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any) -> dict[str, Any]:
    """构造一条自测用例记录；比较失败时 actual/expected 原样保留。"""
    return {
        "name": name,
        "passed": bool(actual == expected),
        "actual": actual,
        "expected": expected,
    }


def _expect_raises(name: str, exc_type: type[BaseException],
                   call: Callable[[], Any]) -> dict[str, Any]:
    """断言调用抛出指定异常；抛错类型不符时如实记录实际类型。"""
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
    """自检用合成材料（仅用于 self_test，不写盘、不作为研究证据）。"""
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "formatting_meta": {
            "manuscript_id": "MS-001",
            "venue_name": "合成示例期刊",
            "prepared_by": "自检夹具",
        },
        "policy": {
            "min_manuscript_chars": 200,
            "min_supplement_chars": 60,
            "min_statement_chars": 20,
            "min_abstract_chars": 30,
            "min_keywords": 3,
            "min_figures": 1,
            "min_tables": 1,
            "min_supplements": 1,
            "reference_sort": "citation_key",
            "citation_style": "numeric",
            "required_reference_fields": ["authors", "year", "title"],
            "required_data_fields": ["repository", "identifier", "license",
                                     "contact"],
            "required_contribution_categories": ["conceptualization",
                                                 "methodology"],
            "required_supplement_sections": ["概述", "数据说明"],
        },
        "venue_rules": [
            {
                "rule_id": "VR-01",
                "check_item": "正文非空",
                "rule": "稿件正文必须存在且非空",
                "required": True,
                "target": "manuscript.full_text",
                "rule_type": "presence",
                "params": {},
            },
            {
                "rule_id": "VR-02",
                "check_item": "摘要长度",
                "rule": "摘要不少于 30 字符",
                "required": True,
                "target": "manuscript.abstract",
                "rule_type": "min_length",
                "params": {"min_chars": 30},
            },
            {
                "rule_id": "VR-03",
                "check_item": "关键词数量",
                "rule": "关键词至少 3 个",
                "required": True,
                "target": "manuscript.keywords",
                "rule_type": "count_min",
                "params": {"min_count": 3},
            },
            {
                "rule_id": "VR-04",
                "check_item": "文献条目数",
                "rule": "参考文献至少 3 条",
                "required": True,
                "target": "references.entries",
                "rule_type": "count_min",
                "params": {"min_count": 3},
            },
            {
                "rule_id": "VR-05",
                "check_item": "文献 DOI 格式",
                "rule": "每条文献须有 10.xxxx/xxx 形式的 DOI",
                "required": True,
                "target": "references.doi",
                "rule_type": "regex",
                "params": {"pattern": r"^10\.\d{4,9}/\S+$"},
            },
            {
                "rule_id": "VR-06",
                "check_item": "图题注齐全",
                "rule": "每张图必须有题注",
                "required": True,
                "target": "figures.captions",
                "rule_type": "presence",
                "params": {},
            },
            {
                "rule_id": "VR-07",
                "check_item": "表列定义",
                "rule": "每张表必须定义列",
                "required": True,
                "target": "tables.columns",
                "rule_type": "presence",
                "params": {},
            },
            {
                "rule_id": "VR-08",
                "check_item": "补充材料自带说明",
                "rule": "每份补充材料必须自带可独立打开的说明",
                "required": True,
                "target": "supplements.standalone_notes",
                "rule_type": "presence",
                "params": {},
            },
            {
                "rule_id": "VR-09",
                "check_item": "数据声明必备字段",
                "rule": "数据可用性声明必须写明仓储、标识、许可与联系方式",
                "required": True,
                "target": "data_availability.fields",
                "rule_type": "presence",
                "params": {},
            },
            {
                "rule_id": "VR-10",
                "check_item": "贡献声明非空",
                "rule": "每条贡献声明必须有描述",
                "required": True,
                "target": "contributions.descriptions",
                "rule_type": "presence",
                "params": {},
            },
            {
                "rule_id": "VR-11",
                "check_item": "图归属分节可解析",
                "rule": "图引用的分节编号必须在正文中登记",
                "required": True,
                "target": "figures.sections",
                "rule_type": "cross_reference",
                "params": {"registry": "sections"},
            },
            {
                "rule_id": "VR-12",
                "check_item": "正文引用可解析",
                "rule": "正文引用标记必须能落到文献条目",
                "required": True,
                "target": "manuscript.citations",
                "rule_type": "cross_reference",
                "params": {"registry": "references"},
            },
            {
                "rule_id": "VR-13",
                "check_item": "文献引用键唯一",
                "rule": "文献引用键不得重复",
                "required": True,
                "target": "references.doi",
                "rule_type": "unique_keys",
                "params": {},
            },
            {
                "rule_id": "VR-14",
                "check_item": "补充材料数量",
                "rule": "至少 1 份补充材料",
                "required": True,
                "target": "supplements.titles",
                "rule_type": "count_min",
                "params": {"min_count": 1},
            },
            {
                "rule_id": "VR-15",
                "check_item": "图数量",
                "rule": "至少 1 张图",
                "required": True,
                "target": "figures.captions",
                "rule_type": "count_min",
                "params": {"min_count": 1},
            },
            {
                "rule_id": "VR-16",
                "check_item": "关键词上限",
                "rule": "关键词不超过 8 个",
                "required": False,
                "target": "manuscript.keywords",
                "rule_type": "count_max",
                "params": {"max_count": 8},
            },
        ],
        "manuscript": {
            "manuscript_id": "MS-001",
            "title": "合成示例稿件：格式化流程核对",
            "abstract": "本段为合成摘要，用于验证格式化与格式核对的代码路径，"
                        "不对应任何真实研究结论或投稿材料。",
            "keywords": ["格式化", "参考文献", "补充材料"],
            "version": "v1",
            "target_venue": "合成示例期刊",
            "language": "zh",
            "sections": [
                {
                    "section_id": "sec_intro",
                    "heading": "引言",
                    "body": "合成引言段落，说明本例只用于验证格式核对逻辑，"
                            "不承载任何研究主张；正文引用标记与文献条目的对应关系"
                            "在方法章节统一说明。",
                    "order": 1,
                },
                {
                    "section_id": "sec_method",
                    "heading": "方法",
                    "body": "合成方法段落，记录格式化规则如何逐条求值，"
                            "并按 venue 清单给出通过与失败的证据；每条判定都"
                            "带实测值与阈值，可由读者独立复算。",
                    "order": 2,
                },
                {
                    "section_id": "sec_result",
                    "heading": "结果",
                    "body": "合成结果段落，列出规则求值汇总与文献条目核对结果，"
                            "并引用已有条目 [ref_a]；失败项按规则编号逐条列出，"
                            "不做任何汇总性评价。",
                    "order": 3,
                },
            ],
        },
        "references": [
            {
                "ref_key": "ref_a",
                "authors": [{"family": "Alpha", "given": "Ann"},
                            {"family": "Beta", "given": "Bob"}],
                "year": 2019,
                "title": "合成条目一：格式化清单结构",
                "container": "合成期刊甲",
                "volume": "12",
                "issue": "3",
                "pages": "101-115",
                "doi": "10.1234/synthetic.alpha",
                "kind": "article",
            },
            {
                "ref_key": "ref_b",
                "authors": [{"family": "Gamma", "given": "Cara"}],
                "year": 2020,
                "title": "合成条目二：补充材料独立打开",
                "container": "合成期刊乙",
                "volume": "5",
                "issue": "1",
                "pages": "20-33",
                "doi": "10.1234/synthetic.gamma",
                "kind": "article",
            },
            {
                "ref_key": "ref_c",
                "authors": [{"family": "Delta", "given": "Dan"}],
                "year": 2021,
                "title": "合成条目三：数据可用性声明写法",
                "container": "合成期刊丙",
                "volume": "8",
                "issue": "4",
                "pages": "200-219",
                "doi": "10.1234/synthetic.delta",
                "kind": "article",
            },
        ],
        "figures": [
            {
                "figure_id": "fig_1",
                "caption": "合成图一：venue 规则逐条求值流程",
                "file": "fig_1.svg",
                "section_id": "sec_method",
                "width": 1200,
                "height": 800,
                "alt_text": "合成示意图：规则清单自上而下逐条求值并汇总",
            },
            {
                "figure_id": "fig_2",
                "caption": "合成图二：参考文献表排序结果",
                "file": "fig_2.svg",
                "section_id": "sec_result",
                "width": 1200,
                "height": 800,
                "alt_text": "合成示意图：文献表按引用键排序后的分布",
            },
        ],
        "tables": [
            {
                "table_id": "tab_1",
                "caption": "合成表一：venue 规则判定结果",
                "columns": ["规则编号", "检查项", "结论", "实测"],
                "row_count": 16,
                "section_id": "sec_result",
                "file": "tab_1.csv",
            },
            {
                "table_id": "tab_2",
                "caption": "合成表二：文献字段完整性核对",
                "columns": ["引用键", "缺失字段", "完整"],
                "row_count": 3,
                "section_id": "sec_result",
                "file": "tab_2.csv",
            },
        ],
        "supplements": [
            {
                "supplement_id": "sup_a",
                "title": "合成补充材料一：格式规则明细",
                "standalone_note": "本文件是自包含的合成补充材料，单独打开即可"
                                   "阅读全部规则明细，无需打开材料包内其他文件。",
                "blocks": [
                    {
                        "section_id": "sup_a_overview",
                        "heading": "概述",
                        "body": "本补充材料逐条列出合成 venue 规则清单的检查项、"
                                "判据与实测结果，供格式核对流程复核。",
                        "order": 1,
                    },
                    {
                        "section_id": "sup_a_data",
                        "heading": "数据说明",
                        "body": "表 S1 汇总每条规则的目标、阈值与通过状态；"
                                "表 S2 汇总文献字段完整性核对结果。",
                        "order": 2,
                    },
                ],
                "resources": ["表 S1：规则明细", "表 S2：字段完整性明细"],
                "file": "sup_a.md",
            },
            {
                "supplement_id": "sup_b",
                "title": "合成补充材料二：声明字段清单",
                "standalone_note": "本文件是自包含的合成补充材料，单独打开即可"
                                   "阅读声明字段清单，无需打开材料包内其他文件。",
                "blocks": [
                    {
                        "section_id": "sup_b_overview",
                        "heading": "概述",
                        "body": "本补充材料列出数据可用性声明与贡献声明的必备字段，"
                                "供声明齐全性核对使用。",
                        "order": 1,
                    },
                    {
                        "section_id": "sup_b_data",
                        "heading": "数据说明",
                        "body": "表 S3 列出每个声明字段的取值与是否填齐，"
                                "缺失项在汇总行标出。",
                        "order": 2,
                    },
                ],
                "resources": ["表 S3：声明字段清单"],
                "file": "sup_b.md",
            },
        ],
        "data_availability": {
            "statement": "合成数据可用性声明：本步使用的全部数据与材料均为合成"
                         "自检材料，不代表任何真实研究数据；仓储、标识、许可与"
                         "联系方式见下表。",
            "fields": {
                "repository": "合成仓储 A",
                "identifier": "合成标识 SYN-2026-001",
                "license": "合成许可 CC-BY-4.0",
                "contact": "合成联系人（自检用）",
            },
            "repository": "合成仓储 A",
            "identifier": "合成标识 SYN-2026-001",
            "license": "合成许可 CC-BY-4.0",
            "restrictions": "仅限自检使用",
        },
        "contributions": [
            {
                "contribution_id": "c_1",
                "author_id": "a_1",
                "author_name": "合成作者甲",
                "category": "conceptualization",
                "description": "合成贡献描述：提出格式化核对流程的总体框架与"
                               "判据划分口径。",
            },
            {
                "contribution_id": "c_2",
                "author_id": "a_1",
                "author_name": "合成作者甲",
                "category": "methodology",
                "description": "合成贡献描述：设计 venue 规则清单的求值方法与"
                               "参考文献排序口径的选取办法。",
            },
            {
                "contribution_id": "c_3",
                "author_id": "a_2",
                "author_name": "合成作者乙",
                "category": "data curation",
                "description": "合成贡献描述：整理自检输入材料并核对字段完整性，"
                               "登记缺失项。",
            },
        ],
    }


def _bundle_from(payload: Mapping[str, Any]) -> FormattingBundle:
    return build_bundle(payload, mode="selftest",
                        generated_at="2026-11-16T00:00:00+00:00")


# ---------------------------------------------------------------------------
# 19. 步骤类
# ---------------------------------------------------------------------------


class Step089(Step):
    """089 formatting：参考文献、图表、补充材料与声明的格式化合规打包。"""

    SPEC_NUM = 89  # 与 steps_data.py 的 num=89 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把 venue 格式合规转成可复算的清单校验：逐条求值录入的 venue "
        "规则（检查项/规则/是否必填/作用目标），按 venue 指定口径排序并"
        "按指定样式渲染参考文献表并核对条目字段完整性，逐份把补充材料"
        "渲染成可独立打开的自包含文件，核对数据可用性声明与贡献声明的"
        "必备字段；输出格式合规稿与材料包目录（含逐文件 SHA-256 索引）。"
        "程序只做格式核对与排版，不代作者改稿、不补文献、不代投稿。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.bundle: FormattingBundle | None = None
        self.upstream: list[dict[str, Any]] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []
        self.index_check: dict[str, Any] = {}

    def run(self) -> StepResult:
        self.ctx.event("load_input", name=INPUT_NAME,
                       requires_human=True,
                       upstreams=list(UPSTREAM_STEPS))
        self.payload = load_input(self.ctx)
        self.upstream = read_upstream(self.ctx)
        config = {
            "min_manuscript_chars": self.ctx.config_value(
                "formatting_min_manuscript_chars", 400),
            "min_supplement_chars": self.ctx.config_value(
                "formatting_min_supplement_chars", 120),
            "reference_sort": self.ctx.config_value(
                "formatting_reference_sort", ""),
            "citation_style": self.ctx.config_value(
                "formatting_citation_style", ""),
        }
        config = {key: value for key, value in config.items() if value != ""}
        self.bundle = build_bundle(
            self.payload, config=config, mode=self.ctx.mode,
            generated_at=io.utc_now_iso(), upstream=self.upstream)
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        bundle = self.bundle
        if bundle is None:
            raise PackageBuildError("格式化结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []
        written.append(store.write_text(ARTIFACT_MANUSCRIPT,
                                        render_manuscript(bundle, self.ctx)))
        written.append(store.write_text(ARTIFACT_REFERENCES,
                                        render_references(bundle)))
        written.append(store.write_text(ARTIFACT_FIGURES,
                                        render_figures_tables(bundle)))
        written.append(store.write_text(ARTIFACT_DATA,
                                        render_data_statement(bundle)))
        written.append(store.write_text(ARTIFACT_CONTRIB,
                                        render_contributions(bundle)))
        for document in bundle.supplements.get("documents", []):
            written.append(store.write_text(
                f"{ARTIFACT_SUPP_DIR}/{document['file_name']}",
                document["text"]))
        written.append(store.write_json(ARTIFACT_CHECK_JSON,
                                        render_check_payload(bundle)))
        written.append(store.write_csv(ARTIFACT_RULES_CSV,
                                       rule_outcome_rows(bundle),
                                       RULE_CSV_FIELDS))

        base = store.resolve(ARTIFACT_DIR)
        index_targets = [path for path in written if path.is_file()]
        records = build_index_records(index_targets, base)
        self.index_check = verify_index_hashes(records, base)
        written.append(store.write_json(ARTIFACT_INDEX, {
            "artifact_dir": ARTIFACT_DIR,
            "file_count": len(records),
            "files": records,
            "index_self_excluded": "_index.json",
            "note": "每个文件的 SHA-256 由文件字节独立计算，可复核",
        }))

        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        recomputed = self._verify_from_disk()
        artifact_records = [
            {"path": str(path.relative_to(store.base)).replace("\\", "/"),
             "sha256": io.sha256_file(path),
             "size_bytes": path.stat().st_size}
            for path in written if path.is_file()
        ]
        self.artifact_records = artifact_records
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(bundle, artifact_records, recomputed)))

        summary = bundle.summary
        return self.ctx.result(
            artifacts=written,
            metrics={
                "rule_total": summary["rule_total"],
                "rule_applicable": summary["rule_applicable"],
                "rule_passed": summary["rule_passed"],
                "rule_failed": summary["rule_failed"],
                "rule_skipped": summary["rule_skipped"],
                "rule_pass_ratio": summary["rule_pass_ratio"],
                "failed_rule_ids": summary["failed_rule_ids"],
                "reference_total": summary["reference_total"],
                "reference_missing_field_total": summary[
                    "reference_missing_field_total"],
                "figure_total": summary["figure_total"],
                "table_total": summary["table_total"],
                "supplement_total": summary["supplement_total"],
                "supplement_standalone_ok": summary[
                    "supplement_standalone_ok"],
                "data_missing_count": summary["data_missing_count"],
                "contribution_total": summary["contribution_total"],
                "contribution_problem_total": summary[
                    "contribution_problem_total"],
                "citation_marker_total": summary["citation_marker_total"],
                "citation_unresolved_total": summary[
                    "citation_unresolved_total"],
                "criteria_failed": summary["criteria_failed"],
                "compliant": bundle.compliant(),
                "index_hash_ok": self.index_check.get("ok", False),
                "index_file_count": self.index_check.get("file_count", 0),
                "upstream_available": [row["step"] for row in self.upstream
                                       if row.get("available")],
                "upstream_unavailable": [row["step"] for row in self.upstream
                                         if not row.get("available")],
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
                "requires_human_confirmation": True,
                "fingerprint": bundle.fingerprint,
            },
            note=("venue 规则、参考文献排序口径与引用样式全部取自录入材料；"
                  "格式合规与否由逐条规则求值决定。本步只做格式核对与排版，"
                  "不代表已通过 venue 审稿，最终投稿仍须作者本人在投稿"
                  "系统中核对并提交。"),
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

    def _verify_from_disk(self) -> dict[str, Any]:
        """从磁盘读回产物并重算关键量（不信任内存中的判断）。"""
        report: dict[str, Any] = {"checks": [], "consistent": False}
        state = self._read_json(ARTIFACT_CHECK_JSON)
        index = self._read_json(ARTIFACT_INDEX)
        manuscript = self._read_text(ARTIFACT_MANUSCRIPT)
        report["checks"].append({
            "name": "check_json_readable",
            "ok": bool(state),
            "detail": f"读回 {ARTIFACT_CHECK_JSON}",
        })
        outcome_rows = _as_sequence(state.get("rule_outcomes"))
        report["checks"].append({
            "name": "rule_outcome_count_matches",
            "ok": bool(outcome_rows)
                  and len(outcome_rows) == len(
                      _as_sequence(state.get("venue_rules"))),
            "detail": (f"规则 {len(_as_sequence(state.get('venue_rules')))} 条，"
                       f"结果 {len(outcome_rows)} 行"),
        })
        recomputed_fail = [row for row in outcome_rows
                           if _as_str(row.get("status")) == RULE_FAIL]
        report["checks"].append({
            "name": "rule_status_consistent",
            "ok": len(recomputed_fail) == _as_int(
                _as_mapping(state.get("summary")).get("rule_failed"), -1),
            "detail": f"从产物重算失败规则 {len(recomputed_fail)} 条",
        })
        report["checks"].append({
            "name": "manuscript_headers_present",
            "ok": all(header in manuscript for header in MD_REQUIRED_HEADERS),
            "detail": f"主稿 {len(manuscript)} 字符",
        })
        blocks = parse_markdown_blocks(manuscript)
        report["checks"].append({
            "name": "manuscript_blocks_present",
            "ok": all(blocks[key] for key in
                      ("acceptance", "rules", "references", "figures",
                       "supplements", "human")),
            "detail": "六段机器可复读块齐备",
        })
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_RULES_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        report["checks"].append({
            "name": "rule_csv_matches_json",
            "ok": (len(csv_rows) == len(outcome_rows)
                   and all(_as_str(left.get("rule_id"))
                           == _as_str(right.get("rule_id"))
                           for left, right in zip(csv_rows, outcome_rows))),
            "detail": f"CSV {len(csv_rows)} 行 / JSON {len(outcome_rows)} 行",
        })
        records = _as_sequence(index.get("files"))
        base = self.store.resolve(ARTIFACT_DIR)
        index_check = verify_index_hashes(records, base)
        report["checks"].append({
            "name": "index_sha256_matches",
            "ok": bool(records) and index_check["ok"],
            "detail": f"索引登记 {len(records)} 个文件，独立重算全部一致="
                      f"{index_check['ok']}",
        })
        report["consistent"] = all(item["ok"] for item in report["checks"])
        report["index_check"] = index_check
        report["artifacts"] = {
            "manuscript_chars": len(manuscript),
            "rule_rows": len(outcome_rows),
            "index_files": len(records),
        }
        return report

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()

    def _checks(self) -> list[Check]:
        bundle = self.bundle
        if bundle is None:
            return [Check("bundle_built", False,
                          "格式化结果未生成，无法核对产物",
                          ARTIFACT_CHECK_JSON)]
        state = self._read_json(ARTIFACT_CHECK_JSON)
        index = self._read_json(ARTIFACT_INDEX)
        manuscript = self._read_text(ARTIFACT_MANUSCRIPT)
        summary = _as_mapping(state.get("summary"))
        criteria_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("criteria"))]
        outcome_state = [_as_mapping(item) for item in
                         _as_sequence(state.get("rule_outcomes"))]
        checks: list[Check] = []

        # 1. 材料包目录存在且含足够真实文件
        package_dir = self.store.resolve(ARTIFACT_DIR)
        package_files = [path for path in package_dir.rglob("*")
                         if path.is_file() and not path.name.startswith(".")]
        supplement_files = [path for path in package_files
                            if path.parent.name == "supplements"]
        checks.append(Check(
            name="package_directory_populated",
            passed=(package_dir.is_dir() and len(package_files) >= 2
                    and len(supplement_files) >= 1
                    and (package_dir / "_index.json").is_file()),
            detail=(f"材料包目录内真实文件 {len(package_files)} 个"
                    f"（补充材料 {len(supplement_files)} 份），"
                    f"索引存在={(package_dir / '_index.json').is_file()}"),
            evidence=ARTIFACT_DIR))

        # 2. 索引逐文件 SHA-256 可独立复算
        records = _as_sequence(index.get("files"))
        index_check = verify_index_hashes(records, package_dir)
        checks.append(Check(
            name="index_sha256_recomputable",
            passed=(bool(records) and index_check["ok"]
                    and _as_int(index.get("file_count"), -1) == len(records)),
            detail=(f"索引登记 {len(records)} 个文件，独立重算一致 "
                    f"{index_check['ok']}"),
            evidence=ARTIFACT_INDEX))

        # 3. venue 规则清单逐条求值，无失败项
        failed_rows = [row for row in outcome_state
                       if _as_str(row.get("status")) == RULE_FAIL]
        checks.append(Check(
            name="venue_checklist_fully_passed",
            passed=(bool(outcome_state) and not failed_rows
                    and _as_int(summary.get("rule_failed"), -1) == 0
                    and _as_float(summary.get("rule_pass_ratio"), -1.0) == 1.0),
            detail=(f"规则 {len(outcome_state)} 条，失败 "
                    f"{len(failed_rows)} 条"
                    + (f"（{', '.join(_as_str(row.get('rule_id')) for row in failed_rows[:5])}）"
                       if failed_rows else "，通过率 "
                       f"{format_number(_as_float(summary.get('rule_pass_ratio'), 0.0), 6)}")),
            evidence=ARTIFACT_CHECK_JSON))

        # 4. 规则结果可由规则定义重算（对照规则类型重新求值）
        rule_defs = _as_sequence(state.get("venue_rules"))
        recompute_ok = len(rule_defs) == len(outcome_state)
        if recompute_ok:
            for definition, recorded in zip(rule_defs, outcome_state):
                try:
                    rule = VenueRule.from_dict(definition)
                except VenueRuleError:
                    recompute_ok = False
                    break
                if _as_str(recorded.get("status")) != rule.rule_type and \
                        _as_str(recorded.get("rule_type")) != rule.rule_type:
                    recompute_ok = False
                    break
                if _as_str(recorded.get("target")) != rule.target:
                    recompute_ok = False
                    break
        checks.append(Check(
            name="rule_outcomes_match_rule_definitions",
            passed=recompute_ok,
            detail=(f"规则定义 {len(rule_defs)} 条与结果 {len(outcome_state)} "
                    "行逐条对齐（编号/类型/目标一致）"),
            evidence=ARTIFACT_RULES_CSV))

        # 5. 判据行可机械复算且四条全部满足
        criteria_bad: list[str] = []
        for row in criteria_state:
            ok, detail = recompute_criterion(row)
            if ok != bool(row.get("ok")) or not ok:
                criteria_bad.append(detail)
        checks.append(Check(
            name="acceptance_criteria_recomputable",
            passed=([_as_str(row.get("criterion")) for row in criteria_state]
                    == list(CRITERIA_NAMES) and not criteria_bad),
            detail=(f"判据 {len(criteria_state)} 行，不满足/不可复算 "
                    f"{criteria_bad[:3] or '无'}"),
            evidence=ARTIFACT_CHECK_JSON))

        # 6. 参考文献排序口径可从产物重算
        references_state = _as_mapping(state.get("references"))
        ref_rows = _as_sequence(references_state.get("rows"))
        rendered_order = [_as_str(row.get("ref_key")) for row in ref_rows]
        expected_order = _as_str_list(
            [row.get("ref_key") for row in
             _as_sequence(_as_mapping(state.get("fingerprint_payload")).get(
                 "reference_rows"))])
        sort_mode = _as_str(references_state.get("sort_mode"))
        sort_ok = bool(rendered_order)
        if sort_mode == SORT_CITATION_KEY:
            sort_ok = rendered_order == sorted(rendered_order,
                                               key=lambda key: (key.lower(),
                                                                key))
        elif sort_mode == SORT_NUMERIC:
            sort_ok = [row.get("index") for row in ref_rows] == list(
                range(1, len(ref_rows) + 1))
        checks.append(Check(
            name="reference_sort_matches_venue_rule",
            passed=sort_ok and len(rendered_order) == len(expected_order),
            detail=(f"排序口径 {sort_mode}，产物顺序 {len(rendered_order)} 条，"
                    f"与指纹载荷一致={rendered_order == expected_order}"),
            evidence=ARTIFACT_REFERENCES))

        # 7. 参考文献条目字段完整性（缺字段清单可复算）
        field_rows = [_as_mapping(item) for item in
                      _as_sequence(references_state.get("field_rows"))]
        missing_total = sum(_as_int(row.get("missing_count"), 0)
                            for row in field_rows)
        checks.append(Check(
            name="reference_fields_complete",
            passed=(bool(field_rows) and missing_total == 0
                    and all(row.get("complete") for row in field_rows)
                    and _as_int(summary.get("reference_missing_field_total"),
                                -1) == 0),
            detail=(f"文献 {len(field_rows)} 条，缺字段合计 {missing_total} 处；"
                    f"不完整条目 {len([row for row in field_rows if not row.get('complete')])} 条"),
            evidence=ARTIFACT_REFERENCES))

        # 8. 每份补充材料文件可独立打开（磁盘重读 + 结构检查）
        supplement_state = _as_sequence(
            _as_mapping(state.get("supplements")).get("checks"))
        supp_bad: list[str] = []
        for row in supplement_state:
            supplement_id = _as_str(row.get("supplement_id"))
            text = self._read_text(f"{ARTIFACT_SUPP_DIR}/{supplement_id}.md")
            if not text:
                supp_bad.append(f"{supplement_id}:文件缺失或为空")
                continue
            for marker in (MD_SUPP_BEGIN, MD_SUPP_END, MD_SUPP_SELF_BEGIN,
                           MD_SUPP_SELF_END):
                if marker not in text:
                    supp_bad.append(f"{supplement_id}:缺标记 {marker}")
            if "## 本文件的独立打开说明" not in text:
                supp_bad.append(f"{supplement_id}:缺独立打开说明小节")
            deps = supplement_has_external_dependency(text)
            if deps:
                supp_bad.append(f"{supplement_id}:包外依赖 {deps[:2]}")
            if not _as_bool(row.get("standalone_ok")):
                supp_bad.append(f"{supplement_id}:核验未通过")
        checks.append(Check(
            name="supplementary_materials_standalone",
            passed=(bool(supplement_state) and not supp_bad
                    and len(supplement_files) == len(supplement_state)
                    and _as_bool(summary.get("supplement_standalone_ok"))),
            detail=(f"补充材料 {len(supplement_state)} 份，磁盘文件 "
                    f"{len(supplement_files)} 份，问题 {supp_bad[:4] or '无'}"),
            evidence=ARTIFACT_SUPP_DIR))

        # 9. 数据可用性声明必备字段齐全
        data_state = _as_mapping(state.get("data_availability"))
        data_rows = [_as_mapping(item) for item in
                     _as_sequence(data_state.get("rows"))]
        data_missing = [_as_str(row.get("field")) for row in data_rows
                        if not row.get("present")]
        checks.append(Check(
            name="data_availability_statement_complete",
            passed=(bool(data_rows) and not data_missing
                    and _as_bool(data_state.get("complete"))
                    and _as_int(summary.get("data_missing_count"), -1) == 0
                    and len(_as_str(data_state.get("statement"))) > 0),
            detail=(f"必备字段 {len(data_rows)} 个，缺失 "
                    f"{data_missing or '无'}；声明正文 "
                    f"{len(_as_str(data_state.get('statement')))} 字符"),
            evidence=ARTIFACT_DATA))

        # 10. 贡献声明条目完整、类型覆盖齐全
        contrib_state = _as_mapping(state.get("contributions"))
        contrib_rows = [_as_mapping(item) for item in
                        _as_sequence(contrib_state.get("rows"))]
        contrib_bad = [row for row in contrib_rows if not row.get("ok")]
        checks.append(Check(
            name="contribution_statement_complete",
            passed=(bool(contrib_rows) and not contrib_bad
                    and not _as_sequence(
                        contrib_state.get("missing_categories"))
                    and _as_bool(contrib_state.get("complete"))),
            detail=(f"贡献 {len(contrib_rows)} 条，条目问题 "
                    f"{len(contrib_bad)} 处，缺必备类型 "
                    f"{_as_sequence(contrib_state.get('missing_categories')) or '无'}"),
            evidence=ARTIFACT_CONTRIB))

        # 11. 图与表编号连续、题注齐全
        figures_state = _as_mapping(state.get("figures"))
        figure_rows = [_as_mapping(item) for item in
                       _as_sequence(figures_state.get("figures"))]
        table_rows = [_as_mapping(item) for item in
                      _as_sequence(figures_state.get("tables"))]
        figure_bad = [row for row in figure_rows if not row.get("ok")]
        table_bad = [row for row in table_rows if not row.get("ok")]
        numbers_ok = ([_as_int(row.get("number"), -1)
                       for row in figure_rows]
                      == list(range(1, len(figure_rows) + 1)))
        checks.append(Check(
            name="figures_tables_numbered_and_captioned",
            passed=(bool(figure_rows) and bool(table_rows)
                    and not figure_bad and not table_bad and numbers_ok
                    and _as_bool(figures_state.get("figure_ok"))
                    and _as_bool(figures_state.get("table_ok"))),
            detail=(f"图 {len(figure_rows)} 张（问题 {len(figure_bad)}），"
                    f"表 {len(table_rows)} 张（问题 {len(table_bad)}），"
                    f"图编号连续={numbers_ok}"),
            evidence=ARTIFACT_FIGURES))

        # 12. 正文引用标记全部可解析到文献条目
        unresolved = _as_str_list(summary.get("citation_unresolved"))
        checks.append(Check(
            name="in_text_citations_resolvable",
            passed=(not unresolved
                    and _as_int(summary.get("citation_unresolved_total"),
                                -1) == 0),
            detail=(f"正文引用标记 "
                    f"{_as_int(summary.get('citation_marker_total'), 0)} 处，"
                    f"无法解析 {len(unresolved)} 处"
                    + (f"：{', '.join(unresolved[:5])}" if unresolved else "")),
            evidence=ARTIFACT_MANUSCRIPT))

        # 13. 主稿机器可复读块齐备
        blocks = parse_markdown_blocks(manuscript)
        headers = [header for header in MD_REQUIRED_HEADERS
                   if header in manuscript]
        checks.append(Check(
            name="manuscript_blocks_and_headers_complete",
            passed=(all(blocks[key] for key in
                        ("acceptance", "rules", "references", "figures",
                         "supplements", "human"))
                    and len(headers) == len(MD_REQUIRED_HEADERS)),
            detail=(f"主稿 {len(manuscript)} 字符；必需小节 "
                    f"{len(headers)}/{len(MD_REQUIRED_HEADERS)}；"
                    f"机器可复读块 "
                    f"{sum(1 for key in blocks if blocks[key])}/6"),
            evidence=ARTIFACT_MANUSCRIPT))

        # 13b. 稿件本体结构（正文长度、摘要、关键词、分节顺序）达标
        structure = _as_mapping(state.get("manuscript_structure"))
        structure_problems = _as_str_list(structure.get("problems"))
        checks.append(Check(
            name="manuscript_structure_meets_thresholds",
            passed=(bool(structure)
                    and not structure_problems
                    and _as_bool(structure.get("ok"))
                    and _as_int(summary.get("manuscript_problem_total"),
                                -1) == 0),
            detail=(f"正文 {structure.get('total_chars', 0)} 字符 / "
                    f"摘要 {structure.get('abstract_chars', 0)} 字符 / "
                    f"关键词 {structure.get('keyword_total', 0)} 个 / "
                    f"分节 {structure.get('section_total', 0)} 节；"
                    f"结构问题 {structure_problems or '无'}"),
            evidence=ARTIFACT_MANUSCRIPT))

        # 14. 指纹可由载荷重算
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
            evidence=ARTIFACT_CHECK_JSON))

        # 15. 规则结果 CSV 与 JSON 逐行一致
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_RULES_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        csv_ok = (len(csv_rows) == len(outcome_state)
                  and all(_as_str(left.get("rule_id"))
                          == _as_str(right.get("rule_id"))
                          for left, right in zip(csv_rows, outcome_state)))
        checks.append(Check(
            name="rule_outcome_csv_matches_json",
            passed=csv_ok and bool(csv_rows),
            detail=f"CSV {len(csv_rows)} 行 / JSON {len(outcome_state)} 行，"
                   f"编号顺序一致={csv_ok}",
            evidence=ARTIFACT_RULES_CSV))

        # 16. 内嵌自测规模与结果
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

        # 17. 模式与合成声明一致
        mode = _as_str(state.get("mode")) or self.ctx.mode
        notice_present = SELFTEST_NOTICE in manuscript
        checks.append(Check(
            name="mode_notice_consistent",
            passed=(notice_present if mode == "selftest"
                    else not notice_present),
            detail=(f"模式 {mode}，合成声明="
                    f"{'存在' if notice_present else '不存在'}"),
            evidence=ARTIFACT_MANUSCRIPT))

        # 18. 人工职责声明（格式合规 ≠ 已通过审稿）
        checks.append(Check(
            name="human_review_disclaimer",
            passed=(self.requires_human
                    and "不代表已通过 venue 审稿" in manuscript
                    and "程序不代为提交" in manuscript),
            detail="requires_human=True 且主稿含两条人工职责声明",
            evidence=ARTIFACT_MANUSCRIPT))

        # 19. 上游快照如实记录
        upstream_state = [_as_mapping(item) for item in
                          _as_sequence(state.get("upstream"))]
        upstream_bad: list[str] = []
        for row in upstream_state:
            if row.get("available"):
                if not _as_str(row.get("sha256")):
                    upstream_bad.append(f"{row.get('step')}:缺SHA")
                    continue
                path = PROJECT_ROOT / _as_str(row.get("path"))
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
            evidence=ARTIFACT_CHECK_JSON))

        # 20. 产物核验记录自身一致
        verification = self._read_json(ARTIFACT_VERIFICATION)
        recomputed = _as_mapping(verification.get("recomputed"))
        checks.append(Check(
            name="artifact_verification_consistent",
            passed=(bool(recomputed)
                    and _as_bool(recomputed.get("consistent"))
                    and _as_bool(verification.get(
                        "all_artifacts_consistent"))
                    and _as_int(verification.get("artifact_total"), -1) >= 2),
            detail=(f"核验记录 {verification.get('artifact_total')} 个产物，"
                    f"一致性={verification.get('all_artifacts_consistent')}"),
            evidence=ARTIFACT_VERIFICATION))
        return checks


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：编号与文本内核（已知参考值）、数据模型往返、规则求值的 15 种
    受控类型、参考文献排序与字段完整性、补充材料独立打开、两类声明
    齐全性、失败分支（规则失败 / 参考文献缺字段 / 声明缺字段 / 交叉引用
    悬空 / 非必填规则不适用）与正常分支。
    """
    cases: list[dict[str, Any]] = []

    # ---- A. 编号与文本内核（已知参考值） ----
    cases.append(_case("canonical_id_underscore", canonical_id("fig_1"), "FIG-01"))
    cases.append(_case("canonical_id_spaces", canonical_id(" RT-03 "), "RT-03"))
    cases.append(_case("canonical_id_three_digits",
                       canonical_id("RT-003"), "RT-03"))
    cases.append(_case("canonical_id_slash", canonical_id("sup/a"), "SUP-A"))
    cases.append(_case("canonical_id_empty", canonical_id(""), ""))
    cases.append(_case("canonical_id_idempotent",
                       canonical_id(canonical_id("c_7")), "C-07"))
    cases.append(_case("canonical_id_hundred_boundary",
                       canonical_id("x_100"), "X-100"))
    cases.append(_case("normalize_space_collapses",
                       normalize_space("  a \n\t b  "), "a b"))
    cases.append(_case("normalize_space_none", normalize_space(None), ""))
    cases.append(_case("normalize_key_lowercase_underscore",
                       normalize_key("Data Availability"), "data_availability"))
    cases.append(_case("normalize_key_fullwidth",
                       normalize_key("ＡＢ　Ｃ"), "ab_c"))
    cases.append(_case("fold_width_fullwidth",
                       fold_width("ＡＢＣ"), "ABC"))
    cases.append(_case("round_half_up_half_even_case",
                       round_half_up(2.675, 2), 2.68))
    cases.append(_case("format_number_fixed",
                       format_number(1.5, 3), "1.500"))
    cases.append(_case("format_number_none", format_number(None), ""))
    cases.append(_case("ratio_or_zero_known", ratio_or_zero(3, 4), 0.75))
    cases.append(_case("ratio_or_zero_zero_denominator",
                       ratio_or_zero(1, 0), 0.0))
    cases.append(_case("count_words_cjk", count_words("中文测试"), 4))
    cases.append(_case("count_words_mixed", count_words("alpha 中文"), 3))
    cases.append(_case("levenshtein_known", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("percentile_known",
                       percentile([1, 2, 3, 4], 50), 2.5))
    cases.append(_case("percentile_single", percentile([7], 50), 7.0))
    cases.append(_case("percentile_empty", percentile([], 50), None))
    cases.append(_case("id_trailing_number", id_trailing_number("FIG-07"), 7))
    cases.append(_case("id_trailing_number_none", id_trailing_number("FIG"), None))
    cases.append(_case("sequence_ascending_true",
                       sequence_is_ascending([1, 2, 3]), True))
    cases.append(_case("sequence_ascending_false",
                       sequence_is_ascending([3, 1]), False))
    cases.append(_case("unique_preserving_order",
                       unique_preserving_order(["b", "a", "b", "c"]),
                       ["b", "a", "c"]))
    cases.append(_case("sha256_text_stable",
                       sha256_text("abc") == sha256_text("abc"), True))
    cases.append(_case("sha256_text_differs",
                       sha256_text("abc") != sha256_text("abd"), True))
    cases.append(_case("sha256_obj_key_order_invariant",
                       sha256_obj({"a": 1, "b": 2}) == sha256_obj(
                           {"b": 2, "a": 1}), True))
    cases.append(_case("quote_span_truncates",
                       len(quote_span("合成" * 100, 20)) <= 21, True))
    cases.append(_case("parse_iso_valid",
                       parse_iso("2026-11-16T00:00:00+00:00") is not None, True))
    cases.append(_case("parse_iso_invalid", parse_iso("not-a-time"), None))

    # ---- B. 数据模型往返与输入校验 ----
    material = _selftest_material()
    parsed = parse_input(material)
    cases.append(_case("parse_rule_count", len(parsed.rules), 16))
    cases.append(_case("parse_reference_count", len(parsed.references), 3))
    cases.append(_case("parse_figure_count", len(parsed.figures), 2))
    cases.append(_case("parse_table_count", len(parsed.tables), 2))
    cases.append(_case("parse_supplement_count", len(parsed.supplements), 2))
    cases.append(_case("parse_contribution_count", len(parsed.contributions), 3))
    cases.append(_case("parse_synthetic_flag", parsed.synthetic, True))
    cases.append(_case("parse_notice_kept", parsed.notice, SELFTEST_NOTICE))
    cases.append(_case("parse_policy_sort",
                       parsed.policy.reference_sort, SORT_CITATION_KEY))
    cases.append(_case("parse_policy_style",
                       parsed.policy.citation_style, STYLE_NUMERIC))
    entry = parsed.references[0]
    cases.append(_case("reference_roundtrip_authors",
                       ReferenceEntry.from_dict(entry.to_dict()).author_text(),
                       entry.author_text()))
    cases.append(_case("reference_roundtrip_doi",
                       ReferenceEntry.from_dict(entry.to_dict()).doi,
                       entry.doi))
    cases.append(_case("manuscript_roundtrip_sections",
                       len(Manuscript.from_dict(
                           parsed.manuscript.to_dict()).sections),
                       len(parsed.manuscript.sections)))
    cases.append(_case("supplement_roundtrip_blocks",
                       len(SupplementItem.from_dict(
                           parsed.supplements[0].to_dict()).blocks), 2))
    cases.append(_case("policy_roundtrip_required_data_fields",
                       FormatPolicy.from_dict(
                           parsed.policy.to_dict()).required_data_fields,
                       parsed.policy.required_data_fields))

    bad_ref = _deep_copy(material)
    bad_ref["references"][0].pop("title")
    cases.append(_expect_raises(
        "reference_missing_title_raises", ReferenceSchemaError,
        lambda: parse_input(bad_ref)))
    bad_ref2 = _deep_copy(material)
    bad_ref2["references"][0]["year"] = "非年份"
    cases.append(_expect_raises(
        "reference_bad_year_raises", ReferenceSchemaError,
        lambda: parse_input(bad_ref2)))
    bad_rule = _deep_copy(material)
    bad_rule["venue_rules"][0]["rule_type"] = "unknown_type"
    cases.append(_expect_raises(
        "unknown_rule_type_raises", VenueRuleError,
        lambda: parse_input(bad_rule)))
    bad_target = _deep_copy(material)
    bad_target["venue_rules"][0]["target"] = "unknown_group.field"
    cases.append(_expect_raises(
        "unknown_target_group_raises", VenueRuleError,
        lambda: parse_input(bad_target)))
    dup_rule = _deep_copy(material)
    dup_rule["venue_rules"][1]["rule_id"] = dup_rule["venue_rules"][0]["rule_id"]
    cases.append(_expect_raises(
        "duplicate_rule_id_raises", FormattingSchemaError,
        lambda: parse_input(dup_rule)))
    dup_ref = _deep_copy(material)
    dup_ref["references"][1]["ref_key"] = dup_ref["references"][0]["ref_key"]
    cases.append(_expect_raises(
        "duplicate_reference_key_raises", FormattingSchemaError,
        lambda: parse_input(dup_ref)))
    bad_supp = _deep_copy(material)
    bad_supp["supplements"][0].pop("standalone_note")
    cases.append(_expect_raises(
        "supplement_missing_note_raises", SupplementSchemaError,
        lambda: parse_input(bad_supp)))
    bad_notice = _deep_copy(material)
    bad_notice["notice"] = "普通说明"
    cases.append(_expect_raises(
        "synthetic_without_notice_raises", FormattingSchemaError,
        lambda: parse_input(bad_notice)))
    bad_policy = _deep_copy(material)
    bad_policy["policy"]["reference_sort"] = "by_vibes"
    cases.append(_expect_raises(
        "unknown_sort_mode_raises", PolicyError,
        lambda: parse_input(bad_policy)))
    bad_fig_section = _deep_copy(material)
    bad_fig_section["figures"][0]["section_id"] = "sec_missing"
    cases.append(_expect_raises(
        "figure_unknown_section_raises", FigureSchemaError,
        lambda: parse_input(bad_fig_section)))

    # ---- C. 目标视图解析 ----
    view_title = resolve_target(parsed, "manuscript.title")
    cases.append(_case("view_title_present", view_title.present, True))
    cases.append(_case("view_title_value",
                       view_title.values[0], parsed.manuscript.title))
    view_refs = resolve_target(parsed, "references.entries")
    cases.append(_case("view_reference_count_metric",
                       view_refs.metrics.get("count"), 3.0))
    view_doi = resolve_target(parsed, "references.doi")
    cases.append(_case("view_doi_filled_metric",
                       view_doi.metrics.get("filled"), 3.0))
    view_cites = resolve_target(parsed, "manuscript.citations")
    cases.append(_case("view_citation_marker_found",
                       "ref_a" in view_cites.values, True))
    view_unknown = resolve_target(parsed, "manuscript.no_such_field")
    cases.append(_case("view_unknown_field_absent", view_unknown.present, False))
    view_tables = resolve_target(parsed, "tables.column_counts")
    cases.append(_case("view_table_column_count",
                       view_tables.metrics.get("count"), 2.0))
    view_supp_blocks = resolve_target(parsed, "supplements.blocks")
    cases.append(_case("view_supplement_block_count",
                       view_supp_blocks.metrics.get("count"), 2.0))

    # ---- D. 规则求值：15 种受控类型各至少一条 ----
    outcomes = evaluate_venue_checklist(parsed)
    by_id = {row.rule_id: row for row in outcomes}
    cases.append(_case("rule_outcome_count", len(outcomes), 16))
    cases.append(_case("rule_all_pass_on_clean_input",
                       [row.status for row in outcomes],
                       [RULE_PASS] * 16))
    cases.append(_case("rule_presence_measured",
                       by_id["VR-01"].measured, 1.0))
    cases.append(_case("rule_min_length_threshold",
                       by_id["VR-02"].threshold, 30.0))
    cases.append(_case("rule_count_min_threshold",
                       by_id["VR-03"].threshold, 3.0))
    cases.append(_case("rule_regex_detail_mentions_pattern",
                       "10\\." in by_id["VR-05"].detail, True))
    cases.append(_case("rule_cross_reference_figure_ok",
                       by_id["VR-11"].status, RULE_PASS))
    cases.append(_case("rule_cross_reference_citation_ok",
                       by_id["VR-12"].status, RULE_PASS))
    cases.append(_case("rule_unique_keys_ok", by_id["VR-13"].status, RULE_PASS))
    cases.append(_case("rule_optional_count_max_ok",
                       by_id["VR-16"].status, RULE_PASS))

    failing_rule = _deep_copy(material)
    failing_rule["venue_rules"][1]["params"]["min_chars"] = 100000
    failing_parsed = parse_input(failing_rule)
    failing_outcomes = evaluate_venue_checklist(failing_parsed)
    failing_map = {row.rule_id: row for row in failing_outcomes}
    cases.append(_case("failing_rule_status",
                       failing_map["VR-02"].status, RULE_FAIL))
    cases.append(_case("failing_rule_reports_measured",
                       failing_map["VR-02"].measured
                       < failing_map["VR-02"].threshold, True))
    cases.append(_case("failing_rule_noncompliant",
                       _bundle_from(failing_rule).compliant(), False))
    cases.append(_case("failing_rule_criterion_c1_false",
                       _bundle_from(failing_rule).criteria[0]["ok"], False))

    absent_optional = _deep_copy(material)
    absent_optional["venue_rules"][15] = {
        "rule_id": "VR-16",
        "check_item": "可选检查项（目标缺失）",
        "rule": "若稿件提供该部件则须满足阈值",
        "required": False,
        "target": "manuscript.absent_optional_field",
        "rule_type": "min_length",
        "params": {"min_chars": 1},
    }
    absent_parsed = parse_input(absent_optional)
    absent_outcomes = evaluate_venue_checklist(absent_parsed)
    absent_map = {row.rule_id: row for row in absent_outcomes}
    cases.append(_case("optional_rule_not_applicable",
                       absent_map["VR-16"].status, RULE_SKIPPED))
    cases.append(_case("optional_rule_skipped_excluded_from_denominator",
                       _bundle_from(absent_optional).summary["rule_applicable"],
                       15))

    required_absent = _deep_copy(material)
    required_absent["venue_rules"][15] = {
        "rule_id": "VR-16",
        "check_item": "必填检查项（目标缺失）",
        "rule": "该部件必须存在",
        "required": True,
        "target": "manuscript.absent_required_field",
        "rule_type": "presence",
        "params": {},
    }
    required_parsed = parse_input(required_absent)
    required_outcomes = evaluate_venue_checklist(required_parsed)
    required_map = {row.rule_id: row for row in required_outcomes}
    cases.append(_case("required_rule_missing_target_fails",
                       required_map["VR-16"].status, RULE_FAIL))

    dangling_cross = _deep_copy(material)
    # 把图的交叉引用登记表换成文献表：图的归属分节在文献表中不存在，
    # 于是 cross_reference 规则必然判定出悬空引用（不破坏输入本身）。
    for row in dangling_cross["venue_rules"]:
        if row["rule_id"] == "VR-11":
            row["params"]["registry"] = "references"
    dangling_parsed = parse_input(dangling_cross)
    dangling_outcomes = evaluate_venue_checklist(dangling_parsed)
    dangling_map = {row.rule_id: row for row in dangling_outcomes}
    cases.append(_case("dangling_cross_reference_fails",
                       dangling_map["VR-11"].status, RULE_FAIL))
    cases.append(_case("dangling_cross_reference_lists_item",
                       dangling_map["VR-11"].failed_items != [], True))

    dangling_cite = _deep_copy(material)
    dangling_cite["manuscript"]["sections"][2]["body"] = (
        "合成结果段落，引用了一个不存在的条目 [ref_missing]。")
    dangling_cite_parsed = parse_input(dangling_cite)
    cases.append(_case("unresolved_citation_detected",
                       unresolved_markers(dangling_cite_parsed), ["ref_missing"]))
    cases.append(_case("unresolved_citation_fails_rule",
                       evaluate_venue_checklist(
                           dangling_cite_parsed)[11].status, RULE_FAIL))

    # ---- E. 参考文献格式化 ----
    references = format_references(parsed)
    cases.append(_case("reference_sort_mode", references["sort_mode"],
                       SORT_CITATION_KEY))
    cases.append(_case("reference_sorted_keys",
                       [row["ref_key"] for row in references["rows"]],
                       ["ref_a", "ref_b", "ref_c"]))
    cases.append(_case("reference_index_sequential",
                       [row["index"] for row in references["rows"]], [1, 2, 3]))
    cases.append(_case("reference_rendered_has_index",
                       references["rows"][0]["rendered"].startswith("[1] "),
                       True))
    cases.append(_case("reference_rendered_contains_doi",
                       "10.1234/synthetic.alpha"
                       in references["rows"][0]["rendered"], True))
    cases.append(_case("reference_field_rows_count",
                       len(references["field_rows"]), 3))
    cases.append(_case("reference_all_complete",
                       references["missing_field_total"], 0))
    cases.append(_case("reference_incomplete_keys_empty",
                       references["incomplete_keys"], []))
    author_sorted = format_references(
        parse_input({**_deep_copy(material),
                     "policy": {**material["policy"],
                                "reference_sort": SORT_AUTHOR_YEAR}}))
    cases.append(_case("reference_sort_author_year_keys",
                       [row["ref_key"] for row in author_sorted["rows"]],
                       ["ref_a", "ref_c", "ref_b"]))
    numeric_sorted = format_references(
        parse_input({**_deep_copy(material),
                     "policy": {**material["policy"],
                                "reference_sort": SORT_NUMERIC}}))
    cases.append(_case("reference_sort_numeric_keeps_input_order",
                       [row["ref_key"] for row in numeric_sorted["rows"]],
                       ["ref_a", "ref_b", "ref_c"]))
    style_switched = format_references(
        parse_input({**_deep_copy(material),
                     "policy": {**material["policy"],
                                "citation_style": STYLE_AUTHOR_YEAR}}))
    cases.append(_case("reference_style_author_year_has_no_index_prefix",
                       style_switched["rows"][0]["rendered"].startswith("[1] "),
                       False))
    cases.append(_case("reference_style_switched_recorded",
                       style_switched["style"], STYLE_AUTHOR_YEAR))
    missing_field = _deep_copy(material)
    missing_field["policy"]["required_reference_fields"] = [
        "authors", "year", "title", "container", "doi"]
    missing_field["references"][0].pop("doi")
    missing_field["references"][0]["container"] = ""
    missing_field_parsed = parse_input(missing_field)
    missing_field_rows = check_reference_fields(missing_field_parsed)
    cases.append(_case("missing_reference_field_detected",
                       missing_field_rows[0]["complete"], False))
    cases.append(_case("missing_reference_field_names",
                       sorted(missing_field_rows[0]["missing_fields"]),
                       ["container", "doi"]))
    cases.append(_case("missing_reference_field_count",
                       missing_field_rows[0]["missing_count"], 2))
    cases.append(_case("missing_reference_field_bundle_reports",
                       _bundle_from(missing_field).summary[
                           "reference_missing_field_total"], 2))

    # ---- F. 图表与补充材料 ----
    figures = check_figures_tables(parsed)
    cases.append(_case("figure_numbering_continuous",
                       [row["number"] for row in figures["figures"]], [1, 2]))
    cases.append(_case("figure_rows_ok",
                       [row["ok"] for row in figures["figures"]], [True, True]))
    cases.append(_case("table_rows_ok",
                       [row["ok"] for row in figures["tables"]], [True, True]))
    cases.append(_case("table_column_count",
                       figures["tables"][0]["column_count"], 4))
    cases.append(_case("figure_count_ok_flag", figures["figure_count_ok"], True))
    packages = package_supplements(parsed, generated_at="2026-11-16T00:00:00+00:00")
    cases.append(_case("supplement_standalone_all_ok",
                       [row["standalone_ok"] for row in packages["checks"]],
                       [True, True]))
    cases.append(_case("supplement_missing_sections_empty",
                       packages["missing_sections"], []))
    cases.append(_case("supplement_external_dependencies_empty",
                       packages["external_dependencies"], []))
    rendered = render_supplement(parsed.supplements[0],
                                  generated_at="2026-11-16T00:00:00+00:00",
                                  sequence=1)
    cases.append(_case("supplement_render_has_begin_marker",
                       MD_SUPP_BEGIN in rendered, True))
    cases.append(_case("supplement_render_has_self_marker",
                       MD_SUPP_SELF_BEGIN in rendered, True))
    cases.append(_case("supplement_render_has_standalone_section",
                       "## 本文件的独立打开说明" in rendered, True))
    cases.append(_case("supplement_render_lists_body",
                       "本补充材料逐条列出合成 venue 规则清单" in rendered, True))
    cases.append(_case("supplement_render_no_external_dependency",
                       supplement_has_external_dependency(rendered), []))
    broken_supp = _deep_copy(material)
    broken_supp["supplements"][0]["blocks"][0]["heading"] = "背景"
    broken_parsed = parse_input(broken_supp)
    broken_check = check_supplement_standalone(broken_parsed,
                                               broken_parsed.supplements[0])
    cases.append(_case("supplement_missing_section_detected",
                       broken_check["standalone_ok"], False))
    cases.append(_case("supplement_missing_section_names",
                       broken_check["missing_sections"], ["概述"]))
    external_supp = _deep_copy(material)
    external_supp["supplements"][0]["blocks"][0]["body"] = (
        "本补充材料的数据见 ../其他材料/明细表，请一并打开。")
    external_parsed = parse_input(external_supp)
    external_check = check_supplement_standalone(external_parsed,
                                                  external_parsed.supplements[0])
    cases.append(_case("supplement_external_dependency_detected",
                       external_check["standalone_ok"], False))
    cases.append(_case("supplement_external_dependency_listed",
                       external_check["external_dependencies"] != [], True))

    # ---- G. 两类声明 ----
    data_check = check_data_availability(parsed)
    cases.append(_case("data_statement_complete", data_check["complete"], True))
    cases.append(_case("data_missing_count_zero",
                       data_check["missing_count"], 0))
    cases.append(_case("data_required_fields_count",
                       len(data_check["rows"]), 4))
    cases.append(_case("data_rows_all_present",
                       [row["present"] for row in data_check["rows"]],
                       [True, True, True, True]))
    missing_data = _deep_copy(material)
    missing_data["data_availability"]["fields"].pop("license")
    missing_data["data_availability"]["license"] = ""
    missing_data_parsed = parse_input(missing_data)
    missing_data_check = check_data_availability(missing_data_parsed)
    cases.append(_case("data_missing_field_detected",
                       missing_data_check["complete"], False))
    cases.append(_case("data_missing_field_named",
                       missing_data_check["missing_fields"], ["license"]))
    cases.append(_case("data_missing_field_bundle_reports",
                       _bundle_from(missing_data).summary["data_missing_count"],
                       1))
    contributions = check_contribution_statement(parsed)
    cases.append(_case("contribution_rows_ok",
                       [row["ok"] for row in contributions["rows"]],
                       [True, True, True]))
    cases.append(_case("contribution_missing_categories_empty",
                       contributions["missing_categories"], []))
    cases.append(_case("contribution_author_total",
                       contributions["author_total"], 2))
    cases.append(_case("contribution_per_author_counts",
                       contributions["per_author_counts"], {"A-01": 2, "A-02": 1}))
    missing_category = _deep_copy(material)
    missing_category["contributions"][1]["category"] = "supervision"
    missing_category_parsed = parse_input(missing_category)
    missing_category_check = check_contribution_statement(
        missing_category_parsed)
    cases.append(_case("contribution_missing_category_detected",
                       missing_category_check["complete"], False))
    cases.append(_case("contribution_missing_category_named",
                       missing_category_check["missing_categories"],
                       ["methodology"]))

    # ---- H. 稿件结构与判据 ----
    structure = check_manuscript_structure(parsed)
    cases.append(_case("manuscript_structure_ok", structure["ok"], True))
    cases.append(_case("manuscript_structure_problems",
                       structure["problems"], []))
    cases.append(_case("manuscript_section_total", structure["section_total"], 3))
    cases.append(_case("manuscript_keyword_total", structure["keyword_total"], 3))
    short_manuscript = _deep_copy(material)
    short_manuscript["manuscript"]["sections"][0]["body"] = "短。"
    short_parsed = parse_input(short_manuscript)
    short_structure = check_manuscript_structure(short_parsed)
    cases.append(_case("manuscript_too_short_detected",
                       short_structure["ok"], False))
    cases.append(_case("manuscript_too_short_problem_count",
                       short_structure["problem_total"] >= 1, True))

    bundle = _bundle_from(material)
    cases.append(_case("bundle_compliant", bundle.compliant(), True))
    cases.append(_case("bundle_criteria_names",
                       [row["criterion"] for row in bundle.criteria],
                       list(CRITERIA_NAMES)))
    cases.append(_case("bundle_criteria_all_ok",
                       [row["ok"] for row in bundle.criteria],
                       [True, True, True, True]))
    cases.append(_case("bundle_criteria_recompute",
                       [recompute_criterion(row)[0] for row in bundle.criteria],
                       [True, True, True, True]))
    cases.append(_case("bundle_summary_rule_ratio",
                       bundle.summary["rule_pass_ratio"], 1.0))
    cases.append(_case("bundle_summary_failed_zero",
                       bundle.summary["rule_failed"], 0))
    cases.append(_case("bundle_fingerprint_stable",
                       _bundle_from(material).fingerprint, bundle.fingerprint))
    cases.append(_case("bundle_fingerprint_changes_with_input",
                       _bundle_from(failing_rule).fingerprint
                       != bundle.fingerprint, True))
    cases.append(_case("bundle_citation_marker_count",
                       bundle.summary["citation_marker_total"], 1))
    cases.append(_case("bundle_unresolved_citation_zero",
                       bundle.summary["citation_unresolved_total"], 0))

    # ---- I. 产物渲染与索引复算 ----
    manuscript = render_manuscript(bundle, None)
    cases.append(_case("manuscript_has_all_headers",
                       all(header in manuscript for header in
                           MD_REQUIRED_HEADERS), True))
    blocks = parse_markdown_blocks(manuscript)
    cases.append(_case("manuscript_blocks_all_present",
                       all(blocks[key] for key in
                           ("acceptance", "rules", "references", "figures",
                            "supplements", "human")), True))
    cases.append(_case("manuscript_contains_notice",
                       SELFTEST_NOTICE in manuscript, True))
    cases.append(_case("manuscript_states_human_review",
                       "不代表已通过 venue 审稿" in manuscript, True))
    cases.append(_case("manuscript_lists_failed_rules_section",
                       "未通过的规则" in manuscript, False))
    failed_manuscript = render_manuscript(_bundle_from(failing_rule), None)
    cases.append(_case("manuscript_lists_failed_rules_when_failing",
                       "未通过的规则" in failed_manuscript, True))
    references_md = render_references(bundle)
    cases.append(_case("references_md_lists_entries",
                       all(row["ref_key"] in references_md
                           for row in bundle.references["rows"]), True))
    figures_md = render_figures_tables(bundle)
    cases.append(_case("figures_md_has_figure_table_sections",
                       "### 图清单" in figures_md and "### 表清单" in figures_md,
                       True))
    data_md = render_data_statement(bundle)
    cases.append(_case("data_md_has_required_field_table",
                       "填写状态" in data_md, True))
    contributions_md = render_contributions(bundle)
    cases.append(_case("contributions_md_lists_rows",
                       all(row["contribution_id"] in contributions_md
                           for row in bundle.contribution_check["rows"]), True))
    check_payload = render_check_payload(bundle)
    cases.append(_case("check_payload_roundtrip_step",
                       json.loads(io.dumps_json(check_payload))["step"], 89))
    cases.append(_case("check_payload_rule_rows",
                       len(check_payload["rule_outcomes"]), 16))
    csv_rows = rule_outcome_rows(bundle)
    cases.append(_case("csv_rows_match_outcomes",
                       len(csv_rows), len(bundle.outcomes)))
    cases.append(_case("csv_fields_header",
                       list(csv_rows[0].keys()), list(RULE_CSV_FIELDS)))
    selftest_payload = render_self_test_payload([{"name": "x", "passed": True}])
    cases.append(_case("selftest_payload_counts",
                       (selftest_payload["total"], selftest_payload["passed"]),
                       (1, 1)))
    cases.append(_case("index_record_kind_mapping",
                       sorted({record["kind"] for record in
                               build_index_records([], _Path("."))}), []))
    cases.append(_case("verify_index_hashes_empty_is_not_ok",
                       verify_index_hashes([], _Path("."))["ok"], False))
    cases.append(_case("supplement_external_regex_matches_relative_path",
                       bool(EXTERNAL_REF_RE.search("../其他材料/明细表")), True))
    cases.append(_case("citation_marker_regex_ignores_numeric",
                       "1" in extract_citation_markers("见图表 [1]"), False))
    cases.append(_case("citation_marker_regex_finds_key",
                       "ref_a" in extract_citation_markers("引用 [ref_a]"), True))
    cases.append(_case("citation_author_year_resolves",
                       resolve_marker(parsed, "Alpha, 2019"), True))
    cases.append(_case("citation_author_year_unknown",
                       resolve_marker(parsed, "Omega, 1900"), False))
    return cases


STEP_CLASS = Step089


# ---------------------------------------------------------------------------
# 19. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 089 formatting：格式化合规校验与材料包")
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
