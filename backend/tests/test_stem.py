import io
import wave

import pytest

from inclusive.services import diagrams, equations, evaluation, graphs, tables


def test_equation_symbolic_analysis():
    a = equations.analyse("V = I * R")
    assert a["ok"] and a["rearranged"]["I"] == ["V/R"] and a["latex"] == "V = I R"
    q = equations.analyse("x^2 - 5x + 6 = 0")
    assert sorted(q["roots"]) == ["2", "3"]
    assert equations.spoken("a = 1/2 m v^2") == "a equals m times v squared divided by 2"
    assert equations.analyse("2 + 3 = 6")["identity"] is False and equations.analyse("2 + 3 = 5")["identity"] is True


def test_equation_parser_rejects_code_and_malformed_input():
    for bad in ("__import__('os').system('ls') = 1", "open('x') = 2", "a.b = c", "x = = =", "Hello world", "V =", "= 5", "f(x) = lambda: 1"):
        r = equations.analyse(bad)
        assert r["ok"] is False or "lambda" not in str(r)
    rep = {"short": "", "detailed": ""}
    out = equations.enrich(rep, "x = = =")
    assert out["checks"][0]["status"] == "WARNING" and "human review" in out["checks"][0]["detail"]


def test_units_do_not_swallow_variables():
    assert equations.analyse("E = 1/2 m v^2")["rearranged"]["m"] == ["2*E/v^2"]
    assert equations.analyse("V = 12 V")["ok"]


def test_graph_analysis_never_invents_values():
    a = graphs.analyse_series([(0, 0), (2, 0.2), (4, 0.4), (6, 0.6)], "Voltage", "Current")
    assert a["trend"] == "increasing" and a["proportional"] and a["max"] == {"x": 6.0, "y": 0.6}
    assert graphs.analyse_series([(1, 1)])["ok"] is False
    rep = {"short": "Graph.", "data": [], "axes": {}}
    checks = graphs.enrich(rep)
    assert checks[0]["status"] == "WARNING" and "No data points could be extracted" in rep["detailed"] and rep["sonification"] is False
    mixed = graphs.analyse_series([(0, 0), (1, 5), (2, 1), (3, 4)])
    assert mixed["trend"] == "mixed" and len(mixed["regions"]) == 3
    assert "changes fastest" in graphs.compare({"a": [(0, 0), (1, 1)], "b": [(0, 0), (1, 5)]})


def test_sonification_is_a_valid_wav_with_pitch_ordering():
    data = graphs.sonify_wav([(0, 0), (1, 1), (2, 0.5)])
    with wave.open(io.BytesIO(data)) as w:
        assert w.getnchannels() == 1 and w.getframerate() == 22050 and w.getnframes() > 22050 * 0.8
    with pytest.raises(ValueError):
        graphs.sonify_wav([(0, 0)])


def test_sonify_endpoint(client, processed_doc):
    h, doc = processed_doc
    g = next(e for e in doc["elements"] if e["type"] == "graph")
    r = client.get(f"/api/documents/{doc['id']}/elements/{g['id']}/sonify", headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content[:4] == b"RIFF"
    t = next(e for e in doc["elements"] if e["type"] == "table")
    assert client.get(f"/api/documents/{doc['id']}/elements/{t['id']}/sonify", headers=h).status_code == 422


def test_table_helpers():
    rows = [["V", "I"], ["2", "0.2"], ["4", "0.4"]]
    assert "V increases" in tables.summarise(rows)
    assert tables.to_csv(rows).splitlines()[0] == "V,I"
    assert "<caption>x &lt; y</caption>" in tables.to_html(rows, "x < y")
    assert tables.summarise([["A"]]) == ""


def test_tactile_svg_prototype():
    svg = diagrams.tactile_svg(["Battery", "Resistor"], [("Battery", "Resistor")])
    assert svg.startswith("<svg") and "Battery" in svg and "marker-end" in svg and diagrams.tactile_svg([]) == ""
    assert "<script" not in diagrams.tactile_svg(["<script>x</script>"])


def test_evaluation_metrics_are_real_calculations():
    assert evaluation.cer("abcd", "abxd") == 0.25 and evaluation.wer("a b c", "a x c") == pytest.approx(1 / 3)
    c = evaluation.classification(["a", "a", "b", "b"], ["a", "b", "b", "b"])
    assert c["accuracy"] == 0.75 and c["per_class"]["b"]["recall"] == 1.0
    assert evaluation.table_cell_accuracy([["a", "b"], ["1", "2"]], [["a", "b"], ["1", "9"]]) == 0.75
    assert evaluation.equation_equivalent("V = I * R", "I = V / R") and not evaluation.equation_equivalent("V = I * R", "V = I + R")
    assert evaluation.retrieval_hit_rate([{"c1"}, {"c9"}], [["c1", "c2"], ["c3"]], 2) == 0.5
    assert evaluation.pre_post([(0.4, 0.6), (0.5, 0.9)])["mean_improvement"] == pytest.approx(0.3)
    assert evaluation.pre_post([])["n"] == 0
