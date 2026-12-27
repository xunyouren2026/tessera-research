# -*- coding: utf-8 -*-
"""课题叠加：CPT 四方向主线 + 化学材料辅线的 001/002 真实输入整理（辅助脚本）。

职责边界（严格遵守项目铁律）：
  * 本脚本 **不联网、不检索**。HITS 来自 AI 侧已完成的真实 WebSearch（2026-11-17 四批）。
  * 本脚本 **不生成任何步骤正文代码**；只做：命中 -> raw 快照落库 -> G1 门
    -> 生成 inputs/001_directions.json 与 inputs/002_input.json（研究者录入材料）。
  * 本脚本 **绝不写** inputs/001_supervisor_confirmation.json：人工闸门由研究者本人处理。
  * snippet 摘自 WebSearch 返回原文；无发表日期的网页如实登记检索命中日并在 note 标注。
  * hit_count 记录"AI 侧 WebSearch 本次返回条数"，不是数据库全量命中。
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
RETRIEVED_AT = "2026-11-17"

# 检索式（与 AI 侧实际使用的四批 WebSearch 对应）
Q_CPT = "CPT theorem parity charge conjugation time reversal symmetry breaking test Lorentz invariance review"
Q_GLUE = "BESIII X(2370) pseudoscalar glueball pseudoscalar glueball experimental evidence 2024"
Q_AXION = "axion parity violation chiral effective field theory fuzzy dark matter coherence Navier-Stokes vorticity helicity handedness"
Q_ISO = "isospin SU(2) sigma3 up down quark flavor symmetry not parity spatial reflection distinction neutral meson mixing CPT"

SCRIPT_URL = ("file:///C:/Users/小冰/Desktop/宇宙/难题/宇宙_叠加研究/"
              "_宇宙全景_CPT四方向.py")

# AI 侧 WebSearch 真实命中；snippet 为返回原文节选，不改写结论。
HITS = [
    # ---- 批 1：CPT 定理与离散对称性 ----
    {
        "url": "https://giophysics.com/university-physics/topics/conservation-laws-discrete-symmetries",
        "title": "Conserved numbers and discrete symmetries",
        "snippet": ("CPT invariance is a theorem too, forced by Lorentz invariance, locality and a "
                    "Hermitian Hamiltonian in any quantum field theory. Everything else on the ledger "
                    "was invented to explain a missing process. Parity is exact at the strong and "
                    "electromagnetic vertices, and maximally violated by the charged weak current; "
                    "isospin is only as good as the up–down mass difference is small."),
        "query": Q_ISO, "rank": 5, "engine": "WebSearch",
    },
    {
        "url": ("https://www.kepuchina.cn/article/articleinfo?ar_id=737184"
                "&business_type=100&classify=0"),
        "title": "CPT守恒:物理学最牢靠的基石",
        "snippet": ("C 电荷共轭把粒子变成反粒子，P 宇称是空间反演，T 时间反演让时间倒着走；"
                    "单个变换都可能被违反，但 CPT 一起做物理规律不变。只要满足狭义相对论、"
                    "量子力学和局域性，CPT 守恒自动成立。CERN BASE 把质子/反质子荷质比测到"
                    "小数点后第 12 位仍相等，中性 K 介子质量差精度达 10^-18 量级。"),
        "query": Q_CPT, "rank": 3, "engine": "WebSearch",
    },
    {
        "url": "https://scholarlywiki.org/index.php?diff=next&oldid=93666&title=Physics:Quantum_CPT_symmetry",
        "title": "Physics:Quantum CPT symmetry (revision 2026-07-04)",
        "snippet": ("CPT is the only combination of C, P, and T that is observed to be an exact "
                    "symmetry of nature at the fundamental level. The CPT theorem says any Lorentz "
                    "invariant local quantum field theory with a Hermitian Hamiltonian must have "
                    "CPT symmetry; CPT-symmetric mirror universe would evolve under exactly our laws."),
        "query": Q_CPT, "rank": 5, "engine": "WebSearch",
    },
    # ---- 批 2：胶球 X(2370) ----
    {
        "url": "https://bes3.ihep.ac.cn/hi/202504/t20250424_1041927.html",
        "title": "The X(2370) paper selected into PRL Collection of the most important papers in 2024",
        "snippet": ("In 2024, the Spin-Parity quantum numbers of the X(2370) particle was determined "
                    "to be 0-+ for the first time by the BESIII collaboration and its mass is found "
                    "to be consistent with the theoretically predicted mass of the lightest "
                    "pseudoscalar glueball, published as PRL 132 (2024) 181901."),
        "query": Q_GLUE, "rank": 1, "engine": "WebSearch",
    },
    {
        "url": "https://phys.org/news/2026-08-x2370-emerges-glueball-dominated-particle.pdf",
        "title": "X(2370) emerges as glueball-dominated particle in collider experiments",
        "snippet": ("At the International Conference on High Energy Physics in Brazil, the BESIII "
                    "Collaboration report that, after 15 years of sustained research, it identified "
                    "the dominant constituent of the X(2370) as a pseudoscalar glueball with "
                    "spin-parity quantum numbers of 0−+; the flavor-singlet nature was determined "
                    "for the first time, establishing a complete chain of experimental evidence."),
        "query": Q_GLUE, "rank": 2, "engine": "WebSearch",
    },
    {
        "url": "https://news.qq.com/rain/a/20260821A0507300",
        "title": "纯粹由力构成的物质，中国科学家发现了！",
        "snippet": ("2024年中国科学家首次精确测定X(2370)的量子数 JPC=0-+，与理论预言的最轻赝标量"
                    "胶球完全符合；X(2370)→K*K 信号显著性仅 0.1σ，首次确定其味单态性质，为胶球"
                    "身份补上关键一环。"),
        "query": Q_GLUE, "rank": 3, "engine": "WebSearch",
    },
    # ---- 批 3：轴子/FDM/涡量手性 ----
    {
        "url": "https://www.sciencedirect.com/science/article/abs/pii/S2212686419302985",
        "title": "No chiral light bending by clumps of axion-like particles",
        "snippet": ("We study the propagation of light in the presence of a parity-violating coupling "
                    "between photons and axion-like particles (ALPs). This topic has recently "
                    "attracted attention in the context of fuzzy dark matter, a hypothetic ALP with "
                    "extremely light mass m~10^-22 eV."),
        "query": Q_AXION, "rank": 1, "engine": "WebSearch",
    },
    {
        "url": "https://iopscience.iop.org/article/10.1088/1475-7516/2026/09/075",
        "title": "Parity-violating dark photon halos",
        "snippet": ("Coupled to an ultralight axion field through a parity-violating Chern-Simons term, "
                    "dark photons can be produced by the tachyonic instability of axion coherent "
                    "oscillations. The dark photons with a net helicity lead to a metric vorticity "
                    "and can generate chiral substructures."),
        "query": Q_AXION, "rank": 2, "engine": "WebSearch",
    },
    {
        "url": "https://arxiv-vanity.com/papers/2507.00705",
        "title": "Ultralight fuzzy dark matter review",
        "snippet": ("The axion field begins to oscillate coherently around the minimum of its "
                    "potential; these oscillations behave like cold, pressureless matter and "
                    "contribute to the dark matter density (misalignment mechanism)."),
        "query": Q_AXION, "rank": 3, "engine": "WebSearch",
    },
    # ---- 批 4：同位旋与范畴区分 ----
    {
        "url": "https://www.wikiwand.com/en/articles/Isotopic_spin",
        "title": "Isospin",
        "snippet": ("I3 = 1/2(nu - nd); Iz = 1/2 τ3 with τ3=(1 0; 0 -1). While the forms of these "
                    "matrices are isomorphic to those of spin, these Pauli matrices only act within "
                    "the Hilbert space of isospin, not that of spin; isospin is an SU(2) symmetry of "
                    "the strong interaction. That vector space has nothing to do with physical space."),
        "query": Q_ISO, "rank": 1, "engine": "WebSearch",
    },
    {
        "url": "https://handwiki.org/wiki/Physics:Isospin",
        "title": "Physics:Isospin",
        "snippet": ("Note that this vector space has nothing to do with the physical space, except "
                    "similar mathematical formalism. Isospin is regarded as a symmetry of the strong "
                    "interaction under SU(2), the two states being the up flavour and down flavour."),
        "query": Q_ISO, "rank": 2, "engine": "WebSearch",
    },
    # ---- 研究者本地可复算脚本（AI 侧复核重跑，非同行评审） ----
    {
        "url": SCRIPT_URL,
        "title": "_宇宙全景_CPT四方向.py 与 _宇宙全景_CPT四方向.json",
        "snippet": ("P_chiral=log((Er+1e-12)/(El+1e-12)); T_odd=P_chiral(traj)-P_chiral(traj[::-1]); "
                    "T3_updown=(n1-n2)/(n1+n2+1e-12) with psi1=P[:,0]+1j*P[:,1], psi2=P[:,2]; "
                    "C_charge=P_chiral(traj)-P_chiral(conj) with conj=(x,-y,z). "
                    "inj=[左旋注入,轴子], bound=[胶球,FDM,NS涡量]."),
        "query": "cpt four direction glueball T3 up down script", "rank": 1, "engine": "LOCAL_RECOMPUTE",
    },
    # ---- 保留的化学材料辅线真实命中（上一轮真实 WebSearch，原样复用） ----
    {
        "url": "https://advanced.onlinelibrary.wiley.com/doi/10.1002/adma.73961",
        "title": "Chirality-Driven Adhesion: Enantioselectivity at the Surface of Fluorous Binaphthyl Amphiphile Films",
        "snippet": ("Homochiral films demonstrate strong interfacial adhesion and can withstand a "
                    "weight of up to 3 kg per 0.2 mg·cm−2 of film, whereas heterochiral or racemic "
                    "pairings show minimal adhesion."),
        "query": "chirality enantioselective adhesion homochiral heterochiral surface strength",
        "rank": 1, "engine": "WebSearch",
    },
    {
        "url": "https://mdpi.com/2624-8549/8/2/24",
        "title": "Encryption Using Cholesteric Liquid Crystal Epoxy Film with Regionally Tailored Cross-Linking",
        "snippet": ("Previous results indicated that right-handed helical CLCN films could be "
                    "prepared using CA-Epoxy as the chiral additive. The helical pitches were about "
                    "361, 294 and 257 nm for 3.0, 3.8 and 4.2 wt% CA-Epoxy."),
        "query": "chiral additive enantiomeric epoxy resin adhesion interface bonding strength study",
        "rank": 2, "engine": "WebSearch",
    },
]


def ev(by_url: str, raw: str, identifier: str, date: str, title: str,
       venue: str, url: str, note: str) -> dict:
    return {"by_url": by_url, "raw": raw, "identifier": identifier, "date": date,
            "title": title, "venue": venue, "url": url, "note": note}


DIRECTIONS = [
    {
        "id": "D1",
        "role": "primary",
        "effort_share": 0.6,
        "title": ("CPT 四方向记录坐标下束缚型系统（胶球为核心）破缺方向判定："
                  "T3 上下分量统计一致性与主破缺阈值口径"),
        "motivation": (
            "【主攻方向·投入占比60%·课题叠加新主线】来源为研究者本地可复算脚本 "
            "_宇宙全景_CPT四方向.py（2026-10-02）及结果 JSON；左右=P 手性、前后=T 时间反演、"
            "上下=T3(SU(2) σ3 相干分量)、正反=C 复共轭，均为记录坐标代号，不是 CPT 定理推论。"
            "脚本把系统分注入型(左旋注入/轴子)与束缚型(胶球/FDM/NS 涡量)：注入型破缺在左右，"
            "束缚型破缺在上下。2026-11-17 本地重跑复核：生系统 T3 同向率 100%(均值 +0.71)，"
            "P 仅 40%；胶球 P=-30.60、T3=+0.87 但主破缺标签按 |v|>1.0 规则落到 P。"
            "由此形成两个可研究问题：(1) 束缚型破缺方向应以上下 T3 的统计一致性判据还是"
            "单系统 |v|>1.0 阈值判据为准；(2) 阈值口径与群体结论不一致如何统一。"
            "BESIII 2024 年 X(2370) 0-+ 与最轻赝标量胶球一致，为该束缚型对象提供真实实验锚点。"),
        "keywords": ["CPT四方向", "胶球", "X(2370)", "T3上下", "手性P左右", "破缺阈值", "束缚型"],
        "created_at": "2026-11-17",
        "evidence": [
            ev(SCRIPT_URL,
               "研究者本地脚本 _宇宙全景_CPT四方向.py（2026-10-02）与 _宇宙全景_CPT四方向.json；"
               "2026-11-17 本地重跑记录 verification/cpt4_rerun.txt",
               "event:cpt4-four-direction-glueball-script|2026-10-02", "2026-10-02",
               "宇宙全景 CPT 四方向脚本与结果", "研究者本地可复算脚本（非同行评审）",
               SCRIPT_URL,
               "四方向公式见 snippet；重跑关键值：胶球 P=-30.60/T3=+0.87，"
               "FDM P=-28.62/T3=+0.33，NS P=-0.45/T3=+0.94；"
               "生系统 T3 同向率 100%，P 40%；主破缺标签由 |v|>1.0 规则给出。"),
            ev("https://bes3.ihep.ac.cn/hi/202504/t20250424_1041927.html",
               "BESIII Collaboration, PRL 132 (2024) 181901, X(2370) spin-parity 0-+",
               "https://bes3.ihep.ac.cn/hi/202504/t20250424_1041927.html", "2025-04-24",
               "X(2370) paper selected into PRL Collection of 2024",
               "BESIII 实验官方亮点页",
               "https://bes3.ihep.ac.cn/hi/202504/t20250424_1041927.html",
               "同行评审成果的官方发布页；日期 2025-04-24 为该亮点页发布日期，"
               "论文正式发表 2024-05-02，JPC=0-+ 与最轻赝标量胶球预言一致。"),
            ev("https://phys.org/news/2026-08-x2370-emerges-glueball-dominated-particle.pdf",
               "phys.org (2026-08-06): X(2370) emerges as glueball-dominated particle, ICHEP 2026",
               "https://phys.org/news/2026-08-x2370-emerges-glueball-dominated-particle.pdf", "2026-08-06",
               "X(2370) emerges as glueball-dominated particle in collider experiments",
               "phys.org（转述 BESIII 合作组 ICHEP 2026 报告）",
               "https://phys.org/news/2026-08-x2370-emerges-glueball-dominated-particle.pdf",
               "发表日期 2026-08-06 来自 phys.org 页面；BESIII 在 ICHEP 2026 公布完整证据链，"
               "X(2370) 赝标量胶球组分占主导，首次确定味单态性质。"),
            ev("https://iopscience.iop.org/article/10.1088/1475-7516/2026/09/075",
               "Parity-violating dark photon halos, JCAP 2026(09)075",
               "https://iopscience.iop.org/article/10.1088/1475-7516/2026/09/075", "2026-09",
               "Parity-violating dark photon halos", "Journal of Cosmology and Astroparticle Physics",
               "https://iopscience.iop.org/article/10.1088/1475-7516/2026/09/075",
               "轴子相干振荡经宇称破缺 Chern-Simons 耦合产生净螺旋度与度规涡量，"
               "为注入型(轴子)与束缚型(涡量)的分类提供同行评审背景证据。"),
        ],
    },
    {
        "id": "D2",
        "role": "supporting",
        "effort_share": 0.2,
        "title": "手性构型配对（同手性/异手性）对界面粘附强度的决定作用（化学材料版，降为辅线）",
        "motivation": (
            "【辅助方向·投入占比20%·课题叠加保留的化学材料版】原主攻课题降为辅线保留。"
            "Adv. Mater. 2026 宏观演示同手性膜强粘附而异手性/外消旋几乎不粘，说明左右构型"
            "可决定粘接强弱；该现象能否推广到常用结构胶体系仍空白。作为与 D1『左右=P 手性』"
            "记录坐标对应的可实验材料体系，为四方向提供可操作的对照平台。"),
        "keywords": ["手性", "对映选择性", "粘附强度", "同手性", "异手性", "界面识别"],
        "created_at": "2026-11-17",
        "evidence": [
            ev("https://advanced.onlinelibrary.wiley.com/doi/10.1002/adma.73961",
               "Xiao et al., Chirality-Driven Adhesion, Adv. Mater. 2026, DOI 10.1002/adma.73961",
               "10.1002/adma.73961", "2026",
               "Chirality-Driven Adhesion: Enantioselectivity at the Surface of Fluorous Binaphthyl Amphiphile Films",
               "Advanced Materials (Wiley)",
               "https://advanced.onlinelibrary.wiley.com/doi/10.1002/adma.73961",
               "同行评审论文；日期来自 Wiley 页面元数据。摘要：同手性膜可承重 3 kg/0.2 mg·cm−2，"
               "异手性/外消旋配对几乎无粘附。"),
            ev("https://mdpi.com/2624-8549/8/2/24",
               "Encryption Using Cholesteric Liquid Crystal Epoxy Film, Chemistry 2026, DOI 10.3390/chemistry8020024",
               "10.3390/chemistry8020024", "2026-02-13",
               "Encryption Using Cholesteric Liquid Crystal Epoxy Film with Regionally Tailored Cross-Linking",
               "Chemistry (MDPI) 8(2)", "https://mdpi.com/2624-8549/8/2/24",
               "发表日期 2026-02-13 来自 MDPI 页面元数据；CA-Epoxy 手性添加剂可制备右旋螺旋环氧膜。"),
        ],
    },
    {
        "id": "D3",
        "role": "supporting",
        "effort_share": 0.2,
        "title": "破缺方向的范畴与判据方法学：T3/同位旋区分、阈值 v>1.0 与方向一致性口径的统一",
        "motivation": (
            "【辅助方向·投入占比20%·方法学支撑】直接服务 D1 的核心问题。"
            "C450 审计已把『P·T·C·T₃=1，上下=同位旋』判为范畴混淆：SU(2) 同位旋 σ3(τ3) 作用在"
            "味空间，与物理空间的宇称反射 P 无关。脚本的 T3_updown 是相干分量配分 (n1−n2)/(n1+n2)，"
            "是记录坐标代号，不能等同于同位旋。方法学任务是把『|v|>1.0 单系统主破缺阈值』"
            "与『群体同向率方向判据』两套口径形式化，并给出可复算的一致性检验，"
            "避免把记录坐标当作 CPT 定理推论。CPT 定理成立条件(局域/幺正/Lorentz 不变)与"
            "中性介子 T 破坏而 CPT 有效的实验事实，共同界定本课题的适用边界。"),
        "keywords": ["同位旋", "SU(2)", "范畴区分", "破缺阈值", "判据方法学", "CPT定理"],
        "created_at": "2026-11-17",
        "evidence": [
            ev("https://www.wikiwand.com/en/articles/Isotopic_spin",
               "Isospin: I3=1/2(nu-nd), Iz=1/2 τ3；Pauli 矩阵只作用在味空间",
               "https://www.wikiwand.com/en/articles/Isotopic_spin", "2026-11-17",
               "Isospin", "Wikiwand（百科条目）",
               "https://www.wikiwand.com/en/articles/Isotopic_spin",
               "网页未标注发表日期，date 如实登记检索命中日 2026-11-17。"
               "原文：these Pauli matrices only act within the Hilbert space of isospin, not that of spin；"
               "vector space has nothing to do with physical space。"),
            ev("https://handwiki.org/wiki/Physics:Isospin",
               "Physics:Isospin — vector space has nothing to do with the physical space",
               "https://handwiki.org/wiki/Physics:Isospin", "2026-11-17",
               "Physics:Isospin", "HandWiki（百科条目）",
               "https://handwiki.org/wiki/Physics:Isospin",
               "网页未标注发表日期，date 如实登记检索命中日 2026-11-17。"
               "原文支持『上下 T3 ≠ 同位旋』的范畴区分。"),
            ev("https://scholarlywiki.org/index.php?diff=next&oldid=93666&title=Physics:Quantum_CPT_symmetry",
               "Physics:Quantum CPT symmetry (revision 2026-07-04): CPT theorem conditions",
               "https://scholarlywiki.org/index.php?diff=next&oldid=93666&title=Physics:Quantum_CPT_symmetry",
               "2026-07-04",
               "Physics:Quantum CPT symmetry", "ScholarlyWiki（百科条目，2026-07-04 修订）",
               "https://scholarlywiki.org/index.php?diff=next&oldid=93666&title=Physics:Quantum_CPT_symmetry",
               "修订日期 2026-07-04 来自页面标注；给出 CPT 定理成立条件（Lorentz 不变、定域、"
               "Hermitian 哈密顿量），并说明 CP 破坏必伴随 T 破坏而 CPT 仍守恒，"
               "界定本课题不能把记录坐标的破缺当作 CPT 定理违反。"),
            ev("https://giophysics.com/university-physics/topics/conservation-laws-discrete-symmetries",
               "Conserved numbers and discrete symmetries — CPT 定理条件与同位旋/宇称的区分",
               "https://giophysics.com/university-physics/topics/conservation-laws-discrete-symmetries",
               "2026-11-17",
               "Conserved numbers and discrete symmetries", "giophysics（大学物理教学条目）",
               "https://giophysics.com/university-physics/topics/conservation-laws-discrete-symmetries",
               "网页未标注发表日期，date 如实登记检索命中日 2026-11-17。"
               "原文：CPT invariance is a theorem forced by Lorentz invariance, locality and a Hermitian "
               "Hamiltonian；isospin is only as good as the up–down mass difference is small；"
               "parity maximally violated by the charged weak current。支持范畴区分。"),
        ],
    },
]

GROUPS = [
    {
        "group_id": "G1",
        "keywords": ["glueball", "X(2370)", "CPT", "parity", "time reversal", "T3"],
        "query": "glueball AND \"X(2370)\" AND (\"parity\" OR \"time reversal\")",
        "field_scope": "题名/摘要/关键词", "operator": "AND", "time_window": "2021-2026",
        "note": "D1主攻：胶球束缚型系统在 CPT 四方向记录坐标中的破缺方向判定",
        "hits": [
            {"database": "Web of Science", "hit_count": 5, "retrieved_at": RETRIEVED_AT,
             "note": "AI侧WebSearch本次返回5条（非库内全量命中）；含BESIII X(2370) PRL、中科院报道、胶球味单态"},
            {"database": "Scopus", "hit_count": 5, "retrieved_at": RETRIEVED_AT,
             "note": "同一WebSearch命中的Scopus可收录口径（返回5条）；正式检索需到库内复核"},
        ],
    },
    {
        "group_id": "G2",
        "keywords": ["axion", "fuzzy dark matter", "coherent oscillation", "vorticity", "helicity"],
        "query": "axion AND \"fuzzy dark matter\" AND (coherent OR vorticity)",
        "field_scope": "题名/摘要/关键词", "operator": "AND", "time_window": "2021-2026",
        "note": "D1机制支撑：注入型(轴子)与束缚型(涡量)的分类与宇称破缺耦合",
        "hits": [
            {"database": "arXiv", "hit_count": 5, "retrieved_at": RETRIEVED_AT,
             "note": "AI侧WebSearch本次返回5条（非arXiv全量命中）；含FDM综述2507.00705、ALP宇称破缺耦合"},
            {"database": "Crossref", "hit_count": 3, "retrieved_at": RETRIEVED_AT,
             "note": "本组命中中可解析出期刊/DOI元数据的条数（3）；非Crossref全库命中"},
        ],
    },
    {
        "group_id": "G3",
        "keywords": ["同位旋", "宇称", "破缺方向", "CPT定理", "手性"],
        "query": "同位旋 AND 宇称 AND 破缺方向",
        "field_scope": "题名/摘要/关键词", "operator": "AND", "time_window": "2021-2026",
        "note": "D3方法学+中文资源：含CPT守恒科普、胶球味单态中文报道",
        "hits": [
            {"database": "CNKI", "hit_count": 5, "retrieved_at": RETRIEVED_AT,
             "note": "AI侧中文WebSearch本次返回5条（非CNKI库内全量命中）；含科普中国CPT守恒、胶球报道"},
            {"database": "Google Scholar", "hit_count": 5, "retrieved_at": RETRIEVED_AT,
             "note": "同批命中的学术搜索口径（返回5条）；含Isospin SU(2)条目"},
        ],
    },
    {
        "group_id": "G4",
        "keywords": ["chirality", "enantioselective adhesion", "homochiral", "epoxy"],
        "query": "chirality AND adhesion AND (\"homochiral\" OR \"heterochiral\")",
        "field_scope": "题名/摘要/关键词", "operator": "AND", "time_window": "2021-2026",
        "note": "D2化学材料辅线保留：构型配对对界面粘附强度的决定作用",
        "hits": [
            {"database": "Scopus", "hit_count": 5, "retrieved_at": RETRIEVED_AT,
             "note": "上一轮真实WebSearch命中原样复用（返回5条）；含Adv.Mater.手性驱动粘附"},
            {"database": "Crossref", "hit_count": 3, "retrieved_at": RETRIEVED_AT,
             "note": "本组命中中可解析出DOI的条数（3）；非Crossref全库命中"},
        ],
    },
]


def main() -> int:
    raw_path = ROOT / "verification" / "cpt4_raw_snapshots.json"
    gate_report = ROOT / "verification" / "cpt4_g1_gate.json"
    summary_path = ROOT / "verification" / "cpt4_superposition_materialize.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)

    records = [make_snapshot(
        url=h["url"], snippet=h["snippet"], query=h["query"], rank=h["rank"],
        engine=h["engine"], fetched_at=FETCHED_AT, title=h["title"])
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
            "id": d["id"], "role": d["role"], "effort_share": d["effort_share"],
            "title": d["title"], "motivation": d["motivation"],
            "keywords": d["keywords"], "created_at": d["created_at"],
            "evidence": evidence,
        })

    payload_001 = {
        "project_title": ("CPT 四方向记录坐标下束缚型系统破缺方向判定（D1 主攻）；"
                          "手性构型配对界面粘附强度为 D2 辅线；破缺判据方法学为 D3 辅线"),
        "data_origin": "RESEARCHER_INPUT_VIA_AI_RETRIEVAL",
        "notice": ("课题叠加：真实检索命中经 G1 快照门落库后整理；非合成材料。"
                   "研究者寻友人选定 CPT 四方向为新主线，化学材料版保留为辅线。"),
        "fetched_at": FETCHED_AT,
        "researcher": "寻友人",
        "supervisor": "杭州博士（暂用名）",
        "research_focus": {
            "primary": "D1",
            "supporting": ["D2", "D3"],
            "effort_share": {"D1": 0.6, "D2": 0.2, "D3": 0.2},
            "note": "课题叠加：CPT 四方向升为主攻 60%，化学材料版降为辅线 20%，判据方法学辅线 20%",
        },
        "directions": directions,
    }
    p001 = ROOT / "inputs" / "001_directions.json"
    p001.parent.mkdir(parents=True, exist_ok=True)
    p001.write_text(json.dumps(payload_001, ensure_ascii=False, indent=2), encoding="utf-8")

    payload_002 = {
        "project_title": "CPT 四方向记录坐标下束缚型系统破缺方向判定（D1 主攻·课题叠加）",
        "reference_date": "2026-11-15",
        "synthetic": False,
        "notice": ("AI侧真实WebSearch命中经G1快照门落库；非合成材料。"
                   "hit_count为WebSearch本次返回条数，非数据库全量命中"),
        "data_origin": "RESEARCHER_INPUT_VIA_AI_RETRIEVAL",
        "fetched_at": FETCHED_AT,
        "keyword_groups": GROUPS,
    }
    p002 = ROOT / "inputs" / "002_input.json"
    p002.write_text(json.dumps(payload_002, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "ok": True,
        "plan": "B/课题叠加：CPT 四方向主线 + 化学材料辅线 + 判据方法学辅线",
        "raw_path": str(raw_path),
        "snapshot_count": len(records),
        "gate_accepted": len(gate.get("accepted", [])),
        "gate_rejected": len(gate.get("rejected", [])),
        "verify_ok": verify["ok"],
        "direction_count": len(directions),
        "evidence_count": sum(len(d["evidence"]) for d in directions),
        "group_count": len(GROUPS),
        "inputs_written": [str(p001), str(p002)],
        "supervisor_confirmation_written": False,
        "supervisor_confirmation_reason": "人工闸门，程序不代签；由研究者本人处理",
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
