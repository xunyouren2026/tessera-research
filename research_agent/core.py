# -*- coding: utf-8 -*-
"""执行框架：Step 基类、运行上下文、产物仓库、验收检查。

三条硬约束（针对"虚假实现"）：
1. 缺输入 -> EvidenceError -> 步骤结果 ok=False / blocked，绝不填假数据；
2. 每个步骤的 acceptance() 必须基于真实产物内容做断言，恒真检查视为不通过；
3. 程序只能把账本推进到「待验证」，「已完成」保留给人工确认。
"""
from __future__ import annotations

import random
import re
import traceback
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from . import io
from .spec import PROJECT_ROOT, StepSpec, load_specs, spec_of

DEFAULT_CONFIG: dict[str, Any] = {
    "alpha": 0.05,
    "power": 0.80,
    "seed": 20261115,
    "bootstrap_replications": 2000,
    "confidence_level": 0.95,
    "correction": "holm",
    "screening_relevant_min": 10,
    "deep_read_min": 10,
    "title_similarity_threshold": 0.88,
    "project_title": "",
    "author": "",
}

PLACEHOLDER_RE = re.compile(
    r"TODO|TBD|FIXME|PLACEHOLDER|NOT[ _-]?IMPLEMENTED|待填|占位符|示例结论",
    re.IGNORECASE,
)


class EvidenceError(RuntimeError):
    """真实输入缺失或不合格。不是程序 bug，是研究尚未提供该材料。"""


class AcceptanceError(RuntimeError):
    """验收断言构造失败。"""


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""
    evidence: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "passed": bool(self.passed),
            "detail": self.detail,
            "evidence": self.evidence,
        }


@dataclass
class StepResult:
    num: int
    slug: str
    ok: bool = True
    artifacts: list[str] = field(default_factory=list)
    checks: list[Check] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    note: str = ""
    blocked: bool = False
    error: str = ""
    started_at: str = ""
    finished_at: str = ""

    @property
    def all_checks_passed(self) -> bool:
        return bool(self.checks) and all(c.passed for c in self.checks)

    @property
    def passed(self) -> bool:
        return self.ok and not self.blocked and self.all_checks_passed

    def as_dict(self) -> dict[str, Any]:
        return {
            "step": self.num,
            "slug": self.slug,
            "passed": self.passed,
            "ok": self.ok,
            "blocked": self.blocked,
            "error": self.error,
            "note": self.note,
            "artifacts": self.artifacts,
            "metrics": self.metrics,
            "checks": [c.as_dict() for c in self.checks],
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


class ArtifactStore:
    """一步的产物仓库：所有写入都落在 ``<step_dir>/outputs/`` 内。"""

    def __init__(self, base: Path) -> None:
        self.base = Path(base)
        io.ensure_dir(self.base)
        self._written: list[Path] = []

    def resolve(self, rel: str | Path) -> Path:
        target = (self.base / Path(rel)).resolve()
        if not target.is_relative_to(self.base.resolve()):
            raise ValueError(f"产物路径越界：{rel!r} -> {target}")
        return target

    def _record(self, path: Path) -> Path:
        self._written.append(path)
        return path

    def write_text(self, rel: str, text: str) -> Path:
        target = self.resolve(rel)
        io.atomic_write_text(target, text)
        return self._record(target)

    def write_bytes(self, rel: str, payload: bytes) -> Path:
        target = self.resolve(rel)
        io.atomic_write_bytes(target, payload)
        return self._record(target)

    def write_json(self, rel: str, obj: Any, *, pretty: bool = True) -> Path:
        target = self.resolve(rel)
        io.write_json(target, obj, pretty=pretty)
        return self._record(target)

    def write_csv(self, rel: str, rows: Sequence[Mapping[str, Any]],
                  fieldnames: Sequence[str] | None = None) -> Path:
        target = self.resolve(rel)
        io.write_csv(target, rows, fieldnames)
        return self._record(target)

    def write_jsonl(self, rel: str, records: Iterable[Mapping[str, Any]]) -> Path:
        target = self.resolve(rel)
        io.write_jsonl(target, records)
        return self._record(target)

    def read_text(self, rel: str) -> str:
        path = self.resolve(rel)
        if not path.is_file():
            raise FileNotFoundError(f"产物不存在：{path}")
        return path.read_text(encoding=io.ENCODING)

    def read_json(self, rel: str) -> Any:
        return io.read_json(self.resolve(rel))

    def exists(self, rel: str) -> bool:
        return self.resolve(rel).exists()

    def written(self) -> list[Path]:
        return list(self._written)

    def manifest(self) -> list[dict[str, Any]]:
        records = []
        for path in sorted({p for p in self.written() if p.is_file()}):
            records.append(io.file_record(path, base=self.base))
        return records

    def flush_manifest(self) -> Path:
        records = self.manifest()
        return self.write_json("_manifest.json", {
            "count": len(records),
            "files": records,
            "generated_at": io.utc_now_iso(),
        })


class Upstream:
    """前序步骤产物的只读视图；路径由 spec.artifact 精确推导。"""

    def __init__(self, num: int, path: Path, spec: StepSpec) -> None:
        self.num = num
        self.path = path
        self.spec = spec

    @property
    def exists(self) -> bool:
        return self.path.exists()

    def _need(self) -> Path:
        if not self.path.exists():
            raise EvidenceError(
                f"步骤 {self.num:03d} 产物缺失：{self.path}。"
                f"请先执行该步骤（真实模式下不得用合成数据替代）。"
            )
        return self.path

    def _pick(self, name: str | None, suffix: str) -> Path:
        base = self._need()
        if name:
            target = base / name if base.is_dir() else base.parent / name
            if not target.is_file():
                raise EvidenceError(f"上游 {self.num:03d} 缺文件 {name}：{target}")
            return target
        if base.is_file():
            if suffix and not base.name.endswith(suffix):
                raise EvidenceError(
                    f"上游 {self.num:03d} 产物 {base.name} 与期望格式 {suffix} 不符"
                )
            return base
        candidates = sorted(base.glob(f"*{suffix}"))
        preferred = [p for p in candidates if p.name.startswith("_index")]
        if preferred:
            return preferred[0]
        if not candidates:
            raise EvidenceError(f"上游 {self.num:03d} 目录内无 {suffix} 文件：{base}")
        return candidates[0]

    def json(self, name: str | None = None) -> Any:
        return io.read_json(self._pick(name, ".json"))

    def csv(self, name: str | None = None) -> list[dict[str, str]]:
        return io.read_csv(self._pick(name, ".csv"))

    def jsonl(self, name: str | None = None) -> list[dict[str, Any]]:
        return io.read_jsonl(self._pick(name, ".jsonl"))

    def text(self, name: str | None = None) -> str:
        path = self._pick(name, ".md") if name is None or name.endswith(".md") \
            else self._pick(name, "")
        return path.read_text(encoding=io.ENCODING)

    def files(self, pattern: str = "*") -> list[Path]:
        base = self._need()
        if base.is_file():
            return [base]
        return sorted(p for p in base.glob(pattern) if p.is_file())


class RunContext:
    """一次步骤执行的全部环境：配置、输入、产物、日志、数据血缘。"""

    def __init__(self, spec: StepSpec, *, mode: str = "real",
                 root: Path | None = None, config: Mapping[str, Any] | None = None,
                 strict: bool = False) -> None:
        if mode not in ("real", "selftest"):
            raise ValueError(f"mode 只能是 real/selftest，收到 {mode!r}")
        self.spec = spec
        self.mode = mode
        self.strict = strict
        self.root = Path(root) if root is not None else PROJECT_ROOT
        self.outputs = ArtifactStore(spec.outputs_dir)
        self.inputs_dir = self.root / "inputs"
        self.selftest_inputs_dir = self.root / "selftest_inputs"
        self.config_path = self.root / "config.json"
        self._config: dict[str, Any] = dict(DEFAULT_CONFIG)
        if self.config_path.is_file():
            loaded = io.read_json(self.config_path)
            if not isinstance(loaded, dict):
                raise ValueError(f"config.json 必须是对象：{self.config_path}")
            self._config.update(loaded)
        if config:
            self._config.update(dict(config))
        self.data_origins: list[dict[str, Any]] = []
        self._recorded_upstreams: set[int] = set()
        self.events: list[dict[str, Any]] = []

    @property
    def is_selftest(self) -> bool:
        return self.mode == "selftest"

    def config_value(self, key: str, default: Any = None) -> Any:
        return self._config.get(key, default)

    @property
    def seed(self) -> int:
        return int(self._config["seed"])

    def rng(self, *, salt: int = 0) -> random.Random:
        return random.Random(self.seed + self.spec.num * 1009 + salt)

    def event(self, kind: str, **data: Any) -> None:
        record = {"ts": io.utc_now_iso(), "step": self.spec.num,
                  "mode": self.mode, "event": kind, **data}
        self.events.append(record)
        log_path = self.outputs.resolve("run_events.jsonl")
        with log_path.open("a", encoding=io.ENCODING) as handle:
            handle.write(io.dumps_json(record, pretty=False).rstrip("\n") + "\n")

    # ---------- 上游产物 ----------
    def upstream(self, num: int, *, optional: bool = False) -> Upstream | None:
        num = int(num)
        if num >= self.spec.num:
            raise ValueError(
                f"步骤 {self.spec.num:03d} 不能读取未来步骤 {num:03d} 的产物"
            )
        upstream_spec = spec_of(num)
        path = upstream_spec.outputs_dir / upstream_spec.artifact_rel
        view = Upstream(num, path, upstream_spec)
        if not view.exists and not optional:
            raise EvidenceError(
                f"步骤 {self.spec.num:03d} 依赖的 {num:03d} 产物不存在：{path}"
            )
        if view.exists:
            self._record_upstream(num, path)
        return view if view.exists else None

    def _record_upstream(self, num: int, path: Path) -> None:
        """把上游产物纳入数据血缘，使产物可追溯到具体字节。

        这是反硬编码的运行时约束：任何步骤的输出都必须能说明数据来自
        哪个输入文件/哪一步产物，且带 SHA-256，而不是代码里凭空写死。
        """
        if num in self._recorded_upstreams:
            return
        self._recorded_upstreams.add(num)
        files = sorted(
            (p for p in (path.rglob("*") if path.is_dir() else [path])
             if p.is_file() and not p.name.startswith(".")),
            key=lambda p: str(p),
        )
        digest = io.sha256_bytes(
            "".join(io.sha256_file(p) for p in files).encode("ascii")
        )
        self.data_origins.append({
            "name": f"upstream_{num:03d}",
            "path": str(path.relative_to(self.root)).replace("\\", "/"),
            "rows": len(files),
            "sha256": digest,
            "origin": f"UPSTREAM_STEP_{num:03d}",
        })

    def upstream_json(self, num: int, name: str | None = None) -> Any:
        view = self.upstream(num)
        assert view is not None
        return view.json(name)

    def upstream_csv(self, num: int, name: str | None = None) -> list[dict[str, str]]:
        view = self.upstream(num)
        assert view is not None
        return view.csv(name)

    def upstream_text(self, num: int, name: str | None = None) -> str:
        view = self.upstream(num)
        assert view is not None
        return view.text(name)

    # ---------- 人工/外部输入 ----------
    def require_input(self, name: str, *, kind: str = "json",
                      min_rows: int = 1) -> Any:
        """读取真实录入材料。

        real 模式: ``inputs/<name>.<kind>``
        selftest 模式: ``selftest_inputs/<name>.<kind>``，并在血缘里标记 SYNTHETIC。
        文件不存在一律抛 EvidenceError 并列出期望路径，不返回兜底假数据。
        """
        base = self.selftest_inputs_dir if self.is_selftest else self.inputs_dir
        suffix = {"json": ".json", "csv": ".csv", "jsonl": ".jsonl",
                  "md": ".md", "txt": ".txt"}.get(kind)
        if suffix is None:
            raise ValueError(f"不支持的输入类型 {kind!r}")
        path = base / f"{name}{suffix}"
        if not path.is_file():
            raise EvidenceError(
                f"步骤 {self.spec.num:03d} 缺少必需输入材料：{path}。"
                f"（{'自检' if self.is_selftest else '真实'}模式；"
                f"该材料需由研究者录入，程序不代填）"
            )
        if kind == "json":
            data = io.read_json(path)
        elif kind == "csv":
            data = io.read_csv(path)
        elif kind == "jsonl":
            data = io.read_jsonl(path)
        else:
            data = path.read_text(encoding=io.ENCODING)
        if min_rows and isinstance(data, (list, tuple)) and len(data) < min_rows:
            raise EvidenceError(
                f"输入 {path} 仅 {len(data)} 条，少于要求的 {min_rows} 条"
            )
        self.data_origins.append({
            "name": name,
            "path": str(path.relative_to(self.root)).replace("\\", "/"),
            "rows": len(data) if isinstance(data, (list, tuple)) else 1,
            "sha256": io.sha256_file(path),
            "origin": "SYNTHETIC_SELFTEST" if self.is_selftest else "RESEARCHER_INPUT",
        })
        return data

    def optional_input(self, name: str, *, kind: str = "json") -> Any | None:
        try:
            return self.require_input(name, kind=kind, min_rows=0)
        except EvidenceError:
            return None

    @staticmethod
    def require_fields(rows: Sequence[Mapping[str, Any]],
                       fields: Sequence[str], *, where: str) -> None:
        missing_all: list[str] = []
        for index, row in enumerate(rows):
            missing = [f for f in fields
                       if f not in row or row[f] is None or str(row[f]).strip() == ""]
            if missing:
                missing_all.append(f"第 {index + 1} 行缺 {missing}")
        if missing_all:
            raise EvidenceError(
                f"{where} 字段不完整（要求 {list(fields)}）："
                + "; ".join(missing_all[:5])
            )

    # ---------- 结果 ----------
    def result(self, *, artifacts: Sequence[str | Path] = (),
               metrics: Mapping[str, Any] | None = None,
               note: str = "", ok: bool = True) -> StepResult:
        names: list[str] = []
        for item in artifacts:
            path = Path(item)
            if path.is_absolute() and path.is_relative_to(self.outputs.base.resolve()):
                names.append(str(path.relative_to(self.outputs.base)).replace("\\", "/"))
            else:
                names.append(str(item).replace("\\", "/"))
        payload = dict(metrics or {})
        payload.setdefault("data_origins", self.data_origins)
        payload.setdefault("mode", self.mode)
        return StepResult(
            num=self.spec.num, slug=self.spec.slug, ok=ok,
            artifacts=names, metrics=payload, note=note,
            started_at=io.utc_now_iso(),
        )


class Step(ABC):
    """所有 100 个步骤模块的基类。"""

    SPEC_NUM: int = 0
    requires_human: bool = False
    description: str = ""

    def __init__(self, ctx: RunContext) -> None:
        self.ctx = ctx
        self.spec = ctx.spec
        if self.SPEC_NUM != self.spec.num:
            raise TypeError(
                f"{type(self).__name__}.SPEC_NUM={self.SPEC_NUM} "
                f"与运行步骤 {self.spec.num:03d} 不一致"
            )

    @property
    def store(self) -> ArtifactStore:
        return self.ctx.outputs

    @abstractmethod
    def run(self) -> StepResult:
        """执行本步真实计算/记录，写主产物，返回结果。"""
        raise NotImplementedError

    def acceptance(self, result: StepResult) -> list[Check]:
        """子类覆盖：至少 3 条基于产物内容的断言。"""
        return []

    # ---------- 通用检查 ----------
    def _generic_checks(self, result: StepResult,
                        own_count: int = 0) -> list[Check]:
        checks: list[Check] = []
        main = self.spec.artifact_rel
        main_path = self.store.resolve(main)
        checks.append(Check(
            name="main_artifact_exists",
            passed=main_path.exists(),
            detail=f"主产物 {main} {'存在' if main_path.exists() else '缺失'}",
            evidence=str(main_path.relative_to(self.ctx.root)).replace("\\", "/"),
        ))
        if main_path.is_dir():
            files = [p for p in main_path.rglob("*") if p.is_file()
                     and not p.name.startswith("_manifest")]
            checks.append(Check(
                name="artifact_dir_nonempty",
                passed=len(files) > 0,
                detail=f"目录型产物内真实文件数 {len(files)}",
            ))
        declared = [self.store.resolve(a) for a in result.artifacts]
        checks.append(Check(
            name="declared_artifacts_exist",
            passed=bool(declared) and all(p.exists() for p in declared),
            detail=f"声明产物 {len(declared)} 个，实际存在 "
                   f"{sum(1 for p in declared if p.exists())} 个",
        ))
        placeholder_hits: list[str] = []
        for path in sorted({p for p in declared if p.is_file()}):
            try:
                text = path.read_text(encoding=io.ENCODING)
            except (UnicodeDecodeError, OSError):
                continue
            match = PLACEHOLDER_RE.search(text)
            if match:
                placeholder_hits.append(f"{path.name}:{match.group(0)}")
        checks.append(Check(
            name="no_placeholder_in_artifacts",
            passed=not placeholder_hits,
            detail="产物无占位符" if not placeholder_hits
                   else "发现占位符 " + ", ".join(placeholder_hits[:5]),
        ))
        # 注意：execute() 中本方法在 result.checks 被赋值之前调用，
        # 因此必须用传入的自定义断言条数，不能读 result.checks（否则恒为 0）。
        checks.append(Check(
            name="has_acceptance_checks",
            passed=own_count >= 3,
            detail=f"本步骤自定义验收断言 {own_count} 条（要求 >= 3）",
        ))
        origins = self.ctx.data_origins
        checks.append(Check(
            name="has_data_provenance",
            passed=len(origins) > 0,
            detail=(f"数据血缘 {len(origins)} 条，来源 "
                    f"{sorted({o['origin'] for o in origins})}"
                    if origins else
                    "无任何输入/上游产物来源，疑似硬编码产出"),
            evidence="_result.json",
        ))
        return checks

    def execute(self) -> StepResult:
        started = io.utc_now_iso()
        self.ctx.event("step_start", requires_human=self.requires_human)
        try:
            result = self.run()
        except EvidenceError as exc:
            result = StepResult(num=self.spec.num, slug=self.spec.slug,
                                ok=False, blocked=True, error=str(exc),
                                note="缺少真实输入，步骤被阻塞（未生成任何假产物）",
                                started_at=started, finished_at=io.utc_now_iso())
            self.ctx.event("step_blocked", reason=str(exc))
            self._write_result(result)
            return result
        except Exception as exc:  # noqa: BLE001
            if self.ctx.strict:
                raise
            result = StepResult(
                num=self.spec.num, slug=self.spec.slug, ok=False, blocked=False,
                error=f"{type(exc).__name__}: {exc}",
                note="执行异常", started_at=started,
                finished_at=io.utc_now_iso(),
                metrics={"traceback": traceback.format_exc(limit=8)},
            )
            self.ctx.event("step_error", error=repr(exc))
            self._write_result(result)
            return result

        try:
            own = list(self.acceptance(result))
            invalid = [c for c in own if not isinstance(c, Check)]
            if invalid:
                raise AcceptanceError("acceptance() 必须返回 Check 列表")
            result.checks = own + self._generic_checks(result, len(own))
        except Exception as exc:  # noqa: BLE001
            result.checks = [Check("acceptance_evaluation", False, repr(exc))]
            result.ok = False
        result.started_at = started
        result.finished_at = io.utc_now_iso()
        result.ok = result.ok and all(c.passed for c in result.checks)

        self.store.flush_manifest()
        self._write_result(result)
        self.ctx.event("step_finish", passed=result.passed,
                       checks=len(result.checks),
                       artifacts=len(result.artifacts))
        if result.passed and not self.ctx.is_selftest:
            try:
                from .ledger import Ledger
                Ledger().set_status(self.spec.num, "待验证")
            except Exception as exc:  # noqa: BLE001
                result.metrics["ledger_warning"] = repr(exc)
                self._write_result(result)
        return result

    def _write_result(self, result: StepResult) -> None:
        payload = result.as_dict()
        payload["acceptance_criteria"] = self.spec.acceptance
        payload["requires_human"] = self.requires_human
        payload["mode"] = self.ctx.mode
        self.store.write_json("_result.json", payload)
        self._write_implementation_doc(result, payload)

    def _write_implementation_doc(self, result: StepResult,
                                  payload: dict[str, Any]) -> None:
        """在该步骤文件夹内生成 IMPLEMENTATION.md。

        内容全部取自真实执行结果（断言、产物哈希、指标、数据血缘），
        与 SKILL.md（流程文档）、sNNN_*.py（实现代码）、outputs/（产物）
        一起构成"每个步骤文件夹 = 文档 + 代码 + 产物 + 验证记录"。
        """
        spec = self.spec
        lines: list[str] = [
            f"# {spec.number} {spec.slug} · 实现与验收记录",
            "",
            "> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；"
            "不手写结论，不补写研究内容。",
            "",
            "## 1. 步骤规格（来源：steps_data.py / SKILL.md）",
            "",
            io.markdown_table(
                ["字段", "值"],
                [["步骤", f"{spec.number}/100"],
                 ["阶段", spec.phase_name],
                 ["职责", spec.duty],
                 ["输入", spec.inputs],
                 ["输出", spec.outputs],
                 ["产物路径", spec.artifact],
                 ["验收标准", spec.acceptance],
                 ["步骤文档", "SKILL.md"]],
            ),
            "## 2. 实现文件",
            "",
            f"- 代码：`{spec.import_path}`",
            f"- 是否需人工参与：`{'是' if self.requires_human else '否'}`",
            f"- 独立自测：`python {spec.import_path} --self-test`",
            "",
            "## 3. 本次执行",
            "",
            io.markdown_table(
                ["字段", "值"],
                [["模式", self.ctx.mode],
                 ["开始(UTC)", result.started_at],
                 ["结束(UTC)", result.finished_at],
                 ["通过", "是" if result.passed else "否"],
                 ["阻塞", "是" if result.blocked else "否"],
                 ["错误", result.error or "无"],
                 ["说明", result.note or "无"]],
            ),
            "## 4. 验收断言逐条结果",
            "",
        ]
        if result.checks:
            lines.append(io.markdown_table(
                ["断言", "通过", "依据", "证据文件"],
                [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
                 for c in result.checks],
            ))
        else:
            lines.append("本次执行未产生验收断言（通常为输入缺失导致阻塞）。")
            lines.append("")
        lines.extend(["## 5. 产物清单（含 SHA-256）", ""])
        manifest = self.store.manifest()
        if manifest:
            lines.append(io.markdown_table(
                ["文件", "字节", "SHA-256"],
                [[m["path"], m["size_bytes"], m["sha256"]]
                 for m in manifest],
            ))
        else:
            lines.append("本次执行未写出产物。")
            lines.append("")
        lines.extend(["## 6. 运行指标", ""])
        metric_rows = []
        for key, value in sorted(result.metrics.items()):
            if isinstance(value, (dict, list)):
                value = io.dumps_json(value, pretty=False)
            metric_rows.append([key, str(value)[:400]])
        lines.append(io.markdown_table(["指标", "值"], metric_rows)
                     if metric_rows else "无指标。")
        lines.extend([
            "",
            "## 7. 数据血缘",
            "",
        ])
        origins = self.ctx.data_origins
        if origins:
            lines.append(io.markdown_table(
                ["输入", "路径", "来源", "SHA-256"],
                [[o["name"], o["path"], o["origin"], o["sha256"]]
                 for o in origins],
            ))
        else:
            lines.append("本次执行未读取外部输入材料（数据来自上游步骤产物或纯计算）。")
            lines.append("")
        lines.extend([
            "## 8. 复现命令",
            "",
            "```bash",
            f"python -m research_agent run {int(spec.num)} --selftest",
            f"python {spec.import_path} --self-test",
            "```",
            "",
            "## 9. 口径说明",
            "",
            "- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，"
            "其产物**不是**科研结论，仅用于验证代码路径真实可执行。",
            "- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，"
            "程序不生成任何替代内容。",
            "- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。",
            "",
        ])
        io.atomic_write_text(spec.step_dir / "IMPLEMENTATION.md",
                             "\n".join(lines))


def context_for(num: int, *, mode: str = "real",
                strict: bool = False) -> RunContext:
    return RunContext(spec_of(num), mode=mode, strict=strict)
