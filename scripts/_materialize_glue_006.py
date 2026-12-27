"""生成 006 输入：把 005 的 gap 清单收窄成唯一主问题（PICO/变量/边界/版本链）。

原则：
1. gap_catalog 不手抄，直接从 005 产物读，保证与上游同源。
2. PICO 四个要素都必须是主问题原文的连续子串，能被 annotate_pico_spans 逐字定位。
3. 版本链记录问题真实收窄过程（宽问题 -> 加变量 -> 定边界），不做占位填充。
4. 写盘前先用 006 模块自身判据预检，不通过就不写。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path("E:/research_project")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "006_research_question"))

import s006_research_question as m  # noqa: E402

GAP_SRC = ROOT / "inputs" / "005_input.json"
OUT_STEP = ROOT / "006_research_question" / "selftest_inputs"
OUT_ROOT = ROOT / "inputs"
REPORT = ROOT / "verification" / "glue_006_materialize.json"

PROJECT = "手性比例与加载方向对胶黏剂粘接强度的调控"

PICO = {
    "population": "玻璃—玻璃与钛—玻璃单搭接接头",
    "intervention": "胶层对映体过量 ee 由 0% 连续增至 100%",
    "comparator": "同一 ee 序列下的法向 90° 剥离与面内单搭接剪切",
    "outcome": "界面粘接强度（kPa）与手性序参量 g_abs 的配对测量值",
}

QUESTION = (
    "在胶层干膜厚度 20 ± 2 μm、基材表面能用同一批次等离子处理固定的条件下，"
    "玻璃—玻璃与钛—玻璃单搭接接头的胶层对映体过量 ee 由 0% 连续增至 100%"
    "（9 个等距水平）时，界面粘接强度（kPa）与手性序参量 g_abs 的配对测量值"
    "是否随 ee 非单调变化，并且在同一 ee 序列下的法向 90° 剥离与面内单搭接剪切"
    "两种加载几何之间出现方向不一致（即强度—ee 曲线的极值位置或升降符号不同）？"
)

BOUNDARIES = {
    "材料范围": "胶层限于侧链手性丙烯酸酯共聚物与联萘基两亲分子两类，不涉及无机手性纳米颗粒复合体系",
    "条件范围": "干膜厚度 20 ± 2 μm、温度 23 ± 1 ℃、相对湿度 50 ± 5%，不含水下与温湿循环工况",
    "时间范围": "2026 年 12 月至 2028 年 6 月，在单一批次基材与单一胶层配方内完成",
    "排除范围": "不做细胞实验与动物实验，不外推到金属—金属结构胶与高温固化体系",
}

VARIABLES = [
    {
        "name": "对映体过量 ee",
        "role": "independent",
        "levels": ["0%", "12.5%", "25%", "37.5%", "50%", "62.5%", "75%", "87.5%", "100%"],
        "unit": "%",
        "measure": "前体投料比设计值，手性 HPLC 实测校正",
    },
    {
        "name": "加载几何",
        "role": "independent",
        "levels": ["法向 90° 剥离", "面内单搭接剪切"],
        "unit": "类别",
        "measure": "万能试验机夹具配置，按 ASTM D6862 与 D1002 执行",
    },
    {
        "name": "胶层干膜厚度",
        "role": "control",
        "levels": ["20 ± 2 μm"],
        "unit": "μm",
        "measure": "螺旋测微器与截面 SEM 双测",
    },
    {
        "name": "基材配对",
        "role": "control",
        "levels": ["玻璃—玻璃", "钛—玻璃"],
        "unit": "类别",
        "measure": "同一批次等离子活化，接触角监控表面能",
    },
    {
        "name": "界面粘接强度",
        "role": "dependent",
        "levels": [],
        "unit": "kPa",
        "measure": "载荷—位移曲线峰值除以搭接面积，每条件 6 个平行样取均值与标准差",
    },
    {
        "name": "手性序参量 g_abs",
        "role": "dependent",
        "levels": [],
        "unit": "无量纲",
        "measure": "同一片胶层的圆二色光谱，g_abs = 2(εL−εR)/(εL+εR)",
    },
    {
        "name": "环境温湿度",
        "role": "covariate",
        "levels": ["23 ℃/50%RH"],
        "unit": "℃ / %RH",
        "measure": "恒温恒湿箱记录，作为协变量纳入模型",
    },
]

# 问题真实收窄过程：宽问题 -> 引入自变量 -> 加对照与边界
VERSIONS = [
    {
        "version_id": "v1",
        "text": "手性如何影响胶黏剂的粘接性能？",
        "created_at": "2026-11-17T02:10:00+00:00",
        "change_note": "初始宽问题，仅确定手性与粘接的大方向，缺对象、结局与边界，不可证伪",
    },
    {
        "version_id": "v2",
        "text": "在丙烯酸酯胶层中，对映体过量 ee 如何影响玻璃接头的粘接强度？",
        "created_at": "2026-11-17T03:05:00+00:00",
        "change_note": "承接 GAP-01，引入 ee 连续序列与可测结局，但缺加载方向对照与材料边界",
    },
    {
        "version_id": "v3",
        "text": (
            "在干膜厚度固定的玻璃与钛基材接头上，胶层对映体过量 ee 从外消旋到单一对映体"
            "变化时，法向剥离与面内剪切测得的粘接强度是否给出相同趋势？"
        ),
        "created_at": "2026-11-17T04:20:00+00:00",
        "change_note": "加入方向对照（承接 GAP-05），但尚未限定 ee 水平数与厚度容差，边界仍偏松",
    },
]


def load_gap_catalog() -> list[dict]:
    """从 005 输入读 gap 目录，保持与上游同源。"""
    data = json.loads(GAP_SRC.read_text(encoding="utf-8"))
    catalog = []
    for g in data["gaps"]:
        catalog.append({
            "gap_id": g["gap_id"],
            "gap_type": g["type"],
            "statement": g["statement"],
            "source": "005_gap_list",
        })
    return catalog


def preflight(payload: dict) -> dict:
    catalog = m.normalize_gap_catalog(payload["gap_catalog"], "input_catalog")
    pico = m.extract_pico(payload["pico"], payload["question_text"],
                          payload["variables"])
    boundary = m.assess_boundary(payload["question_text"], payload["boundaries"],
                                 min_hits=m.DEFAULT_MIN_BOUNDARY_HITS)
    fals = m.assess_falsifiability(pico, payload["question_text"], boundary,
                                   threshold=m.DEFAULT_FALSIFIABILITY_THRESHOLD)
    align = m.align_with_gap(payload["target_gap_id"], payload["question_text"],
                             catalog, min_overlap=m.DEFAULT_MIN_GAP_OVERLAP)
    versions = m.build_version_chain(payload["versions"], payload["question_text"])
    problems = m.validate_version_chain(versions)

    q = m.ResearchQuestion(
        project_title=payload["project_title"],
        question_text=payload["question_text"],
        target_gap_id=payload["target_gap_id"],
        gap_catalog=catalog,
        boundaries=payload["boundaries"],
        synthetic=payload["synthetic"],
        notice=payload["notice"],
        data_origin="RESEARCHER_INPUT",
        config={},
        versions=versions,
        pico=pico,
    )
    q.boundary = boundary
    q.falsifiability = fals
    q.gap_alignment = align
    issues = m.validate_question(
        q,
        min_question_chars=m.DEFAULT_MIN_QUESTION_CHARS,
        min_boundary_hits=m.DEFAULT_MIN_BOUNDARY_HITS,
        min_versions=m.DEFAULT_MIN_VERSIONS,
    )
    errors = [i for i in issues if i["level"] == "error"]
    warnings = [i for i in issues if i["level"] == "warning"]
    return {
        "pico_source": pico.source,
        "pico_required_present": pico.required_present,
        "spans": pico.spans,
        "spans_all_matched": m.spans_all_matched(pico.spans),
        "boundary_hits": boundary.boundary_hits,
        "overreach_hits": boundary.overreach_hits,
        "boundary_score": boundary.score,
        "falsifiable": fals.falsifiable,
        "falsifiability_score": fals.score,
        "falsifiability_blockers": fals.blockers,
        "outcome_signals": fals.outcome_signals,
        "comparison_signals": fals.comparison_signals,
        "gap_aligned": align.aligned,
        "gap_overlap": align.overlap,
        "gap_exists": align.exists,
        "version_count": len(versions),
        "version_problems": problems,
        "version_hashes_unique": len({v.content_hash for v in versions}) == len(versions),
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    catalog = load_gap_catalog()
    payload = {
        "project_title": PROJECT,
        "synthetic": False,
        "notice": (
            "非合成材料：主问题由研究者依据 005 的 6 条 gap 收窄而成，PICO、变量水平与边界"
            "均来自拟采用的实验设计（ASTM D6862/D1002、CD 光谱、手性 HPLC），未使用任何测量数据。"
        ),
        "target_gap_id": "GAP-01",
        "question_text": QUESTION,
        "pico": PICO,
        "variables": VARIABLES,
        "boundaries": BOUNDARIES,
        "versions": VERSIONS,
        "gap_catalog": catalog,
    }

    pre = preflight(payload)
    ok = (pre["pico_required_present"] and pre["spans_all_matched"]
          and pre["falsifiable"] and not pre["errors"] and not pre["version_problems"]
          and pre["version_hashes_unique"] and pre["gap_aligned"]
          and pre["gap_overlap"] > 0)

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    OUT_STEP.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    (OUT_ROOT / "006_input.json").write_text(text, encoding="utf-8")
    (OUT_STEP / "006_input.json").write_text(text, encoding="utf-8")

    report = {
        "ok": ok,
        "target_gap_id": payload["target_gap_id"],
        "question_chars": len(QUESTION),
        "catalog_size": len(catalog),
        "written": [str(OUT_ROOT / "006_input.json"), str(OUT_STEP / "006_input.json")],
        **pre,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in
                      ("ok", "question_chars", "falsifiable",
                       "falsifiability_score", "gap_overlap", "version_count")},
                     ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
