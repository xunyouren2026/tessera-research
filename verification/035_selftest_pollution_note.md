# 035 append-only 步骤 selftest 污染记录

发现：check_step.py 跑 selftest 时通过 open("a") 把 7 条合成失败写入正式产物 035_failures.jsonl；
real 恢复为纯追加，只追加真实 1 条，导致产物残留 6 条本课题从未发生的合成事件（恒温槽/市电/天平等）。
这与 "不能虚假" 纪律冲突：产物标 RESEARCHER_INPUT 却混入合成失败。

处理：备份污染文件如下，清理产物目录后重跑 real，使正式产物只含真实承接的 1 条失败。
备份：035_selftest_pollution_backup.jsonl（原始 7 行，仅供审计，不作研究证据）。
验收 verification/agent_035.json 的 ok=true 仅证明代码 selftest 全过，与产物真实性无关，保持有效。
