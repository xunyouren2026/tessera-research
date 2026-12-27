# 阶段六：数据分析与解释（069–080）

> 渐进披露第二层。单步细节看 `NNN_slug/SKILL.md`，一次只读一步。

## 这个阶段做什么

对结果做描述统计、假设检验、假设检查与稳健性分析，解释阴性与失败分布，
写讨论与局限，经红队挑过度推断后按证据强度降级主张，最后导师确认结论强度。
出口产物：`080_approval.md`。这是 L3 判断智能（claims/rubric）的主战场。

## 步骤链

| 步 | slug | 产物 | 职责 |
|---|---|---|---|
| 069 | descriptive_stats | `069_descriptive.csv` | 准确率/召回/拒答/幻觉率 |
| 070 | hypothesis_testing | `070_tests.json` | 配对检验/McNemar，效应量与 CI |
| 071 | assumption_checks | `071_assumptions.json` | 独立性/样本量/多重校正 |
| 072 | sensitivity_analysis | `072_robustness.json` | 换口径/子集检验稳健性 |
| 073 | failure_distribution | `073_failure_figs/` | 失败分布图（目录型产物） |
| 074 | negative_result_interpretation | `074_negative.md` | 阴性结果原因 |
| 075 | baseline_comparison | `075_baseline_table.md` | 与已有工作对比定位 |
| 076 | discussion_chapter | `076_discussion.md` | 发现/文献关系/机制 |
| 077 | limitations_section | `077_limitations.md` | 样本/范围/主观性/版本依赖 |
| 078 | red_team_review | `078_redteam.md` | 红队挑过度推断 |
| 079 | claim_downgrade | `079_downgrade_log.json` | 按意见降级过强主张 |
| 080 | discussion_approval | `080_approval.md` | 导师确认结论强度（人工闸门） |

## 关键材料与 L3 智能层

- 070/071：检验方法与效应量须与 027 指标、030 样本量计划一致；
  数值内核内联实现（无 scipy），已知参考值自测通过
- 073：SVG 图由真实数据映射坐标，不是伪造图片
- 078/079 已有强度矩阵与 A→E 降级状态机。L3 的 `research_agent.claims` 复用同口径：
  ```bash
  python -m research_agent.claims --self-test
  python -m research_agent.claims --demo
  ```
  - 每条 claim 带证据链（source_url + 位置锚点 + quote 是否逐字核对）
  - rubric 是确定性规则：无证据→上限 E、缺来源/锚点→D、引文未核→C、单源→B
  - 只降不升，每次降级留痕；人工抽样只记录不替你做判断
  - claims.jsonl 用 append-only 哈希链，改动历史可被检测

## 人工闸门

`076`、`077`、`078`、`079`、`080`。结论强度未经导师确认不得写进论文。

## 失败回退

- 071 假设不满足 → 回 070 换检验或做校正，不得硬报 p 值
- 072 稳健性不成立 → 回 076 弱化结论，或回 060/061 补实验
- 078 红队指出过度推断 → 必须经 079 降级，不得原样留到讨论章节
- 080 未通过 → 回 076/077 继续修订

## 智能层接入

```bash
python -m research_agent next --goal analysis
python -m research_agent claims --demo
```
