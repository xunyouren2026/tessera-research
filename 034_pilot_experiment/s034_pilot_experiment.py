# -*- coding: utf-8 -*-
"""步骤 034/100 · pilot_experiment（试点实验：小样本跑通完整链路）。

规格（来自 steps_data.py，本模块不复制假规格）：
    职责  : 小样本跑通完整链路
    输入  : 033 + 029 数据
    输出  : pilot 运行记录 + 产物
    产物  : outputs/034_pilot_logs/（目录型）
    验收  : 端到端跑通；每步有日志；失败有记录（不静默）

本模块真实实现一条**确定性、可复现、可追溯**的端到端流水线 pilot：

* 六阶段状态机：输入装载 -> 校验 -> 结构化 -> 标注 -> 复核 -> 汇总。
  每个阶段都是一个真实函数，真的被调用、真的做计算、真的产出结构化输出，
  而不是把状态写成常量；执行顺序由阶段依赖 DAG 的拓扑排序决定。
* 每阶段一条日志：时间戳、阶段 ID、输入哈希、输出哈希、耗时、状态、消息，
  并附带前一阶段链头参与的 SHA-256 哈希链（前一条哈希参与下一条计算）。
* 失败显式捕获：阶段函数抛出的任何异常都被 runner 捕获，登记为失败日志与
  独立的失败明细（含异常类型/阶段/原因/上下文），异常绝不静默吞掉；
  失败阶段产出降级输出，下游阶段继续真实执行，保证链路端到端跑通。
* 日志守恒：执行阶段数 = 成功日志数 + 失败日志数，逐条复算校验。
* 断点续跑：记录已完成阶段、链头、续跑点，支持从断点状态继续。
* 目录型产物：目录内写多个真实文件（JSONL / Markdown / CSV / JSON），
  外加 _index.json 列出目录内每个文件的 SHA-256。

明确不做的事：
    * 不代替真实实验系统执行；这里是对 pilot 链路各阶段的真实计算与留痕。
    * 不把"跑过"说成"通过"：失败阶段在日志、失败明细与汇总里都显式存在。
    * 不代写研究判定、不伪造数据；合成自检材料不冒充真实实验产物。

独立运行：
    python 034_pilot_experiment/s034_pilot_experiment.py --self-test
    python 034_pilot_experiment/s034_pilot_experiment.py --list-tests
    python 034_pilot_experiment/s034_pilot_experiment.py --selftest
    python -m research_agent run 34 --selftest
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys as _sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from io import StringIO as _StringIO
from pathlib import Path as _Path
from typing import Any, Callable, Mapping, Sequence

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、正则与可覆盖的方法学默认参数
# ---------------------------------------------------------------------------

STEP_NUM = 34
SLUG = "pilot_experiment"
ARTIFACT_DIR = "034_pilot_logs"
INPUT_NAME = "034_input"
RESUME_INPUT_NAME = "034_resume"

# 目录型产物内的真实文件
F_RUN_LOG = f"{ARTIFACT_DIR}/034_run_log.jsonl"
F_STAGE_MD = f"{ARTIFACT_DIR}/034_stage_report.md"
F_STAGE_CSV = f"{ARTIFACT_DIR}/034_stage_records.csv"
F_SUMMARY = f"{ARTIFACT_DIR}/034_run_summary.json"
F_FAILURES = f"{ARTIFACT_DIR}/034_failures.json"
F_DAG = f"{ARTIFACT_DIR}/034_pipeline_dag.json"
F_CHAIN = f"{ARTIFACT_DIR}/034_hash_chain.json"
F_RESUME = f"{ARTIFACT_DIR}/034_resume_state.json"
F_INDEX = f"{ARTIFACT_DIR}/_index.json"

# 目录外的辅助产物
F_SELFTEST = "034_self_test.json"
F_VERIFICATION = "034_verification.json"

LOG_STATUSES = ("success", "failed")
STAGE_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
HASH_RE = re.compile(r"^[0-9a-f]{64}$")
GENESIS_LABEL = "034_PILOT_GENESIS_V1"
DEFAULT_SEED = 20261115
DEFAULT_STEP_MS = 7.0
DEFAULT_MIN_RECORDS = 4
DEFAULT_ALLOWED_GROUPS = ("A", "B", "C")
BASE_DATETIME = datetime(2026, 1, 1, 9, 0, 0, tzinfo=timezone.utc)
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

CSV_FIELDS = (
    "seq", "stage_id", "label", "ts", "input_hash", "output_hash",
    "elapsed_ms", "wall_ms", "status", "message", "prev_hash",
    "record_hash", "error_type", "reason",
)

# 内置的六阶段依赖 DAG（带一处分叉与一处汇合，是真正的有向无环图）。
# 输入材料可用 pipeline 字段覆盖；解析与拓扑合法性一律真实计算。
DEFAULT_STAGES: tuple[dict[str, Any], ...] = (
    {"stage_id": "load", "label": "输入装载", "kind": "io", "depends_on": []},
    {"stage_id": "validate", "label": "校验", "kind": "check",
     "depends_on": ["load"]},
    {"stage_id": "structure", "label": "结构化", "kind": "transform",
     "depends_on": ["validate"]},
    {"stage_id": "annotate", "label": "标注", "kind": "transform",
     "depends_on": ["validate"]},
    {"stage_id": "review", "label": "复核", "kind": "check",
     "depends_on": ["structure", "annotate"]},
    {"stage_id": "aggregate", "label": "汇总", "kind": "reduce",
     "depends_on": ["review"]},
)


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学默认参数，允许被 ctx.config_value() 覆盖。"""
    groups = ctx.config_value("pilot_allowed_groups", DEFAULT_ALLOWED_GROUPS)
    return {
        "seed": int(ctx.config_value("pilot_seed", DEFAULT_SEED)),
        "step_ms": float(ctx.config_value("pilot_step_ms", DEFAULT_STEP_MS)),
        "min_records": int(ctx.config_value("pilot_min_records",
                                           DEFAULT_MIN_RECORDS)),
        "allowed_groups": tuple(groups),
    }


# ---------------------------------------------------------------------------
# 1. 领域异常类（区分输入不合规与程序/结构错误）
# ---------------------------------------------------------------------------


class PilotInputError(ValueError):
    """pilot 输入材料缺失或结构不合法。"""


class StageValidationError(ValueError):
    """校验阶段发现样本记录不合规；实例可携带违规明细与合规子集。"""


class DAGError(ValueError):
    """阶段依赖图非法：环、未知依赖、重复 ID 或非法阶段名。"""


class StageExecutionError(RuntimeError):
    """阶段函数运行期错误，用于分类与显式登记。"""


class HashChainError(RuntimeError):
    """逐条日志的 SHA-256 哈希链断裂。"""


class ResumeStateError(ValueError):
    """断点续跑状态不合法。"""


# ---------------------------------------------------------------------------
# 2. dataclass 数据模型（每个都有 to_dict / from_dict，JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class StageSpec:
    """阶段定义：唯一 ID、显示标签、类型、依赖列表、备注。"""

    stage_id: str
    label: str = ""
    kind: str = "process"
    depends_on: list[str] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage_id": self.stage_id,
            "label": self.label,
            "kind": self.kind,
            "depends_on": list(self.depends_on),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StageSpec":
        return cls(
            stage_id=str(payload.get("stage_id", "")),
            label=str(payload.get("label", "")),
            kind=str(payload.get("kind", "process")),
            depends_on=[str(x) for x in payload.get("depends_on", [])],
            note=str(payload.get("note", "")),
        )


@dataclass
class LogEntry:
    """单阶段日志条目：含时间戳、阶段 ID、输入输出哈希、耗时、状态、消息与链。"""

    seq: int
    stage_id: str
    label: str
    ts: str
    input_hash: str
    output_hash: str
    elapsed_ms: float
    wall_ms: float
    status: str
    message: str
    prev_hash: str
    record_hash: str
    error_type: str = ""
    reason: str = ""
    context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "stage_id": self.stage_id,
            "label": self.label,
            "ts": self.ts,
            "input_hash": self.input_hash,
            "output_hash": self.output_hash,
            "elapsed_ms": self.elapsed_ms,
            "wall_ms": self.wall_ms,
            "status": self.status,
            "message": self.message,
            "prev_hash": self.prev_hash,
            "record_hash": self.record_hash,
            "error_type": self.error_type,
            "reason": self.reason,
            "context": dict(self.context),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LogEntry":
        return cls(
            seq=int(payload.get("seq", 0)),
            stage_id=str(payload.get("stage_id", "")),
            label=str(payload.get("label", "")),
            ts=str(payload.get("ts", "")),
            input_hash=str(payload.get("input_hash", "")),
            output_hash=str(payload.get("output_hash", "")),
            elapsed_ms=float(payload.get("elapsed_ms", 0.0)),
            wall_ms=float(payload.get("wall_ms", 0.0)),
            status=str(payload.get("status", "")),
            message=str(payload.get("message", "")),
            prev_hash=str(payload.get("prev_hash", "")),
            record_hash=str(payload.get("record_hash", "")),
            error_type=str(payload.get("error_type", "")),
            reason=str(payload.get("reason", "")),
            context=dict(payload.get("context", {})),
        )

    def chain_core(self) -> dict[str, Any]:
        """参与哈希链计算的确定性字段；排除真实墙钟耗时与结果哈希本身。"""
        return {
            "seq": self.seq,
            "stage_id": self.stage_id,
            "label": self.label,
            "ts": self.ts,
            "input_hash": self.input_hash,
            "output_hash": self.output_hash,
            "elapsed_ms": self.elapsed_ms,
            "status": self.status,
            "message": self.message,
            "prev_hash": self.prev_hash,
            "error_type": self.error_type,
            "reason": self.reason,
            "context": dict(self.context),
        }


@dataclass
class FailureRecord:
    """失败显式记录：类型、阶段、原因、上下文、时间、输入哈希。"""

    failure_id: str
    seq: int
    stage_id: str
    error_type: str
    reason: str
    context: dict[str, Any]
    ts: str
    input_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "failure_id": self.failure_id,
            "seq": self.seq,
            "stage_id": self.stage_id,
            "error_type": self.error_type,
            "reason": self.reason,
            "context": dict(self.context),
            "ts": self.ts,
            "input_hash": self.input_hash,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FailureRecord":
        return cls(
            failure_id=str(payload.get("failure_id", "")),
            seq=int(payload.get("seq", 0)),
            stage_id=str(payload.get("stage_id", "")),
            error_type=str(payload.get("error_type", "")),
            reason=str(payload.get("reason", "")),
            context=dict(payload.get("context", {})),
            ts=str(payload.get("ts", "")),
            input_hash=str(payload.get("input_hash", "")),
        )


@dataclass
class RunState:
    """断点续跑状态：已完成阶段、当前链头、续跑点、是否可续跑。"""

    seed: int
    completed: list[str] = field(default_factory=list)
    chain_head: str = ""
    resume_point: str = ""
    can_resume: bool = False
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "completed": list(self.completed),
            "chain_head": self.chain_head,
            "resume_point": self.resume_point,
            "can_resume": self.can_resume,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RunState":
        return cls(
            seed=int(payload.get("seed", DEFAULT_SEED)),
            completed=[str(x) for x in payload.get("completed", [])],
            chain_head=str(payload.get("chain_head", "")),
            resume_point=str(payload.get("resume_point", "")),
            can_resume=bool(payload.get("can_resume", False)),
            updated_at=str(payload.get("updated_at", "")),
        )

    @classmethod
    def fresh(cls, seed: int) -> "RunState":
        return cls(seed=int(seed), completed=[], chain_head="",
                   resume_point="", can_resume=False,
                   updated_at=io.utc_now_iso())

    def mark_done(self, stage_id: str, chain_head: str) -> None:
        if stage_id not in self.completed:
            self.completed.append(stage_id)
        self.chain_head = chain_head
        self.updated_at = io.utc_now_iso()


@dataclass
class StageOutcome:
    """阶段输出摘要：状态、字段数、记录数、是否降级、输出摘要哈希。"""

    stage_id: str
    status: str
    field_count: int
    record_count: int
    degraded: bool
    digest: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage_id": self.stage_id,
            "status": self.status,
            "field_count": self.field_count,
            "record_count": self.record_count,
            "degraded": self.degraded,
            "digest": self.digest,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StageOutcome":
        return cls(
            stage_id=str(payload.get("stage_id", "")),
            status=str(payload.get("status", "")),
            field_count=int(payload.get("field_count", 0)),
            record_count=int(payload.get("record_count", 0)),
            degraded=bool(payload.get("degraded", False)),
            digest=str(payload.get("digest", "")),
        )


@dataclass
class PilotRun:
    """一次完整 pilot 运行：日志、失败、阶段摘要、状态、汇总、数据来源。"""

    seed: int
    pilot_id: str
    base_time: str
    genesis: str
    order: list[str] = field(default_factory=list)
    logs: list[LogEntry] = field(default_factory=list)
    failures: list[FailureRecord] = field(default_factory=list)
    outcomes: list[StageOutcome] = field(default_factory=list)
    state: RunState = field(default_factory=lambda: RunState.fresh(DEFAULT_SEED))
    summary: dict[str, Any] = field(default_factory=dict)
    data_origin: str = "RESEARCHER_INPUT"

    def to_dict(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "pilot_id": self.pilot_id,
            "base_time": self.base_time,
            "genesis": self.genesis,
            "order": list(self.order),
            "logs": [e.to_dict() for e in self.logs],
            "failures": [f.to_dict() for f in self.failures],
            "outcomes": [o.to_dict() for o in self.outcomes],
            "state": self.state.to_dict(),
            "summary": dict(self.summary),
            "data_origin": self.data_origin,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PilotRun":
        return cls(
            seed=int(payload.get("seed", DEFAULT_SEED)),
            pilot_id=str(payload.get("pilot_id", "")),
            base_time=str(payload.get("base_time", "")),
            genesis=str(payload.get("genesis", "")),
            order=[str(x) for x in payload.get("order", [])],
            logs=[LogEntry.from_dict(x) for x in payload.get("logs", [])],
            failures=[FailureRecord.from_dict(x)
                      for x in payload.get("failures", [])],
            outcomes=[StageOutcome.from_dict(x)
                      for x in payload.get("outcomes", [])],
            state=RunState.from_dict(payload.get("state", {})),
            summary=dict(payload.get("summary", {})),
            data_origin=str(payload.get("data_origin", "RESEARCHER_INPUT")),
        )


# ---------------------------------------------------------------------------
# 3. 内联真实工具函数与数值内核
# ---------------------------------------------------------------------------


def sha256_text(text: str) -> str:
    """对 UTF-8 文本求 SHA-256。"""
    return io.sha256_bytes(text.encode("utf-8"))


def canonical_hash(obj: Any) -> str:
    """对任意可序列化对象求确定性 SHA-256（键排序、紧凑 JSON）。"""
    return io.sha256_obj(obj)


def is_sha256_hex(text: str) -> bool:
    """判断字符串是否为 64 位小写十六进制 SHA-256。"""
    return bool(HASH_RE.match(text))


def levenshtein(left: str, right: str) -> int:
    """纯 Python 编辑距离（动态规划），用于日志消息规范化程度参考。"""
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, lc in enumerate(left, 1):
        current = [i]
        for j, rc in enumerate(right, 1):
            cost = 0 if lc == rc else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[-1]


def normal_cdf(x: float) -> float:
    """标准正态 CDF：0.5*(1+erf(x/sqrt(2)))，标准库 math.erf 实现。"""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def chi2_sf_df1(x: float) -> float:
    """自由度为 1 的卡方生存函数：erfc(sqrt(x/2))。"""
    return math.erfc(math.sqrt(x / 2.0))


def safe_message(text: Any, limit: int = 240) -> str:
    """把任意文本压成单行并限长，便于写入日志与失败明细。"""
    flat = " ".join(str(text).split())
    if len(flat) > limit:
        return flat[:limit - 1] + "…"
    return flat


def normalize_stage_id(raw: str) -> str:
    """阶段 ID 规范化（小写去空白）；不合法则抛 DAGError。"""
    sid = str(raw).strip().lower()
    if not STAGE_ID_RE.match(sid):
        raise DAGError(f"非法阶段 ID：{raw!r}（仅允许小写字母开头与数字下划线）")
    return sid


def parse_stages(raw: Any) -> list[StageSpec]:
    """把输入里的 pipeline 清单解析为 StageSpec 列表，做结构校验。"""
    if not isinstance(raw, (list, tuple)) or not raw:
        raise PilotInputError("pipeline 阶段清单必须是非空数组")
    stages: list[StageSpec] = []
    for index, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise PilotInputError(f"pipeline 第 {index} 项不是对象")
        sid = normalize_stage_id(str(item.get("stage_id", "")))
        deps = item.get("depends_on", [])
        if not isinstance(deps, (list, tuple)):
            raise PilotInputError(f"阶段 {sid} 的 depends_on 必须是数组")
        stages.append(StageSpec(
            stage_id=sid,
            label=str(item.get("label", sid)),
            kind=str(item.get("kind", "process")),
            depends_on=[str(d) for d in deps],
            note=str(item.get("note", "")),
        ))
    return stages


def validate_dag(stages: Sequence[StageSpec]) -> tuple[dict[str, int],
                                                       dict[str, StageSpec],
                                                       list[str]]:
    """校验阶段 ID、重复、未知依赖、自依赖；返回索引表、ID 表、问题清单。"""
    by_id: dict[str, StageSpec] = {}
    indices: dict[str, int] = {}
    problems: list[str] = []
    for index, stage in enumerate(stages):
        sid = stage.stage_id
        if not STAGE_ID_RE.match(sid):
            problems.append(f"非法阶段 ID：{sid!r}")
        if sid in by_id:
            problems.append(f"阶段 ID 重复：{sid}")
        by_id[sid] = stage
        indices[sid] = index
    for stage in stages:
        for dep in stage.depends_on:
            if dep not in by_id:
                problems.append(f"阶段 {stage.stage_id} 依赖未知阶段 {dep}")
            if dep == stage.stage_id:
                problems.append(f"阶段 {stage.stage_id} 存在自依赖")
    return indices, by_id, problems


def topological_order(stages: Sequence[StageSpec]) -> list[StageSpec]:
    """Kahn 拓扑排序；同层按输入定义顺序取，保证确定性；含环则抛 DAGError。"""
    indices, by_id, problems = validate_dag(stages)
    if problems:
        raise DAGError("阶段依赖图不合法：" + "; ".join(problems[:8]))
    indegree = {sid: 0 for sid in by_id}
    for stage in stages:
        for dep in stage.depends_on:
            indegree[stage.stage_id] += 1
    available = sorted([sid for sid, deg in indegree.items() if deg == 0],
                       key=lambda x: indices[x])
    order_ids: list[str] = []
    while available:
        sid = available.pop(0)
        order_ids.append(sid)
        for stage in stages:
            if sid in stage.depends_on:
                indegree[stage.stage_id] -= 1
                if indegree[stage.stage_id] == 0:
                    available.append(stage.stage_id)
        available.sort(key=lambda x: indices[x])
    if len(order_ids) != len(by_id):
        raise DAGError("阶段依赖图存在环，无法完成拓扑排序")
    return [by_id[sid] for sid in order_ids]


def dag_is_valid(order: Sequence[str], stages: Sequence[StageSpec]) -> bool:
    """复算拓扑合法性：每个节点的全部依赖必须出现在它之前。"""
    pos = {sid: i for i, sid in enumerate(order)}
    if len(pos) != len(order) or len(order) != len(stages):
        return False
    for stage in stages:
        if stage.stage_id not in pos:
            return False
        for dep in stage.depends_on:
            if dep not in pos or pos[dep] >= pos[stage.stage_id]:
                return False
    return True


def dependency_closure(stages: Sequence[StageSpec], stage_id: str) -> list[str]:
    """求某阶段的全部祖先依赖（不含自身），返回排序列表。"""
    by_id = {s.stage_id: s for s in stages}
    seen: set[str] = set()
    stack = list(by_id.get(stage_id, StageSpec(stage_id=stage_id)).depends_on)
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(by_id.get(current,
                               StageSpec(stage_id=current)).depends_on)
    return sorted(seen)


def genesis_hash(seed: int, payload: Mapping[str, Any]) -> str:
    """哈希链起点：由标签、种子与输入规范哈希共同决定。"""
    digest = canonical_hash(dict(payload))
    return sha256_text(f"{GENESIS_LABEL}|{seed}|{digest}")


def compute_chain_hash(prev_hash: str, core: Mapping[str, Any]) -> str:
    """逐条链哈希：前一条哈希参与下一条计算。"""
    return sha256_text(prev_hash + "|" + io.dumps_json(dict(core), pretty=False))


def verify_chain(logs: Sequence[LogEntry], genesis: str) -> dict[str, Any]:
    """重算整条哈希链，返回是否完整、首个不一致原因与已校验条数。"""
    head = genesis
    for index, entry in enumerate(logs, 1):
        if entry.prev_hash != head:
            return {"ok": False, "reason": "prev_hash_mismatch",
                    "checked": index, "head": head}
        expected = compute_chain_hash(head, entry.chain_core())
        if expected != entry.record_hash:
            return {"ok": False, "reason": "record_hash_mismatch",
                    "checked": index, "head": head}
        head = entry.record_hash
    return {"ok": True, "reason": "intact", "checked": len(logs),
            "head": head}


def count_by_status(logs: Sequence[LogEntry], status: str) -> int:
    return sum(1 for e in logs if e.status == status)


def check_conservation(logs: Sequence[LogEntry],
                       executed: Sequence[str]) -> dict[str, Any]:
    """日志守恒：执行阶段数 = 成功日志 + 失败日志，且无非法状态。"""
    success = count_by_status(logs, "success")
    failed = count_by_status(logs, "failed")
    other = sum(1 for e in logs if e.status not in LOG_STATUSES)
    balanced = (len(executed) == len(logs) == success + failed
                and other == 0)
    return {
        "executed": len(executed),
        "logged": len(logs),
        "success": success,
        "failed": failed,
        "other": other,
        "balanced": balanced,
    }


def resolve_resume_point(completed: Sequence[str],
                         order: Sequence[str]) -> str:
    """按拓扑序找出第一个未完成的阶段作为续跑点；全完成返回空串。"""
    done = set(completed)
    for sid in order:
        if sid not in done:
            return sid
    return ""


def remaining_stages(completed: Sequence[str],
                     order: Sequence[str]) -> list[str]:
    """返回按拓扑序排列的、尚未完成的阶段列表。"""
    done = set(completed)
    return [sid for sid in order if sid not in done]


def classify_exception(exc: BaseException) -> str:
    """把异常归入可统计的类别，供失败明细与汇总使用。"""
    if isinstance(exc, (PilotInputError, StageValidationError)):
        return "input_validation"
    if isinstance(exc, DAGError):
        return "graph"
    if isinstance(exc, HashChainError):
        return "integrity"
    if isinstance(exc, ResumeStateError):
        return "resume"
    if isinstance(exc, StageExecutionError):
        return "stage_runtime"
    return "unexpected_" + type(exc).__name__


def stage_elapsed_ms(seed: int, index: int, stage_id: str,
                     base_ms: float = DEFAULT_STEP_MS) -> float:
    """确定性耗时预算：种子、序位、阶段 ID 决定，保证同输入可复现。"""
    jitter = int(sha256_text(f"{seed}|{stage_id}")[:4], 16) % 17
    return round(float(base_ms) + index * 1.5 + jitter * 0.25, 3)


def stage_timestamp(base: datetime, cumulative_ms: float) -> str:
    """确定性时间戳：基准时间加累计耗时（毫秒精度）。"""
    moment = base + timedelta(milliseconds=round(cumulative_ms, 3))
    return moment.isoformat(timespec="milliseconds")


def merge_stage_inputs(stage: StageSpec,
                       outputs: Mapping[str, Mapping[str, Any]],
                       executed: Sequence[str],
                       raw_payload: Mapping[str, Any]) -> dict[str, Any]:
    """构造阶段输入：基础材料 + 已执行阶段输出的累积上下文。"""
    merged: dict[str, Any] = {
        "seed": raw_payload.get("seed", DEFAULT_SEED),
        "pilot_id": raw_payload.get("pilot_id", ""),
        "raw_records": raw_payload.get("sample_records", []),
        "_config": dict(raw_payload.get("_config", {})),
        "_stage_kind": stage.kind,
        "_stage_depends_on": list(stage.depends_on),
        "_direct_input_digests": {
            dep: canonical_hash(dict(outputs.get(dep, {})))
            for dep in stage.depends_on
        },
    }
    for sid in executed:
        if sid in outputs:
            merged.update(dict(outputs[sid]))
    return merged


def degrade_output(stage_id: str, exc: BaseException,
                   stage_input: Mapping[str, Any]) -> dict[str, Any]:
    """阶段异常后的降级输出：保留合规记录与违规明细，让下游真实继续执行。"""
    violations = list(getattr(exc, "violations", []))
    valid_records = list(getattr(exc, "valid_records", []))
    if not valid_records:
        valid_records = [r for r in stage_input.get("records", [])
                         if isinstance(r, dict)]
    return {
        "records": valid_records,
        "violations": violations,
        "validated_count": len(valid_records),
        "degraded": True,
        "degrade_stage": stage_id,
        "degrade_reason": safe_message(str(exc), 240),
    }


def build_failure_record(exc: BaseException, stage_id: str, seq: int,
                         ts: str, in_hash: str,
                         stage_input: Mapping[str, Any]) -> FailureRecord:
    """把捕获到的异常构造为字段完整的失败明细（类型/阶段/原因/上下文）。"""
    violations = list(getattr(exc, "violations", []))
    context: dict[str, Any] = {
        "stage_kind": str(stage_input.get("_stage_kind", "")),
        "depends_on": list(stage_input.get("_stage_depends_on", [])),
        "input_keys": sorted(str(k) for k in stage_input.keys()),
        "input_hash": in_hash,
        "violations": violations,
        "exception_class": type(exc).__name__,
        "exception_category": classify_exception(exc),
    }
    return FailureRecord(
        failure_id=f"FAIL-{seq:03d}-{stage_id}",
        seq=seq,
        stage_id=stage_id,
        error_type=type(exc).__name__,
        reason=safe_message(str(exc), 240),
        context=context,
        ts=ts,
        input_hash=in_hash,
    )


# ---------------------------------------------------------------------------
# 4. 六个流水线阶段的真实处理函数
# ---------------------------------------------------------------------------


def stage_load(payload: Mapping[str, Any], state: RunState) -> dict[str, Any]:
    """输入装载：解析样本清单、规范化字段、逐条计算行摘要与来源摘要。"""
    raw = payload.get("raw_records", [])
    cfg = payload.get("_config", {})
    min_records = int(cfg.get("min_records", DEFAULT_MIN_RECORDS))
    if not isinstance(raw, (list, tuple)) or not raw:
        raise PilotInputError("样本记录清单为空或格式不合法")
    if len(raw) < min_records:
        raise PilotInputError(
            f"样本记录仅 {len(raw)} 条，少于最小要求 {min_records} 条")
    records: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise PilotInputError(f"第 {index + 1} 条样本不是对象")
        record = {
            "record_id": str(item.get("record_id", "")).strip(),
            "group": str(item.get("group", "")).strip(),
            "value": item.get("value", None),
            "note": str(item.get("note", "")).strip(),
            "order": index,
        }
        record["row_digest"] = canonical_hash(record)
        records.append(record)
    return {
        "records": records,
        "loaded_count": len(records),
        "source_digest": canonical_hash(records),
        "load_meta": {
            "pilot_id": payload.get("pilot_id", ""),
            "min_records": min_records,
            "state_seed": state.seed,
        },
    }


def stage_validate(payload: Mapping[str, Any], state: RunState) -> dict[str, Any]:
    """校验：逐条检查编号唯一性、观测值数值性、分组枚举；不合规则显式抛错。"""
    records = payload.get("records", [])
    cfg = payload.get("_config", {})
    allowed = set(cfg.get("allowed_groups", DEFAULT_ALLOWED_GROUPS))
    violations: list[dict[str, Any]] = []
    valid_records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for record in records:
        rid = str(record.get("record_id", ""))
        group = str(record.get("group", ""))
        value = record.get("value", None)
        issues: list[str] = []
        if not rid:
            issues.append("record_id 为空")
        elif rid in seen:
            issues.append("record_id 重复")
        else:
            seen.add(rid)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            issues.append("value 非数值")
        if group not in allowed:
            issues.append("group 不在允许集合")
        if issues:
            violations.append({
                "record_id": rid,
                "order": int(record.get("order", -1)),
                "issues": issues,
                "value_repr": repr(value),
            })
        else:
            valid_records.append(record)
    if violations:
        detail = "; ".join(
            "%s(%s)" % (v["record_id"], ",".join(v["issues"]))
            for v in violations[:6]
        )
        exc = StageValidationError(
            f"校验阶段发现 {len(violations)} 条不合规记录：{detail}")
        # 把完整上下文挂在异常上，供失败明细与降级输出使用（不丢失信息）。
        exc.violations = violations
        exc.valid_records = valid_records
        raise exc
    return {
        "records": valid_records,
        "validated_count": len(valid_records),
        "violations": [],
        "validate_meta": {"allowed_groups": sorted(allowed)},
    }


def stage_structure(payload: Mapping[str, Any], state: RunState) -> dict[str, Any]:
    """结构化：按分组分桶、稳定排序、构造规范串、复算数值均值。"""
    records = payload.get("records", [])
    buckets: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        if isinstance(record, dict):
            buckets.setdefault(str(record.get("group", "")), []).append(record)
    structured: list[dict[str, Any]] = []
    for group in sorted(buckets):
        rows = sorted(buckets[group],
                      key=lambda r: (str(r.get("record_id", "")),
                                    int(r.get("order", 0))))
        for row in rows:
            structured.append({
                "record_id": row.get("record_id", ""),
                "group": group,
                "value": row.get("value"),
                "row_digest": row.get("row_digest", ""),
                "canonical": "%s|%s|%s" % (group, row.get("record_id", ""),
                                            row.get("value")),
            })
    values = [float(row["value"]) for row in structured
              if isinstance(row["value"], (int, float))
              and not isinstance(row["value"], bool)]
    mean = round(sum(values) / len(values), 6) if values else 0.0
    return {
        "structured": structured,
        "group_buckets": {g: len(v) for g, v in sorted(buckets.items())},
        "value_mean": mean,
        "structure_digest": canonical_hash(structured),
        "degraded_upstream": bool(payload.get("degraded", False)),
    }


def stage_annotate(payload: Mapping[str, Any], state: RunState) -> dict[str, Any]:
    """标注：按观测值确定性三分位分箱、生成哈希前缀标签与序号标签。"""
    records = payload.get("records", [])
    values = sorted(
        float(r["value"]) for r in records
        if isinstance(r.get("value"), (int, float))
        and not isinstance(r.get("value"), bool)
    )

    def quantile(sorted_values: Sequence[float], q: float) -> float:
        if not sorted_values:
            return 0.0
        position = q * (len(sorted_values) - 1)
        low = int(math.floor(position))
        high = int(math.ceil(position))
        if low == high:
            return sorted_values[low]
        return (sorted_values[low]
                + (sorted_values[high] - sorted_values[low]) * (position - low))

    first = quantile(values, 1.0 / 3.0)
    second = quantile(values, 2.0 / 3.0)
    annotations: list[dict[str, Any]] = []
    for record in records:
        value = record.get("value")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if float(value) <= first:
                bucket = "low"
            elif float(value) >= second:
                bucket = "high"
            else:
                bucket = "mid"
        else:
            bucket = "unlabeled"
        rid = str(record.get("record_id", ""))
        annotations.append({
            "record_id": rid,
            "bucket": bucket,
            "hash_prefix": sha256_text(rid)[:8],
            "seq_label": f"ANN-{len(annotations) + 1:03d}",
        })
    counts: dict[str, int] = {}
    for annotation in annotations:
        key = annotation["bucket"]
        counts[key] = counts.get(key, 0) + 1
    return {
        "annotations": annotations,
        "bucket_counts": counts,
        "thresholds": [round(first, 6), round(second, 6)],
        "annotate_digest": canonical_hash(annotations),
    }


def stage_review(payload: Mapping[str, Any], state: RunState) -> dict[str, Any]:
    """复核：真实复算往返一致性、ID 集合吻合、计数吻合与哈希格式。"""
    structured = payload.get("structured", [])
    annotations = payload.get("annotations", [])
    probe = StageOutcome(
        stage_id="review_probe", status="success",
        field_count=len(payload), record_count=len(structured),
        degraded=bool(payload.get("degraded", False)),
        digest=canonical_hash(structured),
    )
    roundtrip_ok = (StageOutcome.from_dict(probe.to_dict()).to_dict()
                    == probe.to_dict())
    structured_ids = {str(r.get("record_id", ""))
                      for r in structured if isinstance(r, dict)}
    annotation_ids = {str(a.get("record_id", ""))
                      for a in annotations if isinstance(a, dict)}
    checks = [
        {"item": "dataclass_roundtrip", "ok": roundtrip_ok},
        {"item": "id_sets_match", "ok": structured_ids == annotation_ids},
        {"item": "counts_match", "ok": len(structured) == len(annotations)},
        {"item": "digest_format", "ok": is_sha256_hex(probe.digest)},
    ]
    degraded_upstream = bool(payload.get("degraded", False)
                             or payload.get("degraded_upstream", False))
    return {
        "review_ok": all(c["ok"] for c in checks),
        "review_checks": checks,
        "degraded_upstream_recorded": degraded_upstream,
        "review_digest": canonical_hash(checks),
    }


def stage_aggregate(payload: Mapping[str, Any], state: RunState) -> dict[str, Any]:
    """汇总：统计结构化/标注条数、数值总和、复核结论与分桶数。"""
    structured = payload.get("structured", [])
    annotations = payload.get("annotations", [])
    values = [float(r["value"]) for r in structured
              if isinstance(r, dict)
              and isinstance(r.get("value"), (int, float))
              and not isinstance(r.get("value"), bool)]
    return {
        "summary": {
            "structured_count": len(structured),
            "annotation_count": len(annotations),
            "numeric_value_sum": round(sum(values), 6),
            "review_ok": bool(payload.get("review_ok", False)),
            "group_bucket_count": len(payload.get("group_buckets", {})),
        },
        "aggregate_digest": canonical_hash({
            "structured": structured,
            "annotations": annotations,
        }),
    }


STAGE_HANDLERS: dict[str, Callable[[Mapping[str, Any], RunState],
                                   dict[str, Any]]] = {
    "load": stage_load,
    "validate": stage_validate,
    "structure": stage_structure,
    "annotate": stage_annotate,
    "review": stage_review,
    "aggregate": stage_aggregate,
}


# ---------------------------------------------------------------------------
# 5. 核心：端到端流水线状态机（真实执行 + 逐阶段日志 + 失败显式捕获）
# ---------------------------------------------------------------------------


def run_pipeline(stages: Sequence[StageSpec],
                 raw_payload: Mapping[str, Any],
                 *, config: Mapping[str, Any] | None = None,
                 resume: Mapping[str, Any] | None = None) -> PilotRun:
    """按 DAG 拓扑序真实执行六阶段，逐阶段留日志、捕获异常、维护哈希链。"""
    ordered_specs = topological_order(stages)
    order = [s.stage_id for s in ordered_specs]
    spec_map = {s.stage_id: s for s in ordered_specs}
    cfg = dict(config or raw_payload.get("_config", {}))
    seed = int(raw_payload.get("seed", DEFAULT_SEED))
    base_genesis = genesis_hash(seed, raw_payload)

    if isinstance(resume, dict):
        state = RunState.from_dict(resume)
    else:
        state = RunState.fresh(seed)
    start_head = state.chain_head or base_genesis
    chain_head = start_head

    logs: list[LogEntry] = []
    failures: list[FailureRecord] = []
    outcomes: list[StageOutcome] = []
    outputs: dict[str, dict[str, Any]] = {}
    executed: list[str] = []
    cumulative_ms = 0.0
    wall_start = time.perf_counter()

    for index, sid in enumerate(order):
        # 断点续跑：已完成阶段不再重复执行，链头沿用断点状态。
        if isinstance(resume, dict) and sid in state.completed:
            outputs.setdefault(sid, {})
            continue
        stage = spec_map[sid]
        stage_input = merge_stage_inputs(stage, outputs, executed, raw_payload)
        in_hash = canonical_hash(stage_input)
        elapsed = stage_elapsed_ms(
            seed, index, sid, cfg.get("step_ms", DEFAULT_STEP_MS))
        cumulative_ms += elapsed
        ts = stage_timestamp(BASE_DATETIME, cumulative_ms)
        wall_before = time.perf_counter()

        entry = LogEntry(
            seq=len(logs) + 1,
            stage_id=sid,
            label=stage.label or sid,
            ts=ts,
            input_hash=in_hash,
            output_hash="",
            elapsed_ms=round(elapsed, 3),
            wall_ms=0.0,
            status="",
            message="",
            prev_hash=chain_head,
            record_hash="",
            context={"depends_on": list(stage.depends_on)},
        )

        try:
            handler = STAGE_HANDLERS[sid]
            out = handler(stage_input, state)
            entry.status = "success"
            entry.output_hash = canonical_hash(out)
            entry.message = f"{stage.label or sid} 完成，输出 {len(out)} 个字段"
        except Exception as exc:  # noqa: BLE001
            # 异常显式捕获并登记：写失败日志、失败明细、降级输出；绝不静默跳过。
            failure = build_failure_record(
                exc, sid, len(logs) + 1, ts, in_hash, stage_input)
            failures.append(failure)
            entry.status = "failed"
            entry.error_type = type(exc).__name__
            entry.reason = safe_message(str(exc), 240)
            entry.context = dict(failure.context)
            out = degrade_output(sid, exc, stage_input)
            entry.output_hash = canonical_hash(out)
            entry.message = (f"{stage.label or sid} 异常已捕获并登记，"
                             "流水线继续（不静默）")

        entry.wall_ms = round((time.perf_counter() - wall_before) * 1000.0, 4)
        entry.record_hash = compute_chain_hash(chain_head, entry.chain_core())
        chain_head = entry.record_hash
        outputs[sid] = out
        logs.append(entry)
        executed.append(sid)
        record_like = out.get("records", out.get("structured", []))
        outcomes.append(StageOutcome(
            stage_id=sid,
            status=entry.status,
            field_count=len(out),
            record_count=len(record_like),
            degraded=bool(out.get("degraded", False)),
            digest=entry.output_hash,
        ))
        state.mark_done(sid, chain_head)

    total_wall = round((time.perf_counter() - wall_start) * 1000.0, 4)
    conservation = check_conservation(logs, executed)
    chain_report = verify_chain(logs, start_head)
    state.resume_point = resolve_resume_point(state.completed, order)
    state.can_resume = bool(state.resume_point)
    state.updated_at = io.utc_now_iso()

    summary: dict[str, Any] = {
        "executed_stages": len(executed),
        "total_stages": len(order),
        "success_logs": conservation["success"],
        "failed_logs": conservation["failed"],
        "logged_stages": conservation["logged"],
        "conservation_balanced": conservation["balanced"],
        "end_to_end_reached": len(executed) == len(order),
        "chain_intact": chain_report["ok"],
        "chain_head": chain_head,
        "genesis": start_head,
        "total_elapsed_ms": round(cumulative_ms, 3),
        "total_wall_ms": total_wall,
        "failure_count": len(failures),
        "data_origin": raw_payload.get("_data_origin", "RESEARCHER_INPUT"),
        "upstream_sources": dict(raw_payload.get("_upstream_sources", {})),
        "resumed_from_breakpoint": isinstance(resume, dict),
    }

    return PilotRun(
        seed=seed,
        pilot_id=str(raw_payload.get("pilot_id", "")),
        base_time=BASE_DATETIME.isoformat(timespec="seconds"),
        genesis=start_head,
        order=order,
        logs=logs,
        failures=failures,
        outcomes=outcomes,
        state=state,
        summary=summary,
        data_origin=str(summary["data_origin"]),
    )


# ---------------------------------------------------------------------------
# 6. 输入装载与数据血缘
# ---------------------------------------------------------------------------


def load_pilot_payload(ctx: Any, config: Mapping[str, Any]) -> dict[str, Any]:
    """装载 034 输入材料，写入配置、数据来源与可选上游可用性。"""
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, dict):
        raise MissingInputError(f"{INPUT_NAME} 顶层必须是对象")
    if ctx.is_selftest:
        if not raw.get("synthetic") or raw.get("notice") != SELFTEST_NOTICE:
            raise MissingInputError(
                "自检材料必须标注 synthetic=true 与规定的 SYNTHETIC 声明")
    payload = dict(raw)
    payload["seed"] = int(raw.get("seed", config["seed"]))
    payload["_config"] = dict(config)
    payload["_data_origin"] = ("SYNTHETIC_SELFTEST" if ctx.is_selftest
                               else "RESEARCHER_INPUT")
    return payload


def probe_upstreams(ctx: Any) -> dict[str, Any]:
    """可选读取 033 / 029 上游产物；缺失不作失败，仅如实记录可用性。"""
    info: dict[str, Any] = {}
    for num in (33, 29):
        key = str(num)
        try:
            view = ctx.upstream(num, optional=True)
        except Exception as exc:  # noqa: BLE001
            info[key] = {"available": False,
                         "reason": type(exc).__name__}
            continue
        if view is None:
            info[key] = {"available": False, "files": 0}
            continue
        try:
            files = view.files()
        except Exception as exc:  # noqa: BLE001
            info[key] = {"available": True, "files": 0,
                         "reason": type(exc).__name__}
            continue
        info[key] = {
            "available": True,
            "files": len(files),
            "names": [p.name for p in files[:5]],
        }
    return info


# ---------------------------------------------------------------------------
# 7. 多格式渲染（Markdown / JSONL / CSV / JSON）与目录索引
# ---------------------------------------------------------------------------


def render_csv_rows(logs: Sequence[LogEntry]) -> list[dict[str, Any]]:
    """把日志条目转成 CSV 行（字段齐全，可被标准解析器读回）。"""
    rows: list[dict[str, Any]] = []
    for entry in logs:
        rows.append({
            "seq": entry.seq,
            "stage_id": entry.stage_id,
            "label": entry.label,
            "ts": entry.ts,
            "input_hash": entry.input_hash,
            "output_hash": entry.output_hash,
            "elapsed_ms": entry.elapsed_ms,
            "wall_ms": entry.wall_ms,
            "status": entry.status,
            "message": entry.message,
            "prev_hash": entry.prev_hash,
            "record_hash": entry.record_hash,
            "error_type": entry.error_type,
            "reason": entry.reason,
        })
    return rows


def render_csv_text(rows: Sequence[Mapping[str, Any]],
                    fieldnames: Sequence[str]) -> str:
    """内存渲染 CSV 文本（供自测验证格式可解析，不写文件）。"""
    buffer = _StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(fieldnames),
                            extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in fieldnames})
    return buffer.getvalue()


def render_jsonl_text(logs: Sequence[LogEntry]) -> str:
    """内存渲染 JSONL 文本（供自测验证逐行可解析，不写文件）。"""
    lines = [io.dumps_json(e.to_dict(), pretty=False).rstrip("\n")
             for e in logs]
    return "\n".join(lines) + ("\n" if lines else "")


def render_markdown(run: PilotRun, dag_payload: Mapping[str, Any]) -> str:
    """渲染 Markdown 试点报告：规格、概览、DAG、逐阶段日志、失败、守恒、断点。"""
    lines: list[str] = []
    lines.append("# 034 Pilot Experiment · 试点运行报告")
    lines.append("")
    lines.append("> 本文件由步骤 034 依据本次真实执行结果生成。记录的是流水线各阶段的状态、")
    lines.append("> 输入输出哈希、耗时与失败明细；不代写研究判定，不替人做实验裁定。")
    lines.append("")
    lines.append("## 1. 步骤规格")
    lines.append("")
    lines.append(io.markdown_table(["字段", "值"], [
        ["步骤", "034/100"],
        ["职责", spec_of(STEP_NUM).duty],
        ["输入", spec_of(STEP_NUM).inputs],
        ["输出", spec_of(STEP_NUM).outputs],
        ["产物路径", spec_of(STEP_NUM).artifact],
        ["验收标准", spec_of(STEP_NUM).acceptance],
    ]))
    lines.append("## 2. 运行概览")
    lines.append("")
    lines.append(io.markdown_table(["指标", "值"], [
        ["pilot 标识", run.pilot_id],
        ["随机种子", str(run.seed)],
        ["数据来源", run.data_origin],
        ["基准时间", run.base_time],
        ["阶段总数", str(len(run.order))],
        ["已执行阶段", str(run.summary.get("executed_stages", 0))],
        ["成功日志", str(run.summary.get("success_logs", 0))],
        ["失败日志", str(run.summary.get("failed_logs", 0))],
        ["日志守恒成立", "是" if run.summary.get("conservation_balanced") else "否"],
        ["端到端跑通", "是" if run.summary.get("end_to_end_reached") else "否"],
        ["哈希链完整", "是" if run.summary.get("chain_intact") else "否"],
        ["链头哈希", str(run.summary.get("chain_head", ""))],
        ["确定性累计耗时(ms)", str(run.summary.get("total_elapsed_ms", 0))],
        ["真实测量耗时(ms)", str(run.summary.get("total_wall_ms", 0))],
    ]))
    lines.append("## 3. 阶段依赖 DAG 与拓扑序")
    lines.append("")
    lines.append("拓扑序：`" + " -> ".join(run.order) + "`")
    lines.append("")
    lines.append(io.markdown_table(["阶段", "标签", "类型", "依赖"], [
        [s["stage_id"], s["label"], s["kind"],
         ", ".join(s["depends_on"]) or "无"]
        for s in dag_payload.get("stages", [])
    ]))
    lines.append("## 4. 逐阶段日志")
    lines.append("")
    lines.append(io.markdown_table(
        ["序号", "阶段", "状态", "时间戳", "耗时(ms)", "输入哈希",
         "输出哈希", "消息"],
        [[e.seq, e.stage_id, e.status, e.ts, e.elapsed_ms,
          e.input_hash[:12], e.output_hash[:12], e.message]
         for e in run.logs]))
    lines.append("> 每条日志含完整 64 位 SHA-256 输入输出哈希，见 JSONL / CSV "
                 "产物；此处仅展示前 12 位便于阅读。")
    lines.append("")
    lines.append("## 5. 失败明细（显式记录，不静默）")
    lines.append("")
    if run.failures:
        lines.append(io.markdown_table(
            ["编号", "阶段", "异常类型", "原因", "上下文要点"],
            [[f.failure_id, f.stage_id, f.error_type, f.reason,
              "违规 %d 条；输入哈希 %s" % (
                  len(f.context.get("violations", [])), f.input_hash[:12])]
             for f in run.failures]))
        for failure in run.failures:
            for violation in failure.context.get("violations", []):
                lines.append("- %s：%s（%s）" % (
                    violation.get("record_id", ""),
                    ", ".join(violation.get("issues", [])),
                    violation.get("value_repr", "")))
    else:
        lines.append("本次执行未产生阶段异常。")
    lines.append("")
    lines.append("## 6. 日志守恒与哈希链")
    lines.append("")
    lines.append("守恒式：执行阶段数 = 成功日志数 + 失败日志数。")
    lines.append("")
    lines.append(io.markdown_table(["项", "值"], [
        ["执行阶段数", str(run.summary.get("executed_stages", 0))],
        ["成功日志", str(run.summary.get("success_logs", 0))],
        ["失败日志", str(run.summary.get("failed_logs", 0))],
        ["守恒成立", "是" if run.summary.get("conservation_balanced") else "否"],
        ["链完整", "是" if run.summary.get("chain_intact") else "否"],
        ["链算法", "record_hash = SHA-256(prev_hash | canonical_json(chain_core))"],
    ]))
    lines.append("## 7. 断点续跑状态")
    lines.append("")
    lines.append(io.markdown_table(["项", "值"], [
        ["已完成阶段", ", ".join(run.state.completed) or "无"],
        ["链头", run.state.chain_head],
        ["续跑点", run.state.resume_point or "无（全部完成）"],
        ["可续跑", "是" if run.state.can_resume else "否"],
    ]))
    lines.append("## 8. 目录型产物文件清单")
    lines.append("")
    lines.append(io.markdown_table(["文件", "用途"], [
        ["034_run_log.jsonl", "逐阶段日志（JSONL，含哈希链）"],
        ["034_stage_report.md", "本报告"],
        ["034_stage_records.csv", "逐阶段日志（CSV）"],
        ["034_run_summary.json", "运行汇总"],
        ["034_failures.json", "失败显式记录"],
        ["034_pipeline_dag.json", "阶段依赖 DAG 与拓扑序"],
        ["034_hash_chain.json", "哈希链校验"],
        ["034_resume_state.json", "断点续跑状态"],
        ["_index.json", "目录内每个文件的 SHA-256 清单"],
    ]))
    lines.append("## 9. 口径说明")
    lines.append("")
    lines.append("- 六阶段（输入装载、校验、结构化、标注、复核、汇总）真实执行并逐阶段留日志；"
                 "任何阶段抛出的异常都被捕获、登记为失败日志并计入守恒，绝不静默跳过。")
    lines.append("- 时间戳与累计耗时采用确定性时钟，保证同输入可复现；"
                 "wall_ms 为真实墙钟测量值，仅供观测，不参与哈希链计算。")
    lines.append("- 自检模式使用合成材料，其产物不是科研证据；真实模式需研究者录入 "
                 "inputs/ 材料，缺输入时框架阻塞，不生成替代内容。")
    lines.append("- 数据来源：" + run.data_origin + "。")
    lines.append("")
    return "\n".join(lines)


def render_dag_payload(stages: Sequence[StageSpec],
                       order: Sequence[str]) -> dict[str, Any]:
    edges = [{"from": dep, "to": s.stage_id}
             for s in stages for dep in s.depends_on]
    return {
        "stage_count": len(stages),
        "stages": [s.to_dict() for s in stages],
        "topological_order": list(order),
        "topologically_valid": dag_is_valid(order, stages),
        "edge_count": len(edges),
        "edges": edges,
    }


def render_chain_payload(logs: Sequence[LogEntry], genesis: str,
                         report: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "algorithm": "record_hash = SHA-256(prev_hash | canonical_json(chain_core))",
        "genesis": genesis,
        "link_count": len(logs),
        "links": [{"seq": e.seq, "stage_id": e.stage_id,
                   "prev_hash": e.prev_hash, "record_hash": e.record_hash}
                  for e in logs],
        "verification": dict(report),
    }


def render_failures_payload(failures: Sequence[FailureRecord]) -> dict[str, Any]:
    return {
        "policy": "异常显式捕获并登记；失败不静默跳过，且计入日志守恒",
        "count": len(failures),
        "failures": [f.to_dict() for f in failures],
    }


def render_resume_payload(state: RunState,
                          remaining: Sequence[str]) -> dict[str, Any]:
    return {
        "policy": "断点续跑状态如实记录已完成阶段与链头；下次执行可从续跑点继续",
        "seed": state.seed,
        "completed_stages": list(state.completed),
        "chain_head": state.chain_head,
        "resume_point": state.resume_point,
        "can_resume": state.can_resume,
        "remaining_stages": list(remaining),
        "updated_at": state.updated_at,
    }


def render_summary_payload(run: PilotRun) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "pilot_id": run.pilot_id,
        "seed": run.seed,
        "data_origin": run.data_origin,
        "base_time": run.base_time,
        "genesis": run.genesis,
        "topological_order": list(run.order),
        "summary": dict(run.summary),
        "stage_outcomes": [o.to_dict() for o in run.outcomes],
        "generated_at": io.utc_now_iso(),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": list(cases),
    }


def render_verification_payload(run: PilotRun) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "acceptance_criteria": spec_of(STEP_NUM).acceptance,
        "conservation_balanced": bool(run.summary.get("conservation_balanced")),
        "chain_intact": bool(run.summary.get("chain_intact")),
        "end_to_end_reached": bool(run.summary.get("end_to_end_reached")),
        "failure_count": int(run.summary.get("failure_count", 0)),
        "logged_stages": int(run.summary.get("executed_stages", 0)),
        "statement": "验收断言在 execute() 阶段基于产物内容真实复算；本文件为运行核验摘要",
        "generated_at": io.utc_now_iso(),
    }


def build_index_payload(files: Sequence[_Path],
                        store: Any = None) -> dict[str, Any]:
    """目录型产物索引：列出目录内每个真实文件的相对路径与 SHA-256。"""
    records: list[dict[str, Any]] = []
    for path in files:
        if path.name == "_index.json" or store is None:
            continue
        record = io.file_record(path, base=store.base)
        records.append({
            "path": record["path"],
            "sha256": record["sha256"],
            "size_bytes": record["size_bytes"],
        })
    return {
        "artifact_dir": ARTIFACT_DIR,
        "hash_algorithm": "SHA-256",
        "file_count": len(records),
        "files": records,
        "generated_at": io.utc_now_iso(),
    }


# ---------------------------------------------------------------------------
# 8. 内嵌确定性自测（不依赖外部文件/网络，含已知参考值断言）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if (tolerance > 0 and isinstance(actual, (int, float))
            and isinstance(expected, (int, float))):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """>=40 个确定性用例：覆盖数值内核、数据模型、DAG、链、守恒、阶段与渲染。"""
    cases: list[dict[str, Any]] = []
    add = cases.append

    def _json_roundtrip(obj: Any) -> Any:
        return json.loads(io.dumps_json(obj, pretty=False))

    def _inline_payload() -> dict[str, Any]:
        return {
            "synthetic": True,
            "notice": SELFTEST_NOTICE,
            "pilot_id": "inline-pilot",
            "seed": 4242,
            "pipeline": [dict(s) for s in DEFAULT_STAGES],
            "sample_records": [
                {"record_id": "a1", "group": "A", "value": 1.0, "note": "一"},
                {"record_id": "a2", "group": "A", "value": 2.0, "note": "二"},
                {"record_id": "b1", "group": "B", "value": 3.0, "note": "三"},
                {"record_id": "b2", "group": "B", "value": 4.0, "note": "四"},
                {"record_id": "a1", "group": "A", "value": "bad",
                 "note": "不合规"},
            ],
            "_config": {"min_records": 4, "allowed_groups": ["A", "B", "C"],
                        "step_ms": 7.0},
            "_data_origin": "INLINE_SELFTEST",
            "_upstream_sources": {},
        }

    def _validation_exc() -> StageValidationError:
        exc = StageValidationError("校验不合规")
        exc.violations = [{"record_id": "a1", "issues": ["record_id 重复"]}]
        exc.valid_records = []
        return exc

    # --- 规格与常量 ---
    add(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    add(_case("spec_artifact_is_dir", spec_of(STEP_NUM).artifact_is_dir, True))
    add(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
              ARTIFACT_DIR))
    add(_case("spec_acceptance_nonempty",
              bool(spec_of(STEP_NUM).acceptance), True))
    add(_case("default_stage_count", len(DEFAULT_STAGES), 6))
    add(_case("default_stage_ids",
              [s["stage_id"] for s in DEFAULT_STAGES],
              ["load", "validate", "structure", "annotate",
               "review", "aggregate"]))
    add(_case("selftest_notice_exact", SELFTEST_NOTICE,
              "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))

    # --- 数值内核已知参考值 ---
    add(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    add(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    add(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    add(_case("levenshtein_flaw", levenshtein("flaw", "lawn"), 2))
    add(_case("normal_cdf_1_96", normal_cdf(1.96),
              0.9750021048517795, tolerance=1e-9))
    add(_case("normal_cdf_zero", normal_cdf(0.0), 0.5, tolerance=1e-12))
    add(_case("normal_cdf_neg", normal_cdf(-1.96),
              0.024997895148220435, tolerance=1e-9))
    add(_case("chi2_sf_df1", chi2_sf_df1(3.84146), 0.05, tolerance=1e-4))
    add(_case("sha256_empty", sha256_text(""),
              "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    add(_case("sha256_abc", sha256_text("abc"),
              "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    add(_case("canonical_hash_key_order",
              canonical_hash({"a": 1, "b": 2}),
              canonical_hash({"b": 2, "a": 1})))
    add(_case("is_sha256_hex_true", is_sha256_hex(sha256_text("x")), True))
    add(_case("is_sha256_hex_false", is_sha256_hex("XYZ"), False))

    # --- 数据模型 JSON 往返 ---
    stage = StageSpec(stage_id="validate", label="校验", kind="check",
                      depends_on=["load"], note="n")
    add(_case("stagespec_roundtrip",
              StageSpec.from_dict(stage.to_dict()).to_dict(), stage.to_dict()))
    add(_case("stagespec_json_roundtrip",
              _json_roundtrip(stage.to_dict()), stage.to_dict()))
    entry = LogEntry(
        seq=1, stage_id="load", label="输入装载",
        ts="2026-01-01T09:00:00.000+00:00",
        input_hash=sha256_text("i"), output_hash=sha256_text("o"),
        elapsed_ms=7.0, wall_ms=0.5, status="success", message="ok",
        prev_hash=sha256_text("g"), record_hash=sha256_text("r"),
        error_type="", reason="", context={"k": "v"})
    add(_case("logentry_roundtrip",
              LogEntry.from_dict(entry.to_dict()).to_dict(), entry.to_dict()))
    add(_case("logentry_json_roundtrip",
              _json_roundtrip(entry.to_dict()), entry.to_dict()))
    add(_case("logentry_chain_core_excludes_wall",
              "wall_ms" in entry.chain_core(), False))
    add(_case("logentry_chain_core_excludes_record_hash",
              "record_hash" in entry.chain_core(), False))
    failure = FailureRecord(
        failure_id="FAIL-001", seq=1, stage_id="validate",
        error_type="StageValidationError", reason="不合规",
        context={"violations": [{"record_id": "a"}]}, ts="t",
        input_hash=sha256_text("i"))
    add(_case("failurerecord_roundtrip",
              FailureRecord.from_dict(failure.to_dict()).to_dict(),
              failure.to_dict()))
    add(_case("failurerecord_json_roundtrip",
              _json_roundtrip(failure.to_dict()), failure.to_dict()))
    state = RunState(seed=42, completed=["load"],
                     chain_head=sha256_text("h"), resume_point="validate",
                     can_resume=True, updated_at="t")
    add(_case("runstate_roundtrip",
              RunState.from_dict(state.to_dict()).to_dict(), state.to_dict()))
    fresh = RunState.fresh(7)
    fresh.mark_done("load", sha256_text("h2"))
    add(_case("runstate_mark_done",
              (fresh.completed, fresh.chain_head),
              (["load"], sha256_text("h2"))))
    outcome = StageOutcome(stage_id="load", status="success", field_count=4,
                           record_count=5, degraded=False,
                           digest=sha256_text("d"))
    add(_case("stageoutcome_roundtrip",
              StageOutcome.from_dict(outcome.to_dict()).to_dict(),
              outcome.to_dict()))
    pilot = PilotRun(seed=1, pilot_id="p", base_time="t",
                     genesis=sha256_text("g"), order=["load"],
                     logs=[entry], failures=[failure], outcomes=[outcome],
                     state=state, summary={"a": 1},
                     data_origin="INLINE")
    add(_case("pilotrun_roundtrip",
              PilotRun.from_dict(pilot.to_dict()).to_dict(), pilot.to_dict()))
    add(_case("pilotrun_json_roundtrip",
              _json_roundtrip(pilot.to_dict()), pilot.to_dict()))

    # --- DAG 与拓扑 ---
    stages = parse_stages([dict(s) for s in DEFAULT_STAGES])
    add(_case("parse_stages_count", len(stages), 6))
    add(_case("parse_stages_kind", stages[1].kind, "check"))
    order = [s.stage_id for s in topological_order(stages)]
    add(_case("topological_order_expected", order,
              ["load", "validate", "structure", "annotate",
               "review", "aggregate"]))
    add(_case("dag_is_valid_default", dag_is_valid(order, stages), True))
    add(_case("dependency_closure_review",
              dependency_closure(stages, "review"),
              ["annotate", "load", "structure", "validate"]))
    add(_case("dependency_closure_load",
              dependency_closure(stages, "load"), []))
    cycle = [StageSpec(stage_id="a", depends_on=["b"]),
             StageSpec(stage_id="b", depends_on=["a"])]
    cycle_raised = False
    try:
        topological_order(cycle)
    except DAGError:
        cycle_raised = True
    add(_case("dag_cycle_raises", cycle_raised, True))
    unknown = [StageSpec(stage_id="a", depends_on=["missing"])]
    unknown_raised = False
    try:
        topological_order(unknown)
    except DAGError:
        unknown_raised = True
    add(_case("dag_unknown_dep_raises", unknown_raised, True))
    duplicate = [StageSpec(stage_id="a"), StageSpec(stage_id="a")]
    duplicate_raised = False
    try:
        topological_order(duplicate)
    except DAGError:
        duplicate_raised = True
    add(_case("dag_duplicate_raises", duplicate_raised, True))
    add(_case("normalize_stage_id_ok", normalize_stage_id("Load_2"),
              "load_2"))
    bad_id_raised = False
    try:
        normalize_stage_id("9 Bad!")
    except DAGError:
        bad_id_raised = True
    add(_case("normalize_stage_id_bad_raises", bad_id_raised, True))

    # --- 哈希链 ---
    genesis = genesis_hash(42, {"x": 1})
    add(_case("genesis_deterministic", genesis,
              genesis_hash(42, {"x": 1})))
    add(_case("genesis_diff_seed",
              genesis == genesis_hash(43, {"x": 1}), False))
    core = {"seq": 1, "stage_id": "load", "status": "success"}
    hash_one = compute_chain_hash(genesis, core)
    hash_two = compute_chain_hash(sha256_text("other"), core)
    add(_case("chain_hash_diff_prev", hash_one == hash_two, False))
    chain_logs: list[LogEntry] = []
    head = genesis
    for i in range(4):
        link = LogEntry(
            seq=i + 1, stage_id=f"s{i}", label="s", ts="t",
            input_hash=sha256_text(f"i{i}"),
            output_hash=sha256_text(f"o{i}"),
            elapsed_ms=1.0, wall_ms=0.0, status="success", message="m",
            prev_hash=head, record_hash="", error_type="", reason="",
            context={})
        link.record_hash = compute_chain_hash(head, link.chain_core())
        head = link.record_hash
        chain_logs.append(link)
    add(_case("verify_chain_intact",
              verify_chain(chain_logs, genesis)["ok"], True))
    add(_case("verify_chain_checked",
              verify_chain(chain_logs, genesis)["checked"], 4))
    tampered = [LogEntry.from_dict(e.to_dict()) for e in chain_logs]
    tampered[2].message = "changed"
    add(_case("verify_chain_tamper_detected",
              verify_chain(tampered, genesis)["ok"], False))
    broken = [LogEntry.from_dict(e.to_dict()) for e in chain_logs]
    broken[2].prev_hash = sha256_text("wrong")
    add(_case("verify_chain_broken_link",
              verify_chain(broken, genesis)["ok"], False))
    add(_case("verify_chain_empty", verify_chain([], genesis)["ok"], True))

    # --- 日志守恒 ---
    add(_case("conservation_normal",
              check_conservation(chain_logs,
                                 ["s0", "s1", "s2", "s3"])["balanced"],
              True))
    add(_case("conservation_missing_log",
              check_conservation(chain_logs[:3],
                                 ["s0", "s1", "s2", "s3"])["balanced"],
              False))
    bad_status = [LogEntry.from_dict(e.to_dict()) for e in chain_logs]
    bad_status[1].status = "unknown"
    add(_case("conservation_bad_status",
              check_conservation(bad_status,
                                 ["s0", "s1", "s2", "s3"])["balanced"],
              False))
    add(_case("count_by_status", count_by_status(chain_logs, "success"), 4))

    # --- 断点续跑 ---
    order6 = ["load", "validate", "structure", "annotate",
              "review", "aggregate"]
    add(_case("resume_point_empty", resolve_resume_point([], order6),
              "load"))
    add(_case("resume_point_partial",
              resolve_resume_point(["load", "validate"], order6),
              "structure"))
    add(_case("resume_point_complete",
              resolve_resume_point(order6, order6), ""))
    add(_case("resume_point_unordered",
              resolve_resume_point(["review", "load"], order6), "validate"))
    add(_case("remaining_length",
              len(remaining_stages(["load"], order6)), 5))
    add(_case("remaining_all", remaining_stages(order6, order6), []))

    # --- 六个阶段函数（内联数据） ---
    inline = _inline_payload()
    load_payload = {"raw_records": inline["sample_records"],
                    "_config": inline["_config"], "seed": inline["seed"],
                    "pilot_id": inline["pilot_id"]}
    load_out = stage_load(load_payload, RunState.fresh(1))
    add(_case("stage_load_count", load_out["loaded_count"], 5))
    add(_case("stage_load_digest_format",
              is_sha256_hex(load_out["source_digest"]), True))
    load_empty_raised = False
    try:
        stage_load({"raw_records": [], "_config": inline["_config"]},
                   RunState.fresh(1))
    except PilotInputError:
        load_empty_raised = True
    add(_case("stage_load_empty_raises", load_empty_raised, True))
    validate_payload = {"records": load_out["records"],
                        "_config": inline["_config"]}
    validate_raised = False
    violations: list[dict[str, Any]] = []
    try:
        stage_validate(validate_payload, RunState.fresh(1))
    except StageValidationError as exc:
        validate_raised = True
        violations = list(getattr(exc, "violations", []))
    add(_case("stage_validate_raises", validate_raised, True))
    add(_case("stage_validate_violations", len(violations) >= 1, True))
    clean_payload = {"records": load_out["records"][:4],
                     "_config": inline["_config"]}
    clean_out = stage_validate(clean_payload, RunState.fresh(1))
    add(_case("stage_validate_clean_count",
              clean_out["validated_count"], 4))
    structure_out = stage_structure(
        {"records": clean_out["records"], "_config": inline["_config"]},
        RunState.fresh(1))
    add(_case("stage_structure_count",
              len(structure_out["structured"]), 4))
    add(_case("stage_structure_buckets",
              structure_out["group_buckets"], {"A": 2, "B": 2}))
    annotate_out = stage_annotate({"records": clean_out["records"]},
                                  RunState.fresh(1))
    add(_case("stage_annotate_count",
              len(annotate_out["annotations"]), 4))
    add(_case("stage_annotate_thresholds",
              len(annotate_out["thresholds"]), 2))
    review_payload = {"structured": structure_out["structured"],
                      "annotations": annotate_out["annotations"]}
    review_out = stage_review(review_payload, RunState.fresh(1))
    add(_case("stage_review_ok", review_out["review_ok"], True))
    aggregate_out = stage_aggregate(
        {**review_payload, "review_ok": review_out["review_ok"],
         "group_buckets": structure_out["group_buckets"]},
        RunState.fresh(1))
    add(_case("stage_aggregate_sum",
              aggregate_out["summary"]["numeric_value_sum"], 10.0))

    # --- 端到端 runner（真实失败 + 显式捕获 + 守恒 + 链） ---
    run_a = run_pipeline(stages, inline)
    add(_case("pipeline_log_count", len(run_a.logs), 6))
    add(_case("pipeline_end_to_end",
              run_a.summary["end_to_end_reached"], True))
    add(_case("pipeline_has_failure", run_a.summary["failed_logs"], 1))
    add(_case("pipeline_conservation",
              run_a.summary["conservation_balanced"], True))
    add(_case("pipeline_chain_intact", run_a.summary["chain_intact"], True))
    add(_case("pipeline_failure_count",
              run_a.summary["failure_count"], 1))
    add(_case("pipeline_failure_context",
              bool(run_a.failures)
              and bool(run_a.failures[0].context.get("violations")), True))
    add(_case("pipeline_no_silent",
              all(e.status in LOG_STATUSES for e in run_a.logs), True))
    run_b = run_pipeline(stages, inline)
    add(_case("pipeline_deterministic_chain",
              [e.record_hash for e in run_a.logs],
              [e.record_hash for e in run_b.logs]))
    add(_case("pipeline_first_prev_is_genesis",
              run_a.logs[0].prev_hash, run_a.genesis))
    add(_case("pipeline_links_connected",
              all(run_a.logs[i].prev_hash == run_a.logs[i - 1].record_hash
                  for i in range(1, len(run_a.logs))), True))
    add(_case("pipeline_outcomes_count", len(run_a.outcomes), 6))
    add(_case("pipeline_state_complete",
              len(run_a.state.completed), 6))

    # --- 工具函数 ---
    add(_case("classify_exception_input",
              classify_exception(StageValidationError("x")),
              "input_validation"))
    add(_case("classify_exception_graph",
              classify_exception(DAGError("x")), "graph"))
    add(_case("classify_exception_unexpected",
              classify_exception(ValueError("x")).startswith("unexpected_"),
              True))
    add(_case("safe_message_truncates",
              len(safe_message("a " * 200, 50)) <= 50, True))
    add(_case("safe_message_flat", safe_message("a\nb  c"), "a b c"))
    add(_case("stage_elapsed_deterministic",
              stage_elapsed_ms(42, 2, "structure"),
              stage_elapsed_ms(42, 2, "structure")))
    add(_case("stage_elapsed_increases",
              stage_elapsed_ms(42, 0, "load")
              < stage_elapsed_ms(42, 5, "aggregate"), True))
    add(_case("stage_timestamp_ordered",
              stage_timestamp(BASE_DATETIME, 0.0)
              < stage_timestamp(BASE_DATETIME, 1000.0), True))
    degraded = degrade_output("validate", _validation_exc(),
                              validate_payload)
    add(_case("degrade_has_violations",
              len(degraded["violations"]) >= 1, True))
    add(_case("degrade_flag", degraded["degraded"], True))
    merged = merge_stage_inputs(stages[1], {"load": load_out},
                                ["load"], inline)
    add(_case("merge_contains_dep_digest",
              "load" in merged["_direct_input_digests"], True))
    add(_case("merge_contains_records", "records" in merged, True))

    # --- 渲染（纯内存，验证格式可解析） ---
    dag_payload = render_dag_payload(stages, run_a.order)
    report = render_markdown(run_a, dag_payload)
    add(_case("render_markdown_has_all_stages",
              all(sid in report for sid in run_a.order), True))
    add(_case("render_markdown_has_origin",
              run_a.data_origin in report, True))
    add(_case("render_markdown_has_acceptance",
              spec_of(STEP_NUM).acceptance[:8] in report, True))
    csv_rows = render_csv_rows(run_a.logs)
    add(_case("render_csv_rows_count", len(csv_rows), len(run_a.logs)))
    csv_text = render_csv_text(csv_rows, CSV_FIELDS)
    parsed_csv = list(csv.DictReader(_StringIO(csv_text)))
    add(_case("render_csv_text_parseable",
              len(parsed_csv), len(csv_rows)))
    jsonl_text = render_jsonl_text(run_a.logs)
    jsonl_lines = [ln for ln in jsonl_text.splitlines() if ln.strip()]
    add(_case("render_jsonl_line_count",
              len(jsonl_lines), len(run_a.logs)))
    add(_case("render_jsonl_parseable",
              all(isinstance(json.loads(ln), dict) for ln in jsonl_lines),
              True))
    failures_payload = render_failures_payload(run_a.failures)
    add(_case("render_failures_count",
              failures_payload["count"], len(run_a.failures)))
    chain_payload = render_chain_payload(
        run_a.logs, run_a.genesis,
        verify_chain(run_a.logs, run_a.genesis))
    add(_case("render_chain_links",
              chain_payload["link_count"], len(run_a.logs)))
    add(_case("render_chain_verification_ok",
              chain_payload["verification"]["ok"], True))
    resume_payload = render_resume_payload(
        run_a.state, remaining_stages(run_a.state.completed, run_a.order))
    add(_case("render_resume_completed",
              len(resume_payload["completed_stages"]), len(run_a.order)))
    add(_case("render_dag_valid", dag_payload["topologically_valid"], True))
    add(_case("render_dag_edge_count", dag_payload["edge_count"], 6))
    add(_case("render_summary_payload_step",
              render_summary_payload(run_a)["step"], STEP_NUM))
    add(_case("render_verification_payload_step",
              render_verification_payload(run_a)["step"], STEP_NUM))
    add(_case("render_selftest_payload_total",
              render_self_test_payload([{"passed": True}])["total"], 1))
    add(_case("build_index_empty",
              build_index_payload([], None)["file_count"], 0))

    return cases


# ---------------------------------------------------------------------------
# 9. 步骤实现
# ---------------------------------------------------------------------------


class Step034(Step):
    """034 pilot_experiment：六阶段端到端跑通，逐阶段日志与失败显式记录。"""

    SPEC_NUM = 34  # 与 steps_data.py 的 num=34 对应（审计按字面量校验）
    requires_human = False
    description = ("小样本跑通六阶段流水线；逐阶段留日志、哈希链与守恒，"
                   "异常显式捕获登记，不静默跳过")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.raw_payload: dict[str, Any] = {}
        self.stages: list[StageSpec] = []
        self.pilot_run: PilotRun | None = None
        self.summary: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_sources: dict[str, Any] = {}
        self.resume: Any = None
        self.written: list[_Path] = []

    def _load(self) -> None:
        self.raw_payload = load_pilot_payload(self.ctx, self.config)
        self.upstream_sources = probe_upstreams(self.ctx)
        self.raw_payload["_upstream_sources"] = dict(self.upstream_sources)
        self.resume = self.ctx.optional_input(RESUME_INPUT_NAME, kind="json")
        pipeline_raw = self.raw_payload.get("pipeline")
        if pipeline_raw is None:
            pipeline_raw = [dict(s) for s in DEFAULT_STAGES]
        self.stages = parse_stages(pipeline_raw)

    def _run(self) -> None:
        self.pilot_run = run_pipeline(self.stages, self.raw_payload,
                                config=self.config,
                                resume=self.resume if isinstance(
                                    self.resume, dict) else None)
        self.summary = dict(self.pilot_run.summary)

    def _write(self) -> list[_Path]:
        store = self.store
        run = self.pilot_run
        if run is None:
            raise StageExecutionError("pilot 运行尚未计算，无法写产物")
        self.selftest_results = self_test()
        written: list[_Path] = []
        logs = run.logs
        dag_payload = render_dag_payload(self.stages, run.order)
        chain_report = verify_chain(logs, run.genesis)

        # 目录型产物内的真实文件（JSONL / CSV / Markdown / JSON）。
        written.append(store.write_jsonl(
            F_RUN_LOG, [e.to_dict() for e in logs]))
        written.append(store.write_csv(
            F_STAGE_CSV, render_csv_rows(logs),
            fieldnames=list(CSV_FIELDS)))
        written.append(store.write_json(F_DAG, dag_payload))
        written.append(store.write_text(
            F_STAGE_MD, render_markdown(run, dag_payload)))
        written.append(store.write_json(
            F_FAILURES, render_failures_payload(run.failures)))
        written.append(store.write_json(
            F_CHAIN, render_chain_payload(logs, run.genesis, chain_report)))
        written.append(store.write_json(
            F_SUMMARY, render_summary_payload(run)))
        written.append(store.write_json(
            F_RESUME, render_resume_payload(
                run.state,
                remaining_stages(run.state.completed, run.order))))

        # _index.json：列出目录内每个真实文件的 SHA-256（置于文件写完之后）。
        dir_base = store.resolve(ARTIFACT_DIR)
        dir_files = sorted(
            [p for p in written
             if p.is_file() and p.is_relative_to(dir_base)
             and p.name != "_index.json"],
            key=lambda p: str(p),
        )
        written.append(store.write_json(
            F_INDEX, build_index_payload(dir_files, store)))

        # 目录外的辅助产物。
        written.append(store.write_json(
            F_SELFTEST,
            render_self_test_payload(self.selftest_results)))
        written.append(store.write_json(
            F_VERIFICATION, render_verification_payload(run)))

        self.written = written
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._run()
        written = self._write()
        return self.ctx.result(
            artifacts=written,
            metrics={
                "executed_stages": self.summary["executed_stages"],
                "total_stages": self.summary["total_stages"],
                "success_logs": self.summary["success_logs"],
                "failed_logs": self.summary["failed_logs"],
                "conservation_balanced":
                    self.summary["conservation_balanced"],
                "end_to_end_reached": self.summary["end_to_end_reached"],
                "chain_intact": self.summary["chain_intact"],
                "failure_count": self.summary["failure_count"],
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_sources": self.upstream_sources,
                "resumed_from_breakpoint":
                    self.summary["resumed_from_breakpoint"],
                "data_origin": self.summary["data_origin"],
            },
            note="六阶段真实执行并逐阶段留日志；异常显式捕获登记、不静默跳过；"
                 "确定性时钟保证可复现，wall_ms 为真实测量值",
        )

    def _checks(self) -> list[Check]:
        """把 034 验收标准逐条转成基于产物内容/真实复算的断言。"""
        run = self.pilot_run
        checks: list[Check] = []
        if run is None:
            return [Check("run_computed", False, "pilot 运行未计算",
                          F_SUMMARY)]
        store = self.store
        logs = run.logs
        executed_ids = [e.stage_id for e in logs]
        conservation = check_conservation(logs, executed_ids)
        chain_report = verify_chain(logs, run.genesis)

        index_path = store.resolve(F_INDEX)
        index_obj = (io.read_json(index_path)
                     if index_path.is_file() else {})
        index_files = index_obj.get("files", [])
        dir_base = store.resolve(ARTIFACT_DIR)
        real_files = [p for p in dir_base.rglob("*")
                      if p.is_file() and p.name != "_manifest.json"]

        checks.append(Check(
            "artifact_dir_exists",
            dir_base.is_dir(),
            f"目录型产物 {ARTIFACT_DIR} {'存在' if dir_base.is_dir() else '缺失'}",
            F_INDEX))
        checks.append(Check(
            "artifact_dir_has_min_files_and_index",
            len([p for p in real_files if p.name != "_index.json"]) >= 2
            and index_path.is_file(),
            f"目录内真实文件 {len(real_files)} 个并含 _index.json",
            F_INDEX))
        index_ok = bool(index_files)
        for record in index_files:
            resolved = store.resolve(record.get("path", ""))
            if (not resolved.is_file()
                    or io.sha256_file(resolved) != record.get("sha256", "")):
                index_ok = False
                break
        checks.append(Check(
            "index_sha256_matches_every_file",
            index_ok,
            f"_index.json 列出 {len(index_files)} 个文件且 SHA-256 逐一复算一致",
            F_INDEX))
        jsonl_rows = (io.read_jsonl(store.resolve(F_RUN_LOG))
                      if store.exists(F_RUN_LOG) else [])
        checks.append(Check(
            "run_log_line_count_matches_stages",
            len(jsonl_rows) == len(logs) and len(jsonl_rows) > 0,
            f"JSONL 行数 {len(jsonl_rows)} 应等于日志条数 {len(logs)}",
            F_RUN_LOG))
        checks.append(Check(
            "every_stage_has_exactly_one_log",
            len(executed_ids) == len(set(executed_ids))
            and set(executed_ids) == set(run.order),
            "每个阶段恰有一条日志且无重复阶段",
            F_RUN_LOG))
        checks.append(Check(
            "log_conservation_balanced",
            conservation["balanced"]
            and conservation["logged"] == len(executed_ids),
            f"守恒：执行 {conservation['executed']} = 成功 "
            f"{conservation['success']} + 失败 {conservation['failed']}",
            F_SUMMARY))
        checks.append(Check(
            "hash_chain_intact",
            chain_report["ok"]
            and chain_report["checked"] == len(logs),
            f"SHA-256 哈希链逐条复算：{chain_report['reason']}",
            F_CHAIN))
        links_ok = bool(logs) and logs[0].prev_hash == run.genesis
        for i in range(1, len(logs)):
            if logs[i].prev_hash != logs[i - 1].record_hash:
                links_ok = False
                break
        checks.append(Check(
            "chain_links_connected",
            links_ok,
            "首条 prev_hash 等于起点，后续 prev_hash 等于上一条 record_hash",
            F_CHAIN))
        failure_obj = (io.read_json(store.resolve(F_FAILURES))
                       if store.exists(F_FAILURES) else {})
        failure_records = failure_obj.get("failures", [])
        checks.append(Check(
            "failures_explicitly_recorded",
            len(failure_records) == conservation["failed"]
            == run.summary.get("failure_count"),
            f"失败日志 {conservation['failed']} 条与失败明细 "
            f"{len(failure_records)} 条、汇总一致",
            F_FAILURES))
        failure_fields_ok = True
        for record in failure_records:
            if not (record.get("error_type") and record.get("stage_id")
                    and record.get("reason")
                    and isinstance(record.get("context"), dict)
                    and record.get("context")):
                failure_fields_ok = False
                break
        checks.append(Check(
            "failure_entries_have_type_stage_reason_context",
            failure_fields_ok,
            "每条失败明细含异常类型、阶段、原因与完整上下文",
            F_FAILURES))
        checks.append(Check(
            "no_silent_failure",
            all(e.status in LOG_STATUSES
                and (e.status == "success" or (e.error_type and e.reason))
                for e in logs),
            "全部日志状态合法，失败条目含类型与原因（无静默）",
            F_RUN_LOG))
        dag_obj = (io.read_json(store.resolve(F_DAG))
                   if store.exists(F_DAG) else {})
        checks.append(Check(
            "dag_topologically_valid",
            dag_is_valid(dag_obj.get("topological_order", []), self.stages)
            and bool(dag_obj.get("edges")),
            "阶段依赖 DAG 拓扑序经复算合法且含依赖边",
            F_DAG))
        checks.append(Check(
            "end_to_end_all_stages_executed",
            len(executed_ids) == len(run.order) == len(self.stages),
            f"六阶段全部执行 {len(executed_ids)}/{len(self.stages)}，端到端跑通",
            F_SUMMARY))
        csv_rows = (io.read_csv(store.resolve(F_STAGE_CSV))
                    if store.exists(F_STAGE_CSV) else [])
        checks.append(Check(
            "csv_row_count_matches_logs",
            len(csv_rows) == len(logs),
            f"CSV 行数 {len(csv_rows)} 应等于日志条数 {len(logs)}",
            F_STAGE_CSV))
        report_text = (store.read_text(F_STAGE_MD)
                       if store.exists(F_STAGE_MD) else "")
        checks.append(Check(
            "markdown_contains_all_stages",
            bool(report_text)
            and all(sid in report_text for sid in run.order),
            "Markdown 报告逐条列出全部阶段",
            F_STAGE_MD))
        checks.append(Check(
            "markdown_declares_data_origin",
            bool(report_text) and run.data_origin in report_text,
            f"报告声明数据来源 {run.data_origin}",
            F_STAGE_MD))
        checks.append(Check(
            "markdown_restates_acceptance",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:8] in report_text,
            "报告回写原始验收标准便于人工复核",
            F_STAGE_MD))
        resume_obj = (io.read_json(store.resolve(F_RESUME))
                      if store.exists(F_RESUME) else {})
        expected_head = logs[-1].record_hash if logs else run.genesis
        checks.append(Check(
            "resume_state_consistent",
            resume_obj.get("chain_head") == expected_head
            and resume_obj.get("resume_point")
            == resolve_resume_point(executed_ids, run.order),
            "断点状态链头与续跑点与本次执行真实复算一致",
            F_RESUME))
        checks.append(Check(
            "all_hashes_are_sha256_hex",
            all(is_sha256_hex(h)
                for e in logs
                for h in (e.input_hash, e.output_hash,
                          e.prev_hash, e.record_hash)),
            "全部输入输出/链哈希为 64 位 SHA-256 十六进制",
            F_RUN_LOG))
        checks.append(Check(
            "log_entries_json_roundtrip",
            all(LogEntry.from_dict(e.to_dict()).to_dict() == e.to_dict()
                for e in logs),
            "逐条日志 JSON 往返一致",
            F_RUN_LOG))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            F_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step034


# ---------------------------------------------------------------------------
# 10. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 034 pilot_experiment：小样本跑通完整链路")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部内置自测名称")
    args = parser.parse_args(argv)

    if args.list_tests:
        for case in self_test():
            print(("PASS" if case["passed"] else "FAIL") + "  "
                  + case["name"])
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
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    _sys.exit(main())
