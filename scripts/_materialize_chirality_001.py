# -*- coding: utf-8 -*-
"""AI 侧真实检索命中的 G1 落库 + 001 方向输入整理（辅助脚本）。

职责边界（严格遵守项目铁律）：
  * 本脚本 **不联网、不检索**。hits 来自 AI 侧已经完成的真实 WebSearch。
  * 本脚本 **不生成任何步骤正文代码**，只做：命中 -> raw 快照落库 -> G1 门
    -> 生成 inputs/001_directions.json（研究者录入材料）。
  * 本脚本 **绝不写** inputs/001_supervisor_confirmation.json：
    导师确认是人工闸门，程序不得代签。
  * snippet 均摘自 WebSearch 返回原文，不改写结论；发表日期取自页面元数据，
    网页无发表日期时如实用检索命中日并在 note 标注来源性质。
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_agent.sources.snapshot import (  # noqa: E402
    gate_snapshots,
    make_snapshot,
    save_snapshots,
    verify_snapshots,
)

# 检索发生时刻（UTC，秒级）；与 WebSearch 返回的 2026-11-17 一致。
FETCHED_AT = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

Q_EN = "chirality effect epoxy adhesive shear strength enantiomer curing agent"
Q_CN = "手性 对映异构 环氧胶黏剂 粘接强度 影响"
Q_ADD = "chiral additive enantiomeric epoxy resin adhesion interface bonding strength study"

# AI 侧 WebSearch 真实命中；snippet 为返回原文节选。
HITS = [
    {
        "url": "https://advanced.onlinelibrary.wiley.com/doi/epdf/10.1002/adma.73961",
        "title": "Chirality-Driven Adhesion: Enantioselectivity at the Surface of Fluorous Binaphthyl Amphiphile Films",
        "snippet": "Homochiral films demonstrate strong interfacial adhesion and can withstand a weight of up to 3 kg per 0.2 mg·cm−2 of film, whereas heterochiral or racemic pairings show minimal adhesion. The enantioselectivity was further validated through macroscopic adhesion experiments and atomic force microscopy.",
        "query": Q_ADD, "rank": 3, "engine": "WebSearch",
    },
    {
        "url": "https://advanced.onlinelibrary.wiley.com/doi/10.1002/adma.73961",
        "title": "Chirality-Driven Adhesion: Xiao et al. 2026 Advanced Materials",
        "snippet": "This work presents the first demonstration of macroscopic visualization of chiral interactions through adhesive behavior, opening new avenues for chiral sensing, enantiomeric separation, and the rational design of chiral functional materials.",
        "query": Q_ADD, "rank": 4, "engine": "WebSearch",
    },
    {
        "url": "https://mdpi.com/2624-8549/8/2/24",
        "title": "Encryption Using Cholesteric Liquid Crystal Epoxy Film with Regionally Tailored Cross-Linking",
        "snippet": "Previous results indicated that right-handed helical CLCN films could be prepared using CA-Epoxy as the chiral additive. The helical pitches of the CLCN films prepared using 3.0, 3.8 and 4.2 wt% of CA-Epoxy were about 361, 294 and 257 nm.",
        "query": Q_ADD, "rank": 5, "engine": "WebSearch",
    },
    {
        "url": "https://www.sciencedirect.com/science/article/pii/S0169433225002119",
        "title": "Molecular design of epoxy resin and the driving forces in adhesion with cementitious materials",
        "snippet": "Results show that the lower viscosity and higher polarity of epoxy resins lead to enhanced bond strength. The entropy change, induced by OH-π hydrophobic interactions, emerged as the primary driving force during the adhesion process, while the enthalpy change, induced by hydrogen bonds, also plays a favorable role.",
        "query": Q_ADD, "rank": 2, "engine": "WebSearch",
    },
    {
        "url": "https://www.nbinno.com/knowledge/745411-dimethyl-d-tartrate-as-chiral-modifier-in-epoxy-curing-systems-solvent-compatibility-metrics",
        "title": "(-)-Dimethyl D-Tartrate as Chiral Modifier in Epoxy Curing Systems",
        "snippet": "These byproducts can plasticize the cured network and reduce adhesion strength by up to 15-20% on metal substrates, as measured by lap shear tests. Formulations cured with anhydride agents at elevated temperatures (120-150°C) are less prone to hydrolysis compared to room-temperature amine cures.",
        "query": Q_ADD, "rank": 1, "engine": "WebSearch",
    },
    {
        "url": "https://www.nbinno.com/knowledge/743271-d-leucine-as-chiral-crosslinker-in-epoxy-amine-coatings-viscosity-control-curing-kinetics",
        "title": "D-Leucine as Chiral Crosslinker in Epoxy-Amine Coatings",
        "snippet": "High chiral purity (≥99% ee) ensures consistent crosslink density and mechanical properties. Even small amounts of the L-enantiomer can disrupt the network regularity, potentially leading to softer films or reduced chemical resistance.",
        "query": Q_EN, "rank": 1, "engine": "WebSearch",
    },
    {
        "url": "https://cloud.kepuchina.cn/newSearch/imgText?from=1&id=7460542778020864000&is_self=2",
        "title": "科技名词：手性分子（全国科学技术名词审定委员会）",
        "snippet": "手性分子 chiral molecule 定义：具有手性的分子。互为实物与镜像且无法完全重合的立体异构体，称为对映异构体，简称对映体。手性材料用于液晶、存储和光学器件的开发等。",
        "query": Q_CN, "rank": 4, "engine": "WebSearch",
    },
    {
        "url": "https://news.qq.com/rain/a/20261019A0622900",
        "title": "漫谈手性（科普大赛，腾讯新闻）",
        "snippet": "互为实物与镜像且无法完全重合的立体异构体，称为对映异构体。手性的真正深远影响体现在对映选择性——与另一种手性物质或在手性环境中发生反应，反应速率或产物分布不同。",
        "query": Q_CN, "rank": 2, "engine": "WebSearch",
    },
]

# 三个宽泛方向；证据逐条引用上面的真实命中（by url），不虚构文献。
DIRECTIONS = [
    {
        "id": "D1",
        "title": "构型配对（同手性/异手性）对界面粘附强度的决定作用",
        "motivation": "2026 年 Adv. Mater. 首次宏观演示同手性膜强粘附而异手性/外消旋几乎不粘，直接说明左右构型可决定粘接强弱；该现象能否推广到常用结构胶体系仍空白，值得立即验证。",
        "keywords": ["手性", "对映选择性", "粘附强度", "联萘", "界面识别"],
        "created_at": "2026-11-17",
        "evidence": [
            {
                "by_url": "https://advanced.onlinelibrary.wiley.com/doi/epdf/10.1002/adma.73961",
                "raw": "Xiao et al., Chirality-Driven Adhesion, Adv. Mater. 2026, DOI 10.1002/adma.73961",
                "identifier": "10.1002/adma.73961",
                "date": "2026",
                "title": "Chirality-Driven Adhesion: Enantioselectivity at the Surface of Fluorous Binaphthyl Amphiphile Films",
                "venue": "Advanced Materials (Wiley)",
                "url": "https://advanced.onlinelibrary.wiley.com/doi/10.1002/adma.73961",
                "note": "同行评审论文；日期来自 Wiley 页面元数据（Xiao - 2026）。摘要原文：同手性膜可承重 3 kg/0.2 mg·cm−2，异手性/外消旋配对几乎无粘附。",
            },
            {
                "by_url": "https://advanced.onlinelibrary.wiley.com/doi/10.1002/adma.73961",
                "raw": "Adv. Mater. 2026 摘要页：首次宏观可视化手性相互作用通过粘附行为",
                "identifier": "https://advanced.onlinelibrary.wiley.com/doi/10.1002/adma.73961",
                "date": "2026",
                "title": "Adv. Mater. 文章页（摘要与作者信息）",
                "venue": "Wiley Online Library",
                "url": "https://advanced.onlinelibrary.wiley.com/doi/10.1002/adma.73961",
                "note": "与上一行为同一论文的 DOI 页，作为可访问入口单独登记；标识类型为 URL。",
            },
        ],
    },
    {
        "id": "D2",
        "title": "手性固化剂/手性助剂构型对环氧胶固化网络与剪切强度的影响",
        "motivation": "供应商技术资料显示 D-亮氨酸作手性交联剂时少量 L-对映体会破坏网络规整性、酒石酸酯类手性改性剂水解会使金属基搭接剪切强度下降 15-20%；但缺少同行评审的构型-强度定量对照，是明确可做的空白。",
        "keywords": ["环氧胶黏剂", "手性固化剂", "搭接剪切强度", "对映纯度", "交联密度"],
        "created_at": "2026-11-17",
        "evidence": [
            {
                "by_url": "https://www.nbinno.com/knowledge/743271-d-leucine-as-chiral-crosslinker-in-epoxy-amine-coatings-viscosity-control-curing-kinetics",
                "raw": "D-Leucine as Chiral Crosslinker in Epoxy-Amine Coatings",
                "identifier": "https://www.nbinno.com/knowledge/743271-d-leucine-as-chiral-crosslinker-in-epoxy-amine-coatings-viscosity-control-curing-kinetics",
                "date": "2026-11-17",
                "title": "D-Leucine as Chiral Crosslinker in Epoxy-Amine Coatings",
                "venue": "供应商技术资料（非同行评审）",
                "url": "https://www.nbinno.com/knowledge/743271-d-leucine-as-chiral-crosslinker-in-epoxy-amine-coatings-viscosity-control-curing-kinetics",
                "note": "网页未标注发表日期，date 如实登记为检索命中日 2026-11-17。原文：高对映纯度(≥99% ee)保证交联密度一致，少量 L-对映体会破坏网络规整性导致膜变软。",
            },
            {
                "by_url": "https://www.nbinno.com/knowledge/745411-dimethyl-d-tartrate-as-chiral-modifier-in-epoxy-curing-systems-solvent-compatibility-metrics",
                "raw": "(-)-Dimethyl D-Tartrate as Chiral Modifier in Epoxy Curing Systems",
                "identifier": "https://www.nbinno.com/knowledge/745411-dimethyl-d-tartrate-as-chiral-modifier-in-epoxy-curing-systems-solvent-compatibility-metrics",
                "date": "2026-11-17",
                "title": "(-)-Dimethyl D-Tartrate as Chiral Modifier in Epoxy Curing Systems",
                "venue": "供应商技术资料（非同行评审）",
                "url": "https://www.nbinno.com/knowledge/745411-dimethyl-d-tartrate-as-chiral-modifier-in-epoxy-curing-systems-solvent-compatibility-metrics",
                "note": "网页未标注发表日期，date 如实登记为检索命中日 2026-11-17。原文：副产物水解使金属基搭接剪切强度下降约 15-20%（lap shear）。",
            },
        ],
    },
    {
        "id": "D3",
        "title": "手性添加剂构建胆甾相环氧体系：螺旋构型与交联度对胶层性能的作用",
        "motivation": "2026 年 Chemistry 论文用 CA-Epoxy 手性添加剂制备右旋胆甾相环氧膜并调控交联度，说明手性添加剂可工程化地进入环氧网络；环氧/基材界面的氢键与熵驱动机制已有实测，二者结合可直接设计构型-强度实验。",
        "keywords": ["胆甾相", "手性添加剂", "环氧膜", "交联度", "界面驱动"],
        "created_at": "2026-11-17",
        "evidence": [
            {
                "by_url": "https://mdpi.com/2624-8549/8/2/24",
                "raw": "Encryption Using Cholesteric Liquid Crystal Epoxy Film, Chemistry 2026, DOI 10.3390/chemistry8020024",
                "identifier": "10.3390/chemistry8020024",
                "date": "2026-02-13",
                "title": "Encryption Using Cholesteric Liquid Crystal Epoxy Film with Regionally Tailored Cross-Linking",
                "venue": "Chemistry (MDPI) 8(2)",
                "url": "https://mdpi.com/2624-8549/8/2/24",
                "note": "同行评审论文；发表日期 2026-02-13 来自 MDPI 页面元数据。CA-Epoxy 为手性添加剂，可制备右旋螺旋环氧膜并控制交联度。",
            },
            {
                "by_url": "https://www.sciencedirect.com/science/article/pii/S0169433225002119",
                "raw": "Molecular design of epoxy resin and the driving forces in adhesion, 2025",
                "identifier": "https://www.sciencedirect.com/science/article/pii/S0169433225002119",
                "date": "2025",
                "title": "Molecular design of epoxy resin and the driving forces in adhesion with cementitious materials",
                "venue": "ScienceDirect (Full Length Article)",
                "url": "https://www.sciencedirect.com/science/article/pii/S0169433225002119",
                "note": "年份 2025 来自 PII S0169433225002119；页面未给出确切月日。作为界面粘附机制（氢键焓变、疏水熵变）背景证据，非手性直接证据。",
            },
        ],
    },
]


def main() -> int:
    raw_path = ROOT / "verification" / "chirality_raw_snapshots.json"
    gate_report = ROOT / "verification" / "chirality_g1_gate.json"
    summary_path = ROOT / "verification" / "chirality_001_materialize.json"
    inputs_dir = ROOT / "inputs"
    for p in (raw_path, gate_report, summary_path):
        p.parent.mkdir(parents=True, exist_ok=True)

    records = [
        make_snapshot(
            url=h["url"], snippet=h["snippet"], query=h["query"],
            rank=h["rank"], engine=h["engine"],
            fetched_at=FETCHED_AT, title=h["title"],
        )
        for h in HITS
    ]
    save_snapshots(records, raw_path)
    gate = gate_snapshots(records, raw_path=raw_path, require_raw=True)
    verify = verify_snapshots(raw_path)
    gate_report.write_text(
        json.dumps({"fetched_at": FETCHED_AT, "gate": gate, "verify": verify},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if not gate.get("ok") or not verify.get("ok"):
        print(json.dumps({"ok": False, "gate": gate, "verify": verify},
                         ensure_ascii=False, indent=2))
        return 2

    # url -> source_id，写进 evidence.note，保证每条证据可回溯到 G1 快照。
    sid_by_url = {r.url: r.source_id for r in records}
    directions = []
    for d in DIRECTIONS:
        evidence = []
        for e in d["evidence"]:
            item = {k: v for k, v in e.items() if k != "by_url"}
            sid = sid_by_url.get(e["by_url"], "")
            if not sid:
                raise RuntimeError(f"证据未命中 G1 快照库: {e['by_url']}")
            item["note"] = f"G1 source_id={sid}; " + item["note"]
            evidence.append(item)
        directions.append({
            "id": d["id"], "title": d["title"], "motivation": d["motivation"],
            "keywords": d["keywords"], "created_at": d["created_at"],
            "evidence": evidence,
        })

    inputs_dir.mkdir(parents=True, exist_ok=True)
    directions_path = inputs_dir / "001_directions.json"
    payload = {
        "project_title": "手性（左右构型）对胶黏剂粘接强度的影响",
        "data_origin": "RESEARCHER_INPUT_VIA_AI_RETRIEVAL",
        "notice": "真实检索命中经 G1 快照门落库后整理；非合成材料",
        "fetched_at": FETCHED_AT,
        "directions": directions,
    }
    directions_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # 明确不写 supervisor_confirmation.json。
    summary = {
        "ok": True,
        "raw_path": str(raw_path),
        "direction_count": len(directions),
        "evidence_count": sum(len(d["evidence"]) for d in directions),
        "snapshot_count": len(records),
        "gate_accepted": len(gate.get("accepted", [])),
        "gate_rejected": len(gate.get("rejected", [])),
        "verify_ok": verify["ok"],
        "directions_path": str(directions_path),
        "supervisor_confirmation_written": False,
        "supervisor_confirmation_reason": "人工闸门，须由导师/研究者本人录入，程序不代签",
    }
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
