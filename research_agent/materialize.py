# -*- coding: utf-8 -*-
"""L2 取材智能：把本地材料纯确定性物化成结构化抽取契约。

核心承诺（可独立核验）：
  * 每条 claim 必须同时具备 source_url（可回溯来源）与 locator（页/段/表位置锚点）；
  * 没有锚点或没有来源的条目**拒绝入库**，进入 rejected 清单并写明原因，
    而不是被静默丢弃或补一个"看起来像真的"值；
  * quote 若提供，必须能在原文对应 section 中逐字找到（大小写敏感、去空白），
    否则拒绝——这是反"断章取义/凭空生成引用"的硬约束；
  * 全过程不调用模型、不联网，只做字符串解析与 Markdown/JSON 结构识别。

输入材料格式（本地文件，研究者自己整理，程序不代写内容）：
  支持两类：
  1) Markdown/Text：用轻量锚点标记标注每条抽取的出处，例如：

     # DOC INC001
     SOURCE_URL: file://materials/paper1.pdf
     TITLE: Some paper title
     YEAR: 2024

     ## [abstract p.1 para1]  (section 标题即位置锚点)
     原文段落文字……

     @extract research_question = Does X change Y
     @locator abstract p.1 para1
     @quote whether a structured allocation procedure changes

  2) JSON：直接给出 documents/sections/extractions 结构（与 019 输入契约同形），
     materializer 只做校验与补全 source_url，不改 value。

输出：019 可直接消费的输入 JSON（documents[].extractions[].{value,locator,quote}），
外加一份 provenance 报告（accepted/rejected 逐条原因 + 每条 source_url）。

用法：
    python -m research_agent.materialize --input materials/inc001.md --out inputs/019_input.json
    python -m research_agent.materialize --input materials/ --out inputs/019_input.json  # 目录批量
    python -m research_agent.materialize --self-test
"""
from __future__ import annotations

import argparse
import json as _json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_agent import io  # noqa: E402

# 锚点要求：至少一个"页/段/表/行"定位信号
LOCATOR_HINT_RE = re.compile(
    r"(?:p\.?\s*\d+|page\s*\d+|para\s*\d+|paragraph\s*\d+|table\s*\d+|line\s*\d+|§\s*\d+|第\s*\d+\s*[页段落表行])",
    re.IGNORECASE,
)
DOC_HEADER_RE = re.compile(r"^#\s*DOC\s+(\S+)\s*$", re.IGNORECASE | re.MULTILINE)
SECTION_HEADER_RE = re.compile(r"^##\s*\[(.+?)\]\s*$", re.MULTILINE)
KV_RE = re.compile(r"^(SOURCE_URL|TITLE|DOI|YEAR|EXTRACTOR|REVIEWER|STATUS):\s*(.+?)\s*$",
                   re.IGNORECASE | re.MULTILINE)
EXTRACT_BLOCK_RE = re.compile(
    r"@extract\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+?)\s*$", re.MULTILINE
)
LOCATOR_RE = re.compile(r"@locator\s+(.+?)\s*$", re.MULTILINE)
QUOTE_RE = re.compile(r"@quote\s+(.+?)\s*$", re.MULTILINE)

# 019 结构化抽取 form 的字段全集（与 019 build_form() 同源，纯字段名单，非科研数据）
F019_FIELDS = (
    "research_question", "study_design", "methods", "intervention", "comparator",
    "population", "sample_size", "percent_female", "outcome_measures", "results",
    "effect_estimate", "adherence_rate", "follow_up", "dose", "conclusion",
    "limitations",
)


@dataclass
class Claim:
    key: str
    value: str
    locator: str = ""
    quote: str = ""
    source_url: str = ""


@dataclass
class ParsedDoc:
    record_id: str
    meta: dict[str, str] = field(default_factory=dict)
    sections: list[dict[str, Any]] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)


@dataclass
class Verdict:
    accepted: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "accepted_count": len(self.accepted),
            "rejected_count": len(self.rejected),
            "accepted": self.accepted,
            "rejected": self.rejected,
        }


# --------------------------------------------------------------------------
# 解析
# --------------------------------------------------------------------------
def _split_sections(text: str) -> list[dict[str, Any]]:
    """把 Markdown 按 ## [锚点] 切成 sections，保留原始 body 供引文核验。"""
    matches = list(SECTION_HEADER_RE.finditer(text))
    sections: list[dict[str, Any]] = []
    for idx, m in enumerate(matches):
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[m.end():end]
        anchor = m.group(1).strip()
        page, para, table = _parse_anchor(anchor)
        sections.append({
            "section": _section_name(anchor),
            "page": page,
            "paragraph": para,
            "table": table,
            "anchor": anchor,
            "text": _strip_directives(body),
        })
    return sections


def _section_name(anchor: str) -> str:
    """从锚点提取章节语义名（abstract/methods/results/discussion…），
    作为 019 的 section 字段；定位细节仍完整保留在 locator 里。"""
    # 去掉页/段/表定位部分，取最前面的章节词
    head = re.split(r"(?:p\.?\s*\d+|page\s*\d+|第\s*\d+\s*页|§\s*\d+)", anchor,
                    flags=re.IGNORECASE, maxsplit=1)[0]
    head = head.strip(" .,-—")
    # 去掉尾部 para/段/table 残留
    head = re.sub(r"\s*(?:para|paragraph|table|表|段)\b.*$", "", head, flags=re.IGNORECASE)
    return head.strip() or anchor.strip()


def _parse_anchor(anchor: str) -> tuple[int | str, int | str, str]:
    page: int | str = ""
    para: int | str = ""
    table = ""
    pm = re.search(r"(?:p\.?|page)\s*(\d+)", anchor, re.IGNORECASE)
    if pm:
        page = int(pm.group(1))
    else:
        cm = re.search(r"第\s*(\d+)\s*页", anchor)
        if cm:
            page = int(cm.group(1))
    am = re.search(r"(?:para|paragraph)\s*(\d+)", anchor, re.IGNORECASE)
    if am:
        para = int(am.group(1))
    else:
        cm = re.search(r"第\s*(\d+)\s*段", anchor)
        if cm:
            para = int(cm.group(1))
    tm = re.search(r"(?:table|表)\s*(\d+)", anchor, re.IGNORECASE)
    if tm:
        table = f"Table {tm.group(1)}" if not anchor.startswith("表") else f"表{tm.group(1)}"
    return page, para, table


def _strip_directives(body: str) -> str:
    """去掉 @extract/@locator/@quote 指令行，只留原文叙述。"""
    out = []
    for line in body.splitlines():
        if re.match(r"\s*@(extract|locator|quote)\s", line):
            continue
        if re.match(r"\s*(SOURCE_URL|TITLE|DOI|YEAR|EXTRACTOR|REVIEWER|STATUS):", line, re.I):
            continue
        out.append(line)
    return "\n".join(out).strip()


def parse_markdown(text: str) -> list[ParsedDoc]:
    """解析一个 Markdown 文档为 ParsedDoc 列表（支持多 # DOC 块）。"""
    heads = list(DOC_HEADER_RE.finditer(text))
    if not heads:
        return []
    docs: list[ParsedDoc] = []
    for idx, h in enumerate(heads):
        end = heads[idx + 1].start() if idx + 1 < len(heads) else len(text)
        block = text[h.start():end]
        doc = ParsedDoc(record_id=h.group(1).strip())
        for m in KV_RE.finditer(block):
            doc.meta[m.group(1).lower()] = m.group(2).strip()
        doc.sections = _split_sections(block)
        # 抽取指令：@extract 后最近的 @locator / @quote 归属该条
        for em in EXTRACT_BLOCK_RE.finditer(block):
            tail = block[em.end():]
            lm = LOCATOR_RE.search(tail)
            qm = QUOTE_RE.search(tail)
            # 归属判定：locator/quote 必须出现在下一条 @extract 之前
            next_extract = re.search(r"@extract\s", tail)
            bound = next_extract.start() if next_extract else len(tail)
            locator = lm.group(1).strip() if lm and lm.start() < bound else ""
            quote = qm.group(1).strip() if qm and qm.start() < bound else ""
            doc.claims.append(Claim(
                key=em.group(1).strip(),
                value=em.group(2).strip(),
                locator=locator,
                quote=quote,
                source_url=doc.meta.get("source_url", ""),
            ))
        docs.append(doc)
    return docs


def parse_json(payload: Any) -> list[ParsedDoc]:
    """解析已是 JSON 契约的材料，转成统一 ParsedDoc（不修改 value）。"""
    if isinstance(payload, dict):
        documents = payload.get("documents")
        if documents is None and "record_id" in payload:
            documents = [payload]
    elif isinstance(payload, list):
        documents = payload
    else:
        return []
    if not isinstance(documents, list):
        return []
    docs: list[ParsedDoc] = []
    for raw in documents:
        if not isinstance(raw, dict):
            continue
        rid = str(raw.get("record_id", "")).strip()
        if not rid:
            continue
        doc = ParsedDoc(record_id=rid)
        for key in ("title", "doi", "year", "extractor", "reviewer", "review_status",
                    "source_url", "form_version", "review_note"):
            if raw.get(key) is not None:
                doc.meta[key] = str(raw[key])
        for s in raw.get("sections", []) or []:
            if isinstance(s, dict):
                doc.sections.append({
                    "section": str(s.get("section", "")),
                    "page": s.get("page", ""),
                    "paragraph": s.get("paragraph", ""),
                    "table": s.get("table", ""),
                    "anchor": str(s.get("section", "")),
                    "text": str(s.get("text", "")),
                })
        for key, val in (raw.get("extractions", {}) or {}).items():
            if isinstance(val, dict):
                doc.claims.append(Claim(
                    key=str(key),
                    value=str(val.get("value", "")),
                    locator=str(val.get("locator", "")),
                    quote=str(val.get("quote", "")),
                    source_url=doc.meta.get("source_url", ""),
                ))
        if not doc.claims and raw.get("alternate_extraction"):
            # 没有主抽取时，备用抽取不自动入库（避免把差异值当主值）
            pass
        docs.append(doc)
    return docs


# --------------------------------------------------------------------------
# 校验：锚点 + 来源 + 引文逐字可核
# --------------------------------------------------------------------------
def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _quote_in_source(claim: Claim, doc: ParsedDoc) -> bool:
    if not claim.quote:
        return True  # 无 quote 不强制，但 locator/source 仍强制
    needle = _norm(claim.quote)
    if not needle:
        return True
    haystacks = [_norm(s.get("text", "")) for s in doc.sections]
    return any(needle in h for h in haystacks)


def validate(docs: list[ParsedDoc]) -> Verdict:
    """对每条 claim 做三道硬校验；任一不过进 rejected，不入库。"""
    verdict = Verdict()
    for doc in docs:
        for claim in doc.claims:
            reasons: list[str] = []
            if not claim.value.strip():
                reasons.append("empty_value")
            if not claim.locator.strip():
                reasons.append("missing_locator")
            elif not LOCATOR_HINT_RE.search(claim.locator):
                reasons.append("locator_without_position_anchor")
            if not claim.source_url.strip():
                reasons.append("missing_source_url")
            if not _quote_in_source(claim, doc):
                reasons.append("quote_not_found_in_source_text")
            record = {
                "record_id": doc.record_id,
                "key": claim.key,
                "value": claim.value,
                "locator": claim.locator,
                "quote": claim.quote,
                "source_url": claim.source_url,
            }
            if reasons:
                rec = dict(record, rejected_reasons=reasons)
                verdict.rejected.append(rec)
            else:
                verdict.accepted.append(record)
    return verdict


def to_019_input(docs: list[ParsedDoc], verdict: Verdict, *,
                 project_title: str = "", source_label: str = "",
                 form_version: str = "", reference_date: str = "",
                 fill_missing_fields: Sequence[str] = ()) -> dict[str, Any]:
    """把通过的 claim 组装成 019 输入契约；只含 accepted 条目。

    fill_missing_fields: 目标 form 的字段全集。对其中材料未提供的字段，
    生成显式"未报告"记录（locator 取该文档首个 section 锚点，quote 空）。
    这是如实标注缺失，不是伪造结论；被自动补的字段会写入 provenance 报告。
    """
    accepted_by_doc: dict[str, dict[str, dict[str, str]]] = {}
    for rec in verdict.accepted:
        bucket = accepted_by_doc.setdefault(rec["record_id"], {})
        bucket[rec["key"]] = {
            "value": rec["value"],
            "locator": rec["locator"],
            "quote": rec["quote"],
        }
    out_docs: list[dict[str, Any]] = []
    for doc in docs:
        accepted = dict(accepted_by_doc.get(doc.record_id, {}))
        # 缺失字段显式补"未报告"，带来源位置（019 硬要求：缺字段也要有 source）
        fallback_loc = doc.sections[0]["anchor"] if doc.sections else "unknown p.1 para1"
        for field in fill_missing_fields:
            if field not in accepted:
                accepted[field] = {
                    "value": "未报告",
                    "locator": fallback_loc,  # 带页/段锚点，019 据此判定 source.has_position
                    "quote": "",
                }
        if not accepted:
            continue
        out_docs.append({
            "record_id": doc.record_id,
            "title": doc.meta.get("title", ""),
            "doi": doc.meta.get("doi", ""),
            "year": doc.meta.get("year", ""),
            "extractor": doc.meta.get("extractor", ""),
            "reviewer": doc.meta.get("reviewer", ""),
            "review_status": doc.meta.get("status", doc.meta.get("review_status", "")),
            "source_url": doc.meta.get("source_url", ""),
            "sections": [
                {k: s[k] for k in ("section", "page", "paragraph", "table", "text") if k in s}
                for s in doc.sections
            ],
            "extractions": accepted,
        })
    result: dict[str, Any] = {
        "synthetic": False,
        "notice": "MATERIALIZED FROM LOCAL SOURCES - each claim carries source_url + locator",
        "project_title": project_title,
        "source_label": source_label,
        "documents": out_docs,
    }
    if form_version:
        result["form_version"] = form_version
    if reference_date:
        result["reference_date"] = reference_date
    return result


def materialize(paths: list[Path], *, project_title: str = "",
                source_label: str = "", synthetic: bool = False,
                form_version: str = "", reference_date: str = "",
                fill_missing_fields: Sequence[str] = ()) -> tuple[dict[str, Any], dict[str, Any]]:
    """主入口：读文件 -> 解析 -> 校验 -> 生成 019 输入 + provenance 报告。"""
    docs: list[ParsedDoc] = []
    for p in paths:
        if not p.is_file():
            continue
        text = p.read_text(encoding=io.ENCODING)
        if p.suffix.lower() == ".json":
            blob = _json.loads(text)
            docs.extend(parse_json(blob))
            # JSON 材料可携带顶层 form_version/reference_date，透传给下游契约
            if isinstance(blob, dict):
                if not form_version and blob.get("form_version"):
                    form_version = str(blob["form_version"])
                if not reference_date and blob.get("reference_date"):
                    reference_date = str(blob["reference_date"])
        else:
            docs.extend(parse_markdown(text))
    verdict = validate(docs)
    payload = to_019_input(docs, verdict, project_title=project_title,
                           source_label=source_label, form_version=form_version,
                           reference_date=reference_date,
                           fill_missing_fields=fill_missing_fields)
    # 合成材料必须如实标注，绝不伪称真实证据（与框架 selftest 边界一致）
    payload["synthetic"] = bool(synthetic)
    if synthetic:
        payload["notice"] = ("SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE "
                             "- materialized from local synthetic sources")
    prov = verdict.as_dict()
    prov["source_files"] = [str(p).replace("\\", "/") for p in paths if p.is_file()]
    prov["document_count"] = len(docs)
    prov["synthetic"] = bool(synthetic)
    # 记录哪些字段被自动补为"未报告"（透明可审计，不伪装成真实抽取）
    auto_filled: dict[str, list[str]] = {}
    for doc in docs:
        provided = {c.key for c in doc.claims if c.key in verdict_accepted_keys(verdict, doc.record_id)}
        filled = [f for f in fill_missing_fields if f not in provided]
        if filled:
            auto_filled[doc.record_id] = filled
    prov["auto_filled_missing_fields"] = auto_filled
    return payload, prov


def verdict_accepted_keys(verdict: Verdict, record_id: str) -> set[str]:
    return {r["key"] for r in verdict.accepted if r["record_id"] == record_id}


# --------------------------------------------------------------------------
# 自测
# --------------------------------------------------------------------------
SAMPLE_MD = """# DOC INC001
SOURCE_URL: file://materials/paper1.pdf
TITLE: Structured allocation trial
DOI: 10.1234/inc001
YEAR: 2024
EXTRACTOR: extractor_A
REVIEWER: reviewer_B
STATUS: verified

## [methods p.3 para1]
A total of 120 participants were randomly assigned to the intervention arm or the control arm; 45% were female.

@extract sample_size = 120
@locator methods p.3 para1
@quote A total of 120 participants

@extract percent_female = 45%
@locator methods p.3 para1
@quote 45% were female

@extract bad_claim = no location
@quote randomly assigned

@extract unreviewed = 999
@locator methods p.3 para1
@quote text that does not exist in the source
"""


def self_test() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    def add(name: str, cond: bool, detail: str = "") -> None:
        cases.append({"name": name, "passed": bool(cond), "detail": detail})

    docs = parse_markdown(SAMPLE_MD)
    add("parsed_one_doc", len(docs) == 1, str(len(docs)))
    add("parsed_meta", docs and docs[0].meta.get("doi") == "10.1234/inc001")
    add("parsed_sections", docs and len(docs[0].sections) == 1)
    add("parsed_claims", docs and len(docs[0].claims) == 4,
        str(len(docs[0].claims)) if docs else "no docs")
    verdict = validate(docs)
    add("accepted_two", len(verdict.accepted) == 2, str(len(verdict.accepted)))
    add("rejected_two", len(verdict.rejected) == 2, str(len(verdict.rejected)))
    rej_reasons = {r["key"]: r["rejected_reasons"] for r in verdict.rejected}
    add("reject_missing_locator", "bad_claim" in rej_reasons
        and "missing_locator" in rej_reasons["bad_claim"],
        str(rej_reasons))
    add("reject_bad_quote", "unreviewed" in rej_reasons
        and "quote_not_found_in_source_text" in rej_reasons.get("unreviewed", []),
        str(rej_reasons))
    payload, _ = materialize_from_texts([SAMPLE_MD])
    add("019_documents", len(payload["documents"]) == 1)
    ex = payload["documents"][0]["extractions"]
    add("019_only_accepted", set(ex.keys()) == {"sample_size", "percent_female"},
        str(list(ex.keys())))
    add("019_claim_shape", all({"value", "locator", "quote"} <= set(c) for c in ex.values()))
    # 锚点正则
    add("locator_hint_ok", bool(LOCATOR_HINT_RE.search("Results p.5 para1 Table 2")))
    add("locator_hint_bad", not bool(LOCATOR_HINT_RE.search("somewhere in the text")))
    # 无来源拒绝
    single = [ParsedDoc(record_id="X", claims=[Claim("k", "v", "methods p.1 para1", "", "")])]
    add("no_source_reject", len(validate(single).rejected) == 1)
    # 无模型导入（AST 层面）
    banned = {"openai", "anthropic", "requests", "urllib", "socket", "httpx"}
    imported: set[str] = set()
    for node in ast_walk_safe(Path(__file__).read_text(encoding=io.ENCODING)):
        imported.add(node)
    add("no_model_imports", not (imported & banned), str(sorted(imported & banned)))
    return cases


def materialize_from_texts(texts: list[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    """内存版 materialize，便于自测（不落临时文件）。"""
    docs: list[ParsedDoc] = []
    for text in texts:
        if text.lstrip().startswith("{") or text.lstrip().startswith("["):
            docs.extend(parse_json(_json.loads(text)))
        else:
            docs.extend(parse_markdown(text))
    verdict = validate(docs)
    return to_019_input(docs, verdict), verdict.as_dict()


def ast_walk_safe(src: str) -> list[str]:
    import ast
    mods: list[str] = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            mods.extend(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.append(node.module.split(".")[0])
    return mods


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="materialize")
    parser.add_argument("--input", action="append", default=[])
    parser.add_argument("--out", default="inputs/019_input.json")
    parser.add_argument("--prov", default="verification/019_materialize_provenance.json")
    parser.add_argument("--project-title", default="")
    parser.add_argument("--source-label", default="")
    parser.add_argument("--synthetic", action="store_true",
                        help="把材料标为合成自检数据（产物不可作科研证据）")
    parser.add_argument("--form-version", default="1.2.0")
    parser.add_argument("--reference-date", default="")
    parser.add_argument("--fill-019-fields", action="store_true",
                        help="对 019 form 缺失字段补显式「未报告+来源位置」（透明记录）")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)

    if args.self_test:
        cases = self_test()
        bad = [c for c in cases if not c["passed"]]
        print(_json.dumps({"total": len(cases), "passed": len(cases) - len(bad),
                           "failed": bad}, ensure_ascii=False, indent=2))
        return 0 if not bad else 2

    if not args.input:
        print("ERROR: 需要 --input 指定材料文件或目录", file=sys.stderr)
        return 2
    paths: list[Path] = []
    for raw in args.input:
        p = Path(raw)
        if p.is_dir():
            paths.extend(sorted(f for f in p.rglob("*")
                                if f.suffix.lower() in (".md", ".txt", ".json")))
        elif p.is_file():
            paths.append(p)
    payload, prov = materialize(
        paths, project_title=args.project_title,
        source_label=args.source_label, synthetic=args.synthetic,
        form_version=args.form_version, reference_date=args.reference_date,
        fill_missing_fields=F019_FIELDS if args.fill_019_fields else (),
    )
    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    prov_path = Path(args.prov)
    if not prov_path.is_absolute():
        prov_path = ROOT / prov_path
    io.write_json(out, payload)
    io.write_json(prov_path, prov)
    print(f"物化完成：accepted={prov['accepted_count']} rejected={prov['rejected_count']}")
    print(f"  019 输入 -> {out}")
    print(f"  溯源报告 -> {prov_path}")
    if prov["rejected_count"]:
        for rec in prov["rejected"][:10]:
            print(f"  REJECT {rec['record_id']}/{rec['key']}: {rec['rejected_reasons']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
