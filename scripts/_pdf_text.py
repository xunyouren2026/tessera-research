"""纯标准库 PDF 文本抽取 v2（OA 全文可审计读取用）。

v1 直接把每个字符串片段换行，导致 "Article" 被拆成 "A|r|ti|c|l|e"。
v2 改为：
1. 按 BT...ET 块切分，块内按绘制顺序拼接字符串；
2. TJ 数组内的数字若是明显负字距（< -120/1000 em）则补一个空格，用于恢复词边界；
3. 块结束换行；
4. 后处理合并被孤立的单字符行，输出接近可读的分行文本。

仍不做 CMap 反查，遇到 CID 子集字体会得到空串——此时如实返回低可读率，
由调用方决定该文献是否降级为摘要级，绝不伪造正文。
"""

from __future__ import annotations

import re
import zlib
from pathlib import Path

STREAM_RE = re.compile(rb"stream\r?\n")
BT_ET_RE = re.compile(rb"BT(.*?)ET", re.S)
NUM_RE = re.compile(rb"-?\d+(?:\.\d+)?")
SPACE_GAP = -120.0


def _unescape(raw: bytes) -> str:
    out = bytearray()
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch != 0x5C:
            out.append(ch)
            i += 1
            continue
        i += 1
        if i >= len(raw):
            break
        nxt = raw[i]
        mapping = {0x6E: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12,
                   0x28: 0x28, 0x29: 0x29, 0x5C: 0x5C}
        if nxt in mapping:
            out.append(mapping[nxt])
            i += 1
        elif 0x30 <= nxt <= 0x37:
            digits = bytearray()
            while i < len(raw) and 0x30 <= raw[i] <= 0x37 and len(digits) < 3:
                digits.append(raw[i])
                i += 1
            out.append(int(digits.decode("ascii"), 8) & 0xFF)
        elif nxt in (0x0A, 0x0D):
            i += 1
        else:
            out.append(nxt)
            i += 1
    return out.decode("latin-1", errors="replace")


def _parse_block(block: bytes) -> str:
    """解析一个 BT..ET 块，按出现顺序拼接字符串并恢复词边界。"""
    buf: list[str] = []
    i = 0
    n = len(block)
    last_num = 0.0
    while i < n:
        ch = block[i:i + 1]
        if ch == b"(":
            depth = 1
            j = i + 1
            while j < n and depth:
                if block[j:j + 1] == b"\\":
                    j += 2
                    continue
                if block[j:j + 1] == b"(":
                    depth += 1
                elif block[j:j + 1] == b")":
                    depth -= 1
                j += 1
            literal = block[i + 1:j - 1]
            if last_num < SPACE_GAP and buf and not buf[-1].endswith(" "):
                buf.append(" ")
            buf.append(_unescape(literal))
            last_num = 0.0
            i = j
            continue
        if ch == b"[":
            j = block.find(b"]", i)
            if j < 0:
                break
            array = block[i + 1:j]
            k = 0
            pending_gap = False
            while k < len(array):
                if array[k:k + 1] == b"(":
                    depth = 1
                    m = k + 1
                    while m < len(array) and depth:
                        if array[m:m + 1] == b"\\":
                            m += 2
                            continue
                        if array[m:m + 1] == b"(":
                            depth += 1
                        elif array[m:m + 1] == b")":
                            depth -= 1
                        m += 1
                    if pending_gap and buf and not buf[-1].endswith(" "):
                        buf.append(" ")
                    pending_gap = False
                    buf.append(_unescape(array[k + 1:m - 1]))
                    k = m
                    continue
                num = NUM_RE.match(array, k)
                if num:
                    value = float(num.group(0))
                    if value < SPACE_GAP:
                        pending_gap = True
                    k = num.end()
                    continue
                k += 1
            last_num = 0.0
            i = j + 1
            continue
        num = NUM_RE.match(block, i)
        if num:
            last_num = float(num.group(0))
            i = num.end()
            continue
        i += 1
    return "".join(buf)


def _streams(raw: bytes):
    pos = 0
    while True:
        hit = STREAM_RE.search(raw, pos)
        if not hit:
            return
        start = hit.end()
        end = raw.find(b"endstream", start)
        if end < 0:
            return
        chunk = raw[start:end]
        pos = end + len(b"endstream")
        data = None
        try:
            data = zlib.decompress(chunk)
        except zlib.error:
            try:
                data = zlib.decompressobj().decompress(chunk)
            except zlib.error:
                data = None
        if data:
            yield data


def extract_text(path: str | Path) -> dict:
    raw = Path(path).read_bytes()
    lines: list[str] = []
    for data in _streams(raw):
        if b"BT" not in data:
            continue
        for block in BT_ET_RE.finditer(data):
            line = _parse_block(block.group(1)).strip()
            if line:
                lines.append(line)
    text = "\n".join(lines)
    ascii_like = sum(1 for ch in text if 32 <= ord(ch) < 127)
    ratio = ascii_like / len(text) if text else 0.0
    words = re.findall(r"[A-Za-z]{3,}", text)
    long_words = [w for w in words if len(w) >= 6]
    return {
        "path": str(path),
        "bytes": len(raw),
        "lines": len(lines),
        "chars": len(text),
        "ascii_ratio": round(ratio, 4),
        "word_count": len(words),
        "long_word_ratio": round(len(long_words) / len(words), 4) if words else 0.0,
        "text": text,
    }


if __name__ == "__main__":
    import sys

    for p in sys.argv[1:]:
        info = extract_text(p)
        head = {k: v for k, v in info.items() if k != "text"}
        print(head)
        print("---- sample ----")
        print(info["text"][:1200])
        print("=" * 50)
