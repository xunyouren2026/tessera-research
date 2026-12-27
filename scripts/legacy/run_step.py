# --- 目录分离后的路径引导（由 scripts/organize.py 注入）---
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))
# --------------------------------------------------------
# -*- coding: utf-8 -*-
"""步骤执行器：把 research_project 的 100 步账本与 researchkit 引擎接起来。

用法：
    python run_step.py 030              # 查看第 30 步：职责/工具/可调技能
    python run_step.py 030 --done       # 标记完成（改 research_tasks.md 状态）
    python run_step.py --status         # 总览各状态步数
"""
import re
import sys
from pathlib import Path

HERE = _PROJECT_ROOT
ENGINE = HERE.parent / "research-plugin"
sys.path.insert(0, str(ENGINE))

TASKS = HERE / "research_tasks.md"
STATUSES = ("未开始", "进行中", "待验证", "已完成")


def find_step(num: int) -> Path | None:
    for d in HERE.iterdir():
        if d.is_dir() and d.name[:3] == f"{num:03d}":
            return d
    return None


def load_skill(step_dir: Path) -> str:
    return (step_dir / "SKILL.md").read_text(encoding="utf-8")


def show(num: int) -> int:
    step_dir = find_step(num)
    if not step_dir:
        print(f"未找到步骤 {num:03d}")
        return 1
    text = load_skill(step_dir)
    print(text)
    print("=" * 60)
    m = re.search(r"researchkit 技能映射：(.+)", text)
    if m and m.group(1).strip() not in ("（无直接映射，属流程管理步）",):
        print("可直接调用的 researchkit 技能：")
        from researchkit.orchestration import router
        for sid in re.findall(r"[A-Z]\d{1,2}", m.group(1)):
            if sid in router.REGISTRY:
                print(f"  router.call('{sid}', ...)  ->  {router.REGISTRY[sid]}")
    outs = step_dir / "outputs"
    existing = [p.name for p in outs.iterdir()] if outs.exists() else []
    print(f"\n产物目录 outputs/ 当前内容: {existing or '（空）'}")
    return 0


def mark(num: int, status: str) -> int:
    if status not in STATUSES:
        print(f"非法状态: {status}（可选 {STATUSES}）")
        return 1
    if not TASKS.exists():
        print("缺少 research_tasks.md，请先运行 build_steps.py")
        return 1
    lines = TASKS.read_text(encoding="utf-8").splitlines()
    pat = re.compile(rf"^\|\s*{num:03d}\s*\|")
    hit = False
    for i, line in enumerate(lines):
        if pat.match(line):
            cells = line.split("|")
            cells[3] = f" {status} "
            lines[i] = "|".join(cells)
            hit = True
            break
    if not hit:
        print(f"账本中未找到步骤 {num:03d}")
        return 1
    TASKS.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"步骤 {num:03d} 状态已改为「{status}」。记得提交 Git 并附输出物路径。")
    return 0


def status_overview() -> int:
    if not TASKS.exists():
        print("缺少 research_tasks.md")
        return 1
    counts = dict.fromkeys(STATUSES, 0)
    for line in TASKS.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 4 and cells[1].isdigit() and cells[3] in counts:
            counts[cells[3]] += 1
    total = sum(counts.values())
    for s in STATUSES:
        print(f"  {s}: {counts[s]}/{total}")
    return 0


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] == "--status":
        return status_overview()
    if args[0] == "--done":
        return mark(int(args[1]), "已完成")
    if len(args) >= 3 and args[1] == "--set":
        return mark(int(args[0]), args[2])
    return show(int(args[0]))


if __name__ == "__main__":
    raise SystemExit(main())
