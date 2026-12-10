import json

import pytest

from evaluation import run


def write(tmp_path, data):
    p = tmp_path / "d.json"; p.write_text(json.dumps(data)); return str(p)


def test_runners_compute_real_numbers(tmp_path, capsys):
    run.main(["classification", "--dataset", write(tmp_path, [{"text": "V = I * R", "label": "equation"}, {"text": "The cell is small.", "label": "text"}, {"text": "V = I * R", "label": "text"}]), "--out", str(tmp_path / "o.json")])
    res = {r["metric"]: r for r in json.loads((tmp_path / "o.json").read_text())["results"]}
    assert res["accuracy"]["value"] == pytest.approx(2 / 3, abs=1e-3) and res["accuracy"]["n"] == 3
    run.main(["equations", "--dataset", write(tmp_path, [{"truth": "V = I*R", "predicted": "I = V/R"}, {"truth": "V = I*R", "predicted": "V = I+R"}]), "--out", str(tmp_path / "e.json")])
    e = {r["metric"]: r["value"] for r in json.loads((tmp_path / "e.json").read_text())["results"]}
    assert e["symbolic_correctness"] == 0.5 and e["recognition_accuracy"] == 0.0
    run.main(["learning", "--dataset", write(tmp_path, [{"pre": 0.4, "post": 0.6}, {"pre": 0.2, "post": 0.8}]), "--out", str(tmp_path / "l.json")])
    assert {r["metric"]: r["value"] for r in json.loads((tmp_path / "l.json").read_text())["results"]}["mean_improvement"] == 0.4


def test_empty_dataset_refuses(tmp_path):
    with pytest.raises(SystemExit):
        run.main(["rag", "--dataset", write(tmp_path, [])])


def test_ocr_runner_on_a_rendered_page(tmp_path):
    import pymupdf
    from inclusive.providers import ocr
    if not ocr.TesseractOCR().status().available:
        pytest.skip("tesseract missing")
    d = pymupdf.open(); d.new_page().insert_text((72, 100), "Voltage equals current times resistance", fontsize=20); d.save(tmp_path / "s.pdf")
    out = run.run_ocr([{"pdf": str(tmp_path / "s.pdf"), "truth": "Voltage equals current times resistance"}], "t")
    assert out[0]["metric"] == "character_accuracy" and out[0]["value"] > 0.8


def test_hardware_tool_recommends_conservatively(capsys):
    from tools import check_hardware as h
    low = h.recommend(4.0, [], 50); assert "VISION_MODEL" not in low and low["OCR_ENGINE"] == "tesseract"
    gpu = h.recommend(32, [{"name": "x", "vram_gb": 12}], 100); assert gpu["VISION_MODEL"] == "qwen2.5vl:7b"
    big = h.recommend(64, [{"name": "x", "vram_gb": 24}], 100); assert big["VISION_MODEL"].startswith("qwen3-vl")
    assert h.recommend(32, [], 1)["notes"]                                                    # warns when disk is tight
    h.main(); assert "Suggested .env lines" in capsys.readouterr().out
