# -*- coding: utf-8 -*-
"""Standalone deterministic baseline for step 044 (stdlib only).

Two phases: FIT (seeded stratified split + word-frequency multinomial
naive Bayes with Laplace smoothing) and PREDICT (per-record log score,
softmax confidence). Run with no arguments for a single-command reproduction,
or with --verify to recompute and compare the committed prediction hash.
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

ALGO = "multinomial_naive_bayes_wordfreq"
VERSION = "1.0.0"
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
    for token in tokens:
        counts[token] = counts.get(token, 0) + 1
    return counts


def sha256_bytes(payload):
    return hashlib.sha256(payload).hexdigest()


def deterministic_split(samples, params):
    rng = random.Random(int(params["seed"]))
    by_label = {}
    for sample in samples:
        by_label.setdefault(str(sample["label"]), []).append(str(sample["id"]))
    train_ids = []
    test_ids = []
    split_map = {}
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


def build_vocabulary(train_samples, params):
    freq = {}
    for sample in train_samples:
        for token in tokenize(sample["text"], params):
            freq[token] = freq.get(token, 0) + 1
    vocab = sorted(freq)
    limit = int(params["max_features"])
    if 0 < limit < len(vocab):
        ranked = sorted(vocab, key=lambda t: (-freq[t], t))
        vocab = sorted(ranked[:limit])
    return vocab


def fit_model(train_samples, labels, params):
    alpha = float(params["smoothing_alpha"])
    vocab = build_vocabulary(train_samples, params)
    vset = set(vocab)
    class_doc_count = {c: 0 for c in labels}
    class_token_total = {c: 0 for c in labels}
    token_count = {c: {t: 0 for t in vocab} for c in labels}
    for sample in train_samples:
        label = str(sample["label"])
        toks = [t for t in tokenize(sample["text"], params) if t in vset]
        class_doc_count[label] += 1
        class_token_total[label] += len(toks)
        for token, count in token_counts(toks).items():
            token_count[label][token] += count
    n_train = len(train_samples)
    n_labels = len(labels)
    v_size = len(vocab)
    log_prior = {}
    log_prob = {}
    for label in labels:
        log_prior[label] = math.log(
            (class_doc_count[label] + alpha) / (n_train + alpha * n_labels))
        denom = class_token_total[label] + alpha * v_size
        row = {}
        for token in vocab:
            row[token] = math.log((token_count[label][token] + alpha) / denom)
        log_prob[label] = row
    model = {
        "algorithm": ALGO,
        "version": VERSION,
        "seed": int(params["seed"]),
        "labels": list(labels),
        "vocab": list(vocab),
        "log_prior": log_prior,
        "log_prob": log_prob,
        "class_doc_count": class_doc_count,
        "class_token_total": class_token_total,
        "n_train": n_train,
        "n_test": 0,
        "train_ids": [],
        "test_ids": [],
        "smoothing_alpha": alpha,
        "vocab_size": v_size,
    }
    return model


def score_tokens(model, tokens, label):
    value = model["log_prior"][label]
    row = model["log_prob"][label]
    for token, count in sorted(token_counts(tokens).items()):
        if token in row:
            value += count * row[token]
    return value


def softmax(log_scores):
    maximum = max(log_scores.values())
    exps = {}
    for key in sorted(log_scores):
        exps[key] = math.exp(log_scores[key] - maximum)
    total = sum(exps.values())
    probs = {}
    for key in sorted(exps):
        probs[key] = exps[key] / total
    return probs


def predict_tokens(model, tokens, tie_break):
    labels = sorted(model["labels"])
    log_scores = {c: score_tokens(model, tokens, c) for c in labels}
    if tie_break == "prior":
        best = max(labels, key=lambda c: (log_scores[c], model["log_prior"][c]))
    else:
        best = max(labels, key=lambda c: log_scores[c])
    probs = softmax(log_scores)
    score = round(probs[best], 9)
    ranked = sorted(log_scores.values(), reverse=True)
    margin = round(ranked[0] - ranked[1], 9) if len(ranked) > 1 else 0.0
    rounded_log = {c: round(log_scores[c], 9) for c in labels}
    return best, score, margin, rounded_log


def compute(samples, params):
    labels = sorted(params["labels"])
    train_ids, test_ids, split_map = deterministic_split(samples, params)
    train_set = set(train_ids)
    train_samples = [s for s in samples if str(s["id"]) in train_set]
    model = fit_model(train_samples, labels, params)
    model["train_ids"] = sorted(train_ids)
    model["test_ids"] = sorted(test_ids)
    model["n_test"] = len(test_ids)
    records = []
    for sample in samples:
        toks = tokenize(sample["text"], params)
        predicted, score, margin, log_scores = predict_tokens(
            model, toks, str(params["tie_break"]))
        expected = str(sample["label"])
        rec = {
            "id": str(sample["id"]),
            "expected": expected,
            "predicted": predicted,
            "correct": predicted == expected,
            "score": score,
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
    }
    return result, model


def serialize(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2)
            + "\n").encode("utf-8")


def render_csv(records):
    buf = io.StringIO(newline="")
    cols = ["id", "expected", "predicted", "correct", "score", "margin", "split"]
    writer = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    writer.writeheader()
    for rec in records:
        writer.writerow({
            "id": rec["id"],
            "expected": rec["expected"],
            "predicted": rec["predicted"],
            "correct": int(rec["correct"]),
            "score": rec["score"],
            "margin": rec["margin"],
            "split": rec["split"],
        })
    return buf.getvalue()


def render_jsonl(records):
    lines = [json.dumps(rec, ensure_ascii=False, sort_keys=True)
             for rec in records]
    return "\n".join(lines) + ("\n" if lines else "")


def render_md(result):
    lines = []
    lines.append("# Baseline predictions")
    lines.append("")
    lines.append("Deterministic word-frequency baseline; synthetic self-test material only.")
    lines.append("")
    lines.append("| id | expected | predicted | correct | score | margin | split |")
    lines.append("|---|---|---|---|---|---|---|")
    for rec in result["records"]:
        lines.append("| {id} | {expected} | {predicted} | {correct} | "
                     "{score} | {margin} | {split} |".format(**rec))
    lines.append("")
    s = result["summary"]
    lines.append("Records: {n_samples}; correct: {n_correct}; rate: {correct_rate}.".format(**s))
    return "\n".join(lines) + "\n"


def fingerprint(model, result, code_path):
    code_hash = sha256_bytes(Path(code_path).read_bytes())
    params_hash = sha256_bytes(
        json.dumps(result["params"], ensure_ascii=False,
                   sort_keys=True).encode("utf-8"))
    model_hash = sha256_bytes(serialize(model))
    pred_hash = sha256_bytes(serialize(result))
    fp = {
        "algorithm": ALGO,
        "version": VERSION,
        "seed": result["seed"],
        "code_sha256": code_hash,
        "params_sha256": params_hash,
        "model_sha256": model_hash,
        "predictions_sha256": pred_hash,
    }
    return fp


def write_all(out_dir, result, model, code_path):
    (out_dir / "predictions.json").write_bytes(serialize(result))
    (out_dir / "model.json").write_bytes(serialize(model))
    (out_dir / "predictions.csv").write_text(
        render_csv(result["records"]), encoding="utf-8")
    (out_dir / "predictions.jsonl").write_text(
        render_jsonl(result["records"]), encoding="utf-8")
    (out_dir / "predictions.md").write_text(
        render_md(result), encoding="utf-8")
    (out_dir / "version_fingerprint.json").write_bytes(
        serialize(fingerprint(model, result, code_path)))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="step 044 standalone baseline program")
    here = Path(__file__).resolve().parent
    parser.add_argument("--input", default=str(here / "samples.json"))
    parser.add_argument("--params", default=str(here / "params.json"))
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
        committed = (out_dir / "predictions.json").read_bytes()
        ok = committed == pred_bytes
        report = {
            "verify": ok,
            "sha256": sha256_bytes(pred_bytes),
            "bytes": len(pred_bytes),
        }
        sys.stdout.write(json.dumps(report, sort_keys=True) + "\n")
        return 0 if ok else 3
    code_path = str(Path(__file__).resolve())
    write_all(out_dir, result, model, code_path)
    summary_line = {
        "written": True,
        "sha256": sha256_bytes(pred_bytes),
        "records": len(result["records"]),
    }
    sys.stdout.write(json.dumps(summary_line, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
