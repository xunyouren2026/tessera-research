# -*- coding: utf-8 -*-
"""一次性目录整理：把辅助脚本与正文代码物理分离。

本脚本**不生成任何步骤代码**。100 个步骤的正文代码由智能体群逐个编写，
放在各自步骤文件夹内；本脚本只负责：
    1. 把原有的账本工具脚本移入 scripts/legacy/ 并修正路径引导；
    2. 清理本轮产生的临时探针文件；
    3. 写出目录约定清单 manifest.json。

执行后目录约定：

    E:/research_project/
      steps_data.py              规格数据源（不是脚本，必须留在根目录）
      research_agent/            框架正文代码
      NNN_<slug>/
          SKILL.md               步骤文档
          sNNN_<slug>.py         该步骤正文代码（智能体逐个编写，1000+ 行）
          IMPLEMENTATION.md      实现与验收记录（由真实运行结果生成）
          outputs/               产物
      scripts/                   辅助脚本（与正文代码分离）
          organize.py            本文件（目录整理，不生成代码）
          verify_001.py          001 端到端验证
          verify_all.py          全量验收
          AGENT_CONTRACT.md      智能体编写契约
          legacy/                原有账本工具脚本
      selftest_inputs/           明确标注 SYNTHETIC 的自检材料
      verification/              验收报告
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LEGACY_SCRIPTS = ("build_steps.py", "audit_steps.py", "final_verify.py",
                  "run_step.py")
TEMP_FILES = ("_probe.py", "_check001.py", "_migrate001.py",
              "_probe.json", "_check001.json", "_migrate001.json")

BOOTSTRAP = '''# --- 目录分离后的路径引导（由 scripts/organize.py 注入）---
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))
# --------------------------------------------------------
'''


def move_legacy() -> list[str]:
    """移动既有账本工具，并修正其"假定位于项目根"的路径。"""
    legacy = ROOT / "scripts" / "legacy"
    legacy.mkdir(parents=True, exist_ok=True)
    moved: list[str] = []
    for name in LEGACY_SCRIPTS:
        src = ROOT / name
        if not src.exists():
            continue
        text = src.read_text(encoding="utf-8")
        text = text.replace("ROOT = Path(__file__).resolve().parent",
                            "ROOT = _PROJECT_ROOT")
        text = text.replace("HERE = Path(__file__).resolve().parent",
                            "HERE = _PROJECT_ROOT")
        text = text.replace(
            'ROOT = Path(r"C:\\Users\\小冰\\WorkBuddy\\2026-10-12-14-59-07\\research_project")',
            "ROOT = _PROJECT_ROOT")
        text = text.replace(
            'ROOT = Path(r"C:\\Users\\小冰\\WorkBuddy\\2026-10-12-14-59-07")',
            "ROOT = _PROJECT_ROOT.parent")
        text = text.replace(
            "from researchkit.orchestration import router  # noqa: E402",
            "try:\n"
            "    from researchkit.orchestration import router  # noqa: E402\n"
            "except ImportError as _exc:\n"
            "    raise SystemExit(\n"
            "        'researchkit 引擎在当前项目不可用：' + str(_exc) + "
            "'；该脚本为历史账本工具，不属于 research_agent 实现')\n")
        if "import sys as _sys" not in text:
            marker = "from __future__ import annotations\n"
            if marker in text:
                text = text.replace(marker, marker + BOOTSTRAP, 1)
            else:
                text = BOOTSTRAP + text
        (legacy / name).write_text(text, encoding="utf-8")
        src.unlink()
        moved.append(f"scripts/legacy/{name}")
    return moved


def cleanup_temp() -> list[str]:
    removed = []
    for name in TEMP_FILES:
        path = ROOT / name
        if path.exists():
            path.unlink()
            removed.append(name)
    return removed


def main() -> int:
    (ROOT / "verification").mkdir(exist_ok=True)
    moved = move_legacy()
    removed = cleanup_temp()
    manifest = {
        "purpose": "辅助脚本与正文代码物理分离；步骤代码一律由智能体逐个编写",
        "project_root": str(ROOT),
        "main_code": {
            "framework": "research_agent/",
            "step_implementation": "NNN_<slug>/sNNN_<slug>.py",
            "step_document": "NNN_<slug>/SKILL.md + IMPLEMENTATION.md",
            "step_artifacts": "NNN_<slug>/outputs/",
            "spec_data_source": "steps_data.py（留在根目录，框架依赖）",
        },
        "scripts": {
            "project_level": "scripts/（仅整理与验证，不生成步骤代码）",
            "agent_contract": "scripts/AGENT_CONTRACT.md",
            "legacy_tools": moved,
        },
        "step_code_generation": "由智能体群逐文件编写，禁止脚本批量套模板生成",
        "cleaned_temp_files": removed,
    }
    (ROOT / "scripts" / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
