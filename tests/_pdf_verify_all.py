"""Independent PDF structural verifier.

Re-parses PDF bytes from disk WITHOUT using any step implementation code,
to confirm the PDFs are genuine PDF 1.4 files (not renamed text).
"""
import json
import re

TARGETS = [
    r"E:\research_project\082_full_draft_v1\outputs\082_draft_v1.pdf",
    r"E:\research_project\090_submission\outputs\090_submission_receipt.pdf",
    r"E:\research_project\096_resubmission\outputs\096_resubmission.pdf",
    r"E:\research_project\097_thesis_integration\outputs\097_thesis_draft.pdf",
    r"E:\research_project\098_defense_slides\outputs\098_slides.pdf",
    r"E:\research_project\100_final_defense\outputs\100_final_thesis.pdf",
]


def verify(path):
    r = {"path": path}
    try:
        b = open(path, "rb").read()
    except Exception as exc:
        r["error"] = repr(exc)
        return r
    r["bytes"] = len(b)
    r["head_ok"] = b.startswith(b"%PDF-1.4")
    r["eof_ok"] = b.rstrip().endswith(b"%%EOF")
    m = re.search(rb"startxref\s+(\d+)", b)
    if not m:
        r["xref_ok"] = False
        return r
    off = int(m.group(1))
    r["startxref"] = off
    r["xref_ok"] = b[off:off + 4] == b"xref"
    # Parse fixed-width 20-byte xref entries in the first subsection.
    seg = b[off:off + 4000]
    first = re.match(rb"xref\s+(\d+)\s+(\d+)\s", seg)
    if not first:
        r["entries_ok"] = False
        return r
    start, count = int(first.group(1)), int(first.group(2))
    body_start = off + first.end()
    bad = []
    checked = 0
    for i in range(count):
        rec = b[body_start + i * 20: body_start + (i + 1) * 20]
        if len(rec) != 20:
            bad.append((start + i, "short_entry"))
            continue
        o, g, t = rec[:10], rec[11:16], rec[17:18]
        if t == b"n":
            oo = int(o)
            checked += 1
            if not re.match(rb"\d+ 0 obj", b[oo:oo + 24]):
                bad.append((start + i, oo, b[oo:oo + 12].decode("latin-1", "replace")))
    r["xref_entries"] = count
    r["inuse_checked"] = checked
    r["bad_offsets"] = bad
    r["offsets_all_valid"] = not bad
    # Cross-check object count and page structure.
    objs = set(int(x) for x in re.findall(rb"(?m)^(\d+) 0 obj", b))
    r["obj_count"] = len(objs)
    r["size_field"] = int(re.search(rb"/Size (\d+)", b).group(1))
    r["size_matches"] = (r["size_field"] == count)
    pages = len(re.findall(rb"/Type\s*/Page[^s]", b))
    cnt = re.search(rb"/Count (\d+)", b)
    r["page_objs"] = pages
    r["count_field"] = int(cnt.group(1)) if cnt else None
    r["pages_consistent"] = (r["count_field"] == pages)
    r["has_catalog"] = b"/Type /Catalog" in b or b"/Type/Catalog" in b
    r["has_font"] = b"/BaseFont /Helvetica" in b
    r["has_contents"] = (b"BT" in b) and (b"ET" in b) and (b"stream" in b)
    r["tj_count"] = len(re.findall(rb"\bTj\b", b))
    r["valid"] = bool(r["head_ok"] and r["eof_ok"] and r["xref_ok"]
                      and r["offsets_all_valid"] and r["size_matches"]
                      and r["pages_consistent"] and r["has_catalog"]
                      and r["has_font"] and r["has_contents"] and r["tj_count"] > 0)
    return r


out = [verify(p) for p in TARGETS]
with open(r"E:\research_project\verification\_pdf_all_probe.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("PROBE_DONE", sum(1 for o in out if o.get("valid")), "/", len(out))
