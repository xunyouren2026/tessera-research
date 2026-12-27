# -*- coding: utf-8 -*-
"""只读验证：用 001 模块自身的校验函数检查真实方向材料的 schema 质量。

不写任何产物、不碰 selftest 目录、不碰导师确认文件。
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "001_topic_scoping"))

import s001_topic_scoping as m  # noqa: E402

payload = json.loads((ROOT / "inputs" / "001_directions.json").read_text(encoding="utf-8"))
raw = payload["directions"]

dirs = []
for item in raw:
    ev = [m.build_evidence(e, direction_id=item["id"], index=j)
          for j, e in enumerate(item["evidence"])]
    dirs.append(m.Direction(
        id=item["id"], title=item["title"], motivation=item["motivation"],
        keywords=item["keywords"], evidence=ev, created_at=item["created_at"],
    ))

ds = m.DirectionSet(
    project_title=payload["project_title"], directions=dirs,
    data_origin=payload["data_origin"], notice=payload["notice"],
)
ref = date(2026, 11, 17)
issues = m.validate_direction_set(ds, reference=ref, window_months=24, future_tolerance=3)
scores = m.rank_directions([
    m.score_direction(d, reference=ref, window_months=24, future_tolerance=3)
    for d in dirs
])

report = {
    "direction_count": len(dirs),
    "error_count": sum(1 for i in issues if i.severity == "error"),
    "warning_count": sum(1 for i in issues if i.severity == "warning"),
    "issues": [i.to_dict() for i in issues],
    "scores": [s.to_dict() for s in scores],
    "summary": m.score_summary(scores),
    "schema_ok": not any(i.severity == "error" for i in issues),
}
out = ROOT / "verification" / "chirality_001_input_check.json"
out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: report[k] for k in
                  ("direction_count", "error_count", "warning_count", "schema_ok")},
                 ensure_ascii=False, indent=2))
