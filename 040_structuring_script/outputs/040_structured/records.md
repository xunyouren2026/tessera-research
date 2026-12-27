# 040 structured records

- schema: `dryrun_lap_shear_record` version `1.0.0`
- schema_fingerprint: `ea0d2523486a9062bb8a0e2a767f21256e279c0f276e5c121d2985d1faa36de6`
- content_fingerprint: `bacb52cff4be1085e657d4815c29ef51209757b99bb3c661b78e75c642ecd936`
- data_origin: `RESEARCHER_INPUT`
- record_count: 6

## schema fields

| field | type | required | enum | range |
|---|---|---|---|---|
| chirality_pair | enum | yes | homo,rac,hetero | - |
| orientation_deg | enum | yes | deg0,deg45,deg90 | - |
| catechol_molpct | float | yes | - | 0.0~100.0 |
| lap_shear_kpa | float | yes | - | 0.0~500.0 |
| interface_energy_jm2 | float | yes | - | 0.0~100.0 |
| substrate_ra_um | float | yes | - | 0.0~10.0 |
| cure_temp_c | float | yes | - | 20.0~80.0 |
| ambient_humidity_pct | float | yes | - | 0.0~100.0 |
| dry_film_um | float | yes | - | 0.0~200.0 |


## parse stats

| source | format | lines | data_rows | success | failed | skipped | conserved |
|---|---|---|---|---|---|---|---|
| SRC-DRYRUN-01 | delimited | 5 | 3 | 3 | 0 | 0 | yes |
| SRC-DRYRUN-02 | delimited | 5 | 3 | 3 | 0 | 0 | yes |


## records

| source | line | status | record_id | group | score | issues |
|---|---|---|---|---|---|---|
| SRC-DRYRUN-01 | 2 | success |  |  |  | 0 |
| SRC-DRYRUN-01 | 3 | success |  |  |  | 0 |
| SRC-DRYRUN-01 | 4 | success |  |  |  | 0 |
| SRC-DRYRUN-02 | 2 | success |  |  |  | 0 |
| SRC-DRYRUN-02 | 3 | success |  |  |  | 0 |
| SRC-DRYRUN-02 | 4 | success |  |  |  | 0 |


## validation issues

| source | line | field | rule | raw_value |
|---|---|---|---|---|
| - | - | - | - | - |


## determinism

