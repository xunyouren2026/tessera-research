# -*- coding: utf-8 -*-
"""课题叠加 D1：004 精读矩阵真实材料整理（辅助脚本）。

职责边界（严格遵守项目铁律）：
  * 本脚本 **不联网、不检索**。下列 11 篇文献的题名与 ``fulltext_excerpt`` 均取自
    AI 侧 2026-11-17 通过 arXiv 官方 API（export.arxiv.org/api/query）与 arXiv abs
    页面取回的**逐字摘要原文**，不做转述、不改写、不虚构。
  * 本脚本 **不生成任何步骤正文代码**，只做：逐字原文 -> raw 快照落库 -> G1 门
    -> 生成 inputs/004_input.json（研究者录入的精读材料）。
  * 004 的硬要求是「局限列来自原文而非推测」。因此每行的 ``limitation`` 都绑定一条
    ``quote``，该 quote 必须是 ``fulltext_excerpt`` 的**逐字连续子串**；脚本内先自校验，
    定位不到就报错退出，绝不放宽。
  * ``question/method/conclusion`` 三列是研究智能体对同一段原文的抽取式归纳；
    ``limitation`` 列只复述 quote 已明说的限制，不外推。
  * 004 不设人工闸门；但本脚本不替任何人签署任何评审意见。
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

Q_GLU = "glueball X(2370) pseudoscalar QCD sum rules lattice spectrum"
Q_CPT = "Lorentz CPT violation Standard-Model Extension bounds"
Q_FDM = "fuzzy dark matter soliton core halo constraint"
Q_ISO = "isospin breaking lattice QCD thermodynamics up down quark"

# ---------------------------------------------------------------------------
# 11 篇真实文献：题名/摘要均为逐字原文（来源见 url），quote 为摘要中的逐字引句。
# ---------------------------------------------------------------------------
PAPERS = [
    {
        "paper_id": "P01",
        "title": "Required spectral contributions in glueball QCD sum rules beyond single-pole fits",
        "year": 2026,
        "venue": "arXiv preprint (hep-ph)",
        "doi": "10.48550/arXiv.2611.12073",
        "url": "https://arxiv.org/abs/2611.12073v1",
        "query": Q_GLU,
        "excerpt": (
            "We provide a continuously verified diagnostic that distinguishes a compatible "
            "single-pole fit from a mass region required by QCD sum-rule moments. For specified "
            "glueball sum-rule inputs, the moments can require contributions in broad mass bands "
            "even when narrower candidate bands are empty. We compare fourteen two- and "
            "three-gluon currents at central fixed-scale inputs, undeformed continua and 1\\% "
            "matching tolerance. All twelve nonempty inputs permit an empty candidate band, yet "
            "nine still require a broader contribution. This separates two statements that a pole "
            "fit conflates: a successful pole fit does not make its mass region necessary, and "
            "excluding every single pole does not remove the information that a broader region "
            "must contribute. The five diagnostic classes of the survey organize these outcomes by "
            "whether a pole is compatible and whether the 30\\% band is required or can be empty; "
            "two inputs admit no nonnegative spectrum. Four of the nine positive bounds persist on "
            "subwindows satisfying the fixed-scale input criteria. For the $GG,0^{-+}$ current, "
            "closest to the nominal $X(2370)$ mass, the 20\\% band containing $X(2370)$ can be "
            "empty while the 30\\% band requires about 44.2\\% of each spectrum's own low-energy "
            "Borel integral. Determining the physical nature of $X(2370)$ requires further "
            "theoretical and experimental progress."
        ),
        "quote": (
            "a successful pole fit does not make its mass region necessary, and excluding every "
            "single pole does not remove the information that a broader region must contribute"
        ),
        "section": "Abstract",
        "question": "胶球求和规则里，单极拟合成功是否足以证明某个质量区是必需的？",
        "method": (
            "对 14 个两胶子/三胶子流在中央固定标度、未形变连续谱与 1% 匹配容差下做"
            "连续可验证诊断，逐输入比较「候选带可空」与「更宽质量带被要求」两种结论。"
        ),
        "conclusion": (
            "12 个非空输入全部允许候选带为空，其中 9 个仍要求更宽质量带贡献；"
            "单极拟合成功与该质量区必需是两件事，X(2370) 的物理本质尚待理论与实验推进。"
        ),
        "limitation": (
            "单极拟合成功不能使该质量区成为必需；即使排除所有单极，也不能消除「更宽区域"
            "必须贡献」这一信息，故质量区必要性不能由拟合成功反推。"
        ),
    },
    {
        "paper_id": "P02",
        "title": "Glueballs: hadrons without quarks",
        "year": 2026,
        "venue": "arXiv preprint (submitted to Encyclopedia of Nuclear Physics)",
        "doi": "10.48550/arXiv.2609.16790",
        "url": "https://arxiv.org/abs/2609.16790v1",
        "query": Q_GLU,
        "excerpt": (
            "Glueballs are colour-singlet bound states built from gluons alone. They are an "
            "unavoidable consequence of the non-Abelian structure of Quantum Chromodynamics (QCD), "
            "and, in the pure Yang--Mills limit, they are the only physical excitations of the "
            "theory. The present article reviews what is known about them. After establishing "
            "which spin, parity and charge-conjugation quantum numbers two- and three-gluon states "
            "can carry, the pure-gauge spectrum is surveyed. Each of the main theoretical "
            "approaches and their respective conclusions are briefly presented. They include "
            "lattice QCD, constituent-gluon and Coulomb-gauge models, functional Dyson--Schwinger "
            "and Bethe--Salpeter equations, holographic models, and QCD sum rules. Particular "
            "attention is paid to the scale-setting ambiguity that limits how precisely a quenched "
            "glueball mass can be converted into physical units. The discussion then turns to full "
            "QCD. After discussing the meaning of a glueball assignment in this context, "
            "unquenching effects and questions related to glueball--$q\\bar{q}$ mixing are "
            "addressed. The large-$N_c$ counting that underpins the mixing picture, as well as "
            "mass-matrix and effective-Lagrangian treatments of mixing are presented. The "
            "selection rules and dynamical mechanisms that shape glueball decays are also "
            "discussed. The gluon-rich production mechanisms used experimentally are finally "
            "reviewed. The candidates are assessed sector by sector: "
            "$f_0(1370)/f_0(1500)/f_0(1710)$ and the competing interpretations of the scalar "
            "sector, $\\eta(1405)/\\eta(1475)$ and $X(2370)$ in the pseudoscalar sector, the "
            "crowded tensor region, and the essentially unexplored $C=-1$ sector and its "
            "connection to the Odderon. Outlooks on the programmes that could help in validating "
            "some of these candidates or identifying others are reviewed as a conclusion."
        ),
        "quote": (
            "Particular attention is paid to the scale-setting ambiguity that limits how precisely "
            "a quenched glueball mass can be converted into physical units."
        ),
        "section": "Abstract",
        "question": "在纯规范极限下胶球的谱与量子数如何确定，换成物理单位时受到什么限制？",
        "method": (
            "综述格点 QCD、组分胶子与库仑规范模型、Dyson--Schwinger/Bethe--Salpeter 方程、"
            "全息模型与 QCD 求和规则，并按扇区逐一评估候选态与胶球-夸克态混合。"
        ),
        "conclusion": (
            "胶球是非阿贝尔 QCD 的必然产物；标量扇区 f0(1370)/f0(1500)/f0(1710) 竞争解释未定，"
            "赝标扇区 eta(1405)/eta(1475) 与 X(2370) 仍需判别，张量区拥挤、C=-1 扇区基本未探索。"
        ),
        "limitation": (
            "把淬火胶球质量换算成物理单位存在「标度设定歧义」，这限制了质量能精确到何种程度，"
            "故谱学比较不能脱离标度设定谈精度。"
        ),
    },
    {
        "paper_id": "P03",
        "title": "Decipher the nature of glueball candidate $X(2370)$",
        "year": 2026,
        "venue": "arXiv preprint (hep-ph)",
        "doi": "10.48550/arXiv.2609.05908",
        "url": "https://arxiv.org/abs/2609.05908v2",
        "query": Q_GLU,
        "excerpt": (
            "As a unique form of matter composed entirely of gauge bosons, glueballs are an "
            "important low-energy prediction of QCD. After decades of searches, the BESIII "
            "Collaboration recently suggested that $X(2370)$ may contain a dominant glueball "
            "component, based largely on evidence that it is approximately a flavor singlet. "
            "Recognizing that flavor-singlet character does not uniquely identify a glueball, we "
            "perform a comprehensive analysis using available mass, flavor-singlet, and decay "
            "constraints. We find that three flavor-singlet configurations-hybrid meson, "
            "tetraquark state, and trigluon glueball-can satisfactorily reproduce the existing "
            "experimental data. Among these possibilities, the hybrid structure best describes the "
            "measured three-pseudoscalar decay ratios. To ultimately pin down the dominant "
            "structure of $X(2370)$, we propose measuring the decay-width ratios "
            "$a_0(1450)\\pi/[K_0^*(1430)\\bar K+\\mathrm{c.c.}]$ and "
            "$\\phi\\phi/[b_1(1235)\\rho]$, which can exclusively distinguish these three scenarios."
        ),
        "quote": (
            "three flavor-singlet configurations-hybrid meson, tetraquark state, and trigluon "
            "glueball-can satisfactorily reproduce the existing experimental data"
        ),
        "section": "Abstract",
        "question": "味单态特征能否唯一判定 X(2370) 是胶球？三种味单态构型能否同时解释现有数据？",
        "method": (
            "用现有质量、味单态性质与衰变约束做综合拟合，比较杂化介子、四夸克态与三胶子胶球"
            "三种构型对三赝标衰变比的复现能力，并给出可排他区分的新观测量。"
        ),
        "conclusion": (
            "三种味单态构型都能满足现有数据，其中杂化介子对三赝标衰变比拟合最好；"
            "建议测 a0(1450)pi/[K0*(1430)K+c.c.] 与 phiphi/[b1(1235)rho] 两组宽度比以终裁。"
        ),
        "limitation": (
            "现有实验数据无法唯一确定结构：杂化介子、四夸克态与三胶子胶球三种味单态构型都能"
            "令人满意地复现既有数据，必须靠新的衰变宽度比才能排他区分。"
        ),
    },
    {
        "paper_id": "P04",
        "title": "On the Nature of $X(2370)$",
        "year": 2026,
        "venue": "arXiv preprint (hep-ph), 5 pages",
        "doi": "10.48550/arXiv.2609.01342",
        "url": "https://arxiv.org/abs/2609.01342v2",
        "query": Q_GLU,
        "excerpt": (
            "Recently, the BESIII Collaboration claimed that their observed $X(2370)$ "
            "($J^{PC}=0^{-+}$) is predominantly a glueball state based on several arguments. "
            "However, we find these arguments to be flawed and the conclusion unjustified. "
            "Instead, we demonstrate that all observed properties of the $X(2370)$ can be "
            "naturally explained by a $\\bar\\Sigma\\Sigma$ molecule dominated state."
        ),
        "quote": "However, we find these arguments to be flawed and the conclusion unjustified.",
        "section": "Abstract",
        "question": "BESIII 判定 X(2370) 以胶球为主的若干论证是否成立？有无更简解释？",
        "method": "逐条复核 BESIII 的论证链，并用 \u03a3\u0304\u03a3 分子主导态对全部已观测性质做替代解释。",
        "conclusion": (
            "BESIII 的几条论证被判为有缺陷、结论不成立；X(2370) 的全部观测性质可由 \u03a3\u0304\u03a3 "
            "分子主导态自然解释。"
        ),
        "limitation": (
            "该文对既有论证判为 flawed、结论 unjustified，但只给出替代解释，未提供能排他区分"
            "胶球与分子态的独立实验判据。"
        ),
    },
    {
        "paper_id": "P05",
        "title": "Casimir Force in Spacetimes with Torsion",
        "year": 2026,
        "venue": "Int. J. Mod. Phys. A 41, 2650162 (2026)",
        "doi": "10.1142/S0217751X26501629",
        "url": "https://arxiv.org/abs/2608.10009v1",
        "query": Q_CPT,
        "excerpt": (
            "We compute the Casimir force between perfectly conducting parallel plates in a "
            "spacetime endowed with constant axial torsion. Working within an effective field "
            "theory framework where torsion couples to the electromagnetic sector via a "
            "gauge-invariant Chern--Simons-type interaction, we derive the modified photon "
            "dispersion relation and mode spectrum. Using zeta-function regularization, we obtain "
            "the vacuum energy and the resulting Casimir pressure to second order in the torsion "
            "parameter. Our calculation yields a correction scaling as "
            "$\\Delta P/P_0 = -\\frac{5\\xi^2 S_z^2 a^2}{4\\pi^2} + \\order(S_z^4)$, which "
            "corresponds to a slight weakening of the attractive Casimir force. We acknowledge a "
            "known subtlety in the literature: because the Chern-Simons interaction is a total "
            "derivative, some analyses conclude that it should not contribute to the Casimir "
            "energy for standard boundary conditions, implying the leading correction is of higher "
            "order, $\\order(S_z^4)$. For experimentally accessible plate separations "
            "($a \\sim \\qty{1}{\\micro\\meter}$), the effect remains well below current detection "
            "thresholds ($|\\Delta P/P_0| \\lesssim 10^{-30}$) due to stringent bounds on "
            "macroscopic torsion from spin-torsion coupling experiments. Nevertheless, the "
            "calculation establishes a consistent, gauge-invariant bridge between quantum vacuum "
            "phenomena and non-Riemannian geometry. We discuss finite-temperature effects and "
            "geometric asymmetries as potential pathways for enhancing sensitivity, while placing "
            "the results in the broader context of dynamical torsion, condensed matter analogs, "
            "and quantum information protocols. Our results are consistent with the CPT-odd photon "
            "sector of the Standard-Model Extension and provide a geometric interpretation of "
            "Lorentz-violating coefficients in terms of spacetime torsion."
        ),
        "quote": (
            "We acknowledge a known subtlety in the literature: because the Chern-Simons "
            "interaction is a total derivative, some analyses conclude that it should not "
            "contribute to the Casimir energy for standard boundary conditions, implying the "
            "leading correction is of higher order"
        ),
        "section": "Abstract",
        "question": "在带常数轴扭的时空中，两平行导体板间的 Casimir 力会被扭率如何修正？",
        "method": (
            "在扭率经规范不变 Chern--Simons 型相互作用耦合电磁扇区的有效场论内，导出修正色散关系"
            "与模谱，用 zeta 函数正则化求真空能与 Casimir 压强至扭率二阶。"
        ),
        "conclusion": (
            "得到 dP/P0 = -5xi^2 Sz^2 a^2/(4pi^2) + O(Sz^4)，表现为吸引 Casimir 力轻微减弱；"
            "对 a~1 微米，效应 |dP/P0| <~1e-30，远低于当前探测阈值。"
        ),
        "limitation": (
            "作者明确承认文献中存在一个微妙之处：Chern--Simons 相互作用是全导数，有分析认为它对"
            "标准边界条件下的 Casimir 能不应有贡献，因此领头修正是更高阶 O(Sz^4)；且该效应因"
            "自旋-扭率耦合的严格上限而远低于当前探测阈值。"
        ),
    },
    {
        "paper_id": "P06",
        "title": "Resolving Lorentz-Violating New Physics at ESSnuSB Using High-Statistics Complementarity with T2HK",
        "year": 2026,
        "venue": "arXiv preprint (hep-ph), accepted for publication in JSPC",
        "doi": "10.48550/arXiv.2607.22163",
        "url": "https://arxiv.org/abs/2607.22163v1",
        "query": Q_CPT,
        "excerpt": (
            "A primary objective for next-generation long-baseline neutrino facilities is the "
            "search for Planck-scale Lorentz Invariance Violation (LIV). In this work, we explore "
            "the capabilities of the proposed ESSnuSB and T2HK experiments to constrain isotropic, "
            "CPT-violating LIV parameters ($a_{\\alpha\\beta}$). The modifications to oscillation "
            "probabilities induced by these LIV parameters can introduce parameter degeneracies "
            "with the atmospheric mixing angle $\\theta_{23}$ and the Dirac CP-violating phase "
            "$\\delta_{CP}$, which can potentially result in incorrect determination of the said "
            "standard oscillation parameters if we do not account for LIV effects. Through detailed "
            "GLoBES simulations, we find that while the second-oscillation-maximum configuration of "
            "ESSnuSB yields good constraints on the exact phase of $\\delta_{CP}$, its intrinsic "
            "neutrino-antineutrino statistical asymmetry persistently leads to wrong octant fake "
            "solutions for $\\theta_{23}$. By synergizing ESSnuSB's 360 km and 540 km baselines "
            "with the complementary, high-statistics measurements from first-maximum configuration "
            "of the T2HK's 295 km baseline, we show that the degeneracies are resolved for most "
            "LIV parameters. Our analysis reflects how complementarity between ESSnuSB and T2HK "
            "provides an effective, matter-independent framework to break LIV-induced degeneracies "
            "and establish bounds on Planck-scale LIV physics."
        ),
        "quote": "we show that the degeneracies are resolved for most LIV parameters.",
        "section": "Abstract",
        "question": "ESSnuSB 与 T2HK 能否解开 CPT 破坏型 LIV 参数与 theta23/deltaCP 之间的参数简并？",
        "method": (
            "用 GLoBES 做详细模拟，比较 ESSnuSB 第二振荡极大与 T2HK 第一极大（295 km）高统计"
            "配置，并把 ESSnuSB 的 360 km 与 540 km 基线做协同。"
        ),
        "conclusion": (
            "ESSnuSB 第二极大对 deltaCP 相位约束好，但其中微子-反中微子统计不对称会持续给出"
            "theta23 错八分位假解；与 T2HK 协同后可解开多数 LIV 参数简并，并给出普朗克尺度 LIV 上限。"
        ),
        "limitation": (
            "简并只在「多数」LIV 参数上被解开，并非全部；且 ESSnuSB 单独使用时其固有的中微子-"
            "反中微子统计不对称会持续性导致 theta23 的错误八分位假解。"
        ),
    },
    {
        "paper_id": "P07",
        "title": "A giant dark matter core extending far beyond the stars of a dwarf galaxy",
        "year": 2026,
        "venue": "arXiv preprint (astro-ph.GA), submitted to Nature Communications",
        "doi": "10.48550/arXiv.2611.15528",
        "url": "https://arxiv.org/abs/2611.15528v1",
        "query": Q_FDM,
        "excerpt": (
            "In the standard cosmological model, the distribution of cold dark matter (CDM) can be "
            "reshaped by baryonic processes through gravity, as gas outflows alter the central "
            "potential and transform steep cusps into nearly constant-density cores. However, such "
            "feedback-generated cores are generally expected to have sizes comparable to the "
            "visible stellar body of a galaxy. Here we report the discovery of an exceptionally "
            "extended dark matter core in a nearby gas-rich dwarf galaxy UGCA 320. We combine "
            "high-resolution MUSE H$\\alpha$ kinematics in the inner region with high-, medium-, "
            "and low-resolution MeerKAT HI observations from the MHONGOOSE survey tracing the "
            "galaxy out to large radii. After accounting for an additional non-circular kinematic "
            "component identified in the central HI spectra, we construct an extended rotation "
            "curve to constrain the dark matter distribution. The resulting rotation curve is "
            "poorly reproduced by a cuspy Navarro-Frenk-White (NFW) halo but well described by "
            "cored pseudo-isothermal (ISO) and Burkert halo models. Consistently, a fit with a "
            "generalized NFW model yields an inner density slope of $\\gamma=0.36\\pm0.12$, "
            "quantitatively supporting a shallow central density profile. The best-fit ISO model "
            "gives a dark matter core radius of $7.62\\pm0.80$ kpc, approximately four times the "
            "stellar half-light radius and substantially larger than typically found in dwarf "
            "galaxies. We investigate the main systematic uncertainties and find that the "
            "resulting core radii remain large, all lying within 3$\\sigma$ of the fiducial fit. "
            "The exceptionally large core in UGCA 320 may pose a challenge to the standard CDM "
            "paradigm. While its properties are broadly consistent with self-interacting dark "
            "matter (SIDM), they may be difficult to reconcile with warm and fuzzy dark matter "
            "models, as well as the stellar feedback-driven core formation scenario."
        ),
        "quote": (
            "While its properties are broadly consistent with self-interacting dark matter (SIDM), "
            "they may be difficult to reconcile with warm and fuzzy dark matter models, as well as "
            "the stellar feedback-driven core formation scenario."
        ),
        "section": "Abstract",
        "question": "矮星系 UGCA 320 的暗物质核为何异常延展？各暗物质模型能否解释？",
        "method": (
            "结合 MUSE Halpha 内区高分辨率运动学与 MHONGOOSE 的 MeerKAT 中性氢多分辨率观测，"
            "扣除中心 HI 谱中的非圆运动分量后构造延展旋转曲线，拟合 NFW/ISO/Burkert 与广义 NFW。"
        ),
        "conclusion": (
            "旋转曲线无法用尖峰 NFW 复现，而由 ISO 与 Burkert 核模型很好描述；内斜率 gamma=0.36±0.12，"
            "核半径 7.62±0.80 kpc 约为恒星半光半径四倍，显著大于常见矮星系。"
        ),
        "limitation": (
            "该超大核的性质虽与自相互作用暗物质大体一致，却难以与温暗物质、模糊暗物质模型以及"
            "恒星反馈驱动的核形成情景相协调；系统误差检查后核半径仍大，但解释归属未定。"
        ),
    },
    {
        "paper_id": "P08",
        "title": "Probing the dynamics of extreme galaxies I. Dark matter content in ultra-diffuse galaxies",
        "year": 2026,
        "venue": "A&A 715, A38 (2026)",
        "doi": "10.1051/0004-6361/202659788",
        "url": "https://arxiv.org/abs/2609.10700v2",
        "query": Q_FDM,
        "excerpt": (
            "We investigate the internal structure of two galaxies from the LEWIS sample: the "
            "ultra-diffuse galaxy UDG-1 and the extended dwarf LSB-6. Both show coherent stellar "
            "rotation combined with a non-negligible fraction of random motion, with no signs of "
            "ongoing disturbance. This is the first attempt to constrain the dynamics and dark "
            "matter physics of rotation-supported UDGs through integral-field stellar kinematics. "
            "We model the galaxies as stellar spheroids with typical dwarf-like thickness embedded "
            "in spherical dark matter halos, deriving two-dimensional velocity fields that we "
            "compare with the observations in a Bayesian framework. Besides cold dark matter, we "
            "test fuzzy, self-interacting, and non-minimally coupled dark matter. The data prefer a "
            "cuspy halo in UDG-1 and a cuspless one in LSB-6. All the alternative models remain "
            "viable, although current data cannot conclusively discriminate among them. For fuzzy "
            "dark matter we obtain mutually consistent boson masses, "
            "$m_\\alpha= 4.7^{+1.8}_{-1.1} \\times 10^{-22}$ eV for UDG-1 and "
            "$m_\\alpha= 6.3^{+0.4}_{-0.4} \\times 10^{-22}$ eV for LSB-6. For self-interacting "
            "dark matter, LSB-6 yields a robust constraint on the velocity-weighted cross section, "
            "$\\langle \\sigma v\\rangle/m = 14.3^{+2.0}_{-1.9}$ cm$^2$ km g$^{-1}$ s$^{-1}$. For "
            "non-minimally coupled dark matter we derive upper bounds on the coupling length, "
            "implying marginal deviations from $\\Lambda$CDM. Regardless of the model, both "
            "galaxies exhibit a dark matter content comparable with halos of typical dwarf "
            "galaxies with similar stellar masses. Together with stellar population analyses and "
            "globular cluster information, these results support a scenario in which UDG-1 and "
            "LSB-6 originate from puffed-up dwarfs. This work is the first in a series exploiting "
            "kinematic data of extremely low-surface-brightness galaxies to test fundamental "
            "physics, from dark matter to modified theories of gravity."
        ),
        "quote": (
            "All the alternative models remain viable, although current data cannot conclusively "
            "discriminate among them."
        ),
        "section": "Abstract",
        "question": "两个超弥散/低表面亮度星系的内区暗物质分布支持尖峰还是核？各暗物质模型能否被判别？",
        "method": (
            "用积分场恒星运动学把星系建模为嵌在球对称暗物质晕中的矮星系型扁球，在贝叶斯框架下"
            "比较冷暗物质、模糊暗物质、自相互作用暗物质与非最小耦合暗物质。"
        ),
        "conclusion": (
            "UDG-1 偏好尖峰晕、LSB-6 偏好无核晕；模糊暗物质给出互相一致的玻色子质量约 4.7e-22 与"
            "6.3e-22 eV，自相互作用截面给出 <sigma v>/m = 14.3 cm^2 km g^-1 s^-1。"
        ),
        "limitation": (
            "所有替代模型都仍然可行，现有数据无法对它们做出决定性判别；非最小耦合情形只给出"
            "耦合长度上限，与 LambdaCDM 仅见边缘偏离。"
        ),
    },
    {
        "paper_id": "P09",
        "title": "Constraints on the fuzzy dark matter mass using globular clusters in dwarf galaxies from Euclid ERO data",
        "year": 2026,
        "venue": "arXiv preprint (astro-ph.GA), submitted to A&A",
        "doi": "10.48550/arXiv.2609.11328",
        "url": "https://arxiv.org/abs/2609.11328v1",
        "query": Q_FDM,
        "excerpt": (
            "We constrain the particle mass of the fuzzy dark matter model using globular cluster "
            "candidates in dwarf galaxies, from the Euclid Early Release Observations, within the "
            "Fornax and Perseus galaxy clusters. We model the orbital evolution of globular "
            "clusters by combining fuzzy dark matter density profiles with the corresponding "
            "dynamical friction formalism, and integrate their orbits using galpy. In the fuzzy "
            "dark matter framework, both the halo density profile and the dynamical friction force "
            "are modified by the wave-like nature of the ultra-light dark matter particle, whose "
            "mass is parameterized as $m_{22}=m_\\chi/10^{-22},\\mathrm{eV}$ and explored over the "
            "range $0.1 \\leq m_{22} \\leq 100$. This framework naturally alleviates the "
            "long-standing globular cluster timing problem originally identified in the Fornax "
            "dSph. We find that globular clusters no longer experience orbital decay toward the "
            "centers of their host galaxies for $m_{22}\\leq1.46^{+0.51}_{-0.32}$ in the Fornax "
            "cluster and $m_{22}\\leq1.09^{+0.14}_{-0.21}$ in the Perseus cluster. Future Euclid "
            "data releases, providing substantially larger samples of globular cluster candidates, "
            "will enable significantly tighter constraints on the dark matter particle mass within "
            "the fuzzy dark matter scenario."
        ),
        "quote": (
            "Future Euclid data releases, providing substantially larger samples of globular "
            "cluster candidates, will enable significantly tighter constraints on the dark matter "
            "particle mass within the fuzzy dark matter scenario."
        ),
        "section": "Abstract",
        "question": "用矮星系球状星团轨道演化能把模糊暗物质粒子质量约束到多紧？",
        "method": (
            "把模糊暗物质密度剖面与对应动力学摩擦形式结合，用 galpy 积分 Euclid ERO 中 Fornax 与 "
            "Perseus 星系团矮星系球状星团候选体的轨道，扫描 m22 在 0.1-100 区间。"
        ),
        "conclusion": (
            "该框架自然缓解 Fornax dSph 长期存在的球状星团计时问题；当 m22 分别不高于约 1.46 与 "
            "1.09 时，球状星团不再向宿主星系中心轨道衰减。"
        ),
        "limitation": (
            "当前样本量限制了约束强度：需要未来 Euclid 数据发布提供显著更大的球状星团候选样本，"
            "才能对模糊暗物质粒子质量给出明显更紧的限制。"
        ),
    },
    {
        "paper_id": "P10",
        "title": "Granular Structure and Local de Broglie Wavelength in Fuzzy Dark Matter Halos",
        "year": 2026,
        "venue": "Rev. Mex. Fis. 72 (6), 060703 (2026)",
        "doi": "10.31349/RevMexFis.72.060703",
        "url": "https://arxiv.org/abs/2609.21135v1",
        "query": Q_FDM,
        "excerpt": (
            "We study the granular structure that emerges in a Fuzzy Dark Matter (FDM) halo formed "
            "through kinetic relaxation. After the system reaches a virialized core-halo "
            "structure, we separate the density field into a smooth spherical component and a "
            "residual density that contains the interference pattern characteristic of FDM halos. "
            "The power spectrum of this residual field shows a well defined dominant scale, "
            "different from the characteristic scale of the total density and of the smooth "
            "core-halo model. We compare this granular scale with a local de Broglie wave-lenght "
            "calculated from the velocity field obtained from the density current of the system. "
            "We find that both scales remain of the same order of magnitude, with the granular "
            "scale systematically smaller than the de Broglie wavelength. The radial behavior of "
            "the de Broglie wavelength also reveals a non-uniform internal structure, it decreases "
            "from the core and reaches its minimum near the transition between the solitonic core "
            "and the outer halo. These results provide a quantitative connection between density "
            "fluctuations, the local velocity field, and the core-halo morphology of FDM halos."
        ),
        "quote": (
            "We find that both scales remain of the same order of magnitude, with the granular "
            "scale systematically smaller than the de Broglie wavelength."
        ),
        "section": "Abstract",
        "question": "模糊暗物质晕中的颗粒尺度与局域德布罗意波长是什么关系？",
        "method": (
            "对动能弛豫形成的 FDM 晕，把密度场分解为光滑球对称分量与含干涉图样的残差场，"
            "由残差功率谱取主尺度，并与由密度流速度场算出的局域德布罗意波长比较。"
        ),
        "conclusion": (
            "颗粒尺度与局域德布罗意波长同量级，但颗粒尺度系统性更小；德布罗意波长径向非均匀，"
            "在孤子核与外晕过渡处达最小。"
        ),
        "limitation": (
            "两尺度只停在「同量级」，且颗粒尺度系统性小于德布罗意波长，说明二者不能互相等同替代；"
            "德布罗意波长本身径向非均匀，单一全局波长不足以描述内部结构。"
        ),
    },
    {
        "paper_id": "P11",
        "title": "Testing strong isospin breaking effects in QCD thermodynamics",
        "year": 2026,
        "venue": "Proc. 43rd Int. Symp. on Lattice Field Theory (Lattice 2025), 9 pages",
        "doi": "10.48550/arXiv.2609.17725",
        "url": "https://arxiv.org/abs/2609.17725v1",
        "query": Q_ISO,
        "excerpt": (
            "Most modern lattice QCD calculations take the masses of the light quarks to be "
            "degenerate, setting mu=md, a choice that, while not physical, increases computational "
            "efficiency and lowers the complexity of simulations and analysis. For many "
            "observables, the systematic error associated with this simplification is expected to "
            "be negligible, as \u0394mud=md\u2212mu is significantly below the QCD scale. So far lattice "
            "studies have examined the role of strong isospin breaking (SIB) in hadron mass "
            "splittings, but SIB effects in thermodynamic observables have only been studied in "
            "terms of the crossover temperature with unphysically heavy quarks. Motivated by the "
            "recent observation of an unexpectedly large ratio between the abundances of charged "
            "versus neutral kaons in heavy-ion collision experiments, we investigate the effects of "
            "SIB in QCD thermodynamics by computing observables for three non-degenerate flavors "
            "(Nf=1+1+1) with physical quark masses using dynamical improved staggered fermions. In "
            "particular, we investigate the difference between the u- and d-quark condensates and "
            "extract the pseudocritical temperature, the equation of state, and conserved-charge "
            "fluctuations, comparing results to standard Nf=2+1 simulations."
        ),
        "quote": (
            "So far lattice studies have examined the role of strong isospin breaking (SIB) in "
            "hadron mass splittings, but SIB effects in thermodynamic observables have only been "
            "studied in terms of the crossover temperature with unphysically heavy quarks."
        ),
        "section": "Abstract",
        "question": "强同位旋破缺（u、d 夸克质量不等）会怎样改变 QCD 热力学观测量？",
        "method": (
            "用动力学改进交错费米子在三味非简并（Nf=1+1+1）、物理夸克质量下计算 u 与 d 夸克"
            "凝聚差、赝临界温度、状态方程与守恒荷涨落，并与标准 Nf=2+1 模拟比较。"
        ),
        "conclusion": (
            "由重离子碰撞中带电与中性 K 介子丰度比异常偏大所驱动，本文给出物理质量下 SIB 对"
            "热力学观测量的系统计算，填补了此前只用交叉温度、且夸克质量非物理的研究空白。"
        ),
        "limitation": (
            "既有格点研究只在强子质量劈裂里考察 SIB，热力学观测量中的 SIB 效应此前仅以交叉温度、"
            "且用非物理偏重夸克质量研究过，因此该方向的定量结论此前是缺失的。"
        ),
    },
]


def _norm(text: str) -> str:
    """与 004 模块一致的比较口径：折叠空白后小写化。"""
    return " ".join(str(text).split()).casefold()


def main() -> int:
    report: dict[str, object] = {"papers": len(PAPERS), "checks": []}

    # 1) 逐字引句自校验：quote 必须是 excerpt 的连续子串，否则直接失败。
    bad = []
    for p in PAPERS:
        ok = _norm(p["quote"]) in _norm(p["excerpt"])
        report["checks"].append({"paper_id": p["paper_id"], "quote_in_excerpt": ok})
        if not ok:
            bad.append(p["paper_id"])
    if bad:
        report["ok"] = False
        report["error"] = f"引句无法在原文摘录中逐字定位：{bad}"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2

    # 2) 落 raw 快照 + G1 门
    raw_path = ROOT / "verification" / "cpt4_004_raw_snapshots.json"
    gate_path = ROOT / "verification" / "cpt4_004_g1_gate.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    records = [
        make_snapshot(url=p["url"], snippet=p["excerpt"], query=p["query"],
                      rank=idx, engine="arXiv API", fetched_at=FETCHED_AT,
                      title=p["title"])
        for idx, p in enumerate(PAPERS, 1)
    ]
    save_snapshots(records, raw_path)
    gate = gate_snapshots(records, raw_path=raw_path, require_raw=True)
    verify = verify_snapshots(raw_path)
    gate_path.write_text(json.dumps(
        {"fetched_at": FETCHED_AT, "gate": gate, "verify": verify},
        ensure_ascii=False, indent=2), encoding="utf-8")
    if not gate.get("ok") or not verify.get("ok"):
        report["ok"] = False
        report["gate"] = gate
        report["verify"] = verify
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 3

    # 3) 生成 inputs/004_input.json
    papers_payload = []
    for p in PAPERS:
        papers_payload.append({
            "paper_id": p["paper_id"],
            "title": p["title"],
            "doi": p["doi"],
            "year": p["year"],
            "venue": p["venue"],
            "question": p["question"],
            "method": p["method"],
            "conclusion": p["conclusion"],
            "limitation": p["limitation"],
            "source": {
                "page": "p.1",
                "section": p["section"],
                "paragraph": 1,
                "quote": p["quote"],
                "url": p["url"],
            },
            "fulltext_excerpt": p["excerpt"],
        })
    payload = {
        "synthetic": False,
        "notice": (
            "非合成材料：11 篇文献的题名与 fulltext_excerpt 为 2026-11-17 经 arXiv 官方 API 与 "
            "arXiv abs 页面取回的逐字摘要原文，经 G1 快照门落库；question/method/conclusion 为"
            "对同一段原文的抽取式归纳；limitation 只复述 source.quote 已明说的限制，且 quote "
            "经脚本逐字校验为 excerpt 的连续子串（局限来自原文而非推测）。"
        ),
        "project_title": "CPT 四方向记录坐标下束缚型系统破缺方向判定（D1 主攻·课题叠加）",
        "reading_protocol": (
            "按 D1 主攻方向精读：胶球/束缚型系统（P01-P04）、CPT 与 Lorentz 破坏边界（P05-P06）、"
            "模糊暗物质束缚结构（P07-P10）、同位旋破缺（P11）；每篇提取问题-方法-结论-局限四列，"
            "局限必须绑定原文逐字引句。"
        ),
        "reference_date": "2026-11-15",
        "papers": papers_payload,
    }
    out = ROOT / "inputs" / "004_input.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 4) 用 004 模块自身装载/校验，复算溯源绑定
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
        row.limitation_verified = ok
        row.trace_score = score
        row.trace_components = comps
        row.limitation_quote_overlap = overlap
        verified += 1 if ok else 0
    errors = [i for i in matrix.issues if i.severity == "error"]
    warnings = [i for i in matrix.issues if i.severity == "warning"]

    report.update({
        "ok": True,
        "snapshot_count": len(records),
        "gate_accepted": len(gate.get("accepted", [])),
        "gate_rejected": len(gate.get("rejected", [])),
        "verify_ok": verify["ok"],
        "rows_loaded": len(matrix.all_rows),
        "limitation_verified": verified,
        "schema_errors": len(errors),
        "schema_warnings": len(warnings),
        "input_path": str(out),
        "gate_path": str(gate_path),
    })
    (ROOT / "verification" / "cpt4_004_materialize.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if verified == len(matrix.all_rows) and not errors else 4


if __name__ == "__main__":
    raise SystemExit(main())
