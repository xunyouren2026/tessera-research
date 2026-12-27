"""生成 005 输入：从 004 的 12 篇真实文献归纳三类 gap。

素材全部来自 inputs/004_input.json（OpenAlex 逐字摘要经 G1 落库），
每条 gap 的支撑文献都指向真实 DOI，不做无源 gap。
写入前先用 005 模块自身的判据自检：陈述相似度 < 0.85、空白论证充分、
支撑文献不跨类型复用（否则会触发 cross_type_support 矛盾）。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path("E:/research_project")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "005_gap_identification"))

import s005_gap_identification as m  # noqa: E402

SRC = ROOT / "inputs" / "004_input.json"
OUT_STEP = ROOT / "005_gap_identification" / "selftest_inputs"
OUT_ROOT = ROOT / "inputs"
REPORT = ROOT / "verification" / "glue_005_materialize.json"


def load_papers() -> list[dict]:
    data = json.loads(SRC.read_text(encoding="utf-8"))
    return data["papers"]


def build_references(papers: list[dict]) -> list[dict]:
    refs = []
    for p in papers:
        src = p.get("source") or {}
        refs.append({
            "ref_id": p["paper_id"],
            "title": p["title"],
            "year": int(p["year"]),
            "venue": p["venue"],
            "doi": p["doi"],
            "source_page": src.get("page", ""),
            "tags": ["chiral-adhesion", "deep-read-004"],
            "note": f"局限原文见 004 精读矩阵 {p['paper_id']} 行（{src.get('section', '')}）",
        })
    return refs


GAPS = [
    {
        "gap_id": "GAP-01",
        "type": "unexplored",
        "statement": (
            "对映体过量 ee 的连续序列与宏观粘接强度之间的定量关系尚无系统测量："
            "P01 只对比同手性膜与异手性/外消旋配对两个端点，中间比例（ee≈25%/50%/75%）"
            "是否存在阈值、台阶或非单调行为仍属空白。"
        ),
        "supporting_literature": ["P01"],
        "blank_argument": (
            "现有研究（P01）只报告同手性与外消旋两个端点的承重结果，中间 ee 比例的"
            "粘接数据尚未测量，也缺少可复用的标准实验设置。"
        ),
        "confidence": "high",
        "rationale": "端点对比已建立手性识别的存在性，但强度-比例映射的中间区间未被覆盖。",
        "keywords": ["enantiomeric excess", "adhesion strength", "dose-response"],
    },
    {
        "gap_id": "GAP-02",
        "type": "unexplored",
        "statement": (
            "手性光学指标（g_abs 或 CD 强度）与宏观粘接强度在同一样品上的配对测量鲜有报道，"
            "手性大小与粘附强弱之间缺少可直接拟合的定量标度。"
        ),
        "supporting_literature": ["P02", "P03"],
        "blank_argument": (
            "P03 给出 g_abs 与细胞粘附效率的配对结果，P02 只做构型对螺旋守恒的定性判断，"
            "两者都没有同批测量宏观粘接强度，现有文献缺乏这类配对数据。"
        ),
        "confidence": "medium",
        "rationale": "手性度量与力学量常在不同实验、不同样品上取得，无法直接回归。",
        "keywords": ["g_abs", "circular dichroism", "paired measurement"],
    },
    {
        "gap_id": "GAP-03",
        "type": "flawed",
        "statement": (
            "现有手性粘附研究的强度数值分散在不同基材与不同加载几何上"
            "（P05 为水下搭接剪切、P09 为聚酯本体粘附），测试协议不一致，"
            "跨文献比较存在系统偏差，也缺少统一基线。"
        ),
        "supporting_literature": ["P05", "P09"],
        "blank_argument": (
            "P05 与 P09 采用不同基材与不同加载方式，现有文献没有统一测试协议与基线值，"
            "两组数据无法直接比较。"
        ),
        "confidence": "high",
        "rationale": "协议不统一使「手性是否增强粘接」的跨研究结论不可比。",
        "keywords": ["test protocol", "lap shear", "comparability"],
    },
    {
        "gap_id": "GAP-04",
        "type": "flawed",
        "statement": (
            "手性带来的粘附增益常被归因于立体选择性蛋白吸附（P04 归因于纤连蛋白吸附增强），"
            "但缺少在同一样品上分离表面形貌贡献与分子手性贡献的对照设计，机制归因主观成分偏重。"
        ),
        "supporting_literature": ["P04", "P11"],
        "blank_argument": (
            "P04 把粘附与增殖增益归因于蛋白吸附，P11 把活性归因于手性碳点本身，"
            "但现有实验没有在同一样品上分离形貌与手性两种贡献，归因依据不足。"
        ),
        "confidence": "medium",
        "rationale": "形貌与手性同时改变时，单一归因无法排除混淆变量。",
        "keywords": ["mechanism attribution", "confounding", "protein adsorption"],
    },
    {
        "gap_id": "GAP-05",
        "type": "new_scenario",
        "statement": (
            "上下左右方向性作为新场景尚未验证：法向剥离/拉伸（上下）与面内搭接剪切（左右）"
            "在同一螺旋胶层上的手性依赖是否同向，现有工作只在单一加载方向报告结果"
            "（P06 仅沿拉伸方向定义手性角），缺少同批次双向对照。"
        ),
        "supporting_literature": ["P06", "P07"],
        "blank_argument": (
            "P06 只在拉伸方向定义手性角，P07 只测组织界面的法向粘附，"
            "现有工作没有在同一批样品上同时测法向与面内两个方向，方向依赖尚未验证。"
        ),
        "confidence": "high",
        "rationale": "方向性是本课题的核心变量，而现有文献均为单方向测量。",
        "keywords": ["directionality", "normal peel", "in-plane shear"],
    },
    {
        "gap_id": "GAP-06",
        "type": "new_scenario",
        "statement": (
            "手性胶黏剂在潮湿/水下与温湿循环工况下的手性-强度关系属新场景，尚未验证："
            "P07 的水下粘接是静态浸泡结果，动态工况下螺旋构象是否退化缺少报道，"
            "跨场景外推缺少依据。"
        ),
        "supporting_literature": ["P07", "P12"],
        "blank_argument": (
            "P07 只给出静态浸泡后的强度，P12 是综述性梳理，潮湿循环下的手性-强度关系"
            "没有实验数据，现有文献无法支撑外推。"
        ),
        "confidence": "medium",
        "rationale": "真实服役条件含湿热循环，静态数据不足以支撑结论。",
        "keywords": ["hygrothermal cycling", "underwater adhesion", "durability"],
    },
]


def preflight(payload: dict) -> dict:
    """用 005 自身判据预检，避免写入后才发现矛盾/重复/论证不足。"""
    refs = {r["ref_id"]: m.Reference.from_dict(r) for r in payload["references"]}
    gaps = []
    for item in payload["gaps"]:
        gtype, source, scores, tension = m.classify_gap(item["type"], item["statement"])
        gaps.append((item, gtype, source, scores, tension))

    sims = []
    for i in range(len(gaps)):
        for j in range(i + 1, len(gaps)):
            sim = m.statement_similarity(gaps[i][0]["statement"], gaps[j][0]["statement"])
            sims.append((gaps[i][0]["gap_id"], gaps[j][0]["gap_id"], round(sim, 6)))
    worst = max(sims, key=lambda x: x[2]) if sims else ("", "", 0.0)

    blanks = []
    for item in payload["gaps"]:
        a = m.assess_blank_argument(
            item["gap_id"], item["blank_argument"], item["statement"], refs,
            min_chars=m.DEFAULT_MIN_BLANK_CHARS,
            threshold=m.DEFAULT_BLANK_SCORE_THRESHOLD,
        )
        blanks.append({
            "gap_id": a.gap_id, "score": a.score, "sufficient": a.sufficient,
            "missing": a.missing_signals, "has_citation": a.has_citation,
        })

    type_refs: dict[str, set] = {}
    for item, gtype, *_ in gaps:
        type_refs.setdefault(gtype, set()).update(item["supporting_literature"])
    cross = {}
    types = sorted(type_refs)
    for a_i in range(len(types)):
        for b_i in range(a_i + 1, len(types)):
            both = type_refs[types[a_i]] & type_refs[types[b_i]]
            if both:
                cross[f"{types[a_i]}~{types[b_i]}"] = sorted(both)

    return {
        "declared_types": [g[1] for g in gaps],
        "classification_sources": [g[2] for g in gaps],
        "type_tension": [g[0]["gap_id"] for g in gaps if g[4]],
        "max_pairwise_similarity": worst,
        "similarity_threshold": m.DEFAULT_DUPLICATE_SIMILARITY,
        "similarity_ok": worst[2] < m.DEFAULT_DUPLICATE_SIMILARITY,
        "blank_assessments": blanks,
        "blank_all_sufficient": all(b["sufficient"] for b in blanks),
        "cross_type_ref_overlap": cross,
        "cross_type_ok": not cross,
        "type_coverage": len(type_refs),
        "dangling_refs": sorted({r for it in payload["gaps"]
                                 for r in it["supporting_literature"]
                                 if r not in refs}),
    }


def main() -> int:
    papers = load_papers()
    payload = {
        "project_title": "手性比例与加载方向对胶黏剂粘接强度的调控",
        "synthetic": False,
        "notice": (
            "非合成材料：12 篇文献题名/DOI/年份来自 OpenAlex works API（abstract_inverted_index "
            "还原为连续摘要，未改写），并经 004 精读矩阵逐字溯源；gap 陈述由研究者依据这些"
            "文献的结论与局限归纳，每条附支撑文献与空白论证。"
        ),
        "reference_date": "2026-11-17",
        "references": build_references(papers),
        "gaps": GAPS,
    }

    pre = preflight(payload)
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    OUT_STEP.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    (OUT_ROOT / "005_input.json").write_text(text, encoding="utf-8")
    (OUT_STEP / "005_input.json").write_text(text, encoding="utf-8")

    report = {
        "ok": pre["similarity_ok"] and pre["blank_all_sufficient"]
              and pre["cross_type_ok"] and not pre["dangling_refs"],
        "reference_count": len(payload["references"]),
        "gap_count": len(payload["gaps"]),
        "gap_ids": [g["gap_id"] for g in payload["gaps"]],
        "written": [str(OUT_ROOT / "005_input.json"), str(OUT_STEP / "005_input.json")],
        **pre,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
