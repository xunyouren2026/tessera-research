# -*- coding: utf-8 -*-
"""从真实代码生成 MANIFEST.json（唯一真源是 api.ACTION_SPECS + steps_data）。

改了 API action 或步骤规格后重跑本脚本，避免"清单写一套、代码做另一套"。
用法：python scripts/build_manifest.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_agent.api import ACTION_SPECS, API_VERSION  # noqa: E402
from research_agent.io import utc_now_iso  # noqa: E402
from research_agent.registry import import_audit  # noqa: E402
from research_agent.spec import load_specs  # noqa: E402


def build() -> dict:
    specs = load_specs()
    audit = import_audit()
    human = sorted({int(str(n)[:3]) for n in audit.get("requires_human", [])
                    if str(n)[:3].isdigit()})
    phases: dict[str, dict] = {}
    for s in specs.values():
        key = str(s.phase)
        phases.setdefault(key, {"phase": s.phase, "name": s.phase_name,
                                "steps": []})["steps"].append(s.num)
    return {
        "schema": "research-workflow-100/skill-manifest/v1",
        "skill": {
            "name": "research-workflow-100",
            "display_name": "科研百步工作流超级技能",
            "version": API_VERSION,
            "purpose": ("让任何 AI 通过统一纯 JSON 接口驱动 100 步科研全流程"
                        "（选题→开题→综述→设计→实现→实验→分析→写作→投稿→答辩）"),
            "entrypoint": "python -m research_agent api <action> [JSON_PARAMS]",
            "python_api": "from research_agent.api import call; call(action, **params)",
            "stdout_contract": ("stdout 只有统一 JSON 信封 "
                                "{api_version,action,ok,error,data}；日志走 stderr"),
            "exit_code": "0=ok true；2=ok false",
            "total_steps": len(specs),
            "human_gate_steps": human,
            "human_gate_count": len(human),
        },
        "capabilities": [
            {"name": n, "description": s["description"], "params": s["params"]}
            for n, s in ACTION_SPECS.items()
        ],
        "phases": [phases[k] for k in sorted(phases, key=lambda x: int(x))],
        "boundaries": {
            "ai_side": ["检索（用 AI 自己的工具）", "取材判断", "抽取字段",
                        "成文润色", "下科研结论"],
            "skill_side": ["确定性执行", "校验与验收", "记账与状态",
                           "G1 快照落库与验伪", "决策建议"],
            "never": ["调用模型 API", "联网检索", "代签人工闸门",
                      "用合成产物冒充科研证据", "篡改验收断言"],
        },
        "modes": {
            "selftest": "用 SYNTHETIC 合成材料跑通工程链路；产物非科研证据",
            "real": "读 inputs/NNN_*.json 真实材料；缺输入 blocked=True，不回退 selftest",
        },
        "generated_at": utc_now_iso(),
    }


def main() -> int:
    out = ROOT / "MANIFEST.json"
    out.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(f"MANIFEST 已生成：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
