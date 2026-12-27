# -*- coding: utf-8 -*-
"""测试隔离工具：让「测试代码」永远不覆盖「技能自己的 outputs/」。

背景：`research_agent.core.RunContext(mode="selftest")` 与 real 模式共用同一个
`NNN_slug/outputs/` 目录（这是技能框架的既有约定，check_step 的判定依赖这一行为）。
因此任何在测试里执行 `execute()` 的脚本都会把该步的 real 产物覆盖成 selftest 产物，
并重写 `IMPLEMENTATION.md`。

本模块提供两个上下文管理器，测试脚本在执行步骤前套上一层即可：

    isolated_step_outputs(n)      # 单步：快照 outputs/ + IMPLEMENTATION.md → 清空 → 执行 → 还原
    protect_real_outputs()        # 全局：把所有 result_mode=="real" 的步整体快照 → 还原

测试脚本只允许通过这里接触步骤产物；禁止直接 Remove/覆盖技能产物。
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import stat
import tempfile
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[1]
STEP_DIRS = sorted(p for p in ROOT.iterdir()
                   if p.is_dir() and p.name[:3].isdigit())


def step_dir(num: int) -> Path:
    prefix = "%03d_" % int(num)
    for p in STEP_DIRS:
        if p.name.startswith(prefix):
            return p
    raise FileNotFoundError("step dir not found for %03d" % num)


def _on_rm_error(func, path, exc):  # Windows 只读文件/目录需要先去掉只读位
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass
    func(path)


def _force_unlink(path: Path) -> None:
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass
    path.unlink()


def _clear_dir(path: Path) -> None:
    """清空目录内容（能处理只读文件，例如 039 的 dryrun_* 产物）。"""
    if not path.exists():
        return
    for child in list(path.iterdir()):
        if child.is_dir():
            shutil.rmtree(child, onerror=_on_rm_error)
        else:
            _force_unlink(child)


def real_steps() -> list[int]:
    out: list[int] = []
    for p in STEP_DIRS:
        res = p / "outputs" / "_result.json"
        if not res.is_file():
            continue
        try:
            mode = json.loads(res.read_text(encoding="utf-8")).get("mode")
        except Exception:  # noqa: BLE001
            continue
        if mode == "real":
            out.append(int(p.name[:3]))
    return out


@contextlib.contextmanager
def _protected(nums: list[int], *, clean: bool) -> Iterator[None]:
    tmp = Path(tempfile.mkdtemp(prefix="rp_test_iso_"))
    saved: dict[int, Path] = {}
    try:
        for n in nums:
            sd = step_dir(n)
            src = tmp / ("%03d" % n)
            src.mkdir(parents=True, exist_ok=True)
            out = sd / "outputs"
            if out.exists():
                shutil.copytree(out, src / "outputs")
            impl = sd / "IMPLEMENTATION.md"
            if impl.is_file():
                shutil.copy2(impl, src / "IMPLEMENTATION.md")
            saved[n] = sd
            if clean:
                _clear_dir(out)
        yield
    finally:
        failed: list[str] = []
        for n, sd in saved.items():
            src = tmp / ("%03d" % n)
            out = sd / "outputs"
            try:
                if (src / "outputs").exists():
                    _clear_dir(out)
                    out.mkdir(parents=True, exist_ok=True)
                    for child in (src / "outputs").iterdir():
                        dst = out / child.name
                        if child.is_dir():
                            shutil.copytree(child, dst, dirs_exist_ok=True)
                        else:
                            shutil.copy2(child, dst)
                if (src / "IMPLEMENTATION.md").is_file():
                    shutil.copy2(src / "IMPLEMENTATION.md", sd / "IMPLEMENTATION.md")
            except Exception as exc:  # noqa: BLE001  一个步失败不能拖垮其余步的还原
                failed.append("%03d: %r" % (n, exc))
        shutil.rmtree(tmp, onerror=_on_rm_error)
        if failed:
            raise RuntimeError("测试隔离还原失败（这些步的 outputs 可能仍是 selftest）: "
                               + "; ".join(failed))


def isolated_step_outputs(num: int, *, clean: bool = True):
    """单步隔离：执行前快照、清空；执行后原样还原（含 IMPLEMENTATION.md）。"""
    return _protected([int(num)], clean=clean)


def protect_real_outputs(*, clean: bool = False):
    """把当前全部 real 步的 outputs/ 快照下来，退出时原样还原。

    clean=False：不预先清空（用于 tamper/mutation 这类需要真实初态的探测）。
    """
    return _protected(real_steps(), clean=clean)