# -*- coding: utf-8 -*-
"""research_agent: 100 步科研流程的自包含 Python 实现。

* 规格来源：项目根 steps_data.py（真实 100 条记录）
* 数值算法：stats.py（纯标准库实现，不依赖 scipy/statsmodels）
* 文本算法：textops.py（判重、TF-IDF、聚类、倒排索引、BM25）
* 步骤实现：steps/s001_*.py ... s100_*.py，每步导出 STEP_CLASS

设计立场：缺真实输入就阻塞，不生成看起来像真的假结果；
程序只能把进度推到「待验证」，「已完成」必须由人工确认。
"""
from __future__ import annotations

__version__ = "1.0.0"

from .core import (AcceptanceError, ArtifactStore, Check, EvidenceError,
                   RunContext, Step, StepResult, context_for)
from .spec import PROJECT_ROOT, StepSpec, load_specs, spec_of, specs_in_range

__all__ = [
    "__version__", "PROJECT_ROOT", "StepSpec", "load_specs", "spec_of",
    "specs_in_range", "Step", "StepResult", "Check", "RunContext",
    "ArtifactStore", "EvidenceError", "AcceptanceError", "context_for",
]
