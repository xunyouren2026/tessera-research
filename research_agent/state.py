# -*- coding: utf-8 -*-
"""L4 记忆智能：持久化状态 / append-only run log / resume / diff / negative constraints。

职责边界：
  * state.json 是"项目当前事实"的可复算快照（步骤状态、产物哈希、验收结论、模式、
    失败原因、时间），全部来自磁盘，不凭记忆、不调用模型；
  * run log 是 append-only 事件流（时间/步骤/模式/产物哈希/失败原因），只增不改；
  * resume 判定：对比当前事实与上次 state，列出"产物变了/验收退化了/账本回退了"
    的步骤，提示从这些步重跑，而不是盲目全跑；
  * negative constraints：把 035 失败点库 / 062 失败案例库的历史失败类别转成
    "避免重蹈"的约束清单，每条都带 evidence_ref，可回溯到原始失败记录。

用法：
    python -m research_agent.state --build               # 从磁盘构建 state.json
    python -m research_agent.state --diff <old.json>     # 对比两份 state
    python -m research_agent.state --resume              # 输出需要重跑的步骤
    python -m research_agent.state --constraints         # 输出 negative constraints
    python -m research_agent.state --self-test
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_agent import io  # noqa: E402
from research_agent.ledger import Ledger  # noqa: E402
from research_agent.spec import load_specs  # noqa: E402

STATE_REL = "verification/state.json"
RUN_LOG_REL = "verification/run_log.jsonl"
CONSTRAINTS_REL = "verification/negative_constraints.json"


@dataclass
class StepSnapshot:
    step: int
    slug: str
    ledger_status: str
    artifact_rel: str
    artifact_exists: bool
    artifact_sha256: str
    verification_ok: bool
    result_mode: str
    requires_human: bool = False
    failure_reason: str = ""
    updated_at: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StateDoc:
    schema: str = "research-workflow-100/state/v1"
    generated_at: str = ""
    project_root: str = ""
    steps: dict[str, StepSnapshot] = field(default_factory=dict)
    negative_constraints: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "generated_at": self.generated_at,
            "project_root": self.project_root,
            "steps": {k: v.as_dict() for k, v in self.steps.items()},
            "negative_constraints": self.negative_constraints,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> StateDoc:
        steps: dict[str, StepSnapshot] = {}
        for key, val in (d.get("steps") or {}).items():
            if isinstance(val, dict):
                steps[str(key)] = StepSnapshot(**{k: val.get(k) for k in StepSnapshot.__dataclass_fields__})
        return cls(
            schema=str(d.get("schema", "research-workflow-100/state/v1")),
            generated_at=str(d.get("generated_at", "")),
            project_root=str(d.get("project_root", "")),
            steps=steps,
            negative_constraints=list(d.get("negative_constraints") or []),
        )


# --------------------------------------------------------------------------
# 从磁盘构建真实快照
# --------------------------------------------------------------------------
def _artifact_sha256(path: Path) -> str:
    if not path.exists():
        return ""
    if path.is_file():
        return io.sha256_file(path)
    # 目录：对内部文件(相对路径+内容哈希)的稳定摘要
    items = []
    for f in sorted(p for p in path.rglob("*") if p.is_file()):
        rel = f.relative_to(path).as_posix()
        items.append({"path": rel, "sha256": io.sha256_file(f)})
    return io.sha256_obj(items)


def _result_payload(step_dir: Path) -> dict[str, Any]:
    p = step_dir / "outputs" / "_result.json"
    if not p.is_file():
        return {}
    try:
        d = json.loads(p.read_text(encoding=io.ENCODING))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _requires_human(module_file: Path) -> bool:
    import ast
    if not module_file.is_file():
        return False
    try:
        tree = ast.parse(module_file.read_text(encoding=io.ENCODING))
    except (OSError, SyntaxError):
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for stmt in node.body:
                if isinstance(stmt, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "requires_human" for t in stmt.targets
                ):
                    if isinstance(stmt.value, ast.Constant) and stmt.value.value is True:
                        return True
    return False


def build_state(root: Path = ROOT, *, include_negative: bool = True) -> StateDoc:
    ledger = Ledger(root / "research_tasks.md")
    specs = load_specs()
    doc = StateDoc(generated_at=io.utc_now_iso(), project_root=str(root))
    for num, spec in specs.items():
        row = ledger.get(num)
        art = spec.outputs_dir / spec.artifact_rel
        res = _result_payload(spec.step_dir)
        ver_path = root / "verification" / f"agent_{num:03d}.json"
        ver_ok = False
        failure = ""
        if ver_path.is_file():
            try:
                v = json.loads(ver_path.read_text(encoding=io.ENCODING))
                ver_ok = bool(v.get("ok")) and not (v.get("failed_checks") or [])
                if not ver_ok:
                    failure = "; ".join(str(x) for x in (v.get("failed_checks") or []))
            except (OSError, ValueError):
                failure = "verification_unreadable"
        if not res.get("passed", False) and res.get("blocked"):
            failure = failure or str(res.get("error", ""))[:200]
        doc.steps[f"{num:03d}"] = StepSnapshot(
            step=num, slug=spec.slug, ledger_status=row["status"],
            artifact_rel=spec.artifact_rel, artifact_exists=art.exists(),
            artifact_sha256=_artifact_sha256(art), verification_ok=ver_ok,
            result_mode=str(res.get("mode", "") or ""),
            requires_human=_requires_human(spec.module_file),
            failure_reason=failure, updated_at=io.utc_now_iso(),
        )
    if include_negative:
        doc.negative_constraints = build_negative_constraints(root)
    return doc


def save_state(doc: StateDoc, path: Path | None = None) -> Path:
    path = Path(path) if path is not None else ROOT / STATE_REL
    return io.write_json(path, doc.as_dict())


def load_state(path: Path | None = None) -> StateDoc:
    path = Path(path) if path is not None else ROOT / STATE_REL
    return StateDoc.from_dict(io.read_json(path))


# --------------------------------------------------------------------------
# append-only run log
# --------------------------------------------------------------------------
def append_run_log(event: Mapping[str, Any], path: Path | None = None) -> Path:
    path = Path(path) if path is not None else ROOT / RUN_LOG_REL
    io.ensure_dir(path.parent)
    record = dict(event)
    record.setdefault("at", io.utc_now_iso())
    line = io.dumps_json(record, pretty=False).rstrip("\n") + "\n"
    with path.open("a", encoding=io.ENCODING) as handle:
        handle.write(line)
    return path


def read_run_log(path: Path | None = None) -> list[dict[str, Any]]:
    path = Path(path) if path is not None else ROOT / RUN_LOG_REL
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding=io.ENCODING).splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def log_run(step: int, slug: str, *, mode: str, artifact_sha256: str,
            passed: bool, failure_reason: str = "") -> Path:
    return append_run_log({
        "step": step, "slug": slug, "mode": mode,
        "artifact_sha256": artifact_sha256, "passed": bool(passed),
        "failure_reason": failure_reason,
    })


# --------------------------------------------------------------------------
# diff / resume
# --------------------------------------------------------------------------
def diff_states(old: StateDoc, new: StateDoc) -> dict[str, Any]:
    """对比两份 state，列出状态/哈希/验收/模式变化。纯结构化，不下结论。"""
    changes: list[dict[str, Any]] = []
    all_keys = sorted(set(old.steps) | set(new.steps))
    for key in all_keys:
        a = old.steps.get(key)
        b = new.steps.get(key)
        if a is None:
            changes.append({"step": key, "change": "added", "to": b.as_dict() if b else {}})
            continue
        if b is None:
            changes.append({"step": key, "change": "removed", "from": a.as_dict()})
            continue
        diffs = []
        for field in ("ledger_status", "artifact_sha256", "verification_ok",
                      "artifact_exists", "result_mode", "failure_reason"):
            av, bv = getattr(a, field), getattr(b, field)
            if av != bv:
                diffs.append({"field": field, "from": av, "to": bv})
        if diffs:
            changes.append({"step": key, "change": "modified", "diffs": diffs})
    return {
        "schema": "research-workflow-100/state-diff/v1",
        "old_generated_at": old.generated_at,
        "new_generated_at": new.generated_at,
        "changed_count": len(changes),
        "changes": changes,
    }


def resume_candidates(previous: StateDoc, current: StateDoc) -> dict[str, Any]:
    """从 diff 推导需要重跑的步骤（证据变了/验收退化/账本回退）。"""
    diff = diff_states(previous, current)
    rerun: list[int] = []
    reasons: dict[int, list[str]] = {}
    for ch in diff["changes"]:
        if ch["change"] != "modified":
            continue
        step = int(ch["step"])
        for d in ch["diffs"]:
            f = d["field"]
            if f == "artifact_sha256" and d["to"] and d["from"] and d["from"] != d["to"]:
                reasons.setdefault(step, []).append("artifact_hash_changed")
            elif f == "verification_ok" and d["to"] is False and d["from"] is True:
                reasons.setdefault(step, []).append("verification_regressed")
            elif f == "artifact_exists" and d["to"] is False:
                reasons.setdefault(step, []).append("artifact_disappeared")
        if step in reasons:
            rerun.append(step)
    return {
        "schema": "research-workflow-100/resume/v1",
        "rerun_steps": sorted(set(rerun)),
        "reasons": {str(k): sorted(set(v)) for k, v in reasons.items()},
        "note": "仅依据产物哈希/验收/存在性变化推导；不替人决定是否重跑",
    }


# --------------------------------------------------------------------------
# negative constraints：从 035/062 失败库抽取
# --------------------------------------------------------------------------
def _read_jsonl_safe(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding=io.ENCODING).splitlines():
        if line.strip():
            try:
                v = json.loads(line)
                if isinstance(v, dict):
                    out.append(v)
            except ValueError:
                continue
    return out


def build_negative_constraints(root: Path = ROOT) -> list[dict[str, Any]]:
    """从失败库抽取历史失败类别 -> 约束。每条带 evidence_ref 可回溯。"""
    constraints: list[dict[str, Any]] = []
    seen: set[str] = set()
    sources = [
        (35, "failure_point_log", "035_failures.jsonl", "cause_category", "description"),
        (62, "failure_case_library", "062_failure_cases.jsonl", "failure_category", "input"),
    ]
    for num, slug, fname, cat_field, detail_field in sources:
        records = _read_jsonl_safe(root / f"{num:03d}_{slug}" / "outputs" / fname)
        counter: dict[str, int] = {}
        exemplar: dict[str, str] = {}
        for rec in records:
            cat = str(rec.get(cat_field, "")).strip()
            if not cat:
                continue
            counter[cat] = counter.get(cat, 0) + 1
            if cat not in exemplar:
                exemplar[cat] = str(rec.get("id") or rec.get("case_id") or "")
        for cat, count in sorted(counter.items()):
            key = f"{num:03d}:{cat}"
            if key in seen:
                continue
            seen.add(key)
            constraints.append({
                "constraint_id": f"NC-{num:03d}-{cat}",
                "source_step": num,
                "avoid": cat,
                "rule": f"避免重现历史失败类别「{cat}」",
                "observed_count": count,
                "exemplar_id": exemplar.get(cat, ""),
                "evidence_ref": f"{num:03d}_{slug}/outputs/{fname}",
                "origin": f"FAILURE_LIBRARY_{num:03d}",
            })
    # 额外：检测原子写残留 .tmp（如 062 曾出现的半成品临时文件）
    tmp_leftovers = []
    for step_dir in sorted(root.glob("[0-9][0-9][0-9]_*")):
        outs = step_dir / "outputs"
        if outs.is_dir():
            for f in outs.glob(".*.tmp"):
                tmp_leftovers.append(str(f.relative_to(root)).replace("\\", "/"))
    if tmp_leftovers:
        constraints.append({
            "constraint_id": "NC-GLOBAL-TMP-LEFTOVER",
            "source_step": 0,
            "avoid": "atomic_write_tmp_leftover",
            "rule": "原子写临时文件不应残留；发现即视为一次中断写入的证据",
            "observed_count": len(tmp_leftovers),
            "exemplar_id": "",
            "evidence_ref": "; ".join(tmp_leftovers[:10]),
            "origin": "GLOBAL_SCAN",
        })
    return constraints


# --------------------------------------------------------------------------
# 自测
# --------------------------------------------------------------------------
def _mini_state(step: int, *, status: str, sha: str, ok: bool, mode: str = "selftest") -> StateDoc:
    s = StateDoc(generated_at="2026-01-01T00:00:00+00:00", project_root="/tmp")
    s.steps[f"{step:03d}"] = StepSnapshot(
        step=step, slug=f"s{step:03d}", ledger_status=status, artifact_rel=f"o/{step}.json",
        artifact_exists=True, artifact_sha256=sha, verification_ok=ok, result_mode=mode,
    )
    return s


def self_test() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    def add(name: str, cond: bool, detail: str = "") -> None:
        cases.append({"name": name, "passed": bool(cond), "detail": detail})

    # diff：状态变化
    a = _mini_state(1, status="未开始", sha="aaa", ok=False)
    b = _mini_state(1, status="待验证", sha="bbb", ok=True)
    d = diff_states(a, b)
    add("diff_detects_changes", d["changed_count"] == 1 and len(d["changes"][0]["diffs"]) >= 2,
        str(d["changes"][:1]))
    # diff：无变化
    add("diff_no_change", diff_states(a, a)["changed_count"] == 0)
    # resume：artifact 变化 -> 需重跑
    r = resume_candidates(a, b)
    add("resume_artifact_changed", 1 in r["rerun_steps"]
        and "artifact_hash_changed" in r.get("reasons", {}).get("1", []), str(r))
    # resume：验收退化 -> 需重跑
    c = _mini_state(1, status="待验证", sha="bbb", ok=False)
    r = resume_candidates(b, c)
    add("resume_verification_regressed", 1 in r["rerun_steps"]
        and "verification_regressed" in r.get("reasons", {}).get("1", []), str(r))
    # resume：无变化 -> 无需重跑
    add("resume_no_change", resume_candidates(a, a)["rerun_steps"] == [])
    # 哈希可复算
    h = _artifact_sha256
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "f.json"
        io.write_json(p, {"x": 1})
        h1 = h(p)
        io.write_json(p, {"x": 2})
        h2 = h(p)
        add("hash_changes_with_content", h1 != h2 and len(h1) == 64)
        # state 写读一致
        sp = Path(td) / "state.json"
        save_state(b, sp)
        loaded = load_state(sp)
        add("state_roundtrip", loaded.steps["001"].artifact_sha256 == "bbb")
        # run log append-only
        lp = Path(td) / "run.jsonl"
        append_run_log({"step": 1, "mode": "selftest", "passed": True}, lp)
        append_run_log({"step": 2, "mode": "real", "passed": False, "failure_reason": "缺输入"}, lp)
        logs = read_run_log(lp)
        add("run_log_append_only", len(logs) == 2 and logs[1]["step"] == 2)
        # 链：日志只读追加，前条不变
        add("run_log_prefix_stable", logs[0]["step"] == 1)
    # negative constraints 来自真实失败库
    nc = build_negative_constraints(ROOT)
    add("negative_constraints_nonempty", len(nc) > 0, str(len(nc)))
    add("negative_constraints_have_evidence",
        all("evidence_ref" in c and c["evidence_ref"] for c in nc))
    add("negative_constraints_have_avoid", all("avoid" in c and c["avoid"] for c in nc))
    # 无模型导入
    banned = {"openai", "anthropic", "requests", "urllib", "socket", "httpx"}
    imported: set[str] = set()
    import ast
    for node in ast.walk(ast.parse(Path(__file__).read_text(encoding=io.ENCODING))):
        if isinstance(node, ast.Import):
            imported.update(x.name.split(".")[0] for x in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    add("no_model_imports", not (imported & banned), str(sorted(imported & banned)))
    return cases


def main(argv: list[str] | None = None) -> int:
    import json as _json
    parser = argparse.ArgumentParser(prog="state")
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--diff", metavar="OLD_JSON")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--constraints", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)

    if args.self_test:
        cases = self_test()
        bad = [c for c in cases if not c["passed"]]
        print(_json.dumps({"total": len(cases), "passed": len(cases) - len(bad),
                           "failed": bad}, ensure_ascii=False, indent=2))
        return 0 if not bad else 2
    if args.build:
        doc = build_state(ROOT)
        p = save_state(doc)
        nc_path = io.write_json(ROOT / CONSTRAINTS_REL, doc.negative_constraints)
        print(f"state -> {p}")
        print(f"negative constraints ({len(doc.negative_constraints)}) -> {nc_path}")
        return 0
    if args.diff:
        old = load_state(Path(args.diff))
        new = load_state()
        print(_json.dumps(diff_states(old, new), ensure_ascii=False, indent=2))
        return 0
    if args.resume:
        # 无上次 state 时，以当前 state 为基线，输出"验收不过/产物缺失"的步
        doc = load_state()
        rerun = [int(k) for k, v in doc.steps.items()
                 if not v.verification_ok or not v.artifact_exists]
        print(_json.dumps({"rerun_steps": sorted(rerun),
                           "note": "基于当前 state 的异常步；有历史 state 请用 --diff"},
                          ensure_ascii=False, indent=2))
        return 0
    if args.constraints:
        nc = build_negative_constraints(ROOT)
        print(_json.dumps(nc, ensure_ascii=False, indent=2))
        return 0
    print("用法: python -m research_agent.state --build|--diff OLD|--resume|--constraints|--self-test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
