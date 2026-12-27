# 步骤 053/100 · 环境快照（esnap-febc65ba5f0af5964de516fe）

- 版本标签：`v0.1-experiment`
- 快照 ID：`esnap-febc65ba5f0af5964de516fe`
- 规范化内容 SHA-256：`a677067d592f4504c9a1565bd791d3c285db836e6397da8c39cbde5bece65f88`
- 文件清单 SHA-256：`1652e389b1310309933d8f52787b19f90db9217a38e97d1c7df98e8ab361f0a1`
- 采集时间(UTC)：`2026-12-27T04:39:41+00:00`
- 数据来源：`SYNTHETIC_SELFTEST`
- 声明：`SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE`

## 1. 验收标准（来自 steps_data.py）

快照含 Python/OS/关键依赖/种子/硬件；与结果文件同版本提交

## 2. Python 运行时

| 字段 | 值 |
|---|---|
| api_version | 1013 |
| byteorder | little |
| collection_note | 以上字段在运行时向 sys / platform 真实询问，未在代码内写死 |
| default_encoding | utf-8 |
| executable | C:\Users\小冰\AppData\Local\DoubaoWork\User Data\sandbox_runtime\bases\443d029cf52a32ab98529bf54f395ce1\python\python.exe |
| filesystem_encoding | utf-8 |
| implementation_cache_tag | cpython-313 |
| implementation_hexversion | 51187952 |
| implementation_name | cpython |
| implementation_version | {"major":3,"micro":16,"minor":13,"releaselevel":"final","serial":0} |
| maxsize | 9223372036854775807 |
| maxsize_bits | 64 |
| python_compiler | MSC v.1944 64 bit (AMD64) |
| python_implementation | CPython |
| stdout_encoding | utf-8 |
| version | 3.13.16 (main, Oct 14 2026, 01:05:56) [MSC v.1944 64 bit (AMD64)] |
| version_info | {"major":3,"micro":16,"minor":13,"releaselevel":"final","serial":0} |

## 3. 操作系统（OS）与 CPU

| 字段 | 值 |
|---|---|
| architecture | ["64bit","WindowsPE"] |
| collection_note | 以上字段在运行时向 platform / os 真实询问，未在代码内写死 |
| cpu_count | 16 |
| cpu_count_note | os.cpu_count() 为逻辑处理器数；返回 None 时如实保留空值 |
| machine | AMD64 |
| node | DESKTOP-BKEK857 |
| os_name | nt |
| platform | Windows-10-10.0.18363-SP0 |
| platform_aliased | Windows-10-10.0.18363-SP0 |
| processor | AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD |
| release | 10 |
| system | Windows |
| uname | ["Windows","DESKTOP-BKEK857","10","10.0.18363","AMD64","AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD"] |
| version | 10.0.18363 |

## 4. 硬件（内存 / 磁盘）

| 字段 | 值 |
|---|---|
| byteorder | little |
| collection_policy | 仅用标准库探测；不可用字段如实标注 available=False 与原因 |
| cpu_count | 16 |
| disk.available | True |
| disk.free_bytes | 13957292032 |
| disk.method | shutil.disk_usage |
| disk.path | E:\research_project |
| disk.total_bytes | 264696229888 |
| disk.used_bytes | 250738937856 |
| disk.used_ratio | 0.947271 |
| memory.available | True |
| memory.available_bytes | 16332529664 |
| memory.method | ctypes.GlobalMemoryStatusEx |
| memory.total_bytes | 33684959232 |
| memory.used_bytes | 17352429568 |
| pointer_bits | 64 |

## 5. 关键依赖（真实版本探测）

| 模块 | 版本 | 状态 | 来源 | distribution |
|---|---|---|---|---|
| numpy | 2.5.5 | installed | importlib.metadata | numpy |
| pip | 26.2.1 | installed | importlib.metadata | pip |
| setuptools | （无版本号） | not_installed | not_found | setuptools |
| wheel | （无版本号） | not_installed | not_found | wheel |
| requests | （无版本号） | not_installed | not_found | requests |
| sympy | （无版本号） | not_installed | not_found | sympy |
| jsonschema | （无版本号） | not_installed | not_found | jsonschema |
| PyYAML | （无版本号） | not_installed | not_found | PyYAML |
| scipy | 1.18.1 | installed | importlib.metadata | scipy |
| pandas | （无版本号） | not_installed | not_found | pandas |
| typing_extensions | 4.16.0 | installed | importlib.metadata | typing_extensions |

标准库可定位情况：{"ctypes":true,"hashlib":true,"importlib.metadata":true,"json":true,"os":true,"platform":true,"shutil":true,"struct":true,"sys":true,"unicodedata":true}

## 6. 随机种子登记

| 种子名 | 值 | 来源 |
|---|---|---|
| bootstrap | 2026 | declared_by_researcher_in_input |
| dataloader | 7 | declared_by_researcher_in_input |
| global | 20261115 | declared_by_researcher_in_input |
| numpy | 42 | declared_by_researcher_in_input |
| python_random | 20261115 | declared_by_researcher_in_input |
| primary_seed | 20261115 | declared_by_researcher_in_input |
| framework_seed | 20261115 | research_agent.core.DEFAULT_CONFIG |

## 7. 环境变量（白名单记值，密钥类只记存在）

| 键 | 分类 | 存在 | 值 |
|---|---|---|---|
| PYTHONHASHSEED | research_whitelisted | False | <absent> |
| OMP_NUM_THREADS | research_whitelisted | False | <absent> |
| MKL_NUM_THREADS | research_whitelisted | False | <absent> |
| OPENBLAS_NUM_THREADS | research_whitelisted | False | <absent> |
| NUMEXPR_NUM_THREADS | research_whitelisted | False | <absent> |
| CUDA_VISIBLE_DEVICES | research_whitelisted | False | <absent> |
| PYTHONPATH | research_whitelisted | True | C:\Users\小冰\AppData\Local\DoubaoWork\Application\app\task-mode-resource\python-packages |
| VIRTUAL_ENV | research_whitelisted | False | <absent> |
| CONDA_DEFAULT_ENV | research_whitelisted | False | <absent> |
| LANG | research_whitelisted | False | <absent> |
| LC_ALL | research_whitelisted | False | <absent> |
| TZ | research_whitelisted | False | <absent> |
| PYTHONIOENCODING | research_whitelisted | True |  |
| RESEARCH_SEED | research_whitelisted | False | <absent> |
| OPENAI_API_KEY | secret | False | <existence_only> |
| HF_TOKEN | secret | False | <existence_only> |
| AWS_SECRET_ACCESS_KEY | secret | False | <existence_only> |
| GITHUB_TOKEN | secret | False | <existence_only> |
| ANTHROPIC_API_KEY | secret | False | <existence_only> |
| DATABASE_PASSWORD | secret | False | <existence_only> |
| API_SECRET | secret | False | <existence_only> |

## 8. 关键文件 SHA-256 清单

| 路径 | 角色 | SHA-256 | 字节 | 存在 |
|---|---|---|---|---|
| 053_environment_snapshot/SKILL.md | config | 8a2eceea09b5bfe850e4880d1a42aa7b91b79ce79f072db74fd23c3c40fc1271 | 2046 | True |
| research_agent/core.py | code | 90bd890cc2387078ac6426001bdbf6db9ce2d47631da0313e9c05356b4a2ae6b | 27640 | True |
| research_agent/io.py | code | efcb53fac6529eb1fa5ebf461bef414da8628bf1a2933b68cdd86da6ec4c9a72 | 8174 | True |
| research_agent/registry.py | code | 3d5b5f5780284fb0fbda679981d990e239139bbc4d8d2df58585403004a4f0cd | 6138 | True |
| research_agent/spec.py | code | 44f473c2d39451a5f3f2dba80da64b8c1ef0e2552bb919cbadb441aff52995a3 | 7555 | True |
| research_agent/verification.py | code | dd94187ab4b3548687c6eafb97825193c7e3902e8754250d133ec5fc402a9c83 | 8679 | True |
| selftest_inputs/053_input.json | config | e0638249e85cc8cfa082b5e424bd4dd59b037c290fd3c723729d3ce335270792 | 2348 | True |
| steps_data.py | data | 6ad8e63b450a881989ee5568f154a8a2292d56e80ad66563e83c192e6acc639c | 65832 | True |
| tests/check_step.py | code | f18d4f0dc579c0027553c572f5ec0af36179f24fa8d167a430ca14cb155e6cb0 | 5831 | True |

## 9. 版本绑定与双向一致性

| 字段 | 值 |
|---|---|
| snapshot_id | esnap-febc65ba5f0af5964de516fe |
| version_tag | v0.1-experiment |
| primary_seed | 20261115 |
| bidirectional_consistent | True |
| reference_count | 1 |
| direction_snapshot_to_result | 每条结果引用契约声明的快照 ID / 版本标签必须等于本快照 |
| direction_result_to_snapshot | 每个结果文件内引用的快照 ID / 版本标签必须等于本快照 |


| 结果文件 | 契约快照ID | 文件内快照ID | 契约标签 | 文件内标签 | 文件存在 | 一致 |
|---|---|---|---|---|---|---|
| selftest_inputs/053_result_reference.json | esnap-febc65ba5f0af5964de516fe | esnap-febc65ba5f0af5964de516fe | v0.1-experiment | v0.1-experiment | True | True |


## 10. 上游可用性与口径说明

| 字段 | 值 |
|---|---|
| available | True |
| file_count | 9 |
| paths | ["E:\\research_project\\052_pilot_run_outputs\\outputs\\052_run_outputs\\_index.json","E:\\research_project\\052_pilot_run_outputs\\outputs\\052_run_outputs\\determinism_report.json","E:\\research_project\\052_pilot_run_outputs\\outputs\\052_run_outputs\\environment.json","E:\\research_project\\052_pilot_run_outputs\\outputs\\052_run_outputs\\raw_outputs.csv","E:\\research_project\\052_pilot_run_outputs\\outputs\\052_run_outputs\\raw_outputs.json","E:\\research_project\\052_pilot_run_outputs\\outputs\\052_run_outputs\\raw_outputs.jsonl","E:\\research_project\\052_pilot_run_outputs\\outputs\\052_run_outputs\\README.md","E:\\research_project\\052_pilot_run_outputs\\outputs\\052_run_outputs\\report.txt","E:\\research_project\\052_pilot_run_outputs\\outputs\\052_run_outputs\\run_metadata.json"] |
| step | 52 |


- 「与结果文件同版本提交」以双向一致性校验落实：结果引用的快照 ID 必须等于本快照 ID，缺失即判不合格。
- 依赖版本探测不到时如实标记状态，不编造版本号；标识符格式或本地一致性通过不等于第三方认证。
- 自检（selftest）模式使用明确标注 SYNTHETIC 的合成材料，产物不是科研证据；真实模式要求研究者录入输入材料。
