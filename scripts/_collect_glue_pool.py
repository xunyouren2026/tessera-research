# -*- coding: utf-8 -*-
"""003 重做（新课题）：OpenAlex 题名+摘要短语检索，收集手性-粘附真实摘要候选池。

只做取材，不生成步骤正文、不写科研结论：
  * 用 title_and_abstract.search 短语检索（比泛 search 精确得多）；
  * 硬闸门：题名或摘要必须同时出现「手性词」与「粘附词」，否则丢弃；
  * 只保留 OpenAlex 真实返回的 title / abstract_inverted_index / doi / year / venue；
  * 输出 verification/glue_pool.json。
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "verification" / "glue_pool.json"

UA = "research-agent/1.0 (mailto:researcher@example.org)"
BASE = "https://api.openalex.org/works"
FROM_DATE = "2024-11-15"
TO_DATE = "2026-11-15"

QUERIES = [
    ("Q1", "chiral adhesion"),
    ("Q2", "chirality adhesion"),
    ("Q3", "enantioselective adhesion"),
    ("Q4", "enantiomer adhesion"),
    ("Q5", "chiral adhesive"),
    ("Q6", "cholesteric adhesion"),
    ("Q7", "liquid crystal elastomer adhesion"),
    ("Q8", "chiral recognition interface adhesion"),
    ("Q9", "helical polymer adhesion"),
    ("Q10", "chirality-dependent adhesion"),
    ("Q11", "chiral surface adhesion force"),
    ("Q12", "enantioselective adsorption adhesion"),
    ("Q13", "helical nanostructure adhesion"),
    ("Q14", "chiral hydrogel tissue adhesion"),
    ("Q15", "liquid crystal elastomer adhesive"),
    ("Q16", "cholesteric elastomer adhesion"),
    ("Q17", "chiral nematic adhesive"),
    ("Q18", "mussel inspired chiral adhesion"),
]

CHIRAL_TERMS = [
    "chiral", "chirality", "enantioselective", "enantiomer", "homochiral",
    "heterochiral", "racemic", "cholesteric", "helical", "helicity",
    "handedness", "optical activity",
]
ADHESION_TERMS = [
    "adhesion", "adhesive", "bonding strength", "peel", "lap shear",
    "shear strength", "tack", "debonding", "interfacial toughness",
    "work of adhesion",
]


def invert_abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    pairs: list[tuple[int, str]] = []
    for word, positions in inv.items():
        for p in positions:
            pairs.append((int(p), word))
    pairs.sort(key=lambda x: x[0])
    return " ".join(w for _, w in pairs)


def fetch(query: str, per_page: int = 30) -> list[dict]:
    params = {
        "filter": (f"title_and_abstract.search:{query},"
                   f"from_publication_date:{FROM_DATE},to_publication_date:{TO_DATE},"
                   "has_abstract:true"),
        "per-page": str(per_page),
        "sort": "cited_by_count:desc",
        "select": "id,doi,title,publication_year,abstract_inverted_index,"
                  "primary_location,type,cited_by_count",
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as resp:
                return json.load(resp).get("results", [])
        except Exception as exc:  # noqa: BLE001
            print(f"  retry {attempt + 1} {query!r}: {type(exc).__name__}",
                  file=sys.stderr)
            time.sleep(4 * (attempt + 1))
    return []


def hits(text: str, terms: list[str]) -> list[str]:
    low = text.lower()
    return [t for t in terms if t in low]


def main() -> int:
    pool: dict[str, dict] = {}
    stats: dict[str, dict] = {}
    for tag, q in QUERIES:
        results = fetch(q)
        added = rejected = 0
        for item in results:
            title = (item.get("title") or "").strip()
            abstract = invert_abstract(item.get("abstract_inverted_index"))
            if not title or len(abstract) < 120:
                rejected += 1
                continue
            blob = title + " " + abstract
            ch, ad = hits(blob, CHIRAL_TERMS), hits(blob, ADHESION_TERMS)
            if not ch or not ad:
                rejected += 1
                continue
            key = " ".join(title.lower().split())
            if key in pool:
                continue
            loc = item.get("primary_location") or {}
            src = (loc.get("source") or {}) if isinstance(loc, dict) else {}
            pool[key] = {
                "title": title,
                "abstract": abstract,
                "doi": (item.get("doi") or "").replace("https://doi.org/", ""),
                "year": item.get("publication_year"),
                "venue": (src.get("display_name") or "").strip(),
                "openalex_id": item.get("id"),
                "query_tag": tag,
                "query": q,
                "chiral_hits": ch,
                "adhesion_hits": ad,
                "cited_by": item.get("cited_by_count", 0),
            }
            added += 1
        stats[tag] = {"query": q, "raw": len(results), "kept": added,
                      "rejected": rejected}
        print(f"{tag} {q!r}: raw={len(results)} kept={added} (pool={len(pool)})",
              file=sys.stderr)
        time.sleep(1)

    items = sorted(pool.values(),
                   key=lambda x: (-len(x["chiral_hits"]) - len(x["adhesion_hits"]),
                                  -(x["cited_by"] or 0)))
    payload = {
        "source": "OpenAlex works API (title_and_abstract.search)",
        "query_date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "window": [FROM_DATE, TO_DATE],
        "gate": "题名+摘要须同时含手性词与粘附词",
        "query_stats": stats,
        "pool_size": len(items),
        "items": items,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"pool_size": len(items),
                      "stats": {k: v["kept"] for k, v in stats.items()},
                      "out": str(OUT)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
