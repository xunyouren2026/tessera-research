# -*- coding: utf-8 -*-
"""G1 快照门：把 AI 侧检索命中落成可复算、可验伪的 raw 快照。

背景与角色边界（对齐 docs/AI_LAYER_ROADMAP.md 的 G1 定义）：
  * 检索主体在 **AI 侧**——AI 使用本 SKILL 时自行调用其检索工具（如
    seed_scholar_search / WebSearch）取得命中；
  * 本模块 **不是检索客户端**，不联网、不调用模型、不抽取字段、不下结论；
  * 它只做确定性工作：把 AI 已取得的结果规范化 → 算 SHA-256 → 落 raw 快照 →
    在进入 `inputs/` 之前验来源真实性。
  * 硬门：无 raw 快照的记录不得进 `inputs/`（`gate_snapshots` 的 raw_path 校验）。

快照字段（一条命中一个 SnapshotRecord）：
  source_id   由内容 SHA-256 前 12 位派生，`snap-<12hex>`，改任一条目都会变
  url         命中的 URL（http/https/file），来源可追溯
  title       命中标题（可选，参与哈希）
  fetched_at  AI 取得该命中的 UTC 时间（ISO-8601）
  snippet     **原文片段**，至少 MIN_SNIPPET_CHARS 字符，禁止空片段蒙混
  query       产生该命中的检索式（检索可复现）
  rank        命中序号（正整数）
  engine      来源引擎标识（如 websearch / scholar / crossref）
  sha256      对 CONTENT_FIELDS 规范化 JSON 的 SHA-256，可独立复算

哈希口径（必须可复算）：
  canonical = {k: rec[k] for k in CONTENT_FIELDS}，其中 rank 归一为 int；
  payload   = json.dumps(canonical, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"))；
  sha256    = sha256_bytes(payload.encode("utf-8"))；
  source_id = "snap-" + sha256[:12]。
  因此篡改 url/snippet/query/rank/engine/title/fetched_at 中任一项，
  或篡改 sha256 / source_id 本身，`verify_snapshots` 都能检出。

用法：
    python -m research_agent.sources.snapshot --self-test
    python -m research_agent.sources.snapshot --demo      # 合成演示，不写 inputs/
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_agent import io  # noqa: E402

# 参与哈希的内容字段（顺序无关，序列化时固定 sort_keys）
CONTENT_FIELDS = ("url", "title", "fetched_at", "snippet", "query", "rank", "engine")
MIN_SNIPPET_CHARS = 16
SCHEME_RE = re.compile(r"^(?:https?|file)://", re.IGNORECASE)


class SnapshotError(ValueError):
    """快照门拒绝：字段缺失、哈希不符或来源不可追溯。"""


# --------------------------------------------------------------------------
# 数据模型
# --------------------------------------------------------------------------
@dataclass
class SnapshotRecord:
    url: str
    fetched_at: str
    snippet: str
    query: str
    rank: int
    engine: str
    title: str = ""
    sha256: str = ""
    source_id: str = ""

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        # 固定字段顺序，便于人眼核对；落盘时 io.write_json 仍会 sort_keys
        return {k: d[k] for k in
                ("source_id", "url", "title", "fetched_at", "snippet",
                 "query", "rank", "engine", "sha256")}


@dataclass
class ValidationResult:
    ok: bool
    reasons: list[str] = field(default_factory=list)
    source_id: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------
# 规范化与哈希（纯确定性）
# --------------------------------------------------------------------------
def _mapping_of(rec: Any) -> dict[str, Any]:
    if isinstance(rec, SnapshotRecord):
        return rec.as_dict()
    if isinstance(rec, Mapping):
        return dict(rec)
    raise SnapshotError(f"快照必须是 SnapshotRecord 或 Mapping，实际为 {type(rec).__name__}")


def _norm_rank(value: Any) -> int:
    """把 rank 归一为 int；非法值归一为 0（validate 会另行拒绝）。"""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        try:
            return int(value.strip())
        except ValueError:  # pragma: no cover - 上面已保证可解析
            return 0
    return 0


def canonical_payload(rec: Any) -> dict[str, Any]:
    """取参与哈希的规范字段；不修改入参。"""
    d = _mapping_of(rec)
    out: dict[str, Any] = {}
    for key in CONTENT_FIELDS:
        if key == "rank":
            out[key] = _norm_rank(d.get("rank", 0))
        elif key == "title":
            out[key] = str(d.get("title") or "")
        else:
            out[key] = str(d.get(key) or "")
    return out


def content_sha256(rec: Any) -> str:
    canonical = canonical_payload(rec)
    payload = json.dumps(canonical, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"))
    return io.sha256_bytes(payload.encode(io.ENCODING))


def derive_source_id(digest: str) -> str:
    return "snap-" + str(digest)[:12]


# --------------------------------------------------------------------------
# 生成与校验
# --------------------------------------------------------------------------
def make_snapshot(
    *,
    url: str,
    snippet: str,
    query: str,
    rank: int,
    engine: str,
    fetched_at: str | None = None,
    title: str = "",
) -> SnapshotRecord:
    """由 AI 侧已取得的一条命中生成快照，自动算 sha256 与 source_id。

    本函数不发起任何网络请求——调用方负责把命中内容原样传入。
    """
    rec = SnapshotRecord(
        url=str(url),
        fetched_at=str(fetched_at) if fetched_at is not None else io.utc_now_iso(),
        snippet=str(snippet),
        query=str(query),
        rank=_norm_rank(rank),
        engine=str(engine),
        title=str(title or ""),
    )
    rec.sha256 = content_sha256(rec)
    rec.source_id = derive_source_id(rec.sha256)
    return rec


def validate_snapshot(rec: Any) -> ValidationResult:
    """校验一条快照；收集全部问题，不短路，便于诊断。"""
    reasons: list[str] = []
    try:
        d = _mapping_of(rec)
    except SnapshotError as exc:
        return ValidationResult(False, [str(exc)])

    url = str(d.get("url") or "").strip()
    if not url:
        reasons.append("NO_URL:缺 url")
    elif not SCHEME_RE.match(url):
        reasons.append("BAD_URL_SCHEME:url 必须是 http/https/file 协议")

    fetched = str(d.get("fetched_at") or "").strip()
    if not fetched:
        reasons.append("NO_FETCHED_AT:缺抓取时间")
    else:
        try:
            datetime.fromisoformat(fetched.replace("Z", "+00:00"))
        except ValueError:
            reasons.append("BAD_FETCHED_AT:抓取时间不是 ISO-8601")

    snippet = str(d.get("snippet") or "").strip()
    if not snippet:
        reasons.append("NO_SNIPPET:缺原文片段")
    elif len(snippet) < MIN_SNIPPET_CHARS:
        reasons.append(f"SHORT_SNIPPET:片段不足 {MIN_SNIPPET_CHARS} 字符")

    if not str(d.get("query") or "").strip():
        reasons.append("NO_QUERY:缺检索式，命中不可复现")

    rank_raw = d.get("rank")
    rank = _norm_rank(rank_raw)
    if isinstance(rank_raw, bool) or rank < 1 or (isinstance(rank_raw, float) and not rank_raw.is_integer()):
        reasons.append("BAD_RANK:rank 必须是正整数")

    if not str(d.get("engine") or "").strip():
        reasons.append("NO_ENGINE:缺来源引擎标识")

    expect_hash = content_sha256(d)
    got_hash = str(d.get("sha256") or "").strip()
    if not got_hash:
        reasons.append("NO_SHA256:缺内容哈希，未落快照")
    elif got_hash != expect_hash:
        reasons.append(f"SHA256_MISMATCH:存 {got_hash[:12]} 重算 {expect_hash[:12]}")

    expect_id = derive_source_id(expect_hash)
    got_id = str(d.get("source_id") or "").strip()
    if not got_id:
        reasons.append("NO_SOURCE_ID:缺来源标识")
    elif got_id != expect_id:
        reasons.append(f"SOURCE_ID_MISMATCH:存 {got_id} 应为 {expect_id}")

    return ValidationResult(not reasons, reasons, got_id or expect_id)


def gate_snapshots(
    records: Sequence[Any],
    *,
    raw_path: Path | str | None = None,
    require_raw: bool = True,
) -> dict[str, Any]:
    """G1 硬门：校验每条快照，并强制要求其已落 raw 快照库。

    默认 `require_raw=True`，即使未给 raw_path 也视作空库——所有记录都会因
    NO_RAW_SNAPSHOT 被拒，杜绝"不传库就放行"绕过门禁。
    raw_path 非空时，逐条要求 `source_id` 已存在于 raw 库且其哈希一致；
    未落快照的记录一律进 rejected，不得进 inputs/。
    只有显式 `require_raw=False` 才退化为纯内容预检（不用于进 inputs/）。
    """
    enforce_raw = raw_path is not None or require_raw
    raw_digest: dict[str, str] = {}
    if raw_path is not None:
        raw = load_snapshots(raw_path)
        raw_digest = {str(r.get("source_id")): str(r.get("sha256")) for r in raw}

    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        result = validate_snapshot(rec)
        reasons = list(result.reasons)
        try:
            d = rec.as_dict() if isinstance(rec, SnapshotRecord) else dict(_mapping_of(rec))
        except SnapshotError:
            d = {"raw": str(rec)}
        if enforce_raw and result.ok:
            if result.source_id not in raw_digest:
                reasons.append("NO_RAW_SNAPSHOT:来源未落 raw 快照库")
            elif raw_digest[result.source_id] != str(d.get("sha256") or ""):
                reasons.append("RAW_HASH_MISMATCH:raw 库哈希与记录不一致")
        item = d if isinstance(d, dict) else {"raw": str(d)}
        if reasons:
            rejected.append({"index": idx, "reasons": reasons, "record": item})
        else:
            accepted.append(item)
    return {
        "ok": bool(accepted) and not rejected,
        "accepted": accepted,
        "rejected": rejected,
        "raw_required": enforce_raw,
    }


# --------------------------------------------------------------------------
# 落盘与验伪
# --------------------------------------------------------------------------
def save_snapshots(records: Sequence[Any], path: Path | str) -> Path:
    """把快照写入 raw 库（JSON 数组，原子写，稳定排序）。"""
    out = Path(path)
    items = []
    for rec in records:
        d = _mapping_of(rec)
        if isinstance(rec, SnapshotRecord):
            d = rec.as_dict()
        items.append(dict(d))
    io.write_json(out, items)
    return out


def load_snapshots(path: Path | str) -> list[dict[str, Any]]:
    """读回 raw 库；结构损坏时抛错，不返回假数据。"""
    src = Path(path)
    data = io.read_json(src)
    if not isinstance(data, list):
        raise SnapshotError(f"raw 快照库必须是 JSON 数组：{src}")
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            raise SnapshotError(f"raw 快照库第 {i} 项不是对象：{src}")
    return data


def verify_snapshots(path: Path | str) -> dict[str, Any]:
    """复算 raw 库每条哈希，检出任何字段或哈希本身被篡改。"""
    items = load_snapshots(path)
    invalid: list[dict[str, Any]] = []
    for i, item in enumerate(items):
        result = validate_snapshot(item)
        if not result.ok:
            invalid.append({
                "index": i,
                "source_id": str(item.get("source_id") or ""),
                "reasons": result.reasons,
            })
    return {
        "ok": not invalid,
        "total": len(items),
        "valid": len(items) - len(invalid),
        "invalid_count": len(invalid),
        "invalid": invalid,
    }


# --------------------------------------------------------------------------
# 自测
# --------------------------------------------------------------------------
def _sample_kwargs() -> dict[str, Any]:
    return {
        "url": "https://example.org/papers/zero-shot-codec",
        "fetched_at": "2026-11-16T10:00:00+00:00",
        "snippet": "We propose a zero-shot image codec that needs no training images at all.",
        "query": "zero training image compression codec",
        "rank": 1,
        "engine": "websearch",
        "title": "Zero-Shot Image Codec",
    }


def self_test() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    def add(name: str, cond: bool, detail: str = "") -> None:
        cases.append({"name": name, "passed": bool(cond), "detail": detail})

    # 1 合法快照：make -> validate 通过
    good = make_snapshot(**_sample_kwargs())
    v = validate_snapshot(good)
    add("valid_snapshot_passes", v.ok, ";".join(v.reasons))

    # 2 sha256 与 source_id 派生自洽
    add("hash_derives_id", good.source_id == derive_source_id(good.sha256), good.source_id)
    add("hash_is_64hex", len(good.sha256) == 64 and all(c in "0123456789abcdef" for c in good.sha256))

    # 3 同输入确定性
    good2 = make_snapshot(**_sample_kwargs())
    add("make_is_deterministic", good2.sha256 == good.sha256 and good2.source_id == good.source_id)

    # 4 中文片段不转义影响哈希口径（ensure_ascii=False 的稳定序列化）
    kw = _sample_kwargs(); kw["snippet"] = "该方法无需训练图像，直接实现零样本图像编解码。"
    zh = make_snapshot(**kw)
    add("unicode_snippet_hashable", len(zh.sha256) == 64 and validate_snapshot(zh).ok)

    # 5 缺 URL 拒绝
    kw = _sample_kwargs(); kw["url"] = ""
    add("reject_missing_url", not validate_snapshot(make_snapshot(**kw)).ok)

    # 6 非法 URL scheme 拒绝
    kw = _sample_kwargs(); kw["url"] = "not-a-url"
    r = validate_snapshot(make_snapshot(**kw))
    add("reject_bad_url_scheme", any("BAD_URL_SCHEME" in x for x in r.reasons))

    # 7 缺片段拒绝
    kw = _sample_kwargs(); kw["snippet"] = ""
    r = validate_snapshot(make_snapshot(**kw))
    add("reject_missing_snippet", any("NO_SNIPPET" in x for x in r.reasons))

    # 8 过短片段拒绝
    kw = _sample_kwargs(); kw["snippet"] = "too short"
    r = validate_snapshot(make_snapshot(**kw))
    add("reject_short_snippet", any("SHORT_SNIPPET" in x for x in r.reasons))

    # 9 缺检索式拒绝
    kw = _sample_kwargs(); kw["query"] = ""
    add("reject_missing_query", not validate_snapshot(make_snapshot(**kw)).ok)

    # 10 非法 rank 拒绝
    kw = _sample_kwargs(); kw["rank"] = 0
    r = validate_snapshot(make_snapshot(**kw))
    add("reject_bad_rank", any("BAD_RANK" in x for x in r.reasons))

    # 11 缺引擎拒绝
    kw = _sample_kwargs(); kw["engine"] = ""
    add("reject_missing_engine", not validate_snapshot(make_snapshot(**kw)).ok)

    # 12 缺抓取时间拒绝
    kw = _sample_kwargs(); kw["fetched_at"] = ""
    r = validate_snapshot(make_snapshot(**kw))
    add("reject_missing_fetched_at", any("NO_FETCHED_AT" in x for x in r.reasons))

    # 13 非法抓取时间拒绝
    kw = _sample_kwargs(); kw["fetched_at"] = "yesterday"
    r = validate_snapshot(make_snapshot(**kw))
    add("reject_bad_fetched_at", any("BAD_FETCHED_AT" in x for x in r.reasons))

    # 14 缺 sha256 拒绝
    d = good.as_dict(); d["sha256"] = ""
    r = validate_snapshot(d)
    add("reject_missing_sha256", any("NO_SHA256" in x for x in r.reasons))

    # 15 sha256 不一致拒绝（篡改哈希本身）
    d = good.as_dict(); d["sha256"] = "0" * 64
    r = validate_snapshot(d)
    add("reject_sha256_mismatch", any("SHA256_MISMATCH" in x for x in r.reasons))

    # 16 篡改 snippet 可被复算检出
    d = good.as_dict(); d["snippet"] = d["snippet"] + " TAMPERED SENTENCE APPENDED."
    r = validate_snapshot(d)
    add("detect_snippet_tamper", any("SHA256_MISMATCH" in x for x in r.reasons))

    # 17 篡改 source_id 可被检出
    d = good.as_dict(); d["source_id"] = "snap-deadbeefdead"
    r = validate_snapshot(d)
    add("detect_source_id_tamper", any("SOURCE_ID_MISMATCH" in x for x in r.reasons))

    # 18 save/load roundtrip 字节稳定
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "raw.json"
        save_snapshots([good, good2], p)
        back = load_snapshots(p)
        add("save_load_roundtrip", len(back) == 2 and back[0]["sha256"] == good.sha256)
        add("save_is_reproducible", p.read_bytes() == save_snapshots([good, good2], p).read_bytes())

        # 19 verify 干净库通过
        vr = verify_snapshots(p)
        add("verify_clean_passes", vr["ok"] and vr["total"] == 2 and vr["invalid_count"] == 0)

        # 20 verify 检出篡改
        bad = load_snapshots(p)
        bad[1]["snippet"] = "TAMPERED SNIPPET THAT IS LONG ENOUGH TO PASS LENGTH."
        save_snapshots(bad, p)
        vr2 = verify_snapshots(p)
        add("verify_detects_tamper", (not vr2["ok"]) and vr2["invalid_count"] == 1,
            f"invalid={vr2['invalid_count']}")

        # 21 gate 未落 raw 时拒绝（无快照不得进 inputs）；不传库也不得放行
        g_no_raw = gate_snapshots([good])
        add("gate_without_raw_rejects", any("NO_RAW_SNAPSHOT" in x
                                            for r in g_no_raw["rejected"] for x in r["reasons"]))
        add("gate_default_requires_raw", g_no_raw["raw_required"] is True and not g_no_raw["ok"])

        # 21b 显式关闭 raw 强制时退化为纯内容预检（不用于进 inputs）
        g_precheck = gate_snapshots([good], require_raw=False)
        add("gate_precheck_mode", g_precheck["ok"] and not g_precheck["raw_required"])

        # 21c 空 raw 库同样拒绝
        empty_raw = Path(td) / "empty_raw.json"
        save_snapshots([], empty_raw)
        g_empty_raw = gate_snapshots([good], raw_path=empty_raw)
        add("gate_empty_raw_rejects", any("NO_RAW_SNAPSHOT" in x
                                          for r in g_empty_raw["rejected"] for x in r["reasons"]))

        # 22 gate 落 raw 后通过
        save_snapshots([good], p)
        g_ok = gate_snapshots([good], raw_path=p)
        add("gate_after_raw_passes", g_ok["ok"] and len(g_ok["accepted"]) == 1 and not g_ok["rejected"])

        # 23 gate 混合输入输出分流
        bad_rec = make_snapshot(**dict(_sample_kwargs(), url="https://example.org/papers/other",
                                       snippet="A different but sufficiently long snippet here."))
        g_mix = gate_snapshots([good, bad_rec], raw_path=p)
        add("gate_mixed_split", len(g_mix["accepted"]) == 1 and len(g_mix["rejected"]) == 1)

        # 24 空输入不通过（不允许用空门伪装成功）
        g_empty = gate_snapshots([], raw_path=p)
        add("gate_empty_not_ok", not g_empty["ok"] and not g_empty["accepted"])

    # 25 结构化拒绝原因可诊断
    add("reasons_are_prefixed", all((":" in x) for x in validate_snapshot(
        dict(_sample_kwargs(), snippet="", sha256="", source_id="")).reasons))

    return cases


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="snapshot")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args(argv)

    if args.self_test:
        cases = self_test()
        bad = [c for c in cases if not c["passed"]]
        print(json.dumps({"total": len(cases), "passed": len(cases) - len(bad),
                          "failed": bad}, ensure_ascii=False, indent=2, default=str))
        return 0 if not bad else 2

    if args.demo:
        import tempfile
        kw = dict(_sample_kwargs(),
                  snippet="SYNTHETIC DEMO - AI 侧检索命中原文片段（非科研证据）。")
        rec = make_snapshot(**kw)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "raw.json"
            save_snapshots([rec], p)
            report = {
                "notice": "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE",
                "snapshot": rec.as_dict(),
                "verify": verify_snapshots(p),
                "gate_without_raw": gate_snapshots([rec])["ok"],
                "gate_precheck_only": gate_snapshots([rec], require_raw=False)["ok"],
                "gate_after_raw": gate_snapshots([rec], raw_path=p)["ok"],
            }
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        return 0

    print("用法: python -m research_agent.sources.snapshot --self-test | --demo")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
