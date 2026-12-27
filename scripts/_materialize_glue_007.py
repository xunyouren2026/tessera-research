"""生成 007 输入：3 个子问题 + 可检验的 H0/H1 对。

设计要点（与 006 主问题严格对齐）：
  SQ1 强度-ee 曲线的形状（是否非单调、中间区间是否有极值）
  SQ2 方向性（法向剥离 vs 面内剪切之比是否随 ee 偏离 1）
  SQ3 手性序参量 g_abs 与强度的配对关联（斜率是否显著为正）

写盘前调用 007 模块自身的 build_dataset 预检；任何规则不过都不写。
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path("E:/research_project")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "007_subquestions_hypotheses"))

import s007_subquestions_hypotheses as m  # noqa: E402

Q_SRC = ROOT / "inputs" / "006_input.json"
OUT_STEP = ROOT / "007_subquestions_hypotheses" / "selftest_inputs"
OUT_ROOT = ROOT / "inputs"
REPORT = ROOT / "verification" / "glue_007_materialize.json"

# 026-038 设计闭环：每条子假设都要走完操作化、指标、条件、数据源、功效、
# 预实验、失败点、修订、方法章节与审批闸门。
DESIGN_STEPS = [26, 27, 28, 29, 30, 34, 35, 36, 37, 38]

VAR = {
    "ee": {"name": "对映体过量 ee", "role": "independent", "scale": "continuous",
           "unit": "%", "metric_id": "MET-EE-01",
           "description": "前体投料比设计值，手性 HPLC 实测校正"},
    "geometry": {"name": "加载几何", "role": "independent", "scale": "categorical",
                 "unit": "类别", "metric_id": "MET-GEO-01",
                 "description": "法向 90° 剥离 / 面内单搭接剪切"},
    "gabs": {"name": "手性序参量 g_abs", "role": "independent", "scale": "continuous",
             "unit": "无量纲", "metric_id": "MET-GABS-01",
             "description": "CD 光谱各向异性因子 g_abs = 2(εL−εR)/(εL+εR)"},
    "shear": {"name": "搭接剪切强度", "role": "dependent", "scale": "continuous",
              "unit": "kPa", "metric_id": "MET-STR-SHEAR-01",
              "description": "峰值载荷除以搭接面积，6 个平行样取均值"},
    "ratio": {"name": "剥离/剪切强度比", "role": "dependent", "scale": "continuous",
              "unit": "无量纲", "metric_id": "MET-RATIO-01",
              "description": "同一样品剥离强度与剪切强度之比"},
    "thickness": {"name": "干膜厚度", "role": "controlled", "scale": "continuous",
                  "unit": "μm", "metric_id": "MET-THK-01",
                  "description": "螺旋测微器与截面 SEM 双测，20 ± 2 μm"},
    "substrate": {"name": "基材配对", "role": "controlled", "scale": "categorical",
                  "unit": "类别", "metric_id": "MET-SUB-01",
                  "description": "玻璃—玻璃 / 钛—玻璃，同批等离子活化"},
    "humidity": {"name": "相对湿度", "role": "covariate", "scale": "continuous",
                 "unit": "%RH", "metric_id": "MET-RH-01",
                 "description": "恒温恒湿箱记录，作为协变量"},
}

SUBQUESTIONS = [
    {
        "subquestion_id": "SQ1",
        "role": "primary",
        "family": "F-STRENGTH",
        "text": ("在玻璃—玻璃与钛—玻璃单搭接接头上，面内搭接剪切强度是否随胶层对映体过量 ee"
                 "（0%–100%，9 个等距水平）呈现非单调变化，并在中间 ee 区间出现显著极值？"),
        "rationale": ("承接 GAP-01：现有工作只比较同手性与外消旋两个端点，强度-ee 曲线的"
                      "中间区间未被测量，非单调性尚无数据。"),
        "independent_variables": [VAR["ee"]],
        "dependent_variables": [VAR["shear"]],
        "controlled_variables": [VAR["thickness"], VAR["substrate"], VAR["humidity"]],
        "outcome": {
            "name": "搭接剪切强度",
            "scale": "continuous",
            "unit": "kPa",
            "metric_id": "MET-STR-SHEAR-01",
            "direction_of_improvement": "increase",
            "measurement": "万能试验机按 ASTM D1002 加载，峰值载荷除以搭接面积，每条件 6 个平行样",
            "requires_human_annotation": False,
        },
        "comparator": "同一批次下 ee=0%（外消旋）与 ee=100%（单一对映体）两个端点条件",
        "data_source": "本研究实测：9 个 ee 水平 × 2 种基材 × 6 个平行样 = 108 个接头试片",
        "collection_method": "同一操作者按随机顺序测试，夹具与加载速率固定 1.3 mm/min",
        "direction": "two_sided",
        "effect": {"kind": "mean_difference", "baseline": 12.0, "expected": 17.6,
                   "variance": 30.0, "margin": 0.0},
        "test_method": "单因素方差分析（9 水平）+ 正交多项式对比（线性项与二次项）+ Tukey HSD 事后检验",
        "design_steps": DESIGN_STEPS,
        "pilot_binding": "034 预实验：3 个 ee 水平 × 3 试片验证夹具与固化窗口",
        "method_chapter_binding": "037 方法章节 4.2「搭接剪切测试与样品制备」",
        "approval_gate": "038 设计审批闸门 G-DESIGN-01（导师签字后方可开测）",
        "planned_n": 16,
        "alpha": 0.05,
        "power": 0.8,
    },
    {
        "subquestion_id": "SQ2",
        "role": "secondary",
        "family": "F-STRENGTH",
        "text": ("同一 ee 序列下，法向 90° 剥离强度与面内搭接剪切强度之比是否随 ee 系统偏离 1，"
                 "即两个加载方向对手性的响应是否不一致？"),
        "rationale": ("承接 GAP-05：现有文献只在单一加载方向报告强度，"
                      "方向间是否同向变化缺少同批次对照。"),
        "independent_variables": [VAR["geometry"]],
        "dependent_variables": [VAR["ratio"]],
        "controlled_variables": [VAR["thickness"], VAR["substrate"]],
        "outcome": {
            "name": "剥离/剪切强度比",
            "scale": "continuous",
            "unit": "无量纲",
            "metric_id": "MET-RATIO-01",
            "direction_of_improvement": "decrease",
            "measurement": "同一样品分别按 ASTM D6862（90° 剥离）与 D1002（搭接剪切）测试后取比值",
            "requires_human_annotation": False,
        },
        "comparator": "ee=0% 时的基准比值 1.0（同批次同基材）",
        "data_source": "本研究实测：同一批试片的两套夹具测试结果配对",
        "collection_method": "剥离与剪切在同一试片上先后完成，顺序随机化以抵消疲劳效应",
        "direction": "two_sided",
        "effect": {"kind": "mean_difference", "baseline": 1.0, "expected": 0.72,
                   "variance": 0.04, "margin": 0.0},
        "test_method": "线性混合效应模型（ee 为固定效应、试片为随机效应）+ 配对 t 检验",
        "design_steps": DESIGN_STEPS,
        "pilot_binding": "034 预实验：验证剥离夹具在 20 μm 膜厚下的对中误差 < 2°",
        "method_chapter_binding": "037 方法章节 4.3「双方向加载与配对设计」",
        "approval_gate": "038 设计审批闸门 G-DESIGN-02（含夹具改造安全审查）",
        "planned_n": 12,
        "alpha": 0.05,
        "power": 0.8,
    },
    {
        "subquestion_id": "SQ3",
        "role": "secondary",
        "family": "F-CHIRALITY",
        "text": ("同一片胶层上测得的圆二色手性序参量 g_abs 与搭接剪切强度之间，"
                 "是否存在斜率显著大于 0 的正向关联？"),
        "rationale": ("承接 GAP-02：手性度量与力学量常在不同样品、不同实验上取得，"
                      "缺少同一样品的配对回归。"),
        "independent_variables": [VAR["gabs"]],
        "dependent_variables": [VAR["shear"]],
        "controlled_variables": [VAR["thickness"], VAR["substrate"]],
        "outcome": {
            "name": "搭接剪切强度",
            "scale": "continuous",
            "unit": "kPa",
            "metric_id": "MET-STR-SHEAR-01",
            "direction_of_improvement": "increase",
            "measurement": "同一片胶层先做 CD 测 g_abs，再制成接头测剪切强度，逐片配对",
            "requires_human_annotation": False,
        },
        "comparator": "g_abs 接近 0 的外消旋对照样品（同批次同膜厚）",
        "data_source": "本研究实测：逐片配对的 CD 光谱与剪切强度，每组 ≥ 12 片",
        "collection_method": "CD 测量在制接头之前完成，操作者对力学结果盲法",
        "direction": "one_sided_greater",
        "effect": {"kind": "mean_difference", "baseline": 12.0, "expected": 16.4,
                   "variance": 28.0, "margin": 0.0},
        "test_method": "Pearson 相关 + 含批次随机截距的线性混合模型（斜率单侧检验）",
        "design_steps": DESIGN_STEPS,
        "pilot_binding": "034 预实验：确认 CD 夹具重复测量 g_abs 的批内 CV < 8%",
        "method_chapter_binding": "037 方法章节 4.4「圆二色手性序参量与配对回归」",
        "approval_gate": "038 设计审批闸门 G-DESIGN-03（仪器机时与耗材预算确认）",
        "planned_n": 18,
        "alpha": 0.05,
        "power": 0.8,
    },
]


def preflight(payload: dict) -> dict:
    cfg = {
        "alpha": m.DEFAULT_ALPHA,
        "power": m.DEFAULT_POWER,
        "family_alpha": m.DEFAULT_FAMILY_ALPHA,
        "correction": "holm",
        "min_subquestions": m.MIN_SUBQUESTIONS,
        "max_subquestions": m.MAX_SUBQUESTIONS,
        "min_design_coverage": m.DEFAULT_MIN_DESIGN_COVERAGE,
        "testability_threshold": m.DEFAULT_TESTABILITY_THRESHOLD,
        "near_duplicate_threshold": m.DEFAULT_NEAR_DUPLICATE_THRESHOLD,
    }
    try:
        ds = m.build_dataset(payload, cfg, "RESEARCHER_INPUT", "")
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    samples = []
    for sq in ds.subquestions:
        need = m.required_sample_size(sq.effect, sq.alpha, sq.power,
                                      m.sidedness_of(sq.direction))
        samples.append({
            "subquestion_id": sq.subquestion_id,
            "direction": sq.direction,
            "need_per_group": round(need, 3),
            "planned_n": sq.planned_n,
            "satisfied": math.ceil(need) <= sq.planned_n,
        })
    return {
        "ok": all(h.testable for h in ds.hypotheses) and
              all(s["satisfied"] for s in samples),
        "subquestions": len(ds.subquestions),
        "hypotheses": [{"id": h.hypothesis_id, "family": h.family_id,
                        "h1": h.h1_symbolic, "h0": h.h0_symbolic,
                        "testable": h.testable,
                        "score": h.testability_score,
                        "coverage": h.design_step_coverage}
                       for h in ds.hypotheses],
        "samples": samples,
        "directionality": ds.directionality_checks,
        "families": [f.to_dict() for f in ds.families],
        "multiple_correction": ds.multiple_correction,
        "near_duplicates": ds.near_duplicates,
        "bijection": ds.bijection,
        "failures": [{"h": r.hypothesis_id, "rules": r.required_failures,
                      "score": r.score} for r in ds.reports if r.verdict != "testable"],
    }


def main() -> int:
    q = json.loads(Q_SRC.read_text(encoding="utf-8"))
    payload = {
        "project_title": q["project_title"],
        "main_question": q["question_text"],
        "gap_id": q["target_gap_id"],
        "reference_date": "2026-11-17",
        "synthetic": False,
        "subquestions": SUBQUESTIONS,
    }
    pre = preflight(payload)
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    OUT_STEP.mkdir(parents=True, exist_ok=True)
    if pre.get("ok"):
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        (OUT_ROOT / "007_input.json").write_text(text, encoding="utf-8")
        (OUT_STEP / "007_input.json").write_text(text, encoding="utf-8")
    report = {"ok": bool(pre.get("ok")), **pre}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report.get(k) for k in ("ok", "subquestions", "failures")},
                     ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
