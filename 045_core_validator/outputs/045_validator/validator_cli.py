# -*- coding: utf-8 -*-
"""Standalone validation program for the 045_validator directory.

This script reads rules.json and cases.json from its own directory, applies a
rule set to every case, records each verdict, and writes JSON / CSV / JSONL /
Markdown results plus a version fingerprint. It depends only on the Python
standard library and does not import any generator-side module.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from pathlib import Path


class ValidationError(Exception):
    """Raised when a record violates at least one error-level rule."""

    def __init__(self, violations):
        self.violations = list(violations)
        super().__init__("validation rejected: %d error-level violation(s)"
                         % len(self.violations))


def sha256_bytes(payload):
    return hashlib.sha256(payload).hexdigest()


def canonical_bytes(obj):
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)
    return text.encode("utf-8")


def stringify(value):
    if value is None:
        return "<none>"
    if isinstance(value, (dict, list)):
        return canonical_bytes(value).decode("utf-8")
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def type_matches(value, type_name):
    if type_name == "none":
        return value is None
    if type_name == "str":
        return isinstance(value, str)
    if type_name == "bool":
        return isinstance(value, bool)
    if type_name == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if type_name == "float":
        return isinstance(value, float)
    if type_name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if type_name == "list":
        return isinstance(value, list)
    if type_name == "dict":
        return isinstance(value, dict)
    return False


def coerce_number(value):
    if isinstance(value, bool):
        raise ValueError("bool is not numeric")
    if isinstance(value, (int, float)):
        return float(value)
    raise ValueError("value is not numeric")


def make_violation(rule, actual):
    return {
        "rule_id": rule.get("rule_id", ""),
        "field": rule.get("field", ""),
        "constraint": rule.get("constraint", ""),
        "severity": rule.get("severity", "error"),
        "message": rule.get("message", ""),
        "actual": stringify(actual),
    }


def check_required(record, rule, context):
    name = rule.get("field", "")
    if name not in record:
        return make_violation(rule, "<missing>")
    value = record[name]
    if value is None or (isinstance(value, str) and value == ""):
        return make_violation(rule, value)
    return None


def check_type(record, rule, context):
    value = record.get(rule.get("field", ""))
    wanted = str(rule.get("params", {}).get("type", "str"))
    if type_matches(value, wanted):
        return None
    return make_violation(rule, value)


def check_range(record, rule, context):
    value = record.get(rule.get("field", ""))
    try:
        number = coerce_number(value)
    except ValueError:
        return None
    params = rule.get("params", {})
    low = float(params["min"])
    high = float(params["max"])
    if number < low or number > high:
        return make_violation(rule, value)
    return None


def check_enum(record, rule, context):
    value = record.get(rule.get("field", ""))
    allowed = [str(x) for x in rule.get("params", {}).get("allowed", [])]
    if str(value) in allowed:
        return None
    return make_violation(rule, value)


def check_regex(record, rule, context):
    value = record.get(rule.get("field", ""))
    if not isinstance(value, str):
        return None
    pattern = str(rule.get("params", {}).get("pattern", ""))
    try:
        matched = re.fullmatch(pattern, value) is not None
    except re.error:
        return make_violation(rule, value)
    if matched:
        return None
    return make_violation(rule, value)


def check_unique(record, rule, context):
    value = record.get(rule.get("field", ""))
    raw = context.get("known_ids", [])
    known = {str(x) for x in raw} if isinstance(raw, (list, tuple)) else set()
    if str(value) in known:
        return make_violation(rule, value)
    return None


def check_reference(record, rule, context):
    value = record.get(rule.get("field", ""))
    pool_key = str(rule.get("params", {}).get("ref_pool", "valid_refs"))
    raw = context.get(pool_key, [])
    pool = {str(x) for x in raw} if isinstance(raw, (list, tuple)) else set()
    if str(value) in pool:
        return None
    return make_violation(rule, value)


CHECKERS = {
    "required": check_required,
    "type": check_type,
    "range": check_range,
    "enum": check_enum,
    "regex": check_regex,
    "unique": check_unique,
    "reference": check_reference,
}


def apply_rule(record, rule, context):
    constraint = rule.get("constraint", "")
    fn = CHECKERS.get(constraint)
    if fn is None:
        return None
    if constraint != "required" and rule.get("field", "") not in record:
        return None
    return fn(record, rule, context)


def evaluate_record(record, rules, context):
    hits = []
    for rule in rules:
        hit = apply_rule(record, rule, context)
        if hit is not None:
            hits.append(hit)
    return hits


def strict_validate(record, rules, context):
    hits = evaluate_record(record, rules, context)
    errors = [v for v in hits if v.get("severity") == "error"]
    if errors:
        raise ValidationError(errors)
    return hits


def evaluate_case(case, rules):
    record = case.get("record", {})
    context = case.get("context", {})
    hits = evaluate_record(record, rules, context)
    errors = [v for v in hits if v.get("severity") == "error"]
    passed = not errors
    hit_rules = sorted({v.get("rule_id", "") for v in hits})
    detail = ("error-level violations: %d; hit rules: %s"
              % (len(errors), ",".join(hit_rules) if hit_rules else "none"))
    return {
        "case_id": case.get("case_id", ""),
        "category": case.get("category", ""),
        "expected": case.get("expected", ""),
        "passed": bool(passed),
        "hit_rules": hit_rules,
        "violations": hits,
        "detail": detail,
    }


def compute_metrics(records):
    errors = [r for r in records if r.get("expected") == "error"]
    correct = [r for r in records if r.get("expected") == "pass"]
    detected = [r for r in errors if not r.get("passed")]
    missed = [r for r in errors if r.get("passed")]
    false_pos = [r for r in correct if not r.get("passed")]
    detection_rate = len(detected) / len(errors) if errors else 0.0
    false_positive_rate = (len(false_pos) / len(correct)
                           if correct else 0.0)
    payload = {
        "n_total": len(records),
        "n_errors_expected": len(errors),
        "n_correct_expected": len(correct),
        "n_detected": len(detected),
        "n_missed": len(missed),
        "n_false_positive": len(false_pos),
        "detection_rate": detection_rate,
        "false_positive_rate": false_positive_rate,
        "missed_ids": [r.get("case_id", "") for r in missed],
        "false_positive_ids": [r.get("case_id", "") for r in false_pos],
        "passed": (len(errors) > 0 and len(correct) > 0
                   and not missed and not false_pos
                   and abs(detection_rate - 1.0) <= 1e-12
                   and abs(false_positive_rate) <= 1e-12),
    }
    return payload


def render_results_json(records, metrics, rules_payload):
    return {
        "ruleset_version": rules_payload.get("version", ""),
        "engine_version": rules_payload.get("engine", ""),
        "content_fingerprint": rules_payload.get("content_fingerprint", ""),
        "metrics": metrics,
        "records": records,
    }


def render_csv_text(records):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["case_id", "category", "expected", "passed",
                     "hit_rules", "n_violations", "detail"])
    for rec in records:
        writer.writerow([
            rec.get("case_id", ""),
            rec.get("category", ""),
            rec.get("expected", ""),
            int(bool(rec.get("passed"))),
            "|".join(rec.get("hit_rules", [])),
            len(rec.get("violations", [])),
            rec.get("detail", ""),
        ])
    return buffer.getvalue()


def render_jsonl_text(records):
    lines = []
    for rec in records:
        lines.append(json.dumps(rec, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False))
    return "\n".join(lines) + ("\n" if lines else "")


def render_md_text(records, metrics):
    lines = [
        "# Validation results",
        "",
        "Detection rate: %.6f; false-positive rate: %.6f; "
        "missed: %d; false positives: %d."
        % (metrics.get("detection_rate", 0.0),
           metrics.get("false_positive_rate", 0.0),
           metrics.get("n_missed", 0), metrics.get("n_false_positive", 0)),
        "",
        "| case_id | expected | passed | hit_rules | detail |",
        "|---|---|---|---|---|",
    ]
    for rec in records:
        lines.append("| %s | %s | %s | %s | %s |"
                     % (rec.get("case_id", ""), rec.get("expected", ""),
                        "yes" if rec.get("passed") else "no",
                        ",".join(rec.get("hit_rules", [])) or "none",
                        rec.get("detail", "").replace("|", "\\|")))
    return "\n".join(lines) + "\n"


def write_text(path, text):
    path.write_text(text, encoding="utf-8")


def write_json(path, obj):
    payload = json.dumps(obj, ensure_ascii=False, indent=2,
                         sort_keys=True) + "\n"
    write_text(path, payload)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run_strict(error_cases, rules, out_dir):
    raised_count = 0
    not_raised = []
    for case in error_cases:
        try:
            strict_validate(case.get("record", {}), rules,
                            case.get("context", {}))
        except ValidationError:
            raised_count += 1
        else:
            not_raised.append(case.get("case_id", ""))
    payload = {
        "mode": "raise_on_error",
        "error_cases": len(error_cases),
        "raised_count": raised_count,
        "not_raised": not_raised,
        "all_raised": (raised_count == len(error_cases)
                       and not not_raised),
    }
    write_json(out_dir / "strict_report.json", payload)
    sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
    return 0 if payload["all_raised"] else 4


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Standalone validator: apply rules.json to cases.json")
    parser.add_argument("--self-check", action="store_true",
                        help="verify detection rate and false-positive rate")
    parser.add_argument("--raise-on-error", action="store_true",
                        help="assert every error case really raises")
    parser.add_argument("--output-dir", default="",
                        help="write products into this directory")
    args = parser.parse_args(argv)

    here = Path(__file__).resolve().parent
    out_dir = (Path(args.output_dir).resolve() if args.output_dir else here)
    out_dir.mkdir(parents=True, exist_ok=True)

    rules_payload = load_json(here / "rules.json")
    cases_payload = load_json(here / "cases.json")
    rules = rules_payload.get("rules", [])
    error_cases = cases_payload.get("error_cases", [])
    correct_cases = cases_payload.get("correct_cases", [])

    computed_fp = sha256_bytes(canonical_bytes(rules))
    if rules_payload.get("content_fingerprint") != computed_fp:
        sys.stderr.write("ruleset content fingerprint mismatch\n")
        return 5

    if args.raise_on_error:
        return run_strict(error_cases, rules, out_dir)

    all_cases = list(error_cases) + list(correct_cases)
    records = [evaluate_case(case, rules) for case in all_cases]
    metrics = compute_metrics(records)

    results_path = out_dir / "validation_results.json"
    write_json(results_path, render_results_json(records, metrics,
                                                 rules_payload))
    write_text(out_dir / "validation_results.csv", render_csv_text(records))
    write_text(out_dir / "validation_results.jsonl",
               render_jsonl_text(records))
    write_text(out_dir / "validation_results.md",
               render_md_text(records, metrics))

    results_bytes = results_path.read_bytes()
    fingerprint = {
        "ruleset_version": rules_payload.get("version", ""),
        "engine_version": rules_payload.get("engine", ""),
        "ruleset_sha256": computed_fp,
        "cli_code_sha256": sha256_bytes(Path(__file__).read_bytes()),
        "cases_sha256": sha256_bytes((here / "cases.json").read_bytes()),
        "results_sha256": sha256_bytes(results_bytes),
    }
    write_json(out_dir / "version_fingerprint.json", fingerprint)
    write_json(out_dir / "run_summary.json", metrics)

    sys.stdout.write(json.dumps({
        "records": len(records),
        "detection_rate": metrics["detection_rate"],
        "false_positive_rate": metrics["false_positive_rate"],
        "n_missed": metrics["n_missed"],
        "n_false_positive": metrics["n_false_positive"],
        "self_check_ok": metrics["passed"],
    }, sort_keys=True) + "\n")
    if args.self_check and not metrics["passed"]:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
