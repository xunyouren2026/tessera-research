# --- 目录分离后的路径引导（由 scripts/organize.py 注入）---
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))
# --------------------------------------------------------
# -*- coding: utf-8 -*-
"""生成 100 个步骤文件夹 + SKILL.md + research_tasks.md 进度账本。

用法：python scripts/build_steps.py   （可重复执行）
- SKILL.md 每次覆盖生成（内容全部来自模板与本文件，不要手改）
- research_tasks.md 只补缺：已有「状态」列会被保留，不会被重置成「未开始」
"""
import re
from pathlib import Path

from steps_data import (PHASES, STEPS, EXTRA_VENDORED, EXTRA_VENDORED_2,
                        EXTRA_VENDORED_3, EXTRA_VENDORED_4, EXTRA_VENDORED_5,
                        EXTRA_VENDORED_6)

ROOT = _PROJECT_ROOT

# 本机真实已安装、可直接调用的技能（与 SKILL.md 里「参考技能」区分）
LOCAL_SKILLS = ("academic-research", "scientific-agent-skills", "pdf", "sheet",
                "chart-visualization", "aiq-research-audit")

STATUS_RE = re.compile(r"^\| (\d{3}) \| .*? \| (未开始|进行中|待验证|已完成) \|",
                       re.M)


def merge_extra_vendored() -> int:
    """把 EXTRA_VENDORED 系列（GitHub 下载技能）合并进各步骤 tools。

    返回新增条目数。幂等：重复执行不会重复追加（按 name 去重）。
    """
    by_num = {s["num"]: s for s in STEPS}
    added = 0
    for table in (EXTRA_VENDORED, EXTRA_VENDORED_2, EXTRA_VENDORED_3,
                  EXTRA_VENDORED_4, EXTRA_VENDORED_5, EXTRA_VENDORED_6):
        for num, extras in table.items():
            step = by_num[num]
            have = {t[0] for t in step["tools"]}
            for name, desc in extras:
                tool_name = f"vendored: {name}（{desc}）"
                if tool_name in have:
                    continue
                step["tools"].append((tool_name, "vendored",
                                      "—"))
                have.add(tool_name)
                added += 1
    return added


SKILL_TEMPLATE = """---
name: {name}
description: {description}
---

# SKILL: {slug}

> 步骤 {num:03d}/100 · {phase}
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
{duty}

## 输入
{inputs}

## 输出
{outputs}

产物路径：`{artifact}`

## 执行
```bash
python -m research_agent spec {num:03d}            # 查看本步真实规格与产物契约
python -m research_agent run {num:03d} --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run {num:03d}             # 真实执行（缺 inputs/{num:03d}_*.json 会如实 blocked，不代填）
python tests/check_step.py {num}                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
{tools_block}

## 本机可直接调用的真实技能
{local_skills}
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
{acceptance}

## 关联
- researchkit 技能映射：{rk}
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
"""

TOOL_LINE = "- {name}（{kind}）：{ref}"


def tool_kind_label(kind: str) -> str:
    """工具类型标签。

    重要：research-plugin / extras/vendored 在本机不存在，标签必须显式写「未安装」，
    否则 Agent 会照文档去调用不存在的路径。真实可用的技能见 LOCAL_SKILLS。
    """
    return {"vendored": "参考技能·未随本机安装",
            "researchkit": "外部依赖·未安装（research-plugin/researchkit）",
            "pylib": "PyPI 小库·未安装（按需 pip）",
            "web": "官网/在线服务",
            "pip": "包管理器可装",
            "need": "需人工判断/需自建"}[kind]


def phase_short(phase_no: int) -> str:
    """去掉阶段名里的步号区间，供 description 使用。"""
    return PHASES[phase_no].split("（")[0].strip()


def skill_name(step: dict) -> str:
    return "rp-%03d-%s" % (step["num"], step["slug"].replace("_", "-"))


def skill_description(step: dict) -> str:
    """从 duty/phase/artifact 生成可被检索命中的 description（单行，含触发语）。"""
    duty = step["duty"].replace("\n", " ").strip()
    return ("科研百步流程第 %03d 步（%s）。当用户要做「%s」，或明确要求执行"
            "科研流程第 %03d 步时使用。产出：%s。"
            % (step["num"], phase_short(step["phase"]), duty,
               step["num"], step["artifact"]))


def render_tool_line(name: str, kind: str, ref: str) -> str:
    # vendored 的 ref 原本指向不存在的 extras/vendored/...，统一降为「—」
    if kind == "vendored" and (not ref or ref.startswith("extras/")):
        ref = "—"
    return TOOL_LINE.format(name=name, kind=tool_kind_label(kind),
                            ref=ref or "—")


def render_skill(step: dict) -> str:
    tools = "\n".join(render_tool_line(n, k, r) for n, k, r in step["tools"])
    return SKILL_TEMPLATE.format(
        name=skill_name(step),
        description=skill_description(step),
        slug=step["slug"], num=step["num"], phase=PHASES[step["phase"]],
        duty=step["duty"], inputs=step["inputs"], outputs=step["outputs"],
        artifact=step["artifact"], tools_block=tools,
        local_skills="、".join("`%s`" % s for s in LOCAL_SKILLS) + "。",
        acceptance=f"- {step['acceptance']}",
        rk=step["rk"] or "（无直接映射，属流程管理步）")


TASK_TEMPLATE = """# research_tasks.md — 科研进度账本

状态机：未开始 → 进行中 → 待验证 → 已完成（每完成一步提交一次 Git，输出物路径附后）

生成方式：`python scripts/build_steps.py`（步骤定义见 steps_data.py；重跑会保留已有状态）

| # | 步骤 | 状态 | 输出物 | 现成工具 |
|---|---|---|---|---|
{rows}
"""


def tool_summary(step) -> str:
    kinds = []
    for n, k, r in step["tools"]:
        tag = {"vendored": "本地技能", "researchkit": "researchkit",
               "pylib": "pylib", "web": "在线", "pip": "pip", "need": "自建"}[k]
        kinds.append(tag)
    return "+".join(dict.fromkeys(kinds))


def existing_statuses(ledger: Path) -> dict:
    """读现有账本的「状态」列，重跑生成器时保留进度，不重置。"""
    if not ledger.is_file():
        return {}
    text = ledger.read_text(encoding="utf-8")
    return {m.group(1): m.group(2) for m in STATUS_RE.finditer(text)}


def main() -> int:
    n_added = merge_extra_vendored()
    if n_added:
        print(f"合并 EXTRA_VENDORED：新增 {n_added} 条 vendored 技能挂接")
    made = 0
    for step in STEPS:
        d = ROOT / f"{step['num']:03d}_{step['slug']}"
        (d / "outputs").mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(render_skill(step), encoding="utf-8")
        made += 1

    ledger = ROOT / "research_tasks.md"
    keep = existing_statuses(ledger)
    rows = []
    current_phase = None
    for step in STEPS:
        if step["phase"] != current_phase:
            current_phase = step["phase"]
            rows.append(f"| — | **{PHASES[current_phase]}** | — | — | — |")
        key = "%03d" % step["num"]
        rows.append(f"| {key} | {step['slug']} | {keep.get(key, '未开始')} | "
                    f"{key}_{step['slug']}/{step['artifact']} | "
                    f"{tool_summary(step)} |")
    ledger.write_text(TASK_TEMPLATE.format(rows="\n".join(rows)),
                      encoding="utf-8")

    n_need = sum(1 for s in STEPS if any(k == "need" for _, k, _ in s["tools"]))
    n_rk = sum(1 for s in STEPS if any(k == "researchkit" for _, k, _ in s["tools"]))
    n_vend = sum(1 for s in STEPS if any(k == "vendored" for _, k, _ in s["tools"]))
    n_kept = sum(1 for v in keep.values() if v != "未开始")
    print(f"生成 {made} 个步骤文件夹（含 outputs/ 子目录与 SKILL.md）")
    print(f"research_tasks.md 账本已生成（保留已有状态 {n_kept} 项）")
    print(f"工具覆盖：researchkit 索引 {n_rk} 步；参考技能索引 {n_vend} 步；"
          f"含需自建项 {n_need} 步")
    print("注意：researchkit / vendored 相关路径在本机不存在，SKILL.md 已标注「未安装」。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
