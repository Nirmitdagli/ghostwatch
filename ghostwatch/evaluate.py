"""Precision / recall of ghostwatch flags (score >= STALE by default) against hand labels.

Labels CSV: url,label  (label 'ghost' or 'stale' = positive, anything else = negative)
"""
import csv

from .signals import STALE

POSITIVE = {"ghost", "stale", "evergreen"}


def evaluate(scored_by_board, labels, threshold=STALE):
    by_url = {s["job"].get("url"): s for scored in scored_by_board.values() for s in scored.values()}
    tp = fp = fn = tn = 0
    missing = 0
    for url, label in labels.items():
        s = by_url.get(url)
        if s is None:
            missing += 1
            continue
        pred, actual = s["score"] >= threshold, label.strip().lower() in POSITIVE
        tp += pred and actual
        fp += pred and not actual
        fn += (not pred) and actual
        tn += (not pred) and (not actual)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": round(prec, 2),
            "recall": round(rec, 2), "unmatched_labels": missing}


def read_labels(path):
    with open(path, newline="", encoding="utf-8") as f:
        return {r["url"]: r["label"] for r in csv.DictReader(f)}
