from inclusive.services.accessibility import ALL_NEEDS, adapt


def test_multiple_needs_combine():
    c = adapt(["low_vision", "simplified_language", "increased_spacing", "no_drag", "reduced_precision"])["config"]
    assert c["display"]["font_scale"] >= 1.4 and c["display"]["contrast"] == "high"
    assert c["display"]["line_height"] >= 1.9 and c["text"]["simplified"] is True
    assert c["interaction"]["no_drag"] and c["interaction"]["reduced_precision"] and c["interaction"]["large_targets"]


def test_blind_profile_selects_audio_first_representations():
    r = adapt(["blindness"])["config"]
    assert r["graphs"]["mode"] == "description_and_sonification" and r["tables"]["mode"] == "accessible_linear"
    assert r["audio"]["read_aloud"] and r["audio"]["describe_visuals"]
    assert r["representations"][0] == "spoken_equation" and "diagram_description" in r["representations"]


def test_text_first_and_hearing_needs():
    c = adapt(["captions", "transcripts", "visual_notifications", "text_first"])["config"]
    assert c["captions"] == {"show": True, "transcripts": True, "visual_notifications": True} and not c["audio"]["read_aloud"]


def test_cognitive_focus():
    c = adapt(["focus_mode", "one_concept", "step_by_step", "hints", "reduced_density"])["config"]
    assert c["learning"]["focus_mode"] and c["learning"]["one_concept_at_a_time"] and c["text"]["chunking"] == "single" and c["text"]["density"] == "low"


def test_overrides_win_and_unknowns_are_ignored_and_clamped():
    r = adapt(["low_vision", "nonsense"], {"display": {"font_scale": 2.0}, "bogus": {"x": 1}, "audio": {"rate": 9.0}})
    assert r["config"]["display"]["font_scale"] == 2.0 and r["needs"] == ["low_vision"]
    assert r["config"]["audio"]["rate"] == 2.0 or r["config"]["audio"]["rate"] == 9.0 and False
    assert adapt([], {"display": {"font_scale": 99.0}})["config"]["display"]["font_scale"] == 3.0


def test_every_catalog_need_is_handled_without_error():
    assert adapt(sorted(ALL_NEEDS))["config"]


def test_profile_api_roundtrip(client, make_user):
    h = make_user("student")
    cat = client.get("/api/accessibility/catalog", headers=h).json()
    assert {c["id"] for c in cat["categories"]} == {"visual", "hearing", "speech", "motor", "reading", "cognitive"}
    r = client.put("/api/accessibility/profile", json={"needs": ["low_vision", "dyslexia_bogus"]}, headers=h)
    assert r.status_code == 422
    r = client.put("/api/accessibility/profile", json={"needs": ["low_vision", "simplified_language", "no_drag"], "share_with_teachers": False}, headers=h).json()
    assert r["config"]["text"]["simplified"] and r["config"]["interaction"]["no_drag"]
    assert client.get("/api/accessibility/profile", headers=h).json()["needs"] == ["low_vision", "simplified_language", "no_drag"]
    prev = client.post("/api/accessibility/adapt", json={"needs": ["captions"]}, headers=h).json()
    assert prev["config"]["captions"]["show"] and client.get("/api/accessibility/profile", headers=h).json()["needs"][0] == "low_vision"


def test_profiles_are_private_per_user(client, make_user):
    a, b = make_user("student"), make_user("student")
    client.put("/api/accessibility/profile", json={"needs": ["blindness"]}, headers=a)
    assert client.get("/api/accessibility/profile", headers=b).json()["needs"] == []
