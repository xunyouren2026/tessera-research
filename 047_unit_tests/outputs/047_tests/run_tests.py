# -*- coding: utf-8 -*-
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
