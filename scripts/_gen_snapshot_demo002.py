# -*- coding: utf-8 -*-
"""G1 快照门演示数据生成（可复现）。

用途：把 **AI 侧真实 WebSearch 命中**（查询
"zero-shot image compression no training data learned codec"，
2026-11-17 检索）经快照门落成 raw 快照库，证明门禁能吃真实检索结果。

诚实边界：
  * 这是 AI 侧检索命中的 raw 快照，**不是科研证据**，未经全文核验，
    不进入正式 `inputs/002_*.json`；
  * 检索由 AI 使用 SKILL 时自行完成，本脚本只做落盘，不联网、不抽取、不下结论。

用法：python scripts/_gen_snapshot_demo002.py
产物：verification/snapshot_demo_002.json
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_agent import io  # noqa: E402
from research_agent.sources.snapshot import (  # noqa: E402
    gate_snapshots,
    make_snapshot,
    save_snapshots,
    verify_snapshots,
)

QUERY = "zero-shot image compression no training data learned codec"
ENGINE = "websearch"
FETCHED_AT = "2026-11-16T02:40:13+00:00"  # = 2026-11-16 10:40:13 GMT+8，实际检索时刻

# 真实命中的原文片段（逐字摘自 WebSearch 返回，非改写、非科研结论）
HITS = [
    {
        "url": "https://www.openreview.net/forum?id=9WXIWLP3Nw",
        "title": "PSC: Posterior Sampling-Based Compression",
        "snippet": (
            "TL;DR: PSC is a zero-shot compression algorithm using pre-trained diffusion "
            "models Diffusion models have transformed the landscape of image generation "
            "and now show remarkable potential for image compression."
        ),
    },
    {
        "url": "https://weekinpapers.com/paper/2611.07929v1",
        "title": "Flux enables zero-shot image compression with improved reconstruction",
        "snippet": (
            "We propose FluxC, a zero-shot codec that uses Flux as a compression prior. "
            "Although DiffC has shown that pretrained diffusion models can serve as "
            "zero-shot codecs, we ask how the choice of coding path and reconstruction "
            "method affects rate--distortion--perception behavior."
        ),
    },
    {
        "url": "https://arxiv.org/html/2611.19192v1",
        "title": "Zero-shot diffusion image compression with sectioned codebooks and one channel code",
        "snippet": (
            "Zero-shot diffusion codecs such as Turbo-DDCM compress images without any "
            "training. In each coded step, the encoder selects noise vectors from one "
            "codebook and transmits a single index for the selected set."
        ),
    },
    {
        "url": "https://lacuna.tiptreesystems.com/work/zero-shot-image-compression-with-diffusion-based-posterior/version/art_4b562b755f7ff53a1bf74e8e66301ac6",
        "title": "Zero-Shot Image Compression with Diffusion-Based Posterior Sampling",
        "snippet": (
            "Posterior Sampling-based Compression (PSC) is a training-free, zero-shot "
            "lossy image compression framework that leverages off-the-shelf, pre-trained "
            "diffusion models."
        ),
    },
    {
        "url": "https://lacuna.tiptreesystems.com/node/cluster/txn_c27ce711cfa94fb599211566a4f79f9a",
        "title": "Compression via Pretrained Generative Foundation Models",
        "snippet": (
            "A new research direction suggests that we don't need to train specialized "
            "codecs from scratch. Instead, we can leverage the priors already embedded "
            "in large-scale foundation models like Stable Diffusion or Large Language Models."
        ),
    },
]


def main() -> int:
    records = [
        make_snapshot(
            url=h["url"], title=h["title"], snippet=h["snippet"],
            query=QUERY, rank=i, engine=ENGINE, fetched_at=FETCHED_AT,
        )
        for i, h in enumerate(HITS, 1)
    ]
    out = ROOT / "verification" / "snapshot_demo_002.json"
    save_snapshots(records, out)

    vr = verify_snapshots(out)
    gated = gate_snapshots(records, raw_path=out)
    report = {
        "schema": "research-workflow-100/g1-snapshot-demo/v1",
        "notice": (
            "REAL WEB SEARCH HITS SNAPSHOTTED FOR G1 GATE DEMO - "
            "NOT RESEARCH EVIDENCE - NOT ENTERED INTO inputs/"
        ),
        "target_step": 2,
        "query": QUERY,
        "engine": ENGINE,
        "fetched_at": FETCHED_AT,
        "raw_path": "verification/snapshot_demo_002.json",
        "count": len(records),
        "verify": vr,
        "gate_with_raw_ok": gated["ok"],
        "gate_without_raw_ok": gate_snapshots(records)["ok"],
    }
    summary = ROOT / "verification" / "snapshot_demo_002_summary.json"
    io.write_json(summary, report)
    print(f"落库 {len(records)} 条 -> {out}")
    print(f"verify_ok={vr['ok']} gate_with_raw={gated['ok']} "
          f"gate_without_raw={report['gate_without_raw_ok']}")
    return 0 if vr["ok"] and gated["ok"] and not report["gate_without_raw_ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
