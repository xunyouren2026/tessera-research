# -*- coding: utf-8 -*-
"""L3 判断智能（非模型部分）：主张账本 / rubric / 证据链 / 降级状态机。

职责边界（关键，不可越界）：
  * 本模块**不调用模型评审**，只执行确定性规则：证据链完整性、引文可核、
    rubric 触发的强度上限、只允许降级的状态机、人工抽样留痕；
  * 结论性判断（这个主张是否成立、强度该是多少的最后决定）留给人类作者/
    审稿/导师；程序只给出"规则允许的最高强度"与"触发原因"，并记录人工决定；
  * 强度口径与 079_claim_downgrade 完全一致：A>B>C>D>E，A 最强 E 最弱，
    只允许降级不允许升级，每次降级留痕。

数据模型（claims.jsonl，append-only 哈希链）：
  每行一个 Claim 对象；每行含 prev_hash 与 row_hash，改动历史行可被检测。
  * id            稳定标识
  * text          主张文本（原文，不改写）
  * grade         当前强度 A-E
  * evidence      证据链列表，每条 {source_url, locator, quote, verified}
  * topic         主题/关联章节
  * status        active | downgraded | human_reviewed | withdrawn
  * rubric_result 最近一次规则评估结果（允许强度上限 + 触发原因）
  * downgrade_trace 降级留痕（from/to/reason/rule_id/at）
  * human_sample  人工抽样记录列表（reviewer/decision/note/at），程序只记不判
  * prev_hash / row_hash  append-only 链

用法：
    python -m research_agent.claims --self-test
    python -m research_agent.claims --demo              # 打印一次规则评估演示
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_agent import io  # noqa: E402

# 与 079_claim_downgrade 同口径
GRADE_ORDER = ("A", "B", "C", "D", "E")
GRADE_RANK = {"A": 5, "B": 4, "C": 3, "D": 2, "E": 1}
STRONGEST = "A"
WEAKEST = "E"
LOCATOR_HINT_RE = re.compile(
    r"(?:p\.?\s*\d+|page\s*\d+|para\s*\d+|paragraph\s*\d+|table\s*\d+|line\s*\d+|§\s*\d+|第\s*\d+\s*[页段落表行])",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------
# 数据模型
# --------------------------------------------------------------------------
@dataclass
class Evidence:
    source_url: str
    locator: str
    quote: str = ""
    verified: bool = False  # quote 是否已在原文逐字核对（由 L2 materializer/人工填）

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RubricRule:
    """一条确定性规则：命中则把强度上限压到 cap，并记录 rule_id/reason。"""
    rule_id: str
    description: str
    cap: str  # A-E，命中时允许的最高强度
    predicate_name: str  # Predicate 注册名（避免存函数）

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RubricResult:
    allowed_max_grade: str
    triggered: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DowngradeTrace:
    from_grade: str
    to_grade: str
    reason: str
    rule_id: str
    at: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HumanSample:
    reviewer: str
    decision: str  # confirm | downgrade | upgrade_request | reject
    note: str
    at: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Claim:
    id: str
    text: str
    grade: str
    evidence: list[Evidence] = field(default_factory=list)
    topic: str = ""
    status: str = "active"
    rubric_result: RubricResult | None = None
    downgrade_trace: list[DowngradeTrace] = field(default_factory=list)
    human_sample: list[HumanSample] = field(default_factory=list)
    prev_hash: str = ""
    row_hash: str = ""

    def as_dict(self) -> dict[str, Any]:
        out = {
            "id": self.id, "text": self.text, "grade": self.grade,
            "evidence": [e.as_dict() for e in self.evidence],
            "topic": self.topic, "status": self.status,
            "rubric_result": self.rubric_result.as_dict() if self.rubric_result else None,
            "downgrade_trace": [t.as_dict() for t in self.downgrade_trace],
            "human_sample": [h.as_dict() for h in self.human_sample],
            "prev_hash": self.prev_hash, "row_hash": self.row_hash,
        }
        return out

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> Claim:
        return cls(
            id=str(d.get("id", "")), text=str(d.get("text", "")),
            grade=str(d.get("grade", WEAKEST)),
            evidence=[Evidence(**{k: e.get(k) for k in
                                  ("source_url", "locator", "quote", "verified")})
                      for e in (d.get("evidence") or []) if isinstance(e, dict)],
            topic=str(d.get("topic", "")), status=str(d.get("status", "active")),
            rubric_result=(RubricResult(**{
                "allowed_max_grade": dr.get("allowed_max_grade", WEAKEST),
                "triggered": dr.get("triggered") or [],
            }) if isinstance(d.get("rubric_result"), dict) else None),
            downgrade_trace=[DowngradeTrace(**{k: t.get(k) for k in
                                               ("from_grade", "to_grade", "reason", "rule_id", "at")})
                             for t in (d.get("downgrade_trace") or []) if isinstance(t, dict)],
            human_sample=[HumanSample(**{k: h.get(k) for k in
                                         ("reviewer", "decision", "note", "at")})
                          for h in (d.get("human_sample") or []) if isinstance(h, dict)],
            prev_hash=str(d.get("prev_hash", "")), row_hash=str(d.get("row_hash", "")),
        )


# --------------------------------------------------------------------------
# Rubric：确定性谓词（不调用模型）
# --------------------------------------------------------------------------
def pred_no_evidence(claim: Claim) -> bool:
    return len(claim.evidence) == 0


def pred_no_source_url(claim: Claim) -> bool:
    return any(not e.source_url.strip() for e in claim.evidence)


def pred_no_position_anchor(claim: Claim) -> bool:
    return any(not LOCATOR_HINT_RE.search(e.locator) for e in claim.evidence)


def pred_unverified_quote(claim: Claim) -> bool:
    return any(e.quote.strip() and not e.verified for e in claim.evidence)


def pred_single_source(claim: Claim) -> bool:
    return len({e.source_url for e in claim.evidence}) < 2


PREDICATES = {
    "no_evidence": pred_no_evidence,
    "no_source_url": pred_no_source_url,
    "no_position_anchor": pred_no_position_anchor,
    "unverified_quote": pred_unverified_quote,
    "single_source": pred_single_source,
}

# rubric：命中即压到 cap。规则顺序从最严到最宽；allowed_max 取所有命中里最严者。
DEFAULT_RUBRIC: tuple[RubricRule, ...] = (
    RubricRule("R0_NO_EVIDENCE", "无证据链的主张最高只能是 E", "E", "no_evidence"),
    RubricRule("R1_NO_SOURCE", "证据缺 source_url 最高 D", "D", "no_source_url"),
    RubricRule("R2_NO_ANCHOR", "证据缺位置锚点最高 D", "D", "no_position_anchor"),
    RubricRule("R3_UNVERIFIED_QUOTE", "引文未逐字核对最高 C", "C", "unverified_quote"),
    RubricRule("R4_SINGLE_SOURCE", "仅单一来源最高 B", "B", "single_source"),
)


def evaluate(claim: Claim, rubric: Sequence[RubricRule] = DEFAULT_RUBRIC) -> RubricResult:
    """纯确定性评估：返回规则允许的最高强度 + 触发原因。不做主观判断。"""
    triggered: list[dict[str, str]] = []
    caps = [STRONGEST]
    for rule in rubric:
        predicate = PREDICATES.get(rule.predicate_name)
        if predicate is None:
            raise ValueError(f"rubric 谓词未注册：{rule.predicate_name}")
        if predicate(claim):
            caps.append(rule.cap)
            triggered.append({"rule_id": rule.rule_id, "description": rule.description,
                              "cap": rule.cap})
    # 最严者 = rank 最小的 cap
    allowed = min(caps, key=lambda g: GRADE_RANK[g])
    return RubricResult(allowed_max_grade=allowed, triggered=triggered)


def rule_enforced_grade(claim: Claim, rubric: Sequence[RubricRule] = DEFAULT_RUBRIC) -> str:
    """规则强制后的强度：取当前 grade 与允许上限里更弱的一个（只降不升）。"""
    res = evaluate(claim, rubric)
    current = claim.grade if claim.grade in GRADE_RANK else WEAKEST
    return current if GRADE_RANK[current] <= GRADE_RANK[res.allowed_max_grade] \
        else res.allowed_max_grade


# --------------------------------------------------------------------------
# 降级状态机（只允许 A->B->C->D->E，禁止升级）
# --------------------------------------------------------------------------
def can_downgrade(current: str, target: str) -> bool:
    return (current in GRADE_RANK and target in GRADE_RANK
            and GRADE_RANK[target] < GRADE_RANK[current])


def apply_downgrade(claim: Claim, target: str, *, reason: str,
                    rule_id: str = "MANUAL") -> Claim:
    """原地降级并留痕；目标是升级或同级时抛错，绝不静默放行。"""
    if not can_downgrade(claim.grade, target):
        raise ValueError(
            f"拒绝非法强度变更：{claim.grade}->{target}（只允许降级到更弱等级）"
        )
    claim.downgrade_trace.append(DowngradeTrace(
        from_grade=claim.grade, to_grade=target, reason=reason,
        rule_id=rule_id, at=io.utc_now_iso(),
    ))
    claim.grade = target
    claim.status = "downgraded"
    return claim


def enforce_rubric(claim: Claim, rubric: Sequence[RubricRule] = DEFAULT_RUBRIC) -> tuple[Claim, bool]:
    """用 rubric 结果强制降级；返回 (claim, 是否发生了降级)。"""
    res = evaluate(claim, rubric)
    claim.rubric_result = res
    target = rule_enforced_grade(claim, rubric)
    if target != claim.grade:
        reasons = "; ".join(t["rule_id"] for t in res.triggered) or "rubric"
        apply_downgrade(claim, target, reason=reasons, rule_id="RUBRIC")
        return claim, True
    return claim, False


# --------------------------------------------------------------------------
# 人工抽样：程序只记录，不判定
# --------------------------------------------------------------------------
def record_human_sample(claim: Claim, *, reviewer: str, decision: str,
                        note: str = "") -> Claim:
    if decision not in ("confirm", "downgrade", "upgrade_request", "reject"):
        raise ValueError(f"非法人工抽样决定 {decision!r}")
    if not reviewer.strip():
        raise ValueError("人工抽样必须记录 reviewer")
    claim.human_sample.append(HumanSample(
        reviewer=reviewer, decision=decision, note=note, at=io.utc_now_iso(),
    ))
    if decision == "confirm":
        claim.status = "human_reviewed"
    elif decision == "reject":
        claim.status = "withdrawn"
    # upgrade_request 只记录，不自动升级（升级须人工在论文层处理并重新走证据）
    return claim


# --------------------------------------------------------------------------
# append-only 哈希链存储
# --------------------------------------------------------------------------
def _row_hash(payload: dict[str, Any], prev_hash: str) -> str:
    core = {k: v for k, v in payload.items() if k not in ("row_hash",)}
    return io.sha256_obj({"prev": prev_hash, "row": core})


def save_claims(path: Path, claims: Iterable[Claim]) -> Path:
    """整链重写：每行 row_hash 链到 prev_hash；保证顺序与完整性可复算。"""
    lines: list[str] = []
    prev = "0" * 64
    for claim in claims:
        obj = claim.as_dict()
        obj.pop("row_hash", None)
        obj["prev_hash"] = prev
        rh = _row_hash(obj, prev)
        obj["row_hash"] = rh
        lines.append(io.dumps_json(obj, pretty=False).rstrip("\n"))
        prev = rh
    return _write_lines(path, lines)


def _write_lines(path: Path, lines: list[str]) -> Path:
    payload = ("\n".join(lines) + ("\n" if lines else "")).encode(io.ENCODING)
    return io.atomic_write_bytes(path, payload)


def load_claims(path: Path, *, verify_chain: bool = True) -> list[Claim]:
    import json as _json
    if not path.is_file():
        raise FileNotFoundError(f"claims 账本不存在：{path}")
    claims: list[Claim] = []
    prev = "0" * 64
    for lineno, line in enumerate(path.read_text(encoding=io.ENCODING).splitlines(), 1):
        if not line.strip():
            continue
        obj = _json.loads(line)
        if verify_chain:
            if obj.get("prev_hash") != prev:
                raise ValueError(f"claims 链断裂：第 {lineno} 行 prev_hash 不匹配")
            core = {k: v for k, v in obj.items() if k != "row_hash"}
            if _row_hash(core, prev) != obj.get("row_hash"):
                raise ValueError(f"claims 行被篡改：第 {lineno} 行 row_hash 不匹配")
        claims.append(Claim.from_dict(obj))
        prev = obj.get("row_hash", "")
    return claims


def verify_chain(path: Path) -> dict[str, Any]:
    try:
        claims = load_claims(path, verify_chain=True)
        return {"ok": True, "rows": len(claims), "detail": "哈希链完整"}
    except (ValueError, FileNotFoundError) as exc:
        return {"ok": False, "rows": 0, "detail": str(exc)}


# --------------------------------------------------------------------------
# 自测 / 演示
# --------------------------------------------------------------------------
def _sample_claim() -> Claim:
    return Claim(
        id="C001", text="Structured allocation changed the measured response rate",
        grade="A", topic="results",
        evidence=[Evidence(
            source_url="file://materials/paper1.pdf", locator="Results p.5 para1",
            quote="the response rate was 36%", verified=True,
        )],
    )


def self_test() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    def add(name: str, cond: bool, detail: str = "") -> None:
        cases.append({"name": name, "passed": bool(cond), "detail": detail})

    # 证据齐全且单源 -> 上限 B
    c = _sample_claim()
    res = evaluate(c)
    add("single_source_cap_B", res.allowed_max_grade == "B", res.allowed_max_grade)
    add("rule_single_triggered", any(t["rule_id"] == "R4_SINGLE_SOURCE" for t in res.triggered))
    # 加第二来源 -> 上限 A
    c2 = _sample_claim()
    c2.evidence.append(Evidence("file://materials/paper2.pdf", "Results p.6 para1",
                                "response differed", True))
    add("multi_source_cap_A", evaluate(c2).allowed_max_grade == "A")
    # 无证据 -> 上限 E
    c3 = _sample_claim(); c3.evidence = []
    add("no_evidence_cap_E", evaluate(c3).allowed_max_grade == "E")
    # 无 source_url -> 上限 D
    c4 = _sample_claim(); c4.evidence[0].source_url = ""
    add("no_source_cap_D", evaluate(c4).allowed_max_grade == "D")
    # 无位置锚点 -> 上限 D
    c5 = _sample_claim(); c5.evidence[0].locator = "somewhere"
    add("no_anchor_cap_D", evaluate(c5).allowed_max_grade == "D")
    # 引文未核 -> 上限 C
    c6 = _sample_claim(); c6.evidence[0].verified = False
    add("unverified_quote_cap_C", evaluate(c6).allowed_max_grade == "C")
    # 只降不升
    add("can_downgrade", can_downgrade("A", "B") and not can_downgrade("B", "A"))
    try:
        apply_downgrade(_sample_claim(), "S", reason="bad")
        add("upgrade_blocked", False)
    except (ValueError, KeyError):
        add("upgrade_blocked", True)
    # rubric 强制降级：单源 A -> B
    c7 = _sample_claim()
    c7, changed = enforce_rubric(c7)
    add("rubric_enforced_downgrade", changed and c7.grade == "B" and len(c7.downgrade_trace) == 1,
        f"grade={c7.grade} traces={len(c7.downgrade_trace)}")
    # 已是允许强度不再降
    c8 = _sample_claim(); c8.grade = "B"
    c8, changed = enforce_rubric(c8)
    add("no_redundant_downgrade", not changed and c8.grade == "B")
    # 人工抽样只记录不升级
    c9 = _sample_claim()
    record_human_sample(c9, reviewer="导师", decision="upgrade_request", note="建议更强")
    add("human_sample_recorded", len(c9.human_sample) == 1 and c9.grade == "A")
    add("upgrade_request_no_auto_apply", c9.status != "human_reviewed")
    # 哈希链：写 -> 读 -> 篡改检测
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "claims.jsonl"
        save_claims(p, [_sample_claim(), c2])
        add("chain_ok", verify_chain(p)["ok"])
        raw = p.read_text(encoding=io.ENCODING)
        raw2 = raw.replace("Structured allocation", "Corrupted allocation", 1)
        p.write_text(raw2, encoding=io.ENCODING)
        add("tamper_detected", not verify_chain(p)["ok"])
    # 无模型导入
    banned = {"openai", "anthropic", "requests", "urllib", "socket", "httpx"}
    imported: set[str] = set()
    for node in ast_walk(Path(__file__).read_text(encoding=io.ENCODING)):
        imported.add(node)
    add("no_model_imports", not (imported & banned), str(sorted(imported & banned)))
    return cases


def ast_walk(src: str) -> list[str]:
    import ast
    mods: list[str] = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            mods.extend(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.append(node.module.split(".")[0])
    return mods


def main(argv: list[str] | None = None) -> int:
    import json as _json
    parser = argparse.ArgumentParser(prog="claims")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        cases = self_test()
        bad = [c for c in cases if not c["passed"]]
        print(_json.dumps({"total": len(cases), "passed": len(cases) - len(bad),
                           "failed": bad}, ensure_ascii=False, indent=2))
        return 0 if not bad else 2
    if args.demo:
        c = _sample_claim()
        print("评估前:", c.grade, "证据", len(c.evidence), "条来源")
        print(_json.dumps(evaluate(c).as_dict(), ensure_ascii=False, indent=2))
        c, changed = enforce_rubric(c)
        print("规则强制后:", c.grade, "是否降级:", changed)
        return 0
    print("用法: python -m research_agent.claims --self-test | --demo")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
