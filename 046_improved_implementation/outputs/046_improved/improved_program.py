# -*- coding: utf-8 -*-
"""Standalone deterministic improved program for step 046 (stdlib only).

Two phases: FIT (seeded stratified split, TF-IDF weighted multinomial naive
Bayes with balanced class prior and grid-searched decision bias) and PREDICT
(per-record weighted log score, temperature-scaled confidence). Run with no
arguments for a single-command reproduction, or with --verify to recompute
and compare the committed prediction hash. This program is the business
artifact of step 046 (the improved method itself).
"""
import argparse
import csv
import hashlib
import io
import json
import math
import random
import re
import sys
import unicodedata
from pathlib import Path

ALGO = "tfidf_weighted_balanced_calibrated_nb"
VERSION = "2.0.0"
STOPWORDS = frozenset({
    "the", "a", "an", "of", "and", "is", "in", "with", "this", "that",
    "to", "for", "on", "as", "it", "be", "are", "by", "from", "at",
    "or", "we", "our", "its",
})
WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


def normalize_text(text, lowercase):
    value = unicodedata.normalize("NFKC", str(text))
    if lowercase:
        value = value.lower()
    return value


def tokenize(text, params):
    value = normalize_text(text, bool(params["lowercase"]))
    words = WORD_RE.findall(value)
    min_len = int(params["min_token_len"])
    drop = bool(params["remove_stopwords"])
    out = []
    for word in words:
        if len(word) < min_len:
            continue
        if drop and word in STOPWORDS:
            continue
        out.append(word)
    return out


def token_counts(tokens):
    counts = {}
    for token in sorted(tokens):
        counts[token] = counts.get(token, 0) + 1
    return counts


def compute_idf(train_samples, params):
    df = {}
    docs = []
    for sample in train_samples:
        toks = tokenize(sample["text"], params)
        docs.append(toks)
        for token in set(toks):
            df[token] = df.get(token, 0) + 1
    n_docs = len(docs)
    idf = {}
    for token in sorted(df):
        raw = math.log((n_docs + 1.0) / (df[token] + 1.0)) + 1.0
        idf[token] = round(raw, 9)
    return idf, df


def tfidf_weighted_counts(tokens, idf):
    counts = token_counts(tokens)
    weights = {}
    for token in sorted(counts):
        if token in idf:
            tf = 1.0 + math.log(counts[token])
            weights[token] = round(tf * float(idf[token]), 9)
    return weights


def balanced_log_prior(labels, class_doc_count, n_train, alpha, mode):
    n_labels = len(labels)
    out = {}
    for label in labels:
        if mode == "balanced":
            out[label] = round(math.log(1.0 / n_labels), 9)
        else:
            value = math.log((class_doc_count[label] + alpha)
                             / (n_train + alpha * n_labels))
            out[label] = round(value, 9)
    return out


def sha256_bytes(payload):
    return hashlib.sha256(payload).hexdigest()


def deterministic_split(samples, params):
    rng = random.Random(int(params["seed"]))
    by_label = {}
    for sample in samples:
        by_label.setdefault(str(sample["label"]), []).append(str(sample["id"]))
    train_ids, test_ids, split_map = [], [], {}
    frac = float(params["train_fraction"])
    for label in sorted(by_label):
        ids = sorted(by_label[label])
        rng.shuffle(ids)
        n_train = int(math.floor(len(ids) * frac))
        if n_train < 1 and len(ids) > 0:
            n_train = 1
        if n_train >= len(ids) and len(ids) > 1:
            n_train = len(ids) - 1
        for index, sid in enumerate(ids):
            if index < n_train:
                train_ids.append(sid)
                split_map[sid] = "train"
            else:
                test_ids.append(sid)
                split_map[sid] = "test"
    return train_ids, test_ids, split_map


def fit_improved_model(train_samples, labels, params):
    alpha = float(params["smoothing_alpha"])
    idf, df = compute_idf(train_samples, params)
    vocab = sorted(idf)
    v_size = len(vocab)
    class_weighted_total = {c: 0.0 for c in labels}
    token_weight = {c: {t: 0.0 for t in vocab} for c in labels}
    class_doc_count = {c: 0 for c in labels}
    for sample in train_samples:
        label = str(sample["label"])
        weights = tfidf_weighted_counts(tokenize(sample["text"], params), idf)
        class_doc_count[label] += 1
        for token, weight in weights.items():
            token_weight[label][token] += weight
            class_weighted_total[label] += weight
    log_prior = balanced_log_prior(labels, class_doc_count, len(train_samples),
                                   alpha, str(params["prior_mode"]))
    log_prob = {}
    for label in labels:
        denom = class_weighted_total[label] + alpha * v_size
        row = {}
        for token in vocab:
            row[token] = round(math.log((token_weight[label][token] + alpha)
                                        / denom), 9)
        log_prob[label] = row
    model = {
        "algorithm": ALGO,
        "version": VERSION,
        "seed": int(params["seed"]),
        "labels": list(labels),
        "vocab": list(vocab),
        "vocab_size": v_size,
        "idf": {t: float(idf[t]) for t in vocab},
        "document_frequency": {t: int(df[t]) for t in vocab},
        "log_prior": dict(log_prior),
        "log_prob": {c: dict(log_prob[c]) for c in labels},
        "class_weighted_total": {c: round(class_weighted_total[c], 9)
                                 for c in labels},
        "class_doc_count": dict(class_doc_count),
        "smoothing_alpha": alpha,
        "prior_mode": str(params["prior_mode"]),
        "feature_weighting": str(params["feature_weighting"]),
        "confidence_temperature": float(params["confidence_temperature"]),
        "calibration_mode": str(params["calibration_mode"]),
        "decision_bias": 0.0,
        "n_train": len(train_samples),
        "n_test": 0,
        "train_ids": [],
        "test_ids": [],
    }
    return model


def score_weighted(model, tokens, label):
    value = float(model["log_prior"][label])
    row = model["log_prob"][label]
    weights = tfidf_weighted_counts(tokens, model["idf"])
    for token in sorted(weights):
        if token in row:
            value += float(weights[token]) * float(row[token])
    return value


def temperature_softmax(log_scores, temperature):
    scaled = {k: float(v) / float(temperature) for k, v in log_scores.items()}
    maximum = max(scaled.values())
    exps = {k: math.exp(scaled[k] - maximum) for k in sorted(scaled)}
    total = sum(exps.values())
    return {k: exps[k] / total for k in sorted(exps)}


def predict_weighted(model, tokens, params):
    labels = sorted(model["labels"])
    log_scores = {c: score_weighted(model, tokens, c) for c in labels}
    if str(params["calibration_mode"]) == "grid_search" and labels:
        log_scores[labels[0]] = log_scores[labels[0]] + float(model["decision_bias"])
    tie_break = str(params["tie_break"])
    if tie_break == "prior":
        best = max(labels, key=lambda c: (log_scores[c], model["log_prior"][c]))
    else:
        best = max(labels, key=lambda c: log_scores[c])
    probs = temperature_softmax(log_scores,
                                float(params["confidence_temperature"]))
    score = round(probs[best], 9)
    ranked = sorted(log_scores.values(), reverse=True)
    margin = round(ranked[0] - ranked[1], 9) if len(ranked) > 1 else 0.0
    rounded_log = {c: round(log_scores[c], 9) for c in labels}
    return best, score, margin, rounded_log


def calibrate_threshold(model, train_samples, params, labels):
    lo = float(params["grid_min"])
    hi = float(params["grid_max"])
    step = float(params["grid_step"])
    n_steps = int(round((hi - lo) / step))
    candidates = [round(lo + i * step, 9) for i in range(n_steps + 1)]
    best_bias = 0.0
    best_correct = -1
    per_candidate = []
    for bias in candidates:
        model["decision_bias"] = bias
        correct = 0
        for sample in train_samples:
            toks = tokenize(sample["text"], params)
            predicted, _, _, _ = predict_weighted(model, toks, params)
            if predicted == str(sample["label"]):
                correct += 1
        per_candidate.append({"bias": bias, "train_correct": correct})
        better = (
            correct > best_correct
            or (correct == best_correct and abs(bias) < abs(best_bias))
            or (correct == best_correct and abs(bias) == abs(best_bias)
                and bias < best_bias)
        )
        if better:
            best_correct = correct
            best_bias = bias
    model["decision_bias"] = best_bias
    return {
        "decision_bias": best_bias,
        "n_candidates": len(candidates),
        "train_correct_at_best": best_correct,
        "grid_min": lo, "grid_max": hi, "grid_step": step,
        "per_candidate": per_candidate,
    }


def compute(samples, params):
    labels = sorted(str(x) for x in params["labels"])
    train_ids, test_ids, split_map = deterministic_split(samples, params)
    train_set = set(train_ids)
    train_samples = [s for s in samples if str(s["id"]) in train_set]
    model = fit_improved_model(train_samples, labels, params)
    calibration = calibrate_threshold(model, train_samples, params, labels)
    model["train_ids"] = sorted(train_ids)
    model["test_ids"] = sorted(test_ids)
    model["n_test"] = len(test_ids)
    records = []
    for sample in samples:
        toks = tokenize(sample["text"], params)
        predicted, score, margin, log_scores = predict_weighted(model, toks, params)
        expected = str(sample["label"])
        rec = {
            "id": str(sample["id"]),
            "expected": expected,
            "predicted": predicted,
            "correct": predicted == expected,
            "score": score,
            "confidence": score,
            "margin": margin,
            "log_scores": log_scores,
            "tokens": list(toks),
            "split": split_map.get(str(sample["id"]), "test"),
        }
        records.append(rec)
    n_correct = sum(1 for r in records if r["correct"])
    summary = {
        "n_samples": len(records),
        "n_correct": n_correct,
        "correct_rate": round(n_correct / len(records), 9) if records else 0.0,
        "n_train": len(train_ids),
        "n_test": len(test_ids),
    }
    result = {
        "algorithm": ALGO,
        "version": VERSION,
        "seed": int(params["seed"]),
        "params": dict(params),
        "records": records,
        "summary": summary,
        "calibration": calibration,
        "model_stat": {
            "vocab_size": model["vocab_size"],
            "decision_bias": model["decision_bias"],
            "prior_mode": model["prior_mode"],
            "feature_weighting": model["feature_weighting"],
            "confidence_temperature": model["confidence_temperature"],
        },
    }
    return result, model


def serialize(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2)
            + "\n").encode("utf-8")


def render_csv(records):
    buf = io.StringIO(newline="")
    cols = ["id", "expected", "predicted", "correct", "score", "confidence",
            "margin", "split"]
    writer = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    writer.writeheader()
    for rec in records:
        writer.writerow({
            "id": rec["id"], "expected": rec["expected"],
            "predicted": rec["predicted"], "correct": int(rec["correct"]),
            "score": rec["score"], "confidence": rec["confidence"],
            "margin": rec["margin"], "split": rec["split"],
        })
    return buf.getvalue()


def render_jsonl(records):
    lines = [json.dumps(rec, ensure_ascii=False, sort_keys=True)
             for rec in records]
    return "\n".join(lines) + ("\n" if lines else "")


def render_md(result):
    lines = []
    lines.append("# Improved predictions")
    lines.append("")
    lines.append("Two-phase TF-IDF weighted calibrated program; synthetic self-test material only.")
    lines.append("")
    lines.append("| id | expected | predicted | correct | score | confidence | margin | split |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for rec in result["records"]:
        lines.append("| {id} | {expected} | {predicted} | {correct} | "
                     "{score} | {confidence} | {margin} | {split} |".format(**rec))
    lines.append("")
    s = result["summary"]
    lines.append("Records: {n_samples}; correct: {n_correct}; rate: {correct_rate}.".format(**s))
    return "\n".join(lines) + "\n"


def fingerprint_of(model, result):
    params_hash = sha256_bytes(
        json.dumps(result["params"], ensure_ascii=False,
                   sort_keys=True).encode("utf-8"))
    model_hash = sha256_bytes(serialize(model))
    pred_hash = sha256_bytes(serialize(result))
    fp = {
        "algorithm": ALGO,
        "version": VERSION,
        "seed": result["seed"],
        "params_sha256": params_hash,
        "model_sha256": model_hash,
        "predictions_sha256": pred_hash,
    }
    return fp


def write_all(out_dir, result, model):
    (out_dir / "improved_predictions.json").write_bytes(serialize(result))
    (out_dir / "improved_model.json").write_bytes(serialize(model))
    (out_dir / "improved_predictions.csv").write_text(
        render_csv(result["records"]), encoding="utf-8")
    (out_dir / "improved_predictions.jsonl").write_text(
        render_jsonl(result["records"]), encoding="utf-8")
    (out_dir / "improved_predictions.md").write_text(
        render_md(result), encoding="utf-8")
    (out_dir / "improved_version_fingerprint.json").write_bytes(
        serialize(fingerprint_of(model, result)))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="step 046 standalone improved program")
    here = Path(__file__).resolve().parent
    parser.add_argument("--input", default=str(here / "improved_samples.json"))
    parser.add_argument("--params", default=str(here / "improved_params.json"))
    parser.add_argument("--output-dir", default=str(here))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args(argv)
    samples_payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    params = json.loads(Path(args.params).read_text(encoding="utf-8"))
    samples = samples_payload["samples"]
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result, model = compute(samples, params)
    pred_bytes = serialize(result)
    if args.verify:
        committed = (out_dir / "improved_predictions.json").read_bytes()
        ok = committed == pred_bytes
        report = {
            "verify": ok,
            "sha256": sha256_bytes(pred_bytes),
            "bytes": len(pred_bytes),
        }
        sys.stdout.write(json.dumps(report, sort_keys=True) + "\n")
        return 0 if ok else 3
    write_all(out_dir, result, model)
    summary_line = {
        "written": True,
        "sha256": sha256_bytes(pred_bytes),
        "records": len(result["records"]),
    }
    sys.stdout.write(json.dumps(summary_line, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
