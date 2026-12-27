# -*- coding: utf-8 -*-
"""research_tasks.md 进度账本的真实读写。

状态机（与 build_steps.py / SKILL.md 一致）：
    未开始 -> 进行中 -> 待验证 -> 已完成

代码只能把步骤推进到「待验证」；「已完成」必须人工确认后写入，
因为验收标准里包含"导师确认""答辩记录""投稿回执"等人类事实，
程序无权代替人宣布完成。这是防止虚假结项的关键约束。
"""
from __future__ import annotations

import re
from pathlib import Path

from .io import atomic_write_text
from .spec import PROJECT_ROOT

LEDGER_PATH = PROJECT_ROOT / "research_tasks.md"
STATUSES = ("未开始", "进行中", "待验证", "已完成")
AUTO_STATUSES = ("未开始", "进行中", "待验证")
_ROW_RE = re.compile(r"^\|\s*(\d{3})\s*\|")


class LedgerError(RuntimeError):
    pass


class Ledger:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else LEDGER_PATH
        if not self.path.is_file():
            raise LedgerError(f"进度账本不存在：{self.path}")
        self._lines = self.path.read_text(encoding="utf-8").splitlines()
        self._index = self._build_index()
        if len(self._index) != 100:
            raise LedgerError(
                f"账本步骤行 {len(self._index)} != 100，拒绝在残缺账本上登记进度"
            )

    def _build_index(self) -> dict[int, int]:
        index: dict[int, int] = {}
        for lineno, line in enumerate(self._lines):
            match = _ROW_RE.match(line)
            if not match:
                continue
            num = int(match.group(1))
            if num in index:
                raise LedgerError(f"账本中步骤 {num:03d} 重复出现")
            index[num] = lineno
        return index

    @staticmethod
    def _cells(line: str) -> list[str]:
        return line.split("|")

    def get(self, num: int) -> dict[str, str]:
        num = int(num)
        if num not in self._index:
            raise LedgerError(f"账本中无步骤 {num:03d}")
        cells = self._cells(self._lines[self._index[num]])
        if len(cells) < 5:
            raise LedgerError(f"步骤 {num:03d} 账本行格式异常：{cells!r}")
        return {
            "num": cells[1].strip(),
            "slug": cells[2].strip(),
            "status": cells[3].strip(),
            "artifact": cells[4].strip(),
            "tools": cells[5].strip() if len(cells) > 5 else "",
        }

    def set_status(self, num: int, status: str, *,
                   allow_human_only: bool = False) -> dict[str, str]:
        if status not in STATUSES:
            raise LedgerError(f"非法状态 {status!r}，可选 {STATUSES}")
        if status == "已完成" and not allow_human_only:
            raise LedgerError(
                "「已完成」含人工确认事实，只能由人工调用 "
                "set_status(..., allow_human_only=True) 或 CLI --confirm 写入"
            )
        num = int(num)
        row = self.get(num)
        line = self._lines[self._index[num]]
        cells = self._cells(line)
        cells[3] = f" {status} "
        self._lines[self._index[num]] = "|".join(cells)
        atomic_write_text(self.path, "\n".join(self._lines) + "\n")
        row["status"] = status
        return row

    def summary(self) -> dict[str, int]:
        counts = dict.fromkeys(STATUSES, 0)
        for num in self._index:
            counts[self.get(num)["status"]] += 1
        return counts

    def rows(self) -> list[dict[str, str]]:
        return [self.get(num) for num in sorted(self._index)]

    def assert_consistent_with_specs(self) -> list[str]:
        from .spec import load_specs
        specs = load_specs()
        errors: list[str] = []
        for num, spec in specs.items():
            row = self.get(num)
            if row["slug"] != spec.slug:
                errors.append(
                    f"{num:03d}: 账本 slug={row['slug']} 与规格 {spec.slug} 不一致"
                )
            expected = f"{spec.dir_name}/{spec.artifact}"
            if expected not in row["artifact"]:
                errors.append(
                    f"{num:03d}: 账本产物列 {row['artifact']!r} 未包含规格路径 {expected!r}"
                )
        return errors


def default_ledger() -> Ledger:
    return Ledger()
