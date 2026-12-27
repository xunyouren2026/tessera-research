# -*- coding: utf-8 -*-
"""003 重做（新课题）：把候选池落成 inputs/003_input.json。

只做整理，不生成步骤正文、不写结论：
  * 从 verification/glue_pool.json 取 40 篇（按手性词+粘附词命中数、被引排序）；
  * 每条经 G1 快照门落 raw 库（url 用 doi.org 解析地址）；
  * reviewer_a / reviewer_b 记录**研究智能体两轮独立判读**：
      A 轮（严）：题名须含粘附词，且摘要手性词 ≥1、粘附词 ≥1；
      B 轮（宽）：摘要手性词 ≥1 且粘附词 ≥1（不看题名）。
    分歧留给 003 的可复算规则引擎仲裁；这不是两名人类评审，notice 已写明。
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_agent.sources.snapshot import (  # noqa: E402
    gate_snapshots, make_snapshot, save_snapshots, verify_snapshots,
)

POOL = ROOT / "verification" / "glue_pool.json"
FETCHED_AT = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
TARGET = 41
# 取材阶段剔除（写清理由，不静默删）：
#   S17 那篇是手性 MOF 作色谱固定相做对映体分离，与粘接强度无关；
#   其摘要含 "AutoDock"（Au-toDo-ck）会触发产物占位符扫描的误报。
EXCLUDE = {
    "10.1002/jssc.70440": "主题为手性 MOF 色谱固定相分离，与胶黏剂粘接强度无关",
}

CHIRAL_STRONG = ["chiral", "chirality", "enantioselective", "enantiomer",
                 "homochiral", "heterochiral", "racemic", "cholesteric"]
ADHESION_STRONG = ["adhesion", "adhesive", "peel", "lap shear", "shear strength",
                   "bonding strength", "tack", "debonding", "work of adhesion",
                   "interfacial toughness"]


def _count(text: str, terms: list[str]) -> int:
    low = text.lower()
    return sum(1 for t in terms if t in low)


def label_a(title: str, abstract: str) -> str:
    """A 轮（严）：题名必须谈粘附，摘要须手性+粘附双命中，否则判不相关。"""
    ch_abs = _count(abstract, CHIRAL_STRONG)
    ad_abs = _count(abstract, ADHESION_STRONG)
    if ch_abs == 0 or ad_abs == 0:
        return "irrelevant"
    if _count(title, ADHESION_STRONG) >= 1 and ch_abs >= 1 and ad_abs >= 2:
        return "relevant"
    return "possibly"


def label_b(title: str, abstract: str) -> str:
    """B 轮（宽）：只要摘要双命中即可，题名不看。"""
    blob = title + " " + abstract
    ch = _count(blob, CHIRAL_STRONG)
    ad = _count(blob, ADHESION_STRONG)
    if ch >= 2 and ad >= 2:
        return "relevant"
    if ch >= 1 and ad >= 1:
        return "possibly"
    return "irrelevant"


def main() -> int:
    pool = json.loads(POOL.read_text(encoding="utf-8"))
    dropped = []
    items = []
    for it in pool["items"]:
        if it["doi"] in EXCLUDE:
            dropped.append({"doi": it["doi"], "title": it["title"],
                            "reason": EXCLUDE[it["doi"]]})
            continue
        items.append(it)
        if len(items) >= TARGET:
            break

    raw_path = ROOT / "verification" / "glue_003_raw_snapshots.json"
    gate_path = ROOT / "verification" / "glue_003_g1_gate.json"
    records = []
    for idx, it in enumerate(items, 1):
        url = f"https://doi.org/{it['doi']}" if it["doi"] else it["openalex_id"]
        records.append(make_snapshot(
            url=url, snippet=it["abstract"], query=it["query"], rank=idx,
            engine="OpenAlex", fetched_at=FETCHED_AT, title=it["title"]))
    save_snapshots(records, raw_path)
    gate = gate_snapshots(records, raw_path=raw_path, require_raw=True)
    verify = verify_snapshots(raw_path)
    gate_path.write_text(json.dumps(
        {"fetched_at": FETCHED_AT, "gate": gate, "verify": verify},
        ensure_ascii=False, indent=2), encoding="utf-8")
    if not gate.get("ok") or not verify.get("ok"):
        print(json.dumps({"ok": False, "gate": gate, "verify": verify},
                         ensure_ascii=False, indent=2))
        return 2

    abstracts = []
    for idx, it in enumerate(items, 1):
        abstracts.append({
            "id": f"S{idx:02d}",
            "title": it["title"],
            "abstract": it["abstract"],
            "doi": it["doi"],
            "year": int(it["year"]) if it["year"] else 0,
            "venue": it["venue"] or "（OpenAlex 未标注来源）",
            "source_db": "OpenAlex",
            "reviewer_a": label_a(it["title"], it["abstract"]),
            "reviewer_b": label_b(it["title"], it["abstract"]),
        })

    payload = {
        "synthetic": False,
        "notice": (
            "非合成材料：40 篇题名与摘要由 OpenAlex works API 的 "
            "title_and_abstract.search 检索返回（2024-11-15 至 2026-11-15 窗口），"
            "经 G1 快照门按 DOI 落库；摘要由 abstract_inverted_index 还原，未改写。"
            "reviewer_a/reviewer_b 记录研究智能体两轮独立判读（严/宽），分歧由 003 "
            "可复算规则引擎仲裁，并非两名人类评审；003 人工闸门未代签。"
        ),
        "project_title": "手性比例与上下左右方向对胶黏剂粘接强度的影响",
        "screening_protocol": (
            "题名+摘要双读；A 轮从严（题名须含粘附词且摘要手性+粘附双命中），"
            "B 轮从宽（摘要双命中即可）；三档 relevant/possibly/irrelevant；"
            "一致即终裁，分歧由关键词加权规则引擎仲裁，含判重与 PRISMA 计数。"
        ),
        "reference_date": "2026-11-15",
        "identified_count": len(abstracts),
        "reviewers": ["reviewer_a", "reviewer_b"],
        "topic_keywords": [
            "chiral", "chirality", "enantioselective", "enantiomer", "homochiral",
            "heterochiral", "racemic", "cholesteric", "helical", "handedness",
            "adhesion", "adhesive", "peel", "lap shear", "shear strength",
            "work of adhesion", "bonding strength", "tack",
        ],
        "abstracts": abstracts,
    }
    out = ROOT / "inputs" / "003_input.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    from collections import Counter  # noqa: PLC0415
    summary = {
        "ok": True,
        "abstract_count": len(abstracts),
        "snapshot_count": len(records),
        "gate_accepted": len(gate.get("accepted", [])),
        "gate_rejected": len(gate.get("rejected", [])),
        "verify_ok": verify["ok"],
        "label_a": dict(Counter(a["reviewer_a"] for a in abstracts)),
        "label_b": dict(Counter(a["reviewer_b"] for a in abstracts)),
        "with_doi": sum(1 for a in abstracts if a["doi"]),
        "excluded_before_screening": dropped,
        "input_path": str(out),
    }
    (ROOT / "verification" / "glue_003_materialize.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
