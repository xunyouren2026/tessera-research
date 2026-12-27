# -*- coding: utf-8 -*-
"""统一生成入口（README 里写的就是这个路径）。

实际实现保留在 scripts/legacy/build_steps.py（由 scripts/organize.py 迁入的最初版本），
本文件只做转发，避免两套模板分叉。

用法：python scripts/build_steps.py
"""
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEGACY = ROOT / "scripts" / "legacy" / "build_steps.py"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.argv = [str(LEGACY)] + sys.argv[1:]
runpy.run_path(str(LEGACY), run_name="__main__")
