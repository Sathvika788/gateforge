import jwt, functools
from datetime import datetime, timezone, timedelta
from flask import request, jsonify, g, current_app

def _secret(): return current_app.config["SECRET_KEY"]
def _algo():   return current_app.config["JWT_ALGORITHM"]

def generate_tokens(user_id, role):
    cfg = current_app.config
    now = datetime.now(timezone.utc)
    access = jwt.encode(
        {"sub": user_id, "role": role, "type": "access",
         "iat": now, "exp": now + timedelta(seconds=cfg["JWT_ACCESS_EXPIRES"])},
        _secret(), algorithm=_algo())
    refresh = jwt.encode(
        {"sub": user_id, "role": role, "type": "refresh",
         "iat": now, "exp": now + timedelta(seconds=cfg["JWT_REFRESH_EXPIRES"])},
        _secret(), algorithm=_algo())
    return {"access_token": access, "refresh_token": refresh,
            "expires_in": cfg["JWT_ACCESS_EXPIRES"], "role": role}

def decode_token(token):
    return jwt.decode(token, _secret(), algorithms=[_algo()])

def _get_token():
    h = request.headers.get("Authorization", "")
    if h.startswith("Bearer "): return h.split(" ", 1)[1]
    return request.cookies.get("access_token")

def require_auth(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        token = _get_token()
        if not token:
            return jsonify({"error": "Authentication required"}), 401
        try:
            p = decode_token(token)
            if p.get("type") != "access": raise jwt.InvalidTokenError
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid token"}), 401
        g.user_id = p["sub"]
        g.role    = p["role"]
        return fn(*args, **kwargs)
    return wrapper

def require_role(*roles):
    def decorator(fn):
        @functools.wraps(fn)
        @require_auth
        def wrapper(*args, **kwargs):
            if g.role not in roles:
                return jsonify({"error": "Access denied"}), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator

def _check_student_access():
    """
    Returns (allowed: bool, reason: str)
    Rules:
      - non-students: always allowed
      - trial (7 days):  allowed if within 7 days of account creation
      - 6month / 1year:  allowed if subscription_end is in the future
      - none / expired:  blocked
    """
    if g.role != "student":
        return True, "ok"

    from app.models.user import get_user_by_id
    user = get_user_by_id(g.user_id)
    if not user:
        return False, "User not found"

    plan = user.get("subscription_plan", "none")
    now  = datetime.now(timezone.utc)

    # Trial — 7 days from account creation
    if plan == "trial":
        created = user.get("created_at")
        if not created:
            return False, "Trial account has no creation date"
        try:
            created_dt = datetime.fromisoformat(created)
            if now <= created_dt + timedelta(days=7):
                return True, "trial_active"
            else:
                return False, "Trial expired. Please upgrade to continue."
        except Exception:
            return False, "Invalid account date"

    # Paid plans — check subscription_end
    if plan in ("6month", "1year"):
        end = user.get("subscription_end")
        if not end:
            return False, "No active subscription"
        try:
            end_dt = datetime.fromisoformat(end)
            if now <= end_dt:
                return True, "subscription_active"
            else:
                return False, "Subscription expired. Please renew."
        except Exception:
            return False, "Invalid subscription date"

    # No plan
    return False, "No active subscription. Please purchase a plan."

def require_subscription(fn):
    """
    Use on test-taking and topic-reading endpoints.
    Blocks students with no plan or expired plan/trial.
    """
    @functools.wraps(fn)
    @require_auth
    def wrapper(*args, **kwargs):
        allowed, reason = _check_student_access()
        if not allowed:
            return jsonify({"error": reason, "upgrade_required": True}), 403
        return fn(*args, **kwargs)
    return wrapper

def require_content_access(fn):
    """
    Use on content listing endpoints (subjects, chapters, topics).
    Same rules as require_subscription but returns empty list
    instead of 403 when expired, so UI shows graceful message.
    """
    @functools.wraps(fn)
    @require_auth
    def wrapper(*args, **kwargs):
        allowed, reason = _check_student_access()
        if not allowed:
            return jsonify({
                "error": reason,
                "upgrade_required": True,
                "items": []
            }), 403
        return fn(*args, **kwargs)
    return wrapper

def require_sme_subject(fn):
    @functools.wraps(fn)
    @require_auth
    def wrapper(*args, **kwargs):
        if g.role in ("admin", "central_admin"): return fn(*args, **kwargs)
        if g.role != "sme":
            return jsonify({"error": "SME access required"}), 403
        subject_id = kwargs.get("subject_id") or \
                     (request.get_json(silent=True) or {}).get("subject_id")
        from app.models.user import get_user_by_id
        user = get_user_by_id(g.user_id)
        if not user or user.get("subject_id") != subject_id:
            return jsonify({"error": "Not assigned to this subject"}), 403
        return fn(*args, **kwargs)
    return wrapper