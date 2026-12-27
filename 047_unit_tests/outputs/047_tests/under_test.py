# -*- coding: utf-8 -*-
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
