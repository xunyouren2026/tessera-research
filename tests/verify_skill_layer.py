# -*- coding: utf-8 -*-
"""SKILL 接入层回归检查（只读，不改任何文件）。

用法：python tests/verify_skill_layer.py
检查：
  1. 100 个步骤 SKILL.md 均有合法 frontmatter（name/description）
  2. description 含步号与触发语，长度 <= 1024
  3. 每个 SKILL.md 有「## 执行」节且写入可执行命令
  4. 工具行不再指向不存在的 extras/vendored 路径
  5. 项目根 SKILL.md（路由层）存在且 name=research-workflow-100、覆盖 8 个阶段
  6. research_tasks.md 每行状态合法；existing_statuses() 能正确保留已有状态
"""
from __future__ import annotations

import hashlib
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LEGACY_DIR = ROOT / "scripts" / "legacy"
sys.path.insert(0, str(LEGACY_DIR))
import build_steps  # noqa: E402

NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
STATUS_OK = {"未开始", "进行中", "待验证", "已完成"}
DEAD_PATH_RE = re.compile(r"^- .*：extras/vendored/", re.M)


def split_front(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    head, body = text[3:end].strip(), text[end + 4:]
    meta = {}
    for line in head.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, body


def check_step_skill(path: Path, num: int) -> list[str]:
    errs = []
    text = path.read_text(encoding="utf-8")
    meta, body = split_front(text)
    if not meta:
        return ["%s: 缺 frontmatter" % path.parent.name]
    name = meta.get("name", "")
    desc = meta.get("description", "")
    if not NAME_RE.match(name):
        errs.append("%s: name 不合法 %r" % (path.parent.name, name))
    if not desc:
        errs.append("%s: 缺 description" % path.parent.name)
    elif len(desc) > 1024:
        errs.append("%s: description 超长 %d" % (path.parent.name, len(desc)))
    if "第 %03d 步" % num not in desc:
        errs.append("%s: description 未含步号" % path.parent.name)
    if "## 执行" not in body:
        errs.append("%s: 缺「## 执行」节" % path.parent.name)
    if "run %03d --selftest" % num not in body:
        errs.append("%s: 执行节缺 run 命令" % path.parent.name)
    if DEAD_PATH_RE.search(body):
        errs.append("%s: 工具行仍指向 extras/vendored 死路径" % path.parent.name)
    return errs


def main() -> int:
    errs: list[str] = []
    steps = sorted([p for p in ROOT.iterdir()
                    if p.is_dir() and re.match(r"^\d{3}_", p.name)])
    if len(steps) != 100:
        errs.append("步骤目录数不是 100：%d" % len(steps))
    for i, d in enumerate(steps, 1):
        p = d / "SKILL.md"
        if not p.is_file():
            errs.append("%s: 缺 SKILL.md" % d.name)
            continue
        errs += check_step_skill(p, i)

    router = ROOT / "SKILL.md"
    if not router.is_file():
        errs.append("缺项目根路由 SKILL.md")
    else:
        meta, body = split_front(router.read_text(encoding="utf-8"))
        if meta.get("name") != "research-workflow-100":
            errs.append("路由 SKILL.md name 不是 research-workflow-100")
        phases = sum(1 for x in range(1, 9) if ("阶段" + "一二三四五六七八"[x - 1]) in body)
        if phases != 8:
            errs.append("路由 SKILL.md 未覆盖 8 个阶段（命中 %d）" % phases)

    ledger = ROOT / "research_tasks.md"
    if not ledger.is_file():
        errs.append("缺 research_tasks.md")
    else:
        rows = re.findall(r"^\| (\d{3}) \| .*? \| ([^|]+?) \|", ledger.read_text(encoding="utf-8"), re.M)
        if len(rows) != 100:
            errs.append("账本数据行数不是 100：%d" % len(rows))
        for key, st in rows:
            if st.strip() not in STATUS_OK:
                errs.append("账本 %s 状态非法：%r" % (key, st.strip()))

    # 账本保护：existing_statuses 必须能读回已有状态
    with tempfile.TemporaryDirectory() as td:
        fake = Path(td) / "research_tasks.md"
        fake.write_text("| # | 步骤 | 状态 | 输出物 | 现成工具 |\n|---|---|---|---|---|\n"
                        "| 001 | topic_scoping | 已完成 | x | y |\n"
                        "| 002 | preliminary_search | 待验证 | x | y |\n",
                        encoding="utf-8")
        got = build_steps.existing_statuses(fake)
        if got.get("001") != "已完成" or got.get("002") != "待验证":
            errs.append("existing_statuses 未能保留状态：%r" % got)

    if errs:
        print("FAIL %d 项" % len(errs))
        for e in errs[:25]:
            print("  - " + e)
        return 1
    print("PASS 100/100 步 SKILL.md + 路由层 + 账本 全部合规")

    inst = Path(r"C:\Users\小冰\DoubaoWork\skills\research-workflow-100\SKILL.md")
    if inst.is_file():
        same = hashlib.sha256(router.read_bytes()).hexdigest() == \
            hashlib.sha256(inst.read_bytes()).hexdigest()
        print("安装副本同步：" + ("一致" if same else "不一致（需重新 Copy-Item 同步）"))
    else:
        print("安装副本：未安装（可选）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
