from types import SimpleNamespace as A

import pytest

from inclusive.services.mastery import score_attempts


def mk(c, d="intermediate", h=0, s=False):
    return A(correct=None if s else c, skipped=s, hints_used=h, difficulty=d)


def test_mastery_math_is_deterministic_and_documented():
    assert score_attempts([mk(True, "beginner")])["mastery_score"] == 40.0     # 1/(1+1.5) = 0.4
    six = score_attempts([mk(True)] * 6)
    assert six["state"] == "mastered" and six["mastery_score"] >= 80 and six["trend"] == "steady"
    assert score_attempts([mk(True)] * 6) == six                                # same input, same output


def test_mastery_states_trend_hints_and_skips():
    bad = score_attempts([mk(False), mk(False), mk(False)])
    assert bad["state"] == "needs_revision" and bad["mastery_score"] == 0.0
    assert score_attempts([mk(False), mk(False), mk(True), mk(True), mk(True), mk(True)])["trend"] == "improving"
    assert score_attempts([mk(True), mk(True), mk(True), mk(False), mk(False), mk(False)])["trend"] == "declining"
    hinted = score_attempts([mk(True, h=1)] * 4)["mastery_score"]
    clean = score_attempts([mk(True)] * 4)["mastery_score"]
    assert hinted < clean                                                         # hints reduce credit
    skips = score_attempts([mk(None, s=True)] * 4)
    assert skips["skipped"] == 4 and skips["correct"] == 0 and skips["incorrect"] == 0 and skips["state"] == "needs_revision"
    mixed = score_attempts([mk(True), mk(None, s=True)])
    assert mixed["incorrect"] == 0 and mixed["skipped"] == 1                      # skips never count as wrong


def test_harder_questions_and_recent_answers_weigh_more():
    easy_then_hard_fail = score_attempts([mk(True, "beginner"), mk(False, "advanced")])["mastery_score"]
    hard_then_easy_fail = score_attempts([mk(True, "advanced"), mk(False, "beginner")])["mastery_score"]
    assert hard_then_easy_fail > easy_then_hard_fail
    old_fail = score_attempts([mk(False)] + [mk(True)] * 4)["mastery_score"]
    new_fail = score_attempts([mk(True)] * 4 + [mk(False)])["mastery_score"]
    assert old_fail > new_fail


def get_session(client, h, doc_id, **params):
    return client.get(f"/api/practice/{doc_id}", params=params, headers=h).json()


def test_practice_flow_grades_on_server_and_updates_mastery(client, processed_doc):
    h, doc = processed_doc
    s = get_session(client, h, doc["id"], difficulty="beginner", count=5)
    assert s["questions"] and all("correct_answer" not in q and "explanation" not in q for q in s["questions"])  # answers never pre-leaked
    from inclusive import models
    from inclusive.db import SessionLocal
    db = SessionLocal()
    q = s["questions"][0]; row = db.get(models.Question, q["id"])
    if row.qtype in ("mcq", "truefalse"):
        right = row.options.index(row.correct_answer)
        wrong = (right + 1) % len(row.options)
        body_ok, body_bad = {"chosen": right}, {"chosen": wrong}
    else:
        body_ok, body_bad = {"text": row.correct_answer}, {"text": "definitely wrong zzz"}
    db.close()
    bad = client.post("/api/practice/attempt", json={"question_id": q["id"], **body_bad}, headers=h).json()
    assert bad["correct"] is False and bad["correct_answer"] and bad["accessible_explanation"]
    good = client.post("/api/practice/attempt", json={"question_id": q["id"], **body_ok}, headers=h).json()
    assert good["correct"] is True
    m = good["mastery"]
    assert m["attempts"] == 2 and m["correct"] == 1 and m["incorrect"] == 1 and 0 <= m["mastery_score"] <= 100
    skip = client.post("/api/practice/attempt", json={"question_id": q["id"], "skipped": True}, headers=h).json()
    assert skip["mastery"]["skipped"] == 1 and skip["mastery"]["incorrect"] == 1
    dash = client.get("/api/student/dashboard", headers=h).json()
    assert dash["totals"] == {"attempted": 3, "answered": 2, "correct": 1, "incorrect": 1, "skipped": 1, "accuracy": 0.5}
    assert dash["accuracy_trend"] and dash["recent_activity"]


def test_invalid_answers_and_other_users_questions(client, processed_doc, make_user):
    h, doc = processed_doc
    q = get_session(client, h, doc["id"], count=1)["questions"][0]
    assert client.post("/api/practice/attempt", json={"question_id": q["id"]}, headers=h).status_code == 422   # no answer, not skipped
    assert client.post("/api/practice/attempt", json={"question_id": 99999, "chosen": 0}, headers=h).status_code == 404
    other = make_user("student")
    assert client.post("/api/practice/attempt", json={"question_id": q["id"], "chosen": 0}, headers=other).status_code == 404


def test_adaptive_difficulty_and_recommendations_follow_performance(client, processed_doc):
    h, doc = processed_doc
    from inclusive import models
    from inclusive.db import SessionLocal
    qs = get_session(client, h, doc["id"], difficulty="beginner", count=8)["questions"]
    db = SessionLocal()
    target = qs[0]["concept_id"]
    pool = [r for r in db.query(models.Question).filter_by(document_id=doc["id"], concept_id=target)]
    db.close()
    for r in (pool * 3)[:4]:           # four wrong answers on one concept
        wrong = {"chosen": (r.options.index(r.correct_answer) + 1) % len(r.options)} if r.options else {"text": "zzz"}
        out = client.post("/api/practice/attempt", json={"question_id": r.id, **wrong}, headers=h).json()
    assert out["mastery"]["state"] == "needs_revision"
    rec = out["recommendations"][0]
    assert rec["kind"] == "revise" and "needs revision" in rec["message"] and rec["params"]["difficulty"] == "beginner"
    nxt = get_session(client, h, doc["id"])
    assert nxt["adaptive"]["concept_id"] == target and nxt["difficulty"] == "beginner"


def test_recommendation_text_for_improving_learner():
    from inclusive.services import mastery
    row_weak = {"concept_id": 1, "concept": "Resistance", "state": "needs_revision", "trend": "steady", "recent_accuracy": .3, "correct": 1, "incorrect": 3, "skipped": 0, "mastery_score": 20, "last_attempted": None}
    assert mastery.difficulty_for(row_weak) == "beginner"
    assert mastery.difficulty_for({"recent_accuracy": .6}) == "intermediate"
    assert mastery.difficulty_for({"recent_accuracy": .9}) == "advanced"
    assert mastery.difficulty_for(None) == "beginner"


def test_assignment_progress_is_tracked(client, make_user, processed_doc):
    h, doc = processed_doc
    teacher = make_user("teacher")
    cid = client.post("/api/teacher/courses", json={"title": "Physics"}, headers=teacher).json()["id"]
    me = client.get("/api/auth/me", headers=h).json()
    assert client.post(f"/api/teacher/courses/{cid}/enroll", json={"email": me["email"]}, headers=teacher).status_code == 200
    q = get_session(client, h, doc["id"], count=3)["questions"]
    from inclusive import models
    from inclusive.db import SessionLocal
    db = SessionLocal(); concept = db.get(models.Question, q[0]["id"]).concept_id; db.close()
    a = client.post(f"/api/teacher/courses/{cid}/assignments", json={"kind": "practice", "concept_id": concept, "target_questions": 2}, headers=teacher)
    assert a.status_code == 201 and a.json()["assigned_to"] == 1
    mine = client.get("/api/student/assignments", headers=h).json()
    assert mine[0]["status"] == "assigned"
    for item in q[:2]:
        client.post("/api/practice/attempt", json={"question_id": item["id"], "skipped": False, "chosen": 0, "text": "x", "context": "assignment", "assignment_id": mine[0]["id"]}, headers=h)
    mine = client.get("/api/student/assignments", headers=h).json()
    assert mine[0]["attempts"] == 2 and mine[0]["status"] == "completed"
    ov = client.get(f"/api/teacher/courses/{cid}/assignments", headers=teacher).json()[0]
    assert ov["completed"] == 1 and ov["assigned"] == 1
