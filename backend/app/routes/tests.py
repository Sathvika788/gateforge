from flask import Blueprint, request, jsonify, g
from app.middleware.auth import require_auth, require_role, require_subscription
from app.models import test as tm

tests_bp = Blueprint("tests", __name__)

@tests_bp.post("/")
@require_role("admin","central_admin","sme")
def create_test():
    d = request.get_json(silent=True) or {}
    for f in ("test_type","reference_id","title","duration_minutes"):
        if not d.get(f): return jsonify({"error":f"{f} required"}), 400
    return jsonify(tm.create_test(d["test_type"], d["reference_id"],
                                  d["title"], int(d["duration_minutes"]),
                                  g.user_id)), 201

@tests_bp.get("/my-attempts")
@require_auth
def my_attempts():
    return jsonify(tm.get_user_attempts(g.user_id)), 200

@tests_bp.get("/by-reference/<reference_id>")
@require_auth
def by_reference(reference_id):
    return jsonify(tm.get_tests_by_reference(reference_id)), 200

@tests_bp.get("/<test_id>")
@require_auth
def get_test(test_id):
    t = tm.get_test(test_id)
    return (jsonify(t), 200) if t else (jsonify({"error":"Not found"}), 404)

@tests_bp.patch("/<test_id>")
@require_role("admin","central_admin","sme")
def update_test(test_id):
    d = request.get_json(silent=True) or {}
    updates = {}
    if "title"            in d: updates["title"]            = d["title"]
    if "duration_minutes" in d: updates["duration_minutes"] = int(d["duration_minutes"])
    if "published"        in d: updates["published"]        = bool(d["published"])
    if not updates:
        return jsonify({"error":"Nothing to update"}), 400
    tm.update_test(test_id, updates)
    return jsonify({"message":"Updated", "published": updates.get("published")}), 200

@tests_bp.delete("/<test_id>")
@require_role("admin","central_admin","sme")
def delete_test(test_id):
    from app.models.dynamo import delete_item, query_pk
    # Delete all questions and the META record
    items = query_pk("DYNAMO_TABLE_TESTS", test_id)
    for item in items:
        delete_item("DYNAMO_TABLE_TESTS", test_id, item["SK"])
    return jsonify({"message":"Test deleted"}), 200

# ── Questions ──────────────────────────────────────────────────────
@tests_bp.post("/<test_id>/questions")
@require_role("admin","central_admin","sme")
def add_question(test_id):
    d = request.get_json(silent=True) or {}
    for f in ("question_text","q_type","options","correct_indices",
              "positive_marks","negative_marks"):
        if f not in d: return jsonify({"error":f"{f} required"}), 400
    return jsonify(tm.add_question(test_id, d["question_text"], d["q_type"],
                                   d["options"], d["correct_indices"],
                                   float(d["positive_marks"]),
                                   float(d["negative_marks"]))), 201

@tests_bp.get("/<test_id>/questions")
@require_auth
def list_questions(test_id):
    inc = g.role in ("admin","central_admin","sme")
    return jsonify(tm.get_questions(test_id, include_answers=inc)), 200

@tests_bp.patch("/<test_id>/questions/<q_id>")
@require_role("admin","central_admin","sme")
def update_question(test_id, q_id):
    d = request.get_json(silent=True) or {}
    tm.update_question(test_id, q_id, d)
    return jsonify({"message":"Updated"}), 200

@tests_bp.delete("/<test_id>/questions/<q_id>")
@require_role("admin","central_admin","sme")
def delete_question(test_id, q_id):
    tm.delete_question(test_id, q_id)
    return jsonify({"message":"Deleted"}), 200

# ── Attempts ───────────────────────────────────────────────────────
@tests_bp.post("/<test_id>/start")
@require_auth
@require_subscription
def start_attempt(test_id):
    t = tm.get_test(test_id)
    if not t: return jsonify({"error":"Test not found"}), 404
    published    = t.get("published")
    is_published = published is True or published == "true" or published == 1
    if not is_published and g.role == "student":
        return jsonify({"error":"Test not published yet. Ask your instructor to publish it."}), 403
    return jsonify(tm.start_attempt(test_id, g.user_id)), 201

@tests_bp.post("/<test_id>/attempts/<attempt_id>/submit")
@require_auth
@require_subscription
def submit(test_id, attempt_id):
    d       = request.get_json(silent=True) or {}
    answers = d.get("answers", [])
    # Ensure selected_indices are plain ints (JS may send floats)
    for ans in answers:
        ans["selected_indices"] = [int(i) for i in ans.get("selected_indices", [])]
    try:
        result = tm.submit_attempt(test_id, g.user_id, attempt_id, answers)
        return jsonify(result), 200
    except Exception as e:
        import traceback; traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@tests_bp.get("/<test_id>/attempts/<attempt_id>/results")
@require_auth
def results(test_id, attempt_id):
    attempt = tm.get_attempt(test_id, g.user_id, attempt_id)
    answers = tm.get_attempt_answers(test_id, attempt_id)
    qs      = tm.get_questions(test_id, include_answers=True)
    q_map   = {q["q_id"]: q for q in qs}
    detail  = []
    for a in answers:
        q = q_map.get(a["q_id"], {})
        detail.append({
            **a,
            "question_text":   q.get("question_text"),
            "options":         q.get("options"),
            "correct_indices": [int(i) for i in (q.get("correct_indices") or [])],
            "positive_marks":  float(q.get("positive_marks", 0)),
            "negative_marks":  float(q.get("negative_marks", 0)),
        })
    return jsonify({"attempt": attempt, "answers": detail}), 200