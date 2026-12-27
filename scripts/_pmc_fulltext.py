"""从 PMC 开放获取页面抽取结构化全文（section -> paragraphs）。

用途：004 精读矩阵要「局限来自原文」，摘要级引句强度不够；
PMC OA 文章的 HTML 本身就是出版方许可的全文，可作合法来源。

只做结构抽取，不改写文字；段落文本按原文保留（仅折叠空白）。
"""

from __future__ import annotations

import html
import re
import urllib.request
from pathlib import Path

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/121.0 Safari/537.36")
TAG_RE = re.compile(r"<[^>]+>")
BLOCK_RE = re.compile(r"<(h1|h2|h3|h4|p)\b[^>]*>(.*?)</\1>", re.S | re.I)


CACHE_DIR = Path("E:/research_project/verification/pmc_html")


def fetch_html(pmcid: str, timeout: int = 45) -> str:
    """带磁盘缓存抓取；PMC 对重复请求会限流，同一篇只抓一次。"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache = CACHE_DIR / f"{pmcid}.html"
    if cache.exists() and cache.stat().st_size > 50000:
        return cache.read_text(encoding="utf-8", errors="replace")
    url = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        page = resp.read().decode("utf-8", "replace")
    if len(page) > 50000:
        cache.write_text(page, encoding="utf-8")
    return page


def _clean(fragment: str) -> str:
    text = TAG_RE.sub(" ", fragment)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def extract(pmcid: str) -> dict:
    page = fetch_html(pmcid)
    start = page.find("<article")
    end = page.find("</article>", start)
    body = page[start:end] if start >= 0 and end > start else page
    sections: list[dict] = []
    current = ""
    for match in BLOCK_RE.finditer(body):
        tag = match.group(1).lower()
        text = _clean(match.group(2))
        if not text:
            continue
        if tag in ("h1", "h2", "h3", "h4"):
            current = text
            sections.append({"section": current, "paragraphs": []})
            continue
        if len(text) < 60:
            continue
        if not sections:
            sections.append({"section": "Body", "paragraphs": []})
        sections[-1]["paragraphs"].append(text)
    return {
        "pmcid": pmcid,
        "url": f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
        "section_count": len(sections),
        "paragraph_count": sum(len(s["paragraphs"]) for s in sections),
        "chars": sum(len(p) for s in sections for p in s["paragraphs"]),
        "sections": sections,
    }


def flatten(doc: dict) -> str:
    """把结构化全文摊平成可做「逐字子串」校验的连续文本。"""
    parts = []
    for sec in doc["sections"]:
        parts.append(sec["section"])
        parts.extend(sec["paragraphs"])
    return "\n".join(parts)


if __name__ == "__main__":
    import json
    import sys

    for pmcid in sys.argv[1:]:
        d = extract(pmcid)
        print(json.dumps({k: d[k] for k in
                          ("pmcid", "section_count", "paragraph_count", "chars")},
                         ensure_ascii=False))
        for sec in d["sections"][:6]:
            print("  ##", sec["section"], "| paras=", len(sec["paragraphs"]))
            for p in sec["paragraphs"][:1]:
                print("     ", p[:150])
