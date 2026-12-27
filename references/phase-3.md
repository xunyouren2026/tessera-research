# 阶段三：研究设计与预实验（026–038）

> 渐进披露第二层。单步细节看 `NNN_slug/SKILL.md`，一次只读一步。

## 这个阶段做什么

把研究问题操作化成可测量的变量与指标，设计对照条件、数据源与样本量，
用双人标注协议校准，跑小样本预实验并记录失败点，最后修订并由导师确认设计。
出口产物：`038_approval.md`。

## 步骤链

| 步 | slug | 产物 | 职责 |
|---|---|---|---|
| 026 | operationalization | `026_variables.json` | 自/因/控制变量与评估指标 |
| 027 | metric_definition | `027_metrics.md` | 指标与计算公式 |
| 028 | condition_design | `028_conditions.json` | 基线/改进/人工参考等对照 |
| 029 | data_source_design | `029_data_plan.md` | 数据来源与采集方式 |
| 030 | power_analysis | `030_power.md` | 样本量/统计功效估算 |
| 031 | annotation_protocol_v1 | `031_annotation_v1.md` | 标注规范与歧义处理 |
| 032 | interannotator_pilot | `032_kappa.json` | 双人预标注，Cohen's kappa |
| 033 | annotation_protocol_v2 | `033_annotation_v2.md` | 修订手册，消除歧义 |
| 034 | pilot_experiment | `034_pilot_logs/` | 小样本跑通完整链路 |
| 035 | failure_point_log | `035_failures.jsonl` | 预实验失败点（只增不减） |
| 036 | design_revision | `036_design_v2.md` | 按失败点调整设计 |
| 037 | method_chapter_draft | `037_method_chapter.md` | 研究设计章节 |
| 038 | design_approval | `038_approval.md` | 导师确认设计（人工闸门） |

## 关键材料

- 026–030：来自阶段二的 RQ 与 gap；样本量计算所用效应量须有出处，不由程序拍定
- 031–033：真实双人标注结果；kappa 由程序算，标注由人做
- 034/035：**失败点是负资产也是真资产**。035 的失败记录只增不减，
  是 L4 negative constraints 的数据源之一（见 `research_agent.state.build_negative_constraints`）

## 人工闸门

`027`、`028`、`029`、`030`、`032`、`036`、`038`。
`038` 未确认前不得进入正式实验阶段。

## 失败回退

- 030 样本量超出可得数据 → 回 006 收窄 RQ 或 027 换更敏感的指标
- 032 kappa 过低 → 回 031 重写标注规范，再 033 修订
- 035 失败点 filed 后 → 必须经 036 设计修订消化，不得带着已知失败点直接开跑
- 038 未通过 → 回 036 继续修订

## 智能层接入

```bash
python -m research_agent next --goal design --domain "<领域>"
python -m research_agent state --constraints   # 查看历史失败转成的 negative constraints
```
