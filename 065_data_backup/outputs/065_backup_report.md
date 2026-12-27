# 065 数据备份与校验和登记记录

- 生成时间（UTC）：2026-12-27T04:27:26+00:00
- 数据来源：SYNTHETIC_SELFTEST
- 数据声明：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE
- 分块大小：65536 字节；最少介质副本：2
- 原始验收标准：备份后哈希比对一致；异地/异介质一份；校验和登记

> 本文件由程序渲染；源文件、备份路径、介质标识、校验和均来自真实执行结果。程序不代写研究内容。

## 1. 备份清单（源文件）

| 条目 ID | 源路径 | 编码 | 字节数 | 源 SHA-256 |
|---|---|---|---|---|
| SRC-001 | source/raw/measurements_001.csv | utf-8 | 126 | c91fbd3c208aaee90d360cd1aa471cd1f4861da55c7fe8adde925acd72084047 |
| SRC-002 | source/raw/field_notes_002.md | utf-8 | 172 | be50d124d98b89405d703d27ecddec168bba769a77149b926c7a8bfce0313f07 |
| SRC-003 | source/raw/spectra_003.bin | base64 | 11 | d968d5d3ac03622040adbc8b5477ea2429dc9567d574a68824a43828e0566b62 |
| SRC-004 | source/raw/run_config_004.json | utf-8 | 101 | 9af3988487fcf6d193e9f03b5035f61c8479d1c63849c7da03a053785e38e74e |
| SRC-005 | source/raw/seed_bytes_005.hex | hex | 11 | d968d5d3ac03622040adbc8b5477ea2429dc9567d574a68824a43828e0566b62 |

## 2. 介质/位置声明

| 介质标识 | 标签 | 位置 | 类型 | 异地 | 目标目录 |
|---|---|---|---|---|---|
| MEDIA_LOCAL_DISK_A | 本地磁盘阵列 A | onprem/rack-01/ssd-a | ssd | 否 | backups/MEDIA_LOCAL_DISK_A |
| MEDIA_OFFSITE_TAPE_B | 异地磁带库 B | offsite/dc-02/tape-b | lto-tape | 是 | backups/MEDIA_OFFSITE_TAPE_B |
| MEDIA_CLOUD_OBJECT_C | 对象存储桶 C | cloud/region-03/bucket-c | object-storage | 是 | backups/MEDIA_CLOUD_OBJECT_C |

## 3. 备份条目（复制后逐条哈希比对）

| 条目 ID | 介质 | 源路径 | 备份路径 | 字节数 | 状态 | 哈希一致 |
|---|---|---|---|---|---|---|
| SRC-001-MEDIA_LOCAL_DISK_A | MEDIA_LOCAL_DISK_A | source/raw/measurements_001.csv | backups/MEDIA_LOCAL_DISK_A/raw/measurements_001.csv | 126 | copied_verified | 是 |
| SRC-002-MEDIA_LOCAL_DISK_A | MEDIA_LOCAL_DISK_A | source/raw/field_notes_002.md | backups/MEDIA_LOCAL_DISK_A/raw/field_notes_002.md | 172 | copied_verified | 是 |
| SRC-003-MEDIA_LOCAL_DISK_A | MEDIA_LOCAL_DISK_A | source/raw/spectra_003.bin | backups/MEDIA_LOCAL_DISK_A/raw/spectra_003.bin | 11 | copied_verified | 是 |
| SRC-004-MEDIA_LOCAL_DISK_A | MEDIA_LOCAL_DISK_A | source/raw/run_config_004.json | backups/MEDIA_LOCAL_DISK_A/raw/run_config_004.json | 101 | copied_verified | 是 |
| SRC-005-MEDIA_LOCAL_DISK_A | MEDIA_LOCAL_DISK_A | source/raw/seed_bytes_005.hex | backups/MEDIA_LOCAL_DISK_A/raw/seed_bytes_005.hex | 11 | copied_verified | 是 |
| SRC-001-MEDIA_OFFSITE_TAPE_B | MEDIA_OFFSITE_TAPE_B | source/raw/measurements_001.csv | backups/MEDIA_OFFSITE_TAPE_B/raw/measurements_001.csv | 126 | copied_verified | 是 |
| SRC-002-MEDIA_OFFSITE_TAPE_B | MEDIA_OFFSITE_TAPE_B | source/raw/field_notes_002.md | backups/MEDIA_OFFSITE_TAPE_B/raw/field_notes_002.md | 172 | copied_verified | 是 |
| SRC-003-MEDIA_OFFSITE_TAPE_B | MEDIA_OFFSITE_TAPE_B | source/raw/spectra_003.bin | backups/MEDIA_OFFSITE_TAPE_B/raw/spectra_003.bin | 11 | copied_verified | 是 |
| SRC-004-MEDIA_OFFSITE_TAPE_B | MEDIA_OFFSITE_TAPE_B | source/raw/run_config_004.json | backups/MEDIA_OFFSITE_TAPE_B/raw/run_config_004.json | 101 | copied_verified | 是 |
| SRC-005-MEDIA_OFFSITE_TAPE_B | MEDIA_OFFSITE_TAPE_B | source/raw/seed_bytes_005.hex | backups/MEDIA_OFFSITE_TAPE_B/raw/seed_bytes_005.hex | 11 | copied_verified | 是 |
| SRC-001-MEDIA_CLOUD_OBJECT_C | MEDIA_CLOUD_OBJECT_C | source/raw/measurements_001.csv | backups/MEDIA_CLOUD_OBJECT_C/raw/measurements_001.csv | 126 | copied_verified | 是 |
| SRC-002-MEDIA_CLOUD_OBJECT_C | MEDIA_CLOUD_OBJECT_C | source/raw/field_notes_002.md | backups/MEDIA_CLOUD_OBJECT_C/raw/field_notes_002.md | 172 | copied_verified | 是 |
| SRC-003-MEDIA_CLOUD_OBJECT_C | MEDIA_CLOUD_OBJECT_C | source/raw/spectra_003.bin | backups/MEDIA_CLOUD_OBJECT_C/raw/spectra_003.bin | 11 | copied_verified | 是 |
| SRC-004-MEDIA_CLOUD_OBJECT_C | MEDIA_CLOUD_OBJECT_C | source/raw/run_config_004.json | backups/MEDIA_CLOUD_OBJECT_C/raw/run_config_004.json | 101 | copied_verified | 是 |
| SRC-005-MEDIA_CLOUD_OBJECT_C | MEDIA_CLOUD_OBJECT_C | source/raw/seed_bytes_005.hex | backups/MEDIA_CLOUD_OBJECT_C/raw/seed_bytes_005.hex | 11 | copied_verified | 是 |

## 4. 校验和登记

- 聚合清单指纹：6d73753c8ba1fc1939b706bc1cdd8d8efd57c9d0a57e76c79c251ab2bd93a6de
- 聚合算法：sha256 of sorted 'entry_id|media_id|source_sha256|backup_sha256|size_bytes|status' joined by newline
- 校验和文件：065_checksums.sha256（每行格式：<小写 sha256>  两个空格  <相对 outputs 的备份路径>）

| 登记 ID | 介质 | 备份路径 | SHA-256 |
|---|---|---|---|
| CHK-SRC-001-MEDIA_LOCAL_DISK_A | MEDIA_LOCAL_DISK_A | backups/MEDIA_LOCAL_DISK_A/raw/measurements_001.csv | c91fbd3c208aaee90d360cd1aa471cd1f4861da55c7fe8adde925acd72084047 |
| CHK-SRC-002-MEDIA_LOCAL_DISK_A | MEDIA_LOCAL_DISK_A | backups/MEDIA_LOCAL_DISK_A/raw/field_notes_002.md | be50d124d98b89405d703d27ecddec168bba769a77149b926c7a8bfce0313f07 |
| CHK-SRC-003-MEDIA_LOCAL_DISK_A | MEDIA_LOCAL_DISK_A | backups/MEDIA_LOCAL_DISK_A/raw/spectra_003.bin | d968d5d3ac03622040adbc8b5477ea2429dc9567d574a68824a43828e0566b62 |
| CHK-SRC-004-MEDIA_LOCAL_DISK_A | MEDIA_LOCAL_DISK_A | backups/MEDIA_LOCAL_DISK_A/raw/run_config_004.json | 9af3988487fcf6d193e9f03b5035f61c8479d1c63849c7da03a053785e38e74e |
| CHK-SRC-005-MEDIA_LOCAL_DISK_A | MEDIA_LOCAL_DISK_A | backups/MEDIA_LOCAL_DISK_A/raw/seed_bytes_005.hex | d968d5d3ac03622040adbc8b5477ea2429dc9567d574a68824a43828e0566b62 |
| CHK-SRC-001-MEDIA_OFFSITE_TAPE_B | MEDIA_OFFSITE_TAPE_B | backups/MEDIA_OFFSITE_TAPE_B/raw/measurements_001.csv | c91fbd3c208aaee90d360cd1aa471cd1f4861da55c7fe8adde925acd72084047 |
| CHK-SRC-002-MEDIA_OFFSITE_TAPE_B | MEDIA_OFFSITE_TAPE_B | backups/MEDIA_OFFSITE_TAPE_B/raw/field_notes_002.md | be50d124d98b89405d703d27ecddec168bba769a77149b926c7a8bfce0313f07 |
| CHK-SRC-003-MEDIA_OFFSITE_TAPE_B | MEDIA_OFFSITE_TAPE_B | backups/MEDIA_OFFSITE_TAPE_B/raw/spectra_003.bin | d968d5d3ac03622040adbc8b5477ea2429dc9567d574a68824a43828e0566b62 |
| CHK-SRC-004-MEDIA_OFFSITE_TAPE_B | MEDIA_OFFSITE_TAPE_B | backups/MEDIA_OFFSITE_TAPE_B/raw/run_config_004.json | 9af3988487fcf6d193e9f03b5035f61c8479d1c63849c7da03a053785e38e74e |
| CHK-SRC-005-MEDIA_OFFSITE_TAPE_B | MEDIA_OFFSITE_TAPE_B | backups/MEDIA_OFFSITE_TAPE_B/raw/seed_bytes_005.hex | d968d5d3ac03622040adbc8b5477ea2429dc9567d574a68824a43828e0566b62 |
| CHK-SRC-001-MEDIA_CLOUD_OBJECT_C | MEDIA_CLOUD_OBJECT_C | backups/MEDIA_CLOUD_OBJECT_C/raw/measurements_001.csv | c91fbd3c208aaee90d360cd1aa471cd1f4861da55c7fe8adde925acd72084047 |
| CHK-SRC-002-MEDIA_CLOUD_OBJECT_C | MEDIA_CLOUD_OBJECT_C | backups/MEDIA_CLOUD_OBJECT_C/raw/field_notes_002.md | be50d124d98b89405d703d27ecddec168bba769a77149b926c7a8bfce0313f07 |
| CHK-SRC-003-MEDIA_CLOUD_OBJECT_C | MEDIA_CLOUD_OBJECT_C | backups/MEDIA_CLOUD_OBJECT_C/raw/spectra_003.bin | d968d5d3ac03622040adbc8b5477ea2429dc9567d574a68824a43828e0566b62 |
| CHK-SRC-004-MEDIA_CLOUD_OBJECT_C | MEDIA_CLOUD_OBJECT_C | backups/MEDIA_CLOUD_OBJECT_C/raw/run_config_004.json | 9af3988487fcf6d193e9f03b5035f61c8479d1c63849c7da03a053785e38e74e |
| CHK-SRC-005-MEDIA_CLOUD_OBJECT_C | MEDIA_CLOUD_OBJECT_C | backups/MEDIA_CLOUD_OBJECT_C/raw/seed_bytes_005.hex | d968d5d3ac03622040adbc8b5477ea2429dc9567d574a68824a43828e0566b62 |

## 5. 归档清单

| 介质 | 格式 | 归档路径 | 成员数 | 归档 SHA-256 | 读回校验 |
|---|---|---|---|---|---|
| MEDIA_LOCAL_DISK_A | tar.gz | archives/MEDIA_LOCAL_DISK_A.tar.gz | 5 | 0a90257da0ceafca78fe02b6e70c9aa38ab8fb9bdc999d141c42796ed00a8b24 | 是 |
| MEDIA_LOCAL_DISK_A | zip | archives/MEDIA_LOCAL_DISK_A.zip | 5 | 85ffdd4dd36ef468a9159776062ab25557726b290e7430b4b70e05d32078b891 | 是 |
| MEDIA_OFFSITE_TAPE_B | tar.gz | archives/MEDIA_OFFSITE_TAPE_B.tar.gz | 5 | 0a90257da0ceafca78fe02b6e70c9aa38ab8fb9bdc999d141c42796ed00a8b24 | 是 |
| MEDIA_OFFSITE_TAPE_B | zip | archives/MEDIA_OFFSITE_TAPE_B.zip | 5 | 85ffdd4dd36ef468a9159776062ab25557726b290e7430b4b70e05d32078b891 | 是 |
| MEDIA_CLOUD_OBJECT_C | tar.gz | archives/MEDIA_CLOUD_OBJECT_C.tar.gz | 5 | 0a90257da0ceafca78fe02b6e70c9aa38ab8fb9bdc999d141c42796ed00a8b24 | 是 |
| MEDIA_CLOUD_OBJECT_C | zip | archives/MEDIA_CLOUD_OBJECT_C.zip | 5 | 85ffdd4dd36ef468a9159776062ab25557726b290e7430b4b70e05d32078b891 | 是 |

## 6. 恢复演练

| 介质 | 解包目录 | 比对文件数 | 全部一致 |
|---|---|---|---|
| MEDIA_LOCAL_DISK_A | restore/MEDIA_LOCAL_DISK_A/zip | 5 | 是 |
| MEDIA_OFFSITE_TAPE_B | restore/MEDIA_OFFSITE_TAPE_B/zip | 5 | 是 |
| MEDIA_CLOUD_OBJECT_C | restore/MEDIA_CLOUD_OBJECT_C/zip | 5 | 是 |

## 7. 备份守恒与完整性复核

| 介质 | 备份文件数 | 源文件数 |
|---|---|---|
| MEDIA_CLOUD_OBJECT_C | 5 | 5 |
| MEDIA_LOCAL_DISK_A | 5 | 5 |
| MEDIA_OFFSITE_TAPE_B | 5 | 5 |

- 守恒结论字段：all_equal = True
- 复制后不一致条目：0
- 校验和复核问题：0
- 磁盘状态问题：0
- 篡改演练：正常一致=True，改一字节判不一致=True，删源判缺失=True

## 8. 口径说明

- 备份是逐文件真实读盘复制，复制后对源与副本分别分块计算 SHA-256 并逐条比对；只写清单不复制内容不被视为备份。
- 异地/异介质要求至少两个互异介质标识与至少一份 offsite 副本，并逐份校验备份文件存在与哈希一致；只有一份即判不合格。
- 校验和逐条可由磁盘重算复核；聚合清单指纹可由排序后的条目字段确定性重算。
- 归档由标准库 tarfile/zipfile 生成，可被同名标准解析器读回；恢复演练从归档解包并逐文件比对哈希。
- 自检（selftest）模式使用明确标注 SYNTHETIC 的材料，其产物不是科研结论，仅用于验证代码路径真实可执行。
