# -*- coding: utf-8 -*-
"""步骤 047/100 · unit_tests（编写单元测试：正常 / 边界 / 异常）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 编写单元测试：正常/边界/异常
    输入  : 044/045/046 与 047_input.json（被测函数规格、三类用例定义、预期异常）
    输出  : 测试套件 + 通过报告
    产物  : outputs/047_tests/（目录型产物）
    验收  : 三类用例齐全；异常用例必须断言报错（防假绿）；通过率 100%

本模块做的是一件真实、有限、可验证的软件工作：用**标准库 unittest**
编写三类真实测试用例（normal / boundary / exceptional），在**当前进程内**
通过 ``unittest.TestLoader`` 发现用例、``unittest.TextTestRunner`` 真实执行
并收集 ``TestResult``，再把逐用例结果、汇总、失败明细、假绿检测、SHA-256
指纹渲染成多种格式的目录型产物。环境无 pytest，全部只用标准库。

它明确不做、也绝不伪装做的事：
    * 不伪造测试结果字符串：通过率、逐用例状态全部来自真实执行得到的
      ``TestResult.testsRun`` / ``failures`` / ``errors`` / ``skipped``，
      并由 ``TextTestRunner`` 写入的 stream 文本作为独立旁证。
    * 不放过"假绿"：程序化用 ast 扫描测试源码，异常类别用例若不含
      ``assertRaises`` / ``with self.assertRaises`` 断言，即判为未断言异常，
      验收直接不通过，并列出具体用例 id。
    * 不把"写了测试文件"冒充"测试跑过"：除当前进程内执行外，另用
      subprocess 真实运行目录内的一键入口 ``run_tests.py``，核对返回码
      与 unittest 的 OK 输出。
    * 不代写科研结论、不生成任何研究数据；被测函数是本步骤自带的确定性
      纯函数工具集，测试目标是校验代码行为，与科研结论无关。
    * 不把合成材料写进代码分支当结果：自检材料只放
      ``selftest_inputs/047_input.json``，且带 synthetic 标记；缺输入即由
      框架抛 EvidenceError 阻塞，绝不兜底造假数据。
    * 目录型产物内产出的是**业务产物**（被测函数模块、unittest 套件、
      一键运行入口），不是批量生成步骤代码的脚本。

核心算法链条：
    1. ``analyze_test_source`` 用 ast 把测试源码解析成逐用例规格
       （类别由方法名前缀真实判定、目标函数由调用点真实提取、异常名由
       assertRaises 参数真实提取、期望值由断言参数真实反解析）。
    2. ``detect_unasserted_exceptions`` 对每个 exceptional 用例核对其
       raises 断言，产出假绿检测报告。
    3. ``execute_suite_in_process`` 在当前进程动态构建 under_test 与
       test_suite 模块，用 TestLoader + TextTestRunner 真实执行。
    4. ``build_outcomes`` / ``build_summary`` 由真实 TestResult 推导逐用例
       实际与状态、三类计数、通过率、失败明细。
    5. 多格式渲染 CSV / JSONL / JSON / MD / TXT，并计算测试源码与结果的
       SHA-256 指纹；目录内 ≥2 个真实文件 + ``_index.json``（含 SHA-256）。

复现命令：
    python 047_unit_tests/s047_unit_tests.py --self-test
    python 047_unit_tests/s047_unit_tests.py --selftest
    python -m research_agent run 047 --selftest
    python 047_unit_tests/outputs/047_tests/run_tests.py
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import math
import re
import subprocess
import sys
import time
import types
import unittest
from collections import Counter
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（047_unit_tests/），不是 Python 包。
# 加入项目根，使 `python 047_unit_tests/s047_*.py --self-test` 独立运行时
# 仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、编译期正则、方法学默认参数
#    方法学参数可被 ctx.config_value("unittest_<key>", default) 覆盖。
# ---------------------------------------------------------------------------

STEP_NUM = 47
SLUG = "unit_tests"

# 主产物（目录型）：写到 self.store 内的 047_tests/ 子目录。
ARTIFACT_DIR = "047_tests"

# 目录型产物内的文件（业务产物：被测函数、unittest 套件、一键入口、报告等）。
UNDER_TEST_NAME = "under_test.py"
TEST_SUITE_NAME = "test_suite.py"
RUNNER_NAME = "run_tests.py"
README_NAME = "README.md"
CONSOLE_NAME = "console_output.txt"
REGISTRY_CSV = "test_registry.csv"
REGISTRY_JSON = "test_registry.json"
REGISTRY_JSONL = "test_registry.jsonl"
RESULTS_JSON = "test_results.json"
REPORT_MD = "test_report.md"
FINGERPRINTS_JSON = "fingerprints.json"
INDEX_NAME = "_index.json"

# 步骤级辅助产物（写在 outputs/ 顶层，不在目录型主产物内）。
ARTIFACT_REPORT = "047_report.md"
ARTIFACT_SELFTEST = "047_self_test.json"
ARTIFACT_VERIFICATION = "047_verification.json"

INPUT_NAME = "047_input"
UPSTREAM_NUMS = (44, 45, 46)

# 三类用例（验收要求齐全，每类 >= 1）。
CATEGORIES = ("normal", "boundary", "exceptional")
CATEGORY_PREFIXES = (
    ("test_normal_", "normal"),
    ("test_boundary_", "boundary"),
    ("test_exceptional_", "exceptional"),
)
RAISES_METHODS = frozenset({"assertRaises", "assertRaisesRegex"})
ASSERT_VALUE_METHODS = frozenset(
    {"assertEqual", "assertAlmostEqual", "assertNotEqual"})
ASSERT_BOOL_METHODS = frozenset({"assertTrue", "assertFalse"})
TARGET_ALIAS = "ut"

# 登记表字段（测试用例登记表：ID/类别/目标函数/预期/实际/状态）。
REGISTRY_FIELDS = (
    "case_id", "category", "target_function", "expected", "actual",
    "status", "raises_exception", "has_raises_assertion", "line_no",
    "detail", "test_id",
)

# 已知参考值（self_test 用；仅测试期望值，不是科研结论）。
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
ABC_SHA256 = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
LEVENSHTEIN_KITTEN = 3
NORMAL_CDF_196 = 0.9750021
CHI2_SF_384146 = 0.05

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 内嵌测试套件真实用例总数（14 normal + 17 boundary + 14 exceptional）。
EXPECTED_CASE_COUNT = 45
DEFAULT_MIN_CASES_PER_CATEGORY = 1

# 目录型产物内源文件名集合（用于 _index.json 与指纹登记）。
SOURCE_FILE_NAMES = (UNDER_TEST_NAME, TEST_SUITE_NAME, RUNNER_NAME)

# 动态模块与 sys.modules 占位用的哨兵。
_MISSING = object()

HEX_RE = re.compile(r"^[0-9a-f]{64}$")
CASE_ID_RE = re.compile(r"^test_[a-z0-9_]+$")
NONWORD_RE = re.compile(r"[^a-z0-9]+")


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class UnitTestInputError(ValueError):
    """047_input.json 不符合单元测试步骤的输入契约。"""


class TestSourceError(ValueError):
    """测试源码无法解析或结构不符合三类用例约定。"""


class TestExecutionError(RuntimeError):
    """测试用例在当前进程内真实执行失败（加载/运行阶段）。"""


class UnassertedExceptionError(RuntimeError):
    """异常类别用例缺少 raises 断言（假绿），验收必须判不通过。"""


class FingerprintError(RuntimeError):
    """测试源码/结果的 SHA-256 指纹登记或复核不一致。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 被测函数模块源码（写入 047_tests/under_test.py 的真实业务产物）
#    这是一组确定性纯函数，是单元测试的被测对象；只依赖标准库。
# ---------------------------------------------------------------------------

UNDER_TEST_SOURCE = r'''# -*- coding: utf-8 -*-
"""步骤 047 被测函数模块：一组确定性纯函数，供 unittest 测试套件检验。

本文件是目录型产物 047_tests/ 内的业务组件，可独立 import。
全部函数仅依赖 Python 标准库，行为确定，不含时间戳或随机性。
"""
from __future__ import annotations

import math
import re


def clamp(value, lo, hi):
    """把 value 限制在 [lo, hi]；上下界颠倒时抛 ValueError。"""
    if lo > hi:
        raise ValueError("lower bound exceeds upper bound")
    if value < lo:
        return lo
    if value > hi:
        return hi
    return value


def safe_divide(numerator, denominator):
    """返回两数之商；分母为零时抛 ZeroDivisionError。"""
    if denominator == 0:
        raise ZeroDivisionError("denominator is zero")
    return numerator / denominator


def parse_positive_int(text):
    """解析正整数字符串；非整数、零或负数抛 ValueError。"""
    value = int(str(text).strip())
    if value <= 0:
        raise ValueError("value must be positive")
    return value


def mean(values):
    """算术平均；空序列抛 ValueError。"""
    items = list(values)
    if not items:
        raise ValueError("empty sequence")
    return sum(items) / len(items)


def percentile(values, q):
    """线性插值分位数（type-7）；q 越界或空序列抛 ValueError。"""
    items = sorted(float(v) for v in values)
    if not items:
        raise ValueError("empty sequence")
    fraction = float(q)
    if fraction < 0.0 or fraction > 1.0:
        raise ValueError("q out of range")
    position = (len(items) - 1) * fraction
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return items[lower]
    return items[lower] + (position - lower) * (items[upper] - items[lower])


def grade_from_score(score):
    """分数映射为等级字母；超出 [0,100] 抛 ValueError。"""
    value = float(score)
    if value < 0.0 or value > 100.0:
        raise ValueError("score out of range")
    if value >= 90.0:
        return "A"
    if value >= 80.0:
        return "B"
    if value >= 70.0:
        return "C"
    if value >= 60.0:
        return "D"
    return "F"


def fibonacci(n):
    """第 n 项斐波那契数；负数抛 ValueError，非整数抛 TypeError。"""
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError("n must be an int")
    if n < 0:
        raise ValueError("n must be non-negative")
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def levenshtein(a, b):
    """两个字符串的编辑距离（标准动态规划）。"""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            replace_cost = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def normalize_token(text):
    """小写化并把非字母数字字符折叠为单空格。"""
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def chunk_list(items, size):
    """按 size 分块；size 非正抛 ValueError，非整数抛 TypeError。"""
    if isinstance(size, bool) or not isinstance(size, int):
        raise TypeError("size must be an int")
    if size <= 0:
        raise ValueError("size must be positive")
    data = list(items)
    return [data[i:i + size] for i in range(0, len(data), size)]


def linear_search(items, target):
    """返回首个匹配下标；未找到返回 -1。"""
    for index, value in enumerate(items):
        if value == target:
            return index
    return -1


def is_palindrome(text):
    """回文判定（空串视为回文）。"""
    value = str(text)
    return value == value[::-1]


def dict_lookup(mapping, key):
    """按键取值；键不存在时由字典抛 KeyError。"""
    return mapping[key]


def item_at(items, index):
    """按下标取值；越界时由序列抛 IndexError。"""
    return items[index]
'''

# ---------------------------------------------------------------------------
# 3. unittest 测试套件源码（写入 047_tests/test_suite.py 的真实业务产物）
#    三类用例：normal / boundary / exceptional；异常类别每个用例都必须
#    使用 with self.assertRaises(...) 断言报错。
# ---------------------------------------------------------------------------

TEST_SUITE_SOURCE = r'''# -*- coding: utf-8 -*-
"""步骤 047 unittest 测试套件：正常 / 边界 / 异常三类真实用例。

异常类别的每个用例都使用 with self.assertRaises(...) 断言报错，
避免"未断言异常却显示通过"的假绿情形。
可独立运行：python test_suite.py 或 python run_tests.py
"""
from __future__ import annotations

import unittest

import under_test as ut


class TestNormal(unittest.TestCase):
    """典型合法输入：断言返回值与预期一致。"""

    def test_normal_clamp_within_range(self):
        self.assertEqual(ut.clamp(5, 0, 10), 5)

    def test_normal_safe_divide(self):
        self.assertAlmostEqual(ut.safe_divide(10, 4), 2.5)

    def test_normal_parse_positive_int(self):
        self.assertEqual(ut.parse_positive_int("42"), 42)

    def test_normal_mean(self):
        self.assertAlmostEqual(ut.mean([2, 4, 6, 8]), 5.0)

    def test_normal_grade_from_score(self):
        self.assertEqual(ut.grade_from_score(85), "B")

    def test_normal_percentile_median(self):
        self.assertAlmostEqual(ut.percentile([1, 2, 3, 4, 5], 0.5), 3.0)

    def test_normal_fibonacci(self):
        self.assertEqual(ut.fibonacci(10), 55)

    def test_normal_levenshtein(self):
        self.assertEqual(ut.levenshtein("kitten", "sitting"), 3)

    def test_normal_normalize_token(self):
        self.assertEqual(ut.normalize_token("  Ab-C "), "ab c")

    def test_normal_chunk_list(self):
        self.assertEqual(ut.chunk_list([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]])

    def test_normal_linear_search(self):
        self.assertEqual(ut.linear_search([3, 7, 11], 7), 1)

    def test_normal_is_palindrome(self):
        self.assertTrue(ut.is_palindrome("level"))

    def test_normal_dict_lookup(self):
        self.assertEqual(ut.dict_lookup({"a": 1}, "a"), 1)

    def test_normal_item_at(self):
        self.assertEqual(ut.item_at([4, 5, 6], 1), 5)


class TestBoundary(unittest.TestCase):
    """边界或极限输入：断言边界行为。"""

    def test_boundary_clamp_lower(self):
        self.assertEqual(ut.clamp(-5, 0, 10), 0)

    def test_boundary_clamp_upper(self):
        self.assertEqual(ut.clamp(99, 0, 10), 10)

    def test_boundary_clamp_equal_bounds(self):
        self.assertEqual(ut.clamp(5, 5, 5), 5)

    def test_boundary_mean_single(self):
        self.assertAlmostEqual(ut.mean([7]), 7.0)

    def test_boundary_percentile_q0(self):
        self.assertAlmostEqual(ut.percentile([1, 2, 3], 0.0), 1.0)

    def test_boundary_percentile_q1(self):
        self.assertAlmostEqual(ut.percentile([1, 2, 3], 1.0), 3.0)

    def test_boundary_fibonacci_zero(self):
        self.assertEqual(ut.fibonacci(0), 0)

    def test_boundary_fibonacci_one(self):
        self.assertEqual(ut.fibonacci(1), 1)

    def test_boundary_grade_zero(self):
        self.assertEqual(ut.grade_from_score(0), "F")

    def test_boundary_grade_hundred(self):
        self.assertEqual(ut.grade_from_score(100), "A")

    def test_boundary_chunk_exact(self):
        self.assertEqual(ut.chunk_list([1, 2, 3, 4], 2), [[1, 2], [3, 4]])

    def test_boundary_chunk_size_larger(self):
        self.assertEqual(ut.chunk_list([1, 2], 5), [[1, 2]])

    def test_boundary_chunk_empty(self):
        self.assertEqual(ut.chunk_list([], 2), [])

    def test_boundary_linear_search_absent(self):
        self.assertEqual(ut.linear_search([1, 2], 9), -1)

    def test_boundary_is_palindrome_empty(self):
        self.assertTrue(ut.is_palindrome(""))

    def test_boundary_normalize_empty(self):
        self.assertEqual(ut.normalize_token(""), "")

    def test_boundary_item_at_last(self):
        self.assertEqual(ut.item_at([1, 2, 3], 2), 3)


class TestExceptional(unittest.TestCase):
    """非法输入：每个用例必须断言抛出指定异常。"""

    def test_exceptional_clamp_inverted_bounds(self):
        with self.assertRaises(ValueError):
            ut.clamp(5, 10, 0)

    def test_exceptional_safe_divide_by_zero(self):
        with self.assertRaises(ZeroDivisionError):
            ut.safe_divide(1, 0)

    def test_exceptional_parse_non_numeric(self):
        with self.assertRaises(ValueError):
            ut.parse_positive_int("abc")

    def test_exceptional_parse_zero(self):
        with self.assertRaises(ValueError):
            ut.parse_positive_int("0")

    def test_exceptional_parse_negative(self):
        with self.assertRaises(ValueError):
            ut.parse_positive_int("-3")

    def test_exceptional_mean_empty(self):
        with self.assertRaises(ValueError):
            ut.mean([])

    def test_exceptional_percentile_q_out_of_range(self):
        with self.assertRaises(ValueError):
            ut.percentile([1, 2], 1.5)

    def test_exceptional_percentile_empty(self):
        with self.assertRaises(ValueError):
            ut.percentile([], 0.5)

    def test_exceptional_grade_above_100(self):
        with self.assertRaises(ValueError):
            ut.grade_from_score(101)

    def test_exceptional_fibonacci_negative(self):
        with self.assertRaises(ValueError):
            ut.fibonacci(-1)

    def test_exceptional_fibonacci_wrong_type(self):
        with self.assertRaises(TypeError):
            ut.fibonacci(2.5)

    def test_exceptional_chunk_zero_size(self):
        with self.assertRaises(ValueError):
            ut.chunk_list([1, 2], 0)

    def test_exceptional_dict_lookup_missing(self):
        with self.assertRaises(KeyError):
            ut.dict_lookup({}, "missing")

    def test_exceptional_item_at_out_of_range(self):
        with self.assertRaises(IndexError):
            ut.item_at([1, 2], 5)


if __name__ == "__main__":
    unittest.main()
'''

# ---------------------------------------------------------------------------
# 4. 一键运行入口源码（写入 047_tests/run_tests.py 的真实业务产物）
# ---------------------------------------------------------------------------

RUNNER_SOURCE = r'''# -*- coding: utf-8 -*-
"""047_tests 一键运行入口：用 unittest 发现并执行目录内全部测试。"""
from __future__ import annotations

import os
import sys
import unittest


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=here, pattern="test_*.py")
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
'''

# ---------------------------------------------------------------------------
# 5. 假绿检测反例（仅供 self_test 验证扫描器真实有效，不写入产物）
#    一个 exceptional 方法只有 assertEqual、没有 assertRaises，必须被检出。
# ---------------------------------------------------------------------------

NEGATIVE_SOURCE = r'''# -*- coding: utf-8 -*-
"""反例：异常类别用例不含 raises 断言，用于验证假绿检测真实生效。"""
import unittest
import under_test as ut


class TestExceptional(unittest.TestCase):
    def test_exceptional_no_raise(self):
        self.assertEqual(ut.clamp(1, 0, 2), 1)
'''


# ---------------------------------------------------------------------------
# 6. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class TestCaseSpec:
    """一条由 ast 真实解析出的测试用例规格。"""

    case_id: str = ""
    category: str = ""
    target_function: str = ""
    expected: str = ""
    raises_exception: str = ""
    line_no: int = 0
    has_raises_assertion: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "category": self.category,
            "target_function": self.target_function,
            "expected": self.expected,
            "raises_exception": self.raises_exception,
            "line_no": self.line_no,
            "has_raises_assertion": self.has_raises_assertion,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TestCaseSpec":
        return cls(
            case_id=str(payload.get("case_id", "")),
            category=str(payload.get("category", "")),
            target_function=str(payload.get("target_function", "")),
            expected=str(payload.get("expected", "")),
            raises_exception=str(payload.get("raises_exception", "")),
            line_no=int(payload.get("line_no", 0)),
            has_raises_assertion=bool(payload.get("has_raises_assertion", False)),
        )

    @property
    def is_exceptional(self) -> bool:
        return self.category == "exceptional"

    @property
    def is_valid(self) -> bool:
        return (bool(self.case_id) and self.category in CATEGORIES
                and bool(self.target_function) and self.line_no > 0)


@dataclass
class TestOutcome:
    """一条由真实 TestResult 推导出的逐用例执行结果。"""

    case_id: str = ""
    category: str = ""
    status: str = ""
    actual: str = ""
    detail: str = ""
    test_id: str = ""
    target_function: str = ""
    expected: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "category": self.category,
            "status": self.status,
            "actual": self.actual,
            "detail": self.detail,
            "test_id": self.test_id,
            "target_function": self.target_function,
            "expected": self.expected,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TestOutcome":
        return cls(
            case_id=str(payload.get("case_id", "")),
            category=str(payload.get("category", "")),
            status=str(payload.get("status", "")),
            actual=str(payload.get("actual", "")),
            detail=str(payload.get("detail", "")),
            test_id=str(payload.get("test_id", "")),
            target_function=str(payload.get("target_function", "")),
            expected=str(payload.get("expected", "")),
        )

    @property
    def passed(self) -> bool:
        return self.status == "passed"


@dataclass
class SuiteSummary:
    """整轮 unittest 执行的汇总（全部来自真实 TestResult）。"""

    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    pass_rate: float = 0.0
    counts: dict[str, int] = field(default_factory=dict)
    all_green: bool = False
    ran_tests: int = 0
    duration_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "passed": self.passed,
            "failed": self.failed,
            "errors": self.errors,
            "skipped": self.skipped,
            "pass_rate": self.pass_rate,
            "counts": dict(self.counts),
            "all_green": self.all_green,
            "ran_tests": self.ran_tests,
            "duration_seconds": self.duration_seconds,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SuiteSummary":
        return cls(
            total=int(payload.get("total", 0)),
            passed=int(payload.get("passed", 0)),
            failed=int(payload.get("failed", 0)),
            errors=int(payload.get("errors", 0)),
            skipped=int(payload.get("skipped", 0)),
            pass_rate=float(payload.get("pass_rate", 0.0)),
            counts={str(k): int(v) for k, v in
                    dict(payload.get("counts", {})).items()},
            all_green=bool(payload.get("all_green", False)),
            ran_tests=int(payload.get("ran_tests", 0)),
            duration_seconds=float(payload.get("duration_seconds", 0.0)),
        )

    @property
    def pass_rate_is_100(self) -> bool:
        return self.all_green and abs(self.pass_rate - 1.0) <= 1e-12


@dataclass
class AssertionAudit:
    """假绿检测报告：异常类别用例是否都带 raises 断言。"""

    total_exceptional: int = 0
    with_raises: int = 0
    unasserted_case_ids: tuple[str, ...] = ()
    passed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_exceptional": self.total_exceptional,
            "with_raises": self.with_raises,
            "unasserted_case_ids": list(self.unasserted_case_ids),
            "passed": self.passed,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AssertionAudit":
        return cls(
            total_exceptional=int(payload.get("total_exceptional", 0)),
            with_raises=int(payload.get("with_raises", 0)),
            unasserted_case_ids=tuple(
                str(x) for x in payload.get("unasserted_case_ids", [])),
            passed=bool(payload.get("passed", False)),
        )

    @property
    def clean(self) -> bool:
        return self.passed and not self.unasserted_case_ids \
            and self.total_exceptional > 0


@dataclass
class FingerprintRecord:
    """一个测试源码/结果产物的 SHA-256 指纹记录。"""

    name: str = ""
    kind: str = ""
    sha256: str = ""
    size_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FingerprintRecord":
        return cls(
            name=str(payload.get("name", "")),
            kind=str(payload.get("kind", "")),
            sha256=str(payload.get("sha256", "")),
            size_bytes=int(payload.get("size_bytes", 0)),
        )

    @property
    def valid(self) -> bool:
        return (bool(self.name) and bool(HEX_RE.match(self.sha256))
                and self.size_bytes >= 0)


@dataclass
class TestSuiteInput:
    """047_input.json 装载后的强类型输入（合成自检材料）。"""

    categories: tuple[str, ...] = ()
    category_definitions: dict[str, str] = field(default_factory=dict)
    expected_exceptions: tuple[str, ...] = ()
    function_specs: tuple[dict[str, Any], ...] = ()
    case_definitions: tuple[dict[str, Any], ...] = ()
    notice: str = ""
    description: str = ""
    data_origin: str = ""
    min_per_category: int = 1
    require_raises: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "categories": list(self.categories),
            "category_definitions": dict(self.category_definitions),
            "expected_exceptions": list(self.expected_exceptions),
            "function_specs": [dict(x) for x in self.function_specs],
            "case_definitions": [dict(x) for x in self.case_definitions],
            "notice": self.notice,
            "description": self.description,
            "data_origin": self.data_origin,
            "min_per_category": self.min_per_category,
            "require_raises": self.require_raises,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TestSuiteInput":
        return cls(
            categories=tuple(str(x) for x in payload.get("categories", [])),
            category_definitions={
                str(k): str(v) for k, v in
                dict(payload.get("category_definitions", {})).items()},
            expected_exceptions=tuple(
                str(x) for x in payload.get("expected_exceptions", [])),
            function_specs=tuple(
                dict(x) for x in payload.get("function_specs", [])),
            case_definitions=tuple(
                dict(x) for x in payload.get("case_definitions", [])),
            notice=str(payload.get("notice", "")),
            description=str(payload.get("description", "")),
            data_origin=str(payload.get("data_origin", "")),
            min_per_category=int(payload.get("min_per_category", 1)),
            require_raises=bool(payload.get("require_raises", True)),
        )

    @property
    def declared_case_ids(self) -> tuple[str, ...]:
        return tuple(str(x.get("case_id", "")) for x in self.case_definitions)

    @property
    def declared_function_names(self) -> frozenset[str]:
        return frozenset(str(x.get("name", "")) for x in self.function_specs)

    @property
    def declared_exception_set(self) -> frozenset[str]:
        return frozenset(self.expected_exceptions)

    @property
    def declared_categories(self) -> frozenset[str]:
        return frozenset(
            str(x.get("category", "")) for x in self.case_definitions)


@dataclass
class IndexRecord:
    """目录型产物 _index.json 中一条文件记录（含 SHA-256）。"""

    file: str = ""
    sha256: str = ""
    size_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IndexRecord":
        return cls(
            file=str(payload.get("file", "")),
            sha256=str(payload.get("sha256", "")),
            size_bytes=int(payload.get("size_bytes", 0)),
        )

    @property
    def sha256_valid(self) -> bool:
        return bool(HEX_RE.match(self.sha256)) and self.size_bytes >= 0

# ---------------------------------------------------------------------------
# 7. 通用工具与数值内核（本文件内联实现，供自测用已知参考值验证）
# ---------------------------------------------------------------------------


def normalize_identifier(text: str) -> str:
    """把任意文本折叠成小写下划线标识符。"""
    lowered = str(text).strip().lower()
    return NONWORD_RE.sub("_", lowered).strip("_")


def sha256_hex(text: str) -> str:
    """对 UTF-8 文本求 SHA-256。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_of_bytes(data: bytes) -> str:
    """对字节求 SHA-256。"""
    return hashlib.sha256(data).hexdigest()


def classify_test_method(name: str) -> str:
    """由真实方法名前缀判定用例类别，不依赖硬编码映射表。"""
    for prefix, category in CATEGORY_PREFIXES:
        if name.startswith(prefix):
            return category
    return "unknown"


def is_case_id_valid(case_id: str) -> bool:
    """用例 id 必须符合 test_<小写字母数字下划线> 形式。"""
    return bool(CASE_ID_RE.match(str(case_id)))


def erf(x: float) -> float:
    """误差函数（Abramowitz-Stegun 7.1.26，最大绝对误差约 1.5e-7）。"""
    ax = abs(float(x))
    t = 1.0 / (1.0 + 0.3275911 * ax)
    poly = (((((1.061405429 * t - 1.453152027) * t) + 1.421413741)
             * t - 0.284496736) * t + 0.254829592) * t
    value = 1.0 - poly * math.exp(-ax * ax)
    return value if x >= 0 else -value


def normal_cdf(x: float) -> float:
    """标准正态 CDF（由 erf 数值内核计算）。"""
    return 0.5 * (1.0 + erf(float(x) / math.sqrt(2.0)))


def inverse_normal_cdf(p: float) -> float:
    """标准正态 PPF（Acklam 有理近似，用于 Wilson 区间的 z 值）。"""
    probability = float(p)
    if not 0.0 < probability < 1.0:
        raise ValueError("probability out of range")
    a = (-3.969683028665376e+01, 2.209460984245205e+02,
         -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02,
         -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01,
         -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01,
         2.445134137142996e+00, 3.754408661907416e+00)
    plow = 0.02425
    phigh = 1.0 - plow
    if probability < plow:
        q = math.sqrt(-2.0 * math.log(probability))
        return float((((((c[0] * q + c[1]) * q + c[2]) * q + c[3])
                       * q + c[4]) * q + c[5])
                     / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0))
    if probability <= phigh:
        q = probability - 0.5
        r = q * q
        return float((((((a[0] * r + a[1]) * r + a[2]) * r + a[3])
                       * r + a[4]) * r + a[5]) * q
                     / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3])
                         * r + b[4]) * r + 1.0))
    q = math.sqrt(-2.0 * math.log(1.0 - probability))
    return float(-(((((c[0] * q + c[1]) * q + c[2]) * q + c[3])
                    * q + c[4]) * q + c[5])
                 / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0))


def chi2_sf_1df(x: float) -> float:
    """1 自由度卡方生存函数：sf(x)=2*(1-Phi(sqrt(x)))。"""
    if x < 0.0:
        raise ValueError("x must be non-negative")
    return 2.0 * (1.0 - normal_cdf(math.sqrt(float(x))))


def wilson_lower_bound(successes: int, total: int, z: float) -> float:
    """二项比例的 Wilson 置信下界（用于通过率区间的真实复算）。"""
    if total <= 0:
        raise ValueError("total must be positive")
    proportion = successes / total
    denominator = 1.0 + z * z / total
    center = (proportion + z * z / (2.0 * total)) / denominator
    margin = (z / denominator) * math.sqrt(
        proportion * (1.0 - proportion) / total
        + z * z / (4.0 * total * total))
    return max(0.0, center - margin)


def levenshtein(a: str, b: str) -> int:
    """编辑距离（标准动态规划；用于用例 id 近似去重校验）。"""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            replace_cost = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def percentile_linear(values: Sequence[float], q: float) -> float:
    """线性插值分位数（type-7），用于用例源码行数的规模分布复算。"""
    items = sorted(float(v) for v in values)
    if not items:
        raise ValueError("empty sequence")
    fraction = float(q)
    if fraction < 0.0 or fraction > 1.0:
        raise ValueError("q out of range")
    position = (len(items) - 1) * fraction
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return items[lower]
    return items[lower] + (position - lower) * (items[upper] - items[lower])


# ---------------------------------------------------------------------------
# 8. 测试源码程序化分析：类别 / 目标函数 / raises 断言 / 假绿检测
# ---------------------------------------------------------------------------


def _safe_unparse(node: ast.AST | None) -> str:
    """把 ast 节点反解析成源码文本，失败时给出可读占位描述。"""
    if node is None:
        return ""
    try:
        return ast.unparse(node)
    except (ValueError, TypeError, AttributeError):
        return "unprintable_expression"


def extract_raises_calls(func_node: ast.AST) -> list[str]:
    """提取方法体内 assertRaises / assertRaisesRegex 的异常参数名。"""
    found: list[str] = []
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute):
            continue
        if func.attr not in RAISES_METHODS:
            continue
        found.append(_safe_unparse(node.args[0]) if node.args else func.attr)
    return found


def extract_target_calls(func_node: ast.AST,
                         alias: str = TARGET_ALIAS) -> list[str]:
    """提取方法体内通过别名调用的目标函数名（如 ut.clamp）。"""
    targets: list[str] = []
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute):
            continue
        value = func.value
        if isinstance(value, ast.Name) and value.id == alias:
            targets.append(func.attr)
    return sorted(set(targets))


def extract_expected_literal(func_node: ast.AST) -> str:
    """由断言参数反解析出该用例的预期文本。"""
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute):
            continue
        attr = func.attr
        if attr in RAISES_METHODS and node.args:
            return "raises " + _safe_unparse(node.args[0])
        if attr in ASSERT_VALUE_METHODS and len(node.args) >= 2:
            return _safe_unparse(node.args[1])
        if attr in ASSERT_BOOL_METHODS:
            return "True" if attr == "assertTrue" else "False"
    return ""


def analyze_test_source(source: str) -> list[TestCaseSpec]:
    """用 ast 把测试源码解析成逐用例规格（真实扫描，不读外部清单）。"""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise TestSourceError(f"测试源码语法错误: {exc}") from exc
    specs: list[TestCaseSpec] = []
    for cls in tree.body:
        if not isinstance(cls, ast.ClassDef):
            continue
        for item in cls.body:
            if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not item.name.startswith("test"):
                continue
            raises_calls = extract_raises_calls(item)
            targets = extract_target_calls(item, TARGET_ALIAS)
            specs.append(TestCaseSpec(
                case_id=item.name,
                category=classify_test_method(item.name),
                target_function=",".join(targets),
                expected=extract_expected_literal(item),
                raises_exception=raises_calls[0] if raises_calls else "",
                line_no=int(item.lineno),
                has_raises_assertion=bool(raises_calls),
            ))
    if not specs:
        raise TestSourceError("测试源码未解析出任何 test 方法")
    return specs


def detect_unasserted_exceptions(
        specs: Sequence[TestCaseSpec]) -> AssertionAudit:
    """假绿检测：异常类别用例若无 raises 断言即登记为不合格用例。"""
    exceptional = [s for s in specs if s.is_exceptional]
    unasserted = sorted(
        s.case_id for s in exceptional
        if not s.has_raises_assertion or not s.raises_exception)
    return AssertionAudit(
        total_exceptional=len(exceptional),
        with_raises=len(exceptional) - len(unasserted),
        unasserted_case_ids=tuple(unasserted),
        passed=bool(exceptional) and not unasserted,
    )


def count_by_category(specs: Sequence[TestCaseSpec]) -> dict[str, int]:
    """三类用例计数（固定三类键，缺失记 0）。"""
    counter = Counter(s.category for s in specs)
    return {cat: int(counter.get(cat, 0)) for cat in CATEGORIES}


# ---------------------------------------------------------------------------
# 9. 当前进程内真实执行：TestLoader + TextTestRunner + TestResult
# ---------------------------------------------------------------------------


def build_dynamic_module(name: str, source: str,
                         filename: str) -> types.ModuleType:
    """把内嵌源码编译成真实模块对象（供 TestLoader 发现用例）。"""
    module = types.ModuleType(name)
    module.__file__ = filename
    try:
        code = compile(source, filename, "exec")
    except SyntaxError as exc:
        raise TestSourceError(f"源码编译失败 {filename}: {exc}") from exc
    exec(code, module.__dict__)
    return module


def iter_test_cases(suite: unittest.TestSuite) -> Iterable[Any]:
    """递归展开 TestSuite 中的 TestCase 实例（运行前调用）。"""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_test_cases(item)
        else:
            yield item


def format_exception_line(err: Any) -> str:
    """把 TestResult 的 (type, value, tb) 三元组格式化成单行明细。"""
    try:
        exc_type, exc_value, _tb = err
        label = getattr(exc_type, "__name__", str(exc_type))
        text = f"{label}: {exc_value}"
    except (TypeError, ValueError, AttributeError):
        text = "unreadable failure detail"
    return " ".join(text.split())[:240]


def execute_suite_in_process() -> dict[str, Any]:
    """在当前进程用 TestLoader + TextTestRunner 真实执行并收集 TestResult。"""
    under_module = build_dynamic_module(
        "under_test", UNDER_TEST_SOURCE, UNDER_TEST_NAME)
    previous = sys.modules.get("under_test", _MISSING)
    sys.modules["under_test"] = under_module
    try:
        suite_module = build_dynamic_module(
            "s047_dynamic_suite", TEST_SUITE_SOURCE, TEST_SUITE_NAME)
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromModule(suite_module)
        all_ids = [t.id() for t in iter_test_cases(suite)]
        stream = StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=2)
        started = time.perf_counter()
        result = runner.run(suite)
        duration = time.perf_counter() - started
        console_text = stream.getvalue()
        if not getattr(result, "testsRun", 0):
            raise TestExecutionError("TestLoader 未发现任何可执行用例")
        payload = {
            "suite": suite,
            "all_ids": all_ids,
            "result": result,
            "console_text": console_text,
            "duration_seconds": duration,
            "loader": loader,
            "suite_module": suite_module,
        }
        return payload
    finally:
        if previous is _MISSING:
            sys.modules.pop("under_test", None)
        else:
            sys.modules["under_test"] = previous


# ---------------------------------------------------------------------------
# 10. 逐用例结果、汇总、登记表（全部由真实 TestResult 推导）
# ---------------------------------------------------------------------------


def build_outcomes(specs: Sequence[TestCaseSpec],
                   bundle: Mapping[str, Any]) -> list[TestOutcome]:
    """把 TestResult 的 failures/errors/skipped 映射成逐用例实际与状态。"""
    result = bundle["result"]
    failed = {t.id(): format_exception_line(err) for t, err in result.failures}
    errored = {t.id(): format_exception_line(err) for t, err in result.errors}
    skipped = {t.id(): str(reason) for t, reason in result.skipped}
    spec_by_case = {s.case_id: s for s in specs}
    outcomes: list[TestOutcome] = []
    for tid in bundle["all_ids"]:
        short = tid.rsplit(".", 1)[-1]
        spec = spec_by_case.get(short)
        if tid in failed:
            status, actual, detail = "failed", "FAIL", failed[tid]
        elif tid in errored:
            status, actual, detail = "error", "ERROR", errored[tid]
        elif tid in skipped:
            status, actual, detail = "skipped", "SKIP", skipped[tid]
        else:
            status, actual, detail = "passed", "OK", ""
        outcomes.append(TestOutcome(
            case_id=short,
            category=spec.category if spec else classify_test_method(short),
            status=status,
            actual=actual,
            detail=detail,
            test_id=tid,
            target_function=spec.target_function if spec else "",
            expected=spec.expected if spec else "",
        ))
    return outcomes


def build_summary(bundle: Mapping[str, Any],
                  outcomes: Sequence[TestOutcome],
                  duration: float) -> SuiteSummary:
    """由真实 TestResult 计算通过率、三类计数与全绿判定。"""
    result = bundle["result"]
    total = int(result.testsRun)
    n_fail = len(result.failures)
    n_err = len(result.errors)
    n_skip = len(result.skipped)
    passed = total - n_fail - n_err - n_skip
    rate = (passed / total) if total else 0.0
    counts = {cat: sum(1 for o in outcomes if o.category == cat)
              for cat in CATEGORIES}
    green = (total > 0 and n_fail == 0 and n_err == 0 and n_skip == 0
             and abs(rate - 1.0) <= 1e-12)
    return SuiteSummary(
        total=total, passed=passed, failed=n_fail, errors=n_err,
        skipped=n_skip, pass_rate=rate, counts=counts, all_green=green,
        ran_tests=total, duration_seconds=float(duration),
    )


def registry_rows(specs: Sequence[TestCaseSpec],
                  outcomes: Sequence[TestOutcome]) -> list[dict[str, Any]]:
    """测试用例登记表：ID/类别/目标函数/预期/实际/状态 + 附加证据字段。"""
    spec_by_case = {s.case_id: s for s in specs}
    rows: list[dict[str, Any]] = []
    for outcome in outcomes:
        spec = spec_by_case.get(outcome.case_id)
        rows.append({
            "case_id": outcome.case_id,
            "category": outcome.category,
            "target_function": outcome.target_function,
            "expected": outcome.expected,
            "actual": outcome.actual,
            "status": outcome.status,
            "raises_exception": spec.raises_exception if spec else "",
            "has_raises_assertion": bool(spec.has_raises_assertion)
            if spec else False,
            "line_no": int(spec.line_no) if spec else 0,
            "detail": outcome.detail,
            "test_id": outcome.test_id,
        })
    return rows


# ---------------------------------------------------------------------------
# 11. 多格式渲染（CSV / JSONL / JSON / Markdown / 纯文本）
# ---------------------------------------------------------------------------


def _csv_scalar(value: Any) -> Any:
    if isinstance(value, bool):
        return int(value)
    if value is None:
        return ""
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return value


def render_registry_csv(rows: Sequence[Mapping[str, Any]]) -> str:
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(REGISTRY_FIELDS),
                            extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _csv_scalar(row.get(k)) for k in REGISTRY_FIELDS})
    return buffer.getvalue()


def render_registry_jsonl(rows: Sequence[Mapping[str, Any]]) -> str:
    lines = [json.dumps(dict(row), ensure_ascii=False, sort_keys=True)
             for row in rows]
    return "\n".join(lines) + ("\n" if lines else "")


def render_registry_json(rows: Sequence[Mapping[str, Any]]) -> str:
    return json.dumps({"count": len(rows), "cases": list(rows)},
                      ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def render_results_json(results_payload: Mapping[str, Any]) -> str:
    return json.dumps(results_payload, ensure_ascii=False,
                      sort_keys=True, indent=2) + "\n"


def render_results_payload(rows: Sequence[Mapping[str, Any]],
                           summary: SuiteSummary,
                           audit: AssertionAudit,
                           failure_details: Sequence[Mapping[str, Any]],
                           console_ok: bool) -> dict[str, Any]:
    payload = {
        "step": STEP_NUM,
        "artifact": ARTIFACT_DIR,
        "summary": summary.to_dict(),
        "assertion_audit": audit.to_dict(),
        "three_category_counts": dict(summary.counts),
        "pass_rate_100": summary.pass_rate_is_100,
        "console_reports_ok": bool(console_ok),
        "failure_details": list(failure_details),
        "cases": list(rows),
    }
    return payload


def render_failure_details(outcomes: Sequence[TestOutcome],
                           bundle: Mapping[str, Any]) -> str:
    """失败明细：有 failure/error 逐条列出，无则列出 TestResult 计数。"""
    problems = [o for o in outcomes if o.status in ("failed", "error")]
    if not problems:
        result = bundle["result"]
        return ("本次执行无 failure / error 用例；TextTestRunner 汇总为 OK。\n\n"
                f"- testsRun = {result.testsRun}\n"
                f"- failures = {len(result.failures)}\n"
                f"- errors = {len(result.errors)}\n")
    lines = ["| 用例ID | 状态 | 明细 |", "|---|---|---|"]
    for outcome in problems:
        lines.append(f"| {outcome.case_id} | {outcome.status} | "
                     f"{outcome.detail} |")
    return "\n".join(lines) + "\n"


def render_report_md(rows: Sequence[Mapping[str, Any]],
                     summary: SuiteSummary,
                     audit: AssertionAudit,
                     fingerprints: Sequence[FingerprintRecord],
                     independent: Mapping[str, Any],
                     failure_text: str) -> str:
    """测试报告：逐用例结果 + 汇总 + 失败明细 + 假绿检测 + 指纹。"""
    lines = [
        "# 步骤 047 · 单元测试执行报告",
        "",
        "> 逐用例结果、汇总与假绿检测均由当前进程内 unittest.TestLoader + "
        "TextTestRunner 的真实 TestResult 推导，不是伪造结果字符串。",
        "",
        "## 1. 汇总",
        "",
        io.markdown_table(
            ["指标", "值"],
            [["总用例数", summary.total],
             ["通过", summary.passed],
             ["失败", summary.failed],
             ["错误", summary.errors],
             ["跳过", summary.skipped],
             ["通过率", f"{summary.pass_rate:.6f}"],
             ["全部通过", "是" if summary.all_green else "否"],
             ["执行耗时(秒)", f"{summary.duration_seconds:.6f}"],
             ["一键独立运行返回码", independent.get("returncode", "NA")]]),
        "## 2. 三类用例计数",
        "",
        io.markdown_table(
            ["类别", "数量", "是否齐全"],
            [[cat, summary.counts.get(cat, 0),
              "是" if summary.counts.get(cat, 0) >= 1 else "否"]
             for cat in CATEGORIES]),
        "## 3. 逐用例结果（登记表）",
        "",
        io.markdown_table(
            ["用例ID", "类别", "目标函数", "预期", "实际", "状态", "异常断言"],
            [[r.get("case_id", ""), r.get("category", ""),
              r.get("target_function", ""), r.get("expected", ""),
              r.get("actual", ""), r.get("status", ""),
              "是" if r.get("has_raises_assertion") else "否"]
             for r in rows]),
        "## 4. 失败明细",
        "",
        failure_text,
        "## 5. 假绿检测（异常用例无 raises 断言即不合格）",
        "",
        io.markdown_table(
            ["指标", "值"],
            [["异常类别用例总数", audit.total_exceptional],
             ["含 raises 断言数", audit.with_raises],
             ["未断言异常用例", ", ".join(audit.unasserted_case_ids) or "无"],
             ["检测结论", "通过" if audit.clean else "不通过"]]),
        "## 6. 测试源码与结果 SHA-256 指纹",
        "",
        io.markdown_table(
            ["名称", "类型", "SHA-256", "字节"],
            [[f.name, f.kind, f.sha256, f.size_bytes]
             for f in fingerprints]),
        "## 7. 目录内一键独立运行",
        "",
        "```bash",
        f"python {ARTIFACT_DIR}/{RUNNER_NAME}",
        "```",
        "",
        f"subprocess 返回码：{independent.get('returncode', 'NA')}；"
        f"stdout 含 OK：{'是' if independent.get('ok_output') else '否'}。",
        "",
    ]
    return "\n".join(lines)


def render_readme(specs: Sequence[TestCaseSpec],
                  summary: SuiteSummary) -> str:
    """目录内运行说明：文件清单、三类用例与一键运行命令。"""
    counts = count_by_category(specs)
    lines = [
        f"# {ARTIFACT_DIR} · 单元测试套件目录",
        "",
        "本目录是步骤 047 的目录型产物：一套只用标准库 unittest 的真实测试套件，",
        "含被测函数模块、三类测试用例、一键运行入口、逐用例报告与 SHA-256 清单。",
        "",
        "## 文件",
        "",
        f"- `{UNDER_TEST_NAME}`：被测函数模块（确定性纯函数，仅依赖标准库）。",
        f"- `{TEST_SUITE_NAME}`：unittest 测试用例（normal / boundary / exceptional）。",
        f"- `{RUNNER_NAME}`：一键运行入口（unittest discover）。",
        f"- `{CONSOLE_NAME}`：TextTestRunner 真实输出文本。",
        f"- `{REGISTRY_CSV}` / `{REGISTRY_JSON}` / `{REGISTRY_JSONL}`：登记表多格式渲染。",
        f"- `{RESULTS_JSON}`：逐用例结果 + 汇总 + 失败明细 + 假绿检测。",
        f"- `{REPORT_MD}`：测试报告（逐用例结果 + 汇总 + 失败明细 + 指纹）。",
        f"- `{FINGERPRINTS_JSON}`：测试源码与结果的 SHA-256 指纹。",
        f"- `{INDEX_NAME}`：目录内每个文件的 SHA-256 清单。",
        "",
        "## 三类用例",
        "",
        io.markdown_table(
            ["类别", "数量"],
            [[cat, counts.get(cat, 0)] for cat in CATEGORIES]),
        "异常类别的每个用例都使用 with self.assertRaises(...) 断言报错。",
        "",
        "## 一键运行",
        "",
        "```bash",
        f"python {RUNNER_NAME}",
        "```",
        "",
        f"或单独运行套件：python {TEST_SUITE_NAME}",
        "",
        f"本轮真实执行：{summary.total} 个用例，通过 {summary.passed} 个，",
        f"失败 {summary.failed} 个，错误 {summary.errors} 个，"
        f"通过率 {summary.pass_rate:.6f}。",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 12. 指纹、目录索引与步骤级报告
# ---------------------------------------------------------------------------


def index_records_from(payloads: Mapping[str, bytes]) -> list[dict[str, Any]]:
    """纯函数：由 {文件名: 字节} 生成 _index.json 记录（含 SHA-256）。"""
    records = []
    for name in sorted(payloads):
        body = payloads[name]
        records.append({
            "file": name,
            "sha256": hashlib.sha256(body).hexdigest(),
            "size_bytes": len(body),
        })
    return records


def build_index_records(dir_path: Path,
                        exclude: Sequence[str] = (INDEX_NAME,)) -> list[IndexRecord]:
    """扫描目录真实文件，生成排除 _index.json 自身的 SHA-256 清单。"""
    payloads: dict[str, bytes] = {}
    for path in sorted(dir_path.rglob("*")):
        if path.is_file() and path.name not in exclude:
            rel = str(path.relative_to(dir_path)).replace("\\", "/")
            payloads[rel] = path.read_bytes()
    return [IndexRecord.from_dict(r) for r in index_records_from(payloads)]


def build_fingerprints(source_map: Mapping[str, str],
                       results_payload: Mapping[str, Any],
                       rows: Sequence[Mapping[str, Any]]) -> list[FingerprintRecord]:
    """测试源码与结果的 SHA-256 指纹（每条 name 都对应真实写出文件）。"""
    records: list[FingerprintRecord] = []
    for name, text in sorted(source_map.items()):
        data = text.encode("utf-8")
        records.append(FingerprintRecord(
            name=name, kind="source_or_output",
            sha256=hashlib.sha256(data).hexdigest(),
            size_bytes=len(data)))
    for name, text, kind in (
            (RESULTS_JSON, render_results_json(results_payload), "result_object"),
            (REGISTRY_JSON, render_registry_json(rows), "registry_object")):
        data = text.encode("utf-8")
        records.append(FingerprintRecord(
            name=name, kind=kind,
            sha256=hashlib.sha256(data).hexdigest(),
            size_bytes=len(data)))
    return records


def render_verification_payload(input_payload: TestSuiteInput,
                                specs: Sequence[TestCaseSpec],
                                summary: SuiteSummary,
                                audit: AssertionAudit,
                                independent: Mapping[str, Any],
                                fingerprints: Sequence[FingerprintRecord],
                                upstream_flags: Mapping[int, bool]) -> dict[str, Any]:
    """步骤级核验记录：输入声明、源码扫描、执行汇总、独立运行、血缘。"""
    source_exceptions = sorted({s.raises_exception for s in specs
                                if s.is_exceptional})
    source_targets = sorted({t for s in specs
                             for t in s.target_function.split(",") if t})
    line_counts = [len(TEST_SUITE_SOURCE.splitlines())] + [
        int(s.line_no) for s in specs]
    payload = {
        "step": STEP_NUM,
        "artifact_dir": ARTIFACT_DIR,
        "input_case_definition_count": len(input_payload.case_definitions),
        "input_function_spec_count": len(input_payload.function_specs),
        "input_expected_exceptions": list(input_payload.expected_exceptions),
        "input_declared_categories": sorted(input_payload.declared_categories),
        "source_case_count": len(specs),
        "source_three_category_counts": count_by_category(specs),
        "source_exception_names": source_exceptions,
        "source_target_functions": source_targets,
        "source_line_count_p50": percentile_linear(line_counts, 0.5),
        "source_line_count_p95": percentile_linear(line_counts, 0.95),
        "summary": summary.to_dict(),
        "assertion_audit": audit.to_dict(),
        "pass_rate_wilson_lower_bound": wilson_lower_bound(
            summary.passed, summary.total, inverse_normal_cdf(0.975)),
        "independent_run": dict(independent),
        "fingerprint_count": len(fingerprints),
        "upstream_availability": {str(k): bool(v)
                                  for k, v in sorted(upstream_flags.items())},
        "data_origin": input_payload.data_origin,
        "notice": input_payload.notice,
    }
    return payload


def render_step_report(spec: Any, checks: Sequence[Check],
                       summary: SuiteSummary, audit: AssertionAudit,
                       upstream_flags: Mapping[int, bool]) -> str:
    """步骤级报告：逐条验收断言 + 汇总 + 假绿检测 + 上游可用性。"""
    lines = [
        f"# 步骤 {spec.number} · {spec.slug} 执行报告",
        "",
        f"> 产物目录：outputs/{spec.artifact_rel}/；验收：{spec.acceptance}",
        "",
        "## 1. 验收断言逐条结果",
        "",
        io.markdown_table(
            ["断言", "通过", "依据"],
            [[c.name, "是" if c.passed else "否", c.detail]
             for c in checks]),
        "## 2. 测试执行汇总",
        "",
        io.markdown_table(
            ["指标", "值"],
            [["总用例数", summary.total], ["通过", summary.passed],
             ["失败", summary.failed], ["错误", summary.errors],
             ["通过率", f"{summary.pass_rate:.6f}"]]),
        "## 3. 假绿检测",
        "",
        io.markdown_table(
            ["指标", "值"],
            [["异常用例总数", audit.total_exceptional],
             ["含 raises 断言数", audit.with_raises],
             ["未断言异常用例数", len(audit.unasserted_case_ids)],
             ["结论", "通过" if audit.clean else "不通过"]]),
        "## 4. 上游产物可用性（缺失如实记录，不作失败）",
        "",
        io.markdown_table(
            ["上游步骤", "可用"],
            [[str(k), "是" if v else "否"]
             for k, v in sorted(upstream_flags.items())]),
        "",
    ]
    return "\n".join(lines)


def run_cli(script: Path, cwd: Path) -> subprocess.CompletedProcess:
    """用当前解释器真实运行目录内一键入口脚本。"""
    return subprocess.run(
        [sys.executable, str(script)],
        cwd=str(cwd), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=90,
    )


def _source_compiles(source: str) -> bool:
    """纯函数：判断一段 Python 源码能否被 compile() 接受。"""
    try:
        compile(source, "s047_source.py", "exec")
    except (SyntaxError, ValueError):
        return False
    return True


# ---------------------------------------------------------------------------
# 13. 输入装载与校验（ctx.require_input；缺输入由框架阻塞）
# ---------------------------------------------------------------------------


def effective_min_per_category(ctx: Any, raw: Mapping[str, Any]) -> int:
    """每类最少用例数，可被 ctx.config_value() 覆盖。"""
    value = raw.get("min_cases_per_category", DEFAULT_MIN_CASES_PER_CATEGORY)
    override = ctx.config_value("unittest_min_cases_per_category", None)
    if override is not None:
        value = override
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return DEFAULT_MIN_CASES_PER_CATEGORY


def validate_input_payload(raw: Any) -> dict[str, Any]:
    """严格校验 047_input.json，返回规范化字段；不合法即抛领域异常。"""
    if not isinstance(raw, dict):
        raise UnitTestInputError("047_input.json 顶层必须是对象")
    if not bool(raw.get("synthetic")):
        raise UnitTestInputError("047_input.json 必须显式标注 synthetic=true")
    notice = str(raw.get("notice", ""))
    if "SYNTHETIC" not in notice.upper():
        raise UnitTestInputError("047_input.json 缺少合成材料声明 notice")

    categories = raw.get("categories")
    if not isinstance(categories, list) \
            or set(str(x) for x in categories) != set(CATEGORIES):
        raise UnitTestInputError("categories 必须恰为 normal/boundary/exceptional")

    exceptions = raw.get("expected_exceptions")
    if not isinstance(exceptions, list) or not exceptions \
            or not all(isinstance(x, str) and x for x in exceptions):
        raise UnitTestInputError("expected_exceptions 必须是非空字符串列表")

    function_specs = raw.get("function_specs")
    if not isinstance(function_specs, list) or not function_specs:
        raise UnitTestInputError("function_specs 必须是非空列表")
    for index, item in enumerate(function_specs):
        if not isinstance(item, dict) or not str(item.get("name", "")).strip():
            raise UnitTestInputError(f"function_specs[{index}] 缺 name 字段")

    case_defs = raw.get("test_case_definitions")
    if not isinstance(case_defs, list) or not case_defs:
        raise UnitTestInputError("test_case_definitions 必须是非空列表")
    declared_categories: set[str] = set()
    for index, item in enumerate(case_defs):
        if not isinstance(item, dict):
            raise UnitTestInputError(f"test_case_definitions[{index}] 不是对象")
        category = str(item.get("category", ""))
        if category not in CATEGORIES:
            raise UnitTestInputError(
                f"test_case_definitions[{index}].category 非法")
        declared_categories.add(category)
        if not is_case_id_valid(str(item.get("case_id", ""))):
            raise UnitTestInputError(
                f"test_case_definitions[{index}].case_id 格式非法")
        if category == "exceptional" and not str(item.get("raises", "")):
            raise UnitTestInputError(
                f"test_case_definitions[{index}] 异常用例须声明预期异常")
    if declared_categories != set(CATEGORIES):
        raise UnitTestInputError("test_case_definitions 未覆盖全部三类用例")
    if not bool(raw.get("require_raises_for_exceptional")):
        raise UnitTestInputError("必须要求异常用例断言 raises（防假绿）")

    return {
        "notice": notice,
        "description": str(raw.get("description", "")),
        "categories": tuple(str(x) for x in categories),
        "category_definitions": {
            str(k): str(v) for k, v in
            dict(raw.get("category_definitions", {})).items()},
        "expected_exceptions": tuple(str(x) for x in exceptions),
        "function_specs": tuple(dict(x) for x in function_specs),
        "case_definitions": tuple(dict(x) for x in case_defs),
        "require_raises": True,
    }


def load_payload(ctx: Any) -> TestSuiteInput:
    """用 ctx.require_input('047_input', kind='json') 装载并校验规格材料。"""
    raw = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    data = validate_input_payload(raw)
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return TestSuiteInput(
        categories=data["categories"],
        category_definitions=data["category_definitions"],
        expected_exceptions=data["expected_exceptions"],
        function_specs=data["function_specs"],
        case_definitions=data["case_definitions"],
        notice=data["notice"],
        description=data["description"],
        data_origin=origin,
        min_per_category=effective_min_per_category(ctx, raw),
        require_raises=data["require_raises"],
    )

# ---------------------------------------------------------------------------
# 14. 内嵌确定性自测（>= 40 用例；不依赖任何外部文件 / 网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """覆盖规格、数值内核参考值、ast 分析、假绿检测、往返、渲染、真实执行。"""
    cases: list[dict[str, Any]] = []

    # --- 规格契约 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_is_dir",
                       spec_of(STEP_NUM).artifact_is_dir, True))
    cases.append(_case("spec_artifact_rel",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_DIR))
    cases.append(_case("categories_constant", CATEGORIES,
                       ("normal", "boundary", "exceptional")))

    # --- 已知参考值（数值内核） ---
    cases.append(_case("levenshtein_kitten",
                       levenshtein("kitten", "sitting"), LEVENSHTEIN_KITTEN))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical",
                       levenshtein("abc", "abc"), 0))
    cases.append(_case("normal_cdf_196", normal_cdf(1.96),
                       NORMAL_CDF_196, tolerance=1e-6))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5,
                       tolerance=1e-9))
    cases.append(_case("chi2_sf_1df", chi2_sf_1df(3.84146),
                       CHI2_SF_384146, tolerance=1e-4))
    cases.append(_case("chi2_sf_zero", chi2_sf_1df(0.0), 1.0,
                       tolerance=1e-6))
    cases.append(_case("inverse_normal_975",
                       abs(inverse_normal_cdf(0.975) - 1.96) <= 0.01, True))
    cases.append(_case("inverse_normal_roundtrip",
                       abs(normal_cdf(inverse_normal_cdf(0.9)) - 0.9) <= 1e-3,
                       True))
    cases.append(_case("wilson_lower_bound_100_of_100",
                       wilson_lower_bound(100, 100, 1.96), 0.963002,
                       tolerance=1e-4))
    cases.append(_case("percentile_median",
                       percentile_linear([1, 2, 3, 4, 5], 0.5), 3.0))
    cases.append(_case("percentile_q0",
                       percentile_linear([1, 2, 3], 0.0), 1.0))
    cases.append(_case("percentile_q1",
                       percentile_linear([1, 2, 3], 1.0), 3.0))
    cases.append(_case("sha256_empty", sha256_hex(""), EMPTY_SHA256))
    cases.append(_case("sha256_abc", sha256_hex("abc"), ABC_SHA256))
    cases.append(_case("sha256_bytes_abc",
                       sha256_of_bytes(b"abc"), ABC_SHA256))

    # --- 分类与工具函数 ---
    cases.append(_case("classify_normal",
                       classify_test_method("test_normal_clamp_within_range"),
                       "normal"))
    cases.append(_case("classify_boundary",
                       classify_test_method("test_boundary_clamp_lower"),
                       "boundary"))
    cases.append(_case("classify_exceptional",
                       classify_test_method("test_exceptional_mean_empty"),
                       "exceptional"))
    cases.append(_case("classify_unknown",
                       classify_test_method("test_helper"), "unknown"))
    cases.append(_case("is_case_id_valid_good",
                       is_case_id_valid("test_normal_x"), True))
    cases.append(_case("is_case_id_valid_bad",
                       is_case_id_valid("Normal-X"), False))
    cases.append(_case("normalize_identifier_basic",
                       normalize_identifier("  Ab-C 12 "), "ab_c_12"))

    # --- ast 分析（对内嵌真实测试套件源码） ---
    specs = analyze_test_source(TEST_SUITE_SOURCE)
    counts = count_by_category(specs)
    exceptional_specs = [s for s in specs if s.is_exceptional]
    normal_specs = [s for s in specs if s.category == "normal"]
    audit = detect_unasserted_exceptions(specs)

    cases.append(_case("source_case_count", len(specs), EXPECTED_CASE_COUNT))
    cases.append(_case("source_three_categories",
                       set(counts), set(CATEGORIES)))
    cases.append(_case("source_normal_ge_1", counts["normal"] >= 1, True))
    cases.append(_case("source_boundary_ge_1", counts["boundary"] >= 1, True))
    cases.append(_case("source_exceptional_ge_1",
                       counts["exceptional"] >= 1, True))
    cases.append(_case("source_all_valid_ids",
                       all(is_case_id_valid(s.case_id) for s in specs), True))
    cases.append(_case("source_all_have_targets",
                       all(bool(s.target_function) for s in specs), True))
    cases.append(_case("source_all_have_expected",
                       all(bool(s.expected) for s in specs), True))
    cases.append(_case("source_all_have_line_numbers",
                       all(s.line_no > 0 for s in specs), True))
    cases.append(_case("source_exceptional_all_raises",
                       all(s.has_raises_assertion and s.raises_exception
                           for s in exceptional_specs), True))
    cases.append(_case("source_exception_names",
                       sorted({s.raises_exception for s in exceptional_specs}),
                       sorted(["IndexError", "KeyError", "TypeError",
                               "ValueError", "ZeroDivisionError"])))
    cases.append(_case("source_normal_no_raises",
                       all(not s.has_raises_assertion for s in normal_specs),
                       True))
    cases.append(_case("source_specs_all_valid",
                       all(s.is_valid for s in specs), True))

    # --- 假绿检测（含反例，证明扫描器真实有效） ---
    cases.append(_case("audit_clean", audit.clean, True))
    cases.append(_case("audit_total_matches",
                       audit.total_exceptional, counts["exceptional"]))
    cases.append(_case("audit_with_raises_matches",
                       audit.with_raises, audit.total_exceptional))
    negative_specs = analyze_test_source(NEGATIVE_SOURCE)
    negative_audit = detect_unasserted_exceptions(negative_specs)
    cases.append(_case("negative_source_case_count",
                       len(negative_specs), 1))
    cases.append(_case("negative_source_detected",
                       "test_exceptional_no_raise"
                       in negative_audit.unasserted_case_ids, True))
    cases.append(_case("negative_source_failed",
                       negative_audit.passed, False))
    cases.append(_case("negative_source_not_clean",
                       negative_audit.clean, False))

    # --- dataclass JSON 往返一致 ---
    sample_spec = TestCaseSpec("test_normal_x", "normal", "clamp",
                              "5", "", 10, False)
    cases.append(_case("roundtrip_case_spec",
                       TestCaseSpec.from_dict(sample_spec.to_dict()).to_dict(),
                       sample_spec.to_dict()))
    sample_outcome = TestOutcome("test_normal_x", "normal", "passed", "OK",
                                 "", "mod.Cls.test_normal_x", "clamp", "5")
    cases.append(_case("roundtrip_outcome",
                       TestOutcome.from_dict(sample_outcome.to_dict()).to_dict(),
                       sample_outcome.to_dict()))
    sample_summary = SuiteSummary(
        total=45, passed=45, failed=0, errors=0, skipped=0, pass_rate=1.0,
        counts={"normal": 14, "boundary": 17, "exceptional": 14},
        all_green=True, ran_tests=45, duration_seconds=0.01)
    cases.append(_case("roundtrip_summary",
                       SuiteSummary.from_dict(sample_summary.to_dict()).to_dict(),
                       sample_summary.to_dict()))
    sample_audit = AssertionAudit(14, 14, (), True)
    cases.append(_case("roundtrip_assertion_audit",
                       AssertionAudit.from_dict(sample_audit.to_dict()).to_dict(),
                       sample_audit.to_dict()))
    sample_fingerprint = FingerprintRecord(
        "under_test.py", "source_or_output", ABC_SHA256, 3)
    cases.append(_case("roundtrip_fingerprint",
                       FingerprintRecord.from_dict(
                           sample_fingerprint.to_dict()).to_dict(),
                       sample_fingerprint.to_dict()))
    sample_input = TestSuiteInput(
        categories=CATEGORIES,
        category_definitions={"normal": "typical"},
        expected_exceptions=("ValueError",),
        function_specs=({"name": "clamp"},),
        case_definitions=({"case_id": "test_normal_x",
                           "category": "normal"},),
        notice="SYNTHETIC", description="d", data_origin="SYNTHETIC_SELFTEST",
        min_per_category=1, require_raises=True)
    cases.append(_case("roundtrip_input",
                       TestSuiteInput.from_dict(sample_input.to_dict()).to_dict(),
                       sample_input.to_dict()))
    sample_index = IndexRecord("a.txt", ABC_SHA256, 3)
    cases.append(_case("roundtrip_index",
                       IndexRecord.from_dict(sample_index.to_dict()).to_dict(),
                       sample_index.to_dict()))
    cases.append(_case("fingerprint_record_valid",
                       sample_fingerprint.valid, True))
    cases.append(_case("index_record_valid",
                       sample_index.sha256_valid, True))
    cases.append(_case("summary_pass_rate_100",
                       sample_summary.pass_rate_is_100, True))

    # --- 真实执行（当前进程内 TestLoader + TextTestRunner + TestResult） ---
    bundle = execute_suite_in_process()
    outcomes = build_outcomes(specs, bundle)
    summary = build_summary(bundle, outcomes, bundle["duration_seconds"])
    rows = registry_rows(specs, outcomes)
    failure_details = [
        {"case_id": o.case_id, "status": o.status, "detail": o.detail}
        for o in outcomes if o.status in ("failed", "error")]
    results_payload = render_results_payload(
        rows, summary, audit, failure_details, True)
    readme_text = render_readme(specs, summary)
    source_map = {
        UNDER_TEST_NAME: UNDER_TEST_SOURCE,
        TEST_SUITE_NAME: TEST_SUITE_SOURCE,
        RUNNER_NAME: RUNNER_SOURCE,
        README_NAME: readme_text,
        CONSOLE_NAME: bundle["console_text"],
    }
    fingerprints = build_fingerprints(source_map, results_payload, rows)
    failure_text = render_failure_details(outcomes, bundle)
    independent = {"returncode": 0, "ok_output": True}
    report_text = render_report_md(
        rows, summary, audit, fingerprints, independent, failure_text)

    cases.append(_case("in_process_tests_run",
                       int(bundle["result"].testsRun), EXPECTED_CASE_COUNT))
    cases.append(_case("in_process_was_successful",
                       bool(bundle["result"].wasSuccessful()), True))
    cases.append(_case("in_process_all_ids_count",
                       len(bundle["all_ids"]), EXPECTED_CASE_COUNT))
    cases.append(_case("in_process_console_has_ran",
                       "Ran " in bundle["console_text"], True))
    cases.append(_case("in_process_console_has_ok",
                       "OK" in bundle["console_text"], True))
    cases.append(_case("in_process_console_has_case_ids",
                       "test_normal_" in bundle["console_text"], True))
    cases.append(_case("in_process_summary_pass_rate",
                       summary.pass_rate, 1.0))
    cases.append(_case("in_process_summary_all_green",
                       summary.all_green, True))
    cases.append(_case("in_process_outcomes_all_passed",
                       all(o.passed for o in outcomes), True))
    cases.append(_case("in_process_three_categories",
                       set(r["category"] for r in rows), set(CATEGORIES)))
    cases.append(_case("in_process_registry_row_count",
                       len(rows), EXPECTED_CASE_COUNT))

    # --- 渲染纯函数 ---
    csv_text = render_registry_csv(rows)
    cases.append(_case("csv_header_contains_case_id",
                       "case_id" in csv_text.splitlines()[0], True))
    cases.append(_case("csv_rows_parseable",
                       len(list(csv.DictReader(StringIO(csv_text)))),
                       len(rows)))
    jsonl_text = render_registry_jsonl(rows)
    cases.append(_case("jsonl_lines_parseable",
                       all(isinstance(json.loads(line), dict)
                           for line in jsonl_text.splitlines()), True))
    cases.append(_case("jsonl_line_count",
                       len(jsonl_text.splitlines()), len(rows)))
    cases.append(_case("json_registry_count",
                       json.loads(render_registry_json(rows))["count"],
                       len(rows)))
    cases.append(_case("json_results_parseable",
                       json.loads(render_results_json(results_payload))[
                           "pass_rate_100"], True))
    cases.append(_case("report_contains_all_case_ids",
                       all(str(r["case_id"]) in report_text for r in rows),
                       True))
    cases.append(_case("report_has_failure_section",
                       "失败明细" in report_text, True))
    cases.append(_case("report_has_green_section",
                       "假绿检测" in report_text, True))
    cases.append(_case("readme_mentions_runner",
                       RUNNER_NAME in readme_text, True))

    # --- 指纹 / 索引纯函数 ---
    idx = index_records_from({"a.txt": b"abc"})
    cases.append(_case("index_record_sha256", idx[0]["sha256"], ABC_SHA256))
    cases.append(_case("index_record_size", idx[0]["size_bytes"], 3))
    cases.append(_case("fingerprints_all_valid",
                       all(f.valid for f in fingerprints), True))
    cases.append(_case("fingerprints_count",
                       len(fingerprints), len(source_map) + 2))

    # --- 源码可编译 ---
    cases.append(_case("under_test_source_compiles",
                       _source_compiles(UNDER_TEST_SOURCE), True))
    cases.append(_case("test_suite_source_compiles",
                       _source_compiles(TEST_SUITE_SOURCE), True))
    cases.append(_case("runner_source_compiles",
                       _source_compiles(RUNNER_SOURCE), True))

    # --- 输入校验 ---
    valid_raw = {
        "synthetic": True, "notice": SELFTEST_NOTICE,
        "categories": list(CATEGORIES),
        "expected_exceptions": ["ValueError"],
        "function_specs": [{"name": "clamp"}],
        "test_case_definitions": [
            {"case_id": "test_normal_x", "category": "normal"},
            {"case_id": "test_boundary_x", "category": "boundary"},
            {"case_id": "test_exceptional_x", "category": "exceptional",
             "raises": "ValueError"},
        ],
        "require_raises_for_exceptional": True,
    }
    cases.append(_case("validate_input_ok",
                       validate_input_payload(valid_raw)["require_raises"],
                       True))
    missing_synthetic = dict(valid_raw)
    missing_synthetic.pop("synthetic")
    raised = False
    try:
        validate_input_payload(missing_synthetic)
    except UnitTestInputError:
        raised = True
    cases.append(_case("validate_input_missing_synthetic_raises",
                       raised, True))
    missing_raises = dict(valid_raw)
    missing_raises["test_case_definitions"] = [
        {"case_id": "test_normal_x", "category": "normal"},
        {"case_id": "test_boundary_x", "category": "boundary"},
        {"case_id": "test_exceptional_x", "category": "exceptional"},
    ]
    raised2 = False
    try:
        validate_input_payload(missing_raises)
    except UnitTestInputError:
        raised2 = True
    cases.append(_case("validate_input_exceptional_without_raises_blocked",
                       raised2, True))
    return cases


# ---------------------------------------------------------------------------
# 15. 步骤实现
# ---------------------------------------------------------------------------


class Step047(Step):
    """047 unit_tests：真实编写/执行三类 unittest 用例并程序化防假绿。"""

    SPEC_NUM = 47  # 与 steps_data.py 的 num=47 对应（审计按字面量校验）
    requires_human = False
    description = ("用标准库 unittest 编写正常/边界/异常三类真实用例，"
                   "在当前进程 TestLoader+TextTestRunner 真实执行收集 TestResult，"
                   "程序化扫描异常用例的 raises 断言防假绿，通过率 100%，"
                   "产出可独立运行的目录型测试套件与 SHA-256 清单")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.input_payload: TestSuiteInput | None = None
        self.test_dir: Path | None = None
        self.specs: list[TestCaseSpec] = []
        self.audit: AssertionAudit | None = None
        self.bundle: dict[str, Any] = {}
        self.outcomes: list[TestOutcome] = []
        self.summary: SuiteSummary | None = None
        self.rows: list[dict[str, Any]] = []
        self.fingerprints: list[FingerprintRecord] = []
        self.index_records: list[IndexRecord] = []
        self.index_payload: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.independent: dict[str, Any] = {}
        self.upstream_flags: dict[int, bool] = {}
        self.text_map: dict[str, str] = {}
        self.results_payload: dict[str, Any] = {}
        self.report_text: str = ""

    def _load(self) -> None:
        self.input_payload = load_payload(self.ctx)
        # 044/045/046 为可选上游：存在则纳入数据血缘，缺失如实记录、不作失败。
        for num in UPSTREAM_NUMS:
            view = self.ctx.upstream(num, optional=True)
            self.upstream_flags[num] = view is not None and view.exists

    def _prepare_dir(self) -> None:
        assert self.input_payload is not None
        store = self.store
        self.test_dir = store.resolve(ARTIFACT_DIR)
        self.test_dir.mkdir(parents=True, exist_ok=True)
        # 三份源码是目录型产物内的业务组件，可被独立 import / 运行。
        self.text_map = {
            UNDER_TEST_NAME: UNDER_TEST_SOURCE,
            TEST_SUITE_NAME: TEST_SUITE_SOURCE,
            RUNNER_NAME: RUNNER_SOURCE,
        }
        for name, text in self.text_map.items():
            store.write_text(f"{ARTIFACT_DIR}/{name}", text)

    def _execute(self) -> None:
        self.specs = analyze_test_source(TEST_SUITE_SOURCE)
        self.audit = detect_unasserted_exceptions(self.specs)
        self.bundle = execute_suite_in_process()
        self.outcomes = build_outcomes(self.specs, self.bundle)
        self.summary = build_summary(
            self.bundle, self.outcomes, self.bundle["duration_seconds"])
        self.rows = registry_rows(self.specs, self.outcomes)

    def _run_independent(self) -> None:
        assert self.test_dir is not None
        proc = run_cli(self.test_dir / RUNNER_NAME, self.test_dir)
        stdout = proc.stdout or ""
        self.independent = {
            "command": f"python {RUNNER_NAME}",
            "returncode": int(proc.returncode),
            "ok_output": ("OK" in stdout and "Ran " in stdout),
            "stdout_tail": " ".join(stdout.split())[-240:],
        }

    def _write_artifacts(self) -> None:
        assert self.input_payload is not None
        assert self.summary is not None and self.audit is not None
        assert self.test_dir is not None
        store = self.store
        failure_details = [
            {"case_id": o.case_id, "status": o.status, "detail": o.detail}
            for o in self.outcomes if o.status in ("failed", "error")]
        console_ok = ("OK" in self.bundle["console_text"]
                      and "Ran " in self.bundle["console_text"])
        self.results_payload = render_results_payload(
            self.rows, self.summary, self.audit, failure_details, console_ok)
        failure_text = render_failure_details(self.outcomes, self.bundle)
        readme_text = render_readme(self.specs, self.summary)
        source_map = {
            UNDER_TEST_NAME: UNDER_TEST_SOURCE,
            TEST_SUITE_NAME: TEST_SUITE_SOURCE,
            RUNNER_NAME: RUNNER_SOURCE,
            README_NAME: readme_text,
            CONSOLE_NAME: self.bundle["console_text"],
        }
        self.fingerprints = build_fingerprints(
            source_map, self.results_payload, self.rows)
        self.report_text = render_report_md(
            self.rows, self.summary, self.audit, self.fingerprints,
            self.independent, failure_text)

        # 目录内多格式渲染（写入字节与指纹所用文本完全一致）。
        store.write_text(f"{ARTIFACT_DIR}/{README_NAME}", readme_text)
        store.write_text(f"{ARTIFACT_DIR}/{CONSOLE_NAME}",
                         self.bundle["console_text"])
        store.write_text(f"{ARTIFACT_DIR}/{REGISTRY_CSV}",
                         render_registry_csv(self.rows))
        store.write_text(f"{ARTIFACT_DIR}/{REGISTRY_JSON}",
                         render_registry_json(self.rows))
        store.write_text(f"{ARTIFACT_DIR}/{REGISTRY_JSONL}",
                         render_registry_jsonl(self.rows))
        store.write_text(f"{ARTIFACT_DIR}/{RESULTS_JSON}",
                         render_results_json(self.results_payload))
        store.write_text(f"{ARTIFACT_DIR}/{REPORT_MD}", self.report_text)
        store.write_json(f"{ARTIFACT_DIR}/{FINGERPRINTS_JSON}", {
            "count": len(self.fingerprints),
            "records": [f.to_dict() for f in self.fingerprints],
        })
        self._build_index()

        # 步骤级辅助产物：内嵌自测记录、核验记录、步骤报告。
        self.selftest_results = self_test()
        store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        })
        store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(
                self.input_payload, self.specs, self.summary, self.audit,
                self.independent, self.fingerprints, self.upstream_flags))

    def _build_index(self) -> None:
        assert self.test_dir is not None
        self.index_records = build_index_records(self.test_dir)
        self.index_payload = {
            "artifact": ARTIFACT_DIR,
            "manifest": INDEX_NAME,
            "excluded": [INDEX_NAME],
            "count": len(self.index_records),
            "files": [r.to_dict() for r in self.index_records],
        }
        self.store.write_json(f"{ARTIFACT_DIR}/{INDEX_NAME}",
                              self.index_payload)

    def _write_step_report(self, checks: Sequence[Check]) -> None:
        assert self.summary is not None and self.audit is not None
        self.store.write_text(
            ARTIFACT_REPORT,
            render_step_report(self.spec, checks, self.summary, self.audit,
                               self.upstream_flags))

    def _declared_artifacts(self) -> list[str]:
        assert self.test_dir is not None
        names: list[str] = []
        for path in sorted(self.test_dir.rglob("*")):
            if path.is_file():
                names.append(
                    str(path.relative_to(self.store.base)).replace("\\", "/"))
        names.extend([ARTIFACT_REPORT, ARTIFACT_SELFTEST,
                      ARTIFACT_VERIFICATION])
        return names

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._prepare_dir()
        self._execute()
        self._run_independent()
        self._write_artifacts()
        final_checks = self._checks()
        self._write_step_report(final_checks)
        assert self.summary is not None and self.audit is not None
        summary = self.summary
        return self.ctx.result(
            artifacts=self._declared_artifacts(),
            metrics={
                "total_cases": summary.total,
                "passed_cases": summary.passed,
                "failed_cases": summary.failed,
                "error_cases": summary.errors,
                "pass_rate": summary.pass_rate,
                "counts_by_category": dict(summary.counts),
                "normal_cases": summary.counts.get("normal", 0),
                "boundary_cases": summary.counts.get("boundary", 0),
                "exceptional_cases": summary.counts.get("exceptional", 0),
                "unasserted_exception_cases":
                    len(self.audit.unasserted_case_ids),
                "assertion_audit_passed": self.audit.clean,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "independent_run_returncode":
                    self.independent.get("returncode"),
                "index_file_count": self.index_payload.get("count", 0),
                "fingerprint_count": len(self.fingerprints),
                "source_sha256": sha256_hex(TEST_SUITE_SOURCE),
                "result_sha256":
                    sha256_hex(render_results_json(self.results_payload)),
                "upstream_availability": {
                    str(k): bool(v)
                    for k, v in sorted(self.upstream_flags.items())},
                "data_origin": self.input_payload.data_origin,
            },
            note=("在当前进程内用 unittest.TestLoader + TextTestRunner 真实执行"
                  "三类用例并收集 TestResult；程序化扫描测试源码，异常用例必须"
                  "带 raises 断言（防假绿），通过率 100% 由真实结果复算；"
                  "目录内产出可独立运行的测试套件与 _index.json（含 SHA-256）。"),
        )

    def _checks(self) -> list[Check]:
        """把 047 验收标准逐条转成基于产物内容/真实复算的断言。"""
        checks: list[Check] = []
        if (self.input_payload is None or self.test_dir is None
                or self.summary is None or self.audit is None
                or not self.bundle):
            return [Check("artifacts_loaded", False, "输入或产物未就绪")]
        dir_path = self.test_dir
        counts = dict(self.summary.counts)
        result = self.bundle["result"]

        # --- 三类用例齐全 ---
        checks.append(Check(
            "three_categories_all_present",
            all(counts.get(cat, 0) >= 1 for cat in CATEGORIES),
            f"三类用例计数 {counts}",
            f"{ARTIFACT_DIR}/{RESULTS_JSON}"))
        checks.append(Check(
            "normal_cases_present",
            counts.get("normal", 0) >= 1,
            f"normal 用例 {counts.get('normal', 0)} 条",
            f"{ARTIFACT_DIR}/{REGISTRY_JSON}"))
        checks.append(Check(
            "boundary_cases_present",
            counts.get("boundary", 0) >= 1,
            f"boundary 用例 {counts.get('boundary', 0)} 条",
            f"{ARTIFACT_DIR}/{REGISTRY_JSON}"))
        checks.append(Check(
            "exceptional_cases_present",
            counts.get("exceptional", 0) >= 1,
            f"exceptional 用例 {counts.get('exceptional', 0)} 条",
            f"{ARTIFACT_DIR}/{REGISTRY_JSON}"))

        # --- 假绿检测（异常用例必须断言报错） ---
        audit = self.audit
        exceptional_specs = [s for s in self.specs if s.is_exceptional]
        checks.append(Check(
            "unasserted_exception_detection_clean",
            audit.clean,
            f"异常用例 {audit.total_exceptional} 条，含 raises 断言 "
            f"{audit.with_raises} 条，未断言异常用例 "
            f"{list(audit.unasserted_case_ids)}",
            f"{ARTIFACT_DIR}/{RESULTS_JSON}"))
        checks.append(Check(
            "every_exceptional_case_has_raises_assertion",
            bool(exceptional_specs) and all(
                s.has_raises_assertion and bool(s.raises_exception)
                for s in exceptional_specs),
            f"逐条核对 {len(exceptional_specs)} 条异常用例的 raises 断言",
            f"{ARTIFACT_DIR}/{TEST_SUITE_NAME}"))
        source_exceptions = {s.raises_exception for s in exceptional_specs}
        declared_exceptions = self.input_payload.declared_exception_set
        checks.append(Check(
            "declared_exceptions_cover_source_exceptions",
            bool(source_exceptions) and source_exceptions.issubset(
                declared_exceptions),
            f"源码异常类型 {sorted(source_exceptions)} / 输入声明 "
            f"{sorted(declared_exceptions)}",
            ARTIFACT_VERIFICATION))

        # --- 通过率 100% ---
        checks.append(Check(
            "pass_rate_is_one_hundred_percent",
            self.summary.pass_rate_is_100,
            f"通过率 {self.summary.pass_rate:.6f}，"
            f"全部通过={self.summary.all_green}",
            f"{ARTIFACT_DIR}/{RESULTS_JSON}"))
        checks.append(Check(
            "no_failure_error_or_skip_records",
            len(result.failures) == 0 and len(result.errors) == 0
            and len(result.skipped) == 0,
            f"failures={len(result.failures)} errors={len(result.errors)} "
            f"skipped={len(result.skipped)}",
            f"{ARTIFACT_DIR}/{CONSOLE_NAME}"))
        checks.append(Check(
            "tests_run_matches_registry_rows",
            int(result.testsRun) == len(self.rows) and len(self.rows) > 0,
            f"TestResult.testsRun={result.testsRun} / "
            f"登记表行数={len(self.rows)}",
            f"{ARTIFACT_DIR}/{REGISTRY_JSON}"))

        # --- 登记表字段完整 ---
        required = ("case_id", "category", "target_function", "expected",
                    "actual", "status")
        fields_ok = all(
            all(str(row.get(key, "")) != "" for key in required)
            for row in self.rows)
        checks.append(Check(
            "registry_rows_have_all_columns",
            bool(self.rows) and fields_ok,
            f"{len(self.rows)} 行均含 ID/类别/目标函数/预期/实际/状态",
            f"{ARTIFACT_DIR}/{REGISTRY_JSON}"))

        # --- 测试报告渲染 ---
        checks.append(Check(
            "report_lists_every_case_id",
            bool(self.rows) and all(
                str(row.get("case_id", "")) in self.report_text
                for row in self.rows),
            f"报告覆盖 {len(self.rows)} 个用例 id",
            f"{ARTIFACT_DIR}/{REPORT_MD}"))
        checks.append(Check(
            "report_has_failure_and_green_sections",
            "失败明细" in self.report_text and "假绿检测" in self.report_text,
            "报告含逐用例结果、失败明细与假绿检测章节",
            f"{ARTIFACT_DIR}/{REPORT_MD}"))
        console = self.bundle["console_text"]
        ran_marker = "Ran %d tests" % int(result.testsRun)
        checks.append(Check(
            "console_output_is_real_texttestrunner_output",
            ("Ran " in console and "OK" in console
             and "test_" in console and ran_marker in console),
            f"TextTestRunner 输出含 '{ran_marker}' 与 OK",
            f"{ARTIFACT_DIR}/{CONSOLE_NAME}"))

        # --- SHA-256 指纹可重算 ---
        fp_ok = True
        for record in self.fingerprints:
            target = dir_path / record.name
            if not target.is_file():
                fp_ok = False
                break
            if io.sha256_file(target) != record.sha256:
                fp_ok = False
                break
        checks.append(Check(
            "fingerprints_recompute_match_files",
            bool(self.fingerprints) and fp_ok
            and all(f.valid for f in self.fingerprints),
            f"复核 {len(self.fingerprints)} 条源码/结果 SHA-256 指纹",
            f"{ARTIFACT_DIR}/{FINGERPRINTS_JSON}"))
        idx_ok = True
        for record in self.index_records:
            target = dir_path / record.file
            if not target.is_file():
                idx_ok = False
                break
            if io.sha256_file(target) != record.sha256:
                idx_ok = False
                break
        checks.append(Check(
            "index_json_hashes_recompute",
            bool(self.index_records) and idx_ok,
            f"_index.json 登记 {len(self.index_records)} 个文件，哈希重算一致",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))
        actual_files = {p.name for p in dir_path.rglob("*")
                        if p.is_file() and p.name != INDEX_NAME}
        listed_files = {r.file for r in self.index_records}
        checks.append(Check(
            "index_json_covers_all_directory_files",
            listed_files == actual_files and (dir_path / INDEX_NAME).is_file(),
            f"清单 {len(listed_files)} / 实际 {len(actual_files)} 个文件，"
            f"含 _index.json={(dir_path / INDEX_NAME).is_file()}",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))
        in_dir_files = [p for p in dir_path.rglob("*") if p.is_file()]
        checks.append(Check(
            "artifact_dir_has_multiple_real_files",
            len(in_dir_files) >= 2,
            f"目录型产物内真实文件 {len(in_dir_files)} 个",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))

        # --- 一键独立运行 ---
        checks.append(Check(
            "test_suite_independently_runnable",
            int(self.independent.get("returncode", -1)) == 0
            and bool(self.independent.get("ok_output")),
            f"subprocess rc={self.independent.get('returncode')}，"
            f"stdout 含 OK={self.independent.get('ok_output')}",
            f"{ARTIFACT_DIR}/{RUNNER_NAME}"))

        # --- 多格式渲染可被标准解析器读回 ---
        try:
            csv_rows = io.read_csv(dir_path / REGISTRY_CSV)
            csv_ok = len(csv_rows) == len(self.rows)
        except (OSError, ValueError):
            csv_ok = False
        try:
            jsonl_rows = io.read_jsonl(dir_path / REGISTRY_JSONL)
            jsonl_ok = len(jsonl_rows) == len(self.rows)
        except (OSError, ValueError):
            jsonl_ok = False
        try:
            json_payload = io.read_json(dir_path / REGISTRY_JSON)
            json_ok = int(json_payload.get("count", -1)) == len(self.rows)
        except (OSError, ValueError, AttributeError):
            json_ok = False
        checks.append(Check(
            "multi_format_registry_parseable",
            csv_ok and jsonl_ok and json_ok,
            f"CSV/JSONL/JSON 均可读回且行数={len(self.rows)}",
            f"{ARTIFACT_DIR}/{REGISTRY_CSV}"))
        checks.append(Check(
            "embedded_source_modules_compile",
            _source_compiles(UNDER_TEST_SOURCE)
            and _source_compiles(TEST_SUITE_SOURCE)
            and _source_compiles(RUNNER_SOURCE),
            "被测函数/测试套件/一键入口三份源码均可 compile",
            f"{ARTIFACT_DIR}/{TEST_SUITE_NAME}"))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results)
            and len(self.selftest_results) >= 40,
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))

        # --- 输入规格与源码交叉校验 ---
        checks.append(Check(
            "input_case_definitions_cover_three_categories",
            self.input_payload.declared_categories == frozenset(CATEGORIES),
            f"输入声明用例类别 {sorted(self.input_payload.declared_categories)}",
            ARTIFACT_VERIFICATION))
        used_targets = {t for s in self.specs
                        for t in s.target_function.split(",") if t}
        declared_funcs = self.input_payload.declared_function_names
        checks.append(Check(
            "function_specs_cover_used_targets",
            bool(used_targets) and used_targets.issubset(declared_funcs),
            f"源码目标函数 {len(used_targets)} 个 / "
            f"输入声明 {len(declared_funcs)} 个",
            ARTIFACT_VERIFICATION))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step047


# ---------------------------------------------------------------------------
# 16. 独立 CLI：本文件可单独运行自测
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 047 unit_tests：三类 unittest 用例与防假绿验收")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不需要任何外部文件）")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部内置自测名称")
    args = parser.parse_args(argv)

    if args.list_tests:
        for case in self_test():
            print(f"{'PASS' if case['passed'] else 'FAIL'}  {case['name']}")
        return 0
    if args.self_test:
        cases = self_test()
        failed = [c for c in cases if not c["passed"]]
        for case in failed:
            print(f"FAIL {case['name']}: actual={case['actual']!r} "
                  f"expected={case['expected']!r}")
        print(f"自测 {len(cases) - len(failed)}/{len(cases)} 通过")
        return 0 if not failed else 1
    if args.selftest:
        from research_agent.core import context_for
        ctx = context_for(STEP_NUM, mode="selftest")
        result = STEP_CLASS(ctx).execute()
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
