# 差异点清单（逐条对应研究问题）

每个差异均绑定到输入中真实存在的研究问题 ID；前后参数 diff 与程序化
参数对比结果一致。未声明的额外改进由检测环节显式拦截。

| 差异 ID | 描述 | 研究问题 ID | 研究问题标题 | 影响字段 | before | after | 类型 |
|---|---|---|---|---|---|---|---|
| D1 | 在 044 基线原始词频(multinomial count)特征上引入平滑 IDF×次线性词频的 TF-IDF 加权（feature_weighting: count→tfidf），使 043 corpus 中判别性术语（同手性/外消旋/儿茶酚等）权重高于常见词；FIT 与 PREDICT 两阶段同时生效；新增 compute_idf/tfidf_weighted_counts 代码路径。 | RQ-01 | 手性配对比例对搭接剪切粘接强度的主效应能否被检出 | feature_weighting | count | tfidf | parameter_and_code_path |
| D2 | 把按类文档数估计的经验先验改为类别均衡先验（prior_mode: empirical→balanced，每类取 ln(1/类别数)），缓解 chinese_claim 相对 english_ref 的多数类偏斜；对应 κ 未达标后对类别不平衡的改善演练；新增 balanced_log_prior 代码路径。 | RQ-04 | 断口标注一致性 κ 未达标后的协议改进 | prior_mode | empirical | balanced | parameter_and_code_path |
| D3 | 在训练集固定候选网格上搜索决策偏置并作用于逐条打分（calibration_mode: none→grid_search），基线不含任何阈值校准；演练方向性表述判别边界的可校准性；新增 calibrate_threshold 代码路径。 | RQ-02 | 相对取向角对粘接各向异性的影响 | calibration_mode | none | grid_search | parameter_and_code_path |
| D4 | 把置信度 softmax 温度由 1.0 调为 0.8（confidence_temperature: 1.0→0.8），对 log 分数先做温度缩放再稳定归一化，演练共识主张判别置信度的表达；新增 temperature_softmax 代码路径。 | RQ-03 | 儿茶酚/多巴胺官能化对水下-组织粘附的增强作用 | confidence_temperature | 1 | 0.8 | parameter_and_code_path |


## 程序化参数 diff（基线 -> 改进）

| 字段 | 差异 ID | before | after |
|---|---|---|---|
| calibration_mode | D3 | none | grid_search |
| confidence_temperature | D4 | 1 | 0.8 |
| feature_weighting | D1 | count | tfidf |
| prior_mode | D2 | empirical | balanced |


## 代码路径 diff（新增顶层函数）

新增函数：balanced_log_prior, calibrate_threshold, compute_idf, fingerprint_of, fit_improved_model, predict_weighted, score_weighted, temperature_softmax, tfidf_weighted_counts。

```diff
--- 044_baseline_cli.py
+++ improved_program.py
@@ -1,18 +1,21 @@
-def build_vocabulary(train_samples, params)
+def balanced_log_prior(labels, class_doc_count, n_train, alpha, mode)
+def calibrate_threshold(model, train_samples, params, labels)
 def compute(samples, params)
+def compute_idf(train_samples, params)
 def deterministic_split(samples, params)
-def fingerprint(model, result, code_path)
-def fit_model(train_samples, labels, params)
+def fingerprint_of(model, result)
+def fit_improved_model(train_samples, labels, params)
 def main(argv)
 def normalize_text(text, lowercase)
-def predict_tokens(model, tokens, tie_break)
+def predict_weighted(model, tokens, params)
 def render_csv(records)
 def render_jsonl(records)
 def render_md(result)
-def score_tokens(model, tokens, label)
+def score_weighted(model, tokens, label)
 def serialize(obj)
 def sha256_bytes(payload)
-def softmax(log_scores)
+def temperature_softmax(log_scores, temperature)
+def tfidf_weighted_counts(tokens, idf)
 def token_counts(tokens)
 def tokenize(text, params)
-def write_all(out_dir, result, model, code_path)
+def write_all(out_dir, result, model)
```

## 检测结论

- 实际差异集合：D1, D2, D3, D4
- 声明差异集合：D1, D2, D3, D4
- 未声明改进：无
- 悬空（研究问题 ID 不存在）：无
- 前后 diff 不符：无
- 差异覆盖度：1.0
- 守恒：是
