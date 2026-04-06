from datetime import datetime, timezone, timedelta
from flask import Blueprint, request, jsonify, g, current_app
from app.middleware.auth import require_auth, require_role
from app.models.user import get_user_by_id, update_subscription, get_all_users

payment_bp = Blueprint("payment", __name__)

def _activate(user_id, plan, days):
    end = datetime.now(timezone.utc) + timedelta(days=days)
    update_subscription(user_id, plan, end.isoformat())
    try:
        from app.utils.aws import send_subscription_activated
        user = get_user_by_id(user_id)
        if user:
            send_subscription_activated(user["email"], user["name"],
                                        plan, end.strftime("%d %b %Y"))
    except Exception:
        pass
    return end.isoformat()

# ── Trial activation (no payment needed) ─────────────────────────
@payment_bp.post("/activate-trial")
@require_auth
def activate_trial():
    plans = current_app.config["PLANS"]
    end   = _activate(g.user_id, "trial", plans["trial"]["days"])
    return jsonify({"message": "Trial activated", "plan": "trial",
                    "subscription_end": end}), 200

# ── Admin manually activates any plan for any student ────────────
@payment_bp.post("/admin/activate")
@require_role("admin", "central_admin")
def admin_activate():
    d       = request.get_json(silent=True) or {}
    user_id = d.get("user_id")
    plan    = d.get("plan")
    plans   = current_app.config["PLANS"]

    if not user_id: return jsonify({"error": "user_id required"}), 400
    if plan not in plans: return jsonify({"error": f"Invalid plan: {list(plans)}"}), 400

    user = get_user_by_id(user_id)
    if not user: return jsonify({"error": "User not found"}), 404

    end = _activate(user_id, plan, plans[plan]["days"])
    return jsonify({
        "message":          f"Plan '{plan}' activated for {user['name']}",
        "user_id":          user_id,
        "plan":             plan,
        "subscription_end": end,
    }), 200

# ── Admin view all subscriptions ──────────────────────────────────
@payment_bp.get("/admin/subscriptions")
@require_role("admin", "central_admin")
def list_subscriptions():
    students = get_all_users(role="student")
    now      = datetime.now(timezone.utc)
    result   = []
    for s in students:
        end  = s.get("subscription_end")
        plan = s.get("subscription_plan", "none")
        active = False
        if end:
            try:
                active = datetime.fromisoformat(end) > now
            except Exception:
                pass
        result.append({
            "user_id":          s["user_id"],
            "name":             s.get("name"),
            "email":            s.get("email"),
            "plan":             plan,
            "subscription_end": end,
            "active":           active,
        })
    result.sort(key=lambda x: x["name"] or "")
    return jsonify(result), 200

# ── Student requests a plan (logs intent, admin activates) ────────
@payment_bp.post("/request")
@require_auth
def request_plan():
    d    = request.get_json(silent=True) or {}
    plan = d.get("plan")
    plans = current_app.config["PLANS"]
    if plan not in plans:
        return jsonify({"error": f"Invalid plan"}), 400
    if plans[plan]["price"] == 0:
        end = _activate(g.user_id, "trial", plans["trial"]["days"])
        return jsonify({"message": "Trial activated", "plan": "trial",
                        "subscription_end": end}), 200
    # Log the request
    from app.models.dynamo import put_item
    from datetime import datetime, timezone
    put_item("DYNAMO_TABLE_PAYMENTS", {
        "PK":         f"REQUEST#{g.user_id}",
        "SK":         f"PLAN#{plan}",
        "user_id":    g.user_id,
        "plan":       plan,
        "status":     "pending_admin",
        "requested_at": datetime.now(timezone.utc).isoformat(),
    })
    return jsonify({
        "message": f"Plan request submitted. Contact your admin to activate the '{plan}' plan for your account.",
        "plan":    plan,
        "pending": True,
    }), 200