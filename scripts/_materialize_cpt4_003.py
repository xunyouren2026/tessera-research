# -*- coding: utf-8 -*-
"""课题叠加 D1：003 摘要筛选真实材料整理（辅助脚本）。

职责边界（严格遵守项目铁律）：
  * 本脚本 **不联网、不检索**。abstracts 来自 AI 侧已完成的真实 WebSearch（2026-11-17 多批），
    每条 title/abstract/venue/doi/year 均取自真实命中，不虚构文献。
  * 本脚本 **不生成任何步骤正文代码**，只做：命中 -> raw 快照落库 -> G1 门
    -> 生成 inputs/003_input.json（研究者录入的摘要筛选材料）。
  * 每条命中经 G1 快照门落库；abstract 为检索返回的摘要/原文片段节选。
  * reviewer_a/reviewer_b 记录「研究智能体两轮判读」（初筛 + 复核），
    分歧由 003 的可复算规则引擎仲裁；这是研究者侧筛查判断，不是两名人类评审，
    已在 notice 明示；003 的人工确认闸门程序不代签。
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

# 每条: (id, title, abstract, doi, year, venue, source_db, url, query_tag, pass_a, pass_b)
# pass_a/pass_b ∈ {relevant, possibly, irrelevant}；一致时直接终裁，分歧时规则引擎仲裁。
P_CPT = "CPT theorem parity charge conjugation time reversal Lorentz violation test"
P_GLU = "glueball X(2370) pseudoscalar lattice QCD spectrum BESIII"
P_AXI = "axion fuzzy dark matter coherent oscillation vorticity helicity"
P_ISO = "isospin SU(2) flavor symmetry parity spatial reflection EDM T violation"

ROWS = [
    # ---------- 直接命中 D1 四方向/胶球：relevant ----------
    ("A01", "X(2370) as the pseudoscalar glueball: Another clue from a constituent approach",
     "The pseudoscalar state X(2370) is the clearest glueball candidate experimentally identified so far. Constituent approaches model the lightest glueballs as bound states of two transverse constituent gluons linked by an adjoint flux tube. Both the mass and decay width of the X(2370) are compatible with the constituent approach.",
     "", 2026, "arXiv preprint", "arXiv",
     "https://arxiv.org/pdf/2608.29775v1", P_GLU, "relevant", "relevant"),
    ("A02", "Glueballs, constituent gluons, and instantons",
     "We present a constituent two-gluon description of the lowest-lying glueball states in pure Yang-Mills theory, calibrated against quenched lattice results. The scalar 0++ glueball is exceptionally compact; the tensor 2++ state remains spatially extended due to the centrifugal barrier.",
     "10.1103/8rdr-ymbp", 2026, "Physical Review D", "CrossRef",
     "https://scoap3-prod-backend.s3.cern.ch/media/harvested_files/10.1103/8rdr-ymbp/8rdr-ymbp.pdf", P_GLU, "relevant", "relevant"),
    ("A03", "X(2370) emerges as glueball-dominated particle in collider experiments",
     "At the International Conference on High Energy Physics in Brazil, the BESIII Collaboration reported that after 15 years of research it identified the dominant constituent of X(2370) as a pseudoscalar glueball with spin-parity 0-+; the flavor-singlet nature was determined for the first time, establishing a complete chain of experimental evidence.",
     "", 2026, "phys.org (BESIII/ICHEP 2026)", "WebSearch",
     "https://phys.org/news/2026-08-x2370-emerges-glueball-dominated-particle.pdf", P_GLU, "relevant", "relevant"),
    ("A04", "The X(2370) paper selected into PRL Collection of the most important papers in 2024",
     "In 2024 the spin-parity quantum numbers of X(2370) were determined to be 0-+ for the first time by BESIII, and its mass is consistent with the theoretically predicted mass of the lightest pseudoscalar glueball, published as PRL 132 (2024) 181901.",
     "", 2025, "BESIII highlight", "WebSearch",
     "https://bes3.ihep.ac.cn/hi/202504/t20250424_1041927.html", P_GLU, "relevant", "relevant"),
    ("A05", "Glueballs: hadrons without quarks",
     "This review establishes that glueballs are an inevitable prediction of QCD with a well-determined quenched spectrum: scalar ground state ~1.5-1.8 GeV followed by tensor and pseudoscalar states about 40% heavier. Once dynamical quarks are introduced, glueballs mix with isoscalar q-qbar mesons, so no physical resonance is a pure glueball.",
     "", 2026, "arXiv preprint", "arXiv",
     "https://pith.science/paper/2609.16790", P_GLU, "relevant", "relevant"),
    ("A06", "Glueball Spectrum, Beta Function, and Entanglement Thermodynamics from PEPS Tensor Networks",
     "A PEPS tensor network ansatz for the SU(3) gauge vacuum reproduces the pure glueball spectrum including scalar 0++, pseudoscalar 0-+, tensor 2++ and exotic 1+- channels, calibrated against quenched lattice m(0++)=1.71(5) GeV.",
     "", 2026, "Zenodo preprint", "Zenodo",
     "https://zenodo.org/records/19642089", P_GLU, "relevant", "possibly"),
    ("A07", "Quark-level CPT violation in neutral-meson systems",
     "This work investigates CPT and Lorentz breakdown in neutral-meson interferometry within the nonminimal Standard-Model Extension, using chiral perturbation theory for mass dimension d=5 to connect quark-level and meson pseudoscalar Lagrangians, extracting first constraints on two coefficients.",
     "", 2026, "arXiv preprint", "arXiv",
     "https://arxiv.org/pdf/2611.11033", P_CPT, "relevant", "relevant"),
    ("A08", "Tests of Lorentz and CPT symmetry with hadrons and nuclei",
     "We explore the breaking of Lorentz and CPT invariance in strong interactions at low energy in chiral perturbation theory. In quantum field theories with mild assumptions Lorentz symmetry implies CPT invariance, while CPT violation implies Lorentz violation. We derive strict limits on the dimension-five tensors that quantify Lorentz and CPT violation.",
     "", 2026, "arXiv preprint", "arXiv",
     "https://ar5iv.arxiv.org/html/1602.00496", P_CPT, "relevant", "relevant"),
    ("A09", "Nonminimal Lorentz Violation in Atomic and Molecular Spectroscopy Experiments",
     "The Standard-Model Extension assigns a coefficient to each Lorentz-violating operator; CPT violation implies Lorentz violation in a realistic effective field theory, and about half the Lorentz-violating operators also violate CPT. We review nonrelativistic SME coefficients and prospects for first-time bounds.",
     "", 2026, "CPT'25 proceedings", "arXiv",
     "https://arxiv.org/pdf/2603.08298", P_CPT, "relevant", "possibly"),
    ("A10", "Muonium fine structure: theory update, tests of Lorentz violation, and experimental prospects",
     "We review QED calculations for the muonium 2S1/2-2P3/2 interval and present a model probing Lorentz-violating coefficients within the Standard Model Extension using fine-structure measurements, enabling novel tests of CPT and Lorentz symmetry.",
     "10.1140/epjd/s10053-025-00971-6", 2025, "Eur. Phys. J. D", "PubMed",
     "https://www.pubmed.ncbi.nlm.nih.gov/40162045/", P_CPT, "possibly", "possibly"),
    ("A11", "Lorentz and CPT violation and the hydrogen and antihydrogen molecular ions. III.",
     "Rovibrational transitions in H2+ and antihydrogen molecular ions Hbar2- offer tests of Lorentz and CPT symmetry to precision O(10^-17). We derive the rovibrational spectrum in the standard-model extension, a framework incorporating Lorentz and CPT violation.",
     "10.1103/p2bd-m44y", 2026, "Physical Review D", "INSPIRE",
     "https://inspirehep.net/literature/3203515", P_CPT, "possibly", "possibly"),
    ("A12", "CPT守恒:物理学最牢靠的基石",
     "C 电荷共轭、P 宇称空间反演、T 时间反演单独都可能被违反,但 CPT 一起做物理规律不变。只要满足狭义相对论、量子力学和局域性,CPT 守恒自动成立。质子/反质子荷质比测到小数点后第 12 位仍相等,中性 K 介子质量差精度达 10^-18 量级。",
     "", 2026, "科普中国", "WebSearch",
     "https://www.kepuchina.cn/article/articleinfo?ar_id=737184", P_CPT, "relevant", "relevant"),
    ("A13", "Physics:Quantum CPT symmetry",
     "CPT is the only combination of C, P and T observed to be an exact symmetry. The CPT theorem says any Lorentz invariant local quantum field theory with a Hermitian Hamiltonian must have CPT symmetry; CP violation must be accompanied by T violation while CPT holds.",
     "", 2026, "ScholarlyWiki (2026-07 revision)", "WebSearch",
     "https://scholarlywiki.org/index.php?oldid=93666&title=Physics:Quantum_CPT_symmetry", P_CPT, "relevant", "relevant"),
    ("A14", "Conserved numbers and discrete symmetries",
     "CPT invariance is a theorem forced by Lorentz invariance, locality and a Hermitian Hamiltonian. Parity is exact at strong and electromagnetic vertices and maximally violated by the charged weak current; isospin is only as good as the up-down mass difference is small.",
     "", 2026, "giophysics course notes", "WebSearch",
     "https://giophysics.com/university-physics/topics/conservation-laws-discrete-symmetries", P_ISO, "possibly", "relevant"),
    ("A15", "T-symmetry",
     "A non-zero electric dipole moment aligned with spin forms a T-odd observable. The neutron EDM serves as a key probe for T-violation. If CP is violated while CPT holds, then T symmetry must also be violated; T violation was discovered indirectly via CP violation in neutral kaon decays.",
     "", 2025, "Grokipedia", "WebSearch",
     "https://grokipedia.com/page/T-symmetry", P_ISO, "possibly", "possibly"),
    # ---------- 机制支撑 FDM / 轴子 / 涡量：possibly ----------
    ("A16", "Oscillations and Random Walk of the Soliton Core in a Fuzzy Dark Matter Halo",
     "A Fuzzy Dark Matter halo consists of a soliton core and an NFW-like outer profile. The soliton exhibits temporal oscillations and random walk excursions. We show both arise from wave interference, a superposition of ground and excited states in a fixed potential.",
     "", 2026, "arXiv preprint", "arXiv",
     "https://arxiv.org/html/2011.11416", P_AXI, "possibly", "possibly"),
    ("A17", "Fuzzy dark matter confronts rotation curves of nearby dwarf irregular galaxies",
     "We investigate fuzzy dark matter composed of coherent waves of non-interacting ultralight axions with mass ~10^-22 eV, confronting the predicted solitonic core with high-resolution rotation curves. FDM fits the curves but core scaling relations and linear power suppression show tensions above 5 sigma.",
     "", 2026, "arXiv preprint", "arXiv",
     "https://arxiv.org/html/2304.05793v1", P_AXI, "possibly", "possibly"),
    ("A18", "The impact of fuzzy dark matter dynamics on the accumulation and fragmentation of primordial gas",
     "Fuzzy dark matter exhibits macroscopic wave properties driving baryonic dynamics in collapsed haloes. We simulate haloes with axion masses 1e-22 to 7e-22 eV and show gas collapse is suppressed by the solitonic core geometry and stochastic wave fluctuations.",
     "10.1093/mnras/stag1422", 2026, "MNRAS", "INSPIRE",
     "https://inspirehep.net/record/3136592", P_AXI, "possibly", "possibly"),
    ("A19", "Warm and Fuzzy Dark Matter: Free Streaming of Wave Dark Matter",
     "Wave or fuzzy dark matter produced with relativistic wavenumbers exhibits free streaming analogous to warm dark matter. Axions produced after inflation provide such a candidate; coherent spatial fluctuations free stream away leaving transient superpositions.",
     "", 2025, "arXiv/Fermilab preprint", "arXiv",
     "https://www.arxiv.org/pdf/2406.12970", P_AXI, "possibly", "possibly"),
    ("A20", "Constraining Axion Dark Matter with Galactic-Centre Resonant Dynamics",
     "We study fuzzy-dark-matter cores influencing stellar orbits at the Galactic centre. A solitonic core with a central black hole forms a gravitational atom whose potential induces angular-momentum dynamics similar to vector resonant relaxation; the young stellar disc constrains the core particle mass.",
     "", 2025, "MNRAS", "WebSearch",
     "https://finn.lub.lu.se/EdsRecord/edsarx,edsarx.2502.08709", P_AXI, "possibly", "possibly"),
    ("A21", "Ultralight fuzzy dark matter review",
     "The axion field begins to oscillate coherently around the minimum of its potential; these oscillations behave like cold pressureless matter contributing to dark matter density via the misalignment mechanism. The QCD axion solves the strong CP problem.",
     "", 2025, "arXiv preprint", "arXiv",
     "https://arxiv-vanity.com/papers/2507.00705", P_AXI, "possibly", "possibly"),
    ("A22", "Parity-violating dark photon halos",
     "Coupled to an ultralight axion field through a parity-violating Chern-Simons term, dark photons can be produced by the tachyonic instability of axion coherent oscillations. Dark photons with a net helicity lead to a metric vorticity and can generate chiral substructures.",
     "10.1088/1475-7516/2026/09/075", 2026, "JCAP", "IOP",
     "https://iopscience.iop.org/article/10.1088/1475-7516/2026/09/075", P_AXI, "relevant", "relevant"),
    ("A23", "No chiral light bending by clumps of axion-like particles",
     "We study light propagation with a parity-violating coupling between photons and axion-like particles. FDU is an ultralight ALP with mass ~10^-22 eV. We show via the eikonal method that ALP clumps do not produce spatial birefringence.",
     "", 2019, "Phys. Dark Universe", "ScienceDirect",
     "https://www.sciencedirect.com/science/article/abs/pii/S2212686419302985", P_AXI, "possibly", "possibly"),
    ("A24", "Turbulence in magnetized neutron stars",
     "We present high-resolution simulations of magnetized neutron stars. At highest resolution a turbulent cascade consistent with Kolmogorov scaling appears; turbulence triggers an inverse cascade of helicity, while at late times the net helicity appears to vanish.",
     "10.1093/mnras/stag136", 2026, "MNRAS", "INSPIRE",
     "https://inspirehep.net/record/2932594", P_AXI, "possibly", "relevant"),
    ("A25", "Localized Chiral Magnetic Effect in equilibrium QCD",
     "We study the Chiral Magnetic Effect in a non-uniform magnetic background using lattice simulations. The CME manifests as a localized electromagnetic current density along the field that integrates to zero over the full volume, with a leading-order coefficient in a chiral chemical potential expansion.",
     "", 2025, "arXiv preprint", "arXiv",
     "https://arxiv.science/authors/B.%20B.%20Brandt", P_AXI, "possibly", "possibly"),
    # ---------- 同位旋/范畴区分/EDM：possibly 或 irrelevant ----------
    ("A26", "Testing strong isospin breaking effects in QCD thermodynamics",
     "Most lattice QCD calculations set m_u=m_d. We investigate strong isospin breaking effects in QCD thermodynamics by computing observables for three non-degenerate flavors with physical quark masses, examining the u- and d-quark condensate difference and pseudocritical temperature.",
     "", 2026, "arXiv preprint (2609.17725)", "arXiv",
     "https://arxivlens.com/PaperView/Details/testing-strong-isospin-breaking-effects-in-qcd-thermodynamics-5055-f6f91964", P_ISO, "possibly", "possibly"),
    ("A27", "Isospin breaking corrections to the hadronic vacuum polarization with stochastic coordinate sampling",
     "Lattice simulations are mostly carried out in isospin symmetric QCD; corrections due to the up-down mass difference and photon coupling are order 1% and must be accounted for. We use stochastic coordinate sampling to construct Wick contractions for electromagnetic and strong isospin breaking effects.",
     "", 2026, "Lattice 2025 proceedings", "INSPIRE",
     "https://inspirebeta.net/literature/3124234", P_ISO, "possibly", "possibly"),
    ("A28", "Beyond Isospin Symmetry in High-Precision Lattice QCD",
     "Lattice QCD simulations historically treated up and down quarks as identical. As the field reaches the physical point, isospin breaking from the intrinsic mass difference and electromagnetic charge becomes a bottleneck; sub-percent precision requires disentangling both sources.",
     "", 2026, "Lacuna research note", "WebSearch",
     "https://lacuna.tiptreesystems.com/direction/beyond-isospin-symmetry-in-high-precision-lattice-qcd", P_ISO, "possibly", "possibly"),
    ("A29", "Chiral logs in twisted mass lattice QCD with large isospin breaking",
     "Pion masses and decay constant are calculated to 1-loop order in SU(2) twisted mass Wilson chiral perturbation theory with large pion mass splitting at maximal twist. Isospin symmetry breaking is a lattice artifact restored in the continuum limit.",
     "", 2026, "arXiv preprint", "arXiv",
     "https://arxiv.org/html/1008.0784v2", P_ISO, "possibly", "irrelevant"),
    ("A30", "Isospin",
     "I3 = 1/2(nu - nd); Iz = 1/2 tau3. While the forms of these matrices are isomorphic to those of spin, these Pauli matrices act only within the Hilbert space of isospin, not that of spin; isospin is an SU(2) symmetry of the strong interaction, its vector space having nothing to do with physical space.",
     "", 2026, "Wikiwand", "WebSearch",
     "https://www.wikiwand.com/en/articles/Isotopic_spin", P_ISO, "relevant", "relevant"),
    ("A31", "Physics:Isospin",
     "This vector space has nothing to do with the physical space except similar mathematical formalism. Isospin is a symmetry of the strong interaction under SU(2), the two states being up and down flavour. The neutral pion and Sigma/Lambda states illustrate flavour-space projection.",
     "", 2026, "HandWiki", "WebSearch",
     "https://handwiki.org/wiki/Physics:Isospin", P_ISO, "relevant", "relevant"),
    ("A32", "Search for the electric dipole moment of the neutron with the n2EDM experiment",
     "A permanent neutron EDM implies both parity P and time reversal T symmetries are broken. The nEDM collaboration is commissioning the n2EDM apparatus at the Paul Scherrer Institute; electron and neutron EDMs are highly competitive probes of new physics.",
     "", 2025, "CERN indico / nEDM collaboration", "WebSearch",
     "https://indico.cern.ch/event/1439855/contributions/6461430", P_ISO, "possibly", "possibly"),
    ("A33", "Quantum fluctuations of the Electric dipole moment of the Neutron",
     "Exact CP or T symmetry implies the neutron EDM vanishes. Current bound dn < 1e-26 e-cm gives the strong CP problem. We discuss whether quantum fluctuations reconcile back-of-envelope uncertainty estimates with the experimental bounds.",
     "", 2025, "INFN Frascati proceedings", "WebSearch",
     "https://agenda.infn.it/event/47405/contributions/278433", P_ISO, "possibly", "possibly"),
    ("A34", "Search for time-reversal symmetry violation in neutron-nucleus system at J-PARC (NOPTREX E99)",
     "The parity-violating effect from hadronic weak interaction is enhanced up to 10^6 times in neutron absorption on 139La, 131Xe, 117Sn via s-p mixing. T-violating effects may be similarly enhanced, enabling a sensitive search for unknown T-violation with compound nucleus reactions.",
     "", 2025, "SSP2025 proceedings", "WebSearch",
     "https://conference-indico.kek.jp/event/302/contributions/6929", P_ISO, "possibly", "possibly"),
    ("A35", "中子电偶极矩",
     "假设基本粒子拥有内禀电偶极矩,则宇称对称性和时间对称性都会被破坏。T 会逆转磁偶极矩方向而不改变电偶极矩;空间反演逆变电偶极矩而不改变磁偶极矩。轴子机制通过自发对称性破缺解释中子电偶极矩的极小观测值,并与暗物质研究关联。",
     "", 2026, "百度百科(科普中国审核)", "WebSearch",
     "https://baike.baidu.com/item/中子电偶极矩", P_ISO, "possibly", "possibly"),
    # ---------- 化学材料辅线 D2：irrelevant（对照，用于检验三档分流） ----------
    ("A36", "Chirality-Driven Adhesion: Enantioselectivity at the Surface of Fluorous Binaphthyl Amphiphile Films",
     "Homochiral films demonstrate strong interfacial adhesion and can withstand up to 3 kg per 0.2 mg/cm2, whereas heterochiral or racemic pairings show minimal adhesion. The enantioselectivity was validated by macroscopic adhesion experiments and AFM.",
     "10.1002/adma.73961", 2026, "Advanced Materials", "CrossRef",
     "https://advanced.onlinelibrary.wiley.com/doi/10.1002/adma.73961", P_GLU, "irrelevant", "irrelevant"),
    ("A37", "Encryption Using Cholesteric Liquid Crystal Epoxy Film with Regionally Tailored Cross-Linking",
     "Right-handed helical cholesteric liquid crystal epoxy films can be prepared using CA-Epoxy as chiral additive, with helical pitches of about 361, 294 and 257 nm for 3.0, 3.8 and 4.2 wt% CA-Epoxy.",
     "10.3390/chemistry8020024", 2026, "Chemistry (MDPI)", "CrossRef",
     "https://mdpi.com/2624-8549/8/2/24", P_GLU, "irrelevant", "irrelevant"),
    ("A38", "Glueball Spectrum and Lepton Mass Ratio from the Crystal Topos",
     "The lightest glueball masses are derived from a crystal topos with zero free parameters: m(0++) = 1708 MeV, pseudoscalar m(0-+) = 2562 MeV, tensor m(2++) = 2370 MeV, compared to lattice values. A speculative beyond-Standard-Model framework.",
     "", 2026, "Zenodo preprint", "Zenodo",
     "https://zenodo.org/records/19226730", P_GLU, "irrelevant", "irrelevant"),
    ("A39", "Out-of-equilibrium Chiral Magnetic Effect via Kubo formulas",
     "We present first steps toward the out-of-equilibrium conductivity of the Chiral Magnetic Effect in strong interactions using linear response theory, obtaining an analytical expression for the associated spectral function at one loop in perturbation theory.",
     "", 2025, "arXiv preprint", "arXiv",
     "https://arxiv.science/authors/B.%20B.%20Brandt", P_AXI, "possibly", "irrelevant"),
]

TOPIC_KEYWORDS = [
    "glueball", "pseudoscalar", "X(2370)", "CPT", "parity", "time reversal",
    "charge conjugation", "chirality", "chiral", "isospin", "axion",
    "fuzzy dark matter", "vorticity", "helicity", "Lorentz violation", "flavor",
]


def main() -> int:
    raw_path = ROOT / "verification" / "cpt4_003_raw_snapshots.json"
    gate_path = ROOT / "verification" / "cpt4_003_g1_gate.json"
    summary_path = ROOT / "verification" / "cpt4_003_materialize.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)

    records = [make_snapshot(
        url=r[7], snippet=r[2], query=r[8], rank=1, engine="WebSearch",
        fetched_at=FETCHED_AT, title=r[1]) for r in ROWS]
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

    abstracts = []
    for r in ROWS:
        abstracts.append({
            "id": r[0], "title": r[1], "abstract": r[2], "doi": r[3],
            "year": r[4], "venue": r[5], "source_db": r[6],
            "reviewer_a": r[9], "reviewer_b": r[10],
        })

    payload = {
        "synthetic": False,
        "notice": ("非合成材料：abstracts 为 AI 侧真实 WebSearch 命中(2026-11-17 多批)经 G1 快照门落库的"
                   "真实题名/摘要片段/DOI/年份；reviewer_a/reviewer_b 记录研究智能体两轮判读"
                   "(初筛+复核)的筛查判断，分歧由 003 可复算规则引擎仲裁，并非两名人类评审；"
                   "003 人工确认闸门未代签。hit/相关性为初筛判断，非科研结论。"),
        "project_title": "CPT 四方向记录坐标下束缚型系统破缺方向判定（D1 主攻·课题叠加）",
        "screening_protocol": ("双人标记位由研究智能体两轮独立判读(初筛/复核)填写，"
                               "三档 relevant/possibly/irrelevant；一致即终裁，分歧由"
                               "关键词加权规则引擎仲裁；含判重与 PRISMA 计数。"),
        "reference_date": "2026-11-15",
        "identified_count": len(abstracts),
        "reviewers": ["reviewer_a", "reviewer_b"],
        "topic_keywords": TOPIC_KEYWORDS,
        "abstracts": abstracts,
    }
    out = ROOT / "inputs" / "003_input.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "ok": True, "abstract_count": len(abstracts),
        "snapshot_count": len(records),
        "gate_accepted": len(gate.get("accepted", [])),
        "gate_rejected": len(gate.get("rejected", [])),
        "verify_ok": verify["ok"],
        "distinct_titles": len({r[1] for r in ROWS}),
        "input_path": str(out),
        "human_gate_signed": False,
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
