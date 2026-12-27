# 008 四维可行性评估记录

- 项目：科研智能体可验证流程研究（可行性评估自检材料）
- 参考日期：2026-11-15
- 数据来源：SYNTHETIC_SELFTEST
- 数据声明：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE
- 生成时间（UTC）：2026-12-27T04:56:23+00:00
- 总体评分：0.882377；分类：above_high_reference

> 本文件由程序渲染。评分、风险等级、合规清单、资源组合均由输入数值计算得到；程序不代写可行性结论，不代替伦理审批，也不把清单已生成说成审查已通过。

## 1. 四维量化评分

| 维度 | 权重 | 加权得分 | 分类 | 指标数 |
|---|---|---|---|---|
| 数据可行性 | 0.3 | 0.968889 | above_high_reference | 3 |
| 算力可行性 | 0.25 | 0.820000 | above_high_reference | 3 |
| 时间可行性 | 0.2 | 0.848684 | above_high_reference | 2 |
| 伦理可行性 | 0.25 | 0.867895 | above_high_reference | 3 |

### 数据可行性

| 指标 | 原始值 | 基准 | 方法 | 高优 | 权重 | 归一化 | 可复算 |
|---|---|---|---|---|---|---|---|
| 可获取样本量 | 1200 | 1000 | benchmark | 是 | 0.4 | 1.000000 | 1.000000 |
| 标注覆盖率 | 0.82 | 0.9 | benchmark | 是 | 0.35 | 0.911111 | 0.911111 |
| 字段缺失率 | 0.07 | 0.1 | benchmark | 否 | 0.25 | 1.000000 | 1.000000 |

### 算力可行性

| 指标 | 原始值 | 基准 | 方法 | 高优 | 权重 | 归一化 | 可复算 |
|---|---|---|---|---|---|---|---|
| 可用 GPU 小时 | 480 | 500 | benchmark | 是 | 0.5 | 0.960000 | 0.960000 |
| 吞吐分段评分 | 60 | 0 | piecewise | 是 | 0.3 | 0.800000 | 0.800000 |
| 利用率逻辑评分 | 0.5 | 0 | logistic | 是 | 0.2 | 0.500000 | 0.500000 |

### 时间可行性

| 指标 | 原始值 | 基准 | 方法 | 高优 | 权重 | 归一化 | 可复算 |
|---|---|---|---|---|---|---|---|
| 进度缓冲比例 | 0.75 | 1 | benchmark | 是 | 0.5 | 0.750000 | 0.750000 |
| 里程碑按期率 | 0.9 | 0.95 | benchmark | 是 | 0.5 | 0.947368 | 0.947368 |

### 伦理可行性

| 指标 | 原始值 | 基准 | 方法 | 高优 | 权重 | 归一化 | 可复算 |
|---|---|---|---|---|---|---|---|
| 知情同意覆盖率 | 0.95 | 1 | benchmark | 是 | 0.4 | 0.950000 | 0.950000 |
| 去标识化比例 | 0.88 | 0.95 | benchmark | 是 | 0.3 | 0.926316 | 0.926316 |
| 伦理审查周期天数 | 20 | 14 | benchmark | 否 | 0.3 | 0.700000 | 0.700000 |

从归一化字段复算各维：[0.968889, 0.82, 0.848684, 0.867895]；复算总体：0.882377

## 2. 风险矩阵（可能性 × 影响）

| 风险 | 维度 | 可能性 | 影响 | 乘积 | 等级 | 绑定替代路径 |
|---|---|---|---|---|---|---|
| RK1 | data | 4 | 4 | 16 | critical | AL1,AL2 |
| RK2 | ethics | 3 | 5 | 15 | critical | AL3 |
| RK3 | data | 3 | 3 | 9 | medium | AL4 |
| RK4 | compute | 2 | 5 | 10 | high | AL5 |
| RK5 | time | 2 | 2 | 4 | low | - |
| RK6 | data | 4 | 2 | 8 | medium | AL6 |

矩阵单元格数：25；风险数：6；期望乘积：10.333333；最大乘积：16

| 等级 | 数量 |
|---|---|
| low | 1 |
| medium | 2 |
| high | 1 |
| critical | 2 |


### 2.1 5x5 矩阵非零单元

| 可能性 | 影响 | 乘积 | 风险数 |
|---|---|---|---|
| 2 | 2 | 4 | 1 |
| 2 | 5 | 10 | 1 |
| 3 | 3 | 9 | 1 |
| 3 | 5 | 15 | 1 |
| 4 | 2 | 8 | 1 |
| 4 | 4 | 16 | 1 |


## 3. 高风险项替代路径与闭环

| 风险 | 原等级 | 原乘积 | 替代路径 | 最小残余乘积 | 降级闭环 |
|---|---|---|---|---|---|
| RK1 | critical | 16 | AL1,AL2 | 4 | 是 |
| RK2 | critical | 15 | AL3 | 4 | 是 |
| RK4 | high | 10 | AL5 | 2 | 是 |


| 替代路径 | 风险 | 可能性缓解 | 影响缓解 | 残余可能性 | 残余影响 | 残余乘积 | 闭环 |
|---|---|---|---|---|---|---|---|
| AL1 | RK1 | 0.6 | 0.5 | 2 | 2 | 4 | 是 |
| AL2 | RK1 | 0.4 | 0.3 | 2 | 3 | 6 | 是 |
| AL3 | RK2 | 0.5 | 0.6 | 2 | 2 | 4 | 是 |
| AL4 | RK3 | 0.5 | 0.5 | 2 | 2 | 4 | 是 |
| AL5 | RK4 | 0.5 | 0.5 | 1 | 2 | 2 | 是 |
| AL6 | RK6 | 0.4 | 0.4 | 2 | 1 | 2 | 是 |


## 4. 伦理触发器与合规清单

命中触发器：['E01', 'E03', 'E07', 'E09']；清单条目：14；必需条目：10；必需已录证据：10；证据覆盖率：1.0

| 触发器 | 标签 | 命中 | 命中标记 | any_flags |
|---|---|---|---|---|
| E01 | 人类受试者 | 是 | involves_human_subjects,human_participants | involves_human_subjects,human_participants,patient_data |
| E02 | 动物实验 | 否 | - | involves_animals,animal_model |
| E03 | 敏感个人数据 | 是 | sensitive_personal_data,pii | sensitive_personal_data,pii,phi |
| E04 | 健康医疗数据 | 否 | - | health_data,medical_records |
| E05 | 未成年人或弱势群体 | 否 | - | minors,vulnerable_group |
| E06 | 遗传或生物识别数据 | 否 | - | genetic_data,biometric_data |
| E07 | 跨境数据传输 | 是 | cross_border_transfer | cross_border_transfer,third_country_transfer |
| E08 | 二次利用或同意豁免 | 否 | - | secondary_use,consent_waiver |
| E09 | 隐私影响 | 是 | privacy_sensitive | privacy_sensitive,public_release |


| 条目 | 触发器 | 要求 | 期望证据 | 必需 | 证据引用 | 状态 |
|---|---|---|---|---|---|---|
| C01-IRB | E01 | 伦理审查委员会审批编号 | irb_approval_ref | 是 | irb/approval-2026-0417 | evidence_recorded |
| C01-CONSENT | E01 | 知情同意书模板与签署记录 | consent_form_ref | 是 | docs/consent-form-v3 | evidence_recorded |
| C01-WITHDRAW | E01 | 受试退出与数据删除流程 | withdrawal_sop_ref | 是 | sop/withdrawal-v1 | evidence_recorded |
| C01-DEID | E01 | 去标识化处理说明 | deid_note_ref | 否 | notes/deidentification-v2 | evidence_recorded |
| C03-MINIMIZE | E03 | 数据最小化与目的限定说明 | minimization_ref | 是 | docs/data-minimization-v1 | evidence_recorded |
| C03-ENCRYPT | E03 | 静态与传输加密配置 | encryption_ref | 是 | infra/encryption-at-rest | evidence_recorded |
| C03-ACCESS | E03 | 访问控制矩阵与权限审计 | access_ref | 是 | iam/access-control-matrix | evidence_recorded |
| C03-RETENTION | E03 | 数据留存与销毁策略 | retention_ref | 否 | policy/retention-v1 | evidence_recorded |
| C07-TIA | E07 | 传输影响评估（TIA） | tia_ref | 是 | legal/transfer-impact-v1 | evidence_recorded |
| C07-LOCAL | E07 | 数据本地化或等效保护方案 | localization_ref | 是 | infra/data-localization-v1 | evidence_recorded |
| C07-CONTRACT | E07 | 标准合同条款或约束性公司规则 | contract_ref | 否 | legal/scc-v2 | evidence_recorded |
| C09-NOTICE | E09 | 隐私告知与主体权利响应渠道 | privacy_notice_ref | 是 | docs/privacy-notice-v2 | evidence_recorded |
| C09-DPIA | E09 | 数据保护影响评估（DPIA） | dpia_ref | 是 | legal/dpia-2026-02 | evidence_recorded |
| C09-AUDIT | E09 | 处理活动记录与定期审计 | audit_ref | 否 | audit/log-review-v1 | evidence_recorded |


## 5. 资源约束求解

| 方法 | 选中任务 | 任务数 | 总价值 | 分数上界 | 差值 | 可行 |
|---|---|---|---|---|---|---|
| exact_subset_enumeration | T1,T2,T3,T5,T7 | 5 | 185.000000 | 193.333333 | 8.333333 | 是 |
| greedy_ratio | T2,T5,T7,T1,T3 | 5 | 185.000000 | 193.333333 | 8.333333 | 是 |


| 资源 | 容量 | 精确解消耗 | 贪心解消耗 |
|---|---|---|---|
| gpu_hours | 480 | 400 | 400 |
| person_months | 12 | 12 | 12 |
| budget_k | 60 | 50 | 50 |
| storage_tb | 8 | 7 | 7 |


## 6. 敏感性分析（逐维权重扰动）

扰动幅度 δ=0.05；基线评分=0.882377；分类=above_high_reference；翻转次数=0

| 维度 | 方向 | 扰动权重 | 重归一权重 | 复算评分 | 复算分类 | 翻转 |
|---|---|---|---|---|---|---|
| compute | minus | 0.2 | 0.210526 | 0.88566 | above_high_reference | 否 |
| compute | plus | 0.3 | 0.285714 | 0.879407 | above_high_reference | 否 |
| data | minus | 0.25 | 0.263158 | 0.877824 | above_high_reference | 否 |
| data | plus | 0.35 | 0.333333 | 0.886497 | above_high_reference | 否 |
| ethics | minus | 0.2 | 0.210526 | 0.883139 | above_high_reference | 否 |
| ethics | plus | 0.3 | 0.285714 | 0.881688 | above_high_reference | 否 |
| time | minus | 0.15 | 0.157895 | 0.884151 | above_high_reference | 否 |
| time | plus | 0.25 | 0.238095 | 0.880773 | above_high_reference | 否 |


## 7. 验收标准（程序化复核用）

> 原始验收标准：四维各有量化或明确判断；高风险项有替代路径；伦理涉及人/动物/敏感数据时触发合规清单

## 8. 口径说明

- 评分为阈值映射出的中性分类，不等于对课题可行性的最终判断。
- 合规清单状态仅区分已录证据与待补，伦理审批属于人工环节。
- 资源求解只给出给定容量下的可复算任务组合，不代表资源已落实。
- 自检（selftest）模式产物携带 SYNTHETIC 声明，不是科研结论。
