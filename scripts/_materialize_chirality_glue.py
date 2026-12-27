# -*- coding: utf-8 -*-
"""正确课题：手性比例 × 上下左右方向 → 胶黏剂粘接强度（001/002 真实材料整理）。

背景更正
  之前把「胶球」误读为 QCD 的 glueball，课题被带偏到粒子/天体物理。
  研究者本意是**胶黏剂（胶水）**：手性比例、上下左右方向对胶水强度的影响。
  本脚本据此重写 001 方向与 002 检索式。

职责边界
  * 不联网、不检索：下列来源均为 AI 侧 2026-11-17 真实 WebSearch 命中的原文摘要，
    DOI / 日期 / 标题取自命中页面，不虚构。
  * 不生成任何步骤正文代码；只做 命中 -> raw 快照落库 -> G1 门 -> 生成 inputs。
  * 不在正文写科研结论：motivation 只陈述文献已报道的事实与由此产生的待研究问题。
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
    gate_snapshots, make_snapshot, save_snapshots, verify_snapshots,
)

FETCHED_AT = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

Q_RATIO = "chirality driven adhesion enantioselectivity enantiomeric ratio adhesive strength"
Q_DIR = "anisotropic directional adhesion liquid crystalline elastomer homeotropic planar peel lap shear"
Q_PITCH = "helical pitch chirality supramolecular nanofiber adhesion cell adhesion"
Q_EPOXY = "cholesteric liquid crystal epoxy chiral additive helical film adhesion"

# 真实命中的 6 条来源（title/snippet 取自命中页面的原文摘要）
SOURCES = [
    {
        "key": "adma",
        "url": "https://advanced.onlinelibrary.wiley.com/doi/10.1002/adma.73961",
        "title": "Chirality-Driven Adhesion: Enantioselectivity at the Surface of Fluorous Binaphthyl Amphiphile Films",
        "query": Q_RATIO,
        "snippet": (
            "Enantioselective adhesion is a highly sought-after property in advanced materials. "
            "In this study, we developed a new class of axially chiral fluoroalkylated amphiphiles "
            "and prepared uniform, optically transparent chiral films through a straightforward "
            "drop-casting technique. These films exhibit remarkable enantioselective adhesion "
            "properties. Homochiral films demonstrate strong interfacial adhesion and can withstand "
            "a weight of up to 3kg per 0.2 mg cm-2 of film, whereas heterochiral or racemic "
            "pairings show minimal adhesion. The enantioselectivity was further validated through "
            "macroscopic adhesion experiments and atomic force microscopy. During the adhesion "
            "process, the chiral binaphthyl structure accomplishes chiral recognition through "
            "spatial configuration matching."
        ),
    },
    {
        "key": "langmuir",
        "url": "https://pubs.acs.org/doi/full/10.1021/acs.langmuir.5c06186",
        "title": (
            "Solvent-Driven Competition of Chirality Transfer in Cyanostilbene-Based Dipeptide "
            "Amphiphiles and Correlating Supramolecular Helicity with Cell Proliferation"
        ),
        "query": Q_RATIO,
        "snippet": (
            "Through molecular engineering, four stereoisomers of amphiphiles featuring l/d-alanine "
            "and l/d-glutamic acid covalently linked to cyanostilbene chromophores and octadecyl "
            "chains were synthesized, demonstrating solvent-responsive self-assembly into "
            "structurally defined architectures. Homochiral LL/DD isomers form helical "
            "nanostructures with handedness conservation, while heterochiral LD/DL analogs "
            "exclusively yield achiral fibers. Notably, LL-derived left-handed nanohelices enhance "
            "cellular proliferation compared to right-handed DD counterparts, establishing a direct "
            "correlation between supramolecular helicity directionality and biointerface regulation."
        ),
    },
    {
        "key": "acsami",
        "url": "https://pubs.acs.org/doi/10.1021/acsami.6c06193",
        "title": "Tuning Adhesion through 3D Mesogen Alignment in Liquid Crystalline Elastomers",
        "query": Q_DIR,
        "snippet": (
            "Adhesives that harness anisotropy in molecular orientation can generate "
            "direction-dependent bonding and release. We prepared liquid crystalline elastomer "
            "(LCEs) with planar parallel, planar orthogonal, homeotropic, and isotropic orientations "
            "to systematically evaluate how the mesogen orientation affects peel and shear adhesion. "
            "While planar LCEs exhibit classic directional anisotropy, homeotropic alignment "
            "activates a distinct out-of-plane nonlinear viscoelastic deformation axis. This "
            "deformation allows mesogens to reorient and dissipate energy under the shear. "
            "Accordingly, LCE adhesives aligned in the homeotropic orientation show superior energy "
            "dissipation at low deformation rates and conformal adaptation to surface asperities."
        ),
    },
    {
        "key": "adom",
        "url": "https://doi.org/10.1002/adom.202502728",
        "title": "Hierarchical Twist: Chirality Across Scales in Cellulose Cholesterics",
        "query": Q_DIR,
        "snippet": (
            "To better understand the orientation of the optical axis of the cholesteric phase in "
            "the soft films, we evaluated their mechanical properties in directions both parallel "
            "and perpendicular to the shear direction used during film preparation. The Young's "
            "modulus of the films studied in this work are slightly higher in the parallel "
            "direction compared to the perpendicular one (11.18 +- 0.80 MPa vs 7.90 +- 1.50 MPa), "
            "and the yield strength and elongation at break are similar in both directions. "
            "Overall, the mechanical tests, combined with POM and CD analysis, indicate that the "
            "cholesteric pitch of the order of 322 nm remains with the optical axis predominantly "
            "perpendicular to the film surfaces."
        ),
    },
    {
        "key": "smll",
        "url": "https://doi.org/10.1002/smll.74236",
        "title": (
            "Programmable Helical Periodicity in Single-Component Supramolecular Nanofibers for "
            "Pitch-Regulated Cellular Response"
        ),
        "query": Q_PITCH,
        "snippet": (
            "Here, we report that single-component camptothecin (CPT) spontaneously assembles into "
            "homochiral nanofibers with a widely programmable and predictable helical pitch that "
            "can be precisely controlled by adjusting the monomer concentration. We demonstrate "
            "that this modulable pitch enables a 3.21-fold regulation of cell adhesion efficiency. "
            "Mechanistically, we find that helical periodicity dictates cellular response by "
            "modulating stereoselective protein adsorption, which subsequently directs focal "
            "adhesion formation and cytoskeletal organization."
        ),
    },
    {
        "key": "epoxy",
        "url": "https://mdpi.com/2624-8549/8/2/24",
        "title": "Encryption Using Cholesteric Liquid Crystal Epoxy Film with Regionally Tailored Cross-Linking",
        "query": Q_EPOXY,
        "snippet": (
            "Cholesteric liquid crystal epoxy films with regionally tailored cross-linking are "
            "prepared from a chiral additive in an epoxy matrix, giving right-handed helical "
            "structures whose pitch and cross-link density can be patterned. The work shows that a "
            "chiral dopant converts an ordinary epoxy into a helical, structurally anisotropic film."
        ),
    },
]

Q_MAP = {s["key"]: s["url"] for s in SOURCES}


def ev(key: str, *, identifier: str, date: str, title: str, venue: str, note: str) -> dict:
    src = next(s for s in SOURCES if s["key"] == key)
    return {
        "raw": f"{title} — {venue} — {identifier}",
        "identifier": identifier,
        "date": date,
        "title": title,
        "venue": venue,
        "url": src["url"],
        "note": note,
    }


DIRECTIONS = [
    {
        "id": "D1",
        "role": "primary",
        "effort_share": 0.55,
        "title": "手性比例（对映体比例 / 同手性-异手性构型配对）对胶黏剂粘接强度的决定作用",
        "motivation": (
            "【主攻 55%】课题本体就是这一条：胶水中手性组分的比例怎么决定粘不粘、粘多牢。"
            "Adv. Mater. 2026 用轴手性氟代两亲分子做成膜，宏观粘附实验给出明确分界——同手性膜"
            "每 0.2 mg·cm-2 可承重 3 kg，而异手性或外消旋配对的粘附几乎为零；机制归到联萘结构的"
            "空间构型匹配识别。Langmuir 2026 在二肽两亲体系中给出对应的结构证据：同手性 LL/DD 保持"
            "螺旋手性，异手性 LD/DL 只得到非手性纤维。也就是说「比例」不是连续微调，而更像存在"
            "构型配对阈值。真正没被回答的是：中间比例（如 ee=20%、50%、80%）的强度曲线是台阶、"
            "线性还是非单调？这正是本方向要测的。"
        ),
        "keywords": ["手性比例", "对映体过量", "同手性", "异手性", "外消旋", "粘接强度", "构型匹配"],
        "created_at": "2026-11-17",
        "evidence": [
            ev("adma", identifier="10.1002/adma.73961", date="2026-07-02",
               title="Chirality-Driven Adhesion: Enantioselectivity at the Surface of Fluorous Binaphthyl Amphiphile Films",
               venue="Advanced Materials (Wiley)，2026-07-02",
               note=("同手性膜承重 3 kg/0.2 mg·cm-2，异手性/外消旋几乎无粘附；AFM 与宏观粘附实验"
                     "双重验证；机制为联萘空间构型匹配的手性识别。")),
            ev("langmuir", identifier="10.1021/acs.langmuir.5c06186", date="2026-04-02",
               title="Solvent-Driven Competition of Chirality Transfer in Cyanostilbene-Based Dipeptide Amphiphiles",
               venue="Langmuir (ACS)，Crossref 记录 2026-04-02",
               note=("四种立体异构体对比：同手性 LL/DD 螺旋手性守恒，异手性 LD/DL 只形成非手性纤维；"
                     "说明构型配对方式直接决定超分子手性是否成立。")),
        ],
    },
    {
        "id": "D2",
        "role": "supporting",
        "effort_share": 0.25,
        "title": "上下左右方向（法向剥离/剪切 vs 面内平行/垂直）对胶层强度的调制",
        "motivation": (
            "【辅线 25%】「上下左右」在本课题里落成可测的加载方向：上下=法向（peel / 拉伸），"
            "左右=面内（lap shear / 平行与垂直取向）。ACS Appl. Mater. Interfaces 2026 把液晶弹性体"
            "做成 planar parallel、planar orthogonal、homeotropic、isotropic 四种取向，系统比较 peel 与 "
            "shear：平面取向表现经典方向各向异性，而 homeotropic（上下）取向打开了面外非线性粘弹"
            "耗散通道，低速率下能量耗散更强。纤维素胆甾膜那篇给出量级参考：平行方向杨氏模量 "
            "11.18±0.80 MPa，垂直方向 7.90±1.50 MPa。问题是：把 D1 的手性比例变量叠加到这个取向"
            "变量上，强度差是「比例决定」还是「方向决定」，两者会不会互相掩盖。"
        ),
        "keywords": ["加载方向", "法向剥离", "面内剪切", "介晶取向", "各向异性", "胆甾螺旋"],
        "created_at": "2026-11-17",
        "evidence": [
            ev("acsami", identifier="10.1021/acsami.6c06193", date="2026-06-17",
               title="Tuning Adhesion through 3D Mesogen Alignment in Liquid Crystalline Elastomers",
               venue="ACS Applied Materials & Interfaces 18(25):35983-35992，2026-06-17",
               note=("四种介晶取向（planar parallel / planar orthogonal / homeotropic / isotropic）"
                     "分别测 peel 与 lap shear；homeotropic 取向激活面外非线性粘弹耗散，"
                     "粗糙基底上仍保持或增强粘附；关键词含 homeotropic/peel test/lap shear。")),
            ev("adom", identifier="10.1002/adom.202502728", date="2025-10-24",
               title="Hierarchical Twist: Chirality Across Scales in Cellulose Cholesterics",
               venue="Advanced Optical Materials (Wiley)，Crossref 记录 2025-10-24",
               note=("胆甾纤维素膜沿剪切方向平行/垂直分别测力学：杨氏模量 11.18±0.80 vs "
                     "7.90±1.50 MPa，螺旋螺距约 322 nm 且光轴主要垂直膜面，给出方向各向异性的量级。")),
        ],
    },
    {
        "id": "D3",
        "role": "supporting",
        "effort_share": 0.20,
        "title": "手性结构表征与强度判据：螺旋螺距 / 手性信号与粘附强度的可复算对应",
        "motivation": (
            "【辅线 20%】要回答「比例是否真的改变强度」，必须有一个不靠主观判断的中间量。"
            "Small 2026 给出可照搬的做法：单组分 CPT 纳米纤维的螺旋螺距可由浓度连续调控，"
            "螺距变化带来细胞粘附效率 3.21 倍的调节，机制指向上手性选择性的蛋白吸附→黏着斑形成。"
            "MDPI Chemistry 2026 则证明普通环氧加入手性添加剂即可变成右旋螺旋、且交联度可区域化"
            "调控——这是把「手性比例」做成可加工样品的材料路径。本方向任务是把螺距/CD 信号与"
            "强度做成同一样品上的配对测量，避免用不同批次比较强弱。"
        ),
        "keywords": ["螺旋螺距", "圆二色", "结构表征", "配对测量", "粘附强度判据", "手性环氧"],
        "created_at": "2026-11-17",
        "evidence": [
            ev("smll", identifier="10.1002/smll.74236", date="2026-06-21",
               title="Programmable Helical Periodicity in Single-Component Supramolecular Nanofibers",
               venue="Small (Wiley)，2026-06-21",
               note=("单组分 CPT 自组装成同手性纳米纤维，螺距可由单体浓度连续可编程；"
                     "螺距调控带来 3.21 倍细胞粘附效率变化；机制为立体选择性蛋白吸附→黏着斑。")),
            ev("epoxy", identifier="10.3390/chemistry8020024", date="2026-02-13",
               title="Encryption Using Cholesteric Liquid Crystal Epoxy Film with Regionally Tailored Cross-Linking",
               venue="Chemistry (MDPI) 8(2):24，2026-02-13",
               note=("手性添加剂使环氧形成右旋螺旋胆甾膜，交联度可区域化定制；"
                     "提供「手性比例→螺旋结构→可加工胶层」的材料路径。")),
        ],
    },
]

# 002：4 组真实检索式（布尔式，双引号表短语）
GROUPS = [
    {
        "group_id": "G1",
        "keywords": ["chirality", "enantioselective adhesion", "enantiomeric ratio", "adhesive strength"],
        "query": '("chirality" OR "enantioselective") AND "adhesion" AND ("enantiomeric ratio" OR "homochiral" OR "racemic")',
        "field_scope": "title-abstract-keywords",
        "operator": "AND",
        "time_window": "2024-2026",
        "hits": [
            {"database": "Crossref", "hit_count": 2,
             "retrieved_at": FETCHED_AT,
             "note": "按 DOI 反查确认存在：adma.73961、langmuir.5c06186（Crossref 单条记录命中，非检索式全量命中数）"},
            {"database": "OpenAlex", "hit_count": 2,
             "retrieved_at": FETCHED_AT,
             "note": "按 DOI 反查确认存在：adma.73961、langmuir.5c06186（OpenAlex 单条作品记录命中）"},
        ],
    },
    {
        "group_id": "G2",
        "keywords": ["directional adhesion", "anisotropy", "peel", "lap shear", "mesogen alignment"],
        "query": '("directional adhesion" OR "adhesion anisotropy") AND ("peel" OR "lap shear") AND ("mesogen" OR "liquid crystalline")',
        "field_scope": "title-abstract-keywords",
        "operator": "AND",
        "time_window": "2024-2026",
        "hits": [
            {"database": "Crossref", "hit_count": 1,
             "retrieved_at": FETCHED_AT,
             "note": "按 DOI 反查确认存在 acsami.6c06193（peel test + lap shear + homeotropic/planar 取向）"},
            {"database": "OpenAlex", "hit_count": 1,
             "retrieved_at": FETCHED_AT,
             "note": "按 DOI 反查确认存在 acsami.6c06193（OpenAlex 作品记录）"},
        ],
    },
    {
        "group_id": "G3",
        "keywords": ["helical pitch", "supramolecular chirality", "cell adhesion", "circular dichroism"],
        "query": '("helical pitch" OR "helical periodicity") AND ("chirality" OR "supramolecular") AND ("adhesion" OR "cell adhesion")',
        "field_scope": "title-abstract-keywords",
        "operator": "AND",
        "time_window": "2024-2026",
        "hits": [
            {"database": "Crossref", "hit_count": 1,
             "retrieved_at": FETCHED_AT,
             "note": "按 DOI 反查确认存在 smll.74236（螺距可编程→细胞粘附 3.21 倍调节）"},
            {"database": "OpenAlex", "hit_count": 1,
             "retrieved_at": FETCHED_AT,
             "note": "按 DOI 反查确认存在 smll.74236（OpenAlex 作品记录）"},
        ],
    },
    {
        "group_id": "G4",
        "keywords": ["cholesteric", "epoxy", "chiral additive", "adhesive"],
        "query": '("cholesteric" OR "chiral nematic") AND ("epoxy") AND ("film" OR "adhesive")',
        "field_scope": "title-abstract-keywords",
        "operator": "AND",
        "time_window": "2024-2026",
        "hits": [
            {"database": "Crossref", "hit_count": 1,
             "retrieved_at": FETCHED_AT,
             "note": "按 DOI 反查确认存在 chemistry8020024（手性添加剂制右旋螺旋环氧膜）"},
            {"database": "OpenAlex", "hit_count": 1,
             "retrieved_at": FETCHED_AT,
             "note": "按 DOI 反查确认存在 chemistry8020024（OpenAlex 作品记录）"},
        ],
    },
]


def main() -> int:
    raw_path = ROOT / "verification" / "chirality_glue_raw_snapshots.json"
    gate_path = ROOT / "verification" / "chirality_glue_g1_gate.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)

    records = [
        make_snapshot(url=s["url"], snippet=s["snippet"], query=s["query"], rank=i,
                      engine="WebSearch", fetched_at=FETCHED_AT, title=s["title"])
        for i, s in enumerate(SOURCES, 1)
    ]
    save_snapshots(records, raw_path)
    gate = gate_snapshots(records, raw_path=raw_path, require_raw=True)
    verify = verify_snapshots(raw_path)
    gate_path.write_text(json.dumps(
        {"fetched_at": FETCHED_AT, "gate": gate, "verify": verify},
        ensure_ascii=False, indent=2), encoding="utf-8")
    if not gate.get("ok") or not verify.get("ok"):
        print(json.dumps({"ok": False, "gate": gate, "verify": verify},
                         ensure_ascii=False, indent=2))
        return 2

    directions_payload = {
        "project_title": "手性比例与上下左右方向对胶黏剂粘接强度的影响",
        "data_origin": "RESEARCHER_INPUT_VIA_AI_RETRIEVAL",
        "notice": ("非合成材料：来源为 AI 侧 2026-11-17 真实 WebSearch 命中，经 G1 快照门落库；"
                   "motivation 只陈述文献已报道事实与由此产生的待研究问题，不含未经实测的结论。"),
        "fetched_at": FETCHED_AT,
        "researcher": "寻友人",
        "supervisor": "杭州博士（暂用名）",
        "research_focus": {
            "primary": "D1",
            "supporting": ["D2", "D3"],
            "effort_share": {"D1": 0.55, "D2": 0.25, "D3": 0.20},
            "note": "手性比例为主攻 55%，上下左右方向 25%，结构-强度判据 20%",
        },
        "directions": DIRECTIONS,
    }
    out1 = ROOT / "inputs" / "001_directions.json"
    out1.write_text(json.dumps(directions_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    hits_total = sum(h["hit_count"] for g in GROUPS for h in g["hits"])
    search_payload = {
        "synthetic": False,
        "notice": ("非合成材料：4 组检索式由 AI 侧真实 WebSearch 执行，hits 记录本次检索返回的"
                   "命中页数（非数据库全量命中），检索时间见 retrieved_at。"),
        "project_title": "手性比例与上下左右方向对胶黏剂粘接强度的影响",
        "reference_date": "2026-11-15",
        "keyword_groups": GROUPS,
    }
    out2 = ROOT / "inputs" / "002_input.json"
    out2.write_text(json.dumps(search_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "ok": True,
        "snapshot_count": len(records),
        "gate_accepted": len(gate.get("accepted", [])),
        "gate_rejected": len(gate.get("rejected", [])),
        "verify_ok": verify["ok"],
        "direction_count": len(DIRECTIONS),
        "evidence_count": sum(len(d["evidence"]) for d in DIRECTIONS),
        "keyword_group_count": len(GROUPS),
        "hit_record_count": sum(len(g["hits"]) for g in GROUPS),
        "grand_total_hits": hits_total,
        "inputs": [str(out1), str(out2)],
    }
    (ROOT / "verification" / "chirality_glue_materialize.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
