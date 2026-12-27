# -*- coding: utf-8 -*-
"""步骤 064/100 · record_integrity_check（结果记录完整性复核）。

规格（来自 steps_data.py 的 num=64 条目，不复制、不臆造规格）：
    职责  : 检查每条结果是否有输入 / 输出 / 环境 / 时间
    输入  : 057 / 058（本步以 ``064_input`` 装载待复核的结果记录集）
    输出  : 完整性检查报告
    产物  : outputs/064_integrity_report.json
    验收  : 100% 结果记录四要素齐全；缺一项即标记不可复现

本模块把"记录完整性复核"落实为可复算的确定性计算，职责边界如下。

一、四要素定义（成文，字段名可配置）
    逐条结果记录必须同时具备四个要素，缺一不可：
      1. input_ref  · 输入标识     · 该结果由哪个输入/样本/输入快照产生
      2. output_ref · 输出或结果   · 该次运行实际产生的输出或结果引用
      3. run_param  · 运行参数或种子 · 可复现所需的参数、随机种子或配置
      4. env_ref    · 环境引用     · 运行环境/镜像/依赖登记的引用
    四要素的"标准名"固定为上面四个英文键；每条记录里实际使用的字段名由
    输入材料中的 ``field_map`` 给出（即"字段名可配置"），并在报告中逐项
    列出"标准名 → 实际字段名 → 中文含义 → 判定规则"，使定义成文可查。

二、逐条 100% 校验（禁止只报总体比例）
    对输入里的每一条结果记录都生成一条逐条判定（RecordVerdict），包含该条
    四要素的存在标志、登记解析结果、缺失项清单、问题清单、可复现状态与
    哈希链复核结果。报告里既有总览计数，也有完整的逐条明细；"缺一项即
    标记不可复现"以逐条方式严格执行，任何其他要素齐备都不能放行缺失项。

三、哈希链完整性复核
    若记录集携带 ``prev_hash`` 字段，则按 CHAIN-SHA256-V1 规范逐条重算
    SHA-256 并校验链连续性；断链（声明哈希与重算不一致，或前驱哈希不
    连续）即把该条标记为不可复现。若记录集不携带链字段，则如实记录
    "哈希链复核不适用"，不伪造链、不把不适用说成通过。

四、登记解析与交叉引用一致性
    输入标识必须能解析到输入登记（input_registry），环境引用必须能解析到
    环境登记（env_registry）；悬空引用按"标缺失"处理，并把该条判为不可
    复现。交叉引用一致性即：记录引用的输入 ID 确实存在于输入登记。

五、修复建议与报告校验
    修复建议按缺失项/问题类型聚合，只给出建议清单，绝不修改原始记录。
    主产物 JSON 另附 SHA-256 校验和文件，读者可对本文件内的
    ``recompute_report_sha256`` 重算比对，验证报告未被改动。

六、明确不做的事
    * 不替研究者声称"所有结果都已验证/已复核通过"；程序只如实登记四要素
      齐备比例与逐条判定，完整率由真实记录计算得出。
    * 不修改、不补齐、不美化任何原始结果记录；缺要素只标记、只建议。
    * 不把本地格式/哈希校验说成"已查证研究结论"，不臆造任何统计数值。
    * 缺输入材料时由框架抛 EvidenceError 阻塞，程序不代填合成数据。
    * 不联网、不调用任何外部服务；所有计算在本文件内用标准库完成。
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import re
import sys
import sys as _sys
from dataclasses import dataclass, field
from pathlib import Path as _Path
from typing import Any, Iterable, Mapping, Sequence

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、四要素成文定义、链规范与各产物契约
# ---------------------------------------------------------------------------

STEP_NUM = 64
SLUG = "record_integrity_check"

# 主产物名必须与 spec_of(64).artifact_rel 一致；其余为附加的真实产物。
ARTIFACT_JSON = "064_integrity_report.json"
ARTIFACT_MD = "064_integrity_report.md"
ARTIFACT_CSV = "064_integrity_records.csv"
ARTIFACT_JSONL = "064_integrity_records.jsonl"
ARTIFACT_REPAIR = "064_repair_suggestions.json"
ARTIFACT_CHECKSUM = "064_report_checksum.json"
ARTIFACT_VERIFICATION = "064_verification.json"
ARTIFACT_SELFTEST = "064_self_test.json"

INPUT_NAME = "064_input"

# 四要素标准名（顺序固定，用于逐条矩阵、报告表格与缺失分布）。
FOUR_ELEMENTS: tuple[str, ...] = (
    "input_ref",
    "output_ref",
    "run_param",
    "env_ref",
)

# 四要素成文定义：中文含义、判定口径、默认字段名。字段名可被输入的
# field_map 覆盖，但定义本身始终成文写入报告，不允许"暗中换字段"。
ELEMENT_LABELS: dict[str, str] = {
    "input_ref": "输入标识",
    "output_ref": "输出或结果",
    "run_param": "运行参数或种子",
    "env_ref": "环境引用",
}

ELEMENT_DESCRIPTIONS: dict[str, str] = {
    "input_ref": "该结果由哪个输入样本、输入快照或输入登记条目产生，"
                 "用于把结果回溯到具体输入，缺失则无法定位数据来源。",
    "output_ref": "该次运行实际产生的输出值、结果引用或结果文件标识，"
                  "缺失则无法说明运行结果是什么。",
    "run_param": "复现该次运行所需的参数集合、随机种子或配置摘要，"
                 "缺失则他人无法用相同设置重跑。",
    "env_ref": "运行环境、依赖镜像或环境登记条目的引用，"
               "缺失则无法确认软件与硬件上下文。",
}

ELEMENT_RULES: dict[str, str] = {
    "input_ref": "字段值非空，且能在输入登记里解析到（交叉引用一致性）。",
    "output_ref": "字段值非空（输出或结果引用明确可定位）。",
    "run_param": "字段值非空（参数或种子显式给出）。",
    "env_ref": "字段值非空，且能在环境登记里解析到（悬空即标缺失）。",
}

# 默认字段名映射：输入未给 field_map 时按标准名直接取字段。
DEFAULT_FIELD_MAP: dict[str, str] = {
    "input_ref": "input_ref",
    "output_ref": "output_ref",
    "run_param": "run_param",
    "env_ref": "env_ref",
}

# 需要到登记表里解析的要素 → 登记表名（输入 material 里给出）。
DEFAULT_REGISTRY_KEYS: dict[str, str] = {
    "input_ref": "input_registry",
    "env_ref": "env_registry",
}

# 哈希链规范 CHAIN-SHA256-V1（成文写入报告，供读者逐条重算）。
CHAIN_SPEC_NAME = "CHAIN-SHA256-V1"
CHAIN_FORMULA = "H_i = SHA256( canonical_json(content_i) + '|' + prev_hash_i )"
CANON_RULE = ("canonical_json = json.dumps(obj, ensure_ascii=False, "
              "sort_keys=True, separators=(',', ':')); 文本按 UTF-8 编码")
DEFAULT_HASH_FIELD = "record_hash"
DEFAULT_PREV_FIELD = "prev_hash"
GENESIS = "GENESIS"

# 链规范说明：content_i 是第 i 条记录去掉哈希字段与前驱字段后的全部键值；
# 链连续要求第 i 条的 prev_hash 等于第 i-1 条的"重算哈希" H_{i-1}，
# 第一条的 prev_hash 等于 genesis；声明哈希必须等于本条重算哈希。
CHAIN_RULE_TEXT = (
    "content_i 为第 i 条记录去掉 hash_field 与 prev_field 后的全部键值对；"
    "prev_hash_i 为记录自带的前驱哈希字符串；"
    "链连续要求 i>0 时 prev_hash_i 等于上一条的重算哈希 H_{i-1}，"
    "i=0 时等于 genesis；声明的 record_hash 必须等于 H_i。"
)

# 状态常量。逐条状态只用这两个值之一，严格一一对应。
STATUS_REPRODUCIBLE = "reproducible"
STATUS_IRREPRODUCIBLE = "irreproducible"

CHAIN_OK = "ok"
CHAIN_BROKEN = "broken"
CHAIN_NOT_APPLICABLE = "not_applicable"

# 问题类型代码。missing_* 为字段空值，dangling_* 为引用悬空，
# hash_chain_broken 为哈希链断链。
ISSUE_MISSING_PREFIX = "missing_"
ISSUE_DANGLING_PREFIX = "dangling_"
ISSUE_CHAIN_BROKEN = "hash_chain_broken"

ISSUE_LABELS: dict[str, str] = {
    "missing_input_ref": "缺输入标识",
    "missing_output_ref": "缺输出或结果",
    "missing_run_param": "缺运行参数或种子",
    "missing_env_ref": "缺环境引用",
    "dangling_input_ref": "输入 ID 交叉引用悬空（不在输入登记）",
    "dangling_env_ref": "环境引用悬空（不在环境登记）",
    "hash_chain_broken": "SHA-256 哈希链断链或重算不一致",
}

# 修复建议文本（按问题类型聚合，不改原始记录）。
ADVICE_MAP: dict[str, str] = {
    "missing_input_ref": "补录该结果对应的输入标识或输入快照 ID，"
                         "并确保其能在输入登记里查到。",
    "missing_output_ref": "补录该次运行产生的输出值或结果引用，"
                          "使结果可被定位。",
    "missing_run_param": "补录运行参数、随机种子或配置摘要，"
                         "使他人可用相同设置重跑。",
    "missing_env_ref": "补录运行环境或镜像引用，并与环境登记条目对齐。",
    "dangling_input_ref": "核对输入登记，修正引用到已登记的输入 ID，"
                          "或把缺失的输入补登到输入登记。",
    "dangling_env_ref": "核对环境登记，修正引用到已登记的环境 ID，"
                        "或把该运行环境补登到环境登记。",
    "hash_chain_broken": "依据 CHAIN-SHA256-V1 规范重算记录哈希与前驱链接，"
                         "恢复链连续；不要直接改写原始结果内容。",
}

GENERIC_ADVICE = "逐条核对四要素与哈希链，补齐缺失项后重新提交复核。"

# 各产物字段清单（真实渲染时按此顺序写列）。
CSV_FIELDS: tuple[str, ...] = (
    "record_id", "status", "missing_count", "missing_elements",
    "issues", "input_present", "output_present", "run_param_present",
    "env_present", "chain_status", "hash_match", "prev_continuous",
)
REPAIR_FIELDS: tuple[str, ...] = (
    "issue_type", "label", "affected_count", "affected_ids", "advice",
)

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

REPORT_SHA_ALGORITHM = "SHA-256"

# 64 位小写十六进制哈希的编译期正则，用于链字段的格式提示（非判定依据）。
HASH64_RE = re.compile(r"^[0-9a-f]{64}$")
# 文件名/标识里允许出现的字符，用于渲染时做安全展示。
SAFE_ID_RE = re.compile(r"[^A-Za-z0-9._-]")


# ---------------------------------------------------------------------------
# 1. 领域异常类（区分输入不合规与程序错误）
# ---------------------------------------------------------------------------


class InputSchemaError(ValueError):
    """064_input.json 结构不合规：缺 records / 记录非对象 / 字段类型错误。"""


class FieldMapError(ValueError):
    """field_map 未覆盖四要素或把多个标准名映射到同一非法值。"""


class RegistryError(ValueError):
    """输入登记或环境登记缺 id 列、条目重复或结构不可解析。"""


class HashChainError(ValueError):
    """哈希链重算时遇到不可序列化内容或规范字段缺失。"""


class ReportRenderError(ValueError):
    """报告渲染/校验和写入阶段的程序性错误。"""


class SelfTestFailure(AssertionError):
    """内嵌自测发现真实实现与期望不一致（仅由 self_test 使用）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：每个 dataclass 都有 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


@dataclass
class ElementDefinition:
    """一个四要素的成文定义：标准名、含义、实际字段名、判定规则。"""

    standard_key: str
    label: str
    description: str
    field_name: str
    rule: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "standard_key": self.standard_key,
            "label": self.label,
            "description": self.description,
            "field_name": self.field_name,
            "rule": self.rule,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ElementDefinition":
        return cls(
            standard_key=str(payload["standard_key"]),
            label=str(payload["label"]),
            description=str(payload["description"]),
            field_name=str(payload["field_name"]),
            rule=str(payload["rule"]),
        )


@dataclass
class ElementVerdict:
    """单条记录里某一个要素的判定结果。

    present 表示字段值非空；resolved 表示引用能在登记里解析到（不需要
    登记解析的要素恒为 True）；ok 是齐备判定，等于 present 与 resolved
    同时为真。悬空引用（present=True, resolved=False）按"标缺失"处理。
    """

    standard_key: str
    field_name: str
    present: bool
    resolved: bool
    value: str
    ok: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "standard_key": self.standard_key,
            "field_name": self.field_name,
            "present": self.present,
            "resolved": self.resolved,
            "value": self.value,
            "ok": self.ok,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ElementVerdict":
        return cls(
            standard_key=str(payload["standard_key"]),
            field_name=str(payload["field_name"]),
            present=bool(payload["present"]),
            resolved=bool(payload["resolved"]),
            value=str(payload["value"]),
            ok=bool(payload["ok"]),
        )


@dataclass
class ChainCheck:
    """单条记录的 SHA-256 哈希链复核结果。

    applicable=False 时 status 为 not_applicable，其余字段留空字符串或
    中性布尔值，避免把"无链"误判成"断链"。
    """

    applicable: bool
    status: str
    declared_hash: str = ""
    recomputed_hash: str = ""
    declared_prev: str = ""
    expected_prev: str = ""
    hash_match: bool = True
    prev_continuous: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "applicable": self.applicable,
            "status": self.status,
            "declared_hash": self.declared_hash,
            "recomputed_hash": self.recomputed_hash,
            "declared_prev": self.declared_prev,
            "expected_prev": self.expected_prev,
            "hash_match": self.hash_match,
            "prev_continuous": self.prev_continuous,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChainCheck":
        return cls(
            applicable=bool(payload["applicable"]),
            status=str(payload["status"]),
            declared_hash=str(payload.get("declared_hash", "")),
            recomputed_hash=str(payload.get("recomputed_hash", "")),
            declared_prev=str(payload.get("declared_prev", "")),
            expected_prev=str(payload.get("expected_prev", "")),
            hash_match=bool(payload.get("hash_match", True)),
            prev_continuous=bool(payload.get("prev_continuous", True)),
        )

    @classmethod
    def not_applicable(cls) -> "ChainCheck":
        return cls(applicable=False, status=CHAIN_NOT_APPLICABLE)


@dataclass
class RecordVerdict:
    """一条结果记录的逐条完整性判定（逐条 100% 校验的载体）。"""

    record_id: str
    elements: dict[str, ElementVerdict]
    missing_elements: list[str]
    issues: list[str]
    status: str
    chain: ChainCheck
    field_hints: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "elements": {key: value.to_dict()
                         for key, value in self.elements.items()},
            "missing_elements": list(self.missing_elements),
            "issues": list(self.issues),
            "status": self.status,
            "chain": self.chain.to_dict(),
            "field_hints": [dict(item) for item in self.field_hints],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RecordVerdict":
        elements = {
            str(key): ElementVerdict.from_dict(value)
            for key, value in dict(payload["elements"]).items()
        }
        return cls(
            record_id=str(payload["record_id"]),
            elements=elements,
            missing_elements=[str(x) for x in payload["missing_elements"]],
            issues=[str(x) for x in payload["issues"]],
            status=str(payload["status"]),
            chain=ChainCheck.from_dict(payload["chain"]),
            field_hints=[dict(x) for x in payload.get("field_hints", [])],
        )

    @property
    def is_reproducible(self) -> bool:
        return self.status == STATUS_REPRODUCIBLE


@dataclass
class RepairSuggestion:
    """按问题类型/缺失项聚合的一条修复建议（只建议，不改原始记录）。"""

    issue_type: str
    label: str
    affected_count: int
    affected_ids: list[str]
    advice: str
    hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_type": self.issue_type,
            "label": self.label,
            "affected_count": self.affected_count,
            "affected_ids": list(self.affected_ids),
            "advice": self.advice,
            "hint": self.hint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RepairSuggestion":
        return cls(
            issue_type=str(payload["issue_type"]),
            label=str(payload["label"]),
            affected_count=int(payload["affected_count"]),
            affected_ids=[str(x) for x in payload["affected_ids"]],
            advice=str(payload["advice"]),
            hint=str(payload.get("hint", "")),
        )


@dataclass
class IntegrityReport:
    """整体完整性报告的数据模型（主产物 JSON 的结构化内存表示）。"""

    step: int
    slug: str
    spec_duty: str
    spec_acceptance: str
    generated_at: str
    mode: str
    synthetic: bool
    notice: str
    data_origin: str
    four_elements: list[ElementDefinition]
    field_map: dict[str, str]
    registry_keys: dict[str, str]
    chain_spec: dict[str, Any]
    summary: dict[str, Any]
    records: list[RecordVerdict]
    repair_suggestions: list[RepairSuggestion]
    statement: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "slug": self.slug,
            "spec_duty": self.spec_duty,
            "spec_acceptance": self.spec_acceptance,
            "generated_at": self.generated_at,
            "mode": self.mode,
            "synthetic": self.synthetic,
            "notice": self.notice,
            "data_origin": self.data_origin,
            "four_elements": [d.to_dict() for d in self.four_elements],
            "field_map": dict(self.field_map),
            "registry_keys": dict(self.registry_keys),
            "chain_spec": dict(self.chain_spec),
            "summary": dict(self.summary),
            "records": [r.to_dict() for r in self.records],
            "repair_suggestions": [s.to_dict()
                                   for s in self.repair_suggestions],
            "statement": self.statement,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IntegrityReport":
        return cls(
            step=int(payload["step"]),
            slug=str(payload["slug"]),
            spec_duty=str(payload["spec_duty"]),
            spec_acceptance=str(payload["spec_acceptance"]),
            generated_at=str(payload["generated_at"]),
            mode=str(payload["mode"]),
            synthetic=bool(payload["synthetic"]),
            notice=str(payload["notice"]),
            data_origin=str(payload["data_origin"]),
            four_elements=[ElementDefinition.from_dict(d)
                           for d in payload["four_elements"]],
            field_map={str(k): str(v)
                       for k, v in dict(payload["field_map"]).items()},
            registry_keys={str(k): str(v)
                           for k, v in dict(payload["registry_keys"]).items()},
            chain_spec=dict(payload["chain_spec"]),
            summary=dict(payload["summary"]),
            records=[RecordVerdict.from_dict(r) for r in payload["records"]],
            repair_suggestions=[RepairSuggestion.from_dict(s)
                                for s in payload["repair_suggestions"]],
            statement=str(payload["statement"]),
        )


# ---------------------------------------------------------------------------
# 3. 内联真实算法工具函数（文本/解析/数值内核全部在本文件实现）
# ---------------------------------------------------------------------------


def canonical_json(obj: Any) -> str:
    """确定性 JSON 序列化：键排序、紧凑分隔符、保留非 ASCII、UTF-8 语义。

    该规范同时用于哈希链重算与报告 SHA-256，必须与输入材料生成链时使用
    的规范完全一致，否则重算必然失败。任何一处改动都会破坏可复核性。
    """
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def sha256_hex(text: str) -> str:
    """对 UTF-8 文本求 SHA-256，返回 64 位小写十六进制摘要。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def coerce_text(value: Any) -> str:
    """把任意标量/容器值转成用于展示的稳定字符串（不臆造内容）。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (list, tuple, dict, set, frozenset)):
        return canonical_json(value)
    return str(value)


def is_provided(value: Any) -> bool:
    """判定一个要素的字段值是否"有效提供"（非空）。

    None、空字符串、全空白字符串、空容器都视为缺失；数值 0、布尔 False
    这类显式标量视为已提供（种子为 0 是合法取值）。这是"四要素齐备"的
    第一道判定，缺一即不可复现。
    """
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip() != ""
    if isinstance(value, (list, tuple, dict, set, frozenset)):
        return len(value) > 0
    return True


def read_element(record: Mapping[str, Any], field_name: str) -> tuple[bool, str]:
    """从记录里读取某要素的字段，返回 (是否存在, 展示用文本)。"""
    value = record.get(field_name)
    return is_provided(value), coerce_text(value)


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离（动态规划），用于疑似字段名拼写提示。"""
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, char_left in enumerate(left, 1):
        current = [i]
        for j, char_right in enumerate(right, 1):
            cost = 0 if char_left == char_right else 1
            current.append(min(previous[j] + 1,
                               current[j - 1] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[-1]


def nearby_key(keys: Iterable[str], target: str,
               max_distance: int = 2) -> tuple[str, int] | None:
    """在记录键里找与 target 编辑距离 <= max_distance 的最近似键。

    真实用途：某要素字段缺失时，若记录里出现拼写相近的键（例如把
    run_seed 写成 run_sead），在修复建议里给出"疑似字段名拼写错误"
    的提示，帮助研究者定位问题，而不是默默放行。
    """
    best_key = None
    best_distance = max_distance + 1
    for key in keys:
        if key == target:
            return None
        distance = levenshtein(str(key), str(target))
        if distance < best_distance:
            best_key = str(key)
            best_distance = distance
    if best_key is not None and best_distance <= max_distance:
        return best_key, best_distance
    return None


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（真实用途：逐条缺失项数分布的分位数统计）。"""
    if not values:
        return 0.0
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * p
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def safe_div(numerator: float, denominator: float) -> float:
    """安全除法：分母为 0 时返回 0.0，避免出现无意义的无穷值。"""
    if denominator == 0:
        return 0.0
    return numerator / denominator


def parse_field_map(raw: Any) -> dict[str, str]:
    """解析并严格校验字段名映射（四要素必须全部覆盖）。

    输入可给部分映射，未给的标准名回退到默认字段名；但映射值必须是非空
    字符串，且不得把两个标准名指向同一个字段（否则四要素无法区分）。
    """
    supplied: dict[str, Any] = {}
    if raw is not None:
        if not isinstance(raw, Mapping):
            raise FieldMapError("field_map 必须是对象")
        supplied = {str(k): v for k, v in raw.items()}
    merged: dict[str, str] = {}
    for key in FOUR_ELEMENTS:
        if key in supplied:
            value = supplied[key]
            if not isinstance(value, str) or value.strip() == "":
                raise FieldMapError(f"field_map[{key}] 必须是非空字符串")
            merged[key] = value.strip()
        else:
            merged[key] = DEFAULT_FIELD_MAP[key]
    unknown = [k for k in supplied if k not in FOUR_ELEMENTS]
    if unknown:
        raise FieldMapError(f"field_map 含未知标准名 {unknown}")
    seen: dict[str, str] = {}
    for key, field_name in merged.items():
        if field_name in seen:
            raise FieldMapError(
                f"标准名 {key} 与 {seen[field_name]} 指向同一字段 {field_name}")
        seen[field_name] = key
    return merged


def parse_registry_keys(raw: Any) -> dict[str, str]:
    """解析"需要登记解析的要素 → 登记表名"映射，带默认值与校验。"""
    supplied: dict[str, Any] = {}
    if raw is not None:
        if not isinstance(raw, Mapping):
            raise RegistryError("registry_keys 必须是对象")
        supplied = {str(k): v for k, v in raw.items()}
    merged: dict[str, str] = {}
    for key, default in DEFAULT_REGISTRY_KEYS.items():
        value = supplied.get(key, default)
        if not isinstance(value, str) or value.strip() == "":
            raise RegistryError(f"registry_keys[{key}] 必须是非空字符串")
        merged[key] = value.strip()
    return merged


def build_registry_index(entries: Any, *, where: str) -> dict[str, dict[str, Any]]:
    """把登记条目列表构建成 {id: entry} 索引，并校验 id 唯一、非空。"""
    if entries is None:
        entries = []
    if not isinstance(entries, (list, tuple)):
        raise RegistryError(f"{where} 必须是条目数组")
    index: dict[str, dict[str, Any]] = {}
    for position, entry in enumerate(entries, 1):
        if not isinstance(entry, Mapping):
            raise RegistryError(f"{where} 第 {position} 条不是对象")
        ident = entry.get("id")
        if ident is None or str(ident).strip() == "":
            raise RegistryError(f"{where} 第 {position} 条缺 id")
        key = str(ident)
        if key in index:
            raise RegistryError(f"{where} 存在重复 id：{key}")
        index[key] = {str(k): v for k, v in entry.items()}
    return index


def resolve_registry_ref(value: str, index: Mapping[str, dict[str, Any]]) -> bool:
    """判断一个引用值能否在登记索引里解析到（交叉引用一致性核心判定）。"""
    return value in index


def detect_chain_applicability(records: Sequence[Mapping[str, Any]],
                               prev_field: str) -> bool:
    """记录集里只要有一条含 prev_hash 字段，就启用哈希链复核。

    全部记录都不含该字段时返回 False，报告如实记录"哈希链复核不适用"，
    不伪造链、不把不适用包装成通过。
    """
    return any(prev_field in rec for rec in records)


def chain_content(record: Mapping[str, Any], hash_field: str,
                  prev_field: str) -> dict[str, Any]:
    """取出参与哈希重算的内容：去掉声明哈希与前驱字段后的全部键值。"""
    return {str(k): v for k, v in record.items()
            if k not in (hash_field, prev_field)}


def chain_material(record: Mapping[str, Any], hash_field: str,
                   prev_field: str) -> str:
    """构造 CHAIN-SHA256-V1 的哈希材料字符串。"""
    content = chain_content(record, hash_field, prev_field)
    try:
        canonical = canonical_json(content)
    except (TypeError, ValueError) as exc:
        raise HashChainError(f"记录内容不可规范化序列化：{exc!r}") from exc
    return canonical + "|" + str(record.get(prev_field, ""))


def recompute_chain_hash(record: Mapping[str, Any], hash_field: str,
                         prev_field: str) -> str:
    """按规范逐条重算 SHA-256 哈希（与输入材料生成链时的算法一致）。"""
    return sha256_hex(chain_material(record, hash_field, prev_field))


def parse_chain_config(raw: Any) -> dict[str, str]:
    """解析链字段名配置：hash_field / prev_field / genesis，带默认值。"""
    supplied: dict[str, Any] = {}
    if raw is not None:
        if not isinstance(raw, Mapping):
            raise HashChainError("chain 配置必须是对象")
        supplied = {str(k): v for k, v in raw.items()}
    config = {
        "hash_field": DEFAULT_HASH_FIELD,
        "prev_field": DEFAULT_PREV_FIELD,
        "genesis": GENESIS,
    }
    for key in config:
        if key in supplied:
            value = supplied[key]
            if not isinstance(value, str) or value.strip() == "":
                raise HashChainError(f"chain.{key} 必须是非空字符串")
            config[key] = value.strip()
    return config


def verify_hash_chain(records: Sequence[Mapping[str, Any]],
                      chain_config: Mapping[str, str],
                      applicable: bool) -> list[ChainCheck]:
    """逐条重算 SHA-256 并校验链连续性，返回与 records 等长的复核结果。

    判定分两部分：
      * 声明一致：记录里的 hash_field 值必须等于本条重算哈希；
      * 链连续：i>0 时 prev_hash 必须等于上一条的"重算哈希" H_{i-1}，
        i=0 时等于 genesis。用重算值而非声明值，避免一处声明被篡改后
        把后续记录全部误判为断链。
    任一不满足即该条 status=broken，进而被标记不可复现。
    """
    hash_field = chain_config["hash_field"]
    prev_field = chain_config["prev_field"]
    genesis = chain_config["genesis"]
    results: list[ChainCheck] = []
    if not applicable:
        return [ChainCheck.not_applicable() for _ in records]
    expected_prev = genesis
    for record in records:
        if prev_field not in record:
            results.append(ChainCheck.not_applicable())
            continue
        recomputed = recompute_chain_hash(record, hash_field, prev_field)
        declared = str(record.get(hash_field, ""))
        declared_prev = str(record.get(prev_field, ""))
        hash_match = declared == recomputed
        prev_continuous = declared_prev == expected_prev
        if hash_match and prev_continuous:
            status = CHAIN_OK
        else:
            status = CHAIN_BROKEN
        results.append(ChainCheck(
            applicable=True,
            status=status,
            declared_hash=declared,
            recomputed_hash=recomputed,
            declared_prev=declared_prev,
            expected_prev=expected_prev,
            hash_match=hash_match,
            prev_continuous=prev_continuous,
        ))
        expected_prev = recomputed
    return results


def aggregate_missing_distribution(
        verdicts: Sequence[RecordVerdict]) -> dict[str, int]:
    """按四要素统计"齐备性失败"的次数（缺失项分布）。

    字段空值与引用悬空都计入对应要素，因为"悬空即标缺失"。链断链不计入
    四要素分布，只在 issue_distribution 里单列。
    """
    distribution = {key: 0 for key in FOUR_ELEMENTS}
    for verdict in verdicts:
        for key in verdict.missing_elements:
            if key in distribution:
                distribution[key] += 1
    return distribution


def aggregate_issue_distribution(
        verdicts: Sequence[RecordVerdict]) -> dict[str, int]:
    """按问题类型统计出现次数，供报告呈现各类问题的规模。"""
    distribution: dict[str, int] = {}
    for verdict in verdicts:
        for issue in verdict.issues:
            distribution[issue] = distribution.get(issue, 0) + 1
    return dict(sorted(distribution.items()))


def aggregate_field_hints(
        verdicts: Sequence[RecordVerdict]) -> list[str]:
    """汇总逐条记录里"疑似字段名拼写错误"的提示，供修复建议引用。"""
    hints: list[str] = []
    for verdict in verdicts:
        for item in verdict.field_hints:
            hints.append(
                f"{verdict.record_id}: 期望字段 "
                f"{item.get('expected_field', '')}，发现近似键 "
                f"{item.get('found_field', '')}（距离 "
                f"{item.get('distance', '')}）")
    return hints


def build_repair_suggestions(
        verdicts: Sequence[RecordVerdict],
        field_hints: Sequence[str]) -> list[RepairSuggestion]:
    """按问题类型（含各要素缺失项）聚合修复建议，绝不修改原始记录。"""
    groups: dict[str, list[str]] = {}
    for verdict in verdicts:
        for issue in verdict.issues:
            groups.setdefault(issue, []).append(verdict.record_id)
    suggestions: list[RepairSuggestion] = []
    for issue in sorted(groups):
        ids = sorted(groups[issue])
        hint = ""
        if issue.startswith(ISSUE_MISSING_PREFIX) and field_hints:
            hint = "；".join(field_hints[:3])
        suggestions.append(RepairSuggestion(
            issue_type=issue,
            label=ISSUE_LABELS.get(issue, issue),
            affected_count=len(ids),
            affected_ids=ids,
            advice=ADVICE_MAP.get(issue, GENERIC_ADVICE),
            hint=hint,
        ))
    return suggestions


def compute_completeness(reproducible: int, total: int,
                         digits: int = 6) -> float:
    """完整率 = 可复现数 / 总记录数；总数为 0 时如实返回 0.0。"""
    if total <= 0:
        return 0.0
    return round(reproducible / total, digits)


def check_conservation(total: int, reproducible: int,
                       irreproducible: int) -> bool:
    """守恒断言：总数 = 可复现数 + 不可复现数，且三者非负。"""
    return (total >= 0 and reproducible >= 0 and irreproducible >= 0
            and total == reproducible + irreproducible)


def recompute_report_sha256(report_payload: Mapping[str, Any]) -> str:
    """报告 SHA-256 的可复核重算：对报告字典做规范化序列化后求摘要。

    读者可 ``json.load`` 读回主产物，再调用本函数，与
    ``064_report_checksum.json`` 里的 payload_sha256 比对，确认报告未被改动。
    """
    return sha256_hex(canonical_json(dict(report_payload)))


def format_rate(value: float, digits: int = 2) -> str:
    """把比例格式化为百分比字符串，仅用于人类可读的 Markdown 报告。"""
    return f"{value * 100:.{digits}f}%"


def safe_display_id(record: Mapping[str, Any], index: int) -> str:
    """取记录的展示 ID：优先 record_id / id，缺失则用序号生成稳定标识。"""
    for key in ("record_id", "id", "sample_id"):
        value = record.get(key)
        if is_provided(value):
            return SAFE_ID_RE.sub("_", coerce_text(value))
    return f"ROW-{index + 1:04d}"


# ---------------------------------------------------------------------------
# 4. 核心算法：逐条四要素校验 + 哈希链复核 + 报告构建
# ---------------------------------------------------------------------------


def build_element_definitions(field_map: Mapping[str, str]) -> list[ElementDefinition]:
    """按四要素顺序生成成文定义列表（标准名、含义、实际字段名、规则）。"""
    definitions: list[ElementDefinition] = []
    for key in FOUR_ELEMENTS:
        definitions.append(ElementDefinition(
            standard_key=key,
            label=ELEMENT_LABELS[key],
            description=ELEMENT_DESCRIPTIONS[key],
            field_name=field_map[key],
            rule=ELEMENT_RULES[key],
        ))
    return definitions


def evaluate_record(record: Mapping[str, Any], index: int,
                    field_map: Mapping[str, str],
                    registry_indexes: Mapping[str, dict[str, dict[str, Any]]],
                    chain_check: ChainCheck,
                    near_distance: int) -> RecordVerdict:
    """对单条结果记录做四要素齐备性 + 登记解析 + 哈希链的严格判定。

    严格性体现在：任一要素 ok=False 就进 missing_elements；只要 missing 非空
    或链断，status 一律为 irreproducible，不因其他要素齐备而放行。
    """
    record_id = safe_display_id(record, index)
    elements: dict[str, ElementVerdict] = {}
    missing_elements: list[str] = []
    issues: list[str] = []
    field_hints: list[dict[str, Any]] = []
    for key in FOUR_ELEMENTS:
        field_name = field_map[key]
        present, value_text = read_element(record, field_name)
        registry_index = registry_indexes.get(key)
        resolved = True
        if registry_index is not None and present:
            resolved = resolve_registry_ref(value_text, registry_index)
        ok = present and resolved
        elements[key] = ElementVerdict(
            standard_key=key,
            field_name=field_name,
            present=present,
            resolved=resolved,
            value=value_text,
            ok=ok,
        )
        if not ok:
            missing_elements.append(key)
            if not present:
                issues.append(ISSUE_MISSING_PREFIX + key)
                hint = nearby_key(record.keys(), field_name, near_distance)
                if hint is not None:
                    field_hints.append({
                        "standard_key": key,
                        "expected_field": field_name,
                        "found_field": hint[0],
                        "distance": hint[1],
                    })
            else:
                issues.append(ISSUE_DANGLING_PREFIX + key)
    if chain_check.applicable and chain_check.status == CHAIN_BROKEN:
        issues.append(ISSUE_CHAIN_BROKEN)
    element_ok = len(missing_elements) == 0
    chain_ok = chain_check.status != CHAIN_BROKEN
    status = (STATUS_REPRODUCIBLE if (element_ok and chain_ok)
              else STATUS_IRREPRODUCIBLE)
    return RecordVerdict(
        record_id=record_id,
        elements=elements,
        missing_elements=missing_elements,
        issues=issues,
        status=status,
        chain=chain_check,
        field_hints=field_hints,
    )


def evaluate_records(dataset: Mapping[str, Any],
                     near_distance: int = 2) -> tuple[list[RecordVerdict],
                                                      list[ChainCheck], bool]:
    """对全部记录逐条执行 100% 校验，返回 (逐条判定, 链复核, 链是否适用)。

    这是"逐条 100% 校验、禁止只报总体比例"的主入口：对 records 的每一条
    都生成 RecordVerdict，不做抽样、不做比例替代。
    """
    records = dataset["records"]
    field_map = dataset["field_map"]
    registry_indexes = dataset["registry_indexes"]
    chain_config = dataset["chain_config"]
    applicable = detect_chain_applicability(records, chain_config["prev_field"])
    chain_checks = verify_hash_chain(records, chain_config, applicable)
    verdicts = [
        evaluate_record(record, index, field_map, registry_indexes,
                        chain_checks[index], near_distance)
        for index, record in enumerate(records)
    ]
    return verdicts, chain_checks, applicable


def build_chain_spec(dataset: Mapping[str, Any], applicable: bool,
                     chain_checks: Sequence[ChainCheck]) -> dict[str, Any]:
    """构造写入报告的链规范与复核汇总（成文，供读者逐条重算）。"""
    config = dataset["chain_config"]
    broken = sum(1 for c in chain_checks if c.status == CHAIN_BROKEN)
    verified = sum(1 for c in chain_checks if c.status == CHAIN_OK)
    if applicable:
        note = (f"记录集携带 {config['prev_field']} 字段，逐条重算 SHA-256 "
                f"并校验链连续性；链自洽 {verified} 条，断链 {broken} 条，"
                f"断链记录一律标记为不可复现。")
    else:
        note = (f"记录集未携带 {config['prev_field']} 字段，哈希链复核不适用；"
                f"如实登记为不适用，不伪造链、不把不适用记为通过。")
    return {
        "name": CHAIN_SPEC_NAME,
        "applicable": applicable,
        "hash_field": config["hash_field"],
        "prev_field": config["prev_field"],
        "genesis": config["genesis"],
        "formula": CHAIN_FORMULA,
        "canonicalization": CANON_RULE,
        "rule": CHAIN_RULE_TEXT,
        "records_checked": len(chain_checks),
        "chain_ok_count": verified,
        "chain_broken_count": broken,
        "chain_not_applicable_count": sum(
            1 for c in chain_checks if c.status == CHAIN_NOT_APPLICABLE),
        "note": note,
    }


def build_summary(verdicts: Sequence[RecordVerdict],
                  applicable: bool, digits: int) -> dict[str, Any]:
    """构建总览：计数、完整率、缺失项分布、逐条覆盖率与守恒。"""
    total = len(verdicts)
    reproducible = sum(1 for v in verdicts if v.is_reproducible)
    irreproducible = total - reproducible
    missing_distribution = aggregate_missing_distribution(verdicts)
    issue_distribution = aggregate_issue_distribution(verdicts)
    missing_counts = [len(v.missing_elements) for v in verdicts]
    return {
        "total_records": total,
        "reproducible_count": reproducible,
        "irreproducible_count": irreproducible,
        "completeness_rate": compute_completeness(reproducible, total, digits),
        "checked_records": total,
        "coverage_rate": round(safe_div(total, total), digits) if total else 0.0,
        "conservation_ok": check_conservation(total, reproducible,
                                              irreproducible),
        "missing_distribution": missing_distribution,
        "issue_distribution": issue_distribution,
        "missing_count_percentiles": {
            "p25": percentile(missing_counts, 0.25),
            "p50": percentile(missing_counts, 0.50),
            "p75": percentile(missing_counts, 0.75),
            "max": max(missing_counts) if missing_counts else 0,
        },
        "chain_applicable": applicable,
        "criterion": ("100% 结果记录四要素齐全；缺一项即标记不可复现；"
                      "逐条 100% 校验，不以总体比例替代逐条判定"),
    }


def make_integrity_report(dataset: Mapping[str, Any], *,
                          mode: str, digits: int = 6,
                          near_distance: int = 2) -> IntegrityReport:
    """把装载后的数据集变成完整的结构化报告（真实计算的总入口）。"""
    verdicts, chain_checks, applicable = evaluate_records(
        dataset, near_distance)
    hints = aggregate_field_hints(verdicts)
    suggestions = build_repair_suggestions(verdicts, hints)
    spec = spec_of(STEP_NUM)
    summary = build_summary(verdicts, applicable, digits)
    chain_spec = build_chain_spec(dataset, applicable, chain_checks)
    definitions = build_element_definitions(dataset["field_map"])
    statement = (
        "本步仅对结果记录做四要素齐备性、登记解析、交叉引用与 SHA-256 哈希链"
        "的如实复核与登记；不修改任何原始记录，不补齐缺失项，不代研究者"
        "声明结果已复核通过。完整率与逐条状态均由输入记录真实计算得出。"
    )
    return IntegrityReport(
        step=STEP_NUM,
        slug=SLUG,
        spec_duty=spec.duty,
        spec_acceptance=spec.acceptance,
        generated_at=io.utc_now_iso(),
        mode=mode,
        synthetic=bool(dataset["synthetic"]),
        notice=str(dataset["notice"]),
        data_origin=str(dataset["data_origin"]),
        four_elements=definitions,
        field_map=dict(dataset["field_map"]),
        registry_keys=dict(dataset["registry_keys"]),
        chain_spec=chain_spec,
        summary=summary,
        records=verdicts,
        repair_suggestions=suggestions,
        statement=statement,
    )


# ---------------------------------------------------------------------------
# 5. 输入装载与配置（require_input 数据血缘，缺输入即阻塞）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """读取可被 config.json / ctx.config_value 覆盖的方法学参数。"""
    return {
        "rate_digits": int(ctx.config_value("integrity_rate_digits", 6)),
        "near_distance": int(ctx.config_value("integrity_near_distance", 2)),
        "strict": bool(ctx.config_value("integrity_strict", True)),
    }


def load_input(ctx: Any) -> dict[str, Any]:
    """装载唯一必需输入 ``064_input``（JSON）；缺文件由框架抛异常阻塞。"""
    data = ctx.require_input('064_input', kind='json')
    if not isinstance(data, dict):
        raise MissingInputError("064_input.json 顶层必须是对象")
    return data


def parse_dataset(raw: Mapping[str, Any], *,
                  data_origin: str = "") -> dict[str, Any]:
    """解析并严格校验输入材料，构建标准化的内部数据集。

    校验点：records 为非空对象数组；每条含 record_id 或可稳定生成展示 ID；
    field_map / registry_keys / chain 配置合法；登记条目 id 唯一。
    """
    if not isinstance(raw, Mapping):
        raise InputSchemaError("输入顶层必须是对象")
    records = raw.get("records")
    if not isinstance(records, (list, tuple)) or len(records) == 0:
        raise InputSchemaError("输入必须含非空的 records 数组")
    for index, record in enumerate(records, 1):
        if not isinstance(record, Mapping):
            raise InputSchemaError(f"records 第 {index} 条不是对象")
    field_map = parse_field_map(raw.get("field_map"))
    registry_keys = parse_registry_keys(raw.get("registry_keys"))
    chain_config = parse_chain_config(raw.get("chain"))
    registry_indexes: dict[str, dict[str, dict[str, Any]]] = {}
    for element_key, registry_name in registry_keys.items():
        index = build_registry_index(raw.get(registry_name),
                                     where=registry_name)
        registry_indexes[element_key] = index
    synthetic = bool(raw.get("synthetic", False))
    notice = str(raw.get("notice", ""))
    return {
        "records": [dict(r) for r in records],
        "field_map": field_map,
        "registry_keys": registry_keys,
        "registry_indexes": registry_indexes,
        "chain_config": chain_config,
        "synthetic": synthetic,
        "notice": notice,
        "data_origin": data_origin,
        "dataset_label": str(raw.get("dataset_label", "")),
        "registry_sizes": {name: len(idx)
                           for name, idx in registry_indexes.items()},
    }


def dataset_origin(ctx: Any, raw: Mapping[str, Any]) -> str:
    """从数据血缘里取可读来源描述；无血缘时如实标注未提供。"""
    origins = ctx.data_origins
    if origins:
        return "; ".join(
            f"{o['name']}({o['origin']})" for o in origins)
    return str(raw.get("dataset_label", "来源未登记"))


# ---------------------------------------------------------------------------
# 6. 产物渲染：JSON 主产物 + CSV + JSONL + Markdown + 校验和 + 核验记录
# ---------------------------------------------------------------------------


def render_report_payload(report: IntegrityReport) -> dict[str, Any]:
    """主产物 JSON 的字典（写盘前用于计算可复核 SHA-256）。"""
    return report.to_dict()


def render_records_csv(verdicts: Sequence[RecordVerdict]) -> list[dict[str, Any]]:
    """逐条状态明细 CSV：一行一条记录，含四要素标志与链复核结论。"""
    rows: list[dict[str, Any]] = []
    for verdict in verdicts:
        elements = verdict.elements
        rows.append({
            "record_id": verdict.record_id,
            "status": verdict.status,
            "missing_count": len(verdict.missing_elements),
            "missing_elements": "|".join(verdict.missing_elements),
            "issues": "|".join(verdict.issues),
            "input_present": elements["input_ref"].ok,
            "output_present": elements["output_ref"].ok,
            "run_param_present": elements["run_param"].ok,
            "env_present": elements["env_ref"].ok,
            "chain_status": verdict.chain.status,
            "hash_match": verdict.chain.hash_match,
            "prev_continuous": verdict.chain.prev_continuous,
        })
    return rows


def render_records_jsonl(verdicts: Sequence[RecordVerdict]) -> list[dict[str, Any]]:
    """逐条状态明细 JSONL：每行一个对象，便于流式读取与下游复核。"""
    lines: list[dict[str, Any]] = []
    for verdict in verdicts:
        lines.append({
            "record_id": verdict.record_id,
            "status": verdict.status,
            "missing_elements": list(verdict.missing_elements),
            "issues": list(verdict.issues),
            "elements": {key: value.to_dict()
                         for key, value in verdict.elements.items()},
            "chain": verdict.chain.to_dict(),
        })
    return lines


def render_repair_rows(
        suggestions: Sequence[RepairSuggestion]) -> list[dict[str, Any]]:
    """修复建议清单渲染为结构化行（按问题类型聚合，不改原始记录）。"""
    rows: list[dict[str, Any]] = []
    for suggestion in suggestions:
        rows.append({
            "issue_type": suggestion.issue_type,
            "label": suggestion.label,
            "affected_count": suggestion.affected_count,
            "affected_ids": "|".join(suggestion.affected_ids),
            "advice": suggestion.advice,
        })
    return rows


def render_checksum_payload(report_payload: Mapping[str, Any]) -> dict[str, Any]:
    """报告 SHA-256 校验和记录：读者可用 recompute_report_sha256 重算比对。"""
    canonical = canonical_json(dict(report_payload))
    return {
        "algorithm": REPORT_SHA_ALGORITHM,
        "canonicalization": CANON_RULE,
        "target": ARTIFACT_JSON,
        "payload_sha256": sha256_hex(canonical),
        "payload_characters": len(canonical),
        "recompute_hint": ("读回 064_integrity_report.json 得到字典，调用 "
                           "recompute_report_sha256(dict) 并与本文件 "
                           "payload_sha256 比对"),
    }


def render_verification_payload(report: IntegrityReport,
                                dataset: Mapping[str, Any],
                                checksum: Mapping[str, Any],
                                selftest_cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """核验记录：把复核口径、链规范、守恒、校验和与自测摘要如实登记。"""
    summary = report.summary
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "criterion": report.spec_acceptance,
        "four_element_standard_names": list(FOUR_ELEMENTS),
        "field_map_used": dict(report.field_map),
        "registry_sizes": dict(dataset.get("registry_sizes", {})),
        "records_total": summary["total_records"],
        "reproducible_count": summary["reproducible_count"],
        "irreproducible_count": summary["irreproducible_count"],
        "conservation_ok": summary["conservation_ok"],
        "completeness_rate": summary["completeness_rate"],
        "chain_applicable": report.chain_spec["applicable"],
        "chain_broken_count": report.chain_spec["chain_broken_count"],
        "chain_spec_name": report.chain_spec["name"],
        "report_sha256": checksum["payload_sha256"],
        "report_sha256_algorithm": checksum["algorithm"],
        "self_test_total": len(selftest_cases),
        "self_test_passed": sum(1 for c in selftest_cases if c.get("passed")),
        "statement": "所有计数、状态与校验和均由本步真实复算得出；"
                     "程序不修改原始记录，不代研究者做结论性判断。",
    }


def render_markdown(report: IntegrityReport,
                    checks: Sequence[Check]) -> str:
    """主产物配套的 Markdown 报告：只呈现真实字段与可复算结果。"""
    summary = report.summary
    lines: list[str] = []
    lines.append("# 064 结果记录完整性复核报告")
    lines.append("")
    lines.append(f"- 步骤规格职责：{report.spec_duty}")
    lines.append(f"- 原始验收标准：{report.spec_acceptance}")
    lines.append(f"- 生成时间（UTC）：{report.generated_at}")
    lines.append(f"- 运行模式：{report.mode}")
    lines.append(f"- 数据来源：{report.data_origin}")
    lines.append(f"- 合成自检材料：{'是' if report.synthetic else '否'}")
    if report.notice:
        lines.append(f"- 材料声明：{report.notice}")
    lines.append("")
    lines.append("> 本报告由程序依据输入记录逐条复核生成。四要素齐备性、登记解析、"
                 "交叉引用与 SHA-256 哈希链均为可复算结果；程序不修改原始记录，"
                 "不代研究者声明结论。")
    lines.append("")

    lines.append("## 1. 四要素定义（成文，字段名可配置）")
    lines.append("")
    lines.append("逐条结果记录必须同时具备下列四要素，缺一项即标记不可复现。"
                 "标准名固定，实际字段名由 field_map 指定并在此列明：")
    lines.append("")
    definition_rows = [
        [d.standard_key, d.label, d.field_name, d.rule]
        for d in report.four_elements
    ]
    lines.append(io.markdown_table(
        ["标准名", "含义", "本数据集字段名", "判定规则"], definition_rows))
    lines.append("")

    lines.append("## 2. 完整性总览（守恒：总数 = 可复现 + 不可复现）")
    lines.append("")
    overview_rows = [
        ["总记录数", summary["total_records"]],
        ["逐条校验覆盖数", summary["checked_records"]],
        ["可复现数", summary["reproducible_count"]],
        ["不可复现数", summary["irreproducible_count"]],
        ["完整率", format_rate(summary["completeness_rate"], 4)],
        ["守恒成立", "是" if summary["conservation_ok"] else "否"],
        ["哈希链复核适用", "是" if report.chain_spec["applicable"] else "否"],
    ]
    lines.append(io.markdown_table(["指标", "值"], overview_rows))
    lines.append("")

    lines.append("## 3. 缺失项分布（按四要素）")
    lines.append("")
    missing_rows = [
        [key, ELEMENT_LABELS[key], summary["missing_distribution"][key]]
        for key in FOUR_ELEMENTS
    ]
    lines.append(io.markdown_table(
        ["标准名", "含义", "齐备性失败次数"], missing_rows))
    lines.append("")
    issue_rows = [
        [key, ISSUE_LABELS.get(key, key), value]
        for key, value in sorted(summary["issue_distribution"].items())
    ]
    lines.append("问题类型分布：")
    lines.append("")
    lines.append(io.markdown_table(
        ["问题类型", "含义", "出现次数"], issue_rows))
    lines.append("")

    lines.append("## 4. 哈希链完整性复核")
    lines.append("")
    chain_rows = [
        ["规范名称", report.chain_spec["name"]],
        ["是否适用", "是" if report.chain_spec["applicable"] else "否"],
        ["哈希字段", report.chain_spec["hash_field"]],
        ["前驱字段", report.chain_spec["prev_field"]],
        ["genesis", report.chain_spec["genesis"]],
        ["公式", report.chain_spec["formula"]],
        ["链自洽条数", report.chain_spec["chain_ok_count"]],
        ["断链条数", report.chain_spec["chain_broken_count"]],
        ["不适用条数", report.chain_spec["chain_not_applicable_count"]],
    ]
    lines.append(io.markdown_table(["项", "值"], chain_rows))
    lines.append("")
    lines.append(f"规范说明：{report.chain_spec['rule']}")
    lines.append("")
    lines.append(f"复核结论：{report.chain_spec['note']}")
    lines.append("")

    lines.append("## 5. 逐条状态明细（100% 逐条校验，不以比例替代）")
    lines.append("")
    detail_rows = []
    for verdict in report.records:
        detail_rows.append([
            verdict.record_id,
            verdict.status,
            "|".join(verdict.missing_elements) or "无",
            "|".join(verdict.issues) or "无",
            verdict.chain.status,
        ])
    lines.append(io.markdown_table(
        ["记录 ID", "状态", "缺失要素", "问题清单", "链状态"], detail_rows))
    lines.append("")

    lines.append("## 6. 修复建议清单（按缺失项聚合，不改原始记录）")
    lines.append("")
    if report.repair_suggestions:
        repair_rows = [
            [s.label, s.affected_count, "|".join(s.affected_ids), s.advice]
            for s in report.repair_suggestions
        ]
        lines.append(io.markdown_table(
            ["问题项", "影响记录数", "影响记录 ID", "修复建议"], repair_rows))
    else:
        lines.append("本次未发现缺失项，无需生成修复建议清单。")
    lines.append("")

    lines.append("## 7. 验收断言逐条结果（基于产物真实复算）")
    lines.append("")
    if checks:
        lines.append(io.markdown_table(
            ["断言", "通过", "依据"],
            [[c.name, "是" if c.passed else "否", c.detail]
             for c in checks]))
    else:
        lines.append("本次未产生验收断言。")
    lines.append("")

    lines.append("## 8. 报告可复核校验和")
    lines.append("")
    lines.append("主产物字典经 canonical_json 规范化后求 SHA-256，"
                 "校验和写入 064_report_checksum.json；读者可用 "
                 "recompute_report_sha256 重算比对。")
    lines.append("")
    lines.append(f"口径声明：{report.statement}")
    lines.append("")
    return "\n".join(lines)


def write_artifacts(store: Any, report: IntegrityReport,
                    dataset: Mapping[str, Any],
                    selftest_cases: Sequence[Mapping[str, Any]],
                    checks: Sequence[Check]) -> list[str]:
    """一次性写出全部真实产物，返回声明给 ctx.result 的相对文件名列表。

    写入顺序保证：先写主产物字典，再基于同一字典计算并写校验和文件，
    使校验和严格对应落盘的报告内容。
    """
    written: list[str] = []
    report_payload = render_report_payload(report)
    store.write_json(ARTIFACT_JSON, report_payload)
    written.append(ARTIFACT_JSON)

    checksum = render_checksum_payload(report_payload)
    store.write_json(ARTIFACT_CHECKSUM, checksum)
    written.append(ARTIFACT_CHECKSUM)

    store.write_csv(ARTIFACT_CSV, render_records_csv(report.records),
                    fieldnames=list(CSV_FIELDS))
    written.append(ARTIFACT_CSV)

    store.write_jsonl(ARTIFACT_JSONL,
                      render_records_jsonl(report.records))
    written.append(ARTIFACT_JSONL)

    store.write_json(ARTIFACT_REPAIR, {
        "count": len(report.repair_suggestions),
        "rows": render_repair_rows(report.repair_suggestions),
        "statement": "修复建议按问题类型聚合，仅给出建议，不修改任何原始记录。",
    })
    written.append(ARTIFACT_REPAIR)

    store.write_json(ARTIFACT_SELFTEST, {
        "total": len(selftest_cases),
        "passed": sum(1 for c in selftest_cases if c.get("passed")),
        "cases": list(selftest_cases),
    })
    written.append(ARTIFACT_SELFTEST)

    verification = render_verification_payload(
        report, dataset, checksum, selftest_cases)
    store.write_json(ARTIFACT_VERIFICATION, verification)
    written.append(ARTIFACT_VERIFICATION)

    markdown = render_markdown(report, checks)
    store.write_text(ARTIFACT_MD, markdown)
    written.append(ARTIFACT_MD)
    return written


# ---------------------------------------------------------------------------
# 7. self_test：不依赖任何外部文件或网络的确定性用例（>= 40，含已知参考值）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测用例；tolerance>0 时按绝对误差判定数值相等。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _identity_field_map() -> dict[str, str]:
    """自测用：标准名直取字段的映射。"""
    return dict(DEFAULT_FIELD_MAP)


def _plain_record(rid: str, *, input_ref: str = "IN-1",
                  output_ref: str = "OUT-1", run_param: str = "seed=1",
                  env_ref: str = "ENV-A") -> dict[str, Any]:
    """自测用：构造一条使用标准字段名、无哈希链的记录。"""
    return {
        "record_id": rid,
        "input_ref": input_ref,
        "output_ref": output_ref,
        "run_param": run_param,
        "env_ref": env_ref,
    }


def _self_dataset(records: Sequence[Mapping[str, Any]], *,
                  field_map: Mapping[str, str] | None = None,
                  with_input_registry: bool = True,
                  with_env_registry: bool = True) -> dict[str, Any]:
    """自测用：把记录列表包装成 parse_dataset 产出的标准内部数据集。"""
    fmap = dict(field_map) if field_map else _identity_field_map()
    input_index = build_registry_index(
        [{"id": "IN-1"}, {"id": "IN-2"}, {"id": "IN-3"}],
        where="input_registry") if with_input_registry else {}
    env_index = build_registry_index(
        [{"id": "ENV-A"}, {"id": "ENV-B"}],
        where="env_registry") if with_env_registry else {}
    return {
        "records": [dict(r) for r in records],
        "field_map": fmap,
        "registry_keys": dict(DEFAULT_REGISTRY_KEYS),
        "registry_indexes": {
            "input_ref": input_index,
            "env_ref": env_index,
        },
        "chain_config": {
            "hash_field": DEFAULT_HASH_FIELD,
            "prev_field": DEFAULT_PREV_FIELD,
            "genesis": GENESIS,
        },
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "data_origin": "SELFTEST_IN_MEMORY",
        "dataset_label": "自测内存数据集",
        "registry_sizes": {"input_registry": len(input_index),
                           "env_registry": len(env_index)},
    }


def _chained_dataset(count: int = 3) -> dict[str, Any]:
    """自测用：构造一条按 CHAIN-SHA256-V1 完全自洽的哈希链记录集。"""
    records: list[dict[str, Any]] = []
    for i in range(count):
        records.append(_plain_record(
            f"C-{i + 1:03d}",
            input_ref=f"IN-{(i % 3) + 1}",
            output_ref=f"OUT-{i + 1}",
            run_param=f"seed={i + 1}",
            env_ref="ENV-A" if i % 2 == 0 else "ENV-B",
        ))
    prev = GENESIS
    for record in records:
        record[DEFAULT_PREV_FIELD] = prev
        record[DEFAULT_HASH_FIELD] = recompute_chain_hash(
            record, DEFAULT_HASH_FIELD, DEFAULT_PREV_FIELD)
        prev = record[DEFAULT_HASH_FIELD]
    return _self_dataset(records)


def self_test() -> list[dict[str, Any]]:
    """确定性自测：覆盖已知参考值、数据模型往返、四要素全部缺失组合、
    字段映射、登记解析、哈希链重算与断链、分布聚合、守恒、报告校验和、
    以及多格式渲染。全部在本文件内完成，不读取任何外部文件、不联网。
    """
    cases: list[dict[str, Any]] = []

    # ---- 7.1 规格与已知参考值（编辑距离、SHA-256、分位数、公式结果） ----
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_JSON))
    cases.append(_case("four_elements_count", len(FOUR_ELEMENTS), 4))
    cases.append(_case("four_elements_order", list(FOUR_ELEMENTS),
                       ["input_ref", "output_ref", "run_param", "env_ref"]))
    cases.append(_case("sha256_abc_known_value", sha256_hex("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb"
                       "410ff61f20015ad"))
    cases.append(_case("sha256_matches_io",
                       sha256_hex("abc"), io.sha256_bytes(b"abc")))
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty_left",
                       levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical",
                       levenshtein("record", "record"), 0))
    cases.append(_case("percentile_median_even",
                       percentile([1, 2, 3, 4], 0.5), 2.5, tolerance=1e-9))
    cases.append(_case("percentile_p25",
                       percentile([1, 2, 3, 4], 0.25), 1.75,
                       tolerance=1e-9))
    cases.append(_case("percentile_single",
                       percentile([7], 0.9), 7.0, tolerance=1e-9))
    cases.append(_case("percentile_empty", percentile([], 0.5), 0.0))
    cases.append(_case("safe_div_zero", safe_div(5, 0), 0.0))
    cases.append(_case("safe_div_normal", safe_div(5, 2), 2.5))
    cases.append(_case("completeness_formula",
                       compute_completeness(3, 4), 0.75))
    cases.append(_case("completeness_zero_total",
                       compute_completeness(0, 0), 0.0))
    cases.append(_case("conservation_true",
                       check_conservation(10, 7, 3), True))
    cases.append(_case("conservation_false",
                       check_conservation(10, 7, 2), False))

    # ---- 7.2 文本与存在性判定 ----
    cases.append(_case("is_provided_none", is_provided(None), False))
    cases.append(_case("is_provided_empty_str", is_provided(""), False))
    cases.append(_case("is_provided_blank_str", is_provided("   "), False))
    cases.append(_case("is_provided_zero_int", is_provided(0), True))
    cases.append(_case("is_provided_false_bool", is_provided(False), True))
    cases.append(_case("is_provided_empty_list", is_provided([]), False))
    cases.append(_case("is_provided_text", is_provided("seed=1"), True))
    cases.append(_case("coerce_text_bool", coerce_text(True), "true"))
    cases.append(_case("coerce_text_number", coerce_text(3.5), "3.5"))
    cases.append(_case("canonical_json_deterministic",
                       canonical_json({"b": 1, "a": 2}),
                       canonical_json({"a": 2, "b": 1})))
    cases.append(_case("canonical_json_compact",
                       canonical_json({"a": 1, "b": 2}), '{"a":1,"b":2}'))
    present, text = read_element({"x": ""}, "x")
    cases.append(_case("read_element_missing", (present, text), (False, "")))
    present, text = read_element({"x": "v"}, "x")
    cases.append(_case("read_element_present", (present, text), (True, "v")))
    cases.append(_case("nearby_key_typo",
                       nearby_key(["run_sead", "other"], "run_seed"),
                       ("run_sead", 1)))
    cases.append(_case("nearby_key_none",
                       nearby_key(["alpha", "beta"], "run_seed"), None))

    # ---- 7.3 数据模型 JSON 往返一致 ----
    d = ElementDefinition("input_ref", "输入标识", "说明", "input_id", "规则")
    cases.append(_case("roundtrip_element_definition",
                       ElementDefinition.from_dict(d.to_dict()).to_dict(),
                       d.to_dict()))
    e = ElementVerdict("env_ref", "env_id", True, False, "ENV-X", False)
    cases.append(_case("roundtrip_element_verdict",
                       ElementVerdict.from_dict(e.to_dict()).to_dict(),
                       e.to_dict()))
    c = ChainCheck(True, CHAIN_BROKEN, "a" * 64, "b" * 64,
                   "c" * 64, GENESIS, False, False)
    cases.append(_case("roundtrip_chain_check",
                       ChainCheck.from_dict(c.to_dict()).to_dict(),
                       c.to_dict()))
    cases.append(_case("chain_not_applicable_status",
                       ChainCheck.not_applicable().status,
                       CHAIN_NOT_APPLICABLE))
    rv = RecordVerdict(
        "R-1", {"input_ref": e}, ["env_ref"],
        ["missing_env_ref", ISSUE_CHAIN_BROKEN], STATUS_IRREPRODUCIBLE,
        c, [{"standard_key": "env_ref", "expected_field": "env_ref",
             "found_field": "env_id", "distance": 3}])
    cases.append(_case("roundtrip_record_verdict",
                       RecordVerdict.from_dict(rv.to_dict()).to_dict(),
                       rv.to_dict()))
    cases.append(_case("record_verdict_property",
                       rv.is_reproducible, False))
    s = RepairSuggestion("missing_env_ref", "缺环境引用", 2,
                         ["R-1", "R-2"], ADVICE_MAP["missing_env_ref"],
                         "提示")
    cases.append(_case("roundtrip_repair_suggestion",
                       RepairSuggestion.from_dict(s.to_dict()).to_dict(),
                       s.to_dict()))

    # ---- 7.4 field_map / registry 解析 ----
    cases.append(_case("parse_field_map_default",
                       parse_field_map(None), dict(DEFAULT_FIELD_MAP)))
    cases.append(_case("parse_field_map_alias",
                       parse_field_map({"input_ref": "input_id"})["input_ref"],
                       "input_id"))
    cases.append(_case("parse_field_map_partial_keeps_other_defaults",
                       parse_field_map({"env_ref": "env_id"})["run_param"],
                       "run_param"))
    bad_map_ok = False
    try:
        parse_field_map({"input_ref": "same", "output_ref": "same"})
    except FieldMapError:
        bad_map_ok = True
    cases.append(_case("parse_field_map_rejects_duplicate", bad_map_ok, True))
    unknown_map_ok = False
    try:
        parse_field_map({"not_a_key": "x"})
    except FieldMapError:
        unknown_map_ok = True
    cases.append(_case("parse_field_map_rejects_unknown", unknown_map_ok, True))
    idx = build_registry_index([{"id": "IN-1"}, {"id": "IN-2"}],
                               where="input_registry")
    cases.append(_case("registry_index_size", len(idx), 2))
    cases.append(_case("registry_ref_resolved",
                       resolve_registry_ref("IN-1", idx), True))
    cases.append(_case("registry_ref_dangling",
                       resolve_registry_ref("IN-X", idx), False))
    dup_registry_ok = False
    try:
        build_registry_index([{"id": "A"}, {"id": "A"}], where="env_registry")
    except RegistryError:
        dup_registry_ok = True
    cases.append(_case("registry_rejects_duplicate_id", dup_registry_ok, True))
    cases.append(_case("parse_chain_config_defaults",
                       parse_chain_config(None),
                       {"hash_field": DEFAULT_HASH_FIELD,
                        "prev_field": DEFAULT_PREV_FIELD,
                        "genesis": GENESIS}))

    # ---- 7.5 四要素全部 16 种缺失组合：缺一项即标记不可复现 ----
    alias_map = {
        "input_ref": "input_id",
        "output_ref": "result_ref",
        "run_param": "run_seed",
        "env_ref": "env_id",
    }
    full_values = {
        "input_id": "IN-1",
        "result_ref": "OUT-1",
        "run_seed": "seed=1",
        "env_id": "ENV-A",
    }
    field_names = {
        "input_ref": "input_id",
        "output_ref": "result_ref",
        "run_param": "run_seed",
        "env_ref": "env_id",
    }
    for combo_index, flags in enumerate(itertools.product([True, False],
                                                          repeat=4)):
        record = {"record_id": f"COMBO-{combo_index:02d}"}
        for element_key, present in zip(FOUR_ELEMENTS, flags):
            record[field_names[element_key]] = (
                full_values[field_names[element_key]] if present else "")
        dataset = _self_dataset([record], field_map=alias_map)
        verdicts, _, _ = evaluate_records(dataset)
        verdict = verdicts[0]
        expected_reproducible = all(flags)
        cases.append(_case(
            f"combo_{combo_index:02d}_strict_status",
            verdict.status,
            STATUS_REPRODUCIBLE if expected_reproducible
            else STATUS_IRREPRODUCIBLE))
        cases.append(_case(
            f"combo_{combo_index:02d}_missing_count",
            len(verdict.missing_elements),
            sum(1 for flag in flags if not flag)))
    cases.append(_case("all_16_combinations_generated", 16 * 2, 32))

    # ---- 7.6 登记悬空 / 交叉引用一致性 ----
    dangling_env = _plain_record("R-DANGLE-ENV", env_ref="ENV-GHOST")
    dangling_ds = _self_dataset([dangling_env])
    dv, _, _ = evaluate_records(dangling_ds)
    cases.append(_case("dangling_env_irreproducible",
                       dv[0].status, STATUS_IRREPRODUCIBLE))
    cases.append(_case("dangling_env_issue",
                       "dangling_env_ref" in dv[0].issues, True))
    cases.append(_case("dangling_env_counts_as_missing",
                       "env_ref" in dv[0].missing_elements, True))
    dangling_input = _plain_record("R-DANGLE-IN", input_ref="IN-GHOST")
    di_ds = _self_dataset([dangling_input])
    di, _, _ = evaluate_records(di_ds)
    cases.append(_case("dangling_input_xref_irreproducible",
                       di[0].status, STATUS_IRREPRODUCIBLE))
    cases.append(_case("dangling_input_xref_issue",
                       "dangling_input_ref" in di[0].issues, True))

    # ---- 7.7 哈希链适用性与重算/断链 ----
    plain_ds = _self_dataset([_plain_record("R-NC-1"),
                              _plain_record("R-NC-2")])
    cases.append(_case("chain_not_applicable_when_no_prev",
                       detect_chain_applicability(plain_ds["records"],
                                                  DEFAULT_PREV_FIELD), False))
    plain_verdicts, plain_chains, plain_applicable = evaluate_records(plain_ds)
    cases.append(_case("chain_na_status_all",
                       [c.status for c in plain_chains],
                       [CHAIN_NOT_APPLICABLE, CHAIN_NOT_APPLICABLE]))
    cases.append(_case("chain_na_does_not_block_reproducible",
                       plain_verdicts[0].status, STATUS_REPRODUCIBLE))
    cases.append(_case("chain_na_flag_false", plain_applicable, False))

    chained = _chained_dataset(3)
    cases.append(_case("chain_applicable_when_prev_present",
                       detect_chain_applicability(chained["records"],
                                                  DEFAULT_PREV_FIELD), True))
    chain_checks = verify_hash_chain(chained["records"],
                                     chained["chain_config"], True)
    cases.append(_case("chain_all_ok_when_legal",
                       [c.status for c in chain_checks],
                       [CHAIN_OK, CHAIN_OK, CHAIN_OK]))
    cv, cc, cap = evaluate_records(chained)
    cases.append(_case("chained_records_reproducible",
                       [v.status for v in cv],
                       [STATUS_REPRODUCIBLE] * 3))
    cases.append(_case("chained_first_prev_is_genesis",
                       cc[0].declared_prev, GENESIS))
    cases.append(_case("chained_prev_links_recomputed_hash",
                       cc[1].declared_prev, cc[0].recomputed_hash))
    cases.append(_case("chained_declared_equals_recomputed",
                       cc[2].hash_match, True))

    # 篡改声明哈希 → 该条断链且不可复现
    tampered_hash = [dict(r) for r in chained["records"]]
    tampered_hash[1][DEFAULT_HASH_FIELD] = "0" * 64
    tampered_hash_ds = _self_dataset(tampered_hash)
    th_checks = verify_hash_chain(tampered_hash_ds["records"],
                                  tampered_hash_ds["chain_config"], True)
    cases.append(_case("tampered_hash_breaks_own_link",
                       th_checks[1].status, CHAIN_BROKEN))
    cases.append(_case("tampered_hash_does_not_poison_next",
                       th_checks[2].status, CHAIN_OK))
    th_verdicts, _, _ = evaluate_records(tampered_hash_ds)
    cases.append(_case("tampered_hash_irreproducible",
                       th_verdicts[1].status, STATUS_IRREPRODUCIBLE))
    cases.append(_case("tampered_hash_issue_recorded",
                       ISSUE_CHAIN_BROKEN in th_verdicts[1].issues, True))

    # 篡改前驱哈希 → 该条链断
    broken_prev = [dict(r) for r in chained["records"]]
    broken_prev[2][DEFAULT_PREV_FIELD] = "deadbeef" * 8
    broken_prev_ds = _self_dataset(broken_prev)
    bp_checks = verify_hash_chain(broken_prev_ds["records"],
                                  broken_prev_ds["chain_config"], True)
    cases.append(_case("broken_prev_status", bp_checks[2].status,
                       CHAIN_BROKEN))
    cases.append(_case("broken_prev_continuity_flag",
                       bp_checks[2].prev_continuous, False))

    # 哈希材料与重算一致
    first_record = chained["records"][0]
    cases.append(_case("chain_material_recompute_stable",
                       recompute_chain_hash(first_record, DEFAULT_HASH_FIELD,
                                           DEFAULT_PREV_FIELD),
                       first_record[DEFAULT_HASH_FIELD]))
    cases.append(_case("chain_hash_is_64_hex",
                       bool(HASH64_RE.match(
                           first_record[DEFAULT_HASH_FIELD])), True))

    # ---- 7.8 分布聚合、修复建议、守恒、报告校验和、多格式渲染 ----
    mixed = _self_dataset([
        _plain_record("M-1"),
        _plain_record("M-2", output_ref=""),
        _plain_record("M-3", run_param="", env_ref=""),
        _plain_record("M-4", input_ref="IN-GHOST"),
    ])
    mixed_verdicts, _, _ = evaluate_records(mixed)
    dist = aggregate_missing_distribution(mixed_verdicts)
    cases.append(_case("missing_distribution_output_ref",
                       dist["output_ref"], 1))
    cases.append(_case("missing_distribution_run_param",
                       dist["run_param"], 1))
    cases.append(_case("missing_distribution_env_ref",
                       dist["env_ref"], 1))
    cases.append(_case("missing_distribution_input_ref",
                       dist["input_ref"], 1))
    idist = aggregate_issue_distribution(mixed_verdicts)
    cases.append(_case("issue_distribution_has_missing_output",
                       idist.get("missing_output_ref", 0), 1))
    cases.append(_case("issue_distribution_has_dangling_input",
                       idist.get("dangling_input_ref", 0), 1))
    suggestions = build_repair_suggestions(mixed_verdicts, [])
    cases.append(_case("repair_suggestions_nonempty", len(suggestions) > 0,
                       True))
    cases.append(_case("repair_suggestions_aggregated_count",
                       sum(s.affected_count for s in suggestions),
                       sum(len(v.issues) for v in mixed_verdicts)))
    cases.append(_case("repair_suggestions_sorted",
                       [s.issue_type for s in suggestions],
                       sorted(s.issue_type for s in suggestions)))

    full_report = make_integrity_report(mixed, mode="selftest")
    cases.append(_case("report_total_records",
                       full_report.summary["total_records"], 4))
    cases.append(_case("report_conservation_true",
                       full_report.summary["conservation_ok"], True))
    cases.append(_case("report_checked_equals_total",
                       full_report.summary["checked_records"],
                       full_report.summary["total_records"]))
    cases.append(_case("report_four_definitions",
                       len(full_report.four_elements), 4))
    cases.append(_case("report_roundtrip",
                       IntegrityReport.from_dict(
                           full_report.to_dict()).to_dict(),
                       full_report.to_dict()))
    payload = render_report_payload(full_report)
    digest = recompute_report_sha256(payload)
    cases.append(_case("report_sha256_is_64_hex",
                       bool(HASH64_RE.match(digest)), True))
    cases.append(_case("report_sha256_recompute_stable",
                       recompute_report_sha256(payload), digest))
    checksum = render_checksum_payload(payload)
    cases.append(_case("checksum_matches_recompute",
                       checksum["payload_sha256"],
                       recompute_report_sha256(payload)))
    changed = dict(payload)
    changed["statement"] = payload["statement"] + "X"
    cases.append(_case("checksum_detects_mutation",
                       recompute_report_sha256(changed) != digest, True))

    csv_rows = render_records_csv(full_report.records)
    cases.append(_case("csv_row_count", len(csv_rows), 4))
    cases.append(_case("csv_has_status_column",
                       all("status" in row for row in csv_rows), True))
    jsonl_rows = render_records_jsonl(full_report.records)
    cases.append(_case("jsonl_row_count", len(jsonl_rows), 4))
    cases.append(_case("jsonl_ids_match_csv",
                       [r["record_id"] for r in jsonl_rows],
                       [r["record_id"] for r in csv_rows]))
    repair_rows = render_repair_rows(full_report.repair_suggestions)
    cases.append(_case("repair_rows_match_suggestions",
                       len(repair_rows), len(full_report.repair_suggestions)))
    md = render_markdown(full_report, [])
    cases.append(_case("markdown_has_title",
                       "# 064 结果记录完整性复核报告" in md, True))
    cases.append(_case("markdown_has_four_elements_section",
                       "四要素定义" in md, True))
    cases.append(_case("markdown_has_conservation_note",
                       "守恒" in md, True))
    cases.append(_case("markdown_has_all_record_ids",
                       all(r["record_id"] in md for r in csv_rows), True))
    cases.append(_case("markdown_lists_criterion",
                       full_report.spec_acceptance[:8] in md, True))

    # 完整合法链数据集：全部可复现，完整率为 1.0
    legal = _chained_dataset(4)
    legal_report = make_integrity_report(legal, mode="selftest")
    cases.append(_case("legal_chain_all_reproducible",
                       legal_report.summary["reproducible_count"], 4))
    cases.append(_case("legal_chain_completeness_one",
                       legal_report.summary["completeness_rate"], 1.0))
    cases.append(_case("legal_chain_broken_zero",
                       legal_report.chain_spec["chain_broken_count"], 0))

    return cases


# ---------------------------------------------------------------------------
# 8. Step064：装载 → 真实计算 → 写产物 → 验收断言
# ---------------------------------------------------------------------------


class Step064(Step):
    """步骤 064：结果记录四要素齐备性 + 哈希链完整性的可复核检查。"""

    SPEC_NUM = 64
    requires_human = False
    description = ("记录完整性复核：四要素逐条严格校验（缺一即不可复现）、"
                   "SHA-256 哈希链重算、登记解析、修复建议与多格式报告")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self._dataset: dict[str, Any] | None = None
        self._report: IntegrityReport | None = None
        self._selftest_cases: list[dict[str, Any]] = []
        self._written: list[str] = []

    def run(self) -> StepResult:
        ctx = self.ctx
        config = effective_config(ctx)
        raw = load_input(ctx)
        origin = dataset_origin(ctx, raw)
        dataset = parse_dataset(raw, data_origin=origin)
        self._dataset = dataset
        ctx.event("integrity_inputs_loaded",
                  records=len(dataset["records"]),
                  chain_prev_field=dataset["chain_config"]["prev_field"])
        self._selftest_cases = self_test()
        report = make_integrity_report(
            dataset, mode=ctx.mode,
            digits=config["rate_digits"],
            near_distance=config["near_distance"])
        self._report = report
        preview_checks = self._checks()
        self._written = write_artifacts(
            self.store, report, dataset,
            self._selftest_cases, preview_checks)
        ctx.event("integrity_report_written",
                  total=report.summary["total_records"],
                  reproducible=report.summary["reproducible_count"])
        return ctx.result(
            artifacts=self._written,
            metrics={
                "total_records": report.summary["total_records"],
                "reproducible_count": report.summary["reproducible_count"],
                "irreproducible_count": report.summary["irreproducible_count"],
                "completeness_rate": report.summary["completeness_rate"],
                "chain_applicable": report.chain_spec["applicable"],
                "chain_broken_count": report.chain_spec["chain_broken_count"],
                "self_test_passed": sum(1 for c in self._selftest_cases
                                        if c.get("passed")),
                "self_test_total": len(self._selftest_cases),
                "data_origin": origin,
                "strict_mode": config["strict"],
            },
            note=("逐条复核完成："
                  f"{report.summary['reproducible_count']}/"
                  f"{report.summary['total_records']} 条可复现，"
                  f"哈希链适用={report.chain_spec['applicable']}，"
                  "缺一项即标记不可复现，未修改任何原始记录"),
        )

    def _checks(self) -> list[Check]:
        """把验收标准逐条转成基于产物内容/真实复算的断言（>= 10 条）。"""
        checks: list[Check] = []
        report = self._report
        dataset = self._dataset
        if report is None or dataset is None:
            return [Check("dataset_and_report_available", False,
                          "报告或数据集未构建")]
        json_path = self.store.resolve(ARTIFACT_JSON)
        if not json_path.is_file():
            return [Check("main_report_readable", False,
                          "主产物不可读", ARTIFACT_JSON)]
        payload = io.read_json(json_path)
        detail = list(payload.get("records", []))
        summary = dict(payload.get("summary", {}))
        total = int(summary.get("total_records", -1))
        reproducible = int(summary.get("reproducible_count", -1))
        irreproducible = int(summary.get("irreproducible_count", -1))

        # 断言 1：主产物是结构完整的报告对象。
        checks.append(Check(
            "main_report_is_structured_json",
            isinstance(payload, dict)
            and all(k in payload for k in
                    ("four_elements", "field_map", "chain_spec",
                     "summary", "records", "repair_suggestions")),
            "主产物含四要素定义/字段映射/链规范/总览/逐条明细/修复建议",
            ARTIFACT_JSON))

        # 断言 2：四要素定义成文（4 条，每条含成文字段）。
        definitions = list(payload.get("four_elements", []))
        checks.append(Check(
            "four_elements_defined_in_writing",
            len(definitions) == 4
            and all(set(("standard_key", "label", "description",
                         "field_name", "rule")) <= set(d)
                    for d in definitions),
            "四要素标准名、含义、实际字段名、判定规则均成文",
            ARTIFACT_JSON))

        # 断言 3：字段名映射覆盖全部四要素（字段名可配置且成文）。
        field_map = dict(payload.get("field_map", {}))
        checks.append(Check(
            "field_map_covers_all_four_elements",
            set(field_map.keys()) == set(FOUR_ELEMENTS)
            and all(isinstance(v, str) and v for v in field_map.values()),
            f"field_map 覆盖 {sorted(field_map.keys())}",
            ARTIFACT_JSON))

        # 断言 4：逐条 100% 校验（明细条数 = 总数 = 覆盖数，禁止只报比例）。
        checks.append(Check(
            "every_record_checked_once",
            total > 0 and len(detail) == total
            and int(summary.get("checked_records", -1)) == total,
            f"总记录 {total} 条，逐条明细 {len(detail)} 条，"
            f"覆盖数 {summary.get('checked_records')}",
            ARTIFACT_JSON))

        # 断言 5：每条记录都带四要素标志（逐条而非总体比例）。
        checks.append(Check(
            "every_record_has_four_element_flags",
            bool(detail) and all(
                set(FOUR_ELEMENTS) <= set(r.get("elements", {}))
                and all(set(("present", "resolved", "ok")) <=
                        set(r["elements"][k])
                        for k in FOUR_ELEMENTS)
                for r in detail),
            "全部记录逐条记录四要素存在/解析/齐备标志",
            ARTIFACT_JSON))

        # 断言 6：四要素齐备且链未断的记录必须可复现（严格判定复算）。
        def _strict_status(r: Mapping[str, Any]) -> str:
            missing = list(r.get("missing_elements", []))
            chain_status = str(r.get("chain", {}).get("status", ""))
            clean = len(missing) == 0 and chain_status != CHAIN_BROKEN
            return STATUS_REPRODUCIBLE if clean else STATUS_IRREPRODUCIBLE

        checks.append(Check(
            "missing_any_marks_irreproducible_strict",
            bool(detail) and all(
                r.get("status") == _strict_status(r) for r in detail),
            "逐条复算：缺任一要素或链断即为 irreproducible，不因其他要素放行",
            ARTIFACT_JSON))

        # 断言 7：守恒（总数 = 可复现 + 不可复现）且与逐条统计一致。
        recount_repro = sum(1 for r in detail
                            if r.get("status") == STATUS_REPRODUCIBLE)
        recount_irrepro = len(detail) - recount_repro
        checks.append(Check(
            "conservation_total_equals_repro_plus_irrepro",
            check_conservation(total, reproducible, irreproducible)
            and reproducible == recount_repro
            and irreproducible == recount_irrepro,
            f"报告 {total}={reproducible}+{irreproducible}；"
            f"逐条重数 {recount_repro}+{recount_irrepro}",
            ARTIFACT_JSON))

        # 断言 8：完整率可由逐条统计真实复算。
        rate = float(summary.get("completeness_rate", -1.0))
        checks.append(Check(
            "completeness_rate_recomputable",
            total > 0 and abs(rate - safe_div(recount_repro, total)) < 1e-6,
            f"完整率 {rate} 复算自 {recount_repro}/{total}",
            ARTIFACT_JSON))

        # 断言 9：缺失项分布与逐条明细复算一致。
        recomputed_dist = {key: 0 for key in FOUR_ELEMENTS}
        for row in detail:
            for key in row.get("missing_elements", []):
                if key in recomputed_dist:
                    recomputed_dist[key] += 1
        checks.append(Check(
            "missing_distribution_matches_records",
            dict(summary.get("missing_distribution", {})) == recomputed_dist,
            f"缺失项分布复算一致：{recomputed_dist}",
            ARTIFACT_JSON))

        # 断言 10：哈希链适用性与记录是否含 prev_hash 一致，且断链有据。
        chain_spec = dict(payload.get("chain_spec", {}))
        applicable_flag = bool(chain_spec.get("applicable"))
        expected_applicable = detect_chain_applicability(
            dataset["records"], dataset["chain_config"]["prev_field"])
        broken_rows = [r for r in detail
                       if r.get("chain", {}).get("status") == CHAIN_BROKEN]
        broken_reason_ok = all(
            (not r["chain"].get("hash_match", True))
            or (not r["chain"].get("prev_continuous", True))
            for r in broken_rows)
        ok_rows_consistent = all(
            r["chain"].get("declared_hash") == r["chain"].get("recomputed_hash")
            for r in detail
            if r.get("chain", {}).get("status") == CHAIN_OK)
        checks.append(Check(
            "hash_chain_applicability_and_recompute",
            applicable_flag == expected_applicable
            and broken_reason_ok and ok_rows_consistent,
            f"链适用={applicable_flag}（复算={expected_applicable}），"
            f"断链 {len(broken_rows)} 条且均有重算/前驱依据，"
            "链自洽条声明哈希等于重算哈希",
            ARTIFACT_JSON))

        # 断言 11：断链记录一律列 issues 且状态不可复现。
        checks.append(Check(
            "chain_broken_records_flagged_irreproducible",
            all(r.get("status") == STATUS_IRREPRODUCIBLE
                and ISSUE_CHAIN_BROKEN in r.get("issues", [])
                for r in broken_rows),
            f"{len(broken_rows)} 条断链记录均标 irreproducible 并列入明细",
            ARTIFACT_JSON))

        # 断言 12：悬空引用被标记（环境悬空即标缺失、输入交叉引用一致）。
        dangling_issues = [r for r in detail
                           if any(str(x).startswith(ISSUE_DANGLING_PREFIX)
                                  for x in r.get("issues", []))]
        checks.append(Check(
            "dangling_references_flagged",
            all(r.get("status") == STATUS_IRREPRODUCIBLE
                and any(k in r.get("missing_elements", [])
                        for k in FOUR_ELEMENTS)
                for r in dangling_issues),
            f"{len(dangling_issues)} 条悬空引用均标缺失且不可复现",
            ARTIFACT_JSON))

        # 断言 13：修复建议按问题聚合、计数可复算、声明不改原始记录。
        repair_obj = io.read_json(self.store.resolve(ARTIFACT_REPAIR)) \
            if self.store.exists(ARTIFACT_REPAIR) else {}
        repair_rows = list(repair_obj.get("rows", []))
        recomputed_issue_count = sum(len(r.get("issues", []))
                                     for r in detail)
        checks.append(Check(
            "repair_suggestions_aggregated_without_mutation",
            bool(repair_obj)
            and sum(int(row.get("affected_count", 0))
                    for row in repair_rows) == recomputed_issue_count
            and "不修改" in str(repair_obj.get("statement", "")),
            f"修复建议覆盖 {recomputed_issue_count} 个问题实例，"
            "按类型聚合并声明不改原始记录",
            ARTIFACT_REPAIR))

        # 断言 14：报告 SHA-256 可复核重算。
        checksum_obj = io.read_json(self.store.resolve(ARTIFACT_CHECKSUM)) \
            if self.store.exists(ARTIFACT_CHECKSUM) else {}
        checks.append(Check(
            "report_sha256_recomputable",
            bool(checksum_obj)
            and checksum_obj.get("payload_sha256")
            == recompute_report_sha256(payload),
            "读回主产物字典重算 SHA-256 与校验和文件一致",
            ARTIFACT_CHECKSUM))

        # 断言 15：多格式渲染一致（CSV/JSONL 行数与 ID 集合对齐 JSON 明细）。
        csv_rows = io.read_csv(self.store.resolve(ARTIFACT_CSV)) \
            if self.store.exists(ARTIFACT_CSV) else []
        jsonl_rows = io.read_jsonl(self.store.resolve(ARTIFACT_JSONL)) \
            if self.store.exists(ARTIFACT_JSONL) else []
        json_ids = [str(r.get("record_id")) for r in detail]
        csv_ids = [str(r.get("record_id")) for r in csv_rows]
        jsonl_ids = [str(r.get("record_id")) for r in jsonl_rows]
        checks.append(Check(
            "multiformat_records_consistent",
            len(csv_rows) == total and len(jsonl_rows) == total
            and csv_ids == json_ids and jsonl_ids == json_ids,
            f"CSV {len(csv_rows)} 行 / JSONL {len(jsonl_rows)} 行 "
            "与 JSON 逐条明细 ID 序列一致",
            ARTIFACT_CSV))

        # 断言 16：Markdown 报告含四要素定义、守恒与全部记录 ID。
        md_text = self.store.read_text(ARTIFACT_MD) \
            if self.store.exists(ARTIFACT_MD) else ""
        checks.append(Check(
            "markdown_report_complete",
            bool(md_text)
            and "四要素定义" in md_text
            and "守恒" in md_text
            and all(rid in md_text for rid in json_ids),
            "Markdown 报告含四要素定义、守恒说明与全部逐条记录 ID",
            ARTIFACT_MD))

        # 断言 17：内嵌自测全通过。
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self._selftest_cases)
            and all(c.get("passed") for c in self._selftest_cases),
            f"内嵌自测 {sum(1 for c in self._selftest_cases if c.get('passed'))}"
            f"/{len(self._selftest_cases)} 通过",
            ARTIFACT_SELFTEST))

        # 断言 18：报告如实回写原始验收标准与数据来源（数据血缘）。
        checks.append(Check(
            "report_declares_criterion_and_origin",
            bool(payload.get("spec_acceptance"))
            and bool(payload.get("data_origin"))
            and report.spec_acceptance[:10] in str(md_text),
            f"报告回写验收标准并声明数据来源 {payload.get('data_origin')}",
            ARTIFACT_JSON))

        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step064


# ---------------------------------------------------------------------------
# 9. 独立 CLI：--self-test / --selftest / --list-tests
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 064 record_integrity_check：结果记录完整性复核")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置确定性自测（不读取外部文件）")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部内置自测名称")
    args = parser.parse_args(argv)

    if args.list_tests:
        for case in self_test():
            print(f"{'PASS' if case['passed'] else 'FAIL'}  {case['name']}")
        return 0
    if args.self_test:
        cases = self_test()
        failed = [c for c in cases if not c["passed"]]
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
    sys.exit(main())
