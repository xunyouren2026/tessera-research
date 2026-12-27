# -*- coding: utf-8 -*-
"""步骤 094/100 · supplementary_experiments：补做审稿人要求的额外实验/分析。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=94 记录，本模块不另写一套）：
    职责  : 补做审稿人要求的额外实验/分析
    输入  : 093 承诺清单
    输出  : 补充实验结果
    产物  : outputs/094_supplementary/（目录型产物：一致性核对报告、实验汇总
            JSON、承诺闭环表 CSV、逐实验执行记录、_index.json）
    验收  : 补充实验同协议（056）；环境与主实验一致或声明差异；失败同样报告
    关联  : researchkit execution.runner（E1）/ researchkit analysis.*（F 系）

本模块把「补做实验」转成三件**可复算**的事，全部由录入材料与上游产物推出，
不代跑实验、不代写结论：

    1. **承诺闭环**（``build_closure``）：093 承诺清单中的每一条承诺都必须
       找到对应的补充实验执行记录；执行成功的、失败的、未完成的**同样登记**
       （状态分别记为 ``closed_success`` / ``closed_with_failure`` /
       ``closed_with_incomplete``）；一条执行记录都没有的承诺判为
       ``open_no_execution`` 并列为阻断问题，**不允许静默丢弃**。
    2. **协议一致性核对**（``diff_protocol_params`` / ``check_protocol``）：
       每条执行记录的协议引用必须与主实验一致；协议参数逐键比对（缺键 /
       多键 / 取值不同都会成为差异项），存在差异时**必须显式声明**且声明
       条目要覆盖全部实际差异项，否则判「协议不一致未声明」。
    3. **环境一致性核对**（``diff_environment`` / ``check_environment``）：
       补充实验环境与主实验环境逐组件比对；不一致时同样必须显式声明并逐项
       列出差异组件，否则判「环境不一致未声明」。
    4. **失败同样报告**（``compute_summary`` / ``aggregate_metrics``）：
       失败与未完成的执行记录与成功记录**同等入账**——同样的字段、同样的
       逐实验文件、同样进入汇总统计（失败执行的数据点也计入总体统计口径），
       并单独给出失败率与失败原因清单，绝不因失败而过滤。
    5. **结果指标可复算**（``metric_statistics`` / ``welch_t_test``）：
       每个指标由原始数据点复算 n / 均值 / 样本标准差 / 均值标准误，并与主
       实验同指标比较出差值、Welch t 检验双侧 p 值与效应量；报告中的每个
       数字都能由产物中的数据点重新算出。

产物是**目录型**：``outputs/094_supplementary/`` 内含一致性核对报告、
实验汇总 JSON、承诺闭环表 CSV、逐实验执行记录 JSON，以及列出每个文件
SHA-256 的 ``_index.json``（可由磁盘字节独立复算）。

程序不做、也绝不伪装做的事：
    * 不代替研究者跑实验、不生成任何实验读数：所有数值来自录入的执行记录；
    * 不把「补做实验」说成「审稿意见已被接受」：承诺闭环只反映可复算状态；
    * 不隐藏失败：失败与未完成的实验和成功实验同样进汇总、同样出逐实验文件；
    * 不伪造上游：093 / 056 产物缺失时如实记为不可用，绝不据此推断内容；
    * 不在正文写死任何方向名、文献题名、p 值、样本量或研究结论；
    * 不把合成自检材料当研究证据：自检产物携带 SYNTHETIC 血缘标记。

模块自包含：除 research_agent 框架外仅依赖标准库，可独立单跑：

    python 094_supplementary_experiments/s094_supplementary_experiments.py --self-test
    python 094_supplementary_experiments/s094_supplementary_experiments.py --selftest
    python -m research_agent run 094 --selftest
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

# 本实现文件位于步骤自己的文件夹内（094_supplementary_experiments/），不是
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

STEP_NUM = 94
SLUG = "supplementary_experiments"

# 主产物名严格取自规格（目录型产物：outputs/094_supplementary/）。
ARTIFACT_DIR = spec_of(STEP_NUM).artifact_rel            # 094_supplementary
ARTIFACT_REPORT = f"{ARTIFACT_DIR}/protocol_environment_check.md"
ARTIFACT_SUMMARY = f"{ARTIFACT_DIR}/experiment_summary.json"
ARTIFACT_CLOSURE_CSV = f"{ARTIFACT_DIR}/commitment_closure.csv"
ARTIFACT_EXEC_DIR = f"{ARTIFACT_DIR}/executions"
ARTIFACT_INDEX = f"{ARTIFACT_DIR}/_index.json"
ARTIFACT_SELFTEST = "094_self_test.json"
ARTIFACT_VERIFICATION = "094_verification.json"
ARTIFACT_LEDGER = "094_ledger.jsonl"

INPUT_NAME = "094_input"

# 上游（可选）：093 承诺清单出处、056 主实验协议出处。
UPSTREAM_COMMITMENT = 93
UPSTREAM_PROTOCOL = 56

# 参考协议步骤号（验收口径「补充实验同协议（056）」中的协议步骤）。
REFERENCE_PROTOCOL_STEP = 56

# ---- 执行状态（互斥且穷尽；失败与未完成同样入账） ----
STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
STATUS_INCOMPLETE = "incomplete"

EXECUTION_STATUS_ORDER: tuple[str, ...] = (
    STATUS_SUCCESS,
    STATUS_FAILED,
    STATUS_INCOMPLETE,
)

EXECUTION_STATUS_LABELS: dict[str, str] = {
    STATUS_SUCCESS: "执行成功",
    STATUS_FAILED: "执行失败",
    STATUS_INCOMPLETE: "未完成",
}

EXECUTION_STATUS_ALIASES: dict[str, str] = {
    "success": STATUS_SUCCESS,
    "succeeded": STATUS_SUCCESS,
    "ok": STATUS_SUCCESS,
    "passed": STATUS_SUCCESS,
    "done": STATUS_SUCCESS,
    "completed": STATUS_SUCCESS,
    "完成": STATUS_SUCCESS,
    "成功": STATUS_SUCCESS,
    "failed": STATUS_FAILED,
    "failure": STATUS_FAILED,
    "error": STATUS_FAILED,
    "crashed": STATUS_FAILED,
    "失败": STATUS_FAILED,
    "incomplete": STATUS_INCOMPLETE,
    "partial": STATUS_INCOMPLETE,
    "unfinished": STATUS_INCOMPLETE,
    "aborted": STATUS_INCOMPLETE,
    "未完成": STATUS_INCOMPLETE,
    "部分完成": STATUS_INCOMPLETE,
}

# ---- 承诺闭环状态 ----
CLOSURE_SUCCESS = "closed_success"
CLOSURE_WITH_FAILURE = "closed_with_failure"
CLOSURE_WITH_INCOMPLETE = "closed_with_incomplete"
CLOSURE_OPEN = "open_no_execution"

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

# ---- 问题代码（机器可读；渲染、汇总、验收都按代码核对） ----
CODE_NO_EXECUTION = "COMMITMENT_WITHOUT_EXECUTION"
CODE_PROTOCOL_REF_MISMATCH = "PROTOCOL_REFERENCE_MISMATCH"
CODE_PROTOCOL_PARAM_DIFF = "PROTOCOL_PARAMETER_DIFFERENCE"
CODE_PROTOCOL_DIFF_UNDECLARED = "PROTOCOL_DIFFERENCE_UNDECLARED"
CODE_PROTOCOL_DECL_INCOMPLETE = "PROTOCOL_DECLARATION_INCOMPLETE"
CODE_ENV_DIFF = "ENVIRONMENT_COMPONENT_DIFFERENCE"
CODE_ENV_DIFF_UNDECLARED = "ENVIRONMENT_DIFFERENCE_UNDECLARED"
CODE_ENV_DECL_INCOMPLETE = "ENVIRONMENT_DECLARATION_INCOMPLETE"
CODE_FAILURE_REASON_MISSING = "FAILURE_REASON_MISSING"
CODE_INCOMPLETE_REASON_MISSING = "INCOMPLETE_REASON_MISSING"
CODE_METRIC_SAMPLE_TOO_SMALL = "METRIC_SAMPLE_TOO_SMALL"
CODE_EXECUTION_WITHOUT_COMMITMENT = "EXECUTION_WITHOUT_COMMITMENT"
CODE_UNKNOWN_COMMITMENT_REF = "EXECUTION_REFERENCES_UNKNOWN_COMMITMENT"

# 阻断级问题：不解决即视为补充实验未按验收口径完成。
SEVERITY_BLOCKING = "blocking"
SEVERITY_WARNING = "warning"
SEVERITY_ORDER: dict[str, int] = {SEVERITY_BLOCKING: 0, SEVERITY_WARNING: 1}

_BLOCKING_CODES: frozenset[str] = frozenset({
    CODE_NO_EXECUTION,
    CODE_PROTOCOL_REF_MISMATCH,
    CODE_PROTOCOL_DIFF_UNDECLARED,
    CODE_PROTOCOL_DECL_INCOMPLETE,
    CODE_ENV_DIFF_UNDECLARED,
    CODE_ENV_DECL_INCOMPLETE,
    CODE_UNKNOWN_COMMITMENT_REF,
})

# 「执行记录未关联任何承诺」是提醒而非阻断：补充实验可以多于承诺，
# 但必须被登记出来，不能悄悄消失。
_WARNING_CODES: frozenset[str] = frozenset({
    CODE_EXECUTION_WITHOUT_COMMITMENT,
    CODE_FAILURE_REASON_MISSING,
    CODE_INCOMPLETE_REASON_MISSING,
    CODE_METRIC_SAMPLE_TOO_SMALL,
})

# ---- 方法学阈值（可被 ctx.config_value 覆盖） ----
MIN_DATA_POINTS_FOR_SD = 2          # 少于该点数不给样本标准差
SIGNIFICANCE_LEVEL = 0.05           # 显著性水平（仅用于给出参考判定，不下结论）
CONFIDENCE_LEVEL = 0.95             # 区间估计的覆盖率

THRESHOLD_KEYS: tuple[str, ...] = (
    "min_data_points_for_sd",
    "significance_level",
    "confidence_level",
)

CONFIG_KEYS: dict[str, str] = {
    "min_data_points_for_sd": "supplementary_min_data_points_for_sd",
    "significance_level": "supplementary_significance_level",
    "confidence_level": "supplementary_confidence_level",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "min_data_points_for_sd": MIN_DATA_POINTS_FOR_SD,
    "significance_level": SIGNIFICANCE_LEVEL,
    "confidence_level": CONFIDENCE_LEVEL,
}

# 执行台账哈希链参与字段
LEDGER_FIELDS: tuple[str, ...] = (
    "seq",
    "execution_id",
    "status",
    "protocol_ref",
    "protocol_fingerprint",
    "environment_fingerprint",
    "record_sha256",
    "prev_hash",
    "entry_hash",
)

# 承诺闭环 CSV 表头
CLOSURE_CSV_FIELDS: tuple[str, ...] = (
    "commitment_id",
    "comment_id",
    "requested_experiment",
    "protocol_ref",
    "priority",
    "linked_execution_ids",
    "execution_total",
    "success_total",
    "failed_total",
    "incomplete_total",
    "closure_state",
    "closure_label",
    "issue_codes",
    "statement_chars",
)

# 执行台账 JSONL 每行字段
LEDGER_JSONL_FIELDS: tuple[str, ...] = LEDGER_FIELDS

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

# 产物中必须出现的机器可检索标记（ASCII，便于 grep）
FAILURE_REPORTED_TAG = (
    "FAILURES-REPORTED-EQUALLY: FAILED AND INCOMPLETE EXECUTIONS ARE "
    "RECORDED AND COUNTED WITH THE SAME RULES AS SUCCESSFUL ONES"
)
UPSTREAM_AVAILABILITY_TAG = (
    "UPSTREAM-AVAILABILITY-RECORDED: MISSING UPSTREAM IS REPORTED AS "
    "UNAVAILABLE, NEVER SUBSTITUTED"
)
COMMITMENT_CLOSURE_TAG = (
    "COMMITMENT-CLOSURE: EVERY COMMITMENT MUST HAVE AN EXECUTION RECORD OR "
    "BE FLAGGED AS OPEN"
)

WHITESPACE_RE = re.compile(r"\s+")
TOKEN_RE = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]")
CJK_RE = re.compile(r"[\u3400-\u9fff]")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
ISO_HINT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")
NUMBER_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")

# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「研究材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class SupplementSchemaError(ValueError):
    """094 输入材料的字段、类型或结构不符合 schema。"""


class CommitmentIdentityError(ValueError):
    """承诺或执行记录缺少编号、编号重复，或引用了不存在的承诺。"""


class ExecutionRecordError(ValueError):
    """补充实验执行记录不可用（状态非法、指标非数值等）。"""


class EnvironmentRecordError(ValueError):
    """环境记录结构不可用（组件缺失、取值非法等）。"""


class ProtocolRecordError(ValueError):
    """协议记录不可用（引用缺失、参数结构非法等）。"""


class SupplementConsistencyError(RuntimeError):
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

    用于「编号是否同义」「协议引用是否同义」这类比较，因此抹掉空格与标点。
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
    """经典编辑距离（滚动 DP 矩阵），用于近名实验的配对提示。"""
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
    """Jaro-Winkler 相似度：对公共前缀加权，用于近名实验的配对提示。"""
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


def flatten_mapping(data: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    """把嵌套映射摊平为「点分路径 -> 标量」。

    协议参数与环境组件常带嵌套结构，逐键比较前先摊平，差异项才能被
    精确定位到具体叶子（而不是笼统地说「两个对象不一样」）。
    """
    flat: dict[str, Any] = {}
    for key in sorted(str(item) for item in data.keys()):
        value = data[key]
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, Mapping):
            flat.update(flatten_mapping(value, path))
        else:
            flat[path] = value
    return flat


# ---------------------------------------------------------------------------
# 4. 数值内核：集中趋势、离散度、t 分布与两样本比较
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
    """正则化不完全贝塔函数 I_x(a, b)（数值连分数 + 对称性）。"""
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


def student_t_sf(t_value: float, degrees: int) -> float:
    """Student t 分布的上尾概率 P(T > t)。"""
    if degrees <= 0:
        raise ValueError("student_t_sf() 的自由度必须为正")
    t_abs = abs(float(t_value))
    x = degrees / (degrees + t_abs * t_abs)
    tail = 0.5 * regularized_incomplete_beta(degrees / 2.0, 0.5, x)
    return tail if t_value > 0 else 1.0 - tail


def student_t_cdf(t_value: float, degrees: int) -> float:
    """Student t 分布的累积概率 P(T <= t)。"""
    return 1.0 - student_t_sf(t_value, degrees)


def two_sided_p(t_value: float, degrees: int) -> float:
    """双侧 p 值：2 * P(|T| >= |t|)。"""
    return 2.0 * student_t_sf(abs(float(t_value)), degrees)


def t_critical(degrees: int, confidence: float = CONFIDENCE_LEVEL) -> float:
    """双侧置信区间用的 t 临界值（二分法求解 CDF = (1 + confidence) / 2）。

    ``confidence`` 是**双侧**置信水平：0.95 对应单侧分位数 0.975，
    因此自由度 10 取 2.228139、自由度 1 取 12.706205、自由度 30 取
    2.042272，可与标准 t 分布临界值表逐项核对。
    """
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


def welch_t_test(left: Sequence[float], right: Sequence[float]) -> dict[str, Any]:
    """Welch 两样本 t 检验（不等方差），返回 t、df 与双侧 p 值。

    任一侧少于 2 个点时无法估计方差，返回 ``available=False`` 并说明原因，
    绝不补造一个方差或 p 值。
    """
    if len(left) < 2 or len(right) < 2:
        return {
            "available": False,
            "reason": "两侧数据点少于 2 个，无法估计样本方差",
            "t_statistic": 0.0,
            "degrees_freedom": 0.0,
            "p_value_two_sided": 0.0,
            "difference": 0.0,
        }
    n_left, n_right = len(left), len(right)
    mean_left, mean_right = mean(left), mean(right)
    var_left, var_right = sample_variance(left), sample_variance(right)
    variance_term = var_left / n_left + var_right / n_right
    if variance_term <= 0:
        return {
            "available": False,
            "reason": "方差项为 0，无法构造检验统计量",
            "t_statistic": 0.0,
            "degrees_freedom": 0.0,
            "p_value_two_sided": 0.0,
            "difference": mean_left - mean_right,
        }
    difference = mean_left - mean_right
    t_statistic = difference / math.sqrt(variance_term)
    numerator = variance_term ** 2
    denominator = ((var_left / n_left) ** 2 / (n_left - 1)
                   + (var_right / n_right) ** 2 / (n_right - 1))
    degrees = numerator / denominator if denominator > 0 else float(n_left + n_right - 2)
    p_value = two_sided_p(t_statistic, int(round(degrees)) if degrees >= 1 else 1)
    return {
        "available": True,
        "reason": "",
        "t_statistic": _round(t_statistic, 6),
        "degrees_freedom": _round(degrees, 6),
        "p_value_two_sided": _round(p_value, 6),
        "difference": _round(difference, 6),
    }


def cohens_d(left: Sequence[float], right: Sequence[float]) -> float:
    """Cohen's d：两均值之差除以合并样本标准差；点数不足时返回 0.0。"""
    if len(left) < 2 or len(right) < 2:
        return 0.0
    n_left, n_right = len(left), len(right)
    pooled_variance = ((n_left - 1) * sample_variance(left)
                       + (n_right - 1) * sample_variance(right)) / (
                           n_left + n_right - 2)
    if pooled_variance <= 0:
        return 0.0
    return (mean(left) - mean(right)) / math.sqrt(pooled_variance)


def hedges_g(left: Sequence[float], right: Sequence[float]) -> float:
    """Hedges' g：Cohen's d 的小样本偏误校正版本。"""
    if len(left) < 2 or len(right) < 2:
        return 0.0
    degrees = len(left) + len(right) - 2
    correction = 1.0 - 3.0 / (4.0 * degrees - 1.0) if degrees > 1 else 1.0
    return cohens_d(left, right) * correction


def bootstrap_ci(values: Sequence[float], *, seed: int, replications: int = 2000,
                 coverage: float = 0.95) -> dict[str, Any]:
    """百分位 bootstrap 区间（固定随机种子，结果可复现）。

    数据点少于 2 个时不构造区间，如实返回 ``available=False``。
    """
    import random

    if len(values) < 2:
        return {
            "available": False,
            "reason": "数据点少于 2 个，无法构造 bootstrap 区间",
            "lower": 0.0,
            "upper": 0.0,
            "replications": 0,
        }
    generator = random.Random(seed)
    size = len(values)
    means: list[float] = []
    for _ in range(max(1, int(replications))):
        sample = [float(values[generator.randrange(size)]) for _ in range(size)]
        means.append(mean(sample))
    alpha = (1.0 - coverage) / 2.0
    return {
        "available": True,
        "reason": "",
        "lower": _round(quantile_linear(means, alpha), 6),
        "upper": _round(quantile_linear(means, 1.0 - alpha), 6),
        "replications": len(means),
    }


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
class Commitment:
    """一条承诺（来自 093 的承诺清单）：承诺补做哪一项实验、按什么协议。"""

    commitment_id: str = ""
    comment_id: str = ""
    statement: str = ""
    requested_experiment: str = ""
    protocol_ref: str = ""
    environment_requirements: dict[str, Any] = field(default_factory=dict)
    priority: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "commitment_id": self.commitment_id,
            "comment_id": self.comment_id,
            "statement": self.statement,
            "statement_chars": text_length(self.statement),
            "statement_sha256": sha256_text(normalize_space(self.statement)),
            "requested_experiment": self.requested_experiment,
            "protocol_ref": self.protocol_ref,
            "environment_requirements": dict(self.environment_requirements),
            "environment_requirement_count": len(self.environment_requirements),
            "priority": self.priority,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Commitment":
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
            environment_requirements=dict(_as_mapping(
                data.get("environment_requirements")
                or data.get("env_requirements")
                or data.get("environment"))),
            priority=normalize_space(data.get("priority")),
        )


@dataclass
class ExperimentProtocol:
    """实验协议：协议引用 + 协议参数 + 协议指纹（参数的可复算摘要）。"""

    protocol_ref: str = ""
    parameters: dict[str, Any] = field(default_factory=dict)
    fingerprint: str = ""
    declared_differences: list[dict[str, Any]] = field(default_factory=list)

    def compute_fingerprint(self) -> str:
        """协议指纹 = 摊平后的协议参数的规范 JSON 摘要。"""
        return sha256_obj(flatten_mapping(self.parameters))

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_ref": self.protocol_ref,
            "parameters": dict(self.parameters),
            "parameter_count": len(self.parameters),
            "fingerprint": self.fingerprint,
            "declared_differences": [dict(item)
                                     for item in self.declared_differences],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExperimentProtocol":
        data = _as_mapping(payload)
        parameters = dict(_as_mapping(data.get("parameters")
                                      or data.get("params")))
        declared = [_as_mapping(item) for item
                    in _as_sequence(data.get("declared_differences"))]
        return cls(
            protocol_ref=normalize_space(data.get("protocol_ref")
                                         or data.get("protocol")
                                         or data.get("ref")),
            parameters=parameters,
            fingerprint=normalize_space(data.get("fingerprint")),
            declared_differences=declared,
        )


@dataclass
class EnvironmentRecord:
    """环境记录：环境编号 + 组件集合 + 组件指纹。"""

    env_id: str = ""
    components: dict[str, Any] = field(default_factory=dict)
    declared_differences: list[dict[str, Any]] = field(default_factory=list)

    def compute_fingerprint(self) -> str:
        """环境指纹 = 摊平后的环境组件的规范 JSON 摘要。"""
        return sha256_obj(flatten_mapping(self.components))

    def to_dict(self) -> dict[str, Any]:
        return {
            "env_id": self.env_id,
            "components": dict(self.components),
            "component_count": len(self.components),
            "fingerprint": self.compute_fingerprint(),
            "declared_differences": [dict(item)
                                     for item in self.declared_differences],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EnvironmentRecord":
        data = _as_mapping(payload)
        components = dict(_as_mapping(data.get("components")
                                      or data.get("component_values")
                                      or data.get("values")))
        declared = [_as_mapping(item) for item
                    in _as_sequence(data.get("declared_differences"))]
        return cls(
            env_id=normalize_space(data.get("env_id")
                                    or data.get("id")
                                    or data.get("environment_id")),
            components=components,
            declared_differences=declared,
        )


@dataclass
class ExecutionRecord:
    """一条补充实验执行记录：状态、指标数据点、协议与环境引用。"""

    execution_id: str = ""
    commitment_ids: list[str] = field(default_factory=list)
    experiment_name: str = ""
    protocol_ref: str = ""
    protocol_params: dict[str, Any] = field(default_factory=dict)
    environment_id: str = ""
    environment_components: dict[str, Any] = field(default_factory=dict)
    status: str = STATUS_SUCCESS
    metrics: dict[str, list[float]] = field(default_factory=dict)
    failure_reason: str = ""
    declared_protocol_diffs: list[dict[str, Any]] = field(default_factory=list)
    declared_environment_diffs: list[dict[str, Any]] = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""
    operator: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "commitment_ids": list(self.commitment_ids),
            "experiment_name": self.experiment_name,
            "protocol_ref": self.protocol_ref,
            "protocol_params": dict(self.protocol_params),
            "protocol_fingerprint": sha256_obj(
                flatten_mapping(self.protocol_params)),
            "environment_id": self.environment_id,
            "environment_components": dict(self.environment_components),
            "environment_fingerprint": sha256_obj(
                flatten_mapping(self.environment_components)),
            "status": self.status,
            "status_label": EXECUTION_STATUS_LABELS.get(self.status, "未登记"),
            "metrics": {key: list(values) for key, values in self.metrics.items()},
            "metric_names": sorted(self.metrics.keys()),
            "data_point_total": sum(len(values)
                                    for values in self.metrics.values()),
            "failure_reason": self.failure_reason,
            "declared_protocol_diffs": [dict(item)
                                        for item
                                        in self.declared_protocol_diffs],
            "declared_environment_diffs": [dict(item)
                                           for item
                                           in self.declared_environment_diffs],
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "operator": self.operator,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExecutionRecord":
        data = _as_mapping(payload)
        raw_status = normalize_space(data.get("status")
                                     or data.get("state")
                                     or data.get("result_status"))
        status = EXECUTION_STATUS_ALIASES.get(normalize_key(raw_status), "")
        metrics: dict[str, list[float]] = {}
        raw_metrics = data.get("metrics")
        if isinstance(raw_metrics, Mapping):
            for key in sorted(str(item) for item in raw_metrics.keys()):
                metrics[key] = _parse_data_points(raw_metrics[key], key)
        protocol_diffs = [_as_mapping(item) for item
                          in _as_sequence(data.get("declared_protocol_diffs"))]
        env_diffs = [_as_mapping(item) for item
                     in _as_sequence(data.get("declared_environment_diffs"))]
        return cls(
            execution_id=normalize_space(data.get("execution_id")
                                         or data.get("id")),
            commitment_ids=_as_text_list(data.get("commitment_ids")
                                         or data.get("commitment_id")),
            experiment_name=normalize_space(data.get("experiment_name")
                                            or data.get("experiment")
                                            or data.get("name")),
            protocol_ref=normalize_space(data.get("protocol_ref")
                                         or data.get("protocol")),
            protocol_params=dict(_as_mapping(data.get("protocol_params")
                                             or data.get("params"))),
            environment_id=normalize_space(data.get("environment_id")
                                           or data.get("env_id")),
            environment_components=dict(_as_mapping(
                data.get("environment_components")
                or data.get("environment_values"))),
            status=status,
            metrics=metrics,
            failure_reason=normalize_space(data.get("failure_reason")
                                           or data.get("error")),
            declared_protocol_diffs=protocol_diffs,
            declared_environment_diffs=env_diffs,
            started_at=normalize_space(data.get("started_at")),
            finished_at=normalize_space(data.get("finished_at")),
            operator=normalize_space(data.get("operator")
                                     or data.get("runner")),
            note=normalize_space(data.get("note")),
        )


@dataclass
class MetricStatistics:
    """一个指标在一批数据点上的复算统计量（全部由数据点推出）。"""

    metric_name: str = ""
    point_count: int = 0
    mean: float = 0.0
    stdev: float = 0.0
    standard_error: float = 0.0
    median: float = 0.0
    minimum: float = 0.0
    maximum: float = 0.0
    baseline_mean: float = 0.0
    difference_from_baseline: float = 0.0
    relative_difference: float = 0.0
    ci_lower: float = 0.0
    ci_upper: float = 0.0
    t_interval_lower: float = 0.0
    t_interval_upper: float = 0.0
    t_statistic: float = 0.0
    degrees_freedom: float = 0.0
    p_value_two_sided: float = 0.0
    cohens_d: float = 0.0
    hedges_g: float = 0.0
    baseline_available: bool = False
    comparison_available: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric_name": self.metric_name,
            "point_count": self.point_count,
            "mean": _round(self.mean, 6),
            "stdev": _round(self.stdev, 6),
            "standard_error": _round(self.standard_error, 6),
            "median": _round(self.median, 6),
            "minimum": _round(self.minimum, 6),
            "maximum": _round(self.maximum, 6),
            "baseline_mean": _round(self.baseline_mean, 6),
            "difference_from_baseline": _round(self.difference_from_baseline, 6),
            "relative_difference": _round(self.relative_difference, 6),
            "ci_lower": _round(self.ci_lower, 6),
            "ci_upper": _round(self.ci_upper, 6),
            "t_interval_lower": _round(self.t_interval_lower, 6),
            "t_interval_upper": _round(self.t_interval_upper, 6),
            "t_statistic": _round(self.t_statistic, 6),
            "degrees_freedom": _round(self.degrees_freedom, 6),
            "p_value_two_sided": _round(self.p_value_two_sided, 6),
            "cohens_d": _round(self.cohens_d, 6),
            "hedges_g": _round(self.hedges_g, 6),
            "baseline_available": self.baseline_available,
            "comparison_available": self.comparison_available,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MetricStatistics":
        data = _as_mapping(payload)
        return cls(
            metric_name=_as_text(data.get("metric_name")),
            point_count=_as_int(data.get("point_count"), 0),
            mean=_as_float(data.get("mean"), 0.0),
            stdev=_as_float(data.get("stdev"), 0.0),
            standard_error=_as_float(data.get("standard_error"), 0.0),
            median=_as_float(data.get("median"), 0.0),
            minimum=_as_float(data.get("minimum"), 0.0),
            maximum=_as_float(data.get("maximum"), 0.0),
            baseline_mean=_as_float(data.get("baseline_mean"), 0.0),
            difference_from_baseline=_as_float(
                data.get("difference_from_baseline"), 0.0),
            relative_difference=_as_float(data.get("relative_difference"), 0.0),
            ci_lower=_as_float(data.get("ci_lower"), 0.0),
            ci_upper=_as_float(data.get("ci_upper"), 0.0),
            t_interval_lower=_as_float(data.get("t_interval_lower"), 0.0),
            t_interval_upper=_as_float(data.get("t_interval_upper"), 0.0),
            t_statistic=_as_float(data.get("t_statistic"), 0.0),
            degrees_freedom=_as_float(data.get("degrees_freedom"), 0.0),
            p_value_two_sided=_as_float(data.get("p_value_two_sided"), 0.0),
            cohens_d=_as_float(data.get("cohens_d"), 0.0),
            hedges_g=_as_float(data.get("hedges_g"), 0.0),
            baseline_available=_as_bool(data.get("baseline_available")),
            comparison_available=_as_bool(data.get("comparison_available")),
        )


@dataclass
class ExecutionOutcome:
    """一条执行记录的完整判定：一致性核对 + 指标复算 + 问题代码。"""

    execution_id: str = ""
    experiment_name: str = ""
    status: str = STATUS_SUCCESS
    status_label: str = ""
    commitment_ids: list[str] = field(default_factory=list)
    protocol_ref_matches: bool = False
    protocol_differences: list[dict[str, Any]] = field(default_factory=list)
    protocol_differences_declared: list[dict[str, Any]] = field(default_factory=list)
    protocol_undeclared_differences: list[dict[str, Any]] = field(default_factory=list)
    protocol_consistent: bool = False
    environment_fingerprint_matches: bool = False
    environment_differences: list[dict[str, Any]] = field(default_factory=list)
    environment_differences_declared: list[dict[str, Any]] = field(default_factory=list)
    environment_undeclared_differences: list[dict[str, Any]] = field(default_factory=list)
    environment_consistent: bool = False
    statistics: list[MetricStatistics] = field(default_factory=list)
    data_point_total: int = 0
    issue_codes: list[str] = field(default_factory=list)
    failure_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "experiment_name": self.experiment_name,
            "status": self.status,
            "status_label": self.status_label or EXECUTION_STATUS_LABELS.get(
                self.status, "未登记"),
            "commitment_ids": list(self.commitment_ids),
            "protocol_ref_matches": self.protocol_ref_matches,
            "protocol_differences": [dict(item)
                                     for item in self.protocol_differences],
            "protocol_differences_declared": [
                dict(item) for item in self.protocol_differences_declared],
            "protocol_undeclared_differences": [
                dict(item) for item in self.protocol_undeclared_differences],
            "protocol_consistent": self.protocol_consistent,
            "environment_fingerprint_matches": self.environment_fingerprint_matches,
            "environment_differences": [dict(item)
                                        for item in self.environment_differences],
            "environment_differences_declared": [
                dict(item) for item in self.environment_differences_declared],
            "environment_undeclared_differences": [
                dict(item) for item in self.environment_undeclared_differences],
            "environment_consistent": self.environment_consistent,
            "statistics": [item.to_dict() for item in self.statistics],
            "data_point_total": self.data_point_total,
            "issue_codes": list(self.issue_codes),
            "failure_reason": self.failure_reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExecutionOutcome":
        data = _as_mapping(payload)
        return cls(
            execution_id=_as_text(data.get("execution_id")),
            experiment_name=_as_text(data.get("experiment_name")),
            status=_as_text(data.get("status")) or STATUS_SUCCESS,
            status_label=_as_text(data.get("status_label")),
            commitment_ids=_as_text_list(data.get("commitment_ids")),
            protocol_ref_matches=_as_bool(data.get("protocol_ref_matches")),
            protocol_differences=[_as_mapping(item) for item
                                  in _as_sequence(data.get(
                                      "protocol_differences"))],
            protocol_differences_declared=[
                _as_mapping(item) for item in _as_sequence(data.get(
                    "protocol_differences_declared"))],
            protocol_undeclared_differences=[
                _as_mapping(item) for item in _as_sequence(data.get(
                    "protocol_undeclared_differences"))],
            protocol_consistent=_as_bool(data.get("protocol_consistent")),
            environment_fingerprint_matches=_as_bool(
                data.get("environment_fingerprint_matches")),
            environment_differences=[_as_mapping(item) for item
                                     in _as_sequence(data.get(
                                         "environment_differences"))],
            environment_differences_declared=[
                _as_mapping(item) for item in _as_sequence(data.get(
                    "environment_differences_declared"))],
            environment_undeclared_differences=[
                _as_mapping(item) for item in _as_sequence(data.get(
                    "environment_undeclared_differences"))],
            environment_consistent=_as_bool(data.get("environment_consistent")),
            statistics=[MetricStatistics.from_dict(item) for item
                        in _as_sequence(data.get("statistics"))],
            data_point_total=_as_int(data.get("data_point_total"), 0),
            issue_codes=_as_text_list(data.get("issue_codes")),
            failure_reason=_as_text(data.get("failure_reason")),
        )


@dataclass
class ClosureRow:
    """一条承诺的闭环状态：关联到哪些执行、其中成功/失败/未完成各几条。"""

    commitment_id: str = ""
    comment_id: str = ""
    requested_experiment: str = ""
    protocol_ref: str = ""
    priority: str = ""
    linked_execution_ids: list[str] = field(default_factory=list)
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
            "priority": self.priority,
            "linked_execution_ids": list(self.linked_execution_ids),
            "linked_execution_total": len(self.linked_execution_ids),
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
            priority=_as_text(data.get("priority")),
            linked_execution_ids=_as_text_list(data.get("linked_execution_ids")),
            success_total=_as_int(data.get("success_total"), 0),
            failed_total=_as_int(data.get("failed_total"), 0),
            incomplete_total=_as_int(data.get("incomplete_total"), 0),
            closure_state=_as_text(data.get("closure_state")) or CLOSURE_OPEN,
            issue_codes=_as_text_list(data.get("issue_codes")),
        )

# ---------------------------------------------------------------------------
# 6. 输入解析：结构不合规立即抛领域异常，不做静默兜底
# ---------------------------------------------------------------------------

_COMMITMENT_KEYS = ("commitments", "commitment_list", "承诺清单")
_MAIN_KEYS = ("main_experiment", "main_protocol", "主实验")
_EXECUTION_KEYS = ("executions", "supplementary_executions", "补充实验执行记录")
_SUPP_ENV_KEYS = ("supplementary_environment", "supplementary_env")


def _parse_data_points(value: Any, where: str) -> list[float]:
    """把指标数据点解析为浮点列表。

    非数值元素抛 ExecutionRecordError——指标数据点若被静默跳过，复算出的
    均值就会与研究者实际跑出来的量对不上，这属于必须暴露的输入问题。
    """
    if isinstance(value, Mapping):
        value = value.get("values") or value.get("data_points")
    items = _as_sequence(value)
    if not items:
        return []
    points: list[float] = []
    for index, item in enumerate(items):
        if not _is_number(item):
            raise ExecutionRecordError(
                f"{where} 的第 {index + 1} 个数据点不是数值：{item!r}")
        points.append(float(item))
    return points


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
            raise CommitmentIdentityError(
                f"{where} 第 {index + 1} 条 {attr} 为空")
        if key in seen:
            raise CommitmentIdentityError(
                f"{where} 的 {attr} 重复：{getattr(item, attr)!r}"
                f"（第 {seen[key] + 1} 条与第 {index + 1} 条）")
        seen[key] = index


def parse_commitments(payload: Mapping[str, Any]) -> list[Commitment]:
    """解析 093 承诺清单：编号必填且唯一，正文不得为空。"""
    key, raw = _pick_key(payload, _COMMITMENT_KEYS)
    if raw is None:
        raise SupplementSchemaError(
            f"094 输入缺字段 {key!r}（093 承诺清单）：没有承诺清单就没有"
            "补做实验的凭据")
    if not isinstance(raw, list):
        raise SupplementSchemaError(f"094 输入的 {key} 必须是列表")
    if not raw:
        raise SupplementSchemaError("094 输入的承诺清单为空：没有承诺就无从补做")
    commitments: list[Commitment] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise SupplementSchemaError(f"{key} 第 {index + 1} 条不是对象")
        commitment = Commitment.from_dict(item)
        if not commitment.commitment_id:
            raise CommitmentIdentityError(
                f"{key} 第 {index + 1} 条缺少 commitment_id")
        if not commitment.statement:
            raise SupplementSchemaError(
                f"承诺 {commitment.commitment_id} 缺少承诺内容，无法核对闭环")
        commitments.append(commitment)
    _check_unique(commitments, "commitment_id", where="093 承诺清单")
    return commitments


def parse_main_experiment(payload: Mapping[str, Any]) -> dict[str, Any]:
    """解析主实验记录：协议引用 + 协议参数 + 环境 + 指标基线数据点。"""
    key, raw = _pick_key(payload, _MAIN_KEYS)
    if raw is None:
        raise SupplementSchemaError(
            f"094 输入缺字段 {key!r}（主实验协议与环境）：没有主实验基准就"
            "无法核对「与主实验一致」")
    if not isinstance(raw, Mapping):
        raise SupplementSchemaError(f"094 输入的 {key} 必须是对象")
    data = _as_mapping(raw)
    protocol = ExperimentProtocol.from_dict(_as_mapping(
        data.get("protocol")
        or {key_: data.get(key_) for key_ in
           ("protocol_ref", "protocol_params", "parameters")}))
    if not protocol.protocol_ref:
        protocol.protocol_ref = normalize_space(
            data.get("protocol_ref") or data.get("protocol"))
    environment = EnvironmentRecord.from_dict(_as_mapping(
        data.get("environment") or data.get("main_environment")))
    metrics: dict[str, list[float]] = {}
    raw_metrics = data.get("metrics")
    if isinstance(raw_metrics, Mapping):
        for metric_key in sorted(str(item) for item in raw_metrics.keys()):
            metrics[metric_key] = _parse_data_points(
                raw_metrics[metric_key], f"主实验指标 {metric_key}")
    return {
        "experiment_id": normalize_space(data.get("experiment_id")
                                         or data.get("id")),
        "protocol": protocol,
        "environment": environment,
        "metrics": metrics,
    }


def parse_supplementary_environment(payload: Mapping[str, Any]) \
        -> EnvironmentRecord:
    """解析补充实验的环境记录；缺记录时返回空环境（后续按不可用处理）。"""
    key, raw = _pick_key(payload, _SUPP_ENV_KEYS)
    if raw is None:
        return EnvironmentRecord()
    if not isinstance(raw, Mapping):
        raise EnvironmentRecordError(f"094 输入的 {key} 必须是对象")
    return EnvironmentRecord.from_dict(raw)


def parse_executions(payload: Mapping[str, Any]) -> list[ExecutionRecord]:
    """解析补充实验执行记录：编号必填且唯一，状态必须可归一。"""
    key, raw = _pick_key(payload, _EXECUTION_KEYS)
    if raw is None:
        raise SupplementSchemaError(
            f"094 输入缺字段 {key!r}（补充实验执行记录）：没有执行记录就"
            "无法核对承诺闭环")
    if not isinstance(raw, list):
        raise SupplementSchemaError(f"094 输入的 {key} 必须是列表")
    executions: list[ExecutionRecord] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise SupplementSchemaError(f"{key} 第 {index + 1} 条不是对象")
        execution = ExecutionRecord.from_dict(item)
        if not execution.execution_id:
            raise CommitmentIdentityError(
                f"{key} 第 {index + 1} 条缺少 execution_id")
        if not execution.status:
            raise ExecutionRecordError(
                f"执行记录 {execution.execution_id} 的状态无法归一："
                f"原始值 {item.get('status')!r}")
        executions.append(execution)
    _check_unique(executions, "execution_id", where="补充实验执行记录")
    return executions


def parse_input(payload: Any) -> dict[str, Any]:
    """把整份输入解析为各部分模型；缺字段立即抛错。"""
    if not isinstance(payload, Mapping):
        raise SupplementSchemaError(
            f"094 输入必须是 JSON 对象，收到 {type(payload).__name__}")
    commitments = parse_commitments(payload)
    main = parse_main_experiment(payload)
    supplementary_environment = parse_supplementary_environment(payload)
    executions = parse_executions(payload)
    return {
        "raw": {str(key): value for key, value in payload.items()},
        "synthetic": _as_bool(payload.get("synthetic"), default=False),
        "notice": _as_text(payload.get("notice")).strip(),
        "submission_ref": normalize_space(payload.get("submission_ref")
                                          or payload.get("manuscript_ref")),
        "review_round": normalize_space(payload.get("review_round")
                                        or payload.get("review_id")),
        "commitments": commitments,
        "main": main,
        "supplementary_environment": supplementary_environment,
        "executions": executions,
    }

# ---------------------------------------------------------------------------
# 7. 核心算法一：协议一致性核对（同协议 056）
# ---------------------------------------------------------------------------


def diff_protocol_parameters(main_params: Mapping[str, Any],
                             other_params: Mapping[str, Any]) \
        -> list[dict[str, Any]]:
    """逐键比对两套协议参数，返回差异项清单。

    差异项分三类：
      * ``missing_in_other``  —— 主实验有、补充实验缺；
      * ``extra_in_other``    —— 补充实验多出来的参数；
      * ``value_mismatch``    —— 两边都有但取值不同。

    嵌套结构先摊平成点分路径，因此差异能定位到具体叶子。
    """
    main_flat = flatten_mapping(_as_mapping(main_params))
    other_flat = flatten_mapping(_as_mapping(other_params))
    differences: list[dict[str, Any]] = []
    for key in sorted(main_flat):
        if key not in other_flat:
            differences.append({
                "key": key,
                "kind": "missing_in_other",
                "main_value": main_flat[key],
                "other_value": None,
            })
        elif not _values_equal(main_flat[key], other_flat[key]):
            differences.append({
                "key": key,
                "kind": "value_mismatch",
                "main_value": main_flat[key],
                "other_value": other_flat[key],
            })
    for key in sorted(other_flat):
        if key not in main_flat:
            differences.append({
                "key": key,
                "kind": "extra_in_other",
                "main_value": None,
                "other_value": other_flat[key],
            })
    return differences


def _values_equal(left: Any, right: Any) -> bool:
    """协议参数取值的相等判定：数值按容差、其余按规范化文本比较。"""
    if isinstance(left, bool) or isinstance(right, bool):
        return bool(left) == bool(right)
    if _is_number(left) and _is_number(right):
        left_value, right_value = float(left), float(right)
        return abs(left_value - right_value) <= 1e-9 * max(
            1.0, abs(left_value), abs(right_value))
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        if len(left) != len(right):
            return False
        return all(_values_equal(item_left, item_right)
                   for item_left, item_right in zip(left, right))
    if isinstance(left, str) and isinstance(right, str):
        return normalize_space(left) == normalize_space(right)
    return left == right


def _declared_keys(declarations: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    """把差异声明列表归一成「差异键 -> 声明理由」。"""
    declared: dict[str, str] = {}
    for item in declarations:
        data = _as_mapping(item)
        key = normalize_space(data.get("key")
                              or data.get("name")
                              or data.get("parameter")
                              or data.get("component"))
        if not key:
            continue
        reason = normalize_space(data.get("reason")
                                 or data.get("justification")
                                 or data.get("note"))
        declared[key] = reason
    return declared


def check_protocol_consistency(main_protocol: ExperimentProtocol,
                               execution: ExecutionRecord) \
        -> tuple[bool, list[dict[str, Any]], list[dict[str, Any]],
                   list[dict[str, Any]]]:
    """核对一条执行记录是否与主实验同协议。

    返回 (协议引用是否一致, 全部差异, 已声明的差异, 未声明的差异)。

    判定口径：
      1. 协议引用必须与主实验一致（验收口径「补充实验同协议（056）」）；
      2. 协议参数逐键比对，任何差异都**必须显式声明**（给出差异键与理由）；
      3. 声明了但理由为空，按「未声明」处理——空理由不算声明。
    """
    ref_matches = normalize_key(execution.protocol_ref) \
        == normalize_key(main_protocol.protocol_ref)
    differences = diff_protocol_parameters(main_protocol.parameters,
                                           execution.protocol_params)
    declared_map = _declared_keys(execution.declared_protocol_diffs)
    declared: list[dict[str, Any]] = []
    undeclared: list[dict[str, Any]] = []
    for difference in differences:
        key = difference["key"]
        reason = declared_map.get(key, "")
        if reason:
            declared.append({
                "key": key,
                "kind": difference["kind"],
                "main_value": difference["main_value"],
                "other_value": difference["other_value"],
                "reason": reason,
            })
        else:
            undeclared.append({
                "key": key,
                "kind": difference["kind"],
                "main_value": difference["main_value"],
                "other_value": difference["other_value"],
                "reason": "",
            })
    consistent = ref_matches and not undeclared
    return ref_matches, differences, declared, undeclared


# ---------------------------------------------------------------------------
# 8. 核心算法二：环境一致性核对（与主实验一致或声明差异）
# ---------------------------------------------------------------------------


def diff_environment_components(main_components: Mapping[str, Any],
                                other_components: Mapping[str, Any]) \
        -> list[dict[str, Any]]:
    """逐组件比对两套环境记录，返回差异项清单。"""
    main_flat = flatten_mapping(_as_mapping(main_components))
    other_flat = flatten_mapping(_as_mapping(other_components))
    differences: list[dict[str, Any]] = []
    for key in sorted(main_flat):
        if key not in other_flat:
            differences.append({
                "key": key,
                "kind": "missing_in_other",
                "main_value": main_flat[key],
                "other_value": None,
            })
        elif not _values_equal(main_flat[key], other_flat[key]):
            differences.append({
                "key": key,
                "kind": "value_mismatch",
                "main_value": main_flat[key],
                "other_value": other_flat[key],
            })
    for key in sorted(other_flat):
        if key not in main_flat:
            differences.append({
                "key": key,
                "kind": "extra_in_other",
                "main_value": None,
                "other_value": other_flat[key],
            })
    return differences


def check_environment_consistency(main_environment: EnvironmentRecord,
                                  execution: ExecutionRecord,
                                  supplementary_environment: EnvironmentRecord) \
        -> tuple[bool, list[dict[str, Any]], list[dict[str, Any]],
                   list[dict[str, Any]]]:
    """核对补充实验环境是否与主实验一致。

    环境取值口径：执行记录自带环境组件时以它为准，否则用补充实验的统一
    环境记录。差异同样必须显式声明（含理由），否则判「环境不一致未声明」。

    返回 (指纹是否一致, 全部差异, 已声明的差异, 未声明的差异)。
    """
    components = execution.environment_components \
        if execution.environment_components \
        else supplementary_environment.components
    main_fingerprint = main_environment.compute_fingerprint()
    other_fingerprint = sha256_obj(flatten_mapping(components))
    fingerprint_matches = main_fingerprint == other_fingerprint
    differences = diff_environment_components(main_environment.components,
                                              components)
    declared_map = _declared_keys(execution.declared_environment_diffs)
    declared: list[dict[str, Any]] = []
    undeclared: list[dict[str, Any]] = []
    for difference in differences:
        key = difference["key"]
        reason = declared_map.get(key, "")
        if reason:
            declared.append({
                "key": key,
                "kind": difference["kind"],
                "main_value": difference["main_value"],
                "other_value": difference["other_value"],
                "reason": reason,
            })
        else:
            undeclared.append({
                "key": key,
                "kind": difference["kind"],
                "main_value": difference["main_value"],
                "other_value": difference["other_value"],
                "reason": "",
            })
    consistent = not undeclared
    return fingerprint_matches, differences, declared, undeclared


# ---------------------------------------------------------------------------
# 9. 核心算法三：指标复算（均值 / 标准差 / 与主实验的差值）
# ---------------------------------------------------------------------------


def compute_metric_statistics(metric_name: str,
                              points: Sequence[float],
                              baseline_points: Sequence[float],
                              *,
                              seed: int,
                              coverage: float = CONFIDENCE_LEVEL) \
        -> MetricStatistics:
    """由数据点复算一个指标的统计量，并与主实验基线比较。

    所有量（n、均值、样本标准差、均值标准误、中位数、极值、与基线的差值、
    Welch t 检验、效应量、bootstrap 区间）都由数据点现算，产物里的每个数字
    都能被独立复算。主实验没有同名指标时，基线相关字段标记为不可用。
    """
    values = [float(item) for item in points]
    statistics = MetricStatistics(metric_name=metric_name,
                                  point_count=len(values))
    if not values:
        return statistics
    statistics.mean = mean(values)
    statistics.median = median(values)
    statistics.minimum = min(values)
    statistics.maximum = max(values)
    if len(values) >= 2:
        statistics.stdev = sample_stdev(values)
        statistics.standard_error = standard_error(values)
        critical = t_critical(len(values) - 1, coverage)
        half_width = critical * statistics.standard_error
        statistics.t_interval_lower = statistics.mean - half_width
        statistics.t_interval_upper = statistics.mean + half_width
    baseline = [float(item) for item in baseline_points]
    if baseline:
        statistics.baseline_available = True
        statistics.baseline_mean = mean(baseline)
        statistics.difference_from_baseline = statistics.mean \
            - statistics.baseline_mean
        if statistics.baseline_mean != 0:
            statistics.relative_difference = _round(
                statistics.difference_from_baseline / statistics.baseline_mean, 6)
        if len(values) >= 2 and len(baseline) >= 2:
            statistics.comparison_available = True
            test = welch_t_test(values, baseline)
            statistics.t_statistic = float(test["t_statistic"])
            statistics.degrees_freedom = float(test["degrees_freedom"])
            statistics.p_value_two_sided = float(test["p_value_two_sided"])
            statistics.cohens_d = _round(cohens_d(values, baseline), 6)
            statistics.hedges_g = _round(hedges_g(values, baseline), 6)
    interval = bootstrap_ci(values, seed=seed, coverage=coverage)
    if interval["available"]:
        statistics.ci_lower = float(interval["lower"])
        statistics.ci_upper = float(interval["upper"])
    return statistics


def aggregate_metrics(executions: Sequence[ExecutionRecord],
                      baseline: Mapping[str, Sequence[float]]) \
        -> dict[str, dict[str, Any]]:
    """把一批执行记录的同名指标合并复算（失败与未完成同样计入）。

    这是「失败同样报告」的关键：失败执行的数据点同样进入总体统计口径，
    不会被静默过滤掉。合并口径为：把同名指标的数据点拼接后整体复算。
    """
    merged: dict[str, list[float]] = {}
    for execution in executions:
        for metric_name in sorted(execution.metrics):
            merged.setdefault(metric_name, []).extend(
                execution.metrics[metric_name])
    aggregated: dict[str, dict[str, Any]] = {}
    for metric_name in sorted(merged):
        points = merged[metric_name]
        baseline_points = baseline.get(metric_name, [])
        entry: dict[str, Any] = {
            "metric_name": metric_name,
            "point_count": len(points),
            "mean": _round(mean(points), 6),
            "median": _round(median(points), 6),
            "minimum": _round(min(points), 6),
            "maximum": _round(max(points), 6),
        }
        if len(points) >= 2:
            entry["stdev"] = _round(sample_stdev(points), 6)
            entry["standard_error"] = _round(standard_error(points), 6)
        else:
            entry["stdev"] = 0.0
            entry["standard_error"] = 0.0
        if baseline_points:
            entry["baseline_mean"] = _round(mean(baseline_points), 6)
            entry["difference_from_baseline"] = _round(
                entry["mean"] - entry["baseline_mean"], 6)
            entry["baseline_available"] = True
        else:
            entry["baseline_mean"] = 0.0
            entry["difference_from_baseline"] = 0.0
            entry["baseline_available"] = False
        aggregated[metric_name] = entry
    return aggregated

# ---------------------------------------------------------------------------
# 10. 核心算法四：承诺闭环（每条承诺都必须有执行记录或被标记为未闭环）
# ---------------------------------------------------------------------------


def link_executions_to_commitments(
        commitments: Sequence[Commitment],
        executions: Sequence[ExecutionRecord]) -> dict[str, list[str]]:
    """建立「承诺 -> 执行记录编号」的多对多映射。

    关联口径：执行记录里登记的 ``commitment_ids`` 命中承诺编号即关联；
    未登记承诺编号时，按承诺要求的实验名与执行记录名做**规范化精确匹配**
    兜底关联（避免同一实验因命名写法差异而丢失关联），并把这类关联登记为
    提示级问题。

    无论用哪种口径，**没有执行记录的承诺不会被丢弃**——它会在闭环表里
    以 ``open_no_execution`` 出现。
    """
    links: dict[str, list[str]] = {item.commitment_id: []
                                   for item in commitments}
    unmatched_executions: list[str] = []
    commitment_index = {normalize_key(item.commitment_id): item
                        for item in commitments}
    for execution in executions:
        matched = False
        for raw_id in execution.commitment_ids:
            key = normalize_key(raw_id)
            if key in commitment_index:
                links[commitment_index[key].commitment_id].append(
                    execution.execution_id)
                matched = True
        if not matched:
            unmatched_executions.append(execution.execution_id)

    # 兜底关联：执行记录没写承诺编号，但实验名与某条承诺要求的实验名一致
    if unmatched_executions:
        by_name: dict[str, list[Commitment]] = {}
        for commitment in commitments:
            name_key = normalize_key(commitment.requested_experiment)
            if name_key:
                by_name.setdefault(name_key, []).append(commitment)
        for execution in executions:
            if execution.execution_id not in unmatched_executions:
                continue
            candidates = by_name.get(
                normalize_key(execution.experiment_name), [])
            if len(candidates) == 1:
                target = candidates[0]
                links[target.commitment_id].append(execution.execution_id)
                unmatched_executions.remove(execution.execution_id)
    return links


def build_closure(commitments: Sequence[Commitment],
                  executions: Sequence[ExecutionRecord]) -> list[ClosureRow]:
    """逐条承诺生成闭环状态行（成功 / 失败 / 未完成 / 无记录）。"""
    links = link_executions_to_commitments(commitments, executions)
    by_id = {item.execution_id: item for item in executions}
    rows: list[ClosureRow] = []
    for commitment in commitments:
        linked = links.get(commitment.commitment_id, [])
        success_total = sum(1 for execution_id in linked
                            if by_id[execution_id].status == STATUS_SUCCESS)
        failed_total = sum(1 for execution_id in linked
                           if by_id[execution_id].status == STATUS_FAILED)
        incomplete_total = sum(1 for execution_id in linked
                               if by_id[execution_id].status
                               == STATUS_INCOMPLETE)
        codes: list[str] = []
        if not linked:
            state = CLOSURE_OPEN
            codes.append(CODE_NO_EXECUTION)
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
            priority=commitment.priority,
            linked_execution_ids=list(linked),
            success_total=success_total,
            failed_total=failed_total,
            incomplete_total=incomplete_total,
            closure_state=state,
            issue_codes=codes,
        ))
    return rows


# ---------------------------------------------------------------------------
# 11. 核心算法五：逐条执行判定 + 汇总统计
# ---------------------------------------------------------------------------


def build_execution_outcomes(executions: Sequence[ExecutionRecord],
                             main_protocol: ExperimentProtocol,
                             main_environment: EnvironmentRecord,
                             supplementary_environment: EnvironmentRecord,
                             baseline_metrics: Mapping[str, Sequence[float]],
                             commitment_ids: Sequence[str],
                             *,
                             seed: int,
                             min_data_points: int = MIN_DATA_POINTS_FOR_SD,
                             coverage: float = CONFIDENCE_LEVEL) \
        -> list[ExecutionOutcome]:
    """为每条执行记录生成判定：协议一致性、环境一致性、指标复算与问题代码。

    失败与未完成的执行记录**同样**走完全部判定与复算，不做任何过滤。
    """
    known_commitments = {normalize_key(item) for item in commitment_ids}
    outcomes: list[ExecutionOutcome] = []
    for index, execution in enumerate(executions):
        outcome = ExecutionOutcome(
            execution_id=execution.execution_id,
            experiment_name=execution.experiment_name,
            status=execution.status,
            status_label=EXECUTION_STATUS_LABELS.get(execution.status,
                                                     "未登记"),
            commitment_ids=list(execution.commitment_ids),
            failure_reason=execution.failure_reason,
        )
        codes: list[str] = []

        ref_matches, differences, declared, undeclared = \
            check_protocol_consistency(main_protocol, execution)
        outcome.protocol_ref_matches = ref_matches
        outcome.protocol_differences = differences
        outcome.protocol_differences_declared = declared
        outcome.protocol_undeclared_differences = undeclared
        outcome.protocol_consistent = ref_matches and not undeclared
        if not ref_matches:
            codes.append(CODE_PROTOCOL_REF_MISMATCH)
        if differences:
            codes.append(CODE_PROTOCOL_PARAM_DIFF)
        if undeclared:
            codes.append(CODE_PROTOCOL_DIFF_UNDECLARED)
        declared_without_reason = [
            item for item in execution.declared_protocol_diffs
            if not _declared_keys([item]).get(
                normalize_space(_as_mapping(item).get("key")
                                or _as_mapping(item).get("name")
                                or _as_mapping(item).get("parameter")
                                or _as_mapping(item).get("component")), "")
        ]
        if declared_without_reason:
            codes.append(CODE_PROTOCOL_DECL_INCOMPLETE)

        fingerprint_matches, env_differences, env_declared, env_undeclared = \
            check_environment_consistency(main_environment, execution,
                                          supplementary_environment)
        outcome.environment_fingerprint_matches = fingerprint_matches
        outcome.environment_differences = env_differences
        outcome.environment_differences_declared = env_declared
        outcome.environment_undeclared_differences = env_undeclared
        outcome.environment_consistent = not env_undeclared
        if env_differences:
            codes.append(CODE_ENV_DIFF)
        if env_undeclared:
            codes.append(CODE_ENV_DIFF_UNDECLARED)
        env_declared_without_reason = [
            item for item in execution.declared_environment_diffs
            if not _declared_keys([item]).get(
                normalize_space(_as_mapping(item).get("key")
                                or _as_mapping(item).get("name")
                                or _as_mapping(item).get("component")), "")
        ]
        if env_declared_without_reason:
            codes.append(CODE_ENV_DECL_INCOMPLETE)

        if execution.status == STATUS_FAILED \
                and not normalize_space(execution.failure_reason):
            codes.append(CODE_FAILURE_REASON_MISSING)
        if execution.status == STATUS_INCOMPLETE \
                and not normalize_space(execution.failure_reason):
            codes.append(CODE_INCOMPLETE_REASON_MISSING)

        if not execution.commitment_ids:
            codes.append(CODE_EXECUTION_WITHOUT_COMMITMENT)
        else:
            for raw_id in execution.commitment_ids:
                if normalize_key(raw_id) not in known_commitments:
                    codes.append(CODE_UNKNOWN_COMMITMENT_REF)

        statistics: list[MetricStatistics] = []
        point_total = 0
        for metric_name in sorted(execution.metrics):
            points = execution.metrics[metric_name]
            point_total += len(points)
            if len(points) < min_data_points:
                codes.append(CODE_METRIC_SAMPLE_TOO_SMALL)
            statistics.append(compute_metric_statistics(
                metric_name, points,
                baseline_metrics.get(metric_name, []),
                seed=seed + index * 31 + len(metric_name),
                coverage=coverage))
        outcome.statistics = statistics
        outcome.data_point_total = point_total
        outcome.issue_codes = sorted(set(codes))
        outcomes.append(outcome)
    return outcomes


def collect_issues(outcomes: Sequence[ExecutionOutcome],
                   closure_rows: Sequence[ClosureRow]) -> list[dict[str, Any]]:
    """汇总问题清单：阻断级与提示级分开登记。"""
    issues: list[dict[str, Any]] = []
    for outcome in outcomes:
        for code in outcome.issue_codes:
            severity = (SEVERITY_BLOCKING if code in _BLOCKING_CODES
                        else SEVERITY_WARNING)
            issues.append({
                "code": code,
                "severity": severity,
                "scope": "execution",
                "subject": outcome.execution_id,
                "detail": _issue_detail(code, outcome),
            })
    for row in closure_rows:
        for code in row.issue_codes:
            severity = (SEVERITY_BLOCKING if code in _BLOCKING_CODES
                        else SEVERITY_WARNING)
            issues.append({
                "code": code,
                "severity": severity,
                "scope": "commitment",
                "subject": row.commitment_id,
                "detail": _issue_detail(code, None),
            })
    issues.sort(key=lambda entry: (
        SEVERITY_ORDER.get(entry["severity"], 9),
        entry["code"], entry["scope"], entry["subject"]))
    return issues


def _issue_detail(code: str, outcome: ExecutionOutcome | None) -> str:
    """问题代码 -> 可读说明（只描述事实，不给学术判断）。"""
    mapping: dict[str, str] = {
        CODE_NO_EXECUTION: "该承诺没有任何补充实验执行记录",
        CODE_PROTOCOL_REF_MISMATCH: "执行记录的协议引用与主实验协议不一致",
        CODE_PROTOCOL_PARAM_DIFF: "执行记录与主实验的协议参数存在差异",
        CODE_PROTOCOL_DIFF_UNDECLARED: "协议参数差异未显式声明差异项",
        CODE_PROTOCOL_DECL_INCOMPLETE: "协议差异声明缺少理由",
        CODE_ENV_DIFF: "执行记录与主实验的环境组件存在差异",
        CODE_ENV_DIFF_UNDECLARED: "环境差异未显式声明差异项",
        CODE_ENV_DECL_INCOMPLETE: "环境差异声明缺少理由",
        CODE_FAILURE_REASON_MISSING: "执行状态为失败但没有登记失败原因",
        CODE_INCOMPLETE_REASON_MISSING: "执行状态为未完成但没有登记说明",
        CODE_METRIC_SAMPLE_TOO_SMALL: "指标数据点少于可估计离散度的下限",
        CODE_EXECUTION_WITHOUT_COMMITMENT: "执行记录没有关联任何承诺",
        CODE_UNKNOWN_COMMITMENT_REF: "执行记录引用了承诺清单中不存在的编号",
    }
    base = mapping.get(code, code)
    if outcome is not None and code == CODE_PROTOCOL_DIFF_UNDECLARED:
        keys = "; ".join(item["key"] for item
                         in outcome.protocol_undeclared_differences)
        return f"{base}：{keys}"
    if outcome is not None and code == CODE_ENV_DIFF_UNDECLARED:
        keys = "; ".join(item["key"] for item
                         in outcome.environment_undeclared_differences)
        return f"{base}：{keys}"
    return base


def compute_summary(commitments: Sequence[Commitment],
                    executions: Sequence[ExecutionRecord],
                    outcomes: Sequence[ExecutionOutcome],
                    closure_rows: Sequence[ClosureRow],
                    issues: Sequence[Mapping[str, Any]],
                    aggregated: Mapping[str, Mapping[str, Any]]) \
        -> dict[str, Any]:
    """总账：承诺闭环率、执行状态分布、一致性达成率与失败率。"""
    commitment_total = len(commitments)
    execution_total = len(executions)
    status_counts = {key: 0 for key in EXECUTION_STATUS_ORDER}
    for execution in executions:
        status_counts[execution.status] = status_counts.get(execution.status, 0) + 1
    closure_counts = {key: 0 for key in CLOSURE_ORDER}
    for row in closure_rows:
        closure_counts[row.closure_state] = closure_counts.get(
            row.closure_state, 0) + 1
    closed_total = sum(1 for row in closure_rows
                       if row.closure_state != CLOSURE_OPEN)
    protocol_consistent = sum(1 for item in outcomes if item.protocol_consistent)
    environment_consistent = sum(1 for item in outcomes
                                 if item.environment_consistent)
    protocol_declared = sum(len(item.protocol_differences_declared)
                            for item in outcomes)
    environment_declared = sum(len(item.environment_differences_declared)
                               for item in outcomes)
    failed_total = status_counts.get(STATUS_FAILED, 0)
    incomplete_total = status_counts.get(STATUS_INCOMPLETE, 0)
    success_total = status_counts.get(STATUS_SUCCESS, 0)
    failed_ratio = _safe_ratio(failed_total, execution_total)
    blocking_count = sum(1 for item in issues
                         if item.get("severity") == SEVERITY_BLOCKING)
    warning_count = sum(1 for item in issues
                        if item.get("severity") == SEVERITY_WARNING)
    lower, upper, center = wilson_interval(closed_total, commitment_total)
    return {
        "commitment_total": commitment_total,
        "execution_total": execution_total,
        "closure_counts": dict(closure_counts),
        "closed_total": closed_total,
        "open_total": closure_counts.get(CLOSURE_OPEN, 0),
        "closure_ratio": _round(_safe_ratio(closed_total, commitment_total), 6),
        "closure_interval_lower": _round(lower, 6),
        "closure_interval_upper": _round(upper, 6),
        "closure_interval_center": _round(center, 6),
        "status_counts": dict(status_counts),
        "success_total": success_total,
        "failed_total": failed_total,
        "incomplete_total": incomplete_total,
        "failure_ratio": _round(failed_ratio, 6),
        "failure_interval_lower": _round(
            wilson_interval(failed_total, execution_total)[0], 6),
        "failure_interval_upper": _round(
            wilson_interval(failed_total, execution_total)[1], 6),
        "protocol_consistent_total": protocol_consistent,
        "protocol_consistency_ratio": _round(
            _safe_ratio(protocol_consistent, execution_total), 6),
        "protocol_declared_difference_total": protocol_declared,
        "environment_consistent_total": environment_consistent,
        "environment_consistency_ratio": _round(
            _safe_ratio(environment_consistent, execution_total), 6),
        "environment_declared_difference_total": environment_declared,
        "blocking_issue_total": blocking_count,
        "warning_issue_total": warning_count,
        "data_point_total": sum(item.data_point_total for item in outcomes),
        "aggregated_metrics": {key: dict(value)
                               for key, value in aggregated.items()},
    }

# ---------------------------------------------------------------------------
# 12. 执行台账：追加式哈希链与逐条复算
# ---------------------------------------------------------------------------


def build_ledger(executions: Sequence[ExecutionRecord],
                 outcomes: Sequence[ExecutionOutcome]) -> list[dict[str, Any]]:
    """按执行编号排序后逐条追加，形成可复算的哈希链。

    参与哈希的字段固定集合（协议指纹、环境指纹、记录摘要），因此任何对
    执行记录内容或状态的改动都会让链校验失败。
    """
    outcome_index = {item.execution_id: item for item in outcomes}
    ordered = sorted(executions, key=lambda item: normalize_key(item.execution_id))
    prev = ""
    entries: list[dict[str, Any]] = []
    for index, execution in enumerate(ordered, 1):
        outcome = outcome_index.get(execution.execution_id)
        entry = {
            "seq": index,
            "execution_id": execution.execution_id,
            "status": execution.status,
            "protocol_ref": execution.protocol_ref,
            "protocol_fingerprint": sha256_obj(
                flatten_mapping(execution.protocol_params)),
            "environment_fingerprint": sha256_obj(flatten_mapping(
                execution.environment_components)),
            "record_sha256": (sha256_obj(outcome.to_dict())
                              if outcome is not None
                              else sha256_obj(execution.to_dict())),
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
        files = sorted(path.name for path in view.files("*") if path.is_file())
    except (MissingInputError, FileNotFoundError, OSError):
        files = []
    return {
        "step": int(getattr(view, "num", 0)),
        "available": True,
        "artifact": _relative_to_root(_Path(view.path)),
        "files": files,
    }


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读取 093 承诺清单产物与 056 协议产物（可选）。

    上游不可用时**不得**据此推断内容，也不算本步失败——这里只如实登记
    「有没有、有什么、多大」，供人工判断。
    """
    summary: dict[str, Any] = {}
    for step, label in ((UPSTREAM_COMMITMENT, "093 承诺清单产物"),
                        (UPSTREAM_PROTOCOL, "056 实验协议产物")):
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
        summary[f"upstream_{step:03d}"] = {
            "step": step,
            "label": label,
            "available": True,
            "artifact": spec.artifact_rel,
            "path": _relative_to_root(path),
            "sha256": io.sha256_bytes(payload),
            "size_bytes": len(payload),
            "heading_total": sum(1 for line in text.splitlines()
                                 if line.startswith("#")),
            "detail": f"按字符计 {len(text)} 个字符",
            "reason": "",
        }
    return summary


def cross_check_upstream(summary: Mapping[str, Any],
                         commitment_total: int) -> dict[str, Any]:
    """把上游可用性与本步承诺数对照，输出可核对结论。"""
    commitment_entry = _as_mapping(summary.get(
        f"upstream_{UPSTREAM_COMMITMENT:03d}"))
    protocol_entry = _as_mapping(summary.get(
        f"upstream_{UPSTREAM_PROTOCOL:03d}"))
    commitment_available = _as_bool(commitment_entry.get("available"))
    protocol_available = _as_bool(protocol_entry.get("available"))
    verifiable = commitment_available or protocol_available
    if commitment_available and protocol_available:
        detail = ("已登记上游 093 与 056 的产物可用性、字节数与 SHA-256，"
                  "可用于人工对照")
    elif commitment_available:
        detail = "上游 093 可用、056 不可用：协议侧未做交叉核对"
    elif protocol_available:
        detail = "上游 056 可用、093 不可用：承诺侧未做交叉核对"
    else:
        detail = "上游 093 与 056 均不可用，未做对照（不据此判定缺失）"
    return {
        "commitment_upstream_available": commitment_available,
        "protocol_upstream_available": protocol_available,
        "verifiable": verifiable,
        "commitment_total": commitment_total,
        "detail": detail,
    }

# ---------------------------------------------------------------------------
# 14. 产物渲染（一）：承诺闭环表 CSV 与逐实验执行记录 JSON
# ---------------------------------------------------------------------------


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
            "priority": row.priority,
            "linked_execution_ids": "; ".join(row.linked_execution_ids),
            "execution_total": len(row.linked_execution_ids),
            "success_total": row.success_total,
            "failed_total": row.failed_total,
            "incomplete_total": row.incomplete_total,
            "closure_state": row.closure_state,
            "closure_label": CLOSURE_LABELS.get(row.closure_state, "未登记"),
            "issue_codes": "; ".join(row.issue_codes),
            "statement_chars": 0,
        })
    return rows


def render_execution_payload(execution: ExecutionRecord,
                             outcome: ExecutionOutcome) -> dict[str, Any]:
    """逐实验执行记录（JSON 载荷）：原始记录 + 判定结果。"""
    payload = execution.to_dict()
    payload["outcome"] = outcome.to_dict()
    payload["protocol_reference_matches_main"] = outcome.protocol_ref_matches
    payload["protocol_consistent"] = outcome.protocol_consistent
    payload["environment_consistent"] = outcome.environment_consistent
    payload["environment_fingerprint_matches_main"] = \
        outcome.environment_fingerprint_matches
    payload["issue_codes"] = list(outcome.issue_codes)
    payload["record_sha256"] = sha256_obj(payload)
    return payload


# ---------------------------------------------------------------------------
# 15. 产物渲染（二）：一致性核对报告 Markdown
# ---------------------------------------------------------------------------


def render_report(parsed: Mapping[str, Any],
                  commitments: Sequence[Commitment],
                  executions: Sequence[ExecutionRecord],
                  outcomes: Sequence[ExecutionOutcome],
                  closure_rows: Sequence[ClosureRow],
                  summary: Mapping[str, Any],
                  issues: Sequence[Mapping[str, Any]],
                  upstream: Mapping[str, Any],
                  ledger_check: Mapping[str, Any],
                  fingerprint: str,
                  generated_at: str,
                  data_origin: str) -> str:
    """渲染主产物：协议/环境一致性核对报告 + 承诺闭环 + 失败登记。"""
    spec = spec_of(STEP_NUM)
    main = _as_mapping(parsed.get("main"))
    main_protocol = main.get("protocol")
    main_environment = main.get("environment")
    protocol_ref = ""
    protocol_fingerprint = ""
    if isinstance(main_protocol, Mapping):
        protocol_ref = _as_text(main_protocol.get("protocol_ref"))
        protocol_fingerprint = _as_text(main_protocol.get("fingerprint"))
    env_fingerprint = ""
    env_component_count = 0
    if isinstance(main_environment, Mapping):
        env_fingerprint = _as_text(main_environment.get("fingerprint"))
        env_component_count = _as_int(
            main_environment.get("component_count"), 0)

    lines: list[str] = []
    lines.append(f"# {STEP_NUM:03d} 补充实验协议与环境一致性核对（{SLUG}）")
    lines.append("")
    lines.append(f"> 职责：{spec.duty}；输入：{spec.inputs}；"
                 f"输出：{spec.outputs}")
    lines.append(f"> 验收：{spec.acceptance}")
    lines.append("")
    lines.append("## 0. 口径与边界")
    lines.append("")
    lines.append(f"- 数据来源：{data_origin}；生成时间（UTC）：{generated_at}")
    lines.append(f"- 报告指纹（SHA-256）：{fingerprint}")
    lines.append(f"- 标记：`{COMMITMENT_CLOSURE_TAG}`")
    lines.append(f"- 标记：`{FAILURE_REPORTED_TAG}`")
    lines.append(f"- 标记：`{UPSTREAM_AVAILABILITY_TAG}`")
    lines.append("- 本程序不代跑实验、不生成任何实验读数：所有数值逐字来自"
                 "录入的执行记录，由数据点复算得到。")
    lines.append("- 失败与未完成的补充实验和成功实验同等登记、同等统计，"
                 "并单独给出失败率；失败绝不从汇总中过滤。")
    lines.append("- 协议与环境的一致性判定只回答「是否一致、差异是否已显式"
                 "声明」，不评价实验结论是否成立。")
    lines.append("")

    lines.append("### 0.1 输入概览")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["投稿编号", _as_text(parsed.get("submission_ref")) or "未记录"],
         ["审稿轮次", _as_text(parsed.get("review_round")) or "未记录"],
         ["承诺条数", summary.get("commitment_total", 0)],
         ["执行记录条数", summary.get("execution_total", 0)],
         ["主实验协议引用", protocol_ref or "未记录"],
         ["主实验协议指纹", protocol_fingerprint[:16] or "未记录"],
         ["主实验环境指纹", env_fingerprint[:16] or "未记录"],
         ["主实验环境组件数", env_component_count],
         ["闭环条数", summary.get("closed_total", 0)],
         ["失败条数", summary.get("failed_total", 0)],
         ["未完成条数", summary.get("incomplete_total", 0)]],
    ))
    lines.append("")

    lines.append("## 1. 承诺闭环表")
    lines.append("")
    lines.append("闭环口径：每条承诺都必须找到对应的补充实验执行记录；"
                 "执行成功、执行失败与未完成**同样算作有记录**；"
                 "一条记录都没有的承诺判为「未闭环」，单独列出，绝不丢弃。")
    lines.append("")
    lines.append(io.markdown_table(
        ["承诺编号", "对应意见", "承诺的实验", "协议引用", "关联执行",
         "成功", "失败", "未完成", "闭环状态"],
        [[row.commitment_id,
          row.comment_id or "未标注",
          row.requested_experiment or "未标注",
          row.protocol_ref or "未标注",
          "; ".join(row.linked_execution_ids) or "无",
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
                 f"{_as_float(summary.get('closure_interval_lower'), 0.0):.4f} ~ "
                 f"{_as_float(summary.get('closure_interval_upper'), 0.0):.4f}）")
    lines.append(f"- 未闭环承诺数：{summary.get('open_total', 0)}")
    lines.append("")

    lines.append("## 2. 协议一致性核对（同协议 056）")
    lines.append("")
    lines.append("核对口径：协议引用必须与主实验一致；协议参数逐键比对，"
                 "任何差异都必须**显式声明**（写明差异键与理由）；"
                 "未声明或声明缺理由即判不合格。")
    lines.append("")
    lines.append(io.markdown_table(
        ["执行编号", "实验名", "状态", "协议引用一致", "参数差异数",
         "已声明", "未声明", "协议判定"],
        [[outcome.execution_id,
          outcome.experiment_name or "未标注",
          outcome.status_label or outcome.status,
          "是" if outcome.protocol_ref_matches else "否",
          len(outcome.protocol_differences),
          len(outcome.protocol_differences_declared),
          len(outcome.protocol_undeclared_differences),
          "一致" if outcome.protocol_consistent else "不一致"]
         for outcome in outcomes],
    ))
    lines.append(f"- 协议一致率："
                 f"{_as_float(summary.get('protocol_consistency_ratio'), 0.0):.4f}"
                 f"（{summary.get('protocol_consistent_total', 0)}/"
                 f"{summary.get('execution_total', 0)}）")
    lines.append(f"- 已声明的协议差异项总数："
                 f"{summary.get('protocol_declared_difference_total', 0)}")
    lines.append("")
    declared_protocol_rows: list[list[str]] = []
    for outcome in outcomes:
        for item in outcome.protocol_differences_declared:
            declared_protocol_rows.append([
                outcome.execution_id, item["key"], item["kind"],
                _as_text(item["main_value"]), _as_text(item["other_value"]),
                item["reason"]])
    if declared_protocol_rows:
        lines.append("已声明的协议差异项：")
        lines.append("")
        lines.append(io.markdown_table(
            ["执行编号", "差异键", "差异类型", "主实验取值", "补充实验取值",
             "声明理由"], declared_protocol_rows))
        lines.append("")
    else:
        lines.append("本批没有已声明的协议差异项。")
        lines.append("")

    lines.append("## 3. 环境一致性核对")
    lines.append("")
    lines.append("核对口径：补充实验环境与主实验环境逐组件比对，"
                 "指纹不一致时必须**显式声明**差异组件与理由，"
                 "否则判「环境与主实验不一致且未声明差异」。")
    lines.append("")
    lines.append(io.markdown_table(
        ["执行编号", "状态", "环境指纹一致", "组件差异数", "已声明",
         "未声明", "环境判定"],
        [[outcome.execution_id,
          outcome.status_label or outcome.status,
          "是" if outcome.environment_fingerprint_matches else "否",
          len(outcome.environment_differences),
          len(outcome.environment_differences_declared),
          len(outcome.environment_undeclared_differences),
          "一致" if outcome.environment_consistent else "不一致"]
         for outcome in outcomes],
    ))
    lines.append(f"- 环境一致率："
                 f"{_as_float(summary.get('environment_consistency_ratio'), 0.0):.4f}"
                 f"（{summary.get('environment_consistent_total', 0)}/"
                 f"{summary.get('execution_total', 0)}）")
    lines.append(f"- 已声明的环境差异项总数："
                 f"{summary.get('environment_declared_difference_total', 0)}")
    lines.append("")
    declared_env_rows: list[list[str]] = []
    for outcome in outcomes:
        for item in outcome.environment_differences_declared:
            declared_env_rows.append([
                outcome.execution_id, item["key"], item["kind"],
                _as_text(item["main_value"]), _as_text(item["other_value"]),
                item["reason"]])
    if declared_env_rows:
        lines.append("已声明的环境差异项：")
        lines.append("")
        lines.append(io.markdown_table(
            ["执行编号", "差异键", "差异类型", "主实验取值", "补充实验取值",
             "声明理由"], declared_env_rows))
        lines.append("")
    else:
        lines.append("本批没有已声明的环境差异项。")
        lines.append("")

    lines.append("## 4. 逐实验执行记录")
    lines.append("")
    lines.append("每个补充实验一节：状态、协议与环境判定、指标复算结果。"
                 "失败与未完成的执行记录同样在此列出，不做任何过滤。")
    lines.append("")
    for position, outcome in enumerate(outcomes, 1):
        lines.append(f"### 4.{position} {outcome.execution_id}"
                     f"（{outcome.status_label or outcome.status}）")
        lines.append("")
        lines.append(f"- 实验名：{outcome.experiment_name or '未标注'}")
        lines.append(f"- 关联承诺："
                     f"{'; '.join(outcome.commitment_ids) or '未关联'}")
        lines.append(f"- 协议判定："
                     f"{'一致' if outcome.protocol_consistent else '不一致'}"
                     f"（引用一致="
                     f"{'是' if outcome.protocol_ref_matches else '否'}，"
                     f"差异 {len(outcome.protocol_differences)} 项，"
                     f"未声明 {len(outcome.protocol_undeclared_differences)} 项）")
        lines.append(f"- 环境判定："
                     f"{'一致' if outcome.environment_consistent else '不一致'}"
                     f"（指纹一致="
                     f"{'是' if outcome.environment_fingerprint_matches else '否'}，"
                     f"差异 {len(outcome.environment_differences)} 项，"
                     f"未声明 {len(outcome.environment_undeclared_differences)} 项）")
        if outcome.failure_reason:
            lines.append(f"- 失败/未完成原因（录入）：{outcome.failure_reason}")
        if outcome.issue_codes:
            lines.append("- 问题代码："
                         + "、".join(outcome.issue_codes))
        lines.append(f"- 数据点总数：{outcome.data_point_total}")
        if outcome.statistics:
            lines.append("")
            lines.append(io.markdown_table(
                ["指标", "点数", "均值", "样本标准差", "均值标准误", "中位数",
                 "最小", "最大", "bootstrap 区间下界", "bootstrap 区间上界",
                 "t 区间下界", "t 区间上界", "主实验基线均值", "与基线差值",
                 "t 统计量", "自由度", "双侧 p 值", "Cohen's d", "Hedges' g"],
                [[item.metric_name,
                  item.point_count,
                  f"{item.mean:.6g}",
                  f"{item.stdev:.6g}",
                  f"{item.standard_error:.6g}",
                  f"{item.median:.6g}",
                  f"{item.minimum:.6g}",
                  f"{item.maximum:.6g}",
                  f"{item.ci_lower:.6g}",
                  f"{item.ci_upper:.6g}",
                  f"{item.t_interval_lower:.6g}",
                  f"{item.t_interval_upper:.6g}",
                  (f"{item.baseline_mean:.6g}"
                   if item.baseline_available else "无基线"),
                  (f"{item.difference_from_baseline:.6g}"
                   if item.baseline_available else "无基线"),
                  (f"{item.t_statistic:.6g}"
                   if item.comparison_available else "不可比"),
                  (f"{item.degrees_freedom:.6g}"
                   if item.comparison_available else "不可比"),
                  (f"{item.p_value_two_sided:.6g}"
                   if item.comparison_available else "不可比"),
                  (f"{item.cohens_d:.6g}"
                   if item.comparison_available else "不可比"),
                  (f"{item.hedges_g:.6g}"
                   if item.comparison_available else "不可比")]
                 for item in outcome.statistics],
            ))
        else:
            lines.append("- 本条执行没有登记指标数据点，指标列不适用。")
        lines.append("")

    lines.append("## 5. 失败与未完成实验登记")
    lines.append("")
    lines.append("失败同样报告口径：失败与未完成的执行记录与成功记录"
                 "**同等入账**——同样的字段、同样的逐实验小节、"
                 "同样的指标复算、同样进入第 6 节汇总统计；"
                 "失败只额外计入失败率与失败原因清单。")
    lines.append("")
    failed_rows = [outcome for outcome in outcomes
                   if outcome.status in (STATUS_FAILED, STATUS_INCOMPLETE)]
    if failed_rows:
        lines.append(io.markdown_table(
            ["执行编号", "状态", "关联承诺", "失败原因（录入）", "数据点数",
             "问题代码"],
            [[outcome.execution_id,
              outcome.status_label or outcome.status,
              "; ".join(outcome.commitment_ids) or "未关联",
              outcome.failure_reason or "未登记原因",
              outcome.data_point_total,
              "; ".join(outcome.issue_codes) or "无"]
             for outcome in failed_rows],
        ))
    else:
        lines.append("本批没有失败或未完成的执行记录。")
        lines.append("")
    lines.append(f"- 执行记录总数：{summary.get('execution_total', 0)}")
    lines.append(f"- 成功：{summary.get('success_total', 0)}；"
                 f"失败：{summary.get('failed_total', 0)}；"
                 f"未完成：{summary.get('incomplete_total', 0)}")
    lines.append(f"- 失败率：{_as_float(summary.get('failure_ratio'), 0.0):.4f}"
                 f"（Wilson 95% 区间 "
                 f"{_as_float(summary.get('failure_interval_lower'), 0.0):.4f} ~ "
                 f"{_as_float(summary.get('failure_interval_upper'), 0.0):.4f}）")
    lines.append("")

    lines.append("## 6. 汇总统计")
    lines.append("")
    lines.append("汇总口径：同名指标的数据点先合并再整体复算；"
                 "**失败与未完成执行的数据点同样计入**合并口径。")
    lines.append("")
    aggregated = _as_mapping(summary.get("aggregated_metrics"))
    if aggregated:
        lines.append(io.markdown_table(
            ["指标", "合并点数", "均值", "样本标准差", "均值标准误", "中位数",
             "最小", "最大", "主实验基线均值", "与基线差值"],
            [[key,
              value.get("point_count", 0),
              f"{_as_float(value.get('mean'), 0.0):.6g}",
              f"{_as_float(value.get('stdev'), 0.0):.6g}",
              f"{_as_float(value.get('standard_error'), 0.0):.6g}",
              f"{_as_float(value.get('median'), 0.0):.6g}",
              f"{_as_float(value.get('minimum'), 0.0):.6g}",
              f"{_as_float(value.get('maximum'), 0.0):.6g}",
              (f"{_as_float(value.get('baseline_mean'), 0.0):.6g}"
               if _as_bool(value.get("baseline_available")) else "无基线"),
              (f"{_as_float(value.get('difference_from_baseline'), 0.0):.6g}"
               if _as_bool(value.get("baseline_available")) else "无基线")]
             for key, value in sorted(aggregated.items())],
        ))
    else:
        lines.append("本批没有可合并的指标数据点。")
        lines.append("")
    lines.append(f"- 状态分布："
                 + "；".join(
                     f"{EXECUTION_STATUS_LABELS.get(key, key)} "
                     f"{value}"
                     for key, value in sorted(
                         _as_mapping(summary.get("status_counts")).items())))
    lines.append(f"- 闭环状态分布："
                 + "；".join(
                     f"{CLOSURE_LABELS.get(key, key)} {value}"
                     for key, value in sorted(
                         _as_mapping(summary.get("closure_counts")).items())))
    lines.append(f"- 数据点总数：{summary.get('data_point_total', 0)}")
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

    lines.append("## 8. 执行台账与独立复核")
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

    lines.append("## 10. 复现与边界声明")
    lines.append("")
    lines.append("```bash")
    lines.append(f"python -m research_agent run {STEP_NUM} --selftest")
    lines.append(f"python {spec.import_path} --self-test")
    lines.append("```")
    lines.append("")
    lines.append("1. 本程序不代跑补充实验、不生成任何实验读数。")
    lines.append("2. 协议/环境一致性只核验「引用是否相同、差异是否已声明」，"
                 "不判断实验设计是否合理。")
    lines.append("3. 失败与未完成的实验和成功实验同等登记与统计，"
                 "不会因失败而从汇总中消失。")
    lines.append("4. 承诺未闭环（没有任何执行记录）会被明确列出，"
                 "程序不会替研究者补做实验。")
    lines.append("5. 上游 093 / 056 缺失时如实记为不可用，"
                 "不以任何方式推断其内容。")
    lines.append("6. 自检模式使用标注 SYNTHETIC 的材料，"
                 "其产物不是科研证据。")
    lines.append("")
    return "\n".join(lines)


def render_summary_payload(parsed: Mapping[str, Any],
                           commitments: Sequence[Commitment],
                           executions: Sequence[ExecutionRecord],
                           outcomes: Sequence[ExecutionOutcome],
                           closure_rows: Sequence[ClosureRow],
                           summary: Mapping[str, Any],
                           issues: Sequence[Mapping[str, Any]],
                           upstream: Mapping[str, Any],
                           ledger: Sequence[Mapping[str, Any]],
                           ledger_check: Mapping[str, Any],
                           fingerprint: str,
                           generated_at: str,
                           data_origin: str) -> dict[str, Any]:
    """结构化实验汇总（JSON 载荷）。"""
    spec = spec_of(STEP_NUM)
    main = _as_mapping(parsed.get("main"))
    main_protocol = main.get("protocol")
    main_environment = main.get("environment")
    protocol_payload = main_protocol.to_dict() \
        if isinstance(main_protocol, ExperimentProtocol) else {}
    environment_payload = main_environment.to_dict() \
        if isinstance(main_environment, EnvironmentRecord) else {}
    supplementary_environment = parsed.get("supplementary_environment")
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
        "reference_protocol_step": REFERENCE_PROTOCOL_STEP,
        "main_protocol": protocol_payload,
        "main_environment": environment_payload,
        "supplementary_environment": (
            supplementary_environment.to_dict()
            if isinstance(supplementary_environment, EnvironmentRecord)
            else {}),
        "commitments": [item.to_dict() for item in commitments],
        "executions": [item.to_dict() for item in executions],
        "outcomes": [item.to_dict() for item in outcomes],
        "closure": [item.to_dict() for item in closure_rows],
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
        "closure_order": list(CLOSURE_ORDER),
        "execution_status_order": list(EXECUTION_STATUS_ORDER),
        "disclaimers": [
            "本程序不代跑补充实验，所有实验读数逐字来自录入的执行记录。",
            "失败与未完成的实验和成功实验同等登记、同等统计，不做任何过滤。",
            "协议与环境一致性只核验引用与差异声明，不判断实验设计合理性。",
            "承诺未闭环会被明确列出，程序不替研究者补做实验。",
            "上游 093 / 056 不可用时如实标注，不以任何方式推断其内容。",
            "自检产物携带 SYNTHETIC 声明，不是科研证据。",
        ],
    }

# ---------------------------------------------------------------------------
# 16. 目录型产物：索引与独立复算
# ---------------------------------------------------------------------------


def build_index_records(paths: Sequence[_Path], base: _Path) \
        -> list[dict[str, Any]]:
    """为产物目录内每个真实文件计算 SHA-256 与字节数，生成索引记录。"""
    records: list[dict[str, Any]] = []
    for path in paths:
        if not path.is_file():
            raise SupplementConsistencyError(f"索引目标文件不存在：{path}")
        payload = path.read_bytes()
        suffix = path.suffix.lower()
        kind = {".md": "md", ".json": "json", ".csv": "csv",
                ".jsonl": "jsonl"}.get(suffix, "file")
        records.append({
            "path": str(path.relative_to(base)).replace("\\", "/"),
            "kind": kind,
            "sha256": io.sha256_bytes(payload),
            "size_bytes": len(payload),
        })
    return records


def collect_stale_artifacts(base: _Path,
                            keep: Sequence[_Path]) -> list[str]:
    """列出产物目录里不属于本次产出的历史残留文件（相对路径）。

    步骤重写后旧实现遗留的文件会留在同一目录里，既不在 ``_index.json``
    登记、也无法由数据点复算，会让「目录内每个文件都有 SHA-256」这条
    口径失真。这里只**识别**并如实登记，不擅自删除任何文件。
    """
    keep_resolved = {path.resolve() for path in keep}
    stale: list[str] = []
    if not base.is_dir():
        return stale
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        if path.name == "_index.json":
            continue
        if path.resolve() in keep_resolved:
            continue
        stale.append(str(path.relative_to(base)).replace("\\", "/"))
    return stale


def purge_stale_artifacts(base: _Path, keep: Sequence[_Path]) -> list[str]:
    """清理产物目录里本轮不再产出的历史残留文件，返回被清理的相对路径。

    清理范围严格限定在**本步骤自己的产物目录**内，且只动「本轮不会写
    出的文件」：这些文件是历史实现遗留的旧格式产物，既不在索引登记、
    也无法由录入数据点复算，留着会让「目录内每个文件都有 SHA-256」
    的口径失真。被清理的路径会如实写进核验产物，不静默丢弃。
    """
    removed: list[str] = []
    for relative in collect_stale_artifacts(base, keep):
        target = base / relative
        try:
            target.unlink()
        except OSError:
            continue
        removed.append(relative)
    return removed


def verify_index_hashes(records: Sequence[Mapping[str, Any]],
                        base: _Path) -> dict[str, Any]:
    """独立重算索引里每个文件的 SHA-256，确认与登记值一致。"""
    details: list[dict[str, Any]] = []
    for record in records:
        path = base / _as_text(record.get("path"))
        actual = io.sha256_file(path) if path.is_file() else ""
        details.append({
            "path": record.get("path"),
            "registered": record.get("sha256"),
            "actual": actual,
            "ok": bool(actual) and actual == _as_text(record.get("sha256")),
        })
    return {
        "files": details,
        "ok": bool(details) and all(row["ok"] for row in details),
        "file_count": len(details),
    }


# ---------------------------------------------------------------------------
# 17. 纯函数主流程：解析 -> 判定 -> 汇总 -> 台账 -> 复核
# ---------------------------------------------------------------------------


def build_config(raw_thresholds: Any) -> dict[str, Any]:
    """仅由输入阈值构造配置（纯函数，供自测直接调用）。"""
    config: dict[str, Any] = dict(DEFAULT_CONFIG)
    if isinstance(raw_thresholds, Mapping):
        for key in THRESHOLD_KEYS:
            if key in raw_thresholds and raw_thresholds[key] is not None:
                config[key] = raw_thresholds[key]
    min_points = _as_int(config.get("min_data_points_for_sd"), -1)
    if min_points < 1:
        raise SupplementSchemaError("min_data_points_for_sd 必须是 >= 1 的整数")
    config["min_data_points_for_sd"] = min_points
    significance = _as_float(config.get("significance_level"), -1.0)
    if not 0.0 < significance < 1.0:
        raise SupplementSchemaError("significance_level 必须落在 (0, 1) 区间")
    config["significance_level"] = significance
    coverage = _as_float(config.get("confidence_level"), -1.0)
    if not 0.0 < coverage < 1.0:
        raise SupplementSchemaError("confidence_level 必须落在 (0, 1) 区间")
    config["confidence_level"] = coverage
    return config


def effective_config(ctx: Any, raw_thresholds: Any) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config = build_config(raw_thresholds)
    for key in THRESHOLD_KEYS:
        override = ctx.config_value(CONFIG_KEYS[key], None)
        if override is None:
            continue
        if key == "min_data_points_for_sd":
            parsed = _as_int(override, -1)
            if parsed < 1:
                raise SupplementSchemaError(
                    "min_data_points_for_sd 必须是 >= 1 的整数")
            config[key] = parsed
        else:
            parsed_float = _as_float(override, -1.0)
            if not 0.0 < parsed_float < 1.0:
                raise SupplementSchemaError(
                    f"{key} 必须落在 (0, 1) 区间")
            config[key] = parsed_float
    return config


def build_bundle(parsed: Mapping[str, Any],
                 *,
                 config: Mapping[str, Any] | None = None,
                 upstream: Mapping[str, Any] | None = None,
                 generated_at: str = "",
                 data_origin: str = DATA_ORIGIN_REAL) -> dict[str, Any]:
    """把解析结果装配成补充实验核对结果（全部判定都在此完成）。

    同一输入 + 同一配置必然得到完全一致的结果（无文件 IO、无随机、无网络）。
    """
    cfg = dict(config) if config is not None else build_config({})
    commitments: list[Commitment] = list(parsed["commitments"])
    executions: list[ExecutionRecord] = list(parsed["executions"])
    main = _as_mapping(parsed.get("main"))
    main_protocol = main.get("protocol")
    main_environment = main.get("environment")
    baseline_metrics = _as_mapping(main.get("metrics"))
    supplementary_environment = parsed.get("supplementary_environment")

    if not isinstance(main_protocol, ExperimentProtocol):
        raise ProtocolRecordError("主实验协议未正确解析")
    if not isinstance(main_environment, EnvironmentRecord):
        raise EnvironmentRecordError("主实验环境记录未正确解析")
    if not isinstance(supplementary_environment, EnvironmentRecord):
        supplementary_environment = EnvironmentRecord()

    closure_rows = build_closure(commitments, executions)
    outcomes = build_execution_outcomes(
        executions, main_protocol, main_environment,
        supplementary_environment, baseline_metrics,
        [item.commitment_id for item in commitments],
        seed=int(cfg.get("seed", 0)) or 20261115,
        min_data_points=int(cfg.get("min_data_points_for_sd",
                                    MIN_DATA_POINTS_FOR_SD)),
        coverage=float(cfg.get("confidence_level", CONFIDENCE_LEVEL)))
    issues = collect_issues(outcomes, closure_rows)
    aggregated = aggregate_metrics(executions, baseline_metrics)
    summary = compute_summary(commitments, executions, outcomes,
                              closure_rows, issues, aggregated)
    ledger = build_ledger(executions, outcomes)
    ledger_check = verify_ledger(ledger)

    upstream_info = dict(upstream or {})
    upstream_info["cross_check"] = cross_check_upstream(upstream_info,
                                                       len(commitments))

    fingerprint = sha256_obj({
        "outcomes": [item.to_dict() for item in outcomes],
        "closure": [item.to_dict() for item in closure_rows],
        "summary": summary,
        "issues": issues,
        "ledger_head": ledger_check.get("head", ""),
    })
    return {
        "config": cfg,
        "parsed": parsed,
        "commitments": commitments,
        "executions": executions,
        "outcomes": outcomes,
        "closure": closure_rows,
        "issues": issues,
        "summary": summary,
        "aggregated": aggregated,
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
    if [item.to_dict() for item in fresh["outcomes"]] \
            != [item.to_dict() for item in reference["outcomes"]]:
        mismatches.append("逐条执行判定表与重算不一致")
    if [item.to_dict() for item in fresh["closure"]] \
            != [item.to_dict() for item in reference["closure"]]:
        mismatches.append("承诺闭环表与重算不一致")
    if fresh["summary"] != reference["summary"]:
        mismatches.append("汇总总账与重算不一致")
    if [dict(item) for item in fresh["issues"]] \
            != [dict(item) for item in reference["issues"]]:
        mismatches.append("问题清单与重算不一致")
    if fresh["ledger_check"].get("head") != \
            reference["ledger_check"].get("head"):
        mismatches.append("执行台账链头与重算不一致")
    if fresh["fingerprint"] != reference["fingerprint"]:
        mismatches.append("报告指纹与重算不一致")
    return {
        "ok": not mismatches,
        "checked_executions": len(fresh["outcomes"]),
        "checked_commitments": len(fresh["closure"]),
        "checked_ledger_entries": len(fresh["ledger"]),
        "mismatches": mismatches,
        "recomputed_head": fresh["ledger_check"].get("head", ""),
    }


# ---------------------------------------------------------------------------
# 18. 输入装载与上游读取（数据血缘入口）
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """读取 094_input.json（real: inputs/；selftest: selftest_inputs/）。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，"
            f"收到 {type(payload).__name__}")
    config = effective_config(ctx, payload.get("thresholds", {}))
    return {str(key): value for key, value in payload.items()}, config

# ---------------------------------------------------------------------------
# 19. 内嵌自测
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
        "submission_ref": "SYN-SUB-0094",
        "review_round": "SYN-ROUND-1",
        "thresholds": {
            "min_data_points_for_sd": 2,
            "significance_level": 0.05,
            "confidence_level": 0.95,
        },
        "commitments": [
            {
                "commitment_id": "CM-01",
                "comment_id": "C-01",
                "statement": "合成承诺一：按冻结协议补做受限条件下的对照实验。",
                "requested_experiment": "合成对照实验甲",
                "protocol_ref": "056",
                "environment_requirements": {"device_class": "合成-A"},
                "priority": "high",
            },
            {
                "commitment_id": "CM-02",
                "comment_id": "C-02",
                "statement": "合成承诺二：补做敏感度扫描并与主实验对齐。",
                "requested_experiment": "合成敏感度扫描乙",
                "protocol_ref": "056",
                "environment_requirements": {"device_class": "合成-A"},
                "priority": "high",
            },
            {
                "commitment_id": "CM-03",
                "comment_id": "C-03",
                "statement": "合成承诺三：补做第三组消融并核对稳定性。",
                "requested_experiment": "合成消融实验丙",
                "protocol_ref": "056",
                "environment_requirements": {"device_class": "合成-A"},
                "priority": "medium",
            },
            {
                "commitment_id": "CM-04",
                "comment_id": "C-04",
                "statement": "合成承诺四：补做长时程重复实验。",
                "requested_experiment": "合成重复实验丁",
                "protocol_ref": "056",
                "environment_requirements": {"device_class": "合成-A"},
                "priority": "medium",
            },
        ],
        "main_experiment": {
            "experiment_id": "SYN-MAIN-01",
            "protocol": {
                "protocol_ref": "056",
                "parameters": {
                    "rounds": 3,
                    "seed": 20261115,
                    "batch_size": 32,
                    "conditions": ["合成条件一", "合成条件二"],
                },
            },
            "environment": {
                "env_id": "SYN-ENV-MAIN",
                "components": {
                    "device_class": "合成-A",
                    "framework": "合成框架-1",
                    "os": "合成系统-1",
                },
            },
            "metrics": {
                "合成主指标": [0.71, 0.73, 0.72, 0.74, 0.70],
                "合成次指标": [1.2, 1.4, 1.3, 1.5, 1.1],
            },
        },
        "supplementary_environment": {
            "env_id": "SYN-ENV-SUPP",
            "components": {
                "device_class": "合成-A",
                "framework": "合成框架-1",
                "os": "合成系统-1",
            },
        },
        "executions": [
            {
                "execution_id": "SE-01",
                "commitment_ids": ["CM-01"],
                "experiment_name": "合成对照实验甲",
                "protocol_ref": "056",
                "protocol_params": {
                    "rounds": 3,
                    "seed": 20261115,
                    "batch_size": 32,
                    "conditions": ["合成条件一", "合成条件二"],
                },
                "environment_id": "SYN-ENV-SUPP",
                "status": "success",
                "metrics": {"合成主指标": [0.76, 0.78, 0.77]},
                "started_at": "2026-02-10T09:00:00+00:00",
                "finished_at": "2026-02-10T10:00:00+00:00",
                "operator": "synthetic-operator",
            },
            {
                "execution_id": "SE-02",
                "commitment_ids": ["CM-02"],
                "experiment_name": "合成敏感度扫描乙",
                "protocol_ref": "056",
                "protocol_params": {
                    "rounds": 3,
                    "seed": 20261115,
                    "batch_size": 32,
                    "conditions": ["合成条件一", "合成条件二"],
                },
                "environment_id": "SYN-ENV-SUPP",
                "status": "success",
                "metrics": {"合成主指标": [0.75, 0.79, 0.77, 0.78]},
                "started_at": "2026-02-11T09:00:00+00:00",
                "finished_at": "2026-02-11T10:30:00+00:00",
                "operator": "synthetic-operator",
            },
            {
                "execution_id": "SE-03",
                "commitment_ids": ["CM-03"],
                "experiment_name": "合成消融实验丙",
                "protocol_ref": "056",
                "protocol_params": {
                    "rounds": 3,
                    "seed": 20261115,
                    "batch_size": 32,
                    "conditions": ["合成条件一", "合成条件二"],
                },
                "environment_id": "SYN-ENV-SUPP",
                "status": "failed",
                "failure_reason": "合成失败原因：第二轮在受限条件下超出显存配额。",
                "metrics": {"合成主指标": [0.55]},
                "started_at": "2026-02-12T09:00:00+00:00",
                "finished_at": "2026-02-12T09:20:00+00:00",
                "operator": "synthetic-operator",
            },
            {
                "execution_id": "SE-04",
                "commitment_ids": ["CM-04"],
                "experiment_name": "合成重复实验丁",
                "protocol_ref": "056",
                "protocol_params": {
                    "rounds": 2,
                    "seed": 20261115,
                    "batch_size": 32,
                    "conditions": ["合成条件一", "合成条件二"],
                },
                "environment_id": "SYN-ENV-SUPP",
                "declared_protocol_diffs": [
                    {"key": "rounds",
                     "reason": "合成声明：长时程重复实验按缩减轮次执行。"},
                ],
                "status": "incomplete",
                "failure_reason": "合成未完成说明：受排期限制只完成了前一轮。",
                "metrics": {"合成主指标": [0.68, 0.69]},
                "started_at": "2026-02-13T09:00:00+00:00",
                "finished_at": "2026-02-13T11:00:00+00:00",
                "operator": "synthetic-operator",
            },
        ],
    }


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：文本与相似度内核（已知参考值）、数值内核（已知参考值）、枚举归一化、
    数据模型往返、协议一致性（一致/差异未声明/差异已声明）、环境一致性
    （一致/差异未声明/差异已声明）、承诺闭环（无记录/失败/未完成/正常）、
    失败不被过滤、指标复算（均值/标准差/与主实验差值）、台账哈希链、
    上游记录与产物渲染。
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
    cases.append(_case("text_length_counts_chars",
                       text_length("合成 承诺"), 5))
    cases.append(_case("text_length_strips_edges",
                       text_length("  合成承诺  "), 4))
    cases.append(_case("text_length_collapses_inner_space",
                       text_length("合成   承诺"), 5))
    cases.append(_case("flatten_mapping_nested",
                       flatten_mapping({"a": {"b": 1}}),
                       {"a.b": 1}))
    cases.append(_case("flatten_mapping_flat",
                       flatten_mapping({"a": 1, "b": 2}),
                       {"a": 1, "b": 2}))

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
    cases.append(_case("quantile_linear_one",
                       quantile_linear([1, 2, 3, 4], 1.0), 4.0))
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
    cases.append(_case("two_sided_p_at_critical",
                       _round(two_sided_p(2.228138852, 10), 6), 0.05))
    cases.append(_case("two_sided_p_zero", _round(two_sided_p(0.0, 10), 6), 1.0))
    cases.append(_case("two_sided_p_df1_at_critical",
                       _round(two_sided_p(12.7062047361747, 1), 6), 0.05))
    cases.append(_case("regularized_incomplete_beta_half",
                       _round(regularized_incomplete_beta(0.5, 0.5, 0.5), 6),
                       0.5))
    cases.append(_case("regularized_incomplete_beta_zero",
                       regularized_incomplete_beta(2.0, 3.0, 0.0), 0.0))
    cases.append(_case("regularized_incomplete_beta_one",
                       regularized_incomplete_beta(2.0, 3.0, 1.0), 1.0))
    cases.append(_case("wilson_interval_known_lower",
                       _round(wilson_interval(8, 10)[0], 4), 0.4902))
    cases.append(_case("wilson_interval_known_upper",
                       _round(wilson_interval(8, 10)[1], 4), 0.9433))
    cases.append(_case("wilson_interval_zero_total",
                       wilson_interval(0, 0), (0.0, 0.0, 0.0)))
    cases.append(_case("safe_ratio_zero_denominator", _safe_ratio(3, 0), 0.0))
    cases.append(_case("safe_ratio_known", _safe_ratio(3, 4), 0.75))
    cases.append(_case("cohens_d_identical_groups",
                       _round(cohens_d([1, 2, 3], [1, 2, 3]), 6), 0.0))
    cases.append(_case("hedges_g_zero_for_identical",
                       _round(hedges_g([1, 2, 3], [1, 2, 3]), 6), 0.0))
    cases.append(_case("welch_unavailable_for_single_point",
                       welch_t_test([1.0], [2.0, 3.0])["available"], False))
    cases.append(_case("bootstrap_reproducible",
                       bootstrap_ci([1.0, 2.0, 3.0, 4.0], seed=7)["lower"]
                       == bootstrap_ci([1.0, 2.0, 3.0, 4.0], seed=7)["lower"],
                       True))
    cases.append(_case("bootstrap_unavailable_for_single_point",
                       bootstrap_ci([1.0], seed=7)["available"], False))

    # ---- C. 枚举归一化 ----
    cases.append(_case("status_alias_success",
                       EXECUTION_STATUS_ALIASES[normalize_key("success")],
                       STATUS_SUCCESS))
    cases.append(_case("status_alias_failed",
                       EXECUTION_STATUS_ALIASES[normalize_key("失败")],
                       STATUS_FAILED))
    cases.append(_case("status_alias_incomplete",
                       EXECUTION_STATUS_ALIASES[normalize_key("partial")],
                       STATUS_INCOMPLETE))
    cases.append(_case("status_alias_unknown_absent",
                       "不存在" in EXECUTION_STATUS_ALIASES, False))
    cases.append(_case("status_label_known",
                       EXECUTION_STATUS_LABELS[STATUS_FAILED], "执行失败"))
    cases.append(_case("closure_label_known",
                       CLOSURE_LABELS[CLOSURE_OPEN],
                       "未闭环（没有任何执行记录）"))
    cases.append(_case("closure_order_has_four_states",
                       len(CLOSURE_ORDER), 4))
    cases.append(_case("execution_status_order_has_three",
                       len(EXECUTION_STATUS_ORDER), 3))
    cases.append(_case("reference_protocol_step_is_056",
                       f"{REFERENCE_PROTOCOL_STEP:03d}", "056"))
    cases.append(_case("artifact_dir_from_spec",
                       ARTIFACT_DIR, "094_supplementary"))
    cases.append(_case("spec_slug_matches",
                       spec_of(STEP_NUM).slug, SLUG))

    # ---- D. 数据模型往返 ----
    pack = _synthetic_pack()
    parsed = parse_input(pack)
    cases.append(_case("parse_commitment_count",
                       len(parsed["commitments"]), 4))
    cases.append(_case("parse_execution_count",
                       len(parsed["executions"]), 4))
    cases.append(_case("parse_synthetic_flag", parsed["synthetic"], True))
    cases.append(_case("parse_notice_kept", parsed["notice"], SELFTEST_NOTICE))
    cases.append(_case("commitment_roundtrip",
                       Commitment.from_dict(
                           parsed["commitments"][0].to_dict()).to_dict(),
                       parsed["commitments"][0].to_dict()))
    cases.append(_case("protocol_roundtrip",
                       ExperimentProtocol.from_dict(
                           parsed["main"]["protocol"].to_dict()).to_dict(),
                       parsed["main"]["protocol"].to_dict()))
    cases.append(_case("environment_roundtrip",
                       EnvironmentRecord.from_dict(
                           parsed["main"]["environment"].to_dict()).to_dict(),
                       parsed["main"]["environment"].to_dict()))
    cases.append(_case("execution_roundtrip",
                       ExecutionRecord.from_dict(
                           parsed["executions"][0].to_dict()).to_dict(),
                       parsed["executions"][0].to_dict()))
    cases.append(_case("metric_statistics_roundtrip",
                       MetricStatistics.from_dict(
                           MetricStatistics(metric_name="m",
                                           point_count=3).to_dict()).to_dict(),
                       MetricStatistics(metric_name="m", point_count=3).to_dict()))
    cases.append(_case("closure_row_roundtrip",
                       ClosureRow.from_dict(
                           ClosureRow(commitment_id="CM-01",
                                      closure_state=CLOSURE_SUCCESS
                                      ).to_dict()).to_dict(),
                       ClosureRow(commitment_id="CM-01",
                                  closure_state=CLOSURE_SUCCESS).to_dict()))
    cases.append(_case("execution_outcome_roundtrip",
                       ExecutionOutcome.from_dict(
                           ExecutionOutcome(execution_id="SE-01",
                                            status=STATUS_FAILED
                                            ).to_dict()).to_dict(),
                       ExecutionOutcome(execution_id="SE-01",
                                        status=STATUS_FAILED).to_dict()))

    # ---- E. 正常分支：全流程核对 ----
    bundle = build_bundle(parsed, generated_at="2026-02-14T00:00:00+00:00",
                          data_origin=DATA_ORIGIN_SELFTEST)
    outcomes = bundle["outcomes"]
    closure = bundle["closure"]
    summary = bundle["summary"]
    index = {item.execution_id: item for item in outcomes}
    closure_index = {item.commitment_id: item for item in closure}
    cases.append(_case("bundle_outcome_count", len(outcomes), 4))
    cases.append(_case("bundle_closure_count", len(closure), 4))
    cases.append(_case("bundle_execution_total",
                       summary["execution_total"], 4))
    cases.append(_case("bundle_commitment_total",
                       summary["commitment_total"], 4))
    cases.append(_case("bundle_closed_total", summary["closed_total"], 4))
    cases.append(_case("bundle_open_total", summary["open_total"], 0))
    cases.append(_case("bundle_closure_ratio_one",
                       summary["closure_ratio"], 1.0))
    cases.append(_case("bundle_status_counts",
                       summary["status_counts"],
                       {STATUS_SUCCESS: 2, STATUS_FAILED: 1,
                        STATUS_INCOMPLETE: 1}))
    cases.append(_case("bundle_failure_total", summary["failed_total"], 1))
    cases.append(_case("bundle_incomplete_total",
                       summary["incomplete_total"], 1))
    cases.append(_case("bundle_failure_ratio",
                       _round(summary["failure_ratio"], 6), 0.25))
    cases.append(_case("bundle_protocol_consistency_ratio",
                       summary["protocol_consistency_ratio"], 1.0))
    cases.append(_case("bundle_environment_consistency_ratio",
                       summary["environment_consistency_ratio"], 1.0))
    cases.append(_case("bundle_declared_protocol_diff_total",
                       summary["protocol_declared_difference_total"], 1))
    cases.append(_case("bundle_blocking_issue_zero",
                       summary["blocking_issue_total"], 0))
    cases.append(_case("bundle_closure_cm01_success",
                       closure_index["CM-01"].closure_state, CLOSURE_SUCCESS))
    cases.append(_case("bundle_closure_cm03_failure",
                       closure_index["CM-03"].closure_state,
                       CLOSURE_WITH_FAILURE))
    cases.append(_case("bundle_closure_cm04_incomplete",
                       closure_index["CM-04"].closure_state,
                       CLOSURE_WITH_INCOMPLETE))
    cases.append(_case("bundle_closure_cm03_failed_count",
                       closure_index["CM-03"].failed_total, 1))
    cases.append(_case("bundle_ledger_ok", bundle["ledger_check"]["ok"], True))
    cases.append(_case("bundle_ledger_length",
                       bundle["ledger_check"]["length"], 4))
    cases.append(_case("bundle_fingerprint_length",
                       len(bundle["fingerprint"]), 64))
    cases.append(_case("bundle_recompute_ok",
                       recompute_bundle(parsed, bundle["config"],
                                        bundle)["ok"], True))
    cases.append(_case("bundle_data_point_total",
                       summary["data_point_total"], 10))

    # ---- F. 失败不被过滤（失败同样报告） ----
    cases.append(_case("failed_execution_has_outcome",
                       index["SE-03"].status, STATUS_FAILED))
    cases.append(_case("failed_execution_keeps_failure_reason",
                       bool(index["SE-03"].failure_reason), True))
    cases.append(_case("failed_execution_keeps_metrics",
                       index["SE-03"].statistics[0].point_count, 1))
    cases.append(_case("failed_execution_counted_in_aggregate",
                       _as_mapping(summary["aggregated_metrics"])
                       .get("合成主指标", {}).get("point_count"), 10))
    cases.append(_case("failed_execution_present_in_summary_status",
                       summary["status_counts"][STATUS_FAILED], 1))
    cases.append(_case("incomplete_execution_counted_in_aggregate",
                       summary["status_counts"][STATUS_INCOMPLETE], 1))
    aggregated_mean = _as_mapping(summary["aggregated_metrics"])\
        .get("合成主指标", {}).get("mean", 0.0)
    manual_points = [0.76, 0.78, 0.77, 0.75, 0.79, 0.77, 0.78, 0.55,
                     0.68, 0.69]
    cases.append(_case("aggregate_mean_includes_failed_points",
                       _round(float(aggregated_mean), 6),
                       _round(mean(manual_points), 6)))
    cases.append(_case("aggregate_excludes_nothing",
                       _as_mapping(summary["aggregated_metrics"])
                       .get("合成主指标", {}).get("point_count"),
                       len(manual_points)))

    # ---- G. 承诺无执行记录（不允许静默丢弃） ----
    missing_pack = _deep_copy(pack)
    missing_pack["executions"] = [
        row for row in missing_pack["executions"]
        if row["execution_id"] != "SE-04"]
    missing = build_bundle(parse_input(missing_pack))
    missing_index = {item.commitment_id: item for item in missing["closure"]}
    cases.append(_case("commitment_without_execution_state",
                       missing_index["CM-04"].closure_state, CLOSURE_OPEN))
    cases.append(_case("commitment_without_execution_code",
                       CODE_NO_EXECUTION
                       in missing_index["CM-04"].issue_codes, True))
    cases.append(_case("commitment_without_execution_open_total",
                       missing["summary"]["open_total"], 1))
    cases.append(_case("commitment_without_execution_closure_ratio",
                       _round(missing["summary"]["closure_ratio"], 6),
                       0.75))
    cases.append(_case("commitment_without_execution_blocking",
                       missing["summary"]["blocking_issue_total"], 1))
    cases.append(_case("commitment_without_execution_still_listed",
                       len(missing["closure"]), 4))

    # ---- H. 协议差异未声明 ----
    undeclared_pack = _deep_copy(pack)
    for row in undeclared_pack["executions"]:
        if row["execution_id"] == "SE-04":
            row.pop("declared_protocol_diffs", None)
    undeclared = build_bundle(parse_input(undeclared_pack))
    undeclared_index = {item.execution_id: item
                        for item in undeclared["outcomes"]}
    cases.append(_case("protocol_diff_detected",
                       len(undeclared_index["SE-04"]
                           .protocol_differences), 1))
    cases.append(_case("protocol_diff_undeclared_code",
                       CODE_PROTOCOL_DIFF_UNDECLARED
                       in undeclared_index["SE-04"].issue_codes, True))
    cases.append(_case("protocol_not_consistent_when_undeclared",
                       undeclared_index["SE-04"].protocol_consistent, False))
    cases.append(_case("protocol_undeclared_difference_count",
                       len(undeclared_index["SE-04"]
                           .protocol_undeclared_differences), 1))
    cases.append(_case("protocol_diff_blocking_issue",
                       undeclared["summary"]["blocking_issue_total"], 1))

    # ---- I. 协议差异已声明（含理由） ----
    declared = index["SE-04"]
    cases.append(_case("protocol_declared_difference_recorded",
                       len(declared.protocol_differences_declared), 1))
    cases.append(_case("protocol_declared_difference_key",
                       declared.protocol_differences_declared[0]["key"],
                       "rounds"))
    cases.append(_case("protocol_declared_difference_has_reason",
                       bool(declared.protocol_differences_declared[0]["reason"]),
                       True))
    cases.append(_case("protocol_consistent_when_declared",
                       declared.protocol_consistent, True))

    # ---- J. 协议引用不一致 ----
    ref_pack = _deep_copy(pack)
    for row in ref_pack["executions"]:
        if row["execution_id"] == "SE-02":
            row["protocol_ref"] = "999"
    ref_bundle = build_bundle(parse_input(ref_pack))
    ref_index = {item.execution_id: item for item in ref_bundle["outcomes"]}
    cases.append(_case("protocol_ref_mismatch_detected",
                       ref_index["SE-02"].protocol_ref_matches, False))
    cases.append(_case("protocol_ref_mismatch_code",
                       CODE_PROTOCOL_REF_MISMATCH
                       in ref_index["SE-02"].issue_codes, True))
    cases.append(_case("protocol_ref_mismatch_blocking",
                       ref_bundle["summary"]["blocking_issue_total"], 1))

    # ---- K. 环境差异未声明 ----
    env_pack = _deep_copy(pack)
    env_pack["supplementary_environment"]["components"]["os"] = "合成系统-2"
    env_bundle = build_bundle(parse_input(env_pack))
    env_index = {item.execution_id: item for item in env_bundle["outcomes"]}
    cases.append(_case("env_diff_detected",
                       len(env_index["SE-01"].environment_differences), 1))
    cases.append(_case("env_diff_undeclared_code",
                       CODE_ENV_DIFF_UNDECLARED
                       in env_index["SE-01"].issue_codes, True))
    cases.append(_case("env_not_consistent_when_undeclared",
                       env_index["SE-01"].environment_consistent, False))
    cases.append(_case("env_fingerprint_mismatch",
                       env_index["SE-01"].environment_fingerprint_matches,
                       False))
    cases.append(_case("env_diff_blocking_issue",
                       env_bundle["summary"]["blocking_issue_total"], 4))

    # ---- L. 环境差异已声明（含理由） ----
    env_declared_pack = _deep_copy(pack)
    env_declared_pack["supplementary_environment"]["components"]["os"] = \
        "合成系统-2"
    for row in env_declared_pack["executions"]:
        row["declared_environment_diffs"] = [
            {"key": "os",
             "reason": "合成声明：补充实验在另一系统版本上执行。"}]
    env_declared = build_bundle(parse_input(env_declared_pack))
    env_declared_index = {item.execution_id: item
                          for item in env_declared["outcomes"]}
    cases.append(_case("env_diff_declared_recorded",
                       len(env_declared_index["SE-01"]
                           .environment_differences_declared), 1))
    cases.append(_case("env_diff_declared_has_reason",
                       bool(env_declared_index["SE-01"]
                            .environment_differences_declared[0]["reason"]),
                       True))
    cases.append(_case("env_consistent_when_declared",
                       env_declared_index["SE-01"].environment_consistent,
                       True))
    cases.append(_case("env_declared_no_blocking_issue",
                       env_declared["summary"]["blocking_issue_total"], 0))

    # ---- M. 指标复算（已知参考值） ----
    stat = index["SE-02"].statistics[0]
    cases.append(_case("metric_point_count", stat.point_count, 4))
    cases.append(_case("metric_mean_known",
                       _round(stat.mean, 6), 0.7725))
    cases.append(_case("metric_stdev_known",
                       _round(stat.stdev, 6), 0.017078))
    cases.append(_case("metric_standard_error_known",
                       _round(stat.standard_error, 6), 0.008539))
    cases.append(_case("metric_median_known",
                       _round(stat.median, 6), 0.775))
    cases.append(_case("metric_minimum_known",
                       _round(stat.minimum, 6), 0.75))
    cases.append(_case("metric_maximum_known",
                       _round(stat.maximum, 6), 0.79))
    cases.append(_case("metric_baseline_mean_known",
                       _round(stat.baseline_mean, 6), 0.72))
    cases.append(_case("metric_difference_from_baseline_known",
                       _round(stat.difference_from_baseline, 6), 0.0525))
    cases.append(_case("metric_comparison_available",
                       stat.comparison_available, True))
    cases.append(_case("metric_t_statistic_sign",
                       stat.t_statistic > 0, True))
    cases.append(_case("metric_p_value_in_range",
                       0.0 <= stat.p_value_two_sided <= 1.0, True))
    cases.append(_case("metric_ci_contains_mean",
                       stat.ci_lower <= stat.mean <= stat.ci_upper, True))
    cases.append(_case("metric_t_interval_contains_mean",
                       stat.t_interval_lower <= stat.mean
                       <= stat.t_interval_upper, True))
    cases.append(_case("metric_t_interval_recomputable",
                       _round(stat.t_interval_lower, 6),
                       _round(stat.mean - t_critical(3, 0.95)
                              * stat.standard_error, 6)))
    cases.append(_case("metric_t_interval_symmetric",
                       _round(stat.mean - stat.t_interval_lower, 6),
                       _round(stat.t_interval_upper - stat.mean, 6)))
    cases.append(_case("metric_cohens_d_positive",
                       stat.cohens_d > 0, True))
    cases.append(_case("metric_hedges_g_positive", stat.hedges_g > 0, True))
    single = compute_metric_statistics("m", [0.5], [], seed=1)
    cases.append(_case("metric_single_point_no_baseline",
                       single.baseline_available, False))
    cases.append(_case("metric_single_point_stdev_zero",
                       _round(single.stdev, 6), 0.0))

    # ---- N. 台账与篡改检测 ----
    ledger_rows = bundle["ledger"]
    cases.append(_case("ledger_row_count", len(ledger_rows), 4))
    cases.append(_case("ledger_seq_continuous",
                       [row["seq"] for row in ledger_rows],
                       list(range(1, 5))))
    cases.append(_case("ledger_chain_contiguous",
                       all(ledger_rows[index]["prev_hash"]
                           == ledger_rows[index - 1]["entry_hash"]
                           for index in range(1, len(ledger_rows))), True))
    tampered = _deep_copy(ledger_rows)
    tampered[0]["status"] = (
        STATUS_FAILED if tampered[0].get("status") == STATUS_SUCCESS
        else STATUS_SUCCESS)
    cases.append(_case("ledger_detects_tamper",
                       verify_ledger(tampered)["ok"], False))
    cases.append(_case("ledger_tamper_reports_mismatch",
                       len(verify_ledger(tampered)["mismatches"]) >= 1, True))
    cases.append(_case("ledger_untampered_ok",
                       verify_ledger(ledger_rows)["ok"], True))

    # ---- O. 上游记录 ----
    cross_absent = cross_check_upstream({}, 4)
    cases.append(_case("cross_unavailable_not_verifiable",
                       cross_absent["verifiable"], False))
    cross_present = cross_check_upstream({
        "upstream_093": {"available": True},
        "upstream_056": {"available": True},
    }, 4)
    cases.append(_case("cross_available_verifiable",
                       cross_present["verifiable"], True))
    cases.append(_case("cross_commitment_total",
                       cross_present["commitment_total"], 4))

    # ---- P. 产物渲染 ----
    markdown = render_report(
        parsed, bundle["commitments"], bundle["executions"], outcomes,
        closure, summary, bundle["issues"], bundle["upstream"],
        bundle["ledger_check"], bundle["fingerprint"],
        bundle["generated_at"], DATA_ORIGIN_SELFTEST)
    cases.append(_case("markdown_has_title",
                       "# 094 补充实验协议与环境一致性核对" in markdown, True))
    cases.append(_case("markdown_has_closure_section",
                       "承诺闭环表" in markdown, True))
    cases.append(_case("markdown_has_protocol_section",
                       "协议一致性核对" in markdown, True))
    cases.append(_case("markdown_has_environment_section",
                       "环境一致性核对" in markdown, True))
    cases.append(_case("markdown_has_failure_section",
                       "失败与未完成实验登记" in markdown, True))
    cases.append(_case("markdown_has_summary_section",
                       "汇总统计" in markdown, True))
    cases.append(_case("markdown_has_all_execution_ids",
                       all(str(item["execution_id"]) in markdown
                           for item in pack["executions"]), True))
    cases.append(_case("markdown_has_all_commitment_ids",
                       all(item["commitment_id"] in markdown
                           for item in pack["commitments"]), True))
    cases.append(_case("markdown_has_failure_tag",
                       FAILURE_REPORTED_TAG in markdown, True))
    cases.append(_case("markdown_has_closure_tag",
                       COMMITMENT_CLOSURE_TAG in markdown, True))
    cases.append(_case("markdown_has_upstream_tag",
                       UPSTREAM_AVAILABILITY_TAG in markdown, True))
    cases.append(_case("markdown_lists_failed_execution",
                       "SE-03" in markdown, True))
    cases.append(_case("markdown_free_of_reserved_markers",
                       bool(PLACEHOLDER_RE.search(markdown)), False))
    payload = render_summary_payload(
        parsed, bundle["commitments"], bundle["executions"], outcomes,
        closure, summary, bundle["issues"], bundle["upstream"],
        bundle["ledger"], bundle["ledger_check"], bundle["fingerprint"],
        bundle["generated_at"], DATA_ORIGIN_SELFTEST)
    cases.append(_case("json_outcome_rows",
                       len(payload["outcomes"]), 4))
    cases.append(_case("json_closure_rows",
                       len(payload["closure"]), 4))
    cases.append(_case("json_ledger_rows", len(payload["ledger"]), 4))
    cases.append(_case("json_has_disclaimers",
                       len(payload["disclaimers"]) >= 5, True))
    cases.append(_case("json_fingerprint_length",
                       len(payload["fingerprint"]), 64))
    cases.append(_case("json_reference_protocol_step",
                       payload["reference_protocol_step"], 56))
    closure_rows_csv = render_closure_rows(closure)
    cases.append(_case("closure_csv_row_count",
                       len(closure_rows_csv), 4))
    cases.append(_case("closure_csv_first_state",
                       closure_rows_csv[0]["closure_state"], CLOSURE_SUCCESS))
    cases.append(_case("closure_csv_failure_row_present",
                       any(row["closure_state"] == CLOSURE_WITH_FAILURE
                           for row in closure_rows_csv), True))
    execution_payload = render_execution_payload(
        bundle["executions"][2], index["SE-03"])
    cases.append(_case("execution_payload_keeps_status",
                       execution_payload["status"], STATUS_FAILED))
    cases.append(_case("execution_payload_has_record_hash",
                       len(execution_payload["record_sha256"]), 64))
    cases.append(_case("index_verify_empty_is_not_ok",
                       verify_index_hashes([], _Path("."))["ok"], False))
    cases.append(_expect_raises(
        "index_record_requires_existing_file", SupplementConsistencyError,
        lambda: build_index_records(
            [_Path("__不存在的产物文件__.md")], _Path("."))))
    cases.append(_case("index_verify_detects_wrong_hash",
                       verify_index_hashes(
                           [{"path": "__不存在的产物文件__.md",
                             "sha256": "0" * 64}], _Path("."))["ok"], False))

    # ---- Q. 输入不合规分支 ----
    dup_commitment = _deep_copy(pack)
    dup_commitment["commitments"][1]["commitment_id"] = "CM-01"
    cases.append(_expect_raises(
        "duplicate_commitment_id_raises", CommitmentIdentityError,
        lambda: parse_input(dup_commitment)))
    no_commitment_id = _deep_copy(pack)
    no_commitment_id["commitments"][0].pop("commitment_id")
    cases.append(_expect_raises(
        "missing_commitment_id_raises", CommitmentIdentityError,
        lambda: parse_input(no_commitment_id)))
    empty_statement = _deep_copy(pack)
    empty_statement["commitments"][0]["statement"] = ""
    cases.append(_expect_raises(
        "missing_commitment_statement_raises", SupplementSchemaError,
        lambda: parse_input(empty_statement)))
    empty_commitments = _deep_copy(pack)
    empty_commitments["commitments"] = []
    cases.append(_expect_raises(
        "empty_commitments_raises", SupplementSchemaError,
        lambda: parse_input(empty_commitments)))
    no_executions = _deep_copy(pack)
    no_executions.pop("executions")
    cases.append(_expect_raises(
        "missing_executions_raises", SupplementSchemaError,
        lambda: parse_input(no_executions)))
    dup_execution = _deep_copy(pack)
    dup_execution["executions"][1]["execution_id"] = "SE-01"
    cases.append(_expect_raises(
        "duplicate_execution_id_raises", CommitmentIdentityError,
        lambda: parse_input(dup_execution)))
    bad_status = _deep_copy(pack)
    bad_status["executions"][0]["status"] = "某种没定义的状态"
    cases.append(_expect_raises(
        "unknown_execution_status_raises", ExecutionRecordError,
        lambda: parse_input(bad_status)))
    bad_metric = _deep_copy(pack)
    bad_metric["executions"][0]["metrics"] = {"合成主指标": ["不是数"]}
    cases.append(_expect_raises(
        "non_numeric_data_point_raises", ExecutionRecordError,
        lambda: parse_input(bad_metric)))
    no_main = _deep_copy(pack)
    no_main.pop("main_experiment")
    cases.append(_expect_raises(
        "missing_main_experiment_raises", SupplementSchemaError,
        lambda: parse_input(no_main)))
    bad_root = _deep_copy(pack)
    cases.append(_expect_raises(
        "non_mapping_root_raises", SupplementSchemaError,
        lambda: parse_input([1, 2, 3])))
    bad_threshold = _deep_copy(pack)
    bad_threshold["thresholds"] = {"min_data_points_for_sd": 0}
    cases.append(_expect_raises(
        "invalid_min_points_raises", SupplementSchemaError,
        lambda: build_config(bad_threshold["thresholds"])))
    bad_coverage = _deep_copy(pack)
    bad_coverage["thresholds"] = {"confidence_level": 1.5}
    cases.append(_expect_raises(
        "invalid_coverage_raises", SupplementSchemaError,
        lambda: build_config(bad_coverage["thresholds"])))
    unknown_commitment_ref = _deep_copy(pack)
    unknown_commitment_ref["executions"][0]["commitment_ids"] = ["CM-99"]
    ref_bundle = build_bundle(parse_input(unknown_commitment_ref))
    ref_outcome = {item.execution_id: item
                   for item in ref_bundle["outcomes"]}["SE-01"]
    cases.append(_case("unknown_commitment_ref_code",
                       CODE_UNKNOWN_COMMITMENT_REF
                       in ref_outcome.issue_codes, True))
    return cases

# ---------------------------------------------------------------------------
# 20. 步骤类
# ---------------------------------------------------------------------------


class Step094(Step):
    """094 supplementary_experiments：补做实验的协议/环境一致性核对与失败登记。

    requires_human = True：补充实验由研究者执行、失败原因由研究者如实填写；
    本步骤只做承诺闭环核对、协议与环境一致性判定、指标复算与失败登记，
    不代替研究者跑实验、不代替研究者判断结论是否成立。
    """

    SPEC_NUM = 94  # 与 steps_data.py 的 num=94 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把 093 的承诺清单转成可复算的补做实验核对：每条承诺都必须找到对应的"
        "补充实验执行记录，没有记录的承诺判为未闭环并明确列出（不静默丢弃）；"
        "逐条核对补充实验与主实验是否同协议（引用一致 + 协议参数逐键比对，"
        "任何差异都必须显式声明并写明理由，否则判不合格）；逐组件核对环境"
        "指纹，不一致时必须声明差异组件与理由；失败与未完成的执行记录和成功"
        "记录同等登记、同等进入汇总统计与逐实验产物，并单独给出失败率与失败"
        "原因清单；每个指标的 n、均值、样本标准差、均值标准误、与主实验基线"
        "的差值、Welch t 检验与效应量全部由原始数据点复算。产物为目录型："
        "一致性核对报告、实验汇总 JSON、承诺闭环表 CSV、逐实验执行记录与"
        "带 SHA-256 的 _index.json。本步不代跑实验、不伪造读数、不隐藏失败。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.parsed: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.bundle: dict[str, Any] = {}
        self.upstream: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []
        self.index_check: dict[str, Any] = {}
        self.recomputed: dict[str, Any] = {}
        self.removed_stale: list[str] = []

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        """装载 → 判定 → 写产物。"""
        self.ctx.event("load_input", name=INPUT_NAME, requires_human=True,
                       upstreams=[UPSTREAM_COMMITMENT, UPSTREAM_PROTOCOL])
        payload, self.config = load_input(self.ctx)
        self.parsed = parse_input(payload)
        self.upstream = read_upstream(self.ctx)
        self.upstream["cross_check"] = cross_check_upstream(
            self.upstream, len(self.parsed["commitments"]))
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
            raise SupplementConsistencyError(
                "补充实验核对结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []

        # 目录型产物：先写子文件，再写索引（索引记录每个文件的 SHA-256）
        for execution, outcome in zip(bundle["executions"], bundle["outcomes"]):
            written.append(store.write_json(
                f"{ARTIFACT_EXEC_DIR}/{execution.execution_id}.json",
                render_execution_payload(execution, outcome)))
        written.append(store.write_csv(
            ARTIFACT_CLOSURE_CSV, render_closure_rows(bundle["closure"]),
            CLOSURE_CSV_FIELDS))
        written.append(store.write_jsonl(
            ARTIFACT_LEDGER, [dict(item) for item in bundle["ledger"]]))
        written.append(store.write_json(
            ARTIFACT_SUMMARY,
            render_summary_payload(
                bundle["parsed"], bundle["commitments"], bundle["executions"],
                bundle["outcomes"], bundle["closure"], bundle["summary"],
                bundle["issues"], bundle["upstream"], bundle["ledger"],
                bundle["ledger_check"], bundle["fingerprint"],
                bundle["generated_at"], bundle["data_origin"])))
        written.append(store.write_text(
            ARTIFACT_REPORT,
            render_report(
                bundle["parsed"], bundle["commitments"], bundle["executions"],
                bundle["outcomes"], bundle["closure"], bundle["summary"],
                bundle["issues"], bundle["upstream"], bundle["ledger_check"],
                bundle["fingerprint"], bundle["generated_at"],
                bundle["data_origin"])))

        base = store.resolve(ARTIFACT_DIR)
        index_targets = [path for path in written
                         if path.is_file() and path.is_relative_to(base)]
        # 幂等清理：本轮不再产出的历史残留（旧实现遗留格式）会让
        # 「目录内每个文件都有 SHA-256」失真，先清掉再登记索引。
        self.removed_stale = purge_stale_artifacts(base, index_targets)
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
                                        self.recomputed, self.index_check,
                                        self.removed_stale)))

        summary = bundle["summary"]
        return self.ctx.result(
            artifacts=written,
            metrics={
                "commitment_total": summary["commitment_total"],
                "execution_total": summary["execution_total"],
                "closed_total": summary["closed_total"],
                "open_total": summary["open_total"],
                "closure_ratio": summary["closure_ratio"],
                "success_total": summary["success_total"],
                "failed_total": summary["failed_total"],
                "incomplete_total": summary["incomplete_total"],
                "failure_ratio": summary["failure_ratio"],
                "protocol_consistent_total":
                    summary["protocol_consistent_total"],
                "protocol_consistency_ratio":
                    summary["protocol_consistency_ratio"],
                "protocol_declared_difference_total":
                    summary["protocol_declared_difference_total"],
                "environment_consistent_total":
                    summary["environment_consistent_total"],
                "environment_consistency_ratio":
                    summary["environment_consistency_ratio"],
                "environment_declared_difference_total":
                    summary["environment_declared_difference_total"],
                "blocking_issue_total": summary["blocking_issue_total"],
                "warning_issue_total": summary["warning_issue_total"],
                "data_point_total": summary["data_point_total"],
                "index_hash_ok": self.index_check.get("ok", False),
                "index_file_count": self.index_check.get("file_count", 0),
                "upstream_commitment_available": bool(
                    _as_mapping(self.upstream.get(
                        f"upstream_{UPSTREAM_COMMITMENT:03d}")).get(
                            "available")),
                "upstream_protocol_available": bool(
                    _as_mapping(self.upstream.get(
                        f"upstream_{UPSTREAM_PROTOCOL:03d}")).get(
                            "available")),
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
                "fingerprint": bundle["fingerprint"],
            },
            note=("补充实验只做承诺闭环核对、协议/环境一致性判定、指标复算与"
                  "失败登记：没有代替研究者跑实验、没有伪造实验读数、"
                  "没有隐藏失败；每条执行记录的状态、一致性判定与统计量均可"
                  "由录入的数据点逐条复算。"),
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
        payload = self._read_json(ARTIFACT_SUMMARY)
        markdown = self._read_text(ARTIFACT_REPORT)
        stored_rows = [_as_mapping(item) for item
                       in _as_sequence(payload.get("outcomes"))]
        fresh = build_bundle(bundle["parsed"], config=bundle["config"])
        recomputed_ids = [item.execution_id for item in fresh["outcomes"]]
        stored_ids = [item.get("execution_id") for item in stored_rows]
        report["checks"].append({
            "name": "outcome_table_matches",
            "ok": recomputed_ids == stored_ids,
            "detail": ("从产物读回的判定表行序与重新计算一致"
                       if recomputed_ids == stored_ids
                       else "判定表行序与重新计算不一致"),
        })
        stored_summary = _as_mapping(payload.get("summary"))
        recomputed_closure = fresh["summary"]["closure_ratio"]
        closure_ok = abs(_as_float(stored_summary.get("closure_ratio"), -1.0)
                         - recomputed_closure) <= 1e-9
        report["checks"].append({
            "name": "closure_ratio_matches",
            "ok": closure_ok,
            "detail": (f"复算闭环率 {recomputed_closure}，"
                       f"产物记录 {stored_summary.get('closure_ratio')}"),
        })
        recomputed_failure = fresh["summary"]["failure_ratio"]
        failure_ok = abs(_as_float(stored_summary.get("failure_ratio"), -1.0)
                          - recomputed_failure) <= 1e-9
        report["checks"].append({
            "name": "failure_ratio_matches",
            "ok": failure_ok,
            "detail": (f"复算失败率 {recomputed_failure}，"
                       f"产物记录 {stored_summary.get('failure_ratio')}"),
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
            "name": "markdown_carries_failure_tag",
            "ok": FAILURE_REPORTED_TAG in markdown,
            "detail": "主产物含失败同样报告标记",
        })
        closure_csv = self._read_csv(ARTIFACT_CLOSURE_CSV)
        report["checks"].append({
            "name": "closure_csv_row_count",
            "ok": len(closure_csv) == len(bundle["closure"]),
            "detail": (f"承诺闭环表 {len(closure_csv)} 行 / 承诺 "
                       f"{len(bundle['closure'])} 条"),
        })
        report["consistent"] = all(item["ok"] for item in report["checks"])
        report["closure_ratio"] = recomputed_closure
        report["failure_ratio"] = recomputed_failure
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
                          detail="补充实验核对结果未生成，无法核对产物",
                          evidence=ARTIFACT_REPORT)]
        payload = self._read_json(ARTIFACT_SUMMARY)
        markdown = self._read_text(ARTIFACT_REPORT)
        outcomes = bundle["outcomes"]
        closure = bundle["closure"]
        summary = bundle["summary"]
        checks: list[Check] = []

        # 1. 目录型产物存在且含 _index.json 与至少两个真实文件
        package_dir = self.store.resolve(ARTIFACT_DIR)
        package_files = [path for path in package_dir.rglob("*")
                         if path.is_file() and path.name != "_index.json"]
        checks.append(Check(
            name="artifact_directory_with_index",
            passed=(package_dir.is_dir()
                    and (package_dir / "_index.json").is_file()
                    and len(package_files) >= 2),
            detail=(f"目录型产物 {ARTIFACT_DIR} 内真实文件 {len(package_files)} 个，"
                    f"_index.json 存在="
                    f"{(package_dir / '_index.json').is_file()}"),
            evidence=ARTIFACT_DIR))

        # 2. 索引里每个文件的 SHA-256 都能由磁盘字节独立复算
        index_check = verify_index_hashes(
            [_as_mapping(item) for item
             in _as_sequence(self._read_json(ARTIFACT_INDEX).get("files"))],
            package_dir)
        checks.append(Check(
            name="index_sha256_recomputable",
            passed=bool(index_check.get("ok")),
            detail=(f"索引登记 {index_check.get('file_count')} 个文件，"
                    f"逐个重算 SHA-256 一致={index_check.get('ok')}"),
            evidence=ARTIFACT_INDEX))

        # 3. 产物目录内每个真实文件都被索引覆盖（无未登记的孤儿文件）
        indexed_paths = {
            _as_text(item.get("path"))
            for item in _as_sequence(self._read_json(ARTIFACT_INDEX).get("files"))
        }
        on_disk = {
            str(path.relative_to(package_dir)).replace("\\", "/")
            for path in package_files
        }
        uncovered = sorted(on_disk - indexed_paths)
        checks.append(Check(
            name="every_artifact_file_covered_by_index",
            passed=(not uncovered and bool(on_disk)),
            detail=(f"目录内真实文件 {len(on_disk)} 个，索引登记 "
                    f"{len(indexed_paths)} 个，未登记 {uncovered}"),
            evidence=ARTIFACT_INDEX))

        # 4. 每条承诺都在闭环表中出现（没有承诺被静默丢弃）
        stored_closure = [_as_mapping(item) for item
                          in _as_sequence(payload.get("closure"))]
        stored_ids = [item.get("commitment_id") for item in stored_closure]
        expected_ids = [item.commitment_id for item in bundle["commitments"]]
        checks.append(Check(
            name="every_commitment_appears_in_closure",
            passed=(stored_ids == expected_ids
                    and len(stored_closure) == len(expected_ids)
                    and bool(expected_ids)),
            detail=(f"承诺 {len(expected_ids)} 条，闭环表登记 "
                    f"{len(stored_closure)} 条，缺失 "
                    f"{[cid for cid in expected_ids if cid not in stored_ids]}"),
            evidence=ARTIFACT_CLOSURE_CSV))

        # 4. 闭环状态与复算一致（无记录 / 失败 / 未完成分别归类）
        recomputed_closure = {row.commitment_id: row.closure_state
                              for row in bundle["closure"]}
        closure_mismatch = [
            item.get("commitment_id") for item in stored_closure
            if recomputed_closure.get(_as_text(item.get("commitment_id")))
            != item.get("closure_state")]
        checks.append(Check(
            name="closure_state_matches_recomputation",
            passed=(not closure_mismatch and bool(stored_closure)),
            detail=(f"闭环表 {len(stored_closure)} 行，状态与复算不一致 "
                    f"{closure_mismatch}"),
            evidence=ARTIFACT_CLOSURE_CSV))

        # 5. 每条执行记录都出现在判定表里（含失败与未完成）
        stored_outcomes = [_as_mapping(item) for item
                           in _as_sequence(payload.get("outcomes"))]
        stored_execution_ids = [item.get("execution_id")
                                for item in stored_outcomes]
        expected_execution_ids = [item.execution_id
                                  for item in bundle["executions"]]
        checks.append(Check(
            name="every_execution_recorded_including_failures",
            passed=(stored_execution_ids == expected_execution_ids
                    and bool(expected_execution_ids)),
            detail=(f"执行记录 {len(expected_execution_ids)} 条，"
                    f"判定表登记 {len(stored_outcomes)} 条；"
                    f"其中失败 {summary.get('failed_total', 0)} 条、"
                    f"未完成 {summary.get('incomplete_total', 0)} 条"),
            evidence=ARTIFACT_SUMMARY))

        # 6. 失败与未完成的条数与录入记录一致（未被过滤）
        input_failed = sum(1 for item in bundle["executions"]
                           if item.status == STATUS_FAILED)
        input_incomplete = sum(1 for item in bundle["executions"]
                               if item.status == STATUS_INCOMPLETE)
        stored_failed = sum(1 for item in stored_outcomes
                            if item.get("status") == STATUS_FAILED)
        stored_incomplete = sum(1 for item in stored_outcomes
                                if item.get("status") == STATUS_INCOMPLETE)
        checks.append(Check(
            name="failed_and_incomplete_counts_match_input",
            passed=(stored_failed == input_failed
                    and stored_incomplete == input_incomplete),
            detail=(f"录入失败 {input_failed} / 未完成 {input_incomplete}；"
                    f"产物登记失败 {stored_failed} / 未完成 {stored_incomplete}"),
            evidence=ARTIFACT_SUMMARY))

        # 7. 失败率可由产物复算，且失败实验仍在汇总统计口径内
        recomputed_failure = _safe_ratio(input_failed, len(bundle["executions"]))
        stored_failure_ratio = _as_float(summary.get("failure_ratio"), -1.0)
        checks.append(Check(
            name="failure_ratio_recomputable",
            passed=(abs(stored_failure_ratio - recomputed_failure) <= 1e-9
                    and stored_failure_ratio >= 0.0),
            detail=(f"复算失败率 {recomputed_failure:.6f}，"
                    f"产物记录 {stored_failure_ratio}"),
            evidence=ARTIFACT_SUMMARY))

        # 8. 协议一致性：引用一致 + 差异已声明
        protocol_bad = [item.execution_id for item in outcomes
                        if not item.protocol_ref_matches
                        or item.protocol_undeclared_differences]
        checks.append(Check(
            name="protocol_consistency_verified",
            passed=(not protocol_bad and bool(outcomes)),
            detail=(f"执行记录 {len(outcomes)} 条，协议引用不一致或差异未声明 "
                    f"{protocol_bad}；已声明差异项 "
                    f"{summary.get('protocol_declared_difference_total', 0)} 个"),
            evidence=ARTIFACT_SUMMARY))

        # 9. 环境一致性：指纹一致或差异已声明
        environment_bad = [item.execution_id for item in outcomes
                           if item.environment_undeclared_differences]
        checks.append(Check(
            name="environment_consistency_or_declared_difference",
            passed=(not environment_bad and bool(outcomes)),
            detail=(f"环境差异未声明的执行记录 {environment_bad}；"
                    f"已声明环境差异项 "
                    f"{summary.get('environment_declared_difference_total', 0)} 个"),
            evidence=ARTIFACT_SUMMARY))

        # 10. 指标复算：产物里的均值与数据点复算结果一致
        metric_mismatch: list[str] = []
        for outcome in outcomes:
            for statistic in outcome.statistics:
                stored_statistic = next(
                    (item for item in stored_outcomes
                     if item.get("execution_id") == outcome.execution_id),
                    {})
                if not stored_statistic:
                    metric_mismatch.append(outcome.execution_id)
                    break
                stored_stats = [_as_mapping(item) for item
                                in _as_sequence(stored_statistic.get(
                                    "statistics"))]
                match = next(
                    (item for item in stored_stats
                     if item.get("metric_name") == statistic.metric_name),
                    None)
                if match is None or abs(
                        _as_float(match.get("mean"), -999.0)
                        - statistic.mean) > 1e-9:
                    metric_mismatch.append(
                        f"{outcome.execution_id}:{statistic.metric_name}")
        checks.append(Check(
            name="metric_statistics_recomputed_from_data_points",
            passed=(not metric_mismatch and bool(outcomes)),
            detail=(f"指标统计量复算不一致的条目 {metric_mismatch}；"
                    f"数据点总数 {summary.get('data_point_total', 0)}"),
            evidence=ARTIFACT_SUMMARY))

        # 11. 与主实验的差值可复算
        delta_mismatch: list[str] = []
        for outcome in outcomes:
            for statistic in outcome.statistics:
                if not statistic.baseline_available:
                    continue
                expected_delta = _round(statistic.mean - statistic.baseline_mean,
                                        6)
                if abs(statistic.difference_from_baseline
                       - expected_delta) > 1e-9:
                    delta_mismatch.append(
                        f"{outcome.execution_id}:{statistic.metric_name}")
        checks.append(Check(
            name="difference_from_main_baseline_recomputable",
            passed=(not delta_mismatch),
            detail=f"与主实验基线差值复算不一致的条目 {delta_mismatch}",
            evidence=ARTIFACT_SUMMARY))

        # 12. 汇总统计里的合并点数等于所有执行记录的数据点之和
        expected_points = sum(len(values)
                              for item in bundle["executions"]
                              for values in item.metrics.values())
        stored_points = _as_int(summary.get("data_point_total"), -1)
        checks.append(Check(
            name="aggregated_data_point_total_matches_records",
            passed=(stored_points == expected_points
                    and expected_points > 0),
            detail=(f"录入数据点合计 {expected_points}，"
                    f"产物汇总记 {stored_points}"),
            evidence=ARTIFACT_SUMMARY))

        # 13. 逐实验产物文件与执行记录一一对应
        execution_files = self._read_json(
            f"{ARTIFACT_EXEC_DIR}/{bundle['executions'][0].execution_id}.json") \
            if bundle["executions"] else {}
        checks.append(Check(
            name="per_execution_files_match_records",
            passed=(bool(execution_files)
                    and len(execution_files) > 0
                    and all(
                        (self.store.resolve(
                            f"{ARTIFACT_EXEC_DIR}/{item.execution_id}.json")
                         ).is_file()
                        for item in bundle["executions"])),
            detail=(f"逐实验执行记录文件 {len(bundle['executions'])} 个，"
                    f"首个文件记录状态 "
                    f"{execution_files.get('status', '未读取')}"),
            evidence=ARTIFACT_EXEC_DIR))

        # 14. 失败实验在逐实验文件里保留状态与失败原因
        failed_outcomes = [item for item in outcomes
                           if item.status in (STATUS_FAILED, STATUS_INCOMPLETE)]
        failed_files_ok = True
        for outcome in failed_outcomes:
            data = self._read_json(
                f"{ARTIFACT_EXEC_DIR}/{outcome.execution_id}.json")
            if data.get("status") != outcome.status:
                failed_files_ok = False
            if not _as_text(data.get("failure_reason")):
                failed_files_ok = False
        checks.append(Check(
            name="failed_experiments_keep_status_and_reason",
            passed=(failed_files_ok),
            detail=(f"失败/未完成执行 {len(failed_outcomes)} 条，"
                    f"逐实验文件保留状态与原因={failed_files_ok}"),
            evidence=ARTIFACT_EXEC_DIR))

        # 15. 失败实验在报告中同样列出（不被过滤出汇总）
        failed_listed = all(item.execution_id in markdown
                            for item in failed_outcomes)
        checks.append(Check(
            name="failed_experiments_present_in_report",
            passed=(failed_listed
                    and FAILURE_REPORTED_TAG in markdown
                    and "失败与未完成实验登记" in markdown),
            detail=(f"失败/未完成执行 {len(failed_outcomes)} 条全部出现在报告中="
                    f"{failed_listed}；失败率 "
                    f"{_as_float(summary.get('failure_ratio'), 0.0):.4f}"),
            evidence=ARTIFACT_REPORT))

        # 16. 台账哈希链可复算且与产物一致
        stored_ledger = [_as_mapping(item) for item
                         in _as_sequence(payload.get("ledger"))]
        ledger_check = verify_ledger(stored_ledger)
        checks.append(Check(
            name="execution_ledger_hash_chain_recomputed",
            passed=(bool(ledger_check.get("ok"))
                    and _as_int(ledger_check.get("length"), 0)
                    == len(bundle["executions"])),
            detail=(f"台账 {ledger_check.get('length')} 条 / 执行 "
                    f"{len(bundle['executions'])} 条，"
                    f"链校验={ledger_check.get('ok')}"),
            evidence=ARTIFACT_SUMMARY))

        # 17. 承诺闭环率可复算
        recomputed_closure_ratio = _safe_ratio(
            summary.get("closed_total", 0), summary.get("commitment_total", 0))
        checks.append(Check(
            name="closure_ratio_recomputable",
            passed=(abs(_as_float(summary.get("closure_ratio"), -1.0)
                        - recomputed_closure_ratio) <= 1e-9
                    and summary.get("commitment_total", 0) > 0),
            detail=(f"复算闭环率 {recomputed_closure_ratio:.6f}，"
                    f"产物记录 {_as_float(summary.get('closure_ratio'), 0.0):.6f}"),
            evidence=ARTIFACT_SUMMARY))

        # 18. 上游可用性如实记录（缺失也必须写明原因）
        stored_upstream = _as_mapping(payload.get("upstream"))
        upstream_ok = True
        upstream_detail: list[str] = []
        for step in (UPSTREAM_COMMITMENT, UPSTREAM_PROTOCOL):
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
            evidence=ARTIFACT_SUMMARY))

        # 19. 数据来源被如实声明
        declared = _as_text(payload.get("data_origin"))
        checks.append(Check(
            name="data_origin_declared",
            passed=(declared in (DATA_ORIGIN_SELFTEST, DATA_ORIGIN_REAL)
                    and declared in markdown),
            detail=(f"数据来源标记 {declared}，主产物同步声明="
                    f"{declared in markdown}"),
            evidence=ARTIFACT_SUMMARY))

        # 20. 内嵌自测已写出且全部通过
        selftest = self._read_json(ARTIFACT_SELFTEST)
        checks.append(Check(
            name="selftest_all_passed",
            passed=(_as_int(selftest.get("total"), 0) >= 40
                    and _as_int(selftest.get("passed"), 0)
                    == _as_int(selftest.get("total"), -1)),
            detail=(f"内嵌自测 {_as_int(selftest.get('passed'), 0)}/"
                    f"{_as_int(selftest.get('total'), 0)} 通过"),
            evidence=ARTIFACT_SELFTEST))

        # 21. 磁盘复算一致
        recomputed = _as_mapping(self.recomputed)
        checks.append(Check(
            name="artifacts_recomputed_from_disk_consistent",
            passed=_as_bool(recomputed.get("consistent")),
            detail=(f"磁盘复算 {len(_as_sequence(recomputed.get('checks')))} "
                    f"项，一致={recomputed.get('consistent')}"),
            evidence=ARTIFACT_VERIFICATION))

        # 22. 独立第二遍重算与首次结果完全一致
        recompute_report = recompute_bundle(
            bundle["parsed"], bundle["config"], bundle)
        checks.append(Check(
            name="independent_recomputation_consistent",
            passed=_as_bool(recompute_report.get("ok")),
            detail=(f"独立重算执行 {recompute_report.get('checked_executions')} "
                    f"条、承诺 {recompute_report.get('checked_commitments')} "
                    f"条，一致={recompute_report.get('ok')}；"
                    f"不一致项 {recompute_report.get('mismatches')}"),
            evidence=ARTIFACT_VERIFICATION))
        return checks


# ---------------------------------------------------------------------------
# 21. 命令行入口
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
                                index_check: Mapping[str, Any],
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
        "index_check": dict(index_check),
        "index_hash_ok": bool(index_check.get("ok")),
        "artifact_total": len(artifact_records),
        "stale_artifacts_removed": [str(item) for item in removed_stale],
        "stale_artifact_total": len(removed_stale),
        "all_artifacts_consistent": bool(recomputed.get("consistent")),
        "commitment_total": _as_int(summary.get("commitment_total"), 0),
        "execution_total": _as_int(summary.get("execution_total"), 0),
        "closed_total": _as_int(summary.get("closed_total"), 0),
        "open_total": _as_int(summary.get("open_total"), 0),
        "closure_ratio": _as_float(summary.get("closure_ratio"), 0.0),
        "failed_total": _as_int(summary.get("failed_total"), 0),
        "incomplete_total": _as_int(summary.get("incomplete_total"), 0),
        "failure_ratio": _as_float(summary.get("failure_ratio"), 0.0),
        "blocking_issue_total": _as_int(summary.get("blocking_issue_total"), 0),
        "requires_human": True,
        "failure_reported_tag": FAILURE_REPORTED_TAG,
        "upstream_tag": UPSTREAM_AVAILABILITY_TAG,
        "note": ("本步只做承诺闭环核对、协议/环境一致性判定、指标复算与"
                 "失败登记：没有代替研究者跑实验、没有伪造实验读数、"
                 "没有隐藏失败；每条执行记录的状态、一致性判定与统计量"
                 "均可由录入的数据点逐条复算。"),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 094 supplementary_experiments：补做实验的协议/环境"
                    "一致性核对与失败登记")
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


STEP_CLASS = Step094


if __name__ == "__main__":
    _sys.exit(main())
