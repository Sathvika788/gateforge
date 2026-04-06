from flask import Blueprint, request, jsonify, g
from app.middleware.auth import require_role
from app.models.user import (create_user, get_all_users, get_user_by_id,
                              get_user_by_email, update_user, set_active)
from app.models import test as tm

admin_bp = Blueprint("admin", __name__)

@admin_bp.post("/sme")
@require_role("admin","central_admin")
def create_sme():
    d = request.get_json(silent=True) or {}
    for f in ("name","email","password","subject_id"):
        if not d.get(f): return jsonify({"error":f"{f} required"}), 400
    if get_user_by_email(d["email"]):
        return jsonify({"error":"Email already exists"}), 409
    user = create_user(d["name"], d["email"], d["password"], role="sme")
    update_user(user["user_id"], {"subject_id": d["subject_id"]})
    return jsonify(user), 201

@admin_bp.get("/sme")
@require_role("admin","central_admin")
def list_sme():
    return jsonify(get_all_users(role="sme")), 200

@admin_bp.patch("/sme/<uid>")
@require_role("admin","central_admin")
def update_sme(uid):
    d = request.get_json(silent=True) or {}
    update_user(uid, {k:v for k,v in d.items()
                      if k in ("name","subject_id","is_active")})
    return jsonify({"message":"Updated"}), 200

@admin_bp.post("/sme/<uid>/deactivate")
@require_role("admin","central_admin")
def deactivate_sme(uid):
    set_active(uid, False)
    return jsonify({"message":"Deactivated"}), 200

@admin_bp.get("/students")
@require_role("admin","central_admin")
def list_students():
    return jsonify(get_all_users(role="student")), 200

@admin_bp.get("/students/<uid>")
@require_role("admin","central_admin")
def get_student(uid):
    user = get_user_by_id(uid)
    if not user: return jsonify({"error":"Not found"}), 404
    return jsonify({"user": user, "attempts": tm.get_user_attempts(uid)}), 200

@admin_bp.get("/results")
@require_role("admin","central_admin")
def all_results():
    tests   = tm.get_all_tests()
    results = []
    for t in tests:
        for a in tm.get_test_attempts(t["test_id"]):
            a["test_title"] = t.get("title")
            a["test_type"]  = t.get("test_type")
            results.append(a)
    results.sort(key=lambda x: x.get("submitted_at") or "", reverse=True)
    return jsonify(results[:200]), 200

@admin_bp.get("/results/<test_id>")
@require_role("admin","central_admin")
def test_results(test_id):
    return jsonify(tm.get_test_attempts(test_id)), 200

@admin_bp.get("/analytics")
@require_role("admin","central_admin")
def analytics():
    students = get_all_users(role="student")
    plans    = {}
    for s in students:
        p = s.get("subscription_plan","none")
        plans[p] = plans.get(p,0) + 1
    return jsonify({
        "total_students": len(students),
        "active_subscriptions": sum(1 for s in students
                                    if s.get("subscription_plan") not in (None,"none","trial")),
        "plan_breakdown": plans,
    }), 200

@admin_bp.post("/admins")
@require_role("central_admin")
def create_admin():
    d = request.get_json(silent=True) or {}
    for f in ("name","email","password"):
        if not d.get(f): return jsonify({"error":f"{f} required"}), 400
    if get_user_by_email(d["email"]):
        return jsonify({"error":"Email exists"}), 409
    return jsonify(create_user(d["name"], d["email"], d["password"], role="admin")), 201

@admin_bp.get("/admins")
@require_role("central_admin")
def list_admins():
    return jsonify(get_all_users(role="admin")), 200
