# 001 选题方向界定记录

- 项目：手性比例与上下左右方向对胶黏剂粘接强度的影响
- 生成时间（UTC）：2026-12-27T05:51:52+00:00
- 判定参考日期：2026-11-15
- 数据来源：RESEARCHER_INPUT
- 数据声明：非合成材料：来源为 AI 侧 2026-11-17 真实 WebSearch 命中，经 G1 快照门落库；motivation 只陈述文献已报道事实与由此产生的待研究问题，不含未经实测的结论。
- 近期窗口：24 个月；未来容差：3 个月
- DOI 在线核验：关闭（仅本地格式核验）

> 本文件由程序渲染，方向标题、动机、证据均来自输入材料；程序不代写研究内容。标识符格式通过不等于文献已核实。

## 1. 方向清单

### D1 · 手性比例（对映体比例 / 同手性-异手性构型配对）对胶黏剂粘接强度的决定作用

**为什么现在值得做**：【主攻 55%】课题本体就是这一条：胶水中手性组分的比例怎么决定粘不粘、粘多牢。Adv. Mater. 2026 用轴手性氟代两亲分子做成膜，宏观粘附实验给出明确分界——同手性膜每 0.2 mg·cm-2 可承重 3 kg，而异手性或外消旋配对的粘附几乎为零；机制归到联萘结构的空间构型匹配识别。Langmuir 2026 在二肽两亲体系中给出对应的结构证据：同手性 LL/DD 保持螺旋手性，异手性 LD/DL 只得到非手性纤维。也就是说「比例」不是连续微调，而更像存在构型配对阈值。真正没被回答的是：中间比例（如 ee=20%、50%、80%）的强度曲线是台阶、线性还是非单调？这正是本方向要测的。

**关键词**：手性比例, 对映体过量, 同手性, 异手性, 外消旋, 粘接强度, 构型匹配

**支撑证据**：

| 标识类型 | 标识 | 日期 | 题名/说明 | 核验层级 | 元数据已核实 |
|---|---|---|---|---|---|
| doi | 10.1002/adma.73961 | 2026-07-02 | Chirality-Driven Adhesion: Enantioselectivity at the Surface of Fluorous Binaphthyl Amphiphile Films | format_valid_local | 否 |
| doi | 10.1021/acs.langmuir.5c06186 | 2026-04-02 | Solvent-Driven Competition of Chirality Transfer in Cyanostilbene-Based Dipeptide Amphiphiles | format_valid_local | 否 |

**证据充分度**：0.7365 （证据 2 条，近期 2 条，标识合规 2 条，来源种类 1 类，元数据已核实 0 条，排序第 1）

### D2 · 上下左右方向（法向剥离/剪切 vs 面内平行/垂直）对胶层强度的调制

**为什么现在值得做**：【辅线 25%】「上下左右」在本课题里落成可测的加载方向：上下=法向（peel / 拉伸），左右=面内（lap shear / 平行与垂直取向）。ACS Appl. Mater. Interfaces 2026 把液晶弹性体做成 planar parallel、planar orthogonal、homeotropic、isotropic 四种取向，系统比较 peel 与 shear：平面取向表现经典方向各向异性，而 homeotropic（上下）取向打开了面外非线性粘弹耗散通道，低速率下能量耗散更强。纤维素胆甾膜那篇给出量级参考：平行方向杨氏模量 11.18±0.80 MPa，垂直方向 7.90±1.50 MPa。问题是：把 D1 的手性比例变量叠加到这个取向变量上，强度差是「比例决定」还是「方向决定」，两者会不会互相掩盖。

**关键词**：加载方向, 法向剥离, 面内剪切, 介晶取向, 各向异性, 胆甾螺旋

**支撑证据**：

| 标识类型 | 标识 | 日期 | 题名/说明 | 核验层级 | 元数据已核实 |
|---|---|---|---|---|---|
| doi | 10.1021/acsami.6c06193 | 2026-06-17 | Tuning Adhesion through 3D Mesogen Alignment in Liquid Crystalline Elastomers | format_valid_local | 否 |
| doi | 10.1002/adom.202502728 | 2025-10-24 | Hierarchical Twist: Chirality Across Scales in Cellulose Cholesterics | format_valid_local | 否 |

**证据充分度**：0.7365 （证据 2 条，近期 2 条，标识合规 2 条，来源种类 1 类，元数据已核实 0 条，排序第 2）

### D3 · 手性结构表征与强度判据：螺旋螺距 / 手性信号与粘附强度的可复算对应

**为什么现在值得做**：【辅线 20%】要回答「比例是否真的改变强度」，必须有一个不靠主观判断的中间量。Small 2026 给出可照搬的做法：单组分 CPT 纳米纤维的螺旋螺距可由浓度连续调控，螺距变化带来细胞粘附效率 3.21 倍的调节，机制指向上手性选择性的蛋白吸附→黏着斑形成。MDPI Chemistry 2026 则证明普通环氧加入手性添加剂即可变成右旋螺旋、且交联度可区域化调控——这是把「手性比例」做成可加工样品的材料路径。本方向任务是把螺距/CD 信号与强度做成同一样品上的配对测量，避免用不同批次比较强弱。

**关键词**：螺旋螺距, 圆二色, 结构表征, 配对测量, 粘附强度判据, 手性环氧

**支撑证据**：

| 标识类型 | 标识 | 日期 | 题名/说明 | 核验层级 | 元数据已核实 |
|---|---|---|---|---|---|
| doi | 10.1002/smll.74236 | 2026-06-21 | Programmable Helical Periodicity in Single-Component Supramolecular Nanofibers | format_valid_local | 否 |
| doi | 10.3390/chemistry8020024 | 2026-02-13 | Encryption Using Cholesteric Liquid Crystal Epoxy Film with Regionally Tailored Cross-Linking | format_valid_local | 否 |

**证据充分度**：0.7365 （证据 2 条，近期 2 条，标识合规 2 条，来源种类 1 类，元数据已核实 0 条，排序第 3）

## 2. 导师确认

| 字段 | 值 |
|---|---|
| 确认人 | 杭州博士（暂用名） |
| 方式 | 口头 |
| 日期 | 2026-11-15 |
| 覆盖方向 | D1, D2, D3 |
| 意见 | 研究者寻友人本人提交：经研究者 2026-11-17 明确更正，本课题对象为**胶黏剂（胶水）本体**，不是 QCD 的胶球（glueball）；此前把『胶球』误读为粒子物理对象、据此建立的 CPT-胶球方向已作废。现行课题为『手性比例与上下左右方向对胶黏剂粘接强度的影响』，结构为：D1 主攻（55%）手性比例（对映体比例 / 同手性-异手性构型配对）对粘接强度的决定作用；D2 辅线（25%）上下左右方向（法向 peel/拉伸 vs 面内 lap shear/平行-垂直）对胶层强度的调制；D3 辅线（20%）手性结构表征与强度判据（螺旋螺距 / 手性信号与强度的配对测量）。『上下左右』在本课题中落实为可测加载与取向方向，不作为 CPT 定理推论。本记录由 researcher 寻友人据用户当面提供信息录入，导师姓名为暂用名，非导师本人电子签名；如需正式归档请导师核对后签署。确认日期按项目全局基准日 config.json::reference_date=2026-11-15 记录。 |
| 佐证引用 | 用户当面更正指令（2026-11-17）：『没让你研究所我的胶球那些，研究手性比例上下左右对胶水影响这么简单』——课题对象更正为胶黏剂本体，废弃 CPT/胶球方向；确认日对齐项目基准日 2026-11-15 |


## 3. 证据充分度汇总

| 方向 | 证据数 | 近期数 | 标识合规 | 元数据已核实 | 来源种类 | 近期比例 | 标识比例 | 充分度 | 排序 |
|---|---|---|---|---|---|---|---|---|---|
| D1 | 2 | 2 | 2 | 0 | 1 | 1.000 | 1.000 | 0.7365 | 1 |
| D2 | 2 | 2 | 2 | 0 | 1 | 1.000 | 1.000 | 0.7365 | 2 |
| D3 | 2 | 2 | 2 | 0 | 1 | 1.000 | 1.000 | 0.7365 | 3 |


## 4. Schema 校验结果

无校验问题。

## 5. 验收标准程序化断言

> 原始验收标准：每个方向有可查证的近期文献或事件支撑；导师口头/书面确认进入预检索

| 断言 | 通过 | 依据 |
|---|---|---|
| direction_count_in_2_3 | 是 | 实际方向数 3 |
| every_direction_has_motivation | 是 | 每个方向均有说明为什么现在值得做的动机文字 |
| every_direction_has_evidence | 是 | 证据数 [2, 2, 2] |
| every_evidence_has_machine_readable_identifier | 是 | 6/6 条证据具备可机读标识 |
| every_evidence_within_recent_window | 是 | 6/6 条证据在 24 个月窗口内（参考日 2026-11-15） |
| all_identifiers_format_valid | 是 | 全部标识符通过本地格式规则（不等于元数据已核实） |
| no_false_metadata_verification_claim | 是 | metadata_verified 仅在 Crossref 真实返回时置真 |
| supervisor_confirmation_complete | 是 | 导师确认校验问题 0 条 |
| confirmation_covers_all_directions | 是 | 覆盖 ['D1', 'D2', 'D3'] / 需要 ['D1', 'D2', 'D3'] |
| no_blocking_schema_errors | 是 | schema 错误 0 条 |
| no_duplicate_or_conflicting_evidence | 是 | 冲突 0 组，判重移除 0 条 |
| module_self_test_all_passed | 是 | 内嵌自测 79/79 通过 |
| structured_json_roundtrip | 是 | 方向记录 JSON 往返一致 |
| report_contains_all_directions | 是 | Markdown 报告包含全部方向标题与 id |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准，便于人工复核 |
| evidence_csv_row_count_matches | 是 | CSV 行数应等于证据数 6 |


## 6. 核验层级说明

| 层级 | 含义 |
|---|---|
| identifier_only | 存在可机读标识，尚未执行核验 |
| format_valid_local | 本地语法/校验位通过，未联网核对元数据 |
| crossref_verified | Crossref 返回 200 且解析出元数据 |
| network_unavailable | 尝试联网失败，如实记录 |
| not_found | 在线服务返回 404 |
| unverifiable | 无可机读标识，需人工补充 |

