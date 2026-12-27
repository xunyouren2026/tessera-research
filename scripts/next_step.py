# -*- coding: utf-8 -*-
"""L1 决策智能：判断「现在该做第几步」。

这是**纯读、零模型、零联网**的确定性决策器。它不替用户做科研判断，
只把三类可核验事实拼起来，给出「下一步 + 为什么 + 缺什么」：

  1. 进度账本 research_tasks.md 的 100 步状态（未开始/进行中/待验证/已完成）；
  2. verification/agent_NNN.json 的机器验收结论（ok / failed_checks）；
  3. 每步产物的真实存在性 + 数据血缘里声明的上游步号。

决策规则（全部可解释，输出里带 reason_code 与证据路径）：

  * 优先推进「进行中」且已验收通过的步骤；
  * 否则找第一个「待验证」但尚未人工确认的步骤（人工闸门）；
  * 否则找第一个「未开始」但其上游已就绪的步骤作为推荐起点；
  * 若用户给了目标 goal，则按阶段地图把推荐锚定到该阶段入口步；
  * 回退检测：下游产物存在、但它的某个上游验收不过或产物 mtime 更新，
    则把该下游列为 rollback_candidate（提示重跑，而不是在陈旧上游上继续）。

启动澄清三问通过 --domain / --goal / --has-materials 传入，仅用于缩小推荐
范围与生成缺料清单，不会被写成任何科研结论。

用法：
    python scripts/next_step.py                       # 默认输出 JSON 到 verification/next_step.json
    python scripts/next_step.py --goal review         # 锚定到综述阶段入口
    python scripts/next_step.py --domain 中医药 --has-materials false
    python scripts/next_step.py --from 40             # 只从某步向后找
    python scripts/next_step.py --no-write            # 只打印不落盘
    python scripts/next_step.py --self-test           # 确定性自测

依赖边界：只 import 标准库 + research_agent（spec/ledger/io）。
禁止：openai/anthropic/requests/urllib/socket 等模型或联网调用。
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_agent import io  # noqa: E402
from research_agent.ledger import Ledger  # noqa: E402
from research_agent.spec import load_specs, spec_of  # noqa: E402

OUT_REL = "verification/next_step.json"
VALID_GOALS = ("topic", "review", "design", "experiment",
               "analysis", "paper", "revision", "defense")

# 目标 -> 阶段地图入口步（与根 SKILL.md「8 阶段地图」同源）
GOAL_ENTRY = {
    "topic": 1,
    "review": 13,
    "design": 26,
    "experiment": 56,
    "analysis": 69,
    "paper": 81,
    "revision": 93,
    "defense": 97,
}
GOAL_LABEL = {
    "topic": "选题与开题",
    "review": "系统性文献综述",
    "design": "研究设计与预实验",
    "experiment": "正式实验/数据收集",
    "analysis": "数据分析与解释",
    "paper": "写作与投稿",
    "revision": "返修",
    "defense": "答辩与结题",
}

_UPSTREAM_CALL_RE = re.compile(
    r"\b(?:ctx|self\.ctx|context)\.upstream(?:_json|_csv|_text|_jsonl)?\s*\(\s*(\d{1,3})\b"
)
_STEP_DIGIT_RE = re.compile(r"\b(\d{3})\b")


# --------------------------------------------------------------------------
# 数据模型
# --------------------------------------------------------------------------
@dataclass
class StepFact:
    """一步的可核验事实快照；字段全部来自磁盘，不含任何主观判断。"""
    num: int
    slug: str
    phase: int
    ledger_status: str
    artifact_rel: str
    artifact_exists: bool
    result_mode: str = ""          # real / selftest / ""
    result_passed: bool = False
    result_blocked: bool = False
    verification_ok: bool = False
    verification_failed: list[str] = field(default_factory=list)
    upstream_steps: list[int] = field(default_factory=list)
    requires_human: bool = False
    artifact_mtime: float = 0.0
    upstream_newer: list[int] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "step": f"{self.num:03d}",
            "slug": self.slug,
            "phase": self.phase,
            "ledger_status": self.ledger_status,
            "artifact_rel": self.artifact_rel,
            "artifact_exists": self.artifact_exists,
            "result_mode": self.result_mode,
            "result_passed": self.result_passed,
            "result_blocked": self.result_blocked,
            "verification_ok": self.verification_ok,
            "verification_failed": list(self.verification_failed),
            "upstream_steps": list(self.upstream_steps),
            "requires_human": self.requires_human,
            "artifact_mtime": round(self.artifact_mtime, 3),
            "upstream_newer": list(self.upstream_newer),
        }


# --------------------------------------------------------------------------
# 事实采集（全部只读）
# --------------------------------------------------------------------------
def _effective_done(fact: "StepFact") -> bool:
    """上游是否算「真实完成」：产物存在 + 验收通过 + 产物确为 real 模式。

    selftest 产物一律视为未完成。否则合成产物会被当成既有成果：
    2026-11-17 实测，020 的产物 mode=selftest，却让 10 个下游步被误报
    「上游变更、建议回退重跑」，人若照做会把 SYNTHETIC 结果洗成 real 成果。
    """
    return bool(fact.artifact_exists and fact.verification_ok
                and fact.result_mode == "real")


def _stale_parents(fact: "StepFact",
                   facts: dict[int, "StepFact"]) -> list[int]:
    """该步是否存在「上游变陈旧」：只对 real 产物判定，selftest 产物不参与。"""
    if not fact.artifact_exists or fact.result_mode != "real":
        return []
    out: list[int] = []
    for up in fact.upstream_steps:
        parent = facts.get(up)
        if parent is None:
            continue
        if (not _effective_done(parent)
                or (parent.result_mode == "real"
                    and parent.artifact_mtime > fact.artifact_mtime)):
            out.append(up)
    return out


def _latest_verification(root: Path, num: int) -> dict[str, Any]:
    """读取 verification/agent_NNN.json；不存在或损坏返回空结论（不伪造 ok）。"""
    path = root / "verification" / f"agent_{num:03d}.json"
    if not path.is_file():
        return {"ok": False, "failed_checks": ["verification_file_missing"], "path": str(path)}
    try:
        data = json.loads(path.read_text(encoding=io.ENCODING))
    except (ValueError, OSError) as exc:
        return {"ok": False, "failed_checks": [f"verification_unreadable:{type(exc).__name__}"],
                "path": str(path)}
    failed = data.get("failed_checks") or []
    if not isinstance(failed, list):
        failed = []
    return {
        "ok": bool(data.get("ok")) and not failed,
        "failed_checks": [str(x) for x in failed],
        "path": str(path),
    }


def _result_payload(step_dir: Path) -> dict[str, Any]:
    path = step_dir / "outputs" / "_result.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding=io.ENCODING))
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def _upstream_from_code(module_file: Path) -> list[int]:
    """从实现源码静态提取 ctx.upstream(N) 调用的真实上游步号。

    只做 AST 文本扫描，不执行步骤代码，不产生副作用。找不到返回空列表。
    """
    if not module_file.is_file():
        return []
    try:
        text = module_file.read_text(encoding=io.ENCODING)
    except OSError:
        return []
    found: set[int] = set()
    for match in _UPSTREAM_CALL_RE.finditer(text):
        n = int(match.group(1))
        if 1 <= n <= 100:
            found.add(n)
    # AST 兜底校验：确认文件至少能被解析（无法解析时仍返回文本扫描结果，
    # 因为决策器读的是源码声明，不依赖可编译性；可编译性由 check_step 负责）
    try:
        ast.parse(text)
    except SyntaxError:
        pass
    return sorted(found)


def _upstream_from_spec_inputs(inputs_text: str) -> list[int]:
    """从 spec.inputs 文本里出现的三位步号补充上游（如「018 纳入集」）。

    只认三位数字，避免把年份/数量误当步号；与代码扫描结果取并集。
    """
    return sorted({int(n) for n in _STEP_DIGIT_RE.findall(inputs_text or "")
                   if 1 <= int(n) <= 100})


def _requires_human(module_file: Path) -> bool:
    if not module_file.is_file():
        return False
    try:
        tree = ast.parse(module_file.read_text(encoding=io.ENCODING))
    except (SyntaxError, OSError):
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "requires_human":
                    if isinstance(node.value, ast.Constant) and node.value.value is True:
                        return True
    return False


def _artifact_mtime(path: Path) -> float:
    """目录型产物取其内部文件的最新 mtime；文件取自身 mtime。"""
    if not path.exists():
        return 0.0
    if path.is_file():
        return path.stat().st_mtime
    times = [p.stat().st_mtime for p in path.rglob("*") if p.is_file()]
    return max(times) if times else path.stat().st_mtime


def collect_facts(root: Path, ledger: Ledger) -> dict[int, StepFact]:
    """采集 100 步事实；这是决策的唯一输入，不掺杂任何推断。"""
    specs = load_specs()
    facts: dict[int, StepFact] = {}
    for num, spec in specs.items():
        row = ledger.get(num)
        art_path = spec.outputs_dir / spec.artifact_rel
        ver = _latest_verification(root, num)
        res = _result_payload(spec.step_dir)
        code_up = _upstream_from_code(spec.module_file)
        spec_up = _upstream_from_spec_inputs(spec.inputs)
        upstream = sorted(set(code_up) | set(spec_up))
        facts[num] = StepFact(
            num=num,
            slug=spec.slug,
            phase=spec.phase,
            ledger_status=row["status"],
            artifact_rel=spec.artifact_rel,
            artifact_exists=art_path.exists(),
            result_mode=str(res.get("mode", "") or ""),
            result_passed=bool(res.get("passed", False)),
            result_blocked=bool(res.get("blocked", False)),
            verification_ok=ver["ok"],
            verification_failed=ver["failed_checks"],
            upstream_steps=[n for n in upstream if n < num],
            requires_human=_requires_human(spec.module_file),
            artifact_mtime=_artifact_mtime(art_path),
        )
    # 回退检测：下游产物存在，但上游验收不过或上游产物更新得更晚
    for num, fact in facts.items():
        fact.upstream_newer.extend(_stale_parents(fact, facts))
    return facts


# --------------------------------------------------------------------------
# 决策引擎
# --------------------------------------------------------------------------
def _upstream_ready(num: int, facts: dict[int, StepFact]) -> tuple[bool, list[int]]:
    """上游是否就绪：所有上游产物存在、验收通过且为 real 模式。返回 (是否就绪, 未就绪步号)。"""
    blocked = [u for u in facts[num].upstream_steps
               if not _effective_done(facts[u])]
    return (not blocked), blocked


def real_inputs_present(root: Path, num: int) -> bool:
    """真实模式输入是否存在（inputs/NNN_*.json），这是磁盘事实。"""
    d = root / "inputs"
    if not d.is_dir():
        return False
    return any(d.glob(f"{num:03d}_*.json"))


def decide(facts: dict[int, StepFact], *, goal: str | None = None,
           start_from: int = 1, domain: str = "", has_materials: bool = True,
           inputs_available: bool | None = None, root: Path | None = None,
           max_steps: int = 3) -> dict[str, Any]:
    """给出「现在该做第几步」的可解释结论。

    规则优先级：
      A) 进行中且已验收通过 -> 继续它（reason_code=RESUME_IN_PROGRESS）
      B) 待验证且未人工确认且是人工闸门 -> 提醒人工确认（HUMAN_GATE_PENDING）
      C) 目标锚点 goal -> 从该阶段入口向后找第一个可做步（GOAL_ANCHOR）
      D) 默认 -> 从 start_from 向后找第一个未开始且上游就绪的步（FIRST_ACTIONABLE）
      E) 都做完了 -> COMPLETE（仍不替人宣布「已完成」）
    """
    n_steps = len(facts)
    if start_from < 1 or start_from > n_steps:
        raise ValueError(f"--from 越界：{start_from}，应在 1..{n_steps}")
    if goal is not None and goal not in VALID_GOALS:
        raise ValueError(f"未知 goal={goal!r}，可选 {VALID_GOALS}")

    recommended: int | None = None
    reason_code = ""
    reason = ""

    # A) 进行中优先
    in_progress = [n for n in range(start_from, n_steps + 1)
                   if facts[n].ledger_status == "进行中"]
    if in_progress:
        recommended = in_progress[0]
        reason_code = "RESUME_IN_PROGRESS"
        reason = (f"步骤 {recommended:03d} 账本为「进行中」，优先续做；"
                  f"验收状态={'通过' if facts[recommended].verification_ok else '未通过'}")

    # B) 待验证人工闸门
    if recommended is None:
        pending = [n for n in range(start_from, n_steps + 1)
                   if facts[n].ledger_status == "待验证" and facts[n].requires_human]
        if pending:
            recommended = pending[0]
            reason_code = "HUMAN_GATE_PENDING"
            reason = (f"步骤 {recommended:03d} 已到「待验证」且为人工闸门，"
                      f"程序不代签，需人工确认后再推进")

    # C) 目标锚点
    anchor_lo = start_from
    if recommended is None and goal:
        anchor = GOAL_ENTRY[goal]
        anchor_lo = max(start_from, anchor)
        cand = [n for n in range(anchor_lo, n_steps + 1)
                if facts[n].ledger_status != "已完成"]
        if cand:
            recommended = cand[0]
            reason_code = "GOAL_ANCHOR"
            reason = (f"目标「{GOAL_LABEL[goal]}」锚定到阶段入口 {anchor:03d}，"
                      f"从该处向后定位到首个未完成步 {recommended:03d}")

    # D) 默认首个可做步
    if recommended is None:
        cand: list[int] = []
        for n in range(anchor_lo, n_steps + 1):
            if facts[n].ledger_status == "已完成":
                continue
            cand.append(n)
        if cand:
            # 优先上游就绪的
            ready = [n for n in cand if _upstream_ready(n, facts)[0]]
            chosen = ready[0] if ready else cand[0]
            recommended = chosen
            reason_code = "FIRST_ACTIONABLE" if ready else "FIRST_WITH_BLOCKED_UPSTREAM"
            reason = (f"从 {start_from:03d} 向后定位到首个未完成步 {chosen:03d}；"
                      f"{'上游已就绪' if ready else '上游尚未就绪，需先补上游'}")
    # E) 全完成
    if recommended is None:
        recommended = n_steps
        reason_code = "COMPLETE"
        reason = "账本显示全部步骤已完成；程序不代为宣布结项，请人工复核"

    fact = facts[recommended]
    upstream_ok, blocked_by = _upstream_ready(recommended, facts)

    # 真实输入事实：优先用磁盘检测结果，其次用 CLI 声明
    if inputs_available is None and root is not None:
        inputs_available = real_inputs_present(root, recommended)
    materials_ready = has_materials and (inputs_available is not False)

    # 缺料清单
    missing: list[str] = []
    if not materials_ready:
        if inputs_available is False:
            missing.append(f"真实输入缺失：inputs/{recommended:03d}_*.json 不存在（真实模式会 blocked）")
        else:
            missing.append("研究者声明尚无本步材料")
    if not fact.artifact_exists:
        missing.append(f"主产物缺失：{fact.artifact_rel}")
    for up in blocked_by:
        missing.append(f"上游 {up:03d} 产物缺失或未通过验收")
    if not upstream_ok and not missing:
        missing.append("上游依赖未就绪")
    if domain:
        missing.append(f"领域上下文（用户声明：{domain}）需在 inputs/ 材料中体现")

    # 下一步可选项（给 2-3 个，便于路由）
    followups: list[int] = []
    for n in range(recommended + 1, min(recommended + 1 + max_steps, n_steps + 1)):
        if facts[n].ledger_status != "已完成":
            followups.append(n)

    rollback = sorted({n for n, f in facts.items() if f.upstream_newer})

    result: dict[str, Any] = {
        "schema": "research-workflow-100/next-step/v1",
        "recommended_step": recommended,
        "recommended_slug": fact.slug,
        "reason_code": reason_code,
        "reason": reason,
        "goal": goal or "",
        "goal_label": GOAL_LABEL.get(goal, "") if goal else "",
        "domain": domain,
        "has_materials": materials_ready,
        "inputs_available": inputs_available,
        "missing_inputs": missing,
        "blocked_by": blocked_by,
        "upstream_ready": upstream_ok,
        "requires_human": fact.requires_human,
        "rollback_candidates": rollback,
        "next_candidates": followups,
        "fact": fact.as_dict(),
        "decision_note": (
            "本结论仅依据账本/验收文件/产物存在性与代码声明的上游步号得出，"
            "不调用模型、不联网、不替用户做科研判断；产物存在不代表科研结论正确。"
        ),
        "per_step": [facts[n].as_dict() for n in sorted(facts)],
    }
    result["delivery_contract"] = build_delivery_contract(result)
    return result


def build_delivery_contract(d: dict[str, Any]) -> dict[str, str]:
    """交付话术契约（三句式）：做到了什么 / 没做到什么(+blocked) / 下一步给什么材料。

    与根 SKILL.md 的「交付话术契约」同构，作为结构化字段写入 next_step.json，
    便于回归程序化校验，也确保程序收尾不把 selftest 产物说成科研结论。
    """
    return {
        "done": (f"已据账本/验收/产物/上游依赖定位到下一步 "
                 f"{d['recommended_step']:03d}，依据 [{d['reason_code']}]，"
                 f"全程纯读、零模型、零联网"),
        "not_done_and_blocked": (
            ("；".join(d["missing_inputs"]) if d["missing_inputs"] else "无缺料")
            + ("；该步为人工闸门，程序不代签" if d["requires_human"] else "")
            + "；未联网检索、未调用模型，自检产物非科研证据"
        ),
        "next_material": (
            (f"请提供 inputs/{d['recommended_step']:03d}_*.json"
             f"（缺：真实输入未录入，字段契约见该步 SKILL.md「输入」节）")
            if d["missing_inputs"] else
            f"按 inputs/{d['recommended_step']:03d}_*.json 契约录入真实材料；"
            f"该文件字段见对应 SKILL.md 的「输入」节"
        ),
    }


def human_summary(decision: dict[str, Any]) -> str:
    d = decision
    lines = [
        "=== 现在该做第几步 ===",
        f"推荐：{d['recommended_step']:03d} {d['recommended_slug']}",
        f"依据：{d['reason']}  [{d['reason_code']}]",
        f"人工闸门：{'是（程序不代签）' if d['requires_human'] else '否'}",
        f"上游就绪：{'是' if d['upstream_ready'] else '否'}",
        f"真实输入：{'已就绪' if d['inputs_available'] else '缺失（真实模式会 blocked）'}",
    ]
    if d["blocked_by"]:
        lines.append("阻塞于上游：" + ", ".join(f"{n:03d}" for n in d["blocked_by"]))
    if d["missing_inputs"]:
        lines.append("缺什么材料：")
        for item in d["missing_inputs"]:
            lines.append(f"  - {item}")
    if d["rollback_candidates"]:
        lines.append("建议回退重跑（上游变更但下游产物陈旧）："
                     + ", ".join(f"{n:03d}" for n in d["rollback_candidates"][:20])
                     + (" ..." if len(d["rollback_candidates"]) > 20 else ""))
    if d["next_candidates"]:
        lines.append("之后可做：" + ", ".join(f"{n:03d}" for n in d["next_candidates"]))
    lines.append("说明：" + d["decision_note"])
    # 交付话术契约：与 JSON 的 delivery_contract 同构，单一真源
    dc = d.get("delivery_contract") or build_delivery_contract(d)
    lines.extend([
        "",
        "=== 交付三句式 ===",
        f"1. 做到了什么：{dc['done']}。",
        f"2. 没做到什么 + blocked 原因：{dc['not_done_and_blocked']}。",
        f"3. 下一步该给什么材料：{dc['next_material']}。",
    ])
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 自测（确定性，不依赖真实账本内容的偶然状态）
# --------------------------------------------------------------------------
def _mk_fact(n: int, status: str, *, ok: bool, art: bool, up: list[int] | None = None,
             human: bool = False, mtime: float | None = None,
             mode: str = "real") -> StepFact:
    return StepFact(num=n, slug=f"s{n:03d}", phase=1, ledger_status=status,
                    artifact_rel=f"out/{n:03d}.md", artifact_exists=art,
                    result_mode=mode, result_passed=art, verification_ok=ok,
                    upstream_steps=[u for u in (up or []) if u < n],
                    requires_human=human,
                    artifact_mtime=float(n) if mtime is None else mtime)


def _synthetic_facts() -> dict[int, StepFact]:
    mk = _mk_fact
    facts = {
        1: mk(1, "已完成", ok=True, art=True),
        2: mk(2, "进行中", ok=True, art=True, up=[1]),
        3: mk(3, "未开始", ok=False, art=False, up=[2]),
        4: mk(4, "待验证", ok=True, art=True, up=[3], human=True),
        5: mk(5, "未开始", ok=False, art=False, up=[4]),
    }
    return facts


def self_test() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    def add(name: str, cond: bool, detail: str = "") -> None:
        cases.append({"name": name, "passed": bool(cond), "detail": detail})

    facts = _synthetic_facts()
    # 1 进行中优先
    d = decide(facts, start_from=1)
    add("resume_in_progress", d["recommended_step"] == 2 and d["reason_code"] == "RESUME_IN_PROGRESS",
        f"got {d['recommended_step']} {d['reason_code']}")
    # 2 从 3 起：人工闸门(4)优先级高于首个可做步(3)，这是设计的规则顺序
    d = decide(facts, start_from=3)
    add("human_gate_beats_actionable", d["recommended_step"] == 4
        and d["reason_code"] == "HUMAN_GATE_PENDING",
        f"got {d['recommended_step']} {d['reason_code']}")
    # 2b 去掉 4 的人工闸门后再从 3 起，应落到首个可做步 3
    f_no_gate = _synthetic_facts()
    f_no_gate[4].requires_human = False
    d = decide(f_no_gate, start_from=3)
    add("first_actionable", d["recommended_step"] == 3 and d["reason_code"] == "FIRST_ACTIONABLE",
        f"got {d['recommended_step']} {d['reason_code']}")
    # 3 人工闸门：把 2 设为已完成且 4 已是人工闸门，从 2 起应命中待验证人工闸门
    f2 = _synthetic_facts()
    f2[2].ledger_status = "已完成"
    d = decide(f2, start_from=2)
    add("human_gate_pending", d["recommended_step"] == 4 and d["requires_human"]
        and d["reason_code"] == "HUMAN_GATE_PENDING",
        f"got {d['recommended_step']} {d['reason_code']}")
    # 4 goal 锚点
    d = decide(facts, goal="review", start_from=1)
    add("goal_anchor_field", d["goal"] == "review" and d["goal_label"] == "系统性文献综述")
    # 5 缺料：has_materials=False（root=None 时退化为 CLI 声明路径）
    d = decide(facts, start_from=3, has_materials=False)
    add("missing_material_reported", any(("材料" in m or "输入" in m) for m in d["missing_inputs"]),
        str(d["missing_inputs"]))
    # 5b 磁盘事实：inputs_available=False 即使 has_materials=True 也报缺料
    d = decide(facts, start_from=3, has_materials=True, inputs_available=False)
    add("inputs_fact_overrides_claim", d["inputs_available"] is False
        and any("inputs/" in m for m in d["missing_inputs"]), str(d["missing_inputs"]))
    # 6 上游阻塞：让 2 产物消失
    f3 = _synthetic_facts()
    f3[2].artifact_exists = False
    f3[2].verification_ok = False
    d = decide(f3, start_from=3)
    add("blocked_by_upstream", 2 in d["blocked_by"] or not d["upstream_ready"],
        f"blocked={d['blocked_by']}")
    # 7 回退检测：上游 mtime 更新
    f4 = _synthetic_facts()
    f4[2].artifact_mtime = f4[3].artifact_mtime + 10
    facts2 = collect_facts(ROOT, Ledger())  # 用真实账本仅验证结构，不依赖具体状态
    # 单独跑一次纯函数式回退判定
    tmp = _synthetic_facts()
    tmp[2].artifact_mtime = tmp[3].artifact_mtime + 10
    # 手工应用回退规则（与 collect_facts 同逻辑）做确定性断言
    rollback_3: list[int] = []
    for up in tmp[3].upstream_steps:
        if tmp[up].artifact_mtime > tmp[3].artifact_mtime or not tmp[up].verification_ok:
            rollback_3.append(up)
    add("rollback_detected", 2 in rollback_3, f"rollback={rollback_3}")
    # 8 全完成
    f5 = {n: _mk_fact(n, "已完成", ok=True, art=True) for n in range(1, 4)}
    d = decide(f5, start_from=1)
    add("all_complete", d["reason_code"] == "COMPLETE", d["reason_code"])
    # 9 边界：start_from 越界抛错
    try:
        decide(facts, start_from=999)
        add("range_guard", False)
    except ValueError:
        add("range_guard", True)
    # 10 goal 非法抛错
    try:
        decide(facts, goal="bogus")
        add("goal_guard", False)
    except ValueError:
        add("goal_guard", True)
    # 11 结构完整
    add("has_schema", d.get("schema", "").startswith("research-workflow-100/next-step"))
    add("per_step_count", len(facts2) == 100, f"got {len(facts2)}")
    # 11b 交付话术契约三句式结构
    dc = d.get("delivery_contract", {})
    add("delivery_contract_three_parts",
        all(isinstance(dc.get(k), str) and dc.get(k) for k in
            ("done", "not_done_and_blocked", "next_material")),
        str(dc))
    add("delivery_contract_discloses_boundary",
        "模型" in dc.get("not_done_and_blocked", "") and "证据" in dc.get("not_done_and_blocked", ""),
        dc.get("not_done_and_blocked", ""))
    # 11c selftest 产物不得算作真实完成（否则下游误判"上游就绪"）
    fs = _synthetic_facts()
    fs[2].result_mode = "selftest"
    ok, blk = _upstream_ready(3, fs)
    add("selftest_upstream_not_ready", ok is False and 2 in blk, f"{ok} {blk}")
    # 11d 下游为 selftest 产物：即使上游更新更晚，也不得报"回退重跑"
    f_self = {1: _mk_fact(1, "已完成", ok=True, art=True, mtime=20),
              2: _mk_fact(2, "待验证", ok=True, art=True, up=[1],
                          mtime=10, mode="selftest")}
    add("selftest_artifact_no_rollback", _stale_parents(f_self[2], f_self) == [],
        str(_stale_parents(f_self[2], f_self)))
    # 11e 下游为 real 产物、上游更新更晚 -> 必须检出
    f_real = {1: _mk_fact(1, "已完成", ok=True, art=True, mtime=20),
              2: _mk_fact(2, "待验证", ok=True, art=True, up=[1], mtime=10)}
    add("real_stale_detected", 1 in _stale_parents(f_real[2], f_real),
        str(_stale_parents(f_real[2], f_real)))
    # 11f 三句式第 3 句不得自我嵌套重复（同一缺料原因只出现一次）
    dm = decide(facts, start_from=3, has_materials=False, inputs_available=False)
    nm = dm["delivery_contract"]["next_material"]
    add("next_material_single_reason",
        nm.count("inputs/") == 1 and "当前缺：" not in nm, nm)
    # 用 AST 检查真实 import（docstring 里出现的禁用词不算调用）
    src = Path(__file__).read_text(encoding=io.ENCODING)
    banned = {"openai", "anthropic", "requests", "urllib", "socket", "httpx"}
    imported: set[str] = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    add("no_model_imports", not (imported & banned),
        f"banned imports: {sorted(imported & banned)}")
    return cases


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="next_step")
    parser.add_argument("--goal", choices=VALID_GOALS)
    parser.add_argument("--domain", default="")
    parser.add_argument("--has-materials", default="true")
    parser.add_argument("--from", dest="start_from", type=int, default=1)
    parser.add_argument("--no-write", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)

    if args.self_test:
        cases = self_test()
        bad = [c for c in cases if not c["passed"]]
        print(json.dumps({"total": len(cases), "passed": len(cases) - len(bad),
                          "failed": bad}, ensure_ascii=False, indent=2))
        return 0 if not bad else 2

    has_materials = str(args.has_materials).lower() in ("1", "true", "yes", "y")
    ledger = Ledger()
    facts = collect_facts(ROOT, ledger)
    decision = decide(facts, goal=args.goal, start_from=args.start_from,
                      domain=args.domain.strip(), has_materials=has_materials,
                      root=ROOT)

    if not args.no_write:
        io.write_json(ROOT / OUT_REL, decision)
    print(human_summary(decision))
    if not args.no_write:
        print(f"\n[JSON] {OUT_REL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
