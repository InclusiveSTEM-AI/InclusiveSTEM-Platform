# Adaptive learning engine

Everything here is deterministic code in `backend/inclusive/services/{mastery,recommendations,questions}.py`. **No language model is used for mastery, difficulty or recommendations.** The question generator is rule-based and works from the document's own sentences and data.

## Loop

```
study (Learn / Tutor) → practice → server grades the answer → PracticeAttempt stored
      → ConceptMastery recomputed from ALL attempts for that concept → state / trend updated
      → Recommendation rules run → next practice set chosen from the weakest concept and its difficulty
```

## Practice questions

Stored in `questions`: prompt, type (multiple choice, true/false, fill-in), concept, difficulty (beginner / intermediate / advanced), options, correct answer, explanation, an *accessible explanation* (plain sentences, "Step 1…, Step 2…"), and a hint. Open "explain in your own words" questions are not graded and are excluded from practice, because a self-assessed answer would corrupt the mastery signal. The correct answer and explanation are returned only **after** an attempt. Multiple-choice options are shuffled deterministically per question (the generator places the correct option first).

Controls: Check answer, Explanation, Hint, Skip, Next question, and automatic or chosen difficulty. A hint used before answering lowers the credit for a correct answer. There is intentionally no "try again" that records a second attempt for the same question, so mastery reflects first attempts.

Every attempt records: user, concept, document, question, difficulty, correct / skipped, hints used, context (`practice`, `pretest`, `posttest`, `assignment`) and time.

## Mastery score

For one student and one concept take the answered (non-skipped) attempts in time order.

* **credit** = 1.0 correct; 0.6 correct but a hint was used; 0.0 incorrect
* **weight** w = difficulty weight × 0.85^(number of later attempts) — beginner 1.0, intermediate 1.5, advanced 2.0, with exponential recency decay
* **mastery score** = 100 · Σ(w·credit) / (Σw + K), K = 1.5. K shrinks scores that rest on little evidence.
* **recent accuracy** = share of the last 5 answered attempts that were correct
* **trend** = accuracy of the last 3 vs the 3 before them (needs ≥ 4 answered): ≥ +0.20 improving, ≤ −0.20 declining, otherwise steady
* **state**
  * `mastered`: score ≥ 80, ≥ 5 answered, recent accuracy ≥ 0.8
  * `needs_revision`: ≥ 3 answered and (score < 40 or recent accuracy < 0.5), **or** ≥ 4 events of which more than half were skipped
  * `learning`: everything else
* **skipped** questions never count as wrong. They are stored and counted separately, and heavy skipping is itself a revision signal.

Worked examples (computed by the code):

| Attempts (oldest → newest) | Score | State |
|---|---|---|
| 1 beginner correct | 40.0 | learning |
| 6 intermediate correct | ≈ 81 | mastered |
| beginner ✗, beginner ✓, ✓, ✗, ✓, ✓ (intermediate after the first two) | 58.2 | learning, steady |
| 8 intermediate correct | 82.9 | mastered |
| 3 wrong in a row | 0.0 | needs revision |

## Difficulty selection

For the target concept, from recent accuracy: < 50% → beginner; < 80% → intermediate; otherwise advanced; never practised → beginner. The target concept is the student's weakest not-yet-mastered concept (lowest score), else the first unpractised concept, else a mixed revision set. Unseen questions are preferred. The UI explains the choice ("How is this chosen?").

## Recommendations

Rules over stored mastery rows (`services/recommendations.py`):

1. If some concept is improving but not mastered **and** another concept needs revision, the message combines them, e.g. *"Your performance in Ohm's Law is improving (recent accuracy 80%). You still need more practice with Resistance in series (recent accuracy 30%). Recommended next step: 5 beginner questions on Resistance in series."*
2. Otherwise the weakest `needs_revision` concept gets a "revise" recommendation with its measured numbers and the next difficulty.
3. A mastered concept not practised for 14 days gets a 3-question refresher (spaced repetition by rule).
4. Unpractised concepts are suggested when nothing needs revision; if everything is mastered, advanced questions.
5. A brand-new learner is told to open a document and start Learn Mode. No numbers are invented.

## Assignments and tests

Teachers create concept / practice / revision assignments (difficulty, due date, number of questions). Attempts made with the assignment's id advance the student's submission (`assigned → in_progress → completed`). Pre-tests and post-tests are ordinary attempts recorded with a different `context`, used only by the research dashboard.

## Assumptions and limitations

* Weights, K, thresholds and the 14-day refresher are reasoned defaults, not fitted to data. They are constants at the top of `mastery.py` / `recommendations.py` and should be calibrated against real learner data (e.g. with an item-response or knowledge-tracing baseline) before any claim of validity.
* Concepts come from the rule-based lesson builder; concept boundaries can be coarse on short documents.
* Mastery describes recent answers to *generated* questions, not understanding or ability. Question quality depends on the document containing explicit statements, equations and data.
* There is no time-based forgetting model beyond the 14-day refresher, and no per-student difficulty calibration across documents.
