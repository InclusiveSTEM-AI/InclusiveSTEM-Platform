import pipeline as p

def test_classify():
    assert p.classify("V = I * R") == "equation"
    assert p.classify("A | B\n1 | 2\n3 | 4") == "table"
    assert p.classify("Figure 1: Graph of I vs V.") == "graph"
    assert p.classify("Figure 2: Circuit diagram") == "diagram"

def test_graph_and_verify():
    e = p.build_element("d", 1, 1, "graph", "Figure 1: Graph of I vs V. x-axis: V; y-axis: I; data: (1,1),(2,2)")
    assert e["rep"]["trend"] == "increasing" and e["status"] == "PASS"

def test_review_flag():
    e = p.build_element("d", 1, 1, "graph", "Figure 1: Graph of I vs V.")
    assert e["status"] == "REVIEW"
