# --- 目录分离后的路径引导（由 scripts/organize.py 注入）---
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))
# --------------------------------------------------------
# -*- coding: utf-8 -*-
"""审计 research_project 全部 100 个 SKILL.md 的完整度。

检查项：
1. 六大必备节齐全（职责/输入/输出/现成工具/验收标准/关联）
2. 无占位符（TODO/TBD/xxx/待填/空节）
3. outputs/ 目录存在
4. 工具节至少有 1 条记录
5. 统计：仅含"需自建"的步骤、各工具类型覆盖
"""
import re
from pathlib import Path

ROOT = _PROJECT_ROOT

REQUIRED_SECTIONS = ["## 职责", "## 输入", "## 输出", "## 现成工具", "## 验收标准", "## 关联"]
PLACEHOLDERS = ["TODO", "TBD", "FIXME", "待填", "占位", "xxx", "XXX"]

problems = []
step_re = re.compile(r"^(\d{3})_(\w+)$")
steps = sorted(d for d in ROOT.iterdir()
               if d.is_dir() and step_re.match(d.name))
print(f"步骤文件夹数: {len(steps)}")

n_need_only = []
kind_counter = {}
empty_tool_steps = []

for d in steps:
    num, slug = step_re.match(d.name).groups()
    sm = d / "SKILL.md"
    if not sm.exists():
        problems.append(f"{num} {slug}: 缺 SKILL.md")
        continue
    txt = sm.read_text(encoding="utf-8")
    # 1. 必备节
    missing = [s for s in REQUIRED_SECTIONS if s not in txt]
    if missing:
        problems.append(f"{num} {slug}: 缺节 {missing}")
    # 2. 占位符
    for ph in PLACEHOLDERS:
        if ph in txt:
            problems.append(f"{num} {slug}: 含占位符 {ph}")
    # 3. outputs 目录
    if not (d / "outputs").is_dir():
        problems.append(f"{num} {slug}: 缺 outputs/ 目录")
    # 4. 工具节条目数
    tool_section = txt.split("## 现成工具")[-1].split("## 验收标准")[0]
    tool_lines = [l for l in tool_section.splitlines() if l.strip().startswith("- ")]
    if not tool_lines:
        empty_tool_steps.append((num, slug))
        problems.append(f"{num} {slug}: 工具节为空")
    for l in tool_lines:
        m = re.search(r"（([^）]+)）：", l)
        if m:
            kind_counter[m.group(1)] = kind_counter.get(m.group(1), 0) + 1
        if "需自建" in l:
            n_need_only.append((num, slug))
    # 5. 同步骤内同名 vendored/pylib 技能重复（按去描述名归一）
    seen = {}
    for l in tool_lines:
        m = re.match(r"- (vendored:\s*[^\s（]+|researchkit\.extras\.pylibs\.[\w.]+)",
                     l.strip())
        if m:
            base = m.group(1).split("（")[0]
            if base in seen:
                problems.append(f"{num} {slug}: 工具重复 {base}")
            seen[base] = 1

print(f"\n== 问题清单 ({len(problems)}) ==")
for p in problems:
    print(" ", p)

print(f"\n== 工具类型分布（条目级） ==")
for k, v in sorted(kind_counter.items(), key=lambda kv: -kv[1]):
    print(f"  {k}: {v}")

print(f"\n== 仍含『需自建』条目的步骤 ({len(n_need_only)}) ==")
for num, slug in n_need_only:
    print(f"  {num} {slug}")
