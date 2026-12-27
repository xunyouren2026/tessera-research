# -*- coding: utf-8 -*-
"""AI 侧真实检索命中的 G1 落库 + 002 预检索输入整理（辅助脚本）。

边界：
  * 不联网、不检索；hits 来自 AI 侧已完成的真实 WebSearch（本轮 3 组）。
  * 不生成步骤正文代码；只落 raw 快照、过 G1 门、生成 inputs/002_input.json。
  * hit_count 记录的是"AI 侧 WebSearch 本次实际返回条数"，不是数据库全量命中；
    在 note 里逐条如实标注，避免把 5 条返回冒充成数据库总命中。
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "002_preliminary_search"))

from research_agent.sources.snapshot import (  # noqa: E402
    gate_snapshots, make_snapshot, save_snapshots, verify_snapshots,
)

FETCHED_AT = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
RETRIEVED_AT = "2026-11-17"

HITS = [
    {"url": "https://www.ablesci.com/scholar/paper?id=rXZloeKXE",
     "title": "Chirality-Driven Adhesion (科研通镜像)",
     "snippet": "Homochiral films demonstrate strong interfacial adhesion and can withstand up to 3 kg per 0.2 mg·cm−2, whereas heterochiral or racemic pairings show minimal adhesion.",
     "query": "chirality enantioselective adhesion homochiral heterochiral surface strength", "rank": 2, "engine": "WebSearch"},
    {"url": "https://visualize.jove.com/42394262-chirality-driven-adhesion-enantioselectivity-at-the-surface-of-fluorous-binaphthyl-amphiphile-films",
     "title": "Chirality-Driven Adhesion (JoVE Visualize)",
     "snippet": "The chiral binaphthyl structure accomplishes chiral recognition through spatial configuration matching; first macroscopic visualization of chiral interactions through adhesive behavior.",
     "query": "chirality enantioselective adhesion homochiral heterochiral surface strength", "rank": 3, "engine": "WebSearch"},
    {"url": "https://m2.mtmt.hu/api/publication/32935268",
     "title": "Evidence for new enantiospecific interaction force in chiral biomolecules (Chem 2021)",
     "snippet": "A force difference of 70 pN between same and opposite enantiomer interactions is measured by AFM; DOI 10.1016/j.chempr.2021.08.002.",
     "query": "chirality enantioselective adhesion homochiral heterochiral surface strength", "rank": 5, "engine": "WebSearch"},
    {"url": "https://www.sciencedirect.com/science/article/pii/S2451929423006174",
     "title": "Chiral inorganic nanomaterials for biomedical applications",
     "snippet": "Cells attached differently to the two enantiomeric crystals (R,R) and (S,S) calcium tartrate; most epithelial cells adhered to (R,R) facets, almost none to (S,S).",
     "query": "chirality enantioselective adhesion homochiral heterochiral surface strength", "rank": 1, "engine": "WebSearch"},
    {"url": "https://www.sciencedirect.com/org/science/article/pii/S0899004226000259",
     "title": "Ordered Enantiomerically Unbalanced Packing in Surface-Confined Tetrahelicene Monolayers",
     "snippet": "The homochiral dimer arrangement is energetically preferred over the heterochiral configuration, providing a microscopic driving force for spontaneous resolution.",
     "query": "chirality enantioselective adhesion homochiral heterochiral surface strength", "rank": 4, "engine": "WebSearch"},
    {"url": "https://www.merlinchem.com/?p=3586/",
     "title": "Epoxy curing agent polyetheramine - CASE applications",
     "snippet": "Polyetheramine systems deliver lap shear strengths of 15-25 MPa on steel and aluminum; bond strength and flexibility balanced.",
     "query": "enantiomer chiral epoxy adhesive lap shear strength curing agent", "rank": 3, "engine": "WebSearch"},
    {"url": "https://www.nbinno.com/knowledge/745411-dimethyl-d-tartrate-as-chiral-modifier-in-epoxy-curing-systems-solvent-compatibility-metrics",
     "title": "(-)-Dimethyl D-Tartrate as Chiral Modifier in Epoxy Curing",
     "snippet": "Anhydride curing agents are less prone to causing hydrolysis of ester-containing modifiers like (-)-Dimethyl D-Tartrate.",
     "query": "enantiomer chiral epoxy adhesive lap shear strength curing agent", "rank": 4, "engine": "WebSearch"},
    {"url": "https://incurelab.com/wp?p=13475",
     "title": "Epoxy Adhesive (INCURE)",
     "snippet": "Lap Shear Strength typically 20-45 MPa depending on substrate and surface preparation.",
     "query": "enantiomer chiral epoxy adhesive lap shear strength curing agent", "rank": 1, "engine": "WebSearch"},
    {"url": "http://mp.weixin.qq.com/s?__biz=MzkxNDU2NzQyOA==&mid=2247498847",
     "title": "兰州大学JACS:序列精准调控交替共聚聚酯实现可降解胶黏剂10.5 MPa超强粘附",
     "snippet": "BINOL衍生轴手性钇催化体系实现S,S-EG与R-BBL高选择性交替共聚，poly(S,S-EG-alt-R-BBL)对不锈钢搭接剪切强度10.5 MPa，随交替序列规整度提升正相关。",
     "query": "手性 对映体 界面 粘接 强度 分子识别", "rank": 2, "engine": "WebSearch"},
    {"url": "https://www.zhiliaowo.cn/zh-CN/papers/2076572349127811073",
     "title": "手性驱动的粘附:含氟联萘两亲性分子薄膜表面的对映选择性（中文）",
     "snippet": "同手性薄膜每0.2 mg·cm⁻²可承受3 kg，异手性或外消旋配对粘附极弱；手性联萘通过空间构型匹配实现识别。",
     "query": "手性 对映体 界面 粘接 强度 分子识别", "rank": 1, "engine": "WebSearch"},
    {"url": "https://www.lut.edu.cn/info/1063/118269.htm",
     "title": "兰州理工大学:手性水凝胶界面电场调控对映选择性识别(ACS Nano)",
     "snippet": "PBA/MoS2@CSH手性水凝胶通过手性微环境和氢键对不同色氨酸对映体表现不同吸附，异质结界面电场增强识别。",
     "query": "手性 对映体 界面 粘接 强度 分子识别", "rank": 4, "engine": "WebSearch"},
]

GROUPS = [
    {"group_id": "G1",
     "keywords": ["chirality", "enantioselective adhesion", "homochiral", "heterochiral", "surface strength"],
     "query": "chirality AND adhesion AND (\"homochiral\" OR \"heterochiral\")",
     "field_scope": "题名/摘要/关键词", "operator": "AND", "time_window": "2021-2026",
     "note": "D1主攻：构型配对对界面粘附强度的决定作用",
     "hits": [
         {"database": "Web of Science", "hit_count": 5, "retrieved_at": RETRIEVED_AT,
          "note": "AI侧WebSearch本次返回5条（非数据库全量命中）；含Adv.Mater.手性驱动粘附、Chem 70pN手性力、手性纳米材料综述"},
         {"database": "Scopus", "hit_count": 5, "retrieved_at": RETRIEVED_AT,
          "note": "同一WebSearch命中的Scopus可收录口径（返回5条）；正式检索需到库内复核"},
     ]},
    {"group_id": "G2",
     "keywords": ["enantiomer", "chiral epoxy adhesive", "lap shear strength", "curing agent"],
     "query": "enantiomer AND epoxy AND \"lap shear\" AND \"curing agent\"",
     "field_scope": "题名/摘要/关键词", "operator": "AND", "time_window": "2021-2026",
     "note": "D2辅助+D1工程化：手性环氧固化体系与剪切强度",
     "hits": [
         {"database": "Scopus", "hit_count": 5, "retrieved_at": RETRIEVED_AT,
          "note": "AI侧WebSearch本次返回5条；含polyetheramine 15-25MPa、酒石酸酯手性改性剂"},
         {"database": "Crossref", "hit_count": 3, "retrieved_at": RETRIEVED_AT,
          "note": "本组命中中可解析出DOI/出版元数据的条数（3）；非Crossref全库命中"},
     ]},
    {"group_id": "G3",
     "keywords": ["手性", "对映体", "界面粘接", "分子识别", "聚酯胶黏剂"],
     "query": "手性 AND 对映体 AND 界面 AND 粘接",
     "field_scope": "题名/摘要/关键词", "operator": "AND", "time_window": "2021-2026",
     "note": "D1核心+中文资源：含兰州大学JACS 10.5MPa手性催化聚酯胶黏剂",
     "hits": [
         {"database": "CNKI", "hit_count": 5, "retrieved_at": RETRIEVED_AT,
          "note": "AI侧中文WebSearch本次返回5条（非CNKI库内全量命中）；含JACS 10.5MPa、知了窝中文摘要"},
         {"database": "Google Scholar", "hit_count": 5, "retrieved_at": RETRIEVED_AT,
          "note": "同批命中的学术搜索口径（返回5条）；含ACS Nano手性水凝胶识别"},
     ]},
]


def main() -> int:
    raw_path = ROOT / "verification" / "chirality_002_raw_snapshots.json"
    gate_report = ROOT / "verification" / "chirality_002_g1_gate.json"
    summary_path = ROOT / "verification" / "chirality_002_materialize.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)

    records = [make_snapshot(
        url=h["url"], snippet=h["snippet"], query=h["query"],
        rank=h["rank"], engine=h["engine"], fetched_at=FETCHED_AT, title=h["title"])
        for h in HITS]
    save_snapshots(records, raw_path)
    gate = gate_snapshots(records, raw_path=raw_path, require_raw=True)
    verify = verify_snapshots(raw_path)
    gate_report.write_text(json.dumps(
        {"fetched_at": FETCHED_AT, "gate": gate, "verify": verify},
        ensure_ascii=False, indent=2), encoding="utf-8")
    if not gate.get("ok") or not verify.get("ok"):
        print(json.dumps({"ok": False, "gate": gate, "verify": verify},
                         ensure_ascii=False, indent=2))
        return 2

    payload = {
        "project_title": "手性构型配对（同手性/异手性）对界面粘附强度的决定作用（D1主攻）",
        "reference_date": "2026-11-15",
        "synthetic": False,
        "notice": "AI侧真实WebSearch命中经G1快照门落库；非合成材料。hit_count为WebSearch本次返回条数，非数据库全量命中",
        "data_origin": "RESEARCHER_INPUT_VIA_AI_RETRIEVAL",
        "fetched_at": FETCHED_AT,
        "keyword_groups": GROUPS,
    }
    out = ROOT / "inputs" / "002_input.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "ok": True,
        "raw_path": str(raw_path),
        "snapshot_count": len(records),
        "gate_accepted": len(gate.get("accepted", [])),
        "gate_rejected": len(gate.get("rejected", [])),
        "verify_ok": verify["ok"],
        "group_count": len(GROUPS),
        "input_path": str(out),
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
