# -*- coding: utf-8 -*-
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
