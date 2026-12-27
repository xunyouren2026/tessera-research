# -*- coding: utf-8 -*-
"""来源快照门（G1）子包。

只做一件事：把 **AI 侧已经取得的检索命中** 落成不可抵赖的 raw 快照，
并在进入 `inputs/` 之前校验来源真实性。

角色边界（不可越界）：
  * 检索主体在 AI 侧（AI 使用本 SKILL 时的行为），本包**不内嵌任何检索客户端**；
  * 本包不调用模型、不抽取字段、不下结论、不联网；
  * 无 raw 快照的记录不得进入 `inputs/`（gate_snapshots 硬拒绝）。
"""
from __future__ import annotations

from .snapshot import (
    CONTENT_FIELDS,
    MIN_SNIPPET_CHARS,
    SnapshotRecord,
    ValidationResult,
    canonical_payload,
    content_sha256,
    derive_source_id,
    gate_snapshots,
    load_snapshots,
    make_snapshot,
    save_snapshots,
    self_test,
    validate_snapshot,
    verify_snapshots,
)

__all__ = [
    "CONTENT_FIELDS",
    "MIN_SNIPPET_CHARS",
    "SnapshotRecord",
    "ValidationResult",
    "canonical_payload",
    "content_sha256",
    "derive_source_id",
    "gate_snapshots",
    "load_snapshots",
    "make_snapshot",
    "save_snapshots",
    "self_test",
    "validate_snapshot",
    "verify_snapshots",
]
