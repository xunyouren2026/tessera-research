# -*- coding: utf-8 -*-
"""004 重做（新课题：手性胶水）：精读矩阵真实材料整理。

职责边界
  * 不联网：12 篇的 title / abstract 全部取自 verification/glue_pool.json
    （OpenAlex works API 返回、abstract_inverted_index 还原的真实摘要）。
  * 不生成步骤正文。只做：摘要原文 -> 逐字定位局限引句 -> G1 落库 -> inputs/004_input.json。
  * 004 硬要求「局限列来自原文而非推测」：每行 limitation 绑定一条 quote，
    quote 必须是 fulltext_excerpt 的**逐字连续子串**。
    做法：给一个 quote_key 片段，程序在摘要中定位包含它的整句并整体作为 quote，
    避免人工转写引入字符差异（如 U+2010 连字符）。
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_agent.sources.snapshot import (  # noqa: E402
    gate_snapshots, make_snapshot, save_snapshots, verify_snapshots,
)

POOL = ROOT / "verification" / "glue_pool.json"
FETCHED_AT = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

# 每行：doi, quote_key（用于逐字定位局限句）, 四列文本
ROWS = [
    {
        "doi": "10.1002/adma.73961",
        "quote_key": "yet their facile fabrication remains challenging",
        "question": "分子手性能否被放大成宏观粘附选择性？同手性膜与异手性/外消旋配对的粘附差多大？",
        "method": "以轴手性氟代烷基两亲分子滴涂成自支撑手性膜，做宏观承重粘附实验与 AFM 力谱，并用氟溶剂调控分子取向。",
        "conclusion": "同手性膜可承重 3 kg/0.2 mg·cm⁻²，异手性或外消旋配对几乎无粘附；联萘基元通过空间构型匹配完成手性识别。",
        "limitation": "手性膜要同时做到形貌均匀、手性可调，其简便制备仍然困难。",
    },
    {
        "doi": "10.1021/acs.langmuir.5c06186",
        "quote_key": "the chirality transfer and amplification from molecular to supramolecular assemblies remain poorly understood",
        "question": "多手性环境下超分子手性如何传递与放大？分子手性又如何影响其上的细胞粘附？",
        "method": "合成四种立体异构二肽两亲分子（L/D-Ala 与 L/D-Glu 组合），用圆二色光谱比较不同溶剂极性下的自组装手性。",
        "conclusion": "极性介质中 Ala 构型主导手性，非极性中 Glu 主导；同手性 LL/DD 螺旋手性守恒，异手性 LD/DL 只形成非手性纤维；左旋 LL 比右旋 DD 更促进增殖。",
        "limitation": "从分子到手性超分子组装体的手性传递与放大仍认识不足，多手性体系尤其如此。",
    },
    {
        "doi": "10.1002/smll.74236",
        "quote_key": "achieving a continuous range of helical pitches, remains a formidable challenge",
        "question": "螺旋螺距能否做成连续可编程，并用螺距来调控粘附效率？",
        "method": "单组分喜树碱(CPT)自组装成同手性纳米纤维，以单体浓度调控螺距，用 g_abs 与细胞粘附实验表征。",
        "conclusion": "螺距可连续可编程，g_abs 最高达 0.12，螺距变化带来 3.21 倍细胞粘附效率调节；机制为立体选择性蛋白吸附进而引导黏着斑形成。",
        "limitation": "获得连续区间的螺旋螺距此前是难题，常规多组分体系受化学异质性与可预测性差的限制。",
    },
    {
        "doi": "10.1021/acsami.4c21021",
        "quote_key": "remains a challenge in artificial systems, limiting the biological function development of chiral materials",
        "question": "手性分子（尤其同手性分子）的自分类能否在人工体系中实现，并提升细胞粘附？",
        "method": "用两个 L-苯丙氨酸衍生物 LPPF 与 LPFA 共组装成自分类纤维水凝胶，比较单组分与自分类体系的纤维形貌、纤连蛋白吸附、软骨分化与小鼠骨关节炎模型。",
        "conclusion": "自分类水凝胶的两类纤维螺旋取向与直径不同，细胞粘附与增殖优于单组分体系，归因于促进纤连蛋白吸附；并上调 SOX9/ACAN/COL2 促进软骨分化。",
        "limitation": "手性分子特别是同手性分子的自分类在人工体系中仍是挑战，这限制了手性材料生物学功能的开发。",
    },
    {
        "doi": "10.1021/acs.nanolett.5c02173",
        "quote_key": "yet remains exceedingly challenging",
        "question": "能否用胶体超分子交联剂把寡肽物理缩合成全水下胶黏剂？",
        "method": "胆固醇酸衍生物(CADs)自组装成表面富羧基的纳米纤维作多价交联剂，在水相中绑定阳离子寡肽；测不同基材的粘接强度与 PBS 浸泡 7 天后的保持率。",
        "conclusion": "水下粘接强度随基材在 186.7 至 11.6 kPa 之间变化，PBS 浸泡 7 天后剪切强度保持 >50%；调 CAD 疏水性或肽序列可调控粘附。",
        "limitation": "可稳健制备寡肽基水下胶黏剂的策略此前极为困难。",
    },
    {
        "doi": "10.1038/s41467-026-78264-8",
        "quote_key": "with controlled scroll chirality and direction remains challenging",
        "question": "能否用可调粘附胶带做应变工程，得到高密度且螺旋手性与方向可控的石墨烯纳米卷？",
        "method": "用紫外光可调粘附胶带对石墨烯施加拉伸应变，脱粘释放应变使石墨烯卷曲成纳米卷；以拉伸方向控制螺旋角。",
        "conclusion": "得到密度约 380 卷/mm、长度 90 μm 的纳米卷；拉伸方向可控制卷曲角即手性角；可插层金属氯化物提升电导。",
        "limitation": "高密度且螺旋手性与方向可控的纳米卷制备此前仍是难题。",
    },
    {
        "doi": "10.1021/acsabm.6c00819",
        "quote_key": "yet their performance is often limited by rigid polymer conformations",
        "question": "能否用单螺旋构象的多糖水凝胶同时获得高组织粘附与可注射性？",
        "method": "在多巴胺接枝的 curdlan(Cur-DA)上用 EGDE 交联并在碱性条件下于 C6 位选择性接枝，借 UV-Vis、FTIR、固体核磁、XRD、圆二色与 XPS 表征构象。",
        "conclusion": "构象由天然三螺旋转为更柔顺的单螺旋，配合儿茶酚官能化后同时具备强组织粘附、可注射与自愈合能力。",
        "limitation": "多糖基水凝胶的组织粘附等性能常受刚性聚合物构象与界面相互作用不足的限制。",
    },
    {
        "doi": "10.1038/s42005-025-02362-0",
        "quote_key": "whether such chirality can persist into the arrested state remain unclear",
        "question": "旋转活性如何影响凝胶化？早期出现的手性会不会保留到动力学停滞态？",
        "method": "对受限在准二维单层、低雷诺数下的粘性自旋转子做大规模流体力学模拟。",
        "conclusion": "旋转子凝胶化路径不同于被动胶体粗化，早期聚集体出现结构手性，但动力学停滞时手性消失，终态近似常规胶体凝胶，未见奇弹性响应；模量与凝胶时间可由旋转活性调节。",
        "limitation": "旋转活性如何影响凝胶化、以及这种手性能否持续到停滞态，此前并不清楚，本文给出的答案是手性在停滞时消失。",
    },
    {
        "doi": "10.1021/jacs.6c18274",
        "quote_key": "yet their adhesive performance still requires substantial enhancement",
        "question": "交替序列与手性单体选择如何影响生物可降解聚酯的粘附性能？",
        "method": "用 BINOL 衍生轴手性催化剂实现 S,S-二乙基乙交酯与 R-β-丁内酯的立体专一交替共聚，并考察交替序列对粘附的影响。",
        "conclusion": "交替概率达 0.96，交替序列被证明对粘附性能有影响，为可降解聚酯胶黏剂提供序列层面的调控手段。",
        "limitation": "可生物降解聚酯的粘附性能仍需大幅提升才能满足实际需求，且两类单体的交替共聚本身也是挑战。",
    },
    {
        "doi": "10.1002/anie.202522375",
        "quote_key": "the ambiguous link between molecular chirality and mesostructured chirality persists",
        "question": "分子手性如何传递为介观手性，并进一步调控细胞行为？",
        "method": "肽两亲分子与硅烷共组装成左旋扭曲纳米带，测形貌与螺距，并用理论计算考察堆叠机制。",
        "conclusion": "具分子手性的肽两亲分子单独组装成非手性结构，与硅烷共组装后形成螺距约 340 nm 的左旋扭曲纳米带并抑制肿瘤细胞活性；硅烷交联时朝向手性中心的纵向堆叠力实现手性传递，理论计算显示表面积减少 35%。",
        "limitation": "分子手性与介观结构手性之间的联系仍然含糊不清。",
    },
    {
        "doi": "10.3390/polym17192667",
        "quote_key": "the adhesion of the coating to the substrate remain recognized challenges",
        "question": "手性碳点能否从 PLGA 涂层中实现 pH 响应释放，同时保证涂层与基材的粘附？",
        "method": "把两种不同官能化的手性碳点掺入可降解 PLGA 涂层并涂覆钛合金，考察一个月内的刺激响应释放与涂层粘附。",
        "conclusion": "实现了最长约一个月的 pH 刺激响应中期可控释放，手性碳点的杀菌作用被归因于其手性。",
        "limitation": "最初几天活性分子的可控释放以及涂层对基材的粘附，仍是公认未解的难题。",
    },
    {
        "doi": "10.1002/adfm.202419610",
        "quote_key": "few reviews provide a comprehensive examination",
        "question": "手性生物材料通过哪些制备手段与机制调控细胞命运？",
        "method": "综述手性分子、表面图案化与自组装等制备技术，并梳理手性材料影响粘附受体、胞内信号与基因表达的机制。",
        "conclusion": "手性生物材料可引导干细胞分化并增强组织特异性功能，是再生医学中调控细胞命运的可行路径。",
        "limitation": "此前少有综述系统梳理手性生物材料的最新进展及其在细胞命运调控中的应用，本文正是为补这一空白。",
    },
]


def _sentence_with(abstract: str, key: str) -> str:
    """在摘要中定位包含 key 的整句，返回该句原文（空白已折叠）。"""
    flat = " ".join(abstract.split())
    for sent in re.split(r"(?<=[.!?])\s+", flat):
        if key.lower() in sent.lower():
            return sent.strip()
    raise KeyError(key)


# 能合法拿到开放全文的篇目：改用 PMC 开放获取页的正文段落做摘录。
# 只收录确实抓到并缓存成功的两篇；其余 10 篇付不起（Wiley/ACS 直链 403、Unpaywall 判为 closed），
# 如实保留摘要级，不假装成全文。
FULLTEXT = {
    "10.1002/smll.74236": {
        "pmcid": "PMC13450303",
        "section": "1. Introduction",
        "paragraph": 2,
        "page": "p.2",
        "start_key": "Despite these advances",
        "end_key": "[ 55 ].",
        "limitation": (
            "现有手性材料平台多依赖多组分体系与复杂合成路线，常带来结构不均一与光学不对称度偏小；"
            "这种结构与组分上的复杂性引入显著混杂变量，使得螺距/手性等具体手性参数与所观测响应之间"
            "无法建立无歧义关联。"
        ),
    },
    "10.1038/s41467-026-78264-8": {
        "pmcid": "PMC13687067",
        "section": "Introduction",
        "paragraph": 3,
        "page": "p.2",
        "start_key": "However, the density of GNSs",
        "end_key": "generally random.",
        "limitation": (
            "此前两类制备路线的共同短板是纳米卷密度低、卷曲方向随机，"
            "因此手性角与取向无法作为独立变量被控制。"
        ),
    },
}


def _pmc_section(pmcid: str, section: str, paragraph: int) -> str:
    """从缓存的 PMC 结构化全文里取指定章节的第 paragraph 段（1 起）。"""
    path = ROOT / "verification" / "pmc_html" / f"{pmcid}.sections.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    for sec in doc["sections"]:
        if sec["section"].strip() == section:
            paras = sec["paragraphs"]
            if 1 <= paragraph <= len(paras):
                return " ".join(paras[paragraph - 1].split())
    raise KeyError(f"{pmcid} {section} #{paragraph}")


def _span(paragraph: str, start_key: str, end_key: str) -> str:
    """在段落里截取 [start_key, end_key] 之间的连续原文，作为逐字引句。"""
    start = paragraph.find(start_key)
    if start < 0:
        raise KeyError(start_key)
    stop = paragraph.find(end_key, start)
    if stop < 0:
        raise KeyError(end_key)
    return paragraph[start:stop + len(end_key)]


def main() -> int:
    pool = json.loads(POOL.read_text(encoding="utf-8"))
    by_doi = {it["doi"]: it for it in pool["items"]}

    rows, failures = [], []
    for spec in ROWS:
        it = by_doi.get(spec["doi"])
        if not it:
            failures.append({"doi": spec["doi"], "error": "not_in_pool"})
            continue
        excerpt = " ".join(it["abstract"].split())
        try:
            quote = _sentence_with(excerpt, spec["quote_key"])
        except KeyError:
            failures.append({"doi": spec["doi"], "error": "quote_key_not_found"})
            continue
        if quote.lower() not in excerpt.lower():
            failures.append({"doi": spec["doi"], "error": "quote_not_in_excerpt"})
            continue
        rows.append({
            "paper_id": f"P{len(rows) + 1:02d}",
            "title": it["title"],
            "doi": spec["doi"],
            "year": int(it["year"]) if it["year"] else 0,
            "venue": it["venue"] or "（OpenAlex 未标注来源）",
            "question": spec["question"],
            "method": spec["method"],
            "conclusion": spec["conclusion"],
            "limitation": spec["limitation"],
            "source": {"page": "p.1", "section": "Abstract", "paragraph": 1,
                       "quote": quote},
            "fulltext_excerpt": excerpt,
        })

        full = FULLTEXT.get(spec["doi"])
        if full:
            try:
                para = _pmc_section(full["pmcid"], full["section"],
                                    full["paragraph"])
                ft_quote = _span(para, full["start_key"], full["end_key"])
            except KeyError as exc:
                failures.append({"doi": spec["doi"],
                                 "error": f"fulltext_locator_failed:{exc}"})
                continue
            if ft_quote not in para:
                failures.append({"doi": spec["doi"],
                                 "error": "fulltext_quote_not_in_paragraph"})
                continue
            rows[-1].update({
                "limitation": full["limitation"],
                "source": {"page": full["page"], "section": full["section"],
                           "paragraph": full["paragraph"], "quote": ft_quote},
                "fulltext_excerpt": f"FULL TEXT <{full['section']}> {para}",
            })

    if failures:
        print(json.dumps({"ok": False, "failures": failures}, ensure_ascii=False, indent=2))
        return 2

    raw_path = ROOT / "verification" / "glue_004_raw_snapshots.json"
    gate_path = ROOT / "verification" / "glue_004_g1_gate.json"
    records = [
        make_snapshot(url=f"https://doi.org/{r['doi']}", snippet=r["fulltext_excerpt"],
                      query="chiral adhesion deep read", rank=i, engine="OpenAlex",
                      fetched_at=FETCHED_AT, title=r["title"])
        for i, r in enumerate(rows, 1)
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
        return 3

    payload = {
        "synthetic": False,
        "notice": (
            "非合成材料：12 篇题名与 fulltext_excerpt 取自 OpenAlex works API 返回并经 "
            "abstract_inverted_index 还原的真实摘要；limitation 只复述 source.quote 已明说的限制，"
            "且 quote 由程序在摘录中按关键片段定位整段取得，保证是 excerpt 的逐字连续子串。"
            "证据分档如实标注：2 篇（P03、P06）的摘录取自 PMC 开放获取正文页的对应段落"
            "（excerpt 以 FULL TEXT <章节> 开头，section 为真实章节名，paragraph 为该章节内段序）；"
            "其余 10 篇只能取到摘要（section 标注为 Abstract）。原因是这 10 篇经 Unpaywall 与 "
            "OpenAlex 双查均为 closed，出版方 PDF 直链返回 403，本次未获得合法全文，"
            "不以推测补足。"
        ),
        "project_title": "手性比例与上下左右方向对胶黏剂粘接强度的影响",
        "reading_protocol": (
            "按 D1 主攻精读手性-粘附体系：手性比例/构型配对的决定作用（P01、P02、P04、P09、P12）、"
            "方向与应变控制（P06）、结构与强度判据（P03、P10）、粘附体系性能瓶颈（P05、P07、P08、P11）；"
            "每篇四列提取，局限必须绑定原文逐字引句。"
        ),
        "reference_date": "2026-11-15",
        "papers": rows,
    }
    out = ROOT / "inputs" / "004_input.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 用 004 模块自身装载并复算溯源绑定
    from research_agent.core import context_for  # noqa: PLC0415
    sys.path.insert(0, str(ROOT / "004_deep_read_matrix"))
    import s004_deep_read_matrix as m4  # noqa: PLC0415

    ctx = context_for(4, mode="real")
    cfg = m4.effective_config(ctx)
    matrix = m4.load_read_matrix(ctx, cfg)
    m4.validate_matrix_schema(matrix)
    verified = 0
    for row in matrix.all_rows:
        ok, score, comps, overlap = m4.bind_limitation_source(row)
        verified += 1 if ok else 0
    errors = [i for i in matrix.issues if i.severity == "error"]
    summary = {
        "ok": verified == len(matrix.all_rows) and not errors,
        "papers": len(rows),
        "snapshot_count": len(records),
        "gate_accepted": len(gate.get("accepted", [])),
        "gate_rejected": len(gate.get("rejected", [])),
        "verify_ok": verify["ok"],
        "limitation_verified": verified,
        "rows": len(matrix.all_rows),
        "schema_errors": len(errors),
        "input_path": str(out),
    }
    (ROOT / "verification" / "glue_004_materialize.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["ok"] else 4


if __name__ == "__main__":
    raise SystemExit(main())
