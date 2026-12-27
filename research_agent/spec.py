# -*- coding: utf-8 -*-
"""步骤规格加载器。

唯一真实数据源是项目根目录的 ``steps_data.py``（100 条 STEPS 记录）。
本模块不复制、不硬编码任何一步的职责/验收标准/产物路径：代码、账本、
SKILL.md 三者同源，避免"文档写一套、代码做另一套"的虚假实现。

若 steps_data.py 缺失、条数不是 100、编号不连续或字段为空，直接抛错，
不做静默兜底。
"""
from __future__ import annotations

import importlib.util
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent
DATA_FILE = PROJECT_ROOT / "steps_data.py"

REQUIRED_FIELDS = (
    "num", "slug", "phase", "duty", "inputs", "outputs",
    "acceptance", "tools", "rk", "artifact",
)
EXPECTED_COUNT = 100
_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def _load_data_module() -> ModuleType:
    if not DATA_FILE.is_file():
        raise FileNotFoundError(
            f"步骤规格数据源不存在：{DATA_FILE}。"
            "本包拒绝在缺少真实规格的情况下运行（不会用内置假数据兜底）。"
        )
    loader_spec = importlib.util.spec_from_file_location(
        "_research_project_steps_data", DATA_FILE
    )
    if loader_spec is None or loader_spec.loader is None:
        raise ImportError(f"无法为 {DATA_FILE} 创建导入规格")
    module = importlib.util.module_from_spec(loader_spec)
    sys.modules[loader_spec.name] = module
    try:
        loader_spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001
        raise ImportError(f"载入 {DATA_FILE} 失败：{exc!r}") from exc
    return module


@dataclass(frozen=True)
class StepSpec:
    """一步的不可变规格。所有字段直接来自 steps_data.py。"""

    num: int
    slug: str
    phase: int
    phase_name: str
    duty: str
    inputs: str
    outputs: str
    acceptance: str
    tools: tuple[tuple[str, str, str], ...]
    rk: str
    artifact: str
    dir_name: str

    @property
    def number(self) -> str:
        return f"{self.num:03d}"

    @property
    def module_name(self) -> str:
        return f"s{self.num:03d}_{self.slug}"

    @property
    def module_file(self) -> Path:
        """本步骤实现文件的真实路径：位于该步骤自己的文件夹内。"""
        return self.step_dir / f"{self.module_name}.py"

    @property
    def import_path(self) -> str:
        """供展示用的实现文件相对路径（不再是 Python 包路径）。"""
        return str(self.module_file.relative_to(PROJECT_ROOT)).replace("\\", "/")

    @property
    def artifact_rel(self) -> str:
        """去掉前缀 ``outputs/`` 后的相对路径，可指向文件或目录。"""
        raw = self.artifact.strip()
        if raw.startswith("outputs/"):
            raw = raw[len("outputs/"):]
        return raw.rstrip("/")

    @property
    def artifact_name(self) -> str:
        return self.artifact_rel.split("/")[-1]

    @property
    def artifact_is_dir(self) -> bool:
        return self.artifact.strip().endswith("/")

    @property
    def step_dir(self) -> Path:
        return PROJECT_ROOT / self.dir_name

    @property
    def outputs_dir(self) -> Path:
        return self.step_dir / "outputs"

    @property
    def acceptance_text(self) -> str:
        return self.acceptance

    def describe(self) -> str:
        return (f"[{self.number}] {self.slug} · {self.phase_name}\n"
                f"  职责: {self.duty}\n"
                f"  产物: {self.artifact}\n"
                f"  验收: {self.acceptance}")

    def __str__(self) -> str:  # pragma: no cover - 展示用
        return f"{self.number}_{self.slug}"


_SPECS_CACHE: dict[int, StepSpec] | None = None


def load_specs(*, force: bool = False) -> dict[int, StepSpec]:
    """载入并严格校验全部 100 步规格，返回 ``{num: StepSpec}``。"""
    global _SPECS_CACHE
    if _SPECS_CACHE is not None and not force:
        return dict(_SPECS_CACHE)

    module = _load_data_module()
    raw_steps = getattr(module, "STEPS", None)
    phases = getattr(module, "PHASES", None)
    if not isinstance(raw_steps, (list, tuple)):
        raise TypeError("steps_data.STEPS 必须是 list/tuple")
    if not isinstance(phases, dict):
        raise TypeError("steps_data.PHASES 必须是 dict")

    problems: list[str] = []
    if len(raw_steps) != EXPECTED_COUNT:
        problems.append(f"STEPS 条数 {len(raw_steps)} != {EXPECTED_COUNT}")

    specs: dict[int, StepSpec] = {}
    for index, record in enumerate(raw_steps):
        if not isinstance(record, dict):
            problems.append(f"第 {index} 条不是 dict")
            continue
        missing = [k for k in REQUIRED_FIELDS if k not in record]
        if missing:
            problems.append(f"num={record.get('num', '?')} 缺字段 {missing}")
            continue
        for key in ("duty", "inputs", "outputs", "acceptance", "artifact"):
            if not str(record[key]).strip():
                problems.append(f"num={record.get('num', '?')} 字段 {key} 为空")
        num = record["num"]
        slug = str(record["slug"])
        if not isinstance(num, int) or not 1 <= num <= EXPECTED_COUNT:
            problems.append(f"非法步骤号 {num!r}")
            continue
        if not _SLUG_RE.match(slug):
            problems.append(f"num={num:03d} 非法 slug {slug!r}")
        if num in specs:
            problems.append(f"步骤号重复 {num:03d}")
            continue
        phase = int(record["phase"])
        tools = tuple(tuple(str(x) for x in t) for t in record["tools"])
        specs[num] = StepSpec(
            num=num,
            slug=slug,
            phase=phase,
            phase_name=str(phases.get(phase, f"阶段 {phase}")),
            duty=str(record["duty"]),
            inputs=str(record["inputs"]),
            outputs=str(record["outputs"]),
            acceptance=str(record["acceptance"]),
            tools=tools,  # type: ignore[arg-type]
            rk=str(record["rk"] or ""),
            artifact=str(record["artifact"]),
            dir_name=f"{num:03d}_{slug}",
        )

    nums = sorted(specs)
    if nums != list(range(1, EXPECTED_COUNT + 1)):
        problems.append("步骤编号不连续（应为 1..100）")
    for spec in specs.values():
        if not (PROJECT_ROOT / spec.dir_name).is_dir():
            problems.append(f"{spec.number}: 缺步骤目录 {spec.dir_name}")
        skill = PROJECT_ROOT / spec.dir_name / "SKILL.md"
        if not skill.is_file():
            problems.append(f"{spec.number}: 缺 {spec.dir_name}/SKILL.md")
        else:
            text = skill.read_text(encoding="utf-8")
            if f"# SKILL: {spec.slug}" not in text:
                problems.append(f"{spec.number}: SKILL.md 的 slug 与规格不一致")

    if problems:
        raise ValueError("步骤规格校验失败：\n  - " + "\n  - ".join(problems))

    _SPECS_CACHE = dict(specs)
    return dict(specs)


def spec_of(num: int) -> StepSpec:
    specs = load_specs()
    try:
        return specs[int(num)]
    except KeyError as exc:
        raise KeyError(f"不存在步骤 {int(num):03d}（有效范围 1..100）") from exc


def specs_in_range(start: int, end: int) -> list[StepSpec]:
    specs = load_specs()
    if not 1 <= start <= end <= EXPECTED_COUNT:
        raise ValueError(f"非法区间 {start}..{end}")
    return [specs[n] for n in range(start, end + 1)]
