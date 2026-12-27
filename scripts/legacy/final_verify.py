# --- 目录分离后的路径引导（由 scripts/organize.py 注入）---
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))
# --------------------------------------------------------
# -*- coding: utf-8 -*-
"""100 步终极验收：结构 + 引用真实性 + 账本一致性。

检查项：
A. 100 个文件夹，各有 SKILL.md + outputs/
B. 六大节非空；无占位符
C. SKILL.md 引用的每个 extras/vendored/<name>/SKILL.md 路径真实存在
D. SKILL.md 引用的每个 researchkit.extras.pylibs.<name> 适配器真实存在
E. rk 映射里的技能编号（A1/B2/C3...）都存在于 router.REGISTRY
F. research_tasks.md 账本含 100 行步骤且编号连续
G. vendored 引用无重复（同步骤内）
"""
import re
import sys
from pathlib import Path

ROOT = _PROJECT_ROOT.parent
PROJ = ROOT / "research_project"
PLUGIN = ROOT / "research-plugin"
VENDOR = PLUGIN / "extras" / "vendored"
sys.path.insert(0, str(PLUGIN))

try:
    from researchkit.orchestration import router  # noqa: E402
except ImportError as _exc:
    raise SystemExit(
        'researchkit 引擎在当前项目不可用：' + str(_exc) + '；该脚本为历史账本工具，不属于 research_agent 实现')


REG = router.REGISTRY
errors, warns = [], []
step_re = re.compile(r"^(\d{3})_(\w+)$")
steps = sorted(d for d in PROJ.iterdir() if d.is_dir() and step_re.match(d.name))

# A/B
if len(steps) != 100:
    errors.append(f"步骤文件夹数 {len(steps)} != 100")
SECTIONS = ["## 职责", "## 输入", "## 输出", "## 现成工具", "## 验收标准", "## 关联"]
PLACEHOLDERS = ["TODO", "TBD", "FIXME", "待填", "占位"]

vendored_disk = {d.name for d in VENDOR.iterdir() if d.is_dir()}
pylibs_disk = {p.stem for p in (PLUGIN / "researchkit" / "extras" / "pylibs").glob("*.py")
               if p.stem != "__init__"}

all_vendored_refs = {}
all_pylib_refs = {}
all_rk_ids = set()

for d in steps:
    num, slug = step_re.match(d.name).groups()
    sm = d / "SKILL.md"
    if not sm.exists():
        errors.append(f"{num}: 缺 SKILL.md")
        continue
    if not (d / "outputs").is_dir():
        errors.append(f"{num}: 缺 outputs/")
    txt = sm.read_text(encoding="utf-8")
    for s in SECTIONS:
        if s not in txt:
            errors.append(f"{num} {slug}: 缺节 {s}")
            continue
        body = txt.split(s)[1].split("\n## ")[0].strip()
        if not body:
            errors.append(f"{num} {slug}: 节 {s} 为空")
    for ph in PLACEHOLDERS:
        if ph in txt:
            errors.append(f"{num} {slug}: 占位符 {ph}")
    tool_section = txt.split("## 现成工具")[-1].split("## 验收标准")[0]
    lines = [l.strip() for l in tool_section.splitlines() if l.strip().startswith("- ")]
    if not lines:
        errors.append(f"{num} {slug}: 工具节为空")
    # C. vendored 引用存在性 + G. 重复
    seen = set()
    for l in lines:
        m = re.match(r"- vendored:\s*([^\s（]+)", l)
        if m:
            name = m.group(1)
            all_vendored_refs.setdefault(name, []).append(num)
            if name not in vendored_disk:
                errors.append(f"{num} {slug}: 引用vendored技能不存在 {name}")
            base = name
            if base in seen:
                errors.append(f"{num} {slug}: vendored重复 {name}")
            seen.add(base)
        m2 = re.match(r"- researchkit\.extras\.pylibs\.([\w.]+)", l)
        if m2:
            name = m2.group(1)
            all_pylib_refs.setdefault(name, []).append(num)
            if name not in pylibs_disk:
                errors.append(f"{num} {slug}: 引用pylib适配器不存在 {name}")
    # E. rk 编号
    rk_line = [l for l in txt.splitlines() if "researchkit 技能映射" in l]
    if rk_line:
        ids = re.findall(r"[A-Z]\d{1,2}", rk_line[0])
        for sid in ids:
            all_rk_ids.add(sid)
            if sid not in REG:
                errors.append(f"{num} {slug}: rk 编号 {sid} 不在 router.REGISTRY")

# F. 账本
ledger = (PROJ / "research_tasks.md").read_text(encoding="utf-8")
rows = re.findall(r"^\| (\d{3}) \| (\w+) \|", ledger, re.M)
if len(rows) != 100:
    errors.append(f"账本步骤行 {len(rows)} != 100")
nums = [int(n) for n, _ in rows]
if nums != list(range(1, 101)):
    errors.append("账本编号不连续 1-100")

print("== 终极验收 ==")
print(f"步骤文件夹: {len(steps)}")
print(f"账本步骤行: {len(rows)}")
print(f"引用过的 vendored 技能: {len(all_vendored_refs)} 个（磁盘共 {len(vendored_disk)} 个）")
print(f"引用过的 pylib 适配器: {len(all_pylib_refs)} 个（磁盘共 {len(pylibs_disk)} 个）")
print(f"引用到的 researchkit 技能编号: {len(all_rk_ids)} 个（REGISTRY 共 {len(REG)} 个）")
unref = sorted(vendored_disk - set(all_vendored_refs))
print(f"未被引用的 vendored 技能: {len(unref)} 个 {unref if unref else ''}")
print(f"\n错误: {len(errors)}")
for e in errors:
    print("  ERR", e)
print(f"警告: {len(warns)}")
for w in warns:
    print("  WARN", w)
print("\n结论:", "全部通过" if not errors else "存在问题，需修复")
