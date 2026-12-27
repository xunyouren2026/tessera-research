# -*- coding: utf-8 -*-
"""确定性、可校验的文件 IO。

设计要点：
* 所有写入都是"临时文件 + os.replace"的原子写，避免半截产物被下游读到；
* 所有 JSON 写入使用固定排序键与固定缩进，保证同输入产出字节级一致（可复现）；
* 每个产物都可计算 SHA-256，供 064 记录完整性校验与 065 备份清单使用；
* 读侧严格：文件不存在、JSON 损坏、CSV 缺表头都会抛带路径的异常，
  绝不返回"看起来像真的"的默认假数据。
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

ENCODING = "utf-8"


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _atomic_write_bytes(path: Path, payload: bytes) -> Path:
    ensure_dir(path.parent)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return path


def atomic_write_text(path: Path, text: str) -> Path:
    return _atomic_write_bytes(path, text.encode(ENCODING))


def atomic_write_bytes(path: Path, payload: bytes) -> Path:
    return _atomic_write_bytes(path, payload)


def _json_default(value: Any) -> Any:
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    raise TypeError(f"不可 JSON 序列化的类型: {type(value).__name__}")


def dumps_json(obj: Any, *, pretty: bool = True) -> str:
    if pretty:
        return json.dumps(obj, ensure_ascii=False, indent=2,
                          sort_keys=True, default=_json_default) + "\n"
    return json.dumps(obj, ensure_ascii=False,
                      sort_keys=True, default=_json_default)


def write_json(path: Path, obj: Any, *, pretty: bool = True) -> Path:
    return atomic_write_text(path, dumps_json(obj, pretty=pretty))


def read_json(path: Path) -> Any:
    if not path.is_file():
        raise FileNotFoundError(f"JSON 输入不存在：{path}")
    text = path.read_text(encoding=ENCODING)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON 损坏：{path}（第 {exc.lineno} 行）：{exc.msg}") from exc


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]],
              fieldnames: Sequence[str] | None = None) -> Path:
    rows = list(rows)
    if fieldnames is None:
        if not rows:
            raise ValueError(f"写 CSV 时既无数据也无表头：{path}")
        keys: list[str] = []
        for row in rows:
            for key in row:
                if key not in keys:
                    keys.append(str(key))
        fieldnames = keys
    else:
        fieldnames = [str(k) for k in fieldnames]
    ensure_dir(path.parent)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding=ENCODING, newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames,
                                    extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            for row in rows:
                writer.writerow({k: _csv_cell(row.get(k)) for k in fieldnames})
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return path


def _csv_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, float) and not math.isfinite(value):
        return ""
    if isinstance(value, (dict, list, tuple, set)):
        return dumps_json(value, pretty=False)
    return value


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"CSV 输入不存在：{path}")
    with path.open("r", encoding=ENCODING, newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV 缺表头：{path}")
        rows = [dict(row) for row in reader]
    return rows


def write_jsonl(path: Path, records: Iterable[Mapping[str, Any]]) -> Path:
    lines = [dumps_json(rec, pretty=False).rstrip("\n") for rec in records]
    payload = ("\n".join(lines) + ("\n" if lines else "")).encode(ENCODING)
    return _atomic_write_bytes(path, payload)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"JSONL 输入不存在：{path}")
    out: list[dict[str, Any]] = []
    for lineno, line in enumerate(path.read_text(encoding=ENCODING).splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSONL 第 {lineno} 行损坏：{path}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"JSONL 第 {lineno} 行不是对象：{path}")
        out.append(value)
    return out


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 128), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_obj(obj: Any) -> str:
    return sha256_bytes(dumps_json(obj, pretty=False).encode(ENCODING))


def file_record(path: Path, *, base: Path | None = None) -> dict[str, Any]:
    """供清单/备份/完整性校验使用的统一文件描述。"""
    rel = str(path.relative_to(base)) if base is not None and path.is_relative_to(base) else str(path)
    stat = path.stat()
    return {
        "path": rel.replace("\\", "/"),
        "sha256": sha256_file(path),
        "size_bytes": stat.st_size,
        "mtime_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc)
                      .isoformat(timespec="seconds"),
    }


def markdown_table(headers: Sequence[str],
                   rows: Sequence[Sequence[Any]]) -> str:
    """把结构化数据渲染成 Markdown 表格；不生成任何结论性文字。"""
    head = [str(h) for h in headers]
    body = [[_md_cell(v) for v in row] for row in rows]
    lines = ["| " + " | ".join(head) + " |",
             "|" + "|".join(["---"] * len(head)) + "|"]
    for row in body:
        padded = list(row) + [""] * (len(head) - len(row))
        lines.append("| " + " | ".join(padded[:len(head)]) + " |")
    return "\n".join(lines) + "\n"


def _md_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.6g}"
    if isinstance(value, (dict, list)):
        return "`" + dumps_json(value, pretty=False).replace("|", "\\|") + "`"
    return str(value).replace("|", "\\|").replace("\n", " ")


def numbered_sections(pairs: Sequence[tuple[str, str]]) -> str:
    """把 (标题, 正文) 渲染为 markdown；正文原样保留，不替用户补写内容。"""
    chunks: list[str] = []
    for index, (title, body) in enumerate(pairs, 1):
        chunks.append(f"## {index}. {title}\n\n{body.strip()}\n")
    return "\n".join(chunks)


def safe_name(text: str) -> str:
    allowed = "".join(c if c.isalnum() or c in "-_." else "_" for c in text.strip())
    return allowed.strip("._") or "unnamed"
