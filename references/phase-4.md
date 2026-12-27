# 阶段四：数据/材料准备与系统实现（039–055）

> 渐进披露第二层。单步细节看 `NNN_slug/SKILL.md`，一次只读一步。

## 这个阶段做什么

采集并结构化原始数据，做人工抽检与规则修正，构建索引，实现基线与改进系统、
校验器、单测，构建并双人标注评估集形成金标准，全跑一次并记录环境快照与版本标签。
出口产物：`055_impl_chapter.md`。

## 步骤链

| 步 | slug | 产物 | 职责 |
|---|---|---|---|
| 039 | raw_data_collection | `039_raw_data/` | 采集原始数据/材料，清洗格式 |
| 040 | structuring_script | `040_structured/` | 结构化脚本，输出标准格式 |
| 041 | manual_spotcheck | `041_spotcheck.md` | 人工抽检，记录错误类型 |
| 042 | rule_correction | `042_structured_v2/` | 修正规则，重新生成 |
| 043 | index_building | `043_index/` | 关键词+向量索引 |
| 044 | baseline_implementation | `044_baseline/` | 基线实现 |
| 045 | core_validator | `045_validator/` | 核心校验器 |
| 046 | improved_implementation | `046_improved/` | 改进实现 |
| 047 | unit_tests | `047_tests/` | 单测：正常/边界/异常 |
| 048 | eval_set_construction | `048_eval_raw/` | 评估集：正例/边界/应拒答 |
| 049 | eval_set_annotation | `049_annotations_v1.json` | 人工标注评估集 |
| 050 | second_annotator | `050_agreement.json` | 第二标注者独立标注 |
| 051 | gold_standard | `051_gold.json` | 解决分歧，形成金标准 |
| 052 | pilot_run_outputs | `052_run_outputs/` | 基线/改进各跑一遍 |
| 053 | environment_snapshot | `053_env_snapshot.json` | 依赖/版本/种子/硬件 |
| 054 | version_tag | `054_tag.txt` | Git 提交与标签 v0.1-experiment |
| 055 | implementation_chapter | `055_impl_chapter.md` | 系统实现/方法章节 |

## 关键材料

- 039–043：真实原始数据；程序做结构化与索引，不替你采集、不编造数据
- 044/046：基线与改进实现可由代码生成骨架，但**研究逻辑必须由研究者填写**；
  本流程的 100 个步骤实现是"流程软件"，不是你的研究系统
- 048–051：评估集标注由人完成；金标准分歧须有解决记录
- 053/054：环境快照与版本标签是复现性证据，需真实执行环境的哈希

> 注意：`054` 需要 Git。当前项目未初始化 Git 仓库时该步如实记为待办，
> 程序不擅自 `git init` 或提交——是否建仓由你决定。

## 人工闸门

`041`、`049`、`050`、`051`。金标准未定不得进入正式实验。

## 失败回退

- 041 抽检错误率高 → 回 040 修结构化脚本，再 042 重生成
- 047 单测不过 → 回 044/045/046 修实现，不允许跳过测试全跑
- 050 一致性低 → 回 049 重标，必要时回 048 修评估集
- 052 基线/改进环境变量不一致 → 回 053 重做环境快照

## 智能层接入

```bash
python -m research_agent next --goal experiment --from 39
```
