"""采集 OA 全文可得的手性-黏附文献候选（OpenAlex，限定 is_oa）+ 下载 PDF。

与 _collect_glue_pool.py 的区别：
- 上次只按主题检索，拿到的是"有没有这篇"，不管能不能读全文；
- 这次加 open_access.is_oa:true，并在结果里筛出带 pdf_url 的 location，
  因为 004 要做全文级精读，拿不到全文的篇目不能当真精读。

输出：
  verification/glue_oa_pool.json   候选（含 pdf_url、OA 状态）
  verification/oa_pdf/*.pdf        实际下载成功的 PDF
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path("E:/research_project")
OUT_POOL = ROOT / "verification" / "glue_oa_pool.json"
PDF_DIR = ROOT / "verification" / "oa_pdf"
UA = "research-agent/1.0 (mailto:researcher@example.org)"
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

QUERIES = [
    "chiral adhesion",
    "enantioselective adhesion",
    "chirality adhesion",
    "chiral adhesive",
    "cholesteric adhesion",
    "helical polymer adhesion",
    "liquid crystal elastomer adhesion",
    "enantiomer adhesion",
    "chiral recognition interface",
    "supramolecular adhesive chirality",
    "helical fiber wet adhesion",
    "chiral hydrogel tissue adhesion",
    "enantiomeric excess material property",
    "homochiral versus racemic assembly",
    "chiral supramolecular polymer adhesion",
]

FROM_DATE = "2023-01-01"
TO_DATE = "2026-11-17"


def fetch(url: str, tries: int = 3) -> dict | None:
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=45) as resp:
                return json.load(resp)
        except Exception as exc:  # noqa: BLE001
            if attempt == tries - 1:
                print("  fail", type(exc).__name__, str(exc)[:70])
                return None
            time.sleep(4 * (attempt + 1))
    return None


def collect() -> dict:
    found: dict[str, dict] = {}
    for phrase in QUERIES:
        flt = ",".join([
            "title_and_abstract.search:" + phrase,
            "from_publication_date:" + FROM_DATE,
            "to_publication_date:" + TO_DATE,
            "has_abstract:true",
            "open_access.is_oa:true",
        ])
        params = {
            "filter": flt,
            "per-page": "25",
            "sort": "relevance_score:desc",
            "select": ("id,doi,title,publication_year,primary_location,"
                       "locations,open_access,type,abstract_inverted_index"),
        }
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
        data = fetch(url)
        if not data:
            continue
        total = data.get("meta", {}).get("count")
        print(f"{phrase:42s} count={total}")
        for work in data.get("results", []):
            doi = (work.get("doi") or "").replace("https://doi.org/", "")
            if not doi:
                continue
            locs = work.get("locations") or []
            pdfs = [l.get("pdf_url") for l in locs if l.get("pdf_url")]
            oa = work.get("open_access") or {}
            if not pdfs and not oa.get("oa_url"):
                continue
            entry = {
                "doi": doi,
                "title": (work.get("title") or "").strip(),
                "year": work.get("publication_year"),
                "type": work.get("type"),
                "oa_status": oa.get("oa_status"),
                "oa_url": oa.get("oa_url"),
                "pdf_urls": pdfs,
                "query": phrase,
                "abstract": _rebuild_abstract(work.get("abstract_inverted_index")),
            }
            prev = found.get(doi)
            if prev is None or (not prev["pdf_urls"] and pdfs):
                found[doi] = entry
        time.sleep(1)
    return found


def _rebuild_abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    slots: list[tuple[int, str]] = []
    for word, positions in inv.items():
        for pos in positions:
            slots.append((pos, word))
    slots.sort()
    return " ".join(w for _, w in slots)


def download(pool: dict, limit: int = 30) -> dict:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict] = {}
    for doi, entry in list(pool.items()):
        if len(results) >= limit:
            break
        name = hashlib.sha1(doi.encode()).hexdigest()[:12]
        path = PDF_DIR / f"{name}.pdf"
        if path.exists() and path.stat().st_size > 20000:
            results[doi] = {"path": str(path), "bytes": path.stat().st_size,
                            "status": "cached"}
            continue
        ok = False
        for url in entry["pdf_urls"][:2] + ([entry["oa_url"]] if entry["oa_url"] else []):
            if not url:
                continue
            try:
                req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA})
                with urllib.request.urlopen(req, timeout=60) as resp:
                    blob = resp.read()
                if blob[:4] != b"%PDF":
                    continue
                path.write_bytes(blob)
                results[doi] = {"path": str(path), "bytes": len(blob),
                                "status": "downloaded", "url": url}
                ok = True
                break
            except Exception as exc:  # noqa: BLE001
                last = f"{type(exc).__name__}: {str(exc)[:60]}"
                results.setdefault(doi, {"status": "failed", "error": last})
        if not ok:
            results.setdefault(doi, {"status": "failed", "error": "no usable pdf url"})
        time.sleep(0.6)
    return results


def main() -> int:
    found = collect()
    print("candidates:", len(found), "with pdf:", sum(1 for v in found.values() if v["pdf_urls"]))
    downloads = download(found)
    OUT_POOL.write_text(json.dumps({"candidates": found, "downloads": downloads},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
    ok = [d for d in downloads.items() if d[1].get("status") in ("downloaded", "cached")]
    print("downloaded pdf:", len(ok))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
