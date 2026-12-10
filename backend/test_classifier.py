import json
import subprocess
import sys
from pathlib import Path

import pytest

import content_classifier
import pipeline
from make_synthetic_classifier_data import generate


def test_feature_vector_matches_configuration():
    features = content_classifier.extract_features("V = I * R", {"aspect_ratio": 2.5, "image_count": 1})
    assert len(content_classifier.vector(features)) == len(content_classifier.FEATURE_NAMES)
    assert features["equals_count"] == 1
    assert features["aspect_ratio"] == 2.5


def test_rule_baseline_still_works_without_model(monkeypatch):
    monkeypatch.delenv("CLASSIFIER_META", raising=False)
    monkeypatch.delenv("CLASSIFIER_ALLOW_SYNTHETIC", raising=False)
    content_classifier.reset_cache()
    label, diagnostic = pipeline.classify_content("V = I * R")
    assert label == "equation"
    assert diagnostic["method"] == "rules"
    assert diagnostic.get("fallback_reason")


def test_synthetic_data_is_labelled_and_covers_all_classes():
    rows, _ = generate(rows_per_class=10, seed=7, groups_per_class=2)
    labels = {row["content_type"] for row in rows}
    assert labels == set(content_classifier.ALLOWED_LABELS)
    assert all(row["synthetic"] == "true" for row in rows)
    assert all(row["document_id"] for row in rows)


def test_training_script_smoke_and_demo_inference(tmp_path, monkeypatch):
    pytest.importorskip("xgboost")
    out = tmp_path / "model"
    backend = Path(__file__).resolve().parent
    result = subprocess.run(
        [sys.executable, "train_classifier.py", "--synthetic", "--rows-per-class", "8",
         "--rounds", "20", "--output-dir", str(out)],
        cwd=backend, capture_output=True, text=True, timeout=180,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    meta = json.loads((out / "content_classifier.meta.json").read_text(encoding="utf-8"))
    assert meta["training_kind"] == "synthetic"
    assert meta["production_ready"] is False
    assert "test_metrics" in meta and "baseline_metrics" in meta
    assert meta["test_metrics"]["confusion_matrix"]
    assert meta["features"] == content_classifier.FEATURE_NAMES

    monkeypatch.setenv("CLASSIFIER_META", str(out / "content_classifier.meta.json"))
    monkeypatch.setenv("CLASSIFIER_ALLOW_SYNTHETIC", "1")
    content_classifier.reset_cache()
    features = content_classifier.extract_features("V = I * R", {"aspect_ratio": 4})
    prediction = content_classifier.predict(features)
    assert prediction["method"] == "xgboost"
    assert prediction["label"] in meta["classes"]
    assert 0 <= prediction["score"] <= 1
