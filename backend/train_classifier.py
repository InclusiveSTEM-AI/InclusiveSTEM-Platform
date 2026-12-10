"""Train and evaluate the optional XGBoost content classifier.

The project has NO real labelled dataset. This script therefore refuses to
pretend otherwise:
  * By default it trains only when you supply --data with real labels.
  * --synthetic uses make_synthetic_classifier_data.py and always marks the
    result NON-production-ready. It is for testing the pipeline only.
  * A production model must be explicitly marked with --mark-production-ready,
    have all classes sufficiently represented, and use group-aware splits.

Examples:
    python make_synthetic_classifier_data.py
    python train_classifier.py --data data/classifier/synthetic_demo.csv --synthetic

    python train_classifier.py --data data/classifier/labeled_elements.csv --mark-production-ready

Reports per-class precision/recall/F1, confusion matrix, and the existing
rule-based baseline on the same held-out groups.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import content_classifier
from content_classifier import ALLOWED_LABELS, FEATURE_NAMES, extract_features
import pipeline
from make_synthetic_classifier_data import generate as generate_synthetic

BACKEND = Path(__file__).resolve().parent
PROJECT = BACKEND.parent


def load_csv(path: Path) -> list[dict]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise SystemExit(f"No rows found in {path}")
    missing = {"source_text", "content_type"} - set(rows[0])
    if missing:
        raise SystemExit(f"{path} is missing required columns: {', '.join(sorted(missing))}")
    return rows


def prepare(rows: list[dict], min_class_samples: int) -> tuple[list[dict], Counter, list[str], list[str]]:
    counts = Counter()
    clean = []
    invalid = []
    for index, row in enumerate(rows, 2):
        label = (row.get("content_type") or "").strip().lower()
        source = row.get("source_text") or ""
        if label not in ALLOWED_LABELS:
            invalid.append(f"row {index}: unknown label '{label}'")
            continue
        if not source.strip():
            invalid.append(f"row {index}: empty source_text")
            continue
        meta = {name: row.get(name) for name in (
            "aspect_ratio", "block_area", "image_count", "drawing_count",
            "line_drawing_count", "image_coverage",
        )}
        features = extract_features(source, meta)
        clean.append({
            "source_text": source,
            "label": label,
            "group": (row.get("document_id") or row.get("group") or "").strip(),
            "synthetic": str(row.get("synthetic", "")).lower() in ("1", "true", "yes"),
            "features": features,
            "row_number": index,
        })
        counts[label] += 1
    insufficient = [label for label in ALLOWED_LABELS if 0 < counts[label] < min_class_samples]
    missing = [label for label in ALLOWED_LABELS if counts[label] == 0]
    warnings = []
    if insufficient:
        warnings.append(
            "Classes with fewer than the minimum number of examples: "
            + ", ".join(f"{label} ({counts[label]})" for label in insufficient)
        )
    if missing:
        warnings.append("Classes with no examples: " + ", ".join(missing))
    if invalid:
        warnings.append(f"{len(invalid)} invalid row(s) were skipped.")
    return clean, counts, warnings, invalid


def _stratified_group_split(rows: list[dict], classes: list[str], seed: int):
    """Group-aware 70/15/15 split. Returns (train, val, test, strategy)."""
    from sklearn.model_selection import GroupShuffleSplit

    if len(rows) < 6:
        raise SystemExit(
            "The dataset is too small to split: at least 6 usable rows are needed for a "
            "train/validation/test split. Collect more labelled blocks before training."
        )
    groups = [row["group"] for row in rows]
    if any(not group for group in groups) or len(set(groups)) < 3:
        from sklearn.model_selection import train_test_split
        train, temp = train_test_split(rows, test_size=0.3, random_state=seed, stratify=[r["label"] for r in rows])
        val, test = train_test_split(temp, test_size=0.5, random_state=seed, stratify=[r["label"] for r in temp])
        return train, val, test, "row-wise stratified (document/group ids unavailable: possible leakage risk)"
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=seed)
    train_idx, temp_idx = next(splitter.split(rows, groups=groups))
    train = [rows[i] for i in train_idx]
    temp = [rows[i] for i in temp_idx]
    temp_groups = [row["group"] for row in temp]
    if len(temp) < 2:
        raise SystemExit(
            "The dataset is too small to split: the held-out part needs at least 2 rows. "
            "Collect more labelled blocks before training."
        )
    splitter2 = GroupShuffleSplit(n_splits=1, test_size=0.5, random_state=seed + 1)
    val_idx, test_idx = next(splitter2.split(temp, groups=temp_groups))
    val = [temp[i] for i in val_idx]
    test = [temp[i] for i in test_idx]
    return train, val, test, "group-aware (document ids kept in one split)"


def evaluate(y_true, y_pred, classes: list[str], label_names: list[str]) -> dict:
    from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
    labels = list(range(len(classes)))
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, zero_division=0
    )
    macro = precision_recall_fscore_support(y_true, y_pred, labels=labels, average="macro", zero_division=0)
    accuracy = sum(1 for a, b in zip(y_true, y_pred) if a == b) / len(y_true) if y_true else 0.0
    matrix = confusion_matrix(y_true, y_pred, labels=labels).tolist()
    per_class = {}
    for i, name in enumerate(classes):
        per_class[name] = {
            "precision": round(float(precision[i]), 4),
            "recall": round(float(recall[i]), 4),
            "f1": round(float(f1[i]), 4),
            "support": int(support[i]),
        }
    return {
        "accuracy": round(float(accuracy), 4),
        "macro_precision": round(float(macro[0]), 4),
        "macro_recall": round(float(macro[1]), 4),
        "macro_f1": round(float(macro[2]), 4),
        "per_class": per_class,
        "confusion_matrix": matrix,
        "confusion_matrix_labels": classes,
        "confusion_matrix_note": "Rows are true labels and columns are predicted labels, in the listed order.",
    }


def main():
    parser = argparse.ArgumentParser(description="Train an optional XGBoost content classifier.")
    parser.add_argument("--data", help="CSV with source_text, content_type and ideally document_id columns.")
    parser.add_argument("--synthetic", action="store_true", help="Use the clearly labelled synthetic generator (demo only).")
    parser.add_argument("--rows-per-class", type=int, default=50, help="Synthetic rows per class.")
    parser.add_argument("--min-class-samples", type=int, default=5)
    parser.add_argument("--output-dir", help="Defaults to backend/models for real data or backend/models/demo for synthetic.")
    parser.add_argument("--mark-production-ready", action="store_true", help="Allow runtime use after a real-data training run.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rounds", type=int, default=300)
    args = parser.parse_args()

    if not args.data and not args.synthetic:
        raise SystemExit(
            "No labelled dataset is bundled with this project. Supply --data real_labels.csv, "
            "or run with --synthetic to test the pipeline (the result will NOT be production-ready)."
        )
    if args.synthetic and args.data:
        raise SystemExit("Choose either --synthetic or --data, not both.")

    if args.synthetic:
        rows, _ = generate_synthetic(args.rows_per_class, args.seed)
        training_kind = "synthetic"
        print("WARNING: using SYNTHETIC template data. Metrics below do NOT demonstrate real-world performance.")
    else:
        rows = load_csv(Path(args.data))
        training_kind = "real"

    clean, counts, warnings, invalid = prepare(rows, args.min_class_samples)
    if not clean:
        raise SystemExit("No usable rows after validation.")
    classes = [label for label in ALLOWED_LABELS if counts[label] > 0]
    if len(classes) < 2:
        raise SystemExit("At least two classes with data are required to train a classifier.")
    class_index = {label: index for index, label in enumerate(classes)}
    clean = [row for row in clean if row["label"] in class_index]
    synthetic_row = any(row["synthetic"] for row in clean)

    try:
        import xgboost as xgb  # noqa: F401
    except ImportError:
        raise SystemExit("xgboost is not installed. Run: pip install -r requirements.txt")

    train, val, test, split_strategy = _stratified_group_split(clean, classes, args.seed)
    if not train or not test:
        raise SystemExit("The dataset is too small for a train/test split.")
    if any(not row["group"] for row in clean):
        warnings.append("Some rows had no document/group id; the split fell back to row-wise and may leak near-duplicates.")
    missing_from_train = [label for label in classes if label not in {row["label"] for row in train}]
    if missing_from_train:
        warnings.append("These classes have no training examples after the group split: " + ", ".join(missing_from_train))
    missing_from_test = [label for label in classes if label not in {row["label"] for row in test}]
    if missing_from_test:
        warnings.append("These classes have no test examples after the group split; their test metrics have zero support: " + ", ".join(missing_from_test))

    feature_names = FEATURE_NAMES
    X_train = [content_classifier.vector(row["features"], feature_names) for row in train]
    y_train = [class_index[row["label"]] for row in train]
    X_val = [content_classifier.vector(row["features"], feature_names) for row in val]
    y_val = [class_index[row["label"]] for row in val]
    X_test = [content_classifier.vector(row["features"], feature_names) for row in test]
    y_test = [class_index[row["label"]] for row in test]

    dtrain = xgb.DMatrix(X_train, label=y_train, feature_names=feature_names)
    dval = xgb.DMatrix(X_val, label=y_val, feature_names=feature_names) if val else None
    dtest = xgb.DMatrix(X_test, feature_names=feature_names)
    params = {
        "objective": "multi:softprob",
        "num_class": len(classes),
        "max_depth": 4,
        "eta": 0.1,
        "subsample": 0.9,
        "colsample_bytree": 0.9,
        "min_child_weight": 1,
        "eval_metric": "mlogloss",
        "seed": args.seed,
        "nthread": 2,
    }
    evals = [(dtrain, "train")] + ([(dval, "validation")] if dval else [])
    booster = xgb.train(
        params, dtrain, num_boost_round=args.rounds, evals=evals,
        early_stopping_rounds=30 if dval else None, verbose_eval=False,
    )
    raw = booster.predict(dtest)
    pred = [max(range(len(row)), key=lambda i: row[i]) for row in raw]
    scores = [float(max(row)) for row in raw]
    ml_metrics = evaluate(y_test, pred, classes, classes)

    baseline_pred = [class_index.get(pipeline.classify(row["source_text"]), class_index["text"]) for row in test]
    baseline_metrics = evaluate(y_test, baseline_pred, classes, classes)
    delta = round(ml_metrics["macro_f1"] - baseline_metrics["macro_f1"], 4)
    if delta > 0.02:
        conclusion = "XGBoost had a higher macro F1 than the rule baseline on this held-out set. This does not establish real-world superiority."
    elif delta < -0.02:
        conclusion = "The rule baseline had a higher macro F1 than XGBoost on this held-out set. Do not claim XGBoost is better."
    else:
        conclusion = "XGBoost and the rule baseline were within 0.02 macro F1 on this held-out set."

    out_dir = Path(args.output_dir) if args.output_dir else (
        BACKEND / "models" / "demo" if training_kind == "synthetic" else BACKEND / "models"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    model_path = out_dir / "content_classifier.json"
    meta_path = out_dir / "content_classifier.meta.json"
    eval_path = out_dir / "content_classifier.evaluation.json"
    booster.save_model(str(model_path))

    insufficient = [label for label in ALLOWED_LABELS if 0 < counts[label] < args.min_class_samples]
    missing = [label for label in ALLOWED_LABELS if counts[label] == 0]
    all_classes_sufficient = not insufficient and not missing and not missing_from_train and not missing_from_test
    production_ready = bool(
        training_kind == "real" and args.mark_production_ready and all_classes_sufficient
        and split_strategy.startswith("group-aware")
    )
    warning_parts = list(warnings)
    if training_kind == "synthetic" or synthetic_row:
        warning_parts.append("Trained on synthetic templates. NOT valid evidence of real-world performance.")
    if not all_classes_sufficient:
        warning_parts.append("One or more classes were missing or insufficient in the training/test splits; do not use this model in production.")
    if split_strategy.startswith("row-wise"):
        warning_parts.append("The split was row-wise, so leakage cannot be ruled out.")
    if not production_ready and training_kind == "real":
        warning_parts.append("Use --mark-production-ready only after reviewing the evaluation, class balance and split.")

    importance = booster.get_score(importance_type="gain")
    feature_importance = sorted(
        ({"feature": key, "gain": round(float(value), 4)} for key, value in importance.items()),
        key=lambda item: -item["gain"],
    )
    trained_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    metadata = {
        "model_file": model_path.name,
        "features": feature_names,
        "feature_processing": "Raw numeric features; no scaling or imputation. Missing feature values are encoded as 0.",
        "classes": classes,
        "training_kind": training_kind,
        "synthetic_rows": synthetic_row,
        "production_ready": production_ready,
        "training_warning": " ".join(warning_parts) if warning_parts else None,
        "confidence_threshold": 0.55,
        "trained_at": trained_at,
        "trained_rows": len(train),
        "validation_rows": len(val),
        "test_rows": len(test),
        "class_counts": dict(counts),
        "insufficient_classes": insufficient,
        "missing_classes": missing,
        "missing_from_train": missing_from_train,
        "missing_from_test": missing_from_test,
        "split_strategy": split_strategy,
        "feature_importance_gain": feature_importance,
        "test_metrics": ml_metrics,
        "baseline_metrics": baseline_metrics,
        "comparison": {"macro_f1_delta_ml_minus_baseline": delta, "conclusion": conclusion},
        "probability_note": "XGBoost softprob scores are model scores, not calibrated probabilities.",
        "warning": " ".join(warning_parts) if warning_parts else None,
    }
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    eval_path.write_text(json.dumps({
        "trained_at": trained_at,
        "dataset": "synthetic" if training_kind == "synthetic" else str(args.data),
        "synthetic": training_kind == "synthetic",
        "counts": dict(counts),
        "split": {"train": len(train), "validation": len(val), "test": len(test), "strategy": split_strategy},
        "xgboost": ml_metrics,
        "rule_baseline": baseline_metrics,
        "comparison": metadata["comparison"],
        "warnings": warning_parts,
        "per_class_warning": "Low support means per-class metrics are unstable. Do not report them as general performance.",
    }, indent=2), encoding="utf-8")

    print(f"\nModel written to: {model_path}")
    print(f"Metadata:        {meta_path}")
    print(f"Evaluation:      {eval_path}")
    print(f"Training kind:   {training_kind}")
    print(f"Production ready:{' YES' if production_ready else ' NO'}")
    print(f"Class counts:    {dict(counts)}")
    print(f"Split:           {split_strategy} | train={len(train)} val={len(val)} test={len(test)}")
    print(f"XGBoost macro F1: {ml_metrics['macro_f1']:.4f} | accuracy: {ml_metrics['accuracy']:.4f}")
    print(f"Rule baseline macro F1: {baseline_metrics['macro_f1']:.4f} | accuracy: {baseline_metrics['accuracy']:.4f}")
    print(f"Conclusion:      {conclusion}")
    print("\nPer-class XGBoost metrics:")
    for name, metrics in ml_metrics["per_class"].items():
        print(f"  {name:10s} precision={metrics['precision']:.3f} recall={metrics['recall']:.3f} "
              f"f1={metrics['f1']:.3f} support={metrics['support']}")
    print("Confusion matrix (true rows, predicted columns):")
    for name, row in zip(classes, ml_metrics["confusion_matrix"]):
        print(f"  {name:10s} {row}")
    if warning_parts:
        print("\nWarnings:")
        for warning in warning_parts:
            print("  - " + warning)
    print("\nRuntime note: only models with production_ready=true are loaded automatically. "
          "For pipeline testing with a demo model, set CLASSIFIER_META and CLASSIFIER_ALLOW_SYNTHETIC=1.")


if __name__ == "__main__":
    main()
